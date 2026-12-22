# Linux normal upgrades and installation

[简体中文](../../operations/linux-deploy.md) | **English**

[中文](../../operations/linux-deploy.md) · [Routine update procedure](manual-update.md)

`deploy.sh` performs normal upgrades and fresh installation; its default mode is `upgrade`. Normal upgrades preserve the application database, Redis, users, business/audit records, pending work, logs, configuration and keys without proactively invalidating login tokens. They do not load the one-time reset/cleanup workflow. `install` requires an empty application schema and empty Redis logical DB, then executes the current final schema and production seed.

[reset-beta.sh](beta-reset.md) erases the selected legacy beta environment. It requires explicit authorization for that specific target. Never use it for normal upgrades or recovery after an upgrade failure. No old combined-runtime compatibility, cross-baseline old-data upgrade or automatic rollback is provided. This documentation does not establish deployment or reset on a target server.

## Scope and prerequisites

Configure `SECRET_KEY`, `JWT_SECRET_KEY` and `JWT_REFRESH_SECRET_KEY` separately in the private production `.env` or secret manager. Generate at least 32 random bytes for each key independently. Use the same value for each setting across all instances. Startup rejects empty, short, built-in, example and reused signing keys. Preserve existing keys that meet these requirements. Before changing a key, check the effect on active sessions, business fingerprints and key material, and verify the recovery plan. If the installation shared a signing key, provision the separate key before the switch and plan for users to sign in again. A single-process `DEBUG` instance with an empty setting generates an ephemeral refresh key. Restarting that process invalidates its refresh tokens.

Use Linux, system-level systemd and a Git checkout. Provide Python 3.12, Git, Node/npm, a MySQL client, systemd, curl and reachable MySQL/Redis. Reuse the actual service account, checkout, private environment, database credentials, profile, keys and certificate paths; do not replace real paths with example values.

Normal upgrades require a complete five-role profile, successful deployment state, matching actual schema and database UUID, a source baseline of at least 1.12.10 and a target that does not downgrade. Future migrations must be registered in the target manifest, newer than 1.12.10 and within `(database version, target version]`; verify each SHA and postcondition. An unchanged schema requires no DDL. Historical SQL remains for traceability, never bulk replay. Reject unsupported baselines instead of silently installing or resetting.

### Offline installation and image checks

The native `pyvips-binary` wheel supplies libvips and must match the target Python, CPU and system libraries. The Python binding `pyvips` is source-only. Preparation verifies the source hash, builds one pure Python wheel with locked tools in a temporary environment and records the per-run install lock digest. All other runtime packages must have binary wheels. Preparation and activation use the same offline files. Activation checks the lock digest and wheel hashes again.

Normal upgrades remove Pillow only from the dedicated application environment. For a manual installation, use a clean environment with the current lock. Running `pip install -r` in an existing environment leaves removed packages installed. Leave system Python and unrelated environments intact.

Run these checks from the application directory with the deployment interpreter.

```bash
python -m pip check
python -m app.dependencies --strict
python -I tools/prepare_runtime_wheels.py --verify
```

The last command checks the loaded libvips version, PNG, JPEG, WebP and local QR encoding. If there is no compatible native wheel, offline verification fails or the retired library remains importable, correct the environment and repeat preparation. Keep hash verification enabled.

## Commands and complete option reference

| Command | Current behavior |
| --- | --- |
| `show-config` | Displays selected paths and services without reading environment values or exposing passwords. |
| `set-default --config PATH` | Saves Git-local `bustoken.deployConfig`; does not initialize or deploy. |
| `inspect` | Inspects the checkout and local application services. |
| `init --mode install` | Creates a five-role profile for a new installation only. |
| `plan --mode upgrade` | Read-only review of baseline, target, forward migrations and services; upgrade is also the default. |
| `apply --mode upgrade` | Publishes and verifies the target while retaining database/Redis data, logs, users and configuration. |
| `plan/apply --mode install` | Previews/performs installation on empty databases; rejects existing data. |
| `verify-current [--record]` | Verifies an already completed current manual installation; only --record registers it. Does not deploy code. |
| `status` / `health` / `logs` | Shows stages, five-role health or service logs. |

| Option | Meaning |
| --- | --- |
| `--repo PATH` | Actual absolute checkout path; required for an external entry. |
| `--config PATH` | Optional non-default profile path; otherwise reuse the saved repository-local path. |
| `--ref FULL_SHA` | Pins a reviewed complete commit for entry, code and migrations. Default local origin/main does not mean it was fetched. |
| `--fetch` | Fetches origin objects/refs without pulling or replacing live files first. |
| `--mode upgrade` / `--mode install` | Default normal upgrade; explicitly select install for a new environment. |
| `--retry-run EXACT_RUN_ID` | Retries an accepted failed run with the same mode, fixed target and unchanged inputs; application SQL is skipped only after recorded database verification. |
| `--draft` / `--interactive` | Draft/interactive init modes. |
| `--record` | Only for verify-current; publishes private verification evidence and current state after all checks pass. |
| `--lang zh` / `--lang en` | Changes prompts, not semantics. |

