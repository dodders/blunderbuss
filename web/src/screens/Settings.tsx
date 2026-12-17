import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getSettings, type Preferences, savePreferences } from "../api";

export default function Settings() {
  const client = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: getSettings });
  const save = useMutation({
    mutationFn: (p: Partial<Preferences>) => savePreferences(p),
    onSuccess: (data) => client.setQueryData(["settings"], data),
  });
  if (settings.isPending) return <p>Loading…</p>;
  if (settings.isError) return <div role="alert">{settings.error.message}</div>;
  const p = settings.data.preferences;

  return (
    <section className="stack" style={{ maxWidth: 520 }}>
      <div className="hero">
        <span className="eyebrow">Preferences</span>
        <h2>Settings</h2>
      </div>
      <fieldset>
        <legend>Analysis</legend>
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
    </section>
  );
}
