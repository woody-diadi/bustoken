# Database initialization

[简体中文](README.md) | **English**

The first public release starts from the current **1.12.10** schema. This directory distributes two initialization scripts only:

| File | Purpose |
| --- | --- |
| [full/initial_schema.sql](full/initial_schema.sql) | Create the complete current schema |
| [seed/seed_data_full.sql](seed/seed_data_full.sql) | Load production base settings, without real users or credentials |

Run these in order on an empty application database, then bootstrap an administrator using the [deployment guide](../en/operations/linux-deploy.md). Application startup does not execute DDL. Never replay full/seed on an existing installation.

Pre-publication migration scripts are not part of this distribution. Future forward migrations are registered in [release-migrations.json](../../release-migrations.json) and, when needed, stored under the application's `migrations/` directory. The current registry is empty. Normal updates require a verified five-role installation on 1.12.10+ and preserve data and private configuration; see [normal updates](../en/operations/manual-update.md).
