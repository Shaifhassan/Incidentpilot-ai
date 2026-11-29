#!/usr/bin/env bash
# One-shot setup of IncidentPilot on a fresh Ubuntu/Debian VPS (run as root):
#   curl -fsSL https://raw.githubusercontent.com/Shaifhassan/Incidentpilot-ai/main/deploy/vps-setup.sh -o vps-setup.sh
#   bash vps-setup.sh
# Optional (before running): export DOMAIN=app.example.com  GOOGLE_CLIENT_ID=... GOOGLE_CLIENT_SECRET=... GITHUB_CLIENT_ID=... GITHUB_CLIENT_SECRET=...
# Safe to re-run: existing secrets in the .env files are kept, code is updated, the stack is rebuilt.
set -euo pipefail

REPO="${REPO:-https://github.com/Shaifhassan/Incidentpilot-ai.git}"
DIR="${DIR:-/opt/incidentpilot}"
IP="$(curl -4 -fsS https://api.ipify.org || hostname -I | awk '{print $1}')"
# Google/GitHub sign-in need HTTPS; without a domain use <ip>.nip.io, which resolves to the IP.
DOMAIN="${DOMAIN:-$(echo "$IP" | tr . -).nip.io}"
ORIGIN="https://$DOMAIN"

echo "==> Host $IP, public address $ORIGIN"
mem_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
[ "$mem_mb" -lt 3500 ] && echo "WARNING: only ${mem_mb} MB RAM; the API needs about 4 GB. Adding swap helps but a bigger VPS is better."
if [ "$mem_mb" -lt 7000 ] && ! swapon --show | grep -q .; then
  echo "==> Creating 4 GB swap"; fallocate -l 4G /swapfile; chmod 600 /swapfile; mkswap /swapfile; swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "==> Installing Docker, git, Caddy"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq git curl ca-certificates ufw debian-keyring debian-archive-keyring apt-transport-https gnupg
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh
if ! command -v caddy >/dev/null; then
  curl -fsSL https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor -o /usr/share/keyrings/caddy.gpg
  echo "deb [signed-by=/usr/share/keyrings/caddy.gpg] https://dl.cloudsmith.io/public/caddy/stable/deb/debian any-version main" > /etc/apt/sources.list.d/caddy.list
  apt-get update -qq && apt-get install -y -qq caddy
fi

echo "==> Fetching code into $DIR"
if [ -d "$DIR/.git" ]; then git -C "$DIR" pull --ff-only; else git clone "$REPO" "$DIR"; fi
cd "$DIR"

rand() { openssl rand -base64 32 | tr -d '\n'; }
keep() { [ -f "$1" ] && grep -E "^$2=" "$1" | head -1 | cut -d= -f2- || true; }

DB_PASSWORD="$(keep .env DB_PASSWORD)";                   [ -n "$DB_PASSWORD" ] || DB_PASSWORD="$(openssl rand -hex 16)"
BETTER_AUTH_SECRET="$(keep .env BETTER_AUTH_SECRET)";     [ -n "$BETTER_AUTH_SECRET" ] || BETTER_AUTH_SECRET="$(rand)"
APP_ENCRYPTION_KEY="$(keep backend/.env APP_ENCRYPTION_KEY)"
[ -n "$APP_ENCRYPTION_KEY" ] || APP_ENCRYPTION_KEY="$(python3 -c 'import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())')"

echo "==> Writing .env files (git-ignored; back them up, the keys must not change)"
cat > .env <<ENV
PUBLIC_ORIGIN=$ORIGIN
GATEWAY_BIND=127.0.0.1
GATEWAY_PORT=3000
VITE_CONSOLE_URL=/console/
RUN_MIGRATIONS=true
DB_PASSWORD=$DB_PASSWORD
BETTER_AUTH_SECRET=$BETTER_AUTH_SECRET
GOOGLE_CLIENT_ID=${GOOGLE_CLIENT_ID:-$(keep .env GOOGLE_CLIENT_ID)}
GOOGLE_CLIENT_SECRET=${GOOGLE_CLIENT_SECRET:-$(keep .env GOOGLE_CLIENT_SECRET)}
GITHUB_CLIENT_ID=${GITHUB_CLIENT_ID:-$(keep .env GITHUB_CLIENT_ID)}
GITHUB_CLIENT_SECRET=${GITHUB_CLIENT_SECRET:-$(keep .env GITHUB_CLIENT_SECRET)}
ENV
cat > backend/.env <<ENV
APP_ENV=production
ENABLE_API_DOCS=false
SEED_KNOWLEDGE_BASE=true
APP_ENCRYPTION_KEY=$APP_ENCRYPTION_KEY
ENV
chmod 600 .env backend/.env

echo "==> Building and starting the stack (first build takes several minutes)"
docker compose up --build -d --wait

echo "==> HTTPS reverse proxy (Caddy) and firewall"
cat > /etc/caddy/Caddyfile <<CADDY
$DOMAIN {
    reverse_proxy 127.0.0.1:3000 {
        flush_interval -1
    }
}
CADDY
systemctl enable --now caddy && systemctl reload caddy
ufw allow 22/tcp >/dev/null; ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null; ufw --force enable >/dev/null

cat <<DONE

Done. Open $ORIGIN
OAuth callback URLs to register:
  $ORIGIN/auth/callback/google
  $ORIGIN/auth/callback/github
Then re-run this script with GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET (and/or GITHUB_*) exported.
Logs: cd $DIR && docker compose logs -f api auth
DONE
