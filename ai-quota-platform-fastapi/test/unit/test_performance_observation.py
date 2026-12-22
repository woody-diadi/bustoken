"""Verify diagnostic isolation, bounded memory and real asynchronous pool waits."""

# All identities and database values below are synthetic; no configured database is opened.
import asyncio

# 装配 hashlib 依赖，使 test_performance_observation 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_performance_observation 使用标准接口完成其职责
import json

# 装配 pytest 依赖，使 test_performance_observation 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import OperationalError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import create_async_engine

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import performance

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.core.database_performance，避免在本模块复制其规则
from app.core.database_performance import install_database_observation, observed_pool_class

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import TraceMiddleware

# 复用真实实现 app.core.request_body，避免在本模块复制其规则
from app.core.request_body import InputBoundaryError, _InputLease, input_snapshot

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import StreamUsageAccumulator


@pytest.fixture(autouse=True)
def diagnostics(monkeypatch: pytest.MonkeyPatch) -> None:
    """Enable isolated worker state and restore settings after each test."""
    # Replace rather than clear shared dictionaries, so pre-existing observations can be restored.
    monkeypatch.setattr(settings, "PERFORMANCE_OBSERVATION_ENABLED", True)
    # 为 diagnostics 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "PERFORMANCE_TRACE_SAMPLE_RATE", 1.0)
    # 为 diagnostics 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(performance, "_histograms", {})
    # 为 diagnostics 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(performance, "_counters", {})
    # 为 diagnostics 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(performance, "_traces", performance.deque(maxlen=128))
    # 为 diagnostics 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(performance, "_last_cpu", None)


def test_disabled_never_reads_clock_or_retains_data(monkeypatch: pytest.MonkeyPatch) -> None:
    """Disabled diagnostics do not allocate trace state or inspect request content."""
    # 为 disabled_never_reads_clock_or_retains_data 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "PERFORMANCE_OBSERVATION_ENABLED", False)

    def forbidden() -> float:
        """Any clock access means the disabled fast path regressed."""
        # 终止 forbidden 此条失败路径，将异常交给调用方决定后续处理
        raise AssertionError("disabled observation used a clock")

    # Disable only the diagnostic module's clock dependency for the synchronous scope below.
    monkeypatch.setattr(performance.time, "perf_counter", forbidden)
    # 把资源使用限定在 performance.request_scope('never-retain-me'), performance.phase('auth') 内，退出时交还上下文管理器收尾
    with performance.request_scope("never-retain-me"), performance.phase("auth"):
        # 调用 performance.count 完成 test_disabled_never_reads_clock_or_retains_data 此阶段的边界操作
        performance.count("input.busy")
        # 调用 performance.mark 完成 test_disabled_never_reads_clock_or_retains_data 此阶段的边界操作
        performance.mark("input.acquired")
    # 核对 performance.snapshot 满足 disabled_never_reads_clock_or_retains_data 的预期契约
    assert performance.snapshot() is None
    # 核对 performance._histograms、performance._traces 满足 disabled_never_reads_clock_or_retains_data 的预期契约
    assert not performance._histograms and not performance._traces


