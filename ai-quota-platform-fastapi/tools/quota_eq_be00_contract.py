"""Frozen BE-00 decisions for the QUOTA-EQ three-ledger refactor.

This module is intentionally read-only.  It does not import application
services, connect to a database, or mutate release artifacts.  Later backend
tasks use these decisions as the executable hand-off from BE-00.
"""

# 模块说明：实现 quota_eq_be00_contract 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass 依赖，使 quota_eq_be00_contract 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 re 依赖，使 quota_eq_be00_contract 使用标准接口完成其职责
import re

# 装配 Any 依赖，使 quota_eq_be00_contract 使用标准接口完成其职责
from typing import Any


# 准备 BASELINE_COUNTS，作为当前流程的中间状态或输出数据。
BASELINE_COUNTS = {
    "fastapi_routes": 145,
    "authenticated_navigation": 17,
    "vue_files": 49,
    "backend_test_files": 48,
    "orm_tables": 100,
    "ddl_tables": 100,
    "production_seed_tables": 5,
    "frontend_request_calls": 135,
    "frontend_unique_request_calls": 123,
    "schema_contract_required_tables": 66,
}


# 业务意图：One retain/replace/delete decision with an auditable design source.
@dataclass(frozen=True)
class Decision:
    """One retain/replace/delete decision with an auditable design source."""

    # 准备 action，作为当前流程的中间状态或输出数据。
    action: str
    # 准备 target，作为当前流程的中间状态或输出数据。
    target: str | None
    # 准备 reason，作为当前流程的中间状态或输出数据。
    reason: str
    # 准备 design_refs，作为当前流程的中间状态或输出数据。
    design_refs: tuple[str, ...]


# 业务意图：BE-01 Schema contract placeholder for one target table.
@dataclass(frozen=True)
class TargetTableContract:
    """BE-01 Schema contract placeholder for one target table."""

    # 准备 order，作为当前流程的中间状态或输出数据。
    order: int
    # 准备 table，作为当前流程的中间状态或输出数据。
    table: str
    # 准备 action，作为当前流程的中间状态或输出数据。
    action: str
    # 准备 owner，作为当前流程的中间状态或输出数据。
    owner: str
    # 准备 dependencies，作为当前流程的中间状态或输出数据。
    dependencies: tuple[str, ...]
    # 准备 required_columns，作为当前流程的中间状态或输出数据。
    required_columns: tuple[str, ...]
    # 准备 design_refs，作为当前流程的中间状态或输出数据。
    design_refs: tuple[str, ...]


# 准备 DELETE_TABLE_DECISIONS，作为当前流程的中间状态或输出数据。
DELETE_TABLE_DECISIONS = {
    "quota_pools": Decision(
        "delete",
        "quota_accounts/quota_transactions",
        "多单位额度池被单一 QUOTA-EQ 账户和交易替代",
        ("4.1", "5.1", "5.2"),
    ),
    "quota_source_lots": Decision(
        "delete", "quota_transactions", "旧额度来源批次并入 period/manual credit 交易", ("4.1", "5.2")
    ),
    "quota_grants": Decision("delete", "quota_transactions", "grant 分配改为双边 allocation 交易", ("4.1", "5.2")),
    "project_manager_quota_pools": Decision(
        "delete", "quota_accounts(scope_type=project_manager)", "项目经理多单位池改为单一 QUOTA-EQ 账户", ("4.1", "5.1")
    ),
    "budget_accounts": Decision("delete", "quota_accounts", "旧多单位预算账户定义不再保留", ("4.1", "5.1")),
    "quota_reset_policies": Decision(
        "delete", "quota_cycle_policies", "reset 策略改为真实额度周期策略", ("4.1", "5.6")
    ),
    "quota_reset_runs": Decision("delete", "quota_cycles", "reset run 改为可审计额度周期", ("4.1", "5.7")),
    "quota_reset_waiting_requests": Decision(
        "delete", "quota_cycle_waiting_requests", "等待票据改绑 quota cycle", ("4.1", "5.8")
    ),
    "rate_versions": Decision(
        "delete",
        "quota_eq_rate_catalogs/quota_eq_model_rates",
        "企业/项目/供应商覆盖费率被全局标准目录替代",
        ("4.1", "7.3", "7.4"),
    ),
    "account_entitlement_lots": Decision(
        "delete", "account_quota_windows", "手工 entitlement total 不再充当供应容量", ("4.1", "12.1", "12.4")
    ),
    "account_entitlement_ledger": Decision("delete", None, "entitlement 流水体系整体删除", ("4.1", "12.1")),
    "account_entitlement_reservations": Decision(
        "delete", "account_window_reservations", "供应预留统一到窗口预留", ("4.1", "12.1", "12.6")
    ),
    "account_entitlement_balance_projections": Decision(
        "delete", "account_quota_windows", "伪精确 entitlement 余额投影删除", ("4.1", "12.1", "12.4")
    ),
    "account_pool_capacity_projections": Decision(
        "delete", "account-pools availability-summary", "不同单位和 credit_code 不再跨账号求和", ("4.1", "12.4", "14.2")
    ),
    "account_window_limit_policies": Decision(
        "delete", "account_window_guardrail_policies", "通用 limit_value/unit 策略改为窗口 guardrail", ("4.1", "12.5")
    ),
}


