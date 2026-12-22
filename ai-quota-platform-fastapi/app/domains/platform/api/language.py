"""语言设置路由。"""

# 模块说明：实现 language 的职责、边界和可观察行为。

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.domains.platform.services.language_service，避免在本模块复制其规则
from app.domains.platform.services.language_service import LanguageService

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import SUPPORTED_LANGUAGES


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["语言设置"])


# 业务意图：获取支持的语言列表。
@router.get("/languages")
async def get_languages():
    """获取支持的语言列表。"""
    # 准备 languages，作为当前流程的中间状态或输出数据。
    languages = [
        {"code": lang.value, "name": "中文" if lang.value == "zh-CN" else "English"} for lang in SUPPORTED_LANGUAGES
    ]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=languages)


# 业务意图：获取当前用户的语言偏好。
@router.get("/user/language")
async def get_user_language(current_user=Depends(get_current_user)):
    """获取当前用户的语言偏好。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data={"language": current_user.preferred_language or "zh-CN"})


# 业务意图：更新当前用户的语言偏好。
@router.put("/user/language")
async def update_user_language(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """更新当前用户的语言偏好。"""
    # 调用 get 获取 language，供后续业务分支继续处理。
    language = body.get("language")
    # 根据 not language 选择对应业务分支。
    if not language:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("COMMON_PARAM_ERROR", 400)

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 update_user_language 完成当前阶段的外部交互或状态处理。
        await LanguageService.update_user_language(db, current_user.id, language)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("COMMON_PARAM_ERROR", 400)

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(message_key="LANGUAGE_UPDATED")
