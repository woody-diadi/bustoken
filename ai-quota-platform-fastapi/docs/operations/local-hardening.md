# 发布检查

**简体中文** | [English](../en/operations/local-hardening.md)

发布前使用当前源码、固定依赖和专用测试服务验证候选。测试结果只代表实际运行的提交与环境。

## 开发检查

在应用目录安装带哈希的开发依赖；在 `frontend`、`docs` 和 `docs/flowcharts` 使用各自的 `npm ci --ignore-scripts`。

```bash
python -m pip install --require-hashes -r requirements-dev.txt
python -m pip check
python tools/check_release_version.py --base-ref <已审核提交>
python tools/quota_eq_be00_inventory.py check
python tools/render_schema.py --check
python tools/validate_seed_sql.py
python tools/release_check.py
```

`quota_eq_be00_inventory.py check` 是默认命令，校验当前接口、导航、表结构、种子引用和已审核的历史设计记录。只有追溯重构前的差异时才使用 `compare-baseline`。历史对比发现差异时会返回 1。发布时以当前校验为准。

完整检查需要位于 PATH 的原生 `mysqld`、`mysql`、`redis-server` 和 Playwright Chromium。只使用专用测试服务；部分测试会创建并删除自有临时数据库或键空间。`--quick` 省略完整后端回归，`--require-clean` 要求已提交候选，均不代表目标环境部署完成。

## 持续集成

[GitHub Actions](../../../.github/workflows/ci.yml) 仅在维护者手动启动 `bustoken checks` 时运行固定依赖、Python 静态检查、SQL/种子、版本、授权回归、前端 smoke 和构建、文档一致性检查。工作流没有业务环境密钥，不执行生产部署或私钥签发。

正式发布仍需完成本地发布检查、真实外部系统接入和生产环境验收。二进制发行还需按[编译指南](compiled-distribution.md)验证实际扩展的导入路径、授权行为及仅生产依赖环境。

## 授权功能

授权测试使用即时生成的临时密钥和隔离 SQLite/MySQL，验证签名与篡改、部署匹配、人数与逐组件准入、原子导入、修订高水位、有效期与到期后恢复。测试不读取正式私钥，不通过生产放行开关跳过验证。

发行包中的四个授权核心可编译为 Cython 扩展；对应可修改源码仍按 AGPL 提供。完整性摘要需要从受信任渠道取得，普通校验和不是发行者签名。

## 依赖与公开材料

```bash
python tools/audit_dependencies.py
python tools/audit_source.py --history
python tools/audit_source.py --export dist/bustoken-source.zip
```

依赖审计结果绑定锁摘要和查询日期；失败或未完成查询不能记为零漏洞。源码工具检查当前可见工作区和本地可达历史对象，只输出脱敏统计，不能判断凭据是否有效或证明所有材料权属。

公开源码包排除 Git 历史、运行数据、内部归档和正式签发工具。旧仓库的分支、PR、历史对象不会因当前文件删除而消失，发布新快照前需独立核对托管平台上的公开范围。私钥、客户授权、`.env` 和原始诊断日志留在仓库外。
