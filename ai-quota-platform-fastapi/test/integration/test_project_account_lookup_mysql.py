"""F08：在真实分页、权限条件和 MySQL 下回放前端项目账户查询。"""

# 只使用随机验收库和进程内 HTTP；新建主体没有有效登录凭据。
from collections.abc import AsyncIterator

# 装配 dataclass 依赖，使 test_project_account_lookup_mysql 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 Decimal 依赖，使 test_project_account_lookup_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_project_account_lookup_mysql 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_project_account_lookup_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_project_account_lookup_mysql 使用标准接口完成其职责
import subprocess

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_project_account_lookup_mysql 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_project_account_lookup_mysql 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.governance.api，避免在本模块复制其规则
from app.domains.governance.api import router

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Project, QuotaAccount, QuotaBalanceProjection

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import local_schema as local_schema

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone


@dataclass
class ProjectLookupFlow:
    """持有真实客户端、可切换身份和隔离项目账户标识。"""

    # 身份切换只影响依赖覆盖，实际企业/角色权限仍交给生产查询条件。
    client: AsyncClient
    # 固定 principal 的字段类型边界，供构造与后续校验保持一致
    principal: dict[str, int]
    # 固定 subjects 的字段类型边界，供构造与后续校验保持一致
    subjects: dict[str, int]
    # 固定 rows 的字段类型边界，供构造与后续校验保持一致
    rows: list[dict[str, int]]


async def seed_projects(sessions: async_sessionmaker[AsyncSession]) -> tuple[list[dict[str, int]], dict[str, int]]:
    """样本原有一个项目账户，再增加100个，使目标账户恰在第101条。"""
    # 明确复制测试夹具的合法企业、经理和父账户关系，不调用外部服务。
    async with sessions() as db, db.begin():
        # 为 seed_projects 准备 template_project 场景数据
        template_project = await db.get(Project, 20)
        # 为 seed_projects 准备 template_account 场景数据
        template_account = await db.get(QuotaAccount, 4003)
        # 核对 template_project、template_account 满足 seed_projects 的预期契约
        assert template_project is not None and template_account is not None
        # 按此处筛选与映射规则准备 projects，限定后续处理的数据范围
        projects = [clone(template_project, code=f"f08-{index}", name=f"F08 project {index}") for index in range(101)]
        # 调用 db.add_all 完成 seed_projects 此阶段的边界操作
        db.add_all(projects)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 最后一个项目故意没有账户，用于区分真实缺失和分页遗漏。
        accounts = [
            clone(template_account, code=project.code, project_id=project.id, subject_key=f"project:{project.id}")
            for project in projects[:-1]
        ]
        # 调用 db.add_all 完成 seed_projects 此阶段的边界操作
        db.add_all(accounts)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 逐轮处理 accounts，使 seed_projects 按声明的范围推进
        for account in accounts[-2:]:
            # 只构造查询所需的合规余额快照，本测试不执行资金交易。
            db.add(
                QuotaBalanceProjection(
                    enterprise_id=1,
                    quota_account_id=account.id,
                    credited_quota_eq=Decimal("12.5"),
                    available_quota_eq=Decimal("12.5"),
                )
            )
        # 新增无项目经理、平台管理员及外企业用户，验证筛选没有扩大可见范围。
        other_enterprise = Enterprise(code="f08-other", name="F08 other enterprise")
        # 通过 db.add 维护 seed_projects 的阶段集合，使后续成员处理基于最新状态
        db.add(other_enterprise)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 seed_projects 准备 actors 场景数据
        actors = {
            "admin": User(username="f08-admin", password_hash="qa-synthetic-unused", role="admin"),
            "unrelated_manager": User(
                username="f08-other-manager",
                password_hash="qa-synthetic-unused",
                role="project_manager",
                enterprise_id=1,
            ),
            "other_owner": User(
                username="f08-other-owner",
                password_hash="qa-synthetic-unused",
                role="enterprise_owner",
                enterprise_id=other_enterprise.id,
            ),
        }
        # 调用 db.add_all 完成 seed_projects 此阶段的边界操作
        db.add_all(actors.values())
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
        rows = [{"project_id": account.project_id, "account_id": account.id} for account in accounts[-2:]]
        # 按此处筛选与映射规则准备 subjects，限定后续处理的数据范围
        subjects = {name: actor.id for name, actor in actors.items()}
        # 将 rows、subjects、projects[索引].id、other_enterprise.id、pro… 交还调用方，作为 seed_projects 的处理结果
        return rows, {**subjects, "empty_project": projects[-1].id, "other_enterprise": other_enterprise.id}


