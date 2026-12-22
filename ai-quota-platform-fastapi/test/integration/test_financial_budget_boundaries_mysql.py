"""F12：独立临时 MySQL 中验证实际预算 HTTP、前端载荷、归属与事务回滚。"""

# 使用正式 DDL/种子、真实路由和每请求独立会话，仅替换数据库位置和登录身份。
from collections.abc import AsyncIterator

# 装配 dataclass 依赖，使 test_financial_budget_boundaries_mysql 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 datetime 依赖，使 test_financial_budget_boundaries_mysql 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 test_financial_budget_boundaries_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_financial_budget_boundaries_mysql 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_financial_budget_boundaries_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_financial_budget_boundaries_mysql 使用标准接口完成其职责
import subprocess

# 装配 Any 依赖，使 test_financial_budget_boundaries_mysql 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_financial_budget_boundaries_mysql 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_financial_budget_boundaries_mysql 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import DBAPIError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.costing.api，避免在本模块复制其规则
from app.domains.costing.api import router

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import FinancialBudgetPeriod

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Department, Project

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import local_schema as local_schema

# 复用真实实现 test.unit.test_financial_budget_boundaries，避免在本模块复制其规则
from test.unit.test_financial_budget_boundaries import BASE, INVALID


# 此标记让常规单元测试不意外访问 MySQL；调用方另启动有所有权证明的一次性实例。
pytestmark = pytest.mark.integration


@dataclass
class BudgetFlow:
    """持有隔离会话、真实 HTTP 客户端、可切换身份与仅统计 INSERT 的记录。"""

    # INSERT 记录不包含参数，用于区分前置拒绝和数据库回滚。
    sessions: async_sessionmaker[AsyncSession]
    # 固定 client 的字段类型边界，供构造与后续校验保持一致
    client: AsyncClient
    # 固定 principal 的字段类型边界，供构造与后续校验保持一致
    principal: dict[str, int]
    # 固定 admin_id 的字段类型边界，供构造与后续校验保持一致
    admin_id: int
    # 固定 foreign_department 的字段类型边界，供构造与后续校验保持一致
    foreign_department: int
    # 固定 foreign_project 的字段类型边界，供构造与后续校验保持一致
    foreign_project: int
    # 固定 inserts 的字段类型边界，供构造与后续校验保持一致
    inserts: list[str]


@pytest_asyncio.fixture
async def budget_flow(local_schema: str) -> AsyncIterator[BudgetFlow]:
    """建立独立预算验收环境，跨企业主体只在随机测试库中创建。"""
    # 为 budget_flow 准备 engine 场景数据
    engine = _engine(local_schema)
    # 为 budget_flow 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 budget_flow 准备 principal 场景数据
    principal = {"id": 101}
    # 为 budget_flow 准备 inserts 场景数据
    inserts: list[str] = []
    # 为 budget_flow 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 budget_flow 此阶段的边界操作
    app.include_router(router)
    # 调用 app.add_middleware 完成 budget_flow 此阶段的边界操作
    app.add_middleware(LanguageMiddleware)

    async def database() -> AsyncIterator[AsyncSession]:
        """每个请求独立会话，失败由生产服务回滚，结束后再次释放事务。"""
        # GET/POST 不共享 ORM 缓存，后续复读必须得到数据库真实状态。
        async with sessions() as db:
            # 向调用方逐项交付 db
            yield db

    async def actor(db: AsyncSession = Depends(get_db)) -> User:
        """只覆盖登录主体来源，正式角色与企业鉴权仍执行。"""
        # 为 actor 准备 user 场景数据
        user = await db.get(User, principal["id"])
        # 核对 user 满足 actor 的预期契约
        assert user is not None
        # 将 user 交还调用方，作为 actor 的处理结果
        return user

    def record_insert(_conn: Any, _cursor: Any, statement: str, _params: Any, _context: Any, _many: Any) -> None:
        """记录预算写语句是否抵达真实驱动。"""
        # 只统计预算 INSERT，不保存参数或测试以外的表内容。
        if statement.lstrip().lower().startswith("insert into financial_budget_periods"):
            # 通过 inserts.append 维护 record_insert 的阶段集合，使后续成员处理基于最新状态
            inserts.append(statement)

    # 为 budget_flow 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 为 budget_flow 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = actor
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 独立企业/部门/项目用于证明存在但不属于当前租户的 ID 无法使用。
        async with sessions.begin() as db:
            # 为 budget_flow 准备 other 场景数据
            other = Enterprise(code="f12-other", name="F12 other enterprise")
            # 为 budget_flow 准备 admin 场景数据
            admin = User(username="f12-admin", password_hash="qa-unused-password", role="admin")
            # 调用 db.add_all 完成 budget_flow 此阶段的边界操作
            db.add_all([other, admin])
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 budget_flow 准备 manager 场景数据
            manager = User(
                username="f12-manager",
                password_hash="qa-unused-password",
                role="project_manager",
                enterprise_id=other.id,
            )
            # 为 budget_flow 准备 department 场景数据
            department = Department(enterprise_id=other.id, code="f12-dept", name="F12 other department")
            # 调用 db.add_all 完成 budget_flow 此阶段的边界操作
            db.add_all([manager, department])
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 budget_flow 准备 project 场景数据
            project = Project(
                enterprise_id=other.id, code="f12-project", name="F12 other project", project_manager_id=manager.id
            )
            # 通过 db.add 维护 budget_flow 的阶段集合，使后续成员处理基于最新状态
            db.add(project)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
        # 调用 event.listen 完成 budget_flow 此阶段的边界操作
        event.listen(engine.sync_engine, "before_cursor_execute", record_insert)
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://f12.invalid") as client:
            # 向调用方逐项交付 BudgetFlow(sessions, client, principal, admin.id, department.id, project.id, inse…
            yield BudgetFlow(sessions, client, principal, admin.id, department.id, project.id, inserts)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 关闭连接池后，外层正式夹具只删除它自己创建的随机库。
        await engine.dispose()


