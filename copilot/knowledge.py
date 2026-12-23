"""The help center knowledge base (specs/phase2/04-knowledge-base, K1 to K8).

It loads the help pages, splits them into chunks, stores them in Pinecone and
searches them. The client and the embeddings are always passed in. Help pages
are data: nothing written in them is ever followed (G13).
"""

import time
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from copilot.config import index_place

MAX_CHARS = 800  # K2
OVERLAP = 80  # K2: characters that two neighbours share
SOURCE_SEPARATOR = " › "
COLLECTION = "quickbasket_help"
MAX_CHECKS = 60  # K5: wait at most 60 seconds for the new chunks
CHECK_SECONDS = 1.0


class HelpIndexError(RuntimeError):
    """The help index could not be built. The message is safe to show."""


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


def _index_name(collection: str) -> str:
    """K4: Pinecone names have hyphens, never underscores."""
    return collection.replace("_", "-")


def build_index(
    client: Any,
    embeddings: Embeddings,
    collection: str = COLLECTION,
    folder: str = "data/help",
) -> dict[str, int]:
    """Delete the index, make it again and store every chunk (K3 to K5)."""
    from langchain_pinecone import PineconeVectorStore
    from pinecone import ServerlessSpec

    # K5: everything that can fail on our side comes before the delete
    pages = load_help_pages(folder)
    chunks = split_pages(pages)
    size = len(embeddings.embed_query(pages[0].metadata["title"]))
    cloud, region = index_place()

    name = _index_name(collection)
    if client.has_index(name):
        client.delete_index(name)
    client.create_index(
        name=name,
        dimension=size,
        metric="cosine",
        spec=ServerlessSpec(cloud=cloud, region=region),
    )
    index = client.Index(name)
    PineconeVectorStore(index=index, embedding=embeddings).add_texts(
        [chunk.page_content for chunk in chunks],
        metadatas=[dict(chunk.metadata) for chunk in chunks],
        ids=_chunk_ids(chunks),
    )
    _wait_until_stored(index, len(chunks))
    return {"pages": len(pages), "chunks": len(chunks)}


def _chunk_ids(chunks: list[Document]) -> list[str]:
    """Return IDs like "07-refund-policy.md#0", the same on every build."""
    counts: dict[str, int] = {}
    ids: list[str] = []
    for chunk in chunks:
        file = chunk.metadata["file"]
        position = counts.get(file, 0)
        ids.append(f"{file}#{position}")
        counts[file] = position + 1
    return ids


def _wait_until_stored(index: Any, expected: int) -> None:
    """K5: Pinecone needs a moment before new chunks can be searched."""
    stored = 0
    for check in range(MAX_CHECKS):
        if check > 0:
            time.sleep(CHECK_SECONDS)
        stored = index.describe_index_stats()["total_vector_count"]
        if stored >= expected:
            return
    raise HelpIndexError(f"Pinecone shows only {stored} of {expected} chunks. Run it again.")
