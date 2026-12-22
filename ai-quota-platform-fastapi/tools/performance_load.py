"""Execute one immutable demand plan; database verification remains a separate step."""

# HTTP framing is decoded by h11, while the first socket read retains raw-byte TTFB.
from __future__ import annotations

# 装配 argparse 依赖，使 performance_load 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 performance_load 使用标准接口完成其职责
import asyncio

# 装配 Counter 依赖，使 performance_load 使用标准接口完成其职责
from collections import Counter

# 装配 suppress 依赖，使 performance_load 使用标准接口完成其职责
from contextlib import suppress

# 装配 hashlib 依赖，使 performance_load 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 performance_load 使用标准接口完成其职责
import json

# 装配 math 依赖，使 performance_load 使用标准接口完成其职责
import math

# 装配 os 依赖，使 performance_load 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 performance_load 使用标准接口完成其职责
from pathlib import Path

# 装配 ssl 依赖，使 performance_load 使用标准接口完成其职责
import ssl

# 装配 time 依赖，使 performance_load 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 performance_load 使用标准接口完成其职责
from typing import Any

# 装配 urlsplit 依赖，使 performance_load 使用标准接口完成其职责
from urllib.parse import urlsplit

# 装配 uuid 依赖，使 performance_load 使用标准接口完成其职责
import uuid

# 装配 h11 依赖，使 performance_load 使用标准接口完成其职责
import h11

# 复用共享边界 tools.performance_baseline，避免在本模块复制其规则
from tools.performance_baseline import digest


def percentile(values: list[float], fraction: float) -> float | None:
    """Use nearest rank and retain missing measurements instead of substituting zero."""
    # Empty cohorts are not valid latency evidence.
    return sorted(values)[max(0, math.ceil(len(values) * fraction) - 1)] if values else None


def consume_sse(frame: bytes, row: dict[str, Any], elapsed: float) -> None:
    """Validate only synthetic protocol facts; never retain response bodies."""
    # SSE comments and role-only deltas do not count as effective content.
    data = b"\n".join(line[5:].lstrip() for line in frame.splitlines() if line.startswith(b"data:"))
    # 根据 data 识别可提前完成的路径，避免继续执行后续步骤
    if not data:
        # 在 consume_sse 此路径结束处理，避免落入后续不适用的操作
        return
    # 依据 data 区分处理路径，保证 consume_sse 只执行适用分支
    if data == b"[DONE]":
        # 保存 row['done'] 的阶段状态，供 consume_sse 后续判断与输出复用
        row["done"] = True
        # 在 consume_sse 此路径结束处理，避免落入后续不适用的操作
        return
    # 恢复 value 的结构化输入，后续逻辑只处理解析后的数据形状
    value = json.loads(data)
    # 依据 value.get 区分处理路径，保证 consume_sse 只执行适用分支
    if value.get("error"):
        # 保存 row['stream_error'] 的阶段状态，供 consume_sse 后续判断与输出复用
        row["stream_error"] = True
    # 依据 value.get 区分处理路径，保证 consume_sse 只执行适用分支
    if value.get("usage"):
        # 保存 row['usage_exact'] 的阶段状态，供 consume_sse 后续判断与输出复用
        row["usage_exact"] = value["usage"] == {"prompt_tokens": 16, "completion_tokens": 8, "total_tokens": 24}
    # 逐轮处理 value.get，使 consume_sse 按声明的范围推进
    for choice in value.get("choices", []):
        # The controlled fixture emits text and a final stop; role and usage frames are counted separately.
        if choice.get("delta", {}).get("content"):
            # 通过 row.setdefault 维护 consume_sse 的阶段集合，使后续成员处理基于最新状态
            row.setdefault("content_ttft_seconds", elapsed)
            # 推进 row['content_events'] 的累计状态，让后续判定包含本轮处理结果
            row["content_events"] += 1
        # 依据 choice.get 区分处理路径，保证 consume_sse 只执行适用分支
        if choice.get("finish_reason") == "stop":
            # 保存 row['finish_stop'] 的阶段状态，供 consume_sse 后续判断与输出复用
            row["finish_stop"] = True


