# 01 System overview and administration

[简体中文](../01-系统全景与管理入口.md) | **English**

Current application version: **1.12.10**. This guide describes the current Python source. Validate deployment and external systems separately; see [support](../../../../SUPPORT.en.md).

## 1. Process and domain boundaries

```mermaid
flowchart TD
  SPA["Vue 3 management SPA"] --> Management["management API"]
  SPA --> AuditAPI["audit query API"]
  Clients["Model clients"] --> Gateway["gateway: three /v1 protocols"]
  Management --> Domains["Identity, enterprise, supply, routing and governance"]
  Gateway --> Accounting["Requests, attempts, usage and valuation"]
  Domains --> Accounting
  Accounting --> Costs["Actual costs and subscriptions"]
  Poller["poller: 17 business jobs"] --> Operations["Settlement, recovery, supply and operations"]
  Gateway --> Handoff["Bounded durable audit handoff"]
  Handoff --> Consumer["audit-consumer: 4 audit jobs"]
  Consumer --> Evidence["Audit projections, content chain and compliance"]
  Accounting --> MySQL["MySQL authoritative facts"]
  Evidence --> MySQL
  AuditAPI --> MySQL
  Operations --> MySQL
  Gateway --> Redis["Redis rate limits and cache"]
```

The supported entry points are `app.management:app`, `app.gateway:app`, `app.audit:app`, `python -m app.audit_consumer` and `python -m app.poller`. HTTP workers do not run recurring business loops. The database remains a shared failure point. Retired api/combined layouts are unsupported. Normal updates require a verified five-role 1.12.10+ installation. After manual installation, run `verify-current` successfully before recording the baseline with explicit `--record`.

## 2. Initialization and health gates

```mermaid
flowchart TD
  Entry["Validate process role"] --> Config{"Dependencies, production settings and schema valid?"}
  Config -- No --> Fail["Fail startup; close resources"]
  Config -- Yes --> Pools["Create only this role's pools and delivery resources"]
  Pools --> Started["Startup complete"]
  Started --> Ready{"Readiness dependencies pass?"}
  Ready -- No --> Withdraw["Withdraw new traffic"]
  Ready -- Yes --> Serve["Accept requests"]
  Serve --> Stop["Withdraw readiness before shutdown"]
  Stop --> Close["Close owned DB and Redis contexts"]
  Bootstrap["Explicit bootstrap"] --> Admin["Validate schema and initialize administrator/defaults"]
  Worker["Poller / consumer --check / --health"] --> Jobs["Role allowlist, lease and success freshness"]
```

Liveness, readiness and job health describe different facts. Gateway readiness includes process-local audit degradation; audit failure alone does not withdraw model serving, but gaps must alert and cannot be called successful recording. Logs preserve service, instance and original trace; consumers restore context.

One instance of each role budgets management 8, gateway 16, audit API 4, audit consumer 4 and Poller 10 MySQL connections, totaling 42 including auxiliary pools/overflow. Multiply by actual workers and instances. Only gateway creates model HTTP and online audit delivery resources. Management retains content-detection HTTP for policy preview; audit API creates neither model nor detection pools.

## 3. Login, optional 2FA and refresh

```mermaid
flowchart TD
  Password["Username and password"] --> Guard{"Identity, lockout, enterprise and source valid?"}
  Guard -- No --> Deny["Authentication or lockout error"]
  Guard -- Yes --> MFA{"2FA required?"}
  MFA -- Yes --> Challenge["Short-lived challenge and TOTP"]
  MFA -- No --> Session["Issue token, refresh_token and user"]
  Challenge --> Session
  SSO["SSO start"] --> Callback["Validate one-time state and external identity"]
  Callback --> Ticket["303 login page with one-time ticket"]
  Ticket --> Exchange["Exchange ticket; enforce 2FA policy"]
  Exchange --> Session
  Session --> Store["Pinia and localStorage"]
  Store --> Unauthorized{"Refreshable ordinary 401?"}
  Unauthorized -- Yes --> Rotate["Single-flight refresh; rotate and verify user"]
  Rotate --> Replay["Replay original request once"]
  Unauthorized -- No --> Exit["Clear session and return to login"]
```

