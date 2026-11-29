# Implementation progress

_Last updated: 2026-11-28 · Version 0.1.0 · All six milestones delivered._

Keep this file current after every change: completed tasks, verification evidence, pending work, next steps.

## 2026-11-29 Slack incoming webhooks

Added Slack test messages and approved report delivery. Migration `0003` defaults existing destinations
to generic and adds encrypted Slack URL storage. Regenerated OpenAPI.
Backend tests passed (102 passed, 1 PostgreSQL-only test skipped), as did Ruff.
Verified migration `0003` against an isolated legacy SQLite webhook table and rendered PostgreSQL SQL.
A live PostgreSQL migration and Slack workspace delivery remain unverified.

## Plan (spec §25) and status

| Milestone | Scope | Status | Verification |
|---|---|---|---|
| M1 Foundation | FastAPI app factory, config, PostgreSQL (async SQLAlchemy, URL/TLS/pooler handling), 10 ORM entities, Alembic `0001`, JWT auth (Better Auth since D12; originally Supabase) + get-or-create users, health/ready/info, error format, request ids, logging, Docker foundation | ✅ Done | `test_health_auth.py`, `test_core_utils.py` (DB URLs), `test_migrations.py` (upgrade → `alembic check` → downgrade on PG 17) |
| M2 Models | OpenRouter client (catalog, key validation), Model Manager (per-user key, default + per-agent overrides, temperature/max tokens/timeouts, capability-based structured output, error translation), settings/key/agents/models endpoints, encrypted key storage | ✅ Done | `test_settings_models.py`; live catalog (448 models) and live invalid-key path via `scripts/smoke_test.py` |
| M3 RAG | Parsing (md/txt/log/csv/json/pdf), LlamaIndex chunking (512/50), bge-small embeddings, LanceDB store with owner pre-filters, vector + BM25 + exact codes, RRF, dedupe, cross-encoder rerank, threshold, KB routes, seed script, LlamaIndex retriever + LangChain KB tool | ✅ Done | `test_rag.py`; `scripts/run_evaluation.py` with real models; seed idempotency + orphan pruning |
| M4 Agents/graph | Six agents with structured outputs + post-processing, typed state, LangGraph workflow with parallel KB/web research, merge/dedupe/rerank, conditional bounded retry, report assembly + Markdown, Tavily tools | ✅ Done (fake LLM) | `test_agents_graph.py` |
| M5 Conversations/jobs/SSE | Conversations/messages, attachments (validation, extraction, redaction, digest), in-process job runner, cancellation, timeouts, restart recovery, persisted events, SSE replay/heartbeat | ✅ Done | `test_investigations_api.py`, `test_attachments_ownership.py`; live SSE via smoke test |
| M6 Webhooks/docs/Docker | Webhooks (CRUD, test, send, history, HMAC, SSRF guard + DNS pinning, retries), sample incidents, evaluation set, OpenAPI export, docs, Docker image + compose, validation | ✅ Done | `test_webhooks.py`; container `healthy`, smoke test passed in Docker |

## Verification log (2026-11-28)
* `pytest`: **99 passed, 1 skipped** on SQLite (the skip is the PostgreSQL-only migration test); **100 passed** with
  `TEST_DATABASE_URL=postgresql://…@127.0.0.1:5433/…` (PostgreSQL 17).
* `ruff check app tests scripts migrations`: clean.
* `alembic upgrade head` / `alembic check` (no drift) / `downgrade base` on PostgreSQL 17.
* Retrieval evaluation, real models (`evaluations/results/20261128T115142Z.json`, not committed): hit@1 = 1.0,
  hit@3 = 1.0, MRR = 1.0 over 5 scored cases; relevant reranker score min 0.192 / median 0.9993, irrelevant median
  0.0001; no-answer case best score 0.0008. Offline (hash/lexical) run: hit@1 = 1.0, MRR = 1.0.
* Live local server (Windows, real models, PG 17, HS256 auth): `scripts/smoke_test.py` passed – health/ready/info,
  auth sync, live OpenRouter catalog, KB hybrid search (`matched_by` vector+keyword+error_code, rerank 0.9999),
  uploads with redaction, 202 submission, live SSE, invalid key → `failed/provider_auth_failed`.
* Docker (final image): `docker build` OK (2.1 GB); `docker compose -f compose.yaml -f compose.local-db.yaml up` on a
  **fresh volume** → migrations, model download into the volume and seed (11 documents) inside the container,
  healthcheck `healthy` after ~40 s, non-root uid 10001, `/docs` 200, smoke test passed against the container;
  memory 732 MiB with models loaded; `docker stop` → graceful shutdown, exit code 0 in 2.3 s.
* Webhook DNS pinning verified against a real HTTPS host (pinned IP + Host + SNI → 200).

## Issues found and fixed during verification
* Line count off by one for files ending in a newline.
* Front-matter title ignored when the uploader left the title empty.
* Redaction missed `mysql -p'pw'`, `sshpass -p pw` and prefixed keys such as `DB_PASSWORD=` (found by the Docker
  smoke test on `docker-inspect.json`).
* HF cache path mismatch (`cache_folder` vs `HF_HOME/hub`).
* Orphaned LanceDB vectors after a database reset → `seed --prune` removes them.
* Compose `APP_PORT` changed the container port → separate `HOST_PORT`.
* Queued-cancel test was timing-dependent → made deterministic with a gated fake LLM.
* SSE race: the status is committed just before the terminal event is emitted, so a stream polling in between
  closed without `investigation.completed`. The stream now waits up to 5 s for the terminal event
  (regression test `test_sse_waits_for_terminal_event_after_terminal_status`).

## Pending / not verified (see KNOWN_ISSUES.md)
1. Real end-to-end LLM investigations and the LLM evaluation (`scripts/run_evaluation.py --llm`) – needs an
   OpenRouter key. **First thing to do when a key is available**; record the results here.
2. Real Tavily web research (needs `TAVILY_API_KEY`).
3. Real Better Auth `jwt` plugin JWKS verification and sign-in round trip with the frontend (auth was switched
   from Supabase to Better Auth, see D12; the frontend does not exist yet).
4. Cloud deployment (Railway/Render) and managed PostgreSQL (Neon/Supabase) integration run.

## Suggested next steps
1. Run the LLM evaluation with a light and a strong model; tune prompts and `RAG_MIN_RELEVANCE_SCORE` on results.
2. Deploy to Railway with a `/data` volume; run `scripts/smoke_test.py` against it (staging with HS256) or test
   via the frontend with real Better Auth tokens.
3. Optional hardening: per-user rate limiting, TTL cleanup for unbound attachments, PostgreSQL `LISTEN/NOTIFY`
   for multi-replica SSE, queue-backed job runner, S3 storage backend.
4. Grow the knowledge base (more technologies) and the evaluation set; re-run the retrieval evaluation.
