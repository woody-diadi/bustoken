"""Execute quota-window usage SQL against isolated tables and real accounting-shaped data."""

# 使用内存数据库执行真实聚合，覆盖时间边界、冲正、币种和租户隔离。
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_account_window_usage 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_account_window_usage 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Column, MetaData, Table

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import TOKEN_DIMENSIONS

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.supply.account_window_usage，避免在本模块复制其规则
from app.domains.supply.account_window_usage import account_usage_summary, platform_usage_periods

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# Calendar-dependent queries use a real owner row in the isolated database.
from test.business_time_support import add_calendar_enterprise


# 固定 UTC 时点使窗口边界与未来数据排除可复现。
NOW = datetime(2026, 9, 16, 10)


def test_periods_use_shanghai_calendar_and_rolling_five_hours() -> None:
    """Today/week boundaries never depend on an upstream reset."""
    # 周一北京时间 00:00 对应周日 UTC 16:00；最近 5h 可以跨越日期和周界。
    monday = datetime(2026, 9, 20, 16, tzinfo=UTC)
    # 为 periods_use_shanghai_calendar_and_rolling_five_hours 准备 periods 场景数据
    periods = platform_usage_periods(monday)
    # 核对 periods、datetime 满足 periods_use_shanghai_calendar_and_rolling_five_hours 的预期契约
    assert periods["today"] == (datetime(2026, 9, 20, 16), datetime(2026, 9, 20, 16))
    # 核对 periods 满足 periods_use_shanghai_calendar_and_rolling_five_hours 的预期契约
    assert periods["weekly"] == periods["today"]
    # 核对 periods、datetime 满足 periods_use_shanghai_calendar_and_rolling_five_hours 的预期契约
    assert periods["five_hour"] == (datetime(2026, 9, 20, 11), datetime(2026, 9, 20, 16))
    # 核对 datetime、platform_usage_periods、NOW 满足 periods_use_shanghai_calendar_and_rolling_five_hours 的预期契约
    assert platform_usage_periods(NOW)["weekly"][0] == datetime(2026, 9, 13, 16)


