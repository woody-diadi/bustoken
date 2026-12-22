"""FastAPI composition root for the domain-based application."""

# 模块说明：实现 main 的职责、边界和可观察行为。

# 生命周期用异步迭代器显式描述启动与清理边界。
from collections.abc import AsyncIterator

# 装配 AsyncExitStack, asynccontextmanager 依赖，使 main 使用标准接口完成其职责
from contextlib import AsyncExitStack, asynccontextmanager

# 装配 logging 依赖，使 main 使用标准接口完成其职责
import logging

# 装配 os 依赖，使 main 使用标准接口完成其职责
import os

# 装配 Any 依赖，使 main 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 请求输入校验保留默认 422 响应，同时纳入预期拒绝日志。
from fastapi.exceptions import RequestValidationError

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.staticfiles import StaticFiles

# 池等待及驱动异常共用严格分类器，业务会话清理完成后再决定 HTTP 响应。
from sqlalchemy.exc import OperationalError as SQLAlchemyOperationalError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError

# 装配 StarletteHTTPException 依赖，使 main 使用标准接口完成其职责
from starlette.exceptions import HTTPException as StarletteHTTPException

# 复用共享边界 app.core，避免在本模块复制其规则
from app.core import health

# 全生命周期容量与进程资源采样共享公共实现。
from app.core.capacity import CapacityFastAPI

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# API 生命周期拥有主池、审计池与授权池；后台进程不创建审计池。
from app.core.database import engine, licensing_engine, request_audit_engine

# 复用共享边界 app.core.exception_handler，避免在本模块复制其规则
from app.core.exception_handler import register_business_error_handler

# 复用共享边界 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import (
    database_overload_handler,
    global_exception_handler,
    http_exception_handler,
    request_validation_error_handler,
    supply_api_error_handler,
)

# 复用共享边界 app.core.logging_config，避免在本模块复制其规则
from app.core.logging_config import configure_logging

# 复用共享边界 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import (
    GlobalRateLimitMiddleware,
    HTTPSRedirectMiddleware,
    LanguageMiddleware,
    OperationCommentMiddleware,
    SecurityHeadersMiddleware,
)

# 请求接收保护必须位于任何读取 body 的中间件之外。
from app.core.request_body import InputBoundaryError, RequestBodyLimitMiddleware, input_exception_handler

# 复用共享边界 app.core.resources，避免在本模块复制其规则
from app.core.resources import monitor_resources

# 复用共享边界 app.core.scheduled_logging，避免在本模块复制其规则
from app.core.scheduled_logging import configure_scheduled_task_logging

# 复用共享边界 app.core.service_role，避免在本模块复制其规则
from app.core.service_role import HTTP_ROLES, process_role

# API and Poller share the same offline dependency baseline check.
from app.dependencies import check_startup_dependencies

# 授权异常覆盖依赖、服务和 API，不改变角色拒绝或模型请求链路。
from app.domains.platform.licensing_crypto import LicensingError

# 复用共享边界 app.domains.platform.services.licensing_enforcement，避免在本模块复制其规则
from app.domains.platform.services.licensing_enforcement import licensing_error_handler

# 复用共享边界 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import configure_gateway_runtime

# 复用共享边界 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import SupplyApiError

# 复用共享边界 app.http_routes，避免在本模块复制其规则
from app.http_routes import audit_routers, content_safety_router


# 经 process_role 取得 PROCESS_ROLE，供 main 后续步骤使用
PROCESS_ROLE = process_role()
# 用 PROCESS_ROLE、HTTP_ROLES 守住此处前置约束，不满足合法路径时立即拒绝继续
if PROCESS_ROLE not in HTTP_ROLES:
    # 终止 main 此条失败路径，将异常交给调用方决定后续处理
    raise RuntimeError("HTTP application requires an HTTP service role")

# 调用 configure_logging 完成当前阶段的外部交互或状态处理。
configure_logging()
# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)


