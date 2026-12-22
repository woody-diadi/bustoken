# Ubuntu compiled distribution and offline package verification

[简体中文](../../operations/compiled-distribution.md) | **English**

Current version: **1.12.10**. See [settlement and recovery](settlement-recovery.md).

The first confirmed target is **Ubuntu 24.04 / x86_64 / CPython 3.12**. These tools produce a local release candidate; they do not publish, activate services or connect to a business database. The application version is 1.12.10. Other OS, CPU and Python ABI combinations have not been accepted.

Package names below are command examples. Validate compiled artifacts and actual deployments separately.

Current upgrades require a verified 1.12.10+ five-role baseline and execute only later registered migrations in the exact forward version interval. Preserve application/Redis data, private configuration, logs and pending settlement; install requires empty databases and final full/seed. The independent old-beta reset is not an upgrade or recovery mechanism. Stop new admission and account for in-flight requests and unknown/pending liability; compatible consumers must drain existing work. See [normal deployment](linux-deploy.md).

## Contents and trust

`tools/build_distribution.py` compiles four licensing cores with pinned Cython: the component catalog, signature verification, licensing state and runtime enforcement. The candidate contains extensions in place of those four Python files; the public repository retains all source. Routes, Pydantic schemas and ORM interfaces remain Python modules to preserve generic types, reflection and API contracts.

The archive contains the remaining application, runtime lock and pyproject.toml startup metadata, built frontend, current SQL, public keys, signed community policy, existing LICENSE and third-party notices. It excludes issuer tooling/private keys, real `.env` files, runtime data, Git history, tests and build intermediates. Compilation does not replace the trust root or policy.

The current package includes the independent audit consumer `app.audit_consumer`, the settlement maintenance command `python tools/gateway_settlement.py`, and the database-independent alert command `python -m tools.audit_recording_alerts`. Run these from the installed directory. The package includes the [settlement and recovery](settlement-recovery.md) and [audit alert operations guide](audit-recording-alerts.md). Settlement maintenance retains database and administrator authorization checks. Alerts only observe by default; delivery requires explicit `--send`. No notification credentials or recipients are configured by packaging, and local acceptance does not establish deployment or delivery to real recipients.

The compiled package does not include `deploy.sh` or the complete deployment controller. Obtain those from a reviewed, fixed source commit through a trusted channel when needed, and follow that source revision's deployment gates. The package does not automatically take over existing systemd services or proxies and cannot substitute for the controller's required Git source checkout.

`distribution.json` records version, target, extension ABI, build tools, source HEAD, dirty state, input hashes and every file's SHA-256. The inventory and archive `.sha256` sidecar verify integrity; obtain the checksum and verifier from a trusted distribution channel. They are not publisher signatures. Compilation raises the cost of casual modification and cannot prevent changes by someone controlling the source and runtime.

## Build on the target

Use a controlled Ubuntu 24.04 x86_64 environment with CPython 3.12, a C compiler and development headers (`build-essential python3.12-dev python3.12-venv`). From `ai-quota-platform-fastapi`:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
.venv/bin/python -m pip install --require-hashes -r requirements-build.txt
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python tools/build_distribution.py --output dist
```

Versions and accepted download hashes are fixed. Build tools stay outside customer runtime dependencies. The builder checks the actual OS, CPU and interpreter ABI, checks inputs before and after compilation and never overwrites a candidate. It produces a `.tar.gz` named with version, platform and input digest, plus a checksum sidecar. Run the existing full `tools/release_check.py` gate separately.

## Verify and install

Obtain the verifier, archive and checksum from a trusted channel. These new directories and separate virtual environments are for offline verification or first installation. They do not change an existing service path, take over units or update a proxy. On the target Ubuntu host, use an application account with the necessary directory access:

```bash
sha256sum -c bustoken-1.12.10-ubuntu24.04-x86_64-cp312-SOURCE.tar.gz.sha256
python3.12 /trusted/source/tools/verify_distribution.py \
  --archive bustoken-1.12.10-ubuntu24.04-x86_64-cp312-SOURCE.tar.gz \
  --destination /srv/bustoken/releases/RELEASE
python3.12 /srv/bustoken/releases/RELEASE/verify_distribution.py \
  --directory /srv/bustoken/releases/RELEASE
python3.12 -m venv /srv/bustoken/venvs/RELEASE
/srv/bustoken/venvs/RELEASE/bin/python -m pip install --require-hashes \
  -r /srv/bustoken/releases/RELEASE/requirements.txt
