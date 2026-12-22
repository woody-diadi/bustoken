# Bustoken API Reference

[简体中文](../API接口文档.md) | **English**

## Current contract notes · 2026-10-31

Current version: **1.12.10**. Dated release evidence below remains historical; use the current source and [Maintenance guide](../../../SUPPORT.md) for delivery scope. A successful password check for an enrolled TOTP user returns `data.two_factor_required=true`, `challenge_token` and `expires_in=300`, without an access/refresh token. Redeem it once with `POST /api/v1/auth/2fa/verify` and JSON `challenge_token` plus a six-digit ASCII `code`; only successful verification returns `data.token`, `refresh_token` and `user`. A challenge cannot authorize protected APIs or refresh a session.

Validation 422 responses use `detail` entries containing `loc`, `type` and `msg`, excluding `input` and `ctx`. Local gateway errors `stream_invalid` and `stream_options_invalid` preserve protocol-specific envelopes and stable codes with localized static messages.

Login protection may return HTTP 429 / `AUTH_LOGIN_THROTTLED`, with matching `Retry-After` seconds and `data.retry_after`; wait before retrying. This differs from the existing per-minute `COMMON_RATE_LIMITED` response. See [policy and endpoints](../features/authentication-protection.en.md).

## 1. API surfaces

| Surface | Base/path | Credential | Response |
| --- | --- | --- | --- |
| Management | `/api/v1` | Login JWT, with specific public exceptions | Usually code/message/data envelope |
| Model gateway | `/v1/chat/completions`, `/v1/responses`, `/v1/messages` | Claimed platform Access Key | Protocol JSON or SSE |

Use development frontend port 3000 or backend port 8000, and the real HTTPS host in production. A model SDK must use `/v1`, not `/api/v1`. Official provider keys and management JWTs are not platform gateway keys.

The [OpenAPI JSON](../openapi/quota_eq_backend_openapi.json) defines parameter types, required fields and enums. This inventory uses the release contracts verified against SHA-256 values in the documentation manifest; unreviewed changes fail the build. Backend DEBUG `/docs`, `/redoc` and `/openapi.json` reflect loaded code and are disabled in production.

<!-- R04: Public probes use truthful HTTP status while retaining the response envelope. -->
**Operational probes (2026-09-21):** `GET /health/live` reports process responsiveness only. `GET /health/ready` checks startup, MySQL and Redis, returning 200 or 503. Both support HEAD, need no login and bypass business rate limits and application HTTPS redirects. The `code/message/data` envelope remains, with status `alive`, `ready`, `not_ready`, `starting` or `stopping`. Poller uses the separate `python -m app.poller --health` command. See [response examples and health-check operations](health-checks.md).

## 2. Management authentication and conventions

POST `/api/v1/auth/login` with JSON `username` and `password`:

```json
{
  "username": "YOUR_ENTERPRISE_USERNAME",
  "password": "YOUR_PASSWORD"
}
```

The baseline returns the access credential as `data.token`, alongside `refresh_token` and user information; do not assume `access_token` from generic schema descriptions. Send `Authorization: Bearer <JWT>` to protected management endpoints. Refresh, logout, profile and password change use `/auth/refresh`, `/auth/logout`, `/auth/profile` and `/auth/change-password` with their documented request bodies.

Typical envelope:

```json
{
  "code": 200,
  "message": "ok",
  "data": {},
  "request_id": "TRACE_ID_WHEN_PRESENT"
}
```

Older response adapters do not always include request_id. Use the `X-Trace-ID` header for correlation. Domain errors may expose `data.error_code`, details and retryable; gateway errors have protocol-specific shapes. Check HTTP status and business fields rather than the mere presence of data.

| Convention | Use |
| --- | --- |
| Accept-Language | zh-CN or en; prefer stable codes over translated messages in program logic |
| X-Trace-ID | Diagnostic correlation, distinct from domain request/attempt IDs |
| X-Operation-Comment | Used by applicable audited mutations; obey reason/comment rules |
| Idempotency-Key | Supported operations only; same logical retry retains key and payload |
| Decimal values | Follow schemas, prefer decimal strings and explicit units/currencies |
| Time | Explicit timezone; statement periods are generally half-open |
| Pagination | Follow each endpoint's query/response contract; shapes are not universal |

Roles, enterprise scope and department/project scope are enforced server-side. An endpoint's presence in OpenAPI does not grant authorization. Dynamic management resources are restricted to the allowed resource catalog.

### Usage cache evidence

### OA offboarding, retries and amount precision (R06 / R07)

Include a non-empty `X-Operation-Comment: OA offboarding` header together with `X-OA-Signature`. A JSON `reason` alone does not satisfy the operation comment policy. Supply the employee email. If `employee_no` is present it must match the same employee in this enterprise. An absent or blank number selects by email alone. A mismatch returns `409 OA_IDENTITY_CONFLICT` with no disablement. Correct the identity and use a new event. Check `data.status` even on 200, since `user_not_found` means no account was disabled.

`POST /api/v1/integrations/oa/{config_id}/offboard` retains source-IP validation and HMAC-SHA256 verification over the exact request bytes. The body `event_id` is unique within the enterprise. Retries keep the same event ID and parsed JSON content, signing the actual bytes of each delivery.

- **200**: Completed result in `data`. A repeated notification must match the saved event content to return the original result.
- **409 / OA_OFFBOARD_DRAINING**: Employee disablement, key `revoking` states and completed refunds have committed. Unresolved reservations remain intact. The response includes `data.retryable=true`, progress in `data.offboard`, and `Retry-After: 5`. Redeliver the same event with backoff until completion; Poller does not automatically rerun OA events.
- **409 / OA_EVENT_CONFLICT**: The ID is already bound to different content. Changing the email or another field cannot overwrite the event; this is not a usage-settlement wait.
- Database, commit and ordinary business failures roll back the current transaction without acknowledging a durable drain. Progress committed by earlier deliveries remains intact.

The first matched employee ID is pinned, so later email reassignment cannot retarget a retry. All owned active, disabled, revoking and uncancelled pending_claim keys are processed. Unclaimed keys finish through cancelled issuance records. Unknown usage is never cleared or refunded prematurely.

`keys_disabled` counts keys whose revocation/cancellation this event has completed; draining keys are excluded. `detail.pending_keys` counts keys still waiting in this pass. Exact cumulative progress is stored in `detail.released_quota_eq` without duplicate accumulation.

R07 aligns `released_quota` with the ledger's `DECIMAL(24,12)`. Initial success, draining, replay and management responses return decimal strings such as `"1.125000000000"`. Zero is `"0.000000000000"`; unknown historical amounts remain `null`. This field previously used a JSON number: consumers must accept a string, preserve it for display, and use decimal arithmetic instead of binary floating point.

The final full schema includes OA decimal precision. Fresh installations do not apply historical increments; existing-data repair needs original archived prerequisites. `detail.r07_precision` retains provenance and `requires_review`; a review marker does not certify completed reconciliation.

### Branding assets and two-factor QR codes

Use `multipart/form-data` with `asset_type` (`logo`, `favicon` or `login_background`) and `file`. The following endpoints use `POST`.

- `/api/v1/platform/branding/assets` for platform assets.
- `/api/v1/enterprise/branding/assets` for the current enterprise.
- `/api/v1/enterprises/{enterprise_id}/branding/assets` for a selected enterprise.

Use a MIME type matching the contents or `application/octet-stream`. Upload only still formats listed in the [manual](manual.md). Invalid, damaged or animated assets return `BRAND_ASSET_INVALID`. Request and file limits may reject oversized uploads earlier with HTTP 413. The returned file size, digest and MIME type describe the re-encoded object.

`POST /api/v1/auth/2fa/setup` continues to return a locally generated `data.qr_code` with the `data:image/png;base64,` prefix. Both the QR image and `data.secret` contain the enrollment secret. Keep them out of logs, caches and third-party services.

### Approval and delivery-test result semantics

`GET /api/v1/approval/catalog` returns allowed request types, templates, fields and eligible quota sources. To submit an employee request, use `POST /api/v1/approval/requests` with `employee_quota` and the template from the catalog. Provide `source_quota_account_id` and `amount_quota_eq` in `biz_detail`. Set `access_key_id` for a top-up or `key_name` and `allowed_client_types` for a new key. `GET /api/v1/approval/tasks/my` returns the applicant's requests. `/tasks/pending` lists and counts only actionable items for the current approver.

A department administrator can post the original `expected_version` to `POST /api/v1/approval/requests/{request_id}/funding`. The server calculates the shortfall. Finance approves ordinary department funding. The project manager approves project funding to a department. The employee submits only once. After funding, the original request remains `pending` with `funding_status=approved`. The department administrator reloads the original request and passes its latest `current_step` and `version` as `expected_step` and `expected_version` to approve it.

