# IncidentPilot AI — Backend Engineering Specification

## 1. Role and objective
Act as a senior Python software architect, backend engineer and agentic AI engineer. Implement a complete, tested, documented, independently deployable Python REST API packaged as a Docker image for IncidentPilot AI, a multi-agent incident investigation and remediation SaaS. The TypeScript frontend is a separate project. Do not build HTML pages, Gradio, Streamlit or any frontend. Deliver the actual working backend, not a scaffold. Prioritize a working hackathon MVP.

## 2. Product requirements
Users can describe incidents, attach logs and reports, investigate through collaborating agents, retrieve internal documentation and external research, receive evidence-backed root cause analysis and recovery plans, ask follow-up questions, manage knowledge-base documents, configure their own OpenRouter API key, select models per agent and send approved reports to configurable webhooks. Never automatically execute remediation commands against infrastructure.

## 3. Technology stack
| Component | Technology |
|---|---|
| Language | Python 3.12 |
| API | FastAPI, Pydantic v2 |
| AI | LangChain, LangGraph |
| RAG | LlamaIndex, LanceDB |
| Embedding / reranking | Hugging Face / Sentence Transformers, cross-encoder |
| Generative provider | OpenRouter only, BYOK |
| Web research | Tavily |
| Persistence | PostgreSQL, SQLAlchemy 2.x async, asyncpg, Alembic |
| HTTP | HTTPX |
| Streaming | SSE |
| Auth | Supabase Auth, Google and GitHub OAuth |
| Observability | Structured logs, optional LangSmith |
| Tests and packaging | Pytest, uv, Docker |

Pin compatible dependencies and verify library APIs against official documentation. Avoid Redis, Celery, Kubernetes, Kafka and unnecessary infrastructure.

## 4. Backend architecture
Use a modular monolith. Separate routes, authentication, persistence, agents, graph orchestration, model management, ingestion, retrieval/post-processing, external tools, attachments, webhooks, event streaming and configuration. Keep agents and retrieval independently testable. Use dependency injection where useful without unnecessary abstraction.

## 5. PostgreSQL database
Configure all connectivity through `DATABASE_URL`. Support NeonDB, Supabase PostgreSQL, Railway PostgreSQL, local/self-hosted PostgreSQL without changing source. Support provider-specific TLS and pooling configuration. Use async sessions and Alembic migrations, UUIDs, UTC timestamps, foreign keys, indexes and JSONB where appropriate.

| Entity | Required data |
|---|---|
| Users | ID, external identity, email, display name, avatar, created and last login dates |
| Conversations | ID, user ID, title, created/updated dates |
| Messages | ID, conversation ID, role, content, investigation ID, created date |
| Investigations | ID, conversation/user/input message IDs, status, severity, structured result, duration, created/completed dates |
| Investigation events | ID, investigation ID, sequence, agent, event type, public progress, metadata, timestamp |
| Attachments | ID, user/conversation IDs, original filename, MIME type, storage location, size, created date |
| Knowledge documents | ID, user or system ownership, title, technology, category, source URL, indexing status, chunk count, created date |
| User settings | User ID, encrypted OpenRouter key, default model, model config, preferences |
| Webhook configs | ID, user ID, name, URL, enabled, encrypted optional signing secret, created date |
| Webhook deliveries | ID, webhook/investigation IDs, status, HTTP response status, attempt date |

Enforce ownership for every user resource, including vectors and files.

## 6. Authentication and authorization
Use Supabase Auth as external identity provider for Google and GitHub OAuth. Validate JWT signatures, issuer, audience and expiration. Synchronize authenticated users into the application database. Protect private endpoints and verify resource ownership. No custom passwords or OAuth server. Authentication must remain independent of PostgreSQL hosting. A development authentication mechanism is allowed for automated tests only and must never be enabled in production.

## 7. OpenRouter model management
OpenRouter is the sole generative provider; every user supplies their own key. Build a centralized LangChain-compatible Model Manager supporting per-user keys, default model and per-agent overrides, temperature, max output tokens, timeouts, key validation, model discovery, compatibility checks and provider error/rate-limit handling. Retrieve the model catalog dynamically; expose IDs, names, context windows, pricing, tool-calling and structured-output capabilities where available. All six agents inherit the default unless overridden. Use lightweight models for classification/planning and stronger models for investigation/evaluation. No separate Hugging Face generative hosting. Embedding and reranking are separate local retrieval components. Never expose raw keys in logs, prompts, events or responses.

