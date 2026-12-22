"""Ordinary subscription procurement, publication and shared valuation contracts."""

# 模块说明：实现 test_quota_eq_s6_subscription_products 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_quota_eq_s6_subscription_products 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_quota_eq_s6_subscription_products 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_quota_eq_s6_subscription_products 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_quota_eq_s6_subscription_products 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_quota_eq_s6_subscription_products 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_quota_eq_s6_subscription_products 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.accounting.valuation_models，避免在本模块复制其规则
from app.domains.accounting.valuation_models import (
    QuotaEqConversionRateVersion,
    QuotaEqValuationPolicy,
)

# 复用真实实现 app.domains.accounting.valuation_service，避免在本模块复制其规则
from app.domains.accounting.valuation_service import (
    QuotaEqValuationService,
)

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    ProviderAccountCostVersion,
)

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import subscription_service as subscription_module

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用真实实现 app.domains.supply.provider_registry，避免在本模块复制其规则
from app.domains.supply.provider_registry import (
    BUILTIN_PROVIDER_REGISTRY,
    ProviderCapability,
)

# 复用真实实现 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import (
    ProviderSubscriptionProduct,
    ProviderSubscriptionProductVersion,
)

# 复用真实实现 app.domains.supply.subscription_schemas，避免在本模块复制其规则
from app.domains.supply.subscription_schemas import (
    SubscriptionAccountBind,
    SubscriptionProductPublish,
)

# 复用真实实现 app.domains.supply.subscription_service，避免在本模块复制其规则
from app.domains.supply.subscription_service import (
    SubscriptionProductError,
    SubscriptionProductService,
)


# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 9, 2, 1, tzinfo=UTC)
# 准备 NEXT_CYCLE，作为当前流程的中间状态或输出数据。
NEXT_CYCLE = NOW + timedelta(days=29)


