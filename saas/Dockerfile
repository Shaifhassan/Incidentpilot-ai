FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ARG VITE_CONSOLE_URL=/console/
ENV VITE_CONSOLE_URL=$VITE_CONSOLE_URL
RUN npm run build

FROM nginx:1.28-alpine
ARG LISTEN_PORT=80
COPY nginx.conf /etc/nginx/conf.d/default.conf
# Single-network hosts (Cloud Run sidecars) need a non-default port; no-op for the default 80.
RUN sed -i "s/listen 80;/listen ${LISTEN_PORT};/" /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s CMD wget -q --spider http://127.0.0.1/healthz || exit 1
