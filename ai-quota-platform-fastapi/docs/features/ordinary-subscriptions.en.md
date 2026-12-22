# Ordinary subscriptions and four-band capacity estimates

[简体中文](ordinary-subscriptions.md) | **English**

Current public baseline: **1.12.10**. Ordinary subscriptions use the shared admission-time pricing snapshot.

Every subscription maintains procurement amount, payment currency and billing period. Model requests require complete normalized model usage and use the enterprise original-price catalog, supplier/account multiplier, dimension-specific time factors and central QUOTA-EQ conversion. Admission freezes prices for queued requests, retries, account switches and streaming completion. Procurement cost allocation and financial FX remain separate.

Provider credits and request counts are observation units only. Product types, included native quantities, request weights, per-request credit reservation, credit extraction pointers, native conversion tariffs and their ledgers are removed. There is no additional internal currency, seven-day calibration or approval workflow.

## Configure and inspect

Maintain commercial terms in the existing Subscription Products page. On a bound account, open its existing quota drawer, query upstream quota, enable four-band capacity estimation and select a resource returning both package total and remaining quota. Configuration and results stay in this drawer.

Select the actual package total, not a weekly or five-hour rate limit presented as monthly capacity. A percentage-only or remaining-only response cannot establish a valid sample. Active polls and manual queries through the shared HTTP component use the same estimator. Version 1.12.4 removes passive header collection; historical observations retain their source labels. Sampling is opt-in for enterprise subscription accounts.

## Calculation

```text
Estimated full-package QUOTA-EQ
= settled QUOTA-EQ between baseline and observation
  × package total / provider consumption over the same interval
```

Triggers are strictly above 25%, 50%, 75%, and at zero remaining for 100%. A 32% observation can trigger the 25% band. A jump from 20% to 60% records one actual 50%-band sample; it does not invent a 25% observation. A persisted cycle/band key suppresses repeated polling and restart duplicates.

The first complete observation establishes a baseline. Mid-cycle adoption excludes earlier consumption from both sides of the ratio. Resets, top-ups, changed totals, resources, source versions or commercial periods start a new baseline. Disabling or replacing settings preserves history.

Samples use charged historical amounts and effective reversal/replacement facts, never current catalog revaluation. In-flight, unknown or estimated usage keeps a band pending, including 100%. The regular Poller completes pending accounting even without a new quota observation. Missing usable platform usage or an unrepresentable result is reported as insufficient, not zero capacity.

Estimates are informational and do not change prices, multipliers, quota balances or bills. External use of the same supplier account or delayed provider balance updates can distort the sample; actual percentage, observation time and sample quantities are shown.

## API and upgrade

The existing account `quota-detail` response adds `capacity` with configuration and the latest six observation cycles. `PUT /api/v1/provider-accounts/{id}/capacity-estimation` accepts account `version`, `enabled`, and the selected `window_type` / `native_resource_code` when enabled. Existing supply configuration permissions and tenant boundaries apply; stale versions return 409.

Two observation tables, `subscription_capacity_cycles` and `subscription_capacity_estimates`, replace the removed native request/credit ledgers. Account configuration is stored in `capacity_estimation_config`. Native billing fields are removed from product versions, pricing rules, attempts and commercial cycles while procurement amounts and periods remain.

For the historical 1.12.6 target, verify 1.12.3 and then apply the applicable 1.12.4 quota-retirement, 1.12.5 service-tier pricing/import and 1.12.6 Responses continuation-ownership increments in order. Resolve retired queries and enabled unpublished routes first. Before 1.12.5, stop new admissions, wait for in-flight requests and active reservations to finish, then stop API/Poller. See the complete registered 1.12.1–1.12.6 [SQL chain](../sql/README.md) and [tier-pricing guide](service-tier-pricing.en.md).
