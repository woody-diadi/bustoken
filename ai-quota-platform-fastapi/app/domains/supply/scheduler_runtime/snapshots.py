"""Redis scheduler snapshots, bounded DB fallback, and rebuild orchestration.

（中文补充）架构与一致性说明：
- 数据流：数据库是唯一事实来源，Redis 快照只是带围栏的读缓存；快照由
  outbox 事件驱动重建（SnapshotOutboxPoller），也由 PeriodicSnapshotRebuilder
  按周期兜底刷新。
- 并发写入一致性：每个快照携带 (version, fencing_token, outbox_watermark)。
  publish 走单个 Lua 脚本做 CAS——围栏/版本/水位任一落后即拒绝写入，因此并发
  重建者中只会有一个成功，且快照水位只会单调前进，读方永远不会看到倒退数据。
- 失败回退：快照读 MISS/STALE/后端不可用一律回退数据库；回退受 FallbackQpsLimiter
  限流（防止缓存失效时打爆数据库），超限直接抛 SnapshotFallbackRateLimitedError
  让调用方快速降级；重建失败保留旧快照，由 poller 指数退避重试。
"""

# 模块说明：实现 snapshots 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 snapshots 使用标准接口完成其职责
import asyncio

# 装配 deque 依赖，使 snapshots 使用标准接口完成其职责
from collections import deque

# 装配 Awaitable, Callable, Mapping, Sequence 依赖，使 snapshots 使用标准接口完成其职责
from collections.abc import Awaitable, Callable, Mapping, Sequence

# 装配 dataclass 依赖，使 snapshots 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime, timedelta 依赖，使 snapshots 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 snapshots 使用标准接口完成其职责
from decimal import Decimal

# 装配 Enum, StrEnum 依赖，使 snapshots 使用标准接口完成其职责
from enum import Enum, StrEnum

# 装配 hashlib 依赖，使 snapshots 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 snapshots 使用标准接口完成其职责
import json

# 装配 math 依赖，使 snapshots 使用标准接口完成其职责
import math

# 装配 time 依赖，使 snapshots 使用标准接口完成其职责
import time

# 装配 Protocol, TypeVar 依赖，使 snapshots 使用标准接口完成其职责
from typing import Protocol, TypeVar

# 复用共享边界 app.core.redis_cache_versions，避免在本模块复制其规则
from app.core.redis_cache_versions import REDIS_CACHE_VERSIONS

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    CandidateFacts,
    CandidateRepository,
    CredentialReadiness,
    NativeBalance,
    PoolRoute,
    SchedulingRequest,
    UpstreamWindow,
    UpstreamWindowStatus,
    WindowType,
    model_name,
    nonnegative_int,
    positive_id,
    scope_key,
    utc_datetime,
)

# 复用共享边界 app.utils.redis_protocol，避免在本模块复制其规则
from app.utils.redis_protocol import duration_ms as _duration_ms

# 复用共享边界 app.utils.redis_protocol，避免在本模块复制其规则
from app.utils.redis_protocol import duration_seconds as _duration_seconds

# 复用共享边界 app.utils.redis_protocol，避免在本模块复制其规则
from app.utils.redis_protocol import reply_int, reply_text


# 调用 datetime 获取 _EPOCH，供后续业务分支继续处理。
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
# 准备 _DEFAULT_KEY_PREFIX，作为当前流程的中间状态或输出数据。
_DEFAULT_KEY_PREFIX = "bustoken:supply:snapshot"
# 过期快照的保留时长（10 分钟）：数据过期（data_fresh_until）后快照不会立即
# 删除，而是保留一段“脏读窗口”供监控/观测，同时避免无效快照无限占内存。
# 取值依据：远大于最慢的重建间隔，保证重建失败时仍有旧数据可读。
_DEFAULT_STALE_RETENTION = timedelta(minutes=10)
# 键与载荷共用格式版本；冷读回源不改租约、围栏及水位语义。
_SNAPSHOT_SCHEMA = REDIS_CACHE_VERSIONS["supply_snapshot"]
# 调用 TypeVar 获取 TFallback，供后续业务分支继续处理。
TFallback = TypeVar("TFallback")


# 准备 _PUBLISH_SCRIPT，作为当前流程的中间状态或输出数据。
_PUBLISH_SCRIPT = r"""
-- 原子发布（临界区 = 整个脚本，Redis 单线程执行保证互斥）：
-- 1) 时间基准使用 Redis TIME，避免应用时钟偏移造成过期/续期错乱；
-- 2) 参数校验 + 新鲜度检查（fresh_until 必须晚于当前 Redis 时间）；
-- 3) 围栏 CAS：incoming_fence < 当前围栏、或同围栏下版本不更高、或水位
--    更低，一律判 STALE 拒绝——并发发布者中只有一个能写入，保证快照只
--    前进不后退（与 outbox 水位单调性对应）；
-- 4) HSET + PEXPIREAT 在同一脚本内完成：若拆成两条命令，中间穿插的读方
--    可能读到“新版本旧 TTL”的中间态。
-- 失败回退：调用方收到 STALE/EXPIRED 后丢弃本次发布结果，依赖 poller/
-- rebuilder 的下轮重建；Redis 不可用则由 _eval 统一抛
-- SnapshotBackendUnavailableError，读方回退数据库。
local function redis_now_ms()
    local value = redis.call("TIME")
    return (tonumber(value[1]) * 1000) + math.floor(tonumber(value[2]) / 1000)
end

local incoming_version = tonumber(ARGV[1])
local incoming_fence = tonumber(ARGV[2])
local incoming_watermark = tonumber(ARGV[3])
local generated_at_ms = tonumber(ARGV[4])
local fresh_until_ms = tonumber(ARGV[5])
local payload = ARGV[6]
local stale_retention_ms = tonumber(ARGV[7])
if not incoming_version or incoming_version < 1 or
   not incoming_fence or incoming_fence < 1 or
   not incoming_watermark or incoming_watermark < 0 or
   not generated_at_ms or not fresh_until_ms or fresh_until_ms <= generated_at_ms or
   not stale_retention_ms or stale_retention_ms < 1 then
    return {"CORRUPT"}
end
if fresh_until_ms <= redis_now_ms() then
    return {"EXPIRED"}
end

local current_fence = tonumber(redis.call("HGET", KEYS[1], "fencing_token") or "0")
local current_version = tonumber(redis.call("HGET", KEYS[1], "version") or "0")
local current_watermark = tonumber(redis.call("HGET", KEYS[1], "outbox_watermark") or "0")
if incoming_fence < current_fence or
   (incoming_fence == current_fence and incoming_version <= current_version) or
   incoming_watermark < current_watermark then
    return {"STALE", tostring(current_version), tostring(current_fence), tostring(current_watermark)}
end

redis.call(
    "HSET",
    KEYS[1],
    "version", tostring(incoming_version),
    "fencing_token", tostring(incoming_fence),
    "outbox_watermark", tostring(incoming_watermark),
    "generated_at_ms", tostring(generated_at_ms),
    "data_fresh_until_ms", tostring(fresh_until_ms),
    "payload", payload
)
redis.call("PEXPIREAT", KEYS[1], fresh_until_ms + stale_retention_ms)
return {"APPLIED"}
"""


# 准备 _READ_SCRIPT，作为当前流程的中间状态或输出数据。
_READ_SCRIPT = r"""
-- 原子读：单个脚本一次性取出哈希全部字段，避免“部分字段已被并发发布覆盖”
-- 的中间态；返回 Redis TIME 作为 server_time，使“新鲜度判断”基于 Redis 时钟
-- 而非应用时钟。MISS/CORRUPT 时调用方回退数据库。
local function redis_now_ms()
    local value = redis.call("TIME")
    return (tonumber(value[1]) * 1000) + math.floor(tonumber(value[2]) / 1000)
end

local now_ms = redis_now_ms()
if redis.call("EXISTS", KEYS[1]) == 0 then
    return {"MISS", tostring(now_ms)}
end
local version = redis.call("HGET", KEYS[1], "version")
local fencing_token = redis.call("HGET", KEYS[1], "fencing_token")
local outbox_watermark = redis.call("HGET", KEYS[1], "outbox_watermark")
local generated_at_ms = redis.call("HGET", KEYS[1], "generated_at_ms")
local data_fresh_until_ms = redis.call("HGET", KEYS[1], "data_fresh_until_ms")
local payload = redis.call("HGET", KEYS[1], "payload")
if not version or not fencing_token or not outbox_watermark or
   not generated_at_ms or not data_fresh_until_ms or not payload then
    return {"CORRUPT", tostring(now_ms)}
end
return {
    "HIT",
    version,
    fencing_token,
    outbox_watermark,
    generated_at_ms,
    data_fresh_until_ms,
    payload,
    tostring(now_ms)
}
"""


# 准备 _INVALIDATE_SCRIPT，作为当前流程的中间状态或输出数据。
_INVALIDATE_SCRIPT = r"""
-- 失效删除带围栏：必须与当前 fencing_token 一致才允许 DEL，防止调用方删除
-- 已被更高围栏重新发布的快照（误删新数据）。围栏不匹配抛 SnapshotFenceError，
-- 由调用方决定重试或放弃；键不存在视为幂等成功（MISSING）。
local expected_fence = tonumber(ARGV[1])
if not expected_fence or expected_fence < 1 then
    return {"CORRUPT"}
end
if redis.call("EXISTS", KEYS[1]) == 0 then
    return {"MISSING"}
end
local current_fence = tonumber(redis.call("HGET", KEYS[1], "fencing_token") or "0")
if current_fence ~= expected_fence then
    return {"FENCE", tostring(current_fence)}
end
redis.call("DEL", KEYS[1])
return {"INVALIDATED"}
"""


# 业务意图：调度快照读写和回退流程的错误基类。
class SnapshotError(RuntimeError):
    """调度快照读写和回退流程的错误基类。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "SCHEDULER_SNAPSHOT_ERROR"


# 业务意图：Redis 快照后端不可用或返回无法解析的数据。
class SnapshotBackendUnavailableError(SnapshotError):
    """Redis 快照后端不可用或返回无法解析的数据。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "SCHEDULER_SNAPSHOT_BACKEND_UNAVAILABLE"


# 业务意图：快照失效操作携带的 fencing_token 已不是当前版本。
class SnapshotFenceError(SnapshotError):
    """快照失效操作携带的 fencing_token 已不是当前版本。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "SCHEDULER_SNAPSHOT_FENCE_CONFLICT"


# 业务意图：数据库回退超过进程内 QPS 限制。
class SnapshotFallbackRateLimitedError(SnapshotError):
    """数据库回退超过进程内 QPS 限制。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "SCHEDULER_SNAPSHOT_DB_FALLBACK_RATE_LIMITED"


