"""Current rule reads preserve publication selection and immutable calendar evidence."""

# 装配 deepcopy 依赖，使 test_pricing_snapshot_cache_mysql 使用标准接口完成其职责
from copy import deepcopy

# 装配 replace 依赖，使 test_pricing_snapshot_cache_mysql 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime, timedelta 依赖，使 test_pricing_snapshot_cache_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_pricing_snapshot_cache_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_pricing_snapshot_cache_mysql 使用标准接口完成其职责
import pytest

# 独立异步会话复现跨请求快照读取，不能共享会话状态替代数据库选择。
from sqlalchemy.ext.asyncio import async_sessionmaker

# 快照测试使用生产规则源和发布服务，确认失效机制覆盖实际规则头。
from app.domains.accounting.pricing_models import QuotaEqPricingRuleVersion as Rule

# 复用真实实现 app.domains.accounting.pricing_resolver，避免在本模块复制其规则
from app.domains.accounting.pricing_resolver import PricingRuleResolutionContext, SqlAlchemyPricingRuleSource

# 复用真实实现 app.domains.accounting.pricing_service，避免在本模块复制其规则
from app.domains.accounting.pricing_service import GovernancePricingAdminService

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema

# 原价前置条件通过统一测试服务准备，旧单价表不再参与夹具。
from test.support.payg import publish_fixture_payg


# 定义函数 pricing_schema，封装此处处理步骤
@pytest.fixture
def pricing_schema():
    # Only this fixture owns and removes the temporary database.
    with temporary_acceptance_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


async def test_current_reads_select_publication_and_keep_calendar_immutable(pricing_schema):
    """Every request observes current publication and owns immutable calendar evidence."""
    # 固定未来查询时点，保证新旧发布规则都在相同时间语义下比较。
    engine = _engine(pricing_schema)
    # 为 current_reads_select_publication_and_keep_calendar_immutable 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 current_reads_select_publication_and_keep_calendar_immutable 准备 context 场景数据
    context = PricingRuleResolutionContext(1, 1001, 3101, datetime.now(UTC) + timedelta(hours=1))

    # 定义异步函数 resolve，接收 value
    async def resolve(value=context):
        # Independent sessions reproduce separate request read views.
        async with sessions() as db:
            # 将 SqlAlchemyPricingRuleSource(…).find_candidates、value、… 交还调用方，作为 resolve 的处理结果
            return await SqlAlchemyPricingRuleSource(db).find_candidates(value)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 先发布有效规则，再验证返回证据的深不可变性与独立 JSON 输出。
            await publish_fixture_payg(db)
        # 为 current_reads_select_publication_and_keep_calendar_immutable 准备 first 场景数据
        first = (await resolve())[0]
        # 为 current_reads_select_publication_and_keep_calendar_immutable 准备 expected 场景数据
        expected = deepcopy(first.to_json())
        # 深层写入被拒绝，导出的 JSON 则可独立编辑而不改变后续当前读。
        with pytest.raises(TypeError):
            # 为 current_reads_select_publication_and_keep_calendar_immutable 准备 first.payg_schedule['models'][0:0] 场景数据
            first.payg_schedule["models"][0:0] = ({"invalid": "mutation"},)
        # 为 current_reads_select_publication_and_keep_calendar_immutable 准备 exported 场景数据
        exported = first.to_json()
        # 通过 exported[索引][索引].append 维护 test_current_reads_select_publication_and_keep_calendar_immutable 的阶段集合，使后续成员处理…
        exported["payg_schedule"]["models"].append({"invalid": "caller-local mutation"})
        # 独立请求的当前读不受调用方编辑导出 JSON 的影响。
        assert (await resolve())[0].to_json() == expected
        # SQL 当前读必须隔离企业和生效时间，不能返回其他租户或历史时点的规则。
        assert await resolve(replace(context, enterprise_id=2)) == ()
        # 核对 resolve、replace、context、datetime、UTC 满足 current_reads_select_publication_and_keep_calendar_immutable 的预期契约
        assert await resolve(replace(context, at=datetime(2000, 1, 1, tzinfo=UTC))) == ()
        # 连续当前读仍应返回相同发布内容，不依赖跨请求进程快照。
        assert (await resolve())[0].to_json() == expected
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 current_reads_select_publication_and_keep_calendar_immutable 准备 original 场景数据
            original = await db.get(Rule, 20601)
            # 复制新草稿仅调整倍率，由真实发布服务完成旧版退役和摘要冻结。
            replacement = clone(original, version_no=2, status="draft", checksum=None,
                                published_at=None, published_by_user_id=None,
                                upstream_billing_multiplier=Decimal("0.5"))
            # 通过 db.add 维护 test_current_reads_select_publication_and_keep_calendar_immutable 的阶段集合，使后续成员处理基于最新状态
            db.add(replacement)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 等待 GovernancePricingAdminService(…).publish 完成 test_current_reads_select_publication_and_keep_calendar_im…
            await GovernancePricingAdminService(db).publish(replacement, publisher_user_id=100, published_at=context.at)
            # 为 current_reads_select_publication_and_keep_calendar_immutable 准备 replacement_id 场景数据
            replacement_id = replacement.id
        # 发布后查询必须立即选择新版本，同时旧快照内容保持不变。
        current = (await resolve())[0]
        # 核对 current.id、replacement_id、current.version_no 满足 current_reads_select_publication_and_keep_calendar_immutab…
        assert current.id == replacement_id and current.version_no == 2
        # 核对 current.upstream_billing_multiplier、Decimal 满足 current_reads_select_publication_and_keep_calendar_immutabl…
        assert current.upstream_billing_multiplier == Decimal("0.5")
        # 核对 Await[索引].to_json、current.to_json、resolve 满足 current_reads_select_publication_and_keep_calendar_immutable …
        assert (await resolve())[0].to_json() == current.to_json()
        # 核对 expected、current.to_json 满足 current_reads_select_publication_and_keep_calendar_immutable 的预期契约
        assert expected["upstream_billing_multiplier"] != current.to_json()["upstream_billing_multiplier"]
        # 退役后即使调用方仍持有旧对象，新的当前读也不得返回不可用规则。
        async with sessions.begin() as db:
            # 为 current_reads_select_publication_and_keep_calendar_immutable 准备 (await db.get(Rule, replacement_id)).st…
            (await db.get(Rule, replacement_id)).status = "retired"
        # 核对 resolve 满足 current_reads_select_publication_and_keep_calendar_immutable 的预期契约
        assert await resolve() == ()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_current_reads_select_publication_and_keep_calendar_immutable 结束后继续占用该资源
        await engine.dispose()
