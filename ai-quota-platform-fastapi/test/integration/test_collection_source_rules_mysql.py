"""Exact bulk source selection and endpoint drift use the production HTTP transaction."""

# 装配 SimpleNamespace 依赖，使 test_collection_source_rules_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_collection_source_rules_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.accounting.rate_api，避免在本模块复制其规则
from app.domains.accounting.rate_api import router

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import collection_database, collection_fixture, async_database


# 验证 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_bulk_rule_exact_names_endpoint_drift_and_scope_rollback():
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 fixture 场景数据
        fixture = collection_fixture(database)
        # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 (engine, sessions) 场景数据
        engine, sessions = async_database(database)
        # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 app 场景数据
        app = FastAPI()
        # 调用 app.include_router 完成 test_bulk_rule_exact_names_endpoint_drift_and_scope_rollback 此阶段的边界操作
        app.include_router(router)
        # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 owner 场景数据
        owner = SimpleNamespace(id=7101, enterprise_id=7101, role="enterprise_owner", is_admin=lambda: False)

        # 定义异步函数 database_dependency，封装此处处理步骤
        async def database_dependency():
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as session:
                # 向调用方逐项交付 session
                yield session

        # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 app.dependency_overrides[get_db] 场景数据
        app.dependency_overrides[get_db] = database_dependency
        # 为 test_bulk_rule_exact_names_endpoint_drift_and_scope_rollback 绑定 app.dependency_overrides[get_current_user] …
        app.dependency_overrides[get_current_user] = lambda: owner
        # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 rule 场景数据
        rule = {"provider_id": fixture.provider.id, "pool_id": fixture.pools[0].id, "remote_model_id": "sol"}
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://isolated") as client:

                # 定义异步函数 preview，接收 value
                async def preview(value):
                    # 将 client.post、value 交还调用方，作为 preview 的处理结果
                    return await client.post("/api/v1/model-collections/source-preview", json={"source_rules": [value]})

                # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 selected 场景数据
                selected = await preview(rule)
                # 核对 selected.status_code 满足 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 的预期契约
                assert selected.status_code == 200, selected.text
                # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 selection 场景数据
                selection = selected.json()["data"]
                # 核对 len、selection 满足 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 的预期契约
                assert len(selection["source_binding_ids"]) == 2
                # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 upper 场景数据
                upper = await preview({**rule, "remote_model_id": "SOL"})
                # 核对 upper.status_code、upper.json 满足 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 的预期契约
                assert upper.status_code == 200 and upper.json()["data"]["source_binding_ids"] == []
                # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 disallowed 场景数据
                disallowed = await client.post(
                    "/api/v1/model-collections/source-preview", json={"enterprise_id": 7102, "source_rules": [rule]}
                )
                # 核对 disallowed.status_code 满足 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 的预期契约
                assert disallowed.status_code == 403
                # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 future 场景数据
                future = await preview({**rule, "auto_include": True})
                # 核对 future.status_code 满足 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 的预期契约
                assert future.status_code == 422
                # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 missing_fx 场景数据
                missing_fx = await client.post(
                    "/api/v1/model-collections",
                    json={
                        "display_name": "Missing FX",
                        "aliases": ["bulk"],
                        "source_rules": [rule],
                        "source_preview_digest": selection["source_preview_digest"],
                        "prices": {},
                        "currency": "USD",
                        "enable": True,
                        "route_targets": [{"provider_id": fixture.provider.id, "pool_id": fixture.pools[0].id}],
                    },
                )
                # 核对 missing_fx.status_code、missing_fx.text 满足 bulk_rule_exact_names_endpoint_drift_and_scope_rollback …
                assert missing_fx.status_code == 409 and "quota_eq_conversion_rate_missing" in missing_fx.text
                # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 enabled 场景数据
                enabled = await client.post(
                    "/api/v1/model-collections",
                    json={
                        "display_name": "Explicit bulk",
                        "aliases": ["bulk"],
                        "source_rules": [rule],
                        "source_preview_digest": selection["source_preview_digest"],
                        "prices": {},
                        "enable": True,
                        "route_targets": [{"provider_id": fixture.provider.id, "pool_id": fixture.pools[0].id}],
                    },
                )
                # 核对 enabled.status_code 满足 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 的预期契约
                assert enabled.status_code == 200, enabled.text
                # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 collection 场景数据
                collection = enabled.json()["data"]
                # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                async with sessions.begin() as session:
                    # 等待 session.execute 完成 test_bulk_rule_exact_names_endpoint_drift_and_scope_rollback 此阶段的边界操作
                    await session.execute(
                        update(Provider)
                        .where(Provider.id == fixture.provider.id)
                        .values(api_base_url="http://different.invalid/v1")
                    )
                # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 drifted 场景数据
                drifted = await preview(rule)
                # 核对 drifted.json 满足 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 的预期契约
                assert drifted.json()["data"]["source_binding_ids"] == []
                # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 rejected 场景数据
                rejected = await client.put(
                    f"/api/v1/model-collections/{collection['id']}",
                    json={"expected_version": collection["version"], "display_name": "Must roll back", "enable": True},
                )
                # 核对 rejected.status_code 满足 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 的预期契约
                assert rejected.status_code == 409, rejected.text
                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as session:
                    # 为 bulk_rule_exact_names_endpoint_drift_and_scope_rollback 准备 row 场景数据
                    row = await session.scalar(select(ModelCollection).where(ModelCollection.id == collection["id"]))
                    # 核对 row.display_name、row.version、collection 满足 bulk_rule_exact_names_endpoint_drift_and_scope_roll…
                    assert row.display_name == "Explicit bulk" and row.version == collection["version"]
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_bulk_rule_exact_names_endpoint_drift_and_scope_rollback 结束后继续占用该资源
            await engine.dispose()


