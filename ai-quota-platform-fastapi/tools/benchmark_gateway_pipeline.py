"""Controlled loopback HTTP gateway benchmark across immutable source snapshots.

Uses real authentication, admission, upstream HTTP transport and settlement. Fixtures
are synthetic; each worker owns an absent random SQL schema. No deployment or SLA claim.
"""

# 装配 argparse 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
from collections.abc import AsyncIterator  # noqa: F401 - referenced by PEP 484 type comments

# 装配 asynccontextmanager, suppress 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
from contextlib import asynccontextmanager, suppress

# 装配 Decimal 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
from decimal import Decimal

# 装配 wraps 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
from functools import wraps

# 装配 hashlib 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import hashlib

# 装配 importlib.util 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import importlib.util

# 装配 json 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import json

# 装配 math 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import math

# 装配 os 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
from pathlib import Path

# 装配 resource 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import resource
import secrets

# 装配 signal 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import signal

# 装配 subprocess 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import sys

# 装配 time 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 benchmark_gateway_pipeline 使用标准接口完成其职责
from uuid import uuid4


# 为 benchmark_gateway_pipeline 固定 USAGE 的成员与顺序，后续处理以此集合为边界
USAGE = {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}

# Resolve beside this driver, never from the selected baseline application's tools package.
_metrics_path = Path(__file__).with_name("benchmark_gateway_metrics.py")
# 经 importlib.util.spec_from_file_location 取得 _metrics_spec，供 benchmark_gateway_pipeline 后续步骤使用
_metrics_spec = importlib.util.spec_from_file_location("benchmark_gateway_metrics", _metrics_path)
# 核对 _metrics_spec、_metrics_spec.loader 满足 benchmark_gateway_pipeline 的预期契约
assert _metrics_spec is not None and _metrics_spec.loader is not None
# 经 importlib.util.module_from_spec 取得 metrics，供 benchmark_gateway_pipeline 后续步骤使用
metrics = importlib.util.module_from_spec(_metrics_spec)
# 调用 _metrics_spec.loader.exec_module 完成 benchmark_gateway_pipeline 此阶段的边界操作
_metrics_spec.loader.exec_module(metrics)


def request_body(*, stream, input_bytes):
    """Use exact ASCII content bytes, retaining the historical default payload."""
    # 保存 seed 的阶段状态，供 request_body 后续判断与输出复用
    seed = "controlled benchmark"
    # 为 request_body 固定 body 的成员与顺序，后续处理以此集合为边界
    body = {
        "model": "deepseek-chat", "messages": [{"role": "user", "content":
            (seed * math.ceil(input_bytes / len(seed)))[:input_bytes]}],
        "max_tokens": 20, "stream": stream,
    }
    # 依据 stream 区分处理路径，保证 request_body 只执行适用分支
    if stream:
        # 为 request_body 固定 body['stream_options'] 的成员与顺序，后续处理以此集合为边界
        body["stream_options"] = {"include_usage": True}
    # 将 body 交还调用方，作为 request_body 的处理结果
    return body


# 定义函数 content_piece，接收 chunk_bytes
def content_piece(chunk_bytes):
    # 将 chunk_bytes、math.ceil 交还调用方，作为 content_piece 的处理结果
    return ("controlled" * math.ceil(chunk_bytes / 10))[:chunk_bytes]


def upstream_frames(*, chunks, chunk_bytes, model="deepseek-chat"):
    """Generate bounded records lazily; synthetic usage is independent of byte size."""
    # 为 upstream_frames 固定 base 的成员与顺序，后续处理以此集合为边界
    base = {"id": "controlled", "object": "chat.completion.chunk", "model": model}
    # 逐轮处理 range、chunks，使 upstream_frames 按声明的范围推进
    for _ in range(chunks):
        # 向调用方逐项交付 ('data: ' + json.dumps({**base, 'choices': [{'index': 0, 'delta': {'content': con…
        yield ("data: " + json.dumps({**base, "choices": [{"index": 0,
            "delta": {"content": content_piece(chunk_bytes)}, "finish_reason": None}]}) + "\n\n").encode()
    # 向调用方逐项交付 ('data: ' + json.dumps({**base, 'choices': [{'index': 0, 'delta': {}, 'finish_rea…
    yield ("data: " + json.dumps({**base, "choices": [{"index": 0, "delta": {},
        "finish_reason": "stop"}], "usage": USAGE}) + "\n\n").encode()
    # 向调用方逐项交付 b'data: [DONE]\n\n'
    yield b"data: [DONE]\n\n"


class StreamObservation:
    """Validate arbitrarily split SSE without retaining the response or payload list."""

    # 定义函数 __init__，接收 self, chunks, chunk_bytes
    def __init__(self, *, chunks, chunk_bytes):
        # 保存 self.pending 的阶段状态，供 __init__ 后续判断与输出复用
        self.pending = b""
        # 保存 self.chunks 的阶段状态，供 __init__ 后续判断与输出复用
        self.chunks = chunks
        # 经 content_piece 取得 self.piece，供 __init__ 后续步骤使用
        self.piece = content_piece(chunk_bytes)
        # 保存 self.content_frames 的阶段状态，供 __init__ 后续判断与输出复用
        self.content_frames = 0
        # 保存 self.content_bytes 的阶段状态，供 __init__ 后续判断与输出复用
        self.content_bytes = 0
        # 保存 self.done 的阶段状态，供 __init__ 后续判断与输出复用
        self.done = False
        # 保存 self.stopped 的阶段状态，供 __init__ 后续判断与输出复用
        self.stopped = False
        # 保存 self.invalid 的阶段状态，供 __init__ 后续判断与输出复用
        self.invalid = False
        # 保存 self.usage 的阶段状态，供 __init__ 后续判断与输出复用
        self.usage = None

    # 定义函数 feed，接收 self, chunk
    def feed(self, chunk):
        # 推进 self.pending 的累计状态，让后续判定包含本轮处理结果
        self.pending += chunk
        # 保存 saw_content 的阶段状态，供 feed 后续判断与输出复用
        saw_content = False
        # 逐轮处理 self.pending，使 feed 按声明的范围推进
        while b"\n\n" in self.pending:
            # 经 self.pending.split 取得 (frame, self.pending)，供 feed 后续步骤使用
            frame, self.pending = self.pending.split(b"\n\n", 1)
            # 用 len、frame 守住此处前置约束，不满足合法路径时立即拒绝继续
            if len(frame) > 131072:
                # 终止 feed 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("benchmark SSE frame exceeds bound")
            # 经 Constant.join 取得 content，供 feed 后续步骤使用
            content = b"\n".join(line[5:].lstrip() for line in frame.splitlines() if line.startswith(b"data:"))
            # 依据 content 区分处理路径，保证 feed 只执行适用分支
            if content == b"[DONE]":
                # 推进 self.invalid 的累计状态，让后续判定包含本轮处理结果
                self.invalid |= self.done
                # 保存 self.done 的阶段状态，供 feed 后续判断与输出复用
                self.done = True
            # 依据 content 区分处理路径，保证 feed 只执行适用分支
            elif content:
                # 推进 self.invalid 的累计状态，让后续判定包含本轮处理结果
                self.invalid |= self.done
                # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
                payload = json.loads(content)
                # 推进 self.invalid 的累计状态，让后续判定包含本轮处理结果
                self.invalid |= bool(payload.get("error"))
                # 依据 payload.get 区分处理路径，保证 feed 只执行适用分支
                if payload.get("usage"):
                    # 保存 self.usage 的阶段状态，供 feed 后续判断与输出复用
                    self.usage = payload["usage"]
                # 逐轮处理 payload.get，使 feed 按声明的范围推进
                for choice in payload.get("choices", []):
                    # 经 choice.get(…).get 取得 text，供 feed 后续步骤使用
                    text = choice.get("delta", {}).get("content")
                    # 依据 text 区分处理路径，保证 feed 只执行适用分支
                    if text:
                        # 保存 saw_content 的阶段状态，供 feed 后续判断与输出复用
                        saw_content = True
                        # 推进 self.content_frames 的累计状态，让后续判定包含本轮处理结果
                        self.content_frames += 1
                        # 推进 self.content_bytes 的累计状态，让后续判定包含本轮处理结果
                        self.content_bytes += len(text.encode())
                        # 推进 self.invalid 的累计状态，让后续判定包含本轮处理结果
                        self.invalid |= text != self.piece
                    # 推进 self.stopped 的累计状态，让后续判定包含本轮处理结果
                    self.stopped |= choice.get("finish_reason") == "stop"
        # 用 len、self.pending 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(self.pending) > 131072:
            # 终止 feed 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("benchmark SSE pending bytes exceed bound")
        # 将 saw_content 交还调用方，作为 feed 的处理结果
        return saw_content

    # 定义函数 complete，接收 self
    def complete(self):
        # 将 self.done、self.stopped、self.invalid、self.usage、USAGE 交还调用方，作为 complete 的处理结果
        return (self.done and self.stopped and not self.invalid and not self.pending.strip()
                and self.usage == USAGE and self.content_frames == self.chunks
                and self.content_bytes == self.chunks * len(self.piece))


class SentBodyCounter:
    """Count response bytes only after the ASGI send returns successfully."""

    # 定义函数 __init__，接收 self, app, counts
    def __init__(self, app, *, counts):
        # 为 __init__ 固定 (self.app, self.counts) 的成员与顺序，后续处理以此集合为边界
        self.app, self.counts = app, counts

    # 定义异步函数 __call__，接收 self, scope, receive, send
    async def __call__(self, scope, receive, send):
        # 定义异步函数 observed，接收 message
        async def observed(message):
            # 等待 send 完成 observed 此阶段的边界操作
            await send(message)
            # 依据 message 区分处理路径，保证 observed 只执行适用分支
            if message["type"] == "http.response.body":
                # 推进 self.counts['body_bytes'] 的累计状态，让后续判定包含本轮处理结果
                self.counts["body_bytes"] += len(message.get("body", b""))
                # 推进 self.counts['body_messages'] 的累计状态，让后续判定包含本轮处理结果
                self.counts["body_messages"] += 1

        # 等待 self.app 完成 __call__ 此阶段的边界操作
        await self.app(scope, receive, observed if scope.get("path") == "/v1/chat/completions" else send)


async def paced_chunks(response, *, read_delay_ms, chunk_bytes, stats):
    """Pace fixed decoded reads, with a bounded final short read, after consumption."""
    # 逐轮处理 response.aiter_bytes、read_delay_ms、chunk_bytes，使 paced_chunks 按声明的范围推进
    async for chunk in response.aiter_bytes(chunk_size=chunk_bytes if read_delay_ms else None):
        # 向调用方逐项交付 chunk
        yield chunk
        # 依据 read_delay_ms 区分处理路径，保证 paced_chunks 只执行适用分支
        if read_delay_ms:
            # 为 paused 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            paused = time.perf_counter()
            # 等待 asyncio.sleep 完成 paced_chunks 此阶段的边界操作
            await asyncio.sleep(read_delay_ms / 1000)
            # 推进 stats['read_delay_seconds'] 的累计状态，让后续判定包含本轮处理结果
            stats["read_delay_seconds"] += time.perf_counter() - paused


