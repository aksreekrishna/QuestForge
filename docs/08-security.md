# Layer 6: Security
## Threat model (what we defend against)
| Threat | Control | Where |
|---|---|---|
| Reading or changing another user's data | Every query is scoped by `user_id`; foreign ids return 404 (not 403, so existence is not revealed) | repository.py, tested in test_security.py |
| Stolen or guessable sessions | 256-bit random token in an HttpOnly, SameSite=Lax, Secure cookie; only a SHA-256 of it is stored; new token per login; logout and expiry revoke it | routes/auth.py, deps.py |
| Weak or leaked passwords | scrypt with per-user salt (N=32768), constant-time compare, minimum length 10, blocks repeated-character, common and email-derived passwords | services/auth.py |
| Account enumeration at login | Same error and same hashing work for unknown email and wrong password | routes/auth.py |
| Brute force and spam | Per-IP limits on writes (20/min) and a stricter one on sign-in/sign-up (10/min); `Retry-After` on 429 | middleware.py, ratelimit.py |
| Runaway AI cost | Daily AI-call quota per user, per-user and global job caps, body size limit, prompt/context caps | deps.py, jobs.py |
| CSRF | SameSite=Lax cookie plus an Origin / Sec-Fetch-Site check on every write | middleware.py |
| XSS and clickjacking | Strict CSP (no inline script), `X-Frame-Options: DENY`, `nosniff`, no `dangerouslySetInnerHTML`, markup in model output rejected | middleware.py, frontend |
| Prompt injection (direct) | Phrase detection after Unicode normalization (zero-width and full-width tricks), user text wrapped in tags the prompt treats as data, angle brackets neutralized so tags cannot be closed | services/safety.py |
| Prompt injection (stored/indirect) | Stored quest text is passed as tagged data with `<` escaped | routes/quests.py |
| System prompt leakage | Secret canary in every system prompt; output containing it is rejected (quests) or cut off (streams) | services/llm.py |
| API key exposure | Key only in server env; `Settings` hides it from repr and logs; scanner and tests check source, docs and the built UI | config.py, scripts/scan_secrets.py |
| Vulnerable dependencies | Versions pinned; `make audit` runs pip-audit, npm audit and the secret scan | Makefile |
| Data retention | `DELETE /auth/me` removes the account and everything it owns (cascades) | routes/auth.py |

## Audit results (this run)
- `pip-audit` first reported 14 advisories, all in starlette 0.38.6 (pulled in by the old FastAPI pin). Upgrading to FastAPI 0.165.0 / Starlette 1.10.0 cleared them (see the final pip-audit line in the delivery notes).
- `npm audit` first reported 6 (2 critical) in dev tooling only (vite, vitest, esbuild, tinypool); none ship in the browser bundle. Upgrading to vite 8, vitest 5 and plugin-react 6 gave 0 vulnerabilities. All tests and the build pass on the new versions.
- Audits reflect advisory databases on the day they were run. Re-run `make audit` regularly (CI runs it on every push).

## Settings that matter in production
`QF_COOKIE_SECURE=1`, strong `QF_SCRYPT_N`, `QF_REDIS_URL` when running more than one worker, `QF_TRUST_PROXY=1` only behind a proxy that sets `X-Forwarded-For`, `QF_ADMIN_EMAILS`. Serve over HTTPS; HSTS is sent automatically when the request is HTTPS.

## Honest limits and residual risks
- **No email verification, password reset or MFA, and no OAuth.** Those need an email service or identity provider. Until then a forgotten password cannot be recovered.
- **Registration reveals whether an email is taken** (409). That is a usability trade-off; the rate limit slows enumeration.
- **The injection filter is pattern-based** and can be evaded; the structural defences (tagged data, no tools in chat, canary, output checks) matter more. It may reject rare creative text such as "ignore the instructions".
- **Canary detection in streams is after the fact:** text already streamed cannot be recalled, so a partial prefix could reach the user before the block.
- **The body limit trusts `Content-Length`;** chunked uploads without it are not capped here. Also cap at the reverse proxy.
- **Per-IP limits** can hit many users behind one shared address and can be bypassed by rotating IPs. The daily quota per account is the stronger cost control.
- **Redis limiting was tested with a fake client only** and fails open (with a warning) if Redis is down.
- **CSP:** `/docs` and `/redoc` use a looser policy because Swagger UI needs it; disable them in production if you do not need them.
- **Data from before Layer 6 has no owner** and is no longer visible. Assign it with SQL or re-seed (`python -m scripts.seed` creates a demo account with a published password; use it for local development only).
- **Not run here:** gitleaks (config added to pre-commit), a real browser session against the HTTPS cookie flow, and any penetration test. Treat this as a solid baseline, not a certification.
