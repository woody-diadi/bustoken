"""匿名功能发现、预期拒绝日志与 SSO 双因素策略的实际边界回归。"""

# 使用真实 ASGI/ORM 与签名许可，只隔离外部认证、会话存储和故障注入。
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 test_commercial_availability 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 json 依赖，使 test_commercial_availability 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 test_commercial_availability 使用标准接口完成其职责
import logging

# 装配 SimpleNamespace 依赖，使 test_commercial_availability 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_commercial_availability 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Depends, FastAPI, HTTPException

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.exceptions import RequestValidationError

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_commercial_availability 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import OperationalError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 装配 StarletteHTTPException 依赖，使 test_commercial_availability 使用标准接口完成其职责
from starlette.exceptions import HTTPException as StarletteHTTPException

# 复用真实实现 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import ItemLogSampler, log_item_result, pass_log_context

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import database

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import (
    BusinessError,
    business_error_handler,
    global_exception_handler,
    http_exception_handler,
    request_validation_error_handler,
    supply_api_error_handler,
)

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import TraceMiddleware

# 复用真实实现 app.core.request_body，避免在本模块复制其规则
from app.core.request_body import InputBoundaryError, input_exception_handler

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import management_api

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import SSOConfig

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import auth

# 复用真实实现 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicensingError

# 复用真实实现 app.domains.platform.schemas.auth，避免在本模块复制其规则
from app.domains.platform.schemas.auth import LoginRequest

# 复用真实实现 app.domains.platform.services.licensing_enforcement，避免在本模块复制其规则
from app.domains.platform.services.licensing_enforcement import licensing_error_handler

# 复用真实实现 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import SupplyApiError

# 复用真实实现 test.unit.test_be08_auth_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_auth_api_matrix import _Session

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import request

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p2，避免在本模块复制其规则
from test.unit.test_licensing_p2 import admission_db as admission_db

# 复用真实实现 test.unit.test_licensing_p2，避免在本模块复制其规则
from test.unit.test_licensing_p2 import api_for, install

# 复用真实实现 test.unit.test_licensing_p2，避免在本模块复制其规则
from test.unit.test_licensing_p2 import issuer as issuer

# 复用真实实现 test.unit.test_two_factor，避免在本模块复制其规则
from test.unit.test_two_factor import user


