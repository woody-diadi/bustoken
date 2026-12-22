# Pay-as-you-go pricing: base prices, multipliers and calendars

[简体中文](payg-original-prices.md) | **English**

Current public baseline: **1.12.10**. All ordinary subscriptions use this pricing path; see [subscription capacity estimates](ordinary-subscriptions.en.md).

## Configuration order

Open **Model base prices and PAYG**, or **Base prices, multipliers and time bands** in the provider workspace. The three tabs retain enterprise, provider and selected version: model base prices → provider multipliers and time bands → preview and publish. Enterprise owners maintain collection base prices; platform administrators maintain only centralized conversion settings.

Catalogs belong to their enterprise. Each collection explicitly selects a saved price plan shared by its sources and aliases. Prices use the collection's stable identity; invocation aliases are not accounting primary keys. Code contracts normalize protocol and dimension names. Store `price_amount`, `currency` and `unit_size`; users need not calculate QUOTA-EQ unit prices.

Providers configure base multiplier M and calendars. An account contract overrides only M and uses the provider calendar:

```text
Σ(usage per dimension / unit size × model base price × dimension time factor H)
× provider M (or account M when a contract exists)
× centralized QUOTA-EQ conversion rate
```

Central conversion defines the deployment's QUOTA-EQ reference currency. Same-currency conversion is 1; cross-currency conversion uses the version effective at admission. Provider procurement costs, subscription amounts and financial reporting exchange rates remain separate. Governance consumption does not change contract currencies.

## JSON import

```json
{
  "format_version": 1,
  "models": [
    {
      "model": "mc_example_stable_code",
      "service_tier": "default",
      "currency": "CNY",
      "prices": {
        "input_tokens": { "price": "2", "unit_size": "1000000" },
        "output_tokens": { "price": "8", "unit_size": "1000000" }
      }
    }
  ]
}
```

Use decimal strings with at most 12 integer and 12 fractional digits. Prices may be zero; unit sizes and multipliers must be positive. Currencies are `CNY` or `USD`; tiers are `default`, `batch` or `priority`. Dimensions are `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_creation_tokens`, `reasoning_tokens`, `image` and `audio_second`. Missing dimensions in a saved, enabled plan and explicit zero prices are free; a missing plan blocks use.

A document may contain at most 2,000 unique model/tier combinations. Unknown fields, models or dimensions, duplicate combinations and incomplete metadata reject the whole operation. Preview shows added, updated and skipped dimension-price rows before applying. Use `POST /api/v1/quota-eq-rate-catalogs/import` with `enterprise_id`, optional draft `catalog_id`, `preview` and `document`.

`model` identifies a stable collection code in the selected enterprise; remote names never authorize grouping. Initial save fills all seven dimensions for the explicitly selected collection/tier, with missing or null values set to zero. Partial updates preserve omitted dimensions; an explicitly supplied null dimension or `price:null` clears its price. A collection absent from the import does not become free.

Without a draft ID, import copies the complete current published catalog into a new draft. Identical input is skipped without creating an empty version. With a draft ID, it merges into that draft. The server does not retain, watch, synchronize or bind the uploaded file. Continue editing through the UI after import.

All prices for a model/tier use one currency. Published prices are immutable; publishing a new catalog retires the old version. A draft based on a superseded catalog is rejected: copy the current version and import again.

## Time zones, weekly schedules and date exceptions

Provider calendars use IANA zones such as `Australia/Sydney`. Each model/tier may define default dimension multipliers and weekly windows for weekdays 1–7. Rules without a model apply to all models and should list all seven dimensions. A window must contain exactly the same dimension set as its defaults.

For example, a Sydney Monday–Friday 09:00–16:00 window can use peak multipliers while defaults supply off-peak prices. Saturday and Sunday use defaults all day. Dimension multipliers may differ.

Date exceptions may cover a full date or a temporary interval. A Sunday publication can set next Monday's full-day off-peak price or a 10:00–12:00 peak interval. Precedence is temporary date interval → full date → weekly schedule → default; within the same level, model-specific rules win. Windows at the same level for one model/tier cannot overlap.

Intervals include the start and exclude the end. An end earlier than the start denotes overnight; an overnight weekly interval belongs to its start day. A full day runs from local midnight to the next midnight and may last 23 or 25 hours around daylight-saving changes. Weekly schedules match local wall time. Date boundaries in nonexistent or ambiguous local time must be corrected before saving.

New exceptions must start strictly after server time read under the publication lock. Clients cannot choose publication time or backdate changes. At 14:00, an exception beginning at 15:00 is valid. Active unfinished exceptions cannot be changed or removed; future exceptions can be replaced in a new version. Republishing does not retroactively charge historical dates.

## In-flight requests and history

Admission takes shared locks on the conversion policy and enterprise rows in a fixed order; publication takes exclusive locks in that order. Read the server UTC clock after locking. Admission freezes all candidate prices: catalog version/digest and rows, central conversion version/digest, provider or account rules, time factors and admission time.

Queueing, retries, account switching, stream completion, recovery and usage correction reuse the frozen snapshot. Publication affects only later admissions. Full candidate and price snapshots follow supply-side sensitive-data permissions; ordinary members cannot inspect other accounts or provider rules through request details. Missing catalogs, rules, dimensions or conversion versions fail explicitly; do not fall back to retired pricing or treat missing prices as zero.

## Collection workspace

The enterprise owner selects confirmed account-model sources, invocation aliases, direct base prices and route targets, reviews them, then saves or enables the collection. Administrators see redacted enterprise summaries and cannot discover, confirm or write business configuration. Source rules require a fresh preview digest. Matching names, shared pools and models.dev suggestions do not authorize sources automatically.

Without a tier-specific plan or explicit advanced rule, base prices and neutral multiplier 1 apply. Account multipliers, calendars and advanced rules remain explicit options. Previewing or opening an editor does not publish.
