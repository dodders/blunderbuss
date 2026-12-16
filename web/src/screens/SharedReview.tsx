import { useQuery } from "@tanstack/react-query";

import { getShared } from "../api";
import ReviewView from "../review/ReviewView";

/** A read-only review opened from a share link; works without an account. */
export default function SharedReview({ token }: { token: string }) {
  const shared = useQuery({
    queryKey: ["shared", token],
    queryFn: () => getShared(token),
  });
  if (shared.isPending) return <p>Loading…</p>;
  if (shared.isError)
    return <div role="alert">This link is not valid or was revoked.</div>;
  const { game, review } = shared.data;
  return (
    <ReviewView
      title={`${game.white} vs ${game.black}`}
      review={review}
      pgn={game.pgn}
    />
  );
}
