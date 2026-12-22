"""上游供应商默认路由池及其账户成员关系的生命周期辅助函数。"""

# 模块说明：实现 default_pools 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 default_pools 使用标准接口完成其职责
from datetime import UTC, datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.supply.membership，避免在本模块复制其规则
from app.domains.supply.membership import add_account_to_pool

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, AccountPoolMembership, Provider, ProviderAccount


# 准备 DEFAULT_ACCOUNT_POOL_CODE，作为当前流程的中间状态或输出数据。
DEFAULT_ACCOUNT_POOL_CODE = "default"


# 业务意图：判断 ORM 池对象或字典是否使用供应商默认池 code。
def is_default_account_pool(pool: AccountPool | dict[str, object]) -> bool:
    """判断 ORM 池对象或字典是否使用供应商默认池 code。"""

    # 两种输入形态分别从属性或字典读取 code，最终都与固定默认值比较。
    code = pool.code if isinstance(pool, AccountPool) else pool.get("code")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return code == DEFAULT_ACCOUNT_POOL_CODE


# 业务意图：生成不超过 128 个字符的供应商默认池名称。
def _default_pool_name(provider: Provider) -> str:
    """生成不超过 128 个字符的供应商默认池名称。"""

    # 准备 suffix，作为当前流程的中间状态或输出数据。
    suffix = " 默认池"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"{provider.name[: 128 - len(suffix)]}{suffix}"


