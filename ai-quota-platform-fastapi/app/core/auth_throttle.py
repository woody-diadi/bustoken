"""Shared authentication failure windows and escalating cooldowns, without storing credentials."""

# Only opaque account/source identifiers enter Redis; authentication secrets are never correlated or stored.
from collections.abc import Awaitable

# 装配 suppress 依赖，使 auth_throttle 使用标准接口完成其职责
from contextlib import suppress

# 装配 dataclass, field 依赖，使 auth_throttle 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 hashlib 依赖，使 auth_throttle 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 auth_throttle 使用标准接口完成其职责
import hmac

# 装配 ipaddress 依赖，使 auth_throttle 使用标准接口完成其职责
import ipaddress

# 装配 logging 依赖，使 auth_throttle 使用标准接口完成其职责
import logging

# 装配 math 依赖，使 auth_throttle 使用标准接口完成其职责
import math

# 装配 threading 依赖，使 auth_throttle 使用标准接口完成其职责
import threading

# 装配 time 依赖，使 auth_throttle 使用标准接口完成其职责
import time

# 装配 cast 依赖，使 auth_throttle 使用标准接口完成其职责
from typing import cast

# 装配 uuid 依赖，使 auth_throttle 使用标准接口完成其职责
import uuid

# Redis is the cross-worker authority; bounded local state preserves protection during service outages.
from cachetools import TTLCache

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.exceptions import ConnectionError as RedisConnectionError

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.exceptions import RedisError

# 装配 JSONResponse 依赖，使 auth_throttle 使用标准接口完成其职责
from starlette.responses import JSONResponse

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error

# 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
from app.utils.redis_client import get_redis, reset_redis


# Observation windows survive successful logins, so occasional success cannot erase a sustained attack.
_HOUR = 3600
# 保存 _DAY 的阶段状态，供 auth_throttle 后续判断与输出复用
_DAY = 86400
# 经 logging.getLogger 取得 _logger，供 auth_throttle 后续步骤使用
_logger = logging.getLogger(__name__)

# One atomic script checks all dimensions before recording a failure; blocked traffic never extends a cooldown.
_SCRIPT = """
local remaining = 0
-- Four keys per actor hold its counter, distinct targets, escalation level and active cooldown.
for index = 1, #KEYS, 4 do
    remaining = math.max(remaining, math.ceil(redis.call('PTTL', KEYS[index + 3]) / 1000))
end
if remaining > 0 or ARGV[1] == 'check' then return remaining end
local target = ARGV[2]
local base = tonumber(ARGV[3])
local maximum = tonumber(ARGV[4])
local retention = tonumber(ARGV[5])
local nonce = ARGV[6]
-- Server time and rolling sorted sets prevent a new hour/day boundary from granting a fresh burst.
local clock = redis.call('TIME')
local now = tonumber(clock[1]) * 1000 + tonumber(clock[2]) / 1000
-- Window limits are passed per actor, so source and account histories retain independent lifetimes.
for index = 1, #KEYS, 4 do
    local offset = 7 + ((index - 1) / 4) * 3
    local window = tonumber(ARGV[offset])
    local limit = tonumber(ARGV[offset + 1])
    local distinct_limit = tonumber(ARGV[offset + 2])
    local cutoff = now - window * 1000
    redis.call('ZREMRANGEBYSCORE', KEYS[index], '-inf', cutoff)
    redis.call('ZADD', KEYS[index], now, nonce)
    -- Only the most recent threshold-sized sample is needed to decide whether a limit is reached.
    redis.call('ZREMRANGEBYRANK', KEYS[index], 0, -(limit + 1))
    redis.call('EXPIRE', KEYS[index], window)
    local failures = redis.call('ZCARD', KEYS[index])
    local distinct = 0
    -- Retain the latest distinct targets, including their last failure time, in bounded rolling windows.
    if distinct_limit > 0 then
        redis.call('ZREMRANGEBYSCORE', KEYS[index + 1], '-inf', cutoff)
        redis.call('ZADD', KEYS[index + 1], now, target)
        redis.call('ZREMRANGEBYRANK', KEYS[index + 1], 0, -(distinct_limit + 1))
        redis.call('EXPIRE', KEYS[index + 1], window)
        distinct = redis.call('ZCARD', KEYS[index + 1])
    end
    if failures >= limit or (distinct_limit > 0 and distinct >= distinct_limit) then
        local strikes = redis.call('INCR', KEYS[index + 2])
        if strikes == 1 then redis.call('EXPIRE', KEYS[index + 2], retention) end
        local cooldown = math.min(maximum, base * (2 ^ math.min(strikes - 1, 30)))
        redis.call('SET', KEYS[index + 3], '1', 'EX', cooldown)
        remaining = math.max(remaining, cooldown)
    end
end
return remaining
"""


