"""Redis rule snapshots with bounded fallback and per-provider cache-fill coordination."""

# 只缓存配置规则；错误正文、正常正文、请求参数和访问密钥都不能进入这个缓存。
from __future__ import annotations

# 装配 asyncio 依赖，使 error_mapping_cache 使用标准接口完成其职责
import asyncio

# 装配 Awaitable, Callable 依赖，使 error_mapping_cache 使用标准接口完成其职责
from collections.abc import Awaitable, Callable

# 装配 json 依赖，使 error_mapping_cache 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 error_mapping_cache 使用标准接口完成其职责
import logging

# 装配 ceil 依赖，使 error_mapping_cache 使用标准接口完成其职责
from math import ceil

# 装配 monotonic 依赖，使 error_mapping_cache 使用标准接口完成其职责
from time import monotonic

# 装配 Any, cast 依赖，使 error_mapping_cache 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 error_mapping_cache 使用标准接口完成其职责
from uuid import uuid4

# 装配 TTLCache 依赖，使 error_mapping_cache 使用标准接口完成其职责
from cachetools import TTLCache

# 网关各入口共享部署配置；不改变已持久化的请求或租约事实。
from app.core.config import settings

# 复用共享边界 app.core.redis_cache_versions，避免在本模块复制其规则
from app.core.redis_cache_versions import REDIS_CACHE_VERSIONS

# 复用共享边界 app.domains.supply.error_mapping，避免在本模块复制其规则
from app.domains.supply.error_mapping import MAX_RULES, MessageRule, ResponseErrorMapper, compile_pattern

# 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
from app.utils.redis_client import get_redis


# 空规则也缓存，防止未配置映射的供应商在集中报错时持续查询数据库。
RULE_TTL_SECONDS = 300
# 保存 EMPTY_TTL_SECONDS 的阶段状态，供 error_mapping_cache 后续判断与输出复用
EMPTY_TTL_SECONDS = 30
# 保存 FALLBACK_TTL_SECONDS 的阶段状态，供 error_mapping_cache 后续判断与输出复用
FALLBACK_TTL_SECONDS = 1
# 经 logging.getLogger 取得 logger，供 error_mapping_cache 后续步骤使用
logger = logging.getLogger(__name__)
# 保存 Scope 的阶段状态，供 error_mapping_cache 后续判断与输出复用
Scope = tuple[int, int]
# 保存 Loader 的阶段状态，供 error_mapping_cache 后续判断与输出复用
Loader = Callable[[int, int], Awaitable[ResponseErrorMapper]]

# 同一次原子操作读取缓存或领取回源资格；其他进程只等待，不能同时打到数据库。
_READ_OR_CLAIM = """
local value = redis.call('GET', KEYS[1])
if value then return {1, value} end
if redis.call('SET', KEYS[2], ARGV[1], 'NX', 'PX', ARGV[2]) then return {2, ''} end
return {3, ''}
"""
# 写入时校验本轮令牌；管理页清理锁后，旧查询不能把过期规则重新写回缓存。
_PUBLISH = """
if redis.call('GET', KEYS[2]) ~= ARGV[1] then return 0 end
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
redis.call('DEL', KEYS[2])
return 1
"""
# 只删除自己读到的坏值，不覆盖另一个进程刚刚填充的新快照。
_DROP_INVALID = """
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end
return 0
"""


def cache_keys(enterprise_id: int, provider_id: int) -> tuple[str, str]:
    """Keep tenant/provider keys colocated and hidden by the project's Redis log redaction."""
    # state 标记沿用 Redis 日志脱敏规则；hash tag 同时支持 Redis Cluster 原子脚本。
    prefix = f"provider_error_mapping_state:v{REDIS_CACHE_VERSIONS['provider_error_mapping']}:{{{enterprise_id}:{provider_id}}}"
    # 将 prefix 交还调用方，作为 cache_keys 的处理结果
    return prefix + ":rules", prefix + ":fill"