async def test_anonymous_discovery_hides_only_missing_sso(
    admission_db: AsyncSession, issuer: Issuer, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """反复匿名访问社区登录页没有异常；有授权的空配置与有入口可区分。"""
    # 任何认证依赖或外部调用都表明匿名发现错误地进入了真实登录流程。
    api = api_for(admission_db, "admin")
    # 为 test_anonymous_discovery_hides_only_missing_sso 绑定 api.dependency_overrides[get_current_user] 回调，使后续调用复用同一处理规则
    api.dependency_overrides[get_current_user] = lambda: pytest.fail("SSO discovery must be anonymous")
    # 为 anonymous_discovery_hides_only_missing_sso 准备 external 场景数据
    external = AsyncMock(side_effect=AssertionError("discovery must not contact IdP or Redis"))
    # 为 anonymous_discovery_hides_only_missing_sso 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "get_redis", external)
    # 为 anonymous_discovery_hides_only_missing_sso 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "_sso_client", external)
    # 调用 caplog.set_level 完成 test_anonymous_discovery_hides_only_missing_sso 此阶段的边界操作
    caplog.set_level(logging.INFO)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        # 社区许可有效而没有 SSO，反复发现不会留下 ERROR 或创建提供方数据。
        for _ in range(3):
            # 保留 response 的实际执行结果，供 anonymous_discovery_hides_only_missing_sso 核对行为
            response = await client.get("/auth/sso/providers")
            # 核对 response.status_code 满足 anonymous_discovery_hides_only_missing_sso 的预期契约
            assert response.status_code == 200
            # 核对 response.json 满足 anonymous_discovery_hides_only_missing_sso 的预期契约
            assert response.json()["data"] == {
                "providers": [],
                "availability": "not_authorized",
                "reason_code": "LICENSE_COMPONENT_NOT_AUTHORIZED",
            }
        # 核对 admission_db.scalar、select(…).select_from、SSOConfig、select、func.… 满足 anonymous_discovery_hides_only_missin…
        assert await admission_db.scalar(select(func.count()).select_from(SSOConfig)) == 0
        # 核对 any、record.levelno、logging.ERROR、caplog.records 满足 anonymous_discovery_hides_only_missing_sso 的预期契约
        assert not any(record.levelno >= logging.ERROR for record in caplog.records)
        # 拥有组件但尚未配置时同样返回空列表，并明确区分原因。
        await install(admission_db, issuer, components=["integrations.sso"])
        # 保留 response 的实际执行结果，供 anonymous_discovery_hides_only_missing_sso 核对行为
        response = await client.get("/auth/sso/providers")
        # 核对 response.json 满足 anonymous_discovery_hides_only_missing_sso 的预期契约
        assert response.json()["data"] == {"providers": [], "availability": "not_configured", "reason_code": None}
        # 为 anonymous_discovery_hides_only_missing_sso 准备 config 场景数据
        config = SSOConfig(
            enterprise_id=10,
            code="test-idp",
            name="Test SSO",
            client_id="test-client",
            redirect_uri="https://test.invalid/callback",
            enabled=True,
        )
        # 通过 admission_db.add 维护 test_anonymous_discovery_hides_only_missing_sso 的阶段集合，使后续成员处理基于最新状态
        admission_db.add(config)
        # 提交事务，使本次数据库变更生效
        await admission_db.commit()
        # 保留 response 的实际执行结果，供 anonymous_discovery_hides_only_missing_sso 核对行为
        response = await client.get("/auth/sso/providers")
        # 核对 response.json 满足 anonymous_discovery_hides_only_missing_sso 的预期契约
        assert response.json()["data"]["availability"] == "available"
        # 核对 config.id、response.json 满足 anonymous_discovery_hides_only_missing_sso 的预期契约
        assert response.json()["data"]["providers"] == [
            {"id": config.id, "code": "test-idp", "name": "Test SSO", "provider_type": "oidc"}
        ]
    # 核对 anonymous_discovery_hides_only_missing_sso 的调用或失败契约，防止仅返回成功而漏验副作用
    external.assert_not_awaited()


# 拒绝原因必须精确匹配；不能把其他 403 或真实故障转换为 200 空列表。
@pytest.mark.parametrize(
    "failure,status",
    [
        (LicensingError("LICENSE_EXPIRED", 403), 403),
        (LicensingError("LICENSE_USER_LIMIT_EXCEEDED", 403), 403),
        (LicensingError("LICENSE_CHECK_UNAVAILABLE", 503), 503),
        (LicensingError("LICENSE_COMPONENT_NOT_AUTHORIZED", 503), 503),
        (OperationalError("SELECT", {}, RuntimeError("database unavailable")), 500),
    ],
)
async def test_discovery_preserves_real_failures(
    admission_db: AsyncSession, monkeypatch: pytest.MonkeyPatch, failure: Exception, status: int
) -> None:
    """匿名接口仍明确暴露失效与故障，避免错误状态被空提供方掩盖。"""
    # 注入授权检查边界的确定性故障，响应仍由生产处理器渲染。
    monkeypatch.setattr(auth, "require_components", AsyncMock(side_effect=failure))
    # 为 discovery_preserves_real_failures 准备 api 场景数据
    api = api_for(admission_db, "admin")
    # 调用 api.add_exception_handler 完成 test_discovery_preserves_real_failures 此阶段的边界操作
    api.add_exception_handler(Exception, global_exception_handler)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api, rais… 内，退出时交还上下文管理器收尾
    async with AsyncClient(
        transport=ASGITransport(app=api, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        # 保留 response 的实际执行结果，供 discovery_preserves_real_failures 核对行为
        response = await client.get("/auth/sso/providers")
    # 核对 response.status_code、status 满足 discovery_preserves_real_failures 的预期契约
    assert response.status_code == status
    # 核对 response.json(…).get、response.json 满足 discovery_preserves_real_failures 的预期契约
    assert "providers" not in (response.json().get("data") or {})


async def test_unlicensed_sso_start_has_no_side_effects(
    admission_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """直接请求真实 SSO 操作仍为 403，凭据读取、外呼、state 写入均未发生。"""
    # 发现契约放宽不能削弱真正的商业操作守卫。
    external = AsyncMock(side_effect=AssertionError("unlicensed operation reached external services"))
    # 为 unlicensed_sso_start_has_no_side_effects 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "get_redis", external)
    # 为 unlicensed_sso_start_has_no_side_effects 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "_sso_client", external)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api_for(a… 内，退出时交还上下文管理器收尾
    async with AsyncClient(
        transport=ASGITransport(app=api_for(admission_db, "admin")), base_url="http://test"
    ) as client:
        # 保留 response 的实际执行结果，供 unlicensed_sso_start_has_no_side_effects 核对行为
        response = await client.get("/auth/sso/99/login/start")
    # 核对 response.status_code 满足 unlicensed_sso_start_has_no_side_effects 的预期契约
    assert response.status_code == 403
    # 核对 response.json 满足 unlicensed_sso_start_has_no_side_effects 的预期契约
    assert response.json()["data"]["reason_code"] == "LICENSE_COMPONENT_NOT_AUTHORIZED"
    # 核对 admission_db.new、admission_db.dirty 满足 unlicensed_sso_start_has_no_side_effects 的预期契约
    assert not admission_db.new and not admission_db.dirty
    # 核对 unlicensed_sso_start_has_no_side_effects 的调用或失败契约，防止仅返回成功而漏验副作用
    external.assert_not_awaited()


async def test_sso_two_factor_setting_persists_and_obeys_component_guard(
    admission_db: AsyncSession, issuer: Issuer
) -> None:
    """真实管理接口保存开关；撤权后无法改策略，但纯停用继续可用。"""
    # 建立已有配置后走实际 PUT 路由，避免字段校验仅存在于孤立模型中。
    config = SSOConfig(
        id=77,
        enterprise_id=10,
        code="policy-idp",
        name="Policy IdP",
        client_id="test",
        redirect_uri="https://test.invalid/callback",
        enabled=True,
    )
    # 通过 admission_db.add 维护 test_sso_two_factor_setting_persists_and_obeys_component_guard 的阶段集合，使后续成员处理基于最新状态
    admission_db.add(config)
    # 提交事务，使本次数据库变更生效
    await admission_db.commit()
    # 等待 install 完成 test_sso_two_factor_setting_persists_and_obeys_component_guard 此阶段的边界操作
    await install(admission_db, issuer, components=["integrations.sso"])
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api_for(a… 内，退出时交还上下文管理器收尾
    async with AsyncClient(
        transport=ASGITransport(app=api_for(admission_db, "admin")), base_url="http://test"
    ) as client:
        # 为 sso_two_factor_setting_persists_and_obeys_component_guard 准备 path 场景数据
        path = "/api/v1/management/sso-configs/77"
        # 为 sso_two_factor_setting_persists_and_obeys_component_guard 准备 changed 场景数据
        changed = await client.put(path, json={"require_two_factor": False})
        # 核对 changed.status_code、changed.json 满足 sso_two_factor_setting_persists_and_obeys_component_guard 的预期契约
        assert changed.status_code == 200 and changed.json()["data"]["require_two_factor"] is False
        # 缩减组件后，包含停用的混合更新也不能夹带新的认证策略。
        await install(admission_db, issuer, components=[], revision=2)
        # 逐轮处理 此处限定的输入，使 test_sso_two_factor_setting_persists_and_obeys_component_guard 按声明的范围推进
        for body in ({"require_two_factor": True}, {"enabled": False, "require_two_factor": True}):
            # 为 sso_two_factor_setting_persists_and_obeys_component_guard 准备 denied 场景数据
            denied = await client.put(path, json=body)
            # 核对 denied.status_code 满足 sso_two_factor_setting_persists_and_obeys_component_guard 的预期契约
            assert denied.status_code == 403
            # 核对 denied.json 满足 sso_two_factor_setting_persists_and_obeys_component_guard 的预期契约
            assert denied.json()["data"]["reason_code"] == "LICENSE_COMPONENT_NOT_AUTHORIZED"
        # 核对 Await.status_code、client.put、path 满足 sso_two_factor_setting_persists_and_obeys_component_guard 的预期契约
        assert (await client.put(path, json={"enabled": False})).status_code == 200
    # 拒绝不改变策略，停用成功且没有顺便恢复或削弱 2FA 设置。
    await admission_db.refresh(config)
    # 核对 config.enabled、config.require_two_factor 满足 sso_two_factor_setting_persists_and_obeys_component_guard 的预期契约
    assert config.enabled is False and config.require_two_factor is False


# 保留状态码与清理语义，普通拒绝无 ERROR，数据库与授权服务故障仍有 ERROR。
@pytest.mark.parametrize(
    "failure,status,expected",
    [
        (HTTPException(401, "AUTH_TOKEN_EXPIRED"), 401, True),
        (HTTPException(403, "AUTH_PERMISSION_DENIED"), 403, True),
        (BusinessError("AUTH_PERMISSION_DENIED", 403), 403, True),
        (LicensingError("LICENSE_COMPONENT_NOT_AUTHORIZED", 403), 403, True),
        (SupplyApiError("forbidden", "permission denied", status_code=403), 403, True),
        (InputBoundaryError("REQUEST_BODY_TOO_LARGE", 413), 413, True),
        (RequestValidationError([], body={"password": "secret-test-body"}), 422, True),
        (LicensingError("LICENSE_CHECK_UNAVAILABLE", 503), 503, False),
        (OperationalError("SELECT", {}, RuntimeError("database unavailable")), 500, False),
        (RuntimeError("unexpected failure"), 500, False),
    ],
)
async def test_request_failure_logging_and_rollback(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    failure: Exception,
    status: int,
    expected: bool,
) -> None:
    """实际 get_db 依赖始终回滚与关闭，HTTP 日志包含安全原因与路由模板。"""
    # 会话替身仅观察清理次数；请求异常仍穿过真实 FastAPI 生命周期。
    session = SimpleNamespace(rollback=AsyncMock(), close=AsyncMock())

    @asynccontextmanager
    async def factory() -> AsyncIterator[SimpleNamespace]:
        """提供受测的请求级会话。"""
        # 不接触用户配置的业务数据库。
        yield session

    # 为 request_failure_logging_and_rollback 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "async_session", factory)
    # 为 request_failure_logging_and_rollback 准备 api 场景数据
    api = FastAPI()
    # 调用 api.add_exception_handler 完成 test_request_failure_logging_and_rollback 此阶段的边界操作
    api.add_exception_handler(StarletteHTTPException, http_exception_handler)
    # 调用 api.add_exception_handler 完成 test_request_failure_logging_and_rollback 此阶段的边界操作
    api.add_exception_handler(BusinessError, business_error_handler)
    # 调用 api.add_exception_handler 完成 test_request_failure_logging_and_rollback 此阶段的边界操作
    api.add_exception_handler(LicensingError, licensing_error_handler)
    # 与真实应用一样注册其余稳定的客户端拒绝，不把内部校验错误一起放行。
    api.add_exception_handler(SupplyApiError, supply_api_error_handler)
    # 调用 api.add_exception_handler 完成 test_request_failure_logging_and_rollback 此阶段的边界操作
    api.add_exception_handler(InputBoundaryError, input_exception_handler)
    # 调用 api.add_exception_handler 完成 test_request_failure_logging_and_rollback 此阶段的边界操作
    api.add_exception_handler(RequestValidationError, request_validation_error_handler)
    # 调用 api.add_exception_handler 完成 test_request_failure_logging_and_rollback 此阶段的边界操作
    api.add_exception_handler(Exception, global_exception_handler)

    @api.get("/protected/{ticket}")
    async def fail(ticket: str, db: AsyncSession = Depends(database.get_db)) -> None:
        """在得到会话后触发确定性拒绝或故障。"""
        # 路径值模拟敏感票据，日志应仅记录模板。
        raise failure

    # 调用 caplog.set_level 完成 test_request_failure_logging_and_rollback 此阶段的边界操作
    caplog.set_level(logging.INFO)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=TraceMidd… 内，退出时交还上下文管理器收尾
    async with AsyncClient(
        transport=ASGITransport(app=TraceMiddleware(api), raise_app_exceptions=False), base_url="http://test"
    ) as client:
        # 保留 response 的实际执行结果，供 request_failure_logging_and_rollback 核对行为
        response = await client.get("/protected/secret-ticket", headers={"X-Trace-ID": "availability-test"})
    # 核对 response.status_code、status 满足 request_failure_logging_and_rollback 的预期契约
    assert response.status_code == status
    # FastAPI 校验响应的 detail 结构保持不变；其余统一信封仍提供响应体编号。
    if isinstance(failure, RequestValidationError):
        # 核对 response.json 满足 request_failure_logging_and_rollback 的预期契约
        assert response.json()["detail"] == []
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 response.json 满足 request_failure_logging_and_rollback 的预期契约
        assert response.json()["trace_id"] == "availability-test"
    # 核对 response.headers 满足 request_failure_logging_and_rollback 的预期契约
    assert response.headers["x-trace-id"] == "availability-test"
    # 核对 request_failure_logging_and_rollback 的调用或失败契约，防止仅返回成功而漏验副作用
    session.rollback.assert_awaited_once()
    # 核对 request_failure_logging_and_rollback 的调用或失败契约，防止仅返回成功而漏验副作用
    session.close.assert_awaited_once()
    # 只观察应用日志；HTTP 客户端的访问日志属于独立传输诊断。
    records = [record for record in caplog.records if record.name.startswith("app.")]
    # 核对 any、record、records、record.getMessage 满足 request_failure_logging_and_rollback 的预期契约
    assert any(
        "availability-test" in record.getMessage() and "/protected/{ticket}" in record.getMessage()
        for record in records
    )
    # 核对 any、record、records、record.getMessage 满足 request_failure_logging_and_rollback 的预期契约
    assert not any("secret-ticket" in record.getMessage() for record in records)
    # 核对 any、record、records、record.getMessage 满足 request_failure_logging_and_rollback 的预期契约
    assert not any("secret-test-body" in record.getMessage() for record in records)
    # 依据 expected 区分处理路径，保证 test_request_failure_logging_and_rollback 只执行适用分支
    if expected:
        # 核对 all、record、records、record.levelno、logging.ERROR 满足 request_failure_logging_and_rollback 的预期契约
        assert all(record.levelno < logging.ERROR and not record.exc_info for record in records)
        # 核对 any、record、records、record.getMessage 满足 request_failure_logging_and_rollback 的预期契约
        assert any("reason=" in record.getMessage() for record in records)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 any、record.exc_info、records、record.levelno、logging.ERROR 满足 request_failure_logging_and_rollback 的预期契约
        assert any(record.levelno == logging.ERROR and record.exc_info for record in records)


async def test_rejection_rollback_failure_is_still_an_error(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """原请求是正常拒绝也不能掩盖回滚故障，关闭连接仍会执行。"""
    # 使用生产生成器的异常回传路径，只替换会话清理的故障点。
    session = SimpleNamespace(rollback=AsyncMock(side_effect=RuntimeError("rollback unavailable")), close=AsyncMock())

    @asynccontextmanager
    async def factory() -> AsyncIterator[SimpleNamespace]:
        """提供只用于检查清理路径的会话。"""
        # 不创建连接，也不修改任何业务状态。
        yield session

    # 为 rejection_rollback_failure_is_still_an_error 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "async_session", factory)
    # 调用 caplog.set_level 完成 test_rejection_rollback_failure_is_still_an_error 此阶段的边界操作
    caplog.set_level(logging.INFO)
    # 为 rejection_rollback_failure_is_still_an_error 准备 dependency 场景数据
    dependency = database.get_db()
    # 等待 anext 完成 test_rejection_rollback_failure_is_still_an_error 此阶段的边界操作
    await anext(dependency)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 rejection_rollback_failure_is_still_an_error 通过
    with pytest.raises(RuntimeError, match="rollback unavailable"):
        # 等待 dependency.athrow 完成 test_rejection_rollback_failure_is_still_an_error 此阶段的边界操作
        await dependency.athrow(HTTPException(401, "AUTH_TOKEN_EXPIRED"))
    # 核对 rejection_rollback_failure_is_still_an_error 的调用或失败契约，防止仅返回成功而漏验副作用
    session.close.assert_awaited_once()
    # 核对 any、record.exc_info、caplog.records、record.levelno、logging.ERROR 满足 rejection_rollback_failure_is_still_an_erro…
    assert any(record.levelno == logging.ERROR and record.exc_info for record in caplog.records)


@pytest.mark.parametrize(
    "failure,level",
    [
        (LicensingError("LICENSE_COMPONENT_NOT_AUTHORIZED", 403), logging.WARNING),
        (LicensingError("LICENSE_CHECK_UNAVAILABLE", 503), logging.ERROR),
        (RuntimeError("unexpected background failure"), logging.ERROR),
    ],
)
def test_background_rejections_and_faults_have_distinct_levels(
    failure: Exception, level: int, caplog: pytest.LogCaptureFixture
) -> None:
    """后台拒绝可定位到轮次和业务项，检查失败与未知异常仍保留 ERROR。"""
    # 模拟真实捕获点，验证仅记录安全代码和位置，不泄露异常消息。
    caplog.set_level(logging.INFO)
    # 把资源使用限定在 pass_log_context('export_schedule', 'availability… 内，退出时交还上下文管理器收尾
    with pass_log_context("export_schedule", "availability-pass", "worker-test", ItemLogSampler()):
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 终止 test_background_rejections_and_faults_have_distinct_levels 此条失败路径，将异常交给调用方决定后续处理
            raise failure
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception as exc:
            # 调用 log_item_result 完成 test_background_rejections_and_faults_have_distinct_levels 此阶段的边界操作
            log_item_result("failed", entity="export_schedule", identifiers={"schedule_id": 7}, error=exc)
    # 为 background_rejections_and_faults_have_distinct_levels 准备 record 场景数据
    record = next(record for record in caplog.records if record.name == "app.scheduled_tasks.items")
    # 核对 record.levelno、level 满足 background_rejections_and_faults_have_distinct_levels 的预期契约
    assert record.levelno == level
    # 核对 record.getMessage 满足 background_rejections_and_faults_have_distinct_levels 的预期契约
    assert "availability-pass" in record.getMessage() and "schedule_id" in record.getMessage()
    # 核对 record.getMessage 满足 background_rejections_and_faults_have_distinct_levels 的预期契约
    assert "error_at=-" not in record.getMessage()
    # 核对 record.getMessage 满足 background_rejections_and_faults_have_distinct_levels 的预期契约
    assert "unexpected background failure" not in record.getMessage()


# 开关关闭只影响 SSO；未绑定 2FA、旧票据及策略变更各自有明确语义。
@pytest.mark.parametrize(
    "bound,ticket_policy,current_policy,challenge",
    [
        (True, True, True, True),
        (True, False, False, False),
        (True, False, True, True),
        (True, True, False, True),
        (True, None, False, True),
        (False, True, True, False),
    ],
)
async def test_sso_two_factor_policy(
    monkeypatch: pytest.MonkeyPatch, bound: bool, ticket_policy: bool | None, current_policy: bool, challenge: bool
) -> None:
    """只在可信票据与当前提供方都关闭时跳过本地二次验证。"""
    # 账号密码始终使用真实密码校验；session 写入隔离以观察是否提前签发。
    account = user()
    # 为 sso_two_factor_policy 准备 account.totp_secret 场景数据
    account.totp_secret = "encrypted" if bound else None
    # 为 sso_two_factor_policy 准备 ticket_data 场景数据
    ticket_data = {"user_id": account.id, "auth_version": 0, "provider_id": 7}
    # 依据 ticket_policy 区分处理路径，保证 test_sso_two_factor_policy 只执行适用分支
    if ticket_policy is not None:
        # 为 sso_two_factor_policy 准备 ticket_data['require_two_factor'] 场景数据
        ticket_data["require_two_factor"] = ticket_policy
    # 为 sso_two_factor_policy 准备 redis 场景数据
    redis = SimpleNamespace(getdel=AsyncMock(return_value=json.dumps(ticket_data)))
    # 为 sso_two_factor_policy 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "get_redis", AsyncMock(return_value=redis))
    # 为 sso_two_factor_policy 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth.AuthService, "get_login_access_error", AsyncMock(return_value=None))
    # 为 sso_two_factor_policy 准备 create_session 场景数据
    create_session = AsyncMock(return_value={"token": "access", "refresh_token": "refresh"})
    # 为 sso_two_factor_policy 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth.AuthService, "create_login_session", create_session)
    # 为 sso_two_factor_policy 准备 config 场景数据
    config = SSOConfig(id=7, enterprise_id=account.enterprise_id, require_two_factor=current_policy, enabled=True)
    # 提供方先于账号锁定，与管理端撤销提供方的顺序一致。
    response = await auth.exchange_sso_ticket("one-time-ticket", request(), _Session([config, account]))
    if ticket_policy is None:
        assert response.status_code == 400
        create_session.assert_not_awaited()
    else:
        assert response.status_code == 200
        assert json.loads(response.body)["data"].get("two_factor_required", False) is challenge
        assert create_session.await_count == (0 if challenge else 1)
    # 同账号改走密码登录时，SSO 关闭也不能跳过已绑定的 2FA。
    create_session.reset_mock()
    # 为 sso_two_factor_policy 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "rate_limit_check", AsyncMock(return_value=True))
    # 保留 response 的实际执行结果，供 sso_two_factor_policy 核对行为
    response = await auth.login(
        request(), LoginRequest(username=account.username, password="Test-password-1"), _Session([account])
    )
    # 核对 bound、json.loads(…)[索引].get、json.loads、response.body 满足 sso_two_factor_policy 的预期契约
    assert json.loads(response.body)["data"].get("two_factor_required", False) is bound
    # 核对 create_session.await_count、bound 满足 sso_two_factor_policy 的预期契约
    assert create_session.await_count == (0 if bound else 1)


@pytest.mark.parametrize("invalid", [None, "false", "true", 0, 1, []])
def test_sso_policy_rejects_ambiguous_management_values(invalid: object) -> None:
    """通用配置 API 不能把字符串或空值转换为绕过二次验证的状态。"""
    # 真实通用字段应用器也强制布尔值，避免只有未使用的 schema 有校验。
    config = SSOConfig(require_two_factor=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 sso_policy_rejects_ambiguous_management_values 通过
    with pytest.raises(ValueError, match="require_two_factor"):
        # 调用 management_api._apply 完成 test_sso_policy_rejects_ambiguous_management_values 此阶段的边界操作
        management_api._apply(
            config, management_api.RESOURCES["sso-configs"], {"require_two_factor": invalid}, creating=False
        )
    # 核对 config.require_two_factor 满足 sso_policy_rejects_ambiguous_management_values 的预期契约
    assert config.require_two_factor is True
