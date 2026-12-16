import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import {
  followJob,
  getSettings,
  linkAccount,
  type LinkedAccount,
  type Preferences,
  savePreferences,
  syncAccount,
  unlinkAccount,
} from "../api";

const NAMES = { lichess: "Lichess", chesscom: "Chess.com" } as const;

function Account({
  provider,
  account,
}: {
  provider: "lichess" | "chesscom";
  account: LinkedAccount | null;
}) {
  const client = useQueryClient();
  const [username, setUsername] = useState(account?.username ?? "");
  const [token, setToken] = useState("");
  const [autoSync, setAutoSync] = useState(account?.auto_sync ?? false);
  const [syncMsg, setSyncMsg] = useState<string | null>(null);
  const refresh = () => client.invalidateQueries({ queryKey: ["settings"] });
  const save = useMutation({
    mutationFn: () =>
      linkAccount(provider, {
        username,
        auto_sync: autoSync,
        ...(provider === "lichess" && token ? { api_token: token } : {}),
      }),
    onSuccess: () => {
      setToken("");
      return refresh();
    },
  });
  const unlink = useMutation({
    mutationFn: () => unlinkAccount(provider),
    onSuccess: refresh,
  });
  const sync = useMutation({
    mutationFn: () => syncAccount(provider),
    onSuccess: ({ job_id }) => {
      setSyncMsg("Syncing…");
      followJob(job_id, (s) => {
        if (s.status === "done") {
          setSyncMsg(s.summary ?? "Done");
          void refresh();
          void client.invalidateQueries({ queryKey: ["games"] });
        } else if (s.status === "failed") setSyncMsg(s.error ?? "Sync failed");
      });
    },
  });
  const error = save.error ?? unlink.error ?? sync.error;

  return (
    <fieldset style={{ display: "grid", gap: "0.5rem" }}>
      <legend>{NAMES[provider]}</legend>
      <label>
        {NAMES[provider]} username
        <input value={username} onChange={(e) => setUsername(e.target.value)} />
      </label>
      {provider === "lichess" && (
        <label>
          API token (optional){account?.has_token ? " — a token is saved" : ""}
          <input
            type="password"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            autoComplete="off"
          />
        </label>
      )}
      <label>
        <input
          type="checkbox"
          checked={autoSync}
          onChange={(e) => setAutoSync(e.target.checked)}
        />{" "}
        Sync every night
      </label>
      <div style={{ display: "flex", gap: "0.5rem" }}>
        <button onClick={() => save.mutate()} disabled={!username.trim()}>
          {account ? "Save" : "Link account"}
        </button>
        {account && (
          <>
            <button onClick={() => sync.mutate()}>Sync now</button>
            <button onClick={() => unlink.mutate()}>Unlink</button>
          </>
        )}
      </div>
      {account?.last_synced_at && (
        <small>Last synced {account.last_synced_at}</small>
      )}
      {syncMsg && <div role="status">{syncMsg}</div>}
      {error && <div role="alert">{error.message}</div>}
    </fieldset>
  );
}

export default function Settings() {
  const client = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: getSettings });
  const save = useMutation({
    mutationFn: (p: Partial<Preferences>) => savePreferences(p),
    onSuccess: (data) => client.setQueryData(["settings"], data),
  });
  if (settings.isPending) return <p>Loading…</p>;
  if (settings.isError) return <div role="alert">{settings.error.message}</div>;
  const { preferences: p, accounts } = settings.data;

  return (
    <section style={{ display: "grid", gap: "1rem", maxWidth: 480 }}>
      <h2>Settings</h2>
      <fieldset style={{ display: "grid", gap: "0.5rem" }}>
        <legend>Reviews</legend>
        <label>
          Default analysis preset
          <select
            value={p.default_preset}
            onChange={(e) =>
              save.mutate({
                default_preset: e.target.value as Preferences["default_preset"],
              })
            }
          >
            <option value="quick">Quick (depth 14)</option>
            <option value="standard">Standard (depth 18)</option>
            <option value="deep">Deep (depth 22)</option>
          </select>
        </label>
        <label>
          Review imported games
          <select
            value={p.auto_review}
            onChange={(e) =>
              save.mutate({
                auto_review: e.target.value as Preferences["auto_review"],
              })
            }
          >
            <option value="off">Never automatically</option>
            <option value="new">New games only</option>
          </select>
        </label>
        <label>
          <input
            type="checkbox"
            checked={p.show_arrows}
            onChange={(e) => save.mutate({ show_arrows: e.target.checked })}
          />{" "}
          Show the best-move arrow
        </label>
        <label>
          <input
            type="checkbox"
            checked={p.show_badges}
            onChange={(e) => save.mutate({ show_badges: e.target.checked })}
          />{" "}
          Show classification badges
        </label>
      </fieldset>
      {save.isError && <div role="alert">{save.error.message}</div>}
      <Account
        key={`l-${accounts.lichess?.username}`}
        provider="lichess"
        account={accounts.lichess}
      />
      <Account
        key={`c-${accounts.chesscom?.username}`}
        provider="chesscom"
        account={accounts.chesscom}
      />
    </section>
  );
}