# 业务意图：快照回退的数据源超时或返回失败。
class SnapshotSourceUnavailableError(SnapshotError):
    """快照回退的数据源超时或返回失败。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "SCHEDULER_SNAPSHOT_SOURCE_UNAVAILABLE"


# 业务意图：快照读取结果：命中、缺失或已过新鲜期。
class SnapshotReadStatus(StrEnum):
    """快照读取结果：命中、缺失或已过新鲜期。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 snapshots 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 HIT，作为当前流程的中间状态或输出数据。
    HIT = "hit"
    # 准备 MISS，作为当前流程的中间状态或输出数据。
    MISS = "miss"
    # 准备 STALE，作为当前流程的中间状态或输出数据。
    STALE = "stale"


# 业务意图：候选快照的企业、池和请求模型组成的缓存作用域。
@dataclass(frozen=True, order=True)
class SnapshotBucket:
    """候选快照的企业、池和请求模型组成的缓存作用域。"""

    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 pool_id，作为当前流程的中间状态或输出数据。
    pool_id: int
    # 准备 requested_model，作为当前流程的中间状态或输出数据。
    requested_model: str
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int

    # 业务意图：校验快照桶的企业作用域、池 ID 和模型名。
    def __post_init__(self) -> None:
        """校验快照桶的企业作用域、池 ID 和模型名。"""

        # 调用 scope_key 完成当前阶段的外部交互或状态处理。
        scope_key(self.scope_key)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.enterprise_id, "enterprise_id")
        # system 或对应 enterprise:<id> 才能和企业字段共同构成合法桶。
        if self.scope_key not in {"system", f"enterprise:{self.enterprise_id}"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("snapshot scope_key does not match enterprise_id")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.pool_id, "pool_id")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "requested_model",
            model_name(self.requested_model, "requested_model"),
        )

    # 业务意图：从调度请求提取缓存桶身份，不包含额度估算等请求级字段。
    @classmethod
    def from_request(cls, request: SchedulingRequest) -> SnapshotBucket:
        """从调度请求提取缓存桶身份，不包含额度估算等请求级字段。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            scope_key=request.scope_key,
            pool_id=request.pool_id,
            requested_model=request.requested_model,
            enterprise_id=request.enterprise_id,
        )


# 业务意图：快照版本、围栏、水位和 Redis 时钟有效期元数据。
@dataclass(frozen=True)
class SnapshotMetadata:
    """快照版本、围栏、水位和 Redis 时钟有效期元数据。"""

    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int
    # 准备 fencing_token，作为当前流程的中间状态或输出数据。
    fencing_token: int
    # 准备 outbox_watermark，作为当前流程的中间状态或输出数据。
    outbox_watermark: int
    # 准备 generated_at，作为当前流程的中间状态或输出数据。
    generated_at: datetime
    # 准备 data_fresh_until，作为当前流程的中间状态或输出数据。
    data_fresh_until: datetime

    # 业务意图：校验版本/水位数值并确保 fresh_until 晚于生成时间。
    def __post_init__(self) -> None:
        """校验版本/水位数值并确保 fresh_until 晚于生成时间。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.version, "snapshot version")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.fencing_token, "snapshot fencing_token")
        # 调用 nonnegative_int 完成当前阶段的外部交互或状态处理。
        nonnegative_int(self.outbox_watermark, "outbox_watermark")
        # 调用 utc_datetime 获取 generated_at，供后续业务分支继续处理。
        generated_at = utc_datetime(self.generated_at, "generated_at")
        # 调用 utc_datetime 获取 data_fresh_until，供后续业务分支继续处理。
        data_fresh_until = utc_datetime(
            self.data_fresh_until,
            "data_fresh_until",
        )
        # 快照若生成后立即过期，读方无法区分有效数据和失效数据。
        if data_fresh_until <= generated_at:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("data_fresh_until must follow generated_at")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "generated_at", generated_at)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "data_fresh_until", data_fresh_until)


