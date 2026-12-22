# 资源预算与容量验证

**简体中文** | [English](../en/resource-capacity.md)

management、gateway、audit、audit-consumer 和 Poller 分别配置进程、连接池和日志。配置权威为 [config.py](../../app/core/config.py)，公开默认值见 [.env.example](../../.env.example)。

## 连接预算

每个 HTTP worker 拥有自己的进程内资源。MySQL 总连接预算应汇总各角色 worker 的主池、overflow、网关审计预留、授权准入池及后台进程，再留出运维余量。授权检查使用独立的受限连接预算，不能因业务主池耗尽而等待自身已占用的连接。

Redis、上游 HTTP、内容安全 HTTP 连接池和输入准备队列同样按进程计算。默认输入准备并发 8、等待 32、排队最多 15 秒；它们不代表全站限额或完整流的最大数量。

## 测量方法

在隔离测试环境固定硬件、worker 数、配置、数据集、模型协议、响应时长和输出量。分别报告 JSON/SSE、成功率、拒绝率、延迟、CPU、内存、文件描述符、连接数及 pending/unknown 结算责任。

先验证小流量的账务闭环，再逐步增加并发。记录达到瓶颈的具体资源，避免仅凭用户数或单个吞吐数字推断容量。真实供应商、网络与持久存储会改变结果。

## 部署与恢复

按[五角色部署](linux-deploy.md)和[健康检查](health-checks.md)分配进程与预算。负载结束后核对连接释放、队列排空和账务结算，备份恢复另按[恢复指南](backup-recovery.md)验收。项目不承诺固定支持人数或未经验证的高可用能力。
