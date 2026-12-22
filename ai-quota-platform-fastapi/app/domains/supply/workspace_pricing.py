"""Merge and publish whole PAYG rule versions within the caller's transaction."""

# 模块说明：实现 workspace_pricing 的职责、边界和可观察行为。

# 工作区保存精确倍率和 UTC 发布时间，基础单价交由企业目录维护。
from datetime import UTC, datetime

# 装配 Any, cast 依赖，使 workspace_pricing 使用标准接口完成其职责
from typing import Any, cast

# 版本分配依赖数据库当前读，不能以页面预览时的版本号自行推算。
from sqlalchemy.ext.asyncio import AsyncSession

# 复用规则发布服务，使嵌入式工作区与独立入口遵循相同校验和摘要规则。
from app.domains.accounting.pricing_service import GovernancePricingAdminService

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用共享边界 app.domains.supply.workspace_schemas，避免在本模块复制其规则
from app.domains.supply.workspace_schemas import WorkspacePricingInput


# 业务意图：Copy only declared writable fields from a public database row.
def input_fields(schema: Any, row: dict[str, Any]) -> dict[str, Any]:
    """Copy only declared writable fields from a public database row."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {key: value for key, value in row.items() if key in schema.model_fields}


# 业务意图：Normalize serialized database timestamps to aware UTC.
def parsed_time(value: str) -> datetime:
    """Normalize serialized database timestamps to aware UTC."""
    # 调用 fromisoformat 获取 result，供后续业务分支继续处理。
    result = datetime.fromisoformat(value)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result.replace(tzinfo=UTC) if result.tzinfo is None else result.astimezone(UTC)


# 业务意图：Select account then provider PAYG rules without per-line fallback.
def effective_rule(state: dict[str, Any], account_id: int | None, at: datetime) -> dict[str, Any] | None:
    """Select account then provider PAYG rules without per-line fallback."""
    # 遍历 [account_id, None] if account_id is not None else [None]，逐项执行当前集合的处理逻辑。
    for owner in [account_id, None] if account_id is not None else [None]:
        # 准备 matches，作为当前流程的中间状态或输出数据。
        matches = [
            rule
            for rule in state["rules"]
            if rule["status"] == "published"
            and rule["pricing_mode"] == "payg"
            and rule["scope_type"] == ("account_contract" if owner is not None else "provider_default")
            and rule["provider_account_id"] == owner
            and parsed_time(rule["effective_from"]) <= at
            and (rule["effective_to"] is None or parsed_time(rule["effective_to"]) > at)
        ]
        # 根据 len(matches) > 1 选择对应业务分支。
        if len(matches) > 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("pricing_rule_ambiguous", status_code=409)
        # 根据 matches 选择对应业务分支。
        if matches:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return cast(dict[str, Any], matches[0])
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：发布供应商日历及倍率，账号仅保存倍率覆盖。
async def publish_pricing(
    db: AsyncSession, state: dict[str, Any], pricing: WorkspacePricingInput,
    account_id: int | None, user_id: int, at: datetime,
) -> int:
    """Publish a multiplier/calendar version; original model prices live in the enterprise catalog."""
    # 为 publish_pricing 固定 (provider_id, enterprise_id) 的成员与顺序，后续处理以此集合为边界
    provider_id, enterprise_id = state["provider"]["id"], state["provider"]["enterprise_id"]
    # 经 GovernancePricingAdminService 取得 service，供 publish_pricing 后续步骤使用
    service = GovernancePricingAdminService(db)
    if account_id is None and pricing.tier_pricing is None:
        raise ApiBoundaryError("provider_tier_pricing_required")
    tier = pricing.tier_pricing.model_dump(mode="json", exclude_none=True, exclude_defaults=True) if pricing.tier_pricing else {}
    # 用 tier、account_id 守住此处前置约束，不满足合法路径时立即拒绝继续
    if account_id is not None and tier:
        # 终止 publish_pricing 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("payg_account_tier_pricing_forbidden")
    # 异步调用完成后保留 rule，供 publish_pricing 后续步骤使用
    rule = await service.create_draft(
        enterprise_id=enterprise_id, user_id=user_id,
        payload={"provider_id": provider_id, "provider_account_id": account_id,
                 "scope_type": "account_contract" if account_id is not None else "provider_default",
                 "upstream_billing_multiplier": pricing.upstream_billing_multiplier,
                 "payg_schedule": pricing.payg_schedule.model_dump(mode="json") if account_id is None else {},
                 "tier_pricing": tier},
    )
    # 等待 service.publish 完成 publish_pricing 此阶段的边界操作
    await service.publish(rule, publisher_user_id=user_id, published_at=at)
    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
    await db.flush()
    # 将 rule.id 交还调用方，作为 publish_pricing 的处理结果
    return rule.id
