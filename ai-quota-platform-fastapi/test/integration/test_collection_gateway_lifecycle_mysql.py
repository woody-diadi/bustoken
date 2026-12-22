"""Real key authentication, admission, Redis leases and MySQL accounting with controlled HTTP."""

# 装配 UTC, datetime, timedelta 依赖，使 test_collection_gateway_lifecycle_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_collection_gateway_lifecycle_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_collection_gateway_lifecycle_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_collection_gateway_lifecycle_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 uuid4 依赖，使 test_collection_gateway_lifecycle_mysql 使用标准接口完成其职责
from uuid import uuid4

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_collection_gateway_lifecycle_mysql 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.asyncio import Redis

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.gateway_admission，避免在本模块复制其规则
from app.domains.accounting.gateway_admission import ProductionGatewayAdmission

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateMachine

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollectionSource

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpUpstream

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import AccessKey, QuotaCycle

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services.user_request_limiter，避免在本模块复制其规则
from app.domains.platform.services.user_request_limiter import UserRequestLimiter

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import AccessKeyAuthenticator, AccessKeyKeyring, CredentialMaterial, ScopeResolver

# 复用真实实现 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, AccountPoolMembership, Provider, ProviderAccount, RoutingPolicy

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.support.component_licensing，避免在本模块复制其规则
from test.support.component_licensing import install_component_license

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema

# 复用真实实现 test.support.payg，避免在本模块复制其规则
from test.support.payg import publish_fixture_payg

# 复用真实实现 test.support.redis_server，避免在本模块复制其规则
from test.support.redis_server import owned_redis

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer


# 定义函数 settlement_schema，封装此处处理步骤
@pytest.fixture
def settlement_schema():
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


# 定义函数 lifecycle_redis，封装此处处理步骤
@pytest.fixture
def lifecycle_redis():
    # 把资源使用限定在 owned_redis() 内，退出时交还上下文管理器收尾
    with owned_redis() as server:
        # 向调用方逐项交付 server
        yield server


