"""Department and execution-role permissions for the QUOTA-EQ governance API."""

# 模块说明：实现 test_department_role_permissions 的职责、边界和可观察行为。

# 装配 UTC, datetime, timedelta 依赖，使 test_department_role_permissions 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_department_role_permissions 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_department_role_permissions 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_department_role_permissions 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_department_role_permissions 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 装配 Request 依赖，使 test_department_role_permissions 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.domains.governance.api，避免在本模块复制其规则
from app.domains.governance.api import (
    _can_read_access_key_records,
    _department_access_key_condition,
    _department_quota_account_condition,
    _project_quota_account_condition,
    _project_visibility_condition,
    _subject_quota_account_condition,
    allocate_quota_transaction,
    create_project_department_allocation,
    end_project,
)

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError, GovernancePrincipal

# 复用真实实现 app.domains.governance.fakes，避免在本模块复制其规则
from app.domains.governance.fakes import FakeGovernanceRepository

# 复用真实实现 app.domains.governance.key_lifecycle，避免在本模块复制其规则
from app.domains.governance.key_lifecycle import AccessKeyLifecycleService, GovernanceKeyring

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    Department,
    Project,
    ProjectDepartmentAllocation,
    QuotaAccount,
    QuotaBalanceProjection,
)

# 复用真实实现 app.domains.governance.schemas，避免在本模块复制其规则
from app.domains.governance.schemas import ProjectDepartmentAllocationRequest, QuotaAllocationRequest


# 业务意图：为测试场景构造 方法 _request 所需的输入、状态或替身。
def _request() -> Request:
    """为测试场景构造 方法 _request 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Request({"type": "http", "method": "POST", "path": "/", "headers": []})


# 业务意图：为测试场景构造 方法 _db 所需的输入、状态或替身。
def _db() -> SimpleNamespace:
    """为测试场景构造 方法 _db 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(rollback=AsyncMock())


# 业务意图：验证 方法 test_key_records_are_visible_only_to_authorized_subject_roles 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize("role", ["admin", "enterprise_owner", "department_admin", "employee"])
def test_key_records_are_visible_only_to_authorized_subject_roles(role: str) -> None:
    """验证 方法 test_key_records_are_visible_only_to_authorized_subject_roles 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _can_read_access_key_records(SimpleNamespace(role=role)) is True


# 业务意图：验证 方法 test_key_records_are_hidden_from_non_key_roles 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize("role", ["finance_admin", "project_manager", "operations_admin"])
def test_key_records_are_hidden_from_non_key_roles(role: str) -> None:
    """验证 方法 test_key_records_are_hidden_from_non_key_roles 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _can_read_access_key_records(SimpleNamespace(role=role)) is False


# 业务意图：验证 方法 test_department_quota_scope_is_bound_to_department_allocations_and_keys 覆盖的业务场景、约束条件和异常边界。
def test_department_quota_scope_is_bound_to_department_allocations_and_keys() -> None:
    """验证 方法 test_department_quota_scope_is_bound_to_department_allocations_and_keys 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(QuotaAccount.id).where(_department_quota_account_condition(enterprise_id=17, department_id=23))
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement.compile(compile_kwargs={"literal_binds": True}))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_accounts.department_id = 23" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "project_department_allocations.department_id = 23" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "access_keys.enterprise_id = 17" in sql


# 业务意图：验证 方法 test_department_key_scope_includes_direct_and_project_allocation_keys 覆盖的业务场景、约束条件和异常边界。
def test_department_key_scope_includes_direct_and_project_allocation_keys() -> None:
    """验证 方法 test_department_key_scope_includes_direct_and_project_allocation_keys 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(AccessKey.id).where(_department_access_key_condition(enterprise_id=17, department_id=23))
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement.compile(compile_kwargs={"literal_binds": True}))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "access_keys.department_id = 23" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "project_department_allocations.department_id = 23" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "project_department_allocations.enterprise_id = 17" in sql


# 业务意图：验证 方法 test_project_filter_includes_project_department_and_project_key_accounts 覆盖的业务场景、约束条件和异常边界。
def test_project_filter_includes_project_department_and_project_key_accounts() -> None:
    """验证 方法 test_project_filter_includes_project_department_and_project_key_accounts 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(QuotaAccount.id).where(_project_quota_account_condition(enterprise_id=17, project_id=31))
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement.compile(compile_kwargs={"literal_binds": True}))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_accounts.project_id = 31" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "project_department_allocations.project_id = 31" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "access_keys.project_id = 31" in sql


# 业务意图：验证 方法 test_project_manager_quota_scope_is_limited_to_owned_pool_and_managed_projects 覆盖的业务场景、约束条件和异常边界。
def test_project_manager_quota_scope_is_limited_to_owned_pool_and_managed_projects() -> None:
    """验证 方法 test_project_manager_quota_scope_is_limited_to_owned_pool_and_managed_projects 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 current_user，供后续业务分支继续处理。
    current_user = SimpleNamespace(role="project_manager", enterprise_id=17, id=7)
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(QuotaAccount.id).where(_subject_quota_account_condition(current_user, enterprise_id=17))
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement.compile(compile_kwargs={"literal_binds": True}))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_accounts.user_id = 7" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "projects.project_manager_id = 7" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_accounts.scope_type = 'project_department'" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_accounts.scope_type = 'access_key'" in sql


