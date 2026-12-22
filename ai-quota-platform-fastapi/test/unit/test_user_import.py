"""真实 XLSX、生产用户路由和 SQLite 事务验证批量导入及相关管理修复。"""

# 外部认证由已知身份替代；角色校验、授权验签、用户写入和审计全部保留。
from collections.abc import AsyncIterator

# 装配 UTC, datetime 依赖，使 test_user_import 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 BytesIO 依赖，使 test_user_import 使用标准接口完成其职责
from io import BytesIO

# 装配 Any, cast 依赖，使 test_user_import 使用标准接口完成其职责
from typing import Any, cast

# 装配 ZipFile 依赖，使 test_user_import 使用标准接口完成其职责
from zipfile import ZipFile

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 Workbook, load_workbook 依赖，使 test_user_import 使用标准接口完成其职责
from openpyxl import Workbook, load_workbook

# 装配 pytest 依赖，使 test_user_import 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Integer, MetaData, Table, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Department

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import enterprises, users

# 复用真实实现 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicensingError

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.licensing，避免在本模块复制其规则
from app.domains.platform.models.licensing import LicensingInstallation

# 复用真实实现 app.domains.platform.models.role，避免在本模块复制其规则
from app.domains.platform.models.role import Role

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_enforcement as gate

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_service

# 复用真实实现 app.domains.platform.services.user_import_excel，避免在本模块复制其规则
from app.domains.platform.services.user_import_excel import COLUMNS, MAX_FILE_BYTES, make_user_template

# 复用真实实现 app.domains.platform.services.user_service，避免在本模块复制其规则
from app.domains.platform.services.user_service import UserService

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer


@pytest.fixture
async def import_db(issuer: Issuer, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncSession]:
    """隔离生产表和真实签名社区策略，不连接业务数据库。"""
    # 为 import_db 准备 metadata 场景数据
    metadata = MetaData()
    # 逐轮处理 Enterprise、Department、Role、User、LicensingInstallation，使 import_db 按声明的范围推进
    for model in (Enterprise, Department, Role, User, LicensingInstallation, AuditOutboxEvent):
        # 调用 cast(…).to_metadata 完成 import_db 此阶段的边界操作
        cast(Table, model.__table__).to_metadata(metadata)
    # SQLite 的自增主键必须是 INTEGER，其他列保留生产约束。
    metadata.tables["audit_outbox_events"].c.id.type = Integer()
    # 为 import_db 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 为 import_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gate, "get_license_verifier", lambda: issuer.verifier)
    # 为 import_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(licensing_service, "get_license_verifier", lambda: issuer.verifier)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 为 import_db 准备 raw 场景数据
            raw = await connection.get_raw_connection()
            # 核对 raw.driver_connection 满足 import_db 的预期契约
            assert raw.driver_connection is not None
            # 等待 raw.driver_connection.create_function 完成 import_db 此阶段的边界操作
            await raw.driver_connection.create_function("CHAR_LENGTH", 1, len)
            # 等待 connection.run_sync 完成 import_db 此阶段的边界操作
            await connection.run_sync(metadata.create_all)
        # 将数据库操作限定在 AsyncSession(engine, expire_on_commit=False) 的生命周期内，由上下文完成退出处理
        async with AsyncSession(engine, expire_on_commit=False) as db:
            # 一个系统管理员抵扣后已有两个人，尚有三个社区名额。
            db.add_all(
                [
                    Enterprise(id=1, code="default", name="默认企业"),
                    Enterprise(id=2, code="acme", name="Acme"),
                    Enterprise(id=3, code="other", name="Other"),
                    Department(id=20, enterprise_id=2, code="eng", name="Engineering", status="active"),
                    Department(id=21, enterprise_id=2, code="sales", name="Sales", status="active"),
                    Department(id=30, enterprise_id=3, code="other-only", name="Other", status="active"),
                    User(id=1, username="admin", password_hash="unused", role="admin", enterprise_id=1),
                    User(id=2, username="owner", password_hash="unused", role="enterprise_owner", enterprise_id=2),
                    User(
                        id=3,
                        username="manager",
                        password_hash="unused",
                        role="department_admin",
                        enterprise_id=2,
                        department_id=20,
                    ),
                ]
            )
            # 提交事务，使本次数据库变更生效
            await db.commit()
            # 向调用方逐项交付 db
            yield db
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 import_db 结束后继续占用该资源
        await engine.dispose()


