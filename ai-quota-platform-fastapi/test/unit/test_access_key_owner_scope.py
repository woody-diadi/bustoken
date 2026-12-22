"""Access-Key owner, claimant, issuer, and scope security matrix."""

# 模块说明：实现 test_access_key_owner_scope 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_access_key_owner_scope 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_access_key_owner_scope 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_access_key_owner_scope 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError, GovernancePrincipal

# 复用真实实现 app.domains.governance.fakes，避免在本模块复制其规则
from app.domains.governance.fakes import FakeGovernanceRepository

# 复用真实实现 app.domains.governance.key_lifecycle，避免在本模块复制其规则
from app.domains.governance.key_lifecycle import (
    AccessKeyLifecycleService,
    GovernanceKeyring,
)

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    AccessKeyIssuance,
    Department,
    Project,
    ProjectDepartmentAllocation,
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaTransaction,
)

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User


# 业务意图：为测试场景构造 方法 _now 所需的输入、状态或替身。
def _now() -> datetime:
    """为测试场景构造 方法 _now 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return datetime.now(UTC).replace(microsecond=0)


# 业务意图：为测试场景构造 方法 _user 所需的输入、状态或替身。
def _user(
    user_id: int,
    role: str,
    department_id: int | None,
    *,
    enterprise_id: int = 1,
    active: bool = True,
) -> User:
    """为测试场景构造 方法 _user 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return User(
        id=user_id,
        username=f"{role}-{enterprise_id}-{user_id}",
        password_hash="unused-in-test",
        role=role,
        enterprise_id=enterprise_id,
        department_id=department_id,
        is_active=active,
        deleted_at=None,
    )


# 业务意图：为测试场景构造 方法 _account 所需的输入、状态或替身。
def _account(
    account_id: int,
    scope_type: str,
    subject_id: int,
    *,
    parent_id: int | None = None,
    department_id: int | None = None,
    project_id: int | None = None,
    allocation_id: int | None = None,
) -> QuotaAccount:
    """为测试场景构造 方法 _account 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaAccount(
        id=account_id,
        enterprise_id=1,
        code=f"{scope_type}-{subject_id}",
        name=f"{scope_type} {subject_id}",
        scope_type=scope_type,
        subject_key=f"{scope_type}:{subject_id}",
        parent_quota_account_id=parent_id,
        department_id=department_id,
        project_id=project_id,
        project_department_allocation_id=allocation_id,
        warning_threshold_ratio=Decimal("0.8"),
        status="active",
        version=1,
    )


# 业务意图：为测试场景构造 方法 _projection 所需的输入、状态或替身。
def _projection(account_id: int, amount: str = "0") -> QuotaBalanceProjection:
    """为测试场景构造 方法 _projection 所需的输入、状态或替身。"""
    # 调用 Decimal 获取 value，供后续业务分支继续处理。
    value = Decimal(amount)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaBalanceProjection(
        id=account_id,
        enterprise_id=1,
        quota_account_id=account_id,
        credited_quota_eq=value,
        debited_quota_eq=Decimal("0"),
        reserved_quota_eq=Decimal("0"),
        available_quota_eq=value,
        overdrawn=False,
        version=1,
    )


# 业务意图：为测试场景构造 方法 _repository 所需的输入、状态或替身。
def _repository() -> FakeGovernanceRepository:
    """为测试场景构造 方法 _repository 所需的输入、状态或替身。"""
    # 调用 _now 获取 current，供后续业务分支继续处理。
    current = _now()
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(
        Department(
            id=10,
            enterprise_id=1,
            code="engineering",
            name="Engineering",
            status="active",
            version=1,
        ),
        Department(
            id=20,
            enterprise_id=1,
            code="sales",
            name="Sales",
            status="active",
            version=1,
        ),
        Department(
            id=30,
            enterprise_id=2,
            code="other-enterprise",
            name="Other enterprise",
            status="active",
            version=1,
        ),
        _user(100, "department_admin", 10),
        _user(101, "employee", 10),
        _user(102, "employee", 10),
        _user(103, "employee", 10, active=False),
        _user(200, "department_admin", 20),
        _user(201, "employee", 20),
        _user(300, "employee", 30, enterprise_id=2),
        _user(400, "enterprise_owner", 10),
        _user(401, "finance_admin", 10),
        _user(402, "admin", 10),
        _account(1, "enterprise", 1),
        _account(2, "department", 10, parent_id=1, department_id=10),
        _account(3, "department", 20, parent_id=1, department_id=20),
        Project(
            id=50,
            enterprise_id=1,
            code="project-50",
            name="Project 50",
            project_manager_id=900,
            lifecycle="active",
            version=1,
        ),
        ProjectDepartmentAllocation(
            id=60,
            enterprise_id=1,
            project_id=50,
            department_id=10,
            allocation_version=1,
            status="active",
            valid_from=current - timedelta(days=1),
            valid_until=current + timedelta(days=30),
            version=1,
        ),
        _account(4, "project", 50, parent_id=1, project_id=50),
        _account(
            5,
            "project_department",
            60,
            parent_id=4,
            allocation_id=60,
        ),
        _projection(1),
        _projection(2, "25"),
        _projection(3, "25"),
        _projection(4),
        _projection(5, "25"),
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return repository


# 业务意图：为测试场景构造 方法 _service 所需的输入、状态或替身。
def _service(repository: FakeGovernanceRepository) -> AccessKeyLifecycleService:
    """为测试场景构造 方法 _service 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AccessKeyLifecycleService(
        repository,
        keyring=GovernanceKeyring({"test": b"p" * 32}, active_key_id="test"),
    )


