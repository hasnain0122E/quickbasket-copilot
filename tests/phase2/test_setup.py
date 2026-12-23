"""Phase 2 setup tests (specs/phase2/00-setup). They work with the Wi-Fi off."""

import subprocess
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from copilot import config
from tests import fakes

ROOT = Path(__file__).resolve().parent.parent.parent
FAKE_KEY = "pcsk-not-a-real-key"
E5_SMALL = "fastembed:intfloat/multilingual-e5-small"


class FakeTextModel:
    """Stands in for FastEmbed: records the texts and returns vectors of one size."""

    def __init__(self, size: int = 384) -> None:
        self.size = size
        self.texts: list[str] = []

    def embed(self, texts: list[str]) -> Iterator[list[float]]:
        """Return one vector for each text."""
        for text in texts:
            self.texts.append(text)
            yield [0.5] * self.size


@pytest.fixture
def text_model(monkeypatch: pytest.MonkeyPatch) -> FakeTextModel:
    """Good Phase 2 settings and a fake in place of the downloaded model."""
    model = FakeTextModel()
    monkeypatch.setenv("EMBEDDING_MODEL", E5_SMALL)
    monkeypatch.setenv("EMBEDDING_DIM", "384")
    monkeypatch.setenv("PINECONE_API_KEY", FAKE_KEY)
    monkeypatch.setattr(config, "_load_text_model", lambda name: model)
    return model


def test_P1a_packages_are_there_and_banned_ones_are_not() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    names = {line.split(">")[0].strip() for line in project["project"]["dependencies"]}
    assert {"langchain-pinecone", "langchain-text-splitters", "fastembed"} <= names

    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    installed = {package["name"] for package in lock["package"]}
    assert not installed & {"langchain-community", "langchain-qdrant", "qdrant-client"}


def test_P2a_every_setting_is_in_the_example_and_secrets_are_empty() -> None:
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    settings = dict(line.split("=", 1) for line in lines if "=" in line and line[0] != "#")
    assert {
        "GROQ_API_KEY", "MODEL", "STAFF_TOKEN", "EMBEDDING_MODEL", "EMBEDDING_DIM",
        "PINECONE_API_KEY", "PINECONE_INDEX", "PINECONE_CLOUD", "PINECONE_REGION",
        "MIN_SCORE", "DB_PATH", "FRONTEND_ORIGIN", "MAX_MESSAGES_PER_10_MIN",
    } <= set(settings)  # fmt: skip
    secret = [name for name in settings if name.endswith(("_KEY", "_TOKEN"))]
    assert [settings[name] for name in secret] == [""] * len(secret)


def test_P3a_pages_and_questions_are_embedded_with_384_numbers(text_model: FakeTextModel) -> None:
    embeddings = config.get_embeddings()
    assert text_model.texts == []  # nothing runs until it is needed

    pages = embeddings.embed_documents(["Delivery fee", "Refunds"])
    question = embeddings.embed_query("How much is delivery?")

    assert [len(page) for page in pages] == [384, 384]
    assert len(question) == 384
    assert text_model.texts == [
        "passage: Delivery fee",
        "passage: Refunds",
        "query: How much is delivery?",
    ]


@pytest.mark.parametrize("value", ["", "intfloat/multilingual-e5-small", "fastembed:"])
def test_P3b_wrong_embedding_model_gives_a_clear_message(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("EMBEDDING_MODEL", value)
    monkeypatch.setenv("EMBEDDING_DIM", "384")
    with pytest.raises(config.ConfigError, match="EMBEDDING_MODEL"):
        config.get_embeddings()


@pytest.mark.parametrize("value", ["", "many", "0", "-3", "38.4"])
def test_P3c_wrong_embedding_dim_gives_a_clear_message(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("EMBEDDING_MODEL", E5_SMALL)
    monkeypatch.setenv("EMBEDDING_DIM", value)
    with pytest.raises(config.ConfigError, match="EMBEDDING_DIM"):
        config.get_embeddings()


def test_P3c_a_dim_that_is_not_the_models_size_gives_a_clear_message(
    monkeypatch: pytest.MonkeyPatch, text_model: FakeTextModel
) -> None:
    monkeypatch.setenv("EMBEDDING_DIM", "768")
    with pytest.raises(config.ConfigError, match="EMBEDDING_DIM.*384"):
        config.get_embeddings().embed_query("hello")


def test_P3d_the_client_is_made_with_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from pinecone import Pinecone

    monkeypatch.setenv("PINECONE_API_KEY", FAKE_KEY)
    client = config.get_vector_client()
    assert isinstance(client, Pinecone)
    assert client.config.api_key == FAKE_KEY


def test_P3e_missing_pinecone_key_gives_a_clear_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PINECONE_API_KEY", raising=False)
    with pytest.raises(config.ConfigError, match="PINECONE_API_KEY"):
        config.get_vector_client()


def test_P3f_the_check_prints_the_length_and_pinecone_ok(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], text_model: FakeTextModel
) -> None:
    monkeypatch.setattr(config, "get_vector_client", fakes.memory_pinecone)
    assert config.main(["rag"]) == 0
    printed = capsys.readouterr().out
    assert "384" in printed
    assert "Pinecone OK" in printed


def test_P3g_the_check_reports_a_missing_setting(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], text_model: FakeTextModel
) -> None:
    monkeypatch.delenv("PINECONE_API_KEY")
    assert config.main(["rag"]) == 1
    printed = capsys.readouterr()
    assert "PINECONE_API_KEY" in printed.err
    assert "Pinecone OK" not in printed.out


