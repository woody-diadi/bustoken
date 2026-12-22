# 05 Background work and operations

[简体中文](../05-后台任务与运营闭环.md) | **English**

Current application version: **1.12.10**. This guide describes the current Python source. Validate deployment and external systems separately; see [support](../../../../SUPPORT.en.md).

## 1. Latest-only claims and leases

```mermaid
flowchart TD
  Registry["Load role registry: 17 Poller / 4 audit jobs"] --> Role{"Name allowed for current role?"}
  Role -- No --> Invalid["Reject unknown or cross-role configuration"]
  Role -- Yes --> Enabled{"Enabled in this process?"}
  Enabled -- No --> Registered["Registered; no execution loop"]
  Enabled -- Yes --> Claim{"Due and claim available?"}
  Claim -- No --> Wait["Bounded wait, then recheck"]
  Wait --> Claim
  Claim -- Yes --> Renew["Renew first; run lease renewal alongside runner"]
  Renew --> Owned{"Valid claim still held?"}
  Owned -- No --> Cancel["Cancel runner; stale owner cannot complete"]
  Owned -- Yes --> Runner["One bounded business pass"]
  Runner --> Finish{"Token and deadline match at completion?"}
  Finish -- Yes --> Done["Persist counts/outcome and advance successful time slot"]
  Finish -- No --> Lost["LeaseLost; do not record success"]
  Runner -- Failure --> Release["Bounded release; recover after lease expiry if needed"]
  Cancel --> Release
```

Claims/renewals use database time and completion checks the claim token. Defaults are a 120-second lease, five-second retry and 60-second graceful shutdown; job intervals follow their own settings. `POLLER_ENABLED_JOBS` / `POLLER_DISABLED_JOBS` and `AUDIT_CONSUMER_ENABLED_JOBS` / `AUDIT_CONSUMER_DISABLED_JOBS` apply only to their role, including `*`. Combined/API loops and old merged job lists are unsupported.

## 2. Audit delivery, spool and projection

```mermaid
flowchart TD
  Request["Request/content events with original trace and stable event_id"] --> Delivery["Bounded durable gateway handoff"]
  Delivery --> DB{"Database persistence succeeds?"}
  DB -- Yes --> Events["Durable events"]
  DB -- No --> Spool{"Durable spool succeeds?"}
  Spool -- Yes --> Replay["request-audit consumer replay"]
  Replay --> Events
  Spool -- No --> Gap["Record gap and independent alert; retain business decision"]
  Events --> Projection["Idempotent sequence-monotonic projection"]
  Projection --> API["Tenant/role-scoped audit queries"]
  Admin["Management transaction"] --> Outbox["Audit outbox"]
  Outbox --> Audit["audit-outbox consumer"]
  Events --> Chain["Content chain and checkpoint verification"]
  Audit --> Reports["audit-compliance reports"]
```

Single-instance MySQL budgets are management 8, gateway 16, audit API 4, audit consumer 4 and Poller 10, including auxiliaries; scale by instances/workers. Gateway producers and audit consumers must share restricted durable spool storage. `/tmp`, container layers and identical paths on different hosts are not shared durable storage.

If both DB and spool fail, evidence is not saved. Best-effort asynchronous monitor checkpoints do not prove audit durability. Gateway probes expose database-independent counters; protected recording-state APIs aggregate shared status. Monitor each producer independently. Normal model bodies do not enter request audit; content evidence retains redaction, truncation and permissions. A valid hash chain and complete independent checkpoint coverage are separate conclusions.

## 3. Operational workflows and business outcomes

```mermaid
flowchart TD
  Facts["Usage, cost and operational facts"] --> Rules["Alerts, SLA, exports or compliance requests"]
  Rules --> License{"New commercial action/schedule licensed?"}
  License -- No --> Deny["Reject new work or disable plan; preserve history/security/recovery"]
  License -- Yes --> Job["Durable task/event"]
  Job --> Consumer["Owning Poller or audit consumer"]
  Consumer --> Outcome{"Business outcome"}
  Outcome -- Success --> Result["File, state or delivery receipt"]
  Outcome -- Retryable --> Backoff["Bounded backoff and later pass"]
  Backoff --> Consumer
  Outcome -- Failed/expired --> Failure["Explicit failure/expiry; no successful download"]
  Result --> User["Query, confirm, download or audit"]
  Result --> Archive["Policy-bound retention"]
  User --> Guard["File permission, readiness and expiry checks"]
```

