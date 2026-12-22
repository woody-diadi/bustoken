"""F05：真实 HTTP、服务事务和 MySQL 验证资料清空、唯一约束与重新读取。"""

# 装配 AsyncIterator 依赖，使 test_user_profile_clear_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 dataclass 依赖，使 test_user_profile_clear_mysql 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 json 依赖，使 test_user_profile_clear_mysql 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_user_profile_clear_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_user_profile_clear_mysql 使用标准接口完成其职责
import subprocess

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_user_profile_clear_mysql 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_user_profile_clear_mysql 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import users

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import local_schema as local_schema


# 测试资料只写入随机隔离库，三个字段有不同的非空基线以检测误清空兄弟字段。
INITIAL = {"email": "f05-old@example.test", "employee_no": "F05-OLD", "position": "Engineer"}
# 为 user_profile_clear_mysql 准备 FRESH 场景数据
FRESH = {"email": "f05-new@example.test", "employee_no": "F05-NEW", "position": "Senior Engineer"}


@dataclass
class ProfileFlow:
    """保持真实事务和权限判断，仅替换数据库位置及登录身份。"""

    # 固定 sessions 的字段类型边界，供构造与后续校验保持一致
    sessions: async_sessionmaker[AsyncSession]
    # 固定 client 的字段类型边界，供构造与后续校验保持一致
    client: AsyncClient


@pytest_asyncio.fixture
async def profile_flow(local_schema: str) -> AsyncIterator[ProfileFlow]:
    """每个 HTTP 请求独立会话，确保 GET 不会读取前一次请求的 ORM 缓存。"""
    # 为 profile_flow 准备 engine 场景数据
    engine = _engine(local_schema)
    # 为 profile_flow 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 profile_flow 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 profile_flow 此阶段的边界操作
    app.include_router(users.router)

    # 定义异步函数 database，封装此处处理步骤
    async def database() -> AsyncIterator[AsyncSession]:
        # 未提交的异常请求在释放会话时回滚，成功请求依赖生产事务提交。
        async with sessions() as db:
            # 向调用方逐项交付 db
            yield db

    # 定义异步函数 principal，接收 db
    async def principal(db: AsyncSession = Depends(get_db)) -> User:
        # 只激活隔离样本企业主，不以系统管理员绕过租户和角色边界。
        actor = await db.get(User, 101)
        # 核对 actor 满足 principal 的预期契约
        assert actor is not None
        # 将 actor 交还调用方，作为 principal 的处理结果
        return actor

    # 为 profile_flow 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 为 profile_flow 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = principal
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留正式外键与唯一约束；种子的无效凭据无法用于真实登录。
        async with sessions.begin() as db:
            # 等待 db.execute 完成 profile_flow 此阶段的边界操作
            await db.execute(update(User).where(User.id.in_([101, 103])).values(is_active=True))
            # 等待 db.execute 完成 profile_flow 此阶段的边界操作
            await db.execute(
                update(User).where(User.id == 103).values(**INITIAL, requests_per_minute=17, max_concurrency=3)
            )
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://f05.invalid") as client:
            # 向调用方逐项交付 ProfileFlow(sessions, client)
            yield ProfileFlow(sessions, client)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 关闭连接池后，外层夹具只销毁它自己创建的随机库。
        await engine.dispose()


async def read_profile(flow: ProfileFlow, user_id: int) -> dict:
    """同时核对独立 GET 与新 SQL 会话，防止成功响应掩盖没有实际保存。"""
    # 保留 response 的实际执行结果，供 read_profile 核对行为
    response = await flow.client.get(f"/api/v1/users/{user_id}")
    # 核对 response.status_code 满足 read_profile 的预期契约
    assert response.status_code == 200, response.text
    # 为 read_profile 准备 data 场景数据
    data = response.json()["data"]
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as db:
        # 为 read_profile 准备 row 场景数据
        row = await db.get(User, user_id)
        # 核对 row 满足 read_profile 的预期契约
        assert row is not None
        # 逐轮处理 INITIAL，使 read_profile 按声明的范围推进
        for field in INITIAL:
            # 核对 getattr、row、field、data 满足 read_profile 的预期契约
            assert getattr(row, field) == data[field]
    # 将 data 交还调用方，作为 read_profile 的处理结果
    return data


