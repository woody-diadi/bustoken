"""覆盖测试模块 test be08 scheduler fakes acceptance 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_scheduler_fakes_acceptance 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_scheduler_fakes_acceptance 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 pytest 依赖，使 test_be08_scheduler_fakes_acceptance 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    AccountLeaseBackendUnavailableError,
    AccountLeaseConflictError,
    AccountLeaseFenceError,
    AcquireAccountLeaseCommand,
    ClaimBackendUnavailableError,
    PoolRoute,
)

# 复用真实实现 app.domains.supply.scheduler_runtime.fakes，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.fakes import (
    FakeAtomicAccountSlotBackend,
    FakeRedisWindowClaimAccelerator,
    InMemoryAccountLeaseRepository,
    InMemorySupplySchedulerRepository,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 9, 3, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 command 所需的输入、状态或替身。
def command(*, lease_id="lease-1", attempt_no=1, max_concurrency=1):
    """为测试场景构造 方法 command 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AcquireAccountLeaseCommand(
        enterprise_id=7,
        scope_key="enterprise:7",
        account_id=50,
        request_id="request-1",
        attempt_no=attempt_no,
        lease_id=lease_id,
        max_concurrency=max_concurrency,
        now=NOW,
        expires_at=NOW + timedelta(minutes=2),
    )


# 业务意图：验证 方法 test_claim_accelerator_contention_failure_and_release_paths 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_claim_accelerator_contention_failure_and_release_paths() -> None:
    """验证 方法 test_claim_accelerator_contention_failure_and_release_paths 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeRedisWindowClaimAccelerator 获取 backend，供后续业务分支继续处理。
    backend = FakeRedisWindowClaimAccelerator()
    # 调用 dict 获取 values，供后续业务分支继续处理。
    values = dict(scope_key="enterprise:7", account_id=50, request_id="request-1", attempt_no=1)
    # 调用 acquire 获取 handle，供后续业务分支继续处理。
    handle = await backend.acquire(**values)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert handle is not None and await backend.acquire(**values) is None
    # 准备 backend.force_contention，作为当前流程的中间状态或输出数据。
    backend.force_contention = True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await backend.acquire(**{**values, "attempt_no": 2}) is None
    # 准备 backend.fail_release，作为当前流程的中间状态或输出数据。
    backend.fail_release = True
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ClaimBackendUnavailableError):
        # 调用 release 完成当前阶段的外部交互或状态处理。
        await backend.release(handle)
    # 准备 backend.fail_release，作为当前流程的中间状态或输出数据。
    backend.fail_release = False
    # 调用 release 完成当前阶段的外部交互或状态处理。
    await backend.release(handle)
    # 准备 backend.fail_acquire，作为当前流程的中间状态或输出数据。
    backend.fail_acquire = True
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ClaimBackendUnavailableError):
        # 调用 acquire 完成当前阶段的外部交互或状态处理。
        await backend.acquire(**values)


# 业务意图：验证 方法 test_atomic_slot_backend_capacity_replay_fence_expiry_and_fail_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_atomic_slot_backend_capacity_replay_fence_expiry_and_fail_closed() -> None:
    """验证 方法 test_atomic_slot_backend_capacity_replay_fence_expiry_and_fail_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeAtomicAccountSlotBackend 获取 backend，供后续业务分支继续处理。
    backend = FakeAtomicAccountSlotBackend()
    # 调用 acquire 获取 first，供后续业务分支继续处理。
    first = await backend.acquire(command())
    # 调用 acquire 获取 replay，供后续业务分支继续处理。
    replay = await backend.acquire(command())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.claim == replay.claim
    # 调用 acquire 获取 blocked，供后续业务分支继续处理。
    blocked = await backend.acquire(command(lease_id="lease-2", attempt_no=2))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert blocked.claim is None and blocked.retry_at == command().expires_at
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await backend.active_count(scope_key="enterprise:7", account_id=50, now=NOW) == 1

    # 准备 claim，作为当前流程的中间状态或输出数据。
    claim = first.claim
    # 保证内部不变量成立，避免无效状态继续传播。
    assert claim is not None
    # 调用 heartbeat 获取 heartbeat，供后续业务分支继续处理。
    heartbeat = await backend.heartbeat(
        claim=claim,
        expected_version=1,
        now=NOW + timedelta(seconds=1),
        expires_at=NOW + timedelta(minutes=3),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert heartbeat.version == 2
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseFenceError):
        # 调用 heartbeat 完成当前阶段的外部交互或状态处理。
        await backend.heartbeat(
            claim=claim,
            expected_version=1,
            now=NOW + timedelta(seconds=2),
            expires_at=NOW + timedelta(minutes=3),
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="expiry"):
        # 调用 heartbeat 完成当前阶段的外部交互或状态处理。
        await backend.heartbeat(
            claim=heartbeat,
            expected_version=2,
            now=NOW + timedelta(seconds=2),
            expires_at=NOW,
        )
    # 调用 release 完成当前阶段的外部交互或状态处理。
    await backend.release(
        claim=heartbeat,
        expected_version=2,
        now=NOW + timedelta(seconds=2),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseFenceError):
        # 调用 release 完成当前阶段的外部交互或状态处理。
        await backend.release(
            claim=heartbeat,
            expected_version=2,
            now=NOW + timedelta(seconds=3),
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await backend.active_count(scope_key="enterprise:7", account_id=50, now=NOW + timedelta(minutes=4)) == 0
    # 调用 add 完成当前阶段的外部交互或状态处理。
    backend.fail_operations.add("acquire")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseBackendUnavailableError):
        # 调用 acquire 完成当前阶段的外部交互或状态处理。
        await backend.acquire(command())


