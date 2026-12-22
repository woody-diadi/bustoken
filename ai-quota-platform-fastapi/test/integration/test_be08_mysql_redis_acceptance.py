"""BE-08 acceptance against disposable real MySQL and local Redis."""

# 模块说明：实现 test_be08_mysql_redis_acceptance 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_be08_mysql_redis_acceptance 使用标准接口完成其职责
import asyncio

# 日期与时间差统一使用 UTC，折算发布的先后由明确时点决定。
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_be08_mysql_redis_acceptance 使用标准接口完成其职责
from decimal import Decimal

# 装配 uuid 依赖，使 test_be08_mysql_redis_acceptance 使用标准接口完成其职责
import uuid

# 装配 pytest 依赖，使 test_be08_mysql_redis_acceptance 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.asyncio import Redis

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, func, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import SettlementInstruction, payload_hash

# 复用真实实现 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    QuotaBalanceProjection,
    QuotaReservation,
    QuotaReservationEvent,
    QuotaTransaction,
)

# 复用真实实现 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountLease,
    AccountWindowReservation,
    ProviderUsageCapProjection,
    ProviderUsageCapReservation,
)

# 复用真实实现 app.domains.supply.provider_cap_repository，避免在本模块复制其规则
from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository

# 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import (
    ProviderCapExceededError,
    ProviderCapReservationService,
    ReserveProviderCapCommand,
)

# 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import AcquireAccountLeaseCommand

# 复用真实实现 app.domains.supply.scheduler_runtime.leases，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.leases import (
    AccountLeaseManager,
    SqlAlchemyAccountLeaseRepository,
)

# 复用真实实现 app.domains.supply.scheduler_runtime.redis_account_slots，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.redis_account_slots import (
    RedisAccountLeaseSlotBackend,
)

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


# 准备 ENTERPRISE_ID，作为当前流程的中间状态或输出数据。
ENTERPRISE_ID = 1
# 准备 ACCESS_KEY_ID，作为当前流程的中间状态或输出数据。
ACCESS_KEY_ID = 40
# 准备 QUOTA_CYCLE_ID，作为当前流程的中间状态或输出数据。
QUOTA_CYCLE_ID = 4201
# 准备 PROVIDER_ID，作为当前流程的中间状态或输出数据。
PROVIDER_ID = 1001
# 准备 PROVIDER_ACCOUNT_ID，作为当前流程的中间状态或输出数据。
PROVIDER_ACCOUNT_ID = 3101
# 准备 DEMO_REQUEST_ID，作为当前流程的中间状态或输出数据。
DEMO_REQUEST_ID = "demo-request-0001"
# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 6, 1, 5, tzinfo=UTC)


# 业务意图：Install and clean an independently owned temporary release schema.
@pytest.fixture(scope="module")
def be08_schema():
    """Install and clean an independently owned temporary release schema."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with temporary_acceptance_schema() as schema:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield schema


# 业务意图：为测试场景构造 方法 _engine 所需的输入、状态或替身。
def _engine(schema: str):
    """为测试场景构造 方法 _engine 所需的输入、状态或替身。"""
    # 调用 create 获取 url，供后续业务分支继续处理。
    url = URL.create(
        "mysql+aiomysql",
        username=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        database=schema,
        query={"charset": "utf8mb4"},
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return create_async_engine(url, pool_pre_ping=True)


# 业务意图：为测试场景构造 方法 _clone 所需的输入、状态或替身。
def _clone(row, **changes):
    """为测试场景构造 方法 _clone 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {column.key: getattr(row, column.key) for column in type(row).__table__.columns if column.key != "id"}
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return type(row)(**values)