@pytest.mark.integration
@pytest.mark.parametrize("field", tuple(INITIAL))
async def test_profile_patch_null_blank_omitted_and_text_roundtrip(profile_flow: ProfileFlow, field: str) -> None:
    """单字段的省略、清空、原值和新值都不会改动其他资料、权限或限流。"""
    # 为 profile_patch_null_blank_omitted_and_text_roundtrip 准备 flow 场景数据
    flow = profile_flow
    # 为 profile_patch_null_blank_omitted_and_text_roundtrip 准备 cases 场景数据
    cases = [({}, INITIAL[field])]
    # 推进 cases 的累计状态，让后续判定包含本轮处理结果
    cases += [({field: value}, None) for value in (None, "", " \t\n\u3000 ")]
    # 推进 cases 的累计状态，让后续判定包含本轮处理结果
    cases += [({field: INITIAL[field]}, INITIAL[field]), ({field: f" {FRESH[field]} "}, FRESH[field])]
    # 将无关字段显式设为 null，验证本次清空权限没有扩展到角色、密码和限流。
    unchanged_nulls = dict.fromkeys(
        [
            "role",
            "password",
            "is_active",
            "enterprise_id",
            "department_id",
            "custom_role_id",
            "requests_per_minute",
            "max_concurrency",
        ]
    )
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as db:
        # 为 profile_patch_null_blank_omitted_and_text_roundtrip 准备 before 场景数据
        before = await db.get(User, 103)
        # 核对 before 满足 profile_patch_null_blank_omitted_and_text_roundtrip 的预期契约
        assert before is not None
        # 为 profile_patch_null_blank_omitted_and_text_roundtrip 准备 credentials 场景数据
        credentials = (before.password_hash, before.auth_version, before.custom_role_id)
        # 为 profile_patch_null_blank_omitted_and_text_roundtrip 准备 original_scope 场景数据
        original_scope = (before.enterprise_id, before.department_id)
    # 逐轮处理 cases，使 test_profile_patch_null_blank_omitted_and_text_roundtrip 按声明的范围推进
    for patch, expected in cases:
        # 每种空值都从非空数据开始，避免前一轮已清空导致假阳性。
        async with flow.sessions.begin() as db:
            # 等待 db.execute 完成 test_profile_patch_null_blank_omitted_and_text_roundtrip 此阶段的边界操作
            await db.execute(update(User).where(User.id == 103).values(**INITIAL))
        # 保留 response 的实际执行结果，供 profile_patch_null_blank_omitted_and_text_roundtrip 核对行为
        response = await flow.client.put("/api/v1/users/103", json={**unchanged_nulls, **patch})
        # 核对 response.status_code 满足 profile_patch_null_blank_omitted_and_text_roundtrip 的预期契约
        assert response.status_code == 200, response.text
        # 核对 response.json 满足 profile_patch_null_blank_omitted_and_text_roundtrip 的预期契约
        assert response.json()["code"] == 200, response.text
        # 为 profile_patch_null_blank_omitted_and_text_roundtrip 准备 saved 场景数据
        saved = await read_profile(flow, 103)
        # 核对 key、field、INITIAL、expected、saved 满足 profile_patch_null_blank_omitted_and_text_roundtrip 的预期契约
        assert {key: saved[key] for key in INITIAL} == {**INITIAL, field: expected}
        # 核对 saved 满足 profile_patch_null_blank_omitted_and_text_roundtrip 的预期契约
        assert saved["requests_per_minute"] == 17 and saved["max_concurrency"] == 3
        # 核对 saved 满足 profile_patch_null_blank_omitted_and_text_roundtrip 的预期契约
        assert saved["role"] == "employee" and saved["is_active"] is True
        # 核对 original_scope、saved 满足 profile_patch_null_blank_omitted_and_text_roundtrip 的预期契约
        assert (saved["enterprise_id"], saved["department_id"]) == original_scope
        # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
        async with flow.sessions() as db:
            # 为 profile_patch_null_blank_omitted_and_text_roundtrip 准备 row 场景数据
            row = await db.get(User, 103)
            # 核对 credentials、row.password_hash、row.auth_version、row.custom_role_id 满足 profile_patch_null_blank_omitted_…
            assert (row.password_hash, row.auth_version, row.custom_role_id) == credentials
            # 清空动作与资料更新同事务留痕，省略字段不应出现在审计补丁中。
            event = await db.scalar(select(AuditOutboxEvent).order_by(AuditOutboxEvent.id.desc()).limit(1))
            # 核对 event 满足 profile_patch_null_blank_omitted_and_text_roundtrip 的预期契约
            assert event is not None
            # 核对 patch、event.payload、field、expected 满足 profile_patch_null_blank_omitted_and_text_roundtrip 的预期契约
            assert event.payload["detail"]["updated_fields"] == ({field: expected} if patch else {})


