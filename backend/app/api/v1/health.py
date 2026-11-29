from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.api.deps import get_container
from app.models.enums import AgentName
from app.rag.documents import SUPPORTED_EXTENSIONS
from app.schemas.api import HealthOut, InfoOut, ReadinessCheck, ReadyOut

root_router = APIRouter(tags=["health"])
info_router = APIRouter(tags=["health"])


@root_router.get("/health", response_model=HealthOut, summary="Liveness probe")
async def health(request: Request) -> HealthOut:
    return HealthOut(version=get_container(request).settings.app_version)


@root_router.get("/ready", response_model=ReadyOut, summary="Readiness probe (database, storage, vector store)",
                 responses={503: {"model": ReadyOut}})
async def ready(request: Request):
    c = get_container(request)
    checks: list[ReadinessCheck] = []

    async def check(name: str, coro) -> None:
        try:
            await asyncio.wait_for(coro, timeout=5)
            checks.append(ReadinessCheck(name=name, ok=True))
        except Exception as exc:  # report category only; never internal details
            checks.append(ReadinessCheck(name=name, ok=False, detail=type(exc).__name__))

    await check("database", c.db.ping())
    await check("attachment_storage", c.storage.healthcheck())
    await check("vector_store", asyncio.to_thread(lambda: c.retrieval.store.healthcheck()))
    ok = all(ch.ok for ch in checks)
    body = ReadyOut(status="ready" if ok else "not_ready", checks=checks)
    return JSONResponse(status_code=200 if ok else 503, content=body.model_dump())


@info_router.get("/info", response_model=InfoOut, summary="Public service information and capabilities")
async def info(request: Request) -> InfoOut:
    c = get_container(request)
    s = c.settings
    return InfoOut(
        name=s.app_name, version=s.app_version, environment=s.app_env, agents=list(AgentName),
        embedding_model=c.embedder.name, rerank_model=c.reranker.name,
        web_research_available=s.web_research_enabled, max_upload_size_mb=s.max_upload_size_mb,
        allowed_attachment_extensions=sorted(SUPPORTED_EXTENSIONS), max_research_retries=s.max_research_retries,
        default_model=s.effective_default_model,
        models_loaded={"embedding": c.embedder.loaded, "reranker": c.reranker.loaded},
    )
