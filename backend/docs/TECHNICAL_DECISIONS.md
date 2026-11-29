# Technical decisions and deviations

The specification (`IncidentPilot_Backend_Prompt.md`) is the source of truth. This file records decisions where the
spec leaves room, and **every deviation** from it, with rationale. Format: ADR-lite.

## Deviations from the specification

| # | Spec | Implementation | Why |
|---|---|---|---|
| D1 | Project root `incidentpilot-api/` | The repository root *is* the project root (same layout below it) | The repo already exists as the backend project; a nested folder would complicate Docker/Railway builds |
| D2 | RAG with LlamaIndex + LanceDB | LlamaIndex provides the document model, token-aware `SentenceSplitter` chunking and a `BaseRetriever` adapter (`LanceHybridRetriever`); storage/search uses LanceDB's native Python API directly | The LlamaIndex LanceDB vector store does not expose pre-filtered native FTS + vector + exact-code search with strict ownership filters cleanly; direct API keeps isolation auditable |
| D3 | LangChain-compatible Tavily tools | `TavilyClient` (HTTPX) wrapped as LangChain `StructuredTool`s (`tavily_search`, `tavily_extract`, `knowledge_base_search`) | Avoids an extra SDK; full control over query sanitization, timeouts and error mapping |
| D4 | Agents may use tools | Agents are specialized structured-output LLM nodes; research is executed by deterministic graph nodes driven by the planner's source choice. The LangChain tools exist and are tested for reuse | Spec allows "specialized LLM nodes"; deterministic research is cheaper, bounded and testable |
| D5 | "Development auth mechanism for tests only" | No bypass exists at all; tests sign real RS256 JWTs and inject the public key. Optional `AUTH_JWT_SECRET` (HS256) support for local/staging smoke tests | Strictly safer than a bypass; the smoke script needs a token it can mint without a running Better Auth server |
| D6 | `/info` (listed without prefix) | `GET /api/v1/info` | Spec: "All endpoints below use /api/v1 except /health and /ready" |
| D7 | Env list in §20 | Additional optional settings (pooling/TLS, timeouts, thresholds, webhook, SSE, auth leeway, recommended models…) all in `.env.example` | Required for configurability called for elsewhere in the spec |
| D8 | Attachment processing events | Text extraction + redaction at upload; the investigation job builds the digest and emits `attachment.processing/processed` | Upload-time validation gives immediate errors; the job still reports processing progress |
| D9 | "Detect interrupted jobs after restarts and mark appropriately" | Marked `failed` with `error_code=interrupted` (no automatic resume) | Re-running LLM work silently could duplicate cost; users resubmit explicitly |
| D10 | Follow-up questions | Each message runs the full graph with bounded context; report has `follow_up_answer` when the analyzer detects a follow-up | Keeps one consistent pipeline and contract; avoids a seventh agent |
| D11 | `DEFAULT_MODEL=` (empty) | Empty → `RECOMMENDED_LIGHT_MODEL` (`openai/gpt-4o-mini`, verified present in the live catalog on 2026-11-28) | A default must exist for agents to inherit |
| D12 | Supabase Auth (Google/GitHub OAuth) as identity provider; `POST /auth/sync` | **Better Auth** (frontend-hosted) with its `jwt` plugin; the API verifies its JWTs via JWKS. `POST /auth/sync` removed: the user row is created/refreshed on any authenticated request and `last_login_at` is refreshed at most hourly. `role == authenticated` check dropped (Supabase-specific); `InfoOut.auth_oauth_providers` removed; `AUTH_AUDIENCE` required in production | The frontend already uses Better Auth, so Supabase Auth would be a second identity system. No frontend or deployed users existed yet, so the v1 contract change (removing `/auth/sync`) breaks no client. Database hosting is still independent of auth |

## Decisions

**T1 – Modular monolith, single worker.** In-process `JobRunner` + `EventBus`. SSE streams always read events from
PostgreSQL so a later move to `LISTEN/NOTIFY` or a queue is local to `events/` and `services/jobs.py`.

**T2 – Portable column types.** `Uuid`, `UTCDateTime` (tz-aware on every backend) and `JSON` with a JSONB variant on
PostgreSQL. Tests run on SQLite for speed and on PostgreSQL via `TEST_DATABASE_URL`; migrations target PostgreSQL.

**T3 – `DATABASE_URL` translation.** libpq params (`sslmode`, `channel_binding`, `pgbouncer`) are stripped and mapped to
asyncpg `ssl` contexts; remote hosts default to TLS `require`; prepared statement caches are disabled for
transaction poolers (port 6543 / `pooler` host / `pgbouncer=true`).