# 业务意图：验证 方法 test_employee_quota_scope_contains_only_owned_access_key_accounts 覆盖的业务场景、约束条件和异常边界。
def test_employee_quota_scope_contains_only_owned_access_key_accounts() -> None:
    """验证 方法 test_employee_quota_scope_contains_only_owned_access_key_accounts 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 current_user，供后续业务分支继续处理。
    current_user = SimpleNamespace(role="employee", enterprise_id=17, id=41)
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(QuotaAccount.id).where(_subject_quota_account_condition(current_user, enterprise_id=17))
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement.compile(compile_kwargs={"literal_binds": True}))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_accounts.scope_type = 'access_key'" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "access_keys.owner_user_id = 41" in sql


# 业务意图：验证 方法 test_operations_admin_quota_scope_is_empty 覆盖的业务场景、约束条件和异常边界。
def test_operations_admin_quota_scope_is_empty() -> None:
    """验证 方法 test_operations_admin_quota_scope_is_empty 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 current_user，供后续业务分支继续处理。
    current_user = SimpleNamespace(role="operations_admin", enterprise_id=17, id=9)
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(QuotaAccount.id).where(_subject_quota_account_condition(current_user, enterprise_id=17))
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement.compile(compile_kwargs={"literal_binds": True}))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_accounts.id = -1" in sql


