# Requirements coverage

Source: `IncidentPilot_Frontend_Prompt.md`. “Verified” below describes implementation and automated coverage; live OAuth and paid-provider validation are separate operational checks.

| Spec sections | Implementation | Verification |
|---|---|---|
| 1–5, 22–25 | Strict React/Vite SPA, original responsive shell, grouped/paginated history, themes, query/UI state separation, lazy routes, loading/errors, keyboard dialogs/drawer | Typecheck/lint/build; desktop/mobile Playwright; screenshots inspected |
| 6–7, 16 | Better Auth Google/GitHub client, restoration/expiry/logout, serialized profile sync, onboarding, key save/test/remove/show, account | API transport tests; key setup browser tests; real FastAPI JWT/profile/key flow; live OAuth pending |
| 8–10 | Scoped drafts, IME-safe composer, suggestions, drag/drop, type/size validation, upload state/retry/remove, authenticated downloads | Unit upload/draft tests; browser attachment/IME flow; real FastAPI upload |
| 11–12, 21 | Public activity timeline, supplied metadata, sequence replay/dedup/reconnect/heartbeat timeout/abort, backend cancellation, reload recovery | Parser/stream tests, demo SSE, real FastAPI report flow and reload |
| 13–14 | Structured severity/facts/inferences/causes/steps/risks/limits, safe highlighted Markdown and code copy, evidence dialog, report copy/follow-up | Markdown/security/copy tests; browser report/source flow; real backend structured report |
| 15 | KB stats, search/filter/pagination, multi-upload metadata, statuses, details, private reindex/delete, retrieval playground | Demo indexing/search; real FastAPI upload/index/search |
| 17 | Dynamic model catalog/search/details, default, all six agent overrides, inheritance/reset, temperatures/tokens | Model configuration browser flow and real default-model save |
| 18 | Webhook CRUD/enable/test/history, write-only secret, summary/destination approval, backend report send | Demo create/test/approved delivery; real backend webhook test |
| 19–20 | Generated OpenAPI schema, typed services, centralized JSON/multipart/auth/error transport | Generation, strict build, API unit tests and real FastAPI integration |
| 26, 29 | No production auth bypass, safe content, account clearing, synthetic MSW demo/scenarios | Security-focused units, production-container protected-route and mock-worker checks |
| 27–28, 30–35 | Modular source, environment examples, pinned lockfile, tests, Nginx image/Compose, docs | Build/container health/deep routes, Vitest, browser and integration suites |

P2 report Markdown export, advanced workflow canvas and token/cost display are not implemented; they are stretch/optional and no authoritative cost data is supplied. Webhook and KB metadata fields unsupported by the backend are documented in TECHNICAL_DECISIONS.md. No fabricated UI is used to fill contract gaps.
