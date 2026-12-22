"""IP 白名单服务 - IP 白名单 CRUD 写操作.

仅负责 ip_whitelist 表的创建、更新与删除，不判断客户端 IP 是否命中。
运行时放行/拦截由 SecurityService.check_ip_whitelist 完成：
规则来源为本表 is_active 且未删除的记录；未配置规则时默认放行，启用空名单时拒绝；
系统级规则走 Redis 缓存（60 秒 TTL），企业级规则不缓存。
调用方：app.domains.platform.api.ip_whitelist 的 POST/PUT/DELETE /api/v1/ip-whitelist。
系统级规则（enterprise_id 为空）不允许通过 API 创建，由路由层拒绝。
"""

# 模块说明：实现 ip_whitelist_service 的职责、边界和可观察行为。

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用共享边界 app.core.ip_whitelist，避免在本模块复制其规则
from app.core.ip_whitelist import normalize_allowed_ips

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional

# 复用共享边界 app.domains.platform.models.ip_whitelist，避免在本模块复制其规则
from app.domains.platform.models.ip_whitelist import IpWhitelist


# 业务意图：IP 白名单写操作 Service.
class IpWhitelistService:
    """IP 白名单写操作 Service.

    校验并写入白名单字段。名单匹配、豁免与缓存不在本类。
    """

    # 业务意图：创建一条企业级 IP 白名单。
    @staticmethod
    @transactional
    async def create_whitelist(
        db: AsyncSession,
        *,
        name: str,
        whitelist_type: str,
        allowed_ips: list,
        enterprise_id: int | None = None,
        **kwargs,
    ) -> dict:
        """创建一条企业级 IP 白名单。

        调用方：POST /api/v1/ip-whitelist。
        whitelist_type 由路由层限制为 proxy_api / admin_login；allowed_ips 统一校验并规范化后写入。
        未传 is_active 时默认为 True。

        Args:
            db: 异步数据库会话。
            name: 白名单名称。
            whitelist_type: 白名单类型。
            allowed_ips: 允许的 IP 或 CIDR 列表。
            enterprise_id: 所属企业 ID。
            **kwargs: description、is_active 等可选字段。

        Returns:
            白名单字典；优先 to_dict()，否则退回 id 与类型。
        """
        # 调用 normalize_allowed_ips 获取 allowed_ips，供后续业务分支继续处理。
        allowed_ips = normalize_allowed_ips(allowed_ips)
        # 调用 IpWhitelist 获取 wl，供后续业务分支继续处理。
        wl = IpWhitelist(
            name=name,
            whitelist_type=whitelist_type,
            allowed_ips=allowed_ips,
            enterprise_id=enterprise_id,
            description=kwargs.get("description"),
            is_active=kwargs.get("is_active", True),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(wl)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(wl)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return wl.to_dict() if hasattr(wl, "to_dict") else {"id": wl.id, "whitelist_type": wl.whitelist_type}

    # 业务意图：按 ID 更新白名单可变字段。
    @staticmethod
    @transactional
    async def update_whitelist(db: AsyncSession, wl_id: int, **kwargs) -> dict:
        """按 ID 更新白名单可变字段。

        调用方：PUT /api/v1/ip-whitelist/{id}。
        仅当 kwargs 显式包含字段时才覆盖，避免把未提交字段写成 None。

        Args:
            db: 异步数据库会话。
            wl_id: 白名单主键。
            **kwargs: name / whitelist_type / allowed_ips / description / is_active。

        Returns:
            更新后的白名单字典。

        Raises:
            BusinessError: 记录不存在时抛出 IP_WHITELIST_NOT_FOUND。
        """
        # 调用 execute 获取 r，供后续业务分支继续处理。
        r = await db.execute(select(IpWhitelist).where(IpWhitelist.id == wl_id))
        # 调用 scalar_one_or_none 获取 wl，供后续业务分支继续处理。
        wl = r.scalar_one_or_none()
        # 根据 not wl 选择对应业务分支。
        if not wl:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("IP_WHITELIST_NOT_FOUND", 404)
        # 根据 'allowed_ips' in kwargs or kwargs.get('is_active') 选择对应业务分支。
        if "allowed_ips" in kwargs or kwargs.get("is_active"):
            # 调用 normalize_allowed_ips 获取 kwargs['allowed_ips']，供后续业务分支继续处理。
            kwargs["allowed_ips"] = normalize_allowed_ips(kwargs.get("allowed_ips", wl.allowed_ips))
        # 遍历 ('name', 'whitelist_type', 'allowed_ips', 'description', 'is_active')，逐项执行当前集合的处理逻辑。
        for field in ("name", "whitelist_type", "allowed_ips", "description", "is_active"):
            # 根据 field in kwargs 选择对应业务分支。
            if field in kwargs:
                # 调用 setattr 完成当前阶段的外部交互或状态处理。
                setattr(wl, field, kwargs[field])
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(wl)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return wl.to_dict() if hasattr(wl, "to_dict") else {"id": wl.id}

    # 业务意图：删除一条白名单。
    @staticmethod
    @transactional
    async def delete_whitelist(db: AsyncSession, wl_id: int) -> dict:
        """删除一条白名单。

        调用方：DELETE /api/v1/ip-whitelist/{id}。
        通过 perform_delete 走项目统一删除策略（物理删除或写 deleted_at），以便与缓存失效逻辑一致。

        Args:
            db: 异步数据库会话。
            wl_id: 白名单主键。

        Returns:
            仅包含被删 id 的字典。

        Raises:
            BusinessError: 记录不存在时抛出 IP_WHITELIST_NOT_FOUND。
        """
        # 调用 execute 获取 r，供后续业务分支继续处理。
        r = await db.execute(select(IpWhitelist).where(IpWhitelist.id == wl_id))
        # 调用 scalar_one_or_none 获取 wl，供后续业务分支继续处理。
        wl = r.scalar_one_or_none()
        # 根据 not wl 选择对应业务分支。
        if not wl:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("IP_WHITELIST_NOT_FOUND", 404)

        # 按全局删除配置执行物理或逻辑删除，避免本服务单独写 deleted_at。
        from app.utils.delete_utils import perform_delete

        # 调用 perform_delete 完成当前阶段的外部交互或状态处理。
        await perform_delete(db, wl)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"id": wl_id}
