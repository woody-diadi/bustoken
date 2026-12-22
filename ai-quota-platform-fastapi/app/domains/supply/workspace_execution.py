"""Transactional provider configuration drafts, previews and account copies."""

# 模块说明：实现 workspace_execution 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 workspace_execution 使用标准接口完成其职责
from datetime import datetime

# 装配 Any 依赖，使 workspace_execution 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用共享边界 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import ProviderSubscriptionProduct, ProviderSubscriptionProductVersion

# 复用共享边界 app.domains.supply.subscription_service，避免在本模块复制其规则
from app.domains.supply.subscription_service import SubscriptionProductService

# 复用共享边界 app.domains.supply.workspace_pricing，避免在本模块复制其规则
from app.domains.supply.workspace_pricing import effective_rule, publish_pricing

# 复用共享边界 app.domains.supply.workspace_schemas，避免在本模块复制其规则
from app.domains.supply.workspace_schemas import WorkspacePayload


# 业务意图：Freeze all-account selection inside the current provider and enterprise.
def account_targets(state: dict[str, Any], payload: WorkspacePayload) -> list[int]:
    """Freeze all-account selection inside the current provider and enterprise."""
    # 只允许当前 provider/enterprise 快照中的账户参与执行，防止跨租户写入。
    available = {row["id"] for row in state["accounts"]}
    # 合并显式目标和 source，统一校验所有请求涉及的账户边界。
    requested = set(payload.target_account_ids)
    # 根据 payload.source_account_id is not None 选择对应业务分支。
    if payload.source_account_id is not None:
        # 调用 add 完成当前阶段的外部交互或状态处理。
        requested.add(payload.source_account_id)
    # 任何快照外账户都意味着请求已越过当前工作区作用域，必须拒绝。
    if not requested <= available:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("workspace_account_scope", status_code=409)
    # all_accounts 使用已冻结的可用集合，普通请求则只处理显式选中的账户。
    targets = available if payload.all_accounts else set(payload.target_account_ids)
    # 首次复制不把 source 再当作目标；重试保留原目标集合以实现幂等恢复。
    if not payload.retry_operation_id:
        # 调用 discard 完成当前阶段的外部交互或状态处理。
        targets.discard(payload.source_account_id)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return sorted(targets)


async def apply_shared_models(db, state, payload, actor_id, is_admin, at):
    """Update display metadata only; catalog names never decide collection identity."""
    # 为 apply_shared_models 固定 changes 的成员与顺序，后续处理以此集合为边界
    changes = []
    # 逐轮处理 payload.models，使 apply_shared_models 按声明的范围推进
    for item in payload.models:
        # 异步调用完成后保留 row，供 apply_shared_models 后续步骤使用
        row = await db.scalar(
            select(ProviderModel).where(
                ProviderModel.provider_id == state["provider"]["id"], ProviderModel.model_name == item.model_name
            )
        )
        # 用 row 守住此处前置约束，不满足合法路径时立即拒绝继续
        if row is None:
            # 终止 apply_shared_models 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("workspace_discovery_required", status_code=409)
        # 保存 row.display_name 的阶段状态，供 apply_shared_models 后续判断与输出复用
        row.display_name = item.display_name or item.model_name
        # 依据 item.provider_enabled 区分处理路径，保证 apply_shared_models 只执行适用分支
        if item.provider_enabled is not None:
            # 保存 row.is_active 的阶段状态，供 apply_shared_models 后续判断与输出复用
            row.is_active = item.provider_enabled
        # 通过 changes.append 维护 apply_shared_models 的阶段集合，使后续成员处理基于最新状态
        changes.append({"model_name": item.model_name, "action": "updated", "provider_enabled": row.is_active})
    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
    await db.flush()
    # 将 changes 交还调用方，作为 apply_shared_models 的处理结果
    return changes