def workbook_bytes(rows: list[list[Any]], *, headers: tuple[str, ...] = COLUMNS) -> bytes:
    """生成真实 XLSX 输入，测试不会绕过文件解析。"""
    # 为 workbook_bytes 准备 book 场景数据
    book = Workbook()
    # 为 workbook_bytes 准备 sheet 场景数据
    sheet = book.active
    # 核对 sheet 满足 workbook_bytes 的预期契约
    assert sheet is not None
    # 为 workbook_bytes 准备 sheet.title 场景数据
    sheet.title = "Users"
    # 通过 sheet.append 维护 workbook_bytes 的阶段集合，使后续成员处理基于最新状态
    sheet.append(headers)
    # 逐轮处理 rows，使 workbook_bytes 按声明的范围推进
    for row in rows:
        # 通过 sheet.append 维护 workbook_bytes 的阶段集合，使后续成员处理基于最新状态
        sheet.append(row)
    # 保留 output 的实际执行结果，供 workbook_bytes 核对行为
    output = BytesIO()
    # 调用 book.save 完成 workbook_bytes 此阶段的边界操作
    book.save(output)
    # 完成 book.close 的资源收尾，避免 workbook_bytes 结束后继续占用该资源
    book.close()
    # 将 output.getvalue 交还调用方，作为 workbook_bytes 的处理结果
    return output.getvalue()


def user_row(
    name: str, *, role: str = "employee", department: str = "eng", password: Any = "test-password"
) -> list[Any]:
    """给每个用例提供可精确改动的有效行。"""
    # 将 name、password、role、department 交还调用方，作为 user_row 的处理结果
    return [name, password, None, None, role, department, None]


def api_for(db: AsyncSession, actor: User) -> FastAPI:
    """装配实际路由，租户和角色校验不打桩。"""
    # 为 api_for 准备 api 场景数据
    api = FastAPI()
    # 调用 api.add_middleware 完成 api_for 此阶段的边界操作
    api.add_middleware(LanguageMiddleware)
    # 调用 api.include_router 完成 api_for 此阶段的边界操作
    api.include_router(users.router)
    # 调用 api.include_router 完成 api_for 此阶段的边界操作
    api.include_router(enterprises.router)
    # 调用 api.add_exception_handler 完成 api_for 此阶段的边界操作
    api.add_exception_handler(LicensingError, gate.licensing_error_handler)
    # 为 api_for 绑定 api.dependency_overrides[get_db] 回调，使后续调用复用同一处理规则
    api.dependency_overrides[get_db] = lambda: db
    # 为 api_for 绑定 api.dependency_overrides[get_current_user] 回调，使后续调用复用同一处理规则
    api.dependency_overrides[get_current_user] = lambda: actor
    # 将 api 交还调用方，作为 api_for 的处理结果
    return api


async def upload(db: AsyncSession, content: bytes, *, actor_id: int = 2, target: int | None = None) -> Any:
    """通过 multipart HTTP 请求访问导入边界。"""
    # 为 upload 准备 actor 场景数据
    actor = await db.get(User, actor_id)
    # 核对 actor 满足 upload 的预期契约
    assert actor is not None
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api_for(d… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api_for(db, actor)), base_url="http://test") as client:
        # 将 client.post、content、target、str 交还调用方，作为 upload 的处理结果
        return await client.post(
            "/api/v1/users/import",
            files={"file": ("users.xlsx", content)},
            data={"enterprise_id": str(target)} if target is not None else {},
        )


