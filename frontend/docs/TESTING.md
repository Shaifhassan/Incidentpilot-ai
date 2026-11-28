# Testing and verification

Run all JavaScript commands from frontend/. pnpm is pinned to 10.23.0. Unit tests use Vitest/jsdom; browser tests use Playwright Chromium.

## Test layers

- `pnpm typecheck`: strict application TypeScript against generated OpenAPI schema.
- `pnpm lint`: ESLint/TypeScript checks for src/tests/e2e.
- `pnpm test`: SSE chunk/CRLF/retry/terminal parsing, replay deduplication, Bearer/JSON/multipart/error/session refresh, upload limits/extensions, draft isolation, calendar grouping, safe URLs/Markdown, accessible dialogs and exact highlighted-code copy.
- `pnpm test:e2e`: development MSW fixtures. Complete incident attachments/SSE/report/citations/approved webhook, key/default and agent models, KB upload/index/search, mobile/theme, reload/rename, invalid upload/IME, backend cancellation.
- `pnpm test:integration`: actual sibling FastAPI application over localhost HTTP, including real JWT verification and application persistence. Python harness imports backend test fixtures but starts with `_env_file=None`, removes TEST_DATABASE_URL, uses a temporary SQLite/storage directory, and replaces external LLM/OpenRouter/Tavily/DNS/webhook transports with deterministic fakes. No real OAuth identity, credentials, paid requests or production data are involved. Requires backend/.venv dependencies already installed. Starts on 18080 and frontend 5174; run from frontend. The harness's Python working directory is backend as its instructions require.
- `pnpm test:production`: running Compose frontend on port 3000. Stubs only an unauthenticated auth-session response to verify actual production asset execution, deep-route protection, login page, absence of demo banner, health 200 and worker 404.

For browser setup: `pnpm exec playwright install chromium`. Suites use isolated browser contexts. Demo fixture state is synthetic and stored in sessionStorage solely to test reload; new contexts start clean. Tests do not send real webhook messages.

## Recorded checkpoints (2026-11-28)

- 14 unit/component/transport tests passed after final code-copy fix.
- Six browser journeys passed, including cancellation.
- Real FastAPI integration passed. Initial run exposed concurrent first-user creation errors; serialized frontend identity sync removed those errors on rerun. The final expanded run passed approved report delivery as well.
- Production-container browser smoke passed after removing problematic manual vendor chunking.
- Docker build, Compose health, root and SPA deep-route HTTP 200, mock worker HTTP 404 verified.
- Desktop report and mobile dark screenshots inspected for clipping/overflow; mobile width asserted by test. Generated screenshots/traces live in ignored test-results/ and are not release assets.

Use IMPLEMENTATION_PROGRESS.md for latest final counts and image verification. Live Google/GitHub OAuth, real OpenRouter/Tavily and deployed PostgreSQL remain separate operator checks; never claim these from fake-provider tests.

