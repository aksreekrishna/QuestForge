export const ENGINES = ["Unity C#", "Godot GDScript", "Unreal C++", "JavaScript"] as const;
export const OBJECTIVE_TYPES = ["kill", "fetch", "talk", "explore", "puzzle"] as const;
export type ObjectiveType = (typeof OBJECTIVE_TYPES)[number];
export interface Objective { id: string; text: string; type: ObjectiveType }
export interface Branch { if: string; then: string }
export interface Quest { title: string; hook: string; difficulty: number; objectives: Objective[]; branches: Branch[]; rewards: string[] }
export interface QuestOut { id: number; version: number; quest: Quest; deleted: boolean; created_at: string; updated_at: string }
export interface QuestSummary { id: number; theme: string; level: number; title: string; version: number; deleted_at: string | null }
export interface Page<T> { items: T[]; total: number; limit: number; offset: number; next_offset: number | null }
export interface Job { id: string; status: "queued" | "running" | "succeeded" | "failed"; result: { id: number; quest: Quest } | null; error: { code: string; message: string } | null }
export interface VersionOut { version: number; created_at: string; quest: Quest }
export interface ChatMessage { role: "user" | "assistant"; content: string }
export interface User { id: number; email: string; is_admin: boolean }
export interface WindowSummary { window_s: number; count: number; errors: number; error_rate: number; p50_ms: number; p95_ms: number }
export interface AdminStats {
  generated_at: string; uptime_s: number; mode: "demo" | "live"; counts: Record<string, number>; jobs: Record<string, number>;
  llm_usage: Record<string, Record<string, number>>; http: WindowSummary; llm: WindowSummary;
}
export interface FieldError { field: string; message: string }

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public requestId = "-", public details?: FieldError[]) {
    super(message);
  }
}
export const isAbort = (e: unknown): boolean => e instanceof DOMException && e.name === "AbortError";

async function toApiError(res: Response): Promise<ApiError> {
  // A 401 anywhere except the sign-in calls themselves means the session ended: tell the app to show sign-in.
  if (res.status === 401 && !res.url.includes("/api/v1/auth/")) window.dispatchEvent(new Event("qf:unauth"));
  let e: { code?: string; message?: string; request_id?: string; details?: FieldError[] } | undefined;
  try { e = (await res.json()).error; } catch { /* body was not JSON */ }
  return new ApiError(res.status, e?.code ?? "http_error", e?.message ?? `Request failed (${res.status})`,
    e?.request_id ?? res.headers.get("X-Request-ID") ?? "-", e?.details);
}

async function send(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  try {
    return await fetch(path, { method, signal, headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body) });
  } catch (e) {
    if (isAbort(e)) throw e;
    throw new ApiError(0, "network", "Can't reach the server. Check your connection and try again.");
  }
}

async function request<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const res = await send(method, path, body, signal);
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as T;
}

export interface SseEvent { event: string; data: unknown }
/** Split a text buffer into complete SSE events plus the unfinished remainder. */
export function parseSSE(buffer: string): { events: SseEvent[]; rest: string } {
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";
  const events: SseEvent[] = [];
  for (const p of parts) {
    const event = /^event: (\w+)/m.exec(p)?.[1];
    if (!event) continue;
    let data: unknown = "";
    try { data = JSON.parse(/^data: (.*)$/m.exec(p)?.[1] ?? '""'); } catch { /* keep empty */ }
    events.push({ event, data });
  }
  return { events, rest };
}

export async function streamPost(path: string, body: unknown, onEvent: (e: SseEvent) => void, signal?: AbortSignal): Promise<void> {
  const res = await send("POST", path, body, signal);
  if (!res.ok || !res.body) throw await toApiError(res);
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    const { events, rest } = parseSSE((buf += dec.decode(value, { stream: true })));
    buf = rest;
    events.forEach(onEvent);
  }
}

const V1 = "/api/v1";
export const api = {
  adminStats: (signal?: AbortSignal) => request<AdminStats>("GET", `${V1}/admin/stats`, undefined, signal),
  me: () => request<User>("GET", `${V1}/auth/me`),
  login: (b: { email: string; password: string }) => request<User>("POST", `${V1}/auth/login`, b),
  register: (b: { email: string; password: string }) => request<User>("POST", `${V1}/auth/register`, b),
  logout: () => request<{ ok: boolean }>("POST", `${V1}/auth/logout`),
  health: () => request<{ mode: "demo" | "live"; model: string }>("GET", "/api/health"),
  listQuests: (p: { q?: string; offset?: number; deleted?: boolean }, signal?: AbortSignal) => {
    const qs = new URLSearchParams({ limit: "12", offset: String(p.offset ?? 0) });
    if (p.q) qs.set("q", p.q);
    if (p.deleted) qs.set("deleted", "true");
    return request<Page<QuestSummary>>("GET", `${V1}/quests?${qs}`, undefined, signal);
  },
  getQuest: (id: number, signal?: AbortSignal) => request<QuestOut>("GET", `${V1}/quests/${id}`, undefined, signal),
  updateQuest: (id: number, quest: Quest, expected_version: number) =>
    request<{ id: number; version: number }>("PUT", `${V1}/quests/${id}`, { quest, expected_version }),
  deleteQuest: (id: number) => request<{ deleted: number }>("DELETE", `${V1}/quests/${id}`),
  restoreQuest: (id: number) => request<QuestOut>("POST", `${V1}/quests/${id}/restore`),
  versions: (id: number) => request<VersionOut[]>("GET", `${V1}/quests/${id}/versions`),
  revert: (id: number, v: number) => request<{ version: number }>("POST", `${V1}/quests/${id}/versions/${v}/revert`),
  submitJob: (b: { theme: string; level: number; tone: string }, signal?: AbortSignal) => request<Job>("POST", `${V1}/jobs/quests`, b, signal),
  getJob: (id: string, signal?: AbortSignal) => request<Job>("GET", `${V1}/jobs/${id}`, undefined, signal),
  createSession: (engine: string) => request<{ id: number }>("POST", `${V1}/chat/sessions`, { engine }),
  sessionMessages: (id: number) => request<ChatMessage[]>("GET", `${V1}/chat/sessions/${id}/messages`),
  streamCode: (id: number, engine: string, on: (e: SseEvent) => void, signal?: AbortSignal) =>
    streamPost(`${V1}/quests/${id}/code?engine=${encodeURIComponent(engine)}`, undefined, on, signal),
  streamMessage: (sid: number, content: string, on: (e: SseEvent) => void, signal?: AbortSignal) =>
    streamPost(`${V1}/chat/sessions/${sid}/messages`, { content }, on, signal),
};
