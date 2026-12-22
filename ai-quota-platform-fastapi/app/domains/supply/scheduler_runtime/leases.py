"""Distributed provider-account concurrency leases with persistent audit facts.

The slot backend is authoritative for cross-process concurrency and therefore
fails closed.  The database repository records acquisition, heartbeat, release,
and crash/TTL recovery in the caller-owned unit of work.  Neither component in
this module commits or rolls back that unit of work.

（中文补充）租约生命周期与不变式：
- acquired -> renewed -> released / expired。获取=槽位后端成功+数据库落一条
  审计记录；续期=槽位与数据库双双顺延 expires_at 并递增版本；释放=槽位删除+
  数据库写 released_at；超时回收=无心跳越过 expires_at，由 recover 标记
  released_at（回收时刻）。
- 不变式：任意时刻“活跃租约数 <= max_concurrency”；已释放/已过期的租约
  不允许再续期（“复活”被禁）；每次跳转都是版本围栏写，围栏失败即代表
  存在并发竞争者，本请求必须放弃该租约。
- 失败回退：槽位后端不可用一律 fail-closed；获取后数据库写入失败会尽力
  回滚槽位，实在失败则依赖槽位 TTL 自动过期兜底。
"""

# 模块说明：实现 leases 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 AsyncIterator, Mapping 依赖，使 leases 使用标准接口完成其职责
from collections.abc import AsyncIterator, Mapping

# 装配 asynccontextmanager 依赖，使 leases 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 UTC, datetime 依赖，使 leases 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any, cast 依赖，使 leases 使用标准接口完成其职责
from typing import Any, cast

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, insert, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import CursorResult

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountLease

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    AccountLeaseBackendUnavailableError,
    AccountLeaseCapacityError,
    AccountLeaseConflictError,
    AccountLeaseFenceError,
    AccountLeaseGrant,
    AccountLeaseRecord,
    AccountLeaseRepository,
    AccountLeaseSlotBackend,
    AccountLeaseSlotClaim,
    AcquireAccountLeaseCommand,
    utc_datetime,
)


# 调用 cast 获取 _LEASES，供后续业务分支继续处理。
_LEASES = cast(Table, AccountLease.__table__)


# 业务意图：将带时区时间转换为数据库列使用的无时区 UTC 时间。
def _db_datetime(value: datetime) -> datetime:
    """将带时区时间转换为数据库列使用的无时区 UTC 时间。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return utc_datetime(value, "database datetime").replace(tzinfo=None)


# 业务意图：将数据库读出的可选时间恢复为带 UTC 时区的时间。
def _utc_datetime(value: datetime | None) -> datetime | None:
    """将数据库读出的可选时间恢复为带 UTC 时区的时间。"""

    # None 表示该生命周期事实尚未发生，不能用默认时间替代。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 根据 value.tzinfo is None 选择对应业务分支。
    if value.tzinfo is None:
        # 当前数据库列按 UTC 保存但无时区信息，读回时按 UTC 解释。
        return value.replace(tzinfo=UTC)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC)


# 业务意图：读取必填租约时间，缺失时转换为租约冲突错误。
def _required_utc(value: datetime | None, field_name: str) -> datetime:
    """读取必填租约时间，缺失时转换为租约冲突错误。"""

    # 调用 _utc_datetime 获取 result，供后续业务分支继续处理。
    result = _utc_datetime(value)
    # 获取和过期时间缺失会破坏租约生命周期，不能继续构造审计记录。
    if result is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountLeaseConflictError(f"{field_name} is missing")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：把数据库映射行转换为经过领域校验的租约记录。
def _lease_record(row: Mapping[str, Any]) -> AccountLeaseRecord:
    """把数据库映射行转换为经过领域校验的租约记录。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AccountLeaseRecord(
        id=int(row["id"]),
        lease_id=str(row["lease_id"]),
        enterprise_id=(int(row["enterprise_id"]) if row.get("enterprise_id") is not None else None),
        scope_key=str(row["scope_key"]),
        account_id=int(row["account_id"]),
        request_id=str(row["request_id"]),
        attempt_no=int(row["attempt_no"]),
        acquired_at=_required_utc(row.get("acquired_at"), "acquired_at"),
        expires_at=_required_utc(row.get("expires_at"), "expires_at"),
        heartbeat_at=_utc_datetime(row.get("heartbeat_at")),
        released_at=_utc_datetime(row.get("released_at")),
        version=int(row["version"]),
    )


