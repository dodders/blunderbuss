import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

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

/** An EventSource that immediately reports the job state it is given. */
function stubEvents(state: object) {
  const urls: string[] = [];
  class Fake {
    onmessage: ((e: { data: string }) => void) | null = null;
    onerror: (() => void) | null = null;
    constructor(url: string) {
      urls.push(url);
      queueMicrotask(() => this.onmessage?.({ data: JSON.stringify(state) }));
    }
    close() {}
  }
  vi.stubGlobal("EventSource", Fake);
  return urls;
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
const body = (calls: { key: string; init?: RequestInit }[], key: string) =>
  JSON.parse(calls.find((c) => c.key === key)!.init!.body as string);

function open() {
  window.location.hash = "#/import";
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

describe("provider imports", () => {
  it("imports recent Lichess games by username and shows the summary", async () => {
    const urls = stubEvents({
      status: "done",
      summary: "3 imported, 1 already in your library",
    });
    const calls = stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "POST /imports/lichess": json(202, { job_id: "j1" }),
    });
    open();
    const form = await screen.findByRole("form", { name: "Lichess import" });
    await userEvent.type(
      within(form).getByLabelText("Lichess username"),
      "gus",
    );
    await userEvent.click(
      within(form).getByRole("button", { name: "Import from Lichess" }),
    );
    expect(await within(form).findByRole("status")).toHaveTextContent(
      "3 imported, 1 already in your library",
    );
    expect(body(calls, "POST /imports/lichess")).toEqual({
      username: "gus",
      max: 20,
    });
    expect(urls[0]).toMatch(/\/jobs\/j1\/events$/);
  });

  it("imports a single Lichess game by URL, ignoring the count", async () => {
    stubEvents({ status: "done", summary: "1 imported" });
    const calls = stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "POST /imports/lichess": json(202, { job_id: "j1" }),
    });
    open();
    const form = await screen.findByRole("form", { name: "Lichess import" });
    await userEvent.type(
      within(form).getByLabelText(/game URL/),
      "https://lichess.org/aaaaaaaa",
    );
    await userEvent.click(
      within(form).getByRole("button", { name: "Import from Lichess" }),
    );
    await within(form).findByRole("status");
    expect(body(calls, "POST /imports/lichess")).toEqual({
      game: "https://lichess.org/aaaaaaaa",
    });
  });

  it("needs a Chess.com username even for a game URL", async () => {
    stubEvents({ status: "done", summary: "1 imported" });
    const calls = stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "POST /imports/chesscom": json(202, { job_id: "j2" }),
    });
    open();
    const form = await screen.findByRole("form", { name: "Chess.com import" });
    const button = within(form).getByRole("button", {
      name: "Import from Chess.com",
    });
    await userEvent.type(
      within(form).getByLabelText(/game URL/),
      "https://www.chess.com/game/live/123",
    );
    expect(button).toBeDisabled();
    await userEvent.type(
      within(form).getByLabelText("Chess.com username"),
      "hana",
    );
    await userEvent.click(button);
    await within(form).findByRole("status");
    expect(body(calls, "POST /imports/chesscom")).toEqual({
      username: "hana",
      game: "https://www.chess.com/game/live/123",
    });
  });

  it("shows a provider failure as an alert", async () => {
    stubEvents({
      status: "failed",
      error: "Chess.com is rate limiting us; try again in a minute",
    });
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "POST /imports/chesscom": json(202, { job_id: "j3" }),
    });
    open();
    const form = await screen.findByRole("form", { name: "Chess.com import" });
    await userEvent.type(
      within(form).getByLabelText("Chess.com username"),
      "hana",
    );
    await userEvent.click(
      within(form).getByRole("button", { name: "Import from Chess.com" }),
    );
    expect(await within(form).findByRole("alert")).toHaveTextContent(
      /rate limiting/,
    );
  });

  it("shows a request error such as an invalid username", async () => {
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "POST /imports/lichess": json(422, {
        detail: [{ msg: "Value error, invalid Lichess username" }],
      }),
    });
    open();
    const form = await screen.findByRole("form", { name: "Lichess import" });
    await userEvent.type(within(form).getByLabelText("Lichess username"), "x");
    await userEvent.click(
      within(form).getByRole("button", { name: "Import from Lichess" }),
    );
    expect(await within(form).findByRole("alert")).toHaveTextContent(
      /invalid Lichess username/,
    );
  });
});
