<img src="../assets/icon.svg" width="64" height="64" alt="">

# IncidentPilot AI – Backend API

> Part of the IncidentPilot monorepo (see the [root README](../README.md)). Run every command in this file from
> the `backend/` folder.

Multi-agent incident investigation and remediation REST API (Python 3.12, FastAPI, LangGraph, LlamaIndex +
LanceDB, OpenRouter BYOK, Better Auth JWTs, PostgreSQL). Packaged as a CPU-only Docker image. The TypeScript
frontend is a separate project.

**What it does:** users describe an incident and attach logs (`.log .txt .md .json .csv .pdf`). Six agents –
Incident Analyzer, Research Planner, Root Cause Investigator, Remediation Agent, Evaluation Agent, Report Builder –
analyse the redacted logs, run hybrid retrieval over shared and private knowledge bases plus optional Tavily web
research, loop when evidence is insufficient (bounded), and return a cited structured report with diagnostics,
remediation, verification, rollback and remaining uncertainty. Progress streams over SSE. Reports can be sent to
n8n or any webhook. **Remediation commands are suggestions only and are never executed.**

## Run with Docker
```bash
cp .env.example .env      # fill DATABASE_URL, AUTH_ISSUER, AUTH_AUDIENCE, AUTH_JWKS_URL, APP_ENCRYPTION_KEY, CORS_ALLOWED_ORIGINS
docker build -t incidentpilot-api .
docker run --rm --env-file .env incidentpilot-api migrate
docker run --env-file .env -p 8000:8000 -v incidentpilot-data:/data incidentpilot-api
# or with a bundled PostgreSQL:
docker compose -f compose.yaml -f compose.local-db.yaml up --build
```
Then open `http://localhost:8000/docs`. Seed the shared knowledge base with
`docker run --rm --env-file .env -v incidentpilot-data:/data incidentpilot-api seed --prune`.

## Develop
```bash
uv sync && uv run pytest
uv run uvicorn app.main:create_app --factory --reload
```
See **[AGENTS.md](AGENTS.md)** for the full developer guide and the documentation map (architecture, API contract,
authentication, SSE events, deployment, business rules, decisions, progress and known issues in `docs/`).

## API at a glance
`/health` · `/ready` · `/api/v1/info` · `/api/v1/auth/me` · `/api/v1/settings` (+ `openrouter-key`, `agents`) ·
`/api/v1/models` · `/api/v1/conversations` (+ `messages` → 202 investigation) · `/api/v1/attachments` ·
`/api/v1/investigations` (+ `result`, `events` SSE, `event-history`, `cancel`) · `/api/v1/knowledge-base`
(`stats`, `documents`, `reindex`, `search`) · `/api/v1/webhooks` (+ `test`, `deliveries`) ·
`/api/v1/investigations/{id}/webhooks/{webhook_id}/send`. Full contract: [docs/API_CONTRACT.md](docs/API_CONTRACT.md),
machine-readable: [docs/openapi.json](docs/openapi.json).
