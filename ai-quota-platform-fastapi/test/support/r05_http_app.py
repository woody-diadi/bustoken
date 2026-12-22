"""Loopback-only fixture: real app middleware with inert business work for capacity load tests."""

# This module is imported only by the acceptance subprocess, never by the production app.
from __future__ import annotations

# 装配 asyncio 依赖，使 r05_http_app 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 r05_http_app 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 r05_http_app 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 装配 JSONResponse, StreamingResponse 依赖，使 r05_http_app 使用标准接口完成其职责
from starlette.responses import JSONResponse, StreamingResponse

# 复用真实实现 app.core.service_role，避免在本模块复制其规则
from app.core.service_role import select_process_role


# 调用 select_process_role 完成 r05_http_app 此阶段的边界操作
select_process_role("gateway")

# 装配 main 依赖，使 r05_http_app 使用标准接口完成其职责
from app import main  # noqa: E402

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import resources  # noqa: E402

# 复用真实实现 app.core.capacity，避免在本模块复制其规则
from app.core.capacity import request_capacity  # noqa: E402

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings  # noqa: E402

# 容量夹具复用生产的完整连接预算，监控和退出时都必须包含审计池。
from app.core.database import engine, request_audit_engine  # noqa: E402

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import redis_client  # noqa: E402


async def inert_dependency() -> None:
    """Make probe routing measurable without contacting a production dependency."""
    # Business DB health is separately covered by real dependency integration tests.
    return None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Own real telemetry while substituting only external startup dependencies."""
    # This fixture is deliberately distinct from production health/OOM acceptance.
    app.state.readiness._checks = (inert_dependency, inert_dependency)
    # 调用 app.state.readiness.mark_started 完成 lifespan 此阶段的边界操作
    app.state.readiness.mark_started()
    # 夹具虽然不执行业务 SQL，分池计数及关闭所有权仍与生产保持一致。
    try:
        # 把资源使用限定在 resources.monitor_resources('gateway', settings, … 内，退出时交还上下文管理器收尾
        async with resources.monitor_resources("gateway", settings, engine, request_audit_engine=request_audit_engine):
            # 向调用方逐项交付 空值
            yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 完成 app.state.readiness.close 的资源收尾，避免 lifespan 结束后继续占用该资源
            await app.state.readiness.close()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 前一个资源关闭失败，也不能跳过后续数据库池的释放。
            try:
                # 依据 request_audit_engine 区分处理路径，保证 lifespan 只执行适用分支
                if request_audit_engine is not None:
                    # 完成 request_audit_engine.dispose 的资源收尾，避免 lifespan 结束后继续占用该资源
                    await request_audit_engine.dispose()
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 完成 engine.dispose 的资源收尾，避免 lifespan 结束后继续占用该资源
                await engine.dispose()


async def allow_rate(*args: object, **kwargs: object) -> bool:
    """Keep business rate policy out of this isolated capacity workload."""
    # Do not contact real Redis or consume any business client rate-limit counters.
    return True


# Only this dedicated fixture interpreter substitutes the external rate-limit dependency.
redis_client.rate_limit_check = allow_rate


# Full production middleware ordering remains enabled, including R01/R02/R04/R05.
app = main.create_app(lifespan_func=lifespan)


@app.get("/r05/work")
async def work() -> JSONResponse:
    """Mix ordinary request work with long responses without external charges."""
    # Retain a modest per-request allocation through an actual scheduling point.
    payload = "x" * 4096
    # 等待 asyncio.sleep 完成 work 此阶段的边界操作
    await asyncio.sleep(0.01)
    # 将 JSONResponse、payload 交还调用方，作为 work 的处理结果
    return JSONResponse({"payload": payload})


@app.get("/r05/stream")
async def stream() -> StreamingResponse:
    """Drive actual TCP backpressure and early client disconnection."""

    async def chunks() -> AsyncIterator[bytes]:
        """Keep each stream open through several event-loop turns."""
        # Fixed chunk count/size prevents the acceptance fixture itself becoming unbounded.
        for _ in range(32):
            # 向调用方逐项交付 b'data: ' + b'x' * 8192 + b'\n\n'
            yield b"data: " + b"x" * 8192 + b"\n\n"
            # 等待 asyncio.sleep 完成 chunks 此阶段的边界操作
            await asyncio.sleep(0.01)

    # 将 StreamingResponse、chunks 交还调用方，作为 stream 的处理结果
    return StreamingResponse(chunks(), media_type="text/event-stream")


@app.get("/r05/resources")
async def snapshot() -> JSONResponse:
    """Expose aggregate counters only inside the loopback acceptance subprocess."""
    # This endpoint does not exist in the production app and still occupies one request slot.
    # 同步采样入口也传入专用池，避免与周期日志报告不同的配置容量。
    data = resources.resource_snapshot("gateway", settings, engine, request_audit_engine=request_audit_engine)
    # 为 snapshot 准备 data['requests'] 场景数据
    data["requests"] = request_capacity.snapshot(settings.REQUEST_MAX_CONCURRENT)
    # 将 JSONResponse、data 交还调用方，作为 snapshot 的处理结果
    return JSONResponse(data)
