"""
============================================
Redis 客户端工具模块
============================================

本模块提供 Redis 数据库的连接管理和基本操作功能,包括:
    - Redis 连接管理(单例模式):延迟初始化,自动重连
    - 限流检查:基于 Redis 计数器的滑动窗口限流实现(Lua 脚本原子操作)
    - 连接关闭:应用关闭时优雅释放 Redis 资源

Redis 用于实现分布式限流,缓存,会话管理等场景.
Redis 故障由调用方执行对应策略：用户额度准入拒绝，通用 IP 限流保留本地保护。

使用方式:
    from app.utils.redis_client import get_redis, rate_limit_check
    redis = await get_redis()
    allowed = await rate_limit_check('user:1:requests', 100, 60)
"""

# 模块说明：实现 redis_client 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 redis_client 使用标准接口完成其职责
import asyncio

# 装配 Awaitable 依赖，使 redis_client 使用标准接口完成其职责
from collections.abc import Awaitable

# 装配 logging 依赖，使 redis_client 使用标准接口完成其职责
import logging

# 装配 threading 依赖，使 redis_client 使用标准接口完成其职责
import threading

# 装配 time 依赖，使 redis_client 使用标准接口完成其职责
import time

# 装配 cast 依赖，使 redis_client 使用标准接口完成其职责
from typing import cast

# 装配 quote 依赖，使 redis_client 使用标准接口完成其职责
from urllib.parse import quote

# 借连接超时映射为可重试的 HTTP 错误；使用库内置异步排队，不阻塞整个 worker。
from cachetools import TTLCache

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
import redis.asyncio as aioredis

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.asyncio import BlockingConnectionPool

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.exceptions import ConnectionError as RedisConnectionError

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)

# 准备 _REDIS_LOG_MAX_VALUE_LENGTH，作为当前流程的中间状态或输出数据。
_REDIS_LOG_MAX_VALUE_LENGTH = 64
# 准备 _SENSITIVE_REDIS_COMMANDS，作为当前流程的中间状态或输出数据。
_SENSITIVE_REDIS_COMMANDS = {"AUTH", "CONFIG", "HELLO"}
# 准备 _SENSITIVE_KEY_MARKERS，作为当前流程的中间状态或输出数据。
_SENSITIVE_KEY_MARKERS = ("state", "token", "secret")


# 业务意图：将 Redis 值转换为可记录的文本。
def _redis_text(value: object) -> str:
    """将 Redis 值转换为可记录的文本。"""
    # 根据 isinstance(value, bytes) 选择对应业务分支。
    if isinstance(value, bytes):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.decode("utf-8", errors="replace")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return str(value)


# 业务意图：将 Redis 日志字段限制在固定长度内。
def _truncate_redis_value(value: object) -> str:
    """将 Redis 日志字段限制在固定长度内。"""
    # 调用 _redis_text 获取 text，供后续业务分支继续处理。
    text = _redis_text(value)
    # 根据 len(text) <= _REDIS_LOG_MAX_VALUE_LENGTH 选择对应业务分支。
    if len(text) <= _REDIS_LOG_MAX_VALUE_LENGTH:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return text
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"{text[: _REDIS_LOG_MAX_VALUE_LENGTH - 3]}..."


# 业务意图：判断 Redis 键名是否包含需要脱敏的标记。
def _is_sensitive_key(value: object) -> bool:
    """判断 Redis 键名是否包含需要脱敏的标记。"""
    # 调用 lower 获取 text，供后续业务分支继续处理。
    text = _redis_text(value).lower()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return any(marker in text for marker in _SENSITIVE_KEY_MARKERS)


