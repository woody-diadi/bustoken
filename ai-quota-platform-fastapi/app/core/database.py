"""Async SQLAlchemy engine, sessions, and enterprise query guard."""

# 模块说明：实现 database 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 会话执行支持 SQLAlchemy 的全部语句类型，查询结果保持标准 Result。
from collections.abc import AsyncIterator

# 装配 logging 依赖，使 database 使用标准接口完成其职责
import logging

# 装配 Any, overload 依赖，使 database 使用标准接口完成其职责
from typing import Any, overload

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Select, or_

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import Result

# 主池与审计写池共享连接/会话语义，只隔离可用连接额度。
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql import Executable

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# Both process pools share the same engine-local cancellation ownership boundary.
from app.core.database_cleanup import install_database_cancellation_cleanup

# 连接过载分类只改变异常日志归口，当前会话仍负责回滚与关闭。
from app.core.database_overload import database_overload_code

# Optional observers never replace the engine's cancellation cleanup.
from app.core.database_performance import install_database_observation, observed_pool_class

# 复用共享边界 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import get_current_enterprise_id, is_current_admin

# 预期业务拒绝由 HTTP 边界记录，事务仍执行相同的回滚与关闭。
from app.core.request_errors import is_expected_rejection

# 复用共享边界 app.core.service_role，避免在本模块复制其规则
from app.core.service_role import process_role

# 复用共享边界 app.core.sql_logging，避免在本模块复制其规则
from app.core.sql_logging import configure_sql_logging

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)

# 调用 get 获取 _PROCESS_ROLE，供后续业务分支继续处理。
_PROCESS_ROLE = process_role()
# 构建与资源采样共用已解析预算，避免重复扣除审计额度或放大进程总上限。
_POOL_BUDGET = settings.database_pool_budget(
    _PROCESS_ROLE, separate_audit=_PROCESS_ROLE == "gateway", separate_licensing=True
)


def _create_database_engine(
    pool_size: int, max_overflow: int, pool_timeout: float, *, pool_role: str = "main"
) -> AsyncEngine:
    """Build bounded pools with identical UTC, driver and SQL logging behavior."""
    # 不改变连接初始化或隔离级别；两池均使用原有连接回收和失效处理策略。
    database_engine = create_async_engine(
        settings.database_url,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_recycle=settings.DB_POOL_RECYCLE,
        pool_pre_ping=False,
        pool_timeout=pool_timeout,
        connect_args={"init_command": "SET time_zone = '+00:00'"},
        echo=False,
        # Disabled deployments use SQLAlchemy's original pool class and zero listeners.
        **({"poolclass": observed_pool_class(pool_role)} if settings.PERFORMANCE_OBSERVATION_ENABLED else {}),
    )
    # 在建立连接前安装最小取消清理边界，不改变正常 SQL、事务或会话任务语义。
    install_database_cancellation_cleanup(database_engine)
    # Hooks observe only this pool and preserve the already-installed cancel-safe boundaries.
    install_database_observation(database_engine, pool_role)
    # 两池沿用同一脱敏 SQL 日志配置，不为审计连接另行输出凭据或参数。
    configure_sql_logging(database_engine.sync_engine, enabled=settings.SQL_ECHO, debug=settings.DEBUG)
    # 将 database_engine 交还调用方，作为 _create_database_engine 的处理结果
    return database_engine


# API 主池与 Poller 主池仍按进程角色选择；导入时仅构建引擎，不建立物理连接。
engine = _create_database_engine(
    _POOL_BUDGET.main_size,
    _POOL_BUDGET.main_overflow,
    settings.DB_POOL_TIMEOUT,
    # Poller has its own main pool rather than an API audit reservation.
    pool_role="poller" if _PROCESS_ROLE == "poller" else "main",
)
# 只有 API 为在线请求审计预留独立池；Poller 的重放与投影仍共享其既有主池预算。
request_audit_engine = (
    None
    if not _POOL_BUDGET.audit_size
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else _create_database_engine(
        _POOL_BUDGET.audit_size,
        0,
        min(settings.DB_POOL_TIMEOUT, settings.REQUEST_AUDIT_DB_TIMEOUT_SECONDS),
        # The fixed label identifies pool responsibility without retaining its DSN.
        pool_role="audit",
    )
)

# Admission never waits on a connection held by its caller, and cannot consume unbudgeted overflow.
licensing_engine = _create_database_engine(
    _POOL_BUDGET.licensing_size, 0, settings.DB_POOL_TIMEOUT, pool_role="licensing"
)
# 经 async_sessionmaker 取得 licensing_session，供 database 后续步骤使用
licensing_session = async_sessionmaker(licensing_engine, expire_on_commit=False)

# 调用 set 获取 _ENTERPRISE_MODELS，供后续业务分支继续处理。
_ENTERPRISE_MODELS: set[type] = set()


