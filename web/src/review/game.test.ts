import { loadGame } from "./game";

const ANNOTATED = `[White "Carol"]
[Black "Dave"]
[Result "*"]

1. e4 { [%clk 0:10:00] } e5 2. Nf3 ( 2. Bc4 Nf6 ) 2... Nc6 3. Bb5 *`;

const CUSTOM = `[SetUp "1"]
[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]

1. e4 Kd6 2. Kd2 *`;

describe("loadGame", () => {
  it("lists every position and the move leading to it", () => {
    const g = loadGame(ANNOTATED);
    expect(g.ok).toBe(true);
    if (!g.ok) return;
    expect(g.moves.map((m) => m.san)).toEqual([
      "e4",
      "e5",
      "Nf3",
      "Nc6",
      "Bb5",
    ]);
    expect(g.fens).toHaveLength(6); // start + one per ply
    expect(g.fens[0]).toMatch(
      /^rnbqkbnr\/pppppppp\/8\/8\/8\/8\/PPPPPPPP\/RNBQKBNR w KQkq/,
    );
    expect(g.moves[0]).toMatchObject({ from: "e2", to: "e4" });
    expect(g.headers.White).toBe("Carol");
  });

  it("supports a custom start position", () => {
    const g = loadGame(CUSTOM);
    if (!g.ok) throw new Error(g.error);
    expect(g.fens[0]).toBe("8/8/8/4k3/8/8/4P3/4K3 w - - 0 1");
    expect(g.moves.map((m) => m.san)).toEqual(["e4", "Kd6", "Kd2"]);
  });

  it("reports an illegal move instead of throwing", () => {
    const g = loadGame("1. e4 e5 2. Nf3 Nf3 *");
    expect(g.ok).toBe(false);
    if (!g.ok) expect(g.error).toMatch(/nf3/i);
  });

  it("rejects empty input", () => {
    const g = loadGame("   ");
    expect(g.ok).toBe(false);
  });

  it("marks castling and promotion squares with from/to", () => {
    const g = loadGame("1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. O-O *");
    if (!g.ok) throw new Error(g.error);
    expect(g.moves[6]).toMatchObject({ san: "O-O", from: "e1", to: "g1" });
  });
});
