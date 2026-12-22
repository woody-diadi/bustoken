"""Current-user UI preference API."""

# 模块说明：实现 preferences 的职责、边界和可观察行为。

# 装配 json 依赖，使 preferences 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 preferences 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.models.user_preference，避免在本模块复制其规则
from app.domains.platform.models.user_preference import UserPreference

# 复用共享边界 app.domains.platform.services.user_preference_service，避免在本模块复制其规则
from app.domains.platform.services.user_preference_service import UserPreferenceService


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/user/preferences", tags=["用户偏好"])

# 准备 _DASHBOARD_KEY，作为当前流程的中间状态或输出数据。
_DASHBOARD_KEY = "dashboard"
# 准备 _MAX_PREFERENCE_BYTES，作为当前流程的中间状态或输出数据。
_MAX_PREFERENCE_BYTES = 64 * 1024


# 业务意图：把用户偏好 ORM 行投影为稳定接口数据，缺失时返回默认空值。
def _preference_data(preference: UserPreference | None) -> dict[str, Any]:
    """把用户偏好 ORM 行投影为稳定接口数据，缺失时返回默认空值。"""
    # 根据 preference is None 选择对应业务分支。
    if preference is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "key": _DASHBOARD_KEY,
            "value": None,
            "revision": 0,
            "updated_at": None,
        }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "key": preference.preference_key,
        "value": preference.preference_value,
        "revision": preference.revision,
        "updated_at": preference.updated_at.isoformat() if preference.updated_at else None,
    }


# 业务意图：检查偏好值能否编码为有限大小的严格 JSON 对象。
def _is_valid_preference(value: dict[str, Any]) -> bool:
    """检查偏好值能否编码为有限大小的严格 JSON 对象。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 encode 获取 encoded，供后续业务分支继续处理。
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return len(encoded) <= _MAX_PREFERENCE_BYTES


# 业务意图：Return the current user's saved dashboard layout, if one exists.
@router.get("/dashboard")
async def get_dashboard_preference(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the current user's saved dashboard layout, if one exists."""
    # 调用 get 获取 preference，供后续业务分支继续处理。
    preference = await UserPreferenceService.get(db, current_user.id, _DASHBOARD_KEY)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=_preference_data(preference))


# 业务意图：Persist the current user's dashboard layout JSON.
@router.put("/dashboard")
async def update_dashboard_preference(
    value: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Persist the current user's dashboard layout JSON."""
    # 根据 not _is_valid_preference(value) 选择对应业务分支。
    if not _is_valid_preference(value):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("COMMON_PARAM_ERROR", 400)
    # 调用 set 获取 preference，供后续业务分支继续处理。
    preference = await UserPreferenceService.set(
        db,
        user_id=current_user.id,
        enterprise_id=current_user.enterprise_id,
        preference_key=_DASHBOARD_KEY,
        value=value,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=_preference_data(preference))


# 业务意图：Delete the current user's dashboard layout; the operation is idempotent.
@router.delete("/dashboard")
async def delete_dashboard_preference(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete the current user's dashboard layout; the operation is idempotent."""
    # 调用 delete 完成当前阶段的外部交互或状态处理。
    await UserPreferenceService.delete(db, current_user.id, _DASHBOARD_KEY)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data={"key": _DASHBOARD_KEY, "value": None, "revision": 0, "updated_at": None})
