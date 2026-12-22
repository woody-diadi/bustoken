# 存活、就绪与 Poller 健康检查

**简体中文** | [English](../en/health-checks.md)

## 当前 1.12.10 五角色检查

管理、网关、审计HTTP服务分别检查自己的 `/health/live` 与 `/health/ready`。后台分别执行 `python -m app.poller --health` 与 `python -m app.audit_consumer --health`；HTTP健康不能替代17类业务任务、4类审计任务的真实执行与积压收敛。启动宽限也不是执行成功。

就绪响应增加每个生产者的审计录制观察。仅审计降级或保存全失败不因该字段拒绝网关接流，须独立触发warning/critical；MySQL/Redis等既有准入依赖仍按原规则决定503。采集每个实例，不能只访问负载均衡地址。DB不可用时管理员状态接口也可能不可用，使用每实例探针与[独立预警工具](audit-recording-alerts.md)。恢复database不证明历史gap补齐；另核对审计源/spool、正常结算及business-outbox积压。详见[结算与恢复 / Settlement and recovery](settlement-recovery.md)。


当前工程基线、统一发布检查和部署待验收项见[维护指南](../../../SUPPORT.md)；本文保留对应操作步骤。

<!-- 业务容量豁免复用同一探针判定，资源数据通过私有日志查看。 -->
完整请求容量保护也复用这两个 GET/HEAD 精确路径，不另设健康白名单。资源、连接池及积压信息见[资源容量与恢复规程](resource-capacity.md)；业务满额本身不影响 liveness，readiness 仍如实报告依赖是否可用。

## 1. 检查各自负责什么

| 检查 | 成功条件 | 失败响应 / 处理 |
| --- | --- | --- |
| GET / HEAD `/health/live` | API 进程能够处理请求；不查询外部依赖 | 无响应或请求失败时，由部署平台按连续失败阈值决定重启 |
| GET / HEAD `/health/ready` | API 完成配置与结构启动校验，并且应用连接池可执行 MySQL `SELECT 1`、Redis 可 PING | HTTP 503，停止向该 API 实例分配新流量；依赖恢复后重新接流 |
| `python -m app.poller --health` | 所选后台任务的共享记录满足租约、成功时效与失败次数规则 | 非零退出码告警；由运维定位任务或依赖，不能据此重启全部 API |

`/health/live` 与 `/health/ready` 固定在根路径。仅这两个已注册路径的 GET/HEAD 豁免业务限流和应用 HTTPS 重定向，不需要登录。相邻路径、其他方法继续受原规则约束。HEAD 返回相同状态码和头，不返回正文。健康响应带 `Cache-Control: no-store`；503 另带 `Retry-After: 2`。

用户 RPM/并发限制启用时，Redis 不可用返回 503 / USER_LIMIT_BACKEND_UNAVAILABLE，不降级到进程内计数；通用 IP 防滥用仍保留本地保护。网关并发槽位也依赖 Redis，因此 Redis 不可用时 API 不能报告就绪。API 就绪不验证供应商连通性、每个企业的业务配置或后台积压；首次业务调用仍须按部署文档验收。

## 2. HTTP 使用与响应

直接访问后端内部监听地址，避免前端 SPA 回退页返回 200 被误当作健康。Vite 默认只转发 `/api` 与 `/v1`，不转发根路径探针。

```bash
curl --fail --max-time 3 http://127.0.0.1:8000/health/live
curl --fail --max-time 3 http://127.0.0.1:8000/health/ready
```

就绪成功为 HTTP 200：

```json
{
  "code": 200,
  "message": "ready",
  "data": {
    "status": "ready",
    "version": "1.12.1",
    "database": "connected",
    "redis": "connected"
  }
}
```

依赖失败为 HTTP 503，`data.status` 为 `not_ready`，依赖字段为 `connected`、`error` 或 `timeout`。启动未完成和关闭期间分别为 `starting`、`stopping`，依赖为 `not_checked`。存活响应的 `data` 只有 `status: alive` 与 `version`。公共响应不包含数据库地址、密码、异常堆栈或后台任务明细。监控应检查 HTTP 状态码。

每个 API 实例最多共享一轮检查；两个依赖并行执行，各自默认超时 1 秒，获取数据库连接也计入预算。结果默认缓存 2 秒，请求断开不会取消其他请求共享的检查，应用关闭会取消尚未完成的检查。异步连接清理和事件循环调度可能增加少量耗时，外部探针超时应留余量。Redis 公共客户端原有的重连退避也可能延后重新就绪，默认约 5 秒。

## 3. Poller 只读检查

在后端目录、正确的部署环境中执行：

```bash
python -m app.poller --health
python -m app.poller --health --jobs gateway-recovery,audit-outbox
python -m app.poller --status
```

`--health` 输出 JSON 并返回退出码；`--status` 保留完整诊断用途；`--check` 用于配置和结构启动校验。这三种模式互斥。健康模式不启动任务、不续租、不执行业务 pass、不写任务表，也不重复全量启动结构扫描；数据库访问默认限制在 5 秒内。进程导入、配置与连接清理另需时间，外部命令执行超时必须更长。

