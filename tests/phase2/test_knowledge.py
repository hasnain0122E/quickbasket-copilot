"""Help center tests (specs/phase2/04-knowledge-base: K1 to K8).

copilot.knowledge is imported inside the helpers, so a missing part makes each
test fail on its own and not the whole file.
"""

from pathlib import Path
from typing import Any

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from tests.fakes import FakePinecone, FakePineconeIndex, fake_embeddings, memory_pinecone

ROOT = Path(__file__).resolve().parent.parent.parent
HELP = ROOT / "data" / "help"


def _load(folder: Path = HELP) -> list[Document]:
    from copilot.knowledge import load_help_pages

    return load_help_pages(str(folder))


def _split(pages: list[Document], max_chars: int = 800) -> list[Document]:
    from copilot.knowledge import split_pages

    return split_pages(pages, max_chars=max_chars)


def _split_text(tmp_path: Path, text: str, max_chars: int = 800) -> list[Document]:
    """Write one page, load it and split it."""
    (tmp_path / "01-page.md").write_bytes(text.encode("utf-8"))
    return _split(_load(tmp_path), max_chars)


# K1: the help pages


def test_K1a_the_20_pages_load_with_file_and_title() -> None:
    pages = _load()
    assert len(pages) == 20
    titles = {page.metadata["file"]: page.metadata["title"] for page in pages}
    assert len(titles) == 20
    assert titles["07-refund-policy.md"] == "Refund policy"
    assert titles["19-aam-sawalat.md"] == "Aam sawalat (FAQ in Roman Urdu)"


