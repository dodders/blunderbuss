import type { Eval } from "../review/review";

export interface EngineLine {
  multipv: number;
  depth: number;
  /** White's point of view, like the stored review evaluations. */
  score: Eval;
  pv: string[];
}

/** Parse one UCI `info` line into a ranked line; null for anything else (currmove, string, ...).
 *  UCI scores are from the side to move, so `whiteToMove` flips them to White's point of view. */
export function parseInfo(
  line: string,
  whiteToMove: boolean,
): EngineLine | null {
  if (!line.startsWith("info ") || !line.includes(" pv ")) return null;
  const depth = /\bdepth (\d+)/.exec(line);
  const score = /\bscore (cp|mate) (-?\d+)/.exec(line);
  if (!depth || !score) return null;
  if (/\b(lowerbound|upperbound)\b/.test(line)) return null; // not a settled score yet
  const multipv = /\bmultipv (\d+)/.exec(line);
  const sign = whiteToMove ? 1 : -1;
  const n = Number(score[2]) * sign;
  return {
    multipv: multipv ? Number(multipv[1]) : 1,
    depth: Number(depth[1]),
    score: score[1] === "cp" ? { cp: n } : { mate: n },
    pv: line
      .slice(line.indexOf(" pv ") + 4)
      .trim()
      .split(/\s+/),
  };
}
