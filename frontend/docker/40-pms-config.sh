#!/bin/sh
# Rendert window.__PMS_CONFIG__ aus Umgebungsvariablen (läuft über /docker-entrypoint.d vor dem nginx-Start).
set -eu

TARGET=/usr/share/nginx/html/config.js

json_escape() {
  printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'
}

{
  echo "window.__PMS_CONFIG__ = {"
  for key in \
    API_BASE_URL VITE_API_BASE_URL \
    GATEWAY_BASE_URL VITE_GATEWAY_BASE_URL \
    VITE_SIM_BASE_URL \
    VITE_USE_MOCK \
    VITE_AUTH_MODE \
    VITE_AAD_CLIENT_ID VITE_AAD_TENANT_ID VITE_AAD_AUTHORITY VITE_AAD_API_SCOPE VITE_AAD_REDIRECT_URI \
    APPLICATIONINSIGHTS_CONNECTION_STRING; do
    eval "val=\${$key:-}"
    if [ -n "$val" ]; then
      printf '  "%s": "%s",\n' "$key" "$(json_escape "$val")"
    fi
  done
  echo "};"
} > "$TARGET"

echo "40-pms-config.sh: $TARGET geschrieben"
