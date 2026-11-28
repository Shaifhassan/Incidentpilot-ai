# Frontend handoff — IncidentPilot AI

This is the independently deployed frontend. Run all commands in `frontend/`. The source of truth is [IncidentPilot_Frontend_Prompt.md](IncidentPilot_Frontend_Prompt.md), updated to Better Auth per user instruction. Backend files are read-only for this project. No commits unless requested.

## Start here

1. Read [progress](docs/IMPLEMENTATION_PROGRESS.md), [known issues](docs/KNOWN_ISSUES.md) and [requirements](docs/REQUIREMENTS.md).
2. Read [architecture](docs/ARCHITECTURE.md), [API contract](docs/API_CONTRACT.md), and [business rules](docs/BUSINESS_RULES.md) before changing behavior.
3. Record every material change/deviation in [technical decisions](docs/TECHNICAL_DECISIONS.md).
4. Update progress with completed work, actual verification, remaining work and next steps after each milestone. Never label mock/provider-fake verification as live OAuth/LLM success.

## Commands

- `pnpm install --frozen-lockfile` (or `npx pnpm@10.23.0 …`)
- `pnpm dev`, `pnpm build`, `pnpm typecheck`, `pnpm lint`
- `pnpm test` — Vitest unit/components/transport
- `pnpm test:e2e` — browser journeys with development MSW fixtures
- `pnpm test:integration` — real sibling FastAPI app with isolated test dependencies
- `pnpm test:production` — smoke test against running Docker frontend
- `pnpm generate:api` — reads `../backend/docs/openapi.json`; never edits backend
- `docker compose up --build -d --wait` — serves http://localhost:3000

## Code map

- `src/app/` — router, query cache; lazy feature boundaries
- `src/api/` — central JWT transport, generated schema, typed services and SSE parser/reconnect
- `src/features/` — authentication/onboarding, chat, investigation/report, KB, settings, webhooks
- `src/components/` — shell, safe Markdown; `ui/` contains accessible Radix dialog and shadcn-style button/field primitives
- `src/stores/ui.ts` — ephemeral drafts/uploads, sidebar/theme, account-generation guard
- `src/mocks/` — development-only deterministic fixtures and MSW handlers
- `tests/`, `e2e/`, `scripts/integration_server.py` — test layers; temporary backend harness is never packaged as a runtime server
- `Dockerfile`, `compose.yaml`, `nginx.conf` — static container with external auth reverse proxy

## Invariants

No keys/JWTs in browser persistence, URLs, logs or build configuration. Only theme is persisted in real mode. All application data flows through FastAPI; all identity flows through external Better Auth. Await `/auth/me` before parallel private requests. Commands can be copied, never executed. Webhook delivery needs explicit destination approval. Shared KB documents are read-only. Abort SSE on navigation, replay by sequence and never invent agent reasoning/progress. Check account generation before applying async draft/upload completions. Preserve draft after recoverable send errors.

Defaults are frontend/public auth port 3000 and API port 8080. `AUTH_UPSTREAM` points to an external auth service; do not silently introduce a Node server or auth bypass. See [deployment](docs/DEPLOYMENT.md) and [testing](docs/TESTING.md).

For provider registration and secret placement, follow [Google/GitHub credential setup](docs/AUTH_CREDENTIAL_SETUP.md). OAuth secrets belong only to the external auth service.
