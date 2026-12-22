# Bustoken Security and Operational Controls

[简体中文](../安全合规文档.md) | **English**

## Current security boundary · 2026-10-31

The merged 1.12.10 source reads client identity only from ASGI `request.client`; Uvicorn applies the configured proxy trust before the application runs. Raw `X-Real-IP` and `X-Forwarded-For` headers cannot override that identity inside the application. Keep backend listeners private, trust only the actual proxy and have Nginx overwrite client-supplied forwarding headers.

Request-validation 422 responses retain `detail` entries with only `loc`, `type` and `msg`; rejected `input` and validator `ctx` are omitted. Gateway `stream_invalid` and `stream_options_invalid` use static localized messages. This is a scoped response-redaction boundary, not a guarantee that every provider error or custom validator message is secret-free. Sources: [client IP](../../app/core/ip_utils.py), [validation errors](../../app/core/exceptions.py), [gateway errors](../../app/domains/accounting/proxy_api.py).

This repository also includes voluntary 2FA recommendations, shared login-abuse cooldowns and session revocation on account disablement; see [authentication protection](../features/authentication-protection.en.md).

## 1. Identity and access

Management supports local passwords/JWT and configurable employee SSO. Passwords are hashed. Failed-login controls, disabled/locked users, enterprise state, IP policies and rate limits affect access. Bootstrap creates the first admin from an independently supplied password, not a public production default.

Backend checks combine role/function permissions with enterprise and department/project scope. Hidden menus are not a security boundary. Regression coverage should include cross-tenant IDs, sibling departments, disabled users and revoked keys.

Platform-key authorization and claiming are separate. Only the eligible owner can obtain the one-time secret during its claim period. Limit protocol, lifetime and budget and revoke unused keys. Already-dispatched requests still require accounting after revocation.

Two-factor authentication is implemented and its fields are included in the final full schema. Fresh installations do not replay historical increments; assess existing databases using actual structure and archived prerequisites. Discovery candidates, drafts and configurations that fail readiness checks must not be treated as usable supply.

Software licensing and role/tenant authorization are independent checks. Installations carry public keys and signed Community policy only; issuer private keys do not belong in source exports or customer packages. Account growth, declared commercial actions and new model calls check current signatures, deployment binding, validity and user counts. Invalid commercial documents do not fall back to Community. Authentication, safety revocation, historical reads, offline replacement and accepted-work closeout remain available under their existing permissions. Restore deployment_id, the signed document and accepted-revision high-water mark together; see [licensing lifecycle](operations/licensing-lifecycle.md).

## 2. Secret classes

| Secret | Control |
| --- | --- |
| Login signing keys | Independent strong secret/JWT/refresh material |
| Platform keys | Digests and versioned peppers; retain required verification versions |
| Provider API keys / quota-query credentials | Credential encryption with local KEK or Vault Transit |
| Integration secrets | Purpose-scoped secret references, not ordinary configuration responses |
| Database/Redis/backup credentials | Deployment secret injection and restricted identities/files |

Choose exactly one local keyring JSON/file source. Use secure paths and permissions required by the parser. Rotation introduces new active material while retaining old decrypt/verify capability as needed; validate new writes and old reads before retirement.

Do not place passwords, keys, tokens, full secret JSON or sensitive request content in logs, screenshots, issues, documentation or Git. Templates must remain placeholders rather than usable shared credentials.

## 3. Network trust

Use production HTTPS, private backend listeners and explicit CORS origins. Trust forwarding headers only from actual proxies so client-controlled IP values cannot bypass policy. Verify management-login and gateway IP policies separately.

Quota probes, local inference, employee SSO, notifications/webhooks and export destinations are outbound boundaries. Configure each integration's allowed hosts, addresses, ports, protocols and redirect behavior. An enterprise administrator is not implicitly authorized to access every internal address.

Localhost means the API/Poller host/container; loopback needs explicit policy where applicable. Do not widen to all networks to fix one endpoint. Employee SSO IdP credentials, authorization codes and callback identities cannot serve as provider API keys; provider-account OAuth authorization and refresh are not exposed. SSO uses `SSO_OAUTH_HTTP_TIMEOUT_SECONDS`; `OAUTH_ALLOWED_HOSTS` defaults to empty and requires an explicit IdP host allowlist.

