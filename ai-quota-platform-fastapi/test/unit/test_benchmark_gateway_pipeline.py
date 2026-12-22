"""Benchmark completion requires durable financial and audit drain, not only client EOF."""

# 装配 asyncio 依赖，使 test_benchmark_gateway_pipeline 使用标准接口完成其职责
import asyncio

# 装配 deepcopy 依赖，使 test_benchmark_gateway_pipeline 使用标准接口完成其职责
from copy import deepcopy

# 装配 AsyncMock 依赖，使 test_benchmark_gateway_pipeline 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 复用真实实现 tools.benchmark_gateway_pipeline，避免在本模块复制其规则
from tools.benchmark_gateway_pipeline import consumer_loop, drain_backlog


# 定义函数 snapshot，接收 pending, sources, status
def snapshot(*, pending=0, sources=5, status="completed"):
    # 将 pending、sources、status 交还调用方，作为 snapshot 的处理结果
    return {
        "backlog": {"settlement_pending": pending, "audit_pending": 0, "audit_spool_files": 0, "audit_source_events": sources},
        "consumers": {"request-audit": {"error": None}},
        "audit_projection": [{"status": status, "count": 1}],
        "facts": [{"status": "accounted", "requests": 1}],
    }


# 验证 drain_waits_for_settlement_and_terminal_audit_and_stable_source_count 场景，使用独立测试输入和断言
async def test_drain_waits_for_settlement_and_terminal_audit_and_stable_source_count():
    # 为 drain_waits_for_settlement_and_terminal_audit_and_stable_source_count 准备 pending 场景数据
    pending = [snapshot(pending=1), snapshot(status="started"), snapshot(), snapshot(sources=6), snapshot(sources=6), snapshot(sources=6)]
    # 为 drain_waits_for_settlement_and_terminal_audit_and_stable_source_count 准备 fetch 场景数据
    fetch = AsyncMock(side_effect=pending)
    # 保留 result 的实际执行结果，供 drain_waits_for_settlement_and_terminal_audit_and_stable_source_count 核对行为
    result = await drain_backlog(fetch, timeout=1, interval=0.001, expected_requests=1)
    # 核对 result、fetch.await_count 满足 drain_waits_for_settlement_and_terminal_audit_and_stable_source_count 的预期契约
    assert result["drained"] and fetch.await_count == 6
    # 核对 result 满足 drain_waits_for_settlement_and_terminal_audit_and_stable_source_count 的预期契约
    assert result["snapshot"]["backlog"]["audit_source_events"] == 6


# 验证 drain_timeout_retains_financial_liability 场景，使用独立测试输入和断言
async def test_drain_timeout_retains_financial_liability():
    # 为 drain_timeout_retains_financial_liability 准备 pending 场景数据
    pending = snapshot(pending=1)
    # 保留 result 的实际执行结果，供 drain_timeout_retains_financial_liability 核对行为
    result = await drain_backlog(AsyncMock(return_value=pending), timeout=0.01, interval=0.001)
    # 核对 result 满足 drain_timeout_retains_financial_liability 的预期契约
    assert not result["drained"] and result["reason"] == "timeout"
    # 核对 result 满足 drain_timeout_retains_financial_liability 的预期契约
    assert result["snapshot"]["backlog"]["settlement_pending"] == 1


# 验证 consumer_failure_cannot_report_a_successful_empty_drain 场景，使用独立测试输入和断言
async def test_consumer_failure_cannot_report_a_successful_empty_drain():
    # 为 consumer_failure_cannot_report_a_successful_empty_drain 准备 stats 场景数据
    stats = {"passes": 0, "totals": {}, "error": None}
    # 等待 consumer_loop 完成 test_consumer_failure_cannot_report_a_successful_empty_drain 此阶段的边界操作
    await consumer_loop(AsyncMock(side_effect=RuntimeError("unavailable")), asyncio.Event(), stats, interval=0.001, timeout=1)
    # 为 consumer_failure_cannot_report_a_successful_empty_drain 准备 state 场景数据
    state = snapshot()
    # 为 consumer_failure_cannot_report_a_successful_empty_drain 准备 state['consumers']['request-audit'] 场景数据
    state["consumers"]["request-audit"] = stats
    # 保留 result 的实际执行结果，供 consumer_failure_cannot_report_a_successful_empty_drain 核对行为
    result = await drain_backlog(AsyncMock(return_value=state), timeout=1, interval=0.001)
    # 核对 result 满足 consumer_failure_cannot_report_a_successful_empty_drain 的预期契约
    assert not result["drained"] and result["reason"] == "consumer_failure"
    # 核对 result 满足 consumer_failure_cannot_report_a_successful_empty_drain 的预期契约
    assert result["errors"] == {"request-audit": "RuntimeError"}


