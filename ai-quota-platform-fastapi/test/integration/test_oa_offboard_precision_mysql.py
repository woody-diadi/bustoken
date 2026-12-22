"""Verify fractional OA refunds through MySQL, signed callbacks and management HTTP."""

# Existing fixtures isolate every test; all refund and HTTP serialization code remains real.
# Resolve historical scripts from the repository archive, independently of the working directory.
from collections.abc import AsyncIterator

# 装配 Decimal 依赖，使 test_oa_offboard_precision_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 test_oa_offboard_precision_mysql 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_oa_offboard_precision_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import management_api

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaTransaction

# 复用真实实现 app.domains.platform.models.oa_offboard_log，避免在本模块复制其规则
from app.domains.platform.models.oa_offboard_log import OAOffboardLog

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 test.integration.test_oa_offboard_recovery_mysql，避免在本模块复制其规则
from test.integration.test_oa_offboard_recovery_mysql import (
    Flow,
    Sessions,
    clone_key,
    notify,
    settled,
    unsettled,
)

# 复用真实实现 test.integration.test_oa_offboard_recovery_mysql，避免在本模块复制其规则
from test.integration.test_oa_offboard_recovery_mysql import (
    enterprise_flow as enterprise_flow,
)

# 复用真实实现 test.integration.test_oa_offboard_recovery_mysql，避免在本模块复制其规则
from test.integration.test_oa_offboard_recovery_mysql import (
    enterprise_flow_schema as enterprise_flow_schema,
)

# 复用真实实现 test.integration.test_oa_offboard_recovery_mysql，避免在本模块复制其规则
from test.integration.test_oa_offboard_recovery_mysql import (
    oa_flow as oa_flow,
)


# 复用真实实现 tools.validate_mysql_release，避免在本模块复制其规则


async def management_record(sessions: Sessions, event_id: str) -> dict[str, Any]:
    """Query the persisted OA record through the actual enterprise management route."""
    # Bind only authentication and database location; preserve role checks and resource serialization.
    app = FastAPI()
    # 调用 app.include_router 完成 management_record 此阶段的边界操作
    app.include_router(management_api.router)

    async def isolated_db() -> AsyncIterator[AsyncSession]:
        """Give the management request its own transaction view."""
        # Fresh sessions prevent callback identity-map values from masking database precision loss.
        async with sessions() as session:
            # 向调用方逐项交付 session
            yield session

    async def owner() -> User:
        """Use the unrelated synthetic enterprise owner to inspect the departed employee."""
        # The caller cannot inspect another tenant just by supplying a filter.
        async with sessions() as session:
            # 为 owner 准备 user 场景数据
            user = await session.get(User, 101)
            # 核对 user 满足 owner 的预期契约
            assert user is not None
            # 将 user 交还调用方，作为 owner 的处理结果
            return user

    # 为 management_record 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = isolated_db
    # 为 management_record 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = owner
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://acceptance.local") as client:
        # 保留 response 的实际执行结果，供 management_record 核对行为
        response = await client.get("/api/v1/management/oa-offboard-logs", params={"keyword": event_id})
        # 核对 response.status_code 满足 management_record 的预期契约
        assert response.status_code == 200, response.text
        # 为 management_record 准备 items 场景数据
        items = response.json()["data"]["items"]
        # 核对 len、items 满足 management_record 的预期契约
        assert len(items) == 1
        # 将 items 交还调用方，作为 management_record 的处理结果
        return items[0]


