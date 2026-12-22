# 02 Gateway queueing, admission and SSE

[简体中文](../02-网关请求与内容安全.md) | **English**

Current application version: **1.12.10**. This guide describes the current Python source. Validate deployment and external systems separately; see [support](../../../../SUPPORT.en.md).

## 1. Bounded input queue and body ownership

```mermaid
flowchart TD
  Request["Incoming HTTP"] --> Model{"Model route requiring a body?"}
  Model -- Yes --> Slot{"Preparation slot available; no earlier waiter?"}
  Slot -- Yes --> Read["Acquire input lease and read"]
  Slot -- No --> Queue{"Fewer than 32 waiters?"}
  Queue -- No --> Full["429 REQUEST_INPUT_QUEUE_FULL"]
  Queue -- Yes --> Wait["Wait up to 15 seconds within input deadline"]
  Wait --> Outcome{"Lease acquired?"}
  Outcome -- Yes --> Read
  Outcome -- Timeout --> Timeout["429 REQUEST_INPUT_QUEUE_TIMEOUT"]
  Outcome -- Cancelled --> Cancel["Remove waiter; do not transfer expired lease"]
  Model -- No --> Direct["Body-free reads skip slots; other bodies acquire immediately"]
  Direct --> Saturated["429 REQUEST_BODY_BUSY if body slot unavailable"]
  Read --> Bounds{"Length, encoding, deadline and byte budget valid?"}
  Bounds -- No --> Error["400 / 408 / 413 / 415 / 429; clean input"]
  Bounds -- Yes --> Prepare["Parse and admit; 8 preparation slots by default"]
  Prepare --> Headers["Release slot when response headers are sent"]
  Headers --> Bytes["Release byte responsibility when retained body is closed"]
```

Waiting does not read/cache the body. Reject known invalid encoding, length and declared oversize before reading; recheck actual bytes, deadlines and budget while reading. Bodies above 64 KiB spool to private temporary files, which still count against the retained-byte budget. Body-free reads are not blocked by upload/inference saturation.

Defaults per process: `REQUEST_BODY_MAX_CONCURRENT=8`, `REQUEST_BODY_MAX_QUEUED=32`, queue timeout 15 seconds, shared input timeout 30 seconds and retained-body budget 128 MiB. Model/ordinary/branding/preflight limits are 16/4/6/5 MiB. `REQUEST_MAX_CONCURRENT=32` is a different guard. These are not whole-site capacity, RSS limits or full-stream concurrency. Queue evidence comes from server headers `X-Bustoken-Input-Queued` and `X-Bustoken-Queue-Wait-Seconds`; a 20-second end-to-end first-byte goal is not another hard-coded deadline.

## 2. Three-protocol admission and dispatch gates

```mermaid
flowchart TD
  Protocol["Chat / Responses / Messages"] --> Payload{"Valid object, model, stream and protocol parameters?"}
  Payload -- No --> Invalid["Protocol error; no dispatch"]
  Payload -- Yes --> Identity["API key, enterprise, source and authorization"]
  Identity --> Safety["Input policy; durable audit handoff"]
  Safety --> Limits{"User rate/concurrency permit?"}
  Limits -- No --> Busy["RPM 429 or concurrency/dependency 503"]
  Limits -- Yes --> Existing{"Existing idempotency identity?"}
  Existing -- Yes --> Replay["Verify payload and replay state or conflict"]
  Existing -- No --> License["Fresh independent read transaction: signature, validity, users"]
  License --> Resolve["Resolve model, governance scope and frozen candidates"]
  Resolve --> Continuation["Responses continuation binds original enterprise, key and account"]
  Continuation --> Admit["Atomic identity/admission transaction"]
  Admit --> Freeze["Freeze all candidate prices, overdraft policy and current-cycle base"]
  Freeze --> Dispatch["Reserve using admission snapshot; dispatch actual account"]
```

Routes are `/v1/chat/completions`, `/v1/responses` and `/v1/messages`; the first two use Bearer, Messages uses `x-api-key`. Licensing reads use a fresh transaction from an independent pool and do not commit caller business work. Existing accepted idempotent results are not treated as new licensed admissions. Rejections release permits. License denial is 403; unavailable checks are 503. Branches preserve their native error semantics.

Overdraft is disabled by default. When enabled, admission uses the request's frozen policy, valid current-cycle base and locked account balances without inventing credits. Additional consumed usage increases pending settlement responsibility atomically and cannot be spent again. Later policy changes do not rewrite accepted requests.

## 3. Content safety and actual coverage

```mermaid
flowchart TD
  Input["Model input and policy version"] --> Skip{"Detection skipped; no active redaction?"}
  Skip -- Yes --> Decision["Explicit policy decision and coverage status"]
  Skip -- No --> Coverage{"Actual supported coverage?"}
  Coverage -- No --> Unsupported["Reject unsupported setup or record uncovered"]
  Coverage -- Yes --> Stages["Enabled redaction, rules and external review"]
  Stages --> Result{"Pass, hit, failure or timeout"}
  Result --> Policy["Configured action/failure policy with evidence"]
  Unsupported --> Decision
  Policy --> Decision
  Decision --> Audit["Database or durable spool handoff"]
  Audit --> Forward["Continue, redact or block"]
  Audit --> Consumer["Idempotent audit projection and content chain"]
  Output["Model output"] --> Disabled["OUTPUT_VALIDATION_AVAILABLE=false"]
```

