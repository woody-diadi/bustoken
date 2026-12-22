# Bustoken Development

[简体中文](../开发文档.md) | **English**

Version **1.12.10**. These guides describe the code and locked dependencies in this repository.

The Vite server routes management, model and audit traffic to ports 8000, 8001 and 8002 respectively. Override the upstream URLs with `BUSTOKEN_DEV_MANAGEMENT`, `BUSTOKEN_DEV_GATEWAY` and `BUSTOKEN_DEV_AUDIT` before starting Vite. Set all three to the same URL for a unified reverse proxy.

## 1. Local environment

Use Python 3.12+, MySQL 8.0+, Redis and Node/npm suitable for Vite 6. Follow [Deployment](deploy.md) with an isolated development database, then run `python -m pip install --require-hashes -r requirements-dev.txt` in the application environment.

Run API, Poller and frontend separately. API hot reload does not imply Poller reload. Never target production credentials or databases with reset tools or integration fixtures.


### Run locally

Run `python tools/init_dev_env.py` once in a new development checkout. The command stops without modifying an existing `.env`. Check `SECRET_KEY`, `JWT_SECRET_KEY` and `JWT_REFRESH_SECRET_KEY` in that file. Use separate random values of at least 32 bytes each. Share the same private configuration across all five processes. Preserve the application key and the API key pepper so you can decrypt stored credentials and validate existing API keys. Debug startup also rejects default, example, short or reused application and token signing keys.

Configure dedicated database credentials for `bustoken_dev` and an isolated Redis instance. Follow the [deployment guide](operations/linux-deploy.md) to initialize an empty database and bootstrap the administrator. Set `DEBUG=True`, activate the virtual environment in the application directory and run `npm --prefix frontend ci --ignore-scripts`. Run each command below in its own terminal.

```bash
BUSTOKEN_PROCESS_ROLE=management python -m app.main
BUSTOKEN_PROCESS_ROLE=gateway python -m app.main
BUSTOKEN_PROCESS_ROLE=audit python -m app.main
python -m app.audit_consumer
python -m app.poller
npm --prefix frontend run dev -- --strictPort
```

Open `http://localhost:3000`. The three debug APIs listen on `127.0.0.1` at ports 8000, 8001 and 8002. These match the Vite proxy targets. Keep debug documentation and detailed errors local. For production use `DEBUG=False` and the service units and reverse proxy in the deployment guide.

### Dependency baseline maintenance

`requirements.in` retains runtime intent and compatibility ranges; `requirements-dev.in` adds test/quality tools to the same inputs. Commit both complete hashed installation locks; never replace them with a personal environment's `pip freeze`. The new runtime packaging dependency interprets standard versions and platform markers. uv is a development tool only.

Use the uv version pinned in the development lock (0.13.4 for this baseline), from the backend directory:

```bash
# Resolve combined runtime/development constraints, retaining existing exact pins.
python -m uv pip compile requirements-dev.in --universal --python-version 3.12 --generate-hashes -o requirements-dev.txt
# Extract the production closure from that same solution.
python -m uv pip compile requirements.in --universal --python-version 3.12 --generate-hashes --constraint requirements-dev.txt -o requirements.txt
```

