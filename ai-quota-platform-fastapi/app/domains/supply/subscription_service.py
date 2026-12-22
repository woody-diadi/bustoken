"""订阅产品发布、版本冻结与账户级成本版本绑定服务。"""

# 模块说明：实现 subscription_service 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 subscription_service 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 subscription_service 使用标准接口完成其职责
from decimal import Decimal

# 装配 re 依赖，使 subscription_service 使用标准接口完成其职责
import re

# 装配 Any 依赖，使 subscription_service 使用标准接口完成其职责
from typing import Any

# 装配 ZoneInfo, ZoneInfoNotFoundError 依赖，使 subscription_service 使用标准接口完成其职责
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import canonical_digest, decimal_value

# 复用共享边界 app.domains.costing.application，避免在本模块复制其规则
from app.domains.costing.application import SubscriptionBillingSchedule

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError

# 复用共享边界 app.domains.costing.lifecycle，避免在本模块复制其规则
from app.domains.costing.lifecycle import materialize_subscription_cycle

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    ProviderAccountCostVersion,
    SubscriptionBillingCycle,
)

# 复用共享边界 app.domains.costing.version_mutations，避免在本模块复制其规则
from app.domains.costing.version_mutations import (
    create_cost_version_draft,
    publish_cost_version_draft,
)

# 容量观测保留其商业账期，发布新版本时不能删除已取样周期。
# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用共享边界 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import (
    ProviderSubscriptionProduct,
    ProviderSubscriptionProductVersion,
)


# 业务意图：稳定的产品配置/激活错误；code 供 API 与审计记录使用。
class SubscriptionProductError(RuntimeError):
    """稳定的产品配置/激活错误；code 供 API 与审计记录使用。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, code: str, *, status_code: int = 409) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(code)


# 业务意图：处理 方法 _utc 对应的领域操作、校验或转换。
def _utc(value: datetime) -> datetime:
    # 数据库无时区时间按 UTC 解释；带时区时间统一换算为 UTC。
    """处理 方法 _utc 对应的领域操作、校验或转换。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# 业务意图：处理 方法 _db 对应的领域操作、校验或转换。
