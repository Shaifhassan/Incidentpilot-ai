# Authentication & authorization

## Model
* **Identity provider:** [Better Auth](https://www.better-auth.com) running in the TypeScript frontend project
  (sign-in methods, OAuth providers and sessions are configured there). With its **`jwt` plugin** it issues
  short-lived signed JWTs and publishes the public keys at `<better-auth-url>/api/auth/jwks`.
* The frontend sends that JWT to this API as `Authorization: Bearer <jwt>`. The browser session cookie is **not**
  used by this API.
* **This API never handles passwords or runs an OAuth server.** It only verifies tokens.
* Authentication is independent of where PostgreSQL is hosted (Neon, Supabase DB, Railway, local). Better Auth
  needs its own tables: keep them in a separate database or schema from this API's, otherwise
  `alembic revision --autogenerate` will try to drop them.

## Configuration
| Variable | Value |
|---|---|
| `AUTH_ISSUER` | Better Auth `jwt.issuer` (defaults to its base URL, e.g. `https://app.example.com`) |
| `AUTH_AUDIENCE` | Better Auth `jwt.audience` (defaults to its base URL). Required in production |
| `AUTH_JWKS_URL` | `<better-auth-url>/api/auth/jwks` (asymmetric keys: EdDSA, RS256 or ES256) |
| `AUTH_JWT_SECRET` | Optional HS256 shared secret, for local/staging smoke tests only. Leave empty with JWKS |
| `AUTH_LEEWAY_SECONDS` | Clock skew tolerance (default 30) |
| `AUTH_ALLOW_QUERY_TOKEN_FOR_SSE` | Allow `?access_token=` on the SSE endpoint (default true) |

In `APP_ENV=production` the app refuses to start without `AUTH_ISSUER`, `AUTH_AUDIENCE` and one of
`AUTH_JWKS_URL`/`AUTH_JWT_SECRET`.

Better Auth side (frontend project), for reference:
```ts
import { betterAuth } from "better-auth";
import { jwt } from "better-auth/plugins";

export const auth = betterAuth({
  baseURL: "https://app.example.com",
  plugins: [jwt({ jwt: { issuer: "https://app.example.com", audience: "https://app.example.com" } })],
});
```
Check the Better Auth `jwt` plugin documentation for the installed version: defaults (issuer, audience, expiry,
signing algorithm) and option names can change between releases.

## Verification rules (`app/auth/jwt.py`)
1. `Authorization: Bearer <token>` required (401 `unauthenticated` otherwise).
2. Header `alg` must be in the allowed set (asymmetric set for JWKS; `HS256` only for the shared secret) –
   prevents algorithm-confusion attacks.
3. Signature verified with the JWKS key matching `kid` (cached 10 min) or the shared secret.
4. `exp` and `sub` required; `iss` and `aud` must match configuration.
5. Errors: `401 token_expired`, `401 invalid_token`, `503 auth_not_configured` / JWKS unavailable.

There is no `role` check: Better Auth tokens carry no Supabase-style role, and issuer plus audience pinning is what
ties a token to this application.

## User synchronization
* There is no sync endpoint. The first authenticated request creates the `users` row (and an empty
  `user_settings` row); later requests refresh `email`, `display_name`, `avatar_url` and `auth_provider` when the
  claims changed, and refresh `last_login_at` at most once per hour. `GET /api/v1/auth/me` is a convenient first call.
* Claim mapping: `sub` → `external_id`; `email`; `name` → display name; `image` → avatar; optional `provider`
  → `auth_provider` (Better Auth does not include it by default; add it with the plugin's `definePayload` if wanted).
* **Changing identity provider changes `external_id` values.** Users created under another provider are not
  matched to the new ids, so switch providers before real data exists or migrate `users.external_id` first.

## Authorization
* Every private resource (conversations, messages, investigations, events, attachments and files, knowledge
  documents and their vectors, settings, webhooks and deliveries) is looked up **scoped to the caller**
  (`app/repositories/resources.py`). Resources owned by someone else return **404**, not 403, to avoid leaking
  existence.
* System knowledge-base documents are readable by everyone and **read-only** (403 `read_only_document` on
  delete/reindex). They are managed with `scripts/seed_knowledge_base.py`.
* Vector search is pre-filtered by owner in LanceDB, so private chunks never appear in other users' results.

## SSE authentication
Browsers' `EventSource` cannot set headers. Use either:
* `fetch`-based SSE (e.g. `@microsoft/fetch-event-source`) with the `Authorization` header (**recommended**), or
* `EventSource(\`${api}/api/v1/investigations/${id}/events?access_token=${token}\`)`.
The API does not write access logs containing query strings (uvicorn access log disabled; own logs record path
only). Tokens are short-lived; fetch a fresh one, reconnect and resume with `Last-Event-ID`.

## Testing approach (no bypass)
There is **no development authentication bypass** in the codebase. Automated tests generate an RSA key pair,
sign real RS256 tokens and inject the public key into `TokenVerifier(key_resolver=...)`, exercising the same
verification path as production. `scripts/smoke_test.py` uses the HS256 shared-secret mode against local/staging
deployments configured with `AUTH_JWT_SECRET`.

## Frontend snippet
```ts
// authClient = createAuthClient({ plugins: [jwtClient()] })
const { data } = await authClient.token();           // short-lived JWT; request a new one when it expires
const res = await fetch(`${API}/api/v1/auth/me`, {
  headers: { Authorization: `Bearer ${data!.token}` },
});
```
