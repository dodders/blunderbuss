import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, vi } from "vitest";

import App from "./App";

function renderApp() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
}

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

/** Routes fetch by "METHOD /path" so each test only states what differs. */
function stubApi(routes: Record<string, unknown | (() => unknown)>) {
  const calls: { key: string; init?: RequestInit }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const key = `${init?.method ?? "GET"} ${url.replace(/^.*\/api\/v1/, "")}`;
      calls.push({ key, init });
      const hit = routes[key];
      if (hit === undefined) return json(404, { detail: "not stubbed" });
      return typeof hit === "function" ? (hit as () => unknown)() : hit;
    }),
  );
  return calls;
}

beforeEach(() => {
  window.location.hash = "";
});
afterEach(() => vi.unstubAllGlobals());

describe("App", () => {
  it("shows no banner when the API is healthy", async () => {
    stubApi({
      "GET /health": json(200, {}),
      "GET /me": json(401, { detail: "no" }),
    });
    renderApp();
    expect(
      await screen.findByRole("heading", { name: "Blunderbuss" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows the offline banner when /health fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("network")));
    renderApp();
    expect(
      await screen.findByText(/analysis server offline/i),
    ).toBeInTheDocument();
  });

  it("shows the offline banner when /health returns 503", async () => {
    stubApi({ "GET /health": json(503, {}), "GET /me": json(401, {}) });
    renderApp();
    expect(
      await screen.findByText(/analysis server offline/i),
    ).toBeInTheDocument();
  });

  it("shows the sign-in form without a session, then the library after login", async () => {
    const calls = stubApi({
      "GET /health": json(200, {}),
      "GET /me": json(401, { detail: "Not signed in" }),
      "POST /auth/login": json(200, USER),
      "GET /games?page=1": json(200, {
        items: [],
        total: 0,
        page: 1,
        page_size: 50,
      }),
    });
    renderApp();
    await userEvent.type(
      await screen.findByLabelText("Email"),
      "p@example.com",
    );
    await userEvent.type(
      screen.getByLabelText("Password"),
      "correct horse battery",
    );
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText(/no games yet/i)).toBeInTheDocument();
    const login = calls.find((c) => c.key === "POST /auth/login")!;
    expect(JSON.parse(login.init!.body as string)).toEqual({
      email: "p@example.com",
      password: "correct horse battery",
    });
    expect(login.init!.credentials).toBe("include");
  });

  it("shows the server's message on a failed login", async () => {
    stubApi({
      "GET /health": json(200, {}),
      "GET /me": json(401, {}),
      "POST /auth/login": json(401, { detail: "Invalid email or password" }),
    });
    renderApp();
    await userEvent.type(
      await screen.findByLabelText("Email"),
      "p@example.com",
    );
    await userEvent.type(screen.getByLabelText("Password"), "wrong password!");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Invalid email or password",
    );
  });

  it("registers from an invite link", async () => {
    window.location.hash = "#/register?token=abc123";
    const calls = stubApi({
      "GET /health": json(200, {}),
      "GET /me": json(401, {}),
      "POST /auth/register": json(201, USER),
      "GET /games?page=1": json(200, {
        items: [],
        total: 0,
        page: 1,
        page_size: 50,
      }),
    });
    renderApp();
    await userEvent.type(
      await screen.findByLabelText("Email"),
      "p@example.com",
    );
    await userEvent.type(
      screen.getByLabelText("Password"),
      "correct horse battery",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Create account" }),
    );
    await screen.findByText(/no games yet/i);
    const reg = calls.find((c) => c.key === "POST /auth/register")!;
    expect(JSON.parse(reg.init!.body as string).token).toBe("abc123");
  });

  it("lists the library and sends the CSRF token when importing", async () => {
    const calls = stubApi({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /games?page=1": json(200, {
        items: [
          {
            id: 1,
            source: "lichess",
            white: "gus",
            black: "hana",
            white_elo: 1500,
            black_elo: 1480,
            result: "1-0",
            time_control: null,
            eco: "C20",
            opening: "King's Pawn Game",
            played_at: "2026-11-02",
            tags: [],
            review_id: 3,
            review_status: "done",
            accuracy_white: 91.2,
            accuracy_black: 74.8,
            blunders: 1,
          },
        ],
        total: 1,
        page: 1,
        page_size: 50,
      }),
      "POST /imports/pgn": json(200, {
        imported: [2],
        duplicates: 0,
        errors: [],
        summary: "1 imported",
      }),
    });
    renderApp();
    expect(
      await screen.findByText(/gus \(1500\) vs hana \(1480\)/),
    ).toBeInTheDocument();
    expect(screen.getByText("91 / 75")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("link", { name: "Import" }));
    await userEvent.type(
      await screen.findByLabelText("Paste PGN"),
      "1. e4 e5 *",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Import pasted PGN" }),
    );
    expect(await screen.findByRole("status")).toHaveTextContent("1 imported");
    const post = calls.find((c) => c.key === "POST /imports/pgn")!;
    expect((post.init!.headers as Record<string, string>)["X-CSRF-Token"]).toBe(
      "tok",
    );
  });

  it("keeps the local board available", async () => {
    window.location.hash = "#/local";
    stubApi({ "GET /health": json(200, {}), "GET /me": json(401, {}) });
    renderApp();
    expect(await screen.findByLabelText("Paste PGN")).toBeInTheDocument();
  });
});
