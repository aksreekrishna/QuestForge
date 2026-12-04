# Demo script and write-up
## What this project demonstrates
**LLM integration done carefully:** forced tool calls validated against a schema with a repair attempt; versioned prompts; retries with backoff and a fallback model; streaming over SSE; response and prompt caching; token and cost tracking; input and output safety checks including a leak canary; an eval harness with deterministic scoring and regression thresholds.
**API and full-stack craft:** a documented REST API (uniform errors, request ids, idempotent writes, optimistic concurrency, pagination, background jobs), cookie-session auth with per-user isolation, a typed React client, and operations (logs, metrics, readiness, migrations, backups, CI/CD definitions).
**What it does not demonstrate (yet):** real-model quality numbers (no live eval has been run), behaviour under load, real users, or a verified container and CI run. Say so; it is a strength to know the gaps (see [13-open-items.md](13-open-items.md)).

## Prepare (5 minutes)
1. `python -m scripts.seed` and start the app. Optional: `QF_ADMIN_EMAILS=demo@example.com` so the demo account can open the Operations page.
2. Decide: demo mode (free, canned text) or live (`ANTHROPIC_API_KEY`; costs cents). With demo mode, say that the replies are canned and the structure and plumbing are real.
3. Have a terminal ready, in the project folder, and the README architecture diagram open.

## The 3-minute demo
| Time | Do | Say |
|---|---|---|
| 0:00 | Show the architecture diagram | "A designer describes a quest, the model returns structured data I validate, and the same data becomes engine code." |
| 0:20 | Sign in, open **Forge**, enter "smugglers in a drowned city", level 12, Forge quest | "This runs as a background job I poll. The model must call a tool whose schema comes from my Pydantic model; invalid output gets one repair attempt, then a clear error." |
| 1:00 | In the editor change the title, add a branch, **Save**, open **History**, revert | "Every save is a version. Two tabs editing the same quest get a conflict instead of silently overwriting." |
| 1:30 | **Generate** code for Godot | "Streamed over server-sent events. Output is rendered as text, never HTML, so model output cannot inject markup." |
| 2:00 | **Assistant**: ask for a coyote-time jump; press Stop; reload the page | "Chats are saved per user; prompts are versioned files, and replies are checked for a secret marker so a prompt leak is blocked." |
| 2:20 | Terminal: `make check`, then `python -m evals.run --provider simulated` | "150+ tests at about 98% coverage, also run on a real Postgres. The eval harness scores 44 fixed prompts; I have not yet run it against the live model, so I am not claiming quality numbers." |
| 2:45 | Open `/api/ready`, `/metrics` (with the token) or the Operations page | "Request ids tie logs, errors and the UI together; metrics cover AI outcomes, tokens, retries and rate limits." |
| 2:55 | Close | "What is left is listed honestly in the repo: live eval, a real browser pass, and running the container and CI for the first time." |

## Five-minute deep dive (pick what the audience cares about)
- **LLM layer:** `app/services/llm.py` (retries, fallback, tool use, streaming), `app/prompts/`, `docs/05-llm-layer.md`.
- **Evals:** `evals/` and `docs/09-testing.md`: deterministic scorers, why first-attempt validity is measured separately from the repair loop, why simulated results are never quoted.
- **API design:** `docs/06-api.md`, `docs/12-api-reference.md`: idempotency keys, version conflicts, error codes.
- **Security:** `docs/08-security.md` and `tests/test_security.py`: one test probes 11 endpoints as a second user.
- **Operations:** `docs/10-observability.md`, `docs/11-deployment.md`: migrations as a release step, backups that are restore-tested.

## Questions you should expect, and honest answers
| Question | Answer |
|---|---|
| Why tool use instead of asking for JSON? | A forced tool call constrains the output to a schema, so parse failures should be rarer. The harness measures first-attempt validity for both approaches, but I have not run it live, so I will not claim a number yet |
| How do you know the quests are good? | I measure structure (valid schema, objective count, difficulty band, branches, no markup, on-theme). Creativity needs a human or a judge model; that is on the list |
| What happens when the model is down? | Transient errors are retried with backoff, then a fallback model is tried, then the user sees a clear 503; job state is stored so the UI can show the failure |
| How do you stop abuse and runaway cost? | Per-IP write limits, stricter limits on sign-in, a daily AI quota per user, size caps, and a spending limit on the key (to set) |
| How do you prevent prompt injection? | Layered: input normalization and phrase detection, user text wrapped as data with angle brackets neutralised, no tools in chat, output checks and a leak canary. It is defence in depth, not a guarantee |
| Why cookies and not JWTs? | HttpOnly cookies cannot be read by scripts and server-side sessions are revocable; CSRF is handled with SameSite plus an Origin check |
| Can it scale? | The database, sessions and jobs are shared, so more instances work; rate limits need Redis, and metrics are per instance. Not load-tested |
| What would you do next? | The first ten items in `13-open-items.md`, starting with the live eval and the first real CI and container run |

## Accurate resume or portfolio bullets
Use only what you have verified. After you have run the container and CI once, you may add them.
- Built a full-stack LLM application (FastAPI, React and TypeScript, PostgreSQL) that generates schema-validated game quests with Anthropic tool use, retries, a fallback model, streaming and cost tracking.
- Designed a REST API with idempotent writes, optimistic concurrency, background jobs, per-user isolation and a uniform error contract, with a generated API reference that is checked for drift.
- Hardened the service: cookie sessions, CSRF and CSP, rate limits and per-user AI quotas, prompt-injection defences, and dependency and secret scanning; verified by a 150+ test suite (about 98% coverage) that also runs against PostgreSQL.
- Built an LLM evaluation harness (44 prompts, deterministic scorers, regression thresholds) and structured logging, metrics and readiness probes.

## One-paragraph write-up
QuestForge started as a prototype and was built up layer by layer: spec, foundation, data, LLM integration, API, frontend, security, testing and evals, observability, and deployment. The main lesson was that the model call is the small part: most of the work is making its output safe to depend on (validation, retries, limits, evaluation) and making the system around it predictable (clear errors, tests that fail loudly, logs you can follow). Several bugs were caught by tests written for later layers, which is the strongest argument for writing them. The honest gaps are the live-model evaluation, a real-browser pass, and the first container and CI run.