async def test_template_round_trip_and_atomic_success(import_db: AsyncSession) -> None:
    """下载的真实中文模板能导入，前导零和密码原文不被改写或回显。"""
    # 为 template_round_trip_and_atomic_success 准备 actor 场景数据
    actor = await import_db.get(User, 2)
    # 核对 actor 满足 template_round_trip_and_atomic_success 的预期契约
    assert actor is not None
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api_for(i… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api_for(import_db, actor)), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 template_round_trip_and_atomic_success 核对行为
        response = await client.get("/api/v1/users/import/template")
    # 核对 response.status_code、response.headers 满足 template_round_trip_and_atomic_success 的预期契约
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    # 为 template_round_trip_and_atomic_success 准备 book 场景数据
    book = load_workbook(BytesIO(response.content))
    # 通过 book[索引].append 维护 test_template_round_trip_and_atomic_success 的阶段集合，使后续成员处理基于最新状态
    book["Users"].append([])
    # 为 template_round_trip_and_atomic_success 准备 values 场景数据
    values = user_row("alice", password="00123456")
    # 为 template_round_trip_and_atomic_success 准备 values[3] 场景数据
    values[3] = "0007"
    # 逐轮处理 enumerate、values，使 test_template_round_trip_and_atomic_success 按声明的范围推进
    for index, value in enumerate(values, 1):
        # 调用 book[索引].cell 完成 test_template_round_trip_and_atomic_success 此阶段的边界操作
        book["Users"].cell(2, index, value)
    # 保留 output 的实际执行结果，供 template_round_trip_and_atomic_success 核对行为
    output = BytesIO()
    # 调用 book.save 完成 test_template_round_trip_and_atomic_success 此阶段的边界操作
    book.save(output)
    # 完成 book.close 的资源收尾，避免 test_template_round_trip_and_atomic_success 结束后继续占用该资源
    book.close()
    # 保留 result 的实际执行结果，供 template_round_trip_and_atomic_success 核对行为
    result = await upload(import_db, output.getvalue())
    # 核对 result.status_code 满足 template_round_trip_and_atomic_success 的预期契约
    assert result.status_code == 200, result.text
    # 核对 result.json 满足 template_round_trip_and_atomic_success 的预期契约
    assert result.json()["data"]["success_count"] == 1
    # 按查询约定提取 saved，让后续逻辑区分空结果和实际记录
    saved = (await import_db.execute(select(User).where(User.username == "alice"))).scalar_one()
    # 核对 saved.employee_no、saved.check_password 满足 template_round_trip_and_atomic_success 的预期契约
    assert saved.employee_no == "0007" and saved.check_password("00123456")
    # 核对 saved.enterprise_id、saved.department_id 满足 template_round_trip_and_atomic_success 的预期契约
    assert saved.enterprise_id == 2 and saved.department_id == 20
    # 核对 result.text 满足 template_round_trip_and_atomic_success 的预期契约
    assert "00123456" not in result.text
    # 核对 import_db.scalar、select(…).select_from、AuditOutboxEvent、select、f… 满足 template_round_trip_and_atomic_success 的预…
    assert await import_db.scalar(select(func.count()).select_from(AuditOutboxEvent)) == 2


@pytest.mark.parametrize(
    "failure", ["duplicate", "role", "department", "missing_department", "quota", "employee_number"]
)
async def test_invalid_batch_rolls_back_users_and_audit(import_db: AsyncSession, failure: str) -> None:
    """即使前行成功，后行失败也不能留下用户、名额或成功审计。"""
    # 为 invalid_batch_rolls_back_users_and_audit 准备 rows 场景数据
    rows = [user_row("first"), user_row("second")]
    # 依据 failure 区分处理路径，保证 test_invalid_batch_rolls_back_users_and_audit 只执行适用分支
    if failure == "duplicate":
        # 为 invalid_batch_rolls_back_users_and_audit 准备 rows[1][0] 场景数据
        rows[1][0] = "owner"
    # 依据 failure 区分处理路径，保证 test_invalid_batch_rolls_back_users_and_audit 只执行适用分支
    elif failure == "role":
        # 为 invalid_batch_rolls_back_users_and_audit 准备 rows[1][4] 场景数据
        rows[1][4] = "admin"
    # 依据 failure 区分处理路径，保证 test_invalid_batch_rolls_back_users_and_audit 只执行适用分支
    elif failure == "department":
        # 为 invalid_batch_rolls_back_users_and_audit 准备 rows[1][5] 场景数据
        rows[1][5] = "other-only"
    # 依据 failure 区分处理路径，保证 test_invalid_batch_rolls_back_users_and_audit 只执行适用分支
    elif failure == "missing_department":
        # 为 invalid_batch_rolls_back_users_and_audit 准备 rows[1][5] 场景数据
        rows[1][5] = ""
    # 依据 failure 区分处理路径，保证 test_invalid_batch_rolls_back_users_and_audit 只执行适用分支
    elif failure == "quota":
        # 推进 rows 的累计状态，让后续判定包含本轮处理结果
        rows += [user_row("third"), user_row("fourth")]
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 invalid_batch_rolls_back_users_and_audit 准备 rows[0][3], rows[1][3] 场景数据
        rows[0][3] = rows[1][3] = "same-number"
    # 保留 response 的实际执行结果，供 invalid_batch_rolls_back_users_and_audit 核对行为
    response = await upload(import_db, workbook_bytes(rows))
    # 核对 response.status_code 满足 invalid_batch_rolls_back_users_and_audit 的预期契约
    assert response.status_code == 400, response.text
    # 为 invalid_batch_rolls_back_users_and_audit 准备 body 场景数据
    body = response.json()["data"]
    # 核对 body 满足 invalid_batch_rolls_back_users_and_audit 的预期契约
    assert body["success_count"] == 0 and body["errors"][0]["row"] >= 3
    # 核对 response.text 满足 invalid_batch_rolls_back_users_and_audit 的预期契约
    assert "{role}" not in response.text
    # 核对 response.text 满足 invalid_batch_rolls_back_users_and_audit 的预期契约
    assert "test-password" not in response.text
    # 核对 import_db.scalar、select(…).select_from、User、select、func.count 满足 invalid_batch_rolls_back_users_and_audit 的预期契约
    assert await import_db.scalar(select(func.count()).select_from(User)) == 3
    # 核对 import_db.scalar、select(…).select_from、AuditOutboxEvent、select、f… 满足 invalid_batch_rolls_back_users_and_audit …
    assert await import_db.scalar(select(func.count()).select_from(AuditOutboxEvent)) == 0
    # 失败回滚释放了名额，修正后同一用户名可成功创建。
    assert (await upload(import_db, workbook_bytes([user_row("first")]))).status_code == 200


