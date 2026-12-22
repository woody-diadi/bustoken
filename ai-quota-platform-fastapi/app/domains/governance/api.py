"""Governance management API for QUOTA-EQ accounts, keys, cycles, and projects."""

# 模块说明：实现 api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 api 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 datetime, timedelta 依赖，使 api 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 api 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 api 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.api_response，避免在本模块复制其规则
from app.core.api_response import error_response as build_error_response

# 复用共享边界 app.core.api_response，避免在本模块复制其规则
from app.core.api_response import response as build_response

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import _current_language

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# Internal calendars are resolved by the owner, never by individual rule forms.
from app.domains.business_time import inherited_timezone

# 复用共享边界 app.domains.governance.account_initialization，避免在本模块复制其规则
from app.domains.governance.account_initialization import (
    QuotaAccountInitializationService,
)

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    ISSUANCE_RULE_VERSION,
    GovernanceError,
    GovernancePrincipal,
    OperationReasonScene,
    QuotaGrantKind,
    QuotaTransactionActorType,
    QuotaTransactionEventCode,
    as_utc,
    db_time,
)

# Close freezes discovery before entering the shared account-first cycle transaction.
from app.domains.governance.cycle_locks import discover_cycle, lock_cycle_accounts, lock_cycle_rows

# 专用排空结果仅供撤销端点保留已生效的禁用状态，其他治理异常仍回滚。
from app.domains.governance.key_lifecycle import AccessKeyLifecycleService, AccessKeyRevocationDraining

# 复用共享边界 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKey,
    AccessKeyIssuance,
    Department,
    OperationReasonCode,
    Project,
    ProjectDepartmentAllocation,
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaCycle,
    QuotaCyclePolicy,
    QuotaCycleWaitingRequest,
    QuotaTransaction,
)

# 复用共享边界 app.domains.governance.operation_reason_service，避免在本模块复制其规则
from app.domains.governance.operation_reason_service import OperationReasonService

# 复用共享边界 app.domains.governance.project_quota，避免在本模块复制其规则
from app.domains.governance.project_quota import (
    activate_project,
    adjust_project_quota,
    allocate_project_to_department,
    allocate_to_project,
    close_project,
    create_successor_project,
    require_project_manager,
    start_project_closing,
)

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用共享边界 app.domains.governance.reset_runtime，避免在本模块复制其规则
from app.domains.governance.reset_runtime import close_cycle, validate_cycle_policy

# 复用共享边界 app.domains.governance.schemas，避免在本模块复制其规则
from app.domains.governance.schemas import (
    ProjectCloseRequest,
    ProjectDepartmentAllocationRequest,
    ProjectQuotaAdjustmentRequest,
    ProjectQuotaAllocationRequest,
    QuotaAdjustmentRequest,
    QuotaAllocationRequest,
    QuotaGrantRequest,
    QuotaReclaimRequest,
)

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import public_columns

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# 复用共享边界 app.utils.pagination，避免在本模块复制其规则
from app.utils.pagination import page_payload as _page

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value as serialize_json

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import parse_api_datetime

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now as _utc_now


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["Governance"])


# 业务意图：Preserve the governance API's existing Decimal, timestamp and container format.
def _json_value(value: Any) -> Any:
    """Preserve the governance API's existing Decimal, timestamp and container format."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return serialize_json(
        value,
        decimal_format=".12f",
        datetime_format="%Y-%m-%dT%H:%M:%S.%fZ",
        time_iso=False,
        sequence_types=(list, tuple, set),
    )


# 业务意图：Export loaded public columns without implicit ORM I/O.
def _public(model: Any, *, hidden: set[str] | None = None) -> dict[str, Any]:
    """Export loaded public columns without implicit ORM I/O."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return public_columns(model, serializer=_json_value, hidden=hidden)


# 业务意图：读取请求链路 ID，缺失时使用治理 API 的稳定兜底值。
def _trace_id(request: Request) -> str:
    """读取请求链路 ID，缺失时使用治理 API 的稳定兜底值。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return str(getattr(request.state, "trace_id", "")) or "governance"


# 业务意图：Preserve governance's header-only trace identifier and fixed-scale amounts.
def _response(request: Request, data: Any, *, status_code: int = 200) -> JSONResponse:
    """Preserve governance's header-only trace identifier and fixed-scale amounts."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return build_response(
        request,
        data,
        status_code=status_code,
        serializer=_json_value,
        trace_id=_trace_id(request),
        include_request_id=False,
    )


# 业务意图：按当前请求语言翻译治理错误，缺少 locale 时保留原始消息。
def _localized_error_message(
    error_code: str,
    fallback: str,
    details: Mapping[str, Any] | None = None,
) -> str:
    """按当前请求语言翻译治理错误，缺少 locale 时保留原始消息。"""
    # 调用 upper 获取 key，供后续业务分支继续处理。
    key = error_code.upper()
    # 调用 get_message 获取 translated，供后续业务分支继续处理。
    translated = get_message(key=key, lang=_current_language.get(None), **dict(details or {}))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return fallback if translated == key or "{" in translated or "}" in translated else translated


# 业务意图：把治理业务错误转换为统一错误响应，并保留重试语义和详情。
def _error(
    request: Request, exc: GovernanceError | str, message: str | None = None, status_code: int | None = None
) -> JSONResponse:
    """把治理业务错误转换为统一错误响应，并保留重试语义和详情。"""
    # 根据 isinstance(exc, GovernanceError) 选择对应业务分支。
    if isinstance(exc, GovernanceError):
        # 业务异常携带稳定 code、HTTP 状态和 retryable；普通异常调用方显式提供这些兜底值。
        error_code = exc.code
        # 准备 detail，作为当前流程的中间状态或输出数据。
        detail = exc.details
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = exc.status_code
        # 准备 retryable，作为当前流程的中间状态或输出数据。
        retryable = exc.retryable
        # 调用 _localized_error_message 获取 text，供后续业务分支继续处理。
        text = _localized_error_message(error_code, exc.message, exc.details)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 error_code，作为当前流程的中间状态或输出数据。
        error_code = exc
        # 准备 detail，作为当前流程的中间状态或输出数据。
        detail = {}
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = status_code or 400
        # 准备 retryable，作为当前流程的中间状态或输出数据。
        retryable = status in {429, 503}
        # 调用 _localized_error_message 获取 text，供后续业务分支继续处理。
        text = _localized_error_message(error_code, message or exc)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return build_error_response(
        request,
        error_code,
        text,
        status_code=status,
        details=detail,
        retryable=retryable,
        serializer=_json_value,
        trace_id=_trace_id(request),
        include_request_id=False,
    )


# 业务意图：将认证用户映射为治理服务使用的租户主体。
def _principal(user: User, enterprise_id: int) -> GovernancePrincipal:
    """将认证用户映射为治理服务使用的租户主体。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return GovernancePrincipal(
        enterprise_id=enterprise_id,
        user_id=getattr(user, "id", None),
        role=getattr(user, "role", "employee"),
        department_id=getattr(user, "department_id", None),
    )


# 业务意图：解析并校验请求企业范围，防止普通用户跨租户访问。
def _enterprise_id(user: User, requested: int | None) -> int:
    """解析并校验请求企业范围，防止普通用户跨租户访问。"""
    # 准备 own，作为当前流程的中间状态或输出数据。
    own = user.enterprise_id
    # admin 可在运维请求中指定企业，普通用户只能使用认证主体所属企业。
    if user.role == "admin" and requested:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return requested
    # 根据 own is None 选择对应业务分支。
    if own is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("enterprise_scope_required", "enterprise scope is required", status_code=400)
    # 根据 requested is not None and requested != own 选择对应业务分支。
    if requested is not None and requested != own:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("enterprise_scope_forbidden", "enterprise is outside current scope", status_code=403)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return own


# 业务意图：校验当前用户是否属于路由允许的治理角色集合。
def _require_role(user: User, roles: set[str]) -> None:
    """校验当前用户是否属于路由允许的治理角色集合。"""
    # 根据 getattr(user, 'role', None) not in roles 选择对应业务分支。
    if getattr(user, "role", None) not in roles:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("capability_forbidden", "user lacks the required governance capability", status_code=403)


# 业务意图：构造部门管理员可见的部门 Key 和项目部门 Key 条件。
def _department_access_key_condition(enterprise_id: int, department_id: int):
    """构造部门管理员可见的部门 Key 和项目部门 Key 条件。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return or_(
        and_(
            AccessKey.enterprise_id == enterprise_id,
            AccessKey.scope_type == "department",
            AccessKey.department_id == department_id,
        ),
        and_(
            AccessKey.enterprise_id == enterprise_id,
            AccessKey.scope_type == "project",
            AccessKey.project_department_allocation_id.in_(
                select(ProjectDepartmentAllocation.id).where(
                    ProjectDepartmentAllocation.enterprise_id == enterprise_id,
                    ProjectDepartmentAllocation.department_id == department_id,
                )
            ),
        ),
    )


# 业务意图：构造部门范围内部门、项目部门和 Key 额度账户的可见条件。
def _department_quota_account_condition(enterprise_id: int, department_id: int):
    """构造部门范围内部门、项目部门和 Key 额度账户的可见条件。"""
    # 调用 where 获取 allocation_ids，供后续业务分支继续处理。
    allocation_ids = select(ProjectDepartmentAllocation.id).where(
        ProjectDepartmentAllocation.enterprise_id == enterprise_id,
        ProjectDepartmentAllocation.department_id == department_id,
    )
    # 调用 where 获取 key_ids，供后续业务分支继续处理。
    key_ids = select(AccessKey.id).where(_department_access_key_condition(enterprise_id, department_id))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return or_(
        and_(QuotaAccount.scope_type == "department", QuotaAccount.department_id == department_id),
        and_(
            QuotaAccount.scope_type == "project_department",
            QuotaAccount.project_department_allocation_id.in_(allocation_ids),
        ),
        and_(QuotaAccount.scope_type == "access_key", QuotaAccount.access_key_id.in_(key_ids)),
    )


