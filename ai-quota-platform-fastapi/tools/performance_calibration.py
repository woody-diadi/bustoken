"""Paired diagnostic overhead microbenchmark; not an HTTP capacity or billing acceptance test."""

# Synthetic frames exercise real parser/timing hooks without contacting providers or a database.
from __future__ import annotations

# 装配 argparse 依赖，使 performance_calibration 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 performance_calibration 使用标准接口完成其职责
import asyncio

# 装配 json 依赖，使 performance_calibration 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 performance_calibration 使用标准接口完成其职责
from pathlib import Path

# 装配 statistics 依赖，使 performance_calibration 使用标准接口完成其职责
import statistics

# 装配 time 依赖，使 performance_calibration 使用标准接口完成其职责
import time

# 复用共享边界 app.core，避免在本模块复制其规则
from app.core import performance

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import StreamUsageAccumulator


async def sample(*, enabled: bool, requests: int, frames: int) -> dict[str, float]:
    """Measure one serial low-concurrency batch with the identical synthetic workload."""
    # Toggle only in this standalone process; the service never changes configuration mid-request.
    settings.PERFORMANCE_OBSERVATION_ENABLED = enabled
    # 保存 payload 的阶段状态，供 sample 后续判断与输出复用
    payload = b'data: {"choices":[{"delta":{"content":"synthetic"}}]}\n\n'
    # 为 sample 固定 (started, cpu) 的成员与顺序，后续处理以此集合为边界
    started, cpu = time.perf_counter(), time.process_time()
    # 逐轮处理 range、requests，使 sample 按声明的范围推进
    for index in range(requests):
        # 把资源使用限定在 performance.request_scope(f'calibration-{index}') 内，退出时交还上下文管理器收尾
        with performance.request_scope(f"calibration-{index}"):
            # 经 StreamUsageAccumulator 取得 accumulator，供 sample 后续步骤使用
            accumulator = StreamUsageAccumulator("openai_chat")
            # 把资源使用限定在 performance.phase('auth'), performance.phase('routing') 内，退出时交还上下文管理器收尾
            with performance.phase("auth"), performance.phase("routing"):
                # Yield once to cover cooperative scheduling; no artificial latency dominates the measurement.
                await asyncio.sleep(0)
            # 逐轮处理 range、frames，使 sample 按声明的范围推进
            for _ in range(frames):
                # 调用 accumulator.feed 完成 sample 此阶段的边界操作
                accumulator.feed(payload)
                # 调用 performance.count 完成 sample 此阶段的边界操作
                performance.count("sse.forwarded_bytes", len(payload))
            # 调用 accumulator.feed 完成 sample 此阶段的边界操作
            accumulator.feed(b"data: [DONE]\n\n")
            # 调用 performance.mark 完成 sample 此阶段的边界操作
            performance.mark("upstream.eof")
    # 将 started、cpu、time.perf_counter、time.process_time 交还调用方，作为 sample 的处理结果
    return {"wall_seconds": time.perf_counter() - started, "cpu_seconds": time.process_time() - cpu}


async def calibrate(pairs: int, requests: int, frames: int) -> dict:
    """Alternate off/on order and report paired CPU/wall costs instead of capacity estimates."""
    # 保存 original 的阶段状态，供 calibrate 后续判断与输出复用
    original = settings.PERFORMANCE_OBSERVATION_ENABLED
    # 为 calibrate 固定 records 的成员与顺序，后续处理以此集合为边界
    records = []
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Warm both code paths before retaining any samples.
        await sample(enabled=False, requests=20, frames=frames)
        # 等待 sample 完成 calibrate 此阶段的边界操作
        await sample(enabled=True, requests=20, frames=frames)
        # 逐轮处理 range、pairs，使 calibrate 按声明的范围推进
        for pair in range(pairs):
            # 为 calibrate 固定 record 的成员与顺序，后续处理以此集合为边界
            record = {}
            # 逐轮处理 pair，使 calibrate 按声明的范围推进
            for enabled in (False, True) if pair % 2 == 0 else (True, False):
                # 异步调用完成后保留 record['on' if enabled else 'off']，供 calibrate 后续步骤使用
                record["on" if enabled else "off"] = await sample(enabled=enabled, requests=requests, frames=frames)
            # 通过 records.append 维护 calibrate 的阶段集合，使后续成员处理基于最新状态
            records.append(record)
        # Report absolute per-frame cost as well as percent; parser microbenchmarks exaggerate end-to-end impact.
        wall_deltas = [item["on"]["wall_seconds"] - item["off"]["wall_seconds"] for item in records]
        # 将 pairs、requests、frames、settings.PERFORMANCE_TRACE_SAMP… 交还调用方，作为 calibrate 的处理结果
        return {
            "scope": "serial_parser_and_timing_microbenchmark_not_service_capacity",
            "pairs": pairs,
            "requests_per_batch": requests,
            "frames_per_request": frames,
            "trace_sample_rate": settings.PERFORMANCE_TRACE_SAMPLE_RATE,
            "median_added_us_per_frame": statistics.median(wall_deltas) * 1e6 / (requests * frames),
            "median_wall_ratio": statistics.median(
                item["on"]["wall_seconds"] / item["off"]["wall_seconds"] for item in records
            ),
            "records": records,
        }
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Library callers do not retain a changed setting after cancellation or parser errors.
        settings.PERFORMANCE_OBSERVATION_ENABLED = original


def main() -> None:
    """Write one explicit output artifact without changing service configuration."""
    # 经 argparse.ArgumentParser 取得 parser，供 main 后续步骤使用
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--output", type=Path, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--pairs", type=int, default=9)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--requests", type=int, default=100)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--frames", type=int, default=120)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 依据 args.pairs、args.requests、args.frames 区分处理路径，保证 main 只执行适用分支
    if not 3 <= args.pairs <= 50 or not 1 <= args.requests <= 1000 or not 1 <= args.frames <= 1000:
        # 记录 main 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("pairs=3..50, requests=1..1000, frames=1..1000 required")
    # 经 asyncio.run 取得 result，供 main 后续步骤使用
    result = asyncio.run(calibrate(args.pairs, args.requests, args.frames))
    # An explicit new path prevents replacing historical calibration evidence.
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # 把资源使用限定在 args.output.open('x', encoding='utf-8') 内，退出时交还上下文管理器收尾
    with args.output.open("x", encoding="utf-8") as handle:
        # 通过 json.dump 交付 main 的输出，使调用方或后续步骤取得结果
        json.dump(result, handle, indent=2)
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print(json.dumps({key: value for key, value in result.items() if key != "records"}))


# Importing the helper neither runs a calibration nor starts service traffic.
if __name__ == "__main__":
    # 调用 main 完成 performance_calibration 此阶段的边界操作
    main()
