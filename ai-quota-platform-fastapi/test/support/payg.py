"""Published enterprise originals for disposable database integration fixtures."""

# 夹具时间统一为 UTC，历史恢复场景仅在隔离测试库内调整。
from datetime import UTC, datetime

# 复用测试事务会话，辅助函数不自行提交或创建数据库。
from sqlalchemy.ext.asyncio import AsyncSession

# 通过生产导入/发布服务准备价格，避免手工插入跳过约束的快照。
from app.domains.accounting.model_prices import ModelPriceService, PriceImport, PriceImportTarget

# 复用真实实现 app.domains.accounting.pricing_models，避免在本模块复制其规则
from app.domains.accounting.pricing_models import QuotaEqPricingRuleVersion

# 复用真实实现 app.domains.accounting.pricing_service，避免在本模块复制其规则
from app.domains.accounting.pricing_service import GovernancePricingAdminService, calculated_rule_checksum

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User


async def publish_fixture_payg(db: AsyncSession, *, at: datetime | None = None) -> QuotaEqPricingRuleVersion:
    """Use current publication APIs, optionally anchoring a historical recovery test clock."""
    # The caller exclusively owns the disposable schema and the transaction.
    rule = await db.get(QuotaEqPricingRuleVersion, 20601)
    # 已发布的固定夹具可复用，重复调用不会生成第二个生效版本。
    if rule.status != "draft":
        # 将 rule 交还调用方，作为 publish_fixture_payg 的处理结果
        return rule
    # 统一导入原币种百万 Token 价格，供应商规则不再自带基础单价。
    service = ModelPriceService(db)
    # 为 publish_fixture_payg 准备 receipt 场景数据
    receipt = await service.import_prices(
        1,
        PriceImport.model_validate(
            {
                "preview": False,
                "expected_target": PriceImportTarget.from_catalog(await service.current(1)),
                "document": {
                    "format_version": 1,
                    "models": [
                        {
                            "model": "deepseek-chat",
                            "currency": "CNY",
                            "prices": {
                                "input_tokens": {"price": "0.4", "unit_size": "1000000"},
                                "output_tokens": {"price": "1.6", "unit_size": "1000000"},
                            },
                        }
                    ],
                },
            }
        ),
    )
    # 目录和供应商规则在调用方同一事务中发布，后续网关可直接使用。
    catalog = await service.publish(1, receipt["catalog_id"], 100)
    # 等待 GovernancePricingAdminService(…).publish 完成 publish_fixture_payg 此阶段的边界操作
    await GovernancePricingAdminService(db).publish(rule, publisher_user_id=100, published_at=datetime.now(UTC))
    # 依据 at 区分处理路径，保证 publish_fixture_payg 只执行适用分支
    if at is not None:
        # Recovery scenarios use a fixed historical clock, never a production clock override.
        rule.effective_from = catalog.effective_from = at.astimezone(UTC).replace(tzinfo=None)
        # 为 publish_fixture_payg 准备 rule.checksum 场景数据
        rule.checksum = calculated_rule_checksum(rule)
    # 在返回前触发数据库约束，失败由外层事务整体回滚。
    await db.flush()
    # 将 rule 交还调用方，作为 publish_fixture_payg 的处理结果
    return rule