@pytest.mark.parametrize(
    "kind",
    [
        "formula",
        "numeric_password",
        "blank_password",
        "empty",
        "headers",
        "too_many",
        "invalid_zip",
        "oversized",
        "xml_entity",
        "truncated_sheet",
        "invalid_numeric_cell",
        "forged_dimension",
    ],
)
async def test_bad_workbooks_are_bounded_and_leave_no_users(import_db: AsyncSession, kind: str) -> None:
    """文件错误全部返回可处理的 400，不暴露密码或创建账号。"""
    # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 row 场景数据
    row = user_row("malformed")
    # 依据 kind 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
    if kind == "formula":
        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 row[1] 场景数据
        row[1] = '=HYPERLINK("https://example.invalid/secret")'
    # 依据 kind 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
    elif kind == "numeric_password":
        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 row[1] 场景数据
        row[1] = 12345678
    # 依据 kind 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
    elif kind == "blank_password":
        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 row[1] 场景数据
        row[1] = None
    # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 content 场景数据
    content = workbook_bytes([] if kind == "empty" else [row])
    # 依据 kind 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
    if kind == "headers":
        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 content 场景数据
        content = workbook_bytes([row], headers=("wrong",))
    # 依据 kind 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
    elif kind == "too_many":
        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 content 场景数据
        content = workbook_bytes([user_row(f"u-{i}") for i in range(201)])
    # 依据 kind 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
    elif kind == "invalid_zip":
        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 content 场景数据
        content = b"not-an-excel-file"
    # 依据 kind 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
    elif kind == "oversized":
        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 content 场景数据
        content = b"x" * (MAX_FILE_BYTES + 1)
    # 依据 kind 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
    elif kind == "xml_entity":
        # 保留 output 的实际执行结果，供 bad_workbooks_are_bounded_and_leave_no_users 核对行为
        output = BytesIO()
        # 把资源使用限定在 ZipFile(output, 'w') 内，退出时交还上下文管理器收尾
        with ZipFile(output, "w") as archive:
            # 调用 archive.writestr 完成 test_bad_workbooks_are_bounded_and_leave_no_users 此阶段的边界操作
            archive.writestr("test.xml", '<!DOCTYPE x [<!ENTITY secret "sensitive">]><x/>')
        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 content 场景数据
        content = output.getvalue()
    # 依据 kind 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
    elif kind in ("truncated_sheet", "invalid_numeric_cell", "forged_dimension"):
        # 修改真实工作簿 XML，覆盖延迟解析失败及伪造维度导致漏读用户的情况。
        output = BytesIO()
        # 把资源使用限定在 ZipFile(BytesIO(content)), ZipFile(output, 'w') 内，退出时交还上下文管理器收尾
        with ZipFile(BytesIO(content)) as source, ZipFile(output, "w") as archive:
            # 逐轮处理 source.namelist，使 test_bad_workbooks_are_bounded_and_leave_no_users 按声明的范围推进
            for name in source.namelist():
                # 保存 payload 的本次读取快照，后续校验以同一份输入为准
                payload = source.read(name)
                # 依据 name 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
                if name == "xl/worksheets/sheet1.xml":
                    # 依据 kind 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
                    if kind == "truncated_sheet":
                        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 payload 场景数据
                        payload = payload[:-12]
                    # 依据 kind 区分处理路径，保证 test_bad_workbooks_are_bounded_and_leave_no_users 只执行适用分支
                    elif kind == "invalid_numeric_cell":
                        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 payload 场景数据
                        payload = payload.replace(
                            b'<c r="B2" t="inlineStr"><is><t>test-password</t></is></c>',
                            b'<c r="B2" t="n"><v>invalid-number</v></c>',
                        )
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else:
                        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 payload 场景数据
                        payload = payload.replace(b'<row r="2">', b'<row r="1003">').replace(b'="A2"', b'="A1003"')
                # 调用 archive.writestr 完成 test_bad_workbooks_are_bounded_and_leave_no_users 此阶段的边界操作
                archive.writestr(name, payload)
        # 为 bad_workbooks_are_bounded_and_leave_no_users 准备 content 场景数据
        content = output.getvalue()
    # 保留 response 的实际执行结果，供 bad_workbooks_are_bounded_and_leave_no_users 核对行为
    response = await upload(import_db, content)
    # 核对 response.status_code 满足 bad_workbooks_are_bounded_and_leave_no_users 的预期契约
    assert response.status_code == 400, response.text
    # 核对 response.text 满足 bad_workbooks_are_bounded_and_leave_no_users 的预期契约
    assert "test-password" not in response.text and "HYPERLINK" not in response.text
    # 核对 import_db.scalar、select(…).select_from、User、select、func.count 满足 bad_workbooks_are_bounded_and_leave_no_users …
    assert await import_db.scalar(select(func.count()).select_from(User)) == 3


