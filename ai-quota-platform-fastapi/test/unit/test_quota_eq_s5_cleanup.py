"""S5 cost separation and obsolete-structure cleanup contracts."""

# 模块说明：实现 test_quota_eq_s5_cleanup 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_quota_eq_s5_cleanup 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_quota_eq_s5_cleanup 使用标准接口完成其职责
from pathlib import Path

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import Base

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import EntryType

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaCycle, QuotaCyclePolicy

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountQuotaWindow,
    AccountWindowGuardrailPolicy,
    AccountWindowReservation,
)


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[2]
# 准备 OPENAPI，作为当前流程的中间状态或输出数据。
OPENAPI = PROJECT_ROOT / "docs/openapi/quota_eq_backend_openapi.json"

# 准备 REMOVED_TABLES，作为当前流程的中间状态或输出数据。
REMOVED_TABLES = {
    "account_quota_window_epochs",
    "account_window_capacity_estimates",
    "account_window_capacity_valuations",
    "provider_credit_products",
    "provider_credit_purchase_lots",
    "provider_credit_consumption_entries",
    "provider_credit_cost_allocations",
    "provider_credit_balance_projections",
}


# 业务意图：验证 方法 test_s5_metadata_keeps_only_raw_windows_and_native_guardrails 覆盖的业务场景、约束条件和异常边界。
def test_s5_metadata_keeps_only_raw_windows_and_native_guardrails() -> None:
    """验证 方法 test_s5_metadata_keeps_only_raw_windows_and_native_guardrails 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert REMOVED_TABLES.isdisjoint(Base.metadata.tables)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "limit_value",
        "used_value",
        "remaining_value",
        "utilization",
        "reset_at",
        "observed_at",
        "stale_at",
    } <= set(AccountQuotaWindow.__table__.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "epoch_id",
        "capacity_estimate_id",
        "reset_detected_at",
        "boundary_change_reason",
    }.isdisjoint(AccountQuotaWindow.__table__.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "reserve_mode",
        "native_balance_floor",
        "native_balance_unit",
        "safety_ratio",
    } <= set(AccountWindowGuardrailPolicy.__table__.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"epoch_id", "estimate_id"}.isdisjoint(AccountWindowReservation.__table__.c.keys())


# 业务意图：验证 方法 test_s5_governance_cycles_expire_instead_of_carrying_available_quota 覆盖的业务场景、约束条件和异常边界。
def test_s5_governance_cycles_expire_instead_of_carrying_available_quota() -> None:
    """验证 方法 test_s5_governance_cycles_expire_instead_of_carrying_available_quota 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "carryover_mode" not in QuotaCyclePolicy.__table__.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "opening_available_quota_eq",
        "carried_quota_eq",
    }.isdisjoint(QuotaCycle.__table__.c.keys())


# 业务意图：验证 方法 test_s5_cost_entry_contract_has_no_provider_credit_inventory_types 覆盖的业务场景、约束条件和异常边界。
def test_s5_cost_entry_contract_has_no_provider_credit_inventory_types() -> None:
    """验证 方法 test_s5_cost_entry_contract_has_no_provider_credit_inventory_types 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {item.value for item in EntryType}.isdisjoint({"credit_consumption", "credit_expiry_idle"})


# 业务意图：验证 方法 test_s5_openapi_removes_epoch_capacity_and_credit_inventory_endpoints 覆盖的业务场景、约束条件和异常边界。
def test_s5_openapi_removes_epoch_capacity_and_credit_inventory_endpoints() -> None:
    """验证 方法 test_s5_openapi_removes_epoch_capacity_and_credit_inventory_endpoints 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 paths，作为当前流程的中间状态或输出数据。
    paths = json.loads(OPENAPI.read_text(encoding="utf-8"))["paths"]
    # 准备 forbidden_fragments，作为当前流程的中间状态或输出数据。
    forbidden_fragments = (
        "window-epochs",
        "capacity-estimates",
        "confirm-reset",
        "credit-products",
        "credit-purchase-lots",
        "credit-consumption",
        "credit-allocations",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(fragment in path for path in paths for fragment in forbidden_fragments)