# 业务意图：验证 方法 test_department_project_visibility_uses_own_allocations 覆盖的业务场景、约束条件和异常边界。
def test_department_project_visibility_uses_own_allocations() -> None:
    """验证 方法 test_department_project_visibility_uses_own_allocations 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 current_user，供后续业务分支继续处理。
    current_user = SimpleNamespace(role="department_admin", enterprise_id=17, department_id=23)
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(Project.id).where(_project_visibility_condition(current_user, enterprise_id=17))
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement.compile(compile_kwargs={"literal_binds": True}))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "project_department_allocations.department_id = 23" in sql


# 业务意图：验证 方法 test_department_cannot_allocate_enterprise_quota_before_database_access 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_department_cannot_allocate_enterprise_quota(monkeypatch) -> None:
    from app.domains.governance.repository import SqlAlchemyGovernanceRepository

    db = _db()
    manager = SimpleNamespace(is_active=True, role="department_admin", department_id=23)
    monkeypatch.setattr(SqlAlchemyGovernanceRepository, "user", AsyncMock(return_value=manager))
    accounts = [SimpleNamespace(id=1, scope_type="enterprise"), SimpleNamespace(id=2, scope_type="department")]
    monkeypatch.setattr(SqlAlchemyGovernanceRepository, "accounts", AsyncMock(return_value=accounts))
    response = await allocate_quota_transaction(
        request=_request(),
        body=QuotaAllocationRequest.model_validate(
            {
                "enterprise_id": 17,
                "source_quota_account_id": 1,
                "target_quota_account_id": 2,
                "amount_quota_eq": "1",
                "operation_reason_code": "budget_distribution",
            }
        ),
        db=db,
        current_user=SimpleNamespace(role="department_admin", enterprise_id=17, department_id=23, id=7),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    db.rollback.assert_awaited_once()


# 业务意图：验证 方法 test_department_cannot_end_project_before_database_access 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_department_cannot_end_project_before_database_access() -> None:
    """验证 方法 test_department_cannot_end_project_before_database_access 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _db 获取 db，供后续业务分支继续处理。
    db = _db()
    # 调用 end_project 获取 response，供后续业务分支继续处理。
    response = await end_project(
        project_id=42,
        request=_request(),
        enterprise_id=None,
        db=db,
        current_user=SimpleNamespace(role="department_admin", enterprise_id=17, department_id=23, id=7),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    db.rollback.assert_awaited_once()


# 业务意图：验证 方法 test_project_manager_cannot_create_project_department_allocation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_project_manager_cannot_allocate_another_managers_project(monkeypatch) -> None:
    from app.domains.governance.api import OperationReasonService, SqlAlchemyGovernanceRepository

    db = _db()
    monkeypatch.setattr(
        OperationReasonService, "resolve_active_reason", AsyncMock(return_value=SimpleNamespace(note=None))
    )
    project = AsyncMock(return_value=SimpleNamespace(project_manager_id=8, lifecycle="active"))
    monkeypatch.setattr(SqlAlchemyGovernanceRepository, "project", project)
    response = await create_project_department_allocation(
        project_id=42,
        request=Request(
            {"type": "http", "method": "POST", "path": "/", "headers": [(b"idempotency-key", b"wrong-project")]}
        ),
        body=ProjectDepartmentAllocationRequest.model_validate(
            {
                "enterprise_id": 17,
                "department_id": 23,
                "project_quota_account_id": 1,
                "amount_quota_eq": "1",
                "operation_reason_code": "department_initial_funding",
            }
        ),
        db=db,
        current_user=SimpleNamespace(role="project_manager", enterprise_id=17, department_id=23, id=7),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    project.assert_awaited_once_with(17, 42, lock=True)
    db.rollback.assert_awaited_once()


# 业务意图：验证 方法 test_finance_admin_cannot_issue_employee_key 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_finance_admin_cannot_issue_employee_key() -> None:
    """验证 方法 test_finance_admin_cannot_issue_employee_key 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 QuotaAccount 获取 source，供后续业务分支继续处理。
    source = QuotaAccount(
        id=2,
        enterprise_id=17,
        code="department-23",
        name="department 23",
        scope_type="department",
        subject_key="department:23",
        department_id=23,
        warning_threshold_ratio=Decimal("0.8"),
        status="active",
        version=1,
    )
    # 调用 QuotaBalanceProjection 获取 projection，供后续业务分支继续处理。
    projection = QuotaBalanceProjection(
        id=2,
        enterprise_id=17,
        quota_account_id=2,
        credited_quota_eq=Decimal("10"),
        debited_quota_eq=Decimal("0"),
        reserved_quota_eq=Decimal("0"),
        available_quota_eq=Decimal("10"),
        overdrawn=False,
        version=1,
    )
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(source, projection)
    # 调用 AccessKeyLifecycleService 获取 service，供后续业务分支继续处理。
    service = AccessKeyLifecycleService(
        repository,
        keyring=GovernanceKeyring({"test": b"x" * 32}, active_key_id="test"),
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 issue 完成当前阶段的外部交互或状态处理。
        await service.issue(
            principal=GovernancePrincipal(17, 9, "finance_admin"),
            owner_user_id=41,
            name="forbidden",
            scope_type="department",
            department_id=23,
            project_id=None,
            project_department_allocation_id=None,
            source_quota_account_id=2,
            allocated_quota_eq="1",
            allowed_client_types=["openai_chat"],
            request_policy=None,
            claim_expires_at=datetime.now(UTC) + timedelta(hours=1),
            expires_at=None,
            idempotency_key="finance-key",
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "capability_forbidden"


# 业务意图：验证 方法 test_department_project_key_must_use_own_allocation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_department_project_key_must_use_own_allocation() -> None:
    """验证 方法 test_department_project_key_must_use_own_allocation 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 Project 获取 project，供后续业务分支继续处理。
    project = Project(
        id=31,
        enterprise_id=17,
        code="project-31",
        name="Project 31",
        project_manager_id=8,
        lifecycle="active",
        version=1,
    )
    # 调用 Department 获取 department，供后续业务分支继续处理。
    department = Department(
        id=99,
        enterprise_id=17,
        code="department-99",
        name="Department 99",
        status="active",
        version=1,
    )
    # 调用 ProjectDepartmentAllocation 获取 allocation，供后续业务分支继续处理。
    allocation = ProjectDepartmentAllocation(
        id=51,
        enterprise_id=17,
        project_id=31,
        department_id=99,
        allocation_version=1,
        status="active",
        valid_from=datetime.now(UTC),
        version=1,
    )
    # 调用 QuotaAccount 获取 source，供后续业务分支继续处理。
    source = QuotaAccount(
        id=61,
        enterprise_id=17,
        code="project-department-51",
        name="project department",
        scope_type="project_department",
        subject_key="project_department:51",
        project_department_allocation_id=51,
        warning_threshold_ratio=Decimal("0.8"),
        status="active",
        version=1,
    )
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(
        project,
        department,
        allocation,
        source,
        QuotaBalanceProjection(
            id=61,
            enterprise_id=17,
            quota_account_id=61,
            credited_quota_eq=Decimal("10"),
            debited_quota_eq=Decimal("0"),
            reserved_quota_eq=Decimal("0"),
            available_quota_eq=Decimal("10"),
            overdrawn=False,
            version=1,
        ),
    )
    # 调用 AccessKeyLifecycleService 获取 service，供后续业务分支继续处理。
    service = AccessKeyLifecycleService(
        repository,
        keyring=GovernanceKeyring({"test": b"x" * 32}, active_key_id="test"),
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 issue 完成当前阶段的外部交互或状态处理。
        await service.issue(
            principal=GovernancePrincipal(17, 7, "department_admin", department_id=23),
            owner_user_id=41,
            name="wrong-department",
            scope_type="project",
            department_id=None,
            project_id=31,
            project_department_allocation_id=51,
            source_quota_account_id=61,
            allocated_quota_eq="1",
            allowed_client_types=["openai_chat"],
            request_policy=None,
            claim_expires_at=datetime.now(UTC) + timedelta(hours=1),
            expires_at=None,
            idempotency_key="wrong-department-key",
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "department_scope_forbidden"
