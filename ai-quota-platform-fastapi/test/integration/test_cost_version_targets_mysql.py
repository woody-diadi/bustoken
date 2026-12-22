"""F07：回放真实 Vue 请求，验证两个账号的费率和发布结果分别落到选中版本。"""

# 使用正式路由、事务及隔离样本库；仅替换数据库连接和登录身份。
from decimal import Decimal

# 装配 json 依赖，使 test_cost_version_targets_mysql 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_cost_version_targets_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_cost_version_targets_mysql 使用标准接口完成其职责
import subprocess

# 装配 Any 依赖，使 test_cost_version_targets_mysql 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_cost_version_targets_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderAccountCostRateLine, ProviderAccountCostVersion

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import local_schema as local_schema

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import client_for, clone


async def create_accounts(sessions: async_sessionmaker[AsyncSession], role: str) -> tuple[User, list[int]]:
    """复制不启用的测试账号，为两个版本提供各自合法且独立的账号外键。"""
    # 不复制凭据，也不启用账号；所有修改只发生在随机验收库。
    async with sessions() as db, db.begin():
        # 为 create_accounts 准备 actor 场景数据
        actor = await db.scalar(select(User).where(User.role == role))
        # 正式种子不安装可登录管理员；仅在随机测试库构造无有效密码的管理员主体。
        if actor is None and role == "admin":
            # 为 create_accounts 准备 actor 场景数据
            actor = User(username="f07-admin", password_hash="qa-synthetic-unused", role="admin")
            # 通过 db.add 维护 create_accounts 的阶段集合，使后续成员处理基于最新状态
            db.add(actor)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
        # 核对 actor 满足 create_accounts 的预期契约
        assert actor is not None
        # 为 create_accounts 准备 template 场景数据
        template = await db.get(ProviderAccount, 3101)
        # 核对 template 满足 create_accounts 的预期契约
        assert template is not None
        # 按此处筛选与映射规则准备 accounts，限定后续处理的数据范围
        accounts = [clone(template, account_label=f"f07-{role}-{suffix}") for suffix in ("a", "b")]
        # 调用 db.add_all 完成 create_accounts 此阶段的边界操作
        db.add_all(accounts)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 将 actor、account.id、accounts 交还调用方，作为 create_accounts 的处理结果
        return actor, [account.id for account in accounts]


