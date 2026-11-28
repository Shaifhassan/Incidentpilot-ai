"""Knowledge-base document lifecycle: upload, background indexing, inspect, delete, reindex, search."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from collections import Counter
from typing import TYPE_CHECKING

from fastapi import UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ValidationFailedError
from app.core.redaction import redact_text
from app.core.timeutil import utcnow
from app.models import KnowledgeDocument, User
from app.models.enums import DocumentScope, IndexingStatus
from app.rag.documents import SUPPORTED_EXTENSIONS, DocumentParseError, extension_of, extract_text
from app.rag.error_codes import extract_error_codes
from app.rag.ingestion import DocumentMetadata
from app.rag.store import SearchFilter
from app.repositories.resources import accessible_document, owned_document, paginate
from app.schemas.api import (
    ChunkOut,
    KnowledgeDocumentDetail,
    KnowledgeDocumentOut,
    KnowledgeSearchIn,
    KnowledgeSearchOut,
    KnowledgeStatsOut,
    SearchHit,
    SearchStatsOut,
)
from app.services.attachment_service import read_limited, validate_upload_name
from app.services.jobs import JobHandle

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger("incidentpilot.knowledge")


class KnowledgeService:
    def __init__(self, container: Container) -> None:
        self.c = container
        self.settings = container.settings

    # ------------------------------------------------------------------ create
    async def upload(self, session: AsyncSession, user: User, upload: UploadFile, *, title: str | None,
                     technology: str | None, category: str | None, source_url: str | None,
                     product_version: str | None) -> KnowledgeDocument:
        safe, ext = validate_upload_name(upload.filename, upload.content_type)
        data = await read_limited(upload, self.settings.max_upload_bytes)
        return await self.create_document(
            session, data=data, filename=safe, ext=ext, owner_id=user.id, scope=DocumentScope.private,
            title=title, technology=technology, category=category, source_url=source_url,
            product_version=product_version,
        )

    async def create_document(self, session: AsyncSession, *, data: bytes, filename: str, ext: str,
                              owner_id: uuid.UUID | None, scope: DocumentScope, title: str | None = None,
                              technology: str | None = None, category: str | None = None,
                              source_url: str | None = None, product_version: str | None = None,
                              start_job: bool = True) -> KnowledgeDocument:
        if ext not in SUPPORTED_EXTENSIONS:
            raise ValidationFailedError(f"Unsupported file type '{ext}'")
        if source_url and not source_url.startswith(("http://", "https://")):
            raise ValidationFailedError("source_url must be an http(s) URL")
        try:
            await asyncio.to_thread(extract_text, data[:65536] if ext != ".pdf" else data, ext)
        except DocumentParseError as exc:
            raise ValidationFailedError(str(exc), code="unreadable_file") from exc
        doc_id = uuid.uuid4()
        owner = str(owner_id) if owner_id else "system"
        key = f"knowledge/{owner}/{doc_id}/original{ext}"
        await self.c.storage.put(key, data)
        row = KnowledgeDocument(
            id=doc_id, owner_id=owner_id, scope=scope.value,
            title=(title or filename.rsplit(".", 1)[0]).strip()[:500],
            technology=(technology or None) and technology.strip()[:100],
            category=(category or None) and category.strip()[:100],
            source_url=source_url, product_version=(product_version or None) and product_version[:100],
            original_filename=filename, mime_type=SUPPORTED_EXTENSIONS[ext], storage_key=key, size_bytes=len(data),
            content_hash=hashlib.sha256(data).hexdigest(), status=IndexingStatus.pending.value,
            error_codes=[],
        )
        session.add(row)
        await session.flush()
        if start_job:
            await session.commit()
            self.start_indexing(doc_id)
        return row

    def start_indexing(self, document_id: uuid.UUID) -> JobHandle:
        async def body(handle: JobHandle) -> None:
            await self.index(document_id)

        return self.c.jobs.submit("ingestion", f"kb:{document_id}", body)

    async def index(self, document_id: uuid.UUID) -> None:
        """Parse -> redact -> chunk -> embed -> write vectors. Runs CPU work off the event loop."""
        async with self.c.db.session() as session:
            doc = await session.get(KnowledgeDocument, document_id)
            if doc is None:
                return
            doc.status = IndexingStatus.indexing.value
            doc.status_message = None
            storage_key = doc.storage_key
            ext = extension_of(doc.original_filename or "")
            meta = {"title": doc.title, "technology": doc.technology, "category": doc.category,
                    "source_url": doc.source_url, "product_version": doc.product_version}
            scope = doc.scope
            owner_key = str(doc.owner_id) if doc.owner_id else "system"
            title_defaulted = doc.title == (doc.original_filename or "").rsplit(".", 1)[0]
        try:
            data = await self.c.storage.get(storage_key)
            parsed = await asyncio.to_thread(extract_text, data, ext)
            # Front matter / JSON reference metadata fills fields the uploader left empty.
            for key in ("title", "technology", "category", "source_url", "product_version"):
                defaulted = key == "title" and title_defaulted
                if (not meta.get(key) or defaulted) and parsed.metadata.get(key):
                    meta[key] = str(parsed.metadata[key])
            text = await asyncio.to_thread(redact_text, parsed.text)
            codes = extract_error_codes(text, limit=40)
            md = DocumentMetadata(
                document_id=str(document_id), owner_key=owner_key, scope=scope, title=meta["title"] or "Untitled",
                technology=meta.get("technology") or "", category=meta.get("category") or "",
                source_url=meta.get("source_url") or "", product_version=meta.get("product_version") or "",
                error_codes=codes,
            )
            count = await self.c.retrieval.aindex_document(text, md)
        except Exception as exc:
            message = str(exc) if isinstance(exc, DocumentParseError) else "Indexing failed"
            logger.exception("document_indexing_failed", extra={"document_id": str(document_id)})
            async with self.c.db.session() as session:
                doc = await session.get(KnowledgeDocument, document_id)
                if doc is not None:
                    doc.status = IndexingStatus.failed.value
                    doc.status_message = message
            return
        async with self.c.db.session() as session:
            doc = await session.get(KnowledgeDocument, document_id)
            if doc is None:  # deleted while indexing: remove orphan vectors
                await self.c.retrieval.adelete_document(str(document_id))
                return
            doc.status = IndexingStatus.indexed.value
            doc.chunk_count = count
            doc.error_codes = codes
            doc.embedding_model = self.c.embedder.name
            doc.indexed_at = utcnow()
            for key in ("title", "technology", "category", "source_url", "product_version"):
                if meta.get(key) and (not getattr(doc, key) or (key == "title" and title_defaulted)):
                    setattr(doc, key, str(meta[key])[:500 if key == "title" else 100])

    # ------------------------------------------------------------------- reads
    async def list(self, session: AsyncSession, user: User, scope: str, status: IndexingStatus | None,
                   technology: str | None, q: str | None, limit: int, offset: int
                   ) -> tuple[list[KnowledgeDocumentOut], int]:
        access = []
        if scope in ("all", "system"):
            access.append(KnowledgeDocument.scope == DocumentScope.system.value)
        if scope in ("all", "private"):
            access.append(KnowledgeDocument.owner_id == user.id)
        stmt = select(KnowledgeDocument).where(or_(*access))
        if status:
            stmt = stmt.where(KnowledgeDocument.status == status.value)
        if technology:
            stmt = stmt.where(func.lower(KnowledgeDocument.technology) == technology.lower())
        if q:
            stmt = stmt.where(KnowledgeDocument.title.ilike(f"%{q.replace('%', '')}%"))
        stmt = stmt.order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.id)
        rows, total = await paginate(session, stmt, limit, offset)
        return [KnowledgeDocumentOut.model_validate(r) for r in rows], total

    async def get(self, session: AsyncSession, user: User, document_id: uuid.UUID, chunk_limit: int
                  ) -> KnowledgeDocumentDetail:
        doc = await accessible_document(session, user.id, document_id)
        chunks: list[ChunkOut] = []
        if chunk_limit and doc.status == IndexingStatus.indexed.value:
            rows = await asyncio.to_thread(self.c.retrieval.store.get_document_chunks, str(doc.id), chunk_limit)
            chunks = [ChunkOut(chunk_id=r["chunk_id"], chunk_index=int(r["chunk_index"]), text=r["text"],
                               error_codes=[c for c in (r.get("error_codes") or "").split("|") if c])
                      for r in rows[:chunk_limit]]
        return KnowledgeDocumentDetail(**KnowledgeDocumentOut.model_validate(doc).model_dump(), chunks=chunks)

    async def delete(self, session: AsyncSession, user: User, document_id: uuid.UUID) -> None:
        doc = await owned_document(session, user.id, document_id)
        self.c.jobs.cancel(f"kb:{doc.id}")
        await self.c.retrieval.adelete_document(str(doc.id))
        if doc.storage_key:
            await self.c.storage.delete_prefix(doc.storage_key.rsplit("/", 1)[0])
        await session.delete(doc)
        await session.flush()

    async def reindex(self, session: AsyncSession, user: User, document_id: uuid.UUID) -> KnowledgeDocument:
        doc = await owned_document(session, user.id, document_id)
        if doc.status == IndexingStatus.indexing.value or self.c.jobs.get(f"kb:{doc.id}"):
            raise ConflictError("Document is already being indexed", code="indexing_in_progress")
        doc.status = IndexingStatus.pending.value
        doc.status_message = None
        await session.commit()
        self.start_indexing(doc.id)
        return doc

    async def search(self, user: User, body: KnowledgeSearchIn) -> KnowledgeSearchOut:
        result = await self.c.retrieval.asearch(
            [body.query, *body.additional_queries],
            SearchFilter(user_id=user.id, include_system=body.include_system, include_private=body.include_private,
                         technology=body.technology, category=body.category),
            final_k=body.top_k, rerank=body.rerank, min_score=body.min_score,
        )
        hits = [
            SearchHit(
                chunk_id=c.chunk_id, document_id=uuid.UUID(c.document_id), title=c.title, text=c.text,
                scope=c.scope, technology=c.technology or None, category=c.category or None,
                source_url=c.source_url or None, product_version=c.product_version or None,
                error_codes=c.error_codes, fused_score=c.fused_score, rerank_score=c.rerank_score,
                matched_by=c.matched_by,  # type: ignore[arg-type]
            )
            for c in result.chunks
        ]
        s = result.stats
        return KnowledgeSearchOut(hits=hits, stats=SearchStatsOut(**{k: getattr(s, k) for k in SearchStatsOut.model_fields}))

    async def stats(self, session: AsyncSession, user: User) -> KnowledgeStatsOut:
        rows = (await session.execute(
            select(KnowledgeDocument.status, KnowledgeDocument.scope, KnowledgeDocument.technology,
                   KnowledgeDocument.chunk_count)
            .where(or_(KnowledgeDocument.scope == DocumentScope.system.value, KnowledgeDocument.owner_id == user.id))
        )).all()
        by_status: Counter[str] = Counter()
        by_scope: Counter[str] = Counter()
        by_tech: Counter[str] = Counter()
        chunks = 0
        for status, scope, tech, count in rows:
            by_status[status] += 1
            by_scope[scope] += 1
            by_tech[tech or "unspecified"] += 1
            chunks += count or 0
        accessible = await asyncio.to_thread(self.c.retrieval.store.count, SearchFilter(user_id=user.id).to_sql())
        return KnowledgeStatsOut(
            documents_total=len(rows), documents_by_status=dict(by_status), documents_by_scope=dict(by_scope),
            documents_by_technology=dict(by_tech), chunks_total=chunks, chunks_accessible=accessible,
            embedding_model=self.c.embedder.name, rerank_model=self.c.reranker.name,
            chunk_size=self.settings.rag_chunk_size, chunk_overlap=self.settings.rag_chunk_overlap,
        )

    async def recover_interrupted(self) -> int:
        async with self.c.db.session() as session:
            docs = (await session.scalars(
                select(KnowledgeDocument).where(
                    KnowledgeDocument.status.in_([IndexingStatus.pending.value, IndexingStatus.indexing.value])
                )
            )).all()
            for doc in docs:
                doc.status = IndexingStatus.failed.value
                doc.status_message = "Indexing was interrupted by a restart; use reindex"
        return len(docs)
