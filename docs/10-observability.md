# Layer 8: Observability
## What you get
| Need | Where | How to use it |
|---|---|---|
| "What happened to this request?" | JSON logs on stdout | Every line has `request_id` (also the `X-Request-ID` header and the `request_id` in error bodies) and, once signed in, `user_id`. Search for the id a user quotes |
| "Is it up?" | `GET /api/health` | Liveness: process answers; shows version and uptime. Use for container liveness probes |
| "Can it serve traffic?" | `GET /api/ready` | Readiness: database reachable, migrations at the expected revision, rate limiter backend answers (Redis ping). 503 with per-check detail (exception class only). Does not call the AI provider, so probes cost nothing |
| "How is it behaving over time?" | `GET /metrics` (Prometheus) | Needs `QF_METRICS_TOKEN` (scraper sends a Bearer token) or an administrator session |
| "How is it behaving right now?" | `#/admin` page, `GET /api/v1/admin/stats` | Row counts, jobs by state, AI usage per task, error rate and p50/p95 for web requests and AI calls over the last 5 minutes |
| "What crashed?" | Sentry (optional) | Set `QF_SENTRY_DSN` and `pip install sentry-sdk`. Cookies, auth headers, bodies, query strings and emails are removed before sending; only the user id is kept |

## Log format
One JSON object per line (`QF_LOG_FORMAT=text` for a terminal):

    {"ts":"2026-11-20T06:20:18.577+00:00","level":"INFO","logger":"questforge.access","msg":"request","method":"POST","route":"/api/v1/quests","path":"/api/v1/quests","status":201,"duration_ms":27.8,"request_id":"0c9a0c74...","user_id":1}
    {"ts":"...","level":"INFO","logger":"questforge.llm","msg":"llm_call","task":"quest","model":"claude-sonnet-5-5","outcome":"ok","duration_ms":2310.4,"input_tokens":412,"output_tokens":240,"request_id":"0c9a0c74...","user_id":1}

- **Never logged:** request or response bodies, prompts, model replies, cookies, passwords, emails, IP addresses. Secrets that slip into a message (API keys, bearer tokens) are replaced with `[redacted]`, and keys named like `password` or `token` are masked.
- Health, readiness and metrics requests log at DEBUG so probes do not drown the log; 5xx responses log at WARNING; unhandled exceptions log a full traceback.
- `route` is the template (`/api/v1/quests/{qid}`), so logs and metrics group cleanly.
- Uvicorn's own logs are routed through the same JSON format; its access log is replaced by ours.

## Metrics catalogue
| Metric | Labels | Meaning |
|---|---|---|
| `qf_http_requests_total` | method, route, status | Requests. Unknown paths share the label `unmatched`; static files `static` |
| `qf_http_request_duration_seconds` | method, route | Time until the response starts |
| `qf_llm_calls_total` | task (quest, chat, code), model, outcome (ok, invalid, provider_error, unavailable, blocked, interrupted) | Finished AI calls |
| `qf_llm_call_duration_seconds` | task | AI call duration (whole stream for chat and code) |
| `qf_llm_tokens_total` | model, kind (input, output, cache_read) | Token usage. Cache hit rate = cache_read / input |
| `qf_llm_cost_usd_total` | model | Estimated cost; only counts when `QF_PRICE_IN/OUT` are set |
| `qf_llm_retries_total`, `qf_llm_fallbacks_total` | model / none | Transient provider errors retried; times the fallback model was used |
| `qf_quest_cache_total` | result (hit, miss) | Quest response cache |
| `qf_jobs_total`, `qf_jobs_active` | status / none | Finished background jobs; queued plus running now |
| `qf_rate_limited_total` | bucket (write, auth, llm_daily) | Requests refused by a limiter |
| `qf_auth_events_total` | event (register, login_ok, login_fail, logout, account_deleted) | Account activity |
| `qf_safety_blocks_total` | kind (input_injection, output_markup, output_leak, canary_stream) | Safety checks that fired |

## Suggested alerts (PromQL; thresholds are starting points, tune them after a week of data)
- **Errors:** `sum(rate(qf_http_requests_total{status=~"5.."}[5m])) / sum(rate(qf_http_requests_total[5m])) > 0.02` for 10 minutes
- **Slow API:** `histogram_quantile(0.95, sum by (le) (rate(qf_http_request_duration_seconds_bucket[5m]))) > 2`
- **AI trouble:** `sum(rate(qf_llm_calls_total{outcome=~"unavailable|provider_error"}[5m])) > 0` for 5 minutes; and a rise in `outcome="invalid"` after a prompt change
- **Fallback in use:** `increase(qf_llm_fallbacks_total[15m]) > 3` (the primary model is struggling)
- **Credential stuffing:** `sum(rate(qf_auth_events_total{event="login_fail"}[5m])) > 1`
- **Possible attack or abuse:** a jump in `qf_rate_limited_total` or `qf_safety_blocks_total{kind="canary_stream"}` (any canary leak deserves a look)
- **Not ready:** readiness probe failing for 2 minutes
- **Cost:** `increase(qf_llm_cost_usd_total[24h])` above your budget

## Runbook: where to look
| Symptom | First check |
|---|---|
| A user reports an error | Ask for the reference number in the red banner (the request id); search the logs for it |
| Quests failing | `qf_llm_calls_total` by outcome; `unavailable` means provider or network, `invalid` means prompt or model, `provider_error` means key or request rejected |
| Everything slow | `/api/ready` check timings, then `qf_http_request_duration_seconds` by route |
| Deployment looks wrong | `/api/ready` migrations check, version in `/api/health` |
| Spike of 429s | `qf_rate_limited_total` bucket tells you which limiter |

## Honest limits
- **Metrics and the admin rolling window are per process.** With several workers, each has its own numbers and a scrape hits one at random. Run one worker per instance, scrape every instance, or switch on Prometheus multiprocess mode before scaling out. The window also resets on restart.
- **Access-log time is time until the response starts.** For streamed answers the full duration is in the `llm_call` line and `qf_llm_call_duration_seconds`.
- **No IP addresses in logs by design** (privacy). If you need them for abuse investigations, add them deliberately.
- **No distributed tracing** (OpenTelemetry) and no log sampling; at high traffic the INFO access log is large.
- **Logs go to stdout.** Collection, retention and search are deployment concerns (see `11-deployment.md`).
- **Sentry was not run against a real project** here; the scrubbing and initialization are unit tested with a stand-in.
- **Alert rules are suggestions** and are not wired to an alert manager. No dashboards are shipped.
- **The metrics endpoint is only as private as its token.** Without `QF_METRICS_TOKEN`, only a signed-in administrator can read it, which Prometheus cannot do.
