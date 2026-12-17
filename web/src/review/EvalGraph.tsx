import { LABELS, type ReviewMove, whiteWinPct } from "./review";

const W = 600;
const H = 80;
const MARKED = new Set(["blunder", "mistake", "miss"]);

/** White's winning chances after each ply; clicking a point jumps to that move. */
export default function EvalGraph({
  moves,
  ply,
  onSelect,
}: {
  moves: ReviewMove[];
  ply: number;
  onSelect: (ply: number) => void;
}) {
  const n = moves.length;
  const x = (p: number) => (n === 0 ? 0 : (p / n) * W);
  const y = (pct: number) => H - (pct / 100) * H;
  const points = [
    { ply: 0, pct: whiteWinPct(moves[0]?.eval_before ?? { cp: 0 }) },
    ...moves.map((m) => ({ ply: m.ply, pct: whiteWinPct(m.eval_after) })),
  ];
  return (
    <svg
      role="img"
      aria-label="Evaluation graph"
      viewBox={`0 0 ${W} ${H}`}
      preserveAspectRatio="none"
      style={{ background: "#1b2330" }}
      onClick={(e) => {
        const box = e.currentTarget.getBoundingClientRect();
        const p = Math.round(((e.clientX - box.left) / box.width) * n);
        onSelect(Math.min(Math.max(p, 0), n));
      }}
    >
      <polygon
        fill="#e8edf5"
        fillOpacity={0.92}
        points={`0,${H} ${points.map((p) => `${x(p.ply)},${y(p.pct)}`).join(" ")} ${W},${H}`}
      />
      <line
        x1={0}
        x2={W}
        y1={H / 2}
        y2={H / 2}
        stroke="#5b6b85"
        strokeDasharray="3 3"
      />
      {moves
        .filter((m) => MARKED.has(m.classification))
        .map((m) => (
          <circle
            key={m.ply}
            data-testid="graph-marker"
            cx={x(m.ply)}
            cy={y(whiteWinPct(m.eval_after))}
            r={4.5}
            stroke="#0d1117"
            strokeWidth={1.5}
            fill={LABELS[m.classification].color}
          />
        ))}
      <line
        x1={x(ply)}
        x2={x(ply)}
        y1={0}
        y2={H}
        stroke="#34d399"
        strokeWidth={2}
      />
    </svg>
  );
}
