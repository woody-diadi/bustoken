"""Exercise original-price import, publication and admission isolation on disposable MySQL."""

# Only the guarded acceptance fixture owns databases created and dropped by these tests.
import asyncio

# 装配 UTC, datetime, timedelta 依赖，使 test_payg_original_prices_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_payg_original_prices_mysql 使用标准接口完成其职责
from decimal import Decimal

# HTTP 测试使用真实 ASGI 路由和 MySQL，网络传输仅在进程内模拟。
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_payg_original_prices_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用生产租户授权、原价服务、准入锁及冻结契约，避免用替身掩盖事务差异。
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import pricing_api, rate_api

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import NormalizedQuantitySnapshot

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing, GatewayAttemptPricingService

# 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import ModelPriceService, PriceImport, PriceImportTarget

# 复用真实实现 app.domains.accounting.pricing_lock，避免在本模块复制其规则
from app.domains.accounting.pricing_lock import lock_pricing_configuration

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import QuotaEqModelRate

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema


def document(price="2"):
    """One original-currency model price vector, without any supplier identity."""
    # Strings preserve DECIMAL values exactly through the HTTP body.
    return {
        "format_version": 1,
        "models": [
            {
                "model": "deepseek-chat",
                "currency": "CNY",
                "prices": {
                    "input_tokens": {"price": price, "unit_size": "1000000"},
                    "output_tokens": {"price": "8", "unit_size": "1000000"},
                },
            }
        ],
    }


async def frozen(db, at):
    """Use the production request pricing service with actual provider/account identities."""
    # No mock rate resolver or hand-built catalog snapshot is involved.
    return await GatewayAttemptPricingService(db).prepare(
        enterprise_id=1,
        provider_id=1001,
        provider_account_id=3101,
        provider_model_id=11001,
        collection_id=10001,
        service_tier="default",
        estimated_quantities=NormalizedQuantitySnapshot(100, 50),
        governance_mode="payg",
        governance_exemption_reason=None,
        governance_exemption_approved_by_user_id=None,
        governance_exemption_approved_at=None,
        at=at,
    )