@pytest.mark.integration
async def test_real_vue_requests_clear_and_create_multiple_blank_profiles(profile_flow: ProfileFlow) -> None:
    """将真实 Vue 对话框生成的 JSON 送进后端，验证三个 NULL 可保存且不互相冲突。"""
    # Node 只运行本地组件回归，HTTP 仍通过隔离数据库的进程内 ASGI 执行。
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    # 为 real_vue_requests_clear_and_create_multiple_blank_profiles 准备 run 场景数据
    run = subprocess.run(
        ["node", "scripts/check-user-profile-clear.mjs", "--wire-json"],
        cwd=frontend,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=True,
    )
    # 为 real_vue_requests_clear_and_create_multiple_blank_profiles 准备 requests 场景数据
    requests = json.loads(run.stdout)["requests"]
    # 保留 response 的实际执行结果，供 real_vue_requests_clear_and_create_multiple_blank_profiles 核对行为
    response = await profile_flow.client.put("/api/v1" + requests["update"]["path"], json=requests["update"]["body"])
    # 核对 response.json 满足 real_vue_requests_clear_and_create_multiple_blank_profiles 的预期契约
    assert response.json()["code"] == 200, response.text
    # 为 real_vue_requests_clear_and_create_multiple_blank_profiles 准备 saved 场景数据
    saved = await read_profile(profile_flow, 103)
    # 核对 all、field、INITIAL、saved 满足 real_vue_requests_clear_and_create_multiple_blank_profiles 的预期契约
    assert all(saved[field] is None for field in INITIAL)
    # 两个新用户都留空时必须落 SQL NULL，不能因空字符串唯一索引而失败。
    for index in range(2):
        # 为 real_vue_requests_clear_and_create_multiple_blank_profiles 准备 body 场景数据
        body = {**requests["create"]["body"], "username": f"f05-empty-{index}"}
        # 为 real_vue_requests_clear_and_create_multiple_blank_profiles 准备 created 场景数据
        created = await profile_flow.client.post("/api/v1/users", json=body)
        # 核对 created.json 满足 real_vue_requests_clear_and_create_multiple_blank_profiles 的预期契约
        assert created.json()["code"] == 200, created.text
        # 为 real_vue_requests_clear_and_create_multiple_blank_profiles 准备 loaded 场景数据
        loaded = await read_profile(profile_flow, created.json()["data"]["id"])
        # 核对 all、field、INITIAL、loaded 满足 real_vue_requests_clear_and_create_multiple_blank_profiles 的预期契约
        assert all(loaded[field] is None for field in INITIAL)
    # 直接 API 创建同样需要去空白，不能仅依赖前端格式化。
    body = {
        **requests["create"]["body"],
        "username": "f05-trimmed",
        **{key: f" {value} " for key, value in FRESH.items()},
    }
    # 为 real_vue_requests_clear_and_create_multiple_blank_profiles 准备 created 场景数据
    created = await profile_flow.client.post("/api/v1/users", json=body)
    # 核对 created.json 满足 real_vue_requests_clear_and_create_multiple_blank_profiles 的预期契约
    assert created.json()["code"] == 200, created.text
    # 为 real_vue_requests_clear_and_create_multiple_blank_profiles 准备 loaded 场景数据
    loaded = await read_profile(profile_flow, created.json()["data"]["id"])
    # 核对 FRESH、key、loaded、INITIAL 满足 real_vue_requests_clear_and_create_multiple_blank_profiles 的预期契约
    assert {key: loaded[key] for key in INITIAL} == FRESH


