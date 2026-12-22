"""Explicit diagnostic ASGI entrypoint for retained Python allocation snapshots."""

# Use only in separately labelled diagnostic rounds; tracemalloc overhead is excluded from capacity claims.
from __future__ import annotations

# 装配 asyncio 依赖，使 performance_profile 使用标准接口完成其职责
import asyncio

# 装配 suppress 依赖，使 performance_profile 使用标准接口完成其职责
from contextlib import suppress

# 装配 json 依赖，使 performance_profile 使用标准接口完成其职责
import json

# 装配 os 依赖，使 performance_profile 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 performance_profile 使用标准接口完成其职责
from pathlib import Path

# 装配 time 依赖，使 performance_profile 使用标准接口完成其职责
import time

# 装配 tracemalloc 依赖，使 performance_profile 使用标准接口完成其职责
import tracemalloc

# 装配 Any 依赖，使 performance_profile 使用标准接口完成其职责
from typing import Any


# Profiling runs one real HTTP role; the operator selects its normal entry identity.
if os.environ.get("BUSTOKEN_PROCESS_ROLE") not in {"management", "gateway", "audit"}:
    # 终止 performance_profile 此条失败路径，将异常交给调用方决定后续处理
    raise RuntimeError("Set BUSTOKEN_PROCESS_ROLE to management, gateway or audit before profiling")

# 复用共享边界 app.main，避免在本模块复制其规则
from app.main import app as service


async def sample(directory: Path) -> None:
    """Record retained allocations by source location without local variables or request material."""
    # One-frame traces bound allocation bookkeeping; snapshots describe live memory, not all transient allocations.
    tracemalloc.start(1)
    # 经 tracemalloc.take_snapshot 取得 previous，供 sample 后续步骤使用
    previous = tracemalloc.take_snapshot()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 此处限定的输入，使 sample 按声明的范围推进
        while True:
            # 等待 asyncio.sleep 完成 sample 此阶段的边界操作
            await asyncio.sleep(15)
            # 经 tracemalloc.take_snapshot 取得 snapshot，供 sample 后续步骤使用
            snapshot = tracemalloc.take_snapshot()
            # 经 tracemalloc.get_traced_memory 取得 (current, peak)，供 sample 后续步骤使用
            current, peak = tracemalloc.get_traced_memory()
            # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
            rows = [
                {
                    "location": str(row.traceback[0]),
                    "size_bytes": row.size,
                    "count": row.count,
                    "size_diff_bytes": row.size_diff,
                    "count_diff": row.count_diff,
                }
                for row in snapshot.compare_to(previous, "lineno")[:50]
            ]
            # 保存 path 的阶段状态，供 sample 后续判断与输出复用
            path = directory / f"allocations-{os.getpid()}.jsonl"
            # Files are private and append-only; expensive snapshots never run in formal timing rounds.
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            # 把资源使用限定在 os.fdopen(descriptor, 'a', encoding='utf-8') 内，退出时交还上下文管理器收尾
            with os.fdopen(descriptor, "a", encoding="utf-8") as output:
                # 通过 output.write 交付 sample 的输出，使调用方或后续步骤取得结果
                output.write(
                    json.dumps(
                        {
                            "at_unix": time.time(),
                            "pid": os.getpid(),
                            "current_bytes": current,
                            "peak_bytes": peak,
                            "retained_allocations": rows,
                        }
                    )
                    + "\n"
                )
            # 保存 previous 的阶段状态，供 sample 后续判断与输出复用
            previous = snapshot
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 tracemalloc.stop 的资源收尾，避免 sample 结束后继续占用该资源
        tracemalloc.stop()


async def app(scope: dict[str, Any], receive: Any, send: Any) -> None:
    """Keep the service's original lifespan and request handling while owning one diagnostic task."""
    # An explicit existing directory prevents silently creating diagnostic artifacts during ordinary deployments.
    if scope["type"] != "lifespan":
        # 等待 service 完成 app 此阶段的边界操作
        await service(scope, receive, send)
        # 在 app 此路径结束处理，避免落入后续不适用的操作
        return
    # 经 Path 取得 directory，供 app 后续步骤使用
    directory = Path(os.environ["PERFORMANCE_PROFILE_DIRECTORY"])
    # 用 directory.is_dir 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not directory.is_dir():
        # 终止 app 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("profile directory must exist")
    # 经 asyncio.create_task 取得 task，供 app 后续步骤使用
    task = asyncio.create_task(sample(directory))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 service 完成 app 此阶段的边界操作
        await service(scope, receive, send)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Cancellation of the wrapper cannot leak a sampler past the original application shutdown.
        task.cancel()
        # 把资源使用限定在 suppress(asyncio.CancelledError) 内，退出时交还上下文管理器收尾
        with suppress(asyncio.CancelledError):
            # 求值 await task
            await task
