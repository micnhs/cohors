#!/bin/sh
# azd preprovision hook (POSIX) – see entra-app.ps1 for documentation.
set -eu

# App Gateway TLS certificate and gateway machine-to-machine secrets (independent of Entra)
sh "$(dirname "$0")/appgw-cert.sh"
sh "$(dirname "$0")/gateway-secrets.sh"
if [ "${ENTRA_SKIP:-}" = "true" ]; then echo "ENTRA_SKIP=true -> Entra app registration skipped (AUTH_MODE=demo)."; exit 0; fi
command -v jq >/dev/null 2>&1 || { echo "jq is required"; exit 1; }

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
NAME=${ENTRA_APP_NAME:-"pms-pilot-${AZURE_ENV_NAME}"}
SCOPE_ID="7d4c3f0a-6a1e-4c8e-9a51-1b2f3c4d5e60"
GRAPH="https://graph.microsoft.com/v1.0"

graph_patch() { # $1 uri, $2 json
  tmp=$(mktemp); printf '%s' "$2" > "$tmp"
  az rest --method PATCH --uri "$1" --headers "Content-Type=application/json" --body "@$tmp" --only-show-errors >/dev/null
  rm -f "$tmp"
}

echo "Entra app registration '$NAME' ..."
APP_ID=$(az ad app list --display-name "$NAME" --query '[0].appId' -o tsv)
if [ -z "$APP_ID" ]; then
  APP_ID=$(az ad app create --display-name "$NAME" --sign-in-audience AzureADMyOrg \
    --app-roles "@$SCRIPT_DIR/entra-app-roles.json" --query appId -o tsv)
  echo "  created appId=$APP_ID"
else
  az ad app update --id "$APP_ID" --app-roles "@$SCRIPT_DIR/entra-app-roles.json" --only-show-errors
  echo "  exists appId=$APP_ID (roles updated)"
fi
OBJ_ID=$(az ad app show --id "$APP_ID" --query id -o tsv)
APP_JSON=$(az rest --method GET --uri "$GRAPH/applications/$OBJ_ID" --only-show-errors)

HAS_SCOPE=$(echo "$APP_JSON" | jq '[.api.oauth2PermissionScopes[]? | select(.value=="access_as_user")] | length')
if [ "$HAS_SCOPE" = "0" ]; then
  BODY=$(jq -n --arg app "$APP_ID" --arg sid "$SCOPE_ID" '{identifierUris:["api://\($app)"],api:{requestedAccessTokenVersion:2,oauth2PermissionScopes:[{id:$sid,value:"access_as_user",type:"User",isEnabled:true,adminConsentDisplayName:"Access PMS pilot API",adminConsentDescription:"Allows the PMS web app to call the PMS API on behalf of the signed-in user.",userConsentDisplayName:"Access PMS pilot API",userConsentDescription:"Allows the PMS web app to call the PMS API on your behalf."}]}}')
else
  BODY=$(jq -n --arg app "$APP_ID" '{identifierUris:["api://\($app)"],api:{requestedAccessTokenVersion:2}}')
fi
graph_patch "$GRAPH/applications/$OBJ_ID" "$BODY"

SPA=$(echo "$APP_JSON" | jq -c '{spa:{redirectUris:((.spa.redirectUris // []) + ["http://localhost:5173/","http://localhost:8080/"] | unique)}}')
graph_patch "$GRAPH/applications/$OBJ_ID" "$SPA"

SP_ID=$(az ad sp list --filter "appId eq '$APP_ID'" --query '[0].id' -o tsv)
[ -n "$SP_ID" ] || SP_ID=$(az ad sp create --id "$APP_ID" --query id -o tsv)

PRE=$(jq -n --arg app "$APP_ID" --arg sid "$SCOPE_ID" '{api:{preAuthorizedApplications:[{appId:$app,delegatedPermissionIds:[$sid]}]}}')
graph_patch "$GRAPH/applications/$OBJ_ID" "$PRE" || echo "WARN: pre-authorization skipped"

if [ "${ENTRA_ASSIGN_DEPLOYER_ROLES:-true}" != "false" ]; then
  USER_ID=$(az ad signed-in-user show --query id -o tsv 2>/dev/null || true)
  if [ -n "$USER_ID" ]; then
    EXISTING=$(az rest --method GET --uri "$GRAPH/servicePrincipals/$SP_ID/appRoleAssignedTo" --only-show-errors | jq -r --arg u "$USER_ID" '.value[] | select(.principalId==$u) | .appRoleId')
    for ROLE in 5b1d7c1e-3c55-4f0e-9a0e-0c1a7d2e1005 5b1d7c1e-3c55-4f0e-9a0e-0c1a7d2e1003; do
      if ! echo "$EXISTING" | grep -q "$ROLE"; then
        tmp=$(mktemp)
        jq -n --arg p "$USER_ID" --arg r "$SP_ID" --arg a "$ROLE" '{principalId:$p,resourceId:$r,appRoleId:$a}' > "$tmp"
        az rest --method POST --uri "$GRAPH/servicePrincipals/$SP_ID/appRoleAssignedTo" --headers "Content-Type=application/json" --body "@$tmp" --only-show-errors >/dev/null
        rm -f "$tmp"
      fi
    done
    echo "  deployer assigned roles Admin + PRRC"
  fi
fi

azd env set ENTRA_CLIENT_ID "$APP_ID" >/dev/null
azd env set ENTRA_APP_OBJECT_ID "$OBJ_ID" >/dev/null
azd env set ENTRA_API_SCOPE "api://$APP_ID/access_as_user" >/dev/null
echo "ENTRA_CLIENT_ID=$APP_ID"
