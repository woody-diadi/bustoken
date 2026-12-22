# Bustoken Architecture

[简体中文](../架构设计文档.md) | **English**

Version **1.12.10**. These guides describe the code and locked dependencies in this repository.

## 1. Runtime structure

Browsers use the Vue console and a management JWT to call FastAPI `/api/v1`. Model clients use platform keys on `/v1`. The gateway selects an enterprise-owned upstream account, decrypts its official credentials server-side and dispatches through a protocol adapter. MySQL holds authoritative facts and state; Redis supports temporary authentication and coordination needs.

The separate audit consumer and business Poller share models and storage with the HTTP roles. API startup does not create tables or run business loops; `app.bootstrap` performs release initialization. Vite serves development pages, while production uses a static/reverse-proxy host.

| Entry | Responsibility |
| --- | --- |
| app/management.py | Management routes and role-specific resources |
| app/gateway.py | Three model endpoints and online request resources |
| app/audit.py | Audit queries and recording-status endpoints |
| app/audit_consumer.py | Four audit jobs with independent health and resources |
| app/main.py | Assemble routes and middleware for one HTTP role per process |
| app/bootstrap.py | Validate and perform initialization writes |
| app/poller.py | Claim, run, retry and stop business jobs, including normal settlement |
| frontend/src/main.js | Compose Vue, state, navigation and localization |

## Current hot path and resource boundaries

The HTTP layer separates whole-request capacity (through SSE, disconnect and cleanup) from input preparation (8 active, model queue 32, wait at most 15 seconds). Response headers release preparation slots; retained body bytes stay charged through cleanup. Management/upload paths do not use the model queue. DB pool wait, input wait, first-content and full-stream deadlines are distinct; DB_POOL_TIMEOUT=60 does not extend input wait.

Pricing materials use bounded, copy-isolated caches. Collection candidates currently use batched SQL without an application-level candidate cache. Callers still verify current publication, ownership and version before constructing cache keys. Caches contain neither Session/ORM objects, credentials, balances nor mutable authorization. Concurrent reloads have independent bounds. See [snapshot cache](../../app/core/snapshot_cache.py), [pricing resolver](../../app/domains/accounting/pricing_resolver.py) and [collection candidates](../../app/domains/supply/collection_candidates.py).

Recovery and audit preserve business idempotency and per-item financial atomicity; an uncertain cancelled commit is not an automatic retryable failure. Paging bounds each input page, not all accumulated output state. See [capacity](resource-capacity.md) for actual settings and measurement boundaries.

## 2. Domains

| Domain | Ownership |
| --- | --- |
| platform | Enterprises, departments, projects, users, authentication and permissions |
| configuration | System/integration settings, branding and configuration secrets |
| credentials | Encryption, key versions and credential lifecycle |
| supply | Enterprise providers, accounts, pools, routing, windows, local inference and subscription products |
| governance | QUOTA-EQ accounts, entries, reservations, key authorization and cycles |
| accounting | Gateway requests, attempts, normalization and frozen pricing evidence |
| costing | Contract cost versions, financial FX, subscription allocation, statements and adjustments |
| analytics | Scoped usage/cost/SLA read models |
| alerting | Enterprise policies, recipients, deliveries and inbox |
| integrations | Input safety, request audit and associated integration flows |
| archival | Retention, archive manifests and lifecycle tools |

API adapters validate transport and identity; application services organize use cases; domain rules enforce invariants; repositories handle persistence and transaction boundaries. Cross-domain access uses explicit contracts. Register new model modules in `app.domains.load_domain_models` so metadata and release SQL remain complete.

## 3. Tenant and identity boundaries

Enterprise creation injects enterprise-owned provider configuration and default pools. Collections and invocation aliases belong to the enterprise; platform conversion settings grant no access to another enterprise's supply. Backend role and resource-scope checks remain authoritative regardless of UI visibility.

Management JWT, platform key and official provider key represent different identities. Platform keys additionally restrict owner, organizational scope, protocol and lifetime. Employee SSO uses the OAuth/OIDC authorization-code flow; provider access uses API keys, with no provider-account OAuth authorization or refresh entry point.