| 退出码 | JSON status | 含义 |
| --- | --- | --- |
| 0 | healthy | 预期任务均有足够新鲜的成功记录，租约或下次运行时间有效 |
| 0 | degraded | 处于有限首次运行宽限，或近期成功之后的少量重试；检查仍未达到失败阈值 |
| 0 | disabled | 当前配置没有启用任务；不代表任何后台任务正在运行 |
| 1 | unhealthy | 任务异常、成功过旧、读取超时、配置或数据库访问失败 |
| 2 | 无健康 JSON 保证 | CLI 参数错误，例如互斥模式或无时区的启动时间 |

健康结果只汇总 `enabled_here` 的任务。`--jobs` / `POLLER_ENABLED_JOBS` 定义预期集合，`POLLER_DISABLED_JOBS` 继续排除任务。副本 owner 无需一致，同名任务由任一副本成功执行即可；这衡量共享任务的进度，不能证明某个指定 Poller 进程仍存活。多分片整体监控应使用所有预期任务的并集与一致的禁用配置，另行监测各进程存活，避免只看某一分片造成遗漏。

判定顺序包括：

- 连续失败达到 3 次即失败；1–2 次失败只有在近期已有成功记录且调度未逾期时才允许 `retrying`。
- 租约过期为 `lease_expired`；下次执行时间超过 `POLLER_LEASE_SECONDS` 的调度余量仍未执行为 `overdue`，默认余量 120 秒。
- 距上次成功超过 `max(任务间隔 × 3, 300 秒)` 为 `success_stale`；即使租约继续续期也不能长期掩盖无进展。
- 首轮正在运行、没有失败记录时，可在首次创建记录后的上述时效预算内报告 `starting`。使用持久化 `created_at`，重新认领不能刷新这一预算。
- 从未运行为 `never_run`；没有有效成功且不满足首轮规则为 `no_success`。损坏或未来进度时间按异常处理。

新部署可显式传入**本次部署固定的 UTC 启动时间**，给尚无记录的任务最多 120 秒宽限：

```bash
# 示例时间必须替换为实际部署启动时刻，并在本次部署的后续检查中保持不变。
python -m app.poller --health --startup-at 2026-09-21T00:00:00Z
```

不要在每次探针执行时生成当前时间，否则永远不会退出宽限。未传 `--startup-at` 时不为 `never_run` 自动开启宽限；记录已经异常时启动宽限也不会覆盖已有失败。未来启动时间被拒绝。长周期任务按各自配置间隔计算时效；执行耗时较长的任务应先测量正常耗时，再明确调整时效预算。

## 4. 配置与监控接入

| 配置项 | 默认 | 允许范围 / 含义 |
| --- | --- | --- |
| HEALTH_CHECK_TIMEOUT_SECONDS | 1 | 大于 0、至多 10 秒；每个 API 依赖检查 |
| HEALTH_CHECK_CACHE_SECONDS | 2 | 0–30 秒；API 实例内缓存，0 禁用缓存 |
| POLLER_HEALTH_TIMEOUT_SECONDS | 5 | 大于 0、至多 30 秒；任务状态查询 |
| POLLER_HEALTH_STARTUP_GRACE_SECONDS | 120 | 0–3600 秒；显式固定启动时间对应的宽限 |
| POLLER_HEALTH_FAILURE_THRESHOLD | 3 | 1–100 次连续失败 |
| POLLER_HEALTH_STALE_INTERVALS | 3 | 1–100 个任务间隔 |
| POLLER_HEALTH_MIN_SUCCESS_AGE_SECONDS | 300 | 1–86400 秒；成功时效预算的最小值 |

示例监控参数：API 每 10 秒检查一次，外部请求超时 3 秒，连续失败 3 次再执行摘流或重启策略。存活检查只绑定 `/health/live`，就绪只绑定 `/health/ready`；应用初始化较慢时由部署平台配置启动等待。Poller 使用独立命令检查与告警，勿将其失败接到 API liveness。

探针优先直连内部 API；如果通过 Nginx 检查，必须将两个根路径精确转发后端，并按实际监控网络限制访问。例如：

```nginx
# 精确匹配，避免进入前端 index.html 回退；不缓存、不改写后端失败码。
location = /health/live {
    proxy_pass http://127.0.0.1:8000;
    proxy_intercept_errors off;
    proxy_cache off;
}
location = /health/ready {
    proxy_pass http://127.0.0.1:8000;
    proxy_intercept_errors off;
    proxy_cache off;
}
```

外围负载均衡、防火墙或代理可能有自己的限流与 HTTP 重定向，需要为监控连接配置一致的规则。代码交付本身不会安装监控、摘流器或自动重启策略。

## 5. 验证范围

自动测试覆盖实际路由与中间件、GET/HEAD、业务限流耗尽、启动失败/关闭、超时、请求合并与取消、共享任务 owner、禁用任务、长周期、首次运行、过期租约、连续失败和成功停滞。隔离真实 MySQL/Redis 验证连接池耗尽、Redis 停止及恢复；任务健康读取前后比较整个临时库的结构与数据，确认没有写入。没有连接生产数据库或部署监控。
