"""批量 outbox 保持逐条成本幂等、桶去重、发布原子性与坏事件隔离。"""

# 使用事务顺序替身验证边界，不依赖部署数据库。
from datetime import datetime

# 装配 SimpleNamespace 依赖，使 test_outbox_batch_projection 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_outbox_batch_projection 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_outbox_batch_projection 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import background_runtime as runtime


@pytest.mark.asyncio
async def test_batch_consumes_all_cost_before_deduplicated_projection(monkeypatch: pytest.MonkeyPatch) -> None:
    """全部成本先提交；同桶仅重算一次，迟到桶与其他租户不被跳过。"""
    # 三事件中两个命中同桶，第三个命中另一企业的迟到桶。
    now = datetime(2026, 9, 25, 12)
    # 为 batch_consumes_all_cost_before_deduplicated_projection 准备 earlier 场景数据
    earlier = datetime(2026, 9, 24, 12)
    # 按此处筛选与映射规则准备 events，限定后续处理的数据范围
    events = [
        SimpleNamespace(
            event_type="usage_valued",
            event_id=str(i),
            payload_hash=str(i),
            payload={},
            published_at=None,
            publish_attempts=0,
            last_error_code="old",
        )
        for i in range(3)
    ]
    # 为 batch_consumes_all_cost_before_deduplicated_projection 准备 db 场景数据
    db = AsyncMock()
    # 为 batch_consumes_all_cost_before_deduplicated_projection 准备 db.__aenter__.return_value 场景数据
    db.__aenter__.return_value = db
    # 为 batch_consumes_all_cost_before_deduplicated_projection 准备 db.scalars.return_value 场景数据
    db.scalars.return_value = SimpleNamespace(all=lambda: events)
    # 为 batch_consumes_all_cost_before_deduplicated_projection 准备 consumer 场景数据
    consumer = SimpleNamespace(consume=AsyncMock())
    # 认领 SQL 留给真实并发测试，此处固定批成员验证消费事务时序。
    monkeypatch.setattr(runtime, "_outbox_candidate_ids", AsyncMock(return_value=[1]))
    # 为 batch_consumes_all_cost_before_deduplicated_projection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "_claim_outbox_events", AsyncMock(return_value=events))
    # 为 batch_consumes_all_cost_before_deduplicated_projection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "async_session", lambda: db)
    # 为 batch_consumes_all_cost_before_deduplicated_projection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "UsageValuedCostingConsumer", lambda _: consumer)
    # 为 batch_consumes_all_cost_before_deduplicated_projection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "_now", lambda: now)

    async def collect(_session, event, *, usage_buckets, health_buckets, consume_cost):
        """首次普通事实查询前必须已消费所有成本，避免 RR 旧快照。"""
        # 断言真实 orchestrator 的调用顺序，而不是在替身里执行成本消费。
        assert consumer.consume.await_count == 3
        # 核对 consume_cost 满足 collect 的预期契约
        assert not consume_cost
        # 为 collect 准备 key 场景数据
        key = (7, now) if event.event_id != "2" else (8, earlier)
        # 通过 usage_buckets.add 维护 collect 的阶段集合，使后续成员处理基于最新状态
        usage_buckets.add(key)
        # 通过 health_buckets.add 维护 collect 的阶段集合，使后续成员处理基于最新状态
        health_buckets.add((key[0], 31, key[1]))

    async def rebuild(*_args, **_kwargs):
        """重建前不能有任何事件被标记成功。"""
        # 核对 all、event.published_at、events 满足 rebuild 的预期契约
        assert all(event.published_at is None for event in events)

    # 只替换 I/O；去重、排序和发布仍执行生产实现。
    usage = AsyncMock(side_effect=rebuild)
    # 为 batch_consumes_all_cost_before_deduplicated_projection 准备 health 场景数据
    health = AsyncMock(side_effect=rebuild)
    # 为 batch_consumes_all_cost_before_deduplicated_projection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "_process_outbox_event", collect)
    # 为 batch_consumes_all_cost_before_deduplicated_projection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "rebuild_usage_buckets", usage)
    # 为 batch_consumes_all_cost_before_deduplicated_projection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "_rebuild_account_health_bucket", health)
    # 核对 runtime.run_outbox_dispatch_pass 满足 batch_consumes_all_cost_before_deduplicated_projection 的预期契约
    assert await runtime.run_outbox_dispatch_pass() == 3
    # 整批入口一次接收去重小时，内部再按租户/日复用事实。
    assert usage.await_count == 1 and health.await_count == 2
    # 核对 usage.await_args.args、now、earlier 满足 batch_consumes_all_cost_before_deduplicated_projection 的预期契约
    assert usage.await_args.args[1] == {(7, now), (8, earlier)}
    # 核对 all、event、events、event.published_at、now 满足 batch_consumes_all_cost_before_deduplicated_projection 的预期契约
    assert all(
        event.published_at == now and event.publish_attempts == 1 and event.last_error_code is None for event in events
    )
    # 核对 batch_consumes_all_cost_before_deduplicated_projection 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_awaited_once()
    # 核对 batch_consumes_all_cost_before_deduplicated_projection 的调用或失败契约，防止仅返回成功而漏验副作用
    db.rollback.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure_stage", ["cost", "projection", "commit"])
