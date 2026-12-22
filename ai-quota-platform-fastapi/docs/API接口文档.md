# Bustoken API 接口文档

**简体中文** | [English](en/api.md)

## 当前契约补充 · 2026-10-31

当前版本：**1.12.10**。下方带日期的发布证据保留历史范围，交付边界以现行源码及[维护指南](../../SUPPORT.md)为准。已绑定 TOTP 的用户通过密码检查后，返回 `data.two_factor_required=true`、`challenge_token`、`expires_in=300`，此时不签发访问/刷新令牌。使用 `POST /api/v1/auth/2fa/verify` 提交 JSON `challenge_token` 和六位 ASCII 数字字符串 `code`，成功兑换一次后才返回 `data.token`、`refresh_token`、`user`。挑战不能用于受保护 API 或刷新会话。

请求校验 422 的 `detail` 项包含 `loc`、`type`、`msg`，不回显 `input`、`ctx`。网关本地错误 `stream_invalid`、`stream_options_invalid` 保留对应协议包装与稳定机器码，消息使用固定本地化文案。

登录保护可能返回 HTTP 429 / `AUTH_LOGIN_THROTTLED`，`Retry-After` 秒数与 `data.retry_after` 一致，应等待后再重试；这与原有每分钟 `COMMON_RATE_LIMITED` 响应不同。见[策略与接口](features/authentication-protection.md)。

## 1. 两类接口

| 类型 | 地址 | 身份 | 响应 |
| --- | --- | --- | --- |
| 管理 API | `/api/v1` | 登录 JWT，少量公开入口例外 | 通常为 code/message/data 包装 |
| 模型网关 | `/v1/chat/completions`、`/v1/responses`、`/v1/messages` | 已领取的平台 Access Key | 对应模型协议 JSON 或 SSE |

开发可通过前端 3000 端口代理访问两类接口，也可直接访问后端 8000。生产使用实际 HTTPS 域名。不要给模型 SDK 配置 `/api/v1`，也不要把官方供应商 Key 或管理 JWT 放入模型客户端。

完整参数类型、必填项和枚举见 [OpenAPI JSON](openapi/quota_eq_backend_openapi.json)。本页目录读取文档清单中 SHA-256 校验过的随代码交付契约；未审核的契约变动会使构建失败。DEBUG 环境的后端 `/docs`、`/redoc` 和 `/openapi.json` 反映实际加载的代码，生产默认关闭。

<!-- R04：公开探针保留包装，但由真实 HTTP 状态表达能否接流。 -->
**运行探针（2026-09-21）**：`GET /health/live` 仅报告进程存活；`GET /health/ready` 检查启动状态、MySQL 和 Redis，成功 200，未就绪 503。两个路径均支持 HEAD，豁免业务限流与应用 HTTPS 重定向，不需要登录。响应结构为 `code/message/data`，状态文本为 `alive`、`ready`、`not_ready`、`starting` 或 `stopping`。Poller 使用独立的 `python -m app.poller --health` 命令。详见[响应示例与健康检查规程](operations/health-checks.md)。

## 2. 管理认证和通用约定

`POST /api/v1/auth/login` 接受 JSON 的 `username`、`password`。从登录响应的 `data` 读取该版本返回的令牌字段，管理请求携带 `Authorization: Bearer <JWT>`。当前基线使用 `token` 作为访问令牌字段；不要仅凭 OpenAPI 的通用认证描述假定为 `access_token`。刷新、登出、当前用户、改密分别使用 `/auth/refresh`、`/auth/logout`、`/auth/profile`、`/auth/change-password`，详细载荷以契约为准。

```json
{
  "username": "YOUR_ENTERPRISE_USERNAME",
  "password": "YOUR_PASSWORD"
}
```

管理接口常见成功响应如下，具体 data 由资源决定：

```json
{
  "code": 200,
  "message": "ok",
  "data": {},
  "request_id": "TRACE_ID_WHEN_PRESENT"
}
```

旧平台响应适配器不保证存在 `request_id`；使用 `X-Trace-ID` 响应头辅助关联。错误可能包含 `data.error_code`、details 和 retryable，代理错误则是协议形状。客户端同时检查 HTTP 状态与业务字段，不以是否存在 data 判断成功。

| 约定 | 用法 |
| --- | --- |
| Accept-Language | 使用 zh-CN 或 en 获取相应语言提示；错误码比文案更适合程序判断 |
| X-Trace-ID | 关联问题定位；与业务 request_id/attempt_id 的含义分别确认 |
| X-Operation-Comment | 某些受审计写操作使用；操作原因和必填备注仍需符合场景规则 |
| Idempotency-Key | 仅在支持的入口使用；同次逻辑请求重试保持标识和载荷一致 |
| 金额/额度 | 遵循 schema，优先使用十进制字符串，明确币种、单位和精度 |
| 日期时间 | 显式时区；账期通常采用 start 包含、end 不包含 |
| 分页 | 各端点的 query 参数以契约为准，不假定所有列表返回相同分页结构 |

后端执行角色、功能和企业/部门/项目范围检查。管理端点出现在 OpenAPI 中不代表对所有已登录用户开放；动态管理资源还受允许资源目录限制。

### 用量缓存观测

### OA 离职通知、重试与额度精度（R06 / R07）

请求须同时包含非空的 `X-Operation-Comment: OA offboarding` 和 `X-OA-Signature`。正文的 `reason` 不能代替备注头。邮箱必填，提供 `employee_no` 时工号与邮箱须指向企业内同一员工，未提供或为空则仅按邮箱匹配。冲突返回 `409 OA_IDENTITY_CONFLICT`，不会停用员工，核实后使用新事件提交。即使返回 200 也要检查 `data.status`，其中 `user_not_found` 表示未停用任何人。

`POST /api/v1/integrations/oa/{config_id}/offboard` 继续验证来源 IP，并使用共享密钥对原始请求字节做 HMAC-SHA256 验签。请求中的 `event_id` 在企业内唯一；同一逻辑事件的重试保持事件编号和解析后的 JSON 内容不变，并对每次实际发送的字节重新签名。

- **200**：处理完成，结果位于 `data`。重复通知须与已保存的事件内容一致，匹配时返回原有结果。
- **409 / OA_OFFBOARD_DRAINING**：员工停用、Key 的 `revoking` 和已完成回收均已提交。未结算请求的预留额度继续保留；`data.retryable=true`，`data.offboard` 包含当前进度，`Retry-After: 5`。按退避策略重发同一事件，直至完成；当前不由 Poller 自动重新执行 OA 事件。
- **409 / OA_EVENT_CONFLICT**：事件编号已绑定不同内容，不能通过修改邮箱或其他字段覆盖原事件；不要把这个冲突当成等待结算。
- 数据库、提交或普通业务错误会回滚本次事务，不会伪装为已保存的等待状态；之前已提交的事件进度仍保留。

事件首次匹配的用户编号会固定，后续邮箱转让不会改变回收对象。所有属于该员工的 active、disabled、revoking 及尚未取消的 pending_claim Key 都参与处理。待领取 Key 回收以签发记录 cancelled 为完成标志；未知用量不会被清零或提前退款。

`keys_disabled` 为该事件累计完成回收/取消的 Key 数，不包含仍在排空的 Key；`detail.pending_keys` 为本轮仍等待结算的数量。精确累计进度保存在 `detail.released_quota_eq`，重复通知不会重复累计。

R07 将日志 `released_quota` 与账本统一为 `DECIMAL(24,12)`。首次成功、等待结算、重复通知及管理查询均返回十进制字符串，例如 `"1.125000000000"`；零为 `"0.000000000000"`，历史未知值仍为 `null`。此字段原为 JSON 数字，调用方须接受字符串；展示保留原文，运算使用十进制库，不转换为二进制浮点数。

最终全量结构已包含 OA 金额精度修正；新库不执行旧增量。存量历史数据的恢复来源、账本核验和 `requires_review` 仍需按归档脚本的原前置条件评估；待核对标记不证明已完成对账。

### 品牌素材与双因素认证二维码

品牌素材上传使用 `multipart/form-data`，字段为 `asset_type`（`logo`、`favicon`、`login_background`）和 `file`。下列路径均使用 `POST`。

- `/api/v1/platform/branding/assets` 用于平台素材。
- `/api/v1/enterprise/branding/assets` 用于当前企业。
- `/api/v1/enterprises/{enterprise_id}/branding/assets` 用于指定企业。

文件的 MIME 类型须与图片内容一致，或使用 `application/octet-stream`。只接收[用户手册](用户手册.md)列出的静态格式。非法、损坏或动画素材返回 `BRAND_ASSET_INVALID`。上传阶段超过请求体或文件上限可能先返回 HTTP 413。返回的文件大小、摘要和类型对应转码后存储的文件。

`POST /api/v1/auth/2fa/setup` 返回的 `data.qr_code` 仍是以 `data:image/png;base64,` 开头的本地 PNG 数据。二维码和 `data.secret` 都包含绑定密钥，应避免写入日志、缓存或第三方服务。

### 审批和投递测试的结果语义

`GET /api/v1/approval/catalog` 返回可提交类型、模板、字段和本人可选的额度来源。`POST /api/v1/approval/requests` 提交员工申请时使用 `employee_quota` 和目录返回的模板。`biz_detail` 包含 `source_quota_account_id`、`amount_quota_eq`。追加额度指定 `access_key_id`，新 Key 则填写 `key_name` 和 `allowed_client_types`。`GET /api/v1/approval/tasks/my` 仅返回本人申请，`/tasks/pending` 按当前审批人范围分页。

