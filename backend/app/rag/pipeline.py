"""Hybrid retrieval pipeline and indexer.

search(queries) =
    for each query: semantic vector search + BM25 full-text search   (ownership pre-filtered)
    + exact error-code lookup for codes found in the queries
    -> Reciprocal Rank Fusion across all ranked lists
    -> deduplication (chunk id, normalized text, shingle Jaccard)
    -> cross-encoder rerank (max score over queries) -> relevance threshold -> top-k
"""

from __future__ import annotations

import asyncio
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from llama_index.core.retrievers import BaseRetriever
from llama_index.core.schema import NodeWithScore, QueryBundle, TextNode

from app.config import Settings
from app.rag.deduplication import deduplicate
from app.rag.embeddings import Embedder
from app.rag.error_codes import extract_error_codes
from app.rag.fusion import reciprocal_rank_fusion
from app.rag.ingestion import DocumentMetadata, chunk_text
from app.rag.reranker import Reranker
from app.rag.store import LanceChunkStore, SearchFilter, encode_codes

KNOWN_DIMENSIONS = {
    "BAAI/bge-small-en-v1.5": 384,
    "BAAI/bge-base-en-v1.5": 768,
    "BAAI/bge-large-en-v1.5": 1024,
    "sentence-transformers/all-MiniLM-L6-v2": 384,
    "sentence-transformers/all-mpnet-base-v2": 768,
}


def embedding_dimension(embedder: Embedder) -> int:
    return KNOWN_DIMENSIONS.get(embedder.name) or embedder.dimension


@dataclass(slots=True)
class RetrievedChunk:
    chunk_id: str
    document_id: str
    title: str
    text: str
    scope: str
    technology: str = ""
    category: str = ""
    source_url: str = ""
    product_version: str = ""
    error_codes: list[str] = field(default_factory=list)
    chunk_index: int = 0
    fused_score: float = 0.0
    rerank_score: float | None = None
    matched_by: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class RetrievalStats:
    queries: int = 0
    vector_hits: int = 0
    keyword_hits: int = 0
    code_hits: int = 0
    fused_candidates: int = 0
    duplicates_removed: int = 0
    below_threshold: int = 0
    returned: int = 0
    reranker: str = ""
    duration_ms: int = 0


@dataclass(slots=True)
class RetrievalResult:
    chunks: list[RetrievedChunk]
    stats: RetrievalStats


def _row_to_chunk(row: dict[str, Any]) -> RetrievedChunk:
    codes = [c for c in (row.get("error_codes") or "").split("|") if c]
    return RetrievedChunk(
        chunk_id=row["chunk_id"],
        document_id=row["document_id"],
        title=row.get("title") or "",
        text=row.get("text") or "",
        scope=row.get("scope") or "",
        technology=row.get("technology") or "",
        category=row.get("category") or "",
        source_url=row.get("source_url") or "",
        product_version=row.get("product_version") or "",
        error_codes=codes,
        chunk_index=int(row.get("chunk_index") or 0),
    )


