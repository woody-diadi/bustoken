"""Idempotent enterprise/department quota-account initialization tests."""

# 模块说明：实现 test_quota_account_initialization 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Decimal 依赖，使 test_quota_account_initialization 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_quota_account_initialization 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance.account_initialization，避免在本模块复制其规则
from app.domains.governance.account_initialization import (
    QuotaAccountInitializationService,
)

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError

# 复用真实实现 app.domains.governance.fakes，避免在本模块复制其规则
from app.domains.governance.fakes import FakeGovernanceRepository

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    Department,
    QuotaAccount,
    QuotaBalanceProjection,
)

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise


# 业务意图：为测试场景构造 方法 _enterprise 所需的输入、状态或替身。
def _enterprise() -> Enterprise:
    """为测试场景构造 方法 _enterprise 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Enterprise(
        id=7,
        name="Acme",
        code="acme",
        config={},
        base_currency="CNY",
        financial_timezone="Asia/Shanghai",
        cost_rounding_scale=6,
        cost_rounding_mode="ROUND_HALF_UP",
        is_active=True,
    )


# 业务意图：为测试场景构造 方法 _department 所需的输入、状态或替身。
def _department() -> Department:
    """为测试场景构造 方法 _department 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Department(
        id=11,
        enterprise_id=7,
        code="engineering",
        name="Engineering",
        status="active",
        version=1,
    )


# 业务意图：为测试场景构造 方法 _root 所需的输入、状态或替身。
def _root(*, status: str = "active") -> QuotaAccount:
    """为测试场景构造 方法 _root 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaAccount(
        id=101,
        enterprise_id=7,
        code="enterprise-7",
        name="Acme QUOTA-EQ",
        scope_type="enterprise",
        subject_key="enterprise:7",
        parent_quota_account_id=None,
        warning_threshold_ratio=Decimal("0.8"),
        status=status,
        version=1,
    )


# 业务意图：验证 方法 test_enterprise_root_and_projection_are_created_idempotently 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_enterprise_root_and_projection_are_created_idempotently() -> None:
    """验证 方法 test_enterprise_root_and_projection_are_created_idempotently 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(_enterprise())
    # 调用 QuotaAccountInitializationService 获取 service，供后续业务分支继续处理。
    service = QuotaAccountInitializationService(repository)

    # 调用 ensure_enterprise_root 获取 first，供后续业务分支继续处理。
    first = await service.ensure_enterprise_root(7, enterprise_name="Acme")
    # 调用 ensure_enterprise_root 获取 second，供后续业务分支继续处理。
    second = await service.ensure_enterprise_root(7, enterprise_name="Renamed")

    # 准备 roots，作为当前流程的中间状态或输出数据。
    roots = [row for row in repository.rows[QuotaAccount] if row.enterprise_id == 7 and row.scope_type == "enterprise"]
    # 准备 projections，作为当前流程的中间状态或输出数据。
    projections = repository.rows[QuotaBalanceProjection]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.id == second.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(roots) == 1 and len(projections) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.subject_key == "enterprise:7"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.parent_quota_account_id is None and first.status == "active"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projections[0].quota_account_id == first.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projections[0].available_quota_eq == 0


# 业务意图：验证 方法 test_department_account_is_created_once_under_enterprise_root 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_department_account_is_created_once_under_enterprise_root() -> None:
    """验证 方法 test_department_account_is_created_once_under_enterprise_root 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 _department 获取 department，供后续业务分支继续处理。
    department = _department()
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(_enterprise(), department)
    # 调用 QuotaAccountInitializationService 获取 service，供后续业务分支继续处理。
    service = QuotaAccountInitializationService(repository)

    # 调用 ensure_department_account 获取 first，供后续业务分支继续处理。
    first = await service.ensure_department_account(department)
    # 调用 ensure_department_account 获取 second，供后续业务分支继续处理。
    second = await service.ensure_department_account(department)

    # 准备 accounts，作为当前流程的中间状态或输出数据。
    accounts = repository.rows[QuotaAccount]
    # 准备 roots，作为当前流程的中间状态或输出数据。
    roots = [row for row in accounts if row.scope_type == "enterprise"]
    # 准备 departments，作为当前流程的中间状态或输出数据。
    departments = [row for row in accounts if row.scope_type == "department"]
    # 准备 projections，作为当前流程的中间状态或输出数据。
    projections = repository.rows[QuotaBalanceProjection]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.id == second.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(roots) == 1 and len(departments) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(projections) == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.subject_key == "department:11"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.department_id == 11
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.parent_quota_account_id == roots[0].id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.status == "active"


# 业务意图：验证 方法 test_initialization_repairs_missing_zero_projections_only 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_initialization_repairs_missing_zero_projections_only() -> None:
    """验证 方法 test_initialization_repairs_missing_zero_projections_only 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 _root 获取 root，供后续业务分支继续处理。
    root = _root()
    # 调用 _department 获取 department，供后续业务分支继续处理。
    department = _department()
    # 调用 QuotaAccount 获取 account，供后续业务分支继续处理。
    account = QuotaAccount(
        id=102,
        enterprise_id=7,
        code="department-11",
        name="Engineering QUOTA-EQ",
        scope_type="department",
        subject_key="department:11",
        parent_quota_account_id=101,
        department_id=11,
        warning_threshold_ratio=Decimal("0.8"),
        status="active",
        version=1,
    )
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(_enterprise(), department, root, account)

    # 调用 ensure_department_account 获取 result，供后续业务分支继续处理。
    result = await QuotaAccountInitializationService(repository).ensure_department_account(department)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result is account
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.parent_quota_account_id == 101
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows[QuotaAccount]) == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {row.quota_account_id for row in repository.rows[QuotaBalanceProjection]} == {101, 102}


# 业务意图：验证 方法 test_existing_department_parent_is_never_rewritten 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_existing_department_parent_is_never_rewritten() -> None:
    """验证 方法 test_existing_department_parent_is_never_rewritten 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 _department 获取 department，供后续业务分支继续处理。
    department = _department()
    # 调用 QuotaAccount 获取 account，供后续业务分支继续处理。
    account = QuotaAccount(
        id=102,
        enterprise_id=7,
        code="department-11",
        name="Engineering QUOTA-EQ",
        scope_type="department",
        subject_key="department:11",
        parent_quota_account_id=999,
        department_id=11,
        warning_threshold_ratio=Decimal("0.8"),
        status="active",
        version=1,
    )
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(_enterprise(), department, _root(), account)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 ensure_department_account 完成当前阶段的外部交互或状态处理。
        await QuotaAccountInitializationService(repository).ensure_department_account(department)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "department_quota_parent_conflict"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.parent_quota_account_id == 999
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [row.quota_account_id for row in repository.rows[QuotaBalanceProjection]] == [101]


# 业务意图：验证 方法 test_disabled_root_is_not_silently_reactivated 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_disabled_root_is_not_silently_reactivated() -> None:
    """验证 方法 test_disabled_root_is_not_silently_reactivated 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 _root 获取 root，供后续业务分支继续处理。
    root = _root(status="disabled")
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(_enterprise(), root)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError) as error:
        # 调用 ensure_enterprise_root 完成当前阶段的外部交互或状态处理。
        await QuotaAccountInitializationService(repository).ensure_enterprise_root(7)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert error.value.code == "enterprise_quota_account_unavailable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert root.status == "disabled"
