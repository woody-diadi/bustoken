"""Original-price snapshot integrity replaces supplier price-basis branches."""

# 复制快照后单独篡改结果，避免修改原对象掩盖恢复校验。
from copy import deepcopy

# 装配 UTC, datetime 依赖，使 test_quota_eq_s2_pricing 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_quota_eq_s2_pricing 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_quota_eq_s2_pricing 使用标准接口完成其职责
import pytest

# 使用生产输入契约和冻结对象验证旧参数拒绝与价格证据完整性。
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing

# 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import BillableUsageSnapshot, GovernancePricingError

# 复用真实实现 app.domains.accounting.pricing_schemas，避免在本模块复制其规则
from app.domains.accounting.pricing_schemas import PricingRuleCreate

# 复用真实实现 test.unit.test_payg_original_prices，避免在本模块复制其规则
from test.unit.test_payg_original_prices import rule


# 验证 supplier_payload_cannot_embed_old_prices_or_conversion 场景，使用独立测试输入和断言
def test_supplier_payload_cannot_embed_old_prices_or_conversion():
    # All obsolete business inputs fail rather than silently influencing the new formula.
    for field in ("native_to_quota_eq_rate","native_unit_code","minimum_native_charge","rate_lines","time_modifiers"):
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 supplier_payload_cannot_embed_old_prices_or_conversion 通过
        with pytest.raises(ValueError):
            # 调用 PricingRuleCreate 完成 test_supplier_payload_cannot_embed_old_prices_or_conversion 此阶段的边界操作
            PricingRuleCreate(provider_id=2,scope_type="provider_default",**{field:"1"})

# 验证 frozen_estimate_tampering_fails_before_settlement 场景，使用独立测试输入和断言
def test_frozen_estimate_tampering_fails_before_settlement():
    # Restoring a snapshot recomputes the estimate using its frozen originals and instant.
    source=rule()
    # 为 frozen_estimate_tampering_fails_before_settlement 准备 estimate 场景数据
    estimate=source.calculate_payg(BillableUsageSnapshot({"input_tokens":Decimal(100)}),collection_id=1,occurred_at=datetime(2026,10,19,tzinfo=UTC))
    # 通过真实 JSON 序列化生成持久化形状，再只篡改额度结果。
    payload=FrozenAttemptPricing(2,5,6,1,"default",source,estimate).to_json()
    # 为 frozen_estimate_tampering_fails_before_settlement 准备 altered 场景数据
    altered=deepcopy(payload)
    # 为 frozen_estimate_tampering_fails_before_settlement 准备 altered['estimate']['quota_eq_amount'] 场景数据
    altered["estimate"]["quota_eq_amount"]="999"
    # 恢复必须重新计算并拒绝不匹配金额，不能直接信任 JSON 中的结果。
    with pytest.raises(GovernancePricingError, match="integrity"):
        # 调用 FrozenAttemptPricing.from_json 完成 test_frozen_estimate_tampering_fails_before_settlement 此阶段的边界操作
        FrozenAttemptPricing.from_json(altered)
