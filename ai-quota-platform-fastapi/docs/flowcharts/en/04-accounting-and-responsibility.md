# 04 Accounting, transactions and responsibility

[简体中文](../04-额度计价与成本账本.md) | **English**

Current application version: **1.12.10**. This guide describes the current Python source. Validate deployment and external systems separately; see [support](../../../../SUPPORT.en.md).

## 1. Three independent facts and valuation

```mermaid
flowchart LR
  Upstream["Native usage, balances and windows"] --> Observation["Supply observation"]
  Response["Response consumption evidence"] --> Usage["Normalized usage facts"]
  Admission["Base price, optional tier/multiplier/calendar and conversion"] --> Frozen["Immutable snapshots for all candidates"]
  Usage --> Valuation["Σ base × usage × H, then × M × QUOTA-EQ conversion"]
  Frozen --> Valuation
  Valuation --> Ledger["Governance ledger"]
  Usage --> Cost["Actual costs and subscriptions"]
  Bills["Bills, cost versions and FX"] --> Cost
  Cost --> Adjust["Reconciliation and appended adjustments"]
  Adjust --> Audit["Retained evidence; no governance rewrite"]
  Observation --> Supply["Availability and resource responsibility"]
```

Native supplier resources, internal QUOTA-EQ and monetary costs have separate units and sources. Admission can reuse already read materials while preserving actual price provenance and overrides. Decimal arithmetic, immutable price/cost versions and evidence are business facts, not editable display values.

## 2. Reservation to settlement or unknown

```mermaid
flowchart TD
  Admit["Create idempotent request; freeze all candidates"] --> Prepare["Prepare attempt and reserve governance/caps/windows/account lease"]
  Prepare --> Dispatch["Persist dispatching, then call upstream"]
  Dispatch --> Evidence{"Consumption evidence"}
  Evidence -- Usage --> Fact["Usage fact with frozen valuation"]
  Fact --> Settle["Atomic settlement, related facts and outbox"]
  Evidence -- Explicit:no-consumption --> Release["Release under current state machine"]
  Evidence -- Incomplete/commit:unknown --> Unknown["unknown_usage retains responsibility"]
  Unknown --> Recover["Identity-bound background recovery"]
  Recover --> Known{"Recovered evidence"}
  Known -- Usage --> Fact
  Known -- No:consumption --> Release
  Known -- Unknown:not:due --> Unknown
  Known -- Unknown:due --> Estimate["Explicit estimated fact and settlement"]
```

Cancellation, missing usage, disconnects and unknown commit outcomes do not prove zero consumption. Release requires positive evidence. Preserve the distinction between estimated and actual usage; corrections use explicit business flows rather than overwriting originals. Existing idempotent requests reuse their original snapshot.

## 3. Online and background lock responsibility

```mermaid
flowchart TD
  Discover["Read-only discovery of tenant/request identity"] --> Fresh["End discovery transaction; begin one-request write"]
  Fresh --> Request["Lock request; reread identity and state"]
  Request --> Existing{"Attempt exists?"}
  Existing -- Yes --> Exact["Refresh exact existing attempt row"]
  Existing -- No --> Probe["Missing-attempt probe under request mutex; no shared gap lock"]
  Probe --> Resources["Acquire preparation resource locks in defined order"]
  Resources --> Create["Create continuous attempt sequence"]
  Exact --> Mutation["Acquire required terminal account/reservation locks"]
  Create --> Commit["Commit before external waiting"]
  Mutation --> Commit
  Commit --> Next["Release this request before next background item"]
```

The preparation port orders request/quota reservation → provider-cap projection → account windows → account lease → new attempt. Existing-attempt recovery uses an exact row. This is not a universal lock order: cycle operations use the account-first protocol below. Locked current rows are authoritative; discovery ORM snapshots are not. Background candidates use short transactions and skip locked work rather than holding a batch over network I/O.

Pricing distinguishes lock intent. A frozen central policy uses a shared lock with enterprise shared admission or exclusive drafting/publication locks. Central configuration writes take exclusive locks. A first-freeze write takes central exclusive directly to avoid lock-upgrade deadlocks. Read central policy under the lock, not an older repeatable-read snapshot. Fetch external prices outside locks, then revalidate versions in the write transaction.

## 4. Governance, cycles and actual-cost closure

```mermaid
flowchart TD
  Command["Allocate, adjust, reclaim, close key/project"] --> Guard{"Role, scope, reason and idempotency valid?"}
  Guard -- No --> Refuse["Reject; preserve balances"]
  Guard -- Yes --> Accounts["Lock complete account set and projections in stable order"]
  Cycle["Discover cycle scalar identity"] --> Accounts
  Accounts --> Binding{"Policy and ownership still match?"}
  Binding -- No --> Conflict["Conflict/retry; do not chase changed ownership"]
  Binding -- Yes --> Liability{"Blocking outstanding responsibility?"}
  Liability -- Yes --> Pending["Wait/reject; do not erase liabilities"]
  Liability -- No --> Ledger["Atomic ledger entries and state"]
  Statement["Bill settlement/reconciliation"] --> CostTx["One financial transaction"]
  CostTx --> Append["Append cost difference without changing governance usage"]
```

Cycle discovery carries scalar identity only. A fresh write transaction locks the full account set before policy/cycle rows and rechecks bindings. Failure of one item must not claim batch-wide success or erase already committed earlier items.

## Review boundaries

Repeated requests, terminal callbacks and recovery must not duplicate accounting; conflicting payloads fail. Investigate final durable facts after lock waits, cancellation or disconnected commits: missing client acknowledgement is not rollback evidence. Validate tenant scope, negative values/precision, cycle zones, outstanding liabilities and appended bill adjustments separately.

## Source references

[application.py](../../../app/domains/accounting/application.py), [model_prices.py](../../../app/domains/accounting/model_prices.py), [payg_schedule.py](../../../app/domains/accounting/payg_schedule.py), [pricing_resolver.py](../../../app/domains/accounting/pricing_resolver.py), [ledger.py](../../../app/domains/governance/ledger.py), [application.py](../../../app/domains/costing/application.py), [gateway_runtime.py](../../../app/domains/accounting/gateway_runtime.py), [gateway_production.py](../../../app/domains/accounting/gateway_production.py), [gateway_workers.py](../../../app/domains/accounting/gateway_workers.py), [reset_runtime.py](../../../app/domains/governance/reset_runtime.py), [request_locks.py](../../../app/domains/accounting/request_locks.py), [pricing_lock.py](../../../app/domains/accounting/pricing_lock.py), [cycle_locks.py](../../../app/domains/governance/cycle_locks.py), [key_lifecycle.py](../../../app/domains/governance/key_lifecycle.py), [project_quota.py](../../../app/domains/governance/project_quota.py), [statement_settlement.py](../../../app/domains/costing/statement_settlement.py), [reconciliation_mutations.py](../../../app/domains/costing/reconciliation_mutations.py).
