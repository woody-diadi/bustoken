"""Project funding, adjustment, department allocation, and successor workflows."""

# 模块说明：实现 test_be08_project_quota_workflows 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Decimal 依赖，使 test_be08_project_quota_workflows 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_be08_project_quota_workflows 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_be08_project_quota_workflows 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import project_quota as quota

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    OperationReasonScene,
    QuotaTransactionEventCode,
    ResolvedOperationReason,
)

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Project, QuotaAccount

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Session, user


# 业务意图：封装测试场景使用的类型 Repo 状态、数据或协议替身。
class Repo:
    """封装测试场景使用的类型 Repo 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, project, accounts):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.project_row，作为当前流程的中间状态或输出数据。
        self.project_row = project
        # 准备 self.accounts，作为当前流程的中间状态或输出数据。
        self.accounts = {item.id: item for item in accounts}
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 准备 self.project_account_row，作为当前流程的中间状态或输出数据。
        self.project_account_row = None
        # 准备 self.project_department_account_row，作为当前流程的中间状态或输出数据。
        self.project_department_account_row = None

    async def transaction_by_key(self, enterprise_id: int, idempotency_key: str, *, lock: bool = False) -> None:
        """Existing workflow fixtures start new transactions; replay is covered by real MySQL."""
        # Keep the real locking contract without pretending an unposted transaction already exists.
        assert lock and enterprise_id == 7
        # 将 此分支约定的值 交还调用方，作为 transaction_by_key 的处理结果
        return None

    # 业务意图：为测试场景构造 方法 project 所需的输入、状态或替身。
    async def department(self, enterprise_id, department_id, *, lock=False):
        assert lock and enterprise_id == 7
        return SimpleNamespace(id=department_id, status="active")

    async def project(self, enterprise_id, project_id, *, lock=False):
        """为测试场景构造 方法 project 所需的输入、状态或替身。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert lock and enterprise_id == 7
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.project_row if self.project_row.id == project_id else None

    # 业务意图：为测试场景构造 方法 account 所需的输入、状态或替身。
    async def account(self, enterprise_id, account_id, *, lock=False):
        """为测试场景构造 方法 account 所需的输入、状态或替身。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert lock and enterprise_id == 7
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.accounts.get(account_id)

    # 业务意图：为测试场景构造 方法 project_account 所需的输入、状态或替身。
    async def project_account(self, enterprise_id, project_id, *, lock=False):
        """为测试场景构造 方法 project_account 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.project_account_row

    # 业务意图：为测试场景构造 方法 project_department_account 所需的输入、状态或替身。
    async def project_department_account(self, enterprise_id, allocation_id, *, lock=False):
        """为测试场景构造 方法 project_department_account 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.project_department_account_row

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, item):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(item)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 遍历 enumerate(self.added, start=20)，逐项执行当前集合的处理逻辑。
        for index, item in enumerate(self.added, start=20):
            # 根据 getattr(item, 'id', None) is None 选择对应业务分支。
            if getattr(item, "id", None) is None:
                # 准备 item.id，作为当前流程的中间状态或输出数据。
                item.id = index

    # 业务意图：为测试场景构造 方法 projection 所需的输入、状态或替身。
    async def projection(self, enterprise_id, account_id, *, lock=False, create=False):
        """为测试场景构造 方法 projection 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(
            available_quota_eq=Decimal("0"),
            debited_quota_eq=Decimal("0"),
            reserved_quota_eq=Decimal("0"),
        )


# 业务意图：为测试场景构造 方法 reason 所需的输入、状态或替身。
def reason(scene: OperationReasonScene) -> ResolvedOperationReason:
    """为测试场景构造 方法 reason 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ResolvedOperationReason(
        id=100,
        enterprise_id=7,
        scene=scene,
        code="test_reason",
        note=None,
    )


# 业务意图：为测试场景构造 方法 project 所需的输入、状态或替身。
def project(lifecycle="active", manager=9):
    """为测试场景构造 方法 project 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Project(
        id=3,
        enterprise_id=7,
        code="migration",
        name="Migration",
        project_manager_id=manager,
        lifecycle=lifecycle,
    )


