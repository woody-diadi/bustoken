# Enterprise balance and quota queries

[简体中文](enterprise-quota-queries.md) | **English**

Current public baseline: **1.12.10**.

## 1. Behavior and workflow

The provider-account page retains its table, filters and pagination, with collapsible provider groups. Clicking the quota area opens a right drawer. Per-window platform request/token/amount counters are removed from list rows; detail and usage requests load only when an account is opened.

OpenCode Go now uses the common query runtime and the account's encrypted API key. Its dedicated plugin routes, binding button and components are removed. The Balance & Quota Queries page provides enterprise configuration CRUD, testing, enable/disable, default selection and a read-only built-in template library. Templates expose complete definitions and can be copied when creating an enterprise configuration. Only enterprise configurations can be bound, tested or executed; old system rows are disabled archives.

Create a configuration for the enterprise provider, copy a template if useful, then configure request settings, mapping and polling. Bind an account in the same enterprise/provider with a matching resource mode and save its API key. Test active HTTP configurations using that account and optionally enable on success. Material request/mapping edits require another test and enablement. All configurations use the shared HTTP component. Response-header and hybrid collection are removed; the built-in templates are OpenCode Go usage and DeepSeek balance.

The request definition supports GET/POST, URL, authentication and headers. This change does not add an arbitrary request-body editor; full JSON remains subject to the backend field and network validators. Keys belong to accounts, not public templates or sample responses.

A provider's default configuration prefills new accounts; changing it does not rebind existing accounts. Concurrent default changes are serialized under the provider lock. Unreferenced configurations can be deleted; referenced ones return 409 and must be unbound first. Foreign keys also protect against concurrent binding. Deletion does not remove accounts or accounting history.

## 2. Upstream values and configurable fields

Display only reported upstream fields. Do not derive remaining/used values from a limit or percentage, infer window starts, predict resets or infer reset counts. Missing values are shown as unreported; zero, false, sub-one percentages and balance precision remain intact. Countdown formatting uses an actual upstream reset only.

The public `compile_mappings` / `extract_response_fields` methods serve both runtime collection and sample preview. Preview parses the supplied JSON without accessing upstream services or account secrets, and does not verify a configuration. Every mapping value must be an object with a required `path` and optional `label`, `type`, and `unit` fields. Bare JSONPath strings are rejected. Types are `raw`, `number`, `text`, `time`, and `boolean`. Custom scalar targets use a `field_` prefix; nested objects/arrays, code and arithmetic expressions are not supported as scalar values.

```json
{
  "five_hour.percent": {"path": "$.usage.rolling.percent", "label": "Used percent", "type": "number", "unit": "%"},
  "five_hour.reset_at": {"path": "$.usage.rolling.resetsAt", "label": "Upstream reset", "type": "time"},
  "five_hour.field_requests": {"path": "$.usage.rolling.requests", "label": "Upstream requests", "type": "number", "unit": "requests"}
}
```

The requests example demonstrates configurable extraction, not a promise that OpenCode Go returns that field. Resource identifiers include `five_hour`, `weekly`, `monthly`, and `balance:CNY` / `balance:USD`. The backend validates supported paths, types and size limits.

Snapshot attributes preserve `data_origin=upstream`, `reported_*` values and display metadata. Internal availability can still use explicit percentage normalization and status. Missing resources in a successful response clear old fields; network failures retain the last observation and expose failure status.

## 3. Platform usage statistics

The three independent half-open intervals are rolling last five hours, today from 00:00 Asia/Shanghai, and this week from Monday 00:00 Asia/Shanghai, all ending now. Storage/query timestamps are UTC. These periods do not depend on upstream resets.

Requests count actual dispatched `ProviderAttempt` rows for the authorized enterprise and account, including separately dispatched retries but excluding prepared/cancelled-before-dispatch attempts. Tokens and amounts use effective `UsageRecord` facts, exclude reversals and assign replacements to the original dispatch time. Native currency valuations remain separate by currency. REQUEST, CREDITS and QUOTA-EQ are not cash, and this total is not an official invoice or fixed-subscription cost allocation. `incomplete` indicates missing effective usage/valuation.

## 4. API and implementation

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/provider-quota-source-presets` | Read-only complete templates |
| GET / POST | `/api/v1/provider-quota-sources` | List/create enterprise configurations |
| PATCH / DELETE | `/api/v1/provider-quota-sources/{source_id}` | Update/delete, with reference protection |
| POST | `/api/v1/provider-quota-sources/{source_id}/test` | Test with an account; optionally enable |
| POST | `/api/v1/provider-quota-sources/preview` | Parse a JSON response sample |
| PUT | `/api/v1/provider-accounts/{account_id}/quota-source` | Bind/unbind |
| GET | `/api/v1/provider-accounts/{account_id}/quota-detail` | Upstream detail and collection status |
| GET | `/api/v1/provider-accounts/{account_id}/usage-summary` | Three platform usage periods |

All routes retain authentication, role and enterprise checks. Update old plugin clients using the [current OpenAPI](../openapi/quota_eq_backend_openapi.json). See [common extraction](../../app/domains/supply/quota_runtime/source.py), [worker](../../app/domains/supply/quota_runtime/worker.py), [API](../../app/domains/supply/api.py), [usage aggregation](../../app/domains/supply/account_window_usage.py), and [configuration manager](../../frontend/src/components/supply/QuotaSourceManager.vue).

## 5. Installation and compatibility

Fresh databases use the [current full schema](../sql/full/initial_schema.sql) and [production seed](../sql/seed/seed_data_full.sql). Do not replay pre-publication migration scripts. Normal updates require a verified five-role 1.12.10+ baseline and preserve account IDs, credentials and accounting history. See [support](../../../SUPPORT.en.md) and [SQL initialization](../sql/README.en.md).

OpenCode Go names an upstream subscription product, independent of the separate Go project. Quota queries extend the shared HTTP component. Available QUOTA-EQ and explicitly reported upstream balances remain visible. Historical observations retain their original labels without restarting retired collectors.
