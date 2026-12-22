# R09 integration and business acceptance

[简体中文](../../operations/integration-acceptance.md) | **English**

See [Maintenance guide](../../../../SUPPORT.md) for the current engineering baseline, release checks and pending deployment acceptance; this guide retains the detailed operating procedure.

**This is an acceptance procedure, not a statement that any particular environment has passed or remains untested. Record IdP, OA, notification, model provider and local inference results per environment and actual receipt; local tests do not certify external integration.** The first target is native Ubuntu 24.04 LTS; Docker validation is separate.

[中文](../../operations/integration-acceptance.md) · [Deployment](../deploy.md)

The [Maintenance guide](../../operations/integration-acceptance.md) consolidates deployment, capacity, recovery and business evidence. This document retains the detailed R09 procedures; external acceptance status is recorded per environment.

For 1.12.5, see [service-tier pricing and manual import](../../features/service-tier-pricing.en.md) and [Maintenance guide](../../features/service-tier-pricing.en.md). Controlled tests do not establish live upstream acceptance. Live OpenAI/Codex calls, full live models.dev catalog compatibility and an exclusive systemd/cgroup OOM exercise were not verified in this round.

## 1. Status and enabled scope

Record each enterprise, integration instance and candidate SHA separately. Do not include passwords, tokens, cookies, full addresses or business payloads in evidence.

| Status | Meaning | Real acceptance passed? |
| --- | --- | --- |
| Disabled | Explicitly excluded, with actual configuration checked | No; validate before enabling later |
| Configuration missing | Intended to be enabled but required configuration is incomplete | No |
| Pending local validation | Local regression not completed | No |
| Local passed / real pending | Isolated storage and simulated external boundaries passed | No |
| Real acceptance pending | Target run or recipient evidence is missing | No |
| Failed | Business results differ or cannot be traced | No; record a defect |
| Real acceptance passed | Target execution, evidence and responsible reviewer agree | Yes, for the recorded instance, scope and SHA only |

Saving, enabling, empty lists, HTTP 200, job completion and SMTP acceptance are insufficient alone. Reuse existing switches and permissions.

| Integration | Current real acceptance | Required later |
| --- | --- | --- |
| Employee SSO | Pending, deferred | Real IdP, callback domain, test employees and permissions |
| OA offboarding | Pending, deferred | Actual events, signatures, source policy, retry behavior and dedicated user |
| Email / Webhook / IM | Pending, deferred | Dedicated channels, authorized recipients and receipt confirmation |
| Approvals | Local persistence coverage; target business sign-off pending | Owner, employee, template and business result |
| Provider / local inference | Pending, deferred | Enabled accounts, models, protocols and quota/cost baseline |

## 2. Existing controls and test semantics

- **SSO:** `SSOConfig.enabled` controls login availability. Disabled providers are omitted and reject start/callback with 404. Empty lists do not establish acceptance; missing required endpoints return configuration errors. Identities, issued tickets and sessions remain governed by current user, enterprise, authentication version and IP policies. Disabling an IdP configuration is not global session revocation.
- **OA:** Include a non-empty `X-Operation-Comment: OA offboarding` header together with `X-OA-Signature`. A JSON `reason` alone does not satisfy the operation comment policy. Supply the employee email. If `employee_no` is present it must match the same employee in this enterprise. An absent or blank number selects by email alone. A mismatch returns `409 OA_IDENTITY_CONFLICT` with no disablement. Correct the identity and use a new event. Check `data.status` even on 200, since `user_not_found` means no account was disabled. `OAConfig.is_active` controls `POST /api/v1/integrations/oa/{config_id}/offboard`; disabled configurations return 404. Sign raw bytes. Draining returns 409, `retryable=true` and `Retry-After`; retry the same event.
- **Approvals:** template `is_active` blocks new requests; submitted requests remain actionable. Approve/reject/cancel share a lock-and-refresh check. Final approval credits quota or publishes the cost version. Completed requests cannot be changed again.
- **Automatic email:** requires active enterprise, available recipient, active SMTP channel and valid credentials. Missing channel or inactive recipient persists a failure, never sent. Database constraints already reject active external channels without credentials.
- **Manual notification/report tests:** use existing channel/schedule test endpoints and `/api/v1/delivery-tests`. **They send real messages even if the channel or schedule is disabled.** Tests do not enable configuration or advance production schedules. Messages carry `[TEST]`; report attachments contain samples. This round uses substitutes and does not invoke external sending.
- **Drafts:** editing an existing channel without a new secret tests the saved configuration, excluding unsaved changes. The UI explains this. Save and test from the list, or supply a secret to test the draft.
- **Results and history:** SMTP succeeded means mail-server acceptance; Webhook/IM means endpoint acceptance. The in-app manual test checks configuration without creating inbox messages. Immediate results and history share labels; running and unknown results are separate. Trigger a business event to verify in-app receipt.