# 业务意图：验证 方法 test_in_memory_lease_repository_rolls_back_and_fences_all_mutations 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_in_memory_lease_repository_rolls_back_and_fences_all_mutations() -> None:
    """验证 方法 test_in_memory_lease_repository_rolls_back_and_fences_all_mutations 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryAccountLeaseRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryAccountLeaseRepository()
    # 调用 insert_lease 获取 record，供后续业务分支继续处理。
    record = await repository.insert_lease(command())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await repository.get_attempt_lease(
            scope_key="enterprise:7", request_id="request-1", attempt_no=1, for_update=True
        )
        == record
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await repository.get_lease(scope_key="enterprise:7", lease_id="lease-1", for_update=True) == record
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseConflictError, match="duplicate"):
        # 调用 insert_lease 完成当前阶段的外部交互或状态处理。
        await repository.insert_lease(command())

    # 调用 heartbeat_lease 获取 heartbeat，供后续业务分支继续处理。
    heartbeat = await repository.heartbeat_lease(
        record=record,
        expected_version=1,
        now=NOW + timedelta(seconds=1),
        expires_at=NOW + timedelta(minutes=3),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseFenceError):
        # 调用 heartbeat_lease 完成当前阶段的外部交互或状态处理。
        await repository.heartbeat_lease(
            record=record,
            expected_version=1,
            now=NOW + timedelta(seconds=2),
            expires_at=NOW + timedelta(minutes=3),
        )
    # 调用 release_lease 获取 released，供后续业务分支继续处理。
    released = await repository.release_lease(
        record=heartbeat,
        expected_version=2,
        now=NOW + timedelta(seconds=2),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert released.version == 3 and released.released_at is not None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseFenceError):
        # 调用 release_lease 完成当前阶段的外部交互或状态处理。
        await repository.release_lease(
            record=heartbeat,
            expected_version=2,
            now=NOW + timedelta(seconds=3),
        )

    # 调用 insert_lease 获取 expiring，供后续业务分支继续处理。
    expiring = await repository.insert_lease(command(lease_id="lease-2", attempt_no=2))
    # 调用 recover_expired_leases 获取 recovered，供后续业务分支继续处理。
    recovered = await repository.recover_expired_leases(
        scope_key="enterprise:7", account_id=50, now=NOW + timedelta(minutes=3)
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert recovered[0].id == expiring.id and recovered[0].released_at is not None

    # 调用 dict 获取 before，供后续业务分支继续处理。
    before = dict(repository.leases)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with repository.lease_guard():
            # 调用 clear 完成当前阶段的外部交互或状态处理。
            repository.leases.clear()
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("rollback")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert repository.leases == before
    # 调用 add 完成当前阶段的外部交互或状态处理。
    repository.fail_operations.add("get_lease")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseConflictError):
        # 调用 get_lease 完成当前阶段的外部交互或状态处理。
        await repository.get_lease(scope_key="enterprise:7", lease_id="lease-1", for_update=False)


# 业务意图：验证 方法 test_supply_repository_rejects_candidate_pool_route_mismatch 覆盖的业务场景、约束条件和异常边界。
def test_supply_repository_rejects_candidate_pool_route_mismatch() -> None:
    """验证 方法 test_supply_repository_rejects_candidate_pool_route_mismatch 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
    from app.domains.supply.scheduler_runtime.contracts import CandidateFacts

    # 调用 CandidateFacts 获取 candidate，供后续业务分支继续处理。
    candidate = CandidateFacts(
        scope_key="enterprise:7",
        pool_id=10,
        provider_id=20,
        account_id=50,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="configured pool route"):
        # 调用 InMemorySupplySchedulerRepository 完成当前阶段的外部交互或状态处理。
        InMemorySupplySchedulerRepository(
            candidates=(candidate,),
            pool_routes=(PoolRoute("enterprise:8", 10, 20),),
        )