def _db(value: datetime) -> datetime:
    """处理 方法 _db 对应的领域操作、校验或转换。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _utc(value).replace(tzinfo=None)


# 业务意图：管理供应商产品、不可变商业版本以及账户本地成本副本。
class SubscriptionProductService:
    """管理供应商产品、不可变商业版本以及账户本地成本副本。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, session: AsyncSession) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session

    # 业务意图：在企业范围内的供应商下创建稳定产品身份。
    async def create_product(
        self,
        *,
        enterprise_id: int,
        provider_id: int,
        code: str,
        name: str,
        description: str | None,
        user_id: int,
        builtin_product_code: str | None = None,
    ) -> ProviderSubscriptionProduct:
        """在企业范围内的供应商下创建稳定产品身份。"""

        # 调用 _enterprise_provider 获取 provider，供后续业务分支继续处理。
        provider = await self._enterprise_provider(enterprise_id, provider_id)
        # 产品身份绑定企业供应商，采购条款和后续版本不能跨企业复用。
        scope_key = f"enterprise:{enterprise_id}"
        # 调用 ProviderSubscriptionProduct 获取 row，供后续业务分支继续处理。
        row = ProviderSubscriptionProduct(
            enterprise_id=enterprise_id,
            scope="enterprise",
            scope_key=scope_key,
            provider_id=int(provider.id),
            provider_scope_key=provider.scope_key,
            code=code,
            name=name,
            description=description,
            builtin_product_code=builtin_product_code,
            status="active",
            created_by_user_id=user_id,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self._session.add(row)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self._session.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：创建采购条款草稿；请求扣额由统一原价计费独立处理。
    async def create_version(
        self,
        product: ProviderSubscriptionProduct,
        *,
        payload: dict[str, Any],
        user_id: int,
    ) -> ProviderSubscriptionProductVersion:
        """创建采购条款草稿；请求扣额由统一原价计费独立处理。"""

        # 只有活跃且属于企业的产品才能新增版本；否则产品身份已不可用。
        if product.status != "active" or product.enterprise_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError("subscription_product_not_active")
        # 调用 _validate_version_shape 完成当前阶段的外部交互或状态处理。
        await self._validate_version_shape(payload)
        # 准备 version_no，作为当前流程的中间状态或输出数据。
        version_no = (
            int(
                await self._session.scalar(
                    select(
                        func.coalesce(
                            func.max(ProviderSubscriptionProductVersion.version_no),
                            0,
                        )
                    ).where(ProviderSubscriptionProductVersion.product_id == product.id)
                )
                or 0
            )
            + 1
        )
        # 草稿只记录原币采购金额、账期和来源，发布前不冻结商业条款。
        row = ProviderSubscriptionProductVersion(
            enterprise_id=int(product.enterprise_id),
            scope=product.scope,
            scope_key=product.scope_key,
            product_id=int(product.id),
            provider_id=int(product.provider_id),
            version_no=version_no,
            subscription_amount=decimal_value(
                payload["subscription_amount"],
                "subscription_amount",
                positive=True,
            ),
            payment_currency=str(payload["payment_currency"]).upper(),
            billing_interval=str(payload.get("billing_interval") or "monthly"),
            # 未提供账期倍数时按一个周期处理，具体范围已由形状校验保证。
            billing_interval_count=int(
                payload["billing_interval_count"] if payload.get("billing_interval_count") is not None else 1
            ),
            custom_billing_rrule=payload.get("custom_billing_rrule"),
            formula_version="subscription-product-v1",
            source_reference=payload.get("source_reference"),
            status="draft",
            checksum=None,
            created_by_user_id=user_id,
            published_by_user_id=None,
            published_at=None,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self._session.add(row)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self._session.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：发布不可变的原币采购条款，并按激活方式同步账号成本版本。
    async def publish_version(
        self,
        product: ProviderSubscriptionProduct,
        version: ProviderSubscriptionProductVersion,
        *,
        user_id: int,
        published_at: datetime,
        activation_mode: str,
        apply_to_all_accounts: bool,
    ) -> tuple[
        ProviderSubscriptionProductVersion,
        tuple[ProviderAccountCostVersion, ...],
    ]:
        """发布不可变的原币采购条款，并按激活方式同步账号成本版本。"""

        # 调用 _assert_product_version_scope 完成当前阶段的外部交互或状态处理。
        self._assert_product_version_scope(product, version)
        # 只有草稿可以发布；已发布或已退休版本不可重复冻结。
        if version.status != "draft":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError("subscription_product_version_not_draft")
        # 调用 _validate_version_shape 完成当前阶段的外部交互或状态处理。
        await self._validate_version_shape(
            self._version_shape_payload(version),
        )
        # 激活策略决定账户成本版本立即生效还是等待下一个周期边界。
        if activation_mode not in {"next_cycle", "immediate"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "subscription_activation_mode_invalid",
                status_code=400,
            )
        # 准备 conversion_checksum，作为当前流程的中间状态或输出数据。
        # Procurement amount and currency are frozen without deriving a per-request or per-credit price.
        payload = self._version_checksum_payload(version)
        # Published versions retain a deterministic audit identity for account cost copies.
        version.checksum = canonical_digest(payload)
        # 准备 version.status，作为当前流程的中间状态或输出数据。
        version.status = "published"
        # 准备 version.published_by_user_id，作为当前流程的中间状态或输出数据。
        version.published_by_user_id = user_id
        # 调用 _db 获取 version.published_at，供后续业务分支继续处理。
        version.published_at = _db(published_at)
        # 准备 version.version，作为当前流程的中间状态或输出数据。
        version.version = int(version.version or 1) + 1
        # 调用 _assert_published_version 完成当前阶段的外部交互或状态处理。
        self._assert_published_version(version)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self._session.flush()
        # 商业版本先持久化，账号激活时才能引用完整的已发布采购条款。
        bindings: list[ProviderAccountCostVersion] = []
        # 仅在调用方要求时锁定并遍历该产品下所有账户，逐个复制成本版本。
        if apply_to_all_accounts:
            # 调用 list 获取 accounts，供后续业务分支继续处理。
            accounts = list(
                (
                    await self._session.execute(
                        select(ProviderAccount)
                        .where(
                            ProviderAccount.enterprise_id == product.enterprise_id,
                            ProviderAccount.subscription_product_id == product.id,
                        )
                        .order_by(ProviderAccount.id)
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )
            # 账户按 id 顺序处理，减少批量发布时的锁顺序差异。
            for account in accounts:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                bindings.append(
                    await self.bind_account(
                        account,
                        product,
                        version,
                        user_id=user_id,
                        activation_mode=activation_mode,
                        at=published_at,
                        billing_timezone=None,
                        recognition_method=None,
                        recognition_proration_basis=None,
                    )
                )
        # 将 version、tuple、bindings 交还调用方，作为 publish_version 的处理结果
        return version, tuple(bindings)

    # 业务意图：将已发布商业条款复制为账户独立的成本版本。
    async def bind_account(
        self,
        account: ProviderAccount,
        product: ProviderSubscriptionProduct,
        version: ProviderSubscriptionProductVersion,
        *,
        user_id: int,
        activation_mode: str,
        at: datetime,
        billing_timezone: str | None,
        recognition_method: str | None,
        recognition_proration_basis: str | None,
    ) -> ProviderAccountCostVersion:
        """将已发布商业条款复制为账户独立的成本版本。"""

        # 账户绑定只允许已支持的激活策略，非法值在任何写入前结束。
        if activation_mode not in {"next_cycle", "immediate"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "subscription_activation_mode_invalid",
                status_code=400,
            )
        # 根据 account.enterprise_id is None or account.scope != 'enterprise' or account.scope_k… 选择对应业务分支。
        if (
            account.enterprise_id is None
            or account.scope != "enterprise"
            or account.scope_key != f"enterprise:{account.enterprise_id}"
            or product.enterprise_id != account.enterprise_id
            or product.provider_id != account.provider_id
            or product.provider_scope_key != account.provider_scope_key
        ):
            # 企业、范围、provider 和 provider scope 任一不一致都拒绝跨边界绑定。
            raise SubscriptionProductError("subscription_product_account_scope_mismatch")
        # 调用 _assert_product_version_scope 完成当前阶段的外部交互或状态处理。
        self._assert_product_version_scope(product, version)
        # 调用 _assert_published_version 完成当前阶段的外部交互或状态处理。
        self._assert_published_version(version)
        # 调用 _utc 获取 now，供后续业务分支继续处理。
        now = _utc(at)
        # 调用 _active_cost_version 获取 current，供后续业务分支继续处理。
        current = await self._active_cost_version(account, now)
        # 调用 _future_cost_versions 获取 future，供后续业务分支继续处理。
        future = await self._future_cost_versions(account, now)
        # 已存在未来成本版本时不能再次排队变更，避免两个计划同时生效。
        if future:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError("subscription_product_account_change_already_scheduled")
        # 准备 effective_from，作为当前流程的中间状态或输出数据。
        effective_from = now
        # next_cycle 且当前版本是订阅模式时延迟到现有周期边界；immediate 保持当前时间。
        if activation_mode == "next_cycle" and current is not None and current.cost_mode == "subscription":
            # 调用 _next_cycle_boundary 获取 effective_from，供后续业务分支继续处理。
            effective_from = await self._next_cycle_boundary(current, now)
        # 准备 timezone_name，作为当前流程的中间状态或输出数据。
        timezone_name = billing_timezone or (current.billing_timezone if current is not None else None) or "UTC"
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # ZoneInfo 只用于验证时区名称，非法名称不能生成可靠的账期边界。
            ZoneInfo(timezone_name)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ZoneInfoNotFoundError as exc:
            # 将时区库异常转换为稳定的 400 产品错误。
            raise SubscriptionProductError(
                "subscription_billing_timezone_invalid",
                status_code=400,
            ) from exc
        # 调用 create_cost_version_draft 获取 cost_version，供后续业务分支继续处理。
        cost_version = await create_cost_version_draft(
            self._session,
            account=account,
            enterprise_id=int(account.enterprise_id),
            payload={
                "subscription_product_version_id": int(version.id),
                "cost_mode": "subscription",
                "pricing_strategy": None,
                "settlement_currency": version.payment_currency,
                "effective_from": effective_from,
                "effective_to": None,
                "formula_version": "subscription-product-cost-v1",
                "minimum_charge": "0",
                "subscription_fee_amount": format(
                    Decimal(version.subscription_amount),
                    "f",
                ),
                "billing_interval": version.billing_interval,
                "billing_interval_count": int(version.billing_interval_count),
                "billing_cycle_anchor_at": effective_from,
                "billing_timezone": timezone_name,
                "custom_billing_rrule": version.custom_billing_rrule,
                "recognition_method": (
                    recognition_method
                    or (current.recognition_method if current is not None else None)
                    or "billing_cycle"
                ),
                "recognition_proration_basis": (
                    recognition_proration_basis
                    if recognition_proration_basis is not None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else (current.recognition_proration_basis if current is not None else None)
                ),
                "periodic_cost_breakdown": None,
            },
            created_by_user_id=user_id,
        )
        # 调用 publish_cost_version_draft 完成当前阶段的外部交互或状态处理。
        await publish_cost_version_draft(
            self._session,
            version=cost_version,
            account_id=int(account.id),
            approved_by_user_id=user_id,
            supersede_active=current is not None,
        )
        # 替换已有订阅版本时清理尚未开始的旧周期；非订阅旧版本不触碰周期投影。
        cycles = SubscriptionBillingSchedule.generate(
            anchor_at=effective_from,
            through=effective_from + timedelta(days=370 * int(version.billing_interval_count or 1)),
            timezone_name=timezone_name,
            billing_interval=version.billing_interval,
            interval_count=int(version.billing_interval_count or 1),
            custom_billing_rrule=version.custom_billing_rrule,
        )
        # 没有可生成的周期意味着无法确定生效边界，回滚本次绑定。
        if not cycles:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError("subscription_billing_boundary_unavailable")
        # 调用 materialize_subscription_cycle 完成当前阶段的外部交互或状态处理。
        await materialize_subscription_cycle(
            self._session,
            cost_version,
            cycles[0],
            late_arrival_grace=timedelta(seconds=settings.SUBSCRIPTION_LATE_ARRIVAL_GRACE_SECONDS),
        )
        # 调用 int 获取 account.subscription_product_id，供后续业务分支继续处理。
        account.subscription_product_id = int(product.id)
        # 绑定采购版本后刷新账号关系；请求扣额仍由原价及倍率规则决定。
        account.version = int(account.version or 1) + 1
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self._session.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cost_version

    # 业务意图：处理 方法 product 对应的领域操作、校验或转换。
    async def product(
        self,
        product_id: int,
        *,
        enterprise_id: int,
        lock: bool = False,
    ) -> ProviderSubscriptionProduct:
        """处理 方法 product 对应的领域操作、校验或转换。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(ProviderSubscriptionProduct).where(
            ProviderSubscriptionProduct.id == product_id,
            ProviderSubscriptionProduct.enterprise_id == enterprise_id,
        )
        # 调用方要求写操作保护时加行锁，否则仅执行范围过滤查询。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
        row = (await self._session.execute(statement)).scalar_one_or_none()
        # 未命中同一企业的产品时以 404 结束，不返回其他范围的同码产品。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "subscription_product_not_found",
                status_code=404,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：处理 方法 product_version 对应的领域操作、校验或转换。
    async def product_version(
        self,
        version_id: int,
        *,
        enterprise_id: int,
        lock: bool = False,
    ) -> ProviderSubscriptionProductVersion:
        """处理 方法 product_version 对应的领域操作、校验或转换。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(ProviderSubscriptionProductVersion).where(
            ProviderSubscriptionProductVersion.id == version_id,
            ProviderSubscriptionProductVersion.enterprise_id == enterprise_id,
        )
        # 发布/绑定流程需要锁定版本；只读查询保持普通 SELECT。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
        row = (await self._session.execute(statement)).scalar_one_or_none()
        # 版本不存在或不属于当前企业时以 404 结束。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "subscription_product_version_not_found",
                status_code=404,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：处理 方法 versions 对应的领域操作、校验或转换。
    async def versions(
        self,
        product_id: int,
    ) -> tuple[ProviderSubscriptionProductVersion, ...]:
        """处理 方法 versions 对应的领域操作、校验或转换。"""
        # 调用 scalars 获取 rows，供后续业务分支继续处理。
        rows = (
            await self._session.execute(
                select(ProviderSubscriptionProductVersion)
                .where(ProviderSubscriptionProductVersion.product_id == product_id)
                .order_by(ProviderSubscriptionProductVersion.version_no.desc())
            )
        ).scalars()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(rows.all())

    # 业务意图：解析账户选择产品时可用的最新已发布条款。
    async def latest_published_version(
        self,
        product_id: int,
        *,
        enterprise_id: int,
    ) -> ProviderSubscriptionProductVersion:
        """解析账户选择产品时可用的最新已发布条款。"""

        # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
        row = (
            await self._session.execute(
                select(ProviderSubscriptionProductVersion)
                .where(
                    ProviderSubscriptionProductVersion.product_id == product_id,
                    ProviderSubscriptionProductVersion.enterprise_id == enterprise_id,
                    ProviderSubscriptionProductVersion.status == "published",
                )
                .order_by(ProviderSubscriptionProductVersion.version_no.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        # 没有 published 版本时不能绑定草稿或已退休版本，返回冲突错误。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "subscription_product_published_version_missing",
                status_code=409,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：只解析当前企业自己的供应商配置。
    async def _enterprise_provider(
        self,
        enterprise_id: int,
        provider_id: int,
    ) -> Provider:
        """只解析当前企业自己的供应商配置。"""

        # 调用 scalar_one_or_none 获取 provider，供后续业务分支继续处理。
        provider = (
            await self._session.execute(
                select(Provider).where(
                    Provider.id == provider_id,
                    Provider.scope == "enterprise",
                    Provider.enterprise_id == enterprise_id,
                    Provider.scope_key == f"enterprise:{enterprise_id}",
                )
            )
        ).scalar_one_or_none()
        # 不接受跨企业供应商。
        if provider is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "subscription_product_provider_not_found",
                status_code=404,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return provider

    # 业务意图：将 ORM 条款投影为统一产品形状校验器所需的字典。
    @staticmethod
    def _version_shape_payload(
        version: ProviderSubscriptionProductVersion,
    ) -> dict[str, Any]:
        """将 ORM 条款投影为统一产品形状校验器所需的字典。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "subscription_amount": version.subscription_amount,
            "payment_currency": version.payment_currency,
            "billing_interval": version.billing_interval,
            "billing_interval_count": version.billing_interval_count,
            "custom_billing_rrule": version.custom_billing_rrule,
        }

    # 业务意图：校验 provider/product/version 的完整归属链。
    @staticmethod
    def _assert_product_version_scope(
        product: ProviderSubscriptionProduct,
        version: ProviderSubscriptionProductVersion,
    ) -> None:
        """校验 provider/product/version 的完整归属链。"""

        # 任一身份、范围、供应商或状态不一致都禁止跨产品发布或绑定。
        if (
            product.id is None
            or product.enterprise_id is None
            or product.scope != "enterprise"
            or product.scope_key != f"enterprise:{product.enterprise_id}"
            or product.provider_scope_key not in {"system", f"enterprise:{product.enterprise_id}"}
            or product.status != "active"
            or version.product_id != product.id
            or version.enterprise_id != product.enterprise_id
            or version.scope != product.scope
            or version.scope_key != product.scope_key
            or version.provider_id != product.provider_id
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError("subscription_product_version_scope_mismatch")

    # 业务意图：拒绝不完整或被篡改的已发布产品版本。
    @staticmethod
    def _assert_published_version(
        version: ProviderSubscriptionProductVersion,
    ) -> None:
        """拒绝不完整或被篡改的已发布产品版本。"""

        # 调用 any 获取 has_conversion，供后续业务分支继续处理。
        # A published commercial version must identify its publisher and carry valid money terms.
        if (
            version.status != "published"
            or not version.checksum
            or version.published_at is None
            or version.published_by_user_id is None
            or not isinstance(version.payment_currency, str)
            or re.fullmatch(r"[A-Z]{3}", version.payment_currency) is None
        ):
            # 终止 _assert_published_version 此条失败路径，将异常交给调用方决定后续处理
            raise SubscriptionProductError("subscription_product_published_version_invalid")
        # Positive finite amounts are required even when restoring a persisted version.
        try:
            # 调用 decimal_value 完成 _assert_published_version 此阶段的边界操作
            decimal_value(version.subscription_amount, "subscription_amount", positive=True)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (TypeError, ValueError) as exc:
            # 终止 _assert_published_version 此条失败路径，将异常交给调用方决定后续处理
            raise SubscriptionProductError("subscription_product_published_version_invalid") from exc

    # Calendar validation is shared by publishing and account-cycle materialization.
    @staticmethod
    async def _validate_version_shape(
        payload: dict[str, Any],
    ) -> None:
        """校验采购金额、币种和可实际生成的订阅周期。"""
        # 所有订阅共用采购金额、支付币种和账期校验，缺项不能发布。
        payment_currency = payload.get("payment_currency")
        # 支付币种必须是三位大写 ISO 风格代码，供汇率解析和账单保存使用。
        if (
            not isinstance(payment_currency, str)
            or re.fullmatch(
                r"[A-Z]{3}",
                payment_currency,
            )
            is None
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "subscription_product_currency_invalid",
                status_code=400,
            )
        # 调用 str 获取 billing_interval，供后续业务分支继续处理。
        billing_interval = str(payload.get("billing_interval") or "monthly")
        # 计费周期只能使用调度器支持的枚举值。
        if billing_interval not in {
            "daily",
            "weekly",
            "monthly",
            "quarterly",
            "yearly",
            "custom",
        }:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "subscription_product_billing_interval_invalid",
                status_code=400,
            )
        # 调用 get 获取 interval_count，供后续业务分支继续处理。
        interval_count = payload.get("billing_interval_count", 1)
        # 周期次数必须是正整数且不能把 bool 当成 int。
        if isinstance(interval_count, bool) or not isinstance(interval_count, int) or interval_count <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "subscription_product_billing_interval_count_invalid",
                status_code=400,
            )
        # 调用 get 获取 custom_billing_rrule，供后续业务分支继续处理。
        custom_billing_rrule = payload.get("custom_billing_rrule")
        # custom 周期必须提供 RRULE，否则调度器无法生成边界。
        if billing_interval == "custom" and not custom_billing_rrule:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "custom_billing_rrule_invalid",
                status_code=400,
            )
        # 非 custom 周期禁止携带 RRULE，避免出现两套冲突的周期定义。
        if billing_interval != "custom" and custom_billing_rrule is not None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "custom_billing_rrule_invalid",
                status_code=400,
            )
        # 调用 datetime 获取 anchor，供后续业务分支继续处理。
        anchor = datetime(2024, 1, 1, tzinfo=UTC)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 用固定锚点试跑调度器，提前验证周期/RRULE 能够生成合法序列。
            SubscriptionBillingSchedule.generate(
                anchor_at=anchor,
                through=anchor + timedelta(days=800),
                timezone_name="UTC",
                billing_interval=billing_interval,
                interval_count=interval_count,
                custom_billing_rrule=custom_billing_rrule,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (CostingError, TypeError, ValueError) as exc:
            # 调度器无法解析周期时转为稳定的 400 产品配置错误。
            raise SubscriptionProductError(
                "subscription_product_schedule_invalid",
                status_code=400,
            ) from exc
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 金额必须可解析且为正，后续发布时才能计算 QUOTA-EQ 单位价格。
            amount = payload.get("subscription_amount")
            # 用 amount 守住此处前置约束，不满足合法路径时立即拒绝继续
            if amount is None:
                # 终止 _validate_version_shape 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("subscription_amount is required")
            # 调用 decimal_value 完成 _validate_version_shape 此阶段的边界操作
            decimal_value(
                amount,
                "subscription_amount",
                positive=True,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (TypeError, ValueError) as exc:
            # 金额类型/范围错误在形状校验阶段结束。
            raise SubscriptionProductError(
                "subscription_product_amount_invalid",
                status_code=400,
            ) from exc

    # 商业版本摘要只包含采购条款，不再关联任何原生额度定价参数。
    @staticmethod
    def _version_checksum_payload(
        version: ProviderSubscriptionProductVersion,
    ) -> dict[str, Any]:
        """构造发布 checksum 使用的规范化版本字段载荷。"""
        # 所有数值按固定十进制文本序列化，确保相同商业版本得到稳定摘要。
        return {
            "product_id": int(version.product_id),
            "version_no": int(version.version_no),
            "subscription_amount": format(Decimal(version.subscription_amount), "f"),
            "payment_currency": version.payment_currency,
            "billing_interval": version.billing_interval,
            "billing_interval_count": int(version.billing_interval_count),
            "custom_billing_rrule": version.custom_billing_rrule,
            "formula_version": version.formula_version,
        }

    # 业务意图：锁定并返回给定时刻生效的账户成本版本。
    async def _active_cost_version(
        self,
        account: ProviderAccount,
        at: datetime,
    ) -> ProviderAccountCostVersion | None:
        """锁定并返回给定时刻生效的账户成本版本。"""
        # effective_to 为空表示持续生效，否则要求查询时刻落在开闭区间内。
        return (
            (
                await self._session.execute(
                    select(ProviderAccountCostVersion)
                    .where(
                        ProviderAccountCostVersion.provider_account_id == account.id,
                        ProviderAccountCostVersion.status == "active",
                        ProviderAccountCostVersion.effective_from <= _db(at),
                        or_(
                            ProviderAccountCostVersion.effective_to.is_(None),
                            ProviderAccountCostVersion.effective_to > _db(at),
                        ),
                    )
                    .order_by(ProviderAccountCostVersion.version_no.desc())
                    .with_for_update()
                )
            )
            .scalars()
            .first()
        )

    # 业务意图：锁定并返回给定时刻之后已排队的账户成本版本。
    async def _future_cost_versions(
        self,
        account: ProviderAccount,
        at: datetime,
    ) -> tuple[ProviderAccountCostVersion, ...]:
        """锁定并返回给定时刻之后已排队的账户成本版本。"""
        # 未来版本用于阻止再次排队冲突变更，按数据库查询结果完整返回。
        rows = (
            await self._session.execute(
                select(ProviderAccountCostVersion)
                .where(
                    ProviderAccountCostVersion.provider_account_id == account.id,
                    ProviderAccountCostVersion.status == "active",
                    ProviderAccountCostVersion.effective_from > _db(at),
                )
                .with_for_update()
            )
        ).scalars()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(rows.all())

    # 业务意图：删除被新版本取代且尚未开始消费的 worker 周期投影。
    async def _next_cycle_boundary(
        self,
        current: ProviderAccountCostVersion,
        at: datetime,
    ) -> datetime:
        """解析当前订阅版本在给定时刻之后的下一个周期边界。"""
        # 优先复用数据库中已物化且晚于当前时刻的周期末端。
        cycle_end = await self._session.scalar(
            select(SubscriptionBillingCycle.period_end)
            .where(
                SubscriptionBillingCycle.cost_version_id == current.id,
                SubscriptionBillingCycle.period_end > _db(at),
            )
            .order_by(SubscriptionBillingCycle.period_end)
            .limit(1)
        )
        # 已有周期边界是最可靠的切换时间，直接返回其 UTC 时间。
        if cycle_end is not None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _utc(cycle_end)
        # 没有现成周期时必须具备锚点、时区和周期类型，缺一无法重新生成边界。
        if (
            current.billing_cycle_anchor_at is None
            or current.billing_timezone is None
            or current.billing_interval is None
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError("subscription_billing_boundary_unavailable")
        # 调用 _utc 获取 anchor，供后续业务分支继续处理。
        anchor = _utc(current.billing_cycle_anchor_at)
        # 准备 horizon，作为当前流程的中间状态或输出数据。
        horizon = at + timedelta(days=370 * int(current.billing_interval_count or 1))
        # 调用 generate 获取 cycles，供后续业务分支继续处理。
        cycles = SubscriptionBillingSchedule.generate(
            anchor_at=anchor,
            through=horizon,
            timezone_name=current.billing_timezone,
            billing_interval=current.billing_interval,
            interval_count=int(current.billing_interval_count or 1),
            custom_billing_rrule=current.custom_billing_rrule,
        )
        # 在账户配置的 horizon 内查找包含 at 的周期，返回其结束时间。
        for cycle in cycles:
            # 只接受 at 落在 [period_start, period_end) 的周期，避免选到相邻周期。
            if cycle.period_start <= at < cycle.period_end:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return cycle.period_end
        # 若当前时刻早于锚点，可把锚点作为下一次生效边界。
        if at < anchor:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return anchor
        # 既没有持久化边界、也没有可覆盖当前时刻的生成周期时结束并报告配置错误。
        raise SubscriptionProductError("subscription_billing_boundary_unavailable")


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["SubscriptionProductError", "SubscriptionProductService"]
