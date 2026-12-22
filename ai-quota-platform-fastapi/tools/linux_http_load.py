"""对显式授权的 HTTPS 部署执行有界管理接口负载，不修改服务配置。"""

# 标准库负责受限凭据、时间预算、确定性负载与脱敏结果。
from __future__ import annotations

# 装配 argparse 依赖，使 linux_http_load 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 linux_http_load 使用标准接口完成其职责
import asyncio

# 装配 base64 依赖，使 linux_http_load 使用标准接口完成其职责
import base64

# 装配 Counter, deque 依赖，使 linux_http_load 使用标准接口完成其职责
from collections import Counter, deque

# 装配 Coroutine 依赖，使 linux_http_load 使用标准接口完成其职责
from collections.abc import Coroutine

# 装配 suppress 依赖，使 linux_http_load 使用标准接口完成其职责
from contextlib import suppress

# 装配 json 依赖，使 linux_http_load 使用标准接口完成其职责
import json

# 装配 math 依赖，使 linux_http_load 使用标准接口完成其职责
import math

# 装配 os 依赖，使 linux_http_load 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 linux_http_load 使用标准接口完成其职责
from pathlib import Path

# 装配 random 依赖，使 linux_http_load 使用标准接口完成其职责
import random

# 装配 ssl 依赖，使 linux_http_load 使用标准接口完成其职责
import ssl

# 装配 stat 依赖，使 linux_http_load 使用标准接口完成其职责
import stat

# 装配 time 依赖，使 linux_http_load 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 linux_http_load 使用标准接口完成其职责
from typing import Any

# 装配 urlsplit 依赖，使 linux_http_load 使用标准接口完成其职责
from urllib.parse import urlsplit

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx


# 仅记录分类和耗时，响应内容、身份及令牌永不进入结果。
PREFERENCE = "/api/v1/user/preferences/dashboard"


async def wait_until(target: float, deadline: float, stop: asyncio.Event) -> bool:
    """等待目标时刻，同时响应停止事件和阶段截止。"""
    # 等待结束只表示可再次检查，不允许截止后发起新请求。
    delay = min(target, deadline) - time.monotonic()
    # 依据 delay、stop.is_set 区分处理路径，保证 wait_until 只执行适用分支
    if delay > 0 and not stop.is_set():
        # 把资源使用限定在 suppress(TimeoutError) 内，退出时交还上下文管理器收尾
        with suppress(TimeoutError):
            # 等待 asyncio.wait_for 完成 wait_until 此阶段的边界操作
            await asyncio.wait_for(stop.wait(), delay)
    # 将 deadline、stop.is_set、time.monotonic 交还调用方，作为 wait_until 的处理结果
    return not stop.is_set() and time.monotonic() < deadline


def classify(status: int, body: Any, retry_after: str | None = None) -> str:
    """区分成功、业务错误和已验证的保护拒绝。"""
    # 保护分类必须核对稳定错误码，不能将代理 503 当应用准入。
    data = body.get("data") if isinstance(body, dict) else None
    # 保存 code 的阶段状态，供 classify 后续判断与输出复用
    code = data.get("error_code") if isinstance(data, dict) else None
    # 根据 status、code 识别可提前完成的路径，避免继续执行后续步骤
    if status == 429 and code == "COMMON_RATE_LIMITED":
        # 将 此分支约定的值 交还调用方，作为 classify 的处理结果
        return "rate_limited"
    # 根据 status、code、retry_after 识别可提前完成的路径，避免继续执行后续步骤
    if status == 503 and code == "REQUEST_CAPACITY_EXCEEDED" and retry_after == "1":
        # 将 此分支约定的值 交还调用方，作为 classify 的处理结果
        return "capacity_rejected"
    # 所选管理接口应返回明确成功 envelope，HTML 或不完整 JSON 均失败。
    if 200 <= status < 300 and isinstance(body, dict) and body.get("code") in (0, 200, 201):
        # 将 此分支约定的值 交还调用方，作为 classify 的处理结果
        return "success"
    # 将 status 交还调用方，作为 classify 的处理结果
    return "business_error" if 200 <= status < 300 else "http_error"


def percentile(values: list[float], percent: float) -> float | None:
    """使用 nearest-rank，避免小样本插值造成虚假精度。"""
    # 空类别不产生伪零延迟。
    if not values:
        # 将 此分支约定的值 交还调用方，作为 percentile 的处理结果
        return None
    # 经 sorted 取得 ordered，供 percentile 后续步骤使用
    ordered = sorted(values)
    # 将 round、ordered、max、math.ceil、percent 交还调用方，作为 percentile 的处理结果
    return round(ordered[max(0, math.ceil(len(ordered) * percent / 100) - 1)], 3)


