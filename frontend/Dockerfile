FROM node:24-alpine AS build
WORKDIR /app
RUN npm install --global pnpm@10.23.0
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
ARG VITE_API_BASE_URL=http://localhost:8080
ARG VITE_BETTER_AUTH_URL=http://localhost:3000
ARG VITE_BETTER_AUTH_BASE_PATH=/api/auth
ARG VITE_BASE_PATH=/
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL VITE_BETTER_AUTH_URL=$VITE_BETTER_AUTH_URL VITE_BETTER_AUTH_BASE_PATH=$VITE_BETTER_AUTH_BASE_PATH VITE_BASE_PATH=$VITE_BASE_PATH VITE_ENABLE_MOCK_API=false
RUN pnpm build && rm -f dist/mockServiceWorker.js
FROM nginx:1.28-alpine
ENV AUTH_UPSTREAM=http://host.docker.internal:3001
ARG LISTEN_PORT=80
COPY nginx.conf /etc/nginx/templates/default.conf.template
# Single-network hosts (Cloud Run sidecars) need a non-default port; no-op for the default 80.
RUN sed -i "s/listen 80;/listen ${LISTEN_PORT};/" /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s CMD wget -q --spider http://127.0.0.1/healthz || exit 1


