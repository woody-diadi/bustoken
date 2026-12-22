"""QUOTA-EQ quota transactions, reservations, settlements, and projections."""

# 模块说明：实现 ledger 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 ledger 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 ledger 使用标准接口完成其职责
from decimal import Decimal

# 装配 logging 依赖，使 ledger 使用标准接口完成其职责
import logging

# 装配 Any 依赖，使 ledger 使用标准接口完成其职责
from typing import Any

# Only duplicate immutable identities are recovered locally; deadlocks and other database failures still propagate.
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    ZERO,
    ExemptionCandidate,
    GovernanceError,
    OperationReasonScene,
    QuotaGrantKind,
    QuotaReservationReleaseReason,
    QuotaTransactionActorType,
    QuotaTransactionEventCode,
    ReservationAuthorization,
    ResolvedOperationReason,
    SettlementInstruction,
    cycle_is_open,
    db_time,
    payload_hash,
    quantize_quota_eq,
    utc_now,
)

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    QuotaAccount,
    QuotaAssessmentExemptionAllocation,
    QuotaBalanceProjection,
    QuotaLedgerEntry,
    QuotaReservation,
    QuotaReservationEvent,
    QuotaTransaction,
)

# 复用共享边界 app.domains.governance.overdraft，避免在本模块复制其规则
from app.domains.governance.overdraft import snapshot_limit

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository, ledger_insert_arbitration


# 经 logging.getLogger 取得 logger，供 ledger 后续步骤使用
logger = logging.getLogger(__name__)


def _warn_overdraft(reservation, projection) -> None:
    """Expose incurred debt / exhausted headroom without blocking real settlement."""
    # 经 BoolOp.get 取得 snapshot，供 _warn_overdraft 后续步骤使用
    snapshot = (reservation.estimate_snapshot or {}).get("overdraft")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 snapshot_limit 取得 limit，供 _warn_overdraft 后续步骤使用
        limit = snapshot_limit(snapshot, reservation.quota_cycle_id)
        # 保存 threshold 的阶段状态，供 _warn_overdraft 后续判断与输出复用
        threshold = Decimal(snapshot["warning_ratio"]) if snapshot else Decimal("0.8")
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (GovernanceError, ValueError, KeyError, TypeError):
        # 为 _warn_overdraft 固定 (limit, threshold) 的成员与顺序，后续处理以此集合为边界
        limit, threshold = ZERO, Decimal("0.8")
    # 经 max 取得 used，供 _warn_overdraft 后续步骤使用
    used = max(-projection.available_quota_eq, ZERO)
    # 依据 used、ZERO、limit、threshold 区分处理路径，保证 _warn_overdraft 只执行适用分支
    if used > ZERO and (limit <= ZERO or used >= limit * threshold):
        # 记录 _warn_overdraft 此路径的可观察结果，供问题定位与运行追踪使用
        logger.warning(
            "quota_overdraft_warning enterprise_id=%s account_id=%s request_id=%s policy_version=%s used_quota_eq=%s limit_quota_eq=%s",
            reservation.enterprise_id,
            reservation.quota_account_id,
            reservation.request_id,
            snapshot.get("version") if isinstance(snapshot, dict) else 0,
            used,
            limit,
        )


# 准备 _ACTIVE_RESERVATION_STATUSES，作为当前流程的中间状态或输出数据。
_ACTIVE_RESERVATION_STATUSES = {"active", "partially_settled"}
# 准备 _TERMINAL_RESERVATION_STATUSES，作为当前流程的中间状态或输出数据。
_TERMINAL_RESERVATION_STATUSES = {"settled", "released", "expired", "late_settled"}


# 业务意图：根据租户、幂等键和载荷摘要生成稳定的交易编号。
def _transaction_no(enterprise_id: int, idempotency_key: str, digest: str) -> str:
    """根据租户、幂等键和载荷摘要生成稳定的交易编号。"""
    # 调用 payload_hash 获取 identity_hash，供后续业务分支继续处理。
    identity_hash = payload_hash({"idempotency_key": idempotency_key, "payload_hash": digest})
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"qt-{enterprise_id}-{identity_hash[:20]}"


