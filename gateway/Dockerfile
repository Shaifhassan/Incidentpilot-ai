# Railway gateway image (set the service's Root Directory to /gateway).
# Docker Compose does not use this file: it mounts nginx.conf into the stock nginx image.
FROM nginx:1.28-alpine
COPY nginx.railway.conf.template /etc/nginx/nginx.railway.conf.template
COPY startup.sh /startup.sh
# Strip CRLF in case the repo was checked out on Windows, then make it executable.
RUN sed -i 's/\r$//' /startup.sh && chmod +x /startup.sh
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s CMD wget -q --spider "http://127.0.0.1:${PORT:-8080}/healthz" || exit 1
CMD ["/startup.sh"]
