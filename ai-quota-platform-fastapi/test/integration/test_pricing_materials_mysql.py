"""One admission shares reads, not candidate identities or historical envelopes."""

# 装配 deepcopy 依赖，使 test_pricing_materials_mysql 使用标准接口完成其职责
from copy import deepcopy

# 装配 UTC, datetime, timedelta 依赖，使 test_pricing_materials_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_pricing_materials_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_pricing_materials_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import NormalizedQuantitySnapshot

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing, GatewayAttemptPricingService

# 复用真实实现 app.domains.accounting.pricing_lock，避免在本模块复制其规则
from app.domains.accounting.pricing_lock import lock_pricing_configuration

# 复用真实实现 app.domains.accounting.pricing_materials，避免在本模块复制其规则
from app.domains.accounting.pricing_materials import RequestPricingMaterials

# 复用真实实现 app.domains.accounting.pricing_resolver，避免在本模块复制其规则
from app.domains.accounting.pricing_resolver import PricingRuleResolutionContext

# 复用真实实现 app.domains.accounting.pricing_service，避免在本模块复制其规则
from app.domains.accounting.pricing_service import GovernancePricingAdminService

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderModel

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.support.payg，避免在本模块复制其规则
from test.support.payg import publish_fixture_payg


# 为 pricing_materials_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