# 业务意图：格式化并脱敏 Redis 命令及其参数。
def _format_redis_command(command: object, args: tuple[object, ...]) -> str:
    """格式化并脱敏 Redis 命令及其参数。"""
    # 调用 upper 获取 command_text，供后续业务分支继续处理。
    command_text = _redis_text(command).upper()
    # 根据 command_text in _SENSITIVE_REDIS_COMMANDS 选择对应业务分支。
    if command_text in _SENSITIVE_REDIS_COMMANDS:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{command_text} <redacted>"
    # 根据 not args 选择对应业务分支。
    if not args:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return command_text

    # 准备 key_indexes，作为当前流程的中间状态或输出数据。
    key_indexes = {0}
    # 根据 command_text in {'EVAL', 'EVALSHA'} and len(args) >= 2 选择对应业务分支。
    if command_text in {"EVAL", "EVALSHA"} and len(args) >= 2:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 int 获取 num_keys，供后续业务分支继续处理。
            num_keys = int(args[1]) if isinstance(args[1], (str, bytes, bytearray, int, float)) else 0
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (TypeError, ValueError):
            # 准备 num_keys，作为当前流程的中间状态或输出数据。
            num_keys = 0
        # 调用 set 获取 key_indexes，供后续业务分支继续处理。
        key_indexes = set(range(2, 2 + max(0, num_keys)))

    # 调用 any 获取 sensitive_key，供后续业务分支继续处理。
    sensitive_key = any(index < len(args) and _is_sensitive_key(args[index]) for index in key_indexes)
    # 准备 formatted_args，作为当前流程的中间状态或输出数据。
    formatted_args = []
    # 遍历 enumerate(args)，逐项执行当前集合的处理逻辑。
    for index, value in enumerate(args):
        # 根据 sensitive_key or (index in key_indexes and _is_sensitive_key(value)) 选择对应业务分支。
        if sensitive_key or (index in key_indexes and _is_sensitive_key(value)):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            formatted_args.append("<redacted>")
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            formatted_args.append(_truncate_redis_value(value))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return " ".join([command_text, *formatted_args])


# 业务意图：Redis client that records sanitized command timing when explicitly enabled.
class LoggingRedis(aioredis.Redis):
    """Redis client that records sanitized command timing when explicitly enabled."""

    # 业务意图：执行 Redis 命令，并在 finally 路径记录脱敏耗时日志。
    async def execute_command(self, *args, **options):
        """执行 Redis 命令，并在 finally 路径记录脱敏耗时日志。"""
        # 调用 perf_counter 获取 started，供后续业务分支继续处理。
        started = time.perf_counter()
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await super().execute_command(*args, **options)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 准备 elapsed_ms，作为当前流程的中间状态或输出数据。
            elapsed_ms = (time.perf_counter() - started) * 1000
            # 根据 args 选择对应业务分支。
            if args:
                # 调用 _format_redis_command 获取 operation，供后续业务分支继续处理。
                operation = _format_redis_command(args[0], tuple(args[1:]))
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 准备 operation，作为当前流程的中间状态或输出数据。
                operation = "UNKNOWN"
            # 调用 info 完成当前阶段的外部交互或状态处理。
            logger.info("[REDIS] %s - %.2fms", operation, elapsed_ms)


# 准备 _redis_pool，作为当前流程的中间状态或输出数据。
_redis_pool: aioredis.Redis | None = None
# 每个进程复用同一个有界等待池，单次排队失败不能关闭其他请求的连接。
_connection_pool: BlockingConnectionPool | None = None
# 准备 _last_reconnect_attempt，作为当前流程的中间状态或输出数据。
_last_reconnect_attempt: float = 0
# 准备 _reconnect_interval，作为当前流程的中间状态或输出数据。
_reconnect_interval: float = settings.REDIS_RECONNECT_INTERVAL_SECONDS


# 内存限流缓存(Redis 不可用时的降级方案)
def _create_memory_rate_cache() -> TTLCache[str, list[float]]:
    """按启动配置创建有界的进程内 IP 降级缓存。"""
    # 只保存本进程的降级计数，不替代员工 API Key 的共享并发租约。
    return TTLCache(
        maxsize=settings.REDIS_LOCAL_RATE_CACHE_MAX_ENTRIES,
        ttl=settings.REDIS_LOCAL_RATE_CACHE_TTL_SECONDS,
    )