# 验证 consumer_stops_after_finishing_its_owned_pass 场景，使用独立测试输入和断言
async def test_consumer_stops_after_finishing_its_owned_pass():
    # 为 consumer_stops_after_finishing_its_owned_pass 准备 stop 场景数据
    stop = asyncio.Event()
    # 为 consumer_stops_after_finishing_its_owned_pass 准备 stats 场景数据
    stats = {"passes": 0, "totals": {}, "error": None}

    # 定义异步函数 runner，封装此处处理步骤
    async def runner():
        # 调用 stop.set 完成 runner 此阶段的边界操作
        stop.set()
        # 将 此分支约定的值 交还调用方，作为 runner 的处理结果
        return {"projected": 2, "recovered": 1}

    # 等待 consumer_loop 完成 test_consumer_stops_after_finishing_its_owned_pass 此阶段的边界操作
    await consumer_loop(runner, stop, stats, interval=0.001, timeout=1)
    # 核对 stats 满足 consumer_stops_after_finishing_its_owned_pass 的预期契约
    assert stats == {"passes": 1, "totals": {"projected": 2, "recovered": 1}, "error": None}


# 验证 spool_backlog_and_missing_projection_do_not_count_as_complete 场景，使用独立测试输入和断言
async def test_spool_backlog_and_missing_projection_do_not_count_as_complete():
    # 为 spool_backlog_and_missing_projection_do_not_count_as_complete 准备 state 场景数据
    state = snapshot()
    # 为 spool_backlog_and_missing_projection_do_not_count_as_complete 准备 state['backlog']['audit_spool_files'] 场景数据
    state["backlog"]["audit_spool_files"] = 1
    # 保留 result 的实际执行结果，供 spool_backlog_and_missing_projection_do_not_count_as_complete 核对行为
    result = await drain_backlog(AsyncMock(return_value=state), timeout=0.01, interval=0.001, expected_requests=1)
    # 核对 result 满足 spool_backlog_and_missing_projection_do_not_count_as_complete 的预期契约
    assert not result["drained"]
    # 为 spool_backlog_and_missing_projection_do_not_count_as_complete 准备 state 场景数据
    state = deepcopy(state)
    # 为 spool_backlog_and_missing_projection_do_not_count_as_complete 准备 state['backlog']['audit_spool_files'] 场景数据
    state["backlog"]["audit_spool_files"] = 0
    # 为 spool_backlog_and_missing_projection_do_not_count_as_complete 准备 state['audit_projection'] 场景数据
    state["audit_projection"] = []
    # 保留 result 的实际执行结果，供 spool_backlog_and_missing_projection_do_not_count_as_complete 核对行为
    result = await drain_backlog(AsyncMock(return_value=state), timeout=0.01, interval=0.001, expected_requests=1)
    # 核对 result 满足 spool_backlog_and_missing_projection_do_not_count_as_complete 的预期契约
    assert not result["drained"]


