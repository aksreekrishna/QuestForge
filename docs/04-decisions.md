# Layer 0.4: Decision log
| # | Decision | Why | Revisit when |
|---|---|---|---|
| D1 | FastAPI | Async streaming, Pydantic validation, automatic OpenAPI docs | Never likely |
| D2 | SSE for streaming | One-way token flow, simple, works through proxies | Need bidirectional (WebSocket) |
| D3 | SQLite first, Postgres at deploy | Zero setup locally, SQLAlchemy keeps the move cheap | Layer 9 |
| D4 | Pydantic-validated JSON with repair retry | Keeps model output safe for tooling | Layer 3: compare with tool use |
| D5 | Plain HTML first, React in Layer 5 | Get the backend right before UI investment | Layer 5 |
| D6 | Prompts stored as versioned files | Enables eval comparison between versions | Layer 3 |
| D7 | Model configurable by env var | Models change; avoid code edits | Never |
| D8 | One error envelope with stable `code`s and request IDs | Clients branch on codes, support can trace by ID | Never likely |
| D9 | Jobs stored in the DB, run in-process | Pollable and restart-safe without new infrastructure | Need horizontal scaling: use a real queue |
| D10 | Rate limit only writes | Writes cost LLM money; polling must stay free | Abuse of reads appears |
| D5 (resolved) | React + TypeScript + Vite, hash routing, no UI or markdown library | Small bundle (52 kB gzipped), XSS-safe rendering, no router dependency for 4 screens | Need nested layouts or deep links: add a router |
| D11 | Server-side sessions in an HttpOnly cookie, not JWTs in localStorage | Revocable, unreadable by scripts, no token in JS | Need third-party API clients: add scoped API keys |
| D12 | scrypt from the standard library | No extra dependency, memory-hard, parameters stored with each hash | Move to argon2id if required by policy |
| D13 | 404 for other users' resources | Does not reveal what exists | Never likely |
| D14 | Rate limiter behind an interface (memory or Redis) | Same code single-process and multi-worker | Need smarter limits: API gateway |
| D15 | Exact dependency pins and an audit target | Reproducible builds, known-good security state | Dependabot is configured; revisit if updates become noisy |
| D16 | Deterministic eval scorers, no judge model | Free, repeatable, no circular trust in a model | Need to measure creativity: add human or judge review |
| D17 | Evals compare strategies at one attempt each | Shows first-try reliability separate from the repair loop | Never likely |
| D18 | Prometheus metrics via the standard client, own rolling window for the admin page | Standard format and tooling; dashboard works without a Prometheus server | Multiple workers: use multiprocess mode or a sidecar |
| D19 | Never log bodies, prompts or IPs; log route templates | Privacy by default and low-cardinality labels | Investigations need more detail: add it deliberately |
| D20 | Readiness does not call the AI provider | Probes run constantly and would cost money and fail on provider blips | Need a deep check: add an admin-only endpoint |
| D21 | Render as the first deployment target, driven by a blueprint | One file declares services, database and env; managed TLS and Postgres | Cost or control needs change: the Dockerfile and compose file run anywhere |
| D22 | Postgres in staging and production, SQLite for development and fast tests; the suite runs on both | Same code path is proven on the real database | Never likely |
| D23 | Migrations are a release step, apps refuse the wrong schema, changes are expand-then-contract | Safe rolling deploys and one-click rollback | Zero-downtime needs beyond this: blue-green with a migration review |
| D24 | CI-gated deploys through hooks, `autoDeploy` off, production needs a tag and approval | Nothing ships unless the pipeline is green | Team grows: add required reviewers and change windows |
| D25 | Job liveness by staleness, not "fail everything at startup" | A restart of one instance no longer kills another's jobs | Need exact heartbeats: a worker table or a real queue |
