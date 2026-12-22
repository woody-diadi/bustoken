"""Schema contracts for the QUOTA-EQ governance ledger domain."""

# 模块说明：实现 test_governance_models 的职责、边界和可观察行为。

# 装配 Iterable 依赖，使 test_governance_models 使用标准接口完成其职责
from collections.abc import Iterable

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import CheckConstraint, Numeric, UniqueConstraint

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import __all__ as governance_exports

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    AccessKeyIssuance,
    Department,
    OperationReasonCode,
    Project,
    ProjectDepartmentAllocation,
    ProjectQuotaClosure,
    ProjectQuotaClosureLine,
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


# 准备 GOVERNANCE_MODELS，作为当前流程的中间状态或输出数据。
GOVERNANCE_MODELS = (
    Department,
    OperationReasonCode,
    Project,
    ProjectDepartmentAllocation,
    AccessKey,
    QuotaAccount,
    QuotaCyclePolicy,
    QuotaCycle,
    QuotaCycleWaitingRequest,
    QuotaReservation,
    QuotaTransaction,
    QuotaLedgerEntry,
    QuotaReservationEvent,
    QuotaBalanceProjection,
    AccessKeyIssuance,
    ProjectQuotaClosure,
    ProjectQuotaClosureLine,
    QuotaAssessmentExemptionAllocation,
)


# 业务意图：为测试场景构造 方法 _checks 所需的输入、状态或替身。
def _checks(model) -> str:
    """为测试场景构造 方法 _checks 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return " ".join(
        " ".join(str(constraint.sqltext).split())
        for constraint in model.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    )


# 业务意图：为测试场景构造 方法 _unique_sets 所需的输入、状态或替身。
def _unique_sets(model) -> set[tuple[str, ...]]:
    """为测试场景构造 方法 _unique_sets 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        tuple(constraint.columns.keys())
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


# 业务意图：为测试场景构造 方法 _assert_amount_columns 所需的输入、状态或替身。
def _assert_amount_columns(model, names: Iterable[str]) -> None:
    """为测试场景构造 方法 _assert_amount_columns 所需的输入、状态或替身。"""
    # 遍历 names，逐项执行当前集合的处理逻辑。
    for name in names:
        # 准备 column_type，作为当前流程的中间状态或输出数据。
        column_type = model.__table__.c[name].type
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(column_type, Numeric), f"{model.__tablename__}.{name}"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (column_type.precision, column_type.scale) == (24, 12)


# 业务意图：验证 方法 test_governance_exports_and_tables_are_quota_eq_native 覆盖的业务场景、约束条件和异常边界。
def test_governance_exports_and_tables_are_quota_eq_native() -> None:
    """验证 方法 test_governance_exports_and_tables_are_quota_eq_native 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 expected_names，作为当前流程的中间状态或输出数据。
    expected_names = {model.__name__ for model in GOVERNANCE_MODELS}
    # 准备 expected_tables，作为当前流程的中间状态或输出数据。
    expected_tables = {model.__tablename__ for model in GOVERNANCE_MODELS}

    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(governance_exports) == expected_names
    # 保证内部不变量成立，避免无效状态继续传播。
    assert expected_tables == {
        "departments",
        "operation_reason_codes",
        "projects",
        "project_department_allocations",
        "access_keys",
        "quota_accounts",
        "quota_cycle_policies",
        "quota_cycles",
        "quota_cycle_waiting_requests",
        "quota_reservations",
        "quota_transactions",
        "quota_ledger_entries",
        "quota_reservation_events",
        "quota_balance_projections",
        "access_key_issuances",
        "project_quota_closures",
        "project_quota_closure_lines",
        "quota_assessment_exemption_allocations",
    }

    # 遍历 GOVERNANCE_MODELS，逐项执行当前集合的处理逻辑。
    for model in GOVERNANCE_MODELS:
        # 准备 columns，作为当前流程的中间状态或输出数据。
        columns = model.__table__.c
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "enterprise_id" in columns
        # 保证内部不变量成立，避免无效状态继续传播。
        assert columns.enterprise_id.nullable is False
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "version" in columns
        # 保证内部不变量成立，避免无效状态继续传播。
        assert columns.version.nullable is False
        # 保证内部不变量成立，避免无效状态继续传播。
        assert columns.created_at.server_default is not None
        # 保证内部不变量成立，避免无效状态继续传播。
        assert columns.updated_at.server_default is not None


# 业务意图：验证 方法 test_old_quota_pool_and_multi_unit_symbols_are_absent 覆盖的业务场景、约束条件和异常边界。
def test_old_quota_pool_and_multi_unit_symbols_are_absent() -> None:
    """验证 方法 test_old_quota_pool_and_multi_unit_symbols_are_absent 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 old_names，作为当前流程的中间状态或输出数据。
    old_names = {
        "BudgetAccount",
        "ProjectManagerQuotaPool",
        "QuotaGrant",
        "QuotaPool",
        "QuotaResetPolicy",
        "QuotaResetRun",
        "QuotaResetWaitingRequest",
        "QuotaSourceLot",
    }
    # 调用 globals 获取 namespace，供后续业务分支继续处理。
    namespace = globals()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert old_names.isdisjoint(namespace)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(column in Project.__table__.c for column in {"total_quota", "used_quota", "budget", "billing_mode"})