部门主通过 `POST /api/v1/approval/requests/{request_id}/funding` 提交原单的 `expected_version`，服务端计算缺口并生成关联补额单。普通部门由财务审批，项目部门由项目主审批。员工无须再次提交。补额完成时员工原单仍为 `pending`，`funding_status` 变为 `approved`。部门主重新读取原单，用最新的 `current_step`、`version` 分别填写 `expected_step`、`expected_version`，再批准原单。

`GET /api/v1/approval/tasks/my` 和 `GET /api/v1/approval/tasks/pending` 均支持 `keyword`、`page`（从 1 开始）和 `per_page`（默认 20，最大 100）。本人申请可另传 `status`。响应中的 `data.data` 为本页记录，`data.total` 为权限和筛选范围内的总数。部门主待办中的 `funding_needed` 给出当前缺口，发起补额时服务端重新计算。

`PUT /api/v1/approval/requests/{request_id}/approve` 和 `/reject` 必须携带整数 `expected_step`、`expected_version` 以及本次操作唯一的 `decision_id`（12 至 96 个字母、数字或 `_.:-`）。驳回时 `comment` 必填。相同操作重试须保持原参数，`data.decision` 返回该次决定的结果。若标识已用于不同内容或步骤、版本已变化，返回 409。`/cancel` 由申请人或系统管理员撤回待审单。企业额度变更和成本版本发布在最后一步执行，失败时审批和业务写入一起回滚。

投递测试的 HTTP 请求成功不等于实际收件成功。读取测试记录中的 `status`、`channel_type` 及失败详情：`running` 尚未完成，`failed` 表示测试失败；`succeeded` 在 SMTP 中表示服务器接受，在 Webhook/IM 中表示接收端接受，在 `in_app` 中仅表示配置检查完成。未知状态不能推断为成功。历史测试通过 `GET /api/v1/delivery-tests` 及 `GET /api/v1/delivery-tests/{test_id}` 查询。

手动测试允许停用的渠道或计划执行实际投递，不改变其启用状态或正式调度时间。目标系统收件、权限、重复事件与故障恢复另按[验收规程](operations/integration-acceptance.md)记录；本轮未执行真实外部联调。

## 3. OpenAI Chat 接口

```http
POST /v1/chat/completions
Authorization: Bearer YOUR_PLATFORM_ACCESS_KEY
Content-Type: application/json
Idempotency-Key: YOUR_UNIQUE_LOGICAL_REQUEST_ID
```

```json
{
  "model": "YOUR_PUBLISHED_MODEL_ALIAS",
  "messages": [{"role": "user", "content": "Reply OK only"}],
  "max_tokens": 16,
  "stream": false
}
```

model 必须可通过已发布别名解析。messages 必须为数组；模型支持的角色、工具和额外参数由相应适配器与上游共同决定。不能因为 URL 兼容就假定实现了完整 OpenAI 产品接口。当前公开代理目录没有 `GET /v1/models`，不要把 SDK 的列模型动作作为唯一连通检查。

OpenAI 兼容客户端设置：Base URL = `https://YOUR_HOST/v1`，API Key = 平台 Key，model = 已发布别名。先使用非流式短请求，完成用量/成本验证后再开启流式或工具场景。

## 4. Responses 和 Anthropic Messages

Responses 使用同样的 Bearer 平台 Key，但请求主体使用 input：

```json
{
  "model": "YOUR_RESPONSES_MODEL_ALIAS",
  "input": "Reply OK only",
  "max_output_tokens": 16,
  "stream": false
}
```

将其 POST 到 `/v1/responses`。账号、供应商和路由都必须支持 `openai_responses`；支持 Chat 不自动意味着支持 Responses。

Anthropic 使用自己的认证头，不能只传 Authorization：

```http
POST /v1/messages
x-api-key: YOUR_PLATFORM_ACCESS_KEY
anthropic-version: 2023-06-01
Content-Type: application/json
```

```json
{
  "model": "YOUR_ANTHROPIC_MODEL_ALIAS",
  "messages": [{"role": "user", "content": "Reply OK only"}],
  "max_tokens": 16,
  "stream": false
}
```

`anthropic-version`、messages 和 max_tokens 是该入口必需条件。版本值还应符合实际上游支持情况。多模态、工具、推理参数及流式事件不能通过跨协议机械复制来保证兼容。

### 商业授权人数准入

三个模型入口在解析路由和预占额度之前，共用当前签名授权人数检查。人数超限时返回 HTTP 403 与稳定错误码 LICENSE_USER_LIMIT_EXCEEDED；到期或无效授权会返回对应 LICENSE_EXPIRED / LICENSE_DOCUMENT_INVALID 等授权错误。错误消息按 Accept-Language 本地化，程序应使用错误码判断。GET /api/v1/licensing/capabilities 的 model.inference 动作返回同一准入结果，不暴露部署人数或上限。该基础动作不要求购买商业组件；商业组件权益仍分别检查。

对已持久化且 payload 相同的幂等请求，网关先返回已有请求状态，不将其当作新的模型调用；改变 payload 仍按现有规则返回幂等冲突。拒绝的新请求不会进入路由或额度预占。已开始的流和已接纳任务不会被门禁中断。

### 共享用户限流故障

启用了用户 RPM 或并发上限时，Redis 缺失、连接失败、超时或 Lua 响应异常返回 **503 / USER_LIMIT_BACKEND_UNAVAILABLE**，附 **Retry-After: 1**。只有明确双零限制保留豁免；正常 RPM 超限仍为 429，并发超限仍为 503。两条准入路径共用错误处理；拒绝后不进入模型派发或额度预占，但此前内容安全审计可能已经提交。失效/过期租约不能续租，既有心跳与恢复流程保留未知用量责任。详见[本地故障规则](operations/local-hardening.md)。

## 5. 流式、重试与错误

供应商的非流式成功响应须声明 `application/json` 或 `application/*+json`，流式成功响应须声明 `text/event-stream`。网关不跟随跳转。响应格式不合规时不会按成功结果转发，仍会保存可核实的用量，证据不足则留待核对。建连、响应头和完整响应体共用本次尝试的总时限，持续收到小块数据不会延长时限。

只有已确认未消费、允许重试且还有可用候选的请求才会切换账号。上游拒绝后若已无可用候选，客户端可以收到经脱敏的原错误和有效的 `Retry-After`。响应中的 `X-Upstream-Request-Id` 是可安全返回的供应商请求标识，平台追踪仍使用 `X-Trace-Id`。

stream=true 使用 SSE，反向代理需禁用响应缓冲并设置适合长请求的超时。HTTP 响应已经开始后，后续断流不一定能变成新的 HTTP 错误状态。客户端应检查终止事件、连接结果和用量，不将半段输出当完整成功。

代理响应使用 `X-Bustoken-Accounting-Version: 1`。上游 `Retry-After` 会在支持的错误路径透传；平台用户限流也可给出重试提示。客户端应退避，不能立即无限重试或通过换 Key 绕过治理限制。

| 类型 | 处理 |
| --- | --- |
| 400 invalid_json / invalid_request_body / model_required | 修复请求体；重试相同无效输入无意义 |
| 401 missing_access_key 或认证失败 | 检查正确协议头、Key 领取/状态、部署 pepper |
| 权限或组织范围拒绝 | 检查调用所有者、企业、部门/项目和 Key 允许协议 |
| 模型、路由、价格不可用 | 检查配置链、生效时间、候选及模拟结果 |
| 限流/额度不足 | 根据原因处理预算、并发、窗口及重试时间 |
| 上游 4xx/5xx、超时、断流 | 保存追踪 ID；核对尝试与未知用量，按幂等约定重试 |

错误精确状态码由分支决定，不将全部供给不可用统一视为 500。正常情况下成功和失败都应有可定位的请求审计；鉴权前失败可能没有业务 usage 记录。

<!-- R02：客户端可识别的输入失败与默认容量。 -->
**请求输入与排队边界（当前 Python）**

每进程输入准备默认 8，模型端点 FIFO 最多 32、等待最多 15 秒；队列等待不占 DB/上游槽位、不读取输入，且不能重置原请求体期限。管理/上传满额立即拒绝。完整请求生命周期的 32 名额是另一层预算，不能把输入 8 与完整请求 32 混为一谈。

模型请求默认最多 16 MiB，普通管理 JSON / OA 回调最多 4 MiB。品牌上传整个表单最多 6 MiB，预览表单最多 5 MiB；单文件仍受素材类型限额及预览 4 MiB 限额约束。以实际字节计量，含 Base64、多字节文字和 multipart 开销；省略 Content-Length 或分块不能绕过。配置项及代理要求见[部署文档](部署文档.md)。

