"""在隔离 MySQL 中验证供应商账号、凭据和 PAYG 成本的原子保存。"""

# 模块说明：实现 test_provider_account_creation_mysql 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 test_provider_account_creation_mysql 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator, Iterator 依赖，使 test_provider_account_creation_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator, Iterator

# 装配 UTC, datetime 依赖，使 test_provider_account_creation_mysql 使用标准接口完成其职责
from datetime import UTC, datetime

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_provider_account_creation_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderAccountCostRateLine, ProviderAccountCostVersion

# 复用真实实现 app.domains.credentials.contracts，避免在本模块复制其规则
from app.domains.credentials.contracts import HMACSHA256Fingerprinter

# 复用真实实现 app.domains.credentials.fakes，避免在本模块复制其规则
from app.domains.credentials.fakes import FakeKeyProvider

# 复用真实实现 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import Credential

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api, provider_credentials

# 复用真实实现 app.domains.supply.default_pools，避免在本模块复制其规则
from app.domains.supply.default_pools import ensure_default_account_pools, ensure_default_pool

# 复用真实实现 app.domains.supply.enterprise_initialization，避免在本模块复制其规则
from app.domains.supply.enterprise_initialization import ensure_builtin_quota_source

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, AccountPoolMembership, Provider, ProviderAccount, ProviderQuotaSource

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


