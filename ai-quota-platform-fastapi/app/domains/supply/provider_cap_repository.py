"""SQL persistence for strict provider-cap reservations.

The repository is bound to the caller-owned transaction.  A projection row is
locked by their complete subject unique key when present. Missing rows use an idempotent upsert
before their current locking read, serializing first creation without repeated inserts.

供应商 cap 预留的 SQL 持久化实现。

仓储绑定调用方事务。已有投影行统一按完整 subject 唯一键当前读加锁；缺失时经 MySQL 幂等 upsert
创建后加锁，避免重复插入扩大索引锁范围，同时防止首次预留与后续预留并发超卖。
"""

# 模块说明：实现 provider_cap_repository 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 批量读取只接收当前事务已加载的策略行，不额外缓存策略或扩展读取范围。
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence

# 装配 asynccontextmanager 依赖，使 provider_cap_repository 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 replace 依赖，使 provider_cap_repository 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime 依赖，使 provider_cap_repository 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 provider_cap_repository 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any, cast 依赖，使 provider_cap_repository 使用标准接口完成其职责
from typing import Any, cast

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import insert as mysql_insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import CursorResult

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaCycle

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    ProviderUsageCapPolicy as ProviderUsageCapPolicyModel,
)

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    ProviderUsageCapPolicyLine as ProviderUsageCapPolicyLineModel,
)

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    ProviderUsageCapProjection as ProviderUsageCapProjectionModel,
)

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    ProviderUsageCapReservation as ProviderUsageCapReservationModel,
)

# 复用共享边界 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import (
    PointedProviderCapExceededError,
    PolicyScope,
    PolicyStatus,
    ProviderCapConflictError,
    ProviderCapExceededError,
    ProviderCapLine,
    ProviderCapPolicy,
    ProviderCapProjection,
    ProviderCapReservation,
    ReservationStatus,
    ReserveProviderCapCommand,
    reservation_boundary,
)


# 业务意图：将 tz-aware 时间转为数据库 UTC naive。
def _db_time(value: datetime) -> datetime:
    """将 tz-aware 时间转为数据库 UTC naive。

    Args:
        value: 必须带时区的 datetime。

    Returns:
        去掉 tzinfo 的 UTC 时间。
    """
    # 数据库列按 UTC naive 保存；没有时区的输入无法安全换算，必须在边界处拒绝。
    if value.tzinfo is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("provider cap datetime must be timezone-aware")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC).replace(tzinfo=None)


# 业务意图：将库内 naive/aware 时间提升为 UTC aware。
def _utc_time(value: datetime) -> datetime:
    """将库内 naive/aware 时间提升为 UTC aware。

    Args:
        value: 数据库读出的 datetime。

    Returns:
        UTC timezone-aware datetime。
    """
    # 数据库通常返回 naive UTC，已有时区的值则统一换算到 UTC，保证领域对象只看到 aware 时间。
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# 控制单次 IN 参数规模；该数量是策略 ID 上限，不代表明细字节或请求容量预算。
_POLICY_BATCH_SIZE = 500


# 单条与批量读取共用原有字段转换和领域校验，不跳过未被最终选中的坏策略。
def _policy_from_rows(
    row: ProviderUsageCapPolicyModel, lines: Sequence[ProviderUsageCapPolicyLineModel]
) -> ProviderCapPolicy:
    """将策略及已按供应商排序的明细还原为不可变领域快照。"""
    # 保留枚举、身份、周期、发布信息的原转换次序，让领域模型继续检查完整性。
    return ProviderCapPolicy(
        id=int(row.id),
        enterprise_id=int(row.enterprise_id),
        scope_type=PolicyScope(row.scope_type),
        scope_id=int(row.scope_id),
        version_no=int(row.version_no),
        status=PolicyStatus(row.status),
        effective_from_cycle_key=row.effective_from_cycle_key,
        effective_to_cycle_key=row.effective_to_cycle_key,
        # 空明细仍传空元组；不在读取优化中添加发布入口之外的新校验。
        lines=tuple(ProviderCapLine(int(line.provider_id), Decimal(line.ratio)) for line in lines),
        checksum=row.checksum,
        # NULL 审批人与发布时间沿用原表示，由策略状态决定是否合法。
        approved_by_user_id=(int(row.approved_by_user_id) if row.approved_by_user_id is not None else None),
        published_at=(_utc_time(row.published_at) if row.published_at is not None else None),
    )


