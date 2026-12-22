# 支持与兼容范围

**简体中文** | [English](SUPPORT.en.md)

问题反馈和功能建议请通过 [GitHub Issues](https://github.com/woody-diadi/bustoken/issues) 提交，并附版本、运行环境、复现步骤及脱敏错误信息。安全问题见 [SECURITY.md](SECURITY.md)。

| 项目 | 当前范围 |
| --- | --- |
| 应用版本 | 1.12.10；以 `pyproject.toml` 为准 |
| 后端 | Python 3.12+ / FastAPI，固定依赖锁 |
| 前端 | Vue 3；Node.js 24 构建 |
| 数据库与缓存 | MySQL 8.0+、Redis |
| 原生部署 | Ubuntu 24.04，五角色独立进程 |
| 编译发行 | Ubuntu 24.04 / x86_64 / CPython 3.12 |
| 正常升级 | 已核验的 1.12.10+ 五角色安装，保留数据与配置 |

容量、浏览器、外部 SSO/OA/模型供应商、备份恢复和高可用方案需按实际环境验证。社区问题按维护者能力处理；商业服务、报价和 SLA 需单独约定。

软件许可见 [LICENSE](LICENSE)，运行时人数、组件和离线授权文件见[授权指南](ai-quota-platform-fastapi/docs/operations/licensing-lifecycle.md)。

授权咨询请填写[私密申请表](https://bustoken-license-requests-woody.bloomy-rat-8008.chatgpt.site/?lang=zh)，由维护方通过邮箱跟进。如果表单无法访问，请[仅请求私密联系渠道](https://github.com/woody-diadi/bustoken/issues/new?template=contact.yml)。请勿公开个人邮箱、部署标识、授权文件或业务数据。
