# Security reporting

[简体中文](SECURITY.md) | **English**

The currently maintained version is **1.12.10**. Security fixes prioritize the maintained branch; there is no fixed backport period or response SLA for older versions.

Do not submit private keys, access tokens, real business data or full exploit details in public Issues, Pull Requests or attachments.

Use the repository's [private vulnerability reporting form](https://github.com/woody-diadi/bustoken/security/advisories/new) when available. If it is disabled or inaccessible, [request a private contact channel](https://github.com/woody-diadi/bustoken/issues/new?template=contact.yml), without vulnerability details. Wait for a confirmed channel before sending sensitive material.

Include the affected version or commit, a minimal synthetic reproduction, impact and possible mitigations in a private report. Redact logs and requests first. Maintainers will review the report, prepare a fix and regression checks, and coordinate disclosure with the reporter.

The public repository contains verification public keys and community policy. Operational signing keys belong in a controlled signing environment outside repositories; a private Git repository is not a key store. See the [security guide](ai-quota-platform-fastapi/docs/en/security.md) for runtime configuration.