async def test_scope_role_and_department_inheritance(import_db: AsyncSession) -> None:
    """批量接口不能提高角色权限、跨企业或跨部门。"""
    # 为 scope_role_and_department_inheritance 准备 content 场景数据
    content = workbook_bytes([user_row("scoped")])
    # 核对 Await.status_code、upload、import_db、content 满足 scope_role_and_department_inheritance 的预期契约
    assert (await upload(import_db, content, target=3)).status_code == 403
    # 核对 Await.status_code、upload、import_db、content 满足 scope_role_and_department_inheritance 的预期契约
    assert (await upload(import_db, content, actor_id=1, target=2)).status_code == 400
    # 核对 Await.status_code、upload、import_db、workbook_bytes、user_row 满足 scope_role_and_department_inheritance 的预期契约
    assert (
        await upload(import_db, workbook_bytes([user_row("dept", department="sales")]), actor_id=3)
    ).status_code == 400
    # 保留 response 的实际执行结果，供 scope_role_and_department_inheritance 核对行为
    response = await upload(import_db, workbook_bytes([user_row("dept", department="")]), actor_id=3)
    # 核对 response.status_code 满足 scope_role_and_department_inheritance 的预期契约
    assert response.status_code == 200, response.text
    # 按查询约定提取 saved，让后续逻辑区分空结果和实际记录
    saved = (await import_db.execute(select(User).where(User.username == "dept"))).scalar_one()
    # 核对 saved.department_id 满足 scope_role_and_department_inheritance 的预期契约
    assert saved.department_id == 20
    # 普通员工连模板也不能获取，不能只靠前端隐藏导入按钮。
    async with AsyncClient(transport=ASGITransport(app=api_for(import_db, saved)), base_url="http://test") as client:
        # 核对 Await.status_code、client.get 满足 scope_role_and_department_inheritance 的预期契约
        assert (await client.get("/api/v1/users/import/template")).status_code == 403
        # 核对 Await.status_code、client.post、content 满足 scope_role_and_department_inheritance 的预期契约
        assert (await client.post("/api/v1/users/import", files={"file": ("users.xlsx", content)})).status_code == 403