# 验证 real_key_to_collection_settlement_and_replay 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "edit_after_admission,pool_algorithm",
    [
        (False, "priority"),
        (True, "weighted"),
        ("cross_provider", "least_connections"),
        ("revoke_before_fence", "priority"),
        ("expire_before_fence", "priority"),
        ("default_key_quota", "smart"),
        ("default_cross_provider", "weighted"),
    ],
)
async def test_real_key_to_collection_settlement_and_replay(
    settlement_schema, lifecycle_redis, issuer, monkeypatch, edit_after_admission, pool_algorithm
):

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway_admission as admission_module

    # 为 real_key_to_collection_settlement_and_replay 准备 content_validation 场景数据
    content_validation = AsyncMock(wraps=admission_module.validate_content)
    # 为 real_key_to_collection_settlement_and_replay 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(admission_module, "validate_content", content_validation)
    # 为 real_key_to_collection_settlement_and_replay 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 real_key_to_collection_settlement_and_replay 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 real_key_to_collection_settlement_and_replay 准备 redis 场景数据
    redis = Redis(
        host="127.0.0.1",
        port=lifecycle_redis.port,
        password=lifecycle_redis.password,
        db=0,
        decode_responses=False,
    )
    # 为 real_key_to_collection_settlement_and_replay 准备 keyring 场景数据
    keyring = AccessKeyKeyring({"test": b"test-only-collection-pepper-key-32"}, active_key_id="test")
    # 为 real_key_to_collection_settlement_and_replay 准备 raw_key 场景数据
    raw_key = "collection-test-" + uuid4().hex
    # 为 now 捕获时间基准，后续时间比较复用这一时点
    now = datetime.now(UTC)
    # 为 real_key_to_collection_settlement_and_replay 准备 limiter 场景数据
    limiter = UserRequestLimiter(redis)
    # 为 real_key_to_collection_settlement_and_replay 准备 admission 场景数据
    admission = ProductionGatewayAdmission(
        sessions,
        common={
            "access_keys": AccessKeyAuthenticator(keyring),
            "scope_resolver": ScopeResolver(),
            "user_request_limiter": limiter,
        },
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 publish_fixture_payg 完成 test_real_key_to_collection_settlement_and_replay 此阶段的边界操作
            await publish_fixture_payg(db)
            # 为 real_key_to_collection_settlement_and_replay 准备 user 场景数据
            user = await db.get(User, 100)
            # 为 real_key_to_collection_settlement_and_replay 准备 user.is_active 场景数据
            user.is_active = True
            # 为 real_key_to_collection_settlement_and_replay 准备 user.role 场景数据
            user.role = "employee"
            # 为 real_key_to_collection_settlement_and_replay 准备 key 场景数据
            key = await db.get(AccessKey, 40)
            # 为 real_key_to_collection_settlement_and_replay 准备 key.key_prefix 场景数据
            key.key_prefix = raw_key[:16]
            # 为 real_key_to_collection_settlement_and_replay 准备 key.key_hash 场景数据
            key.key_hash = keyring.digest(raw_key, key_id="test")
            # 为 real_key_to_collection_settlement_and_replay 准备 key.pepper_key_id 场景数据
            key.pepper_key_id = "test"
            # 为 real_key_to_collection_settlement_and_replay 准备 key.hash_version 场景数据
            key.hash_version = 1
            # 为 real_key_to_collection_settlement_and_replay 准备 key.status 场景数据
            key.status = "active"
            # 为 real_key_to_collection_settlement_and_replay 准备 key.allowed_client_types 场景数据
            key.allowed_client_types = ["openai_chat"]
            # 为 real_key_to_collection_settlement_and_replay 准备 key.claimed_at 场景数据
            key.claimed_at = now.replace(tzinfo=None)
            # 为 real_key_to_collection_settlement_and_replay 准备 provider 场景数据
            provider = await db.get(Provider, 1001)
            # 为 real_key_to_collection_settlement_and_replay 准备 provider.status 场景数据
            provider.status = "active"
            # 为 real_key_to_collection_settlement_and_replay 准备 account 场景数据
            account = await db.get(ProviderAccount, 3101)
            # 为 real_key_to_collection_settlement_and_replay 准备 account.manual_status 场景数据
            account.manual_status = "enabled"
            # 为 real_key_to_collection_settlement_and_replay 准备 account.availability_mode 场景数据
            account.availability_mode = "unlimited"
            # 为 real_key_to_collection_settlement_and_replay 准备 account.base_url 场景数据
            account.base_url = "http://127.0.0.1:18081/v1"
            # 为 real_key_to_collection_settlement_and_replay 准备 pool 场景数据
            pool = await db.get(AccountPool, 3001)
            # 为 real_key_to_collection_settlement_and_replay 准备 pool.status 场景数据
            pool.status = "active"
            # 为 real_key_to_collection_settlement_and_replay 准备 pool.routing_policy 场景数据
            pool.routing_policy = pool_algorithm
            # 为 real_key_to_collection_settlement_and_replay 准备 membership 场景数据
            membership = await db.get(AccountPoolMembership, 3201)
            # 为 real_key_to_collection_settlement_and_replay 准备 membership.enabled 场景数据
            membership.enabled = True
            # 为 real_key_to_collection_settlement_and_replay 准备 binding 场景数据
            binding = await db.get(ProviderAccountModel, 3111)
            # 为 real_key_to_collection_settlement_and_replay 准备 binding.is_active 场景数据
            binding.is_active = True
            # 为 real_key_to_collection_settlement_and_replay 准备 binding.is_manually_disabled 场景数据
            binding.is_manually_disabled = False
            # 为 real_key_to_collection_settlement_and_replay 准备 binding.discovery_status 场景数据
            binding.discovery_status = "available"
            # 为 real_key_to_collection_settlement_and_replay 准备 binding.endpoint_identity 场景数据
            binding.endpoint_identity = binding_endpoint_identity(account, provider)
            # 为 real_key_to_collection_settlement_and_replay 准备 source 场景数据
            source = await db.get(ModelCollectionSource, 3121)
            # 为 real_key_to_collection_settlement_and_replay 准备 source.endpoint_identity 场景数据
            source.endpoint_identity = binding.endpoint_identity
            # 为 real_key_to_collection_settlement_and_replay 准备 policy 场景数据
            policy = await db.get(RoutingPolicy, 3311)
            # 为 real_key_to_collection_settlement_and_replay 准备 policy.condition_type 场景数据
            policy.condition_type = "default"
            # 为 real_key_to_collection_settlement_and_replay 准备 cycle 场景数据
            cycle = await db.get(QuotaCycle, 4201)
            # 为 real_key_to_collection_settlement_and_replay 准备 cycle.period_start 场景数据
            cycle.period_start = (now - timedelta(days=1)).replace(tzinfo=None)
            # 为 real_key_to_collection_settlement_and_replay 准备 cycle.period_end 场景数据
            cycle.period_end = (now + timedelta(days=30)).replace(tzinfo=None)
        # 等待 install_component_license 完成 test_real_key_to_collection_settlement_and_replay 此阶段的边界操作
        await install_component_license(sessions, issuer, monkeypatch, components=())
        # 为 real_key_to_collection_settlement_and_replay 准备 second 场景数据
        second = None
        # 依据 edit_after_admission 区分处理路径，保证 test_real_key_to_collection_settlement_and_replay 只执行适用分支
        if edit_after_admission in {"cross_provider", "default_cross_provider"}:

            # 复用真实实现 app.domains.accounting.collections，避免在本模块复制其规则
            from app.domains.accounting.collections import CollectionService, CollectionWrite

            # 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
            from app.domains.accounting.rate_models import ModelCollection

            # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
            from app.domains.supply.models import ProviderUsageCapPolicy, ProviderUsageCapPolicyLine

            # 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
            from app.domains.supply.provider_caps import ProviderCapLine, policy_checksum

            # 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
            from app.domains.supply.provider_catalog import ProviderModel

            # 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
            from test.integration.test_statement_settlement_mysql import clone

            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 real_key_to_collection_settlement_and_replay 准备 provider2 场景数据
                provider2 = clone(
                    await db.get(Provider, 1001),
                    code="controlled-second-provider",
                    name="Controlled second provider",
                    api_base_url="http://127.0.0.1:18082/v1",
                )
                # 通过 db.add 维护 test_real_key_to_collection_settlement_and_replay 的阶段集合，使后续成员处理基于最新状态
                db.add(provider2)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 real_key_to_collection_settlement_and_replay 准备 account2 场景数据
                account2 = clone(
                    await db.get(ProviderAccount, 3101),
                    provider_id=provider2.id,
                    base_url=provider2.api_base_url,
                    account_label="second-account",
                )
                # 为 real_key_to_collection_settlement_and_replay 准备 pool2 场景数据
                pool2 = clone(
                    await db.get(AccountPool, 3001), provider_id=provider2.id, code="second-pool", name="Second pool"
                )
                # 为 real_key_to_collection_settlement_and_replay 准备 model2 场景数据
                model2 = ProviderModel(provider_id=provider2.id, model_name="different-remote-name")
                # 调用 db.add_all 完成 test_real_key_to_collection_settlement_and_replay 此阶段的边界操作
                db.add_all([account2, pool2, model2])
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 real_key_to_collection_settlement_and_replay 准备 binding2 场景数据
                binding2 = ProviderAccountModel(
                    enterprise_id=1,
                    provider_id=provider2.id,
                    provider_account_id=account2.id,
                    provider_model_id=model2.id,
                    remote_model_id="different-remote-name",
                    is_active=True,
                    is_manually_disabled=False,
                    discovery_status="available",
                    endpoint_identity=binding_endpoint_identity(account2, provider2),
                )
                # 通过 db.add 维护 test_real_key_to_collection_settlement_and_replay 的阶段集合，使后续成员处理基于最新状态
                db.add(binding2)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 通过 db.add 维护 test_real_key_to_collection_settlement_and_replay 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    AccountPoolMembership(
                        enterprise_id=1,
                        scope="enterprise",
                        scope_key="enterprise:1",
                        provider_id=provider2.id,
                        pool_id=pool2.id,
                        account_id=account2.id,
                        enabled=True,
                    )
                )
                # 为 real_key_to_collection_settlement_and_replay 准备 collection 场景数据
                collection = await db.get(ModelCollection, 10001)
                # 等待 CollectionService(…).save 完成 test_real_key_to_collection_settlement_and_replay 此阶段的边界操作
                await CollectionService(db).save(
                    1,
                    101,
                    CollectionWrite(
                        expected_version=collection.version,
                        aliases=["deepseek-chat"],
                        source_binding_ids=[3111, binding2.id],
                        prices={
                            "input_tokens": {"price": "0.4", "unit_size": "1000000"},
                            "output_tokens": {"price": "1.6", "unit_size": "1000000"},
                        },
                        route_targets=[
                            {"provider_id": 1001, "pool_id": 3001, "priority": 200},
                            {"provider_id": provider2.id, "pool_id": pool2.id, "priority": 100},
                        ],
                        enable=True,
                    ),
                    10001,
                )
                # 为 real_key_to_collection_settlement_and_replay 准备 line 场景数据
                line = await db.get(ProviderUsageCapPolicyLine, 4311)
                # 为 line.ratio 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
                line.ratio = Decimal("0.500000000000")
                # 通过 db.add 维护 test_real_key_to_collection_settlement_and_replay 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    ProviderUsageCapPolicyLine(
                        enterprise_id=1, policy_id=4301, provider_id=provider2.id, ratio=Decimal("0.500000000000")
                    )
                )
                # 为 real_key_to_collection_settlement_and_replay 准备 cap 场景数据
                cap = await db.get(ProviderUsageCapPolicy, 4301)
                # 为 real_key_to_collection_settlement_and_replay 准备 cap.checksum 场景数据
                cap.checksum = policy_checksum(
                    (
                        ProviderCapLine(1001, Decimal("0.500000000000")),
                        ProviderCapLine(provider2.id, Decimal("0.500000000000")),
                    )
                )
                # 为 real_key_to_collection_settlement_and_replay 准备 old_cycle 场景数据
                old_cycle = await db.get(QuotaCycle, 4201)
                # 为 real_key_to_collection_settlement_and_replay 准备 new_cycle 场景数据
                new_cycle = clone(
                    old_cycle,
                    cycle_key="collection-cross-provider",
                    reservation_liability_quota_eq=Decimal("0"),
                    period_start=(now - timedelta(hours=1)).replace(tzinfo=None),
                    status="active",
                )
                # 为 real_key_to_collection_settlement_and_replay 准备 old_cycle.status 场景数据
                old_cycle.status = "closed"
                # 为 real_key_to_collection_settlement_and_replay 准备 old_cycle.period_end 场景数据
                old_cycle.period_end = (now - timedelta(hours=2)).replace(tzinfo=None)
                # 通过 db.add 维护 test_real_key_to_collection_settlement_and_replay 的阶段集合，使后续成员处理基于最新状态
                db.add(new_cycle)
                # 为 real_key_to_collection_settlement_and_replay 准备 second 场景数据
                second = (provider2.id, account2.id, pool2.id, binding2.id)
        # 为 real_key_to_collection_settlement_and_replay 准备 default_cap 场景数据
        default_cap = edit_after_admission in {"default_key_quota", "default_cross_provider"}
        # 依据 default_cap 区分处理路径，保证 test_real_key_to_collection_settlement_and_replay 只执行适用分支
        if default_cap:

            # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
            from app.domains.supply.models import (
                ProviderUsageCapPolicy,
                ProviderUsageCapPolicyLine,
                ProviderUsageCapProjection,
                ProviderUsageCapReservation,
            )

            # This fresh isolated scenario has never configured supplier allocation; only inert demo fixture rows are removed.
            async with sessions.begin() as db:
                # 逐轮处理 ProviderUsageCapProjection、ProviderUsageCapReservation、Provid…，使 test_real_key_to_collection_set…
                for model in (
                    ProviderUsageCapProjection,
                    ProviderUsageCapReservation,
                    ProviderUsageCapPolicyLine,
                    ProviderUsageCapPolicy,
                ):
                    # 等待 db.execute 完成 test_real_key_to_collection_settlement_and_replay 此阶段的边界操作
                    await db.execute(delete(model))
        # 为 real_key_to_collection_settlement_and_replay 准备 calls 场景数据
        calls = []

        # 定义异步函数 upstream，接收 request
        async def upstream(request):

            # 装配 json 依赖，使 upstream 使用标准接口完成其职责
            import json

            # 通过 calls.append 维护 upstream 的阶段集合，使后续成员处理基于最新状态
            calls.append(json.loads(request.content))
            # 用 second、len、calls 守住此处前置约束，不满足合法路径时立即拒绝继续
            if second and len(calls) == 1:
                # 终止 upstream 此条失败路径，将异常交给调用方决定后续处理
                raise httpx.ConnectError("controlled pre-send connection refusal", request=request)
            # 将 httpx.Response 交还调用方，作为 upstream 的处理结果
            return httpx.Response(
                200,
                json={
                    "id": "controlled-response",
                    "model": "provider-unrelated-name",
                    "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                    "usage": {
                        "prompt_tokens": 1000,
                        "completion_tokens": 10,
                        "prompt_tokens_details": {"cached_tokens": 800},
                    },
                },
            )

        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.MockTransport(u… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            # 为 real_key_to_collection_settlement_and_replay 准备 adapter 场景数据
            adapter = ProductionHttpUpstream(
                sessions, SimpleNamespace(material=AsyncMock(return_value=CredentialMaterial({}, {}))), client=client
            )
            # 为 real_key_to_collection_settlement_and_replay 准备 lifecycle 场景数据
            lifecycle = SqlAlchemyGatewayLifecycle(sessions, redis=redis)
            # 为 real_key_to_collection_settlement_and_replay 准备 machine 场景数据
            machine = GatewayStateMachine(lifecycle, adapter)
            # 为 real_key_to_collection_settlement_and_replay 准备 body 场景数据
            body = {
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": "controlled test"}],
                "max_tokens": 20,
            }
            # 为 real_key_to_collection_settlement_and_replay 准备 receipt 场景数据
            receipt = await admission(
                raw_key=raw_key,
                body=body,
                protocol="openai_chat",
                idempotency_key=f"collection-lifecycle-{edit_after_admission}",
                client_ip="127.0.0.1",
                stream=False,
            )
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 为 real_key_to_collection_settlement_and_replay 准备 (request, replayed) 场景数据
                request, replayed = await machine.admit(receipt.command)
                # 核对 replayed 满足 real_key_to_collection_settlement_and_replay 的预期契约
                assert not replayed
                # 依据 edit_after_admission 区分处理路径，保证 test_real_key_to_collection_settlement_and_replay 只执行适用分支
                if edit_after_admission is True:

                    # 复用真实实现 app.domains.accounting.collections，避免在本模块复制其规则
                    from app.domains.accounting.collections import CollectionService, CollectionWrite

                    # 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
                    from app.domains.accounting.rate_models import ModelCollection

                    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                    async with sessions.begin() as db:
                        # 为 real_key_to_collection_settlement_and_replay 准备 collection 场景数据
                        collection = await db.get(ModelCollection, 10001)
                        # 等待 CollectionService(…).save 完成 test_real_key_to_collection_settlement_and_replay 此阶段的边界操作
                        await CollectionService(db).save(
                            1,
                            101,
                            CollectionWrite(
                                expected_version=collection.version,
                                aliases=["renamed-after-admission"],
                                prices={
                                    "input_tokens": {"price": "999", "unit_size": "1000000"},
                                    "output_tokens": {"price": "999", "unit_size": "1000000"},
                                },
                                enable=True,
                            ),
                            10001,
                        )
                # 依据 edit_after_admission 区分处理路径，保证 test_real_key_to_collection_settlement_and_replay 只执行适用分支
                if edit_after_admission in {"revoke_before_fence", "expire_before_fence"}:
                    from app.domains.accounting.models import GatewayRequest
                    from app.domains.governance.models import QuotaReservation
                    from app.domains.supply.models import AccountLease, ProviderUsageCapReservation

                    expired = edit_after_admission == "expire_before_fence"
                    failure = "quota_cycle_unavailable" if expired else "collection_source_revoked"

                    # 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
                    from app.domains.accounting.gateway_runtime import GatewayStateError

                    # 为 real_key_to_collection_settlement_and_replay 准备 original_fence 场景数据
                    original_fence = lifecycle.mark_dispatching

                    # 定义异步函数 revoke_then_fence，封装此处处理步骤
                    async def revoke_then_fence(*args, **kwargs):
                        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                        async with sessions.begin() as db:
                            # 为 revoke_then_fence 准备 prepared 场景数据
                            prepared = await db.scalar(
                                select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id)
                            )
                            # 为 revoke_then_fence 准备 source 场景数据
                            if expired:
                                hold = await db.get(QuotaReservation, prepared.quota_reservation_id)
                                current = await db.get(QuotaCycle, hold.quota_cycle_id)
                                current.period_end = (now - timedelta(seconds=1)).replace(tzinfo=None)
                            else:
                                source = await db.get(ModelCollectionSource, prepared.collection_source_id)
                                source.status = "disabled"
                        # 将 original_fence、args、kwargs 交还调用方，作为 revoke_then_fence 的处理结果
                        return await original_fence(*args, **kwargs)

                    # 为 real_key_to_collection_settlement_and_replay 替换此处依赖，使测试输入和外部副作用可控
                    monkeypatch.setattr(lifecycle, "mark_dispatching", revoke_then_fence)
                    # 核对此路径按约定抛出异常，避免把无错误返回误判为 real_key_to_collection_settlement_and_replay 通过
                    with pytest.raises(GatewayStateError, match=failure):
                        # 等待 machine.dispatch_attempt 完成 test_real_key_to_collection_settlement_and_replay 此阶段的边界操作
                        await machine.dispatch_attempt(
                            request,
                            attempt_no=1,
                            outbound_body=receipt.outbound_body,
                            protocol="openai_chat",
                            final_attempt=True,
                        )
                    # 核对 calls 满足 real_key_to_collection_settlement_and_replay 的预期契约
                    assert calls == []
                    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                    async with sessions() as db:
                        # 为 real_key_to_collection_settlement_and_replay 准备 prepared 场景数据
                        prepared = await db.scalar(
                            select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id)
                        )
                        # 核对 prepared.status、prepared.may_have_consumed 满足 real_key_to_collection_settlement_and_replay…
                        assert prepared.status == "cancelled" and not prepared.may_have_consumed
                        assert prepared.error_code == failure
                        owner = await db.scalar(
                            select(GatewayRequest).where(GatewayRequest.request_id == request.request_id)
                        )
                        assert owner.status == "released" and owner.failure_code == failure
                        hold = await db.get(QuotaReservation, prepared.quota_reservation_id)
                        assert hold.status == "released" and hold.remaining_reserved_quota_eq == 0
                        cap = await db.scalar(
                            select(ProviderUsageCapReservation).where(
                                ProviderUsageCapReservation.request_id == request.request_id
                            )
                        )
                        assert cap.status == "released"
                        lease = await db.scalar(
                            select(AccountLease).where(AccountLease.request_id == request.request_id)
                        )
                        assert lease.released_at is not None
                    # 在 test_real_key_to_collection_settlement_and_replay 此路径结束处理，避免落入后续不适用的操作
                    return
                # 保留 result 的实际执行结果，供 real_key_to_collection_settlement_and_replay 核对行为
                result = await machine.dispatch_attempt(
                    request,
                    attempt_no=1,
                    outbound_body=receipt.outbound_body,
                    protocol="openai_chat",
                    final_attempt=not bool(second),
                )
                # 依据 second 区分处理路径，保证 test_real_key_to_collection_settlement_and_replay 只执行适用分支
                if second:
                    # 核对 result.attempt.status.value 满足 real_key_to_collection_settlement_and_replay 的预期契约
                    assert result.attempt.status.value == "failed_pre_first_byte"
                    # 核对 len、result.request.admission_context.routing_candidat… 满足 real_key_to_collection_settlement_an…
                    assert len(result.request.admission_context.routing_candidate_snapshot["candidates"]) == 2, (
                        result.request.admission_context.routing_candidate_snapshot
                    )
                    # 保留 result 的实际执行结果，供 real_key_to_collection_settlement_and_replay 核对行为
                    result = await machine.dispatch_attempt(
                        result.request,
                        attempt_no=2,
                        outbound_body=receipt.outbound_body,
                        protocol="openai_chat",
                        final_attempt=True,
                    )
                # 核对 result.evidence.status_code 满足 real_key_to_collection_settlement_and_replay 的预期契约
                assert result.evidence.status_code == 200
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 等待 limiter.release 完成 test_real_key_to_collection_settlement_and_replay 此阶段的边界操作
                await limiter.release(receipt.user_limit_lease)
            # 核对 calls 满足 real_key_to_collection_settlement_and_replay 的预期契约
            assert calls[0]["model"] == "deepseek-chat"
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 real_key_to_collection_settlement_and_replay 准备 fact 场景数据
                fact = await db.scalar(select(UsageRecord).where(UsageRecord.request_id == request.request_id))
                # 为 real_key_to_collection_settlement_and_replay 准备 attempts 场景数据
                attempts = list(
                    (
                        await db.scalars(
                            select(ProviderAttempt)
                            .where(ProviderAttempt.request_id == request.request_id)
                            .order_by(ProviderAttempt.attempt_no)
                        )
                    ).all()
                )
                # 为 real_key_to_collection_settlement_and_replay 准备 attempt 场景数据
                attempt = attempts[-1]
                # 核对 fact.requested_collection_id 满足 real_key_to_collection_settlement_and_replay 的预期契约
                assert fact.requested_collection_id == 10001
                # 核对 attempt.pricing_snapshot、default_cap 满足 real_key_to_collection_settlement_and_replay 的预期契约
                assert attempt.pricing_snapshot["provider_cap_mode"] == (
                    "default_key_quota" if default_cap else "configured"
                )
                # 依据 default_cap 区分处理路径，保证 test_real_key_to_collection_settlement_and_replay 只执行适用分支
                if default_cap:

                    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
                    from app.domains.supply.models import ProviderUsageCapReservation

                    # 为 real_key_to_collection_settlement_and_replay 准备 default_rows 场景数据
                    default_rows = list(
                        (
                            await db.scalars(
                                select(ProviderUsageCapReservation).where(
                                    ProviderUsageCapReservation.request_id == request.request_id
                                )
                            )
                        ).all()
                    )
                    # 核对 default_rows、all、row、row.policy_mode、row.policy_id 满足 real_key_to_collection_settlement_and_re…
                    assert default_rows and all(
                        row.policy_mode == "default_key_quota"
                        and row.policy_id is None
                        and row.policy_checksum is None
                        and row.ratio_snapshot == 1
                        for row in default_rows
                    )

                # 核对 fact.provider_id、fact.provider_account_id、attempt.provider_id、at… 满足 real_key_to_collection_settle…
                assert (fact.provider_id, fact.provider_account_id) == (attempt.provider_id, attempt.account_id)
                # 核对 fact.target_pool_id、attempt.target_pool_id、second 满足 real_key_to_collection_settlement_and_replay …
                assert fact.target_pool_id == attempt.target_pool_id == (second[2] if second else 3001)
                # 核对 fact.account_model_binding_id、second 满足 real_key_to_collection_settlement_and_replay 的预期契约
                assert fact.account_model_binding_id == (second[3] if second else 3111)
                # 核对 fact.remote_model_id、second 满足 real_key_to_collection_settlement_and_replay 的预期契约
                assert fact.remote_model_id == ("different-remote-name" if second else "deepseek-chat")
                # 依据 second 区分处理路径，保证 test_real_key_to_collection_settlement_and_replay 只执行适用分支
                if second:
                    # 核对 a.provider_id、a.account_id、attempts、second 满足 real_key_to_collection_settlement_and_replay 的预期…
                    assert [(a.provider_id, a.account_id) for a in attempts] == [(1001, 3101), second[:2]]

                    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
                    from app.domains.supply.models import ProviderUsageCapReservation

                    # 为 real_key_to_collection_settlement_and_replay 准备 caps 场景数据
                    caps = list(
                        (
                            await db.scalars(
                                select(ProviderUsageCapReservation)
                                .where(ProviderUsageCapReservation.request_id == request.request_id)
                                .order_by(ProviderUsageCapReservation.attempt_no)
                            )
                        ).all()
                    )
                    # 核对 cap.provider_id、caps、second 满足 real_key_to_collection_settlement_and_replay 的预期契约
                    assert [cap.provider_id for cap in caps] == [1001, second[0]]
                    # 核对 caps[索引].status、caps[索引].settled_quota_eq、caps 满足 real_key_to_collection_settlement_and_replay…
                    assert caps[0].status == "released" and caps[0].settled_quota_eq == 0
                    # 核对 caps[索引].status、caps[索引].settled_quota_eq、fact.quota_eq_amount、c… 满足 real_key_to_collection_se…
                    assert caps[1].status == "settled" and caps[1].settled_quota_eq == fact.quota_eq_amount

                # 核对 fact.input_tokens、fact.cache_read_tokens 满足 real_key_to_collection_settlement_and_replay 的预期契约
                assert fact.input_tokens == 200 and fact.cache_read_tokens == 800
                # 核对 fact.quota_eq_amount、Decimal 满足 real_key_to_collection_settlement_and_replay 的预期契约
                assert Decimal(0) < fact.quota_eq_amount < Decimal("0.01"), (
                    "settlement must use admitted prices despite publication"
                )
            # 为 real_key_to_collection_settlement_and_replay 准备 replay 场景数据
            replay = await admission(
                raw_key=raw_key,
                body=body,
                protocol="openai_chat",
                idempotency_key=f"collection-lifecycle-{edit_after_admission}",
                client_ip="127.0.0.1",
                stream=False,
            )
            # 等待 limiter.release 完成 test_real_key_to_collection_settlement_and_replay 此阶段的边界操作
            await limiter.release(replay.user_limit_lease)
            # 核对 replay.replay_request.request_id、request.request_id 满足 real_key_to_collection_settlement_and_replay 的预…
            assert replay.replay_request.request_id == request.request_id
            # 核对 len、calls、second 满足 real_key_to_collection_settlement_and_replay 的预期契约
            assert len(calls) == (2 if second else 1)
            # 核对 content_validation.await_count 满足 real_key_to_collection_settlement_and_replay 的预期契约
            assert content_validation.await_count == 1, "idempotent replay must not consume safety inference"

            # 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
            from app.domains.accounting.gateway import GatewayError

            # 核对此路径按约定抛出异常，避免把无错误返回误判为 real_key_to_collection_settlement_and_replay 通过
            with pytest.raises(GatewayError, match="idempotency_payload_conflict"):
                # 等待 admission 完成 test_real_key_to_collection_settlement_and_replay 此阶段的边界操作
                await admission(
                    raw_key=raw_key,
                    body={**body, "messages": [{"role": "user", "content": "changed"}]},
                    protocol="openai_chat",
                    idempotency_key=f"collection-lifecycle-{edit_after_admission}",
                    client_ip="127.0.0.1",
                    stream=False,
                )
            # 核对 content_validation.await_count 满足 real_key_to_collection_settlement_and_replay 的预期契约
            assert content_validation.await_count == 1

    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 redis.aclose 的资源收尾，避免 test_real_key_to_collection_settlement_and_replay 结束后继续占用该资源
        await redis.aclose()
        # 完成 engine.dispose 的资源收尾，避免 test_real_key_to_collection_settlement_and_replay 结束后继续占用该资源
        await engine.dispose()
