# bustoken Deployment

[简体中文](../部署文档.md) | **English**

Version **1.12.10** requires Python 3.12+, MySQL 8.0+ and Redis. The native deployment target is Ubuntu 24.04.

For a fresh installation, follow the [Linux guide](operations/linux-deploy.md) with private configuration, an empty application database and an empty Redis DB. Apply the current full schema and production seed, then bootstrap the administrator. `deploy.sh --mode install` is only for empty environments.

[Normal updates](operations/manual-update.md) require a verified 1.12.10+ five-role installation and preserve users, business data, Redis state, logs, configuration and original paths. The default mode is `upgrade`. Never replay full/seed on an existing database or use a reset to bypass a failed preflight.

## Image and QR dependencies

The runtime uses `pyvips`, `pyvips-binary` and the PyPNG backend for `qrcode`. The host must support the pinned native wheel. Linux deployment prepares dependencies and exercises image codecs and QR generation before stopping services. A normal upgrade removes the retired image package from the dedicated application environment. Existing assets and authenticator bindings are preserved.

After manual installation, run `python -I tools/prepare_runtime_wheels.py --verify` from the application directory with its virtual environment active. If verification fails, check platform support and dependencies in the [Linux guide](operations/linux-deploy.md).

Run management, gateway, audit, audit-consumer and Poller separately; HTTP workers do not consume background jobs. Configure [five-role routing](operations/linux-deploy.md#five-roles-and-nginx), service accounts, directory permissions, certificates and static files for the actual host.

After a manual installation, `verify-current` verifies the running layout; only explicit `--record` records it. See [recovery](backup-recovery.md) and [health checks](health-checks.md).

## Email setup for large exports

Interactive usage, audit log and compliance exports use a fixed threshold of 100,000 records. At 100,001 records the entire result goes by email. Check the following before enabling delivery.

1. Enable an enterprise SMTP channel with valid credentials and verify the requester's account email. Interactive exports use the eligible channel with the lowest ID in the enterprise and the requester's address. Scheduled usage exports use the channel and recipient configured for the schedule.
2. Check Poller health, writable temporary storage and free space. `EXPORT_OUTPUT_DIRECTORY` defaults to `uploads/exports` for scheduled exports. On separate hosts, management and the Poller need access to the same compliance reports via `AUDIT_COMPLIANCE_REPORT_ROOT`. Keep exports and reports outside public static directories.
3. `EXPORT_MAX_FILE_BYTES` defaults to 64 MiB and `EXPORT_MAX_ATTACHMENT_BYTES` to 10 MiB. A ZIP above the attachment limit is split into up to 100 numbered parts, one per message. Leave room for message encoding. Changing these byte limits does not change the row threshold.
4. Use the [acceptance procedure](operations/integration-acceptance.md) with an isolated mailbox to verify the recipient, all parts and the extracted row count. For `unconfirmed` jobs, check mail logs and the mailbox using the job ID before requesting another export.
