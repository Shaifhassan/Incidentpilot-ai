"""FastAPI application factory for IncidentPilot AI."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from app.api.v1 import attachments, auth, conversations, health, investigations, knowledge_base, webhooks
from app.api.v1 import settings as settings_routes
from app.config import Settings, get_settings
from app.container import Container
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.middleware import RequestContextMiddleware

logger = logging.getLogger("incidentpilot")

DESCRIPTION = """
Multi-agent incident investigation and remediation API.

* **Auth**: Better Auth JWT (`Authorization: Bearer <jwt>`, issued by the Better Auth `jwt` plugin).
* **BYOK**: each user configures their own OpenRouter key (`PUT /api/v1/settings/openrouter-key`).
* **Investigations** start with `POST /api/v1/conversations/{id}/messages` (HTTP 202) and stream progress via
  SSE at `GET /api/v1/investigations/{id}/events`.
* Errors use `{"error": {"code", "message", "details", "request_id"}}`.
* Remediation commands are suggestions and are never executed.
"""


def _operation_id(route: APIRoute) -> str:
    return route.name


def _preload_models(container: Container) -> None:
    try:
        container.embedder.embed_query("warmup")
        container.reranker.score("warmup", ["warmup"])
        logger.info("models_preloaded")
    except Exception:
        logger.exception("model_preload_failed")


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.apply_process_environment()
    configure_logging(settings.log_level, settings.log_format)
    if settings.is_production:
        problems = settings.production_problems()
        if problems:
            raise RuntimeError("Invalid production configuration: " + "; ".join(problems))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        c = app.state.container if getattr(app.state, "container", None) else Container(settings)
        app.state.container = c
        await c.startup()
        if settings.preload_models:
            asyncio.get_running_loop().run_in_executor(None, _preload_models, c)
        logger.info("startup_complete", extra={"env": settings.app_env, "version": settings.app_version})
        try:
            yield
        finally:
            logger.info("shutdown_started")
            await c.shutdown()

    docs = settings.enable_api_docs
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
        generate_unique_id_function=_operation_id,
        openapi_tags=[
            {"name": "health"}, {"name": "auth"}, {"name": "settings"}, {"name": "models"},
            {"name": "conversations"}, {"name": "attachments"}, {"name": "investigations"},
            {"name": "knowledge-base"}, {"name": "webhooks"},
        ],
    )
    if container is not None:
        app.state.container = container

    register_exception_handlers(app)
    if settings.cors_allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_allowed_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "Last-Event-ID", "X-Request-ID"],
            expose_headers=["X-Request-ID"],
            max_age=600,
        )
    app.add_middleware(RequestContextMiddleware, timeout_seconds=settings.request_timeout_seconds)

    app.include_router(health.root_router)
    v1 = APIRouter(prefix="/api/v1")
    v1.include_router(health.info_router)
    for module in (auth, settings_routes, conversations, attachments, investigations, knowledge_base, webhooks):
        v1.include_router(module.router)
    app.include_router(v1)
    return app


def run() -> None:  # pragma: no cover - used by `python -m app.main`
    import uvicorn

    s = get_settings()
    uvicorn.run("app.main:create_app", factory=True, host=s.app_host, port=s.app_port, proxy_headers=True,
                timeout_graceful_shutdown=20, workers=1)


if __name__ == "__main__":  # pragma: no cover
    run()