async def test_admin_can_import_owners_and_disabled_enterprise_is_rejected(import_db: AsyncSession) -> None:
    """管理员沿用只能创建企业主的矩阵，禁用企业不能接受导入。"""
    # 为 admin_can_import_owners_and_disabled_enterprise_is_rejected 准备 content 场景数据
    content = workbook_bytes([user_row("new-owner", role="enterprise_owner", department="")])
    # 核对 Await.status_code、upload、import_db、content 满足 admin_can_import_owners_and_disabled_enterprise_is_rejected 的预期契约
    assert (await upload(import_db, content, actor_id=1, target=2)).status_code == 200
    # 为 admin_can_import_owners_and_disabled_enterprise_is_rejected 准备 enterprise 场景数据
    enterprise = await import_db.get(Enterprise, 3)
    # 核对 enterprise 满足 admin_can_import_owners_and_disabled_enterprise_is_rejected 的预期契约
    assert enterprise is not None
    # 为 admin_can_import_owners_and_disabled_enterprise_is_rejected 准备 enterprise.is_active 场景数据
    enterprise.is_active = False
    # 提交事务，使本次数据库变更生效
    await import_db.commit()
    # 核对 Await.status_code、upload、import_db、content 满足 admin_can_import_owners_and_disabled_enterprise_is_rejected 的预期契约
    assert (await upload(import_db, content, actor_id=1, target=3)).status_code == 400


async def test_one_admin_allowance_tracks_only_active_undeleted_admins(import_db: AsyncSession) -> None:
    """一个管理员抵扣，额外管理员计数；停用/删除后不能错误抵扣业务账号。"""
    # 核对 licensing_service.count_enabled_users、import_db 满足 one_admin_allowance_tracks_only_active_undeleted_admins 的预期…
    assert await licensing_service.count_enabled_users(import_db) == 2
    # 为 one_admin_allowance_tracks_only_active_undeleted_admins 准备 admin 场景数据
    admin = await import_db.get(User, 1)
    # 核对 admin 满足 one_admin_allowance_tracks_only_active_undeleted_admins 的预期契约
    assert admin is not None
    # 通过 import_db.add 维护 test_one_admin_allowance_tracks_only_active_undeleted_admins 的阶段集合，使后续成员处理基于最新状态
    import_db.add(User(id=4, username="another-admin", password_hash="unused", role="admin", enterprise_id=1))
    # 提交事务，使本次数据库变更生效
    await import_db.commit()
    # 核对 licensing_service.count_enabled_users、import_db 满足 one_admin_allowance_tracks_only_active_undeleted_admins 的预期…
    assert await licensing_service.count_enabled_users(import_db) == 3
    # 为 one_admin_allowance_tracks_only_active_undeleted_admins 准备 admin.is_active 场景数据
    admin.is_active = False
    # 为 one_admin_allowance_tracks_only_active_undeleted_admins 准备 another 场景数据
    another = await import_db.get(User, 4)
    # 核对 another 满足 one_admin_allowance_tracks_only_active_undeleted_admins 的预期契约
    assert another is not None
    # 为 one_admin_allowance_tracks_only_active_undeleted_admins 准备 another.deleted_at 场景数据
    another.deleted_at = datetime.now(UTC).replace(tzinfo=None)
    # 提交事务，使本次数据库变更生效
    await import_db.commit()
    # 核对 licensing_service.count_enabled_users、import_db 满足 one_admin_allowance_tracks_only_active_undeleted_admins 的预期…
    assert await licensing_service.count_enabled_users(import_db) == 2