# 业务意图：同一快照桶内按稳定身份排序的候选事实集合。
@dataclass(frozen=True)
class CandidateSnapshot:
    """同一快照桶内按稳定身份排序的候选事实集合。"""

    # 准备 bucket，作为当前流程的中间状态或输出数据。
    bucket: SnapshotBucket
    # 准备 candidates，作为当前流程的中间状态或输出数据。
    candidates: tuple[CandidateFacts, ...]
    # 准备 metadata，作为当前流程的中间状态或输出数据。
    metadata: SnapshotMetadata

    # 业务意图：排序候选并拒绝跨桶或重复账户。
    def __post_init__(self) -> None:
        """排序候选并拒绝跨桶或重复账户。"""

        # 调用 tuple 获取 candidates，供后续业务分支继续处理。
        candidates = tuple(
            sorted(
                self.candidates,
                key=lambda item: (
                    item.scope_key,
                    item.pool_id,
                    item.provider_id,
                    item.account_id,
                ),
            )
        )
        # 每个候选必须属于当前桶，否则缓存可能把其他池/租户数据返回给本请求。
        if any(
            candidate.scope_key != self.bucket.scope_key or candidate.pool_id != self.bucket.pool_id
            for candidate in candidates
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("candidate snapshot contains a foreign bucket")
        # 准备 identities，作为当前流程的中间状态或输出数据。
        identities = [(candidate.provider_id, candidate.account_id) for candidate in candidates]
        # 同一供应商账户不能在一个快照中出现两次，否则评分会重复使用它。
        if len(identities) != len(set(identities)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("candidate snapshot contains duplicate accounts")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "candidates", candidates)


# 业务意图：一个池的路由快照；route 为空表示缓存了“无路由”结果。
@dataclass(frozen=True)
class RouteSnapshot:
    """一个池的路由快照；route 为空表示缓存了“无路由”结果。"""

    # 准备 pool_id，作为当前流程的中间状态或输出数据。
    pool_id: int
    # 准备 route，作为当前流程的中间状态或输出数据。
    route: PoolRoute | None
    # 准备 metadata，作为当前流程的中间状态或输出数据。
    metadata: SnapshotMetadata

    # 业务意图：校验池 ID，并确保非空路由属于同一个池。
    def __post_init__(self) -> None:
        """校验池 ID，并确保非空路由属于同一个池。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.pool_id, "pool_id")
        # None 是合法的缺失路由；有路由时不允许携带其他池的元数据。
        if self.route is not None and self.route.pool_id != self.pool_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("route snapshot pool_id mismatch")


# 业务意图：返回快照状态、可选数据和 Redis server_time。
@dataclass(frozen=True)
class SnapshotReadResult:
    """返回快照状态、可选数据和 Redis server_time。"""

    # 准备 status，作为当前流程的中间状态或输出数据。
    status: SnapshotReadStatus
    # 准备 snapshot，作为当前流程的中间状态或输出数据。
    snapshot: CandidateSnapshot | RouteSnapshot | None
    # 准备 server_time，作为当前流程的中间状态或输出数据。
    server_time: datetime

    # 业务意图：校验状态枚举、服务端时间及 MISS/HIT 数据的互斥关系。
    def __post_init__(self) -> None:
        """校验状态枚举、服务端时间及 MISS/HIT 数据的互斥关系。"""

        # 根据 not isinstance(self.status, SnapshotReadStatus) 选择对应业务分支。
        if not isinstance(self.status, SnapshotReadStatus):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "status", SnapshotReadStatus(self.status))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "server_time",
            utc_datetime(self.server_time, "server_time"),
        )
        # MISS 表示键不存在或无可读快照，不能同时携带旧数据。
        if self.status is SnapshotReadStatus.MISS and self.snapshot is not None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("snapshot miss must not contain a snapshot")
        # HIT/STALE 都必须能提供快照对象，供调用方决定直接使用或回退数据库。
        if self.status is not SnapshotReadStatus.MISS and self.snapshot is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("snapshot hit/stale requires a snapshot")


# 业务意图：异步 Redis EVAL 的最小调用契约。
class AsyncRedisEval(Protocol):
    """异步 Redis EVAL 的最小调用契约。"""

    # 业务意图：执行快照 Lua 脚本并返回原始状态数组。
    async def eval(
        self,
        script: str,
        numkeys: int,
        *keys_and_args: object,
    ) -> object:
        """执行快照 Lua 脚本并返回原始状态数组。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：候选和路由快照读取契约。
class SchedulerSnapshotReader(Protocol):
    """候选和路由快照读取契约。"""

    # 业务意图：按桶读取候选快照。
    async def read_candidates(
        self,
        bucket: SnapshotBucket,
    ) -> SnapshotReadResult:
        """按桶读取候选快照。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按池读取路由快照。
    async def read_route(self, pool_id: int) -> SnapshotReadResult:
        """按池读取路由快照。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：带版本、围栏和水位 CAS 的 Redis 调度快照存储。
class RedisSchedulerSnapshotStore:
    """带版本、围栏和水位 CAS 的 Redis 调度快照存储。"""

    # 业务意图：校验键前缀和旧快照保留时长，并保存 Redis 客户端。
    def __init__(
        self,
        redis: AsyncRedisEval | None,
        *,
        key_prefix: str = _DEFAULT_KEY_PREFIX,
        stale_retention: timedelta = _DEFAULT_STALE_RETENTION,
    ) -> None:
        """校验键前缀和旧快照保留时长，并保存 Redis 客户端。"""

        # 准备 normalized_prefix，作为当前流程的中间状态或输出数据。
        normalized_prefix = key_prefix.strip() if isinstance(key_prefix, str) else ""
        # 前缀直接参与键生成，禁止空白/花括号/换行破坏缓存隔离或 hash tag。
        if not normalized_prefix or any(character in normalized_prefix for character in "{}\r\n\t "):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("key_prefix is invalid")
        # 准备 self._redis，作为当前流程的中间状态或输出数据。
        self._redis = redis
        # 准备 self._key_prefix，作为当前流程的中间状态或输出数据。
        self._key_prefix = normalized_prefix
        # 调用 _duration_ms 获取 self._stale_retention_ms，供后续业务分支继续处理。
        self._stale_retention_ms = _duration_ms(
            stale_retention,
            "stale_retention",
        )

    # 业务意图：序列化并尝试 CAS 发布候选快照，返回是否实际写入。
    async def publish_candidates(self, snapshot: CandidateSnapshot) -> bool:
        """序列化并尝试 CAS 发布候选快照，返回是否实际写入。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._publish(
            self._candidate_key(snapshot.bucket),
            snapshot.metadata,
            serialize_candidate_snapshot(snapshot),
        )

    # 业务意图：序列化并尝试 CAS 发布池路由快照。
    async def publish_route(self, snapshot: RouteSnapshot) -> bool:
        """序列化并尝试 CAS 发布池路由快照。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._publish(
            self._route_key(snapshot.pool_id),
            snapshot.metadata,
            serialize_route_snapshot(snapshot),
        )

    # 业务意图：读取并解码候选快照，MISS/STALE 由调用方决定是否回退。
    async def read_candidates(
        self,
        bucket: SnapshotBucket,
    ) -> SnapshotReadResult:
        """读取并解码候选快照，MISS/STALE 由调用方决定是否回退。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._read(
            self._candidate_key(bucket),
            deserialize_candidate_snapshot,
        )

    # 业务意图：校验池 ID 后读取并解码路由快照。
    async def read_route(self, pool_id: int) -> SnapshotReadResult:
        """校验池 ID 后读取并解码路由快照。"""

        # 无效池 ID 不能进入缓存键生成，先在应用层拒绝。
        positive_id(pool_id, "pool_id")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._read(
            self._route_key(pool_id),
            deserialize_route_snapshot,
        )

    # 业务意图：按期望 fencing_token 失效候选快照，避免删除更高围栏数据。
    async def invalidate_candidates(
        self,
        bucket: SnapshotBucket,
        *,
        expected_fencing_token: int,
    ) -> bool:
        """按期望 fencing_token 失效候选快照，避免删除更高围栏数据。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._invalidate(
            self._candidate_key(bucket),
            expected_fencing_token=expected_fencing_token,
        )

    # 业务意图：按期望 fencing_token 失效路由快照。
    async def invalidate_route(
        self,
        pool_id: int,
        *,
        expected_fencing_token: int,
    ) -> bool:
        """按期望 fencing_token 失效路由快照。"""

        # 路由键生成前验证池 ID，保证键作用域合法。
        positive_id(pool_id, "pool_id")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._invalidate(
            self._route_key(pool_id),
            expected_fencing_token=expected_fencing_token,
        )

    # 业务意图：执行 Redis 发布脚本并解析 APPLIED、STALE 或 EXPIRED 结果。
    async def _publish(
        self,
        key: str,
        metadata: SnapshotMetadata,
        payload: bytes,
    ) -> bool:
        """执行 Redis 发布脚本并解析 APPLIED、STALE 或 EXPIRED 结果。"""

        # 调用 _eval 获取 reply，供后续业务分支继续处理。
        reply = await self._eval(
            "publish",
            _PUBLISH_SCRIPT,
            (key,),
            (
                metadata.version,
                metadata.fencing_token,
                metadata.outbox_watermark,
                _epoch_ms(metadata.generated_at),
                _epoch_ms(metadata.data_fresh_until),
                payload,
                self._stale_retention_ms,
            ),
        )
        # 调用 _reply_values 获取 values，供后续业务分支继续处理。
        values = _reply_values(reply, "publish")
        # 调用 _reply_text 获取 status，供后续业务分支继续处理。
        status = _reply_text(values[0], "publish status")
        # APPLIED 且只有状态字段表示本次元数据通过脚本 CAS 并已写入。
        if status == "APPLIED" and len(values) == 1:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True
        # 根据 status == 'STALE' and len(values) == 4 选择对应业务分支。
        if status == "STALE" and len(values) == 4:
            # 旧版本/围栏/水位被拒绝；解析当前值以确认响应形状，但不覆盖当前快照。
            _reply_int(values[1], "current snapshot version")
            # 调用 _reply_int 完成当前阶段的外部交互或状态处理。
            _reply_int(values[2], "current snapshot fencing_token")
            # 调用 _reply_int 完成当前阶段的外部交互或状态处理。
            _reply_int(values[3], "current outbox_watermark")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
        # 根据 status == 'EXPIRED' and len(values) == 1 选择对应业务分支。
        if status == "EXPIRED" and len(values) == 1:
            # fresh_until 已经过去，调用方等待下一轮重建，不把过期数据写入缓存。
            return False
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _invalid_backend_reply("publish")

    # 业务意图：执行 Redis 读取脚本，解码载荷并按 server_time 标记 HIT 或 STALE。
    async def _read(
        self,
        key: str,
        decoder: Callable[[bytes, SnapshotMetadata], CandidateSnapshot | RouteSnapshot],
    ) -> SnapshotReadResult:
        """执行 Redis 读取脚本，解码载荷并按 server_time 标记 HIT 或 STALE。"""

        # 调用 _eval 获取 reply，供后续业务分支继续处理。
        reply = await self._eval("read", _READ_SCRIPT, (key,), ())
        # 调用 _reply_values 获取 values，供后续业务分支继续处理。
        values = _reply_values(reply, "read")
        # 调用 _reply_text 获取 status，供后续业务分支继续处理。
        status = _reply_text(values[0], "read status")
        # MISS 只携带服务端时间，调用方应走数据库回退而不是使用空快照。
        if status == "MISS" and len(values) == 2:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return SnapshotReadResult(
                status=SnapshotReadStatus.MISS,
                snapshot=None,
                server_time=_datetime_from_epoch_ms(_reply_int(values[1], "read server_time")),
            )
        # 根据 status != 'HIT' or len(values) != 8 选择对应业务分支。
        if status != "HIT" or len(values) != 8:
            # 非 HIT 或字段数量不符说明后端响应损坏，不能猜测部分字段含义。
            raise _invalid_backend_reply("read")
        # 调用 SnapshotMetadata 获取 metadata，供后续业务分支继续处理。
        metadata = SnapshotMetadata(
            version=_reply_int(values[1], "snapshot version"),
            fencing_token=_reply_int(values[2], "snapshot fencing_token"),
            outbox_watermark=_reply_int(values[3], "outbox_watermark"),
            generated_at=_datetime_from_epoch_ms(_reply_int(values[4], "generated_at")),
            data_fresh_until=_datetime_from_epoch_ms(_reply_int(values[5], "data_fresh_until")),
        )
        # 调用 _reply_bytes 获取 payload，供后续业务分支继续处理。
        payload = _reply_bytes(values[6], "snapshot payload")
        # 调用 _datetime_from_epoch_ms 获取 server_time，供后续业务分支继续处理。
        server_time = _datetime_from_epoch_ms(_reply_int(values[7], "read server_time"))
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 decoder 获取 snapshot，供后续业务分支继续处理。
            snapshot = decoder(payload, metadata)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except SnapshotError:
            # 领域错误已带有稳定错误语义，保持原样传播。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            # JSON/字段形状错误代表缓存内容不可用，转换为后端错误触发回退。
            raise SnapshotBackendUnavailableError("scheduler snapshot payload is invalid") from exc
        # server_time 由 Redis 提供；数据新鲜截止时间未来才算 HIT，否则保留 STALE 结果。
        return SnapshotReadResult(
            status=(SnapshotReadStatus.HIT if metadata.data_fresh_until > server_time else SnapshotReadStatus.STALE),
            snapshot=snapshot,
            server_time=server_time,
        )

    # 业务意图：执行带 fencing_token 校验的失效脚本并解析删除结果。
    async def _invalidate(
        self,
        key: str,
        *,
        expected_fencing_token: int,
    ) -> bool:
        """执行带 fencing_token 校验的失效脚本并解析删除结果。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(expected_fencing_token, "expected_fencing_token")
        # 调用 _eval 获取 reply，供后续业务分支继续处理。
        reply = await self._eval(
            "invalidate",
            _INVALIDATE_SCRIPT,
            (key,),
            (expected_fencing_token,),
        )
        # 调用 _reply_values 获取 values，供后续业务分支继续处理。
        values = _reply_values(reply, "invalidate")
        # 调用 _reply_text 获取 status，供后续业务分支继续处理。
        status = _reply_text(values[0], "invalidate status")
        # 实际删除成功才返回 True。
        if status == "INVALIDATED" and len(values) == 1:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True
        # 根据 status == 'MISSING' and len(values) == 1 选择对应业务分支。
        if status == "MISSING" and len(values) == 1:
            # 键不存在视为幂等成功的“没有可删除数据”，不抛异常。
            return False
        # 根据 status == 'FENCE' and len(values) == 2 选择对应业务分支。
        if status == "FENCE" and len(values) == 2:
            # 当前围栏不同，拒绝删除可能由更新者写入的新快照。
            _reply_int(values[1], "current fencing_token")
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SnapshotFenceError("scheduler snapshot invalidation fence was rejected")
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _invalid_backend_reply("invalidate")

    # 业务意图：执行 Redis Lua 脚本并把连接/执行异常转为后端不可用。
    async def _eval(
        self,
        operation: str,
        script: str,
        keys: tuple[str, ...],
        arguments: Sequence[object],
    ) -> object:
        """执行 Redis Lua 脚本并把连接/执行异常转为后端不可用。"""

        # Redis 未配置时无法证明缓存状态，读写均 fail-closed 交由上层处理。
        if self._redis is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SnapshotBackendUnavailableError(f"scheduler snapshot Redis {operation} is unavailable")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 发布、读取和失效的多步操作均在单个脚本内完成，避免应用层拆分临界区。
            return await self._redis.eval(
                script,
                len(keys),
                *keys,
                *arguments,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except SnapshotError:
            # 已有稳定快照领域错误时保持原错误码。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 其他连接/协议异常均表示本次无法确认快照状态。
            raise SnapshotBackendUnavailableError(f"scheduler snapshot Redis {operation} failed") from exc

    # 业务意图：根据企业、作用域、池和模型生成不暴露原文的候选快照键。
    def _candidate_key(self, bucket: SnapshotBucket) -> str:
        """根据企业、作用域、池和模型生成不暴露原文的候选快照键。"""

        # 调用 hexdigest 获取 digest，供后续业务分支继续处理。
        digest = hashlib.sha256(
            (f"{bucket.enterprise_id}\0{bucket.scope_key}\0{bucket.pool_id}\0{bucket.requested_model}").encode()
        ).hexdigest()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{self._key_prefix}:v{_SNAPSHOT_SCHEMA}:candidate:{{{digest}}}"

    # 业务意图：根据池 ID 生成路由快照键。
    def _route_key(self, pool_id: int) -> str:
        """根据池 ID 生成路由快照键。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{self._key_prefix}:v{_SNAPSHOT_SCHEMA}:route:{{{pool_id}}}"


# 业务意图：Per-process fixed-window limiter preventing unbounded DB fallback.
class FallbackQpsLimiter:
    """Per-process fixed-window limiter preventing unbounded DB fallback.

    中文说明：当 Redis 快照整体失效（如缓存清空、重启）时，所有请求会同时
    回退数据库。该限流器把每秒的 DB 回退次数限制在 max_calls_per_second 内，
    超限请求立即抛 SnapshotFallbackRateLimitedError 快速失败，避免打爆数据库；
    这是“缓存不可用”场景下的降级回退策略。
    """

    # 业务意图：初始化进程内固定一秒窗口的数据库回退上限。
    def __init__(
        self,
        max_calls_per_second: int,
        *,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """初始化进程内固定一秒窗口的数据库回退上限。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(max_calls_per_second, "max_calls_per_second")
        # 准备 self._max_calls，作为当前流程的中间状态或输出数据。
        self._max_calls = max_calls_per_second
        # 准备 self._monotonic，作为当前流程的中间状态或输出数据。
        self._monotonic = monotonic
        # 调用 deque 获取 self._calls，供后续业务分支继续处理。
        self._calls: deque[float] = deque()
        # 调用 Lock 获取 self._lock，供后续业务分支继续处理。
        self._lock = asyncio.Lock()

    # 业务意图：原子清理一秒前记录并尝试登记一次数据库回退。
    async def try_acquire(self) -> bool:
        """原子清理一秒前记录并尝试登记一次数据库回退。"""

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._lock:
            # 调用 _monotonic 获取 now，供后续业务分支继续处理。
            now = self._monotonic()
            # 准备 cutoff，作为当前流程的中间状态或输出数据。
            cutoff = now - 1.0
            # 队首时间已离开当前一秒窗口时逐项移除，直到队首仍在窗口内。
            while self._calls and self._calls[0] <= cutoff:
                # 调用 popleft 完成当前阶段的外部交互或状态处理。
                self._calls.popleft()
            # 达到上限立即拒绝，调用方快速失败而不是继续打压数据库。
            if len(self._calls) >= self._max_calls:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return False
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self._calls.append(now)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True


# 业务意图：记录曾被快照仓储访问、供周期重建遍历的桶集合。
class KnownSnapshotBuckets:
    """记录曾被快照仓储访问、供周期重建遍历的桶集合。"""

    # 业务意图：初始化空桶集合。
    def __init__(self) -> None:
        """初始化空桶集合。"""

        # 调用 set 获取 self._buckets，供后续业务分支继续处理。
        self._buckets: set[SnapshotBucket] = set()

    # 业务意图：登记一个桶；集合天然去重。
    def register(self, bucket: SnapshotBucket) -> None:
        """登记一个桶；集合天然去重。"""

        # 调用 add 完成当前阶段的外部交互或状态处理。
        self._buckets.add(bucket)

    # 业务意图：返回按桶排序的稳定快照，供周期重建使用。
    def snapshot(self) -> tuple[SnapshotBucket, ...]:
        """返回按桶排序的稳定快照，供周期重建使用。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(sorted(self._buckets))


# 业务意图：优先读取快照、在受限时限内回退数据库的候选仓储包装器。
class SnapshotCandidateRepository:
    """优先读取快照、在受限时限内回退数据库的候选仓储包装器。"""

    # 业务意图：保存真实仓储、快照读取器、回退超时、限流器和可选桶登记器。
    def __init__(
        self,
        source: CandidateRepository,
        snapshot_reader: SchedulerSnapshotReader,
        *,
        fallback_timeout: timedelta,
        fallback_limiter: FallbackQpsLimiter,
        known_buckets: KnownSnapshotBuckets | None = None,
    ) -> None:
        """保存真实仓储、快照读取器、回退超时、限流器和可选桶登记器。"""

        # 准备 self._source，作为当前流程的中间状态或输出数据。
        self._source = source
        # 准备 self._snapshot_reader，作为当前流程的中间状态或输出数据。
        self._snapshot_reader = snapshot_reader
        # 调用 _duration_seconds 获取 self._fallback_timeout，供后续业务分支继续处理。
        self._fallback_timeout = _duration_seconds(
            fallback_timeout,
            "fallback_timeout",
        )
        # 准备 self._fallback_limiter，作为当前流程的中间状态或输出数据。
        self._fallback_limiter = fallback_limiter
        # 准备 self._known_buckets，作为当前流程的中间状态或输出数据。
        self._known_buckets = known_buckets

    # 业务意图：命中路由快照时直接返回，否则受限回退真实仓储。
    async def load_pool_route(self, pool_id: int) -> PoolRoute | None:
        """命中路由快照时直接返回，否则受限回退真实仓储。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(pool_id, "pool_id")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 read_route 获取 cached，供后续业务分支继续处理。
            cached = await self._snapshot_reader.read_route(pool_id)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except SnapshotBackendUnavailableError:
            # Redis 不可用按缓存未命中处理，后续由 _fallback 限流并读取数据库。
            cached = None
        # 只有 HIT 且载荷类型正确才使用缓存；MISS/STALE 都进入数据库回退。
        if cached is not None and cached.status is SnapshotReadStatus.HIT:
            # 根据 not isinstance(cached.snapshot, RouteSnapshot) 选择对应业务分支。
            if not isinstance(cached.snapshot, RouteSnapshot):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise SnapshotBackendUnavailableError("route snapshot reader returned the wrong payload")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return cached.snapshot.route
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._fallback(
            lambda: self._source.load_pool_route(pool_id),
        )

    # 业务意图：命中候选快照时返回缓存事实，否则受限回退真实仓储。
    async def load_candidates(
        self,
        request: SchedulingRequest,
    ) -> tuple[CandidateFacts, ...]:
        # 读路径：先查快照（HIT 直接返回缓存，零数据库压力）；MISS/STALE/
        # Redis 不可用才回退数据库，且回退受限流与超时保护（fallback_timeout）。
        """命中候选快照时返回缓存事实，否则受限回退真实仓储。"""

        # Pool snapshots are shared across sessions; resolve request-specific affinity from its source.
        if request.sticky_key_hash is not None:
            # 将 self._fallback、self._source.load_candidates、request 交还调用方，作为 load_candidates 的处理结果
            return await self._fallback(lambda: self._source.load_candidates(request))
        # 未携带会话键时继续复用号池公共快照。
        bucket = SnapshotBucket.from_request(request)
        # 登记访问过的桶，使周期重建能够覆盖缓存失效但没有 outbox 事件的情况。
        if self._known_buckets is not None:
            # 调用 register 完成当前阶段的外部交互或状态处理。
            self._known_buckets.register(bucket)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 read_candidates 获取 cached，供后续业务分支继续处理。
            cached = await self._snapshot_reader.read_candidates(bucket)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except SnapshotBackendUnavailableError:
            # 读取异常与 MISS 采用相同回退路径，不向调度器暴露缓存实现细节。
            cached = None
        # 载荷必须是 CandidateSnapshot；类型错误说明缓存契约损坏，不能静默使用。
        if cached is not None and cached.status is SnapshotReadStatus.HIT:
            # 根据 not isinstance(cached.snapshot, CandidateSnapshot) 选择对应业务分支。
            if not isinstance(cached.snapshot, CandidateSnapshot):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise SnapshotBackendUnavailableError("candidate snapshot reader returned the wrong payload")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return cached.snapshot.candidates
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._fallback(
            lambda: self._source.load_candidates(request),
        )

    # 业务意图：对一次数据库回退施加 QPS 和单次超时保护。
    async def _fallback(self, operation: Callable[[], Awaitable[TFallback]]) -> TFallback:
        # 回退策略：限流保护（防缓存失效时打爆数据库）+ 超时保护（fallback_timeout
        # 约束单次 DB 读耗时，保证调度延迟可预期）；超时/失败统一抛
        # SnapshotSourceUnavailableError，由上层决定重试或降级。
        """对一次数据库回退施加 QPS 和单次超时保护。"""

        # 先取得进程内令牌，防止大量缓存失效请求同时冲击数据库。
        if not await self._fallback_limiter.try_acquire():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SnapshotFallbackRateLimitedError(SnapshotFallbackRateLimitedError.code)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # wait_for 限制单次数据库调用耗时；超时会取消 operation。
            return await asyncio.wait_for(
                operation(),
                timeout=self._fallback_timeout,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except TimeoutError as exc:
            # 超时不返回部分数据，转换为统一的数据源不可用错误。
            raise SnapshotSourceUnavailableError("scheduler snapshot DB fallback timed out") from exc
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except SnapshotError:
            # 已知快照领域错误保持传播，避免丢失限流等稳定错误码。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 其他数据库/仓储异常统一包装为回退源不可用。
            raise SnapshotSourceUnavailableError("scheduler snapshot DB fallback failed") from exc


# 业务意图：一个 outbox 事件及其影响的候选桶和路由池集合。
@dataclass(frozen=True)
class SnapshotOutboxEvent:
    """一个 outbox 事件及其影响的候选桶和路由池集合。"""

    # 准备 sequence，作为当前流程的中间状态或输出数据。
    sequence: int
    # 准备 created_at，作为当前流程的中间状态或输出数据。
    created_at: datetime
    # 准备 buckets，作为当前流程的中间状态或输出数据。
    buckets: tuple[SnapshotBucket, ...] = ()
    # 准备 route_pool_ids，作为当前流程的中间状态或输出数据。
    route_pool_ids: tuple[int, ...] = ()

    # 业务意图：校验事件序号、时间、去重后的影响对象和非空影响范围。
    def __post_init__(self) -> None:
        """校验事件序号、时间、去重后的影响对象和非空影响范围。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.sequence, "outbox sequence")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "created_at",
            utc_datetime(self.created_at, "created_at"),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "buckets", tuple(sorted(set(self.buckets))))
        # 调用 tuple 获取 route_pool_ids，供后续业务分支继续处理。
        route_pool_ids = tuple(sorted(set(self.route_pool_ids)))
        # 路由池 ID 去重排序后逐项验证，保证 poller 收到稳定且合法的影响列表。
        for pool_id in route_pool_ids:
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(pool_id, "route pool_id")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "route_pool_ids", route_pool_ids)
        # 没有候选桶也没有路由池时，事件无法触发任何快照工作，拒绝空事件。
        if not self.buckets and not route_pool_ids:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("outbox event must affect a snapshot")