# 业务意图：Exercise the real administrative writes and frozen conversion provenance.
@pytest.mark.asyncio
async def test_original_currency_and_admission_conversion_persist_in_mysql(be08_schema):
    """Original prices remain unchanged when central conversion is republished."""

    # 通过生产原价服务和冻结契约验证折算变更，避免手写金额快照掩盖错误。
    from app.domains.accounting.contracts import NormalizedQuantitySnapshot

    # 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
    from app.domains.accounting.gateway_pricing import FrozenAttemptPricing

    # 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
    from app.domains.accounting.model_prices import ModelPriceService, PriceImport, PriceImportTarget

    # 复用真实实现 app.domains.accounting.valuation_service，避免在本模块复制其规则
    from app.domains.accounting.valuation_service import QuotaEqValuationService

    # 复用真实实现 test.integration.test_payg_original_prices_mysql，避免在本模块复制其规则
    from test.integration.test_payg_original_prices_mysql import frozen

    # 复用真实实现 test.support.payg，避免在本模块复制其规则
    from test.support.payg import publish_fixture_payg

    # 为 original_currency_and_admission_conversion_persist_in_mysql 准备 engine 场景数据
    engine = _engine(be08_schema)
    # 为 original_currency_and_admission_conversion_persist_in_mysql 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 先发布可计费模型和供应商倍率，在同一隔离事务中设置首个折算版本。
        async with sessions.begin() as db:
            # 等待 publish_fixture_payg 完成 test_original_currency_and_admission_conversion_persist_in_mysql 此阶段的边界操作
            await publish_fixture_payg(db)
            # 为 at 捕获时间基准，后续时间比较复用这一时点
            at = datetime.now(UTC)
            # 为 original_currency_and_admission_conversion_persist_in_mysql 准备 conversion 场景数据
            conversion = QuotaEqValuationService(db)
            # 等待 conversion.publish_rate 完成 test_original_currency_and_admission_conversion_persist_in_mysql 此阶段的边界操作
            await conversion.publish_rate(source_currency="USD", rate="7.2", effective_from=at,
                                          source_reference="fixture", user_id=100)
            # 导入 USD 原价后发布目录，模型原始价格不预先换算成 QUOTA-EQ。
            service = ModelPriceService(db)
            # 保留 result 的实际执行结果，供 original_currency_and_admission_conversion_persist_in_mysql 核对行为
            result = await service.import_prices(1, PriceImport.model_validate({"preview": False,
                "expected_target": PriceImportTarget.from_catalog(await service.current(1)),
                "document": {"format_version": 1, "models": [{"model": "deepseek-chat", "currency": "USD",
                    "prices": {"input_tokens": {"price": "2", "unit_size": "1000000"},
                               "output_tokens": {"price": "8", "unit_size": "1000000"},
                               **{dimension: {"price": "0", "unit_size": "1"} for dimension in (
                                   "cache_read_tokens", "cache_creation_tokens", "reasoning_tokens", "image", "audio_second",
                               )}}}]}}))
            # 等待 service.publish 完成 test_original_currency_and_admission_conversion_persist_in_mysql 此阶段的边界操作
            await service.publish(1, result["catalog_id"], 100)
            # 冻结旧折算报价后再发布新折算率，形成同原价不同准入版本的对照。
            old = await frozen(db, datetime.now(UTC))
            # 核对 old.quota_eq_amount、Decimal 满足 original_currency_and_admission_conversion_persist_in_mysql 的预期契约
            assert old.quota_eq_amount == Decimal("0.000864")
            # 等待 conversion.publish_rate 完成 test_original_currency_and_admission_conversion_persist_in_mysql 此阶段的边界操作
            await conversion.publish_rate(source_currency="USD", rate="9", effective_from=at + timedelta(seconds=1),
                                          source_reference="fixture-next", user_id=100)
        # 独立会话在新生效时点准入，金额及折算版本身份必须一起变化。
        async with sessions() as db:
            # 为 original_currency_and_admission_conversion_persist_in_mysql 准备 later 场景数据
            later = await frozen(db, at + timedelta(seconds=2))
            # 核对 later.quota_eq_amount、Decimal 满足 original_currency_and_admission_conversion_persist_in_mysql 的预期契约
            assert later.quota_eq_amount == Decimal("0.00108")
            # 核对 later.rule.catalog_snapshot、old.rule.catalog_snapshot 满足 original_currency_and_admission_conversion_pe…
            assert later.rule.catalog_snapshot["conversion_version_id"] != old.rule.catalog_snapshot["conversion_version_id"]
            # 折算调价不得反写模型原币种价格，数据库行仍保留 USD 的 2 与 8。
            prices = await ModelPriceService(db).rates(result["catalog_id"])
            # 核对 row.currency、prices 满足 original_currency_and_admission_conversion_persist_in_mysql 的预期契约
            assert {row.currency for row in prices} == {"USD"}
            # 核对 row.price_amount、prices、Decimal 满足 original_currency_and_admission_conversion_persist_in_mysql 的预期契约
            assert {row.price_amount for row in prices} == {Decimal(0), Decimal(2), Decimal(8)}
        # 旧快照 JSON 恢复后按实际用量结算，完成时间不能触发重新折算。
        restored = FrozenAttemptPricing.from_json(old.to_json())
        # 核对 restored.value_actual(…).quota_eq_amount、old.quota_eq_amount、res… 满足 original_currency_and_admission_conve…
        assert restored.value_actual(NormalizedQuantitySnapshot(100,50), evidence={}, occurred_at=at + timedelta(days=1)).quota_eq_amount == old.quota_eq_amount
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_original_currency_and_admission_conversion_persist_in_mysql 结束后继续占用该资源
        await engine.dispose()


