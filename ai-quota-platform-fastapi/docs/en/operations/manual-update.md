# Normal updates of an existing installation

[简体中文](../../operations/manual-update.md) | **English**

[中文](../../operations/manual-update.md) · [Full deployment guide and options](linux-deploy.md)

Use `deploy.sh` for routine updates. Its default is `--mode upgrade`: preserve database and Redis data, users, business/audit records, pending work, logs, configuration and keys without proactively invalidating existing login tokens. It does not load the one-time reset or cleanup workflow or rebuild the database. Normal upgrades require a verified **1.12.10 or later five-role baseline**, followed by registered forward migrations.

The old 1.12.8 beta is outside that baseline. Its separately authorized [one-time reset](beta-reset.md) is a different operation; a rejected upgrade is not permission to reset. Merged source and updated documentation do not establish deployment on a target server.

If a current five-role installation was completed entirely by hand while deployment metadata still shows the old version, first follow [manual installation verification and registration](linux-deploy.md#verify-and-register-a-completed-manual-installation). Only after all checks pass may verify-current --record register the observed state. It does not deploy or permit editing state versions to bypass validation. Routine upgrades retain existing file logs, units and private configuration references.

## 1. Reuse the profile and obtain a pinned entry

Follow the [deployment prerequisites](linux-deploy.md) to check that every instance uses the same independent `JWT_REFRESH_SECRET_KEY`. Users must sign in again if their refresh token used the access key for signing, their token lacks an issue time or authentication version, or their SSO ticket lacks its provider, authentication version or two-factor policy.

Do not initialize an existing profile again. Enter the existing checkout root and fetch as its owner; do not pull first or overwrite tracked `deploy.sh`. Extract the reviewed complete target SHA outside the checkout. Check every command before proceeding. Replace `REVIEWED_FINAL_MAIN_FULL_SHA` with the final main commit containing this corrected entry.

```bash
BUSTOKEN_REPO="$(pwd)"
BUSTOKEN_OWNER="$(stat -c '%U' "$BUSTOKEN_REPO")"
BUSTOKEN_TARGET='REVIEWED_FINAL_MAIN_FULL_SHA'

sudo -u "$BUSTOKEN_OWNER" git -C "$BUSTOKEN_REPO" fetch --no-tags origin
umask 077
BUSTOKEN_ENTRY_DIR="$(mktemp -d /tmp/bustoken-entry.XXXXXXXX)"
sudo -u "$BUSTOKEN_OWNER" git -C "$BUSTOKEN_REPO" show \
  "$BUSTOKEN_TARGET:deploy.sh" > "$BUSTOKEN_ENTRY_DIR/deploy.sh"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  show-config --repo "$BUSTOKEN_REPO"
```

Without `--config`, commands reuse Git-local `bustoken.deployConfig`; no path needs to be re-entered. `show-config` displays paths and services without reading environment values. Only for a non-default profile, append `--config /actual/original/deploy.json` consistently; the file stays in place. Optional `set-default --repo "$BUSTOKEN_REPO" --config /actual/original/deploy.json` saves that original path. Never source the environment file or put passwords in arguments.

## 2. Preview the normal upgrade

```bash
sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  plan --repo "$BUSTOKEN_REPO" --mode upgrade --ref "$BUSTOKEN_TARGET"
```

Review the target SHA, verified version/schema baseline, five roles, pending forward migrations, existing configuration/service/static paths and health checks. Upgrade does not execute full/seed, clear schema or Redis, delete historical logs/uploads/pending work or raise `AUTH_TOKEN_NOT_BEFORE`. Keep the original environment file, passwords, keys, certificates, reference paths and users. Review necessary non-secret role settings individually without replacing the environment file.

Stop for an unsupported baseline or incomplete migration chain and verify actual deployment and schema. Never forge receipts, reinitialize the installation or replay historical migration files in bulk. This workflow does not automatically create backups; that does not authorize deleting existing data or backups.

## 3. Apply the same target and verify

```bash
sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  apply --repo "$BUSTOKEN_REPO" --mode upgrade --ref "$BUSTOKEN_TARGET"
```

Use the same SHA as the plan. Account for admission, in-flight requests and pending liability during maintenance; never delete accounting facts to bypass consistency checks. Verify management, gateway, audit query, audit consumer and business Poller, real static HTTP, existing-user login, model requests and audit queries. Routine upgrades retain existing Nginx routing, domain, TLS and static paths without repeating proxy cutover.

## 4. Investigate failures

```bash
sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  status --repo "$BUSTOKEN_REPO" --ref "$BUSTOKEN_TARGET"
```

Keep failure logs, business data and pending work. Use `status` and the failed run journal to identify its exact run ID and stage; the controller distinguishes these cases:

- **Preparation failed before services or database changes:** the journal must explicitly record `services_touched=false` and `database_changed=false`. After correcting the cause, use a new normal plan/apply; the previous baseline is retained and verified again. A failed phase label alone does not establish safety.
- **Services were stopped, but no application SQL intent was recorded:** the journal must explicitly retain `database_changed=false`. Use `--retry-run EXACT_RUN_ID` with the same operation mode, fixed target, original profile/environment and database identity/schema. This retries the full normal deployment, including its planned application SQL; it is not the SQL-skipping case.
- **Publication or health failed after database verification:** the journal must record `database_verified=true`. A normal plan/apply with `--retry-run EXACT_RUN_ID` can rebuild, publish and recheck the same target without replaying application full/seed or migration SQL. It must retain the failed run's mode, fixed target SHA, original profile/environment contents and paths, database UUID and verified schema. Identity/schema checks still run; this does not restore an earlier version.
- **SQL intent was recorded but DDL is unverified, partial or uncertain:** retry is rejected. Inspect the actual schema and receipts, retain the scene and establish a reviewed forward repair. Never edit state or receipts to make a pending run appear successful.

For either accepted explicit-retry case of a failed **upgrade**, replace `EXACT_RUN_ID` with that failed journal's ID and keep `BUSTOKEN_TARGET` at its original fixed SHA. Review the retry plan before applying it:

```bash
BUSTOKEN_FAILED_RUN='EXACT_RUN_ID'

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  plan --repo "$BUSTOKEN_REPO" --mode upgrade --ref "$BUSTOKEN_TARGET" \
  --retry-run "$BUSTOKEN_FAILED_RUN"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  apply --repo "$BUSTOKEN_REPO" --mode upgrade --ref "$BUSTOKEN_TARGET" \
  --retry-run "$BUSTOKEN_FAILED_RUN"
```

For a failed fresh installation, use the corresponding retry procedure only when accepted by the controller and retain `--mode install`; never change the original operation mode. If any identity or input check fails, stop and investigate. Reverting code does not undo DDL. `reset-beta.sh`, Redis flushes, log deletion and legacy rollback commands are not recovery for normal deployment failures.
