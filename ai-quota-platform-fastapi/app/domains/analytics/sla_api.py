"""Authenticated SLA operations control-plane API."""

# 模块说明：实现 sla_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime, timedelta 依赖，使 sla_api 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Any, Literal 依赖，使 sla_api 使用标准接口完成其职责
from typing import Any, Literal

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Header, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import FileResponse, JSONResponse

# HTTP instants require an explicit offset; naive UTC is reserved for persistence.
from pydantic import AwareDatetime, BaseModel, Field, model_validator

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import SlaOperationJob

# 复用共享边界 app.domains.analytics.sla_service，避免在本模块复制其规则
from app.domains.analytics.sla_service import (
    account_health_rows,
    create_job,
    create_report_schedule,
    events,
    report_path,
    report_preview,
    serialize_job,
    summary,
    trends,
)

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import (
    ApiBoundaryError,
    commit,
    db_datetime,
    enterprise_scope,
    error_response,
    response,
    utc_now,
)

# Report windows and schedules share the enterprise business calendar.
from app.domains.business_time import inherited_timezone

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ExportSchedule

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.utils.business_calendar，避免在本模块复制其规则
from app.utils.business_calendar import business_period


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/operations/sla", tags=["SLA运维"])

# 调用 frozenset 获取 READ_ROLES，供后续业务分支继续处理。
READ_ROLES = frozenset({"admin", "enterprise_owner", "finance_admin", "operations_admin", "department_admin"})
# 调用 frozenset 获取 PROBE_ROLES，供后续业务分支继续处理。
PROBE_ROLES = frozenset({"admin", "enterprise_owner", "operations_admin"})
# 调用 frozenset 获取 REPORT_ROLES，供后续业务分支继续处理。
REPORT_ROLES = frozenset({"admin", "enterprise_owner", "finance_admin", "operations_admin"})
# 调用 frozenset 获取 SCHEDULE_ROLES，供后续业务分支继续处理。
SCHEDULE_ROLES = frozenset({"admin", "enterprise_owner"})


# 业务意图：定义一次 SLA 探测的企业范围和目标资源。
class SlaProbeCreate(BaseModel):
    """定义一次 SLA 探测的企业范围和目标资源。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 准备 target_type，作为当前流程的中间状态或输出数据。
    target_type: Literal["provider_account", "account_pool"]
    # 调用 Field 获取 target_id，供后续业务分支继续处理。
    target_id: int = Field(gt=0)


# 业务意图：定义 SLA 报告的时间窗口、筛选条件和输出方式。
class SlaReportCreate(BaseModel):
    """定义 SLA 报告的时间窗口、筛选条件和输出方式。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 准备 mode，作为当前流程的中间状态或输出数据。
    mode: Literal["preview", "generate", "schedule"] = "generate"
    # 准备 period，作为当前流程的中间状态或输出数据。
    period: Literal["day", "week", "month"] = "day"
    # 准备 start_at，作为当前流程的中间状态或输出数据。
    start_at: AwareDatetime | None = None
    # 准备 end_at，作为当前流程的中间状态或输出数据。
    end_at: AwareDatetime | None = None
    # 调用 Field 获取 timezone，供后续业务分支继续处理。
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    # 准备 granularity，作为当前流程的中间状态或输出数据。
    granularity: Literal["hour", "day"] = "day"
    # 调用 Field 获取 provider_id，供后续业务分支继续处理。
    provider_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 pool_id，供后续业务分支继续处理。
    pool_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 account_id，供后续业务分支继续处理。
    account_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 model_id，供后续业务分支继续处理。
    model_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 protocol，供后续业务分支继续处理。
    protocol: str | None = Field(default=None, max_length=32)
    # 准备 output_format，作为当前流程的中间状态或输出数据。
    output_format: Literal["csv", "json"] = "csv"
    # 调用 Field 获取 schedule_name，供后续业务分支继续处理。
    schedule_name: str | None = Field(default=None, max_length=128)
    # 准备 schedule_frequency，作为当前流程的中间状态或输出数据。
    schedule_frequency: Literal["daily", "weekly", "monthly"] | None = None
    # 调用 Field 获取 notification_channel_id，供后续业务分支继续处理。
    notification_channel_id: int | None = Field(default=None, gt=0)

    # 业务意图：校验报告时间窗口及 schedule 模式所需的频率。
    @model_validator(mode="after")
    def validate_window(self) -> SlaReportCreate:
        """校验报告时间窗口及 schedule 模式所需的频率。"""
        # 根据 self.start_at is not None and self.end_at is not None and (self.end_at <= self.st… 选择对应业务分支。
        if self.start_at is not None and self.end_at is not None and self.end_at <= self.start_at:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("end_at must be greater than start_at")
        # 根据 self.mode == 'schedule' and self.schedule_frequency is None 选择对应业务分支。
        if self.mode == "schedule" and self.schedule_frequency is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("schedule_frequency is required")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self


