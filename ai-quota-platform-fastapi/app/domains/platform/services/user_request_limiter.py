"""Atomic per-user request-rate and concurrency enforcement for the gateway.

网关按用户实施的请求速率与并发限制。
规则来自 User.requests_per_minute / User.max_concurrency；任一值 <= 0 表示该项豁免。
调用方：accounting/gateway.py 与 gateway_admission.py 在代理请求准入时 acquire，
流式结束时 release，长连接心跳时 renew。
Redis Lua 原子扣减；不可用、异常返回或租约丢失时明确拒绝，不回退进程内计数。
"""

# 模块说明：实现 user_request_limiter 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass 依赖，使 user_request_limiter 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 logging 依赖，使 user_request_limiter 使用标准接口完成其职责
import logging

# 装配 secrets 依赖，使 user_request_limiter 使用标准接口完成其职责
import secrets

# 装配 threading 依赖，使 user_request_limiter 使用标准接口完成其职责
import threading

# 装配 time 依赖，使 user_request_limiter 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 user_request_limiter 使用标准接口完成其职责
from typing import Any

# 并发槽位的回收周期来自配置，仍由持续心跳续期。
from app.core.config import settings


# 原子脚本：先按分钟窗口 INCR 速率键，再 ZSET 登记并发租约。
# 返回 {0,0} 成功；{1,retry_ms} 超速率；{2,0} 超并发。
# 速率键 TTL 固定 60s；并发键 TTL 取租约剩余时间。
_ACQUIRE_SCRIPT = """
local rate_key = KEYS[1]
local concurrency_key = KEYS[2]
local requests_per_minute = tonumber(ARGV[1])
local max_concurrency = tonumber(ARGV[2])
local now_ms = tonumber(ARGV[3])
local lease_expires_ms = tonumber(ARGV[4])
local lease_token = ARGV[5]

if requests_per_minute > 0 then
    local current = redis.call('INCR', rate_key)
    if current == 1 then
        redis.call('PEXPIRE', rate_key, 60000)
    end
    if current > requests_per_minute then
        local retry_after_ms = redis.call('PTTL', rate_key)
        return {1, retry_after_ms}
    end
end

if max_concurrency > 0 then
    redis.call('ZREMRANGEBYSCORE', concurrency_key, '-inf', now_ms)
    if redis.call('ZCARD', concurrency_key) >= max_concurrency then
        return {2, 0}
    end
    redis.call('ZADD', concurrency_key, lease_expires_ms, lease_token)
    redis.call('PEXPIRE', concurrency_key, lease_expires_ms - now_ms)
end

return {0, 0}
"""

# 按 token 从并发 ZSET 删除租约，请求结束时调用。
_RELEASE_SCRIPT = """
return redis.call('ZREM', KEYS[1], ARGV[1])
"""

# 仅当 token 仍在 ZSET 中时续期，避免复活已释放或不存在的租约。
_RENEW_SCRIPT = """
local score = redis.call('ZSCORE', KEYS[1], ARGV[1])
if score and tonumber(score) > tonumber(ARGV[4]) then
    redis.call('ZADD', KEYS[1], ARGV[2], ARGV[1])
    redis.call('PEXPIRE', KEYS[1], ARGV[3])
    return 1
end
redis.call('ZREM', KEYS[1], ARGV[1])
return 0
"""


# 业务意图：用户每分钟请求数超限。
class UserRateLimitExceededError(Exception):
    """用户每分钟请求数超限。

    retry_after 供网关写入 Retry-After，至少 1 秒。
    """

    # 业务意图：保存重试等待秒数。
    def __init__(self, retry_after: int = 60) -> None:
        """保存重试等待秒数。

        Args:
            retry_after: 建议客户端等待秒数，会被抬升到至少 1。
        """
        # 调用 max 获取 self.retry_after，供后续业务分支继续处理。
        self.retry_after = max(1, retry_after)
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__("user request rate limit exceeded")


# 业务意图：用户并发租约数已达上限。
class UserConcurrencyExceededError(Exception):
    """用户并发租约数已达上限。"""

    # 执行当前业务语句，保持流程状态和副作用可追踪。
    pass


