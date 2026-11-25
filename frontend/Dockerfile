# syntax=docker/dockerfile:1
# --- Build ---
FROM node:26-alpine AS build
# Optional: alternative npm-Registry (z. B. Firmen-Proxy), über docker-compose build arg
ARG NPM_CONFIG_REGISTRY=https://registry.npmjs.org/
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# --- Runtime: nginx serviert statische Dateien auf Port 80 ---
FROM nginx:1.27-alpine
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY docker/40-pms-config.sh /docker-entrypoint.d/40-pms-config.sh
RUN sed -i 's/\r$//' /docker-entrypoint.d/40-pms-config.sh && chmod +x /docker-entrypoint.d/40-pms-config.sh
COPY --from=build /app/dist /usr/share/nginx/html

# Laufzeitkonfiguration (wird beim Start nach /usr/share/nginx/html/config.js gerendert)
ENV API_BASE_URL=/api \
    GATEWAY_BASE_URL=/gateway \
    VITE_SIM_BASE_URL=/sim \
    VITE_AUTH_MODE=demo \
    VITE_USE_MOCK=false

EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD wget -qO- http://127.0.0.1/ >/dev/null || exit 1