## 4. Three ledgers and observations

| Data | Meaning | Change mechanism |
| --- | --- | --- |
| Governance | Internal allocation, reservation, settlement and reclaim | Authorized, reasoned, idempotent ledger operations |
| Accounting | Requests, attempts, native usage, dimensions and frozen rules | Ingestion, evidence completion and recovery |
| Costing | Native/base monetary accrual, allocation and statement adjustments | Published versions and appended adjustment entries |
| Supply observations | Balance/window snapshots and reset evidence | Leased queries with source attribution |

Governance R converts native rule consumption into internal QUOTA-EQ. Financial FX converts monetary costs into the enterprise base currency. Their configuration and effective-version selection are independent. Dashboard window valuation is not cash cost.

## 5. Request lifecycle

1. Capture request-audit entry and stages, including failures before authentication.
2. Parse the protocol credential and required body fields.
3. Validate the platform key, owner, enterprise, IP/rate policy and lifetime.
4. Resolve enterprise-scoped aliases/collections and apply input masking/safety.
5. Select effective routing and eligible enterprise pools/accounts, protocols and mappings.
6. Bind pricing evidence, reserve governance quota and enforce account/native-use controls.
7. Persist an upstream attempt and dispatch JSON or SSE through the adapter.
8. Extract native usage/cache evidence, normalize and perform applicable settlement/releases.
9. Process cost, statistics, subscriptions and audit through durable events and Poller.

This is a responsibility sequence, not a single long database transaction. Upstream execution is not rollbackable. Timeouts, disconnected streams and unknown usage require persisted recovery rather than assuming no work occurred.

A logical request may contain multiple provider attempts. Idempotency keys, request IDs, attempt IDs, usage IDs and trace IDs serve different relationships. Reusing one idempotency key with different content is not a valid retry.

Every new base-model request checks current signature, validity and user count in a fresh transaction on the independent licensing pool before routing or quota reservation. Existing idempotency keys first retain payload validation and replay/conflict semantics. License reads do not commit the caller's business transaction or interrupt accepted streams; see the [gateway flow](../flowcharts/02-网关请求与内容安全.md).

## 6. Models and pricing

A client alias resolves to an enterprise collection, whose explicit sources authorize account-model bindings and endpoints; provider catalogs only aggregate display, and account bindings supply exact remote IDs. Discovery produces candidates, and local discovery requires review. Eligibility includes active states and protocol support at all relevant levels.

The model/provider workspace orchestrates providers, source accounts, collections, invocation aliases, direct prices and explicit account-model sources. Draft and preview stages do not alter published facts; apply records shared mappings, per-account prices and operation receipts for partial failure or rollback scope. Discovery adds only positive source evidence, while ambiguous candidates remain pending review. Readiness checks protocol, mapping, pricing, routing and a real platform key before declaring an account usable.

PAYG now reads one enterprise original-price catalog shared by all suppliers/accounts. Supplier policy stores M and per-dimension calendars; account contracts override only M. Central QUOTA-EQ conversion is frozen with original prices. All subscriptions use this charging path; native credit/request ledgers are removed. Procurement allocation remains separate. Four-band capacity observations reuse Poller without changing request charges.

The billing workspace keeps originals, weekly calendars, dated exemptions and simulation/publication in one context. Dated timed windows override dated full-day windows, then weekly and default factors. Intervals are half-open and support overnight periods and IANA DST; ambiguous or nonexistent dated boundaries are rejected.

Admission and publication take the conversion-policy row followed by the enterprise row, in shared/exclusive mode, then read the MySQL UTC clock. Admission freezes every candidate route, catalog/version/checksum, original prices, conversion version, supplier/account rule and selected period. Queues, retries, failover, recovery and corrections keep this evidence. No old PAYG fallback remains. Catalog draft publication also checks its base version. See the [complete contract](../features/payg-original-prices.md).

## 7. Cost and statement settlement