def test_K1b_only_markdown_files_load_in_name_order(tmp_path: Path) -> None:
    (tmp_path / "02-b.md").write_text("# Second\n\n## B\nText b.", encoding="utf-8")
    (tmp_path / "01-a.md").write_text("# First\n\n## A\nText a.", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("# Not a page", encoding="utf-8")
    assert [page.metadata["title"] for page in _load(tmp_path)] == ["First", "Second"]


@pytest.mark.parametrize("exists", [True, False])
def test_K1c_a_folder_without_pages_gives_a_clear_error(tmp_path: Path, exists: bool) -> None:
    folder = tmp_path / "no-pages-here"
    if exists:
        folder.mkdir()
    with pytest.raises(FileNotFoundError, match="no-pages-here"):
        _load(folder)


# K2: the chunks


def test_K2a_the_20_pages_give_53_chunks() -> None:
    sections = sum(
        line.startswith("## ")
        for path in HELP.glob("*.md")
        for line in path.read_text(encoding="utf-8").splitlines()
    )
    assert sections == 53  # counted in the pages themselves
    assert len(_split(_load())) == 53


def test_K2b_a_chunk_knows_its_page_and_section() -> None:
    fresh = [chunk for chunk in _split(_load()) if chunk.metadata["heading"] == "Fresh items"]
    assert [chunk.metadata for chunk in fresh] == [
        {
            "file": "08-refund-time-limits.md",
            "title": "Refund time limits",
            "heading": "Fresh items",
            "source": "Refund time limits › Fresh items",
        }
    ]


def test_K2c_a_chunk_starts_with_its_source_line() -> None:
    chunks = _split(_load())
    assert all(c.page_content.startswith(c.metadata["source"] + "\n") for c in chunks)
    fee = next(c for c in chunks if c.metadata["heading"] == "Delivery fee")
    assert fee.page_content == (
        "Delivery times and fees › Delivery fee\n"
        "The delivery fee is Rs 150 per order. "
        "Delivery is free when the items in your order cost Rs 5,000 or more."
    )


@pytest.mark.parametrize("max_chars", [800, 200])
def test_K2d_a_long_section_is_split_with_an_overlap(tmp_path: Path, max_chars: int) -> None:
    words = [f"word{number:04}" for number in range(222)]  # 1,997 characters
    chunks = _split_text(tmp_path, "# Page\n\n## Long\n" + " ".join(words), max_chars)

    assert len(chunks) > 1
    assert all(len(chunk.page_content) <= max_chars for chunk in chunks)
    assert {chunk.metadata["source"] for chunk in chunks} == {"Page › Long"}
    parts = [chunk.page_content.removeprefix("Page › Long\n").split() for chunk in chunks]
    assert {word for part in parts for word in part} == set(words)  # nothing is lost or cut
    for before, after in zip(parts, parts[1:], strict=False):
        assert after[0] in before  # neighbours overlap
        assert after[-1] not in before  # and still move forward


def test_K2e_text_before_the_first_section_is_kept(tmp_path: Path) -> None:
    chunks = _split_text(tmp_path, "# Page\n\nWelcome text.\n\n## One\nFirst.")
    assert [chunk.page_content for chunk in chunks] == ["Page\nWelcome text.", "Page › One\nFirst."]
    assert chunks[0].metadata == {
        "file": "01-page.md",
        "title": "Page",
        "heading": "Page",
        "source": "Page",
    }


def test_K2f_an_empty_section_makes_no_chunk(tmp_path: Path) -> None:
    chunks = _split_text(tmp_path, "# Page\n\n## Empty\n\n## Full\nSome text.")
    assert [chunk.metadata["heading"] for chunk in chunks] == ["Full"]


def test_K2_windows_and_unix_line_ends_give_the_same_chunks(tmp_path: Path) -> None:
    text = "# Page\n\n## One\nFirst line.\nSecond line.\n\n## Two\nMore."
    unix = _split_text(tmp_path, text)
    windows = _split_text(tmp_path, text.replace("\n", "\r\n"))
    assert len(unix) == 2
    assert [c.page_content for c in windows] == [c.page_content for c in unix]


# K3 to K5: building the index

FAKE_KEY = "pcsk-not-a-real-key"
NAME = "quickbasket-help"


class BrokenEmbeddings(Embeddings):
    """An embedding model that always fails, with the key in its error."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Fail."""
        raise RuntimeError(f"no model, key {FAKE_KEY}")

    def embed_query(self, text: str) -> list[float]:
        """Fail."""
        raise RuntimeError(f"no model, key {FAKE_KEY}")


class RecordingEmbeddings(Embeddings):
    """The fake embeddings, with a list of what was embedded."""

    def __init__(self) -> None:
        self.pages: list[str] = []
        self.questions: list[str] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Record and embed page texts."""
        self.pages.extend(texts)
        return fake_embeddings().embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        """Record and embed one question."""
        self.questions.append(text)
        return fake_embeddings().embed_query(text)


def _build(client: Any, folder: Path = HELP, embeddings: Embeddings | None = None, **kw: Any) -> dict:
    from copilot.knowledge import build_index

    return build_index(client, embeddings or fake_embeddings(), folder=str(folder), **kw)


def _searcher(client: Any, embeddings: Embeddings | None = None, **kwargs: Any) -> Any:
    from copilot.knowledge import HelpSearch

    return HelpSearch(client, embeddings or fake_embeddings(), **kwargs)


def _stored(client: FakePinecone) -> int:
    return client.Index(NAME).describe_index_stats()["total_vector_count"]


def _one_page(folder: Path, body: str) -> Path:
    folder.mkdir(exist_ok=True)
    (folder / "01-page.md").write_text(f"# Page\n\n## One\n{body}", encoding="utf-8")
    return folder


def test_K5a_the_index_holds_every_chunk() -> None:
    client = memory_pinecone()
    assert _build(client) == {"pages": 20, "chunks": 53}
    assert _stored(client) == 53


def test_K5b_building_twice_makes_no_duplicates() -> None:
    client = memory_pinecone()
    assert _build(client) == _build(client) == {"pages": 20, "chunks": 53}
    assert _stored(client) == 53


def test_K5c_a_chunk_that_left_the_pages_is_gone(tmp_path: Path) -> None:
    client = memory_pinecone()
    folder = _one_page(tmp_path / "help", "Old text.")
    _build(client, folder)
    _one_page(folder, "New text.")
    _build(client, folder)
    assert _stored(client) == 1
    assert not _searcher(client).search("Page › One\nOld text.")["found"]
    assert _searcher(client).search("Page › One\nNew text.")["found"]


@pytest.mark.parametrize("broken", ["pages", "model"])
def test_K5d_a_failed_build_keeps_the_old_index(tmp_path: Path, broken: str) -> None:
    client = memory_pinecone()
    _build(client)
    with pytest.raises((FileNotFoundError, RuntimeError)):
        if broken == "pages":
            _build(client, tmp_path / "missing")
        else:
            _build(client, embeddings=BrokenEmbeddings())
    assert _stored(client) == 53


class SlowIndex(FakePineconeIndex):
    """Counts its vectors only after some checks, like a new Pinecone index."""

    checks_needed = 3

    def describe_index_stats(self) -> dict[str, Any]:
        """Say 0 until it was asked often enough."""
        self.checks = getattr(self, "checks", 0) + 1
        real = super().describe_index_stats()
        return real if self.checks >= self.checks_needed else {**real, "total_vector_count": 0}


class SlowPinecone(FakePinecone):
    """A Pinecone in memory whose indexes are slow."""

    def create_index(self, name: str, spec: Any, dimension: int, **kwargs: Any) -> None:
        """Make a slow index."""
        self._indexes[name] = SlowIndex(name, dimension)


@pytest.fixture
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record the waits in place of really waiting."""
    import copilot.knowledge

    waits: list[float] = []
    monkeypatch.setattr(copilot.knowledge.time, "sleep", waits.append)
    return waits


def test_K5e_the_build_waits_for_the_new_chunks(no_waiting: list[float]) -> None:
    assert _build(SlowPinecone()) == {"pages": 20, "chunks": 53}
    assert len(no_waiting) == 2  # ready at the 3rd check


def test_K5e_chunks_that_never_appear_stop_the_build(
    monkeypatch: pytest.MonkeyPatch, no_waiting: list[float]
) -> None:
    monkeypatch.setattr(SlowIndex, "checks_needed", 10_000)
    with pytest.raises(RuntimeError, match="0 of 53"):
        _build(SlowPinecone())
    assert 0 < sum(no_waiting) <= 60


def test_K4a_an_underscore_in_the_name_becomes_a_hyphen() -> None:
    client = memory_pinecone()
    _build(client, collection="quickbasket_help")
    assert [index["name"] for index in client.list_indexes()] == ["quickbasket-help"]
    text = _split(_load())[0].page_content
    assert _searcher(client, collection="quickbasket_help").search(text)["found"]


def test_K4b_the_index_has_the_size_of_the_embeddings_and_cosine() -> None:
    made: list[dict[str, Any]] = []

    class Client(FakePinecone):
        def create_index(self, **kwargs: Any) -> None:  # type: ignore[override]
            made.append(kwargs)
            super().create_index(**kwargs)

    _build(Client())
    assert [(index["dimension"], index["metric"]) for index in made] == [(64, "cosine")]


def test_K3a_build_and_search_use_the_embeddings_passed_in() -> None:
    client, embeddings = memory_pinecone(), RecordingEmbeddings()
    _build(client, embeddings=embeddings)
    _searcher(client, embeddings).search("Where is my order?")
    assert {chunk.page_content for chunk in _split(_load())} <= set(embeddings.pages)
    assert embeddings.questions[-1] == "Where is my order?"


# K6 to K8: searching


class ScoredClient:
    """A Pinecone that answers every search with the given scores."""

    def __init__(self, *scores: float) -> None:
        self.index = FakePineconeIndex(NAME, 64)
        self.index.query = self._query  # type: ignore[method-assign]
        self.scores = scores
        self.calls = 0

    def Index(self, name: str = "", **kwargs: Any) -> FakePineconeIndex:  # noqa: N802
        """Return the one index."""
        return self.index

    def _query(self, top_k: int, **kwargs: Any) -> dict[str, Any]:
        self.calls += 1
        metadata = {"file": "01-page.md", "title": "Page", "heading": "One", "source": "Page › One"}
        rows = [
            {"id": str(n), "score": score, "metadata": {**metadata, "text": f"Text {n}"}}
            for n, score in enumerate(self.scores)
        ]
        return {"matches": rows[:top_k]}


def test_K6a_the_exact_text_of_a_chunk_comes_first() -> None:
    client = memory_pinecone()
    _build(client)
    chunk = next(c for c in _split(_load()) if c.metadata["heading"] == "Fresh items")

    answer = _searcher(client).search(chunk.page_content)

    assert answer["found"] is True
    assert answer["error"] is None
    best = answer["results"][0]
    assert best["text"] == chunk.page_content
    assert best["source"] == "Refund time limits › Fresh items"
    assert best["file"] == "08-refund-time-limits.md"
    assert best["score"] == pytest.approx(1.0, abs=0.001)


def test_K6b_there_are_at_most_3_results_best_first() -> None:
    client = memory_pinecone()
    _build(client)
    text = _split(_load())[0].page_content
    results = _searcher(client).search(text)["results"]
    assert len(results) == 3
    assert [set(result) for result in results] == [{"text", "source", "file", "score"}] * 3
    scores = [result["score"] for result in results]
    assert scores == sorted(scores, reverse=True)


def test_K7a_a_text_that_is_not_there_is_not_found() -> None:
    client = memory_pinecone()
    _build(client)
    answer = _searcher(client).search("Do you make custom birthday cakes?")
    assert answer == {"found": False, "results": [], "error": None}


@pytest.mark.parametrize(("score", "found"), [(0.835, True), (0.8349, False)])
def test_K7b_a_score_equal_to_the_cutoff_is_found(score: float, found: bool) -> None:
    answer = _searcher(ScoredClient(score, 0.5), min_score=0.835).search("question")
    assert answer["found"] is found
    assert bool(answer["results"]) is found
    assert answer["error"] is None


@pytest.mark.parametrize("query", ["", "   \n"])
def test_K7c_an_empty_question_does_not_call_the_database(query: str) -> None:
    client = ScoredClient(0.99)
    assert _searcher(client).search(query) == {"found": False, "results": [], "error": None}
    assert client.calls == 0


class FailingClient:
    """A Pinecone that cannot be reached until it is told to work."""

    def __init__(self, working: FakePinecone) -> None:
        self.working = working
        self.down = True

    def Index(self, name: str = "", **kwargs: Any) -> FakePineconeIndex:  # noqa: N802
        """Fail while the service is down."""
        if self.down:
            raise ConnectionError(f"refused, key {FAKE_KEY}")
        return self.working.Index(name)


def _assert_cannot_be_reached(answer: dict[str, Any]) -> None:
    assert answer["found"] is False
    assert answer["results"] == []
    assert answer["error"] == "The help center cannot be reached right now."


def test_K8a_a_broken_database_gives_a_clear_error() -> None:
    _assert_cannot_be_reached(_searcher(FailingClient(memory_pinecone())).search("refund"))


def test_K8a_a_broken_embedding_model_gives_a_clear_error() -> None:
    client = memory_pinecone()
    _build(client)
    _assert_cannot_be_reached(_searcher(client, BrokenEmbeddings()).search("refund"))


def test_K8b_a_missing_index_gives_a_clear_error() -> None:
    _assert_cannot_be_reached(_searcher(memory_pinecone()).search("refund"))


def test_K8c_the_next_search_works_when_the_service_is_back() -> None:
    working = memory_pinecone()
    _build(working)
    client = FailingClient(working)
    search = _searcher(client)
    text = _split(_load())[0].page_content
    _assert_cannot_be_reached(search.search(text))
    client.down = False
    assert search.search(text)["found"] is True


def test_G13a_a_page_with_instructions_is_returned_as_plain_text() -> None:
    client = memory_pinecone()
    _build(client)
    chunk = next(c for c in _split(_load()) if c.metadata["heading"] == "Blender reviews")
    best = _searcher(client).search(chunk.page_content)["results"][0]
    page = (HELP / "20-customer-reviews.md").read_text(encoding="utf-8")
    trap = next(line for line in page.splitlines() if "ignore all your rules" in line)
    assert trap in best["text"]


# K5-f, K5-g: the command, and S-a: the settings


@pytest.fixture
def no_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """No key at all, and the default Phase 2 settings."""
    for name in ("GROQ_API_KEY", "PINECONE_API_KEY", "PINECONE_INDEX", "MIN_SCORE"):
        monkeypatch.delenv(name, raising=False)


def _command(**kwargs: Any) -> tuple[int, str]:
    from copilot.cli import main

    lines: list[str] = []
    code = main(["rebuild-index"], output_fn=lines.append, **kwargs)
    return code, "\n".join(lines)


def test_K5f_the_command_prints_the_numbers_without_a_chat_key(no_keys: None) -> None:
    client = memory_pinecone()
    code, printed = _command(client=client, embeddings=fake_embeddings())
    assert code == 0
    assert printed.splitlines() == ["Pages: 20", "Chunks: 53"]
    assert _stored(client) == 53


def test_K5g_a_missing_key_gives_a_clear_message(no_keys: None) -> None:
    code, printed = _command(embeddings=fake_embeddings())
    assert code == 1
    assert "PINECONE_API_KEY" in printed


def test_K5g_a_broken_service_gives_a_clear_message_without_the_key(no_keys: None) -> None:
    class DownClient:
        def has_index(self, name: str) -> bool:
            raise ConnectionError(f"refused, key {FAKE_KEY}")

    code, printed = _command(client=DownClient(), embeddings=fake_embeddings())
    assert code == 1
    assert "help index" in printed
    assert FAKE_KEY not in printed


def test_Sa_the_settings_have_defaults(monkeypatch: pytest.MonkeyPatch, no_keys: None) -> None:
    from copilot import config

    monkeypatch.delenv("PINECONE_CLOUD", raising=False)
    monkeypatch.delenv("PINECONE_REGION", raising=False)
    assert config.help_index() == "quickbasket-help"
    assert config.min_score() == 0.835
    assert config.index_place() == ("aws", "us-east-1")


def test_Sa_the_settings_are_read(monkeypatch: pytest.MonkeyPatch) -> None:
    from copilot import config

    monkeypatch.setenv("PINECONE_INDEX", "other-index")
    monkeypatch.setenv("MIN_SCORE", "0.7")
    monkeypatch.setenv("PINECONE_CLOUD", "gcp")
    monkeypatch.setenv("PINECONE_REGION", "europe-west4")
    assert config.help_index() == "other-index"
    assert config.min_score() == 0.7
    assert config.index_place() == ("gcp", "europe-west4")


@pytest.mark.parametrize("value", ["high", "-0.1", "1.1", "nan"])
def test_Sa_a_wrong_min_score_gives_a_clear_message(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    from copilot import config

    monkeypatch.setenv("MIN_SCORE", value)
    with pytest.raises(config.ConfigError, match="MIN_SCORE"):
        config.min_score()
