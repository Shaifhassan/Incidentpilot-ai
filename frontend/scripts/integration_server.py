"""Read-only backend integration harness. Synthetic identity/providers; isolated SQLite/storage."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.pop("TEST_DATABASE_URL", None)  # Never touch an operator's configured database.

import uvicorn
from fastapi import Request
from app.main import create_app
from tests.conftest import settings as settings_fixture, container as container_fixture
from tests.conftest import WebhookRecorder, make_token
from tests.fakes import ScriptedLLM

async def main():
    with tempfile.TemporaryDirectory(prefix="incidentpilot-frontend-integration-") as directory:
        config = settings_fixture.__wrapped__(Path(directory))
        config.cors_allowed_origins = ["http://127.0.0.1:5174"]
        generator = container_fixture.__wrapped__(config, ScriptedLLM(["sufficient"]), WebhookRecorder())
        container = await anext(generator)
        app = create_app(config, container=container)
        @app.get("/api/auth/get-session")
        async def session():
            return {"user":{"id":"user-a","name":"Integration engineer","email":"a@example.com","emailVerified":True,"createdAt":"2026-01-01T00:00:00Z","updatedAt":"2026-01-01T00:00:00Z"},"session":{"id":"test-session","userId":"user-a","token":"synthetic-session","expiresAt":"2099-01-01T00:00:00Z","createdAt":"2026-01-01T00:00:00Z","updatedAt":"2026-01-01T00:00:00Z"}}
        @app.get("/api/auth/token")
        async def token():
            return {"token":make_token()}
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=18080, log_level="warning", lifespan="off"))
        try:
            await server.serve()
        finally:
            await generator.aclose()

if __name__ == "__main__":
    asyncio.run(main())