def test_P3g_the_check_reports_a_broken_service_without_the_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], text_model: FakeTextModel
) -> None:
    class BrokenClient:
        def list_indexes(self) -> Any:
            raise ConnectionError(f"refused for {FAKE_KEY}")

    monkeypatch.setattr(config, "get_vector_client", BrokenClient)
    assert config.main(["rag"]) == 1
    printed = capsys.readouterr()
    assert "Pinecone" in printed.err
    assert FAKE_KEY not in printed.out + printed.err


def test_P4a_fake_embeddings_are_the_same_for_the_same_text() -> None:
    embeddings = fakes.fake_embeddings()
    first = embeddings.embed_query("Delivery fee")
    assert len(first) == 64
    assert embeddings.embed_query("Delivery fee") == first
    assert embeddings.embed_query("Refunds") != first


def _make_index(client: Any, name: str = "help") -> Any:
    client.create_index(name=name, dimension=64, metric="cosine", spec={})
    return client.Index(name)


def test_P4b_memory_pinecone_finds_the_exact_text_first() -> None:
    from langchain_pinecone import PineconeVectorStore

    index = _make_index(fakes.memory_pinecone())
    store = PineconeVectorStore(index=index, embedding=fakes.fake_embeddings())
    texts = ["Delivery is Rs 150.", "Refunds take 3 to 5 days.", "Log in with your ID."]
    store.add_texts(texts, metadatas=[{"source": f"page {n}"} for n in range(3)])

    results = store.similarity_search_with_score("Refunds take 3 to 5 days.", k=3)

    assert len(results) == 3
    best, score = results[0]
    assert best.page_content == "Refunds take 3 to 5 days."
    assert best.metadata == {"source": "page 1"}
    assert score == pytest.approx(1.0, abs=0.001)
    assert results[1][1] < 0.6
    # searching must not change what is stored
    assert store.similarity_search_with_score("Refunds take 3 to 5 days.", k=3) == results


def test_P4c_a_deleted_index_comes_back_empty_and_databases_are_apart() -> None:
    client = fakes.memory_pinecone()
    index = _make_index(client)
    index.upsert(vectors=[("a", [1.0] * 64, {"text": "hello"})])
    assert client.has_index("help")

    client.delete_index("help")
    assert not client.has_index("help")

    again = _make_index(client)
    assert again.query(vector=[1.0] * 64, top_k=3, include_metadata=True)["matches"] == []
    assert not fakes.memory_pinecone().has_index("help")


def test_P5a_db_is_ignored_and_data_is_not() -> None:
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").split()
    assert "db/" in lines
    assert ".env" in lines
    assert "data/" not in lines


def test_G18a_the_pinecone_key_is_hidden_in_logs(monkeypatch: pytest.MonkeyPatch) -> None:
    from copilot.logs import mask_text

    monkeypatch.setenv("PINECONE_API_KEY", FAKE_KEY)
    assert FAKE_KEY not in mask_text(f"the key was {FAKE_KEY}")


def test_P7a_phase_1_does_not_load_the_phase_2_packages() -> None:
    code = (
        "import sys, copilot.cli; "
        "print([name for name in ('fastembed', 'pinecone', 'onnxruntime') if name in sys.modules])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "[]"
