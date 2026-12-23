"""Help center tests (specs/phase2/04-knowledge-base: K1 to K8).

copilot.knowledge is imported inside the helpers, so a missing part makes each
test fail on its own and not the whole file.
"""

from pathlib import Path

import pytest
from langchain_core.documents import Document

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
