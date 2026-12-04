# QuestForge
LLM-powered quest designer and gameplay-code assistant (FastAPI, React, Postgres) with tests, evals and CI/CD.

# QuestForge: AI quest designer and gameplay-code assistant

QuestForge helps game developers design a quest and turn it into working code. You describe a theme; it drafts a quest with objectives, branches and rewards as **validated structured data**; you edit it; then it writes a state machine for your engine (Unity C#, Godot GDScript, Unreal C++ or JavaScript). A streaming code assistant answers gameplay-programming questions.

It is a portfolio project that shows LLM integration done carefully (structured output, retries, fallback, streaming, cost and safety controls, evaluation) inside a complete full-stack product (accounts, REST API, React UI, tests, observability, deployment).

## What is in it
- **Quest generation** by forced tool call, validated with Pydantic, with one automatic repair attempt; runs as a background job you can poll.
- **Editing with history:** every save is a new version; revert, trash and restore; conflict detection when two tabs edit the same quest.
- **Engine code from a quest** and a general **code assistant**, both streamed over Server-Sent Events, with copy buttons and syntax highlighting.
- **Accounts and privacy:** cookie sessions, per-user data, CSRF guard, strict CSP, rate limits and a daily AI quota per user.
- **Operations:** JSON logs with request IDs, Prometheus metrics, readiness checks, an admin Operations page, optional Sentry, Postgres, Docker, CI/CD, backups.
- **Quality:** unit, API, property, security and UI-flow tests; an eval harness that scores quest quality on 44 fixed prompts.

Without an API key the app runs in **demo mode** with canned responses, so you can click through everything for free.

## Architecture
```mermaid
flowchart LR
  U["Browser: React + TypeScript"] -->|"JSON, SSE, cookie session"| MW
  subgraph APP["FastAPI app"]
    MW["Middleware: CSRF, size cap, rate limit, request id + access log, security headers"] --> R["Routes: auth, quests, chat, jobs, admin, health, metrics"]
    R --> S["Services: LLM client, prompts, safety, cache, usage, jobs"]
    R --> REPO["Repository: all SQL, scoped to the signed-in user"]
    S --> REPO
  end
  S -->|"tool use, streaming, retries, fallback model"| LLM[("Anthropic API")]
  REPO --> DB[("SQLite in dev, PostgreSQL in production")]
  MW -.-> REDIS[("Redis: optional shared rate limits")]
  APP -.->|"/metrics"| PROM["Prometheus"]
  APP -.->|"errors"| SENTRY["Sentry: optional"]
```
Layers are strict: routes parse and shape, services hold logic, only the repository touches the database. Details and decisions: [docs/03-architecture.md](docs/03-architecture.md), [docs/04-decisions.md](docs/04-decisions.md).

| Area | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| AI | Anthropic API (tool use, streaming), versioned prompt files, deterministic evals |
| Frontend | React 18, TypeScript, Vite, hash routing, no UI library |
| Data | SQLite (development), PostgreSQL (staging and production), optional Redis |
| Quality | pytest, hypothesis, vitest + Testing Library, Playwright, ruff, mypy |
| Operations | Docker, Docker Compose, GitHub Actions, Render blueprint, Prometheus, Sentry |

## Quick start
**Requirements:** Python 3.12. Node 22 only if you build the UI yourself.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
(cd frontend && npm ci && npm run build)    # skip if frontend/dist already exists (the zip includes it)
python -m scripts.seed                       # optional: creates demo@example.com / demo-password-123 (local use only)
uvicorn app.main:app --reload                # open http://localhost:8000
```
Sign in with the demo account (or create one), open **Forge**, enter a theme, and watch the quest appear. If you are signed out right after signing in (Safari does not keep `Secure` cookies on plain http), start the server with `QF_COOKIE_SECURE=0`.

**Use the real model:** `export ANTHROPIC_API_KEY=sk-ant-...` before starting. Every setting is listed in [.env.example](.env.example).

**With Postgres and Docker:** copy `.env.example` to `.env`, set `POSTGRES_PASSWORD` and `ANTHROPIC_API_KEY`, then `docker compose up --build`. See [docs/11-deployment.md](docs/11-deployment.md).

**Hot-reload UI:** run the backend as above, then `cd frontend && npm run dev` (http://localhost:5173, API calls are proxied to port 8000).

## Project layout
```
app/            backend: main.py, routes/, services/ (llm, prompts, safety, jobs...), repository.py, middleware.py
app/prompts/    versioned prompt files (quest.v1.md, code.v1.md)
migrations/     Alembic migrations (SQLite and PostgreSQL)
frontend/       React app, unit/flow tests (src/), Playwright specs (e2e/)
evals/          quality evals: dataset, scorers, runner, comparison and thresholds
scripts/        seed, export, migrate, smoke test, backups, API reference generator
tests/          backend tests (API, security, observability, Postgres, deploy files, docs)
docs/           design docs, API reference, runbooks (start at docs/README.md)
Dockerfile, docker-compose.yml, render.yaml, .github/   build, run and deploy
```

## Everyday commands
| Command | What it does |
|---|---|
| `make install` | Install runtime and development dependencies |
| `make run` | Start the API with auto-reload |
| `make check` | Lint, type check and the backend tests with the coverage floor |
| `make test-ui` | Frontend unit and flow tests |
| `make test-pg` | The whole backend suite on a throwaway real PostgreSQL (no Docker needed) |
| `make audit` | Dependency vulnerability scan (Python and npm) and secret scan |
| `make evals-sim` | Exercise the eval harness without calling a model |
| `make migrations-roundtrip` | Migrate up, down and up again |
| `make ci` | Everything CI runs locally, except browser and Docker steps |
| `python -m scripts.migrate` | Apply database migrations (the production release step) |
| `python -m scripts.smoke URL` | Smoke test a running deployment |
| `python -m scripts.export_openapi` | Regenerate the API reference |
| `python -m evals.run --provider live` | Run the quality eval against the real model (costs money) |

## Documentation
Start with [docs/README.md](docs/README.md). Most useful: [API reference](docs/12-api-reference.md) · [security](docs/08-security.md) · [testing and evals](docs/09-testing.md) · [observability](docs/10-observability.md) · [deployment](docs/11-deployment.md) · [what is left to do](docs/13-open-items.md) · [demo script and write-up](docs/14-demo-and-writeup.md).

## Status
Version 1.0.0. Verified by running it: the backend and frontend test suites (including on a real PostgreSQL), migrations, backups and restore, the smoke test against a live server, dependency audits and the production UI build. **Not yet verified** because the build environment had no Docker, GitHub or API key: the container image and compose stack, the CI and deploy workflows (including the browser tests), the Render blueprint, and any live-model quality numbers. The exact list and how to check each item is in [docs/13-open-items.md](docs/13-open-items.md).

No license file is included: choose one before publishing. Report security issues as described in [SECURITY.md](SECURITY.md).
=======


