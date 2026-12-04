# Changelog
## 1.0.0 (2026-11-21)
First complete release.
### Added
- **Quests:** generation by schema-validated tool call with a repair attempt; background jobs with polling; editing with version history, revert, trash and restore; conflict detection.
- **Code:** engine code from a quest (Unity C#, Godot GDScript, Unreal C++, JavaScript) and a streaming code assistant with saved sessions.
- **AI reliability:** versioned prompts, retries with backoff, fallback model, response cache, token and cost tracking, input and output safety checks with a leak canary.
- **API:** `/api/v1` with a uniform error format, request ids, pagination and filters, idempotency keys, generated reference (`docs/12-api-reference.md`).
- **Accounts and security:** cookie sessions, per-user data, CSRF guard, CSP and security headers, rate limits, daily AI quota, account deletion.
- **Frontend:** React + TypeScript UI (sign in, forge, library, editor, assistant, admin operations page).
- **Operations:** JSON logs with request ids, Prometheus metrics, liveness and readiness probes, optional Sentry, PostgreSQL support, migration release step, backup and restore scripts, smoke test.
- **Delivery:** Dockerfile, Docker Compose, GitHub Actions (CI, deploy, live evals), Render blueprint, Dependabot.
- **Quality:** backend, property, security, Postgres and documentation tests; frontend flow tests; Playwright specs; an eval harness (44 prompts).
### Known limitations
See [docs/13-open-items.md](docs/13-open-items.md): no live-model eval numbers yet, no real-browser run, container and CI definitions not yet executed, no email verification or password reset.
