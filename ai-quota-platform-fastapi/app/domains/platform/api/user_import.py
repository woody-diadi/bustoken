"""用户 XLSX 模板和原子批量创建，复用人工创建的角色与授权边界。"""

# Excel 解析在线程池执行；数据库事务仍完全由请求所属协程持有。
import json

# 上传表单元数据和动态查询条件保留显式类型声明。
from typing import Annotated, Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse, Response

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 装配 run_in_threadpool 依赖，使 user_import 使用标准接口完成其职责
from starlette.concurrency import run_in_threadpool

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user, get_request_language

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional_session

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Department

# 复用共享边界 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicensingError

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.role_policy，避免在本模块复制其规则
from app.domains.platform.role_policy import CREATABLE_ROLES

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.domains.platform.services.licensing_enforcement，避免在本模块复制其规则
from app.domains.platform.services.licensing_enforcement import lock_user_admission

# 复用共享边界 app.domains.platform.services.user_import_excel，避免在本模块复制其规则
from app.domains.platform.services.user_import_excel import (
    MAX_FILE_BYTES,
    ImportRejected,
    ImportRow,
    make_user_template,
    read_user_workbook,
    row_error,
)

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


# 由 users 路由挂载，共用已有 /api/v1 前缀。
router = APIRouter()


def import_roles(actor: User) -> tuple[str, ...]:
    """返回操作者允许创建的角色，普通员工优先作为空白列的默认值。"""
    # 经 CREATABLE_ROLES.get 取得 roles，供 import_roles 后续步骤使用
    roles = CREATABLE_ROLES.get(actor.role, ())
    # 将 roles、role 交还调用方，作为 import_roles 的处理结果
    return ("employee", *(role for role in roles if role != "employee")) if "employee" in roles else roles


def import_error(exc: ImportRejected, language: str) -> JSONResponse:
    """向客户端返回行级原因，失败批次明确为零写入。"""
    # 人工创建入口已经填好的翻译参数必须保留，不能重新生成含 {role} 的原始模板。
    errors = [
        {**item, "message": item.get("message") or get_message(item["code"], lang=language)} for item in exc.errors
    ]
    # 拒绝整批导入时明确返回零写入及逐行原因。
    return error(exc.code, 400, lang=language, data={"success_count": 0, "errors": errors})


@router.get(
    "/users/import/template",
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {
                    "schema": {"type": "string", "format": "binary"}
                }
            }
        }
    },
)
async def download_user_template(request: Request, actor: User = Depends(get_current_user)) -> Response:
    """下载按角色裁剪可选角色的 XLSX 模板，不包含真实用户或密码。"""
    # 经 import_roles 取得 roles，供 download_user_template 后续步骤使用
    roles = import_roles(actor)
    # 根据 roles 识别可提前完成的路径，避免继续执行后续步骤
    if not roles:
        # 没有可创建角色时拒绝下载导入模板。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 异步调用完成后保留 payload，供 download_user_template 后续步骤使用
    payload = await run_in_threadpool(make_user_template, roles, language=get_request_language(request))
    # 将 Response、payload 交还调用方，作为 download_user_template 的处理结果
    return Response(
        payload,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="users-import-template.xlsx"',
            "Cache-Control": "no-store",
        },
    )


async def resolve_department(db: AsyncSession, actor: User, enterprise_id: int, row: ImportRow) -> int | None:
    """按目标企业的有效部门编码解析，部门管理员不能越出自己的部门。"""
    # 空部门对部门管理员继承其归属；其他角色沿用人工创建的必填规则。
    conditions: list[Any] = [Department.enterprise_id == enterprise_id, Department.status == "active"]
    # 依据 row.department_code 区分处理路径，保证 resolve_department 只执行适用分支
    if row.department_code:
        # 通过 conditions.append 维护 resolve_department 的阶段集合，使后续成员处理基于最新状态
        conditions.append(Department.code == row.department_code)
    # 依据 actor.department_id、actor.is_department_admin 区分处理路径，保证 resolve_department 只执行适用分支
    elif actor.is_department_admin() and actor.department_id:
        # 通过 conditions.append 维护 resolve_department 的阶段集合，使后续成员处理基于最新状态
        conditions.append(Department.id == actor.department_id)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 将 此分支约定的值 交还调用方，作为 resolve_department 的处理结果
        return None
    # 按查询约定提取 department，让后续逻辑区分空结果和实际记录
    department = (await db.execute(select(Department).where(*conditions))).scalar_one_or_none()
    # 用 department、actor.is_department_admin、department.id、actor.departm… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if department is None or (actor.is_department_admin() and department.id != actor.department_id):
        # 终止 resolve_department 此条失败路径，将异常交给调用方决定后续处理
        raise ImportRejected([row_error(row.number, "department_code", "DEPT_NOT_FOUND_OR_SCOPE")])
    # 将 department.id 交还调用方，作为 resolve_department 的处理结果
    return department.id


