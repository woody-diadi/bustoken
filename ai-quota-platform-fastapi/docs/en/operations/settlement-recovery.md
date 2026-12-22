# Durable settlement and audit recovery

[简体中文](../../operations/settlement-recovery.md) | **English**

Run gateway, audit API, audit consumer and Poller separately. Preserve pending/unknown settlement responsibility for accepted work. Disconnects, admission shutdown and license expiry do not establish zero usage or erase outstanding work.

Fresh installations use the current full schema and seed without replaying pre-publication migrations. Normal updates require a verified current five-role installation and preserve paths, private configuration, business data, Redis and audit spool. During recovery, stop new admission, retain evidence and drain work with compatible consumers or repair forward. Restore databases using verified backups and independent recovery checks; DDL is not a rollback-safe transaction.

- Settlement maintenance: `python tools/gateway_settlement.py`. Verify target environment, permissions and arguments before running.
- Audit alerts: `python -m tools.audit_recording_alerts`. The default observes; explicit `--send` sends.
- Follow the [five-role deployment guide](linux-deploy.md) and [backup/recovery guide](../backup-recovery.md).
