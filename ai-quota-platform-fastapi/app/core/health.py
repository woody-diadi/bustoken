"""Bounded API readiness checks and exact operational probe paths."""

# 探针状态属于单个应用实例；依赖故障不改变进程存活语义。
from __future__ import annotations

# 装配 asyncio 依赖，使 health 使用标准接口完成其职责
import asyncio

# 装配 Awaitable, Callable 依赖，使 health 使用标准接口完成其职责
from collections.abc import Awaitable, Callable

# 装配 dataclass 依赖，使 health 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 time 依赖，使 health 使用标准接口完成其职责
import time

# 装配 Literal, cast 依赖，使 health 使用标准接口完成其职责
from typing import Literal, cast

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine

# 装配 JSONResponse 依赖，使 health 使用标准接口完成其职责
from starlette.responses import JSONResponse

# 复用共享边界 app.core.service_role，避免在本模块复制其规则
from app.core.service_role import service_identity


# 注册与中间件复用同一组精确路径，只有只读方法获得探针豁免。
LIVE_PATH = "/health/live"
# 保存 READY_PATH 的阶段状态，供 health 后续判断与输出复用
READY_PATH = "/health/ready"
PROBE_PATHS = frozenset({LIVE_PATH, READY_PATH})

Check = Callable[[], Awaitable[None]]


def is_probe_request(request: Request) -> bool:
    """Recognize only GET/HEAD requests to registered operational endpoints."""
    # 从所属 app 获取注册时的路径，独立应用与自定义 API 前缀互不影响。
    app = request.scope.get("app")
    # 经 getattr 取得 paths，供 is_probe_request 后续步骤使用
    paths: frozenset[str] = getattr(getattr(app, "state", None), "health_paths", frozenset())
    # 将 request.method、request.url.path、paths 交还调用方，作为 is_probe_request 的处理结果
    return request.method in {"GET", "HEAD"} and request.url.path in paths


async def check_database(engine: AsyncEngine) -> None:
    """Verify a usable pooled database connection without writing business data."""
    # 包括获取连接的时间；外层超时取消时上下文负责释放/失效连接。
    async with engine.connect() as connection:
        # 用 connection.scalar、text 守住此处前置约束，不满足合法路径时立即拒绝继续
        if await connection.scalar(text("SELECT 1")) != 1:
            # 终止 check_database 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("database probe failed")


async def check_redis() -> None:
    """Verify the Redis dependency used by production account slots."""

    # 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
    from app.utils.redis_client import get_redis

    # 业务限流的内存降级不能代替网关并发槽位依赖。
    redis = await get_redis()
    # 等待异步 Redis 客户端完成探活。
    if redis is None or not await cast(Awaitable[object], redis.ping()):
        # 终止 check_redis 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("redis probe failed")


@dataclass(frozen=True)
class Snapshot:
    """Immutable dependency summary safe to share between concurrent requests."""

    # 只存稳定状态码，不保存异常文本、连接串或任务明细。
    database: str
    # 固定 redis 的字段类型边界，供构造与后续校验保持一致
    redis: str

    @property
    def ready(self) -> bool:
        """Require both dependencies for the API readiness contract."""
        # 任一依赖失败都不能继续向该实例分配新请求。
        return self.database == self.redis == "connected"