| HTTP / 错误码 | 客户端处理 |
| --- | --- |
| 413 REQUEST_BODY_TOO_LARGE / REQUEST_FILE_TOO_LARGE | 缩小输入或文件；details / data 的 max_bytes 为适用上限 |
| 400 REQUEST_LENGTH_INVALID | 修正长度声明或传输方式，避免重复/冲突的长度头 |
| 400 REQUEST_MULTIPART_INVALID | 检查完整结束边界、单文件、字段数量及字段大小 |
| 415 REQUEST_ENCODING_UNSUPPORTED | 发送未压缩内容；无 Content-Encoding 或 identity |
| 408 REQUEST_BODY_TIMEOUT | 接收总期限已到；检查网络后再发送完整请求 |
| 429 REQUEST_BODY_BUSY | 管理/上传输入名额已满，按 Retry-After 退避重试 |
| 429 REQUEST_INPUT_QUEUE_FULL / REQUEST_INPUT_QUEUE_TIMEOUT | 模型输入队列已满或等待到期，退避后按幂等约定重试 |
| 503 DATABASE_POOL_BUSY / DATABASE_CONNECTION_BUSY | 响应前且未派发上游时的连接资源拒绝；后者包含 MySQL 1040/1203，不能盲目重试已派发请求 |
| 503 REQUEST_CAPACITY_EXCEEDED | 完整请求生命周期名额已满，按 Retry-After 退避重试 |

<!-- R05：容量拒绝发生在输入、审计和计费前，各协议复用已有错误包装。 -->
R05 默认每进程最多 32 个完整请求，普通响应、SSE、断开清理和框架 500 发送都计入，真实容量需按 Linux 实测配置。该 503 在读取输入、持久审计、额度预占和上游调用之前返回，附带 `Retry-After: 1`、`Cache-Control: no-store`。管理接口错误码位于 `data.error_code`，模型协议位于 `error.code`；两者都为 `REQUEST_CAPACITY_EXCEEDED`，模型接口保留 `X-Bustoken-Accounting-Version: 1`。它不是上游已计费失败；客户端仍应按原有幂等约定重试并避免紧密循环。探针精确豁免沿用 R04；过载拒绝仅有私有汇总计数，不生成逐请求审计 ID。详见[容量与恢复规程](operations/resource-capacity.md)。

错误沿用模型协议或管理 API 的响应结构，并按请求语言翻译。内容安全文件预览自己的文件超限仍返回 CONTENT_PREVIEW_FILE_TOO_LARGE；字符限制等原业务错误继续保留。上述接收拒绝发生在上游派发和额度预留之前，不会产生用量扣费。OA HMAC 仍对收到的原始字节计算，不能先重新序列化 JSON 再签名。

## 6. 管理工作流接口索引

| 工作流 | 主要端点 |
| --- | --- |
| 企业与成员 | enterprises、departments、projects、users、roles |
| 全局模型 | canonical-models、canonical-model-billing-profiles、model-aliases |
| 供给 | providers、provider-accounts、account-pools、provider-quota-sources |
| 模型目录 | management/provider-models/sync 与允许的动态 management 资源 |
| 模型与供应商中心 | providers/{provider_id}/configuration-workspace（草稿、预览、应用、回执、就绪检查）；model-provider-center/models/{model_id} |
| 本地推理 | management/local-inference 下的 providers、accounts、network-policies、model-bindings |
| 原生计价 | quota-eq-pricing-rules 及 rates / simulate / publish |
| 路由 | routing/policies、simulations、publications、rollbacks |
| 额度与 Key | quota-accounts、quota-transactions、access-key-issuances、access-keys |
| 实际成本 | provider-accounts/{id}/cost-versions、enterprise-fx-rate-versions、usage-cost-entries |
| 订阅 | subscription-products、subscription-billing-cycles、subscription-cost-periods |
| 对账 | reconciliation-batches、provider-statement-items、reconciliation/batches/{id}/… |
| 追踪与审计 | gateway-requests、provider-attempts、usage、request-audit、audit/logs |

使用 `POST /api/v1/access-key-issuances` 创建授权，按 `allocated_quota_eq` 指定划拨额。`GET /api/v1/access-keys` 查询已创建的 Key。组件目录中的 `edition` 表示组件分级，实际可用性以当前授权校验结果为准。

正式账单总额的程序化操作顺序与 UI 相同：建立批次和正式 statement item → settlement-preview → 按预览确认 settlement-match → apply-cost-adjustments。确认载荷必须引用服务器计划；不要自行伪造价格、哈希或跳过完整账期检查。各步具体字段见对应请求 schema 及前端 [costing.js](../frontend/src/api/costing.js)。

模型与供应商中心的配置、发现和就绪检查以[专题功能文档](features/provider-configuration-workspace.md)为准。当前契约新增或固定了以下工作区接口：

```text
GET       /api/v1/providers/{provider_id}/configuration-workspace
POST      /api/v1/providers/{provider_id}/configuration-workspace/drafts
POST      /api/v1/providers/{provider_id}/configuration-workspace/drafts/{draft_id}/preview
POST      /api/v1/providers/{provider_id}/configuration-workspace/drafts/{draft_id}/apply
GET       /api/v1/providers/{provider_id}/configuration-workspace/operations/{operation_id}
POST      /api/v1/providers/{provider_id}/configuration-workspace/readiness
GET       /api/v1/model-provider-center/models/{model_id}
```

草稿不会直接改变已发布事实；应用回执用于确认共享映射、逐账号价格、同步范围和失败结果。动态管理资源仍需同时满足角色、企业范围和后端服务校验。

2026-09-17 余额与额度查询统一使用企业配置，公开只读模板，新增 `POST /provider-quota-sources/preview`、`GET /provider-accounts/{account_id}/quota-detail` 和 `GET /provider-accounts/{account_id}/usage-summary`（均带 `/api/v1` 前缀）。配置 CRUD、测试和账号绑定保留企业授权；删除引用配置返回 409。旧 `/provider-plugins`、账号 `/plugin/bind` 和 `/plugin/quota` 已删除。完整字段、行为与迁移见[专题说明](features/enterprise-quota-queries.md)。

### 项目启动、部门分配与 Key 发放

项目的 `lifecycle` 与账户余额独立。新建项目和继任项目初始为 `planned`。项目拨款、部门分配和启动分别执行。下面按操作顺序列出管理接口，路径均以 `/api/v1` 开头。

| 操作 | 方法与路径 | 关键输入和结果 |
| --- | --- | --- |
| 新建项目 | `POST /projects` | 提交 `code`、`name` 和本企业有效项目主的 `project_manager_id`，返回项目 `id` |
| 项目拨款 | `POST /projects/{project_id}/quota-allocations` | `amount_quota_eq` 和操作原因。资金来源受项目固定父账户约束 |
| 分配给部门 | `POST /projects/{project_id}/department-allocations` | 项目主在本人项目下提交 `department_id`、`amount_quota_eq` 和操作原因。保存返回的分配记录 `id` |
| 启动项目 | `POST /projects/{project_id}/activate` | 企业主或平台管理员调用，无请求体。平台管理员通过查询参数 `enterprise_id` 指定企业。首次成功记录 `project.activate`，返回 `lifecycle=active` 和 `start_at` |
| 授权与领取 | `POST /access-key-issuances`，再由本人调用 `POST /access-key-issuances/{issuance_id}/claim` | 部门主授权时划拨额度，返回 HTTP 201。员工领取时获取完整 Key |
| 已有 Key 追加额度 | `POST /quota-transactions/allocate` | 部门主使用该 Key 原来的项目部门账户作为 `source_quota_account_id`，Key 额度账户作为 `target_quota_account_id`，提供 `amount_quota_eq` 和操作原因 |
| 结束与关账 | `POST /projects/{project_id}/end`，再调用 `POST /projects/{project_id}/close` | 结束后进入 `closing`。关账请求须提供操作原因。未发生资金活动的空项目可直接关账，完成后为 `completed` |

项目拨款、部门分配、Key 授权、追加额度与关账请求分别使用唯一的 `Idempotency-Key`。重试同一操作时保留原标识和参数。额度值使用十进制字符串。需要操作原因的接口提交该场景已启用的 `operation_reason_code`，并按规则补充 `note`。

以下为部门主调用 `POST /api/v1/access-key-issuances` 的示例请求体。假设项目 20 已启动，分配记录 30 属于该项目及员工 103 所在的部门。请替换为实际 ID。`project_department_allocation_id` 取自分配记录，和部门 ID、额度账户 ID 是三个不同字段。省略 `source_quota_account_id` 时服务端按该分配记录查找来源账户。

```json
{
  "scope_type": "project",
  "project_id": 20,
  "project_department_allocation_id": 30,
  "owner_user_id": 103,
  "name": "project-analysis",
  "allocated_quota_eq": "10",
  "allowed_client_types": ["openai_chat"]
}
```

- 重复启动进行中的项目返回原项目，不改变余额。项目已结束时启动返回 HTTP 409。
- 授权返回 HTTP 403 时，依次核对操作人是否为员工所在部门的现任部门主、项目是否在有效期内且已启动、部门分配是否生效、员工是否仍属于该部门。项目主只向部门分配项目额度。
- 关账前先处理在途请求、未结预留和异常资金记录。系统保留已终止授权的操作人、原因和退款交易号。同一企业内不同项目复用关账操作标识会返回 HTTP 409。

### 大文件导出和用量更正

用量 CSV、审计 CSV/JSON、合规报告以授权范围内过滤后的数据行计数。最多 100,000 条走文件下载。超过 100,000 条时返回 HTTP 202 和 `{"code":202,"data":{"delivery":"email","job_id":"…"}}`，由 Poller 生成 ZIP 并发送到登录账号的绑定邮箱。`GET /api/v1/export-jobs/{job_id}` 仅供申请人查询。`queued`、`generating`、`sending` 表示处理中，`accepted` 表示 SMTP 已接受，`unconfirmed` 需核对收件情况，`failed` 需检查权限、邮箱和通道后重新发起。系统管理员的大导出必须指定企业。文件大小、并发和处理超时限制仍生效。

