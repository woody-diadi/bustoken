# Bustoken User Manual

[简体中文](../用户手册.md) | **English**

Version **1.12.10**. These guides describe the code and locked dependencies in this repository.

## 1. Identities, keys and units

| Object | Purpose |
| --- | --- |
| admin | Manage organizations/authentication, enterprise overdraft policies and platform conversion settings; read-only supply/business overview |
| enterprise_owner | Operate the enterprise's supply, organization, routing, quotas, costs and reconciliation |
| Project manager (`project_manager`) | Allocate project funds to participating departments and approve their funding requests for assigned projects. This role cannot start projects or issue employee keys and top-ups. |
| Department administrator (`department_admin`) | Review requests from employees in the department and issue keys and top-ups from its own project allocation. |
| Finance/operations administrators | Maintain financial or operational resources; publishing rights differ |
| employee | Claim their platform key, call models and inspect their own usage |
| Management JWT | Authenticate management requests under `/api/v1` |
| Platform Access Key, prefix bt2_ | Authenticate model requests under `/v1` |
| Official provider key | Authenticate server-to-provider traffic; store it on the enterprise provider account |

QUOTA-EQ is an internal governance unit. Provider cash balances and time windows are availability evidence. Actual costs are monetary entries based on contracts, exchange rates and statements. Do not substitute one for another.

Custom roles accept only `menu.<navigation_name>` and `function.<route_name>`. Menu access does not grant API operations. Empty custom roles and roles containing only retired permission keys no longer allow business operations by default; reassign current permissions to any such beta roles. Audit verification, retry and report creation have separate grants. Operations administrators are readers by default and need a custom role granting the specific operation to launch a task.

### Software licensing and first use

An administrator checks License Management for verified status and the deployment-wide count of enabled, undeleted accounts. Administrators, enterprise owners and employees all count. Community defaults to five accounts; import a valid deployment-bound commercial file before growing beyond that limit. Grants license commercial components individually and do not replace roles or enterprise permissions.

| Commercial component | Grant key |
| --- | --- |
| Scheduled report delivery | `reports.delivery_automation` |
| SLA operations | `operations.sla` |
| Compliance audit | `audit.compliance` |
| Enterprise SSO | `integrations.sso` |
| OA offboarding | `integrations.oa_offboarding` |
| Custom approval templates | `workflow.approval_templates` |
| Branding | `branding.customization` |
| Content safety governance | `security.content_safety` |

Gates apply to declared new actions while preserving history, accepted requests and financial closeout. Trials are issued on request with finite validity, without a fixed trial length, grace period or over-limit continuation. Only administrators see deployment counts and 30/seven-day expiry banners; ordinary users see capabilities and denial reasons. Expired commercial licensing does not fall back to Community. Preview and import a complete higher-revision file to recover; manually re-enable stopped report schedules. See [licensing lifecycle](operations/licensing-lifecycle.md).

For new model calls, HTTP 403 / `LICENSE_USER_LIMIT_EXCEEDED`, `LICENSE_EXPIRED` or `LICENSE_DOCUMENT_INVALID` requires administrator review of users, validity and signature status. HTTP 503 when licensing checks are unavailable requires dependency recovery, not rotating platform keys.

## 2. From a running deployment to the first request

Start with one inexpensive cloud model. Configure locally and use simulations before sending paid requests.

### Step 0: Confirm the deployment

Run MySQL, Redis, the frontend and all five backend processes, including management API, gateway API, audit API, audit consumer and Poller; HTTP APIs do not run business consumer loops. Development normally uses `http://localhost:3000`. Backend `/health/live` checks process responsiveness; `/health/ready` checks completed startup, MySQL and Redis and returns 503 when the instance is unavailable. Check background task progress separately with Poller and audit-consumer `--health`; API readiness does not prove upstream requests work. See [health-check operations](health-checks.md).

The first system administrator login and password come from `INIT_ADMIN_USERNAME` and `INIT_ADMIN_PASSWORD`; both must be configured explicitly. Changing them does not rename or reset an existing active administrator. Demo users are no longer registered automatically. Check API readiness for HTTP 200 and run `python -m app.poller --check` for startup validation. Use `--health` for healthy expected tasks and `--status` for diagnostics, as described in [Deployment](deploy.md). Do not treat disabled (no enabled tasks) as evidence that background work is running; bounded initial grace or retries appear as degraded.

### Step 1: Create the enterprise and its owner

