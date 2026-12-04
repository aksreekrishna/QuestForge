import { vi } from "vitest";

export interface Call { method: string; path: string; query: URLSearchParams; body: any } // eslint-disable-line @typescript-eslint/no-explicit-any
type Reply = Response | object;
type Route = Reply | ((c: Call) => Reply | Promise<Reply>) | Reply[];

export const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
export const apiError = (status: number, code: string, message: string, details?: { field: string; message: string }[]) =>
  json({ error: { code, message, request_id: "req-test-0001", details } }, status);

/** A Server-Sent Events response, as the backend sends it. */
export function sse(events: [string, unknown][]): Response {
  const enc = new TextEncoder();
  const body = new ReadableStream({ start(c) { for (const [e, d] of events) c.enqueue(enc.encode(`event: ${e}\ndata: ${JSON.stringify(d)}\n\n`)); c.close(); } });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

/** Replace fetch with a fake server. Keys look like "GET /api/v1/quests". An array is a queue: the last item repeats. */
export function mockApi(routes: Record<string, Route>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    const call: Call = { method, path: url.pathname, query: url.searchParams, body: init?.body ? JSON.parse(String(init.body)) : undefined };
    calls.push(call);
    let r = routes[`${method} ${url.pathname}`];
    if (r === undefined) return apiError(404, "not_found", `No mock for ${method} ${url.pathname}`);
    if (Array.isArray(r)) r = r.length > 1 ? (r.shift() as Reply) : r[0];
    const v = typeof r === "function" ? await r(call) : r;
    return v instanceof Response ? v.clone() : json(v);
  });
  return calls;
}
