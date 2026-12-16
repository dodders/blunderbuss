import { Chess } from "chess.js";

export type Eval = { cp: number } | { mate: number };

export interface ReviewMove {
  ply: number;
  san: string;
  uci: string;
  fen_before: string;
  eval_before: Eval;
  eval_after: Eval;
  best_uci: string | null;
  best_pv: string[];
  threat_pv: string[];
  win_loss: number;
  classification: string;
  motifs: {
    kind: string;
    ply: number;
    squares: string[];
    detail: number | null;
  }[];
  explanation: string;
}

export interface Review {
  id: number;
  game_id: number;
  status: string;
  preset: string;
  engine_version: string | null;
  accuracy_white: number | null;
  accuracy_black: number | null;
  moves: ReviewMove[];
  key_moments: number[];
}

/** Colour and symbol per classification, as on the board badge and in the move list. */
export const LABELS: Record<
  string,
  { color: string; symbol: string; title: string }
> = {
  brilliant: { color: "#1baca6", symbol: "!!", title: "Brilliant" },
  great: { color: "#5c8bb0", symbol: "!", title: "Great" },
  best: { color: "#81b64c", symbol: "★", title: "Best" },
  excellent: { color: "#81b64c", symbol: "✓", title: "Excellent" },
  good: { color: "#95b776", symbol: "✓", title: "Good" },
  book: { color: "#a88865", symbol: "B", title: "Book" },
  inaccuracy: { color: "#f7c631", symbol: "?!", title: "Inaccuracy" },
  mistake: { color: "#e58f2a", symbol: "?", title: "Mistake" },
  miss: { color: "#ff7769", symbol: "✗", title: "Miss" },
  blunder: { color: "#ca3431", symbol: "??", title: "Blunder" },
  forced: { color: "#96af8b", symbol: "□", title: "Forced" },
};

/** White's winning chances in percent (the Lichess model); mate maps to 0 or 100. */
export function whiteWinPct(e: Eval): number {
  if ("mate" in e) return e.mate > 0 ? 100 : 0;
  return 50 + 50 * (2 / (1 + Math.exp(-0.00368208 * e.cp)) - 1);
}

export function evalText(e: Eval): string {
  if ("mate" in e) return e.mate > 0 ? `M${e.mate}` : `-M${Math.abs(e.mate)}`;
  const pawns = (e.cp / 100).toFixed(1);
  return e.cp > 0 ? `+${pawns}` : pawns === "-0.0" ? "0.0" : pawns;
}

/** The next (direction 1) or previous (-1) key-moment ply from `ply`; `ply` itself if none. */
export function nextKeyMoment(
  ply: number,
  keyMoments: number[],
  direction: 1 | -1,
): number {
  const sorted = [...keyMoments].sort((a, b) => a - b);
  const found =
    direction === 1
      ? sorted.find((k) => k > ply)
      : sorted.reverse().find((k) => k < ply);
  return found ?? ply;
}

/** A line of UCI moves played out from `fen` as SAN; stops at an illegal move, never throws. */
export function uciLineToSan(fen: string, moves: string[]): string[] {
  const chess = new Chess(fen);
  const out: string[] = [];
  for (const uci of moves) {
    try {
      out.push(
        chess.move({
          from: uci.slice(0, 2),
          to: uci.slice(2, 4),
          promotion: uci[4],
        }).san,
      );
    } catch {
      break;
    }
  }
  return out;
}

/** The engine's better line as SAN, empty when the played move was the engine's choice. */
export function bestMoveSan(m: ReviewMove): string[] {
  if (
    m.classification === "best" ||
    m.best_uci === m.uci ||
    m.best_pv.length === 0
  )
    return [];
  return uciLineToSan(m.fen_before, m.best_pv);
}

/** A badge drawn in the top-right corner of a 100x100 square (chessground `customSvg`). */
export function badgeSvg(classification: string): string {
  const l = LABELS[classification] ?? LABELS.good;
  return (
    `<circle cx="80" cy="20" r="19" fill="${l.color}" stroke="white" stroke-width="3"/>` +
    `<text x="80" y="28" text-anchor="middle" font-size="22" font-weight="700" fill="white" ` +
    `font-family="system-ui, sans-serif">${l.symbol}</text>`
  );
}
