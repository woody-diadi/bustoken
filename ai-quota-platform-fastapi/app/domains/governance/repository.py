"""SQLAlchemy persistence primitives owned by the governance domain."""

# 模块说明：实现 repository 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Iterable 依赖，使 repository 使用标准接口完成其职责
from collections.abc import Iterable

# 装配 ContextVar 依赖，使 repository 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 datetime 依赖，使 repository 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 repository 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any, cast 依赖，使 repository 使用标准接口完成其职责
from typing import Any, cast

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Select, func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# Background claims share the online request ownership guard before taking child locks.
from app.domains.accounting.request_locks import request_row

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import OperationReasonScene, OperationReasonStatus, db_time

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    AccessKeyIssuance,
    Department,
    OperationReasonCode,
    Project,
    ProjectDepartmentAllocation,
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaCycle,
    QuotaCyclePolicy,
    QuotaCycleWaitingRequest,
    QuotaLedgerEntry,
    QuotaReservation,
    QuotaReservationEvent,
    QuotaTransaction,
)

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User as PlatformUser


# Reservation/settlement own savepoints and unique-constraint recovery before opting out of absent-key gap locks.
ledger_insert_arbitration: ContextVar[bool] = ContextVar("ledger_insert_arbitration", default=False)


def _unknown_attempt_statement(now: datetime) -> Select[tuple[ProviderAttempt]]:
    """Keep discovery and current-row claims on the same deadline and pricing eligibility."""
    # Reconcile ordinary interrupted requests only after their persisted deadline.
    return select(ProviderAttempt).where(
        ProviderAttempt.status == "unknown_usage",
        ProviderAttempt.may_have_consumed.is_(True),
        ProviderAttempt.unknown_usage_deadline_at.is_not(None),
        ProviderAttempt.unknown_usage_deadline_at <= db_time(now),
    )