# 定义函数 percentile，接收 values, fraction
def percentile(values, fraction):
    # type: (list[float], float) -> float | None
    # Use nearest rank so the same finite sample rule applies to every version.
    return sorted(values)[max(0, math.ceil(len(values) * fraction) - 1)] if values else None


# 定义函数 source_hash，接收 root
def source_hash(root):
    # type: (Path) -> str
    # Fingerprint application source bytes without importing or modifying the selected tree.
    digest = hashlib.sha256()
    # 逐轮处理 sorted、BinOp.rglob、root，使 source_hash 按声明的范围推进
    for path in sorted((root / "app").rglob("*.py")):
        # 通过 digest.update 维护 source_hash 的阶段集合，使后续成员处理基于最新状态
        digest.update(str(path.relative_to(root)).encode())
        # 通过 digest.update 维护 source_hash 的阶段集合，使后续成员处理基于最新状态
        digest.update(path.read_bytes())
    # 将 digest.hexdigest 交还调用方，作为 source_hash 的处理结果
    return digest.hexdigest()


async def consumer_loop(runner, stop, stats, *, interval, timeout):
    """Run one real bounded consumer at a time; make failures visible to the driver."""
    # 逐轮处理 stop.is_set，使 consumer_loop 按声明的范围推进
    while not stop.is_set():
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 异步调用完成后保留 counts，供 consumer_loop 后续步骤使用
            counts = await asyncio.wait_for(runner(), timeout=timeout)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception as error:
            # 保存 stats['error'] 的阶段状态，供 consumer_loop 后续判断与输出复用
            stats["error"] = type(error).__name__
            # 在 consumer_loop 此路径结束处理，避免落入后续不适用的操作
            return
        # 推进 stats['passes'] 的累计状态，让后续判定包含本轮处理结果
        stats["passes"] += 1
        # 逐轮处理 BoolOp.items、counts，使 consumer_loop 按声明的范围推进
        for key, value in (counts or {}).items():
            # 依据 isinstance、value、int 区分处理路径，保证 consumer_loop 只执行适用分支
            if isinstance(value, int):
                # 保存 stats['totals'][key] 的阶段状态，供 consumer_loop 后续判断与输出复用
                stats["totals"][key] = stats["totals"].get(key, 0) + value
        # 把资源使用限定在 suppress(TimeoutError) 内，退出时交还上下文管理器收尾
        with suppress(TimeoutError):
            # 等待 asyncio.wait_for 完成 consumer_loop 此阶段的边界操作
            await asyncio.wait_for(stop.wait(), timeout=interval)


async def drain_backlog(fetch, *, timeout, interval, expected_requests=None):
    """Require two quiet snapshots after EOF; retain the last counts on timeout."""
    # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
    started = time.perf_counter()
    # 保存 deadline 的阶段状态，供 drain_backlog 后续判断与输出复用
    deadline = started + timeout
    # 保存 previous_sources 的阶段状态，供 drain_backlog 后续判断与输出复用
    previous_sources = None
    # 保存 quiet 的阶段状态，供 drain_backlog 后续判断与输出复用
    quiet = 0
    # 为 drain_backlog 固定 latest 的成员与顺序，后续处理以此集合为边界
    latest: dict[str, Any] = {}
    # 逐轮处理 此处限定的输入，使 drain_backlog 按声明的范围推进
    while True:
        # 保存 remaining 的阶段状态，供 drain_backlog 后续判断与输出复用
        remaining = deadline - time.perf_counter()
        # 根据 remaining 识别可提前完成的路径，避免继续执行后续步骤
        if remaining <= 0:
            # 将 latest、started、time.perf_counter 交还调用方，作为 drain_backlog 的处理结果
            return {"drained": False, "reason": "timeout", "seconds": time.perf_counter() - started, "snapshot": latest}
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 异步调用完成后保留 latest，供 drain_backlog 后续步骤使用
            latest = await asyncio.wait_for(fetch(), timeout=remaining)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except TimeoutError:
            # 将 latest、started、time.perf_counter 交还调用方，作为 drain_backlog 的处理结果
            return {"drained": False, "reason": "snapshot_timeout", "seconds": time.perf_counter() - started, "snapshot": latest}
        # 保存 backlog 的阶段状态，供 drain_backlog 后续判断与输出复用
        backlog = latest["backlog"]
        # 按此处筛选与映射规则准备 errors，限定后续处理的数据范围
        errors = {key: value["error"] for key, value in latest.get("consumers", {}).items() if value.get("error")}
        # 根据 errors 识别可提前完成的路径，避免继续执行后续步骤
        if errors:
            # 将 errors、latest、started、time.perf_counter 交还调用方，作为 drain_backlog 的处理结果
            return {"drained": False, "reason": "consumer_failure", "errors": errors, "seconds": time.perf_counter() - started, "snapshot": latest}
        # 保存 empty 的阶段状态，供 drain_backlog 后续判断与输出复用
        empty = not any(backlog[key] for key in ("settlement_pending", "audit_pending", "audit_spool_files"))
        # 依据 expected_requests 区分处理路径，保证 drain_backlog 只执行适用分支
        if expected_requests is not None:
            # 经 latest.get 取得 audits，供 drain_backlog 后续步骤使用
            audits = latest.get("audit_projection", [])
            # 经 latest.get 取得 facts，供 drain_backlog 后续步骤使用
            facts = latest.get("facts", [])
            # 保存 empty 的阶段状态，供 drain_backlog 后续判断与输出复用
            empty = (
                empty
                and sum(item["count"] for item in audits) == expected_requests
                and all(item["status"] == "completed" for item in audits)
                and sum(item["requests"] for item in facts) == expected_requests
                and all(item["status"] == "accounted" for item in facts)
            )
        # 保存 sources 的阶段状态，供 drain_backlog 后续判断与输出复用
        sources = backlog["audit_source_events"]
        # 保存 quiet 的阶段状态，供 drain_backlog 后续判断与输出复用
        quiet = quiet + 1 if empty and sources == previous_sources else 0
        # 根据 quiet 识别可提前完成的路径，避免继续执行后续步骤
        if quiet >= 2:
            # 将 latest、started、time.perf_counter 交还调用方，作为 drain_backlog 的处理结果
            return {"drained": True, "seconds": time.perf_counter() - started, "snapshot": latest}
        # 保存 previous_sources 的阶段状态，供 drain_backlog 后续判断与输出复用
        previous_sources = sources
        # 等待 asyncio.sleep 完成 drain_backlog 此阶段的边界操作
        await asyncio.sleep(min(interval, max(0, deadline - time.perf_counter())))


# 定义异步函数 upstream，接收 args
async def upstream(args):

    # type: (argparse.Namespace) -> None
    # Serve deterministic synthetic usage over actual loopback TCP.
    from fastapi import FastAPI, Request

    # 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
    from fastapi.responses import JSONResponse, StreamingResponse

    # 装配 uvicorn 依赖，使 upstream 使用标准接口完成其职责
    import uvicorn

    # 经 FastAPI 取得 app，供 upstream 后续步骤使用
    app = FastAPI()
    # 为 upstream 固定 counts 的成员与顺序，后续处理以此集合为边界
    counts = {
        "requests": 0,
        "delay_ms": args.delay_ms,
        "chunks": args.chunks, "chunk_bytes": args.chunk_bytes,
        "usage": USAGE,
        "usage_semantics": "fixed synthetic counters; independent of generated content size",
        "sent": {"body_bytes": 0, "body_messages": 0},
    }

    # 调用 app.add_middleware 完成 upstream 此阶段的边界操作
    app.add_middleware(SentBodyCounter, counts=counts["sent"])

    # 定义异步函数 count，封装此处处理步骤
    @app.get("/__benchmark__/count")
    async def count():
        # type: () -> dict[str, Any]
        # Expose only synthetic request counts for outbound-call reconciliation.
        return counts

    # 定义异步函数 chat，接收 request
    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        # type: (...) -> Any
        # Match streaming and nonstreaming usage while keeping the configured total delay fixed.
        body = await request.json()
        # 推进 counts['requests'] 的累计状态，让后续判定包含本轮处理结果
        counts["requests"] += 1
        # 核对 body 满足 chat 的预期契约
        assert body["model"] == "deepseek-chat"
        # 为 chat 固定 usage 的成员与顺序，后续处理以此集合为边界
        usage = {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}
        # 依据 body.get 区分处理路径，保证 chat 只执行适用分支
        if not body.get("stream"):
            # 等待 asyncio.sleep 完成 chat 此阶段的边界操作
            await asyncio.sleep(args.delay_ms / 1000)
            # 将 JSONResponse、usage、body 交还调用方，作为 chat 的处理结果
            return JSONResponse(
                {
                    "id": "controlled",
                    "object": "chat.completion",
                    "model": body["model"],
                    "choices": [
                        {"index": 0, "message": {"role": "assistant", "content": "controlled"}, "finish_reason": "stop"}
                    ],
                    "usage": usage,
                }
            )

        # 定义异步函数 events，封装此处处理步骤
        async def events():
            # Delay is the total configured stream duration, split over content
            # records and final usage; the default still produces two JSON frames.
            for index, frame in enumerate(upstream_frames(
                chunks=args.chunks, chunk_bytes=args.chunk_bytes, model=body["model"]
            )):
                # 依据 index、args.chunks 区分处理路径，保证 events 只执行适用分支
                if index <= args.chunks:
                    # 等待 asyncio.sleep 完成 events 此阶段的边界操作
                    await asyncio.sleep(args.delay_ms / 1000 / (args.chunks + 1))
                # 向调用方逐项交付 frame
                yield frame

        # 将 StreamingResponse、events 交还调用方，作为 chat 的处理结果
        return StreamingResponse(events(), media_type="text/event-stream")

    # 等待 uvicorn.Server(…).serve 完成 upstream 此阶段的边界操作
    await uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.upstream_port, log_level="warning")).serve()


