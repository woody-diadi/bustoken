"""Authorized read-only content integrity verification; detailed evidence remains private."""

# 模块说明：实现 content_integrity_api 的职责、边界和可观察行为。

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import require_admin_or_enterprise_owner

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.domains.integrations.content_integrity_verification，避免在本模块复制其规则
from app.domains.integrations.content_integrity_verification import verify_chain


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter()


# 业务意图：Check a fresh database snapshot after loading independent checkpoints.
@router.get("/integrity")
async def integrity(
    enterprise_id: int | None = Query(None, gt=0),
    max_events: int = Query(10000, ge=1, le=100000),
    user=Depends(require_admin_or_enterprise_owner),
):
    """Check a fresh database snapshot after loading independent checkpoints."""
    # 准备 selected，作为当前流程的中间状态或输出数据。
    selected = enterprise_id if user.is_admin() else user.enterprise_id
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # Authentication may already have opened a repeatable-read snapshot. Verification needs a fresh one.
    async with async_session() as db:
        # 调用 verify_chain 获取 result，供后续业务分支继续处理。
        result = await verify_chain(db, selected, max_events=max_events)
    # 调用 pop 完成当前阶段的外部交互或状态处理。
    result.pop("snapshot", None)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=result)