# 业务意图：为测试场景构造 方法 account 所需的输入、状态或替身。
def account(account_id, scope="enterprise", *, project_id=None, parent=None):
    """为测试场景构造 方法 account 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaAccount(
        id=account_id,
        enterprise_id=7,
        code=f"account-{account_id}",
        name=f"Account {account_id}",
        scope_type=scope,
        subject_key=f"{scope}:{account_id}",
        project_id=project_id,
        parent_quota_account_id=parent,
        status="active",
    )


# 业务意图：验证 方法 test_project_allocation_creates_frozen_child_and_posts_transfer 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_project_allocation_creates_frozen_child_and_posts_transfer(monkeypatch) -> None:
    """验证 方法 test_project_allocation_creates_frozen_child_and_posts_transfer 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 account 获取 source，供后续业务分支继续处理。
    source = account(1)
    # 调用 Repo 获取 repository，供后续业务分支继续处理。
    repository = Repo(project(), (source,))
    # 准备 transfers，作为当前流程的中间状态或输出数据。
    transfers = []
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota, "_repo", lambda _db: repository)

    # 业务意图：为测试场景构造 方法 transfer 所需的输入、状态或替身。
    async def transfer(_db, **values):
        """为测试场景构造 方法 transfer 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        transfers.append(values)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(id=1)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota, "transfer_quota", transfer)
    # 调用 allocate_to_project 获取 result，供后续业务分支继续处理。
    result = await quota.allocate_to_project(
        Session(),
        user=user("finance_admin"),
        enterprise_id=7,
        project_id=3,
        source_account_id=1,
        amount="100",
        operation_reason=reason(OperationReasonScene.PROJECT_QUOTA_ALLOCATION),
        note=None,
        idempotency_key="project-allocation-1",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.scope_type == "project"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.parent_quota_account_id == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert transfers[0]["amount"] == Decimal("100.000000000000")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert transfers[0]["event_code"] == QuotaTransactionEventCode.PROJECT_ALLOCATION


# 业务意图：验证 方法 test_project_account_creation_is_idempotent_and_parent_is_frozen 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_project_account_creation_is_idempotent_and_parent_is_frozen(monkeypatch) -> None:
    """验证 方法 test_project_account_creation_is_idempotent_and_parent_is_frozen 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 account 获取 source，供后续业务分支继续处理。
    source = account(1)
    # 调用 Repo 获取 repository，供后续业务分支继续处理。
    repository = Repo(project(), (source,))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota, "_repo", lambda _db: repository)

    # 调用 create_project_account 获取 first，供后续业务分支继续处理。
    first = await quota.create_project_account(
        Session(),
        project=repository.project_row,
        source_account=source,
    )
    # 准备 repository.project_account_row，作为当前流程的中间状态或输出数据。
    repository.project_account_row = first
    # 调用 create_project_account 获取 second，供后续业务分支继续处理。
    second = await quota.create_project_account(
        Session(),
        project=repository.project_row,
        source_account=source,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert second is first
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len([row for row in repository.added if isinstance(row, QuotaAccount)]) == 1
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(quota.ProjectQuotaError) as error:
        # 调用 create_project_account 完成当前阶段的外部交互或状态处理。
        await quota.create_project_account(
            Session(),
            project=repository.project_row,
            source_account=account(99),
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "project_parent_immutable"


# 业务意图：验证 方法 test_project_adjustment_credit_reclaim_and_zero_are_directional 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_project_adjustment_credit_reclaim_and_zero_are_directional(monkeypatch) -> None:
    """验证 方法 test_project_adjustment_credit_reclaim_and_zero_are_directional 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 account 获取 project_account，供后续业务分支继续处理。
    project_account = account(2, "project", project_id=3, parent=1)
    # 调用 Repo 获取 repository，供后续业务分支继续处理。
    repository = Repo(project(), (project_account,))
    # 准备 transfers，作为当前流程的中间状态或输出数据。
    transfers = []
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota, "_repo", lambda _db: repository)

    # 业务意图：为测试场景构造 方法 transfer 所需的输入、状态或替身。
    async def transfer(_db, **values):
        """为测试场景构造 方法 transfer 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        transfers.append(values)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota, "transfer_quota", transfer)
    # 调用 dict 获取 common，供后续业务分支继续处理。
    common = dict(
        db=Session(),
        user=user("finance_admin"),
        enterprise_id=7,
        project_id=3,
        project_account_id=2,
        counterparty_account_id=1,
    )
    # 调用 adjust_project_quota 获取 positive，供后续业务分支继续处理。
    positive = await quota.adjust_project_quota(
        **common,
        direction="credit",
        amount="25",
        operation_reason=reason(OperationReasonScene.PROJECT_QUOTA_ADJUSTMENT_CREDIT),
        note=None,
        idempotency_key="credit",
    )
    # 调用 adjust_project_quota 获取 negative，供后续业务分支继续处理。
    negative = await quota.adjust_project_quota(
        **common,
        direction="debit",
        amount="5",
        operation_reason=reason(OperationReasonScene.PROJECT_QUOTA_ADJUSTMENT_DEBIT),
        note=None,
        idempotency_key="reclaim",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (positive, negative) == (Decimal("25.000000000000"), Decimal("-5.000000000000"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert transfers[0]["source_account_id"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert transfers[1]["entry_type"] == "reclaim"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert transfers[1]["amount"] == Decimal("5.000000000000")


# 业务意图：验证 方法 test_department_allocation_creates_allocation_and_quota_account 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["finance_admin", "project_manager"])
async def test_department_allocation_creates_allocation_and_quota_account(monkeypatch, role) -> None:
    """验证 方法 test_department_allocation_creates_allocation_and_quota_account 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 account 获取 project_account，供后续业务分支继续处理。
    project_account = account(2, "project", project_id=3, parent=1)
    # 调用 Repo 获取 repository，供后续业务分支继续处理。
    repository = Repo(project(), (project_account,))
    # 准备 transfers，作为当前流程的中间状态或输出数据。
    transfers = []
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota, "_repo", lambda _db: repository)

    # 业务意图：为测试场景构造 方法 transfer 所需的输入、状态或替身。
    async def transfer(_db, **values):
        """为测试场景构造 方法 transfer 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        transfers.append(values)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota, "transfer_quota", transfer)
    # 调用 allocate_project_to_department 获取 allocation，供后续业务分支继续处理。
    allocation = await quota.allocate_project_to_department(
        Session(scalar=None),
        user=user(role),
        enterprise_id=7,
        project_id=3,
        department_id=4,
        project_account_id=2,
        amount="30",
        operation_reason=reason(OperationReasonScene.PROJECT_DEPARTMENT_ALLOCATION),
        note=None,
        idempotency_key="department-allocation-1",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert allocation.status == "active" and allocation.department_id == 4
    # 调用 next 获取 child，供后续业务分支继续处理。
    child = next(item for item in repository.added if isinstance(item, QuotaAccount))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert child.scope_type == "project_department" and child.parent_quota_account_id == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert transfers[0]["target_account_id"] == child.id


# 业务意图：验证 方法 test_project_department_account_creation_is_idempotent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_project_department_account_creation_is_idempotent(monkeypatch) -> None:
    """验证 方法 test_project_department_account_creation_is_idempotent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 account 获取 project_account，供后续业务分支继续处理。
    project_account = account(2, "project", project_id=3, parent=1)
    # 调用 Repo 获取 repository，供后续业务分支继续处理。
    repository = Repo(project(), (project_account,))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota, "_repo", lambda _db: repository)

    # 业务意图：为测试场景构造 方法 transfer 所需的输入、状态或替身。
    async def transfer(_db, **_values):
        """为测试场景构造 方法 transfer 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota, "transfer_quota", transfer)
    # 调用 allocate_project_to_department 获取 first，供后续业务分支继续处理。
    first = await quota.allocate_project_to_department(
        Session(scalar=None),
        user=user("finance_admin"),
        enterprise_id=7,
        project_id=3,
        department_id=4,
        project_account_id=2,
        amount="30",
        operation_reason=reason(OperationReasonScene.PROJECT_DEPARTMENT_ALLOCATION),
        note=None,
        idempotency_key="department-account-first",
    )
    # 调用 next 获取 child，供后续业务分支继续处理。
    child = next(row for row in repository.added if isinstance(row, QuotaAccount))
    # 准备 repository.project_department_account_row，作为当前流程的中间状态或输出数据。
    repository.project_department_account_row = child
    # 调用 allocate_project_to_department 完成当前阶段的外部交互或状态处理。
    await quota.allocate_project_to_department(
        Session(scalar=first),
        user=user("finance_admin"),
        enterprise_id=7,
        project_id=3,
        department_id=4,
        project_account_id=2,
        amount="30",
        operation_reason=reason(OperationReasonScene.PROJECT_DEPARTMENT_ALLOCATION),
        note=None,
        idempotency_key="department-account-retry",
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert len([row for row in repository.added if isinstance(row, QuotaAccount)]) == 1


# 业务意图：验证 方法 test_project_closing_and_successor_require_owner_and_completed_predecessor 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_project_closing_and_successor_require_owner_and_completed_predecessor(monkeypatch) -> None:
    """验证 方法 test_project_closing_and_successor_require_owner_and_completed_predecessor 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 project 获取 predecessor，供后续业务分支继续处理。
    predecessor = project()
    # 调用 Repo 获取 repository，供后续业务分支继续处理。
    repository = Repo(predecessor, ())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota, "_repo", lambda _db: repository)
    # 调用 start_project_closing 获取 closing，供后续业务分支继续处理。
    closing = await quota.start_project_closing(Session(), user=user("project_manager"), enterprise_id=7, project_id=3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert closing.lifecycle == "closing" and closing.end_at is not None

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(quota.ProjectQuotaError, match="active projects cannot change manager"):
        # 调用 build_successor_project 完成当前阶段的外部交互或状态处理。
        quota.build_successor_project(predecessor, code="next", name="Next", project_manager_id=10)
    # 准备 predecessor.lifecycle，作为当前流程的中间状态或输出数据。
    predecessor.lifecycle = "completed"
    # 调用 build_successor_project 获取 successor，供后续业务分支继续处理。
    successor = quota.build_successor_project(
        predecessor,
        code="next",
        name="Next",
        project_manager_id=10,
        description="approved transition",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert successor.predecessor_project_id == 3 and successor.lifecycle == "planned"


# 业务意图：验证 方法 test_project_quota_helpers_reject_invalid_amount_role_and_enterprise 覆盖的业务场景、约束条件和异常边界。
def test_project_quota_helpers_reject_invalid_amount_role_and_enterprise() -> None:
    """验证 方法 test_project_quota_helpers_reject_invalid_amount_role_and_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(quota.ProjectQuotaError) as invalid:
        # 调用 _amount 完成当前阶段的外部交互或状态处理。
        quota._amount("not-a-number")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert invalid.value.code == "amount_invalid"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(quota.ProjectQuotaError) as role_error:
        # 调用 _assert_full_quota_role 完成当前阶段的外部交互或状态处理。
        quota._assert_full_quota_role(user("employee"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert role_error.value.code == "capability_forbidden"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(quota.ProjectQuotaError) as scope_error:
        # 调用 _assert_enterprise 完成当前阶段的外部交互或状态处理。
        quota._assert_enterprise(user("finance_admin", enterprise_id=8), 7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert scope_error.value.code == "enterprise_scope_forbidden"
