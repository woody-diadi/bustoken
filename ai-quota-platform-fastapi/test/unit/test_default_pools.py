"""Tests for the default routing-pool convention."""

# 模块说明：实现 test_default_pools 的职责、边界和可观察行为。

# 复用真实实现 app.domains.supply.default_pools，避免在本模块复制其规则
from app.domains.supply.default_pools import DEFAULT_ACCOUNT_POOL_CODE, is_default_account_pool


# 业务意图：验证 方法 test_default_pool_marker_is_stable_for_models_and_public_payloads 覆盖的业务场景、约束条件和异常边界。
def test_default_pool_marker_is_stable_for_models_and_public_payloads() -> None:
    """验证 方法 test_default_pool_marker_is_stable_for_models_and_public_payloads 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert is_default_account_pool({"code": DEFAULT_ACCOUNT_POOL_CODE})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not is_default_account_pool({"code": "production"})
