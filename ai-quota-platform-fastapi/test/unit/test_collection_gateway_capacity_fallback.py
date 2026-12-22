"""Only rolled-back capacity refusals may choose another frozen account."""

# 装配 SimpleNamespace 依赖，使 test_collection_gateway_capacity_fallback 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_collection_gateway_capacity_fallback 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_collection_gateway_capacity_fallback 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    AccountLeaseCapacityError,
    AccountLeaseBackendUnavailableError,
)


# 验证 capacity_retries_another_real_account_with_same_attempt_and_new_transaction 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_capacity_retries_another_real_account_with_same_attempt_and_new_transaction():
    # 为 capacity_retries_another_real_account_with_same_attempt_and_new_transaction 准备 lifecycle 场景数据
    lifecycle = SqlAlchemyGatewayLifecycle(None, redis=SimpleNamespace())
    # 为 capacity_retries_another_real_account_with_same_attempt_and_new_transaction 准备 command 场景数据
    command = SimpleNamespace(
        request=SimpleNamespace(
            admission_context=SimpleNamespace(
                routing_candidate_snapshot={
                    "candidates": [{"provider_account_id": 1}, {"provider_account_id": 1}, {"provider_account_id": 2}]
                }
            )
        ),
        prepared_at=None,
    )
    # 为 capacity_retries_another_real_account_with_same_attempt_and_new_transaction 准备 calls 场景数据
    calls = []

    # 定义异步函数 transaction，接收 actual, grants, excluded_account_ids, selected_accounts
    async def transaction(actual, grants, *, excluded_account_ids, selected_accounts):
        # 通过 calls.append 维护 transaction 的阶段集合，使后续成员处理基于最新状态
        calls.append(set(excluded_account_ids))
        # 通过 selected_accounts.append 维护 transaction 的阶段集合，使后续成员处理基于最新状态
        selected_accounts.append(1 if not excluded_account_ids else 2)
        # 用 len、calls 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(calls) == 1:
            # 终止 transaction 此条失败路径，将异常交给调用方决定后续处理
            raise AccountLeaseCapacityError()
        # 将 此分支约定的值 交还调用方，作为 transaction 的处理结果
        return "prepared-second-account", False

    # 为 capacity_retries_another_real_account_with_same_attempt_and_new_transaction 准备 lifecycle._prepare_attempt_trans…
    lifecycle._prepare_attempt_transaction = transaction
    # 核对 lifecycle._prepare_with_capacity_fallback、command 满足 capacity_retries_another_real_account_with_same_attempt_a…
    assert await lifecycle._prepare_with_capacity_fallback(command, []) == ("prepared-second-account", False)
    # 核对 calls、set 满足 capacity_retries_another_real_account_with_same_attempt_and_new_transaction 的预期契约
    assert calls == [set(), {1}], "duplicate pool membership must not retry the same real account"


# 验证 backend_failure_never_masquerades_as_capacity_or_bypasses_lease 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_backend_failure_never_masquerades_as_capacity_or_bypasses_lease():
    # 为 backend_failure_never_masquerades_as_capacity_or_bypasses_lease 准备 lifecycle 场景数据
    lifecycle = SqlAlchemyGatewayLifecycle(None, redis=SimpleNamespace())
    # 为 backend_failure_never_masquerades_as_capacity_or_bypasses_lease 准备 command 场景数据
    command = SimpleNamespace(
        request=SimpleNamespace(
            admission_context=SimpleNamespace(
                routing_candidate_snapshot={"candidates": [{"provider_account_id": 1}, {"provider_account_id": 2}]}
            )
        )
    )

    # 定义异步函数 transaction，接收 selected_accounts
    async def transaction(*args, selected_accounts, **kwargs):
        # 通过 selected_accounts.append 维护 transaction 的阶段集合，使后续成员处理基于最新状态
        selected_accounts.append(1)
        # 终止 transaction 此条失败路径，将异常交给调用方决定后续处理
        raise AccountLeaseBackendUnavailableError("redis unavailable")

    # 为 backend_failure_never_masquerades_as_capacity_or_bypasses_lease 准备 lifecycle._prepare_attempt_transaction 场景数据
    lifecycle._prepare_attempt_transaction = AsyncMock(side_effect=transaction)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 backend_failure_never_masquerades_as_capacity_or_bypasses_lease 通过
    with pytest.raises(AccountLeaseBackendUnavailableError):
        # 等待 lifecycle._prepare_with_capacity_fallback 完成 test_backend_failure_never_masquerades_as_capacity_or_bypasse…
        await lifecycle._prepare_with_capacity_fallback(command, [])
    # 核对 lifecycle._prepare_attempt_transaction.await_count 满足 backend_failure_never_masquerades_as_capacity_or_bypasse…
    assert lifecycle._prepare_attempt_transaction.await_count == 1
