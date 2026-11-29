#!/bin/sh
# Container start script for the Railway gateway: fills in defaults, renders the nginx config from
# nginx.railway.conf.template and starts nginx in the foreground.
set -eu

# Railway injects PORT for the public service.
export PORT="${PORT:-8080}"

# Upstreams over Railway private networking: <service-name>.railway.internal:<port>.
# Override a host/port variable on the gateway service if your service names differ.
export API_HOST="${API_HOST:-api.railway.internal}";   export API_PORT="${API_PORT:-8000}"
export AUTH_HOST="${AUTH_HOST:-auth.railway.internal}"; export AUTH_PORT="${AUTH_PORT:-3001}"
export WEB_HOST="${WEB_HOST:-web.railway.internal}";   export WEB_PORT="${WEB_PORT:-80}"
export SAAS_HOST="${SAAS_HOST:-saas.railway.internal}"; export SAAS_PORT="${SAAS_PORT:-80}"

# Use the container's DNS server; IPv6 addresses need brackets in nginx's resolver directive.
if [ -z "${NGINX_RESOLVER:-}" ]; then
  ns="$(awk '/^nameserver/ {print $2; exit}' /etc/resolv.conf 2>/dev/null || true)"
  case "$ns" in
    "") ns="[fd12::10]" ;;          # Railway's documented private DNS
    *:*) ns="[$ns]" ;;
  esac
  export NGINX_RESOLVER="$ns"
fi

VARS='${PORT} ${NGINX_RESOLVER} ${API_HOST} ${API_PORT} ${AUTH_HOST} ${AUTH_PORT} ${WEB_HOST} ${WEB_PORT} ${SAAS_HOST} ${SAAS_PORT}'
envsubst "$VARS" < /etc/nginx/nginx.railway.conf.template > /etc/nginx/conf.d/default.conf

echo "gateway: listening on :${PORT}, resolver ${NGINX_RESOLVER}, api=${API_HOST}:${API_PORT} auth=${AUTH_HOST}:${AUTH_PORT} web=${WEB_HOST}:${WEB_PORT} saas=${SAAS_HOST}:${SAAS_PORT}"
nginx -t
exec nginx -g 'daemon off;'
