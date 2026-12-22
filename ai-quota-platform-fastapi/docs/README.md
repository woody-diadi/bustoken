# bustoken 文档

**简体中文** | [English](en/README.md)

面向自行部署、日常使用和参与开发的用户。当前应用版本 **1.12.10**。

| 中文 | English | 内容 |
| --- | --- | --- |
| [项目说明](项目说明文档.md) | [Overview](en/overview.md) | 功能与业务对象 |
| [用户手册](用户手册.md) | [Manual](en/manual.md) | 从创建企业到首个请求 |
| [部署文档](部署文档.md) | [Deployment](en/deploy.md) | 安装与升级入口 |
| [Linux 部署](operations/linux-deploy.md) | [Linux deployment](en/operations/linux-deploy.md) | 五角色、Nginx 和配置 |
| [正常升级](operations/manual-update.md) | [Updates](en/operations/manual-update.md) | 保留数据的固定目标升级 |
| [开发文档](开发文档.md) | [Development](en/dev.md) | 依赖、代码位置与检查 |
| [架构设计](架构设计文档.md) | [Architecture](en/architecture.md) | 领域与请求生命周期 |
| [数据库设计](数据库设计文档.md) | [Database](en/db.md) | 表、事务与账务 |
| [API 接口](API接口文档.md) | [API](en/api.md) | 认证、模型协议和错误 |
| [安全文档](安全合规文档.md) | [Security](en/security.md) | 身份、秘密、网络和审计 |
| [授权生命周期](operations/licensing-lifecycle.md) | [Licensing](en/operations/licensing-lifecycle.md) | 授权文件预览、导入与恢复 |
| [编译发行](operations/compiled-distribution.md) | [Distribution](en/operations/compiled-distribution.md) | 构建、完整性与源码义务 |
| [发布检查](operations/local-hardening.md) | [Release checks](en/operations/local-hardening.md) | 验证范围和本地环境 |
| [备份与恢复](operations/backup-recovery.md) | [Recovery](en/backup-recovery.md) | 独立备份与隔离恢复 |
| [健康检查](operations/health-checks.md) | [Health checks](en/health-checks.md) | 角色探针与故障定位 |
| [集成验收](operations/integration-acceptance.md) | [Integration](en/operations/integration-acceptance.md) | 外部系统接入验证 |
| [审计预警](operations/audit-recording-alerts.md) | [Audit alerts](en/operations/audit-recording-alerts.md) | 独立监控与事故处理 |
| [结算恢复](operations/settlement-recovery.md) | [Settlement recovery](en/operations/settlement-recovery.md) | 保留已接纳请求责任 |
| [资源预算](operations/resource-capacity.md) | [Capacity](en/resource-capacity.md) | 进程、连接池与受控压测 |

[离线文档网站](website/index.html) · [运行流程图册](flowcharts/README.md) · [认证保护](features/authentication-protection.md) · [SQL 说明](sql/README.md) · [OpenAPI 快照](openapi/quota_eq_backend_openapi.json)

新安装仅在空应用库执行当前 full/seed 并初始化正式管理员。正常升级要求已核验的 1.12.10+ 五角色基线，保留数据、Redis、日志、私有配置及路径。数据重置不是安装、升级或故障恢复的默认步骤。

## 文档构建

```bash
# 在应用目录执行
npm --prefix docs ci --ignore-scripts
node docs/build.mjs
node docs/build.mjs --check
npm --prefix docs/flowcharts ci --ignore-scripts
node docs/flowcharts/render.mjs
node docs/flowcharts/render.mjs --check
```

网页和 SVG 从 Markdown、契约及固定依赖生成，勿手改生成物。文档检查不代替业务测试或实际部署验收。
