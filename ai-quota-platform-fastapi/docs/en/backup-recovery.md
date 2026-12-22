# Backup and isolated recovery

[简体中文](../operations/backup-recovery.md) | **English**

Current version: **1.12.10**. See [settlement and recovery](operations/settlement-recovery.md).

## Backup and pending liability in current 1.12.10

The current version is 1.12.10. Quiesce writes from management, gateway, audit-query operations, audit consumers, business Poller and independent scripts. Stop new admission and finish in-flight execution before stopping writers for a consistent snapshot. Do not clear permanent failures or unknown-usage tasks, or release liability, to manufacture quiescence.

Back up terminal provider-attempt evidence, settlement tasks/leases/versions, usage/debits/supply liability, business outbox, audit sources/chains/projections together. Include the complete shared `request_audit_spool` resource, hidden `.status` checkpoints, unconfirmed events and leftover temporary files. Back up the independent notification adapter's checkpoint, pending queue and private configuration on its own host. A backup cannot recreate facts that were never persisted when all save paths failed.

After isolated recovery, verify event identities, chain boundaries, replay idempotency and financial tasks; dump completion or process startup alone is insufficient. Once 1.12.9 writers have run, do not revert to old code or restore an old database to erase subsequent consumption. Disabling async production still requires compatible consumers to drain existing liability. See [settlement and recovery](operations/settlement-recovery.md).

Examples target native Ubuntu 24.04 LTS. Validate target storage, independent secret copies, maintenance windows and actual recovery objectives in your deployment.

Use `python -m tools.recovery` with an explicit plan. The `backup` command reads the source database without modifying it. Run all commands from the backend project with its dependencies installed.

## Storage and scope

The backup plan requires an existing absolute `output_directory` outside the entire Git repository. It may be a local backup volume or an already mounted NAS. Each run writes encrypted streams and publishes an authenticated `manifest.json` only after readback verification. No cloud upload, scheduler or retention deletion is installed by this tool.

Declare all six `resources`: `brand_assets`, `request_audit_spool`, `archives`, `audit_checkpoints`, `bill_originals`, and `deployment_config`. Each has either an absolute directory `path` or an explicit `omitted_reason`. A configured non-empty persistent directory cannot be omitted. Invoice originals must be supplied by their custodian: the invoice UI stores a digest, not the original document.

The data bundle excludes its decryption key and the runtime secret files declared in `secrets`. Each secret entry requires distinct `source` and `recovery_copy` files. The `backup_key_recovery_file` is a separately held copy of the backup KEK. Copies are compared before backup and checked again during recovery. Keep secret directories private using Unix permissions or Windows ACLs. A separate folder on the same disk is not an independent disaster-recovery copy.

This version supports local credential keyrings, InnoDB base tables with primary keys, and the application's normal schema. Views, custom routines/triggers/events, or a Vault Transit deployment require a separately supported and tested recovery procedure; the command refuses these cases. Remote MySQL endpoints require an absolute `ssl_ca` and verified server identity. Local loopback endpoints can use a secured local connection/tunnel.

Metadata is limited to 16 MiB; files plus directories to 100000; the default aggregate plaintext budget is 512 GiB. Payloads stream through authenticated encryption. Provision space for the encrypted staging copy, restored files and MySQL data.

## Establish a maintenance window