@pytest_asyncio.fixture
async def project_flow(local_schema: str) -> AsyncIterator[ProjectLookupFlow]:
    """使用独立数据库会话处理每次请求，避免缓存伪造账户和余额读取成功。"""
    # local_schema 安装正式 SQL 与惰性样本；所有连接都明确指向它。
    engine = _engine(local_schema)
    # 为 project_flow 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 project_flow 准备 principal 场景数据
    principal = {"user_id": 101}
    # 为 project_flow 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 project_flow 此阶段的边界操作
    app.include_router(router)

    async def database() -> AsyncIterator[AsyncSession]:
        """每个请求独立释放会话，读请求不提交意外修改。"""
        # 数据库依赖由本用例拥有，禁止回落到应用配置中的业务库。
        async with sessions() as db:
            # 向调用方逐项交付 db
            yield db

    async def actor(db: AsyncSession = Depends(get_db)) -> User:
        """读取指定测试用户，复用生产权限查询所需的真实角色字段。"""
        # 切换的是完整用户行，而不是直接替换可见性判断结果。
        user = await db.get(User, principal["user_id"])
        # 核对 user 满足 actor 的预期契约
        assert user is not None
        # 将 user 交还调用方，作为 actor 的处理结果
        return user

    # 为 project_flow 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 为 project_flow 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = actor
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 project_flow 准备 (rows, subjects) 场景数据
        rows, subjects = await seed_projects(sessions)
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://f08.invalid") as client:
            # 向调用方逐项交付 ProjectLookupFlow(client, principal, subjects, rows)
            yield ProjectLookupFlow(client, principal, subjects, rows)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 释放连接池后，外层夹具才能完整移除随机数据库。
        await engine.dispose()