# 业务意图：按资源归属读取或创建默认池，并返回是否实际新增。
async def _ensure_default_pool(
    session: AsyncSession, provider: Provider, enterprise_id: int | None
) -> tuple[AccountPool, bool]:
    """按资源归属读取或创建默认池，并返回是否实际新增。"""
    # 根据 enterprise_id is None or enterprise_id != provider.enterprise_id 选择对应业务分支。
    if enterprise_id is None or enterprise_id != provider.enterprise_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("default pool must belong to the provider enterprise")
    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope = "enterprise"
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key = f"enterprise:{enterprise_id}"
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(AccountPool).where(
        AccountPool.code == DEFAULT_ACCOUNT_POOL_CODE,
        AccountPool.provider_id == provider.id,
        AccountPool.provider_scope_key == provider.scope_key,
        AccountPool.scope_key == scope_key,
        AccountPool.enterprise_id == enterprise_id,
    )
    # 调用 scalar_one_or_none 获取 pool，供后续业务分支继续处理。
    pool = (await session.execute(statement)).scalar_one_or_none()
    # 查询命中既有默认池时直接复用，避免重复插入并保持已有池成员关系。
    if pool is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return pool, False

    # 调用 AccountPool 获取 pool，供后续业务分支继续处理。
    pool = AccountPool(
        enterprise_id=enterprise_id,
        scope=scope,
        scope_key=scope_key,
        provider_id=provider.id,
        provider_scope_key=provider.scope_key,
        code=DEFAULT_ACCOUNT_POOL_CODE,
        name=_default_pool_name(provider),
        routing_policy="priority",
        supported_models=None,
        status="active",
        version=1,
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 并发首次保存时仅回滚重复建池的保存点，保留外层账号和成本事务。
        async with session.begin_nested():
            # 调用 add 完成当前阶段的外部交互或状态处理。
            session.add(pool)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await session.flush()
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except IntegrityError:
        # 锁定读可看到另一事务刚提交的池，避免 MySQL 可重复读快照漏读。
        existing = (await session.execute(statement.with_for_update())).scalar_one_or_none()
        # 根据 existing is None 选择对应业务分支。
        if existing is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return existing, False
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return pool, True


# 业务意图：补齐指定企业的供应商默认池；未指定企业时沿用供应商归属。
async def ensure_default_pool(
    session: AsyncSession, provider: Provider, *, enterprise_id: int | None = None
) -> AccountPool:
    """补齐指定企业的供应商默认池；未指定企业时沿用供应商归属。"""
    # 准备 owner，作为当前流程的中间状态或输出数据。
    owner = provider.enterprise_id if enterprise_id is None else enterprise_id
    # 调用 _ensure_default_pool 获取 (pool, _)，供后续业务分支继续处理。
    pool, _ = await _ensure_default_pool(session, provider, owner)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return pool


# 业务意图：确保账户属于其供应商默认池；已有成员时保持原覆盖配置并直接复用。
async def ensure_default_membership(
    session: AsyncSession,
    pool: AccountPool,
    account: ProviderAccount,
) -> AccountPoolMembership:
    """确保账户属于其供应商默认池；已有成员时保持原覆盖配置并直接复用。"""

    # 调用 scalar_one_or_none 获取 membership，供后续业务分支继续处理。
    membership = (
        await session.execute(
            select(AccountPoolMembership).where(
                AccountPoolMembership.pool_id == pool.id,
                AccountPoolMembership.account_id == account.id,
                AccountPoolMembership.scope_key == pool.scope_key,
            )
        )
    ).scalar_one_or_none()
    # 已有同池同账户成员时不重复调用成本前置校验，也不覆盖人工 priority/weight。
    if membership is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return membership

    # 首次成员关系交给统一入口创建，由该入口校验 scope、provider 和成本/审批前置条件。
    return await add_account_to_pool(
        session,
        pool=pool,
        account=account,
        at=datetime.now(UTC),
    )


# 业务意图：为现有供应商账户补齐默认池和成员关系。
async def ensure_default_account_pools(session: AsyncSession) -> tuple[int, int]:
    """为现有供应商账户补齐默认池和成员关系。

    Returns:
        (created_pools, created_memberships)，分别统计本次实际新增数量。
    """

    # 调用 all 获取 providers，供后续业务分支继续处理。
    providers = (await session.execute(select(Provider).order_by(Provider.id))).scalars().all()
    # 准备 created_pools，作为当前流程的中间状态或输出数据。
    created_pools = 0
    # 准备 created_memberships，作为当前流程的中间状态或输出数据。
    created_memberships = 0
    # 每家企业有独立供应商配置，账号和默认池必须沿用相同归属。
    for provider in providers:
        # 调用 all 获取 accounts，供后续业务分支继续处理。
        accounts = (
            (
                await session.execute(
                    select(ProviderAccount).where(
                        ProviderAccount.provider_id == provider.id,
                        ProviderAccount.provider_scope_key == provider.scope_key,
                    )
                )
            )
            .scalars()
            .all()
        )
        # 准备 accounts_by_enterprise，作为当前流程的中间状态或输出数据。
        accounts_by_enterprise: dict[int | None, list[ProviderAccount]] = {provider.enterprise_id: []}
        # 遍历 accounts，逐项执行当前集合的处理逻辑。
        for account in accounts:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            accounts_by_enterprise.setdefault(account.enterprise_id, []).append(account)
        # 遍历 accounts_by_enterprise.items()，逐项执行当前集合的处理逻辑。
        for owner, scoped_accounts in accounts_by_enterprise.items():
            # 调用 _ensure_default_pool 获取 (pool, created)，供后续业务分支继续处理。
            pool, created = await _ensure_default_pool(session, provider, owner)
            # 调用 int 获取 created_pools，供后续业务分支继续处理。
            created_pools += int(created)
            # 根据 not scoped_accounts 选择对应业务分支。
            if not scoped_accounts:
                # 根据当前条件调整循环控制流。
                continue
            # 调用 set 获取 existing_account_ids，供后续业务分支继续处理。
            existing_account_ids = set(
                (
                    await session.execute(
                        select(AccountPoolMembership.account_id).where(
                            AccountPoolMembership.pool_id == pool.id,
                            AccountPoolMembership.scope_key == pool.scope_key,
                        )
                    )
                )
                .scalars()
                .all()
            )
            # 遍历 scoped_accounts，逐项执行当前集合的处理逻辑。
            for account in scoped_accounts:
                # 已有成员保持其既有配置，缺失成员仍经过统一成本/审批校验。
                if account.id in existing_account_ids:
                    # 根据当前条件调整循环控制流。
                    continue
                # 调用 add_account_to_pool 完成当前阶段的外部交互或状态处理。
                await add_account_to_pool(
                    session,
                    pool=pool,
                    account=account,
                    at=datetime.now(UTC),
                )
                # 准备 created_memberships，作为当前流程的中间状态或输出数据。
                created_memberships += 1
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await session.flush()
    # 所有新增池/成员在调用方事务中 flush 完成，返回实际新增的两个计数。
    return created_pools, created_memberships
