"""Redis-backed atomic provider-account concurrency slots.

The backend is authoritative for cross-process capacity.  Every mutation is a
single Lua script using Redis TIME, so application clock skew cannot create or
extend a lease.  Expired ZSET members are reclaimed before each operation and
the backing keys also receive a bounded absolute TTL for idle cleanup.

（中文补充）原子性与回退策略：
- 临界区 = 单个 Lua 脚本（Redis 单线程执行天然互斥）。acquire 中的“清过期 ->
  按 lease_id 去重 -> 容量核对(ZCARD) -> 插入”必须整体原子，否则并发进程会同时
  通过容量检查而超卖 max_concurrency 个并发槽位；heartbeat/release 的围栏校验
  与写入同样必须原子，防止旧请求误改已被他人占用的槽位。
- 时间基准统一取 Redis TIME：应用时钟漂移既不能凭空创建租约，也不能顺延
  过期时间。
- 失败回退：Redis 不可用/异常统一抛 AccountLeaseBackendUnavailableError 让上层
  fail-closed；围栏不匹配抛 AccountLeaseFenceError；槽位 TTL 到期由脚本在每次
  操作前自动回收（purge_expired），是最终兜底路径。
"""

# 模块说明：实现 redis_account_slots 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Callable, Sequence 依赖，使 redis_account_slots 使用标准接口完成其职责
from collections.abc import Callable, Sequence

# 装配 UTC, datetime, timedelta 依赖，使 redis_account_slots 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 redis_account_slots 使用标准接口完成其职责
import hashlib

# 装配 secrets 依赖，使 redis_account_slots 使用标准接口完成其职责
import secrets

# 装配 Protocol 依赖，使 redis_account_slots 使用标准接口完成其职责
from typing import Protocol

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    AccountLeaseBackendUnavailableError,
    AccountLeaseFenceError,
    AccountLeaseSlotAcquireResult,
    AccountLeaseSlotClaim,
    AcquireAccountLeaseCommand,
    safe_code,
    utc_datetime,
)

# 复用共享边界 app.utils.redis_protocol，避免在本模块复制其规则
from app.utils.redis_protocol import positive_milliseconds, reply_int, reply_text


# 调用 datetime 获取 _EPOCH，供后续业务分支继续处理。
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
# 准备 _DEFAULT_KEY_PREFIX，作为当前流程的中间状态或输出数据。
_DEFAULT_KEY_PREFIX = "bustoken:supply:slot"
# 槽位键 TTL 宽限（5 分钟）：最后一个槽位过期后，ZSET/哈希键再保留 5 分钟用于
# 观测并等待 purge 路径，随后整体清理，避免空闲账户键无限累积。取值依据：
# 远大于单个租约 TTL，保证不会在租约仍活跃时误删键。
_DEFAULT_KEY_TTL_GRACE = timedelta(minutes=5)