The normal entry has no rebuild, reset selectors or backup flags, and no old resume/rollback/adopt/repair-layout/service-plan workflow. Runner internals are supplied by the entry. This workflow creates no automatic backup; normal upgrades still retain existing data, logs and backups.

## Obtain the new entry without replacing tracked live files

Follow [routine update step 1](manual-update.md#1-reuse-the-profile-and-obtain-a-pinned-entry): enter the existing checkout, fetch as its owner, extract the target `deploy.sh` with `git show` into an external mktemp directory, then invoke it through `bash` with `--repo`. Do not pull first or overwrite tracked files. Replace `REVIEWED_FINAL_MAIN_FULL_SHA` with the final main commit containing this correction.

Without `--config`, show-config, plan and apply reuse `bustoken.deployConfig`; no unknown path must be re-entered. Only a non-default profile requires its explicit original path. Never initialize an existing profile again. Commands contain no passwords; never source/eval environment files.

## Environment parameter review

Keep the original environment file, passwords, JWT/encryption keys, certificates and reference paths. Review necessary non-secret settings individually against the target; do not copy over the entire `.env.example`. Only independent five-role execution is supported. Business Poller and audit consumer must each cover their owned jobs; do not reuse obsolete combined-runtime settings or job lists.

Each worker can use its complete owned job set as below. If using explicit lists, verify all required business/audit jobs; `*` does not assign audit-consumer jobs to Poller.

```dotenv
POLLER_ENABLED_JOBS=*
POLLER_DISABLED_JOBS=
AUDIT_CONSUMER_ENABLED_JOBS=*
AUDIT_CONSUMER_DISABLED_JOBS=
```

Normal upgrades retain administrators and users, do not recreate accounts and do not raise `AUTH_TOKEN_NOT_BEFORE`. Existing tokens keep their original lifetime and authentication rules. Only fresh installation or the separate reset bootstraps an administrator into an empty database: `INIT_ADMIN_USERNAME` is 1–50 characters without surrounding whitespace; `INIT_ADMIN_PASSWORD` has at least eight characters with uppercase, lowercase and a digit. Production seed contains no business users or real passwords; never pass initialization passwords in arguments.

## Verify and register a completed manual installation

Publishing current roles and importing current full/seed manually does not update an old `state.json`. Never change its version from 1.12.8 to 1.12.10 by hand. `verify-current` checks an already completed current 1.12.10+ installation; it does not deploy, migrate old data, import application SQL, initialize accounts, edit configuration/services, or clear logs/Redis.

First record the actual five roles, individual HTTP health addresses, unit worker/memory budgets, physical host memory and OS/database reservation in the original profile. Set the existing site's `frontend_health_url` and real Nginx `frontend_user`. Custom service names and multiple explicitly listed business Pollers are supported. Keep private paths; live units and arguments must match the profile. Processes must have started after their current source, dependencies and environment were published. Verification never restarts them.

The entry and deployed checkout must identify the same current full commit. Check before recording:

```bash
BUSTOKEN_CURRENT="$(sudo -u "$BUSTOKEN_OWNER" git -C "$BUSTOKEN_REPO" rev-parse HEAD)"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  verify-current --repo "$BUSTOKEN_REPO" --ref "$BUSTOKEN_CURRENT"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  verify-current --record --repo "$BUSTOKEN_REPO" --ref "$BUSTOKEN_CURRENT"
```

Checks cover clean source/version metadata, current processes and role ownership, installed dependencies, matching application/deployment MySQL UUID/schema, the complete current structure, an active administrator, Redis identity, every role's health, spool fsync capability and actual frontend HTTP content. Verification acquires deployment locks, creates/drops its own random reference schema, and writes/removes a temporary spool probe. It does not modify application database or Redis business data. The deployment account needs reference-schema create/drop privileges. Pending deployments, wrong identities and stale processes fail without registering success.

systemd can display empty credential lists as `SetCredential=[unprintable]` or `LoadCredential=[unprintable]`. Verification and normal upgrade use the system's `busctl` to read the actual arrays. Empty lists pass; extra credentials, failed bus queries and unknown reply formats still fail without exposing credential names, paths or contents. Do not clear unit directives, change logging or disable verification to work around the display placeholder.

Without --record, existing deployment state remains. With it, only a private verification receipt and the observed current schema/UUID/commit fingerprints are published after all checks. Old migration receipts are not copied and deployment stages are not fabricated. Normal upgrade planning can then use this verified baseline. This does not convert an unreconstructed old 1.12.8 installation into a supported baseline.

### Initial budget for a small host

For a four-core beta host with an actual 3719 MiB, start with one process per role: gateway 768 MiB, management and business Poller 384 MiB each, audit query and audit consumer 256 MiB each. Application maxima total 2048 MiB; set host_memory_mb=3719 and reserved_memory_mb=1536. Limits do not preallocate RAM. Leave room for MySQL, Redis, Nginx, OS and maintenance; do not declare an example 8192 MiB as real capacity. Adjust against concurrency, backlog, MemoryCurrent/MemoryPeak, OOM and restarts. This example is not a load-test result.

## Retain existing file logging

Normal upgrades retain existing units, Uvicorn logging configuration, file paths and rotation policy. They do not replace append logs with journal logging. The logs action reads configured stdout/stderr files and Uvicorn YAML/JSON file handlers, including access.log, then adds lifecycle journal entries. Files are read with the runtime user's privileges; other logging configuration values and environment contents are not printed. It creates, clears and rewrites no logs. Investigate original path permissions on read failures. Journal-based fresh-install examples do not require existing installations to switch.

## Routine upgrades

For a supported baseline, follow [normal manual updates](manual-update.md): show-config → `plan --mode upgrade --ref FULL_SHA` → `apply --mode upgrade --ref FULL_SHA`, using the same target. No database/Redis flush, historical log/upload/pending-work deletion, key/reference relocation or forced login reset occurs.

Failure handling depends on the journal. If preparation explicitly left services and the database untouched (`services_touched=false`, `database_changed=false`), correct the cause and start a new normal plan/apply against the retained baseline. If services were stopped but `database_changed=false` confirms no application SQL intent, explicit `--retry-run EXACT_RUN_ID` retries the full normal deployment, including planned SQL, with unchanged inputs. If the database was verified (`database_verified=true`) before publication/health failed, use `plan/apply --retry-run EXACT_RUN_ID` with the same operation mode, target SHA, original profile/environment contents and paths, database UUID and verified schema. This rebuilds/publishes/checks the target without replaying application full/seed or migration SQL. Structural and identity verification still runs. Once SQL intent has been recorded, unverified, partial or uncertain DDL remains blocked; do not edit state or blindly replay SQL. See [failure handling and exact retry commands](manual-update.md#4-investigate-failures). This is neither old-runtime compatibility nor rollback, and the independent beta reset is never normal failure recovery.

## Fresh installation

Prepare the checkout, service account, private configuration, database permissions, empty application schema and empty Redis logical DB. Obtain `BUSTOKEN_REPO`, `BUSTOKEN_ENTRY_DIR` and pinned `BUSTOKEN_TARGET` through the entry procedure above. Only a new installation without a profile chooses a new configuration path and runs:

```bash
BUSTOKEN_NEW_CONFIG='/your/new/private/deploy.json'

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  init --repo "$BUSTOKEN_REPO" --config "$BUSTOKEN_NEW_CONFIG" \
  --mode install --interactive --ref "$BUSTOKEN_TARGET"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  plan --repo "$BUSTOKEN_REPO" --config "$BUSTOKEN_NEW_CONFIG" \
  --mode install --ref "$BUSTOKEN_TARGET"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  apply --repo "$BUSTOKEN_REPO" --config "$BUSTOKEN_NEW_CONFIG" \
  --mode install --ref "$BUSTOKEN_TARGET"
```

Install cannot overwrite existing data; existing profiles do not repeat init. Normal upgrades do not flush Redis. The separate reset requires verified exclusive ownership of its Redis logical DB.

## Five roles and Nginx

| Role | Entry | Responsibility |
| --- | --- | --- |
| Management | `app.management:app` | Login, configuration and management APIs. |
| Gateway | `app.gateway:app` | Model requests and streaming. |
| Audit query | `app.audit:app` | Request and operation audit queries. |
| Audit consumer | `python -m app.audit_consumer` | Audit persistence and projection. |
| Business Poller | `python -m app.poller` | Business jobs, settlement and recovery. |

Normal upgrades retain existing five-role units, ports and Nginx routing. Only first installation or this beta transition from the old layout needs manual gateway/audit routing from the [example](../../operations/examples/nginx-service-routing.conf). Management retains its existing port without a legacy URL compatibility proxy. Keep the Nginx site, domain, TLS and static root/alias. The script neither replaces nor reloads Nginx.

Audit matches must precede broad `/api/v1` regex matches; a `^~` management fallback must not capture audit routes. During initial cutover, verify actual ports, URIs, proxy headers and SSE settings, run `nginx -t`, then reload manually. Configure `frontend_health_url` to test real static HTTP. Management health does not validate gateway, audit, consumers or the static entry.

Client IP controls login limits and IP allowlists. Each of the three proxy locations must explicitly set `X-Real-IP $remote_addr`, `X-Forwarded-For $proxy_add_x_forwarded_for` and `X-Forwarded-Proto $scheme`; a location with its own `proxy_set_header` directives cannot rely on server-level inheritance. The application uses the client address normalized by Uvicorn. HTTP roles listen only on loopback and trust proxy headers only from `127.0.0.1`; do not use `--forwarded-allow-ips '*'`. If a load balancer precedes Nginx, configure only its actual trusted networks in Nginx. Code upgrades do not change or reload the existing Nginx configuration; review the effective configuration before applying it manually.

## Historical boundaries
