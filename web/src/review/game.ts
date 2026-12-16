import { Chess, DEFAULT_POSITION } from "chess.js";

export interface MoveInfo {
  san: string;
  from: string;
  to: string;
}

export type LoadedGame =
  | {
      ok: true;
      headers: Record<string, string>;
      moves: MoveInfo[];
      /** fens[i] is the position after i plies; fens[0] is the start position. */
      fens: string[];
    }
  | { ok: false; error: string };

/** Parse a PGN into every position up front so stepping is a plain array lookup. */
export function loadGame(pgn: string): LoadedGame {
  if (!pgn.trim()) return { ok: false, error: "Paste a PGN first." };
  const chess = new Chess();
  try {
    chess.loadPgn(pgn);
  } catch (e) {
    return {
      ok: false,
      error: e instanceof Error ? e.message : "Could not read that PGN.",
    };
  }
  const history = chess.history({ verbose: true });
  if (history.length === 0)
    return { ok: false, error: "No moves found in that PGN." };
  const headers: Record<string, string> = {};
  for (const [k, v] of Object.entries(chess.getHeaders()))
    if (v) headers[k] = v;
  return {
    ok: true,
    headers,
    moves: history.map((m) => ({ san: m.san, from: m.from, to: m.to })),
    fens: [headers.FEN ?? DEFAULT_POSITION, ...history.map((m) => m.after)],
  };
}
