#!/bin/sh
# azd postprovision hook (POSIX) – see postprovision.ps1 for documentation.
set -eu
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$SCRIPT_DIR/../.." && pwd)

# Load azd env values
eval "$(azd env get-values | sed 's/^/export /')"
if [ "${CU_ENABLED:-true}" = "false" ]; then
  SKIP_CU=true
  echo "Content Understanding disabled (CU_ENABLED=false) – skipping analyzer setup."
fi

# ---- 1. Redirect URI ----
if [ -n "${ENTRA_APP_OBJECT_ID:-}" ] && [ -n "${APP_URL:-}" ] && command -v jq >/dev/null 2>&1; then
  echo "Entra: adding SPA redirect URI ${APP_URL}/"
  tmp=$(mktemp)
  az rest --method GET --uri "https://graph.microsoft.com/v1.0/applications/${ENTRA_APP_OBJECT_ID}" \
    | jq -c --arg u "${APP_URL}/" '{spa:{redirectUris:((.spa.redirectUris // []) + [$u] | unique)}}' > "$tmp"
  az rest --method PATCH --uri "https://graph.microsoft.com/v1.0/applications/${ENTRA_APP_OBJECT_ID}" \
    --headers "Content-Type=application/json" --body "@$tmp" --only-show-errors >/dev/null
  rm -f "$tmp"
fi

# ---- 2. SQL users / permissions ----
# Private SQL (default): grants are applied by the SQL setup job in the backend postdeploy hook.
if [ "${AZURE_SQL_PUBLIC_ACCESS:-false}" != "true" ]; then echo "SQL: private endpoint only - grants via SQL setup job (postdeploy)."; SKIP_SQL_GRANT=true; fi
if [ "${SKIP_SQL_GRANT:-false}" != "true" ]; then
  if ! command -v sqlcmd >/dev/null 2>&1; then
    echo "WARN: sqlcmd (go-sqlcmd) not found – skipping SQL grants. Install go-sqlcmd and run 'azd hooks run postprovision'."
  else
    MYIP=$(curl -s https://api.ipify.org)
    RULE=azd-postprovision-client
    echo "SQL: temporary firewall rule for $MYIP"
    az sql server firewall-rule create -g "$AZURE_RESOURCE_GROUP" -s "$AZURE_SQL_SERVER_NAME" -n "$RULE" \
      --start-ip-address "$MYIP" --end-ip-address "$MYIP" --only-show-errors >/dev/null
    trap 'az sql server firewall-rule delete -g "$AZURE_RESOURCE_GROUP" -s "$AZURE_SQL_SERVER_NAME" -n "$RULE" --only-show-errors >/dev/null' EXIT
    sleep 15
    sqlcmd -S "tcp:${AZURE_SQL_SERVER_FQDN},1433" -d "$AZURE_SQL_DATABASE" --authentication-method ActiveDirectoryDefault \
      -v "APP_IDENTITY_NAME=${AZURE_APP_IDENTITY_NAME}" "APP_IDENTITY_SID=$(python3 -c "import uuid,sys;print('0x'+uuid.UUID(sys.argv[1]).bytes_le.hex().upper())" "$AZURE_APP_IDENTITY_CLIENT_ID")" -i "$SCRIPT_DIR/sql-grant.sql" -b
    echo "SQL: permissions granted"
  fi
fi

# ---- 3./4. Content Understanding + AI Search / Foundry IQ ----
if [ "${SKIP_CU:-false}" != "true" ] || [ "${SKIP_SEARCH:-false}" != "true" ]; then
  PY=$(command -v python3 || command -v python || true)
  if [ -z "$PY" ]; then
    echo "WARN: python not found – skipping Content Understanding and AI Search setup."
  else
    VENV="$ROOT/.venv-infra"
    [ -d "$VENV" ] || "$PY" -m venv "$VENV"
    "$VENV/bin/python" -m pip install -q -r "$SCRIPT_DIR/requirements.txt"
    [ "${SKIP_CU:-false}" = "true" ] || "$VENV/bin/python" "$SCRIPT_DIR/setup_content_understanding.py"
    [ "${SKIP_SEARCH:-false}" = "true" ] || "$VENV/bin/python" "$SCRIPT_DIR/setup_search.py"
  fi
fi

echo ""
echo "PMS pilot provisioned. App URL: ${APP_URL:-}"
echo "Next: azd deploy (if not run by azd up), then Fabric setup: see fabric/README.md"
