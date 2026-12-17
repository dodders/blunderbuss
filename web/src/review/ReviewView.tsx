import type { DrawShape } from "chessground/draw";
import type { Key } from "chessground/types";
import { useEffect, useMemo, useState } from "react";

import Board from "./Board";
import AnalysisPanel from "./AnalysisPanel";
import EvalGraph from "./EvalGraph";
import { loadGame } from "./game";
import MoveList from "./MoveList";
import { actionForKey, isTyping, step } from "./navigation";
import {
  badgeSvg,
  bestMoveSan,
  evalText,
  LABELS,
  nextKeyMoment,
  type Review,
  whiteWinPct,
} from "./review";

export interface ViewPrefs {
  show_arrows: boolean;
  show_badges: boolean;
}

export default function ReviewView({
  title,
  review,
  pgn,
  prefs = { show_arrows: true, show_badges: true },
  children,
}: {
  title: string;
  review: Review;
  pgn: string;
  prefs?: ViewPrefs;
  children?: React.ReactNode;
}) {
  const loaded = useMemo(() => {
    const r = loadGame(pgn);
    return r.ok ? r : null;
  }, [pgn]);
  const [ply, setPly] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [showBest, setShowBest] = useState(prefs.show_arrows);
  const total = review.moves.length;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isTyping(e.target) || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.shiftKey && (e.key === "ArrowRight" || e.key === "ArrowLeft")) {
        e.preventDefault();
        setPly((p) =>
          nextKeyMoment(p, review.key_moments, e.key === "ArrowRight" ? 1 : -1),
        );
        return;
      }
      if (e.key === "b" || e.key === "B") return setShowBest((s) => !s);
      const action = actionForKey(e.key, { shift: e.shiftKey });
      if (!action) return;
      e.preventDefault();
      if (action === "flip") setFlipped((f) => !f);
      else setPly((p) => step(p, total, action));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [review.key_moments, total]);

  const move = ply > 0 ? review.moves[ply - 1] : undefined;
  const shapes = useMemo<DrawShape[]>(() => {
    if (!move) return [];
    const out: DrawShape[] = prefs.show_badges
      ? [
          {
            orig: move.uci.slice(2, 4) as Key,
            customSvg: { html: badgeSvg(move.classification) },
          },
        ]
      : [];
    if (
      showBest &&
      move.best_uci &&
      move.classification !== "best" &&
      move.best_uci !== move.uci
    ) {
      out.push({
        orig: move.best_uci.slice(0, 2) as Key,
        dest: move.best_uci.slice(2, 4) as Key,
        brush: "green",
      });
    }
    return out;
  }, [move, showBest, prefs.show_badges]);
  const lastMove = useMemo<[Key, Key] | undefined>(() => {
    const m = loaded && ply > 0 ? loaded.moves[ply - 1] : undefined;
    return m ? [m.from as Key, m.to as Key] : undefined;
  }, [loaded, ply]);

  if (!loaded) return null;
  const current = move
    ? move.eval_after
    : (review.moves[0]?.eval_before ?? { cp: 0 });
  const whitePct = whiteWinPct(current);
  const line = move ? bestMoveSan(move) : [];

  const mark = move ? LABELS[move.classification] : undefined;
  const nextKey = nextKeyMoment(ply, review.key_moments, 1);

  return (
    <section className="stack">
      <div className="review-head">
        <h2>{title}</h2>
        {children}
        <button onClick={() => setPly(nextKey)} disabled={nextKey === ply}>
          Next key moment
        </button>
      </div>
      <div className="stats">
        <div className="stat white">
          <span>White accuracy</span>
          <strong>{review.accuracy_white?.toFixed(0) ?? "?"}</strong>
        </div>
        <div className="stat black">
          <span>Black accuracy</span>
          <strong>{review.accuracy_black?.toFixed(0) ?? "?"}</strong>
        </div>
        <div className="stat">
          <span>Key moments</span>
          <strong>{review.key_moments.length}</strong>
        </div>
      </div>
      <div className="review-grid">
        <div className="board-wrap">
          <div
            role="meter"
            aria-label="Evaluation"
            aria-valuenow={Math.round(whitePct)}
            aria-valuetext={evalText(current)}
            title={evalText(current)}
            className="evalbar"
            style={{ flexDirection: flipped ? "column" : "column-reverse" }}
          >
            <div style={{ height: `${whitePct}%` }} />
          </div>
          <Board
            fen={loaded.fens[ply]}
            lastMove={lastMove}
            orientation={flipped ? "black" : "white"}
            shapes={shapes}
            onWheelStep={(d) =>
              setPly((p) => step(p, total, d === 1 ? "next" : "prev"))
            }
          />
        </div>
        <div className="side">
          <div
            aria-live="polite"
            data-testid="move-card"
            className="move-card"
            style={{ "--mark": mark?.color } as React.CSSProperties}
          >
            {move ? (
              <>
                <div className="move-title">
                  <span className="badge">{mark?.symbol}</span>
                  <span>
                    {move.san}: {mark?.title}
                  </span>
                </div>
                <p>{move.explanation}</p>
                <p className="muted">
                  Eval {evalText(move.eval_before)} →{" "}
                  {evalText(move.eval_after)}
                </p>
                {line.length > 0 && (
                  <p className="line">Better line: {line.join(" ")}</p>
                )}
              </>
            ) : (
              <p className="muted">
                Step through the game with the arrow keys. Shift + arrows jump
                between key moments.
              </p>
            )}
          </div>
          <AnalysisPanel fen={loaded.fens[ply]} />
          <div className="moves">
            <MoveList
              moves={loaded.moves}
              ply={ply}
              onSelect={setPly}
              labels={review.moves.map((m) => m.classification)}
            />
          </div>
        </div>
      </div>
      <div className="graph">
        <EvalGraph moves={review.moves} ply={ply} onSelect={setPly} />
      </div>
    </section>
  );
}
