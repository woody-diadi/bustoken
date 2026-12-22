"""Admin APIs for notification and report delivery verification."""

# 模块说明：实现 delivery_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Any 依赖，使 delivery_api 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.alerting.delivery_verification，避免在本模块复制其规则
from app.domains.alerting.delivery_verification import DeliveryTestError, test_channel, test_schedule

# 复用共享边界 app.domains.alerting.models，避免在本模块复制其规则
from app.domains.alerting.models import DeliveryTest

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError, enterprise_scope, error_response, public_model, response

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ExportSchedule, NotificationChannel

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["Delivery verification"])
# 准备 ALLOWED_ROLES，作为当前流程的中间状态或输出数据。
ALLOWED_ROLES = {"admin", "enterprise_owner", "operations_admin"}


# 业务意图：校验当前用户是否具备执行通知投递测试的角色。
def _authorize(user: User) -> None:
    """校验当前用户是否具备执行通知投递测试的角色。"""
    # 根据 user.role not in ALLOWED_ROLES 选择对应业务分支。
    if user.role not in ALLOWED_ROLES:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("delivery_test_forbidden", status_code=403)


# 业务意图：从请求体解析并校验当前用户可操作的企业范围。
def _owner(user: User, body: dict[str, Any]) -> int:
    """从请求体解析并校验当前用户可操作的企业范围。"""
    # 调用 get 获取 requested，供后续业务分支继续处理。
    requested = body.get("enterprise_id")
    # 根据 requested is not None and (isinstance(requested, bool) or not isinstance(requeste… 选择对应业务分支。
    if requested is not None and (isinstance(requested, bool) or not isinstance(requested, int)):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("enterprise_id_invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(enterprise_scope(user, requested))


# 业务意图：将投递测试异常转换为统一的 API 错误响应。
def _handle_error(request: Request, exc: Exception) -> JSONResponse:
    """将投递测试异常转换为统一的 API 错误响应。"""
    # 根据 isinstance(exc, DeliveryTestError) 选择对应业务分支。
    if isinstance(exc, DeliveryTestError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc.code, status_code=exc.status_code)
    # 根据 isinstance(exc, ApiBoundaryError) 选择对应业务分支。
    if isinstance(exc, ApiBoundaryError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)
    # 显式终止当前流程并向上层传递可识别的错误。
    raise exc


# 业务意图：执行指定通知渠道的投递测试。
@router.post("/notifications/channels/{channel_id}/tests")
async def create_channel_test(
    channel_id: int,
    request: Request,
    body: dict[str, Any] = Body(default_factory=dict),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """执行指定通知渠道的投递测试。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, body)
        # 调用 scalar 获取 channel，供后续业务分支继续处理。
        channel = await db.scalar(
            select(NotificationChannel).where(
                NotificationChannel.id == channel_id,
                NotificationChannel.enterprise_id == owner,
            )
        )
        # 根据 channel is None 选择对应业务分支。
        if channel is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("notification_channel_not_found", status_code=404)
        # 调用 test_channel 获取 item，供后续业务分支继续处理。
        item = await test_channel(
            db,
            user=current_user,
            enterprise_id=owner,
            channel=channel,
            draft=None,
            recipient=body.get("recipient"),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(item, hidden={"target_hash"}))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ApiBoundaryError, DeliveryTestError) as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _handle_error(request, exc)


# 业务意图：使用草稿配置执行通知渠道的投递测试。
@router.post("/notifications/channel-drafts/tests")
async def create_channel_draft_test(
    request: Request,
    body: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """使用草稿配置执行通知渠道的投递测试。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, body)
        # 调用 test_channel 获取 item，供后续业务分支继续处理。
        item = await test_channel(
            db,
            user=current_user,
            enterprise_id=owner,
            channel=None,
            draft=body,
            recipient=body.get("recipient"),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(item, hidden={"target_hash"}))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ApiBoundaryError, DeliveryTestError) as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _handle_error(request, exc)


# 业务意图：执行指定通知计划的投递测试。
@router.post("/exports/schedules/{schedule_id}/tests")
async def create_schedule_test(
    schedule_id: int,
    request: Request,
    body: dict[str, Any] = Body(default_factory=dict),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """执行指定通知计划的投递测试。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, body)
        # 调用 scalar 获取 schedule，供后续业务分支继续处理。
        schedule = await db.scalar(
            select(ExportSchedule).where(
                ExportSchedule.id == schedule_id,
                ExportSchedule.enterprise_id == owner,
            )
        )
        # 根据 schedule is None 选择对应业务分支。
        if schedule is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("export_schedule_not_found", status_code=404)
        # 调用 test_schedule 获取 item，供后续业务分支继续处理。
        item = await test_schedule(
            db,
            user=current_user,
            enterprise_id=owner,
            schedule=schedule,
            draft=None,
            recipient=body.get("recipient"),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(item, hidden={"target_hash"}))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ApiBoundaryError, DeliveryTestError) as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _handle_error(request, exc)


# 业务意图：使用草稿配置执行通知计划的投递测试。
@router.post("/exports/schedule-drafts/tests")
async def create_schedule_draft_test(
    request: Request,
    body: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """使用草稿配置执行通知计划的投递测试。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, body)
        # 调用 test_schedule 获取 item，供后续业务分支继续处理。
        item = await test_schedule(
            db,
            user=current_user,
            enterprise_id=owner,
            schedule=None,
            draft=body,
            recipient=body.get("recipient"),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(item, hidden={"target_hash"}))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ApiBoundaryError, DeliveryTestError) as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _handle_error(request, exc)


# 业务意图：分页查询当前企业的通知投递测试记录。
@router.get("/delivery-tests")
async def list_delivery_tests(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """分页查询当前企业的通知投递测试记录。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 调用 int 获取 owner，供后续业务分支继续处理。
        owner = int(enterprise_scope(current_user, enterprise_id))
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(DeliveryTest)
                    .where(DeliveryTest.enterprise_id == owner)
                    .order_by(DeliveryTest.created_at.desc(), DeliveryTest.id.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, [public_model(item, hidden={"target_hash"}) for item in rows])
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _handle_error(request, exc)


# 业务意图：读取当前企业指定的通知投递测试结果。
@router.get("/delivery-tests/{test_id}")
async def get_delivery_test(
    test_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """读取当前企业指定的通知投递测试结果。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 调用 int 获取 owner，供后续业务分支继续处理。
        owner = int(enterprise_scope(current_user, enterprise_id))
        # 调用 scalar 获取 item，供后续业务分支继续处理。
        item = await db.scalar(
            select(DeliveryTest).where(
                DeliveryTest.id == test_id,
                DeliveryTest.enterprise_id == owner,
            )
        )
        # 根据 item is None 选择对应业务分支。
        if item is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("delivery_test_not_found", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(item, hidden={"target_hash"}))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _handle_error(request, exc)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
