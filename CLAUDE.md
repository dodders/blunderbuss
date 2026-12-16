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
- Keep README.md and CLAUDE.md up to date in the same PR as each task (new commands, env vars, conventions).
- Server tests run on SQLite (aiosqlite) through the `env` fixture in `server/tests/conftest.py`; migrations are checked against the models in `test_migrations.py`, so add a migration with every model change.
- Auth: session cookie + HMAC CSRF token (`X-CSRF-Token`); use the `Authed` and `require_csrf` dependencies in `app/auth.py` on new routes.
- The PyPI package for python-chess is `chess`. Starlette's `UploadFile` (not FastAPI's) is what `request.form()` returns.
- Scoring modules (`scoring.py`, `classification.py`, `motifs.py`, `explain.py`, `pgn.py`, `openings.py`) are pure; keep them free of engine, DB and network imports.
- Imports (`app/imports.py`) run in the API process, never the worker (the worker has no internet). Provider adapters take an injected `httpx.AsyncClient`; tests replay hand-written responses from `fixtures/<provider>/` through `httpx.MockTransport` (no live calls; the recordings follow the provider docs and should be refreshed from the real API when possible). All sources save through `app/importer.py:store_games`.
- Stacked PRs are squash-merged, so after a base merges, merge `origin/main` into the next branch and retarget it to `main`.
- The PRD's two diagrams (architecture, roadmap) were not exported; the architecture is described in the "System architecture" section.

## Build plan (phase 1 first; tasks 1-6 are done)
1. server skeleton: FastAPI, Compose with Postgres + Redis, /health, CI
2. web skeleton for Pages, with `_headers` (COOP/COEP)
3. Tunnel + DNS
4. Invites, login, sessions
5. PGN paste/upload + de-duplication
6. Board and move stepping
Then phase 2 (engine review), phase 3 (imports/library), phase 4 (coaching). Phase 2 gate: 80% classification agreement on the reference set.

Phase 4 tasks: 19 more motifs (done: all but trapped piece); web screens and the coaching layer follow.
Phase 3 tasks: 14 Lichess import (done), 15 Chess.com import (done), 16 library list/filters/tags/notes/collections/delete (done), 17 share links, move notes, bulk actions (done), 18 settings, linked accounts and sync (done).

Phase 2 tasks: 7 scoring, 8 classification, 9 motif tagger, 10 explanation templates (all done); 11 Stockfish wrapper, position cache and review pipeline; 12 review API, Redis queue worker and SSE; 13 reference-set regression test (80% gate): harness done in `app/reference.py`; the gate test skips until 20 hand-labelled games are in `fixtures/reference/`.
- Share links store the raw random token (`share_links.token`); `GET /shared/{token}` is public and returns only game headers, PGN and the review (no notes, tags or owner). Sharing uses the latest done review; revoking sets `revoked_at`. Bulk actions and notes live in `app/sharing.py`.
- Settings live in `app/user_settings.py` (preferences JSON per user, linked accounts; Lichess tokens are Fernet-encrypted with a key derived from `SECRET_KEY`, see `app/secrets.py`, and never returned). Sync is `app/sync.py`: Lichess uses `since` = last sync, Chess.com re-reads months from the last sync month; `last_synced_at` is set to the sync start time. `auto_review` is `off` or `new` (the PRD's `all` is not built). Nightly sync is the Compose `sync` service (`python -m app.sync --nightly`, hour from `SYNC_HOUR_UTC`); `python -m app.sync` alone syncs once.
- Motif tagger (`app/motifs.py`, `KINDS`): mate, back_rank_mate, hanging_piece, fork, pin, skewer, double_check, discovered_attack, removal_of_defender, promotion. Trapped piece is not tagged yet. Every new kind needs an entry in `explain.py` (`_PRIORITY`, `_allowed`, `_missed`).
- Web (`web/src`): `api.ts` is the only place that calls the API (`credentials: include`, `X-CSRF-Token` from the last `/me` or login). Routes are hash-based (`#/library`, `#/import`, `#/local`, `#/register?token=...`) so Pages needs no rewrites. TanStack Query rejects `undefined` results: query functions must return a value. Web tests stub `fetch` by `METHOD /path` (see `App.test.tsx`).
- Review screen (`web/src/screens/GameReview.tsx`, route `#/game/ID`): pure helpers live in `web/src/review/review.ts` (win %, eval text, key-moment jumps, best line to SAN, badge SVG). Badges and arrows go through chessground `setAutoShapes` (`Board` takes a `shapes` prop); tests mock chessground and assert the shapes. Keys: arrows/Home/End step, Shift+arrows key moments, F flips, B toggles the best-move arrow.
- Web settings (`#/settings`) and sharing: `ShareControls` creates and revokes a link; `#/shared/TOKEN` is public and handled before the login check in `App.tsx`. `ReviewView` (`web/src/review/ReviewView.tsx`) is the shared review component for both the owner's and the shared view; it takes `prefs` (arrows, badges) and optional children.
- Web provider imports (`ProviderImport.tsx`) start a job and follow it with `followJob` (SSE); job states carry `summary` (done) or `error` (failed). Tests stub `EventSource` (see `ProviderImport.test.tsx`).
- Web library (`Library.tsx`): filters go to `GET /games` via `listGames(page, filters)` (default sort `-date` is omitted from the URL); bulk actions call `POST /games/bulk`; delete needs a second confirm click. The table stays mounted while a page loads (`keepPreviousData`).
- Web notes (`Notes.tsx`): `ReviewView` takes `renderNotes(ply)` so only the owner's view shows the editor (the shared view never does); saving an empty move note deletes it. Typing in a textarea does not trigger the board's arrow-key navigation.
- Book labels: `app/openings.py` (pure; bundled CC0 TSV in `app/data/`, matched by position so transpositions count). `review_game` only grants `book` until the first move that leaves the book, and `classify` never lets book hide a blunder (the dataset has joke lines such as the Fool's Mate). Refresh the TSV from lichess-org/chess-openings occasionally.
- Browser engine (`web/src/engine/`): `BrowserEngine` drives Stockfish.js in a Worker over UCI (MultiPV 3, `go infinite`, one position at a time); `uci.ts` parses `info` lines to White's point of view; the multithreaded lite build is used only when `crossOriginIsolated`. `scripts/copy-engine.mjs` (run by `predev`/`prebuild`) copies the engine files to `public/engine/`, which is gitignored. Keyboard shortcuts use `isTyping` (text fields only) so a focused checkbox does not swallow the arrow keys.
- Redis: always build clients with `app.queue.make_redis` (no socket timeout, health check). redis-py 8 defaults to a 5 s socket timeout, which killed the worker's 5 s BRPOP on a real Redis; fakeredis cannot show this. An end-to-end run (real Postgres, Redis, Stockfish, API, worker, Vite dev server, Playwright) is: create DB, `alembic upgrade head`, `python -m app.cli create-owner`, start `uvicorn app.main:app`, `python -m app.worker`, `VITE_API_URL=http://localhost:8000 npx vite`, then drive sign-in, import, review and share in Chromium.