# 业务意图：构造项目范围内项目、部门分配和项目 Key 额度账户的可见条件。
def _project_quota_account_condition(enterprise_id: int, project_id: int):
    """构造项目范围内项目、部门分配和项目 Key 额度账户的可见条件。"""
    # 调用 where 获取 allocation_ids，供后续业务分支继续处理。
    allocation_ids = select(ProjectDepartmentAllocation.id).where(
        ProjectDepartmentAllocation.enterprise_id == enterprise_id,
        ProjectDepartmentAllocation.project_id == project_id,
    )
    # 调用 where 获取 key_ids，供后续业务分支继续处理。
    key_ids = select(AccessKey.id).where(
        AccessKey.enterprise_id == enterprise_id,
        AccessKey.scope_type == "project",
        AccessKey.project_id == project_id,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return or_(
        and_(QuotaAccount.scope_type == "project", QuotaAccount.project_id == project_id),
        and_(
            QuotaAccount.scope_type == "project_department",
            QuotaAccount.project_department_allocation_id.in_(allocation_ids),
        ),
        and_(QuotaAccount.scope_type == "access_key", QuotaAccount.access_key_id.in_(key_ids)),
    )


# 业务意图：按用户角色计算其可见的额度账户范围。
def _subject_quota_account_condition(user: User, enterprise_id: int):
    """按用户角色计算其可见的额度账户范围。"""
    # 调用 getattr 获取 role，供后续业务分支继续处理。
    role = getattr(user, "role", None)
    # 根据 role == 'department_admin' 选择对应业务分支。
    if role == "department_admin":
        # 部门管理员可见本部门账户、项目部门账户及其 Key 子账户。
        department_id = getattr(user, "department_id", None)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            _department_quota_account_condition(enterprise_id, department_id)
            if department_id is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else QuotaAccount.id == -1
        )
    # 根据 role == 'project_manager' 选择对应业务分支。
    if role == "project_manager":
        # 项目经理范围由本人管理的项目向下展开，不包含其他项目的企业级账户。
        project_ids = select(Project.id).where(
            Project.enterprise_id == enterprise_id,
            Project.project_manager_id == getattr(user, "id", None),
        )
        # 调用 where 获取 allocation_ids，供后续业务分支继续处理。
        allocation_ids = select(ProjectDepartmentAllocation.id).where(
            ProjectDepartmentAllocation.enterprise_id == enterprise_id,
            ProjectDepartmentAllocation.project_id.in_(project_ids),
        )
        # 调用 where 获取 key_ids，供后续业务分支继续处理。
        key_ids = select(AccessKey.id).where(
            AccessKey.enterprise_id == enterprise_id,
            AccessKey.scope_type == "project",
            AccessKey.project_id.in_(project_ids),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return or_(
            and_(
                QuotaAccount.scope_type == "project_manager",
                QuotaAccount.user_id == getattr(user, "id", None),
            ),
            and_(QuotaAccount.scope_type == "project", QuotaAccount.project_id.in_(project_ids)),
            and_(
                QuotaAccount.scope_type == "project_department",
                QuotaAccount.project_department_allocation_id.in_(allocation_ids),
            ),
            and_(QuotaAccount.scope_type == "access_key", QuotaAccount.access_key_id.in_(key_ids)),
        )
    # 根据 role == 'employee' 选择对应业务分支。
    if role == "employee":
        # 普通员工只读取自己持有 Key 的专属账户。
        key_ids = select(AccessKey.id).where(
            AccessKey.enterprise_id == enterprise_id,
            AccessKey.owner_user_id == getattr(user, "id", None),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return and_(QuotaAccount.scope_type == "access_key", QuotaAccount.access_key_id.in_(key_ids))
    # 根据 role in {'admin', 'enterprise_owner', 'finance_admin'} 选择对应业务分支。
    if role in {"admin", "enterprise_owner", "finance_admin"}:
        # 企业级角色已经通过 enterprise_id 限定租户，可查看租户内全部账户。
        return None
    # 未知角色命中空条件，默认拒绝而不是扩大可见范围。
    return QuotaAccount.id == -1


# 业务意图：返回当前主体可见的租户内额度账户 ID 子查询。
def _visible_quota_account_ids(user: User, enterprise_id: int):
    """返回当前主体可见的租户内额度账户 ID 子查询。"""
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [QuotaAccount.enterprise_id == enterprise_id]
    # 调用 _subject_quota_account_condition 获取 subject_condition，供后续业务分支继续处理。
    subject_condition = _subject_quota_account_condition(user, enterprise_id)
    # 根据 subject_condition is not None 选择对应业务分支。
    if subject_condition is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(subject_condition)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return select(QuotaAccount.id).where(*conditions)


# 业务意图：按项目经理或部门管理员角色构造项目列表过滤条件。
def _project_visibility_condition(user: User, enterprise_id: int):
    """按项目经理或部门管理员角色构造项目列表过滤条件。"""
    # 调用 getattr 获取 role，供后续业务分支继续处理。
    role = getattr(user, "role", None)
    # 根据 role == 'project_manager' 选择对应业务分支。
    if role == "project_manager":
        # 项目经理只可读取自己负责的项目。
        return Project.project_manager_id == getattr(user, "id", None)
    # 根据 role == 'department_admin' 选择对应业务分支。
    if role == "department_admin":
        # 部门管理员通过有效分配关系看到本部门参与的项目。
        department_id = getattr(user, "department_id", None)
        # 根据 department_id is None 选择对应业务分支。
        if department_id is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return Project.id == -1
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Project.id.in_(
            select(ProjectDepartmentAllocation.project_id).where(
                ProjectDepartmentAllocation.enterprise_id == enterprise_id,
                ProjectDepartmentAllocation.department_id == department_id,
            )
        )
    # 根据 role not in {'admin', 'enterprise_owner', 'finance_admin'} 选择对应业务分支。
    if role not in {"admin", "enterprise_owner", "finance_admin"}:
        # 其他角色不具备项目列表可见性。
        return Project.id == -1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：判断角色是否可以读取访问 Key 的非秘密记录。
def _can_read_access_key_records(user: User) -> bool:
    """判断角色是否可以读取访问 Key 的非秘密记录。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return getattr(user, "role", None) in {
        "admin",
        "enterprise_owner",
        "department_admin",
        "employee",
    }


# 业务意图：从 Idempotency-Key 请求头或请求体读取并校验幂等键。
def _idempotency(header: str | None, body: dict[str, Any]) -> str:
    """从 Idempotency-Key 请求头或请求体读取并校验幂等键。"""
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = header or body.get("idempotency_key")
    # Header 优先于 body，且长度约束与 ledger 持久化字段保持一致。
    if not isinstance(value, str) or not 1 <= len(value) <= 128:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("idempotency_key_required", "Idempotency-Key header is required", status_code=400)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：提交治理 API 当前事务，并 refresh 需要回读服务端生成列的实例。
async def _commit(db: AsyncSession, *instances: Any) -> None:
    """提交治理 API 当前事务，并 refresh 需要回读服务端生成列的实例。"""
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # commit 后 refresh 只针对调用方需要返回的模型，避免无谓加载关联对象。
    for instance in instances:
        # 根据 instance is not None 选择对应业务分支。
        if instance is not None:
            # 调用 refresh 完成当前阶段的外部交互或状态处理。
            await db.refresh(instance)


# 业务意图：分页查询当前主体可见的额度账户，并支持状态、范围和低余额筛选。
@router.get("/quota-accounts")
async def list_quota_accounts(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    scope_type: str | None = Query(None),
    status: str | None = Query(None),
    keyword: str = Query(""),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    department_id: int | None = None,
    project_id: int | None = None,
    owner_user_id: int | None = None,
    access_key_id: int | None = None,
    has_cycle_policy: bool | None = None,
    low_balance: bool | None = None,
) -> JSONResponse:
    """分页查询当前主体可见的额度账户，并支持状态、范围和低余额筛选。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [QuotaAccount.enterprise_id == owner]
        # 调用 _subject_quota_account_condition 获取 subject_condition，供后续业务分支继续处理。
        subject_condition = _subject_quota_account_condition(current_user, owner)
        # 所有可选筛选都叠加在租户和角色条件之上，不能替换安全边界。
        if subject_condition is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(subject_condition)
        # 根据 scope_type 选择对应业务分支。
        if scope_type:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(QuotaAccount.scope_type == scope_type)
        # 根据 status 选择对应业务分支。
        if status:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(QuotaAccount.status == status)
        # 根据 department_id 选择对应业务分支。
        if department_id:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(_department_quota_account_condition(owner, department_id))
        # 根据 project_id 选择对应业务分支。
        if project_id:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(_project_quota_account_condition(owner, project_id))
        # 根据 owner_user_id 选择对应业务分支。
        if owner_user_id:
            # 调用 where 获取 owned_key_ids，供后续业务分支继续处理。
            owned_key_ids = select(AccessKey.id).where(
                AccessKey.enterprise_id == owner,
                AccessKey.owner_user_id == owner_user_id,
            )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(
                or_(
                    QuotaAccount.user_id == owner_user_id,
                    and_(
                        QuotaAccount.scope_type == "access_key",
                        QuotaAccount.access_key_id.in_(owned_key_ids),
                    ),
                )
            )
        # 根据 access_key_id 选择对应业务分支。
        if access_key_id:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(QuotaAccount.access_key_id == access_key_id)
        # 根据 has_cycle_policy is not None 选择对应业务分支。
        if has_cycle_policy is not None:
            # has_cycle_policy 通过相关子查询区分已配置周期策略的账户。
            policy_account_ids = select(QuotaCyclePolicy.quota_account_id).where(
                QuotaCyclePolicy.enterprise_id == owner
            )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(
                QuotaAccount.id.in_(policy_account_ids)
                if has_cycle_policy
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else QuotaAccount.id.not_in(policy_account_ids)
            )
        # 根据 low_balance 选择对应业务分支。
        if low_balance:
            # 低余额同时覆盖透支和低于 warning threshold 的账户。
            low_balance_ids = select(QuotaBalanceProjection.quota_account_id).where(
                QuotaBalanceProjection.enterprise_id == owner,
                QuotaBalanceProjection.quota_account_id == QuotaAccount.id,
                or_(
                    QuotaBalanceProjection.overdrawn.is_(True),
                    and_(
                        QuotaBalanceProjection.credited_quota_eq > 0,
                        QuotaBalanceProjection.available_quota_eq
                        <= QuotaBalanceProjection.credited_quota_eq
                        * (Decimal("1") - QuotaAccount.warning_threshold_ratio),
                    ),
                ),
            )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(QuotaAccount.id.in_(low_balance_ids))
        # 根据 keyword.strip() 选择对应业务分支。
        if keyword.strip():
            # 准备 pattern，作为当前流程的中间状态或输出数据。
            pattern = f"%{keyword.strip()}%"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(or_(QuotaAccount.code.ilike(pattern), QuotaAccount.name.ilike(pattern)))
        # 准备 total，作为当前流程的中间状态或输出数据。
        total = await db.scalar(select(func.count()).select_from(QuotaAccount).where(*conditions)) or 0
        # 总数查询使用同一组条件，保证分页元数据与列表结果一致。
        rows = list(
            (
                await db.execute(
                    select(QuotaAccount)
                    .where(*conditions)
                    .order_by(QuotaAccount.id)
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _page([_public(row) for row in rows], page=page, per_page=per_page, total=int(total)))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：查询单个可见额度账户及其余额投影。
@router.get("/quota-accounts/{account_id}/balance")
async def quota_account_balance(
    account_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """查询单个可见额度账户及其余额投影。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 准备 account_conditions，作为当前流程的中间状态或输出数据。
        account_conditions = [
            QuotaAccount.enterprise_id == owner,
            QuotaAccount.id == account_id,
        ]
        # 调用 _subject_quota_account_condition 获取 subject_condition，供后续业务分支继续处理。
        subject_condition = _subject_quota_account_condition(current_user, owner)
        # 账户详情也必须复用列表查询的角色条件，避免通过 ID 直读越权账户。
        if subject_condition is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            account_conditions.append(subject_condition)
        # 调用 first 获取 row，供后续业务分支继续处理。
        row = (
            await db.execute(
                select(QuotaAccount, QuotaBalanceProjection)
                .join(
                    QuotaBalanceProjection,
                    and_(
                        QuotaBalanceProjection.enterprise_id == QuotaAccount.enterprise_id,
                        QuotaBalanceProjection.quota_account_id == QuotaAccount.id,
                    ),
                )
                .where(*account_conditions)
            )
        ).first()
        # 根据 row is None 选择对应业务分支。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_account_not_found", "quota account was not found", status_code=404)
        # 准备 (account, projection)，作为当前流程的中间状态或输出数据。
        account, projection = row
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, {"account": _public(account), "balance": _public(projection)})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：分页查询当前主体可见的不可变额度交易。
@router.get("/quota-transactions")
async def list_quota_transactions(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    quota_account_id: int | None = Query(None, gt=0),
    transaction_type: str | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """分页查询当前主体可见的不可变额度交易。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [QuotaTransaction.enterprise_id == owner]
        # 调用 _subject_quota_account_condition 获取 subject_condition，供后续业务分支继续处理。
        subject_condition = _subject_quota_account_condition(current_user, owner)
        # 根据 subject_condition is not None 选择对应业务分支。
        if subject_condition is not None:
            # 交易可见性按 source/target 任一账户落在主体范围内计算。
            visible_accounts = _visible_quota_account_ids(current_user, owner)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(
                or_(
                    QuotaTransaction.source_quota_account_id.in_(visible_accounts),
                    QuotaTransaction.target_quota_account_id.in_(visible_accounts),
                )
            )
        # 根据 quota_account_id 选择对应业务分支。
        if quota_account_id:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(
                or_(
                    QuotaTransaction.source_quota_account_id == quota_account_id,
                    QuotaTransaction.target_quota_account_id == quota_account_id,
                )
            )
        # 根据 transaction_type 选择对应业务分支。
        if transaction_type:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(QuotaTransaction.transaction_type == transaction_type)
        # 准备 total，作为当前流程的中间状态或输出数据。
        total = await db.scalar(select(func.count()).select_from(QuotaTransaction).where(*conditions)) or 0
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(QuotaTransaction, OperationReasonCode)
                    .outerjoin(
                        OperationReasonCode,
                        and_(
                            OperationReasonCode.enterprise_id == QuotaTransaction.enterprise_id,
                            OperationReasonCode.id == QuotaTransaction.operation_reason_id,
                            OperationReasonCode.scene == QuotaTransaction.operation_reason_scene,
                        ),
                    )
                    .where(*conditions)
                    .order_by(QuotaTransaction.occurred_at.desc(), QuotaTransaction.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            ).all()
        )
        # 调用 get 获取 language，供后续业务分支继续处理。
        language = _current_language.get(None)
        # 准备 items，作为当前流程的中间状态或输出数据。
        items = []
        # 将关联原因转换成公开的本地化摘要，不暴露内部 ORM 关系。
        for transaction, reason in rows:
            # 调用 _public 获取 item，供后续业务分支继续处理。
            item = _public(transaction)
            # 准备 item['operation_reason']，作为当前流程的中间状态或输出数据。
            item["operation_reason"] = (
                {
                    "id": reason.id,
                    "scene": reason.scene,
                    "code": reason.code,
                    "name": reason.name_en if language == "en" and reason.name_en else reason.name_zh_cn,
                    "status": reason.status,
                }
                if reason is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None
            )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            items.append(item)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _page(items, page=page, per_page=per_page, total=int(total)))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：校验权限、原因字典和幂等键后提交 allocation 或 reclaim。
async def _post_transfer(
    request: Request,
    db: AsyncSession,
    user: User,
    body: QuotaAllocationRequest | QuotaReclaimRequest,
    *,
    mode: str,
    scene: OperationReasonScene,
    event_code: QuotaTransactionEventCode,
) -> JSONResponse:
    """校验权限、原因字典和幂等键后提交 allocation 或 reclaim。"""
    # 转账路由统一先解析原因快照，再由 ledger 校验账户层级、余额和幂等语义。
    owner = _enterprise_id(user, body.enterprise_id)
    # 调用 _require_role 完成当前阶段的外部交互或状态处理。
    if mode == "allocation" and user.role == "department_admin":
        await AccessKeyLifecycleService(SqlAlchemyGovernanceRepository(db)).validate_department_top_up(
            _principal(user, owner), body.source_quota_account_id, body.target_quota_account_id
        )
    else:
        _require_role(user, {"admin", "enterprise_owner", "finance_admin"})
        if mode == "allocation":
            project_wallet = await db.scalar(
                select(QuotaAccount.id).where(
                    QuotaAccount.enterprise_id == owner,
                    QuotaAccount.id == body.source_quota_account_id,
                    QuotaAccount.scope_type == "project_department",
                )
            )
            if project_wallet is not None:
                raise GovernanceError(
                    "department_scope_forbidden", "only a department head may fund project keys", status_code=403
                )
    payload = body.model_dump(mode="json", exclude_none=True)
    # 调用 resolve_active_reason 获取 reason，供后续业务分支继续处理。
    reason = await OperationReasonService(SqlAlchemyGovernanceRepository(db)).resolve_active_reason(
        owner, scene, body.operation_reason_code, body.note
    )
    # 调用 post_transaction 获取 transaction，供后续业务分支继续处理。
    transaction = await QuotaLedgerService(SqlAlchemyGovernanceRepository(db)).post_transaction(
        enterprise_id=owner,
        transaction_type=mode,
        event_code=event_code,
        quota_eq_amount=body.amount_quota_eq,
        idempotency_key=_idempotency(request.headers.get("Idempotency-Key"), payload),
        source_quota_account_id=body.source_quota_account_id,
        target_quota_account_id=body.target_quota_account_id,
        operator_user_id=getattr(user, "id", None),
        actor_type=QuotaTransactionActorType.USER,
        operation_reason=reason,
        note=reason.note,
    )
    # 调用 _commit 完成当前阶段的外部交互或状态处理。
    await _commit(db, transaction)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, _public(transaction), status_code=201)


# 业务意图：创建一笔从父账户向子账户的额度分配交易。
@router.post("/quota-transactions/allocate")
async def allocate_quota_transaction(
    request: Request,
    body: QuotaAllocationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建一笔从父账户向子账户的额度分配交易。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _post_transfer(
            request,
            db,
            current_user,
            body,
            mode="allocation",
            scene=OperationReasonScene.QUOTA_ALLOCATION,
            event_code=QuotaTransactionEventCode.OPERATOR_QUOTA_ALLOCATION,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：创建一笔按冻结父关系回收额度的交易。
@router.post("/quota-transactions/reclaim")
async def reclaim_quota_transaction(
    request: Request,
    body: QuotaReclaimRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建一笔按冻结父关系回收额度的交易。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _post_transfer(
            request,
            db,
            current_user,
            body,
            mode="reclaim",
            scene=OperationReasonScene.QUOTA_RECLAIM,
            event_code=QuotaTransactionEventCode.OPERATOR_QUOTA_RECLAIM,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：按显式方向创建人工额度调整交易。
@router.post("/quota-transactions/adjust")
async def adjust_quota_transaction(
    request: Request,
    body: QuotaAdjustmentRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """按显式方向创建人工额度调整交易。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.enterprise_id)
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, {"admin", "enterprise_owner", "finance_admin"})
        # 准备 is_credit，作为当前流程的中间状态或输出数据。
        is_credit = body.direction == "credit"
        # direction 同时决定原因场景、事件码和 source/target 位置，三者必须保持同向。
        scene = (
            OperationReasonScene.QUOTA_ADJUSTMENT_CREDIT if is_credit else OperationReasonScene.QUOTA_ADJUSTMENT_DEBIT
        )
        # 准备 event_code，作为当前流程的中间状态或输出数据。
        event_code = (
            QuotaTransactionEventCode.OPERATOR_QUOTA_ADJUSTMENT_CREDIT
            if is_credit
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else QuotaTransactionEventCode.OPERATOR_QUOTA_ADJUSTMENT_DEBIT
        )
        # 调用 resolve_active_reason 获取 reason，供后续业务分支继续处理。
        reason = await OperationReasonService(SqlAlchemyGovernanceRepository(db)).resolve_active_reason(
            owner, scene, body.operation_reason_code, body.note
        )
        # 调用 model_dump 获取 payload，供后续业务分支继续处理。
        payload = body.model_dump(mode="json", exclude_none=True)
        # 调用 post_transaction 获取 transaction，供后续业务分支继续处理。
        transaction = await QuotaLedgerService(SqlAlchemyGovernanceRepository(db)).post_transaction(
            enterprise_id=owner,
            transaction_type="adjustment",
            event_code=event_code,
            quota_eq_amount=body.amount_quota_eq,
            idempotency_key=_idempotency(request.headers.get("Idempotency-Key"), payload),
            source_quota_account_id=None if is_credit else body.quota_account_id,
            target_quota_account_id=body.quota_account_id if is_credit else None,
            operator_user_id=getattr(current_user, "id", None),
            actor_type=QuotaTransactionActorType.USER,
            operation_reason=reason,
            note=reason.note,
            validate_flow=False,
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, transaction)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(transaction), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：按独立业务类型和来源事件追加一次额度发放事实。
@router.post("/quota-transactions/grant")
async def grant_quota_transaction(
    request: Request,
    body: QuotaGrantRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """按独立业务类型和来源事件追加一次额度发放事实。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.enterprise_id)
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, {"admin", "enterprise_owner", "finance_admin"})
        # 调用 QuotaGrantKind 获取 grant_kind，供后续业务分支继续处理。
        grant_kind = QuotaGrantKind(body.grant_kind)
        # 路由层先校验业务类型和原因 code，ledger 再落入不可变审计事实。
        if body.operation_reason_code != grant_kind.value:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_grant_reason_mismatch",
                "quota grant reason must match its business type",
                status_code=400,
            )
        # 调用 SqlAlchemyGovernanceRepository 获取 repository，供后续业务分支继续处理。
        repository = SqlAlchemyGovernanceRepository(db)
        # 调用 resolve_active_reason 获取 reason，供后续业务分支继续处理。
        reason = await OperationReasonService(repository).resolve_active_reason(
            owner,
            OperationReasonScene.QUOTA_GRANT,
            body.operation_reason_code,
            body.note,
        )
        # 调用 grant_quota 获取 transaction，供后续业务分支继续处理。
        transaction = await QuotaLedgerService(repository).grant_quota(
            enterprise_id=owner,
            quota_account_id=body.quota_account_id,
            grant_kind=grant_kind,
            source_event_id=body.source_event_id,
            quota_eq_amount=body.amount_quota_eq,
            operation_reason=reason,
            operator_user_id=int(current_user.id),
            note=reason.note,
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, transaction)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(transaction), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：分页查询当前主体可见的周期策略。
@router.get("/quota-cycle-policies")
async def list_quota_cycle_policies(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    quota_account_id: int | None = None,
    page: int = 1,
    per_page: int = 20,
) -> JSONResponse:
    """分页查询当前主体可见的周期策略。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [
            QuotaCyclePolicy.enterprise_id == owner,
            QuotaCyclePolicy.calendar_rule_version != ISSUANCE_RULE_VERSION,
        ]
        # 周期策略列表与额度账户列表共享同一主体可见性边界。
        if _subject_quota_account_condition(current_user, owner) is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(QuotaCyclePolicy.quota_account_id.in_(_visible_quota_account_ids(current_user, owner)))
        # 根据 quota_account_id 选择对应业务分支。
        if quota_account_id:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(QuotaCyclePolicy.quota_account_id == quota_account_id)
        # 准备 total，作为当前流程的中间状态或输出数据。
        total = await db.scalar(select(func.count()).select_from(QuotaCyclePolicy).where(*conditions)) or 0
        # 策略总数和分页结果使用同一过滤条件，保证页面统计一致。
        rows = list(
            (
                await db.execute(
                    select(QuotaCyclePolicy)
                    .where(*conditions)
                    .order_by(QuotaCyclePolicy.id)
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            _page([_public(row) for row in rows], page=page, per_page=per_page, total=int(total)),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：创建并校验月、季等周期策略及其供资配置。
def _validate_cycle_input(body: Mapping[str, Any], *, creating: bool) -> None:
    """Reject coerced switches and malformed identifiers before database assignment."""
    for field in ("enabled", "queue_enabled"):
        if field in body and type(body[field]) is not bool:
            raise GovernanceError("quota_cycle_policy_invalid", f"{field} must be a boolean", status_code=400)
    if creating:
        for field in ("quota_account_id", "funding_quota_account_id"):
            value = body.get(field)
            if field == "funding_quota_account_id" and value is None:
                continue
            if type(value) is not int or not 0 < value <= 2**63 - 1:
                raise GovernanceError("quota_cycle_policy_invalid", f"invalid {field}", status_code=400)
        version = body.get("calendar_rule_version", "calendar-v1")
        if (
            not isinstance(version, str)
            or not version.strip()
            or len(version) > 32
            or version.strip().lower() == ISSUANCE_RULE_VERSION
        ):
            raise GovernanceError("quota_cycle_policy_invalid", "invalid rule version", status_code=400)
        for field in ("timezone", "next_cycle_at"):
            if body.get(field) is not None and not isinstance(body[field], str):
                raise GovernanceError("quota_cycle_policy_invalid", f"invalid {field}", status_code=400)


def _duplicate_constraint(exc: IntegrityError, name: str) -> bool:
    """Map only the expected MySQL unique index, preserving other integrity failures."""
    args: tuple[Any, ...] = getattr(exc.orig, "args", ())
    if len(args) < 2 or args[0] != 1062:
        return False
    index = str(args[1]).rsplit("'", 2)
    return len(index) == 3 and index[1].rsplit(".", 1)[-1] == name


async def _save_cycle_policy(db: AsyncSession, policy: QuotaCyclePolicy) -> None:
    """Translate just the unique enabled-policy conflict, including concurrent activation."""
    try:
        await _commit(db, policy)
    except IntegrityError as exc:
        if not _duplicate_constraint(exc, "uq_quota_cycle_policies_enabled_account"):
            await db.rollback()
            raise
        raise GovernanceError(
            "quota_cycle_policy_already_enabled",
            "the account already has an enabled policy",
            status_code=409,
        ) from exc


@router.post("/quota-cycle-policies")
async def create_quota_cycle_policy(
    request: Request,
    body: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建并校验月、季等周期策略及其供资配置。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.get("enterprise_id"))
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, {"admin", "enterprise_owner", "finance_admin"})
        # 调用 QuotaCyclePolicy 获取 policy，供后续业务分支继续处理。
        _validate_cycle_input(body, creating=True)
        policy = QuotaCyclePolicy(
            enterprise_id=owner,
            quota_account_id=body["quota_account_id"],
            funding_quota_account_id=body.get("funding_quota_account_id"),
            period_type=body["period_type"],
            timezone=await inherited_timezone(db, owner, body.get("timezone")),
            anchor_day=body.get("anchor_day"),
            anchor_hour=body.get("anchor_hour", 0),
            anchor_minute=body.get("anchor_minute", 0),
            anchor_month=body.get("anchor_month"),
            anchor_weekday=body.get("anchor_weekday"),
            custom_rrule=body.get("custom_rrule"),
            calendar_rule_version=body.get("calendar_rule_version", "calendar-v1"),
            allocation_quota_eq=body.get("allocation_quota_eq", "0"),
            queue_enabled=body.get("queue_enabled", False),
            enabled=body.get("enabled", True),
            next_cycle_at=db_time(parse_api_datetime(body["next_cycle_at"], "next_cycle_at"))
            if body.get("next_cycle_at")
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else db_time(_utc_now()),
        )
        # 创建时先构造完整策略再统一验证，避免半校验对象进入数据库。
        validate_cycle_policy(policy)
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(policy)
        await _save_cycle_policy(db, policy)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(policy), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (GovernanceError, ApiBoundaryError, KeyError, ValueError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        # Preserve authorization/not-found status when adapting the shared calendar boundary.
        if isinstance(exc, ApiBoundaryError):
            # 经 GovernanceError 取得 exc，供 create_quota_cycle_policy 后续步骤使用
            exc = GovernanceError(exc.code, exc.message, status_code=exc.status_code)
        # 将 _error、request、exc、str、isinstance 交还调用方，作为 create_quota_cycle_policy 的处理结果
        return _error(request, exc if isinstance(exc, GovernanceError) else "quota_cycle_policy_invalid", str(exc), 400)


# 业务意图：锁定并更新周期策略的日历和队列设置。
@router.patch("/quota-cycle-policies/{policy_id}")
async def update_quota_cycle_policy(
    policy_id: int,
    request: Request,
    body: dict[str, Any] = Body(...),
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """锁定并更新周期策略的日历和队列设置。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, {"admin", "enterprise_owner", "finance_admin"})
        # 调用 scalar 获取 policy，供后续业务分支继续处理。
        policy = await db.scalar(
            select(QuotaCyclePolicy)
            .where(QuotaCyclePolicy.enterprise_id == owner, QuotaCyclePolicy.id == policy_id)
            .with_for_update()
        )
        # 更新锁覆盖同一企业的策略行，防止并发修改日历锚点和队列开关。
        if policy is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("quota_cycle_policy_not_found", "quota cycle policy was not found", status_code=404)
        # 遍历 {'timezone', 'anchor_day', 'anchor_hour', 'anchor_minute', 'anchor_mont…，逐项执行当前集合的处理逻辑。
        # A changed calendar requires a successor rule; editing cannot reinterpret old cycles.
        if policy.calendar_rule_version == ISSUANCE_RULE_VERSION:
            raise GovernanceError("initial_budget_immutable", "the original key budget cannot be edited")
        _validate_cycle_input(body, creating=False)
        if "timezone" in body and body["timezone"] != policy.timezone:
            # 终止 update_quota_cycle_policy 此条失败路径，将异常交给调用方决定后续处理
            raise GovernanceError("business_timezone_locked", "business timezone is immutable", status_code=409)
        # 逐轮处理 此处限定的输入，使 update_quota_cycle_policy 按声明的范围推进
        for field in {
            "anchor_day",
            "anchor_hour",
            "anchor_minute",
            "anchor_month",
            "anchor_weekday",
            "custom_rrule",
            "queue_enabled",
            "enabled",
        }:
            # 字段白名单阻止客户端改写企业、账户和历史周期关联。
            if field in body:
                # 调用 setattr 完成当前阶段的外部交互或状态处理。
                setattr(policy, field, body[field])
        # 调用 validate_cycle_policy 完成当前阶段的外部交互或状态处理。
        validate_cycle_policy(policy)
        await _save_cycle_policy(db, policy)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(policy))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：分页查询当前主体可见的额度周期记录。
@router.get("/quota-cycles")
async def list_quota_cycles(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    quota_account_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """分页查询当前主体可见的额度周期记录。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [QuotaCycle.enterprise_id == owner]
        # 周期列表必须按账户主体可见范围过滤，防止通过 cycle_id 旁路读取。
        if _subject_quota_account_condition(current_user, owner) is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(QuotaCycle.quota_account_id.in_(_visible_quota_account_ids(current_user, owner)))
        # 根据 quota_account_id 选择对应业务分支。
        if quota_account_id:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(QuotaCycle.quota_account_id == quota_account_id)
        # 准备 total，作为当前流程的中间状态或输出数据。
        total = await db.scalar(select(func.count()).select_from(QuotaCycle).where(*conditions)) or 0
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(QuotaCycle)
                    .where(*conditions)
                    .order_by(QuotaCycle.period_start.desc(), QuotaCycle.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _page([_public(row) for row in rows], page=page, per_page=per_page, total=int(total)))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：将周期标记为 closing 并执行一次周期收尾处理。
@router.post("/quota-cycles/{cycle_id}/close")
async def close_quota_cycle(
    cycle_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """将周期标记为 closing 并执行一次周期收尾处理。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, {"admin", "enterprise_owner", "finance_admin"})
        # Authorization is complete; freeze IDs before ending the request's read-only RR view.
        location = await discover_cycle(db, enterprise_id=owner, cycle_id=cycle_id)
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # Close and financial processing remain in one transaction after sorted account protection.
        locked = await lock_cycle_accounts(db, location)
        # 等待 lock_cycle_rows 完成 close_quota_cycle 此阶段的边界操作
        await lock_cycle_rows(db, locked)
        # 保存 cycle 的阶段状态，供 close_quota_cycle 后续判断与输出复用
        cycle = locked.cycles[cycle_id]
        if locked.policy.calendar_rule_version == ISSUANCE_RULE_VERSION:
            raise GovernanceError("initial_budget_immutable", "revoke the key to return its unused budget")
        await close_cycle(db, cycle.id, locked=locked)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, cycle)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(cycle))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：按 FIFO 序号分页查询周期边界期间的等待请求。