@router.post("/users/import")
async def import_users(
    request: Request,
    file: Annotated[UploadFile, File()],
    enterprise_id: Annotated[int | None, Form()] = None,
    actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    """整批创建或整批回滚，任何错误都不会留下半批用户或成功审计。"""

    # 延迟引入人工创建入口，避免路由注册形成循环依赖。
    from app.domains.platform.api.users import add_user

    # 经 import_roles 取得 roles，供 import_users 后续步骤使用
    roles = import_roles(actor)
    # 经 get_request_language 取得 language，供 import_users 后续步骤使用
    language = get_request_language(request)
    # 根据 roles 识别可提前完成的路径，避免继续执行后续步骤
    if not roles:
        # 无创建权限时在读取文件前拒绝批量导入。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 非管理员的目标来自认证身份；显式跨企业参数直接拒绝，不静默改写目标。
    if not actor.is_admin() and enterprise_id not in (None, actor.enterprise_id):
        # 将 error 交还调用方，作为 import_users 的处理结果
        return error("AUTH_PERMISSION_DENIED", 403)
    # 保存 target_id 的阶段状态，供 import_users 后续判断与输出复用
    target_id = enterprise_id if actor.is_admin() else actor.enterprise_id
    # 根据 target_id 识别可提前完成的路径，避免继续执行后续步骤
    if not target_id:
        # 缺少目标企业时停止，避免导入用户失去租户归属。
        return error("USER_ENTERPRISE_REQUIRED", 400)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 用 BoolOp.lower(…).endswith、BoolOp.lower、file.filename 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not (file.filename or "").lower().endswith(".xlsx"):
            # 终止 import_users 此条失败路径，将异常交给调用方决定后续处理
            raise ImportRejected([], "USER_IMPORT_INVALID_FILE")
        # 保存 content 的本次读取快照，后续校验以同一份输入为准
        content = await file.read(MAX_FILE_BYTES + 1)
        # 异步调用完成后保留 rows，供 import_users 后续步骤使用
        rows = await run_in_threadpool(read_user_workbook, content, default_role=roles[0])
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ImportRejected as exc:
        # 将 import_error、exc、language 交还调用方，作为 import_users 的处理结果
        return import_error(exc, language)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 不保留上传文件；解析后的明文密码只存活于当前创建请求。
        await file.close()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 transactional_session(db) 的生命周期内，由上下文完成退出处理
        async with transactional_session(db):
            # 全批次持有部署准入锁，每行仍由原创建入口重新验签和计数。
            await lock_user_admission(db)
            # 异步调用完成后保留 enterprise，供 import_users 后续步骤使用
            enterprise = await db.get(Enterprise, target_id)
            # 用 enterprise、enterprise.is_active 守住此处前置约束，不满足合法路径时立即拒绝继续
            if enterprise is None or not enterprise.is_active:
                # 终止 import_users 此条失败路径，将异常交给调用方决定后续处理
                raise ImportRejected([], "USER_IMPORT_ENTERPRISE_INVALID")
            # 为 import_users 固定 errors 的成员与顺序，后续处理以此集合为边界
            errors: list[dict[str, Any]] = []
            # 为 import_users 固定 created 的成员与顺序，后续处理以此集合为边界
            created: list[int] = []
            # 逐轮处理 rows，使 import_users 按声明的范围推进
            for row in rows:
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # Savepoint 允许收集多行错误，最终任一失败仍回滚整个外层事务。
                    async with db.begin_nested():
                        # 异步调用完成后保留 department_id，供 import_users 后续步骤使用
                        department_id = await resolve_department(db, actor, target_id, row)
                        # 经 row.user.model_copy 取得 body，供 import_users 后续步骤使用
                        body = row.user.model_copy(update={"enterprise_id": target_id, "department_id": department_id})
                        # 异步调用完成后保留 result，供 import_users 后续步骤使用
                        result = await add_user(body, current_user=actor, db=db)
                        # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
                        payload = json.loads(result.body)
                        # 依据 result.status_code 区分处理路径，保证 import_users 只执行适用分支
                        if result.status_code >= 400:
                            # 经 BoolOp.get 取得 code，供 import_users 后续步骤使用
                            code = (payload.get("data") or {}).get("error_code", "USER_IMPORT_FIELD_INVALID")
                            # 终止 import_users 此条失败路径，将异常交给调用方决定后续处理
                            raise ImportRejected([{**row_error(row.number, "", code), "message": payload["message"]}])
                        # 通过 created.append 维护 import_users 的阶段集合，使后续成员处理基于最新状态
                        created.append(payload["data"]["id"])
                # 捕获此处列出的异常，按该分支的规则处理失败
                except ImportRejected as exc:
                    # 通过 errors.extend 维护 import_users 的阶段集合，使后续成员处理基于最新状态
                    errors.extend(exc.errors)
                # 捕获此处列出的异常，按该分支的规则处理失败
                except LicensingError as exc:
                    # 授权源故障必须保持 5xx；名额或权益拒绝可定位到该行并整批回滚。
                    if exc.status_code >= 500:
                        # 终止 import_users 此条失败路径，将异常交给调用方决定后续处理
                        raise
                    # 通过 errors.append 维护 import_users 的阶段集合，使后续成员处理基于最新状态
                    errors.append(row_error(row.number, "", exc.code))
                # 捕获此处列出的异常，按该分支的规则处理失败
                except IntegrityError:
                    # 并发唯一键冲突只返回稳定原因，不泄露 SQL 参数中的明文资料。
                    errors.append(row_error(row.number, "", "USER_IMPORT_CONFLICT"))
            # 用 errors 守住此处前置约束，不满足合法路径时立即拒绝继续
            if errors:
                # 终止 import_users 此条失败路径，将异常交给调用方决定后续处理
                raise ImportRejected(errors)
            # 等待 AuditService.log 完成 import_users 此阶段的边界操作
            await AuditService.log(
                db,
                user_id=actor.id,
                enterprise_id=target_id,
                action="user.import",
                target_type="user",
                detail={"count": len(created), "user_ids": created},
            )
        # 成功只在外层提交完成后确认，不返回密码或整行导入内容。
        return success(data={"success_count": len(created), "failed_count": 0, "user_ids": created})
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ImportRejected as exc:
        # 将 import_error、exc、language 交还调用方，作为 import_users 的处理结果
        return import_error(exc, language)