# 验证 two_active_tenants_same_alias_settle_distinct_collection_prices 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_two_active_tenants_same_alias_settle_distinct_collection_prices():

    # 装配 UTC, datetime 依赖，使 test_two_active_tenants_same_alias_settle_distinct_collection_prices 使用标准接口完成其职责
    from datetime import UTC, datetime

    # 装配 Decimal 依赖，使 test_two_active_tenants_same_alias_settle_distinct_collection_prices 使用标准接口完成其职责
    from decimal import Decimal

    # 复用真实实现 app.domains.accounting.collections，避免在本模块复制其规则
    from app.domains.accounting.collections import CollectionService, CollectionWrite

    # 复用真实实现 app.domains.accounting.rate_resolver，避免在本模块复制其规则
    from app.domains.accounting.rate_resolver import SqlAlchemyRateCatalogSource

    # 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
    from app.domains.accounting.gateway_pricing import GatewayAttemptPricingService, FrozenAttemptPricing

    # 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
    from app.domains.accounting.contracts import NormalizedQuantitySnapshot

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import ProviderAccount, AccountPool, AccountPoolMembership

    # 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
    from app.domains.supply.provider_catalog import ProviderModel, ProviderAccountModel

    # 复用真实实现 app.domains.supply.model_identity，避免在本模块复制其规则
    from app.domains.supply.model_identity import binding_endpoint_identity

    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 fixture 场景数据
        fixture = collection_fixture(database)
        # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 (engine, sessions) 场景数据
        engine, sessions = async_database(database)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 provider 场景数据
                provider = Provider(
                    enterprise_id=7102,
                    scope="enterprise",
                    scope_key="enterprise:7102",
                    code="other",
                    name="Other tenant",
                    api_base_url="http://127.0.0.1:18082/v1",
                    provider_type="openai",
                )
                # 通过 db.add 维护 test_two_active_tenants_same_alias_settle_distinct_collection_prices 的阶段集合，使后续成员处理基于最新状态
                db.add(provider)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 account 场景数据
                account = ProviderAccount(
                    enterprise_id=7102,
                    scope="enterprise",
                    scope_key="enterprise:7102",
                    provider_id=provider.id,
                    provider_scope_key=provider.scope_key,
                    account_label="other-account",
                    availability_mode="unlimited",
                    auth_scheme="none",
                    unknown_usage_policy_version="unknown-v1",
                    manual_status="enabled",
                    max_concurrency=1,
                )
                # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 pool 场景数据
                pool = AccountPool(
                    enterprise_id=7102,
                    scope="enterprise",
                    scope_key="enterprise:7102",
                    provider_id=provider.id,
                    provider_scope_key=provider.scope_key,
                    code="other",
                    name="Other",
                )
                # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 model 场景数据
                model = ProviderModel(provider_id=provider.id, model_name="astra")
                # 调用 db.add_all 完成 test_two_active_tenants_same_alias_settle_distinct_collection_prices 此阶段的边界操作
                db.add_all([account, pool, model])
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 binding 场景数据
                binding = ProviderAccountModel(
                    enterprise_id=7102,
                    provider_id=provider.id,
                    provider_account_id=account.id,
                    provider_model_id=model.id,
                    remote_model_id="astra",
                    endpoint_identity=binding_endpoint_identity(account, provider),
                    is_active=True,
                    discovery_status="available",
                    discovery_evidence={"kind": "controlled_mock"},
                )
                # 通过 db.add 维护 test_two_active_tenants_same_alias_settle_distinct_collection_prices 的阶段集合，使后续成员处理基于最新状态
                db.add(binding)
                # 通过 db.add 维护 test_two_active_tenants_same_alias_settle_distinct_collection_prices 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    AccountPoolMembership(
                        enterprise_id=7102,
                        scope="enterprise",
                        scope_key="enterprise:7102",
                        provider_id=provider.id,
                        pool_id=pool.id,
                        account_id=account.id,
                        enabled=True,
                    )
                )
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 targets 场景数据
                targets = [
                    (7101, fixture.provider, fixture.accounts[0], fixture.pools[0], fixture.bindings[0], "2"),
                    (7102, provider, account, pool, binding, "5"),
                ]
                # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 ids 场景数据
                ids = {}
                # 逐轮处理 targets，使 test_two_active_tenants_same_alias_settle_distinct_collection_prices 按声明的范围推进
                for owner, p, a, g, b, price in targets:
                    # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 row 场景数据
                    row = await CollectionService(db).save(
                        owner,
                        owner,
                        CollectionWrite(
                            display_name="Same logical name",
                            aliases=["shared-model"],
                            source_binding_ids=[b.id],
                            currency="CNY",
                            prices={"input_tokens": {"price": price, "unit_size": "1000000"}},
                            enable=True,
                            route_targets=[{"provider_id": p.id, "pool_id": g.id}],
                        ),
                    )
                    # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 ids[owner] 场景数据
                    ids[owner] = row.id
                # 核对 ids 满足 two_active_tenants_same_alias_settle_distinct_collection_prices 的预期契约
                assert ids[7101] != ids[7102]
            # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 quotes 场景数据
            quotes = {}
            # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 quantities 场景数据
            quantities = NormalizedQuantitySnapshot(input_tokens=200, output_tokens=0, cache_read_tokens=800)
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 at 捕获时间基准，后续时间比较复用这一时点
                at = datetime.now(UTC)
                # 逐轮处理 targets，使 test_two_active_tenants_same_alias_settle_distinct_collection_prices 按声明的范围推进
                for owner, p, a, g, b, price in targets:
                    # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 matches 场景数据
                    matches = await SqlAlchemyRateCatalogSource(db, owner).find_aliases(
                        "shared-model", "openai_chat", at
                    )
                    # 核对 matches[索引].collection_id、len、matches、ids、owner 满足 two_active_tenants_same_alias_settle_distin…
                    assert len(matches) == 1 and matches[0].collection_id == ids[owner]
                    # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 quote 场景数据
                    quote = await GatewayAttemptPricingService(db).prepare(
                        enterprise_id=owner,
                        provider_id=p.id,
                        provider_account_id=a.id,
                        provider_model_id=b.provider_model_id,
                        collection_id=ids[owner],
                        service_tier="default",
                        estimated_quantities=quantities,
                        governance_mode="payg",
                        governance_exemption_reason=None,
                        governance_exemption_approved_by_user_id=None,
                        governance_exemption_approved_at=None,
                        at=at,
                    )
                    # 为 two_active_tenants_same_alias_settle_distinct_collection_prices 准备 quotes[owner] 场景数据
                    quotes[owner] = FrozenAttemptPricing.from_snapshot(quote.to_snapshot())
            # 逐轮处理 此处限定的输入，使 test_two_active_tenants_same_alias_settle_distinct_collection_prices 按声明的范围推进
            for owner, expected in [(7101, "0.0004"), (7102, "0.001")]:
                # 保留 actual 的实际执行结果，供 two_active_tenants_same_alias_settle_distinct_collection_prices 核对行为
                actual = quotes[owner].value_actual(
                    quantities, evidence={"source": "controlled_mock"}, occurred_at=datetime.now(UTC)
                )
                # 核对 actual.quota_eq_amount、Decimal、expected 满足 two_active_tenants_same_alias_settle_distinct_collectio…
                assert actual.quota_eq_amount == Decimal(expected)
                # 核对 actual.collection_id、ids、owner 满足 two_active_tenants_same_alias_settle_distinct_collection_prices …
                assert actual.collection_id == ids[owner]
                # 核对 actual.rule.enterprise_id、owner 满足 two_active_tenants_same_alias_settle_distinct_collection_prices…
                assert actual.rule.enterprise_id == owner
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_two_active_tenants_same_alias_settle_distinct_collection_prices 结束后继续占用该资源
            await engine.dispose()