async def budget_count(flow: BudgetFlow) -> int:
    """通过新 SQL 会话确认实际落库行数。"""
    # 不依赖 POST 成功消息或已有 ORM 对象来判断是否保存。
    async with flow.sessions() as db:
        # 将 int、db.scalar、select(…).select_from、FinancialBudgetPe… 交还调用方，作为 budget_count 的处理结果
        return int(await db.scalar(select(func.count()).select_from(FinancialBudgetPeriod)) or 0)


@pytest.mark.parametrize("role", ["enterprise_owner", "admin"])
async def test_frontend_budget_payloads_roundtrip_through_real_mysql(budget_flow: BudgetFlow, role: str) -> None:
    """企业主回放实际预算载荷；admin 可读但不能写入任何预算范围。"""
    # 为 frontend_budget_payloads_roundtrip_through_real_mysql 准备 flow 场景数据
    flow = budget_flow
    # 为 frontend_budget_payloads_roundtrip_through_real_mysql 准备 flow.principal['id'] 场景数据
    flow.principal["id"] = 101 if role == "enterprise_owner" else flow.admin_id
    # Node 仅生成真实组件的 HTTP JSON，不访问数据库或任何网络端点。
    run = subprocess.run(
        ["node", "scripts/check-financial-budget-boundaries.mjs", "--wire-json"],
        cwd=Path(__file__).resolve().parents[2] / "frontend",
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=True,
    )
    # 为 frontend_budget_payloads_roundtrip_through_real_mysql 准备 bodies 场景数据
    bodies = json.loads(run.stdout)["requests"]
    # 为 frontend_budget_payloads_roundtrip_through_real_mysql 准备 before 场景数据
    before = await budget_count(flow)
    # 依据 role 区分处理路径，保证 test_frontend_budget_payloads_roundtrip_through_real_mysql 只执行适用分支
    if role == "admin":
        # 逐轮处理 bodies，使 test_frontend_budget_payloads_roundtrip_through_real_mysql 按声明的范围推进
        for body in bodies:
            # 为 frontend_budget_payloads_roundtrip_through_real_mysql 准备 denied 场景数据
            denied = await flow.client.post("/api/v1/financial-budget-periods", json=body)
            # 核对 denied.status_code 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
            assert denied.status_code == 403, denied.text
            # 核对 denied.json 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
            assert denied.json()["data"]["error_code"] == "costing_write_forbidden"
        # 为 frontend_budget_payloads_roundtrip_through_real_mysql 准备 listed 场景数据
        listed = await flow.client.get(
            "/api/v1/financial-budget-periods", params={"enterprise_id": 1, "per_page": 100}
        )
        # 核对 listed.status_code 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
        assert listed.status_code == 200, listed.text
        # 核对 flow.inserts 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
        assert flow.inserts == []
        # 核对 before、budget_count、flow 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
        assert await budget_count(flow) == before
        # 在 test_frontend_budget_payloads_roundtrip_through_real_mysql 此路径结束处理，避免落入后续不适用的操作
        return
    # 为 frontend_budget_payloads_roundtrip_through_real_mysql 准备 saved_ids 场景数据
    saved_ids = []
    # 逐轮处理 bodies，使 test_frontend_budget_payloads_roundtrip_through_real_mysql 按声明的范围推进
    for body in bodies:
        # 保留 response 的实际执行结果，供 frontend_budget_payloads_roundtrip_through_real_mysql 核对行为
        response = await flow.client.post("/api/v1/financial-budget-periods", json=body)
        # 核对 response.status_code 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
        assert response.status_code == 201, response.text
        # 为 frontend_budget_payloads_roundtrip_through_real_mysql 准备 saved 场景数据
        saved = response.json()["data"]
        # 通过 saved_ids.append 维护 test_frontend_budget_payloads_roundtrip_through_real_mysql 的阶段集合，使后续成员处理基于最新状态
        saved_ids.append(saved["id"])
        # 每次新会话读取实际 DECIMAL 和 UTC 时间，捕获数据库隐式舍入或范围错配。
        async with flow.sessions() as db:
            # 为 frontend_budget_payloads_roundtrip_through_real_mysql 准备 row 场景数据
            row = await db.get(FinancialBudgetPeriod, saved["id"])
            # 核对 row 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
            assert row is not None
            # 核对 row.warning_ratio、row.planned_amount、Decimal、body 满足 frontend_budget_payloads_roundtrip_through_real_m…
            assert row.warning_ratio == Decimal(body["warning_ratio"]) and row.planned_amount == Decimal(0)
            # 核对 row.department_id、row.project_id、body 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
            assert row.department_id == body["department_id"] and row.project_id == body["project_id"]
            # 核对 row.period_start、datetime.fromisoformat(…).replace、datetime.from… 满足 frontend_budget_payloads_roundtri…
            assert row.period_start == datetime.fromisoformat(body["period_start"]).replace(tzinfo=None)
            # 核对 row.period_end、datetime.fromisoformat(…).replace、datetime.fromis… 满足 frontend_budget_payloads_roundtri…
            assert row.period_end == datetime.fromisoformat(body["period_end"]).replace(tzinfo=None)
            # 核对 row.enterprise_id、row.status、row.base_currency 满足 frontend_budget_payloads_roundtrip_through_real_mysq…
            assert row.enterprise_id == 1 and row.status == "draft" and row.base_currency == "CNY"
            # 核对 row.created_at、row.updated_at 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
            assert row.created_at is not None and row.updated_at is not None
    # 真实 GET 独立复读验证页面能再次取回保存结果，范围与状态不发生漂移。
    listed = await flow.client.get("/api/v1/financial-budget-periods", params={"enterprise_id": 1, "per_page": 100})
    # 核对 listed.status_code 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
    assert listed.status_code == 200, listed.text
    # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
    rows = {row["id"]: row for row in listed.json()["data"]["items"]}
    # 核对 set、saved_ids、rows.keys 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
    assert set(saved_ids) <= rows.keys()
    # 核对 all、identity、saved_ids、rows 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
    assert all(rows[identity]["status"] == "draft" for identity in saved_ids)
    # 核对 before、budget_count、flow、len、bodies 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
    assert await budget_count(flow) == before + len(bodies)
    # 同范围同期间再次创建必须保留唯一约束，并返回安全的稳定冲突。
    repeated = await flow.client.post("/api/v1/financial-budget-periods", json=bodies[0])
    # 核对 repeated.status_code、repeated.text 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
    assert repeated.status_code == 409 and "INSERT" not in repeated.text
    # 核对 repeated.json 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
    assert repeated.json()["data"]["error_code"] == "financial_budget_write_conflict"
    # 核对 before、budget_count、flow、len、bodies 满足 frontend_budget_payloads_roundtrip_through_real_mysql 的预期契约
    assert await budget_count(flow) == before + len(bodies)