# Immutable actor specifications keep the Redis and outage paths on the same limits and key identities.
@dataclass(frozen=True)
class _Actor:
    # 仅保存带密钥摘要后的关联标识，Redis 键不直接暴露来源地址或账号。
    key: str
    # 观察窗口以秒表示；账号与来源分别使用各自的保留周期。
    window: int
    # 达到失败样本数阈值时升级冷却，不把已拦截流量重复计为失败。
    failures: int
    # 零值关闭不同账号数判定；正值用于识别同一来源横向试探多个账号。
    distinct: int = 0


# Local state has explicit expiries because escalation history must outlive the shorter observation window.
@dataclass
class _State:
    # 为每个关联对象独立保存失败时刻，避免不同账号共享可变默认列表。
    failures: list[float] = field(default_factory=list)
    # 记录各目标最近失败时刻，使去重目标数也遵守滚动观察窗口。
    targets: dict[str, float] = field(default_factory=dict)
    # 冷却结束后的持续失败仍累计升级次数，偶发成功不重置攻击历史。
    strikes: int = 0
    # 升级历史独立于较短的失败窗口到期，避免新窗口重新获得初始额度。
    strikes_until: float = 0
    # 本地降级路径以单调时间记录封锁终点，检查请求不延长该期限。
    blocked_until: float = 0


# The cache and lock belong to one process; Redis remains required for shared limits across workers.
_states: TTLCache[str, _State] = TTLCache(maxsize=20000, ttl=_DAY)
# 保护进程内缓存的读取、计数和期限更新，使其作为一个不可交错的判定步骤。
_lock = threading.Lock()


def _opaque(identity: str) -> str:
    """Hide source addresses and account identifiers in persisted authentication runtime keys."""
    # A keyed digest prevents a Redis key listing from revealing usernames or source IP addresses.
    return hmac.new(settings.JWT_SECRET_KEY.encode(), identity.encode(), hashlib.sha256).hexdigest()


def _actors(ip: str | None, principal: str) -> tuple[list[_Actor], str]:
    """Associate one account with an exact source and its IPv4 /24 or IPv6 /64 network."""
    # Missing or malformed source values share a bounded bucket instead of creating arbitrary attacker keys.
    address: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    # 地址格式错误时保留空值，随后统一归入有界 unknown 来源桶。
    with suppress(ValueError):
        # 使用标准地址解析，拒绝用任意字符串生成无限增长的来源键。
        address = ipaddress.ip_address(ip or "")
    # Treat IPv4-mapped IPv6 addresses as the same source rather than granting an additional allowance.
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        # 将映射地址归一为同一 IPv4 来源，避免同一客户端重复获得限额。
        address = address.ipv4_mapped
    # 无法解析的来源共用一个桶，未知地址仍受失败计数保护。
    source = str(address) if address else "unknown"
    # 为 _actors 固定 actors 的成员与顺序，后续处理以此集合为边界
    actors = [
        _Actor(
            "auth_guard:" + _opaque("ip:" + source),
            _HOUR,
            settings.AUTH_FAILURE_IP_LIMIT,
            settings.AUTH_FAILURE_IP_ACCOUNT_LIMIT,
        )
    ]
    # Network association catches adjacent proxy addresses without treating every Internet source as one actor.
    if address is not None:
        # 以 IPv4 /24 或 IPv6 /64 聚合同网段来源，strict=False 接受带主机位的地址。
        network = ipaddress.ip_network(f"{address}/{24 if address.version == 4 else 64}", strict=False)
        # 通过 actors.append 维护 _actors 的阶段集合，使后续成员处理基于最新状态
        actors.append(
            _Actor(
                "auth_guard:" + _opaque("network:" + str(network)),
                _HOUR,
                settings.AUTH_FAILURE_NETWORK_LIMIT,
                settings.AUTH_FAILURE_NETWORK_ACCOUNT_LIMIT,
            )
        )
    # Stable user IDs correlate password, OTP and authenticated password checks despite spelling variations.
    target = _opaque(principal)
    # Invented usernames need only source association; they must not allocate one-day account keys without a real user.
    if not principal.startswith("unknown:"):
        # 通过 actors.append 维护 _actors 的阶段集合，使后续成员处理基于最新状态
        actors.append(_Actor("auth_guard:" + target, _DAY, settings.AUTH_FAILURE_ACCOUNT_LIMIT))
    # 将 actors、target 交还调用方，作为 _actors 的处理结果
    return actors, target


