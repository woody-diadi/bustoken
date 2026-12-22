"""覆盖测试模块 test provider cap runtime 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_provider_cap_runtime 的职责、边界和可观察行为。
import asyncio

# 装配 UTC, datetime, timedelta 依赖，使 test_provider_cap_runtime 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_provider_cap_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_provider_cap_runtime 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import (
    InMemoryProviderCapRepository,
    PointedProviderCapExceededError,
    PolicyScope,
    PolicyStatus,
    ProviderCapExceededError,
    ProviderCapLine,
    ProviderCapPolicy,
    ProviderCapRatioError,
    ProviderCapReservationService,
    ProviderNotListedError,
    ReserveProviderCapCommand,
    publish_policy,
    resolve_policy,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 1, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 _draft 所需的输入、状态或替身。
def _draft(*, policy_id=1, scope=PolicyScope.ENTERPRISE, scope_id=7, lines=None):
    """为测试场景构造 方法 _draft 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ProviderCapPolicy(
        id=policy_id,
        enterprise_id=7,
        scope_type=scope,
        scope_id=scope_id,
        version_no=1,
        status=PolicyStatus.DRAFT,
        effective_from_cycle_key="2026-09-01T00:00:00+00:00",
        effective_to_cycle_key=None,
        lines=tuple(lines or (ProviderCapLine(1, Decimal("0.6")), ProviderCapLine(2, Decimal("0.4")))),
    )


# 业务意图：为测试场景构造 方法 _published 所需的输入、状态或替身。
def _published(**kwargs):
    """为测试场景构造 方法 _published 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return publish_policy(
        _draft(**kwargs),
        next_cycle_key="2026-09-01T00:00:00+00:00",
        approved_by_user_id=9,
        published_at=NOW,
    )


# 业务意图：为测试场景构造 方法 _command 所需的输入、状态或替身。
def _command(policy, request_id, amount="40", *, provider_id=1, pointed=False):
    """为测试场景构造 方法 _command 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ReserveProviderCapCommand(
        enterprise_id=7,
        access_key_id=11,
        quota_cycle_id=22,
        cycle_key="2026-09-01T00:00:00+00:00",
        provider_id=provider_id,
        request_id=request_id,
        attempt_no=1,
        policy=policy,
        cycle_issued_quota_eq=Decimal("100"),
        cycle_exemption_quota_eq=Decimal("10"),
        authorized_quota_eq=Decimal(amount),
        expires_at=NOW + timedelta(minutes=5),
        pointed_provider=pointed,
    )


