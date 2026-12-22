"""用户管理接口的角色、企业和部门权限边界回归。"""

# 模块说明：实现 test_user_management_permissions 的职责、边界和可观察行为。

# 装配 AsyncMock 依赖，使 test_user_management_permissions 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_user_management_permissions 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import users as api

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.schemas.user，避免在本模块复制其规则
from app.domains.platform.schemas.user import UserRateLimitBatchUpdateRequest, UserUpdateRequest

# 复用真实实现 test.unit.test_be08_platform_users，避免在本模块复制其规则
from test.unit.test_be08_platform_users import mock_update_locks, payload, target

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session


# 准备 MANAGEABLE_ROLES，作为当前流程的中间状态或输出数据。
MANAGEABLE_ROLES = {
    "admin": {
        "admin",
        "enterprise_owner",
        "department_admin",
        "project_manager",
        "finance_admin",
        "operations_admin",
        "employee",
    },
    "enterprise_owner": {"department_admin", "project_manager", "finance_admin", "operations_admin", "employee"},
    "department_admin": {"employee"},
    "project_manager": set(),
    "finance_admin": set(),
    "operations_admin": set(),
    "employee": set(),
}

# Assigning a different role follows creation authority; editing an existing role does not.
ASSIGNABLE_ROLES = {
    "admin": {"enterprise_owner"},
    "enterprise_owner": {"department_admin", "project_manager", "finance_admin", "operations_admin", "employee"},
    "department_admin": {"employee"},
}


# 业务意图：Reject unassignable roles before either user updates or audit writes occur.
@pytest.mark.asyncio
@pytest.mark.parametrize("actor_role", ["admin", "enterprise_owner", "department_admin"])
@pytest.mark.parametrize("new_role", [*MANAGEABLE_ROLES, "unknown_role", ""])
async def test_user_role_change_obeys_assignment_matrix(
    monkeypatch: pytest.MonkeyPatch, actor_role: str, new_role: str
) -> None:
    """Reject unassignable roles before either user updates or audit writes occur."""
    # 调用 User 获取 current，供后续业务分支继续处理。
    current = User(id=9, role=actor_role, enterprise_id=7, department_id=3)
    # 调用 target 获取 row，供后续业务分支继续处理。
    row = target(role="employee")
    # 准备 (update, audit)，作为当前流程的中间状态或输出数据。
    update, audit = AsyncMock(), AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "update_user", update)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", audit)
    # 调用 Session 获取 db，供后续业务分支继续处理。
    # 授权矩阵提供新鲜锁定快照；真实事务回归单独验证并发行为。
    mock_update_locks(monkeypatch, current, row)
    # 为 user_role_change_obeys_assignment_matrix 准备 db 场景数据
    db = Session((Result((row,)), Result((row,))))

    # 调用 update_user 获取 response，供后续业务分支继续处理。
    response = await api.update_user(row.id, UserUpdateRequest(role=new_role), current_user=current, db=db)

    # Keeping a role differs from assigning one; expected authority must not reuse the production matrix.
    allowed = new_role == row.role or new_role in ASSIGNABLE_ROLES[actor_role]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == (200 if allowed else 403)
    # 根据 allowed 选择对应业务分支。
    if allowed:
        # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
        update.assert_awaited_once_with(db, row.id, role=new_role)
        # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
        audit.assert_awaited_once()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        update.assert_not_awaited()
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        audit.assert_not_awaited()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert db.commits == 0