Audit compliance belongs to audit-consumer; the other illustrated operational jobs belong to Poller. Accepted tasks finish under their original rules. Expired report schedules require a valid replacement license and manual re-enablement; no automatic catch-up is sent. SMTP acceptance does not prove recipient delivery. Runner success is not every item's success: inspect counts/outcome. Distinguish pending and expired reports, and do not save JSON errors as files.

## 4. Operation and fault recovery

```mermaid
flowchart TD
  Failure["Process/dependency failure or stale attempt"] --> Observe["Health, resources, unknown responsibility and task freshness"]
  Observe --> Stop{"Withdraw traffic?"}
  Stop -- Yes --> Drain["Withdraw readiness; stop admission and drain within bounds"]
  Stop -- No --> Recover["Advance normal settlement and unknown recovery separately"]
  Drain --> Preserve["Keep unfinished facts, spool and responsibility"]
  Preserve --> Recover
  Recover --> Settlement["gateway-settlement claims and version fencing"]
  Settlement --> Result{"Settlement outcome"}
  Result -- Success --> Check["Exact identity, idempotent progress and reconciliation"]
  Result -- Retryable --> Backoff["Bounded retry"]
  Backoff --> Settlement
  Result -- Permanent --> Retain["Retain responsibility and alert"]
  Retain --> Operator["Authorized, version-checked and audited local requeue"]
  Operator --> Settlement
  Recover -- Unknown/compensation --> Check
  Check --> Ready{"Dependencies and critical responsibilities acceptable?"}
  Ready -- No --> Escalate["Retain alerts; investigate"]
  Ready -- Yes --> Resume["Resume under the actual operations procedure"]
```

Shutdown must await owned cleanup tasks; zeroed counters after restart do not prove resources closed correctly. Async settlement defaults off. Enabling it hands off only after terminal evidence and responsibilities commit; the job defaults to one-second passes. Disabling does not stop existing consumers. Governance quota, provider caps and windows remain reserved until their respective settlement completes, regardless of execution-lease release, job failure or reservation age.

Normal pending settlement does not depend on the unknown deadline. Manual permanent-failure requeue checks administrator identity and version, appends audit and grants a bounded retry budget without resetting facts or amounts.

## Review boundaries

The registry contains 21 names, returned as 17 or 4 for the supported roles. Registration does not mean a deployment enabled a job.

| Role/domain | Registered names |
| --- | --- |
| Audit evidence/compliance (4) | audit-outbox, request-audit, content-integrity, audit-compliance |
| Poller events/quota/cycles (4) | business-outbox, reservation-expiry, quota-cycles, unknown-usage-deadlines |
| Poller supply (3) | account-quota-poll, local-inference-health, local-model-sync |
| Poller cost/recovery (5) | costing-compensation, subscription-lifecycle, subscription-closing, gateway-recovery, gateway-settlement |
| Poller operations (5) | enterprise-alerting, token-cleanup, exports, sla-operations, archive-lifecycle |

Use the [deployment](../../en/operations/linux-deploy.md), [settlement recovery](../../en/operations/settlement-recovery.md) and [backup/recovery](../../en/backup-recovery.md) guides. A documentation diagram does not establish deployment or live recovery acceptance.

## Source references

[registry.py](../../../app/background/registry.py), [claims.py](../../../app/background/claims.py), [runtime.py](../../../app/background/runtime.py), [results.py](../../../app/background/results.py), [request_audit.py](../../../app/domains/integrations/request_audit.py), [request_audit_writer.py](../../../app/domains/integrations/request_audit_writer.py), [request_audit_projection.py](../../../app/domains/integrations/request_audit_projection.py), [audit_service.py](../../../app/domains/platform/services/audit_service.py), [content_integrity_verification.py](../../../app/domains/integrations/content_integrity_verification.py), [database.py](../../../app/core/database.py), [background_runtime.py](../../../app/domains/background_runtime.py), [runtime.py](../../../app/domains/alerting/runtime.py), [audit_compliance.py](../../../app/domains/platform/api/audit_compliance.py), [runtime.py](../../../app/domains/archival/runtime.py), [gateway_workers.py](../../../app/domains/accounting/gateway_workers.py), [main.py](../../../app/main.py), [poller.py](../../../app/poller.py), [health.py](../../../app/background/health.py), [resources.py](../../../app/core/resources.py), [gateway_settlement.py](../../../app/domains/accounting/gateway_settlement.py), [settlement_maintenance.py](../../../app/domains/accounting/settlement_maintenance.py).