# 准备 _ACQUIRE_SCRIPT，作为当前流程的中间状态或输出数据。
_ACQUIRE_SCRIPT = r"""
-- 原子获取槽位（临界区 = 整个脚本）：
-- 1) 清过期槽位（ZSET 分数即过期时间，同步删除 owners 哈希）；
-- 2) 同一 lease_id 重入：刷新 TTL 返回 REPLAYED——同一请求并发重试只占一个槽；
-- 3) 容量核对：ZCARD >= max_concurrency 则返回最早到期时刻作为 retry_at
--    （CAPACITY），调用方据此等待，避免忙轮询；
-- 4) 否则插入新槽位（claim_id + version=1 + TTL）。
-- 必须原子：核对与插入拆开会在并发下超卖并发容量。失败回退见模块注释。
local function redis_now_ms()
    local value = redis.call("TIME")
    return (tonumber(value[1]) * 1000) + math.floor(tonumber(value[2]) / 1000)
end

local function purge_expired(now_ms)
    local expired = redis.call("ZRANGEBYSCORE", KEYS[1], "-inf", now_ms)
    for _, lease_id in ipairs(expired) do
        redis.call("HDEL", KEYS[2], lease_id)
    end
    if #expired > 0 then
        redis.call("ZREMRANGEBYSCORE", KEYS[1], "-inf", now_ms)
    end
end

local function decode_claim(payload)
    if not payload then
        return nil
    end
    local claim_id, version, expires_at_ms = string.match(
        payload,
        "^([^|]+)|(%d+)|(%d+)$"
    )
    if not claim_id then
        return nil
    end
    return claim_id, tonumber(version), tonumber(expires_at_ms)
end

local function refresh_key_ttl(grace_ms)
    local latest = redis.call("ZREVRANGE", KEYS[1], 0, 0, "WITHSCORES")
    if #latest == 0 then
        redis.call("DEL", KEYS[1])
        redis.call("DEL", KEYS[2])
        return
    end
    local delete_at_ms = math.floor(tonumber(latest[2])) + grace_ms
    redis.call("PEXPIREAT", KEYS[1], delete_at_ms)
    redis.call("PEXPIREAT", KEYS[2], delete_at_ms)
end

local lease_id = ARGV[1]
local max_concurrency = tonumber(ARGV[2])
local lease_ttl_ms = tonumber(ARGV[3])
local proposed_claim_id = ARGV[4]
local key_ttl_grace_ms = tonumber(ARGV[5])
if not max_concurrency or max_concurrency < 1 or
   not lease_ttl_ms or lease_ttl_ms < 1 or
   not key_ttl_grace_ms or key_ttl_grace_ms < 1 then
    return {"CORRUPT"}
end

local now_ms = redis_now_ms()
purge_expired(now_ms)

local existing_payload = redis.call("HGET", KEYS[2], lease_id)
if existing_payload then
    local claim_id, version, expires_at_ms = decode_claim(existing_payload)
    local score = redis.call("ZSCORE", KEYS[1], lease_id)
    if not claim_id or not score or math.floor(tonumber(score)) ~= expires_at_ms then
        return {"CORRUPT"}
    end
    expires_at_ms = now_ms + lease_ttl_ms
    local refreshed_payload = claim_id .. "|" .. tostring(version) .. "|" .. tostring(expires_at_ms)
    redis.call("ZADD", KEYS[1], expires_at_ms, lease_id)
    redis.call("HSET", KEYS[2], lease_id, refreshed_payload)
    refresh_key_ttl(key_ttl_grace_ms)
    return {"REPLAYED", claim_id, tostring(version), tostring(expires_at_ms)}
end

if redis.call("ZSCORE", KEYS[1], lease_id) then
    return {"CORRUPT"}
end

if redis.call("ZCARD", KEYS[1]) >= max_concurrency then
    local earliest = redis.call("ZRANGE", KEYS[1], 0, 0, "WITHSCORES")
    if #earliest ~= 2 then
        return {"CORRUPT"}
    end
    refresh_key_ttl(key_ttl_grace_ms)
    return {"CAPACITY", tostring(math.floor(tonumber(earliest[2])))}
end

local expires_at_ms = now_ms + lease_ttl_ms
local version = 1
local payload = proposed_claim_id .. "|" .. tostring(version) .. "|" .. tostring(expires_at_ms)
redis.call("ZADD", KEYS[1], expires_at_ms, lease_id)
redis.call("HSET", KEYS[2], lease_id, payload)
refresh_key_ttl(key_ttl_grace_ms)
return {"ACQUIRED", proposed_claim_id, tostring(version), tostring(expires_at_ms)}
"""