def _encode(mapper: ResponseErrorMapper) -> str:
    """Serialize only ordered configuration fields and their trusted scope."""
    # 不缓存编译对象，所有工作进程均通过同一个 RE2 引擎恢复规则。
    return json.dumps(
        {
            "version": REDIS_CACHE_VERSIONS["provider_error_mapping"],
            "enterprise_id": mapper.enterprise_id,
            "provider_id": mapper.provider_id,
            "rules": [[r.id, r.match_type, r.pattern, r.replacement] for r in mapper.rules],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _decode(raw: str | bytes, scope: Scope) -> ResponseErrorMapper:
    """Reject corrupt, oversized or incorrectly scoped snapshots before using any rule."""
    # 校验缓存内容中的归属，不能只相信键名而将其他企业的规则用于当前请求。
    if len(raw) > 6 * 1024 * 1024:
        # 终止 _decode 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("mapping cache exceeds its configuration budget")
    # 恢复 value 的结构化输入，后续逻辑只处理解析后的数据形状
    value = json.loads(raw)
    # 用 int、scope、MAX_RULES、isinstance、value 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (
        not isinstance(value, dict)
        or value.get("version") != REDIS_CACHE_VERSIONS["provider_error_mapping"]
        or type(value.get("enterprise_id")) is not int
        or type(value.get("provider_id")) is not int
        or (value.get("enterprise_id"), value.get("provider_id")) != scope
        or not isinstance(value.get("rules"), list)
        or len(value["rules"]) > MAX_RULES
    ):
        # 终止 _decode 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid mapping cache scope or version")
    # 为 _decode 固定 rules 的成员与顺序，后续处理以此集合为边界
    rules: list[MessageRule] = []
    # 逐轮处理 value，使 _decode 按声明的范围推进
    for row in value["rules"]:
        # 缓存损坏必须回源恢复，不能悄悄变成覆盖原有规则的空配置。
        if (
            not isinstance(row, list)
            or len(row) != 4
            or type(row[0]) is not int
            or row[0] <= 0
            or row[1] not in ("exact", "regex")
            or not isinstance(row[2], str)
            or not 1 <= len(row[2]) <= 1024
            or not isinstance(row[3], str)
            or not 1 <= len(row[3]) <= 8192
        ):
            # 终止 _decode 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid mapping cache rule")
        # 保存 compiled 的阶段状态，供 _decode 后续判断与输出复用
        compiled = compile_pattern(row[2]) if row[1] == "regex" else None
        # 通过 rules.append 维护 _decode 的阶段集合，使后续成员处理基于最新状态
        rules.append(MessageRule(row[0], row[1], row[2], row[3], compiled))
    # 将 ResponseErrorMapper、scope、tuple、rules 交还调用方，作为 _decode 的处理结果
    return ResponseErrorMapper(*scope, tuple(rules))


async def _redis_operation(operation: Awaitable[Any]) -> Any:
    """Bound each cache operation independently of the shared Redis pool's timeout."""
    # Redis 故障不能让每次错误响应额外等待连接池默认的五秒超时。
    async with asyncio.timeout(settings.ERROR_MAPPING_REDIS_TIMEOUT_SECONDS):
        # 将 operation 交还调用方，作为 _redis_operation 的处理结果
        return await operation


class ErrorMappingCache:
    """Share one fill per scope within a process and fence fills across processes."""

    def __init__(self) -> None:
        """Allocate bounded local outage state; Redis remains the normal shared cache."""
        # 本地短缓存仅用于故障降级，正常读取不绕过 Redis，以便配置失效跨进程生效。
        self._inflight: dict[Scope, asyncio.Task[ResponseErrorMapper]] = {}
        # 经 TTLCache 取得 self._fallback，供 __init__ 后续步骤使用
        self._fallback: TTLCache[Scope, ResponseErrorMapper] = TTLCache(maxsize=512, ttl=FALLBACK_TTL_SECONDS)

    async def load(self, enterprise_id: int, provider_id: int, loader: Loader) -> ResponseErrorMapper:
        """Coalesce concurrent callers without letting one disconnect cancel the shared query."""
        # shield 只保护短时配置查询；取消当前请求仍立即退出，其他等待者可继续共享结果。
        scope = (enterprise_id, provider_id)
        # 经 self._inflight.get 取得 task，供 load 后续步骤使用
        task = self._inflight.get(scope)
        # 依据 task 区分处理路径，保证 load 只执行适用分支
        if task is None:
            # 经 asyncio.create_task 取得 task，供 load 后续步骤使用
            task = asyncio.create_task(self._resolve(scope, loader))
            # 保存 self._inflight[scope] 的阶段状态，供 load 后续判断与输出复用
            self._inflight[scope] = task
            # 调用 task.add_done_callback 完成 load 此阶段的边界操作
            task.add_done_callback(lambda done: self._finished(scope, done))
        # 将 asyncio.shield、task 交还调用方，作为 load 的处理结果
        return await asyncio.shield(task)

    def _finished(self, scope: Scope, task: asyncio.Task[ResponseErrorMapper]) -> None:
        """Remove only this fill so an invalidation followed by a new fill remains intact."""
        # 管理页可能在旧查询执行期间移除其引用，旧回调不得误删新任务。
        if self._inflight.get(scope) is task:
            # 通过 self._inflight.pop 维护 _finished 的阶段集合，使后续成员处理基于最新状态
            self._inflight.pop(scope, None)

    async def _database(self, scope: Scope, loader: Loader) -> ResponseErrorMapper:
        """Use a short local result cache for Redis or database outages."""
        # 数据库故障也短暂缓存空结果，避免同一进程连续请求不断重试故障数据库。
        cached = self._fallback.get(scope)
        # 根据 cached 识别可提前完成的路径，避免继续执行后续步骤
        if cached is not None:
            # 将 cached 交还调用方，作为 _database 的处理结果
            return cached
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 asyncio.timeout(settings.ERROR_MAPPING_DB_TIMEOUT… 内，退出时交还上下文管理器收尾
            async with asyncio.timeout(settings.ERROR_MAPPING_DB_TIMEOUT_SECONDS):
                # 异步调用完成后保留 result，供 _database 后续步骤使用
                result = await loader(*scope)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception:
            # 记录 _database 此路径的可观察结果，供问题定位与运行追踪使用
            logger.warning("Provider error mapping database unavailable; enterprise_id=%s provider_id=%s", *scope)
            # 经 ResponseErrorMapper 取得 result，供 _database 后续步骤使用
            result = ResponseErrorMapper(*scope)
        # 依据 self._inflight.get、scope、asyncio.current_task 区分处理路径，保证 _database 只执行适用分支
        if self._inflight.get(scope) is asyncio.current_task():
            # 保存 self._fallback[scope] 的阶段状态，供 _database 后续判断与输出复用
            self._fallback[scope] = result
        # 将 result 交还调用方，作为 _database 的处理结果
        return result

    async def _resolve(self, scope: Scope, loader: Loader) -> ResponseErrorMapper:
        """Read or fill Redis; degrade without altering the provider's original error."""
        # 一个请求的缓存填充等待有上限，锁持有者异常退出后锁会自行到期。
        keys = cache_keys(*scope)
        # 保存 ticket 的阶段状态，供 _resolve 后续判断与输出复用
        ticket = uuid4().hex
        # 向上取整保证正秒数不会变成 Redis 拒绝的 0ms；启动校验保证锁覆盖完整填充预算。
        fill_lock_ms = ceil(settings.ERROR_MAPPING_FILL_LOCK_SECONDS * 1000)
        # 保存 deadline 的阶段状态，供 _resolve 后续判断与输出复用
        deadline = monotonic() + settings.ERROR_MAPPING_FILL_WAIT_SECONDS
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 异步调用完成后保留 redis，供 _resolve 后续步骤使用
            redis = await _redis_operation(get_redis())
            # 根据 redis 识别可提前完成的路径，避免继续执行后续步骤
            if redis is None:
                # 将 self._database、scope、loader 交还调用方，作为 _resolve 的处理结果
                return await self._database(scope, loader)
            # 逐轮处理 deadline、monotonic，使 _resolve 按声明的范围推进
            while monotonic() < deadline:
                # 异步调用完成后保留 (state, raw)，供 _resolve 后续步骤使用
                state, raw = await _redis_operation(
                    cast(Awaitable[Any], redis.eval(_READ_OR_CLAIM, 2, *keys, ticket, fill_lock_ms))
                )
                # 依据 state 区分处理路径，保证 _resolve 只执行适用分支
                if state == 1:
                    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                    try:
                        # 将 _decode、raw、scope 交还调用方，作为 _resolve 的处理结果
                        return _decode(raw, scope)
                    # 捕获此处列出的异常，按该分支的规则处理失败
                    except Exception:
                        # 记录 _resolve 此路径的可观察结果，供问题定位与运行追踪使用
                        logger.warning("Invalid provider error mapping cache; enterprise_id=%s provider_id=%s", *scope)
                        # 等待 _redis_operation 完成 _resolve 此阶段的边界操作
                        await _redis_operation(cast(Awaitable[Any], redis.eval(_DROP_INVALID, 1, keys[0], raw)))
                        # 跳过本轮剩余步骤，继续处理下一个循环成员
                        continue
                # 依据 state 区分处理路径，保证 _resolve 只执行适用分支
                if state == 2:
                    # 回源失败仅发布一秒空结果，不能把数据库故障当作三十秒的真实空配置。
                    try:
                        # 把资源使用限定在 asyncio.timeout(settings.ERROR_MAPPING_DB_TIMEOUT… 内，退出时交还上下文管理器收尾
                        async with asyncio.timeout(settings.ERROR_MAPPING_DB_TIMEOUT_SECONDS):
                            # 异步调用完成后保留 result，供 _resolve 后续步骤使用
                            result = await loader(*scope)
                        # 保存 ttl 的阶段状态，供 _resolve 后续判断与输出复用
                        ttl = RULE_TTL_SECONDS if result.rules else EMPTY_TTL_SECONDS
                    # 捕获此处列出的异常，按该分支的规则处理失败
                    except Exception:
                        # 记录 _resolve 此路径的可观察结果，供问题定位与运行追踪使用
                        logger.warning(
                            "Provider error mapping database unavailable; enterprise_id=%s provider_id=%s", *scope
                        )
                        # 为 _resolve 固定 (result, ttl) 的成员与顺序，后续处理以此集合为边界
                        result, ttl = ResponseErrorMapper(*scope), FALLBACK_TTL_SECONDS
                    # 缓存发布失败仍返回已读规则，本次不能再次查询数据库。
                    try:
                        # 等待 _redis_operation 完成 _resolve 此阶段的边界操作
                        await _redis_operation(
                            cast(Awaitable[Any], redis.eval(_PUBLISH, 2, *keys, ticket, _encode(result), ttl))
                        )
                    # 捕获此处列出的异常，按该分支的规则处理失败
                    except Exception:
                        # 记录 _resolve 此路径的可观察结果，供问题定位与运行追踪使用
                        logger.warning("Provider error mapping cache publish failed; enterprise_id=%s provider_id=%s", *scope)
                        # 依据 self._inflight.get、scope、asyncio.current_task 区分处理路径，保证 _resolve 只执行适用分支
                        if self._inflight.get(scope) is asyncio.current_task():
                            # 保存 self._fallback[scope] 的阶段状态，供 _resolve 后续判断与输出复用
                            self._fallback[scope] = result
                    # 将 result 交还调用方，作为 _resolve 的处理结果
                    return result
                # 等待 asyncio.sleep 完成 _resolve 此阶段的边界操作
                await asyncio.sleep(0.025)
            # 缓存回源竞争超时保持透传，不以额外并发数据库查询放大事故。
            return ResponseErrorMapper(*scope)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception:
            # 记录 _resolve 此路径的可观察结果，供问题定位与运行追踪使用
            logger.warning("Provider error mapping Redis unavailable; enterprise_id=%s provider_id=%s", *scope)
            # 将 self._database、scope、loader 交还调用方，作为 _resolve 的处理结果
            return await self._database(scope, loader)

    async def invalidate(self, enterprise_id: int, provider_id: int) -> None:
        """Invalidate only after commit, also revoking any old fill's publication ticket."""
        # 清理进程内降级结果与任务引用；正在完成的旧查询不得再次填充本地短缓存。
        scope = (enterprise_id, provider_id)
        # 通过 self._fallback.pop 维护 invalidate 的阶段集合，使后续成员处理基于最新状态
        self._fallback.pop(scope, None)
        # 通过 self._inflight.pop 维护 invalidate 的阶段集合，使后续成员处理基于最新状态
        self._inflight.pop(scope, None)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 异步调用完成后保留 redis，供 invalidate 后续步骤使用
            redis = await _redis_operation(get_redis())
            # 依据 redis 区分处理路径，保证 invalidate 只执行适用分支
            if redis is not None:
                # 等待 _redis_operation 完成 invalidate 此阶段的边界操作
                await _redis_operation(cast(Awaitable[Any], redis.delete(*cache_keys(*scope))))
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception:
            # 数据库已提交不能伪装为回滚；Redis 恢复后最迟按原有短 TTL 更新。
            logger.warning("Provider error mapping cache invalidation failed; enterprise_id=%s provider_id=%s", *scope)


# 全应用共用同一个协调器；测试可替换此实例以隔离事件循环和短时故障状态。
mapping_cache = ErrorMappingCache()


async def invalidate_mapper(enterprise_id: int, provider_id: int) -> None:
    """Expose the post-commit invalidation boundary to owner configuration routes."""
    # 企业与供应商均取自已授权写入，不接受客户端自定义缓存键。
    await mapping_cache.invalidate(enterprise_id, provider_id)
