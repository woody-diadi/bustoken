# Bustoken Database Design

[简体中文](../数据库设计文档.md) | **English**

Version **1.12.10**. These guides describe the code and locked dependencies in this repository.

## 1. Authoritative schema

MySQL 8.0+ with utf8mb4 stores relational facts. The [release DDL](../sql/full/initial_schema.sql) is generated from registered SQLAlchemy metadata. Exact fields, precision, foreign keys and indexes are defined in that commit's SQL; this guide explains semantics and provides a complete table inventory.

For a new empty schema, run full DDL, production seed and bootstrap. For an existing installation, normal upgrade requires a verified current five-role baseline at least 1.12.10 and executes only registered forward SQL for the exact version interval. The full script rejects nonempty schemas. Production seed does not install usable passwords, real provider credentials, funded quotas or request facts.

Use DECIMAL for explicit monetary/quota precision and UTC for stored timestamps. Financial timezone determines period interpretation, not the server's implicit local clock. Separate migration and runtime database privileges.

## 2. Main relationships

| Starting point | Related objects | Meaning |
| --- | --- | --- |
| enterprises | departments, projects, users | Organizational identity scope |
| enterprises | providers → provider_accounts | Enterprise-owned upstream supply |
| providers | provider_configuration_drafts → provider_configuration_operations | Workspace drafts and preview/apply receipts within enterprise/provider scope |
| providers | account_pools → account_pool_memberships | Eligible account grouping |
| model_collections | model_collection_sources → provider_account_models | Explicit enterprise collection to account remote-model authorization |
| quota_accounts | quota_transactions, quota_reservations | Internal ledger activity and holds |
| access_keys | access_key_issuances, gateway_requests | Claimable authorization and request ownership |
| gateway_requests | provider_attempts → usage_records | Logical requests, attempts and usage |
| provider_accounts | cost versions and rate lines | Effective contract costs |
| usage_records | usage_cost_entries and projections | Monetary facts and read models |
| provider_accounts | subscription cycles and periods | Subscription closing/allocation |
| reconciliation_batches | statement items, matches, adjustments | Formal statement evidence and settlement |

These are semantic paths, not a claim of a direct foreign key for every arrow. Read the SQL for precise columns. Composite constraints and service validation protect cross-enterprise combinations in addition to foreign keys.

## 3. Facts, versions and projections

Requests, usage, quota entries and cost entries preserve business evidence. Balance/statistical projections are read optimizations and must not be manually updated to manufacture settlement. Rebuild or compensate through controlled domain operations and watermarks.

Profiles, native prices, routing, subscriptions, costs and FX use versions/effective periods. Requests freeze the selected rules. Publication validates scope, currency, dimensions, state and overlapping applicability rather than changing past meaning.

Provider authentication uses encrypted materials and references; platform keys use digests and pepper versions. Issuance preserves owner/claim state. Back up external key materials separately and verify they can restore with the database.

Workspace tables store orchestration state rather than replacing canonical-model, provider-model or account-model facts. Draft and preview stages leave active configuration unchanged; apply operations retain shared mappings, per-account prices, sync scope, idempotency and failure results for recovery and audit.

The current schema includes `provider_quota_sources.is_default` and enterprise-only execution, removes the Go parser exception and removes the window `limit=used+remaining` equation. Snapshot attributes preserve `reported_*` upstream values and display metadata. Referenced system configurations are copied into enterprises and old system rows become disabled archives. See the [migration guide](../features/enterprise-quota-queries.en.md).

## 4. Financial precision

Native usage, native-currency cost, base-currency cost and QUOTA-EQ are separate values. Contract versions determine rates/minimums; financial FX and enterprise rounding determine monetary valuation. Formatted UI values are not precise evidence.

Statement adjustment appends entries. Preview freezes the period, original controls, official total, FX, scale and plan hash; confirmation checks both native and base totals transactionally. Duplicate confirmation or changed underlying facts must be guarded.

Standard subscriptions preserve fixed fees in native currency and allocate after cycle closing. Native request/credit ledgers are removed; subscription_capacity_cycles and subscription_capacity_estimates store observational capacity samples and results. Unknown usage or unallocated cost cannot be cleared by deleting records.

## 5. Durable operations and retention

Lease, task-run, outbox, watermark and idempotency records coordinate concurrent API/Poller instances. Expiry alone does not stop an old worker; fencing prevents stale writes. Transaction boundaries must preserve the business invariant.

Archive manifests, audit chain heads, verification jobs and request events retain traceability. Logical deletion/archival does not mean physical erasure. Retention, legal holds, encryption keys and independent checkpoints need coordinated policy.

## 6. Migration validation

The maintained new-database entry points are the final full schema and production seed. The schema already includes enterprise supply/workspace/query changes, decimal corrections, aggregation indexes and the October 7 access-key/request hot-path indexes. Do not replay historical increments on a fresh database.

`python -m tools.render_schema --check`, `python -m tools.schema_diff` and `python -m tools.validate_seed_sql` inspect current contracts without applying DDL to a business database. The schema renderer without `--check` rewrites the release file; coordinate and review before generating.