async def apply_account_models(db, state, payload, account_id, source):
    """Only an account's own evidence may be confirmed; copying never creates evidence."""
    # 异步调用完成后保留 account，供 apply_account_models 后续步骤使用
    account = await db.get(ProviderAccount, account_id)
    # 异步调用完成后保留 provider，供 apply_account_models 后续步骤使用
    provider = await db.get(Provider, state["provider"]["id"])
    # 用 account、account.enterprise_id、provider.enterprise_id、account.pro… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if account is None or account.enterprise_id != provider.enterprise_id or account.provider_id != provider.id:
        # 终止 apply_account_models 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("workspace_account_scope", status_code=409)
    # 经 binding_endpoint_identity 取得 current，供 apply_account_models 后续步骤使用
    current = binding_endpoint_identity(account, provider)
    # 为 apply_account_models 固定 changes 的成员与顺序，后续处理以此集合为边界
    changes = []
    # 逐轮处理 payload.models，使 apply_account_models 按声明的范围推进
    for item in payload.models:
        # 异步调用完成后保留 row，供 apply_account_models 后续步骤使用
        row = await db.scalar(
            select(ProviderAccountModel)
            .where(
                ProviderAccountModel.provider_account_id == account_id,
                ProviderAccountModel.remote_model_id == item.model_name,
            )
            .with_for_update()
        )
        # 保存 action 的阶段状态，供 apply_account_models 后续判断与输出复用
        action = "updated"
        # 依据 row、row.endpoint_identity、current、row.discovery_status 区分处理路径，保证 apply_account_models 只执行适用分支
        if row is None or row.endpoint_identity != current or row.discovery_status == "missing":
            # 保存 action 的阶段状态，供 apply_account_models 后续判断与输出复用
            action = "pending_verification"
        # 依据 source、row.is_manually_disabled、payload.strategy 区分处理路径，保证 apply_account_models 只执行适用分支
        elif not source and (payload.strategy == "fill_missing" or row.is_manually_disabled):
            # 保存 action 的阶段状态，供 apply_account_models 后续判断与输出复用
            action = "preserved"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 apply_account_models 固定 (row.is_active, row.is_manually_disabled) 的成员与顺序，后续处理以此集合为边界
            row.is_active, row.is_manually_disabled = item.enabled, not item.enabled
            # 保存 row.discovery_status 的阶段状态，供 apply_account_models 后续判断与输出复用
            row.discovery_status = "available" if item.enabled else "disabled"
        # 通过 changes.append 维护 apply_account_models 的阶段集合，使后续成员处理基于最新状态
        changes.append(
            {
                "model_name": item.model_name,
                "action": action,
                "enabled": bool(row and row.is_active),
                "requested_enabled": item.enabled,
            }
        )
    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
    await db.flush()
    # 将 changes 交还调用方，作为 apply_account_models 的处理结果
    return changes


# 业务意图：Use the subscription domain's commercial and cost validation.
async def bind_subscription(db: AsyncSession, version_id: int, account_id: int, user_id: int, at: datetime) -> None:
    """Use the subscription domain's commercial and cost validation."""
    # 订阅绑定必须重新加载账户、版本和商品，不能信任前端预览对象。
    account = await db.get(ProviderAccount, account_id)
    # 调用 get 获取 version，供后续业务分支继续处理。
    version = await db.get(ProviderSubscriptionProductVersion, version_id)
    # 根据 account is None or version is None 选择对应业务分支。
    if account is None or version is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("workspace_not_found", status_code=404)
    # 调用 get 获取 product，供后续业务分支继续处理。
    product = await db.get(ProviderSubscriptionProduct, version.product_id)
    # 根据 product is None 选择对应业务分支。
    if product is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("workspace_not_found", status_code=404)
    # 复用订阅域的商业校验、计费规则和立即生效时序，避免重复实现。
    await SubscriptionProductService(db).bind_account(
        account,
        product,
        version,
        user_id=user_id,
        activation_mode="immediate",
        at=at,
        billing_timezone=None,
        recognition_method=None,
        recognition_proration_basis=None,
    )