```

Replace `SOURCE` and `RELEASE` with actual candidate identifiers. The standard-library verifier validates ABI, exact inventory, hashes and archive limits before installing to a new directory. It rejects traversal, links, duplicates, extra files, Python sources shadowing compiled cores and private runtime material. Verify before creating a virtual environment or starting the application; keep virtual environments outside inventoried release trees.

For first installation, choose a shared runtime directory such as `/srv/bustoken/shared` under the reviewed deployment plan and create private configuration from `.env.example`. Configure the management, gateway and audit APIs, business Poller and audit consumer with their respective roles, working directories, Python environments and shared spool paths. The deployment owner configures the proxy and static-reading identity separately. Existing deployments retain their original paths, venv, dist and service configuration; do not apply these new-directory examples to them.

For an empty database, follow the current deployment guide: final full schema, production seed, then bootstrap. Assess source-schema prerequisites separately for existing databases. The installer executes no SQL, resets no deployment identifier or revision high-water mark, and generates no issuer key.

## Existing-path release and failure recovery

Back up existing configuration, business data and runtime data, and verify the candidate separately. Prebuilding, copying backups and offline verification must not move or rewrite the running deployment. Release in the original directory while preserving its inode, actual path, ownership, permissions, ACLs, symlinks and service configuration. Update only necessary dependencies in the original venv and build outputs within the original dist; normal Git branch upgrades are fast-forward only. Do not automatically redirect runtime paths to a new release/state/runtime directory or relax parent permissions. The archive verifier only installs into new verification directories; it does not perform existing-deployment updates, SQL migrations, service switching or Nginx changes.

Verify the actual running version, database baseline and complete current 1.12.10+ five-role prerequisites before normal deployment. Stop new admissions and handle in-flight and pending settlement responsibilities. Gateway disconnects, disabling the asynchronous switch and reservation expiry cannot erase pending/unknown liabilities. Compatible consumers continue draining existing work; permanent failures use the packaged maintenance CLI with administrator authorization, version fencing and an audit record. Acceptance covers five-process responsibilities, real HTTP/static-reading identities, the original venv, all three protocols and financial completion. Healthy API/Poller processes alone are insufficient.

Once 1.12.9 has recorded durable settlement responsibilities, directly switching to older code or restoring an older database that cannot represent them is prohibited. Preserve failure evidence, migration progress and unfinished financial facts. Keep compatible 1.12.9 consumers available to drain work and prefer a forward repair. Do not delete pending tasks, clear the database, fabricate migration receipts or treat MySQL DDL as automatically reversible. Any required restore needs a verified backup and an independent recovery gate that proves current responsibilities and data are preserved. A retained old release directory is not evidence of safe rollback.

## Acceptance

Retain separate evidence for the source release gate, invalid archive/configuration retention tests, and signed licensing/person/component/lifecycle regressions against real extensions on Ubuntu. Assert that all four core imports come from installed `.so` files to avoid accidentally testing source. Isolated MySQL tests retain atomic-import, concurrency, revision and fresh-read coverage.

Confirmed trials, immediate expiry/excess restrictions, administrator 30/seven-day reminders and offline renewal are described in the [lifecycle guide](licensing-lifecycle.md), included in both languages in the archive. Prices, formal legal terms and a specific publication contact remain separate. Customer deployment, long-running stability and formal delivery acceptance are deferred to later internal testing.

On a build host with the locked development dependencies and native MySQL tools, check a fresh installation:

```bash
.venv/bin/python tools/check_compiled_distribution.py \
  --directory /srv/bustoken/releases/RELEASE \
  --output var/local-hardening/compiled-check
```

This command verifies the tree, starts its own temporary loopback MySQL instance and runs its selected licensing unit and MySQL regression files only against that owned instance; actual counts come from that run's `summary.json` (139 + 8 describes the historical 2026-10-11 batch). It closes and cleans up the instance afterward. It checks extension origins and inventory before and after tests; failures, skips or cleanup errors reject the candidate. Raw evidence stays local; `summary.json` contains publishable counts, target and hashes only.

From the shared working directory, check with an independent virtual environment containing only the candidate's runtime lock. Development/build tools must not mask missing package files:

```bash
DEBUG=true PYTHONPATH=/srv/bustoken/releases/RELEASE \
  /srv/bustoken/venvs/RELEASE/bin/python /trusted/source/tools/check_compiled_distribution.py \
  --runtime-only --directory /srv/bustoken/releases/RELEASE \
  --output /srv/bustoken/verification/RELEASE
```

This checks startup metadata, exact runtime dependencies, four extension origins and equality with the full frozen OpenAPI, without application lifespan or business-database connections. `DEBUG=true` isolates configuration loading and does not certify production configuration. Complete this check before distribution.

## Corresponding Source

The runtime archive includes LICENSE, NOTICE and SOURCE.md. Provide the exact matching source snapshot, including modified licensing modules and build scripts, alongside binary releases as required by AGPL. `tools/audit_source.py --export dist/bustoken-source.zip` creates a reviewed snapshot without operational issuer tools or Git history. An upstream commit alone does not cover unpublished changes. Compilation does not guarantee algorithm secrecy.
