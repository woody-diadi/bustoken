# 企业余额与额度查询

**简体中文** | [English](enterprise-quota-queries.en.md)

当前公开基线：**1.12.10**。

## 1. 当前行为

| 项目 | 当前行为 |
| --- | --- |
| 供应商账号 | 保留原有表格、搜索、筛选、分页；供应商分组可收起和展开 |
| 额度入口 | 点击账号额度区域打开右侧详情抽屉；列表不再逐窗口展示本平台请求数、Token 和金额 |
| 上游数据 | 映射到什么就展示什么；不根据百分比反推额度，不用 limit-used 生成剩余，不推算窗口起点或重置时间 |
| 缺失值 | 显示“未返回”；0、false、小于 1 的百分比和余额的小数精度保留 |
| 本平台统计 | 独立查询最近 5h、今日、本周，与上游五小时/周/月窗口分开 |
| OpenCode Go | 删除专用插件路由、绑定按钮和插件组件，使用账号通用 API Key 与统一查询运行时 |
| 内置模板 | 公开完整定义，只能查看；新增企业配置时可复制为企业自己的可编辑副本 |
| 生效范围 | 只有企业配置可绑定、测试和执行；旧 system 配置仅作禁用归档 |
| 配置删除 | 未引用时允许删除；被账号引用时返回冲突，需先解除绑定，数据库外键同时保护并发绑定 |

账号列表仍按页加载。打开单个账号抽屉后才读取其额度详情和调用汇总，不为每一行分别发起统计请求。窄屏抽屉可在屏内滚动；账号表格沿用原有宽表布局。

## 2. 配置和绑定流程

1. 进入“供给与账号池 → 余额与额度查询”，选择企业。内置模板页可查看 OpenCode Go usage 和 DeepSeek 余额的完整定义。
2. 在“企业配置”新增配置，选择本企业供应商。可复制内置模板，或填写自己的请求、资源模式、字段映射和轮询策略；保存后修改只影响该企业副本。
3. 主动查询支持配置 GET/POST、URL、鉴权方式和请求头。当前表单未增加任意请求体编辑能力；完整 JSON 仍受后端允许字段及网络安全校验约束。
4. 在账号上配置 API Key 并绑定同企业、同供应商、资源模式匹配的查询配置。凭据仍加密存放于账号，不写进公开模板或响应样例。
5. 对主动查询配置选择合适的账号进行“测试”，可选择测试成功后启用。请求或映射发生实质修改后需重新测试、启用。所有配置统一使用公共 HTTP 查询；不再提供响应头采集或混合模式。
6. 点击账号额度区域，检查上游原值、观测时间、查询失败提示及本平台统计；主动查询配置启用后可手动查额度。

每个企业供应商可选择一个默认查询配置，用于新建账号时预填。切换默认配置不批量改绑已有账号；并发切换会在供应商锁内完成，避免两个配置同时成为默认。启用、默认和验证状态是独立概念。

企业配置提供新增、编辑、测试、启停、默认选择、查看完整定义及删除操作。删除前先在引用账号上解除绑定或改绑；不会级联删除账号、凭据、请求、用量或成本历史。

## 3. 公共字段映射

正式查询与样例解析预览共用 `compile_mappings` / `extract_response_fields`。预览仅解析提交的 JSON 样例，不访问供应商，不读取账号密钥，也不会将配置标为已验证。

每项映射都使用对象，`path` 必填，`label`、`type`、`unit` 可选。仅传 JSONPath 字符串会被拒绝。类型包括 `raw`、`number`、`text`、`time`、`boolean`；可选上游标准字段，也可以增加 `field_` 前缀的自定义标量字段。数组或对象不能作为标量直接展示；不支持在映射中执行代码或算式。

```json
{
  "five_hour.percent": {
    "path": "$.usage.rolling.percent",
    "label": "已用百分比",
    "type": "number",
    "unit": "%"
  },
  "five_hour.reset_at": {
    "path": "$.usage.rolling.resetsAt",
    "label": "上游重置时间",
    "type": "time"
  },
  "five_hour.field_requests": {
    "path": "$.usage.rolling.requests",
    "label": "上游返回请求数",
    "type": "number",
    "unit": "次"
  }
}
```

