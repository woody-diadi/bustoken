"""Whole-rule priority resolution for published governance pricing versions."""

# 模块说明：实现 pricing_resolver 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 规则只在当前请求事务内复用，跨请求始终读取当前发布状态。
from collections.abc import Sequence

# 装配 dataclass, replace 依赖，使 pricing_resolver 使用标准接口完成其职责
from dataclasses import dataclass, replace

# 装配 datetime 依赖，使 pricing_resolver 使用标准接口完成其职责
from datetime import datetime

# 装配 Protocol 依赖，使 pricing_resolver 使用标准接口完成其职责
from typing import Protocol

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import SessionTransaction

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import positive_int, utc_datetime

# 复用共享边界 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import (
    GovernancePricingError,
    GovernancePricingMode,
    GovernancePricingRuleSnapshot,
    PricingRuleScope,
)

# 复用共享边界 app.domains.accounting.pricing_models，避免在本模块复制其规则
from app.domains.accounting.pricing_models import (
    QuotaEqPricingRuleVersion,
)


# 业务意图：Selected provider/account identity used to resolve one whole rule.
@dataclass(frozen=True)
class PricingRuleResolutionContext:
    """Selected provider/account identity used to resolve one whole rule."""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 at，作为当前流程的中间状态或输出数据。
    at: datetime

    # 业务意图：Validate positive identities and normalize the effective timestamp.
    def __post_init__(self) -> None:
        """Validate positive identities and normalize the effective timestamp."""
        # resolver context 的三项路由身份必须是正整数。
        for name in ("enterprise_id", "provider_id", "provider_account_id"):
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(getattr(self, name), name)
        # 调用 object.__setattr__ 完成 __post_init__ 此阶段的边界操作
        object.__setattr__(self, "at", utc_datetime(self.at, "pricing_resolution_at"))


# 业务意图：Persistence port that returns all published candidates matching a context.
class PricingRuleSource(Protocol):
    """Persistence port that returns all published candidates matching a context."""

    # 业务意图：Return effective candidate rules across all supported scopes.
    async def find_candidates(
        self,
        context: PricingRuleResolutionContext,
    ) -> Sequence[GovernancePricingRuleSnapshot]:
        """Return effective candidate rules across all supported scopes."""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：Return whether two half-open effective intervals overlap.
def effective_intervals_overlap(
    left_from: datetime,
    left_to: datetime | None,
    right_from: datetime,
    right_to: datetime | None,
) -> bool:
    """Return whether two half-open effective intervals overlap."""
    # 调用 utc_datetime 获取 left_from，供后续业务分支继续处理。
    left_from = utc_datetime(left_from, "left_from")
    # 调用 utc_datetime 获取 right_from，供后续业务分支继续处理。
    right_from = utc_datetime(right_from, "right_from")
    # 准备 left_to，作为当前流程的中间状态或输出数据。
    left_to = utc_datetime(left_to, "left_to") if left_to is not None else None
    # 准备 right_to，作为当前流程的中间状态或输出数据。
    right_to = utc_datetime(right_to, "right_to") if right_to is not None else None
    # 半开区间在任一端无结束时间时延伸到无穷；相等边界不算重叠。
    return (left_to is None or right_from < left_to) and (right_to is None or left_from < right_to)


