"""HTTP discovery enforces tenant authorization and supplier-first bounds."""

# 装配 SimpleNamespace 依赖，使 test_models_dev_api 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_models_dev_api 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.accounting.models_dev，避免在本模块复制其规则
from app.domains.accounting.models_dev import cache

# 复用真实实现 app.domains.accounting.rate_api，避免在本模块复制其规则
from app.domains.accounting.rate_api import router

# 复用真实实现 test.unit.test_models_dev，避免在本模块复制其规则
from test.unit.test_models_dev import snapshot


# 定义异步函数 api，接收 monkeypatch
@pytest.fixture
async def api(monkeypatch):
    # 为 api 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 api 此阶段的边界操作
    app.include_router(router)
    # 为 api 准备 user 场景数据
    user = SimpleNamespace(id=1, enterprise_id=3, role='enterprise_owner', is_admin=lambda: False)
    # 定义异步函数 authenticated_user，封装此处处理步骤
    async def authenticated_user():
        # 将 user 交还调用方，作为 authenticated_user 的处理结果
        return user
    # 为 api 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = authenticated_user
    # 定义异步函数 get，封装此处处理步骤
    async def get(**kwargs):
        # 将 snapshot 交还调用方，作为 get 的处理结果
        return snapshot()
    # 为 api 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(cache, 'get', get)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        # 向调用方逐项交付 (client, user)
        yield client, user


# 验证 provider_list_has_no_model_prices_and_wrong_tenant_is_denied 场景，使用独立测试输入和断言
async def test_provider_list_has_no_model_prices_and_wrong_tenant_is_denied(api):
    # 为 provider_list_has_no_model_prices_and_wrong_tenant_is_denied 准备 (client, user) 场景数据
    client, user = api
    # 保留 result 的实际执行结果，供 provider_list_has_no_model_prices_and_wrong_tenant_is_denied 核对行为
    result = await client.get('/api/v1/quota-eq-rate-catalogs/models-dev/providers')
    # 核对 result.status_code 满足 provider_list_has_no_model_prices_and_wrong_tenant_is_denied 的预期契约
    assert result.status_code == 200
    # 核对 result.json 满足 provider_list_has_no_model_prices_and_wrong_tenant_is_denied 的预期契约
    assert result.json()['data']['items'][0] == {'id': 'source-one', 'name': 'One'}
    # 保留 result 的实际执行结果，供 provider_list_has_no_model_prices_and_wrong_tenant_is_denied 核对行为
    result = await client.get('/api/v1/quota-eq-rate-catalogs/models-dev/providers?enterprise_id=99')
    # 核对 result.status_code 满足 provider_list_has_no_model_prices_and_wrong_tenant_is_denied 的预期契约
    assert result.status_code == 403
    # 为 provider_list_has_no_model_prices_and_wrong_tenant_is_denied 准备 user.role 场景数据
    user.role = 'employee'
    # 保留 result 的实际执行结果，供 provider_list_has_no_model_prices_and_wrong_tenant_is_denied 核对行为
    result = await client.get('/api/v1/quota-eq-rate-catalogs/models-dev/providers')
    # 核对 result.status_code 满足 provider_list_has_no_model_prices_and_wrong_tenant_is_denied 的预期契约
    assert result.status_code == 403


# 验证 models_require_supplier_and_enforce_maximum_page 场景，使用独立测试输入和断言
async def test_models_require_supplier_and_enforce_maximum_page(api):
    # 为 models_require_supplier_and_enforce_maximum_page 准备 (client, _) 场景数据
    client, _ = api
    # 为 models_require_supplier_and_enforce_maximum_page 准备 endpoint 场景数据
    endpoint = '/api/v1/quota-eq-rate-catalogs/models-dev/models'
    # 核对 Await.status_code、client.get、endpoint 满足 models_require_supplier_and_enforce_maximum_page 的预期契约
    assert (await client.get(endpoint)).status_code == 422
    # 核对 Await.status_code、client.get、endpoint 满足 models_require_supplier_and_enforce_maximum_page 的预期契约
    assert (await client.get(endpoint, params={'provider_id': 'source-one', 'page_size': 101})).status_code == 422
    # 保留 result 的实际执行结果，供 models_require_supplier_and_enforce_maximum_page 核对行为
    result = await client.get(endpoint, params={'provider_id': 'source-one', 'page': 3})
    # 核对 result.status_code 满足 models_require_supplier_and_enforce_maximum_page 的预期契约
    assert result.status_code == 200
    # 核对 len、result.json 满足 models_require_supplier_and_enforce_maximum_page 的预期契约
    assert result.json()['data']['total'] == 123 and len(result.json()['data']['items']) == 23
