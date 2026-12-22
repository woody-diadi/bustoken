"""Explore hostile upstream catalogs and concurrent browser cancellation boundaries."""

# 装配 asyncio 依赖，使 test_models_dev_adversarial 使用标准接口完成其职责
import asyncio

# 装配 Decimal, localcontext 依赖，使 test_models_dev_adversarial 使用标准接口完成其职责
from decimal import Decimal, localcontext

# 装配 json 依赖，使 test_models_dev_adversarial 使用标准接口完成其职责
import json

# 装配 pytest 依赖，使 test_models_dev_adversarial 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.models_dev，避免在本模块复制其规则
from app.domains.accounting.models_dev import ModelsDevCache, converted_row, page_models

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError


# 验证 hostile_refresh_rejected_before_replacing_usable_snapshot 场景，使用独立测试输入和断言
@pytest.mark.parametrize('raw', [
    b'{"p":{"models":[]}}',
    b'{"p":{"models":{"m":false}}}',
    b'{"p":{"models":{"m":{"experimental":"x"}}}}',
    b'{"p":{"models":{"m":{"experimental":{"modes":{"fast":{"provider":{"body":[]}}}}}}}}',
    b'{"p":{"models":{"m":{"cost":{"input":100,"input":0}}}}}',
    b'{"p":{"models":{"m":{"cost":{"input":1e9999999999999999999}}}}}',
    b'{"p":' + b'[' * 30000 + b'0' + b']' * 30000 + b'}',
])
async def test_hostile_refresh_rejected_before_replacing_usable_snapshot(monkeypatch, raw):
    # 为 hostile_refresh_rejected_before_replacing_usable_snapshot 准备 cache 场景数据
    cache = ModelsDevCache()
    # 定义异步函数 download，封装此处处理步骤
    async def download():
        # 将 此分支约定的值 交还调用方，作为 download 的处理结果
        return b'{"p":{"models":{"safe":{"cost":{"input":1}}}}}'
    # 为 hostile_refresh_rejected_before_replacing_usable_snapshot 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(cache, '_download', download)
    # 为 hostile_refresh_rejected_before_replacing_usable_snapshot 准备 safe 场景数据
    safe = await cache.get()
    # 定义异步函数 hostile，封装此处处理步骤
    async def hostile():
        # 将 raw 交还调用方，作为 hostile 的处理结果
        return raw
    # 为 hostile_refresh_rejected_before_replacing_usable_snapshot 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(cache, '_download', hostile)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 hostile_refresh_rejected_before_replacing_usable_snapshot 通过
    with pytest.raises(ApiBoundaryError) as failure:
        # 等待 cache.get 完成 test_hostile_refresh_rejected_before_replacing_usable_snapshot 此阶段的边界操作
        await cache.get(refresh=True)
    # 核对 failure.value.status_code 满足 hostile_refresh_rejected_before_replacing_usable_snapshot 的预期契约
    assert failure.value.status_code == 503
    # 核对 safe、cache.get、safe.id 满足 hostile_refresh_rejected_before_replacing_usable_snapshot 的预期契约
    assert await cache.get(snapshot_id=safe.id) is safe
    # 核对 page_models、safe 满足 hostile_refresh_rejected_before_replacing_usable_snapshot 的预期契约
    assert page_models(safe, 'p')['items'][0]['prices']['input_tokens']['price'] == '1'


# 验证 conflicting_fast_metadata_is_visible_but_blocked 场景，使用独立测试输入和断言
async def test_conflicting_fast_metadata_is_visible_but_blocked(monkeypatch):
    # 为 conflicting_fast_metadata_is_visible_but_blocked 准备 cache 场景数据
    cache = ModelsDevCache()
    # 定义异步函数 download，封装此处处理步骤
    async def download():
        # 将 json.dumps(…).encode、json.dumps 交还调用方，作为 download 的处理结果
        return json.dumps({'p': {'models': {'m': {'cost': {'input': 1}, 'experimental': {'modes': {'fast': {
            'service_tier': 'priority', 'provider': {'body': {'service_tier': 'default'}}, 'cost': {'input': 10},
        }}}}}}}).encode()
    # 为 conflicting_fast_metadata_is_visible_but_blocked 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(cache, '_download', download)
    # 为 conflicting_fast_metadata_is_visible_but_blocked 准备 page 场景数据
    page = page_models(await cache.get(), 'p', tier='priority')
    # 核对 page 满足 conflicting_fast_metadata_is_visible_but_blocked 的预期契约
    assert page['total'] == 1 and page['items'][0]['blockers']


# 验证 valid_database_decimals_do_not_depend_on_ambient_context 场景，使用独立测试输入和断言
@pytest.mark.parametrize('value,expected', [
    ('999999999999.999999999999', '999999999999.999999999999'),
    ('0.000000000001', '0.000000000001'), ('-0', '0'), ('0E-999999999', '0'),
])
def test_valid_database_decimals_do_not_depend_on_ambient_context(value, expected):
    # 把资源使用限定在 localcontext() 内，退出时交还上下文管理器收尾
    with localcontext() as context:
        # 为 valid_database_decimals_do_not_depend_on_ambient_context 准备 (context.prec, context.Emax, context.Emin) 场景数据
        context.prec, context.Emax, context.Emin = 4, 5, -5
        # 为 valid_database_decimals_do_not_depend_on_ambient_context 准备 row 场景数据
        row = converted_row('p', 'm', {}, 'default', {'input': Decimal(value)})
    # 核对 row 满足 valid_database_decimals_do_not_depend_on_ambient_context 的预期契约
    assert row['blockers'] == []
    # 核对 expected、row 满足 valid_database_decimals_do_not_depend_on_ambient_context 的预期契约
    assert row['prices']['input_tokens']['price'] == expected


