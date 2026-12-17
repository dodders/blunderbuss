# Blunderbuss

Self-hosted chess game review: pick one game, run Stockfish on your own server, and step
through a Chess.com-style review. Games and reviews are never stored. Spec: [docs/PRD.md](docs/PRD.md). Licence: GPL-3.0.

## Status

| Phase | State |
| --- | --- |
| 1: skeleton, tunnel, auth, PGN import, board | Built. |
| 2: engine review | Built end to end (scoring, classification incl. book labels, motifs, explanations, Stockfish analysis in the API process, `POST /analysis` streaming SSE). The 80% gate waits for the 20 hand-labelled reference games in `fixtures/reference/`. |
| 3: import and analyse one game | Built. Paste or upload a PGN, or enter a Lichess or Chess.com username, click "Import…", pick one of that player's last 20 games and analyse it. The review screen (badges, best-move arrow, eval bar and graph, key moments), preferences, and live engine analysis in the browser (Stockfish 19 lite WASM: top 3 lines for the position on the board) are built. Playing your own moves on the board (variations) is not built. There is no library, notes, share links or sync: nothing is stored. |
| 4: coaching | In progress. The motif tagger now covers double check, discovered attack, back-rank mate, removal of the defender and promotion (trapped piece is not tagged yet). Coaching text is not started. |

## Run it locally

Needs Docker and Node.

```
scripts/dev.sh
```

Copies `deploy/.env.example` to `deploy/.env` on first run, starts the API (with Stockfish) and Postgres in
Docker Compose (migrations run on start), and the web app with Vite on http://localhost:5173.
API: http://localhost:8000/health. Ctrl+C stops both. If the terminal was lost or the script was
backgrounded, `scripts/stop.sh` stops Vite and the containers (`--down` also removes the
containers; data volumes are kept either way).

First user: invites are owner-only, so create the owner once the backend is running (it prompts
for a password):

```
scripts/create-owner.sh you@example.com
```

## Layout

- `web/`: Vite + React + TypeScript SPA (Cloudflare Pages). Board: chessground + chess.js.
- `server/`: FastAPI (including the Stockfish analysis), SQLAlchemy + Alembic, python-chess (PyPI name `chess`).
- `deploy/`: `docker-compose.yml`, Cloudflare Tunnel notes in `deploy/cloudflared/README.md`.
- `fixtures/`: shared PGNs (`fixtures/pgn`), test positions, the 20-game reference set.

## Configuration (`deploy/.env`, never committed)

| Variable | Purpose |
| --- | --- |
| `POSTGRES_PASSWORD` | Database password (required) |
| `SECRET_KEY` | Signs CSRF tokens (required; `openssl rand -hex 32`) |
| `COOKIE_SECURE` | `false` for local http dev, `true` in production |
| `ENGINE_THREADS`, `ENGINE_HASH_MB` | Stockfish threads (default 3) and hash size (default 256 MB) |
| `ENGINE_MOVE_TIME_S` | Max seconds on one position (default 5; `0` = no cap). Whichever of depth or time hits first ends the search |
| `ENGINE_DEPTH_QUICK` / `_STANDARD` / `_DEEP` | Search depth per preset (defaults 14 / 18 / 22) |
| `ENGINE_MULTIPV` | Lines per position (default 3; 1 loses Great labels and weakens Miss detection) |
| `DEFAULT_PRESET` | `quick` (default), `standard` or `deep`: used when a request or a user's preferences name no preset |
| `API_CPUS`, `API_MEMORY` | Compose limits for the API container, which runs Stockfish (defaults 3 and 1g) |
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
`POST /invites` (owner), `GET/PUT /settings` (preferences).
Getting a game: `POST /imports/pgn` (file, `text` field or JSON; returns the games in it),
`POST /imports/lichess` and `POST /imports/chesscom` (`{"username": ...}`; return that player's last 20 games).
These return each game's PGN and store nothing.
Analysing it: `POST /analysis` with `{"pgn": ..., "preset": "quick|standard|deep"}` (exactly one game) answers with a
Server-Sent Events stream: `running` events with `ply`/`total`, then `done` with the whole review (or `failed`).
Analyses run one at a time inside the API process; the review is never saved. State-changing calls need the `X-CSRF-Token` returned by login/`/me`.

## Security rules enforced by tests

No service may publish a port off loopback (`server/tests/test_compose_no_inbound.py`); all
internet traffic arrives through the Cloudflare Tunnel. Postgres is on an internal network with no internet, and the API container (which runs Stockfish) has CPU and memory limits (`test_compose_api.py`).

## Credits

Book labels use the [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings) dataset (CC0), bundled in `server/app/data/openings.tsv`.

The browser engine is [Stockfish.js](https://github.com/nmrugg/stockfish.js) (GPL-3.0, from the `stockfish` npm package); `npm run dev` and `npm run build` copy its lite builds into `web/public/engine/` (not committed). Browser evaluations use Stockfish 19 lite and will differ slightly from the server's reviews, which use the pinned official Stockfish 19 binary.
