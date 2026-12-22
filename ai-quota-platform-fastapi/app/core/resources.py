"""Bounded, private resource telemetry shared by API and Poller processes."""

# Standard-library sampling avoids introducing a new monitoring service or dependency.
from __future__ import annotations

# 装配 asyncio 依赖，使 resources 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator, Awaitable, Callable 依赖，使 resources 使用标准接口完成其职责
from collections.abc import AsyncIterator, Awaitable, Callable

# 装配 asynccontextmanager 依赖，使 resources 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 ctypes 依赖，使 resources 使用标准接口完成其职责
import ctypes

# 装配 UTC, datetime 依赖，使 resources 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 resources 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 resources 使用标准接口完成其职责
import logging

# 装配 os 依赖，使 resources 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 resources 使用标准接口完成其职责
from pathlib import Path

# 装配 sys 依赖，使 resources 使用标准接口完成其职责
import sys

# 装配 Any 依赖，使 resources 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.pool import QueuePool

# Aggregate diagnostics reuse the existing private resource log and pid/role envelope.
from app.core import performance

# 复用共享边界 app.core.capacity，避免在本模块复制其规则
from app.core.capacity import request_capacity

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# Raw-body budgets are distinct from full-lifetime request counts and database pool slots.
from app.core.request_body import input_snapshot


# Only fixed, aggregate fields enter resource logs; never include exception text or DSNs.
logger = logging.getLogger(__name__)
# 保存 ExtraSample 的阶段状态，供 resources 后续判断与输出复用
ExtraSample = Callable[[], Awaitable[dict[str, Any]]]


def current_rss_bytes() -> int | None:
    """Read current resident memory (not a lifetime peak); unsupported hosts return null."""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 依据 sys.platform.startswith 区分处理路径，保证 current_rss_bytes 只执行适用分支
        if sys.platform.startswith("linux"):
            # statm's second field is resident pages; reading it does not scan process mappings.
            resident_pages = int(Path("/proc/self/statm").read_text(encoding="ascii").split()[1])
            # 将 resident_pages、int、os.sysconf 交还调用方，作为 current_rss_bytes 的处理结果
            return resident_pages * int(os.sysconf("SC_PAGE_SIZE"))
        # 依据 sys.platform 区分处理路径，保证 current_rss_bytes 只执行适用分支
        if sys.platform == "win32":

            # The same telemetry supports local acceptance without pretending Windows is Linux cgroup evidence.
            from ctypes import wintypes

            class MemoryCounters(ctypes.Structure):
                """Match Windows PROCESS_MEMORY_COUNTERS, including pointer-sized SIZE_T fields."""

                # The first two DWORDs precede eight SIZE_T counters in the native ABI.
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("faults", wintypes.DWORD),
                    *[
                        (name, ctypes.c_size_t)
                        for name in (
                            "peak",
                            "working_set",
                            "peak_paged",
                            "paged",
                            "peak_nonpaged",
                            "nonpaged",
                            "pagefile",
                            "peak_pagefile",
                        )
                    ],
                ]

            # Explicit signatures avoid truncating HANDLE values on 64-bit Python.
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            # 经 ctypes.WinDLL 取得 psapi，供 current_rss_bytes 后续步骤使用
            psapi = ctypes.WinDLL("psapi", use_last_error=True)
            # 保存 kernel.GetCurrentProcess.restype 的阶段状态，供 current_rss_bytes 后续判断与输出复用
            kernel.GetCurrentProcess.restype = wintypes.HANDLE
            # 为 current_rss_bytes 固定 psapi.GetProcessMemoryInfo.argtypes 的成员与顺序，后续处理以此集合为边界
            psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD]
            # 保存 psapi.GetProcessMemoryInfo.restype 的阶段状态，供 current_rss_bytes 后续判断与输出复用
            psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
            # 经 MemoryCounters 取得 counters，供 current_rss_bytes 后续步骤使用
            counters = MemoryCounters()
            # 经 ctypes.sizeof 取得 counters.cb，供 current_rss_bytes 后续步骤使用
            counters.cb = ctypes.sizeof(counters)
            # 根据 psapi.GetProcessMemoryInfo、counters.cb、kernel.GetCurrentProcess、… 识别可提前完成的路径，避免继续执行后续步骤
            if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                # 将 int、counters.working_set 交还调用方，作为 current_rss_bytes 的处理结果
                return int(counters.working_set)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, ValueError, IndexError):
        # Missing procfs / native support must be visible as unknown, never as zero memory use.
        return None
    # 将 此分支约定的值 交还调用方，作为 current_rss_bytes 的处理结果
    return None


