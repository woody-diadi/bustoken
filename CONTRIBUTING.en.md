# Contributing

[简体中文](CONTRIBUTING.md) | **English**

Use Issues to report reproducible problems and Pull Requests to propose improvements. Follow the [security reporting process](SECURITY.en.md) for vulnerabilities.

Please follow the [code of conduct](CODE_OF_CONDUCT.en.md) in project discussions.

## Development workflow

1. Create a working branch from the current main branch and read the [development guide](ai-quota-platform-fastapi/docs/en/dev.md).
2. Describe the problem, trigger, resulting behavior and validation scope. Keep the change focused.
3. Use Python 3.12+ with hashed dependency locks, and `npm ci` for frontend and documentation workspaces.
4. Run static checks, business tests and builds appropriate to the change. Use synthetic data and isolated services.
5. Update both language versions of documentation, generated artifacts and relevant contracts when changing APIs, SQL or behavior.

## Commit privacy

Check `git var GIT_AUTHOR_IDENT` and `git var GIT_COMMITTER_IDENT` before committing. You can set your GitHub username and the `noreply` address from GitHub email settings in this repository. Co-author details in commit messages are also public.

## Maintenance rules

- `pyproject.toml` is the version authority. Subsequent releases use the `1.12.X` series.
- Supported roles are management, gateway, audit, audit-consumer and Poller.
- Normal updates preserve databases, Redis state, logs, private configuration, paths and outstanding settlement responsibility. They require a verified five-role baseline on 1.12.10+. Fresh installation and data reset are separate operations.
- Do not rewrite delivered SQL or production seeds. Register future forward migrations in `release-migrations.json`; before committing, run `python tools/check_release_version.py --base-ref <reviewed-commit>`.
- Licensing tests generate ephemeral keys. Do not add production bypasses or depend on operational issuer tools or signing keys.
- Do not commit `.env`, private keys, customer licenses, uploads, backups, raw runtime logs or real user information.
- Run checks locally by default. Maintainers can start the static, build and licensing checks manually in GitHub Actions. See the [release-check guide](ai-quota-platform-fastapi/docs/en/operations/local-hardening.md) for broader validation.

## Contribution license

Unless a file explicitly states otherwise, contributions are provided under [AGPL-3.0-only](LICENSE). Contribute only material you are authorized to share and preserve third-party copyright, licenses and provenance. No copyright assignment is required, and these contribution terms grant no additional commercial license.
