import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";

vi.mock("chessground", () => ({
  Chessground: vi.fn(() => ({
    set: vi.fn(),
    destroy: vi.fn(),
    setAutoShapes: vi.fn(),
  })),
}));

const USER = {
  id: 1,
  email: "p@example.com",
  role: "player",
  csrf_token: "tok",
};
const PGN = '[White "gus"]\n[Black "hana"]\n[Result "*"]\n\n1. e4 e5 *';
const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const json = (status: number, body: unknown) => ({
  ok: status < 400,
  status,
  json: async () => body,
});
const mv = (ply: number, san: string, uci: string) => ({
  ply,
  san,
  uci,
  fen_before: START,
  eval_before: { cp: 0 },
  eval_after: { cp: 10 },
  best_uci: null,
  best_pv: [],
  threat_pv: [],
  win_loss: 0,
  classification: "best",
  motifs: [],
  explanation: "",
});
const REVIEW = {
  id: 7,
  game_id: 1,
  status: "done",
  preset: "standard",
  engine_version: "16",
  accuracy_white: 90,
  accuracy_black: 80,
  key_moments: [],
  moves: [mv(1, "e4", "e2e4"), mv(2, "e5", "e7e5")],
};
const GAME = {
  id: 1,
  source: "pgn",
  white: "gus",
  black: "hana",
  white_elo: null,
  black_elo: null,
  result: "*",
  time_control: null,
  eco: null,
  opening: null,
  played_at: null,
  tags: [],
  pgn: PGN,
  note: "Revisit the opening",
  review_id: 7,
  review_status: "done",
  accuracy_white: 90,
  accuracy_black: 80,
  blunders: 0,
};

function stub(routes: Record<string, unknown>) {
  const calls: { key: string; init?: RequestInit }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const key = `${init?.method ?? "GET"} ${url.replace(/^.*\/api\/v1/, "")}`;
      calls.push({ key, init });
      return routes[key] ?? json(404, { detail: "not stubbed" });
    }),
  );
  return calls;
}
const body = (calls: { key: string; init?: RequestInit }[], key: string) =>
  JSON.parse(calls.find((c) => c.key === key)!.init!.body as string);

function open() {
  window.location.hash = "#/game/1";
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <App />
    </QueryClientProvider>,
  );
}
const base = {
  "GET /health": json(200, {}),
  "GET /me": json(200, USER),
  "GET /settings": json(404, {}),
  "GET /games/1": json(200, GAME),
  "GET /reviews/7": json(200, REVIEW),
};

beforeEach(() => {
  window.location.hash = "";
});
afterEach(() => vi.unstubAllGlobals());

describe("notes", () => {
  it("shows and saves the note for the current move", async () => {
    const calls = stub({
      ...base,
      "GET /games/1/notes": json(200, { "2": "Why not Nf6?" }),
      "PUT /games/1/notes/1": json(200, { text: "Main line" }),
    });
    open();
    await screen.findByText(/Accuracy/);
    expect(
      screen.queryByLabelText(/Your note on move/),
    ).not.toBeInTheDocument(); // no move selected
    await userEvent.keyboard("{ArrowRight}");
    const box = await screen.findByLabelText("Your note on move 1");
    expect(box).toHaveValue("");
    await userEvent.type(box, "Main line");
    await userEvent.click(
      screen.getByRole("button", { name: "Save move note" }),
    );
    expect(body(calls, "PUT /games/1/notes/1")).toEqual({ text: "Main line" });
    // typing in the box does not step the board
    expect(screen.getByTestId("move-card")).toHaveTextContent("e4");
    await userEvent.keyboard("{Escape}");
  });

  it("loads an existing note for another move", async () => {
    stub({ ...base, "GET /games/1/notes": json(200, { "2": "Why not Nf6?" }) });
    open();
    await screen.findByText(/Accuracy/);
    await userEvent.keyboard("{ArrowRight}{ArrowRight}");
    expect(await screen.findByDisplayValue("Why not Nf6?")).toBeInTheDocument();
  });

  it("saves the note on the whole game", async () => {
    const calls = stub({
      ...base,
      "GET /games/1/notes": json(200, {}),
      "PATCH /games/1": json(200, { ...GAME, note: "Revisit the castling" }),
    });
    open();
    const box = await screen.findByLabelText("Note on this game");
    expect(box).toHaveValue("Revisit the opening");
    await userEvent.clear(box);
    await userEvent.type(box, "Revisit the castling");
    await userEvent.click(
      screen.getByRole("button", { name: "Save game note" }),
    );
    expect(body(calls, "PATCH /games/1")).toEqual({
      note: "Revisit the castling",
    });
  });
});