Storage keys are `token`, `refreshToken` and `user`. A disabled enterprise does not enter ordinary refresh retry. Password changes invalidate the previous authentication version. Source IP comes from ASGI `request.client` after server-side proxy trust validation; the application does not independently trust `X-Real-IP` or `X-Forwarded-For`. Nginx overwrites source headers and Uvicorn trusts only configured proxies.

Users without enrolled 2FA may sign in and receive an enrollment suggestion. Enrolled users complete the challenge; SSO additionally follows provider policy. Failed login windows aggregate by IP, subnet and account and apply increasing cooldown with consistent HTTP 429 `Retry-After` / `retry_after`. Redis failure falls back to process-local protection, which does not provide shared cross-worker limits.

## 4. Authorization and frontend interaction

```mermaid
flowchart TD
  Navigation["Grouped pages, deep links and custom permissions"] --> Visible{"Page accessible?"}
  Visible -- No --> Fallback["First accessible page"]
  Visible -- Yes --> Request["Bearer request, language and operation reason"]
  Request --> Identity{"Valid user, enterprise and source?"}
  Identity -- No --> Denied["Reject authentication/source"]
  Identity -- Yes --> Scope{"Capability and resource scope valid?"}
  Scope -- No --> Forbidden["Reject unauthorized access"]
  Scope -- Yes --> License{"Declared protected action licensed?"}
  License -- No --> Preserve["Reject new protected action; retain recovery/security"]
  License -- Yes --> Command["Business state, idempotency and concurrency checks"]
  Command --> Result["Resource, page, task or file"]
  Result --> UI["Refresh view; show stable errors and conflicts"]
```

Frontend visibility does not replace backend ownership and tenant checks. Responses include management envelopes, native model protocols, files and 202 tasks. Roles include platform administrator, enterprise owner, finance, operations, department administrator, project manager and employee.

Account growth locks deployment licensing state inside the business transaction and rechecks user counts. Commercial checks apply to declared actions, rather than every management request. `/licensing/components` and `/licensing/capabilities` require authentication and enterprise/source checks but no custom feature permission. Deployment status, preview and import require a platform administrator. Licensing does not grant business roles.

Configuration flows retain enterprise/provider/account/model/tier context. Fast common mode exposes four explicit saved tasks while retaining advanced settings. Navigation grouping preserves route names, permission keys and access for roles with a single menu permission.

## Review boundaries

Check cleanup after failed startup/shutdown; schema validation must not create tables automatically. Exercise disabled accounts/enterprises, password changes, ticket replay, concurrent refresh and user mismatch. Check cross-enterprise IDs, department/project scope and administrator boundaries. Source implementation, page access, passing tests and actual deployment require separate evidence.

## Source references

[main.py](../../../app/main.py), [service_role.py](../../../app/core/service_role.py), [registry.py](../../../app/background/registry.py), [bootstrap.py](../../../app/bootstrap.py), [health.py](../../../app/core/health.py), [poller.py](../../../app/poller.py), [health.py](../../../app/background/health.py), [auth.py](../../../app/domains/platform/api/auth.py), [auth_service.py](../../../app/domains/platform/services/auth_service.py), [jwt_utils.py](../../../app/utils/jwt_utils.py), [auth.js](../../../frontend/src/stores/auth.js), [request.js](../../../frontend/src/utils/request.js), [ip_utils.py](../../../app/core/ip_utils.py), [auth_throttle.py](../../../app/core/auth_throttle.py), [two_factor.py](../../../app/domains/platform/api/two_factor.py), [navigation.js](../../../frontend/src/router/navigation.js), [index.js](../../../frontend/src/router/index.js), [deps.py](../../../app/core/deps.py), [client.js](../../../frontend/src/api/client.js).
