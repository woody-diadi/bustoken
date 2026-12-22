"""Production SQL admission/freeze/selection/accounting against an owned loopback cache.

Requires the existing guarded temporary MySQL schema fixture and private Redis.
Only test credential material is substituted; database lifecycle and HTTP binding are real.
"""

# 装配 replace 依赖，使 test_cache_ab_mysql 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime, timedelta 依赖，使 test_cache_ab_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_cache_ab_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 test_cache_ab_mysql 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_cache_ab_mysql 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_cache_ab_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 uuid4 依赖，使 test_cache_ab_mysql 使用标准接口完成其职责
from uuid import uuid4

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_cache_ab_mysql 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.asyncio import Redis

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.api，避免在本模块复制其规则
from app.domains.accounting.api import _usage_payload, gateway_request_detail

# 复用真实实现 app.domains.accounting.cache_observation，避免在本模块复制其规则
from app.domains.accounting.cache_observation import cache_observation

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateError, GatewayStateMachine, request_payload_hash

# 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import ModelPriceService, PriceImport, PriceImportTarget

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.accounting.pricing_models，避免在本模块复制其规则
from app.domains.accounting.pricing_models import QuotaEqPricingRuleVersion

# 复用真实实现 app.domains.accounting.pricing_service，避免在本模块复制其规则
from app.domains.accounting.pricing_service import GovernancePricingAdminService

# 复用真实实现 app.domains.accounting.response_affinity，避免在本模块复制其规则
from app.domains.accounting.response_affinity import continuation_route

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpUpstream, protocol_endpoint

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaCycle

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, AccountPoolMembership, Provider, ProviderAccount, StickyBinding

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_gateway_admission_deadlock_mysql，避免在本模块复制其规则
from test.integration.test_gateway_admission_deadlock_mysql import admission_command

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema

# 复用真实实现 test.support.prompt_cache_upstream，避免在本模块复制其规则
from test.support.prompt_cache_upstream import PromptCacheProvider, loopback_provider

# 复用真实实现 test.support.redis_server，避免在本模块复制其规则
from test.support.redis_server import owned_redis

# 复用真实实现 tools.cache_ab_probe，避免在本模块复制其规则
from tools.cache_ab_probe import payload


# 为 cache_ab_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


# 定义 LocalCredential，集中描述该类型的数据与行为
class LocalCredential:
    # 定义异步函数 material，接收 self, session, account, provider, enterprise_id
    async def material(self, session, *, account, provider, enterprise_id):
        # 核对 enterprise_id、account.enterprise_id 满足 material 的预期契约
        assert enterprise_id == account.enterprise_id == 1
        # 核对 provider.api_base_url.startswith 满足 material 的预期契约
        assert provider.api_base_url.startswith("http://127.0.0.1:")
        # 将 SimpleNamespace、account.id 交还调用方，作为 material 的处理结果
        return SimpleNamespace(headers={"authorization": f"Bearer account-{account.id}"}, query={})


# 定义函数 cache_ab_schema，封装此处处理步骤
@pytest.fixture
def cache_ab_schema():
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