# 业务意图：验证 方法 test_publish_requires_exact_decimal_sum_and_next_cycle 覆盖的业务场景、约束条件和异常边界。
def test_publish_requires_exact_decimal_sum_and_next_cycle() -> None:
    """验证 方法 test_publish_requires_exact_decimal_sum_and_next_cycle 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _draft 获取 bad，供后续业务分支继续处理。
    bad = _draft(lines=(ProviderCapLine(1, Decimal("0.5")), ProviderCapLine(2, Decimal("0.49"))))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ProviderCapRatioError):
        # 调用 publish_policy 完成当前阶段的外部交互或状态处理。
        publish_policy(bad, next_cycle_key="2026-09-01T00:00:00+00:00", approved_by_user_id=9, published_at=NOW)


# 业务意图：验证 方法 test_resolution_is_full_key_override_not_line_merge 覆盖的业务场景、约束条件和异常边界。
def test_resolution_is_full_key_override_not_line_merge() -> None:
    """验证 方法 test_resolution_is_full_key_override_not_line_merge 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _published 获取 enterprise，供后续业务分支继续处理。
    enterprise = _published()
    # 调用 _published 获取 department，供后续业务分支继续处理。
    department = _published(policy_id=2, scope=PolicyScope.DEPARTMENT, scope_id=5)
    # 调用 _published 获取 key，供后续业务分支继续处理。
    key = _published(
        policy_id=3,
        scope=PolicyScope.ACCESS_KEY,
        scope_id=11,
        lines=(ProviderCapLine(2, Decimal("1")),),
    )
    # 调用 resolve_policy 获取 resolved，供后续业务分支继续处理。
    resolved = resolve_policy(
        [enterprise, department, key],
        enterprise_id=7,
        access_key_id=11,
        department_id=5,
        cycle_key="2026-09-01T00:00:00+00:00",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolved is key
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(resolved.ratio_by_provider) == {2}


# 业务意图：验证 方法 test_concurrent_reservations_cannot_silently_cross_cap 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_concurrent_reservations_cannot_silently_cross_cap() -> None:
    """验证 方法 test_concurrent_reservations_cannot_silently_cross_cap 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _published 获取 policy，供后续业务分支继续处理。
    policy = _published()
    # 调用 InMemoryProviderCapRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryProviderCapRepository()
    # 调用 ProviderCapReservationService 获取 service，供后续业务分支继续处理。
    service = ProviderCapReservationService(repository)
    # 调用 gather 获取 results，供后续业务分支继续处理。
    results = await asyncio.gather(
        service.reserve(_command(policy, "request-a")),
        service.reserve(_command(policy, "request-b")),
        return_exceptions=True,
    )
    # provider 1 cap = .6 * (100 - 10) + 10 = 64, so only one 40 can reserve.
    assert sum(not isinstance(item, BaseException) for item in results) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(isinstance(item, ProviderCapExceededError) for item in results) == 1


# 业务意图：验证 方法 test_unlisted_and_pointed_provider_errors_are_explicit 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_unlisted_and_pointed_provider_errors_are_explicit() -> None:
    """验证 方法 test_unlisted_and_pointed_provider_errors_are_explicit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _published 获取 policy，供后续业务分支继续处理。
    policy = _published()
    # 调用 ProviderCapReservationService 获取 service，供后续业务分支继续处理。
    service = ProviderCapReservationService(InMemoryProviderCapRepository())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ProviderNotListedError):
        # 调用 reserve 完成当前阶段的外部交互或状态处理。
        await service.reserve(_command(policy, "missing", provider_id=99))
    # 调用 reserve 获取 first，供后续业务分支继续处理。
    first = await service.reserve(_command(policy, "first", amount="60"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.authorized_quota_eq == Decimal("60")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.candidate_exempt_quota_eq == Decimal("6")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(PointedProviderCapExceededError):
        # 调用 reserve 完成当前阶段的外部交互或状态处理。
        await service.reserve(_command(policy, "pointed", amount="5", pointed=True))


# 业务意图：验证 方法 test_overrun_settles_and_blocks_next_attempt 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_overrun_settles_and_blocks_next_attempt() -> None:
    """验证 方法 test_overrun_settles_and_blocks_next_attempt 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _published 获取 policy，供后续业务分支继续处理。
    policy = _published()
    # 调用 ProviderCapReservationService 获取 service，供后续业务分支继续处理。
    service = ProviderCapReservationService(InMemoryProviderCapRepository())
    # 调用 reserve 获取 reservation，供后续业务分支继续处理。
    reservation = await service.reserve(_command(policy, "overrun", amount="40"))
    # 调用 settle 获取 settled，供后续业务分支继续处理。
    settled = await service.settle(reservation.id, Decimal("70"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert settled.overrun_quota_eq == Decimal("30")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert settled.candidate_exempt_quota_eq == Decimal("16")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ProviderCapExceededError):
        # 调用 reserve 完成当前阶段的外部交互或状态处理。
        await service.reserve(_command(policy, "next", amount="1"))


# 业务意图：验证 方法 test_release_then_evidence_is_late_settlement 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_release_then_evidence_is_late_settlement() -> None:
    """验证 方法 test_release_then_evidence_is_late_settlement 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _published 获取 policy，供后续业务分支继续处理。
    policy = _published()
    # 调用 ProviderCapReservationService 获取 service，供后续业务分支继续处理。
    service = ProviderCapReservationService(InMemoryProviderCapRepository())
    # 调用 reserve 获取 reservation，供后续业务分支继续处理。
    reservation = await service.reserve(_command(policy, "late", amount="20"))
    # 调用 release 完成当前阶段的外部交互或状态处理。
    await service.release(reservation.id)
    # 调用 settle 获取 late，供后续业务分支继续处理。
    late = await service.settle(reservation.id, Decimal("22"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert late.status.value == "late_settled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert late.overrun_quota_eq == Decimal("2")


@pytest.mark.asyncio
async def test_unlocked_memory_reads_are_rechecked_inside_guard() -> None:
    """Two stale pre-lock reads must not settle one reservation twice."""
    # 为 unlocked_memory_reads_are_rechecked_inside_guard 准备 barrier 场景数据
    barrier = asyncio.Barrier(2)

    class RacingRepository(InMemoryProviderCapRepository):
        """Synchronize the two unprotected reads while retaining the real dimension lock."""

        # 为 unlocked_memory_reads_are_rechecked_inside_guard 准备 reads 场景数据
        reads = 0

        # 定义异步函数 reservation_by_id，接收 self, reservation_id
        async def reservation_by_id(self, reservation_id):
            # Only the first two reads race; protected re-reads must observe the winning settlement.
            result = await super().reservation_by_id(reservation_id)
            # 推进 self.reads 的累计状态，让后续判定包含本轮处理结果
            self.reads += 1
            # 依据 self.reads 区分处理路径，保证 reservation_by_id 只执行适用分支
            if self.reads <= 2:
                # 等待 asyncio.wait_for 完成 reservation_by_id 此阶段的边界操作
                await asyncio.wait_for(barrier.wait(), 5)
            # 将 result 交还调用方，作为 reservation_by_id 的处理结果
            return result

    # 为 unlocked_memory_reads_are_rechecked_inside_guard 准备 repository 场景数据
    repository = RacingRepository()
    # 为 unlocked_memory_reads_are_rechecked_inside_guard 准备 service 场景数据
    service = ProviderCapReservationService(repository)
    # 为 unlocked_memory_reads_are_rechecked_inside_guard 准备 command 场景数据
    command = _command(_published(), "same-reservation", amount="20")
    # 为 unlocked_memory_reads_are_rechecked_inside_guard 准备 reservation 场景数据
    reservation = await service.reserve(command)
    # 为 unlocked_memory_reads_are_rechecked_inside_guard 准备 (first, second) 场景数据
    first, second = await asyncio.wait_for(
        asyncio.gather(service.settle(reservation.id, Decimal("2")), service.settle(reservation.id, Decimal("2"))), 10
    )
    # 核对 first.version、second.version 满足 unlocked_memory_reads_are_rechecked_inside_guard 的预期契约
    assert first.version == second.version == 2
    # 为 unlocked_memory_reads_are_rechecked_inside_guard 准备 projection 场景数据
    projection = await repository.projection(command)
    # 核对 projection.settled_quota_eq、projection.inflight_quota_eq 满足 unlocked_memory_reads_are_rechecked_inside_guard 的…
    assert projection.settled_quota_eq == 2 and projection.inflight_quota_eq == 0


# 验证 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode():

    # 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
    from app.domains.supply.provider_caps import ProviderCapConflictError

    # 为 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 准备 repository 场景数据
    repository = InMemoryProviderCapRepository()
    # 为 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 准备 service 场景数据
    service = ProviderCapReservationService(repository)
    # 为 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 准备 command 场景数据
    command = _command(None, "default-first", "100")
    # 为 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 准备 reservation 场景数据
    reservation = await service.reserve(command)
    # 核对 reservation.command.policy_mode 满足 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 的预期契约
    assert reservation.command.policy_mode == "default_key_quota"
    # 核对 reservation.ratio_snapshot 满足 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 的预期契约
    assert reservation.ratio_snapshot == 1
    # 核对 reservation.effective_cap_quota_eq_snapshot 满足 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_…
    assert reservation.effective_cap_quota_eq_snapshot == 100
    # 核对 reservation、service.reserve、command 满足 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 的预期…
    assert await service.reserve(command) == reservation
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 通过
    with pytest.raises(ProviderCapExceededError):
        # 等待 service.reserve 完成 test_default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 此阶段的边界操作
        await service.reserve(_command(None, "default-overflow", "1"))
    # 等待 service.release 完成 test_default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 此阶段的边界操作
    await service.release(reservation.id)
    # 为 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 准备 late 场景数据
    late = await service.settle(reservation.id, Decimal("30"))
    # 核对 late.status.value 满足 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 的预期契约
    assert late.status.value == "late_settled"
    # 核对 Await.settled_quota_eq、repository.projection、command 满足 default_key_quota_caps_whole_cycle_and_preserves_lifec…
    assert (await repository.projection(command)).settled_quota_eq == 30
    # 为 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 准备 configured 场景数据
    configured = _published(lines=(ProviderCapLine(1, Decimal("1")),))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 通过
    with pytest.raises(ProviderCapConflictError, match="snapshot changed"):
        # 等待 service.reserve 完成 test_default_key_quota_caps_whole_cycle_and_preserves_lifecycle_and_mode 此阶段的边界操作
        await service.reserve(_command(configured, "mode-change", "1"))


@pytest.mark.asyncio
async def test_once_only_budget_can_apply_a_new_ratio_without_forgetting_original_liability():
    from app.domains.supply.provider_caps import reservation_boundary

    repository = InMemoryProviderCapRepository()
    service = ProviderCapReservationService(repository)
    first = _command(None, "before-boundary", "30")
    reserved = await service.reserve(first, issuance=True)
    configured = _published()
    assert reservation_boundary(NOW, configured, issuance=True) == configured.effective_from_cycle_key
    # Regular quota 54 and exemption 10 leave 34 after the original 30 in flight.
    with pytest.raises(ProviderCapExceededError):
        await service.reserve(_command(configured, "too-much", "35"), issuance=True)
    current = await service.reserve(_command(configured, "after-boundary", "34"), issuance=True)
    assert current.effective_cap_quota_eq_snapshot == 64
    assert reserved.effective_cap_quota_eq_snapshot == 100
    late = await service.settle(reserved.id, Decimal("30"))
    assert late.candidate_exempt_quota_eq == 0
    projection = await repository.projection(first)
    assert projection.settled_quota_eq == 30 and projection.inflight_quota_eq == 34
    assert projection.effective_cap_quota_eq == 64