# 业务意图：Minimal multi-row SQLAlchemy result.
class _RowsResult:
    """Minimal multi-row SQLAlchemy result."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows: list[Any]) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self._rows，作为当前流程的中间状态或输出数据。
        self._rows = rows

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self) -> _RowsResult:
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self) -> list[Any]:
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._rows


# 业务意图：Return one row set and collect inserted ORM rows.
class _RowsSession:
    """Return one row set and collect inserted ORM rows."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows: list[Any]) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.rows，作为当前流程的中间状态或输出数据。
        self.rows = rows
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added: list[Any] = []

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement: Any) -> _RowsResult:
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _RowsResult(self.rows)

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value: Any) -> None:
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self) -> None:
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：Old built-ins stay absent and optional capabilities remain declarative.
def test_builtin_provider_registry_is_the_confirmed_six_platforms() -> None:
    """Old built-ins stay absent and optional capabilities remain declarative."""

    # 保证内部不变量成立，避免无效状态继续传播。
    assert tuple(BUILTIN_PROVIDER_REGISTRY) == (
        "deepseek",
        "opencode_go",
        "glm",
        "kimi",
        "xiaomi_mimo",
        "bailian",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert BUILTIN_PROVIDER_REGISTRY["bailian"].name == "百炼"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert BUILTIN_PROVIDER_REGISTRY["deepseek"].supports(ProviderCapability.BALANCE_QUERY)
    # 准备 opencode_go，作为当前流程的中间状态或输出数据。
    opencode_go = BUILTIN_PROVIDER_REGISTRY["opencode_go"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert opencode_go.supports(ProviderCapability.INFERENCE)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert opencode_go.supports(ProviderCapability.MODEL_DISCOVERY)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert opencode_go.supports(ProviderCapability.QUOTA_QUERY)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [
        (
            preset.subscription_amount,
            preset.payment_currency,
            preset.billing_interval,
        )
        for preset in opencode_go.subscription_presets
    ] == [("10", "USD", "monthly")]


# 业务意图：Publishing a future rate closes, but never rewrites, the old version.
@pytest.mark.asyncio
async def test_database_rate_versions_freeze_old_values_and_support_future_effective_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Publishing a future rate closes, but never rewrites, the old version."""

    # 调用 QuotaEqConversionRateVersion 获取 old，供后续业务分支继续处理。
    old = QuotaEqConversionRateVersion(
        id=1,
        source_currency="USD",
        quota_eq_currency="CNY",
        version_no=1,
        rate=Decimal("7.1"),
        status="published",
        effective_from=datetime(2026, 1, 1),
        effective_to=None,
        source_reference="finance-v1",
        checksum="1" * 64,
        created_by_user_id=9,
        version=1,
    )
    # 调用 QuotaEqValuationPolicy 获取 policy，供后续业务分支继续处理。
    policy = QuotaEqValuationPolicy(id=1, quota_eq_currency="CNY", version=1)
    # 调用 _RowsSession 获取 session，供后续业务分支继续处理。
    session = _RowsSession([old])
    # 调用 QuotaEqValuationService 获取 service，供后续业务分支继续处理。
    service = QuotaEqValuationService(session)  # type: ignore[arg-type]
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "policy", AsyncMock(return_value=policy))

    # 调用 datetime 获取 future，供后续业务分支继续处理。
    future = datetime(2026, 10, 1, tzinfo=UTC)
    # 调用 publish_rate 获取 created，供后续业务分支继续处理。
    created = await service.publish_rate(
        source_currency="USD",
        rate="7.25",
        effective_from=future,
        source_reference="finance-v2",
        user_id=9,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert old.rate == Decimal("7.1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert old.status == "retired" and old.effective_to == future.replace(tzinfo=None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created.version_no == 2 and created.rate == Decimal("7.25")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created.effective_from == future.replace(tzinfo=None)

    # 准备 created.id，作为当前流程的中间状态或输出数据。
    created.id = 2
    # 准备 session.rows，作为当前流程的中间状态或输出数据。
    session.rows = [old]
    # 调用 resolve 获取 old_resolution，供后续业务分支继续处理。
    old_resolution = await service.resolve(
        "USD",
        at=datetime(2026, 9, 15, tzinfo=UTC),
    )
    # 准备 session.rows，作为当前流程的中间状态或输出数据。
    session.rows = [created]
    # 调用 resolve 获取 new_resolution，供后续业务分支继续处理。
    new_resolution = await service.resolve("USD", at=future)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (old_resolution.version_id, old_resolution.rate) == (1, Decimal("7.1"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (new_resolution.version_no, new_resolution.rate) == (2, Decimal("7.25"))


# 业务意图：Each account receives its own effective cost copy at the chosen boundary.
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "activation_mode,expected",
    [("next_cycle", NEXT_CYCLE), ("immediate", NOW)],
)
async def test_account_product_switch_uses_selected_activation_boundary(
    monkeypatch: pytest.MonkeyPatch,
    activation_mode: str,
    expected: datetime,
) -> None:
    """Each account receives its own effective cost copy at the chosen boundary."""

    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(
        id=10,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=20,
        provider_scope_key="enterprise:7",
        subscription_product_id=40,
        governance_mode="payg",
        version=1,
    )
    # 调用 ProviderSubscriptionProduct 获取 product，供后续业务分支继续处理。
    product = ProviderSubscriptionProduct(
        id=41,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=20,
        provider_scope_key="enterprise:7",
        status="active",
    )
    # 调用 ProviderSubscriptionProductVersion 获取 version，供后续业务分支继续处理。
    version = ProviderSubscriptionProductVersion(
        id=501,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        product_id=41,
        provider_id=20,
        version_no=1,
        status="published",
        subscription_amount=Decimal("100"),
        payment_currency="CNY",
        billing_interval="monthly",
        billing_interval_count=1,
        checksum="5" * 64,
        published_by_user_id=9,
        published_at=NOW,
    )
    # 调用 ProviderAccountCostVersion 获取 current，供后续业务分支继续处理。
    current = ProviderAccountCostVersion(
        id=800,
        cost_mode="subscription",
        billing_timezone="UTC",
        recognition_method="billing_cycle",
        recognition_proration_basis=None,
    )
    # 调用 SimpleNamespace 获取 session，供后续业务分支继续处理。
    session = SimpleNamespace(flush=AsyncMock())
    # 调用 SubscriptionProductService 获取 service，供后续业务分支继续处理。
    service = SubscriptionProductService(session)  # type: ignore[arg-type]
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "_active_cost_version", AsyncMock(return_value=current))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "_future_cost_versions", AsyncMock(return_value=()))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "_next_cycle_boundary", AsyncMock(return_value=NEXT_CYCLE))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    # 准备 captured，作为当前流程的中间状态或输出数据。
    captured: dict[str, Any] = {}
    # 调用 ProviderAccountCostVersion 获取 derived，供后续业务分支继续处理。
    derived = ProviderAccountCostVersion(id=801)

    # 业务意图：为测试场景构造 方法 create_draft 所需的输入、状态或替身。
    async def create_draft(*_args: Any, **kwargs: Any) -> ProviderAccountCostVersion:
        """为测试场景构造 方法 create_draft 所需的输入、状态或替身。"""
        # 调用 update 完成当前阶段的外部交互或状态处理。
        captured.update(kwargs["payload"])
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return derived

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(subscription_module, "create_cost_version_draft", create_draft)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        subscription_module,
        "publish_cost_version_draft",
        AsyncMock(return_value=derived),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(subscription_module, "materialize_subscription_cycle", AsyncMock())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        subscription_module.SubscriptionBillingSchedule,
        "generate",
        lambda **_kwargs: (SimpleNamespace(),),
    )

    # 调用 bind_account 完成当前阶段的外部交互或状态处理。
    await service.bind_account(
        account,
        product,
        version,
        user_id=9,
        activation_mode=activation_mode,
        at=NOW,
        billing_timezone="UTC",
        recognition_method="billing_cycle",
        recognition_proration_basis=None,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured["effective_from"] == expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured["subscription_product_version_id"] == 501
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured["subscription_fee_amount"] == "100"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.subscription_product_id == 41


# 业务意图：One publication reuses the account binding interface for every matching account.
@pytest.mark.asyncio
async def test_product_publication_can_sync_every_bound_account(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One publication reuses the account binding interface for every matching account."""

    # 准备 accounts，作为当前流程的中间状态或输出数据。
    accounts = [SimpleNamespace(id=10), SimpleNamespace(id=11)]
    # 调用 _RowsSession 获取 session，供后续业务分支继续处理。
    session = _RowsSession(accounts)
    # 调用 ProviderSubscriptionProduct 获取 product，供后续业务分支继续处理。
    product = ProviderSubscriptionProduct(
        id=41,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=20,
        provider_scope_key="enterprise:7",
        status="active",
    )
    # 调用 ProviderSubscriptionProductVersion 获取 version，供后续业务分支继续处理。
    version = ProviderSubscriptionProductVersion(
        id=501,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        product_id=41,
        provider_id=20,
        version_no=2,
        subscription_amount=Decimal("10"),
        payment_currency="USD",
        billing_interval="monthly",
        billing_interval_count=1,
        status="draft",
        formula_version="subscription-product-v1",
        version=1,
    )
    # 调用 SubscriptionProductService 获取 service，供后续业务分支继续处理。
    service = SubscriptionProductService(session)  # type: ignore[arg-type]
    # 调用 AsyncMock 获取 bind，供后续业务分支继续处理。
    bind = AsyncMock(
        side_effect=[
            ProviderAccountCostVersion(id=801),
            ProviderAccountCostVersion(id=802),
        ]
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "bind_account", bind)

    # 调用 publish_version 获取 (published, costs)，供后续业务分支继续处理。
    published, costs = await service.publish_version(
        product,
        version,
        user_id=9,
        published_at=NOW,
        activation_mode="next_cycle",
        apply_to_all_accounts=True,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert published.status == "published"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [cost.id for cost in costs] == [801, 802]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert bind.await_count == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(call.kwargs["activation_mode"] == "next_cycle" for call in bind.await_args_list)


# 业务意图：Custom schedules and provider ownership are validated centrally.
@pytest.mark.asyncio
async def test_product_shape_and_account_scope_rejections_are_fail_closed() -> None:
    """Custom schedules and provider ownership are validated centrally."""

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SubscriptionProductError, match="custom_billing_rrule_invalid"):
        # 调用 _validate_version_shape 完成当前阶段的外部交互或状态处理。
        await SubscriptionProductService._validate_version_shape(
            {
                "subscription_amount": "10",
                "payment_currency": "USD",
                "billing_interval": "custom",
            },
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    # 保证内部不变量成立，避免无效状态继续传播。
    assert SubscriptionProductPublish().activation_mode == "next_cycle"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert SubscriptionAccountBind(subscription_product_id=41).activation_mode == "next_cycle"

    # 调用 SubscriptionProductService 获取 service，供后续业务分支继续处理。
    service = SubscriptionProductService(SimpleNamespace())  # type: ignore[arg-type]
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(
        SubscriptionProductError,
        match="subscription_product_account_scope_mismatch",
    ):
        # 调用 bind_account 完成当前阶段的外部交互或状态处理。
        await service.bind_account(
            ProviderAccount(enterprise_id=7, provider_id=20),
            ProviderSubscriptionProduct(
                id=41,
                enterprise_id=7,
                provider_id=21,
            ),
            ProviderSubscriptionProductVersion(
                product_id=41,
                status="published",
            ),
            user_id=9,
            activation_mode="next_cycle",
            at=NOW,
            billing_timezone="UTC",
            recognition_method="billing_cycle",
            recognition_proration_basis=None,
        )
