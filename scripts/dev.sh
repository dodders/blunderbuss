#!/usr/bin/env bash
# Run the whole app locally: the backend (API, Postgres, Redis) in Docker
# Compose and the web app with Vite. Ctrl+C stops both; database data is kept.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose=(docker compose -f "$root/deploy/docker-compose.yml")

for cmd in docker npm; do
  command -v "$cmd" >/dev/null || { echo "error: $cmd is not installed" >&2; exit 1; }
done

if [[ ! -f "$root/deploy/.env" ]]; then
  cp "$root/deploy/.env.example" "$root/deploy/.env"
  echo "Created deploy/.env from .env.example"
fi

cd "$root/web"

# Install web dependencies on first run and whenever the lockfile changes.
if [[ ! -f node_modules/.package-lock.json || package-lock.json -nt node_modules/.package-lock.json ]]; then
  npm ci
fi

logs_pid=""
cleanup() {
  trap - EXIT
  trap '' INT TERM # let the shutdown finish if Ctrl+C is pressed again
  echo
  echo "Stopping backend..."
  [[ -z "$logs_pid" ]] || kill "$logs_pid" 2>/dev/null || true
  "${compose[@]}" stop
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if ! "${compose[@]}" up --build --detach --wait; then
  "${compose[@]}" logs --tail 50 >&2
  exit 1
fi

"${compose[@]}" logs --follow --tail 0 api &
logs_pid=$!

echo "API: http://localhost:8000/health"
echo "Web: http://localhost:5173"

# The API's CORS config only allows port 5173, so fail if it is taken.
npm run dev -- --port 5173 --strictPort
