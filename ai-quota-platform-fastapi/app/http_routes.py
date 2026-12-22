"""Shared router ownership for HTTP composition and cross-service permission metadata."""

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter


def audit_routers() -> tuple[APIRouter, ...]:
    """Return audit-owned routers without registering HTTP routes or starting resources."""

    # 复用共享边界 app.domains.integrations.request_audit_api，避免在本模块复制其规则
    from app.domains.integrations.request_audit_api import router as request_audit_router

    # 复用共享边界 app.domains.platform.api，避免在本模块复制其规则
    from app.domains.platform.api import audit, audit_compliance, operation_history

    # 将 operation_history.router、audit.router、audit_complianc… 交还调用方，作为 audit_routers 的处理结果
    return operation_history.router, audit.router, audit_compliance.router, request_audit_router


def content_safety_router(role: str) -> APIRouter:
    """Select the same content-safety ownership for serving and permission discovery."""
    # 用 role 守住此处前置约束，不满足合法路径时立即拒绝继续
    if role not in {"management", "audit"}:
        # 终止 content_safety_router 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError(f"Content-safety HTTP routes do not belong to {role!r}")

    # 复用共享边界 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import content_safety_api

    # 经 APIRouter 取得 selected，供 content_safety_router 后续步骤使用
    selected = APIRouter()
    # 为 content_safety_router 固定 audit_paths 的成员与顺序，后续处理以此集合为边界
    audit_paths = {"/api/v1/content-safety/events", "/api/v1/content-safety/statistics"}
    # 按此处筛选与映射规则准备 selected.routes，限定后续处理的数据范围
    selected.routes = [
        route
        for route in content_safety_api.router.routes
        if (
            getattr(route, "path", None) in audit_paths
            or getattr(route, "original_router", None)
            in (content_safety_api.review_usage_router, content_safety_api.integrity_router)
        ) == (role == "audit")
    ]
    # 将 selected 交还调用方，作为 content_safety_router 的处理结果
    return selected
