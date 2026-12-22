"""覆盖测试模块 test quota projection persistence 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_quota_projection_persistence 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_quota_projection_persistence 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_quota_projection_persistence 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_quota_projection_persistence 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import (
    AccountQuotaProjectionService,
    InMemoryQuotaProjectionRepository,
    PersistQuotaObservationCommand,
    QuotaDataQuality,
    QuotaErrorCategory,
    QuotaFailure,
    QuotaObservationResult,
    QuotaObservationSource,
    QuotaObservationStatus,
    QuotaProjectionConflictError,
    QuotaResourceKey,
    QuotaWindowSnapshot,
    QuotaWindowStatus,
    QuotaWindowType,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 7, 21, 12, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 _balance 所需的输入、状态或替身。
def _balance(
    code: str,
    remaining: Decimal,
    *,
    observed_at: datetime = NOW,
) -> QuotaWindowSnapshot:
    """为测试场景构造 方法 _balance 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaWindowSnapshot(
        window_type=QuotaWindowType.BALANCE,
        native_resource_code=code,
        status=(QuotaWindowStatus.AVAILABLE if remaining > 0 else QuotaWindowStatus.EXHAUSTED),
        limit_value=None,
        used_value=None,
        remaining_value=remaining,
        utilization=None,
        unit=code,
        reset_at=None,
        observed_at=observed_at,
        stale_at=observed_at + timedelta(hours=6),
        source=QuotaObservationSource.ACTIVE_HTTP,
        quality=QuotaDataQuality.EXACT,
    )


# 业务意图：为测试场景构造 方法 _result 所需的输入、状态或替身。
def _result(
    *resources: QuotaWindowSnapshot,
    observed_at: datetime = NOW,
    payload_hash: str | None = "a" * 64,
) -> QuotaObservationResult:
    """为测试场景构造 方法 _result 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaObservationResult(
        account_id=42,
        source_code="deepseek_balance",
        source_version="v1",
        status=QuotaObservationStatus.SUCCEEDED,
        resources=tuple(resources) or (_balance("CNY", Decimal("80"), observed_at=observed_at),),
        observed_at=observed_at,
        completed_at=observed_at + timedelta(milliseconds=125),
        payload_hash=payload_hash,
        metadata={"provider": "deepseek"},
    )


# 业务意图：为测试场景构造 方法 _command 所需的输入、状态或替身。
def _command(result: QuotaObservationResult) -> PersistQuotaObservationCommand:
    """为测试场景构造 方法 _command 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return PersistQuotaObservationCommand(
        enterprise_id=7,
        scope_key="enterprise:7",
        source=QuotaObservationSource.ACTIVE_HTTP,
        result=result,
    )


# 业务意图：验证 方法 test_projection_persists_only_resources_returned_by_source 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_projection_persists_only_resources_returned_by_source() -> None:
    """验证 方法 test_projection_persists_only_resources_returned_by_source 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryQuotaProjectionRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryQuotaProjectionRepository()
    # 调用 _result 获取 result，供后续业务分支继续处理。
    result = _result(_balance("CNY", Decimal("80")), _balance("USD", Decimal("5")))
    # 调用 persist 获取 persisted，供后续业务分支继续处理。
    persisted = await AccountQuotaProjectionService(repository).persist(_command(result))

    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = {
        QuotaResourceKey(QuotaWindowType.BALANCE, "CNY"),
        QuotaResourceKey(QuotaWindowType.BALANCE, "USD"),
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.applied_resources == frozenset(expected)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.resource_versions == {key: 1 for key in expected}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.observations) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.resources) == 2


# 业务意图：验证 方法 test_exact_replay_is_idempotent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_exact_replay_is_idempotent() -> None:
    """验证 方法 test_exact_replay_is_idempotent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryQuotaProjectionRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryQuotaProjectionRepository()
    # 调用 AccountQuotaProjectionService 获取 service，供后续业务分支继续处理。
    service = AccountQuotaProjectionService(repository)
    # 调用 _command 获取 command，供后续业务分支继续处理。
    command = _command(_result())
    # 调用 persist 获取 first，供后续业务分支继续处理。
    first = await service.persist(command)
    # 调用 persist 获取 replay，供后续业务分支继续处理。
    replay = await service.persist(command)

    # 调用 QuotaResourceKey 获取 key，供后续业务分支继续处理。
    key = QuotaResourceKey(QuotaWindowType.BALANCE, "CNY")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.observation_id == first.observation_id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.observation_replayed
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.replayed_resources == frozenset({key})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.applied_resources == frozenset()


