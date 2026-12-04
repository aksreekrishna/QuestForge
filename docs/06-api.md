# API conventions
The full endpoint list and error codes are in [12-api-reference.md](12-api-reference.md) (generated from the app). Interactive docs: `/docs`.

| Topic | Rule |
|---|---|
| Versioning | Business routes live under `/api/v1`. `/api/health`, `/api/ready` and `/metrics` are unversioned operations endpoints. A breaking change means `/api/v2` |
| Authentication | Sign in with `POST /auth/login` (or register). The session is an HttpOnly, SameSite=Lax cookie; there is no token for scripts to read. Every quest, chat, job and idempotency key is private to its user; another user's resource returns 404 |
| CSRF | Writes are checked against `Origin` / `Sec-Fetch-Site`; cross-site writes get 403 `csrf_blocked` |
| Errors | Always `{"error": {"code", "message", "request_id", "details?"}}`. `code` is stable and machine-readable; `message` is safe to show; internals are only in server logs |
| Request IDs | Every response has `X-Request-ID`. A valid client-supplied id (8-64 chars: letters, digits, `._-`) is kept, otherwise one is generated. Quote it when reporting a problem |
| Pagination | `limit` (1-100, default 20) and `offset`; responses carry `total` and `next_offset` (null on the last page) |
| Filtering | `q` (title or theme substring), `min_level`, `max_level`, `sort=newest/oldest`, `deleted=true` lists the trash |
| Concurrency | `PUT /quests/{id}` accepts `expected_version`; a stale value returns 409 `version_conflict` |
| Idempotency | Send `Idempotency-Key` (8-64 chars) on `POST /quests`. The same key and body returns the original result with `Idempotent-Replay: true`; the same key with a different body returns 422. Keys are per user and expire after 24 hours |
| Rate limits | POST/PUT/DELETE: 20 per minute per IP (10 for `/auth/*`). A daily AI-call quota applies per user (default 200). A 429 carries `Retry-After`. Reads are not limited |
| Streaming | Server-Sent Events: `token`, `usage`, `error`, `done` |
| Background jobs | `POST /jobs/quests` returns 202 and a `Location`; poll until `succeeded` or `failed`. State is stored in the database, so any instance can answer |
| CORS | Off by default (same origin). Set `QF_CORS_ORIGINS` for a separate dev server; credentials are then allowed for those origins only |
| Size | Request bodies over 256 KB (by `Content-Length`) get 413 |

## Known limits
- Two simultaneous requests with the same idempotency key can both call the model; only one quest is saved, but the model cost is paid twice.
- A chat reply cut off by a client disconnect is not saved.
- Database calls are synchronous inside async routes: fine at this scale, but move to an async driver or a thread pool before heavy traffic.
- There is no endpoint to cancel a background job; "Stop waiting" in the UI only stops polling.
- The body-size limit trusts `Content-Length`; also cap request size at the reverse proxy.