async def request_stream(
    url: str,
    key: str,
    duration: float,
    hz: int,
    identity: str | None,
    tls: ssl.SSLContext | None = None,
) -> dict[str, Any]:
    """Measure one fresh HTTP/1.1 connection through natural EndOfMessage, including terminal usage."""
    # TLS uses certificate/hostname verification; URL credentials and ambiguous fragments are refused.
    target = urlsplit(url)
    # 用 target.username、target.password、target.fragment、target.scheme、ta… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (
        target.scheme not in {"http", "https"}
        or not target.hostname
        or target.username
        or target.password
        or target.fragment
    ):
        # 终止 request_stream 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("requires an explicit HTTP(S) test endpoint without URL credentials")
    # 保存 context 的阶段状态，供 request_stream 后续判断与输出复用
    context = (tls or ssl.create_default_context()) if target.scheme == "https" else None
    # 保存 trace 的阶段状态，供 request_stream 后续判断与输出复用
    trace = uuid.uuid4().hex
    # 为 request_stream 固定 row 的成员与顺序，后续处理以此集合为边界
    row: dict[str, Any] = {
        "trace_hash": hashlib.sha256(trace.encode()).hexdigest(),
        "content_events": 0,
        "bytes": 0,
        "strict_success": False,
        "started_unix": time.time(),
    }
    # 保存 writer 的阶段状态，供 request_stream 后续判断与输出复用
    writer: asyncio.StreamWriter | None = None
    # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
    started = time.perf_counter()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Every request has the same finite timeout; a timeout never counts as natural drain.
        async with asyncio.timeout(120):
            # 异步调用完成后保留 (reader, writer)，供 request_stream 后续步骤使用
            reader, writer = await asyncio.open_connection(
                target.hostname,
                target.port or (443 if context else 80),
                ssl=context,
            )
            # 经 h11.Connection 取得 connection，供 request_stream 后续步骤使用
            connection = h11.Connection(h11.CLIENT)
            # 经 json.dumps(…).encode 取得 body，供 request_stream 后续步骤使用
            body = json.dumps(
                {
                    "model": "employee-load-model",
                    "stream": True,
                    "stream_options": {"include_usage": True},
                    "max_tokens": 32,
                    "messages": [
                        {
                            "role": "user",
                            "content": json.dumps(
                                {
                                    "fixture": "performance-01",
                                    "seconds": duration,
                                    "hz": hz,
                                }
                            ),
                        }
                    ],
                }
            ).encode()
            # 为 request_stream 固定 headers 的成员与顺序，后续处理以此集合为边界
            headers = [
                ("Host", target.netloc),
                ("Authorization", "Bearer " + key),
                ("X-Trace-ID", trace),
                ("Content-Type", "application/json"),
                ("Content-Length", str(len(body))),
                ("Connection", "close"),
            ]
            # 依据 identity 区分处理路径，保证 request_stream 只执行适用分支
            if identity is not None:
                # 通过 headers.append 维护 request_stream 的阶段集合，使后续成员处理基于最新状态
                headers.append(("Idempotency-Key", identity))
            # h11 validates headers and handles chunked framing; credentials are held only in memory.
            path = target.path or "/"
            # 依据 target.query 区分处理路径，保证 request_stream 只执行适用分支
            if target.query:
                # 推进 path 的累计状态，让后续判定包含本轮处理结果
                path += "?" + target.query
            # 通过 writer.write 交付 request_stream 的输出，使调用方或后续步骤取得结果
            writer.write(connection.send(h11.Request(method="POST", target=path, headers=headers)))
            # 通过 writer.write 交付 request_stream 的输出，使调用方或后续步骤取得结果
            writer.write(connection.send(h11.Data(data=body)))
            # 通过 writer.write 交付 request_stream 的输出，使调用方或后续步骤取得结果
            writer.write(connection.send(h11.EndOfMessage()))
            # 等待 writer.drain 完成 request_stream 此阶段的边界操作
            await writer.drain()
            # 保存 buffer 的阶段状态，供 request_stream 后续判断与输出复用
            buffer = b""
            # 逐轮处理 此处限定的输入，使 request_stream 按声明的范围推进
            while True:
                # 经 connection.next_event 取得 event，供 request_stream 后续步骤使用
                event = connection.next_event()
                # 依据 event、h11.NEED_DATA 区分处理路径，保证 request_stream 只执行适用分支
                if event is h11.NEED_DATA:
                    # 保存 raw 的本次读取快照，后续校验以同一份输入为准
                    raw = await reader.read(65536)
                    # 依据 raw 区分处理路径，保证 request_stream 只执行适用分支
                    if raw:
                        # 通过 row.setdefault 维护 request_stream 的阶段集合，使后续成员处理基于最新状态
                        row.setdefault("ttfb_seconds", time.perf_counter() - started)
                    # 调用 connection.receive_data 完成 request_stream 此阶段的边界操作
                    connection.receive_data(raw)
                # 依据 isinstance、event、h11.Response 区分处理路径，保证 request_stream 只执行适用分支
                elif isinstance(event, h11.Response):
                    # 保存 row['status'] 的阶段状态，供 request_stream 后续判断与输出复用
                    row["status"] = event.status_code
                    # 保存 row['headers_seconds'] 的阶段状态，供 request_stream 后续判断与输出复用
                    row["headers_seconds"] = time.perf_counter() - started
                    # Only server response metadata can mark a queued request; TTFT still starts before TCP/TLS.
                    response_headers = dict(event.headers)
                    # 保存 row['input_queued'] 的阶段状态，供 request_stream 后续判断与输出复用
                    row["input_queued"] = response_headers.get(b"x-bustoken-input-queued") == b"1"
                    # 依据 row 区分处理路径，保证 request_stream 只执行适用分支
                    if row["input_queued"]:
                        # 经 float 取得 row['queue_wait_seconds']，供 request_stream 后续步骤使用
                        row["queue_wait_seconds"] = float(response_headers.get(b"x-bustoken-queue-wait-seconds", b"nan"))
                # 依据 isinstance、event、h11.Data 区分处理路径，保证 request_stream 只执行适用分支
                elif isinstance(event, h11.Data):
                    # 推进 row['bytes'] 的累计状态，让后续判定包含本轮处理结果
                    row["bytes"] += len(event.data)
                    # Error bodies stay out of reports; successful fixture frames are bounded before parsing.
                    if row.get("status") == 200:
                        # 推进 buffer 的累计状态，让后续判定包含本轮处理结果
                        buffer += bytes(event.data)
                        # 用 len、buffer 守住此处前置约束，不满足合法路径时立即拒绝继续
                        if len(buffer) > 131072:
                            # 终止 request_stream 此条失败路径，将异常交给调用方决定后续处理
                            raise ValueError("oversized_fixture_frame")
                        # 逐轮处理 buffer，使 request_stream 按声明的范围推进
                        while b"\n\n" in buffer:
                            # 经 buffer.split 取得 (frame, buffer)，供 request_stream 后续步骤使用
                            frame, buffer = buffer.split(b"\n\n", 1)
                            # 调用 consume_sse 完成 request_stream 此阶段的边界操作
                            consume_sse(frame, row, time.perf_counter() - started)
                # 依据 isinstance、event、h11.EndOfMessage 区分处理路径，保证 request_stream 只执行适用分支
                elif isinstance(event, h11.EndOfMessage):
                    # 保存 row['natural_eof'] 的阶段状态，供 request_stream 后续判断与输出复用
                    row["natural_eof"] = True
                    # 保存 row['full_seconds'] 的阶段状态，供 request_stream 后续判断与输出复用
                    row["full_seconds"] = time.perf_counter() - started
                    # 结束当前循环，继续执行循环后的步骤
                    break
                # 用 isinstance、event、h11.ConnectionClosed 守住此处前置约束，不满足合法路径时立即拒绝继续
                elif isinstance(event, h11.ConnectionClosed):
                    # 终止 request_stream 此条失败路径，将异常交给调用方决定后续处理
                    raise ValueError("premature_eof")
            # 经 bool 取得 row['strict_success']，供 request_stream 后续步骤使用
            row["strict_success"] = bool(
                row.get("status") == 200
                and row.get("done")
                and row.get("usage_exact")
                and row.get("finish_stop")
                and row["content_events"]
                and not row.get("stream_error")
            )
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, TimeoutError, ValueError, h11.ProtocolError) as error:
        # Error class is sufficient for driver failures; exceptions may contain sensitive header material.
        row["error_type"] = type(error).__name__
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Close and await the transport even on timeout; the user slot remains owned until this returns.
        if writer is not None:
            # 完成 writer.close 的资源收尾，避免 request_stream 结束后继续占用该资源
            writer.close()
            # 把资源使用限定在 suppress(OSError) 内，退出时交还上下文管理器收尾
            with suppress(OSError):
                # 等待 writer.wait_closed 完成 request_stream 此阶段的边界操作
                await writer.wait_closed()
        # 保存 row['elapsed_seconds'] 的阶段状态，供 request_stream 后续判断与输出复用
        row["elapsed_seconds"] = time.perf_counter() - started
    # 将 row 交还调用方，作为 request_stream 的处理结果
    return row


