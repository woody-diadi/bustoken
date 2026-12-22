"""Loopback-only deterministic SSE source for the performance 01 paired matrix."""

# Fixture traffic never imports service credentials or contacts a remote provider.
from __future__ import annotations

# 装配 asyncio 依赖，使 performance_upstream 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 performance_upstream 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 json 依赖，使 performance_upstream 使用标准接口完成其职责
import json

# 装配 math 依赖，使 performance_upstream 使用标准接口完成其职责
import math

# 装配 time 依赖，使 performance_upstream 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 performance_upstream 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse, StreamingResponse

# 装配 uvicorn 依赖，使 performance_upstream 使用标准接口完成其职责
import uvicorn


# Fixed usage separates event density from billing and response token volume.
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
# 保存 MODEL 的阶段状态，供 performance_upstream 后续判断与输出复用
MODEL = "employee-load-model"
# 为 performance_upstream 固定 USAGE 的成员与顺序，后续处理以此集合为边界
USAGE = {"prompt_tokens": 16, "completion_tokens": 8, "total_tokens": 24}


@app.get("/health")
async def health() -> dict[str, str]:
    """Identify this listener before a driver is allowed to send load."""
    # The marker prevents accidental use of a paid provider as a synthetic fixture.
    return {"fixture": "performance-01", "status": "ok"}


@app.post("/v1/chat/completions")
async def completion(request: Request) -> Any:
    """Pace valid synthetic content, then emit exact usage and a natural HTTP EOF."""
    # Only a bounded explicit fixture command is accepted; arbitrary prompts are rejected.
    raw = await request.body()
    # 根据 len、raw 识别可提前完成的路径，避免继续执行后续步骤
    if len(raw) > 8192:
        # 将 JSONResponse 交还调用方，作为 completion 的处理结果
        return JSONResponse({"error": {"code": "fixture_body_limit"}}, status_code=413)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 恢复 body 的结构化输入，后续逻辑只处理解析后的数据形状
        body = json.loads(raw)
        # 恢复 command 的结构化输入，后续逻辑只处理解析后的数据形状
        command = json.loads(body["messages"][0]["content"])
        # 为 completion 固定 (seconds, hz) 的成员与顺序，后续处理以此集合为边界
        seconds, hz = float(command["seconds"]), int(command["hz"])
        # 用 MODEL、hz、command、body、body.get 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (
            command["fixture"] != "performance-01"
            or body["model"] != MODEL
            or body.get("stream") is not True
            or not math.isfinite(seconds)
            or not 0.1 <= seconds <= 60
            or hz not in (1, 10)
        ):
            # 终止 completion 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("fixture_contract")
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (KeyError, IndexError, TypeError, ValueError):
        # 将 JSONResponse 交还调用方，作为 completion 的处理结果
        return JSONResponse({"error": {"code": "fixture_contract"}}, status_code=400)

    async def events() -> AsyncIterator[bytes]:
        """Use absolute deadlines so encoding time does not lengthen the planned stream."""
        # Role-only output is intentionally distinct from the first valid content event.
        started = time.monotonic()
        # 为 events 固定 identity 的成员与顺序，后续处理以此集合为边界
        identity = {"id": "synthetic", "object": "chat.completion.chunk", "model": MODEL}
        # 为 events 固定 role 的成员与顺序，后续处理以此集合为边界
        role = {**identity, "choices": [{"index": 0, "delta": {"role": "assistant"}}]}
        # 向调用方逐项交付 ('data: ' + json.dumps(role) + '\n\n').encode()
        yield ("data: " + json.dumps(role) + "\n\n").encode()
        # 逐轮处理 range、math.ceil、seconds、hz，使 events 按声明的范围推进
        for index in range(math.ceil(seconds * hz)):
            # A fixed initial 20 ms delay makes raw TTFB and content TTFT independently observable.
            deadline = 0.02 + index / hz
            # 依据 deadline、seconds 区分处理路径，保证 events 只执行适用分支
            if deadline >= seconds:
                # 结束当前循环，继续执行循环后的步骤
                break
            # 等待 asyncio.sleep 完成 events 此阶段的边界操作
            await asyncio.sleep(max(0, started + deadline - time.monotonic()))
            # 为 events 固定 chunk 的成员与顺序，后续处理以此集合为边界
            chunk = {**identity, "choices": [{"index": 0, "delta": {"content": "."}}]}
            # 向调用方逐项交付 ('data: ' + json.dumps(chunk) + '\n\n').encode()
            yield ("data: " + json.dumps(chunk) + "\n\n").encode()
        # Interrupted streams cannot receive terminal usage, allowing cancellation checks to detect them.
        await asyncio.sleep(max(0, started + seconds - time.monotonic()))
        # 为 events 固定 final 的成员与顺序，后续处理以此集合为边界
        final = {**identity, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": USAGE}
        # 向调用方逐项交付 ('data: ' + json.dumps(final) + '\n\n').encode()
        yield ("data: " + json.dumps(final) + "\n\n").encode()
        # 向调用方逐项交付 b'data: [DONE]\n\n'
        yield b"data: [DONE]\n\n"

    # The listener and driver use the same unbuffered HTTP/1.1 path for every matrix cell.
    return StreamingResponse(events(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


# Explicit execution starts one isolated fixture; importing it for tests cannot open a listener.
if __name__ == "__main__":
    # 调用 uvicorn.run 完成 performance_upstream 此阶段的边界操作
    uvicorn.run(app, host="127.0.0.1", port=9010, access_log=False, log_level="warning")