# 业务意图：按余额不变式计算可用余额：贷记减借记再减冻结。
def _available(projection: QuotaBalanceProjection) -> Decimal:
    """按余额不变式计算可用余额：贷记减借记再减冻结。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return quantize_quota_eq(
        projection.credited_quota_eq - projection.debited_quota_eq - projection.reserved_quota_eq,
        allow_negative=True,
    )


# 业务意图：重新量化投影字段并应用 available = credited - debited - reserved 不变式。
def _refresh_projection(projection: QuotaBalanceProjection) -> None:
    """重新量化投影字段并应用 available = credited - debited - reserved 不变式。"""
    # 每次写入前后都必须满足余额不变式；贷记、借记和冻结非负，可用余额允许为负以表示透支。
    projection.credited_quota_eq = quantize_quota_eq(projection.credited_quota_eq)
    # 调用 quantize_quota_eq 获取 projection.debited_quota_eq，供后续业务分支继续处理。
    projection.debited_quota_eq = quantize_quota_eq(projection.debited_quota_eq)
    # 调用 quantize_quota_eq 获取 projection.reserved_quota_eq，供后续业务分支继续处理。
    projection.reserved_quota_eq = quantize_quota_eq(projection.reserved_quota_eq)
    # 调用 _available 获取 projection.available_quota_eq，供后续业务分支继续处理。
    projection.available_quota_eq = _available(projection)
    # 准备 projection.overdrawn，作为当前流程的中间状态或输出数据。
    projection.overdrawn = projection.available_quota_eq < ZERO


# 业务意图：拒绝向非 active 额度账户写入新的台账或预留事实。
def _assert_account_active(account: QuotaAccount) -> None:
    """拒绝向非 active 额度账户写入新的台账或预留事实。"""
    # 根据 account.status != 'active' 选择对应业务分支。
    if account.status != "active":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("quota_account_inactive", "quota account is not active", status_code=409)


# 业务意图：校验租户、父子层级和允许的额度流向，阻止非法跨层转移。
def _assert_flow(source: QuotaAccount, target: QuotaAccount, transaction_type: str) -> None:
    """校验租户、父子层级和允许的额度流向，阻止非法跨层转移。"""
    # 所有金额都以正数表达，方向由 source/target 决定；回收只能从子账户流回冻结的直接父账户。
    if source.enterprise_id != target.enterprise_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("quota_tenant_mismatch", "quota accounts belong to different enterprises")
    # 根据 transaction_type == 'reclaim' 选择对应业务分支。
    if transaction_type == "reclaim":
        # 根据 source.parent_quota_account_id != target.id 选择对应业务分支。
        if source.parent_quota_account_id != target.id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_reclaim_parent_mismatch", "quota must return to its frozen parent")
        # reclaim 已经由父账户关系确定方向，不再套用向下分配的 scope 白名单。
        return
    # 准备 allowed，作为当前流程的中间状态或输出数据。
    allowed = {
        ("enterprise", "department"),
        ("enterprise", "project_manager"),
        ("enterprise", "project"),
        ("project_manager", "project"),
        ("project", "project_department"),
        ("department", "access_key"),
        ("project_department", "access_key"),
    }
    # 根据 (source.scope_type, target.scope_type) not in allowed 选择对应业务分支。
    if (source.scope_type, target.scope_type) not in allowed:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError(
            "quota_flow_forbidden",
            f"quota flow {source.scope_type}->{target.scope_type} is forbidden",
            status_code=403,
        )
    # 向下分配必须写入目标的冻结父账户，防止同层或跨树转移。
    if target.parent_quota_account_id != source.id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("quota_parent_mismatch", "target account has a different frozen parent")


# 业务意图：Posts immutable ledger facts and maintains rebuildable balance projections.
class QuotaLedgerService:
    """Posts immutable ledger facts and maintains rebuildable balance projections."""

    # 业务意图：绑定治理仓储，所有额度写入都通过同一台账服务完成。
    def __init__(self, repository: SqlAlchemyGovernanceRepository) -> None:
        """绑定治理仓储，所有额度写入都通过同一台账服务完成。"""
        # 准备 self.repository，作为当前流程的中间状态或输出数据。
        self.repository = repository

    # 业务意图：以账户和投影行锁为并发边界，返回可安全修改的账户余额状态。
    async def _locked_account_projection(
        self, enterprise_id: int, account_id: int
    ) -> tuple[QuotaAccount, QuotaBalanceProjection]:
        """以账户和投影行锁为并发边界，返回可安全修改的账户余额状态。"""
        # 调用 account 获取 account，供后续业务分支继续处理。
        account = await self.repository.account(enterprise_id, account_id, lock=True)
        # 账户和投影都加锁后才重新计算 available，避免并发账务使用过期余额。
        if account is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_account_not_found", "quota account was not found", status_code=404)
        # 调用 projection 获取 projection，供后续业务分支继续处理。
        projection = await self.repository.projection(enterprise_id, account_id, lock=True, create=True)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert projection is not None
        # 调用 _refresh_projection 完成当前阶段的外部交互或状态处理。
        _refresh_projection(projection)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return account, projection

    # 业务意图：幂等地追加额度交易和借贷分录，并同步维护受锁保护的余额投影。
    async def post_transaction(
        self,
        *,
        enterprise_id: int,
        transaction_type: str,
        event_code: QuotaTransactionEventCode,
        quota_eq_amount: Decimal | str | int,
        idempotency_key: str,
        source_quota_account_id: int | None = None,
        target_quota_account_id: int | None = None,
        request_id: str | None = None,
        usage_record_id: int | None = None,
        reservation_id: int | None = None,
        quota_cycle_id: int | None = None,
        operator_user_id: int | None = None,
        operation_reason: ResolvedOperationReason | None = None,
        note: str | None = None,
        actor_type: QuotaTransactionActorType | None = None,
        provider_cap_base_included: bool = False,
        provider_cap_exempt: bool = False,
        assessment_exempt: bool = False,
        exemption_policy_version: str | None = None,
        approved_by_user_id: int | None = None,
        approved_at: datetime | None = None,
        reversal_of_id: int | None = None,
        occurred_at: datetime | None = None,
        allow_overdraw: bool = False,
        validate_flow: bool = True,
        business_type: str | None = None,
        source_event_id: str | None = None,
    ) -> QuotaTransaction:
        """Post a transaction after acquiring its account and projection locks."""
        # Public callers always acquire locks; settlement alone can hand off already locked rows.
        return await self._post_transaction(
            enterprise_id=enterprise_id,
            transaction_type=transaction_type,
            event_code=event_code,
            quota_eq_amount=quota_eq_amount,
            idempotency_key=idempotency_key,
            source_quota_account_id=source_quota_account_id,
            target_quota_account_id=target_quota_account_id,
            request_id=request_id,
            usage_record_id=usage_record_id,
            reservation_id=reservation_id,
            quota_cycle_id=quota_cycle_id,
            operator_user_id=operator_user_id,
            operation_reason=operation_reason,
            note=note,
            actor_type=actor_type,
            provider_cap_base_included=provider_cap_base_included,
            provider_cap_exempt=provider_cap_exempt,
            assessment_exempt=assessment_exempt,
            exemption_policy_version=exemption_policy_version,
            approved_by_user_id=approved_by_user_id,
            approved_at=approved_at,
            reversal_of_id=reversal_of_id,
            occurred_at=occurred_at,
            allow_overdraw=allow_overdraw,
            validate_flow=validate_flow,
            business_type=business_type,
            source_event_id=source_event_id,
        )

    async def _post_transaction(
        self,
        *,
        enterprise_id: int,
        transaction_type: str,
        event_code: QuotaTransactionEventCode,
        quota_eq_amount: Decimal | str | int,
        idempotency_key: str,
        source_quota_account_id: int | None = None,
        target_quota_account_id: int | None = None,
        request_id: str | None = None,
        usage_record_id: int | None = None,
        reservation_id: int | None = None,
        quota_cycle_id: int | None = None,
        operator_user_id: int | None = None,
        operation_reason: ResolvedOperationReason | None = None,
        note: str | None = None,
        actor_type: QuotaTransactionActorType | None = None,
        provider_cap_base_included: bool = False,
        provider_cap_exempt: bool = False,
        assessment_exempt: bool = False,
        exemption_policy_version: str | None = None,
        approved_by_user_id: int | None = None,
        approved_at: datetime | None = None,
        reversal_of_id: int | None = None,
        occurred_at: datetime | None = None,
        allow_overdraw: bool = False,
        validate_flow: bool = True,
        business_type: str | None = None,
        source_event_id: str | None = None,
        _locked_balance: tuple[QuotaAccount, QuotaBalanceProjection] | None = None,
    ) -> QuotaTransaction:
        """幂等地追加额度交易和借贷分录，并同步维护受锁保护的余额投影。"""
        # 调用 quantize_quota_eq 获取 amount，供后续业务分支继续处理。
        amount = quantize_quota_eq(quota_eq_amount, allow_zero=False)
        # operation reason 是已解析的租户内快照，落账前再次检查租户边界和 note 一致性。
        if operation_reason is not None and operation_reason.enterprise_id != enterprise_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "operation_reason_scope_forbidden",
                "operation reason belongs to another enterprise",
                status_code=403,
            )
        # 准备 normalized_note，作为当前流程的中间状态或输出数据。
        normalized_note = note.strip() if isinstance(note, str) else None
        # 准备 normalized_note，作为当前流程的中间状态或输出数据。
        normalized_note = normalized_note or None
        # 根据 operation_reason is not None 选择对应业务分支。
        if operation_reason is not None:
            # 调用方省略 note 时继承原因快照；显式传入则必须与快照相同。
            if normalized_note is None:
                # 准备 normalized_note，作为当前流程的中间状态或输出数据。
                normalized_note = operation_reason.note
            # 根据 operation_reason.note != normalized_note 选择对应业务分支。
            elif operation_reason.note != normalized_note:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "operation_reason_note_invalid",
                    "resolved operation reason note changed after validation",
                    status_code=400,
                )
        # 根据 not idempotency_key or len(idempotency_key) > 128 选择对应业务分支。
        if not idempotency_key or len(idempotency_key) > 128:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "idempotency_key_invalid", "Idempotency-Key must contain 1..128 characters", status_code=400
            )
        # 调用 db_time 获取 occurred，供后续业务分支继续处理。
        occurred = db_time(occurred_at or utc_now())
        # 准备 body，作为当前流程的中间状态或输出数据。
        body = {
            "transaction_type": transaction_type,
            "business_type": business_type,
            "source_event_id": source_event_id,
            "event_code": event_code.value,
            "source_quota_account_id": source_quota_account_id,
            "target_quota_account_id": target_quota_account_id,
            "quota_eq_amount": format(amount, "f"),
            "request_id": request_id,
            "usage_record_id": usage_record_id,
            "reservation_id": reservation_id,
            "quota_cycle_id": quota_cycle_id,
            "operation_reason_id": operation_reason.id if operation_reason else None,
            "operation_reason_scene": operation_reason.scene.value if operation_reason else None,
            "note": normalized_note,
            "provider_cap_base_included": provider_cap_base_included,
            "provider_cap_exempt": provider_cap_exempt,
            "assessment_exempt": assessment_exempt,
            "exemption_policy_version": exemption_policy_version,
            "reversal_of_id": reversal_of_id,
        }
        # 调用 payload_hash 获取 digest，供后续业务分支继续处理。
        digest = payload_hash(body)
        # 幂等键由 enterprise_id + idempotency_key 组成唯一范围；同载荷命中时复用原交易，摘要不同则报冲突。
        existing = await self.repository.transaction_by_key(enterprise_id, idempotency_key, lock=True)
        # 根据 existing is not None 选择对应业务分支。
        if existing is not None:
            # 根据 existing.payload_hash != digest 选择对应业务分支。
            if existing.payload_hash != digest:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError("idempotency_conflict", "Idempotency-Key was reused with a different payload")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return existing

        # 先按账户 ID 排序加锁，降低并发转账的死锁概率，并以写入前可用余额作为扣减依据。
        account_ids = [value for value in (source_quota_account_id, target_quota_account_id) if value is not None]
        # Only _settle passes rows it just locked in this same unit of work; no state is retained on the service.
        if _locked_balance is None:
            # 异步调用完成后保留 accounts，供 _post_transaction 后续步骤使用
            accounts = await self.repository.accounts(enterprise_id, account_ids, lock=True)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 保存 (account, balance) 的阶段状态，供 _post_transaction 后续判断与输出复用
            account, balance = _locked_balance
            # A handed-off balance must be exactly this single-account posting, never a transfer or another tenant.
            if (
                set(account_ids) != {account.id}
                or account.enterprise_id != enterprise_id
                or balance.enterprise_id != enterprise_id
                or balance.quota_account_id != account.id
            ):
                # 终止 _post_transaction 此条失败路径，将异常交给调用方决定后续处理
                raise GovernanceError("quota_tenant_mismatch", "locked settlement balance does not match posting")
            # 为 _post_transaction 固定 accounts 的成员与顺序，后续处理以此集合为边界
            accounts = [account]
        # 准备 by_id，作为当前流程的中间状态或输出数据。
        by_id = {account.id: account for account in accounts}
        # 根据 len(by_id) != len(set(account_ids)) 选择对应业务分支。
        if len(by_id) != len(set(account_ids)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_account_not_found", "one or more quota accounts were not found", status_code=404
            )
        # 准备 source，作为当前流程的中间状态或输出数据。
        source = by_id.get(source_quota_account_id) if source_quota_account_id is not None else None
        # 准备 target，作为当前流程的中间状态或输出数据。
        target = by_id.get(target_quota_account_id) if target_quota_account_id is not None else None
        # 遍历 accounts，逐项执行当前集合的处理逻辑。
        for account in accounts:
            # 调用 _assert_account_active 完成当前阶段的外部交互或状态处理。
            _assert_account_active(account)
        # 根据 transaction_type in {'allocation', 'reclaim'} 选择对应业务分支。
        if transaction_type in {"allocation", "reclaim"}:
            # 转账必须同时命中来源和目标，并按额度树规则校验父子方向。
            if source is None or target is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "quota_transaction_shape_invalid", "allocation and reclaim require source and target"
                )
            # 根据 validate_flow 选择对应业务分支。
            if validate_flow:
                # 调用 _assert_flow 完成当前阶段的外部交互或状态处理。
                _assert_flow(source, target, transaction_type)
        # 根据 transaction_type in {'period_credit', 'manual_credit', 'quota_grant'} 选择对应业务分支。
        elif transaction_type in {"period_credit", "manual_credit", "quota_grant"}:
            # 外部或人工入账只能进入企业根账户，不能直接伪造下游余额。
            if source is not None or target is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError("quota_transaction_shape_invalid", "credit requires only a target account")
            # 根据 target.scope_type != 'enterprise' 选择对应业务分支。
            if target.scope_type != "enterprise":
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "quota_external_credit_scope_invalid", "external credit may only fund an enterprise root"
                )
        # 根据 transaction_type in {'usage_settlement', 'late_usage_settlement', 'expiry'} 选择对应业务分支。
        elif transaction_type in {"usage_settlement", "late_usage_settlement", "expiry"}:
            # 消费、迟结算和期后释放都只从一个来源账户产生借记。
            if source is None or target is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError("quota_transaction_shape_invalid", "debit requires only a source account")
        # 根据 transaction_type not in {'adjustment', 'reversal'} 选择对应业务分支。
        elif transaction_type not in {"adjustment", "reversal"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_transaction_type_invalid", "unsupported quota transaction type", status_code=400
            )
        # 根据 source is None and target is None 选择对应业务分支。
        if source is None and target is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_transaction_shape_invalid", "quota transaction has no affected account")
        # 根据 transaction_type == 'quota_grant' 选择对应业务分支。
        if transaction_type == "quota_grant":
            # grant 的业务类型与外部 source event 是强制审计字段，其他交易不能携带它们。
            try:
                # 调用 QuotaGrantKind 获取 grant_kind，供后续业务分支继续处理。
                grant_kind = QuotaGrantKind(str(business_type))
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except ValueError:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "quota_grant_business_type_invalid",
                    "quota grant business type is invalid",
                    status_code=400,
                ) from None
            # 根据 not source_event_id or len(source_event_id) > 96 选择对应业务分支。
            if not source_event_id or len(source_event_id) > 96:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "quota_grant_source_event_invalid",
                    "quota grant source event must contain 1..96 characters",
                    status_code=400,
                )
            # 准备 business_type，作为当前流程的中间状态或输出数据。
            business_type = grant_kind.value
        # 根据 business_type is not None or source_event_id is not None 选择对应业务分支。
        elif business_type is not None or source_event_id is not None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_grant_source_forbidden",
                "grant source fields are only valid for quota grants",
                status_code=400,
            )
        # 根据 provider_cap_exempt and (not provider_cap_base_included or not assessment_exempt… 选择对应业务分支。
        if provider_cap_exempt and (
            not provider_cap_base_included
            or not assessment_exempt
            or not exemption_policy_version
            or approved_by_user_id is None
            or approved_at is None
        ):
            # 豁免只能由带有基础 cap、策略版本和审批人/时间的完整证据触发。
            raise GovernanceError(
                "quota_exemption_approval_required", "provider cap exemption requires approval evidence"
            )

        # 准备 projections，作为当前流程的中间状态或输出数据。
        projections: dict[int, QuotaBalanceProjection] = {}
        # 每个受影响账户都取锁并刷新投影，后续借贷分录在同一快照上更新。
        for account_id in sorted(set(account_ids)):
            # Settlement already owns this row lock; ordinary postings keep their sorted locking reads.
            projection = (
                _locked_balance[1]
                if _locked_balance is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else await self.repository.projection(enterprise_id, account_id, lock=True, create=True)
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert projection is not None
            # 调用 _refresh_projection 完成当前阶段的外部交互或状态处理。
            _refresh_projection(projection)
            # 准备 projections[account_id]，作为当前流程的中间状态或输出数据。
            projections[account_id] = projection
        # 根据 source is not None and (not allow_overdraw) and (projections[source.id].available… 选择对应业务分支。
        if source is not None and not allow_overdraw and projections[source.id].available_quota_eq < amount:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_insufficient",
                "quota account has insufficient available QUOTA-EQ",
                status_code=429,
                details={"available_quota_eq": format(projections[source.id].available_quota_eq, "f")},
            )

        # 调用 QuotaTransaction 获取 transaction，供后续业务分支继续处理。
        transaction = QuotaTransaction(
            enterprise_id=enterprise_id,
            transaction_no=_transaction_no(enterprise_id, idempotency_key, digest),
            idempotency_key=idempotency_key,
            payload_hash=digest,
            transaction_type=transaction_type,
            business_type=business_type,
            source_event_id=source_event_id,
            source_quota_account_id=source_quota_account_id,
            target_quota_account_id=target_quota_account_id,
            quota_eq_amount=amount,
            request_id=request_id,
            usage_record_id=usage_record_id,
            reservation_id=reservation_id,
            quota_cycle_id=quota_cycle_id,
            operator_user_id=operator_user_id,
            actor_type=(
                actor_type
                or (
                    QuotaTransactionActorType.USER if operator_user_id is not None else QuotaTransactionActorType.SYSTEM
                )
            ).value,
            event_code=event_code.value,
            operation_reason_id=operation_reason.id if operation_reason else None,
            operation_reason_scene=operation_reason.scene.value if operation_reason else None,
            note=normalized_note,
            provider_cap_base_included=provider_cap_base_included,
            provider_cap_exempt=provider_cap_exempt,
            assessment_exempt=assessment_exempt,
            exemption_policy_version=exemption_policy_version,
            approved_by_user_id=approved_by_user_id,
            approved_at=db_time(approved_at) if approved_at is not None else None,
            reversal_of_id=reversal_of_id,
            occurred_at=occurred,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self.repository.add(transaction)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.repository.flush()

        # 准备 entry_no，作为当前流程的中间状态或输出数据。
        entry_no = 0
        # 根据 source is not None 选择对应业务分支。
        if source is not None:
            # 来源分录先写 debit，再同步投影，形成可重建的扣减事实。
            entry_no += 1
            # 调用 QuotaLedgerEntry 获取 entry，供后续业务分支继续处理。
            entry = QuotaLedgerEntry(
                enterprise_id=enterprise_id,
                transaction_id=transaction.id,
                quota_account_id=source.id,
                entry_no=entry_no,
                direction="debit",
                quota_eq_amount=amount,
                occurred_at=occurred,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self.repository.add(entry)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await self.repository.flush()
            # 准备 projection，作为当前流程的中间状态或输出数据。
            projection = projections[source.id]
            # 借记金额始终为正数；变动后 debited 增加 amount，available 必须恰好减少 amount。
            projection.debited_quota_eq = quantize_quota_eq(projection.debited_quota_eq + amount)
            # 准备 projection.last_ledger_entry_id，作为当前流程的中间状态或输出数据。
            projection.last_ledger_entry_id = entry.id
            # 调用 _refresh_projection 完成当前阶段的外部交互或状态处理。
            _refresh_projection(projection)
        # 根据 target is not None 选择对应业务分支。
        if target is not None:
            # 目标分录写 credit；与来源分录共用交易头和 entry_no 顺序。
            entry_no += 1
            # 调用 QuotaLedgerEntry 获取 entry，供后续业务分支继续处理。
            entry = QuotaLedgerEntry(
                enterprise_id=enterprise_id,
                transaction_id=transaction.id,
                quota_account_id=target.id,
                entry_no=entry_no,
                direction="credit",
                quota_eq_amount=amount,
                occurred_at=occurred,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self.repository.add(entry)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await self.repository.flush()
            # 准备 projection，作为当前流程的中间状态或输出数据。
            projection = projections[target.id]
            # 贷记金额始终为正数；变动后 credited 增加 amount，available 必须恰好增加 amount。
            # In-period top-ups increase the total available for provider caps once.
            # Issuance and scheduled funding set their own cycle base at creation.
            if target.scope_type == "access_key" and quota_cycle_id is None and transaction_type == "allocation":
                cycle = await self.repository.active_cycle(enterprise_id, target.id, lock=True)
                if cycle is not None and cycle_is_open(cycle, await self.repository.database_time()):
                    cycle.credited_quota_eq = quantize_quota_eq(cycle.credited_quota_eq + amount)
                    transaction.quota_cycle_id = cycle.id
                    transaction.provider_cap_base_included = True
                elif cycle is not None or operator_user_id is not None:
                    raise GovernanceError(
                        "quota_cycle_unavailable", "the Key has no open budget for additional funds", status_code=409
                    )
            projection.credited_quota_eq = quantize_quota_eq(projection.credited_quota_eq + amount)
            # 准备 projection.last_ledger_entry_id，作为当前流程的中间状态或输出数据。
            projection.last_ledger_entry_id = entry.id
            # 调用 _refresh_projection 完成当前阶段的外部交互或状态处理。
            _refresh_projection(projection)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return transaction

    # 业务意图：Grant temporary QUOTA-EQ once per external source event.
    async def grant_quota(
        self,
        *,
        enterprise_id: int,
        quota_account_id: int,
        grant_kind: QuotaGrantKind | str,
        source_event_id: str,
        quota_eq_amount: Decimal | str | int,
        operation_reason: ResolvedOperationReason,
        operator_user_id: int,
        note: str | None = None,
        occurred_at: datetime | None = None,
    ) -> QuotaTransaction:
        """Grant temporary QUOTA-EQ once per external source event."""
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 QuotaGrantKind 获取 kind，供后续业务分支继续处理。
            kind = QuotaGrantKind(grant_kind)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_grant_business_type_invalid",
                "quota grant business type is invalid",
                status_code=400,
            ) from None
        # source event 经过裁剪后作为跨系统幂等依据，不能接受空值。
        normalized_source_event_id = source_event_id.strip() if isinstance(source_event_id, str) else ""
        # 根据 not normalized_source_event_id 选择对应业务分支。
        if not normalized_source_event_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_grant_source_event_invalid",
                "quota grant source event must contain 1..96 characters",
                status_code=400,
            )
        # 根据 operation_reason.scene is not OperationReasonScene.QUOTA_GRANT or operation_reaso… 选择对应业务分支。
        if operation_reason.scene is not OperationReasonScene.QUOTA_GRANT or operation_reason.code != kind.value:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_grant_reason_mismatch",
                "quota grant reason must match its business type",
                status_code=400,
            )
        # 不同 grant kind 使用固定事件码，避免业务类型与账务审计含义漂移。
        event_codes = {
            QuotaGrantKind.TEMPORARY_DISCOUNT: (QuotaTransactionEventCode.TEMPORARY_DISCOUNT_GRANT),
            QuotaGrantKind.SERVICE_COMPENSATION: (QuotaTransactionEventCode.SERVICE_COMPENSATION_GRANT),
            QuotaGrantKind.MANUAL_ENTITLEMENT: (QuotaTransactionEventCode.MANUAL_ENTITLEMENT_GRANT),
        }
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self.post_transaction(
            enterprise_id=enterprise_id,
            transaction_type="quota_grant",
            event_code=event_codes[kind],
            quota_eq_amount=quota_eq_amount,
            idempotency_key=(
                "quota-grant:"
                + payload_hash(
                    {
                        "business_type": kind.value,
                        "source_event_id": normalized_source_event_id,
                    }
                )
            ),
            target_quota_account_id=quota_account_id,
            operator_user_id=operator_user_id,
            operation_reason=operation_reason,
            note=note,
            actor_type=QuotaTransactionActorType.USER,
            business_type=kind.value,
            source_event_id=normalized_source_event_id,
            occurred_at=occurred_at,
            validate_flow=False,
        )

    # 业务意图：为选定路由的单次 attempt 冻结 QUOTA-EQ，并追加幂等事件。
    async def create_reservation(self, authorization: ReservationAuthorization) -> QuotaReservation:
        """Authorize one attempt without locking absent identities shared by independent accounts."""
        # Domain fakes have no InnoDB gaps; SQL paths arbitrate newly inserted identities within a savepoint.
        if not isinstance(self.repository, SqlAlchemyGovernanceRepository):
            # 将 self._create_reservation、authorization 交还调用方，作为 create_reservation 的处理结果
            return await self._create_reservation(authorization)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await self.repository.session.flush()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 使用独立 savepoint 隔离局部失败，外层事务仍负责最终提交或回滚
            async with self.repository.session.begin_nested():
                # 经 ledger_insert_arbitration.set 取得 token，供 create_reservation 后续步骤使用
                token = ledger_insert_arbitration.set(True)
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 将 self._create_reservation、authorization 交还调用方，作为 create_reservation 的处理结果
                    return await self._create_reservation(authorization)
                # 无论前面成功或失败，均执行此处的最终收尾
                finally:
                    # Restore locking semantics before a current-read replay or the next caller operation.
                    ledger_insert_arbitration.reset(token)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (IntegrityError, GovernanceError) as error:
            # A stale RR snapshot can miss an existing reservation and either collide or see already-consumed balance.
            duplicate = isinstance(error, IntegrityError) and getattr(error.orig, "args", (None,))[0] == 1062
            # 保存 insufficient 的阶段状态，供 create_reservation 后续判断与输出复用
            insufficient = isinstance(error, GovernanceError) and error.code == "quota_insufficient"
            # 用 duplicate、insufficient 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not (duplicate or insufficient):
                # 终止 create_reservation 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 异步调用完成后保留 existing，供 create_reservation 后续步骤使用
            existing = await self.repository.reservation_by_request(
                authorization.enterprise_id, authorization.request_id, authorization.attempt_no, lock=True
            )
            # Never turn unrelated constraints or genuine insufficient funds into an authorization.
            if existing is None:
                # 终止 create_reservation 此条失败路径，将异常交给调用方决定后续处理
                raise
            # The original digest validation distinguishes a true replay from changed authorization parameters.
            return await self._create_reservation(authorization)

    async def _create_reservation(self, authorization: ReservationAuthorization) -> QuotaReservation:
        """为选定路由的单次 attempt 冻结 QUOTA-EQ，并追加幂等事件。"""
        # 调用 quantize_quota_eq 获取 amount，供后续业务分支继续处理。
        amount = quantize_quota_eq(authorization.estimated_quota_eq)
        # 调用 _locked_account_projection 获取 (account, projection)，供后续业务分支继续处理。
        account, projection = await self._locked_account_projection(
            authorization.enterprise_id, authorization.quota_account_id
        )
        # 调用 _assert_account_active 完成当前阶段的外部交互或状态处理。
        _assert_account_active(account)
        # 预留必须落在其 access key 的专属账户，不允许借用父账户或其他 Key 账户。
        if account.scope_type != "access_key" or account.access_key_id != authorization.access_key_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_account_scope_invalid", "reservation must use the access key's unique account")
        # 调用 dict 获取 snapshot，供后续业务分支继续处理。
        snapshot = dict(authorization.estimate_snapshot)
        # 调用 payload_hash 获取 digest，供后续业务分支继续处理。
        digest = payload_hash(
            {
                "request_id": authorization.request_id,
                "attempt_no": authorization.attempt_no,
                "quota_account_id": authorization.quota_account_id,
                "access_key_id": authorization.access_key_id,
                "estimated_quota_eq": format(amount, "f"),
                "pricing_rule_id": authorization.pricing_rule_id,
                "pricing_rule_checksum": authorization.pricing_rule_checksum,
                "provider_id": authorization.provider_id,
                "provider_account_id": authorization.provider_account_id,
                "provider_model_id": authorization.provider_model_id,
                "requested_collection_id": authorization.requested_collection_id,
                "service_tier": authorization.service_tier,
                "estimate_snapshot": snapshot,
                "max_billable_attempts": authorization.max_billable_attempts,
                "quota_cycle_id": authorization.quota_cycle_id,
            }
        )
        # 准备 snapshot['governance_payload_hash']，作为当前流程的中间状态或输出数据。
        snapshot["governance_payload_hash"] = digest
        # request + attempt 在企业内唯一；同 attempt 重放必须保持路由和规则不变。
        existing = await self.repository.reservation_by_request(
            authorization.enterprise_id,
            authorization.request_id,
            authorization.attempt_no,
            lock=True,
        )
        # 根据 existing is not None 选择对应业务分支。
        if existing is not None:
            # 根据 existing.estimate_snapshot.get('governance_payload_hash') != digest 选择对应业务分支。
            if existing.estimate_snapshot.get("governance_payload_hash") != digest:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError("idempotency_conflict", "attempt reservation payload changed")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return existing
        # 首次预留才检查尝试上限和余额，重放请求直接复用已有事实。
        if authorization.max_billable_attempts <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "max_billable_attempts_invalid", "max billable attempts must be positive", status_code=400
            )
        # 根据 projection.available_quota_eq < amount 选择对应业务分支。
        limit = snapshot_limit(snapshot.get("overdraft"), authorization.quota_cycle_id)
        # 用 projection.available_quota_eq、amount、limit 守住此处前置约束，不满足合法路径时立即拒绝继续
        if projection.available_quota_eq - amount < -limit:
            # 终止 _create_reservation 此条失败路径，将异常交给调用方决定后续处理
            raise GovernanceError(
                "quota_insufficient",
                "insufficient QUOTA-EQ for admission",
                status_code=429,
                details={
                    "overdraft_limit_quota_eq": format(limit, "f"),
                    "available_quota_eq": format(projection.available_quota_eq, "f"),
                },
            )
        # 冻结后 available >= -limit；reserved 增加 amount，available 按同额减少，不制造贷记。
        reservation = QuotaReservation(
            enterprise_id=authorization.enterprise_id,
            request_id=authorization.request_id,
            attempt_no=authorization.attempt_no,
            quota_account_id=authorization.quota_account_id,
            access_key_id=authorization.access_key_id,
            quota_cycle_id=authorization.quota_cycle_id,
            pricing_rule_id=authorization.pricing_rule_id,
            pricing_rule_checksum=authorization.pricing_rule_checksum,
            provider_id=authorization.provider_id,
            provider_account_id=authorization.provider_account_id,
            provider_model_id=authorization.provider_model_id,
            requested_collection_id=authorization.requested_collection_id,
            estimate_valuation_policy="requested_model",
            estimate_valuation_model_id=authorization.requested_collection_id,
            service_tier=authorization.service_tier,
            estimate_snapshot=snapshot,
            estimated_quota_eq=amount,
            authorized_quota_eq=amount,
            retry_reservation_policy=authorization.retry_reservation_policy,
            max_billable_attempts=1,
            settled_quota_eq=ZERO,
            remaining_reserved_quota_eq=amount,
            released_unused_quota_eq=ZERO,
            overrun_quota_eq=ZERO,
            status="active",
            expires_at=db_time(authorization.expires_at),
            heartbeat_at=db_time(utc_now()),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self.repository.add(reservation)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.repository.flush()
        # 调用 QuotaReservationEvent 获取 event，供后续业务分支继续处理。
        event = QuotaReservationEvent(
            enterprise_id=authorization.enterprise_id,
            reservation_id=reservation.id,
            event_key=(
                f"reservation:{authorization.enterprise_id}:{authorization.request_id}:{authorization.attempt_no}"
            ),
            payload_hash=digest,
            event_type="reserved",
            reserved_delta_quota_eq=amount,
            settled_delta_quota_eq=ZERO,
            usage_record_id=None,
            quota_transaction_id=None,
            from_status=None,
            to_status="active",
            occurred_at=db_time(utc_now()),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self.repository.add(event)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.repository.flush()
        # reserved_delta 为正表示冻结；投影重算后必须仍满足 credited - debited - reserved。
        projection.reserved_quota_eq = quantize_quota_eq(projection.reserved_quota_eq + amount)
        # 准备 projection.last_reservation_event_id，作为当前流程的中间状态或输出数据。
        projection.last_reservation_event_id = event.id
        # 调用 _refresh_projection 完成当前阶段的外部交互或状态处理。
        _refresh_projection(projection)
        # 调用 _warn_overdraft 完成 _create_reservation 此阶段的边界操作
        _warn_overdraft(reservation, projection)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return reservation

    # 业务意图：按事件幂等键增加重试授权和冻结，不能超过最大尝试数或可用余额。
    async def increase_reservation(
        self,
        *,
        enterprise_id: int,
        reservation_id: int,
        additional_quota_eq: Decimal | str | int,
        event_key: str,
        occurred_at: datetime | None = None,
    ) -> QuotaReservation:
        """按事件幂等键增加重试授权和冻结，不能超过最大尝试数或可用余额。"""
        # 调用 quantize_quota_eq 获取 amount，供后续业务分支继续处理。
        amount = quantize_quota_eq(additional_quota_eq)
        # event_key 由企业、预留和业务重试事件组成；同摘要重试复用，摘要变化报告幂等冲突。
        existing_event = await self.repository.reservation_event_by_key(enterprise_id, event_key, lock=True)
        # 调用 payload_hash 获取 digest，供后续业务分支继续处理。
        digest = payload_hash(
            {"reservation_id": reservation_id, "additional_quota_eq": format(amount, "f"), "event_key": event_key}
        )
        # 根据 existing_event is not None 选择对应业务分支。
        if existing_event is not None:
            # 根据 existing_event.payload_hash != digest 选择对应业务分支。
            if existing_event.payload_hash != digest:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError("idempotency_conflict", "retry reservation event payload changed")
            # 调用 reservation 获取 reservation，供后续业务分支继续处理。
            reservation = await self.repository.reservation(enterprise_id, reservation_id)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert reservation is not None
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return reservation
        # 没有既有事件时才锁定预留并计算新的授权次数，保证 retry 事件幂等。
        reservation = await self.repository.reservation(enterprise_id, reservation_id, lock=True)
        # 根据 reservation is None 选择对应业务分支。
        if reservation is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_reservation_not_found", "quota reservation was not found", status_code=404)
        # 调用 _locked_account_projection 获取 (account, projection)，供后续业务分支继续处理。
        account, projection = await self._locked_account_projection(enterprise_id, reservation.quota_account_id)
        # 调用 _assert_account_active 完成当前阶段的外部交互或状态处理。
        _assert_account_active(account)
        # 根据 reservation.status not in _ACTIVE_RESERVATION_STATUSES 选择对应业务分支。
        if reservation.status not in _ACTIVE_RESERVATION_STATUSES:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_reservation_terminal", "terminal reservation cannot be increased")
        # 调用 reservation_events 获取 events，供后续业务分支继续处理。
        events = await self.repository.reservation_events(enterprise_id, reservation.id)
        # 准备 authorized_attempts，作为当前流程的中间状态或输出数据。
        authorized_attempts = 1 + sum(
            event.event_type == "reservation_increased" and not event.event_key.startswith("pending-liability:")
            for event in events
        )
        # 每个 reservation_increased 代表一次额外可计费尝试，不能突破声明的上限。
        if authorized_attempts >= reservation.max_billable_attempts:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_retry_limit_reached", "maximum billable attempts already authorized", status_code=409
            )
        # 根据 projection.available_quota_eq < amount 选择对应业务分支。
        if projection.available_quota_eq - amount < -snapshot_limit(
            (reservation.estimate_snapshot or {}).get("overdraft"), reservation.quota_cycle_id
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_retry_insufficient", "retry could not obtain additional QUOTA-EQ", status_code=429
            )
        # 重试冻结只接受正数；授权、剩余冻结和投影 reserved 同步增加，available 同额减少。
        previous = reservation.status
        # 调用 quantize_quota_eq 获取 reservation.authorized_quota_eq，供后续业务分支继续处理。
        reservation.authorized_quota_eq = quantize_quota_eq(reservation.authorized_quota_eq + amount)
        # 调用 quantize_quota_eq 获取 reservation.remaining_reserved_quota_eq，供后续业务分支继续处理。
        reservation.remaining_reserved_quota_eq = quantize_quota_eq(reservation.remaining_reserved_quota_eq + amount)
        # 调用 QuotaReservationEvent 获取 event，供后续业务分支继续处理。
        event = QuotaReservationEvent(
            enterprise_id=enterprise_id,
            reservation_id=reservation.id,
            event_key=event_key,
            payload_hash=digest,
            event_type="reservation_increased",
            reserved_delta_quota_eq=amount,
            settled_delta_quota_eq=ZERO,
            usage_record_id=None,
            quota_transaction_id=None,
            from_status=previous,
            to_status=previous,
            occurred_at=db_time(occurred_at or utc_now()),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self.repository.add(event)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.repository.flush()
        # 调用 quantize_quota_eq 获取 projection.reserved_quota_eq，供后续业务分支继续处理。
        projection.reserved_quota_eq = quantize_quota_eq(projection.reserved_quota_eq + amount)
        # 准备 projection.last_reservation_event_id，作为当前流程的中间状态或输出数据。
        projection.last_reservation_event_id = event.id
        # 调用 _refresh_projection 完成当前阶段的外部交互或状态处理。
        _refresh_projection(projection)
        # 调用 _warn_overdraft 完成 increase_reservation 此阶段的边界操作
        _warn_overdraft(reservation, projection)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return reservation

    # 业务意图：更新已关闭周期的释放、迟结算和剩余责任，并按策略处理期后释放。
    async def _refresh_closed_cycle(
        self,
        reservation: QuotaReservation,
        *,
        released_quota_eq: Decimal = ZERO,
        late_settled_quota_eq: Decimal = ZERO,
        release_event_id: int | None = None,
    ) -> None:
        """更新已关闭周期的释放、迟结算和剩余责任，并按策略处理期后释放。"""
        # 根据 reservation.quota_cycle_id is None 选择对应业务分支。
        if reservation.quota_cycle_id is None:
            # 未绑定周期的预留不会参与期后责任追踪。
            return
        # 调用 cycle 获取 cycle，供后续业务分支继续处理。
        cycle = await self.repository.cycle(
            reservation.enterprise_id,
            reservation.quota_cycle_id,
            lock=True,
        )
        # 根据 cycle is None or cycle.status not in {'closed', 'closed_with_pending_liability'} 选择对应业务分支。
        if cycle is None or cycle.status not in {"closed", "closed_with_pending_liability"}:
            # 只有已关闭且可能有责任的周期才需要累计 late/release 统计。
            return
        # 调用 quantize_quota_eq 获取 released，供后续业务分支继续处理。
        released = quantize_quota_eq(released_quota_eq)
        # 调用 quantize_quota_eq 获取 late_settled，供后续业务分支继续处理。
        late_settled = quantize_quota_eq(late_settled_quota_eq)
        # 根据 released > ZERO 选择对应业务分支。
        if released > ZERO:
            # 关闭后释放写成 expiry 交易，金额回到旧周期的审计链而非新周期。
            cycle.released_after_close_quota_eq = quantize_quota_eq(cycle.released_after_close_quota_eq + released)
            # 关闭后释放仍属于旧周期，必须追加 expiry，不能成为新周期余额。
            transaction = await self.post_transaction(
                enterprise_id=reservation.enterprise_id,
                transaction_type="expiry",
                quota_eq_amount=released,
                idempotency_key=(f"cycle-release-expiry:{cycle.id}:{reservation.id}:{release_event_id or 0}"),
                source_quota_account_id=reservation.quota_account_id,
                reservation_id=reservation.id,
                quota_cycle_id=cycle.id,
                event_code=QuotaTransactionEventCode.CYCLE_POST_CLOSE_RELEASE_EXPIRY,
                actor_type=QuotaTransactionActorType.WORKER,
                allow_overdraw=True,
                validate_flow=False,
            )
            # 调用 quantize_quota_eq 获取 cycle.expired_quota_eq，供后续业务分支继续处理。
            cycle.expired_quota_eq = quantize_quota_eq(cycle.expired_quota_eq + transaction.quota_eq_amount)
        # 根据 late_settled > ZERO 选择对应业务分支。
        if late_settled > ZERO:
            # 调用 quantize_quota_eq 获取 cycle.late_settled_quota_eq，供后续业务分支继续处理。
            cycle.late_settled_quota_eq = quantize_quota_eq(cycle.late_settled_quota_eq + late_settled)
        # 调用 cycle_liability 获取 liability，供后续业务分支继续处理。
        liability = await self.repository.cycle_liability(
            reservation.enterprise_id,
            cycle.id,
        )
        # 调用 quantize_quota_eq 获取 cycle.reservation_liability_quota_eq，供后续业务分支继续处理。
        cycle.reservation_liability_quota_eq = quantize_quota_eq(liability)
        # 最后一笔冻结责任消失后，周期才能从 pending liability 恢复为 closed。
        if cycle.reservation_liability_quota_eq == ZERO:
            # 准备 cycle.status，作为当前流程的中间状态或输出数据。
            cycle.status = "closed"

    # 业务意图：将实际用量、替代、冲正或迟到结算写入台账并消费对应冻结。
    async def settle(self, enterprise_id: int, instruction: SettlementInstruction) -> QuotaReservation:
        """Settle atomically without locking absent immutable identities across unrelated accounts."""
        # In-memory repositories do not have SQL gap locks or savepoints; preserve their domain-only execution.
        if not isinstance(self.repository, SqlAlchemyGovernanceRepository):
            # 将 self._settle、enterprise_id、instruction 交还调用方，作为 settle 的处理结果
            return await self._settle(enterprise_id, instruction)
        # begin_nested also flushes; keep caller-owned failures outside duplicate recovery before a savepoint exists.
        await self.repository.session.flush()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # Flush caller-owned facts before the savepoint; only this settlement is rolled back on a duplicate.
            async with self.repository.session.begin_nested():
                # 经 ledger_insert_arbitration.set 取得 token，供 settle 后续步骤使用
                token = ledger_insert_arbitration.set(True)
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 将 self._settle、enterprise_id、instruction 交还调用方，作为 settle 的处理结果
                    return await self._settle(enterprise_id, instruction)
                # 无论前面成功或失败，均执行此处的最终收尾
                finally:
                    # Request-local opt-in cannot leak into unrelated operations or duplicate recovery reads.
                    ledger_insert_arbitration.reset(token)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except IntegrityError as error:
            # A stale RR read view can miss a prior committed settlement after waiting for the reservation lock.
            # The unique constraint detects that race; all tentative balance/event changes have now rolled back.
            if getattr(error.orig, "args", (None,))[0] != 1062:
                # 终止 settle 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 保存 event_key 的阶段状态，供 settle 后续判断与输出复用
            event_key = (
                f"settlement:{enterprise_id}:{instruction.reservation_id}:"
                f"{instruction.usage_record_id}:{instruction.accounting_kind}"
            )
            # 异步调用完成后保留 existing，供 settle 后续步骤使用
            existing = await self.repository.reservation_event_by_key(enterprise_id, event_key, lock=True)
            # Unrelated unique violations are never converted to successful replay or retried.
            if existing is None:
                # 终止 settle 此条失败路径，将异常交给调用方决定后续处理
                raise
            # Only the settlement's locked mutable rows are refreshed by the recovery pass, never unrelated caller objects.
            reservation = await self.repository.reservation(enterprise_id, instruction.reservation_id, lock=True)
            # 依据 reservation 区分处理路径，保证 settle 只执行适用分支
            if reservation is not None:
                # 从数据库重新读取实体状态
                await self.repository.session.refresh(reservation, with_for_update=True)
                # 异步调用完成后保留 projection，供 settle 后续步骤使用
                projection = await self.repository.projection(enterprise_id, reservation.quota_account_id, lock=True)
                # 依据 projection 区分处理路径，保证 settle 只执行适用分支
                if projection is not None:
                    # 从数据库重新读取实体状态
                    await self.repository.session.refresh(projection, with_for_update=True)
            # Existing immutable identity is now read using current locks; the original payload check decides replay/conflict.
            return await self._settle(enterprise_id, instruction)

    async def _settle(self, enterprise_id: int, instruction: SettlementInstruction) -> QuotaReservation:
        """将实际用量、替代、冲正或迟到结算写入台账并消费对应冻结。"""
        # 调用 quantize_quota_eq 获取 amount，供后续业务分支继续处理。
        amount = quantize_quota_eq(instruction.quota_eq_amount)
        # 调用 reservation 获取 reservation，供后续业务分支继续处理。
        reservation = await self.repository.reservation(enterprise_id, instruction.reservation_id, lock=True)
        # 先锁预留，再锁其账户投影，结算中的冻结消费与余额扣减保持同一并发边界。
        if reservation is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_reservation_not_found", "quota reservation was not found", status_code=404)
        # 调用 _locked_account_projection 获取 (_account, projection)，供后续业务分支继续处理。
        _account, projection = await self._locked_account_projection(enterprise_id, reservation.quota_account_id)
        # 准备 kind，作为当前流程的中间状态或输出数据。
        kind = instruction.accounting_kind
        # 结算 kind 决定金额方向及是否需要原始 usage 交易，未知值不能落账。
        if kind not in {"usage", "replacement", "reversal"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("accounting_kind_invalid", "unsupported accounting correction kind", status_code=400)
        # 准备 event_key，作为当前流程的中间状态或输出数据。
        event_key = f"settlement:{enterprise_id}:{reservation.id}:{instruction.usage_record_id}:{kind}"
        # 结算幂等键绑定预留、用量事实和 accounting_kind；相同事实复用，金额或冲正目标变化报冲突。
        digest = payload_hash(
            {
                "reservation_id": reservation.id,
                "usage_record_id": instruction.usage_record_id,
                "quota_eq_amount": format(amount, "f"),
                "final_attempt": instruction.final_attempt,
                "accounting_kind": kind,
                "reversal_of_usage_record_id": instruction.reversal_of_usage_record_id,
            }
        )
        # 调用 reservation_event_by_key 获取 existing_event，供后续业务分支继续处理。
        existing_event = await self.repository.reservation_event_by_key(enterprise_id, event_key, lock=True)
        # 根据 existing_event is not None 选择对应业务分支。
        if existing_event is not None:
            # 根据 existing_event.payload_hash != digest 选择对应业务分支。
            if existing_event.payload_hash != digest:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError("idempotency_conflict", "usage settlement payload changed")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return reservation

        # 准备 active，作为当前流程的中间状态或输出数据。
        active = reservation.status in _ACTIVE_RESERVATION_STATUSES
        # 准备 late，作为当前流程的中间状态或输出数据。
        late = not active and kind != "reversal"
        # 准备 transaction，作为当前流程的中间状态或输出数据。
        transaction: QuotaTransaction | None = None
        # usage/replacement 以正数扣减账户；reversal 以正数冲正账户贷记，但在预留累计量中记为负数。
        signed_amount = amount
        # 根据 kind == 'reversal' 选择对应业务分支。
        if kind == "reversal":
            # reversal 必须完整指向原始 usage 事实，并以正数金额生成反向交易。
            if instruction.reversal_of_usage_record_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "reversal_target_required", "usage reversal requires its original fact", status_code=400
                )
            # 调用 transaction_by_usage 获取 original，供后续业务分支继续处理。
            original = await self.repository.transaction_by_usage(
                enterprise_id, instruction.reversal_of_usage_record_id, lock=True
            )
            # 根据 original is None 选择对应业务分支。
            if original is None:
                raise GovernanceError(
                    "quota_usage_transaction_not_found", "original usage settlement was not found", status_code=404
                )
            # 根据 amount != original.quota_eq_amount 选择对应业务分支。
            if amount != original.quota_eq_amount:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "partial_reversal_forbidden", "initial implementation only supports full reversal"
                )
            # 根据 amount > ZERO 选择对应业务分支。
            if amount > ZERO:
                transaction = await self._post_transaction(
                    _locked_balance=(_account, projection),
                    enterprise_id=enterprise_id,
                    transaction_type="reversal",
                    event_code=QuotaTransactionEventCode.USAGE_SETTLEMENT_REVERSAL,
                    quota_eq_amount=amount,
                    idempotency_key=f"usage-reversal:{enterprise_id}:{instruction.usage_record_id}",
                    target_quota_account_id=reservation.quota_account_id,
                    request_id=reservation.request_id,
                    usage_record_id=instruction.usage_record_id,
                    reservation_id=reservation.id,
                    quota_cycle_id=reservation.quota_cycle_id,
                    reversal_of_id=original.id,
                    occurred_at=instruction.occurred_at,
                    validate_flow=False,
                )
            # 准备 signed_amount，作为当前流程的中间状态或输出数据。
            signed_amount = -amount
        # 根据 amount > ZERO 选择对应业务分支。
        elif amount > ZERO:
            # 正常/替代结算从预留账户借记；late 结算允许透支并更新旧周期责任。
            transaction = await self._post_transaction(
                _locked_balance=(_account, projection),
                enterprise_id=enterprise_id,
                transaction_type="late_usage_settlement" if late else "usage_settlement",
                event_code=(
                    QuotaTransactionEventCode.LATE_USAGE_SETTLEMENT
                    if late
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else QuotaTransactionEventCode.USAGE_SETTLEMENT
                ),
                quota_eq_amount=amount,
                idempotency_key=f"usage-settlement:{enterprise_id}:{instruction.usage_record_id}",
                source_quota_account_id=reservation.quota_account_id,
                request_id=reservation.request_id,
                usage_record_id=instruction.usage_record_id,
                reservation_id=reservation.id,
                quota_cycle_id=reservation.quota_cycle_id,
                occurred_at=instruction.occurred_at,
                allow_overdraw=True,
                validate_flow=False,
            )

        # 准备 previous，作为当前流程的中间状态或输出数据。
        previous = reservation.status
        # 准备 consumed_reserved，作为当前流程的中间状态或输出数据。
        consumed_reserved = ZERO
        # 根据 active and signed_amount > ZERO 选择对应业务分支。
        if active and signed_amount > ZERO:
            # 实际消费最多只能消耗当前剩余冻结，超出部分必须成为 overrun，不能把冻结扣成负数。
            consumed_reserved = min(reservation.remaining_reserved_quota_eq, signed_amount)
        # 调用 quantize_quota_eq 获取 reservation.settled_quota_eq，供后续业务分支继续处理。
        reservation.settled_quota_eq = quantize_quota_eq(reservation.settled_quota_eq + signed_amount)
        # 准备 reservation.remaining_reserved_quota_eq，作为当前流程的中间状态或输出数据。
        reservation.remaining_reserved_quota_eq = (
            quantize_quota_eq(max(reservation.authorized_quota_eq - reservation.settled_quota_eq, ZERO))
            if active
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else ZERO
        )
        # 调用 quantize_quota_eq 获取 reservation.overrun_quota_eq，供后续业务分支继续处理。
        reservation.overrun_quota_eq = quantize_quota_eq(
            max(reservation.settled_quota_eq - reservation.authorized_quota_eq, ZERO)
        )
        # 根据 kind == 'reversal' 选择对应业务分支。
        if kind == "reversal":
            # 准备 event_type，作为当前流程的中间状态或输出数据。
            event_type = "settlement_reversed"
        # 根据 late 选择对应业务分支。
        elif late:
            # 准备 event_type，作为当前流程的中间状态或输出数据。
            event_type = "late_settlement_applied"
            # 准备 reservation.status，作为当前流程的中间状态或输出数据。
            reservation.status = "late_settled"
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 event_type，作为当前流程的中间状态或输出数据。
            event_type = "settlement_applied"
            # 准备 reservation.status，作为当前流程的中间状态或输出数据。
            reservation.status = "partially_settled"
        # 事件状态记录使用前一状态和目标状态，供投影重建与审计追踪。
        event = QuotaReservationEvent(
            enterprise_id=enterprise_id,
            reservation_id=reservation.id,
            event_key=event_key,
            payload_hash=digest,
            event_type=event_type,
            reserved_delta_quota_eq=-consumed_reserved,
            settled_delta_quota_eq=signed_amount,
            usage_record_id=instruction.usage_record_id,
            quota_transaction_id=transaction.id if transaction is not None else None,
            from_status=previous,
            to_status=reservation.status,
            occurred_at=db_time(instruction.occurred_at),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self.repository.add(event)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.repository.flush()
        # 根据 consumed_reserved > ZERO 选择对应业务分支。
        if consumed_reserved > ZERO:
            # 正常结算后的可用余额变化为 -signed_amount + consumed_reserved；未超额时冻结消费与扣减相抵。
            projection.reserved_quota_eq = quantize_quota_eq(projection.reserved_quota_eq - consumed_reserved)
        # 准备 projection.last_reservation_event_id，作为当前流程的中间状态或输出数据。
        projection.last_reservation_event_id = event.id
        # 调用 _refresh_projection 完成当前阶段的外部交互或状态处理。
        _refresh_projection(projection)

        # 根据 instruction.final_attempt and active 选择对应业务分支。
        if instruction.final_attempt and active:
            # 为 _settle 固定 reservation.estimate_snapshot 的成员与顺序，后续处理以此集合为边界
            reservation.estimate_snapshot = {**(reservation.estimate_snapshot or {}), "pending_settlement": False}
            # 最后一次尝试释放 authorized - settled 的剩余冻结，释放后 reserved 必须归零且 available 增加同额。
            await self._release_unused(
                enterprise_id=enterprise_id,
                reservation=reservation,
                projection=projection,
                status="settled",
                event_key=f"unused-release:{enterprise_id}:{reservation.id}:final",
                reason=QuotaReservationReleaseReason.REQUEST_TERMINAL.value,
                occurred_at=instruction.occurred_at,
            )
            # 调用 db_time 获取 reservation.settled_at，供后续业务分支继续处理。
            reservation.settled_at = db_time(instruction.occurred_at)
        # 根据 reservation.status == 'partially_settled' 选择对应业务分支。
        elif reservation.status == "partially_settled":
            # 非最后一次尝试保留 authorized - settled 的冻结额度供后续尝试使用。
            reservation.remaining_reserved_quota_eq = quantize_quota_eq(
                max(reservation.authorized_quota_eq - reservation.settled_quota_eq, ZERO)
            )
        # 调用 _refresh_closed_cycle 完成当前阶段的外部交互或状态处理。
        await self._refresh_closed_cycle(
            reservation,
            late_settled_quota_eq=amount if kind != "reversal" else ZERO,
        )
        # 调用 _warn_overdraft 完成 _settle 此阶段的边界操作
        _warn_overdraft(reservation, projection)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return reservation

    # 业务意图：幂等释放未消费冻结，更新预留终态和余额投影。
    async def _release_unused(
        self,
        *,
        enterprise_id: int,
        reservation: QuotaReservation,
        projection: QuotaBalanceProjection,
        status: str,
        event_key: str,
        reason: str,
        occurred_at: datetime,
    ) -> Decimal:
        """幂等释放未消费冻结，更新预留终态和余额投影。"""
        # 调用 quantize_quota_eq 获取 remaining，供后续业务分支继续处理。
        remaining = quantize_quota_eq(reservation.remaining_reserved_quota_eq)
        # release 金额只能是正数且不超过当前冻结；禁止用释放操作制造贷记或释放超过 reserved 的金额。
        previous = reservation.status
        # 调用 payload_hash 获取 digest，供后续业务分支继续处理。
        digest = payload_hash(
            {"reservation_id": reservation.id, "remaining": format(remaining, "f"), "status": status, "reason": reason}
        )
        # 调用 reservation_event_by_key 获取 existing，供后续业务分支继续处理。
        existing = await self.repository.reservation_event_by_key(enterprise_id, event_key, lock=True)
        # 根据 existing is not None 选择对应业务分支。
        if existing is not None:
            # 根据 existing.payload_hash != digest 选择对应业务分支。
            if existing.payload_hash != digest:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError("idempotency_conflict", "reservation release payload changed")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return remaining
        # 首次释放才追加事件并修改投影；同 key 重试不重复消耗冻结。
        event = QuotaReservationEvent(
            enterprise_id=enterprise_id,
            reservation_id=reservation.id,
            event_key=event_key,
            payload_hash=digest,
            event_type="expired" if status == "expired" else "unused_released",
            reserved_delta_quota_eq=-remaining,
            settled_delta_quota_eq=ZERO,
            usage_record_id=None,
            quota_transaction_id=None,
            from_status=previous,
            to_status=status,
            occurred_at=db_time(occurred_at),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self.repository.add(event)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self.repository.flush()
        # 释放事件使用负 reserved_delta；变动后 reserved = 变动前 reserved - remaining >= 0，available 增加同额。
        projection.reserved_quota_eq = quantize_quota_eq(projection.reserved_quota_eq - remaining)
        # 准备 projection.last_reservation_event_id，作为当前流程的中间状态或输出数据。
        projection.last_reservation_event_id = event.id
        # 调用 _refresh_projection 完成当前阶段的外部交互或状态处理。
        _refresh_projection(projection)
        # 调用 quantize_quota_eq 获取 reservation.released_unused_quota_eq，供后续业务分支继续处理。
        reservation.released_unused_quota_eq = quantize_quota_eq(reservation.released_unused_quota_eq + remaining)
        # 准备 reservation.remaining_reserved_quota_eq，作为当前流程的中间状态或输出数据。
        reservation.remaining_reserved_quota_eq = ZERO
        # 准备 reservation.status，作为当前流程的中间状态或输出数据。
        reservation.status = status
        # 准备 reservation.release_reason，作为当前流程的中间状态或输出数据。
        reservation.release_reason = reason
        # 调用 db_time 获取 reservation.released_at，供后续业务分支继续处理。
        reservation.released_at = db_time(occurred_at)
        # 调用 _refresh_closed_cycle 完成当前阶段的外部交互或状态处理。
        await self._refresh_closed_cycle(
            reservation,
            released_quota_eq=remaining,
            release_event_id=event.id,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return remaining

    # 业务意图：在确认上游无未决责任后释放预留，否则保留冻结并要求重试。
    async def release_reservation(
        self,
        *,
        enterprise_id: int,
        reservation_id: int,
        reason: str,
        expired: bool = False,
        upstream_running: bool = False,
        unknown_liability: bool = False,
        occurred_at: datetime | None = None,
    ) -> Decimal:
        """在确认上游无未决责任后释放预留，否则保留冻结并要求重试。"""
        # 调用 reservation 获取 reservation，供后续业务分支继续处理。
        reservation = await self.repository.reservation(enterprise_id, reservation_id, lock=True)
        # 根据 reservation is None 选择对应业务分支。
        if reservation is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_reservation_not_found", "quota reservation was not found", status_code=404)
        # 根据 reservation.status in _TERMINAL_RESERVATION_STATUSES 选择对应业务分支。
        if reservation.status in _TERMINAL_RESERVATION_STATUSES:
            # 终态释放是安全重试的空操作，不重新追加事件或改变余额。
            return ZERO
        # 根据 upstream_running or unknown_liability 选择对应业务分支。
        if upstream_running or unknown_liability or (reservation.estimate_snapshot or {}).get("pending_settlement"):
            # 上游仍可能产生用量时保持冻结，调用方应在责任消失后重试。
            raise GovernanceError(
                "quota_liability_unresolved",
                "reservation cannot be released while upstream usage may still exist",
                status_code=409,
                retryable=True,
            )
        # 调用 _locked_account_projection 获取 (_account, projection)，供后续业务分支继续处理。
        _account, projection = await self._locked_account_projection(enterprise_id, reservation.quota_account_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._release_unused(
            enterprise_id=enterprise_id,
            reservation=reservation,
            projection=projection,
            status="expired" if expired else "released",
            event_key=f"reservation-release:{enterprise_id}:{reservation.id}:{reason}",
            reason=reason,
            occurred_at=db_time(occurred_at or utc_now()),
        )

    # 业务意图：按完整台账分录和预留事件重建投影，并在持久化模式下锁定账户。
    async def rebuild_projection(self, enterprise_id: int, account_id: int, *, persist: bool = True) -> dict[str, Any]:
        """按完整台账分录和预留事件重建投影，并在持久化模式下锁定账户。"""
        # 调用 account 获取 account，供后续业务分支继续处理。
        account = await self.repository.account(enterprise_id, account_id, lock=persist)
        # 根据 account is None 选择对应业务分支。
        if account is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_account_not_found", "quota account was not found", status_code=404)
        # 持久化重建先锁账户；所有正常写入也锁同一账户，因此读取台账期间不会插入并发事实。
        # persist=False 是只读快照，不覆盖投影，调用方需自行接受与并发写入的时间点差异。
        entries = await self.repository.ledger_entries(enterprise_id, account_id)
        # 调用 reservation_ids_for_account 获取 reservations，供后续业务分支继续处理。
        reservations = await self.repository.reservation_ids_for_account(enterprise_id, account_id)
        # 准备 events，作为当前流程的中间状态或输出数据。
        events: list[QuotaReservationEvent] = []
        # reservation 事件按预留收集后统一按事件 ID排序，恢复全局时间顺序。
        for reservation_id in reservations:
            # 调用 extend 完成当前阶段的外部交互或状态处理。
            events.extend(await self.repository.reservation_events(enterprise_id, reservation_id))
        # 调用 sort 完成当前阶段的外部交互或状态处理。
        events.sort(key=lambda value: value.id)
        # 重建只消费不可变 ledger entries 与 reservation events，投影表本身不会反向成为事实来源。
        credited = sum((entry.quota_eq_amount for entry in entries if entry.direction == "credit"), ZERO)
        # 调用 sum 获取 debited，供后续业务分支继续处理。
        debited = sum((entry.quota_eq_amount for entry in entries if entry.direction == "debit"), ZERO)
        # 调用 sum 获取 reserved，供后续业务分支继续处理。
        reserved = sum((event.reserved_delta_quota_eq for event in events), ZERO)
        # 三类不可变事实重新计算投影，不读取旧 projection，避免缓存污染重建结果。
        credited = quantize_quota_eq(credited)
        # 调用 quantize_quota_eq 获取 debited，供后续业务分支继续处理。
        debited = quantize_quota_eq(debited)
        # 调用 quantize_quota_eq 获取 reserved，供后续业务分支继续处理。
        reserved = quantize_quota_eq(reserved)
        # 调用 quantize_quota_eq 获取 available，供后续业务分支继续处理。
        available = quantize_quota_eq(credited - debited - reserved, allow_negative=True)
        # 准备 result，作为当前流程的中间状态或输出数据。
        result = {
            "credited_quota_eq": credited,
            "debited_quota_eq": debited,
            "reserved_quota_eq": reserved,
            "available_quota_eq": available,
            "overdrawn": available < ZERO,
            "last_ledger_entry_id": entries[-1].id if entries else None,
            "last_reservation_event_id": events[-1].id if events else None,
        }
        # 根据 persist 选择对应业务分支。
        if persist:
            # 调用 projection 获取 projection，供后续业务分支继续处理。
            projection = await self.repository.projection(enterprise_id, account_id, lock=True, create=True)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert projection is not None
            # 投影是可重建缓存；写入字段必须与同一批事实计算出的余额方程完全一致。
            for field, value in result.items():
                # 调用 setattr 完成当前阶段的外部交互或状态处理。
                setattr(projection, field, value)
            # 调用 db_time 获取 projection.rebuilt_at，供后续业务分支继续处理。
            projection.rebuilt_at = db_time(utc_now())
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result

    # 业务意图：按候选用量顺序分配报告豁免额度，不改变实际额度扣减。
    async def allocate_assessment_exemptions(
        self,
        *,
        enterprise_id: int,
        exemption_transaction_id: int,
        access_key_id: int,
        quota_cycle_id: int,
        candidates: list[ExemptionCandidate],
        formula_version: str = "assessment-exemption-v1",
    ) -> list[QuotaAssessmentExemptionAllocation]:
        """按候选用量顺序分配报告豁免额度，不改变实际额度扣减。"""
        # 豁免分配只记录审批后的报告投影，金额不能超过交易剩余额度或候选用量。
        transaction = await self.repository.transaction(enterprise_id, exemption_transaction_id, lock=True)
        # 根据 transaction is None 选择对应业务分支。
        if transaction is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_exemption_transaction_not_found", "exemption transaction was not found", status_code=404
            )
        # 只有标记 assessment_exempt 的批准交易才允许生成报告分配。
        if not transaction.assessment_exempt:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_transaction_not_exempt", "transaction is not approved for assessment exemption"
            )
        # 调用 assessment_allocations 获取 existing_rows，供后续业务分支继续处理。
        existing_rows = await self.repository.assessment_allocations(enterprise_id, exemption_transaction_id)
        # 调用 sum 获取 allocated_total，供后续业务分支继续处理。
        allocated_total = sum((row.allocated_exempt_quota_eq for row in existing_rows), ZERO)
        # 调用 quantize_quota_eq 获取 remaining，供后续业务分支继续处理。
        remaining = quantize_quota_eq(max(transaction.quota_eq_amount - allocated_total, ZERO))
        # 先扣除已存在分配，重试时按 usage_record_id 复用旧行而不重复占用额度。
        by_usage = {row.usage_record_id: row for row in existing_rows}
        # 准备 result，作为当前流程的中间状态或输出数据。
        result: list[QuotaAssessmentExemptionAllocation] = []
        # 遍历 enumerate(candidates, start=1)，逐项执行当前集合的处理逻辑。
        for order, candidate in enumerate(candidates, start=1):
            # 根据 candidate.usage_record_id in by_usage 选择对应业务分支。
            if candidate.usage_record_id in by_usage:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                result.append(by_usage[candidate.usage_record_id])
                # 根据当前条件调整循环控制流。
                continue
            # 候选金额受实际用量、候选豁免额和交易剩余额度三重上限约束。
            usage_amount = quantize_quota_eq(candidate.usage_quota_eq)
            # 调用 min 获取 candidate_amount，供后续业务分支继续处理。
            candidate_amount = min(
                quantize_quota_eq(candidate.candidate_exempt_quota_eq),
                usage_amount,
            )
            # 调用 min 获取 allocated，供后续业务分支继续处理。
            allocated = min(candidate_amount, remaining)
            # 根据 allocated <= ZERO 选择对应业务分支。
            if allocated <= ZERO:
                # 额度已经耗尽时，候选序列后续项也无法得到分配。
                break
            # 调用 QuotaAssessmentExemptionAllocation 获取 row，供后续业务分支继续处理。
            row = QuotaAssessmentExemptionAllocation(
                enterprise_id=enterprise_id,
                exemption_transaction_id=exemption_transaction_id,
                access_key_id=access_key_id,
                quota_cycle_id=quota_cycle_id,
                usage_record_id=candidate.usage_record_id,
                provider_usage_cap_reservation_id=candidate.provider_usage_cap_reservation_id,
                candidate_exempt_quota_eq=candidate_amount,
                allocated_exempt_quota_eq=allocated,
                allocation_ratio=(allocated / usage_amount) if usage_amount > ZERO else ZERO,
                allocation_order=order,
                formula_version=formula_version,
                calculation_snapshot=dict(candidate.calculation_snapshot),
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self.repository.add(row)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await self.repository.flush()
            # 调用 append 完成当前阶段的外部交互或状态处理。
            result.append(row)
            # 调用 quantize_quota_eq 获取 remaining，供后续业务分支继续处理。
            remaining = quantize_quota_eq(remaining - allocated)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["QuotaLedgerService"]


async def retain_pending_liability(
    session: AsyncSession,
    reservation: QuotaReservation,
    actual_quota_eq: Decimal | str | int,
    at: datetime,
) -> Decimal:
    """Retain known consumption in the evidence transaction (caller locks reservation).

    This is responsibility for consumption already incurred, not a fresh credit
    authorization. The immutable reservation event makes the projection rebuildable.
    """
    # 经 QuotaLedgerService 取得 service，供 retain_pending_liability 后续步骤使用
    service = QuotaLedgerService(SqlAlchemyGovernanceRepository(session))
    # 异步调用完成后保留 (_account, projection)，供 retain_pending_liability 后续步骤使用
    _account, projection = await service._locked_account_projection(
        reservation.enterprise_id, reservation.quota_account_id
    )
    # 为 actual 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    actual = quantize_quota_eq(actual_quota_eq)
    # 根据 actual、reservation.settled_quota_eq 识别可提前完成的路径，避免继续执行后续步骤
    if actual <= reservation.settled_quota_eq:
        # 将 ZERO 交还调用方，作为 retain_pending_liability 的处理结果
        return ZERO
    # 经 max 取得 outstanding，供 retain_pending_liability 后续步骤使用
    outstanding = max(actual - reservation.settled_quota_eq, ZERO)
    # 经 max 取得 delta，供 retain_pending_liability 后续步骤使用
    delta = max(outstanding - reservation.remaining_reserved_quota_eq, ZERO)
    # 保存 terminal 的阶段状态，供 retain_pending_liability 后续判断与输出复用
    terminal = reservation.status in _TERMINAL_RESERVATION_STATUSES
    # 依据 terminal 区分处理路径，保证 retain_pending_liability 只执行适用分支
    if terminal:
        # A late evidence handoff may follow an earlier release. Re-establish a
        # conservative hold while preserving the original estimate and the
        # active-reservation equation used by settlement.
        delta = max(reservation.authorized_quota_eq, actual) - reservation.settled_quota_eq
    # 经 dict 取得 snapshot，供 retain_pending_liability 后续步骤使用
    snapshot = dict(reservation.estimate_snapshot or {})
    # 保存 snapshot['pending_settlement'] 的阶段状态，供 retain_pending_liability 后续判断与输出复用
    snapshot["pending_settlement"] = True
    # 经 format 取得 snapshot['pending_actual_quota_eq']，供 retain_pending_liability 后续步骤使用
    snapshot["pending_actual_quota_eq"] = format(
        max(actual, Decimal(snapshot.get("pending_actual_quota_eq", "0"))), "f"
    )
    # 保存 reservation.estimate_snapshot 的阶段状态，供 retain_pending_liability 后续判断与输出复用
    reservation.estimate_snapshot = snapshot
    # 根据 delta、ZERO 识别可提前完成的路径，避免继续执行后续步骤
    if delta <= ZERO:
        # 将 ZERO 交还调用方，作为 retain_pending_liability 的处理结果
        return ZERO
    # 保存 event_key 的阶段状态，供 retain_pending_liability 后续判断与输出复用
    event_key = f"pending-liability:{reservation.enterprise_id}:{reservation.id}:{format(actual, 'f')}"
    # 异步调用完成后保留 existing，供 retain_pending_liability 后续步骤使用
    existing = await service.repository.reservation_event_by_key(reservation.enterprise_id, event_key, lock=True)
    # 根据 existing 识别可提前完成的路径，避免继续执行后续步骤
    if existing is not None:
        # 将 ZERO 交还调用方，作为 retain_pending_liability 的处理结果
        return ZERO
    # 保存 previous 的阶段状态，供 retain_pending_liability 后续判断与输出复用
    previous = reservation.status
    # 保存 reservation.status 的阶段状态，供 retain_pending_liability 后续判断与输出复用
    reservation.status = "partially_settled" if reservation.settled_quota_eq > ZERO else "active"
    # 为 reservation.authorized_quota_eq 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    reservation.authorized_quota_eq = quantize_quota_eq(
        reservation.settled_quota_eq + delta if terminal else reservation.authorized_quota_eq + delta
    )
    # 为 reservation.overrun_quota_eq 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    reservation.overrun_quota_eq = quantize_quota_eq(
        max(reservation.settled_quota_eq - reservation.authorized_quota_eq, ZERO)
    )
    # 为 reservation.remaining_reserved_quota_eq 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    reservation.remaining_reserved_quota_eq = quantize_quota_eq(reservation.remaining_reserved_quota_eq + delta)
    # 经 QuotaReservationEvent 取得 event，供 retain_pending_liability 后续步骤使用
    event = QuotaReservationEvent(
        enterprise_id=reservation.enterprise_id,
        reservation_id=reservation.id,
        event_key=event_key,
        payload_hash=payload_hash({"actual_quota_eq": format(actual, "f")}),
        event_type="reservation_increased",
        reserved_delta_quota_eq=delta,
        settled_delta_quota_eq=ZERO,
        from_status=previous,
        to_status=reservation.status,
        occurred_at=db_time(at),
    )
    # 通过 service.repository.add 维护 retain_pending_liability 的阶段集合，使后续成员处理基于最新状态
    service.repository.add(event)
    # 调用 service.repository.flush 执行其约定操作
    await service.repository.flush()
    # 为 projection.reserved_quota_eq 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    projection.reserved_quota_eq = quantize_quota_eq(projection.reserved_quota_eq + delta)
    # 保存 projection.last_reservation_event_id 的阶段状态，供 retain_pending_liability 后续判断与输出复用
    projection.last_reservation_event_id = event.id
    # 调用 _refresh_projection 完成 retain_pending_liability 此阶段的边界操作
    _refresh_projection(projection)
    # 调用 _warn_overdraft 完成 retain_pending_liability 此阶段的边界操作
    _warn_overdraft(reservation, projection)
    # 将 delta 交还调用方，作为 retain_pending_liability 的处理结果
    return delta
