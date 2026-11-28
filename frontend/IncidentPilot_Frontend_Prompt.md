# IncidentPilot AI — Frontend Engineering & Design Specification

## 1. Role and objective
Act as a senior frontend engineer, SaaS product designer and UI/UX specialist. Build a beautiful, responsive, independently deployable TypeScript SPA for IncidentPilot AI, a multi-agent incident investigation and remediation assistant. The experience should be inspired by ChatGPT but use original branding. Communicate with an external Python FastAPI backend over REST and SSE. Do not implement AI, agents, RAG, databases or a Node backend. Deliver a real application, not just mockups or scaffolding. Prioritize a polished working hackathon MVP.

## 2. Product overview
**IncidentPilot AI — Your intelligent incident response team.** Engineers describe issues or attach logs and reports, watch collaborating agents investigate, and receive evidence-backed causes and remediation plans. Users sign in via Google/GitHub, bring their own OpenRouter key, select default and per-agent models, manage conversations and documents, view live progress and citations, ask follow-ups and send approved reports to webhooks.

## 3. Technology stack
| Component | Technology |
|---|---|
| Language/framework | TypeScript strict, React, Vite |
| Styling | Tailwind CSS, shadcn/ui |
| Icons/animation | Lucide React, Motion |
| Routing | React Router |
| State | Zustand for UI, TanStack Query for server state |
| Forms | React Hook Form, Zod |
| Content | React Markdown, Shiki or equivalent |
| Auth | Better Auth React client |
| API | Fetch, authenticated SSE, OpenAPI TypeScript |
| Testing | Vitest, Playwright, Mock Service Worker |
| Package manager | pnpm |
| Deployment | Static hosting or Nginx Docker |

Pin compatible versions, commit lockfile. No Next.js, custom Node backend or SSR.

## 4. Visual design
Premium minimalist professional SaaS, inspired by ChatGPT, Claude, Linear and Perplexity without copying branding/assets. Clean typography, generous whitespace, subtle depth, consistent spacing, responsive interactions and purposeful animations. Avoid generic AI dashboard aesthetics, excess gradients, glassmorphism, oversized cards and badges. Neutral palette with restrained emerald/teal accent; soft charcoal dark mode and warm neutral light mode. Geist or Inter; JetBrains Mono for technical code. Light/dark/system themes, reusable design tokens, icons rather than emoji controls.

## 5. Application layout
- **Left sidebar:** logo, New Investigation, history search, recent conversations grouped Today/Yesterday/Previous 7 Days/Older, open/rename/delete menus, Knowledge Base, Settings and profile. Collapsible on desktop, drawer on mobile.
- **Main workspace:** header, conversation title, centered readable message history, assistant reports and agent activity, bottom composer.
- **Optional right panel:** source citations, evidence, public execution details and investigation metadata; only open on demand.

## 6. Authentication
Use Better Auth Google and GitHub OAuth through an externally hosted Better Auth service. The SPA does not host an auth server. Use cookie sessions and obtain a JWT from the service JWT plugin for backend Bearer authentication; the backend must trust that issuer and JWKS. Provide polished login, session restoration, refresh, sign out and protected routes. No email/password for MVP. After login obtain access token, call backend `/auth/me` to synchronize identity, then load profile/settings, check key/model and navigate to onboarding or workspace. Attach Bearer access token to private requests. Better Auth is identity only; do not access application PostgreSQL directly. Handle expired sessions.