# 真实 MySQL 集成覆盖通用配置绑定、加密凭据、并发采集与原值读取。
@pytest.mark.asyncio
async def test_opencode_go_enterprise_query_binding_and_raw_read_api(be08_schema, monkeypatch):
    """Use generic enterprise query endpoints for Go without any plugin route."""

    # 装配 SimpleNamespace 依赖，使 test_opencode_go_enterprise_query_binding_and_raw_read_api 使用标准接口完成其职责
    from types import SimpleNamespace

    # 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
    from fastapi import FastAPI

    # 依赖 httpx 的正式接口处理上游 HTTP 交互
    import httpx

    # 复用真实实现 app.core.database，避免在本模块复制其规则
    from app.core.database import get_db

    # 复用真实实现 app.core.deps，避免在本模块复制其规则
    from app.core.deps import get_current_user

    # 复用真实实现 app.domains.credentials，避免在本模块复制其规则
    from app.domains.credentials import CredentialSecretEnvelope

    # 复用真实实现 app.domains.credentials.contracts，避免在本模块复制其规则
    from app.domains.credentials.contracts import HMACSHA256Fingerprinter

    # 复用真实实现 app.domains.credentials.fakes，避免在本模块复制其规则
    from app.domains.credentials.fakes import FakeKeyProvider

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import provider_credentials

    # 复用真实实现 app.domains.supply.api，避免在本模块复制其规则
    from app.domains.supply.api import router as supply_router

    # 复用真实实现 app.domains.supply.enterprise_initialization，避免在本模块复制其规则
    from app.domains.supply.enterprise_initialization import ensure_builtin_quota_source

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import Provider, ProviderAccount, ProviderQuotaSource

    # 复用真实实现 app.domains.supply.provider_registry，避免在本模块复制其规则
    from app.domains.supply.provider_registry import BUILTIN_PROVIDER_REGISTRY

    # 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
    from app.domains.supply.quota_runtime import worker

    # 复用真实实现 app.domains.supply.quota_runtime.fakes，避免在本模块复制其规则
    from app.domains.supply.quota_runtime.fakes import FakeQuotaTransport, fake_quota_response

    # 复用真实实现 app.domains.supply.quota_runtime.source，避免在本模块复制其规则
    from app.domains.supply.quota_runtime.source import QuotaSourceValidator

    # 只使用本测试专用库、临时加密 key 和假 HTTP，不访问真实供应商。
    engine = _engine(be08_schema)
    # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 key_provider 场景数据
    key_provider = FakeKeyProvider({"test": bytes(range(32))}, active_key_id="test")
    # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 fingerprinter 场景数据
    fingerprinter = HMACSHA256Fingerprinter({"test": bytes(range(32, 64))}, active_key_id="test")
    # 为 opencode_go_enterprise_query_binding_and_raw_read_api 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(provider_credentials, "_credential_key_provider", lambda: key_provider)
    # 为 opencode_go_enterprise_query_binding_and_raw_read_api 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(provider_credentials, "_fingerprint_keyring", lambda: fingerprinter)
    # 为 opencode_go_enterprise_query_binding_and_raw_read_api 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(worker, "async_session", sessions)
    # 为 opencode_go_enterprise_query_binding_and_raw_read_api 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(worker, "_source_validator", lambda _: QuotaSourceValidator())
    # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 fixture_key 场景数据
    fixture_key = "test-only-not-a-real-go-key"
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 template 场景数据
            template = await db.scalar(select(Provider).where(Provider.code == "opencode-go"))
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 provider 场景数据
            provider = _clone(
                template,
                enterprise_id=1,
                scope="enterprise",
                scope_key="enterprise:1",
                code="go-query-test",
                name="Go query test",
            )
            # 通过 db.add 维护 test_opencode_go_enterprise_query_binding_and_raw_read_api 的阶段集合，使后续成员处理基于最新状态
            db.add(provider)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 credential_id 场景数据
            credential_id = await provider_credentials.create_api_key_credential(
                db,
                enterprise_id=1,
                provider_id=provider.id,
                label="query-test",
                secret=fixture_key,
                parameter_name="Authorization",
                placement="header",
                value_prefix="Bearer ",
            )
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 account 场景数据
            account = ProviderAccount(
                enterprise_id=1,
                scope="enterprise",
                scope_key="enterprise:1",
                provider_id=provider.id,
                provider_scope_key=provider.scope_key,
                account_label="Go query test",
                availability_mode="quota_windows",
                auth_scheme="api_key",
                credential_id=credential_id,
                manual_status="enabled",
                unknown_usage_policy_version="unknown-usage-v1",
            )
            # 通过 db.add 维护 test_opencode_go_enterprise_query_binding_and_raw_read_api 的阶段集合，使后续成员处理基于最新状态
            db.add(account)
            # 等待 ensure_builtin_quota_source 完成 test_opencode_go_enterprise_query_binding_and_raw_read_api 此阶段的边界操作
            await ensure_builtin_quota_source(db, provider, BUILTIN_PROVIDER_REGISTRY["opencode_go"])
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 source 场景数据
            source = await db.scalar(select(ProviderQuotaSource).where(ProviderQuotaSource.provider_id == provider.id))
            # 启用测试夹具模拟已通过试连的企业配置；真实 API 另有验证门禁测试。
            source.verified_at = datetime.now(UTC).replace(tzinfo=None)
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 (source.verification_status, source.enabled) 场…
            source.verification_status, source.enabled = "verified", True
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 (account_id, source_id) 场景数据
            account_id, source_id = account.id, source.id

        # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 app 场景数据
        app = FastAPI()

        # Use the same domain-error handler as the real application for tenant rejection responses.
        from app.core.exceptions import supply_api_error_handler

        # 复用真实实现 app.domains.supply.api_support，避免在本模块复制其规则
        from app.domains.supply.api_support import SupplyApiError

        # 调用 app.add_exception_handler 完成 test_opencode_go_enterprise_query_binding_and_raw_read_api 此阶段的边界操作
        app.add_exception_handler(SupplyApiError, supply_api_error_handler)
        # 调用 app.include_router 完成 test_opencode_go_enterprise_query_binding_and_raw_read_api 此阶段的边界操作
        app.include_router(supply_router)
        # 为 test_opencode_go_enterprise_query_binding_and_raw_read_api 绑定 app.dependency_overrides[get_current_user] 回调…
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            role="enterprise_owner", enterprise_id=1, id=1
        )

        # 定义异步函数 db_dependency，封装此处处理步骤
        async def db_dependency():
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 向调用方逐项交付 db
                yield db

        # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 app.dependency_overrides[get_db] 场景数据
        app.dependency_overrides[get_db] = db_dependency
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 endpoint 场景数据
            endpoint = f"/api/v1/provider-accounts/{account_id}"
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 bound 场景数据
            bound = await client.put(endpoint + "/quota-source", json={"quota_source_id": source_id})
            # 核对 bound.status_code 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert bound.status_code == 200, bound.text
            # 核对 fixture_key、bound.text 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert fixture_key not in bound.text
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 pending 场景数据
            pending = await client.get(endpoint + "/quota-detail")
            # 核对 pending.status_code、pending.json 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert pending.status_code == 200 and pending.json()["data"]["windows"] == []
            # 核对 Await.status_code、client.get、endpoint 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert (await client.get(endpoint + "/quota-detail?enterprise_id=2")).status_code == 403
            # 配置删除必须先解绑，即使请求与采集都来自相同企业也不允许悬挂引用。
            assert (await client.delete(f"/api/v1/provider-quota-sources/{source_id}")).status_code == 409
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 stored 场景数据
                stored = await db.get(ProviderAccount, account_id)
                # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 headers 场景数据
                headers = await provider_credentials.provider_account_headers(db, stored)
                # 核对 headers、fixture_key 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
                assert headers["Authorization"] == "Bearer " + fixture_key
                # 按查询约定提取 envelopes，让后续逻辑区分空结果和实际记录
                envelopes = (
                    await db.scalars(
                        select(CredentialSecretEnvelope).where(CredentialSecretEnvelope.scope_key == "enterprise:1")
                    )
                ).all()
                # 核对 all、value.ciphertext、envelopes、fixture_key.encode 满足 opencode_go_enterprise_query_binding_and_raw_…
                assert all(fixture_key.encode() not in value.ciphertext for value in envelopes)

            # 为 now 捕获时间基准，后续时间比较复用这一时点
            now = datetime.now(UTC)
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 payload 场景数据
            payload = {
                "usage": {
                    name: {"status": "ok", "percent": percent, "resetsAt": (now + timedelta(hours=hours)).isoformat()}
                    for name, percent, hours in [("rolling", 0.5, 3), ("weekly", 50, 24), ("monthly", 75, 240)]
                }
            }
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 transport 场景数据
            transport = FakeQuotaTransport([fake_quota_response(payload, observed_at=now)])
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(worker, "_transport", lambda: transport)

            # 定义异步函数 poll，封装此处处理步骤
            async def poll():
                # 将 worker._fetch_account_quota、account_id 交还调用方，作为 poll 的处理结果
                return await worker._fetch_account_quota(
                    account_id=account_id,
                    enterprise_id=1,
                    scope_key="enterprise:1",
                    reason="scheduled",
                    allow_unverified=False,
                    lease_owner=None,
                )

            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 concurrent 场景数据
            concurrent = await asyncio.gather(poll(), poll(), return_exceptions=True)
            # 核对 sum、isinstance、item、worker.DurableQuotaObservation、concurrent 满足 opencode_go_enterprise_query_binding_…
            assert sum(isinstance(item, worker.DurableQuotaObservation) for item in concurrent) == 1, concurrent
            # 核对 len、transport.calls 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert len(transport.calls) == 1
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 snapshot 场景数据
            snapshot = (await client.get(endpoint + "/quota-detail")).json()["data"]
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 rolling 场景数据
            rolling = next(row for row in snapshot["windows"] if row["window_type"] == "five_hour")
            # 核对 Decimal、rolling 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert Decimal(rolling["attributes"]["reported_percent"]) == Decimal("0.5")
            # 核对 rolling 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert rolling["remaining_value"] is None and rolling["used_value"] is None
            # 核对 rolling 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert "window_start" not in rolling["attributes"]
            # 人工刷新复用 in-flight；完成后再次点击仍可以立即发起查询。
            manual = FakeQuotaTransport([fake_quota_response(payload, observed_at=datetime.now(UTC))])
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(worker, "_transport", lambda: manual)
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 refreshed 场景数据
            refreshed = await asyncio.gather(
                client.post(endpoint + "/quota/refresh"), client.post(endpoint + "/quota/refresh")
            )
            # 核对 all、response.status_code、refreshed 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert all(response.status_code == 200 for response in refreshed), [r.text for r in refreshed]
            # 核对 len、manual.calls 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert len(manual.calls) == 1
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 opencode_go_enterprise_query_binding_and_raw_read_api 通过
            with pytest.raises(worker.AccountQuotaRuntimeError, match="quota_source_poll_throttled"):
                # 等待 poll 完成 test_opencode_go_enterprise_query_binding_and_raw_read_api 此阶段的边界操作
                await poll()
            # 失败保留上次观测，错误由 poll_state 暴露，不能把失败当成零额度。
            denied = FakeQuotaTransport([fake_quota_response({}, status_code=401, observed_at=datetime.now(UTC))])
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(worker, "_transport", lambda: denied)
            # 等待 client.post 完成 test_opencode_go_enterprise_query_binding_and_raw_read_api 此阶段的边界操作
            await client.post(endpoint + "/quota/refresh")
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 failed 场景数据
            failed = (await client.get(endpoint + "/quota-detail")).json()["data"]
            # 核对 failed 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert failed["poll_state"]["last_error_code"]
            # 核对 len、failed 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert len(failed["windows"]) == 3
            # 核对 fixture_key、str、failed 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert fixture_key not in str(failed)
            # 最后通过通用解绑接口解除引用，再执行真实删除。
            unbound = await client.put(endpoint + "/quota-source", json={"quota_source_id": None})
            # 核对 unbound.status_code 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert unbound.status_code == 200
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 deleted 场景数据
            deleted = await client.delete(f"/api/v1/provider-quota-sources/{source_id}")
            # 核对 deleted.status_code 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert deleted.status_code == 200, deleted.text

            # 企业配置可复用并修改模板；并发切换默认项后仍应恰有一个默认配置。
            from app.domains.supply import api as supply_api

            # 复用真实实现 app.domains.supply.quota_runtime.fakes，避免在本模块复制其规则
            from app.domains.supply.quota_runtime.fakes import StaticHostResolver

            # 复用真实实现 app.domains.supply.quota_runtime.presets，避免在本模块复制其规则
            from app.domains.supply.quota_runtime.presets import quota_source_preset

            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(
                supply_api,
                "_quota_source_validator",
                lambda: QuotaSourceValidator(StaticHostResolver({"opencode.ai": ("93.184.216.34",)})),
            )
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 definition 场景数据
            definition = quota_source_preset("opencode_go_usage")
            # 通过 definition.update 维护 test_opencode_go_enterprise_query_binding_and_raw_read_api 的阶段集合，使后续成员处理基于最新状态
            definition.update(provider_id=provider.id, enterprise_id=1, scope="enterprise", is_default=True)
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 definition['mapping']['five_hour.field_request…
            definition["mapping"]["five_hour.field_requests"] = {
                "path": "$.usage.rolling.requests",
                "label": "Actual upstream requests",
                "type": "number",
                "unit": "requests",
            }
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 created_ids 场景数据
            created_ids = []
            # 逐轮处理 此处限定的输入，使 test_opencode_go_enterprise_query_binding_and_raw_read_api 按声明的范围推进
            for name in ("Copied Go A", "Copied Go B"):
                # 保留 response 的实际执行结果，供 opencode_go_enterprise_query_binding_and_raw_read_api 核对行为
                response = await client.post(
                    "/api/v1/provider-quota-sources",
                    json={**definition, "name": name, "preset_code": "opencode_go_usage"},
                )
                # 核对 response.status_code 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
                assert response.status_code == 201, response.text
                # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 created 场景数据
                created = response.json()["data"]
                # 核对 created 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
                assert created["response_mapping"]["five_hour.field_requests"]["type"] == "number"
                # 核对 created 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
                assert created["scope"] == "enterprise" and created["enabled"] is False
                # 通过 created_ids.append 维护 test_opencode_go_enterprise_query_binding_and_raw_read_api 的阶段集合，使后续成员处理基于最新…
                created_ids.append(created["id"])
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 changes 场景数据
            changes = await asyncio.gather(
                *[
                    client.patch(
                        f"/api/v1/provider-quota-sources/{item}", json={"enterprise_id": 1, "is_default": True}
                    )
                    for item in created_ids
                ]
            )
            # 核对 all、response.status_code、changes 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert all(response.status_code == 200 for response in changes), [response.text for response in changes]
            # 为 opencode_go_enterprise_query_binding_and_raw_read_api 准备 listed 场景数据
            listed = (await client.get("/api/v1/provider-quota-sources")).json()["data"]["items"]
            # 核对 sum、row、listed、provider.id 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
            assert sum(row["is_default"] for row in listed if row["provider_id"] == provider.id) == 1
            # 逐轮处理 created_ids，使 test_opencode_go_enterprise_query_binding_and_raw_read_api 按声明的范围推进
            for item in created_ids:
                # 保留 response 的实际执行结果，供 opencode_go_enterprise_query_binding_and_raw_read_api 核对行为
                response = await client.delete(f"/api/v1/provider-quota-sources/{item}")
                # 核对 response.status_code 满足 opencode_go_enterprise_query_binding_and_raw_read_api 的预期契约
                assert response.status_code == 200, response.text
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_opencode_go_enterprise_query_binding_and_raw_read_api 结束后继续占用该资源
        await engine.dispose()


# 业务意图：为测试场景构造 方法 _cap_command 所需的输入、状态或替身。
def _cap_command(policy, *, attempt_no: int) -> ReserveProviderCapCommand:
    """为测试场景构造 方法 _cap_command 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ReserveProviderCapCommand(
        enterprise_id=ENTERPRISE_ID,
        access_key_id=ACCESS_KEY_ID,
        quota_cycle_id=QUOTA_CYCLE_ID,
        cycle_key="2026-08-01T00:00:00+00:00",
        provider_id=PROVIDER_ID,
        request_id=DEMO_REQUEST_ID,
        attempt_no=attempt_no,
        policy=policy,
        cycle_issued_quota_eq=Decimal("20"),
        cycle_exemption_quota_eq=Decimal("0"),
        authorized_quota_eq=Decimal("10"),
        expires_at=NOW + timedelta(minutes=2),
    )


# 业务意图：验证 方法 test_provider_cap_concurrency_is_serialized_without_penetration 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_provider_cap_concurrency_is_serialized_without_penetration(
    be08_schema: str,
) -> None:
    """验证 方法 test_provider_cap_concurrency_is_serialized_without_penetration 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _engine 获取 engine，供后续业务分支继续处理。
    engine = _engine(be08_schema)
    # 调用 async_sessionmaker 获取 sessions，供后续业务分支继续处理。
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions.begin() as session:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await session.execute(
                delete(ProviderUsageCapReservation).where(ProviderUsageCapReservation.attempt_no.in_((91, 92)))
            )
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await session.execute(
                update(ProviderUsageCapProjection)
                .where(ProviderUsageCapProjection.id == 7901)
                .values(
                    settled_quota_eq=Decimal("1"),
                    inflight_quota_eq=Decimal("0"),
                    regular_cap_quota_eq=Decimal("20"),
                    effective_cap_quota_eq=Decimal("20"),
                )
            )

        # 业务意图：为测试场景构造 方法 reserve 所需的输入、状态或替身。
        async def reserve(attempt_no: int):
            """为测试场景构造 方法 reserve 所需的输入、状态或替身。"""
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions.begin() as session:
                # 调用 SqlAlchemyProviderCapRepository 获取 repository，供后续业务分支继续处理。
                repository = SqlAlchemyProviderCapRepository(session)
                # 调用 policy_by_id 获取 policy，供后续业务分支继续处理。
                policy = await repository.policy_by_id(4301)
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return await ProviderCapReservationService(repository).reserve(
                    _cap_command(policy, attempt_no=attempt_no)
                )

        # 调用 gather 获取 results，供后续业务分支继续处理。
        results = await asyncio.gather(reserve(91), reserve(92), return_exceptions=True)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert sum(not isinstance(result, BaseException) for result in results) == 1
        # 保证内部不变量成立，避免无效状态继续传播。
        assert sum(isinstance(result, ProviderCapExceededError) for result in results) == 1

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as session:
            # 调用 get 获取 projection，供后续业务分支继续处理。
            projection = await session.get(ProviderUsageCapProjection, 7901)
            # 调用 scalar 获取 count，供后续业务分支继续处理。
            count = await session.scalar(
                select(func.count(ProviderUsageCapReservation.id)).where(
                    ProviderUsageCapReservation.attempt_no.in_((91, 92))
                )
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert projection is not None
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(projection.inflight_quota_eq) == Decimal("10")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert count == 1
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：验证 方法 test_quota_cap_attempt_window_and_lease_roll_back_atomically 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_quota_cap_attempt_window_and_lease_roll_back_atomically(
    be08_schema: str,
) -> None:
    """验证 方法 test_quota_cap_attempt_window_and_lease_roll_back_atomically 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _engine 获取 engine，供后续业务分支继续处理。
    engine = _engine(be08_schema)
    # 调用 async_sessionmaker 获取 sessions，供后续业务分支继续处理。
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions.begin() as session:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await session.execute(
                delete(ProviderUsageCapReservation).where(ProviderUsageCapReservation.attempt_no.in_((2, 91, 92)))
            )
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await session.execute(
                update(ProviderUsageCapProjection)
                .where(ProviderUsageCapProjection.id == 7901)
                .values(inflight_quota_eq=Decimal("0"))
            )

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as session:
            # 调用 get 获取 quota_before，供后续业务分支继续处理。
            quota_before = await session.get(QuotaReservation, 7101)
            # 调用 get 获取 projection_before，供后续业务分支继续处理。
            projection_before = await session.get(ProviderUsageCapProjection, 7901)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert quota_before is not None and projection_before is not None
            # 准备 heartbeat_before，作为当前流程的中间状态或输出数据。
            heartbeat_before = quota_before.heartbeat_at
            # 调用 Decimal 获取 inflight_before，供后续业务分支继续处理。
            inflight_before = Decimal(projection_before.inflight_quota_eq)

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(RuntimeError, match="forced transaction rollback"):
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions.begin() as session:
                # 调用 scalar 获取 quota，供后续业务分支继续处理。
                quota = await session.scalar(
                    select(QuotaReservation).where(QuotaReservation.id == 7101).with_for_update()
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert quota is not None
                # 调用 replace 获取 quota.heartbeat_at，供后续业务分支继续处理。
                quota.heartbeat_at = NOW.replace(tzinfo=None)

                # 调用 SqlAlchemyProviderCapRepository 获取 cap_repository，供后续业务分支继续处理。
                cap_repository = SqlAlchemyProviderCapRepository(session)
                # 调用 policy_by_id 获取 policy，供后续业务分支继续处理。
                policy = await cap_repository.policy_by_id(4301)
                # 调用 reserve 完成当前阶段的外部交互或状态处理。
                await ProviderCapReservationService(cap_repository).reserve(_cap_command(policy, attempt_no=2))

                # 调用 get 获取 seeded_attempt，供后续业务分支继续处理。
                seeded_attempt = await session.get(ProviderAttempt, 7002)
                # 调用 get 获取 seeded_window，供后续业务分支继续处理。
                seeded_window = await session.get(AccountWindowReservation, 7201)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert seeded_attempt is not None and seeded_window is not None
                # 调用 add 完成当前阶段的外部交互或状态处理。
                session.add(
                    _clone(
                        seeded_attempt,
                        attempt_no=2,
                        status="prepared",
                        upstream_request_id=None,
                        upstream_idempotency_key="be08-integration-attempt-2",
                        terminal_at=None,
                    )
                )
                # 调用 flush 完成当前阶段的外部交互或状态处理。
                await session.flush()
                # 调用 add 完成当前阶段的外部交互或状态处理。
                session.add(_clone(seeded_window, attempt_no=2))
                # 调用 add 完成当前阶段的外部交互或状态处理。
                session.add(
                    AccountLease(
                        lease_id="be08-integration-rollback",
                        enterprise_id=ENTERPRISE_ID,
                        scope="enterprise",
                        scope_key="enterprise:1",
                        account_id=PROVIDER_ACCOUNT_ID,
                        request_id=DEMO_REQUEST_ID,
                        attempt_no=2,
                        acquired_at=NOW,
                        expires_at=NOW + timedelta(minutes=2),
                        version=1,
                    )
                )
                # 调用 flush 完成当前阶段的外部交互或状态处理。
                await session.flush()
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError("forced transaction rollback")

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as session:
            # 调用 get 获取 quota_after，供后续业务分支继续处理。
            quota_after = await session.get(QuotaReservation, 7101)
            # 调用 get 获取 projection_after，供后续业务分支继续处理。
            projection_after = await session.get(ProviderUsageCapProjection, 7901)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert quota_after is not None and projection_after is not None
            # 保证内部不变量成立，避免无效状态继续传播。
            assert quota_after.heartbeat_at == heartbeat_before
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(projection_after.inflight_quota_eq) == inflight_before
            # 遍历 (ProviderUsageCapReservation, ProviderAttempt, AccountWindowReservation…，逐项执行当前集合的处理逻辑。
            for model in (
                ProviderUsageCapReservation,
                ProviderAttempt,
                AccountWindowReservation,
                AccountLease,
            ):
                # 调用 scalar 获取 count，供后续业务分支继续处理。
                count = await session.scalar(select(func.count()).select_from(model).where(model.attempt_no == 2))
                # 保证内部不变量成立，避免无效状态继续传播。
                assert count == 0
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：验证 方法 test_redis_fence_and_mysql_lease_remain_consistent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_redis_fence_and_mysql_lease_remain_consistent(be08_schema: str) -> None:
    """验证 方法 test_redis_fence_and_mysql_lease_remain_consistent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _engine 获取 engine，供后续业务分支继续处理。
    engine = _engine(be08_schema)
    # 调用 async_sessionmaker 获取 sessions，供后续业务分支继续处理。
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 调用 Redis 获取 redis，供后续业务分支继续处理。
    redis = Redis(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        password=settings.REDIS_PASSWORD,
        db=settings.REDIS_DB,
        decode_responses=False,
    )
    # 调用 RedisAccountLeaseSlotBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountLeaseSlotBackend(
        redis,
        key_prefix=f"be08:int:{uuid.uuid4().hex}",
    )
    # 调用 _keys 获取 keys，供后续业务分支继续处理。
    keys = backend._keys("enterprise:1", PROVIDER_ACCOUNT_ID)
    # 调用 now 获取 now，供后续业务分支继续处理。
    now = datetime.now(UTC)
    # 调用 AcquireAccountLeaseCommand 获取 command，供后续业务分支继续处理。
    command = AcquireAccountLeaseCommand(
        enterprise_id=ENTERPRISE_ID,
        scope_key="enterprise:1",
        account_id=PROVIDER_ACCOUNT_ID,
        request_id=DEMO_REQUEST_ID,
        attempt_no=1,
        lease_id=f"be08-lease-{uuid.uuid4().hex}",
        max_concurrency=1,
        now=now,
        expires_at=now + timedelta(minutes=2),
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await redis.ping()
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions.begin() as session:
            # 调用 acquire 获取 grant，供后续业务分支继续处理。
            grant = await AccountLeaseManager(SqlAlchemyAccountLeaseRepository(session), slot_backend=backend).acquire(
                command
            )

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as session:
            # 调用 scalar 获取 row，供后续业务分支继续处理。
            row = await session.scalar(select(AccountLease).where(AccountLease.lease_id == command.lease_id))
            # 保证内部不变量成立，避免无效状态继续传播。
            assert row is not None and row.released_at is None and row.version == 1
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await redis.zscore(keys[0], command.lease_id) is not None
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await redis.hget(keys[1], command.lease_id) is not None

        # 准备 heartbeat_at，作为当前流程的中间状态或输出数据。
        heartbeat_at = now + timedelta(seconds=10)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions.begin() as session:
            # 调用 heartbeat 获取 grant，供后续业务分支继续处理。
            grant = await AccountLeaseManager(
                SqlAlchemyAccountLeaseRepository(session), slot_backend=backend
            ).heartbeat(
                grant,
                now=heartbeat_at,
                expires_at=heartbeat_at + timedelta(minutes=2),
            )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert grant.record.version == grant.slot_claim.version == 2

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions.begin() as session:
            # 调用 release 获取 released，供后续业务分支继续处理。
            released = await AccountLeaseManager(
                SqlAlchemyAccountLeaseRepository(session), slot_backend=backend
            ).release(grant, now=heartbeat_at + timedelta(seconds=1))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert released.record.released_at is not None
        # 保证内部不变量成立，避免无效状态继续传播。
        assert released.record.version == 3
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await redis.zscore(keys[0], command.lease_id) is None
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await redis.hget(keys[1], command.lease_id) is None
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 delete 完成当前阶段的外部交互或状态处理。
        await redis.delete(*keys)
        # 调用 aclose 完成当前阶段的外部交互或状态处理。
        await redis.aclose()
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：验证 方法 test_accounting_crash_replay_does_not_double_debit 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_accounting_crash_replay_does_not_double_debit(be08_schema: str) -> None:
    """验证 方法 test_accounting_crash_replay_does_not_double_debit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _engine 获取 engine，供后续业务分支继续处理。
    engine = _engine(be08_schema)
    # 调用 async_sessionmaker 获取 sessions，供后续业务分支继续处理。
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 调用 SettlementInstruction 获取 instruction，供后续业务分支继续处理。
    instruction = SettlementInstruction(
        reservation_id=7101,
        usage_record_id=7401,
        quota_eq_amount=Decimal("1"),
        final_attempt=True,
        occurred_at=NOW,
    )
    # 准备 event_key，作为当前流程的中间状态或输出数据。
    event_key = "settlement:1:7101:7401:usage"
    # 调用 payload_hash 获取 digest，供后续业务分支继续处理。
    digest = payload_hash(
        {
            "reservation_id": 7101,
            "usage_record_id": 7401,
            "quota_eq_amount": "1.000000000000",
            "final_attempt": True,
            "accounting_kind": "usage",
            "reversal_of_usage_record_id": None,
        }
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions.begin() as session:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await session.execute(
                update(QuotaReservationEvent)
                .where(QuotaReservationEvent.id == 7702)
                .values(event_key=event_key, payload_hash=digest)
            )

        # 业务意图：为测试场景构造 方法 snapshot 所需的输入、状态或替身。
        async def snapshot():
            """为测试场景构造 方法 snapshot 所需的输入、状态或替身。"""
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions() as session:
                # 调用 get 获取 projection，供后续业务分支继续处理。
                projection = await session.get(QuotaBalanceProjection, 7801)
                # 调用 get 获取 reservation，供后续业务分支继续处理。
                reservation = await session.get(QuotaReservation, 7101)
                # 调用 scalar 获取 transaction_count，供后续业务分支继续处理。
                transaction_count = await session.scalar(
                    select(func.count(QuotaTransaction.id)).where(QuotaTransaction.usage_record_id == 7401)
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert projection is not None and reservation is not None
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return (
                    transaction_count,
                    Decimal(projection.debited_quota_eq),
                    Decimal(projection.available_quota_eq),
                    Decimal(reservation.settled_quota_eq),
                )

        # 调用 snapshot 获取 before，供后续业务分支继续处理。
        before = await snapshot()
        # 遍历 range(2)，逐项执行当前集合的处理逻辑。
        for _ in range(2):
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions.begin() as session:
                # 调用 settle 完成当前阶段的外部交互或状态处理。
                await QuotaLedgerService(SqlAlchemyGovernanceRepository(session)).settle(ENTERPRISE_ID, instruction)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await snapshot() == before
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()