# Read-only restoration never creates or extends a slot; Redis time remains the expiry authority.
_READ_CLAIM_SCRIPT = r"""
local payload = redis.call("HGET", KEYS[2], ARGV[1])
if not payload then return {"FENCE"} end
local claim_id, version, expires = string.match(payload, "^([^|]+)|(%d+)|(%d+)$")
local score = redis.call("ZSCORE", KEYS[1], ARGV[1])
if not claim_id or not score or tonumber(score) ~= tonumber(expires) or tonumber(version) < 1 then
    return {"CORRUPT"}
end
local clock = redis.call("TIME")
local now_ms = tonumber(clock[1]) * 1000 + math.floor(tonumber(clock[2]) / 1000)
if tonumber(expires) <= now_ms then return {"FENCE"} end
return {"CURRENT", claim_id, version, expires}
"""

# 准备 _HEARTBEAT_SCRIPT，作为当前流程的中间状态或输出数据。
_HEARTBEAT_SCRIPT = r"""
-- 原子续期（active -> renewed）：claim_id + version 围栏匹配才允许顺延 TTL 并
-- 递增版本。槽位已被释放/过期/他人接管（版本变化）时旧持有者的续期必须失败，
-- 否则可以无限期“复活”一个已不属于它的槽位。
local function redis_now_ms()
    local value = redis.call("TIME")
    return (tonumber(value[1]) * 1000) + math.floor(tonumber(value[2]) / 1000)
end

local function purge_expired(now_ms)
    local expired = redis.call("ZRANGEBYSCORE", KEYS[1], "-inf", now_ms)
    for _, lease_id in ipairs(expired) do
        redis.call("HDEL", KEYS[2], lease_id)
    end
    if #expired > 0 then
        redis.call("ZREMRANGEBYSCORE", KEYS[1], "-inf", now_ms)
    end
end

local function decode_claim(payload)
    if not payload then
        return nil
    end
    local claim_id, version, expires_at_ms = string.match(
        payload,
        "^([^|]+)|(%d+)|(%d+)$"
    )
    if not claim_id then
        return nil
    end
    return claim_id, tonumber(version), tonumber(expires_at_ms)
end

local function refresh_key_ttl(grace_ms)
    local latest = redis.call("ZREVRANGE", KEYS[1], 0, 0, "WITHSCORES")
    if #latest == 0 then
        redis.call("DEL", KEYS[1])
        redis.call("DEL", KEYS[2])
        return
    end
    local delete_at_ms = math.floor(tonumber(latest[2])) + grace_ms
    redis.call("PEXPIREAT", KEYS[1], delete_at_ms)
    redis.call("PEXPIREAT", KEYS[2], delete_at_ms)
end

local lease_id = ARGV[1]
local expected_claim_id = ARGV[2]
local expected_version = tonumber(ARGV[3])
local lease_ttl_ms = tonumber(ARGV[4])
local key_ttl_grace_ms = tonumber(ARGV[5])
if not expected_version or expected_version < 1 or
   not lease_ttl_ms or lease_ttl_ms < 1 or
   not key_ttl_grace_ms or key_ttl_grace_ms < 1 then
    return {"CORRUPT"}
end

local now_ms = redis_now_ms()
purge_expired(now_ms)

local payload = redis.call("HGET", KEYS[2], lease_id)
if not payload then
    return {"FENCE"}
end
local claim_id, version, old_expires_at_ms = decode_claim(payload)
local score = redis.call("ZSCORE", KEYS[1], lease_id)
if not claim_id or not score or math.floor(tonumber(score)) ~= old_expires_at_ms then
    return {"CORRUPT"}
end
if claim_id ~= expected_claim_id or version ~= expected_version then
    return {"FENCE"}
end

local new_version = version + 1
local expires_at_ms = now_ms + lease_ttl_ms
local new_payload = claim_id .. "|" .. tostring(new_version) .. "|" .. tostring(expires_at_ms)
redis.call("ZADD", KEYS[1], expires_at_ms, lease_id)
redis.call("HSET", KEYS[2], lease_id, new_payload)
refresh_key_ttl(key_ttl_grace_ms)
return {"HEARTBEAT", claim_id, tostring(new_version), tostring(expires_at_ms)}
"""