def frontend_query(project_id: int) -> dict[str, int | str]:
    """实际执行前端查找函数及治理 API 适配器，取其真实查询参数。"""
    # 请求来自生产源码，测试不会手工拼接一个恰好正确的 project_id 筛选。
    result = subprocess.run(
        ["node", "scripts/check-project-account-lookup.mjs", "--wire-json", f"--project-id={project_id}"],
        cwd=Path(__file__).parents[2] / "frontend",
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    # 为 frontend_query 准备 request 场景数据
    request = json.loads(result.stdout)["request"]
    # 核对 request 满足 frontend_query 的预期契约
    assert request["path"] == "/quota-accounts" and request["method"] == "GET"
    # Node 回归已校验参数形状，这里再次确认真实项目 ID 未在序列化中丢失。
    params: dict[str, int | str] = request["params"]
    # 核对 project_id、params 满足 frontend_query 的预期契约
    assert params["project_id"] == project_id
    # 将 params 交还调用方，作为 frontend_query 的处理结果
    return params


@pytest.mark.integration
async def test_first_and_second_page_accounts_are_found_by_the_actual_frontend(project_flow: ProjectLookupFlow) -> None:
    """真实第一页漏掉第101条时，前端定向查询仍返回账户并能读取余额。"""
    # 先证明数据确实跨越100条边界，且旧式未筛选请求遗漏目标。
    flow = project_flow
    # 为 first_and_second_page_accounts_are_found_by_the_actual_frontend 准备 first 场景数据
    first = await flow.client.get("/api/v1/quota-accounts", params={"scope_type": "project", "per_page": 100})
    # 核对 first.status_code 满足 first_and_second_page_accounts_are_found_by_the_actual_frontend 的预期契约
    assert first.status_code == 200, first.text
    # 为 first_and_second_page_accounts_are_found_by_the_actual_frontend 准备 page 场景数据
    page = first.json()["data"]
    # 核对 page、len 满足 first_and_second_page_accounts_are_found_by_the_actual_frontend 的预期契约
    assert page["total"] == 101 and len(page["items"]) == 100
    # 核对 flow.rows、page 满足 first_and_second_page_accounts_are_found_by_the_actual_frontend 的预期契约
    assert page["items"][-1]["id"] == flow.rows[0]["account_id"]
    # 核对 all、row、page、flow.rows 满足 first_and_second_page_accounts_are_found_by_the_actual_frontend 的预期契约
    assert all(row["id"] != flow.rows[1]["account_id"] for row in page["items"])
    # 企业主、项目所属经理和平台管理员都使用同一份前端查询，权限仍由服务端验证。
    queries = [frontend_query(row["project_id"]) for row in flow.rows]
    # 逐轮处理 flow.subjects，使 test_first_and_second_page_accounts_are_found_by_the_actual_frontend 按声明的范围推进
    for actor_id in [101, 100, flow.subjects["admin"]]:
        # 为 first_and_second_page_accounts_are_found_by_the_actual_frontend 准备 flow.principal['user_id'] 场景数据
        flow.principal["user_id"] = actor_id
        # 逐轮处理 zip、flow.rows、queries，使 test_first_and_second_page_accounts_are_found_by_the_actual_frontend 按声明的范围推进
        for row, query in zip(flow.rows, queries, strict=True):
            # 保留 response 的实际执行结果，供 first_and_second_page_accounts_are_found_by_the_actual_frontend 核对行为
            response = await flow.client.get("/api/v1/quota-accounts", params=query)
            # 核对 response.status_code 满足 first_and_second_page_accounts_are_found_by_the_actual_frontend 的预期契约
            assert response.status_code == 200, response.text
            # 保留 result 的实际执行结果，供 first_and_second_page_accounts_are_found_by_the_actual_frontend 核对行为
            result = response.json()["data"]
            # 核对 result、row 满足 first_and_second_page_accounts_are_found_by_the_actual_frontend 的预期契约
            assert result["total"] == 1 and result["items"][0]["id"] == row["account_id"]
            # 核对 row、result 满足 first_and_second_page_accounts_are_found_by_the_actual_frontend 的预期契约
            assert result["items"][0]["project_id"] == row["project_id"]
            # 为 first_and_second_page_accounts_are_found_by_the_actual_frontend 准备 balance 场景数据
            balance = await flow.client.get(
                f"/api/v1/quota-accounts/{row['account_id']}/balance", params={"enterprise_id": 1}
            )
            # 核对 balance.status_code 满足 first_and_second_page_accounts_are_found_by_the_actual_frontend 的预期契约
            assert balance.status_code == 200, balance.text
            # 核对 Decimal、balance.json 满足 first_and_second_page_accounts_are_found_by_the_actual_frontend 的预期契约
            assert Decimal(balance.json()["data"]["balance"]["available_quota_eq"]) == Decimal("12.5")


@pytest.mark.integration
async def test_project_filter_preserves_permissions_and_real_absence(project_flow: ProjectLookupFlow) -> None:
    """定向查询仍拒绝跨角色/企业读取，并保持真实无账户项目的空结果。"""
    # 即使持有合法项目 ID，其他经理、部门管理员及员工也不能读取项目总账户。
    flow = project_flow
    # 为 project_filter_preserves_permissions_and_real_absence 准备 query 场景数据
    query = frontend_query(flow.rows[-1]["project_id"])
    # 逐轮处理 flow.subjects，使 test_project_filter_preserves_permissions_and_real_absence 按声明的范围推进
    for actor_id in [flow.subjects["unrelated_manager"], 102, 103]:
        # 为 project_filter_preserves_permissions_and_real_absence 准备 flow.principal['user_id'] 场景数据
        flow.principal["user_id"] = actor_id
        # 保留 response 的实际执行结果，供 project_filter_preserves_permissions_and_real_absence 核对行为
        response = await flow.client.get("/api/v1/quota-accounts", params=query)
        # 核对 response.status_code 满足 project_filter_preserves_permissions_and_real_absence 的预期契约
        assert response.status_code == 200, response.text
        # 核对 response.json 满足 project_filter_preserves_permissions_and_real_absence 的预期契约
        assert response.json()["data"]["items"] == [] and response.json()["data"]["total"] == 0
        # 为 project_filter_preserves_permissions_and_real_absence 准备 balance 场景数据
        balance = await flow.client.get(f"/api/v1/quota-accounts/{flow.rows[-1]['account_id']}/balance")
        # 核对 balance.status_code 满足 project_filter_preserves_permissions_and_real_absence 的预期契约
        assert balance.status_code == 404
    # 跨企业指定范围被拒绝，管理员在另一企业查询同一项目也不会得到目标账户。
    flow.principal["user_id"] = flow.subjects["other_owner"]
    # 核对 Await.status_code、flow.client.get、query 满足 project_filter_preserves_permissions_and_real_absence 的预期契约
    assert (await flow.client.get("/api/v1/quota-accounts", params=query)).status_code == 403
    # 为 project_filter_preserves_permissions_and_real_absence 准备 flow.principal['user_id'] 场景数据
    flow.principal["user_id"] = flow.subjects["admin"]
    # 为 project_filter_preserves_permissions_and_real_absence 准备 other 场景数据
    other = await flow.client.get(
        "/api/v1/quota-accounts", params={**query, "enterprise_id": flow.subjects["other_enterprise"]}
    )
    # 核对 other.status_code、other.json 满足 project_filter_preserves_permissions_and_real_absence 的预期契约
    assert other.status_code == 200 and other.json()["data"]["total"] == 0
    # 真实无账户和项目本身不存在都应返回空页，不能退回其他项目账户。
    flow.principal["user_id"] = 101
    # 逐轮处理 flow.subjects，使 test_project_filter_preserves_permissions_and_real_absence 按声明的范围推进
    for project_id in [flow.subjects["empty_project"], flow.subjects["empty_project"] + 1]:
        # 为 project_filter_preserves_permissions_and_real_absence 准备 missing 场景数据
        missing = await flow.client.get("/api/v1/quota-accounts", params=frontend_query(project_id))
        # 核对 missing.status_code 满足 project_filter_preserves_permissions_and_real_absence 的预期契约
        assert missing.status_code == 200, missing.text
        # 核对 missing.json 满足 project_filter_preserves_permissions_and_real_absence 的预期契约
        assert missing.json()["data"]["items"] == [] and missing.json()["data"]["total"] == 0