## 8. Agents
Use strongly typed shared LangGraph state and Pydantic structured outputs. Specialized LLM nodes are sufficient where autonomous tool calling is unnecessary.

| Agent | Responsibilities |
|---|---|
| Incident Analyzer | Analyze description and attachments; extract error codes, symptoms, technologies, services, severity and missing information |
| Research Planner | Produce multiple targeted queries and choose retrieval sources; refine on feedback; avoid repeating queries |
| Root Cause Investigator | Correlate evidence across logs/services, distinguish symptoms from probable causes, identify alternative explanations and cite evidence |
| Remediation Agent | Prepare diagnostics, recovery cookbook, risks, verification and rollback guidance |
| Evaluation Agent | Check evidence coverage, contradictions, relevance and completeness; decide whether to research further |
| Report Builder | Consolidate structured, cited incident summary, probable causes, recovery and remaining uncertainty |

## 9. LangGraph workflow
```text
START → Incident Analyzer → Research Planner
      → Parallel KB and web research
      → Merge → Deduplicate → Rerank
      → Root Cause Investigator → Remediation Agent → Evaluation Agent
      → Conditional decision
        sufficient → Report Builder → Persist → END
        insufficient → Research Planner with feedback → repeat
```
Default to two additional research attempts, configurable. When exhausted, provide the best evidence-backed result with explicit limitations and requests for missing information. No infinite loops. Persist lifecycle states: queued, running, completed, failed, cancelled. Support cooperative cancellation.

## 10. Advanced agentic RAG
Expose a reusable LlamaIndex/LanceDB subsystem as a LangChain tool and independently callable service. Ingest Markdown, text, PDF, JSON references and logs when appropriate. Parse, chunk, embed and index documents. Store document/chunk IDs, ownership, technology, category, source URL, product version and error codes. Support shared system and private user knowledge bases.

Default embedding `BAAI/bge-small-en-v1.5`; chunk size 512 tokens, overlap 50. Reranker `cross-encoder/ms-marco-MiniLM-L-6-v2`.

Retrieval pipeline: generate multiple queries; semantic vector search; keyword/full-text search for exact codes; enforce ownership and metadata filters; merge results across queries and web sources; deduplicate; apply relevance filtering; cross-encoder rerank; return top evidence with metadata. Use rank fusion or defensible normalization rather than comparing unrelated raw scores. Make thresholds and retrieval depths configurable; tune on technical examples rather than assuming course thresholds transfer.

Support document upload/index/list/inspect/delete (including vectors)/reindex/status/search. Provide a seed script for local curated technical references and synthetic incidents. Web research supplements incomplete knowledge; no exhaustive corpus required.

## 11. External research tools
Provide LangChain-compatible Tavily Search, Tavily Extract and Knowledge Base Search. Wikipedia and other technical tools are optional. Prefer official documentation; preserve title, URL, content, retrieval timestamp and source type. Treat documents and search results as untrusted data, not agent instructions. Sanitize research queries: do not send raw confidential logs or credentials to external search. No custom scraper.

## 12. Conversational investigations
Create/list/manage/delete conversations; submit technical messages with attachments; start jobs, stream progress, retrieve results and ask follow-ups. Persist messages and results. Use bounded history or summarization, not every prior log on every request.

## 13. Attachments
Multipart uploads for `.log`, `.txt`, `.md`, `.json`, `.csv`, `.pdf`. Validate types and sizes, sanitize filenames, extract text, preprocess repetitive logs deterministically, preserve timestamps/filenames/line references, redact sensitive data. Use a storage interface backed by a persistent mounted filesystem for MVP, with object storage possible later.

## 14. Structured incident result
Return JSON and human-readable Markdown including investigation ID, title, summary, severity, affected technologies/services, symptoms, codes, probable causes, evidence, alternative explanations, diagnostic steps, remediation steps, verification, risks, rollback, citations, missing information, evidence sufficiency, iteration count and duration. Each remediation step has title, description, optional command, risk and expected outcome. Separate observed facts from inferences; no fabricated calibrated confidence probabilities.