Both `GET /api/v1/approval/tasks/my` and `GET /api/v1/approval/tasks/pending` accept `keyword`, `page` (starting at 1) and `per_page` (default 20, maximum 100). The applicant view also accepts `status`. Read the current page from `data.data` and the filtered, authorized count from `data.total`. For a department administrator, `funding_needed` shows the current shortfall. The server recalculates it when creating the funding request.

`PUT /api/v1/approval/requests/{request_id}/approve` and `/reject` require integer `expected_step`, integer `expected_version` and a unique `decision_id` of 12–96 ASCII letters, digits or `_.:-`. Rejection requires a `comment`. Retry with the original parameters. `data.decision` returns the outcome of that specific action. Reusing an ID with different parameters or acting on a stale step or version returns 409. The applicant or an administrator may cancel a pending request via `/cancel`. Final approval commits the enterprise credit or cost publication and the approval record together. Failure rolls back both.

A successful HTTP delivery-test request does not establish business receipt. Inspect `status`, `channel_type` and failure details: `running` is incomplete and `failed` is a failed test. For `succeeded`, SMTP means server acceptance, Webhook/IM means endpoint acceptance, and `in_app` means only a completed configuration check. Unknown states must not be interpreted as success. Retrieve history with `GET /api/v1/delivery-tests` and `GET /api/v1/delivery-tests/{test_id}`.

Manual tests may perform actual delivery for disabled channels or schedules without enabling them or advancing production scheduling. Record target-system receipt, permissions, duplicate events and recovery using the [acceptance procedure](operations/integration-acceptance.md). No real external integration was exercised in this round.

## 3. OpenAI Chat

```http
POST /v1/chat/completions
Authorization: Bearer YOUR_PLATFORM_ACCESS_KEY
Content-Type: application/json
Idempotency-Key: YOUR_UNIQUE_LOGICAL_REQUEST_ID
```

```json
{
  "model": "YOUR_PUBLISHED_MODEL_ALIAS",
  "messages": [{"role": "user", "content": "Reply OK only"}],
  "max_tokens": 16,
  "stream": false
}
```

The alias must resolve at request time, and messages must be an array. Additional roles, tools and parameters depend on the adapter and upstream model. Protocol compatibility does not implement every OpenAI product route. This gateway inventory has no GET `/v1/models`; do not use SDK model listing as the sole readiness test.

Configure compatible clients with Base URL `https://YOUR_HOST/v1`, a platform key and the published alias. Start with a short non-streaming call and validate accounting before enabling advanced features.

## 4. Responses and Anthropic

POST this to `/v1/responses` with the same Bearer platform-key authentication:

```json
{
  "model": "YOUR_RESPONSES_MODEL_ALIAS",
  "input": "Reply OK only",
  "max_output_tokens": 16,
  "stream": false
}
```

The provider, account and route must support `openai_responses`. Chat support alone is insufficient.

Anthropic uses its own key header; Authorization alone is not accepted by this route:

```http
POST /v1/messages
x-api-key: YOUR_PLATFORM_ACCESS_KEY
anthropic-version: 2023-06-01
Content-Type: application/json
```

```json
{
  "model": "YOUR_ANTHROPIC_MODEL_ALIAS",
  "messages": [{"role": "user", "content": "Reply OK only"}],
  "max_tokens": 16,
  "stream": false
}
```

The version header, messages and max_tokens are required. The selected version and extra features must match the actual upstream. Multimodal, tool, reasoning and streaming fields cannot be assumed portable across protocols.

### Commercial licensing user admission (merged PR #9)

All three model endpoints share the current signed-license user-limit check before route resolution and quota reservation. An over-limit request returns HTTP 403 with the stable code LICENSE_USER_LIMIT_EXCEEDED; expired or invalid authorization returns its corresponding LICENSE_EXPIRED / LICENSE_DOCUMENT_INVALID licensing error. Messages are localized by Accept-Language; clients should branch on the code. GET /api/v1/licensing/capabilities exposes the same result for model.inference without revealing deployment counts or limits. This base action does not require buying a commercial component; commercial component entitlements remain independently checked.

For a persisted idempotency key with the same payload, the gateway returns the existing request state before treating it as a new model call; a changed payload retains the existing idempotency-conflict behavior. A denied new request does not proceed to routing or quota reservation. The gate does not interrupt an already-started stream or accepted work.

### Shared user-limit failures

Enabled per-user RPM or concurrency limits require shared Redis admission. Missing Redis, connection failure, timeout or malformed Lua results return **503 / USER_LIMIT_BACKEND_UNAVAILABLE**, with **Retry-After: 1**. Only explicit zero/zero limits are exempt. Normal RPM exhaustion remains 429; concurrency exhaustion remains 503. Both admission paths share error mapping. No model dispatch or quota reservation occurs after this rejection, although prior content-audit evidence may already be committed. Lost/expired leases cannot renew; existing heartbeat/recovery paths retain unknown-usage liability. See [local hardening](operations/local-hardening.md).

### Current input and resource errors

Each process has 8 input-preparation slots and, for model endpoints only, a 32-item FIFO with a maximum 15-second wait within the original body deadline. Waiting reads no input and acquires no DB/upstream slot. Management/upload requests reject immediately when input slots are full. The independent full-request limit is 32. Queue-full and queue-timeout return 429 / `REQUEST_INPUT_QUEUE_FULL` or `REQUEST_INPUT_QUEUE_TIMEOUT`; callers must back off and retain idempotency semantics.

Before response start and only before attempting an upstream call, local DB pool timeout maps to 503 / `DATABASE_POOL_BUSY`; server connection-limit rejection (1040/1203) maps to `DATABASE_CONNECTION_BUSY`. These mappings do not authorize blind replay after dispatch or uncertain commit.

## 5. Streaming, retry and errors

A successful provider response must declare `application/json` or `application/*+json` for JSON, or `text/event-stream` for an event stream. The gateway does not follow redirects. Invalid responses fail delivery. Confirmed usage is still recorded and incomplete usage stays pending. Connection setup, headers and the entire response body share one attempt deadline. Receiving small chunks does not extend it.

Failover requires a retryable failure, confirmed absence of consumption and an eligible alternative. If a fallback loses capacity after an upstream rejection, the gateway preserves the sanitized rejection and any valid `Retry-After`. A safe provider request ID may appear in `X-Upstream-Request-Id`. Use `X-Trace-Id` for the platform trace.

stream=true uses SSE. Disable proxy buffering and allow suitable timeouts. A failure after headers/body have started may not become a new HTTP error status; inspect termination events and connection outcome rather than treating partial output as a complete success.

Proxy responses use `X-Bustoken-Accounting-Version: 1`. Supported upstream errors retain Retry-After; platform user-rate failures can also provide a retry hint. Use backoff and idempotency, not unbounded retry or key rotation to evade limits.

| Failure | Response |
| --- | --- |
| invalid_json / invalid_request_body / model_required | Correct the request before retrying |
| missing_access_key / authentication failure | Verify protocol header, claim/status and retained pepper |
| Permission/scope denial | Check owner, tenant, department/project and allowed protocols |
| Missing model/route/price | Check published configuration, effective times and simulations |
| Rate/budget failure | Inspect balances, reservations, concurrency and windows |
| Upstream error/timeout/disconnect | Keep trace IDs and inspect attempt/unknown usage before retrying |

Exact statuses vary by branch. An early audited failure may not create a usage record.

<!-- R02: Client-visible input failures and default capacity. -->
**Request input limits (R02, 2026-09-20)**

Model bodies default to 16 MiB; management JSON and OA callbacks to 4 MiB. Branding forms allow 6 MiB total and preview forms 5 MiB; existing per-asset limits and the 4 MiB preview file limit also apply. Actual bytes include Base64, Unicode encoding and multipart overhead. Missing Content-Length or chunking does not bypass checks. See [deployment settings](deploy.md).

| HTTP / code | Client action |
| --- | --- |
| 413 REQUEST_BODY_TOO_LARGE / REQUEST_FILE_TOO_LARGE | Reduce input; max_bytes in details / data identifies the limit |
| 400 REQUEST_LENGTH_INVALID | Correct framing; avoid duplicate or conflicting length headers |
| 400 REQUEST_MULTIPART_INVALID | Check closing boundary, single file, field count and sizes |
| 415 REQUEST_ENCODING_UNSUPPORTED | Send uncompressed input, without Content-Encoding or with identity |
| 408 REQUEST_BODY_TIMEOUT | Total reception deadline expired; resend complete input after checking the connection |
| 429 REQUEST_BODY_BUSY | Input-stage admission is full; back off according to Retry-After |
| 503 REQUEST_CAPACITY_EXCEEDED | Full-request admission is full; back off according to Retry-After |

