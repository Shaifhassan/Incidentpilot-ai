"""Tavily Search / Extract client (HTTPX). Queries are sanitized before leaving the service."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

import httpx

from app.config import Settings
from app.core.errors import ProviderAuthError, ProviderError, ProviderTimeoutError
from app.core.redaction import sanitize_search_query
from app.core.timeutil import utcnow
from app.providers.openrouter import raise_for_provider_status

logger = logging.getLogger("incidentpilot.tavily")

OFFICIAL_DOC_DOMAINS = (
    "docs.oracle.com", "oracle.com", "docs.docker.com", "docker.com", "nginx.org", "docs.nginx.com",
    "kernel.org", "man7.org", "kubernetes.io", "postgresql.org", "learn.microsoft.com", "docs.aws.amazon.com",
    "cloud.google.com", "redhat.com", "access.redhat.com", "ubuntu.com", "debian.org", "python.org",
    "nodejs.org", "redis.io", "mysql.com", "dev.mysql.com", "elastic.co", "apache.org", "spring.io",
    "github.com", "openjdk.org", "systemd.io", "haproxy.org", "envoyproxy.io", "prometheus.io",
)


def is_official(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in OFFICIAL_DOC_DOMAINS)


@dataclass(slots=True)
class WebResult:
    title: str
    url: str
    content: str
    score: float | None
    retrieved_at: datetime = field(default_factory=utcnow)
    source_type: str = "web"
    official: bool = False
    query: str = ""


class TavilyClient:
    """Bound to ONE user's key (bring-your-own-key); there is no server-wide Tavily key."""

    def __init__(self, settings: Settings, api_key: str | None = None, http: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self._key = api_key or None
        self._owns_http = http is None
        self._http = http or httpx.AsyncClient(timeout=httpx.Timeout(settings.tavily_timeout_seconds, connect=10))
        self.base_url = settings.tavily_base_url.rstrip("/")

    @property
    def configured(self) -> bool:
        return bool(self._key) and self.settings.web_research_enabled

    async def aclose(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    async def validate(self) -> bool:
        """True if Tavily accepts the key (one minimal search); False if it rejects it. Other errors propagate."""
        try:
            await self._post("/search", {"query": "connection test", "max_results": 1, "search_depth": "basic"})
        except ProviderAuthError:
            return False
        return True

    async def _post(self, path: str, body: dict) -> dict:
        if not self._key:
            raise ProviderError("Web research is not configured", code="web_research_unavailable")
        try:
            resp = await self._http.post(
                f"{self.base_url}{path}", json=body, headers={"Authorization": f"Bearer {self._key}"}
            )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Web research timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("Web research provider is unreachable") from exc
        raise_for_provider_status(resp.status_code, "Tavily")
        return resp.json()

    async def search(self, query: str, max_results: int | None = None) -> list[WebResult]:
        safe_query = sanitize_search_query(query)
        if len(safe_query) < 3:
            return []
        data = await self._post(
            "/search",
            {
                "query": safe_query,
                "search_depth": self.settings.tavily_search_depth,
                "max_results": max_results or self.settings.tavily_max_results,
                "include_answer": False,
                "include_raw_content": False,
                "topic": "general",
            },
        )
        results = []
        for item in data.get("results") or []:
            url = str(item.get("url") or "")
            if not url.startswith(("http://", "https://")):
                continue
            results.append(
                WebResult(
                    title=str(item.get("title") or url)[:300],
                    url=url,
                    content=str(item.get("content") or "")[:4000],
                    score=item.get("score"),
                    official=is_official(url),
                    query=safe_query,
                )
            )
        # Prefer official documentation while keeping provider order otherwise.
        results.sort(key=lambda r: (not r.official,))
        return results

    async def extract(self, urls: list[str]) -> dict[str, str]:
        urls = [u for u in urls if u.startswith(("http://", "https://"))][:5]
        if not urls:
            return {}
        data = await self._post("/extract", {"urls": urls, "extract_depth": "basic"})
        return {
            str(item.get("url")): str(item.get("raw_content") or "")[:8000]
            for item in data.get("results") or []
            if item.get("url")
        }
