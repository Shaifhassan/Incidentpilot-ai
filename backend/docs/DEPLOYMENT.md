# Deployment

The API ships as one CPU-only Docker image (`Dockerfile`, Python 3.12, non-root uid 10001, port 8000,
`HEALTHCHECK` on `/health`, graceful shutdown on SIGTERM). PostgreSQL is external; persistent data lives in one
volume mounted at `/data`:

| Path | Content | Size (MVP) |
|---|---|---|
| `/data/lancedb` | LanceDB vector tables | MBs–GBs depending on corpus |
| `/data/attachments` | uploaded files + redacted extracted text + KB originals | depends on usage |
| `/data/model-cache` | Hugging Face cache (`HF_HOME`): `BAAI/bge-small-en-v1.5` (~130 MB) + `cross-encoder/ms-marco-MiniLM-L-6-v2` (~90 MB) | ~220 MB |

## Resources
* **CPU only** – no GPU. 1–2 vCPU is enough for the hackathon load; embeddings/reranking run in a thread pool.
* **Memory:** measured **732 MiB** (`docker stats`) for the API container after seeding and a search, i.e. with both
  models loaded (torch CPU + models + app). Expect peaks during PDF parsing/indexing and concurrent investigations.
  Use **≥ 1.5 GB** (2 GB recommended; compose sets a 3 GB limit).
* Image size ≈ 2.1 GB (torch CPU wheel dominates).
* First use downloads the models (~220 MB) into `/data/model-cache` (needs outbound HTTPS to huggingface.co)
  unless pre-downloaded: `docker run … incidentpilot-api download-models` or build with
  `--build-arg PRELOAD_MODELS=1`. Set `PRELOAD_MODELS=true` to warm them at startup.
* **Run a single worker** (the entrypoint does): jobs and SSE notifications are in-process.

## Configuration
Copy `.env.example` to `.env`. Minimum for production (`APP_ENV=production` validates these at startup):
```dotenv
APP_ENV=production
DATABASE_URL=postgresql://…
AUTH_ISSUER=https://<better-auth-host>
AUTH_AUDIENCE=https://<better-auth-host>
AUTH_JWKS_URL=https://<better-auth-host>/api/auth/jwks
APP_ENCRYPTION_KEY=<python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())">
CORS_ALLOWED_ORIGINS=https://your-frontend.example.com
TAVILY_API_KEY=tvly-…            # optional
```
No global OpenRouter key exists; users store their own. **Keep `APP_ENCRYPTION_KEY` stable** – rotating it makes
stored OpenRouter keys and webhook secrets unreadable (users must re-enter them).

### PostgreSQL providers
`DATABASE_URL` accepts libpq-style URLs; the app converts them for asyncpg:
| Provider | Example | Notes |
|---|---|---|
| NeonDB | `postgresql://u:p@ep-x.eu-central-1.aws.neon.tech/db?sslmode=require&channel_binding=require` | `sslmode`/`channel_binding` handled; TLS required |
| Supabase (session pooler / direct) | `postgresql://postgres.<ref>:p@aws-0-<region>.pooler.supabase.com:5432/postgres` | TLS |
| Supabase (transaction pooler) | `…pooler.supabase.com:6543/postgres` | prepared statements auto-disabled (port 6543 / `pooler` host / `?pgbouncer=true`) |
| Railway | `postgresql://postgres:p@<host>.railway.app:<port>/railway` (or private `postgres.railway.internal`) | TLS `require` for public host; set `DATABASE_SSL_MODE=disable` on the private network if needed |
| Local / self-hosted | `postgresql://incidentpilot:pw@db:5432/incidentpilot` | TLS disabled for `localhost`/`db`/`postgres` hosts |
Overrides: `DATABASE_SSL_MODE` (`disable|require|verify-ca|verify-full`), `DATABASE_SSL_ROOT_CERT`,
`DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`, `DATABASE_USE_NULL_POOL`, `DATABASE_DISABLE_PREPARED_STATEMENTS`.

## Migrations
```bash
docker run --rm --env-file .env incidentpilot-api migrate          # alembic upgrade head
# or set RUN_MIGRATIONS=true so `serve` migrates before starting (compose default)
uv run alembic upgrade head                                           # from a dev checkout
```
Create new migrations with `uv run alembic revision --autogenerate -m "…"` against a PostgreSQL database and
review them (`uv run alembic check` must report no drift).

## Seed the shared knowledge base
```bash
docker run --rm --env-file .env -v incidentpilot-data:/data incidentpilot-api seed --prune
# or SEED_KNOWLEDGE_BASE=true on serve (idempotent; unchanged files are skipped)
```

## Docker
```bash
docker build -t incidentpilot-api .
docker run --env-file .env -p 8000:8000 -v incidentpilot-data:/data incidentpilot-api
```
Entrypoint commands: `serve` (default), `migrate`, `seed [--prune] [--force]`, `download-models`, or any command.
`PORT` (Railway/Render) overrides `APP_PORT`.

### Compose
```bash
docker compose up --build                                         # external DB from .env DATABASE_URL
docker compose -f compose.yaml -f compose.local-db.yaml up --build  # bundled PostgreSQL 17
```
`HOST_PORT` selects the published host port (container port is always 8000). `RUN_MIGRATIONS` defaults to `true`.

## Platforms
* **Railway:** deploy from the repo (Dockerfile auto-detected). Add a volume mounted at `/data`. Variables from
  `.env.example`; add the Railway PostgreSQL plugin or an external `DATABASE_URL`; set `RUN_MIGRATIONS=true`.
  Healthcheck path `/health`. Railway injects `PORT`.
* **Render:** Web Service → Docker; add a persistent disk at `/data`; health check `/health`; env vars as above.
* **VPS:** `docker compose up -d` behind a reverse proxy (Caddy/Nginx) with TLS. For SSE disable proxy buffering
  (`proxy_buffering off;` – the API also sends `X-Accel-Buffering: no`) and use read timeouts > heartbeat (15 s).
* **Fly.io / others:** any platform with a persistent volume and ≥1.5 GB RAM works.

## Operations
* Probes: liveness `GET /health`; readiness `GET /ready` (DB, storage, vector store; 503 if any fails).
* Logs: JSON lines to stdout with `request_id`, `user_id`, `investigation_id`; secrets are redacted.
* Optional LangSmith tracing: `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`. Traces contain prompts with
  *redacted* attachment digests – enable only if that is acceptable for your data.
* Restarts: in-flight investigations are marked `failed` with `error_code=interrupted` at next startup (users can
  resubmit). Pending/indexing documents are marked `failed` (use reindex).
* Backups: PostgreSQL (provider backups) + the `/data` volume (attachments and LanceDB). LanceDB can be rebuilt
  from originals with reindex/seed.

## Validated (see docs/IMPLEMENTATION_PROGRESS.md)
`docker build`, `docker compose -f compose.yaml -f compose.local-db.yaml up`, migrations + seed in the container,
healthcheck `healthy`, non-root user, `/docs`, and `scripts/smoke_test.py` against the container. Cloud platforms
(Railway/Render) were **not** deployed from this environment.