# 业务意图：校验用户角色是否属于 SLA 操作允许集合。
def _require_role(user: User, allowed: frozenset[str]) -> None:
    """校验用户角色是否属于 SLA 操作允许集合。"""
    # 根据 getattr(user, 'role', None) not in allowed 选择对应业务分支。
    if getattr(user, "role", None) not in allowed:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("sla_permission_denied", status_code=403)


# 业务意图：解析管理员或企业用户可访问的企业范围。
def _scope(user: User, requested: int | None) -> int | None:
    """解析管理员或企业用户可访问的企业范围。"""
    # 根据 user.role == 'admin' 选择对应业务分支。
    if user.role == "admin":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return requested
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return enterprise_scope(user, requested, required=True)


# 业务意图：把 SLA 查询筛选条件转换为服务层参数。
def _filters(
    *,
    enterprise_id: int | None,
    start_at: datetime | None,
    end_at: datetime | None,
    provider_id: int | None,
    pool_id: int | None,
    account_id: int | None,
    model_id: int | None,
    protocol: str | None,
) -> dict[str, Any]:
    """把 SLA 查询筛选条件转换为服务层参数。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "enterprise_id": enterprise_id,
        "start_at": db_datetime(start_at) if start_at is not None else None,
        "end_at": db_datetime(end_at) if end_at is not None else None,
        "provider_id": provider_id,
        "pool_id": pool_id,
        "account_id": account_id,
        "model_id": model_id,
        "protocol": protocol,
    }


# 业务意图：读取并校验当前用户可见的 SLA 作业。
async def _visible_job(db: AsyncSession, user: User, job_id: str) -> SlaOperationJob:
    """读取并校验当前用户可见的 SLA 作业。"""
    # 调用 get 获取 job，供后续业务分支继续处理。
    job = await db.get(SlaOperationJob, job_id)
    # 根据 job is None 选择对应业务分支。
    if job is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("sla_job_not_found", status_code=404)
    # 根据 user.role != 'admin' and job.enterprise_id != user.enterprise_id 选择对应业务分支。
    if user.role != "admin" and job.enterprise_id != user.enterprise_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("sla_job_not_found", status_code=404)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return job


# 业务意图：返回 SLA 汇总指标及其当前企业范围。
@router.get("/summary")
async def sla_summary(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    provider_id: int | None = Query(None, gt=0),
    pool_id: int | None = Query(None, gt=0),
    account_id: int | None = Query(None, gt=0),
    model_id: int | None = Query(None, gt=0),
    protocol: str | None = Query(None, max_length=32),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """返回 SLA 汇总指标及其当前企业范围。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, READ_ROLES)
        # 调用 _scope 获取 selected，供后续业务分支继续处理。
        selected = _scope(current_user, enterprise_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            await summary(
                db,
                **_filters(
                    enterprise_id=selected,
                    start_at=start_at,
                    end_at=end_at,
                    provider_id=provider_id,
                    pool_id=pool_id,
                    account_id=account_id,
                    model_id=model_id,
                    protocol=protocol,
                ),
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：按小时或按日返回 SLA 趋势指标。
@router.get("/trends")
async def sla_trends(
    request: Request,
    granularity: Literal["hour", "day"] = Query("hour"),
    enterprise_id: int | None = Query(None, gt=0),
    provider_id: int | None = Query(None, gt=0),
    pool_id: int | None = Query(None, gt=0),
    account_id: int | None = Query(None, gt=0),
    model_id: int | None = Query(None, gt=0),
    protocol: str | None = Query(None, max_length=32),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """按小时或按日返回 SLA 趋势指标。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, READ_ROLES)
        # 调用 _scope 获取 selected，供后续业务分支继续处理。
        selected = _scope(current_user, enterprise_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            await trends(
                db,
                granularity=granularity,
                **_filters(
                    enterprise_id=selected,
                    start_at=start_at,
                    end_at=end_at,
                    provider_id=provider_id,
                    pool_id=pool_id,
                    account_id=account_id,
                    model_id=model_id,
                    protocol=protocol,
                ),
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：分页返回账户级 SLA 健康状态。
@router.get("/account-health")
async def sla_account_health(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    provider_id: int | None = Query(None, gt=0),
    pool_id: int | None = Query(None, gt=0),
    account_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """分页返回账户级 SLA 健康状态。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, READ_ROLES)
        # 调用 _scope 获取 selected，供后续业务分支继续处理。
        selected = _scope(current_user, enterprise_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            await account_health_rows(
                db,
                enterprise_id=selected,
                provider_id=provider_id,
                pool_id=pool_id,
                account_id=account_id,
                page=page,
                per_page=per_page,
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：创建一次 SLA 探测作业并返回作业信息。
@router.post("/probes")
async def create_sla_probe(
    request: Request,
    body: SlaProbeCreate,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建一次 SLA 探测作业并返回作业信息。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, PROBE_ROLES)
        # 调用 _scope 获取 selected，供后续业务分支继续处理。
        selected = _scope(current_user, body.enterprise_id)
        # 调用 scalar 获取 existing，供后续业务分支继续处理。
        existing = await db.scalar(
            select(SlaOperationJob).where(
                SlaOperationJob.requested_by == current_user.id,
                SlaOperationJob.idempotency_key == idempotency_key,
            )
        )
        # 根据 existing is not None 选择对应业务分支。
        if existing is not None:
            # 调用 create_job 获取 (job, _created)，供后续业务分支继续处理。
            job, _created = await create_job(
                db,
                user=current_user,
                enterprise_id=selected,
                job_type="probe",
                target_type=body.target_type,
                target_id=body.target_id,
                idempotency_key=idempotency_key,
                filters={},
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return response(request, serialize_job(job), status_code=202)
        # 调用 int 获取 recent，供后续业务分支继续处理。
        recent = int(
            await db.scalar(
                select(func.count())
                .select_from(SlaOperationJob)
                .where(
                    SlaOperationJob.requested_by == current_user.id,
                    SlaOperationJob.job_type == "probe",
                    SlaOperationJob.created_at >= utc_now() - timedelta(minutes=1),
                )
            )
            or 0
        )
        # 根据 recent >= 10 选择对应业务分支。
        if recent >= 10:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("sla_probe_rate_limited", status_code=429)
        # 调用 int 获取 in_flight，供后续业务分支继续处理。
        in_flight = int(
            await db.scalar(
                select(func.count())
                .select_from(SlaOperationJob)
                .where(
                    SlaOperationJob.enterprise_id == selected,
                    SlaOperationJob.job_type == "probe",
                    SlaOperationJob.target_type == body.target_type,
                    SlaOperationJob.target_id == body.target_id,
                    SlaOperationJob.status.in_(("queued", "running")),
                )
            )
            or 0
        )
        # 根据 in_flight 选择对应业务分支。
        if in_flight:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("sla_probe_already_running", status_code=409)
        # 调用 create_job 获取 (job, created)，供后续业务分支继续处理。
        job, created = await create_job(
            db,
            user=current_user,
            enterprise_id=selected,
            job_type="probe",
            target_type=body.target_type,
            target_id=body.target_id,
            idempotency_key=idempotency_key,
            filters={},
        )
        # 根据 created 选择对应业务分支。
        if created:
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="sla.probe.create",
                target_type=body.target_type,
                target_id=body.target_id,
                enterprise_id=selected,
                resource_type="sla_probe",
                resource_id=job.id,
                detail={"target_type": body.target_type, "target_id": body.target_id},
            )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, serialize_job(job), status_code=202)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, ApiBoundaryError(str(exc), status_code=409))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：读取指定 SLA 探测作业的状态和结果。
@router.get("/probes/{probe_id}")
async def get_sla_probe(
    probe_id: str, request: Request, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> JSONResponse:
    """读取指定 SLA 探测作业的状态和结果。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, READ_ROLES)
        # 调用 _visible_job 获取 job，供后续业务分支继续处理。
        job = await _visible_job(db, current_user, probe_id)
        # 根据 job.job_type != 'probe' 选择对应业务分支。
        if job.job_type != "probe":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("sla_probe_not_found", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, serialize_job(job))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：分页查询 SLA 事件记录。
@router.get("/events")
async def sla_events(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """分页查询 SLA 事件记录。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, READ_ROLES)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request, await events(db, enterprise_id=_scope(current_user, enterprise_id), page=page, per_page=per_page)
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：创建预览、生成或定时执行的 SLA 报告作业。
@router.post("/reports")
async def create_sla_report(
    request: Request,
    body: SlaReportCreate,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key", min_length=8, max_length=128),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建预览、生成或定时执行的 SLA 报告作业。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, REPORT_ROLES)
        # 调用 _scope 获取 selected，供后续业务分支继续处理。
        selected = _scope(current_user, body.enterprise_id)
        # 调用 utc_now 获取 now，供后续业务分支继续处理。
        now = utc_now()
        # 准备 defaults，作为当前流程的中间状态或输出数据。
        # Resolve natural periods in the owner calendar; browser timezones cannot change a report.
        zone = await inherited_timezone(db, selected, body.timezone)
        # 经 business_period 取得 (default_start, default_end)，供 create_sla_report 后续步骤使用
        default_start, default_end = business_period(now, zone, "today" if body.period == "day" else body.period)
        # 调用 _filters 获取 filters，供后续业务分支继续处理。
        filters = _filters(
            enterprise_id=selected,
            start_at=body.start_at or default_start,
            end_at=body.end_at or default_end,
            provider_id=body.provider_id,
            pool_id=body.pool_id,
            account_id=body.account_id,
            model_id=body.model_id,
            protocol=body.protocol,
        )
        # 调用 update 完成当前阶段的外部交互或状态处理。
        filters.update({"granularity": body.granularity, "timezone": zone})
        # 根据 body.mode == 'preview' 选择对应业务分支。
        if body.mode == "preview":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return response(request, await report_preview(db, filters))
        # 根据 body.mode == 'schedule' 选择对应业务分支。
        if body.mode == "schedule":
            # 调用 _require_role 完成当前阶段的外部交互或状态处理。
            _require_role(current_user, SCHEDULE_ROLES)
            # 根据 selected is None 选择对应业务分支。
            if selected is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ApiBoundaryError("enterprise_selection_required")
            # 调用 create_report_schedule 获取 schedule，供后续业务分支继续处理。
            schedule = await create_report_schedule(
                db,
                enterprise_id=selected,
                name=body.schedule_name or f"SLA {body.period} report",
                frequency=body.schedule_frequency or "daily",
                timezone_name=zone,
                output_format=body.output_format,
                notification_channel_id=body.notification_channel_id,
                filters={
                    key: value for key, value in filters.items() if key not in {"enterprise_id", "start_at", "end_at"}
                },
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(schedule)
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="sla.report.schedule",
                target_type="export_schedule",
                target_id=schedule.id,
                enterprise_id=selected,
                resource_type="sla_report_schedule",
                resource_id=str(schedule.id),
                detail={"frequency": schedule.frequency, "timezone": schedule.timezone},
            )
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await commit(db)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return response(
                request,
                {
                    "schedule_id": schedule.id,
                    "schedule_code": schedule.schedule_code,
                    "status": schedule.status,
                    "next_run_at": schedule.next_run_at,
                },
                status_code=201,
            )
        # 根据 not idempotency_key 选择对应业务分支。
        if not idempotency_key:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("idempotency_key_required")
        # 调用 create_job 获取 (job, created)，供后续业务分支继续处理。
        job, created = await create_job(
            db,
            user=current_user,
            enterprise_id=selected,
            job_type="report",
            target_type="report",
            target_id=None,
            idempotency_key=idempotency_key,
            filters=filters,
            output_format=body.output_format,
        )
        # 根据 created 选择对应业务分支。
        if created:
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="sla.report.create",
                target_type="sla_report",
                enterprise_id=selected,
                resource_type="sla_report",
                resource_id=job.id,
                detail={"format": body.output_format, "period": body.period},
            )
        # MySQL 插入后需显式加载服务端时间字段，避免响应序列化触发异步隐式查询。
        await commit(db, job)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, serialize_job(job), status_code=202)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, ApiBoundaryError(str(exc), status_code=409))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：分页查询 SLA 报告作业。