Stop all API, Poller, script and other-instance writes to the database and selected directories; settle in-flight work and pause DDL/key rotation. The tool does not stop services for you. `--confirm-quiesced` records this prerequisite. Before/after fingerprints detect changes but do not replace the maintenance window. MySQL transaction snapshots do not synchronize application files and have concurrent-DDL restrictions: [official mysqldump documentation](https://dev.mysql.com/doc/refman/8.4/en/mysqldump.html).

The `application_env` secret is a reviewed export of the effective deployed environment, not `.env.example`. Preserve `SECRET_KEY`, `JWT_SECRET_KEY`, the independent `JWT_REFRESH_SECRET_KEY`, all referenced KEK, pepper, fingerprint and checkpoint key versions, and the required integration secrets. Check the source of each signing key and its configuration across instances before starting services. Include effective absolute storage paths. Dotenv interpolation is disabled during recovery.

If `CREDENTIAL_LOCAL_KEYRING_FILE` is used, declare a separate `credential_keyring` secret entry. Recovery remaps this file reference to its supplied recovery location. The tool validates the material but does not automatically install it as the restored application's runtime configuration.

## Plans and commands

The [complete plan examples](../operations/backup-recovery.md) show every field. Replace all example paths, commit SHA, database identities and environment-variable names before execution. Source and restore password values are supplied through the explicitly named environment variables; plans contain only their names.

Backup-plan fields:

| Field | Purpose |
| --- | --- |
| `format` | `bustoken-backup-plan/v1` |
| `source` | Explicit host, port, user, database, password_env, optional ssl_ca |
| `output_directory` | Existing dedicated backup location outside Git |
| `backup_key_recovery_file` | Independently held backup-key copy |
| `code_revision` | Actual 40-character code SHA |
| `resources` | All six material categories |
| `secrets` | Effective environment/keyring and independent copies |
| `max_total_bytes` | Aggregate SQL/file budget |

Restore-plan fields are `format: bustoken-restore-plan/v1`, `target`, `expected_server_uuid`, `destination_directory` and `secret_files`. Read the reviewed target UUID through a controlled MySQL connection using `SELECT @@server_uuid`. The target instance must differ from the source, its event scheduler must be OFF/DISABLED, and the database must not exist. Preserve the source database name; SQL is not rewritten. The new file destination must be absent with an existing parent.

Example commands, after provisioning private files and supplying password environment variables. /mnt paths must be actual mounted storage; a directory name alone does not establish a separate failure domain. Keep the key under persistent private storage, with an independent recovery copy:

```text
python -m tools.generate_database_backup_key --output /etc/bustoken/secrets/backup-kek.b64
python -m tools.recovery backup --plan /etc/bustoken/ops/backup-plan.json --backup-key-file /etc/bustoken/secrets/backup-kek.b64 --confirm-quiesced tokenplatform
python -m tools.recovery verify --plan /etc/bustoken/ops/restore-plan.json --backup-dir /mnt/bustoken-backups/ACTUAL_BACKUP_DIRECTORY --backup-key-file /mnt/bustoken-recovery-secrets/backup-kek.b64
python -m tools.recovery restore --plan /etc/bustoken/ops/restore-plan.json --backup-dir /mnt/bustoken-backups/ACTUAL_BACKUP_DIRECTORY --backup-key-file /mnt/bustoken-recovery-secrets/backup-kek.b64 --confirm-target ACTUAL_TARGET_UUID/tokenplatform
```

The key generator requires `--output` to specify the private file path. Generate each new KEK once and preserve a separate copy. Do not overwrite keys needed by previous packages. Preserve the matching `.meta.json` sidecar for a custom key ID; both the key bytes and its identifier must match. `verify` authenticates the package and supplied secret files without connecting to MySQL.

## Complete plan examples

Replace example values with verified paths, identities and secret environment-variable names. The first plan is for backup; the second for isolated restore. Never include password values in plans.

```json
{
  "format": "bustoken-backup-plan/v1",
  "source": {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "bustoken_backup",
    "database": "tokenplatform",
    "password_env": "BUSTOKEN_BACKUP_MYSQL_PASSWORD"
  },
  "output_directory": "/mnt/bustoken-backups",
  "backup_key_recovery_file": "/mnt/bustoken-recovery-secrets/backup-kek.b64",
  "code_revision": "REPLACE_WITH_ACTUAL_40_CHARACTER_COMMIT_SHA",
  "resources": {
    "brand_assets": {"path": "/var/lib/bustoken/brand-objects"},
    "request_audit_spool": {"path": "/var/lib/bustoken/request-audit-spool"},
    "archives": {"path": "/var/lib/bustoken/archive"},
    "audit_checkpoints": {"path": "/var/lib/bustoken-audit/checkpoints"},
    "bill_originals": {"path": "/var/lib/bustoken-finance/originals"},
    "deployment_config": {"path": "/etc/bustoken/public-config"}
  },
  "secrets": {
    "application_env": {
      "source": "/etc/bustoken/secrets/effective.env",
      "recovery_copy": "/mnt/bustoken-recovery-secrets/effective.env"
    },
    "credential_keyring": {
      "source": "/etc/bustoken/secrets/credential-keyring.json",
      "recovery_copy": "/mnt/bustoken-recovery-secrets/credential-keyring.json"
    }
  },
  "max_total_bytes": 549755813888
}
```

```json
{
  "format": "bustoken-restore-plan/v1",
  "target": {
    "host": "127.0.0.1",
    "port": 3307,
    "user": "bustoken_restore",
    "database": "tokenplatform",
    "password_env": "BUSTOKEN_RESTORE_MYSQL_PASSWORD"
  },
  "expected_server_uuid": "REPLACE_WITH_REVIEWED_TARGET_SERVER_UUID",
  "destination_directory": "/srv/bustoken-restore/drill-20260921",
  "secret_files": {
    "application_env": "/mnt/bustoken-recovery-secrets/effective.env",
    "credential_keyring": "/mnt/bustoken-recovery-secrets/credential-keyring.json"
  }
}
```

## Restore evidence and failure behavior

All ciphertext is copied into private staging and verified before any target database write. The restore checks every table's row/definition fingerprint, all file hashes, credential/TOTP decryption and historical pepper/fingerprint-key availability.

- `restore-started.json` is an incomplete-operation marker.
- `restore-failed.json` indicates a partial target that must not serve traffic. The tool does not DROP it or force a retry.
- `restore-verified.json` reports `data_verified_application_acceptance_required`; this is not an automatic production release.

After a failure, investigate and provision a new empty isolated target. Keep API/Poller, notifications and paid upstream calls disabled until the deployment's recovery acceptance is reviewed.

Create a separate target runtime configuration before starting services. Keep the original effective-environment file unchanged as verification evidence: its MySQL, Redis, storage and integration addresses may still point at the source. Explicitly remap these to isolated targets and controlled channels. Complete application acceptance in isolation: password and existing 2FA login; existing platform Key verification; historical provider-secret decryption; asset/original/archive reads; signed audit checkpoints matched to the restored chain; a controlled model request; no duplicate accounting on replay; controlled spool replay and background continuation.

Record data size, source/target identities, code/MySQL versions, backup time bounds, omissions, restore duration and application results. CLI duration excludes machine preparation, obtaining keys and operator acceptance, so it is not the service RTO. A successful command does not establish RPO=0.

## Development environments

Use `python -m tools.recovery` with a reviewed plan for development environments too. The CLI processes current recovery bundles only. Specify the source and the isolated target explicitly. The target database must not exist. Recovery never selects an endpoint from application defaults or replaces an existing database.

## Restoring licensing state

Back up `licensing_installations` with business data, preserving the original `deployment_id`, signed document/digest, `version` (API: `installation_version`) and `accepted_revision`. Keep the matching release's trusted public keys and Community policy; the issuer private key is not customer recovery material. Do not regenerate deployment identity, clear revisions or drop licensing state to bypass expiry. Recheck deployment binding, current validity and user counts after restoration. An old backup does not renew an expired grant; renewal still requires a complete higher-revision file. Do not reinitialize licensing state in a restored database that already contains it. See the [SQL guide](../sql/README.md) and [licensing lifecycle](operations/licensing-lifecycle.md).
