"""在隔离 MySQL 中验证订阅产品发布前后的账号保存和错误翻译。"""

# 模块说明：实现 test_subscription_account_publication_mysql 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_subscription_account_publication_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_subscription_account_publication_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.accounting.valuation_models，避免在本模块复制其规则
from app.domains.accounting.valuation_models import QuotaEqConversionRateVersion, QuotaEqValuationPolicy

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderAccountCostVersion

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api, subscription_api

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountQuotaPollState, Provider, ProviderAccount, ProviderQuotaSource

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema


# 业务意图：无版本或只有草稿时返回本地化提示并回滚；发布后可绑定真实成本版本。
@pytest.mark.asyncio
@pytest.mark.parametrize("payment_currency,has_policy", [("CNY", True), ("USD", True), ("USD", False)])
async def test_manual_opencode_product_requires_publication_before_account_save(
    account_schema: str, payment_currency: str, has_policy: bool
) -> None:
    """无版本或只有草稿时返回本地化提示并回滚；发布后可绑定真实成本版本。"""
    # 调用 _account_engine 获取 engine，供后续业务分支继续处理。
    engine = _account_engine(account_schema)
    # 调用 async_sessionmaker 获取 sessions，供后续业务分支继续处理。
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    # 业务意图：请求只访问本测试拥有的随机数据库。
    async def database() -> AsyncIterator[AsyncSession]:
        """请求只访问本测试拥有的随机数据库。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield db

    # 业务意图：比较账号及其附属配置，防止失败请求留下半成品。
    async def saved_counts() -> tuple[int, ...]:
        """比较账号及其附属配置，防止失败请求留下半成品。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return tuple(
                [
                    int(await db.scalar(select(func.count()).select_from(model)) or 0)
                    for model in (
                        ProviderAccount,
                        ProviderQuotaSource,
                        AccountQuotaPollState,
                        ProviderAccountCostVersion,
                    )
                ]
            )

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 调用 scalar 获取 owner，供后续业务分支继续处理。
            owner = await db.scalar(select(User).where(User.enterprise_id == 1, User.role == "enterprise_owner"))
            # 调用 scalar 获取 provider，供后续业务分支继续处理。
            provider = await db.scalar(
                select(Provider).where(Provider.code == "opencode-go", Provider.enterprise_id == 1)
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert owner is not None and provider is not None
            # 准备 provider_id，作为当前流程的中间状态或输出数据。
            provider_id = provider.id
            # 保证内部不变量成立，避免无效状态继续传播。
            assert await db.scalar(select(func.count()).select_from(QuotaEqConversionRateVersion)) == 0
            # 调用 get 获取 policy，供后续业务分支继续处理。
            policy = await db.get(QuotaEqValuationPolicy, 1)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert policy is not None and policy.locked_at is None
            # 根据 not has_policy 选择对应业务分支。
            if not has_policy:
                # 调用 delete 完成当前阶段的外部交互或状态处理。
                await db.delete(policy)
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await db.commit()
        # 调用 FastAPI 获取 application，供后续业务分支继续处理。
        application = FastAPI()
        # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
        application.add_middleware(LanguageMiddleware)
        # 调用 include_router 完成当前阶段的外部交互或状态处理。
        application.include_router(api.router)
        # 调用 include_router 完成当前阶段的外部交互或状态处理。
        application.include_router(subscription_api.router)
        # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
        application.dependency_overrides[api.get_db] = database
        # 准备 application.dependency_overrides[api.get_current_user]，作为当前流程的中间状态或输出数据。
        application.dependency_overrides[api.get_current_user] = lambda: owner
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
            # 调用 post 获取 created，供后续业务分支继续处理。
            created = await client.post(
                "/api/v1/subscription-products",
                json={
                    "provider_id": provider_id,
                    "code": "opencode-go",
                    "name": "opencode go",
                },
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert created.status_code == 201, created.text
            # 准备 product_id，作为当前流程的中间状态或输出数据。
            product_id = created.json()["data"]["id"]
            # 准备 payload，作为当前流程的中间状态或输出数据。
            payload = {
                "provider_id": provider_id,
                "account_label": "test-only-opencode-subscription",
                "availability_mode": "quota_windows",
                "auth_scheme": "none",
                "subscription_product_id": product_id,
            }
            # 调用 saved_counts 获取 before，供后续业务分支继续处理。
            before = await saved_counts()
            # 准备 version_id，作为当前流程的中间状态或输出数据。
            version_id = None
            # 遍历 ('no_version', 'draft')，逐项执行当前集合的处理逻辑。
            for state in ("no_version", "draft"):
                # 根据 state == 'draft' 选择对应业务分支。
                if state == "draft":
                    # 金额仅用于隔离库回归，不代表上游套餐的实际商业条款。
                    draft = await client.post(
                        f"/api/v1/subscription-products/{product_id}/versions",
                        json={
                            "subscription_amount": "10",
                            "payment_currency": payment_currency,
                            "billing_interval": "monthly",
                        },
                    )
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert draft.status_code == 201, draft.text
                    # 准备 version_id，作为当前流程的中间状态或输出数据。
                    version_id = draft.json()["data"]["id"]
                # 调用 get 获取 listed，供后续业务分支继续处理。
                listed = await client.get("/api/v1/subscription-products", params={"provider_id": provider_id})
                # 保证内部不变量成立，避免无效状态继续传播。
                assert listed.status_code == 200, listed.text
                # 调用 next 获取 product，供后续业务分支继续处理。
                product = next(item for item in listed.json()["data"]["items"] if item["id"] == product_id)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert product["published_version"] is None
                # 遍历 (None, 'zh-CN', 'en')，逐项执行当前集合的处理逻辑。
                for language in (None, "zh-CN", "en"):
                    # 调用 post 获取 failed，供后续业务分支继续处理。
                    failed = await client.post(
                        "/api/v1/provider-accounts",
                        json=payload,
                        headers={"Accept-Language": language} if language else {},
                    )
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert failed.status_code == 409, failed.text
                    # 调用 json 获取 error，供后续业务分支继续处理。
                    error = failed.json()
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert error["data"]["error_code"] == "subscription_product_published_version_missing"
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert error["message"] == get_message(
                        "SUBSCRIPTION_PRODUCT_PUBLISHED_VERSION_MISSING", lang=language
                    )
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert ("no published version" if language == "en" else "尚无已发布版本") in error["message"]
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert await saved_counts() == before

            # 调用 post 获取 published，供后续业务分支继续处理。
            published = await client.post(
                f"/api/v1/subscription-products/{product_id}/versions/{version_id}/publish", json={}
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert published.status_code == 200, published.text
            # 准备 frozen，作为当前流程的中间状态或输出数据。
            frozen = published.json()["data"]["version"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert frozen["status"] == "published" and frozen["payment_currency"] == payment_currency
            # 保证内部不变量成立，避免无效状态继续传播。
            assert frozen["checksum"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert all(
                field not in frozen
                for field in (
                    "quota_eq_currency",
                    "conversion_rate_version_id",
                    "payment_currency_to_quota_eq_rate",
                    "native_to_quota_eq_rate",
                )
            )
            # 调用 get 获取 listed，供后续业务分支继续处理。
            listed = await client.get("/api/v1/subscription-products", params={"provider_id": provider_id})
            # 保证内部不变量成立，避免无效状态继续传播。
            assert listed.status_code == 200, listed.text
            # 调用 next 获取 product，供后续业务分支继续处理。
            product = next(item for item in listed.json()["data"]["items"] if item["id"] == product_id)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert product["published_version"]["id"] == version_id
            # 保证内部不变量成立，避免无效状态继续传播。
            assert product["published_version"]["status"] == "published"
            # 调用 post 获取 saved，供后续业务分支继续处理。
            saved = await client.post("/api/v1/provider-accounts", json=payload)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert saved.status_code == 201, saved.text
            # 准备 account_id，作为当前流程的中间状态或输出数据。
            account_id = saved.json()["data"]["id"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert saved.json()["data"]["subscription_product_id"] == product_id
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions() as db:
                # 调用 scalar 获取 cost，供后续业务分支继续处理。
                cost = await db.scalar(
                    select(ProviderAccountCostVersion).where(
                        ProviderAccountCostVersion.provider_account_id == account_id
                    )
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert cost is not None and cost.status == "active" and cost.cost_mode == "subscription"
                # 保证内部不变量成立，避免无效状态继续传播。
                assert cost.subscription_product_version_id == version_id
                # 保证内部不变量成立，避免无效状态继续传播。
                assert cost.enterprise_id == 1
                # 保证内部不变量成立，避免无效状态继续传播。
                assert cost.settlement_currency == payment_currency and cost.subscription_fee_amount == 10
                # 调用 get 获取 policy，供后续业务分支继续处理。
                policy = await db.get(QuotaEqValuationPolicy, 1)
                # 根据 has_policy 选择对应业务分支。
                if has_policy:
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert policy is not None and policy.locked_at is None
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert policy is None
                # 调用 scalar 获取 poll_state，供后续业务分支继续处理。
                poll_state = await db.scalar(
                    select(AccountQuotaPollState).where(AccountQuotaPollState.account_id == account_id)
                )
                # 统一查询配置后，未绑定企业查询源的账号不再自动创建旧 Go 轮询状态。
                account = await db.get(ProviderAccount, account_id)
                # 核对 account、account.quota_source_id 满足 manual_opencode_product_requires_publication_before_account_sav…
                assert account is not None and account.quota_source_id is None
                # 核对 poll_state 满足 manual_opencode_product_requires_publication_before_account_save 的预期契约
                assert poll_state is None
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()
