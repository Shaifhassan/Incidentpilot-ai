# Implementation progress

## 2026-11-29 Slack incoming webhooks

Integrations can create Slack destinations, rotate their credentials, send a test message and select
Slack when approving report delivery. Regenerated TypeScript API types. Production build, typecheck,
lint and 14 unit tests passed. A Playwright test verified creating, editing and testing a Slack
destination against mock delivery. Live Slack delivery requires a workspace's incoming webhook URL.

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

## Unified root Compose (single gateway)
- Single file: `compose.yaml`. Services: `db` (PostgreSQL 17), `auth` (Better Auth, `./auth`), `api` (FastAPI), `web` (console SPA), `saas` (marketing site, `./saas`) and `gateway` (nginx, `gateway/nginx.conf`). Only the gateway publishes a host port (`GATEWAY_PORT`, default 3000).
- Routes on http://localhost:3000: `/` -> saas, `/console/` -> web, `/auth/` -> auth (Better Auth basePath `/auth`), `/api/` -> api (path kept, e.g. `/api/v1/...`). SSE is unbuffered with a 1h timeout. API `/ready` is not exposed publicly.
- Frontend changes for this: build args `VITE_BASE_PATH=/console/` (router `basename` from `import.meta.env.BASE_URL`), `VITE_BETTER_AUTH_BASE_PATH=/auth`, `VITE_API_BASE_URL` = public origin. Defaults (`/`, `/api/auth`) keep standalone dev, tests and `frontend/compose.yaml` unchanged. The saas "Open console" links go to `/console/`.
- Run from repo root: `docker compose up --build -d --wait`. Optional `.env` from `.env.example`; `backend/.env` optional (backend secrets).
- Database: bundled `db` by default (`DB_PASSWORD`); set `DATABASE_URL` to use an external one. Auth tables live in schema `auth`, migrated at auth startup.
- Social sign-in needs `GOOGLE_*`/`GITHUB_*` in `.env`. **Provider callbacks changed to `<origin>/auth/callback/google` and `<origin>/auth/callback/github`** (not `/api/auth/...`). The SPA return route is `/console/auth/callback`. `AUTH_ENABLE_EMAIL_PASSWORD=true` is for API testing only. Set a stable `BETTER_AUTH_SECRET` outside local dev.
- The API validates JWTs via `http://auth:3001/auth/jwks` (issuer/audience = public origin).
- Verified 2026-11-28 through the gateway: `/` 200, `/console/` + assets 200, `/console` redirects with port kept, `/auth/get-session` 200, `/auth/jwks` 200, email sign-up -> `/auth/token` -> `/api/v1/auth/me` 200; tsc and 14 vitest tests pass. Not verified: Google/GitHub OAuth, a full browser session, SSE through the gateway.
- Fixed: backend crash from `DATABASE_DISABLE_PREPARED_STATEMENTS=   # comment` in `backend/.env` (env_file passes the comment through) by setting it in compose.
- Caveats: stop the standalone `frontend/` compose (port 3000) first. Old URLs like `/app` no longer exist; use `/console/app`. Local `.env` files copied from older examples must not set `AUTH_JWKS_URL`, `AUTH_UPSTREAM` or `FRONTEND_PORT`.
- Fixed (clean start): `web` crashed with "host not found in upstream auth" because its nginx resolves `AUTH_UPSTREAM` at startup; compose now sets it to `http://127.0.0.1:3001` (unused behind the gateway). Verified with `docker compose down` then `up --build -d --wait`: all 6 services healthy.

## 2026-11-28 — Root Compose: one public origin, loopback gateway
- `.env`: `FRONTEND_ORIGIN` and `AUTH_PUBLIC_ORIGIN` are replaced by **`PUBLIC_ORIGIN`** (default `http://localhost:3000`; no path, no trailing slash). It feeds `CORS_ALLOWED_ORIGINS`, `AUTH_ISSUER`/`AUTH_AUDIENCE`, `BETTER_AUTH_URL` and the `web` build args, so changing it needs `docker compose up --build`. Rename the old keys in existing `.env` files.
- Gateway publishes `${GATEWAY_BIND:-127.0.0.1}:${GATEWAY_PORT:-3000}`. Put TLS in front (e.g. `tailscale serve --bg 3000` / `tailscale funnel --bg 3000` with `PUBLIC_ORIGIN=https://<machine>.<tailnet>.ts.net`); set `GATEWAY_BIND=0.0.0.0` only to serve plain HTTP on the LAN.
- `gateway/nginx.conf`: forwards an incoming `X-Forwarded-Proto` (falls back to `$scheme`), `/console` redirect keeps the query string, body limit 25 MB (backend limit 20 MB).
- Gateway waits for `saas`/`web` healthy but only for `api`/`auth` started; their routes return 502 until ready. `auth` healthcheck is declared in compose. All services rotate logs (json-file, 3 x 10 MB).
- Verified: `docker compose config`, `nginx -t`. Not verified: a full stack start with these changes.
