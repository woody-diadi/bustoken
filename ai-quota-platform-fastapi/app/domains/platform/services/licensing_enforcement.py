"""P2 统一准入：人数增长、报表分发及 SLA 新操作，安全恢复保留。"""

# 准入重新检查时间、部署和人数，缓存只复用不可变文件的解码与签名验证。
from collections.abc import AsyncIterator, Mapping

# 装配 asynccontextmanager 依赖，使 licensing_enforcement 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 UTC, datetime 依赖，使 licensing_enforcement 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any, cast 依赖，使 licensing_enforcement 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 licensing_enforcement 使用标准接口完成其职责
from uuid import uuid4

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import insert as mysql_insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql import Executable

# 角色/企业权限另由原业务入口检查；管理员不能凭角色取得商业权益。
from app.core.deps import get_request_language

# 授权失败使用公共异常分级；503 不会被缺组件的预期拒绝掩盖。
from app.core.request_errors import log_request_exception

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error

# 复用共享边界 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicensingError, get_community_policy, get_license_verifier

# 复用共享边界 app.domains.platform.models.licensing，避免在本模块复制其规则
from app.domains.platform.models.licensing import LicensingInstallation

# 复用共享边界 app.domains.platform.schemas.licensing，避免在本模块复制其规则
from app.domains.platform.schemas.licensing import LicensingActionRead, LicensingCapabilitiesRead

# 复用共享边界 app.domains.platform.services.licensing_service，避免在本模块复制其规则
from app.domains.platform.services.licensing_service import _installation, _resolve, count_enabled_users


@asynccontextmanager
async def _current_read_session(db: AsyncSession) -> AsyncIterator[AsyncSession]:
    """Use a fresh MySQL read view for admission and capability status."""
    # Gateway authentication/idempotency may already have opened a REPEATABLE READ snapshot.
    if db.get_bind().dialect.name != "mysql":
        # 向调用方逐项交付 db
        yield db
        # 在 _current_read_session 此路径结束处理，避免落入后续不适用的操作
        return
    # 保存 binding 的阶段状态，供 _current_read_session 后续判断与输出复用
    binding = db.bind
    # 保存 engine 的阶段状态，供 _current_read_session 后续判断与输出复用
    engine = binding.engine if isinstance(binding, AsyncConnection) else binding
    # 用 isinstance、engine、AsyncEngine 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(engine, AsyncEngine):
        # 终止 _current_read_session 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError("LICENSE_CHECK_UNAVAILABLE", 503)
    # Keep the caller's transaction intact. The factory owns a separately budgeted pool,
    # so even a saturated one-connection main pool can complete its admission check.
    factory = db.info.get("licensing_session_factory")
    # 用 factory 守住此处前置约束，不满足合法路径时立即拒绝继续
    if factory is None:
        # 终止 _current_read_session 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError("LICENSE_CHECK_UNAVAILABLE", 503)
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as admission:
        # 保存 admission_bind 的阶段状态，供 _current_read_session 后续判断与输出复用
        admission_bind = admission.bind
        # 保存 admission_engine 的阶段状态，供 _current_read_session 后续判断与输出复用
        admission_engine = admission_bind.engine if isinstance(admission_bind, AsyncConnection) else admission_bind
        # 用 admission_engine.pool、engine.pool、isinstance、AsyncEngine 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not isinstance(admission_engine, AsyncEngine) or admission_engine.pool is engine.pool:
            # 终止 _current_read_session 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_CHECK_UNAVAILABLE", 503)
        # 向调用方逐项交付 admission
        yield admission


async def licensing_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """统一处理依赖、API 和服务的授权错误，包括本地验签资源故障。"""
    # 原始文件、人数和内部异常不进入错误响应，后台使用相同 reason_code。
    if not isinstance(exc, LicensingError):
        # 将 error、get_request_language、request 交还调用方，作为 licensing_error_handler 的处理结果
        return error("COMMON_SERVER_ERROR", 500, lang=get_request_language(request))
    # 保留授权原因、接口、请求编号；检查服务故障输出 ERROR 堆栈。
    log_request_exception(request, exc)
    # 将 error、exc.code、exc.status_code、get_request_language、r… 交还调用方，作为 licensing_error_handler 的处理结果
    return error(exc.code, exc.status_code, lang=get_request_language(request), data={"reason_code": exc.code})


