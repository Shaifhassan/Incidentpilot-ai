<img src="assets/icon.svg" width="64" height="64" alt="">

# IncidentPilot AI

Multi-agent incident investigation and remediation assistant. Engineers describe an incident and attach logs; six
agents research a shared and private knowledge base plus the web, and return an evidence-backed root cause analysis
and recovery plan. Remediation commands are suggestions only and are never executed.

This is a monorepo with two independently deployable projects:

| Folder | What | Status |
|---|---|---|
| [backend/](backend/) | Python 3.12 FastAPI REST + SSE API, packaged as a Docker image | Implemented (v0.1.0) |
| [frontend/](frontend/) | TypeScript React + Vite SPA that consumes the backend API | Spec only, not started |
| [assets/](assets/) | Shared branding (logo) | |

The frontend talks to the backend only through the REST/SSE contract in
[backend/docs/openapi.json](backend/docs/openapi.json). Authentication is Better Auth (frontend) with the backend
verifying its JWTs, see [backend/docs/AUTHENTICATION.md](backend/docs/AUTHENTICATION.md).

## Working in each project
Every command in the backend docs is run **from `backend/`**:
```bash
cd backend
uv sync && uv run pytest
uv run uvicorn app.main:create_app --factory --reload --port 8000
```
The frontend will be run from `frontend/` once it exists. Start with each project's own `AGENTS.md`:
[backend/AGENTS.md](backend/AGENTS.md).

## Specifications
* [backend/IncidentPilot_Backend_Prompt.md](backend/IncidentPilot_Backend_Prompt.md): backend source of truth
* [frontend/IncidentPilot_Frontend_Prompt.md](frontend/IncidentPilot_Frontend_Prompt.md): frontend source of truth
