"""BE-03 governance ledger, Key lifecycle, cycle, and project contracts."""

# 模块说明：实现 test_governance_runtime 的职责、边界和可观察行为。

# 装配 UTC, datetime, timedelta 依赖，使 test_governance_runtime 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_governance_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_governance_runtime 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_governance_runtime 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance.api，避免在本模块复制其规则
from app.domains.governance.api import router

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    ExemptionCandidate,
    GovernanceError,
    GovernancePrincipal,
    OperationReasonScene,
    QuotaGrantKind,
    QuotaTransactionEventCode,
    ReservationAuthorization,
    ResolvedOperationReason,
    SettlementInstruction,
)

# 复用真实实现 app.domains.governance.fakes，避免在本模块复制其规则
from app.domains.governance.fakes import FakeGovernanceRepository

# 复用真实实现 app.domains.governance.key_lifecycle，避免在本模块复制其规则
from app.domains.governance.key_lifecycle import AccessKeyLifecycleService, GovernanceKeyring

# 复用真实实现 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    Department,
    Project,
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaCycle,
    QuotaCyclePolicy,
    QuotaReservation,
    QuotaTransaction,
)

# 复用真实实现 app.domains.governance.project_quota，避免在本模块复制其规则
from app.domains.governance.project_quota import ProjectQuotaError, _amount, build_successor_project

# 复用真实实现 app.domains.governance.reset_runtime，避免在本模块复制其规则
from app.domains.governance.reset_runtime import cycle_bounds, plan_cycle_transition

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User


# 调用 replace 获取 NOW，供后续业务分支继续处理。
NOW = datetime.now(UTC).replace(microsecond=0)


