"""Unit coverage for workspace boundaries and whole-rule preservation."""

# 模块说明：实现 test_provider_workspace 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 test_provider_workspace 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 SimpleNamespace 依赖，使 test_provider_workspace 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_provider_workspace 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用真实实现 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import SupplyApiError

# 复用真实实现 app.domains.supply.workspace_api，避免在本模块复制其规则
from app.domains.supply.workspace_api import authorize

# 复用真实实现 app.domains.supply.workspace_execution，避免在本模块复制其规则
from app.domains.supply.workspace_execution import account_targets

# 工作区测试围绕现行规则选择和倍率输入，不依赖已删除的价格维度子模型。
from app.domains.supply.workspace_pricing import effective_rule

# 复用真实实现 app.domains.supply.workspace_schemas，避免在本模块复制其规则
from app.domains.supply.workspace_schemas import WorkspacePayload, WorkspacePricingInput


# 业务意图：Create a precise test-only rate, without binary-float conversion.
def pricing(model_id: int = 1) -> WorkspacePricingInput:
    """Create a precise test-only rate, without binary-float conversion."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    # 最小配置只含精确倍率与可禁用日历，企业原价不重复提交。
    return WorkspacePricingInput(upstream_billing_multiplier="0.8", payg_schedule={"timezone": "UTC", "models": []})


# 验证 test workspace denies unprivileged read 场景，覆盖预期结果与失败语义。
@pytest.mark.parametrize("role", ["employee", "project_manager"])
def test_workspace_denies_unprivileged_read(role: str) -> None:
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApiBoundaryError) as error:
        # 调用 authorize 完成当前阶段的外部交互或状态处理。
        authorize(SimpleNamespace(role=role, enterprise_id=1), 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.status_code == 403


# 验证 test workspace read matrix 场景，覆盖预期结果与失败语义。
@pytest.mark.parametrize("role", ["admin", "enterprise_owner", "finance_admin", "operations_admin", "department_admin"])
def test_workspace_read_matrix(role: str) -> None:
    # 调用 authorize 完成当前阶段的外部交互或状态处理。
    authorize(SimpleNamespace(role=role, enterprise_id=1), 1)


# 验证 test workspace scope and pricing permissions 场景，覆盖预期结果与失败语义。
def test_workspace_scope_and_pricing_permissions() -> None:
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SupplyApiError) as error:
        # 调用 authorize 完成当前阶段的外部交互或状态处理。
        authorize(SimpleNamespace(role="enterprise_owner", enterprise_id=1), 2)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.status_code == 403
    # 调用 WorkspacePayload 获取 payload，供后续业务分支继续处理。
    payload = WorkspacePayload(source_account_id=10, pricing=pricing())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApiBoundaryError):
        # 调用 authorize 完成当前阶段的外部交互或状态处理。
        authorize(SimpleNamespace(role="operations_admin", enterprise_id=1), 1, payload=payload)
    # 调用 authorize 完成当前阶段的外部交互或状态处理。
    authorize(SimpleNamespace(role="enterprise_owner", enterprise_id=1), 1, payload=payload, apply=True)


# 验证 test all accounts freezes scoped selection 场景，覆盖预期结果与失败语义。
def test_all_accounts_freezes_scoped_selection() -> None:
    # 准备 state，作为当前流程的中间状态或输出数据。
    state = {"accounts": [{"id": 10}, {"id": 11}, {"id": 12}]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account_targets(state, WorkspacePayload(source_account_id=10, all_accounts=True)) == [11, 12]
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApiBoundaryError):
        # 调用 account_targets 完成当前阶段的外部交互或状态处理。
        account_targets(state, WorkspacePayload(source_account_id=10, target_account_ids=[99]))


# 验证 test draft rejects unsafe or ambiguous payload 场景，覆盖预期结果与失败语义。
@pytest.mark.parametrize(
    "extra",
    [
        {"credential_id": 42},
        {"all_accounts": True, "target_account_ids": [10]},
        {"subscription_version_id": 1, "pricing": pricing().model_dump()},
        {"models": [{"model_name": "same"}, {"model_name": "same"}]},
    ],
)
def test_draft_rejects_unsafe_or_ambiguous_payload(extra: dict) -> None:
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValidationError):
        # 调用 WorkspacePayload 完成当前阶段的外部交互或状态处理。
        WorkspacePayload(source_account_id=10, **extra)


# 验证 test draft can save an unmapped model 场景，覆盖预期结果与失败语义。
def test_draft_can_save_an_unmapped_model() -> None:
    # 调用 WorkspacePayload 获取 payload，供后续业务分支继续处理。
    payload = WorkspacePayload(source_account_id=10, models=[{"model_name": "needs-review"}])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "canonical_model_id" not in type(payload.models[0]).model_fields


# 验证 test account price resolution has no model fallback 场景，覆盖预期结果与失败语义。
def test_account_price_resolution_has_no_model_fallback() -> None:
    # 准备 rules，作为当前流程的中间状态或输出数据。
    rules = [
        {"id": 1, "scope_type": "provider_default", "provider_account_id": None},
        {"id": 2, "scope_type": "account_contract", "provider_account_id": 10},
    ]
    # 遍历 rules，逐项执行当前集合的处理逻辑。
    for rule in rules:
        # 调用 update 完成当前阶段的外部交互或状态处理。
        rule.update(status="published", pricing_mode="payg", effective_from="2020-01-01T00:00:00", effective_to=None)
    # 准备 state，作为当前流程的中间状态或输出数据。
    state = {"rules": rules}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert effective_rule(state, 10, datetime.now(UTC))["id"] == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert effective_rule(state, 11, datetime.now(UTC))["id"] == 1


def test_provider_default_pricing_requires_explicit_tiers() -> None:
    """An omitted supplier setting cannot silently inherit or clear a tier policy."""
    for missing in ({}, {"tier_pricing": None}):
        with pytest.raises(ValidationError, match="provider_tier_pricing_required"):
            WorkspacePayload.model_validate({"pricing_scope": "provider_default", "pricing": missing})
    payload = WorkspacePayload.model_validate({"pricing_scope": "provider_default", "pricing": {"tier_pricing": {}}})
    assert payload.pricing is not None and payload.pricing.tier_pricing is not None


def test_supplier_configuration_rejects_embedded_prices():
    """The supplier editor cannot reintroduce a second original-price source."""
    # Removed fields fail at the typed boundary instead of being silently ignored.
    with pytest.raises(ValidationError):
        # 调用 WorkspacePricingInput 完成 test_supplier_configuration_rejects_embedded_prices 此阶段的边界操作
        WorkspacePricingInput(rates=[{"native_unit_rate": "10"}])


# 业务意图：A subscription copy cannot silently replace an existing target subscription.
@pytest.mark.asyncio
async def test_subscription_fill_missing_preserves_target_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    """A subscription copy cannot silently replace an existing target subscription."""

    # 装配 asynccontextmanager 依赖，使 test_subscription_fill_missing_preserves_target_contract 使用标准接口完成其职责
    from contextlib import asynccontextmanager

    # 装配 AsyncMock 依赖，使 test_subscription_fill_missing_preserves_target_contract 使用标准接口完成其职责
    from unittest.mock import AsyncMock

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import workspace_execution

    # 验证 savepoint 场景，覆盖预期结果与失败语义。
    @asynccontextmanager
    async def savepoint():
        # 执行当前表达式，保持其副作用和初始化时序。
        yield

    # 调用 SimpleNamespace 获取 db，供后续业务分支继续处理。
    db = SimpleNamespace(begin_nested=savepoint)
    # 准备 state，作为当前流程的中间状态或输出数据。
    state = {
        "provider": {"id": 1},
        "accounts": [
            {"id": 10, "account_label": "source", "governance_mode": "payg", "subscription_product_id": None},
            {"id": 11, "account_label": "target", "governance_mode": "request", "subscription_product_id": 50},
        ],
        "rules": [],
    }
    # 调用 AsyncMock 获取 bind，供后续业务分支继续处理。
    bind = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(workspace_execution, "apply_shared_models", AsyncMock(return_value=[]))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(workspace_execution, "apply_account_models", AsyncMock(return_value=[]))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(workspace_execution, "bind_subscription", bind)
    # 调用 WorkspacePayload 获取 payload，供后续业务分支继续处理。
    payload = WorkspacePayload(source_account_id=10, target_account_ids=[11], subscription_version_id=60)
    # 调用 execute_configuration 获取 result，供后续业务分支继续处理。
    result = await workspace_execution.execute_configuration(db, state, payload, 1, False, datetime.now(UTC))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert bind.await_count == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["accounts"][1]["price_action"] == "preserved_subscription"