PAYG uses effective account costs, billable dimensions and financial FX. Missing rates enter an explicit unresolved state rather than silently valuing at zero. Fixed subscriptions allocate after cycle closing and retain idle/unallocated cost.

Statement totals require official evidence, complete periods, matching currency and eligible original entries. A preview freezes the plan. Confirmation checks current facts, locks/idempotency and both native/base controls before appending adjustments. Rounding, price and FX components remain explainable without rewriting contracts or original usage.

## 8. Durability and recovery

MySQL is authoritative for money, quota and request facts. Read projections improve performance but must not be manually patched to simulate ledger settlement. Transactions, unique constraints, row locks, version checks and idempotency jointly enforce invariants.

Outboxes retain post-commit work. Poller leases and fencing prevent stale workers from committing after ownership loss. Reservation expiry, unknown-usage deadlines, gateway recovery, subscription closing and costing compensation have distinct responsibilities.

API health, Poller heartbeats, task-round completion and per-item success are different observations. Scale with database connections, lease/execution times, shared audit storage and upstream limits in mind.

### Project activation and quota transfers

The [project service](../../app/domains/governance/project_quota.py) tracks lifecycle, balance and department allocations separately. Funding does not activate a project. When an enterprise owner or system administrator starts it, the service locks the project and checks the project manager. The first transition from `planned` to `active` records `project.activate`. Repeating the action on an active project creates no extra audit event or transfer.

The project manager allocates quota to departments. When a department administrator authorizes a project key for a member, the [key service](../../app/domains/governance/key_lifecycle.py) checks the project dates, allocation and department membership. Authorization debits the selected project department account once. Claiming the key does not debit it again. A project in `closing` cannot restart. Outstanding requests and reservations must settle before closure.

### Approval transaction boundary

The [approval service](../../app/domains/platform/services/approval_service.py) uses `_lock_family` to lock the requests involved in a decision. It locks the employee request before its linked funding request. Withdrawal follows the same order when cancelling pending funding. Queries use `SELECT ... FOR UPDATE` and `populate_existing=True` to refresh state before checking the step, version and current authority.

While holding the lock on the original request, the service calculates the shortfall and permits only one pending funding request. Approval by finance or the project manager credits the appropriate department account. The original request remains `pending` with a new version. The department administrator must reload and confirm it to authorize a new key for the employee to claim or add quota to the existing key.

The final decision, business action and approval record commit in one transaction. A retry with the same `decision_id` on a request reuses the decision only if the actor, action, comment, step and version match. Changed inputs or a new decision against a stale version return HTTP 409.

### Large exports and notifications

For interactive exports above 100,000 records, the [export service](../../app/domains/export_delivery.py) queues an outbox job. The Poller builds a ZIP and checks job ownership, requester permissions, email address and SMTP configuration before sending each part. Transient failures during generation can be retried. An uncertain send becomes `unconfirmed` and the system does not automatically resend the attachment. Only the original requester with continuing access can read the job status.

The notification worker still owns claiming, backoff and terminal delivery states. Immediate UI results, messages and history share [deliveryTestDisplay](../../frontend/src/utils/deliveryTestDisplay.js): SMTP/endpoint acceptance needs separate business receipt confirmation, and manual in-app tests do not create inbox messages. See the [acceptance procedure](operations/integration-acceptance.md) for deferred external verification.

## 9. Security and extension points

Local KEKs or Vault Transit protect upstream secrets. Outbound quota queries, local inference, employee SSO (OAuth/OIDC) and notifications have explicit network boundaries. Request audit complements usage records; early failures need not have usage. Internal safety-review usage is separate. Database-local audit hashes need independent checkpoints for stronger evidence.

Start at [main](../../app/main.py), [bootstrap](../../app/bootstrap.py), [poller](../../app/poller.py), [proxy routes](../../app/domains/accounting/proxy_api.py), [domains](../../app/domains/) and [background](../../app/background/).

New providers require protocol, normalization/cache, credential and availability verification. Financial changes require currency/precision/control-total and retry tests. UI changes require permissions, localization, API and documentation updates. Adapters must not bypass enterprise or ledger boundaries.
