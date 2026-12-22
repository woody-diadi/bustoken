# 仓库工作指引

**简体中文** | [English](AGENTS.md)

修改行为前阅读 README.md、CONTRIBUTING.md 和 ai-quota-platform-fastapi/docs 中相关指南。

- 版本权威为 ai-quota-platform-fastapi/pyproject.toml，使用 1.12.X 发布系列。
- 支持 management、gateway、audit、audit-consumer 和 poller 五角色；不得恢复已退役的 api/combined 运行模式。
- deploy.sh 正常升级保留业务数据、Redis 状态、日志、私有配置、路径、权限及已接纳请求的记账责任。要求已核验的 1.12.10+ 五角色安装。新装要求空应用库与空 Redis DB。
- 升级失败不得转入 reset-beta.sh。重置是独立破坏性操作，须得到针对目标环境的明确授权。
- 不改写已交付 SQL、生产种子或迁移清单。部署变更提交前，针对已审核基线运行 tools/check_release_version.py 及受影响的升级/重置回归。
- 测试使用隔离数据库和临时签名密钥。不得添加生产授权绕过，或提交签发私钥、客户授权和私有运行数据。
- 公开文档聚焦安装、使用、开发与维护。内部交付记录和正式签发工具须存放在仓库外，并从源码包中排除。
