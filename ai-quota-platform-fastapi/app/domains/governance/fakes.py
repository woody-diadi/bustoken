"""Deterministic in-memory governance repository used by focused unit tests.

``SqlAlchemyGovernanceRepository`` 的内存桩，供治理域单元测试使用。
按模型类型分桶保存行数据，不落库；接受 lock 参数但不模拟行锁。
"""

# 模块说明：实现 fakes 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 defaultdict 依赖，使 fakes 使用标准接口完成其职责
from collections import defaultdict

# 装配 Iterable 依赖，使 fakes 使用标准接口完成其职责
from collections.abc import Iterable

# 装配 datetime 依赖，使 fakes 使用标准接口完成其职责
from datetime import datetime

# 装配 Any, TypeVar 依赖，使 fakes 使用标准接口完成其职责
from typing import Any, TypeVar

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    AccessKeyIssuance,
    Department,
    Project,
    ProjectDepartmentAllocation,
    QuotaAccount,
    QuotaAssessmentExemptionAllocation,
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


# 调用 TypeVar 获取 ModelT，供后续业务分支继续处理。
ModelT = TypeVar("ModelT")


# 业务意图：A small row store with the same methods consumed by governance services.
class FakeGovernanceRepository:
    """A small row store with the same methods consumed by governance services.

    模拟 ``SqlAlchemyGovernanceRepository`` 的查询/写入接口。
    差异：内存 list 行存储、无持久化、忽略 lock（不模拟行锁与并发）。
    """

    # 业务意图：初始化确定性的内存行存储、主键分配器和测试用活动尝试索引。
    def __init__(self) -> None:
        """初始化确定性的内存行存储、主键分配器和测试用活动尝试索引。"""
        # 调用 defaultdict 获取 self.rows，供后续业务分支继续处理。
        self.rows: dict[type, list[Any]] = defaultdict(list)
        # 调用 defaultdict 获取 self.next_ids，供后续业务分支继续处理。
        self.next_ids: dict[type, int] = defaultdict(lambda: 1)
        # 调用 defaultdict 获取 self.active_attempt_rows，供后续业务分支继续处理。
        self.active_attempt_rows: dict[tuple[int, int], list[Any]] = defaultdict(list)

    # 业务意图：批量植入测试模型，并为缺失主键的模型分配稳定的内存 ID。
    def seed(self, *values: Any) -> None:
        """批量植入测试模型，并为缺失主键的模型分配稳定的内存 ID。"""
        # 遍历 values，逐项执行当前集合的处理逻辑。
        for value in values:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self.add(value)
        # 调用 _assign_ids 完成当前阶段的外部交互或状态处理。
        self._assign_ids()

    # 业务意图：把治理模型加入当前持久化会话，提交时由调用方决定事务边界。
    def add(self, value: Any) -> None:
        """把治理模型加入当前持久化会话，提交时由调用方决定事务边界。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.rows[type(value)].append(value)

    # 业务意图：刷新当前会话，使新建模型获得数据库主键并可继续参与同一事务。
    async def flush(self) -> None:
        """刷新当前会话，使新建模型获得数据库主键并可继续参与同一事务。"""
        # 调用 _assign_ids 完成当前阶段的外部交互或状态处理。
        self._assign_ids()

    # 业务意图：按模型类型维护单调主键，模拟数据库 flush 后的自增 ID。
    def _assign_ids(self) -> None:
        """按模型类型维护单调主键，模拟数据库 flush 后的自增 ID。"""
        # 遍历 self.rows.items()，逐项执行当前集合的处理逻辑。
        for model, values in self.rows.items():
            # 遍历 values，逐项执行当前集合的处理逻辑。
            for value in values:
                # 根据 hasattr(value, 'id') and getattr(value, 'id', None) is None 选择对应业务分支。
                if hasattr(value, "id") and getattr(value, "id", None) is None:
                    # 准备 value.id，作为当前流程的中间状态或输出数据。
                    value.id = self.next_ids[model]
                    # 准备 self.next_ids[model]，作为当前流程的中间状态或输出数据。
                    self.next_ids[model] += 1
                # 根据 hasattr(value, 'id') 选择对应业务分支。
                elif hasattr(value, "id"):
                    # 调用 max 获取 self.next_ids[model]，供后续业务分支继续处理。
                    self.next_ids[model] = max(self.next_ids[model], int(value.id) + 1)

    # 业务意图：在内存行集合中返回首个满足租户和业务条件的模型。
    def _one(self, model: type[ModelT], predicate) -> ModelT | None:
        """在内存行集合中返回首个满足租户和业务条件的模型。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return next((row for row in self.rows[model] if predicate(row)), None)

    # 业务意图：按租户和账户 ID 查询额度账户；需要并发写入时可锁定账户行。
    async def account(self, enterprise_id: int, account_id: int, *, lock: bool = False) -> QuotaAccount | None:
        """按租户和账户 ID 查询额度账户；需要并发写入时可锁定账户行。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(QuotaAccount, lambda row: row.enterprise_id == enterprise_id and row.id == account_id)

    # 业务意图：Return one enterprise; the in-memory implementation ignores locks.
    async def enterprise(self, enterprise_id: int, *, lock: bool = False) -> Enterprise | None:
        """Return one enterprise; the in-memory implementation ignores locks."""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(Enterprise, lambda row: row.id == enterprise_id)

    # 业务意图：Return one tenant-scoped department.
    async def department(
        self,
        enterprise_id: int,
        department_id: int,
        *,
        lock: bool = False,
    ) -> Department | None:
        """Return one tenant-scoped department."""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            Department,
            lambda row: row.enterprise_id == enterprise_id and row.id == department_id,
        )

    # 业务意图：Return one non-deleted tenant user.
    async def user(
        self,
        enterprise_id: int,
        user_id: int,
        *,
        lock: bool = False,
    ) -> PlatformUser | None:
        """Return one non-deleted tenant user."""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            PlatformUser,
            lambda row: row.enterprise_id == enterprise_id and row.id == user_id and row.deleted_at is None,
        )

    # 业务意图：Return the canonical enterprise root account.
    async def enterprise_account(
        self,
        enterprise_id: int,
        *,
        lock: bool = False,
    ) -> QuotaAccount | None:
        """Return the canonical enterprise root account."""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaAccount,
            lambda row: (
                row.enterprise_id == enterprise_id
                and row.scope_type == "enterprise"
                and row.subject_key == f"enterprise:{enterprise_id}"
            ),
        )

    # 业务意图：Return the canonical department account.
    async def department_account(
        self,
        enterprise_id: int,
        department_id: int,
        *,
        lock: bool = False,
    ) -> QuotaAccount | None:
        """Return the canonical department account."""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaAccount,
            lambda row: (
                row.enterprise_id == enterprise_id
                and row.scope_type == "department"
                and row.department_id == department_id
            ),
        )

    # 业务意图：按租户和一组账户 ID 有序查询额度账户，并在需要时按统一顺序加锁。
    async def accounts(
        self, enterprise_id: int, account_ids: Iterable[int], *, lock: bool = False
    ) -> list[QuotaAccount]:
        """按租户和一组账户 ID 有序查询额度账户，并在需要时按统一顺序加锁。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 调用 set 获取 ids，供后续业务分支继续处理。
        ids = set(account_ids)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return sorted(
            [row for row in self.rows[QuotaAccount] if row.enterprise_id == enterprise_id and row.id in ids],
            key=lambda row: row.id,
        )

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
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 调用 _one 获取 row，供后续业务分支继续处理。
        row = self._one(
            QuotaBalanceProjection,
            lambda value: value.enterprise_id == enterprise_id and value.quota_account_id == account_id,
        )
        # 根据 row is None and create 选择对应业务分支。
        if row is None and create:
            # 调用 QuotaBalanceProjection 获取 row，供后续业务分支继续处理。
            row = QuotaBalanceProjection(
                enterprise_id=enterprise_id,
                quota_account_id=account_id,
                credited_quota_eq=0,
                debited_quota_eq=0,
                reserved_quota_eq=0,
                available_quota_eq=0,
                overdrawn=False,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self.add(row)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await self.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return row

    # 业务意图：按租户和幂等键读取交易，供相同请求复用或冲突请求判定。
    async def transaction_by_key(self, enterprise_id: int, idempotency_key: str, *, lock: bool = False):
        """按租户和幂等键读取交易，供相同请求复用或冲突请求判定。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaTransaction,
            lambda row: row.enterprise_id == enterprise_id and row.idempotency_key == idempotency_key,
        )

    # 业务意图：按租户和用量事实 ID读取结算交易，防止同一用量重复入账。
    async def transaction_by_usage(self, enterprise_id: int, usage_record_id: int, *, lock: bool = False):
        """按租户和用量事实 ID读取结算交易，防止同一用量重复入账。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaTransaction,
            lambda row: row.enterprise_id == enterprise_id and row.usage_record_id == usage_record_id,
        )

    # 业务意图：按租户和交易 ID读取交易，必要时锁定不可变交易头。
    async def transaction(self, enterprise_id: int, transaction_id: int, *, lock: bool = False):
        """按租户和交易 ID读取交易，必要时锁定不可变交易头。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaTransaction,
            lambda row: row.enterprise_id == enterprise_id and row.id == transaction_id,
        )

    # 业务意图：按账本记录 ID 顺序读取某账户的全部贷记和借记事实。
    async def ledger_entries(self, enterprise_id: int, account_id: int) -> list[QuotaLedgerEntry]:
        """按账本记录 ID 顺序读取某账户的全部贷记和借记事实。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return sorted(
            [
                row
                for row in self.rows[QuotaLedgerEntry]
                if row.enterprise_id == enterprise_id and row.quota_account_id == account_id
            ],
            key=lambda row: row.id,
        )

    # 业务意图：按租户和预留 ID读取额度预留，写操作可锁定预留行。
    async def reservation(self, enterprise_id: int, reservation_id: int, *, lock: bool = False):
        """按租户和预留 ID读取额度预留，写操作可锁定预留行。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaReservation,
            lambda row: row.enterprise_id == enterprise_id and row.id == reservation_id,
        )

    # 业务意图：按租户、请求和 attempt 读取唯一预留。
    async def reservation_by_request(
        self,
        enterprise_id: int,
        request_id: str,
        attempt_no: int,
        *,
        lock: bool = False,
    ):
        """按租户、请求和 attempt 读取唯一预留。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaReservation,
            lambda row: (
                row.enterprise_id == enterprise_id and row.request_id == request_id and row.attempt_no == attempt_no
            ),
        )

    # 业务意图：按事件 ID 顺序读取预留事件，用于重放冻结、结算和释放流向。
    async def reservation_events(self, enterprise_id: int, reservation_id: int) -> list[QuotaReservationEvent]:
        """按事件 ID 顺序读取预留事件，用于重放冻结、结算和释放流向。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return sorted(
            [
                row
                for row in self.rows[QuotaReservationEvent]
                if row.enterprise_id == enterprise_id and row.reservation_id == reservation_id
            ],
            key=lambda row: row.id,
        )

    # 业务意图：列出账户关联的预留 ID，供余额投影重建收集事件。
    async def reservation_ids_for_account(self, enterprise_id: int, account_id: int) -> list[int]:
        """列出账户关联的预留 ID，供余额投影重建收集事件。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [
            row.id
            for row in self.rows[QuotaReservation]
            if row.enterprise_id == enterprise_id and row.quota_account_id == account_id
        ]

    # 业务意图：按租户和事件幂等键读取预留事件，判断重试是否为同一请求。
    async def reservation_event_by_key(self, enterprise_id: int, event_key: str, *, lock: bool = False):
        """按租户和事件幂等键读取预留事件，判断重试是否为同一请求。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaReservationEvent,
            lambda row: row.enterprise_id == enterprise_id and row.event_key == event_key,
        )

    # 业务意图：按租户和签发记录 ID读取一次性 Key 授权记录。
    async def issuance(self, enterprise_id: int, issuance_id: int, *, lock: bool = False):
        """按租户和签发记录 ID读取一次性 Key 授权记录。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            AccessKeyIssuance,
            lambda row: row.enterprise_id == enterprise_id and row.id == issuance_id,
        )

    # 业务意图：按租户和 Key ID读取访问密钥，状态变更前可锁定密钥行。
    async def key(self, enterprise_id: int, key_id: int, *, lock: bool = False):
        """按租户和 Key ID读取访问密钥，状态变更前可锁定密钥行。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(AccessKey, lambda row: row.enterprise_id == enterprise_id and row.id == key_id)

    # 业务意图：按租户和 Key ID读取唯一签发记录，连接密钥生命周期与额度归还。
    async def key_issuance(self, enterprise_id: int, key_id: int, *, lock: bool = False):
        """按租户和 Key ID读取唯一签发记录，连接密钥生命周期与额度归还。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            AccessKeyIssuance,
            lambda row: row.enterprise_id == enterprise_id and row.access_key_id == key_id,
        )

    # 业务意图：按额度分配交易反查签发记录，恢复签发幂等结果。
    async def issuance_by_allocation_transaction(self, enterprise_id: int, transaction_id: int):
        """按额度分配交易反查签发记录，恢复签发幂等结果。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            AccessKeyIssuance,
            lambda row: row.enterprise_id == enterprise_id and row.allocation_transaction_id == transaction_id,
        )

    # 业务意图：查询已超过认领期限的待认领签发记录，并按批次和主键顺序加锁。
    async def pending_issuances_due(self, now: datetime, batch_size: int) -> list[AccessKeyIssuance]:
        """查询已超过认领期限的待认领签发记录，并按批次和主键顺序加锁。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return sorted(
            [row for row in self.rows[AccessKeyIssuance] if row.status == "pending" and row.claim_expires_at <= now],
            key=lambda row: row.id,
        )[:batch_size]

    # 业务意图：按租户和项目 ID读取项目，项目配额写操作使用行锁保护生命周期。
    async def project(self, enterprise_id: int, project_id: int, *, lock: bool = False):
        """按租户和项目 ID读取项目，项目配额写操作使用行锁保护生命周期。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(Project, lambda row: row.enterprise_id == enterprise_id and row.id == project_id)

    # 业务意图：按租户和项目部门分配 ID读取分配版本，保证部门归属在写入期间稳定。
    async def allocation(self, enterprise_id: int, allocation_id: int, *, lock: bool = False):
        """按租户和项目部门分配 ID读取分配版本，保证部门归属在写入期间稳定。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            ProjectDepartmentAllocation,
            lambda row: row.enterprise_id == enterprise_id and row.id == allocation_id,
        )

    # 业务意图：查询项目唯一的项目级额度账户，并可在创建或回收时锁定。
    async def project_account(self, enterprise_id: int, project_id: int, *, lock: bool = False):
        """查询项目唯一的项目级额度账户，并可在创建或回收时锁定。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaAccount,
            lambda row: (
                row.enterprise_id == enterprise_id and row.scope_type == "project" and row.project_id == project_id
            ),
        )

    # 业务意图：查询项目部门分配对应的唯一子账户，并可在分配时锁定。
    async def project_department_account(self, enterprise_id: int, allocation_id: int, *, lock: bool = False):
        """查询项目部门分配对应的唯一子账户，并可在分配时锁定。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaAccount,
            lambda row: (
                row.enterprise_id == enterprise_id
                and row.scope_type == "project_department"
                and row.project_department_allocation_id == allocation_id
            ),
        )

    # 业务意图：查询某 Key 上仍可能产生用量的活动预留，供吊销排空判断。
    async def active_reservations_for_key(self, enterprise_id: int, key_id: int, *, lock: bool = False):
        """查询某 Key 上仍可能产生用量的活动预留，供吊销排空判断。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [
            row
            for row in self.rows[QuotaReservation]
            if row.enterprise_id == enterprise_id
            and row.access_key_id == key_id
            and row.status in {"active", "partially_settled"}
        ]

    # 业务意图：查询某 Key 关联的未完成供应商尝试，吊销前必须确认没有未知流量。
    async def active_attempts_for_key(self, enterprise_id: int, key_id: int) -> list[Any]:
        """查询某 Key 关联的未完成供应商尝试，吊销前必须确认没有未知流量。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list(self.active_attempt_rows[(enterprise_id, key_id)])

    # 业务意图：按租户和策略 ID读取周期策略，周期计算和推进时可锁定策略。
    async def policy(self, enterprise_id: int, policy_id: int, *, lock: bool = False):
        """按租户和策略 ID读取周期策略，周期计算和推进时可锁定策略。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaCyclePolicy,
            lambda row: row.enterprise_id == enterprise_id and row.id == policy_id,
        )

    # 业务意图：按租户和周期 ID读取周期记录，关闭或延迟结算时可锁定周期。
    async def cycle(self, enterprise_id: int, cycle_id: int, *, lock: bool = False):
        """按租户和周期 ID读取周期记录，关闭或延迟结算时可锁定周期。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(QuotaCycle, lambda row: row.enterprise_id == enterprise_id and row.id == cycle_id)

    # 业务意图：读取账户最新的活动或收尾周期，涵盖待清偿责任状态。
    async def database_time(self) -> datetime:
        """In-memory equivalent of the database clock."""
        from app.utils.time_utils import db_datetime, utc_now

        return db_datetime(utc_now())

    async def active_cycle(self, enterprise_id: int, account_id: int, *, lock: bool = False):
        """读取账户最新的活动或收尾周期，涵盖待清偿责任状态。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 准备 rows，作为当前流程的中间状态或输出数据。
        rows = [
            row
            for row in self.rows[QuotaCycle]
            if row.enterprise_id == enterprise_id
            and row.quota_account_id == account_id
            and row.status in {"active", "closing", "closed_with_pending_liability", "funding_blocked"}
        ]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return sorted(rows, key=lambda row: (row.period_start, row.id), reverse=True)[0] if rows else None

    # 业务意图：汇总周期内活动预留的剩余冻结金额，作为关闭后责任判断依据。
    async def cycle_liability(self, enterprise_id: int, cycle_id: int):
        """汇总周期内活动预留的剩余冻结金额，作为关闭后责任判断依据。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return sum(
            (
                row.remaining_reserved_quota_eq
                for row in self.rows[QuotaReservation]
                if row.enterprise_id == enterprise_id
                and row.quota_cycle_id == cycle_id
                and row.status in {"active", "partially_settled"}
            ),
            0,
        )

    # 业务意图：按周期和请求 ID读取等待票据，保证边界期间请求幂等。
    async def waiting_ticket(self, enterprise_id: int, cycle_id: int, request_id: str, *, lock: bool = False):
        """按周期和请求 ID读取等待票据，保证边界期间请求幂等。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del lock
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._one(
            QuotaCycleWaitingRequest,
            lambda row: (
                row.enterprise_id == enterprise_id and row.quota_cycle_id == cycle_id and row.request_id == request_id
            ),
        )

    # 业务意图：计算周期等待队列的下一个序号，供 FIFO 释放排序使用。
    async def next_wait_sequence(self, enterprise_id: int, cycle_id: int) -> int:
        """计算周期等待队列的下一个序号，供 FIFO 释放排序使用。"""
        # 准备 values，作为当前流程的中间状态或输出数据。
        values = [
            row.sequence_no
            for row in self.rows[QuotaCycleWaitingRequest]
            if row.enterprise_id == enterprise_id and row.quota_cycle_id == cycle_id
        ]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return max(values, default=0) + 1

    # 业务意图：读取评估豁免交易的报告分配记录，不改变实际成本事实。
    async def assessment_allocations(self, enterprise_id: int, exemption_transaction_id: int):
        """读取评估豁免交易的报告分配记录，不改变实际成本事实。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [
            row
            for row in self.rows[QuotaAssessmentExemptionAllocation]
            if row.enterprise_id == enterprise_id and row.exemption_transaction_id == exemption_transaction_id
        ]


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["FakeGovernanceRepository"]
