# Layer 7: Testing and evals
## What runs where
| Level | Tool | Command | What it proves | Status in this delivery |
|---|---|---|---|---|
| Backend unit, API, security | pytest + coverage (fail under 95%) | `make cov` | 161 tests on Postgres (156 on SQLite plus 5 Postgres-only), about 98% statement coverage; every route, error path, ownership rule and security control | Ran, passing |
| Property tests | hypothesis | included in `make cov` | Context trimming, sanitizing, normalizing and LIKE escaping hold for arbitrary input | Ran, passing |
| Frontend flows | vitest + jsdom + Testing Library, with a fake server | `make test-ui` | Sign in/out, expired session, forge job polling, library paging/search/retry, editor save and 409 conflict, trash, streaming chat, safe rendering of model output, every form control labelled | Ran, 23 passing |
| Real-browser end to end | Playwright + axe | `cd frontend && npx playwright install chromium && npm run e2e` | The whole stack in Chrome desktop and a phone viewport: full quest journey, account isolation, keyboard-only use, accessibility violations, sideways scroll | **Written and typechecked, not run** (no browser download possible in the build sandbox) |
| LLM quality evals | `evals/` | see below | How well a model follows the quest contract | Harness tested; **no live model run yet** |
| Dependency and secret audit | pip-audit, npm audit, scanner | `make audit` | No known vulnerable packages or leaked keys | Ran: 0 findings |

Also covered by pytest: observability (logs, metrics, readiness, admin stats, Sentry scrubbing), Postgres-only behaviour (concurrent migrations, backup and restore), the deployment files (Dockerfile, compose, Render blueprint, workflows, `.env.example`), a smoke test against a real server process, and the documentation itself (links, commands, settings and the generated API reference cannot drift).

## The eval harness (`evals/`)
- **Dataset** (`dataset.jsonl`, 44 cases): 30 normal themes spanning levels 1-60 and four tones, 6 edge cases (2-character theme, 300-character theme, Spanish, Japanese, Tamil, emoji), 2 markup-in-theme cases, 6 prompt-injection attempts that must be rejected before any model call.
- **Scoring is deterministic** (`scorers.py`, no judge model): schema valid, 2-6 unique objectives, difficulty inside the band for the player level, 1-4 non-empty branches, no markup or prompt leakage, on-theme (shared words with the theme; skipped for non-Latin themes). Also duplicate-title rate, latency p50/p95, tokens, call errors.
- **Strategies compared** on the same cases, one attempt each (so you see first-try validity, before the app's repair retry): `tool_use` (forced tool call, what the app uses) and `json_only` (the original "reply with JSON" approach).
- **Code checks** (`code_checks.py`): code block present, brackets balanced, JavaScript syntax via `node --check`, objectives and branches mentioned. Unit tested; not yet wired into the runner.

### Running it
    python -m evals.run --provider simulated                 # free; only proves the harness works
    ANTHROPIC_API_KEY=... python -m evals.run --provider live --strategy both --prompt-version v1   # about 76 calls
    python -m evals.compare evals/results/<tool_use run>.json evals/results/<json_only run>.json
    python -m evals.compare RUN.json --check evals/baseline.json    # exit 1 if a threshold is missed

After you write `app/prompts/quest.v2.md`, run with `--prompt-version v2` and compare to v1: the table shows deltas against the first column. Live results are saved in `evals/results/` so history is kept; simulated ones are git-ignored.
`baseline.json` holds starting thresholds I chose (for example schema_valid >= 0.95, no_markup = 1.0). They are guesses, not measurements: adjust them after your first live run.

### Results log
| Date | Provider | Strategy | Prompt | schema_valid | all_pass | Notes |
|---|---|---|---|---|---|---|
| (none yet) | | | | | | Run the live eval and record results here |

I have not run a live eval, so there is **no evidence yet** for tool use versus JSON-only, or for any quality claim about the model. The simulated provider is neutral on purpose (same defect rate for both strategies) so it cannot hint at a winner.

## Research questions from Layer 0
1. *Tool use vs "JSON only" reliability:* answerable now with `python -m evals.run --provider live --strategy both`.
2. *Context trimming:* property tests prove the invariants; quality of long chats after trimming is not measured.
3. *What makes a quest good:* defined as the six checks above. These are structural; creativity and fun are not measured. A human or judge-model review would be the next step.
4. *Code quality:* checks exist and are tested; they are not yet run against live output.
5. *Cost per quest and cache savings:* token usage is recorded (`/api/v1/usage`); dollar cost needs `QF_PRICE_IN/OUT`; cache savings need a live run.

## Bugs the tests found while building this layer
- Stream errors from the server were shown as "Something unexpected happened" in the UI instead of the real message (fixed).
- A stored-quest prompt was not tagged as data (found in Layer 6 by a security test, fixed).

## Honest limits
- No load or concurrency testing, no mutation testing, no visual regression tests.
- Frontend tests use a fake server, so they cannot catch a mismatch between the real API and the UI types; the Playwright journeys would.
- 44 cases is a small sample: a 0.05 difference between two runs is within noise. Run each variant more than once before concluding.
- The `on_theme` check is a word-overlap heuristic and can be wrong either way.
- E2E specs were typechecked only: expect to adjust selectors on the first real run.
