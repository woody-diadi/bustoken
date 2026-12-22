"""Publication and snapshot services for provider-native governance pricing."""

# 模块说明：实现 pricing_service 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 pricing_service 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 pricing_service 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any, overload 依赖，使 pricing_service 使用标准接口完成其职责
from typing import Any, overload

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import (
    GovernancePricingMode,
    GovernancePricingRuleSnapshot,
    NativeUnitKind,
    PricingRuleScope,
    RoundingScope,
)

# 复用共享边界 app.domains.accounting.pricing_models，避免在本模块复制其规则
from app.domains.accounting.pricing_models import (
    QuotaEqPricingRuleVersion,
)

# 复用共享边界 app.domains.accounting.pricing_resolver，避免在本模块复制其规则
from app.domains.accounting.pricing_resolver import effective_intervals_overlap

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount


# 业务意图：Stable administration error with optional structured details.
class PricingRuleAdminError(RuntimeError):
    """Stable administration error with optional structured details."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, code: str, *, details: dict[str, Any] | None = None) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 调用 dict 获取 self.details，供后续业务分支继续处理。
        self.details = dict(details or {})
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(code)


# 业务意图：Restore database naive UTC timestamps as aware UTC values.
@overload
def _aware_utc(value: datetime) -> datetime: ...


# 缺失截止时间保持 None，不影响非空开始时间的类型。
@overload
def _aware_utc(value: None) -> None: ...


def _aware_utc(value: datetime | None) -> datetime | None:
    """Restore database naive UTC timestamps as aware UTC values."""
    # nullable 时间保持 None；其余值统一为 aware UTC 供快照/区间校验。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def pricing_rule_snapshot(
    row: QuotaEqPricingRuleVersion,
    *,
    checksum: str,
) -> GovernancePricingRuleSnapshot:
    """Build one frozen domain contract from an ORM aggregate."""
    # 调用 _aware_utc 获取 effective_from，供后续业务分支继续处理。
    effective_from = _aware_utc(row.effective_from)
    # 发布规则没有 effective_from 时无法参与时间解析或审计重放。
    if effective_from is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise PricingRuleAdminError("pricing_rule_effective_from_missing")
    # 将 GovernancePricingRuleSnapshot、row.native_unit_code、ro… 交还调用方，作为 pricing_rule_snapshot 的处理结果
    return GovernancePricingRuleSnapshot(
        id=int(row.id),
        enterprise_id=int(row.enterprise_id),
        provider_id=int(row.provider_id),
        provider_account_id=(int(row.provider_account_id) if row.provider_account_id else None),
        scope_type=PricingRuleScope(row.scope_type),
        version_no=int(row.version_no),
        pricing_mode=GovernancePricingMode(row.pricing_mode),
        native_unit_kind=NativeUnitKind(row.native_unit_kind),
        native_unit_code=row.native_unit_code,
        native_to_quota_eq_rate=Decimal(row.native_to_quota_eq_rate),
        upstream_billing_multiplier=(
            Decimal(row.upstream_billing_multiplier) if row.upstream_billing_multiplier is not None else None
        ),
        minimum_native_charge=Decimal(row.minimum_native_charge),
        native_scale=int(row.native_scale),
        quota_eq_scale=int(row.quota_eq_scale),
        rounding_mode=row.rounding_mode,
        rounding_scope=RoundingScope(row.rounding_scope),
        absolute_tolerance=Decimal(row.absolute_tolerance),
        formula_version=row.formula_version,
        effective_from=effective_from,
        effective_to=_aware_utc(row.effective_to),
        checksum=checksum,
        # The shared header contains supplier multipliers and calendars; catalog prices are bound at admission.
        tier_pricing=dict(row.tier_pricing or {}),
        payg_schedule=dict(row.payg_schedule or {}),
    )


# 业务意图：冻结倍率、日历及订阅条款；模型原价单独记录在准入目录快照中。
def calculated_rule_checksum(
    row: QuotaEqPricingRuleVersion,
) -> str:
    """Calculate a checksum over the immutable multiplier and calendar."""
    # 摘要计算排除摘要自身，以临时固定值构造相同的发布内容契约。
    provisional = pricing_rule_snapshot(row, checksum="0" * 64)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return provisional.calculated_checksum()


# 业务意图：Own draft aggregate loading, publication validation, and immutable publication.
class GovernancePricingAdminService:
    """Own draft aggregate loading, publication validation, and immutable publication."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, session: AsyncSession) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session

    async def create_draft(
        self,
        *,
        enterprise_id: int,
        payload: dict[str, Any],
        user_id: int,
    ) -> QuotaEqPricingRuleVersion:
        """Create one validated rule version for every editor, without committing."""

        # 复用共享边界 app.domains.accounting.pricing_lock，避免在本模块复制其规则
        from app.domains.accounting.pricing_lock import lock_pricing_configuration

        # 复用共享边界 app.domains.accounting.pricing_schemas，避免在本模块复制其规则
        from app.domains.accounting.pricing_schemas import PricingRuleCreate

        # 恢复 parsed 的结构化输入，后续逻辑只处理解析后的数据形状
        parsed = PricingRuleCreate.model_validate({**payload, "enterprise_id": enterprise_id})
        # 生成 values 的传输或持久化表示，保持边界上的数据形状明确
        values = parsed.model_dump(mode="json")
        # 生成 values['tier_pricing'] 的传输或持久化表示，保持边界上的数据形状明确
        values["tier_pricing"] = parsed.tier_pricing.model_dump(mode="json", exclude_none=True, exclude_defaults=True)
        # 通过 values.pop 维护 create_draft 的阶段集合，使后续成员处理基于最新状态
        values.pop("enterprise_id")
        # 保存 account_id 的阶段状态，供 create_draft 后续判断与输出复用
        account_id = values["provider_account_id"]
        # 保存 scope 的阶段状态，供 create_draft 后续判断与输出复用
        scope = values["scope_type"]
        # 用 scope、account_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (scope == "provider_default" and account_id is not None) or (
            scope == "account_contract" and account_id is None
        ):
            # 终止 create_draft 此条失败路径，将异常交给调用方决定后续处理
            raise PricingRuleAdminError("pricing_rule_scope_shape_invalid")
        # 依据 account_id、parsed.payg_schedule.models 区分处理路径，保证 create_draft 只执行适用分支
        if account_id is not None and not parsed.payg_schedule.models:
            # 为 create_draft 固定 values['payg_schedule'] 的成员与顺序，后续处理以此集合为边界
            values["payg_schedule"] = {}
        # 异步调用完成后保留 at，供 create_draft 后续步骤使用
        at = await lock_pricing_configuration(self._session, enterprise_id, intent="draft")
        # 异步调用完成后保留 provider，供 create_draft 后续步骤使用
        provider = await self._session.get(Provider, values["provider_id"])
        # 用 provider、provider.enterprise_id、enterprise_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if provider is None or provider.enterprise_id not in {None, enterprise_id}:
            # 终止 create_draft 此条失败路径，将异常交给调用方决定后续处理
            raise PricingRuleAdminError("pricing_rule_provider_scope_mismatch")
        # 依据 account_id 区分处理路径，保证 create_draft 只执行适用分支
        if account_id is not None:
            # 异步调用完成后保留 account，供 create_draft 后续步骤使用
            account = await self._session.get(ProviderAccount, account_id)
            # 用 account、account.enterprise_id、enterprise_id、account.provider_id、… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if account is None or account.enterprise_id != enterprise_id or account.provider_id != provider.id:
                # 终止 create_draft 此条失败路径，将异常交给调用方决定后续处理
                raise PricingRuleAdminError("pricing_rule_account_scope_mismatch")
        # 为 create_draft 固定 scope_filters 的成员与顺序，后续处理以此集合为边界
        scope_filters = (
            QuotaEqPricingRuleVersion.enterprise_id == enterprise_id,
            QuotaEqPricingRuleVersion.provider_id == provider.id,
            QuotaEqPricingRuleVersion.scope_type == scope,
            QuotaEqPricingRuleVersion.provider_account_id == account_id,
        )
        # 保存 version 的阶段状态，供 create_draft 后续判断与输出复用
        version = 1 + int(
            await self._session.scalar(
                select(QuotaEqPricingRuleVersion.version_no)
                .where(*scope_filters)
                .order_by(QuotaEqPricingRuleVersion.version_no.desc())
                .limit(1)
                .with_for_update()
            )
            or 0
        )
        # 经 QuotaEqPricingRuleVersion 取得 row，供 create_draft 后续步骤使用
        row = QuotaEqPricingRuleVersion(
            **values,
            enterprise_id=enterprise_id,
            version_no=version,
            status="draft",
            native_unit_kind="currency",
            native_unit_code="CATALOG",
            native_to_quota_eq_rate=Decimal("1"),
            minimum_native_charge=Decimal("0"),
            formula_version="payg-catalog-v1",
            effective_from=at.replace(tzinfo=None),
            created_by_user_id=user_id,
        )
        # 通过 self._session.add 维护 create_draft 的阶段集合，使后续成员处理基于最新状态
        self._session.add(row)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await self._session.flush()
        # 将 row 交还调用方，作为 create_draft 的处理结果
        return row

    # 业务意图：处理 方法 rule_for_enterprise 对应的领域操作、校验或转换。
    async def rule_for_enterprise(
        self,
        rule_id: int,
        *,
        enterprise_id: int,
        lock: bool = False,
    ) -> QuotaEqPricingRuleVersion:
        """处理 方法 rule_for_enterprise 对应的领域操作、校验或转换。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaEqPricingRuleVersion).where(
            QuotaEqPricingRuleVersion.id == rule_id,
            QuotaEqPricingRuleVersion.enterprise_id == enterprise_id,
        )
        # 发布/编辑事务需要行锁；仅读取模拟时可关闭锁降低争用。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
        row = (await self._session.execute(statement)).scalar_one_or_none()
        # 企业隔离查询不到行时不向调用方暴露跨租户存在性。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise PricingRuleAdminError("pricing_rule_not_found")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    async def snapshot(self, row: QuotaEqPricingRuleVersion) -> GovernancePricingRuleSnapshot:
        """Build a published or provisional-draft snapshot for simulation."""
        # 已发布行使用存储 checksum，草稿则计算临时 checksum 供模拟展示。
        checksum = row.checksum or calculated_rule_checksum(row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return pricing_rule_snapshot(row, checksum=checksum)

    # 业务意图：Validate the complete draft aggregate, then freeze it atomically.
    async def publish(
        self,
        row: QuotaEqPricingRuleVersion,
        *,
        publisher_user_id: int,
        published_at: datetime,
        locked_at: datetime | None = None,
    ) -> QuotaEqPricingRuleVersion:
        """Validate the complete draft aggregate, then freeze it atomically."""
        # 只有 draft 能转换为 published，避免修改既有发布版本。
        if row.status != "draft":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise PricingRuleAdminError("pricing_rule_not_draft")
        # 调用 _validate_account_scope 完成当前阶段的外部交互或状态处理。
        await self._validate_account_scope(row)
        # 普通用量价格以服务器发布时点切换，准入后的请求继续使用冻结版本。
        if row.pricing_mode == "payg":

            # 发布与准入共用租户价格锁，保证原价、倍率和日历来自同一版本视图。
            from app.domains.accounting.payg_schedule import PaygSchedule

            # 复用共享边界 app.domains.accounting.pricing_lock，避免在本模块复制其规则
            from app.domains.accounting.pricing_lock import lock_pricing_configuration

            # Hold the shared publication/admission gate until the caller commits.
            # Coordinated publication reuses the gate and timestamp instead of taking a second cutover time.
            published_at = (
                locked_at
                if locked_at is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else await lock_pricing_configuration(self._session, row.enterprise_id, publish=True)
            )
            # 在相同租户、供应商和账号作用域内锁定当前版本，后续原子退役。
            previous = (
                (
                    await self._session.execute(
                        select(QuotaEqPricingRuleVersion)
                        .where(
                            QuotaEqPricingRuleVersion.enterprise_id == row.enterprise_id,
                            QuotaEqPricingRuleVersion.provider_id == row.provider_id,
                            QuotaEqPricingRuleVersion.provider_account_id.is_(None)
                            if row.provider_account_id is None
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else QuotaEqPricingRuleVersion.provider_account_id == row.provider_account_id,
                            QuotaEqPricingRuleVersion.scope_type == row.scope_type,
                            QuotaEqPricingRuleVersion.pricing_mode == "payg",
                            QuotaEqPricingRuleVersion.status == "published",
                        )
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )
            # 同作用域多重发布属于配置损坏，不能任选其一作为豁免校验基准。
            if len(previous) > 1:
                # 终止 publish 此条失败路径，将异常交给调用方决定后续处理
                raise PricingRuleAdminError("pricing_rule_ambiguous")
            # 账号合同只覆盖 M，不得自带日历绕过供应商统一峰谷设置。
            schedule = PaygSchedule.model_validate(row.payg_schedule or {})
            # 用 schedule.models、row.provider_account_id 守住此处前置约束，不满足合法路径时立即拒绝继续
            if row.provider_account_id is not None and schedule.models:
                # 终止 publish 此条失败路径，将异常交给调用方决定后续处理
                raise PricingRuleAdminError("payg_account_schedule_forbidden")

            # 复用共享边界 app.domains.accounting.tier_pricing，避免在本模块复制其规则
            from app.domains.accounting.tier_pricing import TierPricing

            # 恢复 tier_config 的结构化输入，后续逻辑只处理解析后的数据形状
            tier_config = TierPricing.model_validate(row.tier_pricing or {})
            # 用 row.provider_account_id、tier_config.model_dump 守住此处前置约束，不满足合法路径时立即拒绝继续
            if row.provider_account_id is not None and tier_config.model_dump(exclude_none=True, exclude_defaults=True):
                # 终止 publish 此条失败路径，将异常交给调用方决定后续处理
                raise PricingRuleAdminError("payg_account_tier_pricing_forbidden")
            # 依据 tier_config.models 区分处理路径，保证 publish 只执行适用分支
            if tier_config.models:

                # 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
                from app.domains.accounting.rate_models import ModelCollection

                # 按此处筛选与映射规则准备 model_ids，限定后续处理的数据范围
                model_ids = {int(key) for key in tier_config.models}
                # 经 set 取得 active_ids，供 publish 后续步骤使用
                active_ids = set(
                    (
                        await self._session.execute(
                            select(ModelCollection.id).where(
                                ModelCollection.id.in_(model_ids),
                                ModelCollection.enterprise_id == row.enterprise_id,
                                ModelCollection.status == "active",
                            )
                        )
                    ).scalars()
                )
                # 用 active_ids、model_ids 守住此处前置约束，不满足合法路径时立即拒绝继续
                if active_ids != model_ids:
                    # 终止 publish 此条失败路径，将异常交给调用方决定后续处理
                    raise PricingRuleAdminError("pricing_rule_model_unknown")
            # 发布前确认模型存在且倍率维度完整，缺少维度不能留到请求阶段才发现。
            await self._validate_payg_schedule(schedule, row.enterprise_id)
            # Convert calendar validation to a stable, translated management error.
            try:
                # 调用 schedule.validate_publication 完成 publish 此阶段的边界操作
                schedule.validate_publication(
                    published_at, PaygSchedule.model_validate(previous[0].payg_schedule or {}) if previous else None
                )
            # 捕获此处列出的异常，按该分支的规则处理失败
            except ValueError as exc:
                # 终止 publish 此条失败路径，将异常交给调用方决定后续处理
                raise PricingRuleAdminError("payg_schedule_publication_invalid") from exc
            # 新旧版本共用锁内服务器时点并同事务切换，已准入请求依靠原快照结算。
            row.effective_from = published_at.replace(tzinfo=None)
            # 保存 row.effective_to 的阶段状态，供 publish 后续判断与输出复用
            row.effective_to = None
            # 逐轮处理 previous，使 publish 按声明的范围推进
            for old in previous:
                # 保存 old.status 的阶段状态，供 publish 后续判断与输出复用
                old.status = "retired"
                # 保存 old.effective_to 的阶段状态，供 publish 后续判断与输出复用
                old.effective_to = row.effective_from
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # Explicit exemptions retain their approved effective interval.
            await self._validate_effective_interval(row)
        # 所有模式都冻结最终内容摘要；提前构造 DTO 再校验一次发布契约。
        checksum = calculated_rule_checksum(row)
        # 调用 pricing_rule_snapshot 完成当前阶段的外部交互或状态处理。
        pricing_rule_snapshot(row, checksum=checksum)
        # 准备 row.status，作为当前流程的中间状态或输出数据。
        row.status = "published"
        # 准备 row.checksum，作为当前流程的中间状态或输出数据。
        row.checksum = checksum
        # 准备 row.published_by_user_id，作为当前流程的中间状态或输出数据。
        row.published_by_user_id = publisher_user_id
        # 准备 normalized，作为当前流程的中间状态或输出数据。
        normalized = published_at.astimezone(UTC) if published_at.tzinfo else published_at
        # 调用 replace 获取 row.published_at，供后续业务分支继续处理。
        row.published_at = normalized.replace(tzinfo=None)
        # 准备 row.version，作为当前流程的中间状态或输出数据。
        row.version += 1
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    async def _validate_payg_schedule(self, schedule: Any, enterprise_id: int) -> None:
        """Reject unknown model tiers and incomplete factor vectors before publication."""
        # 从类型契约取得完整维度集合，避免这里维护另一份容易漏项的常量。

        # 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
        from app.domains.accounting.rate_models import ModelCollection

        # Optional calendars use the built-in non-overlapping dimension contract.
        for model in schedule.models:
            # 依据 model.collection_id 区分处理路径，保证 _validate_payg_schedule 只执行适用分支
            if model.collection_id is not None:
                # 异步调用完成后保留 found，供 _validate_payg_schedule 后续步骤使用
                found = await self._session.scalar(
                    select(ModelCollection.id).where(
                        ModelCollection.id == model.collection_id,
                        ModelCollection.enterprise_id == enterprise_id,
                        ModelCollection.status == "active",
                    )
                )
                # 用 found 守住此处前置约束，不满足合法路径时立即拒绝继续
                if found is None:
                    # 终止 _validate_payg_schedule 此条失败路径，将异常交给调用方决定后续处理
                    raise PricingRuleAdminError("pricing_rule_model_unknown")
            # Dimensions without an explicit optional factor retain the neutral multiplier 1.

    # 业务意图：校验 方法 _validate_account_scope 使用的输入或领域约束，并在不满足时报告错误。
    async def _validate_account_scope(self, row: QuotaEqPricingRuleVersion) -> None:
        """校验 方法 _validate_account_scope 使用的输入或领域约束，并在不满足时报告错误。"""
        # 准备 scope_shape_valid，作为当前流程的中间状态或输出数据。
        # The selected account may override its supplier but cannot cross tenant boundaries.
        scope_shape_valid = (
            row.scope_type == PricingRuleScope.PROVIDER_DEFAULT.value and row.provider_account_id is None
        ) or (row.scope_type == PricingRuleScope.ACCOUNT_CONTRACT.value and row.provider_account_id is not None)
        # 用 scope_shape_valid 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not scope_shape_valid:
            # 终止 _validate_account_scope 此条失败路径，将异常交给调用方决定后续处理
            raise PricingRuleAdminError("pricing_rule_scope_shape_invalid")
        # Supplier defaults have no account-specific approval to inspect.
        if row.provider_account_id is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 调用 scalar_one_or_none 获取 account，供后续业务分支继续处理。
        account = (
            await self._session.execute(
                select(ProviderAccount).where(
                    ProviderAccount.id == row.provider_account_id,
                    ProviderAccount.enterprise_id == row.enterprise_id,
                    ProviderAccount.provider_id == row.provider_id,
                )
            )
        ).scalar_one_or_none()
        # 根据 account is None 选择对应业务分支。
        if account is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise PricingRuleAdminError("pricing_rule_account_scope_mismatch")
        # 根据 account.governance_mode != row.pricing_mode 选择对应业务分支。
        if account.governance_mode != row.pricing_mode:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise PricingRuleAdminError("pricing_rule_account_governance_mode_mismatch")
        # EXEMPT 账户规则必须附带完整人工审批证据。
        if row.pricing_mode == GovernancePricingMode.EXEMPT.value and (
            account.governance_exemption_reason is None
            or account.governance_exemption_approved_by_user_id is None
            or account.governance_exemption_approved_at is None
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise PricingRuleAdminError("pricing_rule_exemption_approval_required")

    async def _validate_effective_interval(self, row: QuotaEqPricingRuleVersion) -> None:
        # 查询同企业/provider/scope 的已发布版本，比较有效区间是否冲突。
        """校验 方法 _validate_effective_interval 使用的输入或领域约束，并在不满足时报告错误。"""
        # 准备 provider_account_clause，作为当前流程的中间状态或输出数据。
        provider_account_clause = (
            QuotaEqPricingRuleVersion.provider_account_id.is_(None)
            if row.provider_account_id is None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else QuotaEqPricingRuleVersion.provider_account_id == row.provider_account_id
        )
        # 调用 list 获取 others，供后续业务分支继续处理。
        others = list(
            (
                await self._session.execute(
                    select(QuotaEqPricingRuleVersion).where(
                        QuotaEqPricingRuleVersion.id != row.id,
                        QuotaEqPricingRuleVersion.enterprise_id == row.enterprise_id,
                        QuotaEqPricingRuleVersion.provider_id == row.provider_id,
                        QuotaEqPricingRuleVersion.scope_type == row.scope_type,
                        provider_account_clause,
                        QuotaEqPricingRuleVersion.status == "published",
                        or_(
                            QuotaEqPricingRuleVersion.effective_to.is_(None),
                            QuotaEqPricingRuleVersion.effective_to > row.effective_from,
                        ),
                    )
                )
            )
            .scalars()
            .all()
        )
        # 用 any、effective_intervals_overlap、item、others、_aware_utc 守住此处前置约束，不满足合法路径时立即拒绝继续
        if any(
            effective_intervals_overlap(
                _aware_utc(row.effective_from),
                _aware_utc(row.effective_to),
                _aware_utc(item.effective_from),
                _aware_utc(item.effective_to),
            )
            for item in others
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise PricingRuleAdminError("pricing_rule_effective_interval_overlap")


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "GovernancePricingAdminService",
    "PricingRuleAdminError",
    "calculated_rule_checksum",
    "pricing_rule_snapshot",
]
