import { useState } from "react";

import { login, register, type User } from "../api";

/** Sign in, or create an account when the page is opened from an invite link (#/register?token=...). */
export default function Login({
  inviteToken,
  onSignedIn,
}: {
  inviteToken: string | null;
  onSignedIn: (user: User) => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onSignedIn(
        inviteToken
          ? await register(inviteToken, email, password)
          : await login(email, password),
      );
      if (inviteToken) window.location.hash = "#/library";
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form
      onSubmit={submit}
      style={{ display: "grid", gap: "0.5rem", maxWidth: 320 }}
    >
      <h2>{inviteToken ? "Create your account" : "Sign in"}</h2>
      <label>
        Email
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoComplete="username"
          required
          style={{ display: "block", width: "100%" }}
        />
      </label>
      <label>
        Password
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete={inviteToken ? "new-password" : "current-password"}
          minLength={inviteToken ? 10 : undefined}
          required
          style={{ display: "block", width: "100%" }}
        />
      </label>
      {error && <div role="alert">{error}</div>}
      <button type="submit" disabled={busy}>
        {inviteToken ? "Create account" : "Sign in"}
      </button>
    </form>
  );
}