# 准备 REPLACE_TABLE_DECISIONS，作为当前流程的中间状态或输出数据。
REPLACE_TABLE_DECISIONS = {
    "enterprises": Decision("replace", "enterprises", "增加本位币、财务时区和成本舍入基础字段", ("4.3", "9.1")),
    "projects": Decision(
        "replace", "projects", "项目经理 parent 不可变并增加 predecessor/successor 关系", ("4.3", "6.3", "D-10")
    ),
    "project_department_allocations": Decision(
        "replace", "project_department_allocations", "删除 quota_account 双向指针，改为账户单向唯一反查", ("4.3", "6.2")
    ),
    "access_keys": Decision(
        "replace", "access_keys", "采用 pending claim、revoking drain 和不可泄露轮换状态机", ("4.3", "6.1")
    ),
    "access_key_issuances": Decision(
        "replace", "access_key_issuances", "授权额度固定为 QUOTA-EQ 并冻结 Key/parent 账户", ("4.3", "6.1")
    ),
    "project_quota_closures": Decision(
        "replace", "project_quota_closures", "关闭目标由固定 parent 推导并增加 draining", ("4.3", "6.3")
    ),
    "project_quota_closure_lines": Decision(
        "replace", "project_quota_closure_lines", "关闭明细固定为 QUOTA-EQ 且逐级 reclaim", ("4.3", "6.3")
    ),
    "provider_models": Decision(
        "replace", "provider_models", "供应目录只聚合展示，集合来源显式引用账号绑定", ("4.3", "7.2", "16.3")
    ),
    "provider_accounts": Decision(
        "replace", "provider_accounts", "supply_type 拆为 availability_mode，成本由版本表拥有", ("4.3", "9.2")
    ),
    "routing_policies": Decision(
        "replace", "routing_policies", "字符串模型替换改为版本化 canonical/provider model 外键", ("7.2", "8.4", "16.3")
    ),
    "account_quota_windows": Decision(
        "replace", "account_quota_windows", "保留 native_resource_code、原始窗口和 reset 边界证据", ("4.3", "12.2")
    ),
    "quota_reservations": Decision(
        "replace", "quota_reservations", "按 Key 唯一 quota_account 重建 QUOTA-EQ 请求预留", ("4.2", "5.4")
    ),
    "quota_ledger_entries": Decision(
        "replace", "quota_ledger_entries", "改为 quota_transaction 下的不可变 QUOTA-EQ 分录", ("4.2", "5.3")
    ),
    "quota_balance_projections": Decision(
        "replace", "quota_balance_projections", "固定 QUOTA-EQ 并由 ledger + reservation events 重建", ("4.2", "5.5")
    ),
    "account_window_reservations": Decision(
        "replace", "account_window_reservations", "固定估算/确认 QUOTA-EQ 并支持 late settlement", ("4.2", "12.6")
    ),
    "gateway_requests": Decision(
        "replace", "gateway_requests", "冻结 received/admitted、catalog、routing 和客户端幂等语义", ("4.3", "8.4", "13")
    ),
    "provider_attempts": Decision(
        "replace",
        "provider_attempts",
        "拆分 prepared/dispatching 边界并冻结模型/成本/unknown usage",
        ("4.3", "8.4", "13"),
    ),
    "usage_records": Decision(
        "replace", "usage_records", "重建为 attempt 级不可变规范用量与 QUOTA-EQ 事实", ("4.2", "8")
    ),
    "provider_statement_items": Decision(
        "replace",
        "costing.provider_statement_items",
        "ORM 所有权迁入 costing，金额不再污染 usage fact",
        ("4.3", "16.2", "16.4"),
    ),
    "reconciliation_batches": Decision(
        "replace", "costing.reconciliation_batches", "对账改为成本域追加调整", ("4.3", "16.2", "16.4")
    ),
    "reconciliation_watermarks": Decision(
        "replace", "costing.reconciliation_watermarks", "对账水位由 costing 拥有", ("4.3", "16.2", "16.4")
    ),
    "reconciliation_matches": Decision(
        "replace",
        "costing.reconciliation_matches",
        "match 引用 usage/cost entries，不回写 usage 成本字段",
        ("4.3", "16.2", "16.4"),
    ),
    "outbox_events": Decision(
        "replace", "outbox_events", "冻结 usage_valued payload/version/hash 与 at-least-once 去重", ("13", "16.2")
    ),
    "usage_hourly": Decision(
        "replace", "usage_hourly", "reference_amount/currency 改为 QUOTA-EQ 与独立成本指标", ("16.5",)
    ),
    "usage_daily": Decision(
        "replace", "usage_daily", "reference_amount/currency 改为 QUOTA-EQ 与独立成本指标", ("16.5",)
    ),
    "project_department_daily": Decision(
        "replace", "project_department_daily", "治理用量与实际成本分栏并支持考核豁免投影", ("16.5",)
    ),
    "usage_statements": Decision("replace", "usage_statements", "报表字段改为 QUOTA-EQ 与独立成本列", ("16.5",)),
    "usage_statement_lines": Decision(
        "replace", "usage_statement_lines", "报表明细字段改为 QUOTA-EQ 与独立成本列", ("16.5",)
    ),
    "usage_record_archives": Decision(
        # 归档与热层共用治理快照字段，旧目录费率快照不再属于当前契约。
        "replace", "usage_record_archives", "归档 schema 使用 governance_pricing_snapshot 且保持事实引用", ("16.5",)
    ),
    "metric_snapshots": Decision("replace", "metric_snapshots", "指标单位增加 QUOTA_EQ 和企业本位币", ("16.5",)),
    "alert_rules": Decision("replace", "alert_rules", "额度、窗口、成本和 liability 告警分离", ("16.5",)),
    "alert_events": Decision("replace", "alert_events", "额度、窗口、成本和 liability 告警分离", ("16.5",)),
}