As admin, open Organization & Projects → Enterprises, create an enterprise with a unique code, and create its enterprise_owner in User Management. The enterprise receives its own zero-balance root quota account, default operation reasons, built-in provider configurations and default pools.

Sign out of admin and use the enterprise owner for the following business setup. Built-in providers are copied configuration templates, not shared system-owned upstream accounts. The current presets include DeepSeek, OpenCode Go, GLM, Kimi, Xiaomi MiMo and Bailian. They do not contain credentials. Enterprise CRUD remains subject to dependent-resource constraints.

The enterprise creation form does not expose every financial field. Confirm base currency, financial timezone and rounding through the supported management capability before accumulating costs; do not patch existing financial data directly in SQL.

### Step 2: Create a department and key owner

Create a department, initially without a manager if necessary, then create an employee or department administrator and associate them with that department. To use project funds, assign a project manager, allocate funds to the department and have the enterprise owner or platform administrator start the project. See Step 8.

Choose the actual user who will claim the test platform key. Testing through this user verifies ownership and reporting; an admin JWT is not a gateway credential.

### Step 3: Plan an enterprise collection

### Step 4: Connect an enterprise provider account

As enterprise owner, open Supply & Account Pools. Select the enterprise's DeepSeek configuration, check its endpoint and `openai_chat` protocol, and create an account with the official key and a default or custom pool.

For standard API-key authentication, use the Authorization header with the `Bearer ` prefix; enter only the raw official key in the key field. Keep it out of notes and logs.

| Availability mode | Configuration |
| --- | --- |
| prepaid_balance | Bind and test the official balance query source |
| quota_windows | Bind the window source and refresh observations |
| unlimited | Skip this availability gate only; costs, budgets, routing and rate limits still apply |

If account creation requires cost terms, enter an actual initial contract rate, currency, unit size and effective time to create the account, then complete all applicable dimensions in Step 6. Do not bypass required costs with a temporary zero rate.

Balance & Quota Queries manages enterprise configurations, read-only built-in templates and polling intervals in seconds. Copy a template into an enterprise configuration, edit its request/mapping, bind an account and test before enabling active HTTP collection. Sample preview uses the same parser without upstream access and does not verify a configuration. Delete is available only after account references are removed. Manual refresh/test bypasses scheduled cooldown while retaining account-state and concurrency protections; scheduled collection needs Poller. See the [query guide](../features/enterprise-quota-queries.en.md).

Accounts, pools and memberships must belong to the same enterprise and provider. Default pools are managed resources; create custom pools for additional grouping.

Open **Accounts → Account health settings** to manage one policy for the enterprise. Enterprise owners and operations administrators can edit; platform, finance and department administrators have read-only access. Each account retains independent failure counts and cooldown state. The initial form contains suggested values; **protection starts only after saving**, and unconfigured enterprises retain the existing account eligibility checks.

The page controls enablement, consecutive-failure threshold, failure reset interval, transient-error cooldown, default 429 cooldown, 401 cooldown and maximum cooldown. Advanced settings cover the recovery-probe lease, health-state I/O timeout and retention. Suggested initial values are 3 failures, a 120-second reset interval, cooldowns of 30/60/300 seconds, a maximum of 86400 seconds, a 120-second probe lease, 200-millisecond I/O timeout and 86400-second retention. These values only populate the initial form; runtime settings come from the saved database policy.

429 uses a valid upstream `Retry-After` seconds/date value bounded by the configured maximum, otherwise the configured fallback. 401 pauses the account for the configured duration. Connection/I/O failures, 408 and 5xx count toward the transient threshold; success resets the count, as does a gap exceeding the reset interval. Request/model-specific 400/403/404 errors, local pool saturation and client cancellation do not count as account failures.

After cooldown, only one real request probes recovery. Success restores eligibility; transient failure reopens cooldown; cancellation or request-specific failure releases the probe. Streaming recovery requires a complete response without protocol errors, not just HTTP 200. Changing credentials or endpoints starts fresh observations. Automatic health handling does not alter manual status, retry budgets, consumption classification or accounting cleanup.

Settings persist in `enterprises.config.account_health`, without new tables, columns, SQL migration or environment variables. Saved changes apply to subsequent requests without restarting. A new policy revision starts fresh observations and isolates old in-flight outcomes; unchanged saves preserve health state. Concurrent edits require refreshing before retrying. Settings and audit commit together while preserving other enterprise configuration.

