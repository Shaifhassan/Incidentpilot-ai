"""OpenRouter HTTP client: model catalog discovery and API key validation.

OpenRouter is the only generative provider. Every request uses the calling user's own key (BYOK).
Keys are never logged or returned; error messages from the provider are reduced to safe summaries.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import Settings
from app.core.errors import (
    ProviderAuthError,
    ProviderError,
    ProviderQuotaError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)

logger = logging.getLogger("incidentpilot.openrouter")


@dataclass(slots=True)
class ModelInfo:
    id: str
    name: str
    description: str | None = None
    context_length: int | None = None
    max_completion_tokens: int | None = None
    prompt_price_per_token: str | None = None
    completion_price_per_token: str | None = None
    supported_parameters: list[str] = field(default_factory=list)
    input_modalities: list[str] = field(default_factory=list)
    output_modalities: list[str] = field(default_factory=list)

    @property
    def supports_tools(self) -> bool:
        return "tools" in self.supported_parameters

    @property
    def supports_structured_outputs(self) -> bool:
        return "structured_outputs" in self.supported_parameters

    @property
    def supports_response_format(self) -> bool:
        return "response_format" in self.supported_parameters

    @property
    def text_output(self) -> bool:
        return not self.output_modalities or "text" in self.output_modalities

    @property
    def is_free(self) -> bool:
        return self.prompt_price_per_token in ("0", "0.0") and self.completion_price_per_token in ("0", "0.0")

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> ModelInfo:
        pricing = raw.get("pricing") or {}
        arch = raw.get("architecture") or {}
        top = raw.get("top_provider") or {}
        return cls(
            id=str(raw.get("id")),
            name=str(raw.get("name") or raw.get("id")),
            description=(raw.get("description") or None),
            context_length=raw.get("context_length") or top.get("context_length"),
            max_completion_tokens=top.get("max_completion_tokens"),
            prompt_price_per_token=None if pricing.get("prompt") is None else str(pricing.get("prompt")),
            completion_price_per_token=None if pricing.get("completion") is None else str(pricing.get("completion")),
            supported_parameters=list(raw.get("supported_parameters") or []),
            input_modalities=list(arch.get("input_modalities") or []),
            output_modalities=list(arch.get("output_modalities") or []),
        )


@dataclass(slots=True)
class KeyInfo:
    valid: bool
    label: str | None = None
    limit: float | None = None
    usage: float | None = None
    limit_remaining: float | None = None
    is_free_tier: bool | None = None


def raise_for_provider_status(status: int, provider: str = "OpenRouter") -> None:
    if status < 400:
        return
    if status == 401 or status == 403:
        raise ProviderAuthError(f"{provider} rejected the API key")
    if status == 402:
        raise ProviderQuotaError(f"{provider} account has insufficient credits")
    if status == 429:
        raise ProviderRateLimitError(f"{provider} rate limit reached; retry later")
    if status == 408:
        raise ProviderTimeoutError(f"{provider} request timed out")
    raise ProviderError(f"{provider} returned HTTP {status}")


class OpenRouterClient:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self.base_url = settings.openrouter_base_url.rstrip("/")
        self._http = http or httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=10.0))
        self._catalog: list[ModelInfo] | None = None
        self._catalog_at: float = 0.0
        self._lock = asyncio.Lock()

    def app_headers(self) -> dict[str, str]:
        headers = {"X-Title": self.settings.app_name}
        if self.settings.openrouter_app_url:
            headers["HTTP-Referer"] = self.settings.openrouter_app_url
        return headers

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _get(self, path: str, api_key: str | None) -> httpx.Response:
        headers = self.app_headers()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        try:
            return await self._http.get(f"{self.base_url}{path}", headers=headers)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("OpenRouter request timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("OpenRouter is unreachable") from exc

    @property
    def catalog_cached_at(self) -> float | None:
        return self._catalog_at or None

    async def list_models(self, api_key: str | None = None, *, force: bool = False) -> list[ModelInfo]:
        """Fetch the model catalog (cached in-process for OPENROUTER_CATALOG_TTL_SECONDS)."""
        async with self._lock:
            fresh = time.monotonic() - self._catalog_at < self.settings.openrouter_catalog_ttl_seconds
            if self._catalog is not None and fresh and not force:
                return self._catalog
            resp = await self._get("/models", api_key)
            raise_for_provider_status(resp.status_code)
            data = resp.json().get("data") or []
            models = [ModelInfo.from_api(item) for item in data if isinstance(item, dict) and item.get("id")]
            models.sort(key=lambda m: m.id)
            self._catalog = models
            self._catalog_at = time.monotonic()
            logger.info("openrouter_catalog_refreshed", extra={"model_count": len(models)})
            return models

    async def get_model(self, model_id: str, api_key: str | None = None) -> ModelInfo | None:
        try:
            models = await self.list_models(api_key)
        except ProviderError:
            return None
        return next((m for m in models if m.id == model_id), None)

    async def validate_key(self, api_key: str) -> KeyInfo:
        resp = await self._get("/key", api_key)
        if resp.status_code == 404:  # older deployments expose /auth/key
            resp = await self._get("/auth/key", api_key)
        if resp.status_code in (401, 403):
            return KeyInfo(valid=False)
        raise_for_provider_status(resp.status_code)
        data = (resp.json() or {}).get("data") or {}
        return KeyInfo(
            valid=True,
            label=data.get("label"),
            limit=data.get("limit"),
            usage=data.get("usage"),
            limit_remaining=data.get("limit_remaining"),
            is_free_tier=data.get("is_free_tier"),
        )