# 业务意图：Small query gateway that keeps locking and tenant predicates consistent.
class SqlAlchemyGovernanceRepository:
    """Small query gateway that keeps locking and tenant predicates consistent."""

    # 业务意图：绑定异步会话，后续查询统一复用该会话。
    def __init__(self, session: AsyncSession) -> None:
        """绑定异步会话，后续查询统一复用该会话。"""
        # repository 不自行提交事务，所有查询和锁都归属于调用方 session。
        self.session = session

    # 业务意图：把治理模型加入当前持久化会话，提交时由调用方决定事务边界。
    def add(self, value: Any) -> None:
        """把治理模型加入当前持久化会话，提交时由调用方决定事务边界。"""
        # 统一入口便于 service 保持同一 UoW 的 identity map。
        self.session.add(value)

    # 业务意图：刷新当前会话，使新建模型获得数据库主键并可继续参与同一事务。
    async def flush(self) -> None:
        """刷新当前会话，使新建模型获得数据库主键并可继续参与同一事务。"""
        # flush 只同步约束和主键，不代表事务已经提交。
        await self.session.flush()

    # 业务意图：按租户和账户 ID 查询额度账户；需要并发写入时可锁定账户行。
    async def account(self, enterprise_id: int, account_id: int, *, lock: bool = False) -> QuotaAccount | None:
        """按租户和账户 ID 查询额度账户；需要并发写入时可锁定账户行。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaAccount).where(
            QuotaAccount.enterprise_id == enterprise_id,
            QuotaAccount.id == account_id,
        )
        # 写操作要求锁定账户行，读取场景保持数据库默认并发级别。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：Return one enterprise and optionally lock it to serialize account initialization.
    async def enterprise(self, enterprise_id: int, *, lock: bool = False) -> Enterprise | None:
        """Return one enterprise and optionally lock it to serialize account initialization."""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(Enterprise).where(Enterprise.id == enterprise_id)
        # 初始化根账户时通过企业行锁串行化首次创建。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：Return one tenant-scoped department and optionally lock it.
    async def department(
        self,
        enterprise_id: int,
        department_id: int,
        *,
        lock: bool = False,
    ) -> Department | None:
        """Return one tenant-scoped department and optionally lock it."""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(Department).where(
            Department.enterprise_id == enterprise_id,
            Department.id == department_id,
        )
        # 部门结构参与账户初始化时锁定，防止并发改变归属。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：Return one non-deleted tenant user without leaking cross-tenant existence.
    async def user(
        self,
        enterprise_id: int,
        user_id: int,
        *,
        lock: bool = False,
    ) -> PlatformUser | None:
        """Return one non-deleted tenant user without leaking cross-tenant existence."""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(PlatformUser).where(
            PlatformUser.enterprise_id == enterprise_id,
            PlatformUser.id == user_id,
            PlatformUser.deleted_at.is_(None),
        )
        # 修改用户归属时可锁行；deleted 用户始终不会被返回。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：Return the canonical enterprise root quota account.
    async def enterprise_account(
        self,
        enterprise_id: int,
        *,
        lock: bool = False,
    ) -> QuotaAccount | None:
        """Return the canonical enterprise root quota account."""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaAccount).where(
            QuotaAccount.enterprise_id == enterprise_id,
            QuotaAccount.scope_type == "enterprise",
            QuotaAccount.subject_key == f"enterprise:{enterprise_id}",
        )
        # 根账户创建/校验需要锁定唯一企业 subject。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：Return the canonical quota account for one department.
    async def department_account(
        self,
        enterprise_id: int,
        department_id: int,
        *,
        lock: bool = False,
    ) -> QuotaAccount | None:
        """Return the canonical quota account for one department."""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaAccount).where(
            QuotaAccount.enterprise_id == enterprise_id,
            QuotaAccount.scope_type == "department",
            QuotaAccount.department_id == department_id,
        )
        # 部门账户创建/校验需要锁定唯一部门 subject。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按租户和一组账户 ID 有序查询额度账户，并在需要时按统一顺序加锁。
    async def accounts(
        self, enterprise_id: int, account_ids: Iterable[int], *, lock: bool = False
    ) -> list[QuotaAccount]:
        """按租户和一组账户 ID 有序查询额度账户，并在需要时按统一顺序加锁。"""
        # 调用 sorted 获取 ids，供后续业务分支继续处理。
        ids = sorted({int(value) for value in account_ids})
        # 空账户集合直接返回，避免执行无意义的 IN 查询。
        if not ids:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return []
        # 调用 order_by 获取 statement，供后续业务分支继续处理。
        statement = (
            select(QuotaAccount)
            .where(QuotaAccount.enterprise_id == enterprise_id, QuotaAccount.id.in_(ids))
            .order_by(QuotaAccount.id)
        )
        # 统一按 id 排序后再加锁，降低多账户转账的死锁概率。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list((await self.session.execute(statement)).scalars().all())

    # 业务意图：读取账户余额投影；create 为真时创建零值投影作为后续写入基线。
    async def projection(
        self,
        enterprise_id: int,
        account_id: int,
        *,
        lock: bool = False,
        create: bool = False,
    ) -> QuotaBalanceProjection | None:
        """读取账户余额投影；create 为真时创建零值投影作为后续写入基线。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaBalanceProjection).where(
            QuotaBalanceProjection.enterprise_id == enterprise_id,
            QuotaBalanceProjection.quota_account_id == account_id,
        )
        # projection 写入时锁定现有余额，读取时可省略锁。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
            # A settlement may have waited after loading these rows under an older RR snapshot.
            if ledger_insert_arbitration.get():
                # 经 statement.execution_options 取得 statement，供 projection 后续步骤使用
                statement = statement.execution_options(populate_existing=True)
        # 调用 scalar_one_or_none 获取 projection，供后续业务分支继续处理。
        projection = (await self.session.execute(statement)).scalar_one_or_none()
        # 缺失且要求 create 时建立零值基线；普通读取保持 None。
        if projection is None and create:
            # 调用 QuotaBalanceProjection 获取 projection，供后续业务分支继续处理。
            projection = QuotaBalanceProjection(
                enterprise_id=enterprise_id,
                quota_account_id=account_id,
                credited_quota_eq=0,
                debited_quota_eq=0,
                reserved_quota_eq=0,
                available_quota_eq=0,
                overdrawn=False,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self.add(projection)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await self.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return projection

    # 业务意图：按租户和幂等键读取交易，供相同请求复用或冲突请求判定。
    async def transaction_by_key(
        self, enterprise_id: int, idempotency_key: str, *, lock: bool = False
    ) -> QuotaTransaction | None:
        """按租户和幂等键读取交易，供相同请求复用或冲突请求判定。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaTransaction).where(
            QuotaTransaction.enterprise_id == enterprise_id,
            QuotaTransaction.idempotency_key == idempotency_key,
        )
        # Settlement already owns its reservation/account locks; a missing immutable key must not lock an index gap.
        # Its outer savepoint handles stale REPEATABLE READ snapshots through unique-constraint arbitration.
        if lock and not ledger_insert_arbitration.get():
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按租户和用量事实 ID读取结算交易，防止同一用量重复入账。
    async def transaction_by_usage(
        self, enterprise_id: int, usage_record_id: int, *, lock: bool = False
    ) -> QuotaTransaction | None:
        """按租户和用量事实 ID读取结算交易，防止同一用量重复入账。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaTransaction).where(
            QuotaTransaction.enterprise_id == enterprise_id,
            QuotaTransaction.usage_record_id == usage_record_id,
        )
        # 同一用量只能对应一笔结算交易，补账时锁住命中记录。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按租户和交易 ID读取交易，必要时锁定不可变交易头。
    async def transaction(
        self, enterprise_id: int, transaction_id: int, *, lock: bool = False
    ) -> QuotaTransaction | None:
        """按租户和交易 ID读取交易，必要时锁定不可变交易头。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaTransaction).where(
            QuotaTransaction.enterprise_id == enterprise_id,
            QuotaTransaction.id == transaction_id,
        )
        # 交易状态被后续流程读取并判断时，锁定可避免与并发补偿交错。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按账本记录 ID 顺序读取某账户的全部贷记和借记事实。
    async def ledger_entries(self, enterprise_id: int, account_id: int) -> list[QuotaLedgerEntry]:
        """按账本记录 ID 顺序读取某账户的全部贷记和借记事实。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list(
            (
                await self.session.execute(
                    select(QuotaLedgerEntry)
                    .where(
                        QuotaLedgerEntry.enterprise_id == enterprise_id,
                        QuotaLedgerEntry.quota_account_id == account_id,
                    )
                    .order_by(QuotaLedgerEntry.id)
                )
            )
            .scalars()
            .all()
        )

    # 业务意图：按租户和预留 ID读取额度预留，写操作可锁定预留行。
    async def reservation(
        self, enterprise_id: int, reservation_id: int, *, lock: bool = False
    ) -> QuotaReservation | None:
        """按租户和预留 ID读取额度预留，写操作可锁定预留行。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaReservation).where(
            QuotaReservation.enterprise_id == enterprise_id,
            QuotaReservation.id == reservation_id,
        )
        # 释放、结算等状态迁移必须串行化同一预留的读取和更新。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
            # Current row locks must refresh any already-loaded pre-settlement identity-map state.
            if ledger_insert_arbitration.get():
                # 经 statement.execution_options 取得 statement，供 reservation 后续步骤使用
                statement = statement.execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按租户、请求和 attempt 读取唯一预留，用于逐尝试幂等。
    async def reservation_by_request(
        self,
        enterprise_id: int,
        request_id: str,
        attempt_no: int,
        *,
        lock: bool = False,
    ) -> QuotaReservation | None:
        """按租户、请求和 attempt 读取唯一预留，用于逐尝试幂等。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaReservation).where(
            QuotaReservation.enterprise_id == enterprise_id,
            QuotaReservation.request_id == request_id,
            QuotaReservation.attempt_no == attempt_no,
        )
        # The savepoint-protected authorization path arbitrates missing attempts with its unique INSERT.
        if lock and not ledger_insert_arbitration.get():
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按事件 ID 顺序读取预留事件，用于重放冻结、结算和释放流向。
    async def reservation_events(self, enterprise_id: int, reservation_id: int) -> list[QuotaReservationEvent]:
        """按事件 ID 顺序读取预留事件，用于重放冻结、结算和释放流向。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list(
            (
                await self.session.execute(
                    select(QuotaReservationEvent)
                    .where(
                        QuotaReservationEvent.enterprise_id == enterprise_id,
                        QuotaReservationEvent.reservation_id == reservation_id,
                    )
                    .order_by(QuotaReservationEvent.id)
                )
            )
            .scalars()
            .all()
        )

    # 业务意图：列出账户关联的预留 ID，供余额投影重建收集事件。
    async def reservation_ids_for_account(self, enterprise_id: int, account_id: int) -> list[int]:
        """列出账户关联的预留 ID，供余额投影重建收集事件。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list(
            (
                await self.session.execute(
                    select(QuotaReservation.id).where(
                        QuotaReservation.enterprise_id == enterprise_id,
                        QuotaReservation.quota_account_id == account_id,
                    )
                )
            )
            .scalars()
            .all()
        )

    # 业务意图：按租户和事件幂等键读取预留事件，判断重试是否为同一请求。
    async def reservation_event_by_key(
        self, enterprise_id: int, event_key: str, *, lock: bool = False
    ) -> QuotaReservationEvent | None:
        """按租户和事件幂等键读取预留事件，判断重试是否为同一请求。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaReservationEvent).where(
            QuotaReservationEvent.enterprise_id == enterprise_id,
            QuotaReservationEvent.event_key == event_key,
        )
        # A settlement's unique event INSERT arbitrates absent keys without sharing gap locks with other accounts.
        if lock and not ledger_insert_arbitration.get():
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按租户和签发记录 ID读取一次性 Key 授权记录。
    async def issuance(self, enterprise_id: int, issuance_id: int, *, lock: bool = False) -> AccessKeyIssuance | None:
        """按租户和签发记录 ID读取一次性 Key 授权记录。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(AccessKeyIssuance).where(
            AccessKeyIssuance.enterprise_id == enterprise_id,
            AccessKeyIssuance.id == issuance_id,
        )
        # 认领或回收签发记录前锁定生命周期状态。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按租户和 Key ID读取访问密钥，状态变更前可锁定密钥行。
    async def key(self, enterprise_id: int, key_id: int, *, lock: bool = False) -> AccessKey | None:
        """按租户和 Key ID读取访问密钥，状态变更前可锁定密钥行。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(AccessKey).where(
            AccessKey.enterprise_id == enterprise_id,
            AccessKey.id == key_id,
        )
        # 吊销等密钥状态迁移需要锁住同一租户下的 Key 行。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按租户和 Key ID读取唯一签发记录，连接密钥生命周期与额度归还。
    async def key_issuance(self, enterprise_id: int, key_id: int, *, lock: bool = False) -> AccessKeyIssuance | None:
        """按租户和 Key ID读取唯一签发记录，连接密钥生命周期与额度归还。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(AccessKeyIssuance).where(
            AccessKeyIssuance.enterprise_id == enterprise_id,
            AccessKeyIssuance.access_key_id == key_id,
        )
        # 读取关联签发记录时加锁，保证密钥归还额度与签发状态一致。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按额度分配交易反查签发记录，恢复签发幂等结果。
    async def issuance_by_allocation_transaction(
        self, enterprise_id: int, transaction_id: int
    ) -> AccessKeyIssuance | None:
        """按额度分配交易反查签发记录，恢复签发幂等结果。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cast(
            AccessKeyIssuance | None,
            await self.session.scalar(
                select(AccessKeyIssuance).where(
                    AccessKeyIssuance.enterprise_id == enterprise_id,
                    AccessKeyIssuance.allocation_transaction_id == transaction_id,
                )
            ),
        )

    # 业务意图：查询已超过认领期限的待认领签发记录，并按批次和主键顺序加锁。
    async def pending_issuances_due(self, now: datetime, batch_size: int) -> list[AccessKeyIssuance]:
        """查询已超过认领期限的待认领签发记录，并按批次和主键顺序加锁。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list(
            (
                await self.session.execute(
                    select(AccessKeyIssuance)
                    .where(
                        AccessKeyIssuance.status == "pending",
                        AccessKeyIssuance.claim_expires_at <= db_time(now),
                    )
                    .order_by(AccessKeyIssuance.id)
                    .limit(batch_size)
                    .with_for_update()
                )
            )
            .scalars()
            .all()
        )

    # 业务意图：按租户和项目 ID读取项目，项目配额写操作使用行锁保护生命周期。
    async def project(self, enterprise_id: int, project_id: int, *, lock: bool = False) -> Project | None:
        """按租户和项目 ID读取项目，项目配额写操作使用行锁保护生命周期。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(Project).where(Project.enterprise_id == enterprise_id, Project.id == project_id)
        # 项目配额创建、关闭等写流程需要串行化项目生命周期。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按租户和项目部门分配 ID读取分配版本，保证部门归属在写入期间稳定。
    async def allocation(
        self, enterprise_id: int, allocation_id: int, *, lock: bool = False
    ) -> ProjectDepartmentAllocation | None:
        """按租户和项目部门分配 ID读取分配版本，保证部门归属在写入期间稳定。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(ProjectDepartmentAllocation).where(
            ProjectDepartmentAllocation.enterprise_id == enterprise_id,
            ProjectDepartmentAllocation.id == allocation_id,
        )
        # 分配版本是子账户的归属依据，写入前必须锁定其当前版本。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：查询项目唯一的项目级额度账户，并可在创建或回收时锁定。
    async def project_account(self, enterprise_id: int, project_id: int, *, lock: bool = False) -> QuotaAccount | None:
        """查询项目唯一的项目级额度账户，并可在创建或回收时锁定。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaAccount).where(
            QuotaAccount.enterprise_id == enterprise_id,
            QuotaAccount.project_id == project_id,
            QuotaAccount.scope_type == "project",
        )
        # 项目账户的查找与创建必须在同一行锁语义下完成。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：查询项目部门分配对应的唯一子账户，并可在分配时锁定。
    async def project_department_account(
        self, enterprise_id: int, allocation_id: int, *, lock: bool = False
    ) -> QuotaAccount | None:
        """查询项目部门分配对应的唯一子账户，并可在分配时锁定。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaAccount).where(
            QuotaAccount.enterprise_id == enterprise_id,
            QuotaAccount.project_department_allocation_id == allocation_id,
            QuotaAccount.scope_type == "project_department",
        )
        # 子账户创建或迁移时锁住唯一的分配账户，避免并发重复建账。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：查询某 Key 上仍可能产生用量的活动预留，供吊销排空判断。
    async def active_reservations_for_key(
        self, enterprise_id: int, key_id: int, *, lock: bool = False
    ) -> list[QuotaReservation]:
        """查询某 Key 上仍可能产生用量的活动预留，供吊销排空判断。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaReservation).where(
            QuotaReservation.enterprise_id == enterprise_id,
            QuotaReservation.access_key_id == key_id,
            QuotaReservation.status.in_({"active", "partially_settled"}),
        )
        # 吊销前锁定活动预留，确保检查结果不会在状态迁移中失效。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list((await self.session.execute(statement)).scalars().all())

    # 业务意图：按周期和请求 ID读取等待票据，保证边界期间请求幂等。
    async def waiting_ticket(
        self, enterprise_id: int, cycle_id: int, request_id: str, *, lock: bool = False
    ) -> QuotaCycleWaitingRequest | None:
        """按周期和请求 ID读取等待票据，保证边界期间请求幂等。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaCycleWaitingRequest).where(
            QuotaCycleWaitingRequest.enterprise_id == enterprise_id,
            QuotaCycleWaitingRequest.quota_cycle_id == cycle_id,
            QuotaCycleWaitingRequest.request_id == request_id,
        )
        # 周期边界重试需要锁住票据，避免重复排队或重复释放。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：计算周期等待队列的下一个序号，供 FIFO 释放排序使用。
    async def next_wait_sequence(self, enterprise_id: int, cycle_id: int) -> int:
        """计算周期等待队列的下一个序号，供 FIFO 释放排序使用。"""
        # 调用 scalar 获取 value，供后续业务分支继续处理。
        value = await self.session.scalar(
            select(func.coalesce(func.max(QuotaCycleWaitingRequest.sequence_no), 0)).where(
                QuotaCycleWaitingRequest.enterprise_id == enterprise_id,
                QuotaCycleWaitingRequest.quota_cycle_id == cycle_id,
            )
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return int(value or 0) + 1

    # 业务意图：按租户和策略 ID读取周期策略，周期计算和推进时可锁定策略。
    async def policy(self, enterprise_id: int, policy_id: int, *, lock: bool = False) -> QuotaCyclePolicy | None:
        """按租户和策略 ID读取周期策略，周期计算和推进时可锁定策略。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaCyclePolicy).where(
            QuotaCyclePolicy.enterprise_id == enterprise_id,
            QuotaCyclePolicy.id == policy_id,
        )
        # 修改周期策略前锁住租户内的目标策略。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按租户和周期 ID读取周期记录，关闭或延迟结算时可锁定周期。
    async def cycle(self, enterprise_id: int, cycle_id: int, *, lock: bool = False) -> QuotaCycle | None:
        """按租户和周期 ID读取周期记录，关闭或延迟结算时可锁定周期。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaCycle).where(
            QuotaCycle.enterprise_id == enterprise_id,
            QuotaCycle.id == cycle_id,
        )
        # 周期关闭、延迟结算和责任转移共享同一周期行锁。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：读取账户最新的活动或收尾周期，涵盖待清偿责任状态。
    async def database_time(self) -> datetime:
        """Read UTC after locking the row whose interval is being checked."""
        value = await self.session.scalar(select(func.utc_timestamp(6)))
        if not isinstance(value, datetime):
            raise RuntimeError("database_clock_unavailable")
        return db_time(value)

    async def active_cycle(self, enterprise_id: int, account_id: int, *, lock: bool = False) -> QuotaCycle | None:
        """读取账户最新的活动或收尾周期，涵盖待清偿责任状态。"""
        # 调用 order_by 获取 statement，供后续业务分支继续处理。
        statement = (
            select(QuotaCycle)
            .where(
                QuotaCycle.enterprise_id == enterprise_id,
                QuotaCycle.quota_account_id == account_id,
                QuotaCycle.status.in_({"active", "closing", "closed_with_pending_liability", "funding_blocked"}),
            )
            .order_by(QuotaCycle.period_start.desc(), QuotaCycle.id.desc())
        )
        # 推进活动周期时锁住按时间倒序命中的最新责任周期。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalars().first()

    # 业务意图：汇总周期内活动预留的剩余冻结金额，作为关闭后责任判断依据。
    async def cycle_liability(self, enterprise_id: int, cycle_id: int) -> Decimal:
        """汇总周期内活动预留的剩余冻结金额，作为关闭后责任判断依据。"""
        # 调用 scalar 获取 value，供后续业务分支继续处理。
        value = await self.session.scalar(
            select(func.coalesce(func.sum(QuotaReservation.remaining_reserved_quota_eq), 0)).where(
                QuotaReservation.enterprise_id == enterprise_id,
                QuotaReservation.quota_cycle_id == cycle_id,
                QuotaReservation.status.in_({"active", "partially_settled"}),
            )
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Decimal(str(value or 0))

    # 业务意图：查询已到期且可能消耗额度的未知供应商尝试，并跳过已被其他 worker 锁定的行。
    async def pending_unknown_attempts(self, now: datetime, *, limit: int = 100) -> list[tuple[int, str, int, int]]:
        """Discover tenant/request/attempt/reservation identities without acquiring queue locks."""
        # Return only scalar hints; the caller closes this snapshot before opening each write transaction.
        statement = (
            _unknown_attempt_statement(now)
            .with_only_columns(
                ProviderAttempt.enterprise_id,
                ProviderAttempt.request_id,
                ProviderAttempt.attempt_no,
                QuotaReservation.id,
            )
            .join(
                GatewayRequest,
                (GatewayRequest.enterprise_id == ProviderAttempt.enterprise_id)
                & (GatewayRequest.request_id == ProviderAttempt.request_id),
            )
            .join(
                QuotaReservation,
                (QuotaReservation.enterprise_id == GatewayRequest.enterprise_id)
                & (QuotaReservation.request_id == GatewayRequest.request_id)
                & (QuotaReservation.attempt_no == ProviderAttempt.attempt_no),
            )
            .order_by(ProviderAttempt.unknown_usage_deadline_at, ProviderAttempt.id)
            .limit(max(1, min(limit, 5000)))
        )
        # 将 tuple、row、Await.all、self.session.execute、statement 交还调用方，作为 pending_unknown_attempts 的处理结果
        return [tuple(row) for row in (await self.session.execute(statement)).all()]

    async def claim_unknown_attempt(
        self, now: datetime, *, enterprise_id: int, request_id: str, attempt_no: int, reservation_id: int
    ) -> tuple[ProviderAttempt, GatewayRequest, QuotaReservation] | None:
        """Recheck one deadline under request→attempt→reservation current-row locks."""
        # Contended requests belong to their existing owner and can be revisited in the next pass.
        request = await request_row(self.session, enterprise_id=enterprise_id, request_id=request_id, skip_locked=True)
        # 根据 request 识别可提前完成的路径，避免继续执行后续步骤
        if request is None:
            # 将 此分支约定的值 交还调用方，作为 claim_unknown_attempt 的处理结果
            return None
        # The complete attempt unique key prevents status/deadline scan gaps; SQL rechecks mutable eligibility.
        attempt = (
            await self.session.execute(
                _unknown_attempt_statement(now)
                .where(
                    ProviderAttempt.enterprise_id == enterprise_id,
                    ProviderAttempt.request_id == request_id,
                    ProviderAttempt.attempt_no == attempt_no,
                )
                .with_for_update(skip_locked=True)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        # 根据 attempt 识别可提前完成的路径，避免继续执行后续步骤
        if attempt is None:
            # 将 此分支约定的值 交还调用方，作为 claim_unknown_attempt 的处理结果
            return None
        # A discovery hint is never authorization: verify every reservation binding again under its primary-key lock.
        reservation = (
            await self.session.execute(
                select(QuotaReservation)
                .where(
                    QuotaReservation.id == reservation_id,
                    QuotaReservation.enterprise_id == enterprise_id,
                    QuotaReservation.request_id == request_id,
                    QuotaReservation.attempt_no == attempt_no,
                )
                .with_for_update(skip_locked=True)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        # 根据 reservation 识别可提前完成的路径，避免继续执行后续步骤
        if reservation is None:
            # 将 此分支约定的值 交还调用方，作为 claim_unknown_attempt 的处理结果
            return None
        # Establish the first ordinary RR snapshot only after the ledger account guard, so closed-cycle SUMs stay fresh.
        await self.account(enterprise_id, reservation.quota_account_id, lock=True)
        # 将 attempt、request、reservation 交还调用方，作为 claim_unknown_attempt 的处理结果
        return attempt, request, reservation

    # 业务意图：查询某 Key 关联的未完成供应商尝试，吊销前必须确认没有未知流量。
    async def active_attempts_for_key(self, enterprise_id: int, key_id: int) -> list[ProviderAttempt]:
        """查询某 Key 关联的未完成供应商尝试，吊销前必须确认没有未知流量。"""
        # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
        statement = (
            select(ProviderAttempt)
            .join(
                GatewayRequest,
                (GatewayRequest.enterprise_id == ProviderAttempt.enterprise_id)
                & (GatewayRequest.request_id == ProviderAttempt.request_id),
            )
            .where(
                GatewayRequest.enterprise_id == enterprise_id,
                GatewayRequest.access_key_id == key_id,
                or_(
                    ProviderAttempt.status.in_({"prepared", "dispatching", "unknown_usage"}),
                    ProviderAttempt.reconciliation_required.is_(True),
                    ProviderAttempt.settlement_status.in_(("pending", "processing", "retry", "permanent")),
                ),
            )
            .with_for_update()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list((await self.session.execute(statement)).scalars().all())

    # 业务意图：读取 Key 在指定周期内的供应商额度预留，供治理侧核对。
    async def provider_cap_reservations(self, enterprise_id: int, key_id: int, cycle_id: int) -> list[Any]:
        """读取 Key 在指定周期内的供应商额度预留，供治理侧核对。"""

        # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
        from app.domains.supply.models import ProviderUsageCapReservation

        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(ProviderUsageCapReservation).where(
            ProviderUsageCapReservation.enterprise_id == enterprise_id,
            ProviderUsageCapReservation.access_key_id == key_id,
            ProviderUsageCapReservation.quota_cycle_id == cycle_id,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list((await self.session.execute(statement)).scalars().all())

    # 业务意图：读取评估豁免交易的报告分配记录，不改变实际成本事实。
    async def assessment_allocations(self, enterprise_id: int, exemption_transaction_id: int) -> list[Any]:
        """读取评估豁免交易的报告分配记录，不改变实际成本事实。"""

        # 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
        from app.domains.governance.models import QuotaAssessmentExemptionAllocation

        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(QuotaAssessmentExemptionAllocation).where(
            QuotaAssessmentExemptionAllocation.enterprise_id == enterprise_id,
            QuotaAssessmentExemptionAllocation.exemption_transaction_id == exemption_transaction_id,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list((await self.session.execute(statement)).scalars().all())

    # 业务意图：按企业和 ID 查询操作原因，更新前可加行锁。
    async def operation_reason_by_id(
        self,
        enterprise_id: int,
        reason_id: int,
        *,
        lock: bool = False,
    ) -> OperationReasonCode | None:
        """按企业和 ID 查询操作原因，更新前可加行锁。"""
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(OperationReasonCode).where(
            OperationReasonCode.enterprise_id == enterprise_id,
            OperationReasonCode.id == reason_id,
        )
        # 管理端更新原因前锁定目标行，保持默认项和状态变更原子化。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：按企业、场景和稳定 code 查询操作原因。
    async def operation_reason_by_code(
        self,
        enterprise_id: int,
        scene: OperationReasonScene,
        code: str,
        *,
        active_only: bool = False,
        lock: bool = False,
    ) -> OperationReasonCode | None:
        """按企业、场景和稳定 code 查询操作原因。"""
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [
            OperationReasonCode.enterprise_id == enterprise_id,
            OperationReasonCode.scene == scene,
            OperationReasonCode.code == code,
        ]
        # active_only 由调用方选择，避免把后台编辑查询与运行时选项查询混为一谈。
        if active_only:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(OperationReasonCode.status == OperationReasonStatus.ACTIVE)
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(OperationReasonCode).where(*conditions)
        # 更新或禁用原因时锁住同企业同场景的唯一 code 记录。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (await self.session.execute(statement)).scalar_one_or_none()

    # 业务意图：分页查询单个企业的操作原因，永不退化为全平台查询。
    async def operation_reasons(
        self,
        enterprise_id: int,
        *,
        scene: OperationReasonScene | None = None,
        status: OperationReasonStatus | None = None,
        keyword: str | None = None,
        page: int = 1,
        per_page: int = 20,
    ) -> tuple[list[OperationReasonCode], int]:
        """分页查询单个企业的操作原因，永不退化为全平台查询。"""
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [OperationReasonCode.enterprise_id == enterprise_id]
        # 可选条件只追加本次筛选实际提供的维度，租户条件始终保留。
        if scene is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(OperationReasonCode.scene == scene)
        # 根据 status is not None 选择对应业务分支。
        if status is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(OperationReasonCode.status == status)
        # 调用 strip 获取 normalized_keyword，供后续业务分支继续处理。
        normalized_keyword = (keyword or "").strip()
        # 统一清理关键字后再构造模糊匹配，空白输入不改变结果集。
        if normalized_keyword:
            # 准备 pattern，作为当前流程的中间状态或输出数据。
            pattern = f"%{normalized_keyword}%"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(
                or_(
                    OperationReasonCode.code.ilike(pattern),
                    OperationReasonCode.name_zh_cn.ilike(pattern),
                    OperationReasonCode.name_en.ilike(pattern),
                )
            )
        # 调用 int 获取 total，供后续业务分支继续处理。
        total = int(
            await self.session.scalar(select(func.count()).select_from(OperationReasonCode).where(*conditions)) or 0
        )
        # 总数和当前页分别查询，保证分页元数据不受 ORM 结果截断影响。
        rows = list(
            (
                await self.session.execute(
                    select(OperationReasonCode)
                    .where(*conditions)
                    .order_by(
                        OperationReasonCode.scene,
                        OperationReasonCode.sort_order,
                        OperationReasonCode.id,
                    )
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return rows, total

    # 业务意图：返回某企业场景的启用选项，默认项优先。
    async def operation_reason_options(
        self,
        enterprise_id: int,
        scene: OperationReasonScene,
    ) -> list[OperationReasonCode]:
        """返回某企业场景的启用选项，默认项优先。"""
        # 调用 order_by 获取 statement，供后续业务分支继续处理。
        statement = (
            select(OperationReasonCode)
            .where(
                OperationReasonCode.enterprise_id == enterprise_id,
                OperationReasonCode.scene == scene,
                OperationReasonCode.status == OperationReasonStatus.ACTIVE,
            )
            .order_by(
                OperationReasonCode.is_default.desc(),
                OperationReasonCode.sort_order,
                OperationReasonCode.id,
            )
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list((await self.session.execute(statement)).scalars().all())

    # 业务意图：读取同企业同场景全部原因，用于默认切换与最后启用项保护。
    async def operation_reason_scene_rows(
        self,
        enterprise_id: int,
        scene: OperationReasonScene,
        *,
        lock: bool = True,
    ) -> list[OperationReasonCode]:
        """读取同企业同场景全部原因，用于默认切换与最后启用项保护。"""
        # 调用 order_by 获取 statement，供后续业务分支继续处理。
        statement = (
            select(OperationReasonCode)
            .where(
                OperationReasonCode.enterprise_id == enterprise_id,
                OperationReasonCode.scene == scene,
            )
            .order_by(OperationReasonCode.id)
        )
        # 默认锁定场景内全量记录，以便服务层安全切换默认项或保护最后启用项。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list((await self.session.execute(statement)).scalars().all())

    # 业务意图：统计某企业场景的启用原因数量。
    async def operation_reason_count_active(self, enterprise_id: int, scene: OperationReasonScene) -> int:
        """统计某企业场景的启用原因数量。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return int(
            await self.session.scalar(
                select(func.count())
                .select_from(OperationReasonCode)
                .where(
                    OperationReasonCode.enterprise_id == enterprise_id,
                    OperationReasonCode.scene == scene,
                    OperationReasonCode.status == OperationReasonStatus.ACTIVE,
                )
            )
            or 0
        )

    # 业务意图：把操作原因加入当前事务。
    def add_operation_reason(self, model: OperationReasonCode) -> None:
        """把操作原因加入当前事务。"""
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self.session.add(model)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["SqlAlchemyGovernanceRepository"]