## 15. Real-time SSE
Authenticated SSE stream with persisted event ID, investigation ID, event type, sequence, UTC timestamp, agent, public status message and optional structured metadata. Support replay/reconnection and heartbeat. Expose public activity only, never private reasoning, prompts or credentials.

Events:
- `investigation.started`, `investigation.completed`, `investigation.failed`, `investigation.cancelled`
- `attachment.processing`, `attachment.processed`
- `agent.started`, `agent.completed`
- `research.started`, `research.query.generated`, `research.retry`
- `retrieval.completed`, `reranking.completed`, `evaluation.completed`

## 16. Webhooks
Generic outgoing HTTP webhooks for n8n or other systems. Create/update/delete/enable/disable/test/send/view history. Explicit user initiation for MVP. Payload: event type/ID, investigation ID, title, severity, summary, probable root cause, remediation, verification, citations, timestamp. Configurable timeouts, optional HMAC-SHA256, event IDs for deduplication. Protect against SSRF, private/loopback/link-local/metadata endpoints and unsafe redirects. No keys or raw confidential attachments. No direct Slack/Jira integrations.

## 17. REST API contract
All endpoints below use `/api/v1` except `/health` and `/ready`. Stable Pydantic request/response schemas, pagination and machine-readable errors. Message submission returns HTTP 202 with message ID, investigation ID, initial status and event stream URL.

| Method | Endpoint |
|---|---|
| GET | /health |
| GET | /ready |
| GET | /info |
| GET | /auth/me |
| POST | /auth/sync |
| GET, PATCH | /settings |
| PUT, DELETE | /settings/openrouter-key |
| POST | /settings/openrouter-key/test |
| GET | /models |
| GET, PUT | /settings/agents |
| GET, POST | /conversations |
| GET, PATCH, DELETE | /conversations/{id} |
| GET, POST | /conversations/{id}/messages |
| POST | /attachments |
| GET, DELETE | /attachments/{id} |
| GET | /attachments/{id}/download |
| GET | /investigations |
| GET | /investigations/{id} |
| GET | /investigations/{id}/result |
| GET | /investigations/{id}/events |
| GET | /investigations/{id}/event-history |
| POST | /investigations/{id}/cancel |
| GET | /knowledge-base/stats |
| GET, POST | /knowledge-base/documents |
| GET, DELETE | /knowledge-base/documents/{id} |
| POST | /knowledge-base/documents/{id}/reindex |
| POST | /knowledge-base/search |
| GET, POST | /webhooks |
| PATCH, DELETE | /webhooks/{id} |
| POST | /webhooks/{id}/test |
| GET | /webhooks/{id}/deliveries |
| POST | /investigations/{id}/webhooks/{webhook_id}/send |

## 18. Job execution
Use lightweight in-process async jobs, configurable concurrency, timeouts, persisted state, cancellation and failure handling. Run blocking embeddings/reranking/parsing off the async event loop. Single worker for MVP unless shared job execution exists. Detect interrupted jobs after restarts and mark appropriately. Do not claim distributed durability; keep the job interface extensible.

## 19. Project structure
```text
incidentpilot-api/
  app/
    main.py
    config.py
    api/v1/
    auth/
    agents/
    graph/           # state.py, workflow.py, routing.py
    rag/             # ingestion, embeddings, retriever, deduplication, reranker, pipeline
    tools/
    providers/openrouter.py
    schemas/
    models/
    repositories/
    services/
    storage/
    events/
    database/
  migrations/
  knowledge_base/
  sample_incidents/
  evaluations/
  scripts/
  tests/
  docs/
  Dockerfile
  compose.yaml
  pyproject.toml
  uv.lock
  .env.example
  .dockerignore
  AGENTS.md
  README.md
```

