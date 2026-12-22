# Bustoken Overview

[简体中文](../项目说明文档.md) | **English**

Version **1.12.10**. These guides describe the code and locked dependencies in this repository.

## Purpose

Bustoken centralizes enterprise AI supply, model proxying, internal quota governance, usage accounting and actual monetary cost. Enterprises hold official provider accounts; departments, projects and employees receive scoped platform keys. Each request can be traced to its owner, model, upstream attempt, normalized usage, quota consumption and cost evidence.

It serves internal organizations that need tenant isolation and explainable budgets and finances. Starting the software does not automatically create usable model access: credentials, mappings, prices, routing and budgets remain explicit setup work.

## Business objects

| Object | Role |
| --- | --- |
| Enterprise | Owns organization, supply, quotas, pricing and financial settings |
| Department/project/user | Defines usage ownership and permission scope |
| Provider/account/credential | Enterprise upstream configuration and encrypted authentication |
| Pool/membership/collection routing | Defines eligible accounts and selection policy |
| Enterprise collection/source/alias | Unifies identity, usage dimensions and client model names |
| Platform key | Owner-scoped authorization with protocol, budget and expiry controls |
| Upstream subscription product/version | Provider fixed fee, native allowance, cycle and evidence terms; not Bustoken commercial edition licensing |
| Request/attempt/usage | Logical request and actual upstream/normalized facts |
| Cost/statement/adjustment | Monetary accrual, reconciliation and traceable differences |

## Separate ledgers

Governance handles QUOTA-EQ allocation, reservations and settlement. Accounting stores request/attempt/usage facts and frozen pricing evidence. Costing values those facts with actual contracts, financial FX and subscription allocations, then reconciles formal statements.

Provider balances and time windows are availability observations. Window percentages or dollar-equivalent estimates are not cash ledger entries. Financial adjustments do not rewrite token usage or internal quota consumption.

## Current capabilities

- Enterprise-owned provider presets and CRUD, provider accounts, default/custom pools, API keys, selected OAuth integrations and local inference.
- OpenAI Chat, OpenAI Responses and Anthropic Messages proxy routes, subject to actual adapter/provider/model support.
- Department and project budgets, rate limits, cycles, queues and approvals. An enterprise owner or system administrator activates a project, the project manager allocates quota to departments and department administrators handle [employee keys and quota requests](manual.md).
- Enabled enterprise collections, explicit sources, aliases, native pricing and routing, with simulation and frozen evidence.
- A unified model/provider workspace for drafts, preview/apply receipts, account synchronization, model discovery and readiness checks.
- Provider-owned supply rows, catalog and pricing-rule views now enter the workspace with the correct provider context; peak/off-peak rates have a separate view/edit entry, and PAYG drafts use enterprise/provider-scoped provider and account search.
- PAYG dimension costs, standard fixed subscriptions, REQUEST/CREDITS subscriptions, enterprise FX, statement matching and total settlement.
- OpenCode Go multi-window observations and rebinding; local Ollama diagnostics, model discovery and review.
- Request and management audit, input masking/detection/review, SLA, alerts, exports, archival, branding and SSO configuration.
- A separate durable Poller for probes, recovery, compensation, audit and lifecycle tasks.

## Implementation boundaries

Standard subscriptions publish in their native currency without governance conversion, but do not create token governance prices. Current gateway pricing requires native provider rules; an old enterprise catalog alone is insufficient.

Model discovery only produces sourced candidates; it is not approval or publication. Readiness requires a real platform key and a stable `remote_model_id` accepted by the upstream. Input safety does not imply implemented output filtering or compliance certification. Reconciliation requires formal evidence and complete periods, not rounded dashboard estimates.

There is no bundled one-step Compose deployment. API and Poller run separately. Source defaults and capability descriptions do not establish effective host settings; verify configuration, schema and external readiness against actual deployment receipts.

Approvals, SSO and notifications have Python implementations. Record real-system results per environment under [integration acceptance](operations/integration-acceptance.md); old batch results do not establish universal readiness.

## Technology and repository

Backend: Python 3.12+, FastAPI, SQLAlchemy 2, Pydantic, MySQL, Redis and httpx. Frontend: Vue 3, Element Plus, Pinia, Vue Router, Vue I18n and Vite. [Project metadata](../../pyproject.toml) declares AGPL-3.0.

| Path | Contents |
| --- | --- |
| app/main.py, bootstrap.py, poller.py | API, initialization and background entry points |
| app/domains | Eleven business domains |
| app/core, utils, background | Shared runtime infrastructure |
| frontend/src | Pages, navigation, API clients, state and locales |
| docs/sql, docs/openapi | Published schema and API contracts |
| tools, test | Validation, architecture checks and regression tests |
| docs/website | Offline pages built from both Markdown languages |

## Reading paths

- First deployment: [Deployment](deploy.md) → [Manual](manual.md) → [Security](security.md).
- Development: [Architecture](architecture.md) → [Database](db.md) → [API](api.md) → [Development](dev.md).
- Finance: the manual's statement-total reconciliation workflow and the architecture's ledger boundaries.
