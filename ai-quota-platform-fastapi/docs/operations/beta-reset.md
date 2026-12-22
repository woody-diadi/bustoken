# 1.12.8 内测环境的一次性重置

**简体中文** | [English](../en/operations/beta-reset.md)

[English](../en/operations/beta-reset.md) · [完整部署指南及参数](linux-deploy.md)

**危险操作。** `reset-beta.sh` 会清空选定的旧 1.12.8 内测环境且不备份。执行前必须单独获得目标环境的明确授权。完成重置并验证为 1.12.10+ 五角色基线后，后续使用[正常升级](manual-update.md)，保留应用数据、Redis、日志、用户和登录 token。

这次重置删除应用用户、组织、业务与审计数据、待办及本应用独占 Redis DB，并清理计划中的项目日志、缓存和产物；不备份、不提供旧数据恢复，使用目标当前 full/seed 建立新应用库。密码、密钥、证书及配置引用路径不动，MySQL/Nginx 服务、其他数据库与共享 systemd journal 保留。本页不表示已在目标服务器清库或部署。

## 1. 使用原配置与固定新入口

已有 profile 不重新 `init`。不要覆盖在线仓库里被 Git 跟踪的入口文件，不要先 pull。先进入现有仓库根目录，使用仓库所有者 fetch，从最终审核的目标完整 SHA 抽取入口到临时目录。下方 SHA 占位必须替换为本次实现最终合入 main 的提交，不能使用历史文档提交。

```bash
BUSTOKEN_REPO="$(pwd)"
BUSTOKEN_OWNER="$(stat -c '%U' "$BUSTOKEN_REPO")"
BUSTOKEN_TARGET='REVIEWED_FINAL_MAIN_FULL_SHA'

sudo -u "$BUSTOKEN_OWNER" git -C "$BUSTOKEN_REPO" fetch --no-tags origin
umask 077
BUSTOKEN_ENTRY_DIR="$(mktemp -d /tmp/bustoken-entry.XXXXXXXX)"
sudo -u "$BUSTOKEN_OWNER" git -C "$BUSTOKEN_REPO" show \
  "$BUSTOKEN_TARGET:reset-beta.sh" > "$BUSTOKEN_ENTRY_DIR/reset-beta.sh"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/reset-beta.sh" \
  show-config --repo "$BUSTOKEN_REPO"
```

逐条检查结果，失败就停止。不指定 `--config` 时，这些命令沿用 Git 本地的 `bustoken.deployConfig`，无需重新填写原路径。仅使用非默认 profile 时，给每条命令一致追加 `--config /实际原路径/deploy.json`，文件仍留在原位置。真正新装的主机使用 `deploy.sh`，按[新环境安装](linux-deploy.md#新环境安装)处理。

## 2. 核对清空与保留边界

只读计划会显示应用 schema 名、Redis 服务器及逻辑 DB 编号。Redis DB 必须由本应用独占；脚本只清这个 DB，不执行 `FLUSHALL`，不触碰其他库。安排入口维护并停止其他本机/远端写入者；五角色不能与旧 combined 写入者并行。

沿用原 `.env`、数据库凭据、JWT/加密密钥、证书及引用路径。只在原文件核对非敏感角色配置：业务 Poller 与审计消费者分别使用当前角色任务名单，不再使用旧组合运行配置；完整默认名单和管理员初始化要求见[环境参数](linux-deploy.md#环境参数差异确认)。原 `INIT_ADMIN_USERNAME` / `INIT_ADMIN_PASSWORD` 用于空库初始化；不在命令中传入密码。脚本持久化 `AUTH_TOKEN_NOT_BEFORE` 使旧登录 token 失效，同时保留密钥，重建后须重新登录和建立用户。

旧部署可能按原指南在首次创建管理员后清空了 `INIT_ADMIN_USERNAME` / `INIT_ADMIN_PASSWORD`；这不表示参数失效。清库后管理员也不存在，生产 seed 不会恢复它。重建前只检查这两个值是否设置，不打印密码；缺失时在服务器私下重新设置初始化凭据，或者完全手工重建时用仅传给 `python -m app.bootstrap` 的临时进程环境。正常升级已有用户库不需要重建管理员。若选择全程手工操作，待当前五角色和站点验收后按[核验登记](linux-deploy.md#已完成手工部署的核验与登记)建立真实新基线，不执行本页的 reset apply。

## 3. 预览并明确执行

```bash
sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/reset-beta.sh" \
  plan --repo "$BUSTOKEN_REPO" \
  --ref "$BUSTOKEN_TARGET"
```

从计划读取两个精确清空选择器，不必为了找编号打开含密码的 `.env`。逐项核对保护路径、清理路径、原/目标 unit、原管理端口、当前 full/seed 与 Nginx 分流。计划不清库、不执行历史 migration。确认后，把下面选择器替换为计划中的精确值再执行：

```bash
sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/reset-beta.sh" \
  apply --repo "$BUSTOKEN_REPO" \
  --reset-database EXACT_APP_DATABASE --reset-redis-db EXACT_REDIS_DB_NUMBER \
  --ref "$BUSTOKEN_TARGET"
```

本次不生成数据库、私有文件或产物备份。清理旧应用数据、日志和产物后，只保留必要保护对象与新阶段记录。宿主 MySQL/Nginx 日志和共享 systemd journal 保留，不能通过清空共享 journal 删除其他服务日志。

## 4. 验证五角色和现有站点

原 profile 路径继续使用，服务配置更新到管理、网关、审计查询、审计消费者和业务 Poller 五个角色；旧 combined unit 停用。管理沿原端口，另外两个 HTTP 端口以计划为准。脚本不提供管理端到模型/审计服务的兼容代理。

保留 Nginx 站点、域名、TLS 和静态路径，将计划分流与[范本](examples/nginx-service-routing.conf)合并到原站点，再核对配置并手工 reload。必须验证原静态 HTTP、新管理员登录、模型网关请求和审计查询；管理接口成功不能代替其他路径验收。部署记录通过也不表示 Nginx 已被自动修改。

## 5. 失败后重新计划

查看本次重置的阶段日志和失败报告，修正失败原因后重新 `plan` / `apply`，再次明确两个清空选择器。每次都是新重建，会删除上次尝试后产生的数据；不恢复旧数据，不使用旧回滚命令。重置验收成功后的日常更新使用 `deploy.sh`，不要再次运行这个重置工具。
