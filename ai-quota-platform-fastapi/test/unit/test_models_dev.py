"""Controlled catalog fixtures; no network or business database is required."""

# 装配 asyncio 依赖，使 test_models_dev 使用标准接口完成其职责
import asyncio

# 装配 Decimal 依赖，使 test_models_dev 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_models_dev 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.models_dev，避免在本模块复制其规则
from app.domains.accounting.models_dev import ModelsDevCache, Snapshot, converted_row, page_models, provider_rows

# 复用真实实现 app.domains.accounting.models_dev_import，避免在本模块复制其规则
from app.domains.accounting.models_dev_import import ModelsDevImport

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError


# 定义函数 snapshot，封装此处处理步骤
def snapshot():
    # 将 Snapshot、n、range、Decimal 交还调用方，作为 snapshot 的处理结果
    return Snapshot('a' * 64, '2026-10-19T00:00:00+00:00', {
        'source-one': {'name': 'One', 'models': {
            f'namespace/model-{n:03d}:variant': {'name': f'Model {n}', 'cost': {'input': Decimal('0'), 'output': Decimal('2.50')}}
            for n in range(123)}},
        'source-two': {'models': {'other/model': {'cost': {'input': Decimal('9')}}}},
    })


# 验证 supplier_required_pagination_and_full_identity 场景，使用独立测试输入和断言
def test_supplier_required_pagination_and_full_identity():
    # 为 supplier_required_pagination_and_full_identity 准备 source 场景数据
    source = snapshot()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 supplier_required_pagination_and_full_identity 通过
    with pytest.raises(ApiBoundaryError):
        # 调用 page_models 完成 test_supplier_required_pagination_and_full_identity 此阶段的边界操作
        page_models(source, '')
    # 为 supplier_required_pagination_and_full_identity 准备 first 场景数据
    first = page_models(source, 'source-one')
    # 核对 first、len 满足 supplier_required_pagination_and_full_identity 的预期契约
    assert first['total'] == 123 and len(first['items']) == 50
    # 核对 first 满足 supplier_required_pagination_and_full_identity 的预期契约
    assert first['items'][0]['model_id'] == 'namespace/model-000:variant'
    # 核对 len、page_models、source 满足 supplier_required_pagination_and_full_identity 的预期契约
    assert len(page_models(source, 'source-one', page=3)['items']) == 23
    # 核对 page_models、source 满足 supplier_required_pagination_and_full_identity 的预期契约
    assert page_models(source, 'source-one', q='model-122:variant')['total'] == 1
    # 核对 page_models、source 满足 supplier_required_pagination_and_full_identity 的预期契约
    assert page_models(source, 'source-one', q='other/model')['total'] == 0
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 supplier_required_pagination_and_full_identity 通过
    with pytest.raises(ApiBoundaryError):
        # 调用 page_models 完成 test_supplier_required_pagination_and_full_identity 此阶段的边界操作
        page_models(source, 'source-one', page_size=101)


# 验证 invalid_prices_never_become_free 场景，使用独立测试输入和断言
@pytest.mark.parametrize('value', [Decimal('-1'), Decimal('NaN'), Decimal('Infinity'),
                                    Decimal('0.0000000000001'), Decimal('1000000000000'), True, 0.1])
def test_invalid_prices_never_become_free(value):
    # 为 invalid_prices_never_become_free 准备 row 场景数据
    row = converted_row('p', 'm', {}, 'default', {'input': value})
    # 核对 row 满足 invalid_prices_never_become_free 的预期契约
    assert row['blockers'] and 'input_tokens' not in row['prices']


# 验证 missing_zero_currency_and_precision 场景，使用独立测试输入和断言
def test_missing_zero_currency_and_precision():
    # 为 missing_zero_currency_and_precision 准备 row 场景数据
    row = converted_row('p', 'm', {}, 'default', {'input': Decimal('0'), 'cache_read': Decimal('1.2345678901230')})
    # 核对 row 满足 missing_zero_currency_and_precision 的预期契约
    assert row['blockers'] == []
    # 核对 row 满足 missing_zero_currency_and_precision 的预期契约
    assert row['currency'] == 'USD'
    # 核对 row 满足 missing_zero_currency_and_precision 的预期契约
    assert row['prices']['input_tokens'] == {'price': '0', 'unit_size': '1000000'}
    # 核对 row 满足 missing_zero_currency_and_precision 的预期契约
    assert row['prices']['cache_read_tokens']['price'] == '1.234567890123'
    # 核对 row 满足 missing_zero_currency_and_precision 的预期契约
    assert 'output_tokens' not in row['prices']


