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
      if (inviteToken) window.location.hash = "#/analyze";
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth">
      <div className="hero">
        <span className="eyebrow">Self-hosted game review</span>
        <h2>{inviteToken ? "Create your account" : "Sign in"}</h2>
        <p className="lede">
          Find the moments that decided your game. Stockfish on your own server,
          nothing stored.
        </p>
      </div>
      <form onSubmit={submit} className="card">
        <label>
          Email
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="username"
            required
          />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={inviteToken ? "new-password" : "current-password"}
            required
          />
        </label>
        {error && <div role="alert">{error}</div>}
        <button type="submit" disabled={busy}>
          {inviteToken ? "Create account" : "Sign in"}
        </button>
      </form>
    </div>
  );
}