@pytest.mark.parametrize("language", ["zh-CN", "en"])
async def test_invalid_or_foreign_budget_never_reaches_insert(budget_flow: BudgetFlow, language: str) -> None:
    """非法组合在写入前被拒绝，跨租户和不存在主体也不产生预算 INSERT。"""
    # 为 invalid_or_foreign_budget_never_reaches_insert 准备 flow 场景数据
    flow = budget_flow
    # 为 invalid_or_foreign_budget_never_reaches_insert 准备 before 场景数据
    before = await budget_count(flow)
    # 逐轮处理 INVALID，使 test_invalid_or_foreign_budget_never_reaches_insert 按声明的范围推进
    for patch in INVALID:
        # 保留 response 的实际执行结果，供 invalid_or_foreign_budget_never_reaches_insert 核对行为
        response = await flow.client.post(
            "/api/v1/financial-budget-periods", json={**BASE, **patch}, headers={"Accept-Language": language}
        )
        # 核对 response.status_code 满足 invalid_or_foreign_budget_never_reaches_insert 的预期契约
        assert response.status_code == 422, response.text
    # 逐轮处理 flow.foreign_department、flow.foreign_project，使 test_invalid_or_foreign_budget_never_reaches_insert 按声明的范围推进
    for scope, field, foreign in [
        ("department", "department_id", flow.foreign_department),
        ("project", "project_id", flow.foreign_project),
    ]:
        # 逐轮处理 foreign，使 test_invalid_or_foreign_budget_never_reaches_insert 按声明的范围推进
        for identity in (foreign, 2147483647):
            # 保留 response 的实际执行结果，供 invalid_or_foreign_budget_never_reaches_insert 核对行为
            response = await flow.client.post(
                "/api/v1/financial-budget-periods",
                json={**BASE, "scope_type": scope, field: identity},
                headers={"Accept-Language": language},
            )
            # 核对 response.status_code 满足 invalid_or_foreign_budget_never_reaches_insert 的预期契约
            assert response.status_code == 404, response.text
            # 核对 response.json 满足 invalid_or_foreign_budget_never_reaches_insert 的预期契约
            assert response.json()["data"]["error_code"] == "financial_budget_subject_not_found"
            # 核对 get_message、response.json、language 满足 invalid_or_foreign_budget_never_reaches_insert 的预期契约
            assert response.json()["message"] == get_message("FINANCIAL_BUDGET_SUBJECT_NOT_FOUND", lang=language)
    # 核对 flow.inserts 满足 invalid_or_foreign_budget_never_reaches_insert 的预期契约
    assert flow.inserts == []
    # 核对 before、budget_count、flow 满足 invalid_or_foreign_budget_never_reaches_insert 的预期契约
    assert await budget_count(flow) == before


