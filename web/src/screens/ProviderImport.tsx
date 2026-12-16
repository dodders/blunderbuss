import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { followJob, importChessCom, importLichess } from "../api";

type Provider = "lichess" | "chesscom";

/** Import recent games by username, or one game by URL, from Lichess or Chess.com. */
export default function ProviderImport({ provider }: { provider: Provider }) {
  const client = useQueryClient();
  const name = provider === "lichess" ? "Lichess" : "Chess.com";
  const [username, setUsername] = useState("");
  const [game, setGame] = useState("");
  const [max, setMax] = useState(20);
  const [status, setStatus] = useState<{
    text: string;
    failed: boolean;
  } | null>(null);

  const run = useMutation({
    mutationFn: () => {
      const u = username.trim();
      const g = game.trim();
      if (provider === "lichess") {
        return importLichess(g ? { game: g } : { username: u, max });
      }
      return importChessCom({ username: u, ...(g ? { game: g } : { max }) });
    },
    onSuccess: ({ job_id }) => {
      setStatus({ text: "Importing…", failed: false });
      followJob(job_id, (s) => {
        if (s.status === "done") {
          setStatus({ text: s.summary ?? "Done", failed: false });
          void client.invalidateQueries({ queryKey: ["games"] });
        } else if (s.status === "failed") {
          setStatus({ text: s.error ?? "Import failed", failed: true });
        }
      });
    },
  });

  // Lichess can import a game from its URL alone; Chess.com needs the player's username too.
  const ready =
    provider === "lichess"
      ? Boolean(game.trim() || username.trim())
      : Boolean(username.trim());

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        run.mutate();
      }}
      style={{ display: "grid", gap: "0.5rem" }}
      aria-label={`${name} import`}
    >
      <h3>{name}</h3>
      <label>
        {name} username
        <input value={username} onChange={(e) => setUsername(e.target.value)} />
      </label>
      <label>
        {name} game URL (optional, imports just that game)
        <input value={game} onChange={(e) => setGame(e.target.value)} />
      </label>
      <label>
        How many recent games
        <input
          type="number"
          min={1}
          max={200}
          value={max}
          onChange={(e) => setMax(Number(e.target.value))}
          disabled={Boolean(game.trim())}
        />
      </label>
      <button type="submit" disabled={!ready || run.isPending}>
        Import from {name}
      </button>
      {run.isError && <div role="alert">{run.error.message}</div>}
      {status && (
        <div role={status.failed ? "alert" : "status"}>{status.text}</div>
      )}
    </form>
  );
}
