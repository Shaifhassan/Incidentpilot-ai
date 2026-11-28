#!/bin/sh
# Container entrypoint. Commands: serve (default) | migrate | seed | download-models | <any command>
set -e

port="${PORT:-${APP_PORT:-8000}}"   # PORT is injected by Railway/Render/Heroku-style platforms

case "${1:-serve}" in
  serve)
    if [ "${RUN_MIGRATIONS:-false}" = "true" ]; then
      echo "entrypoint: running database migrations"
      alembic upgrade head
    fi
    if [ "${SEED_KNOWLEDGE_BASE:-false}" = "true" ]; then
      echo "entrypoint: seeding the system knowledge base"
      python scripts/seed_knowledge_base.py || echo "entrypoint: knowledge base seed failed (continuing)"
    fi
    # Single worker: the in-process job runner and SSE bus are per-process (see docs/ARCHITECTURE.md).
    exec uvicorn app.main:create_app --factory \
      --host "${APP_HOST:-0.0.0.0}" --port "$port" \
      --proxy-headers --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}" \
      --timeout-graceful-shutdown 20 --no-access-log --workers 1
    ;;
  migrate)
    exec alembic upgrade head
    ;;
  seed)
    shift
    exec python scripts/seed_knowledge_base.py "$@"
    ;;
  download-models)
    exec python scripts/download_models.py
    ;;
  *)
    exec "$@"
    ;;
esac