# Include the smallest storage unit and a large 24-digit value that cannot survive a float conversion.
@pytest.mark.parametrize("amount", ["0", "0.000000000001", "1.125", "123456789012.123456789012"])
async def test_fractional_refunds_remain_exact_in_every_response(oa_flow: Flow, amount: str) -> None:
    """Keep partial, completed, repeated, queried and ledger values numerically identical."""
    # One immediately refundable key and one unresolved key exercise both 409 and 200 serializers.
    sessions, client, endpoint = oa_flow
    # 等待 clone_key 完成 test_fractional_refunds_remain_exact_in_every_response 此阶段的边界操作
    await clone_key(sessions, 60, amount=amount)
    # 等待 unsettled 完成 test_fractional_refunds_remain_exact_in_every_response 此阶段的边界操作
    await unsettled(sessions, "prepared")
    # 为 fractional_refunds_remain_exact_in_every_response 准备 event_id 场景数据
    event_id = "r07-decimal"
    # 为 fractional_refunds_remain_exact_in_every_response 准备 expected 场景数据
    expected = format(Decimal(amount), ".12f")
    # 逐轮处理 range，使 test_fractional_refunds_remain_exact_in_every_response 按声明的范围推进
    for _ in range(2):
        # 保留 response 的实际执行结果，供 fractional_refunds_remain_exact_in_every_response 核对行为
        response = await notify(client, endpoint, event_id=event_id)
        # 核对 response.status_code 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
        assert response.status_code == 409, response.text
        # 为 fractional_refunds_remain_exact_in_every_response 准备 record 场景数据
        record = response.json()["data"]["offboard"]
        # 核对 expected、record 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
        assert record["released_quota"] == expected
        # 核对 Decimal、amount、record 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
        assert Decimal(record["detail"]["released_quota_eq"]) == Decimal(amount)
        # 核对 expected、management_record、sessions、event_id 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
        assert (await management_record(sessions, event_id))["released_quota"] == expected
    # Settlement contributes exactly seventeen once; repeat delivery must return the committed total.
    await settled(sessions)
    # 为 fractional_refunds_remain_exact_in_every_response 准备 completed 场景数据
    completed = await notify(client, endpoint, event_id=event_id)
    # 核对 completed.status_code 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
    assert completed.status_code == 200, completed.text
    # 为 fractional_refunds_remain_exact_in_every_response 准备 total 场景数据
    total = Decimal(amount) + Decimal("17")
    # 为 fractional_refunds_remain_exact_in_every_response 准备 expected 场景数据
    expected = format(total, ".12f")
    # 核对 expected、completed.json 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
    assert completed.json()["data"]["released_quota"] == expected
    # 核对 Await.json、completed.json、notify、client、endpoint 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
    assert (await notify(client, endpoint, event_id=event_id)).json() == completed.json()
    # 核对 expected、management_record、sessions、event_id 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
    assert (await management_record(sessions, event_id))["released_quota"] == expected
    # Compare fresh DB values and immutable financial facts, not just two HTTP string formatters.
    async with sessions() as session:
        # 为 fractional_refunds_remain_exact_in_every_response 准备 log 场景数据
        log = await session.scalar(select(OAOffboardLog).where(OAOffboardLog.event_id == event_id))
        # 核对 log、isinstance、log.released_quota、Decimal 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
        assert log is not None and isinstance(log.released_quota, Decimal)
        # 核对 log.released_quota、total 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
        assert log.released_quota == total
        # 为 fractional_refunds_remain_exact_in_every_response 准备 refunds 场景数据
        refunds = list(
            (
                await session.scalars(select(QuotaTransaction).where(QuotaTransaction.transaction_type == "reclaim"))
            ).all()
        )
        # 核对 total、sum、row.quota_eq_amount、Decimal、refunds 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
        assert sum((row.quota_eq_amount for row in refunds), Decimal("0")) == total
        # 核对 len、refunds、Decimal、amount 满足 fractional_refunds_remain_exact_in_every_response 的预期契约
        assert len(refunds) == (2 if Decimal(amount) > 0 else 1)


async def test_unmatched_employee_returns_decimal_zero(oa_flow: Flow) -> None:
    """The no-key outcome follows the same string contract without a refund."""
    # This early return uses the inserted column default rather than the accumulation loop.
    sessions, client, endpoint = oa_flow
    # 保留 response 的实际执行结果，供 unmatched_employee_returns_decimal_zero 核对行为
    response = await notify(client, endpoint, event_id="r07-missing", email="absent@example.invalid")
    # 核对 response.status_code 满足 unmatched_employee_returns_decimal_zero 的预期契约
    assert response.status_code == 200, response.text
    # 核对 response.json 满足 unmatched_employee_returns_decimal_zero 的预期契约
    assert response.json()["data"]["status"] == "user_not_found"
    # 核对 response.json 满足 unmatched_employee_returns_decimal_zero 的预期契约
    assert response.json()["data"]["released_quota"] == "0.000000000000"
    # 核对 management_record、sessions 满足 unmatched_employee_returns_decimal_zero 的预期契约
    assert (await management_record(sessions, "r07-missing"))["released_quota"] == "0.000000000000"