# 准备 _RELEASE_SCRIPT，作为当前流程的中间状态或输出数据。
_RELEASE_SCRIPT = r"""
-- 原子释放（active -> released）：围栏匹配后从 ZSET/哈希删除槽位。删除与校验
-- 必须同脚本完成，防止“校验通过后、删除前”被他人续期/重占导致误删。槽位
-- 不存在返回 FENCE（fail-closed），由上层判定为已过期释放路径。
local function redis_now_ms()
    local value = redis.call("TIME")
    return (tonumber(value[1]) * 1000) + math.floor(tonumber(value[2]) / 1000)
end

local function purge_expired(now_ms)
    local expired = redis.call("ZRANGEBYSCORE", KEYS[1], "-inf", now_ms)
    for _, lease_id in ipairs(expired) do
        redis.call("HDEL", KEYS[2], lease_id)
    end
    if #expired > 0 then
        redis.call("ZREMRANGEBYSCORE", KEYS[1], "-inf", now_ms)
    end
end

local function decode_claim(payload)
    if not payload then
        return nil
    end
    local claim_id, version, expires_at_ms = string.match(
        payload,
        "^([^|]+)|(%d+)|(%d+)$"
    )
    if not claim_id then
        return nil
    end
    return claim_id, tonumber(version), tonumber(expires_at_ms)
end

local function refresh_key_ttl(grace_ms)
    local latest = redis.call("ZREVRANGE", KEYS[1], 0, 0, "WITHSCORES")
    if #latest == 0 then
        redis.call("DEL", KEYS[1])
        redis.call("DEL", KEYS[2])
        return
    end
    local delete_at_ms = math.floor(tonumber(latest[2])) + grace_ms
    redis.call("PEXPIREAT", KEYS[1], delete_at_ms)
    redis.call("PEXPIREAT", KEYS[2], delete_at_ms)
end

local lease_id = ARGV[1]
local expected_claim_id = ARGV[2]
local expected_version = tonumber(ARGV[3])
local key_ttl_grace_ms = tonumber(ARGV[4])
if not expected_version or expected_version < 1 or
   not key_ttl_grace_ms or key_ttl_grace_ms < 1 then
    return {"CORRUPT"}
end

local now_ms = redis_now_ms()
purge_expired(now_ms)

local payload = redis.call("HGET", KEYS[2], lease_id)
if not payload then
    return {"FENCE"}
end
local claim_id, version, expires_at_ms = decode_claim(payload)
local score = redis.call("ZSCORE", KEYS[1], lease_id)
if not claim_id or not score or math.floor(tonumber(score)) ~= expires_at_ms then
    return {"CORRUPT"}
end
if claim_id ~= expected_claim_id or version ~= expected_version then
    return {"FENCE"}
end

redis.call("ZREM", KEYS[1], lease_id)
redis.call("HDEL", KEYS[2], lease_id)
refresh_key_ttl(key_ttl_grace_ms)
return {"RELEASED"}
"""


