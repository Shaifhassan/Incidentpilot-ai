# AGENTS.md – IncidentPilot AI monorepo

This repository holds two projects. Work inside one of them and read **its** AGENTS.md first:

| Project | Path | Instructions |
|---|---|---|
| Backend (Python 3.12, FastAPI) | `backend/` | [backend/AGENTS.md](backend/AGENTS.md) |
| Frontend (TypeScript, React, Vite) | `frontend/` | [frontend/AGENTS.md](frontend/AGENTS.md); Docker/Compose and verification in [frontend/docs/IMPLEMENTATION_PROGRESS.md](frontend/docs/IMPLEMENTATION_PROGRESS.md); spec in [frontend/IncidentPilot_Frontend_Prompt.md](frontend/IncidentPilot_Frontend_Prompt.md) |

* Unified stack: from the repo root, `docker compose up --build -d --wait` serves everything on http://localhost:3000 (`/` saas site in `saas/`, `/console/` frontend, `/auth/` Better Auth in `auth/`, `/api/` backend; gateway in `gateway/`) (see `compose.yaml`, `.env.example` and the unified Compose section of `frontend/docs/IMPLEMENTATION_PROGRESS.md`).
* Run backend commands from `backend/` (`uv`, `pytest`, `alembic`, `docker build` all expect it as the working
  directory). Paths in backend docs are relative to `backend/`.
* The backend OpenAPI file `backend/docs/openapi.json` is the contract the frontend generates its types from.
  Backend contract changes must be recorded in `backend/docs/` (see the backend AGENTS.md working agreements).
* Shared assets live in `assets/`. Never commit `.env` files, keys or `backend/.data/`.