@pytest.mark.asyncio
async def test_http_atomic_import_publication_and_frozen_settlement(account_schema):
    """HTTP edits and publication affect new admissions only, with explicit tenant authorization."""
    # 连接池仅指向本测试拥有的隔离库，结束时统一释放。
    engine = _account_engine(account_schema)
    # 为 http_atomic_import_publication_and_frozen_settlement 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Collections are enterprise-owned; no profile publication prerequisite.
        async with sessions.begin() as db:
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 user 场景数据
            user = await db.scalar(select(User).where(User.enterprise_id == 1, User.role == "enterprise_owner"))
        # 安装真实语言中间件和两个管理路由，验证错误响应与请求体序列化。
        app = FastAPI()
        # 调用 app.add_middleware 完成 test_http_atomic_import_publication_and_frozen_settlement 此阶段的边界操作
        app.add_middleware(LanguageMiddleware)
        # 调用 app.include_router 完成 test_http_atomic_import_publication_and_frozen_settlement 此阶段的边界操作
        app.include_router(rate_api.router)
        # 调用 app.include_router 完成 test_http_atomic_import_publication_and_frozen_settlement 此阶段的边界操作
        app.include_router(pricing_api.router)

        # 定义异步函数 database，封装此处处理步骤
        async def database():
            # Every HTTP request has its own rollback-on-close session, like production dependencies.
            async with sessions() as db:
                # 向调用方逐项交付 db
                yield db

        # 仅替换认证用户和数据库依赖，接口内部权限及事务处理保持生产实现。
        app.dependency_overrides[rate_api.get_db] = database
        # 为 test_http_atomic_import_publication_and_frozen_settlement 绑定 app.dependency_overrides[rate_api.get_current_…
        app.dependency_overrides[rate_api.get_current_user] = lambda: user
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 先预览两维新增，再应用，确认预览不提前写入目录。
            path = "/api/v1/quota-eq-rate-catalogs"
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 payload 场景数据
            payload = {"enterprise_id": 1, "document": document(), "preview": True}
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 preview 场景数据
            preview = await client.post(path + "/import", json=payload)
            # 核对 preview.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert preview.status_code == 200, preview.text
            # 核对 preview.json 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert preview.json()["data"]["added"] == 7
            empty_target = preview.json()["data"]["target"]
            assert empty_target == {"catalog_id": None, "version": None}
            first_apply = {**payload, "preview": False, "expected_target": empty_target}
            broken = document()
            # 通过 broken[索引].append 维护 test_http_atomic_import_publication_and_frozen_settlement 的阶段集合，使后续成员处理基于最新状态
            broken["models"].append({**document()["models"][0], "model": "does-not-exist"})
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 failed 场景数据
            failed = await client.post(path + "/import", json={**first_apply, "document": broken})
            # 核对 failed.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert failed.status_code == 400, failed.text
            # 非法文件失败后导入合法文件应仍完整新增，证明没有残留部分写入。
            imported = await client.post(path + "/import", json=first_apply)
            # 核对 imported.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert imported.status_code == 200, imported.text
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 catalog 场景数据
            catalog = imported.json()["data"]["catalog_id"]
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 published 场景数据
            published = await client.post(f"{path}/{catalog}/publish", params={"enterprise_id": 1})
            # 核对 published.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert published.status_code == 200, published.text
            stale_apply = await client.post(path + "/import", json=first_apply)
            assert stale_apply.status_code == 409 and "payg_import_target_stale" in stale_apply.text
            reviewed = await client.post(path + "/import", json=payload)
            current_target = reviewed.json()["data"]["target"]
            assert current_target["catalog_id"] == catalog
            repeated = await client.post(
                path + "/import", json={**payload, "preview": False, "expected_target": current_target}
            )
            # 核对 repeated.json 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert repeated.json()["data"]["skipped"] == 2
            # 核对 catalog、repeated.json 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert repeated.json()["data"]["catalog_id"] == catalog
            # 即使模型公开，企业原价导入仍必须拒绝跨企业操作。
            foreign = await client.post(path + "/import", json={**payload, "enterprise_id": 2})
            # 核对 foreign.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert foreign.status_code == 403
            # 供应商只提交倍率，未提供任何模型基础单价或手工折算参数。
            rules = "/api/v1/quota-eq-pricing-rules"
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 rule 场景数据
            rule = await client.post(
                rules,
                json={
                    "enterprise_id": 1,
                    "provider_id": 1001,
                    "scope_type": "provider_default",
                    "upstream_billing_multiplier": "0.8",
                },
            )
            # 核对 rule.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert rule.status_code == 201, rule.text
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 rule_id 场景数据
            rule_id = rule.json()["data"]["id"]
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 published_rule 场景数据
            published_rule = await client.post(f"{rules}/{rule_id}/publish", params={"enterprise_id": 1})
            # 核对 published_rule.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert published_rule.status_code == 200, published_rule.text
            # 按生产锁顺序取得可信准入时间，冻结第一次请求的完整报价。
            async with sessions.begin() as db:
                # 为 http_atomic_import_publication_and_frozen_settlement 准备 admitted 场景数据
                admitted = await lock_pricing_configuration(db, 1)
                # 为 http_atomic_import_publication_and_frozen_settlement 准备 first 场景数据
                first = await frozen(db, admitted)
            # 核对 first.quota_eq_amount、Decimal 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert first.quota_eq_amount == Decimal("0.00048")
            # 第二次仅调整输入原价，遗漏输出价格必须从旧发布目录完整复制。
            partial = document("20")
            # 删除 partial['models'][0]['prices']['output_tokens']
            del partial["models"][0]["prices"]["output_tokens"]
            review_partial = await client.post(path + "/import", json={**payload, "document": partial})
            changed = await client.post(path + "/import", json={
                **payload, "document": partial, "preview": False,
                "expected_target": review_partial.json()["data"]["target"],
            })
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 next_id 场景数据
            next_id = changed.json()["data"]["catalog_id"]
            # 核对 next_id、catalog 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert next_id != catalog
            # 核对 Await.status_code、client.post、path、next_id 满足 http_atomic_import_publication_and_frozen_settlement 的预期…
            assert (await client.post(f"{path}/{next_id}/publish", params={"enterprise_id": 1})).status_code == 200
            # 新发布后开启新准入事务，验证后续请求使用新目录。
            async with sessions.begin() as db:
                # 为 http_atomic_import_publication_and_frozen_settlement 准备 later 场景数据
                later = await lock_pricing_configuration(db, 1)
                # 为 http_atomic_import_publication_and_frozen_settlement 准备 second 场景数据
                second = await frozen(db, later)
                # Unmentioned output price remains 8 in the copied new catalog.
                output = await db.scalar(
                    select(QuotaEqModelRate).where(
                        QuotaEqModelRate.catalog_id == next_id, QuotaEqModelRate.usage_dimension == "output_tokens"
                    )
                )
                # 核对 output.price_amount、Decimal 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
                assert output.price_amount == Decimal(8)
            # 核对 second.quota_eq_amount、Decimal 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert second.quota_eq_amount == Decimal("0.00192")
            # 旧报价通过 JSON 恢复后仍按原价结算，即使完成发生在新发布之后。
            restored = FrozenAttemptPricing.from_json(first.to_json())
            # 核对 restored.value_actual(…).quota_eq_amount、first.quota_eq_amount、r… 满足 http_atomic_import_publication_an…
            assert (
                restored.value_actual(
                    NormalizedQuantitySnapshot(100, 50), evidence={}, occurred_at=later
                ).quota_eq_amount
                == first.quota_eq_amount
            )
            # Draft simulation uses the same formula and selected catalog without altering either version.
            simulation = await client.post(
                f"{rules}/{rule_id}/simulate",
                json={
                    "enterprise_id": 1,
                    "collection_id": 10001,
                    "quantities": {"input_tokens": "100", "output_tokens": "50"},
                },
            )
            # 核对 simulation.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert simulation.status_code == 200, simulation.text
            # 核对 second.quota_eq_amount、Decimal、simulation.json 满足 http_atomic_import_publication_and_frozen_settlement…
            assert Decimal(simulation.json()["data"]["valuation"]["quota_eq_amount"]) == second.quota_eq_amount
            current = await client.post(path + "/import", json=payload)
            denied = await client.post(path + "/import", json={
                **payload, "catalog_id": next_id, "preview": False, "expected_target": current.json()["data"]["target"],
            })
            # 核对 denied.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert denied.status_code == 409
            # 核对 Await.status_code、client.post、path、next_id 满足 http_atomic_import_publication_and_frozen_settlement 的预期…
            assert (await client.post(f"{path}/{next_id}/rates", json={})).status_code == 405
            # 核对 Await.status_code、client.post、rules、rule_id 满足 http_atomic_import_publication_and_frozen_settlement 的预…
            assert (await client.post(f"{rules}/{rule_id}/publish", params={"enterprise_id": 2})).status_code == 403
            # 从同一发布版本复制两个草稿，先发布一个后另一个必须被判定为过期。
            drafts = [await client.post(path, json={"enterprise_id": 1, "name": name}) for name in ("first", "stale")]
            # 核对 all、item.status_code、drafts 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert all(item.status_code == 201 for item in drafts), [item.text for item in drafts]
            # 按此处筛选与映射规则准备 ids，限定后续处理的数据范围
            ids = [item.json()["data"]["id"] for item in drafts]
            # 核对 Await.status_code、client.post、path、ids 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert (await client.post(f"{path}/{ids[0]}/publish", params={"enterprise_id": 1})).status_code == 200
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 stale 场景数据
            stale = await client.post(f"{path}/{ids[1]}/publish", params={"enterprise_id": 1})
            # 核对 stale.status_code、stale.text 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert stale.status_code == 409 and "payg_catalog_draft_stale" in stale.text
            # Publication rejects backdated exceptions; an account changes M while inheriting the supplier's H.
            model_schedule = {
                "collection_id": 10001,
                "service_tier": "default",
                "default_multipliers": {"input_tokens": "0.5", "output_tokens": "0.8"},
                "exceptions": [
                    {
                        "date": "2020-01-01",
                        "all_day": True,
                        "label": "holiday",
                        "multipliers": {"input_tokens": "0.3", "output_tokens": "0.4"},
                    }
                ],
            }
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 calendar_body 场景数据
            calendar_body = {
                "enterprise_id": 1,
                "provider_id": 1001,
                "scope_type": "provider_default",
                "upstream_billing_multiplier": "0.8",
                "payg_schedule": {"timezone": "UTC", "models": [model_schedule]},
            }
            # 过往豁免允许保存在草稿中，但实际发布必须拒绝回溯生效。
            past = await client.post(rules, json=calendar_body)
            # 核对 past.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert past.status_code == 201, past.text
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 invalid 场景数据
            invalid = await client.post(f"{rules}/{past.json()['data']['id']}/publish", params={"enterprise_id": 1})
            # 核对 invalid.status_code、invalid.text 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert invalid.status_code == 400 and "payg_schedule_publication_invalid" in invalid.text
            # 相同结构改为明确未来日期即可发布，证明错误来自时点而非格式。
            model_schedule["exceptions"][0]["date"] = (datetime.now(UTC) + timedelta(days=2)).date().isoformat()
            # 为 http_atomic_import_publication_and_frozen_settlement 准备 future 场景数据
            future = await client.post(rules, json=calendar_body)
            # 核对 future.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert future.status_code == 201, future.text
            # 核对 Await.status_code、client.post、rules、future.json 满足 http_atomic_import_publication_and_frozen_settlemen…
            assert (
                await client.post(f"{rules}/{future.json()['data']['id']}/publish", params={"enterprise_id": 1})
            ).status_code == 200
            # 账号版本只覆盖倍率 0.6，不能携带自己的日历。
            account = await client.post(
                rules,
                json={
                    "enterprise_id": 1,
                    "provider_id": 1001,
                    "provider_account_id": 3101,
                    "scope_type": "account_contract",
                    "upstream_billing_multiplier": "0.6",
                },
            )
            # 核对 account.status_code 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert account.status_code == 201, account.text
            # 核对 Await.status_code、client.post、rules、account.json 满足 http_atomic_import_publication_and_frozen_settleme…
            assert (
                await client.post(f"{rules}/{account.json()['data']['id']}/publish", params={"enterprise_id": 1})
            ).status_code == 200
            # 新账号报价继承供应商默认的分维度倍率，保留供应商版本身份。
            async with sessions.begin() as db:
                # 为 http_atomic_import_publication_and_frozen_settlement 准备 current 场景数据
                current = await lock_pricing_configuration(db, 1)
                # 为 http_atomic_import_publication_and_frozen_settlement 准备 account_quote 场景数据
                account_quote = await frozen(db, current)
            # 核对 account_quote.quota_eq_amount、Decimal 满足 http_atomic_import_publication_and_frozen_settlement 的预期契约
            assert account_quote.quota_eq_amount == Decimal("0.000792")
            # 核对 account_quote.rule.supplier_rule_snapshot、future.json 满足 http_atomic_import_publication_and_frozen_set…
            assert account_quote.rule.supplier_rule_snapshot["id"] == future.json()["data"]["id"]
            # 多次目录/日历/账号发布后，再次确认最初在途请求的金额仍不变。
            assert (
                restored.value_actual(
                    NormalizedQuantitySnapshot(100, 50), evidence={}, occurred_at=current
                ).quota_eq_amount
                == first.quota_eq_amount
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Never retain pooled connections into a disposable schema.
        await engine.dispose()


@pytest.mark.asyncio
async def test_version_allocation_uses_current_read_after_old_transaction_view(account_schema: str):
    """An earlier workspace/auth read must not reuse a concurrently committed version number."""

    # 局部导入只用于版本竞争场景，避免与其他夹具的初始化发生耦合。
    from app.domains.accounting.pricing_models import QuotaEqPricingRuleVersion

    # 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
    from app.domains.accounting.rate_models import QuotaEqRateCatalog

    # 复用真实实现 app.domains.supply.workspace_pricing，避免在本模块复制其规则
    from app.domains.supply.workspace_pricing import publish_pricing

    # 复用真实实现 app.domains.supply.workspace_schemas，避免在本模块复制其规则
    from app.domains.supply.workspace_schemas import WorkspacePricingInput

    # 两个独立事务复现 REPEATABLE READ 的旧视图，不能用单会话顺序调用替代。
    engine = _account_engine(account_schema)
    # 为 version_allocation_uses_current_read_after_old_transaction_view 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as stale:
            # Establish a REPEATABLE READ view before another transaction allocates a new catalog.
            await stale.execute(select(QuotaEqRateCatalog.version_no))
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as writer:
                # 为 version_allocation_uses_current_read_after_old_transaction_view 准备 first 场景数据
                first = await ModelPriceService(writer).draft(1)
                # 为 version_allocation_uses_current_read_after_old_transaction_view 准备 version 场景数据
                version = first.version_no
            # 旧视图事务也必须分配刚提交版本之后的新编号。
            second = await ModelPriceService(stale).draft(1)
            # 核对 second.version_no、version 满足 version_allocation_uses_current_read_after_old_transaction_view 的预期契约
            assert second.version_no == version + 1
        # 对供应商工作区重复相同竞争，确保目录与倍率两类版本都采用当前读。
        async with sessions.begin() as stale:
            # 等待 stale.execute 完成 test_version_allocation_uses_current_read_after_old_transaction_view 此阶段的边界操作
            await stale.execute(select(QuotaEqPricingRuleVersion.version_no))
            # 为 version_allocation_uses_current_read_after_old_transaction_view 准备 state 场景数据
            state = {"provider": {"id": 1001, "enterprise_id": 1}}
            # 为 version_allocation_uses_current_read_after_old_transaction_view 准备 settings 场景数据
            settings = WorkspacePricingInput(upstream_billing_multiplier="0.8", tier_pricing={})
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as writer:
                # 为 version_allocation_uses_current_read_after_old_transaction_view 准备 first_id 场景数据
                first_id = await publish_pricing(writer, state, settings, None, 100, datetime.now(UTC))
                # 为 version_allocation_uses_current_read_after_old_transaction_view 准备 first 场景数据
                first = await writer.get(QuotaEqPricingRuleVersion, first_id)
                # 为 version_allocation_uses_current_read_after_old_transaction_view 准备 version 场景数据
                version = first.version_no
            # 第二次发布应取得更大版本号，不能被预览阶段的读视图锁在旧值。
            second_id = await publish_pricing(stale, state, settings, None, 100, datetime.now(UTC))
            # 为 version_allocation_uses_current_read_after_old_transaction_view 准备 second 场景数据
            second = await stale.get(QuotaEqPricingRuleVersion, second_id)
            # 核对 second.version_no、version 满足 version_allocation_uses_current_read_after_old_transaction_view 的预期契约
            assert second.version_no == version + 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 无论断言结果如何都释放连接，隔离库不能遗留事务。
        await engine.dispose()


@pytest.mark.asyncio
async def test_first_catalog_freezes_current_base_currency_after_a_draft(account_schema: str):
    """An unpublished first draft must not freeze an obsolete preconfiguration base currency."""

    # 调用真实中央折算服务，覆盖身份映射缓存与数据库读视图的双重旧状态。
    from app.domains.accounting.valuation_service import QuotaEqValuationService

    # 独立连接池确保基准币种变更真实跨事务提交。
    engine = _account_engine(account_schema)
    # 为 first_catalog_freezes_current_base_currency_after_a_draft 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # Keep every catalog unpublished so base currency setup remains legal.
            # 首目录仍为草稿时允许调整基准币种，原价使用 USD 便于验证同币种发布。
            prices = document()
            # 为 first_catalog_freezes_current_base_currency_after_a_draft 准备 prices['models'][0]['currency'] 场景数据
            prices["models"][0]["currency"] = "USD"
            # 为 first_catalog_freezes_current_base_currency_after_a_draft 准备 receipt 场景数据
            receipt = await ModelPriceService(db).import_prices(
                1, PriceImport(document=prices, preview=False,
                               expected_target=PriceImportTarget.from_catalog(await ModelPriceService(db).current(1)))
            )
        # 先读取并缓存旧 CNY 策略，再由另一个事务改为 USD。
        async with sessions.begin() as stale:
            # 为 first_catalog_freezes_current_base_currency_after_a_draft 准备 old_policy 场景数据
            old_policy = await QuotaEqValuationService(stale).policy()
            # 核对 old_policy.quota_eq_currency 满足 first_catalog_freezes_current_base_currency_after_a_draft 的预期契约
            assert old_policy.quota_eq_currency == "CNY"
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as writer:
                # 等待 QuotaEqValuationService(…).update_policy 完成 test_first_catalog_freezes_current_base_currency_after…
                await QuotaEqValuationService(writer).update_policy(quota_eq_currency="USD", user_id=100)
            # 发布必须同时刷新数据库当前值和已缓存 ORM 对象，不能冻结旧基准币。
            published = await ModelPriceService(stale).publish(1, receipt["catalog_id"], 100)
            # 核对 published.quota_eq_currency 满足 first_catalog_freezes_current_base_currency_after_a_draft 的预期契约
            assert published.quota_eq_currency == "USD"
            # 核对 old_policy.quota_eq_currency 满足 first_catalog_freezes_current_base_currency_after_a_draft 的预期契约
            assert old_policy.quota_eq_currency == "USD", "the locked current read must refresh an earlier ORM identity"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 测试结束释放策略读事务相关连接，防止影响后续并发测试。
        await engine.dispose()


@pytest.mark.asyncio
async def test_publication_waits_for_admission_and_freezes_every_route(account_schema: str):
    """Real MySQL locks order publication with admission, including queued fallback routes."""

    # 使用真实网关准入器与独立候选账号，仅上游 Redis 依赖为无调用的占位对象。
    from dataclasses import replace

    # 装配 SimpleNamespace 依赖，使 test_publication_waits_for_admission_and_freezes_every_route 使用标准接口完成其职责
    from types import SimpleNamespace

    # 装配 uuid4 依赖，使 test_publication_waits_for_admission_and_freezes_every_route 使用标准接口完成其职责
    from uuid import uuid4

    # 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
    from app.domains.accounting.contracts import canonical_digest

    # 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
    from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

    # 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
    from app.domains.accounting.models import GatewayRequest

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import ProviderAccount

    # 复用真实实现 test.integration.test_gateway_admission_deadlock_mysql，避免在本模块复制其规则
    from test.integration.test_gateway_admission_deadlock_mysql import independent_command

    # 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
    from test.integration.test_statement_settlement_mysql import clone

    # 追踪后台发布任务，失败时先取消等待者再释放隔离库连接。
    engine = _account_engine(account_schema)
    # 为 publication_waits_for_admission_and_freezes_every_route 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 publication_waits_for_admission_and_freezes_every_route 准备 publisher 场景数据
    publisher = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 准备合法准入上下文，再添加第二个账号作为排队或失败切换候选。
        command = await independent_command(sessions, "snapshot-" + uuid4().hex)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 publication_waits_for_admission_and_freezes_every_route 准备 fallback 场景数据
            fallback = clone(await db.get(ProviderAccount, 3101), account_label="snapshot-fallback")
            # 通过 db.add 维护 test_publication_waits_for_admission_and_freezes_every_route 的阶段集合，使后续成员处理基于最新状态
            db.add(fallback)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 publication_waits_for_admission_and_freezes_every_route 准备 fallback_id 场景数据
            fallback_id = fallback.id
        # 更新候选列表同时重算路由摘要，保证竞争测试输入自身满足准入约束。
        routes = command.context.routing_candidate_snapshot["candidates"]
        # 为 publication_waits_for_admission_and_freezes_every_route 准备 routes 场景数据
        routes = [*routes, {**routes[0], "provider_account_id": fallback_id}]
        # 为 publication_waits_for_admission_and_freezes_every_route 准备 command 场景数据
        command = replace(
            command,
            context=replace(
                command.context,
                routing_candidate_snapshot={"candidates": routes, "candidate_checksum": canonical_digest(routes)},
            ),
        )
        # 事件只确认发布任务已经启动，实际阻塞由 MySQL 行锁产生。
        lifecycle = SqlAlchemyGatewayLifecycle(sessions, redis=SimpleNamespace())
        # 为 publication_waits_for_admission_and_freezes_every_route 准备 entered 场景数据
        entered = asyncio.Event()

        # 定义异步函数 publish_changed_originals，封装此处处理步骤
        async def publish_changed_originals():
            # The first configuration write must wait for the whole admission transaction.
            async with sessions.begin() as db:
                # 调用 entered.set 完成 publish_changed_originals 此阶段的边界操作
                entered.set()
                # 为 publish_changed_originals 准备 service 场景数据
                service = ModelPriceService(db)
                # 为 publish_changed_originals 准备 changed 场景数据
                changed = await service.import_prices(
                    1,
                    PriceImport.model_validate(
                        {
                            "preview": False,
                            "expected_target": PriceImportTarget.from_catalog(await service.current(1)),
                            "document": {
                                "format_version": 1,
                                "models": [
                                    {
                                        "model": "deepseek-chat",
                                        "currency": "CNY",
                                        "prices": {"input_tokens": {"price": "4", "unit_size": "1000000"}},
                                    }
                                ],
                            },
                        }
                    ),
                )
                # 发布结果返回数据库写入的发布时间，与准入时间作同一 UTC 比较。
                return (await service.publish(1, changed["catalog_id"], 100)).published_at

        # 显式保持准入事务未提交，同时启动原价发布以检验互斥边界。
        async with sessions() as admission:
            # 将数据库操作限定在 admission.begin() 的生命周期内，由上下文完成退出处理
            async with admission.begin():
                # 为 publication_waits_for_admission_and_freezes_every_route 准备 (state, _) 场景数据
                state, _ = await lifecycle._insert_admission(admission, command)
                # 为 publication_waits_for_admission_and_freezes_every_route 准备 publisher 场景数据
                publisher = asyncio.create_task(publish_changed_originals())
                # 等待发布者进入事务后短暂让出事件循环，断言它仍被准入锁阻塞。
                await asyncio.wait_for(entered.wait(), 5)
                # 等待 asyncio.sleep 完成 test_publication_waits_for_admission_and_freezes_every_route 此阶段的边界操作
                await asyncio.sleep(0.05)
                # 核对 publisher.done 满足 publication_waits_for_admission_and_freezes_every_route 的预期契约
                assert not publisher.done(), "publication crossed an uncommitted admission"
            # 准入提交释放门禁后发布必须完成，超时会暴露锁顺序或死锁问题。
            published_at = await asyncio.wait_for(publisher, 10)
        # 核对 published_at、state.admitted_at.replace 满足 publication_waits_for_admission_and_freezes_every_route 的预期契约
        assert state.admitted_at.replace(tzinfo=None) <= published_at
        # A queued retry restores both old route quotes after the new catalog has committed.
        async with sessions() as db:
            # 为 publication_waits_for_admission_and_freezes_every_route 准备 request 场景数据
            request = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == state.request_id))
            # 为 publication_waits_for_admission_and_freezes_every_route 准备 snapshot 场景数据
            snapshot = request.estimate_snapshot
        # 快照摘要及两个候选的目录身份必须一致，不能只冻结首选账号。
        assert snapshot["admission_routes_checksum"] == canonical_digest(snapshot["admission_routes"])

        # The complete shared request envelope expands each candidate without current price reads.
        from app.domains.accounting.pricing_snapshot import expand_admission_route
        # 按此处筛选与映射规则准备 quotes，限定后续处理的数据范围
        quotes = [FrozenAttemptPricing.from_json(expand_admission_route(snapshot["admission_routes"], key)["pricing"])
                  for key in snapshot["admission_routes"]["routes"]]
        # 核对 len、quotes 满足 publication_waits_for_admission_and_freezes_every_route 的预期契约
        assert len(quotes) == 2
        # 核对 quote.rule.catalog_snapshot、quotes、quotes[索引].rule.catalog_snaps… 满足 publication_waits_for_admission_and_f…
        assert {quote.rule.catalog_snapshot["id"] for quote in quotes} == {quotes[0].rule.catalog_snapshot["id"]}
        # 逐个候选以实际用量结算，两个旧报价均须保留准入原价。
        for quote in quotes:
            # 核对 quote.value_actual(…).quota_eq_amount、Decimal、quote.value_actual… 满足 publication_waits_for_admission_a…
            assert quote.value_actual(
                NormalizedQuantitySnapshot(16, 8), evidence={}, occurred_at=datetime.now(UTC)
            ).quota_eq_amount == Decimal("0.00000384")
        # 新逻辑请求使用全新幂等键，避免把重放旧请求误当成新价格准入。
        new_command = replace(
            command,
            identity=replace(command.identity, client_idempotency_key="later-" + uuid4().hex),
            request_snapshot={"request_id": "later-" + uuid4().hex},
        )
        # 为 publication_waits_for_admission_and_freezes_every_route 准备 (later, _) 场景数据
        later, _ = await lifecycle.admit(new_command)
        # 从新请求持久化快照检查全部候选，确保新发布真实影响后续准入。
        async with sessions() as db:
            # 为 publication_waits_for_admission_and_freezes_every_route 准备 request 场景数据
            request = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == later.request_id))
            # 按此处筛选与映射规则准备 new_quotes，限定后续处理的数据范围
            new_quotes = [
                FrozenAttemptPricing.from_json(expand_admission_route(request.estimate_snapshot["admission_routes"], key)["pricing"])
                for key in request.estimate_snapshot["admission_routes"]["routes"]
            ]
        # 新旧金额和目录身份同时比较，排除仅内存算价变化但落库仍旧的情况。
        assert all(quote.quota_eq_amount == Decimal("0.00001536") for quote in new_quotes)
        # 核对 all、quote、new_quotes、quote.rule.catalog_snapshot、quotes[索引].rule… 满足 publication_waits_for_admission_and_f…
        assert all(quote.rule.catalog_snapshot["id"] != quotes[0].rule.catalog_snapshot["id"] for quote in new_quotes)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Cancel a failed-test waiter before releasing the disposable database connections.
        if publisher is not None and not publisher.done():
            # 调用 publisher.cancel 完成 test_publication_waits_for_admission_and_freezes_every_route 此阶段的边界操作
            publisher.cancel()
            # 等待 asyncio.gather 完成 test_publication_waits_for_admission_and_freezes_every_route 此阶段的边界操作
            await asyncio.gather(publisher, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_publication_waits_for_admission_and_freezes_every_route 结束后继续占用该资源
        await engine.dispose()
