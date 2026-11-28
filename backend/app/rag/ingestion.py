"""Document parsing and chunking with LlamaIndex (SentenceSplitter, token-aware)."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from llama_index.core import Document
from llama_index.core.node_parser import SentenceSplitter

from app.rag.error_codes import extract_error_codes

_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+|\n+")


def _sentences(text: str) -> list[str]:
    # A regex sentence splitter avoids NLTK data downloads/filesystem checks at runtime.
    return [s for s in _SENTENCE_BOUNDARY.split(text) if s and s.strip()]


@dataclass(slots=True)
class Chunk:
    chunk_id: str
    document_id: str
    index: int
    text: str
    error_codes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DocumentMetadata:
    document_id: str
    owner_key: str  # user UUID string, or "system"
    scope: str
    title: str
    technology: str = ""
    category: str = ""
    source_url: str = ""
    product_version: str = ""
    error_codes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "owner_key": self.owner_key,
            "scope": self.scope,
            "title": self.title,
            "technology": self.technology,
            "category": self.category,
            "source_url": self.source_url,
            "product_version": self.product_version,
        }


def chunk_text(
    text: str,
    meta: DocumentMetadata,
    *,
    chunk_size: int,
    chunk_overlap: int,
    tokenizer: Callable[[str], list[Any]],
) -> list[Chunk]:
    """Split text into ~chunk_size token chunks with overlap, preserving sentence boundaries."""
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return []
    splitter = SentenceSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        tokenizer=tokenizer,
        chunking_tokenizer_fn=_sentences,
        paragraph_separator="\n\n",
        include_metadata=False,
        include_prev_next_rel=False,
    )
    document = Document(text=text, id_=meta.document_id, metadata=meta.as_dict())
    nodes = splitter.get_nodes_from_documents([document])
    chunks: list[Chunk] = []
    for index, node in enumerate(nodes):
        body = node.get_content().strip()
        if not body:
            continue
        chunks.append(
            Chunk(
                chunk_id=f"{meta.document_id}:{index}",
                document_id=meta.document_id,
                index=index,
                text=body,
                error_codes=extract_error_codes(body),
            )
        )
    return chunks