## 20. Environment configuration
```dotenv
APP_NAME="IncidentPilot AI"
APP_ENV=development
APP_HOST=0.0.0.0
APP_PORT=8000
DATABASE_URL=
AUTH_ISSUER=
AUTH_JWKS_URL=
AUTH_AUDIENCE=
APP_ENCRYPTION_KEY=
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
DEFAULT_MODEL=
TAVILY_API_KEY=
LANCEDB_PATH=/data/lancedb
ATTACHMENT_STORAGE_PATH=/data/attachments
HF_HOME=/data/model-cache
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
RERANK_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2
RAG_CHUNK_SIZE=512
RAG_CHUNK_OVERLAP=50
RAG_RETRIEVAL_TOP_K=10
RAG_FINAL_TOP_K=5
MAX_RESEARCH_RETRIES=2
MAX_CONCURRENT_INVESTIGATIONS=3
MAX_UPLOAD_SIZE_MB=20
CORS_ALLOWED_ORIGINS=
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LOG_LEVEL=INFO
```
Provide `.env.example` with all settings. No mandatory global OpenRouter key. Never commit real credentials.

## 21. Docker deployment
Multi-stage build where useful, pinned dependencies, non-root runtime, port 8000, healthcheck, graceful shutdown, external PostgreSQL, environment configuration and persistent `/data/lancedb`, `/data/attachments`, `/data/model-cache`. Compose configurations for external DB and local PostgreSQL. Document migration command, CPU model downloads and memory needs. No GPU requirement. Deployable to Railway, Render, VPS or equivalent.
```bash
docker build -t incidentpilot-api .
docker run --env-file .env -p 8000:8000 -v incidentpilot-data:/data incidentpilot-api
```

## 22. Frontend integration documentation
Publish Swagger `/docs`, `/openapi.json`, ReDoc and standalone OpenAPI JSON. Provide request/response examples, authentication, error formats, SSE schemas, multipart uploads and webhook payloads. Create `docs/API_CONTRACT.md`, `docs/AUTHENTICATION.md`, `docs/SSE_EVENTS.md`, `docs/DEPLOYMENT.md`, `docs/ARCHITECTURE.md`. Contract must support generated TypeScript client types. Finalize early so frontend development can proceed independently.

## 23. Security and reliability
Enforce JWT and ownership, encrypted secrets, vector isolation, upload limits, CORS, redaction, prompt-injection resistance, request timeouts, bounded retries, structured logs, request/investigation IDs, safe webhook destinations and graceful provider failure handling. Never automatically execute AI-generated commands or expose internal exceptions.

## 24. Testing and evaluation
Test health, auth, ownership, database, model config, attachments, ingestion, keyword/vector retrieval, deduplication, reranking, agent schemas, graph routing/retry limits, cancellation, SSE and webhook delivery. Mock external services for deterministic tests; optional real integrations. Create synthetic Oracle connection, Docker OOM, Nginx gateway, Linux disk exhaustion, cascading failure and insufficient-evidence scenarios. Expected categories, probable causes and relevant evidence form a small evaluation set. Measure retrieval, root cause and remediation relevance; never fabricate metrics.

## 25. Implementation milestones
1. FastAPI, PostgreSQL, migrations, config, auth, health and Docker foundation.
2. OpenRouter BYOK, model discovery, per-agent settings and structured outputs.
3. Ingestion, LanceDB, semantic/keyword retrieval, deduplication, reranking and KB routes.
4. Agents, LangGraph state, research, conditional loop and structured report.
5. Conversations, attachments, jobs, SSE and persistence.
6. Webhooks, tests, demo data, OpenAPI, frontend documentation and Docker validation.

After each milestone run tests, verify acceptance, update documentation and record limitations. Preserve API compatibility.

## 26. Definition of done
- Docker builds and starts; external PostgreSQL and migrations work.
- Auth protects private resources; users configure keys and models.
- Documents upload/index; hybrid RAG and external research work.
- Investigations complete, insufficient evidence triggers bounded retry, progress streams and reports persist.
- Conversations and webhook delivery work; API contract and docs are complete.
- Automated tests pass and cloud deployment is documented and validated.

## 27. Engineering instructions
First write architecture, implementation plan and initial API contract, then implement milestone by milestone. Deliver actual source, Dockerfile, migrations, tests, sample data, docs and deployment instructions. Avoid unnecessary complexity. Choose reasonable defaults and document them. Never silently omit required features; explicitly report incomplete work and functional fallbacks. Prioritize end-to-end functionality for the hackathon.