# 业务意图：一次增量拉取的 outbox 事件批次及其头水位。
@dataclass(frozen=True)
class SnapshotOutboxBatch:
    """一次增量拉取的 outbox 事件批次及其头水位。"""

    # 准备 events，作为当前流程的中间状态或输出数据。
    events: tuple[SnapshotOutboxEvent, ...]
    # 准备 head_watermark，作为当前流程的中间状态或输出数据。
    head_watermark: int
    # 准备 oldest_pending_created_at，作为当前流程的中间状态或输出数据。
    oldest_pending_created_at: datetime | None = None

    # 业务意图：校验事件排序、序号唯一性、头水位和可选最老事件时间。
    def __post_init__(self) -> None:
        """校验事件排序、序号唯一性、头水位和可选最老事件时间。"""

        # 调用 nonnegative_int 完成当前阶段的外部交互或状态处理。
        nonnegative_int(self.head_watermark, "head_watermark")
        # 调用 tuple 获取 events，供后续业务分支继续处理。
        events = tuple(self.events)
        # source 必须按序返回事件，poller 才能逐个推进 watermark。
        if tuple(sorted(events, key=lambda item: item.sequence)) != events:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("outbox events must be sorted")
        # 根据 len({event.sequence for event in events}) != len(events) 选择对应业务分支。
        if len({event.sequence for event in events}) != len(events):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("outbox event sequences must be unique")
        # 根据 events and events[-1].sequence > self.head_watermark 选择对应业务分支。
        if events and events[-1].sequence > self.head_watermark:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("outbox head precedes the batch")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "events", events)
        # 没有最老时间时无法进行 lag 判断；有值时统一成 UTC。
        if self.oldest_pending_created_at is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(
                self,
                "oldest_pending_created_at",
                utc_datetime(
                    self.oldest_pending_created_at,
                    "oldest_pending_created_at",
                ),
            )


