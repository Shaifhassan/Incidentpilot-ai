"""Dependency container: one instance per application, built in the lifespan and overridable in tests."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import httpx

from app.agents.llm import StructuredLLM
from app.auth.jwt import TokenVerifier
from app.config import Settings
from app.core.crypto import SecretBox
from app.database.session import Database
from app.events.bus import EventBus
from app.events.emitter import EventPublisher
from app.providers.model_manager import ModelManager
from app.providers.openrouter import OpenRouterClient
from app.rag.embeddings import Embedder, build_embedder
from app.rag.pipeline import RetrievalPipeline
from app.rag.reranker import Reranker, build_reranker
from app.services.attachment_service import AttachmentService
from app.services.conversation_service import ConversationService
from app.services.investigation_service import InvestigationService
from app.services.jobs import JobRunner
from app.services.knowledge_service import KnowledgeService
from app.services.settings_service import SettingsService
from app.services.webhook_security import Resolver, default_resolver
from app.services.webhook_service import WebhookService
from app.storage.base import BlobStorage, LocalFileStorage
from app.tools.tavily import TavilyClient

logger = logging.getLogger("incidentpilot.container")

LLMFactory = Callable[[str, str | None, dict[str, Any] | None], StructuredLLM]


class Container:
    def __init__(
        self,
        settings: Settings,
        *,
        db: Database | None = None,
        token_verifier: TokenVerifier | None = None,
        storage: BlobStorage | None = None,
        embedder: Embedder | None = None,
        reranker: Reranker | None = None,
        openrouter: OpenRouterClient | None = None,
        tavily: TavilyClient | Any | None = ...,  # type: ignore[assignment]
        webhook_http: httpx.AsyncClient | None = None,
        dns_resolver: Resolver | None = None,
        llm_factory: LLMFactory | None = None,
    ) -> None:
        self.settings = settings
        self.db = db or Database(settings)
        self.secret_box = SecretBox(settings.app_encryption_key.get_secret_value() if settings.app_encryption_key else None)
        self.token_verifier = token_verifier or TokenVerifier(settings)
        self.storage = storage or LocalFileStorage(settings.attachment_storage_path)
        self.embedder = embedder or build_embedder(settings)
        self.reranker = reranker or build_reranker(settings)
        self.retrieval = RetrievalPipeline(settings, None, self.embedder, self.reranker)
        self.openrouter = openrouter or OpenRouterClient(settings)
        self.model_manager = ModelManager(settings, self.openrouter)
        # Web research is BYOK: a Tavily client is built per user key. An injected `tavily` (tests) is used as-is.
        self.tavily_http = httpx.AsyncClient(timeout=httpx.Timeout(settings.tavily_timeout_seconds, connect=10))
        self._tavily_override = None if tavily is ... else tavily
        # Pinned requests use IP URLs. Avoid proxying or reusing TLS connections across hostnames.
        self.webhook_http = webhook_http or httpx.AsyncClient(
            follow_redirects=False, trust_env=False, limits=httpx.Limits(max_keepalive_connections=0),
        )
        self.dns_resolver = dns_resolver or default_resolver
        self.llm_factory: LLMFactory = llm_factory or self.model_manager.for_user
        self.bus = EventBus()
        self.events = EventPublisher(self.db, self.bus)
        self.jobs = JobRunner({
            "investigation": settings.max_concurrent_investigations,
            "ingestion": settings.max_concurrent_ingestions,
        })
        self.settings_service = SettingsService(self)
        self.attachments = AttachmentService(self)
        self.conversations = ConversationService(self)
        self.investigations = InvestigationService(self)
        self.knowledge = KnowledgeService(self)
        self.webhooks = WebhookService(self)

    def tavily_for(self, api_key: str | None) -> TavilyClient | Any | None:
        """Tavily client for this user's key, or None when web research is unavailable for them."""
        if self._tavily_override is not None:
            return self._tavily_override
        if not api_key or not self.settings.web_research_enabled:
            return None
        return TavilyClient(self.settings, api_key, http=self.tavily_http)

    async def startup(self) -> None:
        """Mark jobs interrupted by a previous restart (single-process job runner)."""
        try:
            await self.investigations.recover_interrupted()
            await self.knowledge.recover_interrupted()
        except Exception:
            logger.exception("startup_recovery_failed")

    async def shutdown(self) -> None:
        await self.jobs.shutdown(timeout=10)
        for client in (self.webhook_http, self.openrouter, self.tavily_http):
            close = getattr(client, "aclose", None)
            if close:
                try:
                    await close()
                except Exception:  # pragma: no cover
                    pass
        await self.db.dispose()