def summarize(rows: list[dict[str, Any]], window: float) -> dict[str, Any]:
    """Preserve all demand dispositions and separate raw TTFB from effective content TTFT."""
    # Client success still requires independent database reconciliation before a result can pass validation.
    sent = [row for row in rows if row["disposition"] == "sent"]
    # 经 sum 取得 successes，供 summarize 后续步骤使用
    successes = sum(row["strict_success"] for row in sent)
    # 为 summarize 固定 result 的成员与顺序，后续处理以此集合为边界
    result: dict[str, Any] = {
        "demand": len(rows),
        "sent": len(sent),
        "strict_success": successes,
        "errors": len(sent) - successes,
        "user_cap_skipped": sum(row["disposition"] == "user_cap" for row in rows),
        "driver_skipped": sum(row["disposition"] == "driver_late" for row in rows),
        "send_window_seconds": window,
        "http_statuses": dict(Counter(str(row.get("status", "transport_error")) for row in sent)),
        "natural_drain": all(row.get("natural_eof") is True for row in sent),
    }
    # 逐轮处理 此处限定的输入，使 summarize 按声明的范围推进
    for metric in ("ttfb", "content_ttft", "full"):
        # 按此处筛选与映射规则准备 samples，限定后续处理的数据范围
        samples = [row[metric + "_seconds"] for row in sent if metric + "_seconds" in row]
        # 逐轮处理 此处限定的输入，使 summarize 按声明的范围推进
        for fraction in (0.5, 0.95, 0.99):
            # 经 percentile 取得 result[f'{metric}_p{int(fraction * 100)}_seconds']，供 summarize 后续步骤使用
            result[f"{metric}_p{int(fraction * 100)}_seconds"] = percentile(samples, fraction)
    # Queue wait is never subtracted from first-content latency or hidden in a successful HTTP denominator.
    queued = [row for row in sent if row.get("input_queued") is True]
    # 经 len 取得 result['queued_sent']，供 summarize 后续步骤使用
    result["queued_sent"] = len(queued)
    # 经 sum 取得 result['queued_strict_success']，供 summarize 后续步骤使用
    result["queued_strict_success"] = sum(row["strict_success"] for row in queued)
    # 逐轮处理 queued、r、sent、r.get，使 summarize 按声明的范围推进
    for label, cohort in (("queued", queued), ("nonqueued", [r for r in sent if r.get("input_queued") is False])):
        # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
        values = [r["content_ttft_seconds"] for r in cohort if r.get("strict_success") and "content_ttft_seconds" in r]
        # 经 percentile 取得 result[f'{label}_content_ttft_p99_seconds']，供 summarize 后续步骤使用
        result[f"{label}_content_ttft_p99_seconds"] = percentile(values, 0.99)
        # 保存 result[f'{label}_content_ttft_max_seconds'] 的阶段状态，供 summarize 后续判断与输出复用
        result[f"{label}_content_ttft_max_seconds"] = max(values) if values else None
    # 将 result 交还调用方，作为 summarize 的处理结果
    return result