# 业务意图：验证 方法 test_issuance_idempotency_key_is_required_and_bounded 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize("value", [None, "", "x" * 129])
def test_issuance_idempotency_key_is_required_and_bounded(value: object) -> None:
    """验证 方法 test_issuance_idempotency_key_is_required_and_bounded 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 issuance_transaction_key 完成当前阶段的外部交互或状态处理。
        AccessKeyLifecycleService.issuance_transaction_key(value)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "idempotency_key_invalid"

    # 调用 issuance_transaction_key 获取 derived，供后续业务分支继续处理。
    derived = AccessKeyLifecycleService.issuance_transaction_key("x" * 128)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(derived) <= 128
    # 保证内部不变量成立，避免无效状态继续传播。
    assert derived == AccessKeyLifecycleService.issuance_transaction_key("x" * 128)


# 业务意图：为测试场景构造 方法 _issue 所需的输入、状态或替身。
async def _issue(
    service: AccessKeyLifecycleService,
    *,
    principal: GovernancePrincipal,
    owner_user_id: int,
    scope_type: str = "department",
    idempotency_key: str = "issue-key",
    name: str = "audited-key",
) -> AccessKeyIssuance:
    """为测试场景构造 方法 _issue 所需的输入、状态或替身。"""
    # 准备 project，作为当前流程的中间状态或输出数据。
    project = scope_type == "project"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await service.issue(
        principal=principal,
        owner_user_id=owner_user_id,
        name=name,
        scope_type=scope_type,
        department_id=None if project else 10,
        project_id=50 if project else None,
        project_department_allocation_id=60 if project else None,
        source_quota_account_id=5 if project else 2,
        allocated_quota_eq="5",
        allowed_client_types=[
            "openai_chat",
            "anthropic_messages",
            "openai_responses",
        ],
        request_policy={"max_output_tokens": 4096},
        claim_expires_at=_now() + timedelta(hours=1),
        expires_at=_now() + timedelta(days=1),
        idempotency_key=idempotency_key,
    )


# 业务意图：验证 方法 test_department_admin_can_authorize_and_claim_own_department_key 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_department_admin_can_authorize_and_claim_own_department_key() -> None:
    """验证 方法 test_department_admin_can_authorize_and_claim_own_department_key 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository()
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(repository)
    # 调用 GovernancePrincipal 获取 principal，供后续业务分支继续处理。
    principal = GovernancePrincipal(1, 100, "department_admin", department_id=10)

    # 调用 _issue 获取 issuance，供后续业务分支继续处理。
    issuance = await _issue(service, principal=principal, owner_user_id=100)
    # 调用 claim 获取 (issuance, key, raw_key)，供后续业务分支继续处理。
    issuance, key, raw_key = await service.claim(
        principal=principal,
        issuance_id=issuance.id,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert issuance.status == "claimed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert issuance.claimed_by_user_id == 100
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key.status == "active" and key.key_hash is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert raw_key.startswith("bt2_") and raw_key != key.key_prefix
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key.owner_user_id == key.issuer_user_id == 100
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as repeated:
        # 调用 claim 完成当前阶段的外部交互或状态处理。
        await service.claim(principal=principal, issuance_id=issuance.id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert repeated.value.code == "access_key_already_claimed"


# 业务意图：验证 方法 test_department_admin_can_authorize_and_claim_own_project_key 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_department_admin_can_authorize_and_claim_own_project_key() -> None:
    """验证 方法 test_department_admin_can_authorize_and_claim_own_project_key 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository()
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(repository)
    # 调用 GovernancePrincipal 获取 principal，供后续业务分支继续处理。
    principal = GovernancePrincipal(1, 100, "department_admin", department_id=10)

    # 调用 _issue 获取 issuance，供后续业务分支继续处理。
    issuance = await _issue(
        service,
        principal=principal,
        owner_user_id=100,
        scope_type="project",
    )
    # 调用 claim 获取 (issuance, key, raw_key)，供后续业务分支继续处理。
    issuance, key, raw_key = await service.claim(
        principal=principal,
        issuance_id=issuance.id,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert issuance.status == "claimed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key.project_id == 50
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key.project_department_allocation_id == 60
    # 保证内部不变量成立，避免无效状态继续传播。
    assert raw_key.startswith("bt2_")


# 业务意图：验证 方法 test_department_admin_claim_fails_after_cross_department_move_without_mutation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_department_admin_claim_fails_after_cross_department_move_without_mutation() -> None:
    """验证 方法 test_department_admin_claim_fails_after_cross_department_move_without_mutation 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository()
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(repository)
    # 调用 GovernancePrincipal 获取 issuer，供后续业务分支继续处理。
    issuer = GovernancePrincipal(1, 100, "department_admin", department_id=10)
    # 调用 _issue 获取 issuance，供后续业务分支继续处理。
    issuance = await _issue(service, principal=issuer, owner_user_id=100)
    # 调用 key 获取 key，供后续业务分支继续处理。
    key = await repository.key(1, issuance.access_key_id)
    # 调用 user 获取 owner，供后续业务分支继续处理。
    owner = await repository.user(1, 100)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key is not None and owner is not None
    # 准备 owner.department_id，作为当前流程的中间状态或输出数据。
    owner.department_id = 20
    # 调用 len 获取 transaction_count，供后续业务分支继续处理。
    transaction_count = len(repository.rows[QuotaTransaction])

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 claim 完成当前阶段的外部交互或状态处理。
        await service.claim(
            principal=GovernancePrincipal(1, 100, "department_admin", department_id=20),
            issuance_id=issuance.id,
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "access_key_owner_scope_forbidden"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert issuance.status == "pending" and key.status == "pending_claim"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key.key_hash is None and issuance.claimed_at is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows[QuotaTransaction]) == transaction_count


# 业务意图：验证 方法 test_employee_can_claim_only_their_own_key 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_employee_can_claim_only_their_own_key() -> None:
    """验证 方法 test_employee_can_claim_only_their_own_key 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository()
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(repository)
    # 调用 GovernancePrincipal 获取 issuer，供后续业务分支继续处理。
    issuer = GovernancePrincipal(1, 100, "department_admin", department_id=10)
    # 调用 _issue 获取 issuance，供后续业务分支继续处理。
    issuance = await _issue(service, principal=issuer, owner_user_id=101)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as other_employee:
        # 调用 claim 完成当前阶段的外部交互或状态处理。
        await service.claim(
            principal=GovernancePrincipal(1, 102, "employee", department_id=10),
            issuance_id=issuance.id,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert other_employee.value.code == "access_key_claim_forbidden"
    # 调用 key 获取 key，供后续业务分支继续处理。
    key = await repository.key(1, issuance.access_key_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key is not None and key.status == "pending_claim" and key.key_hash is None

    # 调用 claim 获取 (claimed, key, raw_key)，供后续业务分支继续处理。
    claimed, key, raw_key = await service.claim(
        principal=GovernancePrincipal(1, 101, "employee", department_id=10),
        issuance_id=issuance.id,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert claimed.status == "claimed" and key.status == "active"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert raw_key.startswith("bt2_")


# 业务意图：验证 方法 test_owner_must_be_same_enterprise_active_and_supported_role 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("owner_user_id", "expected_code"),
    [
        (300, "access_key_owner_not_found"),
        (103, "access_key_owner_inactive"),
        (400, "access_key_owner_role_forbidden"),
        (401, "access_key_owner_role_forbidden"),
        (402, "access_key_owner_role_forbidden"),
    ],
)
async def test_owner_must_be_same_enterprise_active_and_supported_role(
    owner_user_id: int,
    expected_code: str,
) -> None:
    """验证 方法 test_owner_must_be_same_enterprise_active_and_supported_role 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository()
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(repository)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 _issue 完成当前阶段的外部交互或状态处理。
        await _issue(
            service,
            principal=GovernancePrincipal(1, 400, "enterprise_owner"),
            owner_user_id=owner_user_id,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == expected_code


# 业务意图：验证 方法 test_owner_must_belong_to_department_and_project_allocation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_owner_must_belong_to_department_and_project_allocation() -> None:
    """验证 方法 test_owner_must_belong_to_department_and_project_allocation 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 ('department', 'project')，逐项执行当前集合的处理逻辑。
    for scope_type in ("department", "project"):
        # 调用 _repository 获取 repository，供后续业务分支继续处理。
        repository = _repository()
        # 调用 _service 获取 service，供后续业务分支继续处理。
        service = _service(repository)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(GovernanceError) as error:
            # 调用 _issue 完成当前阶段的外部交互或状态处理。
            await _issue(
                service,
                principal=GovernancePrincipal(1, 100, "department_admin", department_id=10),
                owner_user_id=201,
                scope_type=scope_type,
            )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert error.value.code == "access_key_owner_scope_forbidden"


# 业务意图：验证 方法 test_non_issuer_roles_cannot_authorize_keys 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role",
    ["finance_admin", "employee", "project_manager", "operations_admin"],
)
async def test_non_issuer_roles_cannot_authorize_keys(role: str) -> None:
    """验证 方法 test_non_issuer_roles_cannot_authorize_keys 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository()
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(repository)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 _issue 完成当前阶段的外部交互或状态处理。
        await _issue(
            service,
            principal=GovernancePrincipal(1, 401, role, department_id=10),
            owner_user_id=101,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "capability_forbidden"


# 业务意图：验证 方法 test_enterprise_owner_and_admin_can_authorize_same_enterprise_keys 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(("user_id", "role"), [(400, "enterprise_owner"), (402, "admin")])
async def test_enterprise_owner_and_admin_can_authorize_same_enterprise_keys(
    user_id: int,
    role: str,
) -> None:
    """验证 方法 test_enterprise_owner_and_admin_can_authorize_same_enterprise_keys 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository()
    # 调用 _issue 获取 issuance，供后续业务分支继续处理。
    issuance = await _issue(
        _service(repository),
        principal=GovernancePrincipal(1, user_id, role, department_id=10),
        owner_user_id=101,
        idempotency_key=f"issuer-boundary-{role}",
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert issuance.authorized_by_user_id == user_id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert issuance.owner_user_id == 101


# 业务意图：验证 方法 test_department_admin_cannot_authorize_another_department 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_department_admin_cannot_authorize_another_department() -> None:
    """验证 方法 test_department_admin_cannot_authorize_another_department 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository()
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(repository)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 issue 完成当前阶段的外部交互或状态处理。
        await service.issue(
            principal=GovernancePrincipal(1, 100, "department_admin", department_id=10),
            owner_user_id=201,
            name="other-department",
            scope_type="department",
            department_id=20,
            project_id=None,
            project_department_allocation_id=None,
            source_quota_account_id=3,
            allocated_quota_eq="1",
            allowed_client_types=["openai_chat"],
            request_policy=None,
            claim_expires_at=_now() + timedelta(hours=1),
            expires_at=None,
            idempotency_key="other-department",
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "department_scope_forbidden"


# 业务意图：验证 方法 test_expired_claim_is_read_only_until_expiry_worker_runs 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_expired_claim_is_read_only_until_expiry_worker_runs() -> None:
    """验证 方法 test_expired_claim_is_read_only_until_expiry_worker_runs 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository()
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(repository)
    # 调用 GovernancePrincipal 获取 employee，供后续业务分支继续处理。
    employee = GovernancePrincipal(1, 101, "employee", department_id=10)
    # 调用 _issue 获取 issuance，供后续业务分支继续处理。
    issuance = await _issue(
        service,
        principal=GovernancePrincipal(1, 100, "department_admin", department_id=10),
        owner_user_id=101,
    )
    # 调用 key 获取 key，供后续业务分支继续处理。
    key = await repository.key(1, issuance.access_key_id)
    # 调用 account 获取 key_account，供后续业务分支继续处理。
    key_account = await repository.account(1, issuance.key_quota_account_id)
    # 调用 projection 获取 source_projection，供后续业务分支继续处理。
    source_projection = await repository.projection(1, issuance.source_quota_account_id)
    # 调用 projection 获取 key_projection，供后续业务分支继续处理。
    key_projection = await repository.projection(1, issuance.key_quota_account_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key is not None and key_account is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source_projection is not None and key_projection is not None
    # 准备 issuance.claim_expires_at，作为当前流程的中间状态或输出数据。
    issuance.claim_expires_at = _now() - timedelta(seconds=1)
    # 准备 before，作为当前流程的中间状态或输出数据。
    before = (
        issuance.status,
        key.status,
        key_account.status,
        source_projection.available_quota_eq,
        key_projection.available_quota_eq,
        len(repository.rows[QuotaTransaction]),
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 claim 完成当前阶段的外部交互或状态处理。
        await service.claim(principal=employee, issuance_id=issuance.id)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "access_key_claim_expired"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert before == (
        issuance.status,
        key.status,
        key_account.status,
        source_projection.available_quota_eq,
        key_projection.available_quota_eq,
        len(repository.rows[QuotaTransaction]),
    )


# 业务意图：验证 方法 test_issue_idempotency_reuses_identical_request_and_rejects_payload_change 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_issue_idempotency_reuses_identical_request_and_rejects_payload_change() -> None:
    """验证 方法 test_issue_idempotency_reuses_identical_request_and_rejects_payload_change 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository()
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(repository)
    # 调用 GovernancePrincipal 获取 principal，供后续业务分支继续处理。
    principal = GovernancePrincipal(1, 100, "department_admin", department_id=10)
    # 调用 _issue 获取 first，供后续业务分支继续处理。
    first = await _issue(service, principal=principal, owner_user_id=101)
    # Preserve the original explicit expiry for a byte-for-byte semantic retry.
    key = await repository.key(1, first.access_key_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key is not None and key.expires_at is not None
    # 调用 issue 获取 retry，供后续业务分支继续处理。
    retry = await service.issue(
        principal=principal,
        owner_user_id=101,
        name="audited-key",
        scope_type="department",
        department_id=10,
        project_id=None,
        project_department_allocation_id=None,
        source_quota_account_id=2,
        allocated_quota_eq="5",
        allowed_client_types=[
            "openai_chat",
            "anthropic_messages",
            "openai_responses",
        ],
        request_policy={"max_output_tokens": 4096},
        claim_expires_at=first.claim_expires_at.replace(tzinfo=UTC),
        expires_at=key.expires_at.replace(tzinfo=UTC),
        idempotency_key="issue-key",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert retry.id == first.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows[AccessKey]) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows[AccessKeyIssuance]) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows[QuotaTransaction]) == 1

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as changed_claim_expiry:
        # 调用 issue 完成当前阶段的外部交互或状态处理。
        await service.issue(
            principal=principal,
            owner_user_id=101,
            name="audited-key",
            scope_type="department",
            department_id=10,
            project_id=None,
            project_department_allocation_id=None,
            source_quota_account_id=2,
            allocated_quota_eq="5",
            allowed_client_types=[
                "openai_chat",
                "anthropic_messages",
                "openai_responses",
            ],
            request_policy={"max_output_tokens": 4096},
            claim_expires_at=(first.claim_expires_at.replace(tzinfo=UTC) + timedelta(minutes=1)),
            expires_at=key.expires_at.replace(tzinfo=UTC),
            idempotency_key="issue-key",
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert changed_claim_expiry.value.code == "idempotency_conflict"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as conflict:
        # 调用 issue 完成当前阶段的外部交互或状态处理。
        await service.issue(
            principal=principal,
            owner_user_id=101,
            name="changed-name",
            scope_type="department",
            department_id=10,
            project_id=None,
            project_department_allocation_id=None,
            source_quota_account_id=2,
            allocated_quota_eq="5",
            allowed_client_types=[
                "openai_chat",
                "anthropic_messages",
                "openai_responses",
            ],
            request_policy={"max_output_tokens": 4096},
            claim_expires_at=first.claim_expires_at.replace(tzinfo=UTC),
            expires_at=key.expires_at.replace(tzinfo=UTC),
            idempotency_key="issue-key",
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert conflict.value.code == "idempotency_conflict"


# 业务意图：验证 方法 test_issue_creates_key_account_projection_via_ledger_and_validates_protocols 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_issue_creates_key_account_projection_via_ledger_and_validates_protocols() -> None:
    """验证 方法 test_issue_creates_key_account_projection_via_ledger_and_validates_protocols 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repository 获取 repository，供后续业务分支继续处理。
    repository = _repository()
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(repository)
    # 调用 GovernancePrincipal 获取 principal，供后续业务分支继续处理。
    principal = GovernancePrincipal(1, 100, "department_admin", department_id=10)
    # 调用 _issue 获取 issuance，供后续业务分支继续处理。
    issuance = await _issue(service, principal=principal, owner_user_id=101)
    # 调用 account 获取 key_account，供后续业务分支继续处理。
    key_account = await repository.account(1, issuance.key_quota_account_id)
    # 调用 projection 获取 key_projection，供后续业务分支继续处理。
    key_projection = await repository.projection(1, issuance.key_quota_account_id)
    # 调用 projection 获取 source_projection，供后续业务分支继续处理。
    source_projection = await repository.projection(1, 2)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key_account is not None and key_account.scope_type == "access_key"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key_account.parent_quota_account_id == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key_projection is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key_projection.available_quota_eq == Decimal("5.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source_projection is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source_projection.available_quota_eq == Decimal("20.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows[QuotaTransaction]) == 1

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as invalid_protocol:
        # 调用 issue 完成当前阶段的外部交互或状态处理。
        await service.issue(
            principal=principal,
            owner_user_id=101,
            name="invalid-client",
            scope_type="department",
            department_id=10,
            project_id=None,
            project_department_allocation_id=None,
            source_quota_account_id=2,
            allocated_quota_eq="1",
            allowed_client_types=["browser"],
            request_policy=None,
            claim_expires_at=_now() + timedelta(hours=1),
            expires_at=None,
            idempotency_key="invalid-client",
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert invalid_protocol.value.code == "access_key_client_types_invalid"
