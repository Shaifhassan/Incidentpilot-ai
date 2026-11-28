# AGENTS.md – IncidentPilot AI backend

Read this first. It is the hand-off document for any developer or coding agent; you should not need previous
chat history to continue.

> **Monorepo layout:** this project lives in `backend/` next to `frontend/` (see the root `AGENTS.md`). All paths
> and commands below are relative to `backend/`; run them from that folder.

## Project context
IncidentPilot AI is a multi-agent incident investigation and remediation SaaS. This repository is the **backend
only**: a Python 3.12 FastAPI REST API packaged as a Docker image. A separate TypeScript frontend consumes it
(OpenAPI contract in `docs/openapi.json`). Users describe incidents, attach logs, six LangGraph agents research a
shared + private knowledge base (LanceDB) and the web (Tavily), and return an evidence-backed root cause analysis
and recovery plan. Users bring their own OpenRouter key. The service **never executes remediation commands**.

* **Source of truth:** [`IncidentPilot_Backend_Prompt.md`](IncidentPilot_Backend_Prompt.md). Do not change scope
  without recording the deviation in `docs/TECHNICAL_DECISIONS.md`.
* **Status:** all six milestones delivered (v0.1.0). Unverified items (real LLM run, Tavily, real Better Auth,
  cloud deploy) are listed in `docs/IMPLEMENTATION_PROGRESS.md` → *Pending*.

## Documentation map
| Doc | Use it for |
|---|---|
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | Spec section → code → test → status matrix |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Modules, investigation lifecycle, graph, RAG pipeline, jobs/SSE |
| [docs/BUSINESS_RULES.md](docs/BUSINESS_RULES.md) | Rules the code enforces (safety, ownership, BYOK, retries, webhooks…) |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | Endpoints, examples, errors, multipart, webhook payloads |
| [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md) | Better Auth JWT verification, user creation, SSE auth |
| [docs/SSE_EVENTS.md](docs/SSE_EVENTS.md) | Event stream format and every event type |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Docker, compose, Railway/Render/VPS, DB providers, migrations, models, memory |
| [docs/TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md) | Decisions and **all deviations from the spec** |
| [docs/IMPLEMENTATION_PROGRESS.md](docs/IMPLEMENTATION_PROGRESS.md) | Milestones, verification log, pending work, next steps |
| [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) | Limitations, unverified items, fallbacks, environment gotchas |
| [docs/TESTING.md](docs/TESTING.md) | Test suite map, scenarios, evaluation method and recorded results |

## Quick start (development)
```bash
# Windows/Git Bash: export UV_LINK_MODE=copy  (NLTK rejects hard-linked files)
uv sync                                   # Python 3.12 venv in .venv from uv.lock
cp .env.example .env                      # set DATABASE_URL, AUTH_*, APP_ENCRYPTION_KEY, local paths
uv run alembic upgrade head
uv run python scripts/download_models.py  # ~220 MB into HF_HOME (optional; lazy otherwise)
uv run python scripts/seed_knowledge_base.py --prune
uv run uvicorn app.main:create_app --factory --reload --port 8000   # /docs for Swagger
uv run pytest                             # offline test suite (SQLite)
```
For local dev outside Docker point `LANCEDB_PATH`, `ATTACHMENT_STORAGE_PATH`, `HF_HOME` at e.g. `./.data/...`
(`.data/` is gitignored). A disposable PostgreSQL:
`docker run -d --name ip-pg -e POSTGRES_USER=incidentpilot -e POSTGRES_PASSWORD=incidentpilot -e POSTGRES_DB=incidentpilot -p 127.0.0.1:5433:5432 postgres:17-alpine`
(use `127.0.0.1`, not `localhost`, on Windows).

## Code map
```
app/main.py            app factory + lifespan          app/container.py   dependency container (override in tests)
app/config.py          all settings                    app/middleware.py  request id / timeout / headers
app/api/v1/*           thin routers                    app/services/*     business logic (one service per area)
app/repositories/      ownership-scoped queries        app/models/        ORM + enums
app/schemas/           API contract + report schema    app/auth/          Better Auth JWT
app/agents/            six agents + prompts            app/graph/         LangGraph state/routing/workflow
app/rag/               parsing, chunking, embeddings, LanceDB store, RRF, dedupe, rerank, pipeline
app/providers/         OpenRouter client + Model Manager   app/tools/   Tavily + LangChain tools
app/events/            persisted events, bus, SSE      app/storage/       blob storage
migrations/            Alembic (PostgreSQL)            scripts/           seed, eval, smoke test, OpenAPI export, models
knowledge_base/        curated refs + synthetic postmortems (seeded as system docs)
sample_incidents/      6 synthetic scenarios           evaluations/       dataset + results/
tests/                 100 tests; fakes in tests/fakes.py, fixtures in tests/conftest.py
```

## Working agreements (for humans and agents)
1. **Spec first.** Check `IncidentPilot_Backend_Prompt.md` and `docs/REQUIREMENTS.md` before changing behaviour.
2. **Verify before marking done.** Run `uv run pytest` (and with `TEST_DATABASE_URL` for DB changes) and
   `uv run ruff check app tests scripts migrations`. Never record metrics that were not measured.
3. **Update docs after every milestone/change:** `docs/IMPLEMENTATION_PROGRESS.md` (done/pending/next),
   `docs/KNOWN_ISSUES.md`, `docs/TECHNICAL_DECISIONS.md` (new decisions/deviations), and `docs/API_CONTRACT.md` +
   `uv run python scripts/export_openapi.py` for any API change. Keep the v1 contract additive-only.
4. **Schema changes** need an Alembic migration (`uv run alembic revision --autogenerate -m "..."` against
   PostgreSQL), reviewed by hand, and `uv run alembic check` must report no drift.
5. **Security invariants** (do not weaken): ownership-scoped repositories (404 for foreign resources), vector
   owner pre-filter, redaction before LLM/external calls, sanitized external queries, untrusted-content fencing,
   encrypted secrets never returned or logged, `requires_human_approval` on every step, no command execution,
   webhook SSRF guard + DNS pinning + no redirects, no auth bypass.
6. **Keep agents testable:** agents depend only on `StructuredLLM`; graph dependencies flow through
   `GraphContext`; services get collaborators from `Container`. Add fakes to `tests/fakes.py`.
7. **CPU work off the event loop** (`asyncio.to_thread`); single uvicorn worker.
8. Commits/PRs only when asked; never commit `.env`, keys or `.data/`.

## Key commands
| Task | Command |
|---|---|
| Tests (SQLite / PostgreSQL) | `uv run pytest` / `TEST_DATABASE_URL=postgresql://… uv run pytest` |
| Lint | `uv run ruff check app tests scripts migrations` |
| Migrate | `uv run alembic upgrade head` |
| Seed KB | `uv run python scripts/seed_knowledge_base.py --prune` |
| Retrieval eval / LLM eval | `uv run python scripts/run_evaluation.py` / `OPENROUTER_API_KEY=… … --llm` |
| Export OpenAPI | `uv run python scripts/export_openapi.py` |
| Regenerate scenarios | `uv run python scripts/generate_sample_incidents.py` |
| Docker | `docker build -t incidentpilot-api .` · `docker compose -f compose.yaml -f compose.local-db.yaml up --build` |
| Smoke test | `uv run python scripts/smoke_test.py --base-url … --jwt-secret … --issuer …` |
