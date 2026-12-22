"""Bounded metrics preserve coalescing, sampling and lifecycle upper-bound semantics."""

# 装配 pytest 依赖，使 test_benchmark_gateway_metrics 使用标准接口完成其职责
import pytest

# 复用真实实现 tools.benchmark_gateway_metrics，避免在本模块复制其规则
from tools.benchmark_gateway_metrics import BOUNDS_MS, ClientTiming, CompletionTiming, Histogram, histogram_delta


# 验证 histogram_fixed_memory_large_count_and_quantiles 场景，使用独立测试输入和断言
def test_histogram_fixed_memory_large_count_and_quantiles():
    # 为 histogram_fixed_memory_large_count_and_quantiles 准备 metric 场景数据
    metric = Histogram()
    # 为 histogram_fixed_memory_large_count_and_quantiles 准备 slots 场景数据
    slots = len(metric.buckets)
    # 通过 metric.add 维护 test_histogram_fixed_memory_large_count_and_quantiles 的阶段集合，使后续成员处理基于最新状态
    metric.add(0, 1000000)
    # 通过 metric.add 维护 test_histogram_fixed_memory_large_count_and_quantiles 的阶段集合，使后续成员处理基于最新状态
    metric.add(10, 1000000)
    # 保留 result 的实际执行结果，供 histogram_fixed_memory_large_count_and_quantiles 核对行为
    result = metric.summary()
    # 核对 slots、len、metric.buckets 满足 histogram_fixed_memory_large_count_and_quantiles 的预期契约
    assert len(metric.buckets) == slots < 256
    # 核对 result 满足 histogram_fixed_memory_large_count_and_quantiles 的预期契约
    assert result["count"] == 2000000 and result["p50"] == 0
    # 核对 result 满足 histogram_fixed_memory_large_count_and_quantiles 的预期契约
    assert 10 <= result["p95"] <= 11
    # 核对 result 满足 histogram_fixed_memory_large_count_and_quantiles 的预期契约
    assert result["p99"] == result["p95"]
    # 通过 metric.add 维护 test_histogram_fixed_memory_large_count_and_quantiles 的阶段集合，使后续成员处理基于最新状态
    metric.add(BOUNDS_MS[-1] * 2, 10000000)
    # 核对 metric.summary 满足 histogram_fixed_memory_large_count_and_quantiles 的预期契约
    assert metric.summary()["p95"] is None
    # 核对 metric.summary 满足 histogram_fixed_memory_large_count_and_quantiles 的预期契约
    assert metric.summary()["overflow_count"] == 10000000
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 histogram_fixed_memory_large_count_and_quantiles 通过
    with pytest.raises(ValueError):
        # 通过 metric.add 维护 test_histogram_fixed_memory_large_count_and_quantiles 的阶段集合，使后续成员处理基于最新状态
        metric.add(float("nan"))


# 验证 client_frames_coalesced_or_split_use_read_receipt_time 场景，使用独立测试输入和断言
def test_client_frames_coalesced_or_split_use_read_receipt_time():
    # 为 client_frames_coalesced_or_split_use_read_receipt_time 准备 timing 场景数据
    timing = ClientTiming()
    # 调用 timing.read 完成 test_client_frames_coalesced_or_split_use_read_receipt_time 此阶段的边界操作
    timing.read(1, 2)
    # 调用 timing.read 完成 test_client_frames_coalesced_or_split_use_read_receipt_time 此阶段的边界操作
    timing.read(1.1, 0)
    # 调用 timing.read 完成 test_client_frames_coalesced_or_split_use_read_receipt_time 此阶段的边界操作
    timing.read(1.2, 3)
    # 保留 result 的实际执行结果，供 client_frames_coalesced_or_split_use_read_receipt_time 核对行为
    result = timing.finish(1.25)
    # 核对 result 满足 client_frames_coalesced_or_split_use_read_receipt_time 的预期契约
    assert result["client_read_gap_ms"]["count"] == 2
    # 核对 result 满足 client_frames_coalesced_or_split_use_read_receipt_time 的预期契约
    assert result["content_frame_gap_ms"]["count"] == 4
    # 核对 result 满足 client_frames_coalesced_or_split_use_read_receipt_time 的预期契约
    assert result["content_frame_gap_ms"]["p50"] == 0
    # 核对 result 满足 client_frames_coalesced_or_split_use_read_receipt_time 的预期契约
    assert result["coalesced_content_gap_count"] == 3
    # 核对 result、pytest.approx 满足 client_frames_coalesced_or_split_use_read_receipt_time 的预期契约
    assert result["last_content_to_http_eof_ms"] == pytest.approx(50)
    # 核对 ClientTiming(…).finish、ClientTiming 满足 client_frames_coalesced_or_split_use_read_receipt_time 的预期契约
    assert ClientTiming().finish(2)["last_content_to_http_eof_ms"] is None


