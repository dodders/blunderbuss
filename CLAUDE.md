# Blunderbuss

Self-hosted chess game review site. Full spec: @docs/PRD.md (read it before starting any task).

## Layout
- `web/`: Vite + React + TypeScript SPA, deployed to Cloudflare Pages (chess.dodders.org)
- `server/`: FastAPI with the Stockfish analysis in the API process, Alembic migrations (api.chess.dodders.org via Cloudflare Tunnel)
- `fixtures/`: shared PGNs, test positions, 20-game reference set
- `deploy/`: docker-compose.yml, cloudflared config

## Rules
- GPL-3.0 throughout. Python backend (FastAPI, python-chess). Board: chessground + chess.js.
- Keep scoring logic (win %, accuracy, classification, motif tagging) as pure functions, separate from Stockfish, so it unit-tests without an engine.
- Engine tests: 1 thread, fixed depth, assert ranges not exact values.
- Replay recorded Lichess/Chess.com responses in CI; never call live APIs in tests.
- Work one build-plan task at a time (see "Build plan" below). Write the check first, then the code. One task per PR.
- Never commit secrets; use `.env` files kept out of Git.
- Keep README.md and CLAUDE.md up to date in the same PR as each task (new commands, env vars, conventions).
- Server tests run on SQLite (aiosqlite) through the `env` fixture in `server/tests/conftest.py`; migrations are checked against the models in `test_migrations.py`, so add a migration with every model change.
- Auth: session cookie + HMAC CSRF token (`X-CSRF-Token`); use the `Authed` and `require_csrf` dependencies in `app/auth.py` on new routes.
- The PyPI package for python-chess is `chess`. Starlette's `UploadFile` (not FastAPI's) is what `request.form()` returns.
- Scoring modules (`scoring.py`, `classification.py`, `motifs.py`, `explain.py`, `pgn.py`, `openings.py`) are pure; keep them free of engine, DB and network imports.
- Nothing about games is stored: no games, reviews, notes, tags, share links, linked accounts, nightly sync, Redis or job queue. The server analyses one game at a time and the browser holds the result. The DB keeps users, invites, sessions, `user_settings` and `position_cache` only.
- Imports (`app/imports.py`) only list games: `POST /imports/pgn|lichess|chesscom` return parsed games with their PGN (Lichess/Chess.com: the last 20 for a username, `RECENT_GAMES`). Lichess/Chess.com are imported only this manual way. Provider adapters take an injected `httpx.AsyncClient`; tests replay hand-written responses from `fixtures/<provider>/` through `httpx.MockTransport` (no live calls; the recordings follow the provider docs and should be refreshed from the real API when possible).
- Analysis (`app/analysis.py`): `POST /analysis` takes one game's PGN and streams SSE (`running` with `ply`/`total`, then `done` with `review`, or `failed`). `app.engine.EngineHost` owns one lazily-started Stockfish and a lock (one analysis at a time; depths, MultiPV and the per-position time cap come from `Settings`, see README; a cancelled request restarts the engine). Tests swap `app.state.engine_host` for a fake with a scripted analyser (see `tests/test_analysis_api.py`).
- Server Stockfish: `server/Dockerfile` downloads the official `sf_19` "universal" release binary (checksum-pinned via `ADD --checksum`; bump `STOCKFISH_TAG` and `STOCKFISH_SHA256` together) instead of Debian's generic package. It picks the best CPU path at start-up (AVX-VNNI on the N95 home server; benchmarked about 10% faster than self-built bmi2/avx2 binaries). Stockfish 19 exits on illegal FENs, so test positions must be legal. CI installs the same pinned binary, reading the tag and checksum from the Dockerfile.
- Stacked PRs are squash-merged, so after a base merges, merge `origin/main` into the next branch and retarget it to `main`.
- The PRD's two diagrams (architecture, roadmap) were not exported; the architecture is described in the "System architecture" section.