## 7. Onboarding
Welcome → Connect OpenRouter (password field, show/hide, link https://openrouter.ai/keys, test/save using API) → select default model from backend catalog → start investigating. Skip if configured. Users can browse without a key but must configure valid key/model before investigation. Show actual validation results.

## 8. Chat workspace
Empty state: “What are we investigating today?” with subtitle explaining issue descriptions and attachments. Suggested prompts: application errors, database connectivity, Docker failures, API outages and multi-log investigations. Suggestions populate composer. User messages right aligned; assistant responses open, readable, chronological. Render Markdown, headings, tables, lists, code with copy, inline citations, references and expandable sections. Auto-scroll only near bottom; provide scroll-to-bottom control.

## 9. Composer
Bottom-anchored auto-expanding multiline input, attachment button, drag/drop, previews, send and stop investigation. Enter submits, Shift+Enter newline; respect IME composition. Disable send while uploads pending or both text and attachments empty. Preserve draft on recoverable errors. Use backend cancellation rather than pretending stopping UI stops the job.

## 10. Incident attachments
Support multiple `.log`, `.txt`, `.md`, `.json`, `.csv`, `.pdf` files according to backend limits. Validate size/type, show progress/status, remove/retry and download previous attachments. Preview icon, filename, size and status. Multipart upload via `/attachments`, reference returned IDs in message submission. Backend processes and stores files. Never send files directly to OpenRouter/Tavily. Distinguish conversation attachments from persistent indexed KB documents.

## 11. Live progress
Submit message → HTTP 202 → investigation ID → SSE subscription → public progress → retrieve result on completion. Collapsible timeline of analysis, code extraction, query planning, KB/web research, merging/deduplication/reranking, cause investigation, remediation, evaluation, retry and final report. Show pending/running/completed/failed/cancelled, spinner and check icons. Display research iterations. Only show public summaries and metadata, never private reasoning. Do not fake token streaming when backend provides only progress and final results.

## 12. Agent visualization
Compact expandable timeline (not workflow editor) for Incident Analyzer, Research Planner, Root Cause Investigator, Remediation Agent, Evaluation Agent and Report Builder. Show actual status, model, duration, iteration and public summary if supplied. Never fabricate data.

## 13. Structured incident report
Render backend result as a polished assistant response: title, severity, summary, affected technologies/services, probable root causes, supporting evidence, alternatives, limitations, diagnostics, remediation cookbook, verification, rollback, sources and missing information. Each recovery step may include title, description, command example, risk, outcome and precautions. Copy commands only; never execute. Distinguish observed facts from inferred conclusions and label insufficient evidence. Actions: copy response, sources, activity, send webhook, follow-up. Markdown export is stretch. Backend result is authoritative.

## 14. Citations
Numbered inline references where available, click to show popover/context panel with actual title, URL, source type, excerpt, document, technology, log filename/line, retrieval date and relevance score if provided. Distinguish KB, official docs, web, uploaded logs and historical incidents. Safe external links open in new tab. No invented citations.

## 15. Knowledge Base management
Overview with actual total/indexed documents, chunks and attention counts. Table: document name, technology, category, source, index status, chunk count, added date, actions. Search/filter/paginate where supported. Add Documents dialog with multiple files if permitted, title, technology, category, version, source URL, optional description. Categories: official docs, error references, troubleshooting, recovery runbooks, historical incidents, system architecture, general references. Show actual pending/processing/indexed/failed status using polling or events. View metadata, reindex, delete and retry. Distinguish shared system vs private user documents; no unauthorized edits. Provide small retrieval playground using backend search, returning evidence excerpts and metadata. No client-side embeddings or reranking.

## 16. Settings
Tabs: General, OpenRouter API, AI Models, Integrations, Appearance. Profile name/email/avatar/account/sign out. Key controls: add/replace/remove/test, backend connection state, masked key or configured status. Password field cleared after save. Explain charges go to user's OpenRouter account. Never retrieve raw stored key or persist raw key in browser storage, logs or build variables.

## 17. AI model configuration
OpenRouter only; no provider selector or browser calls to OpenRouter. Searchable dynamic catalog from backend with IDs/names/context/pricing/tool and structured-output capabilities if available. Default model plus per-agent overrides for all six agents; inherit default, reset override/all, optional temperature and max output tokens when supported. Warn about incompatible models. Compact settings table, show resolved inherited model. Persist through API. No hardcoded models or prices.

## 18. Integrations
Generic webhook management: create, edit, delete, enable/disable, test and delivery history. Fields: name, URL, optional secret, enabled. Treat secrets as sensitive. Report action opens dialog, selects enabled integration, previews report summary, requests explicit confirmation, sends via backend and displays actual delivery status. No direct Slack/Jira implementation or client-side webhook execution.

## 19. API architecture
`VITE_API_BASE_URL` points to separate FastAPI service; prefix `/api/v1`. Backend `/openapi.json` is authoritative. Generate TypeScript types using OpenAPI tooling. Central client handles base URL, auth, JSON, multipart, cancellation, errors, refresh and parsing. Domain services for auth, conversations, messages, attachments, investigations, KB, settings, models, webhooks. No scattered fetch calls inside components. Development mocks must follow the agreed contract; never silently invent production endpoints or fields.

## 20. Expected API endpoints
All paths below relative to `/api/v1` except `/health` and `/ready`. Validate against actual OpenAPI before integration.

| Method | Endpoint |
|---|---|
| GET | /health |
| GET | /ready |
| GET | /info |
| GET | /auth/me |
| GET | /auth/me (also synchronizes identity; no separate /auth/sync endpoint) |
| GET, PATCH | /settings |
| PUT, DELETE | /settings/openrouter-key |
| POST | /settings/openrouter-key/test |
| GET | /models |
| GET, PUT | /settings/agents |
| GET, POST | /conversations |
| GET, PATCH, DELETE | /conversations/{id} |
| GET, POST | /conversations/{id}/messages |
| POST | /attachments |
| GET, DELETE | /attachments/{id} |
| GET | /attachments/{id}/download |
| GET | /investigations |
| GET | /investigations/{id} |
| GET | /investigations/{id}/result |
| GET | /investigations/{id}/events |
| GET | /investigations/{id}/event-history |
| POST | /investigations/{id}/cancel |
| GET | /knowledge-base/stats |
| GET, POST | /knowledge-base/documents |
| GET, DELETE | /knowledge-base/documents/{id} |
| POST | /knowledge-base/documents/{id}/reindex |
| POST | /knowledge-base/search |
| GET, POST | /webhooks |
| PATCH, DELETE | /webhooks/{id} |
| POST | /webhooks/{id}/test |
| GET | /webhooks/{id}/deliveries |
| POST | /investigations/{id}/webhooks/{webhook_id}/send |

## 21. SSE integration
Build reusable fetch-based authenticated SSE client/hook (native EventSource cannot set arbitrary Authorization headers). Support event parsing, Bearer token, sequence tracking, reconnect with backoff, heartbeat, deduplication, cancellation and cleanup. Recover missed events using last event ID/sequence per backend contract.

Events: `investigation.started`, `attachment.processing`, `attachment.processed`, `agent.started`, `agent.completed`, `research.started`, `research.query.generated`, `retrieval.completed`, `reranking.completed`, `evaluation.completed`, `research.retry`, `investigation.completed`, `investigation.failed`, `investigation.cancelled`.

On completion close stream, fetch result, refresh conversation, render report. On reload fetch job status and event history; reconnect if active without starting duplicate investigations.

## 22. State management
TanStack Query for profiles/settings, conversations/messages, investigations, KB documents, model catalog, agent settings and webhooks. Zustand for sidebar/theme/drafts/attachment selections/dialogs/panels/activity expansion. Avoid duplicated server state. Clear sensitive and account-specific state on logout or account switch.

## 23. Routes
```text
/login
/auth/callback
/onboarding
/app
/app/chat/:conversationId
/app/knowledge-base
/app/settings/general
/app/settings/api
/app/settings/models
/app/settings/integrations
/app/settings/appearance
```
Protected routes, direct navigation and refresh support, persistent SPA shell.

## 24. Loading, empty and error states
Skeletons for history, documents, catalog, settings, messages. Helpful empty states for no conversations/documents/key/webhooks/results. Handle unavailable backend, invalid/missing key, quota/credit/rate-limit, incompatible model, upload, investigation, SSE, indexing, delivery and session errors. Preserve drafts; retry where appropriate. No raw stack traces.

## 25. Responsive design and accessibility
Desktop, laptop, tablet and mobile. Sidebar drawer, full-width chat, accessible composer, adaptive settings, scrollable tables or compact cards, sources as sheets. Keyboard navigation, visible focus, labels, screen-reader progress, contrast, reduced motion and modal focus management.

## 26. Security
No backend secrets, OpenRouter keys in build/browser persistence, or Better Auth server secret in browser. Safe Markdown; disable/sanitize raw HTML; restrict unsafe URLs; no command execution; validate uploads; respect auth/ownership errors; HTTPS in production; no tokens in query strings or confidential logs in console. Backend security is authoritative.

## 27. Project structure
```text
incidentpilot-web/
  public/
  src/
    app/router.tsx
    app/providers.tsx
    components/ui/
    components/layout/
    components/common/
    features/auth/
    features/onboarding/
    features/chat/
    features/conversations/
    features/attachments/
    features/investigations/
    features/knowledge-base/
    features/models/
    features/settings/
    features/webhooks/
    api/client.ts
    api/generated/
    api/services/
    hooks/
    stores/
    lib/
    mocks/
    styles/
    types/
    main.tsx
  tests/
  e2e/
  docs/
  Dockerfile
  nginx.conf
  package.json
  pnpm-lock.yaml
  vite.config.ts
  tsconfig.json
  .env.example
  AGENTS.md
  README.md
```
Keep related code together and avoid unnecessary abstractions.

## 28. Environment
```dotenv
VITE_APP_NAME="IncidentPilot AI"
VITE_API_BASE_URL=http://localhost:8080
VITE_BETTER_AUTH_URL=http://localhost:3000

VITE_ENABLE_MOCK_API=false
VITE_MAX_UPLOAD_SIZE_MB=20
```
Only public configuration in VITE variables; authoritative upload limits from backend where available. No database credentials or private keys.

## 29. Mock development
Use development-only MSW or equivalent; synthetic fixtures for auth, history, messages, models, settings, documents/index states, integrations, structured results and SSE. Scenarios: Oracle connection failure, Docker OOM, Nginx gateway, cascading failure, insufficient evidence with retry. Visibly identify mock mode and prohibit mock auth bypass in production. Switch real/mock without rewriting UI. Document assumptions until actual contract is available.

## 30. Testing
Vitest component/unit tests for API client, auth, composer, uploads, Markdown, reports, model/key settings, SSE parser, state transitions and indexing. Playwright tests for protected routes, key setup, create/send chat, attachments, progress, report/citations, KB upload, model overrides, webhook and mobile. Deterministic mocks plus real end-to-end integration when available. Do not claim live success from mocks.

## 31. Docker and deployment
Standalone Vite build, multi-stage Node build/Nginx runtime Dockerfile, SPA route fallback, static assets only. No Python packaged with frontend. Support Docker and Vercel/Netlify/Cloudflare Pages/Railway/Render/static hosting. Document build args for Vite public variables or safe runtime public config. Configure backend URL, OAuth redirects, Better Auth trusted origins, JWT issuer/JWKS and public service URL, backend CORS, HTTPS and long-lived SSE.
```bash
docker build -t incidentpilot-web .
docker run -p 3000:80 incidentpilot-web
```

## 32. Milestones
1. React/Vite/TS, design system, themes, branding, shell, routing, mocks.
2. Google/GitHub auth, protected routes, onboarding, key/default model.
3. History, chat, composer, attachments, Markdown/code, SSE, reports/citations.
4. KB overview, uploads/index status, metadata/reindex/delete/search playground.
5. Settings, models/overrides, webhooks and report delivery.
6. Generate OpenAPI types, integrate real API, validate auth/uploads/SSE/complete flow, responsive review, Docker and docs.
Run type checks, lint and relevant tests after each milestone.

## 33. MVP priorities
**P0:** polished ChatGPT-style UI, Google/GitHub login, BYOK, conversations, composer/attachments, progress, structured report/citations, KB upload/management, real API.

**P1:** per-agent model switching, webhook management/delivery, KB search playground, mobile, deployment and end-to-end tests.

**P2:** advanced workflow visualization, token/cost display if supplied, report exports, filters, further polish.

## 34. Definition of done
Production TypeScript and Docker builds succeed; OAuth and restored sessions work; key validation and dynamic model selection/per-agent overrides work; conversation management, attachments, investigation progress and final cited reports work; KB upload/management and webhooks work; real Python integration tested; light/dark and desktop/mobile usable; essential tests pass; deployment documented.

## 35. Engineering and design instructions
Before implementation write concise architecture, design system, API review, reusable layout plan and milestones. Implement incrementally. Every visible control must work or clearly indicate why unavailable. Avoid fake statistics, invented model data, placeholder content and decorative clutter. Use mock responses only in clearly marked dev/test. Inspect rendered desktop/mobile layouts. If backend contract is missing, record assumptions and implement replaceable mocks. Choose reasonable defaults and document decisions/limitations. Deliver source, reusable components, API services, mocks, tests, Docker and deployment docs. Build a publicly demonstrable, working SaaS application.



## Implementation contract clarifications
Confirmed against backend/docs/openapi.json: KB indexing uses pending/indexing/indexed/failed; KB upload has no description field; ActionStep has no separate precautions property. Render supported fields and record differences in docs/TECHNICAL_DECISIONS.md. Deployment defaults per user: frontend/public auth http://localhost:3000 and FastAPI http://localhost:8080. The static container proxies /api/auth to an externally operated Better Auth service.

