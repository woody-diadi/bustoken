"""Replay actual frontend wire requests through governance HTTP against disposable MySQL."""

# Real SQL/HTTP retains transaction boundaries; the frontend script supplies its original/retry pair.
from collections.abc import AsyncIterator

# 装配 Decimal 依赖，使 test_quota_mutation_retries_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_quota_mutation_retries_mysql 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_quota_mutation_retries_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 shutil 依赖，使 test_quota_mutation_retries_mysql 使用标准接口完成其职责
import shutil

# 装配 subprocess 依赖，使 test_quota_mutation_retries_mysql 使用标准接口完成其职责
import subprocess

# 装配 Any 依赖，使 test_quota_mutation_retries_mysql 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_quota_mutation_retries_mysql 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_quota_mutation_retries_mysql 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.governance.api，避免在本模块复制其规则
from app.domains.governance.api import router

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaBalanceProjection, QuotaLedgerEntry, QuotaTransaction

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import LocalFlow

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import local_schema as local_schema


# Include both project adjustment directions and first versus subsequent department allocations.
CASES = [
    "submitAllocate",
    "submitAdjust",
    "submitReclaim",
    "allocateProject",
    "adjustProjectcredit",
    "adjustProjectdebit",
    "allocateDepartment",
    "allocateDepartment11",
]


