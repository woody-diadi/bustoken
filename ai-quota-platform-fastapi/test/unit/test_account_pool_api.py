"""Supply read-model and FE-03 API contracts."""

# 模块说明：实现 test_account_pool_api 的职责、边界和可观察行为。

# 装配 Decimal 依赖，使 test_account_pool_api 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_account_pool_api 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import UniqueConstraint

# 复用真实实现 app.domains.supply.api，避免在本模块复制其规则
from app.domains.supply.api import _account_list_items, _account_public, _cap_policy_payload, router

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountQuotaWindow,
    ProviderAccount,
    ProviderUsageCapPolicy,
    ProviderUsageCapPolicyLine,
)


# 业务意图：验证 方法 test_account_window_identity_includes_native_resource_code 覆盖的业务场景、约束条件和异常边界。
def test_account_window_identity_includes_native_resource_code() -> None:
    """验证 方法 test_account_window_identity_includes_native_resource_code 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 unique_sets，作为当前流程的中间状态或输出数据。
    unique_sets = {
        tuple(constraint.columns.keys())
        for constraint in AccountQuotaWindow.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "scope_key",
        "account_id",
        "window_type",
        "native_resource_code",
    ) in unique_sets


# 业务意图：验证 方法 test_window_projection_keeps_raw_upstream_fields_and_s7_counter 覆盖的业务场景、约束条件和异常边界。
def test_window_projection_keeps_raw_upstream_fields_and_s7_counter() -> None:
    """验证 方法 test_window_projection_keeps_raw_upstream_fields_and_s7_counter 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 columns，供后续业务分支继续处理。
    columns = set(AccountQuotaWindow.__table__.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"native_resource_code", "remaining_value", "utilization", "reset_at"} <= columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"reset_count_cycle_id", "current_cycle_reset_count", "last_reset_marker"} <= columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"epoch_id", "capacity_estimate_id", "reset_detected_at", "boundary_change_reason"}.isdisjoint(columns)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"entitlement_id", "total_quota", "used_quota"}.isdisjoint(columns)


