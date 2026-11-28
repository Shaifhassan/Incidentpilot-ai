# Implementation progress

## 2026-11-28 — implemented and verified frontend delivery

The frontend feature implementation and runnable Docker deliverable are complete. Live deployment credentials/services remain an operator prerequisite; this is not a claim that Google/GitHub OAuth or paid providers were exercised.

| Milestone | Delivered | Verification |
|---|---|---|
| 1 Foundation | Strict React/Vite/TS, Tailwind/tokens, Radix/shadcn-style primitives, branding, themes, responsive shell, routing, MSW fixtures | Typecheck/lint; desktop/mobile browser checks |
| 2 Auth/onboarding | Better Auth social client, session handling, protected routes, serialized /auth/me sync, BYOK test/save/remove and default model | Transport units; browser setup; real FastAPI JWT/key/model checks |
| 3 Investigations | Grouped/paginated/manageable history, scoped drafts, uploads/retry/download, IME composer, SSE/replay/cancel/recovery, structured reports/evidence/copy | Unit protocol/content checks; browser attachment/report/source/cancel/reload; real API SSE/report |
| 4 Knowledge | Stats, filters/pages, multi-upload metadata, private/system permissions, indexing status, details/reindex/delete and retrieval playground | Demo and actual FastAPI upload/index/search |
| 5 Settings/integrations | Account/themes, dynamic model catalog, all six overrides/inheritance/reset/parameters, webhook CRUD/test/history and approved report delivery | Browser model/webhook flow; real FastAPI webhook test and approved report send |
| 6 Integration/deployment | Generated OpenAPI contract, real Python test harness, Dockerfile/Nginx/Compose, health/deep routing, production mock exclusion and full handoff docs | Build, container health, real API integration, production browser smoke |

### Final verification

- `pnpm typecheck` — passed.
- `pnpm lint` — passed.
- `pnpm test` — 14 tests passed across four files.
- `pnpm test:e2e` — six Chromium journeys passed, including mobile layout, cancellation and reload.
- `pnpm test:integration` — one end-to-end test passed using actual unchanged FastAPI over HTTP, temporary SQLite/storage, real RS256 verification, deterministic LLM/provider/DNS/webhook fakes. It covers accepted submission, result/reload, KB indexing/search and approved report delivery. No backend source or .env edits.
- `pnpm test:production` — one test passed against the actual Nginx container; deep-route protection, login assets, no demo banner, /healthz 200 and mock worker 404.
- `docker compose build` and `docker compose up -d --wait` — passed; service healthy.
- `/`, `/healthz`, `/app/chat/route-refresh` — HTTP 200. `/mockServiceWorker.js` — HTTP 404.
- Desktop report and mobile dark screenshots inspected. Mobile document width assertion passed.

### Runnable deliverable

From frontend/: `docker compose up --build -d --wait`. Image `incidentpilot-web:local`, frontend http://localhost:3000, browser API http://localhost:8080. Public Better Auth is http://localhost:3000/api/auth; Nginx proxies to AUTH_UPSTREAM (default external host service on 3001). Local Vite also defaults to port 3000, with a development auth proxy. Do not run Vite and Compose on the same host port simultaneously.

### Issues found and fixed during verification

Missing direct highlighting dependency; mock wildcard path parsing; form labels including option text; close-dialog race during KB cache refresh; first-login concurrent backend user creation (fixed by serialized frontend identity sync); production vendor-chunk ordering; exact backend indexing enum; highlighted-code copying; stale account upload completion. Rechecked affected workflows.

### Pending operational validation / next steps

1. Run/configure the externally operated Better Auth service with Google/GitHub providers and JWT plugin; match trusted origin, public issuer/audience/JWKS and proxy settings.
2. Start the separately managed deployment API on port 8080. The integration harness proves compatibility but does not stand in for deployment configuration.
3. Perform live OAuth/session restoration and one real OpenRouter/Tavily incident with an operator-owned key; confirm real webhook destination delivery if desired.
4. Before wider release, perform Safari/Firefox and assistive-technology checks. Optional P2 report export/workflow/cost UI remain future scope.

See KNOWN_ISSUES.md and DEPLOYMENT.md. Keep actual live verification separate from synthetic-provider results.

## 2026-11-28 — OAuth credential documentation

Added docs/AUTH_CREDENTIAL_SETUP.md with Google/GitHub console steps, exact local/production callbacks, environment ownership, external-server configuration reference, proxy/JWKS wiring and verification steps. Checked against official provider/Better Auth documentation and current frontend config. No application behavior, backend files or real credentials changed. Pending: provision external auth service, register providers and perform live OAuth testing.

## Unified root Compose (frontend + backend + auth + PostgreSQL)
- Single file: `compose.yaml` with services `db` (PostgreSQL 17), `auth` (Better Auth, `./auth`), `api` and `web`. Optional `.env` (copy `.env.example`); `backend/.env` is optional too and supplies backend secrets (e.g. `APP_ENCRYPTION_KEY`, LLM keys).
- Run from repo root: `docker compose up --build -d --wait`. Web http://localhost:3000, API http://localhost:8080.
- Database: bundled `db` by default (`DB_PASSWORD`, default `incidentpilot`, volume `postgres-data`). Set `DATABASE_URL` in `.env` to use an external database instead.
- `web` waits for `api`, which waits for `db`. API CORS/issuer/audience/JWKS are overridden to match the frontend origin; JWKS is fetched at `http://web/api/auth/jwks`.
- Better Auth now runs in this stack: `auth/` (Node, Hono, better-auth 1.4.3, JWT plugin, tables in schema `auth` of the same Postgres, migrations run at startup). nginx proxies `/api/auth/*` to `AUTH_UPSTREAM` (default `http://auth:3001`). Set `GOOGLE_*`/`GITHUB_*` in the root `.env` to enable social sign-in (disabled with a warning otherwise; see `AUTH_CREDENTIAL_SETUP.md`). `AUTH_ENABLE_EMAIL_PASSWORD=true` enables email/password for API-level testing only; the UI is social-only. Set a stable `BETTER_AUTH_SECRET` outside local dev.
- Verified: the single file started db/api/web healthy (test-mode backend settings, ports 18080/3300); `/ready` and `/healthz` returned 200; torn down afterwards. Login through Better Auth was not exercised.
- Caveat: stop the standalone `frontend/` compose (port 3000) before starting the root stack.- Fix (2026-11-28): API crashed on migration because `backend/.env` line `DATABASE_DISABLE_PREPARED_STATEMENTS=   # comment` reaches the container with the comment as its value; `compose.yaml` now sets it explicitly (default `false`). Verified with the real `backend/.env`: db/api/web healthy, /ready and /healthz 200. The stack is left running; the standalone frontend container was stopped to free port 3000. Backend warns that `APP_ENCRYPTION_KEY` is unset (ephemeral key).
- Verified (2026-11-28): `/api/auth/get-session` 200, JWKS publishes an EdDSA key, a Better Auth JWT was accepted by FastAPI `/api/v1/auth/me`. Not verified: Google/GitHub OAuth (no credentials configured). Earlier "Failed to fetch" at /app was a 502 on `/api/auth/*` because no auth service existed.
