# IncidentPilot AI – Feature list

A quick overview of what is implemented. Details live in each project's docs (`backend/docs/`, `frontend/docs/`).

## Core product

- **Incident investigation** – describe an incident, attach logs, and six LangGraph agents research it and return an evidence-backed root cause analysis (RCA) and recovery plan.
- **Multi-agent workflow** – parallel knowledge-base and web research, merge → dedupe → rerank, a conditional research loop (configurable retries, default 2), and a best-effort result when retries run out.
- **Structured report** – severity, category, probable causes, facts vs. inferences, evidence sufficiency, missing information, diagnostic and remediation steps, and Markdown output.
- **Safety by design** – remediation commands are suggestions only; they can be copied, never executed. Every step requires human approval.
- **Follow-up questions** – continue a conversation with bounded history and persisted messages.
- **Live progress** – authenticated Server-Sent Events with persisted, replayable events, heartbeats and reconnect.
- **Cancellation and job tracking** – investigations run as background jobs with status, timeouts, cancel, and restart recovery.

## Bring your own keys (BYOK)

- **OpenRouter key per user** – stored encrypted, never returned, validated on save, shown masked (`••••••••••••a1b2`). Persists across restarts via a stable `APP_ENCRYPTION_KEY`.
- **Tavily key per user** – optional web research with the user's own key; without it, investigations use only the knowledge base and attachments. There is no server-wide fallback key.
- **Key tools** – Test connection, Validate and save, Remove key.
- **Model management** – live OpenRouter model catalog, a default model, and per-agent model/temperature/token overrides.

## Knowledge base

- **Private and shared documents** – each user's uploads are private; seeded system runbooks are shared and read-only.
- **Upload and indexing** – `.md .txt .pdf .json .log .csv`; parse → redact → chunk → embed → index (LanceDB) in the background.
- **Document management** – list, filter (scope, status, technology, search), pagination, detail with indexed excerpts, reindex or retry, delete.
- **Hybrid retrieval** – vector + keyword + error-code search, rank fusion, near-duplicate removal and cross-encoder reranking.
- **Retrieval playground** – try queries against the knowledge base; hits are grouped per document with their matching excerpts.
- **Curated content** – seeded Docker, Nginx, Oracle, Java, Linux and Kubernetes references plus synthetic post-mortems.

## Attachments

- **Safe uploads** – type, size and filename validation.
- **Log preprocessing** – deterministic digests of large logs.
- **Redaction** – secrets (passwords, tokens, API keys) are masked before anything reaches an LLM or external service. Search queries are sanitized.

## Webhooks

- Create, edit, enable or disable, test and send webhooks, with delivery history.
- HMAC signing, SSRF protection, DNS pinning, no redirects, and delivery only on explicit approval.

## Accounts and security

- **Authentication** – Better Auth (Google and GitHub OAuth); the backend verifies its JWTs.
- **Ownership isolation** – every resource is scoped to its user (other users' items return 404), with owner pre-filtering in the vector store.
- **Encrypted secrets at rest**, CORS allow-list, request timeouts and body limits, and prompt-injection fencing for untrusted content.

## Web app (`/console`)

- **Chat workspace** – conversation history sidebar, search, rename and delete, suggested prompts, drag-and-drop attachments with retry, and drafts preserved after errors.
- **Floating composer** – the chat fits the screen, the message box floats, the conversation scrolls with bottom padding equal to the composer height, and a "Latest messages" button appears when scrolled up.
- **Investigation view** – live agent timeline, report, evidence and steps, with a safe Markdown renderer.
- **Settings** – OpenRouter and Tavily keys, models and agents, webhooks and appearance (light or dark theme).
- **Onboarding** – connect OpenRouter, choose a model, then start.
- **Knowledge page** – upload dialog that closes as soon as files upload, status refreshing, and the retrieval playground.
- **Responsive and accessible** – mobile drawer navigation, and accessible dialogs and controls.

## Marketing site (`/`)

- Single-page marketing site with an **Open console** call to action.

## Platform and operations

- **Unified Docker Compose stack** – one command serves everything on http://localhost:3000: marketing site (`/`), console (`/console/`), auth (`/auth/`), API (`/api/`) behind an nginx gateway bound to loopback. PostgreSQL is bundled.
- **Backend** – Python 3.12 FastAPI, async SQLAlchemy and Alembic migrations (including per-user Tavily key columns), a typed OpenAPI contract (`backend/docs/openapi.json`) from which the frontend generates its types, and health and readiness endpoints.
- **Testing** – 152 backend tests, a retrieval and LLM evaluation harness with sample incidents (`docker_oom`, `nginx_gateway`, `oracle_connection`, `linux_disk_exhaustion`, `cascading_failure`, `insufficient_evidence`), frontend unit tests and browser e2e tests.