# 验证 workload_defaults_retain_historical_wire_content 场景，使用独立测试输入和断言
def test_workload_defaults_retain_historical_wire_content():

    # 复用真实实现 tools.benchmark_gateway_pipeline，避免在本模块复制其规则
    from tools.benchmark_gateway_pipeline import parse_args, request_body, upstream_frames

    # 为 workload_defaults_retain_historical_wire_content 准备 args 场景数据
    args = parse_args(["run"])
    # 核对 args.chunks、args.chunk_bytes、args.input_bytes、args.read_delay_ms 满足 workload_defaults_retain_historical_wire_c…
    assert (args.chunks, args.chunk_bytes, args.input_bytes, args.read_delay_ms) == (1, 10, 20, 0)
    # 核对 request_body 满足 workload_defaults_retain_historical_wire_content 的预期契约
    assert request_body(stream=False, input_bytes=20)["messages"][0]["content"] == "controlled benchmark"
    # 为 workload_defaults_retain_historical_wire_content 准备 frames 场景数据
    frames = list(upstream_frames(chunks=args.chunks, chunk_bytes=args.chunk_bytes))
    # 核对 len、frames 满足 workload_defaults_retain_historical_wire_content 的预期契约
    assert len(frames) == 3 and b'"content": "controlled"' in frames[0]
    # 核对 frames 满足 workload_defaults_retain_historical_wire_content 的预期契约
    assert b'"prompt_tokens": 100' in frames[1] and frames[-1] == b"data: [DONE]\n\n"


# 验证 workload_bounds_reject_unbounded_and_nonfinite_values 场景，使用独立测试输入和断言
def test_workload_bounds_reject_unbounded_and_nonfinite_values():

    # 装配 pytest 依赖，使 test_workload_bounds_reject_unbounded_and_nonfinite_values 使用标准接口完成其职责
    import pytest

    # 复用真实实现 tools.benchmark_gateway_pipeline，避免在本模块复制其规则
    from tools.benchmark_gateway_pipeline import parse_args

    # 逐轮处理 此处限定的输入，使 test_workload_bounds_reject_unbounded_and_nonfinite_values 按声明的范围推进
    for flags in [
        ["--chunks", "0"], ["--chunks", "4097"], ["--chunk-bytes", "32769"],
        ["--chunks", "4096", "--chunk-bytes", "32768"], ["--input-bytes", "1048577"],
        ["--read-delay-ms", "101"], ["--read-delay-ms", "nan"], ["--delay-ms", "inf"],
        ["--client-read-chunk-bytes", "0"], ["--client-read-chunk-bytes", "65537"],
    ]:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 workload_bounds_reject_unbounded_and_nonfinite_values 通过
        with pytest.raises(SystemExit):
            # 调用 parse_args 完成 test_workload_bounds_reject_unbounded_and_nonfinite_values 此阶段的边界操作
            parse_args(["run", *flags])