class Pace:
    """在所有业务协程之间共享无突发的发起速率上限。"""

    # 定义函数 __init__，接收 self, rps
    def __init__(self, rps: float) -> None:
        # 串行预约发起时间，避免每客户端分别限制导致总量失控。
        self.interval = 1 / rps
        # 保存 self.next_at 的阶段状态，供 __init__ 后续判断与输出复用
        self.next_at = 0.0
        # 经 asyncio.Lock 取得 self.lock，供 __init__ 后续步骤使用
        self.lock = asyncio.Lock()

    async def wait(self, deadline: float, stop: asyncio.Event) -> bool:
        """在截止前领取时隙，停止时立即释放排队者。"""
        # 锁等待也受阶段总期限限制；停止唤醒持锁者后其余等待者立即退出。
        try:
            # 在 asyncio.timeout_at(deadline), self.lock 的协调范围内处理共享状态，避免未受控的并发交错
            async with asyncio.timeout_at(deadline), self.lock:
                # 根据 wait_until、self.next_at、deadline、stop 识别可提前完成的路径，避免继续执行后续步骤
                if not await wait_until(self.next_at, deadline, stop):
                    # 将 此分支约定的值 交还调用方，作为 wait 的处理结果
                    return False
                # 保存 self.next_at 的阶段状态，供 wait 后续判断与输出复用
                self.next_at = time.monotonic() + self.interval
                # 将 此分支约定的值 交还调用方，作为 wait 的处理结果
                return True
        # 捕获此处列出的异常，按该分支的规则处理失败
        except TimeoutError:
            # 将 此分支约定的值 交还调用方，作为 wait 的处理结果
            return False


class Session:
    """保留内存中的令牌，并在到期前轮换。"""

    # 定义函数 __init__，接收 self, client
    def __init__(self, client: httpx.AsyncClient) -> None:
        # 凭据不保存在对象中，登录后只保留会话所需令牌。
        self.client = client
        # 保存 self.token 的阶段状态，供 __init__ 后续判断与输出复用
        self.token = ""
        # 保存 self.refresh 的阶段状态，供 __init__ 后续判断与输出复用
        self.refresh = ""
        # 保存 self.expires 的阶段状态，供 __init__ 后续判断与输出复用
        self.expires = 0.0

    async def exchange(self, path: str, payload: dict[str, str]) -> None:
        """登录或刷新失败时只暴露阶段名与状态码。"""
        # 不把 httpx 异常或响应内容带到最终错误输出。
        response = await self.client.post(path, json=payload)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 经 response.json 取得 body，供 exchange 后续步骤使用
            body = response.json()
            # 保存 data 的阶段状态，供 exchange 后续判断与输出复用
            data = body["data"]
            # 用 classify、response.status_code、body 守住此处前置约束，不满足合法路径时立即拒绝继续
            if classify(response.status_code, body) != "success":
                # 终止 exchange 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError
            # 为 exchange 固定 (self.token, self.refresh) 的成员与顺序，后续处理以此集合为边界
            self.token, self.refresh = data["token"], data["refresh_token"]
            # 保存 encoded 的阶段状态，供 exchange 后续判断与输出复用
            encoded = self.token.split(".")[1]
            # 恢复 claims 的结构化输入，后续逻辑只处理解析后的数据形状
            claims = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
            # 经 float 取得 self.expires，供 exchange 后续步骤使用
            self.expires = float(claims["exp"])
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            # 终止 exchange 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError(f"authentication_failed_http_{response.status_code}") from exc

    async def renew(self, required_seconds: float = 90) -> None:
        """按阶段和周期安全余量刷新，而非每个业务请求刷新。"""
        # JWT 解码仅用于刷新排程，服务端仍独立验证签名。
        if self.expires - time.time() < required_seconds:
            # 等待 self.exchange 完成 renew 此阶段的边界操作
            await self.exchange("/api/v1/auth/refresh", {"refresh_token": self.refresh})

    def headers(self) -> dict[str, str]:
        """返回当前会话的请求头，仅在内存中使用。"""
        # 将 self.token 交还调用方，作为 headers 的处理结果
        return {"Authorization": f"Bearer {self.token}"}