@router.get("/quota-cycle-waiting-requests")
async def list_quota_cycle_waiting_requests(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    quota_cycle_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = 1,
    per_page: int = 20,
) -> JSONResponse:
    """按 FIFO 序号分页查询周期边界期间的等待请求。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [QuotaCycleWaitingRequest.enterprise_id == owner]
        # 等待票据通过其周期所属账户做主体过滤，而不是只信任请求中的 cycle_id。
        if _subject_quota_account_condition(current_user, owner) is not None:
            # 调用 where 获取 visible_cycle_ids，供后续业务分支继续处理。
            visible_cycle_ids = select(QuotaCycle.id).where(
                QuotaCycle.enterprise_id == owner,
                QuotaCycle.quota_account_id.in_(_visible_quota_account_ids(current_user, owner)),
            )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(QuotaCycleWaitingRequest.quota_cycle_id.in_(visible_cycle_ids))
        # 根据 quota_cycle_id 选择对应业务分支。
        if quota_cycle_id:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(QuotaCycleWaitingRequest.quota_cycle_id == quota_cycle_id)
        # 准备 total，作为当前流程的中间状态或输出数据。
        total = await db.scalar(select(func.count()).select_from(QuotaCycleWaitingRequest).where(*conditions)) or 0
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(QuotaCycleWaitingRequest)
                    .where(*conditions)
                    .order_by(QuotaCycleWaitingRequest.sequence_no)
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            _page([_public(row) for row in rows], page=page, per_page=per_page, total=int(total)),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：根据部门或项目 Key 范围寻找合法的父额度账户。
def _key_scope_source_conditions(body: dict[str, Any], owner: int):
    """根据部门或项目 Key 范围寻找合法的父额度账户。"""
    # 部门 Key 从 canonical department account 扣款，项目 Key 从 allocation 子账户扣款。
    if body.get("scope_type") == "department":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            QuotaAccount.scope_type == "department",
            QuotaAccount.department_id == body.get("department_id"),
            QuotaAccount.enterprise_id == owner,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        QuotaAccount.scope_type == "project_department",
        QuotaAccount.project_department_allocation_id == body.get("project_department_allocation_id"),
        QuotaAccount.enterprise_id == owner,
    )


# 业务意图：解析 Key 授权请求并委托生命周期服务创建一次性认领记录。
async def _issue_key(request: Request, db: AsyncSession, current_user: User, body: dict[str, Any]) -> JSONResponse:
    """解析 Key 授权请求并委托生命周期服务创建一次性认领记录。"""
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, body.get("enterprise_id"))
    # 调用 _principal 获取 principal，供后续业务分支继续处理。
    principal = _principal(current_user, owner)
    # 路由先做粗粒度能力和 scope 校验，生命周期服务再做锁内的完整归属检查。
    if principal.role not in {"admin", "enterprise_owner", "department_admin"}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("capability_forbidden", "user cannot issue access keys", status_code=403)
    # 根据 body.get('scope_type') not in {'department', 'project'} 选择对应业务分支。
    if body.get("scope_type") not in {"department", "project"}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError(
            "access_key_scope_invalid",
            "access-key scope must be department or project",
            status_code=400,
        )
    # 调用 get 获取 source_id，供后续业务分支继续处理。
    source_id = body.get("source_quota_account_id")
    # 根据 source_id is None 选择对应业务分支。
    if source_id is None:
        # 未显式指定来源时按 Key scope 自动推导唯一合法父账户。
        source_id = await db.scalar(select(QuotaAccount.id).where(*_key_scope_source_conditions(body, owner)))
    # 根据 source_id is None 选择对应业务分支。
    if source_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("quota_source_not_found", "legal source quota account was not found", status_code=404)
    # 调用 get 获取 owner_user_id，供后续业务分支继续处理。
    owner_user_id = body.get("owner_user_id")
    # 根据 not isinstance(owner_user_id, int) or isinstance(owner_user_id, bool) 选择对应业务分支。
    if not isinstance(owner_user_id, int) or isinstance(owner_user_id, bool):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("owner_user_id_required", "owner_user_id is required", status_code=400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # claim 默认 24 小时；显式时间统一转 UTC，避免不同客户端时区影响过期判断。
        claim_expires_at = (
            as_utc(datetime.fromisoformat(body["claim_expires_at"]))
            if body.get("claim_expires_at")
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 准备 expires_at，作为当前流程的中间状态或输出数据。
        expires_at = as_utc(datetime.fromisoformat(body["expires_at"])) if body.get("expires_at") else None
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError) as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError(
            "access_key_time_invalid",
            "access-key claim/key expiry must be ISO-8601 timestamps",
            status_code=400,
        ) from exc
    # 调用 AccessKeyLifecycleService 获取 service，供后续业务分支继续处理。
    service = AccessKeyLifecycleService(SqlAlchemyGovernanceRepository(db))
    # 调用 get 获取 raw_client_types，供后续业务分支继续处理。
    raw_client_types = body.get("allowed_client_types")
    # client types 保持请求顺序交给 service 去重和白名单校验。
    issuance = await service.issue(
        principal=principal,
        owner_user_id=owner_user_id,
        name=body.get("name", "access-key"),
        scope_type=body["scope_type"],
        department_id=body.get("department_id"),
        project_id=body.get("project_id"),
        project_department_allocation_id=body.get("project_department_allocation_id"),
        source_quota_account_id=source_id,
        allocated_quota_eq=body.get("allocated_quota_eq"),
        allowed_client_types=([str(item) for item in raw_client_types] if isinstance(raw_client_types, list) else []),
        request_policy=body.get("request_policy"),
        claim_expires_at=claim_expires_at,
        expires_at=expires_at,
        idempotency_key=_idempotency(request.headers.get("Idempotency-Key"), body),
    )
    # 调用 _commit 完成当前阶段的外部交互或状态处理。
    await _commit(db, issuance)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, _public(issuance), status_code=201)


# 业务意图：Resolve and authorize the department represented by an owner lookup.
async def _owner_candidate_department(
    db: AsyncSession,
    *,
    current_user: User,
    enterprise_id: int,
    scope_type: str,
    department_id: int | None,
    project_id: int | None,
    allocation_id: int | None,
) -> int:
    """Resolve and authorize the department represented by an owner lookup."""
    # 调用 _require_role 完成当前阶段的外部交互或状态处理。
    _require_role(current_user, {"admin", "enterprise_owner", "department_admin"})
    # 根据 scope_type == 'department' 选择对应业务分支。
    if scope_type == "department":
        # 部门 scope 直接以 active department 作为 owner 候选边界。
        if department_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_scope_invalid",
                "department scope is incomplete",
                status_code=400,
            )
        # 调用 scalar 获取 department，供后续业务分支继续处理。
        department = await db.scalar(
            select(Department).where(
                Department.enterprise_id == enterprise_id,
                Department.id == department_id,
                Department.status == "active",
            )
        )
        # 根据 department is None 选择对应业务分支。
        if department is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "department_not_found",
                "active department was not found",
                status_code=404,
            )
        # 调用 int 获取 target_department_id，供后续业务分支继续处理。
        target_department_id = int(department.id)
    # 根据 scope_type == 'project' 选择对应业务分支。
    elif scope_type == "project":
        # 项目 scope 同时要求 active project、有效 allocation 和 active department。
        if project_id is None or allocation_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_scope_invalid",
                "project scope is incomplete",
                status_code=400,
            )
        # 调用 scalar 获取 project，供后续业务分支继续处理。
        project = await db.scalar(
            select(Project).where(
                Project.enterprise_id == enterprise_id,
                Project.id == project_id,
                Project.lifecycle == "active",
            )
        )
        # 调用 scalar 获取 allocation，供后续业务分支继续处理。
        allocation = await db.scalar(
            select(ProjectDepartmentAllocation).where(
                ProjectDepartmentAllocation.enterprise_id == enterprise_id,
                ProjectDepartmentAllocation.id == allocation_id,
                ProjectDepartmentAllocation.project_id == project_id,
                ProjectDepartmentAllocation.status == "active",
                ProjectDepartmentAllocation.valid_from <= db_time(_utc_now()),
                or_(
                    ProjectDepartmentAllocation.valid_until.is_(None),
                    ProjectDepartmentAllocation.valid_until > db_time(_utc_now()),
                ),
            )
        )
        # 根据 project is None or allocation is None 选择对应业务分支。
        if project is None or allocation is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "project_department_allocation_not_found",
                "active project-department allocation was not found",
                status_code=404,
            )
        # 调用 scalar 获取 department，供后续业务分支继续处理。
        department = await db.scalar(
            select(Department).where(
                Department.enterprise_id == enterprise_id,
                Department.id == allocation.department_id,
                Department.status == "active",
            )
        )
        # 根据 department is None 选择对应业务分支。
        if department is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "access_key_scope_unavailable",
                "project department is not active",
                status_code=403,
            )
        # 调用 int 获取 target_department_id，供后续业务分支继续处理。
        target_department_id = int(allocation.department_id)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError(
            "access_key_scope_invalid",
            "access-key scope must be department or project",
            status_code=400,
        )
    # 部门管理员即使能查询项目，也只能选择自己部门内的 owner。
    if (
        getattr(current_user, "role", None) == "department_admin"
        and getattr(current_user, "department_id", None) != target_department_id
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError(
            "department_scope_forbidden",
            "requested owner scope is outside the issuer department",
            status_code=403,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return target_department_id


# 业务意图：List employee/department-admin owners with explicit eligibility reasons.
@router.get("/access-key-owner-candidates")
async def list_access_key_owner_candidates(
    request: Request,
    scope_type: str,
    enterprise_id: int | None = Query(None, gt=0),
    department_id: int | None = Query(None, gt=0),
    project_id: int | None = Query(None, gt=0),
    project_department_allocation_id: int | None = Query(None, gt=0),
    keyword: str = "",
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """List employee/department-admin owners with explicit eligibility reasons."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 调用 _owner_candidate_department 获取 target_department_id，供后续业务分支继续处理。
        target_department_id = await _owner_candidate_department(
            db,
            current_user=current_user,
            enterprise_id=owner,
            scope_type=scope_type,
            department_id=department_id,
            project_id=project_id,
            allocation_id=project_department_allocation_id,
        )
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [
            User.enterprise_id == owner,
            User.deleted_at.is_(None),
            User.role.in_({"employee", "department_admin"}),
        ]
        # 结果只保留未删除且属于允许 owner 角色的用户，再按当前操作者收窄部门。
        if getattr(current_user, "role", None) == "department_admin":
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(User.department_id == target_department_id)
        # 根据 keyword.strip() 选择对应业务分支。
        if keyword.strip():
            # 准备 pattern，作为当前流程的中间状态或输出数据。
            pattern = f"%{keyword.strip()}%"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(
                or_(
                    User.username.ilike(pattern),
                    User.email.ilike(pattern),
                    User.employee_no.ilike(pattern),
                )
            )
        # 调用 int 获取 total，供后续业务分支继续处理。
        total = int(await db.scalar(select(func.count()).select_from(User).where(*conditions)) or 0)
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(User)
                    .where(*conditions)
                    .order_by(User.username, User.id)
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 准备 items，作为当前流程的中间状态或输出数据。
        items = []
        # 遍历 rows，逐项执行当前集合的处理逻辑。
        for row in rows:
            # 准备 reason，作为当前流程的中间状态或输出数据。
            reason = None
            # 返回显式 unavailable_reason，前端无需把 inactive 与部门不匹配混为一谈。
            if not row.is_active:
                # 准备 reason，作为当前流程的中间状态或输出数据。
                reason = "inactive"
            # 根据 row.department_id != target_department_id 选择对应业务分支。
            elif row.department_id != target_department_id:
                # 准备 reason，作为当前流程的中间状态或输出数据。
                reason = "department_mismatch"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            items.append(
                {
                    "id": row.id,
                    "username": row.username,
                    "role": row.role,
                    "department_id": row.department_id,
                    "is_active": bool(row.is_active),
                    "eligible": reason is None,
                    "unavailable_reason": reason,
                }
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            _page(items, page=page, per_page=per_page, total=total),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 仅补充已通过角色过滤的 Key 主体名称，不开放部门或项目目录权限。
async def _access_key_subject_names(
    db: AsyncSession, enterprise_id: int, keys: list[AccessKey]
) -> dict[int, str | None]:
    """Resolve display names only for subjects of the visible page of keys."""
    # 主体 ID 必须来自当前页的可见 Key，且查询再次限定企业，阻止跨租户元数据泄漏。
    departments = {
        key.department_id for key in keys if key.scope_type == "department" and key.department_id is not None
    }
    # 按此处筛选与映射规则准备 projects，限定后续处理的数据范围
    projects = {key.project_id for key in keys if key.scope_type == "project" and key.project_id is not None}
    # 为 _access_key_subject_names 固定 names 的成员与顺序，后续处理以此集合为边界
    names: dict[tuple[str, int | None], str] = {}
    # 空页不访问目录；每种主体批量查询，避免按 Key 触发 N+1。
    for scope, model, identifiers in (("department", Department, departments), ("project", Project, projects)):
        # 依据 identifiers 区分处理路径，保证 _access_key_subject_names 只执行适用分支
        if identifiers:
            # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
            rows = (
                await db.execute(
                    select(model.id, model.name).where(model.enterprise_id == enterprise_id, model.id.in_(identifiers))
                )
            ).all()
            # 仅公开名称，不携带目录条目的管理属性或其他用户信息。
            names.update({(scope, identifier): name for identifier, name in rows})
    # 已删除或不可解析主体返回空值，交由界面以关联 ID 兜底。
    return {
        key.id: names.get((key.scope_type, key.department_id if key.scope_type == "department" else key.project_id))
        for key in keys
    }


# 业务意图：按角色和状态分页查询访问 Key 签发记录。
@router.get("/access-key-issuances")
async def list_access_key_issuances(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    owner_user_id: int | None = Query(None, gt=0),
    status: str | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """按角色和状态分页查询访问 Key 签发记录。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [AccessKeyIssuance.enterprise_id == owner]
        if (client_key := request.headers.get("Idempotency-Key")) is not None:
            ledger_key = AccessKeyLifecycleService.issuance_transaction_key(client_key)
            conditions.extend(
                [
                    AccessKeyIssuance.authorized_by_user_id == current_user.id,
                    AccessKeyIssuance.allocation_transaction_id.in_(
                        select(QuotaTransaction.id).where(
                            QuotaTransaction.enterprise_id == owner,
                            QuotaTransaction.idempotency_key == ledger_key,
                        )
                    ),
                ]
            )
        # 签发记录的读取范围按角色分层：员工只看本人，部门管理员看本部门 Key，其余按能力判断。
        if getattr(current_user, "role", None) == "employee":
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(AccessKeyIssuance.owner_user_id == current_user.id)
        # 根据 getattr(current_user, 'role', None) == 'department_admin' 选择对应业务分支。
        elif getattr(current_user, "role", None) == "department_admin":
            # 根据 current_user.department_id is None 选择对应业务分支。
            if current_user.department_id is None:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                conditions.append(AccessKeyIssuance.id == -1)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                conditions.append(
                    AccessKeyIssuance.access_key_id.in_(
                        select(AccessKey.id).where(_department_access_key_condition(owner, current_user.department_id))
                    )
                )
        # 根据 not _can_read_access_key_records(current_user) 选择对应业务分支。
        elif not _can_read_access_key_records(current_user):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(AccessKeyIssuance.id == -1)
        # 根据 owner_user_id 选择对应业务分支。
        elif owner_user_id:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(AccessKeyIssuance.owner_user_id == owner_user_id)
        # 根据 status 选择对应业务分支。
        if status:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(AccessKeyIssuance.status == status)
        # 状态筛选在角色条件之后追加，避免通过 status 参数扩大租户可见范围。
        total = await db.scalar(select(func.count()).select_from(AccessKeyIssuance).where(*conditions)) or 0
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(AccessKeyIssuance)
                    .where(*conditions)
                    .order_by(AccessKeyIssuance.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 准备 keys，作为当前流程的中间状态或输出数据。
        keys = {}
        # 根据 rows 选择对应业务分支。
        if rows:
            # 调用 all 获取 key_rows，供后续业务分支继续处理。
            key_rows = (
                (
                    await db.execute(
                        select(AccessKey).where(
                            AccessKey.enterprise_id == owner,
                            AccessKey.id.in_([row.access_key_id for row in rows]),
                        )
                    )
                )
                .scalars()
                .all()
            )
            # 准备 keys，作为当前流程的中间状态或输出数据。
            keys = {key.id: key for key in key_rows}
        # 待领取列表沿用签发记录的权限边界，只补充当前页 Key 对应主体名称。
        subject_names = await _access_key_subject_names(db, owner, list(keys.values()))
        # 为 list_access_key_issuances 固定 items 的成员与顺序，后续处理以此集合为边界
        items = []
        # 遍历 rows，逐项执行当前集合的处理逻辑。
        for row in rows:
            # 调用 _public 获取 item，供后续业务分支继续处理。
            item = _public(row)
            # 调用 get 获取 key，供后续业务分支继续处理。
            key = keys.get(row.access_key_id)
            # 根据 key is not None 选择对应业务分支。
            if key is not None:
                # Pending keys are absent from the active-key directory. Include only
                # display metadata here; credential material never belongs in this list.
                item["subject_name"] = subject_names.get(key.id)
                # 通过 item.update 维护 list_access_key_issuances 的阶段集合，使后续成员处理基于最新状态
                item.update(
                    {
                        field: getattr(key, field)
                        for field in (
                            "name",
                            "scope_type",
                            "department_id",
                            "project_id",
                        )
                    }
                )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            items.append(item)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _page(items, page=page, per_page=per_page, total=int(total)))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：创建一条待认领访问 Key 授权。
@router.post("/access-key-issuances")
async def create_access_key_issuance(
    request: Request,
    body: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建一条待认领访问 Key 授权。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _issue_key(request, db, current_user, body)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：让授权拥有者一次性认领 Key，并仅在响应中返回原始秘密。
@router.post("/access-key-issuances/{issuance_id}/claim")
async def claim_access_key_issuance(
    issuance_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """让授权拥有者一次性认领 Key，并仅在响应中返回原始秘密。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 调用 claim 获取 (issuance, key, raw_key)，供后续业务分支继续处理。
        issuance, key, raw_key = await AccessKeyLifecycleService(SqlAlchemyGovernanceRepository(db)).claim(
            principal=_principal(current_user, owner), issuance_id=issuance_id
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, key, issuance)
        # 明文只拼入本次响应，数据库摘要和 pepper 版本永不随公开元数据返回。
        data = _public(key, hidden={"key_hash", "pepper_key_id"})
        # 准备 data['key']，作为当前流程的中间状态或输出数据。
        data["key"] = raw_key
        # 调用 _public 获取 data['issuance']，供后续业务分支继续处理。
        data["issuance"] = _public(issuance)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, data)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：取消待认领授权并将未用额度返回来源账户。
@router.post("/access-key-issuances/{issuance_id}/cancel")
async def cancel_access_key_issuance(
    issuance_id: int,
    request: Request,
    body: dict[str, Any] = Body(default={}),
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """取消待认领授权并将未用额度返回来源账户。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # cancel_pending 内部按 operator scope 和签发状态执行幂等退款。
        issuance = await AccessKeyLifecycleService(SqlAlchemyGovernanceRepository(db)).cancel_pending(
            principal=_principal(current_user, owner),
            issuance_id=issuance_id,
            reason=body.get("reason", "cancelled_by_operator"),
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, issuance)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(issuance))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：按角色分页查询访问 Key 的公开元数据，不返回秘密摘要。
@router.get("/access-keys")
async def list_access_keys(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """按角色分页查询访问 Key 的公开元数据，不返回秘密摘要。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [AccessKey.enterprise_id == owner]
        # Key 列表只返回公开元数据，员工/部门管理员的条件不能被空部门身份绕过。
        if getattr(current_user, "role", None) == "employee":
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(AccessKey.owner_user_id == current_user.id)
        # 根据 getattr(current_user, 'role', None) == 'department_admin' 选择对应业务分支。
        elif getattr(current_user, "role", None) == "department_admin":
            # 根据 current_user.department_id is None 选择对应业务分支。
            if current_user.department_id is None:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                conditions.append(AccessKey.id == -1)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                conditions.append(_department_access_key_condition(owner, current_user.department_id))
        # 根据 not _can_read_access_key_records(current_user) 选择对应业务分支。
        elif not _can_read_access_key_records(current_user):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(AccessKey.id == -1)
        # 准备 total，作为当前流程的中间状态或输出数据。
        total = await db.scalar(select(func.count()).select_from(AccessKey).where(*conditions)) or 0
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(AccessKey)
                    .where(*conditions)
                    .order_by(AccessKey.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 名称只从已授权的当前页派生，不扩张员工的主体目录读取能力。
        subject_names = await _access_key_subject_names(db, owner, rows)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            _page(
                [
                    dict(_public(row, hidden={"key_hash", "pepper_key_id"}), subject_name=subject_names.get(row.id))
                    for row in rows
                ],
                page=page,
                per_page=per_page,
                total=int(total),
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：轮换访问 Key 秘密并返回新秘密一次。
@router.post("/access-keys/{key_id}/rotate")
async def rotate_access_key(
    key_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """轮换访问 Key 秘密并返回新秘密一次。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 调用 rotate 获取 (key, raw_key)，供后续业务分支继续处理。
        key, raw_key = await AccessKeyLifecycleService(SqlAlchemyGovernanceRepository(db)).rotate(
            principal=_principal(current_user, owner), key_id=key_id
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, key)
        # rotate 和 claim 一样只在当前成功响应中暴露新明文。
        data = _public(key, hidden={"key_hash", "pepper_key_id"})
        # 准备 data['key']，作为当前流程的中间状态或输出数据。
        data["key"] = raw_key
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, data)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：吊销访问 Key；存在未完成请求时返回可重试的排空冲突。
@router.post("/access-keys/{key_id}/revoke")
async def revoke_access_key(
    key_id: int,
    request: Request,
    body: dict[str, Any] = Body(default={}),
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """吊销访问 Key；存在未完成请求时返回可重试的排空冲突。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 仅成功进入排空的专用结果可提交；提交失败继续由外层异常边界回滚。
        try:
            # 异步调用完成后保留 key，供 revoke_access_key 后续步骤使用
            key = await AccessKeyLifecycleService(SqlAlchemyGovernanceRepository(db)).revoke(
                principal=_principal(current_user, owner),
                key_id=key_id,
                reason=body.get("reason", "revoked_by_operator"),
            )
        # 捕获此处列出的异常，按该分支的规则处理失败
        except AccessKeyRevocationDraining as draining:
            # 保留 revoking 阻止新认证，不退款、不消除未决责任；用户结算后再撤销。
            await db.commit()
            # 将 _error、request、draining 交还调用方，作为 revoke_access_key 的处理结果
            return _error(request, draining)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, key)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(key, hidden={"key_hash", "pepper_key_id"}))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)

    # 非业务异常（含排空提交失败）也必须释放事务，不能留下部分撤销写入。
    except Exception:
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 终止 revoke_access_key 此条失败路径，将异常交给调用方决定后续处理
        raise


# 业务意图：按租户和角色可见范围分页查询项目。
@router.get("/projects")
async def list_projects(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword: str = "",
    active_only: bool = False,
) -> JSONResponse:
    """按租户和角色可见范围分页查询项目。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [Project.enterprise_id == owner]
        if active_only:
            conditions.append(Project.lifecycle == "active")
        visibility = _project_visibility_condition(current_user, owner)
        # 角色可见性条件先于关键字和分页条件叠加，确保搜索不能越过项目范围。
        if visibility is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(visibility)
        # 根据 keyword.strip() 选择对应业务分支。
        if keyword.strip():
            # 准备 pattern，作为当前流程的中间状态或输出数据。
            pattern = f"%{keyword.strip()}%"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(or_(Project.code.ilike(pattern), Project.name.ilike(pattern)))
        # 准备 total，作为当前流程的中间状态或输出数据。
        total = await db.scalar(select(func.count()).select_from(Project).where(*conditions)) or 0
        # 列表和总数复用同一条件，前端分页不会出现数量与内容不一致。
        rows = list(
            (
                await db.execute(
                    select(Project)
                    .where(*conditions)
                    .order_by(Project.id)
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _page([_public(row) for row in rows], page=page, per_page=per_page, total=int(total)))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：创建计划态项目，并记录项目经理和前置项目关系。
@router.post("/projects")
async def create_project(
    request: Request,
    body: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建计划态项目，并记录项目经理和前置项目关系。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.get("enterprise_id"))
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, {"admin", "enterprise_owner", "finance_admin"})
        # 项目初始状态固定为 planned，生命周期只能由后续专用路由推进。
        await require_project_manager(db, owner, body["project_manager_id"])
        # 调用 Project 获取 project，供后续业务分支继续处理。
        project = Project(
            enterprise_id=owner,
            code=body["code"],
            name=body["name"],
            project_manager_id=body["project_manager_id"],
            predecessor_project_id=body.get("predecessor_project_id"),
            lifecycle="planned",
            start_at=None,
            description=body.get("description"),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(project)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, project)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(project), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (GovernanceError, KeyError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc if isinstance(exc, GovernanceError) else "project_invalid", str(exc), 400)


# 业务意图：解析项目冻结的父额度账户，并校验调用方提供的版本。
async def _derive_project_source(db: AsyncSession, project: Project, current_user: User, expected: int | None) -> int:
    """解析项目冻结的父额度账户，并校验调用方提供的版本。"""
    # 调用 scalar 获取 existing，供后续业务分支继续处理。
    existing = await db.scalar(
        select(QuotaAccount).where(
            QuotaAccount.enterprise_id == project.enterprise_id,
            QuotaAccount.project_id == project.id,
            QuotaAccount.scope_type == "project",
        )
    )
    # 根据 existing is not None 选择对应业务分支。
    if existing is not None:
        # 已冻结父账户时以它为唯一事实，客户端传入的 expected 只用于冲突检测。
        parent_id = existing.parent_quota_account_id
        # 根据 expected is not None and expected != parent_id 选择对应业务分支。
        if expected is not None and expected != parent_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_source_version_conflict",
                "expected parent quota account does not match the frozen parent",
                status_code=409,
            )
        # 根据 parent_id is None 选择对应业务分支。
        if parent_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_source_not_found", "project funding source could not be derived", status_code=404
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return parent_id
    # 根据 getattr(current_user, 'role', None) == 'project_manager' 选择对应业务分支。
    if getattr(current_user, "role", None) == "project_manager":
        # 尚未建项目账户时，项目经理从自己的 manager 账户供资。
        source = await db.scalar(
            select(QuotaAccount.id).where(
                QuotaAccount.enterprise_id == project.enterprise_id,
                QuotaAccount.scope_type == "project_manager",
                QuotaAccount.user_id == current_user.id,
            )
        )
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 企业级角色默认从企业根账户供资，后续 service 仍会锁定并校验账户层级。
        source = await db.scalar(
            select(QuotaAccount.id).where(
                QuotaAccount.enterprise_id == project.enterprise_id,
                QuotaAccount.scope_type == "enterprise",
                QuotaAccount.subject_key == f"enterprise:{project.enterprise_id}",
            )
        )
    # 根据 source is None 选择对应业务分支。
    if source is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError("quota_source_not_found", "project funding source could not be derived", status_code=404)
    # 根据 expected is not None and expected != source 选择对应业务分支。
    if expected is not None and expected != source:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GovernanceError(
            "quota_source_version_conflict",
            "expected parent quota account does not match derived source",
            status_code=409,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return source


# 业务意图：将合法资金源额度分配到项目账户。
@router.post("/projects/{project_id}/quota-allocations")
async def project_quota_allocation(
    project_id: int,
    request: Request,
    body: ProjectQuotaAllocationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """将合法资金源额度分配到项目账户。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.enterprise_id)
        # 调用 scalar 获取 project，供后续业务分支继续处理。
        project = await db.scalar(select(Project).where(Project.enterprise_id == owner, Project.id == project_id))
        # 先确认项目属于当前租户，再解析其不可变父账户并执行分配。
        if project is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("project_not_found", "project was not found", status_code=404)
        # 调用 _derive_project_source 获取 source，供后续业务分支继续处理。
        source = await _derive_project_source(db, project, current_user, body.source_quota_account_id)
        # 调用 resolve_active_reason 获取 reason，供后续业务分支继续处理。
        reason = await OperationReasonService(SqlAlchemyGovernanceRepository(db)).resolve_active_reason(
            owner,
            OperationReasonScene.PROJECT_QUOTA_ALLOCATION,
            body.operation_reason_code,
            body.note,
        )
        # 调用 model_dump 获取 payload，供后续业务分支继续处理。
        payload = body.model_dump(mode="json", exclude_none=True)
        # 调用 allocate_to_project 获取 account，供后续业务分支继续处理。
        account = await allocate_to_project(
            db,
            user=current_user,
            enterprise_id=owner,
            project_id=project_id,
            source_account_id=source,
            amount=body.amount_quota_eq,
            operation_reason=reason,
            note=reason.note,
            idempotency_key=_idempotency(request.headers.get("Idempotency-Key"), payload),
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, account)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(account), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：按显式方向和正数金额调整项目账户。
@router.post("/projects/{project_id}/quota-adjustments")
async def project_quota_adjustment(
    project_id: int,
    request: Request,
    body: ProjectQuotaAdjustmentRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """按显式方向和正数金额调整项目账户。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.enterprise_id)
        # 调用 scalar 获取 project，供后续业务分支继续处理。
        project = await db.scalar(select(Project).where(Project.enterprise_id == owner, Project.id == project_id))
        # 根据 project is None 选择对应业务分支。
        if project is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("project_not_found", "project was not found", status_code=404)
        # 调用 scalar 获取 account，供后续业务分支继续处理。
        account = await db.scalar(
            select(QuotaAccount).where(
                QuotaAccount.enterprise_id == owner,
                QuotaAccount.project_id == project_id,
                QuotaAccount.scope_type == "project",
            )
        )
        # 项目调整只能围绕已建立且有冻结父级的项目账户进行。
        if account is None or account.parent_quota_account_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("project_quota_account_missing", "project has no quota account", status_code=404)
        # 准备 parent，作为当前流程的中间状态或输出数据。
        parent = account.parent_quota_account_id
        # 根据 body.source_quota_account_id not in {None, parent} 选择对应业务分支。
        if body.source_quota_account_id not in {None, parent}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "quota_source_version_conflict", "source does not match frozen parent", status_code=409
            )
        # 准备 scene，作为当前流程的中间状态或输出数据。
        scene = (
            OperationReasonScene.PROJECT_QUOTA_ADJUSTMENT_CREDIT
            if body.direction == "credit"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else OperationReasonScene.PROJECT_QUOTA_ADJUSTMENT_DEBIT
        )
        # credit/debit 的原因场景与最终账务方向保持一一对应。
        reason = await OperationReasonService(SqlAlchemyGovernanceRepository(db)).resolve_active_reason(
            owner, scene, body.operation_reason_code, body.note
        )
        # 调用 model_dump 获取 payload，供后续业务分支继续处理。
        payload = body.model_dump(mode="json", exclude_none=True)
        # 调用 adjust_project_quota 获取 result，供后续业务分支继续处理。
        result = await adjust_project_quota(
            db,
            user=current_user,
            enterprise_id=owner,
            project_id=project_id,
            project_account_id=account.id,
            counterparty_account_id=parent,
            direction=body.direction,
            amount=body.amount_quota_eq,
            operation_reason=reason,
            note=reason.note,
            idempotency_key=_idempotency(request.headers.get("Idempotency-Key"), payload),
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, {"amount_quota_eq": result})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：分页查询项目下按部门版本化的额度分配。
@router.get("/projects/{project_id}/department-allocations")
async def list_project_department_allocations(
    project_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = 1,
    per_page: int = 20,
    keyword: str = "",
    status: str | None = None,
) -> JSONResponse:
    """分页查询项目下按部门版本化的额度分配。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [
            ProjectDepartmentAllocation.enterprise_id == owner,
            ProjectDepartmentAllocation.project_id == project_id,
        ]
        # 调用 getattr 获取 role，供后续业务分支继续处理。
        role = getattr(current_user, "role", None)
        # 根据 role == 'department_admin' 选择对应业务分支。
        if role == "department_admin":
            # 部门管理员只看自己部门的项目分配版本。
            department_id = getattr(current_user, "department_id", None)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(
                ProjectDepartmentAllocation.department_id == department_id
                if department_id is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else ProjectDepartmentAllocation.id == -1
            )
        # 根据 role == 'project_manager' 选择对应业务分支。
        elif role == "project_manager":
            # 项目经理只看本人管理项目下的 allocation。
            managed_project_ids = select(Project.id).where(
                Project.enterprise_id == owner,
                Project.project_manager_id == getattr(current_user, "id", None),
            )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ProjectDepartmentAllocation.project_id.in_(managed_project_ids))
        # 根据 role not in {'admin', 'enterprise_owner', 'finance_admin'} 选择对应业务分支。
        elif role not in {"admin", "enterprise_owner", "finance_admin"}:
            # 未授权角色命中空条件，默认不返回任何分配版本。
            conditions.append(ProjectDepartmentAllocation.id == -1)
        # 根据 status 选择对应业务分支。
        if status:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ProjectDepartmentAllocation.status == status)
        # 根据 keyword.strip() 选择对应业务分支。
        if keyword.strip():
            # 部门关键字通过子查询筛选，避免直接 join 造成分页重复行。
            pattern = f"%{keyword.strip()}%"
            # 调用 where 获取 department_ids，供后续业务分支继续处理。
            department_ids = select(Department.id).where(
                Department.enterprise_id == owner,
                or_(Department.code.ilike(pattern), Department.name.ilike(pattern)),
            )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ProjectDepartmentAllocation.department_id.in_(department_ids))
        # 准备 total，作为当前流程的中间状态或输出数据。
        total = await db.scalar(select(func.count()).select_from(ProjectDepartmentAllocation).where(*conditions)) or 0
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(ProjectDepartmentAllocation)
                    .where(*conditions)
                    .order_by(
                        ProjectDepartmentAllocation.allocation_version,
                        ProjectDepartmentAllocation.id,
                    )
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            _page([_public(row) for row in rows], page=page, per_page=per_page, total=int(total)),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：创建项目到部门的额度分配并建立对应子账户。
@router.post("/projects/{project_id}/department-allocations")
async def create_project_department_allocation(
    project_id: int,
    request: Request,
    body: ProjectDepartmentAllocationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建项目到部门的额度分配并建立对应子账户。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.enterprise_id)
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, {"admin", "enterprise_owner", "finance_admin", "project_manager"})
        account_id = body.project_quota_account_id
        # 根据 account_id is None 选择对应业务分支。
        if account_id is None:
            # 未传项目账户时按租户和项目唯一关系自动推导。
            account_id = await db.scalar(
                select(QuotaAccount.id).where(
                    QuotaAccount.enterprise_id == owner,
                    QuotaAccount.project_id == project_id,
                    QuotaAccount.scope_type == "project",
                )
            )
        # 根据 account_id is None 选择对应业务分支。
        if account_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError("project_quota_account_missing", "project has no quota account", status_code=404)
        # 调用 resolve_active_reason 获取 reason，供后续业务分支继续处理。
        reason = await OperationReasonService(SqlAlchemyGovernanceRepository(db)).resolve_active_reason(
            owner,
            OperationReasonScene.PROJECT_DEPARTMENT_ALLOCATION,
            body.operation_reason_code,
            body.note,
        )
        # 调用 model_dump 获取 payload，供后续业务分支继续处理。
        payload = body.model_dump(mode="json", exclude_none=True)
        # service 负责锁项目资金树、复用 allocation 版本并按幂等键写入转账。
        allocation = await allocate_project_to_department(
            db,
            user=current_user,
            enterprise_id=owner,
            project_id=project_id,
            department_id=body.department_id,
            project_account_id=account_id,
            amount=body.amount_quota_eq,
            operation_reason=reason,
            note=reason.note,
            idempotency_key=_idempotency(request.headers.get("Idempotency-Key"), payload),
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, allocation)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(allocation), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：将项目置为 closing，停止普通项目资金操作。
@router.post("/projects/{project_id}/activate")
async def activate_project_route(
    project_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Explicitly activate a planned project. Funding alone never changes its lifecycle."""
    from app.core.transaction import transactional_session

    try:
        owner = _enterprise_id(current_user, enterprise_id)
        async with transactional_session(db):
            project = await activate_project(db, user=current_user, enterprise_id=owner, project_id=project_id)
            await db.flush()
            result = _public(project)
        return _response(request, result)
    except GovernanceError as exc:
        return _error(request, exc)


@router.post("/projects/{project_id}/end")
async def end_project(
    project_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """将项目置为 closing，停止普通项目资金操作。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, {"admin", "enterprise_owner", "finance_admin", "project_manager"})
        # end 只改变项目生命周期；实际账户排空由独立 close 路由执行。
        project = await start_project_closing(db, user=current_user, enterprise_id=owner, project_id=project_id)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, project)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(project))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：执行项目 Key 和子账户排空回收，并按幂等键返回关闭记录。
