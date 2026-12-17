#!/usr/bin/env bash
# Stop everything scripts/dev.sh started: the Vite dev server and the Compose
# backend. Database data is kept. Pass --down to also remove the containers.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose=(docker compose -f "$root/deploy/docker-compose.yml")

# Vite (started by dev.sh with --port 5173 --strictPort).
if pkill -f "vite --port 5173" 2>/dev/null; then
  echo "Stopped the Vite dev server"
else
  echo "Vite dev server was not running"
fi

if [[ "${1:-}" == "--down" ]]; then
  "${compose[@]}" down
else
  "${compose[@]}" stop
fi