class Load:
    """拥有停止条件、逐阶段统计和测试偏好恢复。"""

    # 定义函数 __init__，接收 self, args, client, probe
    def __init__(self, args: argparse.Namespace, client: httpx.AsyncClient, probe: httpx.AsyncClient) -> None:
        # 停止事件在业务协程和探针之间共享，采样使用固定种子。
        self.args, self.client, self.probe = args, client, probe
        # 为 __init__ 固定 (self.admin, self.writer) 的成员与顺序，后续处理以此集合为边界
        self.admin, self.writer = Session(client), Session(client)
        # 经 asyncio.Event 取得 self.stop，供 __init__ 后续步骤使用
        self.stop = asyncio.Event()
        # 保存 self.reason 的阶段状态，供 __init__ 后续判断与输出复用
        self.reason: str | None = None
        # 经 Pace 取得 self.pace，供 __init__ 后续步骤使用
        self.pace = Pace(args.max_rps)
        # 为 __init__ 固定 self.report 的成员与顺序，后续处理以此集合为边界
        self.report: dict[str, Any] = {
            "mode": args.mode,
            "seed": 20260923,
            "stages": [],
            "health": [],
            "scope": "HTTPS management APIs; bounded client workload; no provider capacity claim",
            "max_rps": args.max_rps,
            "preference_writes": args.enable_preference_writes,
            "started_at_unix": time.time(),
            "cleanup": "not_needed",
        }
        # 保存 self.original 的阶段状态，供 __init__ 后续判断与输出复用
        self.original: dict[str, Any] | None = None
        # 保存 self.saved 的阶段状态，供 __init__ 后续判断与输出复用
        self.saved = False

    def halt(self, reason: str) -> None:
        """保留最早的停止原因。"""
        # 后续连带故障不得覆盖首个故障。
        if not self.stop.is_set():
            # 保存 self.reason 的阶段状态，供 halt 后续判断与输出复用
            self.reason = reason
            # 调用 self.stop.set 完成 halt 此阶段的边界操作
            self.stop.set()

    def save(self) -> None:
        """在每阶段及退出时写脱敏检查点。"""
        # 原子替换避免中断留下半份 JSON。
        self.report["stop_reason"] = self.reason
        # 调用 self.args.output.parent.mkdir 完成 save 此阶段的边界操作
        self.args.output.parent.mkdir(parents=True, exist_ok=True)
        # 经 self.args.output.with_suffix 取得 temporary，供 save 后续步骤使用
        temporary = self.args.output.with_suffix(".tmp")
        # 通过 temporary.write_text 交付 save 的输出，使调用方或后续步骤取得结果
        temporary.write_text(json.dumps(self.report, ensure_ascii=False, indent=2), encoding="utf-8")
        # 调用 temporary.replace 完成 save 此阶段的边界操作
        temporary.replace(self.args.output)

    async def preference(self, method: str, value: Any = None) -> dict[str, Any]:
        """阶段外读写测试偏好，并要求完整成功响应。"""
        # 恢复不进入吞吐测量；先刷新避免长测后使用过期令牌。
        await self.writer.renew()
        # 异步调用完成后保留 response，供 preference 后续步骤使用
        response = await self.client.request(method, PREFERENCE, json=value, headers=self.writer.headers())
        # 经 response.json 取得 body，供 preference 后续步骤使用
        body = response.json()
        # 用 classify、response.status_code、body 守住此处前置约束，不满足合法路径时立即拒绝继续
        if classify(response.status_code, body) != "success":
            # 终止 preference 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("preference_setup_or_restore_failed")
        # 将 body 交还调用方，作为 preference 的处理结果
        return body["data"]

    async def critical(self, operation: Coroutine[Any, Any, Any]) -> Any:
        """保护有副作用的收尾，取消只延迟到有界操作完成后传播。"""

        # 独立任务拥有总期限，外层取消不能在远端写入尚未结束时启动恢复。
        async def bounded() -> Any:
            # 把资源使用限定在 asyncio.timeout(90) 内，退出时交还上下文管理器收尾
            async with asyncio.timeout(90):
                # 将 operation 交还调用方，作为 bounded 的处理结果
                return await operation

        # 经 asyncio.create_task 取得 task，供 critical 后续步骤使用
        task = asyncio.create_task(bounded())
        # 保存 interrupted 的阶段状态，供 critical 后续判断与输出复用
        interrupted = False
        # 逐轮处理 task.done，使 critical 按声明的范围推进
        while not task.done():
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 asyncio.shield 完成 critical 此阶段的边界操作
                await asyncio.shield(task)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except asyncio.CancelledError:
                # 首次 Ctrl+C 即使落在恢复内部也只标记，不取消恢复任务。
                interrupted = True
                # 保存 self.reason 的阶段状态，供 critical 后续判断与输出复用
                self.reason = self.reason or "interrupted"
        # 经 task.result 取得 result，供 critical 后续步骤使用
        result = task.result()
        # 用 interrupted 守住此处前置约束，不满足合法路径时立即拒绝继续
        if interrupted:
            # 终止 critical 此条失败路径，将异常交给调用方决定后续处理
            raise asyncio.CancelledError
        # 将 result 交还调用方，作为 critical 的处理结果
        return result

    async def finish(self, monitor: asyncio.Task[None] | None) -> None:
        """关闭监测并恢复偏好，任何退出路径都保存最终清理状态。"""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 恢复总期限独立于单次 HTTP 超时，超时必须显示为失败。
            async with asyncio.timeout(85):
                # 依据 monitor 区分处理路径，保证 finish 只执行适用分支
                if monitor:
                    # 调用 monitor.cancel 完成 finish 此阶段的边界操作
                    monitor.cancel()
                    # 等待 asyncio.gather 完成 finish 此阶段的边界操作
                    await asyncio.gather(monitor, return_exceptions=True)
                # 依据 self.saved 区分处理路径，保证 finish 只执行适用分支
                if self.saved:
                    # 等待 self.preference 完成 finish 此阶段的边界操作
                    await self.preference("DELETE" if self.original is None else "PUT", self.original)
                    # 异步调用完成后保留 restored，供 finish 后续步骤使用
                    restored = await self.preference("GET")
                    # 用 self.original、restored.get 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if restored.get("value") != self.original:
                        # 终止 finish 此条失败路径，将异常交给调用方决定后续处理
                        raise RuntimeError("preference_restore_verification_failed")
                    # 保存 self.report['cleanup'] 的阶段状态，供 finish 后续判断与输出复用
                    self.report["cleanup"] = "restored"
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (httpx.HTTPError, RuntimeError, ValueError, TimeoutError):
            # 保存 self.report['cleanup'] 的阶段状态，供 finish 后续判断与输出复用
            self.report["cleanup"] = "restore_failed"
            # 保存 self.reason 的阶段状态，供 finish 后续判断与输出复用
            self.reason = self.reason or "preference_restore_failed"
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 即使内部任务异常或超时也不得留下误导的 pending。
            if self.report["cleanup"] == "pending":
                # 保存 self.report['cleanup'] 的阶段状态，供 finish 后续判断与输出复用
                self.report["cleanup"] = "restore_failed"
                # 保存 self.reason 的阶段状态，供 finish 后续判断与输出复用
                self.reason = self.reason or "preference_restore_failed"
            # 经 time.time 取得 self.report['finished_at_unix']，供 finish 后续步骤使用
            self.report["finished_at_unix"] = time.time()
            # 调用 self.save 完成 finish 此阶段的边界操作
            self.save()

    async def watchdog(self) -> None:
        """独立连接每秒检查健康，并周期刷新会话。"""
        # 分别累计探针连续失败，记录仅含路径、状态及耗时。
        failures = Counter()
        # 保存 turn 的阶段状态，供 watchdog 后续判断与输出复用
        turn = 0
        # 逐轮处理 self.stop.is_set，使 watchdog 按声明的范围推进
        while not self.stop.is_set():
            # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            started = time.monotonic()
            # 逐轮处理 此处限定的输入，使 watchdog 按声明的范围推进
            for path in ("/health/live", "/health/ready"):
                # 探针耗时独立于业务请求统计。
                probe_started = time.monotonic()
                # 保存 status 的阶段状态，供 watchdog 后续判断与输出复用
                status = 0
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 异步调用完成后保留 response，供 watchdog 后续步骤使用
                    response = await self.probe.get(path)
                    # 保存 status 的阶段状态，供 watchdog 后续判断与输出复用
                    status = response.status_code
                # 捕获此处列出的异常，按该分支的规则处理失败
                except httpx.HTTPError:
                    # 此分支无需额外操作，保留合法的空语句体
                    pass
                # 保存 failures[path] 的阶段状态，供 watchdog 后续判断与输出复用
                failures[path] = 0 if status == 200 else failures[path] + 1
                # 通过 self.report[索引].append 维护 watchdog 的阶段集合，使后续成员处理基于最新状态
                self.report["health"].append(
                    {
                        "path": path,
                        "status": status,
                        "at": time.time(),
                        "ms": round((time.monotonic() - probe_started) * 1000, 3),
                    }
                )
                # 依据 self.args.health_failures、failures、path 区分处理路径，保证 watchdog 只执行适用分支
                if failures[path] >= self.args.health_failures:
                    # 调用 self.halt 完成 watchdog 此阶段的边界操作
                    self.halt("consecutive_health_failures")
            # 刷新失败立即停止，避免大量过期令牌污染业务误差。
            if turn % 30 == 0:
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 等待 self.admin.renew 完成 watchdog 此阶段的边界操作
                    await self.admin.renew()
                    # 依据 self.args.enable_preference_writes 区分处理路径，保证 watchdog 只执行适用分支
                    if self.args.enable_preference_writes:
                        # 等待 self.writer.renew 完成 watchdog 此阶段的边界操作
                        await self.writer.renew()
                # 捕获此处列出的异常，按该分支的规则处理失败
                except (httpx.HTTPError, RuntimeError):
                    # 调用 self.halt 完成 watchdog 此阶段的边界操作
                    self.halt("session_refresh_failed")
            # 推进 turn 的累计状态，让后续判定包含本轮处理结果
            turn += 1
            # 等待 asyncio.sleep 完成 watchdog 此阶段的边界操作
            await asyncio.sleep(max(0.0, 1 - (time.monotonic() - started)))

    async def stage(self, concurrency: int, seconds: float, phase: str) -> None:
        """执行有时间边界的阶段，按端点与分类独立统计。"""
        # 每阶段固定随机种子，保护拒绝延迟不混入成功分位数。
        started = time.monotonic()
        # 保存 deadline 的阶段状态，供 stage 后续判断与输出复用
        deadline = started + seconds
        # 为 stage 固定 records 的成员与顺序，后续处理以此集合为边界
        records: list[dict[str, Any]] = []
        # 经 deque 取得 recent，供 stage 后续步骤使用
        recent: deque[tuple[float, bool]] = deque()
        # 为 stage 固定 paths 的成员与顺序，后续处理以此集合为边界
        paths = [
            "/api/v1/auth/profile",
            "/api/v1/users?page=1&per_page=20",
            "/api/v1/enterprises",
            "/api/v1/dashboard/overview",
            PREFERENCE,
        ]
        # 依据 self.args.enterprise_id 区分处理路径，保证 stage 只执行适用分支
        if self.args.enterprise_id:
            # 推进 paths[3] 的累计状态，让后续判定包含本轮处理结果
            paths[3] += f"?enterprise_id={self.args.enterprise_id}"

        async def request(method: str, path: str, session: Session, payload: Any = None) -> None:
            """记录一次请求的完整响应耗时，屏蔽返回内容。"""
            # 发起前再次检查阶段期限，排队等待不计为服务延迟。
            if not await self.pace.wait(deadline, self.stop):
                # 在 request 此路径结束处理，避免落入后续不适用的操作
                return
            # 为 begin 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            begin = time.monotonic()
            # 为 request 固定 (status, category) 的成员与顺序，后续处理以此集合为边界
            status, category = 0, "transport_error"
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 异步调用完成后保留 response，供 request 后续步骤使用
                response = await self.client.request(method, path, headers=session.headers(), json=payload)
                # 保存 status 的阶段状态，供 request 后续判断与输出复用
                status = response.status_code
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 经 response.json 取得 body，供 request 后续步骤使用
                    body = response.json()
                # 捕获此处列出的异常，按该分支的规则处理失败
                except ValueError:
                    # 保存 body 的阶段状态，供 request 后续判断与输出复用
                    body = None
                # 经 classify 取得 category，供 request 后续步骤使用
                category = classify(status, body, response.headers.get("retry-after"))
            # 捕获此处列出的异常，按该分支的规则处理失败
            except httpx.HTTPError:
                # 此分支无需额外操作，保留合法的空语句体
                pass
            # 路径来自固定清单，样本不会包含用户输入或响应数据。
            now = time.monotonic()
            # 通过 records.append 维护 request 的阶段集合，使后续成员处理基于最新状态
            records.append(
                {
                    "endpoint": f"{method} {path.split('?')[0]}",
                    "status": status,
                    "category": category,
                    "ms": round((now - begin) * 1000, 3),
                }
            )
            # 保存 unexpected 的阶段状态，供 request 后续判断与输出复用
            unexpected = category not in {"success", "rate_limited", "capacity_rejected"}
            # 通过 recent.append 维护 request 的阶段集合，使后续成员处理基于最新状态
            recent.append((now, unexpected))
            # 逐轮处理 recent、now，使 request 按声明的范围推进
            while recent and recent[0][0] < now - 30:
                # 调用 recent.popleft 完成 request 此阶段的边界操作
                recent.popleft()
            # 依据 self.args.error_rate、len、recent、sum、item 区分处理路径，保证 request 只执行适用分支
            if len(recent) >= 20 and sum(item[1] for item in recent) / len(recent) > self.args.error_rate:
                # 调用 self.halt 完成 request 此阶段的边界操作
                self.halt("unexpected_error_rate_exceeded")

        async def reader(index: int) -> None:
            """每个读客户端最多一个在途请求。"""
            # 经 random.Random 取得 rng，供 reader 后续步骤使用
            rng = random.Random(20260923 + index)
            # 逐轮处理 deadline、self.stop.is_set、time.monotonic，使 reader 按声明的范围推进
            while not self.stop.is_set() and time.monotonic() < deadline:
                # 等待 request 完成 reader 此阶段的边界操作
                await request("GET", rng.choice(paths), self.admin)

        async def writer() -> None:
            """仅一个串行写客户端，避免同一偏好行竞争。"""
            # 保存 sequence 的阶段状态，供 writer 后续判断与输出复用
            sequence = 0
            # 逐轮处理 deadline、self.stop.is_set、time.monotonic，使 writer 按声明的范围推进
            while not self.stop.is_set() and time.monotonic() < deadline:
                # 为 begin 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                begin = time.monotonic()
                # 等待 request 完成 writer 此阶段的边界操作
                await request("PUT", PREFERENCE, self.writer, {"load_test": {"seed": 20260923, "sequence": sequence}})
                # 推进 sequence 的累计状态，让后续判定包含本轮处理结果
                sequence += 1
                # 等待 wait_until 完成 writer 此阶段的边界操作
                await wait_until(begin + 1 / self.args.write_rps, deadline, self.stop)

        # 退出/取消时显式等待子协程结束，避免恢复偏好后仍有在途写。
        tasks = [asyncio.create_task(reader(index)) for index in range(concurrency)]
        # 依据 self.args.enable_preference_writes 区分处理路径，保证 stage 只执行适用分支
        if self.args.enable_preference_writes:
            # 通过 tasks.append 维护 stage 的阶段集合，使后续成员处理基于最新状态
            tasks.append(asyncio.create_task(writer()))
        # 经 asyncio.gather 取得 group，供 stage 后续步骤使用
        group = asyncio.gather(*tasks)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.shield 完成 stage 此阶段的边界操作
            await asyncio.shield(group)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except asyncio.CancelledError:
            # 第一次 Ctrl+C 停止发起并等待有界在途请求，随后才恢复偏好。
            self.halt("interrupted")
            # 求值 await group
            await group
            # 终止 stage 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 保存 elapsed 的阶段状态，供 stage 后续判断与输出复用
            elapsed = time.monotonic() - started
            # 为 stage 固定 groups 的成员与顺序，后续处理以此集合为边界
            groups: dict[str, Any] = {}
            # 逐轮处理 sorted、record、records，使 stage 按声明的范围推进
            for endpoint in sorted({record["endpoint"] for record in records}):
                # 按此处筛选与映射规则准备 selected，限定后续处理的数据范围
                selected = [record for record in records if record["endpoint"] == endpoint]
                # 为 stage 固定 categories 的成员与顺序，后续处理以此集合为边界
                categories = {}
                # 逐轮处理 sorted、record、selected，使 stage 按声明的范围推进
                for category in sorted({record["category"] for record in selected}):
                    # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
                    values = [record["ms"] for record in selected if record["category"] == category]
                    # 为 stage 固定 categories[category] 的成员与顺序，后续处理以此集合为边界
                    categories[category] = {
                        "count": len(values),
                        "p50_ms": percentile(values, 50),
                        "p95_ms": percentile(values, 95),
                        "p99_ms": percentile(values, 99),
                    }
                # 保存 groups[endpoint] 的阶段状态，供 stage 后续判断与输出复用
                groups[endpoint] = categories
            # 限制样本数量并固定抽样；完整记录只在本阶段内存存在。
            counts = Counter(record["category"] for record in records)
            # 经 random.Random(…).sample 取得 samples，供 stage 后续步骤使用
            samples = random.Random(20260923).sample(records, min(100, len(records)))
            # 通过 self.report[索引].append 维护 stage 的阶段集合，使后续成员处理基于最新状态
            self.report["stages"].append(
                {
                    "phase": phase,
                    "read_concurrency": concurrency,
                    "write_concurrency": int(self.args.enable_preference_writes),
                    "planned_seconds": seconds,
                    "elapsed_seconds": elapsed,
                    "counts": dict(counts),
                    "http_status_counts": dict(Counter(str(record["status"]) for record in records)),
                    "completed_rps": len(records) / max(elapsed, 0.001),
                    "successful_rps": counts["success"] / max(elapsed, 0.001),
                    "endpoints": groups,
                    "samples": samples,
                }
            )
            # 调用 self.save 完成 stage 此阶段的边界操作
            self.save()

    async def run(self, credentials: dict[str, Any]) -> None:
        """先真实登录，执行阶段，最后恢复偏好与关闭监测。"""
        # 登录发生在测量外；不创建任何真实凭据或用户。
        monitor = None
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 self.admin.exchange 完成 run 此阶段的边界操作
            await self.admin.exchange("/api/v1/auth/login", credentials["admin"])
            # 依据 self.args.enable_preference_writes 区分处理路径，保证 run 只执行适用分支
            if self.args.enable_preference_writes:
                # 等待 self.writer.exchange 完成 run 此阶段的边界操作
                await self.writer.exchange("/api/v1/auth/login", credentials["writer"])
                # 异步调用完成后保留 data，供 run 后续步骤使用
                data = await self.preference("GET")
                # 经 data.get 取得 self.original，供 run 后续步骤使用
                self.original = data.get("value")
                # 保存 self.saved 的阶段状态，供 run 后续判断与输出复用
                self.saved = True
                # 保存 self.report['cleanup'] 的阶段状态，供 run 后续判断与输出复用
                self.report["cleanup"] = "pending"
                # 等待 self.critical 完成 run 此阶段的边界操作
                await self.critical(self.preference("PUT", {"load_test": {"seed": 20260923}}))
            # 经 asyncio.create_task 取得 monitor，供 run 后续步骤使用
            monitor = asyncio.create_task(self.watchdog())
            # 逐轮处理 self.args.concurrency，使 run 按声明的范围推进
            for concurrency in self.args.concurrency:
                # 每档单独保存热身和恢复，避免混入正式测量。
                for phase, seconds in (
                    ("warmup", self.args.warmup_seconds),
                    ("measurement", self.args.duration_seconds),
                ):
                    # 依据 seconds、self.stop.is_set 区分处理路径，保证 run 只执行适用分支
                    if not self.stop.is_set() and seconds:
                        # 等待 self.stage 完成 run 此阶段的边界操作
                        await self.stage(concurrency, seconds, phase)
                # 依据 self.stop.is_set 区分处理路径，保证 run 只执行适用分支
                if self.stop.is_set():
                    # 结束当前循环，继续执行循环后的步骤
                    break
                # 恢复期保持探针运行，发生停止条件立即结束等待。
                with suppress(TimeoutError):
                    # 等待 asyncio.wait_for 完成 run 此阶段的边界操作
                    await asyncio.wait_for(self.stop.wait(), timeout=self.args.recovery_seconds)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Ctrl+C 取消业务后仍尝试恢复；恢复失败必须在报告中可见。
            self.stop.set()
            # 等待 self.critical 完成 run 此阶段的边界操作
            await self.critical(self.finish(monitor))