**T4 – Structured outputs.** `with_structured_output` with a JSON-schema *dict* and `strict=False` (portable across
OpenRouter providers), `provider.require_parameters=true` so OpenRouter routes to providers supporting it; fallback
to function calling, then prompt-and-parse with one repair turn. Capabilities come from the live catalog.

**T5 – Report assembly.** The Report Builder LLM writes only the narrative (title, summary, uncertainty, follow-up
answer); citations, sufficiency, limitations and Markdown are assembled deterministically → no hallucinated
structure, consistent output.

**T6 – Rank fusion.** Reciprocal Rank Fusion (k=60) merges vector, BM25 and exact-code lists, and KB with web, so raw
scores from different systems are never compared. The cross-encoder logit is mapped through a sigmoid to (0,1)
for thresholding.

**T7 – Threshold tuning (measured, not assumed).** `scripts/run_evaluation.py` with the real models over the curated
KB and the 6 scenarios (2026-11-28): relevant chunks' reranker score min **0.192**, median **0.9993**; irrelevant
median **0.0001**, max **0.881** (a related doc); the no-answer scenario's best chunk **0.0008**. Default
`RAG_MIN_RELEVANCE_SCORE=0.02` keeps all relevant chunks and removes clearly unrelated ones (favouring recall;
the evaluator judges relevance afterwards). Re-tune when the corpus grows.

**T8 – Exact error codes.** A curated regex extractor (`rag/error_codes.py`) feeds the analyzer and indexes chunk
codes as `|CODE|` strings for exact `LIKE` lookups, complementing BM25 tokenization that splits `ORA-12541`.

**T9 – Redaction before everything.** Pattern-based, conservative; applied at ingestion boundaries rather than at
prompt time so stored derived text is already safe.

**T10 – Webhook SSRF.** Resolve → validate all addresses → connect to the validated IP with the original `Host` and TLS
SNI (`httpx` `sni_hostname` extension; verified against a real HTTPS host) → no redirects. Defeats DNS rebinding.

**T11 – Local models without NLTK data.** LlamaIndex's default sentence tokenizer loads NLTK data, and the pinned NLTK
rejects hard-linked files (uv's default link mode). A regex sentence splitter is passed to `SentenceSplitter`; Docker
uses `UV_LINK_MODE=copy`.

**T12 – Model cache via `HF_HOME`.** Models load with the standard HF cache layout (`$HF_HOME/hub`) so
`scripts/download_models.py`, build-time preloading and runtime share the cache.

**T13 – LanceDB table per dimension.** `kb_chunks_<dim>`: switching to an embedding model with another dimension
creates a new table (reindex/seed required) instead of corrupting the existing one.

**T14 – Dependency pinning.** `pyproject.toml` declares minimums; `uv.lock` pins exact versions (fastapi 0.165,
pydantic 2.14, SQLAlchemy 2.1, langchain-core/openai 1.8, langgraph 1.2, llama-index-core 0.14, lancedb 0.41,
sentence-transformers 6.3, torch 2.15 CPU). APIs were verified by introspection against the installed versions.
Torch resolves from the PyTorch CPU index on Linux/Windows.

## D-Tavily-BYOK: web research uses each user's own Tavily key

The server-wide `TAVILY_API_KEY` was removed. Users store an encrypted Tavily key (`PUT /api/v1/settings/tavily-key`, plus `DELETE` and `POST …/test`; migration 0002 adds `user_settings.encrypted_tavily_key`, `tavily_key_hint`, `tavily_key_validated_at`), exactly like the OpenRouter key. `Container.tavily_for(key)` builds a per-user `TavilyClient` over a shared HTTP client; with no key, web research is skipped and the report is built from the knowledge base and attachments. `GET /info` `web_research_available` now means *enabled on the server* (`WEB_RESEARCH_ENABLED`). Additive API change: `SettingsOut.tavily_key`.

## Slack incoming webhooks

Extends the original generic webhook scope with Slack and GovSlack incoming webhooks. The Slack destination
kind uses the existing user-approved delivery flow, retry policy and delivery history. Migration `0003`
defaults existing rows to generic and adds encrypted storage for Slack URLs. Use a persistent
`APP_ENCRYPTION_KEY` to keep stored credentials usable across restarts.
The webhook transport dials pinned IPs directly and opens a fresh TLS connection to authenticate
the destination hostname on each request.
