import type { Review } from "./review/review";

export const API_URL: string =
  import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export interface User {
  id: number;
  email: string;
  role: "owner" | "player";
  csrf_token: string;
}

/** A game offered for analysis: from a pasted or uploaded PGN, or a Lichess / Chess.com list. */
export interface ImportedGame {
  source_game_id: string | null;
  white: string;
  black: string;
  white_elo: number | null;
  black_elo: number | null;
  result: string;
  time_control: string | null;
  opening: string | null;
  played_at: string | null;
  ply_count: number;
  pgn: string;
}

export interface ImportedGames {
  games: ImportedGame[];
  errors: unknown[];
}

let csrf = "";

/** Turns a FastAPI error body (`{detail: string | {message} | [{msg}]}`) into one sentence. */
function messageFrom(body: unknown, fallback: string): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { msg?: string };
    if (first.msg) return first.msg;
  }
  if (detail && typeof detail === "object" && "message" in detail) {
    return String((detail as { message: unknown }).message);
  }
  return fallback;
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
): Promise<T> {
  const headers: Record<string, string> = {};
  let payload: BodyInit | undefined;
  if (body instanceof FormData) {
    payload = body;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  if (method !== "GET" && csrf) headers["X-CSRF-Token"] = csrf;
  const res = await fetch(`${API_URL}/api/v1${path}`, {
    method,
    headers,
    body: payload,
    credentials: "include",
  });
  if (res.status === 204) return undefined as T;
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok)
    throw new ApiError(
      res.status,
      messageFrom(data, `Request failed (${res.status})`),
    );
  return data as T;
}

function remember(user: User): User {
  csrf = user.csrf_token;
  return user;
}

/** TanStack Query rejects `undefined` results, so a healthy check returns `true`. */
export async function fetchHealth(): Promise<true> {
  const res = await fetch(`${API_URL}/api/v1/health`);
  if (!res.ok) throw new Error(`health check failed: ${res.status}`);
  return true;
}

/** The signed-in user, or null when there is no session. */
export async function fetchMe(): Promise<User | null> {
  try {
    return remember(await request<User>("GET", "/me"));
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return null;
    throw e;
  }
}

export const login = async (email: string, password: string) =>
  remember(await request<User>("POST", "/auth/login", { email, password }));

export const register = async (
  token: string,
  email: string,
  password: string,
) =>
  remember(
    await request<User>("POST", "/auth/register", { token, email, password }),
  );

export const logout = () => request<void>("POST", "/auth/logout");

export const parsePgn = (text: string) =>
  request<ImportedGames>("POST", "/imports/pgn", { text });

export async function parsePgnFile(file: File): Promise<ImportedGames> {
  const form = new FormData();
  form.append("file", file);
  return request<ImportedGames>("POST", "/imports/pgn", form);
}

/** The last 20 games of a Lichess user. */
export const listLichessGames = (username: string) =>
  request<ImportedGames>("POST", "/imports/lichess", { username });

/** The last 20 games of a Chess.com user. */
export const listChessComGames = (username: string) =>
  request<ImportedGames>("POST", "/imports/chesscom", { username });

export type Preset = "quick" | "standard" | "deep";

interface AnalysisEvent {
  status: "queued" | "running" | "done" | "failed";
  ply?: number;
  total?: number;
  review?: Review;
  error?: string;
}

/** Analyse one game. The server streams SSE over this POST (EventSource cannot POST), so the
 *  body is read as it arrives: `onProgress` gets "ply n of m", and the review is returned. */
export async function analyseGame(
  pgn: string,
  preset: Preset,
  onProgress: (ply: number, total: number) => void = () => undefined,
  signal?: AbortSignal,
): Promise<Review> {
  const res = await fetch(`${API_URL}/api/v1/analysis`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
    body: JSON.stringify({ pgn, preset }),
    credentials: "include",
    signal,
  });
  if (!res.ok) {
    const data: unknown = await res.json().catch(() => null);
    throw new ApiError(
      res.status,
      messageFrom(data, `Request failed (${res.status})`),
    );
  }
  let review: Review | null = null;
  const handle = (block: string) => {
    const line = block.split("\n").find((l) => l.startsWith("data: "));
    if (!line) return; // heartbeat comment
    const event = JSON.parse(line.slice(6)) as AnalysisEvent;
    if (event.status === "failed")
      throw new Error(event.error ?? "Analysis failed");
    if (event.status === "done" && event.review) review = event.review;
    else if (event.total) onProgress(event.ply ?? 0, event.total);
  };
  if (res.body) {
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() ?? "";
      blocks.forEach(handle);
    }
    if (buffer.trim()) handle(buffer);
  } else {
    (await res.text()).split("\n\n").forEach(handle);
  }
  if (!review) throw new Error("The analysis ended without a result");
  return review;
}

export interface Preferences {
  default_preset: Preset;
  board_theme: string;
  piece_set: string;
  sound: boolean;
  show_arrows: boolean;
  show_badges: boolean;
}

export interface SettingsData {
  preferences: Preferences;
}

export const getSettings = () => request<SettingsData>("GET", "/settings");

export const savePreferences = (preferences: Partial<Preferences>) =>
  request<SettingsData>("PUT", "/settings", { preferences });
