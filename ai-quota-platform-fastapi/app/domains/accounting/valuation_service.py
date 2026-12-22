"""Database-backed QUOTA-EQ valuation configuration and resolution."""

# 模块说明：实现 valuation_service 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass 依赖，使 valuation_service 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 datetime 依赖，使 valuation_service 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 valuation_service 使用标准接口完成其职责
from decimal import Decimal

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import canonical_digest, decimal_value

# 复用共享边界 app.domains.accounting.valuation_models，避免在本模块复制其规则
from app.domains.accounting.valuation_models import (
    QuotaEqConversionRateVersion,
    QuotaEqValuationPolicy,
)

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime as _db_time


# 业务意图：Stable configuration error exposed by administration boundaries.
class ValuationConfigurationError(RuntimeError):
    """Stable configuration error exposed by administration boundaries."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, code: str, *, status_code: int = 409) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(code)


# 业务意图：One conversion value and its immutable database provenance.
@dataclass(frozen=True, slots=True)
class ConversionRateResolution:
    """One conversion value and its immutable database provenance."""

    # 准备 source_currency，作为当前流程的中间状态或输出数据。
    source_currency: str
    # 准备 quota_eq_currency，作为当前流程的中间状态或输出数据。
    quota_eq_currency: str
    # 准备 rate，作为当前流程的中间状态或输出数据。
    rate: Decimal
    # 准备 version_id，作为当前流程的中间状态或输出数据。
    version_id: int | None
    # 准备 version_no，作为当前流程的中间状态或输出数据。
    version_no: int | None
    # 准备 checksum，作为当前流程的中间状态或输出数据。
    checksum: str | None


# 业务意图：Read and mutate the singleton policy and immutable conversion versions.
class QuotaEqValuationService:
    """Read and mutate the singleton policy and immutable conversion versions."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, session: AsyncSession) -> None:
        # 服务只绑定当前事务 session，不在进程内缓存策略或汇率版本。
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session

    # 业务意图：Read the singleton policy from the database on every call.
    async def policy(self, *, lock: bool = False, current: bool = False) -> QuotaEqValuationPolicy:
        """Read the singleton policy from the database on every call."""

        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaEqValuationPolicy).where(QuotaEqValuationPolicy.id == 1)
        # 发布或更新流程可请求行锁，普通读取保持非锁定查询。
        if lock:
            # 经 statement.with_for_update 取得 statement，供 policy 后续步骤使用
            statement = statement.with_for_update()
        # 依据 current 区分处理路径，保证 policy 只执行适用分支
        elif current:
            # PAYG current reads share the publication gate; subscription readers retain their original query.
            statement = statement.with_for_update(read=True)
        # 锁内当前读同时刷新会话已缓存的策略对象，避免 ORM 身份映射保留旧币种。
        if current:
            # 经 statement.execution_options 取得 statement，供 policy 后续步骤使用
            statement = statement.execution_options(populate_existing=True)
        # 调用 scalar_one_or_none 获取 policy，供后续业务分支继续处理。
        policy = (await self._session.execute(statement)).scalar_one_or_none()
        # 缺失 singleton 表示部署尚未完成初始化，不能静默使用硬编码币种。
        if policy is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValuationConfigurationError(
                "quota_eq_valuation_policy_missing",
                status_code=503,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return policy

    # 业务意图：Create the singleton before valuation-dependent data is published.
    async def initialize_policy(
        self,
        *,
        quota_eq_currency: str,
        user_id: int,
    ) -> QuotaEqValuationPolicy:
        """Create the singleton before valuation-dependent data is published."""

        # 调用 _currency 获取 currency，供后续业务分支继续处理。
        currency = self._currency(quota_eq_currency)
        # 调用 get 获取 existing，供后续业务分支继续处理。
        existing = await self._session.get(QuotaEqValuationPolicy, 1)
        # 已初始化时只有同币种重复初始化可幂等返回，变更必须走 update_policy。
        if existing is not None:
            # 不同币种意味着初始化顺序冲突，拒绝覆盖现有部署配置。
            if existing.quota_eq_currency != currency:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValuationConfigurationError("quota_eq_valuation_policy_already_initialized")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return existing
        # 调用 QuotaEqValuationPolicy 获取 policy，供后续业务分支继续处理。
        policy = QuotaEqValuationPolicy(
            id=1,
            quota_eq_currency=currency,
            updated_by_user_id=user_id,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self._session.add(policy)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self._session.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return policy

    # 业务意图：Change the base only while no published valuation artifact has locked it.
    async def update_policy(
        self,
        *,
        quota_eq_currency: str,
        user_id: int,
    ) -> QuotaEqValuationPolicy:
        """Change the base only while no published valuation artifact has locked it."""

        # 调用 policy 获取 policy，供后续业务分支继续处理。
        policy = await self.policy(lock=True, current=True)
        # 调用 _currency 获取 currency，供后续业务分支继续处理。
        currency = self._currency(quota_eq_currency)
        # 已锁定策略不能切换基准币种，但同币种更新仍可记录审计版本。
        if policy.locked_at is not None and policy.quota_eq_currency != currency:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValuationConfigurationError("quota_eq_valuation_policy_locked")
        # 只有实际变更币种时才需要确认没有已发布的依赖汇率。
        if policy.quota_eq_currency != currency:
            # The policy X lock serializes rate publication. Use a current read:
            # an authentication read may already have opened an older RR snapshot.
            published_id = await self._session.scalar(
                select(QuotaEqConversionRateVersion.id)
                .where(QuotaEqConversionRateVersion.status == "published")
                .limit(1)
                .with_for_update(read=True)
            )
            # 用 published_id 守住此处前置约束，不满足合法路径时立即拒绝继续
            if published_id is not None:
                # 已有发布版本会引用旧基准，切换后历史证据将无法复现。
                raise ValuationConfigurationError("quota_eq_valuation_policy_has_rates")
            # 准备 policy.quota_eq_currency，作为当前流程的中间状态或输出数据。
            policy.quota_eq_currency = currency
        # 准备 policy.updated_by_user_id，作为当前流程的中间状态或输出数据。
        policy.updated_by_user_id = user_id
        # 准备 policy.version，作为当前流程的中间状态或输出数据。
        policy.version = int(policy.version or 1) + 1
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self._session.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return policy

    # 业务意图：Lock the base currency after the first dependent publication.
    async def lock_policy(self, *, reason: str, at: datetime) -> None:
        """Lock the base currency after the first dependent publication."""

        # A frozen base never needs an X lock again. For bootstrap, choose X
        # before taking S; pricing writers already acquired this mode at their gate.
        locked_at = await self._session.scalar(select(QuotaEqValuationPolicy.locked_at).where(
            QuotaEqValuationPolicy.id == 1))
        # 异步调用完成后保留 policy，供 lock_policy 后续步骤使用
        policy = await self.policy(lock=locked_at is None, current=True)
        # 锁定操作幂等；首次依赖发布才写入原因和时间。
        if policy.locked_at is None:
            # 调用 _db_time 获取 policy.locked_at，供后续业务分支继续处理。
            policy.locked_at = _db_time(at)
            # 准备 policy.locked_reason，作为当前流程的中间状态或输出数据。
            policy.locked_reason = reason[:64]
            # 准备 policy.version，作为当前流程的中间状态或输出数据。
            policy.version = int(policy.version or 1) + 1
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await self._session.flush()

    # 业务意图：Resolve exactly one effective database rate or virtual same-currency 1.
    async def resolve(
        self,
        source_currency: str,
        *,
        at: datetime,
        current_policy: bool = False,
    ) -> ConversionRateResolution:
        """Resolve exactly one effective database rate or virtual same-currency 1."""

        # 调用 _currency 获取 source，供后续业务分支继续处理。
        source = self._currency(source_currency)
        # 调用 policy 获取 policy，供后续业务分支继续处理。
        # PAYG callers already own the admission/publication gate and must bypass an earlier read view.
        policy = await self.policy(current=current_policy)
        # 准备 target，作为当前流程的中间状态或输出数据。
        target = policy.quota_eq_currency
        # 同币种是数学恒等映射，不需要落库虚拟汇率版本。
        if source == target:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return ConversionRateResolution(
                source_currency=source,
                quota_eq_currency=target,
                rate=Decimal("1"),
                version_id=None,
                version_no=None,
                checksum=None,
            )
        # 调用 _db_time 获取 moment，供后续业务分支继续处理。
        moment = _db_time(at)
        # Only PAYG binding bypasses an older read view; subscription conversion keeps its existing read behavior.
        statement = select(QuotaEqConversionRateVersion).where(
            QuotaEqConversionRateVersion.source_currency == source,
            QuotaEqConversionRateVersion.quota_eq_currency == target,
            QuotaEqConversionRateVersion.status.in_(("published", "retired")),
            QuotaEqConversionRateVersion.effective_from <= moment,
            or_(QuotaEqConversionRateVersion.effective_to.is_(None), QuotaEqConversionRateVersion.effective_to > moment),
        )
        # 仅按量准入使用锁定当前读，订阅读取方式保持不变。
        if current_policy:
            # 经 statement.with_for_update(…).execution_options 取得 statement，供 resolve 后续步骤使用
            statement = statement.with_for_update(read=True).execution_options(populate_existing=True)
        # 基于已确定的读取策略执行一次查询，随后统一检查缺失和多重有效版本。
        rows = list((await self._session.execute(statement)).scalars().all())
        # 没有生效版本代表部署缺少跨币种配置，暂时不可估值。
        if not rows:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValuationConfigurationError(
                "quota_eq_conversion_rate_missing",
                status_code=503,
            )
        # 生效区间重叠会导致同一时刻结果不确定，按配置故障拒绝解析。
        if len(rows) != 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValuationConfigurationError(
                "quota_eq_conversion_rate_ambiguous",
                status_code=503,
            )
        # 准备 row，作为当前流程的中间状态或输出数据。
        row = rows[0]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ConversionRateResolution(
            source_currency=source,
            quota_eq_currency=target,
            rate=Decimal(row.rate),
            version_id=int(row.id),
            version_no=int(row.version_no),
            checksum=row.checksum,
        )

    # 业务意图：Publish a new effective version and close the preceding open version.
    async def publish_rate(
        self,
        *,
        source_currency: str,
        rate: Decimal | str,
        effective_from: datetime,
        source_reference: str | None,
        user_id: int,
    ) -> QuotaEqConversionRateVersion:
        """Publish a new effective version and close the preceding open version."""

        # 调用 _currency 获取 source，供后续业务分支继续处理。
        source = self._currency(source_currency)
        # 调用 policy 获取 policy，供后续业务分支继续处理。
        policy = await self.policy(lock=True, current=True)
        # 准备 target，作为当前流程的中间状态或输出数据。
        target = policy.quota_eq_currency
        # 源币种与目标相同时固定使用 1，不允许人为发布伪转换版本。
        if source == target:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValuationConfigurationError("quota_eq_same_currency_rate_is_fixed")
        # 调用 decimal_value 获取 normalized_rate，供后续业务分支继续处理。
        normalized_rate = decimal_value(rate, "rate", positive=True)
        # 调用 _db_time 获取 starts_at，供后续业务分支继续处理。
        starts_at = _db_time(effective_from)
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await self._session.execute(
                    select(QuotaEqConversionRateVersion)
                    .where(
                        QuotaEqConversionRateVersion.source_currency == source,
                        QuotaEqConversionRateVersion.quota_eq_currency == target,
                    )
                    .order_by(QuotaEqConversionRateVersion.version_no)
                    .with_for_update()
                )
            )
            .scalars()
            .all()
        )
        # 同币种对的历史行按版本锁定，随后关闭前一个开放版本。
        for row in rows:
            # 新版本必须严格晚于已有版本，防止有效区间倒序。
            if row.effective_from >= starts_at:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValuationConfigurationError("quota_eq_conversion_rate_effective_order_invalid")
            # 当前开放版本在新版本生效点截断并标记 retired，历史仍可查询。
            if row.status == "published" and (row.effective_to is None or row.effective_to > starts_at):
                # 准备 row.effective_to，作为当前流程的中间状态或输出数据。
                row.effective_to = starts_at
                # 准备 row.status，作为当前流程的中间状态或输出数据。
                row.status = "retired"
                # 准备 row.version，作为当前流程的中间状态或输出数据。
                row.version = int(row.version or 1) + 1
        # 准备 version_no，作为当前流程的中间状态或输出数据。
        version_no = max((int(row.version_no) for row in rows), default=0) + 1
        # 准备 payload，作为当前流程的中间状态或输出数据。
        payload = {
            "source_currency": source,
            "quota_eq_currency": target,
            "version_no": version_no,
            "rate": format(normalized_rate, "f"),
            "effective_from": starts_at.isoformat(),
            "source_reference": source_reference,
        }
        # 调用 QuotaEqConversionRateVersion 获取 row，供后续业务分支继续处理。
        row = QuotaEqConversionRateVersion(
            source_currency=source,
            quota_eq_currency=target,
            version_no=version_no,
            rate=normalized_rate,
            status="published",
            effective_from=starts_at,
            effective_to=None,
            source_reference=source_reference,
            checksum=canonical_digest(payload),
            created_by_user_id=user_id,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self._session.add(row)
        # flush 取得数据库生成的 id，调用方随后在同一事务中提交。
        await self._session.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：List every immutable cross-currency version newest first.
    async def list_rates(self) -> tuple[QuotaEqConversionRateVersion, ...]:
        """List every immutable cross-currency version newest first."""

        # 即使只列汇率，也先确认 singleton 存在，避免返回脱离策略的孤立配置。
        await self.policy()
        # 调用 scalars 获取 rows，供后续业务分支继续处理。
        rows = (
            await self._session.execute(
                select(QuotaEqConversionRateVersion).order_by(
                    QuotaEqConversionRateVersion.source_currency,
                    QuotaEqConversionRateVersion.version_no.desc(),
                )
            )
        ).scalars()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(rows.all())

    # 业务意图：处理 方法 _currency 对应的领域操作、校验或转换。
    @staticmethod
    def _currency(value: str) -> str:
        """处理 方法 _currency 对应的领域操作、校验或转换。"""
        # 调用 upper 获取 currency，供后续业务分支继续处理。
        currency = str(value).strip().upper()
        # 统一大小写后只接受部署支持的币种，错误在服务边界稳定化。
        if currency not in {"CNY", "USD"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValuationConfigurationError(
                "quota_eq_currency_invalid",
                status_code=400,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return currency


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ConversionRateResolution",
    "QuotaEqValuationService",
    "ValuationConfigurationError",
]