# 业务意图：验证 方法 test_fe03_supply_router_exposes_raw_windows_guardrails_and_cap_detail 覆盖的业务场景、约束条件和异常边界。
def test_fe03_supply_router_exposes_raw_windows_guardrails_and_cap_detail() -> None:
    """验证 方法 test_fe03_supply_router_exposes_raw_windows_guardrails_and_cap_detail 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 routes，作为当前流程的中间状态或输出数据。
    routes = {(method, route.path) for route in router.routes for method in route.methods}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        ("GET", "/api/v1/provider-accounts/{account_id}/quota-windows"),
        ("GET", "/api/v1/provider-accounts/{account_id}/window-guardrail-policies"),
        ("GET", "/api/v1/provider-usage-cap-policies/{policy_id}"),
        ("GET", "/api/v1/provider-usage-cap-policy-resolution"),
    } <= routes


# 业务意图：验证 方法 test_system_zero_cost_approval_evidence_is_visible_without_credential_id 覆盖的业务场景、约束条件和异常边界。
def test_system_zero_cost_approval_evidence_is_visible_without_credential_id() -> None:
    """验证 方法 test_system_zero_cost_approval_evidence_is_visible_without_credential_id 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(
        credential_id=99,
        system_zero_cost_approved_by_user_id=7,
        system_zero_cost_reason="approved for shared testing",
        system_zero_cost_purpose="non-production evaluation",
    )
    # 调用 _account_public 获取 payload，供后续业务分支继续处理。
    payload = _account_public(account)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["system_zero_cost_approved_by_user_id"] == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["system_zero_cost_reason"] == "approved for shared testing"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "credential_id" not in payload
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["api_key_configured"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["api_key_placement"] is None

    # 调用 外部操作 获取 credential，供后续业务分支继续处理。
    credential = type(
        "Credential", (), {"placement": "header", "parameter_name": "Authorization", "value_prefix": "Bearer "}
    )()
    # 调用 _account_public 获取 hydrated，供后续业务分支继续处理。
    hydrated = _account_public(account, credential=credential, provider_name="OpenAI")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert hydrated["api_key_configured"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert hydrated["api_key_placement"] == "header"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert hydrated["api_key_parameter"] == "Authorization"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert hydrated["api_key_prefix"] == "Bearer "
    # 保证内部不变量成立，避免无效状态继续传播。
    assert hydrated["provider_name"] == "OpenAI"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "credential_id" not in hydrated


# 业务意图：验证 方法 test_cap_policy_payload_returns_reloadable_lines_and_decimal_total 覆盖的业务场景、约束条件和异常边界。
def test_cap_policy_payload_returns_reloadable_lines_and_decimal_total() -> None:
    """验证 方法 test_cap_policy_payload_returns_reloadable_lines_and_decimal_total 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ProviderUsageCapPolicy 获取 policy，供后续业务分支继续处理。
    policy = ProviderUsageCapPolicy(id=4, enterprise_id=2, scope_type="enterprise", scope_id=2)
    # 准备 lines，作为当前流程的中间状态或输出数据。
    lines = [
        ProviderUsageCapPolicyLine(policy_id=4, enterprise_id=2, provider_id=10, ratio=Decimal("0.4")),
        ProviderUsageCapPolicyLine(policy_id=4, enterprise_id=2, provider_id=11, ratio=Decimal("0.6")),
    ]
    # 调用 _cap_policy_payload 获取 payload，供后续业务分支继续处理。
    payload = _cap_policy_payload(policy, lines)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["ratio_total"] == "1.0"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [line["provider_id"] for line in payload["lines"]] == [10, 11]


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, responses=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.responses，供后续业务分支继续处理。
        self.responses = list(responses)
        # 准备 self.executed，作为当前流程的中间状态或输出数据。
        self.executed = 0

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 准备 self.executed，作为当前流程的中间状态或输出数据。
        self.executed += 1
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.responses.pop(0) if self.responses else _Result()


# 业务意图：验证 方法 test_account_list_items_skip_window_query_when_empty 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_account_list_items_skip_window_query_when_empty() -> None:
    """验证 方法 test_account_list_items_skip_window_query_when_empty 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _account_list_items(session, []) == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.executed == 0


# 业务意图：验证 方法 test_account_list_items_attach_compact_quota_windows 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_account_list_items_attach_compact_quota_windows() -> None:
    """验证 方法 test_account_list_items_attach_compact_quota_windows 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(
        credential_id=99,
        system_zero_cost_approved_by_user_id=7,
        system_zero_cost_reason="approved for shared testing",
        system_zero_cost_purpose="non-production evaluation",
    )
    # 准备 account.id，作为当前流程的中间状态或输出数据。
    account.id = 4
    # 调用 AccountQuotaWindow 获取 window，供后续业务分支继续处理。
    window = AccountQuotaWindow(
        account_id=4,
        window_type="monthly",
        native_resource_code="monthly",
        remaining_value=Decimal("184.20"),
        limit_value=Decimal("800"),
        used_value=Decimal("615.80"),
        utilization=Decimal("0.76975"),
        unit="USD",
        status="available",
        quality="observed",
    )
    # 调用 _account_list_items 获取 items，供后续业务分支继续处理。
    items = await _account_list_items(_Session((_Result(), _Result((window,)))), [account])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items[0]["id"] == 4
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "credential_id" not in items[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items[0]["api_key_configured"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items[0]["quota_windows"] == [
        {
            "window_type": "monthly",
            "native_resource_code": "monthly",
            "remaining_value": "184.20",
            "limit_value": "800",
            "used_value": "615.80",
            "utilization": "0.76975",
            "unit": "USD",
            "reset_at": None,
            # 列表只带上游原值和观测时效，不再公开本地猜算的次数。
            "attributes": None,
            "observed_at": None,
            "stale_at": None,
            "status": "available",
            "quality": "observed",
        }
    ]