# 验证 conditional_and_unsupported_units_block 场景，使用独立测试输入和断言
@pytest.mark.parametrize('extra', [{'tiers': []}, {'context_over_200k': {}}, {'audio_input': 2}])
def test_conditional_and_unsupported_units_block(extra):
    # 核对 converted_row、extra 满足 conditional_and_unsupported_units_block 的预期契约
    assert converted_row('p', 'm', {}, 'default', {'input': 2, **extra})['blockers']


# 验证 fast_requires_explicit_priority_metadata 场景，使用独立测试输入和断言
def test_fast_requires_explicit_priority_metadata():
    # 为 fast_requires_explicit_priority_metadata 准备 source 场景数据
    source = Snapshot('a' * 64, 'now', {'p': {'models': {
        'fast-name': {'cost': {'input': 1}},
        'unconfirmed': {'experimental': {'modes': {'fast': {'cost': {'input': 2}}}}},
        'explicit': {'cost': {'input': 1}, 'experimental': {'modes': {'fast': {
            'provider': {'body': {'service_tier': 'priority'}}, 'cost': {'input': 0},
        }}}},
    }}})
    # 按此处筛选与映射规则准备 fast，限定后续处理的数据范围
    fast = [row for row in provider_rows(source, 'p') if row['service_tier'] == 'priority']
    # 核对 len、fast 满足 fast_requires_explicit_priority_metadata 的预期契约
    assert len(fast) == 1 and fast[0]['model_id'] == 'explicit'
    # 核对 fast 满足 fast_requires_explicit_priority_metadata 的预期契约
    assert fast[0]['prices']['input_tokens']['price'] == '0'


# 验证 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 场景，使用独立测试输入和断言
async def test_cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id(monkeypatch):
    # 为 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 准备 catalog 场景数据
    catalog = ModelsDevCache(ttl=60)
    # 为 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 准备 calls 场景数据
    calls = 0
    # 为 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 准备 raw 场景数据
    raw = b'{"p":{"models":{"m":{"cost":{"input":0.123456789012}}}}}'
    # 定义异步函数 download，封装此处处理步骤
    async def download():
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 等待 asyncio.sleep 完成 download 此阶段的边界操作
        await asyncio.sleep(0.01)
        # 将 raw 交还调用方，作为 download 的处理结果
        return raw
    # 为 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(catalog, '_download', download)
    # 保留 results 的实际执行结果，供 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 核对行为
    results = await asyncio.gather(*[catalog.get(refresh=True) for _ in range(10)])
    # 核对 calls、all、result、results 满足 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 的预期契约
    assert calls == 1 and all(result is results[0] for result in results)
    # 核对 isinstance、Decimal、results[索引].data、results 满足 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates…
    assert isinstance(results[0].data['p']['models']['m']['cost']['input'], Decimal)
    # 核对 results、catalog.get 满足 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 的预期契约
    assert await catalog.get() is results[0]
    # 定义异步函数 failure，封装此处处理步骤
    async def failure():
        # 终止 failure 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError('broken')
    # 为 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(catalog, '_download', failure)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 通过
    with pytest.raises(ApiBoundaryError):
        # 等待 catalog.get 完成 test_cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 此阶段的边界操作
        await catalog.get(refresh=True)
    # 核对 results、catalog.get、results[索引].id 满足 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 的…
    assert await catalog.get(snapshot_id=results[0].id) is results[0]
    # 为 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(catalog, '_download', download)
    # 为 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 准备 raw 场景数据
    raw = b'{"p":{"models":{}}}'
    # 等待 catalog.get 完成 test_cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 此阶段的边界操作
    await catalog.get(refresh=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 通过
    with pytest.raises(ApiBoundaryError):
        # 等待 catalog.get 完成 test_cache_coalesces_refresh_retains_failed_snapshot_and_invalidates_old_id 此阶段的边界操作
        await catalog.get(snapshot_id=results[0].id)


# 验证 cache_total_timeout 场景，使用独立测试输入和断言
async def test_cache_total_timeout(monkeypatch):
    # 为 cache_total_timeout 准备 catalog 场景数据
    catalog = ModelsDevCache(timeout=0.01)
    # 定义异步函数 download，封装此处处理步骤
    async def download():
        # 等待 asyncio.sleep 完成 download 此阶段的边界操作
        await asyncio.sleep(1)
    # 为 cache_total_timeout 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(catalog, '_download', download)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cache_total_timeout 通过
    with pytest.raises(ApiBoundaryError):
        # 等待 catalog.get 完成 test_cache_total_timeout 此阶段的边界操作
        await catalog.get()
    # 核对 catalog.inflight 满足 cache_total_timeout 的预期契约
    assert catalog.inflight is None


# 验证 import_selection_requires_provider_snapshot_and_explicit_selection 场景，使用独立测试输入和断言
def test_import_selection_requires_provider_snapshot_and_explicit_selection():
    # 为 import_selection_requires_provider_snapshot_and_explicit_selection 准备 body 场景数据
    body = {'provider_id': 'p', 'snapshot_id': 'a' * 64,
            'selections': [{'model_id': 'namespace/model:variant', 'target_model': 'canonical'}]}
    # 核对 ModelsDevImport.model_validate(…).preview、ModelsDevImport.model_… 满足 import_selection_requires_provider_snapsh…
    assert ModelsDevImport.model_validate(body).preview is True
    # 逐轮处理 此处限定的输入，使 test_import_selection_requires_provider_snapshot_and_explicit_selection 按声明的范围推进
    for patch in ({'provider_id': ''}, {'selections': []}, {'snapshot_id': 'not-a-snapshot'}):
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 import_selection_requires_provider_snapshot_and_explicit_selection 通过
        with pytest.raises(ValueError):
            # 调用 ModelsDevImport.model_validate 完成 test_import_selection_requires_provider_snapshot_and_explicit_select…
            ModelsDevImport.model_validate({**body, **patch})


# 验证 fetch_size_limit_and_redirect_refusal 场景，使用独立测试输入和断言
async def test_fetch_size_limit_and_redirect_refusal(monkeypatch):

    # 依赖 httpx 的正式接口处理上游 HTTP 交互
    import httpx

    # 复用真实实现 app.domains.accounting.models_dev，避免在本模块复制其规则
    import app.domains.accounting.models_dev as module

    # 为 fetch_size_limit_and_redirect_refusal 准备 original_client 场景数据
    original_client = httpx.AsyncClient
    # 为 fetch_size_limit_and_redirect_refusal 准备 seen 场景数据
    seen = []
    # 定义异步函数 response，接收 request
    async def response(request):
        # 通过 seen.append 维护 response 的阶段集合，使后续成员处理基于最新状态
        seen.append(str(request.url))
        # 将 httpx.Response 交还调用方，作为 response 的处理结果
        return httpx.Response(200, content=b'x' * 100)
    # 为 fetch_size_limit_and_redirect_refusal 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module.httpx, 'AsyncClient', lambda **kwargs: original_client(
        **kwargs, transport=httpx.MockTransport(response)))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 fetch_size_limit_and_redirect_refusal 通过
    with pytest.raises(ApiBoundaryError):
        # 等待 ModelsDevCache(…).get 完成 test_fetch_size_limit_and_redirect_refusal 此阶段的边界操作
        await ModelsDevCache(max_bytes=50).get()
    # 核对 seen 满足 fetch_size_limit_and_redirect_refusal 的预期契约
    assert seen == ['https://models.dev/api.json']
    # 定义异步函数 redirect，接收 request
    async def redirect(request):
        # 将 httpx.Response 交还调用方，作为 redirect 的处理结果
        return httpx.Response(302, headers={'location': 'https://example.invalid/unsafe'})
    # 为 fetch_size_limit_and_redirect_refusal 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module.httpx, 'AsyncClient', lambda **kwargs: original_client(
        **kwargs, transport=httpx.MockTransport(redirect)))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 fetch_size_limit_and_redirect_refusal 通过
    with pytest.raises(ApiBoundaryError):
        # 等待 ModelsDevCache(…).get 完成 test_fetch_size_limit_and_redirect_refusal 此阶段的边界操作
        await ModelsDevCache().get()


