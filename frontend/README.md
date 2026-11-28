# IncidentPilot AI frontend

Independent React + TypeScript + Vite application for incident investigation. The backend is a separate project and is not included in this image.

## Run with Docker Compose

From `frontend/`:

```sh
docker compose up --build -d --wait
```

Open http://localhost:3000. Image: `incidentpilot-web:local`.

Defaults:
- Browser → FastAPI: `http://localhost:8080/api/v1`
- Browser → Better Auth: `http://localhost:3000/api/auth`
- Nginx → external Better Auth: `http://host.docker.internal:3001` (`AUTH_UPSTREAM`)

The frontend container runs independently and serves the login page. Actual sign-in needs the external Better Auth service with Google/GitHub and the JWT plugin; investigations need FastAPI on port 8080. Neither service is silently mocked in this image. See [deployment](docs/DEPLOYMENT.md) for configuration.

Stop the Compose frontend before running the Vite dev server, since both use port 3000. Copy `.env.example` to `.env` only if changing defaults. Public `VITE_*` URLs are build-time settings; rebuild after changing them. `AUTH_UPSTREAM` is a container runtime setting. Never put provider keys or auth secrets in `VITE_*` variables.

## Local development

```sh
npx pnpm@10.23.0 install --frozen-lockfile
npx pnpm@10.23.0 dev
```

To use synthetic fixtures, set `VITE_ENABLE_MOCK_API=true` for the dev process. A banner identifies demo mode. Fixtures include Oracle, Docker, Nginx, cascading failures and insufficient-evidence reports. Demo state survives reload in session storage; clear `incidentpilot-demo` to reset. Production builds always disable mock mode.

## Verification

```sh
pnpm typecheck
pnpm lint
pnpm test
pnpm test:e2e
pnpm test:integration
pnpm test:production
pnpm build
```

`test:integration` requires the existing backend `.venv`; it starts the real FastAPI application with temporary SQLite/storage, generated test JWTs and fake external providers. It does not read or change backend `.env` or use paid services. `test:production` requires the Compose container on port 3000.

Read [AGENTS.md](AGENTS.md), [progress](docs/IMPLEMENTATION_PROGRESS.md), [requirements](docs/REQUIREMENTS.md), and [known issues](docs/KNOWN_ISSUES.md) before extending the app.


Google/GitHub sign-in setup: [credential setup guide](docs/AUTH_CREDENTIAL_SETUP.md).
