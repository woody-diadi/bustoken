"""Bounded Redis waiting tickets and cancellable account-slot polling.

提供按企业作用域和账户隔离的有界等待票据，以及支持超时、取消和退避的槽位获取轮询。
Redis Lua 脚本负责票据的入队、容量检查和版本围栏；宿主 Python 负责校验参数、解释脚本回复，
并在轮询结束后尝试注销票据。
"""

# 模块说明：实现 waiting 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 waiting 使用标准接口完成其职责
import asyncio

# 装配 Awaitable, Callable, Sequence 依赖，使 waiting 使用标准接口完成其职责
from collections.abc import Awaitable, Callable, Sequence

# 装配 dataclass 依赖，使 waiting 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime, timedelta 依赖，使 waiting 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 waiting 使用标准接口完成其职责
import hashlib

# 装配 math 依赖，使 waiting 使用标准接口完成其职责
import math

# 装配 random 依赖，使 waiting 使用标准接口完成其职责
import random

# 装配 secrets 依赖，使 waiting 使用标准接口完成其职责
import secrets

# 装配 time 依赖，使 waiting 使用标准接口完成其职责
import time

# 装配 Protocol, TypeVar 依赖，使 waiting 使用标准接口完成其职责
from typing import Protocol, TypeVar

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    positive_id,
    safe_code,
    scope_key,
    utc_datetime,
)

# 复用共享边界 app.utils.redis_protocol，避免在本模块复制其规则
from app.utils.redis_protocol import duration_ms as _duration_ms

# 复用共享边界 app.utils.redis_protocol，避免在本模块复制其规则
from app.utils.redis_protocol import duration_seconds as _duration_seconds

# 复用共享边界 app.utils.redis_protocol，避免在本模块复制其规则
from app.utils.redis_protocol import reply_int, reply_text

# 复用共享边界 app.utils.validation，避免在本模块复制其规则
from app.utils.validation import nonnegative_int as _nonnegative_int


# 调用 datetime 获取 _EPOCH，供后续业务分支继续处理。
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
# 准备 _DEFAULT_KEY_PREFIX，作为当前流程的中间状态或输出数据。
_DEFAULT_KEY_PREFIX = "bustoken:supply:wait"
# 队列键清理宽限（5 分钟）：最后一个票据到期后，队列相关键再存活 5 分钟供
# 观测，随后被清理，避免空闲队列键无限残留。取值依据：远大于单个票据 TTL，
# 保证清理不会误删仍在排队的票据。
_DEFAULT_CLEANUP_GRACE = timedelta(minutes=5)
# 票据 TTL 宽限（5 秒）：join 时按“剩余总超时 + 5 秒”设置票据过期，保证票据
# 至少活到调用方的最终超时点，避免“还剩最后一轮尝试时票据已过期”。
_DEFAULT_TICKET_GRACE = timedelta(seconds=5)
# 轮询退避参数（业务含义见 AccountSlotWaiter）：首轮 0.1 秒（尽快抢到刚释放
# 的槽位），按 1.5 倍递增，封顶 2 秒——既给并发竞争者让路，又保证不会无节
# 制放大轮询频率打爆下游。
_INITIAL_DELAY_SECONDS = 0.1
# 准备 _BACKOFF_MULTIPLIER，作为当前流程的中间状态或输出数据。
_BACKOFF_MULTIPLIER = 1.5
# 准备 _MAX_DELAY_SECONDS，作为当前流程的中间状态或输出数据。
_MAX_DELAY_SECONDS = 2.0


