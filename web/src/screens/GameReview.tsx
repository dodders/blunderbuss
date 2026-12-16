import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { DrawShape } from "chessground/draw";
import type { Key } from "chessground/types";
import { useEffect, useMemo, useState } from "react";

import {
  followJob,
  getGame,
  getReview,
  type JobState,
  startReview,
} from "../api";
import Board from "../review/Board";
import EvalGraph from "../review/EvalGraph";
import { loadGame } from "../review/game";
import MoveList from "../review/MoveList";
import { actionForKey, step } from "../review/navigation";
import {
  badgeSvg,
  bestMoveSan,
  evalText,
  LABELS,
  nextKeyMoment,
  type Review,
  whiteWinPct,
} from "../review/review";

function isTyping(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement &&
    /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)
  );
}

const IN_PROGRESS = ["queued", "running"];

export default function GameReview({ gameId }: { gameId: number }) {
  const client = useQueryClient();
  const [progress, setProgress] = useState<JobState | null>(null);
  const game = useQuery({
    queryKey: ["game", gameId],
    queryFn: () => getGame(gameId),
    // Poll while a review runs, so a finished review appears without a reload.
    refetchInterval: (q) =>
      IN_PROGRESS.includes(q.state.data?.review_status ?? "") ? 2000 : false,
  });
  const reviewId =
    game.data?.review_status === "done" ? game.data.review_id : null;
  const review = useQuery({
    queryKey: ["review", reviewId],
    queryFn: () => getReview(reviewId!),
    enabled: reviewId !== null,
  });
  const start = useMutation({
    mutationFn: () => startReview(gameId),
    onSuccess: ({ job_id }) => {
      followJob(job_id, setProgress);
      void client.invalidateQueries({ queryKey: ["game", gameId] });
    },
  });

  if (game.isPending) return <p>Loading…</p>;
  if (game.isError) return <div role="alert">{game.error.message}</div>;
  const g = game.data;
  const parsed = loadGame(g.pgn);
  if (!parsed.ok) return <div role="alert">{parsed.error}</div>;

  const title = `${g.white} vs ${g.black}`;
  if (review.data) {
    return <ReviewView title={title} review={review.data} pgn={g.pgn} />;
  }
  const running =
    IN_PROGRESS.includes(g.review_status ?? "") || start.isPending;
  return (
    <section style={{ display: "grid", gap: "0.75rem" }}>
      <h2>{title}</h2>
      {running ? (
        <p role="status">
          {progress?.total
            ? `Reviewing: ply ${progress.ply} of ${progress.total}`
            : "Review queued…"}
        </p>
      ) : (
        <>
          {g.review_status === "failed" && (
            <div role="alert">The last review failed.</div>
          )}
          <button onClick={() => start.mutate()}>Start review</button>
        </>
      )}
      {start.isError && <div role="alert">{start.error.message}</div>}
    </section>
  );
}

function ReviewView({
  title,
  review,
  pgn,
}: {
  title: string;
  review: Review;
  pgn: string;
}) {
  const loaded = useMemo(() => {
    const r = loadGame(pgn);
    return r.ok ? r : null;
  }, [pgn]);
  const [ply, setPly] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [showBest, setShowBest] = useState(true);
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
    const out: DrawShape[] = [
      {
        orig: move.uci.slice(2, 4) as Key,
        customSvg: { html: badgeSvg(move.classification) },
      },
    ];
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
  }, [move, showBest]);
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

  return (
    <section style={{ display: "grid", gap: "1rem" }}>
      <h2>{title}</h2>
      <p>
        Accuracy: White {review.accuracy_white?.toFixed(0) ?? "?"}, Black{" "}
        {review.accuracy_black?.toFixed(0) ?? "?"}. Key moments:{" "}
        {review.key_moments.length}.{" "}
        <button
          onClick={() => setPly(nextKeyMoment(ply, review.key_moments, 1))}
          disabled={nextKeyMoment(ply, review.key_moments, 1) === ply}
        >
          Next key moment
        </button>
      </p>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "1.5rem",
          alignItems: "flex-start",
        }}
      >
        <div style={{ display: "flex", gap: "0.5rem" }}>
          <div
            role="meter"
            aria-label="Evaluation"
            aria-valuenow={Math.round(whitePct)}
            aria-valuetext={evalText(current)}
            title={evalText(current)}
            style={{
              width: 18,
              background: "#222",
              display: "flex",
              flexDirection: flipped ? "column" : "column-reverse",
            }}
          >
            <div style={{ height: `${whitePct}%`, background: "#eee" }} />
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
        <div style={{ display: "grid", gap: "0.75rem", maxWidth: 360 }}>
          <div aria-live="polite" data-testid="move-card">
            {move ? (
              <>
                <strong style={{ color: LABELS[move.classification]?.color }}>
                  {LABELS[move.classification]?.symbol} {move.san}:{" "}
                  {LABELS[move.classification]?.title}
                </strong>
                <p>{move.explanation}</p>
                <p>
                  Eval {evalText(move.eval_before)} →{" "}
                  {evalText(move.eval_after)}
                </p>
                {line.length > 0 && <p>Better line: {line.join(" ")}</p>}
              </>
            ) : (
              <p>
                Step through the game with the arrow keys. Shift + arrows jump
                between key moments.
              </p>
            )}
          </div>
          <div style={{ maxHeight: 360, overflowY: "auto" }}>
            <MoveList
              moves={loaded.moves}
              ply={ply}
              onSelect={setPly}
              labels={review.moves.map((m) => m.classification)}
            />
          </div>
        </div>
      </div>
      <EvalGraph moves={review.moves} ply={ply} onSelect={setPly} />
    </section>
  );
}
