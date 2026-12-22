"""Synthetic provider failures must not disclose gateway-owned credentials.

The provider/orchestration boundary is replaced; production HTTP rendering,
error mapping and SSE framing remain real. No external supplier is contacted.
"""

# 装配 json 依赖，使 test_gateway_error_redaction 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_gateway_error_redaction 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_gateway_error_redaction 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_gateway_error_redaction 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import UpstreamResponseError

# 复用真实实现 app.domains.supply.error_mapping，避免在本模块复制其规则
from app.domains.supply.error_mapping import ResponseErrorMapper


# 为 gateway_error_redaction 准备 SENTINEL 场景数据
SENTINEL = 'sk-security-lab-inert-provider-credential-0123456789'
# 为 gateway_error_redaction 准备 CASES 场景数据
CASES = [
    ('/v1/chat/completions', {'model': 'security-mock', 'messages': []}, {'Authorization': 'Bearer inert-client-key'}),
    ('/v1/responses', {'model': 'security-mock', 'input': 'hello'}, {'Authorization': 'Bearer inert-client-key'}),
    ('/v1/messages', {'model': 'security-mock', 'messages': [], 'max_tokens': 8},
     {'x-api-key': 'inert-client-key', 'anthropic-version': '2023-06-01'}),
]


# 验证 mock_provider_error_redacts_credentials_in_http_response 场景，使用独立测试输入和断言
@pytest.mark.parametrize(('path', 'body', 'headers'), CASES)
@pytest.mark.parametrize('kind', ['json', 'text', 'http200error'])
async def test_mock_provider_error_redacts_credentials_in_http_response(monkeypatch, path, body, headers, kind):
    # 为 mock_provider_error_redacts_credentials_in_http_response 准备 payload 场景数据
    payload = {'error': {'code': 'mock_provider_error', 'message': 'Rejected Bearer ' + SENTINEL,
                         'diagnostic': {'api_key': SENTINEL, 'refresh_token': 'inert-refresh-secret'}}}
    # 为 mock_provider_error_redacts_credentials_in_http_response 准备 raw 场景数据
    raw = json.dumps(payload).encode() if kind != 'text' else ('Rejected Bearer ' + SENTINEL).encode()
    # 依据 kind 区分处理路径，保证 test_mock_provider_error_redacts_credentials_in_http_response 只执行适用分支
    if kind == 'http200error':
        # 为 mock_provider_error_redacts_credentials_in_http_response 准备 handler 场景数据
        handler = AsyncMock(return_value=SimpleNamespace(data=payload, status_code=200, headers={}))
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 mock_provider_error_redacts_credentials_in_http_response 准备 handler 场景数据
        handler = AsyncMock(side_effect=UpstreamResponseError(429, raw,
            {'retry-after': '3', 'authorization': 'Bearer ' + SENTINEL, 'set-cookie': 'inert-cookie-secret'}))
    # 为 mock_provider_error_redacts_credentials_in_http_response 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, 'build_runtime', AsyncMock(return_value={}))
    # 为 mock_provider_error_redacts_credentials_in_http_response 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, 'GatewayOrchestrator', lambda _: SimpleNamespace(handle_non_stream=handler))
    # 为 mock_provider_error_redacts_credentials_in_http_response 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, 'load_mapper', AsyncMock(return_value=ResponseErrorMapper()))
    # 为 mock_provider_error_redacts_credentials_in_http_response 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_mock_provider_error_redacts_credentials_in_http_response 此阶段的边界操作
    app.include_router(proxy_api.router)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        # 保留 response 的实际执行结果，供 mock_provider_error_redacts_credentials_in_http_response 核对行为
        response = await client.post(path, json=body, headers=headers)
    # 核对 response.status_code、kind 满足 mock_provider_error_redacts_credentials_in_http_response 的预期契约
    assert response.status_code == (200 if kind == 'http200error' else 429)
    # 核对 SENTINEL、response.text 满足 mock_provider_error_redacts_credentials_in_http_response 的预期契约
    assert SENTINEL not in response.text, 'provider credentials must not be relayed to a client'
    # 核对 response.text 满足 mock_provider_error_redacts_credentials_in_http_response 的预期契约
    assert 'inert-refresh-secret' not in response.text
    # 核对 response.headers 满足 mock_provider_error_redacts_credentials_in_http_response 的预期契约
    assert 'authorization' not in response.headers
    # 核对 response.headers 满足 mock_provider_error_redacts_credentials_in_http_response 的预期契约
    assert 'set-cookie' not in response.headers
    # 依据 kind 区分处理路径，保证 test_mock_provider_error_redacts_credentials_in_http_response 只执行适用分支
    if kind != 'http200error':
        # 核对 response.headers 满足 mock_provider_error_redacts_credentials_in_http_response 的预期契约
        assert response.headers['retry-after'] == '3'
    # 依据 kind 区分处理路径，保证 test_mock_provider_error_redacts_credentials_in_http_response 只执行适用分支
    if kind != 'text':
        # 核对 response.json 满足 mock_provider_error_redacts_credentials_in_http_response 的预期契约
        assert response.json()['error']['code'] == 'mock_provider_error'


