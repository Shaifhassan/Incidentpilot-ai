# Architecture

IncidentPilot AI API is a **modular monolith**: one FastAPI process with clearly separated packages,
in-process background jobs, PostgreSQL for state, LanceDB (embedded, on a mounted volume) for vectors and
the local filesystem for blobs. No Redis/Celery/Kafka/Kubernetes is required.

```
                      ┌────────────────────────── FastAPI (single process, 1 uvicorn worker) ───────────────────────────┐
 TS frontend ──HTTPS──►  middleware: request-id · timeout · security headers · CORS · JSON errors                      │
 (Better Auth JWT)     │  api/v1 routers ─► services ─► repositories (ownership-scoped) ─► SQLAlchemy async ─► PostgreSQL │
                      │                      │                                                                          │
                      │                      ├─► JobRunner (asyncio, semaphores) ─► InvestigationService.run            │
                      │                      │        └─► LangGraph workflow ─► agents ─► ModelManager ─► OpenRouter    │
                      │                      │                         │                                                │
                      │                      │                         ├─► RetrievalPipeline ─► LanceDB (/data/lancedb) │
                      │                      │                         └─► TavilyClient ─► Tavily (sanitized queries)   │
                      │                      ├─► EventPublisher ─► investigation_events (PG) ─► EventBus ─► SSE streams │
                      │                      ├─► LocalFileStorage (/data/attachments)                                   │
                      │                      └─► WebhookService ─► SSRF guard + DNS pin ─► n8n / any HTTP endpoint      │
                      └─────────────────────────────────────────────────────────────────────────────────────────────────┘
```

## Package map (`app/`)

| Package | Responsibility |
|---|---|
| `main.py` | App factory, lifespan (container startup/shutdown, restart recovery), OpenAPI config, router wiring |
| `config.py` | `Settings` (pydantic-settings) – every env var, production validation |
| `container.py` | Dependency container (one per app). Tests inject fakes for DB, verifier, OpenRouter, Tavily, webhook HTTP, DNS, LLM |
| `middleware.py` | Pure-ASGI request id, access log, request timeout (SSE exempt), security headers |
| `core/` | errors (machine-readable), logging (JSON + redaction), crypto (Fernet), redaction & query sanitization, context vars |
| `database/` | Declarative base, portable types (UTC datetimes, JSONB on PG), `DATABASE_URL` → asyncpg TLS/pooler config, sessions |
| `models/` | ORM entities (10 tables) and enums |
| `repositories/` | Ownership-scoped lookups (`owned_*`, `accessible_document`), pagination, user upsert |
| `schemas/` | API contract (`api.py`), structured incident report (`report.py`), events (`investigations.py`) |
| `auth/` | Better Auth JWT verification (JWKS, or optional HS256 shared secret), FastAPI dependencies incl. SSE query-token variant |
| `providers/` | `openrouter.py` (catalog, key validation) and `model_manager.py` (LangChain `ChatOpenAI` per user/agent, structured output strategy, error translation) |
| `agents/` | Six agents: prompt builders + `run()` + deterministic post-processing; shared untrusted-content fencing |
| `graph/` | `state.py` (typed state + runtime context), `routing.py` (bounded retry decision), `workflow.py` (LangGraph) |
| `rag/` | documents (parsing), ingestion (LlamaIndex chunking), embeddings, store (LanceDB), fusion (RRF), deduplication, reranker, pipeline (+ LlamaIndex retriever adapter) |
| `tools/` | Tavily client and LangChain tools (Tavily Search, Tavily Extract, Knowledge Base Search) |
| `services/` | Business logic: settings, attachments (+ log preprocessor), conversations, investigations, knowledge base, webhooks (+ SSRF guard), jobs |
| `storage/` | `BlobStorage` protocol + `LocalFileStorage` (path-traversal safe) |
| `events/` | `EventPublisher` (persist + notify), `EventBus` (in-process wake-ups), `sse.py` (replay + heartbeat stream) |
| `api/v1/` | Thin routers; all business logic lives in services |

## Investigation lifecycle

1. `POST /api/v1/conversations/{id}/messages` validates ownership, requires a stored OpenRouter key, binds
   attachments, persists the user message and an `investigations` row (`queued`), **commits**, submits a job
   and returns **202** with `events_url`/`result_url`.
2. `JobRunner` waits on the `investigation` semaphore (`MAX_CONCURRENT_INVESTIGATIONS`), then
   `InvestigationService.run` marks `running`, emits `investigation.started`, builds redacted line-referenced
   digests of each attachment (`attachment.processing/processed`), assembles bounded conversation context and runs
   the LangGraph workflow under `INVESTIGATION_TIMEOUT_SECONDS`.
3. The graph's `persist` node stores the structured report, sets `completed`, adds the assistant message
   (Markdown). The job then emits `investigation.completed`.
4. Failures map to `failed` with a safe `error_code` (`provider_*`, `timeout`, `internal_error`,
   `openrouter_key_missing`); cancellation → `cancelled`; shutdown/restart → `failed`/`interrupted`.

### LangGraph workflow (`app/graph/workflow.py`)

```
START → incident_analyzer → research_planner ─┬─► kb_research ─┐
                                               └─► web_research ┴─► merge_evidence → deduplicate_evidence
      → rerank_evidence → root_cause_investigator → remediation_agent → evaluation_agent
      → route_after_evaluation:  sufficient | !needs_more_research | exhausted | no new queries → report_builder → persist → END
                                 otherwise → research_planner (with evaluator feedback, iteration+1)
```
* State: `InvestigationState` (TypedDict of Pydantic models). Dependencies come through LangGraph's runtime
  `context` (`GraphContext`: llm, retrieval, web, reranker, emit, is_cancelled, persist, limits).