# 业务意图：异步 Redis ``EVAL`` 调用所需的最小适配器契约。
class AsyncRedisEval(Protocol):
    """异步 Redis ``EVAL`` 调用所需的最小适配器契约。"""

    # 业务意图：执行包含 Redis keys 和参数的 Lua 脚本并返回原始结果。
    async def eval(
        self,
        script: str,
        numkeys: int,
        *keys_and_args: object,
    ) -> object:
        """执行包含 Redis keys 和参数的 Lua 脚本并返回原始结果。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：以 fail-closed 方式实现 ``AccountLeaseSlotBackend`` 的 Redis 后端。
class RedisAccountLeaseSlotBackend:
    """以 fail-closed 方式实现 ``AccountLeaseSlotBackend`` 的 Redis 后端。"""

    # 业务意图：校验键前缀和 TTL 配置，并保存 Redis 客户端与 claim ID 生成器。
    def __init__(
        self,
        redis: AsyncRedisEval | None,
        *,
        key_prefix: str = _DEFAULT_KEY_PREFIX,
        key_ttl_grace: timedelta = _DEFAULT_KEY_TTL_GRACE,
        claim_id_factory: Callable[[], str] | None = None,
    ) -> None:
        """校验键前缀和 TTL 配置，并保存 Redis 客户端与 claim ID 生成器。"""

        # 准备 normalized_prefix，作为当前流程的中间状态或输出数据。
        normalized_prefix = key_prefix.strip() if isinstance(key_prefix, str) else ""
        # 键前缀会直接进入 Redis key；空白、花括号和换行可能破坏键隔离或 hash tag。
        if not normalized_prefix or any(character in normalized_prefix for character in "{}\r\n\t "):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("key_prefix is invalid")
        # 根据 not isinstance(key_ttl_grace, timedelta) or key_ttl_grace <= timedelta(0) 选择对应业务分支。
        if not isinstance(key_ttl_grace, timedelta) or key_ttl_grace <= timedelta(0):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("key_ttl_grace must be positive")
        # 准备 self._redis，作为当前流程的中间状态或输出数据。
        self._redis = redis
        # 准备 self._key_prefix，作为当前流程的中间状态或输出数据。
        self._key_prefix = normalized_prefix
        # 调用 _duration_ms 获取 self._key_ttl_grace_ms，供后续业务分支继续处理。
        self._key_ttl_grace_ms = _duration_ms(key_ttl_grace, "key_ttl_grace")
        # 准备 self._claim_id_factory，作为当前流程的中间状态或输出数据。
        self._claim_id_factory = claim_id_factory or self._new_claim_id

    # 业务意图：原子清理过期槽位、按 lease_id 幂等获取或返回容量重试时间。
    async def acquire(
        self,
        command: AcquireAccountLeaseCommand,
    ) -> AccountLeaseSlotAcquireResult:
        """原子清理过期槽位、按 lease_id 幂等获取或返回容量重试时间。"""

        # 调用 _lease_ttl_ms 获取 lease_ttl_ms，供后续业务分支继续处理。
        lease_ttl_ms = _lease_ttl_ms(command.now, command.expires_at)
        # 调用 safe_code 获取 proposed_claim_id，供后续业务分支继续处理。
        proposed_claim_id = safe_code(
            self._claim_id_factory(),
            "claim_id",
        )
        # 调用 _keys 获取 keys，供后续业务分支继续处理。
        keys = self._keys(command.scope_key, command.account_id)
        # 调用 _eval 获取 reply，供后续业务分支继续处理。
        reply = await self._eval(
            "acquire",
            _ACQUIRE_SCRIPT,
            keys,
            (
                command.lease_id,
                command.max_concurrency,
                lease_ttl_ms,
                proposed_claim_id,
                self._key_ttl_grace_ms,
            ),
        )
        # 调用 _reply_values 获取 values，供后续业务分支继续处理。
        values = _reply_values(reply, "acquire")
        # 调用 _reply_text 获取 status，供后续业务分支继续处理。
        status = _reply_text(values[0], "acquire status")
        # ACQUIRED/REPLAYED 都返回 claim；REPLAYED 不新增槽位，只刷新同一 lease_id 的期限。
        if status in {"ACQUIRED", "REPLAYED"}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return AccountLeaseSlotAcquireResult(
                claim=self._claim(
                    values,
                    scope_key=command.scope_key,
                    account_id=command.account_id,
                    lease_id=command.lease_id,
                    operation="acquire",
                ),
                retry_at=None,
            )
        # CAPACITY 只接受脚本返回的状态和一个毫秒时间戳，供上层等待后重试。
        if status == "CAPACITY" and len(values) == 2:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return AccountLeaseSlotAcquireResult(
                claim=None,
                retry_at=_datetime_from_epoch_ms(_reply_int(values[1], "capacity retry_at")),
            )
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _invalid_backend_reply("acquire")

    async def read_claim(
        self, *, scope_key: str, account_id: int, lease_id: str, now: datetime
    ) -> AccountLeaseSlotClaim:
        """Restore only the currently active Redis fence, without acquisition side effects."""
        # Validate caller time but let Redis TIME decide expiry, matching acquire/heartbeat clock semantics.
        utc_datetime(now, "now")
        # 异步调用完成后保留 reply，供 read_claim 后续步骤使用
        reply = await self._eval("read_claim", _READ_CLAIM_SCRIPT, self._keys(scope_key, account_id), (lease_id,))
        # 经 _reply_values 取得 values，供 read_claim 后续步骤使用
        values = _reply_values(reply, "read_claim")
        # 经 _reply_text 取得 status，供 read_claim 后续步骤使用
        status = _reply_text(values[0], "read_claim status")
        # 根据 status 识别可提前完成的路径，避免继续执行后续步骤
        if status == "CURRENT":
            # 将 self._claim、values、scope_key、account_id、lease_id 交还调用方，作为 read_claim 的处理结果
            return self._claim(
                values, scope_key=scope_key, account_id=account_id, lease_id=lease_id, operation="read_claim"
            )
        # Missing/expired claims fail closed rather than invoking acquisition with a fresh identity.
        if status == "FENCE":
            # 终止 read_claim 此条失败路径，将异常交给调用方决定后续处理
            raise AccountLeaseFenceError("Redis slot is missing or expired")
        # 终止 read_claim 此条失败路径，将异常交给调用方决定后续处理
        raise _invalid_backend_reply("read_claim")

    # 业务意图：按 claim ID 和版本原子续期槽位，返回递增版本的 claim。
    async def heartbeat(
        self,
        *,
        claim: AccountLeaseSlotClaim,
        expected_version: int,
        now: datetime,
        expires_at: datetime,
    ) -> AccountLeaseSlotClaim:
        """按 claim ID 和版本原子续期槽位，返回递增版本的 claim。"""

        # 调用 _positive_version 完成当前阶段的外部交互或状态处理。
        _positive_version(expected_version)
        # 调用 _lease_ttl_ms 获取 lease_ttl_ms，供后续业务分支继续处理。
        lease_ttl_ms = _lease_ttl_ms(now, expires_at)
        # 调用 _keys 获取 keys，供后续业务分支继续处理。
        keys = self._keys(claim.scope_key, claim.account_id)
        # 调用 _eval 获取 reply，供后续业务分支继续处理。
        reply = await self._eval(
            "heartbeat",
            _HEARTBEAT_SCRIPT,
            keys,
            (
                claim.lease_id,
                claim.claim_id,
                expected_version,
                lease_ttl_ms,
                self._key_ttl_grace_ms,
            ),
        )
        # 调用 _reply_values 获取 values，供后续业务分支继续处理。
        values = _reply_values(reply, "heartbeat")
        # 调用 _reply_text 获取 status，供后续业务分支继续处理。
        status = _reply_text(values[0], "heartbeat status")
        # 只有脚本确认围栏匹配才返回新的 claim；其余非法状态不能继续持有槽位。
        if status == "HEARTBEAT":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._claim(
                values,
                scope_key=claim.scope_key,
                account_id=claim.account_id,
                lease_id=claim.lease_id,
                operation="heartbeat",
            )
        # 根据 status == 'FENCE' 选择对应业务分支。
        if status == "FENCE":
            # 槽位已不存在或版本已变化，旧持有者不能复活或续期它。
            raise AccountLeaseFenceError("Redis slot heartbeat fence was rejected")
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _invalid_backend_reply("heartbeat")

    # 业务意图：按 claim ID 和版本原子删除槽位。
    async def release(
        self,
        *,
        claim: AccountLeaseSlotClaim,
        expected_version: int,
        now: datetime,
    ) -> None:
        """按 claim ID 和版本原子删除槽位。"""

        # 调用 _positive_version 完成当前阶段的外部交互或状态处理。
        _positive_version(expected_version)
        # 调用 utc_datetime 完成当前阶段的外部交互或状态处理。
        utc_datetime(now, "now")
        # 调用 _keys 获取 keys，供后续业务分支继续处理。
        keys = self._keys(claim.scope_key, claim.account_id)
        # 调用 _eval 获取 reply，供后续业务分支继续处理。
        reply = await self._eval(
            "release",
            _RELEASE_SCRIPT,
            keys,
            (
                claim.lease_id,
                claim.claim_id,
                expected_version,
                self._key_ttl_grace_ms,
            ),
        )
        # 调用 _reply_values 获取 values，供后续业务分支继续处理。
        values = _reply_values(reply, "release")
        # 调用 _reply_text 获取 status，供后续业务分支继续处理。
        status = _reply_text(values[0], "release status")
        # RELEASED 且只有状态字段表示脚本完成了预期删除。
        if status == "RELEASED" and len(values) == 1:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 根据 status == 'FENCE' 选择对应业务分支。
        if status == "FENCE":
            # 旧 claim 不得删除已被释放、过期或版本变化后的槽位。
            raise AccountLeaseFenceError("Redis slot release fence was rejected")
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _invalid_backend_reply("release")

    # 业务意图：执行 Redis Lua 脚本，并把连接/执行异常转换为后端不可用。
    async def _eval(
        self,
        operation: str,
        script: str,
        keys: tuple[str, str],
        arguments: Sequence[object],
    ) -> object:
        """执行 Redis Lua 脚本，并把连接/执行异常转换为后端不可用。"""

        # 未配置 Redis 时直接 fail-closed，不能退化为本地计数。
        if self._redis is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseBackendUnavailableError(f"Redis slot backend {operation} is unavailable")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # keys 和参数由同一个 EVAL 调用传入，脚本内部完成清理、校验和写入。
            return await self._redis.eval(
                script,
                len(keys),
                *keys,
                *arguments,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except AccountLeaseBackendUnavailableError:
            # 已经是稳定领域错误时保持其错误码和调用方处理语义。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 连接错误、协议错误等都意味着当前不能证明槽位状态，统一拒绝继续调度。
            raise AccountLeaseBackendUnavailableError(f"Redis slot backend {operation} failed") from exc

    # 业务意图：按作用域摘要和账户 ID 生成同一 Redis hash tag 下的两类键。
    def _keys(self, scope_key: str, account_id: int) -> tuple[str, str]:
        """按作用域摘要和账户 ID 生成同一 Redis hash tag 下的两类键。"""

        # 调用 hexdigest 获取 scope_digest，供后续业务分支继续处理。
        scope_digest = hashlib.sha256(scope_key.encode("utf-8")).hexdigest()
        # 准备 cluster_tag，作为当前流程的中间状态或输出数据。
        cluster_tag = f"{scope_digest}:{account_id}"
        # 准备 base，作为当前流程的中间状态或输出数据。
        base = f"{self._key_prefix}:{{{cluster_tag}}}"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{base}:leases", f"{base}:claims"

    # 业务意图：解析脚本返回的 claim 字段并构造领域 claim。
    @staticmethod
    def _claim(
        values: Sequence[object],
        *,
        scope_key: str,
        account_id: int,
        lease_id: str,
        operation: str,
    ) -> AccountLeaseSlotClaim:
        """解析脚本返回的 claim 字段并构造领域 claim。"""

        # claim 返回必须恰好包含状态、ID、版本和过期毫秒时间四项。
        if len(values) != 4:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise _invalid_backend_reply(operation)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return AccountLeaseSlotClaim(
                claim_id=_reply_text(values[1], f"{operation} claim_id"),
                scope_key=scope_key,
                account_id=account_id,
                lease_id=lease_id,
                expires_at=_datetime_from_epoch_ms(_reply_int(values[3], f"{operation} expires_at")),
                version=_reply_int(values[2], f"{operation} version"),
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except AccountLeaseBackendUnavailableError:
            # 字段转换已经产生稳定后端错误时不再包装。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (TypeError, ValueError) as exc:
            # Redis 返回形状或字段类型不符合契约，视为后端响应损坏。
            raise _invalid_backend_reply(operation) from exc

    # 业务意图：生成不可预测的本地 claim ID。
    @staticmethod
    def _new_claim_id() -> str:
        """生成不可预测的本地 claim ID。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"slot:{secrets.token_hex(16)}"


