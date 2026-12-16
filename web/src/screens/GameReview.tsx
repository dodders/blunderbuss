import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import {
  followJob,
  getSettings,
  getGame,
  getReview,
  type JobState,
  startReview,
} from "../api";
import { loadGame } from "../review/game";
import ReviewView from "../review/ReviewView";
import { GameNote, MoveNote } from "./Notes";
import ShareControls from "./ShareControls";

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
  const settings = useQuery({ queryKey: ["settings"], queryFn: getSettings });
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
    return (
      <ReviewView
        title={title}
        review={review.data}
        pgn={g.pgn}
        prefs={settings.data?.preferences}
        key={settings.data ? "p" : "d"}
        renderNotes={(ply) => <MoveNote gameId={gameId} ply={ply} />}
      >
        <ShareControls gameId={gameId} />
        <GameNote gameId={gameId} initial={g.note} />
      </ReviewView>
    );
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
