# Ubuntu 编译发行与离线验包

**简体中文** | [English](../en/operations/compiled-distribution.md)

当前版本 **1.12.10**，相关操作见[结算与恢复](settlement-recovery.md)。

首批目标已确认为 **Ubuntu 24.04 / x86_64 / CPython 3.12**。本工具生成本地发行候选，不发布安装包、不切换服务、不连接业务数据库。当前应用版本为 1.12.10；其他操作系统、架构和 Python ABI 尚未验收。

下方包名为命令示例；编译包验收与目标环境部署分别验证。

当前升级要求已核验的 1.12.10+ 五角色基线，仅执行准确前进区间内未来新增的登记迁移。保留应用/Redis 数据、私有配置、日志与待结算责任；install 只对空库执行最终 full/seed。独立旧内测 reset 不是升级或恢复机制。停止新准入并核对在途、unknown 与 pending 责任，兼容消费者须继续排空。见[正常部署](linux-deploy.md)。

## 包内内容与信任边界

`tools/build_distribution.py` 用固定版本 Cython 编译四个授权核心模块：组件目录 `licensing_catalog`、签名校验 `licensing_crypto`、授权状态 `licensing_service` 和运行准入 `licensing_enforcement`。安装包只保留这四个模块的扩展文件，公开仓库继续提供完整 Python 源码。路由、Pydantic schema 与 ORM 保留 Python 接口，避免改变泛型、反射和 API 契约。

包内包含其余应用源码、生产依赖锁与启动元数据 pyproject.toml、已构建的前端、现行 SQL、公钥、签名社区策略、原 LICENSE 和第三方说明；不包含签发工具、签发私钥、真实 `.env`、运行数据、Git 历史、测试或构建中间文件。现有信任根和策略不因编译而更换。

当前包同时包含独立审计消费者 `app.audit_consumer`、结算维护入口 `python tools/gateway_settlement.py`、独立审计预警入口 `python -m tools.audit_recording_alerts`，以及[结算与恢复 / Settlement and recovery](settlement-recovery.md)和[审计预警运维指南](audit-recording-alerts.md)。从安装目录运行这些入口；结算维护沿用受保护的实际数据库环境和管理员权限，预警默认仅观察，须显式 `--send` 才投递。包内不含通知凭据或预配置收件人，打包及本地验收不代表实际通道已部署或送达。

`deploy.sh` 和完整部署控制器不随编译包提供；需要时须从可信渠道取得经过审核的固定源码提交，并按该源码的部署门禁执行。编译包不会自动接管现有 systemd 服务或代理，也不能冒充控制器要求的 Git 源码工作树。

`distribution.json` 记录应用版本、平台、扩展 ABI、构建工具、源码 HEAD、工作区是否有未提交修改、输入摘要与每个文件的 SHA-256。文件摘要和归档旁的 `.sha256` 用于验证完整性；应从受信任发行渠道取得校验值和校验器，它们本身不是发行者签名。编译增加随手修改成本，不承诺抵御掌握源码和运行环境的人。

## 在目标平台构建

