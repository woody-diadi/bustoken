"""真实 ASGI 路由回归框架错误状态与协议头的统一响应。"""

# 异步客户端只访问进程内应用，不启动服务或连接业务数据库。
from collections.abc import AsyncIterator

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI, HTTPException

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_http_exception_contract 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_http_exception_contract 使用标准接口完成其职责
import pytest_asyncio

# 装配 StarletteHTTPException 依赖，使 test_http_exception_contract 使用标准接口完成其职责
from starlette.exceptions import HTTPException as StarletteHTTPException

# 复用真实业务路由和异常处理器，避免伪造发生过 405 的接口。
from app.core.exceptions import global_exception_handler, http_exception_handler

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import auth, users


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """隔离基础设施，只保留真实路由匹配及统一错误转换。"""
    # 注册方式与主应用一致，错误方法在依赖执行前即被框架拒绝。
    application = FastAPI()
    # 调用 application.include_router 完成 client 此阶段的边界操作
    application.include_router(auth.router, prefix="/api/v1")
    # 调用 application.include_router 完成 client 此阶段的边界操作
    application.include_router(users.router)
    # 调用 application.add_exception_handler 完成 client 此阶段的边界操作
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)
    # 调用 application.add_exception_handler 完成 client 此阶段的边界操作
    application.add_exception_handler(Exception, global_exception_handler)

    # 验证 FastAPI 子类的字符串错误与认证协议头保持兼容。
    @application.get("/unauthorized")
    async def unauthorized() -> None:
        """返回带认证挑战头的已知错误。"""
        # 认证失败仍需由 HTTP 错误处理器保留原状态和头。
        raise HTTPException(401, "AUTH_TOKEN_MISSING", headers={"WWW-Authenticate": "Bearer"})

    # 框架异常也允许结构化 detail，不能强制转成字符串。
    @application.get("/structured")
    async def structured() -> None:
        """提供带结构化错误及协议头的 Starlette 异常。"""
        # 自定义重试头必须随统一包裹一起返回。
        raise StarletteHTTPException(429, {"reason": "limited"}, headers={"Retry-After": "5"})

    # 未预料异常继续走全局 500 兜底，不向客户端泄漏内部细节。
    @application.get("/unexpected")
    async def unexpected() -> None:
        """提供真正的服务器错误以验证兜底边界。"""
        # 该内容用于断言不会出现在客户端响应。
        raise RuntimeError("private-exception-detail")

    # 禁用异常透传，断言用户实际收到的响应。
    async with AsyncClient(
        transport=ASGITransport(app=application, raise_app_exceptions=False), base_url="http://test"
    ) as session:
        # 向调用方逐项交付 session
        yield session


# 三个曾实测失败的业务路径应由路由层返回 405 及允许的方法。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        ("/api/v1/auth/login", "POST"),
        ("/api/v1/auth/change-password", "PUT"),
        ("/api/v1/users/6/limits", "PATCH"),
    ],
)
async def test_wrong_method_preserves_405_and_allow(client: AsyncClient, path: str, allowed: str) -> None:
    """框架生成的父类异常不能落入 500 兜底。"""
    # GET 不执行任何写入处理器或身份查询。
    response = await client.get(path)
    # 核对 response.status_code、response.json 满足 wrong_method_preserves_405_and_allow 的预期契约
    assert response.status_code == response.json()["code"] == 405
    # 核对 allowed、response.headers[索引].split、response.headers 满足 wrong_method_preserves_405_and_allow 的预期契约
    assert allowed in response.headers["allow"].split(", ")


@pytest.mark.asyncio
async def test_missing_route_stays_404(client: AsyncClient) -> None:
    """确认同类框架 404 也保持正确语义。"""
    # 不存在的路径无需身份与数据库参与。
    response = await client.get("/api/v1/does-not-exist")
    # 核对 response.status_code、response.json 满足 missing_route_stays_404 的预期契约
    assert response.status_code == response.json()["code"] == 404


@pytest.mark.asyncio
async def test_authentication_error_preserves_challenge(client: AsyncClient) -> None:
    """已有 FastAPI 异常、翻译错误码及认证头保持兼容。"""
    # 字符串错误仍由统一错误构造器翻译并保留稳定错误码。
    response = await client.get("/unauthorized")
    # 核对 response.status_code 满足 authentication_error_preserves_challenge 的预期契约
    assert response.status_code == 401
    # 核对 response.headers 满足 authentication_error_preserves_challenge 的预期契约
    assert response.headers["www-authenticate"] == "Bearer"
    # 核对 response.json 满足 authentication_error_preserves_challenge 的预期契约
    assert response.json()["data"]["error_code"] == "AUTH_TOKEN_MISSING"


@pytest.mark.asyncio
async def test_structured_error_preserves_detail_and_headers(client: AsyncClient) -> None:
    """结构化 detail 和重试头不会在错误包裹中丢失。"""
    # 标准 HTTP 父类直接抛错与框架路由错误使用同一处理器。
    response = await client.get("/structured")
    # 核对 response.status_code 满足 structured_error_preserves_detail_and_headers 的预期契约
    assert response.status_code == 429
    # 核对 response.headers 满足 structured_error_preserves_detail_and_headers 的预期契约
    assert response.headers["retry-after"] == "5"
    # 核对 response.json 满足 structured_error_preserves_detail_and_headers 的预期契约
    assert response.json()["message"] == {"reason": "limited"}


@pytest.mark.asyncio
async def test_unexpected_failure_remains_private_500(client: AsyncClient) -> None:
    """真正的未预料错误仍有跟踪编号并隐藏内部细节。"""
    # 只改变标准 HTTP 错误，不削弱 500 的可观测性与脱敏。
    response = await client.get("/unexpected")
    # 核对 response.status_code、response.json 满足 unexpected_failure_remains_private_500 的预期契约
    assert response.status_code == response.json()["code"] == 500
    # 核对 response.json 满足 unexpected_failure_remains_private_500 的预期契约
    assert response.json()["trace_id"]
    # 核对 response.text 满足 unexpected_failure_remains_private_500 的预期契约
    assert "private-exception-detail" not in response.text
