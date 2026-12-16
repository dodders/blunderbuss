import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { createShare, revokeShare } from "../api";

export default function ShareControls({ gameId }: { gameId: number }) {
  const [url, setUrl] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: () => createShare(gameId),
    onSuccess: ({ token }) =>
      setUrl(
        `${window.location.origin}${window.location.pathname}#/shared/${token}`,
      ),
  });
  const revoke = useMutation({
    mutationFn: () => revokeShare(gameId),
    onSuccess: () => setUrl(null),
  });
  return (
    <div>
      {url ? (
        <>
          <label>
            Share link{" "}
            <input
              readOnly
              value={url}
              size={48}
              onFocus={(e) => e.currentTarget.select()}
            />
          </label>{" "}
          <button onClick={() => revoke.mutate()}>Stop sharing</button>
        </>
      ) : (
        <button onClick={() => create.mutate()}>Share this review</button>
      )}
      {(create.isError || revoke.isError) && (
        <div role="alert">{(create.error ?? revoke.error)?.message}</div>
      )}
    </div>
  );
}