* Termination: at most `1 + max_research_retries` research rounds (default 3); recursion limit derived from it.
* Cancellation: every node checks `is_cancelled()`; task cancellation also interrupts awaits.
* Evidence ids: attachments `A1..`, knowledge base `K1..`, web `W1..`; stable across rounds; agents may only cite
  known ids (unknown ids are dropped).

### Agents

| Agent | Tier | Output schema | Deterministic post-processing |
|---|---|---|---|
| Incident Analyzer | light | `IncidentAnalysis` | merges regex-detected error codes, dedupes lists, validates evidence ids |
| Research Planner | light | `ResearchPlan` | sanitizes queries for external use, removes repeats (Jaccard ≥ 0.8), forces KB-only when web unavailable, fallback queries |
| Root Cause Investigator | strong | `RootCauseAnalysis` | drops unknown evidence ids, sorts by qualitative likelihood, caps lists |
| Remediation Agent | strong | `RemediationPlan` | `requires_human_approval=true` on every step, redacts commands, caps steps |
| Evaluation Agent | strong | `EvaluationResult` | no causes ⇒ insufficient; uncited causes cannot be "sufficient"; no research evidence ⇒ research again |
| Report Builder | light | `ReportNarrative` | report assembled deterministically (citations, sufficiency, limitations, Markdown) |

All agents call `StructuredLLM.generate(agent, system, user, schema)`. The production implementation
(`OpenRouterStructuredLLM`) chooses per model: `json_schema` (structured_outputs) → `function_calling` (tools)
→ prompt-and-parse (`json_mode` when `response_format` is supported) with one repair attempt.

## Retrieval pipeline (`app/rag/pipeline.py`)

```
queries (≤ RAG_MAX_QUERIES) ─► per query: vector search (cosine, bge-small, query instruction)  ┐
                              per query: BM25 full-text search (LanceDB native FTS)              ├─► RRF (k=60)
                              exact error-code lookup (codes parsed from queries + analysis)     ┘
   ─► top (3 × RAG_RETRIEVAL_TOP_K) ─► dedupe (chunk id, normalized hash, 5-gram Jaccard ≥ 0.85)
   ─► cross-encoder rerank (max over queries; sigmoid of logit) ─► threshold RAG_MIN_RELEVANCE_SCORE ─► top-k
```
Every query is pre-filtered with `(scope='system' OR (scope='private' AND owner_key='<user>'))` (+ optional
technology/category filters). In the graph, KB search runs **without** rerank; KB and web results are fused
(RRF), deduplicated and reranked together in `rerank_evidence` (top `INVESTIGATION_EVIDENCE_TOP_K`).

Ingestion: parse (md front matter, txt/log/csv, JSON references, PDF via pypdf) → redact → LlamaIndex
`SentenceSplitter` (token-aware with the embedding tokenizer, 512/50) → embed `title + chunk` → replace the
document's rows in LanceDB → rebuild FTS index. Table name includes the dimension (`kb_chunks_384`).

## Persistence

PostgreSQL tables: `users`, `conversations`, `messages`, `investigations`, `investigation_events`,
`attachments`, `knowledge_documents`, `user_settings`, `webhook_configs`, `webhook_deliveries` (UUID PKs, UTC
`timestamptz`, FKs with cascade/set-null, JSONB for result/options/metadata/model config, indexes on
owner/time/status). Circular FK `messages.investigation_id ↔ investigations.input_message_id` is created after
both tables in migration `0001`.

Blob layout under `ATTACHMENT_STORAGE_PATH`: `attachments/<user>/<attachment>/original.<ext>`,
`.../extracted.txt` (redacted), `knowledge/<owner|system>/<document>/original.<ext>`.

## Jobs, events and SSE

* `JobRunner` – asyncio tasks keyed by id; semaphores per kind (`investigation`, `ingestion`); `started` flag lets
  the cancel endpoint distinguish queued vs running; `shutdown()` cancels and lets bodies record `interrupted`.
* `EventPublisher.emit` – per-investigation asyncio lock, `sequence = max+1`, redacted message/metadata, commit,
  then `EventBus.publish` wakes SSE streams.
* `stream_events` – subscribe first, replay from DB (`sequence > Last-Event-ID|after_sequence`), then wait for bus
  signals or send a heartbeat comment every `SSE_HEARTBEAT_SECONDS`; closes after a terminal event.
  Events are always read from PostgreSQL, so a reconnect never loses events.

## Security architecture (summary)
See `docs/BUSINESS_RULES.md` and `docs/AUTHENTICATION.md`. Key controls: JWT verification, ownership-scoped
repositories (foreign resources → 404), vector pre-filters, Fernet-encrypted secrets, redaction before any LLM or
external call, sanitized external queries, untrusted-content fencing in prompts, SSRF guard with DNS pinning
and no redirects for webhooks, upload limits/type checks, CORS allow-list, request timeouts, safe error bodies.

## Extensibility points
* `BlobStorage` protocol → S3/GCS implementation.
* `JobRunner` interface (`submit/cancel/get/wait`) → queue-backed runner for multi-instance deployments.
* `StructuredLLM` protocol → any provider (currently OpenRouter only by requirement).
* `EventBus` → PostgreSQL `LISTEN/NOTIFY` for multi-process SSE (streams already re-read from the DB).
