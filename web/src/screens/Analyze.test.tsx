import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("chessground", () => ({
  Chessground: vi.fn(() => ({
    set: vi.fn(),
    destroy: vi.fn(),
    setAutoShapes: vi.fn(),
  })),
}));

import App from "../App";

const USER = {
  id: 1,
  email: "p@example.com",
  role: "player",
  csrf_token: "tok",
};
const json = (status: number, body: unknown) => ({
  ok: status < 400,
  status,
  json: async () => body,
});

const game = (id: string, white: string, black: string) => ({
  source_game_id: id,
  white,
  black,
  white_elo: 1500,
  black_elo: 1480,
  result: "1-0",
  time_control: "300+0",
  opening: "Italian Game",
  played_at: "2026-12-01",
  ply_count: 4,
  pgn: `[White "${white}"]\n[Black "${black}"]\n[Result "1-0"]\n\n1. e4 e5 2. Nf3 Nc6 1-0`,
});

const move = (ply: number, san: string, uci: string) => ({
  ply,
  san,
  uci,
  fen_before: "",
  eval_before: { cp: 20 },
  eval_after: { cp: 20 },
  best_uci: uci,
  best_pv: [uci],
  threat_pv: [],
  win_loss: 0,
  classification: "best",
  motifs: [],
  explanation: "A fine move.",
});
const REVIEW = {
  preset: "quick",
  engine_version: "Stockfish 16",
  accuracy_white: 91,
  accuracy_black: 80,
  key_moments: [],
  moves: [
    move(1, "e4", "e2e4"),
    move(2, "e5", "e7e5"),
    move(3, "Nf3", "g1f3"),
    move(4, "Nc6", "b8c6"),
  ],
};
const sse = (...events: object[]) => ({
  ok: true,
  status: 200,
  body: null,
  text: async () =>
    events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join(""),
});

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
const sent = (calls: { key: string; init?: RequestInit }[], key: string) =>
  JSON.parse(calls.find((c) => c.key === key)!.init!.body as string);

const BASE = {
  "GET /health": json(200, {}),
  "GET /me": json(200, USER),
  "GET /settings": json(200, { preferences: { default_preset: "quick" } }),
};

function open() {
  window.location.hash = "#/analyze";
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

beforeEach(() => {
  window.location.hash = "";
});
afterEach(() => vi.unstubAllGlobals());

describe("Analyze", () => {
  it("lists a Lichess user's games and analyses only the one picked", async () => {
    const calls = stub({
      ...BASE,
      "POST /imports/lichess": json(200, {
        games: [
          game("aaaaaaaa", "gus", "hana"),
          game("bbbbbbbb", "ivy", "gus"),
        ],
        errors: [],
      }),
      "POST /analysis": sse(
        { status: "running", ply: 0, total: 0 },
        { status: "running", ply: 2, total: 5 },
        { status: "done", review: REVIEW },
      ),
    });
    open();
    const form = await screen.findByRole("form", { name: "Lichess import" });
    await userEvent.type(
      within(form).getByLabelText("Lichess username"),
      "gus",
    );
    await userEvent.click(
      within(form).getByRole("button", { name: "Import…" }),
    );

    const picker = await screen.findByRole("form", { name: "Choose a game" });
    expect(sent(calls, "POST /imports/lichess")).toEqual({ username: "gus" });
    const analyseBtn = within(picker).getByRole("button", {
      name: "Analyse selected game",
    });
    expect(analyseBtn).toBeDisabled();
    await userEvent.click(
      within(picker).getByLabelText(/ivy \(1500\) vs gus \(1480\)/),
    );
    await userEvent.click(analyseBtn);

    expect(
      await screen.findByRole("button", { name: "Analyse another game" }),
    ).toBeInTheDocument();
    const body = sent(calls, "POST /analysis");
    expect(body.pgn).toContain('[White "ivy"]');
    expect(body.preset).toBe("quick"); // from the user's settings
    const req = calls.find((c) => c.key === "POST /analysis")!.init!;
    expect((req.headers as Record<string, string>)["X-CSRF-Token"]).toBe("tok");
    expect(screen.getByText("White accuracy").nextSibling).toHaveTextContent(
      "91",
    );
    expect(screen.getByText("Black accuracy").nextSibling).toHaveTextContent(
      "80",
    );
  });

  it("lists a Chess.com user's games the same way", async () => {
    const calls = stub({
      ...BASE,
      "POST /imports/chesscom": json(200, {
        games: [game("1", "hana", "lee")],
        errors: [],
      }),
    });
    open();
    const form = await screen.findByRole("form", { name: "Chess.com import" });
    await userEvent.type(
      within(form).getByLabelText("Chess.com username"),
      "hana",
    );
    await userEvent.click(
      within(form).getByRole("button", { name: "Import…" }),
    );
    expect(
      await screen.findByLabelText(/hana \(1500\) vs lee \(1480\)/),
    ).toBeInTheDocument();
    expect(sent(calls, "POST /imports/chesscom")).toEqual({ username: "hana" });
  });

  it("goes straight to analysis for a pasted single-game PGN", async () => {
    const calls = stub({
      ...BASE,
      "POST /imports/pgn": json(200, {
        games: [game("", "Alice", "Bob")],
        errors: [],
      }),
      "POST /analysis": sse({ status: "done", review: REVIEW }),
    });
    open();
    await userEvent.type(
      await screen.findByLabelText("Paste PGN"),
      "1. e4 e5 *",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Analyse pasted PGN" }),
    );
    await screen.findByRole("button", { name: "Analyse another game" });
    expect(sent(calls, "POST /imports/pgn")).toEqual({ text: "1. e4 e5 *" });
    expect(sent(calls, "POST /analysis").pgn).toContain('[White "Alice"]');
  });

  it("offers a picker for a multi-game PGN", async () => {
    stub({
      ...BASE,
      "POST /imports/pgn": json(200, {
        games: [game("", "A", "B"), game("", "C", "D")],
        errors: [],
      }),
    });
    open();
    await userEvent.type(await screen.findByLabelText("Paste PGN"), "x");
    await userEvent.click(
      screen.getByRole("button", { name: "Analyse pasted PGN" }),
    );
    expect(
      await screen.findByRole("form", { name: "Choose a game" }),
    ).toBeInTheDocument();
  });

  it("shows provider and analysis errors", async () => {
    stub({
      ...BASE,
      "POST /imports/lichess": json(502, { detail: "Lichess user not found" }),
    });
    open();
    const form = await screen.findByRole("form", { name: "Lichess import" });
    await userEvent.type(
      within(form).getByLabelText("Lichess username"),
      "ghost",
    );
    await userEvent.click(
      within(form).getByRole("button", { name: "Import…" }),
    );
    await waitFor(() =>
      expect(within(form).getByRole("alert")).toHaveTextContent(
        "Lichess user not found",
      ),
    );
  });

  it("reports an analysis that fails mid-stream", async () => {
    stub({
      ...BASE,
      "POST /imports/pgn": json(200, {
        games: [game("", "A", "B")],
        errors: [],
      }),
      "POST /analysis": sse({ status: "failed", error: "engine died" }),
    });
    open();
    await userEvent.type(await screen.findByLabelText("Paste PGN"), "x");
    await userEvent.click(
      screen.getByRole("button", { name: "Analyse pasted PGN" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("engine died");
  });
});
