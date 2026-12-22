"""Authenticated inbound integration commands."""

# 模块说明：实现 api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 hashlib 依赖，使 api 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 api 使用标准接口完成其职责
import hmac

# 装配 Any 依赖，使 api 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Request

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.ip_utils，避免在本模块复制其规则
from app.core.ip_utils import get_client_ip

# 复用共享边界 app.core.ip_whitelist，避免在本模块复制其规则
from app.core.ip_whitelist import check_ip_in_list

# HMAC 必须基于公共读取器返回的原始字节，不能重编码 JSON。
from app.core.request_body import InputBoundaryError, input_error_response, read_request_bytes, read_request_json

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import OAConfig

# 复用共享边界 app.domains.configuration.secrets，避免在本模块复制其规则
from app.domains.configuration.secrets import read_configuration_secret

# OA 的事务编排复用领域服务，专用排空结果与普通治理错误分别处理。
from app.domains.governance.contracts import GovernanceError

# 复用共享边界 app.domains.integrations.oa_offboarding，避免在本模块复制其规则
from app.domains.integrations.oa_offboarding import process_offboard


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/integrations", tags=["integrations"])


# 业务意图：验证 OA 回调来源，并处理员工停用及其访问密钥回收。
@router.post(
    "/oa/{config_id}/offboard",
    openapi_extra={
        "parameters": [
            {
                "in": "header",
                "name": "X-Operation-Comment",
                "required": True,
                "schema": {"type": "string", "minLength": 1},
            },
            {"in": "header", "name": "X-OA-Signature", "required": True, "schema": {"type": "string"}},
        ]
    },
)
async def oa_offboard(
    config_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """验证 OA 回调来源，并处理员工停用及其访问密钥回收。"""
    # 已配置 webhook 的离职事件仍须停用成员和回收 Key，不能因授权缩减留下有效身份。
    # 调用 scalar 获取 config，供后续业务分支继续处理。
    config = await db.scalar(select(OAConfig).where(OAConfig.id == config_id, OAConfig.is_active.is_(True)))
    # 根据 config is None or config.credential_id is None 选择对应业务分支。
    if config is None or config.credential_id is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("OA_CONFIG_NOT_FOUND", 404)
    # 准备 source_ip，作为当前流程的中间状态或输出数据。
    source_ip = get_client_ip(request) or ""
    # 根据 not check_ip_in_list(source_ip, config.allowed_ips)['passed'] 选择对应业务分支。
    if not check_ip_in_list(source_ip, config.allowed_ips)["passed"]:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("OA_SOURCE_IP_DENIED", 403)
    # 调用 body 获取 raw，供后续业务分支继续处理。
    try:
        # 异步调用完成后保留 raw，供 oa_offboard 后续步骤使用
        raw = await read_request_bytes(request)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except InputBoundaryError as exc:
        # 直接路由调用也在签名和任何回收写入之前拒绝无界输入。
        return input_error_response(request, exc)
    # 调用 get 获取 signature，供后续业务分支继续处理。
    signature = request.headers.get("x-oa-signature", "")
    # 调用 read_configuration_secret 获取 secret，供后续业务分支继续处理。
    secret = await read_configuration_secret(
        db,
        enterprise_id=config.enterprise_id,
        credential_id=config.credential_id,
        domain="oa",
        purpose="webhook_secret",
    )
    # 调用 hexdigest 获取 expected，供后续业务分支继续处理。
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    # 根据 not hmac.compare_digest(signature.removeprefix('sha256='), expected) 选择对应业务分支。
    if not signature.isascii() or not hmac.compare_digest(signature.removeprefix("sha256="), expected):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("OA_SIGNATURE_INVALID", 401)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 json 获取 payload，供后续业务分支继续处理。
        payload = await read_request_json(request)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ValueError, RecursionError):
        # 语法错误仍沿用 OA 回调契约。
        return error("OA_PAYLOAD_INVALID", 400)
    # 调用 get 获取 event_id，供后续业务分支继续处理。
    if not isinstance(payload, dict) or not isinstance(payload.get("email"), str) or not payload["email"].strip():
        return error("OA_PAYLOAD_INVALID", 400)
    event_id = payload.get("event_id")
    # 根据 not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 128 选择对应业务分支。
    if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 128:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("OA_EVENT_ID_INVALID", 400)
    # Validate persisted identity fields before claiming the event or disabling any employee.
    for field, limit in (("email", 128), ("employee_no", 64), ("dept_code", 64), ("reason", 256)):
        # 经 payload.get 取得 value，供 oa_offboard 后续步骤使用
        value = payload.get(field)
        # 根据 value、limit、isinstance、str、len 识别可提前完成的路径，避免继续执行后续步骤
        if value is not None and (not isinstance(value, str) or len(value) > limit):
            # 将 error 交还调用方，作为 oa_offboard 的处理结果
            return error("OA_PAYLOAD_INVALID", 400)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 异步调用完成后保留 log，供 oa_offboard 后续步骤使用
        log = await process_offboard(db, enterprise_id=config.enterprise_id, payload=payload, source_ip=source_ip)
        # A committed drain is a valid outcome: preserve account blocking and all completed key refunds.
        await db.commit()
        # Reload DB-rendered values and the username explicitly; response serialization cannot lazy-load.
        await db.refresh(log)
        # 从数据库重新读取实体状态
        await db.refresh(log, attribute_names=["user"])
    # 捕获此处列出的异常，按该分支的规则处理失败
    except GovernanceError as exc:
        # Other business failures must not inherit the typed drain's commit behavior.
        await db.rollback()
        # 将 error、exc.code、exc.status_code、exc.retryable 交还调用方，作为 oa_offboard 的处理结果
        return error(exc.code, exc.status_code, data={"error_code": exc.code, "retryable": exc.retryable})
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception:
        # Commit/runtime failures release the transaction and never acknowledge partial uncommitted work.
        await db.rollback()
        # 终止 oa_offboard 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 依据 log.status 区分处理路径，保证 oa_offboard 只执行适用分支
    if log.status == "identity_conflict":
        return error("OA_IDENTITY_CONFLICT", 409, data={"retryable": False, "status": log.status})
    if log.status == "draining":
        # 经 error 取得 response，供 oa_offboard 后续步骤使用
        response = error("OA_OFFBOARD_DRAINING", 409, data={"retryable": True, "offboard": log.to_dict()})
        # 保存 response.headers['Retry-After'] 的阶段状态，供 oa_offboard 后续判断与输出复用
        response.headers["Retry-After"] = "5"
        # 将 response 交还调用方，作为 oa_offboard 的处理结果
        return response
    # 将 success、log.to_dict 交还调用方，作为 oa_offboard 的处理结果
    return success(data=log.to_dict())


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