# 业务意图：Editing an existing user's profile does not require assigning its role anew.
@pytest.mark.asyncio
@pytest.mark.parametrize("target_role", MANAGEABLE_ROLES)
async def test_admin_can_save_existing_role_with_profile_edits(
    monkeypatch: pytest.MonkeyPatch, target_role: str
) -> None:
    """Editing an existing user's profile does not require assigning its role anew."""
    # 调用 User 获取 current，供后续业务分支继续处理。
    current = User(id=9, role="admin", enterprise_id=None)
    # 调用 target 获取 row，供后续业务分支继续处理。
    row = target(role=target_role)
    # 调用 AsyncMock 获取 update，供后续业务分支继续处理。
    update = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "update_user", update)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", AsyncMock())
    # 调用 Session 获取 db，供后续业务分支继续处理。
    # 授权矩阵提供新鲜锁定快照；真实事务回归单独验证并发行为。
    mock_update_locks(monkeypatch, current, row)
    # 为 admin_can_save_existing_role_with_profile_edits 准备 db 场景数据
    db = Session((Result((row,)), Result((row,))))

    # 调用 update_user 获取 response，供后续业务分支继续处理。
    response = await api.update_user(
        row.id, UserUpdateRequest(role=target_role, position="QA"), current_user=current, db=db
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    update.assert_awaited_once_with(db, row.id, role=target_role, position="QA")


# 业务意图：同企业同部门的用户详情仍按七种角色的管理矩阵放行或拒绝。
@pytest.mark.asyncio
@pytest.mark.parametrize("current_role", MANAGEABLE_ROLES)
@pytest.mark.parametrize("target_role", MANAGEABLE_ROLES)
async def test_user_detail_role_matrix(current_role: str, target_role: str) -> None:
    """同企业同部门的用户详情仍按七种角色的管理矩阵放行或拒绝。"""
    # 调用 User 获取 current，供后续业务分支继续处理。
    current = User(id=9, role=current_role, enterprise_id=7, department_id=3)
    # 调用 target 获取 row，供后续业务分支继续处理。
    row = target(role=target_role)

    # 调用 get_user 获取 response，供后续业务分支继续处理。
    response = await api.get_user(row.id, current_user=current, db=Session((Result((row,)),)))

    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = 200 if target_role in MANAGEABLE_ROLES[current_role] else 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["code"] == expected


# 业务意图：管理员可以编辑和删除同企业、跨企业及无企业的各类其他用户。
@pytest.mark.asyncio
@pytest.mark.parametrize("target_role", MANAGEABLE_ROLES)
@pytest.mark.parametrize("enterprise_id", [7, 8, None])
async def test_admin_can_update_and_delete_every_target_role(
    monkeypatch: pytest.MonkeyPatch, target_role: str, enterprise_id: int | None
) -> None:
    """管理员可以编辑和删除同企业、跨企业及无企业的各类其他用户。"""
    # 调用 User 获取 current，供后续业务分支继续处理。
    current = User(id=9, role="admin", enterprise_id=7)
    # 调用 target 获取 row，供后续业务分支继续处理。
    row = target(role=target_role)
    # 准备 row.enterprise_id，作为当前流程的中间状态或输出数据。
    row.enterprise_id = enterprise_id
    # 调用 AsyncMock 获取 update，供后续业务分支继续处理。
    update = AsyncMock()
    # 调用 AsyncMock 获取 delete，供后续业务分支继续处理。
    delete = AsyncMock()
    # 调用 AsyncMock 获取 audit，供后续业务分支继续处理。
    audit = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "update_user", update)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "delete_user", delete)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", audit)
    # 调用 Session 获取 db，供后续业务分支继续处理。
    # 授权矩阵提供新鲜锁定快照；真实事务回归单独验证并发行为。
    mock_update_locks(monkeypatch, current, row)
    # 为 admin_can_update_and_delete_every_target_role 准备 db 场景数据
    db = Session((Result((row,)), Result((row,)), Result((row,))))

    # 调用 update_user 获取 updated，供后续业务分支继续处理。
    updated = await api.update_user(row.id, UserUpdateRequest(position="Engineer"), current_user=current, db=db)
    # 调用 delete_user 获取 deleted，供后续业务分支继续处理。
    deleted = await api.delete_user(row.id, current_user=current, db=db)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.status_code == deleted.status_code == 200
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    update.assert_awaited_once_with(db, row.id, position="Engineer")
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    delete.assert_awaited_once_with(db, row.id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [call.kwargs["action"] for call in audit.await_args_list] == ["user.update", "user.delete"]


# 业务意图：企业主和部门管理员不能利用相同部门 ID 或缺失归属越权修改。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("role", "current_enterprise", "target_enterprise", "current_department", "target_department", "allowed"),
    [
        ("enterprise_owner", 7, 7, None, 4, True),
        ("enterprise_owner", 7, 8, 3, 3, False),
        ("enterprise_owner", 7, None, 3, 3, False),
        ("enterprise_owner", None, 7, 3, 3, False),
        ("enterprise_owner", None, None, 3, 3, False),
        ("department_admin", 7, 7, 3, 3, True),
        ("department_admin", 7, 8, 3, 3, False),
        ("department_admin", 7, None, 3, 3, False),
        ("department_admin", None, 7, 3, 3, False),
        ("department_admin", None, None, 3, 3, False),
        ("department_admin", 7, 7, 3, 4, False),
        ("department_admin", 7, 7, 3, None, False),
        ("department_admin", 7, 7, None, 3, False),
        ("department_admin", 7, 7, None, None, False),
    ],
)
async def test_user_update_respects_enterprise_and_department_scope(
    monkeypatch: pytest.MonkeyPatch,
    role: str,
    current_enterprise: int | None,
    target_enterprise: int | None,
    current_department: int | None,
    target_department: int | None,
    allowed: bool,
) -> None:
    """企业主和部门管理员不能利用相同部门 ID 或缺失归属越权修改。"""
    # 调用 User 获取 current，供后续业务分支继续处理。
    current = User(id=9, role=role, enterprise_id=current_enterprise, department_id=current_department)
    # 调用 target 获取 row，供后续业务分支继续处理。
    row = target()
    # 准备 row.enterprise_id，作为当前流程的中间状态或输出数据。
    row.enterprise_id = target_enterprise
    # 准备 row.department_id，作为当前流程的中间状态或输出数据。
    row.department_id = target_department
    # 调用 AsyncMock 获取 update，供后续业务分支继续处理。
    update = AsyncMock()
    # 调用 AsyncMock 获取 audit，供后续业务分支继续处理。
    audit = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "update_user", update)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", audit)
    # 调用 Session 获取 db，供后续业务分支继续处理。
    # 授权矩阵提供新鲜锁定快照；真实事务回归单独验证并发行为。
    mock_update_locks(monkeypatch, current, row)
    # 为 user_update_respects_enterprise_and_department_scope 准备 db 场景数据
    db = Session((Result((row,)), Result((row,))))

    # 调用 update_user 获取 response，供后续业务分支继续处理。
    response = await api.update_user(row.id, UserUpdateRequest(position="Engineer"), current_user=current, db=db)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == (200 if allowed else 403)
    # 根据 allowed 选择对应业务分支。
    if allowed:
        # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
        update.assert_awaited_once_with(db, row.id, position="Engineer")
        # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
        audit.assert_awaited_once()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        update.assert_not_awaited()
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        audit.assert_not_awaited()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert db.commits == 0