def arguments() -> argparse.Namespace:
    """解析受控实验参数并拒绝不安全输入。"""
    # 参数显式区分保护、容量和稳定性标签，不自动修改服务限额。
    parser = argparse.ArgumentParser(description=__doc__)
    # 逐轮处理 此处限定的输入，使 arguments 按声明的范围推进
    for name in ("base-url", "ca-file", "auth-file", "output"):
        # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
        parser.add_argument(f"--{name}", required=True, type=str if name == "base-url" else Path)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--mode", choices=("protection", "capacity", "soak"), required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--concurrency", default="1,5,10,20,40")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--warmup-seconds", type=float, default=15)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--duration-seconds", type=float, default=120)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--recovery-seconds", type=float, default=30)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--max-rps", type=float, default=100)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--write-rps", type=float, default=5)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--enable-preference-writes", action="store_true")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--enterprise-id", type=int)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--error-rate", type=float, default=0.01)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--health-failures", type=int, default=3)
    # 经 parser.parse_args 取得 args，供 arguments 后续步骤使用
    args = parser.parse_args()
    # 强制校验证书且禁止 URL 内凭据、query 或重定向到其他站点。
    url = urlsplit(args.base_url)
    # 依据 url.username、url.password、url.query、url.fragment、url.scheme 区分处理路径，保证 arguments 只执行适用分支
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.path not in ("", "/")
    ):
        # 记录 arguments 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("base-url must be a bare HTTPS origin")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 按此处筛选与映射规则准备 args.concurrency，限定后续处理的数据范围
        args.concurrency = [int(value) for value in args.concurrency.split(",")]
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError:
        # 记录 arguments 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("invalid concurrency list")
    # 依据 args.concurrency、any、value 区分处理路径，保证 arguments 只执行适用分支
    if not args.concurrency or any(value < 1 or value > 100 for value in args.concurrency):
        # 记录 arguments 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("concurrency must be between 1 and 100")
    # 依据 args.max_rps、args.write_rps、args.error_rate 区分处理路径，保证 arguments 只执行适用分支
    if not 0 < args.max_rps <= 100 or not 0 < args.write_rps <= 5 or not 0 < args.error_rate <= 1:
        # 记录 arguments 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("invalid rate bounds")
    # 依据 args.health_failures、args.duration_seconds、args.warmup_seconds、a… 区分处理路径，保证 arguments 只执行适用分支
    if (
        not 0 < args.duration_seconds <= 3600
        or not 0 <= args.warmup_seconds <= 300
        or not 0 <= args.recovery_seconds <= 300
        or args.health_failures < 1
    ):
        # 记录 arguments 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("invalid duration or health threshold")
    # 限制输出目录，杜绝将报告误写为源码或凭据文件。
    allowed = Path(__file__).resolve().parents[1] / "var" / "local-hardening"
    # 经 args.output.resolve 取得 args.output，供 arguments 后续步骤使用
    args.output = args.output.resolve()
    # 依据 args.output.suffix、args.output.is_relative_to、allowed.resolve 区分处理路径，保证 arguments 只执行适用分支
    if not args.output.is_relative_to(allowed.resolve()) or args.output.suffix != ".json":
        # 记录 arguments 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("output must be a .json file beneath backend/var/local-hardening")
    # 输出和原子写临时文件都不能覆盖凭据或 CA。
    protected = {args.auth_file.resolve(), args.ca_file.resolve()}
    # 依据 args.output、protected、args.output.with_suffix 区分处理路径，保证 arguments 只执行适用分支
    if args.output in protected or args.output.with_suffix(".tmp") in protected:
        # 记录 arguments 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("output overlaps protected input")
    # 将 args 交还调用方，作为 arguments 的处理结果
    return args