async def execute(
    run: dict[str, Any],
    events: list[dict[str, Any]],
    keys: list[str],
    url: str,
    tls: ssl.SSLContext | None = None,
) -> dict[str, Any]:
    """Keep continuous cohorts in flight across boundaries and never refill on completion."""
    # Slot ownership changes synchronously at dispatch, preventing same-time arrivals from exceeding five.
    active = [0] * len(keys)
    # 为 execute 固定 rows 的成员与顺序，后续处理以此集合为边界
    rows: list[dict[str, Any]] = []
    # 为 execute 固定 tasks 的成员与顺序，后续处理以此集合为边界
    tasks: list[asyncio.Task[None]] = []
    # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
    started = time.perf_counter()
    # 保存 seconds 的阶段状态，供 execute 后续判断与输出复用
    seconds = run["seconds_per_step"]
    # 保存 window 的阶段状态，供 execute 后续判断与输出复用
    window = seconds * len(run["users"])

    async def dispatch(row: dict[str, Any], event: dict[str, Any], index: int) -> None:
        """Release only this request's slot after its network cleanup."""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 保存 duration 的阶段状态，供 dispatch 后续判断与输出复用
            duration = 12 if run["model"] == "fixed12" else event["mixed_seconds"]
            # 保存 identity 的阶段状态，供 dispatch 后续判断与输出复用
            identity = f"perf-{run['run_id']}-{index}" if run["idempotency"] == "unique" else None
            # 通过 row.update 维护 dispatch 的阶段集合，使后续成员处理基于最新状态
            row.update(await request_stream(url, keys[event["user"]], duration, run["event_hz"], identity, tls))
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 推进 active[event['user']] 的累计状态，让后续判定包含本轮处理结果
            active[event["user"]] -= 1

    # 逐轮处理 enumerate、events，使 execute 按声明的范围推进
    for index, event in enumerate(events):
        # Late demand is reported, never silently queued until capacity becomes available.
        await asyncio.sleep(max(0, started + event["at_seconds"] - time.perf_counter()))
        # 经 max 取得 lag，供 execute 后续步骤使用
        lag = max(0, time.perf_counter() - started - event["at_seconds"])
        # 为 execute 固定 row 的成员与顺序，后续处理以此集合为边界
        row = {
            "index": index,
            "user": event["user"],
            "phase": int(event["at_seconds"] / seconds),
            "dispatch_lag_seconds": lag,
        }
        # 通过 rows.append 维护 execute 的阶段集合，使后续成员处理基于最新状态
        rows.append(row)
        # 依据 lag 区分处理路径，保证 execute 只执行适用分支
        if lag > 1:
            # 保存 row['disposition'] 的阶段状态，供 execute 后续判断与输出复用
            row["disposition"] = "driver_late"
        # 依据 active、run、event 区分处理路径，保证 execute 只执行适用分支
        elif active[event["user"]] >= run["user_cap"]:
            # 保存 row['disposition'] 的阶段状态，供 execute 后续判断与输出复用
            row["disposition"] = "user_cap"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 保存 row['disposition'] 的阶段状态，供 execute 后续判断与输出复用
            row["disposition"] = "sent"
            # 推进 active[event['user']] 的累计状态，让后续判定包含本轮处理结果
            active[event["user"]] += 1
            # 经 asyncio.create_task 取得 task，供 execute 后续步骤使用
            task = asyncio.create_task(dispatch(row, event, index))
            # 通过 tasks.append 维护 execute 的阶段集合，使后续成员处理基于最新状态
            tasks.append(task)
    # Complete the full planned sending window, then naturally drain every outstanding request.
    await asyncio.sleep(max(0, started + window - time.perf_counter()))
    # 为 drain_started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
    drain_started = time.perf_counter()
    # 依据 tasks 区分处理路径，保证 execute 只执行适用分支
    if tasks:
        # 等待 asyncio.gather 完成 execute 此阶段的边界操作
        await asyncio.gather(*tasks)
    # 为 execute 固定 result 的成员与顺序，后续处理以此集合为边界
    result = {
        **run,
        **summarize(rows, window),
        "client_drain_seconds": time.perf_counter() - drain_started,
        "rows": rows,
    }
    # 依据 run 区分处理路径，保证 execute 只执行适用分支
    if run["trajectory"] == "continuous":
        # 按此处筛选与映射规则准备 result['phases']，限定后续处理的数据范围
        result["phases"] = [
            {"users": [size], **summarize([row for row in rows if row["phase"] == index], seconds)}
            for index, size in enumerate(run["users"])
        ]
    # 将 result 交还调用方，作为 execute 的处理结果
    return result


