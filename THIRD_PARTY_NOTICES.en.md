# Third-party notices

[简体中文](THIRD_PARTY_NOTICES.md) | **English**

See the [CycloneDX SBOM](ai-quota-platform-fastapi/security/dependencies/sbom.cdx.json) for the pinned component inventory and the [component notices](ai-quota-platform-fastapi/security/dependencies/THIRD_PARTY_NOTICES.md) for versions, sources and licenses. Original LICENSE/NOTICE texts from installed packages are retained in the adjacent `licenses` directory with their copyright statements intact.

The inventory covers Python production, development and compiler locks, plus frontend, documentation and flowchart tools. Components repeated across locks retain each source. Cython 3.2.4, setuptools 84.1.0 and pkgconfig 1.6.0 are build-only dependencies, excluded from customer runtime dependencies. The [Cython build-tool notice](ai-quota-platform-fastapi/security/build-tools/Cython/README.md) preserves its license and generated-output statement alongside compiled candidates. Optional components not installed on the current platform reference upstream distributions; regenerate and include the relevant notices when delivering artifacts for another platform. This inventory does not replace upstream licenses or determine license compatibility or ownership.

Brand images use [pyvips](https://github.com/libvips/pyvips) (MIT) and [pyvips-binary](https://github.com/kleisauke/pyvips-binary) (declared LGPL-3.0-or-later). The latter ships libvips and other native libraries. For images or installation bundles containing these binaries, consult the [upstream build sources](https://github.com/kleisauke/libvips-packaging) for the licenses, notices and corresponding source obligations of the versions distributed. See the [upstream 8.18.8 third-party notices](https://github.com/kleisauke/libvips-packaging/blob/v8.18.8/THIRD-PARTY-NOTICES.md) for the native components. Two-factor QR codes use qrcode and PyPNG.

[Audit records](ai-quota-platform-fastapi/security/dependencies/dependency-audit.json) bind scan dates to exact lock hashes. Vulnerability checks are time-sensitive. Run them again before release:

```text
cd ai-quota-platform-fastapi
python tools/audit_dependencies.py
```

Failed or incomplete queries must not be reported as clean.

## License sources

This source distribution excludes installed dependencies and compiled application binaries. The inventory uses license files or license sections from the package READMEs and the following references.

- The platform packages for esbuild and Rollup have the same upstream Git revision and MIT declaration as their respective main package at the locked version. They share the corresponding license file in the table.
- The `@vue/devtools-api` 6.6.4 notice comes from the [license at the published revision](https://github.com/vuejs/devtools-v6/blob/df6ab6bb7791a7a525a97990de73b3ea5e9a1941/LICENSE).
- `lodash-unified` 1.0.3 declares MIT in its release metadata and ships no separate license file. The table links to the published declaration and the MIT text.

## Components without a declared license label

Some package metadata omits a license label. The generated inventory retains `NOASSERTION` for those entries. This table identifies the license texts or notices included with the pinned versions and links to their original wording and attribution.

| License text | Components and versions |
| --- | --- |
| Apache-2.0 | [cel-python 0.5.0](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_cel-python_0.5.0.txt) |
| BSD-3-Clause | [colorama 0.4.6](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_colorama_0.4.6.txt), [google-re2 1.1.20251105](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_google-re2_1.1.20251105.txt), [jinja2 3.1.6](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_jinja2_3.1.6.txt) |
| MIT | [aiosqlite 0.22.1](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_aiosqlite_0.22.1.txt), [khroma 2.1.0](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_npm_khroma_2.1.0.txt), [mypy-extensions 1.1.0](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_mypy-extensions_1.1.0.txt) |
| MPL-2.0 | [pathspec 1.1.1](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_pathspec_1.1.1.txt), [pytest-metadata 3.1.1](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_pytest-metadata_3.1.1.txt) |
