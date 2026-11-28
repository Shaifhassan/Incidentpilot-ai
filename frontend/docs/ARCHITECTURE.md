# Architecture and project context

IncidentPilot AI helps engineers investigate incidents using a separate multi-agent FastAPI service. The frontend collects descriptions/logs, displays public activity and structured evidence-backed reports, and manages persistent knowledge, BYOK settings and approved report deliveries.

## Boundaries

React Router provides protected routes and a persistent responsive shell. Feature routes load lazily. TanStack Query owns profiles, settings, conversation pages/messages/jobs, reports, model catalogs, KB documents/stats and webhooks. Zustand owns ephemeral per-conversation drafts and upload selections, sidebar state and theme. Dialog/form state stays local to the feature. The only real-mode local-storage value is theme.

Better Auth runs externally. Its cookie session is restored using the React client. Its JWT plugin supplies short-lived tokens to the central API client; private FastAPI calls carry an Authorization header. The protected route synchronizes `/auth/me` before mounting feature queries, preventing parallel first-login user creation. Logout/account changes clear cache and drafts; generation guards discard stale upload/send completions.

`api/client.ts` centralizes URLs, JSON/multipart, error parsing, session refresh, download and optional abort signals. `services.ts` consumes generated schema aliases. Components never call fetch directly. REST is the authoritative source of job state and reports. SSE transports public activity with sequence deduplication, Last-Event-ID replay, heartbeat timeout, bounded reconnect delay, abort and terminal-event closure. Status polling is a resilience fallback, not simulated streaming.

## Investigation lifecycle

1. Validate/upload files to the backend; retain returned IDs and upload state.
2. Create conversation once if needed, move the draft to its ID and navigate before submission so retry reuses it.
3. Submit text plus attachment IDs; clear draft only after acceptance.
4. Fetch messages/jobs/history. Stream active jobs without resubmission; fetch result when completed.
5. Render structured facts/inferences, causes, recovery/verification/rollback, evidence and limitations. Copy actions never run commands.
6. Report delivery opens a destination/summary approval dialog and uses the backend webhook endpoint.

## Design and accessibility

Warm neutral/light and charcoal/dark surfaces, emerald actions, Inter and JetBrains Mono served locally. Shared Tailwind-enabled tokens and CSS layout, Lucide icons, reduced-motion-aware Motion. Desktop sidebar collapses; mobile drawer has backdrop, Escape and focus cycling. Radix dialogs trap/restore focus. Explicit field labels, error/status announcements and visible focus styles support keyboard/screen-reader use. Code uses React Markdown + GFM + highlight.js with raw HTML disabled.

## Deployment

Multi-stage Node build and Nginx runtime, static assets only. SPA fallback supports deep links. `/healthz` reports static-container health. `/api/auth/*` proxies to a separately operated Better Auth service. FastAPI remains an external browser-accessible origin. Production excludes demo behavior and rejects the mock worker URL.