# 定义异步函数 serve，接收 args
async def serve(args):
    # type: (argparse.Namespace) -> None
    # Initialize only a verified-absent owned schema and retain production request handling.
    root = Path(args.source_root).resolve()
    # 调用 sys.path.insert 完成 serve 此阶段的边界操作
    sys.path.insert(0, str(root))

    # Select the real HTTP role before configuration or database initialization.
    from app.core.service_role import select_process_role

    # 调用 select_process_role 完成 serve 此阶段的边界操作
    select_process_role("gateway")
    # 保存 schema 的阶段状态，供 serve 后续判断与输出复用
    schema = "tokenplatform_sql_review_" + uuid4().hex[:12]
    # 通过 os.environ.update 维护 serve 的阶段集合，使后续成员处理基于最新状态
    os.environ.update(
        MYSQL_DB=schema,
        PERFORMANCE_OBSERVATION_ENABLED="true",
        PERFORMANCE_TRACE_SAMPLE_RATE="1",
        GLOBAL_RATE_LIMIT_PER_MINUTE="100000",
        REDIS_DB=str(args.redis_db),
        REDIS_MAX_CONNECTIONS="100",
        REQUEST_AUDIT_SPOOL_DIRECTORY=str(Path(args.ready).resolve().with_suffix(".audit-spool")),
        GATEWAY_ASYNC_SETTLEMENT_ENABLED=str(args.async_settlement).lower(),
    )

    # 复用共享边界 app.core.config，避免在本模块复制其规则
    from app.core.config import settings

    # 核对 settings.MYSQL_HOST、args.mysql_port、settings.MYSQL_PORT 满足 serve 的预期契约
    assert settings.MYSQL_HOST == "127.0.0.1" and args.mysql_port == settings.MYSQL_PORT
    # 核对 settings.REDIS_HOST、args.redis_port、settings.REDIS_PORT 满足 serve 的预期契约
    assert settings.REDIS_HOST == "127.0.0.1" and args.redis_port == settings.REDIS_PORT
    # 经 importlib.util.spec_from_file_location 取得 spec，供 serve 后续步骤使用
    spec = importlib.util.spec_from_file_location("pipeline_fixture", args.fixture)
    # 用 spec、spec.loader 守住此处前置约束，不满足合法路径时立即拒绝继续
    if spec is None or spec.loader is None:
        # 终止 serve 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("benchmark fixture is not an importable Python source")
    # 经 importlib.util.module_from_spec 取得 fixture，供 serve 后续步骤使用
    fixture = importlib.util.module_from_spec(spec)
    # 调用 spec.loader.exec_module 完成 serve 此阶段的边界操作
    spec.loader.exec_module(fixture)
    # 把资源使用限定在 fixture.initialize_schema(schema) 内，退出时交还上下文管理器收尾
    with fixture.initialize_schema(schema):

        # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
        from sqlalchemy import event, text

        # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
        from sqlalchemy.engine import Engine

        # 装配 uvicorn 依赖，使 serve 使用标准接口完成其职责
        import uvicorn

        # 复用共享边界 app.core，避免在本模块复制其规则
        from app.core import performance

        # 复用共享边界 app.core.database，避免在本模块复制其规则
        from app.core.database import async_session

        # 复用共享边界 app.domains，避免在本模块复制其规则
        from app.domains import runtime

        # 复用共享边界 app.domains.accounting，避免在本模块复制其规则
        from app.domains.accounting import proxy_api

        # 复用共享边界 app.domains.integrations，避免在本模块复制其规则
        from app.domains.integrations import request_audit

        # 复用共享边界 app.main，避免在本模块复制其规则
        from app.main import create_app

        # 复用共享边界 app.utils.content_safety_client，避免在本模块复制其规则
        from app.utils.content_safety_client import content_safety_http_lifespan

        # 复用共享边界 app.utils.upstream_client，避免在本模块复制其规则
        from app.utils.upstream_client import upstream_http_lifespan

        # 复用共享边界 app.utils.vault_client，避免在本模块复制其规则
        from app.utils.vault_client import vault_http_lifespan

        # 异步调用完成后保留 keys，供 serve 后续步骤使用
        keys = await fixture.setup(async_session, args.size, f"http://127.0.0.1:{args.upstream_port}/v1", keys=args.keys)
        # 依据 isinstance、keys、str 区分处理路径，保证 serve 只执行适用分支
        if isinstance(keys, str):
            # 为 serve 固定 keys 的成员与顺序，后续处理以此集合为边界
            keys = [keys]

        # Resource injection only: production runtime builder and all authentication stay intact.
        async def runtime_factory(*, session_factory=async_session):
            # Inject isolated SQL sessions without replacing authentication or business services.
            return await runtime.build_runtime(session_factory=session_factory)

        # 保存 proxy_api.build_runtime 的阶段状态，供 serve 后续判断与输出复用
        proxy_api.build_runtime = runtime_factory

        # Equal instrumentation across snapshots; wrappers call the unmodified production methods.
        # Built-in hooks lack a nonstream settlement span, so retain these extra bounded labels.
        from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

        # 复用共享边界 app.domains.accounting.upstream_http，避免在本模块复制其规则
        from app.domains.accounting.upstream_http import ProductionHttpUpstream

        # 为 serve 固定 adapter_stages 的成员与顺序，后续处理以此集合为边界
        adapter_stages: dict[str, Any] = {}
        # 经 metrics.CompletionTiming 取得 completion_timing，供 serve 后续步骤使用
        completion_timing = metrics.CompletionTiming(args.samples + args.warmup)
        # 经 metrics.Histogram 取得 loop_lag，供 serve 后续步骤使用
        loop_lag = metrics.Histogram()
        # 经 metrics.Histogram 取得 locking_sql，供 serve 后续步骤使用
        locking_sql = metrics.Histogram()
        # 为 serve 固定 pool_samples 的成员与顺序，后续处理以此集合为边界
        pool_samples: dict[str, Any] = {}

        # 定义函数 instrument，接收 cls, method, label
        def instrument(cls, method, label):
            # type: (type[Any], str, str) -> None
            # Time the real method without changing its return value or exception behavior.
            original = getattr(cls, method)

            # 定义异步函数 observed，封装此处处理步骤
            @wraps(original)
            async def observed(*positional, **keywords):
                # type: (*Any, **Any) -> Any
                # Record elapsed wall time even when the underlying production operation fails.
                started = time.perf_counter()
                # 依据 method 区分处理路径，保证 observed 只执行适用分支
                if method == "persist_attempt_evidence":
                    # 保存 request 的阶段状态，供 observed 后续判断与输出复用
                    request = positional[1] if len(positional) > 1 else keywords["request"]
                    # 调用 completion_timing.begin 完成 observed 此阶段的边界操作
                    completion_timing.begin(request.request_id, request.identity.client_idempotency_key, started)
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 异步调用完成后保留 result，供 observed 后续步骤使用
                    result = await original(*positional, **keywords)
                    # 依据 method 区分处理路径，保证 observed 只执行适用分支
                    if method == "settle_supply":
                        # 保存 attempt 的阶段状态，供 observed 后续判断与输出复用
                        attempt = positional[1] if len(positional) > 1 else keywords["attempt"]
                        # 调用 completion_timing.complete 完成 observed 此阶段的边界操作
                        completion_timing.complete(attempt.request_id, time.perf_counter())
                    # 将 result 交还调用方，作为 observed 的处理结果
                    return result
                # 无论前面成功或失败，均执行此处的最终收尾
                finally:
                    # 经 adapter_stages.setdefault 取得 metric，供 observed 后续步骤使用
                    metric = adapter_stages.setdefault(label, {"count": 0, "seconds": 0.0})
                    # 推进 metric['count'] 的累计状态，让后续判定包含本轮处理结果
                    metric["count"] += 1
                    # 推进 metric['seconds'] 的累计状态，让后续判定包含本轮处理结果
                    metric["seconds"] += time.perf_counter() - started

            # 调用 setattr 完成 instrument 此阶段的边界操作
            setattr(cls, method, observed)

        # 调用 instrument 完成 serve 此阶段的边界操作
        instrument(ProductionHttpUpstream, "dispatch", "upstream.dispatch")
        # 调用 instrument 完成 serve 此阶段的边界操作
        instrument(SqlAlchemyGatewayLifecycle, "admit", "lifecycle.admit")
        # 调用 instrument 完成 serve 此阶段的边界操作
        instrument(SqlAlchemyGatewayLifecycle, "account_usage", "settlement.account_usage")
        # 调用 instrument 完成 serve 此阶段的边界操作
        instrument(SqlAlchemyGatewayLifecycle, "settle_supply", "settlement.supply")
        # 调用 instrument 完成 serve 此阶段的边界操作
        instrument(SqlAlchemyGatewayLifecycle, "persist_attempt_evidence", "settlement.evidence")
        # 为 serve 固定 sql 的成员与顺序，后续处理以此集合为边界
        sql = {"count": 0, "seconds": 0.0}
        # 为 serve 固定 sql_shapes 的成员与顺序，后续处理以此集合为边界
        sql_shapes: dict[str, Any] = {}

        # 定义函数 before，接收 conn, cursor, statement, parameters, context, executem…
        @event.listens_for(Engine, "before_cursor_execute")
        def before(conn, cursor, statement, parameters, context, executemany):
            # type: (Any, Any, str, Any, Any, bool) -> None
            # Start SQL timing without retaining statement parameters.
            context._benchmark_started = time.perf_counter()

        # 定义函数 after，接收 conn, cursor, statement, parameters, context, executem…
        @event.listens_for(Engine, "after_cursor_execute")
        def after(conn, cursor, statement, parameters, context, executemany):
            # type: (Any, Any, str, Any, Any, bool) -> None
            # Count executed statements; optional diagnostic shapes contain no parameter values.
            sql["count"] += 1
            # 推进 sql['seconds'] 的累计状态，让后续判定包含本轮处理结果
            sql["seconds"] += time.perf_counter() - context._benchmark_started
            # 依据 statement.upper 区分处理路径，保证 after 只执行适用分支
            if "FOR UPDATE" in statement.upper() or "LOCK IN SHARE MODE" in statement.upper():
                # 通过 locking_sql.add 维护 after 的阶段集合，使后续成员处理基于最新状态
                locking_sql.add((time.perf_counter() - context._benchmark_started) * 1000)
            # 依据 args.sql_profile 区分处理路径，保证 after 只执行适用分支
            if args.sql_profile:
                # 经 Constant.join 取得 shape，供 after 后续步骤使用
                shape = " ".join(statement.split())
                # 经 hashlib.sha256(…).hexdigest 取得 digest，供 after 后续步骤使用
                digest = hashlib.sha256(shape.encode()).hexdigest()
                # 经 sql_shapes.setdefault 取得 entry，供 after 后续步骤使用
                entry = sql_shapes.setdefault(digest, {"sql": shape, "count": 0})
                # 推进 entry['count'] 的累计状态，让后续判定包含本轮处理结果
                entry["count"] += 1

        # 为 serve 固定 consumer_stats 的成员与顺序，后续处理以此集合为边界
        consumer_stats: dict[str, Any] = {}
        # 为 serve 固定 runners 的成员与顺序，后续处理以此集合为边界
        runners = {"request-audit": request_audit.run_request_audit_pass}

        # 复用共享边界 app.domains.accounting，避免在本模块复制其规则
        from app.domains.accounting import gateway_workers
        # 经 getattr 取得 settlement_runner，供 serve 后续步骤使用
        settlement_runner = getattr(gateway_workers, "run_gateway_settlement_pass", None)
        # 依据 settlement_runner 区分处理路径，保证 serve 只执行适用分支
        if settlement_runner is not None:
            # 保存 runners['gateway-settlement'] 的阶段状态，供 serve 后续判断与输出复用
            runners["gateway-settlement"] = settlement_runner
        # 用 args.async_settlement 守住此处前置约束，不满足合法路径时立即拒绝继续
        elif args.async_settlement:
            # 终止 serve 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("selected snapshot has no asynchronous settlement consumer")

        # 定义异步函数 lifespan，接收 app
        @asynccontextmanager
        async def lifespan(app):
            # Both source snapshots own the same production producer lifespan.
            # Consumer loops are an explicit controlled benchmark mode, not a
            # substitute for independently deployed service/poller processes.
            async with upstream_http_lifespan(), content_safety_http_lifespan(), vault_http_lifespan(), request_audit.audit_delivery():
                # 经 asyncio.Event 取得 stop，供 lifespan 后续步骤使用
                stop = asyncio.Event()
                # 为 lifespan 固定 tasks 的成员与顺序，后续处理以此集合为边界
                tasks = []
                # 定义异步函数 sample_service，封装此处处理步骤
                async def sample_service():

                    # 复用共享边界 app.core，避免在本模块复制其规则
                    from app.core import database
                    # 按此处筛选与映射规则准备 pools，限定后续处理的数据范围
                    pools = {name: getattr(database, name, None) for name in
                             ("engine", "request_audit_engine", "licensing_engine")}
                    # 逐轮处理 stop.is_set，使 sample_service 按声明的范围推进
                    while not stop.is_set():
                        # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                        started = time.perf_counter()
                        # 等待 asyncio.sleep 完成 sample_service 此阶段的边界操作
                        await asyncio.sleep(0.05)
                        # 通过 loop_lag.add 维护 sample_service 的阶段集合，使后续成员处理基于最新状态
                        loop_lag.add(max(0, time.perf_counter() - started - 0.05) * 1000)
                        # 逐轮处理 pools.items，使 sample_service 按声明的范围推进
                        for name, engine in pools.items():
                            # 依据 engine 区分处理路径，保证 sample_service 只执行适用分支
                            if engine is None:
                                # 跳过本轮剩余步骤，继续处理下一个循环成员
                                continue
                            # 经 engine.sync_engine.pool.checkedout 取得 value，供 sample_service 后续步骤使用
                            value = engine.sync_engine.pool.checkedout()
                            # 经 pool_samples.setdefault 取得 state，供 sample_service 后续步骤使用
                            state = pool_samples.setdefault(name, {"samples": 0, "checkedout_sum": 0,
                                                                  "checkedout_peak": 0, "checkedout_current": 0})
                            # 推进 state['samples'] 的累计状态，让后续判定包含本轮处理结果
                            state["samples"] += 1
                            # 推进 state['checkedout_sum'] 的累计状态，让后续判定包含本轮处理结果
                            state["checkedout_sum"] += value
                            # 经 max 取得 state['checkedout_peak']，供 sample_service 后续步骤使用
                            state["checkedout_peak"] = max(state["checkedout_peak"], value)
                            # 保存 state['checkedout_current'] 的阶段状态，供 sample_service 后续判断与输出复用
                            state["checkedout_current"] = value
                # 通过 tasks.append 维护 lifespan 的阶段集合，使后续成员处理基于最新状态
                tasks.append(asyncio.create_task(sample_service(), name="benchmark-service-sampling"))
                # 依据 args.with_consumers 区分处理路径，保证 lifespan 只执行适用分支
                if args.with_consumers:
                    # 逐轮处理 runners.items，使 lifespan 按声明的范围推进
                    for name, runner in runners.items():
                        # 为 lifespan 固定 stats, consumer_stats[name] 的成员与顺序，后续处理以此集合为边界
                        stats = consumer_stats[name] = {"passes": 0, "totals": {}, "error": None}
                        # 通过 tasks.append 维护 lifespan 的阶段集合，使后续成员处理基于最新状态
                        tasks.append(asyncio.create_task(consumer_loop(
                            runner, stop, stats, interval=args.consumer_interval, timeout=args.consumer_timeout
                        ), name="benchmark-" + name))
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 向调用方逐项交付 空值
                    yield
                # 无论前面成功或失败，均执行此处的最终收尾
                finally:
                    # 调用 stop.set 完成 lifespan 此阶段的边界操作
                    stop.set()
                    # 逐轮处理 tasks，使 lifespan 按声明的范围推进
                    for task in tasks:
                        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                        try:
                            # 等待 asyncio.wait_for 完成 lifespan 此阶段的边界操作
                            await asyncio.wait_for(task, timeout=args.consumer_timeout)
                        # 捕获此处列出的异常，按该分支的规则处理失败
                        except TimeoutError:
                            # 调用 task.cancel 完成 lifespan 此阶段的边界操作
                            task.cancel()
                            # 把资源使用限定在 suppress(asyncio.CancelledError) 内，退出时交还上下文管理器收尾
                            with suppress(asyncio.CancelledError):
                                # 求值 await task
                                await task

        # 经 create_app 取得 app，供 serve 后续步骤使用
        app = create_app(lifespan_func=lifespan)
        # 为 serve 固定 sent 的成员与顺序，后续处理以此集合为边界
        sent = {"body_bytes": 0, "body_messages": 0}
        # 调用 app.add_middleware 完成 serve 此阶段的边界操作
        app.add_middleware(SentBodyCounter, counts=sent)

        # 定义异步函数 snapshot，接收 prefix
        @app.get("/__benchmark__/snapshot")
        async def snapshot(prefix: str = ""):
            # type: (...) -> dict[str, Any]
            # Read request-scoped durable facts and resource counters for independent reconciliation.
            result: dict[str, Any] = {
                "sent": dict(sent),
                "sql": dict(sql),
                "cpu_seconds": time.process_time(),
                "rss_peak_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
                "performance": performance.snapshot(),
                "sql_shapes": {key: dict(value) for key, value in sql_shapes.items()},
                "adapter_stages": {key: dict(value) for key, value in adapter_stages.items()},
                "loop_lag_buckets": list(loop_lag.buckets),
                "locking_sql_buckets": list(locking_sql.buckets),
                "pool_samples": {key: dict(value) for key, value in pool_samples.items()},
            }
            # 按此处筛选与映射规则准备 result['consumers']，限定后续处理的数据范围
            result["consumers"] = {
                name: {**values, "totals": dict(values["totals"])} for name, values in consumer_stats.items()
            }
            # 经 list 取得 spool_files，供 snapshot 后续步骤使用
            spool_files = list(Path(settings.REQUEST_AUDIT_SPOOL_DIRECTORY).glob("*.json"))
            # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
            async with async_session() as db:
                # 为 snapshot 固定 result['backlog'] 的成员与顺序，后续处理以此集合为边界
                result["backlog"] = {
                    "settlement_pending": int(await db.scalar(text(
                        "SELECT COUNT(*) FROM gateway_requests WHERE status='accounting_pending'"
                    )) or 0),
                    "audit_pending": int(await db.scalar(text(
                        "SELECT COUNT(*) FROM request_audit_events WHERE projected_at IS NULL"
                    )) or 0),
                    "audit_source_events": int(await db.scalar(text("SELECT COUNT(*) FROM request_audit_events")) or 0),
                    "audit_oldest_pending_seconds": int(await db.scalar(text(
                        "SELECT COALESCE(MAX(TIMESTAMPDIFF(SECOND,created_at,UTC_TIMESTAMP())),0) "
                        "FROM request_audit_events WHERE projected_at IS NULL"
                    )) or 0),
                    "audit_spool_files": len(spool_files),
                }
            # 依据 hasattr、settings 区分处理路径，保证 snapshot 只执行适用分支
            if hasattr(settings, "GATEWAY_ASYNC_SETTLEMENT_ENABLED"):

                # 复用共享边界 app.domains.integrations.request_audit_monitor，避免在本模块复制其规则
                from app.domains.integrations.request_audit_monitor import audit_health_snapshot
                # 经 audit_health_snapshot 取得 result['audit_delivery_health']，供 snapshot 后续步骤使用
                result["audit_delivery_health"] = audit_health_snapshot(include_spool=False)
            # 依据 prefix 区分处理路径，保证 snapshot 只执行适用分支
            if prefix:
                # 核对 all、len、prefix、c 满足 snapshot 的预期契约
                assert len(prefix) == 32 and all(c in "0123456789abcdef" for c in prefix)
                # 经 completion_timing.snapshot 取得 result['settlement_completion']，供 snapshot 后续步骤使用
                result["settlement_completion"] = completion_timing.snapshot(prefix)
                # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
                async with async_session() as db:
                    # 在当前会话执行查询并保留 facts，由后续步骤按返回形状提取结果
                    facts = await db.execute(
                        text("""SELECT g.status, COUNT(DISTINCT g.request_id) requests,
                        COUNT(u.id) usage_count, COALESCE(SUM(u.input_tokens),0) input_tokens,
                        COALESCE(SUM(u.output_tokens),0) output_tokens, COALESCE(SUM(u.quota_eq_amount),0) amount
                        FROM gateway_requests g LEFT JOIN usage_records u ON u.request_id=g.request_id AND u.accounting_kind='usage'
                        WHERE g.client_idempotency_key LIKE :prefix GROUP BY g.status"""),
                        {"prefix": prefix + "%"},
                    )
                    # 按此处筛选与映射规则准备 result['facts']，限定后续处理的数据范围
                    result["facts"] = [{**dict(row._mapping), "amount": str(row.amount)} for row in facts]
                    # 按此处筛选与映射规则准备 result['attempts']，限定后续处理的数据范围
                    result["attempts"] = [
                        dict(row._mapping)
                        for row in await db.execute(
                            text(
                                """SELECT r.status,COUNT(*) count FROM provider_attempts r JOIN gateway_requests g ON g.request_id=r.request_id WHERE g.client_idempotency_key LIKE :prefix GROUP BY r.status"""
                            ),
                            {"prefix": prefix + "%"},
                        )
                    ]
                    # 经 Await.one 取得 ledger，供 snapshot 后续步骤使用
                    ledger = (
                        await db.execute(
                            text(
                                """SELECT COUNT(*) count,COALESCE(SUM(r.quota_eq_amount),0) amount FROM quota_transactions r JOIN gateway_requests g ON g.request_id=r.request_id WHERE g.client_idempotency_key LIKE :prefix AND r.transaction_type='usage_settlement'"""
                            ),
                            {"prefix": prefix + "%"},
                        )
                    ).one()
                    # 为 snapshot 固定 result['settlements'] 的成员与顺序，后续处理以此集合为边界
                    result["settlements"] = {
                        "count": ledger._mapping["count"],
                        "amount": str(ledger._mapping["amount"]),
                    }
                    # 按此处筛选与映射规则准备 result['audit_projection']，限定后续处理的数据范围
                    result["audit_projection"] = [
                        dict(row._mapping)
                        for row in await db.execute(text(
                            "SELECT a.status,COUNT(*) count FROM request_audit_entries a "
                            "JOIN gateway_requests g ON g.request_id=a.request_id "
                            "WHERE g.client_idempotency_key LIKE :prefix GROUP BY a.status"
                        ), {"prefix": prefix + "%"})
                    ]
                    # 为 snapshot 固定 result['liabilities'] 的成员与顺序，后续处理以此集合为边界
                    result["liabilities"] = {}
                    # 逐轮处理 此处限定的输入，使 snapshot 按声明的范围推进
                    for table, condition in [
                        ("quota_reservations", "r.remaining_reserved_quota_eq<>0"),
                        ("provider_usage_cap_reservations", "r.status='reserved'"),
                        ("account_leases", "r.released_at IS NULL"),
                    ]:
                        # 异步调用完成后保留 value，供 snapshot 后续步骤使用
                        value = await db.scalar(
                            text(f"""SELECT COUNT(*) FROM {table} r JOIN gateway_requests g ON g.request_id=r.request_id
                            WHERE g.client_idempotency_key LIKE :prefix AND {condition}"""),
                            {"prefix": prefix + "%"},
                        )
                        # 保存 result['liabilities'][table] 的阶段状态，供 snapshot 后续判断与输出复用
                        result["liabilities"][table] = value
            # 将 result 交还调用方，作为 snapshot 的处理结果
            return result

        # 经 Path 取得 ready，供 serve 后续步骤使用
        ready = Path(args.ready)
        # 通过 ready.write_text 交付 serve 的输出，使调用方或后续步骤取得结果
        ready.write_text(
            json.dumps(
                {
                    "keys": keys,
                    "schema": schema,
                    "source_hash": source_hash(root),
                    "fixture_hash": hashlib.sha256(Path(args.fixture).read_bytes()).hexdigest(),
                    "benchmark_driver_hash": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    "benchmark_metrics_hash": hashlib.sha256(_metrics_path.read_bytes()).hexdigest(),
                    "python_version": sys.version.split()[0],
                    "isolated_endpoints": {"host": "127.0.0.1", "mysql_port": args.mysql_port,
                        "redis_port": args.redis_port, "gateway_port": args.port, "upstream_port": args.upstream_port},
                    "cpu_quota": Path("/sys/fs/cgroup/cpu.max").read_text().strip(),
                    "memory_limit_bytes": int(Path("/sys/fs/cgroup/memory.max").read_text().strip()),
                    "pid": os.getpid(),
                    "audit_delivery_lifespan": True,
                    "consumers_available": list(runners),
                    "consumers_enabled": args.with_consumers,
                    "async_settlement": args.async_settlement,
                    "expected_quota_eq_per_request": str(
                        getattr(fixture, "EXPECTED_QUOTA_EQ_PER_REQUEST", "0.0000112")
                    ),
                }
            )
        )
        # 调用 ready.chmod 完成 serve 此阶段的边界操作
        ready.chmod(0o600)

        # 定义函数 completed_shutdown_signal，接收 _signum, _frame
        def completed_shutdown_signal(_signum: int, _frame: Any) -> None:
            # Uvicorn replays SIGTERM after graceful shutdown; let the owned schema context unwind.
            return None

        # 经 signal.signal 取得 previous_handler，供 serve 后续步骤使用
        previous_handler = signal.signal(signal.SIGTERM, completed_shutdown_signal)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 uvicorn.Server(…).serve 完成 serve 此阶段的边界操作
            await uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="warning")).serve()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Restore caller signal behavior even when server startup or shutdown raises.
            signal.signal(signal.SIGTERM, previous_handler)