`POST /api/v1/usage/{usage_id}/reconcile` 仅允许财务管理角色处理估算用量。先提交 `enterprise_id`、账单引用 `reference` 和供应商原生计量对象 `usage`。检查返回的 `estimated`、`actual`、`delta` 后，用原请求体加返回的 `confirmation` 确认。已核对、数据已变化或关联余额不一致时拒绝重复记账。

跨周期排队时，收到 `quota_cycle_closing` 后保留原幂等标识和原请求重试。收到 `quota_cycle_quote_changed`、`quota_cycle_wait_timed_out` 或 `quota_cycle_wait_cancelled` 时原单已终止，重新确认后再发起新请求。

### 审计时间筛选

`GET /api/v1/audit/logs` 和 `GET /api/v1/audit-logs/export` 的 `start_date`、`end_date` 均可省略。传入时请使用带时区的时间戳，例如 `2026-08-10T23:59:59.999999+08:00`。仅传日期、时间缺少时区或日期无效均返回 HTTP 422。两个边界都包含在查询范围内。控制台按秒选择时会包含最后一秒内的全部记录。

### 内容安全规则命中

`GET /api/v1/content-safety/events` 的 `rule_id` 和 `rule_source` 根据带来源的命中记录筛选。仅有未标明来源的数字主键不会被加入 `matched_rules`，也不会计入命中数。

### 价格编辑与预览契约

`POST /api/v1/quota-eq-rate-catalogs/import` 的预览响应提供 `target: {catalog_id, version}`。应用时必须用 `expected_target` 原样回传预览目标。尚无目录时也要回传 `{"catalog_id": null, "version": null}`。目标改变返回 `409 payg_import_target_stale`，须重新预览。models.dev 继续使用绑定来源快照、操作者与目标的预览校验，不能把通用导入的目标对象当作 models.dev 确认令牌。

供应商工作区编辑默认价格时必须提交 `tier_pricing` 对象。要保留现有配置请原样提交，显式 `{}` 表示清空。账号作用域不能写非空档位配置，继承供应商档位。工作区草稿、原价目录草稿与计价规则草稿不是同一资源；保存和导入不自动发布，目录与规则各自发布。其他窗口发布后须重新取得工作区预览，不能复用旧确认。

试算快照的可选 `catalog_snapshot.price_explanation` 包含 `base_price_source`、`base_prices`、`independent_tier_prices`、`overridden_token_prices`。价格行使用 `usage_dimension`、`price_amount`、`unit_size`、`currency` 等既有价格字段；缺失的历史证据不可补算成服务端已确认值。账号响应契约通过服务档位策略的 `response_contracts` 保存，使用 `expected_version` 防止覆盖并发策略编辑。

### 缓存窗口、字段与续接（1.12.6）

以下为当前工作区接口合同，尚未部署。`cache_observation` 根据原生 `provider_usage` 字段判定，不读取归一化计数的默认零值：

| 字段 | 语义 |
| --- | --- |
| `status` / `reason` | `known` / `unknown`；原因是 `reported`、`missing_usage`、`missing_cache_field`、`missing_input_field`、`invalid_usage`、`unsupported_protocol`、`not_exact`、`incomplete_attempt` |
| `cache_read_tokens`、`total_input_tokens`、`read_ratio` | 仅完整、exact、合法原生证据返回计数；比例为读取 / 总输入，零分母为 `null` |
| `cache_read_field_present`、`cache_write_field_present` | 原生字段存在为 `true`，原生 usage 已提供但字段缺失为 `false`；无原生 usage/不支持协议为 `null`。存在不代表数值合法或尝试完整 |
| `cache_write_tokens` | 仅 Anthropic 完整 exact 响应显式提供合法 `cache_creation_input_tokens` 时返回；显式零是 `0`，省略、无效、未完成为 `null` |

OpenAI 总输入已包含缓存读取，不得再加一次；Anthropic 总输入为普通输入 + cache read + cache creation。Anthropic 缺失 write 字段在协议输入总量计算中按零处理，但字段存在性仍为 `false`、展示计数为 `null`。未知不是 miss；`known` 且读取为零是可观测零，零总输入时不计算比例。

`GET /api/v1/analytics/cache` 使用既有 JWT、企业范围和成本可见角色权限。支持 `enterprise_id`、`start_at`、`end_at`、`access_key_id`、`provider_id`、`account_id`、`department_id`、`project_id`、`request_id`、`protocol`、`model`、`status`、`observation`、`routing_reason`。协议为 `openai_chat|openai_responses|anthropic_messages`；`model` 精确匹配冻结的上游模型名，`status` 为 attempt 状态，`observation=known|unknown|hit|miss`，hit 指已知读取 > 0。所有筛选同时作用于所选尝试集合，不是前端当前页。

时间必须带时区，范围是 attempt `prepared_at` 的 `[start_at,end_at)`，默认最近 7 天，单次最多 31 天；非法窗口返回 400，越权返回 403。响应为通常的 `data` envelope：

| 响应字段 | 口径 |
| --- | --- |
| `basis`, `window` | `attempt`；窗口包含起止时间和 `field=prepared_at` |
| `attempts`, `known_attempts`, `unknown_attempts`, `coverage_ratio` | 所选全部尝试、已知数、未知数、已知 / 全部；空集合比例为 `null` |
| `cache_read_tokens`, `total_input_tokens`, `read_ratio` | 仅所选 known 尝试求和，不能解释为未知尝试没有缓存 |
| `routing_reasons` | `{reason,count}` 分组；历史原因缺失归 `unknown` |
| `request_summary` | `basis=logical_request_final_attempt`；`requests` 为所选尝试涉及的企业+请求去重数。只有请求已 accounted 且 completed_at 存在、全局最终 attempt 也在筛选集合内且 known，才计入 `known_requests`；其余计 `unknown_requests`。`hit_requests` 为上述最终尝试读取 > 0 的请求；`coverage_ratio=known_requests/requests`，`hit_ratio=hit_requests/known_requests`，零分母返回 `null` |

逻辑请求统计不读取冲正/修正用量事实，因此不因账务事实重复而增加请求数。筛选排除最终尝试时，不能用较早成功尝试冒充最终命中。请求详情的 `cache_summary` 仍是 attempt 口径；用量列表“本页用量记录”汇总不能替代此全窗口接口。

`routing_diagnostics[]` 包含 `attempt_no` 和原因：`response_continuation`、`affinity_retained`、`no_affinity_key`、`no_active_binding`、`retry_excluded_binding`、`bound_account_unavailable`、`bound_account_not_candidate`、`retry_failover`、`unknown`。新增可空字段：

- `session_hmac`：平台作用域的会话关联摘要；`prefix_hmac`：`static-prefix-v1` 对 system/instructions/tools 及 system/developer messages 的摘要，不包含变化的用户尾部。它不是完整提示词、tokenizer 前缀或上游真实 cache key 的证明。
- `account_group_hmac`：企业作用域的匿名账号分组，不代表供应商真实缓存隔离域；不同 API key 可能共享实际缓存域。服务端摘要密钥轮换会改变摘要。
- `selection_ms`：实际选账号阶段的耗时，不是全部排队/准入耗时。`ttft_ms`：从上游 HTTP send 前到解析到首个文本或工具 delta 的耗时；不把角色、usage 或首个字节当首内容。只在完成且用量证据成功保存的流上提供；非流、断流、无内容、历史缺失为 `null`。

这些诊断沿用成本可见性。不采集明文提示词或凭据；独立 request-audit API 不新增该合同。

### 供应商模型列表路径

同步远程模型时，默认在账号或供应商的 HTTPS 基础路径后追加 `/models`。如需指定完整路径，请使用 `adapter_config.models_endpoint`，例如 `/v1/models`。该值必须以单个 `/` 开头，主机沿用基础地址。

### 供应商协议能力头与 Responses 续接

供应商 `adapter_config.protocol_headers` 默认关闭，管理写入沿用原供应商权限：

```json
{"anthropic_beta": ["prompt-caching-2024-07-31"], "openai_beta": ["responses=v1"], "session": false, "conversation": false}
```

数组表示允许客户端请求的 token，不会自动启用 beta。每类最多 16 个 token，每个 1–128 个字符，语法 `[A-Za-z0-9][A-Za-z0-9_.=-]{0,127}`；客户端 beta 头总长最多 2048。客户端可用逗号分隔，去重排序后冻结。只处理当前协议的 `anthropic-beta` 或 `openai-beta`；不在候选供应商白名单内返回 `protocol_header_not_allowed`，不是静默降级。全部准入候选须支持所请求能力，能力头随候选快照冻结。`session`/`conversation=true` 且存在平台会话摘要时，发送 `session_id`/`conversation_id=bustoken-<HMAC>`；不原样转发客户端身份。禁止任意头名和 Authorization/Cookie/API key 透传，凭据仍由平台账户绑定注入。

## 7. 完整端点目录

下面逐项列出基线契约中的 HTTP 方法、路径、标签和请求 schema 引用。通用 JSON/动态资源的业务字段需要结合所属 API 实现；认证和权限仍以服务端规则为准。此区块由文档构建工具生成。

<!-- endpoints:start -->
共 309 个路径、379 个操作、248 个 schema。

