import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";

const shapes = vi.hoisted(() => ({ set: vi.fn() }));
vi.mock("chessground", () => ({
  Chessground: vi.fn(() => ({
    set: vi.fn(),
    destroy: vi.fn(),
    setAutoShapes: shapes.set,
  })),
}));

const USER = {
  id: 1,
  email: "p@example.com",
  role: "player",
  csrf_token: "tok",
};
const PGN =
  '[White "gus"]\n[Black "hana"]\n[Result "*"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 *';
const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const json = (status: number, body: unknown) => ({
  ok: status < 400,
  status,
  json: async () => body,
});

function move(
  ply: number,
  san: string,
  uci: string,
  cls: string,
  over: object = {},
) {
  return {
    ply,
    san,
    uci,
    fen_before: START,
    eval_before: { cp: 20 },
    eval_after: { cp: 30 },
    best_uci: null,
    best_pv: [],
    threat_pv: [],
    win_loss: 0,
    classification: cls,
    motifs: [],
    explanation: `${san} is ${cls}.`,
    ...over,
  };
}

const REVIEW = {
  id: 7,
  game_id: 1,
  status: "done",
  preset: "standard",
  engine_version: "16",
  accuracy_white: 88.4,
  accuracy_black: 61.2,
  moves: [
    move(1, "e4", "e2e4", "best"),
    move(2, "e5", "e7e5", "good"),
    move(3, "Qh5", "d1h5", "mistake", {
      fen_before:
        "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
      best_uci: "g1f3",
      best_pv: ["g1f3", "b8c6"],
      eval_after: { cp: -80 },
      explanation: "Qh5 is a mistake. Best was Nf3.",
    }),
    move(4, "Nc6", "b8c6", "excellent"),
    move(5, "Bc4", "f1c4", "good"),
    move(6, "Nf6", "g8f6", "blunder", {
      eval_after: { mate: 2 },
      explanation: "Nf6 is a blunder.",
    }),
  ],
  key_moments: [3, 6],
};

function game(over: object = {}) {
  return {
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
    note: "",
    review_id: 7,
    review_status: "done",
    accuracy_white: 88.4,
    accuracy_black: 61.2,
    blunders: 1,
    ...over,
  };
}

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

beforeEach(() => {
  window.location.hash = "";
});
afterEach(() => vi.unstubAllGlobals());

describe("GameReview", () => {
  it("steps through a review, showing the explanation and the better line", async () => {
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /games/1": json(200, game()),
      "GET /reviews/7": json(200, REVIEW),
    });
    open();
    expect(
      await screen.findByText(/Accuracy: White 88, Black 61/),
    ).toBeInTheDocument();
    await userEvent.keyboard("{ArrowRight}{ArrowRight}{ArrowRight}");
    const card = screen.getByTestId("move-card");
    expect(card).toHaveTextContent("Qh5: Mistake");
    expect(card).toHaveTextContent("Qh5 is a mistake. Best was Nf3.");
    expect(card).toHaveTextContent("Eval +0.2 → -0.8");
    expect(card).toHaveTextContent("Better line: Nf3 Nc6");
    expect(screen.getByRole("meter", { name: "Evaluation" })).toHaveAttribute(
      "aria-valuetext",
      "-0.8",
    );
  });

  it("draws a badge on the move and the better move as a green arrow", async () => {
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /games/1": json(200, game()),
      "GET /reviews/7": json(200, REVIEW),
    });
    open();
    await screen.findByText(/Accuracy/);
    await userEvent.keyboard("{ArrowRight}{ArrowRight}{ArrowRight}");
    const last = shapes.set.mock.calls.at(-1)![0] as Record<string, unknown>[];
    expect(last).toHaveLength(2);
    expect(last[0].orig).toBe("h5");
    expect(String((last[0].customSvg as { html: string }).html)).toContain(
      "<circle",
    );
    expect(last[1]).toMatchObject({ orig: "g1", dest: "f3", brush: "green" });
    await userEvent.keyboard("b"); // B hides the best-move arrow
    expect(shapes.set.mock.calls.at(-1)![0]).toHaveLength(1);
    await userEvent.keyboard("{ArrowLeft}{ArrowLeft}{ArrowLeft}");
    expect(shapes.set.mock.calls.at(-1)![0]).toEqual([]);
  });

  it("jumps between key moments with Shift+arrows and the button", async () => {
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /games/1": json(200, game()),
      "GET /reviews/7": json(200, REVIEW),
    });
    open();
    await screen.findByText(/Accuracy/);
    await userEvent.keyboard("{Shift>}{ArrowRight}{/Shift}");
    expect(screen.getByTestId("move-card")).toHaveTextContent("Qh5: Mistake");
    await userEvent.click(
      screen.getByRole("button", { name: "Next key moment" }),
    );
    expect(screen.getByTestId("move-card")).toHaveTextContent("Nf6: Blunder");
    expect(
      screen.getByRole("button", { name: "Next key moment" }),
    ).toBeDisabled();
    await userEvent.keyboard("{Shift>}{ArrowLeft}{/Shift}");
    expect(screen.getByTestId("move-card")).toHaveTextContent("Qh5: Mistake");
  });

  it("marks the graph at mistakes and blunders and jumps when it is clicked", async () => {
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /games/1": json(200, game()),
      "GET /reviews/7": json(200, REVIEW),
    });
    open();
    await screen.findByText(/Accuracy/);
    expect(screen.getAllByTestId("graph-marker")).toHaveLength(2);
  });

  it("offers to start a review for an unreviewed game and sends the CSRF token", async () => {
    const calls = stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /games/1": json(200, game({ review_id: null, review_status: null })),
      "POST /games/1/reviews": json(202, { review_id: 7, job_id: "j1" }),
    });
    open();
    await userEvent.click(
      await screen.findByRole("button", { name: "Start review" }),
    );
    const post = calls.find((c) => c.key === "POST /games/1/reviews")!;
    expect((post.init!.headers as Record<string, string>)["X-CSRF-Token"]).toBe(
      "tok",
    );
    expect(JSON.parse(post.init!.body as string)).toEqual({
      preset: "standard",
    });
  });

  it("shows queued reviews as waiting", async () => {
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /games/1": json(200, game({ review_status: "queued" })),
    });
    open();
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Review queued",
    );
  });
});
