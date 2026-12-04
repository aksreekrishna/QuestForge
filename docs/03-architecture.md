# Layer 0.3: Architecture
```mermaid
flowchart LR
  B[Browser UI] -->|HTTPS JSON + SSE| API[FastAPI app]
  API --> RL[Rate limit + validation]
  API --> SVC[LLM service: prompts, retry, cache, cost]
  SVC -->|HTTPS| LLM[(Anthropic API)]
  API --> REPO[Repository layer]
  REPO --> DB[(SQLite now, Postgres later)]
```
## Request flows
1. **Chat:** UI sends messages and engine, API validates, LLM service streams tokens, API relays them as SSE events (`token`, `error`, `done`).
2. **Quest generation:** API builds the prompt, the model returns JSON, Pydantic validates it, one repair retry on failure, then it is saved and returned with an id.
3. **Quest to code:** API loads the saved quest, builds a code prompt for the chosen engine, and streams the result.

## Layer boundaries (enforced from Layer 1)
- **Routes** only parse requests and shape responses.
- **Services** hold business and LLM logic and know nothing about HTTP.
- **Repositories** are the only code that touches the database.
- **Models** define schemas and are shared across layers.

## Failure modes to design for
LLM timeout, malformed JSON, provider rate limit, client disconnect mid-stream, database locked, oversized input, prompt injection inside a user theme.


## Update at v1.0.0
The design above held; these parts were added in later layers (see `04-decisions.md`):
- **Middleware chain** (outside to inside): CORS, security headers, request id + access log, rate limit, body-size cap, CSRF guard.
- **Auth:** cookie sessions stored server-side; every repository query is scoped to the signed-in user.
- **LLM service:** forced tool call, repair retry, fallback model, response cache, usage tracking, canary-based leak detection.
- **Background jobs** stored in the database and run in-process; stale jobs are failed by a sweeper.
- **Operations:** JSON logs, Prometheus metrics, readiness checks, optional Sentry, optional Redis for shared rate limits.
- **Data:** SQLite for development, PostgreSQL for staging and production, migrations run as a release step.
```mermaid
flowchart LR
  B[Browser] --> MW[Middleware chain] --> R[Routes] --> S[Services] --> REPO[Repository] --> DB[(SQLite / PostgreSQL)]
  S --> LLM[(Anthropic API)]
  MW -.-> RD[(Redis, optional)]
  R -.-> M["/metrics, /api/ready"]
```
