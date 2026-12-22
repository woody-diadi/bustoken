"""Authenticated audit compliance control-plane APIs.

审计合规控制面 API：摘要、哈希链校验与合规报告。

读取方可以是 admin / enterprise_owner / operations_admin；
发起任务限 admin / enterprise_owner / operations_admin；自定义角色须显式授予对应 function 权限。
operations_admin 默认只读，发起任务必须绑定包含对应 function 权限的自定义角色。
系统/平台范围仅管理员可用。合规报告文件默认保留 AUDIT_COMPLIANCE_REPORT_TTL_DAYS 天（配置默认 7 天）。
"""

# 模块说明：实现 audit_compliance 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 audit_compliance 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any, Literal, TypeVar 依赖，使 audit_compliance 使用标准接口完成其职责
from typing import Any, Literal, TypeVar

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Header, HTTPException, Query

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import FileResponse, Response

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, Field, model_validator

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import SafeJSONResponse, success

# 复用共享边界 app.domains.platform.models.audit_compliance，避免在本模块复制其规则
from app.domains.platform.models.audit_compliance import (
    AuditComplianceReportJob,
    AuditIntegrityVerificationRun,
)

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import (
    can_access_function,
    effective_custom_permissions,
    function_permission_key,
)

# 复用共享边界 app.domains.platform.services.audit_compliance，避免在本模块复制其规则
from app.domains.platform.services.audit_compliance import (
    AuditComplianceError,
    compliance_summary,
    create_integrity_run,
    create_report_job,
    report_path,
    serialize_integrity_run,
    serialize_report_job,
)

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 新合规摘要与任务在 API 边界核对签名组件权益。
from app.domains.platform.services.licensing_enforcement import require_components
from app.utils.time_utils import as_utc


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/audit", tags=["审计合规"])


# 调用 TypeVar 获取 T，供后续业务分支继续处理。
T = TypeVar("T")


# 业务意图：统一响应包裹，用于 Swagger 展示 code/message/data。
class ApiEnvelope[T](BaseModel):
    """统一响应包裹，用于 Swagger 展示 code/message/data。

    Args:
        泛型参数 T: data 字段的具体视图模型。
    """

    # 准备 code，作为当前流程的中间状态或输出数据。
    code: int
    # 准备 message，作为当前流程的中间状态或输出数据。
    message: str
    # 准备 data，作为当前流程的中间状态或输出数据。
    data: T


# 业务意图：哈希链完整性校验任务的返回视图。
class IntegrityVerificationView(BaseModel):
    """哈希链完整性校验任务的返回视图。

    包含范围、热/温/冷覆盖条数、断链结果与时间戳。
    """

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: str
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: str
    # 准备 chain_scope，作为当前流程的中间状态或输出数据。
    chain_scope: str
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None
    # 准备 start_at，作为当前流程的中间状态或输出数据。
    start_at: datetime | None
    # 准备 end_at，作为当前流程的中间状态或输出数据。
    end_at: datetime | None
    # 准备 include_archived，作为当前流程的中间状态或输出数据。
    include_archived: bool
    # 准备 canonicalization_version，作为当前流程的中间状态或输出数据。
    canonicalization_version: str
    # 准备 predecessor_hash，作为当前流程的中间状态或输出数据。
    predecessor_hash: str | None
    # 准备 successor_hash，作为当前流程的中间状态或输出数据。
    successor_hash: str | None
    # 准备 total_records，作为当前流程的中间状态或输出数据。
    total_records: int
    # 准备 hot_records，作为当前流程的中间状态或输出数据。
    hot_records: int
    # 准备 warm_records，作为当前流程的中间状态或输出数据。
    warm_records: int
    # 准备 cold_records，作为当前流程的中间状态或输出数据。
    cold_records: int
    # 准备 broken_records，作为当前流程的中间状态或输出数据。
    broken_records: int
    # 准备 manifest_errors，作为当前流程的中间状态或输出数据。
    manifest_errors: int
    # 准备 archive_read_errors，作为当前流程的中间状态或输出数据。
    archive_read_errors: int
    # 准备 result_detail，作为当前流程的中间状态或输出数据。
    result_detail: dict[str, Any] | None
    # 准备 error_detail，作为当前流程的中间状态或输出数据。
    error_detail: str | None
    # 准备 requested_by，作为当前流程的中间状态或输出数据。
    requested_by: int
    # 准备 retry_of，作为当前流程的中间状态或输出数据。
    retry_of: str | None
    # 准备 started_at，作为当前流程的中间状态或输出数据。
    started_at: datetime | None
    # 准备 finished_at，作为当前流程的中间状态或输出数据。
    finished_at: datetime | None
    # 准备 created_at，作为当前流程的中间状态或输出数据。
    created_at: datetime | None