# 业务意图：Initialize only API-owned resources; business jobs run out of process.
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize only API-owned resources; business jobs run out of process."""
    # 调用 configure_logging 完成当前阶段的外部交互或状态处理。
    configure_logging()
    # 调用 configure_scheduled_task_logging 完成当前阶段的外部交互或状态处理。
    configure_scheduled_task_logging(
        debug=settings.DEBUG,
        log_directory=settings.SCHEDULED_TASK_LOG_DIRECTORY,
        log_filename=settings.SCHEDULED_TASK_LOG_FILENAME,
        max_bytes=settings.SCHEDULED_TASK_LOG_MAX_BYTES,
        backup_count=settings.SCHEDULED_TASK_LOG_BACKUP_COUNT,
        output=settings.SCHEDULED_TASK_LOG_OUTPUT,
    )
    # 在任何启动校验之前进入清理范围；失败启动也撤销 readiness 并释放连接资源。
    readiness: health.Readiness = app.state.readiness

    # 复用共享边界 app.bootstrap，避免在本模块复制其规则
    from app.bootstrap import validate_application_schema

    # 在 worker 启停边界分别持有模型与云检测池，避免短检测与长 SSE 争用连接。
    from app.utils.content_safety_client import content_safety_http_lifespan

    # 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
    from app.utils.redis_client import close_redis

    # 复用共享边界 app.utils.upstream_client，避免在本模块复制其规则
    from app.utils.upstream_client import upstream_http_lifespan

    # 复用共享边界 app.utils.vault_client，避免在本模块复制其规则
    from app.utils.vault_client import vault_http_lifespan

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 记录 lifespan 此路径的可观察结果，供问题定位与运行追踪使用
        logger.info("应用启动中...")
        # Version drift is advisory; missing runtime dependencies fail before accepting traffic.
        check_startup_dependencies(logger)
        # 调用 settings.validate_production_config 完成 lifespan 此阶段的边界操作
        settings.validate_production_config()
        # 等待 validate_application_schema 完成 lifespan 此阶段的边界操作
        await validate_application_schema()
        # 两池均就绪后才接流；后建池或采样启动失败也会关闭已经创建的资源。
        # Audit receipts are drained on context exit, before the finally block disposes either pool.
        async with AsyncExitStack() as stack:
            # 依据 PROCESS_ROLE 区分处理路径，保证 lifespan 只执行适用分支
            if PROCESS_ROLE == "gateway":

                # 复用共享边界 app.domains.integrations.request_audit，避免在本模块复制其规则
                from app.domains.integrations.request_audit import audit_delivery

                # 等待 stack.enter_async_context 完成 lifespan 此阶段的边界操作
                await stack.enter_async_context(upstream_http_lifespan())
                # 等待 stack.enter_async_context 完成 lifespan 此阶段的边界操作
                await stack.enter_async_context(content_safety_http_lifespan())
                # 等待 stack.enter_async_context 完成 lifespan 此阶段的边界操作
                await stack.enter_async_context(audit_delivery())
            # 依据 PROCESS_ROLE 区分处理路径，保证 lifespan 只执行适用分支
            elif PROCESS_ROLE == "management":
                # Management previews and provider diagnostics use the bounded safety client.
                await stack.enter_async_context(content_safety_http_lifespan())
            # 依据 PROCESS_ROLE 区分处理路径，保证 lifespan 只执行适用分支
            if PROCESS_ROLE in {"gateway", "management"}:
                # 等待 stack.enter_async_context 完成 lifespan 此阶段的边界操作
                await stack.enter_async_context(vault_http_lifespan())
            # 调用 readiness.mark_started 完成 lifespan 此阶段的边界操作
            readiness.mark_started()
            # 记录 lifespan 此路径的可观察结果，供问题定位与运行追踪使用
            logger.info("API initialized; readiness probes gate traffic and business jobs run in Poller")
            # 同时采样各池与合计，避免隔离后漏报连接占用。
            async with monitor_resources(
                PROCESS_ROLE,
                settings,
                engine,
                request_audit_engine=request_audit_engine,
                licensing_engine=licensing_engine,
            ):
                # 向调用方逐项交付 空值
                yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 撤销缓存中的成功结果，取消探针后再关闭共享资源，避免关闭阶段误报就绪。
        await readiness.close()

        # 任一前序清理失败仍尝试关闭两池，保持启动失败与正常退出的资源所有权一致。
        from app.core.database_cleanup import dispose_database_engines

        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 close_redis 完成 lifespan 此阶段的边界操作
            await close_redis()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 共用审计先于主池的释放顺序，错误和取消仍按原嵌套 finally 传播。
            await dispose_database_engines(engine, request_audit_engine, licensing_engine)
        # 记录 lifespan 此路径的可观察结果，供问题定位与运行追踪使用
        logger.info("应用关闭")


def _include_role_routes(app: FastAPI, role: str) -> None:
    """Preserve existing URLs while exposing only this process's HTTP ownership."""
    # 保存 api_prefix 的阶段状态，供 _include_role_routes 后续判断与输出复用
    api_prefix = settings.API_URL_PREFIX
    # 依据 role 区分处理路径，保证 _include_role_routes 只执行适用分支
    if role == "management":

        # 复用共享边界 app.domains，避免在本模块复制其规则
        from app.domains import management_api

        # 复用共享边界 app.domains.accounting，避免在本模块复制其规则
        from app.domains.accounting import api as accounting_api

        # 复用共享边界 app.domains.accounting，避免在本模块复制其规则
        from app.domains.accounting import pricing_api, rate_api, valuation_api

        # 复用共享边界 app.domains.alerting，避免在本模块复制其规则
        from app.domains.alerting import api as alerting_api

        # 复用共享边界 app.domains.alerting，避免在本模块复制其规则
        from app.domains.alerting import delivery_api

        # 复用共享边界 app.domains.analytics，避免在本模块复制其规则
        from app.domains.analytics import api as analytics_api

        # 复用共享边界 app.domains.analytics，避免在本模块复制其规则
        from app.domains.analytics import cache_api, sla_api

        # 复用共享边界 app.domains.costing，避免在本模块复制其规则
        from app.domains.costing import api as costing_api

        # 复用共享边界 app.domains.governance，避免在本模块复制其规则
        from app.domains.governance import api as governance_api

        # 复用共享边界 app.domains.governance，避免在本模块复制其规则
        from app.domains.governance import operation_reason_api, overdraft_api

        # 复用共享边界 app.domains.integrations，避免在本模块复制其规则
        from app.domains.integrations import api as integrations_api

        # 复用共享边界 app.domains.platform.api，避免在本模块复制其规则
        from app.domains.platform.api import (
            approvals,
            auth,
            branding,
            enterprises,
            ip_whitelist,
            language,
            # 商业分级 P1 注册目录、状态与授权管理，独立于模型请求执行链路。
            licensing,
            preferences,
            roles,
            users,
        )

        # 企业主错误映射配置使用独立接口，运行时仍共享三种模型协议出口。
        from app.domains.supply import (
            account_health_api,
            error_mapping_api,
            local_inference_api,
            model_center_api,
            routing_api,
            subscription_api,
            workspace_api,
        )

        # 复用共享边界 app.domains.supply，避免在本模块复制其规则
        from app.domains.supply import api as supply_api

        # 调用 os.makedirs 完成 _include_role_routes 此阶段的边界操作
        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
        # 调用 app.mount 完成 _include_role_routes 此阶段的边界操作
        app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(auth.router, prefix=api_prefix)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(users.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(roles.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(ip_whitelist.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(language.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(licensing.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(preferences.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(approvals.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(branding.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(enterprises.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(accounting_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(rate_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(valuation_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(pricing_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(supply_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(account_health_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(workspace_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(error_mapping_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(model_center_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(subscription_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(local_inference_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(routing_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(governance_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(operation_reason_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(overdraft_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(costing_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(analytics_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(cache_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(sla_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(alerting_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(delivery_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(management_api.router)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(integrations_api.router)

    # 依据 role 区分处理路径，保证 _include_role_routes 只执行适用分支
    if role == "audit":
        # 逐轮处理 audit_routers，使 _include_role_routes 按声明的范围推进
        for router in audit_routers():
            # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
            app.include_router(router)

    # 依据 role 区分处理路径，保证 _include_role_routes 只执行适用分支
    if role in {"management", "audit"}:
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(content_safety_router(role))
    # 依据 role 区分处理路径，保证 _include_role_routes 只执行适用分支
    if role == "gateway":

        # 复用共享边界 app.domains.accounting，避免在本模块复制其规则
        from app.domains.accounting import proxy_api

        # 复用共享边界 app.domains.accounting.gateway_production，避免在本模块复制其规则
        from app.domains.accounting.gateway_production import build_gateway_runtime

        # 调用 configure_gateway_runtime 完成 _include_role_routes 此阶段的边界操作
        configure_gateway_runtime(build_gateway_runtime)
        # 调用 app.include_router 完成 _include_role_routes 此阶段的边界操作
        app.include_router(proxy_api.router)


# 业务意图：Create the HTTP surface for all application domains.
def create_app(lifespan_func: Any = lifespan) -> FastAPI:
    """Create the HTTP surface for all application domains."""
    # 调用 FastAPI 获取 app，供后续业务分支继续处理。
    app = CapacityFastAPI(
        title="企业内部 AI 额度管理平台",
        description="基于FastAPI重构的AI额度管理平台",
        version=settings.APP_VERSION,
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        openapi_url="/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan_func,
    )

    # 保存 app.state.service_role 的阶段状态，供 create_app 后续判断与输出复用
    app.state.service_role = PROCESS_ROLE
    # 保存 app.state.request_audit_enabled 的阶段状态，供 create_app 后续判断与输出复用
    app.state.request_audit_enabled = PROCESS_ROLE == "gateway"

    # 注册时固定路径和当前 app 专属状态；创建应用本身不发起依赖探测。
    app.state.health_paths = health.PROBE_PATHS
    # 经 health.Readiness 取得 app.state.readiness，供 create_app 后续步骤使用
    app.state.readiness = health.Readiness(
        lambda: health.check_database(engine),
        health.check_redis,
        timeout=settings.HEALTH_CHECK_TIMEOUT_SECONDS,
        cache_seconds=settings.HEALTH_CHECK_CACHE_SECONDS,
    )

    # CapacityFastAPI installs completion logging outside all middleware that can reject a request early.
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    app.add_middleware(LanguageMiddleware)
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    app.add_middleware(SecurityHeadersMiddleware)
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    app.add_middleware(GlobalRateLimitMiddleware)
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    app.add_middleware(OperationCommentMiddleware)
    # 生产环境启用 HTTPS 重定向
    if not settings.DEBUG:
        # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
        app.add_middleware(HTTPSRedirectMiddleware)
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    # 输入边界外层保留审计，所以 R02 输入拒绝仍有到达和结果记录。
    app.add_middleware(RequestBodyLimitMiddleware)
    # CapacityFastAPI 将审计包在最终错误响应外，保证系统 500 正文也进入客户端快照。
    # 入口追踪、CORS 与整条错误处理链外的容量保护由 CapacityFastAPI 统一装配。
    # 创建时固定允许来源，避免应用实例延迟构建时读取到另一份配置。
    origins = settings.CORS_ORIGINS
    # 保存 app.state.cors_origins 的阶段状态，供 create_app 后续判断与输出复用
    app.state.cors_origins = origins.split(",") if origins else ["*"]

    # 调用 add_exception_handler 完成当前阶段的外部交互或状态处理。
    app.add_exception_handler(Exception, global_exception_handler)
    # 仅 QueuePool 或 MySQL 连接上限返回繁忙；其他驱动异常保留原错误分类。
    app.add_exception_handler(SQLAlchemyTimeoutError, database_overload_handler)
    # 调用 app.add_exception_handler 完成 create_app 此阶段的边界操作
    app.add_exception_handler(SQLAlchemyOperationalError, database_overload_handler)
    # 调用 add_exception_handler 完成当前阶段的外部交互或状态处理。
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    # 只注册客户端输入校验，服务端响应/模型错误仍保留 500 和 ERROR。
    app.add_exception_handler(RequestValidationError, request_validation_error_handler)
    # 调用 add_exception_handler 完成当前阶段的外部交互或状态处理。
    app.add_exception_handler(SupplyApiError, supply_api_error_handler)
    # 使用请求语言返回稳定授权原因，公钥资源故障也有明确错误语义。
    app.add_exception_handler(LicensingError, licensing_error_handler)
    # 调用 register_business_error_handler 完成当前阶段的外部交互或状态处理。
    register_business_error_handler(app)
    # 文件读取等业务边界复用与接收阶段相同的协议及翻译响应。
    app.add_exception_handler(InputBoundaryError, input_exception_handler)

    # 调用 _include_role_routes 完成 create_app 此阶段的边界操作
    _include_role_routes(app, PROCESS_ROLE)

    # 独立运维入口明确支持 HEAD，避免 HEAD 生成重复的 OpenAPI operation ID。
    for path, handler in ((health.LIVE_PATH, health.live_check), (health.READY_PATH, health.ready_check)):
        # 调用 app.add_api_route 完成 create_app 此阶段的边界操作
        app.add_api_route(
            path,
            handler,
            methods=["GET"],
            responses={503: {"description": "API not ready"}} if path == health.READY_PATH else {},
        )
        # 调用 app.add_api_route 完成 create_app 此阶段的边界操作
        app.add_api_route(path, handler, methods=["HEAD"], include_in_schema=False)

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return app


# 调用 create_app 获取 app，供后续业务分支继续处理。
app = create_app()


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":

    # 装配 uvicorn 依赖，使 main 使用标准接口完成其职责
    import uvicorn

    # 调用 print 完成当前阶段的外部交互或状态处理。
    print("=" * 50)
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print("  企业内部 AI 额度管理平台 - 后端服务 (FastAPI)")
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print("  API 地址: http://localhost:8000")
    # 展示注册时使用的公共探针路径，避免运维把接流状态当成进程存活。
    print(f"  存活检查: http://localhost:8000{health.LIVE_PATH}")
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print(f"  就绪检查: http://localhost:8000{health.READY_PATH}")
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print("  后台健康: python -m app.poller --health")
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print("  Swagger 文档: http://localhost:8000/docs")
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print(f"  版本: {settings.APP_VERSION}")
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print("  数据库: tokenplatform")
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print("=" * 50)

    # 生产入口采用实测 worker 预算；开发热重载与多进程互斥，仍使用单进程。
    uvicorn.run(
        f"app.{PROCESS_ROLE}:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        workers=1 if settings.DEBUG else settings.WEB_CONCURRENCY,
        log_config=None,
    )
