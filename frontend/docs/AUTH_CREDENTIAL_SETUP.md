# Google and GitHub credential setup for Better Auth

This guide is for IncidentPilot's current configuration: frontend **http://localhost:3000**, FastAPI **http://localhost:8080**, and an external Better Auth process listening on host port **3001**. Its public address is still **http://localhost:3000**, because the frontend proxy forwards `/api/auth/*` to it.

> **Update (root gateway):** the public auth path is now `/auth`, so register `http://localhost:3000/auth/callback/google` and `http://localhost:3000/auth/callback/github`; JWKS is `/auth/jwks`. Replace `/api/auth` with `/auth` in the rest of this guide when using the root compose.
>
> **Update:** the root `compose.yaml` now runs the Better Auth service from `auth/`. Put the variables below in the root `.env` (service `auth`) and run `docker compose up -d`; the prerequisite and "external" wording below predates this.

**Prerequisite:** the repository currently contains a Better Auth browser client and auth proxy, not a running Better Auth server. Creating OAuth credentials or adding environment variables alone will not start that server. It must have a database, mounted Better Auth handler and JWT plugin. See [deployment](DEPLOYMENT.md).

## 1. Know which environment file owns each setting

| Location                                           | Settings                                                                                                                                      | Contains secrets?                    |
| -------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------ |
| External Better Auth service's private environment | BETTER_AUTH_SECRET, BETTER_AUTH_URL, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET, auth database connection | Yes                                  |
| frontend/.env                                      | VITE_API_BASE_URL, VITE_BETTER_AUTH_URL, AUTH_UPSTREAM, FRONTEND_PORT                                                                         | Public URLs/config only              |
| Backend service's environment                      | AUTH_ISSUER, AUTH_AUDIENCE, AUTH_JWKS_URL, CORS_ALLOWED_ORIGINS                                                                               | These particular settings are public |

Never prefix provider secrets with `VITE_`: those variables are compiled into browser assets. Do not paste credentials into chat, commit private .env files, or put Google/GitHub secrets in frontend Docker build args. The existing frontend Compose does not pass provider secrets to an auth service.

## 2. Create the Google OAuth client