上例的 requests 仅说明自定义识别能力，不承诺 OpenCode Go 当前会返回该字段；未返回时就显示“未返回”。标准资源标识包括 `five_hour`、`weekly`、`monthly` 和 `balance:CNY` / `balance:USD`。配置合法性、支持的 JSONPath 语法、类型及大小限制由后端验证。

新快照在 `attributes` 中携带 `data_origin=upstream`、`reported_*` 原值及标签/单位元数据。内部调度仍可使用显式百分比的标准化比例和状态；界面不据此补造剩余额度。重置倒计时只格式化实际上游 reset，不预测下一周期。成功响应缺少原有资源时清除旧字段；网络失败保留最近一次观测并显示失败状态，避免旧值冒充新响应。

## 4. 本平台调用统计口径

| 时段 | 范围 |
| --- | --- |
| 最近 5h | 当前时刻往前滚动五小时 |
| 今日 | Asia/Shanghai 当日 00:00 至当前时刻 |
| 本周 | Asia/Shanghai 本周一 00:00 至当前时刻 |

SQL 使用 UTC 半开区间 `[start, end)`，统计同企业、同账号实际开始派发的 `ProviderAttempt`。已派发的重试分别计次；只准备但未派发的尝试不计入。Token 和金额读取有效的 `UsageRecord`，排除已冲正事实，替换事实按原派发时间归属。

金额读取请求冻结的原生货币估值，按币种分别展示；不将 REQUEST、CREDITS 或 QUOTA-EQ 当作法币，不把该金额等同于正式账单或订阅固定成本分摊。尚无有效用量/估值时通过 `incomplete` 提示统计未完整。

## 5. API 与源码入口

所有下列管理端点使用现有认证、角色及企业范围校验：

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/v1/provider-quota-source-presets` | 只读内置完整模板 |
| GET / POST | `/api/v1/provider-quota-sources` | 企业配置列表 / 新增 |
| PATCH / DELETE | `/api/v1/provider-quota-sources/{source_id}` | 修改 / 删除，引用冲突返回 409 |
| POST | `/api/v1/provider-quota-sources/{source_id}/test` | 用指定账号测试保存的配置，可测试后启用 |
| POST | `/api/v1/provider-quota-sources/preview` | 用公共提取方法解析 JSON 样例 |
| PUT | `/api/v1/provider-accounts/{account_id}/quota-source` | 账号绑定或解除绑定 |
| GET | `/api/v1/provider-accounts/{account_id}/quota-detail` | 上游详情、来源及采集状态 |
| GET | `/api/v1/provider-accounts/{account_id}/usage-summary` | 本平台三个时段统计 |

旧 `provider_plugins` 路由与实现已删除，调用方应按[当前 OpenAPI](../openapi/quota_eq_backend_openapi.json)更新。核心代码为 [source.py](../../app/domains/supply/quota_runtime/source.py)、[worker.py](../../app/domains/supply/quota_runtime/worker.py)、[API](../../app/domains/supply/api.py)、[调用汇总](../../app/domains/supply/account_window_usage.py) 和 [前端查询管理](../../frontend/src/components/supply/QuotaSourceManager.vue)。

## 6. 安装与兼容

新库使用[当前完整结构](../sql/full/initial_schema.sql)和[正式种子](../sql/seed/seed_data_full.sql)，不重放公开前的增量脚本。正常升级要求已核验的 1.12.10+ 五角色基线，保留账号、凭据与账务历史，见[支持指南](../../../SUPPORT.md)和[SQL 初始化](../sql/README.md)。

OpenCode Go 是上游订阅产品，与独立 Go 项目无关。新增额度来源统一扩展公共 HTTP 组件；QUOTA-EQ 可用余额和上游明确返回的剩余额度仍展示。历史观测保留原来源标识，不恢复已退役的采集器。
