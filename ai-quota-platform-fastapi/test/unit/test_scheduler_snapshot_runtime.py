"""覆盖测试模块 test scheduler snapshot runtime 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_scheduler_snapshot_runtime 的职责、边界和可观察行为。
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_scheduler_snapshot_runtime 使用标准接口完成其职责
from decimal import Decimal

# 复用真实实现 app.domains.supply.scheduler_runtime，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime import (
    CandidateFacts,
    CandidateSnapshot,
    NativeBalance,
    SnapshotBucket,
    SnapshotMetadata,
    UpstreamWindow,
    UpstreamWindowStatus,
    WindowType,
    deserialize_candidate_snapshot,
    serialize_candidate_snapshot,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 1, tzinfo=UTC)


# 业务意图：验证 方法 test_snapshot_roundtrip_preserves_native_resource_and_availability_mode 覆盖的业务场景、约束条件和异常边界。
def test_snapshot_roundtrip_preserves_native_resource_and_availability_mode() -> None:
    """验证 方法 test_snapshot_roundtrip_preserves_native_resource_and_availability_mode 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 CandidateFacts 获取 candidate，供后续业务分支继续处理。
    candidate = CandidateFacts(
        scope_key="enterprise:7",
        pool_id=11,
        provider_id=3,
        account_id=5,
        availability_mode="prepaid_balance",
        native_balances=(
            NativeBalance(
                native_resource_code="vendor:product-a",
                remaining_value=Decimal("50"),
                unit="credit",
                observed_at=NOW,
                stale_at=NOW + timedelta(minutes=10),
                floor_value=Decimal("5"),
            ),
        ),
        windows=(
            UpstreamWindow(
                window_type=WindowType.BALANCE,
                native_resource_code="vendor:product-a",
                status=UpstreamWindowStatus.AVAILABLE,
                observed_at=NOW,
                stale_at=NOW + timedelta(minutes=10),
                remaining_value=Decimal("50"),
                unit="credit",
                quality="exact",
            ),
        ),
    )
    # 调用 SnapshotMetadata 获取 metadata，供后续业务分支继续处理。
    metadata = SnapshotMetadata(
        version=1,
        fencing_token=1,
        outbox_watermark=0,
        generated_at=NOW,
        data_fresh_until=NOW + timedelta(minutes=1),
    )
    # 调用 CandidateSnapshot 获取 snapshot，供后续业务分支继续处理。
    snapshot = CandidateSnapshot(
        SnapshotBucket("enterprise:7", 11, "gpt-4.1", 7),
        (candidate,),
        metadata,
    )
    # 调用 deserialize_candidate_snapshot 获取 restored，供后续业务分支继续处理。
    restored = deserialize_candidate_snapshot(serialize_candidate_snapshot(snapshot), metadata)
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = restored.candidates[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item.availability_mode == "prepaid_balance"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item.native_balances[0].native_resource_code == "vendor:product-a"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item.windows[0].native_resource_code == "vendor:product-a"