# 业务意图：Reject overlapping versions within the same exact rule scope.
def ensure_non_overlapping_rule_versions(
    rules: Sequence[GovernancePricingRuleSnapshot],
) -> None:
    """Reject overlapping versions within the same exact rule scope."""
    # 调用 sorted 获取 ordered，供后续业务分支继续处理。
    ordered = sorted(rules, key=lambda item: (item.effective_from, item.id))
    # 排序后逐对检查同一完整 scope 的有效区间，避免发布两个同时生效版本。
    for index, left in enumerate(ordered):
        # 遍历 ordered[index + 1:]，逐项执行当前集合的处理逻辑。
        for right in ordered[index + 1 :]:
            # 准备 same_scope，作为当前流程的中间状态或输出数据。
            same_scope = (
                left.enterprise_id,
                left.provider_id,
                left.scope_type,
                left.provider_account_id,
            ) == (
                right.enterprise_id,
                right.provider_id,
                right.scope_type,
                right.provider_account_id,
            )
            # 只有完全相同的 scope 才禁止区间重叠，不同优先级 scope 可并存。
            if same_scope and effective_intervals_overlap(
                left.effective_from,
                left.effective_to,
                right.effective_from,
                right.effective_to,
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernancePricingError("pricing_rule_effective_interval_overlap")


# 业务意图：Resolve account overrides and supplier defaults using the shared catalog.
class GovernancePricingRuleResolver:
    """Resolve account overrides and supplier defaults using the shared catalog."""

    # 准备 _PRIORITY，作为当前流程的中间状态或输出数据。
    _PRIORITY = (
        PricingRuleScope.ACCOUNT_CONTRACT,
        PricingRuleScope.PROVIDER_DEFAULT,
    )

    # 业务意图：Bind a candidate source.
    def __init__(self, source: PricingRuleSource) -> None:
        """Bind a candidate source."""
        # 准备 self._source，作为当前流程的中间状态或输出数据。
        self._source = source

    # 业务意图：Return exactly one rule from the highest non-empty applicable scope.
    async def resolve(
        self,
        context: PricingRuleResolutionContext,
    ) -> GovernancePricingRuleSnapshot:
        """Return exactly one rule from the highest non-empty applicable scope."""
        # 调用 list 获取 candidates，供后续业务分支继续处理。
        candidates = list(await self._source.find_candidates(context))
        # Account contracts override the supplier multiplier, not its calendar.
        for scope in self._PRIORITY:
            # 准备 scoped，作为当前流程的中间状态或输出数据。
            scoped = [item for item in candidates if self._matches(item, context, scope)]
            # 同一 scope 多条命中表示发布数据歧义，不能任意取第一条。
            if len(scoped) > 1:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernancePricingError(
                    "pricing_rule_ambiguous",
                    details={"scope_type": scope.value, "rule_ids": [item.id for item in scoped]},
                )
            # 根据 scoped 选择对应业务分支。
            if scoped:
                # 按完整规则作用域选取倍率，账号合同不会逐模型回填供应商单价。
                chosen = scoped[0]
                # 依据 chosen.pricing_mode、GovernancePricingMode.PAYG、scope、PricingRule… 区分处理路径，保证 resolve 只执行适用分支
                if chosen.pricing_mode is GovernancePricingMode.PAYG and scope is PricingRuleScope.ACCOUNT_CONTRACT:
                    # An account changes only M; its supplier's per-dimension calendar still applies.
                    supplier = [item for item in candidates if self._matches(item, context, PricingRuleScope.PROVIDER_DEFAULT)]
                    # 账号覆盖必须有唯一供应商按量规则提供日历，否则无法确定时段倍率。
                    if len(supplier) != 1 or supplier[0].pricing_mode is not GovernancePricingMode.PAYG:
                        # 终止 resolve 此条失败路径，将异常交给调用方决定后续处理
                        raise GovernancePricingError("payg_supplier_rule_required")
                    # 保留账号倍率与身份，只替换日历并附上其供应商版本审计证据。
                    chosen = replace(chosen, payg_schedule=supplier[0].payg_schedule, tier_pricing=supplier[0].tier_pricing,
                                     supplier_rule_snapshot={"id": supplier[0].id, "version_no": supplier[0].version_no,
                                                             "checksum": supplier[0].checksum})
                # 将 chosen 交还调用方，作为 resolve 的处理结果
                return chosen
        # 所有 scope 均无匹配时由调用方映射为 pricing_rule_missing。
        raise GovernancePricingError("pricing_rule_missing")

    # 业务意图：Check tenant/provider/time identity plus the exact whole-rule scope.
    @staticmethod
    def _matches(
        rule: GovernancePricingRuleSnapshot,
        context: PricingRuleResolutionContext,
        scope: PricingRuleScope,
    ) -> bool:
        """Check tenant/provider/time identity plus the exact whole-rule scope."""
        # 先校验企业/provider、scope 类型和有效时间窗口。
        if (
            rule.enterprise_id != context.enterprise_id
            or rule.provider_id != context.provider_id
            or rule.scope_type is not scope
            or rule.effective_from > context.at
            or (rule.effective_to is not None and rule.effective_to <= context.at)
        ):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
        # Account contracts match exactly one provider account.
        if scope is PricingRuleScope.ACCOUNT_CONTRACT:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return rule.provider_account_id == context.provider_account_id
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True


class SqlAlchemyPricingRuleSource:
    """SQLAlchemy source for effective published pricing rules and rate lines."""

    # 业务意图：Bind the request transaction session.
    def __init__(self, session: AsyncSession) -> None:
        """Bind the request transaction session."""
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session
        # 为 __init__ 固定 self._prefetched 的成员与顺序，后续处理以此集合为边界
        self._prefetched: dict[PricingRuleResolutionContext, tuple[QuotaEqPricingRuleVersion, ...]] = {}
        # 为 __init__ 固定 self._prefetched_versions 的成员与顺序，后续处理以此集合为边界
        self._prefetched_versions: dict[int, GovernancePricingRuleSnapshot] = {}
        # 保存 self._prefetch_transaction 的阶段状态，供 __init__ 后续判断与输出复用
        self._prefetch_transaction: SessionTransaction | None = None

    async def prefetch(self, contexts: Sequence[PricingRuleResolutionContext]) -> None:
        """Read exactly the requested tenant/provider/account scopes in one current read."""
        # 经 tuple 取得 contexts，供 prefetch 后续步骤使用
        contexts = tuple(dict.fromkeys(contexts))
        # 根据 contexts 识别可提前完成的路径，避免继续执行后续步骤
        if not contexts:
            # 在 prefetch 此路径结束处理，避免落入后续不适用的操作
            return
        # 用 len、c.enterprise_id、c.at、contexts 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len({(c.enterprise_id, c.at) for c in contexts}) != 1:
            # 终止 prefetch 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("pricing prefetch must share one enterprise and admission time")
        # 为 prefetch 固定 account_ids 的成员与顺序，后续处理以此集合为边界
        account_ids: dict[int, set[int]] = {}
        # 逐轮处理 contexts，使 prefetch 按声明的范围推进
        for context in contexts:
            # 通过 account_ids.setdefault(…).add 维护 prefetch 的阶段集合，使后续成员处理基于最新状态
            account_ids.setdefault(context.provider_id, set()).add(context.provider_account_id)
        # 经 self._db_time 取得 at，供 prefetch 后续步骤使用
        at = self._db_time(contexts[0].at)
        # 按此处筛选与映射规则准备 scopes，限定后续处理的数据范围
        scopes = [
            (QuotaEqPricingRuleVersion.provider_id == provider_id) & or_(
                QuotaEqPricingRuleVersion.scope_type == PricingRuleScope.PROVIDER_DEFAULT.value,
                (QuotaEqPricingRuleVersion.scope_type == PricingRuleScope.ACCOUNT_CONTRACT.value)
                & QuotaEqPricingRuleVersion.provider_account_id.in_(accounts),
            ) for provider_id, accounts in account_ids.items()
        ]
        # 经 list 取得 rows，供 prefetch 后续步骤使用
        rows = list((await self._session.execute(select(QuotaEqPricingRuleVersion).where(
            QuotaEqPricingRuleVersion.enterprise_id == contexts[0].enterprise_id,
            QuotaEqPricingRuleVersion.status == "published",
            QuotaEqPricingRuleVersion.effective_from <= at,
            or_(QuotaEqPricingRuleVersion.effective_to.is_(None), QuotaEqPricingRuleVersion.effective_to > at),
            or_(*scopes),
        ).with_for_update(read=True))).scalars())
        # Do not validate a blocked candidate's rule: policy rejection must not
        # depend on unused pricing. Construct each used version lazily, once.
        self._prefetched = {context: tuple(row for row in rows
            if row.provider_id == context.provider_id and (
                row.scope_type == PricingRuleScope.PROVIDER_DEFAULT.value
                or row.provider_account_id == context.provider_account_id
            )) for context in contexts}
        # 为 prefetch 固定 self._prefetched_versions 的成员与顺序，后续处理以此集合为边界
        self._prefetched_versions = {}
        # 经 self._session.sync_session.get_transaction 取得 self._prefetch_transaction，供 prefetch 后续步骤使用
        self._prefetch_transaction = self._session.sync_session.get_transaction()

    # 业务意图：Convert aware UTC time to the database naive-UTC representation.
    @staticmethod
    def _db_time(value: datetime) -> datetime:
        """Convert aware UTC time to the database naive-UTC representation."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return utc_datetime(value, "pricing_resolution_at").replace(tzinfo=None)

    # 业务意图：Load every effective candidate; the resolver applies scope priority.
    async def find_candidates(
        self,
        context: PricingRuleResolutionContext,
    ) -> Sequence[GovernancePricingRuleSnapshot]:
        """Load every effective candidate; the resolver applies scope priority."""
        # 依据 context、self._prefetched 区分处理路径，保证 find_candidates 只执行适用分支
        if context in self._prefetched:
            # 用 self._prefetch_transaction、self._prefetch_transaction.is_active、… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if (self._prefetch_transaction is None or not self._prefetch_transaction.is_active
                    or self._session.sync_session.get_transaction() is not self._prefetch_transaction):
                # 终止 find_candidates 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("prefetched rules cannot cross admission transactions")
            # 为 find_candidates 固定 values 的成员与顺序，后续处理以此集合为边界
            values = []
            # 逐轮处理 self._prefetched、context，使 find_candidates 按声明的范围推进
            for row in self._prefetched[context]:
                # 依据 row.id、self._prefetched_versions 区分处理路径，保证 find_candidates 只执行适用分支
                if row.id not in self._prefetched_versions:
                    # 保存 self._prefetched_versions[row.id] 的阶段状态，供 find_candidates 后续判断与输出复用
                    self._prefetched_versions[row.id] = (await self._load_snapshots((row,)))[0]
                # 通过 values.append 维护 find_candidates 的阶段集合，使后续成员处理基于最新状态
                values.append(self._prefetched_versions[row.id])
            # 将 tuple、values 交还调用方，作为 find_candidates 的处理结果
            return tuple(values)
        # 调用 _db_time 获取 at，供后续业务分支继续处理。
        at = self._db_time(context.at)
        # Filter enterprise/provider/time before resolving account and supplier scopes.
        scope_filters = [
            QuotaEqPricingRuleVersion.scope_type == PricingRuleScope.PROVIDER_DEFAULT.value,
            (
                (QuotaEqPricingRuleVersion.scope_type == PricingRuleScope.ACCOUNT_CONTRACT.value)
                & (QuotaEqPricingRuleVersion.provider_account_id == context.provider_account_id)
            ),
        ]
        # 经 list 取得 rows，供 find_candidates 后续步骤使用
        rows = list(
            (
                await self._session.execute(
                    select(QuotaEqPricingRuleVersion).where(
                        QuotaEqPricingRuleVersion.enterprise_id == context.enterprise_id,
                        QuotaEqPricingRuleVersion.provider_id == context.provider_id,
                        QuotaEqPricingRuleVersion.status == "published",
                        QuotaEqPricingRuleVersion.effective_from <= at,
                        or_(
                            QuotaEqPricingRuleVersion.effective_to.is_(None),
                            QuotaEqPricingRuleVersion.effective_to > at,
                        ),
                        or_(*scope_filters),
                    # 准入锁内使用当前读，避免认证阶段建立的旧事务视图读到过期规则。
                    ).with_for_update(read=True)
                )
            )
            .scalars()
            .all()
        )
        # No candidate means no pricing DTO to construct.
        if not rows:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return ()
        # 当前读负责发布/退役/租户/生效时间边界，直接校验返回，不保留跨请求副本。
        return await self._load_snapshots(rows)

    async def _load_snapshots(
        self,
        rows: Sequence[QuotaEqPricingRuleVersion],
    ) -> tuple[GovernancePricingRuleSnapshot, ...]:
        """Build snapshots from published headers read under the admission gate."""

        # Immutable calendars now live in the header; supplier-owned price tables were removed.
        from app.domains.accounting.pricing_service import pricing_rule_snapshot
        # 按数据库返回的已发布身份构造值对象，原价随后由准入目录绑定。
        return tuple(pricing_rule_snapshot(row, checksum=str(row.checksum)) for row in rows)


# 为 pricing_resolver 固定 __all__ 的成员与顺序，后续处理以此集合为边界
__all__ = [
    "GovernancePricingRuleResolver",
    "PricingRuleResolutionContext",
    "PricingRuleSource",
    "SqlAlchemyPricingRuleSource",
    "effective_intervals_overlap",
    "ensure_non_overlapping_rule_versions",
]