# 验证 cold_sibling_worker_loads_only_same_snapshot 场景，使用独立测试输入和断言
async def test_cold_sibling_worker_loads_only_same_snapshot(monkeypatch):

    # 装配 hashlib 依赖，使 test_cold_sibling_worker_loads_only_same_snapshot 使用标准接口完成其职责
    import hashlib
    # 为 cold_sibling_worker_loads_only_same_snapshot 准备 catalog 场景数据
    catalog = ModelsDevCache()
    # 为 cold_sibling_worker_loads_only_same_snapshot 准备 raw 场景数据
    raw = b'{"p":{"models":{}}}'
    # 定义异步函数 download，封装此处处理步骤
    async def download():
        # 将 raw 交还调用方，作为 download 的处理结果
        return raw
    # 为 cold_sibling_worker_loads_only_same_snapshot 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(catalog, '_download', download)
    # 为 cold_sibling_worker_loads_only_same_snapshot 准备 expected 场景数据
    expected = hashlib.sha256(raw).hexdigest()
    # 核对 Await.id、expected、catalog.get 满足 cold_sibling_worker_loads_only_same_snapshot 的预期契约
    assert (await catalog.get(snapshot_id=expected)).id == expected
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cold_sibling_worker_loads_only_same_snapshot 通过
    with pytest.raises(ApiBoundaryError):
        # 等待 catalog.get 完成 test_cold_sibling_worker_loads_only_same_snapshot 此阶段的边界操作
        await catalog.get(snapshot_id='b' * 64)