async def execute(args: argparse.Namespace) -> int:
    """受限读取凭据，并拥有所有 HTTP 客户端生命周期。"""
    # POSIX 拒绝组/其他用户可读的凭据；Windows 无法验证 ACL，拒绝执行。
    metadata = args.auth_file.stat()
    # 用 os.name、metadata.st_uid、stat.S_ISREG、metadata.st_mode、stat.S_IMO… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (
        os.name != "posix"
        or not stat.S_ISREG(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) & 0o077
        or metadata.st_uid != os.geteuid()
    ):
        # 终止 execute 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("auth_file_requires_posix_private_permissions")
    # 恢复 credentials 的结构化输入，后续逻辑只处理解析后的数据形状
    credentials = json.loads(args.auth_file.read_text(encoding="utf-8"))
    # 逐轮处理 args.enable_preference_writes，使 execute 按声明的范围推进
    for role in ("admin", "writer") if args.enable_preference_writes else ("admin",):
        # 用 any、isinstance、dict、credentials.get、role 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not isinstance(credentials.get(role), dict) or any(
            not isinstance(credentials[role].get(key), str) or not credentials[role][key]
            for key in ("username", "password")
        ):
            # 终止 execute 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("invalid_auth_file_shape")
        # 按此处筛选与映射规则准备 credentials[role]，限定后续处理的数据范围
        credentials[role] = {key: credentials[role][key] for key in ("username", "password")}
    # 不信任环境代理，避免内网认证流量意外经过外部代理。
    tls = ssl.create_default_context(cafile=str(args.ca_file))
    # 把资源使用限定在 httpx.AsyncClient(base_url=args.base_url, verify=…, httpx.AsyncClient(base_url=args.base_url, verify=… 内…
    async with (
        httpx.AsyncClient(
            base_url=args.base_url,
            verify=tls,
            trust_env=False,
            timeout=15,
            limits=httpx.Limits(max_connections=max(args.concurrency) + 5),
        ) as client,
        httpx.AsyncClient(base_url=args.base_url, verify=tls, trust_env=False, timeout=3) as probe,
    ):
        # 经 Load 取得 load，供 execute 后续步骤使用
        load = Load(args, client, probe)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 load.run 完成 execute 此阶段的边界操作
            await load.run(credentials)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except asyncio.CancelledError:
            # 保存 load.reason 的阶段状态，供 execute 后续判断与输出复用
            load.reason = load.reason or "interrupted"
            # 调用 load.save 完成 execute 此阶段的边界操作
            load.save()
            # 终止 execute 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception:
            # 不打印异常文本，因为第三方异常可能带请求参数。
            load.reason = load.reason or "execution_failed"
            # 调用 load.save 完成 execute 此阶段的边界操作
            load.save()
            # 将 此分支约定的值 交还调用方，作为 execute 的处理结果
            return 1
        # 将 load.reason 交还调用方，作为 execute 的处理结果
        return 1 if load.reason else 0


# 依据 __name__ 区分处理路径，保证 linux_http_load 只执行适用分支
if __name__ == "__main__":
    # 只打印稳定分类，永不回显异常和凭据文件内容。
    try:
        # 终止 linux_http_load 此条失败路径，将异常交给调用方决定后续处理
        raise SystemExit(asyncio.run(execute(arguments())))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except KeyboardInterrupt:
        # 终止 linux_http_load 此条失败路径，将异常交给调用方决定后续处理
        raise SystemExit(130) from None
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception:
        # 通过 print 交付 linux_http_load 的输出，使调用方或后续步骤取得结果
        print("load tool failed: check configuration and redacted output")
        # 终止 linux_http_load 此条失败路径，将异常交给调用方决定后续处理
        raise SystemExit(1) from None