# 验证 sql_admission_freeze_sticky_cache_accounting_and_scope 场景，使用独立测试输入和断言
@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses"])
async def test_sql_admission_freeze_sticky_cache_accounting_and_scope(cache_ab_schema, protocol):
    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 engine 场景数据
    engine = _engine(cache_ab_schema)
    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 upstream 场景数据
    upstream = PromptCacheProvider()
    # 为 now 捕获时间基准，后续时间比较复用这一时点
    now = datetime.now(UTC)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 loopback_provider(upstream), owned_redis() 内，退出时交还上下文管理器收尾
        with loopback_provider(upstream) as origin, owned_redis() as server:
            # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 redis 场景数据
            redis = Redis(host="127.0.0.1", port=server.port, password=server.password)
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                async with sessions.begin() as db:
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 service 场景数据
                    service = ModelPriceService(db)
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 added 场景数据
                    added = await service.import_prices(1, PriceImport.model_validate({"preview": False,
                        "expected_target": PriceImportTarget.from_catalog(await service.current(1)),
                        "document": {
                        "format_version": 1, "models": [{"model": "deepseek-chat", "prices": {
                            "input_tokens": {"price": "0.4", "unit_size": "1000000"},
                            "output_tokens": {"price": "1.6", "unit_size": "1000000"},
                            "cache_read_tokens": {"price": "0.1", "unit_size": "1000000"}}, "currency": "CNY"}]}}))
                    # 等待 service.publish 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段的边界操作
                    await service.publish(1, added["catalog_id"], 100)
                    # 等待 GovernancePricingAdminService(…).publish 完成 test_sql_admission_freeze_sticky_cache_accounting_…
                    await GovernancePricingAdminService(db).publish(await db.get(QuotaEqPricingRuleVersion, 20601), publisher_user_id=100, published_at=now)
                    # 等待 db.execute 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段的边界操作
                    await db.execute(update(Provider).where(Provider.id == 1001).values(status="active", api_base_url=origin, adapter_config={"protocol_headers": {"openai_beta": ["probe-beta"], "session": True, "conversation": True}}))
                    # 等待 db.execute 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段的边界操作
                    await db.execute(update(ProviderAccount).where(ProviderAccount.id == 3101).values(manual_status="enabled", availability_mode="unlimited", base_url=None, auth_scheme="none", credential_id=None))
                    # 等待 db.execute 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段的边界操作
                    await db.execute(update(ProviderModel).where(ProviderModel.id == 11001).values(is_active=True, availability_status="available"))
                    # 等待 db.execute 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段的边界操作
                    await db.execute(update(ProviderAccountModel).where(ProviderAccountModel.id == 3111).values(is_active=True, is_manually_disabled=False, discovery_status="available"))

                    # 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
                    from app.domains.accounting.rate_models import ModelCollectionSource

                    # 复用真实实现 app.domains.supply.model_identity，避免在本模块复制其规则
                    from app.domains.supply.model_identity import binding_endpoint_identity
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 account 场景数据
                    account = await db.get(ProviderAccount,3101,populate_existing=True)
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 provider 场景数据
                    provider = await db.get(Provider,1001,populate_existing=True)
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 identity 场景数据
                    identity = binding_endpoint_identity(account,provider)
                    # 等待 db.execute 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段的边界操作
                    await db.execute(update(ProviderAccountModel).where(ProviderAccountModel.id == 3111).values(endpoint_identity=identity))
                    # 等待 db.execute 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段的边界操作
                    await db.execute(update(ModelCollectionSource).where(ModelCollectionSource.account_model_binding_id == 3111).values(endpoint_identity=identity))
                    # 等待 db.execute 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段的边界操作
                    await db.execute(update(AccountPool).where(AccountPool.id == 3001).values(status="active"))
                    # 等待 db.execute 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段的边界操作
                    await db.execute(update(AccountPoolMembership).where(AccountPoolMembership.id == 3201).values(enabled=True))
                    # 等待 db.execute 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段的边界操作
                    await db.execute(update(QuotaCycle).where(QuotaCycle.id == 4201).values(period_start=now - timedelta(days=1), period_end=now + timedelta(days=1)))
                # 定义函数 cache_command，接收 key
                def cache_command(key):
                    # 为 cache_command 准备 base 场景数据
                    base = admission_command(key)
                    # 按此处筛选与映射规则准备 candidates，限定后续处理的数据范围
                    candidates=[{**item,"endpoint_identity":identity,"collection_version":1,"protocol":protocol}
                                for item in base.context.routing_candidate_snapshot["candidates"]]
                    # 为 cache_command 准备 route 场景数据
                    route={"enterprise_id":1,"collection_id":10001,"policy_id":3311,"policy_revision":1,
                           "candidates":candidates,"candidate_checksum":hashlib.sha256(json.dumps(candidates,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
                    # 将 replace、base、base.context、route 交还调用方，作为 cache_command 的处理结果
                    return replace(base,context=replace(base.context,routing_candidate_snapshot=route))
                # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 lifecycle 场景数据
                lifecycle = SqlAlchemyGatewayLifecycle(sessions, redis=redis)
                # 把资源使用限定在 httpx.AsyncClient(trust_env=False) 内，退出时交还上下文管理器收尾
                async with httpx.AsyncClient(trust_env=False) as client:
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 machine 场景数据
                    machine = GatewayStateMachine(lifecycle, ProductionHttpUpstream(sessions, LocalCredential(), client=client))
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 body 场景数据
                    body = {**payload(protocol, "sql-proxy-prefix"), "model": "deepseek-chat"}
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 states 场景数据
                    states = []
                    # 逐轮处理 range，使 test_sql_admission_freeze_sticky_cache_accounting_and_scope 按声明的范围推进
                    for turn in range(2):
                        # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 base 场景数据
                        base = cache_command("cache-sql-" + uuid4().hex)
                        # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 route 场景数据
                        route = {**base.context.routing_candidate_snapshot, "target_pool_id": 3001,
                                 "target_pool_scope_key": "enterprise:1", "sticky_key_hash": "ab" * 32,
                                 "client_protocol_headers": {"openai-beta": "probe-beta"}}
                        # 依据 protocol、turn 区分处理路径，保证 test_sql_admission_freeze_sticky_cache_accounting_and_scope 只执行适用分支
                        if protocol == "openai_responses" and turn == 1:
                            # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 previous 场景数据
                            previous = states[0].evidence.payload["id"]
                            # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 body 场景数据
                            body = {**body, "previous_response_id": previous}
                            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                            async with sessions() as db:
                                # 保留 route['response_continuation'] 的实际执行结果，供 sql_admission_freeze_sticky_cache_account…
                                route["response_continuation"] = await continuation_route(db, enterprise_id=1, access_key_id=40, previous_response_id=previous)
                                # 核对 route 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                                assert route["response_continuation"]["provider_account_id"] == 3101
                                # 核对 continuation_route、db、previous 满足 sql_admission_freeze_sticky_cache_accounting_and…
                                assert await continuation_route(db, enterprise_id=1, access_key_id=99999, previous_response_id=previous) is None
                        # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 cmd 场景数据
                        cmd = replace(base, protocol=protocol, stream=False, identity=replace(base.identity, client_type=protocol, payload_hash=request_payload_hash(body)),
                                      context=replace(base.context, routing_candidate_snapshot=route))
                        # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 (request, replayed) 场景数据
                        request, replayed = await machine.admit(cmd)
                        # 核对 replayed 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                        assert not replayed
                        # Publication after admission cannot alter this request's frozen quote.
                        if turn == 1:
                            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                            async with sessions.begin() as db:
                                # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 service 场景数据
                                service = ModelPriceService(db)
                                # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 changed 场景数据
                                changed = await service.import_prices(1, PriceImport.model_validate({"preview": False,
                                    "expected_target": PriceImportTarget.from_catalog(await service.current(1)),
                                    "document": {
                                    "format_version": 1, "models": [{"model": "deepseek-chat", "currency": "CNY", "prices": {
                                        "input_tokens": {"price": "4", "unit_size": "1000000"}}}]}}))
                                # 等待 service.publish 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段…
                                await service.publish(1, changed["catalog_id"], 100)
                        # 保留 result 的实际执行结果，供 sql_admission_freeze_sticky_cache_accounting_and_scope 核对行为
                        result = await machine.dispatch_attempt(request, attempt_no=1, outbound_body=body,
                                                                protocol=protocol, final_attempt=True)
                        # 核对 result.evidence.status_code 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                        assert result.evidence.status_code == 200
                        # 通过 states.append 维护 test_sql_admission_freeze_sticky_cache_accounting_and_scope 的阶段集合，使后续成员处理…
                        states.append(result)
                        # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 (replay, replayed) 场景数据
                        replay, replayed = await machine.admit(cmd)
                        # 核对 replayed、replay.request_id、request.request_id 满足 sql_admission_freeze_sticky_cache_account…
                        assert replayed and replay.request_id == request.request_id
                    # A uses a symmetric independent prefix so neither arm prewarms the other.
                    direct = {**payload(protocol, "sql-direct-prefix"), "model": "deepseek-chat"}
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 direct_reads 场景数据
                    direct_reads = []
                    # 逐轮处理 range，使 test_sql_admission_freeze_sticky_cache_accounting_and_scope 按声明的范围推进
                    for _ in range(2):
                        # 保留 response 的实际执行结果，供 sql_admission_freeze_sticky_cache_accounting_and_scope 核对行为
                        response = await client.post(protocol_endpoint(origin, protocol), json=direct,
                                                     headers={"authorization": "Bearer account-3101"})
                        # 通过 direct_reads.append 维护 test_sql_admission_freeze_sticky_cache_accounting_and_scope 的阶段集合，使…
                        direct_reads.append(response.json()["usage"]["input_tokens_details" if protocol == "openai_responses" else "prompt_tokens_details"]["cached_tokens"])
                    # 核对 direct_reads 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert direct_reads == [0, 96]
                    # 依据 protocol 区分处理路径，保证 test_sql_admission_freeze_sticky_cache_accounting_and_scope 只执行适用分支
                    if protocol == "openai_responses":
                        # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 no_store 场景数据
                        no_store = {**payload(protocol, "not-stored"), "model": "deepseek-chat", "store": False}
                        # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 base 场景数据
                        base = cache_command("cache-no-store-" + uuid4().hex)
                        # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 cmd 场景数据
                        cmd = replace(base, protocol=protocol, stream=False,
                            identity=replace(base.identity, client_type=protocol, payload_hash=request_payload_hash(no_store)))
                        # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 (request, _) 场景数据
                        request, _ = await machine.admit(cmd)
                        # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 unsaved 场景数据
                        unsaved = await machine.dispatch_attempt(request, attempt_no=1, outbound_body=no_store, protocol=protocol, final_attempt=True)
                        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                        async with sessions() as db:
                            # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 row 场景数据
                            row = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
                            # 核对 row.upstream_response_id 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期…
                            assert row.upstream_response_id is None
                            # 核对 continuation_route、db、unsaved.evidence.payload 满足 sql_admission_freeze_sticky_cache_ac…
                            assert await continuation_route(db, enterprise_id=1, access_key_id=40, previous_response_id=unsaved.evidence.payload["id"]) is None
                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as db:
                    # 按此处筛选与映射规则准备 request_ids，限定后续处理的数据范围
                    request_ids = [state.request.request_id for state in states]
                    # 按查询约定提取 attempts，让后续逻辑区分空结果和实际记录
                    attempts = (await db.scalars(select(ProviderAttempt).where(ProviderAttempt.request_id.in_(request_ids)).order_by(ProviderAttempt.id))).all()
                    # 按查询约定提取 usage，让后续逻辑区分空结果和实际记录
                    usage = (await db.scalars(select(UsageRecord).where(UsageRecord.request_id.in_(request_ids)).order_by(UsageRecord.id))).all()
                    # 核对 len、attempts、usage 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert len(attempts) == len(usage) == 2
                    # 核对 row.account_id、attempts 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert [row.account_id for row in attempts] == [3101, 3101]
                    # 核对 attempts[索引].pricing_snapshot、protocol、attempts 满足 sql_admission_freeze_sticky_cache_accountin…
                    assert attempts[1].pricing_snapshot["routing_diagnostic"]["reason"] == ("response_continuation" if protocol == "openai_responses" else "affinity_retained")
                    # 核对 direct_reads、row、usage、cache_observation、row.raw_usage_snapshot 满足 sql_admission_freeze_sticky…
                    assert [cache_observation(row.raw_usage_snapshot, quality=row.usage_quality)["cache_read_tokens"] for row in usage] == direct_reads

                    # 复用真实实现 app.domains.supply.stickiness，避免在本模块复制其规则
                    from app.domains.supply.stickiness import StickyRoute
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 sticky 场景数据
                    sticky = StickyRoute.from_snapshot(states[1].request.admission_context.routing_candidate_snapshot,pool_id=3001)
                    # 核对 sticky 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert sticky is not None
                    # 核对 db.scalar、select(…).where、StickyBinding.sticky_key_hash、sticky.k… 满足 sql_admission_freeze_stic…
                    assert await db.scalar(select(StickyBinding.account_id).where(StickyBinding.sticky_key_hash == sticky.key_hash)) == 3101
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 frozen 场景数据
                    frozen = FrozenAttemptPricing.from_snapshot(attempts[1].pricing_snapshot)
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 rate 场景数据
                    rate = next(line for line in frozen.rule.rate_lines if line.usage_dimension == "input_tokens")
                    # 核对 rate.native_unit_rate、Decimal 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert rate.native_unit_rate == Decimal("0.4")
                    # 核对 usage[索引].quota_eq_amount、usage 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert usage[1].quota_eq_amount < usage[0].quota_eq_amount
                    # 核对 upstream.seen 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert upstream.seen[0]["headers"]["openai-beta"] == "probe-beta"
                    # 核对 upstream.seen 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert upstream.seen[0]["headers"]["session_id"] == "bustoken-" + "ab" * 32
                    # 核对 upstream.seen 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert "openai-organization" not in upstream.seen[0]["headers"]
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 public 场景数据
                    public = _usage_payload(usage[1], SimpleNamespace(role="employee"))
                    # 核对 public.get 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert public.get("provider_account_id") is None
                    # 核对 public 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert public["cache_observation"]["read_ratio"] == .75
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 http_request 场景数据
                    http_request = Request({"type": "http", "method": "GET", "path": "/offline-audit", "headers": []})
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 employee 场景数据
                    employee = SimpleNamespace(role="employee", id=100, enterprise_id=1, department_id=10)
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 detail 场景数据
                    detail = await gateway_request_detail(request_ids[1], http_request, None, db, employee)
                    # 核对 detail.status_code 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert detail.status_code == 200
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 detail_data 场景数据
                    detail_data = json.loads(detail.body)["data"]
                    # 核对 detail_data 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert detail_data["cache_summary"] is detail_data["routing_diagnostics"] is None
                    # 核对 detail_data[索引][索引].get、detail_data 满足 sql_admission_freeze_sticky_cache_accounting_and_scope …
                    assert detail_data["attempts"][0].get("account_id") is None
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 stranger 场景数据
                    stranger = SimpleNamespace(role="employee", id=99999, enterprise_id=1, department_id=10)
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 denied 场景数据
                    denied = await gateway_request_detail(request_ids[1], http_request, None, db, stranger)
                    # 核对 denied.status_code 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                    assert denied.status_code == 404
                # Disable the only bound account: production selection must fail before HTTP.
                async with sessions.begin() as db:
                    # 等待 db.execute 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope 此阶段的边界操作
                    await db.execute(update(ProviderAccount).where(ProviderAccount.id == 3101).values(manual_status="disabled"))
                    # 为 sql_admission_freeze_sticky_cache_accounting_and_scope 准备 row 场景数据
                    row = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == states[1].request.request_id))
                    # 核对此路径按约定抛出异常，避免把无错误返回误判为 sql_admission_freeze_sticky_cache_accounting_and_scope 通过
                    with pytest.raises(GatewayStateError, match=r"no_schedulable_account|response_route_unavailable"):
                        # 等待 lifecycle._select_candidate 完成 test_sql_admission_freeze_sticky_cache_accounting_and_scope…
                        await lifecycle._select_candidate(db, row, 1, at=datetime.now(UTC))
                # 核对 len、upstream.seen、protocol 满足 sql_admission_freeze_sticky_cache_accounting_and_scope 的预期契约
                assert len(upstream.seen) == (5 if protocol == "openai_responses" else 4)
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 完成 redis.aclose 的资源收尾，避免 test_sql_admission_freeze_sticky_cache_accounting_and_scope 结束后继续占用该资源
                await redis.aclose()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_sql_admission_freeze_sticky_cache_accounting_and_scope 结束后继续占用该资源
        await engine.dispose()