@pytest.mark.asyncio
async def test_usage_aggregates_effective_facts_currency_and_scope() -> None:
    """Corrections, dispatched retries and unknown amounts keep their accounting meaning."""
    # 仅复制本查询使用的列到隔离内存库，避免创建项目的 MySQL 专属约束。
    metadata = MetaData()
    # 为 usage_aggregates_effective_facts_currency_and_scope 准备 attempt_fields 场景数据
    attempt_fields = ("id", "enterprise_id", "account_id", "account_scope_key", "dispatch_started_at")
    # 为 usage_aggregates_effective_facts_currency_and_scope 准备 usage_fields 场景数据
    usage_fields = (
        "id",
        "enterprise_id",
        "provider_attempt_id",
        "provider_account_id",
        "account_scope_key",
        "accounting_kind",
        "reversal_of_id",
        "governance_pricing_snapshot",
        *TOKEN_DIMENSIONS,
    )
    # 按此处筛选与映射规则准备 (attempts, usages)，限定后续处理的数据范围
    attempts, usages = [
        Table(
            model.__tablename__,
            metadata,
            *[
                Column(name, model.__table__.c[name].type, primary_key=name == "id", nullable=name != "id")
                for name in fields
            ],
        )
        for model, fields in [(ProviderAttempt, attempt_fields), (UsageRecord, usage_fields)]
    ]
    # 为 usage_aggregates_effective_facts_currency_and_scope 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 add_calendar_enterprise 完成 test_usage_aggregates_effective_facts_currency_and_scope 此阶段的边界操作
            await add_calendar_enterprise(connection, "Asia/Shanghai")
            # 等待 connection.run_sync 完成 test_usage_aggregates_effective_facts_currency_and_scope 此阶段的边界操作
            await connection.run_sync(metadata.create_all)
            # 起点包含、终点排除；未派发、另一账号与另一企业均不得混入当前窗口。
            await connection.execute(
                attempts.insert(),
                [
                    {
                        "id": index,
                        "enterprise_id": owner,
                        "account_id": account,
                        "account_scope_key": scope,
                        "dispatch_started_at": at,
                    }
                    for index, owner, account, scope, at in [
                        (1, 7, 1, "enterprise:7", NOW - timedelta(hours=3)),
                        (2, 7, 1, "enterprise:7", NOW - timedelta(hours=2)),
                        (3, 7, 1, "enterprise:7", NOW - timedelta(hours=1)),
                        (4, 7, 1, "enterprise:7", NOW),
                        (5, 8, 1, "enterprise:7", NOW - timedelta(hours=1)),
                        (6, 7, 2, "enterprise:7", NOW - timedelta(hours=1)),
                        (7, 7, 1, "enterprise:7", None),
                        (8, 7, 1, "enterprise:7", NOW - timedelta(days=1)),
                        (9, 7, 3, "system", NOW - timedelta(hours=1)),
                        (10, 8, 3, "system", NOW - timedelta(hours=1)),
                    ]
                ],
            )
            # 原事实 1 被冲正，再由 3 替换；不同币种必须保留独立合计。
            await connection.execute(
                usages.insert(),
                [
                    {
                        "id": index,
                        "enterprise_id": 7,
                        "provider_attempt_id": attempt,
                        "provider_account_id": 1,
                        "account_scope_key": "enterprise:7",
                        "accounting_kind": kind,
                        "reversal_of_id": reversed_id,
                        **dict.fromkeys(TOKEN_DIMENSIONS, tokens),
                        "governance_pricing_snapshot": {
                            "attempt_pricing": {
                                "pricing_rule": {"native_unit_kind": "currency", "native_unit_code": currency}
                            },
                            "actual_valuation": {"native_amount": amount},
                        },
                    }
                    for index, attempt, kind, reversed_id, tokens, currency, amount in [
                        (1, 1, "usage", None, 999, "USD", "99"),
                        (2, 1, "reversal", 1, 999, "USD", "99"),
                        (3, 1, "replacement", None, 10, "USD", "0.001234"),
                        (4, 2, "usage", None, 20, "CNY", "2.5"),
                        (5, 8, "usage", None, 30, "USD", "1"),
                    ]
                ],
            )
        # 三个时段由平台日历定义，余额账号同样可以查看实际调用统计。
        account = ProviderAccount(id=1, enterprise_id=7, scope_key="enterprise:7", availability_mode="prepaid_balance")
        # 将数据库操作限定在 AsyncSession(engine) 的生命周期内，由上下文完成退出处理
        async with AsyncSession(engine) as db:
            # 保留 result 的实际执行结果，供 usage_aggregates_effective_facts_currency_and_scope 核对行为
            result = await account_usage_summary(db, account, NOW, enterprise_id=7)
            # 为 usage_aggregates_effective_facts_currency_and_scope 准备 (five, today, week) 场景数据
            five, today, week = result["items"]
            # 核对 five 满足 usage_aggregates_effective_facts_currency_and_scope 的预期契约
            assert (five["request_count"], five["total_tokens"], five["incomplete"]) == (3, 150, True)
            # 核对 row、Decimal、five 满足 usage_aggregates_effective_facts_currency_and_scope 的预期契约
            assert {row["currency"]: Decimal(row["amount"]) for row in five["amounts"]} == {
                "USD": Decimal("0.001234"),
                "CNY": Decimal("2.5"),
            }
            # 核对 week 满足 usage_aggregates_effective_facts_currency_and_scope 的预期契约
            assert (week["request_count"], week["total_tokens"]) == (4, 300)
            # 核对 today 满足 usage_aggregates_effective_facts_currency_and_scope 的预期契约
            assert (today["request_count"], today["total_tokens"]) == (3, 150)
            # 共享系统账号没有明确企业时不展示用量；选择企业后仍不能读到其他企业请求。
            shared = ProviderAccount(id=3, enterprise_id=None, scope_key="system")
            # 保留 shared_result 的实际执行结果，供 usage_aggregates_effective_facts_currency_and_scope 核对行为
            shared_result = await account_usage_summary(db, shared, NOW, enterprise_id=7)
            # 核对 all、item、shared_result 满足 usage_aggregates_effective_facts_currency_and_scope 的预期契约
            assert all(item["request_count"] == 1 for item in shared_result["items"])
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 不向项目数据库写入任何统计夹具。
        await engine.dispose()
