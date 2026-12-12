# Chess game analysis site — PRD

Dec 12, 2026 · @George

## Overview

A self-hosted web app that imports chess games from a PGN file, Lichess or Chess.com, runs Stockfish on a home Linux server, and gives a Chess.com-style Game Review. Players step through the game move by move. Each move gets a classification, missed tactics and better lines are called out, and every finding is shown both in text and on the board.

**Problem.** Existing tools either limit full reviews to paid tiers or show raw engine lines with little explanation. Neither keeps your games and reviews in one library you own.

**Goals**

- Import any game in under 30 seconds from PGN, a game URL or a username.
- Produce a full review: per-move classification, accuracy per side, key moments, missed tactics and the better line.
- Explain each important move in plain text and draw it on the board (highlights, arrows, badges).
- Keep users' games, reviews and notes on the home server, with unlimited reviews.

**Non-goals (v1)**

- Playing live games, matchmaking or puzzles.
- Native mobile apps (the web app must still work on a phone).
- A large opening database or opening explorer.
- Open public sign-up at internet scale.
- LLM-written explanations (may be added later).

**Success metrics**

| Metric | Target |
| --- | --- |
| Full review of a 40-move game, standard preset | under 90 s, with live progress |
| Step to next move (board, text, arrows updated) | under 50 ms |
| Classification agreement with a hand-labelled reference set of 20 games | 80% of moves in the same category |
| Re-review of a game with cached positions | under 10 s |

## Users and use cases

The primary user is the owner, an improving club player. Use is invite-only: the owner plus a small number of friends or club mates, each with a private library.

| Persona | Needs |
| --- | --- |
| Owner (admin) | Review every game, run deep analysis, manage invites and server settings |
| Invited player | Import their own games, review them, save notes, share a review link |
| Link viewer (no account) | Open a shared review read-only |

**User stories**

1. As a player, I paste a PGN or drop a .pgn file and land on the review screen for that game.
2. As a player, I enter my Lichess or Chess.com username and import my recent games in one click.
3. As a player, I paste a Lichess or Chess.com game URL and get that single game.
4. As a player, I step through moves with the arrow keys and see each move's classification on the board and in text.
5. As a player, I jump straight to the key moments: blunders, mistakes and missed wins.
6. As a player, on a mistake I see the better move as an arrow and can play through the better line.
7. As a player, I see which tactic I missed (for example, a fork or mate in 3) and why it worked.
8. As a player, I try moves of my own on the board and get a live evaluation.
9. As a player, I find past games by opponent, opening, result or date, and add tags and notes.
10. As a player, I share a read-only link to a review.

## Game import

Games arrive three ways: PGN, Lichess and Chess.com. Every import ends in the same place, a normalised game record with its PGN, and opens the review screen. All fetching from Lichess and Chess.com runs on the backend, so the browser never calls third-party APIs.

**PGN**

- Upload a .pgn file (drag and drop or file picker), up to 5 MB and 200 games per file. A multi-game file opens a picker.
- Paste PGN text into a text box.
- Keep headers (players, ratings, event, date, time control, ECO), comments, clock times and variations from the source.
- Support a custom start position through the FEN/SetUp headers.
- On a parse error, show the line and move that failed and import the games that parsed.

**Lichess**

| Input | Behaviour |
| --- | --- |
| Game URL or 8-character game ID | Fetch that game's PGN with the single-game export endpoint |
| Username | Fetch recent games with the user games export, filtered by date range, count (default 20, max 200), speed and rated/casual |
| Linked account | Incremental sync: only games since the last sync |

- Request NDJSON with the PGN included, plus clock data and any existing Lichess evaluations. Existing evals can seed the review but never replace our own analysis.
- Optional personal API token per user, stored encrypted, for private games and higher limits.
- Make one request at a time per user and back off after a 429 response.

**Chess.com**

| Input | Behaviour |
| --- | --- |
| Username | List monthly archives with `/pub/player/{username}/games/archives`, then fetch the newest months with `/pub/player/{username}/games/{YYYY}/{MM}` until the requested count is reached |
| Game URL | Read the game ID and month from the URL, fetch that month's archive and match on the game URL |
| Linked account | Incremental sync: re-fetch the current month and any months after the last sync |