`python -m tools.validate_mysql_release` creates/removes isolated temporary schemas on a configured test MySQL service and therefore requires an authorized disposable environment. Existing databases must be assessed against their actual schema and the archived scripts, retaining original prerequisites, repeat guards, backup and recovery rules. Historical migrations are not the current installation chain.

The historical archive retains 1.12.1, 1.12.2 and 1.12.3 increments in order; 1.12.3 removes native billing fields and adds capacity observations. Keeping these original files preserves evidence, not a supported current upgrade path from those releases. Normal upgrade requires a verified five-role installation at least 1.12.10. Fresh installs use the final schema and seed. See the [SQL guide](../sql/README.md).

## 7. Complete table inventory

Generated from the SHA-256-verified release DDL in the documentation manifest. Source comments are preserved in their original language. Row order is for reference, not execution. Do not edit the generated block manually.

<!-- tables:start -->
131 application tables.

| Table | Columns | SQL comment |
| --- | --- | --- |
| `access_key_issuances` | 21 | 访问密钥额度发放记录 |
| `access_keys` | 25 | 访问密钥（API Key） |
| `account_health_hourly` | 32 | 供应商账户健康度小时聚合 |
| `account_leases` | 15 | 供应商账户请求租约 |
| `account_pool_memberships` | 13 | 账户池成员关系 |
| `account_pools` | 15 | 供应商账户池 |
| `account_quota_observations` | 16 | 账户额度观测快照 |
| `account_quota_poll_states` | 15 | 账户额度轮询状态 |
| `account_quota_windows` | 26 | 账户额度窗口状态 |
| `active_subject_daily` | 20 | 活跃主体日统计 |
| `aggregation_watermarks` | 20 | 聚合水位线 |
| `approval_records` | 10 | 审批操作记录 |
| `approval_requests` | 13 | 审批请求 |
| `approval_template_steps` | 8 | 审批模板步骤 |
| `approval_templates` | 12 | 审批模板 |
| `archive_manifests` | 19 | 归档清单 |
| `audit_chain_heads` | 7 | audit_chain_heads |
| `audit_compliance_report_jobs` | 19 | 审计合规报告任务 |
| `audit_integrity_verification_runs` | 28 | 审计完整性校验运行记录 |
| `audit_logs` | 21 | 审计日志 |
| `audit_logs_archive` | 26 | 审计日志归档 |
| `audit_outbox_events` | 14 | audit_outbox_events |
| `background_task_runs` | 8 | 后台任务执行凭据 |
| `brand_assets` | 14 | 品牌资产文件 |
| `brand_profile_versions` | 20 | 品牌配置版本 |
| `brand_profiles` | 10 | 品牌配置档案 |
| `cel_rules` | 13 | CEL 规则 |
| `content_detection_rules` | 16 | 内容检测规则 |
| `content_event_chain_heads` | 10 | 内容证据企业哈希链头与历史边界 |
| `content_review_calls` | 28 | 内部内容审核调用及用量（不计入客户账单） |
| `content_safety_policies` | 35 | 内容安全策略 |
| `content_safety_provider_configs` | 10 | 内容安全供应商配置 |
| `content_validation_events` | 32 | 内容校验事件 |
| `credential_secret_envelopes` | 23 | 凭证密文信封 |
| `credentials` | 12 | 通用凭证 |
| `delivery_tests` | 20 | 告警投递测试 |
| `departments` | 10 | 部门 |
| `employee_oauth_identities` | 8 | 员工 OAuth 身份绑定 |
| `enterprise_alert_deliveries` | 20 | 企业告警投递记录 |
| `enterprise_alert_events` | 24 | 企业告警事件 |
| `enterprise_alert_inbox_items` | 11 | 企业告警收件箱 |
| `enterprise_alert_policies` | 20 | 企业告警策略 |
| `enterprise_alert_recipients` | 10 | 企业告警接收人 |
| `enterprise_brand_domains` | 10 | 企业品牌域名 |
| `enterprises` | 14 | 企业 |
| `export_schedules` | 20 | 导出计划任务 |
| `gateway_requests` | 37 | 网关请求主记录 |
| `ip_whitelist` | 10 | IP 白名单 |
| `licensing_installations` | 8 | 部署授权状态；签名文件验签后才能解释为有效权益 |
| `local_inference_model_syncs` | 25 | 本地推理模型同步 |
| `local_inference_network_policies` | 15 | 本地推理网络策略 |
| `masking_rules` | 12 | 脱敏规则 |
| `models_dev_import_receipts` | 6 | models.dev 手动导入审计与幂等回执 |
| `notification_channels` | 13 | 通知渠道 |
| `oa_configs` | 9 | OA 对接配置 |
| `oa_offboard_logs` | 14 | OA 离职同步日志 |
| `operation_reason_codes` | 17 | operation_reason_codes |
| `outbox_events` | 18 | 事务发件箱事件 |
| `project_department_allocations` | 11 | 项目-部门额度分配 |
| `project_department_daily` | 30 | 项目部门日统计 |
| `project_quota_closure_lines` | 13 | 项目额度关账明细行 |
| `project_quota_closures` | 18 | 项目额度关账 |
| `projects` | 13 | 项目 |
| `provider_account_models` | 17 | 供应商账户可用模型 |
| `provider_accounts` | 43 | 供应商账户 |
| `provider_api_key_credentials` | 12 | 供应商 API Key 凭证 |
| `provider_attempts` | 60 | 供应商调用尝试 |
| `provider_configuration_drafts` | 12 | 供应商一体配置草稿 |
| `provider_configuration_operations` | 9 | 供应商配置执行回执 |
| `provider_credentials` | 9 | 供应商凭证绑定 |
| `provider_error_mappings` | 13 | 企业供应商错误 message 映射规则 |
| `provider_models` | 10 | 供应商模型目录 |
| `provider_quota_sources` | 31 | 供应商额度数据源 |
| `provider_statement_items` | 28 | 供应商对账单明细 |
| `providers` | 17 | 供应商/协议配置 |
| `reconciliation_batches` | 22 | 对账批次 |
| `reconciliation_matches` | 23 | 对账匹配结果 |
| `request_audit_entries` | 24 | 代理请求入口审计查询投影 |
| `request_audit_events` | 7 | 代理请求审计持久事件交付 |
| `roles` | 12 | 自定义角色 |
| `routing_policies` | 22 | 路由策略 |
| `sla_operation_jobs` | 22 | SLA 运维任务 |
| `sso_configs` | 23 | SSO 单点登录配置 |
| `sticky_bindings` | 11 | 粘性会话绑定 |
| `token_blacklist` | 8 | Token黑名单表 - 存储已注销的JWT Token |
| `usage_daily` | 28 | 用量日聚合 |
| `usage_hourly` | 29 | 用量小时聚合 |
| `usage_record_archives` | 13 | 用量记录归档 |
| `usage_statement_lines` | 33 | 用量结算单明细行 |
| `usage_statements` | 36 | 用量结算单 |
| `user_preferences` | 8 | 用户偏好设置 |
| `users` | 25 | 用户 |
| `model_collections` | 10 | 企业模型集合 |
| `model_collection_sources` | 9 | 集合明确账号来源 |
| `collection_operations` | 9 | 集合幂等操作回执 |
| `collection_aliases` | 11 | 企业调用别名 |
| `quota_eq_rate_catalogs` | 17 | 企业模型原价目录版本 |
| `quota_eq_model_rates` | 12 | 企业模型原币种价格 |
| `quota_eq_valuation_policies` | 8 | 配额等值估值策略 |
| `quota_eq_conversion_rate_versions` | 14 | 配额等值币种折算率版本 |
| `provider_subscription_products` | 15 | 供应商订阅产品 |
| `provider_subscription_product_versions` | 22 | 供应商订阅产品版本 |
| `provider_account_cost_versions` | 27 | 供应商账户成本版本 |
| `provider_account_cost_rate_lines` | 16 | 供应商账户成本费率行 |
| `enterprise_fx_rate_versions` | 15 | 企业汇率版本 |
| `account_window_guardrail_policies` | 16 | 账户窗口护栏策略 |
| `provider_usage_cap_policies` | 16 | 供应商用量封顶策略 |
| `provider_usage_cap_policy_lines` | 8 | 供应商用量封顶策略行 |
| `quota_accounts` | 17 | 额度账户 |
| `quota_cycle_policies` | 22 | 额度周期策略 |
| `quota_cycles` | 20 | 额度周期实例 |
| `quota_cycle_waiting_requests` | 20 | 额度周期排队请求 |
| `quota_reservations` | 34 | 额度预留 |
| `account_window_reservations` | 24 | 账户窗口容量预留 |
| `provider_usage_cap_reservations` | 27 | 供应商用量封顶预留 |
| `provider_usage_cap_projections` | 15 | 供应商用量封顶投影 |
| `usage_records` | 62 | 用量事实记录 |
| `quota_transactions` | 32 | 额度事务 |
| `quota_ledger_entries` | 11 | 额度分录账本 |
| `quota_reservation_events` | 16 | 额度预留事件 |
| `quota_balance_projections` | 14 | 额度余额投影 |
| `quota_assessment_exemption_allocations` | 16 | 额度考核豁免分配 |
| `quota_eq_pricing_rule_versions` | 31 | 配额等值计价规则版本 |
| `subscription_billing_cycles` | 31 | 订阅计费周期 |
| `subscription_cost_periods` | 26 | 订阅成本期间 |
| `usage_cost_entries` | 29 | 用量成本分录 |
| `usage_cost_projections` | 18 | 用量成本投影 |
| `request_cost_projections` | 15 | 请求成本投影 |
| `financial_budget_periods` | 17 | 财务预算期间 |
| `subscription_capacity_cycles` | 20 | 普通订阅容量观测周期 |
| `subscription_capacity_estimates` | 16 | 普通订阅四档容量估算 |
<!-- tables:end -->

## 8. Source map

[Model registry](../../app/domains/__init__.py) · [Domains](../../app/domains/) · [Full SQL](../sql/full/initial_schema.sql) · [Seeds](../sql/seed/)
