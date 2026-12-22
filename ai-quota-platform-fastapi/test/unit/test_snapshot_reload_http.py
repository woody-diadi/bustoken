"""Reload overload uses real protocol routes and never suggests replay after upstream dispatch."""

# Only runtime dispatch is synthetic; request parsing, protocol errors and dispatch ownership are real.
from types import SimpleNamespace

# 装配 AsyncMock, Mock 依赖，使 test_snapshot_reload_http 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_snapshot_reload_http 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.database_overload，避免在本模块复制其规则
from app.core.database_overload import mark_upstream_started

# 复用真实实现 app.core.snapshot_cache，避免在本模块复制其规则
from app.core.snapshot_cache import SnapshotLoadUnavailable

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


@pytest.mark.parametrize("path", ["/v1/chat/completions", "/v1/responses", "/v1/messages"])
@pytest.mark.parametrize("language", ["en", "zh-CN"])
@pytest.mark.parametrize("started", [False, True])
async def test_reload_failure_protocol_and_retry_boundary(monkeypatch, path, language, started) -> None:
    """Pre-upstream overload is localized 503; possible consumption retains the failure path."""
    # 为 reload_failure_protocol_and_retry_boundary 准备 failure 场景数据
    failure = SnapshotLoadUnavailable("busy")

    # 定义异步函数 fail，封装此处处理步骤
    async def fail(**_kwargs):
        # Exercise the actual shared dispatch marker used by network work and child tasks.
        if started:
            # 调用 mark_upstream_started 完成 fail 此阶段的边界操作
            mark_upstream_started()
        # 终止 fail 此条失败路径，将异常交给调用方决定后续处理
        raise failure

    # 为 reload_failure_protocol_and_retry_boundary 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value=SimpleNamespace()))
    # 为 reload_failure_protocol_and_retry_boundary 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", Mock(return_value=SimpleNamespace(handle_non_stream=fail)))
    # 为 reload_failure_protocol_and_retry_boundary 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_reload_failure_protocol_and_retry_boundary 此阶段的边界操作
    app.include_router(proxy_api.router)
    # No background audit or provider is started by this isolated HTTP app.
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        # 保留 response 的实际执行结果，供 reload_failure_protocol_and_retry_boundary 核对行为
        response = await client.post(
            path,
            headers={
                "Authorization": "Bearer synthetic",
                "x-api-key": "synthetic",
                "anthropic-version": "2023-06-01",
                "Accept-Language": language,
            },
            json={"model": "synthetic", "messages": [], "input": "x", "max_tokens": 1},
        )
    # 依据 started 区分处理路径，保证 test_reload_failure_protocol_and_retry_boundary 只执行适用分支
    if started:
        # A previous billable attempt cannot be relabeled as harmless overload.
        assert response.status_code == 500 and "Retry-After" not in response.headers
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 response.status_code 满足 reload_failure_protocol_and_retry_boundary 的预期契约
        assert response.status_code == 503
        # 核对 response.headers 满足 reload_failure_protocol_and_retry_boundary 的预期契约
        assert response.headers["Retry-After"] == "1" and response.headers["Cache-Control"] == "no-store"
        # 核对 response.json 满足 reload_failure_protocol_and_retry_boundary 的预期契约
        assert response.json()["error"]["code"] == "SNAPSHOT_RELOAD_UNAVAILABLE"
        # 核对 get_message、language、response.json 满足 reload_failure_protocol_and_retry_boundary 的预期契约
        assert response.json()["error"]["message"] == get_message("SNAPSHOT_RELOAD_UNAVAILABLE", lang=language)
