# Deploy to Google Cloud Run (no Secret Manager)

Uses `google-compose.yaml`, which deploys all services as one Cloud Run service behind an nginx
gateway. Settings come from a git-ignored `.env` file. `compose.yaml` is for local/VPS use and is not touched.

## 1. Prerequisites

- A Google Cloud project with billing enabled, and Cloud Shell (or `gcloud` installed).
- A Postgres database reachable from the internet over TLS (e.g. Neon). Copy its connection URL.
- Optional: Google and/or GitHub OAuth app credentials (needed to sign in).

## 2. Get the code and select the project

```bash
git clone <your-repo-url> && cd Incidentpilot-ai
gcloud config set project <PROJECT_ID>
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
gcloud config set run/region us-central1
```

## 3. Create the environment file

```bash
cp google.env.example .env      # copy the template to the real, git-ignored file
nano .env                       # fill in the values (Ctrl+O save, Ctrl+X exit)
```

Generate the two secrets and paste them into `.env`:

```bash
openssl rand -base64 32                                                                  # BETTER_AUTH_SECRET
python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"   # APP_ENCRYPTION_KEY
```

| Variable                                   | What to put                                                |
| ------------------------------------------ | ---------------------------------------------------------- |
| `PUBLIC_ORIGIN`                            | Leave the placeholder for now; set the real URL in step 5. |
| `DATABASE_URL`                             | Your Postgres URL, including `?sslmode=require`.           |
| `AUTH_DATABASE_URL` | Same database, **direct** URL (Neon: remove `-pooler` from the host). Poolers break the auth service. |
| `DATABASE_DISABLE_PREPARED_STATEMENTS`     | `true` for pooled hosts (Neon `-pooler`), else `false`.    |
| `BETTER_AUTH_SECRET`, `APP_ENCRYPTION_KEY` | Generated above. Keep them; reuse on every deploy.         |
| `GOOGLE_*`, `GITHUB_*`                     | OAuth credentials (optional, but needed to log in).        |

```
export DATABASE_URL='postgresql://neondb_owner:<PASSWORD>@ep-red-tooth-bdkp76mp-pooler.c-8.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require'
export PUBLIC_ORIGIN=https://incidentpilot-loubm2e67q-as.a.run.app   # replace after the first deploy
export BETTER_AUTH_SECRET=$(openssl rand -base64 32)
export APP_ENCRYPTION_KEY=$(python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())")
gcloud run compose up google-compose.yaml --build
```

Keep a private backup of `.env` (e.g. a password manager). If `APP_ENCRYPTION_KEY` changes, users must
re-enter their OpenRouter/Tavily keys; if `BETTER_AUTH_SECRET` changes, everyone is signed out.

## 4. First deploy

```bash
gcloud run compose up google-compose.yaml --build
```

When it finishes, copy the service URL it prints (`https://<name>-<id>.<region>.run.app`).

## 5. Set the real URL and redeploy

The console bakes `PUBLIC_ORIGIN` in at build time, so rebuild once:

```bash
sed -i 's|^PUBLIC_ORIGIN=.*|PUBLIC_ORIGIN=https://<your-service-url>|' .env
gcloud run compose up google-compose.yaml --build
```

Then add the OAuth callback URLs to your Google/GitHub apps:

- `https://<your-service-url>/auth/callback/google`
- `https://<your-service-url>/auth/callback/github`

## 6. Verify

Open `https://<your-service-url>/` (site), `/console/` (app) and `/api/health`.
Sign in, add your OpenRouter key in Settings, and run an investigation.

## Updating and troubleshooting

- Redeploy after code changes: `gcloud run compose up google-compose.yaml --build`.
- Logs: Cloud Console → Cloud Run → your service → Logs (pick the container: `api`, `auth`, `gateway`...).
- `502` on `/api` or `/auth` right after deploy: the containers are still starting; wait a minute.
- Login redirect errors: `PUBLIC_ORIGIN` must exactly match the service URL (https, no trailing slash).
- Database errors: confirm `DATABASE_URL` works from outside (the host must allow Cloud Run's IPs).

## Known limitations

- `/data` (uploaded documents, vector index) is not durable by default; mount a Cloud Storage bucket
  for persistence.
- The API needs about 4 GB memory. Use a minimum of one instance so background investigations are not stopped.
- Env values live in `.env` and in the deployed service's configuration. Anyone with access to the
  Cloud Run service can read them. Use Secret Manager if you need tighter control.
