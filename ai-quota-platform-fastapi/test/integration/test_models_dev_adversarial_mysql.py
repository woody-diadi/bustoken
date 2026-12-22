"""Black-box authorization and preview tampering against a disposable real schema."""

# 装配 UTC, datetime 依赖，使 test_models_dev_adversarial_mysql 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_models_dev_adversarial_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_models_dev_adversarial_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_models_dev_adversarial_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import models_dev_import

# 复用真实实现 app.domains.accounting.models_dev，避免在本模块复制其规则
from app.domains.accounting.models_dev import ModelsDevCache, Snapshot

# 复用真实实现 app.domains.accounting.models_dev_models，避免在本模块复制其规则
from app.domains.accounting.models_dev_models import ModelsDevImportReceipt

# 复用真实实现 app.domains.accounting.rate_api，避免在本模块复制其规则
from app.domains.accounting.rate_api import router

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection, QuotaEqModelRate, QuotaEqRateCatalog

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema

# 复用真实实现 test.support.payg，避免在本模块复制其规则
from test.support.payg import publish_fixture_payg


# 为 models_dev_adversarial_mysql 准备 pytestmark 场景数据
pytestmark = pytest.mark.integration


# 验证 http_tampering_revocation_dependency_and_partial_merge 场景，使用独立测试输入和断言
async def test_http_tampering_revocation_dependency_and_partial_merge(account_schema, monkeypatch):
    # 为 http_tampering_revocation_dependency_and_partial_merge 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 http_tampering_revocation_dependency_and_partial_merge 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 http_tampering_revocation_dependency_and_partial_merge 准备 cache 场景数据
    cache = ModelsDevCache()
    # 为 http_tampering_revocation_dependency_and_partial_merge 准备 cache.snapshot 场景数据
    cache.snapshot = Snapshot('a' * 64, datetime.now(UTC).isoformat(), {'p': {'models': {
        'namespace/new': {'cost': {'input': Decimal('3'), 'output': Decimal('9'), 'reasoning': Decimal('2')}},
        'namespace/other': {'cost': {'input': Decimal('5')}},
    }}})
    # 为 http_tampering_revocation_dependency_and_partial_merge 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(models_dev_import, 'cache', cache)
    # 为 http_tampering_revocation_dependency_and_partial_merge 准备 user 场景数据
    user = SimpleNamespace(id=100, enterprise_id=1, role='enterprise_owner', is_admin=lambda: False)
    # 为 http_tampering_revocation_dependency_and_partial_merge 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_http_tampering_revocation_dependency_and_partial_merge 此阶段的边界操作
    app.include_router(router)
    # 定义异步函数 authenticated，封装此处处理步骤
    async def authenticated():
        # 将 user 交还调用方，作为 authenticated 的处理结果
        return user
    # 定义异步函数 database，封装此处处理步骤
    async def database():
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 向调用方逐项交付 db
            yield db
    # 为 http_tampering_revocation_dependency_and_partial_merge 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = authenticated
    # 为 http_tampering_revocation_dependency_and_partial_merge 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 为 http_tampering_revocation_dependency_and_partial_merge 准备 endpoint 场景数据
    endpoint = '/api/v1/quota-eq-rate-catalogs/models-dev/import'
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 publish_fixture_payg 完成 test_http_tampering_revocation_dependency_and_partial_merge 此阶段的边界操作
            await publish_fixture_payg(db)
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 models_before 场景数据
            models_before = await db.scalar(select(func.count()).select_from(ModelCollection))
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 catalogs_before 场景数据
            catalogs_before = await db.scalar(select(func.count()).select_from(QuotaEqRateCatalog))
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 body 场景数据
            body = {'provider_id': 'p', 'snapshot_id': 'a' * 64, 'selections': [
                {'model_id': 'namespace/new', 'target_model': 'deepseek-chat', 'dimensions': ['input_tokens']},
            ]}
            # Exercise the separate JSON import HTTP parser and its atomic validate-first merge.
            json_model = {"model": "deepseek-chat", "currency": "USD", "prices": {
                "input_tokens": {"price": "3", "unit_size": "1000000"},
            }}
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 json_endpoint 场景数据
            json_endpoint = '/api/v1/quota-eq-rate-catalogs/import'
            document = {"format_version": 1, "models": [json_model]}
            reviewed = await client.post(json_endpoint, json={"document": document})
            assert reviewed.status_code == 200, reviewed.text
            target = reviewed.json()["data"]["target"]
            for incomplete in ({}, {"expected_target": None}, {"expected_target": {}},
                               {"expected_target": {"catalog_id": target["catalog_id"]}}):
                rejected = await client.post(json_endpoint, json={"preview": False, "document": document, **incomplete})
                assert rejected.status_code == 422, rejected.text
            # 逐轮处理 json_model，使 test_http_tampering_revocation_dependency_and_partial_merge 按声明的范围推进
            for entries, expected in (
                ([json_model, json_model], 422),
                ([json_model, {**json_model, "model": "unregistered"}], 400),
                ([{**json_model, "service_tier": "fast"}], 422),
                ([{**json_model, "prices": {"input_tokens": {"price": "0.0000000000001", "unit_size": "1"}}}], 422),
                ([{**json_model, "prices": {"input_tokens": {"price": "0", "unit_size": "0"}}}], 422),
            ):
                # 为 http_tampering_revocation_dependency_and_partial_merge 准备 rejected 场景数据
                rejected = await client.post(json_endpoint, json={
                    "preview": False, "document": {"format_version": 1, "models": entries}, "expected_target": target,
                })
                # 核对 rejected.status_code、expected 满足 http_tampering_revocation_dependency_and_partial_merge 的预期契约
                assert rejected.status_code == expected, rejected.text
            # Unknown collection and absent external source dimensions remain visible blockers;
            # a valid sibling entry cannot create a partial draft on apply.
            for selected in (
                [*body['selections'], {'model_id': 'namespace/other', 'target_model': 'unregistered'}],
                [{'model_id': 'namespace/new', 'target_model': 'deepseek-chat', 'dimensions': ['audio_second']}],
                [*body['selections'], {'model_id': 'namespace/other', 'target_model': 'deepseek-chat'}],
            ):
                # 为 http_tampering_revocation_dependency_and_partial_merge 准备 invalid 场景数据
                invalid = {**body, 'selections': selected}
                # 保留 result 的实际执行结果，供 http_tampering_revocation_dependency_and_partial_merge 核对行为
                result = await client.post(endpoint, json=invalid)
                # 核对 result.status_code 满足 http_tampering_revocation_dependency_and_partial_merge 的预期契约
                assert result.status_code == 200, result.text
                # 为 http_tampering_revocation_dependency_and_partial_merge 准备 preview 场景数据
                preview = result.json()['data']
                # 核对 preview 满足 http_tampering_revocation_dependency_and_partial_merge 的预期契约
                assert preview['blocked']
                # 为 http_tampering_revocation_dependency_and_partial_merge 准备 denied 场景数据
                denied = await client.post(endpoint, json={**invalid, 'preview': False, 'preview_token': preview['preview_token']})
                # 核对 denied.status_code 满足 http_tampering_revocation_dependency_and_partial_merge 的预期契约
                assert denied.status_code == 409
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 reasoning 场景数据
            reasoning = await client.post(endpoint,json={**body,'selections':[{'model_id':'namespace/new','target_model':'deepseek-chat','dimensions':['reasoning_tokens']}]})
            # 核对 reasoning.status_code、reasoning.json 满足 http_tampering_revocation_dependency_and_partial_merge 的预期契约
            assert reasoning.status_code == 200 and not reasoning.json()['data']['blocked']
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 preview 场景数据
            preview = (await client.post(endpoint, json=body)).json()['data']
            # 核对 preview 满足 http_tampering_revocation_dependency_and_partial_merge 的预期契约
            assert not preview['blocked']
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 apply 场景数据
            apply = {**body, 'preview': False, 'preview_token': preview['preview_token']}
            # 逐轮处理 body，使 test_http_tampering_revocation_dependency_and_partial_merge 按声明的范围推进
            for patch in (
                {'selections': [{**body['selections'][0], 'dimensions': ['output_tokens']}]},
                {'provider_id': 'not-the-provider'},
            ):
                # 保留 result 的实际执行结果，供 http_tampering_revocation_dependency_and_partial_merge 核对行为
                result = await client.post(endpoint, json={**apply, **patch})
                # 核对 result.status_code 满足 http_tampering_revocation_dependency_and_partial_merge 的预期契约
                assert result.status_code in {400, 409}, result.text
            # 核对 Await.status_code、client.post、endpoint、apply 满足 http_tampering_revocation_dependency_and_partial_merge…
            assert (await client.post(endpoint, json={**apply, 'enterprise_id': 2})).status_code == 403
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 user.id 场景数据
            user.id = 101
            # 核对 Await.status_code、client.post、endpoint、apply 满足 http_tampering_revocation_dependency_and_partial_merge…
            assert (await client.post(endpoint, json=apply)).status_code == 409
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 (user.id, user.role) 场景数据
            user.id, user.role = 100, 'employee'
            # 核对 Await.status_code、client.post、endpoint、apply 满足 http_tampering_revocation_dependency_and_partial_merge…
            assert (await client.post(endpoint, json=apply)).status_code == 403
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 user.role 场景数据
            user.role = 'enterprise_owner'
            # 保留 result 的实际执行结果，供 http_tampering_revocation_dependency_and_partial_merge 核对行为
            result = await client.post(endpoint, json=apply)
            # 核对 result.status_code 满足 http_tampering_revocation_dependency_and_partial_merge 的预期契约
            assert result.status_code == 200, result.text
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 applied 场景数据
            applied = result.json()['data']
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 user.role 场景数据
            user.role = 'employee'
            # 核对 Await.status_code、client.post、endpoint、apply 满足 http_tampering_revocation_dependency_and_partial_merge…
            assert (await client.post(endpoint, json=apply)).status_code == 403
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 (user.role, user.id) 场景数据
            user.role, user.id = 'enterprise_owner', 101
            # 核对 Await.status_code、client.post、endpoint、apply 满足 http_tampering_revocation_dependency_and_partial_merge…
            assert (await client.post(endpoint, json=apply)).status_code == 403
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 user.id 场景数据
            user.id = 100
            # 核对 applied、Await.json、client.post、endpoint、apply 满足 http_tampering_revocation_dependency_and_partial_merg…
            assert (await client.post(endpoint, json=apply)).json()['data'] == applied
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对 models_before、db.scalar、select(…).select_from、ModelCollection、se… 满足 http_tampering_revocation_depende…
            assert await db.scalar(select(func.count()).select_from(ModelCollection)) == models_before
            # 核对 catalogs_before、db.scalar、select(…).select_from、QuotaEqRateCatal… 满足 http_tampering_revocation_depende…
            assert await db.scalar(select(func.count()).select_from(QuotaEqRateCatalog)) == catalogs_before + 1
            # 核对 db.scalar、select(…).select_from、ModelsDevImportReceipt、select、fu… 满足 http_tampering_revocation_depende…
            assert await db.scalar(select(func.count()).select_from(ModelsDevImportReceipt)) == 1
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 draft 场景数据
            draft = await db.get(QuotaEqRateCatalog, applied['catalog_id'])
            # 核对 draft.status 满足 http_tampering_revocation_dependency_and_partial_merge 的预期契约
            assert draft.status == 'draft'
            # 为 http_tampering_revocation_dependency_and_partial_merge 准备 rows 场景数据
            rows = list((await db.scalars(select(QuotaEqModelRate).where(QuotaEqModelRate.catalog_id == draft.id))).all())
            # 核对 row.usage_dimension、row.price_amount、row.currency、rows、dimension 满足 http_tampering_revocation_dependen…
            assert {row.usage_dimension: (row.price_amount, row.currency) for row in rows} == {
                'input_tokens': (Decimal('3'), 'USD'), 'output_tokens': (Decimal('1.6'), 'CNY'),
                **{dimension: (Decimal('0'), 'CNY') for dimension in (
                    'cache_read_tokens', 'cache_creation_tokens', 'reasoning_tokens', 'image', 'audio_second',
                )},
            }
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_http_tampering_revocation_dependency_and_partial_merge 结束后继续占用该资源
        await engine.dispose()
