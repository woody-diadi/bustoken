"""Versioned token-tier multipliers, independent of supplier contract factors."""

# 装配 Decimal 依赖，使 tier_pricing 使用标准接口完成其职责
from decimal import Decimal

# 装配 Annotated 依赖，使 tier_pricing 使用标准接口完成其职责
from typing import Annotated

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field

# 复用共享边界 app.domains.accounting.payg_schedule，避免在本模块复制其规则
from app.domains.accounting.payg_schedule import Factor


# 定义 TierMultipliers，集中描述该类型的数据与行为
class TierMultipliers(BaseModel):
    # 经 ConfigDict 取得 model_config，供 tier_pricing 后续步骤使用
    model_config = ConfigDict(extra="forbid")
    # 保存 fast_multiplier 的阶段状态，供 tier_pricing 后续判断与输出复用
    fast_multiplier: Factor | None = None
    # 保存 flex_multiplier 的阶段状态，供 tier_pricing 后续判断与输出复用
    flex_multiplier: Factor | None = None
    # 保存 ultrafast_multiplier 的阶段状态，供 tier_pricing 后续判断与输出复用
    ultrafast_multiplier: Factor | None = None

# 定义 TierPricing，集中描述该类型的数据与行为
class TierPricing(TierMultipliers):
    # 经 Field 取得 models，供 tier_pricing 后续步骤使用
    models: dict[Annotated[str, Field(pattern=r"^[1-9][0-9]*$")], TierMultipliers] = Field(default_factory=dict)

    # 定义函数 multiplier，接收 self, model_id, tier
    def multiplier(self, model_id: int, tier: str) -> Decimal | None:
        # 经 Dict.get 取得 key，供 multiplier 后续步骤使用
        key = {"priority": "fast_multiplier", "flex": "flex_multiplier", "ultrafast": "ultrafast_multiplier"}.get(tier)
        # 根据 key 识别可提前完成的路径，避免继续执行后续步骤
        if key is None:
            # 将 此分支约定的值 交还调用方，作为 multiplier 的处理结果
            return None
        # 经 self.models.get 取得 model，供 multiplier 后续步骤使用
        model = self.models.get(str(model_id))
        # 保存 value 的阶段状态，供 multiplier 后续判断与输出复用
        value = getattr(model, key) if model else None
        # 保存 value 的阶段状态，供 multiplier 后续判断与输出复用
        value = value if value is not None else getattr(self, key)
        # 将 value、Decimal 交还调用方，作为 multiplier 的处理结果
        return Decimal(value) if value is not None else None