# 缓存容量/TTL 在进程启动时冻结；修改环境配置需要重启进程。
_memory_rate_cache = _create_memory_rate_cache()
# 调用 Lock 获取 _memory_rate_lock，供后续业务分支继续处理。
_memory_rate_lock = threading.Lock()


# 业务意图：基于内存的滑动窗口限流降级方案.
def _memory_rate_limit_check(key: str, max_requests: int, window_seconds: int) -> bool:
    """
    基于内存的滑动窗口限流降级方案.

    当 Redis 不可用时,使用 cachetools.TTLCache 实现本地限流,
    采用与 Redis 版本相同的滑动窗口算法.

    Args:
        key: 限流键名
        max_requests: 窗口内最大请求数
        window_seconds: 窗口大小(秒)

    Returns:
        True 表示允许请求,False 表示拒绝
    """
    # 调用 time 获取 now，供后续业务分支继续处理。
    now = time.time()
    # 准备 cutoff，作为当前流程的中间状态或输出数据。
    cutoff = now - window_seconds

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with _memory_rate_lock:
        # 根据 key not in _memory_rate_cache 选择对应业务分支。
        if key not in _memory_rate_cache:
            # 准备 _memory_rate_cache[key]，作为当前流程的中间状态或输出数据。
            _memory_rate_cache[key] = []
        # 准备 timestamps，作为当前流程的中间状态或输出数据。
        timestamps: list[float] = _memory_rate_cache[key]

        # 移除过期条目
        while timestamps and timestamps[0] < cutoff:
            # 调用 pop 完成当前阶段的外部交互或状态处理。
            timestamps.pop(0)

        # 刷新空闲 TTL，防止持续活跃的键按首次写入时间过期而提前丢失最近窗口。
        _memory_rate_cache[key] = timestamps
        # 根据 len(timestamps) >= max_requests 选择对应业务分支。
        if len(timestamps) >= max_requests:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False

        # 调用 append 完成当前阶段的外部交互或状态处理。
        timestamps.append(now)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True


# 限流 Lua 脚本(原子操作)
RATE_LIMIT_SCRIPT = """
local key = KEYS[1]
local max_requests = tonumber(ARGV[1])
local window_seconds = tonumber(ARGV[2])

local current = redis.call('INCR', key)
if current == 1 then
    redis.call('EXPIRE', key, window_seconds)
end

if current > max_requests then
    return 0
else
    return 1
end
"""


