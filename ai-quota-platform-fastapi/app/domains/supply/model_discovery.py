"""Record positive remote model evidence without inventing target-account support."""

# 模块说明：实现 model_discovery 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 model_discovery 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel


# 业务意图：Keep remote identities and manual disablement while adding reviewable bindings.
async def record_account_discovery(
    db: AsyncSession,
    account: ProviderAccount,
    models: list[ProviderModel],
    at: datetime,
) -> None:
    """Keep remote identities and manual disablement while adding reviewable bindings.

    The generic upstream list may be paginated, so absence is not treated as proof
    that a previously observed model disappeared. Only positive observations update.
    """
    # 异步调用完成后保留 provider，供 record_account_discovery 后续步骤使用
    provider = await db.get(Provider, account.provider_id)
    # 用 provider、provider.enterprise_id、account.enterprise_id 守住此处前置约束，不满足合法路径时立即拒绝继续
    if provider is None or provider.enterprise_id != account.enterprise_id:
        # 终止 record_account_discovery 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("account_provider_scope_mismatch")
    # 经 binding_endpoint_identity 取得 identity，供 record_account_discovery 后续步骤使用
    identity = binding_endpoint_identity(account, provider)
    # 调用 list 获取 bindings，供后续业务分支继续处理。
    bindings = list(
        (
            await db.scalars(
                select(ProviderAccountModel)
                .where(
                    ProviderAccountModel.provider_account_id == account.id,
                )
                .with_for_update()
            )
        ).all()
    )
    # 准备 by_remote，作为当前流程的中间状态或输出数据。
    by_remote = {row.remote_model_id: row for row in bindings}
    # 准备 by_model，作为当前流程的中间状态或输出数据。
    by_model = {row.provider_model_id: row for row in bindings}
    # 遍历 models，逐项执行当前集合的处理逻辑。
    for model in models:
        # 准备 binding，作为当前流程的中间状态或输出数据。
        binding = by_remote.get(model.model_name) or by_model.get(model.id)
        # 根据 binding is not None and binding.remote_model_id != model.model_name 选择对应业务分支。
        if binding is not None and binding.remote_model_id != model.model_name:
            # A shared catalog name is not evidence for a different account deployment.
            continue
        # 根据 binding is None 选择对应业务分支。
        if binding is None:
            # 调用 ProviderAccountModel 获取 binding，供后续业务分支继续处理。
            binding = ProviderAccountModel(
                enterprise_id=account.enterprise_id,
                provider_id=account.provider_id,
                endpoint_identity=identity,
                discovery_evidence={"kind": "remote_list", "observed_at": at.isoformat()},
                provider_account_id=account.id,
                provider_model_id=model.id,
                remote_model_id=model.model_name,
                is_active=False,
                is_manually_disabled=False,
                discovery_status="pending_review",
                discovered_at=at,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(binding)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 依据 binding.endpoint_identity、identity 区分处理路径，保证 record_account_discovery 只执行适用分支
            if binding.endpoint_identity != identity:
                # 保存 binding.is_active 的阶段状态，供 record_account_discovery 后续判断与输出复用
                binding.is_active = False
            # 保存 binding.endpoint_identity 的阶段状态，供 record_account_discovery 后续判断与输出复用
            binding.endpoint_identity = identity
            # 为 record_account_discovery 固定 binding.discovery_evidence 的成员与顺序，后续处理以此集合为边界
            binding.discovery_evidence = {"kind": "remote_list", "observed_at": at.isoformat()}
            # A rediscovery must never lift an operator's explicit disablement.
            binding.discovery_status = (
                "disabled" if binding.is_manually_disabled else "available" if binding.is_active else "pending_review"
            )
        # 准备 binding.last_seen_at，作为当前流程的中间状态或输出数据。
        binding.last_seen_at = at
        # 准备 binding.missing_since，作为当前流程的中间状态或输出数据。
        binding.missing_since = None
        # 准备 binding.consecutive_missing，作为当前流程的中间状态或输出数据。
        binding.consecutive_missing = 0
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
