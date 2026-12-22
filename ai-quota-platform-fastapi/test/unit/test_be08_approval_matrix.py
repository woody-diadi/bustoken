"""覆盖测试模块 test be08 approval matrix 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_approval_matrix 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 SimpleNamespace 依赖，使 test_be08_approval_matrix 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_approval_matrix 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_approval_matrix 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import approvals
from app.domains.platform.models.approval_template import ApprovalTemplate, ApprovalTemplateStep
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.schemas.approval，避免在本模块复制其规则
from app.domains.platform.schemas.approval import (
    ApprovalAction,
    ApprovalRequestCreate,
    TemplateCreate,
    TemplateToggleActive,
    TemplateUpdate,
)

# 复用真实实现 app.domains.platform.services.approval_service，避免在本模块复制其规则
from app.domains.platform.services.approval_service import ApprovalError, ApprovalService

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, request


# 业务意图：为测试场景构造 方法 _user 所需的输入、状态或替身。
def _user(role="enterprise_owner", *, enterprise_id=7, user_id=9):
    """为测试场景构造 方法 _user 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        id=user_id,
        username="owner",
        role=role,
        custom_role_id=None,
        department_id=11,
        enterprise_id=enterprise_id,
        is_admin=lambda: role == "admin",
        is_enterprise_owner=lambda: role == "enterprise_owner",
        is_department_admin=lambda: role == "department_admin",
    )


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, scalars=(), rows=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.scalar_values，供后续业务分支继续处理。
        self.scalar_values = list(scalars)
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 调用 AsyncMock 获取 self.commit，供后续业务分支继续处理。
        self.commit = AsyncMock()
        # 调用 AsyncMock 获取 self.refresh，供后续业务分支继续处理。
        self.refresh = AsyncMock()
        self.rollback = AsyncMock()

    async def scalars(self, statement):
        return (await self.execute(statement)).scalars()

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalar_values.pop(0) if self.scalar_values else None

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 准备 values，作为当前流程的中间状态或输出数据。
        values = self.rows.pop(0) if self.rows else []
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Result(values)

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)