# 业务意图：Register all enterprise-owned models from the canonical domain registry.
def _register_enterprise_models() -> None:
    """Register all enterprise-owned models from the canonical domain registry."""

    # 根据 _ENTERPRISE_MODELS 选择对应业务分支。
    if _ENTERPRISE_MODELS:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return

    # 复用共享边界 app.domains，避免在本模块复制其规则
    from app.domains import load_domain_models

    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()

    # 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
    from app.domains.governance.models import Department

    # 复用共享边界 app.domains.platform.models.audit_log，避免在本模块复制其规则
    from app.domains.platform.models.audit_log import AuditLog

    # 复用共享边界 app.domains.platform.models.ip_whitelist，避免在本模块复制其规则
    from app.domains.platform.models.ip_whitelist import IpWhitelist

    # 复用共享边界 app.domains.platform.models.role，避免在本模块复制其规则
    from app.domains.platform.models.role import Role

    # 调用 update 完成当前阶段的外部交互或状态处理。
    _ENTERPRISE_MODELS.update({AuditLog, Department, IpWhitelist, Role})
    # 调用 update 完成当前阶段的外部交互或状态处理。
    _ENTERPRISE_MODELS.update(
        mapper.class_ for mapper in Base.registry.mappers if hasattr(mapper.class_, "enterprise_id")
    )


# 业务意图：Add enterprise ownership to ORM selects for non-system administrators.
# SELECT 保留查询类型，其它 SQL 语句原样交给会话执行。
@overload
def apply_enterprise_filter(statement: Select) -> Select: ...


# INSERT/UPDATE/DELETE 等可执行语句不参与 SELECT 企业过滤。
@overload
def apply_enterprise_filter(statement: Executable) -> Executable: ...


def apply_enterprise_filter(statement: Executable) -> Executable:
    """Add enterprise ownership to ORM selects for non-system administrators."""

    # 调用 get_current_enterprise_id 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id = get_current_enterprise_id()
    # 根据 enterprise_id is None or is_current_admin() or (not isinstance(statement, Select)) 选择对应业务分支。
    if enterprise_id is None or is_current_admin() or not isinstance(statement, Select):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return statement
    # 调用 _register_enterprise_models 完成当前阶段的外部交互或状态处理。
    _register_enterprise_models()

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 entities，作为当前流程的中间状态或输出数据。
        entities = (description.get("entity") for description in statement.column_descriptions)
        # 遍历 entities，逐项执行当前集合的处理逻辑。
        for model_class in entities:
            # 根据 model_class in _ENTERPRISE_MODELS and hasattr(model_class, 'enterprise_id') 选择对应业务分支。
            if model_class in _ENTERPRISE_MODELS and hasattr(model_class, "enterprise_id"):
                # 调用 where 获取 statement，供后续业务分支继续处理。
                statement = statement.where(
                    or_(model_class.enterprise_id == enterprise_id, model_class.enterprise_id.is_(None))
                )
                # 根据当前条件调整循环控制流。
                break
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 调用 exception 完成当前阶段的外部交互或状态处理。
        logger.exception("[DB] failed to apply enterprise filter")
        # 显式终止当前流程并向上层传递可识别的错误。
        raise
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return statement


# 业务意图：Async session that applies the enterprise guard before each ORM select.
class EnterpriseAwareAsyncSession(AsyncSession):
    """Async session that applies the enterprise guard before each ORM select."""

    # 业务意图：为执行语句应用企业隔离过滤后交给异步会话执行。
    async def execute(self, statement: Executable, *args: Any, **kwargs: Any) -> Result[Any]:
        """为执行语句应用企业隔离过滤后交给异步会话执行。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await super().execute(apply_enterprise_filter(statement), *args, **kwargs)


# 调用 外部操作 获取 async_session，供后续业务分支继续处理。
async_session = async_sessionmaker[AsyncSession](
    engine,
    class_=EnterpriseAwareAsyncSession,
    expire_on_commit=False,
    info={"licensing_session_factory": licensing_session},
)

# 请求审计只切换写入资源，不改变企业过滤、ORM 过期策略或独立提交/幂等语义。
request_audit_session = (
    async_session
    if request_audit_engine is None
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else async_sessionmaker[AsyncSession](
        request_audit_engine,
        class_=EnterpriseAwareAsyncSession,
        expire_on_commit=False,
        info={"licensing_session_factory": licensing_session},
    )
)


# 业务意图：Yield one request-scoped session and roll back unhandled failures.
async def get_db() -> AsyncIterator[AsyncSession]:
    """Yield one request-scoped session and roll back unhandled failures."""

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield session
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 所有失败仍回滚当前会话；借连接超时不重建或断开共享池。
            try:
                # 回滚事务，撤销尚未提交的数据库变更
                await session.rollback()
            # 捕获此处列出的异常，按该分支的规则处理失败
            except Exception:
                # 即使原错误是 401，回滚失败也是真实数据库故障，不能随原拒绝降级。
                logger.exception("[DB] transaction rollback failed")
                # 终止 get_db 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 已知拒绝与连接过载由 HTTP 边界记录，其余故障继续保留堆栈。
            if not is_expected_rejection(exc) and database_overload_code(exc) is None:
                # 记录 get_db 此路径的可观察结果，供问题定位与运行追踪使用
                logger.exception("[DB] request failed; transaction rolled back")
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 close 完成当前阶段的外部交互或状态处理。
            await session.close()