async def test_selectable_enterprises_and_authoritative_timezones(import_db: AsyncSession) -> None:
    """下拉在分页前排除默认项，普通企业范围与历史管理列表保持完整。"""
    # 为 selectable_enterprises_and_authoritative_timezones 准备 admin 场景数据
    admin = await import_db.get(User, 1)
    # 为 selectable_enterprises_and_authoritative_timezones 准备 owner 场景数据
    owner = await import_db.get(User, 2)
    # 核对 admin、owner 满足 selectable_enterprises_and_authoritative_timezones 的预期契约
    assert admin is not None and owner is not None
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api_for(i… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api_for(import_db, admin)), base_url="http://test") as client:
        # 为 selectable_enterprises_and_authoritative_timezones 准备 full 场景数据
        full = (await client.get("/api/v1/enterprises")).json()["data"]
        # 为 selectable_enterprises_and_authoritative_timezones 准备 filtered 场景数据
        filtered = (await client.get("/api/v1/enterprises", params={"selectable": "true", "per_page": 1})).json()[
            "data"
        ]
        # 核对 full、filtered 满足 selectable_enterprises_and_authoritative_timezones 的预期契约
        assert full["total"] == 3 and filtered["total"] == 2
        # 核对 filtered 满足 selectable_enterprises_and_authoritative_timezones 的预期契约
        assert filtered["items"][0]["id"] == 2
        # 为 selectable_enterprises_and_authoritative_timezones 准备 zones 场景数据
        zones = (await client.get("/api/v1/enterprises/timezones")).json()["data"]
        # 核对 zones 满足 selectable_enterprises_and_authoritative_timezones 的预期契约
        assert "Asia/Shanghai" in zones["items"] and "UTC" in zones["items"] and zones["default"]
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api_for(i… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api_for(import_db, owner)), base_url="http://test") as client:
        # 为 selectable_enterprises_and_authoritative_timezones 准备 scoped 场景数据
        scoped = (await client.get("/api/v1/enterprises", params={"selectable": "true"})).json()["data"]
        # 核对 scoped 满足 selectable_enterprises_and_authoritative_timezones 的预期契约
        assert scoped["total"] == 1 and scoped["items"][0]["id"] == 2


async def test_reenable_only_admin_does_not_require_an_extra_business_slot(import_db: AsyncSession) -> None:
    """已有五个业务账号时可恢复唯一管理员，第二个管理员仍需要名额。"""
    # 为 reenable_only_admin_does_not_require_an_extra_business_slot 准备 admin 场景数据
    admin = await import_db.get(User, 1)
    # 核对 admin 满足 reenable_only_admin_does_not_require_an_extra_business_slot 的预期契约
    assert admin is not None
    # 为 reenable_only_admin_does_not_require_an_extra_business_slot 准备 admin.is_active 场景数据
    admin.is_active = False
    # 调用 import_db.add_all 完成 test_reenable_only_admin_does_not_require_an_extra_business_slot 此阶段的边界操作
    import_db.add_all(
        [
            User(id=i, username=f"enabled-{i}", password_hash="unused", role="employee", enterprise_id=2)
            for i in range(4, 7)
        ]
    )
    # 通过 import_db.add 维护 test_reenable_only_admin_does_not_require_an_extra_business_slot 的阶段集合，使后续成员处理基于最新状态
    import_db.add(User(id=7, username="spare-admin", password_hash="unused", role="admin", is_active=False))
    # 提交事务，使本次数据库变更生效
    await import_db.commit()
    # 核对 licensing_service.count_enabled_users、import_db 满足 reenable_only_admin_does_not_require_an_extra_business_slot…
    assert await licensing_service.count_enabled_users(import_db) == 5
    # 等待 UserService.update_user 完成 test_reenable_only_admin_does_not_require_an_extra_business_slot 此阶段的边界操作
    await UserService.update_user(import_db, 1, is_active=True)
    # 核对 licensing_service.count_enabled_users、import_db 满足 reenable_only_admin_does_not_require_an_extra_business_slot…
    assert await licensing_service.count_enabled_users(import_db) == 5
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 reenable_only_admin_does_not_require_an_extra_business_slot 通过
    with pytest.raises(LicensingError, match="LICENSE_USER_LIMIT_EXCEEDED"):
        # 等待 UserService.update_user 完成 test_reenable_only_admin_does_not_require_an_extra_business_slot 此阶段的边界操作
        await UserService.update_user(import_db, 7, is_active=True)


def test_english_template_is_readable_and_contains_no_sample_credentials() -> None:
    """模板列兼容英文且不内置可误导入的样例账号或密码。"""
    # 为 english_template_is_readable_and_contains_no_sample_credentials 准备 book 场景数据
    book = load_workbook(BytesIO(make_user_template(("enterprise_owner",), language="en")))
    # 核对 COLUMNS、tuple、cell.value、book 满足 english_template_is_readable_and_contains_no_sample_credentials 的预期契约
    assert tuple(cell.value for cell in book["Users"][1]) == COLUMNS
    # 核对 all、cell.value、row、book[索引].iter_rows、book 满足 english_template_is_readable_and_contains_no_sample_credentials …
    assert all(cell.value is None for row in book["Users"].iter_rows(min_row=2) for cell in row)
    # 完成 book.close 的资源收尾，避免 test_english_template_is_readable_and_contains_no_sample_credentials 结束后继续占用该资源
    book.close()