# 验证 cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 场景，使用独立测试输入和断言
async def test_cancelled_waiter_does_not_cancel_coalesced_catalog_fetch(monkeypatch):
    # 为 cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 准备 cache 场景数据
    cache = ModelsDevCache()
    # 为 cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 准备 release 场景数据
    release = asyncio.Event()
    # 为 cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 准备 started 场景数据
    started = asyncio.Event()
    # 为 cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 准备 calls 场景数据
    calls = 0
    # 定义异步函数 download，封装此处处理步骤
    async def download():
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 调用 started.set 完成 download 此阶段的边界操作
        started.set()
        # 等待 release.wait 完成 download 此阶段的边界操作
        await release.wait()
        # 将 此分支约定的值 交还调用方，作为 download 的处理结果
        return b'{"p":{"models":{}}}'
    # 为 cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(cache, '_download', download)
    # 为 cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 准备 abandoned 场景数据
    abandoned = asyncio.create_task(cache.get(refresh=True))
    # 等待 started.wait 完成 test_cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 此阶段的边界操作
    await started.wait()
    # 为 cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 准备 retained 场景数据
    retained = asyncio.create_task(cache.get(refresh=True))
    # 调用 abandoned.cancel 完成 test_cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 此阶段的边界操作
    abandoned.cancel()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 通过
    with pytest.raises(asyncio.CancelledError):
        # 求值 await abandoned
        await abandoned
    # 调用 release.set 完成 test_cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 此阶段的边界操作
    release.set()
    # 核对 Await.data、retained 满足 cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 的预期契约
    assert (await retained).data == {'p': {'models': {}}}
    # 核对 calls、cache.inflight 满足 cancelled_waiter_does_not_cancel_coalesced_catalog_fetch 的预期契约
    assert calls == 1 and cache.inflight is None


# 验证 compressed_response_limit_counts_decoded_bytes 场景，使用独立测试输入和断言
async def test_compressed_response_limit_counts_decoded_bytes(monkeypatch):

    # 装配 gzip 依赖，使 test_compressed_response_limit_counts_decoded_bytes 使用标准接口完成其职责
    import gzip

    # 依赖 httpx 的正式接口处理上游 HTTP 交互
    import httpx

    # 复用真实实现 app.domains.accounting.models_dev，避免在本模块复制其规则
    import app.domains.accounting.models_dev as module

    # 为 compressed_response_limit_counts_decoded_bytes 准备 client 场景数据
    client = httpx.AsyncClient
    # A tiny compressed network body must not evade the catalog byte budget.
    compressed = gzip.compress(b'{"p":{"name":"' + b'x' * 100000 + b'","models":{}}}')
    # 核对 len、compressed 满足 compressed_response_limit_counts_decoded_bytes 的预期契约
    assert len(compressed) < 1024
    # 定义异步函数 response，接收 request
    async def response(request):
        # 将 httpx.Response、compressed 交还调用方，作为 response 的处理结果
        return httpx.Response(200, content=compressed, headers={'content-encoding': 'gzip'})
    # 为 compressed_response_limit_counts_decoded_bytes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module.httpx, 'AsyncClient', lambda **kwargs: client(
        **kwargs, transport=httpx.MockTransport(response)))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 compressed_response_limit_counts_decoded_bytes 通过
    with pytest.raises(ApiBoundaryError) as failure:
        # 等待 ModelsDevCache(…).get 完成 test_compressed_response_limit_counts_decoded_bytes 此阶段的边界操作
        await ModelsDevCache(max_bytes=1024).get()
    # 核对 failure.value.status_code 满足 compressed_response_limit_counts_decoded_bytes 的预期契约
    assert failure.value.status_code == 503


# 验证 partial_body_timeout_does_not_replace_previous_snapshot 场景，使用独立测试输入和断言
async def test_partial_body_timeout_does_not_replace_previous_snapshot(monkeypatch):

    # 依赖 httpx 的正式接口处理上游 HTTP 交互
    import httpx

    # 复用真实实现 app.domains.accounting.models_dev，避免在本模块复制其规则
    import app.domains.accounting.models_dev as module

    # 为 partial_body_timeout_does_not_replace_previous_snapshot 准备 client 场景数据
    client = httpx.AsyncClient
    # 为 partial_body_timeout_does_not_replace_previous_snapshot 准备 catalog 场景数据
    catalog = ModelsDevCache(timeout=0.02)
    # 定义 SlowBody，集中描述该类型的数据与行为
    class SlowBody(httpx.AsyncByteStream):
        # 定义异步函数 __aiter__，接收 self
        async def __aiter__(self):
            # 向调用方逐项交付 b'{"p":'
            yield b'{"p":'
            # 等待 asyncio.sleep 完成 __aiter__ 此阶段的边界操作
            await asyncio.sleep(1)
            # 向调用方逐项交付 b'{}}'
            yield b'{}}'
    # 定义异步函数 response，接收 request
    async def response(request):
        # 将 httpx.Response、SlowBody 交还调用方，作为 response 的处理结果
        return httpx.Response(200, stream=SlowBody())
    # 为 partial_body_timeout_does_not_replace_previous_snapshot 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module.httpx, 'AsyncClient', lambda **kwargs: client(
        **kwargs, transport=httpx.MockTransport(response)))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 partial_body_timeout_does_not_replace_previous_snapshot 通过
    with pytest.raises(ApiBoundaryError):
        # 等待 catalog.get 完成 test_partial_body_timeout_does_not_replace_previous_snapshot 此阶段的边界操作
        await catalog.get()
    # 核对 catalog.snapshot、catalog.inflight 满足 partial_body_timeout_does_not_replace_previous_snapshot 的预期契约
    assert catalog.snapshot is None and catalog.inflight is None
