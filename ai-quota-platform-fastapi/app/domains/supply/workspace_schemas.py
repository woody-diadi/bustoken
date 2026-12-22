"""Strict inputs for the provider configuration workspace."""

# 模块说明：实现 workspace_schemas 的职责、边界和可观察行为。

# 装配 Literal 依赖，使 workspace_schemas 使用标准接口完成其职责
from typing import Literal

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, model_validator

# 复用共享边界 app.domains.accounting.payg_schedule，避免在本模块复制其规则
from app.domains.accounting.payg_schedule import Factor, PaygSchedule

# 复用计费核心的倍率精度和日历契约，工作区不另造一套宽松输入规则。
from app.domains.accounting.tier_pricing import TierPricing


# 业务意图：Reject unknown fields, particularly credentials and runtime state.
class StrictInput(BaseModel):
    """Reject unknown fields, particularly credentials and runtime state."""

    # 调用 ConfigDict 获取 model_config，供后续业务分支继续处理。
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# 业务意图：An upstream model identity, shared mapping and account permission.
class WorkspaceModelInput(StrictInput):
    # 经 ConfigDict 取得 model_config，供 workspace_schemas 后续步骤使用
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    """An upstream model identity, shared mapping and account permission."""

    # 调用 Field 获取 model_name，供后续业务分支继续处理。
    model_name: str = Field(min_length=1, max_length=255)
    # 调用 Field 获取 display_name，供后续业务分支继续处理。
    display_name: str = Field(default="", max_length=128)
    # 准备 enabled，作为当前流程的中间状态或输出数据。
    enabled: bool = True
    # 准备 provider_enabled，作为当前流程的中间状态或输出数据。
    provider_enabled: bool | None = None


# 业务意图：A complete set of selected-model rates with explicit rule units.
class WorkspacePricingInput(StrictInput):
    """A complete set of selected-model rates with explicit rule units."""

    # A workspace edits supplier policy without duplicating enterprise model originals.
    upstream_billing_multiplier: Factor = "1"
    # 保存 tier_pricing 的阶段状态，供 workspace_schemas 后续判断与输出复用
    tier_pricing: TierPricing | None = None
    # 经 Field 取得 payg_schedule，供 workspace_schemas 后续步骤使用
    payg_schedule: PaygSchedule = Field(default_factory=PaygSchedule)


class WorkspacePayload(StrictInput):
    """An editable aggregate; account selection never crosses a provider."""

    # 调用 Field 获取 source_account_id，供后续业务分支继续处理。
    source_account_id: int | None = Field(default=None, gt=0)
    # 准备 pricing_scope，作为当前流程的中间状态或输出数据。
    pricing_scope: Literal["account_contract", "provider_default"] = "account_contract"
    # 调用 Field 获取 models，供后续业务分支继续处理。
    models: list[WorkspaceModelInput] = Field(default_factory=list, max_length=200)
    # 准备 pricing，作为当前流程的中间状态或输出数据。
    pricing: WorkspacePricingInput | None = None
    # 调用 Field 获取 target_account_ids，供后续业务分支继续处理。
    target_account_ids: list[int] = Field(default_factory=list, max_length=1000)
    # 准备 all_accounts，作为当前流程的中间状态或输出数据。
    all_accounts: bool = False
    # 准备 copy_models，作为当前流程的中间状态或输出数据。
    copy_models: bool = True
    # 准备 copy_prices，作为当前流程的中间状态或输出数据。
    copy_prices: bool = True
    # 准备 strategy，作为当前流程的中间状态或输出数据。
    strategy: Literal["fill_missing", "overwrite_selected"] = "fill_missing"
    # 调用 Field 获取 subscription_version_id，供后续业务分支继续处理。
    subscription_version_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 retry_operation_id，供后续业务分支继续处理。
    retry_operation_id: str | None = Field(default=None, max_length=36)

    # 业务意图：Reject ambiguous targets and mixed subscription/PAYG writes.
    @model_validator(mode="after")
    def validate_scope(self) -> "WorkspacePayload":
        """Reject ambiguous targets and mixed subscription/PAYG writes."""
        # 根据 len({item.model_name for item in self.models}) != len(self.models) 选择对应业务分支。
        if len({item.model_name for item in self.models}) != len(self.models):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("duplicate_model")
        # 根据 len(set(self.target_account_ids)) != len(self.target_account_ids) 选择对应业务分支。
        if len(set(self.target_account_ids)) != len(self.target_account_ids):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("duplicate_account")
        # 根据 self.all_accounts and self.target_account_ids 选择对应业务分支。
        if self.all_accounts and self.target_account_ids:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("ambiguous_targets")
        # 根据 self.pricing_scope == 'account_contract' and self.source_account_id is None 选择对应业务分支。
        if self.pricing_scope == "account_contract" and self.source_account_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("source_account_required")
        # 根据 self.subscription_version_id and (self.pricing or self.pricing_scope != 'account_… 选择对应业务分支。
        if self.subscription_version_id and (self.pricing or self.pricing_scope != "account_contract"):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("subscription_scope_invalid")
        if self.pricing_scope == "provider_default" and self.pricing is not None and self.pricing.tier_pricing is None:
            raise ValueError("provider_tier_pricing_required")
        return self


# 业务意图：Create or optimistically update a persisted draft.
class WorkspaceDraftInput(StrictInput):
    """Create or optimistically update a persisted draft."""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int = Field(gt=0)
    # 调用 Field 获取 draft_id，供后续业务分支继续处理。
    draft_id: str | None = Field(default=None, max_length=36)
    # 调用 Field 获取 expected_version，供后续业务分支继续处理。
    expected_version: int | None = Field(default=None, gt=0)
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload: WorkspacePayload


# 业务意图：Preview a specific persisted revision.
class WorkspacePreviewInput(StrictInput):
    """Preview a specific persisted revision."""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int = Field(gt=0)
    # 调用 Field 获取 expected_version，供后续业务分支继续处理。
    expected_version: int = Field(gt=0)


# 业务意图：An idempotency key identifies one logical execution attempt.
class WorkspaceApplyInput(WorkspacePreviewInput):
    """An idempotency key identifies one logical execution attempt."""

    # 调用 Field 获取 operation_id，供后续业务分支继续处理。
    operation_id: str = Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
    # 调用 Field 获取 state_digest，供后续业务分支继续处理。
    state_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


# 业务意图：Check saved configuration with explicit routing context.
class WorkspaceReadinessInput(StrictInput):
    """Check saved configuration with explicit routing context."""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int = Field(gt=0)
    # 调用 Field 获取 account_id，供后续业务分支继续处理。
    account_id: int = Field(gt=0)
    # 调用 Field 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: int | None = Field(default=None, gt=0)
    # 准备 protocol，作为当前流程的中间状态或输出数据。
    protocol: Literal["openai_chat", "anthropic_messages", "openai_responses"] = "openai_chat"
    # 调用 Field 获取 service_tier，供后续业务分支继续处理。
    service_tier: str = Field(default="default", min_length=1, max_length=32)
    # 调用 Field 获取 model_names，供后续业务分支继续处理。
    model_names: list[str] = Field(default_factory=list, max_length=200)
    # 调用 Field 获取 requested_model，供后续业务分支继续处理。
    requested_model: str | None = Field(default=None, max_length=255)