<!-- R05 capacity refusal happens before input, durable audit and accounting work. -->
R05 initially allows 32 active requests per process, including ordinary responses, SSE, disconnect cleanup and framework-generated 500 sends; measure actual Linux capacity before choosing deployment values. The refusal occurs before reading input, durable request audit, quota reservation or upstream dispatch and includes `Retry-After: 1` and `Cache-Control: no-store`. Management uses `data.error_code`; model protocols use `error.code`, both set to `REQUEST_CAPACITY_EXCEEDED`. Model responses retain `X-Bustoken-Accounting-Version: 1`. This is a local admission refusal, not a charged upstream failure; keep existing idempotency conventions when retrying and avoid tight loops. R04 exact probes bypass admission. Overload is counted privately and does not create a per-request audit ID. See [capacity and recovery](resource-capacity.md).

Errors retain the model-protocol or management envelope and request language. Preview file overflow retains CONTENT_PREVIEW_FILE_TOO_LARGE; existing content-policy errors remain distinct. Reception rejects occur before upstream dispatch and quota reservation, so they do not create usage charges. OA HMAC still uses original bytes, not reserialized JSON.

## 6. Workflow map

| Workflow | Main endpoint groups |
| --- | --- |
| Organization | enterprises, departments, projects, users, roles |
| Model identity | model-collections (including aliases, sources and direct prices) |
| Supply | providers, provider-accounts, account-pools, provider-quota-sources |
| Discovery/local | management/provider-models/sync and management/local-inference |
| Model/provider workspace | providers/{provider_id}/configuration-workspace (draft, preview, apply, receipt, readiness); model-provider-center/models/{model_id} |
| Governance pricing | quota-eq-pricing-rules with rates/simulate/publish |
| Routing | routing/policies, simulations, publications, rollbacks |
| Quotas/keys | quota-accounts, quota-transactions, access-key-issuances, access-keys |
| Costs | account cost-versions, enterprise-fx-rate-versions, usage-cost-entries |
| Subscription | subscription-products, billing-cycles, cost-periods |
| Reconciliation | reconciliation-batches, provider-statement-items, reconciliation/batches/{id}/… |
| Evidence | gateway-requests, provider-attempts, usage, request-audit, audit/logs |

Create an issuance with `POST /api/v1/access-key-issuances` and specify the transfer amount in `allocated_quota_eq`. List keys with `GET /api/v1/access-keys`. The component catalog uses `edition` to classify features. Current license checks determine availability.

Statement-total workflow: create a batch and official statement item → settlement-preview → confirm settlement-match using the returned plan → apply-cost-adjustments. Do not invent source hashes or skip full-period validation. Use the operation schemas and [costing client](../../frontend/src/api/costing.js) for exact payloads.

The [model/provider workspace feature guide](../features/provider-configuration-workspace.md) defines configuration, discovery and readiness behavior. The current contract includes these workspace endpoints:

```text
GET       /api/v1/providers/{provider_id}/configuration-workspace
POST      /api/v1/providers/{provider_id}/configuration-workspace/drafts
POST      /api/v1/providers/{provider_id}/configuration-workspace/drafts/{draft_id}/preview
POST      /api/v1/providers/{provider_id}/configuration-workspace/drafts/{draft_id}/apply
GET       /api/v1/providers/{provider_id}/configuration-workspace/operations/{operation_id}
POST      /api/v1/providers/{provider_id}/configuration-workspace/readiness
GET       /api/v1/model-provider-center/models/{model_id}
```

Drafts do not directly change published facts. Apply receipts expose shared mappings, per-account prices, sync scope and failure results. Dynamic management resources still require the role, enterprise scope and backend service checks.

The 2026-09-17 query update adds read-only templates, enterprise-only execution, `POST /provider-quota-sources/preview`, `GET /provider-accounts/{account_id}/quota-detail` and `GET /provider-accounts/{account_id}/usage-summary`, all under `/api/v1`. Configuration CRUD/testing and account binding enforce enterprise ownership; referenced deletes return 409. Old `/provider-plugins`, account `/plugin/bind` and `/plugin/quota` routes are removed. See the [query guide](../features/enterprise-quota-queries.en.md).

### Start a project, allocate quota and issue keys

Project `lifecycle` and account balances are independent. New projects and successors start as `planned`. Funding, department allocation and activation are separate operations. All paths in this table use the `/api/v1` prefix.

| Operation | Method and path | Inputs and result |
| --- | --- | --- |
| Create a project | `POST /projects` | Supply `code`, `name` and the `project_manager_id` of an active project manager in the enterprise. Save the returned project `id`. |
| Fund the project | `POST /projects/{project_id}/quota-allocations` | Supply `amount_quota_eq` and an operation reason. The project keeps a fixed parent account. |
| Allocate funds to a department | `POST /projects/{project_id}/department-allocations` | The project manager submits `department_id`, `amount_quota_eq` and a reason for an assigned project. Save the returned allocation `id`. |
| Activate the project | `POST /projects/{project_id}/activate` | An enterprise owner or platform administrator calls this without a body. A platform administrator selects the tenant using the `enterprise_id` query parameter. The first activation logs `project.activate` and returns `lifecycle=active` and `start_at`. |
| Authorize and claim a key | `POST /access-key-issuances` followed by `POST /access-key-issuances/{issuance_id}/claim` | The department administrator's authorization transfers quota and returns HTTP 201. The employee receives the full key on claim. |
| Top up an existing key | `POST /quota-transactions/allocate` | The department administrator supplies the original project department account as `source_quota_account_id`, the key account as `target_quota_account_id`, `amount_quota_eq` and an operation reason. |
| End and close | `POST /projects/{project_id}/end` followed by `POST /projects/{project_id}/close` | Ending moves the project to `closing`. Supply an operation reason for closure. A project with no financial activity can close without funding. Successful closure returns `completed`. |

Send a distinct `Idempotency-Key` for each funding, department allocation, key authorization, top-up and closure operation. Preserve the identifier and parameters on retries. Use decimal strings for quota values. When a reason is required, supply an enabled `operation_reason_code` for that operation and a `note` if required by the reason.

The following example body for `POST /api/v1/access-key-issuances` assumes active project 20 and allocation 30 for the department of employee 103. Replace these sample IDs with your own. Use the allocation record ID for `project_department_allocation_id`. Department and quota account IDs are separate fields. If `source_quota_account_id` is omitted, the server resolves the source account from the allocation.

```json
{
  "scope_type": "project",
  "project_id": 20,
  "project_department_allocation_id": 30,
  "owner_user_id": 103,
  "name": "project-analysis",
  "allocated_quota_eq": "10",
  "allowed_client_types": ["openai_chat"]
}
```

- Repeating activation on an active project returns the project without moving funds. Activating an ended project returns HTTP 409.
- For HTTP 403 on issuance, check the issuer's current department authority, project status and dates, the department allocation and the employee's membership. The project manager allocates funds to departments. The department administrator funds employee keys.
- Resolve requests in flight, pending reservations and inconsistent accounts before closure. A previously cancelled or expired authorization retains its original operator, reason and refund ID. Reusing a closure identifier across different projects in one enterprise returns HTTP 409.

### Large exports and measured usage

Usage CSV, audit CSV/JSON and compliance reports count filtered, authorized rows. Up to 100,000 records use direct download. Larger requests return HTTP 202 with `{"code":202,"data":{"delivery":"email","job_id":"…"}}`. The Poller sends a ZIP to the requesting account's email. Only the requester may check `GET /api/v1/export-jobs/{job_id}`. `queued`, `generating` and `sending` indicate work in progress. `accepted` indicates SMTP acceptance. For `unconfirmed` check for receipt before requesting again. For `failed` review access, address and transport settings. Platform administrators must select an enterprise for large exports. Size, concurrency and time limits still apply.

Finance roles use `POST /api/v1/usage/{usage_id}/reconcile` for estimated usage. Submit `enterprise_id`, statement `reference` and native provider counters in `usage`. Check `estimated`, `actual` and `delta`, then add the returned `confirmation` to the same body. The service rejects a second correction, changed evidence or inconsistent reservations.

If a cycle is closing, retry `quota_cycle_closing` with the original idempotency key and content. `quota_cycle_quote_changed`, `quota_cycle_wait_timed_out` and `quota_cycle_wait_cancelled` terminate the original request. Review the terms before starting another request.

### Audit time filters

Both `GET /api/v1/audit/logs` and `GET /api/v1/audit-logs/export` accept optional `start_date` and `end_date` timestamps with a UTC offset, such as `2026-08-10T23:59:59.999999+08:00`. Date-only values, missing offsets and invalid dates return HTTP 422. Both bounds are inclusive. The console includes every record in the last second selected.

### Content safety rule matches

On `GET /api/v1/content-safety/events`, the `rule_id` and `rule_source` filters use rule references with a recorded source. An unqualified numeric ID alone does not add an entry to `matched_rules` or count as a match.

### Price editing and preview contracts

