# Model and provider center / Integrated provider configuration

[简体中文](provider-configuration-workspace.md) | **English**

This guide describes the **1.12.10** Python implementation. See [support and compatibility](../../../SUPPORT.en.md) for deployment scope and [service tiers](service-tier-pricing.en.md) for tier pricing and manual imports.

## Draft, preview and apply

Open **Model and provider center** from Supply, **Configure models and billing** on a provider or account, or **Save and configure models** after saving a provider.

The workspace keeps an explicit enterprise, provider and source-account context. Select upstream models, collection sources, client aliases, provider enablement and account enablement. Enterprise roles maintain collections, sources, aliases and direct prices. Platform administrators have a read-only overview and cannot discover or write enterprise business configuration.

Ordinary PAYG uses enterprise-wide model base prices. Providers maintain multipliers and model/dimension calendars; account contracts override only the base multiplier. Open the full billing workspace without losing context to edit or import prices, configure weekly windows and future date exceptions, preview and publish. Apply creates a multiplier version without copying base model prices. Subscription accounts still bind published product versions through the subscription domain, preserving commercial terms and actual-cost verification. See the [pricing contract](payg-original-prices.en.md).

Account synchronization covers existing accounts in the current enterprise/provider only. Save source-account edits; targets default to filling missing settings, with explicit overwrite available. Provider defaults are shared defaults rather than copies of each account contract. Fill-missing preserves existing subscriptions/contracts and exempt accounts remain exempt. Copy only model switches and selected billing settings. Do not copy identity, credentials, endpoints, balances, cost history, rate limits, pools or routes. Missing target discovery evidence yields a pending-verification receipt; discovery records are never fabricated. Future accounts do not inherit automatically.

Drafts persist as a whole; saving does not change effective configuration. Preview runs the real write path inside rolled-back savepoints and reports accounts affected by shared mappings plus per-account outcomes. Apply checks draft version, configuration digest, current price/alias versions and a ten-minute validity window. Shared model changes run first. Each account applies atomically within its own savepoint: failures roll back that account while others may succeed. Operation IDs make repeated requests return the same receipt. Retry keeps settings, processes failed accounts only and does not repeat shared writes. Completed drafts are immutable; save subsequent edits as a new draft.

API prefix: `/api/v1/providers/{provider_id}/configuration-workspace`. GET retrieves configuration, latest drafts and receipts; POST `/drafts` saves; POST `/drafts/{id}/preview` previews; POST `/drafts/{id}/apply` applies; GET `/operations/{id}` reads a receipt. Every endpoint checks enterprise scope and capabilities. Viewing requires supply read/management; editing requires supply management; price drafting/publication requires the corresponding pricing capability; collection and alias changes require current-enterprise authorization.

The current full schema includes `provider_configuration_drafts` and `provider_configuration_operations`. Fresh databases use the current full schema and production seed. Do not replay pre-publication migrations or delete published prices to undo an update.

## Model discovery and readiness

**Discover models** can target a source account or source plus synchronization targets. Each account requests the remote list using its own connection settings. Lists provide positive discovery evidence; absence from a paginated response does not prove removal. Remote names must match exactly and existing manual disablement is preserved. Newly discovered entries await review. Suggestions map only unique standard-code or active-alias matches; ambiguous entries stay unmapped. Suggestions require preview and apply.

Local discovery uses background jobs and reports success only after completion. Stopped jobs or jobs exceeding two minutes show processing; inspect the provider job and refresh the workspace. Merging results preserves mapping/price edits and invalidates old previews. Remote discovery follows existing administrator/enterprise-owner permissions; local discovery requires supply management.

Model details combine enterprise collections, frozen prices, dimensions, aliases, provider models, actual account remote names, enablement and versioned prices. Prices distinguish account contracts from provider defaults and show account name, native unit price, version and effective time. Explicit enterprise filters apply; output excludes account credentials.

Readiness checks saved configuration only. Choose account, protocol, service tier and optional alias. Selecting a real invocation key runs the production route resolver for that key's policy and candidates. The actual attempt-price resolver and cost-version selector preserve subscription → account contract → provider-default precedence and enabled collection plans. Results explain missing mappings, unreviewed/disabled models, protocol incompatibility, missing prices and unmatched routes. Disabled/expired keys and disallowed protocols fail; MySQL times are compared in UTC. Without a key, only model/price checks run and overall readiness is not claimed. Checks do not reserve quota, occupy concurrency or perform inference. Real admission still checks user/organization authorization, live quota, health and concurrency.

Gateway routing reads `remote_model_id` from the account binding and persists it in the attempt pricing snapshot. Ordinary and streaming dispatch use the frozen name and recheck that the binding remains enabled, discovered and unchanged. Drift prevents sending to the wrong model. Recovery reads the frozen `remote_model_id` from the attempt record without consulting the mutable model catalog. Local trial inference uses the same remote-name reader.

Legacy system model forms link to the center. Enterprise local-model review opens the matching provider/account/model workspace. System-level local nodes retain administrator mapping with standard-model name search. Finance keeps enterprise price catalogs and quotes. Pool/routing/provider links retain enterprise context.

Related endpoints:

- `POST /api/v1/providers/{provider_id}/configuration-workspace/readiness`
- `GET /api/v1/model-provider-center/models/{model_id}?enterprise_id=...`

## Entry points and time-based pricing

Provider, account and pool entries carry their provider context. Balance/quota query sources use separate configuration. For proportional policies spanning providers, first select a provider in the detail menu. System resources and mismatched ownership disable the entry with a reason; read-only roles retain their viewable entry. The center is the unified model entry.

Base prices, provider multipliers/time bands and publication share one billing workspace. Published catalog versions are immutable. Saving edits creates a draft; publication affects new admissions only. Calendars support dimension-specific multipliers, IANA zones, weekly schedules and future date exceptions. Account overrides change only the base multiplier; subscription bindings do not write PAYG calendars. The backend enforces enterprise and provider ownership throughout.

## Balance and quota queries

Queries use enterprise configuration and read-only templates. Model configuration continues through providers, accounts and pools. All query configurations use the shared `active_http` component, including OpenCode Go, DeepSeek and custom HTTP; model response headers are not quota sources. Readiness uses enabled enterprise collection routes and explicit target pools, with no implicit fallback. See [enterprise queries](enterprise-quota-queries.en.md) for account windows, field mapping and business semantics.

This describes the Python project. Verify interfaces and release status separately for the Go version.

## Collection configuration

Enterprise owners explicitly select confirmed account-model sources, invocation aliases, base prices and route targets, then review and save or enable the collection. Stable collection identity connects pricing, routing and accounting. Administrators can inspect redacted summaries but cannot discover, confirm or write enterprise configuration. Source rules require preview and a matching digest; shared names, pools and models.dev suggestions do not grant authority.

Blank dimensions in an enabled price plan are zero; a missing plan fails closed. Import uses enterprise stable collection codes. Initial omissions become zero, partial updates preserve omitted fields and explicit null clears a dimension. Without a separate tier plan or explicit advanced rule, base prices and neutral multiplier 1 apply. Account multipliers, calendars and advanced rules remain explicit options. Previewing or opening an editor does not publish.