# Redis 故障与租约丢失必须和实际限额耗尽分别报告。
class UserLimitBackendUnavailableError(Exception):
    """The shared limiter cannot establish or retain a valid distributed lease."""


# 业务意图：一次成功 acquire 持有的租约。
@dataclass(frozen=True)
class UserRequestLease:
    """一次成功 acquire 持有的租约。

    token 为空表示该项未启用并发限制；backend 为 redis / none。
    """

    # 准备 user_id，作为当前流程的中间状态或输出数据。
    user_id: int
    # 准备 token，作为当前流程的中间状态或输出数据。
    token: str | None
    # 准备 backend，作为当前流程的中间状态或输出数据。
    backend: str


# 只有共享后端能够维持跨 worker 的用户总限额。
class UserRequestLimiter:
    """Enforce user limits through Redis; failures never create local allowances."""

    def __init__(self, redis: Any | None, *, lease_ttl_seconds: int | None = None) -> None:
        """Retain the shared backend and the established minimum lease lifetime."""
        # 保留原租约下限和 Redis 键格式，滚动更换代码不产生第二套限额。
        self.redis = redis
        # 显式注入仍保持既有一分钟下界；生产默认读取统一配置。
        self.lease_ttl_seconds = max(
            60, settings.USER_REQUEST_LEASE_TTL_SECONDS if lease_ttl_seconds is None else lease_ttl_seconds
        )

    async def _eval(self, script: str, *arguments: Any) -> Any:
        """Translate backend errors without leaking connection details to clients."""
        # 未装配 Redis 也不能默认为不限流；取消信号保留原有传播。
        if self.redis is None:
            # 终止 _eval 此条失败路径，将异常交给调用方决定后续处理
            raise UserLimitBackendUnavailableError("shared user limiter unavailable")
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将 self.redis.eval、script、arguments 交还调用方，作为 _eval 的处理结果
            return await self.redis.eval(script, *arguments)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception as error:
            # 终止 _eval 此条失败路径，将异常交给调用方决定后续处理
            raise UserLimitBackendUnavailableError("shared user limiter unavailable") from error

    async def acquire(
        self, *, user_id: int, requests_per_minute: int, max_concurrency: int
    ) -> UserRequestLease:
        """Atomically admit a request, rejecting unavailable or malformed results."""
        # 用户配置明确豁免两项限制时才跳过后端，不添加任何故障豁免。
        if requests_per_minute <= 0 and max_concurrency <= 0:
            # 将 UserRequestLease、user_id 交还调用方，作为 acquire 的处理结果
            return UserRequestLease(user_id=user_id, token=None, backend="none")
        # 保存 token 的阶段状态，供 acquire 后续判断与输出复用
        token = secrets.token_urlsafe(24) if max_concurrency > 0 else None
        # 经 int 取得 now_ms，供 acquire 后续步骤使用
        now_ms = int(time.time() * 1000)
        # 异步调用完成后保留 result，供 acquire 后续步骤使用
        result = await self._eval(
            _ACQUIRE_SCRIPT, 2, self._rate_key(user_id), self._concurrency_key(user_id),
            requests_per_minute, max_concurrency, now_ms,
            now_ms + self.lease_ttl_seconds * 1000, token or "",
        )
        # 只接受脚本声明的完整返回值；未知码、布尔值和损坏数据不能放行。
        if (
            not isinstance(result, (list, tuple)) or len(result) != 2
            or any(type(value) is not int for value in result)
            or result[0] not in (0, 1, 2)
            or (result[0] in (0, 2) and result[1] != 0)
        ):
            # 终止 acquire 此条失败路径，将异常交给调用方决定后续处理
            raise UserLimitBackendUnavailableError("invalid shared user limiter reply")
        # 用 result 守住此处前置约束，不满足合法路径时立即拒绝继续
        if result[0] == 1:
            # 终止 acquire 此条失败路径，将异常交给调用方决定后续处理
            raise UserRateLimitExceededError((max(0, result[1]) + 999) // 1000)
        # 用 result 守住此处前置约束，不满足合法路径时立即拒绝继续
        if result[0] == 2:
            # 终止 acquire 此条失败路径，将异常交给调用方决定后续处理
            raise UserConcurrencyExceededError("user concurrency limit exceeded")
        # 将 UserRequestLease、user_id、token 交还调用方，作为 acquire 的处理结果
        return UserRequestLease(user_id=user_id, token=token, backend="redis")

    async def release(self, lease: UserRequestLease | None) -> None:
        """Best-effort cleanup must not replace accounting or request outcomes."""
        # 释放失败不伪造本地成功记录；远端残余槽位由原有 TTL 到期回收。
        if lease is None or lease.token is None:
            # 在 release 此路径结束处理，避免落入后续不适用的操作
            return
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 self._eval 完成 release 此阶段的边界操作
            await self._eval(_RELEASE_SCRIPT, 1, self._concurrency_key(lease.user_id), lease.token)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except UserLimitBackendUnavailableError:
            # 记录 release 此路径的可观察结果，供问题定位与运行追踪使用
            logging.getLogger(__name__).warning("Shared user lease release unavailable; awaiting remote expiry")

    async def renew(self, lease: UserRequestLease | None) -> None:
        """Propagate failure to the existing heartbeat/unknown-usage recovery path."""
        # 已失去的租约不得复活；续租失败交给请求生命周期中止上游并保存责任。
        if lease is None or lease.token is None:
            # 在 renew 此路径结束处理，避免落入后续不适用的操作
            return
        # 经 int 取得 now_ms，供 renew 后续步骤使用
        now_ms = int(time.time() * 1000)
        # 异步调用完成后保留 result，供 renew 后续步骤使用
        result = await self._eval(
            _RENEW_SCRIPT, 1, self._concurrency_key(lease.user_id), lease.token,
            now_ms + self.lease_ttl_seconds * 1000, self.lease_ttl_seconds * 1000, now_ms,
        )
        # 用 int、result、type 守住此处前置约束，不满足合法路径时立即拒绝继续
        if type(result) is not int or result != 1:
            # 终止 renew 此条失败路径，将异常交给调用方决定后续处理
            raise UserLimitBackendUnavailableError("shared user lease was lost")

    # 业务意图：速率缓存键：gateway:user:{user_id}:rpm，TTL 60 秒。
    @staticmethod
    def _rate_key(user_id: int) -> str:
        """速率缓存键：gateway:user:{user_id}:rpm，TTL 60 秒。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"gateway:user:{user_id}:rpm"

    # 业务意图：并发缓存键：gateway:user:{user_id}:concurrency，ZSET score 为过期毫秒。
    @staticmethod
    def _concurrency_key(user_id: int) -> str:
        """并发缓存键：gateway:user:{user_id}:concurrency，ZSET score 为过期毫秒。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"gateway:user:{user_id}:concurrency"


# 进程级单例只复用客户端装配；限额状态全部保存在 Redis。
_shared_limiter: UserRequestLimiter | None = None
# 调用 Lock 获取 _shared_limiter_lock，供后续业务分支继续处理。
_shared_limiter_lock = threading.Lock()


# 复用限流服务并更新后端句柄，故障不创建独立计数器。
def get_user_request_limiter(redis: Any | None) -> UserRequestLimiter:
    """Return the shared limiter service without any process-local fallback state."""
    # 明确当前作用域对外部状态的读写边界。
    global _shared_limiter
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with _shared_limiter_lock:
        # 根据 _shared_limiter is None 选择对应业务分支。
        if _shared_limiter is None:
            # 调用 UserRequestLimiter 获取 _shared_limiter，供后续业务分支继续处理。
            _shared_limiter = UserRequestLimiter(redis)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 _shared_limiter.redis，作为当前流程的中间状态或输出数据。
            _shared_limiter.redis = redis
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _shared_limiter


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "UserConcurrencyExceededError",
    "UserLimitBackendUnavailableError",
    "UserRateLimitExceededError",
    "UserRequestLease",
    "UserRequestLimiter",
    "get_user_request_limiter",
]