# 验证 stream_observation_handles_fragmented_long_content_and_rejects_loss 场景，使用独立测试输入和断言
def test_stream_observation_handles_fragmented_long_content_and_rejects_loss():

    # 装配 pytest 依赖，使 test_stream_observation_handles_fragmented_long_content_and_rejects_loss 使用标准接口完成其职责
    import pytest

    # 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
    from app.domains.accounting.gateway import StreamUsageAccumulator

    # 复用真实实现 tools.benchmark_gateway_pipeline，避免在本模块复制其规则
    from tools.benchmark_gateway_pipeline import StreamObservation, request_body, upstream_frames

    # 核对 len、request_body(…)[索引][索引][索引].encode、request_body 满足 stream_observation_handles_fragmented_long_content_and_…
    assert len(request_body(stream=True, input_bytes=5001)["messages"][0]["content"].encode()) == 5001
    # 为 stream_observation_handles_fragmented_long_content_and_rejects_loss 准备 wire 场景数据
    wire = b"".join(upstream_frames(chunks=129, chunk_bytes=1025))
    # 为 stream_observation_handles_fragmented_long_content_and_rejects_loss 准备 observation 场景数据
    observation = StreamObservation(chunks=129, chunk_bytes=1025)
    # 为 stream_observation_handles_fragmented_long_content_and_rejects_loss 准备 usage 场景数据
    usage = StreamUsageAccumulator("openai_chat")
    # 逐轮处理 range、len、wire，使 test_stream_observation_handles_fragmented_long_content_and_rejects_loss 按声明的范围推进
    for offset in range(0, len(wire), 137):
        # 调用 observation.feed 完成 test_stream_observation_handles_fragmented_long_content_and_rejects_loss 此阶段的边界操作
        observation.feed(wire[offset:offset + 137])
        # 调用 usage.feed 完成 test_stream_observation_handles_fragmented_long_content_and_rejects_loss 此阶段的边界操作
        usage.feed(wire[offset:offset + 137])
    # 核对 observation.complete、observation.content_bytes 满足 stream_observation_handles_fragmented_long_content_and_rejec…
    assert observation.complete() and observation.content_bytes == 129 * 1025
    # 核对 usage.finish(…).normalized_quantities.total_tokens、usage.finish 满足 stream_observation_handles_fragmented_long_…
    assert usage.finish().normalized_quantities.total_tokens == 110
    # 核对 observation.pending 满足 stream_observation_handles_fragmented_long_content_and_rejects_loss 的预期契约
    assert observation.pending == b""
    # 为 stream_observation_handles_fragmented_long_content_and_rejects_loss 准备 missing 场景数据
    missing = StreamObservation(chunks=130, chunk_bytes=1025)
    # 调用 missing.feed 完成 test_stream_observation_handles_fragmented_long_content_and_rejects_loss 此阶段的边界操作
    missing.feed(wire)
    # 核对 missing.complete 满足 stream_observation_handles_fragmented_long_content_and_rejects_loss 的预期契约
    assert not missing.complete()
    # 为 stream_observation_handles_fragmented_long_content_and_rejects_loss 准备 corrupt 场景数据
    corrupt = StreamObservation(chunks=129, chunk_bytes=1025)
    # 调用 corrupt.feed 完成 test_stream_observation_handles_fragmented_long_content_and_rejects_loss 此阶段的边界操作
    corrupt.feed(wire.replace(b'"content": "controlled', b'"content": "xontrolled', 1))
    # 核对 corrupt.complete 满足 stream_observation_handles_fragmented_long_content_and_rejects_loss 的预期契约
    assert not corrupt.complete()
    # 为 stream_observation_handles_fragmented_long_content_and_rejects_loss 准备 incomplete 场景数据
    incomplete = StreamObservation(chunks=1, chunk_bytes=10)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 stream_observation_handles_fragmented_long_content_and_rejects_loss 通过
    with pytest.raises(ValueError, match="bound"):
        # 调用 incomplete.feed 完成 test_stream_observation_handles_fragmented_long_content_and_rejects_loss 此阶段的边界操作
        incomplete.feed(b"x" * 131073)


# 验证 slow_reads_have_identical_pacing_despite_network_coalescing 场景，使用独立测试输入和断言
async def test_slow_reads_have_identical_pacing_despite_network_coalescing(monkeypatch):

    # 依赖 httpx 的正式接口处理上游 HTTP 交互
    import httpx

    # 复用真实实现 tools.benchmark_gateway_pipeline，避免在本模块复制其规则
    from tools.benchmark_gateway_pipeline import paced_chunks

    # 定义 Fragmented，集中描述该类型的数据与行为
    class Fragmented(httpx.AsyncByteStream):
        # 定义函数 __init__，接收 self, sizes
        def __init__(self, sizes):
            # 为 __init__ 准备 self.sizes 场景数据
            self.sizes = sizes

        # 定义异步函数 __aiter__，接收 self
        async def __aiter__(self):
            # 逐轮处理 self.sizes，使 __aiter__ 按声明的范围推进
            for size in self.sizes:
                # 向调用方逐项交付 b'x' * size
                yield b"x" * size

    # 为 slow_reads_have_identical_pacing_despite_network_coalescing 准备 sleep 场景数据
    sleep = AsyncMock()
    # 为 slow_reads_have_identical_pacing_despite_network_coalescing 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("tools.benchmark_gateway_pipeline.asyncio.sleep", sleep)
    # 逐轮处理 此处限定的输入，使 test_slow_reads_have_identical_pacing_despite_network_coalescing 按声明的范围推进
    for sizes in ([2500], [1, 499, 1000, 1000]):
        # 为 slow_reads_have_identical_pacing_despite_network_coalescing 准备 stats 场景数据
        stats = {"read_delay_seconds": 0.0}
        # 保留 response 的实际执行结果，供 slow_reads_have_identical_pacing_despite_network_coalescing 核对行为
        response = httpx.Response(200, stream=Fragmented(sizes))
        # 按此处筛选与映射规则准备 received，限定后续处理的数据范围
        received = [chunk async for chunk in paced_chunks(response, read_delay_ms=10, chunk_bytes=1024, stats=stats)]
        # 核对 list、map、len、received 满足 slow_reads_have_identical_pacing_despite_network_coalescing 的预期契约
        assert list(map(len, received)) == [1024, 1024, 452]
        # 核对 call.args、sleep.await_args_list 满足 slow_reads_have_identical_pacing_despite_network_coalescing 的预期契约
        assert [call.args for call in sleep.await_args_list] == [(0.01,), (0.01,), (0.01,)]
        # 调用 sleep.reset_mock 完成 test_slow_reads_have_identical_pacing_despite_network_coalescing 此阶段的边界操作
        sleep.reset_mock()
        # 完成 response.aclose 的资源收尾，避免 test_slow_reads_have_identical_pacing_despite_network_coalescing 结束后继续占用该资源
        await response.aclose()