# 以下原始字符串是交给 Redis 执行的 Lua 入队脚本；本批保持脚本正文及其中的 Lua 控制流原样，
# 仅在宿主 Python 代码旁说明其输入、输出和清理责任。
_JOIN_SCRIPT = r"""
-- 原子入队（临界区 = 整个脚本，Redis 单线程保证互斥）：
-- 1) 清过期票据（ZSET 分数即过期时间，过期成员同步从 owners 哈希删除）；
-- 2) 同 ticket_id 重入做 owner 围栏校验并刷新 TTL（REPLAYED）；
-- 3) 容量上界 max_waiters：满则返回最早到期票据时刻作为 retry_at（FULL），
--    调用方据此退避，而不是无限等待；
-- 4) INCR fence 计数器生成单调版本号，供取消时的围栏校验。
-- 关键点：判断“已满”与“插入”同脚本原子完成——拆成两条命令会在并发下超卖
-- 队列容量。Redis 不可用时由 _eval 抛 AccountWaitQueueBackendUnavailableError。
local function redis_now_ms()
    local value = redis.call("TIME")
    return (tonumber(value[1]) * 1000) + math.floor(tonumber(value[2]) / 1000)
end

local function purge_expired(now_ms)
    local expired = redis.call("ZRANGEBYSCORE", KEYS[1], "-inf", now_ms)
    for _, ticket_id in ipairs(expired) do
        redis.call("HDEL", KEYS[2], ticket_id)
    end
    if #expired > 0 then
        redis.call("ZREMRANGEBYSCORE", KEYS[1], "-inf", now_ms)
    end
end

local function decode_ticket(payload)
    if not payload then
        return nil
    end
    local owner_id, version, expires_at_ms = string.match(
        payload,
        "^([^|]+)|(%d+)|(%d+)$"
    )
    if not owner_id then
        return nil
    end
    return owner_id, tonumber(version), tonumber(expires_at_ms)
end

local function refresh_key_ttl(grace_ms)
    local latest = redis.call("ZREVRANGE", KEYS[1], 0, 0, "WITHSCORES")
    if #latest == 0 then
        redis.call("DEL", KEYS[1])
        redis.call("DEL", KEYS[2])
        redis.call("PEXPIRE", KEYS[3], grace_ms)
        return
    end
    local delete_at_ms = math.floor(tonumber(latest[2])) + grace_ms
    redis.call("PEXPIREAT", KEYS[1], delete_at_ms)
    redis.call("PEXPIREAT", KEYS[2], delete_at_ms)
    redis.call("PEXPIREAT", KEYS[3], delete_at_ms)
end

local ticket_id = ARGV[1]
local owner_id = ARGV[2]
local max_waiters = tonumber(ARGV[3])
local ticket_ttl_ms = tonumber(ARGV[4])
local cleanup_grace_ms = tonumber(ARGV[5])
if not max_waiters or max_waiters < 1 or
   not ticket_ttl_ms or ticket_ttl_ms < 1 or
   not cleanup_grace_ms or cleanup_grace_ms < 1 then
    return {"CORRUPT"}
end

local now_ms = redis_now_ms()
purge_expired(now_ms)

local existing_payload = redis.call("HGET", KEYS[2], ticket_id)
if existing_payload then
    local current_owner_id, version, expires_at_ms = decode_ticket(existing_payload)
    local score = redis.call("ZSCORE", KEYS[1], ticket_id)
    if not current_owner_id or not score or math.floor(tonumber(score)) ~= expires_at_ms then
        return {"CORRUPT"}
    end
    if current_owner_id ~= owner_id then
        return {"FENCE"}
    end
    expires_at_ms = now_ms + ticket_ttl_ms
    local refreshed_payload = owner_id .. "|" .. tostring(version) .. "|" .. tostring(expires_at_ms)
    redis.call("ZADD", KEYS[1], expires_at_ms, ticket_id)
    redis.call("HSET", KEYS[2], ticket_id, refreshed_payload)
    local waiting_count = redis.call("ZCARD", KEYS[1])
    refresh_key_ttl(cleanup_grace_ms)
    return {
        "REPLAYED",
        ticket_id,
        owner_id,
        tostring(version),
        tostring(expires_at_ms),
        tostring(waiting_count)
    }
end

if redis.call("ZSCORE", KEYS[1], ticket_id) then
    return {"CORRUPT"}
end

local waiting_count = redis.call("ZCARD", KEYS[1])
if waiting_count >= max_waiters then
    local earliest = redis.call("ZRANGE", KEYS[1], 0, 0, "WITHSCORES")
    if #earliest ~= 2 then
        return {"CORRUPT"}
    end
    refresh_key_ttl(cleanup_grace_ms)
    return {
        "FULL",
        tostring(math.floor(tonumber(earliest[2]))),
        tostring(waiting_count)
    }
end

local version = redis.call("INCR", KEYS[3])
local expires_at_ms = now_ms + ticket_ttl_ms
local payload = owner_id .. "|" .. tostring(version) .. "|" .. tostring(expires_at_ms)
redis.call("ZADD", KEYS[1], expires_at_ms, ticket_id)
redis.call("HSET", KEYS[2], ticket_id, payload)
waiting_count = waiting_count + 1
refresh_key_ttl(cleanup_grace_ms)
return {
    "JOINED",
    ticket_id,
    owner_id,
    tostring(version),
    tostring(expires_at_ms),
    tostring(waiting_count)
}
"""


# 以下原始字符串是交给 Redis 执行的 Lua 取消脚本；它通过 owner 和版本校验保护票据删除，
# 本批不改动嵌入的 Lua 内容。
_CANCEL_SCRIPT = r"""
-- 原子取消：先做 owner + 版本围栏校验，再删除票据——防止旧持有者的迟到取消
-- 误删已被他人重新 join 的同一 ticket_id（版本已递增，围栏拒绝）。
local function redis_now_ms()
    local value = redis.call("TIME")
    return (tonumber(value[1]) * 1000) + math.floor(tonumber(value[2]) / 1000)
end

local function purge_expired(now_ms)
    local expired = redis.call("ZRANGEBYSCORE", KEYS[1], "-inf", now_ms)
    for _, ticket_id in ipairs(expired) do
        redis.call("HDEL", KEYS[2], ticket_id)
    end
    if #expired > 0 then
        redis.call("ZREMRANGEBYSCORE", KEYS[1], "-inf", now_ms)
    end
end

local function decode_ticket(payload)
    if not payload then
        return nil
    end
    local owner_id, version, expires_at_ms = string.match(
        payload,
        "^([^|]+)|(%d+)|(%d+)$"
    )
    if not owner_id then
        return nil
    end
    return owner_id, tonumber(version), tonumber(expires_at_ms)
end

local function refresh_key_ttl(grace_ms)
    local latest = redis.call("ZREVRANGE", KEYS[1], 0, 0, "WITHSCORES")
    if #latest == 0 then
        redis.call("DEL", KEYS[1])
        redis.call("DEL", KEYS[2])
        redis.call("PEXPIRE", KEYS[3], grace_ms)
        return
    end
    local delete_at_ms = math.floor(tonumber(latest[2])) + grace_ms
    redis.call("PEXPIREAT", KEYS[1], delete_at_ms)
    redis.call("PEXPIREAT", KEYS[2], delete_at_ms)
    redis.call("PEXPIREAT", KEYS[3], delete_at_ms)
end

local ticket_id = ARGV[1]
local expected_owner_id = ARGV[2]
local expected_version = tonumber(ARGV[3])
local cleanup_grace_ms = tonumber(ARGV[4])
if not expected_version or expected_version < 1 or
   not cleanup_grace_ms or cleanup_grace_ms < 1 then
    return {"CORRUPT"}
end

local now_ms = redis_now_ms()
purge_expired(now_ms)

local payload = redis.call("HGET", KEYS[2], ticket_id)
if not payload then
    return {"FENCE"}
end
local owner_id, version, expires_at_ms = decode_ticket(payload)
local score = redis.call("ZSCORE", KEYS[1], ticket_id)
if not owner_id or not score or math.floor(tonumber(score)) ~= expires_at_ms then
    return {"CORRUPT"}
end
if owner_id ~= expected_owner_id or version ~= expected_version then
    return {"FENCE"}
end

redis.call("ZREM", KEYS[1], ticket_id)
redis.call("HDEL", KEYS[2], ticket_id)
local waiting_count = redis.call("ZCARD", KEYS[1])
refresh_key_ttl(cleanup_grace_ms)
return {"CANCELLED", tostring(waiting_count)}
"""


