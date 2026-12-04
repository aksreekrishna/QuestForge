# Layer 3: LLM integration
## What each piece does
| Concern | Implementation | Where |
|---|---|---|
| Versioned prompts | `app/prompts/<name>.<version>.md`, chosen with `QF_PROMPT_VERSION` | services/prompts.py |
| Structured output | Forced tool call (`submit_quest`) whose schema comes from the Pydantic `Quest` model, then validated; one repair attempt feeding the error back | services/llm.py |
| Failure path | Typed errors: 503 unavailable, 502 invalid output or provider rejection; safe messages only, details go to logs | services/errors.py, main.py |
| Timeouts, retries | SDK retries off; own loop with exponential backoff and jitter on connection, rate-limit and 5xx errors | llm.py |
| Fallback model | After the primary exhausts its retries, one more round on `QF_FALLBACK_MODEL` | llm.py |
| Streaming resilience | Retry only before the first token; after that the user gets an `error` event and can resend | llm.py |
| Context management | Oldest turns dropped to fit `QF_CONTEXT_BUDGET` (about 4 characters per token); always starts on a user turn | services/context.py |
| Usage and cost | Tokens per call recorded; `GET /api/usage`; streamed `usage` event; cost only if prices are set | services/usage.py |
| Response cache | Quest results cached by prompt version, model, theme, level, tone (TTL + LRU); `fresh: true` bypasses | services/cache.py |
| Prompt caching | System prompt marked cacheable. The provider only caches prompts above a minimum length, so short prompts will not hit | llm.py |
| Safety | Control characters stripped; common instruction-override phrases rejected in theme/tone; user text wrapped in tags the prompt treats as data; output checked for markup and prompt leakage | services/safety.py |

## Honest limits
- Tested against a fake provider only. Run one live pass with a real key before relying on it, especially the tool schema with `$defs`.
- The injection filter is a regex list and is easy to evade. It is a first barrier; the stronger defences (normalization, tag neutralization, canary, output checks) are described in `08-security.md`.
- This is not content moderation. For a public launch, add a moderation service or classifier.
- Token estimates are a heuristic. Cost is approximate and ignores cache discounts.
- The cache is per-process memory and is lost on restart.
- Concurrent identical requests are not de-duplicated.

## Decision update
D4 resolved: tool use replaces "JSON only" prompting. Layer 7 evals should compare validity rates between the two if you want evidence.
