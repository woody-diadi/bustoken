# Service-tier policy, billing and manual price import

[简体中文](service-tier-pricing.md) | **English**

Current public baseline: **1.12.10**. Tier policy extends existing model, provider and QUOTA-EQ accounting without creating separate Fast models. See [support](../../../SUPPORT.en.md) for compatibility. Validate live-provider behavior separately.

## Requests and administrator policy

OpenAI Chat Completions, Responses and SSE accept `auto`, `default`, `fast`, `priority`, `flex`, `scale` and `ultrafast`. Whitespace and case are normalized; `fast` becomes `priority`. Empty strings, unknown values and non-string values other than null return 400. Omitted and null fields remain omitted. Explicit `default` remains distinct for policy matching. The price-document default is still `default`; that is a separate contract.

Empty rules pass requests through. Authorized enterprise operators may pass, remove `service_tier` with filter, block with 403 and no upstream consumption, or force priority. Removing the field does not control an upstream project's default. Only `missing + force_priority` may upgrade an omitted request; `all` matches explicitly supplied legal tiers only. Read failures fall back to pass with an observable error and a management warning. Repairing damaged rules preserves a trustworthy version counter; an invalid counter cannot silently restart from zero.

Authenticated-user rules precede general rules. Within each group, the first matching account/tier rule determines the action: the mapped outbound model selects its main or outside-allowlist action. Patterns support exact, case-sensitive names and a final `*` prefix wildcard. OpenAI policy dry-run uses eligible accounts/models and current user ownership, without calling an upstream or writing bills. Existing non-OpenAI protocol rules remain unchanged.

Admission freezes each candidate's policy decision, outbound tier, endpoint identity and prices. A network retry uses that candidate's frozen decision. A blocked candidate terminates admission rather than triggering account rotation. An endpoint changed after admission cannot receive a request or credentials under the old endpoint's trust contract.

## Pricing and settlement

Explicit tier multipliers apply to base Token prices without also applying independent tier prices. A separately saved tier plan materializes seven dimensions: missing, null and zero prices are zero, with no per-dimension base inheritance. Without a separate tier plan or explicit multiplier, base pricing uses neutral multiplier 1; there is no implicit Priority 2x or flex 0.5x. Non-Token dimensions do not automatically receive Token multipliers. Account multipliers replace supplier multipliers; calendars and conversion apply once. The base plan must be explicitly saved/enabled. Protocol normalization is built into code, without separately published profiles.

Reserve against the outbound quote. A trusted lower response tier can lower settlement, but a higher response never increases billing. Official OpenAI endpoints may provide trusted evidence; opaque proxies do not by default. Enterprise owners may declare an explicit endpoint contract. The Codex OAuth exception applies only to literal `default`; other trusted lower tiers may still downgrade. Missing, unknown or conflicting evidence keeps outbound billing. Responses uses final events; malformed/intermediate declarations and bytes after `[DONE]` cannot alter billing evidence. Forwarded response bytes remain unchanged.

All lower-tier quotes retain their own complete normalization semantics, units, currency, schedule and conversion data and must belong to the same admission. Settlement uses actual quantities and caps a downgrade at the outbound quote for those quantities. Persisted retries and recovery do not read later policy or prices. Missing usage still uses existing bounded recovery; missing tier alone creates no additional review state.

Example: one million input Tokens, base 2, Priority 4, account factor 0.8 and other factors 1 reserve 3.2 QUOTA-EQ. A trusted default response settles 1.6 and releases 1.6. Codex OAuth default or absent tier evidence keeps 3.2. Filter uses base 1.6.

## JSON and models.dev

The existing import dialog displays base, base-plus-Fast and cache-dimension templates. Copy/download do not modify input; filling protects existing edits. The document contains only `format_version` and `models`; decimal rates/units are strings, zero is valid and units must be positive. Editing input or changing/refreshing the target invalidates confirmation. Original-price editing supports its documented default/priority/batch tiers independently of runtime simulation tiers.

models.dev import requires a source provider, server-side search, explicit model/tier/dimension selection, local model mapping, preview, draft application and manual publication. Pages default to 50 and cap at 100. Cross-page selection is retained; changing providers invalidates the preview, while returning to a source within the same page session restores its selections. Missing local models or profiles block application until configured; external prices cannot create routing, accounts or guessed metering.

The fixed HTTPS source is `https://models.dev/api.json`. Bounded caching, coalesced requests, total timeouts and decoded-body limits protect retrieval. Malformed containers, duplicate JSON keys and unsupported numbers cannot replace a valid snapshot. Prices are converted exactly as USD per million Tokens; absent fields are not zero. Conflicting Fast declarations and unsupported context tiers remain visible but blocked, rather than being flattened into an invented uniform price.

Preview binds the exact source snapshot, selected dimensions, actor, enterprise and target content/version. First application rechecks permissions and that binding. A durable receipt supports same-actor replay; revoked roles, another actor or another enterprise cannot replay it. Only selected dimensions merge. A published catalog is copied completely to a new draft, never edited in place or automatically published.

## Installation and updates

Use the current full schema and production seed only on empty application databases. Normal updates require a verified five-role 1.12.10+ baseline and preserve existing organization, login and business data. See the [SQL guide](../sql/README.en.md).

## Collection configuration

The enterprise owner explicitly selects confirmed account-model sources, invocation aliases, direct base prices and route targets in the collection workspace, then reviews and saves or enables the collection. Stable collection identity connects pricing, routing and accounting. Administrators can view redacted enterprise business information but cannot discover, confirm or write business configuration. Source rules require a fresh preview digest; matching names, shared pools and models.dev suggestions never authorize sources automatically.

Blank dimensions of an enabled price plan are zero; an entirely missing plan fails closed. Price import maps enterprise stable collection codes. Initial omitted dimensions become zero, partial updates preserve omitted fields, and explicit null clears a dimension. Without an independent tier plan or explicit advanced rule, base prices and neutral multiplier 1 apply. Account multipliers, calendars and existing advanced rules remain explicit options; previewing or opening an editor does not publish.
