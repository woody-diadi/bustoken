# 审计独立预警与恢复（当前 1.12.10）

**简体中文** | [English](../en/operations/audit-recording-alerts.md)

代码入口 `python -m tools.audit_recording_alerts` 不加载应用环境、业务数据库或租户通知策略。它读取明确配置的每个网关/API实例 `/health/ready`，即使HTTP 503仍读取其中独立内存审计状态，再向运维现有通用webhook接收器投递。无需新增第三方依赖。默认只观察并持久排队，只有显式 `--send` 才发送；历史候选仅用回环HTTP接收器测试，没有配置或联系真实收件人。

现有 `enterprise-alerting` 绑定企业策略、企业收件人和数据库事务，不能作为数据库宕机时的平台预警出口，也不能把全局服务状态发送给租户。本适配器是独立运维出口；现有日志采集/基础设施监控可继续订阅结构化事件。目标环境部署、凭据、网络可达性和最终收件验收仍待完成，代码和本地测试不代表已经上线或已通知值班人员。

## 配置和启动

每个目标直接指向一个实际实例，不能用负载均衡地址代替全实例覆盖。探针属于受限运维网络，不因采集而开放到公网。HTTPS使用系统CA校验；只允许回环地址使用HTTP，拒绝重定向和URL内用户名/密码，不继承HTTP代理环境。webhook完整URL从指定环境变量读取，不写入状态、通知或日志。

私有JSON示例（文件0600、属主为专用监控账号）：

```json
{
  "targets": [
    {"name": "gateway-a", "url": "https://gateway-a.ops.example/health/ready"},
    {"name": "gateway-b", "url": "https://gateway-b.ops.example/health/ready"}
  ],
  "reminder_seconds": 300,
  "webhook_url_env": "BUSTOKEN_AUDIT_ALERT_WEBHOOK"
}
```

先在持久卷准备私有状态父目录；工具仅创建末级目录，已有权限不自动放宽。以下路径是待运维核实的示例，不是本次已部署路径：

```text
python -m tools.audit_recording_alerts --config /etc/bustoken-ops/audit-alerts.json --state-directory /var/lib/bustoken-ops/audit-alerts --once
python -m tools.audit_recording_alerts --config /etc/bustoken-ops/audit-alerts.json --state-directory /var/lib/bustoken-ops/audit-alerts --interval 15 --send
```

第二行仅在通道和收件已授权后运行。生产可放入现有systemd监督：固定仓库WorkingDirectory和venv Python，专用运行账号，`EnvironmentFile=/etc/bustoken-ops/private-webhook.env`，`Restart=on-failure`、`RestartSec=30`、`UMask=0077`，持久目录须在该账号权限内。环境文件不属于公开部署配置备份。避免把同一状态目录给多个适配器；进程间flock拒绝并行写入。最好放在不同于业务库的故障域，并由既有主机监控监督进程退出/日志；适配器自己崩溃不能通过自己保证发送报警。

## 通知和事故语义

- `unavailable`、探针不可读、任何新增长的gaps计数均为critical。即使两次采集间业务已经恢复为spool或database，只要观察到gap增量仍发critical；首次看到新实例已有gap也不忽略。spool为warning；unknown不能解释为健康。
- payload仅包含配置的目标名、服务实例标识、状态、允许名单聚合计数、适配器观察起止和持续秒数。没有租户、请求、trace、last_gap、正文或凭据。`started_at`是适配器首次观察本事故的时间，不假冒全部历史故障起点。源进程日志/probe另提供`incident_since`和`duration_seconds`。
- 条件变化先排opened；持续同条件默认300秒提醒。同一目标同一条件至少间隔60秒，严重升级有独立额度。源进程也按状态分别限频，抖动不会逐请求打印。所有事件计数仍增加，内存状态及检查点仍跟随转换。只有当前database且没有本次新gap才排recovered；spool恢复不能冒称数据库恢复。
- 同一目标严格按队列顺序、每轮最多一次HTTP尝试。未被接收的严重事件不会被后来的恢复覆盖。通知在POST前以稳定event_id和完整payload fsync到私有检查点；接收器必须按event_id去重。进程在POST成功后、确认写盘前退出会重投同一身份，属于至少一次投递。
- 仅HTTP 2xx记`audit.alert.receiver_accepted`并移出待办；不称人已读、短信已到达或邮件送达。接收器仍需负责其下游通知与收件证据。失败日志只写异常类型，30秒指数退避至3600秒封顶，持续重试而不因尝试次数删除事故；每次HTTP socket操作超时5秒。适配器独立进程，不阻塞模型请求。
- 队列最多256条、最多64个配置目标、检查点最多1MiB；同目标已有待发reminder会合并。队列满时保留旧消息，记录`audit.alert.queue_full`和累计overflow_count，不推进被拒状态；后续有空间重新观察。瞬时状态可能在期间消失，不能承诺无限故障史或零通知缺口。状态保存失败/损坏时保留现场并以退出码2停机，不能无持久身份继续发送。`--once --send`仍有待办时退出1；观察模式退出0不代表已通知。

## 恢复操作

1. 收到unavailable/gap后，保留网关继续服务规则，检查审计DB、共享spool挂载/属主权限、空间和inode。不要启动时清空目录、删除未确认源或放宽父目录权限“修复”。修复依赖后让同版本消费者重放。
2. 在管理员录制状态页核对实例观察时间、DB待消费数/最老年龄和spool容量；页面鉴权依赖DB，数据库全挂时使用每个实例的运维探针、日志和本适配器。恢复database表示新交接恢复，不能单独证明历史积压已排空或历史gap已补齐。
3. 独立核对DB待消费/spool数归零、内容链校验与原始事件身份去重；保留未能恢复的gap范围。累计gaps不因恢复清零，not_confirmed不改写为已记录。输出已发送事实仍以原始HTTP证据为准。
4. webhook故障先恢复接收器/凭据，再沿用原状态目录重启；不得删除待办获得“绿色”。重试同event_id。检查点损坏/磁盘失败时先归档原文件，再从已验证备份恢复；备份以后丢失的增量须明确登记。更换目标或实例时保留旧事故与待发通知，不用清状态掩盖历史。
5. 按既有备份规程保留适配器目录、日志和通道配置；密钥独立保管。可把状态目录纳入该监控主机的`deployment_config`资源根子目录，或独立加密备份。应用主机备份不会自动包含另一台监控主机的文件。没有自动历史删除策略；接收回执日志、队列容量和备份保留期由部署负责人按容量与审计要求配置。

本地证据在 `test/unit/test_audit_recording_alerts.py`：真实回环GET/POST、HTTP503、POST500后稳定身份重试、2xx接收、恢复顺序、默认不发送、持久限频、队列满、敏感数据不出站、跨采样gap升级。另有源monitor事故持续时间与抖动回归。未执行真实通知通道送达或多主机故障演练。

计数代际使用`audit_recording.producer_instance_id`，来自源monitor的随机进程标识；部署可以固定外层BUSTOKEN_INSTANCE_ID，但不能将它当作计数代际。同代际计数下降也产生critical reset证据。适配器分别保存“最新观察计数”和“已持久排队告警水位”，冷却期间的新gap不会因读取下一次健康样本而消失；新代际到来前把旧代际已观察但待限频的gap保留入队。新进程首次严重证据有独立限频额度。最终部署必须使用此版本probe；旧版只提供固定实例名时无法识别恰好相同计数的进程替换。
