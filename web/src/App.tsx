import { useQuery } from "@tanstack/react-query";

import { fetchHealth } from "./api";
import ReviewScreen from "./review/ReviewScreen";

export default function App() {
  const health = useQuery({ queryKey: ["health"], queryFn: fetchHealth, refetchInterval: 30_000 });

  return (
    <>
      {health.isError && (
        <div role="alert" style={{ background: "#b91c1c", color: "white", padding: "0.5rem 1rem" }}>
          Analysis server offline. Saved reviews still load; new imports and reviews are paused.
        </div>
      )}
      <main style={{ padding: "1rem", fontFamily: "system-ui, sans-serif" }}>
        <h1>Blunderbuss</h1>
        <ReviewScreen />
      </main>
    </>
  );
}
