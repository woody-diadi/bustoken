"""后台明细日志的轮次隔离、采样和真实任务异常分支回归。"""

# 模块说明：实现 test_poller_item_logging 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_poller_item_logging 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime 依赖，使 test_poller_item_logging 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 logging 依赖，使 test_poller_item_logging 使用标准接口完成其职责
import logging

# 装配 SimpleNamespace 依赖，使 test_poller_item_logging 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock, Mock 依赖，使 test_poller_item_logging 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 pytest 依赖，使 test_poller_item_logging 使用标准接口完成其职责
import pytest

# 复用真实实现 app.background，避免在本模块复制其规则
from app.background import claims, item_logging

# 复用真实实现 app.background.claims，避免在本模块复制其规则
from app.background.claims import JobClaim

# 复用真实实现 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import ItemLogSampler, item_scope, log_item_result, pass_log_context

# 复用真实实现 app.background.registry，避免在本模块复制其规则
from app.background.registry import Job

# 复用真实实现 app.background.results，避免在本模块复制其规则
from app.background.results import collect_pass_counts

# 复用真实实现 app.background.runtime，避免在本模块复制其规则
from app.background.runtime import Poller


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 9, 11, tzinfo=UTC)


# 业务意图：保留查询结果的同步 scalars/all 契约。
class Rows:
    """保留查询结果的同步 scalars/all 契约。"""

    # 验证 init 场景，覆盖预期结果与失败语义。
    def __init__(self, rows: list) -> None:
        # 准备 self.rows，作为当前流程的中间状态或输出数据。
        self.rows = rows

    # 业务意图：返回可读取的标量列表。
    def scalars(self) -> Rows:
        """返回可读取的标量列表。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：返回当前批次。
    def all(self) -> list:
        """返回当前批次。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows

    # 业务意图：支持标量结果迭代。
    def __iter__(self):
        """支持标量结果迭代。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return iter(self.rows)


# 业务意图：仅替代 I/O；由被测业务函数决定分支、计数和日志。
class Session:
    """仅替代 I/O；由被测业务函数决定分支、计数和日志。"""

    # 验证 init 场景，覆盖预期结果与失败语义。
    def __init__(self, *batches: list, scalar=None) -> None:
        # 调用 AsyncMock 获取 self.execute，供后续业务分支继续处理。
        self.execute = AsyncMock(side_effect=[Rows(batch) for batch in batches])
        # 调用 AsyncMock 获取 self.scalar，供后续业务分支继续处理。
        self.scalar = AsyncMock(return_value=scalar)
        # 调用 AsyncMock 获取 self.scalars，供后续业务分支继续处理。
        self.scalars = AsyncMock(return_value=Rows([]))
        # 调用 AsyncMock 获取 self.get，供后续业务分支继续处理。
        self.get = AsyncMock(return_value=None)
        # 调用 AsyncMock 获取 self.commit，供后续业务分支继续处理。
        self.commit = AsyncMock()
        # 调用 AsyncMock 获取 self.rollback，供后续业务分支继续处理。
        self.rollback = AsyncMock()
        # 调用 AsyncMock 获取 self.flush，供后续业务分支继续处理。
        self.flush = AsyncMock()
        # 调用 AsyncMock 获取 self.delete，供后续业务分支继续处理。
        self.delete = AsyncMock()

    # 业务意图：进入测试会话。
    async def __aenter__(self) -> Session:
        """进入测试会话。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：异常仍由被测业务处理。
    async def __aexit__(self, *_args) -> bool:
        """异常仍由被测业务处理。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 业务意图：模拟外层事务。
    def begin(self) -> Session:
        """模拟外层事务。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：模拟独立业务项的 savepoint。
    def begin_nested(self) -> Session:
        """模拟独立业务项的 savepoint。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self


# 业务意图：绕开 scheduled logger 的独立路由，捕获真正输出的明细。
@pytest.fixture(autouse=True)
def item_logs(monkeypatch, caplog):
    """绕开 scheduled logger 的独立路由，捕获真正输出的明细。"""
    # 准备 logger，作为当前流程的中间状态或输出数据。
    logger = item_logging.logger
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(logger, "propagate", False)
    # 调用 addHandler 完成当前阶段的外部交互或状态处理。
    logger.addHandler(caplog.handler)
    # 调用 set_level 完成当前阶段的外部交互或状态处理。
    caplog.set_level(logging.INFO, logger=logger.name)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pass_log_context("测试任务(test)", "pass-test", "test-owner", ItemLogSampler()):
            # 执行当前表达式，保持其副作用和初始化时序。
            yield caplog
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 removeHandler 完成当前阶段的外部交互或状态处理。
        logger.removeHandler(caplog.handler)


# 业务意图：同一单号跨轮次只采样重复等待，原因/状态变化和每次失败都可见。
def test_waiting_states_are_sampled_but_changes_and_failures_are_visible(monkeypatch, item_logs) -> None:
    """同一单号跨轮次只采样重复等待，原因/状态变化和每次失败都可见。"""
    # 准备 clock，作为当前流程的中间状态或输出数据。
    clock = [0.0]
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(item_logging, "monotonic", lambda: clock[0])
    # 调用 ItemLogSampler 获取 sampler，供后续业务分支继续处理。
    sampler = ItemLogSampler(1800)
    # 遍历 [('one', 'pending', 'missing_fx'), ('two', 'pending', 'missing_fx'), ('…，逐项执行当前集合的处理逻辑。
    for pass_id, status, reason in [
        ("one", "pending", "missing_fx"),
        ("two", "pending", "missing_fx"),
        ("three", "pending", "missing_version"),
        ("four", "failed", "rejected"),
        ("five", "failed", "rejected"),
    ]:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pass_log_context("成本补偿(costing-compensation)", pass_id, "owner", sampler):
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(status, entity="cost", identifiers={"event_id": "event-12"}, reason_code=reason)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(item_logs.records) == 4
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "pass_id=two" not in item_logs.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "pass_id=three" in item_logs.text and "suppressed=1" in item_logs.text
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pass_log_context("job", "six", "owner", sampler):
        # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
        log_item_result("unknown", entity="attempt", identifiers={"request_id": "r1"})
        # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
        log_item_result("unknown", entity="attempt", identifiers={"request_id": "r1"})
        # 准备 clock[0]，作为当前流程的中间状态或输出数据。
        clock[0] = 1800
        # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
        log_item_result("unknown", entity="attempt", identifiers={"request_id": "r1"})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(item_logs.records) == 6
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "suppressed=1" in item_logs.records[-1].message


# 业务意图：缓存有界，企业和任务不同的同号业务项不会互相抑制。
def test_sampler_is_bounded_and_scoped_by_enterprise_and_job(item_logs) -> None:
    """缓存有界，企业和任务不同的同号业务项不会互相抑制。"""
    # 调用 ItemLogSampler 获取 sampler，供后续业务分支继续处理。
    sampler = ItemLogSampler(capacity=2)
    # 遍历 [('a', 1), ('a', 2), ('b', 1), ('a', 1)]，逐项执行当前集合的处理逻辑。
    for job, enterprise in [("a", 1), ("a", 2), ("b", 1), ("a", 1)]:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pass_log_context(job, "pass", "owner", sampler):
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "pending", entity="request", identifiers={"enterprise_id": enterprise, "request_id": "same"}
            )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(item_logs.records) == 4
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(sampler._seen) == 2


# 业务意图：成功无明细，正常跳过默认安静；异常原样抛出且不泄漏原始消息。
def test_success_is_silent_routine_skip_is_debug_and_error_keeps_identity(item_logs) -> None:
    """成功无明细，正常跳过默认安静；异常原样抛出且不泄漏原始消息。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with item_scope("task", {"task_id": 11}):
        # 执行当前业务语句，保持流程状态和副作用可追踪。
        pass
    # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
    log_item_result("skipped", entity="task", identifiers={"task_id": 11}, reason_code="not_due", routine=True)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not item_logs.records
    # 调用 RuntimeError 获取 error，供后续业务分支继续处理。
    error = RuntimeError("secret-value raw-provider-response")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError) as caught, item_scope("task", {"task_id": 11}):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise error
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value is error
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'task_id": 11' in item_logs.text and "pass_id=pass-test" in item_logs.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "error_type=RuntimeError" in item_logs.text and "test_poller_item_logging.py:" in item_logs.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "secret-value" not in item_logs.text and "raw-provider-response" not in item_logs.text