# 验证 completion_limits_duplicate_replay_and_pending_visibility 场景，使用独立测试输入和断言
def test_completion_limits_duplicate_replay_and_pending_visibility():
    # 为 completion_limits_duplicate_replay_and_pending_visibility 准备 timings 场景数据
    timings = CompletionTiming(2)
    # 调用 timings.begin 完成 test_completion_limits_duplicate_replay_and_pending_visibility 此阶段的边界操作
    timings.begin("r1", "batch-1", 10)
    # 调用 timings.begin 完成 test_completion_limits_duplicate_replay_and_pending_visibility 此阶段的边界操作
    timings.begin("r1", "batch-1", 20)
    # 调用 timings.begin 完成 test_completion_limits_duplicate_replay_and_pending_visibility 此阶段的边界操作
    timings.begin("r2", "other-2", 11)
    # 调用 timings.begin 完成 test_completion_limits_duplicate_replay_and_pending_visibility 此阶段的边界操作
    timings.begin("r3", "batch-3", 12)
    # 调用 timings.complete 完成 test_completion_limits_duplicate_replay_and_pending_visibility 此阶段的边界操作
    timings.complete("r1", 10.5)
    # 调用 timings.complete 完成 test_completion_limits_duplicate_replay_and_pending_visibility 此阶段的边界操作
    timings.complete("r1", 30)
    # 保留 result 的实际执行结果，供 completion_limits_duplicate_replay_and_pending_visibility 核对行为
    result = timings.snapshot("batch-")
    # 核对 result 满足 completion_limits_duplicate_replay_and_pending_visibility 的预期契约
    assert result["rows"] == [{"client_key": "batch-1", "upper_bound_ms": 500}]
    # 核对 result 满足 completion_limits_duplicate_replay_and_pending_visibility 的预期契约
    assert result["dropped"] == 1 and result["pending"] == 0
    # 核对 len、timings.entries 满足 completion_limits_duplicate_replay_and_pending_visibility 的预期契约
    assert len(timings.entries) == 2
    # 核对 timings.snapshot 满足 completion_limits_duplicate_replay_and_pending_visibility 的预期契约
    assert timings.snapshot("other-")["pending"] == 1


# 验证 application_histograms_subtract_warmup_before_percentiles 场景，使用独立测试输入和断言
def test_application_histograms_subtract_warmup_before_percentiles():
    # 为 application_histograms_subtract_warmup_before_percentiles 准备 before 场景数据
    before = {"histograms": {"db.acquire:main:ok": {"buckets": [10, 0, 0]}}}
    # 为 application_histograms_subtract_warmup_before_percentiles 准备 after 场景数据
    after = {"bucket_upper_seconds": [0.01, 0.1, None],
             "histograms": {"db.acquire:main:ok": {"buckets": [11, 9, 0]}}}
    # 保留 result 的实际执行结果，供 application_histograms_subtract_warmup_before_percentiles 核对行为
    result = histogram_delta(after, before)["db.acquire:main:ok"]
    # 核对 result 满足 application_histograms_subtract_warmup_before_percentiles 的预期契约
    assert result == {"count": 10, "overflow_count": 0, "p50": 100, "p95": 100, "p99": 100}