# 定义函数 process_sample，接收 pid
def process_sample(pid):
    # type: (int) -> dict[str, float | int] | None
    # Sample the named local process without exposing its command line or environment.
    try:
        # 经 Path(…).read_text(…).split(…)[索引].split 取得 raw，供 process_sample 后续步骤使用
        raw = Path(f"/proc/{pid}/stat").read_text().split(") ", 1)[1].split()
        # 经 Path(…).read_text(…).splitlines 取得 status，供 process_sample 后续步骤使用
        status = Path(f"/proc/{pid}/status").read_text().splitlines()
        # 经 next 取得 rss，供 process_sample 后续步骤使用
        rss = next(int(line.split()[1]) * 1024 for line in status if line.startswith("VmRSS:"))
        # 将 rss、os.sysconf、int、raw 交还调用方，作为 process_sample 的处理结果
        return {"cpu_seconds": (int(raw[11]) + int(raw[12])) / os.sysconf("SC_CLK_TCK"), "rss_bytes": rss}
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, StopIteration):
        # 将 此分支约定的值 交还调用方，作为 process_sample 的处理结果
        return None


# 定义异步函数 run，接收 args
async def run(args):

    # type: (argparse.Namespace) -> None
    # Drive a bounded closed-loop cohort and reconcile accepted financial effects.
    import httpx

    # 经 Path(…).resolve 取得 output，供 run 后续步骤使用
    output = Path(args.output).resolve()
    # 调用 output.parent.mkdir 完成 run 此阶段的边界操作
    output.parent.mkdir(parents=True, exist_ok=True)
    # 用 output.exists 守住此处前置约束，不满足合法路径时立即拒绝继续
    if output.exists():
        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("refuse to overwrite benchmark evidence")
    # 经 output.with_suffix 取得 ready，供 run 后续步骤使用
    ready = output.with_suffix(".private.json")
    # 经 output.with_suffix 取得 log，供 run 后续步骤使用
    log = output.with_suffix(".server.log")
    # 经 dict 取得 env，供 run 后续步骤使用
    env = dict(os.environ)
    # 通过 env.update 维护 run 的阶段集合，使后续成员处理基于最新状态
    env.update(
        SECRET_KEY=secrets.token_urlsafe(48),
        JWT_SECRET_KEY=secrets.token_urlsafe(48),
        JWT_REFRESH_SECRET_KEY=secrets.token_urlsafe(48),
        ACCESS_KEY_PEPPERS_JSON=json.dumps({"test": "dGVzdC1vbmx5LWNvbGxlY3Rpb24tcGVwcGVyLWtleS0zMg=="}),
        ACCESS_KEY_ACTIVE_PEPPER_ID="test",
    )
    # 为 run 固定 command 的成员与顺序，后续处理以此集合为边界
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "serve",
        "--source-root",
        args.source_root,
        "--fixture",
        args.fixture,
        "--size",
        str(args.size),
        "--keys",
        str(args.keys),
        "--samples",
        str(args.samples),
        "--warmup",
        str(args.warmup),
        "--redis-db",
        str(args.redis_db),
        "--port",
        str(args.port),
        "--mysql-port", str(args.mysql_port),
        "--redis-port", str(args.redis_port),
        "--upstream-port", str(args.upstream_port),
        "--ready",
        str(ready),
    ]
    # 依据 args.sql_profile 区分处理路径，保证 run 只执行适用分支
    if args.sql_profile:
        # 通过 command.append 维护 run 的阶段集合，使后续成员处理基于最新状态
        command.append("--sql-profile")
    # 依据 args.with_consumers 区分处理路径，保证 run 只执行适用分支
    if args.with_consumers:
        # 通过 command.append 维护 run 的阶段集合，使后续成员处理基于最新状态
        command.append("--with-consumers")
    # 依据 args.async_settlement 区分处理路径，保证 run 只执行适用分支
    if args.async_settlement:
        # 通过 command.append 维护 run 的阶段集合，使后续成员处理基于最新状态
        command.append("--async-settlement")
    # 通过 command.extend 维护 run 的阶段集合，使后续成员处理基于最新状态
    command.extend(["--consumer-interval", str(args.consumer_interval), "--consumer-timeout", str(args.consumer_timeout)])
    # 用 ready.exists 守住此处前置约束，不满足合法路径时立即拒绝继续
    if ready.exists():
        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("refuse existing private readiness artifact")

    # 依赖 redis 的正式接口处理共享缓存与跨进程状态
    from redis.asyncio import Redis

    # 经 Redis 取得 redis，供 run 后续步骤使用
    redis = Redis(host="127.0.0.1", port=args.redis_port, db=args.redis_db)
    # 经 uuid4(…).hex.encode 取得 ownership，供 run 后续步骤使用
    ownership = uuid4().hex.encode()
    # 依据 redis.dbsize 区分处理路径，保证 run 只执行适用分支
    if await redis.dbsize() != 0:
        # 完成 redis.aclose 的资源收尾，避免 run 结束后继续占用该资源
        await redis.aclose()
        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("isolated benchmark Redis DB must be empty; refuses existing data")
    # 等待 redis.set 完成 run 此阶段的边界操作
    await redis.set("benchmark-exclusive-owner", ownership)
    # 把资源使用限定在 log.open('w') 内，退出时交还上下文管理器收尾
    with log.open("w") as stream:
        # 经 subprocess.Popen 取得 process，供 run 后续步骤使用
        process = subprocess.Popen(command, env=env, stdout=stream, stderr=subprocess.STDOUT)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 httpx.AsyncClient(base_url=f'http://127.0.0.1:{ar… 内，退出时交还上下文管理器收尾
            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{args.port}",
                timeout=120,
                limits=httpx.Limits(
                    max_connections=max(40, args.concurrency), max_keepalive_connections=max(40, args.concurrency)
                ),
            ) as client:
                # 逐轮处理 range，使 run 按声明的范围推进
                for _ in range(600):
                    # 用 process.poll 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if process.poll() is not None:
                        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                        raise RuntimeError(f"gateway exited; see {log}")
                    # 依据 ready.exists 区分处理路径，保证 run 只执行适用分支
                    if ready.exists():
                        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                        try:
                            # 依据 Await.status_code、client.get 区分处理路径，保证 run 只执行适用分支
                            if (await client.get("/__benchmark__/snapshot")).status_code == 200:
                                # 结束当前循环，继续执行循环后的步骤
                                break
                        # 捕获此处列出的异常，按该分支的规则处理失败
                        except httpx.TransportError:
                            # 此分支无需额外操作，保留合法的空语句体
                            pass
                    # 等待 asyncio.sleep 完成 run 此阶段的边界操作
                    await asyncio.sleep(0.1)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                    raise TimeoutError("gateway readiness")
                # 恢复 meta 的结构化输入，后续逻辑只处理解析后的数据形状
                meta = json.loads(ready.read_text())
                # 经 meta.pop 取得 keys，供 run 后续步骤使用
                keys = meta.pop("keys")

                # 经 request_body 取得 body，供 run 后续步骤使用
                body = request_body(stream=args.stream, input_bytes=args.input_bytes)
                # 经 json.dumps(…).encode 取得 encoded_body，供 run 后续步骤使用
                encoded_body = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
                # 为 run 固定 input_evidence 的成员与顺序，后续处理以此集合为边界
                input_evidence = {"content_bytes": args.input_bytes, "request_body_bytes": len(encoded_body),
                                  "request_body_sha256": hashlib.sha256(encoded_body).hexdigest()}
                # 按此处筛选与映射规则准备 client_metrics，限定后续处理的数据范围
                client_metrics = {name: metrics.Histogram() for name in ("read_gap", "content_gap", "tail")}

                # 定义异步函数 request，接收 index, prefix
                async def request(index, prefix):
                    # type: (int, str) -> dict[str, Any]
                    # Validate response content and usage rather than treating HTTP status alone as success.
                    begin = time.perf_counter()
                    # 为 request 固定 row 的成员与顺序，后续处理以此集合为边界
                    row: dict[str, Any] = {"index": index, "success": False}
                    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                    try:
                        # 把资源使用限定在 client.stream('POST', '/v1/chat/completions', con… 内，退出时交还上下文管理器收尾
                        async with client.stream(
                            "POST",
                            "/v1/chat/completions",
                            content=encoded_body,
                            headers={
                                "Content-Type": "application/json",
                                "Authorization": "Bearer " + keys[index % len(keys)],
                                "Idempotency-Key": f"{prefix}-{index}",
                            },
                        ) as response:
                            # 保存 row['status'] 的阶段状态，供 request 后续判断与输出复用
                            row["status"] = response.status_code
                            # 保存 row['headers_ms'] 的阶段状态，供 request 后续判断与输出复用
                            row["headers_ms"] = (time.perf_counter() - begin) * 1000
                            # 经 bytearray 取得 data，供 request 后续步骤使用
                            data = bytearray()
                            # 经 StreamObservation 取得 observation，供 request 后续步骤使用
                            observation = StreamObservation(chunks=args.chunks, chunk_bytes=args.chunk_bytes)
                            # 经 metrics.ClientTiming 取得 timing，供 request 后续步骤使用
                            timing = metrics.ClientTiming()
                            # 通过 row.update 维护 request 的阶段集合，使后续成员处理基于最新状态
                            row.update(received_bytes=0, read_count=0, read_delay_seconds=0.0)
                            # 经 hashlib.sha256 取得 response_hash，供 request 后续步骤使用
                            response_hash = hashlib.sha256()
                            # Fixed decoded byte reads make slow-client pacing independent
                            # of TCP coalescing. Normal reads preserve the previous behavior.
                            async for chunk in paced_chunks(response, read_delay_ms=args.read_delay_ms,
                                                           chunk_bytes=args.client_read_chunk_bytes, stats=row):
                                # 为 received_at 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                                received_at = time.perf_counter()
                                # 保存 previous_frames 的阶段状态，供 request 后续判断与输出复用
                                previous_frames = observation.content_frames
                                # 推进 row['received_bytes'] 的累计状态，让后续判定包含本轮处理结果
                                row["received_bytes"] += len(chunk)
                                # 用 row 守住此处前置约束，不满足合法路径时立即拒绝继续
                                if row["received_bytes"] > 20 * 1024 * 1024:
                                    # 终止 request 此条失败路径，将异常交给调用方决定后续处理
                                    raise ValueError("benchmark total response exceeds bound")
                                # 推进 row['read_count'] 的累计状态，让后续判定包含本轮处理结果
                                row["read_count"] += 1
                                # 通过 response_hash.update 维护 request 的阶段集合，使后续成员处理基于最新状态
                                response_hash.update(chunk)
                                # 依据 args.stream、response.status_code 区分处理路径，保证 request 只执行适用分支
                                if args.stream and response.status_code == 200:
                                    # 依据 observation.feed、chunk 区分处理路径，保证 request 只执行适用分支
                                    if observation.feed(chunk):
                                        # 通过 row.setdefault 维护 request 的阶段集合，使后续成员处理基于最新状态
                                        row.setdefault("content_ttft_ms", (time.perf_counter() - begin) * 1000)
                                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                                else:
                                    # 用 len、data、chunk 守住此处前置约束，不满足合法路径时立即拒绝继续
                                    if len(data) + len(chunk) > 2 * 1024 * 1024:
                                        # 终止 request 此条失败路径，将异常交给调用方决定后续处理
                                        raise ValueError("benchmark nonstream body exceeds bound")
                                    # 通过 data.extend 维护 request 的阶段集合，使后续成员处理基于最新状态
                                    data.extend(chunk)
                                # 调用 timing.read 完成 request 此阶段的边界操作
                                timing.read(received_at, observation.content_frames - previous_frames)
                            # 通过 row.update 维护 request 的阶段集合，使后续成员处理基于最新状态
                            row.update(timing.finish(time.perf_counter()))
                            # 调用 client_metrics[索引].merge 完成 request 此阶段的边界操作
                            client_metrics["read_gap"].merge(timing.read_gaps)
                            # 调用 client_metrics[索引].merge 完成 request 此阶段的边界操作
                            client_metrics["content_gap"].merge(timing.content_gaps)
                            # 依据 row 区分处理路径，保证 request 只执行适用分支
                            if row["last_content_to_http_eof_ms"] is not None:
                                # 通过 client_metrics[索引].add 维护 request 的阶段集合，使后续成员处理基于最新状态
                                client_metrics["tail"].add(row["last_content_to_http_eof_ms"])
                            # 经 response_hash.hexdigest 取得 row['response_body_sha256']，供 request 后续步骤使用
                            row["response_body_sha256"] = response_hash.hexdigest()
                            # 保存 expected_usage 的阶段状态，供 request 后续判断与输出复用
                            expected_usage = USAGE
                            # 依据 response.status_code 区分处理路径，保证 request 只执行适用分支
                            if response.status_code == 200:
                                # 依据 args.stream 区分处理路径，保证 request 只执行适用分支
                                if args.stream:
                                    # 保存 row['content_frames'] 的阶段状态，供 request 后续判断与输出复用
                                    row["content_frames"] = observation.content_frames
                                    # 保存 row['content_bytes'] 的阶段状态，供 request 后续判断与输出复用
                                    row["content_bytes"] = observation.content_bytes
                                    # 保存 row['success'] 的阶段状态，供 request 后续判断与输出复用
                                    row["success"] = observation.complete() and "content_ttft_ms" in row
                                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                                else:
                                    # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
                                    payload = json.loads(data)
                                    # 经 payload.get 取得 usage，供 request 后续步骤使用
                                    usage = payload.get("usage", {})
                                    # 保存 row['success'] 的阶段状态，供 request 后续判断与输出复用
                                    row["success"] = (
                                        usage == expected_usage
                                        and any(
                                            c.get("message", {}).get("content") and c.get("finish_reason") == "stop"
                                            for c in payload.get("choices", [])
                                        )
                                        and not payload.get("error")
                                    )
                                    # 依据 row 区分处理路径，保证 request 只执行适用分支
                                    if row["success"]:
                                        # 保存 row['content_ttft_ms'] 的阶段状态，供 request 后续判断与输出复用
                                        row["content_ttft_ms"] = (time.perf_counter() - begin) * 1000
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else:
                                # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
                                payload = json.loads(data)
                                # 经 payload.get 取得 error，供 request 后续步骤使用
                                error = payload.get("error", payload.get("data", {}))
                                # 保存 row['error_code'] 的阶段状态，供 request 后续判断与输出复用
                                row["error_code"] = (
                                    error.get("code", error.get("error_code", "http_error"))
                                    if isinstance(error, dict)
                                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                                    else "http_error"
                                )
                    # 捕获此处列出的异常，按该分支的规则处理失败
                    except Exception as error:
                        # 保存 row['error_code'] 的阶段状态，供 request 后续判断与输出复用
                        row["error_code"] = type(error).__name__
                    # 保存 row['elapsed_ms'] 的阶段状态，供 request 后续判断与输出复用
                    row["elapsed_ms"] = (time.perf_counter() - begin) * 1000
                    # 将 row 交还调用方，作为 request 的处理结果
                    return row

                # 按此处筛选与映射规则准备 warm，限定后续处理的数据范围
                warm = [await request(i, uuid4().hex) for i in range(args.warmup)]
                # 依据 all、row、warm 区分处理路径，保证 run 只执行适用分支
                if not all(row["success"] for row in warm):
                    # 通过 output.write_text 交付 run 的输出，使调用方或后续步骤取得结果
                    output.write_text(json.dumps({"warmup_failure": warm, "meta": meta}, indent=2))
                    # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                    raise RuntimeError("benchmark warmup failed; evidence retained")
                # 按此处筛选与映射规则准备 client_metrics，限定后续处理的数据范围
                client_metrics = {name: metrics.Histogram() for name in ("read_gap", "content_gap", "tail")}

                # 定义异步函数 fetch_snapshot，接收 prefix
                async def fetch_snapshot(prefix=""):
                    # 异步调用完成后保留 response，供 fetch_snapshot 后续步骤使用
                    response = await client.get("/__benchmark__/snapshot", params={"prefix": prefix})
                    # 调用 response.raise_for_status 完成 fetch_snapshot 此阶段的边界操作
                    response.raise_for_status()
                    # 将 response.json 交还调用方，作为 fetch_snapshot 的处理结果
                    return response.json()

                # 依据 args.with_consumers 区分处理路径，保证 run 只执行适用分支
                if args.with_consumers:
                    # 异步调用完成后保留 warm_drain，供 run 后续步骤使用
                    warm_drain = await drain_backlog(fetch_snapshot, timeout=args.drain_timeout, interval=args.consumer_interval)
                    # 依据 warm_drain 区分处理路径，保证 run 只执行适用分支
                    if not warm_drain["drained"]:
                        # 通过 output.write_text 交付 run 的输出，使调用方或后续步骤取得结果
                        output.write_text(json.dumps({"warmup": warm, "warmup_drain": warm_drain, "meta": meta}, indent=2))
                        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                        raise RuntimeError("benchmark warmup backlog did not drain; evidence retained")
                # 异步调用完成后保留 start，供 run 后续步骤使用
                start = await fetch_snapshot()
                # 经 Await.json 取得 upstream_config，供 run 后续步骤使用
                upstream_config = (await client.get(f"http://127.0.0.1:{args.upstream_port}/__benchmark__/count")).json()
                # 逐轮处理 此处限定的输入，使 run 按声明的范围推进
                for field in ("delay_ms", "chunks", "chunk_bytes"):
                    # 用 upstream_config.get、field、getattr、args 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if upstream_config.get(field) != getattr(args, field):
                        # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                        raise ValueError("controlled upstream configuration mismatch: " + field)
                # 保存 upstream_start 的阶段状态，供 run 后续判断与输出复用
                upstream_start = upstream_config["requests"]
                # 保存 prefix 的阶段状态，供 run 后续判断与输出复用
                prefix = uuid4().hex
                # 经 asyncio.Semaphore 取得 semaphore，供 run 后续步骤使用
                semaphore = asyncio.Semaphore(args.concurrency)

                # 定义异步函数 limited，接收 i
                async def limited(i):
                    # type: (int) -> dict[str, Any]
                    # Limit simultaneous client work; latency starts after this client-side queue.
                    async with semaphore:
                        # 将 request、i、prefix 交还调用方，作为 limited 的处理结果
                        return await request(i, prefix)

                # 为 run 固定 pids 的成员与顺序，后续处理以此集合为边界
                pids = [meta["pid"], *[int(pid) for pid in args.resource_pids.split(",") if pid]]
                # 为 run 固定 resources 的成员与顺序，后续处理以此集合为边界
                resources: dict[int, dict[str, float | int]] = {}

                # 定义异步函数 sample_resources，封装此处处理步骤
                async def sample_resources():
                    # type: () -> None
                    # Sample only during the measured interval and cancel before owned cleanup.
                    while True:
                        # 逐轮处理 pids，使 sample_resources 按声明的范围推进
                        for pid in pids:
                            # 经 process_sample 取得 sample，供 sample_resources 后续步骤使用
                            sample = process_sample(pid)
                            # 依据 sample 区分处理路径，保证 sample_resources 只执行适用分支
                            if sample:
                                # 经 resources.setdefault 取得 state，供 sample_resources 后续步骤使用
                                state = resources.setdefault(pid, {
                                    "first_cpu_seconds": sample["cpu_seconds"],
                                    "last_cpu_seconds": sample["cpu_seconds"],
                                    "rss_peak_bytes": 0, "samples": 0,
                                })
                                # 保存 state['last_cpu_seconds'] 的阶段状态，供 sample_resources 后续判断与输出复用
                                state["last_cpu_seconds"] = sample["cpu_seconds"]
                                # 经 max 取得 state['rss_peak_bytes']，供 sample_resources 后续步骤使用
                                state["rss_peak_bytes"] = max(state["rss_peak_bytes"], sample["rss_bytes"])
                                # 推进 state['samples'] 的累计状态，让后续判定包含本轮处理结果
                                state["samples"] += 1
                        # 等待 asyncio.sleep 完成 sample_resources 此阶段的边界操作
                        await asyncio.sleep(0.1)

                # 经 asyncio.create_task 取得 sampler，供 run 后续步骤使用
                sampler = asyncio.create_task(sample_resources())
                # 为 begin 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                begin = time.perf_counter()
                # 异步调用完成后保留 rows，供 run 后续步骤使用
                rows = await asyncio.gather(*(limited(i) for i in range(args.samples)))
                # 保存 elapsed 的阶段状态，供 run 后续判断与输出复用
                elapsed = time.perf_counter() - begin
                # 异步调用完成后保留 at_http_end，供 run 后续步骤使用
                at_http_end = await fetch_snapshot(prefix)
                # 依据 args.with_consumers 区分处理路径，保证 run 只执行适用分支
                if args.with_consumers:
                    # 异步调用完成后保留 drain，供 run 后续步骤使用
                    drain = await drain_backlog(lambda: fetch_snapshot(prefix), timeout=args.drain_timeout, interval=args.consumer_interval, expected_requests=args.samples)
                    # 保存 end 的阶段状态，供 run 后续判断与输出复用
                    end = drain["snapshot"] or at_http_end
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 为 run 固定 drain 的成员与顺序，后续处理以此集合为边界
                    drain = {"drained": False, "reason": "consumers_disabled", "seconds": 0}
                    # 保存 end 的阶段状态，供 run 后续判断与输出复用
                    end = at_http_end
                # 保存 durable_drain_elapsed 的阶段状态，供 run 后续判断与输出复用
                durable_drain_elapsed = time.perf_counter() - begin
                # 调用 sampler.cancel 完成 run 此阶段的边界操作
                sampler.cancel()
                # 把资源使用限定在 suppress(asyncio.CancelledError) 内，退出时交还上下文管理器收尾
                with suppress(asyncio.CancelledError):
                    # 求值 await sampler
                    await sampler
                # 经 Await.json 取得 upstream_end，供 run 后续步骤使用
                upstream_end = (await client.get(f"http://127.0.0.1:{args.upstream_port}/__benchmark__/count")).json()
                # 保存 upstream_calls 的阶段状态，供 run 后续判断与输出复用
                upstream_calls = upstream_end["requests"] - upstream_start
                # 按此处筛选与映射规则准备 successful，限定后续处理的数据范围
                successful = [row for row in rows if row["success"]]
                # 按此处筛选与映射规则准备 latencies，限定后续处理的数据范围
                latencies = [row["elapsed_ms"] for row in successful]
                # 经 end.get 取得 facts，供 run 后续步骤使用
                facts = end.get("facts", [])
                # 保存 expected_amount 的阶段状态，供 run 后续判断与输出复用
                expected_amount = Decimal(meta["expected_quota_eq_per_request"]) * args.samples
                # 保存 durable 的阶段状态，供 run 后续判断与输出复用
                durable = (
                    len(successful) == args.samples > 0
                    and upstream_calls == args.samples
                    and sum(f["requests"] for f in facts) == args.samples
                    and sum(f["usage_count"] for f in facts) == args.samples
                    and sum(f["input_tokens"] for f in facts) == 100 * args.samples
                    and sum(f["output_tokens"] for f in facts) == 10 * args.samples
                    and sum(Decimal(f["amount"]) for f in facts) == expected_amount > 0
                    and all(f["status"] == "accounted" for f in facts)
                    and sum(a["count"] for a in end["attempts"]) == args.samples
                    and all(a["status"] == "succeeded" for a in end["attempts"])
                    and end["settlements"]["count"] == args.samples
                    and Decimal(end["settlements"]["amount"]) == expected_amount
                    and not any(end["liabilities"].values())
                )
                # 保存 audit_reconciled 的阶段状态，供 run 后续判断与输出复用
                audit_reconciled = (
                    sum(item["count"] for item in end.get("audit_projection", [])) == args.samples
                    and all(item["status"] == "completed" for item in end.get("audit_projection", []))
                    and end.get("audit_delivery_health", {}).get("counts", {}).get("gaps", 0) == 0
                )
                # 为 run 固定 result 的成员与顺序，后续处理以此集合为边界
                result = {
                    "meta": meta,
                    "config": {
                        k: getattr(args, k) for k in ("size", "keys", "concurrency", "samples", "warmup", "stream", "with_consumers", "async_settlement", "consumer_interval", "consumer_timeout", "drain_timeout", "chunks", "chunk_bytes", "read_delay_ms", "client_read_chunk_bytes", "input_bytes")
                    },
                    "network": "client TCP -> uvicorn production app -> production HTTP adapter TCP -> controlled upstream",
                    "elapsed_seconds": elapsed,
                    "durable_drain_elapsed_seconds": durable_drain_elapsed,
                    "load_model": "closed-loop fixed concurrency batch; per-request latency starts after semaphore acquisition; batch QPS includes complete wall time",
                    "success": len(successful),
                    "failures": len(rows) - len(successful),
                    "durable_reconciled": durable,
                    "audit_reconciled": audit_reconciled,
                    "background_drained": drain["drained"],
                    "drain": {key: value for key, value in drain.items() if key != "snapshot"},
                    "backlog_at_http_end": at_http_end["backlog"],
                    "backlog_after_drain": end["backlog"],
                    "durable_qps": len(successful) / durable_drain_elapsed,
                    "measurement_valid": durable and (not args.with_consumers or (drain["drained"] and audit_reconciled)),
                    "upstream_calls": upstream_calls,
                    "warmup": warm,
                    "qps": len(successful) / elapsed,
                    "latency_ms": {
                        "p50": percentile(latencies, 0.5),
                        "p95": percentile(latencies, 0.95),
                        "p99": percentile(latencies, 0.99),
                    },
                    "cpu_seconds": end["cpu_seconds"] - start["cpu_seconds"],
                    "rss_peak_bytes": end["rss_peak_bytes"],
                    "sql_count": end["sql"]["count"] - start["sql"]["count"],
                    "sql_seconds": end["sql"]["seconds"] - start["sql"]["seconds"],
                    "before": start,
                    "after": end,
                    "rows": rows,
                }
                # 按此处筛选与映射规则准备 result['upstream_config']，限定后续处理的数据范围
                result["upstream_config"] = {key: value for key, value in upstream_config.items() if key not in {"requests", "sent"}}
                # 保存 result['input'] 的阶段状态，供 run 后续判断与输出复用
                result["input"] = input_evidence
                # 为 run 固定 result['body_transfer'] 的成员与顺序，后续处理以此集合为边界
                result["body_transfer"] = {
                    "upstream_asgi_sent_bytes": upstream_end["sent"]["body_bytes"] - upstream_config["sent"]["body_bytes"],
                    "gateway_asgi_sent_bytes": end["sent"]["body_bytes"] - start["sent"]["body_bytes"],
                    "client_received_bytes": sum(row.get("received_bytes", 0) for row in rows),
                    "client_read_count": sum(row.get("read_count", 0) for row in rows),
                    "client_read_delay_seconds": sum(row.get("read_delay_seconds", 0) for row in rows),
                    "semantics": "ASGI body bytes after successful send; excludes HTTP framing; receipt measured independently",
                }
                # 保存 result['client_rss_peak_bytes'] 的阶段状态，供 run 后续判断与输出复用
                result["client_rss_peak_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
                # 保存 result['client_read_semantics'] 的阶段状态，供 run 后续判断与输出复用
                result["client_read_semantics"] = (
                    "With read_delay_ms>0, fixed decoded client_read_chunk_bytes reads (final read may be shorter), "
                    "then delay after each read; TTFT includes buffering and pacing until first complete content frame. "
                    "Without delay, HTTPX native read boundaries. Server peak RSS is process lifetime including warmup; "
                    "resource_samples_summary covers measured request plus durable drain interval."
                )
                # 为 run 固定 result['fixed_configuration'] 的成员与顺序，后续处理以此集合为边界
                result["fixed_configuration"] = {
                    "workers": 1,
                    "key_quota_eq": 20,
                    "account_concurrency": 64,
                    "user_concurrency": 64,
                    "pool_algorithm": "priority",
                    "provider_cap_mode": "configured",
                    "input_price_per_million": "0.4",
                    "output_price_per_million": "1.6",
                    "currency": "CNY",
                    "supplier_multiplier": "0.2",
                    "quota_conversion": "1",
                    "input_admission_limit": 8,
                    "observation_enabled": True,
                    "sql_shape_profile": args.sql_profile,
                }
                # 经 hashlib.sha256(…).hexdigest 取得 result['input_fingerprint']，供 run 后续步骤使用
                result["input_fingerprint"] = hashlib.sha256(
                    json.dumps(
                        {
                            "config": result["config"],
                            "fixed": result["fixed_configuration"],
                            "upstream": result["upstream_config"],
                            "input": input_evidence,
                        },
                        sort_keys=True,
                    ).encode()
                ).hexdigest()
                # 按此处筛选与映射规则准备 result['resource_samples_summary']，限定后续处理的数据范围
                result["resource_samples_summary"] = {
                    str(pid): {
                        "cpu_seconds": sample["last_cpu_seconds"] - sample["first_cpu_seconds"],
                        "rss_peak_bytes": sample["rss_peak_bytes"],
                        "samples": sample["samples"],
                    }
                    for pid, sample in resources.items()
                }
                # 保存 result['background_boundary'] 的阶段状态，供 run 后续判断与输出复用
                result["background_boundary"] = (
                    "Production audit_delivery lifespan enabled on both snapshots. "
                    + ("Real request-audit and available gateway-settlement runners execute in bounded same-process loops; "
                       "audit/settlement backlogs and financial facts must drain after EOF. " if args.with_consumers else
                       "Consumers disabled explicitly; pending audit facts are reported and audit drain is not verified. ")
                    + "Unrelated workers remain disabled; this is a controlled pipeline test, not four-process deployment validation."
                )
                # 为 run 固定 result['adapter_stages'] 的成员与顺序，后续处理以此集合为边界
                result["adapter_stages"] = {}
                # 逐轮处理 end[索引].items、end，使 run 按声明的范围推进
                for label, values in end["adapter_stages"].items():
                    # 经 start[索引].get 取得 previous，供 run 后续步骤使用
                    previous = start["adapter_stages"].get(label, {})
                    # 保存 count 的阶段状态，供 run 后续判断与输出复用
                    count = values["count"] - previous.get("count", 0)
                    # 保存 seconds 的阶段状态，供 run 后续判断与输出复用
                    seconds = values["seconds"] - previous.get("seconds", 0)
                    # 为 run 固定 result['adapter_stages'][label] 的成员与顺序，后续处理以此集合为边界
                    result["adapter_stages"][label] = {
                        "count": count,
                        "total_ms": seconds * 1000,
                        "mean_ms": seconds * 1000 / count if count else None,
                    }
                # 为 run 固定 result['stages'] 的成员与顺序，后续处理以此集合为边界
                result["stages"] = {}
                # 逐轮处理 end[索引][索引].items、end，使 run 按声明的范围推进
                for stage, value in end["performance"]["histograms"].items():
                    # 经 start[索引][索引].get 取得 previous，供 run 后续步骤使用
                    previous = start["performance"]["histograms"].get(stage, {})
                    # 保存 count 的阶段状态，供 run 后续判断与输出复用
                    count = value["count"] - previous.get("count", 0)
                    # 保存 seconds 的阶段状态，供 run 后续判断与输出复用
                    seconds = value["sum_seconds"] - previous.get("sum_seconds", 0)
                    # 为 run 固定 result['stages'][stage] 的成员与顺序，后续处理以此集合为边界
                    result["stages"][stage] = {
                        "count": count,
                        "total_ms": seconds * 1000,
                        "mean_ms": seconds * 1000 / count if count else None,
                    }
                # 按此处筛选与映射规则准备 result['content_ttft_ms']，限定后续处理的数据范围
                result["content_ttft_ms"] = {
                    name: percentile([r["content_ttft_ms"] for r in successful if "content_ttft_ms" in r], fraction)
                    for name, fraction in [("p50", 0.5), ("p95", 0.95), ("p99", 0.99)]
                }
                # 经 len 取得 result['latency_ms']['count']，供 run 后续步骤使用
                result["latency_ms"]["count"] = len(latencies)
                # 经 sum 取得 result['content_ttft_ms']['count']，供 run 后续步骤使用
                result["content_ttft_ms"]["count"] = sum("content_ttft_ms" in row for row in successful)
                # 为 run 固定 result['bounded_observation'] 的成员与顺序，后续处理以此集合为边界
                result["bounded_observation"] = {
                    **metrics.OBSERVATION_METADATA,
                    "completion_entries_limit": args.samples + args.warmup,
                    "client_read_gap_ms": client_metrics["read_gap"].summary(),
                    "content_frame_gap_ms": client_metrics["content_gap"].summary(),
                    "last_content_to_http_eof_ms": client_metrics["tail"].summary(),
                    "service_loop_lag_ms": metrics.summarize_buckets(
                        [a - b for a, b in zip(end["loop_lag_buckets"], start["loop_lag_buckets"], strict=True)],
                        metrics.BOUNDS_MS),
                    "locking_sql_execution_ms": metrics.summarize_buckets(
                        [a - b for a, b in zip(end["locking_sql_buckets"], start["locking_sql_buckets"], strict=True)],
                        metrics.BOUNDS_MS),
                    "existing_stage_histograms_ms": metrics.histogram_delta(end["performance"], start["performance"]),
                    "settlement_completion_upper_bound": end["settlement_completion"],
                    "pool_occupancy": {},
                }
                # 逐轮处理 end[索引].items、end，使 run 按声明的范围推进
                for name, value in end["pool_samples"].items():
                    # 经 start[索引].get 取得 previous，供 run 后续步骤使用
                    previous = start["pool_samples"].get(name, {})
                    # 保存 count 的阶段状态，供 run 后续判断与输出复用
                    count = value["samples"] - previous.get("samples", 0)
                    # 保存 total 的阶段状态，供 run 后续判断与输出复用
                    total = value["checkedout_sum"] - previous.get("checkedout_sum", 0)
                    # 为 run 固定 result['bounded_observation']['pool_occupancy'][name] 的成员与顺序，后续处理以此集合为边界
                    result["bounded_observation"]["pool_occupancy"][name] = {
                        "sample_count": count, "mean_checkedout": total / count if count else None,
                        "lifetime_sampled_peak_checkedout": value["checkedout_peak"],
                        "end_checkedout": value["checkedout_current"],
                        "semantics": "50ms sample; peak includes warmup and misses subinterval spikes",
                    }
                # 按此处筛选与映射规则准备 completed，限定后续处理的数据范围
                completed = {item["client_key"]: item["upper_bound_ms"]
                             for item in end["settlement_completion"]["rows"]}
                # 逐轮处理 rows，使 run 按声明的范围推进
                for row in rows:
                    # 经 completed.get 取得 row['terminal_to_accounted_upper_bound_ms']，供 run 后续步骤使用
                    row["terminal_to_accounted_upper_bound_ms"] = completed.get(f"{prefix}-{row['index']}")
                # 通过 output.write_text 交付 run 的输出，使调用方或后续步骤取得结果
                output.write_text(json.dumps(result, indent=2))
                # 通过 print 交付 run 的输出，使调用方或后续步骤取得结果
                print(json.dumps({k: v for k, v in result.items() if k not in {"before", "after", "rows"}}))
                # 用 result 守住此处前置约束，不满足合法路径时立即拒绝继续
                if not result["measurement_valid"]:
                    # 终止 run 此条失败路径，将异常交给调用方决定后续处理
                    raise RuntimeError("benchmark reconciliation/drain failed; evidence retained")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 process.send_signal 完成 run 此阶段的边界操作
            process.send_signal(signal.SIGTERM)
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 asyncio.to_thread 完成 run 此阶段的边界操作
                await asyncio.to_thread(process.wait, timeout=30)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except subprocess.TimeoutExpired:
                # 完成 process.kill 的资源收尾，避免 run 结束后继续占用该资源
                process.kill()
                # 等待 asyncio.to_thread 完成 run 此阶段的边界操作
                await asyncio.to_thread(process.wait)
            # 调用 ready.unlink 完成 run 此阶段的边界操作
            ready.unlink(missing_ok=True)
            # 依据 ownership、redis.get 区分处理路径，保证 run 只执行适用分支
            if await redis.get("benchmark-exclusive-owner") == ownership:
                # 等待 redis.flushdb 完成 run 此阶段的边界操作
                await redis.flushdb()
            # 完成 redis.aclose 的资源收尾，避免 run 结束后继续占用该资源
            await redis.aclose()


# 定义函数 parse_args，接收 argv
def parse_args(argv=None):
    # Parse separately so bounded workloads can be tested without launching services.
    # Require bounded workload values and a dedicated nondefault Redis database.
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("mode", choices=("upstream", "serve", "run"))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--source-root", default=str(Path(__file__).resolve().parents[1]))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--fixture", default=str(Path(__file__).with_name("benchmark_gateway_fixture.py")))
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--size", type=int, default=10)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--keys", type=int, default=1)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--concurrency", type=int, default=1)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--samples", type=int, default=5)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--warmup", type=int, default=2)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--stream", action="store_true")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--delay-ms", type=float, default=20)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--chunks", type=int, default=1, help="SSE content frames, plus final usage and DONE")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--chunk-bytes", type=int, default=10, help="ASCII content bytes per SSE content frame")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--input-bytes", type=int, default=20, help="ASCII user-message content bytes")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--read-delay-ms", type=float, default=0, help="pause after each fixed decoded client read")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--client-read-chunk-bytes", type=int, default=4096)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--redis-db", type=int, default=9)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--port", type=int, default=18190)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--mysql-port", type=int, choices=(13306, 13310), default=13306)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--redis-port", type=int, choices=(16379, 16380), default=16379)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--upstream-port", type=int, choices=(18191, 18193), default=18191)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--ready")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--sql-profile", action="store_true")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--with-consumers", action="store_true")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--async-settlement", action="store_true")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--consumer-interval", type=float, default=0.1)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--consumer-timeout", type=float, default=20)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--drain-timeout", type=float, default=60)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--resource-pids", default="")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    output_root = Path(__file__).resolve().parents[1] / "var" / "local-hardening"
    parser.add_argument("--output", default=str(output_root / "collection-performance" / "result.json"))
    # 经 parser.parse_args 取得 args，供 parse_args 后续步骤使用
    args = parser.parse_args(argv)
    # 依据 args.samples、args.concurrency、args.warmup、args.redis_db、args.con… 区分处理路径，保证 parse_args 只执行适用分支
    if not (
        1 <= args.samples <= 10000
        and 1 <= args.concurrency <= 64
        and 1 <= args.warmup <= 100
        and args.redis_db in range(1, 16)
        and 0.01 <= args.consumer_interval <= 5
        and 1 <= args.consumer_timeout <= 60
        and 1 <= args.drain_timeout <= 300
        and 0 <= args.delay_ms <= 60000
        and 1 <= args.chunks <= 4096
        and 1 <= args.chunk_bytes <= 32768
        and args.chunks * args.chunk_bytes <= 16 * 1024 * 1024
        and 1 <= args.input_bytes <= 1024 * 1024
        and 0 <= args.read_delay_ms <= 100
        and 1024 <= args.client_read_chunk_bytes <= 65536
    ):
        # 记录 parse_args 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("workload/read/consumer parameters exceed bounds or Redis DB is outside isolated DB1..15")
    # 依据 args.async_settlement、args.with_consumers 区分处理路径，保证 parse_args 只执行适用分支
    if args.async_settlement and not args.with_consumers:
        # 记录 parse_args 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("--async-settlement requires --with-consumers to verify durable completion")
    # 将 args 交还调用方，作为 parse_args 的处理结果
    return args


# 定义函数 main，封装此处处理步骤
def main():
    # 经 parse_args 取得 args，供 main 后续步骤使用
    args = parse_args()
    # 调用 asyncio.run 完成 main 此阶段的边界操作
    asyncio.run({"upstream": upstream, "serve": serve, "run": run}[args.mode](args))


# 依据 __name__ 区分处理路径，保证 benchmark_gateway_pipeline 只执行适用分支
if __name__ == "__main__":
    # 调用 main 完成 benchmark_gateway_pipeline 此阶段的边界操作
    main()
