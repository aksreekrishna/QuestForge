# API reference

Generated from the running app by `python -m scripts.export_openapi`: do not edit by hand (a test fails if it is stale).
Interactive docs are served at `/docs` and the machine-readable schema is `docs/openapi.json`.
Conventions (errors, pagination, idempotency, streaming, rate limits) are in `06-api.md`.

## auth

| Method | Path | Access | What it does |
|---|---|---|---|
| POST | `/api/v1/auth/login` | public | Sign in |
| POST | `/api/v1/auth/logout` | public | Sign out (safe to call when already signed out) |
| DELETE | `/api/v1/auth/me` | signed in | Delete your account and all your data |
| GET | `/api/v1/auth/me` | signed in | Current user |
| POST | `/api/v1/auth/register` | public | Create an account and sign in |

## quests

| Method | Path | Access | What it does |
|---|---|---|---|
| GET | `/api/v1/quests` | signed in | List quests (paginated, filterable) |
| POST | `/api/v1/quests` | signed in + AI quota | Generate and save a quest |
| DELETE | `/api/v1/quests/{qid}` | signed in | Move a quest to the trash |
| GET | `/api/v1/quests/{qid}` | signed in | Get one quest |
| PUT | `/api/v1/quests/{qid}` | signed in | Edit a quest (creates a new version) |
| POST | `/api/v1/quests/{qid}/code` | signed in + AI quota | Stream engine code implementing a saved quest |
| POST | `/api/v1/quests/{qid}/restore` | signed in | Restore a quest from the trash |
| GET | `/api/v1/quests/{qid}/versions` | signed in | Version history |
| POST | `/api/v1/quests/{qid}/versions/{version}/revert` | signed in | Make an older version current (as a new version) |

## chat

| Method | Path | Access | What it does |
|---|---|---|---|
| POST | `/api/v1/chat` | signed in + AI quota | Stateless streamed code answer |
| POST | `/api/v1/chat/sessions` | signed in | Start a saved chat session |
| DELETE | `/api/v1/chat/sessions/{sid}` | signed in | Delete a chat session |
| GET | `/api/v1/chat/sessions/{sid}/messages` | signed in | Chat history |
| POST | `/api/v1/chat/sessions/{sid}/messages` | signed in + AI quota | Send a message and stream the reply (both are saved) |

## jobs

| Method | Path | Access | What it does |
|---|---|---|---|
| POST | `/api/v1/jobs/quests` | signed in + AI quota | Generate a quest in the background |
| GET | `/api/v1/jobs/{job_id}` | signed in | Job status and result |

## admin

| Method | Path | Access | What it does |
|---|---|---|---|
| GET | `/api/v1/admin/stats` | admin | Operational snapshot for administrators |

## system

| Method | Path | Access | What it does |
|---|---|---|---|
| GET | `/api/health` | public | Liveness: the process is up |
| GET | `/api/ready` | public | Readiness: dependencies work |
| GET | `/api/v1/usage` | admin | Server-wide token usage (administrators only) |
| GET | `/metrics` | metrics token or admin | Prometheus metrics (not in the OpenAPI schema) |

## Streaming events

Streaming endpoints (`POST /api/v1/chat`, chat session messages, quest code) send Server-Sent Events:

| Event | Data |
|---|---|
| `token` | a text chunk of the answer |
| `usage` | tokens used (and cost if prices are configured) |
| `error` | a safe message; the stream then ends |
| `done` | always the last event |

## Error codes

Every error body is `{"error": {"code", "message", "request_id", "details?"}}`. Branch on `code`, not on the message.

| Code | HTTP | Typical message |
|---|---|---|
| `bad_request` | 400 | Generic message from the framework (for example an unknown URL or wrong method) |
| `invalid_credentials` | 401 | Invalid email or password. |
| `not_authenticated` | 401 | Please sign in to continue. |
| `csrf_blocked` | 403 | Cross-site request blocked. |
| `forbidden` | 403 | This action is for administrators only. |
| `job_not_found` | 404 | Job not found |
| `not_found` | 404 | Generic message from the framework (for example an unknown URL or wrong method) |
| `quest_not_found` | 404 | Quest not found |
| `quest_not_in_trash` | 404 | No deleted quest with that id |
| `session_not_found` | 404 | Chat session not found |
| `version_not_found` | 404 | That version does not exist |
| `method_not_allowed` | 405 | Generic message from the framework (for example an unknown URL or wrong method) |
| `conflict` | 409 | Generic message from the framework (for example an unknown URL or wrong method) |
| `email_taken` | 409 | An account with this email already exists. |
| `session_full` | 409 | This chat is full. Start a new session. |
| `version_conflict` | 409 | The quest changed since you loaded it (now version …). |
| `payload_too_large` | 413 | The request body is too large. |
| `idempotency_key_reused` | 422 | This Idempotency-Key was already used with a different request. |
| `unknown_engine` | 422 | Unknown engine. Choose one of: … |
| `unsafe_content` | 422 | The quest contains markup or other disallowed content. |
| `validation_error` | 422 | The request is not valid. |
| `daily_quota_exceeded` | 429 | You have reached today's AI usage limit. Try again tomorrow. |
| `rate_limited` | 429 | Too many requests. Wait a moment and retry. |
| `too_many_jobs` | 429 | Too many jobs in progress. Try again shortly. |
| `internal_error` | 500 | Something went wrong on our side. Please try again. |
| `ai_error` | 502 | The AI service returned an error. |
| `ai_invalid_output` | 502 | The AI could not produce a valid quest. Try rephrasing the theme. |
| `ai_provider_error` | 502 | The AI provider rejected the request. Check server configuration. |
| `ai_unavailable` | 503 | The AI service is temporarily unavailable. Please try again shortly. |
