# Liveness, readiness and Poller health

[简体中文](../operations/health-checks.md) | **English**

## Five-role checks in current 1.12.10

Check `/health/live` and `/health/ready` separately on management, gateway and audit HTTP instances. Check background roles with `python -m app.poller --health` and `python -m app.audit_consumer --health`. HTTP health and startup grace do not prove that the 17 business and four audit jobs actually ran or that their backlogs converge.

Readiness also reports each producer's audit recording observations. Audit degradation or failure of every save path alone does not remove a gateway from traffic; alert independently at warning/critical severity. Existing MySQL/Redis admission dependencies still determine 503 as before. Observe every instance, not only a load balancer. The authenticated recording-status API can also fail during database outages, so use per-instance probes and the [independent adapter](operations/audit-recording-alerts.md). A return to database recording does not repair historical gaps: separately reconcile audit sources/spool, normal settlement and business-outbox. See [settlement and recovery](operations/settlement-recovery.md).


See [Maintenance guide](../../../SUPPORT.en.md) for the current engineering baseline, release checks and pending deployment acceptance; this guide retains the detailed operating procedure.

<!-- Request capacity protection shares the exact probe classification. -->
Full-request admission reuses these exact GET/HEAD paths. See [resource capacity and recovery](resource-capacity.md) for private resource, pool and backlog telemetry. Saturated business admission does not block liveness; readiness still reports actual dependency availability.

## Probe contracts

| Probe | Successful condition | Failure handling |
| --- | --- | --- |
| GET / HEAD `/health/live` | API process responds; no external checks | A deployment controller may restart after repeated failures |
| GET / HEAD `/health/ready` | Startup validation completed, pooled MySQL `SELECT 1` and Redis PING succeed | HTTP 503 removes this API instance from new traffic until recovery |
| `python -m app.poller --health` | Expected shared tasks satisfy lease, freshness and failure rules | Nonzero exit alerts operators; do not wire this to API liveness |

The two root paths are fixed. Only GET/HEAD on these exact registered paths bypass application business rate limits and HTTPS redirects. They require no login. Similar paths and other methods retain existing rules. HEAD has no body. All responses use `Cache-Control: no-store`; 503 also has `Retry-After: 2`.

Enabled per-user RPM/concurrency limits fail closed with 503 / USER_LIMIT_BACKEND_UNAVAILABLE when Redis is unavailable; they do not fall back to process-local counters. General IP abuse protection retains its separate local fallback. Gateway concurrency slots also require Redis. API readiness does not check upstream providers, enterprise setup or background backlog. Continue the first-request acceptance procedure in the deployment guide.

## HTTP operation

Query the private backend listener directly. Vite forwards only `/api` and `/v1` by default. A frontend SPA fallback returning 200 is not evidence of backend health.

```bash
curl --fail --max-time 3 http://127.0.0.1:8000/health/live
curl --fail --max-time 3 http://127.0.0.1:8000/health/ready
```

Readiness succeeds with HTTP 200:

```json
{
  "code": 200,
  "message": "ready",
  "data": {
    "status": "ready",
    "version": "1.12.1",
    "database": "connected",
    "redis": "connected"
  }
}
```

Dependency failure returns HTTP 503 with `data.status: not_ready`; dependency fields are `connected`, `error` or `timeout`. Before startup and during shutdown the statuses are `starting` and `stopping`, with dependencies `not_checked`. Liveness data contains only `status: alive` and `version`. No database addresses, passwords, exception details or task records are exposed. Update old monitoring that matches the literal `running` to inspect HTTP status instead.

One in-flight generation is shared per API instance. Two dependency checks run concurrently with a default one-second budget each, including pool acquisition. Results are cached for two seconds. Caller cancellation does not cancel shared work; application shutdown cancels it. Async cleanup and scheduling can add overhead, so external timeouts need margin. The existing Redis client's reconnect backoff, about five seconds by default, may also delay recovery.

## Read-only Poller checks

Run in the backend directory using the deployment environment:

```bash
python -m app.poller --health
python -m app.poller --health --jobs gateway-recovery,audit-outbox
python -m app.poller --status
```

