# Voluntary 2FA and login protection

[简体中文](authentication-protection.md) | **English**

Applies to bustoken 1.12.10. Active settings depend on deployment configuration.

## Enrollment and sign-in

Enrollment is voluntary for every role, including platform administrators and enterprise owners. The management layout recommends binding when the current profile has no 2FA binding; the recommendation does not block sign-in or navigation. User Management shows whether the user has bound 2FA, rather than presenting a role-based enrollment requirement.

Open the account's 2FA settings, verify the current password, scan the authenticator QR code (or enter the secret manually), then confirm with a six-digit code within ten minutes. Setup responses use `Cache-Control: no-store`. Treat the QR code and manual secret as credentials; do not include them in support records. Successful enablement invalidates existing sessions and requires a new login. Self-service disablement requires the current password and an unused authenticator code, and also invalidates sessions.

| Endpoint | Input and result |
| --- | --- |
| `GET /api/v1/auth/2fa/status` | Authenticated user's `enabled` state |
| `POST /api/v1/auth/2fa/setup` | `password`; temporary enrollment material |
| `POST /api/v1/auth/2fa/enable` | Six-digit string `code`; `enabled=true`, `login_required=true` |
| `POST /api/v1/auth/2fa/disable` | `password`, `code`; `enabled=false`, `login_required=true` |
| `POST /api/v1/auth/2fa/verify` | Public challenge redemption using `challenge_token`, `code` |
| `POST /api/v1/users/{user_id}/2fa/reset` | Authorized administrator's own `password`; clears the target binding and revokes target sessions |

For a bound account, password login returns `two_factor_required=true`, a `challenge_token` and `expires_in=300`. Only successful challenge redemption returns `token`, `refresh_token` and `user`. Challenges are single-use, bound to account authentication version and password fingerprint, and do not authorize management API calls. Verification rechecks account and IP access. SSO applies the provider's `require_two_factor` policy when the account is bound; voluntary enrollment does not override that policy.

A platform administrator may reset bindings; an enterprise owner may reset subordinate accounts in the same enterprise, and a department administrator may reset employees in the same department and enterprise. Backend checks remain authoritative, including restrictions on self-reset for non-platform administrators. Lost authenticators require an authorized reset; this flow does not provide recovery codes. Setup, enable, disable and reset write audit events.

## Failure windows and recovery

The shared authentication guard covers failed password login, invalid OTP during verified challenge redemption, and an incorrect old password during authenticated password change. Existing per-minute login/OTP rate limits and database account/TOTP lockouts still apply. TOTP verification locks for 30 minutes after five failures. Enrollment and administrator-reset password checks retain their existing database protection; they are not additional callers of the shared guard.

| Configuration | Default | Observation |
| --- | --- | --- |
| `AUTH_FAILURE_IP_LIMIT` | 20 | Failed checks from an exact IP over one rolling hour |
| `AUTH_FAILURE_IP_ACCOUNT_LIMIT` | 8 | Distinct account targets from an exact IP over one rolling hour |
| `AUTH_FAILURE_NETWORK_LIMIT` | 100 | Failed checks from IPv4 /24 or IPv6 /64 over one rolling hour |
| `AUTH_FAILURE_NETWORK_ACCOUNT_LIMIT` | 40 | Distinct targets from that network over one rolling hour |
| `AUTH_FAILURE_ACCOUNT_LIMIT` | 10 | Failed checks against a real user over one rolling day |
| `AUTH_COOLDOWN_BASE_SECONDS` | 60 | Initial cooldown |
| `AUTH_COOLDOWN_MAX_SECONDS` | 1800 | Default maximum cooldown; configurable up to 86400 |

Further failures after cooldown expiry can double the delay up to the configured maximum. Escalation history lasts one day. Successful logins do not clear these rolling histories, and attempts during an active cooldown do not extend its expiry. IPv4-mapped IPv6 shares the IPv4 source bucket. Unknown usernames contribute to source/network detection without allocating per-account day-long keys.

HTTP 429 / `AUTH_LOGIN_THROTTLED` supplies matching `Retry-After` and `data.retry_after` seconds and `Cache-Control: no-store`; wait before retrying, even with correct credentials. The response does not identify the crossed threshold. Redis stores HMAC-derived source/account identifiers, not passwords, OTPs, challenge tokens or plaintext source/account identifiers. Redis is the cross-worker authority. Service outages use bounded process-local fallback, which is not a global distributed limit; Redis connection-pool saturation instead returns 503 / `REDIS_POOL_BUSY` with `Retry-After: 1`.

Changing an active user to inactive through UserService increments `auth_version` in the same transaction. Existing access/refresh tokens, OTP challenges and SSO tickets remain invalid after the account is re-enabled. Password replacement also increments the version. This concerns account disablement, separately from disabling a TOTP binding.

## Storage and evidence

This change introduces no SQL migration: encrypted TOTP/pending secrets, enrollment expiry, replay step, failure/lock state and `auth_version` already exist in the current full schema. One-time challenges use the token blacklist; shared abuse windows live in Redis. Do not replay historical 1.12.1 SQL on a current installation.

Sources: [guard](../../app/core/auth_throttle.py), [configuration](../../app/core/config.py), [auth routes](../../app/domains/platform/api/auth.py), [TOTP routes](../../app/domains/platform/api/two_factor.py), [TOTP service](../../app/domains/platform/services/two_factor_service.py), [user service](../../app/domains/platform/services/user_service.py), [recommendation](../../frontend/src/components/TwoFactorRecommendation.vue). Regression sources: [unit guard tests](../../test/unit/test_auth_throttle.py), [Redis integration tests](../../test/integration/test_auth_throttle_redis.py), [security regressions](../../test/unit/test_review_security_regressions.py). These links describe coverage; they do not claim this documentation edit reran production or real-IdP acceptance.