Short-lived counters and cooldowns remain in shared Redis. Expired or lost state restarts observations; failed health-state I/O falls back to existing checks without changing the concurrency-lease failure policy. No background probe job is added. `account_health_cooldown` logs record the reason and duration; local inference probe status remains separate.

### Step 5: Configure the model/provider workspace

Open Supply → Model & Provider Center, or choose Configure Models & Billing from a provider, account or pool row; a multi-provider ratio policy first requires choosing the concrete provider from its detail menu. The page must carry the current enterprise, provider and source-account context. Enterprise owners maintain collections, explicit account sources and aliases here; admin is read-only. See the [model/provider workspace feature guide](../features/provider-configuration-workspace.md) for the detailed contract.

1. Select a source account and run Discover Models. You may choose a source account or a source/target sync pair; each account uses its own connection settings. New discoveries add positive evidence and enter review. Recheck even a unique suggestion; ambiguous candidates stay unmapped, and manual disablement is not automatically undone. Local discovery runs as a background task; refresh the center when it completes.
2. Check the enterprise collection, invocation alias, explicit sources and confirmed account-model bindings. `remote_model_id` is the name accepted by the upstream, not the enterprise collection ID.
3. Choose account-contract or provider-default prices, save a workspace draft, preview shared mappings, per-account prices and failure rollback scope, then apply. Account sync only covers existing accounts in the same enterprise/provider; it does not copy credentials, endpoints, balances, cost history, limits, pools or routing.
4. Before real traffic, run Readiness Check with a real platform key. It checks protocol, mappings, prices and routing; without a key the overall state cannot be shown as ready. The check does not send inference or reserve quota.
5. The gateway uses the account binding's `remote_model_id` and rejects binding drift before dispatching normal or streaming requests.

**Completion:** published alias → enterprise collection → enterprise provider model → discovered and approved account model → readiness check passes with a real key.

### Step 6: Configure PAYG and actual costs

Open QUOTA-EQ Catalogs or the billing workspace inside a supplier workspace. The Original prices, Supplier policy and Simulate/publish tabs retain the same enterprise and supplier context.

1. Maintain one enterprise original-price catalog shared by all suppliers/accounts. Edit published prices and save a draft after reviewing the difference, or preview/import the [custom JSON format](../features/payg-original-prices.md). Matching model/tier/dimension entries update, new ones insert, identical values skip and omitted entries remain. Files are not retained.
2. Keep CNY/USD original prices and explicit unit sizes, such as 2 USD per million input tokens. Central conversion settings calculate QUOTA-EQ; model and supplier forms do not ask for individual conversion rates. Blank or zero dimensions in an enabled price plan are free; a missing plan still blocks admission.
3. Configure supplier multiplier M and per-dimension time factors H for each model/tier. An account contract overrides only M and inherits the supplier calendar.
4. Choose an IANA timezone and weekly windows. Uncovered times use the default factors. Dated full-day exceptions and dated temporary windows must begin strictly after server publication time. Active exceptions cannot be edited or removed. An exception may begin later within the currently active weekly period.
5. Simulate and publish the catalog and policy. The formula is `sum(quantity / unit_size * original_price * dimension H) * M * central_conversion`. Only newly admitted requests use a publication. Queues, retries, account failover, recovery and corrections retain admission evidence.
6. Maintain actual supplier/subscription costs in their contractual currency and financial FX independently.

Native credit/request billing is removed; all subscriptions use the shared original-price path. Supplier credits/counts remain observation units only. Old PAYG supplier rate lines, manual R, governance minimum charges and scalar modifiers are removed without a legacy compatibility path.

### Step 7: Publish routing

In Smart Routing, create a policy matching the protocol, model and organizational scope. Choose an eligible enterprise pool, define ordering/fallback, simulate, then publish. With no effective routing policy, the gateway does not automatically choose from every account.

An eligible route also needs active pool membership, provider/account availability, supported protocol, model mapping and effective cost/pricing configuration. A connection test proves only the connection it tests.

### Step 8: Allocate QUOTA-EQ and issue a platform key

In Quota Governance → Quota Accounts, credit the enterprise root and allocate to the department, recording the operation reason and required comment. An illustrative test budget is 1,000 enterprise units, 100 department units and 10 units for a key; these are not cash or official free credits. Size the budget from the pricing simulation.

In **Quota Governance → Key Management**, choose **Authorize Key**. Set the name, owner, scope, source account, amount, expiration, claim deadline and client protocols. Use a department key for an ordinary department budget. For a project budget, follow the steps below.