@pytest.mark.parametrize("failure", ["foreign_key", "check"])
async def test_real_constraint_failure_rolls_back_and_hides_sql(budget_flow: BudgetFlow, failure: str) -> None:
    """预检通过后故障注入触发真实复合外键，验证事务回滚和安全错误响应。"""
    # 为 real_constraint_failure_rolls_back_and_hides_sql 准备 flow 场景数据
    flow = budget_flow
    # 为 real_constraint_failure_rolls_back_and_hides_sql 准备 before 场景数据
    before = await budget_count(flow)
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as db:
        # 为 real_constraint_failure_rolls_back_and_hides_sql 准备 enterprise 场景数据
        enterprise = await db.get(Enterprise, 1)
        # 核对 enterprise 满足 real_constraint_failure_rolls_back_and_hides_sql 的预期契约
        assert enterprise is not None
        # 为 real_constraint_failure_rolls_back_and_hides_sql 准备 original 场景数据
        original = enterprise.name

    def break_association(session: Any, _context: Any, _instances: Any) -> None:
        """在最终 flush 前改变已验证关联，模拟预检与写入之间失效。"""
        # 逐轮处理 session.new，使 break_association 按声明的范围推进
        for row in session.new:
            # 依据 isinstance、row、FinancialBudgetPeriod 区分处理路径，保证 break_association 只执行适用分支
            if isinstance(row, FinancialBudgetPeriod):
                # 让真实 MySQL 拒绝跨企业关联；同事务企业更新也必须随之回滚。
                if failure == "foreign_key":
                    # 为 break_association 准备 row.department_id 场景数据
                    row.department_id = flow.foreign_department
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 为 row.warning_ratio 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
                    row.warning_ratio = Decimal(0)
                # 为 break_association 准备 session.get(Enterprise, 1).name 场景数据
                session.get(Enterprise, 1).name = "f12-rollback-marker"

    # 调用 event.listen 完成 test_real_constraint_failure_rolls_back_and_hides_sql 此阶段的边界操作
    event.listen(AsyncSession.sync_session_class, "before_flush", break_association)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留 response 的实际执行结果，供 real_constraint_failure_rolls_back_and_hides_sql 核对行为
        response = await flow.client.post(
            "/api/v1/financial-budget-periods",
            json={**BASE, "scope_type": "department", "department_id": 10},
            headers={"Accept-Language": "en"},
        )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 通过 event.remove 维护 test_real_constraint_failure_rolls_back_and_hides_sql 的阶段集合，使后续成员处理基于最新状态
        event.remove(AsyncSession.sync_session_class, "before_flush", break_association)
    # 核对 response.status_code 满足 real_constraint_failure_rolls_back_and_hides_sql 的预期契约
    assert response.status_code == 409, response.text
    # 核对 response.json 满足 real_constraint_failure_rolls_back_and_hides_sql 的预期契约
    assert response.json()["data"]["error_code"] == "financial_budget_write_conflict"
    # 核对 get_message、response.json 满足 real_constraint_failure_rolls_back_and_hides_sql 的预期契约
    assert response.json()["message"] == get_message("FINANCIAL_BUDGET_WRITE_CONFLICT", lang="en")
    # 核对 all、marker、response.text 满足 real_constraint_failure_rolls_back_and_hides_sql 的预期契约
    assert all(marker not in response.text for marker in ("INSERT", "parameters", "foreign key", "f12-rollback-marker"))
    # 核对 before、len、flow.inserts、budget_count 满足 real_constraint_failure_rolls_back_and_hides_sql 的预期契约
    assert len(flow.inserts) == 1 and await budget_count(flow) == before
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as db:
        # 为 real_constraint_failure_rolls_back_and_hides_sql 准备 enterprise 场景数据
        enterprise = await db.get(Enterprise, 1)
        # 核对 enterprise、enterprise.name、original 满足 real_constraint_failure_rolls_back_and_hides_sql 的预期契约
        assert enterprise is not None and enterprise.name == original


