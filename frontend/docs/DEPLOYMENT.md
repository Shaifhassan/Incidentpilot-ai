# Deployment

## Local container

Run from frontend:

```sh
docker compose up --build -d --wait
docker compose ps
```

Open http://localhost:3000. Image is incidentpilot-web:local. `docker compose down` stops/removes this frontend container/network only; no backend/database services or volumes are defined.

| Setting | Default | When applied |
|---|---|---|
| FRONTEND_PORT | 3000 | Compose port publication |
| VITE_API_BASE_URL | http://localhost:8080 | Image build, browser-visible FastAPI origin |
| VITE_BETTER_AUTH_URL | http://localhost:3000 | Image build, public Better Auth origin |
| AUTH_UPSTREAM | http://host.docker.internal:3001 | Container startup, external auth service origin |

Copy .env.example to .env to override. Rebuild for VITE changes; recreate container for AUTH_UPSTREAM changes. These values are public URLs, not secrets. The upstream service keeps its own OAuth/database/JWT secrets.

The backend .env.example expects CORS/public auth issuer/audience at localhost:3000 and JWKS at /api/auth/jwks. Configure the external Better Auth service base URL accordingly, Google/GitHub social providers, trusted frontend origin, and JWT plugin with matching issuer/audience. Nginx preserves /api/auth paths and forwards the public Host. AUTH_UPSTREAM is the private origin without an /api/auth suffix. If using a remote auth service directly, set VITE_BETTER_AUTH_URL to that service and configure its trusted origin/cookies and the backend issuer/JWKS correspondingly.

Backend running in another container cannot reach this frontend through its own localhost. Its operator must configure AUTH_JWKS_URL to a reachable host/service URL while keeping the token issuer/audience equal to the public issuer. No backend settings are changed by this project.

## Standalone image

```sh
docker build --build-arg VITE_API_BASE_URL=http://localhost:8080 --build-arg VITE_BETTER_AUTH_URL=http://localhost:3000 -t incidentpilot-web:local .
docker run --rm --add-host host.docker.internal:host-gateway -p 3000:80 -e AUTH_UPSTREAM=http://host.docker.internal:3001 incidentpilot-web:local
```

The Node build stage is discarded. Runtime contains Nginx/static assets; no Python, application database, provider keys or Node auth server. Health check GET /healthz reports static serving health only, not external auth/API readiness. Deep routes fall back to index.html. /mockServiceWorker.js returns 404 in production. Assets are immutable-cached; index.html is not cached.

## Hosted deployments

Use pnpm build and publish dist on Vercel, Netlify, Cloudflare Pages or another static host. Configure SPA fallback to /index.html, public build variables, HTTPS and a separate auth origin or /api/auth reverse proxy. For Railway/Render use this Dockerfile and expose container port 80. External FastAPI must allow the exact frontend CORS origin; SSE proxies must disable buffering and permit long-lived responses. Use HTTPS for all public origins. Configure OAuth provider callbacks on the Better Auth service (/api/auth/callback/google and /api/auth/callback/github), with frontend return URL /auth/callback.

## Development demo

PowerShell: `$env:VITE_ENABLE_MOCK_API='true'; pnpm dev`. Shell: `VITE_ENABLE_MOCK_API=true pnpm dev`. Demo banner is mandatory. No mock sign-in is available in production, even if the VITE flag is set. To use the real frontend on port 3000 without Docker, stop the Compose frontend first and run `pnpm dev -- --port 3000`; Vite proxies /api/auth to http://localhost:3001 (override with process environment DEV_AUTH_UPSTREAM).

## Troubleshooting

- Login/session 502: AUTH_UPSTREAM is unavailable; start/configure external Better Auth. A healthy frontend alone cannot perform OAuth.
- API connection refused: start the separately managed API on port 8080 or rebuild with its actual browser URL.
- 401: verify JWT plugin, issuer/audience/JWKS and cookie/session configuration.
- SSE reconnecting: inspect API availability and proxy buffering/idle timeout; never add tokens to URLs.
- Build context excludes .env and test artifacts. Pass public URLs through build args, not copied secret files.


## Google and GitHub credentials

Follow [the credential setup guide](AUTH_CREDENTIAL_SETUP.md) for provider-console registration, exact callback URLs, server-only environment variables, JWT configuration and troubleshooting.
