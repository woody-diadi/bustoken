"""F09：真实前端日期参数在 MySQL 微秒事实、列表、导出和汇总中的边界。"""

# 只创建隔离验收样本，通过进程内 HTTP 执行生产查询，不触发上游或账务操作。
from collections.abc import AsyncIterator

# 装配 csv 依赖，使 test_day_range_boundaries_mysql 使用标准接口完成其职责
import csv

# 装配 UTC, datetime, timedelta 依赖，使 test_day_range_boundaries_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_day_range_boundaries_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 StringIO 依赖，使 test_day_range_boundaries_mysql 使用标准接口完成其职责
from io import StringIO

# 装配 json 依赖，使 test_day_range_boundaries_mysql 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_day_range_boundaries_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_day_range_boundaries_mysql 使用标准接口完成其职责
import subprocess

# 装配 Any 依赖，使 test_day_range_boundaries_mysql 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_day_range_boundaries_mysql 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_day_range_boundaries_mysql 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.accounting.api，避免在本模块复制其规则
from app.domains.accounting.api import router as accounting_router

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.analytics.api，避免在本模块复制其规则
from app.domains.analytics.api import router as analytics_router

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import UsageCostEntry

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 日期精度验收安装真实 SLA 权益，计算和数据库查询不绕过准入。
from app.domains.platform.schemas.licensing import LicensingImportInput

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_enforcement, licensing_service

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import local_schema as local_schema

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer


# 上海 9 月 28 日自然日对应的 UTC 边界；显式期望值独立于前端日期运算。
START = datetime(2026, 9, 27, 16)
# 为 day_range_boundaries_mysql 准备 END 场景数据
END = datetime(2026, 9, 28, 16)
# 为 day_range_boundaries_mysql 准备 INSTANTS 场景数据
INSTANTS = [
    START - timedelta(microseconds=1),
    START,
    END - timedelta(seconds=1),
    END - timedelta(microseconds=500000),
    END - timedelta(microseconds=1),
    END,
    END + timedelta(microseconds=1),
]


async def seed_day_facts(sessions: async_sessionmaker[AsyncSession]) -> None:
    """使用真实外键关系生成日初、日末及边界外的微秒记录。"""
    # 复用正式 DDL/种子及无效凭据夹具；本函数只写入调用方拥有的随机库。
    async with sessions() as db, db.begin():
        # 为 seed_day_facts 准备 request 场景数据
        request = await db.get(GatewayRequest, 7001)
        # 为 seed_day_facts 准备 attempt 场景数据
        attempt = await db.get(ProviderAttempt, 7002)
        # 为 seed_day_facts 准备 usage 场景数据
        usage = await db.get(UsageRecord, 7401)
        # 为 seed_day_facts 准备 cost 场景数据
        cost = await db.get(UsageCostEntry, 8701)
        # 核对 request、attempt、usage、cost 满足 seed_day_facts 的预期契约
        assert request is not None and attempt is not None and usage is not None and cost is not None
        # 逐轮处理 enumerate、INSTANTS，使 seed_day_facts 按声明的范围推进
        for index, at in enumerate(INSTANTS):
            # 为 seed_day_facts 准备 request_id 场景数据
            request_id = f"f09-day-{index}"
            # 所有时间都属于同一请求链，保持真实时序和唯一性约束。
            db.add(
                clone(
                    request,
                    request_id=request_id,
                    client_idempotency_key=request_id,
                    received_at=at,
                    admitted_at=at,
                    completed_at=at,
                    accounted_at=at,
                )
            )
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 seed_day_facts 准备 fact_attempt 场景数据
            fact_attempt = clone(
                attempt, request_id=request_id, prepared_at=at, dispatch_started_at=at, first_byte_at=at, terminal_at=at
            )
            # 通过 db.add 维护 seed_day_facts 的阶段集合，使后续成员处理基于最新状态
            db.add(fact_attempt)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 seed_day_facts 准备 fact_usage 场景数据
            fact_usage = clone(
                usage,
                request_id=request_id,
                provider_attempt_id=fact_attempt.id,
                fact_key=request_id,
                fact_payload_hash=f"{index + 1:064x}",
                accounted_at=at,
            )
            # 通过 db.add 维护 seed_day_facts 的阶段集合，使后续成员处理基于最新状态
            db.add(fact_usage)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 保留合法币种和汇率；每条分录的基准币金额来自原始夹具。
            db.add(
                clone(
                    cost,
                    entry_id=request_id,
                    idempotency_key=request_id,
                    payload_hash=f"{index + 1:064x}",
                    usage_record_id=fact_usage.id,
                    occurred_at=at,
                )
            )
    # 用新会话确认 DATETIME(6) 没有将最后一微秒舍入成次日零点。
    async with sessions() as db:
        # 为 seed_day_facts 准备 stored 场景数据
        stored = list(
            (
                await db.scalars(
                    select(UsageRecord.accounted_at)
                    .where(UsageRecord.request_id.like("f09-day-%"))
                    .order_by(UsageRecord.accounted_at)
                )
            ).all()
        )
        # 核对 stored、INSTANTS 满足 seed_day_facts 的预期契约
        assert stored == INSTANTS