def _pool_snapshot(engine: AsyncEngine, configured_max: int) -> dict[str, Any]:
    """Read one pool's public counters without checking out a connection."""
    # 不支持计数的池显式返回 unknown 状态，不能把缺失观测当作零占用。
    pool = engine.pool
    # 根据 isinstance、pool、QueuePool 识别可提前完成的路径，避免继续执行后续步骤
    if isinstance(pool, QueuePool):
        # 将 configured_max、pool.checkedout、pool.checkedin、max、poo… 交还调用方，作为 _pool_snapshot 的处理结果
        return {
            "status": "available",
            "checked_out": pool.checkedout(),
            "idle": pool.checkedin(),
            "overflow": max(0, pool.overflow()),
            "configured_max": configured_max,
        }
    # 将 此分支约定的值 交还调用方，作为 _pool_snapshot 的处理结果
    return {"status": "unsupported"}


def resource_snapshot(
    role: str,
    config: Settings,
    engine: AsyncEngine,
    *,
    request_audit_engine: AsyncEngine | None = None,
    licensing_engine: AsyncEngine | None = None,
) -> dict[str, Any]:
    """Read per-pool and total process counters without any database or Redis I/O."""
    # Poller 不划分审计额度；同一引擎即使被重复传入也只计一次。
    audit_separate = (
        role == "gateway"
        and request_audit_engine is not None
        and request_audit_engine is not engine
    )
    # 保存 licensing_separate 的阶段状态，供 resource_snapshot 后续判断与输出复用
    licensing_separate = (
        licensing_engine is not None and licensing_engine is not engine and licensing_engine is not request_audit_engine
    )
    # 经 config.database_pool_budget 取得 budget，供 resource_snapshot 后续步骤使用
    budget = config.database_pool_budget(role, separate_audit=audit_separate, separate_licensing=licensing_separate)
    # 自动配额必须按实际解析值展示，不能把配置中的 0 误报为没有审计容量。
    main_capacity = budget.main_size + budget.main_overflow
    # 为 resource_snapshot 固定 pools 的成员与顺序，后续处理以此集合为边界
    pools = {"main": _pool_snapshot(engine, main_capacity)}
    # 依据 audit_separate、request_audit_engine 区分处理路径，保证 resource_snapshot 只执行适用分支
    if audit_separate and request_audit_engine is not None:
        # 专用写池没有 overflow，其额度已从主池扣除，不在合计上额外叠加。
        pools["request_audit"] = _pool_snapshot(request_audit_engine, budget.audit_size)
    # 依据 licensing_separate、licensing_engine 区分处理路径，保证 resource_snapshot 只执行适用分支
    if licensing_separate and licensing_engine is not None:
        # 经 _pool_snapshot 取得 pools['licensing']，供 resource_snapshot 后续步骤使用
        pools["licensing"] = _pool_snapshot(licensing_engine, budget.licensing_size)
    # 保留既有 database_pool 作为合计视图，新增分池字段便于定位审计侧排队。
    database: dict[str, Any] = {"status": "unsupported"}
    # 依据 all、pool、pools.values 区分处理路径，保证 resource_snapshot 只执行适用分支
    if all(pool["status"] == "available" for pool in pools.values()):
        # 为 resource_snapshot 固定 database 的成员与顺序，后续处理以此集合为边界
        database = {
            "status": "available",
            **{
                name: sum(pool[name] for pool in pools.values())
                for name in ("checked_out", "idle", "overflow", "configured_max")
            },
        }
    # 将 role、database、pools、datetime.now(…).isoformat、os.getp… 交还调用方，作为 resource_snapshot 的处理结果
    return {
        "event": "resource_sample",
        "checked_at": datetime.now(UTC).isoformat(),
        "pid": os.getpid(),
        "role": role,
        "rss_bytes": current_rss_bytes(),
        "async_tasks": len(asyncio.all_tasks()),
        "requests": request_capacity.snapshot(config.REQUEST_MAX_CONCURRENT)
        if role in {"management", "gateway", "audit"}
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None,
        "inputs": input_snapshot(config.REQUEST_BODY_MAX_CONCURRENT, config.REQUEST_BODY_MAX_BUFFERED_BYTES)
        if role in {"management", "gateway", "audit"}
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None,
        "database_pool": database,
        "database_pools": pools,
        # Null means disabled, not zero latency or missing traffic.
        "performance": performance.snapshot(),
    }