# 业务意图：获取 Redis 连接实例(单例模式).
async def get_redis() -> aioredis.Redis | None:
    """
    获取 Redis 连接实例(单例模式).

    使用模块级全局变量 _redis_pool 缓存 Redis 连接实例,
    确保整个应用生命周期内只创建一次连接.连接失败时返回 None
    并进行降级处理,不影响主业务流程.
    支持自动重连机制,重连间隔由 REDIS_RECONNECT_INTERVAL_SECONDS 配置。

    参数说明:
        无

    返回值:
        Optional[aioredis.Redis]: Redis 连接实例,连接失败时返回 None

    异常处理:
        连接失败时捕获所有异常,记录警告日志后返回 None
    """
    # 明确当前作用域对外部状态的读写边界。
    global _redis_pool, _connection_pool, _last_reconnect_attempt

    # 根据 _redis_pool is not None 选择对应业务分支。
    if _redis_pool is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _redis_pool

    # 检查重连间隔,避免频繁重连
    now = time.time()
    # 根据 now - _last_reconnect_attempt < _reconnect_interval 选择对应业务分支。
    if now - _last_reconnect_attempt < _reconnect_interval:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 准备 _last_reconnect_attempt，作为当前流程的中间状态或输出数据。
    _last_reconnect_attempt = now

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = f"redis://{settings.REDIS_HOST}:{settings.REDIS_PORT}/{settings.REDIS_DB}"
        # 根据 settings.REDIS_PASSWORD 选择对应业务分支。
        if settings.REDIS_PASSWORD:
            # 准备 url，作为当前流程的中间状态或输出数据。
            url = (
                f"redis://:{quote(settings.REDIS_PASSWORD, safe='')}@"
                f"{settings.REDIS_HOST}:{settings.REDIS_PORT}"
                f"/{settings.REDIS_DB}"
            )
        # 池满时只挂起当前协程，归还连接即可唤醒；外层取消直接传播，不额外重试。
        _connection_pool = BlockingConnectionPool.from_url(
            url,
            max_connections=settings.REDIS_MAX_CONNECTIONS,
            timeout=settings.REDIS_POOL_TIMEOUT,
            # 网络超时独立于池等待，保持网络故障与池饱和的既有分类。
            socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
            socket_connect_timeout=settings.REDIS_CONNECT_TIMEOUT,
            decode_responses=True,
            health_check_interval=settings.REDIS_HEALTH_CHECK_INTERVAL,
        )
        # 准备 redis_class，作为当前流程的中间状态或输出数据。
        redis_class = LoggingRedis if settings.REDIS_COMMAND_LOG else aioredis.Redis
        # 调用 redis_class 获取 _redis_pool，供后续业务分支继续处理。
        _redis_pool = redis_class(connection_pool=_connection_pool)
        # 等待异步 Redis 客户端完成探活。
        await cast(Awaitable[object], _redis_pool.ping())
        # 调用 info 完成当前阶段的外部交互或状态处理。
        logger.info("Redis 连接成功")
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning("Redis 连接失败，调用方执行各自故障策略 (%s)", type(exc).__name__)
        # 失败建连也要释放已分配的连接池，避免重试累积套接字。
        await close_redis()
    # 将 _redis_pool 交还调用方，作为 get_redis 的处理结果
    return _redis_pool


# 业务意图：关闭 Redis 连接并释放资源.
async def close_redis() -> None:
    """
    关闭 Redis 连接并释放资源.

    应用关闭或重启时调用此函数,确保 Redis 连接被优雅关闭.
    关闭后全局变量 _redis_pool 被置为 None,下次调用 get_redis()
    时会重新建立连接.

    参数说明:
        无

    返回值:
        无

    注意:
        应在应用生命周期结束(如 lifespan 的 shutdown 阶段)时调用
    """
    # 明确当前作用域对外部状态的读写边界。
    global _redis_pool, _connection_pool
    # 先摘除旧句柄，关闭期间新建的连接不能被旧清理覆盖。
    client, pool = _redis_pool, _connection_pool
    # 为 close_redis 固定 (_redis_pool, _connection_pool) 的成员与顺序，后续处理以此集合为边界
    _redis_pool, _connection_pool = None, None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 自建 ConnectionPool 必须显式释放，Redis.aclose 默认不拥有该池。
        if client is not None:
            # 把资源使用限定在 asyncio.timeout(settings.REDIS_CLOSE_TIMEOUT) 内，退出时交还上下文管理器收尾
            async with asyncio.timeout(settings.REDIS_CLOSE_TIMEOUT):
                # 完成 client.aclose 的资源收尾，避免 close_redis 结束后继续占用该资源
                await client.aclose()
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # 记录 close_redis 此路径的可观察结果，供问题定位与运行追踪使用
        logger.warning("Redis client cleanup failed (%s)", type(exc).__name__)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 pool 区分处理路径，保证 close_redis 只执行适用分支
        if pool is not None:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 把资源使用限定在 asyncio.timeout(settings.REDIS_CLOSE_TIMEOUT) 内，退出时交还上下文管理器收尾
                async with asyncio.timeout(settings.REDIS_CLOSE_TIMEOUT):
                    # 等待 pool.disconnect 完成 close_redis 此阶段的边界操作
                    await pool.disconnect()
            # 捕获此处列出的异常，按该分支的规则处理失败
            except Exception as exc:
                # 记录 close_redis 此路径的可观察结果，供问题定位与运行追踪使用
                logger.warning("Redis pool cleanup failed (%s)", type(exc).__name__)