# 业务意图：使用数据库分配 ID 的 MySQL provider-cap 仓储。
class SqlAlchemyProviderCapRepository:
    """使用数据库分配 ID 的 MySQL provider-cap 仓储。

    所有方法复用调用方持有的 AsyncSession 和事务；guard 通过投影行的 FOR UPDATE
    将同一 enterprise/access key/cycle/provider 维度的修改串行化。
    """

    # 业务意图：绑定调用方 AsyncSession。
    def __init__(self, session: AsyncSession) -> None:
        """绑定调用方 AsyncSession。

        Args:
            session: 异步会话；必须已由上层管理事务。
        """
        # 仓储依赖异步会话的 execute/flush/锁语义；错误类型的对象不能安全执行持久化。
        if not isinstance(session, AsyncSession):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise TypeError("session must be an AsyncSession")
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session
        # Only reserve's savepoint may probe missing identities without acquiring an RR gap lock.
        self._reservation_probe = False

    async def reserve_atomically(
        self,
        command: ReserveProviderCapCommand,
        operation: Callable[[ReserveProviderCapCommand], Awaitable[ProviderCapReservation]],
    ) -> ProviderCapReservation:
        """Arbitrate unique reservation identities while retaining caller-owned transactions."""
        # Keep caller flush failures outside the recovery scope and restore normal locking on every exit.
        await self._session.flush()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 使用独立 savepoint 隔离局部失败，外层事务仍负责最终提交或回滚
            async with self._session.begin_nested():
                # 保存 self._reservation_probe 的阶段状态，供 reserve_atomically 后续判断与输出复用
                self._reservation_probe = True
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 将 operation、command 交还调用方，作为 reserve_atomically 的处理结果
                    return await operation(command)
                # 无论前面成功或失败，均执行此处的最终收尾
                finally:
                    # 保存 self._reservation_probe 的阶段状态，供 reserve_atomically 后续判断与输出复用
                    self._reservation_probe = False
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (ProviderCapConflictError, ProviderCapExceededError, PointedProviderCapExceededError) as error:
            # Recover only a duplicate INSERT or a full cap caused by an older RR read view, never a deadlock.
            cause = error.__cause__
            # 保存 duplicate 的阶段状态，供 reserve_atomically 后续判断与输出复用
            duplicate = isinstance(cause, IntegrityError) and getattr(cause.orig, "args", (None,))[0] == 1062
            # 经 isinstance 取得 exhausted，供 reserve_atomically 后续步骤使用
            exhausted = isinstance(error, (ProviderCapExceededError, PointedProviderCapExceededError))
            # 用 duplicate、exhausted 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not (duplicate or exhausted):
                # 终止 reserve_atomically 此条失败路径，将异常交给调用方决定后续处理
                raise
            # The savepoint rolled back any speculative writes; current read validates the complete payload.
            existing = await self.reservation(command)
            # 用 existing 守住此处前置约束，不满足合法路径时立即拒绝继续
            if existing is None:
                # 终止 reserve_atomically 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 将 existing 交还调用方，作为 reserve_atomically 的处理结果
            return existing

    # 业务意图：确保投影行存在后对其加行锁，形成串行临界区。
    @asynccontextmanager
    async def guard(
        self,
        key: tuple[int, int, int, int],
        *,
        regular_cap_quota_eq: Decimal,
        effective_cap_quota_eq: Decimal,
        policy_mode: str = "configured",
    ) -> AsyncIterator[ProviderCapProjection | None]:
        """确保投影行存在后对其加行锁，形成串行临界区。

        已有投影先无锁探测 ID，再按完整 subject 唯一键 FOR UPDATE 当前读；仅缺失或旧快照不可见时
        使用 MySQL INSERT ... ON DUPLICATE KEY 幂等创建，再锁定维度唯一行。

        Args:
            key: (enterprise_id, access_key_id, quota_cycle_id, provider_id)。
            regular_cap_quota_eq: 常规 cap。
            effective_cap_quota_eq: 含豁免后的有效 cap。

        Yields:
            当前读取得的投影快照；仅用于本次临界区中的一次原子读改写。

        Raises:
            ProviderCapConflictError: 幂等 upsert 后仍未能读到应锁定的投影行。
        """
        # 准备 (enterprise_id, access_key_id, quota_cycle_id, provider_id)，作为当前流程的中间状态或输出数据。
        enterprise_id, access_key_id, quota_cycle_id, provider_id = key
        # Probe identity without taking a missing-key gap; existing projections need no duplicate INSERT.
        identity = (
            ProviderUsageCapProjectionModel.enterprise_id == enterprise_id,
            ProviderUsageCapProjectionModel.access_key_id == access_key_id,
            ProviderUsageCapProjectionModel.quota_cycle_id == quota_cycle_id,
            ProviderUsageCapProjectionModel.provider_id == provider_id,
        )
        # 异步调用完成后保留 row_id，供 guard 后续步骤使用
        row_id = await self._session.scalar(select(ProviderUsageCapProjectionModel.id).where(*identity))
        # 依据 row_id 区分处理路径，保证 guard 只执行适用分支
        if row_id is None:
            # A stale RR miss and genuine first creation both retain the unique-key upsert arbitration.
            table = cast(Table, ProviderUsageCapProjectionModel.__table__)
            # 经 mysql_insert(…).values 取得 statement，供 guard 后续步骤使用
            statement = mysql_insert(table).values(
                enterprise_id=enterprise_id,
                access_key_id=access_key_id,
                quota_cycle_id=quota_cycle_id,
                provider_id=provider_id,
                settled_quota_eq=Decimal("0"),
                inflight_quota_eq=Decimal("0"),
                regular_cap_quota_eq=regular_cap_quota_eq,
                effective_cap_quota_eq=effective_cap_quota_eq,
                policy_mode=policy_mode,
                version=1,
            )
            # 等待 self._session.execute 完成 guard 此阶段的边界操作
            await self._session.execute(statement.on_duplicate_key_update(id=table.c.id))
        # All projection writers lock the complete subject unique key before its clustered record.
        # Mixing a primary-key guard with subject-key dispatch/heartbeat reads creates a same-row lock inversion.
        locked = select(ProviderUsageCapProjectionModel).where(*identity)
        # 按查询约定提取 row，让后续逻辑区分空结果和实际记录
        row = (
            await self._session.execute(locked.with_for_update().execution_options(populate_existing=True))
        ).scalar_one_or_none()
        # upsert 与 FOR UPDATE 应保证行存在；缺行表示锁前置条件失效，不能放行未受保护的临界区。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ProviderCapConflictError("provider cap projection guard could not be acquired")
        # 直接交付刚锁定的不可变快照，避免服务紧接着重复查询；不在仓储或会话上缓存余额。
        # 调用方事务仍持有完整 subject 唯一键锁，提交或回滚才会释放。
        yield self._projection(row)

    # 业务意图：读取命令对应的 cap 投影。
    async def projection(self, command: ReserveProviderCapCommand) -> ProviderCapProjection | None:
        """读取命令对应的 cap 投影。

        Args:
            command: 预留命令（提供维度键）。

        Returns:
            投影或 None。
        """
        # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
        row = (
            await self._session.execute(
                select(ProviderUsageCapProjectionModel)
                .where(
                    ProviderUsageCapProjectionModel.enterprise_id == command.enterprise_id,
                    ProviderUsageCapProjectionModel.access_key_id == command.access_key_id,
                    ProviderUsageCapProjectionModel.quota_cycle_id == command.quota_cycle_id,
                    ProviderUsageCapProjectionModel.provider_id == command.provider_id,
                )
                .with_for_update()
                # Refresh mutable amounts even when this session has an older ORM identity-map entry.
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        # 找到行才有领域投影可转换；未找到时按查询契约返回 None，不创建隐式投影。
        return self._projection(row) if row is not None else None

    # 业务意图：带 version 栅栏更新投影金额。
    async def save_projection(self, projection: ProviderCapProjection) -> None:
        """带 version 栅栏更新投影金额。

        Args:
            projection: 新投影快照。

        Raises:
            ProviderCapConflictError: 版本不匹配。
        """
        # 准备 expected_version，作为当前流程的中间状态或输出数据。
        expected_version = projection.version - 1
        # 调用 cast 获取 result，供后续业务分支继续处理。
        result = cast(
            CursorResult[Any],
            await self._session.execute(
                update(ProviderUsageCapProjectionModel)
                .where(
                    ProviderUsageCapProjectionModel.enterprise_id == projection.enterprise_id,
                    ProviderUsageCapProjectionModel.access_key_id == projection.access_key_id,
                    ProviderUsageCapProjectionModel.quota_cycle_id == projection.quota_cycle_id,
                    ProviderUsageCapProjectionModel.provider_id == projection.provider_id,
                    ProviderUsageCapProjectionModel.version == expected_version,
                )
                .values(
                    settled_quota_eq=projection.settled_quota_eq,
                    inflight_quota_eq=projection.inflight_quota_eq,
                    regular_cap_quota_eq=projection.regular_cap_quota_eq,
                    effective_cap_quota_eq=projection.effective_cap_quota_eq,
                    policy_mode=projection.policy_mode,
                    version=projection.version,
                )
            ),
        )
        # rowcount 必须恰好为 1，才能证明旧 version 与维度键同时匹配并完成一次更新。
        if result.rowcount != 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ProviderCapConflictError("provider cap projection version fence rejected save")

    # 业务意图：按 request_id+attempt_no 幂等键加载预留。
    async def reservation(self, command: ReserveProviderCapCommand) -> ProviderCapReservation | None:
        """按 request_id+attempt_no 幂等键加载预留。

        Args:
            command: 预留命令。

        Returns:
            预留或 None。
        """
        # Savepoint-protected insertion arbitrates missing keys; locking their gap would deadlock independent keys.
        statement = select(ProviderUsageCapReservationModel).where(
            ProviderUsageCapReservationModel.enterprise_id == command.enterprise_id,
            ProviderUsageCapReservationModel.request_id == command.request_id,
            ProviderUsageCapReservationModel.attempt_no == command.attempt_no,
            ProviderUsageCapReservationModel.provider_id == command.provider_id,
        )
        # 依据 self._reservation_probe 区分处理路径，保证 reservation 只执行适用分支
        if not self._reservation_probe:
            # 经 statement.with_for_update(…).execution_options 取得 statement，供 reservation 后续步骤使用
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 按查询约定提取 row，让后续逻辑区分空结果和实际记录
        row = (await self._session.execute(statement)).scalar_one_or_none()
        # 没有对应幂等键时返回 None，让上层进入首次预留分支。
        if row is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # An existing snapshot supplies a primary key, so refresh and lock that record without an absent-key gap.
        if self._reservation_probe:
            # 按查询约定提取 row，让后续逻辑区分空结果和实际记录
            row = (
                await self._session.execute(
                    select(ProviderUsageCapReservationModel)
                    .where(
                        ProviderUsageCapReservationModel.id == row.id,
                        ProviderUsageCapReservationModel.enterprise_id == command.enterprise_id,
                    )
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).scalar_one()
        # 调用 _reservation 获取 reservation，供后续业务分支继续处理。
        reservation = await self._reservation(row)
        # pointed_provider 不属于持久化快照的身份差异；除此之外命令必须完全一致，防止复用错误请求。
        if reservation.command != replace(command, pointed_provider=False):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ProviderCapConflictError("idempotent reservation payload changed")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return replace(reservation, command=command)

    # 业务意图：插入新预留或按 version 更新已有预留。
    async def save_reservation(self, reservation: ProviderCapReservation) -> ProviderCapReservation:
        """插入新预留或按 version 更新已有预留。

        Args:
            reservation: 领域预留对象。

        Returns:
            持久化后的预留（含数据库分配的 id）。

        Raises:
            ProviderCapConflictError: 唯一键冲突或 version 栅栏失败。
        """
        # 没有数据库 ID 表示首次插入；已有 ID 则必须走带旧 version 的更新路径。
        if reservation.id is None:
            # 准备 command，作为当前流程的中间状态或输出数据。
            command = reservation.command
            # 调用 ProviderUsageCapReservationModel 获取 row，供后续业务分支继续处理。
            row = ProviderUsageCapReservationModel(
                enterprise_id=command.enterprise_id,
                access_key_id=command.access_key_id,
                quota_cycle_id=command.quota_cycle_id,
                provider_id=command.provider_id,
                request_id=command.request_id,
                attempt_no=command.attempt_no,
                policy_id=command.policy.id if command.policy else None,
                policy_mode=command.policy_mode,
                policy_checksum=str(command.policy.checksum) if command.policy else None,
                ratio_snapshot=reservation.ratio_snapshot,
                cycle_issued_quota_eq_snapshot=command.cycle_issued_quota_eq,
                cycle_exemption_quota_eq_snapshot=command.cycle_exemption_quota_eq,
                regular_cap_quota_eq_snapshot=reservation.regular_cap_quota_eq_snapshot,
                effective_cap_quota_eq_snapshot=reservation.effective_cap_quota_eq_snapshot,
                authorized_quota_eq=reservation.authorized_quota_eq,
                settled_quota_eq=reservation.settled_quota_eq,
                released_quota_eq=reservation.released_quota_eq,
                overrun_quota_eq=reservation.overrun_quota_eq,
                candidate_exempt_quota_eq=reservation.candidate_exempt_quota_eq,
                status=reservation.status.value,
                expires_at=_db_time(command.expires_at),
                version=reservation.version,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self._session.add(row)
            # flush 负责触发唯一键检查并回填数据库 ID；这里只把数据库冲突转换为领域冲突。
            try:
                # 调用 flush 完成当前阶段的外部交互或状态处理。
                await self._session.flush()
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except IntegrityError as error:
                # 保留原 IntegrityError 作为 cause，向上层暴露稳定的 provider-cap 冲突类型。
                raise ProviderCapConflictError("provider cap reservation insert conflict") from error
            # 插入成功后把数据库分配的主键带回不可变领域对象，供后续 settle/release 使用。
            return replace(reservation, id=int(row.id))
        # 调用 cast 获取 result，供后续业务分支继续处理。
        result = cast(
            CursorResult[Any],
            await self._session.execute(
                update(ProviderUsageCapReservationModel)
                .where(
                    ProviderUsageCapReservationModel.id == reservation.id,
                    ProviderUsageCapReservationModel.enterprise_id == reservation.command.enterprise_id,
                    ProviderUsageCapReservationModel.version == reservation.version - 1,
                )
                .values(
                    settled_quota_eq=reservation.settled_quota_eq,
                    released_quota_eq=reservation.released_quota_eq,
                    overrun_quota_eq=reservation.overrun_quota_eq,
                    candidate_exempt_quota_eq=reservation.candidate_exempt_quota_eq,
                    status=reservation.status.value,
                    version=reservation.version,
                )
            ),
        )
        # 更新必须命中唯一的一行和 reservation.version - 1，否则说明并发版本已变化或行已缺失。
        if result.rowcount != 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ProviderCapConflictError("provider cap reservation version fence rejected save")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return reservation

    # 业务意图：按主键 FOR UPDATE 加载预留。
    async def reservation_by_id(self, reservation_id: int) -> ProviderCapReservation | None:
        """按主键 FOR UPDATE 加载预留。

        Args:
            reservation_id: 预留 ID。

        Returns:
            预留或 None。
        """
        # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
        row = (
            await self._session.execute(
                select(ProviderUsageCapReservationModel)
                .where(ProviderUsageCapReservationModel.id == reservation_id)
                .with_for_update()
                # 生命周期复用的是本次加锁后的状态，不能沿用会话中旧的 ORM 身份映射。
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        # 主键命中时还原完整领域对象；没有该行则保留 None，让上层统一处理缺失。
        return await self._reservation(row) if row is not None else None

    # 业务意图：加载完整不可变策略快照，供预留生命周期组合使用。
    async def policy_by_id(self, policy_id: int) -> ProviderCapPolicy:
        """加载完整不可变策略快照，供预留生命周期组合使用。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._policy(policy_id)

    # 网关已取得父策略集合；只合并明细往返，保留同一事务及企业过滤会话。
    async def policies_from_rows(self, rows: Sequence[ProviderUsageCapPolicyModel]) -> tuple[ProviderCapPolicy, ...]:
        """分批加载已读取策略的明细，按传入顺序还原全部策略快照。"""
        # 空集合不查询明细；结果只保存领域快照，不跨调用持有 ORM 明细。
        policies: list[ProviderCapPolicy] = []
        # 分批限制参数及暂存的原始明细，保持父行顺序而不重新筛选策略集合。
        for offset in range(0, len(rows), _POLICY_BATCH_SIZE):
            # 保存 batch 的阶段状态，供 policies_from_rows 后续判断与输出复用
            batch = rows[offset : offset + _POLICY_BATCH_SIZE]
            # 按此处筛选与映射规则准备 grouped，限定后续处理的数据范围
            grouped: dict[int, list[ProviderUsageCapPolicyLineModel]] = {int(row.id): [] for row in batch}
            # 沿用 ORM execute 的企业过滤和 autoflush；组内供应商顺序与单条查询相同。
            lines = (
                (
                    await self._session.execute(
                        select(ProviderUsageCapPolicyLineModel)
                        .where(ProviderUsageCapPolicyLineModel.policy_id.in_(grouped))
                        .order_by(
                            ProviderUsageCapPolicyLineModel.policy_id, ProviderUsageCapPolicyLineModel.provider_id
                        )
                    )
                )
                .scalars()
                .all()
            )
            # 先分组原始 ORM 行，后按父策略逐条转换，避免后面的坏明细抢先抛错。
            for line in lines:
                # 通过 grouped[索引].append 维护 policies_from_rows 的阶段集合，使后续成员处理基于最新状态
                grouped[int(line.policy_id)].append(line)
            # 通过 policies.extend 维护 policies_from_rows 的阶段集合，使后续成员处理基于最新状态
            policies.extend(_policy_from_rows(row, grouped[int(row.id)]) for row in batch)
            # 进入下一批的异步查询前释放本批集合，领域结果不引用 ORM 对象。
            del lines, grouped
        # 仍返回全部策略；最终覆盖、周期与最高版本判断由原 resolve_policy 执行。
        return tuple(policies)

    # 业务意图：将 ORM 行还原为领域 ProviderCapReservation。
    async def _reservation(self, row: ProviderUsageCapReservationModel) -> ProviderCapReservation:
        """将 ORM 行还原为领域 ProviderCapReservation。

        预留行只保存策略和周期 ID；还原时重新加载对应快照，保证命令字段和领域
        状态使用同一套枚举、金额和时间规范化规则。
        """
        # 调用 _policy 获取 policy，供后续业务分支继续处理。
        if row.policy_mode == "configured":
            # 用 row.policy_id 守住此处前置约束，不满足合法路径时立即拒绝继续
            if row.policy_id is None:
                # 终止 _reservation 此条失败路径，将异常交给调用方决定后续处理
                raise ProviderCapConflictError("configured cap policy identity is missing")
            # 异步调用完成后保留 policy，供 _reservation 后续步骤使用
            policy = await self._policy(row.policy_id)
            # 用 policy.checksum、row.policy_checksum 守住此处前置约束，不满足合法路径时立即拒绝继续
            if policy.checksum != row.policy_checksum:
                # 终止 _reservation 此条失败路径，将异常交给调用方决定后续处理
                raise ProviderCapConflictError("configured cap policy checksum changed")
        # 依据 row.policy_mode、row.policy_id、row.policy_checksum 区分处理路径，保证 _reservation 只执行适用分支
        elif row.policy_mode == "default_key_quota" and row.policy_id is None and row.policy_checksum is None:
            # 保存 policy 的阶段状态，供 _reservation 后续判断与输出复用
            policy = None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 终止 _reservation 此条失败路径，将异常交给调用方决定后续处理
            raise ProviderCapConflictError("provider cap policy mode is invalid")
        # 调用 get 获取 cycle，供后续业务分支继续处理。
        cycle = await self._session.get(QuotaCycle, int(row.quota_cycle_id))
        # 预留必须能找到其周期以恢复 cycle_key；关联缺失时继续构造命令会掩盖数据完整性问题。
        if cycle is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ProviderCapConflictError("provider cap reservation cycle is missing")
        # 调用 ReserveProviderCapCommand 获取 command，供后续业务分支继续处理。
        command = ReserveProviderCapCommand(
            enterprise_id=int(row.enterprise_id),
            access_key_id=int(row.access_key_id),
            quota_cycle_id=int(row.quota_cycle_id),
            cycle_key=reservation_boundary(
                _utc_time(cycle.period_start), policy, issuance=cycle.cycle_key.startswith("issuance:")
            ),
            provider_id=int(row.provider_id),
            request_id=row.request_id,
            attempt_no=int(row.attempt_no),
            policy=policy,
            cycle_issued_quota_eq=Decimal(row.cycle_issued_quota_eq_snapshot),
            cycle_exemption_quota_eq=Decimal(row.cycle_exemption_quota_eq_snapshot),
            authorized_quota_eq=Decimal(row.authorized_quota_eq),
            expires_at=_utc_time(row.expires_at),
            default_overdraft_quota_eq=(
                max(
                    Decimal(row.effective_cap_quota_eq_snapshot) - Decimal(row.cycle_issued_quota_eq_snapshot),
                    Decimal("0"),
                )
                if policy is None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else Decimal("0")
            ),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ProviderCapReservation(
            id=int(row.id),
            command=command,
            ratio_snapshot=Decimal(row.ratio_snapshot),
            regular_cap_quota_eq_snapshot=Decimal(row.regular_cap_quota_eq_snapshot),
            effective_cap_quota_eq_snapshot=Decimal(row.effective_cap_quota_eq_snapshot),
            authorized_quota_eq=Decimal(row.authorized_quota_eq),
            settled_quota_eq=Decimal(row.settled_quota_eq),
            released_quota_eq=Decimal(row.released_quota_eq),
            overrun_quota_eq=Decimal(row.overrun_quota_eq),
            candidate_exempt_quota_eq=Decimal(row.candidate_exempt_quota_eq),
            status=ReservationStatus(row.status),
            version=int(row.version),
        )

    # 业务意图：加载策略及其 lines，组装不可变 ProviderCapPolicy。
    async def _policy(self, policy_id: int) -> ProviderCapPolicy:
        """加载策略及其 lines，组装不可变 ProviderCapPolicy。

        lines 已按 provider_id 排序读取，返回值保持稳定顺序；发布元数据中的可选
        approved_by_user_id 与 published_at 缺失时分别还原为 None。
        """
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await self._session.get(ProviderUsageCapPolicyModel, policy_id)
        # 预留依赖策略快照；找不到策略时无法校验 ratio 和生命周期，必须报告冲突。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ProviderCapConflictError("provider cap policy is missing")
        # 调用 all 获取 lines，供后续业务分支继续处理。
        lines = (
            (
                await self._session.execute(
                    select(ProviderUsageCapPolicyLineModel)
                    .where(ProviderUsageCapPolicyLineModel.policy_id == policy_id)
                    .order_by(ProviderUsageCapPolicyLineModel.provider_id)
                )
            )
            .scalars()
            .all()
        )
        # 单条生命周期读取继续使用原查询，只共享完整领域转换与校验。
        return _policy_from_rows(row, lines)

    # 业务意图：将 ORM 投影行的数据库数值转换为领域 ProviderCapProjection。
    @staticmethod
    def _projection(row: ProviderUsageCapProjectionModel) -> ProviderCapProjection:
        """将 ORM 投影行的数据库数值转换为领域 ProviderCapProjection。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ProviderCapProjection(
            enterprise_id=int(row.enterprise_id),
            access_key_id=int(row.access_key_id),
            quota_cycle_id=int(row.quota_cycle_id),
            provider_id=int(row.provider_id),
            settled_quota_eq=Decimal(row.settled_quota_eq),
            inflight_quota_eq=Decimal(row.inflight_quota_eq),
            regular_cap_quota_eq=Decimal(row.regular_cap_quota_eq),
            effective_cap_quota_eq=Decimal(row.effective_cap_quota_eq),
            version=int(row.version),
            policy_mode=row.policy_mode,
        )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["SqlAlchemyProviderCapRepository"]