# 业务意图：等待队列、票据或其后端操作相关异常的基类。
class AccountWaitQueueError(RuntimeError):
    """等待队列、票据或其后端操作相关异常的基类。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "ACCOUNT_WAIT_QUEUE_ERROR"


# 业务意图：等待队列达到容量上限，调用方可依据最早到期时间决定后续重试。
class AccountWaitQueueFullError(AccountWaitQueueError):
    """等待队列达到容量上限，调用方可依据最早到期时间决定后续重试。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "ACCOUNT_WAIT_QUEUE_FULL"

    # 业务意图：保存队列最早可重试时间和当前等待数量。
    def __init__(self, retry_at: datetime, waiting_count: int) -> None:
        """保存队列最早可重试时间和当前等待数量。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(self.code)
        # 调用 utc_datetime 获取 self.retry_at，供后续业务分支继续处理。
        self.retry_at = utc_datetime(retry_at, "retry_at")
        # 调用 _nonnegative_int 获取 self.waiting_count，供后续业务分支继续处理。
        self.waiting_count = _nonnegative_int(waiting_count, "waiting_count")


# 业务意图：Redis 未配置、不可用或返回了无法解释的队列协议结果。
class AccountWaitQueueBackendUnavailableError(AccountWaitQueueError):
    """Redis 未配置、不可用或返回了无法解释的队列协议结果。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "ACCOUNT_WAIT_QUEUE_BACKEND_UNAVAILABLE"


# 业务意图：票据 owner 或版本不匹配，后端拒绝本次可能过期的操作。
class AccountWaitQueueFenceError(AccountWaitQueueError):
    """票据 owner 或版本不匹配，后端拒绝本次可能过期的操作。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "ACCOUNT_WAIT_QUEUE_FENCE_CONFLICT"


# 业务意图：等待总时间或单次槽位获取时间已耗尽。
class AccountWaitTimeoutError(AccountWaitQueueError):
    """等待总时间或单次槽位获取时间已耗尽。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "ACCOUNT_WAIT_TIMEOUT"


# 业务意图：等待被外部取消事件主动中止。
class AccountWaitCancelledError(AccountWaitQueueError):
    """等待被外部取消事件主动中止。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "ACCOUNT_WAIT_CANCELLED"


# 业务意图：描述一次等待票据及其 Redis owner/version 围栏信息。
@dataclass(frozen=True)
class AccountWaitingTicket:
    """描述一次等待票据及其 Redis owner/version 围栏信息。"""

    # 准备 ticket_id，作为当前流程的中间状态或输出数据。
    ticket_id: str
    # 准备 owner_id，作为当前流程的中间状态或输出数据。
    owner_id: str
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 expires_at，作为当前流程的中间状态或输出数据。
    expires_at: datetime
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int
    # 准备 waiting_count，作为当前流程的中间状态或输出数据。
    waiting_count: int

    # 业务意图：校验票据标识、作用域、账户、时间和计数器字段。
    def __post_init__(self) -> None:
        """校验票据标识、作用域、账户、时间和计数器字段。"""
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.ticket_id, "ticket_id")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.owner_id, "owner_id")
        # 调用 scope_key 完成当前阶段的外部交互或状态处理。
        scope_key(self.scope_key)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.account_id, "account_id")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "expires_at",
            utc_datetime(self.expires_at, "expires_at"),
        )
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.version, "ticket version")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.waiting_count, "waiting_count")


# 业务意图：定义等待队列所需的异步 Redis ``eval`` 最小契约。
class AsyncRedisEval(Protocol):
    """定义等待队列所需的异步 Redis ``eval`` 最小契约。"""

    # 业务意图：执行 Lua 脚本并返回 Redis 的原始回复。
    async def eval(
        self,
        script: str,
        numkeys: int,
        *keys_and_args: object,
    ) -> object:
        """执行 Lua 脚本并返回 Redis 的原始回复。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：定义等待器入队和带版本校验取消票据的后端契约。
class AccountWaitTicketBackend(Protocol):
    """定义等待器入队和带版本校验取消票据的后端契约。"""

    # 业务意图：按作用域和账户加入有界等待队列并返回票据。
    async def join(
        self,
        *,
        scope_key: str,
        account_id: int,
        ticket_id: str,
        owner_id: str,
        max_waiters: int,
        ticket_ttl: timedelta,
    ) -> AccountWaitingTicket:
        """按作用域和账户加入有界等待队列并返回票据。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按 owner/version 围栏取消票据并返回剩余等待数量。
    async def cancel(
        self,
        *,
        ticket: AccountWaitingTicket,
        expected_version: int,
    ) -> int:
        """按 owner/version 围栏取消票据并返回剩余等待数量。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：通过 Redis Lua 脚本实现有界、失败关闭的等待票据后端。
