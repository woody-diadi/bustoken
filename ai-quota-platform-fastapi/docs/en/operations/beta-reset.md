# One-time reset of the 1.12.8 beta environment

[简体中文](../../operations/beta-reset.md) | **English**

[中文](../../operations/beta-reset.md) · [Full deployment guide and options](linux-deploy.md)

**Destructive operation.** `reset-beta.sh` erases the selected 1.12.8 beta environment without making a backup. Obtain explicit authorization for that specific target before proceeding. For later upgrades of a verified 1.12.10+ five-role baseline, use [normal updates](manual-update.md); those preserve application data, Redis, logs, users and login tokens.

This reset deletes application users, organizations, business/audit data, pending work and the application-exclusive Redis DB, plus the planned project logs, caches and artifacts. It creates no backups and offers no old-data recovery. It installs the target current full schema and production seed. Passwords, keys, certificates and configuration reference paths remain, as do MySQL/Nginx services, other databases and shared systemd journals. No target-server reset or deployment is claimed by this documentation.

## 1. Reuse the original profile and a pinned new entry

Do not initialize an existing profile again, overwrite tracked entry files in the live checkout, or pull first. First enter the existing checkout root. Fetch as the checkout owner and extract the final reviewed entry to a temporary directory. Replace the SHA placeholder with the final main commit containing this implementation, not a historical documentation commit.

```bash
BUSTOKEN_REPO="$(pwd)"
BUSTOKEN_OWNER="$(stat -c '%U' "$BUSTOKEN_REPO")"
BUSTOKEN_TARGET='REVIEWED_FINAL_MAIN_FULL_SHA'

sudo -u "$BUSTOKEN_OWNER" git -C "$BUSTOKEN_REPO" fetch --no-tags origin
umask 077
BUSTOKEN_ENTRY_DIR="$(mktemp -d /tmp/bustoken-entry.XXXXXXXX)"
sudo -u "$BUSTOKEN_OWNER" git -C "$BUSTOKEN_REPO" show \
  "$BUSTOKEN_TARGET:reset-beta.sh" > "$BUSTOKEN_ENTRY_DIR/reset-beta.sh"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/reset-beta.sh" \
  show-config --repo "$BUSTOKEN_REPO"
```

Check each result and stop on failure. With no `--config`, these commands reuse Git-local `bustoken.deployConfig`; there is no need to re-enter its path. Only for a non-default profile, append `--config /actual/original/deploy.json` consistently; the file stays at its original path. A genuinely new host uses `deploy.sh` and follows [fresh installation](linux-deploy.md#fresh-installation).

## 2. Confirm what is cleared and retained

The read-only plan identifies the application schema, Redis server and logical DB. Redis must belong exclusively to this application; only that DB is cleared, never `FLUSHALL` or other databases. Arrange ingress maintenance and stop other local/remote writers. Five roles must not operate alongside old combined writers.

Keep the original `.env`, database credentials, JWT/encryption keys, certificates and references. Review only necessary non-secret role settings in the original file: use the target business and audit-consumer job lists; obsolete combined-runtime settings are not supported. See [environment review](linux-deploy.md#environment-parameter-review) for full default lists and administrator initialization requirements. Existing protected `INIT_ADMIN_USERNAME` / `INIT_ADMIN_PASSWORD` initialize the empty schema; never pass passwords in commands. A persisted `AUTH_TOKEN_NOT_BEFORE` cutoff rejects old login tokens while retaining signing keys. Sign in again and recreate users after rebuilding.

An older installation may have cleared INIT_ADMIN_USERNAME / INIT_ADMIN_PASSWORD after its first bootstrap, as the original guide instructed. The parameters remain functional. Clearing the database also removes its administrator; production seed does not recreate it. Before rebuilding, inspect only whether these values are set. Provide missing bootstrap credentials privately on the server, or use temporary process environment for python -m app.bootstrap during a completely manual rebuild. Normal upgrades of an existing user database do not recreate administrators. After a manual rebuild passes five-role/site acceptance, use [verification and registration](linux-deploy.md#verify-and-register-a-completed-manual-installation) to establish the actual current baseline instead of running this page's reset apply.

## 3. Preview, then explicitly apply

```bash
sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/reset-beta.sh" \
  plan --repo "$BUSTOKEN_REPO" \
  --ref "$BUSTOKEN_TARGET"
```

Read both exact reset values from the plan; opening a password-bearing `.env` just to find the DB number is unnecessary. Review protected and deleted paths, old/target units, the original management port, current full/seed and Nginx routing. Preview does not reset databases or execute historical migrations. Then apply:

```bash
sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/reset-beta.sh" \
  apply --repo "$BUSTOKEN_REPO" \
  --reset-database EXACT_APP_DATABASE --reset-redis-db EXACT_REDIS_DB_NUMBER \
  --ref "$BUSTOKEN_TARGET"
```

Replace both selectors with the exact values from the reviewed plan. No database, private-file or artifact backups are created. Old application data, logs and artifacts are removed, retaining required protected objects and new stage records. MySQL/Nginx logs and shared systemd journals remain; do not purge a shared journal and thereby delete other services' logs.

## 4. Verify five roles and the existing site

The profile stays at its original path and is updated for management, gateway, audit query, audit consumer and business Poller. Old combined units are disabled. Management retains its original port; the plan defines the two other HTTP ports. There is no compatibility proxy from management to model/audit services.

Keep the existing Nginx site, domain, TLS and static paths. Merge the planned routes and [example](../../operations/examples/nginx-service-routing.conf), validate configuration and reload manually. Verify static HTTP, the new administrator login, a gateway request and audit queries. A working management API does not validate the other paths; a successful deployment record does not mean Nginx was modified automatically.

## 5. Plan again after failure

Read the new reset operation's stage logs and failure report. Correct the cause, then run a new `plan` / `apply`, explicitly confirming both reset selectors again. Every apply is a new reset and deletes data created after the previous attempt. There is no old-data recovery; do not use legacy rollback commands. Once reset and acceptance succeed, use normal `deploy.sh` upgrades, never this reset tool for routine updates.
