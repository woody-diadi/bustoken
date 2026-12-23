# Changelog

[简体中文](CHANGELOG.zh-CN.md) | **English**

## Unreleased

- Update Mermaid's [es-toolkit](https://github.com/advisories/GHSA-mc5p-3gj7-h877) dependency from 1.52.0 to 1.53.1 for offline diagram rendering. The renderer now checks the installed version even when using a custom dependency directory.
- Update [Axios](https://github.com/advisories/GHSA-6746-99mh-37fc) from 1.20.0 to 1.21.1 to prevent an uncaught exception during fetch adapter signal cleanup. Rebuild and redeploy the frontend assets for existing installations.

## 1.12.10

- Create development settings once with the new initializer. Debug API launchers bind to loopback, check signing keys and keep secrets out of configuration summaries. See the [development guide](ai-quota-platform-fastapi/docs/en/dev.md) for existing setups.
- Separate release validation from historical comparison. Add a bilingual [code of conduct](CODE_OF_CONDUCT.en.md).

- Replace Pillow 13.0.0 with pyvips 3.2.0 and pyvips-binary 8.18.8 for brand images and PyPNG for two-factor QR codes. Existing assets and authenticator enrollments remain valid. Follow the [deployment guide](ai-quota-platform-fastapi/docs/en/operations/linux-deploy.md) for offline installation and codec checks.
- Add explicit project activation by an enterprise owner or system administrator. Project managers allocate quota to departments. Department administrators issue employee keys and quota. Closure retains cancellation and refund evidence.
- Let employees submit once. Department administrators can request the shortfall and confirm the original request after funding. Fix applicant and approver visibility, pagination and totals.
- Deliver ZIP archives by email for usage, audit log and compliance exports above 100,000 records. Support numbered parts and delivery status. Scheduled usage exports use the configured recipient channel.
- Preview and reconcile estimated usage. Group actual cost by posting time and link adjustments across periods to the original usage.
- Check both employee number and email for OA offboarding, using email alone when the number is absent. Keep retries bound to the original employee.
- Remove legacy runtime and compatibility paths. Normal upgrades require a verified five-role installation running 1.12.10 or later.
- Distribute only current initialization SQL; retain pre-publication history privately.
- Add complete Chinese/English project, support and maintenance guides with reciprocal language navigation.
- Collect license requests privately through an email intake form for maintainer follow-up.
- Standardize repository identity as `bustoken` and clarify AGPL-3.0-only licensing and third-party notices.
- Reorganize public guides around installation, usage, contribution and maintenance.
- Exclude operational issuer tooling and internal delivery records from public source snapshots.
- Run licensing and distribution checks on GitHub Actions only when manually requested.
- Update vue-i18n and follow-redirects to address published security advisories.
- Separate management, model gateway, audit API, audit consumer and business Poller processes.
- Isolate invalid audit chains and improve stream-health recovery and worker health probes.
- Preserve durable settlement responsibility and expose enterprise excess-quota policy with decimal precision.
- Add the audit retry covering index; preserve existing deployment data and private configuration on supported upgrades.
- Include optional 2FA enrollment, shared login protection and session revocation when accounts are disabled.

See the [deployment guide](ai-quota-platform-fastapi/docs/部署文档.md) for supported installation and upgrade prerequisites.