class RedisAccountWaitQueueBackend:
    """通过 Redis Lua 脚本实现有界、失败关闭的等待票据后端。

    入队脚本在同一 Redis 脚本中清理过期票据、检查容量、生成版本并写入票据；
    取消脚本先校验 owner/version，再删除票据。这里不把票据存在或脚本原子执行解释成严格公平。
    """

    # 业务意图：校验键前缀和清理宽限，并保存 Redis 客户端及毫秒级清理期限。
    def __init__(
        self,
        redis: AsyncRedisEval | None,
        *,
        key_prefix: str = _DEFAULT_KEY_PREFIX,
        cleanup_grace: timedelta = _DEFAULT_CLEANUP_GRACE,
    ) -> None:
        """校验键前缀和清理宽限，并保存 Redis 客户端及毫秒级清理期限。"""
        # 准备 normalized_prefix，作为当前流程的中间状态或输出数据。
        normalized_prefix = key_prefix.strip() if isinstance(key_prefix, str) else ""
        # 键前缀必须是非空字符串且不能改变 Redis hash-tag 或跨行键的边界。
        if not normalized_prefix or any(character in normalized_prefix for character in "{}\r\n\t "):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("key_prefix is invalid")
        # 清理宽限必须为正，后续 Lua 脚本会用它延迟清理空队列相关键。
        if not isinstance(cleanup_grace, timedelta) or cleanup_grace <= timedelta(0):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("cleanup_grace must be positive")
        # 准备 self._redis，作为当前流程的中间状态或输出数据。
        self._redis = redis
        # 准备 self._key_prefix，作为当前流程的中间状态或输出数据。
        self._key_prefix = normalized_prefix
        # 调用 _duration_ms 获取 self._cleanup_grace_ms，供后续业务分支继续处理。
        self._cleanup_grace_ms = _duration_ms(cleanup_grace, "cleanup_grace")

    # 业务意图：将等待请求加入 Redis 队列，或把后端回复转换为明确的领域异常/票据。
    async def join(
        self,
        *,
        scope_key: str,
        account_id: int,
        ticket_id: str,
        owner_id: str,
        max_waiters: int,
        ticket_ttl: timedelta,
    ) -> AccountWaitingTicket:
        """将等待请求加入 Redis 队列，或把后端回复转换为明确的领域异常/票据。

        入队容量判断、同票据重入和版本生成由 ``_JOIN_SCRIPT`` 在 Redis 内完成；
        本方法只负责参数准备、回复校验和领域对象构造。
        """
        # 调用 _validated_scope 获取 scope_key，供后续业务分支继续处理。
        scope_key = _validated_scope(scope_key)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(account_id, "account_id")
        # 调用 safe_code 获取 ticket_id，供后续业务分支继续处理。
        ticket_id = safe_code(ticket_id, "ticket_id")
        # 调用 safe_code 获取 owner_id，供后续业务分支继续处理。
        owner_id = safe_code(owner_id, "owner_id")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(max_waiters, "max_waiters")
        # 调用 _duration_ms 获取 ticket_ttl_ms，供后续业务分支继续处理。
        ticket_ttl_ms = _duration_ms(ticket_ttl, "ticket_ttl")
        # 调用 _keys 获取 keys，供后续业务分支继续处理。
        keys = self._keys(scope_key, account_id)
        # 调用 _eval 获取 reply，供后续业务分支继续处理。
        reply = await self._eval(
            "join",
            _JOIN_SCRIPT,
            keys,
            (
                ticket_id,
                owner_id,
                max_waiters,
                ticket_ttl_ms,
                self._cleanup_grace_ms,
            ),
        )
        # 调用 _reply_values 获取 values，供后续业务分支继续处理。
        values = _reply_values(reply, "join")
        # 调用 _reply_text 获取 status，供后续业务分支继续处理。
        status = _reply_text(values[0], "join status")
        # JOINED 是新票据，REPLAYED 是同 owner 的幂等重入；两者都返回当前票据状态。
        if status in {"JOINED", "REPLAYED"}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _ticket_from_reply(
                values,
                scope_key=scope_key,
                account_id=account_id,
                operation="join",
            )
        # FULL 表示容量已满；把最早到期时间和等待数转换成异常，交给调用方决定如何重试。
        if status == "FULL" and len(values) == 3:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountWaitQueueFullError(
                retry_at=_datetime_from_epoch_ms(_reply_int(values[1], "queue retry_at")),
                waiting_count=_reply_int(values[2], "waiting_count"),
            )
        # FENCE 表示同 ticket_id 已被其他 owner 持有，拒绝继续使用该票据身份。
        if status == "FENCE" and len(values) == 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountWaitQueueFenceError("Redis waiting ticket owner fence was rejected")
        # 其他状态或字段数量不符合协议，按后端不可用处理，避免使用不可信的队列结果。
        raise _invalid_backend_reply("join")

    # 业务意图：按 ticket owner 和期望版本取消票据，并返回取消后的等待数量。
    async def cancel(
        self,
        *,
        ticket: AccountWaitingTicket,
        expected_version: int,
    ) -> int:
        """按 ticket owner 和期望版本取消票据，并返回取消后的等待数量。"""
        # 调用 _positive_version 完成当前阶段的外部交互或状态处理。
        _positive_version(expected_version)
        # 调用 _keys 获取 keys，供后续业务分支继续处理。
        keys = self._keys(ticket.scope_key, ticket.account_id)
        # 调用 _eval 获取 reply，供后续业务分支继续处理。
        reply = await self._eval(
            "cancel",
            _CANCEL_SCRIPT,
            keys,
            (
                ticket.ticket_id,
                ticket.owner_id,
                expected_version,
                self._cleanup_grace_ms,
            ),
        )
        # 调用 _reply_values 获取 values，供后续业务分支继续处理。
        values = _reply_values(reply, "cancel")
        # 调用 _reply_text 获取 status，供后续业务分支继续处理。
        status = _reply_text(values[0], "cancel status")
        # CANCELLED 表示当前 owner/version 校验通过且票据已从队列移除。
        if status == "CANCELLED" and len(values) == 2:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _reply_int(values[1], "waiting_count")
        # FENCE 表示票据已过期、被重入或版本不匹配，不能删除当前 owner 的票据。
        if status == "FENCE" and len(values) == 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountWaitQueueFenceError("Redis waiting ticket cancel fence was rejected")
        # 取消回复不符合协议时同样失败关闭，避免误报票据已清理。
        raise _invalid_backend_reply("cancel")

    # 业务意图：执行指定的 Redis Lua 操作，并把连接/协议异常转换为后端不可用。
    async def _eval(
        self,
        operation: str,
        script: str,
        keys: tuple[str, str, str],
        arguments: Sequence[object],
    ) -> object:
        """执行指定的 Redis Lua 操作，并把连接/协议异常转换为后端不可用。"""
        # 未配置 Redis 时没有可安全替代的本地队列，直接失败关闭。
        if self._redis is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountWaitQueueBackendUnavailableError(f"Redis wait queue {operation} is unavailable")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # Lua 脚本接收三个队列键和操作参数，返回值随后由 join/cancel 严格解释。
            return await self._redis.eval(
                script,
                len(keys),
                *keys,
                *arguments,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except AccountWaitQueueError:
            # 已经是本模块定义的领域异常，保留原异常类型和代码继续向调用方传播。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # Redis 连接、执行或其他未预期错误不能伪装成成功，统一标记为后端不可用。
            raise AccountWaitQueueBackendUnavailableError(f"Redis wait queue {operation} failed") from exc

    # 业务意图：根据作用域和账户生成票据、有主信息及版本计数器的 Redis 键。
    def _keys(self, scope: str, account_id: int) -> tuple[str, str, str]:
        """根据作用域和账户生成票据、有主信息及版本计数器的 Redis 键。"""
        # 对作用域做摘要避免把原始租户信息直接放进键名，同时保留账户维度隔离队列。
        scope_digest = hashlib.sha256(scope.encode("utf-8")).hexdigest()
        # 准备 cluster_tag，作为当前流程的中间状态或输出数据。
        cluster_tag = f"{scope_digest}:{account_id}"
        # 准备 base，作为当前流程的中间状态或输出数据。
        base = f"{self._key_prefix}:{{{cluster_tag}}}"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            f"{base}:tickets",
            f"{base}:owners",
            f"{base}:fence",
        )