# 业务意图：重置 Redis 连接(异常恢复用).
async def reset_redis() -> None:
    """
    重置 Redis 连接(异常恢复用).

    当调用方检测到 Redis 操作异常(如连接断开、超时)时调用此函数,
    将全局 _redis_pool 置为 None,使下次 get_redis() 触发重连。
    使用同一有界清理方法关闭失效连接，再重置重连节流，允许立即重试。

    使用场景:
        - Sticky Session 读取失败时
        - 限流检查异常时
        - 其他 Redis 操作异常后,希望尽快重连

    参数说明:
        无

    返回值:
        无
    """
    # 明确当前作用域对外部状态的读写边界。
    global _last_reconnect_attempt
    # 重连和正常关闭复用资源回收，不能仅丢弃 Python 引用。
    await close_redis()
    # 保存 _last_reconnect_attempt 的阶段状态，供 reset_redis 后续判断与输出复用
    _last_reconnect_attempt = 0


# 业务意图：检查请求是否超过限流阈值.
async def rate_limit_check(key: str, max_requests: int, window_seconds: int = 60) -> bool:
    """
    检查请求是否超过限流阈值.

    基于 Redis Lua 脚本实现原子性的滑动窗口计数器限流算法.
    使用 Lua 脚本确保 INCR 和 EXPIRE 操作的原子性,避免竞态条件.
    Redis 服务故障时保留本地内存保护；借连接等待超时则拒绝请求，不创建本地额度。

    参数说明:
        key: 限流键名,通常由业务标识和时间窗口组成
        max_requests: 时间窗口内允许的最大请求数
        window_seconds: 时间窗口大小(秒),默认 60 秒

    返回值:
        bool: True 表示未超过限制(允许请求)
              False 表示已超过限制(拒绝请求)

    异常处理:
        池等待超时返回可重试的 HTTP 503；其他 Redis 异常沿用原有恢复和内存保护。
    """
    # 调用 get_redis 获取 redis，供后续业务分支继续处理。
    redis = await get_redis()
    # 根据 redis is None 选择对应业务分支。
    if redis is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _memory_rate_limit_check(key, max_requests, window_seconds)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 限流脚本仅返回整数；收窄异步 EVAL 的共用命令注解。
        result = await cast(Awaitable[int], redis.eval(RATE_LIMIT_SCRIPT, 1, key, max_requests, window_seconds))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return bool(result == 1)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # redis-py 8.1 的池等待超时没有专用类型，必须同时匹配固定错误与超时原因，避免误判网络故障。
        if (
            isinstance(exc, RedisConnectionError)
            and str(exc) == "No connection available."
            and isinstance(exc.__cause__, TimeoutError)
        ):
            # 本地池繁忙不代表共享服务失效；保留在途连接和分布式计数，不降级、不重置池。
            logger.warning("Redis 连接池等待超时，请稍后重试")
            # 终止 rate_limit_check 此条失败路径，将异常交给调用方决定后续处理
            raise HTTPException(
                status_code=503,
                detail="REDIS_POOL_BUSY",
                headers={"Retry-After": "1", "Cache-Control": "no-store"},
            ) from None
        # 真实服务故障继续执行既有策略；取消不会进入 Exception 分支。
        logger.warning("Redis 限流检查失败,降级为内存限流: %s", exc)
        # 调用 reset_redis 完成当前阶段的外部交互或状态处理。
        await reset_redis()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _memory_rate_limit_check(key, max_requests, window_seconds)