## 3. Local validation

Run from the backend directory using the development lock environment:

```bash
# Real disposable MySQL and local Redis; IdP HTTP and SMTP are explicit test substitutes.
python -m pytest test/integration/test_r09_local_acceptance.py test/integration/test_r09_notification_mysql.py test/integration/test_r09_sso_mysql.py -q
# Existing OA HTTP, recovery and decimal-precision regressions.
python -m pytest test/integration/test_enterprise_alerting_oa_mysql.py test/integration/test_oa_offboard_recovery_mysql.py test/integration/test_oa_offboard_precision_mysql.py -q
python -m pytest test/integration/test_project_lifecycle_mysql.py test/integration/test_key_budget_and_cap_mysql.py -q
python -m pytest test/integration/test_usage_export_mysql.py -q
```

Use local test MySQL with temporary-schema privileges and test Redis, not customer production dependencies. Fixtures install release DDL, seeds and inert sample credentials into owned random schemas and delete only those schemas. SSO keys have unique prefixes and exact cleanup lists; no flushdb.

| Flow | Local evidence | Not covered |
| --- | --- | --- |
| SSO | Production OAuth request/response handling, identity binding, local JWT roles, real Redis TTL/GETDEL, disabled configuration/user, unverified and privileged email auto-binding refusal | Customer IdP, actual browser, TLS/DNS/proxy and OIDC certificate compatibility |
| Approvals | HTTP creation, multi-step approval, decimal quota, approver identity, cost publication, replay, rejection/cancellation, rollback/retry, template disablement and stale-session protection | Customer organization and business sign-off |
| Notifications | Actual queue claims, persisted failure, due retries, no further claim after acceptance, unavailable targets, retry-limit suppression | Actual external transport and final receipt |
| OA | Existing signed HTTP, transactional draining/recovery, duplicate and precision regressions | Customer event format, network and retry behavior |

Direct repair of failed request details in a test only validates transaction retries; it is not a product editing workflow. In real operation, cancel/resubmit or follow reviewed remediation. SMTP is not exactly once: acceptance followed by local commit failure can cause a duplicate after retry.

### Project, approval and export checks

- Fund a planned project and verify that employee key issuance remains blocked. Have an enterprise owner or system administrator start it twice. Expect one activation event and unchanged balances. The project manager allocates to a department, its administrator authorizes the employee key and claiming it makes no further debit. An ended project cannot restart.
- Submit one employee request and ask the department administrator to request the shortfall. Finance approves ordinary department funding and the project manager approves project funding. After funding, the original request stays pending until the department administrator reloads and confirms it. Replaying the same decision transfers quota once. Withdrawing the original also cancels pending funding.
- Check the applicant and approver lists independently. With 23 matching records at 20 per page, expect 20 and 3, both showing a total of 23. Change filters and verify that totals reflect the new scope.
- Use isolated records and an SMTP substitute. Confirm direct download at 100,000 rows and HTTP 202 at 100,001. Verify the recipient is the requester and access revocation blocks sending. Check actual receipt separately in the target environment.

## 4. Target-environment procedure

Record candidate SHA, dependency digest, Linux/Python/MySQL/Redis versions, configuration references and time window. Use explicitly authorized users, recipients and quota. These procedures are not completed execution records.

