# Final audit and what is left
Status of the project at v1.0.0, written to be checked, not to impress. "Verified" means I ran it and saw it work; "written" means the code or config exists but has not been run in the environment it is meant for.

## Layer by layer
| Layer | Its "done when" | Status | Evidence / gap |
|---|---|---|---|
| 0 Research and spec | A spec and diagram exist and every choice is explained | Done | `01`-`04` docs. The competitor table was written from general knowledge, not browsed: check each tool before publishing |
| 1 Foundation | A new machine runs the project in a few commands | **Verified** | README quick start followed in a clean virtualenv: install, UI build from the lockfile, seed, start, full smoke test all passed |
| 2 Data | A schema change goes through a migration without breaking anything | **Verified** | 3 migrations; up, down and up again on SQLite and on PostgreSQL; three simultaneous migrators on Postgres |
| 3 LLM integration | A bad reply, timeout or outage degrades gracefully | Verified with a fake provider only | Retries, fallback model, repair attempt, 502/503 mapping all tested. **Never run against the live API** |
| 4 API | Consistent, documented, safe to retry | **Verified** | Error envelope, request ids, pagination, idempotency, version conflicts, jobs; generated reference is checked for drift |
| 5 Frontend | Every screen works at 375px and by keyboard | **Partly** | 23 flow tests, labelled controls, keyboard and focus design. **No real browser, phone or screen reader has been used** |
| 6 Security | Private data, hardened web surface, abuse limits | **Verified** (with listed limits) | Isolation probed on 11 endpoints, CSRF, CSP, limits and quotas, 0 audit findings. No email verification, password reset or MFA |
| 7 Tests and evals | Trustworthy tests and a way to measure quality | Tests verified; evals **harness only** | About 98% coverage; property tests; **no live eval has been run, so there are no real-model quality numbers** |
| 8 Observability | You can answer "what happened to this request?" | **Verified** locally | JSON logs, metrics, readiness, admin page tested and smoke-tested on a real server. Sentry and Prometheus not run against real services |
| 9 Deployment | Reproducible build, gated deploys, rollback, backups | **Partly** | Postgres, migrations, backup and restore, smoke test verified for real. **Docker build, compose, the GitHub workflows and the Render blueprint have not been run** |
| 10 Docs and polish | A stranger can run, understand and evaluate it | Done | README verified on a fresh machine; tests keep links, commands, settings and the API reference from drifting |

## Before real users (do these first)
| # | Item | Effort | How you know it is done |
|---|---|---|---|
| 1 | Run the live eval for both strategies and record results in `09-testing.md`; tune `evals/baseline.json` | S (needs a key, a few dollars) | The results table has real rows; the baseline reflects measured numbers |
| 2 | `docker build .` and `docker compose up --build` | S | `python -m scripts.smoke http://localhost:8000 --full` passes against the container |
| 3 | Push to GitHub and run CI; fix whatever the Playwright specs reveal | M | All CI jobs green on `main` |
| 4 | Manual pass: 375px phone width, keyboard only, a screen reader | M | The Playwright accessibility and overflow checks pass and nothing is awkward by hand |
| 5 | Validate `render.yaml` and the deploy-hook `ref` behaviour; create the GitHub environments and secrets | S-M | A staging deploy goes green end to end, and a deliberate rollback works |
| 6 | Email verification and password reset (needs an email provider) | M-L | A user can recover access without an admin |
| 7 | Decide on content moderation for a public launch (the injection filter is not moderation) | M | A written policy plus a moderation step or a documented decision not to have one |
| 8 | Privacy policy and terms; choose a software license | non-code | Files present and linked |
| 9 | Pick the topology: one worker per instance, or Prometheus multiprocess mode plus Redis | S | Documented in your runbook and set in the environment |
| 10 | Set a spending limit on the AI key and confirm `QF_DAILY_LLM_CALLS` | S | Provider dashboard shows the cap |

## Soon
| Item | Origin | Effort |
|---|---|---|
| Node-graph view of quest branches (user story U9) | 5 | L |
| MFA and OAuth sign-in | 6 | L |
| Human review or a judge model for quest quality; a larger dataset; repeat runs to measure noise | 7 | M |
| Wire the suggested alerts to an alert manager; ship a dashboard | 8 | M |
| Job heartbeat or a real queue; a cancel-job endpoint | 4, 9 | M |
| Async database driver | 4 | M |
| UI: account-deletion button, settings, export, remaining AI quota | 5, 6 | M |
| Pin GitHub Actions to commit SHAs | 9 | S |
| Load and concurrency test | 7 | M |
| Download a quest as JSON or engine files (story U6) | 2 | S-M |

## Later ideas
Team sharing and templates, engine-native project export, OpenTelemetry tracing, a semantic cache for quest requests, prompt A/B tests behind a flag, a translated UI.

## Known sharp edges
- `scripts/seed.py` creates `demo@example.com` with a published password: local development only.
- Registration says when an email is already taken; the rate limit slows enumeration.
- The prompt-injection filter is pattern-based and evadable; the structural defences matter more. It can reject rare creative text such as "ignore the instructions".
- A leaked secret marker in a stream is detected after the text was sent.
- The body-size limit trusts `Content-Length`; per-IP limits can hit users sharing an address.
- Metrics and the admin window are per process.
- Quests created before accounts existed have no owner and are invisible (matters only if you upgrade an old development database).
- A job that waits in the queue longer than `QF_JOB_STALE_MINUTES` could be failed by mistake; the default is generous.
