"""SQLAlchemy persistence for the BE-04 supply scheduler and window guards.

（中文补充）临界区与数据来源说明：
- 读取路径（load_candidates）只做“调度输入”投影：账户/池/成员关系/供应商/
  运行时状态/配额源的多表拼接，外加每账户的窗口与活跃租约计数，不承担任何
  写入。
- 窗口预留写入（SqlAlchemyWindowReservationRepository）以调用方事务 +
  SELECT ... FOR UPDATE 为临界区；状态跳转一律版本围栏 CAS。
- 调度权重来源：priority/weight 优先取成员关系覆盖值（priority_override /
  weight_override），否则回落账户自身配置。
"""

# 模块说明：实现 repository 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 AsyncIterator, Sequence 依赖，使 repository 使用标准接口完成其职责
from collections.abc import AsyncIterator, Sequence

# 装配 asynccontextmanager 依赖，使 repository 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 UTC, datetime 依赖，使 repository 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 repository 使用标准接口完成其职责
from decimal import Decimal

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountLease,
    AccountPool,
    AccountPoolMembership,
    AccountQuotaWindow,
    AccountWindowGuardrailPolicy,
    AccountWindowReservation,
    Provider,
    ProviderAccount,
    ProviderQuotaSource,
)

# 复用共享边界 app.domains.supply.provider_registry，避免在本模块复制其规则
from app.domains.supply.provider_registry import ProviderCapability, provider_supports

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    CandidateFacts,
    CredentialReadiness,
    NativeBalance,
    PoolRoute,
    ReserveWindowsCommand,
    SchedulingRequest,
    UpstreamWindow,
    UpstreamWindowStatus,
    WindowBucket,
    WindowPolicy,
    WindowReservation,
    WindowReservationConflictError,
    WindowType,
    WindowUsage,
)

# Read affinity without writing during account selection.
from app.domains.supply.stickiness import StickyRoute, load_sticky_account_id


# 调用 Decimal 获取 ZERO，供后续业务分支继续处理。
ZERO = Decimal("0")


# 业务意图：从公共配额源映射推导需要检查的窗口类型。
def _source_required_windows(source: ProviderQuotaSource | None) -> frozenset[WindowType]:
    """从公共配额源映射推导需要检查的窗口类型。"""

    # 无配额源或资源模式不是窗口模式时，候选不需要从该源推导窗口责任。
    if source is None or source.resource_mode != "quota_windows":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return frozenset()
    # 调用 set 获取 values，供后续业务分支继续处理。
    values: set[WindowType] = set()
    # response_mapping 的 key 可能带字段路径或资源前缀，只取第一个所有者片段。
    mapping = source.response_mapping if isinstance(source.response_mapping, dict) else {}
    # 遍历 mapping，逐项执行当前集合的处理逻辑。
    for target in mapping:
        # 准备 owner，作为当前流程的中间状态或输出数据。
        owner = str(target).split(".", 1)[0].split(":", 1)[0]
        # BALANCE 不是窗口映射的自动推导项；其余已知窗口才加入责任集合。
        if owner in {item.value for item in WindowType if item is not WindowType.BALANCE}:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            values.add(WindowType(owner))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return frozenset(values)


# 业务意图：将可选数据库时间转为带 UTC 时区的时间。
def _utc(value: datetime | None) -> datetime | None:
    """将可选数据库时间转为带 UTC 时区的时间。"""

    # 空值表示数据库没有该时间事实，保留 None 供调用方区分缺失。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# 业务意图：将必填数据库时间转为 UTC，缺失时抛出字段错误。
def _required_utc(value: datetime | None, field_name: str) -> datetime:
    """将必填数据库时间转为 UTC，缺失时抛出字段错误。"""

    # 调用 _utc 获取 result，供后续业务分支继续处理。
    result = _utc(value)
    # 必填时间缺失意味着持久化记录不完整，不能继续构造调度投影。
    if result is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(field_name + " is missing")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：把带时区 UTC 时间转换成数据库列使用的无时区 UTC 值。