# 业务意图：Apply shared metadata followed by atomic per-account savepoints.
async def execute_configuration(
    db: AsyncSession, state: dict[str, Any], payload: WorkspacePayload, user_id: int, is_admin: bool, at: datetime
) -> dict[str, Any]:
    """Apply shared metadata followed by atomic per-account savepoints."""
    # 先冻结目标账户集合，整个执行过程不再接受超出预览范围的 ID。
    targets = account_targets(state, payload)
    # 重试只补失败账户，跳过共享模型更新以避免重复写入全局元数据。
    shared = (
        await apply_shared_models(db, state, payload, user_id, is_admin, at) if not payload.retry_operation_id else []
    )
    # 汇总共享模型和账户结果，保持部分成功/失败状态对调用方可见。
    results = []
    # 首次执行包含 source；按 provider 默认定价时额外处理 provider 级规则。
    ids: list[int | None] = [*([] if payload.retry_operation_id else [payload.source_account_id]), *targets]
    # provider_default 需要额外处理 provider 级规则，且只在首次执行时插入。
    if payload.pricing_scope == "provider_default" and None not in ids and not payload.retry_operation_id:
        # 调用 insert 完成当前阶段的外部交互或状态处理。
        ids.insert(0, None)
    # 每个账户单独建立结果和 savepoint，允许部分成功并准确报告失败项。
    for account_id in ids:
        # 准备 source，作为当前流程的中间状态或输出数据。
        source = account_id == payload.source_account_id
        # 调用 next 获取 account，供后续业务分支继续处理。
        account = next((row for row in state["accounts"] if row["id"] == account_id), None)
        # 先建立成功默认值，异常分支再覆盖为可重试的失败结果。
        result: dict[str, Any] = {
            "account_id": account_id,
            "account_label": account["account_label"] if account else "provider_default",
            "models": [],
            "price_action": "unchanged",
            "status": "succeeded",
        }
        # 单账户 savepoint 失败只回滚该账户，不能抹掉前面已成功的账户结果。
        try:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with db.begin_nested():
                # 仅在 source 或显式复制模型时写入账户级远端映射。
                if account_id is not None and (source or payload.copy_models):
                    # 调用 apply_account_models 获取 result['models']，供后续业务分支继续处理。
                    result["models"] = await apply_account_models(db, state, payload, account_id, source)
                # 订阅版本优先于手工价格，并按 source/copy_prices 决定传播范围。
                if payload.subscription_version_id and (source or payload.copy_prices) and account_id is not None:
                    # 读取当前有效价格规则，后续决定是保护、跳过还是新建。
                    existing = effective_rule(state, account_id, at)
                    # 豁免治理账户不绑定订阅，返回跳过动作而不是篡改其商业状态。
                    if account and account["governance_mode"] == "exempt":
                        # 准备 result['price_action']，作为当前流程的中间状态或输出数据。
                        result["price_action"] = "skipped_subscription_or_exempt"
                    # fill_missing 保留已有订阅账户，避免批量复制覆盖独立合同。
                    elif (
                        not source
                        and payload.strategy == "fill_missing"
                        and account
                        and account["subscription_product_id"]
                    ):
                        # 准备 result['price_action']，作为当前流程的中间状态或输出数据。
                        result["price_action"] = "preserved_subscription"
                    # 已有账户级合同同样优先于批量默认值，保持合同来源不可变。
                    elif (
                        not source
                        and payload.strategy == "fill_missing"
                        and existing
                        and existing["scope_type"] == "account_contract"
                    ):
                        # 准备 result['price_action']，作为当前流程的中间状态或输出数据。
                        result["price_action"] = "preserved_account_contract"
                    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                    else:
                        # 只有未被保护的账户才真正绑定订阅版本。
                        await bind_subscription(db, payload.subscription_version_id, account_id, user_id, at)
                        # 准备 result['price_action']，作为当前流程的中间状态或输出数据。
                        result["price_action"] = "subscription_bound"
                    # 没有订阅版本时才处理手工定价，并允许 provider 默认规则落库。
                # 依据 payload.pricing、source、payload.copy_prices、account_id 区分处理路径，保证 execute_configuration 只执行适用分支
                elif payload.pricing and (source or payload.copy_prices or account_id is None):
                    # 非 pay-as-you-go 账户不再叠加手工价格，防止商业规则冲突。
                    if account and account["governance_mode"] != "payg":
                        # 准备 result['price_action']，作为当前流程的中间状态或输出数据。
                        result["price_action"] = "skipped_subscription_or_exempt"
                    # provider_default 账户沿用有效规则，实际金额由解析层统一计算。
                    elif account_id is not None and payload.pricing_scope == "provider_default":
                        # 准备 result['price_action']，作为当前流程的中间状态或输出数据。
                        result["price_action"] = "uses_effective_rule"
                    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                    else:
                        # 手工价格发布前再次读取有效规则，避免覆盖账户合同。
                        existing = effective_rule(state, account_id, at)
                        # fill_missing 不覆盖已存在的账户合同，其余情况才发布新版本。
                        if (
                            not source
                            and account_id is not None
                            and payload.strategy == "fill_missing"
                            and existing
                            and existing["scope_type"] == "account_contract"
                        ):
                            # 准备 result['price_action']，作为当前流程的中间状态或输出数据。
                            result["price_action"] = "preserved_account_contract"
                        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                        else:
                            # 调用 publish_pricing 获取 result['rule_id']，供后续业务分支继续处理。
                            result["rule_id"] = await publish_pricing(
                                db, state, payload.pricing, account_id, user_id, at
                            )
                            # 准备 result['price_action']，作为当前流程的中间状态或输出数据。
                            result["price_action"] = "new_version"
        # 捕获单账户异常并标记回滚，保留错误码供后续重试和审计使用。
        except Exception as exc:
            # 调用 update 完成当前阶段的外部交互或状态处理。
            result.update(
                status="failed",
                error_code=getattr(exc, "code", "workspace_apply_failed"),
                models=[],
                price_action="rolled_back",
            )
        # 调用 append 完成当前阶段的外部交互或状态处理。
        results.append(result)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {"shared_models": shared, "accounts": results}