# 业务意图：合规报告任务的返回视图。
class ComplianceReportView(BaseModel):
    """合规报告任务的返回视图。

    `download_ready` 表示文件已生成且尚未过期。
    """

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: str
    # 准备 report_type，作为当前流程的中间状态或输出数据。
    report_type: str
    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope: str
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None
    # 准备 filter_snapshot，作为当前流程的中间状态或输出数据。
    filter_snapshot: dict[str, Any]
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: str
    # 准备 row_count，作为当前流程的中间状态或输出数据。
    row_count: int
    # 准备 file_sha256，作为当前流程的中间状态或输出数据。
    file_sha256: str | None
    # 准备 requested_by，作为当前流程的中间状态或输出数据。
    requested_by: int
    # 准备 retry_of，作为当前流程的中间状态或输出数据。
    retry_of: str | None
    # 准备 expires_at，作为当前流程的中间状态或输出数据。
    expires_at: datetime | None
    # 准备 error_detail，作为当前流程的中间状态或输出数据。
    error_detail: str | None
    # 准备 started_at，作为当前流程的中间状态或输出数据。
    started_at: datetime | None
    # 准备 finished_at，作为当前流程的中间状态或输出数据。
    finished_at: datetime | None
    # 准备 created_at，作为当前流程的中间状态或输出数据。
    created_at: datetime | None
    # 准备 download_ready，作为当前流程的中间状态或输出数据。
    download_ready: bool


# 业务意图：审计存储分层计数摘要。
class StorageSummary(BaseModel):
    """审计存储分层计数摘要。"""

    # 准备 hot，作为当前流程的中间状态或输出数据。
    hot: int
    # 准备 warm，作为当前流程的中间状态或输出数据。
    warm: int
    # 准备 cold，作为当前流程的中间状态或输出数据。
    cold: int
    # 准备 manifests，作为当前流程的中间状态或输出数据。
    manifests: int


# 业务意图：合规总览摘要，含特权操作数、近 30 天量与最新校验。
class ComplianceSummaryView(BaseModel):
    """合规总览摘要，含特权操作数、近 30 天量与最新校验。"""

    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope: str
    # 准备 total_logs，作为当前流程的中间状态或输出数据。
    total_logs: int
    # 准备 privileged_operations，作为当前流程的中间状态或输出数据。
    privileged_operations: int
    # 准备 last_30_days，作为当前流程的中间状态或输出数据。
    last_30_days: int
    # 准备 storage，作为当前流程的中间状态或输出数据。
    storage: StorageSummary
    # 准备 latest_verification，作为当前流程的中间状态或输出数据。
    latest_verification: IntegrityVerificationView | None
    # 准备 watermark_at，作为当前流程的中间状态或输出数据。
    watermark_at: datetime
    # 准备 data_fresh_until，作为当前流程的中间状态或输出数据。
    data_fresh_until: datetime
    # 准备 is_stale，作为当前流程的中间状态或输出数据。
    is_stale: bool
    # 准备 definition_version，作为当前流程的中间状态或输出数据。
    definition_version: str


# 业务意图：完整性校验任务的分页结果。
class IntegrityVerificationPage(BaseModel):
    """完整性校验任务的分页结果。"""

    # 准备 items，作为当前流程的中间状态或输出数据。
    items: list[IntegrityVerificationView]
    # 准备 total，作为当前流程的中间状态或输出数据。
    total: int
    # 准备 page，作为当前流程的中间状态或输出数据。
    page: int
    # 准备 per_page，作为当前流程的中间状态或输出数据。
    per_page: int


# 业务意图：合规报告任务的分页结果。
class ComplianceReportPage(BaseModel):
    """合规报告任务的分页结果。"""

    # 准备 items，作为当前流程的中间状态或输出数据。
    items: list[ComplianceReportView]
    # 准备 total，作为当前流程的中间状态或输出数据。
    total: int
    # 准备 page，作为当前流程的中间状态或输出数据。
    page: int
    # 准备 per_page，作为当前流程的中间状态或输出数据。
    per_page: int


