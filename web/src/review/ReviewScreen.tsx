import type { Key } from "chessground/types";
import { useEffect, useMemo, useState } from "react";

import Board from "./Board";
import { loadGame, type LoadedGame } from "./game";
import MoveList from "./MoveList";
import { actionForKey, isTyping, step } from "./navigation";

function Player({ name, elo }: { name: string; elo?: string }) {
  return (
    <div style={{ display: "flex", gap: "0.5rem", padding: "0.35rem 0.2rem" }}>
      <strong>{name}</strong>
      {elo && <span className="muted">({elo})</span>}
    </div>
  );
}

export default function ReviewScreen() {
  const [text, setText] = useState("");
  const [game, setGame] = useState<LoadedGame | null>(null);
  const [ply, setPly] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const loaded = game?.ok ? game : null;
  const total = loaded?.moves.length ?? 0;

  useEffect(() => {
    if (!loaded) return;
    const onKey = (e: KeyboardEvent) => {
      if (isTyping(e.target) || e.ctrlKey || e.metaKey || e.altKey) return;
      const action = actionForKey(e.key, { shift: e.shiftKey });
      if (!action) return;
      e.preventDefault();
      if (action === "flip") setFlipped((f) => !f);
      else setPly((p) => step(p, total, action));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [loaded, total]);

  const load = (pgn: string) => {
    const result = loadGame(pgn);
    setGame(result);
    setPly(0);
  };

  const lastMove = useMemo<[Key, Key] | undefined>(() => {
    const m = loaded && ply > 0 ? loaded.moves[ply - 1] : undefined;
    return m ? [m.from as Key, m.to as Key] : undefined;
  }, [loaded, ply]);

  const orientation = flipped ? "black" : "white";
  const h = loaded?.headers ?? {};
  const white = <Player name={h.White ?? "White"} elo={h.WhiteElo} />;
  const black = <Player name={h.Black ?? "Black"} elo={h.BlackElo} />;

  return (
    <section className="stack">
      <div className="hero">
        <span className="eyebrow">Offline board</span>
        <h2>Step through a PGN</h2>
        <p className="lede">
          No analysis, no server: just the board and the moves.
        </p>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          load(text);
        }}
        className="card"
        style={{ maxWidth: 560 }}
      >
        <label>
          Paste PGN
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={5}
          />
        </label>
        <label>
          Or open a .pgn file
          <input
            type="file"
            accept=".pgn,text/plain"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              const content = await file.text();
              setText(content);
              load(content);
            }}
          />
        </label>
        <button type="submit">Load game</button>
      </form>

      {game && !game.ok && <div role="alert">{game.error}</div>}

      {loaded && (
        <div className="review-grid">
          <div className="board-wrap" style={{ display: "block" }}>
            {flipped ? white : black}
            <Board
              fen={loaded.fens[ply]}
              lastMove={lastMove}
              orientation={orientation}
              onWheelStep={(d) =>
                setPly((p) => step(p, total, d === 1 ? "next" : "prev"))
              }
            />
            {flipped ? black : white}
          </div>
          <div className="moves" style={{ maxHeight: 560 }}>
            <MoveList moves={loaded.moves} ply={ply} onSelect={setPly} />
          </div>
        </div>
      )}
    </section>
  );
}
