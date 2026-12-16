import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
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
const PGN = '[White "gus"]\n[Black "hana"]\n[Result "*"]\n\n1. e4 e5 *';
const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const json = (status: number, body: unknown) => ({
  ok: status < 400,
  status,
  json: async () => body,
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
  moves: [
    {
      ply: 1,
      san: "e4",
      uci: "e2e4",
      fen_before: START,
      eval_before: { cp: 0 },
      eval_after: { cp: 20 },
      best_uci: null,
      best_pv: [],
      threat_pv: [],
      win_loss: 0,
      classification: "best",
      motifs: [],
      explanation: "e4 is the best move.",
    },
  ],
};
const PREFS = {
  default_preset: "standard",
  auto_review: "off",
  board_theme: "brown",
  piece_set: "cburnett",
  sound: true,
  show_arrows: true,
  show_badges: true,
};
const SETTINGS = {
  preferences: PREFS,
  accounts: { lichess: null, chesscom: null },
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

function open(hash: string) {
  window.location.hash = hash;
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
  shapes.set.mockClear();
});
afterEach(() => vi.unstubAllGlobals());

describe("Settings", () => {
  it("saves a changed preference", async () => {
    const calls = stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /settings": json(200, SETTINGS),
      "PUT /settings": json(200, {
        ...SETTINGS,
        preferences: { ...PREFS, default_preset: "deep" },
      }),
    });
    open("#/settings");
    await userEvent.selectOptions(
      await screen.findByLabelText("Default analysis preset"),
      "deep",
    );
    expect(body(calls, "PUT /settings")).toEqual({
      preferences: { default_preset: "deep" },
    });
    expect(
      await screen.findByDisplayValue("Deep (depth 22)"),
    ).toBeInTheDocument();
  });

  it("links a Lichess account with a token and never shows the token back", async () => {
    const linked = {
      provider: "lichess",
      username: "gus",
      has_token: true,
      auto_sync: true,
      last_synced_at: null,
    };
    const calls = stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /settings": json(200, SETTINGS),
      "PUT /settings/accounts/lichess": json(200, linked),
    });
    open("#/settings");
    const box = (
      await screen.findByText("Lichess", { selector: "legend" })
    ).closest("fieldset")!;
    await userEvent.type(within(box).getByLabelText("Lichess username"), "gus");
    await userEvent.type(within(box).getByLabelText(/API token/), "lip_secret");
    await userEvent.click(within(box).getByLabelText(/Sync every night/));
    await userEvent.click(
      within(box).getByRole("button", { name: "Link account" }),
    );
    expect(body(calls, "PUT /settings/accounts/lichess")).toEqual({
      username: "gus",
      auto_sync: true,
      api_token: "lip_secret",
    });
    // The token field is cleared once saved.
    expect(within(box).getByLabelText(/API token/)).toHaveValue("");
  });

  it("shows a linked account with sync and unlink buttons", async () => {
    const linked = {
      provider: "chesscom",
      username: "hana",
      has_token: false,
      auto_sync: false,
      last_synced_at: null,
    };
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /settings": json(200, {
        ...SETTINGS,
        accounts: { lichess: null, chesscom: linked },
      }),
    });
    open("#/settings");
    const box = (
      await screen.findByText("Chess.com", { selector: "legend" })
    ).closest("fieldset")!;
    expect(within(box).getByDisplayValue("hana")).toBeInTheDocument();
    expect(
      within(box).getByRole("button", { name: "Sync now" }),
    ).toBeInTheDocument();
    expect(
      within(box).getByRole("button", { name: "Unlink" }),
    ).toBeInTheDocument();
  });
});

describe("Sharing", () => {
  const game = {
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
    accuracy_white: 90,
    accuracy_black: 80,
    blunders: 0,
  };

  it("creates and revokes a share link", async () => {
    const calls = stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /settings": json(200, SETTINGS),
      "GET /games/1": json(200, game),
      "GET /reviews/7": json(200, REVIEW),
      "POST /games/1/share": json(201, { token: "abc", path: "/shared/abc" }),
      "DELETE /games/1/share": json(204, null),
    });
    open("#/game/1");
    await userEvent.click(
      await screen.findByRole("button", { name: "Share this review" }),
    );
    expect(
      ((await screen.findByLabelText(/Share link/)) as HTMLInputElement).value,
    ).toMatch(/#\/shared\/abc$/);
    expect(calls.some((c) => c.key === "POST /games/1/share")).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Stop sharing" }));
    expect(
      await screen.findByRole("button", { name: "Share this review" }),
    ).toBeInTheDocument();
  });

  it("opens a shared review without an account", async () => {
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(401, { detail: "no" }),
      "GET /shared/abc": json(200, {
        game: { white: "gus", black: "hana", pgn: PGN },
        review: REVIEW,
      }),
    });
    open("#/shared/abc");
    expect(await screen.findByText("gus vs hana")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Share this review" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Email")).not.toBeInTheDocument();
  });

  it("says so when a share link is invalid", async () => {
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(401, {}),
      "GET /shared/nope": json(404, { detail: "This link is not valid" }),
    });
    open("#/shared/nope");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /not valid or was revoked/,
    );
  });

  it("honours the badge and arrow preferences", async () => {
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /settings": json(200, {
        ...SETTINGS,
        preferences: { ...PREFS, show_badges: false },
      }),
      "GET /games/1": json(200, game),
      "GET /reviews/7": json(200, REVIEW),
    });
    open("#/game/1");
    await screen.findByText(/Accuracy/);
    await userEvent.keyboard("{ArrowRight}");
    expect(shapes.set.mock.calls.at(-1)![0]).toEqual([]);
  });
});