#### Fund and start a project, then issue an employee key

Open **Organization & Projects → Projects** to check the project status separately from its balance. This example starts with zero balances and uses QUOTA-EQ throughout.

| Actor | Action | Expected result |
| --- | --- | --- |
| Enterprise owner or finance administrator | Create a project with an active project manager in the enterprise. Choose **Manage Quota → Allocate to Project** and fund it with 20. | The project has 20 available and remains **Planned**. |
| Project manager | Open **Manage Quota** for the assigned project. Use **Allocate Project Quota to Department** to transfer 15. | The project retains 5. The department has 15 for this project. Its ordinary budget is unchanged. |
| Enterprise owner or platform administrator | Select **Start project** on the project row and confirm. | The status becomes **Active**. Repeating this action leaves balances unchanged. |
| Department administrator | Check that the department allocation is **Active**. Select a project key, the project and that allocation. Authorize 10 for an employee in the department. | The department retains 5 in its project allocation. The employee has a pending key authorization for 10. |
| Employee | Claim the key in **My Keys** and store it securely. | The employee can spend 10 under the allowed protocols. Claiming the key causes no second debit. |

Activation and department allocation can occur in either order. Both must be effective, and the employee must still belong to the department. If a funded project is still **Planned**, ask the enterprise owner or platform administrator to start it. No additional funding is required.

The initial allocation funds the first budget. The owner can use the key after claiming it. Top-ups use the original source. If issuance times out, check the issuance record and retry with the same operation ID and parameters.

Check the date, time zone, version and ratio total before publishing a provider cap. The server uses the nearest enabled account calendar, falling back to the first day of next month in the enterprise financial time zone. One-time grants retain their spend when a cap changes. Recurring budgets use the policy effective at the start of the period.

Sign in as the owner and claim it in My Keys or their available key-management view. Copy the one-time secret into controlled client configuration. Unclaimed, expired or revoked keys are not ready for use.

### Step 9: Send a minimal request

Use Base URL `http://localhost:3000/v1` in development or `https://YOUR_HOST/v1` in production. Supply the platform key and published alias.


On Ubuntu, save this non-secret body as `request.json`, and supply the key through the controlled `BUSTOKEN_ACCESS_KEY` environment variable:

```json
{
  "model": "YOUR_PUBLISHED_MODEL_ALIAS",
  "messages": [{"role": "user", "content": "Reply OK only"}],
  "max_tokens": 16,
  "stream": false
}
```

```bash
curl --fail-with-body http://localhost:3000/v1/chat/completions \
  -H "Authorization: Bearer $BUSTOKEN_ACCESS_KEY" \
  -H 'Content-Type: application/json' \
  --data-binary @request.json
```

Keep the same idempotency key and payload when retrying one logical request. Use a new value for an independent request. See [API](api.md) for Responses, Anthropic and streaming requirements.

### Enterprise settings: quota and overdraft

Enterprise owners view and save their own policy in **Enterprise Settings**. Platform administrators must explicitly select an enterprise first. Employees and department, project, finance and operations administrators cannot use this page or API to change the policy or read another enterprise’s settings. The initial policy disables overdraft, with a 10% ratio, an absolute limit of 100 QUOTA-EQ per account and an 80% warning threshold. Initial form values do not mean protection is enabled.

Each Access Key quota account has its own limit: **min(current active cycle grant × overdraft ratio, absolute limit per account)**. Without a current active cycle, the limit is zero; historical cumulative credits and other accounts’ balances are not the basis. The limit supplies admission headroom for new requests, without crediting the ledger. Explicit provider quota limits still apply.

Saving includes the displayed policy version. A version conflict retains the form input, but requires refreshing and reviewing the intervening change before saving again. New requests use the latest committed version; accepted requests retain the policy and cycle frozen at admission. Lowering the limit or disabling overdraft does not erase consumption. Actual usage is recorded in full even when it exceeds the limit.

The account table separates ledger balance, reserved/in-flight amount, pending settlement, actual debt, limit and effective available amount. **Pending settlement is already included in reserved amounts and is not deducted twice**. Known actual usage beyond the original reservation also remains occupied until settlement releases it. Effective available is `max(balance − reserved + limit, 0)`. Warnings apply independently to each account’s occupied overdraft; refresh to see new settlements.

### Step 10: Verify accounting before increasing traffic

