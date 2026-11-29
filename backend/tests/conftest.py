"""Test fixtures.

* Database: SQLite (aiosqlite) by default; set TEST_DATABASE_URL to run against PostgreSQL.
* Auth: real RS256 JWTs signed with a generated key; the verifier gets the public key injected.
* External services (OpenRouter, Tavily, webhook destinations, DNS) are mocked deterministically.
* Embeddings/reranking use the offline hash/lexical backends (no model downloads).
"""

from __future__ import annotations

import asyncio
import os
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import jwt
import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric import rsa

from app.auth.jwt import TokenVerifier
from app.config import Settings
from app.container import Container
from app.database.base import Base
from app.database.session import Database
from app.main import create_app
from app.providers.openrouter import OpenRouterClient
from tests.fakes import FakeTavily, ScriptedLLM

ISSUER = "https://app.example.com"
AUDIENCE = "https://app.example.com"
VALID_OR_KEY = "sk-or-v1-validtestkey1234567890"

_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PUBLIC_KEY = _PRIVATE_KEY.public_key()


def make_token(sub: str = "user-a", *, email: str | None = "a@example.com", exp_delta: int = 3600,
               aud: str = AUDIENCE, iss: str = ISSUER, key=None, alg: str = "RS256",
               name: str = "Alice", provider: str | None = None) -> str:
    """Token shaped like a Better Auth ``jwt`` plugin payload (user fields + ``sub``)."""
    now = int(time.time())
    claims = {"sub": sub, "id": sub, "aud": aud, "iss": iss, "iat": now, "exp": now + exp_delta,
              "email": email, "name": name, "image": "https://img.example.com/a.png", "emailVerified": True}
    if provider:
        claims["provider"] = provider
    return jwt.encode(claims, key or _PRIVATE_KEY, algorithm=alg)


def auth(sub: str = "user-a", **kw) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(sub, **kw)}"}


MODELS_PAYLOAD = {
    "data": [
        {"id": "openai/gpt-4o-mini", "name": "GPT-4o mini", "context_length": 128000,
         "pricing": {"prompt": "0.00000015", "completion": "0.0000006"},
         "supported_parameters": ["tools", "structured_outputs", "response_format", "temperature"],
         "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]},
         "top_provider": {"max_completion_tokens": 16384}},
        {"id": "anthropic/claude-sonnet-4.5", "name": "Claude Sonnet 4.5", "context_length": 200000,
         "pricing": {"prompt": "0.000003", "completion": "0.000015"},
         "supported_parameters": ["tools", "temperature"],
         "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]}},
        {"id": "meta/tiny-free", "name": "Tiny Free", "context_length": 8000,
         "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": ["temperature"],
         "architecture": {"output_modalities": ["text"]}},
        {"id": "image/gen-only", "name": "Image Gen", "pricing": {"prompt": "0", "completion": "0"},
         "architecture": {"output_modalities": ["image"]}},
    ]
}


def openrouter_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json=MODELS_PAYLOAD)
    if request.url.path.endswith("/key"):
        if request.headers.get("authorization") == f"Bearer {VALID_OR_KEY}":
            return httpx.Response(200, json={"data": {"label": "test", "limit": 10.0, "usage": 1.5,
                                                      "limit_remaining": 8.5, "is_free_tier": False}})
        return httpx.Response(401, json={"error": {"message": "bad key"}})
    return httpx.Response(404)


class WebhookRecorder:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.statuses: list[int] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        status = self.statuses.pop(0) if self.statuses else 200
        if status in (301, 302):
            return httpx.Response(status, headers={"Location": "http://169.254.169.254/latest"})
        return httpx.Response(status, json={"ok": status < 300})


async def public_resolver(host: str, port: int) -> list[str]:
    table = {"hooks.example.com": ["93.184.216.34"], "rebind.example.com": ["10.0.0.5"],
             "hooks.slack.com": ["93.184.216.34"],
             "n8n.example.org": ["2606:2800:220:1:248:1893:25c8:1946"]}
    if host not in table:
        raise OSError("not found")
    return table[host]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    db_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}"
    return Settings(
        _env_file=None,
        app_env="test",
        database_url=db_url,
        auth_issuer=ISSUER,
        auth_audience=AUDIENCE,
        auth_jwks_url="",
        app_encryption_key=Fernet.generate_key().decode(),
        lancedb_path=str(tmp_path / "lancedb"),
        attachment_storage_path=str(tmp_path / "attachments"),
        hf_home=str(tmp_path / "hf"),
        embedding_backend="hash",
        rerank_backend="lexical",
        rag_min_relevance_score=0.0,
        max_upload_size_mb=1,
        log_format="console",
        log_level="WARNING",
        sse_heartbeat_seconds=0.5,
        webhook_max_attempts=2,
        cors_allowed_origins=["http://localhost:3000"],
    )


@pytest.fixture
def llm() -> ScriptedLLM:
    return ScriptedLLM(["sufficient"])


@pytest.fixture
def webhook_recorder() -> WebhookRecorder:
    return WebhookRecorder()


@pytest.fixture
async def container(settings: Settings, llm: ScriptedLLM, webhook_recorder: WebhookRecorder
                    ) -> AsyncIterator[Container]:
    db = Database(settings)
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    verifier = TokenVerifier(settings, key_resolver=lambda _t: _PUBLIC_KEY, algorithms=["RS256"])
    c = Container(
        settings,
        db=db,
        token_verifier=verifier,
        openrouter=OpenRouterClient(settings, http=httpx.AsyncClient(transport=httpx.MockTransport(openrouter_handler))),
        tavily=FakeTavily(),
        webhook_http=httpx.AsyncClient(transport=httpx.MockTransport(webhook_recorder.handler)),
        dns_resolver=public_resolver,
        llm_factory=lambda api_key, default_model, model_config: llm,
    )
    await c.startup()
    yield c
    await c.jobs.shutdown(timeout=5)
    if not db.is_sqlite:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
    await c.shutdown()


@pytest.fixture
async def client(settings: Settings, container: Container) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, container=container)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


async def configure_key(client: httpx.AsyncClient, sub: str = "user-a") -> None:
    resp = await client.put("/api/v1/settings/openrouter-key", json={"api_key": VALID_OR_KEY}, headers=auth(sub))
    assert resp.status_code == 200, resp.text


async def wait_for_status(client: httpx.AsyncClient, investigation_id: str, sub: str = "user-a",
                          statuses: tuple[str, ...] = ("completed", "failed", "cancelled"), timeout: float = 20.0
                          ) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        resp = await client.get(f"/api/v1/investigations/{investigation_id}", headers=auth(sub))
        body = resp.json()
        if body["status"] in statuses:
            return body
        await asyncio.sleep(0.05)
    raise AssertionError(f"investigation did not reach {statuses}: {body}")


async def wait_document(client: httpx.AsyncClient, doc_id: str, sub: str = "user-a", timeout: float = 20.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = (await client.get(f"/api/v1/knowledge-base/documents/{doc_id}", headers=auth(sub))).json()
        if body["status"] in ("indexed", "failed"):
            return body
        await asyncio.sleep(0.05)
    raise AssertionError(f"document not indexed: {body}")


def new_uuid() -> str:
    return str(uuid.uuid4())