## Build plan (phases 1-3 are built; phase 4 is in progress)
1. server skeleton: FastAPI, Compose with Postgres, /health, CI
2. web skeleton for Pages, with `_headers` (COOP/COEP)
3. Tunnel + DNS
4. Invites, login, sessions
5. PGN paste/upload
6. Board and move stepping
Then phase 2 (engine review), phase 3 (import one game from PGN, Lichess or Chess.com and analyse it), phase 4 (coaching). Phase 2 gate: 80% classification agreement on the reference set.

Phase 4 tasks: 19 more motifs (done: all but trapped piece); web screens and the coaching layer follow.
Phase 3 history: Lichess/Chess.com import, library, share links, notes, settings with linked accounts, nightly sync and a Redis review queue were built, then removed. The product is now "analyse one game at a time", with no storage.

Phase 2 tasks: 7 scoring, 8 classification, 9 motif tagger, 10 explanation templates (all done); 11 Stockfish wrapper, position cache and review pipeline; 12 review API and SSE (now `POST /analysis`); 13 reference-set regression test (80% gate): harness done in `app/reference.py`; the gate test skips until 20 hand-labelled games are in `fixtures/reference/`.
- Settings live in `app/user_settings.py` (preferences JSON per user: default preset, arrows, badges, theme).
- Motif tagger (`app/motifs.py`, `KINDS`): mate, back_rank_mate, hanging_piece, fork, pin, skewer, double_check, discovered_attack, removal_of_defender, promotion. Trapped piece is not tagged yet. Every new kind needs an entry in `explain.py` (`_PRIORITY`, `_allowed`, `_missed`).
- Web (`web/src`): `api.ts` is the only place that calls the API (`credentials: include`, `X-CSRF-Token` from the last `/me` or login). Routes are hash-based (`#/analyze` is the default, `#/settings`, `#/local`, `#/register?token=...`) so Pages needs no rewrites. TanStack Query rejects `undefined` results: query functions must return a value. Web tests stub `fetch` by `METHOD /path` (see `App.test.tsx`).
- Analyze screen (`web/src/screens/Analyze.tsx`) is the only way into a review: paste/upload a PGN (one game goes straight to analysis, several open the picker), or enter a Lichess/Chess.com username and click "Import…" to list that player's last 20 games and pick one. `analyseGame` in `api.ts` POSTs the PGN and reads the SSE body with `fetch` (EventSource cannot POST); tests stub `fetch` and return the stream as `text()` (see `Analyze.test.tsx`).
- Review view (`web/src/review/ReviewView.tsx`): pure helpers live in `web/src/review/review.ts` (win %, eval text, key-moment jumps, best line to SAN, badge SVG). Badges and arrows go through chessground `setAutoShapes` (`Board` takes a `shapes` prop); tests mock chessground and assert the shapes. Keys: arrows/Home/End step, Shift+arrows key moments, F flips, B toggles the best-move arrow. It takes `prefs` (arrows, badges) and optional children.
- Book labels: `app/openings.py` (pure; bundled CC0 TSV in `app/data/`, matched by position so transpositions count). `review_game` only grants `book` until the first move that leaves the book, and `classify` never lets book hide a blunder (the dataset has joke lines such as the Fool's Mate). Refresh the TSV from lichess-org/chess-openings occasionally.
- Browser engine (`web/src/engine/`): `BrowserEngine` drives Stockfish.js in a Worker over UCI (MultiPV 3, `go infinite`, one position at a time); `uci.ts` parses `info` lines to White's point of view; the multithreaded lite build is used only when `crossOriginIsolated`. `scripts/copy-engine.mjs` (run by `predev`/`prebuild`) copies the engine files to `public/engine/`, which is gitignored. Keyboard shortcuts use `isTyping` (text fields only) so a focused checkbox does not swallow the arrow keys.
- An end-to-end run (real Postgres, Stockfish, API, Vite dev server, Playwright) is: create DB, `alembic upgrade head`, `python -m app.cli create-owner`, start `uvicorn app.main:app`, `VITE_API_URL=http://localhost:8000 npx vite`, then sign in, import and analyse a game in Chromium.