# 业务意图：按水位增量读取 outbox 事件的来源契约。
class SnapshotOutboxSource(Protocol):
    """按水位增量读取 outbox 事件的来源契约。"""

    # 业务意图：读取 watermark 之后最多 limit 个事件及当前头水位。
    async def fetch_after(
        self,
        watermark: int,
        limit: int,
    ) -> SnapshotOutboxBatch:
        """读取 watermark 之后最多 limit 个事件及当前头水位。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：记录一次 outbox 轮询的水位推进和全量重建结果。
@dataclass(frozen=True)
class SnapshotPollResult:
    """记录一次 outbox 轮询的水位推进和全量重建结果。"""

    # 准备 started_watermark，作为当前流程的中间状态或输出数据。
    started_watermark: int
    # 准备 watermark，作为当前流程的中间状态或输出数据。
    watermark: int
    # 准备 processed，作为当前流程的中间状态或输出数据。
    processed: int
    # 准备 head_watermark，作为当前流程的中间状态或输出数据。
    head_watermark: int
    # 准备 rebuild_reason，作为当前流程的中间状态或输出数据。
    rebuild_reason: str | None
    # 准备 rebuild_attempted，作为当前流程的中间状态或输出数据。
    rebuild_attempted: bool
    # 准备 rebuild_succeeded，作为当前流程的中间状态或输出数据。
    rebuild_succeeded: bool


# 业务意图：Advance watermark only after successful event application.
class SnapshotOutboxPoller:
    """Advance watermark only after successful event application.

    中文说明：
    - 重建数据来源：数据库 outbox 表（fetch_after 增量拉取）；每个事件都声明
      受影响 bucket，poller 逐个回调 process_event 重建对应快照。
    - 一致性：水位（watermark）只在事件成功处理后递增——事件失败则水位不动，
      下轮轮询重试同一事件，保证“事件要么未生效、要么完全生效”，且事件按
      序号单调推进、不会跳号。
    - 落后触发重建：backlog（head - watermark）>= 1000 或最旧未处理事件年龄
      >= 1 分钟时，跳过逐事件追赶、直接全量重建（rebuild_hook）；重建带
      latched 标志（成功后直到追平不再触发）与指数退避（1 秒起、2 倍递增、
      上限 1 分钟），避免重建风暴。
    """

    # 业务意图：校验轮询/重建参数并初始化水位、退避和 latched 状态。
    def __init__(
        self,
        source: SnapshotOutboxSource,
        process_event: Callable[[SnapshotOutboxEvent], Awaitable[None]],
        *,
        initial_watermark: int = 0,
        # 单批拉取上限：限制单次轮询的数据库查询与内存占用。
        batch_size: int = 100,
        # 积压阈值：head - watermark 达到该值时，逐事件追赶代价过高，改全量重建。
        backlog_rebuild_threshold: int = 1000,
        # 滞后阈值：最旧未处理事件年龄达到该值时改全量重建，保证快照新鲜度。
        lag_rebuild_threshold: timedelta = timedelta(minutes=1),
        rebuild_hook: Callable[[str, int, int], Awaitable[None]] | None = None,
        # 重建退避：失败后 1 秒起按 2 倍递增，封顶 1 分钟，防止重建失败风暴。
        rebuild_initial_backoff: timedelta = timedelta(seconds=1),
        rebuild_max_backoff: timedelta = timedelta(minutes=1),
        utcnow: Callable[[], datetime] = lambda: datetime.now(UTC),
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """校验轮询/重建参数并初始化水位、退避和 latched 状态。"""

        # 调用 nonnegative_int 完成当前阶段的外部交互或状态处理。
        nonnegative_int(initial_watermark, "initial_watermark")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(batch_size, "batch_size")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(backlog_rebuild_threshold, "backlog_rebuild_threshold")
        # 准备 self._source，作为当前流程的中间状态或输出数据。
        self._source = source
        # 准备 self._process_event，作为当前流程的中间状态或输出数据。
        self._process_event = process_event
        # 准备 self._watermark，作为当前流程的中间状态或输出数据。
        self._watermark = initial_watermark
        # 准备 self._batch_size，作为当前流程的中间状态或输出数据。
        self._batch_size = batch_size
        # 准备 self._backlog_threshold，作为当前流程的中间状态或输出数据。
        self._backlog_threshold = backlog_rebuild_threshold
        # 调用 _duration_seconds 获取 self._lag_threshold，供后续业务分支继续处理。
        self._lag_threshold = _duration_seconds(
            lag_rebuild_threshold,
            "lag_rebuild_threshold",
        )
        # 准备 self._rebuild_hook，作为当前流程的中间状态或输出数据。
        self._rebuild_hook = rebuild_hook
        # 调用 _duration_seconds 获取 self._rebuild_initial_backoff，供后续业务分支继续处理。
        self._rebuild_initial_backoff = _duration_seconds(
            rebuild_initial_backoff,
            "rebuild_initial_backoff",
        )
        # 调用 _duration_seconds 获取 self._rebuild_max_backoff，供后续业务分支继续处理。
        self._rebuild_max_backoff = _duration_seconds(
            rebuild_max_backoff,
            "rebuild_max_backoff",
        )
        # 根据 self._rebuild_initial_backoff > self._rebuild_max_backoff 选择对应业务分支。
        if self._rebuild_initial_backoff > self._rebuild_max_backoff:
            # 初始退避不能大于封顶值，否则失败后无法形成合法退避序列。
            raise ValueError("initial rebuild backoff exceeds maximum")
        # 准备 self._rebuild_backoff，作为当前流程的中间状态或输出数据。
        self._rebuild_backoff = self._rebuild_initial_backoff
        # 准备 self._next_rebuild_at，作为当前流程的中间状态或输出数据。
        self._next_rebuild_at = 0.0
        # 准备 self._rebuild_latched，作为当前流程的中间状态或输出数据。
        self._rebuild_latched = False
        # 准备 self._utcnow，作为当前流程的中间状态或输出数据。
        self._utcnow = utcnow
        # 准备 self._monotonic，作为当前流程的中间状态或输出数据。
        self._monotonic = monotonic

    # 业务意图：返回已成功处理到的 outbox 序号。
    @property
    def watermark(self) -> int:
        """返回已成功处理到的 outbox 序号。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._watermark

    # 业务意图：处理一批 outbox 事件，并仅在处理成功后推进 watermark。
    async def poll_once(self) -> SnapshotPollResult:
        """处理一批 outbox 事件，并仅在处理成功后推进 watermark。"""

        # 准备 started，作为当前流程的中间状态或输出数据。
        started = self._watermark
        # 调用 fetch_after 获取 batch，供后续业务分支继续处理。
        batch = await self._source.fetch_after(
            self._watermark,
            self._batch_size,
        )
        # 数据源头水位倒退意味着来源不可信，不能让本地水位回退。
        if batch.head_watermark < started:
            # 数据源水位倒退视为来源不可用：水位必须单调前进。
            raise SnapshotSourceUnavailableError("outbox source returned a regressing head watermark")
        # 准备 processed，作为当前流程的中间状态或输出数据。
        processed = 0
        # 事件按 source 保证的序号顺序处理；任一事件失败时 watermark 停在前一事件。
        for event in batch.events:
            # 已处理或重复事件不允许再次推进，避免跳过真实增量。
            if event.sequence <= self._watermark:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise SnapshotSourceUnavailableError("outbox source returned a non-advancing event")
            # 重建失败时这里会抛出：水位不前进，下轮轮询重试同一事件，
            # 且不会吞掉已成功的前序事件。
            await self._process_event(event)
            # 只有回调成功返回才提交内存水位；异常会使当前事件下轮重试。
            self._watermark = event.sequence
            # 准备 processed，作为当前流程的中间状态或输出数据。
            processed += 1

        # 调用 _rebuild_reason 获取 reason，供后续业务分支继续处理。
        reason = self._rebuild_reason(batch)
        # 没有积压/滞后触发时清除 latched 和退避，下一次触发从初始等待开始。
        if reason is None:
            # 准备 self._rebuild_latched，作为当前流程的中间状态或输出数据。
            self._rebuild_latched = False
            # 准备 self._rebuild_backoff，作为当前流程的中间状态或输出数据。
            self._rebuild_backoff = self._rebuild_initial_backoff
            # 准备 self._next_rebuild_at，作为当前流程的中间状态或输出数据。
            self._next_rebuild_at = 0.0
        # 准备 rebuild_attempted，作为当前流程的中间状态或输出数据。
        rebuild_attempted = False
        # 准备 rebuild_succeeded，作为当前流程的中间状态或输出数据。
        rebuild_succeeded = False
        # 根据 reason is not None and self._rebuild_hook is not None and (not self._rebuild_latc… 选择对应业务分支。
        if (
            reason is not None
            and self._rebuild_hook is not None
            and not self._rebuild_latched
            and self._monotonic() >= self._next_rebuild_at
        ):
            # 只有配置了 hook、未 latched 且已经过退避时间才实际执行全量重建。
            rebuild_attempted = True
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 _rebuild_hook 完成当前阶段的外部交互或状态处理。
                await self._rebuild_hook(
                    reason,
                    self._watermark,
                    batch.head_watermark,
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception:
                # 重建失败保持当前 watermark，按当前退避时间安排下一次尝试。
                # 重建失败：指数退避后重试，避免反复全量重建打满数据库。
                self._next_rebuild_at = self._monotonic() + self._rebuild_backoff
                # 调用 min 获取 self._rebuild_backoff，供后续业务分支继续处理。
                self._rebuild_backoff = min(
                    self._rebuild_backoff * 2,
                    self._rebuild_max_backoff,
                )
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 成功后 latched，直到 backlog/lag 消失前不重复触发同一轮全量重建。
                rebuild_succeeded = True
                # 准备 self._rebuild_latched，作为当前流程的中间状态或输出数据。
                self._rebuild_latched = True
                # 准备 self._rebuild_backoff，作为当前流程的中间状态或输出数据。
                self._rebuild_backoff = self._rebuild_initial_backoff
                # 准备 self._next_rebuild_at，作为当前流程的中间状态或输出数据。
                self._next_rebuild_at = 0.0
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SnapshotPollResult(
            started_watermark=started,
            watermark=self._watermark,
            processed=processed,
            head_watermark=batch.head_watermark,
            rebuild_reason=reason,
            rebuild_attempted=rebuild_attempted,
            rebuild_succeeded=rebuild_succeeded,
        )

    # 业务意图：根据 backlog 数量和最老事件年龄返回全量重建原因。
    def _rebuild_reason(
        self,
        batch: SnapshotOutboxBatch,
    ) -> str | None:
        """根据 backlog 数量和最老事件年龄返回全量重建原因。"""

        # 准备 backlog，作为当前流程的中间状态或输出数据。
        backlog = batch.head_watermark - self._watermark
        # 准备 backlog_triggered，作为当前流程的中间状态或输出数据。
        backlog_triggered = backlog >= self._backlog_threshold
        # 准备 lag_triggered，作为当前流程的中间状态或输出数据。
        lag_triggered = False
        # 只有存在未处理事件和最老时间时才计算滞后秒数。
        if backlog > 0 and batch.oldest_pending_created_at is not None:
            # 调用 utc_datetime 获取 now，供后续业务分支继续处理。
            now = utc_datetime(self._utcnow(), "utcnow")
            # 准备 lag_triggered，作为当前流程的中间状态或输出数据。
            lag_triggered = (now - batch.oldest_pending_created_at).total_seconds() >= self._lag_threshold
        # 根据 backlog_triggered and lag_triggered 选择对应业务分支。
        if backlog_triggered and lag_triggered:
            # 两个阈值同时满足时保留组合原因，便于观测触发来源。
            return "backlog_and_lag"
        # 根据 backlog_triggered 选择对应业务分支。
        if backlog_triggered:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "backlog"
        # 根据 lag_triggered 选择对应业务分支。
        if lag_triggered:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "lag"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：记录周期重建是否运行以及成功/失败的桶集合。
@dataclass(frozen=True)
class SnapshotRebuildResult:
    """记录周期重建是否运行以及成功/失败的桶集合。"""

    # 准备 attempted，作为当前流程的中间状态或输出数据。
    attempted: bool
    # 准备 rebuilt，作为当前流程的中间状态或输出数据。
    rebuilt: tuple[SnapshotBucket, ...]
    # 准备 failed，作为当前流程的中间状态或输出数据。
    failed: tuple[SnapshotBucket, ...]


# 业务意图：Periodically rebuild every bucket observed by the repository wrapper.
class PeriodicSnapshotRebuilder:
    """Periodically rebuild every bucket observed by the repository wrapper.

    中文说明：outbox 事件驱动的重建只能覆盖“数据库写入路径”产生的变更；外部
    手工改配置等不会产生 outbox 事件的变更，需要周期全量重建兜底刷新。interval
    为重建周期（由调用方配置，典型值 1~5 分钟，取依据：远小于快照 data_fresh_until
    的寿命，保证周期刷新始终领先于快照过期）。单个 bucket 重建失败只记录不中断
    整体，下个周期自动重试。
    """

    # 业务意图：保存桶登记器、单桶重建回调和周期计时器。
    def __init__(
        self,
        known_buckets: KnownSnapshotBuckets,
        rebuild_bucket: Callable[[SnapshotBucket], Awaitable[None]],
        *,
        interval: timedelta,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """保存桶登记器、单桶重建回调和周期计时器。"""

        # 准备 self._known_buckets，作为当前流程的中间状态或输出数据。
        self._known_buckets = known_buckets
        # 准备 self._rebuild_bucket，作为当前流程的中间状态或输出数据。
        self._rebuild_bucket = rebuild_bucket
        # 调用 _duration_seconds 获取 self._interval，供后续业务分支继续处理。
        self._interval = _duration_seconds(interval, "interval")
        # 准备 self._monotonic，作为当前流程的中间状态或输出数据。
        self._monotonic = monotonic
        # 准备 self._next_run_at，作为当前流程的中间状态或输出数据。
        self._next_run_at = 0.0

    # 业务意图：到期或强制时逐桶重建；单桶失败记录后继续其他桶。
    async def run_once_if_due(self, *, force: bool = False) -> SnapshotRebuildResult:
        """到期或强制时逐桶重建；单桶失败记录后继续其他桶。"""

        # 调用 _monotonic 获取 now，供后续业务分支继续处理。
        now = self._monotonic()
        # 未强制且尚未到下一次运行时间时不访问任何桶，返回未尝试结果。
        if not force and now < self._next_run_at:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return SnapshotRebuildResult(False, (), ())
        # 准备 rebuilt，作为当前流程的中间状态或输出数据。
        rebuilt: list[SnapshotBucket] = []
        # 准备 failed，作为当前流程的中间状态或输出数据。
        failed: list[SnapshotBucket] = []
        # 每个已知桶独立处理，单个回调异常不会阻止其他桶刷新。
        for bucket in self._known_buckets.snapshot():
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 _rebuild_bucket 完成当前阶段的外部交互或状态处理。
                await self._rebuild_bucket(bucket)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception:
                # 记录失败桶，下一周期再次尝试，不把部分成功误报为全成功。
                failed.append(bucket)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 回调正常返回才记录为重建成功。
                rebuilt.append(bucket)
        # 准备 self._next_run_at，作为当前流程的中间状态或输出数据。
        self._next_run_at = now + self._interval
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SnapshotRebuildResult(
            attempted=True,
            rebuilt=tuple(rebuilt),
            failed=tuple(failed),
        )


# 业务意图：将候选快照编码为带 schema/kind 的规范 JSON UTF-8 字节。
def serialize_candidate_snapshot(snapshot: CandidateSnapshot) -> bytes:
    """将候选快照编码为带 schema/kind 的规范 JSON UTF-8 字节。"""

    # 规范 JSON（键排序、紧凑分隔、禁 NaN）：保证同一快照序列化结果确定，
    # 便于跨进程比对与测试断言；schema 版本号用于反序列化时的兼容性校验。
    return _canonical_json(
        {
            "bucket": {
                "enterprise_id": snapshot.bucket.enterprise_id,
                "pool_id": snapshot.bucket.pool_id,
                "requested_model": snapshot.bucket.requested_model,
                "scope_key": snapshot.bucket.scope_key,
            },
            "candidates": [_candidate_to_data(candidate) for candidate in snapshot.candidates],
            "kind": "candidates",
            "schema": _SNAPSHOT_SCHEMA,
        }
    )


# 业务意图：校验并解码候选快照 JSON，同时复用领域对象校验。
def deserialize_candidate_snapshot(
    payload: bytes,
    metadata: SnapshotMetadata,
) -> CandidateSnapshot:
    """校验并解码候选快照 JSON，同时复用领域对象校验。"""

    # 调用 _json_mapping 获取 data，供后续业务分支继续处理。
    data = _json_mapping(payload)
    # 调用 _require_keys 完成当前阶段的外部交互或状态处理。
    _require_keys(data, {"bucket", "candidates", "kind", "schema"})
    # schema 或 kind 不匹配时拒绝跨版本/跨类型载荷，避免误读字段。
    if data["schema"] != _SNAPSHOT_SCHEMA or data["kind"] != "candidates":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("candidate snapshot schema is invalid")
    # 调用 _mapping 获取 bucket_data，供后续业务分支继续处理。
    bucket_data = _mapping(data["bucket"], "bucket")
    # 调用 _require_keys 完成当前阶段的外部交互或状态处理。
    _require_keys(
        bucket_data,
        {"enterprise_id", "scope_key", "pool_id", "requested_model"},
    )
    # 准备 candidates_data，作为当前流程的中间状态或输出数据。
    candidates_data = data["candidates"]
    # 顶层候选必须是列表，单个对象或字符串不能安全映射为 CandidateFacts。
    if not isinstance(candidates_data, list):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("candidates must be a list")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CandidateSnapshot(
        bucket=SnapshotBucket(
            scope_key=_string(bucket_data["scope_key"], "scope_key"),
            pool_id=_integer(bucket_data["pool_id"], "pool_id"),
            requested_model=_string(
                bucket_data["requested_model"],
                "requested_model",
            ),
            enterprise_id=_integer(
                bucket_data["enterprise_id"],
                "enterprise_id",
            ),
        ),
        candidates=tuple(_candidate_from_data(_mapping(item, "candidate")) for item in candidates_data),
        metadata=metadata,
    )


# 业务意图：将池路由快照编码为带 schema/kind 的规范 JSON UTF-8 字节。
def serialize_route_snapshot(snapshot: RouteSnapshot) -> bytes:
    """将池路由快照编码为带 schema/kind 的规范 JSON UTF-8 字节。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _canonical_json(
        {
            "kind": "route",
            "pool_id": snapshot.pool_id,
            "route": (_route_to_data(snapshot.route) if snapshot.route is not None else None),
            "schema": _SNAPSHOT_SCHEMA,
        }
    )


# 业务意图：校验并解码池路由快照 JSON。
def deserialize_route_snapshot(
    payload: bytes,
    metadata: SnapshotMetadata,
) -> RouteSnapshot:
    """校验并解码池路由快照 JSON。"""

    # 调用 _json_mapping 获取 data，供后续业务分支继续处理。
    data = _json_mapping(payload)
    # 调用 _require_keys 完成当前阶段的外部交互或状态处理。
    _require_keys(data, {"kind", "pool_id", "route", "schema"})
    # 路由快照只能由当前 schema 和 route kind 解码。
    if data["schema"] != _SNAPSHOT_SCHEMA or data["kind"] != "route":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("route snapshot schema is invalid")
    # 准备 route_data，作为当前流程的中间状态或输出数据。
    route_data = data["route"]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return RouteSnapshot(
        pool_id=_integer(data["pool_id"], "pool_id"),
        route=(_route_from_data(_mapping(route_data, "route")) if route_data is not None else None),
        metadata=metadata,
    )


# 业务意图：把候选领域对象转换为 JSON 可编码的稳定字段映射。
def _candidate_to_data(candidate: CandidateFacts) -> dict[str, object]:
    """把候选领域对象转换为 JSON 可编码的稳定字段映射。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "account_id": candidate.account_id,
        "account_manual_status": candidate.account_manual_status,
        "active_lease_count": candidate.active_lease_count,
        "native_balances": [_native_balance_to_data(item) for item in candidate.native_balances],
        "circuit_state": candidate.circuit_state,
        "credential_readiness": candidate.credential_readiness.value,
        "credential_recovery_at": _optional_datetime(candidate.credential_recovery_at),
        "failure_score": candidate.failure_score,
        "local_policy_windows": sorted(window.value for window in candidate.local_policy_windows),
        "manual_only": candidate.manual_only,
        "max_concurrency": candidate.max_concurrency,
        "membership_enabled": candidate.membership_enabled,
        "next_lease_expiry": _optional_datetime(candidate.next_lease_expiry),
        "pool_active": candidate.pool_active,
        "pool_id": candidate.pool_id,
        "priority": candidate.priority,
        "provider_active": candidate.provider_active,
        "provider_id": candidate.provider_id,
        "quota_source_ready": candidate.quota_source_ready,
        "quota_required_windows": sorted(window.value for window in candidate.quota_required_windows),
        "rate_limited_until": _optional_datetime(candidate.rate_limited_until),
        "scope_key": candidate.scope_key,
        "sticky": candidate.sticky,
        "availability_mode": candidate.availability_mode,
        "supported_models": (sorted(candidate.supported_models) if candidate.supported_models is not None else None),
        "temp_unavailable_until": _optional_datetime(candidate.temp_unavailable_until),
        "weight": _decimal(candidate.weight),
        "windows": [
            _window_to_data(window)
            for window in sorted(
                candidate.windows,
                key=lambda item: item.window_type.value,
            )
        ],
    }


# 业务意图：校验候选字段集合并从 JSON 映射恢复 CandidateFacts。
def _candidate_from_data(data: Mapping[str, object]) -> CandidateFacts:
    """校验候选字段集合并从 JSON 映射恢复 CandidateFacts。"""

    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = {
        "account_id",
        "account_manual_status",
        "active_lease_count",
        "native_balances",
        "circuit_state",
        "credential_readiness",
        "credential_recovery_at",
        "failure_score",
        "local_policy_windows",
        "manual_only",
        "max_concurrency",
        "membership_enabled",
        "next_lease_expiry",
        "pool_active",
        "pool_id",
        "priority",
        "provider_active",
        "provider_id",
        "quota_source_ready",
        "quota_required_windows",
        "rate_limited_until",
        "scope_key",
        "sticky",
        "availability_mode",
        "supported_models",
        "temp_unavailable_until",
        "weight",
        "windows",
    }
    # 严格要求完整字段集合，防止旧/多余字段被静默忽略。
    _require_keys(data, expected)
    # 准备 balance_data，作为当前流程的中间状态或输出数据。
    balance_data = data["native_balances"]
    # 列表字段分别映射为余额、窗口、本地策略和配额源窗口集合。
    if not isinstance(balance_data, list):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("native_balances must be a list")
    # 准备 windows_data，作为当前流程的中间状态或输出数据。
    windows_data = data["windows"]
    # 根据 not isinstance(windows_data, list) 选择对应业务分支。
    if not isinstance(windows_data, list):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("windows must be a list")
    # 准备 local_windows，作为当前流程的中间状态或输出数据。
    local_windows = data["local_policy_windows"]
    # 根据 not isinstance(local_windows, list) 选择对应业务分支。
    if not isinstance(local_windows, list):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("local_policy_windows must be a list")
    # 准备 quota_windows，作为当前流程的中间状态或输出数据。
    quota_windows = data["quota_required_windows"]
    # 根据 not isinstance(quota_windows, list) 选择对应业务分支。
    if not isinstance(quota_windows, list):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("quota_required_windows must be a list")
    # 准备 supported_models，作为当前流程的中间状态或输出数据。
    supported_models = data["supported_models"]
    # null 表示不限制模型；非空时必须是字符串列表。
    if supported_models is not None and not isinstance(supported_models, list):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("supported_models must be a list or null")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CandidateFacts(
        scope_key=_string(data["scope_key"], "scope_key"),
        pool_id=_integer(data["pool_id"], "pool_id"),
        provider_id=_integer(data["provider_id"], "provider_id"),
        account_id=_integer(data["account_id"], "account_id"),
        supported_models=(
            frozenset(_string(item, "supported model") for item in supported_models)
            if supported_models is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        ),
        provider_active=_boolean(data["provider_active"], "provider_active"),
        pool_active=_boolean(data["pool_active"], "pool_active"),
        membership_enabled=_boolean(
            data["membership_enabled"],
            "membership_enabled",
        ),
        quota_source_ready=_boolean(
            data["quota_source_ready"],
            "quota_source_ready",
        ),
        quota_required_windows=frozenset(WindowType(_string(item, "quota_required_window")) for item in quota_windows),
        manual_only=_boolean(data["manual_only"], "manual_only"),
        local_policy_windows=frozenset(WindowType(_string(item, "window_type")) for item in local_windows),
        account_manual_status=_string(
            data["account_manual_status"],
            "account_manual_status",
        ),
        credential_readiness=CredentialReadiness(_string(data["credential_readiness"], "credential_readiness")),
        credential_recovery_at=_parse_optional_datetime(
            data["credential_recovery_at"],
            "credential_recovery_at",
        ),
        availability_mode=_string(data["availability_mode"], "availability_mode"),
        native_balances=tuple(_native_balance_from_data(_mapping(item, "native_balance")) for item in balance_data),
        windows=tuple(_window_from_data(_mapping(item, "window")) for item in windows_data),
        circuit_state=_string(data["circuit_state"], "circuit_state"),
        failure_score=_integer(data["failure_score"], "failure_score"),
        rate_limited_until=_parse_optional_datetime(
            data["rate_limited_until"],
            "rate_limited_until",
        ),
        temp_unavailable_until=_parse_optional_datetime(
            data["temp_unavailable_until"],
            "temp_unavailable_until",
        ),
        active_lease_count=_integer(
            data["active_lease_count"],
            "active_lease_count",
        ),
        max_concurrency=_integer(data["max_concurrency"], "max_concurrency"),
        next_lease_expiry=_parse_optional_datetime(
            data["next_lease_expiry"],
            "next_lease_expiry",
        ),
        priority=_integer(data["priority"], "priority"),
        weight=Decimal(_string(data["weight"], "weight")),
        sticky=_boolean(data["sticky"], "sticky"),
    )


# 业务意图：把池路由元数据转换为 JSON 字段映射。
def _route_to_data(route: PoolRoute) -> dict[str, object]:
    """把池路由元数据转换为 JSON 字段映射。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "fallback_pool_id": route.fallback_pool_id,
        "pool_id": route.pool_id,
        "provider_id": route.provider_id,
        "scope_key": route.scope_key,
    }


# 业务意图：校验路由字段并恢复 PoolRoute。
def _route_from_data(data: Mapping[str, object]) -> PoolRoute:
    """校验路由字段并恢复 PoolRoute。"""

    # 调用 _require_keys 完成当前阶段的外部交互或状态处理。
    _require_keys(
        data,
        {"scope_key", "pool_id", "provider_id", "fallback_pool_id"},
    )
    # 准备 fallback_pool_id，作为当前流程的中间状态或输出数据。
    fallback_pool_id = data["fallback_pool_id"]
    # null 表示无回退池；否则先校验为整数再交给 PoolRoute 校验正数。
    return PoolRoute(
        scope_key=_string(data["scope_key"], "scope_key"),
        pool_id=_integer(data["pool_id"], "pool_id"),
        provider_id=_integer(data["provider_id"], "provider_id"),
        fallback_pool_id=(_integer(fallback_pool_id, "fallback_pool_id") if fallback_pool_id is not None else None),
    )


# 业务意图：把原生余额投影转换为 JSON 字段映射。
def _native_balance_to_data(balance: NativeBalance) -> dict[str, object]:
    """把原生余额投影转换为 JSON 字段映射。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "native_resource_code": balance.native_resource_code,
        "remaining_value": _decimal(balance.remaining_value),
        "unit": balance.unit,
        "observed_at": _format_datetime(balance.observed_at),
        "stale_at": _format_datetime(balance.stale_at),
        "status": balance.status.value,
        "floor_value": _decimal(balance.floor_value) if balance.floor_value is not None else None,
    }


