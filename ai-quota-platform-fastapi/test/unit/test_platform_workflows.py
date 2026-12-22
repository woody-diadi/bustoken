"""Focused contracts for restored platform workflows."""

# 模块说明：实现 test_platform_workflows 的职责、边界和可观察行为。

from datetime import datetime

# 装配 Decimal 依赖，使 test_platform_workflows 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_platform_workflows 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_platform_workflows 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_platform_workflows 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select
from sqlalchemy.dialects import mysql

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import OperationReasonScene, ResolvedOperationReason

# 复用真实实现 app.domains.platform.api.approvals，避免在本模块复制其规则
from app.domains.platform.api.approvals import _template_manage_scope, _template_scope

# 复用真实实现 app.domains.platform.api.audit，避免在本模块复制其规则
from app.domains.platform.api.audit import _audit_query, _conditions
from app.domains.platform.models.approval_request import ApprovalRequest

# 复用真实实现 app.domains.platform.models.approval_template，避免在本模块复制其规则
from app.domains.platform.models.approval_template import ApprovalTemplate

# 复用真实实现 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用真实实现 app.domains.platform.models.audit_log_archive，避免在本模块复制其规则
from app.domains.platform.models.audit_log_archive import AuditLogArchive

# 复用真实实现 app.domains.platform.schemas.approval，避免在本模块复制其规则
from app.domains.platform.schemas.approval import TemplateCreate
from app.domains.platform.services.approval_policy import decision_scope

# 复用真实实现 app.domains.platform.services.approval_service，避免在本模块复制其规则
from app.domains.platform.services.approval_service import (
    ApprovalError,
    ApprovalService,
    _execute_business_action,
    _execute_cost_version_publish,
    _execute_quota_change,
)

# 复用真实实现 tools.http_contract，避免在本模块复制其规则
from tools.http_contract import full_schema