- The PubAPI has no single-game endpoint, so URL import always goes through the monthly archive.
- Send a descriptive User-Agent with a contact address, as Chess.com asks of API clients.
- Make requests serially, never in parallel. Use ETag / If-None-Match so unchanged months return 304.
- Handle 404, 410 and 429 responses explicitly in the UI, with a retry for 429.

**Sync and de-duplication**

- Users can link one Lichess and one Chess.com username in settings. Sync runs on demand and, if enabled, nightly.
- A game's identity is source + source game ID. PGN uploads use a hash of the normalised move list plus players and date. Duplicates are skipped and reported ("12 imported, 3 already in your library").
- Imported games can be queued for automatic review (setting: off / new games only / all).

Sources: [Lichess API docs](https://lichess.org/api) (endpoint names to be confirmed against the current OpenAPI spec), [Chess.com Published-Data API](https://www.chess.com/news/view/published-data-api), [Chess.com PubAPI help article](https://support.chess.com/en/articles/9650547-what-is-the-pubapi-and-how-do-i-use-it).

## Game review screen

The review screen is the product. It pairs a board with a text panel so that every finding is shown in both places at once, as in established review tools.

**Layout (desktop)**

- Left: the board, with a vertical eval bar beside it and player names, ratings and clocks above and below.
- Right: a tabbed panel. *Review* holds the summary, the current move's explanation and the annotated move list. *Analysis* holds engine lines for free exploration. *Notes* holds the user's comments.
- Below the board: the eval graph across the whole game, with markers for blunders, mistakes and misses. Clicking a point jumps to that move.
- On mobile: board on top, eval graph and current-move card under it, move list in a drawer.

**Review summary (top of panel)**

- Accuracy per side (0–100) and a count of moves in each classification per side.
- Game phase ratings (opening, middlegame, endgame) as a stretch goal.
- A "Start review" button that walks key moments in order.

**Navigation**

| Action | Control |
| --- | --- |
| Next / previous move | → / ← keys, buttons, mouse wheel over the board |
| First / last move | Home / End, ↑ / ↓ |
| Next / previous key moment | Shift + → / ← |
| Flip board | F |
| Show / hide best-move arrow | B |
| Play the better line | Space on a flagged move, or "Show line" |
| Autoplay | P, with speed setting |

**On the board**

- Highlight the last move's from and to squares, tinted by its classification colour.
- Place a classification badge (icon) on the destination square of the current move: brilliant, great, best, excellent, good, book, inaccuracy, mistake, miss, blunder, forced.
- Draw an arrow for the move played and, when it was not best, a green arrow for the best move.
- Draw a red threat arrow when the move allowed a tactic, and highlight the piece left hanging.
- "Show line" enters a temporary variation: the best line plays out move by move with arrows, then returns to the game.
- Free exploration: dragging a piece creates a variation in the move tree, with a live evaluation and top 3 engine lines.

**Text panel for the current move**

- Headline: the move, its badge and a one-line verdict, for example "Nxe5 is a blunder".
- Explanation: two or three sentences on what the move did and what it missed (see the analysis section for how text is generated).
- Better move with the eval before and after, and the best line in SAN, each move clickable.
- Missed tactic chip when one applies, for example "Missed fork" or "Missed mate in 3".
- "Retry" button on mistakes and blunders: the user tries to find the better move before the answer is shown (stretch).

**Annotated move list**

- Two-column SAN list with a badge after each move, colour-coded, and inline variations shown indented.
- Filter toggles to show only key moments or one side's moves.

**Board library choice**

- Rules and move generation: chess.js (BSD-2-Clause).
- Board rendering: chessground (GPL-3.0, used by Lichess), for its arrow, highlight and drag support. It fits the GPL-3.0 licence chosen for both repos.

## Analysis engine and move classification

Each move is judged by how much of the mover's winning chances it gave away, not by raw centipawns. Stockfish evaluates every position, evaluations become win probabilities, and the drop in win probability sets the classification. Special labels (brilliant, great, miss, book, forced) are layered on top by rule.

**Engine setup**

- Latest stable Stockfish (NNUE), version pinned in the worker's Docker image and stored with every analysis.
- Presets: *Quick* (depth 14), *Standard* (depth 18, default), *Deep* (depth 22). Each position runs MultiPV 3 so the second-best move is known.
- Threads and hash are set per worker from config (for example 4 threads, 256 MB hash). Workers run one game at a time each.
- A position cache keyed by FEN + engine version + depth + MultiPV makes repeated openings and re-reviews near-instant.

**Pipeline per game**

1. Parse the PGN with python-chess and list every position (FEN) and the move played from it.
2. Evaluate each position with MultiPV 3, reading from the cache first. Stream progress ("ply 34 of 82") to the client.
3. For each move, compare the played move with the best move: win probability before, after, and if the best move had been played.
4. Classify the move (table below), then apply the special-case rules.
5. Detect tactics on the best line and the punishing line (motif tagger, below).
6. Generate the text explanation from these facts.
7. Compute per-side accuracy and key moments, save everything, and notify the client.

**From evaluation to win probability and accuracy**

Win probability for the side to move, from centipawns (cp), uses the published Lichess model. Mate scores map to 0 or 100.

```latex
W(cp) = 50 + 50 \left( \frac{2}{1 + e^{-0.00368208 \, cp}} - 1 \right)
```

Move accuracy follows from the drop in win probability, ΔW = W(before) − W(after), both from the mover's side:

```latex
\text{accuracy} = 103.1668 \, e^{-0.04354 \, \Delta W} - 3.1669
```

Game accuracy per side is the mean of move accuracies, weighted towards volatile positions. Chess.com's own accuracy model (CAPS2) is proprietary, so scores will differ slightly from Chess.com.

**Base classification by win-probability loss**

| Category | Win-probability loss (percentage points) | Notes |
| --- | --- | --- |
| Best | 0, engine's top move |  |
| Excellent | up to 2 |  |
| Good | 2 to 5 |  |
| Inaccuracy | 5 to 10 |  |
| Mistake | 10 to 20 |  |
| Blunder | over 20 | Also any move that turns a winning position (W ≥ 70) into a losing one (W ≤ 30) |

Thresholds approximate Chess.com's published expected-points bands and are editable in settings for tuning against the reference set.

**Special classifications**

| Label | Rule |
| --- | --- |
| Forced | Only one legal move |
| Book | Position matches a named opening line from the lichess-org/chess-openings dataset (CC0), before the first non-book move |
| Great | Best move, and the second-best move loses at least 10 points of win probability: the only good move in a critical position |
| Brilliant | Best or excellent move that sacrifices material (net material loss after a static exchange check that is not recovered within the next 4 plies of the best line), not played in an already winning position (W < 90 before the move) and not in a losing one afterwards |
| Miss | The opponent's previous move was a mistake or blunder, and this move gives back at least half of the advantage that the best move would have kept |

**Missed tactics and better lines**

- For every inaccuracy, mistake, blunder or miss, store the best move and its principal variation (up to 10 plies) with the evaluation at the end.
- When the played move allowed a punishment, also store the opponent's best reply line, which drives the red threat arrow.
- A motif tagger runs python-chess over both lines and tags what it finds. Phase 2: hanging piece, mate in N, fork, pin, skewer. Phase 4: discovered attack, double check, back-rank mate, removal of the defender, trapped piece, promotion.
- "Missed lines that lead to an advantage" = positions where the best move gained at least 10 points of win probability (or reached mate) and the played move did not. These are the key moments the summary links to.

**Text explanations**

- v1 is template-based and built only from computed facts: material change, motif tags, eval before and after, threat square. Example: "Bc4 is a mistake. It leaves the knight on f6 pinned, and after Qa4 Black loses a piece. Best was Nd5, keeping a 1.2-pawn edge."
- Every claim in the text must come from the engine line or the tagger. No free-form chess reasoning in v1.
- An LLM coaching layer is out of scope for v1. The facts behind each explanation are stored as structured data, so one can be added later without changing the engine pipeline.

**Live exploration**

- Variations the user plays on the board are evaluated by Stockfish compiled to WebAssembly in the browser (MultiPV 3, searching until the user moves on). Exploration costs the server nothing and keeps working when the server is offline.
- Multi-threaded WASM needs SharedArrayBuffer, so Pages serves the app with cross-origin isolation headers (Cross-Origin-Opener-Policy: same-origin, Cross-Origin-Embedder-Policy: require-corp) from a `_headers` file. Without them the engine falls back to one thread.
- Full game reviews stay on the server. The result is saved and visible on every device, one pinned engine version keeps classifications consistent, the position cache is shared, and phones are spared a long CPU-heavy job.
- If the server is offline, the browser can run a Quick review of the open game, shown but not saved (stretch).

## Accounts, library and settings

Each user has a private library of games and reviews on the home server. Accounts are invite-only, created from an invite link the owner generates.

**Accounts**

- Email + password login (argon2id hashes), with a session in an HttpOnly, Secure cookie. Password reset by email.
- Optional "Sign in with Lichess" (Lichess OAuth) as a later addition.
- Roles: *owner* (manage invites, engine settings, worker count, see job queue) and *player*.
- Users can export all their data (PGN + review JSON) and delete their account and data.

**Library**

- Table of games: date, players and ratings, result, time control, opening, source, accuracy, number of blunders, review status.
- Filters: source, colour played, result, time control, opening/ECO, opponent, date range, "has blunders", tag.
- Search by opponent name or opening name.
- Tags and collections (for example "Club league 2027"), plus a free-text note per game and per move.
- Bulk actions: review selected, tag, delete.
- Share link: a random read-only URL for one review, revocable.

**Settings**

- Linked usernames for Lichess and Chess.com, nightly sync on/off, auto-review on import.
- Default analysis preset, board theme, piece set, sound, arrow and badge visibility.
- Classification thresholds (advanced, owner can set the site default).
- Lichess API token (optional, stored encrypted).

## System architecture

The frontend is a static build on Cloudflare Pages. Everything stateful runs in Docker Compose on the home server, reached only through a Cloudflare Tunnel.

&#91;embedded content: system architecture · Cloudflare and home server\]

The browser loads the app from Pages and calls the API on its own subdomain. Cloudflare forwards those calls down the tunnel, and only the API service calls out to Lichess and Chess.com.

**Compose services**

| Service | Role | Instances |
| --- | --- | --- |
| cloudflared | Tunnel connector to Cloudflare | 1 |
| api | FastAPI app: auth, imports, library, review results, SSE | 1 |
| worker | Runs review jobs with Stockfish | N, set from CPU cores ÷ threads per worker |
| redis | Job queue and progress pub/sub, AOF persistence | 1 |
| postgres | Users, games, reviews, position cache, on an SSD volume | 1 |
| backup | Nightly `pg_dump` and off-site copy | 1 (scheduled) |

**Review request flow**

1. The client calls `POST /games/{id}/reviews`. The API creates a review row (status queued), enqueues a job and returns 202 with the job ID.
2. The client opens `GET /jobs/{id}/events` (SSE).
3. A worker takes the job, evaluates positions and publishes progress to Redis. The API relays it to the SSE stream.
4. The worker writes the per-move results and marks the review done. The client loads `GET /reviews/{id}` and renders it.

SSE responses send a heartbeat every 20 seconds so Cloudflare's proxy does not close an idle stream.

## API and data model

The backend exposes a JSON REST API under `/api/v1`, plus Server-Sent Events for analysis progress. Long work (imports, reviews) returns 202 with a job ID; the client follows progress over SSE.

**Endpoints**

| Method and path | Purpose |
| --- | --- |
| `POST /auth/login`, `POST /auth/logout`, `GET /me` | Session login, logout, current user |
| `POST /auth/register` | Register with an invite token |
| `POST /imports/pgn` | Upload a file (multipart) or paste text; returns created game IDs |
| `POST /imports/lichess` | Body: game URL or username + filters; returns job ID |
| `POST /imports/chesscom` | Body: game URL or username + filters; returns job ID |
| `GET /games` | Library list with filters, sort and paging |
| `GET /games/{id}` | Game with PGN, headers and latest review summary |
| `PATCH /games/{id}`, `DELETE /games/{id}` | Tags, notes, collection; delete |
| `POST /games/{id}/reviews` | Start a review with a preset; returns job ID |
| `GET /reviews/{id}` | Full review: per-move results, accuracy, key moments |
| `GET /jobs/{id}/events` | SSE stream: queued, progress (ply n of m), done, failed |
| `POST /engine/eval` | Server eval for a FEN, used only when the browser engine is unavailable; rate-limited per user |
| `POST /games/{id}/share`, `GET /shared/{token}` | Create or revoke a share link; public read-only review |
| `GET /settings`, `PUT /settings` | User settings and linked accounts |
| `GET /health` | Liveness and engine/worker status for the frontend banner |

An OpenAPI spec is generated from the backend code and used to generate the frontend's typed client.

**Data model (Postgres)**

| Table | Key fields |
| --- | --- |
| users | id, email, password\_hash, role, created\_at |
| invites | token, created\_by, expires\_at, used\_by |
| sessions | id, user\_id, expires\_at, user\_agent |
| linked\_accounts | user\_id, provider (lichess / chesscom), username, api\_token\_enc, last\_synced\_at, auto\_sync |
| games | id, user\_id, source, source\_game\_id, pgn, white, black, white\_elo, black\_elo, result, time\_control, eco, opening, played\_at, dedupe\_hash, tags\[\], note |
| reviews | id, game\_id, engine\_version, preset, status, accuracy\_white, accuracy\_black, thresholds\_json, created\_at |
| review\_moves | review\_id, ply, san, uci, fen\_before, eval\_before, eval\_after, best\_uci, best\_pv\[\], threat\_pv\[\], win\_loss, classification, motifs\[\], explanation |
| move\_notes | game\_id, ply, user\_id, text |
| position\_cache | fen, engine\_version, depth, multipv, lines\_json, created\_at (primary key on the first four) |
| share\_links | token, review\_id, created\_by, revoked\_at |

The job queue and progress events live in Redis, not Postgres. Evaluations are stored as centipawns or mate-in-N, always from White's point of view, and converted for display.

## Non-functional requirements

The server sits on a home network, so security and graceful degradation matter more than scale.

**Performance**

| Requirement | Target |
| --- | --- |
| First load of the SPA (Pages, cached assets) | under 2 s on broadband |
| Move step (board, badge, arrows, text) | under 50 ms, all data already loaded |
| Standard review, 40-move game | under 90 s with 1 worker |
| Live eval for a new position | first line under 1 s |
| Concurrent reviews | one per worker; extra jobs queue with a visible position |

**Security**

- No inbound ports open on the home router. All traffic reaches the server through a Cloudflare Tunnel (outbound connection from `cloudflared`).
- Serve the frontend on a custom domain (for example `chess.dodders.org`) and the API on `api.chess.dodders.org`. Same-site cookies (SameSite=Lax) then work without third-party cookie issues.
- CORS allows only the Pages domain and its preview domains. CSRF token on state-changing requests.
- Rate limits on login, imports and live eval. Cloudflare WAF rules in front.
- Validate PGN size and content before parsing. The engine only ever receives FENs and UCI moves the backend generated.
- Worker containers have no internet access and run with CPU and memory limits, so a large queue cannot starve the rest of the server.
- Lichess tokens encrypted at rest; secrets in environment files kept out of Git.

**Reliability and operations**

- The frontend works when the server is down: it shows an "analysis server offline" banner from `/health`, and shared reviews and already-loaded games still render.
- Jobs survive restarts: queued jobs persist in Redis with AOF, and interrupted reviews resume from the position cache.
- Nightly `pg_dump` to a separate disk plus an off-site copy; restore tested once per quarter.
- Structured JSON logs; a simple metrics page for the owner (queue length, review times, cache hit rate).

**Privacy**

- Games and reviews are private to their owner unless shared by link.
- Only public game data is fetched from Lichess and Chess.com, plus private Lichess games when a user adds their own token.

## Repositories, tech stack and delivery

One GitHub repository, `dodders/blunderbuss`, holds both halves in separate folders. Each half deploys itself on merge to `main`, and path filters stop a change to one half from building or deploying the other.

```
blunderbuss/
├── web/                 # Vite + React SPA → Cloudflare Pages
├── server/              # FastAPI app, analysis worker, Dockerfiles, migrations
├── fixtures/            # shared PGNs, test positions, reference set
├── deploy/              # docker-compose.yml, cloudflared config
└── .github/workflows/   # web.yml, server.yml (path-filtered)
```

One repo keeps API and UI changes in a single PR and keeps the generated API client in step with the server. `fixtures/` sits at the top because server tests and web Playwright tests both use it.

| Folder | Deploys to | How |
| --- | --- | --- |
| `web/` | Cloudflare Pages | Pages Git integration with root directory `web/` and build watch paths `web/**`: production on `main`, a preview URL per pull request |
| `server/` + `deploy/` | Home Linux server | `server.yml` (runs on `server/**`, `deploy/**`) builds images and pushes them to GitHub Container Registry; a self-hosted runner (or a pull-based updater) on the server runs `docker compose pull && up -d` |

**Tech stack**

| Layer | Choice | Why |
| --- | --- | --- |
| Frontend | React, TypeScript, Vite, TanStack Query | Mainstream, fast builds, static output for Pages |
| Board and rules | chessground or react-chessboard; chess.js | Arrows, highlights, drag; legal-move logic in the browser |
| Eval graph | A small SVG chart component (or Recharts) | Clickable points, markers per classification |
| API | Python, FastAPI | Same language as python-chess; OpenAPI out of the box |
| Chess logic on server | python-chess | PGN parsing, UCI engine control, attack maps for the motif tagger |
| Engine | Stockfish, pinned version (server); Stockfish WASM (browser) | Strongest open engine, UCI |
| Queue | Redis + a Python job library (arq or RQ) | Simple, persistent, pub/sub for progress |
| Database | Postgres, migrations with Alembic | Relational library data plus JSON columns |
| Ingress | Cloudflare Tunnel (`cloudflared` container) | No open ports, TLS at the edge |

**CI checks**

- Web: lint, type-check, unit tests (Vitest), Playwright smoke test on the review screen against a fixture review.
- Server: lint, type-check, unit tests (pytest), and a classification regression test that reviews the reference games and fails if agreement drops below the target.
- Dependabot (or Renovate) on the repo; the Stockfish version is bumped deliberately, since it changes evaluations.

**Environments**

- Local: `docker compose up` runs the full backend; the web app runs with Vite against it.
- Preview: each Pages preview points at the production API with preview origins allowed by CORS (no separate staging server in v1).
- Production: Pages + home server.

**Licensing**

The repo is GPL-3.0, matching Stockfish, python-chess, chessground and the Stockfish WebAssembly build. It carries the licence file and keeps the upstream notices.

## Roadmap

The build runs in four phases, and the review engine comes before imports: a pasted PGN is enough to prove the core experience.

&#91;embedded content: roadmap · 4 phases with exit gates\]

Each phase ends at its gate. Phase 2's gate is the classification agreement target from the success metrics (80% of moves on the 20-game reference set). Phases 3 and 4 can overlap once phase 2's gate is met.

## Risks and open questions

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Classifications differ from Chess.com's | Users distrust the review | Hand-labelled reference set, tunable thresholds, CI regression test |
| Home server or ISP outage | Imports and new reviews stop | Offline banner; cached reviews still render; optional WASM engine fallback |
| Chess.com or Lichess API changes or rate limiting | Imports fail | Adapters isolated per provider, serial requests, clear errors, PGN upload always works |
| Long queues when several users import many games | Slow reviews | Auto-review off by default for bulk imports, queue position shown, more workers via config |
| Exposing a home machine to the internet | Security incident | Tunnel only, no open ports, WAF, rate limits, isolated worker containers, updates via Dependabot |
| GPL obligations from Stockfish and chess libraries | Licence conflict | Decide licences up front (below) |
| Template explanations feel repetitive | Lower engagement | Varied templates per motif; an LLM rewrite can be added later |

**Decisions (12 Dec 2026)**

| Question | Decision |
| --- | --- |
| Who can use it | Invite-only, fewer than 5 users at launch; 1–2 analysis workers are enough |
| Backend language | Python (FastAPI) |
| Licence | One repo, dodders/blunderbuss (web/ and server/ folders), GPL-3.0; chessground for the board |
| Where analysis runs | Full reviews on the server; live exploration in the browser (Stockfish WASM) |
| LLM explanations | Out of scope for v1; may be added later |
| Domains | `chess.dodders.org` (Pages), `api.chess.dodders.org` (API through the tunnel) |

**Open questions**

- [ ] Confirm current Lichess export endpoints and parameters against the live API spec (deferred to implementation).
