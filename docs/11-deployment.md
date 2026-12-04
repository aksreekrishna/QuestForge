# Layer 9: Deployment and CI/CD
## The pipeline
```mermaid
flowchart LR
  PR[Pull request] --> CI[CI: lint, types, tests on SQLite and Postgres, audits, e2e, image build + smoke + scan]
  CI --> M[merge to main]
  M --> S[Deploy to staging] --> SM1[Smoke test, expects the new commit]
  SM1 --> T[Tag vX.Y.Z]
  T --> A[Reviewer approves] --> P[Deploy to production] --> SM2[Read-only smoke test]
  P -.-> DB[(Postgres)]
```
Render builds the image from `Dockerfile` and runs `python -m scripts.migrate` as a pre-deploy step; `autoDeploy` is off, so nothing ships unless GitHub Actions calls the deploy hook after CI is green.

## Environments
| | Development | Staging | Production |
|---|---|---|---|
| Database | SQLite file | own Postgres | own Postgres |
| `QF_AUTO_MIGRATE` | 1 | 0 (release step) | 0 (release step) |
| `QF_COOKIE_SECURE` | 0 or 1 | 1 | 1 |
| AI quota | default | `QF_DAILY_LLM_CALLS=50` | default or tuned |
| Deploys | manual | automatic after green CI on `main` | tag `v*` + reviewer approval |
| Smoke test | n/a | `--full` (signs up, creates a quest, deletes the account; costs a few cents) | read-only |

## Quick starts
- **Local, no containers:** `pip install -r requirements.txt -r requirements-dev.txt`, `uvicorn app.main:app --reload`, `cd frontend && npm run dev`.
- **Local Postgres tests without Docker:** `make test-pg` (starts a throwaway Postgres from the `pgserver` package).
- **Docker Compose** (Postgres + migrate + app): copy `.env.example` to `.env`, set `POSTGRES_PASSWORD` (letters and digits) and `ANTHROPIC_API_KEY`, then `docker compose up --build` and open http://localhost:8000. Optional: `--profile scale` adds Redis (set `QF_REDIS_URL=redis://redis:6379/0`); `--profile monitoring` adds Prometheus on :9090 after `printf '%s' "$QF_METRICS_TOKEN" > deploy/metrics_token`.
- **Single container with SQLite:** `docker run -p 8000:8000 -e QF_AUTO_MIGRATE=1 -e QF_COOKIE_SECURE=0 -e QF_DB=/data/qf.db -v qfdata:/data -e ANTHROPIC_API_KEY=... questforge` (the volume keeps the data).

## One-time setup on GitHub and Render
1. Render: create a Blueprint from `render.yaml` (delete the staging blocks if you want one environment). In each service set `ANTHROPIC_API_KEY` and `QF_ADMIN_EMAILS` in the dashboard. Create a **deploy hook** per service.
2. GitHub, Settings, Environments: create `staging` and `production`. On `production` require a reviewer. Add environment **secrets** `RENDER_STAGING_HOOK` / `RENDER_PRODUCTION_HOOK` (the hook URLs; they let anyone who has them trigger a deploy, so treat them as secrets) and **variables** `STAGING_URL` / `PRODUCTION_URL`.
3. GitHub, repository secret `ANTHROPIC_API_KEY` for the live eval workflow (use a key with a spending limit).
4. Branch protection on `main`: require the CI jobs `backend`, `frontend`, `security`, `e2e`, `image`.
5. Enable Dependabot alerts (the config is in `.github/dependabot.yml`).
6. Install the git hooks locally: `pre-commit install` (includes the gitleaks secret scan).

## Secrets: where they live and how to rotate them
| Secret | Lives in | Rotate by |
|---|---|---|
| `ANTHROPIC_API_KEY` | Render env (and GitHub secret for evals) | Create a new key, update the env var, redeploy, revoke the old key |
| Database password / URL | Render (managed) or `.env` for Compose | Rotate in Render; Compose: change `POSTGRES_PASSWORD` and recreate the volume or `ALTER USER` |
| `QF_METRICS_TOKEN` | Render env (generated) and your scraper | Regenerate, update the scraper, redeploy |
| Deploy hooks | GitHub environment secrets | Regenerate the hook in Render and update the secret |
| Sentry DSN | Render env | Rotate in Sentry if leaked; low sensitivity |
| User sessions | database | There is no signing key. To log everyone out: `DELETE FROM auth_sessions;` |
Nothing secret is in the image or the repository: a test checks the Dockerfile, compose file and blueprint, and the secret scanner runs in CI and pre-commit.

