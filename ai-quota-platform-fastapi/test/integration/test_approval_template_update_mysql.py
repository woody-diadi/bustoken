"""F06：通过真实 HTTP 和隔离 MySQL 验证模板更新的空值边界与原子性。"""

# 每个用例安装正式 DDL/种子，只替换数据库地址与登录主体，不启动外部服务。
from collections.abc import AsyncIterator

# 装配 dataclass 依赖，使 test_approval_template_update_mysql 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 json 依赖，使 test_approval_template_update_mysql 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_approval_template_update_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_approval_template_update_mysql 使用标准接口完成其职责
import subprocess

# 装配 Any 依赖，使 test_approval_template_update_mysql 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_approval_template_update_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_approval_template_update_mysql 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_approval_template_update_mysql 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 使用生产异常映射、语言上下文、路由及服务，检查客户端实际得到的状态。
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.core.exception_handler，避免在本模块复制其规则
from app.core.exception_handler import register_business_error_handler

# 复用真实实现 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError, global_exception_handler

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.platform.api.approvals，避免在本模块复制其规则
from app.domains.platform.api.approvals import router

# 复用真实实现 app.domains.platform.models.approval_template，避免在本模块复制其规则
from app.domains.platform.models.approval_template import ApprovalTemplate

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services.approval_service，避免在本模块复制其规则
from app.domains.platform.services.approval_service import ApprovalService

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import local_schema as local_schema


@dataclass
class TemplateFlow:
    """携带已创建的隔离模板、独立会话和实际模板 UPDATE 执行记录。"""

    # UPDATE 计数能区分请求在写库前被拒绝，还是靠数据库异常回滚。
    sessions: async_sessionmaker[AsyncSession]
    # 固定 client 的字段类型边界，供构造与后续校验保持一致
    client: AsyncClient
    # 固定 template_id 的字段类型边界，供构造与后续校验保持一致
    template_id: int
    # 固定 updates 的字段类型边界，供构造与后续校验保持一致
    updates: list[str]