# 业务意图：管理员管理所有用户的权限不能绕过禁止自删约束。
@pytest.mark.asyncio
async def test_admin_cannot_delete_self(monkeypatch: pytest.MonkeyPatch) -> None:
    """管理员管理所有用户的权限不能绕过禁止自删约束。"""
    # 调用 User 获取 current，供后续业务分支继续处理。
    current = User(id=9, role="admin", enterprise_id=None)
    # 调用 AsyncMock 获取 delete，供后续业务分支继续处理。
    delete = AsyncMock()
    # 调用 AsyncMock 获取 audit，供后续业务分支继续处理。
    audit = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "delete_user", delete)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", audit)
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session((Result((current,)),))

    # 调用 delete_user 获取 response，供后续业务分支继续处理。
    response = await api.delete_user(current.id, current_user=current, db=db)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    delete.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    audit.assert_not_awaited()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert db.commits == 0


# 业务意图：批量限流设置只要混入跨企业用户就整批拒绝，避免部分越权写入。
@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["enterprise_owner", "department_admin"])
async def test_batch_limits_reject_out_of_scope_target_before_writes(
    monkeypatch: pytest.MonkeyPatch, role: str
) -> None:
    """批量限流设置只要混入跨企业用户就整批拒绝，避免部分越权写入。"""
    # 调用 User 获取 current，供后续业务分支继续处理。
    current = User(id=9, role=role, enterprise_id=7, department_id=3)
    # 准备 (own, foreign)，作为当前流程的中间状态或输出数据。
    own, foreign = target(10), target(11)
    # 准备 foreign.enterprise_id，作为当前流程的中间状态或输出数据。
    foreign.enterprise_id = 8
    # 调用 AsyncMock 获取 update，供后续业务分支继续处理。
    update = AsyncMock()
    # 调用 AsyncMock 获取 audit，供后续业务分支继续处理。
    audit = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "update_user_limits_batch", update)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", audit)
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session((Result((own, foreign)),))

    # 调用 batch_update_user_limits 获取 response，供后续业务分支继续处理。
    response = await api.batch_update_user_limits(
        UserRateLimitBatchUpdateRequest(user_ids=[10, 11], max_concurrency=2), current_user=current, db=db
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    update.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    audit.assert_not_awaited()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert db.commits == 0