Previewing `POST /api/v1/quota-eq-rate-catalogs/import` returns `target: {catalog_id, version}`. Apply requests must echo the preview target as `expected_target`. Send `{"catalog_id": null, "version": null}` when no catalog exists. A changed target returns `409 payg_import_target_stale` and requires another preview. models.dev retains its separate source/actor/target-bound preview validation; a generic import target is not a models.dev authorization token.

Workspace edits to supplier defaults require a `tier_pricing` object. Send the current settings to retain them or `{}` to clear them. Account scope cannot supply nonempty tier configuration and inherits supplier tiers. Workspace drafts, catalog drafts and pricing-rule drafts are distinct resources. Saving/importing does not publish, and catalog/rule publication remains separate. Publication in another editor requires a fresh workspace preview.

Optional snapshot `catalog_snapshot.price_explanation` supplies `base_price_source`, `base_prices`, `independent_tier_prices` and `overridden_token_prices`. Rows use existing fields including `usage_dimension`, `price_amount`, `unit_size` and `currency`; missing historical evidence must not be reconstructed as a server-confirmed value. Account response contracts are saved through service-tier policy `response_contracts`, protected by `expected_version` against concurrent policy edits.

### Cache windows, evidence and continuation (1.12.6)

This describes the current workspace contract, not a deployed release. `cache_observation` reads native `provider_usage` field presence, never normalized counters defaulted to zero.

| Field | Meaning |
| --- | --- |
| `status` / `reason` | `known` / `unknown`; reason is `reported`, `missing_usage`, `missing_cache_field`, `missing_input_field`, `invalid_usage`, `unsupported_protocol`, `not_exact` or `incomplete_attempt` |
| `cache_read_tokens`, `total_input_tokens`, `read_ratio` | Counts require complete, exact, valid native evidence. Ratio is read / total input; a zero denominator returns `null` |
| `cache_read_field_present`, `cache_write_field_present` | `true` when the native field exists, `false` when native usage exists but the field does not, `null` without native usage or a supported protocol. Presence does not imply validity or completion |
| `cache_write_tokens` | Anthropic only: valid, explicitly reported `cache_creation_input_tokens` on a complete exact response. Explicit zero is `0`; omitted, invalid or incomplete evidence is `null` |

OpenAI total input already includes cache reads; do not add them again. Anthropic total input is ordinary input + cache read + cache creation. Missing Anthropic write fields contribute zero to the protocol total, while presence remains `false` and the displayed write count remains `null`. Unknown is not a miss. A known zero read is observed zero; zero total input cannot produce a ratio.

`GET /api/v1/analytics/cache` uses existing JWT, enterprise scope and cost-visible roles. Filters are `enterprise_id`, `start_at`, `end_at`, `access_key_id`, `provider_id`, `account_id`, `department_id`, `project_id`, `request_id`, `protocol`, `model`, `status`, `observation` and `routing_reason`. Protocol is `openai_chat|openai_responses|anthropic_messages`; model exactly matches the frozen upstream model name; status is the attempt state; observation is `known|unknown|hit|miss`, with hit meaning a known positive cache-read count. All filters apply to the same selected attempt population, independently of frontend pagination.

Timezone-aware timestamps select attempt `prepared_at` in `[start_at,end_at)`. Default: seven days; maximum: 31 days per query. Invalid windows return 400; unauthorized scope returns 403. The normal `data` envelope contains:

| Response field | Basis |
| --- | --- |
| `basis`, `window` | `attempt`; window includes start/end and `field=prepared_at` |
| `attempts`, `known_attempts`, `unknown_attempts`, `coverage_ratio` | All selected attempts, known count, unknown count and known/all; empty coverage is `null` |
| `cache_read_tokens`, `total_input_tokens`, `read_ratio` | Sums over known selected attempts only; unknown attempts are not assumed uncached |
| `routing_reasons` | `{reason,count}` groups; absent historical reasons become `unknown` |
| `request_summary` | `basis=logical_request_final_attempt`. `requests` deduplicates enterprise+request across selected attempts. A request contributes to `known_requests` only if accounted, completed_at exists, and its globally final attempt is both selected and known. Others are `unknown_requests`. `hit_requests` counts known final attempts with positive reads; `coverage_ratio=known_requests/requests`, `hit_ratio=hit_requests/known_requests`; zero denominators return `null` |

Corrections/reversals do not add logical requests because this query does not count usage facts. If filtering excludes the final attempt, an earlier successful attempt cannot stand in for it. Request-detail `cache_summary` remains attempt-based. A usage-list summary labeled “usage records on this page” is not this full-window metric.

`routing_diagnostics[]` has `attempt_no` and reason: `response_continuation`, `affinity_retained`, `no_affinity_key`, `no_active_binding`, `retry_excluded_binding`, `bound_account_unavailable`, `bound_account_not_candidate`, `retry_failover` or `unknown`. Additional nullable fields:

- `session_hmac` is a scoped session association digest. `prefix_hmac` uses `static-prefix-v1` over system/instructions/tools and system/developer messages, excluding changing user tails. It does not prove equality of full prompts, tokenizer prefixes or actual upstream cache keys.
- `account_group_hmac` groups anonymous accounts within an enterprise. It is not an actual provider cache isolation domain; different API keys may share one domain. Rotating the server digest secret changes these digests.
- `selection_ms` measures account selection, not total admission or queue time. `ttft_ms` measures from immediately before upstream HTTP send to the first parsed text/tool delta, excluding role, usage and first-byte-only events. It is persisted only for completed streams whose usage evidence was saved; non-streaming, interrupted, content-free and historical missing observations return `null`.

Diagnostics retain cost visibility restrictions and do not collect plaintext prompts or credentials. The separate request-audit API does not gain this contract.

### Provider model list path

Remote model synchronization appends `/models` to the account or provider HTTPS base path by default. Set `adapter_config.models_endpoint` to specify the full path, such as `/v1/models`. Start the path with a single `/`. The host comes from the base URL.

### Provider protocol capability headers and Responses continuation

Provider `adapter_config.protocol_headers` is disabled by default and uses existing provider-management permissions:

```json
{"anthropic_beta": ["prompt-caching-2024-07-31"], "openai_beta": ["responses=v1"], "session": false, "conversation": false}
```

Arrays allow client-requested tokens; they do not automatically enable a beta. Maximum 16 tokens per header, each 1–128 characters matching `[A-Za-z0-9][A-Za-z0-9_.=-]{0,127}`. Client beta headers are at most 2048 characters; comma-separated tokens are deduplicated and sorted before freezing. Only the current protocol's `anthropic-beta` or `openai-beta` is considered. Missing provider capability yields `protocol_header_not_allowed`, with no silent downgrade; every admitted candidate must support the requested capability. Headers freeze with each candidate. With session/conversation enabled and a scoped session digest available, outbound `session_id`/`conversation_id` is `bustoken-<HMAC>`, never raw client identity. Arbitrary header names, Authorization, Cookie and API-key forwarding are prohibited; credentials still come from the bound platform account.

## 7. Complete endpoint inventory

Generated from the pinned contract, including method, path, source tag and request schema. Source tags remain in their original language. Dynamic JSON resources also require their allowed field definitions and service validation. This inventory does not grant permissions.

<!-- endpoints:start -->
309 paths, 379 operations, 248 schemas.

