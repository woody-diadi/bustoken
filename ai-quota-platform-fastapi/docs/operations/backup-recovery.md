# 备份与隔离恢复操作规程

**简体中文** | [English](../en/backup-recovery.md)

当前修复版本 / Current patch: **1.12.10** — [结算与恢复 / Settlement and recovery](settlement-recovery.md).

## 当前 1.12.10 备份与待结算责任

当前版本为 1.12.10。维护窗口须覆盖管理、网关、审计查询中的写操作、审计消费者、业务Poller和独立运维脚本。先停止新准入并处理在途执行，再停止写者形成一致快照；永久失败或未知消费不能通过清空待办/释放责任来达到静止。

数据库备份同时保留provider attempt终态证据、结算任务/租约/版本、usage/扣款/供应责任、业务outbox及审计源、链和投影。`request_audit_spool` 资源必须包含完整共享目录及隐藏 `.status` 检查点、未确认事件和遗留临时文件；独立通知适配器的checkpoint、待发队列和私有配置也须在其所在主机备份。备份不补造全保存路径失败时未落盘的事实。

隔离恢复后核对事件身份、链边界、重复重放幂等及财务待办，不能仅以dump成功或进程启动证明恢复。1.12.9开始写入后不得直接回退旧代码或还原旧库抹除备份后的消费事实；关闭异步生产开关仍需同版本消费者排空已有责任。详见[结算与恢复 / Settlement and recovery](settlement-recovery.md)。

本指南面向 Ubuntu 24.04 原生部署；目标主机存储、独立密钥副本、维护窗口与实际恢复目标须在部署环境验收。

本流程用于内测及允许维护窗口的部署。代码入口是 `python -m tools.recovery`，支持 `backup`、`verify`、`restore`。备份命令只读取源库。

## 1. 存储与支持范围

- `output_directory` 是显式配置、预先创建的绝对路径，必须位于整个 Git 仓库之外。可以使用本地备份盘或已挂载的 NAS；工具不自动上传到对象存储。
- 每次备份生成一个时间戳加随机编号目录。数据库及文件分别流式加密为 `00000000.aes256gcm` 等文件；完整验证之后才写入带签名的 `manifest.json`。
- 每个材料类别都必须声明目录或 `omitted_reason`。已有、配置为使用且非空的品牌/审计 spool/归档/检查点目录不能省略。账单原件目前由企业另外保管，必须自行纳入 `bill_originals`；账单页面的摘要不等于已保存原件。
- 加密包不包含备份解密密钥，也不自动打包 `secrets` 中的应用环境和业务 keyring。它们必须有独立恢复副本，备份前核对副本内容；恢复时重新核对带密钥指纹。签名清单只保存材料标识和校验值，不保存秘密值。
- 第一版支持本地 KEK keyring。Vault Transit 不属于此文件备份的可恢复范围，工具会明确拒绝；Vault 部署需完成其独立密钥服务恢复方案后扩展验收。
- 远程 MySQL 连接必须在端点配置中提供绝对路径 `ssl_ca`，客户端和 Python 驱动均验证证书及服务端身份；本机回环连接可用于受控本机访问或加密隧道。
- 数据库使用 MySQL 原生 dump/import，恢复时保持原库名，并使用不同的 MySQL server UUID。目标库必须不存在，目标实例的 event scheduler 必须关闭。
- 数据内容按主键流式核对；非 InnoDB、无主键、视图或自定义存储程序/触发器/事件会拒绝，不能用退出码掩盖未覆盖的结构。应在与源库兼容的 MySQL 版本上恢复。
- 元数据上限 16 MiB，文件及目录数量上限 100000，默认总明文字节预算 512 GiB。数据库、附件和大文件始终流式处理。目标存储需预留加密暂存副本、还原文件和 MySQL 数据的容量。

单机另一目录不是异地副本。生产负责人仍需把加密包和独立保管的密钥恢复材料复制到不同故障域，设置保留周期、定时任务及失败告警；当前工具不自动调度或删除历史备份。

## 2. 维护窗口与必要材料

执行前暂停所有会写入数据库或相关目录的 API、Poller、后台脚本和其他实例，处理在途请求，暂停 DDL 和密钥轮换。工具不会代替运维停止服务。`--confirm-quiesced` 是对已建立维护窗口的明确确认；工具还会比较采集前后的数据库内容和文件集合，发现变化则失败并清理本次未完成包。前后相等不能替代维护窗口。

