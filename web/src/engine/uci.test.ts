import { describe, expect, it } from "vitest";

import { BrowserEngine, engineUrl, type EngineWorker } from "./engine";
import { parseInfo } from "./uci";

describe("parseInfo", () => {
  const line =
    "info depth 18 seldepth 25 multipv 2 score cp 34 nodes 1000 nps 5 pv e2e4 e7e5 g1f3";
  it("reads depth, rank, score and the line", () => {
    expect(parseInfo(line, true)).toEqual({
      multipv: 2,
      depth: 18,
      score: { cp: 34 },
      pv: ["e2e4", "e7e5", "g1f3"],
    });
  });
  it("flips the score to White's point of view when Black is to move", () => {
    expect(parseInfo(line, false)?.score).toEqual({ cp: -34 });
    expect(
      parseInfo("info depth 5 score mate 2 pv d8h4", false)?.score,
    ).toEqual({ mate: -2 });
  });
  it("defaults to the first line when multipv is absent", () => {
    expect(parseInfo("info depth 3 score cp 10 pv e2e4", true)?.multipv).toBe(
      1,
    );
  });
  it("ignores lines that are not a settled evaluation", () => {
    expect(
      parseInfo("info depth 4 currmove e2e4 currmovenumber 1", true),
    ).toBeNull();
    expect(
      parseInfo("info string NNUE evaluation using nn.bin", true),
    ).toBeNull();
    expect(
      parseInfo("info depth 9 score cp 50 lowerbound pv e2e4", true),
    ).toBeNull();
    expect(parseInfo("bestmove e2e4", true)).toBeNull();
  });
});

describe("engineUrl", () => {
  it("picks the threaded build only when cross-origin isolated", () => {
    expect(engineUrl(true, "/")).toBe("/engine/stockfish-19-lite.js");
    expect(engineUrl(false, "/")).toBe("/engine/stockfish-19-lite-single.js");
  });
});

/** A scripted engine: answers the handshake, then lets the test emit search output. */
function fakeWorker() {
  const sent: string[] = [];
  const w: EngineWorker & { emit: (line: string) => void } = {
    onmessage: null,
    postMessage(m) {
      sent.push(m);
      if (m === "uci") queueMicrotask(() => w.emit("uciok"));
      if (m === "isready") queueMicrotask(() => w.emit("readyok"));
    },
    terminate() {
      sent.push("terminated");
    },
    emit(line) {
      w.onmessage?.({ data: line });
    },
  };
  return { w, sent };
}
const tick = () => new Promise((r) => setTimeout(r, 0));

describe("BrowserEngine", () => {
  it("sets MultiPV 3, searches the position and reports lines in rank order", async () => {
    const { w, sent } = fakeWorker();
    const engine = new BrowserEngine("/engine/x.js", () => w);
    const seen: number[][] = [];
    await engine.analyse(
      "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
      (l) => seen.push(l.map((x) => x.multipv)),
    );
    expect(sent).toContain("setoption name MultiPV value 3");
    expect(sent.slice(-2)).toEqual([
      "position fen rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
      "go infinite",
    ]);
    w.emit("info depth 10 multipv 2 score cp 20 pv d2d4");
    w.emit("info depth 10 multipv 1 score cp 30 pv e2e4");
    expect(seen.at(-1)).toEqual([1, 2]);
  });

  it("stops the old search and waits for its bestmove before starting the next", async () => {
    const { w, sent } = fakeWorker();
    const engine = new BrowserEngine("/e.js", () => w);
    const got: string[] = [];
    await engine.analyse("8/8/8/8/8/8/8/K1k5 w - - 0 1", () =>
      got.push("first"),
    );
    await engine.analyse("8/8/8/8/8/8/8/K1k5 b - - 0 1", () =>
      got.push("second"),
    );
    expect(sent.at(-1)).toBe("stop");
    w.emit("info depth 3 score cp 1 pv a1a2"); // stale output from the first search is dropped
    expect(got).toEqual([]);
    w.emit("bestmove a1a2");
    await tick();
    expect(sent.slice(-2)).toEqual([
      "position fen 8/8/8/8/8/8/8/K1k5 b - - 0 1",
      "go infinite",
    ]);
    w.emit("info depth 3 score cp 25 pv c1c2");
    expect(got).toEqual(["second"]);
  });

  it("stop and dispose end the search and the worker", async () => {
    const { w, sent } = fakeWorker();
    const engine = new BrowserEngine("/e.js", () => w);
    await engine.analyse("8/8/8/8/8/8/8/K1k5 w - - 0 1", () => undefined);
    engine.dispose();
    expect(sent.slice(-2)).toEqual(["stop", "terminated"]);
  });
});