@pytest.fixture
def licensed_template_management(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise template persistence with the independently purchased component available."""

    # Signed allow/deny behavior is tested in licensing P2; these tests focus on the template HTTP/data contract.
    from app.domains.platform.api import approvals

    # 为 licensed_template_management 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(approvals, "require_components", AsyncMock())


@pytest_asyncio.fixture
async def template_flow(local_schema: str, licensed_template_management: None) -> AsyncIterator[TemplateFlow]:
    """模拟生产 HTTP 的数据库/异常边界，每次请求重新打开真实会话。"""
    # 绑定一次性数据库，SQL 监听不保存参数或任何凭据。
    engine = _engine(local_schema)
    # 为 template_flow 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # Named approvers have to be active when the template is created.
    async with sessions.begin() as db:
        owner = await db.get(User, 101)
        assert owner is not None
        owner.is_active = True
    # 为 template_flow 准备 updates 场景数据
    updates: list[str] = []

    def record_update(_conn: Any, _cursor: Any, statement: str, _params: Any, _context: Any, _many: Any) -> None:
        """记录模板 UPDATE 是否抵达 MySQL 驱动。"""
        # 只统计本项写入表，其他查询和临时库初始化不参与断言。
        if statement.lstrip().lower().startswith("update approval_templates"):
            # 通过 updates.append 维护 record_update 的阶段集合，使后续成员处理基于最新状态
            updates.append(statement)

    # 调用 event.listen 完成 template_flow 此阶段的边界操作
    event.listen(engine.sync_engine, "before_cursor_execute", record_update)
    # 为 template_flow 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 template_flow 此阶段的边界操作
    app.include_router(router)
    # 调用 app.add_middleware 完成 template_flow 此阶段的边界操作
    app.add_middleware(LanguageMiddleware)
    # 调用 app.add_exception_handler 完成 template_flow 此阶段的边界操作
    app.add_exception_handler(Exception, global_exception_handler)
    # 调用 register_business_error_handler 完成 template_flow 此阶段的边界操作
    register_business_error_handler(app)

    async def database() -> AsyncIterator[AsyncSession]:
        """让成功请求由服务提交，异常请求在关闭会话时回滚。"""
        # 不复用前一请求的 ORM 缓存，后续读取只能观察已提交数据。
        async with sessions() as db:
            # 向调用方逐项交付 db
            yield db

    async def principal(db: AsyncSession = Depends(get_db)) -> User:
        """复用隔离样本企业主，使企业范围判断仍走真实角色方法。"""
        # 测试绕过登录入口，不修改种子的无效密码，也不授予系统管理员权限。
        actor = await db.get(User, 101)
        # 核对 actor 满足 principal 的预期契约
        assert actor is not None
        # 将 actor 交还调用方，作为 principal 的处理结果
        return actor

    # 为 template_flow 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 为 template_flow 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = principal
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留生产 500 响应，使基线缺陷体现为 HTTP 状态而非测试客户端直接抛异常。
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://f06.invalid"
        ) as client:
            # 为 template_flow 准备 created 场景数据
            created = await client.post(
                "/api/v1/approval/templates",
                json={
                    "name": "Original template",
                    "code": "f06-template",
                    "description": "Original description",
                    "biz_type": "quota_change",
                    "steps": [{"step_order": 1, "approver_type": "user", "approver_value": "101"}],
                },
            )
            # 核对 created.status_code 满足 template_flow 的预期契约
            assert created.status_code == 200, created.text
            # 向调用方逐项交付 TemplateFlow(sessions, client, created.json()['data']['id'], updates)
            yield TemplateFlow(sessions, client, created.json()["data"]["id"], updates)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 释放连接后外层夹具销毁随机库，整个过程不接触业务数据库。
        await engine.dispose()


async def read_template(flow: TemplateFlow) -> dict[str, Any]:
    """独立 HTTP GET 与独立 SQL 会话都必须返回实际持久化值。"""
    # 名称、状态和描述是本项字段，完整响应还用于验证步骤与作用域没有被连带修改。
    response = await flow.client.get(f"/api/v1/approval/templates/{flow.template_id}")
    # 核对 response.status_code 满足 read_template 的预期契约
    assert response.status_code == 200, response.text
    # 为 read_template 准备 data 场景数据
    data = response.json()["data"]
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as db:
        # 为 read_template 准备 row 场景数据
        row = await db.get(ApprovalTemplate, flow.template_id)
        # 核对 row 满足 read_template 的预期契约
        assert row is not None
        # 核对 row.name、row.is_active、row.description、data 满足 read_template 的预期契约
        assert (row.name, row.is_active, row.description) == (data["name"], data["is_active"], data["description"])
    # 将 data 交还调用方，作为 read_template 的处理结果
    return data


@pytest.mark.integration
@pytest.mark.parametrize("field", ["name", "is_active"])
async def test_explicit_null_is_422_before_any_template_write(template_flow: TemplateFlow, field: str) -> None:
    """两个非空字段均在写库前拒绝 NULL，原模板和时间戳保持完整。"""
    # 单独覆盖原缺陷：旧代码在这两种请求上都会触发 MySQL 非空约束并返回 500。
    flow = template_flow
    # 为 explicit_null_is_422_before_any_template_write 准备 before 场景数据
    before = await read_template(flow)
    # 保留 response 的实际执行结果，供 explicit_null_is_422_before_any_template_write 核对行为
    response = await flow.client.put(f"/api/v1/approval/templates/{flow.template_id}", json={field: None})
    # 核对 response.status_code 满足 explicit_null_is_422_before_any_template_write 的预期契约
    assert response.status_code == 422, response.text
    # 核对 field、response.json 满足 explicit_null_is_422_before_any_template_write 的预期契约
    assert response.json()["detail"][0]["loc"] == ["body", field]
    # 核对 flow.updates 满足 explicit_null_is_422_before_any_template_write 的预期契约
    assert flow.updates == []
    # 核对 before、read_template、flow 满足 explicit_null_is_422_before_any_template_write 的预期契约
    assert await read_template(flow) == before


@pytest.mark.integration
async def test_invalid_patch_never_leaves_partial_data_or_dirty_orm(template_flow: TemplateFlow) -> None:
    """空白、越界、错误类型和混合补丁都在赋值前失败，直接服务调用也如此。"""
    # 为 invalid_patch_never_leaves_partial_data_or_dirty_orm 准备 flow 场景数据
    flow = template_flow
    # 为 invalid_patch_never_leaves_partial_data_or_dirty_orm 准备 before 场景数据
    before = await read_template(flow)
    # 为 invalid_patch_never_leaves_partial_data_or_dirty_orm 准备 patches 场景数据
    patches = [
        {"name": ""},
        {"name": " \t\n\u3000 "},
        {"name": "x" * 129},
        {"name": []},
        {"name": False},
        {"name": {}},
        {"is_active": []},
        {"is_active": 2},
        {"description": "x" * 513},
        {"description": {}},
        {"description": None, "name": "Changed", "is_active": None},
    ]
    # 逐轮处理 patches，使 test_invalid_patch_never_leaves_partial_data_or_dirty_orm 按声明的范围推进
    for patch in patches:
        # 一个补丁含有非法字段时，其他合法变更也不能保存。
        response = await flow.client.put(f"/api/v1/approval/templates/{flow.template_id}", json=patch)
        # 核对 response.status_code 满足 invalid_patch_never_leaves_partial_data_or_dirty_orm 的预期契约
        assert response.status_code == 422, response.text
        # 核对 before、read_template、flow 满足 invalid_patch_never_leaves_partial_data_or_dirty_orm 的预期契约
        assert await read_template(flow) == before
    # 模拟绕过请求模型的内部调用，随后显式 commit 也不得刷出半份修改。
    async with flow.sessions() as db:
        # 为 invalid_patch_never_leaves_partial_data_or_dirty_orm 准备 row 场景数据
        row = await db.get(ApprovalTemplate, flow.template_id)
        # 核对 row 满足 invalid_patch_never_leaves_partial_data_or_dirty_orm 的预期契约
        assert row is not None
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_patch_never_leaves_partial_data_or_dirty_orm 通过
        with pytest.raises(BusinessError) as caught:
            # 等待 ApprovalService.update_template 完成 test_invalid_patch_never_leaves_partial_data_or_dirty_orm 此阶段的边界操作
            await ApprovalService.update_template(db, row, {"description": None, "name": "Changed", "is_active": None})
        # 核对 caught.value.code 满足 invalid_patch_never_leaves_partial_data_or_dirty_orm 的预期契约
        assert caught.value.code == 422
        # 核对 db.is_modified、row 满足 invalid_patch_never_leaves_partial_data_or_dirty_orm 的预期契约
        assert not db.is_modified(row)
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 核对 flow.updates 满足 invalid_patch_never_leaves_partial_data_or_dirty_orm 的预期契约
    assert flow.updates == []
    # 核对 before、read_template、flow 满足 invalid_patch_never_leaves_partial_data_or_dirty_orm 的预期契约
    assert await read_template(flow) == before


@pytest.mark.integration
async def test_partial_updates_and_real_frontend_toggles_persist(template_flow: TemplateFlow) -> None:
    """空补丁、描述清空、名称边界以及两类前端启停操作都保留原合同。"""
    # 为 partial_updates_and_real_frontend_toggles_persist 准备 flow 场景数据
    flow = template_flow
    # 为 partial_updates_and_real_frontend_toggles_persist 准备 path 场景数据
    path = f"/api/v1/approval/templates/{flow.template_id}"
    # 为 partial_updates_and_real_frontend_toggles_persist 准备 baseline 场景数据
    baseline = await read_template(flow)
    # 按此处筛选与映射规则准备 expected，限定后续处理的数据范围
    expected = {key: baseline[key] for key in ("name", "description", "is_active")}
    # 为 partial_updates_and_real_frontend_toggles_persist 准备 patches 场景数据
    patches = [
        {},
        {"description": None},
        {"is_active": False},
        {"name": " Updated template "},
        {"name": "x" * 128, "description": "x" * 512},
        {"description": "", "is_active": True},
    ]
    # 逐轮处理 patches，使 test_partial_updates_and_real_frontend_toggles_persist 按声明的范围推进
    for patch in patches:
        # 只把明确提交的字段加入预期；未提交字段必须保持上一步已保存值。
        response = await flow.client.put(path, json=patch)
        # 核对 response.status_code 满足 partial_updates_and_real_frontend_toggles_persist 的预期契约
        assert response.status_code == 200, response.text
        # 通过 expected.update 维护 test_partial_updates_and_real_frontend_toggles_persist 的阶段集合，使后续成员处理基于最新状态
        expected.update({key: value.strip() if key == "name" else value for key, value in patch.items()})
        # 为 partial_updates_and_real_frontend_toggles_persist 准备 saved 场景数据
        saved = await read_template(flow)
        # 核对 expected、key、saved 满足 partial_updates_and_real_frontend_toggles_persist 的预期契约
        assert {key: saved[key] for key in expected} == expected
        # 核对 saved、baseline 满足 partial_updates_and_real_frontend_toggles_persist 的预期契约
        assert saved["steps"] == baseline["steps"]
        # 核对 saved、baseline 满足 partial_updates_and_real_frontend_toggles_persist 的预期契约
        assert saved["scope_type"] == baseline["scope_type"]
        # 核对 saved、baseline 满足 partial_updates_and_real_frontend_toggles_persist 的预期契约
        assert saved["enterprise_id"] == baseline["enterprise_id"]
    # 前端真实处理器输出的 JSON 经正式启停路由执行，防止把 false 误判为缺省。
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    # 保留 output 的实际执行结果，供 partial_updates_and_real_frontend_toggles_persist 核对行为
    output = subprocess.run(
        ["node", "scripts/check-approval-template-update.mjs", "--wire-json"],
        cwd=frontend,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=60,
    )
    # 逐轮处理 json.loads、output.stdout，使 test_partial_updates_and_real_frontend_toggles_persist 按声明的范围推进
    for request in json.loads(output.stdout)["requests"]:
        # 为 partial_updates_and_real_frontend_toggles_persist 准备 route 场景数据
        route = request["path"].replace("/templates/7/", f"/templates/{flow.template_id}/")
        # 保留 response 的实际执行结果，供 partial_updates_and_real_frontend_toggles_persist 核对行为
        response = await flow.client.put("/api/v1" + route, json=request["body"])
        # 核对 response.status_code 满足 partial_updates_and_real_frontend_toggles_persist 的预期契约
        assert response.status_code == 200, response.text
        # 为 partial_updates_and_real_frontend_toggles_persist 准备 saved 场景数据
        saved = await read_template(flow)
        # 核对 saved、request 满足 partial_updates_and_real_frontend_toggles_persist 的预期契约
        assert saved["is_active"] is request["body"]["is_active"]
        # 核对 saved、expected、baseline 满足 partial_updates_and_real_frontend_toggles_persist 的预期契约
        assert (saved["name"], saved["description"], saved["steps"]) == (
            expected["name"],
            expected["description"],
            baseline["steps"],
        )
