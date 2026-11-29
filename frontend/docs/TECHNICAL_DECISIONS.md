# Technical decisions

## 2026-11-28 — identity and deployment

User requested Better Auth in place of Supabase before implementation; source specification was updated first. Better Auth client uses cookie sessions and the JWT plugin, per https://better-auth.com/docs/plugins/jwt. Backend sample expects public issuer/audience at frontend origin. Public auth URL therefore defaults to http://localhost:3000 and Nginx proxies /api/auth to AUTH_UPSTREAM (default external host service on 3001). User specified FastAPI port 8080 and frontend port 3000; frontend configuration follows those values even though backend .env.example lists internal port 8000. Backend files were not edited.

The specification prohibits a Node backend. The frontend image therefore does not implement or bundle a Better Auth server/database. Operators must provide that external service, OAuth credentials and JWT-plugin configuration. This is an explicit deployment dependency, not a mock identity implementation.

Serialize /auth/me before parallel feature requests. Real FastAPI testing exposed duplicate first-login user creation under concurrent calls; this frontend sequencing avoids triggering it without changing backend code.

## Contract-driven deviations

- Removed expected /auth/sync call: /auth/me already synchronizes identity.
- KB uses backend's `indexing` status (not generic `processing`). Unsupported description input is explicitly explained, not silently discarded.
- Report steps render all supported fields; separate precautions do not exist in ActionStep. Backend risk/description/expected outcome remain authoritative.
- Agent model/duration shown only when supplied; no guessed metadata. Dynamic catalog contains no production hardcoded prices/models.
- Uploads show real uploading/processed/failure state rather than invented byte percentages. Fetch upload does not expose a reliable upload-progress percentage.
- History search filters loaded pages because the backend history endpoint has no search parameter; “Load more history” expands search scope.

## UI and state

Tailwind is integrated with CSS design tokens/layout, Radix accessible dialogs and shadcn-style local primitives (not a copied prebuilt dashboard). Motion honors reduced motion. Inter and JetBrains Mono are local assets. React Hook Form/Zod handle webhook validation; native constrained inputs handle small settings forms.

TanStack Query owns server data; Zustand owns transient drafts/uploads/sidebar/theme. Only theme persists in production. Development-only synthetic fixtures persist in session storage so reload tests can recover jobs; no real credentials enter fixtures. Async draft/upload completions are guarded by account generation.

## Reliability and verification

Authenticated fetch SSE supports replay/history, deduplication, backoff, idle timeout and abort. Job polling complements streaming. Mutations have no automatic retries because message creation and deliveries are not idempotent in the contract. A new conversation is retained after failed submission to avoid duplicate conversation creation on retry.

Feature routes are lazy-loaded. An attempted vendor split caused a production chunk-order failure and was removed; production smoke tests guard against build-only confidence.

Integration harness lives under frontend/scripts, imports the unchanged backend test fixtures, disables reading backend .env, forces temporary SQLite/storage, generates test JWTs and uses fake OpenRouter/Tavily/webhook transports. It is never part of the Nginx runtime.

## Credential documentation

Provider secrets are documented exclusively for the external auth runtime; frontend/.env remains public connection configuration. AUTH_DATABASE_URL in the guide is an explicitly mapped example variable, not a built-in Better Auth setting. The server configuration is a reference, not an implemented auth service.

## Slack incoming webhooks

Integrations offers Slack as a webhook type when creating a destination. The URL is entered as a password
and can be replaced when editing. Approved report sends use the existing destination picker and confirmation.