class Readiness:
    """Coalesce concurrent checks and cache results for a bounded interval."""

    def __init__(self, database: Check, redis: Check, *, timeout: float, cache_seconds: float) -> None:
        """Create a non-running checker; startup explicitly enables readiness."""
        # 构造时不连接依赖，也不启动后台任务。
        self._checks = (database, redis)
        # 保存 self._timeout 的阶段状态，供 __init__ 后续判断与输出复用
        self._timeout = timeout
        # 保存 self._cache_seconds 的阶段状态，供 __init__ 后续判断与输出复用
        self._cache_seconds = cache_seconds
        # 保存 self.phase 的阶段状态，供 __init__ 后续判断与输出复用
        self.phase: Literal["starting", "ready", "stopping"] = "starting"
        # 保存 self._snapshot 的阶段状态，供 __init__ 后续判断与输出复用
        self._snapshot: Snapshot | None = None
        # 保存 self._expires_at 的阶段状态，供 __init__ 后续判断与输出复用
        self._expires_at = 0.0
        # 保存 self._task 的阶段状态，供 __init__ 后续判断与输出复用
        self._task: asyncio.Task[Snapshot] | None = None

    def mark_started(self) -> None:
        """Allow probes after startup validation succeeds, dropping old cached state."""
        # 启动/重入不能使用之前生命周期的健康结果。
        self._snapshot = None
        # 保存 self._expires_at 的阶段状态，供 mark_started 后续判断与输出复用
        self._expires_at = 0.0
        # 保存 self.phase 的阶段状态，供 mark_started 后续判断与输出复用
        self.phase = "ready"

    async def _check(self, check: Check) -> str:
        """Bound one dependency operation and suppress unsafe exception details."""
        # 两个依赖并行检查，各自预算覆盖获取连接和实际操作。
        try:
            # 把资源使用限定在 asyncio.timeout(self._timeout) 内，退出时交还上下文管理器收尾
            async with asyncio.timeout(self._timeout):
                # 等待 check 完成 _check 此阶段的边界操作
                await check()
            # 将 此分支约定的值 交还调用方，作为 _check 的处理结果
            return "connected"
        # 捕获此处列出的异常，按该分支的规则处理失败
        except TimeoutError:
            # 将 此分支约定的值 交还调用方，作为 _check 的处理结果
            return "timeout"
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception:
            # 将 此分支约定的值 交还调用方，作为 _check 的处理结果
            return "error"

    async def _refresh(self) -> Snapshot:
        """Run exactly one shared check generation."""
        # 仅有固定的两个依赖任务，不随探针请求数扩张。
        database, redis = await asyncio.gather(*(self._check(check) for check in self._checks))
        # 经 Snapshot 取得 result，供 _refresh 后续步骤使用
        result = Snapshot(database, redis)
        # 保存 self._snapshot 的阶段状态，供 _refresh 后续判断与输出复用
        self._snapshot = result
        # 保存 self._expires_at 的阶段状态，供 _refresh 后续判断与输出复用
        self._expires_at = time.monotonic() + self._cache_seconds
        # 将 result 交还调用方，作为 _refresh 的处理结果
        return result

    async def sample(self) -> Snapshot:
        """Return a fresh or cached result without letting one caller cancel others."""
        # 未就绪和关闭状态优先于缓存，且不查询依赖。
        if self.phase != "ready":
            # 将 Snapshot 交还调用方，作为 sample 的处理结果
            return Snapshot("not_checked", "not_checked")
        # 根据 self._snapshot、self._expires_at、time.monotonic 识别可提前完成的路径，避免继续执行后续步骤
        if self._snapshot is not None and time.monotonic() < self._expires_at:
            # 将 self._snapshot 交还调用方，作为 sample 的处理结果
            return self._snapshot
        # 此检查与赋值之间没有 await；同一事件循环只创建一个刷新任务。
        if self._task is None or self._task.done():
            # 经 asyncio.create_task 取得 self._task，供 sample 后续步骤使用
            self._task = asyncio.create_task(self._refresh())
        # 异步调用完成后保留 result，供 sample 后续步骤使用
        result = await asyncio.shield(self._task)
        # 将 result、self.phase、Snapshot 交还调用方，作为 sample 的处理结果
        return result if self.phase == "ready" else Snapshot("not_checked", "not_checked")

    async def close(self) -> None:
        """Immediately withdraw readiness and finish/cancel owned probe work."""
        # 先撤销接流条件，再清理共享刷新，最后由生命周期关闭连接池。
        self.phase = "stopping"
        # 保存 self._snapshot 的阶段状态，供 close 后续判断与输出复用
        self._snapshot = None
        # 依据 self._task 区分处理路径，保证 close 只执行适用分支
        if self._task is not None:
            # 调用 self._task.cancel 完成 close 此阶段的边界操作
            self._task.cancel()
            # 等待 asyncio.gather 完成 close 此阶段的边界操作
            await asyncio.gather(self._task, return_exceptions=True)
            # 保存 self._task 的阶段状态，供 close 后续判断与输出复用
            self._task = None


