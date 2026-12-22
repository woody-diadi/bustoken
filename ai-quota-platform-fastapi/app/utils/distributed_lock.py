"""Redis 分布式锁工具。

Redis 可用时使用 SET NX EX 竞争锁，使多实例调度器只有持有同一 key 的实例
进入临界区；Redis 不可用时获取函数按当前实现降级为允许本地继续执行，不能
把这种降级描述成跨实例互斥。

使用方式:
    from app.utils.distributed_lock import acquire_scheduler_lock

    if await acquire_scheduler_lock("archive_scheduler", expire_seconds=86400):
        # 执行调度任务
        ...
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        logger.info("非调度器实例，跳过")
"""

# 装配 Awaitable 依赖，使 distributed_lock 使用标准接口完成其职责
from collections.abc import Awaitable

# 装配 logging 依赖，使 distributed_lock 使用标准接口完成其职责
import logging

# 装配 cast 依赖，使 distributed_lock 使用标准接口完成其职责
from typing import cast

# 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
from app.utils.redis_client import get_redis


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger("app.scheduled_tasks.distributed_lock")


# 业务意图：尝试获取调度器分布式锁。
async def acquire_scheduler_lock(
    lock_name: str,
    expire_seconds: int = 60,
    identifier: str = "scheduler",
) -> bool:
    """尝试获取调度器分布式锁。

    Redis 可用时使用 SET NX EX：
    - NX: 仅当 key 不存在时设置（获取锁）
    - EX: 设置过期时间（防止死锁）

    Redis 客户端未配置时返回 True，表示按单实例模式继续；Redis 调用发生异常
    时当前实现返回 False，避免在无法确认锁状态时继续执行。

    Args:
        lock_name: 锁名称，如 "archive_scheduler"
        expire_seconds: 锁过期时间（秒），应略大于任务执行周期
        identifier: 锁持有者标识，用于安全释放

    Returns:
        Redis 可用且成功写入或 Redis 未配置时为 True；已有其他 owner 或 Redis
        调用异常时为 False。
    """
    # 获取客户端本身可能返回 None；此时没有跨实例协调能力，只能采用本地降级策略。
    redis = await get_redis()
    # 根据 redis is None 选择对应业务分支。
    if redis is None:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning(f"[分布式锁] Redis 不可用，降级为本地模式: {lock_name}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 lock_key，作为当前流程的中间状态或输出数据。
        lock_key = f"scheduler:lock:{lock_name}"
        # nx/ex 在 Redis 单条 SET 中同时完成“仅不存在时写入”和 TTL 设置。
        result = await redis.set(lock_key, identifier, nx=True, ex=expire_seconds)
        # Redis 返回真值表示本次写入成功；假值表示已有 owner，当前实例跳过。
        if result:
            # 调用 info 完成当前阶段的外部交互或状态处理。
            logger.info(f"[分布式锁] 获取锁成功: {lock_name} (过期: {expire_seconds}s)")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 info 完成当前阶段的外部交互或状态处理。
            logger.info(f"[分布式锁] 锁已被其他实例持有，跳过: {lock_name}")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as e:
        # 无法确认获取结果时 fail-closed；这里只记录并返回 False，不伪造本地锁成功。
        logger.error(f"[分布式锁] 获取锁异常，降级为本地模式: {lock_name}, {e}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False


# 业务意图：释放调度器分布式锁。
async def release_scheduler_lock(lock_name: str, identifier: str = "scheduler") -> bool:
    """释放调度器分布式锁。

    使用 Lua 脚本确保检查和删除的原子性，避免误删其他实例的锁。

    Redis 未配置、锁不存在、owner 不匹配或脚本调用异常时返回 False。

    Args:
        lock_name: 锁名称
        identifier: 锁持有者标识

    Returns:
        True 表示成功释放锁，False 表示锁不存在或不属于当前实例
    """
    # 没有 Redis 时无法验证 identifier，也没有需要在本地释放的共享锁记录。
    redis = await get_redis()
    # 根据 redis is None 选择对应业务分支。
    if redis is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 lock_key，作为当前流程的中间状态或输出数据。
        lock_key = f"scheduler:lock:{lock_name}"
        # Lua 脚本：原子性检查标识并删除
        lua_script = """
        if redis.call("GET", KEYS[1]) == ARGV[1] then
            return redis.call("DEL", KEYS[1])
        else
            return 0
        end
        """
        # Lua 字符串内容保持原样；eval 让“检查 owner 并删除”在 Redis 端作为一个操作执行。
        # 解锁脚本仅返回整数；异步客户端会返回该结果的可等待对象。
        result = await cast(Awaitable[int], redis.eval(lua_script, 1, lock_key, identifier))
        # 只有脚本返回 1 才代表当前 identifier 删除了锁；0 表示不存在或属于其他 owner。
        if result == 1:
            # 调用 info 完成当前阶段的外部交互或状态处理。
            logger.info(f"[分布式锁] 释放锁成功: {lock_name}")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as e:
        # 释放异常只记录并返回失败，不能把未确认的锁状态报告为已释放。
        logger.error(f"[分布式锁] 释放锁异常: {lock_name}, {e}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False


# 业务意图：续期调度器分布式锁。
async def refresh_scheduler_lock(
    lock_name: str,
    expire_seconds: int = 60,
    identifier: str = "scheduler",
) -> bool:
    """续期调度器分布式锁。

    用于长时间运行的任务（如 audit_worker），定期续期防止锁过期。

    只有 Redis 中的值仍等于当前 identifier 且 EXPIRE 成功时返回 True。

    Args:
        lock_name: 锁名称
        expire_seconds: 新的过期时间（秒）
        identifier: 锁持有者标识

    Returns:
        True 表示续期成功，False 表示锁不属于当前实例或已过期
    """
    # 没有 Redis 时不能确认锁的 owner 或 TTL，返回 False 让调用方停止依赖续期的工作。
    redis = await get_redis()
    # 根据 redis is None 选择对应业务分支。
    if redis is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 lock_key，作为当前流程的中间状态或输出数据。
        lock_key = f"scheduler:lock:{lock_name}"
        # Lua 脚本：原子性检查标识并更新过期时间
        lua_script = """
        if redis.call("GET", KEYS[1]) == ARGV[1] then
            return redis.call("EXPIRE", KEYS[1], ARGV[2])
        else
            return 0
        end
        """
        # Lua 字符串内容保持原样；只有 value 等于当前 identifier 时才更新同一 key 的 TTL。
        # 续期脚本仅返回整数；异步客户端会返回该结果的可等待对象。
        result = await cast(Awaitable[int], redis.eval(lua_script, 1, lock_key, identifier, str(expire_seconds)))
        # Redis 仅在 key 仍归当前 owner 且 EXPIRE 成功时返回 1。
        return bool(result == 1)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as e:
        # 续期失败不能静默视为成功，否则调用方可能继续执行已过期的临界区工作。
        logger.error(f"[分布式锁] 续期锁异常: {lock_name}, {e}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