# 调用 TypeVar 获取 T，供后续业务分支继续处理。
T = TypeVar("T")


# 业务意图：围绕异步槽位获取回调执行有界等待、退避和票据清理。
class AccountSlotWaiter[T]:
    """围绕异步槽位获取回调执行有界等待、退避和票据清理。

    先尝试立即获取；只有槽位暂不可用且仍有剩余时间时才加入票据队列。
    轮询由单调时钟的总截止时间约束，并可同时响应任务取消和外部取消事件。
    """

    # 业务意图：校验退避、抖动、时钟、休眠和票据工厂配置，并保存等待依赖。
    def __init__(
        self,
        ticket_backend: AccountWaitTicketBackend,
        *,
        initial_delay: float = _INITIAL_DELAY_SECONDS,
        backoff_multiplier: float = _BACKOFF_MULTIPLIER,
        max_delay: float = _MAX_DELAY_SECONDS,
        jitter: Callable[[float], float] | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        ticket_ttl_grace: timedelta = _DEFAULT_TICKET_GRACE,
        ticket_id_factory: Callable[[], str] | None = None,
        owner_id_factory: Callable[[], str] | None = None,
    ) -> None:
        """校验退避、抖动、时钟、休眠和票据工厂配置，并保存等待依赖。"""
        # 遍历 ((initial_delay, 'initial_delay'), (backoff_multiplier, 'backoff_multip…，逐项执行当前集合的处理逻辑。
        for value, field_name in (
            (initial_delay, "initial_delay"),
            (backoff_multiplier, "backoff_multiplier"),
            (max_delay, "max_delay"),
        ):
            # 每个时间/倍率配置都必须是有限正数，避免轮询计算出无效间隔。
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{field_name} must be positive and finite")
        # 退避倍率必须大于 1，才能在连续失败时逐轮扩大间隔。
        if backoff_multiplier <= 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("backoff_multiplier must be greater than one")
        # 初始间隔不能超过封顶值，否则第一轮就会违反最大延迟配置。
        if initial_delay > max_delay:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("initial_delay must not exceed max_delay")
        # 票据宽限必须为正，以便票据覆盖剩余总超时后的清理窗口。
        if not isinstance(ticket_ttl_grace, timedelta) or ticket_ttl_grace <= timedelta(0):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("ticket_ttl_grace must be positive")
        # 准备 self._ticket_backend，作为当前流程的中间状态或输出数据。
        self._ticket_backend = ticket_backend
        # 调用 float 获取 self._initial_delay，供后续业务分支继续处理。
        self._initial_delay = float(initial_delay)
        # 调用 float 获取 self._backoff_multiplier，供后续业务分支继续处理。
        self._backoff_multiplier = float(backoff_multiplier)
        # 调用 float 获取 self._max_delay，供后续业务分支继续处理。
        self._max_delay = float(max_delay)
        # 准备 self._jitter，作为当前流程的中间状态或输出数据。
        self._jitter = jitter or _default_jitter
        # 准备 self._monotonic，作为当前流程的中间状态或输出数据。
        self._monotonic = monotonic
        # 准备 self._sleep，作为当前流程的中间状态或输出数据。
        self._sleep = sleep
        # 准备 self._ticket_ttl_grace，作为当前流程的中间状态或输出数据。
        self._ticket_ttl_grace = ticket_ttl_grace
        # 准备 self._ticket_id_factory，作为当前流程的中间状态或输出数据。
        self._ticket_id_factory = ticket_id_factory or _new_ticket_id
        # 准备 self._owner_id_factory，作为当前流程的中间状态或输出数据。
        self._owner_id_factory = owner_id_factory or _new_owner_id

    # 业务意图：在总超时内获取槽位，必要时排队轮询并在所有退出路径尝试取消票据。
    async def wait_for_acquire(
        self,
        *,
        scope_key: str,
        account_id: int,
        max_waiters: int,
        total_timeout: timedelta,
        acquire: Callable[[], Awaitable[T | None]],
        cancel_event: asyncio.Event | None = None,
    ) -> T:
        """在总超时内获取槽位，必要时排队轮询并在所有退出路径尝试取消票据。

        Args:
            scope_key: 企业或其他调度作用域的队列标识。
            account_id: 要获取槽位的账户 ID。
            max_waiters: 该作用域/账户队列允许同时等待的最大数量。
            total_timeout: 从本次调用开始计算的总等待预算。
            acquire: 一次槽位获取尝试；返回 ``None`` 表示暂未取得槽位。
            cancel_event: 可选的外部取消信号。

        Returns:
            获取回调返回的非 ``None`` 结果。

        Raises:
            AccountWaitTimeoutError: 总预算或单次获取预算耗尽。
            AccountWaitCancelledError: 外部取消信号已设置。
        """
        # 先验证作用域、账户、队列容量和总超时，再用单调时钟建立不受系统时间调整影响的截止点。
        scope_key = _validated_scope(scope_key)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(account_id, "account_id")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(max_waiters, "max_waiters")
        # 调用 _duration_seconds 获取 timeout_seconds，供后续业务分支继续处理。
        timeout_seconds = _duration_seconds(total_timeout, "total_timeout")
        # 准备 deadline，作为当前流程的中间状态或输出数据。
        deadline = self._monotonic() + timeout_seconds
        # 调用开始前若已经收到取消信号，不发起获取或入队，直接把取消交给调用方。
        self._raise_if_cancelled(cancel_event)

        # 快路径：入队前先试一次获取，通常槽位立即可得，无需排队。
        acquired = await self._attempt_acquire(
            acquire,
            deadline=deadline,
            cancel_event=cancel_event,
        )
        # 非 None 表示立即取得槽位；返回结果结束等待流程，也不会创建或清理票据。
        if acquired is not None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return acquired
        # 快路径没有取得槽位后再次检查取消，避免在准备入队时忽略刚到达的取消信号。
        self._raise_if_cancelled(cancel_event)
        # 准备 remaining，作为当前流程的中间状态或输出数据。
        remaining = deadline - self._monotonic()
        # 获取尝试可能已经消耗全部预算；此时没有足够时间安全入队，直接报告超时。
        if remaining <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountWaitTimeoutError(AccountWaitTimeoutError.code)

        # 入队取得票据以占用有界等待容量，并携带 owner/version 供最终取消时校验；
        # 票据 TTL = 剩余超时 + 宽限，覆盖预期轮询周期，但票据本身不证明严格先到先得。
        ticket = await self._ticket_backend.join(
            scope_key=scope_key,
            account_id=account_id,
            ticket_id=safe_code(self._ticket_id_factory(), "ticket_id"),
            owner_id=safe_code(self._owner_id_factory(), "owner_id"),
            max_waiters=max_waiters,
            ticket_ttl=timedelta(seconds=remaining) + self._ticket_ttl_grace,
        )
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 从初始间隔开始，在同一总截止时间内反复等待并尝试获取；成功 return，超时/取消/异常退出。
            delay = self._initial_delay
            # 持续处理当前状态，直到业务退出条件成立。
            while True:
                # 每轮开始响应外部取消，避免取消后的请求继续占用队列容量或槽位竞争。
                self._raise_if_cancelled(cancel_event)
                # 准备 remaining，作为当前流程的中间状态或输出数据。
                remaining = deadline - self._monotonic()
                # 总时间预算耗尽后不再休眠或发起新的获取调用。
                if remaining <= 0:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise AccountWaitTimeoutError(AccountWaitTimeoutError.code)
                # 退避从配置的初始值开始按倍率增长并受最大值限制；默认抖动为 ±20%，
                # 用于错开并发等待者的唤醒时间，最终休眠不超过剩余总超时。
                sleep_for = min(
                    self._jittered_delay(delay),
                    remaining,
                )
                # 调用 _sleep_interruptibly 完成当前阶段的外部交互或状态处理。
                await self._sleep_interruptibly(
                    sleep_for,
                    cancel_event=cancel_event,
                )
                # 休眠完成后再次检查取消，避免取消信号在休眠末尾到达却继续获取槽位。
                self._raise_if_cancelled(cancel_event)
                # 实际唤醒时间可能已经达到截止点，因此先检查时钟再决定是否发起本轮获取。
                if self._monotonic() >= deadline:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise AccountWaitTimeoutError(AccountWaitTimeoutError.code)
                # 在剩余预算内发起一次受取消和超时约束的获取尝试。
                acquired = await self._attempt_acquire(
                    acquire,
                    deadline=deadline,
                    cancel_event=cancel_event,
                )
                # None 表示本轮仍未取得槽位，保留票据并进入下一轮；其他结果结束整个等待流程。
                if acquired is not None:
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    return acquired
                # 失败后扩大下一轮间隔，但不超过配置的最大值，避免无界增长或高频轮询。
                delay = min(
                    delay * self._backoff_multiplier,
                    self._max_delay,
                )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 成功、超时、取消或其他异常离开轮询时，都尝试按票据版本注销等待记录，释放队列容量。
            # cancel 自身若因后端不可用或围栏冲突失败，异常会继续传播，不能描述成票据必定已删除。
            await self._ticket_backend.cancel(
                ticket=ticket,
                expected_version=ticket.version,
            )

    # 业务意图：调用抖动函数计算本轮休眠，并把结果限制在最大延迟内。
    def _jittered_delay(self, base_delay: float) -> float:
        """调用抖动函数计算本轮休眠，并把结果限制在最大延迟内。"""
        # 调用 _jitter 获取 value，供后续业务分支继续处理。
        value = self._jitter(base_delay)
        # 自定义抖动必须返回有限正数，否则不能安全交给 asyncio.sleep。
        if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("jitter must return a finite positive delay")
        # 即使自定义抖动返回更大的值，也不突破等待器的最大退避配置。
        return min(float(value), self._max_delay)

    # 业务意图：执行一次槽位获取，并以总截止时间或取消事件约束其等待任务。
    async def _attempt_acquire(
        self,
        acquire: Callable[[], Awaitable[T | None]],
        *,
        deadline: float,
        cancel_event: asyncio.Event | None,
    ) -> T | None:
        """执行一次槽位获取，并以总截止时间或取消事件约束其等待任务。"""
        # 准备 remaining，作为当前流程的中间状态或输出数据。
        remaining = deadline - self._monotonic()
        # 本轮开始前已无剩余预算时，不创建获取任务，直接交由上层处理超时。
        if remaining <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountWaitTimeoutError(AccountWaitTimeoutError.code)
        # 获取任务承载实际回调；有取消事件时额外监听该事件，以便先完成者决定本轮结果。
        acquire_task = asyncio.ensure_future(acquire())
        # 准备 cancel_task，作为当前流程的中间状态或输出数据。
        cancel_task = asyncio.create_task(cancel_event.wait()) if cancel_event is not None else None
        # 准备 tasks，作为当前流程的中间状态或输出数据。
        tasks = (acquire_task, cancel_task) if cancel_task is not None else (acquire_task,)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 最多等待剩余预算，并在获取任务或取消监听任务任一先结束时返回控制权。
            done, _ = await asyncio.wait(
                tasks,
                timeout=remaining,
                return_when=asyncio.FIRST_COMPLETED,
            )
            # 只有取消任务已完成且事件确实被设置时才报告外部取消；保留短路顺序以避免访问空事件。
            if cancel_task is not None and cancel_task in done and cancel_event is not None and cancel_event.is_set():
                # 显式终止当前流程并向上层传递可识别的错误。
                raise AccountWaitCancelledError(AccountWaitCancelledError.code)
            # 获取任务先完成时返回其结果；None 由上层解释为本轮未取得槽位。
            if acquire_task in done:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return await acquire_task
            # 没有任务在预算内完成，当前尝试超时并由上层决定是否继续轮询。
            raise AccountWaitTimeoutError(AccountWaitTimeoutError.code)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 无论本轮以何种原因结束，都取消仍在运行的任务并等待其收尾，避免遗留后台任务。
            for task in tasks:
                # 已结束的任务无需重复取消；未结束的获取/取消监听任务必须停止。
                if not task.done():
                    # 调用 cancel 完成当前阶段的外部交互或状态处理。
                    task.cancel()
            # 收集取消或回调异常，确保清理本身不重新抛出已处理任务的结果。
            await asyncio.gather(*tasks, return_exceptions=True)

    # 业务意图：休眠指定时长；有外部取消事件时让取消先于休眠结束生效。
    async def _sleep_interruptibly(
        self,
        delay: float,
        *,
        cancel_event: asyncio.Event | None,
    ) -> None:
        """休眠指定时长；有外部取消事件时让取消先于休眠结束生效。"""
        # 没有外部取消事件时直接等待注入的休眠函数，避免额外创建监听任务。
        if cancel_event is None:
            # 调用 _sleep 完成当前阶段的外部交互或状态处理。
            await self._sleep(delay)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 同时等待休眠和取消事件，先完成者决定本轮是继续还是中止。
        sleep_task = asyncio.ensure_future(self._sleep(delay))
        # 调用 create_task 获取 cancel_task，供后续业务分支继续处理。
        cancel_task = asyncio.create_task(cancel_event.wait())
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 wait 获取 (done, _)，供后续业务分支继续处理。
            done, _ = await asyncio.wait(
                (sleep_task, cancel_task),
                return_when=asyncio.FIRST_COMPLETED,
            )
            # 取消事件先完成且已设置时中止等待；否则继续等待已完成或即将完成的休眠任务。
            if cancel_task in done and cancel_event.is_set():
                # 显式终止当前流程并向上层传递可识别的错误。
                raise AccountWaitCancelledError(AccountWaitCancelledError.code)
            # 调用 sleep_task 完成当前阶段的外部交互或状态处理。
            await sleep_task
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 退出时取消另一个仍未结束的任务，并等待两个任务完成，避免监听器泄漏。
            for task in (sleep_task, cancel_task):
                # 已结束的任务不需要取消，未结束的任务必须收到停止请求。
                if not task.done():
                    # 调用 cancel 完成当前阶段的外部交互或状态处理。
                    task.cancel()
            # 以异常结果形式收集清理任务的取消结果，不覆盖主流程的取消/超时异常。
            await asyncio.gather(
                sleep_task,
                cancel_task,
                return_exceptions=True,
            )

    # 业务意图：在取消事件已设置时抛出领域取消异常。
    @staticmethod
    def _raise_if_cancelled(cancel_event: asyncio.Event | None) -> None:
        """在取消事件已设置时抛出领域取消异常。"""
        # None 表示调用方未提供外部取消信号；只有已设置的事件才结束等待。
        if cancel_event is not None and cancel_event.is_set():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountWaitCancelledError(AccountWaitCancelledError.code)