## Migrations: the rules
1. Migrations run **before** the new version starts (`scripts.migrate`, Render pre-deploy, or the Compose `migrate` service). With `QF_AUTO_MIGRATE=0` an app that finds the wrong schema refuses to start instead of serving errors.
2. Concurrent migrators are safe on Postgres (advisory lock; tested with three processes at once).
3. **Expand then contract:** the previous release must keep working against the new schema. Add columns as nullable or with defaults, deploy code that uses them, and only in a later release drop or rename what is no longer used. Never rename or drop a column in the same release as the code change.
4. A migration that is not backward compatible needs a maintenance window and a fresh backup first.

## Rollback
| Situation | Action |
|---|---|
| Bad release, schema unchanged or only expanded | Run the Deploy workflow by hand with `environment=production` and `ref=<previous good commit>`, or use Render's one-click rollback. The old code runs fine on the newer schema (rule 3) |
| Bad migration | Restore from the latest backup (below) into a new database, point the service at it. Use `alembic downgrade -1` only for a migration you wrote to be reversible, and only after a backup |
| Bad data change by a user or a bug | Soft-deleted quests can be restored through the API; otherwise restore a backup into a scratch database and copy rows over |
After any rollback run `python -m scripts.smoke URL --expect-release <sha>`.

## Backups and restore drills
- `scripts/backup_db.sh [dir]` makes a compressed `pg_dump`, verifies it, keeps the newest `KEEP` (default 14) and never leaves a partial file. Schedule it (cron or a Render cron job) and copy the output off the machine. Managed Postgres plans may add their own backups; check what your plan includes.
- **A backup you have never restored is a hope, not a backup.** Monthly: create an empty scratch database and run `scripts/restore_check.sh BACKUP.sql.gz SCRATCH_URL`; it prints row counts. The test suite does exactly this against a real Postgres.
- Suggested targets, not measurements: lose at most 24 hours of data (nightly backup), restore within about an hour.
- `python -m scripts.export out.json` is a separate logical export of quests with their versions.

## Running more than one instance
| Thing | Behaviour with several instances |
|---|---|
| Database, sessions, jobs, idempotency keys | Shared (Postgres): works |
| Job polling | Any instance can answer; a dead instance's jobs are failed after `QF_JOB_STALE_MINUTES` by a sweeper on the survivors |
| Rate limits | Per instance unless `QF_REDIS_URL` is set. Set it before scaling out |
| Quest response cache | Per instance (only costs a few extra AI calls) |
| Metrics and the admin rolling window | Per instance: scrape every instance (see `docs/10-observability.md`) |
| Migrations | Serialised by the advisory lock |

## What has and has not been verified
**Run for real while building this layer:** the whole test suite on SQLite and on a real PostgreSQL; three simultaneous migrators; migration downgrade and upgrade on Postgres; refusing to start on a wrong schema; backup with retention and an actual restore with row counts; the smoke script against a running server (healthy, wrong release, nothing listening); static checks of the Dockerfile, `.dockerignore`, compose file, Render blueprint, all workflows and `.env.example` (including that every setting the code reads is documented).

**Not run (no Docker or GitHub in the build environment). Validate these first:**
1. `docker build .` and `docker compose up --build`: image size, that the health check passes inside the container, that the non-root user can write `/data`.
2. The GitHub Actions workflows: YAML is valid and policy-tested, but GitHub has not run them. The **Playwright e2e job will execute the browser specs for the first time**; expect to adjust selectors. Action versions are pinned to major versions, not commit SHAs.
3. `render.yaml`: written from memory of Render's schema (plan names, `preDeployCommand`, `generateValue`). Check it with Render's blueprint validation before applying.
4. The deploy hook `ref` parameter (used to deploy a specific commit and to roll back): confirm Render supports it for your service type; otherwise deploy the branch and roll back from the dashboard.
5. The Trivy scan may flag base-image packages; decide per finding whether to fix, pin a newer base, or accept.

## Troubleshooting
| Symptom | Likely cause |
|---|---|
| App exits at start with "Database is at None, code expects ..." | Migrations have not run: run `python -m scripts.migrate` |
| `/api/ready` 503 with `migrations: MigrationsPending` | Same as above, on a running instance |
| Login works but you are signed out on the next request | `QF_COOKIE_SECURE=1` on plain http (Safari on localhost), or the proxy strips cookies |
| Every client shows the same IP / rate limits hit everyone | Behind a proxy without `QF_TRUST_PROXY=1`; or `FORWARDED_ALLOW_IPS` not set |
| 429s on sign-in from one office | Per-IP limits and a shared address; raise `QF_AUTH_RATE_PER_MIN` |
| Staging smoke test times out | The new build is not live yet or reports a different release: check Render's deploy log and the `release` in `/api/health` |