@pytest.mark.integration
async def test_nonempty_uniqueness_survives_and_clearing_releases_values(profile_flow: ProfileFlow) -> None:
    """非空唯一约束继续生效，失败请求回滚，清空后原邮箱和工号可被重新使用。"""
    # 为 nonempty_uniqueness_survives_and_clearing_releases_values 准备 flow 场景数据
    flow = profile_flow
    # 将数据库操作限定在 flow.sessions.begin() 的生命周期内，由上下文完成退出处理
    async with flow.sessions.begin() as db:
        # 等待 db.execute 完成 test_nonempty_uniqueness_survives_and_clearing_releases_values 此阶段的边界操作
        await db.execute(update(User).where(User.id == 100).values(**FRESH))
    # 邮箱沿用业务错误，工号沿用数据库唯一约束；本回归检查持久化与回滚语义。
    for field in ("email", "employee_no"):
        # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
        async with flow.sessions() as db:
            # 为 nonempty_uniqueness_survives_and_clearing_releases_values 准备 audits_before 场景数据
            audits_before = await db.scalar(select(func.count()).select_from(AuditOutboxEvent))
        # 依据 field 区分处理路径，保证 test_nonempty_uniqueness_survives_and_clearing_releases_values 只执行适用分支
        if field == "email":
            # 为 nonempty_uniqueness_survives_and_clearing_releases_values 准备 denied 场景数据
            denied = await flow.client.put("/api/v1/users/100", json={field: f" {INITIAL[field]} "})
            # 核对 denied.json 满足 nonempty_uniqueness_survives_and_clearing_releases_values 的预期契约
            assert denied.json()["code"] == 400, denied.text
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 nonempty_uniqueness_survives_and_clearing_releases_values 通过
            with pytest.raises(IntegrityError, match="uq_user_enterprise_empno"):
                # 等待 flow.client.put 完成 test_nonempty_uniqueness_survives_and_clearing_releases_values 此阶段的边界操作
                await flow.client.put("/api/v1/users/100", json={field: f" {INITIAL[field]} "})
        # 为 nonempty_uniqueness_survives_and_clearing_releases_values 准备 current 场景数据
        current = await read_profile(flow, 100)
        # 核对 FRESH、key、current、INITIAL 满足 nonempty_uniqueness_survives_and_clearing_releases_values 的预期契约
        assert {key: current[key] for key in INITIAL} == FRESH
        # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
        async with flow.sessions() as db:
            # 核对 audits_before、db.scalar、select(…).select_from、AuditOutboxEvent、s… 满足 nonempty_uniqueness_survives_and_…
            assert await db.scalar(select(func.count()).select_from(AuditOutboxEvent)) == audits_before
    # 原持有者清空后，另一个用户能取得原值，两个请求都通过 GET 和 SQL 复读。
    cleared = await flow.client.put("/api/v1/users/103", json=dict.fromkeys(INITIAL))
    # 核对 cleared.json 满足 nonempty_uniqueness_survives_and_clearing_releases_values 的预期契约
    assert cleared.json()["code"] == 200, cleared.text
    # 为 nonempty_uniqueness_survives_and_clearing_releases_values 准备 loaded 场景数据
    loaded = await read_profile(flow, 103)
    # 核对 all、field、INITIAL、loaded 满足 nonempty_uniqueness_survives_and_clearing_releases_values 的预期契约
    assert all(loaded[field] is None for field in INITIAL)
    # 为 nonempty_uniqueness_survives_and_clearing_releases_values 准备 reassigned 场景数据
    reassigned = await flow.client.put("/api/v1/users/100", json=INITIAL)
    # 核对 reassigned.json 满足 nonempty_uniqueness_survives_and_clearing_releases_values 的预期契约
    assert reassigned.json()["code"] == 200, reassigned.text
    # 为 nonempty_uniqueness_survives_and_clearing_releases_values 准备 loaded 场景数据
    loaded = await read_profile(flow, 100)
    # 核对 INITIAL、field、loaded 满足 nonempty_uniqueness_survives_and_clearing_releases_values 的预期契约
    assert {field: loaded[field] for field in INITIAL} == INITIAL


@pytest.mark.integration
async def test_invalid_json_types_are_rejected_without_saving(profile_flow: ProfileFlow) -> None:
    """错误类型经真实 HTTP 返回 422，不得清空用户资料或产生审计意图。"""
    # 每种错误都同时经过新增和更新入口，确保共享规范化不会扩大可接受类型。
    for field in INITIAL:
        # 逐轮处理 此处限定的输入，使 test_invalid_json_types_are_rejected_without_saving 按声明的范围推进
        for invalid in (False, 0, [], {}, ["text"]):
            # 为 invalid_json_types_are_rejected_without_saving 准备 patch 场景数据
            patch = await profile_flow.client.put("/api/v1/users/103", json={field: invalid})
            # 核对 patch.status_code 满足 invalid_json_types_are_rejected_without_saving 的预期契约
            assert patch.status_code == 422, patch.text
            # 为 invalid_json_types_are_rejected_without_saving 准备 create 场景数据
            create = await profile_flow.client.post(
                "/api/v1/users",
                json={"username": "f05-invalid", "password": "f05-test-password", "department_id": 10, field: invalid},
            )
            # 核对 create.status_code 满足 invalid_json_types_are_rejected_without_saving 的预期契约
            assert create.status_code == 422, create.text
    # 为 invalid_json_types_are_rejected_without_saving 准备 loaded 场景数据
    loaded = await read_profile(profile_flow, 103)
    # 核对 INITIAL、key、loaded 满足 invalid_json_types_are_rejected_without_saving 的预期契约
    assert {key: loaded[key] for key in INITIAL} == INITIAL
    # 将数据库操作限定在 profile_flow.sessions() 的生命周期内，由上下文完成退出处理
    async with profile_flow.sessions() as db:
        # 核对 db.scalar、select(…).select_from、AuditOutboxEvent、select、func.cou… 满足 invalid_json_types_are_rejected_witho…
        assert await db.scalar(select(func.count()).select_from(AuditOutboxEvent)) == 0
        # 核对 db.scalar、select(…).where、User.username、select 满足 invalid_json_types_are_rejected_without_saving 的预期契约
        assert await db.scalar(select(User).where(User.username == "f05-invalid")) is None
