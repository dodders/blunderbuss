import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useState } from "react";

import { bulkGames, type BulkBody, type GameFilters, listGames } from "../api";

const NO_FILTERS: GameFilters = { sort: "-date" };

function FilterBar({ onApply }: { onApply: (f: GameFilters) => void }) {
  const [f, setF] = useState<GameFilters>(NO_FILTERS);
  const set = (patch: Partial<GameFilters>) => setF({ ...f, ...patch });
  return (
    <form
      aria-label="Filter games"
      onSubmit={(e) => {
        e.preventDefault();
        onApply(f);
      }}
      style={{
        display: "flex",
        flexWrap: "wrap",
        gap: "0.75rem",
        alignItems: "end",
      }}
    >
      <label>
        Search
        <input
          value={f.q ?? ""}
          onChange={(e) => set({ q: e.target.value })}
          placeholder="Opponent or opening"
        />
      </label>
      <label>
        Source
        <select
          value={f.source ?? ""}
          onChange={(e) => set({ source: e.target.value })}
        >
          <option value="">Any</option>
          <option value="pgn">PGN</option>
          <option value="lichess">Lichess</option>
          <option value="chesscom">Chess.com</option>
        </select>
      </label>
      <label>
        Result
        <select
          value={f.result ?? ""}
          onChange={(e) => set({ result: e.target.value })}
        >
          <option value="">Any</option>
          <option value="1-0">White won</option>
          <option value="0-1">Black won</option>
          <option value="1/2-1/2">Draw</option>
        </select>
      </label>
      <label>
        Tag
        <input
          value={f.tag ?? ""}
          onChange={(e) => set({ tag: e.target.value })}
        />
      </label>
      <label>
        <input
          type="checkbox"
          checked={f.has_blunders ?? false}
          onChange={(e) => set({ has_blunders: e.target.checked })}
        />{" "}
        Has blunders
      </label>
      <label>
        Sort
        <select value={f.sort} onChange={(e) => set({ sort: e.target.value })}>
          <option value="-date">Newest played</option>
          <option value="date">Oldest played</option>
          <option value="-created">Recently added</option>
        </select>
      </label>
      <button type="submit">Filter</button>
      <button
        type="button"
        onClick={() => {
          setF(NO_FILTERS);
          onApply(NO_FILTERS);
        }}
      >
        Reset
      </button>
    </form>
  );
}

export default function Library() {
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState<GameFilters>(NO_FILTERS);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [tag, setTag] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const games = useQuery({
    queryKey: ["games", page, filters],
    queryFn: () => listGames(page, filters),
    placeholderData: keepPreviousData, // keep the table (and the filter bar) while a new page loads
  });
  const bulk = useMutation({
    mutationFn: (body: BulkBody) => bulkGames(body),
    onSuccess: (r, body) => {
      const done = {
        delete: `Deleted ${r.affected} games`,
        tag: `Tagged ${r.affected} games`,
        untag: `Removed the tag from ${r.affected} games`,
        review: `Queued ${r.affected} reviews`,
      }[body.action];
      setMessage(r.skipped ? `${done} (${r.skipped} skipped)` : done);
      setSelected(new Set());
      setConfirmDelete(false);
      void client.invalidateQueries({ queryKey: ["games"] });
    },
  });
  const apply = (f: GameFilters) => {
    setFilters(f);
    setPage(1);
    setSelected(new Set());
  };

  if (games.isPending) return <p>Loading your games…</p>;
  if (games.isError) return <div role="alert">{games.error.message}</div>;
  const { items, total, page_size } = games.data;
  const filtered = JSON.stringify(filters) !== JSON.stringify(NO_FILTERS);
  const pages = Math.max(1, Math.ceil(total / page_size));
  const ids = [...selected];
  const toggle = (id: number) => {
    const next = new Set(selected);
    if (!next.delete(id)) next.add(id);
    setSelected(next);
  };

  return (
    <section style={{ display: "grid", gap: "0.75rem" }}>
      <h2>Library ({total})</h2>
      <FilterBar onApply={apply} />
      {total === 0 ? (
        filtered ? (
          <p>No games match these filters.</p>
        ) : (
          <p>
            No games yet. <a href="#/import">Import some</a>.
          </p>
        )
      ) : (
        <>
          {selected.size > 0 && (
            <div
              role="toolbar"
              aria-label="Bulk actions"
              style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}
            >
              <strong>{selected.size} selected</strong>
              <button onClick={() => bulk.mutate({ ids, action: "review" })}>
                Review selected
              </button>
              <input
                aria-label="Tag name"
                value={tag}
                onChange={(e) => setTag(e.target.value)}
                placeholder="tag"
              />
              <button
                disabled={!tag.trim()}
                onClick={() => bulk.mutate({ ids, action: "tag", tag })}
              >
                Add tag
              </button>
              <button
                disabled={!tag.trim()}
                onClick={() => bulk.mutate({ ids, action: "untag", tag })}
              >
                Remove tag
              </button>
              {confirmDelete ? (
                <>
                  <button
                    onClick={() => bulk.mutate({ ids, action: "delete" })}
                  >
                    Confirm: delete {selected.size} games for good
                  </button>
                  <button onClick={() => setConfirmDelete(false)}>
                    Cancel
                  </button>
                </>
              ) : (
                <button onClick={() => setConfirmDelete(true)}>
                  Delete selected
                </button>
              )}
            </div>
          )}
          {bulk.isError && <div role="alert">{bulk.error.message}</div>}
          {message && <div role="status">{message}</div>}
          <table>
            <thead>
              <tr>
                <th>
                  <input
                    type="checkbox"
                    aria-label="Select all on this page"
                    checked={
                      items.length > 0 && items.every((g) => selected.has(g.id))
                    }
                    onChange={(e) =>
                      setSelected(
                        e.target.checked
                          ? new Set(items.map((g) => g.id))
                          : new Set(),
                      )
                    }
                  />
                </th>
                <th>Date</th>
                <th>Players</th>
                <th>Result</th>
                <th>Opening</th>
                <th>Source</th>
                <th>Tags</th>
                <th>Review</th>
              </tr>
            </thead>
            <tbody>
              {items.map((g) => (
                <tr key={g.id}>
                  <td>
                    <input
                      type="checkbox"
                      aria-label={`Select ${g.white} vs ${g.black}`}
                      checked={selected.has(g.id)}
                      onChange={() => toggle(g.id)}
                    />
                  </td>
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
                  <td>{g.tags.join(", ")}</td>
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
              <button
                disabled={page >= pages}
                onClick={() => setPage(page + 1)}
              >
                Next
              </button>
            </p>
          )}
        </>
      )}
    </section>
  );
}