# 业务意图：发起哈希链校验的请求体。
class IntegrityVerificationCreate(BaseModel):
    """发起哈希链校验的请求体。

    `system` 范围禁止带 enterprise_id；`enterprise` 范围必须带 enterprise_id。
    时间窗口若同时传入，`end_at` 必须晚于 `start_at`。
    """

    # 准备 chain_scope，作为当前流程的中间状态或输出数据。
    chain_scope: Literal["system", "enterprise"]
    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 准备 start_at，作为当前流程的中间状态或输出数据。
    start_at: datetime | None = None
    # 准备 end_at，作为当前流程的中间状态或输出数据。
    end_at: datetime | None = None
    # 准备 include_archived，作为当前流程的中间状态或输出数据。
    include_archived: bool = True

    # 业务意图：校验哈希链任务的范围与时间窗。
    @model_validator(mode="after")
    def validate_scope_and_range(self):
        """校验哈希链任务的范围与时间窗。

        Returns:
            校验后的模型自身。

        Raises:
            ValueError: 范围与企业 ID 不匹配，或结束时间不晚于开始时间。
        """
        # 根据 self.chain_scope == 'system' and self.enterprise_id is not None 选择对应业务分支。
        if self.chain_scope == "system" and self.enterprise_id is not None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("system scope cannot include enterprise_id")
        # 根据 self.chain_scope == 'enterprise' and self.enterprise_id is None 选择对应业务分支。
        if self.chain_scope == "enterprise" and self.enterprise_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("enterprise scope requires enterprise_id")
        # 根据 self.start_at and self.end_at and (as_utc(self.end_at) <= as_utc(self.start_at)) 选择对应业务分支。
        if self.start_at and self.end_at and as_utc(self.end_at) <= as_utc(self.start_at):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("end_at must be later than start_at")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self


# 业务意图：发起合规报告的请求体。
class ComplianceReportCreate(BaseModel):
    """发起合规报告的请求体。

    报表类型为 access_control / privileged_operations / risk_access。
    `risk_rule` 与 `severity` 仅允许配 `report_type=risk_access`。
    """

    # 准备 report_type，作为当前流程的中间状态或输出数据。
    report_type: Literal["access_control", "privileged_operations", "risk_access"]
    # 准备 scope_type，作为当前流程的中间状态或输出数据。
    scope_type: Literal["system", "enterprise", "platform"] = "enterprise"
    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 准备 start_at，作为当前流程的中间状态或输出数据。
    start_at: datetime | None = None
    # 准备 end_at，作为当前流程的中间状态或输出数据。
    end_at: datetime | None = None
    # 调用 Field 获取 user_id，供后续业务分支继续处理。
    user_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 resource_type，供后续业务分支继续处理。
    resource_type: str = Field(default="", max_length=64)
    # 调用 Field 获取 action，供后续业务分支继续处理。
    action: str = Field(default="", max_length=64)
    # 调用 Field 获取 response_status，供后续业务分支继续处理。
    response_status: int | None = Field(default=None, ge=100, le=599)
    # 准备 risk_rule，作为当前流程的中间状态或输出数据。
    risk_rule: (
        Literal[
            "failed_access",
            "outside_working_hours",
            "sensitive_resource",
            "repeated_failures",
            "high_frequency",
            "unusual_ip",
        ]
        | None
    ) = None
    # 准备 severity，作为当前流程的中间状态或输出数据。
    severity: Literal["low", "medium", "high", "critical"] | None = None

    # 业务意图：校验报告任务的范围、时间窗与风险筛选。
    @model_validator(mode="after")
    def validate_scope_and_range(self):
        """校验报告任务的范围、时间窗与风险筛选。

        Returns:
            校验后的模型自身。

        Raises:
            ValueError: 范围不合法、时间窗无效，或风险筛选用在非 risk_access 报表上。
        """
        # 根据 self.scope_type in {'system', 'platform'} and self.enterprise_id is not None 选择对应业务分支。
        if self.scope_type in {"system", "platform"} and self.enterprise_id is not None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("system/platform scope cannot include enterprise_id")
        # 根据 self.scope_type == 'enterprise' and self.enterprise_id is None 选择对应业务分支。
        if self.scope_type == "enterprise" and self.enterprise_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("enterprise scope requires enterprise_id")
        # 根据 self.start_at and self.end_at and (as_utc(self.end_at) <= as_utc(self.start_at)) 选择对应业务分支。
        if self.start_at and self.end_at and as_utc(self.end_at) <= as_utc(self.start_at):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("end_at must be later than start_at")
        # 根据 self.report_type != 'risk_access' and (self.risk_rule or self.severity) 选择对应业务分支。
        if self.report_type != "risk_access" and (self.risk_rule or self.severity):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("risk filters require report_type=risk_access")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self


