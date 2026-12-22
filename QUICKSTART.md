# 快速开始

**简体中文** | [English](QUICKSTART.en.md)

需要 Python 3.12+、Node.js 24、MySQL 8.0+ 和 Redis。以下命令从克隆仓库开始。请使用专用开发数据库和 Redis DB。

```bash
git clone https://github.com/woody-diadi/bustoken.git
cd bustoken/ai-quota-platform-fastapi
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements-dev.txt
python -m pip check
python tools/init_dev_env.py
npm --prefix frontend ci --ignore-scripts
```

开发环境只需初始化一次。脚本以独占方式创建 `.env`，生成相互独立的应用密钥、访问令牌密钥、刷新令牌密钥和 API Key 摘要密钥。已有文件会原样保留。请为 `bustoken_dev` 配置专用数据库用户及密码，并指定隔离的 Redis 服务。不要提交配置文件。

源码 ZIP 可以直接用于阅读和本地开发。解压后从应用目录执行创建虚拟环境及后续步骤。`deploy.sh` 和发布检查依赖 Git 元数据，请使用 Git 克隆的工作目录。

按[部署指南](ai-quota-platform-fastapi/docs/operations/linux-deploy.md)配置私有 `.env`、空库 full/seed 和正式管理员引导，再分别启动五个角色。已有安装按[正常升级](ai-quota-platform-fastapi/docs/operations/manual-update.md)操作，不重新导入 full/seed。

完整运行与开发命令见[开发文档](ai-quota-platform-fastapi/docs/开发文档.md)。前端开发服务器从应用目录执行 `npm --prefix frontend run dev`。

## 最小业务流程

1. 管理员建立企业、部门和成员。
2. 配置供应账号、企业模型集合、明确的供给来源与价格，发布路由。
3. 分配额度并领取平台 API Key，发起一条可控模型请求。
4. 核对审计、用量与额度流水，撤销 Key 并确认新请求被拒绝。

社区策略随应用提供，不需要签发私钥。导入已有商业文件见[授权指南](ai-quota-platform-fastapi/docs/operations/licensing-lifecycle.md)。

## 本地验证

```bash
# 在应用目录执行；授权测试使用临时测试密钥和隔离数据。
python -m pytest test/unit/test_licensing_p0.py test/unit/test_licensing_p1.py \
  test/unit/test_licensing_p2.py test/unit/test_licensing_sla.py \
  test/unit/test_licensing_connections.py test/unit/test_compiled_distribution.py -q -o addopts=
npm --prefix frontend run smoke:licensing
npm --prefix frontend run build
```

[发布检查](ai-quota-platform-fastapi/docs/operations/local-hardening.md)描述完整验证及原生 MySQL、Redis 和浏览器前置条件。测试结果只覆盖实际运行的范围，生产环境和外部供应商需另行验收。
