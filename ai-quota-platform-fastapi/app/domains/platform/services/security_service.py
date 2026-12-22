"""IP 白名单检查，供管理登录和 Accounting 网关共用。"""

# 模块说明：实现 security_service 的职责、边界和可观察行为。

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.ip_whitelist，避免在本模块复制其规则
from app.core.ip_whitelist import check_ip_in_list

# 复用共享边界 app.domains.platform.models.ip_whitelist，避免在本模块复制其规则
from app.domains.platform.models.ip_whitelist import IpWhitelist


# 业务意图：按企业与系统配置检查 IP 白名单，保留系统级缓存与数据库回退。
class SecurityService:
    """按企业与系统配置检查 IP 白名单，保留系统级缓存与数据库回退。"""

    # 业务意图：检查客户端IP是否在指定类型的IP白名单中.
    @staticmethod
    async def check_ip_whitelist(
        session: AsyncSession, whitelist_type: str, ip_address: str, enterprise_id: int | None = None
    ) -> dict:
        """检查客户端IP是否在指定类型的IP白名单中.

        从 ip_whitelist 表中查询指定类型的白名单规则,优先使用企业级配置,
        无企业级配置时使用系统级配置.未配置任何规则时默认放行，已启用名单统一完整校验后匹配，空/坏名单拒绝访问.

        系统级白名单使用Redis缓存(60秒TTL),企业级白名单不缓存.
        Redis不可用时自动降级为查询DB.

        参数:
            session: 异步数据库会话对象
            whitelist_type: 白名单类型(proxy_api/admin_login/other_api)
            ip_address: 客户端 IP 地址字符串
            enterprise_id: 企业 ID(可选),用于查询企业级配置

        返回:
            包含 passed 状态和 reason 的字典:
                passed: True 表示通过,False 表示被拦截
                reason: 拦截原因(passed 为 False 时)
        """
        # 系统级检查(带Redis缓存)
        if enterprise_id is None:

            # 复用共享边界 app.core.cache.ip_whitelist_cache，避免在本模块复制其规则
            from app.core.cache.ip_whitelist_cache import get_cached_whitelist, set_cached_whitelist

            # 调用 get_cached_whitelist 获取 cached_rule，供后续业务分支继续处理。
            cached_rule = await get_cached_whitelist(whitelist_type)
            # 根据 cached_rule is not None 选择对应业务分支。
            if cached_rule is not None:
                # 缓存命中,直接检查IP
                if not cached_rule["rule_exists"]:
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    return {"passed": True}
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return check_ip_in_list(ip_address, cached_rule["allowed_ips"])

            # 缓存未命中,查DB
            stmt = select(IpWhitelist).where(
                IpWhitelist.whitelist_type == whitelist_type,
                IpWhitelist.enterprise_id.is_(None),
                IpWhitelist.is_active.is_(True),
                IpWhitelist.deleted_at.is_(None),
            )
            # 调用 execute 获取 result，供后续业务分支继续处理。
            result = await session.execute(stmt)
            # 调用 first 获取 rule，供后续业务分支继续处理。
            rule = result.scalars().first()

            # 根据 not rule 选择对应业务分支。
            if not rule:
                # 缓存明确的无规则状态，不能与启用空名单混淆。
                await set_cached_whitelist(whitelist_type, [], rule_exists=False)
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return {"passed": True}

            # 准备 allowed_ips，作为当前流程的中间状态或输出数据。
            allowed_ips = rule.allowed_ips
            # 调用 set_cached_whitelist 完成当前阶段的外部交互或状态处理。
            await set_cached_whitelist(whitelist_type, allowed_ips, rule_exists=True)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return check_ip_in_list(ip_address, allowed_ips)

        # 企业级检查(不缓存,变更频率高)
        stmt = select(IpWhitelist).where(
            IpWhitelist.whitelist_type == whitelist_type,
            IpWhitelist.enterprise_id == enterprise_id,
            IpWhitelist.is_active.is_(True),
            IpWhitelist.deleted_at.is_(None),
        )
        # 调用 execute 获取 result，供后续业务分支继续处理。
        result = await session.execute(stmt)
        # 调用 first 获取 rule，供后续业务分支继续处理。
        rule = result.scalars().first()

        # 无企业级配置时查询系统级配置
        if not rule:
            # 调用 where 获取 stmt，供后续业务分支继续处理。
            stmt = select(IpWhitelist).where(
                IpWhitelist.whitelist_type == whitelist_type,
                IpWhitelist.enterprise_id.is_(None),
                IpWhitelist.is_active.is_(True),
                IpWhitelist.deleted_at.is_(None),
            )
            # 调用 execute 获取 result，供后续业务分支继续处理。
            result = await session.execute(stmt)
            # 调用 first 获取 rule，供后续业务分支继续处理。
            rule = result.scalars().first()

        # 未配置规则,默认放行
        if not rule:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {"passed": True}

        # 准备 allowed_ips，作为当前流程的中间状态或输出数据。
        allowed_ips = rule.allowed_ips
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return check_ip_in_list(ip_address, allowed_ips)