# 业务意图：判断是否可以阅读合规控制面。
def _is_compliance_reader(user: User) -> bool:
    """判断是否可以阅读合规控制面。

    Args:
        user: 当前登录用户。

    Returns:
        admin / enterprise_owner / operations_admin 为 True。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return user.is_admin() or user.is_enterprise_owner() or user.is_operations_admin()


# 业务意图：判断是否可以发起校验或报告任务。
def _can_launch(user: User, route_name: str) -> bool:
    """判断是否可以发起校验或报告任务。

    operations_admin 必须由自定义角色授予本次任务的 function 权限。
    enterprise_owner 绑定自定义角色时也受该角色的具体操作权限限制。

    Args:
        user: 当前登录用户。
        route_name: 本次任务对应的接口名称。

    Returns:
        允许发起时为 True。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        user.is_admin()
        or (user.is_enterprise_owner() and can_access_function(user, route_name))
        or (
            # 运维管理员默认只读；要发起任务必须额外拥有自定义权限码。
            user.is_operations_admin() and function_permission_key(route_name) in effective_custom_permissions(user)
        )
    )


# 业务意图：要求当前用户具备合规读取权限。
def _require_reader(user: User) -> None:
    """要求当前用户具备合规读取权限。

    Raises:
        HTTPException: 403 `AUDIT_COMPLIANCE_FORBIDDEN`。
    """
    # 根据 not _is_compliance_reader(user) 选择对应业务分支。
    if not _is_compliance_reader(user):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=403, detail="AUDIT_COMPLIANCE_FORBIDDEN")


# 业务意图：要求当前用户具备发起合规任务的权限。
def _require_launcher(user: User, route_name: str) -> None:
    """要求当前用户具备发起合规任务的权限。

    Raises:
        HTTPException: 403 `AUDIT_COMPLIANCE_FORBIDDEN`。
    """
    # 用 _can_launch、user、route_name 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not _can_launch(user, route_name):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=403, detail="AUDIT_COMPLIANCE_FORBIDDEN")


# 业务意图：校验系统/平台/企业范围是否越权。
def _enforce_scope(user: User, *, scope_type: str, enterprise_id: int | None) -> None:
    """校验系统/平台/企业范围是否越权。

    系统与平台范围只允许管理员；非管理员只能操作本企业。

    Raises:
        HTTPException: 403 `AUDIT_SCOPE_FORBIDDEN`。
    """
    # 根据 scope_type in {'system', 'platform'} 选择对应业务分支。
    if scope_type in {"system", "platform"}:
        # 系统/平台链跨企业，只能由平台管理员发起。
        if not user.is_admin():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise HTTPException(status_code=403, detail="AUDIT_SCOPE_FORBIDDEN")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 根据 not user.is_admin() and enterprise_id != user.enterprise_id 选择对应业务分支。
    if not user.is_admin() and enterprise_id != user.enterprise_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=403, detail="AUDIT_SCOPE_FORBIDDEN")


# 业务意图：构造列表查询的企业可见范围。
def _visibility_conditions(user: User, model) -> list[Any]:
    """构造列表查询的企业可见范围。

    Args:
        user: 当前用户。
        model: 校验任务或报告任务模型。

    Returns:
        管理员返回空列表；其他角色限定本企业。
    """
    # 根据 user.is_admin() 选择对应业务分支。
    if user.is_admin():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return []
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [model.enterprise_id == user.enterprise_id]


# 业务意图：把合规服务异常翻译成 HTTPException。
def _translate_error(exc: AuditComplianceError) -> HTTPException:
    """把合规服务异常翻译成 HTTPException。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return HTTPException(status_code=exc.status_code, detail=exc.code)


# 业务意图：校验并返回去空后的幂等键。
def _require_idempotency(value: str | None) -> str:
    """校验并返回去空后的幂等键。

    发起类写操作必须携带 `Idempotency-Key`，长度 1 到 128。

    Raises:
        HTTPException: 400 `IDEMPOTENCY_KEY_REQUIRED`。
    """
    # 调用 strip 获取 key，供后续业务分支继续处理。
    key = (value or "").strip()
    # 根据 not key or len(key) > 128 选择对应业务分支。
    if not key or len(key) > 128:
        # 发起类接口靠幂等键防重复入队，空值或超长都拒绝。
        raise HTTPException(status_code=400, detail="IDEMPOTENCY_KEY_REQUIRED")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return key


# 业务意图：返回 202 入队响应，表示异步任务已接收。
def _accepted(data: Any) -> SafeJSONResponse:
    """返回 202 入队响应，表示异步任务已接收。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SafeJSONResponse(
        status_code=202,
        content={"code": 202, "message": "queued", "data": data},
    )