def _db(value: datetime) -> datetime:
    """把带时区 UTC 时间转换成数据库列使用的无时区 UTC 值。"""

    # 数据库列按无时区保存 UTC；无时区输入无法确认其真实时区，先拒绝。
    if value.tzinfo is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("database datetime must be timezone-aware")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC).replace(tzinfo=None)


# 业务意图：把账户窗口 ORM 行映射为调度器使用的不可变窗口投影。
def _window_record(
    row: AccountQuotaWindow,
    safety_ratio: Decimal,
) -> UpstreamWindow:
    """把账户窗口 ORM 行映射为调度器使用的不可变窗口投影。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return UpstreamWindow(
        window_type=WindowType(row.window_type),
        native_resource_code=row.native_resource_code,
        status=UpstreamWindowStatus(row.status),
        limit_value=row.limit_value,
        remaining_value=row.remaining_value,
        utilization=row.utilization,
        unit=row.unit,
        reset_at=_utc(row.reset_at),
        observed_at=_required_utc(row.observed_at, "observed_at"),
        stale_at=_required_utc(row.stale_at, "stale_at"),
        quality=row.quality,
        safety_ratio=safety_ratio,
    )


# 业务意图：把窗口预留 ORM 行映射为带 UTC 时间和版本的领域记录。
def _reservation_record(row: AccountWindowReservation) -> WindowReservation:
    """把窗口预留 ORM 行映射为带 UTC 时间和版本的领域记录。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return WindowReservation(
        id=row.id,
        enterprise_id=row.enterprise_id,
        scope_key=row.scope_key,
        account_id=row.account_id,
        policy_id=row.policy_id,
        policy_version=row.policy_version,
        request_id=row.request_id,
        attempt_no=row.attempt_no,
        window_type=WindowType(row.window_type),
        window_started_at=_required_utc(row.window_started_at, "window_started_at"),
        window_ends_at=_required_utc(row.window_ends_at, "window_ends_at"),
        estimated_quota_eq=row.estimated_quota_eq,
        confirmed_quota_eq=row.confirmed_quota_eq,
        settlement_quality=row.settlement_quality,
        overrun_quota_eq=row.overrun_quota_eq,
        status=row.status,
        expires_at=_required_utc(row.expires_at, "expires_at"),
        heartbeat_at=_required_utc(row.heartbeat_at, "heartbeat_at"),
        settled_at=_utc(row.settled_at),
        released_at=_utc(row.released_at),
        created_at=_required_utc(row.created_at, "created_at"),
        version=row.version,
    )


