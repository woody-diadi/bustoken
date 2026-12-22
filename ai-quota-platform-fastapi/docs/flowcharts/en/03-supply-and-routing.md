# 03 Supply onboarding and production routing

[简体中文](../03-供给接入与调度.md) | **English**

Current application version: **1.12.10**. This guide describes the current Python source. Validate deployment and external systems separately; see [support](../../../../SUPPORT.en.md).

## 1. Enterprise workspace to usable supply

```mermaid
flowchart TD
  Operator["Authorized enterprise operator"] --> Draft["Provider workspace draft"]
  Draft --> Config["Credentials, confirmed discovery, collections, aliases and prices"]
  Config --> Prices["Explicit base plan; blank dimensions zero, missing plan blocked"]
  Prices --> Review["Review sources, aliases, prices and route changes"]
  Review --> Preview{"Preview and readiness pass?"}
  Preview -- No --> Fix["Retain draft; report missing/conflicting settings"]
  Preview -- Yes --> Apply["Check version and idempotency; apply configuration"]
  Apply --> Published["Queryable accounts, models, prices and supply relationships"]
  Published --> Gate{"Current account and route pass admission?"}
  Gate -- Yes --> Candidate["Eligible candidate"]
  Gate -- No --> Unavailable["Configuration alone does not prove usability"]
```

Credentials and versions stay within enterprise scope. A platform template is not a shared real account. Draft save, publication and live upstream reachability are different outcomes. See the [provider workspace](../../features/provider-configuration-workspace.en.md) for receipts, per-account savepoints and readiness.

## 2. Freeze candidates, then revalidate production routing

```mermaid
flowchart TD
  Admission["Authorized protocol, model and consumption scope"] --> Route{"Explicit enabled enterprise collection route?"}
  Route -- No --> NoRoute["No fallback to system/default pools"]
  Route -- Yes --> Resolve["Stable collection alias; intersect explicit sources and target pools"]
  Resolve --> Materials["Batch-read pricing within this admission"]
  Materials --> Freeze["Freeze complete candidate prices, tier, calendar, conversion and digest"]
  Freeze --> Attempt["prepare_attempt transaction"]
  Attempt --> State{"Dispatchable request and continuous attempt number?"}
  State -- No --> Conflict["Reject conflict or recover existing attempt"]
  State -- Yes --> Select["Validate digest; select currently usable candidate"]
  Select --> Current{"Enterprise, source, binding, endpoint and live gates still valid?"}
  Current -- No --> Next["Ordinary fallback within frozen candidates; continuation cannot switch account"]
  Current -- Yes --> Reserve["Bind model/cost and reserve from admission snapshot"]
  Reserve --> Commit["Commit prepared state before upstream dispatch"]
```

The separate `SupplyScheduler` component contains scoring/fallback/waiting machinery; its existence does not prove every feature is used by the production gateway. A retryable infrastructure error does not authorize replay of a request with unknown consumption.

## 3. Native quota observation and freshness

```mermaid
flowchart TD
  Scan["account-quota-poll finds due accounts"] --> Claim{"Polling claim available?"}
  Claim -- No --> Skip["Skip pass"]
  Claim -- Yes --> Load["Current source, credentials, mappings and last observation"]
  Load --> Fetch["Bounded HTTP query with lease renewal"]
  Fetch --> Valid{"Query and mapping valid?"}
  Valid -- No --> Failure["Failure/backoff; unknown is not zero"]
  Valid -- Yes --> Owned{"Still current claim owner?"}
  Owned -- No --> Stale["Reject late stale-owner write"]
  Owned -- Yes --> Observe["Store raw windows, balances, times and status"]
  Observe --> Scheduling["Recheck freshness and reservations"]
  Observe --> Capacity{"Capacity estimation enabled; total and remaining complete?"}
  Capacity -- Yes --> Baseline["First observation creates baseline"]
  Baseline --> Bands["Once per 25 / 50 / 75 / 100 percent consumption band"]
  Bands --> Settled{"Interval usage fully settled?"}
  Settled -- No --> Pending["Retain band for later Poller completion"]
  Pending --> Settled
  Settled -- Yes --> Estimate["Settled QUOTA-EQ × total / interval native consumption"]
  Estimate --> Display["Account drawer estimate; no balance or billing mutation"]
```

Claims, network I/O and persistence have distinct ownership boundaries; do not hold database locks over external waits. Upstream `reset_at` cannot reset internal governance balances. Possible reset counts are not supplier promises. All quota queries extend the shared HTTP component; retired response-header collectors are not used. Protocol SSE forwarding and request-usage accounting continue independently.

## 4. Subscriptions and local inference

```mermaid
flowchart TD
  Product["Published subscription product version"] --> Binding["Account cost version and cycle"]
  Binding --> Request["Ordinary request with frozen admission pricing"]
  Request --> Usage["Evidence-based usage facts"]
  Usage --> Closing["Cycle close and actual-cost allocation"]
  Local["Local inference endpoint, model and credentials"] --> Health["Independent health checks/model sync"]
  Health --> Route["Usable supply enters route candidates"]
  Route --> Usage
  Local --> Expense["GPU/server expenses in cost domain"]
  Expense --> Closing
  Closing --> Separate["Costs do not rewrite governance usage"]
```

Supplier credits/request counts are observation units rather than separate billing paths. Supply subscriptions and Community/Commercial signed software licensing are independent: buying an upstream subscription does not enable commercial software components.

## Review boundaries

Check draft/publication distinctions, current bindings and claim fencing. Express unknown, stale observation, zero balance and unlimited values distinctly. Local inference DNS, TLS, connectivity and health remain subject to network policy; do not assume all internal addresses are allowed.

## Source references

[workspace_service.py](../../../app/domains/supply/workspace_service.py), [workspace_readiness.py](../../../app/domains/supply/workspace_readiness.py), [workspace_execution.py](../../../app/domains/supply/workspace_execution.py), [workspace_api.py](../../../app/domains/supply/workspace_api.py), [gateway_admission.py](../../../app/domains/accounting/gateway_admission.py), [collection_candidates.py](../../../app/domains/supply/collection_candidates.py), [gateway_production.py](../../../app/domains/accounting/gateway_production.py), [scheduler.py](../../../app/domains/supply/scheduler_runtime/scheduler.py), [worker.py](../../../app/domains/supply/quota_runtime/worker.py), [](../../../app/domains/supply/quota_runtime/), [subscription_api.py](../../../app/domains/supply/subscription_api.py), [subscription_service.py](../../../app/domains/supply/subscription_service.py), [capacity_estimation.py](../../../app/domains/supply/capacity_estimation.py), [local_inference_worker.py](../../../app/domains/supply/local_inference_worker.py), [lifecycle.py](../../../app/domains/costing/lifecycle.py).