# 业务意图：校验并恢复原生余额投影。
def _native_balance_from_data(data: Mapping[str, object]) -> NativeBalance:
    """校验并恢复原生余额投影。"""

    # 调用 _require_keys 完成当前阶段的外部交互或状态处理。
    _require_keys(
        data,
        {
            "native_resource_code",
            "remaining_value",
            "unit",
            "observed_at",
            "stale_at",
            "status",
            "floor_value",
        },
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return NativeBalance(
        native_resource_code=_string(data["native_resource_code"], "native_resource_code"),
        remaining_value=Decimal(_string(data["remaining_value"], "remaining_value")),
        unit=_string(data["unit"], "unit"),
        observed_at=_parse_datetime(data["observed_at"], "observed_at"),
        stale_at=_parse_datetime(data["stale_at"], "stale_at"),
        status=UpstreamWindowStatus(_string(data["status"], "status")),
        floor_value=_optional_decimal(data["floor_value"], "floor_value"),
    )


# 业务意图：把上游窗口投影转换为 JSON 字段映射。
def _window_to_data(window: UpstreamWindow) -> dict[str, object]:
    """把上游窗口投影转换为 JSON 字段映射。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "limit_value": (_decimal(window.limit_value) if window.limit_value is not None else None),
        "observed_at": _format_datetime(window.observed_at),
        "quality": window.quality,
        "remaining_value": (_decimal(window.remaining_value) if window.remaining_value is not None else None),
        "reset_at": _optional_datetime(window.reset_at),
        "stale_at": _format_datetime(window.stale_at),
        "status": window.status.value,
        "unit": window.unit,
        "utilization": (_decimal(window.utilization) if window.utilization is not None else None),
        "window_type": window.window_type.value,
        "native_resource_code": window.native_resource_code,
        "safety_ratio": _decimal(window.safety_ratio),
        "relay_observation": window.relay_observation,
    }


# 业务意图：校验并恢复上游窗口投影。
def _window_from_data(data: Mapping[str, object]) -> UpstreamWindow:
    """校验并恢复上游窗口投影。"""

    # 调用 _require_keys 完成当前阶段的外部交互或状态处理。
    _require_keys(
        data,
        {
            "window_type",
            "status",
            "observed_at",
            "stale_at",
            "reset_at",
            "limit_value",
            "remaining_value",
            "utilization",
            "unit",
            "quality",
            "native_resource_code",
            "safety_ratio",
            "relay_observation",
        },
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return UpstreamWindow(
        window_type=WindowType(_string(data["window_type"], "window_type")),
        status=UpstreamWindowStatus(_string(data["status"], "status")),
        observed_at=_parse_datetime(data["observed_at"], "observed_at"),
        stale_at=_parse_datetime(data["stale_at"], "stale_at"),
        reset_at=_parse_optional_datetime(data["reset_at"], "reset_at"),
        limit_value=_optional_decimal(data["limit_value"], "limit_value"),
        remaining_value=_optional_decimal(
            data["remaining_value"],
            "remaining_value",
        ),
        utilization=_optional_decimal(data["utilization"], "utilization"),
        unit=(_string(data["unit"], "unit") if data["unit"] is not None else None),
        quality=_string(data["quality"], "quality"),
        native_resource_code=_string(data["native_resource_code"], "native_resource_code"),
        safety_ratio=Decimal(_string(data["safety_ratio"], "safety_ratio")),
        relay_observation=_boolean(data["relay_observation"], "relay_observation"),
    )


# 业务意图：按排序键、紧凑分隔和禁用 NaN 的规则编码 JSON。
def _canonical_json(value: Mapping[str, object]) -> bytes:
    """按排序键、紧凑分隔和禁用 NaN 的规则编码 JSON。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


# 业务意图：解码 UTF-8 JSON，拒绝重复字段和非标准数值常量。
def _json_mapping(payload: bytes) -> Mapping[str, object]:
    """解码 UTF-8 JSON，拒绝重复字段和非标准数值常量。"""

    # 调用 loads 获取 value，供后续业务分支继续处理。
    value = json.loads(
        payload.decode("utf-8"),
        object_pairs_hook=_unique_json_object,
        parse_constant=_reject_json_constant,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _mapping(value, "snapshot")


# 业务意图：构造 JSON 对象并拒绝重复键，避免后键覆盖先键。
def _unique_json_object(
    pairs: list[tuple[str, object]],
) -> dict[str, object]:
    """构造 JSON 对象并拒绝重复键，避免后键覆盖先键。"""

    # 准备 result，作为当前流程的中间状态或输出数据。
    result: dict[str, object] = {}
    # json.loads 按输入顺序交付键值；发现重复即停止解析。
    for key, value in pairs:
        # 根据 key in result 选择对应业务分支。
        if key in result:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("snapshot object contains duplicate fields")
        # 准备 result[key]，作为当前流程的中间状态或输出数据。
        result[key] = value
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：拒绝 JSON 标准之外的 NaN/Infinity 等常量。
def _reject_json_constant(value: str) -> object:
    """拒绝 JSON 标准之外的 NaN/Infinity 等常量。"""

    # 显式终止当前流程并向上层传递可识别的错误。
    raise ValueError(f"snapshot contains invalid JSON constant {value}")


# 业务意图：校验对象值是字符串键字典。
def _mapping(value: object, field_name: str) -> Mapping[str, object]:
    """校验对象值是字符串键字典。"""

    # 列表、标量或非字符串键都会破坏字段名查找，直接拒绝。
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be an object")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：要求对象字段集合与预期完全一致。
def _require_keys(data: Mapping[str, object], expected: set[str]) -> None:
    """要求对象字段集合与预期完全一致。"""

    # 缺字段和多字段都可能表示 schema 漂移，不能按部分数据继续恢复。
    if set(data) != expected:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("snapshot object fields are invalid")


# 业务意图：校验并返回字符串字段。
def _string(value: object, field_name: str) -> str:
    """校验并返回字符串字段。"""

    # 根据 not isinstance(value, str) 选择对应业务分支。
    if not isinstance(value, str):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a string")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：校验整数但排除 bool 子类。
def _integer(value: object, field_name: str) -> int:
    """校验整数但排除 bool 子类。"""

    # 根据 isinstance(value, bool) or not isinstance(value, int) 选择对应业务分支。
    if isinstance(value, bool) or not isinstance(value, int):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be an integer")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：校验布尔字段。
def _boolean(value: object, field_name: str) -> bool:
    """校验布尔字段。"""

    # 根据 not isinstance(value, bool) 选择对应业务分支。
    if not isinstance(value, bool):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a boolean")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：以无指数、去尾零形式编码 Decimal；零统一为 ``0``。
def _decimal(value: Decimal) -> str:
    """以无指数、去尾零形式编码 Decimal；零统一为 ``0``。"""

    # 根据 value == 0 选择对应业务分支。
    if value == 0:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "0"
    # 调用 normalize 获取 normalized，供后续业务分支继续处理。
    normalized = value.normalize()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return format(normalized, "f")


# 业务意图：将可选字符串 Decimal 转换为 Decimal，None 保持为空。
def _optional_decimal(value: object, field_name: str) -> Decimal | None:
    """将可选字符串 Decimal 转换为 Decimal，None 保持为空。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Decimal(_string(value, field_name)) if value is not None else None


# 业务意图：将带时区时间规范化为 UTC ISO 字符串并使用 Z 后缀。
def _format_datetime(value: datetime) -> str:
    """将带时区时间规范化为 UTC ISO 字符串并使用 Z 后缀。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return utc_datetime(value, "datetime").isoformat().replace("+00:00", "Z")


# 业务意图：格式化可选时间，None 表示没有该时间事实。
def _optional_datetime(value: datetime | None) -> str | None:
    """格式化可选时间，None 表示没有该时间事实。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _format_datetime(value) if value is not None else None


# 业务意图：解析 ISO 时间字符串并规范化为 UTC，格式错误转换为字段错误。
def _parse_datetime(value: object, field_name: str) -> datetime:
    """解析 ISO 时间字符串并规范化为 UTC，格式错误转换为字段错误。"""

    # 调用 _string 获取 text，供后续业务分支继续处理。
    text = _string(value, field_name)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 fromisoformat 获取 parsed，供后续业务分支继续处理。
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 解析失败时保留字段名，避免把错误数据当作 epoch 或本地时间。
        raise ValueError(f"{field_name} is invalid") from exc
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return utc_datetime(parsed, field_name)


# 业务意图：解析可选时间；None 不触发解析。
def _parse_optional_datetime(
    value: object,
    field_name: str,
) -> datetime | None:
    """解析可选时间；None 不触发解析。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _parse_datetime(value, field_name) if value is not None else None


# 业务意图：将带时区时间转换为 Unix epoch 毫秒。
def _epoch_ms(value: datetime) -> int:
    """将带时区时间转换为 Unix epoch 毫秒。"""

    # 准备 delta，作为当前流程的中间状态或输出数据。
    delta = utc_datetime(value, "datetime") - _EPOCH
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return math.floor(delta.total_seconds() * 1000)


# 业务意图：把 Redis epoch 毫秒恢复为 UTC 时间，溢出时报告后端错误。
def _datetime_from_epoch_ms(value: int) -> datetime:
    """把 Redis epoch 毫秒恢复为 UTC 时间，溢出时报告后端错误。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _EPOCH + timedelta(milliseconds=value)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OverflowError as exc:
        # 不可表示的时间不能参与新鲜度或重建判断。
        raise SnapshotBackendUnavailableError("scheduler snapshot timestamp is invalid") from exc


# 业务意图：校验 Redis 返回是非空列表或元组。
def _reply_values(reply: object, operation: str) -> Sequence[object]:
    """校验 Redis 返回是非空列表或元组。"""

    # 脚本响应为空或类型错误时无法可靠解释状态。
    if not isinstance(reply, (list, tuple)) or not reply:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _invalid_backend_reply(operation)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return reply


# 业务意图：Adapt shared Redis parsing to this backend's error contract.
def _reply_text(value: object, field_name: str) -> str:
    """Adapt shared Redis parsing to this backend's error contract."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return reply_text(value, field_name, error_type=SnapshotBackendUnavailableError, source="scheduler snapshot")


# 业务意图：将 Redis 字节或文本字段转换为 UTF-8 字节。
def _reply_bytes(value: object, field_name: str) -> bytes:
    """将 Redis 字节或文本字段转换为 UTF-8 字节。"""

    # 根据 isinstance(value, bytes) 选择对应业务分支。
    if isinstance(value, bytes):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value
    # 根据 isinstance(value, str) 选择对应业务分支。
    if isinstance(value, str):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.encode("utf-8")
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SnapshotBackendUnavailableError(f"scheduler snapshot returned invalid {field_name}")


# 业务意图：Adapt shared Redis parsing to this backend's error contract.
def _reply_int(value: object, field_name: str) -> int:
    """Adapt shared Redis parsing to this backend's error contract."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return reply_int(value, field_name, error_type=SnapshotBackendUnavailableError, source="scheduler snapshot")


# 业务意图：构造指定 Redis 操作的非法响应错误。
def _invalid_backend_reply(operation: str) -> SnapshotBackendUnavailableError:
    """构造指定 Redis 操作的非法响应错误。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SnapshotBackendUnavailableError(f"scheduler snapshot Redis {operation} returned an invalid response")


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "CandidateSnapshot",
    "FallbackQpsLimiter",
    "KnownSnapshotBuckets",
    "PeriodicSnapshotRebuilder",
    "RedisSchedulerSnapshotStore",
    "RouteSnapshot",
    "SchedulerSnapshotReader",
    "SnapshotBackendUnavailableError",
    "SnapshotBucket",
    "SnapshotCandidateRepository",
    "SnapshotError",
    "SnapshotFallbackRateLimitedError",
    "SnapshotFenceError",
    "SnapshotMetadata",
    "SnapshotOutboxBatch",
    "SnapshotOutboxEvent",
    "SnapshotOutboxPoller",
    "SnapshotOutboxSource",
    "SnapshotPollResult",
    "SnapshotReadResult",
    "SnapshotReadStatus",
    "SnapshotRebuildResult",
    "SnapshotSourceUnavailableError",
    "deserialize_candidate_snapshot",
    "deserialize_route_snapshot",
    "serialize_candidate_snapshot",
    "serialize_route_snapshot",
]
