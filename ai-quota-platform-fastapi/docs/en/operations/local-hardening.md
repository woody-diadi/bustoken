# Release checks

[简体中文](../../operations/local-hardening.md) | **English**

Validate the exact source candidate with locked dependencies and dedicated test services. Results apply only to the revision and environment actually tested.

## Local verification

Install `requirements-dev.txt` with `--require-hashes`; use `npm ci --ignore-scripts` in the frontend, documentation and flowchart workspaces.

```bash
python -m pip check
python tools/check_release_version.py --base-ref <reviewed-commit>
python tools/quota_eq_be00_inventory.py check
python tools/render_schema.py --check
python tools/validate_seed_sql.py
python tools/release_check.py
```

The default `quota_eq_be00_inventory.py check` validates the current API, navigation, schema, seed references and reviewed design records. Use `compare-baseline` only to investigate differences with the pre-migration application. A difference returns status 1 in that mode. Use the current check for releases.

The full gate requires native `mysqld`, `mysql`, `redis-server` and Playwright Chromium. Tests create and remove their own temporary schemas, key spaces or local services; never point them at business services. `--quick` omits full backend regression and `--require-clean` requires committed source. Neither proves a deployment.

## Continuous integration

[GitHub Actions](../../../../.github/workflows/ci.yml) runs only when a maintainer manually starts `bustoken checks`. It checks locked dependencies, Python syntax/lint/types, SQL/seed/version contracts, licensing regressions, frontend smoke/build and documentation consistency. It has no business-environment secrets and performs no production deployment or operational signing.

A full release still requires the local release gate and validation of actual external integrations. [Compiled candidates](compiled-distribution.md) also require extension-origin checks, real licensing regressions and production-only dependency validation.

## Licensing and source checks

Regressions generate ephemeral test keys and isolate SQLite/MySQL data. They exercise signatures and tampering, deployment binding, user/component admission, atomic import, revision high-water marks, expiry and recovery without production bypasses.

The four licensing cores may be compiled as Cython extensions, with matching modifiable source available under AGPL. Checksums establish integrity only when obtained through a trusted channel; they are not publisher signatures.

```bash
python tools/audit_dependencies.py
python tools/audit_source.py --history
python tools/audit_source.py --export dist/bustoken-source.zip
```

Dependency reports record lock hashes and query dates. Failed or incomplete queries are not clean results. Source scanning covers the visible worktree and locally reachable Git objects, with redacted statistics; it does not establish credential validity or ownership.

Public exports exclude Git history, runtime data, internal archives and operational issuer tools. Deleting current files does not remove old branches, PRs or historical objects. Review the hosting scope independently before publication. Keep private keys, customer licenses, `.env` and raw diagnostics outside repositories.