# 业务意图：为测试场景构造 方法 _user 所需的输入、状态或替身。
def _user(*, user_id=7, username="owner", role="enterprise_owner", custom_role_id=None, enterprise_id=3):
    """为测试场景构造 方法 _user 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        id=user_id,
        username=username,
        role=role,
        custom_role_id=custom_role_id,
        department_id=11,
        enterprise_id=enterprise_id,
        is_admin=lambda: role == "admin",
        is_department_admin=lambda: role == "department_admin",
        is_employee=lambda: role == "employee",
    )


# 业务意图：验证 方法 test_restored_platform_routes_use_management_v1 覆盖的业务场景、约束条件和异常边界。
def test_restored_platform_routes_use_management_v1() -> None:
    """验证 方法 test_restored_platform_routes_use_management_v1 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 paths，作为当前流程的中间状态或输出数据。
    paths = full_schema()["paths"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/approval/templates" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/approval/tasks/pending" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/audit/logs" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/audit-logs/export" in paths


# 业务意图：验证 方法 test_template_contract_requires_at_least_one_valid_step 覆盖的业务场景、约束条件和异常边界。
def test_template_contract_requires_at_least_one_valid_step() -> None:
    """验证 方法 test_template_contract_requires_at_least_one_valid_step 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 model_validate 获取 body，供后续业务分支继续处理。
    body = TemplateCreate.model_validate(
        {
            "name": "额度审批",
            "code": "quota-approval",
            "biz_type": "quota_change",
            "steps": [{"step_order": 1, "approver_type": "role", "approver_value": "enterprise_owner"}],
        }
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body.steps[0].step_order == 1


# 业务意图：验证 方法 test_template_contract_exposes_system_and_enterprise_scopes 覆盖的业务场景、约束条件和异常边界。
def test_template_contract_exposes_system_and_enterprise_scopes() -> None:
    """验证 方法 test_template_contract_exposes_system_and_enterprise_scopes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 model_validate 获取 body，供后续业务分支继续处理。
    body = TemplateCreate.model_validate(
        {
            "name": "企业额度审批",
            "code": "enterprise-quota-approval",
            "biz_type": "quota_change",
            "scope_type": "enterprise",
            "enterprise_id": 3,
            "steps": [{"step_order": 1, "approver_type": "role", "approver_value": "enterprise_owner"}],
        }
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body.scope_type == "enterprise"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body.enterprise_id == 3


# 业务意图：验证 方法 test_enterprise_owner_template_scope_cannot_manage_system_templates 覆盖的业务场景、约束条件和异常边界。
def test_enterprise_owner_template_scope_cannot_manage_system_templates() -> None:
    """验证 方法 test_enterprise_owner_template_scope_cannot_manage_system_templates 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _user 获取 user，供后续业务分支继续处理。
    user = _user(role="enterprise_owner", enterprise_id=3)
    # 调用 lower 获取 visible_sql，供后续业务分支继续处理。
    visible_sql = str(
        select(ApprovalTemplate).where(*_template_scope(user)).compile(compile_kwargs={"literal_binds": True})
    ).lower()
    # 调用 lower 获取 managed_sql，供后续业务分支继续处理。
    managed_sql = str(
        select(ApprovalTemplate).where(*_template_manage_scope(user)).compile(compile_kwargs={"literal_binds": True})
    ).lower()

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scope_type = 'system'" in visible_sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "enterprise_id = 3" in visible_sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "scope_type = 'enterprise'" in managed_sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "enterprise_id = 3" in managed_sql


# 业务意图：验证 方法 test_enterprise_owner_template_defaults_to_own_enterprise_scope 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_enterprise_owner_template_defaults_to_own_enterprise_scope() -> None:
    """验证 方法 test_enterprise_owner_template_defaults_to_own_enterprise_scope 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 db，供后续业务分支继续处理。
    db = SimpleNamespace(
        scalar=AsyncMock(return_value=None),
        add=lambda value: setattr(db, "template", value),
        commit=AsyncMock(),
        refresh=AsyncMock(),
    )
    # 调用 model_validate 获取 body，供后续业务分支继续处理。
    body = TemplateCreate.model_validate(
        {
            "name": "企业额度审批",
            "code": "enterprise-quota-approval",
            "biz_type": "quota_change",
            "steps": [{"step_order": 1, "approver_type": "role", "approver_value": "enterprise_owner"}],
        }
    )

    # 调用 create_template 获取 result，供后续业务分支继续处理。
    result = await ApprovalService.create_template(db, owner=_user(enterprise_id=3), body=body)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.scope_type == "enterprise"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.enterprise_id == 3


# 业务意图：验证 方法 test_unbound_user_has_no_pending_cross_enterprise_tasks 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_unbound_user_has_no_pending_cross_enterprise_tasks() -> None:
    """验证 方法 test_unbound_user_has_no_pending_cross_enterprise_tasks 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 db，供后续业务分支继续处理。
    db = SimpleNamespace(execute=AsyncMock())
    # 调用 pending_tasks 获取 result，供后续业务分支继续处理。
    result = await ApprovalService.pending_tasks(
        db,
        user=_user(role="enterprise_owner", enterprise_id=None),
        page=1,
        per_page=20,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == {"data": [], "total": 0}
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    db.execute.assert_not_awaited()


# 业务意图：验证 方法 test_archived_audit_query_unifies_active_and_archive_tables 覆盖的业务场景、约束条件和异常边界。
def test_archived_audit_query_unifies_active_and_archive_tables() -> None:
    """验证 方法 test_archived_audit_query_unifies_active_and_archive_tables 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 dict 获取 filters，供后续业务分支继续处理。
    filters = dict(
        user=_user(role="admin"),
        user_id=None,
        action="user.update",
        resource_type="",
        is_privileged=None,
        enterprise_id=None,
        start_date=datetime.fromisoformat("2026-07-01T00:00:00+08:00"),
        end_date=datetime.fromisoformat("2026-07-01T23:59:59.999999+08:00"),
    )
    # 调用 _audit_query 获取 query，供后续业务分支继续处理。
    query = _audit_query(
        _conditions(model=AuditLog, **filters),
        _conditions(model=AuditLogArchive, **filters),
    )

    # 调用 lower 获取 sql，供后续业务分支继续处理。
    sql = str(select(query).compile(compile_kwargs={"literal_binds": True})).lower()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "audit_logs" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "audit_logs_archive" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "union all" in sql
    for table in ("audit_logs", "audit_logs_archive"):
        assert f"{table}.created_at >= '2026-06-30 16:00:00'" in sql
        assert f"{table}.created_at <= '2026-07-01 15:59:59.999999'" in sql


# 业务意图：验证 方法 test_approver_resolution 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize("role", ["finance_admin", "enterprise_owner", "department_admin", "project_manager"])
def test_approver_resolution(role):
    user = _user(role=role, username="999")
    query = select(ApprovalRequest.id).where(decision_scope(user))
    sql = str(query.compile(dialect=mysql.dialect(), compile_kwargs={"literal_binds": True}))
    assert "enterprise_id = 3" in sql and "applicant_id != 7" in sql
    assert "step_order = approval_requests.current_step" in sql
    if role in ("finance_admin", "enterprise_owner"):
        assert "approver_value = '7'" in sql and "'999'" not in sql
    elif role == "department_admin":
        assert "department_id" in sql and "target_department" in sql and "admin_user_id" in sql
    else:
        assert "project_manager_id = 7" in sql and "employee_quota" not in sql


@pytest.mark.asyncio
async def test_final_approval_records_action_and_completes_request(monkeypatch) -> None:
    step = SimpleNamespace(step_order=1, approver_type="role", approver_value="enterprise_owner")
    request = SimpleNamespace(
        id=12,
        enterprise_id=3,
        applicant_id=8,
        biz_type="quota_change",
        biz_detail={},
        status="pending",
        current_step=1,
        completed_at=None,
        template=SimpleNamespace(steps=[step]),
    )
    db = SimpleNamespace(
        scalar=AsyncMock(side_effect=[request, _user(), 12, _user(user_id=8, role="finance_admin")]),
        add=lambda value: setattr(db, "record", value),
        commit=AsyncMock(),
        refresh=AsyncMock(),
    )
    execute = AsyncMock()
    monkeypatch.setattr("app.domains.platform.services.approval_service._execute_business_action", execute)
    result = await ApprovalService.act(
        db,
        request=request,
        approver=_user(),
        action="approved",
        comment="同意",
        operator_ip="127.0.0.1",
        operator_ua="pytest",
        expected_step=1,
        expected_version=1,
        decision_id="one-approval-001",
    )
    assert result.status == "approved" and result.completed_at is not None
    assert db.record.action == "approved" and db.record.comment == "同意"
    execute.assert_awaited_once_with(db, request, approver_id=7)
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_non_approver_cannot_act() -> None:
    request = SimpleNamespace(
        id=12,
        enterprise_id=3,
        biz_type="quota_change",
        biz_detail={},
        status="pending",
        current_step=1,
        template=SimpleNamespace(steps=[SimpleNamespace(step_order=1, approver_type="user", approver_value="99")]),
    )
    db = SimpleNamespace(scalar=AsyncMock(side_effect=[request, _user(), None]))
    with pytest.raises(ApprovalError, match="不是本步骤审批人"):
        await ApprovalService.act(
            db,
            request=request,
            approver=_user(),
            action="approved",
            comment=None,
            operator_ip=None,
            operator_ua=None,
            expected_step=1,
            expected_version=1,
            decision_id="unauthorized-001",
        )


@pytest.mark.asyncio
async def test_quota_approval_posts_idempotent_manual_quota_eq_credit(monkeypatch) -> None:
    """验证 方法 test_quota_approval_posts_idempotent_manual_quota_eq_credit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=5)
    # 调用 AsyncMock 获取 posted，供后续业务分支继续处理。
    posted = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        "app.domains.platform.services.approval_service.QuotaLedgerService.post_transaction",
        posted,
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        "app.domains.platform.services.approval_service.OperationReasonService.resolve_active_reason",
        AsyncMock(
            return_value=ResolvedOperationReason(
                id=10,
                enterprise_id=3,
                scene=OperationReasonScene.QUOTA_ADJUSTMENT_CREDIT,
                code="manual_correction",
                note="人工增发",
            )
        ),
    )
    # 调用 SimpleNamespace 获取 db，供后续业务分支继续处理。
    db = SimpleNamespace(
        scalar=AsyncMock(return_value=account),
    )
    # 调用 SimpleNamespace 获取 request，供后续业务分支继续处理。
    request = SimpleNamespace(
        id=12,
        enterprise_id=3,
        applicant_id=7,
        title="人工增发",
        biz_detail={
            "quota_account_id": 5,
            "amount_quota_eq": "125.5",
            "operation_reason_code": "manual_correction",
        },
    )

    # 调用 _execute_quota_change 完成当前阶段的外部交互或状态处理。
    await _execute_quota_change(db, request, approver_id=9)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert posted.await_args.kwargs["enterprise_id"] == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert posted.await_args.kwargs["target_quota_account_id"] == 5
    # 保证内部不变量成立，避免无效状态继续传播。
    assert posted.await_args.kwargs["quota_eq_amount"] == Decimal("125.5")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert posted.await_args.kwargs["idempotency_key"] == "approval:quota-change:12"
    # 终审身份必须随业务流水写入，不能只保留申请人。
    assert posted.await_args.kwargs["approved_by_user_id"] == 9


# 业务意图：验证 方法 test_cost_version_approval_activates_draft_only 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_cost_version_approval_activates_draft_only(monkeypatch) -> None:
    draft = SimpleNamespace(status="draft", version=2)
    db = SimpleNamespace(scalar=AsyncMock(side_effect=[draft, None]))
    request = SimpleNamespace(
        enterprise_id=3, biz_detail={"provider_account_id": 8, "cost_version_id": 9, "cost_revision": 2}
    )
    publish = AsyncMock()
    monkeypatch.setattr("app.domains.platform.services.approval_service.publish_cost_version_draft", publish)
    await _execute_cost_version_publish(db, request, approver_id=9)
    publish.assert_awaited_once_with(
        db, version=draft, account_id=8, approved_by_user_id=9, supersede_active=False, expected_version=2
    )
    with pytest.raises(ApprovalError, match="草稿"):
        await _execute_cost_version_publish(db, request, approver_id=9)
    assert publish.await_count == 1


@pytest.mark.asyncio
async def test_unknown_approval_business_type_never_succeeds_silently() -> None:
    """验证 方法 test_unknown_approval_business_type_never_succeeds_silently 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApprovalError, match="不支持"):
        # 调用 _execute_business_action 完成当前阶段的外部交互或状态处理。
        await _execute_business_action(
            SimpleNamespace(),
            SimpleNamespace(biz_type="unknown", biz_detail={}),
            approver_id=9,
        )