# 准备 LEGACY_FIELD_DECISIONS，作为当前流程的中间状态或输出数据。
LEGACY_FIELD_DECISIONS = {
    "access_key_issuances": {
        "source_budget_account_id": Decision(
            "replace", "source_quota_account_id", "资金来源改为 quota account", ("6.1",)
        ),
        "allocated_amount": Decision("replace", "allocated_quota_eq", "授权额度固定 QUOTA-EQ", ("6.1",)),
    },
    "access_keys": {
        "rotated_from_id": Decision("delete", None, "轮换不创建第二个逻辑 AccessKey", ("6.1",)),
    },
    "project_department_allocations": {
        "quota_account_id": Decision("delete", None, "删除 allocation/account 双向引用", ("6.2",)),
    },
    "project_quota_closures": {
        "destination_type": Decision("delete", None, "关闭目标由固定 parent 推导", ("6.3", "14.2")),
    },
    "project_quota_closure_lines": {
        "source_budget_account_id": Decision("replace", "source_quota_account_id", "改用 quota account", ("6.3",)),
        "target_budget_account_id": Decision(
            "replace", "target_quota_account_id", "目标固定为 source parent", ("6.3",)
        ),
        "unit": Decision("delete", None, "关闭明细固定 QUOTA-EQ", ("6.3",)),
        "currency": Decision("delete", None, "治理额度不再带货币", ("6.3",)),
        "source_available": Decision("replace", "source_available_quota_eq", "固定 QUOTA-EQ 命名", ("6.3",)),
        "returned_amount": Decision("replace", "returned_quota_eq", "固定 QUOTA-EQ 命名", ("6.3",)),
        "settled_amount": Decision("replace", "settled_quota_eq", "固定 QUOTA-EQ 命名", ("6.3",)),
        "reserved_amount": Decision("replace", "reserved_quota_eq", "固定 QUOTA-EQ 命名", ("6.3",)),
    },
    "provider_accounts": {
        "supply_type": Decision("replace", "availability_mode", "供应可用性与采购成本模式解耦", ("9.2",)),
        "plan_code": Decision(
            "delete", "subscription_product_id", "套餐代码已抽象为供应商订阅产品外键", ("QUOTA-EQ-S6",)
        ),
    },
    "routing_policies": {
        "source_model": Decision("replace", "collection_id", "入口模型改为企业集合外键", ("7.2",)),
        "target_model": Decision("replace", "collection_id", "目标模型使用集合明确账号来源", ("7.2",)),
    },
    "account_window_reservations": {
        "epoch_id": Decision("delete", None, "S5 删除不可靠的窗口 epoch 推导", ("QUOTA-EQ-S5",)),
        "unit": Decision("delete", None, "窗口预留固定 QUOTA-EQ", ("12.6",)),
        "estimated_value": Decision("replace", "estimated_quota_eq", "固定 QUOTA-EQ 命名", ("12.6",)),
        "confirmed_value": Decision("replace", "confirmed_quota_eq", "固定 QUOTA-EQ 命名", ("12.6",)),
        "overrun_value": Decision("replace", "overrun_quota_eq", "固定 QUOTA-EQ 命名", ("12.6",)),
    },
    "account_window_guardrail_policies": {
        "minimum_confidence_score": Decision("delete", None, "S5 删除容量置信度估算", ("QUOTA-EQ-S5",)),
    },
    "quota_cycle_policies": {
        "carryover_mode": Decision("delete", None, "周期额度到期且不结转", ("QUOTA-EQ-S5", "QUOTA-EQ-S6")),
    },
    "quota_reservations": {
        "grant_id": Decision("delete", None, "请求不再按 grant 预留", ("5.4",)),
        "budget_account_id": Decision("replace", "quota_account_id", "请求只预留 Key 唯一账户", ("5.4",)),
        "unit": Decision("delete", None, "治理预留固定 QUOTA-EQ", ("5.4",)),
        "amount": Decision("replace", "estimated_quota_eq/authorized_quota_eq", "区分首估与累计授权", ("5.4",)),
    },
    "quota_ledger_entries": {
        "entry_id": Decision("delete", None, "交易业务号上移 quota_transactions", ("5.2", "5.3")),
        "idempotency_key": Decision("delete", None, "幂等键上移 quota_transactions", ("5.2", "5.3")),
        "budget_account_id": Decision("replace", "quota_account_id", "改用 quota account", ("5.3",)),
        "grant_id": Decision("delete", None, "grant 体系删除", ("5.3",)),
        "source_lot_id": Decision("delete", None, "source lot 体系删除", ("5.3",)),
        "reservation_id": Decision("delete", None, "关联上移 quota_transactions", ("5.3",)),
        "usage_record_id": Decision("delete", None, "关联上移 quota_transactions", ("5.3",)),
        "request_id": Decision("delete", None, "关联上移 quota_transactions", ("5.3",)),
        "entry_type": Decision("delete", None, "交易类型由 quota_transactions 拥有", ("5.3",)),
        "unit": Decision("delete", None, "分录固定 QUOTA-EQ", ("5.3",)),
        "amount": Decision("replace", "quota_eq_amount", "固定 QUOTA-EQ 命名", ("5.3",)),
        "reversal_of_id": Decision("delete", None, "反转关系上移 quota_transactions", ("5.3",)),
    },
    "quota_balance_projections": {
        "budget_account_id": Decision("replace", "quota_account_id", "改用 quota account", ("5.5",)),
        "unit": Decision("delete", None, "投影固定 QUOTA-EQ", ("5.5",)),
        "opening_balance": Decision("delete", None, "改为 ledger 累计重放", ("5.5",)),
        "credits": Decision("replace", "credited_quota_eq", "固定 QUOTA-EQ 命名", ("5.5",)),
        "settled_debits": Decision("replace", "debited_quota_eq", "固定 QUOTA-EQ 命名", ("5.5",)),
        "reversals": Decision("delete", None, "反转已包含在不可变 ledger 净额", ("5.5",)),
        "confirmed_balance": Decision("delete", None, "删除旧通用余额命名", ("5.5",)),
        "reserved": Decision("replace", "reserved_quota_eq", "由 reservation events 重放", ("5.5",)),
        "available_balance": Decision("replace", "available_quota_eq", "允许负余额并固定 QUOTA-EQ", ("5.5",)),
        "as_of_event_id": Decision("replace", "last_reservation_event_id", "增加独立预留事件水位", ("5.5",)),
    },
    "gateway_requests": {
        "idempotency_key": Decision(
            "replace", "client_idempotency_key", "区分服务端 request_id 与客户端幂等键", ("8.4",)
        ),
        "api_key_id": Decision("replace", "access_key_id", "治理访问 Key 命名统一", ("8.4", "20")),
        "requested_model": Decision(
            "replace", "requested_model_raw", "保留客户端原始模型名并冻结 canonical identity", ("8.4",)
        ),
        "started_at": Decision("replace", "received_at/admitted_at", "拆分接收与成功 admission 数据库时间", ("8.4",)),
    },
    "provider_attempts": {
        "requested_model": Decision(
            "replace", "served/valuation model identities", "attempt 冻结 served/valuation 模型", ("8.4",)
        ),
        "upstream_model": Decision("replace", "upstream_reported_model", "仅保存上游响应证据", ("8.4",)),
        "pricing_model": Decision("delete", None, "计价模型固定为 requested canonical model", ("8.4", "D-02")),
        "input_tokens": Decision(
            "replace", "raw_usage_snapshot/raw_input_tokens", "attempt 标量只作原始证据", ("8.1", "8.4")
        ),
        "output_tokens": Decision(
            "replace", "raw_usage_snapshot/raw_output_tokens", "attempt 标量只作原始证据", ("8.1", "8.4")
        ),
        "cache_read_tokens": Decision(
            "replace", "raw_usage_snapshot/raw_cache_read_tokens", "attempt 标量只作原始证据", ("8.1", "8.4")
        ),
        "cache_creation_tokens": Decision(
            "replace", "raw_usage_snapshot/raw_cache_creation_tokens", "attempt 标量只作原始证据", ("8.1", "8.4")
        ),
        "reasoning_tokens": Decision(
            "replace", "raw_usage_snapshot/raw_reasoning_tokens", "attempt 标量只作原始证据", ("8.1", "8.4")
        ),
        "usage_raw": Decision("replace", "raw_usage_snapshot", "冻结最小原始用量快照", ("8.4",)),
        "started_at": Decision(
            "replace", "prepared_at/dispatch_started_at", "拆分可安全恢复与可能已发网边界", ("8.4",)
        ),
    },
    "usage_records": {
        "successful_attempt_id": Decision(
            "replace", "provider_attempt_id", "partial/failed-post-first-byte attempt 也可形成事实", ("8.1",)
        ),
        "api_key_id": Decision("replace", "access_key_id", "治理访问 Key 命名统一", ("8.1", "20")),
        "requested_model": Decision("replace", "requested_model_raw", "保留客户端原始模型名", ("8.3",)),
        "upstream_model": Decision("replace", "served_collection_id", "供应模型身份改为冻结外键", ("8.3",)),
        "pricing_model": Decision(
            "replace", "valuation_model_id", "计价模型固定 requested canonical model", ("8.3", "D-02")
        ),
        "rate_version_id": Decision("replace", "quota_eq_rate_catalog_id", "旧混合费率版本删除", ("8.2",)),
        "rate_snapshot": Decision("delete", None, "旧混合快照不得原样改名复用", ("8.2", "附录B")),
        "matched_rule_id": Decision("delete", None, "标准目录不再按覆盖规则命中", ("8.2",)),
        "rate_policy": Decision("delete", None, "旧多策略计价删除", ("8.2",)),
        "rate_currency": Decision("delete", None, "QUOTA-EQ 参考货币固定 USD", ("8.2",)),
        # 旧按维度金额列迁入冻结治理证据；本表只记录当前字段归属映射。
        "input_rate": Decision("delete", None, "费率进入 governance_pricing_snapshot", ("8.2",)),
        "output_rate": Decision("delete", None, "费率进入 governance_pricing_snapshot", ("8.2",)),
        "cache_read_rate": Decision("delete", None, "费率进入 governance_pricing_snapshot", ("8.2",)),
        "cache_creation_rate": Decision("delete", None, "费率进入 governance_pricing_snapshot", ("8.2",)),
        "reasoning_rate": Decision("delete", None, "费率进入 governance_pricing_snapshot", ("8.2",)),
        "per_request_rate": Decision("delete", None, "费率进入 governance_pricing_snapshot", ("8.2",)),
        "reference_amount": Decision("replace", "quota_eq_amount", "标准价值统一命名 QUOTA-EQ", ("8.2", "8.3")),
        "supply_type": Decision("delete", None, "供应方式不再决定治理计价", ("8.2",)),
        "budget_policy": Decision("delete", None, "治理额度不再有多单位预算策略", ("8.2",)),
        "window_token_formula_version": Decision("delete", None, "窗口估算不进入 usage 标准价值事实", ("8.2",)),
        "upstream_observed_amount": Decision("delete", None, "上游金额移入 costing", ("8.2",)),
        "upstream_confirmed_amount": Decision("delete", None, "上游金额移入 costing", ("8.2",)),
        "rounding_adjustment": Decision("delete", None, "成本舍入移入 costing snapshot", ("8.2",)),
        "upstream_currency": Decision("delete", None, "上游币种移入 costing", ("8.2",)),
        "upstream_observed_source": Decision("delete", None, "上游金额证据移入 costing", ("8.2",)),
        "upstream_observed_at": Decision("delete", None, "上游金额证据移入 costing", ("8.2",)),
        "upstream_confirmed_at": Decision("delete", None, "上游金额证据移入 costing", ("8.2",)),
        "confirmed_statement_item_id": Decision("delete", None, "statement 关联移入 costing", ("8.2",)),
        "reconciliation_status": Decision("delete", None, "对账状态移入成本投影", ("8.2",)),
        "match_quality": Decision("delete", None, "对账匹配质量移入 costing", ("8.2",)),
    },
    "reconciliation_matches": {
        "adjustment_usage_record_id": Decision(
            "replace",
            "usage_cost_entry_id/cost adjustment reference",
            "账单差额不得伪造 usage_record",
            ("10.2", "16.4"),
        ),
    },
    "usage_hourly": {
        "reference_amount": Decision("replace", "quota_eq_amount", "治理聚合固定 QUOTA-EQ", ("16.5",)),
        "currency": Decision("delete", None, "治理聚合不再按货币分组", ("16.5",)),
    },
    "usage_daily": {
        "reference_amount": Decision("replace", "quota_eq_amount", "治理聚合固定 QUOTA-EQ", ("16.5",)),
        "currency": Decision("delete", None, "治理聚合不再按货币分组", ("16.5",)),
    },
    "usage_statements": {
        "reference_amount": Decision("replace", "quota_eq_amount", "治理报表固定 QUOTA-EQ", ("16.5",)),
        "currency": Decision("delete", None, "治理报表不再按货币分组", ("16.5",)),
    },
    "usage_statement_lines": {
        "reference_amount": Decision("replace", "quota_eq_amount", "治理报表固定 QUOTA-EQ", ("16.5",)),
        "currency": Decision("delete", None, "治理报表不再按货币分组", ("16.5",)),
    },
}