| Method | Path | Tag | Body schema |
| --- | --- | --- | --- |
| GET | `/api/v1/access-key-issuances` | Governance | `—` |
| POST | `/api/v1/access-key-issuances` | Governance | `object` |
| POST | `/api/v1/access-key-issuances/{issuance_id}/cancel` | Governance | `object` |
| POST | `/api/v1/access-key-issuances/{issuance_id}/claim` | Governance | `—` |
| GET | `/api/v1/access-key-owner-candidates` | Governance | `—` |
| GET | `/api/v1/access-keys` | Governance | `—` |
| POST | `/api/v1/access-keys/{key_id}/revoke` | Governance | `object` |
| POST | `/api/v1/access-keys/{key_id}/rotate` | Governance | `—` |
| GET | `/api/v1/account-health-policy` | Account health policy | `—` |
| PUT | `/api/v1/account-health-policy` | Account health policy | `HealthPolicyWrite` |
| GET | `/api/v1/account-model-bindings` | Account model capabilities | `—` |
| PUT | `/api/v1/account-model-bindings/{binding_id}` | Account model capabilities | `object` |
| GET | `/api/v1/account-pools` | Accounting Supply | `—` |
| POST | `/api/v1/account-pools` | Accounting Supply | `object` |
| DELETE | `/api/v1/account-pools/{pool_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/account-pools/{pool_id}` | Accounting Supply | `object` |
| GET | `/api/v1/account-pools/{pool_id}/availability-summary` | Accounting Supply | `—` |
| GET | `/api/v1/account-pools/{pool_id}/memberships` | Accounting Supply | `—` |
| POST | `/api/v1/account-pools/{pool_id}/memberships` | Accounting Supply | `object` |
| DELETE | `/api/v1/account-pools/{pool_id}/memberships/{membership_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/account-pools/{pool_id}/memberships/{membership_id}` | Accounting Supply | `object` |
| GET | `/api/v1/analytics/breakdown` | Accounting Analytics | `—` |
| GET | `/api/v1/analytics/cache` | Analytics | `—` |
| GET | `/api/v1/analytics/overview` | Accounting Analytics | `—` |
| GET | `/api/v1/analytics/sla` | Accounting Analytics | `—` |
| GET | `/api/v1/analytics/trend` | Accounting Analytics | `—` |
| GET | `/api/v1/approval/catalog` | 审批工作流 | `—` |
| GET | `/api/v1/approval/requests` | 审批工作流 | `—` |
| POST | `/api/v1/approval/requests` | 审批工作流 | `ApprovalRequestCreate` |
| GET | `/api/v1/approval/requests/{request_id}` | 审批工作流 | `—` |
| PUT | `/api/v1/approval/requests/{request_id}/approve` | 审批工作流 | `ApprovalAction` |
| PUT | `/api/v1/approval/requests/{request_id}/cancel` | 审批工作流 | `—` |
| POST | `/api/v1/approval/requests/{request_id}/funding` | 审批工作流 | `FundingRequest` |
| PUT | `/api/v1/approval/requests/{request_id}/reject` | 审批工作流 | `ApprovalAction` |
| GET | `/api/v1/approval/tasks/my` | 审批工作流 | `—` |
| GET | `/api/v1/approval/tasks/pending` | 审批工作流 | `—` |
| GET | `/api/v1/approval/templates` | 审批工作流 | `—` |
| POST | `/api/v1/approval/templates` | 审批工作流 | `TemplateCreate` |
| DELETE | `/api/v1/approval/templates/{template_id}` | 审批工作流 | `—` |
| GET | `/api/v1/approval/templates/{template_id}` | 审批工作流 | `—` |
| PUT | `/api/v1/approval/templates/{template_id}` | 审批工作流 | `TemplateUpdate` |
| PUT | `/api/v1/approval/templates/{template_id}/toggle` | 审批工作流 | `TemplateToggleActive` |
| GET | `/api/v1/approval/workflows/status` | 审批工作流 | `—` |
| PUT | `/api/v1/approval/workflows/{code}/toggle` | 审批工作流 | `TemplateToggleActive` |
| GET | `/api/v1/audit-logs/export` | 审计日志 | `—` |
| GET | `/api/v1/audit/compliance-reports` | 审计合规 | `—` |
| POST | `/api/v1/audit/compliance-reports` | 审计合规 | `ComplianceReportCreate` |
| GET | `/api/v1/audit/compliance-reports/{report_id}` | 审计合规 | `—` |
| GET | `/api/v1/audit/compliance-reports/{report_id}/download` | 审计合规 | `—` |
| GET | `/api/v1/audit/compliance/summary` | 审计合规 | `—` |
| GET | `/api/v1/audit/integrity-verifications` | 审计合规 | `—` |
| POST | `/api/v1/audit/integrity-verifications` | 审计合规 | `IntegrityVerificationCreate` |
| GET | `/api/v1/audit/integrity-verifications/{run_id}` | 审计合规 | `—` |
| POST | `/api/v1/audit/integrity-verifications/{run_id}/retry` | 审计合规 | `—` |
| GET | `/api/v1/audit/logs` | 审计日志 | `—` |
| POST | `/api/v1/auth/2fa/disable` | Local authentication, Two-factor authentication | `DisableVerification` |
| POST | `/api/v1/auth/2fa/enable` | Local authentication, Two-factor authentication | `CodeVerification` |
| POST | `/api/v1/auth/2fa/setup` | Local authentication, Two-factor authentication | `PasswordVerification` |
| GET | `/api/v1/auth/2fa/status` | Local authentication, Two-factor authentication | `—` |
| POST | `/api/v1/auth/2fa/verify` | Local authentication, Two-factor authentication | `LoginVerification` |
| PUT | `/api/v1/auth/change-password` | Local authentication | `ChangePasswordRequest` |
| POST | `/api/v1/auth/login` | Local authentication | `LoginRequest` |
| POST | `/api/v1/auth/logout` | Local authentication | `—` |
| GET | `/api/v1/auth/profile` | Local authentication | `—` |
| POST | `/api/v1/auth/refresh` | Local authentication | `object` |
| POST | `/api/v1/auth/reset-lock` | Local authentication | `ResetLockRequest` |
| GET | `/api/v1/auth/sso/callback` | Local authentication | `—` |
| GET | `/api/v1/auth/sso/providers` | Local authentication | `—` |
| POST | `/api/v1/auth/sso/session/{ticket}` | Local authentication | `—` |
| GET | `/api/v1/auth/sso/{provider_id}/login/start` | Local authentication | `—` |
| GET | `/api/v1/branding/assets/{asset_id}/{digest}` | Enterprise Branding | `—` |
| GET | `/api/v1/branding/current` | Enterprise Branding | `—` |
| GET | `/api/v1/business-time` | Enterprise Management | `—` |
| POST | `/api/v1/content-safety/cache-refreshes` | 内容安全控制中心 | `CacheRefreshRequest` |
| GET | `/api/v1/content-safety/events` | 内容安全控制中心 | `—` |
| GET | `/api/v1/content-safety/integrity` | 内容安全控制中心 | `—` |
| POST | `/api/v1/content-safety/previews/files` | 内容安全控制中心 | `Body_preview_file_api_v1_content_safety_previews_files_post` |
| POST | `/api/v1/content-safety/previews/text` | 内容安全控制中心 | `TextPreviewRequest` |
| PUT | `/api/v1/content-safety/providers/{provider_id}/credential` | 内容安全控制中心 | `ProviderCredentialRequest` |
| POST | `/api/v1/content-safety/providers/{provider_id}/diagnostics` | 内容安全控制中心 | `CacheRefreshRequest` |
| POST | `/api/v1/content-safety/publish` | 内容安全控制中心 | `PublishRequest` |
| GET | `/api/v1/content-safety/review-usage` | 内容安全控制中心 | `—` |
| POST | `/api/v1/content-safety/rollback` | 内容安全控制中心 | `RollbackRequest` |
| GET | `/api/v1/content-safety/statistics` | 内容安全控制中心 | `—` |
| GET | `/api/v1/content-safety/workspace` | 内容安全控制中心 | `—` |
| PUT | `/api/v1/content-safety/workspace` | 内容安全控制中心 | `WorkspaceUpdate` |
| GET | `/api/v1/cost-versions` | Actual Cost | `—` |
| GET | `/api/v1/costs/overview` | Actual Cost | `—` |
| GET | `/api/v1/dashboard/overview` | Accounting Facts | `—` |
| GET | `/api/v1/delivery-tests` | Delivery verification | `—` |
| GET | `/api/v1/delivery-tests/{test_id}` | Delivery verification | `—` |
| GET | `/api/v1/departments` | Governance | `—` |
| POST | `/api/v1/departments` | Governance | `object` |
| PATCH | `/api/v1/departments/{department_id}` | Governance | `object` |
| GET | `/api/v1/enterprise-alerting/events` | Enterprise Alerting | `—` |
| GET | `/api/v1/enterprise-alerting/inbox` | Enterprise Alerting | `—` |
| POST | `/api/v1/enterprise-alerting/inbox/{item_id}/read` | Enterprise Alerting | `—` |
| GET | `/api/v1/enterprise-alerting/policies` | Enterprise Alerting | `—` |
| POST | `/api/v1/enterprise-alerting/policies` | Enterprise Alerting | `EnterpriseAlertPolicyCreate` |
| DELETE | `/api/v1/enterprise-alerting/policies/{policy_id}` | Enterprise Alerting | `—` |
| PUT | `/api/v1/enterprise-alerting/policies/{policy_id}` | Enterprise Alerting | `EnterpriseAlertPolicyUpdate` |
| GET | `/api/v1/enterprise-alerting/recipient-candidates` | Enterprise Alerting | `—` |
| GET | `/api/v1/enterprise-alerting/scenarios` | Enterprise Alerting | `—` |
| GET | `/api/v1/enterprise-fx-rate-versions` | Actual Cost | `—` |
| POST | `/api/v1/enterprise-fx-rate-versions` | Actual Cost | `FxVersionCreate` |
| POST | `/api/v1/enterprise-fx-rate-versions/{version_id}/publish` | Actual Cost | `—` |
| GET | `/api/v1/enterprise-overdraft-policy` | Enterprise settings | `—` |
| PUT | `/api/v1/enterprise-overdraft-policy` | Enterprise settings | `OverdraftPolicyWrite` |
| GET | `/api/v1/enterprise-overdraft-policy/accounts` | Enterprise settings | `—` |
| GET | `/api/v1/enterprise/branding` | Enterprise Branding | `—` |
| POST | `/api/v1/enterprise/branding/assets` | Enterprise Branding | `Body_post_enterprise_asset_api_v1_enterprise_branding_assets_post` |
| DELETE | `/api/v1/enterprise/branding/assets/{asset_id}` | Enterprise Branding | `—` |
| PUT | `/api/v1/enterprise/branding/draft` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprise/branding/publish` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprise/branding/restore-default` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprise/branding/rollback` | Enterprise Branding | `object` |
| GET | `/api/v1/enterprise/branding/versions` | Enterprise Branding | `—` |
| GET | `/api/v1/enterprises` | Enterprise Management | `—` |
| POST | `/api/v1/enterprises` | Enterprise Management | `object` |
| GET | `/api/v1/enterprises/timezones` | Enterprise Management | `—` |
| PUT | `/api/v1/enterprises/{enterprise_id}` | Enterprise Management | `object` |
| GET | `/api/v1/enterprises/{enterprise_id}/brand-domains` | Enterprise Branding | `—` |
| POST | `/api/v1/enterprises/{enterprise_id}/brand-domains` | Enterprise Branding | `object` |
| DELETE | `/api/v1/enterprises/{enterprise_id}/brand-domains/{domain_id}` | Enterprise Branding | `—` |
| POST | `/api/v1/enterprises/{enterprise_id}/brand-domains/{domain_id}/verify` | Enterprise Branding | `object` |
| GET | `/api/v1/enterprises/{enterprise_id}/branding` | Enterprise Branding | `—` |
| POST | `/api/v1/enterprises/{enterprise_id}/branding/assets` | Enterprise Branding | `Body_post_admin_enterprise_asset_api_v1_enterprises__enterprise_id__branding_assets_post` |
| PUT | `/api/v1/enterprises/{enterprise_id}/branding/draft` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprises/{enterprise_id}/branding/publish` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprises/{enterprise_id}/branding/restore-default` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprises/{enterprise_id}/branding/rollback` | Enterprise Branding | `object` |
| GET | `/api/v1/enterprises/{enterprise_id}/branding/versions` | Enterprise Branding | `—` |
| PUT | `/api/v1/enterprises/{enterprise_id}/toggle` | Enterprise Management | `object` |
| GET | `/api/v1/export-jobs/{job_id}` | Accounting Facts | `—` |
| POST | `/api/v1/exports/schedule-drafts/tests` | Delivery verification | `object` |
| POST | `/api/v1/exports/schedules/{schedule_id}/tests` | Delivery verification | `object` |
| GET | `/api/v1/financial-budget-periods` | Actual Cost | `—` |
| POST | `/api/v1/financial-budget-periods` | Actual Cost | `FinancialBudgetCreate` |
| POST | `/api/v1/financial-budget-periods/{budget_id}/approve` | Actual Cost | `—` |
| POST | `/api/v1/financial-budget-periods/{budget_id}/close` | Actual Cost | `—` |
| PUT | `/api/v1/financial-budget-periods/{budget_id}/warning-source` | Actual Cost | `BudgetWarningSource` |
| GET | `/api/v1/gateway-requests` | Accounting Facts | `—` |
| GET | `/api/v1/gateway-requests/{request_id}` | Accounting Facts | `—` |
| POST | `/api/v1/integrations/oa/{config_id}/offboard` | integrations | `—` |
| GET | `/api/v1/ip-whitelist` | IP白名单 | `—` |
| POST | `/api/v1/ip-whitelist` | IP白名单 | `object` |
| DELETE | `/api/v1/ip-whitelist/{whitelist_id}` | IP白名单 | `—` |
| GET | `/api/v1/ip-whitelist/{whitelist_id}` | IP白名单 | `—` |
| PUT | `/api/v1/ip-whitelist/{whitelist_id}` | IP白名单 | `object` |
| GET | `/api/v1/languages` | 语言设置 | `—` |
| GET | `/api/v1/licensing/capabilities` | Commercial Licensing | `—` |
| GET | `/api/v1/licensing/components` | Commercial Licensing | `—` |
| POST | `/api/v1/licensing/import` | Commercial Licensing | `LicensingImportInput` |
| POST | `/api/v1/licensing/installation` | Commercial Licensing | `—` |
| POST | `/api/v1/licensing/preview` | Commercial Licensing | `LicensingDocumentInput` |
| GET | `/api/v1/licensing/status` | Commercial Licensing | `—` |
| POST | `/api/v1/management/archive-runs` | domain-management | `—` |
| GET | `/api/v1/management/archive-status` | domain-management | `—` |
| POST | `/api/v1/management/local-inference/account-pools/{pool_id}/model-syncs` | Local Inference Supply | `—` |
| PUT | `/api/v1/management/local-inference/accounts/{account_id}` | Local Inference Supply | `LocalAccountUpdateBody` |
| POST | `/api/v1/management/local-inference/accounts/{account_id}/diagnostics` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/accounts/{account_id}/model-syncs` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/accounts/{account_id}/probe` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/inference-tests` | Local Inference Supply | `InferenceTestBody` |
| PUT | `/api/v1/management/local-inference/model-bindings/{binding_id}` | Local Inference Supply | `ModelMappingBody` |
| GET | `/api/v1/management/local-inference/model-syncs/{sync_id}` | Local Inference Supply | `—` |
| GET | `/api/v1/management/local-inference/network-policies` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/network-policies` | Local Inference Supply | `NetworkPolicyBody` |
| PUT | `/api/v1/management/local-inference/network-policies/{policy_id}` | Local Inference Supply | `NetworkPolicyBody` |
| GET | `/api/v1/management/local-inference/providers` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/providers` | Local Inference Supply | `LocalProviderBody` |
| GET | `/api/v1/management/local-inference/providers/{provider_id}` | Local Inference Supply | `—` |
| PUT | `/api/v1/management/local-inference/providers/{provider_id}` | Local Inference Supply | `LocalProviderUpdateBody` |
| GET | `/api/v1/management/local-inference/providers/{provider_id}/accounts` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/providers/{provider_id}/accounts` | Local Inference Supply | `LocalAccountBody` |
| GET | `/api/v1/management/local-inference/providers/{provider_id}/model-matrix` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/providers/{provider_id}/model-syncs` | Local Inference Supply | `—` |
| POST | `/api/v1/management/provider-models/sync` | domain-management | `object` |
| GET | `/api/v1/management/service-tier-policy` | domain-management | `—` |
| PUT | `/api/v1/management/service-tier-policy` | domain-management | `PolicyWrite` |
| POST | `/api/v1/management/service-tier-policy/dry-run` | domain-management | `PolicyDryRun` |
| GET | `/api/v1/management/storage-settings` | domain-management | `—` |
| PUT | `/api/v1/management/storage-settings` | domain-management | `object` |
| GET | `/api/v1/management/{resource_name}` | domain-management | `—` |
| POST | `/api/v1/management/{resource_name}` | domain-management | `object` |
| DELETE | `/api/v1/management/{resource_name}/{resource_id}` | domain-management | `—` |
| PUT | `/api/v1/management/{resource_name}/{resource_id}` | domain-management | `object` |
| GET | `/api/v1/model-collections` | QUOTA-EQ Catalog | `—` |
| POST | `/api/v1/model-collections` | QUOTA-EQ Catalog | `CollectionWrite` |
| POST | `/api/v1/model-collections/source-preview` | QUOTA-EQ Catalog | `CollectionSourcePreview` |
| GET | `/api/v1/model-collections/{collection_id}` | QUOTA-EQ Catalog | `—` |
| PUT | `/api/v1/model-collections/{collection_id}` | QUOTA-EQ Catalog | `CollectionWrite` |
| POST | `/api/v1/notifications/channel-drafts/tests` | Delivery verification | `object` |
| POST | `/api/v1/notifications/channels/{channel_id}/tests` | Delivery verification | `object` |
| GET | `/api/v1/operation-history` | 操作历史 | `—` |
| GET | `/api/v1/operation-history/{log_id}/diff` | 操作历史 | `—` |
| GET | `/api/v1/operation-reasons` | Operation Reasons | `—` |
| POST | `/api/v1/operation-reasons` | Operation Reasons | `OperationReasonCreate` |
| GET | `/api/v1/operation-reasons/options` | Operation Reasons | `—` |
| GET | `/api/v1/operation-reasons/scenes` | Operation Reasons | `—` |
| PATCH | `/api/v1/operation-reasons/{reason_id}` | Operation Reasons | `OperationReasonUpdate` |
| GET | `/api/v1/operations/sla/account-health` | SLA运维 | `—` |
| GET | `/api/v1/operations/sla/events` | SLA运维 | `—` |
| POST | `/api/v1/operations/sla/probes` | SLA运维 | `SlaProbeCreate` |
| GET | `/api/v1/operations/sla/probes/{probe_id}` | SLA运维 | `—` |
| GET | `/api/v1/operations/sla/reports` | SLA运维 | `—` |
| POST | `/api/v1/operations/sla/reports` | SLA运维 | `SlaReportCreate` |
| GET | `/api/v1/operations/sla/reports/{report_id}` | SLA运维 | `—` |
| GET | `/api/v1/operations/sla/reports/{report_id}/download` | SLA运维 | `—` |
| GET | `/api/v1/operations/sla/summary` | SLA运维 | `—` |
| GET | `/api/v1/operations/sla/trends` | SLA运维 | `—` |
| GET | `/api/v1/platform/branding` | Enterprise Branding | `—` |
| POST | `/api/v1/platform/branding/assets` | Enterprise Branding | `Body_post_platform_asset_api_v1_platform_branding_assets_post` |
| PUT | `/api/v1/platform/branding/draft` | Enterprise Branding | `object` |
| POST | `/api/v1/platform/branding/publish` | Enterprise Branding | `object` |
| POST | `/api/v1/platform/branding/rollback` | Enterprise Branding | `object` |
| GET | `/api/v1/platform/branding/versions` | Enterprise Branding | `—` |
| GET | `/api/v1/projects` | Governance | `—` |
| POST | `/api/v1/projects` | Governance | `object` |
| POST | `/api/v1/projects/{project_id}/activate` | Governance | `—` |
| POST | `/api/v1/projects/{project_id}/close` | Governance | `ProjectCloseRequest` |
| GET | `/api/v1/projects/{project_id}/department-allocations` | Governance | `—` |
| POST | `/api/v1/projects/{project_id}/department-allocations` | Governance | `ProjectDepartmentAllocationRequest` |
| POST | `/api/v1/projects/{project_id}/end` | Governance | `—` |
| POST | `/api/v1/projects/{project_id}/quota-adjustments` | Governance | `ProjectQuotaAdjustmentRequest` |
| POST | `/api/v1/projects/{project_id}/quota-allocations` | Governance | `ProjectQuotaAllocationRequest` |
| POST | `/api/v1/projects/{project_id}/successor` | Governance | `object` |
| GET | `/api/v1/provider-accounts` | Accounting Supply | `—` |
| POST | `/api/v1/provider-accounts` | Accounting Supply | `object` |
| DELETE | `/api/v1/provider-accounts/{account_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/provider-accounts/{account_id}` | Accounting Supply | `object` |
| PUT | `/api/v1/provider-accounts/{account_id}/capacity-estimation` | Accounting Supply | `CapacityEstimationUpdate` |
| GET | `/api/v1/provider-accounts/{account_id}/cost-versions` | Actual Cost | `—` |
| POST | `/api/v1/provider-accounts/{account_id}/cost-versions` | Actual Cost | `CostVersionCreate` |
| POST | `/api/v1/provider-accounts/{account_id}/cost-versions/{version_id}/publish` | Actual Cost | `—` |
| GET | `/api/v1/provider-accounts/{account_id}/cost-versions/{version_id}/rate-lines` | Actual Cost | `—` |
| POST | `/api/v1/provider-accounts/{account_id}/cost-versions/{version_id}/rate-lines` | Actual Cost | `CostRateLineCreate` |
| POST | `/api/v1/provider-accounts/{account_id}/models/manual` | Account model capabilities | `object` |
| GET | `/api/v1/provider-accounts/{account_id}/pool-memberships` | Accounting Supply | `—` |
| PUT | `/api/v1/provider-accounts/{account_id}/pool-memberships` | Accounting Supply | `object` |
| GET | `/api/v1/provider-accounts/{account_id}/quota-detail` | Accounting Supply | `—` |
| PUT | `/api/v1/provider-accounts/{account_id}/quota-source` | Accounting Supply | `object` |
| GET | `/api/v1/provider-accounts/{account_id}/quota-windows` | Accounting Supply | `—` |
| POST | `/api/v1/provider-accounts/{account_id}/quota/refresh` | Accounting Supply | `object` |
| PUT | `/api/v1/provider-accounts/{account_id}/subscription-product` | Subscription Products | `SubscriptionAccountBind` |
| GET | `/api/v1/provider-accounts/{account_id}/usage-summary` | Accounting Supply | `—` |
| GET | `/api/v1/provider-accounts/{account_id}/window-guardrail-policies` | Accounting Supply | `—` |
| PATCH | `/api/v1/provider-accounts/{account_id}/window-guardrail-policies` | Accounting Supply | `object` |
| POST | `/api/v1/provider-accounts/{account_id}/window-guardrail-policies` | Accounting Supply | `object` |
| GET | `/api/v1/provider-attempts` | Accounting Facts | `—` |
| GET | `/api/v1/provider-error-mappings` | Provider error mappings | `—` |
| POST | `/api/v1/provider-error-mappings` | Provider error mappings | `MappingInput` |
| POST | `/api/v1/provider-error-mappings/preview` | Provider error mappings | `MappingPreview` |
| GET | `/api/v1/provider-error-mappings/providers` | Provider error mappings | `—` |
| DELETE | `/api/v1/provider-error-mappings/{rule_id}` | Provider error mappings | `—` |
| PUT | `/api/v1/provider-error-mappings/{rule_id}` | Provider error mappings | `MappingInput` |
| GET | `/api/v1/provider-quota-source-presets` | Accounting Supply | `—` |
| GET | `/api/v1/provider-quota-sources` | Accounting Supply | `—` |
| POST | `/api/v1/provider-quota-sources` | Accounting Supply | `object` |
| POST | `/api/v1/provider-quota-sources/preview` | Accounting Supply | `object` |
| DELETE | `/api/v1/provider-quota-sources/{source_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/provider-quota-sources/{source_id}` | Accounting Supply | `object` |
| POST | `/api/v1/provider-quota-sources/{source_id}/test` | Accounting Supply | `object` |
| GET | `/api/v1/provider-statement-items` | Actual Cost | `—` |
| POST | `/api/v1/provider-statement-items` | Actual Cost | `ProviderStatementItemCreate` |
| GET | `/api/v1/provider-usage-cap-policies` | Accounting Supply | `—` |
| POST | `/api/v1/provider-usage-cap-policies` | Accounting Supply | `object` |
| GET | `/api/v1/provider-usage-cap-policies/{policy_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/provider-usage-cap-policies/{policy_id}` | Accounting Supply | `object` |
| POST | `/api/v1/provider-usage-cap-policies/{policy_id}/lines` | Accounting Supply | `object` |
| POST | `/api/v1/provider-usage-cap-policies/{policy_id}/publish` | Accounting Supply | `object` |
| GET | `/api/v1/provider-usage-cap-policy-resolution` | Accounting Supply | `—` |
| GET | `/api/v1/provider-usage-cap-projections` | Accounting Supply | `—` |
| GET | `/api/v1/provider-usage-cap-reservations` | Accounting Supply | `—` |
| GET | `/api/v1/providers` | Accounting Supply | `—` |
| POST | `/api/v1/providers` | Accounting Supply | `object` |
| GET | `/api/v1/providers/builtin-presets` | Accounting Supply | `—` |
| DELETE | `/api/v1/providers/{provider_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/providers/{provider_id}` | Accounting Supply | `object` |
| GET | `/api/v1/providers/{provider_id}/account-models` | Account model capabilities | `—` |
| GET | `/api/v1/providers/{provider_id}/configuration-workspace` | Provider configuration | `—` |
| POST | `/api/v1/providers/{provider_id}/configuration-workspace/drafts` | Provider configuration | `WorkspaceDraftInput` |
| POST | `/api/v1/providers/{provider_id}/configuration-workspace/drafts/{draft_id}/apply` | Provider configuration | `WorkspaceApplyInput` |
| POST | `/api/v1/providers/{provider_id}/configuration-workspace/drafts/{draft_id}/preview` | Provider configuration | `WorkspacePreviewInput` |
| GET | `/api/v1/providers/{provider_id}/configuration-workspace/operations/{operation_id}` | Provider configuration | `—` |
| POST | `/api/v1/providers/{provider_id}/configuration-workspace/readiness` | Provider configuration | `WorkspaceReadinessInput` |
| GET | `/api/v1/public/brand-assets/{asset_id}/{digest}` | Enterprise Branding | `—` |
| GET | `/api/v1/public/branding` | Enterprise Branding | `—` |
| GET | `/api/v1/public/branding/sso-provider/{provider_code}` | Enterprise Branding | `—` |
| GET | `/api/v1/public/branding/{brand_slug}` | Enterprise Branding | `—` |
| GET | `/api/v1/quota-accounts` | Governance | `—` |
| GET | `/api/v1/quota-accounts/{account_id}/balance` | Governance | `—` |
| GET | `/api/v1/quota-cycle-policies` | Governance | `—` |
| POST | `/api/v1/quota-cycle-policies` | Governance | `object` |
| PATCH | `/api/v1/quota-cycle-policies/{policy_id}` | Governance | `object` |
| GET | `/api/v1/quota-cycle-waiting-requests` | Governance | `—` |
| GET | `/api/v1/quota-cycles` | Governance | `—` |
| POST | `/api/v1/quota-cycles/{cycle_id}/close` | Governance | `—` |
| GET | `/api/v1/quota-eq-pricing-rules` | QUOTA-EQ Pricing | `—` |
| POST | `/api/v1/quota-eq-pricing-rules` | QUOTA-EQ Pricing | `PricingRuleCreate` |
| POST | `/api/v1/quota-eq-pricing-rules/publication/preview` | QUOTA-EQ Pricing | `PublicationSelection` |
| POST | `/api/v1/quota-eq-pricing-rules/publication/publish` | QUOTA-EQ Pricing | `PublicationApply` |
| GET | `/api/v1/quota-eq-pricing-rules/{rule_id}` | QUOTA-EQ Pricing | `—` |
| POST | `/api/v1/quota-eq-pricing-rules/{rule_id}/publish` | QUOTA-EQ Pricing | `—` |
| POST | `/api/v1/quota-eq-pricing-rules/{rule_id}/retire` | QUOTA-EQ Pricing | `—` |
| POST | `/api/v1/quota-eq-pricing-rules/{rule_id}/simulate` | QUOTA-EQ Pricing | `PricingSimulationCreate` |
| GET | `/api/v1/quota-eq-rate-catalogs` | QUOTA-EQ Catalog | `—` |
| POST | `/api/v1/quota-eq-rate-catalogs` | QUOTA-EQ Catalog | `RateCatalogCreate` |
| POST | `/api/v1/quota-eq-rate-catalogs/import` | QUOTA-EQ Catalog | `PriceImport` |
| POST | `/api/v1/quota-eq-rate-catalogs/models-dev/import` | QUOTA-EQ Catalog | `ModelsDevImport` |
| GET | `/api/v1/quota-eq-rate-catalogs/models-dev/models` | QUOTA-EQ Catalog | `—` |
| GET | `/api/v1/quota-eq-rate-catalogs/models-dev/providers` | QUOTA-EQ Catalog | `—` |
| POST | `/api/v1/quota-eq-rate-catalogs/{catalog_id}/publish` | QUOTA-EQ Catalog | `—` |
| GET | `/api/v1/quota-eq-rate-catalogs/{catalog_id}/rates` | QUOTA-EQ Catalog | `—` |
| POST | `/api/v1/quota-eq-rate-catalogs/{catalog_id}/retire` | QUOTA-EQ Catalog | `—` |
| GET | `/api/v1/quota-eq-settings` | QUOTA-EQ Catalog | `—` |
| GET | `/api/v1/quota-eq-valuation` | QUOTA-EQ Valuation | `—` |
| PUT | `/api/v1/quota-eq-valuation/policy` | QUOTA-EQ Valuation | `ValuationPolicyWrite` |
| POST | `/api/v1/quota-eq-valuation/rates` | QUOTA-EQ Valuation | `ConversionRateCreate` |
| GET | `/api/v1/quota-transactions` | Governance | `—` |
| POST | `/api/v1/quota-transactions/adjust` | Governance | `QuotaAdjustmentRequest` |
| POST | `/api/v1/quota-transactions/allocate` | Governance | `QuotaAllocationRequest` |
| POST | `/api/v1/quota-transactions/grant` | Governance | `QuotaGrantRequest` |
| POST | `/api/v1/quota-transactions/reclaim` | Governance | `QuotaReclaimRequest` |
| GET | `/api/v1/reconciliation-batches` | Actual Cost | `—` |
| POST | `/api/v1/reconciliation-batches` | Actual Cost | `object` |
| POST | `/api/v1/reconciliation/batches/{batch_id}/apply-cost-adjustments` | Actual Cost | `—` |
| POST | `/api/v1/reconciliation/batches/{batch_id}/match` | Actual Cost | `ReconciliationMatchCreate` |
| GET | `/api/v1/reconciliation/batches/{batch_id}/matches` | Actual Cost | `—` |
| POST | `/api/v1/reconciliation/batches/{batch_id}/settlement-match` | Actual Cost | `StatementSettlementCreate` |
| POST | `/api/v1/reconciliation/batches/{batch_id}/settlement-preview` | Actual Cost | `StatementSettlementCreate` |
| GET | `/api/v1/reconciliation/batches/{batch_id}/statement-items` | Actual Cost | `—` |
| GET | `/api/v1/request-audit` | Request audit | `—` |
| GET | `/api/v1/request-audit/recording-status` | Request audit | `—` |
| GET | `/api/v1/request-audit/{entry_id}` | Request audit | `—` |
| GET | `/api/v1/roles` | 角色管理 | `—` |
| POST | `/api/v1/roles` | 角色管理 | `object` |
| GET | `/api/v1/roles/permissions` | 角色管理 | `—` |
| DELETE | `/api/v1/roles/{role_id}` | 角色管理 | `—` |
| GET | `/api/v1/roles/{role_id}` | 角色管理 | `—` |
| PUT | `/api/v1/roles/{role_id}` | 角色管理 | `object` |
| GET | `/api/v1/routing/policies` | Collection routing | `—` |
| POST | `/api/v1/routing/policies` | Collection routing | `object` |
| GET | `/api/v1/routing/policies/{policy_id}` | Collection routing | `—` |
| PUT | `/api/v1/routing/policies/{policy_id}` | Collection routing | `object` |
| POST | `/api/v1/routing/simulations` | Collection routing | `object` |
| GET | `/api/v1/subscription-billing-cycles` | Actual Cost | `—` |
| POST | `/api/v1/subscription-billing-cycles/{cycle_id}/close` | Actual Cost | `—` |
| POST | `/api/v1/subscription-billing-cycles/{cycle_id}/retry` | Actual Cost | `—` |
| GET | `/api/v1/subscription-cost-periods` | Actual Cost | `—` |
| GET | `/api/v1/subscription-products` | Subscription Products | `—` |
| POST | `/api/v1/subscription-products` | Subscription Products | `SubscriptionProductCreate` |
| GET | `/api/v1/subscription-products/{product_id}` | Subscription Products | `—` |
| POST | `/api/v1/subscription-products/{product_id}/versions` | Subscription Products | `SubscriptionProductVersionCreate` |
| POST | `/api/v1/subscription-products/{product_id}/versions/{version_id}/publish` | Subscription Products | `SubscriptionProductPublish` |
| GET | `/api/v1/usage` | Accounting Facts | `—` |
| GET | `/api/v1/usage-cost-entries` | Actual Cost | `—` |
| GET | `/api/v1/usage/export` | Accounting Facts | `—` |
| POST | `/api/v1/usage/{usage_id}/reconcile` | Accounting Facts | `EstimateReview` |
| GET | `/api/v1/user/language` | 语言设置 | `—` |
| PUT | `/api/v1/user/language` | 语言设置 | `object` |
| DELETE | `/api/v1/user/preferences/dashboard` | 用户偏好 | `—` |
| GET | `/api/v1/user/preferences/dashboard` | 用户偏好 | `—` |
| PUT | `/api/v1/user/preferences/dashboard` | 用户偏好 | `object` |
| GET | `/api/v1/users` | 用户管理 | `—` |
| POST | `/api/v1/users` | 用户管理 | `UserCreateRequest` |
| POST | `/api/v1/users/import` | 用户管理 | `Body_import_users_api_v1_users_import_post` |
| GET | `/api/v1/users/import/template` | 用户管理 | `—` |
| POST | `/api/v1/users/limits/batch` | 用户管理 | `UserRateLimitBatchUpdateRequest` |
| DELETE | `/api/v1/users/{user_id}` | 用户管理 | `—` |
| GET | `/api/v1/users/{user_id}` | 用户管理 | `—` |
| PUT | `/api/v1/users/{user_id}` | 用户管理 | `UserUpdateRequest` |
| POST | `/api/v1/users/{user_id}/2fa/reset` | 用户管理 | `PasswordVerification` |
| PATCH | `/api/v1/users/{user_id}/limits` | 用户管理 | `UserRateLimitUpdateRequest` |
| GET | `/health/live` |  | `—` |
| GET | `/health/ready` |  | `—` |
| POST | `/v1/chat/completions` | Accounting Gateway | `—` |
| POST | `/v1/messages` | Accounting Gateway | `—` |
| POST | `/v1/responses` | Accounting Gateway | `—` |
<!-- endpoints:end -->

## 8. Contract maintenance

After backend changes, run `python -m tools.freeze_openapi export` and `python -m tools.freeze_openapi check`; run frontend `npm run smoke:api`. Review the contracts, update LF-normalized SHA-256 values in the documentation manifest, and rebuild/check the offline site so code, contracts and documentation ship together.

[Domain APIs](../../app/domains/) · [Proxy](../../app/domains/accounting/proxy_api.py) · [Permissions](../../app/domains/platform/permission_catalog.py) · [Responses](../../app/core/api_response.py)
