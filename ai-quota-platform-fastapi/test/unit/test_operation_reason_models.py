"""Operation reason dictionary model and contract checks."""

# 模块说明：实现 test_operation_reason_models 的职责、边界和可观察行为。

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ReconciliationMatch

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    DEFAULT_OPERATION_REASON_TEMPLATES,
    OperationReasonNotePolicy,
    OperationReasonScene,
    OperationReasonStatus,
    QuotaReservationReleaseReason,
    QuotaTransactionActorType,
    QuotaTransactionEventCode,
)

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    OperationReasonCode,
    ProjectQuotaClosure,
    QuotaReservation,
    QuotaTransaction,
)

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountWindowReservation, StickyBinding


# 业务意图：Return normalized CHECK SQL for a model.
def _checks(model: type) -> str:
    """Return normalized CHECK SQL for a model."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return " ".join(
        " ".join(str(constraint.sqltext).split())
        for constraint in model.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    )


# 业务意图：Return model unique-constraint column tuples.
def _unique_sets(model: type) -> set[tuple[str, ...]]:
    """Return model unique-constraint column tuples."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        tuple(constraint.columns.keys())
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


# 业务意图：Return local and remote column tuples for composite foreign keys.
def _foreign_key_sets(model: type) -> set[tuple[tuple[str, ...], tuple[str, ...]]]:
    """Return local and remote column tuples for composite foreign keys."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        (
            tuple(constraint.columns.keys()),
            tuple(element.target_fullname for element in constraint.elements),
        )
        for constraint in model.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }


# 业务意图：Every scene has exactly one default template.
def test_operation_reason_contracts_cover_ten_scenes_and_defaults() -> None:
    """Every scene has exactly one default template."""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(OperationReasonScene) == 10
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(DEFAULT_OPERATION_REASON_TEMPLATES) == 30
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {template.scene for template in DEFAULT_OPERATION_REASON_TEMPLATES} == set(OperationReasonScene)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(
        sum(1 for template in DEFAULT_OPERATION_REASON_TEMPLATES if template.scene == scene and template.is_default)
        == 1
        for scene in OperationReasonScene
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(OperationReasonNotePolicy) == {"optional", "required", "forbidden"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(OperationReasonStatus) == {"active", "inactive"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(QuotaTransactionActorType) == {"user", "system", "worker", "approval"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert QuotaTransactionEventCode.PROJECT_ADJUSTMENT_DEBIT == "project_adjustment_debit"


# 业务意图：The dictionary prevents cross-tenant and cross-scene references.
def test_operation_reason_dictionary_constraints_are_tenant_and_scene_scoped() -> None:
    """The dictionary prevents cross-tenant and cross-scene references."""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = OperationReasonCode.__table__
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(OperationReasonCode)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "enterprise_id",
        "scene",
        "code",
        "name_zh_cn",
        "name_en",
        "description",
        "note_policy",
        "status",
        "is_default",
        "sort_order",
        "active_default_key",
        "created_by_user_id",
        "updated_by_user_id",
        "version",
    } <= set(table.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "scene", "code") in _unique_sets(OperationReasonCode)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "id", "scene") in _unique_sets(OperationReasonCode)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("active_default_key",) in _unique_sets(OperationReasonCode)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "project_close" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_grant" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "note_policy IN ('optional','required','forbidden')" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "is_default = 0 OR status = 'active'" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "{1,63}" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "sort_order >= 0" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "CHAR_LENGTH(TRIM(name_zh_cn)) > 0" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.c.active_default_key.computed is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.info["physical_delete"] is False


# 业务意图：The ledger stores event, business reason, and note independently.
def test_quota_transaction_separates_event_reason_and_note() -> None:
    """The ledger stores event, business reason, and note independently."""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = QuotaTransaction.__table__
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(QuotaTransaction)
    # 调用 _foreign_key_sets 获取 foreign_keys，供后续业务分支继续处理。
    foreign_keys = _foreign_key_sets(QuotaTransaction)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"event_code", "operation_reason_id", "operation_reason_scene", "note"} <= set(table.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"reason_code", "reason_text"}.isdisjoint(table.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.c.event_code.nullable is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "approval" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "usage_settlement_reversal" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "operation_reason_id IS NULL AND operation_reason_scene IS NULL" in checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        ("enterprise_id", "operation_reason_id", "operation_reason_scene"),
        (
            "operation_reason_codes.enterprise_id",
            "operation_reason_codes.id",
            "operation_reason_codes.scene",
        ),
    ) in foreign_keys


# 业务意图：Project closure always has a project-close dictionary reason.
def test_project_closure_requires_project_close_reason() -> None:
    """Project closure always has a project-close dictionary reason."""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = ProjectQuotaClosure.__table__
    # 调用 _checks 获取 checks，供后续业务分支继续处理。
    checks = _checks(ProjectQuotaClosure)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"operation_reason_id", "operation_reason_scene", "note"} <= set(table.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"reason_code", "reason_text"}.isdisjoint(table.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.c.operation_reason_id.nullable is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.c.operation_reason_scene.nullable is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "operation_reason_scene = 'project_close'" in checks


# 业务意图：Costing and supply models expose only the clean-cut fields.
def test_reconciliation_and_supply_models_use_final_fields() -> None:
    """Costing and supply models expose only the clean-cut fields."""
    # 准备 reconciliation，作为当前流程的中间状态或输出数据。
    reconciliation = ReconciliationMatch.__table__
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"difference_type", "note"} <= set(reconciliation.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "reason_code" not in reconciliation.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "subscription_fixed_fee" in _checks(ReconciliationMatch)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "release_reason" not in AccountWindowReservation.__table__.c
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "binding_reason" not in StickyBinding.__table__.c
    # 调用 _checks 获取 reservation_checks，供后续业务分支继续处理。
    reservation_checks = _checks(QuotaReservation)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(QuotaReservationReleaseReason) == {
        "request_terminal",
        "reservation_expired",
        "gateway_no_usage",
        "stream_usage_missing",
        "client_cancelled",
        "stream_transport_failed",
        "confirmed_no_usage",
        "ttl",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "release_reason IS NULL OR release_reason IN" in reservation_checks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "reservation_expired" in reservation_checks