@pytest_asyncio.fixture
async def day_client(local_schema: str, issuer: Issuer, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    """以独立会话运行实际列表、导出与分析路由。"""
    # 随机库连接必须显式传递，禁止使用应用配置中的业务库。
    engine = _engine(local_schema)
    # SLA 的真实授权检查使用独立连接池，不能缺省到业务库或绕过当前读。
    admission_engine = _engine(local_schema)
    # 为 day_client 准备 sessions 场景数据
    sessions = async_sessionmaker(
        engine,
        expire_on_commit=False,
        info={"licensing_session_factory": async_sessionmaker(admission_engine, expire_on_commit=False)},
    )
    # 为 day_client 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 day_client 此阶段的边界操作
    app.include_router(accounting_router)
    # 调用 app.include_router 完成 day_client 此阶段的边界操作
    app.include_router(analytics_router)

    async def database() -> AsyncIterator[AsyncSession]:
        """为每次请求创建并释放自己的会话。"""
        # 导出也从该会话的 bind 开启真实 MySQL 快照。
        async with sessions() as db:
            # 向调用方逐项交付 db
            yield db

    async def actor(db: AsyncSession = Depends(get_db)) -> User:
        """只替换登录入口，复用真实企业主的查询权限。"""
        # 角色与企业过滤条件仍由生产路由决定。
        user = await db.get(User, 101)
        # 核对 user 满足 actor 的预期契约
        assert user is not None
        # 将 user 交还调用方，作为 actor 的处理结果
        return user

    # 为 day_client 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 为 day_client 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = actor
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 seed_day_facts 完成 day_client 此阶段的边界操作
        await seed_day_facts(sessions)
        # 只替换临时信任根，仍以生产预览/原子导入和真实签名授予 SLA。
        monkeypatch.setattr(licensing_enforcement, "get_license_verifier", lambda: issuer.verifier)
        # 为 day_client 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(licensing_service, "get_license_verifier", lambda: issuer.verifier)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 day_client 准备 identity 场景数据
            identity = await licensing_service.initialize_installation(db, user_id=101)
            # 为 day_client 准备 document 场景数据
            document = issuer.document(
                {"deployment_id": identity.deployment_id, "components": ["operations.sla"], "max_users": 100}
            )
            # 为 day_client 准备 preview 场景数据
            preview = await licensing_service.preview_license(db, document, verifier=issuer.verifier)
            # 等待 licensing_service.import_license 完成 day_client 此阶段的边界操作
            await licensing_service.import_license(
                db,
                LicensingImportInput(
                    document=document, expected_version=preview.installation_version, preview_hash=preview.preview_hash
                ),
                user_id=101,
                verifier=issuer.verifier,
            )
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://f09.invalid") as client:
            # 向调用方逐项交付 client
            yield client
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 两个池都属于隔离库，必须先释放再由外层夹具清理自有 schema。
        try:
            # 完成 admission_engine.dispose 的资源收尾，避免 day_client 结束后继续占用该资源
            await admission_engine.dispose()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 day_client 结束后继续占用该资源
            await engine.dispose()


def frontend_requests() -> list[dict[str, Any]]:
    """执行实际页面初始化和 API 适配器，取得原样序列化的参数。"""
    # 不能手工造出正确截止值，否则前端退回 23:59:59 时验收会误通过。
    result = subprocess.run(
        ["node", "scripts/check-day-range-boundaries.mjs", "--wire-json"],
        cwd=Path(__file__).parents[2] / "frontend",
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    # 为 frontend_requests 准备 requests 场景数据
    requests: list[dict[str, Any]] = json.loads(result.stdout)["requests"]
    # 核对 item、requests 满足 frontend_requests 的预期契约
    assert {item["path"] for item in requests} == {
        "/usage",
        "/usage/export",
        "/analytics/overview",
        "/analytics/trend",
        "/analytics/sla",
    }
    # 将 requests 交还调用方，作为 frontend_requests 的处理结果
    return requests


@pytest.mark.integration
@pytest.mark.parametrize("window, indexes", [("today", [1, 2, 3, 4]), ("next_day", [5, 6]), ("exact_end", [1])])
async def test_frontend_day_windows_preserve_microseconds(
    day_client: AsyncClient,
    window: str,
    indexes: list[int],
) -> None:
    """自然日覆盖完整末秒；次日不重叠；自定义精确截止值仍是原样排他边界。"""
    # 每个窗口都通过五个真实端点查询同一批持久化事实。
    expected_ids = {f"f09-day-{index}" for index in indexes}
    # 为 frontend_day_windows_preserve_microseconds 准备 expected_cost 场景数据
    expected_cost = Decimal("0.000288") * len(indexes)
    # 逐轮处理 frontend_requests，使 test_frontend_day_windows_preserve_microseconds 按声明的范围推进
    for request in frontend_requests():
        # 为 frontend_day_windows_preserve_microseconds 准备 path 场景数据
        path = request["path"]
        # 为 frontend_day_windows_preserve_microseconds 准备 params 场景数据
        params = request["params"]
        # 初始范围必须直接来自前端，随后显式模拟用户选择另外两个可见范围。
        # 默认窗口来自企业日历接口，UTC 序列化仍对应上海自然日的两个零点。
        assert params["start_at"] == "2026-09-27T16:00:00+00:00"
        # 核对 params 满足 frontend_day_windows_preserve_microseconds 的预期契约
        assert params["end_at"] == "2026-09-28T16:00:00+00:00"
        # 依据 window 区分处理路径，保证 test_frontend_day_windows_preserve_microseconds 只执行适用分支
        if window == "next_day":
            # 通过 params.update 维护 test_frontend_day_windows_preserve_microseconds 的阶段集合，使后续成员处理基于最新状态
            params.update(start_at="2026-09-29T00:00:00+08:00", end_at="2026-09-30T00:00:00+08:00")
        # 依据 window 区分处理路径，保证 test_frontend_day_windows_preserve_microseconds 只执行适用分支
        elif window == "exact_end":
            # 为 frontend_day_windows_preserve_microseconds 准备 params['end_at'] 场景数据
            params["end_at"] = "2026-09-28T23:59:59+08:00"
        # 保留 result 的实际执行结果，供 frontend_day_windows_preserve_microseconds 核对行为
        result = await day_client.get(f"/api/v1{path}", params=params)
        # 核对 result.status_code 满足 frontend_day_windows_preserve_microseconds 的预期契约
        assert result.status_code == 200, result.text
        # 依据 path 区分处理路径，保证 test_frontend_day_windows_preserve_microseconds 只执行适用分支
        if path == "/usage/export":
            # 为 frontend_day_windows_preserve_microseconds 准备 rows 场景数据
            rows = list(csv.DictReader(StringIO(result.content.decode("utf-8-sig"))))
            # 核对 expected_ids、row、rows 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert {row["request_id"] for row in rows} == expected_ids
            # 核对 len、rows、indexes 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert len(rows) == len(indexes)
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 为 frontend_day_windows_preserve_microseconds 准备 payload 场景数据
        payload = result.json()["data"]
        # 列表、治理用量、成本与 SLA 的计数都必须符合相同半开时间边界。
        if path == "/usage":
            # 核对 payload、len、indexes 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert payload["total"] == len(indexes)
            # 核对 expected_ids、row、payload 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert {row["request_id"] for row in payload["items"]} == expected_ids
            # 保留 actual_times 的实际执行结果，供 frontend_day_windows_preserve_microseconds 核对行为
            actual_times = sorted(datetime.fromisoformat(row["accounted_at"]) for row in payload["items"])
            # 核对 actual_times、INSTANTS[索引].replace、index、indexes、UTC 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert actual_times == [INSTANTS[index].replace(tzinfo=UTC) for index in indexes]
        # 依据 path 区分处理路径，保证 test_frontend_day_windows_preserve_microseconds 只执行适用分支
        elif path == "/analytics/overview":
            # 核对 len、indexes、payload 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert payload["governance_usage"]["requests"] == len(indexes)
            # 为 frontend_day_windows_preserve_microseconds 准备 costs 场景数据
            costs = payload["actual_cost"]["by_base_currency"]
            # 核对 len、costs 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert len(costs) == 1 and costs[0]["base_currency"] == "CNY"
            # 核对 expected_cost、Decimal、costs 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert Decimal(costs[0]["recognized_base_cost"]) == expected_cost
        # 依据 path 区分处理路径，保证 test_frontend_day_windows_preserve_microseconds 只执行适用分支
        elif path == "/analytics/trend":
            # Shanghai midnight is the prior UTC date: real MySQL grouping must retain enterprise day ownership.
            assert {row["bucket"] for row in payload["items"]} == {
                "2026-09-29" if window == "next_day" else "2026-09-28"
            }
            # 核对 sum、len、indexes、row、payload 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert sum(row["requests"] for row in payload["items"]) == len(indexes)
            # 按此处筛选与映射规则准备 costs，限定后续处理的数据范围
            costs = [item for row in payload["items"] for item in row["actual_cost_by_base_currency"]]
            # 核对 expected_cost、sum、Decimal、item、costs 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert sum(Decimal(item["recognized_base_cost"]) for item in costs) == expected_cost
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 payload、len、indexes 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert payload["requests"] == len(indexes)
            # 核对 payload、len、indexes 满足 frontend_day_windows_preserve_microseconds 的预期契约
            assert payload["status_counts"] == {"accounted": len(indexes)}
