# Quick start

[简体中文](QUICKSTART.md) | **English**

Install Python 3.12+, Node.js 24, MySQL 8.0+ and Redis. Use a dedicated development database and Redis DB. Start in the directory where you want to clone the repository.

```bash
git clone https://github.com/woody-diadi/bustoken.git
cd bustoken/ai-quota-platform-fastapi
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements-dev.txt
python -m pip check
python tools/init_dev_env.py
npm --prefix frontend ci --ignore-scripts
```

Run the initializer once per development environment. It creates a private `.env` with separate application, access-token and refresh-token keys and a random API key pepper. An existing file stays untouched. Configure credentials for a dedicated `bustoken_dev` database and an isolated Redis instance. Keep the file out of Git.

For local development from a source ZIP, extract it and start with the virtual environment command in the application directory. Use a Git checkout for `deploy.sh` and release checks, which require Git metadata.

Follow the [deployment guide](ai-quota-platform-fastapi/docs/en/operations/linux-deploy.md) to configure private `.env`, initialize an empty application database with the full schema and seed, bootstrap a real administrator, and start all five roles separately. For an existing installation, follow [normal updates](ai-quota-platform-fastapi/docs/en/operations/manual-update.md); do not re-import the full schema or seed.

See the [development guide](ai-quota-platform-fastapi/docs/en/dev.md) for complete commands. Run `npm --prefix frontend run dev` from the application directory for frontend development.

## Minimal business workflow

1. Create an enterprise, departments and members as an administrator.
2. Configure provider accounts, enterprise model collections, explicit sources and prices, then publish routes.
3. Allocate quota, obtain a platform API key and make one controlled model request.
4. Verify audit records, usage and quota entries; revoke the key and confirm new requests are rejected.

Community policy is included with the application and requires no signing key. To import an existing commercial file, see the [licensing guide](ai-quota-platform-fastapi/docs/en/operations/licensing-lifecycle.md).

## Local verification

```bash
# Run in the application directory. Licensing tests use ephemeral keys and isolated data.
python -m pytest test/unit/test_licensing_p0.py test/unit/test_licensing_p1.py \
  test/unit/test_licensing_p2.py test/unit/test_licensing_sla.py \
  test/unit/test_licensing_connections.py test/unit/test_compiled_distribution.py -q -o addopts=
npm --prefix frontend run smoke:licensing
npm --prefix frontend run build
```

The [release-check guide](ai-quota-platform-fastapi/docs/en/operations/local-hardening.md) describes full validation and native MySQL, Redis and browser prerequisites. Results cover only checks actually run. Validate production deployments and external providers separately.
