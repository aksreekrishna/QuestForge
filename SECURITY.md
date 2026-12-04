# Security policy
## Reporting a vulnerability
Please do not open a public issue for a security problem. Report it privately to the maintainer (add a contact address or use your host's private vulnerability reporting before publishing this repository), with steps to reproduce and the affected version. You should get an acknowledgement within a few days; fixes for confirmed issues are released as soon as they are tested.

## What to expect
- The threat model, the controls in place and the known residual risks are in [docs/08-security.md](docs/08-security.md).
- Dependencies are pinned, audited in CI (`pip-audit`, `npm audit`) and updated through Dependabot.
- Secrets are never committed: `.env` is ignored, a scanner runs in CI and in the pre-commit hooks.