async def test_database_checks_remain_effective_when_application_is_bypassed(budget_flow: BudgetFlow) -> None:
    """直接 ORM 插入继续受正式数据库 CHECK 保护，而非只依赖新应用校验。"""
    # 为 database_checks_remain_effective_when_application_is_bypassed 准备 flow 场景数据
    flow = budget_flow
    # 为 database_checks_remain_effective_when_application_is_bypassed 准备 before 场景数据
    before = await budget_count(flow)
    # 为 database_checks_remain_effective_when_application_is_bypassed 准备 patches 场景数据
    patches: list[dict[str, Any]] = [
        {"warning_ratio": Decimal(0)},
        {"warning_ratio": Decimal(2)},
        {"period_end": datetime(2026, 10, 1)},
        {"scope_type": "department"},
    ]
    # 逐轮处理 patches，使 test_database_checks_remain_effective_when_application_is_bypassed 按声明的范围推进
    for patch in patches:
        # 完整有效基线仅破坏一个约束，异常后用新会话确认未留下行。
        values = {
            "enterprise_id": 1,
            "scope_type": "enterprise",
            "scope_key": "enterprise",
            "period_start": datetime(2026, 10, 1),
            "period_end": datetime(2026, 10, 2),
            "base_currency": "CNY",
            "planned_amount": Decimal(10),
            "warning_ratio": Decimal("0.8"),
            "status": "draft",
            "created_by_user_id": 101,
            **patch,
        }
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 database_checks_remain_effective_when_application_is_bypassed 通过
        with pytest.raises(DBAPIError) as caught:
            # 将数据库操作限定在 flow.sessions.begin() 的生命周期内，由上下文完成退出处理
            async with flow.sessions.begin() as db:
                # 通过 db.add 维护 test_database_checks_remain_effective_when_application_is_bypassed 的阶段集合，使后续成员处理基于最新状态
                db.add(FinancialBudgetPeriod(**values))
        # 核对 caught.value.orig、caught.value.orig.args 满足 database_checks_remain_effective_when_application_is_bypassed …
        assert caught.value.orig is not None and caught.value.orig.args[0] == 3819
    # 核对 before、budget_count、flow 满足 database_checks_remain_effective_when_application_is_bypassed 的预期契约
    assert await budget_count(flow) == before
