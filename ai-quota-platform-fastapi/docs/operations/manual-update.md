# 已有环境正常升级

**简体中文** | [English](../en/operations/manual-update.md)

[English](../en/operations/manual-update.md) · [完整部署指南及参数](linux-deploy.md)

日常使用 `deploy.sh`，默认 `--mode upgrade`：保留数据库、Redis 数据、用户、业务与审计记录、待办、日志、配置和密钥，也不主动废止现有登录 token。它不装载一次性重置或清理流程，不执行全库重建。当前升级入口只接受经过验证的 **1.12.10 及以上五角色基线**，之后按登记的前向迁移升级。

旧 1.12.8 不属于这个升级基线。本次经单独授权的内测清空见[一次性重置](beta-reset.md)；不能因为正常升级预检失败就改用重置。源码合并和本文更新不代表目标环境已部署。

若本次已经完全手工重建为当前五角色，但部署记录仍停留在旧版本，先按[手工部署核验与登记](linux-deploy.md#已完成手工部署的核验与登记)检查实际安装，全部通过后才 `verify-current --record`。它只核验并登记，不替你升级，不允许靠修改 state 版本跳过检查。日常正常 upgrade 沿用已有文件日志、unit、配置文件及引用路径。

## 1. 沿用原配置并取得固定入口

先按[部署准备](linux-deploy.md)确认独立的 `JWT_REFRESH_SECRET_KEY` 已在所有实例配置一致。共享访问令牌密钥签发的刷新令牌、缺少签发时间或认证版本的令牌，以及缺少提供方、认证版本或二次验证策略的 SSO 票据不再生效。通知受影响用户重新登录。

已有 profile 不重新 `init`。先进入现有仓库根目录，使用仓库所有者 fetch；不要先 pull 或覆盖被 Git 跟踪的 `deploy.sh`。从经过审阅的完整目标 SHA 取得外置入口，逐条检查命令成功再继续。占位 `REVIEWED_FINAL_MAIN_FULL_SHA` 必须替换为包含这次入口修正的最终 main 完整提交。

```bash
BUSTOKEN_REPO="$(pwd)"
BUSTOKEN_OWNER="$(stat -c '%U' "$BUSTOKEN_REPO")"
BUSTOKEN_TARGET='REVIEWED_FINAL_MAIN_FULL_SHA'

sudo -u "$BUSTOKEN_OWNER" git -C "$BUSTOKEN_REPO" fetch --no-tags origin
umask 077
BUSTOKEN_ENTRY_DIR="$(mktemp -d /tmp/bustoken-entry.XXXXXXXX)"
sudo -u "$BUSTOKEN_OWNER" git -C "$BUSTOKEN_REPO" show \
  "$BUSTOKEN_TARGET:deploy.sh" > "$BUSTOKEN_ENTRY_DIR/deploy.sh"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  show-config --repo "$BUSTOKEN_REPO"
```

不指定 `--config` 时，所有命令沿用 Git 本地 `bustoken.deployConfig`，不必重新填写路径。`show-config` 只显示路径和服务，不读取环境值。只有非默认 profile 才给各命令一致追加 `--config /实际原路径/deploy.json`，文件仍留在原位置。可选 `set-default --repo "$BUSTOKEN_REPO" --config /实际原路径/deploy.json` 保存原路径。不要 source 环境文件或把密码放入命令。

## 2. 只读预览正常升级

```bash
sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  plan --repo "$BUSTOKEN_REPO" --mode upgrade --ref "$BUSTOKEN_TARGET"
```

检查目标 SHA、当前版本及 schema 基线、五角色、待执行的前向迁移、原配置/服务/静态路径与健康检查。升级不运行 full/seed，不清空 schema 或 Redis，不清理历史日志、上传数据或待办，也不提高 `AUTH_TOKEN_NOT_BEFORE`。原 `.env`、密码、密钥、证书、配置路径及现有用户继续使用；必要非敏感参数按目标角色逐项核对，不覆盖整份环境文件。

当前基线不符合或迁移链不完整时停止，先核对实际部署和结构。不要伪造版本回执、重复初始化或把旧版迁移文件批量重放。此流程不自动生成备份；这不授权删除已有数据或备份。

## 3. 执行同一目标并验收

```bash
sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  apply --repo "$BUSTOKEN_REPO" --mode upgrade --ref "$BUSTOKEN_TARGET"
```

使用计划中的相同 SHA。维护期间处理准入、在途请求和待办责任，不能通过删除账务事实绕过一致性检查。完成后验证管理、网关、审计查询、审计消费者和业务 Poller，核对真实静态 HTTP、现有用户登录、模型请求和审计查询。普通升级保留现有 Nginx 分流、域名、TLS 和静态路径，不需要每次重新切换代理。

## 4. 失败后定位

```bash
sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  status --repo "$BUSTOKEN_REPO" --ref "$BUSTOKEN_TARGET"
```

保留失败日志、业务数据与待办，用 `status` 和失败运行回执核对准确 run ID 与阶段；控制器区分以下情况：

- **准备阶段失败，尚未触及服务或数据库：**回执必须明确记录 `services_touched=false`、`database_changed=false`。修正原因后可重新执行普通 plan/apply；原部署基线保留并重新核验，不能只凭 failed 标签认定可重试。
- **服务已停止，但尚未记录应用 SQL 执行意图：**回执必须明确保持 `database_changed=false`。可显式 `--retry-run EXACT_RUN_ID`，保持原模式、固定目标、原 profile/环境和数据库身份/结构，重新执行正常部署全流程，包括计划中的应用 SQL；这一分支不会跳过 SQL。
- **数据库已核验，随后发布或健康检查失败：**回执必须记录 `database_verified=true`。普通 plan/apply 可携带 `--retry-run EXACT_RUN_ID`，重新构建、发布并检查同一目标，不重放应用 full/seed 或迁移 SQL。必须保持原操作模式、固定目标 SHA、原 profile/环境文件内容与路径、数据库 UUID 和已核验 schema；身份与结构检查仍然执行，不是恢复旧版本。
- **已记录 SQL 执行意图，但 DDL 未核验、部分执行或状态不明：**拒绝重试。保留现场，核对实际 schema 与迁移回执，制定经审阅的前向修复；不要手工修改 state 或回执把 pending 伪装成成功。

对于符合上述两种显式重试条件的失败**升级**，将 `EXACT_RUN_ID` 替换为失败回执中的准确 ID，`BUSTOKEN_TARGET` 保持原固定 SHA；先检查重试计划，再执行：

```bash
BUSTOKEN_FAILED_RUN='EXACT_RUN_ID'

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  plan --repo "$BUSTOKEN_REPO" --mode upgrade --ref "$BUSTOKEN_TARGET" \
  --retry-run "$BUSTOKEN_FAILED_RUN"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  apply --repo "$BUSTOKEN_REPO" --mode upgrade --ref "$BUSTOKEN_TARGET" \
  --retry-run "$BUSTOKEN_FAILED_RUN"
```

新装失败只有控制器接受对应重试分支时才可同样操作，并保持原 `--mode install`，不能改变原操作模式。任何身份或输入检查不通过都应停止排查。代码回退不撤销 DDL；`reset-beta.sh`、清 Redis、清日志及旧回滚命令都不是正常部署失败的恢复手段。
