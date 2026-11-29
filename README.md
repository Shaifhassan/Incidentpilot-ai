<img src="assets/icon.svg" width="64" height="64" alt="">

# IncidentPilot AI

**A multi-agent AI assistant that investigates production incidents and returns an evidence-backed root cause analysis (RCA) and a safe recovery plan, in minutes instead of hours.**

Describe the incident, attach your logs, and six cooperating AI agents search your runbooks and the web, then give you a cited report. Remediation commands are **suggestions only**. They are never executed, and every step needs human approval.

---

## Summary

| | |
|---|---|
| **Problem** | During an outage, engineers lose precious time digging through noisy logs, scattered runbooks and search results, often under pressure and at 3 a.m. |
| **Solution** | A LangGraph multi-agent pipeline that reads the logs, retrieves knowledge (private and shared runbooks plus web), reasons about causes, and writes a structured, cited RCA with a recovery plan. |
| **Key promise** | Faster time-to-diagnosis, with **evidence, not guesses**, and **no autonomous changes to production**. |
| **Try it** | `docker compose up --build -d --wait`, then open http://localhost:3000 |

---

## 1. Problem statement

When production breaks, the on-call engineer faces the same painful loop:

- **Slow diagnosis.** Thousands of log lines, multiple possible causes, and no clear starting point.
- **Scattered knowledge.** Runbooks, past post-mortems and vendor docs live in different places, and the right one is hard to find quickly.
- **Generic AI is risky.** A plain chatbot can hallucinate causes, leak secrets pasted from logs, or suggest commands with no evidence behind them.
- **Unsafe automation.** Tools that auto-fix production can make an outage worse.
- **Lost learning.** Fixes are rarely written down in a reusable form, so the same incident gets re-investigated.

**Result:** longer downtime (high MTTR), engineer burnout, and costly mistakes.

## 2. Solution approach

IncidentPilot AI turns incident response into a guided, auditable investigation.

**How it works**

1. **Describe + attach.** The user writes the incident and uploads logs (`.log .txt .md .json .csv .pdf`).
2. **Protect.** Logs are digested, and secrets (passwords, tokens, API keys) are redacted *before* anything reaches an LLM or external service.
3. **Investigate with six agents** (LangGraph):
   - **Incident Analyzer** reads the logs and classifies severity and category.
   - **Research Planner** decides what to look up.
   - **Root Cause Investigator** researches in parallel (private and shared knowledge base plus web) and weighs the evidence.
   - **Remediation Agent** drafts diagnostic, fix, verification and rollback steps.
   - **Evaluation Agent** checks whether the evidence is enough. If not, it triggers a **bounded research loop** (default 2 retries) and falls back to a best-effort result.
   - **Report Builder** produces the final structured report.
4. **Retrieve smartly.** Hybrid search (vector + keyword + error-code) with rank fusion, de-duplication and cross-encoder reranking, over a LanceDB knowledge base.
5. **Report.** Severity, probable causes, **facts vs. inferences**, evidence sufficiency, missing information, and diagnostic and remediation steps, all with citations.
6. **Stay in control.** Follow-up questions, live progress streaming, cancellation, and optional delivery of the report to **n8n or any webhook** after explicit approval.

**Design principles**

- **Safety first.** No command execution. Every step is flagged `requires_human_approval`.
- **Honest AI.** Facts are separated from inferences, and the app says when evidence is insufficient instead of guessing.
- **Bring your own keys (BYOK).** Each user brings their own OpenRouter (LLM) and optional Tavily (web search) key, stored encrypted and never returned. There is no shared server key.
- **Private by default.** Every resource is owned by one user. Other users get a 404. Shared runbooks are read-only.

## 3. Key features

- **Chat workspace** with conversation history, drag-and-drop log attachments, suggested prompts and a floating composer.
- **Live agent timeline** over authenticated Server-Sent Events, with replay, heartbeats and reconnect.
- **Knowledge base** with private uploads, seeded runbooks (Docker, Nginx, Oracle, Java, Linux, Kubernetes) and synthetic post-mortems. It includes a **retrieval playground**.
- **Model control.** Live OpenRouter model catalog, a default model, and per-agent model, temperature and token overrides.
- **Webhooks** with HMAC signing, SSRF protection, DNS pinning and a delivery history.
- **Login with Google or GitHub** (Better Auth), with light and dark themes and a responsive, accessible UI.
- **Marketing site** at `/` with an *Open console* call to action.

The full list is in [FEATURES.md](FEATURES.md).

## 4. Tech stack

