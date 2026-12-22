# 参与贡献

**简体中文** | [English](CONTRIBUTING.en.md)

欢迎通过 Issue 反馈可复现的问题，或通过 Pull Request 提交改进。安全问题请使用 [安全报告流程](SECURITY.md)。

参与项目交流时请遵守[社区行为准则](CODE_OF_CONDUCT.md)。

## 开发流程

1. 从当前主分支创建工作分支，先阅读[开发指南](ai-quota-platform-fastapi/docs/开发文档.md)。
2. 说明问题、触发条件、修改后的行为和验证范围；保持改动聚焦。
3. Python 使用 3.12+ 和带哈希的固定依赖锁，前端及文档工作区使用 `npm ci`。
4. 按影响范围运行静态检查、业务测试和构建。使用合成数据，不连接业务服务运行测试。
5. 修改接口、SQL 或行为时同步更新中英文文档、生成物与相应契约。

## 提交隐私

提交前用 `git var GIT_AUTHOR_IDENT` 和 `git var GIT_COMMITTER_IDENT` 核对公开署名。可在当前仓库设置 GitHub 用户名和 GitHub 邮箱设置页提供的 `noreply` 邮箱。提交说明中的共同作者信息也会公开。

## 维护约定

- `pyproject.toml` 是应用版本权威，后续发布使用 `1.12.X` 系列。
- 当前支持 management、gateway、audit、audit-consumer 和 Poller 五角色。
- 正常升级保留数据库、Redis 运行态、日志、私有配置、原路径和待结算责任；仅支持已核验的 1.12.10+ 五角色基线。空库新装与数据重置分别操作。
- 已交付 SQL、生产种子与迁移清单不可原地改写。新增迁移按明确前进区间登记，提交前运行 `python tools/check_release_version.py --base-ref <已审核提交>`。
- 授权回归使用临时生成的测试密钥，不加入生产放行开关，不依赖正式签发工具或私钥。
- 不提交 `.env`、私钥、客户授权文件、上传、备份、原始运行日志或真实用户资料。
- 默认在本地验证。维护者可手动启动 GitHub Actions 运行静态、构建和授权检查。完整流程见[发布指南](ai-quota-platform-fastapi/docs/operations/local-hardening.md)。

## 贡献许可

除非文件另有明确声明，贡献按 [AGPL-3.0-only](LICENSE) 提供。提交者须有权贡献相关材料并保留第三方版权、许可及来源。本项目不要求版权转让，不通过贡献条款授予额外商业许可。