def probe_response(data: dict[str, object], *, ready: bool) -> JSONResponse:
    """Return a machine-readable health response with truthful HTTP status."""
    # 保留原 code/message/data 包装，代理不得缓存或重写失败状态。
    code = 200 if ready else 503
    # 为 probe_response 固定 headers 的成员与顺序，后续处理以此集合为边界
    headers = {"Cache-Control": "no-store"}
    # 依据 ready 区分处理路径，保证 probe_response 只执行适用分支
    if not ready:
        # 保存 headers['Retry-After'] 的阶段状态，供 probe_response 后续判断与输出复用
        headers["Retry-After"] = "2"
    # 将 JSONResponse、code、headers、data、service_identity 交还调用方，作为 probe_response 的处理结果
    return JSONResponse(
        {"code": code, "message": data["status"], "data": {**data, **service_identity()}},
        status_code=code,
        headers=headers,
    )


async def live_check(request: Request) -> JSONResponse:
    """Report process responsiveness without touching external dependencies."""
    # 存活与接流分离；依赖故障时仍可由监控观察进程是否响应。
    return probe_response({"status": "alive", "version": request.app.version}, ready=True)


async def ready_check(request: Request) -> JSONResponse:
    """Report startup state and bounded MySQL/Redis readiness."""
    # 新路径和旧别名共享同一个实例、缓存、状态及响应。
    readiness: Readiness = request.app.state.readiness
    # 异步调用完成后保留 sample，供 ready_check 后续步骤使用
    sample = await readiness.sample()
    # 保存 ready 的阶段状态，供 ready_check 后续判断与输出复用
    ready = readiness.phase == "ready" and sample.ready
    # 保存 status 的阶段状态，供 ready_check 后续判断与输出复用
    status = ("ready" if ready else "not_ready") if readiness.phase == "ready" else readiness.phase
    # 为 ready_check 固定 audit_status 的成员与顺序，后续处理以此集合为边界
    audit_status = {}
    # 依据 getattr、request.app.state 区分处理路径，保证 ready_check 只执行适用分支
    if getattr(request.app.state, "service_role", None) == "gateway":

        # 复用共享边界 app.domains.integrations.request_audit_monitor，避免在本模块复制其规则
        from app.domains.integrations.request_audit_monitor import audit_health_snapshot

        # 经 audit_health_snapshot 取得 recording，供 ready_check 后续步骤使用
        recording = audit_health_snapshot(include_spool=False)
        # 按此处筛选与映射规则准备 audit_status['audit_recording']，限定后续处理的数据范围
        audit_status["audit_recording"] = {
            key: recording[key]
            for key in (
                "recording",
                "since",
                "counts",
                "scope",
                "observed_at",
                "incident_since",
                "duration_seconds",
                "last_recovery",
            )
            if key in recording
        }
        # 依据 recording 区分处理路径，保证 ready_check 只执行适用分支
        if "instance_id" in recording:
            # 保存 audit_status['audit_recording']['producer_instance_id'] 的阶段状态，供 ready_check 后续判断与输出复用
            audit_status["audit_recording"]["producer_instance_id"] = recording["instance_id"]
    # 将 probe_response、audit_status、status、request.app.versio… 交还调用方，作为 ready_check 的处理结果
    return probe_response(
        {
            **audit_status,
            "status": status,
            "version": request.app.version,
            "database": sample.database,
            "redis": sample.redis,
        },
        ready=ready,
    )