# 业务意图：获取审计合规摘要。
@router.get(
    "/compliance/summary",
    response_model=ApiEnvelope[ComplianceSummaryView],
)
async def get_compliance_summary(
    enterprise_id: int | None = Query(default=None, gt=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """获取审计合规摘要。

    业务用途：展示热/温/冷存量、特权操作数和最近校验。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.get_compliance_summary` + 读取角色；内置能力码 `audit:compliance:read`。
    管理员不传 enterprise_id 时看平台范围；非管理员只能看本企业。
    本接口不写 AuditService 审计日志。

    Args:
        enterprise_id: 管理员可选的企业范围，默认 None 表示平台汇总。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        合规摘要视图。
    """
    # 调用 _require_reader 完成当前阶段的外部交互或状态处理。
    _require_reader(current_user)
    # 根据 current_user.is_admin() 选择对应业务分支。
    if current_user.is_admin():
        # 准备 platform_scope，作为当前流程的中间状态或输出数据。
        platform_scope = enterprise_id is None
        # 准备 scope_enterprise，作为当前流程的中间状态或输出数据。
        scope_enterprise = enterprise_id
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 根据 enterprise_id is not None and enterprise_id != current_user.enterprise_id 选择对应业务分支。
        if enterprise_id is not None and enterprise_id != current_user.enterprise_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise HTTPException(status_code=403, detail="AUDIT_SCOPE_FORBIDDEN")
        # 准备 platform_scope，作为当前流程的中间状态或输出数据。
        platform_scope = False
        # 准备 scope_enterprise，作为当前流程的中间状态或输出数据。
        scope_enterprise = current_user.enterprise_id
    # 历史报告与校验仍可读取；新的跨层摘要计算需要合规组件权益。
    await require_components(db, ("audit.compliance",))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data=await compliance_summary(
            db,
            enterprise_id=scope_enterprise,
            platform_scope=platform_scope,
        )
    )


# 业务意图：发起审计哈希链完整性校验。
@router.post(
    "/integrity-verifications",
    status_code=202,
    response_model=ApiEnvelope[IntegrityVerificationView],
)
async def create_integrity_verification(
    body: IntegrityVerificationCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """发起审计哈希链完整性校验。

    业务用途：异步校验热/温/冷层的前后哈希链。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.create_integrity_verification` + 发起方角色；内置能力码 `audit:compliance:run`。
    审计日志：写入，动作码 `audit.integrity_verification.create`，`is_privileged=True`。
    必须携带 `Idempotency-Key`。

    Args:
        body: 链范围与时间窗。
        idempotency_key: 幂等键，长度 1-128。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        202 入队响应，含校验任务视图。
    """
    # 调用 _require_launcher 完成当前阶段的外部交互或状态处理。
    _require_launcher(current_user, "create_integrity_verification")
    # 调用 _enforce_scope 完成当前阶段的外部交互或状态处理。
    _enforce_scope(current_user, scope_type=body.chain_scope, enterprise_id=body.enterprise_id)
    # 只在新校验入队前准入，已接受的任务会继续完成。
    await require_components(db, ("audit.compliance",))
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 create_integrity_run 获取 run，供后续业务分支继续处理。
        run = await create_integrity_run(
            db,
            requested_by=current_user.id,
            idempotency_key=_require_idempotency(idempotency_key),
            chain_scope=body.chain_scope,
            enterprise_id=body.enterprise_id,
            start_at=body.start_at,
            end_at=body.end_at,
            include_archived=body.include_archived,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except AuditComplianceError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _translate_error(exc) from exc
    # 调用 log 完成当前阶段的外部交互或状态处理。
    await AuditService.log(
        db,
        user_id=current_user.id,
        enterprise_id=body.enterprise_id,
        # 特权操作：发起全链校验。
        action="audit.integrity_verification.create",
        resource_type="audit_integrity_verification",
        resource_id=run.id,
        detail={"chain_scope": body.chain_scope, "include_archived": body.include_archived},
        is_privileged=True,
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 显式加载数据库生成的时间，避免同步序列化触发异步懒加载。
    await db.refresh(run)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _accepted(serialize_integrity_run(run))


# 业务意图：分页查询完整性校验任务。
@router.get(
    "/integrity-verifications",
    response_model=ApiEnvelope[IntegrityVerificationPage],
)
async def list_integrity_verifications(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    status: str = Query(default="", max_length=16),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """分页查询完整性校验任务。

    业务用途：查看历史校验跑批与状态。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.list_integrity_verifications` + 读取角色。
    本接口不写 AuditService 审计日志。

    Args:
        page: 页码，默认 1。
        per_page: 每页条数，默认 20，上限 100。
        status: 任务状态，默认空字符串表示不过滤，最长 16。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        分页任务列表。
    """
    # 调用 _require_reader 完成当前阶段的外部交互或状态处理。
    _require_reader(current_user)
    # 调用 _visibility_conditions 获取 conditions，供后续业务分支继续处理。
    conditions = _visibility_conditions(current_user, AuditIntegrityVerificationRun)
    # 根据 status 选择对应业务分支。
    if status:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(AuditIntegrityVerificationRun.status == status)
    # 准备 total，作为当前流程的中间状态或输出数据。
    total = await db.scalar(select(func.count()).select_from(AuditIntegrityVerificationRun).where(*conditions)) or 0
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        (
            await db.execute(
                select(AuditIntegrityVerificationRun)
                .where(*conditions)
                .order_by(AuditIntegrityVerificationRun.created_at.desc())
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={
            "items": [serialize_integrity_run(row) for row in rows],
            "total": total,
            "page": page,
            "per_page": per_page,
        }
    )


# 业务意图：加载当前用户可见的校验任务。
async def _visible_run(db: AsyncSession, user: User, run_id: str) -> AuditIntegrityVerificationRun:
    """加载当前用户可见的校验任务。

    Raises:
        HTTPException: 404 不存在，或 403 跨范围。
    """
    # 调用 get 获取 run，供后续业务分支继续处理。
    run = await db.get(AuditIntegrityVerificationRun, run_id)
    # 根据 run is None 选择对应业务分支。
    if run is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=404, detail="AUDIT_VERIFICATION_NOT_FOUND")
    # 调用 _enforce_scope 完成当前阶段的外部交互或状态处理。
    _enforce_scope(user, scope_type=run.chain_scope, enterprise_id=run.enterprise_id)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return run


# 业务意图：获取单条完整性校验任务。
@router.get(
    "/integrity-verifications/{run_id}",
    response_model=ApiEnvelope[IntegrityVerificationView],
)
async def get_integrity_verification(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """获取单条完整性校验任务。

    业务用途：查看校验进度、断链统计与错误详情。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.get_integrity_verification` + 读取角色。
    本接口不写 AuditService 审计日志。

    Args:
        run_id: 校验任务 ID。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        校验任务视图。
    """
    # 调用 _require_reader 完成当前阶段的外部交互或状态处理。
    _require_reader(current_user)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=serialize_integrity_run(await _visible_run(db, current_user, run_id)))


# 业务意图：重试已结束的完整性校验。
@router.post(
    "/integrity-verifications/{run_id}/retry",
    status_code=202,
    response_model=ApiEnvelope[IntegrityVerificationView],
)
async def retry_integrity_verification(
    run_id: str,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """重试已结束的完整性校验。

    业务用途：复用原任务的范围和时间窗再跑一次。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.retry_integrity_verification` + 发起方角色。
    审计日志：本接口不写 AuditService（与 create 不同）。
    queued/running 状态不允许重试。

    Args:
        run_id: 原校验任务 ID。
        idempotency_key: 幂等键，长度 1-128。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        202 入队响应。
    """
    # 调用 _require_launcher 完成当前阶段的外部交互或状态处理。
    _require_launcher(current_user, "retry_integrity_verification")
    # 调用 _visible_run 获取 original，供后续业务分支继续处理。
    original = await _visible_run(db, current_user, run_id)
    # 重试会创建新的扫描任务，因此不能借历史任务绕过组件授权。
    await require_components(db, ("audit.compliance",))
    # 根据 original.status in {'queued', 'running'} 选择对应业务分支。
    if original.status in {"queued", "running"}:
        # 跑着的任务不能再开一条重试链，避免重复消耗。
        raise HTTPException(status_code=409, detail="AUDIT_VERIFICATION_ALREADY_RUNNING")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 create_integrity_run 获取 run，供后续业务分支继续处理。
        run = await create_integrity_run(
            db,
            requested_by=current_user.id,
            idempotency_key=_require_idempotency(idempotency_key),
            chain_scope=original.chain_scope,
            enterprise_id=original.enterprise_id,
            start_at=original.start_at,
            end_at=original.end_at,
            include_archived=original.include_archived,
            retry_of=original.id,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except AuditComplianceError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _translate_error(exc) from exc
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 重试任务也含服务端默认字段，提交后加载完整响应所需的列。
    await db.refresh(run)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _accepted(serialize_integrity_run(run))


# 业务意图：发起合规报告异步任务。
@router.post(
    "/compliance-reports",
    status_code=202,
    response_model=ApiEnvelope[ComplianceReportView],
)
async def create_compliance_report(
    body: ComplianceReportCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """发起合规报告异步任务。

    业务用途：按访问控制/特权操作/风险访问规则导出 CSV。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.create_compliance_report` + 发起方角色；内置能力码 `audit:compliance:run`。
    审计日志：写入，动作码 `audit.compliance_report.create`，`is_privileged=True`。

    Args:
        body: 报表类型、范围与筛选条件。
        idempotency_key: 幂等键，长度 1-128。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        202 入队响应。
    """
    # 调用 _require_launcher 完成当前阶段的外部交互或状态处理。
    _require_launcher(current_user, "create_compliance_report")
    # 调用 _enforce_scope 完成当前阶段的外部交互或状态处理。
    _enforce_scope(current_user, scope_type=body.scope_type, enterprise_id=body.enterprise_id)
    # 历史列表和文件下载保留；新报告仅在对应商业组件授权后创建。
    await require_components(db, ("audit.compliance",))
    # 调用 model_dump 获取 filters，供后续业务分支继续处理。
    filters = body.model_dump(mode="json", exclude={"report_type", "scope_type", "enterprise_id"})
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 create_report_job 获取 job，供后续业务分支继续处理。
        job = await create_report_job(
            db,
            requested_by=current_user.id,
            idempotency_key=_require_idempotency(idempotency_key),
            report_type=body.report_type,
            scope_type=body.scope_type,
            enterprise_id=body.enterprise_id,
            filters=filters,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except AuditComplianceError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _translate_error(exc) from exc
    # 调用 log 完成当前阶段的外部交互或状态处理。
    await AuditService.log(
        db,
        user_id=current_user.id,
        enterprise_id=body.enterprise_id,
        # 特权操作：导出合规报表。
        action="audit.compliance_report.create",
        resource_type="audit_compliance_report",
        resource_id=job.id,
        detail={"report_type": body.report_type, "scope_type": body.scope_type},
        is_privileged=True,
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 提交后加载服务端默认字段，避免报告已入队却因序列化失败返回 500。
    await db.refresh(job)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _accepted(serialize_report_job(job))


# 业务意图：分页查询合规报告任务。
@router.get(
    "/compliance-reports",
    response_model=ApiEnvelope[ComplianceReportPage],
)
async def list_compliance_reports(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    status: str = Query(default="", max_length=16),
    report_type: str = Query(default="", max_length=32),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """分页查询合规报告任务。

    业务用途：查看报告生成进度与过期时间。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.list_compliance_reports` + 读取角色。
    本接口不写 AuditService 审计日志。

    Args:
        page: 页码，默认 1。
        per_page: 每页条数，默认 20，上限 100。
        status: 任务状态，默认空字符串表示不过滤，最长 16。
        report_type: 报表类型，默认空字符串表示不过滤，最长 32。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        分页报告列表。
    """
    # 调用 _require_reader 完成当前阶段的外部交互或状态处理。
    _require_reader(current_user)
    # 调用 _visibility_conditions 获取 conditions，供后续业务分支继续处理。
    conditions = _visibility_conditions(current_user, AuditComplianceReportJob)
    # 根据 status 选择对应业务分支。
    if status:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(AuditComplianceReportJob.status == status)
    # 根据 report_type 选择对应业务分支。
    if report_type:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(AuditComplianceReportJob.report_type == report_type)
    # 准备 total，作为当前流程的中间状态或输出数据。
    total = await db.scalar(select(func.count()).select_from(AuditComplianceReportJob).where(*conditions)) or 0
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        (
            await db.execute(
                select(AuditComplianceReportJob)
                .where(*conditions)
                .order_by(AuditComplianceReportJob.created_at.desc())
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={"items": [serialize_report_job(row) for row in rows], "total": total, "page": page, "per_page": per_page}
    )


# 业务意图：加载当前用户可见的合规报告任务。
async def _visible_report(db: AsyncSession, user: User, report_id: str) -> AuditComplianceReportJob:
    """加载当前用户可见的合规报告任务。

    Raises:
        HTTPException: 404 不存在，或 403 跨范围。
    """
    # 调用 get 获取 job，供后续业务分支继续处理。
    job = await db.get(AuditComplianceReportJob, report_id)
    # 根据 job is None 选择对应业务分支。
    if job is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=404, detail="AUDIT_REPORT_NOT_FOUND")
    # 调用 _enforce_scope 完成当前阶段的外部交互或状态处理。
    _enforce_scope(user, scope_type=job.scope_type, enterprise_id=job.enterprise_id)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return job


# 业务意图：获取单条合规报告任务。
@router.get(
    "/compliance-reports/{report_id}",
    response_model=ApiEnvelope[ComplianceReportView],
)
async def get_compliance_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """获取单条合规报告任务。

    业务用途：查看报告状态、SHA-256 与过期时间。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.get_compliance_report` + 读取角色。
    本接口不写 AuditService 审计日志。

    Args:
        report_id: 报告任务 ID。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        报告任务视图。
    """
    # 调用 _require_reader 完成当前阶段的外部交互或状态处理。
    _require_reader(current_user)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=serialize_report_job(await _visible_report(db, current_user, report_id)))


# 业务意图：下载已完成且未过期的合规报告 CSV。
@router.get(
    "/compliance-reports/{report_id}/download",
    response_class=FileResponse,
    responses={202: {"description": "ZIP email export queued"}},
)
async def download_compliance_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """下载已完成且未过期的合规报告 CSV。

    业务用途：取回服务端生成的报表文件。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.download_compliance_report` + 读取角色。
    审计日志：写入，动作码 `audit.compliance_report.download`，`is_privileged=True`。
    保留期限：任务 `expires_at`，默认 7 天；过期或文件缺失返回 410。

    Args:
        report_id: 报告任务 ID。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        CSV 文件响应。
    """
    # 调用 _require_reader 完成当前阶段的外部交互或状态处理。
    _require_reader(current_user)
    # 调用 _visible_report 获取 job，供后续业务分支继续处理。
    job = await _visible_report(db, current_user, report_id)
    # 根据 job.status != 'completed' 选择对应业务分支。
    if job.status != "completed":
        # 根据 job.status == 'expired' 选择对应业务分支。
        if job.status == "expired":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise HTTPException(status_code=410, detail="AUDIT_REPORT_EXPIRED")
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=409, detail="AUDIT_REPORT_NOT_READY")
    # 根据 job.expires_at is None or job.expires_at.replace(tzinfo=timezone.utc) <= datetime… 选择对应业务分支。
    if job.expires_at is None or job.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=410, detail="AUDIT_REPORT_EXPIRED")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 report_path 获取 path，供后续业务分支继续处理。
        path = report_path(job)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except AuditComplianceError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise _translate_error(exc) from exc
    # 根据 not path.is_file() 选择对应业务分支。
    if not path.is_file():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=410, detail="AUDIT_REPORT_EXPIRED")
    # 调用 log 完成当前阶段的外部交互或状态处理。
    await AuditService.log(
        db,
        user_id=current_user.id,
        enterprise_id=job.enterprise_id,
        # 下载本身也算特权访问，要留审计痕迹。
        action="audit.compliance_report.download",
        resource_type="audit_compliance_report",
        resource_id=job.id,
        detail={"report_type": job.report_type, "file_sha256": job.file_sha256},
        is_privileged=True,
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    from app.domains.export_delivery import enqueue
    from app.utils import bulk

    filename = f"audit-compliance-{job.report_type}-{job.id}.csv"
    if job.row_count > bulk.DIRECT_DOWNLOAD_ROWS:
        from app.domains.api_support import ApiBoundaryError

        try:
            return bulk.email_export_response(
                await enqueue(
                    db,
                    current_user,
                    job.enterprise_id,
                    "compliance",
                    {"id": job.id, "file_sha256": job.file_sha256},
                    count=job.row_count,
                    filename=filename,
                )
            )
        except ApiBoundaryError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
    return FileResponse(path, media_type="text/csv", filename=filename)