Check Request Audit, Usage Details, Quota Transactions and Cost Management. Confirm enterprise, user, key, model, account, input/output/cache usage, reservation/settlement and cost status. Normal settlement remains synchronous by default. When explicitly enabled, normal deferred settlement can finish after the model response: Poller’s gateway-settlement consumes durable tasks and business-outbox handles subsequent projections. The separate audit consumer projects request audit records.

A successful model response and completed financial processing are distinct outcomes. Investigate `pending` or `unknown` in runtime records/recovery; do not delete reservations or set unknown usage to zero. First-use acceptance requires a normal response, correct ownership, explainable dimensions, matching governance consumption and resolved or explicitly explained cost status.

Request details distinguish the response header snapshot from final retention. `X-Request-Audit-Recording-At: response-start` identifies the observation time. `X-Request-Audit-Recording: durable` **does not guarantee that the final audit record has been saved after the stream ends**. In details, `not_confirmed` means no persisted terminal stage is confirmed, `recorded` means a terminal stage was persisted, and `recorded_with_gaps` means it was persisted with gaps. These states do not replace checking accounting status.

Only platform administrators can view the recording panel at the top of **Request Audit** and `/api/v1/request-audit/recording-status`. Check unavailable instances, spool degradation, gap counts, database projection backlog and oldest age, and spool file counts. Retained producer checkpoints are timestamped snapshots, not live health guarantees for all instances. Enterprise owners can still view only their own request details. A failed status panel does not prevent independent request-list queries. Gateway readiness does not depend on audit storage health, so HTTP 200 readiness does not prove audit completeness. Investigate gaps using producer logs and operational alerts; never delete pending work to make counters zero.

Expand the “Upstream attempts” and “Customer usage / settlement” rows in Request Audit details to inspect the policy, response observation, billing tier and price source frozen for that request. The gateway summary at the top shows only the saved client tier or rejection policy; it is not settled usage evidence. Missing historical fields remain unrecorded, without inventing a default tier.

## 3. OpenCode Go subscriptions

OpenCode Go here is an upstream subscription product. Bustoken software uses independent offline signed licensing; provider subscriptions and platform-key grants do not grant Bustoken commercial component entitlements.

Create/publish an ordinary subscription version using actual contract currency, fixed fee, cycle and windows, then bind the account. Preset prices are templates, not an official quotation. Copy the OpenCode Go usage template into an enterprise query configuration; built-ins remain read-only.

Save the official key through the account's standard API Key field and bind the enterprise configuration. The dedicated plugin binding button is removed. Test the configuration with the account, enable it on success and refresh quota. Complete model mapping, fixed costs, routing, governance pricing/budgets and a platform key before inference. Ordinary subscriptions publish native-currency procurement terms independently of governance conversion; request charging uses enterprise original prices and supplier multipliers.

In the same account quota drawer, enable four-stage capacity estimation and select a resource reporting both the complete package total and remaining quota. Save and view 25%, 50%, 75% and 100% results there. A short rolling or weekly limit must not substitute for the full package total. Estimates compare observed native consumption after adoption with settled QUOTA-EQ over the same interval; in-flight or estimated usage waits for complete accounting. See [ordinary subscriptions and capacity estimates](../features/ordinary-subscriptions.en.md).

Provider groups can collapse without changing filters or pagination. Click an account's quota area to open the right drawer. Upstream fields retain zero and fractional values; missing fields are unreported. No remaining quota, window start, reset time or suspected reset count is inferred.

Separate platform totals cover rolling last 5h, today and this week from Monday 00:00 in Asia/Shanghai. They count actual dispatches and show tokens/native currency valuations without adopting upstream window boundaries. They do not replace fixed subscription costs or invoices. Details load only for the opened account. The same account drawer configures and displays four-band capacity estimates at 25%, 50%, 75% and 100%; see [ordinary subscriptions](../features/ordinary-subscriptions.en.md). See the [query and upgrade guide](../features/enterprise-quota-queries.en.md).

## 4. Local Ollama

Configure the enterprise network policy for the actual host/IP/CIDR and port, explicitly allowing loopback when needed. Create the service/node with endpoint, authentication, concurrency and weight, then run diagnostics. Synchronize models, wait for `local-model-sync`, review mappings and enable the selected model.

Complete costs, pools, governance pricing, routing and key setup as for other supply. localhost refers to the API/Poller machine or container. Keep concurrency 1, allow reasonable cold-start time and use minimal output for limited hardware. Local inference still consumes internal quota/resources unless an explicit policy says otherwise.

