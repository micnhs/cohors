#!/bin/sh
# backend postdeploy hook (POSIX): update the Deadline-Watch / SQL-setup jobs to the backend image; private SQL: run grants job.
set -eu
eval "$(azd env get-values | sed 's/^/export /')"
if [ -z "${SERVICE_BACKEND_IMAGE_NAME:-}" ]; then echo "WARN: SERVICE_BACKEND_IMAGE_NAME not set – job image not updated."; exit 0; fi
echo "Updating job ${DEADLINE_JOB_NAME} -> ${SERVICE_BACKEND_IMAGE_NAME}"
az containerapp job update -n "$DEADLINE_JOB_NAME" -g "$AZURE_RESOURCE_GROUP" --image "$SERVICE_BACKEND_IMAGE_NAME" --only-show-errors >/dev/null
for JOB in ${CONNECTOR_JOB_NAMES:-}; do
  echo "Updating job ${JOB} -> ${SERVICE_BACKEND_IMAGE_NAME}"
  az containerapp job update -n "$JOB" -g "$AZURE_RESOURCE_GROUP" --image "$SERVICE_BACKEND_IMAGE_NAME" --only-show-errors >/dev/null
done

[ -n "${SQL_SETUP_JOB_NAME:-}" ] || exit 0
az containerapp job update -n "$SQL_SETUP_JOB_NAME" -g "$AZURE_RESOURCE_GROUP" --image "$SERVICE_BACKEND_IMAGE_NAME" --only-show-errors >/dev/null
if [ "${AZURE_SQL_PUBLIC_ACCESS:-false}" = "true" ] || [ "${SKIP_SQL_GRANT:-false}" = "true" ]; then exit 0; fi
echo "SQL: starting setup job ${SQL_SETUP_JOB_NAME}"
EXEC=$(az containerapp job start -n "$SQL_SETUP_JOB_NAME" -g "$AZURE_RESOURCE_GROUP" --query name -o tsv --only-show-errors)
STATUS=""
i=0
while [ $i -lt 90 ]; do
  sleep 10; i=$((i+1))
  STATUS=$(az containerapp job execution show -n "$SQL_SETUP_JOB_NAME" -g "$AZURE_RESOURCE_GROUP" --job-execution-name "$EXEC" --query properties.status -o tsv --only-show-errors)
  case "$STATUS" in Succeeded|Failed|Stopped|Degraded) break;; esac
done
echo "SQL setup job $EXEC: $STATUS"
[ "$STATUS" = "Succeeded" ] || { echo "ERROR: SQL setup job did not succeed"; exit 1; }
REV=$(az containerapp revision list -n "$SERVICE_BACKEND_NAME" -g "$AZURE_RESOURCE_GROUP" --query "[?properties.active].name | [0]" -o tsv --only-show-errors)
[ -z "$REV" ] || az containerapp revision restart -n "$SERVICE_BACKEND_NAME" -g "$AZURE_RESOURCE_GROUP" --revision "$REV" --only-show-errors >/dev/null