def test_failure_trace_is_bounded_hashed_and_unknown_labels_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unselected failures remain correlatable, but never grow an unbounded request-ID map."""
    # 为 failure_trace_is_bounded_hashed_and_unknown_labels_rejected 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "PERFORMANCE_TRACE_SAMPLE_RATE", 0.0)
    # 逐轮处理 range，使 test_failure_trace_is_bounded_hashed_and_unknown_labels_rejected 按声明的范围推进
    for index in range(140):
        # 把资源使用限定在 performance.request_scope(f'synthetic-{index}'), performance.phase('auth') 内，退出时交还上下文管理器收尾
        with performance.request_scope(f"synthetic-{index}"), performance.phase("auth"):
            # 调用 performance.bind_request 完成 test_failure_trace_is_bounded_hashed_and_unknown_labels_rejected 此阶段的边界操作
            performance.bind_request("synthetic-accounting-id")
            # 调用 performance.request_outcome 完成 test_failure_trace_is_bounded_hashed_and_unknown_labels_rejected 此阶段的边界…
            performance.request_outcome("failed")
            # 调用 performance.count 完成 test_failure_trace_is_bounded_hashed_and_unknown_labels_rejected 此阶段的边界操作
            performance.count("secret-dynamic-label")
            # 调用 performance.observe 完成 test_failure_trace_is_bounded_hashed_and_unknown_labels_rejected 此阶段的边界操作
            performance.observe("secret-dynamic-label", 1)
    # 为 failure_trace_is_bounded_hashed_and_unknown_labels_rejected 准备 report 场景数据
    report = performance.snapshot()
    # 核对 report 满足 failure_trace_is_bounded_hashed_and_unknown_labels_rejected 的预期契约
    assert report is not None
    # 核对 len、report 满足 failure_trace_is_bounded_hashed_and_unknown_labels_rejected 的预期契约
    assert len(report["traces"]) == 128 and report["counters"]["trace.dropped"] == 12
    # 核对 hashlib.sha256(…).hexdigest、report、hashlib.sha256 满足 failure_trace_is_bounded_hashed_and_unknown_labels_reject…
    assert report["traces"][-1]["request_hash"] == hashlib.sha256(b"synthetic-accounting-id").hexdigest()
    # 核对 json.dumps、report 满足 failure_trace_is_bounded_hashed_and_unknown_labels_rejected 的预期契约
    assert "synthetic" not in json.dumps(report) and "secret-dynamic-label" not in json.dumps(report)
    # 核对 performance.current.get 满足 failure_trace_is_bounded_hashed_and_unknown_labels_rejected 的预期契约
    assert performance.current.get() is None
    # 核对 performance.snapshot 满足 failure_trace_is_bounded_hashed_and_unknown_labels_rejected 的预期契约
    assert performance.snapshot()["traces"] == []


@pytest.mark.asyncio
async def test_cancelled_timed_operation_preserves_identity_and_context() -> None:
    """The observer propagates cancellation and leaves no leaked request context."""
    # 为 cancelled_timed_operation_preserves_identity_and_context 准备 cancellation 场景数据
    cancellation = asyncio.CancelledError()

    @performance.timed("auth")
    async def fail() -> None:
        """Raise the exact cancellation instance from an existing boundary."""
        # 终止 fail 此条失败路径，将异常交给调用方决定后续处理
        raise cancellation

    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancelled_timed_operation_preserves_identity_and_context 通过
    with pytest.raises(asyncio.CancelledError) as raised, performance.request_scope("cancelled"):
        # 等待 fail 完成 test_cancelled_timed_operation_preserves_identity_and_context 此阶段的边界操作
        await fail()
    # 核对 raised.value、cancellation、performance.current.get 满足 cancelled_timed_operation_preserves_identity_and_context …
    assert raised.value is cancellation and performance.current.get() is None
    # 核对 performance.snapshot 满足 cancelled_timed_operation_preserves_identity_and_context 的预期契约
    assert performance.snapshot()["histograms"]["auth:none:cancelled"]["count"] == 1


def test_input_slot_releases_once_and_keeps_byte_responsibility() -> None:
    """Header release ends preparation timing; final cleanup still owns retained bytes."""
    # 为 input_slot_releases_once_and_keeps_byte_responsibility 准备 lease 场景数据
    lease = _InputLease()
    # 把资源使用限定在 performance.request_scope('lease') 内，退出时交还上下文管理器收尾
    with performance.request_scope("lease"):
        # 调用 lease.acquire 完成 test_input_slot_releases_once_and_keeps_byte_responsibility 此阶段的边界操作
        lease.acquire()
        # 调用 lease.acquire 完成 test_input_slot_releases_once_and_keeps_byte_responsibility 此阶段的边界操作
        lease.acquire()
        # 调用 lease.reserve 完成 test_input_slot_releases_once_and_keeps_byte_responsibility 此阶段的边界操作
        lease.reserve(4)
        # 调用 lease.release 完成 test_input_slot_releases_once_and_keeps_byte_responsibility 此阶段的边界操作
        lease.release(release_bytes=False)
        # 核对 lease.reserved_bytes 满足 input_slot_releases_once_and_keeps_byte_responsibility 的预期契约
        assert lease.reserved_bytes == 4
        # 调用 lease.release 完成 test_input_slot_releases_once_and_keeps_byte_responsibility 此阶段的边界操作
        lease.release()
    # 为 input_slot_releases_once_and_keeps_byte_responsibility 准备 report 场景数据
    report = performance.snapshot()
    # 核对 report 满足 input_slot_releases_once_and_keeps_byte_responsibility 的预期契约
    assert report["counters"]["input.acquired"] == report["counters"]["input.released"] == 1
    # 核对 report 满足 input_slot_releases_once_and_keeps_byte_responsibility 的预期契约
    assert report["histograms"]["input.hold:none:ok"]["count"] == 1


def test_input_handoff_timings_and_rejection_ownership(monkeypatch: pytest.MonkeyPatch) -> None:
    """Counters identify which stage holds the shared permit without extra acquisitions."""
    # 为 input_handoff_timings_and_rejection_ownership 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_BODY_MAX_CONCURRENT", 1)
    # 为 input_handoff_timings_and_rejection_ownership 准备 lease 场景数据
    lease = _InputLease()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Repeated transfers cannot create another permit or double-count the completed phase.
        lease.acquire()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 input_handoff_timings_and_rejection_ownership 通过
        with pytest.raises(InputBoundaryError):
            # 调用 _InputLease(…).acquire 完成 test_input_handoff_timings_and_rejection_ownership 此阶段的边界操作
            _InputLease().acquire()
        # 调用 lease.begin_prepare 完成 test_input_handoff_timings_and_rejection_ownership 此阶段的边界操作
        lease.begin_prepare()
        # 调用 lease.begin_prepare 完成 test_input_handoff_timings_and_rejection_ownership 此阶段的边界操作
        lease.begin_prepare()
        # 核对 input_snapshot 满足 input_handoff_timings_and_rejection_ownership 的预期契约
        assert input_snapshot(1, 1024)["preparing"] == 1
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 input_handoff_timings_and_rejection_ownership 通过
        with pytest.raises(InputBoundaryError):
            # 调用 _InputLease(…).acquire 完成 test_input_handoff_timings_and_rejection_ownership 此阶段的边界操作
            _InputLease().acquire()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 lease.release 完成 test_input_handoff_timings_and_rejection_ownership 此阶段的边界操作
        lease.release()
        # 调用 lease.release 完成 test_input_handoff_timings_and_rejection_ownership 此阶段的边界操作
        lease.release()
    # 为 input_handoff_timings_and_rejection_ownership 准备 report 场景数据
    report = performance.snapshot()
    # 核对 report 满足 input_handoff_timings_and_rejection_ownership 的预期契约
    assert report["counters"]["input.acquired"] == report["counters"]["input.released"] == 1
    # 核对 report 满足 input_handoff_timings_and_rejection_ownership 的预期契约
    assert report["counters"]["input.busy.receive"] == report["counters"]["input.busy.prepare"] == 1
    # Stage durations partition the same original hold window instead of inventing new throughput.
    histograms = report["histograms"]
    # 核对 histograms 满足 input_handoff_timings_and_rejection_ownership 的预期契约
    assert histograms["input.receive:none:ok"]["count"] == histograms["input.prepare:none:ok"]["count"] == 1


@pytest.mark.parametrize(
    "protocol,content",
    [
        ("openai_chat", {"choices": [{"delta": {"content": "合成"}}]}),
        ("anthropic_messages", {"type": "content_block_delta", "delta": {"text": "合成"}}),
        ("openai_responses", {"type": "response.output_text.delta", "delta": "合成"}),
    ],
)
def test_content_detection_reuses_fragmented_parser(protocol: str, content: dict) -> None:
    """UTF-8 boundaries and metadata frames do not inflate effective content events."""
    # 为 content_detection_reuses_fragmented_parser 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator(protocol)
    # 为 content_detection_reuses_fragmented_parser 准备 body 场景数据
    body = b'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\n'
    # 推进 body 的累计状态，让后续判定包含本轮处理结果
    body += ("data: " + json.dumps(content, ensure_ascii=False) + "\n\n").encode()
    # 推进 body 的累计状态，让后续判定包含本轮处理结果
    body += b"data: [DONE]\n\n"
    # 把资源使用限定在 performance.request_scope('fragments') 内，退出时交还上下文管理器收尾
    with performance.request_scope("fragments"):
        # 逐轮处理 body，使 test_content_detection_reuses_fragmented_parser 按声明的范围推进
        for byte in body:
            # 调用 accumulator.feed 完成 test_content_detection_reuses_fragmented_parser 此阶段的边界操作
            accumulator.feed(bytes([byte]))
    # 为 content_detection_reuses_fragmented_parser 准备 report 场景数据
    report = performance.snapshot()
    # 核对 report 满足 content_detection_reuses_fragmented_parser 的预期契约
    assert report["counters"]["sse.content_events"] == 1
    # 核对 report 满足 content_detection_reuses_fragmented_parser 的预期契约
    assert "upstream.first_content" in report["traces"][0]["marks_seconds"]
    # 核对 json.dumps、report 满足 content_detection_reuses_fragmented_parser 的预期契约
    assert "合成" not in json.dumps(report, ensure_ascii=False)


@pytest.mark.parametrize(
    "protocol,terminal",
    [
        ("openai_chat", {"choices": [{"finish_reason": "stop"}], "usage": {"total_tokens": 3}}),
        ("anthropic_messages", {"type": "message_stop", "usage": {"output_tokens": 2}}),
        ("openai_responses", {"type": "response.completed", "response": {"usage": {"total_tokens": 3}}}),
    ],
)
def test_terminal_observations_do_not_invent_eof_or_settlement(protocol: str, terminal: dict) -> None:
    """Finish/usage/DONE frames can all arrive while the transport and financial responsibility remain open."""
    # Use the actual fragmented parser and assert that observing a protocol marker never closes responsibility.
    accumulator = StreamUsageAccumulator(protocol)
    # 把资源使用限定在 performance.request_scope('terminal') 内，退出时交还上下文管理器收尾
    with performance.request_scope("terminal"):
        # 调用 accumulator.feed 完成 test_terminal_observations_do_not_invent_eof_or_settlement 此阶段的边界操作
        accumulator.feed(("data: " + json.dumps(terminal) + "\n\n").encode())
        # 调用 accumulator.feed 完成 test_terminal_observations_do_not_invent_eof_or_settlement 此阶段的边界操作
        accumulator.feed(b"data: [DO")
        # 调用 accumulator.feed 完成 test_terminal_observations_do_not_invent_eof_or_settlement 此阶段的边界操作
        accumulator.feed(b"NE]\n\n")
    # 为 terminal_observations_do_not_invent_eof_or_settlement 准备 report 场景数据
    report = performance.snapshot()
    # 为 terminal_observations_do_not_invent_eof_or_settlement 准备 marks 场景数据
    marks = report["traces"][0]["marks_seconds"]
    # 核对 marks.keys 满足 terminal_observations_do_not_invent_eof_or_settlement 的预期契约
    assert {"upstream.finish", "upstream.usage", "upstream.done"} <= marks.keys()
    # 核对 marks 满足 terminal_observations_do_not_invent_eof_or_settlement 的预期契约
    assert "upstream.eof" not in marks and "settlement.done" not in marks
    # 核对 report[索引].get、report 满足 terminal_observations_do_not_invent_eof_or_settlement 的预期契约
    assert report["counters"].get("sse.content_events", 0) == 0


@pytest.mark.asyncio
async def test_real_pool_wait_cancel_and_sql_failures_are_observed() -> None:
    """Use an actual one-connection async pool to separate waiting from connection ownership."""
    # 为 real_pool_wait_cancel_and_sql_failures_are_observed 准备 engine 场景数据
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=observed_pool_class("main"), pool_size=1, max_overflow=0
    )
    # 调用 install_database_observation 完成 test_real_pool_wait_cancel_and_sql_failures_are_observed 此阶段的边界操作
    install_database_observation(engine, "main")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 engine.connect() 内，退出时交还上下文管理器收尾
        async with engine.connect() as first:
            # A competing task must wait until cancellation; its absence cannot be reported as success.
            async def borrow() -> None:
                """Attempt to borrow a connection that the first context still owns."""
                # 把资源使用限定在 engine.connect() 内，退出时交还上下文管理器收尾
                async with engine.connect():
                    # 终止 borrow 此条失败路径，将异常交给调用方决定后续处理
                    raise AssertionError("pool capacity changed")

            # 为 real_pool_wait_cancel_and_sql_failures_are_observed 准备 task 场景数据
            task = asyncio.create_task(borrow())
            # 等待 asyncio.sleep 完成 test_real_pool_wait_cancel_and_sql_failures_are_observed 此阶段的边界操作
            await asyncio.sleep(0.02)
            # 调用 task.cancel 完成 test_real_pool_wait_cancel_and_sql_failures_are_observed 此阶段的边界操作
            task.cancel()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 real_pool_wait_cancel_and_sql_failures_are_observed 通过
            with pytest.raises(asyncio.CancelledError):
                # 求值 await task
                await task
            # 等待 first.execute 完成 test_real_pool_wait_cancel_and_sql_failures_are_observed 此阶段的边界操作
            await first.execute(text("select 1"))
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 real_pool_wait_cancel_and_sql_failures_are_observed 通过
            with pytest.raises(OperationalError):
                # 等待 first.execute 完成 test_real_pool_wait_cancel_and_sql_failures_are_observed 此阶段的边界操作
                await first.execute(text("select * from synthetic_missing_table"))
            # 调用 first.rollback 执行其约定操作
            await first.rollback()
        # A cancelled waiter cannot leak a connection or prevent later borrowing.
        async with engine.connect() as second:
            # 核对 second.scalar、text 满足 real_pool_wait_cancel_and_sql_failures_are_observed 的预期契约
            assert await second.scalar(text("select 2")) == 2
        # 为 real_pool_wait_cancel_and_sql_failures_are_observed 准备 report 场景数据
        report = performance.snapshot()
        # 核对 report 满足 real_pool_wait_cancel_and_sql_failures_are_observed 的预期契约
        assert report["histograms"]["db.queue_wait:main:cancelled"]["count"] == 1
        # 核对 report 满足 real_pool_wait_cancel_and_sql_failures_are_observed 的预期契约
        assert report["histograms"]["db.hold:main:ok"]["count"] == 2
        # 核对 report 满足 real_pool_wait_cancel_and_sql_failures_are_observed 的预期契约
        assert report["histograms"]["db.sql:main:error"]["count"] == 1
        # 核对 json.dumps、report 满足 real_pool_wait_cancel_and_sql_failures_are_observed 的预期契约
        assert "synthetic_missing_table" not in json.dumps(report)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # The temporary engine never opens the project's configured database.
        await engine.dispose()


@pytest.mark.asyncio
async def test_asgi_successful_send_counts_bytes_and_error_returns_gauge() -> None:
    """Count only accepted SSE bytes and release occupancy when a later send disconnects."""
    # 为 asgi_successful_send_counts_bytes_and_error_returns_gauge 准备 sent 场景数据
    sent = []

    async def app(scope, receive, send) -> None:
        """Emit one chunk then encounter a synthetic client disconnect."""
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"abc", "more_body": True})
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"not-sent", "more_body": True})

    async def receive() -> dict:
        """This fixture does not read client payloads."""
        # 将 此分支约定的值 交还调用方，作为 receive 的处理结果
        return {"type": "http.disconnect"}

    async def send(message) -> None:
        """Fail the second body before it reaches the client."""
        # 用 len、sent 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(sent) == 2:
            # 终止 send 此条失败路径，将异常交给调用方决定后续处理
            raise OSError("synthetic disconnect")
        # 通过 sent.append 维护 send 的阶段集合，使后续成员处理基于最新状态
        sent.append(message)

    # 核对此路径按约定抛出异常，避免把无错误返回误判为 asgi_successful_send_counts_bytes_and_error_returns_gauge 通过
    with pytest.raises(OSError):
        # 等待 TraceMiddleware(…) 完成 test_asgi_successful_send_counts_bytes_and_error_returns_gauge 此阶段的边界操作
        await TraceMiddleware(app)({"type": "http", "headers": [], "path": "/v1/chat/completions"}, receive, send)
    # 为 asgi_successful_send_counts_bytes_and_error_returns_gauge 准备 report 场景数据
    report = performance.snapshot()
    # 核对 report 满足 asgi_successful_send_counts_bytes_and_error_returns_gauge 的预期契约
    assert report["counters"]["sse.active"] == 0 and report["counters"]["sse.forwarded_bytes"] == 3