async def lock_user_admission(db: AsyncSession) -> None:
    """先锁部署行，再锁用户行；锁由业务事务提交或回滚时释放。"""
    # 首次用户写操作建立部署行；只读查询不初始化，应用也不会自动建表。
    table = cast(Table, LicensingInstallation.__table__)
    # 为 lock_user_admission 固定 values 的成员与顺序，后续处理以此集合为边界
    values = {"id": 1, "deployment_id": uuid4().hex, "accepted_revision": 0, "version": 1}
    # 保存 dialect 的阶段状态，供 lock_user_admission 后续判断与输出复用
    dialect = db.get_bind().dialect.name
    # 两种方言 Insert 都满足执行协议，不把 SQLite 分支错误推断成 MySQL 专属类型。
    statement: Executable
    # 原子 upsert 处理空部署并发首写，不用进程内锁或先读后插入替代。
    if dialect == "mysql":
        # 经 mysql_insert(…).values(…).on_duplicate_key_update 取得 statement，供 lock_user_admission 后续步骤使用
        statement = mysql_insert(table).values(**values).on_duplicate_key_update(id=table.c.id)
    # 依据 dialect 区分处理路径，保证 lock_user_admission 只执行适用分支
    elif dialect == "sqlite":
        # 经 sqlite_insert(…).values(…).on_conflict_do_nothing 取得 statement，供 lock_user_admission 后续步骤使用
        statement = sqlite_insert(table).values(**values).on_conflict_do_nothing(index_elements=[table.c.id])
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 终止 lock_user_admission 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError("LICENSE_CHECK_UNAVAILABLE", 503)
    # 不覆盖文件、部署标识、修订或版本；回滚也撤销首次建立的行。
    with db.no_autoflush:
        # 等待 db.execute 完成 lock_user_admission 此阶段的边界操作
        await db.execute(statement)
        # 等待 _installation 完成 lock_user_admission 此阶段的边界操作
        await _installation(db, lock=True)


async def _admission_reason(
    db: AsyncSession,
    *,
    components: tuple[str, ...] = (),
    adding_user: bool = False,
    adding_role: str = "employee",
    lock: bool = True,
) -> str | None:
    """返回拒绝原因；查询失败向上传递，不能当作零人或无限许可。"""
    # 锁定当前读避免身份认证早先建立的 MySQL 快照掩盖最新授权。
    verifier = get_license_verifier()
    # 为 now 捕获时间基准，后续时间比较复用这一时点
    now = datetime.now(UTC)
    # 经 get_community_policy 取得 community，供 _admission_reason 后续步骤使用
    community = get_community_policy(verifier, at=now)
    # 经 _resolve 取得 authorization，供 _admission_reason 后续步骤使用
    authorization = _resolve(await _installation(db, lock=lock), community, verifier, now)
    # 已安装但失效的商业文件不可静默退回社区；恢复和导入入口另行保留。
    if authorization.error_code:
        # 将 authorization.error_code 交还调用方，作为 _admission_reason 的处理结果
        return authorization.error_code
    # 核对 authorization.verified 满足 _admission_reason 的预期契约
    assert authorization.verified is not None
    # 当前读不能漏掉别的 worker 已提交的账号，增加动作必须预留一人空间。
    # 预期人数与展示使用同一固定管理员抵扣规则，不能在恢复管理员时多算一个名额。
    users = await count_enabled_users(db, current_read=lock, adding_role=adding_role if adding_user else None)
    # 根据 users、authorization.verified.payload.max_users 识别可提前完成的路径，避免继续执行后续步骤
    if users > authorization.verified.payload.max_users:
        # 将 此分支约定的值 交还调用方，作为 _admission_reason 的处理结果
        return "LICENSE_USER_LIMIT_EXCEEDED"
    # 人数少、版名、角色和未知键均不能自动授予商业组件。
    if any(component not in authorization.components for component in components):
        # 将 此分支约定的值 交还调用方，作为 _admission_reason 的处理结果
        return "LICENSE_COMPONENT_NOT_AUTHORIZED"
    # 将 此分支约定的值 交还调用方，作为 _admission_reason 的处理结果
    return None


async def require_user_slot(db: AsyncSession, *, role: str = "employee") -> None:
    """在已持有部署锁的事务中检查新建或重新启用账号的一个名额。"""
    # 调用方先于用户行锁取得部署锁，名额与实际用户写入在同一事务提交。
    reason = await _admission_reason(db, adding_user=True, adding_role=role)
    # 用 reason 守住此处前置约束，不满足合法路径时立即拒绝继续
    if reason:
        # 终止 require_user_slot 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError(reason, 403)


async def require_model_inference(db: AsyncSession) -> None:
    """拒绝超出当前签名人数上限的新模型请求，不影响已接纳的请求。"""
    # A fresh MySQL snapshot keeps the backend gate current without serializing model requests.
    async with _current_read_session(db) as admission:
        # 异步调用完成后保留 reason，供 require_model_inference 后续步骤使用
        reason = await _admission_reason(admission, lock=False)
    # 用 reason 守住此处前置约束，不满足合法路径时立即拒绝继续
    if reason:
        # 终止 require_model_inference 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError(reason, 403)


async def require_components(db: AsyncSession, components: tuple[str, ...]) -> None:
    """以短事务当前读检查新商业操作，准入结束即释放部署与人数锁。"""
    # 查询、探测及报表都在耗时工作前释放锁，账号安全撤销不等待读取或外部调用。
    # 人数增长保持长业务事务锁，两者不能混用锁生命周期。
    async with _current_read_session(db) as admission:
        # 异步调用完成后保留 reason，供 require_components 后续步骤使用
        reason = await _admission_reason(admission, components=components)
    # 用 reason 守住此处前置约束，不满足合法路径时立即拒绝继续
    if reason:
        # 终止 require_components 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError(reason, 403)