# 业务意图：为测试场景构造 方法 _account 所需的输入、状态或替身。
def _account(
    account_id: int,
    scope_type: str,
    *,
    parent_id: int | None = None,
    department_id: int | None = None,
    access_key_id: int | None = None,
) -> QuotaAccount:
    """为测试场景构造 方法 _account 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaAccount(
        id=account_id,
        enterprise_id=1,
        code=f"account-{account_id}",
        name=f"account {account_id}",
        scope_type=scope_type,
        subject_key=(f"department:{department_id}" if scope_type == "department" else f"{scope_type}:{account_id}"),
        parent_quota_account_id=parent_id,
        department_id=department_id,
        access_key_id=access_key_id,
        warning_threshold_ratio=Decimal("0.800000"),
        status="active",
        version=1,
    )


# 业务意图：为测试场景构造 方法 _projection 所需的输入、状态或替身。
def _projection(account_id: int, credited: str = "0") -> QuotaBalanceProjection:
    """为测试场景构造 方法 _projection 所需的输入、状态或替身。"""
    # 调用 Decimal 获取 amount，供后续业务分支继续处理。
    amount = Decimal(credited)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaBalanceProjection(
        id=account_id,
        enterprise_id=1,
        quota_account_id=account_id,
        credited_quota_eq=amount,
        debited_quota_eq=Decimal("0"),
        reserved_quota_eq=Decimal("0"),
        available_quota_eq=amount,
        overdrawn=False,
        version=1,
    )


# 业务意图：为测试场景构造 方法 _funded_key_store 所需的输入、状态或替身。
async def _funded_key_store(amount: str = "10") -> tuple[FakeGovernanceRepository, QuotaLedgerService]:
    """为测试场景构造 方法 _funded_key_store 所需的输入、状态或替身。"""
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 _account 获取 root，供后续业务分支继续处理。
    root = _account(1, "enterprise")
    # 调用 _account 获取 department，供后续业务分支继续处理。
    department = _account(2, "department", parent_id=1, department_id=20)
    # 调用 _account 获取 key_account，供后续业务分支继续处理。
    key_account = _account(3, "access_key", parent_id=2, access_key_id=30)
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(root, department, key_account, _projection(1), _projection(2), _projection(3))
    # 调用 QuotaLedgerService 获取 ledger，供后续业务分支继续处理。
    ledger = QuotaLedgerService(repository)
    # 调用 post_transaction 完成当前阶段的外部交互或状态处理。
    await ledger.post_transaction(
        enterprise_id=1,
        event_code=QuotaTransactionEventCode.APPROVED_MANUAL_CREDIT,
        transaction_type="manual_credit",
        quota_eq_amount=amount,
        idempotency_key="root-credit",
        target_quota_account_id=1,
    )
    # 调用 post_transaction 完成当前阶段的外部交互或状态处理。
    await ledger.post_transaction(
        enterprise_id=1,
        event_code=QuotaTransactionEventCode.OPERATOR_QUOTA_ALLOCATION,
        transaction_type="allocation",
        quota_eq_amount=amount,
        idempotency_key="root-to-department",
        source_quota_account_id=1,
        target_quota_account_id=2,
    )
    # 调用 post_transaction 完成当前阶段的外部交互或状态处理。
    await ledger.post_transaction(
        enterprise_id=1,
        event_code=QuotaTransactionEventCode.OPERATOR_QUOTA_ALLOCATION,
        transaction_type="allocation",
        quota_eq_amount=amount,
        idempotency_key="department-to-key",
        source_quota_account_id=2,
        target_quota_account_id=3,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return repository, ledger


# 业务意图：Different business operations may carry equal payloads without sharing a transaction number.
@pytest.mark.asyncio
async def test_identical_credits_have_distinct_numbers_and_preserve_idempotent_replay() -> None:
    """Different business operations may carry equal payloads without sharing a transaction number."""
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(_account(1, "enterprise"), _projection(1))
    # 调用 QuotaLedgerService 获取 ledger，供后续业务分支继续处理。
    ledger = QuotaLedgerService(repository)
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "enterprise_id": 1,
        "transaction_type": "manual_credit",
        "event_code": QuotaTransactionEventCode.APPROVED_MANUAL_CREDIT,
        "target_quota_account_id": 1,
        "quota_eq_amount": "5",
    }

    # 调用 post_transaction 获取 first，供后续业务分支继续处理。
    first = await ledger.post_transaction(**values, idempotency_key="credit-1")
    # 调用 post_transaction 获取 second，供后续业务分支继续处理。
    second = await ledger.post_transaction(**values, idempotency_key="credit-2")

    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.id != second.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.payload_hash == second.payload_hash
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.transaction_no != second.transaction_no
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(first.transaction_no) <= 64
    # Previously persisted transaction numbers are returned unchanged after an upgrade.
    legacy_number = f"qt-1-{first.payload_hash[:20]}"
    # 准备 first.transaction_no，作为当前流程的中间状态或输出数据。
    first.transaction_no = legacy_number
    # 调用 post_transaction 获取 replay，供后续业务分支继续处理。
    replay = await ledger.post_transaction(**values, idempotency_key="credit-1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay is first and replay.transaction_no == legacy_number
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as conflict:
        # 调用 post_transaction 完成当前阶段的外部交互或状态处理。
        await ledger.post_transaction(**{**values, "quota_eq_amount": "6"}, idempotency_key="credit-1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert conflict.value.code == "idempotency_conflict"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows[QuotaTransaction]) == 2
    # 调用 projection 获取 projection，供后续业务分支继续处理。
    projection = await repository.projection(1, 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.available_quota_eq == Decimal("10.000000000000")


# 业务意图：验证 方法 test_quota_grant_replays_one_immutable_source_event 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_quota_grant_replays_one_immutable_source_event() -> None:
    """验证 方法 test_quota_grant_replays_one_immutable_source_event 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _funded_key_store 获取 (repository, ledger)，供后续业务分支继续处理。
    repository, ledger = await _funded_key_store()
    # 调用 ResolvedOperationReason 获取 reason，供后续业务分支继续处理。
    reason = ResolvedOperationReason(
        id=81,
        enterprise_id=1,
        scene=OperationReasonScene.QUOTA_GRANT,
        code=QuotaGrantKind.SERVICE_COMPENSATION.value,
        note="incident INC-42",
    )

    # 调用 grant_quota 获取 first，供后续业务分支继续处理。
    first = await ledger.grant_quota(
        enterprise_id=1,
        quota_account_id=1,
        grant_kind=QuotaGrantKind.SERVICE_COMPENSATION,
        source_event_id="INC-42",
        quota_eq_amount="2",
        operation_reason=reason,
        operator_user_id=9,
        note=reason.note,
        occurred_at=NOW,
    )
    # 调用 grant_quota 获取 replay，供后续业务分支继续处理。
    replay = await ledger.grant_quota(
        enterprise_id=1,
        quota_account_id=1,
        grant_kind=QuotaGrantKind.SERVICE_COMPENSATION,
        source_event_id="INC-42",
        quota_eq_amount="2",
        operation_reason=reason,
        operator_user_id=9,
        note=reason.note,
        occurred_at=NOW + timedelta(hours=1),
    )

    # 调用 projection 获取 projection，供后续业务分支继续处理。
    projection = await repository.projection(1, 1)
    # 准备 grants，作为当前流程的中间状态或输出数据。
    grants = [row for row in repository.rows[QuotaTransaction] if row.transaction_type == "quota_grant"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay is first
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(grants) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.business_type == "service_compensation"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.source_event_id == "INC-42"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.available_quota_eq == Decimal("2.000000000000")


# 业务意图：为测试场景构造 方法 _authorization 所需的输入、状态或替身。
def _authorization(
    *,
    estimate: str = "3",
    request_id: str = "req-1",
    attempt_no: int = 1,
    quota_cycle_id: int | None = None,
) -> ReservationAuthorization:
    """为测试场景构造 方法 _authorization 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ReservationAuthorization(
        enterprise_id=1,
        request_id=request_id,
        attempt_no=attempt_no,
        quota_account_id=3,
        access_key_id=30,
        estimated_quota_eq=Decimal(estimate),
        pricing_rule_id=101 + attempt_no,
        pricing_rule_checksum=str(attempt_no) * 64,
        provider_id=201,
        provider_account_id=301 + attempt_no,
        provider_model_id=401,
        requested_collection_id=201,
        service_tier="default",
        estimate_snapshot={"formula_version": "estimate-v1"},
        max_billable_attempts=1,
        expires_at=NOW + timedelta(minutes=10),
        quota_cycle_id=quota_cycle_id,
    )


# 业务意图：验证 方法 test_ledger_attempt_reservations_settle_independently_and_rebuild 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_ledger_attempt_reservations_settle_independently_and_rebuild() -> None:
    """验证 方法 test_ledger_attempt_reservations_settle_independently_and_rebuild 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _funded_key_store 获取 (repository, ledger)，供后续业务分支继续处理。
    repository, ledger = await _funded_key_store()
    # 调用 create_reservation 获取 first，供后续业务分支继续处理。
    first = await ledger.create_reservation(_authorization(estimate="3"))
    # 调用 create_reservation 获取 second，供后续业务分支继续处理。
    second = await ledger.create_reservation(_authorization(estimate="2", attempt_no=2))
    # 调用 settle 完成当前阶段的外部交互或状态处理。
    await ledger.settle(
        1,
        SettlementInstruction(
            reservation_id=first.id,
            usage_record_id=501,
            quota_eq_amount=Decimal("2"),
            final_attempt=True,
            occurred_at=NOW,
        ),
    )
    # 调用 settle 完成当前阶段的外部交互或状态处理。
    await ledger.settle(
        1,
        SettlementInstruction(
            reservation_id=second.id,
            usage_record_id=502,
            quota_eq_amount=Decimal("2"),
            final_attempt=True,
            occurred_at=NOW,
        ),
    )

    # 调用 projection 获取 projection，供后续业务分支继续处理。
    projection = await repository.projection(1, 3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.id != second.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.status == second.status == "settled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.authorized_quota_eq == Decimal("3.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.settled_quota_eq == Decimal("2.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.released_unused_quota_eq == Decimal("1.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert second.settled_quota_eq == Decimal("2.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.available_quota_eq == Decimal("6.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.reserved_quota_eq == Decimal("0E-12")

    # 调用 rebuild_projection 获取 rebuilt，供后续业务分支继续处理。
    rebuilt = await ledger.rebuild_projection(1, 3, persist=False)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rebuilt["credited_quota_eq"] == projection.credited_quota_eq
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rebuilt["debited_quota_eq"] == projection.debited_quota_eq
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rebuilt["reserved_quota_eq"] == projection.reserved_quota_eq
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rebuilt["available_quota_eq"] == projection.available_quota_eq


# 业务意图：验证 方法 test_cross_route_attempt_reservation_failure_never_calls_upstream 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_cross_route_attempt_reservation_failure_never_calls_upstream() -> None:
    """验证 方法 test_cross_route_attempt_reservation_failure_never_calls_upstream 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _funded_key_store 获取 (repository, ledger)，供后续业务分支继续处理。
    repository, ledger = await _funded_key_store("1")
    # 调用 create_reservation 完成当前阶段的外部交互或状态处理。
    await ledger.create_reservation(_authorization(estimate="1"))
    # 准备 upstream_calls，作为当前流程的中间状态或输出数据。
    upstream_calls = 0

    # 业务意图：为测试场景构造 方法 retry 所需的输入、状态或替身。
    async def retry() -> None:
        """为测试场景构造 方法 retry 所需的输入、状态或替身。"""
        # 明确当前作用域对外部状态的读写边界。
        nonlocal upstream_calls
        # 调用 create_reservation 完成当前阶段的外部交互或状态处理。
        await ledger.create_reservation(_authorization(estimate="1", attempt_no=2))
        # 准备 upstream_calls，作为当前流程的中间状态或输出数据。
        upstream_calls += 1

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError, match="insufficient") as error:
        # 调用 retry 完成当前阶段的外部交互或状态处理。
        await retry()

    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "quota_insufficient"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert upstream_calls == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows[QuotaReservation]) == 1


# 业务意图：验证 方法 test_unknown_liability_is_not_released_by_ttl 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_unknown_liability_is_not_released_by_ttl() -> None:
    """验证 方法 test_unknown_liability_is_not_released_by_ttl 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _funded_key_store 获取 (_repository, ledger)，供后续业务分支继续处理。
    _repository, ledger = await _funded_key_store()
    # 调用 create_reservation 获取 reservation，供后续业务分支继续处理。
    reservation = await ledger.create_reservation(_authorization())

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 release_reservation 完成当前阶段的外部交互或状态处理。
        await ledger.release_reservation(
            enterprise_id=1,
            reservation_id=reservation.id,
            reason="ttl",
            expired=True,
            unknown_liability=True,
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "quota_liability_unresolved"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reservation.status == "active"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reservation.remaining_reserved_quota_eq == Decimal("3.000000000000")


# 业务意图：验证 方法 test_late_settlement_can_overdraw_released_reservation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_late_settlement_can_overdraw_released_reservation() -> None:
    """验证 方法 test_late_settlement_can_overdraw_released_reservation 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _funded_key_store 获取 (repository, ledger)，供后续业务分支继续处理。
    repository, ledger = await _funded_key_store("1")
    # 调用 create_reservation 获取 reservation，供后续业务分支继续处理。
    reservation = await ledger.create_reservation(_authorization(estimate="1"))
    # 调用 release_reservation 完成当前阶段的外部交互或状态处理。
    await ledger.release_reservation(
        enterprise_id=1,
        reservation_id=reservation.id,
        reason="confirmed_no_usage",
    )
    # 调用 settle 完成当前阶段的外部交互或状态处理。
    await ledger.settle(
        1,
        SettlementInstruction(
            reservation_id=reservation.id,
            usage_record_id=502,
            quota_eq_amount=Decimal("2"),
            final_attempt=True,
            occurred_at=NOW,
        ),
    )

    # 调用 projection 获取 projection，供后续业务分支继续处理。
    projection = await repository.projection(1, 3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reservation.status == "late_settled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reservation.overrun_quota_eq == Decimal("1.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.available_quota_eq == Decimal("-1.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.overdrawn is True


# 业务意图：验证 方法 test_estimated_fact_can_be_reversed_and_replaced_without_reopening_reservation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_estimated_fact_can_be_reversed_and_replaced_without_reopening_reservation() -> None:
    """验证 方法 test_estimated_fact_can_be_reversed_and_replaced_without_reopening_reservation 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _funded_key_store 获取 (repository, ledger)，供后续业务分支继续处理。
    repository, ledger = await _funded_key_store("5")
    # 调用 create_reservation 获取 reservation，供后续业务分支继续处理。
    reservation = await ledger.create_reservation(_authorization(estimate="5"))
    # 调用 settle 完成当前阶段的外部交互或状态处理。
    await ledger.settle(
        1,
        SettlementInstruction(reservation.id, 601, Decimal("3"), True, NOW),
    )
    # 调用 settle 完成当前阶段的外部交互或状态处理。
    await ledger.settle(
        1,
        SettlementInstruction(
            reservation.id,
            602,
            Decimal("3"),
            True,
            NOW,
            accounting_kind="reversal",
            reversal_of_usage_record_id=601,
        ),
    )
    # 调用 settle 完成当前阶段的外部交互或状态处理。
    await ledger.settle(
        1,
        SettlementInstruction(
            reservation.id,
            603,
            Decimal("1"),
            True,
            NOW,
            accounting_kind="replacement",
        ),
    )

    # 调用 projection 获取 projection，供后续业务分支继续处理。
    projection = await repository.projection(1, 3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reservation.status == "late_settled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reservation.settled_quota_eq == Decimal("1.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reservation.remaining_reserved_quota_eq == Decimal("0")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.available_quota_eq == Decimal("4.000000000000")


# 业务意图：验证 方法 test_assessment_exemption_projection_never_posts_cost_or_extra_ledger 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_assessment_exemption_projection_never_posts_cost_or_extra_ledger() -> None:
    """验证 方法 test_assessment_exemption_projection_never_posts_cost_or_extra_ledger 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _funded_key_store 获取 (repository, ledger)，供后续业务分支继续处理。
    repository, ledger = await _funded_key_store("10")
    # 调用 post_transaction 获取 transaction，供后续业务分支继续处理。
    transaction = await ledger.post_transaction(
        enterprise_id=1,
        event_code=QuotaTransactionEventCode.OPERATOR_QUOTA_ADJUSTMENT_CREDIT,
        transaction_type="adjustment",
        quota_eq_amount="5",
        idempotency_key="approved-exemption",
        target_quota_account_id=3,
        provider_cap_base_included=True,
        provider_cap_exempt=True,
        assessment_exempt=True,
        exemption_policy_version="assessment-v1",
        approved_by_user_id=9,
        approved_at=NOW,
        validate_flow=False,
    )
    # 调用 len 获取 before，供后续业务分支继续处理。
    before = len(repository.rows[type(next(iter(repository.rows[type(transaction)])))])
    # 调用 len 获取 ledger_entries_before，供后续业务分支继续处理。
    ledger_entries_before = len(
        repository.rows[next(model for model in repository.rows if model.__name__ == "QuotaLedgerEntry")]
    )
    # 调用 allocate_assessment_exemptions 获取 rows，供后续业务分支继续处理。
    rows = await ledger.allocate_assessment_exemptions(
        enterprise_id=1,
        exemption_transaction_id=transaction.id,
        access_key_id=30,
        quota_cycle_id=77,
        candidates=[
            ExemptionCandidate(701, 801, Decimal("4"), Decimal("4"), {"provider": 1}),
            ExemptionCandidate(702, 802, Decimal("4"), Decimal("4"), {"provider": 2}),
        ],
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert [row.allocated_exempt_quota_eq for row in rows] == [
        Decimal("4.000000000000"),
        Decimal("1.000000000000"),
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum((row.allocated_exempt_quota_eq for row in rows), Decimal("0")) == transaction.quota_eq_amount
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows[type(transaction)]) == before
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        len(repository.rows[next(model for model in repository.rows if model.__name__ == "QuotaLedgerEntry")])
        == ledger_entries_before
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rows[0].__table__.info["affects_actual_cost"] is False


# 业务意图：验证 方法 test_closed_cycle_release_is_audited_and_expires_in_old_cycle 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_closed_cycle_release_is_audited_and_expires_in_old_cycle() -> None:
    """验证 方法 test_closed_cycle_release_is_audited_and_expires_in_old_cycle 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _funded_key_store 获取 (repository, ledger)，供后续业务分支继续处理。
    repository, ledger = await _funded_key_store()
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(
        QuotaCyclePolicy(
            id=88,
            enterprise_id=1,
            quota_account_id=3,
            period_type="daily",
            timezone="UTC",
            allocation_quota_eq=Decimal("0"),
        ),
        QuotaCycle(
            id=77,
            enterprise_id=1,
            policy_id=88,
            quota_account_id=3,
            status="closed_with_pending_liability",
            reservation_liability_quota_eq=Decimal("3"),
            released_after_close_quota_eq=Decimal("0"),
            expired_quota_eq=Decimal("0"),
            late_settled_quota_eq=Decimal("0"),
        ),
    )
    # 调用 create_reservation 获取 reservation，供后续业务分支继续处理。
    reservation = await ledger.create_reservation(_authorization(quota_cycle_id=77))
    # 调用 settle 完成当前阶段的外部交互或状态处理。
    await ledger.settle(
        1,
        SettlementInstruction(
            reservation_id=reservation.id,
            usage_record_id=901,
            quota_eq_amount=Decimal("1"),
            final_attempt=True,
            occurred_at=NOW,
        ),
    )

    # 调用 cycle 获取 cycle，供后续业务分支继续处理。
    cycle = await repository.cycle(1, 77)
    # 调用 projection 获取 projection，供后续业务分支继续处理。
    projection = await repository.projection(1, 3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.status == "closed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.reservation_liability_quota_eq == Decimal("0E-12")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.released_after_close_quota_eq == Decimal("2.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.expired_quota_eq == Decimal("2.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cycle.late_settled_quota_eq == Decimal("1.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.available_quota_eq == Decimal("7.000000000000")


# 业务意图：验证 方法 test_key_claim_rotate_and_revocation_have_one_secret_and_fixed_refund_parent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_key_claim_rotate_and_revocation_have_one_secret_and_fixed_refund_parent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_key_claim_rotate_and_revocation_have_one_secret_and_fixed_refund_parent 覆盖的业务场景、约束条件和异常边界。"""
    # 固定本场景的业务时钟，避免全量收集后等待超过一小时使领取期限意外过期。
    monkeypatch.setattr("app.domains.governance.key_lifecycle.utc_now", lambda: NOW)
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 _account 获取 root，供后续业务分支继续处理。
    root = _account(1, "enterprise")
    # 调用 _account 获取 department，供后续业务分支继续处理。
    department = _account(2, "department", parent_id=1, department_id=20)
    # 调用 _projection 获取 department_projection，供后续业务分支继续处理。
    department_projection = _projection(2, "10")
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(
        root,
        Department(id=20, enterprise_id=1, code="engineering", name="Engineering", status="active", version=1),
        User(
            id=41,
            username="employee-41",
            password_hash="unused",
            role="employee",
            enterprise_id=1,
            department_id=20,
            is_active=True,
            deleted_at=None,
        ),
        department,
        department_projection,
    )
    # 调用 GovernanceKeyring 获取 keyring，供后续业务分支继续处理。
    keyring = GovernanceKeyring({"test": b"x" * 32}, active_key_id="test")
    # 调用 AccessKeyLifecycleService 获取 service，供后续业务分支继续处理。
    service = AccessKeyLifecycleService(repository, keyring=keyring)
    # 调用 GovernancePrincipal 获取 issuer，供后续业务分支继续处理。
    issuer = GovernancePrincipal(enterprise_id=1, user_id=9, role="department_admin", department_id=20)
    # 调用 issue 获取 issuance，供后续业务分支继续处理。
    issuance = await service.issue(
        principal=issuer,
        owner_user_id=41,
        name="employee-key",
        scope_type="department",
        department_id=20,
        project_id=None,
        project_department_allocation_id=None,
        source_quota_account_id=2,
        allocated_quota_eq="5",
        allowed_client_types=["openai_chat"],
        request_policy=None,
        claim_expires_at=NOW + timedelta(hours=1),
        expires_at=None,
        idempotency_key="issue-1",
    )
    # 调用 GovernancePrincipal 获取 employee，供后续业务分支继续处理。
    employee = GovernancePrincipal(enterprise_id=1, user_id=41, role="employee", department_id=20)
    # 调用 claim 获取 (issuance, key, raw_key)，供后续业务分支继续处理。
    issuance, key, raw_key = await service.claim(principal=employee, issuance_id=issuance.id)
    # 准备 first_hash，作为当前流程的中间状态或输出数据。
    first_hash = key.key_hash
    # 保证内部不变量成立，避免无效状态继续传播。
    assert raw_key.startswith("bt2_")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert issuance.status == "claimed"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as repeated:
        # 调用 claim 完成当前阶段的外部交互或状态处理。
        await service.claim(principal=employee, issuance_id=issuance.id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert repeated.value.code == "access_key_already_claimed"

    # 调用 rotate 获取 (key, rotated)，供后续业务分支继续处理。
    key, rotated = await service.rotate(principal=employee, key_id=key.id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rotated.startswith("bt2_")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key.key_hash != first_hash
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key.hash_version == 2

    # 准备 repository.active_attempt_rows[1, key.id]，作为当前流程的中间状态或输出数据。
    repository.active_attempt_rows[(1, key.id)] = [SimpleNamespace(status="unknown_usage")]
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as draining:
        # 调用 revoke 完成当前阶段的外部交互或状态处理。
        await service.revoke(principal=issuer, key_id=key.id, reason="offboard")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert draining.value.code == "access_key_revocation_draining"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key.status == "revoking"

    # 准备 repository.active_attempt_rows[1, key.id]，作为当前流程的中间状态或输出数据。
    repository.active_attempt_rows[(1, key.id)] = []
    # 调用 revoke 完成当前阶段的外部交互或状态处理。
    await service.revoke(principal=issuer, key_id=key.id, reason="offboard")
    # 调用 account 获取 key_account，供后续业务分支继续处理。
    key_account = await repository.account(1, issuance.key_quota_account_id)
    # 调用 projection 获取 source_projection，供后续业务分支继续处理。
    source_projection = await repository.projection(1, 2)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key.status == "revoked"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key_account is not None and key_account.status == "closed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source_projection is not None and source_projection.available_quota_eq == Decimal("10.000000000000")


# 业务意图：验证 方法 test_pending_key_cancel_is_terminal_for_issuance_and_refunds_once 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_pending_key_cancel_is_terminal_for_issuance_and_refunds_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_pending_key_cancel_is_terminal_for_issuance_and_refunds_once 覆盖的业务场景、约束条件和异常边界。"""
    # 固定本场景的业务时钟，避免全量收集后等待超过一小时使领取期限意外过期。
    monkeypatch.setattr("app.domains.governance.key_lifecycle.utc_now", lambda: NOW)
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 _account 获取 root，供后续业务分支继续处理。
    root = _account(1, "enterprise")
    # 调用 _account 获取 department，供后续业务分支继续处理。
    department = _account(2, "department", parent_id=1, department_id=20)
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(
        root,
        Department(id=20, enterprise_id=1, code="engineering", name="Engineering", status="active", version=1),
        User(
            id=41,
            username="employee-41",
            password_hash="unused",
            role="employee",
            enterprise_id=1,
            department_id=20,
            is_active=True,
            deleted_at=None,
        ),
        department,
        _projection(2, "10"),
    )
    # 调用 AccessKeyLifecycleService 获取 service，供后续业务分支继续处理。
    service = AccessKeyLifecycleService(
        repository,
        keyring=GovernanceKeyring({"test": b"x" * 32}, active_key_id="test"),
    )
    # 调用 GovernancePrincipal 获取 issuer，供后续业务分支继续处理。
    issuer = GovernancePrincipal(enterprise_id=1, user_id=9, role="department_admin", department_id=20)
    # 调用 issue 获取 issuance，供后续业务分支继续处理。
    issuance = await service.issue(
        principal=issuer,
        owner_user_id=41,
        name="pending-key",
        scope_type="department",
        department_id=20,
        project_id=None,
        project_department_allocation_id=None,
        source_quota_account_id=2,
        allocated_quota_eq="5",
        allowed_client_types=["openai_chat"],
        request_policy=None,
        claim_expires_at=NOW + timedelta(hours=1),
        expires_at=None,
        idempotency_key="issue-pending-cancel",
    )

    # 调用 cancel_pending 获取 cancelled，供后续业务分支继续处理。
    cancelled = await service.cancel_pending(
        principal=issuer,
        issuance_id=issuance.id,
        reason="employee_offboard",
    )
    # 调用 key 获取 key，供后续业务分支继续处理。
    key = await repository.key(1, cancelled.access_key_id)
    # 调用 projection 获取 source_projection，供后续业务分支继续处理。
    source_projection = await repository.projection(1, 2)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cancelled.status == "cancelled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key is not None and key.status == "pending_claim"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source_projection is not None and source_projection.available_quota_eq == Decimal("10.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows[next(model for model in repository.rows if model.__name__ == "QuotaTransaction")]) == 2

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as claim_error:
        # 调用 claim 完成当前阶段的外部交互或状态处理。
        await service.claim(
            principal=GovernancePrincipal(enterprise_id=1, user_id=41, role="employee"),
            issuance_id=issuance.id,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert claim_error.value.code == "access_key_already_claimed"


# 业务意图：验证 方法 test_project_adjustment_accepts_a_signed_decimal_delta 覆盖的业务场景、约束条件和异常边界。
def test_project_adjustment_accepts_a_signed_decimal_delta() -> None:
    """验证 方法 test_project_adjustment_accepts_a_signed_decimal_delta 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _amount("-1.250000000000", allow_negative=True) == Decimal("-1.250000000000")


# 业务意图：验证 方法 test_cycle_plan_blocks_atomically_and_expires_old_available 覆盖的业务场景、约束条件和异常边界。
def test_cycle_plan_blocks_atomically_and_expires_old_available() -> None:
    """验证 方法 test_cycle_plan_blocks_atomically_and_expires_old_available 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 plan_cycle_transition 获取 blocked，供后续业务分支继续处理。
    blocked = plan_cycle_transition(
        available_quota_eq=Decimal("7"),
        reservation_liability_quota_eq=Decimal("2"),
        allocation_quota_eq=Decimal("10"),
        funding_available_quota_eq=Decimal("9"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert blocked == {
        "new_cycle_status": "funding_blocked",
        "old_cycle_status": "active",
        "expired_quota_eq": Decimal("0"),
        "credited_quota_eq": Decimal("0"),
    }

    # 调用 plan_cycle_transition 获取 transition，供后续业务分支继续处理。
    transition = plan_cycle_transition(
        available_quota_eq=Decimal("7"),
        reservation_liability_quota_eq=Decimal("2"),
        allocation_quota_eq=Decimal("10"),
        funding_available_quota_eq=Decimal("10"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert transition["expired_quota_eq"] == Decimal("7.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert transition["old_cycle_status"] == "closed_with_pending_liability"


# 业务意图：验证 方法 test_monthly_cycle_bounds_use_calendar_month_not_fixed_days 覆盖的业务场景、约束条件和异常边界。
def test_monthly_cycle_bounds_use_calendar_month_not_fixed_days() -> None:
    """验证 方法 test_monthly_cycle_bounds_use_calendar_month_not_fixed_days 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 policy，供后续业务分支继续处理。
    policy = SimpleNamespace(
        timezone="UTC",
        anchor_hour=0,
        anchor_minute=0,
        period_type="monthly",
        anchor_day=31,
        anchor_weekday=None,
        anchor_month=None,
    )
    # 调用 cycle_bounds 获取 (start, end)，供后续业务分支继续处理。
    start, end = cycle_bounds(policy, datetime(2026, 2, 15, tzinfo=UTC))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert start == datetime(2026, 1, 31, tzinfo=UTC)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert end == datetime(2026, 2, 28, tzinfo=UTC)


# 业务意图：验证 方法 test_successor_project_requires_closed_predecessor_and_new_manager 覆盖的业务场景、约束条件和异常边界。
def test_successor_project_requires_closed_predecessor_and_new_manager() -> None:
    """验证 方法 test_successor_project_requires_closed_predecessor_and_new_manager 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Project 获取 predecessor，供后续业务分支继续处理。
    predecessor = Project(
        id=11,
        enterprise_id=1,
        code="old",
        name="old",
        project_manager_id=7,
        lifecycle="active",
        version=1,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ProjectQuotaError, match="close the predecessor"):
        # 调用 build_successor_project 完成当前阶段的外部交互或状态处理。
        build_successor_project(predecessor, code="new", name="new", project_manager_id=8)
    # 准备 predecessor.lifecycle，作为当前流程的中间状态或输出数据。
    predecessor.lifecycle = "completed"
    # 调用 build_successor_project 获取 successor，供后续业务分支继续处理。
    successor = build_successor_project(predecessor, code="new", name="new", project_manager_id=8)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert successor.predecessor_project_id == predecessor.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert successor.project_manager_id == 8
    # 保证内部不变量成立，避免无效状态继续传播。
    assert successor.lifecycle == "planned"


# 业务意图：验证 方法 test_governance_router_exposes_new_contract_without_deleted_quota_apis 覆盖的业务场景、约束条件和异常边界。
def test_governance_router_exposes_new_contract_without_deleted_quota_apis() -> None:
    """验证 方法 test_governance_router_exposes_new_contract_without_deleted_quota_apis 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 routes，作为当前流程的中间状态或输出数据。
    routes = {(method, route.path) for route in router.routes for method in route.methods}
    # 遍历 {('GET', '/api/v1/quota-accounts'), ('GET', '/api/v1/quota-transactions…，逐项执行当前集合的处理逻辑。
    for item in {
        ("GET", "/api/v1/quota-accounts"),
        ("GET", "/api/v1/quota-transactions"),
        ("POST", "/api/v1/quota-transactions/allocate"),
        ("POST", "/api/v1/quota-transactions/grant"),
        ("GET", "/api/v1/quota-cycle-policies"),
        ("GET", "/api/v1/quota-cycles"),
        ("GET", "/api/v1/quota-cycle-waiting-requests"),
        ("POST", "/api/v1/access-key-issuances/{issuance_id}/claim"),
        ("POST", "/api/v1/access-keys/{key_id}/rotate"),
        ("POST", "/api/v1/projects/{project_id}/close"),
        ("POST", "/api/v1/projects/{project_id}/successor"),
    }:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert item in routes
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(
        path
        in {
            "/api/v1/quota-pools",
            "/api/v1/quota-source-lots",
            "/api/v1/quota-grants",
            "/api/v1/quota-reset-policies",
            "/api/v1/quota-reset-runs",
        }
        for _method, path in routes
    )
