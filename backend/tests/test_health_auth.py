from __future__ import annotations

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.config import Settings
from app.main import create_app
from tests.conftest import _PRIVATE_KEY, AUDIENCE, ISSUER, auth, make_token


async def test_health_ready_info(client):
    assert (await client.get("/health")).json()["status"] == "ok"
    ready = await client.get("/ready")
    assert ready.status_code == 200, ready.text
    assert {c["name"] for c in ready.json()["checks"]} == {"database", "attachment_storage", "vector_store"}
    info = (await client.get("/api/v1/info")).json()
    assert info["embedding_model"].startswith("hashing")
    assert len(info["agents"]) == 6
    assert ".pdf" in info["allowed_attachment_extensions"]


async def test_request_id_and_security_headers(client):
    resp = await client.get("/health", headers={"X-Request-ID": "abcdef123456"})
    assert resp.headers["X-Request-ID"] == "abcdef123456"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"


async def test_openapi_contract_covers_spec_endpoints(client):
    spec = (await client.get("/openapi.json")).json()
    expected = {
        ("get", "/health"), ("get", "/ready"), ("get", "/api/v1/info"), ("get", "/api/v1/auth/me"),
        ("get", "/api/v1/settings"), ("patch", "/api/v1/settings"),
        ("put", "/api/v1/settings/openrouter-key"), ("delete", "/api/v1/settings/openrouter-key"),
        ("post", "/api/v1/settings/openrouter-key/test"), ("get", "/api/v1/models"),
        ("get", "/api/v1/settings/agents"), ("put", "/api/v1/settings/agents"),
        ("get", "/api/v1/conversations"), ("post", "/api/v1/conversations"),
        ("get", "/api/v1/conversations/{conversation_id}"), ("patch", "/api/v1/conversations/{conversation_id}"),
        ("delete", "/api/v1/conversations/{conversation_id}"),
        ("get", "/api/v1/conversations/{conversation_id}/messages"),
        ("post", "/api/v1/conversations/{conversation_id}/messages"),
        ("post", "/api/v1/attachments"), ("get", "/api/v1/attachments/{attachment_id}"),
        ("delete", "/api/v1/attachments/{attachment_id}"), ("get", "/api/v1/attachments/{attachment_id}/download"),
        ("get", "/api/v1/investigations"), ("get", "/api/v1/investigations/{investigation_id}"),
        ("get", "/api/v1/investigations/{investigation_id}/result"),
        ("get", "/api/v1/investigations/{investigation_id}/events"),
        ("get", "/api/v1/investigations/{investigation_id}/event-history"),
        ("post", "/api/v1/investigations/{investigation_id}/cancel"),
        ("get", "/api/v1/knowledge-base/stats"), ("get", "/api/v1/knowledge-base/documents"),
        ("post", "/api/v1/knowledge-base/documents"), ("get", "/api/v1/knowledge-base/documents/{document_id}"),
        ("delete", "/api/v1/knowledge-base/documents/{document_id}"),
        ("post", "/api/v1/knowledge-base/documents/{document_id}/reindex"), ("post", "/api/v1/knowledge-base/search"),
        ("get", "/api/v1/webhooks"), ("post", "/api/v1/webhooks"), ("patch", "/api/v1/webhooks/{webhook_id}"),
        ("delete", "/api/v1/webhooks/{webhook_id}"), ("post", "/api/v1/webhooks/{webhook_id}/test"),
        ("get", "/api/v1/webhooks/{webhook_id}/deliveries"),
        ("post", "/api/v1/investigations/{investigation_id}/webhooks/{webhook_id}/send"),
    }
    actual = {(m, p) for p, ops in spec["paths"].items() for m in ops}
    assert expected <= actual
    op_ids = [op["operationId"] for ops in spec["paths"].values() for op in ops.values()]
    assert len(op_ids) == len(set(op_ids))  # unique, stable ids for TS client generation
    assert "ErrorResponse" in spec["components"]["schemas"]
    assert "IncidentReport" in spec["components"]["schemas"]


async def test_cors_preflight(client):
    resp = await client.options("/api/v1/conversations", headers={
        "Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization"})
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"
    bad = await client.options("/api/v1/conversations", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


async def test_missing_token_is_401_with_error_body(client):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    body = resp.json()["error"]
    assert body["code"] == "unauthenticated" and body["request_id"]


@pytest.mark.parametrize(
    "kwargs, code",
    [
        ({"exp_delta": -3600}, "token_expired"),
        ({"aud": "wrong"}, "invalid_token"),
        ({"iss": "https://evil.example"}, "invalid_token"),
        ({"key": rsa.generate_private_key(public_exponent=65537, key_size=2048)}, "invalid_token"),
        ({"key": "shared-secret-shared-secret-shared-secret", "alg": "HS256"}, "invalid_token"),
    ],
)
async def test_invalid_tokens_rejected(client, kwargs, code):
    resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {make_token(**kwargs)}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == code


async def test_malformed_token(client):
    resp = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert resp.status_code == 401


async def test_token_without_subject_rejected(client):
    now = int(time.time())
    token = jwt.encode({"aud": AUDIENCE, "iss": ISSUER, "iat": now, "exp": now + 3600}, _PRIVATE_KEY, algorithm="RS256")
    resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401 and resp.json()["error"]["code"] == "invalid_token"


async def test_first_request_creates_user_and_later_requests_update_profile(client):
    first = await client.get("/api/v1/auth/me", headers=auth("user-z", name="Zed", provider="google"))
    assert first.status_code == 200
    body = first.json()
    assert body["external_id"] == "user-z" and body["display_name"] == "Zed" and body["auth_provider"] == "google"
    assert body["avatar_url"] == "https://img.example.com/a.png" and body["last_login_at"]
    again = await client.get("/api/v1/auth/me", headers=auth("user-z", name="Zed Two"))
    assert again.json()["id"] == body["id"] and again.json()["display_name"] == "Zed Two"
    assert again.json()["last_login_at"] == body["last_login_at"]  # refreshed at most hourly


def test_production_config_requires_secrets(tmp_path):
    settings = Settings(_env_file=None, app_env="production", database_url="", embedding_backend="hash")
    with pytest.raises(RuntimeError) as err:
        create_app(settings)
    message = str(err.value)
    assert "DATABASE_URL" in message and "AUTH_ISSUER" in message and "APP_ENCRYPTION_KEY" in message
    assert "AUTH_AUDIENCE" in message
    assert "test-only" in message