async def require_report_delivery(db: AsyncSession, filter_spec: Mapping[str, Any] | None = None) -> None:
    """检查日程创建、启用、测试和开始执行的人数及条件组件权益。"""
    # SLA 内容和自动分发为两项独立权益，普通用量报表只要求自动分发。
    components: tuple[str, ...] = ("reports.delivery_automation",)
    # 依据 BoolOp.get、filter_spec 区分处理路径，保证 require_report_delivery 只执行适用分支
    if (filter_spec or {}).get("report_type") == "sla":
        # 推进 components 的累计状态，让后续判定包含本轮处理结果
        components += ("operations.sla",)
    # 等待 require_components 完成 require_report_delivery 此阶段的边界操作
    await require_components(db, components)


async def require_sla_operation(db: AsyncSession) -> None:
    """SLA 分析、人工预览及新任务只要求 SLA 组件，不附送自动分发。"""
    # 历史数据、已受理任务和基础健康轮询各自保留，不调用此新操作门禁。
    await require_components(db, ("operations.sla",))


async def get_licensing_capabilities(db: AsyncSession) -> LicensingCapabilitiesRead:
    """为已登录用户提供动作可用性，不暴露部署人数、上限或标识。"""
    # A fresh MySQL view keeps UI capabilities consistent with the actual operation guard.
    async with _current_read_session(db) as admission:
        # 经 get_license_verifier 取得 verifier，供 get_licensing_capabilities 后续步骤使用
        verifier = get_license_verifier()
        # 为 now 捕获时间基准，后续时间比较复用这一时点
        now = datetime.now(UTC)
        # 经 get_community_policy 取得 community，供 get_licensing_capabilities 后续步骤使用
        community = get_community_policy(verifier, at=now)
        # 经 _resolve 取得 authorization，供 get_licensing_capabilities 后续步骤使用
        authorization = _resolve(await _installation(admission), community, verifier, now)
        # 异步调用完成后保留 users，供 get_licensing_capabilities 后续步骤使用
        users = await count_enabled_users(admission)
        # 为 get_licensing_capabilities 固定 actions 的成员与顺序，后续处理以此集合为边界
        actions: dict[str, LicensingActionRead] = {}
        # 管理台只显示与后端守卫共用的授权结果，不把角色当作商业权益。
        requirements = {
            "model.inference": (),
            "user.create_enabled": (),
            "reports.delivery_automation": ("reports.delivery_automation",),
            "reports.delivery_automation.sla": ("reports.delivery_automation", "operations.sla"),
            "operations.sla": ("operations.sla",),
            "audit.compliance": ("audit.compliance",),
            "integrations.sso": ("integrations.sso",),
            "integrations.oa_offboarding": ("integrations.oa_offboarding",),
            "workflow.approval_templates": ("workflow.approval_templates",),
            "branding.customization": ("branding.customization",),
            "security.content_safety": ("security.content_safety",),
        }
        # 逐轮处理 requirements.items，使 get_licensing_capabilities 按声明的范围推进
        for action, components in requirements.items():
            # 保存 reason 的阶段状态，供 get_licensing_capabilities 后续判断与输出复用
            reason = authorization.error_code
            # Distinguish invalid, over-limit and unlicensed; UI state never substitutes for backend admission.
            if reason is None:
                # 核对 authorization.verified 满足 get_licensing_capabilities 的预期契约
                assert authorization.verified is not None
                # 保存 prospective_users 的阶段状态，供 get_licensing_capabilities 后续判断与输出复用
                prospective_users = users + int(action == "user.create_enabled")
                # 依据 prospective_users、authorization.verified.payload.max_users 区分处理路径，保证 get_licensing_capabilities 只执…
                if prospective_users > authorization.verified.payload.max_users:
                    # 保存 reason 的阶段状态，供 get_licensing_capabilities 后续判断与输出复用
                    reason = "LICENSE_USER_LIMIT_EXCEEDED"
                # 依据 any、component、authorization.components、components 区分处理路径，保证 get_licensing_capabilities 只执行适用分支
                elif any(component not in authorization.components for component in components):
                    # 保存 reason 的阶段状态，供 get_licensing_capabilities 后续判断与输出复用
                    reason = "LICENSE_COMPONENT_NOT_AUTHORIZED"
            # 经 LicensingActionRead 取得 actions[action]，供 get_licensing_capabilities 后续步骤使用
            actions[action] = LicensingActionRead(allowed=reason is None, reason_code=reason)
    # 将 LicensingCapabilitiesRead、actions 交还调用方，作为 get_licensing_capabilities 的处理结果
    return LicensingCapabilitiesRead(actions=actions)