# 业务意图：从 SQLAlchemy 会话读取池路由和候选账户的调度输入。
class SqlAlchemySupplySchedulerRepository:
    """从 SQLAlchemy 会话读取池路由和候选账户的调度输入。"""

    # 业务意图：保存调用方提供的异步会话；本仓储不负责提交或回滚。
    def __init__(self, session: AsyncSession) -> None:
        """保存调用方提供的异步会话；本仓储不负责提交或回滚。"""

        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session

    # 业务意图：读取池的作用域、供应商和可选回退池；不存在时返回 None。
    async def load_pool_route(self, pool_id: int) -> PoolRoute | None:
        """读取池的作用域、供应商和可选回退池；不存在时返回 None。"""

        # 调用 get 获取 pool，供后续业务分支继续处理。
        pool = await self._session.get(AccountPool, pool_id)
        # 找不到池时不构造虚假的路由，让上层按回退配置错误处理。
        if pool is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return PoolRoute(pool.scope_key, pool.id, pool.provider_id, None)

    # 业务意图：按请求池和作用域读取候选账户、窗口、余额及活跃租约计数。
    async def load_candidates(self, request: SchedulingRequest) -> tuple[CandidateFacts, ...]:
        """按请求池和作用域读取候选账户、窗口、余额及活跃租约计数。"""

        # 根据 request.collection_id 识别可提前完成的路径，避免继续执行后续步骤
        if request.collection_id is None:
            # 将 此分支约定的值 交还调用方，作为 load_candidates 的处理结果
            return ()

        # 装配 SimpleNamespace 依赖，使 load_candidates 使用标准接口完成其职责
        from types import SimpleNamespace

        # 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
        from app.domains.supply.collection_candidates import resolve_collection_candidates

        # 异步调用完成后保留 pool，供 load_candidates 后续步骤使用
        pool = await self._session.get(AccountPool, request.pool_id)
        # 根据 pool 识别可提前完成的路径，避免继续执行后续步骤
        if pool is None:
            # 将 此分支约定的值 交还调用方，作为 load_candidates 的处理结果
            return ()
        # 异步调用完成后保留 eligible，供 load_candidates 后续步骤使用
        eligible = await resolve_collection_candidates(
            self._session,
            request.enterprise_id,
            request.collection_id,
            SimpleNamespace(
                enterprise_id=request.enterprise_id,
                collection_id=request.collection_id,
                enabled=True,
                targets=[{"pool_id": pool.id, "provider_id": pool.provider_id}],
            ),
            "openai_chat",
            request.request_id or "",
        )
        # 按此处筛选与映射规则准备 eligible_ids，限定后续处理的数据范围
        eligible_ids = {row["provider_account_id"] for row in eligible}
        # 根据 eligible_ids 识别可提前完成的路径，避免继续执行后续步骤
        if not eligible_ids:
            # 将 此分支约定的值 交还调用方，作为 load_candidates 的处理结果
            return ()
        # 外层查询只限定当前作用域的池成员，并把配额源作为可选关联读取。
        rows = (
            await self._session.execute(
                select(
                    AccountPoolMembership,
                    AccountPool,
                    ProviderAccount,
                    Provider,
                    ProviderQuotaSource,
                )
                .join(AccountPool, AccountPool.id == AccountPoolMembership.pool_id)
                .join(ProviderAccount, ProviderAccount.id == AccountPoolMembership.account_id)
                .join(Provider, Provider.id == ProviderAccount.provider_id)
                .outerjoin(
                    ProviderQuotaSource,
                    and_(
                        ProviderQuotaSource.id == ProviderAccount.quota_source_id,
                        ProviderQuotaSource.scope_key == ProviderAccount.quota_source_scope_key,
                    ),
                )
                .where(
                    ProviderAccount.id.in_(eligible_ids),
                    AccountPoolMembership.pool_id == request.pool_id,
                    AccountPoolMembership.scope_key == request.scope_key,
                )
            )
        ).all()
        # 准备 candidates，作为当前流程的中间状态或输出数据。
        candidates: list[CandidateFacts] = []
        # Only a live binding in this exact pool may add a preference; hard gates still run later.
        sticky_account_id = (
            await load_sticky_account_id(
                self._session, StickyRoute(request.scope_key, request.pool_id, request.sticky_key_hash), at=request.now
            )
            if request.sticky_key_hash is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 每个成员都补充策略、窗口、租约和最近响应观测，形成完整候选事实。
        for membership, pool, account, provider, quota_source in rows:
            # 调用 list 获取 policies，供后续业务分支继续处理。
            policies = list(
                (
                    await self._session.execute(
                        select(AccountWindowGuardrailPolicy).where(
                            AccountWindowGuardrailPolicy.scope_key == account.scope_key,
                            AccountWindowGuardrailPolicy.account_id == account.id,
                            AccountWindowGuardrailPolicy.enabled.is_(True),
                        )
                    )
                )
                .scalars()
                .all()
            )
            # 准备 policy_by_window，作为当前流程的中间状态或输出数据。
            policy_by_window = {WindowType(item.window_type): item for item in policies}
            # 调用 list 获取 window_rows，供后续业务分支继续处理。
            window_rows = list(
                (
                    await self._session.execute(
                        select(AccountQuotaWindow).where(
                            AccountQuotaWindow.scope_key == account.scope_key,
                            AccountQuotaWindow.account_id == account.id,
                        )
                    )
                )
                .scalars()
                .all()
            )
            # 先将数据库窗口行转换为统一 UTC 时间和状态的领域投影。
            windows = tuple(
                _window_record(
                    window,
                    policy.safety_ratio
                    if (policy := policy_by_window.get(WindowType(window.window_type))) is not None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else Decimal("1"),
                )
                for window in window_rows
            )
            # 仅把 BALANCE 窗口且有剩余值的行投影为原生余额，避免把缺失值当成余额。
            balances = tuple(
                NativeBalance(
                    native_resource_code=window.native_resource_code or window.window_type.value,
                    remaining_value=window.remaining_value,
                    unit=window.unit or "credit",
                    observed_at=window.observed_at,
                    stale_at=window.stale_at,
                    status=window.status,
                    floor_value=(
                        policy_by_window[WindowType.BALANCE].native_balance_floor
                        if WindowType.BALANCE in policy_by_window
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else None
                    ),
                )
                for window in windows
                if window.window_type is WindowType.BALANCE and window.remaining_value is not None
            )
            # 调用 scalar_one 获取 lease_count，供后续业务分支继续处理。
            lease_count = (
                # 活跃租约计数：仅统计状态为 active 且尚未过期者，作为并发负载
                # 维度输入调度评分（load）与并发上限检查（CONCURRENCY_EXHAUSTED）。
                await self._session.execute(
                    select(func.count(AccountLease.id)).where(
                        AccountLease.scope_key == account.scope_key,
                        AccountLease.account_id == account.id,
                        AccountLease.released_at.is_(None),
                        AccountLease.expires_at > _db(request.now),
                    )
                )
            ).scalar_one()
            # provider_active 同时要求供应商状态 active 和具备推理能力；缺一不可。
            candidates.append(
                CandidateFacts(
                    scope_key=account.scope_key,
                    pool_id=pool.id,
                    provider_id=provider.id,
                    account_id=account.id,
                    # This flag never overrides health, quota or concurrency eligibility.
                    sticky=account.id == sticky_account_id,
                    provider_active=(
                        provider.status == "active" and provider_supports(provider, ProviderCapability.INFERENCE)
                    ),
                    pool_active=pool.status == "active",
                    membership_enabled=membership.enabled,
                    quota_source_ready=(
                        account.availability_mode == "unlimited"
                        or (
                            quota_source is not None
                            and quota_source.enabled
                            and quota_source.provider_id == account.provider_id
                            and quota_source.resource_mode == account.availability_mode
                        )
                    ),
                    quota_required_windows=_source_required_windows(quota_source),
                    account_manual_status=account.manual_status,
                    credential_readiness=(
                        CredentialReadiness.READY
                        if account.auth_scheme == "none" or account.credential_id is not None
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else CredentialReadiness.MISSING
                    ),
                    availability_mode=account.availability_mode,
                    native_balances=balances,
                    windows=windows,
                    active_lease_count=int(lease_count),
                    max_concurrency=account.max_concurrency,
                    # 权重/优先级来源：成员关系覆盖值优先，否则回落账户配置。
                    # 这就是 scheduler._score 中 priority 与 membership_weight
                    # 的业务输入。
                    priority=membership.priority_override
                    if membership.priority_override is not None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else account.priority,
                    weight=membership.weight_override if membership.weight_override is not None else account.weight,
                )
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(candidates)


# 业务意图：实现窗口策略、用量和状态转换的 SQLAlchemy 持久化契约。
class SqlAlchemyWindowReservationRepository:
    """实现窗口策略、用量和状态转换的 SQLAlchemy 持久化契约。"""

    # 业务意图：保存调用方会话；事务边界由外层工作单元管理。
    def __init__(self, session: AsyncSession) -> None:
        """保存调用方会话；事务边界由外层工作单元管理。"""

        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session

    # 业务意图：提供预留临界区入口，不在此上下文管理器内提交或回滚事务。
    @asynccontextmanager
    async def reservation_guard(self) -> AsyncIterator[None]:
        """提供预留临界区入口，不在此上下文管理器内提交或回滚事务。"""

        # 真实锁由后续 SELECT ... FOR UPDATE 和调用方事务提供，这里只保持契约形状。
        yield

    # 业务意图：在调用方事务中锁定并读取账户全部窗口策略历史。
    async def lock_policy_history(self, *, scope_key: str, account_id: int) -> tuple[WindowPolicy, ...]:
        """在调用方事务中锁定并读取账户全部窗口策略历史。"""

        # 行锁阻止并发策略更新在本次选择最新策略期间改变版本。
        result = await self._session.execute(
            select(AccountWindowGuardrailPolicy)
            .where(
                AccountWindowGuardrailPolicy.scope_key == scope_key,
                AccountWindowGuardrailPolicy.account_id == account_id,
            )
            .with_for_update()
        )
        # 在查询结果上提取 ORM 实体，提前转成普通列表会丢失 scalars() 接口。
        rows = result.scalars().all()
        # 保留历史记录，调用方再按配置时间、版本和 ID 选择生效策略。
        return tuple(
            WindowPolicy(
                id=policy.id,
                enterprise_id=policy.enterprise_id,
                scope_key=policy.scope_key,
                account_id=policy.account_id,
                window_type=WindowType(policy.window_type),
                enabled=policy.enabled,
                reserve_mode=policy.reserve_mode,
                safety_ratio=policy.safety_ratio,
                native_balance_floor=policy.native_balance_floor,
                native_balance_unit=policy.native_balance_unit,
                fallback_only=policy.fallback_only,
                configured_at=_required_utc(policy.configured_at, "configured_at"),
                version=policy.version,
            )
            for policy in rows
        )

    # 业务意图：读取请求尝试的全部窗口预留，可选地使用行锁保护后续状态转换。
    async def list_attempt_reservations(
        self, *, scope_key: str, request_id: str, attempt_no: int, for_update: bool
    ) -> tuple[WindowReservation, ...]:
        """读取请求尝试的全部窗口预留，可选地使用行锁保护后续状态转换。"""

        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(AccountWindowReservation).where(
            AccountWindowReservation.scope_key == scope_key,
            AccountWindowReservation.request_id == request_id,
            AccountWindowReservation.attempt_no == attempt_no,
        )
        # 只有调用方明确要求更新时才加 FOR UPDATE，普通读取不扩大锁范围。
        if for_update:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 调用 all 获取 rows，供后续业务分支继续处理。
        rows = (await self._session.execute(statement)).scalars().all()
        # ORM 行转换为领域记录后，调用方只接触规范化时间和版本字段。
        return tuple(_reservation_record(row) for row in rows)

    # 业务意图：锁定指定窗口桶的预留行并汇总确认与仍有效的预留用量。
    async def window_usage(
        self,
        *,
        scope_key: str,
        account_id: int,
        window_type: WindowType,
        bucket: WindowBucket,
        now: datetime,
        exclude_reservation_ids: Sequence[int] = (),
    ) -> WindowUsage:
        """锁定指定窗口桶的预留行并汇总确认与仍有效的预留用量。"""

        # 临界区边界：SELECT ... FOR UPDATE 锁定当前查询命中的预留行；调用方在
        # 同一事务内继续执行“查占用 -> 核对容量 -> 插入”。具体数据库是否同时
        # 锁住空隙/阻止新行插入由方言和约束决定，不能仅凭这条行锁宣称绝对不超卖。
        conditions = [
            AccountWindowReservation.scope_key == scope_key,
            AccountWindowReservation.account_id == account_id,
            AccountWindowReservation.window_type == window_type.value,
            AccountWindowReservation.window_started_at == _db(bucket.starts_at),
            AccountWindowReservation.window_ends_at == _db(bucket.ends_at),
        ]
        # 重试或更新既有预留时排除调用方指定的记录，避免把自身额度重复计入。
        if exclude_reservation_ids:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(AccountWindowReservation.id.not_in(exclude_reservation_ids))
        # 调用 all 获取 rows，供后续业务分支继续处理。
        rows = (
            (await self._session.execute(select(AccountWindowReservation).where(*conditions).with_for_update()))
            .scalars()
            .all()
        )
        # 已结算和晚到结算占用 confirmed；只有未过期的 reserved 占用 reserved。
        confirmed = sum((row.confirmed_quota_eq for row in rows if row.status in {"settled", "late_settled"}), ZERO)
        # 调用 sum 获取 reserved，供后续业务分支继续处理。
        reserved = sum(
            (
                row.estimated_quota_eq
                for row in rows
                if row.status == "reserved" and (row.expires_at > _db(now) or row.settlement_quality == "pending")
            ),
            ZERO,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return WindowUsage(confirmed, reserved)

    # 业务意图：写入一条 reserved 状态的窗口预留并返回刷新后的领域记录。
    async def insert_reservation(
        self,
        *,
        policy: WindowPolicy,
        bucket: WindowBucket,
        command: ReserveWindowsCommand,
        estimated_quota_eq: Decimal,
        expires_at: datetime,
    ) -> WindowReservation:
        """写入一条 reserved 状态的窗口预留并返回刷新后的领域记录。"""

        # system 作用域没有企业 ID；企业作用域写入 enterprise 标识，供后续隔离查询。
        row = AccountWindowReservation(
            enterprise_id=command.enterprise_id,
            scope="system" if command.enterprise_id is None else "enterprise",
            scope_key=command.scope_key,
            account_id=command.account_id,
            policy_id=policy.id,
            policy_version=policy.version,
            request_id=command.request_id,
            attempt_no=command.attempt_no,
            window_type=policy.window_type.value,
            estimated_quota_eq=estimated_quota_eq,
            confirmed_quota_eq=ZERO,
            overrun_quota_eq=ZERO,
            window_started_at=_db(bucket.starts_at),
            window_ends_at=_db(bucket.ends_at),
            status="reserved",
            expires_at=_db(expires_at),
            heartbeat_at=_db(command.now),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self._session.add(row)
        # flush 只把新行写入当前事务并取得数据库生成字段，提交仍由调用方负责。
        await self._session.flush()
        # MySQL does not RETURNING server timestamps; async DTO conversion must not lazy-load them.
        await self._session.refresh(row, attribute_names=["created_at", "updated_at"])
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _reservation_record(row)

    # 业务意图：按当前版本围栏推进预留状态并返回更新后的记录。
    async def transition_reservation(
        self,
        *,
        reservation: WindowReservation,
        expected_version: int,
        status: str,
        confirmed_quota_eq: Decimal,
        settlement_quality: str | None,
        overrun_quota_eq: Decimal,
        at: datetime,
    ) -> WindowReservation:
        """按当前版本围栏推进预留状态并返回更新后的记录。"""

        # 先锁定目标行，再比较调用方读到的版本，避免旧调用方覆盖新状态。
        row = (
            await self._session.execute(
                select(AccountWindowReservation).where(AccountWindowReservation.id == reservation.id).with_for_update()
            )
        ).scalar_one_or_none()
        # 根据 row is None or row.version != expected_version 选择对应业务分支。
        if row is None or row.version != expected_version:
            # 状态跳转围栏：行锁 + 版本比对保证只有持有当前版本的一方可以推进
            # 状态；并发结算/释放/超时回收中失败方抛 WindowReservationConflictError，
            # 由调用方事务回滚，避免覆盖新状态。
            raise WindowReservationConflictError("reservation CAS fence rejected transition")
        # settled/late_settled 记录结算时间，released/expired 记录释放时间；其他状态清空对应终态时间。
        row.status = status
        # 准备 row.confirmed_quota_eq，作为当前流程的中间状态或输出数据。
        row.confirmed_quota_eq = confirmed_quota_eq
        # 准备 row.overrun_quota_eq，作为当前流程的中间状态或输出数据。
        row.overrun_quota_eq = overrun_quota_eq
        # 准备 row.settlement_quality，作为当前流程的中间状态或输出数据。
        row.settlement_quality = settlement_quality
        # 调用 _db 获取 row.heartbeat_at，供后续业务分支继续处理。
        row.heartbeat_at = _db(at)
        # 准备 row.settled_at，作为当前流程的中间状态或输出数据。
        row.settled_at = _db(at) if status in {"settled", "late_settled"} else None
        # 准备 row.released_at，作为当前流程的中间状态或输出数据。
        row.released_at = _db(at) if status in {"released", "expired"} else None
        # 准备 row.version，作为当前流程的中间状态或输出数据。
        row.version += 1
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self._session.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _reservation_record(row)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["SqlAlchemySupplySchedulerRepository", "SqlAlchemyWindowReservationRepository"]
