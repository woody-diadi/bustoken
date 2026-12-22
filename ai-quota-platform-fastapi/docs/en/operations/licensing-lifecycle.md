# Trials, renewal and additional entitlements

[简体中文](../../operations/licensing-lifecycle.md) | **English**

Version **1.12.10**.

Community and Commercial are the only editions. The signed community policy permits up to five counted accounts across the deployment: all enabled, undeleted accounts minus one active system administrator. Additional administrators count normally; with no active administrator, no business account is deducted. Multiple keys for one account count once. Trials use temporary commercial grants issued on request, with no third edition or automatic trial on a new deployment.

## Request and delivery

Submit the [private license request form](https://bustoken-license-requests-woody.bloomy-rat-8008.chatgpt.site/?lang=en) for a trial, renewal or additional users/components. Provide a contact email, request type, expected users, components and term. The maintainers review the request and contact you by email. The form does not create a public Issue or automatically issue a license.

Do not submit passwords, private keys, license files or sensitive business data. Applicant records are available only in the restricted maintenance backend. Deployment identity, accepted revision high-water mark and complete replacement scope are confirmed through a restricted channel during follow-up; never post them in public Issues.

A replacement document must match the deployment, use a revision strictly above the accepted high-water mark, declare the complete user/component entitlements and include an explicit UTC validity interval. Renewal and expansion replace the entire document rather than stacking files. Operational issuer tools remain private; signing keys never enter Git. Public clients verify against the existing trusted public keys.

## Preview and import

1. Open Licensing Management as an administrator and upload or paste the complete signed JSON document.
2. Preview the revision, account limit, expiry and added, removed and retained components. A replacement limit below the current count is explicitly highlighted.
3. Confirm the complete replacement and import. The server rechecks the signature, deployment, validity, revision and preview state, then atomically replaces all commercial entitlements with audit evidence.
4. The page and global banner refresh immediately after success. Import remains available after expiry and can restore admission. Failed imports or stale previews preserve the previous grant; correct the file or preview again.

Historical data, configuration and the revision high-water mark remain intact. Schedules placed in an error state by licensing denial require manual re-enabling after recovery; no automatic catch-up or resend occurs.

## Reminders and immediate limits

| State | Administrator backend behavior |
| --- | --- |
| Verified grant more than 30 days from expiry, or permanent grant | No expiry banner |
| Within 30 days of expiry | Global remaining-days reminder with a management link |
| Within seven days | Stronger reminder to obtain and import a replacement promptly |
| Expired, invalid or over the account limit | Error reason with a management link |
| Status request fails | Clear the old snapshot and show retry and management links; recovery remains available |

Expiry uses UTC seconds. Rounded-up days are display values and never extend validity. The page clock updates each second; status and account counts refresh each minute, on returning to the backend, after navigation and after import. Banners do not determine server authorization.

There is **no expiry grace period** and **no period allowing continued over-limit use**. Every new model request and declared commercial action checks the current signature, count and components and rejects unmet conditions immediately. New or re-enabled accounts must fit within the limit; existing accounts are never automatically disabled or deleted. Historical queries, necessary security revocations, account disabling, local authentication recovery, license imports, accepted work and financial cleanup retain their existing role and tenant boundaries.

Ordinary users see only the reason their operation was refused. Their layout does not query deployment counts or display global license metadata. Account changes, logout and layout disposal clear administrator snapshots and stop polling; late responses cannot restore an old account's banner.

## Verification and resource budgets

Regressions use ephemeral keys and isolated databases to cover expiry, over-limit denial, higher-revision recovery and connection release. Frontend checks cover 30/7/0-day reminders, role isolation, stale responses and both languages. Validate actual deployments separately.

management, gateway, audit, audit-consumer and Poller reserve licensing resources within their own role budgets; gateway audit reservation is separate where enabled. Checks run short independent transactions without committing caller-owned business work. `database_pool_budget` in `app/core/config.py` calculates the actual allocation; see [resource budgets](../resource-capacity.md). Do not reuse fixed API/combined-layout connection counts.

Custom MySQL session callers provide an independent admission factory through `info["licensing_session_factory"]`. `resource_sample.database_pools.licensing` exposes usage and process shutdown releases the pool.

`/api/v1/licensing/capabilities` and `/components` reads do not require custom-role function permissions and are not assignable permissions. Authentication, account/enterprise status and IP policy still apply. Deployment details and business operations retain their own permission checks.

## Source license

Runtime policies do not reduce AGPL-3.0-only rights to use, study, modify or redistribute the source. Client verification is modifiable source; compiling it does not keep the algorithm secret. Signing keys are required to issue documents trusted by the unmodified official trust root.
