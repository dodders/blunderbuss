import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { listGames } from "../api";

export default function Library() {
  const [page, setPage] = useState(1);
  const games = useQuery({
    queryKey: ["games", page],
    queryFn: () => listGames(page),
  });

  if (games.isPending) return <p>Loading your games…</p>;
  if (games.isError) return <div role="alert">{games.error.message}</div>;
  const { items, total, page_size } = games.data;
  if (total === 0) {
    return (
      <p>
        No games yet. <a href="#/import">Import some</a>.
      </p>
    );
  }
  const pages = Math.max(1, Math.ceil(total / page_size));

  return (
    <section>
      <h2>Library ({total})</h2>
      <table>
        <thead>
          <tr>
            <th>Date</th>
            <th>Players</th>
            <th>Result</th>
            <th>Opening</th>
            <th>Source</th>
            <th>Review</th>
          </tr>
        </thead>
        <tbody>
          {items.map((g) => (
            <tr key={g.id}>
              <td>{g.played_at ?? ""}</td>
              <td>
                <a href={`#/game/${g.id}`}>
                  {g.white}
                  {g.white_elo ? ` (${g.white_elo})` : ""} vs {g.black}
                  {g.black_elo ? ` (${g.black_elo})` : ""}
                </a>
              </td>
              <td>{g.result}</td>
              <td>{g.opening ?? g.eco ?? ""}</td>
              <td>{g.source}</td>
              <td>
                {g.review_status === "done"
                  ? `${g.accuracy_white?.toFixed(0) ?? "?"} / ${g.accuracy_black?.toFixed(0) ?? "?"}`
                  : (g.review_status ?? "not reviewed")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {pages > 1 && (
        <p>
          <button disabled={page <= 1} onClick={() => setPage(page - 1)}>
            Previous
          </button>{" "}
          Page {page} of {pages}{" "}
          <button disabled={page >= pages} onClick={() => setPage(page + 1)}>
            Next
          </button>
        </p>
      )}
    </section>
  );
}
