#!/usr/bin/env bash
set -euo pipefail

PORT="${BRIDGE_PORT:-8787}"
mkdir -p /data/history /data/state /data/default-workspace
exec python -m uvicorn bridge.app:app --host 0.0.0.0 --port "$PORT"