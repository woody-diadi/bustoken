# Independent audit alerts and recovery

[简体中文](../../operations/audit-recording-alerts.md) | **English**

Run `python -m tools.audit_recording_alerts` independently of application configuration, business databases and tenant notification policies. It reads each explicitly configured gateway instance's `/health/ready`, including process-local audit status in HTTP 503 responses, and queues notifications for an existing operations webhook. No additional third-party dependency is required. The default observes and persistently queues; only explicit `--send` sends notifications.

Enterprise alerting depends on tenant policies, recipients and database transactions, so it cannot provide platform alerts during a database outage. Never send global service status to tenants. Existing log/host monitoring can continue consuming structured events. Validate deployment, credentials, network reachability and final recipients separately; local tests do not prove an on-call notification was delivered.

## Configuration and startup

Point each target directly at one real instance, rather than using a load balancer as a substitute for full coverage. Keep probes in the restricted operations network. HTTPS uses system CA verification. Plain HTTP is allowed only on loopback. Redirects and URL credentials are rejected; HTTP proxy environment settings are not inherited. Read the complete webhook URL from the named environment variable and exclude it from state, notifications and logs.

Example private JSON, owned by a dedicated monitor account with mode 0600:

```json
{
  "targets": [
    {"name": "gateway-a", "url": "https://gateway-a.ops.example/health/ready"},
    {"name": "gateway-b", "url": "https://gateway-b.ops.example/health/ready"}
  ],
  "reminder_seconds": 300,
  "webhook_url_env": "BUSTOKEN_AUDIT_ALERT_WEBHOOK"
}
```

Prepare the private parent directory on persistent storage. The tool creates only the final directory and never relaxes existing permissions. Verify these example paths before using them:

```text
python -m tools.audit_recording_alerts --config /etc/bustoken-ops/audit-alerts.json --state-directory /var/lib/bustoken-ops/audit-alerts --once
python -m tools.audit_recording_alerts --config /etc/bustoken-ops/audit-alerts.json --state-directory /var/lib/bustoken-ops/audit-alerts --interval 15 --send
```

Authorize the channel and recipients before using the second command. For systemd supervision, fix the checkout `WorkingDirectory` and venv Python, use a dedicated account, `EnvironmentFile=/etc/bustoken-ops/private-webhook.env`, `Restart=on-failure`, `RestartSec=30` and `UMask=0077`. The account must own its persistent directory. Exclude the secret environment file from public deployment backups. Process `flock` prevents parallel writers to the same state directory. Prefer a failure domain separate from the business database; host monitoring should watch process exit/logs because a crashed adapter cannot guarantee its own alert.

## Notification and incident semantics

- `unavailable`, unreadable probes and any increased gap count are critical. A new gap is critical even if the service recovered between samples to spool/database. Existing gaps on a newly observed instance are not ignored. Spool is a warning; unknown is not healthy.
- Payloads contain only configured target names, instance identity, status, allowlisted aggregate counters and adapter observation times/duration. They omit tenants, requests, traces, `last_gap`, content and credentials. `started_at` is the adapter's first observation, not the original historical start. Source logs/probes additionally expose `incident_since` and `duration_seconds`.
- Changed conditions queue `opened`; persistent conditions remind every 300 seconds by default. The same target/condition has at least a 60-second interval, with separate allowance for escalation. Producer logging also limits each status independently. Counts and checkpoints continue increasing through transitions. Queue `recovered` only in database state without a newly observed gap. Spool recovery does not claim database recovery.
- Each target preserves queue order and attempts at most one HTTP send per pass. Later recovery cannot overwrite an unaccepted severe event. Before POST, fsync a stable `event_id` and full payload to the private checkpoint. Receivers must deduplicate `event_id`; a crash after POST but before acknowledgement persistence can redeliver the same event. Delivery is at least once.
- Only HTTP 2xx records `audit.alert.receiver_accepted` and removes the item. It does not prove a person read it or that downstream SMS/email arrived. Receivers own downstream evidence. Failure logs contain exception types only. Retry starts at 30 seconds and exponentially backs off to 3,600 seconds without discarding incidents after a fixed attempt count. Each socket operation times out after five seconds. The separate process does not block model requests.
- Limits are 256 queued events, 64 configured targets and a 1 MiB checkpoint. Pending reminders for one target merge. A full queue preserves older events, records `audit.alert.queue_full` plus `overflow_count`, and does not advance rejected state; re-observe after space becomes available. Transient states can disappear, so unlimited history or zero notification gaps are not guaranteed. State corruption/write failure preserves evidence and exits 2, rather than sending without persistent identity. `--once --send` exits 1 while work remains. Observation-mode exit 0 does not prove notification.

## Recovery

1. For unavailable/gap, preserve gateway service rules and inspect the audit DB, shared spool mount/ownership/permissions, disk space and inodes. Do not clear directories, delete unacknowledged sources or relax parent permissions. Restore dependencies and let a compatible consumer replay.
2. Check instance observation times, pending DB count/oldest age and spool capacity in the administrator recording page. Page authentication depends on the DB; during a full outage use each instance's probe, logs and this adapter. Database state proves new handoff recovery, not an empty backlog or repaired historical gaps.
3. Independently verify DB/spool backlogs reach zero, content chains validate and original event identities deduplicate. Retain unrecovered gap ranges. Cumulative gaps do not reset; `not_confirmed` is not rewritten as recorded. Claims of output delivery require original HTTP evidence.
4. For webhook failure, repair the receiver/credentials and restart with the same state directory. Do not delete pending events to obtain a healthy display. Retry the same `event_id`. Archive a corrupted checkpoint before restoring a verified backup; record increments lost since that backup. Preserve old incidents/pending notifications across target or instance changes.
5. Back up adapter state, logs and channel configuration under existing procedures; store secrets separately. Use a resource root on the monitor host or separate encrypted backups. An application-host backup does not automatically include another host. There is no automatic history deletion; the operator sets retention for receipts, queue capacity and backups.

Local regression coverage in `test/unit/test_audit_recording_alerts.py` uses real loopback GET/POST, HTTP 503, stable retries after POST 500, 2xx acceptance, recovery order, default observation-only mode, persistent rate limits, queue overflow, sensitive-data exclusion and gaps across samples. Additional tests cover incident duration and flapping. These tests do not establish real-channel delivery or multi-host disaster recovery.

Counter generations use random process identity `audit_recording.producer_instance_id`. A fixed outer `BUSTOKEN_INSTANCE_ID` is not a counter generation. A decrease within one generation is critical reset evidence. The adapter tracks latest observed counters separately from durably queued alert watermarks, preserving gaps seen during cooldown even after a healthy sample. Before a generation switch, queue observed old-generation gaps awaiting rate limits. New-process severe evidence has separate allowance. Deploy the matching probe: old probes exposing only fixed instance names cannot identify process replacement with identical counters.
