# bustoken documentation

[简体中文](../README.md) | **English**

Guides for self-hosting, daily use and contribution. Current application version: **1.12.10**.

| Guide | Purpose |
| --- | --- |
| [Overview](overview.md) | Features and business objects |
| [User manual](manual.md) | From enterprise setup to the first request |
| [Deployment](deploy.md) | Installation and update entry points |
| [Linux deployment](operations/linux-deploy.md) | Five roles, Nginx and configuration |
| [Normal updates](operations/manual-update.md) | Fixed-target updates preserving data |
| [Development](dev.md) | Dependencies, code locations and checks |
| [Architecture](architecture.md) | Domains and request lifecycle |
| [Database](db.md) | Tables, transactions and accounting |
| [API reference](api.md) | Authentication, model protocols and errors |
| [Security](security.md) | Identity, secrets, networking and audit |
| [Licensing](operations/licensing-lifecycle.md) | License preview, import and recovery |
| [Compiled distribution](operations/compiled-distribution.md) | Builds, integrity and source obligations |
| [Release checks](operations/local-hardening.md) | Validation scope and local prerequisites |
| [Backup and recovery](backup-recovery.md) | Independent backups and isolated restores |
| [Health checks](health-checks.md) | Role probes and diagnosis |
| [Integration acceptance](operations/integration-acceptance.md) | External system verification |
| [Resource budgets](resource-capacity.md) | Processes, connection pools and controlled load |
| [Audit alerts](operations/audit-recording-alerts.md) | Independent monitoring and incident handling |
| [Settlement recovery](operations/settlement-recovery.md) | Preserve accepted-work responsibility |

[Offline documentation](../website/index.html) · [Runtime flowcharts](../flowcharts/en/README.md) · [Authentication protection](../features/authentication-protection.en.md) · [SQL initialization](../sql/README.en.md) · [OpenAPI snapshot](../openapi/quota_eq_backend_openapi.json)

For new installations, apply the current full schema and seed only to an empty application database, then bootstrap a real administrator. Normal updates require a verified five-role baseline on 1.12.10+ and preserve data, Redis, logs, private configuration and paths. Data reset is a separate operation.

## Documentation builds

```bash
# Run in the application directory.
npm --prefix docs ci --ignore-scripts
node docs/build.mjs
node docs/build.mjs --check
npm --prefix docs/flowcharts ci --ignore-scripts
node docs/flowcharts/render.mjs
node docs/flowcharts/render.mjs --check
```

HTML and SVG are generated from Markdown, contracts and locked dependencies. Edit their sources and regenerate. Documentation checks do not replace business tests or deployment acceptance.