@pytest.fixture(scope="module")
def frontend_requests(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Capture requests from the real page functions, recovery store and API modules."""
    # A temporary output avoids introducing generated test artifacts or hand-copied API contracts.
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    # 保留 output 的实际执行结果，供 frontend_requests 核对行为
    output = tmp_path_factory.mktemp("quota-retry-wire") / "requests.json"
    # 为 frontend_requests 准备 node 场景数据
    node = shutil.which("node")
    # 核对 node 满足 frontend_requests 的预期契约
    assert node is not None, "The frontend retry regression requires Node.js"
    # 调用 subprocess.run 完成 frontend_requests 此阶段的边界操作
    subprocess.run(
        [node, "scripts/check-quota-mutation-retries.mjs", "--wire-output", str(output)],
        cwd=frontend,
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    # 将 item、json.loads、output.read_text 交还调用方，作为 frontend_requests 的处理结果
    return {item["name"]: item["requests"] for item in json.loads(output.read_text(encoding="utf-8"))}


@pytest_asyncio.fixture
async def money_flow(local_schema: str) -> AsyncIterator[LocalFlow]:
    """Use real governance routes and a known owner in a fresh acceptance schema."""
    # The imported schema fixture can only create/drop a random owned test database.
    engine = _engine(local_schema)
    # 为 money_flow 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 money_flow 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 money_flow 此阶段的边界操作
    app.include_router(router)

    async def isolated_db() -> AsyncIterator[AsyncSession]:
        """Close each HTTP session, rolling back any rejected operation."""
        # Independent sessions expose accidentally missing commits and stale identity-map state.
        async with sessions() as session:
            # 向调用方逐项交付 session
            yield session

    async def owner(session: AsyncSession = Depends(get_db)) -> User:
        """Read the test owner using the route's same transaction scope."""
        # Authentication is explicit while financial authorization remains in the real service.
        user = await session.get(User, 101)
        # 核对 user 满足 owner 的预期契约
        assert user is not None
        # 将 user 交还调用方，作为 owner 的处理结果
        return user

    # Dependency overrides never connect to the configured business database.
    app.dependency_overrides[get_db] = isolated_db
    # 为 money_flow 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = owner
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as session:
            # 等待 session.execute 完成 money_flow 此阶段的边界操作
            await session.execute(update(User).where(User.id == 101).values(is_active=True))
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://quota-retry.invalid") as client:
            # Give all source accounts sufficient real ledger credit before each isolated scenario.
            for account in [4001, 4002, 4003, 4006]:
                # 保留 response 的实际执行结果，供 money_flow 核对行为
                response = await client.post(
                    "/api/v1/quota-transactions/adjust",
                    headers={"Idempotency-Key": f"f04-fixture-{account}"},
                    json={
                        "enterprise_id": 1,
                        "direction": "credit",
                        "quota_account_id": account,
                        "amount_quota_eq": "1000",
                        "operation_reason_code": "approved_top_up",
                    },
                )
                # 核对 response.status_code 满足 money_flow 的预期契约
                assert response.status_code == 201, response.text
            # 向调用方逐项交付 LocalFlow(sessions, client, {'user_id': 101})
            yield LocalFlow(sessions, client, {"user_id": 101})
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Dispose connections before the outer owned-schema fixture removes its tables.
        await engine.dispose()


async def balances(flow: LocalFlow) -> dict[int, Decimal]:
    """Read every account's committed balance in an independent session."""
    # Comparing the full projection map also catches unintended changes to other accounts.
    async with flow.sessions() as session:
        # 在当前会话执行查询并保留 rows，由后续步骤按返回形状提取结果
        rows = await session.execute(
            select(QuotaBalanceProjection.quota_account_id, QuotaBalanceProjection.available_quota_eq)
        )
        # 将 dict、rows.tuples(…).all、rows.tuples 交还调用方，作为 balances 的处理结果
        return dict(rows.tuples().all())


@pytest.mark.parametrize("name", CASES)
async def test_lost_frontend_response_replays_one_posted_transaction(
    money_flow: LocalFlow, frontend_requests: dict[str, Any], name: str
) -> None:
    """Lost responses post once; changed payloads conflict and explicit new operations post again."""
    # These URL/body/header pairs come directly from the actual frontend transport execution.
    first, replay = frontend_requests[name]
    # 核对 first、replay 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
    assert first == replay
    # 为 lost_frontend_response_replays_one_posted_transaction 准备 flow 场景数据
    flow = money_flow
    # 为 lost_frontend_response_replays_one_posted_transaction 准备 before 场景数据
    before = await balances(flow)
    # 为 lost_frontend_response_replays_one_posted_transaction 准备 original 场景数据
    original = await flow.client.post("/api/v1" + first["url"], json=first["body"], headers=first["headers"])
    # Existing project adjustments return 200; creation-style money endpoints return 201.
    success_status = 200 if name.startswith("adjustProject") else 201
    # 核对 original.status_code、success_status 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
    assert original.status_code == success_status, original.text
    # 为 lost_frontend_response_replays_one_posted_transaction 准备 posted 场景数据
    posted = await balances(flow)
    # 为 lost_frontend_response_replays_one_posted_transaction 准备 key 场景数据
    key = first["headers"]["Idempotency-Key"]
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as session:
        # One real transaction owns all debit/credit entries and exactly one balance change per side.
        transaction = await session.scalar(select(QuotaTransaction).where(QuotaTransaction.idempotency_key == key))
        # 核对 transaction 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
        assert transaction is not None
        # 为 lost_frontend_response_replays_one_posted_transaction 准备 transaction_id 场景数据
        transaction_id = transaction.id
        # 为 lost_frontend_response_replays_one_posted_transaction 准备 entries 场景数据
        entries = list(
            await session.scalars(select(QuotaLedgerEntry).where(QuotaLedgerEntry.transaction_id == transaction_id))
        )
        # 核对 len、entries、name 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
        assert len(entries) == (1 if name == "submitAdjust" else 2)
        # 按此处筛选与映射规则准备 deltas，限定后续处理的数据范围
        deltas = {
            entry.quota_account_id: entry.quota_eq_amount * (1 if entry.direction == "credit" else -1)
            for entry in entries
        }
    # 核对 posted、account、before.get、deltas.get、Decimal 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
    assert posted == {account: before.get(account, Decimal(0)) + deltas.get(account, Decimal(0)) for account in posted}
    # Deliberately discard the first response, then send the frontend's captured recovery request.
    recovered = await flow.client.post("/api/v1" + replay["url"], json=replay["body"], headers=replay["headers"])
    # 核对 recovered.status_code、success_status 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
    assert recovered.status_code == success_status, recovered.text
    # 核对 recovered.json、original.json 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
    assert recovered.json()["data"] == original.json()["data"]
    # 核对 posted、balances、flow 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
    assert await balances(flow) == posted
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as session:
        # 为 lost_frontend_response_replays_one_posted_transaction 准备 identities 场景数据
        identities = list(
            await session.scalars(select(QuotaTransaction.id).where(QuotaTransaction.idempotency_key == key))
        )
        # 核对 identities、transaction_id 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
        assert identities == [transaction_id]
        # 核对 len、entries、list、session.scalars、select(…).where 满足 lost_frontend_response_replays_one_posted_transaction …
        assert len(
            list(
                await session.scalars(
                    select(QuotaLedgerEntry.id).where(QuotaLedgerEntry.transaction_id == transaction_id)
                )
            )
        ) == len(entries)
    # Even outside the frontend, reusing the original key with a changed amount cannot post again.
    conflict = await flow.client.post(
        "/api/v1" + replay["url"], json={**replay["body"], "amount_quota_eq": "11"}, headers=replay["headers"]
    )
    # 核对 conflict.status_code 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
    assert conflict.status_code == 409, conflict.text
    # 核对 conflict.json 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
    assert conflict.json()["data"]["error_code"] == "idempotency_conflict"
    # 核对 posted、balances、flow 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
    assert await balances(flow) == posted
    # A deliberate new operation is allowed to repeat the amount, but must carry a different key.
    another = await flow.client.post(
        "/api/v1" + first["url"], json=first["body"], headers={"Idempotency-Key": key + ":new"}
    )
    # 核对 another.status_code、success_status 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
    assert another.status_code == success_status, another.text
    # 核对 account、balances、flow、value、deltas.get 满足 lost_frontend_response_replays_one_posted_transaction 的预期契约
    assert await balances(flow) == {
        account: value + deltas.get(account, Decimal(0)) for account, value in posted.items()
    }