| Layer | Technology |
|---|---|
| **AI / agents** | LangGraph, LangChain, OpenRouter (any LLM, BYOK), Tavily web search |
| **RAG** | LlamaIndex, LanceDB, sentence-transformers (embeddings and cross-encoder reranker), hybrid search with rank fusion |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, async SQLAlchemy, Alembic, PostgreSQL, SSE |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS 4, Radix UI, TanStack Query, Zustand, React Router, Zod |
| **Auth & security** | Better Auth (Google and GitHub OAuth, JWT verified by the backend), encrypted secrets, log redaction, prompt-injection fencing, ownership isolation |
| **Integrations** | n8n / any webhook |
| **Infra** | Docker and Docker Compose, nginx gateway, deployable to Google Cloud Run or a VPS, Tailscale for sharing |
| **Quality** | 152 backend tests (pytest), Vitest, Playwright e2e, retrieval and LLM evaluation harness with 6 sample incidents, typed OpenAPI contract |

## 5. Impact and use cases

**Who benefits**

- On-call engineers, SREs and DevOps teams.
- Small teams without a dedicated SRE or 24/7 coverage.
- Support and operations staff who handle infrastructure tickets.
- Junior engineers who learn from the cited reasoning.

**Impact**

- **Faster recovery.** Moves from raw logs to a ranked list of causes and a step-by-step plan in minutes, which lowers MTTR.
- **Trustworthy output.** Citations, facts-vs-inferences and "evidence insufficient" flags build justified confidence.
- **Safe by construction.** Humans stay in the loop, so the AI cannot cause an outage on its own.
- **Knowledge that compounds.** Teams upload runbooks and post-mortems, so every future investigation gets smarter.
- **Privacy and cost control.** Secrets are redacted, data stays per user, and users pay only for the model they choose.

**Example scenarios** (included as sample incidents)

- Docker container killed by OOM
- Nginx gateway errors (502/504)
- Oracle database connection failures
- Linux disk exhaustion
- Cascading multi-service failure
- Not enough evidence, so the system asks for more information

## 6. Architecture at a glance

```
Browser ──► nginx gateway (:3000)
              ├─ /          Marketing site (saas/)
              ├─ /console/  React app (frontend/)
              ├─ /auth/     Better Auth (auth/)
              └─ /api/      FastAPI backend (backend/)
                              ├─ 6-agent LangGraph workflow
                              ├─ RAG: LanceDB + hybrid retrieval + rerank
                              ├─ PostgreSQL (state, events, settings)
                              └─ OpenRouter · Tavily · webhooks / n8n
```

## 7. Repository layout

| Folder | What |
|---|---|
| [backend/](backend/) | Python 3.12 FastAPI REST + SSE API, packaged as a Docker image |
| [frontend/](frontend/) | TypeScript React + Vite console that consumes the backend API |
| [saas/](saas/) | Single-page marketing site |
| [auth/](auth/) | Better Auth service (Google and GitHub sign-in) |
| [gateway/](gateway/) | nginx reverse proxy that unifies everything on one port |
| [n8n/](n8n/), [deploy/](deploy/), [docs/](docs/) | Automation examples, deployment scripts and docs |
| [assets/](assets/) | Shared branding |

The frontend talks to the backend only through the contract in [backend/docs/openapi.json](backend/docs/openapi.json). Authentication details are in [backend/docs/AUTHENTICATION.md](backend/docs/AUTHENTICATION.md).

## 8. Quick start

**Whole stack (recommended)**

```bash
cp .env.example .env          # fill in secrets, see the comments in the file
docker compose up --build -d --wait
```

Open **http://localhost:3000**. The marketing site is at `/`, the console at `/console/`, and the API docs at `/api/docs`.

To share it, use Tailscale (run one of these):

```bash
tailscale serve --bg 3000     # only your tailnet devices
tailscale funnel --bg 3000    # public internet
```

**Backend only** (run from `backend/`)

```bash
cd backend
uv sync && uv run pytest
uv run uvicorn app.main:create_app --factory --reload --port 8000
```

**Frontend only** (run from `frontend/`)

```bash
cd frontend
npx pnpm@10.23.0 install --frozen-lockfile
npx pnpm@10.23.0 dev
```

**Marketing site** (run from `saas/`): `npm install && npm run dev`. See [saas/README.md](saas/README.md).

**First use:** sign in, add your OpenRouter key under *Settings* (Tavily is optional), pick a model, then describe an incident.

## 9. Further reading

- [FEATURES.md](FEATURES.md): full feature list
- [backend/README.md](backend/README.md) and [backend/AGENTS.md](backend/AGENTS.md): API, architecture, deployment
- [frontend/README.md](frontend/README.md) and [frontend/AGENTS.md](frontend/AGENTS.md): UI, testing, Docker
- [backend/IncidentPilot_Backend_Prompt.md](backend/IncidentPilot_Backend_Prompt.md) and [frontend/IncidentPilot_Frontend_Prompt.md](frontend/IncidentPilot_Frontend_Prompt.md): specifications