## 5. Routine operations

| Task | Workflow and evidence |
| --- | --- |
| Onboarding | Create scoped user, authorize key, let the owner claim and verify usage |
| Offboarding | Disable user/revoke keys; preserve settlement for already dispatched work |
| Budget changes | Authorized adjustment/allocation with operation reason and matching entries |
| Approval requests | Submit and approve in Approvals; verify the resulting business action |
| Credential replacement | Bind/replace on the account, test and refresh availability |
| Price changes | New version, simulation, publication and effective-time verification |
| Month close | Resolve unknowns, close subscription cycles, allocate costs and reconcile statements |
| Operations | Check enterprise alerts, delivery destinations, SLA and per-item Poller outcomes |
| Security/configuration | Publish/test input safety, inspect request/audit evidence, configure branding and integrations |

Current content safety primarily covers input masking/detection/review. Output detection remains a later capability. Internal review model usage is recorded separately from customer requests.

### 5.1 Approval actions and outcomes

In **Approvals**, select the source and amount. For a new key, enter a name and client protocols. For a top-up, select an active key you own. Submit once. **My Requests** shows only your submissions. **Pending My Approval** shows requests you can decide at the current step. Both views support search and pagination and show filtered totals.

- **When funds are available**, the department administrator reviews and approves the request. A new key becomes available to claim. A top-up credits the existing key directly.
- **If funds are short**, the department administrator opens the original request and chooses **Ask finance for funds** for an ordinary department account or **Ask project manager for funds** for a project allocation. The system calculates the shortfall.
- **After funding**, the department administrator refreshes pending tasks, opens the employee request and chooses **Confirm original request**. For example, a request for 10 against a balance of 6 generates a funding request for 4. The department holds 10 after funding. Confirmation transfers the 10 to the employee.

Rejecting a funding request leaves the employee request open. Withdrawing the employee request cancels its pending funding request. If the shortfall or source changes, the department administrator should review the current balance before proceeding.

A new request is `pending`. The configured approver for the current step may approve or reject it; the applicant or a system administrator may cancel a pending request. Intermediate approvals only advance the workflow. The final approval executes the quota change or cost-version publication. A business-action failure rolls back that approval transaction; investigate the cause before trying again.

Check the request, approval records and resulting business state together. A credit to the enterprise root account records the applicant as operator and the final approver separately. An employee key authorization records the approving department administrator as issuer. Approved, rejected and cancelled requests cannot be approved, rejected or cancelled again. Refresh stale pages after concurrent actions. Disabling a template blocks new requests without cancelling existing pending ones.

#### Check usage and export records

Calls and success rates use request time. A rate with no samples is unavailable. Usage uses accounting time. Actual cost uses posting time. An adjustment to earlier usage appears as a separate cost row in its posting period, with original usage determining visibility and filters.

Incomplete evidence keeps the reservation open. At the deadline the estimate applies to the employee balance, provider cap and account windows together. In Usage Details, finance can enter a statement reference and native provider counters, preview the difference and confirm it once. The adjustment uses the original price and retains both the estimate and the correction. Revoking a key with unresolved metering or settlement first blocks new requests. Once reconciliation and settlement finish, retry revocation or project closure and check the refund.

#### Export and receive files

Usage, audit log and compliance exports count authorized, filtered data rows, excluding the header. System administrators must select one enterprise before requesting a large export.

| Export | How to get the file |
| --- | --- |
| Interactive, up to 100,000 records | Download the file in the browser. |
| Interactive, over 100,000 records | The enterprise SMTP channel sends a ZIP to the requester's account email. Refresh the delivery notice to check progress. |
| Scheduled usage, over 100,000 records | Select an enabled SMTP channel. The ZIP goes to its configured recipient. Filenames include the enterprise and schedule IDs. |

Check the mailbox after SMTP acceptance. If delivery is unconfirmed, look up the job ID in the mailbox and mail logs before requesting another copy. Save all volumes in one directory and open `.zip.001` with 7-Zip. Scheduled exports may span several numbered XLSX workbooks inside a ZIP. Include every workbook when totaling the report.

### 5.2 Integration configuration and delivery tests

Saved SSO/OA configurations, notification channels and export schedules represent persisted settings; enabled means the runtime switch is on. Follow the [integration and business acceptance procedure](operations/integration-acceptance.md) to verify the target environment.

OA offboarding requires an email address. If supplied, the employee number must identify the same person in this enterprise. An absent or blank number selects by email alone. On an identity conflict, verify the details and submit a new event ID. Retrying a matched event remains tied to the original employee. See the [OA API](api.md).

