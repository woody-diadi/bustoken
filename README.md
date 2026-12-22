# bustoken

**简体中文** | [English](README.en.md)

企业 AI 网关与额度管理平台。使用 Python / FastAPI 和 Vue 3，统一接入模型供应商，管理企业与成员、API Key、模型路由、内部额度、用量审计和实际成本。

[快速开始](QUICKSTART.md) · [文档中心](ai-quota-platform-fastapi/docs/README.md) · [参与贡献](CONTRIBUTING.md) · [行为准则](CODE_OF_CONDUCT.md) · [安全报告](SECURITY.md)

## 功能

- 多企业与部门管理、角色权限、可选双重认证、登录保护和会话撤销。
- 支持 OpenAI Chat、Responses 与 Anthropic Messages 协议及 SSE 流式调用。
- 供应商账号、企业模型集合、明确来源的路由与按量价格配置。
- 内部 QUOTA-EQ 额度、供应商余额和实际货币成本分别核算。
- [项目额度与员工 Key](ai-quota-platform-fastapi/docs/用户手册.md)支持项目启动、按部门分配、员工申请和部门补额。
- 请求审计、持久结算任务、后台补偿、备份和恢复工具。
- 离线签名授权、人数和组件状态检查、授权预览及完整文件导入。

## 运行环境

当前版本为 **1.12.10**，版本权威位于 `ai-quota-platform-fastapi/pyproject.toml`。
需要 Python 3.12+、Node.js 24、MySQL 8.0+ 和 Redis；原生部署目标为 Ubuntu 24.04。
management、gateway、audit、audit-consumer 和 Poller 五个角色分别运行。

从[快速开始](QUICKSTART.md)配置开发环境，生产安装及保留数据的升级见[部署指南](ai-quota-platform-fastapi/docs/部署文档.md)。

## 仓库结构

| 路径 | 内容 |
| --- | --- |
| `ai-quota-platform-fastapi/app/` | 后端领域、HTTP 服务与后台进程 |
| `ai-quota-platform-fastapi/frontend/` | Vue 管理界面 |
| `ai-quota-platform-fastapi/test/` | 单元测试与隔离集成测试 |
| `ai-quota-platform-fastapi/docs/` | 中英文指南、当前初始化 SQL、OpenAPI 和离线文档 |
| `ai-quota-platform-fastapi/tools/` | 开发、验证、部署与发行工具 |
| `deploy.sh` | 空库安装、当前基线核验与正常升级入口 |

## 授权申请

源码已包含社区版验签公钥和策略，可离线验证。使用社区版无需提交申请。表单无法访问时请参阅[支持说明](SUPPORT.md)。

试用、续期或增加人数和组件，请填写[私密授权申请表](https://bustoken-license-requests-woody.bloomy-rat-8008.chatgpt.site/)，留下联系邮箱和需求，维护方会通过邮箱联系你。申请内容不会发布为 GitHub Issue。

请勿提交密码、签发私钥、授权文件或业务敏感资料。部署绑定核对与交付在后续受限渠道进行；提交表单不等于自动获得授权。源码使用遵循下方 AGPL，运行时授权与服务另行确认。

## 许可证与软件授权

本项目按 **GNU AGPL v3 only** 发布，见 [LICENSE](LICENSE) 和 [NOTICE](NOTICE)。允许依照许可证使用、研究、修改和再分发；通过网络提供修改版本时应履行对应源码提供义务。第三方组件保留各自许可证，见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

软件许可证和运行时授权文件分别管理。发行版默认社区策略为同部署 5 个计入授权人数的账号，启用且未删除的账号合计抵扣一个有效系统管理员；商业文件声明人数、组件和有效期。详见[授权生命周期](ai-quota-platform-fastapi/docs/operations/licensing-lifecycle.md)。这些产品配置不缩减 AGPL 已授予的权利。

客户端验签源码可修改，发行包可将授权核心编译为扩展。编译及混淆不能保证算法保密或阻止持有源码的人修改程序。正式签发工具、私钥、客户授权文件及业务配置不属于公开仓库；公开验签公钥不具备签发能力。

## Go 版本展望

面向更大规模部署与更高并发需求，项目正在推进 Go 语言版本，欢迎关注后续进展。具体功能、兼容性与容量表现以正式发布说明和实测结果为准。当前版本的部署规划可参考[资源预算与容量验证](ai-quota-platform-fastapi/docs/operations/resource-capacity.md)。
