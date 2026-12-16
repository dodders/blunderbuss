import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, vi } from "vitest";

const api = vi.hoisted(() => ({ set: vi.fn(), destroy: vi.fn() }));
vi.mock("chessground", () => ({
  Chessground: vi.fn(() => ({
    set: api.set,
    destroy: api.destroy,
    setAutoShapes: vi.fn(),
  })),
}));

import ReviewScreen from "./ReviewScreen";

const PGN = '[White "Carol"]\n[Black "Dave"]\n\n1. e4 e5 2. Nf3 Nc6 *';

async function loadPgn(text = PGN) {
  const user = userEvent.setup();
  render(<ReviewScreen />);
  await user.click(screen.getByLabelText(/paste pgn/i));
  await user.paste(text);
  await user.click(screen.getByRole("button", { name: /load/i }));
  return user;
}

const lastSet = () => api.set.mock.calls.at(-1)![0];

beforeEach(() => api.set.mockClear());

describe("ReviewScreen", () => {
  it("shows an error for an illegal move and no board", async () => {
    await loadPgn("1. e4 e5 2. Nf3 Nf3 *");
    expect(screen.getByRole("alert")).toHaveTextContent(/nf3/i);
    expect(screen.queryByTestId("board")).not.toBeInTheDocument();
  });

  it("starts at the initial position and steps with the arrow keys", async () => {
    const user = await loadPgn();
    expect(screen.getByText("Carol")).toBeInTheDocument();
    expect(lastSet().fen).toMatch(/^rnbqkbnr\/pppppppp/);

    await user.keyboard("{ArrowRight}");
    expect(lastSet().fen).toMatch(
      /^rnbqkbnr\/pppppppp\/8\/8\/4P3\/8\/PPPP1PPP\/RNBQKBNR b/,
    );
    expect(lastSet().lastMove).toEqual(["e2", "e4"]);
    expect(screen.getByRole("button", { name: "e4" })).toHaveAttribute(
      "aria-current",
      "step",
    );

    await user.keyboard("{ArrowRight}{ArrowRight}");
    expect(lastSet().lastMove).toEqual(["g1", "f3"]);

    await user.keyboard("{ArrowLeft}");
    expect(lastSet().lastMove).toEqual(["e7", "e5"]);
  });

  it("Home/End jump to the ends and the arrows clamp there", async () => {
    const user = await loadPgn();
    await user.keyboard("{End}{ArrowRight}");
    expect(lastSet().lastMove).toEqual(["b8", "c6"]);
    await user.keyboard("{Home}{ArrowLeft}");
    expect(lastSet().lastMove).toBeUndefined();
  });

  it("clicking a move in the list jumps to it", async () => {
    const user = await loadPgn();
    await user.click(screen.getByRole("button", { name: "Nf3" }));
    expect(lastSet().lastMove).toEqual(["g1", "f3"]);
  });

  it("F flips the board", async () => {
    const user = await loadPgn();
    expect(lastSet().orientation).toBe("white");
    await user.keyboard("f");
    expect(lastSet().orientation).toBe("black");
  });

  it("mouse wheel over the board steps", async () => {
    await loadPgn();
    fireEvent.wheel(screen.getByTestId("board"), { deltaY: 100 });
    expect(lastSet().lastMove).toEqual(["e2", "e4"]);
    fireEvent.wheel(screen.getByTestId("board"), { deltaY: -100 });
    expect(lastSet().lastMove).toBeUndefined();
  });

  it("does not hijack keys while typing in the PGN box", async () => {
    const user = userEvent.setup();
    render(<ReviewScreen />);
    const box = screen.getByLabelText(/paste pgn/i);
    await user.click(box);
    await user.keyboard("fe4");
    expect(box).toHaveValue("fe4");
  });

  it("renders the move list in two columns of move pairs", async () => {
    await loadPgn();
    const row = screen.getByRole("row", { name: /1\./ });
    expect(within(row).getByRole("button", { name: "e4" })).toBeInTheDocument();
    expect(within(row).getByRole("button", { name: "e5" })).toBeInTheDocument();
  });
});