使用干净的受控 Ubuntu 24.04 x86_64 构建环境和 CPython 3.12，安装 C 编译器及 Python 开发头文件（`build-essential python3.12-dev python3.12-venv`）。进入 `ai-quota-platform-fastapi`：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
.venv/bin/python -m pip install --require-hashes -r requirements-build.txt
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python tools/build_distribution.py --output dist
```

依赖版本和允许的下载摘要均固定；构建工具单独记录，不加入客户运行依赖。构建器检查真实 OS/CPU/解释器 ABI，不支持交叉编译后手动改平台标签。编译前后核对输入文件，拒绝覆盖已有归档。输出为带应用版本、平台及输入摘要的 `.tar.gz` 和 `.sha256`；全量发布检查仍按现有 `tools/release_check.py` 执行。

## 验证和安装到新目录

在目标 Ubuntu 环境中，先从受信任渠道获取校验器、归档及摘要。以下新目录与独立虚拟环境用于离线验包或首次安装，不是已有服务的路径切换方案；它们不会接管现有 unit 或修改代理。使用有权限的专用应用账号：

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

将 `SOURCE` 和 `RELEASE` 替换为所收制品的实际标识。校验器只有标准库依赖，先检查 ABI、精确清单、文件摘要及归档大小，再安装到全新目录；拒绝路径穿越、符号/硬链接、重复成员、额外文件、源文件覆盖编译核心和私有运行材料。校验应在创建虚拟环境及启动应用之前完成；虚拟环境单独存放，避免改变受校验的发行树。

首次安装可按审阅后的部署方案选择共享运行目录，例如 `/srv/bustoken/shared`，并从包内 `.env.example` 创建私有配置；为管理、网关、审计 API、业务 Poller 和审计消费者配置相应角色、工作目录、Python 环境及共享补偿路径。反向代理和静态读取身份由部署负责人单独配置。已有部署保留原路径、原 venv、原 dist 与服务配置，不套用这里的新目录示例。

空库仅按现行部署指南导入 `docs/sql/full/initial_schema.sql` 与 `docs/sql/seed/seed_data_full.sql`，再运行 bootstrap。存量库先评估结构及迁移前置条件；安装器不执行 SQL、不重建部署标识、不清空修订高水位、不复制或生成新的签发私钥。

## 存量原路径发布与故障处置

先备份现有配置、业务数据库和运行数据，在独立目录验证候选；预构建、复制备份和离线验包不得移动或改写在线部署。正式发布须保留原部署目录的 inode、实际路径、属主、权限、ACL、软链接关系及服务配置，只在原 venv 更新必要依赖、原 dist 内更新构建产物；Git 分支正常升级只做快进。不能把运行路径自动切到新 release/state/runtime 目录，也不能为排障放宽父目录权限。校验器只负责新目录验包，不承担存量发布、SQL、服务切换或 Nginx 修改。

核对真实运行版本、数据库基线及完整当前 1.12.10+ 五角色前置条件后，按正常部署指南停止新准入并处理在途与待结算责任。网关断开、开关关闭或预留到期都不能清除 pending/unknown 责任；兼容消费者继续排空既有任务，永久失败通过包内维护 CLI 按管理员权限、版本围栏和审计要求处理。健康检查须覆盖五进程分工、真实 HTTP/静态读取用户、原 venv、三协议及账务收尾，不能仅凭 API/Poller 正常判定发布成功。

1.12.9 写入新的持久结算责任后，禁止直接切回旧代码或恢复不能表示这些责任的旧库。保留失败现场、迁移进度与未完成账务事实，由兼容的 1.12.9 消费者排空，优先前向修复；不能删除待办、清库、伪造迁移回执或把 MySQL DDL 当作自动可回滚事务。确需恢复时必须依据已验证备份和独立恢复门禁，并证明当前责任与数据不会丢失；旁置旧发行目录本身不构成安全回退依据。

## 验收要求

源码发布检查、安装器异常归档与配置保留测试，以及目标 Ubuntu 下对真实扩展执行的授权签名/人数/逐组件/生命周期回归须分别留证。测试必须确认四个核心的导入路径来自安装目录的 `.so`，防止误测源码。独立 MySQL 回归继续验证原子导入、并发人数、修订高水位和新读事务。

已确认的试用、到期／超额即时限制、管理员 30/7 天提醒、离线续期和增购流程见[生命周期指南](licensing-lifecycle.md)，安装包包含对应中英文说明。价格、正式法律条款与具体发布联系方式另行确定。客户部署、长期稳定性及正式交付验收按用户要求留到后续内测。

在安装了固定开发依赖和原生 MySQL 工具的构建机上，对全新安装目录执行：

```bash
.venv/bin/python tools/check_compiled_distribution.py \
  --directory /srv/bustoken/releases/RELEASE \
  --output var/local-hardening/compiled-check
```

此命令校验安装树并启动自己拥有的临时回环 MySQL，仅在该实例执行检查器选定的授权单元及 MySQL 回归文件，实际数量以本次 `summary.json` 为准（139 + 8 是 2026-10-11 历史批次），结束后关闭并清理；不复用业务数据库。测试前后检查扩展导入路径和发行清单，任何失败、跳过或清理错误都会拒绝候选。原始日志留在本机证据目录，`summary.json` 只包含可公开的计数、平台及摘要。

在仅安装包内生产依赖的独立虚拟环境中，从共享工作目录执行以下检查；开发/构建工具不能补齐包内缺失文件：

```bash
DEBUG=true PYTHONPATH=/srv/bustoken/releases/RELEASE \
  /srv/bustoken/venvs/RELEASE/bin/python /trusted/source/tools/check_compiled_distribution.py \
  --runtime-only --directory /srv/bustoken/releases/RELEASE \
  --output /srv/bustoken/verification/RELEASE
```

检查启动元数据、固定依赖、四个扩展导入及完整 OpenAPI 与冻结契约的一致性，不执行应用 lifespan 或连接业务数据库。`DEBUG=true` 仅用于隔离配置加载，不代表正式生产配置已验收。发行前应完成这一检查。

## 对应源码

运行包包含 LICENSE、NOTICE 和 SOURCE.md。按 AGPL 要求，在二进制发行旁提供准确匹配的源码快照，包括修改过的授权模块与构建脚本。`tools/audit_source.py --export dist/bustoken-source.zip` 生成经过扫描且不含正式签发工具和 Git 历史的源码快照；上游提交不能代替未公开修改的源码。编译不保证算法保密。