# 验证 complete_candidate_and_downgrade_json_matches_without_repeated_reads 场景，使用独立测试输入和断言
async def test_complete_candidate_and_downgrade_json_matches_without_repeated_reads(account_schema):
    # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 at 场景数据
    at = datetime.now(UTC) + timedelta(hours=1)
    # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 sql 场景数据
    sql = [0]
    # 定义函数 count，接收 conn, cursor, statement, parameters, context, executem…
    def count(conn, cursor, statement, parameters, context, executemany):
        # 依据 statement.lstrip(…).upper(…).startswith、statement.lstrip(…).uppe… 区分处理路径，保证 count 只执行适用分支
        if statement.lstrip().upper().startswith('SELECT'):
            # 推进 sql[0] 的累计状态，让后续判定包含本轮处理结果
            sql[0] += 1
    # 调用 event.listen 完成 test_complete_candidate_and_downgrade_json_matches_without_repeated_reads 此阶段的边界操作
    event.listen(engine.sync_engine, 'before_cursor_execute', count)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 supplier 场景数据
            supplier = await publish_fixture_payg(db)
            # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 account 场景数据
            account = await db.get(ProviderAccount, 3101)
            # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 second 场景数据
            second = clone(account, account_label='material-second')
            # 通过 db.add 维护 test_complete_candidate_and_downgrade_json_matches_without_repeated_reads 的阶段集合，使后续成员处理基于最新状态
            db.add(second)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 account_id 场景数据
            account_id = second.id
            # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 override 场景数据
            override = clone(supplier, scope_type='account_contract', provider_account_id=account_id,
                             version_no=1, status='draft', checksum=None, published_at=None,
                             published_by_user_id=None, upstream_billing_multiplier=Decimal('0.7'))
            # 通过 db.add 维护 test_complete_candidate_and_downgrade_json_matches_without_repeated_reads 的阶段集合，使后续成员处理基于最新状态
            db.add(override)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 等待 GovernancePricingAdminService(…).publish 完成 test_complete_candidate_and_downgrade_json_matches_without…
            await GovernancePricingAdminService(db).publish(override, publisher_user_id=100, published_at=at)
            # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 other_provider 场景数据
            other_provider = clone(await db.get(Provider, 1001), code="materials-other", name="Materials other")
            # 通过 db.add 维护 test_complete_candidate_and_downgrade_json_matches_without_repeated_reads 的阶段集合，使后续成员处理基于最新状态
            db.add(other_provider)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 other_account 场景数据
            other_account = clone(account, provider_id=other_provider.id, account_label="material-other-provider")
            # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 other_model 场景数据
            other_model = clone(await db.get(ProviderModel, 11001), provider_id=other_provider.id)
            # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 other_supplier 场景数据
            other_supplier = clone(supplier, provider_id=other_provider.id, version_no=1, status="draft", checksum=None,
                                   published_at=None, published_by_user_id=None, upstream_billing_multiplier=Decimal("0.9"))
            # 调用 db.add_all 完成 test_complete_candidate_and_downgrade_json_matches_without_repeated_reads 此阶段的边界操作
            db.add_all([other_account, other_model, other_supplier])
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 等待 GovernancePricingAdminService(…).publish 完成 test_complete_candidate_and_downgrade_json_matches_without…
            await GovernancePricingAdminService(db).publish(other_supplier, publisher_user_id=100, published_at=at)
            # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 identities 场景数据
            identities = [(1001, 3101, 11001), (1001, account_id, 11001),
                          (other_provider.id, other_account.id, other_model.id)]

        # 定义异步函数 freeze，接收 reuse
        async def freeze(reuse):
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 等待 lock_pricing_configuration 完成 freeze 此阶段的边界操作
                await lock_pricing_configuration(db, 1)
                # 为 freeze 准备 before 场景数据
                before = sql[0]
                # 为 freeze 准备 service 场景数据
                service = GatewayAttemptPricingService(db, materials=RequestPricingMaterials(db, 1, at)) if reuse else None
                # 按此处筛选与映射规则准备 contexts，限定后续处理的数据范围
                contexts = [PricingRuleResolutionContext(1, provider, account, at) for provider, account, _ in identities]
                # 依据 service 区分处理路径，保证 freeze 只执行适用分支
                if service:
                    # 等待 service.preload 完成 freeze 此阶段的边界操作
                    await service.preload(contexts)
                # 保留 results 的实际执行结果，供 freeze 核对行为
                results = []
                # 逐轮处理 zip、contexts、identities，使 freeze 按声明的范围推进
                for context, (_, _, provider_model) in zip(contexts, identities, strict=True):
                    # 为 freeze 准备 quote 场景数据
                    quote = await (service or GatewayAttemptPricingService(db)).prepare(
                        enterprise_id=1, provider_id=context.provider_id, provider_account_id=context.provider_account_id,
                        provider_model_id=provider_model, collection_id=10001, service_tier='ultrafast',
                        estimated_quantities=NormalizedQuantitySnapshot(1000, 100), governance_mode='payg',
                        governance_exemption_reason=None, governance_exemption_approved_by_user_id=None,
                        governance_exemption_approved_at=None, at=at)
                    # 通过 results.append 维护 freeze 的阶段集合，使后续成员处理基于最新状态
                    results.append(quote.to_json())
                # 将 results、before、sql 交还调用方，作为 freeze 的处理结果
                return results, sql[0] - before
        # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 (original, old_queries) 场景数据
        original, old_queries = await freeze(False)
        # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 (shared, new_queries) 场景数据
        shared, new_queries = await freeze(True)
        # 核对 shared、original 满足 complete_candidate_and_downgrade_json_matches_without_repeated_reads 的预期契约
        assert shared == original
        # 核对 new_queries、old_queries 满足 complete_candidate_and_downgrade_json_matches_without_repeated_reads 的预期契约
        assert new_queries <= 5 < old_queries
        # 核对 len、payload、shared 满足 complete_candidate_and_downgrade_json_matches_without_repeated_reads 的预期契约
        assert len({payload['pricing_rule']['upstream_billing_multiplier'] for payload in shared}) == 3
        # 逐轮处理 shared，使 test_complete_candidate_and_downgrade_json_matches_without_repeated_reads 按声明的范围推进
        for payload in shared:
            # 为 complete_candidate_and_downgrade_json_matches_without_repeated_reads 准备 restored 场景数据
            restored = FrozenAttemptPricing.from_json(payload)
            # 核对 set、restored.downgrade_quotes 满足 complete_candidate_and_downgrade_json_matches_without_repeated_reads …
            assert set(restored.downgrade_quotes) == {'priority', 'default', 'flex'}
            # 核对 payload、restored.to_json 满足 complete_candidate_and_downgrade_json_matches_without_repeated_reads 的预期契约
            assert restored.to_json() == payload
            # Older persisted contracts have no presentation-only explanation.
            # Restoring them cannot consult today's catalog or add new fields.
            legacy = deepcopy(payload)
            # 定义函数 strip_explanation，接收 value
            def strip_explanation(value):
                # 依据 isinstance、value、dict 区分处理路径，保证 strip_explanation 只执行适用分支
                if isinstance(value, dict):
                    # 通过 value.pop 维护 strip_explanation 的阶段集合，使后续成员处理基于最新状态
                    value.pop("price_explanation", None)
                    # 逐轮处理 value.values，使 strip_explanation 按声明的范围推进
                    for child in value.values():
                        # 调用 strip_explanation 完成 strip_explanation 此阶段的边界操作
                        strip_explanation(child)
                # 依据 isinstance、value、list 区分处理路径，保证 strip_explanation 只执行适用分支
                elif isinstance(value, list):
                    # 逐轮处理 value，使 strip_explanation 按声明的范围推进
                    for child in value:
                        # 调用 strip_explanation 完成 strip_explanation 此阶段的边界操作
                        strip_explanation(child)
            # 调用 strip_explanation 完成 test_complete_candidate_and_downgrade_json_matches_without_repeated_reads 此阶段的边界操作
            strip_explanation(legacy)
            # 核对 legacy、FrozenAttemptPricing.from_json(…).to_json、FrozenAttemptPr… 满足 complete_candidate_and_downgrade_…
            assert FrozenAttemptPricing.from_json(legacy).to_json() == legacy
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_complete_candidate_and_downgrade_json_matches_without_repeated_reads 结束后继续占用该…
        await engine.dispose()