# 业务意图：为维护工具提供 方法 _target 的输入处理、校验或结果生成。
def _target(
    order: int,
    table: str,
    action: str,
    owner: str,
    dependencies: tuple[str, ...],
    required_columns: tuple[str, ...],
    design_refs: tuple[str, ...],
) -> TargetTableContract:
    """为维护工具提供 方法 _target 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return TargetTableContract(order, table, action, owner, dependencies, required_columns, design_refs)


# 准备 TARGET_SCHEMA_CONTRACTS，作为当前流程的中间状态或输出数据。
TARGET_SCHEMA_CONTRACTS = (
    # 企业集合替换公共身份/人工画像，别名与账号来源分别保持企业约束。
    _target(1, "model_collections", "add", "accounting.rate_models", ("enterprises",),
            ("id", "enterprise_id", "code", "display_name", "status"), ("collections",)),
    _target(2, "model_collection_sources", "add", "accounting.rate_models",
            ("model_collections", "provider_account_models"),
            ("id", "enterprise_id", "collection_id", "account_model_binding_id", "endpoint_identity", "status"),
            ("collections",)),
    _target(3, "collection_operations", "add", "accounting.rate_models", ("model_collections",),
            ("id", "enterprise_id", "collection_id", "idempotency_key", "request_digest", "result"), ("collections",)),
    _target(4, "collection_aliases", "add", "accounting.rate_models", ("model_collections",),
            ("id", "enterprise_id", "collection_id", "alias", "normalized_alias"), ("collections",)),
    _target(
        5,
        "quota_eq_rate_catalogs",
        "add",
        "accounting.rate_models",
        ("enterprises",),
        (
            "id",
            "enterprise_id",
            "catalog_code",
            "quota_eq_currency",
            "version_no",
            "source_type",
            "status",
            "effective_from",
            "effective_to",
            "checksum",
        ),
        ("4.4", "7.3"),
    ),
    _target(
        6,
        "quota_eq_model_rates",
        "add",
        "accounting.rate_models",
        ("enterprises", "model_collections", "quota_eq_rate_catalogs"),
        (
            "id",
            "enterprise_id",
            "catalog_id",
            "collection_id",
            "service_tier",
            "usage_dimension",
            "quantity_unit",
            "unit_size",
            # 模型目录保留原币种金额，内部额度折算不落入基础价格列。
            "price_amount",
            "currency",
        ),
        ("4.4", "7.4", "附录A"),
    ),
    _target(
        7,
        "quota_eq_valuation_policies",
        "add",
        "accounting.valuation_models",
        (),
        ("id", "quota_eq_currency", "locked_at", "locked_reason", "updated_by_user_id"),
        ("QUOTA-EQ-S6",),
    ),
    _target(
        8,
        "quota_eq_conversion_rate_versions",
        "add",
        "accounting.valuation_models",
        ("quota_eq_valuation_policies",),
        (
            "id",
            "source_currency",
            "quota_eq_currency",
            "version_no",
            "rate",
            "status",
            "effective_from",
            "effective_to",
            "checksum",
        ),
        ("QUOTA-EQ-S6",),
    ),
    _target(
        9,
        "provider_subscription_products",
        "add",
        "supply.subscription_models",
        ("providers",),
        (
            "id",
            "enterprise_id",
            "scope",
            "scope_key",
            "provider_id",
            "provider_scope_key",
            "code",
            "name",
            "builtin_product_code",
            "status",
        ),
        ("QUOTA-EQ-S6",),
    ),
    _target(
        10,
        "provider_subscription_product_versions",
        "add",
        "supply.subscription_models",
        ("quota_eq_conversion_rate_versions", "provider_subscription_products"),
        (
            "id",
            "enterprise_id",
            "scope",
            "scope_key",
            "product_id",
            "provider_id",
            "version_no",
            "subscription_amount",
            "payment_currency",
            "billing_interval",
            "status",
            "checksum",
        ),
        ("QUOTA-EQ-S6",),
    ),
    _target(
        11,
        "provider_account_cost_versions",
        "add",
        "costing.models",
        ("provider_subscription_product_versions",),
        (
            "id",
            "enterprise_id",
            "provider_account_id",
            "subscription_product_version_id",
            "version_no",
            "cost_mode",
            "pricing_strategy",
            "effective_from",
            "effective_to",
            "status",
            "formula_version",
        ),
        ("4.4", "9.3", "QUOTA-EQ-S6"),
    ),
    _target(
        12,
        "provider_account_cost_rate_lines",
        "add",
        "costing.models",
        ("provider_account_cost_versions",),
        (
            "id",
            "enterprise_id",
            "cost_version_id",
            "provider_model_id",
            "service_tier",
            "usage_dimension",
            "quantity_unit",
            "unit_size",
            "settlement_unit_rate",
        ),
        ("4.4", "9.4"),
    ),
    _target(
        13,
        "enterprise_fx_rate_versions",
        "add",
        "costing.models",
        (),
        (
            "id",
            "enterprise_id",
            "version_no",
            "from_currency",
            "to_currency",
            "rate",
            "effective_from",
            "effective_to",
            "status",
        ),
        ("4.4", "9.5"),
    ),
    _target(
        14,
        "account_window_guardrail_policies",
        "add",
        "supply.models",
        (),
        (
            "id",
            "enterprise_id",
            "account_id",
            "window_type",
            "enabled",
            "reserve_mode",
            "native_balance_floor",
            "native_balance_unit",
            "safety_ratio",
            "fallback_only",
        ),
        ("4.4", "12.5"),
    ),
    _target(
        15,
        "provider_usage_cap_policies",
        "add",
        "supply.models",
        (),
        ("id", "enterprise_id", "scope_type", "scope_id", "version_no", "status", "unlisted_provider_mode", "checksum"),
        ("4.4", "12.7"),
    ),
    _target(
        16,
        "provider_usage_cap_policy_lines",
        "add",
        "supply.models",
        ("provider_usage_cap_policies",),
        ("id", "enterprise_id", "policy_id", "provider_id", "ratio"),
        ("4.4", "12.7"),
    ),
    _target(
        17,
        "quota_accounts",
        "add",
        "governance.models",
        (),
        ("id", "enterprise_id", "code", "name", "scope_type", "subject_key", "parent_quota_account_id", "status"),
        ("4.4", "5.1"),
    ),
    _target(
        18,
        "quota_cycle_policies",
        "add",
        "governance.models",
        ("quota_accounts",),
        (
            "id",
            "enterprise_id",
            "quota_account_id",
            "funding_quota_account_id",
            "period_type",
            "timezone",
            "allocation_quota_eq",
            "queue_enabled",
            "enabled",
        ),
        ("4.4", "5.6"),
    ),
    _target(
        19,
        "quota_cycles",
        "add",
        "governance.models",
        ("quota_accounts", "quota_cycle_policies"),
        (
            "id",
            "enterprise_id",
            "policy_id",
            "quota_account_id",
            "cycle_key",
            "period_start",
            "period_end",
            "status",
            "reservation_liability_quota_eq",
        ),
        ("4.4", "5.7"),
    ),
    _target(
        20,
        "quota_cycle_waiting_requests",
        "add",
        "governance.models",
        ("quota_accounts", "quota_cycles"),
        (
            "id",
            "enterprise_id",
            "quota_cycle_id",
            "request_id",
            "access_key_id",
            "quota_account_id",
            "sequence_no",
            "state",
            "deadline_at",
        ),
        ("4.4", "5.8"),
    ),
    _target(
        21,
        "quota_reservations",
        "rebuild",
        "governance.models",
        ("model_collections", "quota_accounts", "quota_cycles", "quota_eq_rate_catalogs"),
        (
            "id",
            "enterprise_id",
            "request_id",
            "quota_account_id",
            "access_key_id",
            "quota_cycle_id",
            # 预留必须关联具体尝试的规则身份，不再按旧目录 ID 预留。
            "pricing_rule_id",
            "pricing_rule_checksum",
            "requested_collection_id",
            "estimated_quota_eq",
            "authorized_quota_eq",
            "settled_quota_eq",
            "remaining_reserved_quota_eq",
            "status",
        ),
        ("4.2", "5.4"),
    ),
    _target(
        22,
        "account_window_reservations",
        "rebuild",
        "supply.models",
        ("account_window_guardrail_policies",),
        (
            "id",
            "enterprise_id",
            "scope",
            "scope_key",
            "account_id",
            "policy_id",
            "request_id",
            "attempt_no",
            "window_type",
            "estimated_quota_eq",
            "confirmed_quota_eq",
            "overrun_quota_eq",
            "status",
        ),
        ("4.2", "12.6"),
    ),
    _target(
        23,
        "provider_usage_cap_reservations",
        "add",
        "supply.models",
        ("provider_usage_cap_policies", "quota_cycles"),
        (
            "id",
            "enterprise_id",
            "access_key_id",
            "quota_cycle_id",
            "provider_id",
            "request_id",
            "attempt_no",
            "policy_id",
            "authorized_quota_eq",
            "settled_quota_eq",
            "released_quota_eq",
            "overrun_quota_eq",
            "status",
        ),
        ("4.4", "12.7"),
    ),
    _target(
        24,
        "provider_usage_cap_projections",
        "add",
        "supply.models",
        ("provider_usage_cap_policies", "quota_cycles"),
        (
            "id",
            "enterprise_id",
            "access_key_id",
            "quota_cycle_id",
            "provider_id",
            "settled_quota_eq",
            "inflight_quota_eq",
            "regular_cap_quota_eq",
            "effective_cap_quota_eq",
        ),
        ("4.4", "12.7"),
    ),
    _target(
        25,
        "usage_records",
        "rebuild",
        "accounting.models",
        ("model_collections", "quota_reservations", "quota_eq_rate_catalogs"),
        (
            "id",
            "enterprise_id",
            "request_id",
            "provider_attempt_id",
            "accounting_kind",
            "fact_key",
            "fact_payload_hash",
            "access_key_id",
            "requested_collection_id",
            "served_collection_id",
            "valuation_model_id",
            "quota_eq_rate_catalog_id",
            "quota_eq_amount",
            "raw_usage_snapshot",
            "normalized_quantity_snapshot",
            "usage_normalization_version",
            "valuation_formula_version",
            "quota_reservation_id",
            "accounted_at",
        ),
        ("4.2", "8"),
    ),
    _target(
        26,
        "quota_transactions",
        "add",
        "governance.models",
        ("quota_accounts", "quota_cycles", "quota_reservations", "usage_records"),
        (
            "id",
            "enterprise_id",
            "transaction_no",
            "idempotency_key",
            "payload_hash",
            "transaction_type",
            "source_quota_account_id",
            "target_quota_account_id",
            "quota_eq_amount",
            "usage_record_id",
            "reservation_id",
            "occurred_at",
        ),
        ("4.4", "5.2"),
    ),
    _target(
        27,
        "quota_ledger_entries",
        "rebuild",
        "governance.models",
        ("quota_accounts", "quota_transactions"),
        (
            "id",
            "enterprise_id",
            "transaction_id",
            "quota_account_id",
            "entry_no",
            "direction",
            "quota_eq_amount",
            "occurred_at",
        ),
        ("4.2", "5.3"),
    ),
    _target(
        28,
        "quota_reservation_events",
        "add",
        "governance.models",
        ("quota_reservations", "quota_transactions", "usage_records"),
        (
            "id",
            "enterprise_id",
            "reservation_id",
            "event_key",
            "payload_hash",
            "event_type",
            "reserved_delta_quota_eq",
            "settled_delta_quota_eq",
            "usage_record_id",
            "quota_transaction_id",
            "occurred_at",
        ),
        ("4.4", "5.4.1"),
    ),
    _target(
        29,
        "quota_balance_projections",
        "rebuild",
        "governance.models",
        ("quota_accounts", "quota_ledger_entries", "quota_reservation_events"),
        (
            "id",
            "enterprise_id",
            "quota_account_id",
            "credited_quota_eq",
            "debited_quota_eq",
            "reserved_quota_eq",
            "available_quota_eq",
            "overdrawn",
            "last_ledger_entry_id",
            "last_reservation_event_id",
        ),
        ("4.2", "5.5"),
    ),
    _target(
        30,
        "quota_assessment_exemption_allocations",
        "add",
        "governance.models",
        ("provider_usage_cap_reservations", "quota_cycles", "quota_transactions", "usage_records"),
        (
            "id",
            "enterprise_id",
            "exemption_transaction_id",
            "access_key_id",
            "quota_cycle_id",
            "usage_record_id",
            "candidate_exempt_quota_eq",
            "allocated_exempt_quota_eq",
            "allocation_ratio",
            "formula_version",
        ),
        ("4.4", "5.2.1"),
    ),
    _target(
        31,
        "quota_eq_pricing_rule_versions",
        "add",
        "accounting.pricing_models",
        ("providers", "provider_accounts", ),
        (
            "id",
            "enterprise_id",
            "provider_id",
            "provider_account_id",
            "scope_type",
            # 供应商不可变规则头内嵌日历，基础单价由企业原价目录维护。
            "payg_schedule",
            "version_no",
            "pricing_mode",
            "native_unit_kind",
            "native_unit_code",
            "native_to_quota_eq_rate",
            "effective_from",
            "effective_to",
            "status",
            "checksum",
        ),
        ("QUOTA-EQ-S1", "QUOTA-EQ-S6"),
    ),
    _target(
        34,
        "subscription_billing_cycles",
        "add",
        "costing.models",
        (
            "enterprise_fx_rate_versions",
            "provider_account_cost_versions",
            "provider_subscription_product_versions",

        ),
        (
            "id",
            "enterprise_id",
            "provider_account_id",
            "cost_version_id",
            "subscription_product_version_id",
            "cycle_no",
            "period_start",
            "period_end",
            "base_fee_amount",
            "total_usage_quota_eq",
            "allocated_base_cost",
            "idle_base_cost",
            "status",
        ),
        ("4.4", "10.1", "QUOTA-EQ-S6"),
    ),
    _target(
        36,
        "subscription_cost_periods",
        "add",
        "costing.models",
        ("enterprise_fx_rate_versions", "provider_account_cost_versions", "subscription_billing_cycles"),
        (
            "id",
            "enterprise_id",
            "subscription_cycle_id",
            "period_no",
            "cost_version_id",
            "period_start",
            "period_end",
            "recognition_base_amount",
            "total_usage_quota_eq",
            "allocated_base_cost",
            "idle_base_cost",
            "status",
        ),
        ("4.4", "10.1.2", "D-09"),
    ),
    _target(
        37,
        "usage_cost_entries",
        "add",
        "costing.models",
        (
            "enterprise_fx_rate_versions",
            "provider_account_cost_versions",
            "subscription_billing_cycles",
            "subscription_cost_periods",
            "usage_records",
        ),
        (
            "id",
            "entry_id",
            "enterprise_id",
            "idempotency_key",
            "payload_hash",
            "usage_record_id",
            "provider_account_id",
            "cost_version_id",
            "entry_type",
            "direction",
            "settlement_amount",
            "settlement_currency",
            "base_amount",
            "base_currency",
            "calculation_snapshot",
            "occurred_at",
        ),
        ("4.4", "10.2"),
    ),
    _target(
        38,
        "usage_cost_projections",
        "add",
        "costing.models",
        ("usage_cost_entries", "usage_records"),
        (
            "id",
            "enterprise_id",
            "usage_record_id",
            "provider_account_id",
            "cost_mode",
            "base_currency",
            "recognized_base_cost",
            "statement_confirmed_base_cost",
            "costing_status",
        ),
        ("4.4", "10.3"),
    ),
    _target(
        39,
        "request_cost_projections",
        "add",
        "costing.models",
        ("usage_cost_projections",),
        (
            "id",
            "enterprise_id",
            "request_id",
            "base_currency",
            "recognized_base_cost",
            "statement_confirmed_base_cost",
            "costing_status",
            "reconciliation_status",
        ),
        ("4.4", "10.4"),
    ),
    _target(
        40,
        "financial_budget_periods",
        "add",
        "costing.models",
        (),
        (
            "id",
            "enterprise_id",
            "scope_type",
            "scope_key",
            "period_start",
            "period_end",
            "base_currency",
            "planned_amount",
            "warning_ratio",
            "status",
        ),
        ("4.4", "10.5"),
    ),
)


# 普通订阅的观测表独立于原生计费账本，追加序号以保留历史契约身份。
TARGET_SCHEMA_CONTRACTS += (
    _target(
        41, "subscription_capacity_cycles", "add", "supply.capacity_models",
        ("provider_accounts", "subscription_billing_cycles"),
        ("id", "enterprise_id", "account_id", "subscription_cycle_id", "source_id", "source_version",
         "baseline_observation_id", "baseline_observed_at", "baseline_remaining", "total_native", "highest_band", "status"),
        ("1.12.3",),
    ),
    _target(
        42, "subscription_capacity_estimates", "add", "supply.capacity_models",
        ("subscription_capacity_cycles",),
        ("id", "enterprise_id", "cycle_id", "threshold_percent", "observation_id", "observed_at",
         "sample_native", "sample_quota_eq", "estimated_total_quota_eq", "pending_attempts", "status"),
        ("1.12.3",),
    ),
)

# 准备 EXCLUDED_TARGET_TABLES，作为当前流程的中间状态或输出数据。
EXCLUDED_TARGET_TABLES = {
    "subscription_cost_segments": ("D-03=A", "10.1.1", "20"),
}


# 准备 DELETE_ROUTE_DECISIONS，作为当前流程的中间状态或输出数据。
DELETE_ROUTE_DECISIONS = {
    ("GET", "/metrics"): Decision(
        "delete",
        None,
        "Prometheus monitoring and the /metrics endpoint were intentionally removed",
        ("11ba413",),
    ),
    ("GET", "/api/v1/quota-pools"): Decision("delete", None, "旧 quota pool 管理能力明确删除", ("14.2", "15.1")),
    ("POST", "/api/v1/quota-pools"): Decision("delete", None, "旧 quota pool 管理能力明确删除", ("14.2", "15.1")),
    ("GET", "/api/v1/quota-source-lots"): Decision("delete", None, "旧 source lot 管理能力明确删除", ("14.2", "15.1")),
    ("POST", "/api/v1/quota-source-lots"): Decision("delete", None, "旧 source lot 管理能力明确删除", ("14.2", "15.1")),
    ("GET", "/api/v1/quota-grants"): Decision("delete", None, "旧 grant 管理能力明确删除", ("14.2", "15.1")),
    ("POST", "/api/v1/quota-grants"): Decision("delete", None, "旧 grant 管理能力明确删除", ("14.2", "15.1")),
    ("POST", "/api/v1/budget-accounts"): Decision(
        "delete", None, "不再允许通用多单位 budget account 创建", ("14.2", "5.1")
    ),
}


# 准备 REPLACE_ROUTE_DECISIONS，作为当前流程的中间状态或输出数据。
REPLACE_ROUTE_DECISIONS = {
    ("GET", "/api/v1/alerts"): Decision(
        "replace",
        "/api/v1/enterprise-alerting/events + /api/v1/enterprise-alerting/inbox",
        "旧通用告警列表已由企业内置场景事件与个人收件箱替代",
        ("alerting-v2", "PARITY"),
    ),
    ("POST", "/api/v1/alerts/{alert_id}/ack"): Decision(
        "replace",
        "/api/v1/enterprise-alerting/inbox/{item_id}/read",
        "旧告警确认动作已收敛为租户隔离的个人收件箱已读状态",
        ("alerting-v2", "PARITY"),
    ),
    ("POST", "/api/v1/alerts/{alert_id}/resolve"): Decision(
        "replace",
        "enterprise alert evaluator lifecycle",
        "旧人工解决接口已由内置场景评估器管理事件生命周期",
        ("alerting-v2", "PARITY"),
    ),
    ("GET", "/api/v1/balances"): Decision(
        "replace", "/api/v1/quota-accounts/{id}/balance", "旧通用余额查询改为 quota account balance", ("14.3",)
    ),
    ("GET", "/api/v1/budget-accounts"): Decision(
        "replace", "/api/v1/quota-accounts", "旧 budget account 列表改为 quota account", ("14.3",)
    ),
    ("GET", "/api/v1/rates"): Decision(
        "replace", "/api/v1/quota-eq-rate-catalogs", "旧混合费率列表改为全局 QUOTA-EQ 目录", ("14.2", "14.4")
    ),
    ("POST", "/api/v1/rates"): Decision(
        "replace", "/api/v1/quota-eq-rate-catalogs + /rates", "旧混合费率创建改为目录版本发布", ("14.2", "14.4")
    ),
    ("GET", "/api/v1/account-pools/{pool_id}/capacity"): Decision(
        "replace",
        "/api/v1/account-pools/{pool_id}/availability-summary",
        "跨单位容量合计改为可调度账号与窗口健康摘要",
        ("14.1", "14.2"),
    ),
    ("POST", "/api/v1/projects/{project_id}/close-to-manager"): Decision(
        "replace", "/api/v1/projects/{project_id}/close", "关闭目标由冻结 parent 推导", ("14.2", "14.3")
    ),
    ("POST", "/api/v1/projects/{project_id}/close-to-enterprise"): Decision(
        "replace", "/api/v1/projects/{project_id}/close", "关闭目标由冻结 parent 推导", ("14.2", "14.3")
    ),
    ("GET", "/api/v1/quota-reset-policies"): Decision(
        "replace", "/api/v1/quota-cycle-policies", "reset policy 改为 cycle policy", ("14.3",)
    ),
    ("POST", "/api/v1/quota-reset-policies"): Decision(
        "replace", "/api/v1/quota-cycle-policies", "reset policy 改为 cycle policy", ("14.3",)
    ),
    ("GET", "/api/v1/quota-reset-runs"): Decision(
        "replace", "/api/v1/quota-cycles", "reset run 改为 quota cycle", ("14.3",)
    ),
    ("GET", "/api/v1/quota-reset-runs/{run_id}/waiting-requests"): Decision(
        "replace", "/api/v1/quota-cycle-waiting-requests", "等待票据改绑 quota cycle", ("14.3",)
    ),
    ("POST", "/api/v1/quota-resets"): Decision(
        "replace", "/api/v1/quota-cycles/{id}/close", "通用 reset 命令改为周期关闭", ("14.3",)
    ),
    ("GET", "/api/v1/provider-accounts/{account_id}/quota"): Decision(
        "replace", "/api/v1/provider-accounts/{id}/quota-windows", "账号 quota 改为上游原始窗口事实", ("14.1", "14.5")
    ),
    ("PUT", "/api/v1/provider-accounts/{account_id}/window-policies"): Decision(
        "replace",
        "/api/v1/provider-accounts/{id}/window-guardrail-policies",
        "旧 window limit policy 改为 guardrail",
        ("14.1",),
    ),
    ("GET", "/api/v1/dashboard/overview"): Decision(
        "replace", "/api/v1/dashboard/overview", "返回 governance_usage 与 actual_cost 两个命名空间", ("16.2",)
    ),
    ("POST", "/api/v1/management/provider-models/sync"): Decision(
        "replace",
        "/api/v1/management/provider-models/sync",
        "同步结果必须绑定 immutable provider model 与 canonical mapping",
        ("7.2", "16.3"),
    ),
}


# 准备 RETAIN_ROUTE_OVERRIDES，作为当前流程的中间状态或输出数据。
RETAIN_ROUTE_OVERRIDES = {
    ("DELETE", "/api/v1/provider-accounts/{account_id}/oauth/chatgpt"),
    ("POST", "/api/v1/provider-accounts/{account_id}/oauth/chatgpt/flows"),
    ("POST", "/api/v1/provider-accounts/{account_id}/oauth/chatgpt/verify"),
    ("DELETE", "/api/v1/provider-oauth-flows/{flow_id}"),
    ("GET", "/api/v1/provider-oauth-flows/{flow_id}"),
    ("POST", "/api/v1/provider-oauth-flows/{flow_id}/complete"),
    ("POST", "/api/v1/provider-oauth-flows/{flow_id}/poll"),
    ("GET", "/api/v1/provider-oauth/callback/chatgpt"),
    ("GET", "/api/v1/provider-oauth/callback/chatgpt/result"),
}


# 准备 REPLACE_ROUTE_PREFIXES，作为当前流程的中间状态或输出数据。
REPLACE_ROUTE_PREFIXES = (
    ("/api/v1/model-provider-center", ("14.1", "16.3"), "企业模型详情聚合供应商账号覆盖与价格"),
    ("/api/v1/access-key-issuances", ("6.1", "14.1"), "Key 授权改为 QUOTA-EQ 账户原子分配与领取状态机"),
    ("/api/v1/access-keys", ("6.1", "14.1"), "Key 生命周期改为 pending claim/revoking/revoked"),
    ("/api/v1/account-pools", ("14.1", "16.3"), "号池接口迁入 supply 并改用可用性摘要"),
    ("/api/v1/provider-accounts", ("9.2", "14.1", "14.6"), "账号接口采用 availability mode 与独立成本版本"),
    ("/api/v1/provider-usage-cap-", ("12.7", "14.1", "14.5"), "供应商使用占比策略按版本、继承链与周期投影重构"),
    ("/api/v1/provider-quota-", ("12", "14.1"), "供应 quota 能力按原始窗口和 guardrail 重构"),
    ("/api/v1/providers", ("14.1", "16.3"), "供应商接口迁入 supply 领域"),
    ("/api/v1/projects", ("6.2", "6.3", "14.3"), "项目资金链固定 QUOTA-EQ、固定 parent 和 successor 规则"),
    ("/api/v1/analytics", ("15.4", "15.5", "16.5"), "分析接口分离 QUOTA-EQ 与实际成本并执行字段脱敏"),
    ("/api/v1/usage", ("8", "15.5", "16.2"), "用量接口改为 request/attempt/fact 与成本投影"),
    ("/api/v1/reconciliation", ("10.2", "14.6", "16.4"), "对账接口迁入 costing 并只追加成本调整"),
    ("/v1/", ("13", "20"), "网关入口保留路径但执行 canonical model、QUOTA-EQ 和 attempt 状态机"),
)


# 业务意图：为维护工具提供 方法 classify_table 的输入处理、校验或结果生成。
def classify_table(table: str) -> Decision:
    """为维护工具提供 方法 classify_table 的输入处理、校验或结果生成。"""
    # 根据 table in DELETE_TABLE_DECISIONS 选择对应业务分支。
    if table in DELETE_TABLE_DECISIONS:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return DELETE_TABLE_DECISIONS[table]
    # 根据 table in REPLACE_TABLE_DECISIONS 选择对应业务分支。
    if table in REPLACE_TABLE_DECISIONS:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return REPLACE_TABLE_DECISIONS[table]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Decision("retain", table, "不在本次明确删除/重建范围，保持现有能力并仅做必要引用适配", ("4.3", "20"))


# 业务意图：为维护工具提供 方法 classify_route 的输入处理、校验或结果生成。
def classify_route(method: str, path: str) -> Decision:
    """为维护工具提供 方法 classify_route 的输入处理、校验或结果生成。"""
    # 准备 key，作为当前流程的中间状态或输出数据。
    key = (method.upper(), path)
    # 根据 key in DELETE_ROUTE_DECISIONS 选择对应业务分支。
    if key in DELETE_ROUTE_DECISIONS:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return DELETE_ROUTE_DECISIONS[key]
    # 根据 key in REPLACE_ROUTE_DECISIONS 选择对应业务分支。
    if key in REPLACE_ROUTE_DECISIONS:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return REPLACE_ROUTE_DECISIONS[key]
    # 根据 key in RETAIN_ROUTE_OVERRIDES 选择对应业务分支。
    if key in RETAIN_ROUTE_OVERRIDES:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Decision("retain", path, "基线能力明确保留，后续仅适配新领域契约", ("15.3", "20"))
    # 遍历 REPLACE_ROUTE_PREFIXES，逐项执行当前集合的处理逻辑。
    for prefix, refs, reason in REPLACE_ROUTE_PREFIXES:
        # 根据 path.startswith(prefix) 选择对应业务分支。
        if path.startswith(prefix):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return Decision("replace", path, reason, refs)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Decision("retain", path, "不属于已批准删除项；保留路径与能力并执行既有权限/分页契约", ("20", "PARITY"))


# 调用 compile 获取 _FRONTEND_TEMPLATE_RE，供后续业务分支继续处理。
_FRONTEND_TEMPLATE_RE = re.compile(r"\$\{[^}]+\}")
# 调用 compile 获取 _BACKEND_TEMPLATE_RE，供后续业务分支继续处理。
_BACKEND_TEMPLATE_RE = re.compile(r"\{[^}]+\}")


# 业务意图：Normalize frontend/backend parameter names for route matching.
def canonical_path(path: str) -> str:
    """Normalize frontend/backend parameter names for route matching."""

    # 调用 sub 获取 normalized，供后续业务分支继续处理。
    normalized = _FRONTEND_TEMPLATE_RE.sub("{param}", path)
    # 调用 sub 获取 normalized，供后续业务分支继续处理。
    normalized = _BACKEND_TEMPLATE_RE.sub("{param}", normalized)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized.rstrip("/") or "/"


# 业务意图：为维护工具提供 方法 classify_frontend_call 的输入处理、校验或结果生成。
def classify_frontend_call(method: str, path: str, backend_routes: list[tuple[str, str]]) -> Decision:
    """为维护工具提供 方法 classify_frontend_call 的输入处理、校验或结果生成。"""
    # 准备 api_path，作为当前流程的中间状态或输出数据。
    api_path = path if path.startswith(("/api/", "/v1/", "/uploads")) else f"/api/v1{path}"
    # 准备 signature，作为当前流程的中间状态或输出数据。
    signature = (method.upper(), canonical_path(api_path))
    # 准备 candidates，作为当前流程的中间状态或输出数据。
    candidates = [
        (backend_method, backend_path)
        for backend_method, backend_path in backend_routes
        if (backend_method.upper(), canonical_path(backend_path)) == signature
    ]
    # 根据 not candidates 选择对应业务分支。
    if not candidates:
        if signature == ("GET", "/api/v1/export-jobs/{param}"):
            return Decision(
                "replace", "/api/v1/export-jobs/{job_id}", "大批量导出改为按申请人查询邮件投递状态", ("15.5", "PARITY")
            )
        # 遍历 REPLACE_ROUTE_PREFIXES，逐项执行当前集合的处理逻辑。
        for prefix, refs, reason in REPLACE_ROUTE_PREFIXES:
            # 根据 api_path.startswith(prefix) 选择对应业务分支。
            if api_path.startswith(prefix):
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return Decision("replace", api_path, reason, refs)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Decision("unclassified", None, "前端调用未匹配基线 FastAPI 路由", ())
    # 准备 (backend_method, backend_path)，作为当前流程的中间状态或输出数据。
    backend_method, backend_path = candidates[0]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return classify_route(backend_method, backend_path)


# 准备 API_COMMON_CONTRACT，作为当前流程的中间状态或输出数据。
API_COMMON_CONTRACT: dict[str, Any] = {
    "response_envelope": {
        "required_keys": ("code", "message", "data"),
        "success_http_codes": (200, 201),
        "code_semantics": "HTTP status integer",
        "message_semantics": "localized human-readable text; clients must not branch on it",
        "trace_header": "X-Trace-ID",
    },
    "pagination": {
        "query": {"page": "1-based integer, default 1", "per_page": "integer 1..100, default 20"},
        "data_keys": ("items", "page", "per_page", "total", "pages"),
        "empty_page": "items=[], total is the filtered total; never return 404",
        "ordering": "every paged endpoint documents and applies a deterministic tie-breaker",
    },
    "error": {
        "body": {
            "code": "HTTP status integer",
            "message": "localized display text",
            "data.error_code": "stable lower_snake_case machine code",
            "data.details": "object or null; no secrets or full prompts",
            "data.retryable": "boolean",
        },
        "statuses": {
            "400": "invalid protocol/model/payload",
            "401": "missing or invalid authentication",
            "403": "authenticated but capability or data scope denied",
            "404": "resource absent inside the caller scope",
            "409": "idempotency/version/state conflict",
            "422": "structural validation failure",
            "429": "governance quota, provider cap, or supply guardrail rejection",
            "503": "required catalog/config unavailable before upstream dispatch",
        },
    },
    "decimal": {
        "transport": "JSON string; never binary float and never exponent notation",
        "amount_24_12_pattern": r"^-?\d{1,12}\.\d{12}$",
        "rounding": "ROUND_HALF_UP at the fact/entry boundary defined by the frozen formula version",
        "zero": "0.000000000000",
    },
    "time": {
        "database": "UTC DATETIME(6)",
        "transport": "RFC 3339 UTC with six fractional digits and Z",
        "example": "2026-08-06T08:00:00.000000Z",
        "interval": "[start, end)",
    },
    "permission": {
        "authentication": "get_current_user is mandatory unless the route is explicitly public",
        "authorization_order": ("enterprise_id", "department_id/project_id/owner_user_id", "capability"),
        "denial": "return 403; never disguise a forbidden write as an empty success",
        "sensitive_fields": "department_admin/project_manager/employee usage detail omits provider account and procurement cost fields",
    },
    "idempotency": {
        "transport": "Idempotency-Key header for retryable client writes; internal workers persist an equivalent stable event key",
        "length": "1..128 ASCII characters",
        "payload_hash": "SHA-256 of canonical JSON with canonicalization_version=v1; secrets excluded",
        "same_key_same_hash": "return the original status and body without repeating side effects",
        "same_key_different_hash": "409 with data.error_code=idempotency_conflict",
        "gateway_scope": "(enterprise_id, access_key_id, client_type, client_idempotency_key)",
        "management_scope": "(enterprise_id, operation_name, idempotency_key)",
    },
}
