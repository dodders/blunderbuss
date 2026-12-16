import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { EngineLine } from "../engine/uci";
import AnalysisPanel from "./AnalysisPanel";

const engine = vi.hoisted(() => ({
  analyse: vi.fn(async () => undefined) as unknown as ReturnType<typeof vi.fn>,
  stop: vi.fn(),
}));
vi.mock("../engine/shared", () => ({ getEngine: () => engine }));

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const line = (multipv: number, cp: number, pv: string[]): EngineLine => ({
  multipv,
  depth: 16,
  score: { cp },
  pv,
});

beforeEach(() => {
  engine.analyse.mockClear();
  engine.stop.mockClear();
});

describe("AnalysisPanel", () => {
  it("does not start the engine until asked", () => {
    render(<AnalysisPanel fen={START} />);
    expect(engine.analyse).not.toHaveBeenCalled();
  });

  it("shows the engine's lines in SAN as they arrive, best first", async () => {
    render(<AnalysisPanel fen={START} />);
    await userEvent.click(screen.getByLabelText("Analyse this position"));
    expect(engine.analyse).toHaveBeenCalledWith(START, expect.any(Function));
    expect(screen.getByText("Thinking…")).toBeInTheDocument();
    const push = engine.analyse.mock.calls[0][1] as (l: EngineLine[]) => void;
    const { act } = await import("@testing-library/react");
    act(() =>
      push([
        line(1, 31, ["e2e4", "e7e5", "g1f3"]),
        line(2, 20, ["d2d4", "d7d5"]),
        line(3, -5, ["a2a3"]),
      ]),
    );
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(items[0]).toHaveTextContent("+0.3 d16 e4 e5 Nf3");
    expect(items[1]).toHaveTextContent("+0.2 d16 d4 d5");
    expect(items[2]).toHaveTextContent("-0.1 d16 a3");
  });

  it("re-analyses when the position changes and stops when switched off", async () => {
    const { rerender } = render(<AnalysisPanel fen={START} />);
    await userEvent.click(screen.getByLabelText("Analyse this position"));
    const next = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";
    rerender(<AnalysisPanel fen={next} />);
    expect(engine.analyse).toHaveBeenLastCalledWith(next, expect.any(Function));
    await userEvent.click(screen.getByLabelText("Analyse this position"));
    expect(engine.stop).toHaveBeenCalled();
    expect(
      screen.queryByRole("list", { name: "Engine lines" }),
    ).not.toBeInTheDocument();
  });
});
