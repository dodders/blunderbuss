# Blunderbuss

Self-hosted chess game review: import games, run Stockfish on your own server, and step
through a Chess.com-style review. Spec: [docs/PRD.md](docs/PRD.md). Licence: GPL-3.0.

## Status

| Phase | State |
| --- | --- |
| 1: skeleton, tunnel, auth, PGN import, board | Built. |
| 2: engine review | Built end to end (scoring, classification incl. book labels, motifs, explanations, Stockfish worker, review API, SSE). The 80% gate waits for the 20 hand-labelled reference games in `fixtures/reference/`. |
| 3: imports, library, settings | Server side built: Lichess and Chess.com import, library, share links, move notes, bulk actions, settings, linked accounts and sync. Web: sign-in (and invite sign-up), PGN, Lichess and Chess.com import and the library (filters, sort, paging, tags, bulk review/tag/delete) are built; the server review screen is built (badges, best-move arrow, eval bar and graph, key moments); settings (preferences, linked accounts, sync now) and share links with a public shared view are built. Per-move and per-game notes are built, and so is live engine analysis in the browser (Stockfish 19 lite WASM: top 3 lines for the position on the board). Playing your own moves on the board (variations) is not built. |
| 4: coaching | In progress. The motif tagger now covers double check, discovered attack, back-rank mate, removal of the defender and promotion (trapped piece is not tagged yet). Coaching text is not started. |

## Run it locally

Needs Docker and Node.

```
scripts/dev.sh
```

Copies `deploy/.env.example` to `deploy/.env` on first run, starts the API, Postgres and Redis in
Docker Compose (migrations run on start), and the web app with Vite on http://localhost:5173.
API: http://localhost:8000/health. Ctrl+C stops both. If the terminal was lost or the script was
backgrounded, `scripts/stop.sh` stops Vite and the containers (`--down` also removes the
containers; data volumes are kept either way).

First user: invites are owner-only, so create the owner once the backend is running (it prompts
for a password of at least 10 characters):

```
scripts/create-owner.sh you@example.com
```

## Layout

- `web/`: Vite + React + TypeScript SPA (Cloudflare Pages). Board: chessground + chess.js.
- `server/`: FastAPI, SQLAlchemy + Alembic, python-chess (PyPI name `chess`).
- `deploy/`: `docker-compose.yml`, Cloudflare Tunnel notes in `deploy/cloudflared/README.md`.
- `fixtures/`: shared PGNs (`fixtures/pgn`), test positions, the 20-game reference set.

## Configuration (`deploy/.env`, never committed)

| Variable | Purpose |
| --- | --- |
| `POSTGRES_PASSWORD` | Database password (required) |
| `SECRET_KEY` | Signs CSRF tokens (required; `openssl rand -hex 32`) |
| `COOKIE_SECURE` | `false` for local http dev, `true` in production |
| `SYNC_HOUR_UTC` | Hour (UTC, default 3) when the `sync` service syncs linked accounts that have "sync every night" on |
| `CONTACT_EMAIL` | Optional. Put in the Chess.com User-Agent, which that API asks clients to do |
| `CORS_ORIGINS` | JSON list of allowed web origins (default `["http://localhost:5173"]`) |
| `CLOUDFLARE_TUNNEL_TOKEN` | Only for `docker compose --profile tunnel up -d` |

## Checks

```
cd server && ruff check . && ruff format --check . && mypy app && pytest -q
cd web && npm run lint && npm run typecheck && npm test && npm run build
```

CI runs the same, path-filtered per folder (`.github/workflows/`).

## API so far (`/api/v1`)

`GET /health`, `POST /auth/login`, `/auth/logout`, `/auth/register` (invite token), `GET /me`,
`POST /invites` (owner), `POST /imports/pgn` (file, `text` field or JSON), `GET /games` (filters, sort, paging), `GET/PATCH/DELETE /games/{id}`,
`POST /games/bulk` (delete, tag, untag, review), `PUT /games/{id}/notes/{ply}`, `GET /games/{id}/notes`,
`POST/DELETE /games/{id}/share` and the public `GET /shared/{token}`,
`GET/PUT /settings` (preferences), `PUT/DELETE /settings/accounts/{lichess|chesscom}` (linked usernames, optional
encrypted Lichess token, nightly sync flag) and `POST /sync/{provider}` (incremental sync job).
Nightly sync: the Compose `sync` service runs `python -m app.sync --nightly`; run `python -m app.sync` once by hand to sync now. State-changing calls need the `X-CSRF-Token` returned by login/`/me`.

## Security rules enforced by tests

No service may publish a port off loopback (`server/tests/test_compose_no_inbound.py`); all
internet traffic arrives through the Cloudflare Tunnel.

## Credits

Book labels use the [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings) dataset (CC0), bundled in `server/app/data/openings.tsv`.

The browser engine is [Stockfish.js](https://github.com/nmrugg/stockfish.js) (GPL-3.0, from the `stockfish` npm package); `npm run dev` and `npm run build` copy its lite builds into `web/public/engine/` (not committed). Browser evaluations use Stockfish 19 lite and will differ slightly from the server's pinned Stockfish 16 reviews.