# 业务意图：仅在本测试创建的随机数据库中安装和清理发布结构及种子。
@pytest.fixture
def account_schema() -> Iterator[str]:
    """仅在本测试创建的随机数据库中安装和清理发布结构及种子。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with temporary_acceptance_schema() as schema:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield schema


# 业务意图：连接测试夹具创建的隔离库，禁止在日志中显示 SQL 参数。
def _account_engine(account_schema: str) -> AsyncEngine:
    """连接测试夹具创建的隔离库，禁止在日志中显示 SQL 参数。"""
    # 调用 create 获取 url，供后续业务分支继续处理。
    url = URL.create(
        "mysql+aiomysql",
        username=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        database=account_schema,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return create_async_engine(url, hide_parameters=True)


# 业务意图：真实 HTTP 保存必须通过 MySQL 约束，后续配置失败则整单回滚。
@pytest.mark.asyncio
@pytest.mark.parametrize("pricing_strategy", ["dimension_rates", "statement_only"])
@pytest.mark.parametrize("provider_origin", ["seeded", "created"])
async def test_save_payg_account_with_credentials_cost_and_pool(
    account_schema: str, pricing_strategy: str, provider_origin: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """真实 HTTP 保存必须通过 MySQL 约束，后续配置失败则整单回滚。"""
    # 调用 _account_engine 获取 engine，供后续业务分支继续处理。
    engine = _account_engine(account_schema)
    # 调用 async_sessionmaker 获取 sessions，供后续业务分支继续处理。
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 调用 FakeKeyProvider 获取 key_provider，供后续业务分支继续处理。
    key_provider = FakeKeyProvider({"test": bytes(range(32))}, active_key_id="test")
    # 调用 HMACSHA256Fingerprinter 获取 fingerprinter，供后续业务分支继续处理。
    fingerprinter = HMACSHA256Fingerprinter({"test": bytes(range(32, 64))}, active_key_id="test")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(provider_credentials, "_credential_key_provider", lambda: key_provider)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(provider_credentials, "_fingerprint_keyring", lambda: fingerprinter)
    # 准备 fixture_key，作为当前流程的中间状态或输出数据。
    fixture_key = "test-only-not-an-upstream-key"

    # 业务意图：每个请求使用隔离库会话，执行真实事务。
    async def database() -> AsyncIterator[AsyncSession]:
        """每个请求使用隔离库会话，执行真实事务。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield db

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 根据 provider_origin == 'created' 选择对应业务分支。
            if provider_origin == "created":
                # 独立空企业覆盖手动添加预设；正式种子中的企业已拥有同 code 的供应商。
                enterprise = Enterprise(code="payg-save-test", name="PAYG save test")
                # 调用 add 完成当前阶段的外部交互或状态处理。
                db.add(enterprise)
                # 调用 flush 完成当前阶段的外部交互或状态处理。
                await db.flush()
                # 调用 User 获取 current_user，供后续业务分支继续处理。
                current_user = User(
                    username="payg-test-owner",
                    password_hash="unused-test-identity",
                    role="enterprise_owner",
                    enterprise_id=enterprise.id,
                )
                # 调用 add 完成当前阶段的外部交互或状态处理。
                db.add(current_user)
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await db.commit()
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 scalar 获取 current_user，供后续业务分支继续处理。
                current_user = await db.scalar(
                    select(User).where(User.enterprise_id == 1, User.role == "enterprise_owner")
                )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert current_user is not None and current_user.enterprise_id is not None
            # 准备 owner_id，作为当前流程的中间状态或输出数据。
            owner_id = current_user.enterprise_id
            # 准备 user_id，作为当前流程的中间状态或输出数据。
            user_id = current_user.id
            # 准备 scope_key，作为当前流程的中间状态或输出数据。
            scope_key = f"enterprise:{owner_id}"

        # 业务意图：认证用户与业务写入共用请求会话，覆盖回滚后的 ORM 行为。
        async def identity(db: AsyncSession = Depends(api.get_db)) -> User:
            """认证用户与业务写入共用请求会话，覆盖回滚后的 ORM 行为。"""
            # 调用 get 获取 user，供后续业务分支继续处理。
            user = await db.get(User, user_id)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert user is not None
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return user

        # 调用 FastAPI 获取 application，供后续业务分支继续处理。
        application = FastAPI()
        # 调用 include_router 完成当前阶段的外部交互或状态处理。
        application.include_router(api.router)
        # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
        application.dependency_overrides[api.get_db] = database
        # 准备 application.dependency_overrides[api.get_current_user]，作为当前流程的中间状态或输出数据。
        application.dependency_overrides[api.get_current_user] = identity

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
            # 调用 post 获取 created，供后续业务分支继续处理。
            created = await client.post("/api/v1/providers", json={"builtin_provider_code": "deepseek"})
            # 根据 provider_origin == 'created' 选择对应业务分支。
            if provider_origin == "created":
                # 保证内部不变量成立，避免无效状态继续传播。
                assert created.status_code == 201, created.text
                # 准备 provider，作为当前流程的中间状态或输出数据。
                provider = created.json()["data"]
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 保证内部不变量成立，避免无效状态继续传播。
                assert created.status_code == 409, created.text
                # 保证内部不变量成立，避免无效状态继续传播。
                assert created.json()["data"]["error_code"] == "provider_code_exists"
                # 在受控上下文中执行操作，退出时自动释放或提交资源。
                async with sessions() as db:
                    # 调用 scalar 获取 preset，供后续业务分支继续处理。
                    preset = await db.scalar(
                        select(Provider).where(Provider.code == "deepseek", Provider.enterprise_id == owner_id)
                    )
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert preset is not None
                    # 准备 provider，作为当前流程的中间状态或输出数据。
                    provider = {"id": preset.id}
                    # 保留默认池缺失，验证首次保存建池及其事务回滚。
                    descriptor = api.builtin_provider("deepseek")
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert descriptor is not None
                    # 调用 ensure_builtin_quota_source 完成当前阶段的外部交互或状态处理。
                    await ensure_builtin_quota_source(db, preset, descriptor)
                    # 调用 commit 完成当前阶段的外部交互或状态处理。
                    await db.commit()
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions() as db:
                # 调用 scalar 获取 source，供后续业务分支继续处理。
                source = await db.scalar(
                    select(ProviderQuotaSource).where(ProviderQuotaSource.provider_id == provider["id"])
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert source is not None

            # 调用 get 获取 listed，供后续业务分支继续处理。
            listed = await client.get("/api/v1/account-pools", params={"provider_id": provider["id"]})
            # 保证内部不变量成立，避免无效状态继续传播。
            assert listed.status_code == 200, listed.text
            # 准备 visible_pools，作为当前流程的中间状态或输出数据。
            visible_pools = listed.json()["data"]["items"]
            # 准备 initial_default_ids，作为当前流程的中间状态或输出数据。
            initial_default_ids = [
                pool["id"] for pool in visible_pools if pool["code"] == "default" and pool["enterprise_id"] == owner_id
            ]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert bool(initial_default_ids) is (provider_origin == "created")

            # 准备 payload，作为当前流程的中间状态或输出数据。
            payload = {
                "scope": "enterprise",
                "provider_id": provider["id"],
                "account_label": "deepseek-save-test",
                "availability_mode": "prepaid_balance",
                "quota_source_id": source.id,
                "auth_scheme": "api_key",
                "api_key": fixture_key,
                "api_key_placement": "header",
                "api_key_parameter": "Authorization",
                "api_key_prefix": "Bearer ",
                "pool_ids": initial_default_ids,
                "subscription_product_id": None,
                "cost_profile": {
                    "version": {
                        "cost_mode": "payg",
                        "pricing_strategy": pricing_strategy,
                        "settlement_currency": "CNY",
                        "effective_from": datetime.now(UTC).isoformat(),
                        "minimum_charge": "0",
                        "formula_version": "cost-formula-v1",
                    },
                    "rate_line": (
                        {
                            "provider_model_id": None,
                            "service_tier": "standard",
                            "usage_dimension": "input_tokens",
                            "quantity_unit": "token",
                            "unit_size": "1000000",
                            "settlement_unit_rate": "0",
                        }
                        if pricing_strategy == "dimension_rates"
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else None
                    ),
                    "supersede_active": False,
                },
            }
            # 根据 provider_origin == 'seeded' 选择对应业务分支。
            if provider_origin == "seeded":
                # 调用 post 获取 failed，供后续业务分支继续处理。
                failed = await client.post(
                    "/api/v1/provider-accounts",
                    json={**payload, "account_label": "failed-save-test", "pool_ids": [2147483647]},
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert failed.status_code == 404, failed.text
                # 在受控上下文中执行操作，退出时自动释放或提交资源。
                async with sessions() as db:
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert (
                        await db.scalar(
                            select(AccountPool.id).where(
                                AccountPool.provider_id == provider["id"],
                                AccountPool.scope_key == scope_key,
                                AccountPool.code == "default",
                            )
                        )
                        is None
                    )

            # 调用 post 获取 saved，供后续业务分支继续处理。
            saved = await client.post("/api/v1/provider-accounts", json=payload)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert saved.status_code == 201, saved.text
            # 保证内部不变量成立，避免无效状态继续传播。
            assert fixture_key not in saved.text
            # 保证内部不变量成立，避免无效状态继续传播。
            assert saved.json()["data"]["api_key_configured"] is True
            # 保证内部不变量成立，避免无效状态继续传播。
            assert saved.json()["data"]["api_key_prefix"] == "Bearer "
            # 准备 account_id，作为当前流程的中间状态或输出数据。
            account_id = saved.json()["data"]["id"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert all(pool["enterprise_id"] == owner_id and pool["scope_key"] == scope_key for pool in visible_pools)

            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions() as db:
                # 调用 get 获取 account，供后续业务分支继续处理。
                account = await db.get(ProviderAccount, account_id)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert account is not None and account.quota_source_id == source.id
                # 保证内部不变量成立，避免无效状态继续传播。
                assert await provider_credentials.provider_account_headers(db, account) == {
                    "Authorization": "Bearer " + fixture_key
                }
                # 调用 scalar 获取 cost，供后续业务分支继续处理。
                cost = await db.scalar(
                    select(ProviderAccountCostVersion).where(
                        ProviderAccountCostVersion.provider_account_id == account_id
                    )
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert cost is not None and cost.status == "active"
                # 保证内部不变量成立，避免无效状态继续传播。
                assert await db.scalar(
                    select(ProviderAccountCostVersion.periodic_cost_breakdown.is_(None)).where(
                        ProviderAccountCostVersion.id == cost.id
                    )
                )
                # 调用 scalar 获取 rate_count，供后续业务分支继续处理。
                rate_count = await db.scalar(
                    select(func.count())
                    .select_from(ProviderAccountCostRateLine)
                    .where(ProviderAccountCostRateLine.cost_version_id == cost.id)
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert rate_count == (1 if pricing_strategy == "dimension_rates" else 0)
                # 调用 scalar 获取 default_pool，供后续业务分支继续处理。
                default_pool = await db.scalar(
                    select(AccountPool).where(
                        AccountPool.provider_id == provider["id"],
                        AccountPool.scope_key == scope_key,
                        AccountPool.code == "default",
                    )
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert default_pool is not None and default_pool.enterprise_id == owner_id
                # 保证内部不变量成立，避免无效状态继续传播。
                assert default_pool.provider_scope_key == scope_key
                # 调用 scalar 获取 membership，供后续业务分支继续处理。
                membership = await db.scalar(
                    select(AccountPoolMembership).where(
                        AccountPoolMembership.account_id == account_id,
                        AccountPoolMembership.pool_id == default_pool.id,
                    )
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert membership is not None

            # 调用 patch 获取 updated，供后续业务分支继续处理。
            updated = await client.patch(f"/api/v1/provider-accounts/{account_id}", json={"api_key_prefix": "Token "})
            # 保证内部不变量成立，避免无效状态继续传播。
            assert updated.status_code == 200, updated.text
            # 保证内部不变量成立，避免无效状态继续传播。
            assert updated.json()["data"]["api_key_prefix"] == "Token "
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions() as db:
                # 调用 get 获取 account，供后续业务分支继续处理。
                account = await db.get(ProviderAccount, account_id)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert account is not None
                # 保证内部不变量成立，避免无效状态继续传播。
                assert await provider_credentials.provider_account_headers(db, account) == {
                    "Authorization": "Token " + fixture_key
                }

            # 调用 post 获取 failed，供后续业务分支继续处理。
            failed = await client.post(
                "/api/v1/provider-accounts",
                json={**payload, "account_label": "failed-save-test", "pool_ids": [2147483647]},
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert failed.status_code == 404, failed.text
            # 保证内部不变量成立，避免无效状态继续传播。
            assert failed.json()["data"]["error_code"] == "pool_or_account_not_found"
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions() as db:
                # 保证内部不变量成立，避免无效状态继续传播。
                assert (
                    await db.scalar(
                        select(func.count())
                        .select_from(ProviderAccount)
                        .where(ProviderAccount.account_label == "failed-save-test")
                    )
                    == 0
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert (
                    await db.scalar(
                        select(func.count())
                        .select_from(Credential)
                        .where(Credential.label == "provider-account-failed-save-test")
                    )
                    == 0
                )
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：企业供应商独立建池，并发不重复，旧账号补建幂等且拒绝跨企业和跨供应商入池。
@pytest.mark.asyncio
async def test_enterprise_provider_default_pool_concurrency_bootstrap_and_isolation(account_schema: str) -> None:
    """企业供应商独立建池，并发不重复，旧账号补建幂等且拒绝跨企业和跨供应商入池。"""
    # 调用 _account_engine 获取 engine，供后续业务分支继续处理。
    engine = _account_engine(account_schema)
    # 调用 async_sessionmaker 获取 sessions，供后续业务分支继续处理。
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 调用 Barrier 获取 barrier，供后续业务分支继续处理。
    barrier = asyncio.Barrier(2)

    # 业务意图：让两个真实事务同时读到默认池缺失，稳定覆盖唯一约束竞争。
    class ConcurrentPoolSession(AsyncSession):
        """让两个真实事务同时读到默认池缺失，稳定覆盖唯一约束竞争。"""

        # 业务意图：首次池查询完成后等待另一事务，随后同时尝试插入。
        async def execute(self, statement, *args, **kwargs):
            """首次池查询完成后等待另一事务，随后同时尝试插入。"""
            # 调用 execute 获取 result，供后续业务分支继续处理。
            result = await super().execute(statement, *args, **kwargs)
            # 根据 not getattr(self, 'pool_read', False) and statement.column_descriptions[0].get('e… 选择对应业务分支。
            if not getattr(self, "pool_read", False) and statement.column_descriptions[0].get("entity") is AccountPool:
                # 准备 self.pool_read，作为当前流程的中间状态或输出数据。
                self.pool_read = True
                # 调用 wait 完成当前阶段的外部交互或状态处理。
                await barrier.wait()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return result

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 调用 scalar 获取 provider，供后续业务分支继续处理。
            provider = await db.scalar(select(Provider).where(Provider.code == "deepseek", Provider.enterprise_id == 1))
            # 保证内部不变量成立，避免无效状态继续传播。
            assert provider is not None
            # 准备 provider_id，作为当前流程的中间状态或输出数据。
            provider_id = provider.id
            # 调用 Enterprise 获取 other_enterprise，供后续业务分支继续处理。
            other_enterprise = Enterprise(code="pool-isolation-test", name="Pool isolation test")
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(other_enterprise)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await db.flush()
            # 准备 other_owner，作为当前流程的中间状态或输出数据。
            other_owner = other_enterprise.id
            # 调用 Provider 获取 other_provider，供后续业务分支继续处理。
            other_provider = Provider(
                enterprise_id=other_owner,
                scope="enterprise",
                scope_key=f"enterprise:{other_owner}",
                code=provider.code,
                name=provider.name,
                api_base_url=provider.api_base_url,
                provider_type=provider.provider_type,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(other_provider)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await db.flush()
            # 准备 other_provider_id，作为当前流程的中间状态或输出数据。
            other_provider_id = other_provider.id
            # 调用 ensure_default_pool 获取 other_pool，供后续业务分支继续处理。
            other_pool = await ensure_default_pool(db, other_provider)
            # 准备 other_pool_id，作为当前流程的中间状态或输出数据。
            other_pool_id = other_pool.id
            # 同 code 供应商各归所属企业，不能把甲企业供应商用于乙企业建池。
            with pytest.raises(ValueError, match="default pool must belong to the provider enterprise"):
                # 调用 ensure_default_pool 完成当前阶段的外部交互或状态处理。
                await ensure_default_pool(db, provider, enterprise_id=other_owner)
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
            # 调用 scalar 获取 owner，供后续业务分支继续处理。
            owner = await db.scalar(select(User).where(User.enterprise_id == 1, User.role == "enterprise_owner"))
            # 保证内部不变量成立，避免无效状态继续传播。
            assert owner is not None
            # 只替换读取接口的认证身份，不要求发布种子包含管理员密码或账号。
            admin = User(id=owner.id, role="admin", enterprise_id=None)

        # 业务意图：在独立事务中创建同一企业的默认池并提交。
        async def allocate() -> int:
            """在独立事务中创建同一企业的默认池并提交。"""
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with ConcurrentPoolSession(engine, expire_on_commit=False) as db:
                # 调用 get 获取 preset，供后续业务分支继续处理。
                preset = await db.get(Provider, provider_id)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert preset is not None
                # 调用 ensure_default_pool 获取 pool，供后续业务分支继续处理。
                pool = await ensure_default_pool(db, preset, enterprise_id=1)
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await db.commit()
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return int(pool.id)

        # 调用 wait_for 获取 pool_ids，供后续业务分支继续处理。
        pool_ids = await asyncio.wait_for(asyncio.gather(allocate(), allocate()), timeout=20)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert pool_ids[0] == pool_ids[1]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert pool_ids[0] != other_pool_id

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 调用 ensure_default_account_pools 获取 (created_pools, created_memberships)，供后续业务分支继续处理。
            created_pools, created_memberships = await ensure_default_account_pools(db)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert created_pools > 0 and created_memberships == 1
            # 调用 scalar 获取 default_pool，供后续业务分支继续处理。
            default_pool = await db.scalar(
                select(AccountPool).where(
                    AccountPool.provider_id == provider_id,
                    AccountPool.scope_key == "enterprise:1",
                    AccountPool.code == "default",
                )
            )
            # 调用 scalar 获取 another_provider_pool，供后续业务分支继续处理。
            another_provider_pool = await db.scalar(
                select(AccountPool)
                .where(
                    AccountPool.provider_id != provider_id,
                    AccountPool.scope_key == "enterprise:1",
                    AccountPool.code == "default",
                )
                .order_by(AccountPool.id)
                .limit(1)
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert default_pool is not None and another_provider_pool is not None
            # 保证内部不变量成立，避免无效状态继续传播。
            assert default_pool.id == pool_ids[0]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert default_pool.provider_scope_key == "enterprise:1"
            # 调用 scalar 获取 membership，供后续业务分支继续处理。
            membership = await db.scalar(
                select(AccountPoolMembership).where(AccountPoolMembership.pool_id == default_pool.id)
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert membership is not None and membership.enterprise_id == 1 and membership.scope_key == "enterprise:1"
            # 准备 account_id，作为当前流程的中间状态或输出数据。
            account_id = membership.account_id
            # 准备 membership.priority_override，作为当前流程的中间状态或输出数据。
            membership.priority_override = 42
            # 准备 membership.enabled，作为当前流程的中间状态或输出数据。
            membership.enabled = False
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
            # 保证内部不变量成立，避免无效状态继续传播。
            assert await ensure_default_account_pools(db) == (0, 0)
            # 调用 refresh 完成当前阶段的外部交互或状态处理。
            await db.refresh(membership)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert membership.priority_override == 42 and membership.enabled is False
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()

        # 业务意图：让读写接口使用隔离库的真实会话。
        async def database() -> AsyncIterator[AsyncSession]:
            """让读写接口使用隔离库的真实会话。"""
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions() as db:
                # 执行当前表达式，保持其副作用和初始化时序。
                yield db

        # 调用 FastAPI 获取 application，供后续业务分支继续处理。
        application = FastAPI()
        # 调用 include_router 完成当前阶段的外部交互或状态处理。
        application.include_router(api.router)
        # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
        application.dependency_overrides[api.get_db] = database
        # 准备 application.dependency_overrides[api.get_current_user]，作为当前流程的中间状态或输出数据。
        application.dependency_overrides[api.get_current_user] = lambda: owner
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
            # 调用 get 获取 listed，供后续业务分支继续处理。
            listed = await client.get("/api/v1/account-pools", params={"provider_id": provider_id})
            # 保证内部不变量成立，避免无效状态继续传播。
            assert listed.status_code == 200, listed.text
            # 准备 visible，作为当前流程的中间状态或输出数据。
            visible = listed.json()["data"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert visible["total"] == len(visible["items"]) == 2
            # 保证内部不变量成立，避免无效状态继续传播。
            assert all(pool["enterprise_id"] == 1 for pool in visible["items"])
            # 遍历 (other_pool_id, another_provider_pool.id)，逐项执行当前集合的处理逻辑。
            for forbidden_pool_id in (other_pool_id, another_provider_pool.id):
                # 调用 put 获取 denied，供后续业务分支继续处理。
                denied = await client.put(
                    f"/api/v1/provider-accounts/{account_id}/pool-memberships", json={"pool_ids": [forbidden_pool_id]}
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert denied.status_code == 404, denied.text
                # 保证内部不变量成立，避免无效状态继续传播。
                assert denied.json()["data"]["error_code"] == "pool_or_account_not_found"
            # 调用 get 获取 current，供后续业务分支继续处理。
            current = await client.get(f"/api/v1/provider-accounts/{account_id}/pool-memberships")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert current.status_code == 200, current.text
            # 保证内部不变量成立，避免无效状态继续传播。
            assert {item["pool"]["id"] for item in current.json()["data"]["items"]} == {
                pool["id"] for pool in visible["items"]
            }

            # 准备 application.dependency_overrides[api.get_current_user]，作为当前流程的中间状态或输出数据。
            application.dependency_overrides[api.get_current_user] = lambda: admin
            # 遍历 ((1, provider_id, {pool['id'] for pool in visible['items']}), (other_ow…，逐项执行当前集合的处理逻辑。
            for enterprise_id, selected_provider, expected_pool_ids in (
                (1, provider_id, {pool["id"] for pool in visible["items"]}),
                (other_owner, other_provider_id, {other_pool_id}),
                (other_owner, provider_id, set()),
            ):
                # 准备 params，作为当前流程的中间状态或输出数据。
                params = {"provider_id": selected_provider, "enterprise_id": enterprise_id}
                # 调用 get 获取 listed，供后续业务分支继续处理。
                listed = await client.get("/api/v1/account-pools", params=params)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert listed.status_code == 200, listed.text
                # 保证内部不变量成立，避免无效状态继续传播。
                assert {pool["id"] for pool in listed.json()["data"]["items"]} == expected_pool_ids
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "provider_code,availability", [("deepseek", "prepaid_balance"), ("opencode-free", "unlimited")]
)
async def test_named_payg_configuration_needs_no_subscription_template(
    account_schema, provider_code, availability, monkeypatch
):
    """Owner HTTP configuration uses supported adapters; no external provider call is claimed."""

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import event

    # 复用真实实现 app.domains.supply.subscription_models，避免在本模块复制其规则
    from app.domains.supply.subscription_models import ProviderSubscriptionProduct

    # 为 named_payg_configuration_needs_no_subscription_template 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 named_payg_configuration_needs_no_subscription_template 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 named_payg_configuration_needs_no_subscription_template 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        provider_credentials,
        "_credential_key_provider",
        lambda: FakeKeyProvider({"test": bytes(range(32))}, active_key_id="test"),
    )
    # 为 named_payg_configuration_needs_no_subscription_template 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        provider_credentials,
        "_fingerprint_keyring",
        lambda: HMACSHA256Fingerprinter({"test": bytes(range(32, 64))}, active_key_id="test"),
    )
    # 为 named_payg_configuration_needs_no_subscription_template 准备 statements 场景数据
    statements = []
    # 调用 event.listen 完成 test_named_payg_configuration_needs_no_subscription_template 此阶段的边界操作
    event.listen(engine.sync_engine, "before_cursor_execute", lambda *args: statements.append(args[2].lower()))

    # 定义异步函数 database，封装此处处理步骤
    async def database():
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 向调用方逐项交付 db
            yield db

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 named_payg_configuration_needs_no_subscription_template 准备 enterprise 场景数据
            enterprise = Enterprise(code="named-payg-" + provider_code, name=provider_code)
            # 通过 db.add 维护 test_named_payg_configuration_needs_no_subscription_template 的阶段集合，使后续成员处理基于最新状态
            db.add(enterprise)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 named_payg_configuration_needs_no_subscription_template 准备 owner 场景数据
            owner = User(
                username="named-payg-" + provider_code,
                password_hash="unused-test-only",
                role="enterprise_owner",
                enterprise_id=enterprise.id,
            )
            # 通过 db.add 维护 test_named_payg_configuration_needs_no_subscription_template 的阶段集合，使后续成员处理基于最新状态
            db.add(owner)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 named_payg_configuration_needs_no_subscription_template 准备 owner_id 场景数据
            owner_id = owner.id

        # 定义异步函数 identity，接收 db
        async def identity(db=Depends(database)):
            # 将 db.get、User、owner_id 交还调用方，作为 identity 的处理结果
            return await db.get(User, owner_id)

        # 为 named_payg_configuration_needs_no_subscription_template 准备 application 场景数据
        application = FastAPI()
        # 调用 application.include_router 完成 test_named_payg_configuration_needs_no_subscription_template 此阶段的边界操作
        application.include_router(api.router)
        # 为 named_payg_configuration_needs_no_subscription_template 准备 application.dependency_overrides[api.get_db] 场景数据
        application.dependency_overrides[api.get_db] = database
        # 为 named_payg_configuration_needs_no_subscription_template 准备 application.dependency_overrides[api.get_current…
        application.dependency_overrides[api.get_current_user] = identity
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
            # OpenCode free uses its OpenAI-compatible Zen endpoint, not the paid Go preset.
            provider_body = (
                {"builtin_provider_code": "deepseek"}
                if provider_code == "deepseek"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else {
                    "code": "opencode-free",
                    "name": "OpenCode free",
                    "provider_type": "openai_api",
                    "api_base_url": "https://opencode.ai/zen/v1",
                }
            )
            # 为 named_payg_configuration_needs_no_subscription_template 准备 created 场景数据
            created = await client.post("/api/v1/providers", json=provider_body)
            # 核对 created.status_code 满足 named_payg_configuration_needs_no_subscription_template 的预期契约
            assert created.status_code == 201, created.text
            # 为 named_payg_configuration_needs_no_subscription_template 准备 provider_id 场景数据
            provider_id = created.json()["data"]["id"]
            # 通过 statements.clear 维护 test_named_payg_configuration_needs_no_subscription_template 的阶段集合，使后续成员处理基于最新状态
            statements.clear()
            # 为 named_payg_configuration_needs_no_subscription_template 准备 saved 场景数据
            saved = await client.post(
                "/api/v1/provider-accounts",
                json={
                    "provider_id": provider_id,
                    "account_label": provider_code,
                    "availability_mode": availability,
                    "subscription_product_id": None,
                    "auth_scheme": "api_key",
                    "api_key": "controlled-test-only",
                    "cost_profile": {
                        "version": {
                            "cost_mode": "payg",
                            "pricing_strategy": "dimension_rates",
                            "settlement_currency": "CNY",
                            "effective_from": datetime.now(UTC).isoformat(),
                            "minimum_charge": "0",
                            "formula_version": "cost-formula-v1",
                        },
                        "rate_line": {
                            "provider_model_id": None,
                            "service_tier": "standard",
                            "usage_dimension": "input_tokens",
                            "quantity_unit": "token",
                            "unit_size": "1000000",
                            "settlement_unit_rate": "0",
                        },
                        "supersede_active": False,
                    },
                },
            )
            # 核对 saved.status_code 满足 named_payg_configuration_needs_no_subscription_template 的预期契约
            assert saved.status_code == 201, saved.text
            # 核对 any、sql、statements 满足 named_payg_configuration_needs_no_subscription_template 的预期契约
            assert not any("provider_subscription_product" in sql for sql in statements)
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 named_payg_configuration_needs_no_subscription_template 准备 account 场景数据
                account = await db.get(ProviderAccount, saved.json()["data"]["id"])
                # 核对 account.availability_mode、availability、account.subscription_prod… 满足 named_payg_configuration_need…
                assert account.availability_mode == availability and account.subscription_product_id is None
                # 核对 db.scalar、select(…).select_from(…).where、ProviderSubscriptionPro… 满足 named_payg_configuration_need…
                assert (
                    await db.scalar(
                        select(func.count())
                        .select_from(ProviderSubscriptionProduct)
                        .where(ProviderSubscriptionProduct.enterprise_id == enterprise.id)
                    )
                    == 0
                )
                # 为 named_payg_configuration_needs_no_subscription_template 准备 version 场景数据
                version = await db.scalar(
                    select(ProviderAccountCostVersion).where(
                        ProviderAccountCostVersion.provider_account_id == account.id
                    )
                )
                # 核对 version.cost_mode、version.status 满足 named_payg_configuration_needs_no_subscription_template 的预期契约
                assert version.cost_mode == "payg" and version.status == "active"
                # 为 named_payg_configuration_needs_no_subscription_template 准备 line 场景数据
                line = await db.scalar(
                    select(ProviderAccountCostRateLine).where(ProviderAccountCostRateLine.cost_version_id == version.id)
                )
                # 核对 line.settlement_unit_rate 满足 named_payg_configuration_needs_no_subscription_template 的预期契约
                assert line.settlement_unit_rate == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_named_payg_configuration_needs_no_subscription_template 结束后继续占用该资源
        await engine.dispose()
