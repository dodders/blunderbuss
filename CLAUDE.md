# Blunderbuss

Self-hosted chess game review site. Full spec: @docs/PRD.md (read it before starting any task).

## Layout
- `web/`: Vite + React + TypeScript SPA, deployed to Cloudflare Pages (chess.dodders.org)
- `server/`: FastAPI, Stockfish analysis worker, Alembic migrations (api.chess.dodders.org via Cloudflare Tunnel)
- `fixtures/`: shared PGNs, test positions, 20-game reference set
- `deploy/`: docker-compose.yml, cloudflared config

## Rules
- GPL-3.0 throughout. Python backend (FastAPI, python-chess). Board: chessground + chess.js.
- Keep scoring logic (win %, accuracy, classification, motif tagging) as pure functions, separate from Stockfish, so it unit-tests without an engine.
- Engine tests: 1 thread, fixed depth, assert ranges not exact values.
- Replay recorded Lichess/Chess.com responses in CI; never call live APIs in tests.
- Work one build-plan task at a time (see "Build plan" below). Write the check first, then the code. One task per PR.
- Never commit secrets; use `.env` files kept out of Git.
- The PRD's two diagrams (architecture, roadmap) were not exported; the architecture is described in the "System architecture" section.

## Build plan (phase 1 first)
1. server skeleton: FastAPI, Compose with Postgres + Redis, /health, CI
2. web skeleton for Pages, with `_headers` (COOP/COEP)
3. Tunnel + DNS
4. Invites, login, sessions
5. PGN paste/upload + de-duplication
6. Board and move stepping
Then phase 2 (engine review), phase 3 (imports/library), phase 4 (coaching). Phase 2 gate: 80% classification agreement on the reference set.