Employee SSO uses the OAuth2/OIDC authorization-code flow. Before enabling it, set `OAUTH_ALLOWED_HOSTS` in the service environment to the comma-separated exact IdP hostnames; the empty default denies outbound requests. Set the per-request timeout with `SSO_OAUTH_HTTP_TIMEOUT_SECONDS` (default: 15 seconds). The retired provider OAuth timeout setting has been removed.

| Test result | What is established | What remains to verify |
| --- | --- | --- |
| Mail server accepted | SMTP accepted the test email | Receipt and content in the target mailbox |
| Endpoint accepted | Webhook/IM endpoint accepted the request | The message or business action in the target system |
| In-app configuration checked | The test checked configuration without generating an inbox message | Trigger a real business event and inspect the inbox |
| Running, failed or unknown | Success has not been established | Inspect the test record and errors before retrying |

Manual channel or export-schedule tests perform real delivery even when the configuration is disabled. They do not enable it or advance the production export schedule. When editing an existing channel without entering a new secret, Test configuration uses the saved channel; save other field changes before testing them.

R09 local regression is complete. Real SSO/OA, SMTP/Webhook/IM, provider and local-inference acceptance remains deferred. Verify each integration with redacted evidence in the Linux native beta deployment; Docker deployment will be verified separately later.

### 5.3 Budget alerts, prepaid balances and branding

Check the source and effective threshold on each financial budget. You can inherit the alert template or set a budget-specific percentage. An existing 80% with no recorded source follows the template until finance confirms the template or selects a fixed 80%. A zero budget triggers on positive net costs. Returning to zero starts normal recovery.

Check the timestamp and currency of prepaid balances. If the total is unknown, use an amount in the specified currency. Stale and unavailable readings cannot clear an existing alert.

#### Brand images and two-factor authentication

System administrators can upload platform or enterprise assets. Enterprise owners can manage assets for their own enterprise. Use single-frame still images. Size checks use the corrected orientation. The aspect ratio is the longer side divided by the shorter side.

| Asset | Input formats | File limit | Dimensions | Saved as |
| --- | --- | --- | --- | --- |
| Logo | PNG, JPEG, WebP | 2 MiB | At least 128 px wide, up to 4 million pixels, aspect ratio up to 8 | PNG with alpha |
| Favicon | PNG, WebP | 512 KiB | Square, 32 to 512 px per side | PNG with alpha |
| Login background | PNG, JPEG, WebP | 5 MiB | At least 1280 × 720, up to 20 million pixels, aspect ratio up to 4 | WebP |

Both the original and the re-encoded file must fit the file limit. The service strips metadata. If an image is rejected, check its actual format, animation and dimensions after rotation. Existing assets remain usable.

Two-factor enrollment QR codes are generated locally. Existing authenticator bindings continue to work. When enrolling, scan the code with your authenticator or enter the displayed secret manually. Keep both private.

Preview a saved brand draft before publishing. The login slug and brand change together on publication. Check the target slug before activating a previous version and verify the login link afterwards. Refresh before editing if another administrator has changed the draft.

### 5.4 End and close a project

In **Organization & Projects → Projects**, choose **End Project**. The status becomes **Closing**, blocking new authorizations and ordinary funding. A project manager can end and close assigned projects. Check outstanding requests and reservations, then choose **Close Project**, supply the operation reason and confirm.

Closure cancels pending authorizations and returns unused key quota to the department allocation. Remaining department funds return to the project and then to the original funding account. Cancelled and expired authorizations retain their original operator, reason and refund transaction ID. If requests are in flight, reservations remain unsettled or funding records disagree, resolve the outstanding items before retrying.

A project that has never received funds and has no allocations, authorizations or usage can close without an initial transfer. Check for **Completed** after closure. An ended project cannot restart. Start any successor project separately.

## 6. Statement-total reconciliation

Compare the same provider account, period and currency against a formal statement. Balance changes can include top-ups, refunds or external traffic and are not sufficient evidence on their own.

1. Open Reconciliation → Statement Total Reconciliation; choose the account and a completed half-open period [start, end).
2. Enter the official reference, native total and currency. Select the original file to calculate SHA-256 and confirm that it is an official statement. Hashing does not upload/archive the file; retain the original separately.
3. Select PAYG, fixed subscription fee or FX adjustment. Subscription settlement requires a closed cycle. Select an eligible published enterprise FX rate when needed.
4. Preview original/target totals, rounding, price and FX components and adjustment lines. Confirm only after reviewing the plan.
5. Verify both native-currency and base-currency totals. Adjustments append evidence without rewriting the original cost entries, token usage, contract or QUOTA-EQ.