| Integration | Required steps and business evidence |
| --- | --- |
| SSO | Actual browser → IdP → platform; verify enterprise and local permissions. Reject invalid/replayed/expired state and ticket, wrong identity and disabled users. Record binding/session outcomes and distinguish IdP disablement from existing-session revocation. |
| OA | Dedicated offboarding test employee and Keys; record initial quota. Actual signed event must disable user, revoke Keys and reconcile decimal refund/log. Replay without double refund; drain and retry the same event. Invalid signature/source/disabled configuration must not mutate business. Correlate OA event ID. |
| Notifications | Authorized manual test with correlation ID, stages and masked destination; recipient confirms receipt, content, enterprise and attachment after server acceptance. Trigger real policy → event → queue → Poller → receipt. Check in-app inbox/read state/tenant isolation; controlled failure, backoff, recovery and suppressed-state ownership. |
| Approvals | Employee submits; only designated approver can act, including tenant boundaries. Intermediate steps do not alter business. Final result agrees with records, approver, quota transaction or cost version. Rejection/cancellation/replay/concurrency must not apply twice or overwrite terminal state. Check disabled-template semantics and obtain sign-off. |
| Provider / local inference | Enumerate enabled account/model/protocol/stream combinations. Dedicated platform Key completes non-streaming and streaming calls; reconcile request ID, attempts, usage, quota and cost. Check wrong Key, timeout, disconnect and unknown usage without assuming zero consumption. Verify tenant, alias routing and window/source correctness; record untested combinations. |

## 5. Copyable evidence record

Keep deployment-specific records privately; do not commit business attachments. Blank and not-applicable fields are not passes.

| Field | Value |
| --- | --- |
| Acceptance ID / date / executor / business reviewer | Pending |
| Candidate SHA / clean worktree / dependency digest | Pending |
| Environment, topology, versions, deployment batch | Pending |
| Redacted enterprise/integration identity / scope / exclusions | Pending |
| Configuration reference and revision | No secret values |
| Scenario, input, initial state | Pending |
| Expected / actual business result | Record separately |
| Evidence | Request/event/approval/transaction/correlation IDs and redacted screenshot location |
| Status | Disabled / configuration missing / local pending / local passed / real pending / failed / real passed |
| Recipient or business confirmation and timestamp | Not inferred from HTTP status |
| Defect, recovery result, limits, follow-up owner | Pending |

Close R09 only when enabled integrations have complete real evidence, failures are resolved and exclusions documented. Full regression and R10 fault drills remain separate evidence.

## Additional local hardening

R10 failure policy, real local Redis disconnection/recovery and seven-role browser checks are implemented. See [local hardening](local-hardening.md). Actual IdP/OA/notification/model integrations remain separate environment evidence.

## 1.12.6 cache observation and continuation acceptance

1. Query `/api/v1/analytics/cache` as a cost-visible role. Verify enterprise, department, project, request, account, access-key, provider, protocol and model filters; employees cannot read this aggregate. Use timezone-aware timestamps and verify the `prepared_at` half-open interval, seven-day default and rejection beyond 31 days. Current-page usage-record ratios are not full-window results.
2. Exercise missing native cache fields, explicit zero, positive values and interrupted streams. Missing/incomplete evidence stays unknown; valid zero is known; zero input denominators return null. Check read/write field presence without treating normalized default zero as explicit upstream evidence. Omitted Anthropic writes display null, and OpenAI total input must not add cached reads twice.
3. Use one logical request with an earlier cache hit and an unknown final attempt. Attempt coverage counts both; logical request count is one and remains unknown. Excluding the final attempt with a filter cannot promote an earlier hit. Idempotent replay, reversals and correction facts must not increase logical request counts.
4. Request diagnostics remain restricted to cost-visible roles. Session/prefix/account-group values are scoped HMACs, not plaintext prompts, credentials or proof of actual upstream cache-key equality. Account groups are not cache domains. Selection latency excludes other admission/queue work. TTFT starts before upstream send and ends at the first parsed text/tool delta, not a role/usage frame or first byte. Non-streaming, historical and interrupted missing observations remain null.
5. Protocol capability headers are disabled by default. Unapproved beta tokens must fail; approved requests may forward only the current protocol allowlist and explicitly enabled `bustoken-<HMAC>` session/conversation values. Test malformed tokens, unknown config keys and attempted Authorization/Cookie/API-key forwarding. Mixed candidate capabilities must not silently drop a requested beta.
6. Continue a newly successful Responses result under the same enterprise and platform Access Key, preserving account, endpoint, model and credential epoch. Reject a wrong key, another enterprise, unknown/case-changed IDs, unproven historical records and ambiguous matches. Account disablement, candidate removal, credential rotation or endpoint changes must not trigger account-changing continuation. `store=false` creates no association. Local ownership does not guarantee upstream retention.

Retain the tested revision, time window, filters, known/unknown counts, both metric bases and a simulated/real label. Actual cache-impact reports must provide percentage-point and relative changes, input-token weighting and evidence coverage; missing observations are not misses. This round makes no paid upstream calls. Users run actual supplier A/B measurements separately.