@router.post("/projects/{project_id}/close")
async def close_project_route(
    project_id: int,
    request: Request,
    body: ProjectCloseRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """执行项目 Key 和子账户排空回收，并按幂等键返回关闭记录。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.enterprise_id)
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, {"admin", "enterprise_owner", "finance_admin", "project_manager"})
        # close 先解析 PROJECT_CLOSE 原因，再由服务执行 Key/子账户/项目账户三级回收。
        reason = await OperationReasonService(SqlAlchemyGovernanceRepository(db)).resolve_active_reason(
            owner,
            OperationReasonScene.PROJECT_CLOSE,
            body.operation_reason_code,
            body.note,
        )
        # 调用 model_dump 获取 payload，供后续业务分支继续处理。
        payload = body.model_dump(mode="json", exclude_none=True)
        # 调用 close_project 获取 closure，供后续业务分支继续处理。
        closure = await close_project(
            db,
            user=current_user,
            enterprise_id=owner,
            project_id=project_id,
            idempotency_key=_idempotency(request.headers.get("Idempotency-Key"), payload),
            operation_reason=reason,
            note=reason.note,
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, closure)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(closure))
    except IntegrityError as exc:
        await db.rollback()
        if _duplicate_constraint(exc, "uq_project_quota_closures_idempotency"):
            return _error(request, GovernanceError("idempotency_conflict", "project closure key is already used"))
        raise
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：创建已完成项目的继任项目并保留前置链路。
@router.post("/projects/{project_id}/successor")
async def successor_project_route(
    project_id: int,
    request: Request,
    body: dict[str, Any] = Body(...),
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建已完成项目的继任项目并保留前置链路。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # successor service 会锁定前置项目并要求其已 completed，确保管理链路不被覆盖。
        successor = await create_successor_project(
            db,
            user=current_user,
            enterprise_id=owner,
            predecessor_project_id=project_id,
            code=body["code"],
            name=body["name"],
            project_manager_id=body["project_manager_id"],
            description=body.get("description"),
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, successor)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(successor), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (GovernanceError, KeyError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc if isinstance(exc, GovernanceError) else "project_successor_invalid", str(exc), 400)


# 业务意图：按角色范围分页查询企业部门。
@router.get("/departments")
async def list_departments(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword: str = "",
    page: int = 1,
    per_page: int = 20,
    allocation_project_id: int | None = None,
) -> JSONResponse:
    """按角色范围分页查询企业部门。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [Department.enterprise_id == owner]
        # 调用 getattr 获取 role，供后续业务分支继续处理。
        role = getattr(current_user, "role", None)
        # 根据 role == 'department_admin' 选择对应业务分支。
        candidates = role == "project_manager" and allocation_project_id is not None
        if candidates:
            managed = await db.scalar(
                select(Project.id).where(
                    Project.id == allocation_project_id,
                    Project.enterprise_id == owner,
                    Project.project_manager_id == current_user.id,
                    Project.lifecycle.in_(("planned", "active")),
                )
            )
            if managed is None:
                raise GovernanceError("project_manager_scope_forbidden", "outside managed projects", status_code=403)
            conditions.append(Department.status == "active")
        elif role == "department_admin":
            # 部门管理员只可读取自己的部门。
            conditions.append(Department.id == getattr(current_user, "department_id", None))
        # 根据 role == 'project_manager' 选择对应业务分支。
        elif role == "project_manager":
            # 项目经理通过参与项目的 allocation 反查可见部门。
            managed_project_ids = select(Project.id).where(
                Project.enterprise_id == owner,
                Project.project_manager_id == getattr(current_user, "id", None),
            )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(
                Department.id.in_(
                    select(ProjectDepartmentAllocation.department_id).where(
                        ProjectDepartmentAllocation.enterprise_id == owner,
                        ProjectDepartmentAllocation.project_id.in_(managed_project_ids),
                    )
                )
            )
        # 根据 role not in {'admin', 'enterprise_owner', 'finance_admin'} 选择对应业务分支。
        elif role not in {"admin", "enterprise_owner", "finance_admin"}:
            # 未知或普通角色默认命中空集。
            conditions.append(Department.id == -1)
        # 根据 keyword.strip() 选择对应业务分支。
        if keyword.strip():
            # 部门 code/name 搜索仍叠加在角色范围条件之上。
            pattern = f"%{keyword.strip()}%"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(
                or_(
                    Department.code.ilike(pattern),
                    Department.name.ilike(pattern),
                )
            )
        # 准备 total，作为当前流程的中间状态或输出数据。
        total = await db.scalar(select(func.count()).select_from(Department).where(*conditions)) or 0
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(Department)
                    .where(*conditions)
                    .order_by(Department.id)
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            _page(
                [{"id": row.id, "name": row.name, "code": row.code} if candidates else _public(row) for row in rows],
                page=page,
                per_page=per_page,
                total=int(total),
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


def _department_text(value: Any, *, max_length: int) -> str:
    """规范化部门标识，拒绝缺失、空白、非文本和超出列长度的输入。"""
    # 不把 null、数字或容器强制转成有效名称；首尾空白不计入业务字段长度。
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= max_length:
        # 终止 _department_text 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError(
            "department_payload_invalid",
            "department code and name must be nonblank text within their length limits",
            status_code=400,
        )
    # 创建和编辑使用同一规范化值，避免仅验证去空白结果却存入原始字符串。
    return value.strip()


# 业务意图：创建部门并校验其父部门属于同一企业。
@router.post("/departments")
async def create_department(
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建部门并校验其父部门属于同一企业。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, {"admin", "enterprise_owner"})
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.get("enterprise_id"))
        # 先校验部门列约束，再查询组织关系或创建额度账户，避免无效输入产生副作用。
        code = _department_text(body.get("code"), max_length=64)
        # 经 _department_text 取得 name，供 create_department 后续步骤使用
        name = _department_text(body.get("name"), max_length=128)
        # 调用 get 获取 parent_id，供后续业务分支继续处理。
        parent_id = body.get("parent_department_id")
        # 根据 parent_id is not None 选择对应业务分支。
        if parent_id is not None:
            # 父部门必须在同一企业，防止组织树跨租户挂接。
            parent = await db.scalar(
                select(Department.id).where(
                    Department.id == parent_id,
                    Department.enterprise_id == owner,
                )
            )
            # 根据 parent is None 选择对应业务分支。
            if parent is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernanceError(
                    "parent_department_not_found",
                    "parent department was not found",
                    status_code=404,
                )
        # 调用 Department 获取 department，供后续业务分支继续处理。
        department = Department(
            enterprise_id=owner,
            # 使用已规范化且通过长度校验的部门标识。
            code=code,
            name=name,
            parent_department_id=parent_id,
            admin_user_id=body.get("admin_user_id"),
            status=str(body.get("status") or "active"),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(department)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 根据 department.status == 'active' 选择对应业务分支。
        if department.status == "active":
            # active 部门创建后立即确保其 canonical quota account 存在。
            await QuotaAccountInitializationService(SqlAlchemyGovernanceRepository(db)).ensure_department_account(
                department
            )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, department)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(department), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (GovernanceError, KeyError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(
            request,
            exc if isinstance(exc, GovernanceError) else "department_payload_invalid",
            str(exc),
            400,
        )


# 业务意图：更新部门可变属性并递增版本号。
@router.patch("/departments/{department_id}")
async def update_department(
    department_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """更新部门可变属性并递增版本号。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, {"admin", "enterprise_owner"})
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.get("enterprise_id"))
        # 调用 scalar 获取 department，供后续业务分支继续处理。
        department = await db.scalar(
            select(Department).where(
                Department.id == department_id,
                Department.enterprise_id == owner,
            )
        )
        # 修改目标带企业条件，避免通过 department_id 探测或更新其他租户组织。
        if department is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernanceError(
                "department_not_found",
                "department was not found",
                status_code=404,
            )
        # PATCH 只在传入名称时校验，允许仅切换状态；失败时不能改动对象或版本。
        if "name" in body:
            # 经 _department_text 取得 department.name，供 update_department 后续步骤使用
            department.name = _department_text(body["name"], max_length=128)
        # 编码继续保持不可编辑，其余字段沿用现有白名单。
        for field in ("parent_department_id", "admin_user_id", "status"):
            # 字段白名单保留企业、ID 和历史版本的服务端控制。
            if field in body:
                # 调用 setattr 完成当前阶段的外部交互或状态处理。
                setattr(department, field, body[field])
        # 准备 department.version，作为当前流程的中间状态或输出数据。
        department.version += 1
        # 根据 department.status == 'active' 选择对应业务分支。
        if department.status == "active":
            # 部门重新激活时补建或复用 canonical quota account。
            await QuotaAccountInitializationService(SqlAlchemyGovernanceRepository(db)).ensure_department_account(
                department
            )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, department)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(department))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "create_access_key_issuance",
    "end_project",
    "list_access_key_issuances",
    "list_access_keys",
    "list_quota_accounts",
    "list_quota_cycle_policies",
    "list_quota_cycle_waiting_requests",
    "list_quota_cycles",
    "list_quota_transactions",
    "router",
]