@router.get("/reports")
async def list_sla_reports(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """分页查询 SLA 报告作业。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, READ_ROLES)
        # 调用 _scope 获取 selected，供后续业务分支继续处理。
        selected = _scope(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [SlaOperationJob.job_type == "report"]
        # 根据 selected is not None 选择对应业务分支。
        if selected is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(SlaOperationJob.enterprise_id == selected)
        # 调用 int 获取 total，供后续业务分支继续处理。
        total = int(await db.scalar(select(func.count()).select_from(SlaOperationJob).where(*conditions)) or 0)
        # 调用 list 获取 jobs，供后续业务分支继续处理。
        jobs = list(
            (
                await db.execute(
                    select(SlaOperationJob)
                    .where(*conditions)
                    .order_by(SlaOperationJob.created_at.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 调用 list 获取 schedules，供后续业务分支继续处理。
        schedules = list(
            (
                await db.execute(
                    select(ExportSchedule)
                    .where(
                        ExportSchedule.enterprise_id == selected
                        if selected is not None
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else ExportSchedule.id.is_not(None)
                    )
                    .order_by(ExportSchedule.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        # 准备 schedules，作为当前流程的中间状态或输出数据。
        schedules = [schedule for schedule in schedules if (schedule.filter_spec or {}).get("report_type") == "sla"]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "items": [serialize_job(job) for job in jobs],
                "total": total,
                "page": page,
                "per_page": per_page,
                "schedules": [
                    {
                        "id": schedule.id,
                        "name": schedule.name,
                        "frequency": schedule.frequency,
                        "timezone": schedule.timezone,
                        "format": schedule.format,
                        "status": schedule.status,
                        "next_run_at": schedule.next_run_at,
                        "last_run_at": schedule.last_run_at,
                        "last_error_code": schedule.last_error_code,
                    }
                    for schedule in schedules
                ],
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：读取指定 SLA 报告作业的预览或执行结果。
@router.get("/reports/{report_id}")
async def get_sla_report(
    report_id: str, request: Request, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> JSONResponse:
    """读取指定 SLA 报告作业的预览或执行结果。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(current_user, READ_ROLES)
        # 调用 _visible_job 获取 job，供后续业务分支继续处理。
        job = await _visible_job(db, current_user, report_id)
        # 根据 job.job_type != 'report' 选择对应业务分支。
        if job.job_type != "report":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("sla_report_not_found", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, serialize_job(job))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：下载已成功生成的 SLA 报告文件。
@router.get("/reports/{report_id}/download", response_class=FileResponse)
async def download_sla_report(
    report_id: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> FileResponse:
    """下载已成功生成的 SLA 报告文件。"""
    # 调用 _require_role 完成当前阶段的外部交互或状态处理。
    _require_role(current_user, READ_ROLES)
    # 调用 _visible_job 获取 job，供后续业务分支继续处理。
    job = await _visible_job(db, current_user, report_id)
    # 根据 job.job_type != 'report' or job.status != 'succeeded' 选择对应业务分支。
    if job.job_type != "report" or job.status != "succeeded":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("sla_report_not_ready", status_code=409)
    # 调用 report_path 获取 path，供后续业务分支继续处理。
    path = report_path(job)
    # 调用 log 完成当前阶段的外部交互或状态处理。
    await AuditService.log(
        db,
        user_id=current_user.id,
        action="sla.report.download",
        target_type="sla_report",
        enterprise_id=job.enterprise_id,
        resource_type="sla_report",
        resource_id=job.id,
        detail={"file_sha256": job.file_sha256},
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await commit(db)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return FileResponse(
        path, media_type="application/json" if path.suffix == ".json" else "text/csv", filename=path.name
    )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
