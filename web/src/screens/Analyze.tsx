import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import {
  analyseGame,
  getSettings,
  type ImportedGame,
  type ImportedGames,
  listChessComGames,
  listLichessGames,
  parsePgn,
  parsePgnFile,
} from "../api";
import { loadGame } from "../review/game";
import ReviewView from "../review/ReviewView";
import type { Review } from "../review/review";

type Provider = "lichess" | "chesscom";
const NAMES: Record<Provider, string> = {
  lichess: "Lichess",
  chesscom: "Chess.com",
};

const label = (g: ImportedGame) =>
  `${g.white}${g.white_elo ? ` (${g.white_elo})` : ""} vs ${g.black}${
    g.black_elo ? ` (${g.black_elo})` : ""
  }`;

/** Username box and an "Import…" button: lists that player's last 20 games to choose from. */
function ProviderImport({
  provider,
  onGames,
}: {
  provider: Provider;
  onGames: (games: ImportedGames) => void;
}) {
  const name = NAMES[provider];
  const [username, setUsername] = useState("");
  const list = useMutation({
    mutationFn: () =>
      (provider === "lichess" ? listLichessGames : listChessComGames)(
        username.trim(),
      ),
    onSuccess: onGames,
  });
  return (
    <form
      aria-label={`${name} import`}
      onSubmit={(e) => {
        e.preventDefault();
        list.mutate();
      }}
      className="card"
    >
      <h3>
        <span
          className="dot"
          style={{ background: provider === "lichess" ? "#f1f5f9" : "#81b64c" }}
        />
        {name}
      </h3>
      <p className="muted">Last 20 games of any {name} player.</p>
      <label>
        {name} username
        <input value={username} onChange={(e) => setUsername(e.target.value)} />
      </label>
      <button type="submit" disabled={!username.trim() || list.isPending}>
        {list.isPending ? "Fetching…" : "Import…"}
      </button>
      {list.isError && <div role="alert">{list.error.message}</div>}
    </form>
  );
}

function Picker({
  games,
  onAnalyse,
}: {
  games: ImportedGame[];
  onAnalyse: (g: ImportedGame) => void;
}) {
  const [chosen, setChosen] = useState<number | null>(null);
  return (
    <form
      aria-label="Choose a game"
      onSubmit={(e) => {
        e.preventDefault();
        if (chosen !== null) onAnalyse(games[chosen]);
      }}
      className="card"
    >
      <h3>Choose a game to analyse</h3>
      {games.length === 0 && <p>No games found.</p>}
      <ul className="picker">
        {games.map((g, i) => (
          <li key={`${g.source_game_id ?? "pgn"}-${i}`}>
            <label>
              <input
                type="radio"
                name="game"
                checked={chosen === i}
                onChange={() => setChosen(i)}
              />{" "}
              <strong>{label(g)}</strong> · {g.result}
              <br />
              <small>
                {g.played_at ?? "no date"} · {g.opening ?? "unknown opening"} ·{" "}
                {Math.ceil(g.ply_count / 2)} moves
              </small>
            </label>
          </li>
        ))}
      </ul>
      <button type="submit" disabled={chosen === null}>
        Analyse selected game
      </button>
    </form>
  );
}

interface Done {
  game: ImportedGame;
  review: Review;
}

/** The only way into a review: pick one game (pasted PGN, a file, or one of a player's last 20
 *  on Lichess / Chess.com), analyse it, and look at the result. Nothing is saved. */
export default function Analyze() {
  const settings = useQuery({ queryKey: ["settings"], queryFn: getSettings });
  const [text, setText] = useState("");
  const [choices, setChoices] = useState<ImportedGames | null>(null);
  const [progress, setProgress] = useState<string | null>(null);
  const [pct, setPct] = useState<number | null>(null);
  const [done, setDone] = useState<Done | null>(null);

  const analyse = useMutation({
    mutationFn: (game: ImportedGame) => {
      setDone(null);
      setProgress("Starting analysis…");
      setPct(null);
      return analyseGame(
        game.pgn,
        settings.data?.preferences.default_preset ?? "standard",
        (ply, total) => {
          setProgress(`Analysing: position ${ply} of ${total}`);
          setPct(Math.round((ply / total) * 100));
        },
      ).then((review) => ({ game, review }));
    },
    onSuccess: (result) => {
      setDone(result);
      setChoices(null);
    },
    onSettled: () => setProgress(null),
  });
  // A pasted or uploaded PGN with one game goes straight to analysis; more than one is a list.
  const fromPgn = (r: ImportedGames) => {
    if (r.games.length === 1) {
      setChoices(null);
      analyse.mutate(r.games[0]);
    } else setChoices(r);
  };
  const paste = useMutation({ mutationFn: parsePgn, onSuccess: fromPgn });
  const upload = useMutation({ mutationFn: parsePgnFile, onSuccess: fromPgn });
  const error = paste.error ?? upload.error ?? analyse.error;
  const busy = analyse.isPending;

  if (done) {
    const parsed = loadGame(done.game.pgn);
    return parsed.ok ? (
      <ReviewView
        title={label(done.game)}
        review={done.review}
        pgn={done.game.pgn}
        prefs={settings.data?.preferences}
        key={settings.data ? "p" : "d"}
      >
        <button onClick={() => setDone(null)}>Analyse another game</button>
      </ReviewView>
    ) : null;
  }

  return (
    <section className="stack">
      <div className="hero">
        <span className="eyebrow">Game review</span>
        <h2>Analyse a game</h2>
        <p className="lede">
          Bring one game: paste a PGN, upload a file, or pull a player&apos;s
          last 20 from Lichess or Chess.com. Stockfish finds your blunders,
          misses and the better lines. Nothing is saved.
        </p>
      </div>
      <div className="sources">
        <form
          className="card"
          onSubmit={(e) => {
            e.preventDefault();
            paste.mutate(text);
          }}
        >
          <h3>
            <span className="dot" style={{ background: "#34d399" }} />
            PGN
          </h3>
          <label>
            Paste PGN
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={6}
            />
          </label>
          <button
            type="submit"
            disabled={!text.trim() || paste.isPending || busy}
          >
            Analyse pasted PGN
          </button>
          <label>
            Or upload a .pgn file
            <input
              type="file"
              accept=".pgn,text/plain"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) upload.mutate(file);
              }}
            />
          </label>
        </form>
        <ProviderImport provider="lichess" onGames={setChoices} />
        <ProviderImport provider="chesscom" onGames={setChoices} />
      </div>
      {choices && <Picker games={choices.games} onAnalyse={analyse.mutate} />}
      {choices && choices.errors.length > 0 && (
        <div role="status">
          {choices.errors.length} game(s) could not be read.
        </div>
      )}
      {progress && (
        <div className="card progress">
          <p role="status">{progress}</p>
          <div className={`bar${pct === null ? " indeterminate" : ""}`}>
            <span style={pct === null ? undefined : { width: `${pct}%` }} />
          </div>
        </div>
      )}
      {error && <div role="alert">{error.message}</div>}
    </section>
  );
}