# 业务意图：把 Redis 入队回复转换为已校验的等待票据对象。
def _ticket_from_reply(
    values: Sequence[object],
    *,
    scope_key: str,
    account_id: int,
    operation: str,
) -> AccountWaitingTicket:
    """把 Redis 入队回复转换为已校验的等待票据对象。"""
    # 票据回复必须包含状态之外的五个字段，否则无法安全构造票据。
    if len(values) != 6:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _invalid_backend_reply(operation)
    # 下面的构造过程可能因字段类型或领域校验失败；失败时转换为可识别的后端协议错误。
    try:
        # 逐字段解码标识、版本、毫秒时间戳和等待数量，构造函数继续执行领域校验。
        return AccountWaitingTicket(
            ticket_id=_reply_text(values[1], f"{operation} ticket_id"),
            owner_id=_reply_text(values[2], f"{operation} owner_id"),
            scope_key=scope_key,
            account_id=account_id,
            version=_reply_int(values[3], f"{operation} version"),
            expires_at=_datetime_from_epoch_ms(_reply_int(values[4], f"{operation} expires_at")),
            waiting_count=_reply_int(values[5], f"{operation} waiting_count"),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except AccountWaitQueueError:
        # 已明确的队列异常保持原样，避免被包装成笼统的协议错误。
        raise
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError) as exc:
        # 回复类型或值不符合票据模型时，转换为后端协议错误并保留原异常作为原因。
        raise _invalid_backend_reply(operation) from exc


