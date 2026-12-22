"""Collection routing retains explicit conditions, traffic gates and write isolation."""

# 装配 NS 依赖，使 test_routing_control_center 使用标准接口完成其职责
from types import SimpleNamespace as NS

# 装配 AsyncMock 依赖，使 test_routing_control_center 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 装配 pytest 依赖，使 test_routing_control_center 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.routing_api，避免在本模块复制其规则
from app.domains.supply.routing_api import authorize_write, save_policy

# 复用真实实现 app.domains.supply.routing_service，避免在本模块复制其规则
from app.domains.supply.routing_service import evaluate_policies, policy_matches


# 定义函数 policy，封装此处处理步骤
def policy(**overrides):
    # 将 NS、overrides 交还调用方，作为 policy 的处理结果
    return NS(
        **(
            {
                "id": 1,
                "code": "one",
                "revision": 1,
                "priority": 100,
                "condition_type": "default",
                "condition_config": {},
                "source_model": None,
                "traffic_percent": 100,
            }
            | overrides
        )
    )


# 验证 priority_is_evaluation_order_not_price_or_weight 场景，使用独立测试输入和断言
def test_priority_is_evaluation_order_not_price_or_weight():
    # 为 priority_is_evaluation_order_not_price_or_weight 准备 (first, second) 场景数据
    first, second = policy(id=1, priority=1), policy(id=2, priority=200)
    # 核对 evaluate_policies(…).matched.id、evaluate_policies、first、second 满足 priority_is_evaluation_order_not_price_or_we…
    assert evaluate_policies([first, second], model="astra", access_key_id=9, entropy_key="r").matched.id == 2


# 验证 access_key_condition_is_exact 场景，使用独立测试输入和断言
@pytest.mark.parametrize("key,matched", [(None, False), (3, False), (7, True)])
def test_access_key_condition_is_exact(key, matched):
    # 核对 matched、policy_matches、policy、key 满足 access_key_condition_is_exact 的预期契约
    assert (
        policy_matches(
            policy(condition_type="access_key", condition_config={"access_key_ids": [7]}),
            model="astra",
            access_key_id=key,
        )[0]
        == matched
    )


# 验证 traffic_gate_is_stable_and_not_target_weight 场景，使用独立测试输入和断言
def test_traffic_gate_is_stable_and_not_target_weight():
    # 为 traffic_gate_is_stable_and_not_target_weight 准备 row 场景数据
    row = policy(traffic_percent=25)
    # 按此处筛选与映射规则准备 choices，限定后续处理的数据范围
    choices = [
        evaluate_policies([row], model="astra", access_key_id=7, entropy_key=str(i)).matched is not None
        for i in range(1000)
    ]
    # 核对 sum、choices 满足 traffic_gate_is_stable_and_not_target_weight 的预期契约
    assert 180 < sum(choices) < 320
    # 核对 choices、evaluate_policies(…).matched、i、range、evaluate_policies 满足 traffic_gate_is_stable_and_not_target_weight…
    assert choices == [
        evaluate_policies([row], model="astra", access_key_id=7, entropy_key=str(i)).matched is not None
        for i in range(1000)
    ]


# 验证 unknown_condition_cannot_execute_untrusted_expression 场景，使用独立测试输入和断言
def test_unknown_condition_cannot_execute_untrusted_expression():
    # 核对 policy_matches、policy 满足 unknown_condition_cannot_execute_untrusted_expression 的预期契约
    assert not policy_matches(policy(condition_type="python"), model="astra", access_key_id=1)[0]


# 验证 admin_wildcard_does_not_authorize_enterprise_write 场景，使用独立测试输入和断言
def test_admin_wildcard_does_not_authorize_enterprise_write():
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 admin_wildcard_does_not_authorize_enterprise_write 通过
    with pytest.raises(HTTPException) as exc:
        # 调用 authorize_write 完成 test_admin_wildcard_does_not_authorize_enterprise_write 此阶段的边界操作
        authorize_write(NS(role="admin", enterprise_id=7, permissions=["*"]), 7)
    # 核对 exc.value.status_code 满足 admin_wildcard_does_not_authorize_enterprise_write 的预期契约
    assert exc.value.status_code == 403


# 验证 optimistic_version_conflict_precedes_route_mutation 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_optimistic_version_conflict_precedes_route_mutation():
    # 为 optimistic_version_conflict_precedes_route_mutation 准备 db 场景数据
    db = NS(scalar=AsyncMock(return_value=NS(id=1)), add=lambda _: pytest.fail("unexpected mutation"))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 optimistic_version_conflict_precedes_route_mutation 通过
    with pytest.raises(HTTPException) as exc:
        # 等待 save_policy 完成 test_optimistic_version_conflict_precedes_route_mutation 此阶段的边界操作
        await save_policy(
            db,
            NS(role="enterprise_owner", enterprise_id=7),
            {"enterprise_id": 7, "expected_version": 1},
            NS(collection_id=1, version=2),
        )
    # 核对 exc.value.status_code 满足 optimistic_version_conflict_precedes_route_mutation 的预期契约
    assert exc.value.status_code == 409
