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

export interface GameSummary {
  id: number;
  source: string;
  white: string;
  black: string;
  white_elo: number | null;
  black_elo: number | null;
  result: string;
  time_control: string | null;
  eco: string | null;
  opening: string | null;
  played_at: string | null;
  tags: string[];
  review_id: number | null;
  review_status: string | null;
  accuracy_white: number | null;
  accuracy_black: number | null;
  blunders: number | null;
}

export interface GameList {
  items: GameSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface PgnImportResult {
  imported: number[];
  duplicates: number;
  errors: unknown[];
  summary: string;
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

export interface GameFilters {
  q?: string;
  source?: string;
  result?: string;
  color?: string;
  tag?: string;
  has_blunders?: boolean;
  sort?: string;
}

export function listGames(page = 1, filters: GameFilters = {}) {
  const params = new URLSearchParams({ page: String(page) });
  for (const [key, value] of Object.entries(filters)) {
    const isDefault = key === "sort" && value === "-date"; // the server's default order
    if (value !== undefined && value !== "" && value !== false && !isDefault)
      params.set(key, String(value));
  }
  return request<GameList>("GET", `/games?${params}`);
}

export interface BulkBody {
  ids: number[];
  action: "delete" | "tag" | "untag" | "review";
  tag?: string;
  preset?: "quick" | "standard" | "deep";
}

export const bulkGames = (body: BulkBody) =>
  request<{ affected: number; skipped: number; job_ids?: string[] }>(
    "POST",
    "/games/bulk",
    body,
  );

export const importPgn = (text: string) =>
  request<PgnImportResult>("POST", "/imports/pgn", { text });

export async function importPgnFile(file: File): Promise<PgnImportResult> {
  const form = new FormData();
  form.append("file", file);
  return request<PgnImportResult>("POST", "/imports/pgn", form);
}

export interface GameDetail extends GameSummary {
  pgn: string;
  note: string;
}

export const getGame = (id: number) =>
  request<GameDetail>("GET", `/games/${id}`);

export const getReview = (id: number) =>
  request<Review>("GET", `/reviews/${id}`);

export const startReview = (
  gameId: number,
  preset: "quick" | "standard" | "deep" = "standard",
) =>
  request<{ review_id: number; job_id: string }>(
    "POST",
    `/games/${gameId}/reviews`,
    { preset },
  );

export interface JobState {
  status: "queued" | "running" | "done" | "failed";
  summary?: string;
  ply?: number;
  total?: number;
  error?: string;
}

/** Follow a job over SSE. Returns a function that stops listening. */
export function followJob(
  jobId: string,
  onState: (s: JobState) => void,
): () => void {
  if (typeof EventSource === "undefined") return () => undefined;
  const source = new EventSource(`${API_URL}/api/v1/jobs/${jobId}/events`, {
    withCredentials: true,
  });
  source.onmessage = (e) => {
    const state = JSON.parse(e.data) as JobState;
    onState(state);
    if (state.status === "done" || state.status === "failed") source.close();
  };
  source.onerror = () => source.close(); // the status poll still notices a finished review
  return () => source.close();
}

export interface Preferences {
  default_preset: "quick" | "standard" | "deep";
  auto_review: "off" | "new";
  board_theme: string;
  piece_set: string;
  sound: boolean;
  show_arrows: boolean;
  show_badges: boolean;
}

export interface LinkedAccount {
  provider: "lichess" | "chesscom";
  username: string;
  has_token: boolean;
  auto_sync: boolean;
  last_synced_at: string | null;
}

export interface SettingsData {
  preferences: Preferences;
  accounts: { lichess: LinkedAccount | null; chesscom: LinkedAccount | null };
}

export const getSettings = () => request<SettingsData>("GET", "/settings");

export const savePreferences = (preferences: Partial<Preferences>) =>
  request<SettingsData>("PUT", "/settings", { preferences });

export const linkAccount = (
  provider: string,
  body: { username: string; api_token?: string; auto_sync: boolean },
) => request<LinkedAccount>("PUT", `/settings/accounts/${provider}`, body);

export const unlinkAccount = (provider: string) =>
  request<void>("DELETE", `/settings/accounts/${provider}`);

export const syncAccount = (provider: string) =>
  request<{ job_id: string }>("POST", `/sync/${provider}`);

export const createShare = (gameId: number) =>
  request<{ token: string; path: string }>("POST", `/games/${gameId}/share`);

export const revokeShare = (gameId: number) =>
  request<void>("DELETE", `/games/${gameId}/share`);

export interface SharedReview {
  game: { white: string; black: string; pgn: string };
  review: Review;
}

export const getShared = (token: string) =>
  request<SharedReview>("GET", `/shared/${encodeURIComponent(token)}`);

export interface LichessImportBody {
  game?: string;
  username?: string;
  max?: number;
}

export interface ChessComImportBody {
  username: string;
  game?: string;
  max?: number;
}

export const importLichess = (body: LichessImportBody) =>
  request<{ job_id: string }>("POST", "/imports/lichess", body);

export const importChessCom = (body: ChessComImportBody) =>
  request<{ job_id: string }>("POST", "/imports/chesscom", body);

export const getNotes = (gameId: number) =>
  request<Record<string, string>>("GET", `/games/${gameId}/notes`);

export const saveNote = (gameId: number, ply: number, text: string) =>
  request<{ text: string }>("PUT", `/games/${gameId}/notes/${ply}`, { text });

export const saveGameNote = (gameId: number, note: string) =>
  request<GameDetail>("PATCH", `/games/${gameId}`, { note });
