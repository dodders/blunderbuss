#!/usr/bin/env bash
# Create the first (owner) login. The API must already be running (scripts/dev.sh).
#   scripts/create-owner.sh you@example.com     (prompts for a password)
set -euo pipefail

[[ $# -eq 1 ]] || { echo "usage: scripts/create-owner.sh EMAIL" >&2; exit 2; }

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
docker compose -f "$root/deploy/docker-compose.yml" exec api python -m app.cli create-owner "$1"