## 4. Content and minimization

The input path supports masking and published detection/review policies. Configure input size, file handling, masking rules, actions and review providers, then preview what is actually forwarded. Disabling a detector does not necessarily disable masking.

Cloud review sends selected content to an external service and belongs in the organization's data-sharing decision. Local review still needs network/resource controls. Review usage is separate from customer gateway usage.

Output detection remains a later capability. Input controls do not guarantee safe or policy-compliant generated output. Limit access, export and retention of sensitive content separately.

## 5. Audit and evidence

Management audit explains configuration mutations; request audit covers phases including invalid input, auth rejection, blocking and stream completion. Usage records cannot replace pre-auth request evidence.

Database-local hash chains detect some tampering but do not independently protect against an actor who can rewrite both entries and chain heads. Keep independent checkpoints/signing material separately and retain verification results.

The request-audit spool is durable fallback data. Share it across the relevant nodes, restrict access and monitor capacity/retention. Outbox lag is not proof of no activity.

Statement-file SHA-256 identifies selected bytes; it neither proves authenticity nor archives the original. Retain the original and its acquisition record, then verify account, period and currency before settlement.

### Integration evidence and test actions

Record configuration persistence, activation, transport acceptance and business acceptance separately. Manual notification/export tests can deliver through disabled configurations; confirm the destination and test content before running them. They do not enable production execution. SMTP acceptance does not guarantee mailbox receipt, Webhook/IM acceptance does not prove downstream business completion, and in-app configuration tests create no inbox message.

Local SSO regression verifies single-use state/tickets, disabled accounts and binding authorization using a simulated IdP. It does not establish real identity-source, TLS, network-policy or customer role-mapping acceptance. Real SSO/OA, notification and model-service integration remains deferred. Follow the [acceptance procedure](operations/integration-acceptance.md), retaining configuration references, code revision, redacted event/request IDs, expected versus actual outcomes and reviewer details. Keep passwords, tokens and raw credentials out of the repository.

The approval fix records the actual final approver on subsequent quota transactions; historical empty values are not backfilled. Historical audit review must correlate original approval records separately rather than assume this code change repaired past evidence.

## 6. Financial integrity

Separate cost drafting, publication, cycle closing and settlement confirmation where the role model permits. QUOTA-EQ, upstream windows and monetary costs remain distinct. Unverified window estimates cannot justify cash adjustments.

Keep published terms and frozen request evidence; calculate with decimals and append sourced adjustments. Confirm complete costs/usage, finished periods, currency, FX, duplicate protection and both native/base totals.

## 7. Retention and recovery

Set distinct policies for request content, usage, financial records, audit, uploads, archives and backups. Logical deletion is not erasure from archives or backups. Coordinate holds or investigations with lifecycle tasks before processing retained evidence.

Recovery tests need the database, required KEK/pepper versions, configuration, originals and independent checkpoints. Verify login, old-credential decryption, platform-key validation, background compensation and one controlled call after restoration. A successful backup exit code alone is insufficient.

## 8. Incident workflow

1. Bound the incident using sanitized times, trace/record IDs and protected evidence.
2. Revoke affected sessions/keys, rotate official credentials or disable supply as appropriate, retaining accounting for already-dispatched work.
3. Review tenant access, outbound destinations, policy/routing publications and financial adjustments.
4. Fix and validate the affected path; record restored scope, unresolved usage/costs and follow-up work.

Disposable test accounts do not justify publishing real secrets, unlimited paid traffic or resetting an arbitrary production database.

## 9. Sources

[Configuration](../../app/core/config.py) · [Auth dependencies](../../app/core/deps.py) · [Permissions](../../app/domains/platform/permission_catalog.py) · [Credentials](../../app/domains/credentials/) · [Integrations/audit](../../app/domains/integrations/) · [Archival](../../app/domains/archival/)


## Local hardening and public material

Shared user-limit failures, expired renewals, Redis cleanup and cache APIs are handled consistently. Source/history scans emit redacted metadata; public artifacts use source exports without runtime material or Git history. Scan currently reachable history independently before publication; old object counts or findings do not establish its current safety. Locked dependencies have a dated official audit and SBOM/original license notices. See [local hardening](operations/local-hardening.md) and root SECURITY.md for reporting.