`mysqldump --single-transaction` 仅提供其支持的事务表快照，不能同步应用文件，且有并发 DDL 限制：[MySQL 官方文档](https://dev.mysql.com/doc/refman/8.4/en/mysqldump.html)。

秘密材料中的 `application_env` 必须是从实际部署核对得到的有效环境快照，包含所有仍使用的历史版本，不能拿默认 `.env.example` 代替。至少包括：

- `SECRET_KEY`、`JWT_SECRET_KEY` 和独立的 `JWT_REFRESH_SECRET_KEY`。恢复后在启动服务前核对三者的来源与各实例配置。
- `CREDENTIAL_KEY_PROVIDER`、本地 keyring 的 JSON 或文件配置。
- `CREDENTIAL_FINGERPRINT_KEYS_JSON`、`CREDENTIAL_FINGERPRINT_ACTIVE_KEY_ID`。
- `ACCESS_KEY_PEPPERS_JSON`、`ACCESS_KEY_ACTIVE_PEPPER_ID`。
- `MYSQL_DB`，以及四个持久目录的有效绝对路径：`BRAND_ASSET_OBJECT_ROOT`、`REQUEST_AUDIT_SPOOL_DIRECTORY`、`ARCHIVE_COLD_ROOT`、启用时的 `CONTENT_INTEGRITY_ANCHOR_DIRECTORY`。
- 启用的审计检查点签名版本、SSO、通知等其他恢复所需配置。

快照以 dotenv 文件保存，解析时禁止引用恢复机器环境进行变量展开。有效目录必须展开成绝对路径。若使用外置 `CREDENTIAL_LOCAL_KEYRING_FILE`，同时声明 `credential_keyring` 秘密材料；恢复校验会把原路径映射到该材料的恢复路径。源和副本不能是同一个文件或硬链接，也不能混入普通备份目录。

密钥和配置限制为服务/备份账号读取，Linux 使用私有属主及权限，Windows 使用专用目录 ACL。不要把它们放在 Web 静态目录、日志或 Git 中。恢复材料是核验输入，不会自动覆盖目标部署的运行配置。

## 3. 备份计划

以下 JSON 是 Ubuntu 路径示例，必须按实际部署填写。/mnt 路径需实际挂载对应存储，目录名称不代表已经异地隔离；密钥存放在持久的私有目录，另保留独立恢复副本。所有目录需事先准备；省略类别必须写出真实原因。数据库口令通过指定的环境变量提供，不写入计划和命令参数。

```json
{
  "format": "bustoken-backup-plan/v1",
  "source": {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "bustoken_backup",
    "database": "tokenplatform",
    "password_env": "BUSTOKEN_BACKUP_MYSQL_PASSWORD"
  },
  "output_directory": "/mnt/bustoken-backups",
  "backup_key_recovery_file": "/mnt/bustoken-recovery-secrets/backup-kek.b64",
  "code_revision": "REPLACE_WITH_ACTUAL_40_CHARACTER_COMMIT_SHA",
  "resources": {
    "brand_assets": {"path": "/var/lib/bustoken/brand-objects"},
    "request_audit_spool": {"path": "/var/lib/bustoken/request-audit-spool"},
    "archives": {"path": "/var/lib/bustoken/archive"},
    "audit_checkpoints": {"path": "/var/lib/bustoken-audit/checkpoints"},
    "bill_originals": {"path": "/var/lib/bustoken-finance/originals"},
    "deployment_config": {"path": "/etc/bustoken/public-config"}
  },
  "secrets": {
    "application_env": {
      "source": "/etc/bustoken/secrets/effective.env",
      "recovery_copy": "/mnt/bustoken-recovery-secrets/effective.env"
    },
    "credential_keyring": {
      "source": "/etc/bustoken/secrets/credential-keyring.json",
      "recovery_copy": "/mnt/bustoken-recovery-secrets/credential-keyring.json"
    }
  },
  "max_total_bytes": 549755813888
}
```

例如未启用独立检查点时，该项可写成 `{"omitted_reason": "independent checkpoints are not enabled in this deployment"}`，并核对有效环境没有指向已有非空目录。不能为了通过校验随意填写省略原因。

首次配置备份 KEK 时，必须用 `--output` 指定私有文件路径。生成一次后单独保管恢复副本。不要每次备份都覆盖或重新生成旧密钥；如使用自定义 key_id，同时保管匹配的 `.meta.json` sidecar，恢复副本的密钥编号和材料必须一致：

```text
python -m tools.generate_database_backup_key --output /etc/bustoken/secrets/backup-kek.b64
python -m tools.recovery backup --plan /etc/bustoken/ops/backup-plan.json --backup-key-file /etc/bustoken/secrets/backup-kek.b64 --confirm-quiesced tokenplatform
```

输出中的 `backup_directory` 是实际备份位置。`backup_verified` 表示该包及声明的秘密副本通过验证，不代表已有异地副本、定时任务或满足业务 RPO。

## 4. 验证与隔离恢复

先准备另一实例，禁止直接对源实例恢复。通过受控数据库连接读取目标的 `SELECT @@server_uuid`，核对目标用途，将该值固定在恢复计划中。目标 event scheduler 必须为 OFF 或 DISABLED。应用 API/Poller、真实上游和通知通道暂不启动，恢复账号只授予所需目标库权限。

```json
{
  "format": "bustoken-restore-plan/v1",
  "target": {
    "host": "127.0.0.1",
    "port": 3307,
    "user": "bustoken_restore",
    "database": "tokenplatform",
    "password_env": "BUSTOKEN_RESTORE_MYSQL_PASSWORD"
  },
  "expected_server_uuid": "REPLACE_WITH_REVIEWED_TARGET_SERVER_UUID",
  "destination_directory": "/srv/bustoken-restore/drill-20260921",
  "secret_files": {
    "application_env": "/mnt/bustoken-recovery-secrets/effective.env",
    "credential_keyring": "/mnt/bustoken-recovery-secrets/credential-keyring.json"
  }
}
```

目标文件目录必须不存在，父目录必须已存在；目标不能与原文件、备份包或秘密材料重叠。恢复命令不会覆盖非空库，也没有 `--force` 开关。

```text
python -m tools.recovery verify --plan /etc/bustoken/ops/restore-plan.json --backup-dir /mnt/bustoken-backups/ACTUAL_BACKUP_DIRECTORY --backup-key-file /mnt/bustoken-recovery-secrets/backup-kek.b64
python -m tools.recovery restore --plan /etc/bustoken/ops/restore-plan.json --backup-dir /mnt/bustoken-backups/ACTUAL_BACKUP_DIRECTORY --backup-key-file /mnt/bustoken-recovery-secrets/backup-kek.b64 --confirm-target ACTUAL_TARGET_SERVER_UUID/tokenplatform
```

`verify` 不连接数据库。恢复前将密文复制到专属暂存目录并完整验证所有文件和秘密材料，之后才检查目标、建库及导入。导入保留原库名，不对 SQL 做文本替换。恢复后比较全部表结构/行内容摘要，并逐条验证凭据、TOTP 密文和历史 Key 所需材料。

目标目录中的：

- `restore-started.json`：仅表示曾开始，不能用于放行业务。
- `restore-failed.json`：恢复失败；目标可能含部分数据。保留诊断，不自动 DROP，也不自动重试覆盖。
- `restore-verified.json`：数据、文件和密钥检查已通过，状态仍为 `data_verified_application_acceptance_required`。

失败后先检查原因，重新准备独立空目标；不要把已有部分恢复目录或数据库改成强制覆盖。不要手动制造完成标记。

## 5. 应用验收与可恢复性记录

数据核对通过后，在隔离网络中生成目标专用运行配置。保留原有效环境快照作为核验证据，不直接拿它启动应用：其中的 MySQL、Redis、文件路径、上游和通知地址可能仍指向源环境。明确替换为恢复实例、独立 Redis/文件目录及受控外部通道，核对匹配的代码与依赖，再分别验证：

1. 实际密码登录、已启用用户的双因素登录。
2. 原有平台 Key 验证和旧版本供应商凭据解密。
3. 品牌文件、账单原件及归档读取；独立审计检查点的签名和对应数据库链边界。
4. 一次明确受控的模型请求，以及重复/补偿执行不会重复扣账。
5. 审计 spool 的受控回放、后台任务接续和真实外部通道的隔离策略。

测试环境中的受控上游不能替代生产供应商连接验收。恢复 API/Poller 的接流和外部副作用必须在目标环境审核后执行，本工具不自动启动它们。

记录备份开始/结束时间、实际数据边界、数据规模、代码 SHA、MySQL 版本、源/目标身份、恢复步骤耗时、上述业务验证结果及明确省略项。工具耗时不包括新机器准备、密钥取回和人工验收，不能直接当作业务 RTO；RPO 也不能因脚本运行成功就填写为零。

## 6. 开发环境

开发环境也使用 `python -m tools.recovery` 和经过核对的计划文件。命令只处理当前恢复包，必须显式指定源端点和独立的恢复目标，目标数据库必须不存在。工具不会从应用配置推断数据库连接，也不会覆盖已有数据库。

## 授权状态恢复

将 `licensing_installations` 与业务库一起备份，保留原 `deployment_id`、签名文件原文/摘要、`version`（API 字段 `installation_version`） 和 `accepted_revision`。同步保存对应发行版的信任公钥与社区策略；签发私钥不属于客户恢复材料。不得用重新初始化部署身份、清零修订或删除授权表规避失效。恢复后核对原部署绑定、当前有效期及人数；恢复旧备份不会使过期授权重新有效，续期仍需更高修订号的完整文件。已有授权表的恢复库不得重新初始化授权状态，见[SQL 说明](../sql/README.md)和[授权生命周期](licensing-lifecycle.md)。
