<img src="assets/icon.svg" width="64" height="64" alt="">

# IncidentPilot AI

Multi-agent incident investigation and remediation assistant. Engineers describe an incident and attach logs; six
agents research a shared and private knowledge base plus the web, and return an evidence-backed root cause analysis
and recovery plan. Remediation commands are suggestions only and are never executed.

This is a monorepo with three independently deployable projects:

| Folder                 | What                                                            | Status               |
| ---------------------- | --------------------------------------------------------------- | -------------------- |
| [backend/](backend/)   | Python 3.12 FastAPI REST + SSE API, packaged as a Docker image  | Implemented (v0.1.0) |
| [frontend/](frontend/) | TypeScript React + Vite SPA that consumes the backend API       | Implemented          |
| [saas/](saas/)         | Single-page TypeScript/Vite marketing site for IncidentPilot AI | Implemented          |
| [assets/](assets/)     | Shared branding (logo)                                          |                      |

The frontend talks to the backend only through the REST/SSE contract in
[backend/docs/openapi.json](backend/docs/openapi.json). Authentication is Better Auth (frontend) with the backend
verifying its JWTs, see [backend/docs/AUTHENTICATION.md](backend/docs/AUTHENTICATION.md).

## Marketing site

From `saas/`, run `npm install && npm run dev` and open http://127.0.0.1:5173/. The **Open console**
action goes to http://localhost:3000/app (the frontend). Set `VITE_CONSOLE_URL` to point at a deployed
console. See [saas/README.md](saas/README.md).

The root Compose stack includes the marketing site as service `saas`:

```bash
docker compose up --build -d
# marketing: http://localhost:5173/
# console:   http://localhost:3000/
```

Set `SAAS_PORT` to change the marketing port.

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

- [backend/IncidentPilot_Backend_Prompt.md](backend/IncidentPilot_Backend_Prompt.md): backend source of truth
- [frontend/IncidentPilot_Frontend_Prompt.md](frontend/IncidentPilot_Frontend_Prompt.md): frontend source of truth

docker compose up --build -d --wait

Tailscale run one of these:

```bash
tailscale serve --bg 3000     # only your tailnet devices
tailscale funnel --bg 3000    # public internet
```
