#!/bin/sh
# preprovision (called from entra-app.sh): machine-to-machine secrets of backend and EUDAMED gateway (see gateway-secrets.ps1).
# Only values stored in the azd env count, so that the deployed secrets stay stable across shells.
set -eu
VALUES=$(azd env get-values)
for NAME in GATEWAY_API_KEY GATEWAY_ACK_SECRET; do
  if printf '%s\n' "$VALUES" | grep -Eq "^$NAME=\"?[^\"]"; then echo "Gateway: $NAME already set."; continue; fi
  VALUE=$(openssl rand -hex 32)
  azd env set "$NAME" "$VALUE" >/dev/null
  echo "Gateway: $NAME generated (32 random bytes, hex)."
done
