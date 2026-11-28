from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile, status

from app.api.deps import PaginationDep, SessionDep, get_container
from app.auth.dependencies import CurrentUser
from app.models.enums import IndexingStatus
from app.schemas.api import (
    KnowledgeDocumentDetail,
    KnowledgeDocumentOut,
    KnowledgeDocumentPage,
    KnowledgeSearchIn,
    KnowledgeSearchOut,
    KnowledgeStatsOut,
)
from app.schemas.common import ERROR_RESPONSES, ErrorResponse

router = APIRouter(prefix="/knowledge-base", tags=["knowledge-base"], responses=ERROR_RESPONSES)


@router.get("/stats", response_model=KnowledgeStatsOut, summary="Knowledge-base statistics visible to the caller")
async def knowledge_stats(request: Request, user: CurrentUser, session: SessionDep) -> KnowledgeStatsOut:
    return await get_container(request).knowledge.stats(session, user)


@router.get("/documents", response_model=KnowledgeDocumentPage, summary="List shared system and private documents")
async def list_documents(
    request: Request, user: CurrentUser, session: SessionDep, page: PaginationDep,
    scope: Annotated[Literal["all", "system", "private"], Query()] = "all",
    status: IndexingStatus | None = None,
    technology: Annotated[str | None, Query(max_length=100)] = None,
    q: Annotated[str | None, Query(max_length=200, description="Title substring")] = None,
) -> KnowledgeDocumentPage:
    items, total = await get_container(request).knowledge.list(
        session, user, scope, status, technology, q, page.limit, page.offset
    )
    return KnowledgeDocumentPage(items=items, total=total, limit=page.limit, offset=page.offset)


@router.post(
    "/documents",
    response_model=KnowledgeDocumentOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a private document; indexing runs in the background",
    description="multipart/form-data. Poll GET /knowledge-base/documents/{id} for `status` "
                "(pending -> indexing -> indexed | failed).",
    responses={413: {"model": ErrorResponse}, 415: {"model": ErrorResponse}},
)
async def upload_document(
    request: Request,
    user: CurrentUser,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form(max_length=500)] = None,
    technology: Annotated[str | None, Form(max_length=100)] = None,
    category: Annotated[str | None, Form(max_length=100)] = None,
    source_url: Annotated[str | None, Form(max_length=2048)] = None,
    product_version: Annotated[str | None, Form(max_length=100)] = None,
) -> KnowledgeDocumentOut:
    row = await get_container(request).knowledge.upload(
        session, user, file, title=title, technology=technology, category=category, source_url=source_url,
        product_version=product_version,
    )
    return KnowledgeDocumentOut.model_validate(row)


@router.get("/documents/{document_id}", response_model=KnowledgeDocumentDetail, summary="Inspect a document")
async def get_document(
    request: Request, document_id: uuid.UUID, user: CurrentUser, session: SessionDep,
    chunk_limit: Annotated[int, Query(ge=0, le=200, description="Number of chunks to include")] = 20,
) -> KnowledgeDocumentDetail:
    return await get_container(request).knowledge.get(session, user, document_id, chunk_limit)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="Delete a private document including its vectors and file",
               responses={403: {"model": ErrorResponse, "description": "System documents are read-only"}})
async def delete_document(request: Request, document_id: uuid.UUID, user: CurrentUser, session: SessionDep
                          ) -> Response:
    await get_container(request).knowledge.delete(session, user, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/documents/{document_id}/reindex", response_model=KnowledgeDocumentOut,
             status_code=status.HTTP_202_ACCEPTED, summary="Re-chunk and re-embed a private document",
             responses={403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}})
async def reindex_document(request: Request, document_id: uuid.UUID, user: CurrentUser, session: SessionDep
                           ) -> KnowledgeDocumentOut:
    row = await get_container(request).knowledge.reindex(session, user, document_id)
    return KnowledgeDocumentOut.model_validate(row)


@router.post("/search", response_model=KnowledgeSearchOut,
             summary="Hybrid search (vector + BM25 + exact error codes, RRF, dedup, cross-encoder rerank)")
async def search_knowledge(request: Request, body: KnowledgeSearchIn, user: CurrentUser) -> KnowledgeSearchOut:
    return await get_container(request).knowledge.search(user, body)