# 业务意图：实际 Poller 运行两个 job，子任务自动带对应轮次，退出后恢复外层。
@pytest.mark.asyncio
async def test_poller_threads_pass_id_through_concurrent_child_tasks_and_restores_context(
    monkeypatch, item_logs
) -> None:
    """实际 Poller 运行两个 job，子任务自动带对应轮次，退出后恢复外层。"""
    # 调用 Barrier 获取 barrier，供后续业务分支继续处理。
    barrier = asyncio.Barrier(2)
    # 准备 acquired，作为当前流程的中间状态或输出数据。
    acquired = {}

    # 验证 acquire 场景，覆盖预期结果与失败语义。
    async def acquire(name, _interval, **_kwargs):
        # 调用 JobClaim 获取 claim，供后续业务分支继续处理。
        claim = JobClaim("poller:" + name, "owner", 100, 60)
        # 准备 acquired[name]，作为当前流程的中间状态或输出数据。
        acquired[name] = claim
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return claim, 0.0

    # 验证 run 场景，覆盖预期结果与失败语义。
    async def run(label):
        # 调用 wait 完成当前阶段的外部交互或状态处理。
        await barrier.wait()

        # 验证 child 场景，覆盖预期结果与失败语义。
        async def child():
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result("failed", entity="task", identifiers={"task_id": label})

        # 调用 create_task 完成当前阶段的外部交互或状态处理。
        await asyncio.create_task(child())

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "claim_job", acquire)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "renew_job", AsyncMock(return_value=True))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "complete_job", AsyncMock(return_value={}))
    # 准备 jobs，作为当前流程的中间状态或输出数据。
    jobs = (
        Job("gateway-recovery", 1800, lambda: run("gateway")),
        Job("account-quota-poll", 1800, lambda: run("quota")),
    )
    # 调用 Poller 获取 poller，供后续业务分支继续处理。
    poller = Poller(jobs)
    # 调用 gather 完成当前阶段的外部交互或状态处理。
    await asyncio.gather(*(poller.run_once(job) for job in jobs))
    # 遍历 jobs，逐项执行当前集合的处理逻辑。
    for job in jobs:
        # 只核对条目事件，避免正常任务汇总 INFO 日志被计为重复条目。
        matching = [
            record.message
            for record in item_logs.records
            if record.name == item_logging.logger.name and "name=" + job.log_name in record.message
        ]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len(matching) == 1
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "pass_id=" + acquired[job.name].pass_id in matching[0]
    # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
    log_item_result("failed", entity="outer", identifiers={"task_id": "outer"})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "pass_id=pass-test" in item_logs.records[-1].message