async def test_batch_failure_rolls_back_before_individual_fallback(
    monkeypatch: pytest.MonkeyPatch, failure_stage: str
) -> None:
    """整批失败不确认发布，释放事务后逐条定位坏事件并沿用退避。"""
    # 单条也经过相同批处理边界；错误可以发生在成本、聚合或最终提交。
    event = SimpleNamespace(
        event_type="usage_valued",
        event_id="bad",
        payload_hash="hash",
        payload={},
        published_at=None,
        publish_attempts=0,
        last_error_code=None,
    )
    # 为 batch_failure_rolls_back_before_individual_fallback 准备 db 场景数据
    db = AsyncMock()
    # 为 batch_failure_rolls_back_before_individual_fallback 准备 db.__aenter__.return_value 场景数据
    db.__aenter__.return_value = db
    # 为 batch_failure_rolls_back_before_individual_fallback 准备 db.scalars.return_value 场景数据
    db.scalars.return_value = SimpleNamespace(all=lambda: [event])
    # 为 batch_failure_rolls_back_before_individual_fallback 准备 consumer 场景数据
    consumer = SimpleNamespace(consume=AsyncMock(side_effect=RuntimeError("cost") if failure_stage == "cost" else None))
    # 认领 SQL 留给真实并发测试，此处固定批成员验证消费事务时序。
    monkeypatch.setattr(runtime, "_outbox_candidate_ids", AsyncMock(return_value=[1]))
    # 为 batch_failure_rolls_back_before_individual_fallback 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "_claim_outbox_events", AsyncMock(return_value=[event]))
    # 为 batch_failure_rolls_back_before_individual_fallback 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "async_session", lambda: db)
    # 为 batch_failure_rolls_back_before_individual_fallback 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "UsageValuedCostingConsumer", lambda _: consumer)
    # 为 batch_failure_rolls_back_before_individual_fallback 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        runtime,
        "_process_outbox_event",
        AsyncMock(side_effect=RuntimeError("projection") if failure_stage == "projection" else None),
    )
    # 依据 failure_stage 区分处理路径，保证 test_batch_failure_rolls_back_before_individual_fallback 只执行适用分支
    if failure_stage == "commit":
        # 提交失败必须回滚，不能把内存中的标记当成已发布。
        db.commit.side_effect = RuntimeError("commit")

    async def fallback():
        """失败批次必须退出 session 后才可重新认领单条。"""
        # 核对 fallback 的调用或失败契约，防止仅返回成功而漏验副作用
        db.rollback.assert_awaited_once()
        # 核对 fallback 的调用或失败契约，防止仅返回成功而漏验副作用
        db.__aexit__.assert_awaited_once()
        # 将 此分支约定的值 交还调用方，作为 fallback 的处理结果
        return 1

    # fallback 的返回值是实际成功单条数，不伪报失败批次成功。
    monkeypatch.setattr(runtime, "_run_outbox_dispatch_individual_pass", fallback)
    # 核对 runtime.run_outbox_dispatch_pass 满足 batch_failure_rolls_back_before_individual_fallback 的预期契约
    assert await runtime.run_outbox_dispatch_pass() == 1