# 业务意图：验证 方法 test_project_and_department_are_configuration_axes 覆盖的业务场景、约束条件和异常边界。
def test_project_and_department_are_configuration_axes() -> None:
    """验证 方法 test_project_and_department_are_configuration_axes 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "cost_center_code" not in Department.__table__.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"quota_account_id", "total_quota", "used_quota", "billing_mode"}.isdisjoint(
        ProjectDepartmentAllocation.__table__.c.keys()
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"predecessor_project_id", "project_manager_id"} <= set(Project.__table__.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "project_id", "department_id", "allocation_version") in _unique_sets(
        ProjectDepartmentAllocation
    )


# 业务意图：验证 方法 test_quota_account_scope_is_single_subject_and_quota_eq_only 覆盖的业务场景、约束条件和异常边界。
def test_quota_account_scope_is_single_subject_and_quota_eq_only() -> None:
    """验证 方法 test_quota_account_scope_is_single_subject_and_quota_eq_only 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = QuotaAccount.__table__
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(QuotaAccount)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "scope_type IN ('enterprise','department','project_manager','project','project_department','access_key')"
        in checks
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "warning_threshold_ratio BETWEEN 0 AND 1" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"unit", "currency", "hard_limit", "soft_limit"}.isdisjoint(table.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "code") in _unique_sets(QuotaAccount)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "subject_key") in _unique_sets(QuotaAccount)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.info["unit"] == "QUOTA-EQ"


# 业务意图：验证 方法 test_cycle_policy_cycle_and_waiting_request_preserve_fifo_semantics 覆盖的业务场景、约束条件和异常边界。
def test_cycle_policy_cycle_and_waiting_request_preserve_fifo_semantics() -> None:
    """验证 方法 test_cycle_policy_cycle_and_waiting_request_preserve_fifo_semantics 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _checks 获取 policy_checks，供后续业务分支继续处理。
    policy_checks = _checks(QuotaCyclePolicy)
    # 调用 _checks 获取 cycle_checks，供后续业务分支继续处理。
    cycle_checks = _checks(QuotaCycle)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "allocation_quota_eq >= 0" in policy_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "period_type IN ('daily','weekly','monthly','quarterly','yearly','custom')" in policy_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "period_end > period_start" in cycle_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "closed_with_pending_liability" in cycle_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert QuotaCycle.__table__.info["calendar_interval"] == "[start,end)"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert QuotaCycleWaitingRequest.__table__.info["fifo"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("quota_cycle_id", "sequence_no") in _unique_sets(QuotaCycleWaitingRequest)


# 业务意图：验证 方法 test_reservation_transaction_and_ledger_are_append_only_and_precise 覆盖的业务场景、约束条件和异常边界。
def test_reservation_transaction_and_ledger_are_append_only_and_precise() -> None:
    """验证 方法 test_reservation_transaction_and_ledger_are_append_only_and_precise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _checks 获取 reservation_checks，供后续业务分支继续处理。
    reservation_checks = _checks(QuotaReservation)
    # 调用 _checks 获取 transaction_checks，供后续业务分支继续处理。
    transaction_checks = _checks(QuotaTransaction)
    # 调用 _checks 获取 ledger_checks，供后续业务分支继续处理。
    ledger_checks = _checks(QuotaLedgerEntry)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "request_id", "attempt_no") in _unique_sets(QuotaReservation)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "overrun_quota_eq = GREATEST(settled_quota_eq - authorized_quota_eq, 0)" in reservation_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_eq_amount > 0" in transaction_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "provider_cap_exempt" in transaction_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "entry_no IN (1,2)" in ledger_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert QuotaTransaction.__table__.info["immutable"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert QuotaLedgerEntry.__table__.info["immutable"] is True
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        QuotaReservation,
        ("estimated_quota_eq", "authorized_quota_eq", "settled_quota_eq", "remaining_reserved_quota_eq"),
    )
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(QuotaTransaction, ("quota_eq_amount",))
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(QuotaLedgerEntry, ("quota_eq_amount",))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"grant_id", "source_lot_id", "entry_type", "unit"}.isdisjoint(QuotaLedgerEntry.__table__.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"grant_id", "unit"}.isdisjoint(QuotaReservation.__table__.c.keys())