| 方法 | 路径 | 标签 | 请求体 schema |
| --- | --- | --- | --- |
| GET | `/api/v1/access-key-issuances` | Governance | `—` |
| POST | `/api/v1/access-key-issuances` | Governance | `object` |
| POST | `/api/v1/access-key-issuances/{issuance_id}/cancel` | Governance | `object` |
| POST | `/api/v1/access-key-issuances/{issuance_id}/claim` | Governance | `—` |
| GET | `/api/v1/access-key-owner-candidates` | Governance | `—` |
| GET | `/api/v1/access-keys` | Governance | `—` |
| POST | `/api/v1/access-keys/{key_id}/revoke` | Governance | `object` |
| POST | `/api/v1/access-keys/{key_id}/rotate` | Governance | `—` |
| GET | `/api/v1/account-health-policy` | Account health policy | `—` |
| PUT | `/api/v1/account-health-policy` | Account health policy | `HealthPolicyWrite` |
| GET | `/api/v1/account-model-bindings` | Account model capabilities | `—` |
| PUT | `/api/v1/account-model-bindings/{binding_id}` | Account model capabilities | `object` |
| GET | `/api/v1/account-pools` | Accounting Supply | `—` |
| POST | `/api/v1/account-pools` | Accounting Supply | `object` |
| DELETE | `/api/v1/account-pools/{pool_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/account-pools/{pool_id}` | Accounting Supply | `object` |
| GET | `/api/v1/account-pools/{pool_id}/availability-summary` | Accounting Supply | `—` |
| GET | `/api/v1/account-pools/{pool_id}/memberships` | Accounting Supply | `—` |
| POST | `/api/v1/account-pools/{pool_id}/memberships` | Accounting Supply | `object` |
| DELETE | `/api/v1/account-pools/{pool_id}/memberships/{membership_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/account-pools/{pool_id}/memberships/{membership_id}` | Accounting Supply | `object` |
| GET | `/api/v1/analytics/breakdown` | Accounting Analytics | `—` |
| GET | `/api/v1/analytics/cache` | Analytics | `—` |
| GET | `/api/v1/analytics/overview` | Accounting Analytics | `—` |
| GET | `/api/v1/analytics/sla` | Accounting Analytics | `—` |
| GET | `/api/v1/analytics/trend` | Accounting Analytics | `—` |
| GET | `/api/v1/approval/catalog` | 审批工作流 | `—` |
| GET | `/api/v1/approval/requests` | 审批工作流 | `—` |
| POST | `/api/v1/approval/requests` | 审批工作流 | `ApprovalRequestCreate` |
| GET | `/api/v1/approval/requests/{request_id}` | 审批工作流 | `—` |
| PUT | `/api/v1/approval/requests/{request_id}/approve` | 审批工作流 | `ApprovalAction` |
| PUT | `/api/v1/approval/requests/{request_id}/cancel` | 审批工作流 | `—` |
| POST | `/api/v1/approval/requests/{request_id}/funding` | 审批工作流 | `FundingRequest` |
| PUT | `/api/v1/approval/requests/{request_id}/reject` | 审批工作流 | `ApprovalAction` |
| GET | `/api/v1/approval/tasks/my` | 审批工作流 | `—` |
| GET | `/api/v1/approval/tasks/pending` | 审批工作流 | `—` |
| GET | `/api/v1/approval/templates` | 审批工作流 | `—` |
| POST | `/api/v1/approval/templates` | 审批工作流 | `TemplateCreate` |
| DELETE | `/api/v1/approval/templates/{template_id}` | 审批工作流 | `—` |
| GET | `/api/v1/approval/templates/{template_id}` | 审批工作流 | `—` |
| PUT | `/api/v1/approval/templates/{template_id}` | 审批工作流 | `TemplateUpdate` |
| PUT | `/api/v1/approval/templates/{template_id}/toggle` | 审批工作流 | `TemplateToggleActive` |
| GET | `/api/v1/approval/workflows/status` | 审批工作流 | `—` |
| PUT | `/api/v1/approval/workflows/{code}/toggle` | 审批工作流 | `TemplateToggleActive` |
| GET | `/api/v1/audit-logs/export` | 审计日志 | `—` |
| GET | `/api/v1/audit/compliance-reports` | 审计合规 | `—` |
| POST | `/api/v1/audit/compliance-reports` | 审计合规 | `ComplianceReportCreate` |
| GET | `/api/v1/audit/compliance-reports/{report_id}` | 审计合规 | `—` |
| GET | `/api/v1/audit/compliance-reports/{report_id}/download` | 审计合规 | `—` |
| GET | `/api/v1/audit/compliance/summary` | 审计合规 | `—` |
| GET | `/api/v1/audit/integrity-verifications` | 审计合规 | `—` |
| POST | `/api/v1/audit/integrity-verifications` | 审计合规 | `IntegrityVerificationCreate` |
| GET | `/api/v1/audit/integrity-verifications/{run_id}` | 审计合规 | `—` |
| POST | `/api/v1/audit/integrity-verifications/{run_id}/retry` | 审计合规 | `—` |
| GET | `/api/v1/audit/logs` | 审计日志 | `—` |
| POST | `/api/v1/auth/2fa/disable` | Local authentication, Two-factor authentication | `DisableVerification` |
| POST | `/api/v1/auth/2fa/enable` | Local authentication, Two-factor authentication | `CodeVerification` |
| POST | `/api/v1/auth/2fa/setup` | Local authentication, Two-factor authentication | `PasswordVerification` |
| GET | `/api/v1/auth/2fa/status` | Local authentication, Two-factor authentication | `—` |
| POST | `/api/v1/auth/2fa/verify` | Local authentication, Two-factor authentication | `LoginVerification` |
| PUT | `/api/v1/auth/change-password` | Local authentication | `ChangePasswordRequest` |
| POST | `/api/v1/auth/login` | Local authentication | `LoginRequest` |
| POST | `/api/v1/auth/logout` | Local authentication | `—` |
| GET | `/api/v1/auth/profile` | Local authentication | `—` |
| POST | `/api/v1/auth/refresh` | Local authentication | `object` |
| POST | `/api/v1/auth/reset-lock` | Local authentication | `ResetLockRequest` |
| GET | `/api/v1/auth/sso/callback` | Local authentication | `—` |
| GET | `/api/v1/auth/sso/providers` | Local authentication | `—` |
| POST | `/api/v1/auth/sso/session/{ticket}` | Local authentication | `—` |
| GET | `/api/v1/auth/sso/{provider_id}/login/start` | Local authentication | `—` |
| GET | `/api/v1/branding/assets/{asset_id}/{digest}` | Enterprise Branding | `—` |
| GET | `/api/v1/branding/current` | Enterprise Branding | `—` |
| GET | `/api/v1/business-time` | Enterprise Management | `—` |
| POST | `/api/v1/content-safety/cache-refreshes` | 内容安全控制中心 | `CacheRefreshRequest` |
| GET | `/api/v1/content-safety/events` | 内容安全控制中心 | `—` |
| GET | `/api/v1/content-safety/integrity` | 内容安全控制中心 | `—` |
| POST | `/api/v1/content-safety/previews/files` | 内容安全控制中心 | `Body_preview_file_api_v1_content_safety_previews_files_post` |
| POST | `/api/v1/content-safety/previews/text` | 内容安全控制中心 | `TextPreviewRequest` |
| PUT | `/api/v1/content-safety/providers/{provider_id}/credential` | 内容安全控制中心 | `ProviderCredentialRequest` |
| POST | `/api/v1/content-safety/providers/{provider_id}/diagnostics` | 内容安全控制中心 | `CacheRefreshRequest` |
| POST | `/api/v1/content-safety/publish` | 内容安全控制中心 | `PublishRequest` |
| GET | `/api/v1/content-safety/review-usage` | 内容安全控制中心 | `—` |
| POST | `/api/v1/content-safety/rollback` | 内容安全控制中心 | `RollbackRequest` |
| GET | `/api/v1/content-safety/statistics` | 内容安全控制中心 | `—` |
| GET | `/api/v1/content-safety/workspace` | 内容安全控制中心 | `—` |
| PUT | `/api/v1/content-safety/workspace` | 内容安全控制中心 | `WorkspaceUpdate` |
| GET | `/api/v1/cost-versions` | Actual Cost | `—` |
| GET | `/api/v1/costs/overview` | Actual Cost | `—` |
| GET | `/api/v1/dashboard/overview` | Accounting Facts | `—` |
| GET | `/api/v1/delivery-tests` | Delivery verification | `—` |
| GET | `/api/v1/delivery-tests/{test_id}` | Delivery verification | `—` |
| GET | `/api/v1/departments` | Governance | `—` |
| POST | `/api/v1/departments` | Governance | `object` |
| PATCH | `/api/v1/departments/{department_id}` | Governance | `object` |
| GET | `/api/v1/enterprise-alerting/events` | Enterprise Alerting | `—` |
| GET | `/api/v1/enterprise-alerting/inbox` | Enterprise Alerting | `—` |
| POST | `/api/v1/enterprise-alerting/inbox/{item_id}/read` | Enterprise Alerting | `—` |
| GET | `/api/v1/enterprise-alerting/policies` | Enterprise Alerting | `—` |
| POST | `/api/v1/enterprise-alerting/policies` | Enterprise Alerting | `EnterpriseAlertPolicyCreate` |
| DELETE | `/api/v1/enterprise-alerting/policies/{policy_id}` | Enterprise Alerting | `—` |
| PUT | `/api/v1/enterprise-alerting/policies/{policy_id}` | Enterprise Alerting | `EnterpriseAlertPolicyUpdate` |
| GET | `/api/v1/enterprise-alerting/recipient-candidates` | Enterprise Alerting | `—` |
| GET | `/api/v1/enterprise-alerting/scenarios` | Enterprise Alerting | `—` |
| GET | `/api/v1/enterprise-fx-rate-versions` | Actual Cost | `—` |
| POST | `/api/v1/enterprise-fx-rate-versions` | Actual Cost | `FxVersionCreate` |
| POST | `/api/v1/enterprise-fx-rate-versions/{version_id}/publish` | Actual Cost | `—` |
| GET | `/api/v1/enterprise-overdraft-policy` | Enterprise settings | `—` |
| PUT | `/api/v1/enterprise-overdraft-policy` | Enterprise settings | `OverdraftPolicyWrite` |
| GET | `/api/v1/enterprise-overdraft-policy/accounts` | Enterprise settings | `—` |
| GET | `/api/v1/enterprise/branding` | Enterprise Branding | `—` |
| POST | `/api/v1/enterprise/branding/assets` | Enterprise Branding | `Body_post_enterprise_asset_api_v1_enterprise_branding_assets_post` |
| DELETE | `/api/v1/enterprise/branding/assets/{asset_id}` | Enterprise Branding | `—` |
| PUT | `/api/v1/enterprise/branding/draft` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprise/branding/publish` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprise/branding/restore-default` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprise/branding/rollback` | Enterprise Branding | `object` |
| GET | `/api/v1/enterprise/branding/versions` | Enterprise Branding | `—` |
| GET | `/api/v1/enterprises` | Enterprise Management | `—` |
| POST | `/api/v1/enterprises` | Enterprise Management | `object` |
| GET | `/api/v1/enterprises/timezones` | Enterprise Management | `—` |
| PUT | `/api/v1/enterprises/{enterprise_id}` | Enterprise Management | `object` |
| GET | `/api/v1/enterprises/{enterprise_id}/brand-domains` | Enterprise Branding | `—` |
| POST | `/api/v1/enterprises/{enterprise_id}/brand-domains` | Enterprise Branding | `object` |
| DELETE | `/api/v1/enterprises/{enterprise_id}/brand-domains/{domain_id}` | Enterprise Branding | `—` |
| POST | `/api/v1/enterprises/{enterprise_id}/brand-domains/{domain_id}/verify` | Enterprise Branding | `object` |
| GET | `/api/v1/enterprises/{enterprise_id}/branding` | Enterprise Branding | `—` |
| POST | `/api/v1/enterprises/{enterprise_id}/branding/assets` | Enterprise Branding | `Body_post_admin_enterprise_asset_api_v1_enterprises__enterprise_id__branding_assets_post` |
| PUT | `/api/v1/enterprises/{enterprise_id}/branding/draft` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprises/{enterprise_id}/branding/publish` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprises/{enterprise_id}/branding/restore-default` | Enterprise Branding | `object` |
| POST | `/api/v1/enterprises/{enterprise_id}/branding/rollback` | Enterprise Branding | `object` |
| GET | `/api/v1/enterprises/{enterprise_id}/branding/versions` | Enterprise Branding | `—` |
| PUT | `/api/v1/enterprises/{enterprise_id}/toggle` | Enterprise Management | `object` |
| GET | `/api/v1/export-jobs/{job_id}` | Accounting Facts | `—` |
| POST | `/api/v1/exports/schedule-drafts/tests` | Delivery verification | `object` |
| POST | `/api/v1/exports/schedules/{schedule_id}/tests` | Delivery verification | `object` |
| GET | `/api/v1/financial-budget-periods` | Actual Cost | `—` |
| POST | `/api/v1/financial-budget-periods` | Actual Cost | `FinancialBudgetCreate` |
| POST | `/api/v1/financial-budget-periods/{budget_id}/approve` | Actual Cost | `—` |
| POST | `/api/v1/financial-budget-periods/{budget_id}/close` | Actual Cost | `—` |
| PUT | `/api/v1/financial-budget-periods/{budget_id}/warning-source` | Actual Cost | `BudgetWarningSource` |
| GET | `/api/v1/gateway-requests` | Accounting Facts | `—` |
| GET | `/api/v1/gateway-requests/{request_id}` | Accounting Facts | `—` |
| POST | `/api/v1/integrations/oa/{config_id}/offboard` | integrations | `—` |
| GET | `/api/v1/ip-whitelist` | IP白名单 | `—` |
| POST | `/api/v1/ip-whitelist` | IP白名单 | `object` |
| DELETE | `/api/v1/ip-whitelist/{whitelist_id}` | IP白名单 | `—` |
| GET | `/api/v1/ip-whitelist/{whitelist_id}` | IP白名单 | `—` |
| PUT | `/api/v1/ip-whitelist/{whitelist_id}` | IP白名单 | `object` |
| GET | `/api/v1/languages` | 语言设置 | `—` |
| GET | `/api/v1/licensing/capabilities` | Commercial Licensing | `—` |
| GET | `/api/v1/licensing/components` | Commercial Licensing | `—` |
| POST | `/api/v1/licensing/import` | Commercial Licensing | `LicensingImportInput` |
| POST | `/api/v1/licensing/installation` | Commercial Licensing | `—` |
| POST | `/api/v1/licensing/preview` | Commercial Licensing | `LicensingDocumentInput` |
| GET | `/api/v1/licensing/status` | Commercial Licensing | `—` |
| POST | `/api/v1/management/archive-runs` | domain-management | `—` |
| GET | `/api/v1/management/archive-status` | domain-management | `—` |
| POST | `/api/v1/management/local-inference/account-pools/{pool_id}/model-syncs` | Local Inference Supply | `—` |
| PUT | `/api/v1/management/local-inference/accounts/{account_id}` | Local Inference Supply | `LocalAccountUpdateBody` |
| POST | `/api/v1/management/local-inference/accounts/{account_id}/diagnostics` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/accounts/{account_id}/model-syncs` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/accounts/{account_id}/probe` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/inference-tests` | Local Inference Supply | `InferenceTestBody` |
| PUT | `/api/v1/management/local-inference/model-bindings/{binding_id}` | Local Inference Supply | `ModelMappingBody` |
| GET | `/api/v1/management/local-inference/model-syncs/{sync_id}` | Local Inference Supply | `—` |
| GET | `/api/v1/management/local-inference/network-policies` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/network-policies` | Local Inference Supply | `NetworkPolicyBody` |
| PUT | `/api/v1/management/local-inference/network-policies/{policy_id}` | Local Inference Supply | `NetworkPolicyBody` |
| GET | `/api/v1/management/local-inference/providers` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/providers` | Local Inference Supply | `LocalProviderBody` |
| GET | `/api/v1/management/local-inference/providers/{provider_id}` | Local Inference Supply | `—` |
| PUT | `/api/v1/management/local-inference/providers/{provider_id}` | Local Inference Supply | `LocalProviderUpdateBody` |
| GET | `/api/v1/management/local-inference/providers/{provider_id}/accounts` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/providers/{provider_id}/accounts` | Local Inference Supply | `LocalAccountBody` |
| GET | `/api/v1/management/local-inference/providers/{provider_id}/model-matrix` | Local Inference Supply | `—` |
| POST | `/api/v1/management/local-inference/providers/{provider_id}/model-syncs` | Local Inference Supply | `—` |
| POST | `/api/v1/management/provider-models/sync` | domain-management | `object` |
| GET | `/api/v1/management/service-tier-policy` | domain-management | `—` |
| PUT | `/api/v1/management/service-tier-policy` | domain-management | `PolicyWrite` |
| POST | `/api/v1/management/service-tier-policy/dry-run` | domain-management | `PolicyDryRun` |
| GET | `/api/v1/management/storage-settings` | domain-management | `—` |
| PUT | `/api/v1/management/storage-settings` | domain-management | `object` |
| GET | `/api/v1/management/{resource_name}` | domain-management | `—` |
| POST | `/api/v1/management/{resource_name}` | domain-management | `object` |
| DELETE | `/api/v1/management/{resource_name}/{resource_id}` | domain-management | `—` |
| PUT | `/api/v1/management/{resource_name}/{resource_id}` | domain-management | `object` |
| GET | `/api/v1/model-collections` | QUOTA-EQ Catalog | `—` |
| POST | `/api/v1/model-collections` | QUOTA-EQ Catalog | `CollectionWrite` |
| POST | `/api/v1/model-collections/source-preview` | QUOTA-EQ Catalog | `CollectionSourcePreview` |
| GET | `/api/v1/model-collections/{collection_id}` | QUOTA-EQ Catalog | `—` |
| PUT | `/api/v1/model-collections/{collection_id}` | QUOTA-EQ Catalog | `CollectionWrite` |
| POST | `/api/v1/notifications/channel-drafts/tests` | Delivery verification | `object` |
| POST | `/api/v1/notifications/channels/{channel_id}/tests` | Delivery verification | `object` |
| GET | `/api/v1/operation-history` | 操作历史 | `—` |
| GET | `/api/v1/operation-history/{log_id}/diff` | 操作历史 | `—` |
| GET | `/api/v1/operation-reasons` | Operation Reasons | `—` |
| POST | `/api/v1/operation-reasons` | Operation Reasons | `OperationReasonCreate` |
| GET | `/api/v1/operation-reasons/options` | Operation Reasons | `—` |
| GET | `/api/v1/operation-reasons/scenes` | Operation Reasons | `—` |
| PATCH | `/api/v1/operation-reasons/{reason_id}` | Operation Reasons | `OperationReasonUpdate` |
| GET | `/api/v1/operations/sla/account-health` | SLA运维 | `—` |
| GET | `/api/v1/operations/sla/events` | SLA运维 | `—` |
| POST | `/api/v1/operations/sla/probes` | SLA运维 | `SlaProbeCreate` |
| GET | `/api/v1/operations/sla/probes/{probe_id}` | SLA运维 | `—` |
| GET | `/api/v1/operations/sla/reports` | SLA运维 | `—` |
| POST | `/api/v1/operations/sla/reports` | SLA运维 | `SlaReportCreate` |
| GET | `/api/v1/operations/sla/reports/{report_id}` | SLA运维 | `—` |
| GET | `/api/v1/operations/sla/reports/{report_id}/download` | SLA运维 | `—` |
| GET | `/api/v1/operations/sla/summary` | SLA运维 | `—` |
| GET | `/api/v1/operations/sla/trends` | SLA运维 | `—` |
| GET | `/api/v1/platform/branding` | Enterprise Branding | `—` |
| POST | `/api/v1/platform/branding/assets` | Enterprise Branding | `Body_post_platform_asset_api_v1_platform_branding_assets_post` |
| PUT | `/api/v1/platform/branding/draft` | Enterprise Branding | `object` |
| POST | `/api/v1/platform/branding/publish` | Enterprise Branding | `object` |
| POST | `/api/v1/platform/branding/rollback` | Enterprise Branding | `object` |
| GET | `/api/v1/platform/branding/versions` | Enterprise Branding | `—` |
| GET | `/api/v1/projects` | Governance | `—` |
| POST | `/api/v1/projects` | Governance | `object` |
| POST | `/api/v1/projects/{project_id}/activate` | Governance | `—` |
| POST | `/api/v1/projects/{project_id}/close` | Governance | `ProjectCloseRequest` |
| GET | `/api/v1/projects/{project_id}/department-allocations` | Governance | `—` |
| POST | `/api/v1/projects/{project_id}/department-allocations` | Governance | `ProjectDepartmentAllocationRequest` |
| POST | `/api/v1/projects/{project_id}/end` | Governance | `—` |
| POST | `/api/v1/projects/{project_id}/quota-adjustments` | Governance | `ProjectQuotaAdjustmentRequest` |
| POST | `/api/v1/projects/{project_id}/quota-allocations` | Governance | `ProjectQuotaAllocationRequest` |
| POST | `/api/v1/projects/{project_id}/successor` | Governance | `object` |
| GET | `/api/v1/provider-accounts` | Accounting Supply | `—` |
| POST | `/api/v1/provider-accounts` | Accounting Supply | `object` |
| DELETE | `/api/v1/provider-accounts/{account_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/provider-accounts/{account_id}` | Accounting Supply | `object` |
| PUT | `/api/v1/provider-accounts/{account_id}/capacity-estimation` | Accounting Supply | `CapacityEstimationUpdate` |
| GET | `/api/v1/provider-accounts/{account_id}/cost-versions` | Actual Cost | `—` |
| POST | `/api/v1/provider-accounts/{account_id}/cost-versions` | Actual Cost | `CostVersionCreate` |
| POST | `/api/v1/provider-accounts/{account_id}/cost-versions/{version_id}/publish` | Actual Cost | `—` |
| GET | `/api/v1/provider-accounts/{account_id}/cost-versions/{version_id}/rate-lines` | Actual Cost | `—` |
| POST | `/api/v1/provider-accounts/{account_id}/cost-versions/{version_id}/rate-lines` | Actual Cost | `CostRateLineCreate` |
| POST | `/api/v1/provider-accounts/{account_id}/models/manual` | Account model capabilities | `object` |
| GET | `/api/v1/provider-accounts/{account_id}/pool-memberships` | Accounting Supply | `—` |
| PUT | `/api/v1/provider-accounts/{account_id}/pool-memberships` | Accounting Supply | `object` |
| GET | `/api/v1/provider-accounts/{account_id}/quota-detail` | Accounting Supply | `—` |
| PUT | `/api/v1/provider-accounts/{account_id}/quota-source` | Accounting Supply | `object` |
| GET | `/api/v1/provider-accounts/{account_id}/quota-windows` | Accounting Supply | `—` |
| POST | `/api/v1/provider-accounts/{account_id}/quota/refresh` | Accounting Supply | `object` |
| PUT | `/api/v1/provider-accounts/{account_id}/subscription-product` | Subscription Products | `SubscriptionAccountBind` |
| GET | `/api/v1/provider-accounts/{account_id}/usage-summary` | Accounting Supply | `—` |
| GET | `/api/v1/provider-accounts/{account_id}/window-guardrail-policies` | Accounting Supply | `—` |
| PATCH | `/api/v1/provider-accounts/{account_id}/window-guardrail-policies` | Accounting Supply | `object` |
| POST | `/api/v1/provider-accounts/{account_id}/window-guardrail-policies` | Accounting Supply | `object` |
| GET | `/api/v1/provider-attempts` | Accounting Facts | `—` |
| GET | `/api/v1/provider-error-mappings` | Provider error mappings | `—` |
| POST | `/api/v1/provider-error-mappings` | Provider error mappings | `MappingInput` |
| POST | `/api/v1/provider-error-mappings/preview` | Provider error mappings | `MappingPreview` |
| GET | `/api/v1/provider-error-mappings/providers` | Provider error mappings | `—` |
| DELETE | `/api/v1/provider-error-mappings/{rule_id}` | Provider error mappings | `—` |
| PUT | `/api/v1/provider-error-mappings/{rule_id}` | Provider error mappings | `MappingInput` |
| GET | `/api/v1/provider-quota-source-presets` | Accounting Supply | `—` |
| GET | `/api/v1/provider-quota-sources` | Accounting Supply | `—` |
| POST | `/api/v1/provider-quota-sources` | Accounting Supply | `object` |
| POST | `/api/v1/provider-quota-sources/preview` | Accounting Supply | `object` |
| DELETE | `/api/v1/provider-quota-sources/{source_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/provider-quota-sources/{source_id}` | Accounting Supply | `object` |
| POST | `/api/v1/provider-quota-sources/{source_id}/test` | Accounting Supply | `object` |
| GET | `/api/v1/provider-statement-items` | Actual Cost | `—` |
| POST | `/api/v1/provider-statement-items` | Actual Cost | `ProviderStatementItemCreate` |
| GET | `/api/v1/provider-usage-cap-policies` | Accounting Supply | `—` |
| POST | `/api/v1/provider-usage-cap-policies` | Accounting Supply | `object` |
| GET | `/api/v1/provider-usage-cap-policies/{policy_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/provider-usage-cap-policies/{policy_id}` | Accounting Supply | `object` |
| POST | `/api/v1/provider-usage-cap-policies/{policy_id}/lines` | Accounting Supply | `object` |
| POST | `/api/v1/provider-usage-cap-policies/{policy_id}/publish` | Accounting Supply | `object` |
| GET | `/api/v1/provider-usage-cap-policy-resolution` | Accounting Supply | `—` |
| GET | `/api/v1/provider-usage-cap-projections` | Accounting Supply | `—` |
| GET | `/api/v1/provider-usage-cap-reservations` | Accounting Supply | `—` |
| GET | `/api/v1/providers` | Accounting Supply | `—` |
| POST | `/api/v1/providers` | Accounting Supply | `object` |
| GET | `/api/v1/providers/builtin-presets` | Accounting Supply | `—` |
| DELETE | `/api/v1/providers/{provider_id}` | Accounting Supply | `—` |
| PATCH | `/api/v1/providers/{provider_id}` | Accounting Supply | `object` |
| GET | `/api/v1/providers/{provider_id}/account-models` | Account model capabilities | `—` |
| GET | `/api/v1/providers/{provider_id}/configuration-workspace` | Provider configuration | `—` |
| POST | `/api/v1/providers/{provider_id}/configuration-workspace/drafts` | Provider configuration | `WorkspaceDraftInput` |
| POST | `/api/v1/providers/{provider_id}/configuration-workspace/drafts/{draft_id}/apply` | Provider configuration | `WorkspaceApplyInput` |
| POST | `/api/v1/providers/{provider_id}/configuration-workspace/drafts/{draft_id}/preview` | Provider configuration | `WorkspacePreviewInput` |
| GET | `/api/v1/providers/{provider_id}/configuration-workspace/operations/{operation_id}` | Provider configuration | `—` |
| POST | `/api/v1/providers/{provider_id}/configuration-workspace/readiness` | Provider configuration | `WorkspaceReadinessInput` |
| GET | `/api/v1/public/brand-assets/{asset_id}/{digest}` | Enterprise Branding | `—` |
| GET | `/api/v1/public/branding` | Enterprise Branding | `—` |
| GET | `/api/v1/public/branding/sso-provider/{provider_code}` | Enterprise Branding | `—` |
| GET | `/api/v1/public/branding/{brand_slug}` | Enterprise Branding | `—` |
| GET | `/api/v1/quota-accounts` | Governance | `—` |
| GET | `/api/v1/quota-accounts/{account_id}/balance` | Governance | `—` |
| GET | `/api/v1/quota-cycle-policies` | Governance | `—` |
| POST | `/api/v1/quota-cycle-policies` | Governance | `object` |
| PATCH | `/api/v1/quota-cycle-policies/{policy_id}` | Governance | `object` |
| GET | `/api/v1/quota-cycle-waiting-requests` | Governance | `—` |
| GET | `/api/v1/quota-cycles` | Governance | `—` |
| POST | `/api/v1/quota-cycles/{cycle_id}/close` | Governance | `—` |
| GET | `/api/v1/quota-eq-pricing-rules` | QUOTA-EQ Pricing | `—` |
| POST | `/api/v1/quota-eq-pricing-rules` | QUOTA-EQ Pricing | `PricingRuleCreate` |
| POST | `/api/v1/quota-eq-pricing-rules/publication/preview` | QUOTA-EQ Pricing | `PublicationSelection` |
| POST | `/api/v1/quota-eq-pricing-rules/publication/publish` | QUOTA-EQ Pricing | `PublicationApply` |
| GET | `/api/v1/quota-eq-pricing-rules/{rule_id}` | QUOTA-EQ Pricing | `—` |
| POST | `/api/v1/quota-eq-pricing-rules/{rule_id}/publish` | QUOTA-EQ Pricing | `—` |
| POST | `/api/v1/quota-eq-pricing-rules/{rule_id}/retire` | QUOTA-EQ Pricing | `—` |
| POST | `/api/v1/quota-eq-pricing-rules/{rule_id}/simulate` | QUOTA-EQ Pricing | `PricingSimulationCreate` |
| GET | `/api/v1/quota-eq-rate-catalogs` | QUOTA-EQ Catalog | `—` |
| POST | `/api/v1/quota-eq-rate-catalogs` | QUOTA-EQ Catalog | `RateCatalogCreate` |
| POST | `/api/v1/quota-eq-rate-catalogs/import` | QUOTA-EQ Catalog | `PriceImport` |
| POST | `/api/v1/quota-eq-rate-catalogs/models-dev/import` | QUOTA-EQ Catalog | `ModelsDevImport` |
| GET | `/api/v1/quota-eq-rate-catalogs/models-dev/models` | QUOTA-EQ Catalog | `—` |
| GET | `/api/v1/quota-eq-rate-catalogs/models-dev/providers` | QUOTA-EQ Catalog | `—` |
| POST | `/api/v1/quota-eq-rate-catalogs/{catalog_id}/publish` | QUOTA-EQ Catalog | `—` |
| GET | `/api/v1/quota-eq-rate-catalogs/{catalog_id}/rates` | QUOTA-EQ Catalog | `—` |
| POST | `/api/v1/quota-eq-rate-catalogs/{catalog_id}/retire` | QUOTA-EQ Catalog | `—` |
| GET | `/api/v1/quota-eq-settings` | QUOTA-EQ Catalog | `—` |
| GET | `/api/v1/quota-eq-valuation` | QUOTA-EQ Valuation | `—` |
| PUT | `/api/v1/quota-eq-valuation/policy` | QUOTA-EQ Valuation | `ValuationPolicyWrite` |
| POST | `/api/v1/quota-eq-valuation/rates` | QUOTA-EQ Valuation | `ConversionRateCreate` |
| GET | `/api/v1/quota-transactions` | Governance | `—` |
| POST | `/api/v1/quota-transactions/adjust` | Governance | `QuotaAdjustmentRequest` |
| POST | `/api/v1/quota-transactions/allocate` | Governance | `QuotaAllocationRequest` |
| POST | `/api/v1/quota-transactions/grant` | Governance | `QuotaGrantRequest` |
| POST | `/api/v1/quota-transactions/reclaim` | Governance | `QuotaReclaimRequest` |
| GET | `/api/v1/reconciliation-batches` | Actual Cost | `—` |
| POST | `/api/v1/reconciliation-batches` | Actual Cost | `object` |
| POST | `/api/v1/reconciliation/batches/{batch_id}/apply-cost-adjustments` | Actual Cost | `—` |
| POST | `/api/v1/reconciliation/batches/{batch_id}/match` | Actual Cost | `ReconciliationMatchCreate` |
| GET | `/api/v1/reconciliation/batches/{batch_id}/matches` | Actual Cost | `—` |
| POST | `/api/v1/reconciliation/batches/{batch_id}/settlement-match` | Actual Cost | `StatementSettlementCreate` |
| POST | `/api/v1/reconciliation/batches/{batch_id}/settlement-preview` | Actual Cost | `StatementSettlementCreate` |
| GET | `/api/v1/reconciliation/batches/{batch_id}/statement-items` | Actual Cost | `—` |
| GET | `/api/v1/request-audit` | Request audit | `—` |
| GET | `/api/v1/request-audit/recording-status` | Request audit | `—` |
| GET | `/api/v1/request-audit/{entry_id}` | Request audit | `—` |
| GET | `/api/v1/roles` | 角色管理 | `—` |
| POST | `/api/v1/roles` | 角色管理 | `object` |
| GET | `/api/v1/roles/permissions` | 角色管理 | `—` |
| DELETE | `/api/v1/roles/{role_id}` | 角色管理 | `—` |
| GET | `/api/v1/roles/{role_id}` | 角色管理 | `—` |
| PUT | `/api/v1/roles/{role_id}` | 角色管理 | `object` |
| GET | `/api/v1/routing/policies` | Collection routing | `—` |
| POST | `/api/v1/routing/policies` | Collection routing | `object` |
| GET | `/api/v1/routing/policies/{policy_id}` | Collection routing | `—` |
| PUT | `/api/v1/routing/policies/{policy_id}` | Collection routing | `object` |
| POST | `/api/v1/routing/simulations` | Collection routing | `object` |
| GET | `/api/v1/subscription-billing-cycles` | Actual Cost | `—` |
| POST | `/api/v1/subscription-billing-cycles/{cycle_id}/close` | Actual Cost | `—` |
| POST | `/api/v1/subscription-billing-cycles/{cycle_id}/retry` | Actual Cost | `—` |
| GET | `/api/v1/subscription-cost-periods` | Actual Cost | `—` |
| GET | `/api/v1/subscription-products` | Subscription Products | `—` |
| POST | `/api/v1/subscription-products` | Subscription Products | `SubscriptionProductCreate` |
| GET | `/api/v1/subscription-products/{product_id}` | Subscription Products | `—` |
| POST | `/api/v1/subscription-products/{product_id}/versions` | Subscription Products | `SubscriptionProductVersionCreate` |
| POST | `/api/v1/subscription-products/{product_id}/versions/{version_id}/publish` | Subscription Products | `SubscriptionProductPublish` |
| GET | `/api/v1/usage` | Accounting Facts | `—` |
| GET | `/api/v1/usage-cost-entries` | Actual Cost | `—` |
| GET | `/api/v1/usage/export` | Accounting Facts | `—` |
| POST | `/api/v1/usage/{usage_id}/reconcile` | Accounting Facts | `EstimateReview` |
| GET | `/api/v1/user/language` | 语言设置 | `—` |
| PUT | `/api/v1/user/language` | 语言设置 | `object` |
| DELETE | `/api/v1/user/preferences/dashboard` | 用户偏好 | `—` |
| GET | `/api/v1/user/preferences/dashboard` | 用户偏好 | `—` |
| PUT | `/api/v1/user/preferences/dashboard` | 用户偏好 | `object` |
| GET | `/api/v1/users` | 用户管理 | `—` |
| POST | `/api/v1/users` | 用户管理 | `UserCreateRequest` |
| POST | `/api/v1/users/import` | 用户管理 | `Body_import_users_api_v1_users_import_post` |
| GET | `/api/v1/users/import/template` | 用户管理 | `—` |
| POST | `/api/v1/users/limits/batch` | 用户管理 | `UserRateLimitBatchUpdateRequest` |
| DELETE | `/api/v1/users/{user_id}` | 用户管理 | `—` |
| GET | `/api/v1/users/{user_id}` | 用户管理 | `—` |
| PUT | `/api/v1/users/{user_id}` | 用户管理 | `UserUpdateRequest` |
| POST | `/api/v1/users/{user_id}/2fa/reset` | 用户管理 | `PasswordVerification` |
| PATCH | `/api/v1/users/{user_id}/limits` | 用户管理 | `UserRateLimitUpdateRequest` |
| GET | `/health/live` |  | `—` |
| GET | `/health/ready` |  | `—` |
| POST | `/v1/chat/completions` | Accounting Gateway | `—` |
| POST | `/v1/messages` | Accounting Gateway | `—` |
| POST | `/v1/responses` | Accounting Gateway | `—` |
<!-- endpoints:end -->

## 8. 契约维护

后端变更后使用 `python -m tools.freeze_openapi export` 更新 JSON 与 SHA-256，再用 `python -m tools.freeze_openapi check` 校验；前端运行 `npm run smoke:api`。审核契约后更新 `documentation.json` 中的 LF 规范化 SHA-256 并重建/校验网页，使功能、契约和文档随同一提交交付。

源码入口：[管理领域](../app/domains/) · [代理适配器](../app/domains/accounting/proxy_api.py) · [权限目录](../app/domains/platform/permission_catalog.py) · [统一响应](../app/core/api_response.py)