def frontend_requests(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把真实 HTTP 返回行交给实际 Vue 处理函数和成本 API 适配器。"""
    # 无账号筛选时分别查看、添加两条费率、发布，保持原始 URL、参数和 JSON。
    frontend = Path(__file__).parents[2] / "frontend"
    # 保留 result 的实际执行结果，供 frontend_requests 核对行为
    result = subprocess.run(
        ["node", "scripts/check-cost-version-targets.mjs", "--wire-json", "--rows=" + json.dumps(rows)],
        cwd=frontend,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )
    # 将 json.loads、result.stdout 交还调用方，作为 frontend_requests 的处理结果
    return json.loads(result.stdout)["requests"]


async def verify_persistence(
    sessions: async_sessionmaker[AsyncSession], client: Any, rows: list[dict[str, Any]]
) -> None:
    """通过独立 GET 和 SQL 会话复读，不依赖提交请求的返回值或 ORM 缓存。"""
    # 每个版本只允许拥有自己的两条费率，并记录实际发布用户。
    for row in rows:
        # 为 verify_persistence 准备 path 场景数据
        path = f"/api/v1/provider-accounts/{row['provider_account_id']}/cost-versions/{row['id']}/rate-lines"
        # 保留 response 的实际执行结果，供 verify_persistence 核对行为
        response = await client.get(path, params={"enterprise_id": row["enterprise_id"]})
        # 核对 response.status_code 满足 verify_persistence 的预期契约
        assert response.status_code == 200, response.text
        # 核对 response.json 满足 verify_persistence 的预期契约
        assert response.json()["data"]["total"] == 2
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 verify_persistence 准备 version 场景数据
            version = await db.get(ProviderAccountCostVersion, row["id"])
            # 核对 version 满足 verify_persistence 的预期契约
            assert version is not None
            # 核对 version.status 满足 verify_persistence 的预期契约
            assert version.status == "active"
            # 核对 version.provider_account_id、row 满足 verify_persistence 的预期契约
            assert version.provider_account_id == row["provider_account_id"]
            # 核对 version.enterprise_id、row 满足 verify_persistence 的预期契约
            assert version.enterprise_id == row["enterprise_id"]
            # 核对 version.approved_by_user_id 满足 verify_persistence 的预期契约
            assert version.approved_by_user_id is not None
            # 为 verify_persistence 准备 lines 场景数据
            lines = list(
                await db.scalars(
                    select(ProviderAccountCostRateLine).where(ProviderAccountCostRateLine.cost_version_id == row["id"])
                )
            )
            # 核对 line.usage_dimension、lines 满足 verify_persistence 的预期契约
            assert {line.usage_dimension for line in lines} == {"input_tokens", "output_tokens"}
            # 核对 all、line.enterprise_id、lines、row 满足 verify_persistence 的预期契约
            assert all(line.enterprise_id == row["enterprise_id"] for line in lines)
            # 核对 all、line.settlement_unit_rate、lines、Decimal 满足 verify_persistence 的预期契约
            assert all(line.settlement_unit_rate == Decimal("1.25") for line in lines)


async def create_versions(client: Any, account_ids: list[int]) -> list[dict[str, Any]]:
    """从真实企业列表获取两个草稿，保留完整 API 行身份供前端使用。"""
    # 经真实创建入口生成两个草稿，避免测试手工伪造版本号或归属。
    rows = []
    # 逐轮处理 account_ids，使 create_versions 按声明的范围推进
    for account_id in account_ids:
        # 保留 response 的实际执行结果，供 create_versions 核对行为
        response = await client.post(
            f"/api/v1/provider-accounts/{account_id}/cost-versions",
            json={
                "enterprise_id": 1,
                "cost_mode": "payg",
                "pricing_strategy": "dimension_rates",
                "settlement_currency": "CNY",
                "effective_from": "2026-11-01T00:00:00Z",
            },
        )
        # 核对 response.status_code 满足 create_versions 的预期契约
        assert response.status_code == 201, response.text
        # 通过 rows.append 维护 create_versions 的阶段集合，使后续成员处理基于最新状态
        rows.append(response.json()["data"])
    # 保留 response 的实际执行结果，供 create_versions 核对行为
    response = await client.get("/api/v1/cost-versions", params={"enterprise_id": 1})
    # 核对 response.status_code 满足 create_versions 的预期契约
    assert response.status_code == 200, response.text
    # 按此处筛选与映射规则准备 listed，限定后续处理的数据范围
    listed = {row["id"]: row for row in response.json()["data"]["items"]}
    # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
    rows = [listed[row["id"]] for row in rows]
    # 将 rows 交还调用方，作为 create_versions 的处理结果
    return rows


@pytest.mark.integration
@pytest.mark.parametrize("role", ["enterprise_owner", "admin"])
async def test_cost_version_row_operations_reach_their_own_account(local_schema: str, role: str) -> None:
    """企业主按真实行身份操作；平台管理员只能读取这些采购配置。"""
    # 连接夹具创建的随机数据库，退出时释放所有连接以便完整清理。
    engine = _account_engine(local_schema)
    # 为 cost_version_row_operations_reach_their_own_account 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 cost_version_row_operations_reach_their_own_account 准备 (actor, account_ids) 场景数据
        actor, account_ids = await create_accounts(sessions, role)
        # 将数据库操作限定在 client_for(sessions, actor) 的生命周期内，由上下文完成退出处理
        async with client_for(sessions, actor) as client:
            # 依据 role 区分处理路径，保证 test_cost_version_row_operations_reach_their_own_account 只执行适用分支
            if role == "admin":
                # 为 cost_version_row_operations_reach_their_own_account 准备 overview 场景数据
                overview = await client.get("/api/v1/cost-versions", params={"enterprise_id": 1})
                # 核对 overview.status_code 满足 cost_version_row_operations_reach_their_own_account 的预期契约
                assert overview.status_code == 200, overview.text
                # 为 cost_version_row_operations_reach_their_own_account 准备 denied 场景数据
                denied = await client.post(
                    f"/api/v1/provider-accounts/{account_ids[0]}/cost-versions",
                    json={"enterprise_id": 1, "cost_mode": "payg", "pricing_strategy": "dimension_rates",
                        "settlement_currency": "CNY", "effective_from": "2026-11-01T00:00:00Z"},
                )
                # 核对 denied.status_code 满足 cost_version_row_operations_reach_their_own_account 的预期契约
                assert denied.status_code == 403, denied.text
                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as db:
                    # 核对 db.scalar、select(…).where、ProviderAccountCostVersion.provider_ac… 满足 cost_version_row_operatio…
                    assert await db.scalar(select(ProviderAccountCostVersion.id).where(
                        ProviderAccountCostVersion.provider_account_id.in_(account_ids))) is None
                # 在 test_cost_version_row_operations_reach_their_own_account 此路径结束处理，避免落入后续不适用的操作
                return
            # 为 cost_version_row_operations_reach_their_own_account 准备 rows 场景数据
            rows = await create_versions(client, account_ids)
            # 为 cost_version_row_operations_reach_their_own_account 准备 requests 场景数据
            requests = frontend_requests(rows)
            # 错配 A 版本与 B 账号的三个旧式请求均失败，且不会发布或插入费率。
            bad_path = f"/api/v1/provider-accounts/{account_ids[1]}/cost-versions/{rows[0]['id']}"
            # 为 cost_version_row_operations_reach_their_own_account 准备 first_body 场景数据
            first_body = next(request["body"] for request in requests if request.get("body"))
            # 核对 Await.status_code、client.get、bad_path 满足 cost_version_row_operations_reach_their_own_account 的预期契约
            assert (await client.get(bad_path + "/rate-lines", params={"enterprise_id": 1})).status_code == 404
            # 核对 Await.status_code、client.post、bad_path、first_body 满足 cost_version_row_operations_reach_their_own_accou…
            assert (await client.post(bad_path + "/rate-lines", json=first_body)).status_code == 409
            # 核对 Await.status_code、client.post、bad_path 满足 cost_version_row_operations_reach_their_own_account 的预期契约
            assert (await client.post(bad_path + "/publish")).status_code == 404
            # 回放实际前端请求：GET 初始为空、费率 POST 为 201、发布 POST 为 200。
            for request in requests:
                # 保留 response 的实际执行结果，供 cost_version_row_operations_reach_their_own_account 核对行为
                response = await client.request(
                    request["method"],
                    "/api/v1" + request["path"],
                    params=request.get("params"),
                    json=request.get("body"),
                )
                # 为 cost_version_row_operations_reach_their_own_account 准备 expected 场景数据
                expected = 201 if request["method"] == "POST" and request["path"].endswith("/rate-lines") else 200
                # 核对 response.status_code、expected 满足 cost_version_row_operations_reach_their_own_account 的预期契约
                assert response.status_code == expected, response.text
                # 依据 request 区分处理路径，保证 test_cost_version_row_operations_reach_their_own_account 只执行适用分支
                if request["method"] == "GET":
                    # 核对 response.json 满足 cost_version_row_operations_reach_their_own_account 的预期契约
                    assert response.json()["data"]["total"] == 0
            # 等待 verify_persistence 完成 test_cost_version_row_operations_reach_their_own_account 此阶段的边界操作
            await verify_persistence(sessions, client, rows)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_cost_version_row_operations_reach_their_own_account 结束后继续占用该资源
        await engine.dispose()