For an intentional package update, append `--upgrade-package PACKAGE` to the first command; use `--upgrade` only for a deliberate whole-set update. Edit the relevant `.in` when changing compatibility ranges. Always complete both steps and review the lock diff; do not hand-edit versions or hashes. Without upgrade options the resolver prefers existing pins. See [uv locking](https://docs.astral.sh/uv/pip/compile/) and [pip hash checking](https://pip.pypa.io/en/stable/topics/secure-installs/).

Install the development lock in a fresh environment, run `pip check`, `python -m app.dependencies --dev --strict` and relevant regressions. Independently verify a clean production-only installation. Record Python/OS evidence and untested targets. Release notes must describe dependency changes, old/new baselines, install commands and verification. Maintainers control the application version; regenerating locks never bumps it automatically. Future Linux/Docker compatibility adjustments follow the same process.

Compiled distribution uses `requirements-build.txt` to pin Cython and setuptools in the build environment only. All three Python locks are audited; see [compiled distribution](operations/compiled-distribution.md).

### Image processing and QR generation

`app/domains/platform/services/brand_images.py` uses explicit buffer decoders, rejects animation, checks dimensions after orientation correction and strips metadata. Retain the upload concurrency and input/output size limits. QR enrollment uses `qrcode.image.pure.PyPNGImage` locally. Cover alpha, rotation, still-image restrictions, upload routes and QR content when changing these paths.

Start with clean development and runtime environments. Run `python -I tools/prepare_runtime_wheels.py --verify` to check native dependencies. The Linux adapter build uses setuptools and pkgconfig from `requirements-build.txt` and cffi and pycparser from the runtime lock. Build tools stay in a disposable environment. See the [Linux deployment guide](operations/linux-deploy.md).

## 2. Source map

| Path | Responsibility |
| --- | --- |
| app/domains/{domain} | Domain APIs, services, rules, models and persistence |
| app/core | Settings, connections, transactions, auth dependencies, middleware and responses |
| app/background | Durable jobs and coordination |
| app/domains/__init__.py | Model registration |
| frontend/src/api | HTTP clients |
| frontend/src/views | Business screens |
| frontend/src/router/navigation.js | Role-aware navigation |
| frontend/src/locales and app/i18n/locales | Chinese/English messages and error codes |
| test/unit and test/integration | Rules, contracts, persistence and concurrency tests |
| tools | Schema, API, architecture and release validation |

Read repository collaboration rules first. Check `git status --short`; preserve unrelated concurrent changes and do not clean another person's artifacts.

## 3. Change workflow

1. Establish a concrete trigger, current behavior, expected outcome and owning domain from source.
2. Reuse existing services, repository and permission/transaction boundaries.
3. Use Decimal with explicit currencies, units and scale; store UTC and convert display/period boundaries explicitly.
4. Update input validation, authorization, masking, audit, API clients and both locales for interface changes.
5. Register new ORM models and update full/incremental SQL and seed implications.
6. Test observable behavior and failure recovery; documentation-only edits need document validation rather than new business tests.
7. Run relevant checks, distinguishing new failures, existing failures, skips and unexecuted checks.
8. Update affected documentation and review the diff before an authorized commit.

## 4. Backend and frontend conventions

Use typed Python functions, purpose-focused docstrings and 120-column formatting. Business errors use translatable codes and arguments in both languages. Management responses use established wrappers; model routes retain protocol payloads.

Enforce tenant ownership server-side, not just client-submitted enterprise IDs. Avoid unbounded network waits within database transactions. External side effects and unknown results need persisted state and recovery. Published financial terms and request evidence remain historical; corrections append reasoned, idempotent entries.

Use Vue Composition API, existing Element Plus components, Pinia and API modules. Treat menu visibility and action authorization separately. Localize copy, give icon actions accessible names and tooltips, and label quota, tokens, percentages and money accurately. Never submit rounded display values as precise source facts. Verify both ordinary forms and Advanced JSON for new fields.

## 5. Verification commands

From the application directory:

```bash
python -m pytest test/unit --no-cov -q
python -m ruff check app tools test
python -m mypy app/domains
python -m tools.architecture_scan
python -m tools.schema_diff
python -m tools.validate_seed_sql
python -m tools.freeze_openapi check
```

Default pytest configuration enables coverage and an 80% threshold. `--no-cov` helps targeted behavior checks, but does not satisfy the full coverage gate. Existing repository errors should be reported accurately rather than hidden by relaxed checks.

Read each integration test's fixtures/environment requirements before running `python -m pytest test/integration/<file>.py --no-cov -q`. Use a dedicated MySQL service and appropriate temporary-schema privileges. SQLite does not validate MySQL locking or financial precision constraints.

`python -m tools.validate_mysql_release` creates and cleans temporary schemas on the configured MySQL server; it is not read-only. Use an authorized test service. Development reset/restore tools are not routine test setup for an arbitrary database.

From `frontend`:

```bash
npm ci
npm run smoke:i18n
npm run smoke:api
npm run smoke:navigation
npm run build
```

The complete `npm run smoke` suite includes role, supply, routing, financial, audit, safety and release checks. Start with relevant checks, then run required broader gates; do not repeatedly expand testing without a changed risk or failure.

### R09 local integration regression and external acceptance

The following files cover final approval accounting and stale concurrent state, single-use SSO state/tickets, and durable notification retries. Fixtures create and clean owned MySQL schemas using release DDL/seed data. SSO also uses real Redis under a unique random prefix and removes only keys created by that test. Test doubles handle external IdP HTTP and SMTP boundaries without contacting real enterprise systems or recipients.

Inspect fixtures and environment variables first, and target authorized test MySQL/Redis services only. Run from the application directory in the environment installed from the development lock:

```bash
python -m pytest test/integration/test_r09_local_acceptance.py test/integration/test_r09_sso_mysql.py test/integration/test_r09_notification_mysql.py -q -o addopts=
```

Approval route tests share the database session between authentication and request handling to retain production transaction semantics. Two real MySQL sessions reproduce stale-state races; in-memory or mock sessions alone cannot verify locks and ORM refresh. Notification tests persist queue state and control retry due times. SSO tests exercise real Redis atomic consume operations and local account binding.

## 6. Release SQL and OpenAPI

```bash
python -m tools.render_schema
python -m tools.schema_diff
python -m tools.validate_seed_sql
python -m tools.freeze_openapi export
python -m tools.freeze_openapi check
```

Rendering/exporting rewrites tracked release artifacts. Coordinate concurrent work first and review the resulting contracts. Checks do not replace permission/field-semantic review. Fresh installations use final full schema and production seed only. Existing-database changes require independent source-schema prerequisites, transformations, repeat guards and recovery; historical increments stay archived, not in a replay-all install chain.

## 7. Real model validation

Follow the [manual](manual.md) to configure a test enterprise and platform key. Simulate prices/routes before a short real call. Check ownership, usage/cache dimensions, quota reservation/settlement and cost status rather than HTTP 200 alone.

Large cache or statement comparisons require explicit usage authorization and same-account/period official evidence. Local models should receive minimal tests. Explain financial differences by rounding, price, FX, period boundaries and unknown usage; do not hide them with a blanket tolerance.

## 8. Maintain documentation

Chinese and English Markdown are the sources for the offline website:

```bash
cd docs
npm ci --ignore-scripts
npm run build
npm run check
```

Documentation has isolated dependencies. Inventories use OpenAPI/SQL pinned by `documentation.json.contract_sha256`, calculated from UTF-8 text with LF newlines. Review and update hashes together with contract changes, then rebuild/check so code and documentation ship in one commit. Legacy manifests without hashes retain fixed-commit reads. See the [documentation index](../README.md).

## 9. Delivery

Explain the triggering issue, final behavior, validation and limitations. Exclude secrets, bill originals, runtime logs, dependencies, coverage and temporary dumps. Change versions only when the release process or user requests it. Commands in this document are instructions, not a claim that this documentation task ran all business tests.


## Release and security regression entry point

After installing pinned development and npm workspace locks, run python tools/release_check.py. It combines static checks, full coverage, source/dependency review and real-browser role checks. Quick mode does not certify full regression. See [local hardening](operations/local-hardening.md), plus root CONTRIBUTING.md, SECURITY.md and SUPPORT.md.

## Continuous integration

Run static, licensing, frontend and documentation checks locally. Maintainers can also start `bustoken checks` manually in GitHub Actions. See the [release guide](operations/local-hardening.md) for exact scope and full local validation.