# 业务意图：绑定外部工作单元的 SQLAlchemy Core 租约审计持久化实现。
class SqlAlchemyAccountLeaseRepository:
    """绑定外部工作单元的 SQLAlchemy Core 租约审计持久化实现。"""

    # 业务意图：保存调用方会话；此仓储不自行提交或回滚事务。
    def __init__(self, session: AsyncSession) -> None:
        """保存调用方会话；此仓储不自行提交或回滚事务。"""

        # 租约状态变更需要异步会话，错误类型在入口处尽早暴露。
        if not isinstance(session, AsyncSession):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise TypeError("session must be an AsyncSession")
        # 准备 self.session，作为当前流程的中间状态或输出数据。
        self.session = session

    # 业务意图：提供调用方事务使用的租约临界区入口。
    @asynccontextmanager
    async def lease_guard(self) -> AsyncIterator[None]:
        """提供调用方事务使用的租约临界区入口。"""

        # 事务边界由上层工作单元控制，此上下文管理器只保持统一的仓储接口。
        yield

    # 业务意图：按请求和尝试读取租约，可选地锁定行供幂等写入使用。
    async def get_attempt_lease(
        self,
        *,
        scope_key: str,
        request_id: str,
        attempt_no: int,
        for_update: bool,
    ) -> AccountLeaseRecord | None:
        """按请求和尝试读取租约，可选地锁定行供幂等写入使用。"""

        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(_LEASES).where(
            _LEASES.c.scope_key == scope_key,
            _LEASES.c.request_id == request_id,
            _LEASES.c.attempt_no == attempt_no,
        )
        # 只有后续要比较版本或写状态时才请求行锁，普通查询不扩大并发影响。
        if for_update:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 调用 execute 获取 result，供后续业务分支继续处理。
        result = await self.session.execute(statement)
        # 调用 one_or_none 获取 row，供后续业务分支继续处理。
        row = result.mappings().one_or_none()
        # 找不到记录返回 None；找到时统一转成领域时间和版本表示。
        return _lease_record(dict(row)) if row is not None else None

    # 业务意图：按作用域和 lease_id 读取租约，可选地锁定行。
    async def get_lease(
        self,
        *,
        scope_key: str,
        lease_id: str,
        for_update: bool,
    ) -> AccountLeaseRecord | None:
        """按作用域和 lease_id 读取租约，可选地锁定行。"""

        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(_LEASES).where(
            _LEASES.c.scope_key == scope_key,
            _LEASES.c.lease_id == lease_id,
        )
        # 心跳、释放和恢复需要锁住当前记录，避免并发读取后使用旧版本。
        if for_update:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 调用 execute 获取 result，供后续业务分支继续处理。
        result = await self.session.execute(statement)
        # 调用 one_or_none 获取 row，供后续业务分支继续处理。
        row = result.mappings().one_or_none()
        # 记录不存在时返回 None，由上层区分首次写入和围栏失败。
        return _lease_record(dict(row)) if row is not None else None

    async def acquire_attempt(self, command: AcquireAccountLeaseCommand) -> tuple[AccountLeaseRecord, bool]:
        """Arbitrate a new attempt by its unique constraint without locking an absent key gap."""
        # A nonlocking probe avoids compatible gap locks turning into an INSERT deadlock across new requests.
        existing = await self.get_attempt_lease(
            scope_key=command.scope_key, request_id=command.request_id, attempt_no=command.attempt_no, for_update=False
        )
        # 依据 existing 区分处理路径，保证 acquire_attempt 只执行适用分支
        if existing is not None:
            # Existing rows require a current read so concurrent release/heartbeat remains visible under RR.
            current = await self.get_attempt_lease(
                scope_key=command.scope_key,
                request_id=command.request_id,
                attempt_no=command.attempt_no,
                for_update=True,
            )
            # 用 current 守住此处前置约束，不满足合法路径时立即拒绝继续
            if current is None:
                # 终止 acquire_attempt 此条失败路径，将异常交给调用方决定后续处理
                raise AccountLeaseConflictError("existing lease disappeared during acquisition")
            # 将 current 交还调用方，作为 acquire_attempt 的处理结果
            return current, True
        # Flush caller-owned pending state outside duplicate recovery; begin_nested otherwise flushes it implicitly.
        await self.session.flush()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # The savepoint isolates the attempted INSERT without committing or rolling back the caller's unit of work.
            async with self.session.begin_nested():
                # 将 self.insert_lease、command 交还调用方，作为 acquire_attempt 的处理结果
                return await self.insert_lease(command), False
        # 捕获此处列出的异常，按该分支的规则处理失败
        except IntegrityError as error:
            # A stale RR snapshot can miss a committed row; only MySQL's explicit duplicate-key failure permits replay.
            if getattr(error.orig, "args", (None,))[0] != 1062:
                # 终止 acquire_attempt 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 异步调用完成后保留 current，供 acquire_attempt 后续步骤使用
            current = await self.get_attempt_lease(
                scope_key=command.scope_key,
                request_id=command.request_id,
                attempt_no=command.attempt_no,
                for_update=True,
            )
            # An unrelated lease_id or other unique collision must retain its original failure.
            if current is None:
                # 终止 acquire_attempt 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 将 current 交还调用方，作为 acquire_attempt 的处理结果
            return current, True

    # 业务意图：插入初始版本为 1 的租约审计记录并重新读取完整行。
    async def insert_lease(
        self,
        command: AcquireAccountLeaseCommand,
    ) -> AccountLeaseRecord:
        """插入初始版本为 1 的租约审计记录并重新读取完整行。"""

        # 写入的时间均转为无时区 UTC；scope 字段与 enterprise_id 保持一致。
        result = cast(
            CursorResult[Any],
            await self.session.execute(
                insert(_LEASES).values(
                    lease_id=command.lease_id,
                    enterprise_id=command.enterprise_id,
                    scope=("system" if command.enterprise_id is None else "enterprise"),
                    scope_key=command.scope_key,
                    account_id=command.account_id,
                    request_id=command.request_id,
                    attempt_no=command.attempt_no,
                    acquired_at=_db_datetime(command.now),
                    expires_at=_db_datetime(command.expires_at),
                    heartbeat_at=None,
                    released_at=None,
                    created_at=_db_datetime(command.now),
                    updated_at=_db_datetime(command.now),
                    version=1,
                )
            ),
        )
        # 准备 lease_id，作为当前流程的中间状态或输出数据。
        lease_id = None
        # 调用 getattr 获取 inserted_primary_key，供后续业务分支继续处理。
        inserted_primary_key = getattr(result, "inserted_primary_key", None)
        # 数据库驱动若返回主键则按主键回读，否则按作用域和 lease_id 回读。
        if inserted_primary_key:
            # 准备 lease_id，作为当前流程的中间状态或输出数据。
            lease_id = inserted_primary_key[0]
        # 根据 lease_id is not None 选择对应业务分支。
        if lease_id is not None:
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = select(_LEASES).where(_LEASES.c.id == int(lease_id))
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = select(_LEASES).where(
                _LEASES.c.scope_key == command.scope_key,
                _LEASES.c.lease_id == command.lease_id,
            )
        # 调用 execute 获取 read_result，供后续业务分支继续处理。
        read_result = await self.session.execute(statement)
        # 调用 one_or_none 获取 row，供后续业务分支继续处理。
        row = read_result.mappings().one_or_none()
        # 写入成功但无法读取记录时报告冲突，避免向上层返回不完整租约。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseConflictError("inserted lease could not be read")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _lease_record(dict(row))

    # 业务意图：按版本、未释放和未过期条件续期数据库租约。
    async def heartbeat_lease(
        self,
        *,
        record: AccountLeaseRecord,
        expected_version: int,
        now: datetime,
        expires_at: datetime,
    ) -> AccountLeaseRecord:
        """按版本、未释放和未过期条件续期数据库租约。"""

        # 调用 values 获取 statement，供后续业务分支继续处理。
        statement = (
            update(_LEASES)
            .where(
                _LEASES.c.id == record.id,
                _LEASES.c.scope_key == record.scope_key,
                _LEASES.c.lease_id == record.lease_id,
                _LEASES.c.version == expected_version,
                _LEASES.c.released_at.is_(None),
                _LEASES.c.expires_at > _db_datetime(now),
            )
            .values(
                heartbeat_at=_db_datetime(now),
                expires_at=_db_datetime(expires_at),
                updated_at=_db_datetime(now),
                version=_LEASES.c.version + 1,
            )
        )
        # 续期跳转（active -> renewed）条件：版本匹配（围栏）、未释放、
        # 未过期。WHERE 即临界区守卫——单条 UPDATE 原子执行，并发心跳/释放
        # 只有一方能命中 rowcount=1，其余抛 AccountLeaseFenceError。
        result = cast(CursorResult[Any], await self.session.execute(statement))
        # rowcount=1 表示当前版本仍有效；0 表示已释放、已过期或被并发写入推进。
        if result.rowcount != 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseFenceError("lease heartbeat row/version fence was rejected")
        # 调用 get_lease 获取 updated，供后续业务分支继续处理。
        updated = await self.get_lease(
            scope_key=record.scope_key,
            lease_id=record.lease_id,
            for_update=False,
        )
        # UPDATE 成功但回读不到记录代表事务视图异常，不能伪造续期结果。
        if updated is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseConflictError("heartbeat lease could not be read")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return updated

    # 业务意图：按版本和未释放条件写入释放时间，允许回收已过期租约。
    async def release_lease(
        self,
        *,
        record: AccountLeaseRecord,
        expected_version: int,
        now: datetime,
    ) -> AccountLeaseRecord:
        """按版本和未释放条件写入释放时间，允许回收已过期租约。"""

        # 调用 values 获取 statement，供后续业务分支继续处理。
        statement = (
            update(_LEASES)
            .where(
                _LEASES.c.id == record.id,
                _LEASES.c.scope_key == record.scope_key,
                _LEASES.c.lease_id == record.lease_id,
                _LEASES.c.version == expected_version,
                _LEASES.c.released_at.is_(None),
            )
            .values(
                released_at=_db_datetime(now),
                updated_at=_db_datetime(now),
                version=_LEASES.c.version + 1,
            )
        )
        # 释放跳转（active -> released）条件：版本匹配且尚未释放——已释放的
        # 租约不可重复释放；已过期但未回收的租约仍允许主动释放（幂等收敛）。
        # 单条 UPDATE 原子执行，rowcount=1 判定即为并发守卫。
        result = cast(CursorResult[Any], await self.session.execute(statement))
        # 只有一行命中才说明当前 grant 仍持有可释放的数据库版本。
        if result.rowcount != 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseFenceError("lease release row/version fence was rejected")
        # 调用 get_lease 获取 updated，供后续业务分支继续处理。
        updated = await self.get_lease(
            scope_key=record.scope_key,
            lease_id=record.lease_id,
            for_update=False,
        )
        # 回读失败时向上层报告冲突，避免把未确认的释放当作成功。
        if updated is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseConflictError("released lease could not be read")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return updated

    # 业务意图：锁定账户下已过期租约并逐行以 CAS 方式标记回收。
    async def recover_expired_leases(
        self,
        *,
        scope_key: str,
        account_id: int,
        now: datetime,
    ) -> tuple[AccountLeaseRecord, ...]:
        """锁定账户下已过期租约并逐行以 CAS 方式标记回收。"""

        # Find candidate identities without range locks: an empty expired interval must not block new live INSERTs.
        statement = (
            select(_LEASES)
            .where(
                _LEASES.c.scope_key == scope_key,
                _LEASES.c.account_id == account_id,
                _LEASES.c.released_at.is_(None),
                _LEASES.c.expires_at <= _db_datetime(now),
            )
            .order_by(_LEASES.c.id)
        )
        # Redis remains capacity authority; candidates not yet visible to an RR snapshot are recovered on a later pass.
        result = await self.session.execute(statement)
        # 调用 tuple 获取 expired，供后续业务分支继续处理。
        expired = tuple(_lease_record(dict(row)) for row in result.mappings().all())
        # 准备 recovered，作为当前流程的中间状态或输出数据。
        recovered: list[AccountLeaseRecord] = []
        # 按主键顺序逐条推进版本，收集实际回读到的回收记录。
        for record in expired:
            # Lock an existing primary key, then recheck current expiry instead of trusting the old candidate snapshot.
            current_result = await self.session.execute(
                select(_LEASES).where(_LEASES.c.id == record.id, _LEASES.c.scope_key == scope_key).with_for_update()
            )
            # 经 current_result.mappings(…).one_or_none 取得 current_row，供 recover_expired_leases 后续步骤使用
            current_row = current_result.mappings().one_or_none()
            # 依据 current_row 区分处理路径，保证 recover_expired_leases 只执行适用分支
            if current_row is None:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 经 _lease_record 取得 record，供 recover_expired_leases 后续步骤使用
            record = _lease_record(dict(current_row))
            # 依据 record.released_at、record.expires_at、now 区分处理路径，保证 recover_expired_leases 只执行适用分支
            if record.released_at is not None or record.expires_at > now:
                # A heartbeat or competing recovery won before this row lock; never release its newer active state.
                continue
            # 调用 cast 获取 update_result，供后续业务分支继续处理。
            update_result = cast(
                CursorResult[Any],
                await self.session.execute(
                    update(_LEASES)
                    .where(
                        _LEASES.c.id == record.id,
                        _LEASES.c.version == record.version,
                        _LEASES.c.released_at.is_(None),
                        _LEASES.c.expires_at <= _db_datetime(now),
                    )
                    .values(
                        released_at=_db_datetime(now),
                        updated_at=_db_datetime(now),
                        version=_LEASES.c.version + 1,
                    )
                ),
            )
            # rowcount 非 1 表示记录已被释放、续期或其他回收者推进。
            if update_result.rowcount != 1:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise AccountLeaseFenceError("expired lease recovery CAS conflict")
            # 调用 get_lease 获取 updated，供后续业务分支继续处理。
            updated = await self.get_lease(
                scope_key=record.scope_key,
                lease_id=record.lease_id,
                for_update=False,
            )
            # CAS 成功后必须能读到新版本，否则无法向调用方确认回收结果。
            if updated is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise AccountLeaseConflictError("recovered lease could not be read")
            # 调用 append 完成当前阶段的外部交互或状态处理。
            recovered.append(updated)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(recovered)


