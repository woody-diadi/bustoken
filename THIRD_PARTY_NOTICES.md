# Third-party notices / 第三方通知

**简体中文** | [English](THIRD_PARTY_NOTICES.en.md)

固定组件清单见 [CycloneDX SBOM](ai-quota-platform-fastapi/security/dependencies/sbom.cdx.json)，逐包版本、来源和许可见 [第三方组件通知](ai-quota-platform-fastapi/security/dependencies/THIRD_PARTY_NOTICES.md)。已安装组件的 LICENSE/NOTICE 原文保存在其相邻 licenses 目录，原版权声明随原文保留。

组件包括 Python 生产/开发/编译工具锁、前端、文档与流程图工具；重复出现在不同锁中的组件保留各自来源。Cython 3.2.4、setuptools 84.1.0 和 pkgconfig 1.6.0 仅用于构建，不加入客户运行依赖。Cython 原始许可与输出说明见 [构建工具通知](ai-quota-platform-fastapi/security/build-tools/Cython/README.md)，随编译候选保留。未在当前平台安装的可选组件标明从上游发行包获取许可文件；在其他平台交付实际二进制/依赖时重新运行生成器并随包保留对应通知。清单不替代上游 LICENSE，也不作许可兼容性或权属保证。

品牌素材采用 [pyvips](https://github.com/libvips/pyvips)（MIT）和 [pyvips-binary](https://github.com/kleisauke/pyvips-binary)（包声明为 LGPL-3.0-or-later）。后者包含 libvips 及其他原生库。分发包含这些二进制文件的镜像或安装包时，请按[上游构建来源](https://github.com/kleisauke/libvips-packaging)核对所用版本的许可、通知及相应源码要求。各原生组件的版权与许可条款见[8.18.8 上游第三方通知](https://github.com/kleisauke/libvips-packaging/blob/v8.18.8/THIRD-PARTY-NOTICES.md)。双因素认证二维码使用 qrcode 和 PyPNG。

[官方查询记录](ai-quota-platform-fastapi/security/dependencies/dependency-audit.json) 绑定锁摘要和扫描时间。已知漏洞查询不是永久证明，发布时必须重新运行：

```text
cd ai-quota-platform-fastapi
python tools/audit_dependencies.py
```

## 许可文件来源

当前源码包不包含安装后的依赖或预编译应用。组件表列出所有锁定版本，保留包内许可文件或 README 中的许可段落。另有以下来源。

- esbuild 与 Rollup 的平台包分别和同版本主包使用相同的上游 Git 提交及 MIT 声明。表中共用对应主包的许可文件。
- `@vue/devtools-api` 6.6.4 的文本来自[发布提交的原始文件](https://github.com/vuejs/devtools-v6/blob/df6ab6bb7791a7a525a97990de73b3ea5e9a1941/LICENSE)。
- `lodash-unified` 1.0.3 的发布包声明使用 MIT，未附独立许可文件。组件表链接到上游版本声明和 MIT 原文。

## 上游元数据未标明许可的组件

部分包的元数据没有给出标准许可名称，自动清单保留 `NOASSERTION`。下表依据固定版本附带的许可原文或声明整理。各链接指向相应文件，原作者和版权信息保持不变。

| 许可文本 | 组件及版本 |
| --- | --- |
| Apache-2.0 | [cel-python 0.5.0](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_cel-python_0.5.0.txt) |
| BSD-3-Clause | [colorama 0.4.6](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_colorama_0.4.6.txt), [google-re2 1.1.20251105](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_google-re2_1.1.20251105.txt), [jinja2 3.1.6](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_jinja2_3.1.6.txt) |
| MIT | [aiosqlite 0.22.1](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_aiosqlite_0.22.1.txt), [khroma 2.1.0](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_npm_khroma_2.1.0.txt), [mypy-extensions 1.1.0](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_mypy-extensions_1.1.0.txt) |
| MPL-2.0 | [pathspec 1.1.1](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_pathspec_1.1.1.txt), [pytest-metadata 3.1.1](ai-quota-platform-fastapi/security/dependencies/licenses/pkg_pypi_pytest-metadata_3.1.1.txt) |