Resolve unpriced/unknown items first. Repeated or overlapping confirmed periods and changed underlying facts are guarded; obtain a new preview when necessary. Existing imported batches provide a matching-to-preview path.

Per-entry six-decimal rounding may create small tails that a trusted statement can settle. A roughly 2% gap between rounded website row values and high-precision window valuation does not establish cash loss. Fixed Go subscriptions must be reconciled against the actual fixed fee and closed-cycle allocation.

## 7. Troubleshooting

| Symptom | Check first |
| --- | --- |
| Login failure | Password, active/locked status, enterprise, IP policy, Redis and login limits |
| Invalid key | Correct platform key/header, claim/expiry/revocation and retained pepper |
| Unknown model | Published alias, protocol, effective time and canonical identity |
| No route/account | Published policy, same-enterprise membership, mapping, protocol, windows and concurrency |
| Missing price | Native rule scope/time, collection price plan/tier/dimensions, cost version and financial FX |
| Funded project unavailable for key issuance or HTTP 403 | Check that the project and department allocation are active and in date. Verify that the issuer manages the department and that the employee belongs to it. See Step 8. |
| Insufficient budget | Enterprise/department/project/key available balance and reservations |
| Quota probe failure | Source settings, interval, authorization, connectivity and Poller; rebind invalid Go credentials |
| Local timeout | Backend network origin, allowlist, reviewed model and cold start |
| Delayed records | Outbox, Poller task/item errors, recovery and unknown-usage state |
| Settlement blocked | Official evidence, finished period, complete costs, closed cycle, FX and duplicate periods |

Diagnostic `collections[].route_protocol_details[]` lists shared candidates and exclusions per route/protocol. `runtime_limits_checked:false` means no dynamic capacity admission; `routing_conditions_evaluated:false` means no concrete Key request conditions were evaluated. `--enterprise-id` filters collection details, while top-level `summary_scope=all_enterprises` remains global. Candidate diagnostics do not guarantee a successful request.

## Current quota and routing behavior

Quota queries use the shared HTTP component, with OpenCode Go usage and DeepSeek balance templates plus custom mappings. Codex / Anthropic quota-header collection is removed; available platform quota and explicitly reported upstream remaining balances are still displayed. Routing requires explicitly saved/enabled collection sources and pool targets; there is no fallback route.


## Current service tiers and manual model-price import

Use the OpenAI service-tier policy tab in the model/provider center to order rules, select users/accounts and match mapped outbound models. Dry-run before saving. Empty rules pass through; filter removes service_tier, and only missing + force_priority upgrades omitted parameters. Configure response trust from the actual interface contract, not the local authentication scheme.

The JSON import dialog shows visible templates with copy/download and protected fill actions. For models.dev, choose a source provider, search and page, explicitly select model tiers and dimensions, map local enterprise collections, confirm the enterprise collection explicitly, and preview the old/new USD prices. Apply writes a draft; publish manually. Provider rules use explicit Fast multipliers, independent Priority prices, or base Token prices with neutral multiplier 1 in that order. Import never edits multipliers. Request/usage details expose the chosen tier and pricing evidence.

1.12.7 is fresh-schema-only; historical increments do not upgrade existing business databases into it. See the [SQL guide](../sql/README.md) and [implementation detail](../features/service-tier-pricing.md).

## 1.12.7 configuration workflow

The enterprise owner explicitly selects confirmed account-model sources, invocation aliases, direct base prices and route targets in the collection workspace, then reviews and saves or enables the collection. Stable collection identity connects pricing, routing and accounting. Administrators can view redacted enterprise business information but cannot discover, confirm or write business configuration. Source rules require a fresh preview digest; matching names, shared pools and models.dev suggestions never authorize sources automatically.

Blank dimensions of an enabled price plan are zero; an entirely missing plan fails closed. Price import maps enterprise stable collection codes. Initial omitted dimensions become zero, partial updates preserve omitted fields, and explicit null clears a dimension. Without an independent tier plan or explicit advanced rule, base prices and neutral multiplier 1 apply. Account multipliers, calendars and existing advanced rules remain explicit options; previewing or opening an editor does not publish.
