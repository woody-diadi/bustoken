"""
SQLAlchemy persistence for immutable QUOTA-EQ usage facts and outbox events.

会计域 SQLAlchemy 仓储与工作单元。

负责 UsageFact / Outbox 的持久化与事务边界，供应用服务幂等入账。
"""

# 模块说明：实现 repository 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 repository 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 repository 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 repository 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    AccountingKind,
    AccountingScope,
    CollectionAliasIdentity,
    EvidenceMode,
    FactConflictError,
    ModelCollectionIdentity,
    ModelIdentitySnapshot,
    NormalizedQuantitySnapshot,
    OutboxRecord,
    RawUsageSnapshot,
    ScopeSnapshot,
    UsageFact,
    UsageFactContext,
    UsageQuality,
)

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import OutboxEvent, UsageRecord


# 业务意图：aware datetime 转 naive，匹配 DB DATETIME 列。
def _db_time(value: datetime) -> datetime:
    """aware datetime 转 naive，匹配 DB DATETIME 列。"""
    # 仓储边界统一以 UTC naive 写入数据库，避免不同连接时区产生错序。
    return value.astimezone(UTC).replace(tzinfo=None)


# 业务意图：将 DB naive datetime 标记为 UTC aware。
def _utc_time(value: datetime) -> datetime:
    """将 DB naive datetime 标记为 UTC aware。"""
    # 读取时恢复 aware UTC，保证领域对象不携带数据库方言的 naive 时间。
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# 业务意图：从 ORM/字典构造 ModelCollectionIdentity。
def _canonical(value: dict[str, Any]) -> ModelCollectionIdentity:
    """从 ORM/字典构造 ModelCollectionIdentity。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ModelCollectionIdentity(
        id=int(value["id"]),
        code=str(value["code"]),
        model_family=str(value["model_family"]),
    )


# 业务意图：从 JSON 快照恢复 ModelIdentitySnapshot。
def _model_identity(value: dict[str, Any]) -> ModelIdentitySnapshot:
    """从 JSON 快照恢复 ModelIdentitySnapshot。"""
    # 先恢复 alias，再恢复其 canonical identity，保持快照中的映射层次。
    alias_data = dict(value["collection_alias"])
    # 调用 CollectionAliasIdentity 获取 alias，供后续业务分支继续处理。
    alias = CollectionAliasIdentity(
        id=int(alias_data["id"]),
        alias=str(alias_data["alias"]),
        normalized_alias=str(alias_data["normalized_alias"]),
        client_type=alias_data.get("client_type"),
        normalization_version=str(alias_data["normalization_version"]),
        collection=_canonical(dict(alias_data["collection"])),
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ModelIdentitySnapshot(
        requested_model_raw=str(value["requested_model_raw"]),
        collection_alias=alias,
        served_collection=_canonical(dict(value["served_collection"])),
        valuation_model=_canonical(dict(value["valuation_model"])),
    )


# 业务意图：从 JSON 快照恢复 ScopeSnapshot。
def _scope(value: dict[str, Any]) -> ScopeSnapshot:
    """从 JSON 快照恢复 ScopeSnapshot。"""
    # nullable 的部门/项目键按原始作用域恢复，不能把空值转换为伪 id。
    return ScopeSnapshot(
        accounting_scope=AccountingScope(value["accounting_scope"]),
        user_id=int(value["user_id"]),
        user_primary_department_id=int(value["user_primary_department_id"]),
        access_key_id=int(value["access_key_id"]),
        department_id=(int(value["department_id"]) if value.get("department_id") is not None else None),
        project_id=(int(value["project_id"]) if value.get("project_id") is not None else None),
        project_department_allocation_id=(
            int(value["project_department_allocation_id"])
            if value.get("project_department_allocation_id") is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        ),
        attributes=dict(value.get("attributes") or {}),
    )


# 业务意图：将 UsageFact ORM 行映射为领域 UsageFact。
def _fact_from_model(model: UsageRecord) -> UsageFact:
    """将 UsageFact ORM 行映射为领域 UsageFact。"""
    # routing_snapshot 同时包含路由、模型身份和派发时成本版本。
    routing_envelope = dict(model.routing_snapshot)
    # 调用 UsageFactContext 获取 context，供后续业务分支继续处理。
    context = UsageFactContext(
        enterprise_id=int(model.enterprise_id),
        request_id=model.request_id,
        provider_attempt_id=int(model.provider_attempt_id),
        quota_reservation_id=int(model.quota_reservation_id),
        scope=_scope(dict(model.scope_snapshot)),
        provider_id=int(model.provider_id),
        provider_scope_key=model.provider_scope_key,
        provider_account_id=int(model.provider_account_id),
        account_scope_key=model.account_scope_key,
        client_type=model.client_type,
        routing_snapshot=dict(routing_envelope.get("routing") or {}),
        model_identity=_model_identity(dict(routing_envelope["model_identity"])),
        normalized_service_tier=model.normalized_service_tier,
        quota_eq_rate_catalog_id=(
            int(model.quota_eq_rate_catalog_id) if model.quota_eq_rate_catalog_id is not None else None
        ),
        stream=bool(model.stream),
        cost_version_id_at_dispatch=(
            int(routing_envelope["cost_version_id_at_dispatch"])
            if routing_envelope.get("cost_version_id_at_dispatch") is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        ),
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return UsageFact(
        id=int(model.id),
        context=context,
        accounting_kind=AccountingKind(model.accounting_kind),
        fact_key=model.fact_key,
        fact_payload_hash=model.fact_payload_hash,
        raw_usage=RawUsageSnapshot.from_json(dict(model.raw_usage_snapshot)),
        normalized_quantities=NormalizedQuantitySnapshot.from_json(dict(model.normalized_quantity_snapshot)),
        usage_normalization_version=model.usage_normalization_version,
        # 只恢复治理计费快照；旧目录费率快照已不再是有效账务来源。
        governance_pricing_snapshot=(dict(model.governance_pricing_snapshot or {})),
        quota_eq_amount=Decimal(model.quota_eq_amount),
        usage_quality=UsageQuality(model.usage_quality),
        evidence_mode=EvidenceMode(model.evidence_mode),
        evidence_snapshot=dict(model.evidence_snapshot),
        accounted_at=_utc_time(model.accounted_at),
        reversal_of_id=(int(model.reversal_of_id) if model.reversal_of_id is not None else None),
        replacement_of_id=(int(model.replacement_of_id) if model.replacement_of_id is not None else None),
        correction_group_key=model.correction_group_key,
    )


# 业务意图：将 Outbox ORM 行映射为 OutboxRecord。
def _outbox_from_model(model: OutboxEvent) -> OutboxRecord:
    """将 Outbox ORM 行映射为 OutboxRecord。"""
    # outbox 读模型只暴露领域事件所需字段，投递状态留在持久化层管理。
    return OutboxRecord(
        id=int(model.id),
        event_id=model.event_id,
        enterprise_id=int(model.enterprise_id),
        aggregate_id=model.aggregate_id,
        event_type=model.event_type,
        payload_version=int(model.payload_version),
        payload_hash=model.payload_hash,
        payload=dict(model.payload),
        occurred_at=_utc_time(model.occurred_at),
        correction_group_key=dict(model.payload).get("correction_group_key"),
    )


# 业务意图：用量事实与 outbox 的 SQLAlchemy 仓储实现。
class SqlAlchemyAccountingRepository:
    """用量事实与 outbox 的 SQLAlchemy 仓储实现。"""

    # 业务意图：绑定当前 AsyncSession。
    def __init__(self, session: AsyncSession) -> None:
        """绑定当前 AsyncSession。"""
        # repository 不自行创建事务，所有写入由外层 UoW 统一提交或回滚。
        self._session = session

    # 业务意图：按企业与 fact_id 加载 UsageFact。
    async def get_fact(self, enterprise_id: int, fact_id: int) -> UsageFact | None:
        """按企业与 fact_id 加载 UsageFact。"""
        # 查询条件始终包含 enterprise_id，避免仅凭自增 id 跨租户读取。
        model = (
            await self._session.execute(
                select(UsageRecord).where(
                    UsageRecord.enterprise_id == enterprise_id,
                    UsageRecord.id == fact_id,
                )
            )
        ).scalar_one_or_none()
        # 找不到记录返回 None，存在记录才转换为脱离 session 的领域事实。
        return _fact_from_model(model) if model is not None else None

    # 业务意图：按企业与 fact_key 加载 UsageFact。
    async def get_fact_by_key(self, enterprise_id: int, fact_key: str) -> UsageFact | None:
        """按企业与 fact_key 加载 UsageFact。"""
        # fact_key 是幂等入口，同样必须与企业键成对查询。
        model = (
            await self._session.execute(
                select(UsageRecord).where(
                    UsageRecord.enterprise_id == enterprise_id,
                    UsageRecord.fact_key == fact_key,
                )
            )
        ).scalar_one_or_none()
        # 未命中时保持幂等查询的空结果语义。
        return _fact_from_model(model) if model is not None else None

    # 业务意图：插入用量事实.
    async def append_fact(self, fact: UsageFact) -> UsageFact:
        """
        插入用量事实.

        依赖 DB 唯一约束做并发幂等；捕获完整性错误映射为 FactConflictError /
        ImmutableFactError。

        Args:
            fact: 领域事实（可无 id）。

        Returns:
            持久化后带 id 的 UsageFact。
        """
        # 准备 scope，作为当前流程的中间状态或输出数据。
        scope = fact.context.scope
        # 准备 identity，作为当前流程的中间状态或输出数据。
        identity = fact.context.model_identity
        # 准备 governance_snapshot，作为当前流程的中间状态或输出数据。
        governance_snapshot = (
            dict(fact.governance_pricing_snapshot) if fact.governance_pricing_snapshot is not None else None
        )
        # 准备 pricing_rule_id，作为当前流程的中间状态或输出数据。
        pricing_rule_id = None
        # 准备 formula_version，作为当前流程的中间状态或输出数据。
        formula_version = None
        # 公式版本与规则身份只从准入冻结的治理计费快照读取。
        if governance_snapshot is not None:
            # 调用 dict 获取 attempt_pricing，供后续业务分支继续处理。
            attempt_pricing = dict(governance_snapshot["attempt_pricing"])
            # 调用 dict 获取 rule，供后续业务分支继续处理。
            rule = dict(attempt_pricing["pricing_rule"])
            # 调用 int 获取 pricing_rule_id，供后续业务分支继续处理。
            pricing_rule_id = int(rule["id"])
            # 调用 str 获取 formula_version，供后续业务分支继续处理。
            formula_version = str(rule["formula_version"])
        # 用 formula_version 守住此处前置约束，不满足合法路径时立即拒绝继续
        if formula_version is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("usage fact formula version is missing")
        # 调用 UsageRecord 获取 model，供后续业务分支继续处理。
        model = UsageRecord(
            enterprise_id=fact.context.enterprise_id,
            request_id=fact.context.request_id,
            provider_attempt_id=fact.context.provider_attempt_id,
            accounting_kind=fact.accounting_kind.value,
            fact_key=fact.fact_key,
            fact_payload_hash=fact.fact_payload_hash,
            reversal_of_id=fact.reversal_of_id,
            replacement_of_id=fact.replacement_of_id,
            correction_group_key=fact.correction_group_key,
            user_id=scope.user_id,
            user_primary_department_id=scope.user_primary_department_id,
            access_key_id=scope.access_key_id,
            accounting_scope=scope.accounting_scope.value,
            department_id=scope.department_id,
            project_id=scope.project_id,
            project_department_allocation_id=scope.project_department_allocation_id,
            scope_snapshot=scope.to_json(),
            provider_id=fact.context.provider_id,
            provider_scope_key=fact.context.provider_scope_key,
            provider_account_id=fact.context.provider_account_id,
            account_scope_key=fact.context.account_scope_key,
            client_type=fact.context.client_type,
            routing_snapshot={
                "routing": dict(fact.context.routing_snapshot),
                "model_identity": identity.to_json(),
                "cost_version_id_at_dispatch": fact.context.cost_version_id_at_dispatch,
            },
            target_pool_id=int(fact.context.routing_snapshot["actual_pool_id"]),
            route_target_id=str(fact.context.routing_snapshot["actual_target_id"]),
            collection_version=int(fact.context.routing_snapshot["collection_version"]),
            account_model_binding_id=int(fact.context.routing_snapshot["account_model_binding_id"]),
            remote_model_id=str(fact.context.routing_snapshot["remote_model_id"]),
            requested_model_raw=identity.requested_model_raw,
            requested_collection_id=identity.requested_collection.id,
            served_collection_id=identity.served_collection.id,
            valuation_model_id=identity.valuation_model.id,
            normalized_service_tier=fact.context.normalized_service_tier,
            collection_alias_id=identity.collection_alias.id,
            quota_eq_rate_catalog_id=fact.context.quota_eq_rate_catalog_id,
            quota_eq_pricing_rule_id=pricing_rule_id,
            stream=fact.context.stream,
            request_count=fact.normalized_quantities.per_request,
            input_tokens=fact.normalized_quantities.input_tokens,
            output_tokens=fact.normalized_quantities.output_tokens,
            cache_read_tokens=fact.normalized_quantities.cache_read_tokens,
            cache_creation_tokens=fact.normalized_quantities.cache_creation_tokens,
            reasoning_tokens=fact.normalized_quantities.reasoning_tokens,
            additional_usage={
                key: format(value, "f") for key, value in fact.normalized_quantities.additional_quantities.items()
            }
            or None,
            usage_quality=fact.usage_quality.value,
            evidence_mode=fact.evidence_mode.value,
            evidence_snapshot=dict(fact.evidence_snapshot),
            quota_eq_amount=fact.quota_eq_amount,
            governance_pricing_snapshot=governance_snapshot,
            raw_usage_snapshot=fact.raw_usage.to_json(),
            normalized_quantity_snapshot=fact.normalized_quantities.to_json(),
            usage_normalization_version=fact.usage_normalization_version,
            valuation_formula_version=formula_version,
            quota_reservation_id=fact.context.quota_reservation_id,
            accounted_at=_db_time(fact.accounted_at),
            archive_tier="hot",
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self._session.add(model)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # flush 触发数据库唯一约束，用于并发幂等冲突检测而不是提前提交事务。
            await self._session.flush()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except IntegrityError as exc:
            # 数据库完整性冲突统一转换为领域 FactConflictError。
            raise FactConflictError("usage_fact_integrity_conflict") from exc
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _fact_from_model(model)

    async def get_usage_outbox(self, enterprise_id: int, fact_id: int) -> OutboxRecord | None:
        """Read the original usage event by its immutable fact identity."""
        row = (
            await self._session.execute(
                select(OutboxEvent).where(
                    OutboxEvent.enterprise_id == enterprise_id,
                    OutboxEvent.aggregate_type == "usage_record",
                    OutboxEvent.aggregate_id == str(fact_id),
                    OutboxEvent.event_type == "usage_valued",
                )
            )
        ).scalar_one_or_none()
        return _outbox_from_model(row) if row is not None else None

    # 业务意图：插入 outbox 事件；event_id 唯一幂等。
    async def append_outbox(self, event: OutboxRecord) -> OutboxRecord:
        """插入 outbox 事件；event_id 唯一幂等。"""
        # 先按 event_id 查询实现同事务内的幂等重放。
        existing = (
            await self._session.execute(select(OutboxEvent).where(OutboxEvent.event_id == event.event_id))
        ).scalar_one_or_none()
        # 根据 existing is not None 选择对应业务分支。
        if existing is not None:
            # 相同事件 id 只能接受相同 payload，避免覆盖已排队事件。
            if existing.payload_hash != event.payload_hash:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise FactConflictError("outbox_payload_conflict")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _outbox_from_model(existing)
        # 调用 OutboxEvent 获取 model，供后续业务分支继续处理。
        model = OutboxEvent(
            event_id=event.event_id,
            enterprise_id=event.enterprise_id,
            aggregate_type="usage_record",
            aggregate_id=event.aggregate_id,
            aggregate_version=1,
            event_type=event.event_type,
            payload_version=event.payload_version,
            payload_hash=event.payload_hash,
            payload=dict(event.payload),
            occurred_at=_db_time(event.occurred_at),
            available_at=_db_time(event.occurred_at),
            publish_attempts=0,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self._session.add(model)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 并发插入仍由唯一约束兜底，保持事件身份不可重复。
            await self._session.flush()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except IntegrityError as exc:
            # 将数据库冲突映射为可由应用服务处理的领域冲突。
            raise FactConflictError("outbox_integrity_conflict") from exc
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _outbox_from_model(model)

    # 业务意图：查询是否已存在针对目标 fact 的冲正或替换。
    async def apply_estimate_correction(self, target: UsageFact, reversal: UsageFact, replacement: UsageFact) -> None:
        """Move the original estimate to the exact amount alongside the immutable facts."""
        from app.domains.accounting.estimate_correction import settle_correction

        await settle_correction(self._session, target, reversal, replacement)

    async def correction_exists(self, enterprise_id: int, target_fact_id: int) -> bool:
        """查询是否已存在针对目标 fact 的冲正或替换。"""
        # reversal/replacement 共用一次查询，调用方可在追加纠错前做幂等判断。
        existing = (
            await self._session.execute(
                select(UsageRecord.id).where(
                    UsageRecord.enterprise_id == enterprise_id,
                    or_(
                        UsageRecord.reversal_of_id == target_fact_id,
                        UsageRecord.replacement_of_id == target_fact_id,
                    ),
                )
            )
        ).first()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return existing is not None


# 业务意图：基于 AsyncSession 的会计工作单元。
class SqlAlchemyAccountingUnitOfWork:
    """基于 AsyncSession 的会计工作单元。"""

    # 业务意图：注入 session 工厂。
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """注入 session 工厂。"""
        # UoW 拥有一次完整事务的 session，并把同一 repository 暴露给应用服务。
        self._session_factory = session_factory
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session: AsyncSession | None = None
        # 准备 self.repository，作为当前流程的中间状态或输出数据。
        self.repository: SqlAlchemyAccountingRepository
        # 准备 self._completed，作为当前流程的中间状态或输出数据。
        self._completed = False

    # 业务意图：打开 session/事务并构造 repository。
    async def __aenter__(self) -> SqlAlchemyAccountingUnitOfWork:
        """打开 session/事务并构造 repository。"""
        # 进入上下文即开启事务，避免事实和 outbox 被拆成两个提交。
        self._session = self._session_factory()
        # 调用 begin 完成当前阶段的外部交互或状态处理。
        await self._session.begin()
        # 调用 SqlAlchemyAccountingRepository 获取 self.repository，供后续业务分支继续处理。
        self.repository = SqlAlchemyAccountingRepository(self._session)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：异常回滚，正常关闭。
    async def __aexit__(self, exc_type, exc, traceback) -> bool | None:
        """异常回滚，正常关闭。"""
        # session 未成功创建时无需重复清理。
        if self._session is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 未显式 commit 的上下文无论正常退出还是异常退出都回滚未完成变更。
        if not self._completed:
            # 根据 exc_type is None 选择对应业务分支。
            if exc_type is None:
                # 调用 rollback 完成当前阶段的外部交互或状态处理。
                await self._session.rollback()
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 rollback 完成当前阶段的外部交互或状态处理。
                await self._session.rollback()
        # 调用 close 完成当前阶段的外部交互或状态处理。
        await self._session.close()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：提交当前事务。
    async def commit(self) -> None:
        """提交当前事务。"""
        # commit 只能在已进入上下文的 UoW 上调用。
        if self._session is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("unit of work is not active")
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await self._session.commit()
        # 准备 self._completed，作为当前流程的中间状态或输出数据。
        self._completed = True

    # 业务意图：回滚当前事务。
    async def rollback(self) -> None:
        """回滚当前事务。"""
        # 显式 rollback 后标记完成，退出上下文不再重复处理该事务。
        if self._session is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("unit of work is not active")
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await self._session.rollback()
        # 准备 self._completed，作为当前流程的中间状态或输出数据。
        self._completed = True


# 业务意图：创建 SqlAlchemyAccountingUnitOfWork 的工厂。
class SqlAlchemyAccountingUnitOfWorkFactory:
    """创建 SqlAlchemyAccountingUnitOfWork 的工厂。"""

    # 业务意图：注入 async_sessionmaker。
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """注入 async_sessionmaker。"""
        # 工厂只保存 session maker，每次调用都创建隔离的 UoW 实例。
        self._session_factory = session_factory

    # 业务意图：返回新的 UoW 实例。
    def __call__(self) -> SqlAlchemyAccountingUnitOfWork:
        """返回新的 UoW 实例。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SqlAlchemyAccountingUnitOfWork(self._session_factory)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "SqlAlchemyAccountingRepository",
    "SqlAlchemyAccountingUnitOfWork",
    "SqlAlchemyAccountingUnitOfWorkFactory",
]