# 业务意图：验证 方法 test_reservation_events_and_balance_projection_are_rebuildable 覆盖的业务场景、约束条件和异常边界。
def test_reservation_events_and_balance_projection_are_rebuildable() -> None:
    """验证 方法 test_reservation_events_and_balance_projection_are_rebuildable 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _checks 获取 event_checks，供后续业务分支继续处理。
    event_checks = _checks(QuotaReservationEvent)
    # 调用 _checks 获取 projection_checks，供后续业务分支继续处理。
    projection_checks = _checks(QuotaBalanceProjection)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "settled_delta_quota_eq = 0 OR quota_transaction_id IS NOT NULL" in event_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "available_quota_eq = credited_quota_eq - debited_quota_eq - reserved_quota_eq" in projection_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert QuotaReservationEvent.__table__.info["immutable"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert QuotaBalanceProjection.__table__.info["projection"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert QuotaBalanceProjection.__table__.info["unit"] == "QUOTA-EQ"
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        QuotaBalanceProjection,
        ("credited_quota_eq", "debited_quota_eq", "reserved_quota_eq", "available_quota_eq"),
    )


# 业务意图：验证 方法 test_access_key_claim_and_project_closure_keep_fixed_scope 覆盖的业务场景、约束条件和异常边界。
def test_access_key_claim_and_project_closure_keep_fixed_scope() -> None:
    """验证 方法 test_access_key_claim_and_project_closure_keep_fixed_scope 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _checks 获取 access_key_checks，供后续业务分支继续处理。
    access_key_checks = _checks(AccessKey)
    # 调用 _checks 获取 issuance_checks，供后续业务分支继续处理。
    issuance_checks = _checks(AccessKeyIssuance)
    # 调用 _checks 获取 closure_checks，供后续业务分支继续处理。
    closure_checks = _checks(ProjectQuotaClosure)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "pending_claim" in access_key_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert AccessKey.__table__.info["secret_plaintext_stored"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert AccessKeyIssuance.__table__.info["claim_once"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "claim_expires_at > created_at" in issuance_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProjectQuotaClosure.__table__.info["exactly_once"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ProjectQuotaClosure.__table__.info["drains_liability"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "draining" in closure_checks
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(AccessKeyIssuance, ("allocated_quota_eq",))
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        ProjectQuotaClosureLine,
        ("source_available_quota_eq", "returned_quota_eq", "settled_quota_eq", "reserved_quota_eq"),
    )


# 业务意图：验证 方法 test_assessment_exemption_is_report_only 覆盖的业务场景、约束条件和异常边界。
def test_assessment_exemption_is_report_only() -> None:
    """验证 方法 test_assessment_exemption_is_report_only 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = QuotaAssessmentExemptionAllocation.__table__
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(QuotaAssessmentExemptionAllocation)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.info["projection"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.info["affects_actual_cost"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "allocated_exempt_quota_eq <= candidate_exempt_quota_eq" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "exemption_transaction_id", "usage_record_id") in _unique_sets(
        QuotaAssessmentExemptionAllocation
    )
    # 调用 _assert_amount_columns 完成当前阶段的外部交互或状态处理。
    _assert_amount_columns(
        QuotaAssessmentExemptionAllocation,
        ("candidate_exempt_quota_eq", "allocated_exempt_quota_eq"),
    )