def _local(actors: list[_Actor], target: str, *, record: bool) -> int:
    """Apply the same retry policy under a thread lock when Redis is unavailable."""
    # Monotonic time keeps an outage policy stable across wall-clock corrections.
    now = time.monotonic()
    # 在 _lock 的协调范围内处理共享状态，避免未受控的并发交错
    with _lock:
        # 按此处筛选与映射规则准备 states，限定后续处理的数据范围
        states = [_states.get(actor.key, _State()) for actor in actors]
        # 经 max 取得 remaining，供 _local 后续步骤使用
        remaining = max(0, *(math.ceil(state.blocked_until - now) for state in states))
        # Reads and already-blocked requests never refresh counters, strike retention or cooldown expiry.
        if remaining or not record:
            # 将 remaining 交还调用方，作为 _local 的处理结果
            return remaining
        # 逐轮处理 zip、actors、states，使 _local 按声明的范围推进
        for actor, state in zip(actors, states, strict=True):
            # Keep the most recent threshold-sized rolling history; a window boundary cannot admit another burst.
            cutoff = now - actor.window
            # 按此处筛选与映射规则准备 state.failures，限定后续处理的数据范围
            state.failures = [stamp for stamp in state.failures if stamp > cutoff]
            # 保存 state.failures 的阶段状态，供 _local 后续判断与输出复用
            state.failures = [*state.failures, now][-actor.failures :]
            # 依据 actor.distinct 区分处理路径，保证 _local 只执行适用分支
            if actor.distinct:
                # 按此处筛选与映射规则准备 state.targets，限定后续处理的数据范围
                state.targets = {key: stamp for key, stamp in state.targets.items() if stamp > cutoff}
                # 保存 state.targets[target] 的阶段状态，供 _local 后续判断与输出复用
                state.targets[target] = now
                # 依据 actor.distinct、len、state.targets 区分处理路径，保证 _local 只执行适用分支
                if len(state.targets) > actor.distinct:
                    # 删除 state.targets[min(state.targets, key=lambda key: state.targets[key])]
                    del state.targets[min(state.targets, key=lambda key: state.targets[key])]
            # Continued failures after a cooldown advance its level; normal successful requests remain possible.
            if len(state.failures) >= actor.failures or (actor.distinct and len(state.targets) >= actor.distinct):
                # 依据 state.strikes_until、now 区分处理路径，保证 _local 只执行适用分支
                if state.strikes_until <= now:
                    # 为 _local 固定 (state.strikes, state.strikes_until) 的成员与顺序，后续处理以此集合为边界
                    state.strikes, state.strikes_until = 0, now + _DAY
                # 推进 state.strikes 的累计状态，让后续判定包含本轮处理结果
                state.strikes += 1
                # 经 min 取得 cooldown，供 _local 后续步骤使用
                cooldown = min(
                    settings.AUTH_COOLDOWN_MAX_SECONDS,
                    settings.AUTH_COOLDOWN_BASE_SECONDS * 2 ** min(state.strikes - 1, 30),
                )
                # 保存 state.blocked_until 的阶段状态，供 _local 后续判断与输出复用
                state.blocked_until = now + cooldown
                # 经 max 取得 remaining，供 _local 后续步骤使用
                remaining = max(remaining, cooldown)
            # Refresh only bounded storage retention; event timestamps and strike deadlines preserve Redis semantics.
            _states[actor.key] = state
        # 将 remaining 交还调用方，作为 _local 的处理结果
        return remaining