1. Open [Google Cloud Console](https://console.cloud.google.com/) and select/create a project, for example **IncidentPilot AI Development**.
2. Configure the OAuth consent screen in **Google Auth Platform** (some console layouts expose it under **APIs & Services → OAuth consent screen**). Supply app name, support email and developer contact. Choose the audience appropriate to your account; for an external app in testing, add the Google accounts you will use as test users.
3. Open **Clients → Create client**, or **APIs & Services → Credentials → Create credentials → OAuth client ID**. Select **Web application**.
4. Use these values:

| Google field                  | Local value                                |
| ----------------------------- | ------------------------------------------ |
| Name                          | IncidentPilot Local Web                    |
| Authorized JavaScript origins | http://localhost:3000                      |
| Authorized redirect URIs      | http://localhost:3000/auth/callback/google |

5. Copy **Client ID** to `GOOGLE_CLIENT_ID` and **Client secret** to `GOOGLE_CLIENT_SECRET` in the Better Auth server environment. Save the secret privately when creating it.

Use the exact scheme, host, port and callback path. Basic sign-in does not need Gmail/Drive permissions. See [Better Auth Google configuration](https://better-auth.com/docs/authentication/google) and [Google web-server OAuth documentation](https://developers.google.com/identity/protocols/oauth2/web-server).

## 3. Create the GitHub OAuth app

1. Open [GitHub developer settings](https://github.com/settings/developers).
2. Choose **OAuth Apps → New OAuth App** (or **Register a new application**).
3. Enter:

| GitHub field               | Local value                                      |
| -------------------------- | ------------------------------------------------ |
| Application name           | IncidentPilot AI Local                           |
| Homepage URL               | http://localhost:3000                            |
| Application description    | Incident investigation and remediation assistant |
| Authorization callback URL | http://localhost:3000/auth/callback/github       |

4. Register the application. Copy its **Client ID** to `GITHUB_CLIENT_ID`.
5. Generate a client secret on the app settings page and save it privately as `GITHUB_CLIENT_SECRET`.

This walkthrough uses an **OAuth App**, which is sufficient for sign-in. No repository access is needed. The provider configuration below requests `user:email` for email access, including private email addresses. If you instead use a GitHub App, its account email-address permission must allow reading. See [GitHub registration instructions](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app) and [Better Auth GitHub setup](https://better-auth.com/docs/authentication/github).

## 4. Set the Better Auth server environment

Put this in the **external auth service's private .env**, or its deployment platform's secret/environment settings. Placeholder values below must be replaced there, not in frontend/.env.

```dotenv
# Public origin used to construct OAuth redirects; NOT the private port 3001.
BETTER_AUTH_URL=http://localhost:3000
BETTER_AUTH_SECRET=REPLACE_WITH_A_RANDOM_SECRET

GOOGLE_CLIENT_ID=REPLACE_WITH_GOOGLE_CLIENT_ID
GOOGLE_CLIENT_SECRET=REPLACE_WITH_GOOGLE_CLIENT_SECRET
GITHUB_CLIENT_ID=REPLACE_WITH_GITHUB_CLIENT_ID
GITHUB_CLIENT_SECRET=REPLACE_WITH_GITHUB_CLIENT_SECRET

# Example name used by the configuration below; not an automatic Better Auth variable.
# Use a separate auth database/schema, not the backend's application tables.
AUTH_DATABASE_URL=postgresql://AUTH_USER:AUTH_PASSWORD@DB_HOST:5432/incidentpilot_auth
```

Generate a high-entropy secret locally, for example with Node:

```powershell
node -e "process.stdout.write(require('node:crypto').randomBytes(32).toString('base64'))"
```

Store that generated value as `BETTER_AUTH_SECRET` and keep it stable across restarts. Better Auth documents a minimum 32-character high-entropy secret. Your server runtime must actually load the environment file; merely creating it does not load it into `process.env`. [Better Auth installation](https://better-auth.com/docs/installation).

The names `GOOGLE_CLIENT_ID`, etc. are explicitly mapped by server code. Adding them without configuring `socialProviders` does not enable login.

### Server configuration reference

Merge the following configuration into your **external auth service**, not `frontend/src`. This is a configuration example, not a complete server entry point. It assumes a PostgreSQL adapter through `pg`; use your service's existing supported database adapter if different.

```ts
import { betterAuth } from "better-auth";
import { jwt } from "better-auth/plugins";
import { Pool } from "pg";

function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`Missing environment variable: ${name}`);
  return value;
}

const publicOrigin = required("BETTER_AUTH_URL");

export const auth = betterAuth({
  baseURL: publicOrigin,
  basePath: "/api/auth",
  secret: required("BETTER_AUTH_SECRET"),
  trustedOrigins: [publicOrigin],
  database: new Pool({ connectionString: required("AUTH_DATABASE_URL") }),
  socialProviders: {
    google: {
      clientId: required("GOOGLE_CLIENT_ID"),
      clientSecret: required("GOOGLE_CLIENT_SECRET"),
    },
    github: {
      clientId: required("GITHUB_CLIENT_ID"),
      clientSecret: required("GITHUB_CLIENT_SECRET"),
      scope: ["user:email"],
    },
  },
  plugins: [jwt({ jwt: { issuer: publicOrigin, audience: publicOrigin } })],
});
```

Mount the auth handler at `/api/auth/*` using your service framework, and apply the core plus JWT-plugin database migrations using tools matched to that service's installed Better Auth version. The frontend currently pins Better Auth 1.4.3; avoid copying newer version-specific CLI commands without checking compatibility. Configure database TLS as required by your database host.

The JWT plugin supplies `/api/auth/token` and `/api/auth/jwks`; FastAPI needs these JWTs, not the raw session cookie. `BETTER_AUTH_SECRET` is not the backend's `AUTH_JWT_SECRET` and should not be copied into that setting for this JWKS setup. [Better Auth JWT plugin](https://better-auth.com/docs/plugins/jwt).

## 5. Configure the frontend connection

In frontend/.env (copy the existing .env.example if needed):

```dotenv
VITE_API_BASE_URL=http://localhost:8080
VITE_BETTER_AUTH_URL=http://localhost:3000
VITE_ENABLE_MOCK_API=false
FRONTEND_PORT=3000
AUTH_UPSTREAM=http://host.docker.internal:3001
```

The auth process must be reachable from the frontend container. For a host-run auth server, bind it to a reachable interface and restrict access appropriately; for a containerized auth server, use its service hostname on a shared Docker network. `AUTH_UPSTREAM` is an origin without `/api/auth` appended.

From frontend/:

```powershell
docker compose up --build -d --wait
```

Public `VITE_*` changes require rebuilding; auth-server secret changes require restarting/redeploying the **auth server**, not rebuilding the frontend. When using Vite locally, its default port is also 3000 and its auth proxy targets http://localhost:3001. Stop Compose first to avoid a port conflict; override the local proxy with process environment `DEV_AUTH_UPSTREAM` if needed.

## 6. Confirm the backend JWT settings

These values are shown for the backend operator; this documentation change does not edit backend files:

```dotenv
AUTH_ISSUER=http://localhost:3000
AUTH_AUDIENCE=http://localhost:3000
AUTH_JWKS_URL=http://localhost:3000/api/auth/jwks
AUTH_JWT_SECRET=
CORS_ALLOWED_ORIGINS=http://localhost:3000
```

`AUTH_JWKS_URL` must be reachable **from the backend process**. If FastAPI is in Docker, its localhost is that container, so use a reachable host/service address for JWKS, for example `http://host.docker.internal:3000/api/auth/jwks` when appropriate. Keep issuer and audience equal to the public value above. Backend API exposure remains port 8080.

## 7. Verify the full flow

1. Start external Better Auth with its database and migrations applied; start FastAPI on port 8080 and the frontend on port 3000.
2. Open http://localhost:3000/api/auth/get-session. Before login it should return an unauthenticated JSON response, not frontend HTML or a 502 proxy error.
3. Open http://localhost:3000/login and select **Continue with Google**. Complete consent and confirm return to onboarding/workspace. Sign out and repeat with GitHub.
4. Reload the page to confirm session restoration. Confirm `/api/auth/token` and `/api/v1/auth/me` succeed in browser network inspection; do not copy/log JWT values.
5. Confirm the JWT-plugin JWKS URL returns a public `keys` document once signing keys are provisioned. No private key should be exposed.

Provider callbacks are `/api/auth/callback/google` and `/api/auth/callback/github`. The SPA return page `/auth/callback` is a different route and must **not** be entered as the OAuth provider callback.

## Production values

For a public frontend at `https://incidentpilot.example.com`, use that origin for BETTER_AUTH_URL, VITE_BETTER_AUTH_URL, trustedOrigins, AUTH_ISSUER, AUTH_AUDIENCE and backend CORS. Register:

- Google: `https://incidentpilot.example.com/api/auth/callback/google`
- GitHub: `https://incidentpilot.example.com/api/auth/callback/github`

Use your real HTTPS API origin for VITE_API_BASE_URL. AUTH_UPSTREAM remains the private auth-service origin. Use separate development and production provider registrations/secrets to keep their configuration independent. Finish the providers' applicable publishing/verification requirements before public rollout.

## Troubleshooting

| Symptom                             | Check                                                                                                                                  |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| Google redirect_uri_mismatch        | BETTER_AUTH_URL and registered redirect URI must agree exactly, including port and `/api/auth/callback/google`                         |
| Google testing access blocked       | Consent audience, test-user list and chosen account                                                                                    |
| GitHub callback rejected            | OAuth app callback and public Better Auth origin; do not register private upstream port 3001                                           |
| GitHub email_not_found              | `user:email` scope; if using a GitHub App, its email-address read permission                                                           |
| `/api/auth/*` returns 502           | External auth server is missing/unreachable; inspect AUTH_UPSTREAM and listen address                                                  |
| `/api/auth/*` returns frontend HTML | Proxy/handler path is incorrect or missing                                                                                             |
| Login works but FastAPI returns 401 | JWT plugin, issuer/audience, reachable JWKS and applied JWT tables                                                                     |
| Missing client credentials          | Variables must be loaded into the auth server and mapped in socialProviders                                                            |
| State/cookie errors                 | Use localhost consistently instead of alternating with 127.0.0.1; check public base URL, trusted origin and proxy/cookie configuration |

Prepared against project configuration and linked official documentation on 2026-11-28. This guide does not create provider registrations, collect secrets, deploy the missing auth service or claim a live OAuth test.
