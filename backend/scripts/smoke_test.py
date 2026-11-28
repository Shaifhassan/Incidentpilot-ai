"""End-to-end smoke test against a running API (local, Docker or cloud).

Mints an HS256 token with AUTH_JWT_SECRET (shared-secret mode), so only use it against a deployment
configured with that secret, e.g. a local/staging instance. With --openrouter-key it runs a real
investigation; otherwise it verifies the failure path with an invalid key.

Usage:
  uv run python scripts/smoke_test.py --base-url http://127.0.0.1:8000 --jwt-secret <secret> \
      --issuer <AUTH_ISSUER> --audience <AUTH_AUDIENCE>
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx
import jwt

ROOT = Path(__file__).resolve().parents[1]


def token(secret: str, issuer: str, audience: str, sub: str) -> str:
    now = int(time.time())
    return jwt.encode({"sub": sub, "id": sub, "aud": audience, "iss": issuer, "iat": now, "exp": now + 3600,
                       "email": f"{sub}@example.com", "name": "Smoke Test"},
                      secret, algorithm="HS256")


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"[{'PASS' if ok else 'FAIL'}] {label} {detail}")
    if not ok:
        sys.exit(1)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--jwt-secret", required=True)
    p.add_argument("--issuer", required=True)
    p.add_argument("--audience", required=True)
    p.add_argument("--openrouter-key", default=None)
    p.add_argument("--model", default=None)
    p.add_argument("--scenario", default="oracle_connection")
    args = p.parse_args()

    h = {"Authorization": f"Bearer {token(args.jwt_secret, args.issuer, args.audience, 'smoke-user')}"}
    c = httpx.Client(base_url=args.base_url, timeout=120)
    check("health", c.get("/health").json()["status"] == "ok")
    ready = c.get("/ready")
    check("ready", ready.status_code == 200, ready.text)
    info = c.get("/api/v1/info").json()
    check("info", info["name"] == "IncidentPilot AI", f"embedding={info['embedding_model']}")
    check("auth required", c.get("/api/v1/auth/me").status_code == 401)
    user = c.get("/api/v1/auth/me", headers=h).json()
    check("auth me", user["external_id"] == "smoke-user")

    models = c.get("/api/v1/models", params={"structured_output": True}, headers=h)
    check("model catalog", models.status_code == 200 and models.json()["total"] > 0,
          f"{models.json().get('total')} models")

    stats = c.get("/api/v1/knowledge-base/stats", headers=h).json()
    check("kb stats", stats["documents_total"] >= 1, json.dumps(stats["documents_by_status"]))
    search = c.post("/api/v1/knowledge-base/search", json={"query": "ORA-12541 TNS:no listener"}, headers=h).json()
    top = search["hits"][0] if search["hits"] else {}
    check("kb hybrid search", bool(top) and "listener" in top.get("title", "").lower(),
          f"top={top.get('title')} rerank={top.get('rerank_score')} matched_by={top.get('matched_by')}")

    key = args.openrouter_key or "sk-or-v1-invalid-smoke-test-key-000000"
    put = c.put("/api/v1/settings/openrouter-key", json={"api_key": key, "validate_key": bool(args.openrouter_key)},
                headers=h)
    check("store key", put.status_code == 200 and key not in put.text)
    if args.model:
        c.patch("/api/v1/settings", json={"default_model": args.model}, headers=h)

    conv = c.post("/api/v1/conversations", json={"title": "smoke"}, headers=h).json()
    folder = ROOT / "sample_incidents" / args.scenario
    ids = []
    for path in sorted(folder.iterdir()):
        if path.name == "description.md":
            continue
        up = c.post("/api/v1/attachments", files={"file": (path.name, path.read_bytes(), "text/plain")},
                    data={"conversation_id": conv["id"]}, headers=h)
        check(f"upload {path.name}", up.status_code == 201, f"redactions={up.json().get('redaction_count')}")
        ids.append(up.json()["id"])
    accepted = c.post(f"/api/v1/conversations/{conv['id']}/messages",
                      json={"content": (folder / "description.md").read_text(), "attachment_ids": ids}, headers=h)
    check("submit message (202)", accepted.status_code == 202, accepted.text[:200])
    inv = accepted.json()["investigation_id"]

    events = []
    with c.stream("GET", f"/api/v1/investigations/{inv}/events", headers=h, timeout=None) as stream:
        for line in stream.iter_lines():
            if line.startswith("event:"):
                events.append(line.split(":", 1)[1].strip())
                print("   sse:", events[-1])
    status = c.get(f"/api/v1/investigations/{inv}", headers=h).json()
    if args.openrouter_key:
        check("investigation completed", status["status"] == "completed", json.dumps(status)[:300])
        result = c.get(f"/api/v1/investigations/{inv}/result", headers=h).json()
        print(result["markdown"][:3000])
    else:
        check("invalid key -> failed safely", status["status"] == "failed" and status["error_code"].startswith("provider"),
              f"{status['error_code']}: {status['error_message']}")
    check("sse terminal event", events[-1] in ("investigation.completed", "investigation.failed"))
    print("smoke test passed")


if __name__ == "__main__":
    main()