async def _evaluate(ip: str | None, principal: str, *, record: bool) -> int:
    """Return remaining cooldown seconds from atomic shared state or a bounded outage fallback."""
    # Redis receives only opaque identifiers and positive, deployment-validated policy values.
    actors, target = _actors(ip, principal)
    # 按此处筛选与映射规则准备 keys，限定后续处理的数据范围
    keys = [actor.key + suffix for actor in actors for suffix in (":count", ":targets", ":strikes", ":cooldown")]
    # 按此处筛选与映射规则准备 limits，限定后续处理的数据范围
    limits = [value for actor in actors for value in (actor.window, actor.failures, actor.distinct)]
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 异步调用完成后保留 client，供 _evaluate 后续步骤使用
        client = await get_redis()
        # 根据 client 识别可提前完成的路径，避免继续执行后续步骤
        if client is not None:
            # 将 int、cast、Awaitable、client.eval、_SCRIPT 交还调用方，作为 _evaluate 的处理结果
            return int(
                await cast(
                    Awaitable[int],
                    client.eval(
                        _SCRIPT,
                        len(keys),
                        *keys,
                        "failure" if record else "check",
                        target,
                        settings.AUTH_COOLDOWN_BASE_SECONDS,
                        settings.AUTH_COOLDOWN_MAX_SECONDS,
                        _DAY,
                        uuid.uuid4().hex,
                        *limits,
                    ),
                )
            )
    # 捕获此处列出的异常，按该分支的规则处理失败
    except RedisError as exc:
        # Pool saturation must not mint a separate local allowance while healthy workers still use Redis.
        if (
            isinstance(exc, RedisConnectionError)
            and str(exc) == "No connection available."
            and isinstance(exc.__cause__, TimeoutError)
        ):
            # 终止 _evaluate 此条失败路径，将异常交给调用方决定后续处理
            raise HTTPException(status_code=503, detail="REDIS_POOL_BUSY", headers={"Retry-After": "1"}) from None
        # Service outages retain the project's local protection and reconnect behavior without logging identities.
        _logger.warning("Authentication guard storage unavailable; using local protection")
        # 等待 reset_redis 完成 _evaluate 此阶段的边界操作
        await reset_redis()
    # 将 _local、actors、target、record 交还调用方，作为 _evaluate 的处理结果
    return _local(actors, target, record=record)


async def check_attempt(ip: str | None, principal: str) -> int:
    """Check a source/account cooldown without changing its expiry or erasing its history."""
    # Callers run this before password or OTP verification, including when the submitted credential is correct.
    return await _evaluate(ip, principal, record=False)


async def record_failure(ip: str | None, principal: str) -> int:
    """Record a failed credential check and report any newly activated cooldown."""
    # Successful logins deliberately have no clearing operation for these longer observation windows.
    remaining = await _evaluate(ip, principal, record=True)
    # 依据 remaining 区分处理路径，保证 record_failure 只执行适用分支
    if remaining:
        # 记录 record_failure 此路径的可观察结果，供问题定位与运行追踪使用
        _logger.warning("Authentication abuse cooldown activated; retry_after_seconds=%d", remaining)
    # 将 remaining 交还调用方，作为 record_failure 的处理结果
    return remaining


def cooldown_response(seconds: int) -> JSONResponse:
    """Return a translated retry instruction with the same delay in HTTP headers and JSON."""
    # Neither the response nor its diagnostics disclose which account/source threshold was crossed.
    response: JSONResponse = error("AUTH_LOGIN_THROTTLED", 429, data={"retry_after": seconds}, seconds=seconds)
    # 经 str 取得 response.headers['Retry-After']，供 cooldown_response 后续步骤使用
    response.headers["Retry-After"] = str(seconds)
    # 保存 response.headers['Cache-Control'] 的阶段状态，供 cooldown_response 后续判断与输出复用
    response.headers["Cache-Control"] = "no-store"
    # 将 response 交还调用方，作为 cooldown_response 的处理结果
    return response