# 验证 sent_bytes_count_only_successful_gateway_body_sends 场景，使用独立测试输入和断言
async def test_sent_bytes_count_only_successful_gateway_body_sends():

    # 装配 pytest 依赖，使 test_sent_bytes_count_only_successful_gateway_body_sends 使用标准接口完成其职责
    import pytest

    # 复用真实实现 tools.benchmark_gateway_pipeline，避免在本模块复制其规则
    from tools.benchmark_gateway_pipeline import SentBodyCounter

    # 定义异步函数 app，接收 scope, receive, send
    async def app(scope, receive, send):
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"sent"})
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"failed"})

    # 为 sent_bytes_count_only_successful_gateway_body_sends 准备 counts 场景数据
    counts = {"body_bytes": 0, "body_messages": 0}
    # 为 sent_bytes_count_only_successful_gateway_body_sends 准备 send 场景数据
    send = AsyncMock(side_effect=[None, OSError("disconnected")])
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 sent_bytes_count_only_successful_gateway_body_sends 通过
    with pytest.raises(OSError):
        # 等待 SentBodyCounter(…) 完成 test_sent_bytes_count_only_successful_gateway_body_sends 此阶段的边界操作
        await SentBodyCounter(app, counts=counts)({"path": "/v1/chat/completions"}, AsyncMock(), send)
    # 核对 counts 满足 sent_bytes_count_only_successful_gateway_body_sends 的预期契约
    assert counts == {"body_bytes": 4, "body_messages": 1}


# 验证 isolated_ports_preserve_defaults_and_reject_business_endpoints 场景，使用独立测试输入和断言
def test_isolated_ports_preserve_defaults_and_reject_business_endpoints():

    # 装配 pytest 依赖，使 test_isolated_ports_preserve_defaults_and_reject_business_endpoints 使用标准接口完成其职责
    import pytest

    # 复用真实实现 tools.benchmark_gateway_pipeline，避免在本模块复制其规则
    from tools.benchmark_gateway_pipeline import parse_args

    # 为 isolated_ports_preserve_defaults_and_reject_business_endpoints 准备 defaults 场景数据
    defaults = parse_args(["run"])
    # 核对 defaults.mysql_port、defaults.redis_port、defaults.upstream_port 满足 isolated_ports_preserve_defaults_and_reject_…
    assert (defaults.mysql_port, defaults.redis_port, defaults.upstream_port) == (13306, 16379, 18191)
    # 为 isolated_ports_preserve_defaults_and_reject_business_endpoints 准备 selected 场景数据
    selected = parse_args(["run", "--mysql-port", "13310", "--redis-port", "16380", "--upstream-port", "18193"])
    # 核对 selected.mysql_port、selected.redis_port、selected.upstream_port 满足 isolated_ports_preserve_defaults_and_reject_…
    assert (selected.mysql_port, selected.redis_port, selected.upstream_port) == (13310, 16380, 18193)
    # 逐轮处理 此处限定的输入，使 test_isolated_ports_preserve_defaults_and_reject_business_endpoints 按声明的范围推进
    for option, port in (("--mysql-port", "3306"), ("--mysql-port", "13309"),
                         ("--redis-port", "6379"), ("--upstream-port", "443")):
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 isolated_ports_preserve_defaults_and_reject_business_endpoints 通过
        with pytest.raises(SystemExit):
            # 调用 parse_args 完成 test_isolated_ports_preserve_defaults_and_reject_business_endpoints 此阶段的边界操作
            parse_args(["run", option, port])