# 业务意图：验证 方法 test_newer_projection_updates_and_older_evidence_is_ignored 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_newer_projection_updates_and_older_evidence_is_ignored() -> None:
    """验证 方法 test_newer_projection_updates_and_older_evidence_is_ignored 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryQuotaProjectionRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryQuotaProjectionRepository()
    # 调用 AccountQuotaProjectionService 获取 service，供后续业务分支继续处理。
    service = AccountQuotaProjectionService(repository)
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(_command(_result()))
    # 调用 QuotaResourceKey 获取 key，供后续业务分支继续处理。
    key = QuotaResourceKey(QuotaWindowType.BALANCE, "CNY")

    # 准备 newer_at，作为当前流程的中间状态或输出数据。
    newer_at = NOW + timedelta(minutes=1)
    # 调用 persist 获取 newer，供后续业务分支继续处理。
    newer = await service.persist(
        _command(
            _result(
                _balance("CNY", Decimal("60"), observed_at=newer_at),
                observed_at=newer_at,
                payload_hash="b" * 64,
            )
        )
    )
    # 准备 older_at，作为当前流程的中间状态或输出数据。
    older_at = NOW - timedelta(minutes=1)
    # 调用 persist 获取 older，供后续业务分支继续处理。
    older = await service.persist(
        _command(
            _result(
                _balance("CNY", Decimal("90"), observed_at=older_at),
                observed_at=older_at,
                payload_hash="c" * 64,
            )
        )
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert newer.resource_versions == {key: 2}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert older.stale_resources == frozenset({key})
    # 准备 projection，作为当前流程的中间状态或输出数据。
    projection = repository.resources[("enterprise:7", 42, key)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.snapshot.remaining_value == Decimal("60")


# 业务意图：验证 方法 test_same_timestamp_conflict_rolls_back_observation_and_projection 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_same_timestamp_conflict_rolls_back_observation_and_projection() -> None:
    """验证 方法 test_same_timestamp_conflict_rolls_back_observation_and_projection 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryQuotaProjectionRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryQuotaProjectionRepository()
    # 调用 AccountQuotaProjectionService 获取 service，供后续业务分支继续处理。
    service = AccountQuotaProjectionService(repository)
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(_command(_result()))
    # 调用 dict 获取 before_resources，供后续业务分支继续处理。
    before_resources = dict(repository.resources)
    # 调用 dict 获取 before_observations，供后续业务分支继续处理。
    before_observations = dict(repository.observations)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaProjectionConflictError):
        # 调用 persist 完成当前阶段的外部交互或状态处理。
        await service.persist(_command(_result(_balance("CNY", Decimal("50")), payload_hash="d" * 64)))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert repository.resources == before_resources
    # 保证内部不变量成立，避免无效状态继续传播。
    assert repository.observations == before_observations


# 业务意图：验证 方法 test_failed_observation_is_durable_but_preserves_last_valid_balance 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_failed_observation_is_durable_but_preserves_last_valid_balance() -> None:
    """验证 方法 test_failed_observation_is_durable_but_preserves_last_valid_balance 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 InMemoryQuotaProjectionRepository 获取 repository，供后续业务分支继续处理。
    repository = InMemoryQuotaProjectionRepository()
    # 调用 AccountQuotaProjectionService 获取 service，供后续业务分支继续处理。
    service = AccountQuotaProjectionService(repository)
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await service.persist(_command(_result()))
    # 调用 QuotaResourceKey 获取 key，供后续业务分支继续处理。
    key = QuotaResourceKey(QuotaWindowType.BALANCE, "CNY")
    # 准备 before，作为当前流程的中间状态或输出数据。
    before = repository.resources[("enterprise:7", 42, key)].snapshot
    # 准备 failed_at，作为当前流程的中间状态或输出数据。
    failed_at = NOW + timedelta(minutes=1)
    # 调用 QuotaObservationResult 获取 failure，供后续业务分支继续处理。
    failure = QuotaObservationResult(
        account_id=42,
        source_code="deepseek_balance",
        source_version="v1",
        status=QuotaObservationStatus.FAILED,
        resources=(),
        observed_at=failed_at,
        completed_at=failed_at + timedelta(seconds=1),
        payload_hash=None,
        failure=QuotaFailure(
            QuotaErrorCategory.TRANSPORT,
            "quota_transport_unavailable",
            True,
        ),
    )

    # 调用 persist 获取 persisted，供后续业务分支继续处理。
    persisted = await service.persist(_command(failure))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.applied_resources == frozenset()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.observations) == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert repository.resources[("enterprise:7", 42, key)].snapshot == before


# 业务意图：验证 方法 test_scope_owner_must_match 覆盖的业务场景、约束条件和异常边界。
def test_scope_owner_must_match() -> None:
    """验证 方法 test_scope_owner_must_match 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="scope_key"):
        # 调用 PersistQuotaObservationCommand 完成当前阶段的外部交互或状态处理。
        PersistQuotaObservationCommand(
            enterprise_id=7,
            scope_key="enterprise:8",
            source=QuotaObservationSource.ACTIVE_HTTP,
            result=_result(),
        )
