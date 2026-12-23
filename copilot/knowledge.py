"""The help center knowledge base (specs/phase2/04-knowledge-base, K1 to K8).

It loads the help pages, splits them into chunks, stores them in Pinecone and
searches them. The client and the embeddings are always passed in. Help pages
are data: nothing written in them is ever followed (G13).
"""

from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

MAX_CHARS = 800  # K2
OVERLAP = 80  # K2: characters that two neighbours share
SOURCE_SEPARATOR = " › "


def load_help_pages(folder: str = "data/help") -> list[Document]:
    """Return one Document for each .md page, in name order (K1)."""
    paths = sorted(Path(folder).glob("*.md"))
    if not paths:
        raise FileNotFoundError(f"There are no help pages (.md files) in {folder}")
    return [_load_page(path) for path in paths]


def _load_page(path: Path) -> Document:
    """Read one page. Its title is its "# " line."""
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("# "):
            title = line.removeprefix("# ").strip()
            return Document(page_content=text, metadata={"file": path.name, "title": title})
    raise ValueError(f'The help page {path.name} has no title line ("# Title")')


def split_pages(pages: list[Document], max_chars: int = MAX_CHARS) -> list[Document]:
    """Split the pages at their headings, and long sections again by size (K2)."""
    return [chunk for page in pages for chunk in _split_page(page, max_chars)]


def _split_page(page: Document, max_chars: int) -> list[Document]:
    """Return the chunks of one page. Each starts with its source line."""
    title = page.metadata["title"]
    by_heading = MarkdownHeaderTextSplitter([("#", "title"), ("##", "heading")])
    chunks: list[Document] = []
    for section in by_heading.split_text(page.page_content):
        heading = section.metadata.get("heading", title)  # K2: text before the first section
        source = title if heading == title else f"{title}{SOURCE_SEPARATOR}{heading}"
        metadata = {**page.metadata, "heading": heading, "source": source}
        room = max_chars - len(source) - 1  # K2: the source line counts too
        by_size = RecursiveCharacterTextSplitter(chunk_size=room, chunk_overlap=OVERLAP)
        for text in by_size.split_text(section.page_content):
            chunks.append(Document(page_content=f"{source}\n{text}", metadata=dict(metadata)))
    return chunks
