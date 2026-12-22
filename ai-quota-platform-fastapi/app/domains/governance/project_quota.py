"""Project funding, department allocation, closure, and access-key reclaim."""

# 模块说明：实现 project_quota 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Decimal 依赖，使 project_quota 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 project_quota 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    ZERO,
    AccessKeyTerminalReason,
    GovernanceError,
    GovernancePrincipal,
    QuotaTransactionActorType,
    QuotaTransactionEventCode,
    ResolvedOperationReason,
    db_time,
    payload_hash,
    quantize_quota_eq,
    utc_now,
)

# 复用共享边界 app.domains.governance.key_lifecycle，避免在本模块复制其规则
from app.domains.governance.key_lifecycle import AccessKeyLifecycleService

# 复用共享边界 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    Project,
    ProjectDepartmentAllocation,
    ProjectQuotaClosure,
    ProjectQuotaClosureLine,
    QuotaAccount,
)

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import ROLE_PROJECT_MANAGER, User


# 业务意图：Compatibility name for callers that handle project operations separately.
class ProjectQuotaError(GovernanceError):
    """A business rule prevented a project funding or lifecycle operation."""


# 业务意图：仅允许同企业、启用且未删除的项目经理承接新项目。
async def require_project_manager(db: AsyncSession, enterprise_id: int, manager_id: int) -> None:
    """仅允许同企业、启用且未删除的项目经理承接新项目。"""
    # 根据 isinstance(manager_id, bool) or not isinstance(manager_id, int) or manager_id <= 0 选择对应业务分支。
    if isinstance(manager_id, bool) or not isinstance(manager_id, int) or manager_id <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError(
            "project_manager_invalid", "select an active project manager in this enterprise", status_code=400
        )
    # 调用 scalar 获取 manager，供后续业务分支继续处理。
    manager = await db.scalar(
        select(User.id).where(
            User.id == manager_id,
            User.enterprise_id == enterprise_id,
            User.role == ROLE_PROJECT_MANAGER,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    )
    # 根据 manager is None 选择对应业务分支。
    if manager is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError(
            "project_manager_invalid", "select an active project manager in this enterprise", status_code=400
        )


# 业务意图：为项目配额服务创建统一的 SQLAlchemy 治理仓储。
def _repo(db: AsyncSession) -> SqlAlchemyGovernanceRepository:
    """为项目配额服务创建统一的 SQLAlchemy 治理仓储。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SqlAlchemyGovernanceRepository(db)


# 业务意图：把输入金额量化为 QUOTA-EQ，并按操作类型限制零值和负值。
def _amount(
    value: object,
    field: str = "amount",
    *,
    allow_zero: bool = False,
    allow_negative: bool = False,
) -> Decimal:
    """把输入金额量化为 QUOTA-EQ，并按操作类型限制零值和负值。"""
    # 金额入口拒绝 bool 和隐式对象转换，避免 Python 类型兼容性绕过额度校验。
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, str)):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError("amount_invalid", f"{field} must be a QUOTA-EQ decimal", status_code=400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return quantize_quota_eq(
            value,
            allow_zero=allow_zero or allow_negative,
            allow_negative=allow_negative,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError("amount_invalid", f"{field} must be a QUOTA-EQ decimal", status_code=400) from exc


# 业务意图：从当前用户构造项目配额服务使用的治理主体。
def _principal(user: Any, enterprise_id: int) -> GovernancePrincipal:
    """从当前用户构造项目配额服务使用的治理主体。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return GovernancePrincipal(
        enterprise_id=enterprise_id,
        user_id=getattr(user, "id", None),
        role=getattr(user, "role", "employee"),
        department_id=getattr(user, "department_id", None),
    )


# 业务意图：校验用户是否仍处于目标企业租户范围内。
def _assert_enterprise(user: Any, enterprise_id: int) -> None:
    """校验用户是否仍处于目标企业租户范围内。"""
    # 调用 getattr 获取 user_enterprise，供后续业务分支继续处理。
    user_enterprise = getattr(user, "enterprise_id", None)
    # 平台 admin 可跨租户运维，其他身份必须与 URL 租户一致。
    if user_enterprise is not None and user_enterprise != enterprise_id and getattr(user, "role", None) != "admin":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError(
            "enterprise_scope_forbidden", "operation is outside the enterprise scope", status_code=403
        )


# 业务意图：校验用户是否具备项目资金写权限。
def _assert_full_quota_role(user: Any) -> None:
    """校验用户是否具备项目资金写权限。"""
    # project_manager 允许管理自己负责的项目，其他角色在调用方继续做对象级校验。
    if getattr(user, "role", None) not in {"admin", "enterprise_owner", "finance_admin", "project_manager"}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError("capability_forbidden", "user cannot write project quota", status_code=403)


# 业务意图：锁定并返回目标项目，不存在时返回稳定的治理错误。
async def _project_for_update(db: AsyncSession, *, enterprise_id: int, project_id: int) -> Project:
    """锁定并返回目标项目，不存在时返回稳定的治理错误。"""
    # 调用 project 获取 project，供后续业务分支继续处理。
    project = await _repo(db).project(enterprise_id, project_id, lock=True)
    # 根据 project is None 选择对应业务分支。
    if project is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError("project_not_found", "project was not found", status_code=404)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return project


# 业务意图：锁定并返回目标额度账户，不存在时返回稳定的治理错误。
async def _account_for_update(db: AsyncSession, *, enterprise_id: int, account_id: int) -> QuotaAccount:
    """锁定并返回目标额度账户，不存在时返回稳定的治理错误。"""
    # 调用 account 获取 account，供后续业务分支继续处理。
    account = await _repo(db).account(enterprise_id, account_id, lock=True)
    # 根据 account is None 选择对应业务分支。
    if account is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError("quota_account_not_found", "quota account was not found", status_code=404)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return account


# 业务意图：通过额度台账执行父子账户之间的分配或回收转移。
async def transfer_quota(
    db: AsyncSession,
    *,
    enterprise_id: int,
    source_account_id: int,
    target_account_id: int,
    amount: Decimal,
    event_code: QuotaTransactionEventCode,
    entry_type: str = "allocation",
    idempotency_key: str,
    request_id: str | None = None,
    operator_user_id: int | None = None,
    operation_reason: ResolvedOperationReason | None = None,
    note: str | None = None,
) -> Any:
    """通过额度台账执行父子账户之间的分配或回收转移。"""
    # entry_type 只影响账务方向语义，实际父子关系仍由 ledger 的 flow 校验兜底。
    transaction_type = "reclaim" if entry_type == "reclaim" else "allocation"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await QuotaLedgerService(_repo(db)).post_transaction(
        enterprise_id=enterprise_id,
        transaction_type=transaction_type,
        event_code=event_code,
        quota_eq_amount=_amount(amount),
        idempotency_key=idempotency_key,
        source_quota_account_id=source_account_id,
        target_quota_account_id=target_account_id,
        request_id=request_id,
        operator_user_id=operator_user_id,
        actor_type=(
            QuotaTransactionActorType.USER if operator_user_id is not None else QuotaTransactionActorType.SYSTEM
        ),
        operation_reason=operation_reason,
        note=note,
    )


# 业务意图：创建项目唯一额度账户，并冻结其不可变的父账户关系。
async def create_project_account(
    db: AsyncSession,
    *,
    project: Project,
    source_account: QuotaAccount,
) -> QuotaAccount:
    """创建项目唯一额度账户，并冻结其不可变的父账户关系。"""
    # 调用 _repo 获取 repository，供后续业务分支继续处理。
    repository = _repo(db)
    # 项目账户只允许绑定首次确定的父账户；后续换来源必须创建新的业务链路，不能改写历史流向。
    existing = await repository.project_account(project.enterprise_id, project.id, lock=True)
    # 根据 existing is not None 选择对应业务分支。
    if existing is not None:
        # 已存在账户只能复用相同的冻结父账户，防止改写历史资金树。
        if existing.parent_quota_account_id != source_account.id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ProjectQuotaError("project_parent_immutable", "project quota account parent is immutable")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return existing
    # 调用 QuotaAccount 获取 account，供后续业务分支继续处理。
    account = QuotaAccount(
        enterprise_id=project.enterprise_id,
        code=f"project-{project.id}",
        name=f"{project.name} QUOTA-EQ",
        scope_type="project",
        subject_key=f"project:{project.id}",
        parent_quota_account_id=source_account.id,
        project_id=project.id,
        status="active",
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    repository.add(account)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await repository.flush()
    # 先创建投影再接受后续 allocation，确保账户余额有可更新的基线。
    await repository.projection(project.enterprise_id, account.id, create=True)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return account


# 业务意图：从合法资金源向项目账户分配额度，受项目生命周期和项目经理范围约束。
async def allocate_to_project(
    db: AsyncSession,
    *,
    user: Any,
    enterprise_id: int,
    project_id: int,
    source_account_id: int,
    amount: object,
    operation_reason: ResolvedOperationReason,
    note: str | None,
    idempotency_key: str,
) -> QuotaAccount:
    """从合法资金源向项目账户分配额度，受项目生命周期和项目经理范围约束。"""
    # 调用 _assert_enterprise 完成当前阶段的外部交互或状态处理。
    _assert_enterprise(user, enterprise_id)
    # 调用 _assert_full_quota_role 完成当前阶段的外部交互或状态处理。
    _assert_full_quota_role(user)
    # 调用 _project_for_update 获取 project，供后续业务分支继续处理。
    project = await _project_for_update(db, enterprise_id=enterprise_id, project_id=project_id)
    # planned/active 是唯一允许注入资金的项目阶段；项目经理权限再按项目归属收窄。
    if project.lifecycle not in {"planned", "active"}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError("project_not_open", "project is not accepting quota funding")
    # 调用 _account_for_update 获取 source，供后续业务分支继续处理。
    source = await _account_for_update(db, enterprise_id=enterprise_id, account_id=source_account_id)
    # 根据 getattr(user, 'role', None) == 'project_manager' and project.project_manager_id !… 选择对应业务分支。
    if getattr(user, "role", None) == "project_manager" and project.project_manager_id != getattr(user, "id", None):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError(
            "project_manager_scope_forbidden", "project manager can only fund owned projects", status_code=403
        )
    # 调用 create_project_account 获取 account，供后续业务分支继续处理。
    if user.role == "project_manager" and (source.scope_type != "project_manager" or source.user_id != user.id):
        raise ProjectQuotaError("project_manager_scope_forbidden", "funding requires your own account", status_code=403)
    account = await create_project_account(db, project=project, source_account=source)
    # 额度从已锁定的合法来源进入项目账户，幂等键由调用方绑定业务请求。
    await transfer_quota(
        db,
        enterprise_id=enterprise_id,
        source_account_id=source.id,
        target_account_id=account.id,
        amount=_amount(amount),
        event_code=QuotaTransactionEventCode.PROJECT_ALLOCATION,
        idempotency_key=idempotency_key,
        operator_user_id=getattr(user, "id", None),
        operation_reason=operation_reason,
        note=note,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return account


# 业务意图：按显式方向对项目额度执行正数加额或回收。
async def adjust_project_quota(
    db: AsyncSession,
    *,
    user: Any,
    enterprise_id: int,
    project_id: int,
    project_account_id: int,
    counterparty_account_id: int,
    direction: str,
    amount: object,
    operation_reason: ResolvedOperationReason,
    note: str | None,
    idempotency_key: str,
) -> Decimal:
    """按显式方向对项目额度执行正数加额或回收。"""
    # 调用 _assert_enterprise 完成当前阶段的外部交互或状态处理。
    _assert_enterprise(user, enterprise_id)
    # 调用 _assert_full_quota_role 完成当前阶段的外部交互或状态处理。
    _assert_full_quota_role(user)
    # 调用 _project_for_update 获取 project，供后续业务分支继续处理。
    project = await _project_for_update(db, enterprise_id=enterprise_id, project_id=project_id)
    # 根据 getattr(user, 'role', None) == 'project_manager' and project.project_manager_id !… 选择对应业务分支。
    if getattr(user, "role", None) == "project_manager" and project.project_manager_id != getattr(user, "id", None):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError(
            "project_manager_scope_forbidden", "project manager can only adjust owned projects", status_code=403
        )
    # 调用 _account_for_update 获取 account，供后续业务分支继续处理。
    account = await _account_for_update(db, enterprise_id=enterprise_id, account_id=project_account_id)
    # 根据 account.scope_type != 'project' or account.project_id != project_id 选择对应业务分支。
    if account.scope_type != "project" or account.project_id != project_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError("project_account_scope_invalid", "account does not belong to project")
    # 调用 _amount 获取 value，供后续业务分支继续处理。
    if project.lifecycle not in {"planned", "active"} or account.status != "active":
        raise ProjectQuotaError("project_not_open", "project is not accepting quota changes")
    if counterparty_account_id != account.parent_quota_account_id:
        raise ProjectQuotaError("project_parent_immutable", "project parent mismatch")
    if user.role == "project_manager":
        parent = await _account_for_update(db, enterprise_id=enterprise_id, account_id=counterparty_account_id)
        if parent.scope_type != "project_manager" or parent.user_id != user.id:
            raise ProjectQuotaError("project_manager_scope_forbidden", "not your funding account", status_code=403)
    value = _amount(amount)
    if direction == "credit":
        # credit 把资金从对手账户转入项目账户，返回正数表示项目净增加。
        await transfer_quota(
            db,
            enterprise_id=enterprise_id,
            source_account_id=counterparty_account_id,
            target_account_id=project_account_id,
            amount=value,
            event_code=QuotaTransactionEventCode.PROJECT_ADJUSTMENT_CREDIT,
            idempotency_key=idempotency_key,
            operator_user_id=getattr(user, "id", None),
            operation_reason=operation_reason,
            note=note,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value
    # 根据 direction == 'debit' 选择对应业务分支。
    if direction == "debit":
        # debit 使用 reclaim 方向从项目回收到指定对手账户，返回负数表示项目净减少。
        await transfer_quota(
            db,
            enterprise_id=enterprise_id,
            source_account_id=project_account_id,
            target_account_id=counterparty_account_id,
            amount=value,
            event_code=QuotaTransactionEventCode.PROJECT_ADJUSTMENT_DEBIT,
            entry_type="reclaim",
            idempotency_key=idempotency_key,
            operator_user_id=getattr(user, "id", None),
            operation_reason=operation_reason,
            note=note,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return -value
    # 显式终止当前流程并向上层传递可识别的错误。
    raise ProjectQuotaError("direction_invalid", "direction must be credit or debit", status_code=400)


# 业务意图：在项目账户下创建或复用部门版本账户，并按层级向部门分配额度。
async def allocate_project_to_department(
    db: AsyncSession,
    *,
    user: Any,
    enterprise_id: int,
    project_id: int,
    department_id: int,
    project_account_id: int,
    amount: object,
    operation_reason: ResolvedOperationReason,
    note: str | None,
    idempotency_key: str,
) -> ProjectDepartmentAllocation:
    """在项目账户下创建或复用部门版本账户，并按层级向部门分配额度。"""
    # 调用 _assert_enterprise 完成当前阶段的外部交互或状态处理。
    _assert_enterprise(user, enterprise_id)
    # 版本分配会改变项目下属资金树，只允许企业级资金管理角色执行。
    _assert_full_quota_role(user)
    # 调用 _project_for_update 获取 project，供后续业务分支继续处理。
    project = await _project_for_update(db, enterprise_id=enterprise_id, project_id=project_id)
    # 根据 project.lifecycle not in {'planned', 'active'} 选择对应业务分支。
    if user.role == "project_manager" and project.project_manager_id != user.id:
        raise ProjectQuotaError("project_manager_scope_forbidden", "not the manager of this project", status_code=403)
    if project.lifecycle not in {"planned", "active"}:
        raise ProjectQuotaError("project_not_open", "project is not accepting allocation")
    department = await _repo(db).department(enterprise_id, department_id, lock=True)
    if not department or department.status != "active":
        raise ProjectQuotaError("department_not_found", "project needs an active department", status_code=404)
    # 调用 _account_for_update 获取 project_account，供后续业务分支继续处理。
    project_account = await _account_for_update(db, enterprise_id=enterprise_id, account_id=project_account_id)
    # 根据 project_account.scope_type != 'project' or project_account.project_id != project_… 选择对应业务分支。
    if project_account.scope_type != "project" or project_account.project_id != project_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError("project_account_scope_invalid", "source account does not belong to project")
    # 调用 _repo 获取 repository，供后续业务分支继续处理。
    repository = _repo(db)
    # 调用 scalar 获取 existing，供后续业务分支继续处理。
    existing = await db.scalar(
        select(ProjectDepartmentAllocation).where(
            ProjectDepartmentAllocation.enterprise_id == enterprise_id,
            ProjectDepartmentAllocation.project_id == project_id,
            ProjectDepartmentAllocation.department_id == department_id,
            ProjectDepartmentAllocation.status.in_({"initializing", "active", "frozen"}),
        )
    )
    # 同一项目/部门只复用仍有效的 allocation 版本，历史版本不会被重新打开。
    if existing is None:
        # 调用 ProjectDepartmentAllocation 获取 existing，供后续业务分支继续处理。
        existing = ProjectDepartmentAllocation(
            enterprise_id=enterprise_id,
            project_id=project_id,
            department_id=department_id,
            allocation_version=1,
            status="initializing",
            valid_from=db_time(utc_now()),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        repository.add(existing)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await repository.flush()
    # 准备 is_initial，作为当前流程的中间状态或输出数据。
    if existing.status == "frozen":
        raise ProjectQuotaError("project_not_open", "department allocation is frozen")
    is_initial = existing.status == "initializing"
    # 首次拨款提交后状态变为 active；同键重试必须保留原事件类型，再由账本核对完整载荷。
    if not is_initial:
        # 异步调用完成后保留 previous，供 allocate_project_to_department 后续步骤使用
        previous = await repository.transaction_by_key(enterprise_id, idempotency_key, lock=True)
        # 保存 is_initial 的阶段状态，供 allocate_project_to_department 后续判断与输出复用
        is_initial = (
            previous is not None and previous.event_code == QuotaTransactionEventCode.PROJECT_DEPARTMENT_INITIAL
        )
    # 初始化版本使用专用事件码，复用 active/frozen 版本则记录普通分配事件。
    account = await repository.project_department_account(enterprise_id, existing.id, lock=True)
    # 根据 account is None 选择对应业务分支。
    if account is None:
        # 子账户与 allocation 一一对应，并固定项目账户为父节点。
        account = QuotaAccount(
            enterprise_id=enterprise_id,
            code=f"project-department-{existing.id}",
            name=f"project {project_id} / department {department_id} QUOTA-EQ",
            scope_type="project_department",
            subject_key=f"project_department:{existing.id}",
            parent_quota_account_id=project_account.id,
            project_department_allocation_id=existing.id,
            status="active",
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        repository.add(account)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await repository.flush()
        # 调用 projection 完成当前阶段的外部交互或状态处理。
        await repository.projection(enterprise_id, account.id, create=True)
    # 调用 transfer_quota 完成当前阶段的外部交互或状态处理。
    await transfer_quota(
        db,
        enterprise_id=enterprise_id,
        source_account_id=project_account.id,
        target_account_id=account.id,
        amount=_amount(amount),
        event_code=(
            QuotaTransactionEventCode.PROJECT_DEPARTMENT_INITIAL
            if is_initial
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else QuotaTransactionEventCode.PROJECT_DEPARTMENT_ALLOCATION
        ),
        idempotency_key=idempotency_key,
        operator_user_id=getattr(user, "id", None),
        operation_reason=operation_reason,
        note=note,
    )
    # 转账成功后才把初始化版本公开为 active，避免半成品分配被读取。
    existing.status = "active"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return existing


# 业务意图：将项目置为 closing 并记录结束时间，阻止后续普通资金操作。
async def activate_project(db: AsyncSession, *, user: User, enterprise_id: int, project_id: int) -> Project:
    """Make the planned project usable without transferring money or issuing keys."""
    from app.domains.platform.services.audit_service import AuditService

    _assert_enterprise(user, enterprise_id)
    if user.role not in {"admin", "enterprise_owner"}:
        raise ProjectQuotaError("capability_forbidden", "project activation requires owner permission", status_code=403)
    project = await _project_for_update(db, enterprise_id=enterprise_id, project_id=project_id)
    if project.lifecycle == "active":
        return project
    if project.lifecycle != "planned" or project.end_at is not None:
        raise ProjectQuotaError("project_not_open", "only planned projects can be activated")
    await require_project_manager(db, enterprise_id, project.project_manager_id)
    project.lifecycle = "active"
    project.start_at = db_time(utc_now())
    project.version += 1
    await AuditService.log(
        db,
        enterprise_id=enterprise_id,
        user_id=user.id,
        resource_type="project",
        resource_id=str(project.id),
        action="project.activate",
        comment="Activate project",
        detail={"lifecycle": "active", "version": project.version},
    )
    return project


async def start_project_closing(db: AsyncSession, *, user: Any, enterprise_id: int, project_id: int) -> Project:
    """将项目置为 closing 并记录结束时间，阻止后续普通资金操作。"""
    # 调用 _assert_enterprise 完成当前阶段的外部交互或状态处理。
    _assert_enterprise(user, enterprise_id)
    # 调用 _project_for_update 获取 project，供后续业务分支继续处理。
    project = await _project_for_update(db, enterprise_id=enterprise_id, project_id=project_id)
    # 项目经理只能关闭自己的项目；部门管理员没有项目终止能力。
    if getattr(user, "role", None) == "project_manager" and project.project_manager_id != getattr(user, "id", None):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError(
            "project_manager_scope_forbidden", "project manager can only close owned projects", status_code=403
        )
    # 根据 getattr(user, 'role', None) == 'department_admin' 选择对应业务分支。
    if getattr(user, "role", None) == "department_admin":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError("capability_forbidden", "department admin cannot close projects", status_code=403)
    # 根据 project.lifecycle in {'completed', 'cancelled', 'archived'} 选择对应业务分支。
    if project.lifecycle in {"completed", "cancelled", "archived"}:
        # 已经终止的项目按幂等操作返回，不重复覆盖结束时间。
        return project
    # 准备 project.lifecycle，作为当前流程的中间状态或输出数据。
    project.lifecycle = "closing"
    project.end_at = project.end_at or db_time(utc_now())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return project


# 业务意图：为已完成的前置项目构造更换负责人的继任项目。
def build_successor_project(
    predecessor: Project,
    *,
    code: str,
    name: str,
    project_manager_id: int,
    description: str | None = None,
) -> Project:
    """为已完成的前置项目构造更换负责人的继任项目。"""
    # 更换项目经理必须切断旧项目的运行态，继任项目从 planned 重新开始。
    if predecessor.lifecycle != "completed":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError(
            "project_successor_requires_closed_predecessor",
            "active projects cannot change manager; close the predecessor first",
        )
    # 根据 predecessor.project_manager_id == project_manager_id 选择对应业务分支。
    if predecessor.project_manager_id == project_manager_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError(
            "project_successor_manager_unchanged",
            "successor project must use the approved new project manager",
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Project(
        enterprise_id=predecessor.enterprise_id,
        code=code,
        name=name,
        project_manager_id=project_manager_id,
        predecessor_project_id=predecessor.id,
        lifecycle="planned",
        start_at=None,
        description=description,
    )


# 业务意图：校验权限后持久化继任项目，保留前置项目链路。
async def create_successor_project(
    db: AsyncSession,
    *,
    user: Any,
    enterprise_id: int,
    predecessor_project_id: int,
    code: str,
    name: str,
    project_manager_id: int,
    description: str | None = None,
) -> Project:
    """校验权限后持久化继任项目，保留前置项目链路。"""
    # 调用 _assert_enterprise 完成当前阶段的外部交互或状态处理。
    _assert_enterprise(user, enterprise_id)
    # 继任项目会建立新的管理边界，只允许企业级角色创建。
    if getattr(user, "role", None) not in {"admin", "enterprise_owner", "finance_admin"}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError("capability_forbidden", "user cannot create a successor project", status_code=403)
    # 调用 _project_for_update 获取 predecessor，供后续业务分支继续处理。
    predecessor = await _project_for_update(db, enterprise_id=enterprise_id, project_id=predecessor_project_id)
    # 调用 require_project_manager 完成当前阶段的外部交互或状态处理。
    await require_project_manager(db, enterprise_id, project_manager_id)
    # 调用 build_successor_project 获取 successor，供后续业务分支继续处理。
    successor = build_successor_project(
        predecessor,
        code=code,
        name=name,
        project_manager_id=project_manager_id,
        description=description,
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(successor)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return successor


# 业务意图：排空 Key、部门子账户和项目账户的可用余额，按幂等键完成项目回收。
async def close_project(
    db: AsyncSession,
    *,
    user: Any,
    enterprise_id: int,
    project_id: int,
    idempotency_key: str,
    operation_reason: ResolvedOperationReason,
    note: str | None,
) -> ProjectQuotaClosure:
    """排空 Key、部门子账户和项目账户的可用余额，按幂等键完成项目回收。"""
    # 调用 _assert_enterprise 完成当前阶段的外部交互或状态处理。
    _assert_enterprise(user, enterprise_id)
    _assert_full_quota_role(user)
    project = await _project_for_update(db, enterprise_id=enterprise_id, project_id=project_id)
    # 根据 getattr(user, 'role', None) == 'project_manager' and project.project_manager_id !… 选择对应业务分支。
    if getattr(user, "role", None) == "project_manager" and project.project_manager_id != getattr(user, "id", None):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError(
            "project_manager_scope_forbidden", "project manager can only close owned projects", status_code=403
        )
    # 调用 _repo 获取 repository，供后续业务分支继续处理。
    repository = _repo(db)
    # 调用 project_account 获取 project_account，供后续业务分支继续处理。
    project_account = await repository.project_account(enterprise_id, project_id, lock=True)
    # 根据 project_account is None 选择对应业务分支。
    if project_account is None:
        # The project lock also serializes first funding. Foreign keys require real account IDs on
        # the closure, so create a zero-balance account, never a credit, transfer or synthetic refund.
        from app.domains.accounting.models import GatewayRequest, UsageRecord

        if project.lifecycle not in {"planned", "active", "closing"}:
            raise ProjectQuotaError("project_not_open", "project is not open")
        for model in (ProjectDepartmentAllocation, AccessKey, ProjectQuotaClosure, GatewayRequest, UsageRecord):
            if (
                await db.scalar(
                    select(model.id)
                    .where(
                        model.enterprise_id == enterprise_id,
                        model.project_id == project_id,
                    )
                    .limit(1)
                )
                is not None
            ):
                raise ProjectQuotaError("project_quota_account_missing", "project activity requires a valid account")
        parent = await repository.enterprise_account(enterprise_id, lock=True)
        if parent is None:
            raise ProjectQuotaError("project_parent_missing", "enterprise account is missing")
        project_account = await create_project_account(db, project=project, source_account=parent)
    # 根据 project_account.parent_quota_account_id is None 选择对应业务分支。
    if project_account.parent_quota_account_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProjectQuotaError("project_parent_missing", "project parent is not frozen")
    # 调用 payload_hash 获取 close_payload_hash，供后续业务分支继续处理。
    close_payload_hash = payload_hash(
        {
            "enterprise_id": enterprise_id,
            "project_id": project_id,
            "operation_reason_id": operation_reason.id,
            "operation_reason_scene": operation_reason.scene.value,
            "note": note,
        }
    )
    # 关闭请求按 project_id 唯一化，payload 摘要用于区分同键重试与参数冲突。
    closure = await db.scalar(
        select(ProjectQuotaClosure)
        .where(
            ProjectQuotaClosure.enterprise_id == enterprise_id,
            ProjectQuotaClosure.project_id == project_id,
        )
        .with_for_update()
    )
    # 根据 closure is not None 选择对应业务分支。
    if closure is not None:
        # 项目关闭按 project_id 只有一条记录；相同幂等键复用进度，不同键视为请求冲突。
        if closure.idempotency_key != idempotency_key or closure.payload_hash != close_payload_hash:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ProjectQuotaError("idempotency_conflict", "project close payload changed")
        # 根据 closure.status == 'completed' 选择对应业务分支。
        if closure.status == "completed":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return closure
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 首次关闭创建 draining 记录，后续步骤可在同一记录上恢复进度。
        closure = ProjectQuotaClosure(
            enterprise_id=enterprise_id,
            project_id=project_id,
            project_quota_account_id=project_account.id,
            target_parent_quota_account_id=project_account.parent_quota_account_id,
            status="pending",
            operator_user_id=getattr(user, "id", None) or 0,
            idempotency_key=idempotency_key,
            payload_hash=close_payload_hash,
            operation_reason_id=operation_reason.id,
            operation_reason_scene=operation_reason.scene.value,
            note=note,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        repository.add(closure)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await repository.flush()
    # 准备 project.lifecycle，作为当前流程的中间状态或输出数据。
    project.lifecycle = "closing"
    # 准备 closure.status，作为当前流程的中间状态或输出数据。
    closure.status = "draining"
    # 准备 closure.started_at，作为当前流程的中间状态或输出数据。
    closure.started_at = closure.started_at or db_time(utc_now())

    # 调用 list 获取 key_rows，供后续业务分支继续处理。
    key_rows = list(
        (
            await db.execute(
                select(AccessKey)
                .where(
                    AccessKey.enterprise_id == enterprise_id,
                    AccessKey.project_id == project_id,
                    AccessKey.status.in_({"active", "disabled", "revoking", "pending_claim"}),
                )
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    # 调用 AccessKeyLifecycleService 获取 key_service，供后续业务分支继续处理。
    key_service = AccessKeyLifecycleService(repository)
    # 关闭顺序先吊销 Key；未完成供应商尝试会阻止继续回收，避免把未知责任当成可用余额。
    for key in key_rows:
        # 每个 Key 都必须先完成排空/退款，任何未知上游责任都会中断项目回收。
        if key.status in {"active", "disabled", "revoking", "pending_claim"}:
            # 调用 revoke 完成当前阶段的外部交互或状态处理。
            await key_service.revoke(
                principal=GovernancePrincipal(enterprise_id, user.id, user.role, getattr(user, "department_id", None)),
                key_id=key.id,
                closing_project=project,
                reason=AccessKeyTerminalReason.PROJECT_CLOSE.value,
            )

    # 调用 list 获取 department_accounts，供后续业务分支继续处理。
    department_accounts = list(
        (
            await db.execute(
                select(QuotaAccount)
                .where(
                    QuotaAccount.enterprise_id == enterprise_id,
                    QuotaAccount.project_department_allocation_id.in_(
                        select(ProjectDepartmentAllocation.id).where(
                            ProjectDepartmentAllocation.enterprise_id == enterprise_id,
                            ProjectDepartmentAllocation.project_id == project_id,
                        )
                    ),
                    QuotaAccount.status == "active",
                )
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    # 遍历 department_accounts，逐项执行当前集合的处理逻辑。
    for account in department_accounts:
        # 只回收部门账户的 available，reserved 仍由预留责任和后续结算处理。
        projection = await repository.projection(enterprise_id, account.id, lock=True, create=True)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert projection is not None
        # 调用 max 获取 amount，供后续业务分支继续处理。
        if projection.reserved_quota_eq or projection.overdrawn or projection.available_quota_eq < ZERO:
            raise ProjectQuotaError("project_balance_unsettled", "department still has outstanding liabilities")
        amount = projection.available_quota_eq
        # 根据 amount > ZERO 选择对应业务分支。
        if amount > ZERO:
            # 部门账户只回收可用余额；仍冻结的部分保留为责任，不得通过关闭流程强行释放。
            tx = await transfer_quota(
                db,
                enterprise_id=enterprise_id,
                source_account_id=account.id,
                target_account_id=project_account.id,
                amount=amount,
                entry_type="reclaim",
                idempotency_key=f"project-close:{closure.id}:department:{account.id}",
                operator_user_id=getattr(user, "id", None),
                event_code=QuotaTransactionEventCode.PROJECT_DEPARTMENT_RECLAIM,
                operation_reason=operation_reason,
                note=note,
            )
            # 调用 ProjectQuotaClosureLine 获取 line，供后续业务分支继续处理。
            line = ProjectQuotaClosureLine(
                enterprise_id=enterprise_id,
                closure_id=closure.id,
                source_quota_account_id=account.id,
                target_quota_account_id=project_account.id,
                source_available_quota_eq=amount,
                returned_quota_eq=amount,
                settled_quota_eq=projection.debited_quota_eq,
                reserved_quota_eq=projection.reserved_quota_eq,
                reclaim_transaction_id=tx.id,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            repository.add(line)
            # 准备 account.status，作为当前流程的中间状态或输出数据。
        account.status = "closed"
    # 调用 projection 获取 project_projection，供后续业务分支继续处理。
    project_projection = await repository.projection(enterprise_id, project_account.id, lock=True, create=True)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert project_projection is not None
    # 调用 max 获取 project_amount，供后续业务分支继续处理。
    if (
        project_projection.reserved_quota_eq
        or project_projection.overdrawn
        or project_projection.available_quota_eq < ZERO
    ):
        raise ProjectQuotaError("project_balance_unsettled", "project still has outstanding liabilities")
    project_amount = project_projection.available_quota_eq
    # 根据 project_amount > ZERO 选择对应业务分支。
    if project_amount > ZERO:
        # 部门回收到项目后，项目账户的可用余额再沿冻结父链回收，禁止跨层直接转移。
        await transfer_quota(
            db,
            enterprise_id=enterprise_id,
            source_account_id=project_account.id,
            target_account_id=project_account.parent_quota_account_id,
            amount=project_amount,
            entry_type="reclaim",
            idempotency_key=f"project-close:{closure.id}:project",
            operator_user_id=getattr(user, "id", None),
            event_code=QuotaTransactionEventCode.PROJECT_RECLAIM,
            operation_reason=operation_reason,
            note=note,
        )
    # 准备 project_account.status，作为当前流程的中间状态或输出数据。
    project_account.status = "closed"
    # 关闭记录保留历史资金事实，账户和项目进入终态后不再接收新的额度写入。
    project.lifecycle = "completed"
    # 准备 project.end_at，作为当前流程的中间状态或输出数据。
    project.end_at = project.end_at or db_time(utc_now())
    # 准备 closure.status，作为当前流程的中间状态或输出数据。
    closure.status = "completed"
    # 调用 db_time 获取 closure.completed_at，供后续业务分支继续处理。
    closure.completed_at = db_time(utc_now())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return closure


# 业务意图：吊销外部下线 Key 并返回其已归还父账户的额度金额。
async def reclaim_access_key(db: AsyncSession, *, key: AccessKey, idempotency_key: str) -> Decimal:
    """吊销外部下线 Key 并返回其已归还父账户的额度金额。"""
    # 已通过 OA 签名和租户校验的事件以系统身份回收，避免伪装为缺少用户 ID 的管理员。
    principal = GovernancePrincipal(enterprise_id=key.enterprise_id, user_id=None, role="system")
    # 调用 _repo 获取 repository，供后续业务分支继续处理。
    repository = _repo(db)
    # 缺少签发来源是数据错误，尤其不能把 pending_claim 的空回收当成成功。
    issuance = await repository.key_issuance(key.enterprise_id, key.id, lock=True)
    # 用 issuance 守住此处前置约束，不满足合法路径时立即拒绝继续
    if issuance is None:
        # 终止 reclaim_access_key 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("access_key_issuance_missing", "access-key issuance audit row is missing")
    # 统一生命周期负责排空、取消签发和一次性退款；专用排空结果直接交给调用边界。
    service = AccessKeyLifecycleService(repository)
    # 调用 revoke 完成当前阶段的外部交互或状态处理。
    await service.revoke(
        principal=principal,
        key_id=key.id,
        reason=AccessKeyTerminalReason.EXTERNAL_OFFBOARD.value,
        refund_idempotency_key=idempotency_key,
    )
    # 生命周期已更新同一会话中的签发记录，读取其唯一的归还交易。
    # 准备 transaction，作为当前流程的中间状态或输出数据。
    transaction = (
        await repository.transaction(key.enterprise_id, issuance.return_transaction_id)
        if issuance.return_transaction_id
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return transaction.quota_eq_amount if transaction is not None else ZERO


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ProjectQuotaError",
    "adjust_project_quota",
    "allocate_project_to_department",
    "allocate_to_project",
    "build_successor_project",
    "close_project",
    "create_project_account",
    "create_successor_project",
    "reclaim_access_key",
    "start_project_closing",
    "transfer_quota",
]
