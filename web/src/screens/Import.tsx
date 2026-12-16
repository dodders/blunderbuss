import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { importPgn, importPgnFile } from "../api";
import ProviderImport from "./ProviderImport";

export default function Import() {
  const client = useQueryClient();
  const [text, setText] = useState("");
  const done = () => client.invalidateQueries({ queryKey: ["games"] });
  const paste = useMutation({ mutationFn: importPgn, onSuccess: done });
  const upload = useMutation({ mutationFn: importPgnFile, onSuccess: done });
  const result = paste.data ?? upload.data;
  const error = paste.error ?? upload.error;

  return (
    <section style={{ display: "grid", gap: "0.75rem", maxWidth: 560 }}>
      <h2>Import games</h2>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          paste.mutate(text);
        }}
        style={{ display: "grid", gap: "0.5rem" }}
      >
        <label>
          Paste PGN
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={6}
            style={{ display: "block", width: "100%" }}
          />
        </label>
        <button type="submit" disabled={!text.trim() || paste.isPending}>
          Import pasted PGN
        </button>
      </form>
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
      {error && <div role="alert">{error.message}</div>}
      {result && (
        <div role="status">
          {result.summary}.{" "}
          {result.imported.length > 0 && (
            <a href="#/library">Open your library</a>
          )}
        </div>
      )}
      <ProviderImport provider="lichess" />
      <ProviderImport provider="chesscom" />
    </section>
  );
}
