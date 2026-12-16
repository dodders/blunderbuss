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
const g = (id: number, white: string, over: object = {}) => ({
  id,
  source: "lichess",
  white,
  black: "hana",
  white_elo: null,
  black_elo: null,
  result: "1-0",
  time_control: null,
  eco: null,
  opening: null,
  played_at: null,
  tags: [],
  review_id: null,
  review_status: null,
  accuracy_white: null,
  accuracy_black: null,
  blunders: null,
  ...over,
});
const list = (items: object[], total = items.length) =>
  json(200, { items, total, page: 1, page_size: 25 });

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
  window.location.hash = "#/library";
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

describe("Library", () => {
  it("filters by search text, source and blunders, and can reset", async () => {
    const calls = stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /games?page=1": list([g(1, "gus"), g(2, "ivy")]),
      "GET /games?page=1&q=gus&source=lichess&has_blunders=true": list([
        g(1, "gus"),
      ]),
    });
    open();
    await screen.findByText(/ivy/);
    const form = screen.getByRole("form", { name: "Filter games" });
    await userEvent.type(within(form).getByLabelText("Search"), "gus");
    await userEvent.selectOptions(
      within(form).getByLabelText("Source"),
      "lichess",
    );
    await userEvent.click(within(form).getByLabelText("Has blunders"));
    await userEvent.click(within(form).getByRole("button", { name: "Filter" }));
    expect(await screen.findByText("Library (1)")).toBeInTheDocument();
    expect(screen.queryByText(/ivy/)).not.toBeInTheDocument();
    expect(
      calls.some(
        (c) =>
          c.key === "GET /games?page=1&q=gus&source=lichess&has_blunders=true",
      ),
    ).toBe(true);
    await userEvent.click(within(form).getByRole("button", { name: "Reset" }));
    expect(await screen.findByText("Library (2)")).toBeInTheDocument();
  });

  it("says when nothing matches the filters", async () => {
    stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /games?page=1": list([g(1, "gus")]),
      "GET /games?page=1&q=zzz": list([]),
    });
    open();
    await screen.findByText(/gus/);
    await userEvent.type(screen.getByLabelText("Search"), "zzz");
    await userEvent.click(screen.getByRole("button", { name: "Filter" }));
    expect(
      await screen.findByText("No games match these filters."),
    ).toBeInTheDocument();
  });

  it("tags and reviews the selected games", async () => {
    const calls = stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /games?page=1": list([
        g(1, "gus", { tags: ["club"] }),
        g(2, "ivy"),
        g(3, "kai"),
      ]),
      "POST /games/bulk": json(200, {
        affected: 2,
        skipped: 0,
        job_ids: ["a", "b"],
      }),
    });
    open();
    await userEvent.click(await screen.findByLabelText("Select gus vs hana"));
    await userEvent.click(screen.getByLabelText("Select ivy vs hana"));
    expect(screen.getByText("2 selected")).toBeInTheDocument();
    expect(screen.getByText("club")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Tag name"), "Club League");
    await userEvent.click(screen.getByRole("button", { name: "Add tag" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Tagged 2 games",
    );
    const first = JSON.parse(
      calls.find((c) => c.key === "POST /games/bulk")!.init!.body as string,
    );
    expect(first).toEqual({ ids: [1, 2], action: "tag", tag: "Club League" });
    expect(screen.queryByRole("toolbar")).not.toBeInTheDocument(); // selection cleared

    await userEvent.click(screen.getByLabelText("Select all on this page"));
    await userEvent.click(
      screen.getByRole("button", { name: "Review selected" }),
    );
    await screen.findByText(/Queued 2 reviews/);
    const bodies = calls
      .filter((c) => c.key === "POST /games/bulk")
      .map((c) => JSON.parse(c.init!.body as string));
    expect(bodies[1]).toEqual({ ids: [1, 2, 3], action: "review" });
  });

  it("asks twice before deleting", async () => {
    const calls = stub({
      "GET /health": json(200, {}),
      "GET /me": json(200, USER),
      "GET /games?page=1": list([g(1, "gus")]),
      "POST /games/bulk": json(200, { affected: 1, skipped: 0 }),
    });
    open();
    await userEvent.click(await screen.findByLabelText("Select gus vs hana"));
    await userEvent.click(
      screen.getByRole("button", { name: "Delete selected" }),
    );
    expect(calls.some((c) => c.key === "POST /games/bulk")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(calls.some((c) => c.key === "POST /games/bulk")).toBe(false);
    await userEvent.click(
      screen.getByRole("button", { name: "Delete selected" }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: /Confirm: delete 1 games/ }),
    );
    expect(await screen.findByText("Deleted 1 games")).toBeInTheDocument();
  });
});
