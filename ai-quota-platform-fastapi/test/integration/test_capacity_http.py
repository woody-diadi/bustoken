"""Real TCP mixed-load acceptance, with a configurable longer isolated soak duration."""

# All traffic targets a subprocess on an ephemeral loopback port and uses inert fixture routes.
from __future__ import annotations

# 装配 asyncio 依赖，使 test_capacity_http 使用标准接口完成其职责
import asyncio

# 装配 json 依赖，使 test_capacity_http 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_capacity_http 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_capacity_http 使用标准接口完成其职责
from pathlib import Path

# 装配 socket 依赖，使 test_capacity_http 使用标准接口完成其职责
import socket

# 装配 subprocess 依赖，使 test_capacity_http 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_capacity_http 使用标准接口完成其职责
import sys

# 装配 time 依赖，使 test_capacity_http 使用标准接口完成其职责
import time

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_capacity_http 使用标准接口完成其职责
import pytest


@pytest.mark.integration
async def test_real_http_capacity_stream_disconnect_and_recovery(tmp_path: Path) -> None:
    """Maintain mixed pressure, keep probes responsive, and recover all request capacity."""
    # Operators can extend this exact workload; the default is a short regression, not production sizing.
    duration = float(os.environ.get("BUSTOKEN_R05_LOAD_SECONDS", "10"))
    # 核对 duration 满足 real_http_capacity_stream_disconnect_and_recovery 的预期契约
    assert 5 <= duration <= 3600
    # 把资源使用限定在 socket.socket() 内，退出时交还上下文管理器收尾
    with socket.socket() as listener:
        # 调用 listener.bind 完成 test_real_http_capacity_stream_disconnect_and_recovery 此阶段的边界操作
        listener.bind(("127.0.0.1", 0))
        # 为 real_http_capacity_stream_disconnect_and_recovery 准备 port 场景数据
        port = listener.getsockname()[1]
    # 为 real_http_capacity_stream_disconnect_and_recovery 准备 env 场景数据
    env = {**os.environ, "DEBUG": "true", "REQUEST_MAX_CONCURRENT": "4", "RESOURCE_LOG_INTERVAL_SECONDS": "5"}
    # 为 real_http_capacity_stream_disconnect_and_recovery 准备 root 场景数据
    root = Path(__file__).resolve().parents[2]
    # 为 real_http_capacity_stream_disconnect_and_recovery 准备 log_path 场景数据
    log_path = tmp_path / "http.log"
    # 把资源使用限定在 log_path.open('w', encoding='utf-8') 内，退出时交还上下文管理器收尾
    with log_path.open("w", encoding="utf-8") as log:
        # 为 real_http_capacity_stream_disconnect_and_recovery 准备 process 场景数据
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "test.support.r05_http_app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-access-log",
                "--timeout-graceful-shutdown",
                "3",
            ],
            cwd=root,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 httpx.AsyncClient(base_url=f'http://127.0.0.1:{po… 内，退出时交还上下文管理器收尾
            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{port}", timeout=3, limits=httpx.Limits(max_connections=16)
            ) as client:
                # Startup has a fixed deadline; a dead child fails without indefinite polling.
                async with asyncio.timeout(45):
                    # 逐轮处理 此处限定的输入，使 test_real_http_capacity_stream_disconnect_and_recovery 按声明的范围推进
                    while True:
                        # 核对 process.poll 满足 real_http_capacity_stream_disconnect_and_recovery 的预期契约
                        assert process.poll() is None, log_path.read_text(encoding="utf-8")
                        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                        try:
                            # 依据 Await.status_code、client.get 区分处理路径，保证 test_real_http_capacity_stream_disconnect_and_r…
                            if (await client.get("/health/ready")).status_code == 200:
                                # 结束当前循环，继续执行循环后的步骤
                                break
                        # 捕获此处列出的异常，按该分支的规则处理失败
                        except httpx.TransportError:
                            # 此分支无需额外操作，保留合法的空语句体
                            pass
                        # 等待 asyncio.sleep 完成 test_real_http_capacity_stream_disconnect_and_recovery 此阶段的边界操作
                        await asyncio.sleep(0.1)
                # 为 real_http_capacity_stream_disconnect_and_recovery 准备 before 场景数据
                before = (await client.get("/r05/resources")).json()
                # 为 real_http_capacity_stream_disconnect_and_recovery 准备 counts 场景数据
                counts = {"ok": 0, "rejected": 0, "disconnected": 0, "probes": 0}
                # 为 real_http_capacity_stream_disconnect_and_recovery 准备 deadline 场景数据
                deadline = time.monotonic() + duration

                async def traffic(index: int) -> None:
                    """Mix complete streams, early disconnects and ordinary HTTP responses."""
                    # 为 traffic 准备 turn 场景数据
                    turn = 0
                    # 逐轮处理 deadline、time.monotonic，使 traffic 按声明的范围推进
                    while time.monotonic() < deadline:
                        # 为 traffic 准备 path 场景数据
                        path = "/r05/work" if (turn + index) % 3 == 0 else "/r05/stream"
                        # 把资源使用限定在 client.stream('GET', path) 内，退出时交还上下文管理器收尾
                        async with client.stream("GET", path) as response:
                            # 核对 response.status_code 满足 traffic 的预期契约
                            assert response.status_code in {200, 503}
                            # 依据 response.status_code 区分处理路径，保证 traffic 只执行适用分支
                            if response.status_code == 503:
                                # 核对 response.headers 满足 traffic 的预期契约
                                assert response.headers["retry-after"] == "1"
                                # 推进 counts['rejected'] 的累计状态，让后续判定包含本轮处理结果
                                counts["rejected"] += 1
                                # 等待 response.aread 完成 traffic 此阶段的边界操作
                                await response.aread()
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else:
                                # 推进 counts['ok'] 的累计状态，让后续判定包含本轮处理结果
                                counts["ok"] += 1
                                # 逐轮处理 response.aiter_bytes，使 traffic 按声明的范围推进
                                async for _ in response.aiter_bytes():
                                    # 依据 path.endswith、turn、index 区分处理路径，保证 traffic 只执行适用分支
                                    if path.endswith("stream") and (turn + index) % 3 == 1:
                                        # 推进 counts['disconnected'] 的累计状态，让后续判定包含本轮处理结果
                                        counts["disconnected"] += 1
                                        # 结束当前循环，继续执行循环后的步骤
                                        break
                        # 推进 turn 的累计状态，让后续判定包含本轮处理结果
                        turn += 1
                        # 等待 asyncio.sleep 完成 traffic 此阶段的边界操作
                        await asyncio.sleep(0.01)

                async def probes() -> None:
                    """Saturated traffic must not prevent liveness or readiness responses."""
                    # 逐轮处理 deadline、time.monotonic，使 probes 按声明的范围推进
                    while time.monotonic() < deadline:
                        # 逐轮处理 此处限定的输入，使 probes 按声明的范围推进
                        for path in ("/health/live", "/health/ready"):
                            # 核对 Await.status_code、client.get、path 满足 probes 的预期契约
                            assert (await client.get(path)).status_code == 200
                            # 推进 counts['probes'] 的累计状态，让后续判定包含本轮处理结果
                            counts["probes"] += 1
                        # 等待 asyncio.sleep 完成 probes 此阶段的边界操作
                        await asyncio.sleep(0.05)

                # 等待 asyncio.gather 完成 test_real_http_capacity_stream_disconnect_and_recovery 此阶段的边界操作
                await asyncio.gather(*(traffic(i) for i in range(8)), probes())
                # Client disconnect cleanup can complete just after the socket closes.
                async with asyncio.timeout(5):
                    # 逐轮处理 此处限定的输入，使 test_real_http_capacity_stream_disconnect_and_recovery 按声明的范围推进
                    while True:
                        # 保留 response 的实际执行结果，供 real_http_capacity_stream_disconnect_and_recovery 核对行为
                        response = await client.get("/r05/resources")
                        # 依据 response.status_code、response.json 区分处理路径，保证 test_real_http_capacity_stream_disconnect_and…
                        if response.status_code == 200 and response.json()["requests"]["active"] == 1:
                            # 为 real_http_capacity_stream_disconnect_and_recovery 准备 after 场景数据
                            after = response.json()
                            # 结束当前循环，继续执行循环后的步骤
                            break
                        # 等待 asyncio.sleep 完成 test_real_http_capacity_stream_disconnect_and_recovery 此阶段的边界操作
                        await asyncio.sleep(0.02)
                # 核对 after 满足 real_http_capacity_stream_disconnect_and_recovery 的预期契约
                assert after["requests"]["peak"] == 4 and after["requests"]["sse_active"] == 0
                # 核对 all、key、counts 满足 real_http_capacity_stream_disconnect_and_recovery 的预期契约
                assert all(counts[key] > 0 for key in counts)
                # 核对 counts、after 满足 real_http_capacity_stream_disconnect_and_recovery 的预期契约
                assert after["requests"]["rejected_total"] == counts["rejected"]
                # A broad regression ceiling detects accumulation in this fixed fixture only.
                rss_growth = after["rss_bytes"] - before["rss_bytes"]
                # 核对 rss_growth 满足 real_http_capacity_stream_disconnect_and_recovery 的预期契约
                assert rss_growth < 64 * 1024 * 1024
                # 为 real_http_capacity_stream_disconnect_and_recovery 准备 report 场景数据
                report = {
                    "seconds": duration,
                    "counts": counts,
                    "before": before,
                    "after": after,
                    "rss_growth_bytes": rss_growth,
                    "scope": "inert TCP middleware workload; not production sizing",
                }
                # 调用 BinOp.mkdir 完成 test_real_http_capacity_stream_disconnect_and_recovery 此阶段的边界操作
                (root / "var").mkdir(exist_ok=True)
                # 通过 BinOp.write_text 交付 test_real_http_capacity_stream_disconnect_and_recovery 的输出，使调用方或后续步骤取得结果
                (root / "var/r05-http-load.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Own and reap only this test's child, including assertion failures.
            process.terminate()
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 调用 process.wait 完成 test_real_http_capacity_stream_disconnect_and_recovery 此阶段的边界操作
                process.wait(timeout=10)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except subprocess.TimeoutExpired:
                # 完成 process.kill 的资源收尾，避免 test_real_http_capacity_stream_disconnect_and_recovery 结束后继续占用该资源
                process.kill()
                # 调用 process.wait 完成 test_real_http_capacity_stream_disconnect_and_recovery 此阶段的边界操作
                process.wait(timeout=10)