# 业务意图：Preserve slot TTL input semantics and round up to a positive millisecond.
def _duration_ms(value: timedelta, field_name: str) -> int:
    """Preserve slot TTL input semantics and round up to a positive millisecond."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return positive_milliseconds(value.total_seconds(), field_name)


# 业务意图：计算以 UTC 为基准的正租约 TTL 毫秒数。
def _lease_ttl_ms(now: datetime, expires_at: datetime) -> int:
    """计算以 UTC 为基准的正租约 TTL 毫秒数。"""

    # 调用 utc_datetime 获取 normalized_now，供后续业务分支继续处理。
    normalized_now = utc_datetime(now, "now")
    # 调用 utc_datetime 获取 normalized_expiry，供后续业务分支继续处理。
    normalized_expiry = utc_datetime(expires_at, "expires_at")
    # 过期时刻必须严格晚于当前时刻，否则 Redis 立即清除该槽位。
    if normalized_expiry <= normalized_now:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("lease expiry must follow now")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _duration_ms(normalized_expiry - normalized_now, "lease TTL")


# 业务意图：校验 Redis claim 版本为正整数且不是 bool。
def _positive_version(value: int) -> int:
    """校验 Redis claim 版本为正整数且不是 bool。"""

    # 根据 isinstance(value, bool) or not isinstance(value, int) or value <= 0 选择对应业务分支。
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("expected_version must be a positive integer")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：校验 Redis 返回为非空列表或元组。
def _reply_values(reply: object, operation: str) -> Sequence[object]:
    """校验 Redis 返回为非空列表或元组。"""

    # 空或其他类型无法表达脚本状态，统一转为非法后端响应。
    if not isinstance(reply, (list, tuple)) or not reply:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _invalid_backend_reply(operation)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return reply


# 业务意图：Adapt shared Redis parsing to this backend's error contract.
def _reply_text(value: object, field_name: str) -> str:
    """Adapt shared Redis parsing to this backend's error contract."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return reply_text(value, field_name, error_type=AccountLeaseBackendUnavailableError, source="Redis slot backend")


# 业务意图：Adapt shared Redis parsing to this backend's error contract.
def _reply_int(value: object, field_name: str) -> int:
    """Adapt shared Redis parsing to this backend's error contract."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return reply_int(value, field_name, error_type=AccountLeaseBackendUnavailableError, source="Redis slot backend")


# 业务意图：将 Redis epoch 毫秒转换成 UTC 时间。
def _datetime_from_epoch_ms(value: int) -> datetime:
    """将 Redis epoch 毫秒转换成 UTC 时间。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _EPOCH + timedelta(milliseconds=value)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OverflowError as exc:
        # 超出 datetime 可表示范围时，不能构造可用的重试或过期时间。
        raise AccountLeaseBackendUnavailableError("Redis slot backend returned an invalid timestamp") from exc


# 业务意图：构造指定操作的非法 Redis 响应错误。
def _invalid_backend_reply(operation: str) -> AccountLeaseBackendUnavailableError:
    """构造指定操作的非法 Redis 响应错误。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AccountLeaseBackendUnavailableError(f"Redis slot backend {operation} returned an invalid response")


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["RedisAccountLeaseSlotBackend"]
