# Layer progress
- [x] Layer 0: research, spec, architecture, decisions
- [x] Layer 1: foundation (package layers, config, lint, types, Makefile); verified on a fresh machine
- [x] Layer 2: data (SQLAlchemy, Alembic, versions, soft delete, seed, export)
- [x] Layer 3: LLM (tool use, retries, fallback, trimming, usage, cache, safety); tested with a fake provider, not the live API
- [x] Layer 4: API (v1, error shape, request ids, pagination, edit/versions/trash, chat sessions, idempotency, jobs, OpenAPI, CORS)
- [x] Layer 5: frontend (React + TypeScript, design tokens, 6 screens, accessibility basics); graph view and manual device checks still open
- [x] Layer 6: security (accounts, isolation, CSRF, CSP, rate limits, quotas, injection defence, audits)
- [x] Layer 7: testing and evals (coverage, property tests, UI flow tests, eval harness); live eval run and Playwright run still open
- [x] Layer 8: observability (JSON logs, Prometheus metrics, readiness, admin page, Sentry-ready)
- [x] Layer 9: deployment (Postgres, migrate step, backups, Docker, compose, CI, deploy, smoke test); image build, CI run and Render apply not run
- [x] Layer 10: docs and polish (README verified on a fresh machine, generated API reference, drift tests, final audit)

The honest status of each layer, with evidence and the prioritized to-do list, is in [13-open-items.md](13-open-items.md).
