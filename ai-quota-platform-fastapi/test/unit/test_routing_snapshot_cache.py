"""Snapshot affinity is isolated by collection, policy revision and explicit target."""

# 复用真实实现 app.domains.supply.stickiness，避免在本模块复制其规则
from app.domains.supply.stickiness import StickyRoute


# 定义函数 snapshot，封装此处处理步骤
def snapshot(**updates):
    # 将 updates 交还调用方，作为 snapshot 的处理结果
    return {
        "enterprise_id": 7,
        "collection_id": 3,
        "policy_id": 9,
        "policy_revision": 1,
        "sticky_key_hash": "a" * 64,
        "candidates": [{"target_pool_id": 10}],
    } | updates


# 验证 snapshot_never_invents_default_target_or_system_scope 场景，使用独立测试输入和断言
def test_snapshot_never_invents_default_target_or_system_scope():
    # 核对 StickyRoute.from_snapshot、snapshot 满足 snapshot_never_invents_default_target_or_system_scope 的预期契约
    assert StickyRoute.from_snapshot(snapshot()) is None
    # 核对 StickyRoute.from_snapshot、snapshot 满足 snapshot_never_invents_default_target_or_system_scope 的预期契约
    assert StickyRoute.from_snapshot(snapshot(), pool_id=99) is None
    # 核对 StickyRoute.from_snapshot、snapshot 满足 snapshot_never_invents_default_target_or_system_scope 的预期契约
    assert StickyRoute.from_snapshot(snapshot(enterprise_id=None), pool_id=10) is None


# 验证 collection_and_revision_changes_isolate_affinity 场景，使用独立测试输入和断言
def test_collection_and_revision_changes_isolate_affinity():
    # 为 collection_and_revision_changes_isolate_affinity 准备 original 场景数据
    original = StickyRoute.from_snapshot(snapshot(), pool_id=10)
    # 核对 original.scope_key 满足 collection_and_revision_changes_isolate_affinity 的预期契约
    assert original.scope_key == "enterprise:7"
    # 逐轮处理 此处限定的输入，使 test_collection_and_revision_changes_isolate_affinity 按声明的范围推进
    for changes in ({"enterprise_id": 8}, {"collection_id": 4}, {"policy_revision": 2}):
        # 核对 StickyRoute.from_snapshot(…).key_hash、original.key_hash、StickyRo… 满足 collection_and_revision_changes_isola…
        assert StickyRoute.from_snapshot(snapshot(**changes), pool_id=10).key_hash != original.key_hash