# 验证 mock_provider_sse_error_is_redacted_but_normal_output_is_unchanged 场景，使用独立测试输入和断言
@pytest.mark.parametrize('newline', [b'\n', b'\r\n', b'\r'])
async def test_mock_provider_sse_error_is_redacted_but_normal_output_is_unchanged(newline):
    # 为 mock_provider_sse_error_is_redacted_but_normal_output_is_unchanged 准备 normal 场景数据
    normal = b'data: {"choices":[{"delta":{"content":"ordinary model text"}}]}' + newline * 2
    # 为 mock_provider_sse_error_is_redacted_but_normal_output_is_unchanged 准备 error 场景数据
    error = (b'event: error' + newline + b': Bearer ' + SENTINEL.encode() + newline
             + b'data: ' + json.dumps({'error': {'code': 'mock_provider_error',
               'message': 'Rejected Bearer ' + SENTINEL, 'api_key': SENTINEL}}).encode() + newline * 2)

    # 定义异步函数 source，封装此处处理步骤
    async def source():
        # 向调用方逐项交付 normal
        yield normal
        # Deliberately split a credential and event delimiter across network chunks.
        for offset in range(0, len(error), 13):
            # 向调用方逐项交付 error[offset:offset + 13]
            yield error[offset:offset + 13]

    # 按此处筛选与映射规则准备 chunks，限定后续处理的数据范围
    chunks = [chunk async for chunk in proxy_api._traced_sse_chunks(source(), ResponseErrorMapper())]
    # 核对 normal、chunks 满足 mock_provider_sse_error_is_redacted_but_normal_output_is_unchanged 的预期契约
    assert chunks[0] == normal
    # 保留 result 的实际执行结果，供 mock_provider_sse_error_is_redacted_but_normal_output_is_unchanged 核对行为
    result = b''.join(chunks[1:])
    # 核对 result、SENTINEL.encode 满足 mock_provider_sse_error_is_redacted_but_normal_output_is_unchanged 的预期契约
    assert SENTINEL.encode() not in result, 'provider credentials must not leak in SSE data or comments'
    # 核对 result 满足 mock_provider_sse_error_is_redacted_but_normal_output_is_unchanged 的预期契约
    assert b'mock_provider_error' in result


# 验证 normal_http_model_response_is_unchanged 场景，使用独立测试输入和断言
async def test_normal_http_model_response_is_unchanged():
    # 为 normal_http_model_response_is_unchanged 准备 payload 场景数据
    payload = {'choices': [{'message': {'role': 'assistant', 'content': 'literal api_key=example'}}]}
    # 保留 response 的实际执行结果，供 normal_http_model_response_is_unchanged 核对行为
    response = proxy_api._mapped_json_response(payload, 200, {}, ResponseErrorMapper())
    # 核对 payload、json.loads、response.body 满足 normal_http_model_response_is_unchanged 的预期契约
    assert json.loads(response.body) == payload