# 业务意图：校验并原样返回等待队列作用域。
def _validated_scope(value: str) -> str:
    """校验并原样返回等待队列作用域。"""
    # 调用 scope_key 完成当前阶段的外部交互或状态处理。
    scope_key(value)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：校验版本是非布尔的正整数并返回原值。
def _positive_version(value: int) -> int:
    """校验版本是非布尔的正整数并返回原值。"""
    # bool 虽是 int 子类，但不能作为 Redis 围栏版本使用。
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("expected_version must be a positive integer")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：校验 Redis 回复是非空列表或元组，并返回其字段序列。
def _reply_values(reply: object, operation: str) -> Sequence[object]:
    """校验 Redis 回复是非空列表或元组，并返回其字段序列。"""
    # 非列表/元组或空回复无法解释状态，必须按协议错误失败关闭。
    if not isinstance(reply, (list, tuple)) or not reply:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _invalid_backend_reply(operation)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return reply


# 业务意图：Adapt shared Redis parsing to this backend's error contract.
def _reply_text(value: object, field_name: str) -> str:
    """Adapt shared Redis parsing to this backend's error contract."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return reply_text(value, field_name, error_type=AccountWaitQueueBackendUnavailableError, source="Redis wait queue")


# 业务意图：Adapt shared Redis parsing to this backend's error contract.
def _reply_int(value: object, field_name: str) -> int:
    """Adapt shared Redis parsing to this backend's error contract."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return reply_int(value, field_name, error_type=AccountWaitQueueBackendUnavailableError, source="Redis wait queue")