async def report_resources(
    role: str,
    config: Settings,
    engine: AsyncEngine,
    extra: ExtraSample | None,
    *,
    request_audit_engine: AsyncEngine | None = None,
    licensing_engine: AsyncEngine | None = None,
) -> None:
    """Emit one bounded JSON sample per interval, without overlapping collectors."""
    # 逐轮处理 此处限定的输入，使 report_resources 按声明的范围推进
    while True:
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # One sampler task per process; slow dependencies cannot accumulate another generation.
            # 观测各池只读取本地计数，不消耗已预留的连接。
            snapshot = resource_snapshot(
                role, config, engine, request_audit_engine=request_audit_engine, licensing_engine=licensing_engine
            )
            # 依据 extra 区分处理路径，保证 report_resources 只执行适用分支
            if extra is not None:
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 把资源使用限定在 asyncio.timeout(config.RESOURCE_SAMPLE_TIMEOUT_SE… 内，退出时交还上下文管理器收尾
                    async with asyncio.timeout(config.RESOURCE_SAMPLE_TIMEOUT_SECONDS):
                        # 异步调用完成后保留 snapshot['background']，供 report_resources 后续步骤使用
                        snapshot["background"] = await extra()
                # 捕获此处列出的异常，按该分支的规则处理失败
                except Exception:
                    # 为 report_resources 固定 snapshot['background'] 的成员与顺序，后续处理以此集合为边界
                    snapshot["background"] = {"status": "unavailable"}
            # 记录 report_resources 此路径的可观察结果，供问题定位与运行追踪使用
            logger.info("resource_sample %s", json.dumps(snapshot, ensure_ascii=True, separators=(",", ":")))
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception:
            # Collector failure is observable but cannot kill the business service or expose credentials.
            logger.warning("resource_sample unavailable role=%s", role)
        # 等待 asyncio.sleep 完成 report_resources 此阶段的边界操作
        await asyncio.sleep(config.RESOURCE_LOG_INTERVAL_SECONDS)


@asynccontextmanager
async def monitor_resources(
    role: str,
    config: Settings,
    engine: AsyncEngine,
    *,
    extra: ExtraSample | None = None,
    request_audit_engine: AsyncEngine | None = None,
    licensing_engine: AsyncEngine | None = None,
) -> AsyncIterator[None]:
    """Own the collector inside the service lifetime and stop it before closing pools."""
    # No task is created by importing modules or running read-only Poller CLI modes.
    task = asyncio.create_task(
        report_resources(
            role, config, engine, extra, request_audit_engine=request_audit_engine, licensing_engine=licensing_engine
        ),
        name=f"resources:{role}",
    )
    # A separate cheap timer measures this server loop even while the resource collector awaits SQL.
    lag_task = (
        asyncio.create_task(performance.monitor_loop(), name=f"loop-lag:{role}") if performance.enabled() else None
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 空值
        yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Await cancellation so the collector cannot query an engine after service shutdown.
        task.cancel()
        # Both tasks stop before database engines close; cancellation behavior remains owned by lifespan.
        tasks = [task]
        # 依据 lag_task 区分处理路径，保证 monitor_resources 只执行适用分支
        if lag_task is not None:
            # 调用 lag_task.cancel 完成 monitor_resources 此阶段的边界操作
            lag_task.cancel()
            # 通过 tasks.append 维护 monitor_resources 的阶段集合，使后续成员处理基于最新状态
            tasks.append(lag_task)
        # 等待 asyncio.gather 完成 monitor_resources 此阶段的边界操作
        await asyncio.gather(*tasks, return_exceptions=True)
