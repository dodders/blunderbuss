import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { getNotes, saveGameNote, saveNote } from "../api";

/** The note for one move. Saving an empty note deletes it. */
export function MoveNote({ gameId, ply }: { gameId: number; ply: number }) {
  const client = useQueryClient();
  const notes = useQuery({
    queryKey: ["notes", gameId],
    queryFn: () => getNotes(gameId),
  });
  const saved = notes.data?.[String(ply)] ?? "";
  // `key` on the editor resets its text when the move or the stored note changes.
  return (
    <NoteEditor
      key={`${ply}:${saved}`}
      label={`Your note on move ${ply}`}
      button="Save move note"
      initial={saved}
      loading={notes.isPending}
      save={(text) => saveNote(gameId, ply, text)}
      onSaved={() => client.invalidateQueries({ queryKey: ["notes", gameId] })}
    />
  );
}

/** A free-text note about the whole game. */
export function GameNote({
  gameId,
  initial,
}: {
  gameId: number;
  initial: string;
}) {
  const client = useQueryClient();
  return (
    <NoteEditor
      label="Note on this game"
      button="Save game note"
      initial={initial}
      save={(text) => saveGameNote(gameId, text)}
      onSaved={() => client.invalidateQueries({ queryKey: ["game", gameId] })}
    />
  );
}

function NoteEditor({
  label,
  button,
  initial,
  loading = false,
  save,
  onSaved,
}: {
  label: string;
  button: string;
  initial: string;
  loading?: boolean;
  save: (text: string) => Promise<unknown>;
  onSaved: () => unknown;
}) {
  const [text, setText] = useState(initial);
  const mutation = useMutation({ mutationFn: save, onSuccess: onSaved });
  return (
    <div style={{ display: "grid", gap: "0.25rem" }}>
      <label>
        {label}
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={3}
          maxLength={2000}
          disabled={loading}
          style={{ display: "block", width: "100%" }}
        />
      </label>
      <button
        onClick={() => mutation.mutate(text)}
        disabled={mutation.isPending || text === initial}
      >
        {button}
      </button>
      {mutation.isError && <div role="alert">{mutation.error.message}</div>}
    </div>
  );
}