The no-detection path does not scan rules or call external reviewers. Rule/external decisions finish before dispatch. Consumers handle projections and content chains without making inference wait for projection. When both DB and spool fail, record a gap and alert without changing the already formed policy decision. External-review HTTP pools are separate from model long-stream pools. Output validation is unavailable and must not be represented as performed.

## 4. SSE ownership, cancellation and economic finality

```mermaid
flowchart TD
  Stream["Open LiveGatewayStream"] --> Owner["GatewayStreamingResponse owns stream and iterator"]
  Owner --> Send["Send events with bounded read-ahead"]
  Send --> State{"Stream outcome"}
  State -- Complete --> Usage["Extract usage and terminal evidence"]
  State -- Error --> Frame["Safe protocol error event; status already sent"]
  State -- Disconnect/slow-write --> Cancel["Cancel reads and sends"]
  Usage --> Close["Await nested stream cleanup"]
  Frame --> Close
  Cancel --> Close
  Close --> Evidence{"Consumption established?"}
  Evidence -- Usage --> Handoff["Persist evidence, task and governance/supply liability atomically"]
  Handoff --> ReleaseExecution["Release execution resources after commit"]
  ReleaseExecution --> Mode{"Async normal settlement enabled?"}
  Mode -- No:default --> Account["Idempotent online accounting"]
  Mode -- Yes --> Pending["Response completes; accounting_pending"]
  Pending --> Worker["gateway-settlement Poller"]
  Worker --> Account
  Account --> Final["accounted after supply settlement"]
  Evidence -- Explicit:no-consumption --> Release["Release under state machine"]
  Evidence -- Unknown --> Unknown["Retain responsibility for bounded recovery"]
```

An owned stream must close even before iteration begins. `GATEWAY_ASYNC_SETTLEMENT_ENABLED=false` is the default. Enabling changes normal terminal handoff; consumers still drain existing work after disabling it. The settlement job runs bounded passes every second by default. Retry/permanent failures retain responsibility and do not become unknown-deadline work. A successfully delivered response can be `completed` while finance remains `accounting_pending`. Error frames, cancellation, disconnect and unknown are distinct; a failed final frame must not duplicate accounting.

Default ASGI send timeout is 30 seconds per header/chunk/final frame, not total stream lifetime. Attempt deadline 300 seconds, heartbeat 15 seconds, resource lease 120 seconds, quota reservation 600 seconds and unknown deadline 86,400 seconds govern different responsibilities. Parse cross-chunk SSE, CRLF/LF, event boundaries and errors. Once streaming begins, do not rotate accounts and replay the complete request.

## Review boundaries

Responses continuation accepts only locally confirmed completed/storable responses, without backfilling old responses. Revalidate original account, endpoint, model and credential version; invalid bindings fail rather than switch accounts. Provider protocol-header allowlists default off. Session/conversation forwarding uses enterprise/key-isolated HMAC.

Cache fields, selection reasons and stream TTFT are diagnostics. They do not change frozen prices or accounting idempotency. Missing fields remain unknown; explicit zero in a complete response is known zero. Aggregate token ratios by attempt and separately report logical-request hit rate from final attempts. Static-prefix HMAC is not a provider cache key.

JSON/SSE errors redact credentials while preserving protocol/status/retry semantics. Management validation errors omit rejected input/context. Normal model content is passed through; error redaction does not imply output safety review.

## Source references

[request_body.py](../../../app/core/request_body.py), [.env.example](../../../.env.example), [proxy_api.py](../../../app/domains/accounting/proxy_api.py), [gateway_admission.py](../../../app/domains/accounting/gateway_admission.py), [gateway.py](../../../app/domains/accounting/gateway.py), [user_request_limiter.py](../../../app/domains/platform/services/user_request_limiter.py), [licensing_enforcement.py](../../../app/domains/platform/services/licensing_enforcement.py), [overdraft.py](../../../app/domains/governance/overdraft.py), [ledger.py](../../../app/domains/governance/ledger.py), [content_safety.py](../../../app/domains/integrations/content_safety.py), [content_safety_coverage.py](../../../app/domains/integrations/content_safety_coverage.py), [content_integrity.py](../../../app/domains/integrations/content_integrity.py), [content_safety_client.py](../../../app/utils/content_safety_client.py), [gateway_streaming.py](../../../app/domains/accounting/gateway_streaming.py), [gateway_runtime.py](../../../app/domains/accounting/gateway_runtime.py), [task_cleanup.py](../../../app/utils/task_cleanup.py), [gateway_settlement.py](../../../app/domains/accounting/gateway_settlement.py), [request_audit_middleware.py](../../../app/domains/integrations/request_audit_middleware.py), [response_affinity.py](../../../app/domains/accounting/response_affinity.py), [protocol_headers.py](../../../app/domains/accounting/protocol_headers.py), [cache_api.py](../../../app/domains/analytics/cache_api.py), [exceptions.py](../../../app/core/exceptions.py).