`--health`, `--status` and `--check` are mutually exclusive. Status remains a detailed diagnostic; check validates startup configuration and schema. Health reads existing shared state without running jobs, renewing leases, writing task records or scanning the complete startup schema. Database reading has a default five-second budget; allow extra command timeout for imports, configuration and cleanup.

| Exit | JSON status | Meaning |
| --- | --- | --- |
| 0 | healthy | Fresh success and valid scheduling/lease state |
| 0 | degraded | Bounded initial execution grace or a small number of retries after recent success |
| 0 | disabled | No tasks enabled in this check; does not prove any background work is running |
| 1 | unhealthy | Task failure, stale success, timeout, configuration or database access failure |
| 2 | No health JSON guarantee | Invalid CLI arguments |

`--jobs` or `POLLER_ENABLED_JOBS` defines the expected task set; `POLLER_DISABLED_JOBS` still excludes tasks. Only enabled tasks participate. Shared progress may come from any replica owner; this check does not prove an individual process is alive. For sharded deployments, monitor the union of expected tasks with matching disabled-task settings and monitor individual process liveness separately.

Rules:

- Three consecutive failures fail by default. One or two retries remain acceptable only after recent success with valid scheduling.
- An expired lease fails as `lease_expired`. A missed next-run time fails as `overdue` after `POLLER_LEASE_SECONDS` scheduling allowance, 120 seconds by default.
- Success older than `max(task interval × 3, 300 seconds)` fails as `success_stale`, even when a lease keeps renewing.
- A first running attempt with no failures has a finite execution allowance using that same budget from the immutable task record creation time. Reclaiming a task does not reset it.
- Missing tasks fail as `never_run`; no success outside the initial execution allowance fails as `no_success`. Invalid or future progress timestamps fail.

For a fresh deployment, optionally supply its **fixed timezone-aware startup instant**:

```bash
# Replace with the actual deployment startup instant and reuse it on later checks.
python -m app.poller --health --startup-at 2026-09-21T00:00:00Z
```

This allows missing tasks up to 120 seconds by default. Never regenerate the timestamp on each probe. Without it, missing tasks receive no implicit grace. Existing failure records are not hidden by deployment grace. Future startup timestamps fail. Long schedules use their configured intervals; tune budgets using measured normal execution duration.

## Settings and deployment

| Setting | Default | Allowed range |
| --- | --- | --- |
| HEALTH_CHECK_TIMEOUT_SECONDS | 1 | Greater than 0, at most 10 seconds |
| HEALTH_CHECK_CACHE_SECONDS | 2 | 0–30 seconds; 0 disables caching |
| POLLER_HEALTH_TIMEOUT_SECONDS | 5 | Greater than 0, at most 30 seconds |
| POLLER_HEALTH_STARTUP_GRACE_SECONDS | 120 | 0–3600 seconds |
| POLLER_HEALTH_FAILURE_THRESHOLD | 3 | 1–100 consecutive failures |
| POLLER_HEALTH_STALE_INTERVALS | 3 | 1–100 task intervals |
| POLLER_HEALTH_MIN_SUCCESS_AGE_SECONDS | 300 | 1–86400 seconds; minimum success-age budget |

An example policy checks the API every ten seconds with a three-second request timeout and requires three consecutive failures before withdrawing traffic or restarting. Bind restarts only to liveness and traffic eligibility only to readiness. Allow initial startup time in the deployment platform. Use separate Poller alerts.

Prefer direct private backend probes. If Nginx is used, explicitly forward root probe paths and restrict access to your monitoring network:

```nginx
# Exact paths avoid the frontend fallback; preserve backend status and disable caching.
location = /health/live {
    proxy_pass http://127.0.0.1:8000;
    proxy_intercept_errors off;
    proxy_cache off;
}
location = /health/ready {
    proxy_pass http://127.0.0.1:8000;
    proxy_intercept_errors off;
    proxy_cache off;
}
```

Align any outer proxy redirects, rate limits and firewall rules. This code does not install monitoring or traffic/restart controllers.

Tests cover full middleware routing, methods, exhausted business limits, lifecycle, timeouts, request coalescing/cancellation and shared task health decisions. Owned real MySQL/Redis processes exercise pool exhaustion, Redis stop/restart and recovery. Full temporary-database snapshots before/after task health checks prove the reads do not write. Production services are not used.