# 业务意图：把 Redis 返回的 UTC epoch 毫秒转换为带 UTC 时区的 ``datetime``。
def _datetime_from_epoch_ms(value: int) -> datetime:
    """把 Redis 返回的 UTC epoch 毫秒转换为带 UTC 时区的 ``datetime``。"""
    # 加法可能因后端返回超大毫秒值而超出 datetime 范围。
    try:
        # _EPOCH 已带 UTC 时区，因此结果继续保持同一时间基准。
        return _EPOCH + timedelta(milliseconds=value)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OverflowError as exc:
        # 超出 datetime 可表示范围时拒绝该后端回复，不返回截断时间。
        raise AccountWaitQueueBackendUnavailableError("Redis wait queue returned an invalid timestamp") from exc


# 业务意图：构造指定队列操作的协议回复错误。
def _invalid_backend_reply(operation: str) -> AccountWaitQueueBackendUnavailableError:
    """构造指定队列操作的协议回复错误。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AccountWaitQueueBackendUnavailableError(f"Redis wait queue {operation} returned an invalid response")


# 业务意图：在基础延迟的 80% 至 120% 范围内生成默认随机抖动。
def _default_jitter(delay: float) -> float:
    """在基础延迟的 80% 至 120% 范围内生成默认随机抖动。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return delay * random.uniform(0.8, 1.2)


# 业务意图：生成带随机十六进制后缀的等待票据标识。
def _new_ticket_id() -> str:
    """生成带随机十六进制后缀的等待票据标识。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"wait:{secrets.token_hex(16)}"


# 业务意图：生成带随机十六进制后缀的票据 owner 标识。
def _new_owner_id() -> str:
    """生成带随机十六进制后缀的票据 owner 标识。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"owner:{secrets.token_hex(16)}"


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AccountSlotWaiter",
    "AccountWaitCancelledError",
    "AccountWaitQueueBackendUnavailableError",
    "AccountWaitQueueFenceError",
    "AccountWaitQueueFullError",
    "AccountWaitTimeoutError",
    "AccountWaitingTicket",
    "RedisAccountWaitQueueBackend",
]