def main() -> None:
    """Run an explicitly selected matrix cell, preserving private keys outside its report."""
    # Plan integrity and required Key scope are checked before network activity begins.
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--manifest", type=Path, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--run-id", required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--keys", type=Path, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--url", required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument(
        "--ca-file", type=Path, help="Explicit trusted test CA; certificate and hostname checks remain on"
    )
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--output", type=Path, required=True)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 恢复 bundle 的结构化输入，后续逻辑只处理解析后的数据形状
    bundle = json.loads(args.manifest.read_text(encoding="utf-8"))
    # 经 next 取得 run，供 main 后续步骤使用
    run = next(item for item in bundle["runs"] if item["run_id"] == args.run_id)
    # 保存 plan 的阶段状态，供 main 后续判断与输出复用
    plan = bundle["plans"][run["plan_id"]]
    # 用 args.output.exists、digest、plan 守住此处前置约束，不满足合法路径时立即拒绝继续
    if digest(plan["events"]) != plan["sha256"] or args.output.exists():
        # 终止 main 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("demand_changed_or_output_exists")
    # 按此处筛选与映射规则准备 keys，限定后续处理的数据范围
    keys = [item["api_key"] for item in json.loads(args.keys.read_text())["keys"]]
    # 用 len、keys、max、run 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(keys) < max(run["users"]):
        # 终止 main 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("insufficient_key_scope")
    # Reuse one verified TLS context per driver process; every request still opens a fresh TCP/TLS connection.
    tls = ssl.create_default_context(cafile=args.ca_file) if urlsplit(args.url).scheme == "https" else None
    # 经 asyncio.run 取得 result，供 main 后续步骤使用
    result = asyncio.run(execute(run, plan["events"], keys, args.url, tls))
    # 保存 result['demand_sha256'] 的阶段状态，供 main 后续判断与输出复用
    result["demand_sha256"] = plan["sha256"]
    # Durable output is exclusive and private; no stdout includes credentials or generated request bodies.
    descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    # 把资源使用限定在 os.fdopen(descriptor, 'w', encoding='utf-8') 内，退出时交还上下文管理器收尾
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        # 通过 json.dump 交付 main 的输出，使调用方或后续步骤取得结果
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print(json.dumps({key: result[key] for key in ("run_id", "demand", "sent", "strict_success", "errors")}))


# Importing helpers for unit tests has no I/O side effects.
if __name__ == "__main__":
    # 调用 main 完成 performance_load 此阶段的边界操作
    main()
