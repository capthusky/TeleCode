#!/bin/sh
set -eu

N8N_USER_FOLDER="${N8N_USER_FOLDER:-/home/node/.n8n}"
MARKER_VERSION="${TELECODE_WORKFLOW_BUNDLE_VERSION:-v1}"
MARKER_PATH="$N8N_USER_FOLDER/.telecode-workflows-$MARKER_VERSION.imported"

if [ "${TELECODE_AUTO_IMPORT:-1}" = "1" ] && [ ! -f "$MARKER_PATH" ]; then
  mkdir -p "$N8N_USER_FOLDER"
  for file in /opt/telecode/workflows/*.json; do
    [ -f "$file" ] || continue
    n8n import:workflow --input="$file"
  done
  touch "$MARKER_PATH"
fi

exec /docker-entrypoint.sh "$@"