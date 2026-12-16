import { describe, expect, it } from "vitest";

import {
  badgeSvg,
  bestMoveSan,
  nextKeyMoment,
  type ReviewMove,
  whiteWinPct,
  evalText,
} from "./review";

describe("whiteWinPct", () => {
  it("is 50 at equality and uses the Lichess curve", () => {
    expect(whiteWinPct({ cp: 0 })).toBe(50);
    expect(whiteWinPct({ cp: 100 })).toBeCloseTo(59.1, 1);
    expect(whiteWinPct({ cp: -100 })).toBeCloseTo(40.9, 1);
  });
  it("maps mate scores to 0 or 100", () => {
    expect(whiteWinPct({ mate: 3 })).toBe(100);
    expect(whiteWinPct({ mate: -2 })).toBe(0);
  });
});

describe("evalText", () => {
  it("shows pawns with a sign, or mate in N", () => {
    expect(evalText({ cp: 123 })).toBe("+1.2");
    expect(evalText({ cp: -50 })).toBe("-0.5");
    expect(evalText({ cp: 0 })).toBe("0.0");
    expect(evalText({ mate: 3 })).toBe("M3");
    expect(evalText({ mate: -2 })).toBe("-M2");
  });
});

describe("nextKeyMoment", () => {
  const key = [5, 12, 20];
  it("finds the next and previous key moment from any ply", () => {
    expect(nextKeyMoment(0, key, 1)).toBe(5);
    expect(nextKeyMoment(5, key, 1)).toBe(12);
    expect(nextKeyMoment(12, key, -1)).toBe(5);
    expect(nextKeyMoment(7, key, -1)).toBe(5);
  });
  it("stays put at the ends", () => {
    expect(nextKeyMoment(20, key, 1)).toBe(20);
    expect(nextKeyMoment(3, key, -1)).toBe(3);
    expect(nextKeyMoment(4, [], 1)).toBe(4);
  });
});

describe("bestMoveSan", () => {
  const move = (over: Partial<ReviewMove>): ReviewMove => ({
    ply: 1,
    san: "e4",
    uci: "e2e4",
    fen_before: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    eval_before: { cp: 0 },
    eval_after: { cp: 0 },
    best_uci: "d2d4",
    best_pv: ["d2d4", "d7d5"],
    threat_pv: [],
    win_loss: 0,
    classification: "good",
    motifs: [],
    explanation: "",
    ...over,
  });
  it("converts the best line to SAN from the position before the move", () => {
    expect(bestMoveSan(move({}))).toEqual(["d4", "d5"]);
  });
  it("is empty when the played move was best or there is no line", () => {
    expect(bestMoveSan(move({ classification: "best" }))).toEqual([]);
    expect(bestMoveSan(move({ best_pv: [] }))).toEqual([]);
  });
  it("is empty for a book move that happens to be the engine's top choice", () => {
    expect(
      bestMoveSan(
        move({ classification: "book", uci: "d2d4", best_uci: "d2d4" }),
      ),
    ).toEqual([]);
  });
  it("stops at an illegal move instead of throwing", () => {
    expect(bestMoveSan(move({ best_pv: ["d2d4", "a1a8"] }))).toEqual(["d4"]);
  });
});

describe("badgeSvg", () => {
  it("has a symbol for every classification", () => {
    for (const c of [
      "brilliant",
      "great",
      "best",
      "excellent",
      "good",
      "book",
      "inaccuracy",
      "mistake",
      "miss",
      "blunder",
      "forced",
    ]) {
      expect(badgeSvg(c)).toContain("<circle");
    }
  });
});