# 业务意图：协调 fail-closed 分布式槽位与数据库租约审计围栏。
class AccountLeaseManager:
    """协调 fail-closed 分布式槽位与数据库租约审计围栏。"""

    # 业务意图：保存租约审计仓储和可选的权威槽位后端。
    def __init__(
        self,
        repository: AccountLeaseRepository,
        *,
        slot_backend: AccountLeaseSlotBackend | None,
    ) -> None:
        """保存租约审计仓储和可选的权威槽位后端。"""

        # 准备 self._repository，作为当前流程的中间状态或输出数据。
        self._repository = repository
        # 准备 self._slot_backend，作为当前流程的中间状态或输出数据。
        self._slot_backend = slot_backend

    # 业务意图：先回收过期审计租约，再取得槽位并写入幂等审计记录。
    async def acquire(
        self,
        command: AcquireAccountLeaseCommand,
    ) -> AccountLeaseGrant:
        """先回收过期审计租约，再取得槽位并写入幂等审计记录。"""

        # 获取租约（-> acquired），两段式：
        # 阶段一（独立事务）：先回收该账户全部过期租约，归还理论上可用的并发
        # 容量，再向槽位后端申请真实槽位——槽位是跨进程容量权威，未申请到
        # 即抛 AccountLeaseCapacityError（含 retry_at），不写任何数据库记录。
        backend = self._required_backend()
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._repository.lease_guard():
            # 调用 recover_expired_leases 完成当前阶段的外部交互或状态处理。
            await self._repository.recover_expired_leases(
                scope_key=command.scope_key,
                account_id=command.account_id,
                now=command.now,
            )

        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 acquire 获取 slot_result，供后续业务分支继续处理。
            slot_result = await backend.acquire(command)
        # 后端明确报告不可用时保留原错误，让调用方 fail-closed。
        except AccountLeaseBackendUnavailableError:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 其他后端异常统一转换为不可用，避免异常类型泄露并误认为容量不足。
        except Exception as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseBackendUnavailableError("slot backend acquisition failed") from exc
        # 根据 slot_result.claim is None 选择对应业务分支。
        if slot_result.claim is None:
            # 没有 claim 表示容量已满；retry_at 由后端提供最早可再尝试时间。
            raise AccountLeaseCapacityError(slot_result.retry_at)
        # 准备 claim，作为当前流程的中间状态或输出数据。
        claim = slot_result.claim

        # 阶段二（调用方 UoW 内）：槽位已到手，再落数据库审计记录；按
        # (request_id, attempt_no) 幂等去重，重放请求直接复用已有记录。
        try:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with self._repository.lease_guard():
                # SQL first-acquire uses unique INSERT arbitration; in-memory repositories retain their guarded path.
                if isinstance(self._repository, SqlAlchemyAccountLeaseRepository):
                    # 异步调用完成后保留 (record, replayed)，供 acquire 后续步骤使用
                    record, replayed = await self._repository.acquire_attempt(command)
                    # 调用 self._validate_acquire_replay 完成 acquire 此阶段的边界操作
                    self._validate_acquire_replay(record, command)
                    # 将 AccountLeaseGrant、record、claim、replayed 交还调用方，作为 acquire 的处理结果
                    return AccountLeaseGrant(record=record, slot_claim=claim, replayed=replayed)
                # 调用 get_attempt_lease 获取 existing，供后续业务分支继续处理。
                existing = await self._repository.get_attempt_lease(
                    scope_key=command.scope_key,
                    request_id=command.request_id,
                    attempt_no=command.attempt_no,
                    for_update=True,
                )
                # 已有记录必须与本次不可变事实一致，校验通过后复用数据库记录。
                if existing is not None:
                    # 调用 _validate_acquire_replay 完成当前阶段的外部交互或状态处理。
                    self._validate_acquire_replay(
                        existing,
                        command,
                    )
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    return AccountLeaseGrant(
                        record=existing,
                        slot_claim=claim,
                        replayed=True,
                    )
                # 调用 insert_lease 获取 record，供后续业务分支继续处理。
                record = await self._repository.insert_lease(command)
                # 首次写入的记录与刚取得的槽位绑定，供后续心跳和释放携带。
                return AccountLeaseGrant(
                    record=record,
                    slot_claim=claim,
                    replayed=False,
                )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except BaseException:
            # 数据库阶段无论是业务异常、取消还是系统异常，都尝试释放已取得的槽位。
            # 回退策略：数据库写入失败时尽力释放已占槽位，避免泄漏并发容量；
            # 释放失败则依赖槽位 TTL 到期自动回收（最终兜底路径）。
            await self._best_effort_release_slot(
                backend,
                claim=claim,
                now=command.now,
            )
            # 显式终止当前流程并向上层传递可识别的错误。
            raise

    # 业务意图：校验数据库租约后续期槽位和审计记录，并返回新版本绑定。
    async def heartbeat(
        self,
        grant: AccountLeaseGrant,
        *,
        now: datetime,
        expires_at: datetime,
    ) -> AccountLeaseGrant:
        """校验数据库租约后续期槽位和审计记录，并返回新版本绑定。"""

        # 调用 utc_datetime 获取 now，供后续业务分支继续处理。
        now = utc_datetime(now, "now")
        # 调用 utc_datetime 获取 expires_at，供后续业务分支继续处理。
        expires_at = utc_datetime(expires_at, "expires_at")
        # 根据 expires_at <= now 选择对应业务分支。
        if expires_at <= now:
            # 新期限不在当前时间之后时不能形成有效租约，直接拒绝心跳。
            raise ValueError("heartbeat expiry must be later than now")
        # 调用 _required_backend 获取 backend，供后续业务分支继续处理。
        backend = self._required_backend()
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._repository.lease_guard():
            # 心跳跳转（active -> renewed）：先以行锁读取并校验数据库租约仍
            # 活跃（_validate_grant_fence），再续期槽位，最后更新数据库记录。
            # 顺序保证：若数据库已释放/过期，绝不再触碰槽位；若槽位续期成功而
            # 数据库写入失败（事务回滚），槽位 TTL 仍会到期兜底，下一轮心跳
            # 从数据库侧校验即可恢复一致。
            current = await self._repository.get_lease(
                scope_key=grant.record.scope_key,
                lease_id=grant.record.lease_id,
                for_update=True,
            )
            # 数据库围栏先于 Redis 心跳，已释放或过期的 grant 不得复活槽位。
            self._validate_grant_fence(current, grant, now=now)
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 heartbeat 获取 claim，供后续业务分支继续处理。
                claim = await backend.heartbeat(
                    claim=grant.slot_claim,
                    expected_version=grant.slot_claim.version,
                    now=now,
                    expires_at=expires_at,
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (AccountLeaseBackendUnavailableError, AccountLeaseFenceError):
                # 已定义的不可用或围栏错误保持原类型，供上层选择重试/终止。
                raise
            # 适配器异常统一转换为不可用，避免继续写数据库假装心跳成功。
            except Exception as exc:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise AccountLeaseBackendUnavailableError("slot backend heartbeat failed") from exc
            # 保证内部不变量成立，避免无效状态继续传播。
            assert current is not None
            # Redis 成功后由数据库版本围栏记录新的期限；事务提交仍由调用方负责。
            record = await self._repository.heartbeat_lease(
                record=current,
                expected_version=grant.record.version,
                now=now,
                expires_at=expires_at,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return AccountLeaseGrant(
                record=record,
                slot_claim=claim,
                replayed=False,
            )

    # 业务意图：幂等释放账户槽位并写入数据库释放时间。
    async def release(
        self,
        grant: AccountLeaseGrant,
        *,
        now: datetime,
    ) -> AccountLeaseGrant:
        """幂等释放账户槽位并写入数据库释放时间。"""

        # 调用 utc_datetime 获取 now，供后续业务分支继续处理。
        now = utc_datetime(now, "now")
        # 调用 _required_backend 获取 backend，供后续业务分支继续处理。
        backend = self._required_backend()
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._repository.lease_guard():
            # 释放跳转（active -> released）：先做重放检测——租约已被本请求
            # 释放过则幂等返回（replayed=True），不重复释放；否则校验围栏后
            # 先删槽位再写数据库 released_at。若数据库写入失败（事务回滚）而
            # 槽位已删，数据库行会因 expires_at 越过被超时回收，最终一致。
            current = await self._repository.get_lease(
                scope_key=grant.record.scope_key,
                lease_id=grant.record.lease_id,
                for_update=True,
            )
            # 已释放且版本不落后的记录视为同一请求的重放，直接返回而不重复删槽位。
            if self._is_release_replay(current, grant):
                # 保证内部不变量成立，避免无效状态继续传播。
                assert current is not None
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return AccountLeaseGrant(
                    record=current,
                    slot_claim=grant.slot_claim,
                    replayed=True,
                )
            # 调用 _validate_grant_fence 完成当前阶段的外部交互或状态处理。
            self._validate_grant_fence(current, grant, now=None)
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 release 完成当前阶段的外部交互或状态处理。
                await backend.release(
                    claim=grant.slot_claim,
                    expected_version=grant.slot_claim.version,
                    now=now,
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (AccountLeaseBackendUnavailableError, AccountLeaseFenceError):
                # 后端不可用或 claim 围栏失败时保留错误，数据库不得提前标记释放。
                raise
            # 其他适配器异常转换为不可用，避免产生未确认的释放记录。
            except Exception as exc:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise AccountLeaseBackendUnavailableError("slot backend release failed") from exc
            # 保证内部不变量成立，避免无效状态继续传播。
            assert current is not None
            # 槽位释放成功后推进数据库版本；若事务回滚，过期回收仍可处理审计行。
            record = await self._repository.release_lease(
                record=current,
                expected_version=grant.record.version,
                now=now,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return AccountLeaseGrant(
                record=record,
                slot_claim=grant.slot_claim,
                replayed=False,
            )

    # 业务意图：在仓储临界区内回收指定账户已过期的数据库租约。
    async def recover_expired(
        self,
        *,
        scope_key: str,
        account_id: int,
        now: datetime,
    ) -> tuple[AccountLeaseRecord, ...]:
        """在仓储临界区内回收指定账户已过期的数据库租约。"""

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._repository.lease_guard():
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await self._repository.recover_expired_leases(
                scope_key=scope_key,
                account_id=account_id,
                now=utc_datetime(now, "now"),
            )

    # 业务意图：返回已配置的权威槽位后端，否则以不可用错误 fail-closed。
    def _required_backend(self) -> AccountLeaseSlotBackend:
        """返回已配置的权威槽位后端，否则以不可用错误 fail-closed。"""

        # 缺少跨进程容量边界时不能退化为仅写数据库租约。
        if self._slot_backend is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseBackendUnavailableError("distributed slot backend is not configured")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._slot_backend

    # 业务意图：校验幂等重放的租约不可变字段和当前有效期。
    @staticmethod
    def _validate_acquire_replay(
        record: AccountLeaseRecord,
        command: AcquireAccountLeaseCommand,
    ) -> None:
        """校验幂等重放的租约不可变字段和当前有效期。"""

        # 任一身份、时间或释放状态变化都意味着同一尝试的事实不一致。
        if (
            record.lease_id != command.lease_id
            or record.account_id != command.account_id
            or record.enterprise_id != command.enterprise_id
            or record.acquired_at != command.now
            or record.expires_at != command.expires_at
            or record.released_at is not None
            or record.expires_at <= command.now
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseConflictError("idempotent lease attempt changed immutable facts")

    # 业务意图：校验 grant 仍对应数据库中的当前、未释放且可选未过期版本。
    @staticmethod
    def _validate_grant_fence(
        current: AccountLeaseRecord | None,
        grant: AccountLeaseGrant,
        *,
        now: datetime | None,
    ) -> None:
        """校验 grant 仍对应数据库中的当前、未释放且可选未过期版本。"""

        # now=None 用于释放：允许已过期但尚未回收的记录进入释放路径。
        if (
            current is None
            or current.id != grant.record.id
            or current.account_id != grant.record.account_id
            or current.version != grant.record.version
            or current.released_at is not None
            or (now is not None and current.expires_at <= now)
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountLeaseFenceError("lease record fence is stale or inactive")

    # 业务意图：判断数据库记录是否已经完成当前 grant 的释放，可安全幂等返回。
    @staticmethod
    def _is_release_replay(
        current: AccountLeaseRecord | None,
        grant: AccountLeaseGrant,
    ) -> bool:
        """判断数据库记录是否已经完成当前 grant 的释放，可安全幂等返回。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            current is not None
            and current.id == grant.record.id
            and current.scope_key == grant.record.scope_key
            and current.lease_id == grant.record.lease_id
            and current.account_id == grant.record.account_id
            and current.released_at is not None
            and current.version >= grant.record.version
        )

    # 业务意图：尽力释放数据库写入失败后遗留的槽位，失败时让 TTL 兜底。
    @staticmethod
    async def _best_effort_release_slot(
        backend: AccountLeaseSlotBackend,
        *,
        claim: AccountLeaseSlotClaim,
        now: datetime,
    ) -> None:
        """尽力释放数据库写入失败后遗留的槽位，失败时让 TTL 兜底。"""

        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 release 完成当前阶段的外部交互或状态处理。
            await backend.release(
                claim=claim,
                expected_version=claim.version,
                now=now,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception:
            # 清理失败不覆盖原始异常；槽位后端的 TTL 会在后续操作/到期时回收。
            # 尽力而为：释放失败不阻断主流程——槽位 TTL 到期自动过期是最终
            # 的 fail-closed 兜底路径。
            return