# 业务意图：停机取消不伪装成业务失败，日志上下文仍恢复。
@pytest.mark.asyncio
async def test_cancellation_is_not_reported_as_item_failure(item_logs) -> None:
    """停机取消不伪装成业务失败，日志上下文仍恢复。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with (
        pytest.raises(asyncio.CancelledError),
        pass_log_context("inner", "cancelled", "owner", ItemLogSampler()),
        item_scope("task", {"task_id": 1}),
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise asyncio.CancelledError()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not item_logs.records
    # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
    log_item_result("pending", entity="outer", identifiers={"task_id": 2})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "pass_id=pass-test" in item_logs.text


# 业务意图：上游未知和被转为 unknown 的异常都携带请求号，保持不重派的恢复语义。
@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [None, TimeoutError("secret")])
async def test_gateway_unknown_logs_request_attempt_and_recovery_error(failure, item_logs) -> None:
    """上游未知和被转为 unknown 的异常都携带请求号，保持不重派的恢复语义。"""

    # 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
    from app.domains.accounting.gateway_runtime import (
        AttemptLifecycleStatus,
        GatewayRecoveryWorker,
        RecoveryDisposition,
        RecoveryEvidence,
        RequestLifecycleStatus,
    )

    # 调用 SimpleNamespace 获取 request，供后续业务分支继续处理。
    request = SimpleNamespace(status=RequestLifecycleStatus.UNKNOWN_USAGE)
    # 调用 SimpleNamespace 获取 attempt，供后续业务分支继续处理。
    attempt = SimpleNamespace(
        enterprise_id=7,
        request_id="gateway-12",
        attempt_no=2,
        status=AttemptLifecycleStatus.UNKNOWN_USAGE,
    )
    # 调用 SimpleNamespace 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = SimpleNamespace(recovery_candidates=AsyncMock(return_value=[(request, attempt)]))
    # 准备 recover，作为当前流程的中间状态或输出数据。
    recover = (
        AsyncMock(side_effect=failure)
        if failure
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else AsyncMock(return_value=RecoveryEvidence(RecoveryDisposition.UNKNOWN))
    )
    # 调用 run_once 获取 counts，供后续业务分支继续处理。
    counts = await GatewayRecoveryWorker(lifecycle, SimpleNamespace(recover=recover)).run_once(
        stale_before=NOW, now=NOW
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts["unknown"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"request_id": "gateway-12"' in item_logs.text and '"attempt_no": 2' in item_logs.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "status=unknown" in item_logs.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("error_type=TimeoutError" in item_logs.text) is bool(failure)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "secret" not in item_logs.text


# 业务意图：消费者正常返回失败也有明细；正常等待分摊/不适用不刷 INFO。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status,code,visible",
    [
        ("valued", None, False),
        ("not_applicable", None, False),
        ("pending", None, False),
        ("pending", "cost_version_missing", True),
        ("failed", "cost_rate_missing", True),
    ],
)
async def test_costing_result_logs_event_and_reason_only_when_actionable(
    monkeypatch, item_logs, status, code, visible
) -> None:
    """消费者正常返回失败也有明细；正常等待分摊/不适用不刷 INFO。"""

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import background_runtime as runtime

    # 调用 SimpleNamespace 获取 event，供后续业务分支继续处理。
    event = SimpleNamespace(
        event_id="cost-event",
        enterprise_id=7,
        aggregate_id="12",
        payload_hash="hash",
        payload={"request_id": "req-cost"},
    )
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session([12], [event])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "async_session", lambda: db)
    # 调用 SimpleNamespace 获取 consumer，供后续业务分支继续处理。
    consumer = SimpleNamespace(consume=AsyncMock(return_value=SimpleNamespace(status=status, failure_code=code)))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "UsageValuedCostingConsumer", lambda _factory: consumer)
    # 调用 run_costing_compensation_pass 获取 result，供后续业务分支继续处理。
    result = await runtime.run_costing_compensation_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result[status] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert bool(item_logs.records) is visible
    # 根据 visible 选择对应业务分支。
    if visible:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "cost-event" in item_logs.text and "req-cost" in item_logs.text and code in item_logs.text


# 业务意图：额度采集正常返回 failure 时不再只有失败计数。
@pytest.mark.asyncio
async def test_quota_returned_failure_logs_account(monkeypatch, item_logs) -> None:
    """额度采集正常返回 failure 时不再只有失败计数。"""

    # 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
    from app.domains.supply.quota_runtime import worker

    # 调用 SimpleNamespace 获取 claim，供后续业务分支继续处理。
    claim = SimpleNamespace(account_id=22, enterprise_id=7, lease_owner="lease")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_claim_due_poll_states", AsyncMock(side_effect=[[claim], []]))
    # 调用 SimpleNamespace 获取 result，供后续业务分支继续处理。
    result = SimpleNamespace(failure=SimpleNamespace(code="upstream_unauthorized"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "fetch_account_quota", AsyncMock(return_value=SimpleNamespace(result=result)))
    # 日志测试隔离容量收尾的数据库访问；容量服务由真实 SQLite 用例验证。
    monkeypatch.setattr("app.domains.supply.capacity_estimation.finalize_pending_capacities", AsyncMock(return_value=0))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with collect_pass_counts() as counts:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await worker.run_account_quota_poll_pass() == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts.failed == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"account_id": 22' in item_logs.text and "upstream_unauthorized" in item_logs.text


# 业务意图：健康探测和模型同步的非异常失败都能定位对应账户/任务。
@pytest.mark.asyncio
async def test_local_health_and_model_sync_returned_failures_have_identifiers(monkeypatch, item_logs) -> None:
    """健康探测和模型同步的非异常失败都能定位对应账户/任务。"""

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import local_inference_worker as worker

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_claim_local_probes", AsyncMock(side_effect=[[(22, "token")], []]))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_renew_probe_claim", AsyncMock(return_value=True))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        worker, "_run_probe_claim", AsyncMock(return_value={"status": "unauthorized", "diagnostic_code": "AUTH_FAILED"})
    )
    # 调用 run_local_inference_health_pass 完成当前阶段的外部交互或状态处理。
    await worker.run_local_inference_health_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"account_id": 22' in item_logs.text and "AUTH_FAILED" in item_logs.text
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_claim_model_sync_tasks", AsyncMock(side_effect=[[(31, "token")], []]))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_renew_model_sync_claim", AsyncMock(return_value=True))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_process_model_sync_claim", AsyncMock(return_value="partial"))
    # 调用 run_local_inference_model_sync_pass 完成当前阶段的外部交互或状态处理。
    await worker.run_local_inference_model_sync_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"task_id": 31' in item_logs.text and "status=partial" in item_logs.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "token" not in item_logs.text


# 业务意图：模型同步保存的账户级原因也进入日志，而非只有父任务 ID。
@pytest.mark.asyncio
async def test_model_sync_account_failure_details_are_logged_after_commit(monkeypatch, item_logs) -> None:
    """模型同步保存的账户级原因也进入日志，而非只有父任务 ID。"""

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import local_inference_worker as worker

    # 调用 SimpleNamespace 获取 task，供后续业务分支继续处理。
    task = SimpleNamespace(
        id=31,
        enterprise_id=7,
        requested_by_user_id=9,
        status="partial",
        discovered_count=1,
        missing_count=0,
        failed_count=1,
        result_summary={"failures": [{"account_id": 22, "error_code": "LOCAL_UNREACHABLE"}]},
    )
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session()
    # 准备 db.get.return_value，作为当前流程的中间状态或输出数据。
    db.get.return_value = task
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "async_session", lambda: db)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "process_model_sync", AsyncMock(return_value=task))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker.AuditService, "log", AsyncMock())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await worker._process_model_sync_claim(31, "lease-secret") == "partial"
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    db.commit.assert_awaited_once()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"task_id": 31' in item_logs.text and '"account_id": 22' in item_logs.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "LOCAL_UNREACHABLE" in item_logs.text and "lease-secret" not in item_logs.text


# 业务意图：业务 outbox 和审计 outbox 保留各自的幂等事件号。
@pytest.mark.asyncio
async def test_outbox_failures_include_stable_event_ids(monkeypatch, item_logs) -> None:
    """业务 outbox 和审计 outbox 保留各自的幂等事件号。"""

    # 复用真实实现 app.core，避免在本模块复制其规则
    from app.core import database

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import background_runtime as runtime

    # 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
    from app.domains.platform.services import audit_service

    # 调用 SimpleNamespace 获取 event，供后续业务分支继续处理。
    event = SimpleNamespace(id=1, event_id="business-event", enterprise_id=7, aggregate_id="usage-12", payload={})
    # 认领 SQL 由真实 MySQL 回归覆盖，此处只保留单条错误日志边界。
    monkeypatch.setattr(runtime, "_outbox_candidate_ids", AsyncMock(return_value=[event.id]))
    # 为 outbox_failures_include_stable_event_ids 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "_claim_outbox_events", AsyncMock(return_value=[event]))
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session(scalar=event)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "async_session", lambda: db)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "_process_outbox_event", AsyncMock(side_effect=RuntimeError("private payload")))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await runtime._run_outbox_dispatch_individual_pass() == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "business-event" in item_logs.text
    # 调用 SimpleNamespace 获取 audit_event，供后续业务分支继续处理。
    audit_event = SimpleNamespace(event_id="audit-event", enterprise_id=7, publish_attempts=0)
    # 准备 db.scalar.return_value，作为当前流程的中间状态或输出数据。
    db.scalar.return_value = audit_event
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(database, "async_session", lambda: db)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "transactional_session", lambda session: session)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service.settings, "AUDIT_OUTBOX_BATCH_SIZE", 1)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "_apply_audit_event", AsyncMock(side_effect=RuntimeError("private payload")))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await audit_service.run_audit_outbox_pass() == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "audit-event" in item_logs.text and "retry_at=2026-" in item_logs.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "private payload" not in item_logs.text


# 业务意图：文件补偿失败可定位到审计条目与原始请求，保留待重试文件。
@pytest.mark.asyncio
async def test_request_audit_spool_failure_keeps_entry_and_request_ids(monkeypatch, tmp_path, item_logs) -> None:
    """文件补偿失败可定位到审计条目与原始请求，保留待重试文件。"""

    # 复用真实实现 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import request_audit as audit

    # 准备 path，作为当前流程的中间状态或输出数据。
    path = tmp_path / "delivery.json"
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    path.write_text('{"id":"audit-entry","enterprise_id":7,"request_id":"req-audit"}', encoding="utf-8")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit, "persist", AsyncMock(side_effect=RuntimeError("unavailable")))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError):
        # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
        await audit.run_request_audit_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert path.exists()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "audit-entry" in item_logs.text and "req-audit" in item_logs.text


# 业务意图：完整性失败不再丢弃企业范围和首个损坏原因。
@pytest.mark.asyncio
async def test_content_integrity_failure_logs_enterprise_and_reason(monkeypatch, tmp_path, item_logs) -> None:
    """完整性失败不再丢弃企业范围和首个损坏原因。"""

    # 复用真实实现 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import content_integrity_verification as runtime

    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session()
    # 调用 Rows 获取 db.scalars.return_value，供后续业务分支继续处理。
    db.scalars.return_value = Rows([7])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "async_session", lambda: db)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "configured_store", lambda: (SimpleNamespace(directory=tmp_path), "available"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        runtime,
        "verify_chain",
        AsyncMock(
            return_value={
                "chain_status": "invalid",
                "status": "failed",
                "first_error": "event_mismatch:12",
            }
        ),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError):
        # 调用 run_content_integrity_pass 完成当前阶段的外部交互或状态处理。
        await runtime.run_content_integrity_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"enterprise_id": 7' in item_logs.text and "event_mismatch:12" in item_logs.text


# 业务意图：关账和物化周期失败分别定位到关账单元和成本版本。
@pytest.mark.asyncio
async def test_subscription_closing_and_lifecycle_errors_keep_unit_ids(monkeypatch, item_logs) -> None:
    """关账和物化周期失败分别定位到关账单元和成本版本。"""

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import background_runtime as runtime

    # 复用真实实现 app.domains.costing.application，避免在本模块复制其规则
    from app.domains.costing.application import SubscriptionBillingSchedule

    # 复用真实实现 app.domains.costing.background，避免在本模块复制其规则
    from app.domains.costing.background import SubscriptionLifecycleWorker

    # 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
    from app.domains.costing.contracts import CostingError

    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session([101], [])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "async_session", lambda: db)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        runtime,
        "SubscriptionClosingService",
        lambda _repository: SimpleNamespace(
            run_batch=AsyncMock(side_effect=CostingError("close_fx_missing")),
        ),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await runtime.run_subscription_closing_pass())["failed"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"unit_id": 101' in item_logs.text and "close_fx_missing" in item_logs.text
    # 调用 SimpleNamespace 获取 schedule，供后续业务分支继续处理。
    schedule = SimpleNamespace(
        cost_version_id=202,
        anchor_at=NOW,
        timezone_name="UTC",
        billing_interval="monthly",
        interval_count=1,
        custom_billing_rrule=None,
        next_cycle_no=1,
    )
    # 调用 SimpleNamespace 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = SimpleNamespace(due_schedules=AsyncMock(return_value=[schedule]))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(SubscriptionBillingSchedule, "generate", Mock(side_effect=CostingError("invalid_schedule")))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CostingError):
        # 调用 run_once 完成当前阶段的外部交互或状态处理。
        await SubscriptionLifecycleWorker(lifecycle).run_once(at=NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"cost_version_id": 202' in item_logs.text and "invalid_schedule" in item_logs.text


# 业务意图：额度周期及未知用量到期处理的异常保持原样传播，并记录业务标识。
@pytest.mark.asyncio
async def test_cycle_and_unknown_deadline_errors_keep_policy_and_request_ids(monkeypatch, item_logs) -> None:
    """额度周期及未知用量到期处理的异常保持原样传播，并记录业务标识。"""

    # 复用真实实现 app.domains.governance，避免在本模块复制其规则
    from app.domains.governance import reset_runtime as runtime

    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        runtime, "_due_cycle_policies", AsyncMock(return_value=[SimpleNamespace(id=21, enterprise_id=7)])
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    # The logging case starts after discovery/current guards; it still tests create failure propagation.
    monkeypatch.setattr(runtime, "finish_overdue_waits", AsyncMock(return_value=0))
    monkeypatch.setattr(
        runtime.SqlAlchemyGovernanceRepository, "database_time", AsyncMock(return_value=NOW.replace(tzinfo=None))
    )
    location = SimpleNamespace(enterprise_id=7, policy_id=21)
    # 为 cycle_and_unknown_deadline_errors_keep_policy_and_request_ids 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "discover_cycle", AsyncMock(return_value=location))
    # 为 cycle_and_unknown_deadline_errors_keep_policy_and_request_ids 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        runtime,
        "lock_cycle_accounts",
        AsyncMock(
            return_value=SimpleNamespace(policy=SimpleNamespace(enabled=True, next_cycle_at=NOW.replace(tzinfo=None)))
        ),
    )
    # 为 cycle_and_unknown_deadline_errors_keep_policy_and_request_ids 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "_now", lambda: NOW)
    # 为 cycle_and_unknown_deadline_errors_keep_policy_and_request_ids 准备 db.scalar.return_value 场景数据
    db.scalar.return_value = True
    # 为 cycle_and_unknown_deadline_errors_keep_policy_and_request_ids 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "create_cycle", AsyncMock(side_effect=RuntimeError("cycle failure")))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError):
        # 调用 run_quota_cycle_pass 完成当前阶段的外部交互或状态处理。
        await runtime.run_quota_cycle_pass(lambda: db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"policy_id": 21' in item_logs.text
    # 调用 SimpleNamespace 获取 attempt，供后续业务分支继续处理。
    attempt = SimpleNamespace(enterprise_id=7, request_id="deadline-req", attempt_no=3)
    # 调用 SimpleNamespace 获取 repo，供后续业务分支继续处理。
    # The item identity is available before claiming, so failures retain it across the new transaction boundary.
    repo = SimpleNamespace(
        pending_unknown_attempts=AsyncMock(return_value=[(7, "deadline-req", 3, 1)]),
        claim_unknown_attempt=AsyncMock(return_value=(attempt, object(), object())),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "SqlAlchemyGovernanceRepository", lambda _db: repo)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError):
        # 调用 process_unknown_usage_deadlines 完成当前阶段的外部交互或状态处理。
        await runtime.process_unknown_usage_deadlines(
            lambda: db, estimated_fact_factory=AsyncMock(side_effect=RuntimeError("estimate failure"))
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "deadline-req" in item_logs.text and '"attempt_no": 3' in item_logs.text


# 业务意图：未决负债阻止释放时，输出预留号和请求号并计入 pending。
@pytest.mark.asyncio
async def test_reservation_pending_keeps_request_number(monkeypatch, item_logs) -> None:
    """未决负债阻止释放时，输出预留号和请求号并计入 pending。"""

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import reservation_worker as runtime

    # 调用 SimpleNamespace 获取 reservation，供后续业务分支继续处理。
    reservation = SimpleNamespace(id=31, enterprise_id=7, request_id="reserved-req")
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session([reservation])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "_has_unresolved_quota_liability", AsyncMock(return_value=True))
    # 为 reservation_pending_keeps_request_number 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        runtime,
        "SqlAlchemyGovernanceRepository",
        lambda _db: SimpleNamespace(account=AsyncMock(return_value=SimpleNamespace())),
    )
    # 当前读请求归属先于负债判断；本用例只验证 pending 日志。
    monkeypatch.setattr(runtime, "request_row", AsyncMock(return_value=SimpleNamespace(status="executing")))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with collect_pass_counts() as counts:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not await runtime._expire_one_reservation(
            db,
            runtime.QuotaReservation,
            runtime._Candidate(
                reservation.id, reservation.enterprise_id, reservation.request_id, quota_account_id=4005
            ),
            now=NOW,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts.pending == 1 and "reserved-req" in item_logs.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"reservation_id": 31' in item_logs.text


# 业务意图：导出日程与 SLA 作业的失败可分别按日程编号、作业 ID 查询。
@pytest.mark.asyncio
async def test_export_and_sla_failures_keep_job_ids(monkeypatch, item_logs) -> None:
    """导出日程与 SLA 作业的失败可分别按日程编号、作业 ID 查询。"""

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import background_runtime as runtime

    # 复用真实实现 app.domains.analytics，避免在本模块复制其规则
    from app.domains.analytics import sla_service

    # 调用 SimpleNamespace 获取 schedule，供后续业务分支继续处理。
    schedule = SimpleNamespace(id=41, schedule_code="export-41", enterprise_id=7, version=1)
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session([schedule])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "async_session", lambda: db)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "_write_export", AsyncMock(side_effect=RuntimeError("write failed")))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await runtime.run_export_schedule_pass() == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "export-41" in item_logs.text
    # 调用 SimpleNamespace 获取 job，供后续业务分支继续处理。
    job = SimpleNamespace(id=51, enterprise_id=7, job_type="probe", version=1)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(sla_service, "_execute_probe_job", AsyncMock(side_effect=RuntimeError("probe failed")))
    # 调用 run_sla_operation_jobs_pass 获取 result，供后续业务分支继续处理。
    result = await sla_service.run_sla_operation_jobs_pass(Session([], [job]))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["failed"] == 1 and '"job_id": 51' in item_logs.text


# 业务意图：核验/报表异常即使被任务服务捕获也输出具体任务标识。
@pytest.mark.asyncio
async def test_audit_compliance_failures_keep_verification_and_report_ids(monkeypatch, item_logs) -> None:
    """核验/报表异常即使被任务服务捕获也输出具体任务标识。"""

    # 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
    from app.domains.platform.services import audit_compliance as runtime

    # 调用 SimpleNamespace 获取 run，供后续业务分支继续处理。
    run = SimpleNamespace(id=61, enterprise_id=7)
    # 调用 SimpleNamespace 获取 report，供后续业务分支继续处理。
    report = SimpleNamespace(id=62, enterprise_id=7)
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session([], [], [run], [report], [])
    # 准备 db.get.side_effect，作为当前流程的中间状态或输出数据。
    db.get.side_effect = lambda _model, item_id: run if item_id == 61 else report
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "execute_integrity_run", AsyncMock(side_effect=RuntimeError("verification failed")))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "execute_report_job", AsyncMock(side_effect=RuntimeError("report failed")))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with collect_pass_counts() as counts:
        # 调用 run_audit_compliance_jobs_pass 完成当前阶段的外部交互或状态处理。
        await runtime.run_audit_compliance_jobs_pass(db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts.failed == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"run_id": 61' in item_logs.text and '"job_id": 62' in item_logs.text


# 业务意图：告警缺少评估器和投递失败都可定位，不仅返回 skipped/failed 数量。
@pytest.mark.asyncio
async def test_alerting_missing_evaluator_and_delivery_error_keep_ids(monkeypatch, item_logs) -> None:
    """告警缺少评估器和投递失败都可定位，不仅返回 skipped/failed 数量。"""

    # 复用真实实现 app.domains.alerting，避免在本模块复制其规则
    from app.domains.alerting import runtime

    # 调用 SimpleNamespace 获取 policy，供后续业务分支继续处理。
    policy = SimpleNamespace(id=71, enterprise_id=7, scenario_code="missing_scenario")
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session([policy])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "async_session", lambda: db)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "get_scenario", lambda _code: None)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        runtime,
        "run_enterprise_alert_delivery_pass",
        AsyncMock(return_value={"claimed": 0, "sent": 0, "failed": 0, "skipped": 0}),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await runtime.run_enterprise_alerting_pass())["skipped"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"policy_id": 71' in item_logs.text and "scenario_evaluator_missing" in item_logs.text
    # 调用 SimpleNamespace 获取 delivery，供后续业务分支继续处理。
    delivery = SimpleNamespace(
        id=72,
        enterprise_id=7,
        alert_event_id=73,
        recipient_user_id=9,
        status="claimed",
        notification_channel_id=None,
        version=1,
        attempt_count=1,
    )
    # 准备 db.scalar.side_effect，作为当前流程的中间状态或输出数据。
    db.scalar.side_effect = [delivery, None, None]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await runtime._deliver_one(72, 1) == "failed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"delivery_id": 72' in item_logs.text and "alert_delivery_target_unavailable" in item_logs.text


# 业务意图：归档失败定位到企业，令牌清理只记录数据库行号，不记录令牌。
@pytest.mark.asyncio
async def test_archive_and_token_cleanup_failures_keep_scopes(monkeypatch, item_logs) -> None:
    """归档失败定位到企业，令牌清理只记录数据库行号，不记录令牌。"""

    # 复用真实实现 app.domains.archival，避免在本模块复制其规则
    from app.domains.archival import runtime

    # 复用真实实现 app.utils，避免在本模块复制其规则
    from app.utils import jwt_utils

    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session([7])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "async_session", lambda: db)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "run_archive_for_enterprise", AsyncMock(side_effect=RuntimeError("archive failed")))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "_run_system_audit_archive", AsyncMock(return_value=runtime.ArchiveStats(None)))
    # 调用 run_archive_pass 完成当前阶段的外部交互或状态处理。
    await runtime.run_archive_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'entity=archive_enterprise identifiers={"enterprise_id": 7}' in item_logs.text
    # 调用 SimpleNamespace 获取 token，供后续业务分支继续处理。
    token = SimpleNamespace(id=81, jti="private-token-id")
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session([token])
    # 调用 RuntimeError 获取 db.delete.side_effect，供后续业务分支继续处理。
    db.delete.side_effect = RuntimeError("delete failed")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError):
        # 调用 cleanup_expired 完成当前阶段的外部交互或状态处理。
        await jwt_utils.cleanup_expired(db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"record_id": 81' in item_logs.text and "private-token-id" not in item_logs.text


# 业务意图：处理失败后的回滚也失败时，业务标识仍不能丢失。
@pytest.mark.asyncio
async def test_outbox_rollback_failure_still_logs_event_id(monkeypatch, item_logs) -> None:
    """处理失败后的回滚也失败时，业务标识仍不能丢失。"""

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import background_runtime as runtime

    # 调用 SimpleNamespace 获取 event，供后续业务分支继续处理。
    event = SimpleNamespace(id=91, event_id="rollback-event", enterprise_id=7, aggregate_id="usage-91", payload={})
    # 认领 SQL 由真实 MySQL 回归覆盖，此处只保留单条错误日志边界。
    monkeypatch.setattr(runtime, "_outbox_candidate_ids", AsyncMock(return_value=[event.id]))
    # 为 outbox_rollback_failure_still_logs_event_id 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "_claim_outbox_events", AsyncMock(return_value=[event]))
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session(scalar=event)
    # 调用 OSError 获取 db.rollback.side_effect，供后续业务分支继续处理。
    db.rollback.side_effect = OSError("database unavailable")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "async_session", lambda: db)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "_process_outbox_event", AsyncMock(side_effect=RuntimeError("processing failed")))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OSError):
        # 调用 run_outbox_dispatch_pass 完成当前阶段的外部交互或状态处理。
        await runtime._run_outbox_dispatch_individual_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "rollback-event" in item_logs.text and "error_type=OSError" in item_logs.text


# 业务意图：模型同步失败且失败状态无法保存时，仍记录原任务号。
@pytest.mark.asyncio
async def test_model_sync_failure_recording_error_still_logs_task_id(monkeypatch, item_logs) -> None:
    """模型同步失败且失败状态无法保存时，仍记录原任务号。"""

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import local_inference_worker as worker

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_claim_model_sync_tasks", AsyncMock(return_value=[(92, "secret-lease")]))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_renew_model_sync_claim", AsyncMock(return_value=True))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_process_model_sync_claim", AsyncMock(side_effect=RuntimeError("sync failed")))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_fail_model_sync_claim", AsyncMock(side_effect=OSError("database unavailable")))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OSError):
        # 调用 run_local_inference_model_sync_pass 完成当前阶段的外部交互或状态处理。
        await worker.run_local_inference_model_sync_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"task_id": 92' in item_logs.text and "error_type=OSError" in item_logs.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "secret-lease" not in item_logs.text
