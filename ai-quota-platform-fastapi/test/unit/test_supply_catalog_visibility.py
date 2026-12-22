"""System/enterprise supply scope remains explicit after the BE-04 cutover."""

# 模块说明：实现 test_supply_catalog_visibility 的职责、边界和可观察行为。

# 复用真实实现 app.domains.supply.default_pools，避免在本模块复制其规则
from app.domains.supply.default_pools import DEFAULT_ACCOUNT_POOL_CODE, is_default_account_pool

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, Provider, ProviderAccount


# 业务意图：验证 方法 test_system_defaults_are_identifiable_without_mutating_enterprise_rows 覆盖的业务场景、约束条件和异常边界。
def test_system_defaults_are_identifiable_without_mutating_enterprise_rows() -> None:
    """验证 方法 test_system_defaults_are_identifiable_without_mutating_enterprise_rows 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"scope", "scope_key", "enterprise_id"} <= set(Provider.__table__.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"scope", "scope_key", "enterprise_id"} <= set(AccountPool.__table__.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert is_default_account_pool({"code": DEFAULT_ACCOUNT_POOL_CODE})


# 业务意图：验证 方法 test_system_account_requires_complete_zero_cost_approval_shape 覆盖的业务场景、约束条件和异常边界。
def test_system_account_requires_complete_zero_cost_approval_shape() -> None:
    """验证 方法 test_system_account_requires_complete_zero_cost_approval_shape 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 join 获取 checks，供后续业务分支继续处理。
    checks = " ".join(str(item.sqltext) for item in ProviderAccount.__table__.constraints if hasattr(item, "sqltext"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "system_zero_cost_approved_by_user_id IS NOT NULL" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "system_zero_cost_reason IS NOT NULL" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scope = 'enterprise'" in checks
