"""
IP白名单Redis缓存模块

缓存策略:
- 系统级白名单:缓存60秒,变更时主动清除
- 企业级白名单:不缓存,每次查询DB(变更频率高)

支持类型:
- proxy_api: 员工API Key调用代理接口的白名单
- admin_login: 后台登录及管理API的白名单

降级策略:
- Redis不可用时自动降级为查询DB
- 缓存读写失败不影响主流程
"""

# 模块说明：实现 ip_whitelist_cache 的职责、边界和可观察行为。

# 装配 json 依赖，使 ip_whitelist_cache 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 ip_whitelist_cache 使用标准接口完成其职责
import logging

# 装配 TypedDict 依赖，使 ip_whitelist_cache 使用标准接口完成其职责
from typing import TypedDict

# 复用共享边界 app.core.redis_cache_versions，避免在本模块复制其规则
from app.core.redis_cache_versions import REDIS_CACHE_VERSIONS

# 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
from app.utils.redis_client import get_redis


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)

# 准备 CACHE_TTL，作为当前流程的中间状态或输出数据。
CACHE_TTL = 60  # 秒
# 读写与失效共享格式版本；不读取旧版本键，避免沿用旧规则解释。
CACHE_PREFIX = f"ip_whitelist:v{REDIS_CACHE_VERSIONS['ip_whitelist']}:system:"


# 业务意图：系统白名单快照，明确区分无生效规则和生效但为空的名单。
class WhitelistCacheEntry(TypedDict):
    """系统白名单快照，明确区分无生效规则和生效但为空的名单。"""

    # 准备 rule_exists，作为当前流程的中间状态或输出数据。
    rule_exists: bool
    # 准备 allowed_ips，作为当前流程的中间状态或输出数据。
    allowed_ips: list[str]


# 业务意图：获取缓存的系统级白名单状态.
async def get_cached_whitelist(whitelist_type: str) -> WhitelistCacheEntry | None:
    """
    获取缓存的系统级白名单状态.

    Args:
        whitelist_type: 白名单类型(proxy_api/admin_login/other_api)

    Returns:
        含规则存在标记和IP列表的快照；未命中、损坏或Redis不可用时返回None
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 get_redis 获取 redis，供后续业务分支继续处理。
        redis = await get_redis()
        # 根据 redis is None 选择对应业务分支。
        if redis is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = f"{CACHE_PREFIX}{whitelist_type}"
        # 调用 get 获取 data，供后续业务分支继续处理。
        data = await redis.get(key)
        # 根据 data 选择对应业务分支。
        if data:
            # 调用 loads 获取 entry，供后续业务分支继续处理。
            entry = json.loads(data)
            # 根据 isinstance(entry, dict) and isinstance(entry.get('rule_exists'), bool) and isinst… 选择对应业务分支。
            if (
                isinstance(entry, dict)
                and isinstance(entry.get("rule_exists"), bool)
                and isinstance(entry.get("allowed_ips"), list)
                and all(isinstance(ip, str) for ip in entry["allowed_ips"])
                and (entry["rule_exists"] or not entry["allowed_ips"])
            ):
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return WhitelistCacheEntry(rule_exists=entry["rule_exists"], allowed_ips=entry["allowed_ips"])
            # 调用 warning 完成当前阶段的外部交互或状态处理。
            logger.warning("IP whitelist cache is malformed; reloading from database")
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as e:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning(f"读取IP白名单缓存失败: {e}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：设置系统级白名单缓存.
async def set_cached_whitelist(whitelist_type: str, ips: list[str], *, rule_exists: bool) -> None:
    """
    设置系统级白名单缓存.

    Args:
        whitelist_type: 白名单类型(proxy_api/admin_login/other_api)
        ips: IP地址/网段列表
        rule_exists: 是否存在已启用且未删除的系统规则
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 get_redis 获取 redis，供后续业务分支继续处理。
        redis = await get_redis()
        # 根据 redis is None 选择对应业务分支。
        if redis is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = f"{CACHE_PREFIX}{whitelist_type}"
        # 调用 WhitelistCacheEntry 获取 entry，供后续业务分支继续处理。
        entry = WhitelistCacheEntry(rule_exists=rule_exists, allowed_ips=ips)
        # 使用 SET + EX 保留原有缓存/票据有效期。
        await redis.set(key, json.dumps(entry), ex=CACHE_TTL)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as e:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning(f"设置IP白名单缓存失败: {e}")


# 业务意图：清除白名单缓存(白名单变更时调用).
async def invalidate_whitelist_cache(whitelist_type: str | None = None) -> None:
    """
    清除白名单缓存(白名单变更时调用).

    Args:
        whitelist_type: 指定要清除的白名单类型,为None时清除所有白名单缓存
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 get_redis 获取 redis，供后续业务分支继续处理。
        redis = await get_redis()
        # 根据 redis is None 选择对应业务分支。
        if redis is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 根据 whitelist_type 选择对应业务分支。
        if whitelist_type:
            # 准备 key，作为当前流程的中间状态或输出数据。
            key = f"{CACHE_PREFIX}{whitelist_type}"
            # 调用 delete 完成当前阶段的外部交互或状态处理。
            await redis.delete(key)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 清除所有白名单缓存(使用SCAN替代KEYS避免阻塞)
            keys = []
            # 遍历 redis.scan_iter(f'{CACHE_PREFIX}*')，逐项执行当前集合的处理逻辑。
            async for key in redis.scan_iter(f"{CACHE_PREFIX}*"):
                # 调用 append 完成当前阶段的外部交互或状态处理。
                keys.append(key)
            # 根据 keys 选择对应业务分支。
            if keys:
                # 调用 delete 完成当前阶段的外部交互或状态处理。
                await redis.delete(*keys)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as e:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning(f"清除IP白名单缓存失败: {e}")
