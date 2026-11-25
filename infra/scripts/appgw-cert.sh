#!/bin/sh
# preprovision (called from entra-app.sh): self-signed pilot TLS certificate for the App Gateway (see appgw-cert.ps1).
set -eu
eval "$(azd env get-values | sed 's/^/export /')"
if [ -n "${APP_GATEWAY_CERT_SECRET_ID:-}" ] || [ -n "${APP_GATEWAY_CERT_PFX:-}" ]; then echo "TLS: App Gateway certificate already configured."; exit 0; fi
FQDN=""
if [ -n "${APP_URL:-}" ]; then FQDN=$(echo "$APP_URL" | sed -E 's#^https?://([^/]+).*#\1#'); fi
if [ -z "$FQDN" ] && [ -n "${AZURE_ENV_NAME:-}" ]; then
  KV=$(az keyvault list -g "rg-${AZURE_ENV_NAME}" --query "[?starts_with(name,'kv-pms-')].name | [0]" -o tsv 2>/dev/null || true)
  [ -z "$KV" ] || FQDN="pms-${KV#kv-pms-}.${AZURE_LOCATION}.cloudapp.azure.com"
fi
[ -n "$FQDN" ] || FQDN="pms-pilot.cloudapp.azure.com"
TMP=$(mktemp -d)
PASS=$(openssl rand -base64 24)
openssl req -x509 -newkey rsa:2048 -sha256 -days 365 -nodes -subj "/CN=$FQDN" -addext "subjectAltName=DNS:$FQDN" \
  -addext "extendedKeyUsage=serverAuth" -keyout "$TMP/key.pem" -out "$TMP/cert.pem" 2>/dev/null
openssl pkcs12 -export -inkey "$TMP/key.pem" -in "$TMP/cert.pem" -out "$TMP/cert.pfx" -passout "pass:$PASS"
azd env set APP_GATEWAY_CERT_PASSWORD "$PASS" >/dev/null
azd env set APP_GATEWAY_CERT_PFX "$(base64 < "$TMP/cert.pfx" | tr -d '\n')" >/dev/null
rm -rf "$TMP"
echo "TLS: self-signed App Gateway certificate for $FQDN generated (valid 12 months, pilot only)."
