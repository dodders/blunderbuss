import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { fetchHealth } from "./api";
import { useAuth } from "./auth";
import ReviewScreen from "./review/ReviewScreen";
import Analyze from "./screens/Analyze";
import Login from "./screens/Login";
import Settings from "./screens/Settings";

/** Hash routes keep the app a plain static site on Pages: #/analyze (the default), #/settings, #/local,
 *  and #/register?token=... for invite links. */
function useRoute(): { path: string; params: URLSearchParams } {
  const read = () => {
    const [path, query = ""] = window.location.hash
      .replace(/^#/, "")
      .split("?");
    return { path: path || "/analyze", params: new URLSearchParams(query) };
  };
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => setRoute(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export default function App() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 30_000,
  });
  const auth = useAuth();
  const { path, params } = useRoute();

  let body;
  if (auth.loading) body = <p>Loading…</p>;
  else if (path === "/local") body = <ReviewScreen />;
  else if (!auth.user) {
    body = (
      <Login
        inviteToken={path === "/register" ? params.get("token") : null}
        onSignedIn={auth.signedIn}
      />
    );
  } else if (path === "/settings") body = <Settings />;
  else body = <Analyze />;

  return (
    <>
      {health.isError && (
        <div
          role="alert"
          style={{
            background: "#b91c1c",
            color: "white",
            padding: "0.5rem 1rem",
          }}
        >
          Analysis server offline. Importing and analysing games is paused.
        </div>
      )}
      <main style={{ padding: "1rem", fontFamily: "system-ui, sans-serif" }}>
        <header
          style={{ display: "flex", gap: "1rem", alignItems: "baseline" }}
        >
          <h1 style={{ marginRight: "auto" }}>Blunderbuss</h1>
          {auth.user && (
            <nav style={{ display: "flex", gap: "1rem" }}>
              <a href="#/analyze">Analyse</a>
              <a href="#/settings">Settings</a>
              <a href="#/local">Board</a>
              <button onClick={() => void auth.signOut()}>
                Sign out ({auth.user.email})
              </button>
            </nav>
          )}
        </header>
        {body}
      </main>
    </>
  );
}