# 业务意图：为测试场景构造 方法 _template_body 所需的输入、状态或替身。
def _template_body(**overrides):
    """为测试场景构造 方法 _template_body 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "name": "Quota approval",
        "code": "quota-change",
        "biz_type": "quota_change",
        "steps": [
            {
                "step_order": 1,
                "approver_type": "role",
                "approver_value": "enterprise_owner",
            }
        ],
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(overrides)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return TemplateCreate.model_validate(values)


# 业务意图：验证 方法 test_template_creation_scope_validation_and_lifecycle 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_template_creation_scope_validation_and_lifecycle() -> None:
    """验证 方法 test_template_creation_scope_validation_and_lifecycle 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApprovalError, match="编码已存在"):
        # 调用 create_template 完成当前阶段的外部交互或状态处理。
        await ApprovalService.create_template(_Session(scalars=[1]), owner=_user(), body=_template_body())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApprovalError, match="只能创建企业级"):
        # 调用 create_template 完成当前阶段的外部交互或状态处理。
        await ApprovalService.create_template(_Session(), owner=_user(), body=_template_body(scope_type="system"))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApprovalError, match="当前企业"):
        # 调用 create_template 完成当前阶段的外部交互或状态处理。
        await ApprovalService.create_template(
            _Session(),
            owner=_user(),
            body=_template_body(scope_type="enterprise", enterprise_id=8),
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApprovalError, match="不能绑定企业"):
        # 调用 create_template 完成当前阶段的外部交互或状态处理。
        await ApprovalService.create_template(
            _Session(),
            owner=_user("admin"),
            body=_template_body(scope_type="system", enterprise_id=7),
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApprovalError, match="必须绑定企业"):
        # 调用 create_template 完成当前阶段的外部交互或状态处理。
        await ApprovalService.create_template(
            _Session(),
            owner=_user("admin"),
            body=_template_body(scope_type="enterprise", enterprise_id=None),
        )

    # 调用 _Session 获取 db，供后续业务分支继续处理。
    db = _Session()
    # 调用 create_template 获取 item，供后续业务分支继续处理。
    item = await ApprovalService.create_template(db, owner=_user("admin"), body=_template_body(scope_type="system"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item.scope_type == "system"
    # 调用 update_template 完成当前阶段的外部交互或状态处理。
    await ApprovalService.update_template(db, item, {"description": "updated"})
    # 调用 delete_template 完成当前阶段的外部交互或状态处理。
    await ApprovalService.delete_template(db, item)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item.description == "updated"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item.is_active is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item.deleted_at is not None


# 业务意图：验证 方法 test_request_creation_cancel_and_pending_visibility 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_request_creation_cancel_and_pending_visibility() -> None:
    body = ApprovalRequestCreate(
        template_code="quota-change",
        title="Raise quota",
        biz_type="quota_change",
        biz_detail={"quota_account_id": 4, "amount_quota_eq": "10"},
    )
    with pytest.raises(ApprovalError, match="必须绑定企业"):
        await ApprovalService.create_request(_Session(), applicant=_user(enterprise_id=None), body=body)
    applicant = User(id=9, role="finance_admin", enterprise_id=7, is_active=True)
    with pytest.raises(ApprovalError, match="不存在或未启用"):
        await ApprovalService.create_request(_Session(scalars=[applicant, None]), applicant=applicant, body=body)
    template = ApprovalTemplate(
        id=3,
        enterprise_id=7,
        steps=[
            ApprovalTemplateStep(
                step_order=1, approver_type="role", approver_value="enterprise_owner", is_parallel=False
            )
        ],
    )
    db = _Session(scalars=[applicant, template, 4])
    created = await ApprovalService.create_request(db, applicant=applicant, body=body)
    assert created.enterprise_id == 7 and created.status == "pending"
    created.id = 1
    db.scalar_values.extend([created, created, created])
    with pytest.raises(ApprovalError, match="自己的申请"):
        await ApprovalService.cancel(db, request=created, user=_user(user_id=10))
    cancelled = await ApprovalService.cancel(db, request=created, user=_user("admin"))
    assert cancelled.status == "cancelled"
    with pytest.raises(ApprovalError, match="已结束"):
        await ApprovalService.cancel(db, request=cancelled, user=_user("admin"))
    visible = SimpleNamespace(
        id=1,
        current_step=1,
        title="Raise quota",
        biz_type="quota_change",
        applicant_id=4,
        biz_detail={"_workflow": {"version": 2}},
        to_dict=lambda: {"id": 1, "records": []},
    )
    result = await ApprovalService.pending_tasks(
        _Session(scalars=[11], rows=[[visible]]), user=_user(), page=2, per_page=10, keyword="quota"
    )
    assert result["total"] == 11 and result["data"][0]["id"] == 1
    assert result["data"][0]["version"] == 2 and "_workflow" not in result["data"][0]["biz_detail"]


@pytest.mark.asyncio
async def test_approval_actions_reject_advance_and_terminal_guards() -> None:
    first = SimpleNamespace(step_order=1, approver_type="role", approver_value="enterprise_owner")
    second = SimpleNamespace(step_order=2, approver_type="user", approver_value="9")
    workflow = SimpleNamespace(
        id=1,
        enterprise_id=7,
        applicant_id=4,
        biz_type="quota_change",
        biz_detail={},
        status="pending",
        current_step=1,
        completed_at=None,
        template=SimpleNamespace(steps=[first, second]),
    )
    db = _Session(scalars=[workflow, _user(), 1, workflow, _user(), 1, workflow])

    async def act(action, n):
        return await ApprovalService.act(
            db,
            request=workflow,
            approver=_user(),
            action=action,
            comment="no",
            operator_ip="127.0.0.1",
            operator_ua="pytest",
            decision_id=f"decision-{n:04d}",
            expected_step=n,
            expected_version=n,
        )

    advanced = await act("approved", 1)
    assert advanced.current_step == 2
    rejected = await act("rejected", 2)
    assert rejected.status == "rejected"
    assert db.added[-1].comment == "no"
    with pytest.raises(ApprovalError, match="已变更"):
        await act("approved", 3)


@pytest.mark.asyncio
async def test_approval_api_template_request_and_task_matrix(monkeypatch) -> None:
    """验证 方法 test_approval_api_template_request_and_task_matrix 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _user 获取 current，供后续业务分支继续处理。
    current = _user()
    # 调用 SimpleNamespace 获取 item，供后续业务分支继续处理。
    item = SimpleNamespace(
        id=3,
        is_active=True,
        code="quota-change",
        applicant_id=9,
        biz_type="quota_change",
        enterprise_id=7,
        biz_detail={"_workflow": {"decisions": {"decision-001": {"result": {"status": "approved"}}}}},
        to_dict=lambda: {"id": 3, "records": []},
    )
    # 调用 SimpleNamespace 获取 service，供后续业务分支继续处理。
    service = SimpleNamespace(
        create_template=AsyncMock(return_value=item),
        update_template=AsyncMock(),
        delete_template=AsyncMock(),
        create_request=AsyncMock(return_value=item),
        act=AsyncMock(return_value=item),
        cancel=AsyncMock(return_value=item),
        pending_tasks=AsyncMock(return_value={"data": [], "total": 0}),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(approvals, "ApprovalService", service)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await approvals.list_templates("quota_change", "quota", current, _Session(rows=[[item]]))
    ).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.get_template(3, current, _Session(scalars=[item]))).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.get_template(4, current, _Session())).status_code == 404
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.create_template(_template_body(), current, _Session())).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await approvals.update_template(3, TemplateUpdate(description="new"), current, _Session(scalars=[item]))
    ).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await approvals.toggle_template(3, TemplateToggleActive(is_active=False), current, _Session(scalars=[item]))
    ).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.delete_template(3, current, _Session(scalars=[item]))).status_code == 200

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await approvals.list_requests("pending", "quota_change", "quota", current, _Session(rows=[[item]]))
    ).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.get_request(3, current, _Session(scalars=[item]))).status_code == 200
    # 调用 model_validate 获取 request_body，供后续业务分支继续处理。
    request_body = ApprovalRequestCreate.model_validate(
        {
            "template_code": "quota-change",
            "title": "Raise quota",
            "biz_type": "quota_change",
        }
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.create_request(request_body, current, _Session())).status_code == 200
    # 调用 ApprovalAction 获取 action，供后续业务分支继续处理。
    action = ApprovalAction(comment="ok", expected_step=1, expected_version=1, decision_id="decision-001")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.approve_request(3, action, request(), current, _Session(scalars=[item]))).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.reject_request(3, action, request(), current, _Session(scalars=[item]))).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.cancel_request(3, current, _Session(scalars=[item]))).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.pending_tasks(1, 20, "", current, _Session())).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.my_tasks(1, 20, "", "", current, _Session(rows=[[item]]))).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await approvals.workflow_status(current, _Session(rows=[[item]]))).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await approvals.toggle_workflow(
            "quota-change", TemplateToggleActive(is_active=False), current, _Session(scalars=[item])
        )
    ).status_code == 200
    # 调用 toggle_workflow 获取 missing，供后续业务分支继续处理。
    missing = await approvals.toggle_workflow("missing", TemplateToggleActive(is_active=False), current, _Session())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing.status_code == 404
