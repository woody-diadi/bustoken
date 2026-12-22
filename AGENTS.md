# Repository guidance

[简体中文](AGENTS.zh-CN.md) | **English**

Read README.md, CONTRIBUTING.md and the relevant guide in ai-quota-platform-fastapi/docs before changing behavior.

- Version authority: ai-quota-platform-fastapi/pyproject.toml; use the 1.12.X release series.
- Supported process roles: management, gateway, audit, audit-consumer and poller. Do not restore the retired api/combined runtime.
- Normal deploy.sh upgrades preserve business data, Redis state, logs, private configuration, paths, permissions and accepted-request/accounting responsibility. Require a verified 1.12.10+ five-role installation. Fresh installs require empty application databases and Redis DBs.
- Never route an upgrade failure into reset-beta.sh. Reset is a separate destructive operation and requires explicit authorization for the target environment.
- Do not rewrite existing SQL, production seeds or migration manifests. Run tools/check_release_version.py against the reviewed base and affected upgrade/reset regressions before committing deployment changes.
- Tests use isolated databases and ephemeral signing keys. Never introduce production licensing bypasses, commit signing keys, customer licenses or private runtime data.
- Keep public documentation focused on installation, use, development and maintenance. Keep private delivery records and license issuance tools outside this repository and its source archives.