class RetrievalPipeline:
    def __init__(self, settings: Settings, store: LanceChunkStore | None, embedder: Embedder, reranker: Reranker
                 ) -> None:
        self.settings = settings
        self._store = store
        self.embedder = embedder
        self.reranker = reranker
        self._store_lock = threading.Lock()

    @property
    def store(self) -> LanceChunkStore:
        """Created lazily: the table schema needs the embedding dimension."""
        if self._store is None:
            with self._store_lock:
                if self._store is None:
                    self._store = LanceChunkStore(self.settings.lancedb_path, embedding_dimension(self.embedder))
        return self._store

    # ----------------------------------------------------------------- search
    def search(
        self,
        queries: list[str],
        search_filter: SearchFilter,
        *,
        top_k: int | None = None,
        final_k: int | None = None,
        rerank: bool = True,
        min_score: float | None = None,
        extra_codes: list[str] | None = None,
    ) -> RetrievalResult:
        started = time.perf_counter()
        top_k = top_k or self.settings.rag_retrieval_top_k
        final_k = final_k or self.settings.rag_final_top_k
        threshold = self.settings.rag_min_relevance_score if min_score is None else min_score
        stats = RetrievalStats(reranker=self.reranker.name if rerank else "none")

        unique_queries: list[str] = []
        for q in queries:
            q = (q or "").strip()
            if q and q.lower() not in {u.lower() for u in unique_queries}:
                unique_queries.append(q[:1000])
        unique_queries = unique_queries[: self.settings.rag_max_queries]
        stats.queries = len(unique_queries)
        if not unique_queries:
            return RetrievalResult([], stats)

        where = search_filter.to_sql()
        by_id: dict[str, RetrievedChunk] = {}
        ranked_lists: list[list[str]] = []

        def collect(rows: list[dict[str, Any]], label: str) -> list[str]:
            ids = []
            for row in rows:
                chunk = by_id.get(row["chunk_id"]) or _row_to_chunk(row)
                if label not in chunk.matched_by:
                    chunk.matched_by.append(label)
                by_id[chunk.chunk_id] = chunk
                ids.append(chunk.chunk_id)
            return ids

        vectors = self.embedder.embed_queries(unique_queries)
        for query, vector in zip(unique_queries, vectors, strict=True):
            v_ids = collect(self.store.vector_search(vector, top_k, where), "vector")
            k_ids = collect(self.store.fts_search(query, top_k, where), "keyword")
            stats.vector_hits += len(v_ids)
            stats.keyword_hits += len(k_ids)
            ranked_lists.extend([v_ids, k_ids])

        codes = list(dict.fromkeys(extract_error_codes(" \n".join(unique_queries)) + (extra_codes or [])))
        if codes:
            c_ids = collect(self.store.code_search(codes, top_k, where), "error_code")
            stats.code_hits = len(c_ids)
            ranked_lists.append(c_ids)

        fused = reciprocal_rank_fusion([lst for lst in ranked_lists if lst], k=self.settings.rag_rrf_k)
        ordered = sorted(by_id.values(), key=lambda c: fused.get(c.chunk_id, 0.0), reverse=True)
        for chunk in ordered:
            chunk.fused_score = round(fused.get(chunk.chunk_id, 0.0), 6)
        ordered = ordered[: max(top_k * 3, final_k)]
        stats.fused_candidates = len(ordered)

        kept, removed = deduplicate(
            ordered, key=lambda c: c.chunk_id, text=lambda c: c.text,
            threshold=self.settings.rag_dedup_jaccard_threshold,
        )
        stats.duplicates_removed = removed

        if rerank and kept:
            texts = [f"{c.title}\n{c.text}"[:2000] for c in kept]
            best = [0.0] * len(kept)
            for query in unique_queries:
                for i, score in enumerate(self.reranker.score(query, texts)):
                    best[i] = max(best[i], score)
            for chunk, score in zip(kept, best, strict=True):
                chunk.rerank_score = round(score, 4)
            kept.sort(key=lambda c: c.rerank_score or 0.0, reverse=True)
            above = [c for c in kept if (c.rerank_score or 0.0) >= threshold]
            stats.below_threshold = len(kept) - len(above)
            kept = above

        result = kept[:final_k]
        stats.returned = len(result)
        stats.duration_ms = int((time.perf_counter() - started) * 1000)
        return RetrievalResult(result, stats)

    async def asearch(self, queries: list[str], search_filter: SearchFilter, **kwargs: Any) -> RetrievalResult:
        return await asyncio.to_thread(self.search, queries, search_filter, **kwargs)

    # ---------------------------------------------------------------- indexing
    def index_document(self, text: str, meta: DocumentMetadata) -> int:
        """Chunk, embed and (re)write a document's vectors. Returns chunk count."""
        chunks = chunk_text(
            text, meta, chunk_size=self.settings.rag_chunk_size, chunk_overlap=self.settings.rag_chunk_overlap,
            tokenizer=self.embedder.tokenize,
        )
        vectors = self.embedder.embed_documents([f"{meta.title}\n{c.text}" for c in chunks])
        rows = []
        for chunk, vector in zip(chunks, vectors, strict=True):
            codes = list(dict.fromkeys(chunk.error_codes))
            rows.append(
                {
                    "chunk_id": chunk.chunk_id,
                    "document_id": meta.document_id,
                    "owner_key": meta.owner_key,
                    "scope": meta.scope,
                    "title": meta.title,
                    "technology": meta.technology or "",
                    "category": meta.category or "",
                    "source_url": meta.source_url or "",
                    "product_version": meta.product_version or "",
                    "error_codes": encode_codes(codes),
                    "chunk_index": chunk.index,
                    "text": chunk.text,
                    "vector": vector,
                }
            )
        self.store.replace_document(meta.document_id, rows)
        return len(rows)

    async def aindex_document(self, text: str, meta: DocumentMetadata) -> int:
        return await asyncio.to_thread(self.index_document, text, meta)

    async def adelete_document(self, document_id: str) -> None:
        await asyncio.to_thread(self.store.delete_document, document_id)


class LanceHybridRetriever(BaseRetriever):
    """LlamaIndex retriever over the hybrid pipeline, so the subsystem plugs into LlamaIndex query engines."""

    def __init__(self, pipeline: RetrievalPipeline, user_id: uuid.UUID | None, final_k: int | None = None) -> None:
        super().__init__()
        self._pipeline = pipeline
        self._filter = SearchFilter(user_id=user_id)
        self._final_k = final_k

    def _retrieve(self, query_bundle: QueryBundle) -> list[NodeWithScore]:
        result = self._pipeline.search([query_bundle.query_str], self._filter, final_k=self._final_k)
        return [
            NodeWithScore(
                node=TextNode(
                    id_=c.chunk_id,
                    text=c.text,
                    metadata={k: v for k, v in c.as_dict().items() if k not in ("text",)},
                ),
                score=c.rerank_score if c.rerank_score is not None else c.fused_score,
            )
            for c in result.chunks
        ]
