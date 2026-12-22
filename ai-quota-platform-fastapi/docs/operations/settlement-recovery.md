# 持久结算与审计恢复

**简体中文** | [English](../en/operations/settlement-recovery.md)

网关、审计 API、审计消费者与 Poller 分别运行。已接纳请求产生的 pending/unknown 结算责任必须保留；停止新准入、请求断开或授权到期都不能把未知消耗记为零，也不能删除待办。

首次安装使用当前 full/seed，不重放旧升级脚本。正常升级要求已核验的当前五角色安装，保留原路径、私有配置、业务数据、Redis 与审计 spool。发生故障时停止新准入，保留现场，使用兼容消费者排空或前向修复；数据库恢复按已验证备份和独立恢复门禁操作，不将 DDL 当作可回滚事务。

- 结算维护入口：`python tools/gateway_settlement.py`，执行前核对目标环境、权限和操作参数。
- 审计预警入口：`python -m tools.audit_recording_alerts`，默认观察；显式 `--send` 才发送。
- 部署：[五角色指南](linux-deploy.md)；备份与恢复：[恢复指南](backup-recovery.md)。
