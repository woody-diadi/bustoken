# bustoken

**English** | [简体中文](README.zh-CN.md)

A self-hosted enterprise AI gateway and quota management platform built with Python / FastAPI and Vue 3. Connect model providers and manage organizations, API keys, model routing, internal budgets, usage auditing and monetary costs.

[Quick start](QUICKSTART.en.md) · [Documentation](ai-quota-platform-fastapi/docs/en/README.md) · [Development](ai-quota-platform-fastapi/docs/en/dev.md) · [Contributing](CONTRIBUTING.en.md) · [Code of conduct](CODE_OF_CONDUCT.en.md) · [Security](SECURITY.en.md)

## Features

- Organizations, departments, role permissions, optional two-factor authentication, login protection and session revocation.
- OpenAI Chat, Responses and Anthropic Messages protocols, including SSE streaming.
- Provider accounts, enterprise model collections, explicit supply sources, routing and usage-based pricing.
- Separate accounting for internal QUOTA-EQ budgets, provider balances and actual monetary costs.
- [Project quotas and employee keys](ai-quota-platform-fastapi/docs/en/manual.md) with explicit activation, department allocations, employee requests and funding approvals.
- Request auditing, durable settlement jobs, background recovery, backup and restore tools.
- Offline signed licenses with account/component checks, replacement preview and complete-document import.

## Requirements

The current version is **1.12.10**, declared in `ai-quota-platform-fastapi/pyproject.toml`.
Use Python 3.12+, Node.js 24, MySQL 8.0+ and Redis. The native deployment target is Ubuntu 24.04.
Run management, gateway, audit, audit-consumer and Poller as separate process roles.

See the [development guide](ai-quota-platform-fastapi/docs/en/dev.md) and [deployment guide](ai-quota-platform-fastapi/docs/en/deploy.md). Fresh installation uses only the current full schema and production seed on an empty database. Pre-publication migration scripts and internal archives are not distributed. Normal updates from a verified public baseline preserve data and configuration; future schema changes will register their own migrations.

## Repository layout

| Path | Purpose |
| --- | --- |
| `ai-quota-platform-fastapi/app/` | Backend domains, HTTP services and workers |
| `ai-quota-platform-fastapi/frontend/` | Vue management interface |
| `ai-quota-platform-fastapi/test/` | Unit and isolated integration tests |
| `ai-quota-platform-fastapi/docs/` | Bilingual guides, current initialization SQL, OpenAPI and offline documentation |
| `ai-quota-platform-fastapi/tools/` | Development, validation, deployment and distribution tools |
| `deploy.sh` | Empty-database installation, verified-baseline checks and normal updates |

## Request a license

The source includes the public verification key and community policy for offline use. The community edition requires no application. See [Support](SUPPORT.en.md) if the form is unavailable.

For a trial, renewal, additional accounts or components, submit the [private license request form](https://bustoken-license-requests-woody.bloomy-rat-8008.chatgpt.site/?lang=en). Leave your email address and requirements; the maintainers will contact you by email. Requests are not published as GitHub Issues.

Do not submit passwords, signing keys, license files or confidential business data. Deployment binding and delivery use a restricted channel arranged during follow-up. Submission does not automatically grant a license. Source rights follow AGPL below; runtime grants and services are agreed separately.

## License and runtime licensing

This project is licensed under **GNU AGPL v3 only**. See [LICENSE](LICENSE), [NOTICE](NOTICE) and [third-party notices](THIRD_PARTY_NOTICES.en.md). You may use, study, modify and redistribute the software under those terms. Modified versions offered over a network must comply with the corresponding-source obligations.

Runtime license documents are separate from the source license. The default Community policy allows five counted accounts across a deployment, excluding exactly one eligible active system administrator. Commercial documents declare account limits, components and validity. See the [licensing lifecycle guide](ai-quota-platform-fastapi/docs/en/operations/licensing-lifecycle.md). These product settings do not reduce AGPL rights.

Client verification source remains modifiable. Distribution packages may compile the licensing cores as extensions, but compilation or obfuscation does not keep the algorithm secret or prevent source owners from modifying it. Operational signing tools, private keys, customer licenses and runtime configuration are excluded from the public repository. Public verification keys cannot issue licenses.

## Go version outlook

A Go implementation is in development with a focus on larger deployments and higher concurrency. Follow this project for updates; feature coverage, compatibility and capacity will be documented through release notes and measured results. For the current version, see [resource budgets and capacity validation](ai-quota-platform-fastapi/docs/en/resource-capacity.md).
