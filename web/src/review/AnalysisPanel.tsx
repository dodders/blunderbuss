import { useEffect, useState } from "react";

import type { EngineLine } from "../engine/uci";
import { getEngine } from "../engine/shared";
import { evalText, uciLineToSan } from "./review";

/** Live engine lines for the position on the board, computed in the browser (Stockfish WASM). */
export default function AnalysisPanel({ fen }: { fen: string }) {
  const [on, setOn] = useState(false);
  const [lines, setLines] = useState<EngineLine[]>([]);

  useEffect(() => {
    if (!on) return;
    const engine = getEngine();
    void engine.analyse(fen, setLines);
    return () => engine.stop();
  }, [on, fen]);

  return (
    <div className="card" style={{ padding: "0.9rem 1.1rem" }}>
      <label>
        <input
          type="checkbox"
          checked={on}
          onChange={(e) => {
            setOn(e.target.checked);
            setLines([]);
          }}
        />{" "}
        Analyse this position
      </label>
      {on && (
        <ol aria-label="Engine lines" className="engine-lines">
          {lines.length === 0 && (
            <li style={{ listStyle: "none" }}>Thinking…</li>
          )}
          {lines.map((l) => (
            <li key={l.multipv}>
              <strong>{evalText(l.score)}</strong> <small>d{l.depth}</small>{" "}
              {uciLineToSan(fen, l.pv.slice(0, 8)).join(" ")}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
