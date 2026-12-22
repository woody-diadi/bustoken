"""R02 acceptance through the complete app, disposable MySQL and real HTTP."""

# Disposable fixtures own all records and files; no real provider is contacted.
import asyncio

# 装配 hashlib 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
import hmac

# 装配 io 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
import io

# 装配 json 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
import json

# 装配 socket 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
import socket

# 装配 SimpleNamespace 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 anyio 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
import anyio

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI, Request

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient
import png

# 装配 pytest 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 装配 uvicorn 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
import uvicorn

# 装配 main 依赖，使 test_request_input_boundaries 使用标准接口完成其职责
from app import main

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.core.request_body，避免在本模块复制其规则
from app.core.request_body import RequestBodyLimitMiddleware

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, UsageRecord

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import OAConfig

# 复用真实实现 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import Credential

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaBalanceProjection, QuotaLedgerEntry, QuotaTransaction

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import api as oa_api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEvent

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import branding as brand_api

# 复用真实实现 app.domains.platform.models.branding，避免在本模块复制其规则
from app.domains.platform.models.branding import BrandAsset, BrandProfile

# 复用真实实现 app.domains.platform.models.oa_offboard_log，避免在本模块复制其规则
from app.domains.platform.models.oa_offboard_log import OAOffboardLog

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import branding as brand_service

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import redis_client

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.support.component_licensing，避免在本模块复制其规则
from test.support.component_licensing import install_component_license

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer


@pytest.fixture(scope="module")
def input_schema() -> Any:
    """Install only into a generated, verified-absent MySQL acceptance database."""
    # The existing fixture validates ownership before both creation and removal.
    with temporary_acceptance_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


@pytest_asyncio.fixture
async def input_app(input_schema: Any, issuer: Issuer, monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> Any:
    """Use the actual middleware stack and domain services with isolated storage."""
    # 为 input_app 准备 engine 场景数据
    engine = _engine(input_schema)
    # 为 input_app 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 input_app 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "DEBUG", True)
    # 为 input_app 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "CORS_ORIGINS", "http://input-browser.test")
    # 为 input_app 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "OPERATION_COMMENT_REQUIRED", True)
    # 为 input_app 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "async_session", sessions)
    # 拒绝路径新增的独立写池也必须使用隔离数据库，避免触及真实审计。
    monkeypatch.setattr(request_audit, "request_audit_session", sessions)
    # 为 input_app 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "rate_limit_check", AsyncMock(return_value=True))
    # 为 input_app 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "BRAND_ASSET_OBJECT_ROOT", str(tmp_path / "assets"))
    # 为 input_app 准备 store 场景数据
    store = brand_service.BrandObjectStore()
    # 为 input_app 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(brand_service, "OBJECT_STORE", store)
    # 为 input_app 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(brand_api, "OBJECT_STORE", store)
    # 为 input_app 准备 runtime 场景数据
    runtime = AsyncMock(side_effect=AssertionError("oversized input must not construct a gateway"))
    # 为 input_app 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", runtime)
    # 为 input_app 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "PROCESS_ROLE", "gateway")
    # 为 input_app 准备 gateway_app 场景数据
    gateway_app = main.create_app()
    # 为 input_app 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "PROCESS_ROLE", "management")
    # 为 input_app 准备 app 场景数据
    app = main.create_app()

    async def database() -> Any:
        """Each request owns a real session, including rollback on rejected uploads."""
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # 向调用方逐项交付 session
            yield session

    async def user() -> Any:
        """Use the seeded actor ID and an authorized principal for upload acceptance."""
        # 将 SimpleNamespace 交还调用方，作为 user 的处理结果
        return SimpleNamespace(id=100, enterprise_id=1, role="admin")

    # 为 input_app 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 为 input_app 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = user
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 品牌上传先满足真实组件授权，大小限制和文件处理仍由生产链路判断。
        await install_component_license(sessions, issuer, monkeypatch, components=("branding.customization",))
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app, clie…, AsyncClient(transport=ASGITransport(app=gateway_…
        async with (
            AsyncClient(
                transport=ASGITransport(app=app, client=("127.0.0.1", 3000)), base_url="http://input.test"
            ) as client,
            AsyncClient(
                transport=ASGITransport(app=gateway_app, client=("127.0.0.1", 3001)), base_url="http://gateway.test"
            ) as gateway_client,
        ):
            # 向调用方逐项交付 (sessions, client, gateway_client, runtime, store)
            yield sessions, client, gateway_client, runtime, store
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Close pooled connections before the owning fixture drops its schema.
        await engine.dispose()


async def financial_snapshot(sessions: Any) -> Any:
    """Compare immutable fact counts and exact quota balances around rejected inputs."""
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as session:
        # 为 financial_snapshot 准备 counts 场景数据
        counts = []
        # Explicit models avoid checking only HTTP status while missing an accounting write.
        for model in (GatewayRequest, UsageRecord, QuotaTransaction, QuotaLedgerEntry, BrandAsset, BrandProfile):
            # 通过 counts.append 维护 financial_snapshot 的阶段集合，使后续成员处理基于最新状态
            counts.append(await session.scalar(select(func.count()).select_from(model)))
        # 按查询约定提取 balances，让后续逻辑区分空结果和实际记录
        balances = (await session.execute(select(QuotaBalanceProjection).order_by(QuotaBalanceProjection.id))).scalars()
        # 按此处筛选与映射规则准备 balance_values，限定后续处理的数据范围
        balance_values = [
            tuple(getattr(row, column.key) for column in QuotaBalanceProjection.__table__.columns) for row in balances
        ]
    # 将 counts、balance_values 交还调用方，作为 financial_snapshot 的处理结果
    return counts, balance_values


@pytest.mark.asyncio
async def test_rejects_leave_financial_facts_and_assets_unchanged(
    input_app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Early model and upload failures create neither charges nor stored assets."""
    # 为 rejects_leave_financial_facts_and_assets_unchanged 准备 (sessions, client, gateway_client, runtime, store) 场景数据
    sessions, client, gateway_client, runtime, store = input_app
    # 为 rejects_leave_financial_facts_and_assets_unchanged 准备 before 场景数据
    before = await financial_snapshot(sessions)
    # 为 rejects_leave_financial_facts_and_assets_unchanged 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_MODEL_MAX_BYTES", 1024)
    # 为 rejects_leave_financial_facts_and_assets_unchanged 准备 headers 场景数据
    headers = {
        "Authorization": "Bearer deliberately-invalid",
        "Accept-Language": "en",
        "Origin": "http://input-browser.test",
    }
    # 逐轮处理 此处限定的输入，使 test_rejects_leave_financial_facts_and_assets_unchanged 按声明的范围推进
    for path in ("/v1/chat/completions", "/v1/messages", "/v1/responses"):
        # 保留 response 的实际执行结果，供 rejects_leave_financial_facts_and_assets_unchanged 核对行为
        response = await gateway_client.post(path, content=b"x" * 1025, headers=headers)
        # 核对 response.status_code 满足 rejects_leave_financial_facts_and_assets_unchanged 的预期契约
        assert response.status_code == 413, response.text
        # 核对 response.json 满足 rejects_leave_financial_facts_and_assets_unchanged 的预期契约
        assert response.json()["error"]["code"] == "REQUEST_BODY_TOO_LARGE"
        # 核对 response.headers.get 满足 rejects_leave_financial_facts_and_assets_unchanged 的预期契约
        assert response.headers.get("x-request-audit-id")
        # 核对 response.headers 满足 rejects_leave_financial_facts_and_assets_unchanged 的预期契约
        assert response.headers["access-control-allow-origin"] == "http://input-browser.test"
    # A valid source/role is not enough to bypass reception or per-asset size limits.
    for asset_type, size in (
        ("favicon", 512 * 1024 + 1),
        ("logo", 2 * 1024 * 1024 + 1),
        ("login_background", 5 * 1024 * 1024 + 1),
    ):
        # 保留 response 的实际执行结果，供 rejects_leave_financial_facts_and_assets_unchanged 核对行为
        response = await client.post(
            "/api/v1/platform/branding/assets",
            data={"asset_type": asset_type},
            files={"file": ("asset.png", b"x" * size, "image/png")},
            headers={"X-Operation-Comment": "R02 acceptance"},
        )
        # 核对 response.status_code 满足 rejects_leave_financial_facts_and_assets_unchanged 的预期契约
        assert response.status_code == 413, response.text
        # 核对 response.json 满足 rejects_leave_financial_facts_and_assets_unchanged 的预期契约
        assert response.json()["data"]["error_code"] == "REQUEST_FILE_TOO_LARGE"
    # 核对 rejects_leave_financial_facts_and_assets_unchanged 的调用或失败契约，防止仅返回成功而漏验副作用
    runtime.assert_not_awaited()
    # 核对 before、financial_snapshot、sessions 满足 rejects_leave_financial_facts_and_assets_unchanged 的预期契约
    assert await financial_snapshot(sessions) == before
    # 核对 store.root.exists、list、store.root.rglob 满足 rejects_leave_financial_facts_and_assets_unchanged 的预期契约
    assert not store.root.exists() or not list(store.root.rglob("*"))
    # Outer arrival auditing must still persist the rejected result.
    async with sessions() as session:
        # 按查询约定提取 events，让后续逻辑区分空结果和实际记录
        events = (await session.scalars(select(RequestAuditEvent))).all()
        # 核对 sum、event、events、event.snapshot.get 满足 rejects_leave_financial_facts_and_assets_unchanged 的预期契约
        assert sum(event.snapshot.get("http_status") == 413 for event in events) >= 3


@pytest.mark.asyncio
async def test_brand_uploads_still_decode_persist_and_publish_files(input_app: Any) -> None:
    """All three real upload routes retain existing image and storage behavior."""
    # 为 brand_uploads_still_decode_persist_and_publish_files 准备 (sessions, client, _, _, store) 场景数据
    sessions, client, _, _, store = input_app
    # 保留 output 的实际执行结果，供 brand_uploads_still_decode_persist_and_publish_files 核对行为
    output = io.BytesIO()
    # 调用 Image.new(…).save 完成 test_brand_uploads_still_decode_persist_and_publish_files 此阶段的边界操作
    png.Writer(128, 128, greyscale=False, alpha=True).write(output, [[25, 80, 120, 255] * 128] * 128)
    # 为 brand_uploads_still_decode_persist_and_publish_files 准备 original 场景数据
    original = output.getvalue()
    # 逐轮处理 此处限定的输入，使 test_brand_uploads_still_decode_persist_and_publish_files 按声明的范围推进
    for path in (
        "/api/v1/platform/branding/assets",
        "/api/v1/enterprise/branding/assets",
        "/api/v1/enterprises/1/branding/assets",
    ):
        # 保留 response 的实际执行结果，供 brand_uploads_still_decode_persist_and_publish_files 核对行为
        response = await client.post(
            path,
            data={"asset_type": "logo"},
            files={"file": ("logo.png", original, "image/png")},
            headers={"X-Operation-Comment": "R02 upload acceptance"},
        )
        # 核对 response.status_code 满足 brand_uploads_still_decode_persist_and_publish_files 的预期契约
        assert response.status_code == 201, response.text
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # 为 brand_uploads_still_decode_persist_and_publish_files 准备 asset 场景数据
            asset = await session.get(BrandAsset, response.json()["data"]["id"])
            # 核对 asset、asset.byte_size 满足 brand_uploads_still_decode_persist_and_publish_files 的预期契约
            assert asset is not None and asset.byte_size > 0
            # 为 brand_uploads_still_decode_persist_and_publish_files 准备 encoded 场景数据
            encoded = await store.get(asset.storage_key)
            # 核对 asset.sha256、hashlib.sha256(…).hexdigest、hashlib.sha256、encoded 满足 brand_uploads_still_decode_persist_…
            assert hashlib.sha256(encoded).hexdigest() == asset.sha256
            width, height, pixels, info = png.Reader(bytes=encoded).read()
            assert (width, height) == (128, 128) and info["alpha"]
            assert all(tuple(row[:4]) == (25, 80, 120, 255) for row in pixels)
    assert not list(store.root.rglob("*.tmp"))


@pytest.mark.asyncio
async def test_oa_signature_preserves_exact_raw_bytes_and_rejects_overflow(
    input_app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unicode/whitespace HMAC remains valid; a correctly signed oversized body is rejected."""
    # 为 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 准备 (sessions, client, _, _, _) 场景数据
    sessions, client, _, _, _ = input_app
    # 为 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 准备 secret 场景数据
    secret = "r02-isolated-test-secret"
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as session:
        # 为 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 准备 credential 场景数据
        credential = Credential(
            enterprise_id=1, scope="enterprise", scope_key="enterprise:1", domain="oa", label="R02 OA", status="active"
        )
        # 通过 session.add 维护 test_oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 的阶段集合，使后续成员处理基于最新状态
        session.add(credential)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await session.flush()
        # 为 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 准备 config 场景数据
        config = OAConfig(
            enterprise_id=1, credential_id=credential.id, name="R02 OA", allowed_ips=["127.0.0.1"], is_active=True
        )
        # 通过 session.add 维护 test_oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 的阶段集合，使后续成员处理基于最新状态
        session.add(config)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await session.flush()
        # 为 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 准备 config_id 场景数据
        config_id = config.id
    # 为 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(oa_api, "read_configuration_secret", AsyncMock(return_value=secret))
    # 为 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_BODY_MAX_BYTES", 1024)
    # 为 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 准备 endpoint 场景数据
    endpoint = f"/api/v1/integrations/oa/{config_id}/offboard"

    async def signed(raw: bytes) -> Any:
        """Sign the actual byte sequence, including whitespace and Unicode encoding."""
        # 为 signed 准备 signature 场景数据
        signature = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        # 将 client.post、endpoint、raw、signature 交还调用方，作为 signed 的处理结果
        return await client.post(
            endpoint, content=raw, headers={"x-oa-signature": signature, "X-Operation-Comment": "R02 OA acceptance"}
        )

    # 为 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 准备 raw 场景数据
    raw = (' { "event_id" : "r02-oa-exact", "email" : "missing@example.invalid", "reason" : "离职" }\n').encode()
    # 为 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 准备 first 场景数据
    monkeypatch.setattr(settings, "OPERATION_COMMENT_REQUIRED", True)
    signature = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    no_note = await client.post(endpoint, content=raw, headers={"X-OA-Signature": signature})
    assert no_note.status_code == 400 and "COMMENT_REQUIRED" in no_note.text
    invalid_signature = await client.post(
        endpoint, content=raw + b" ", headers={"X-OA-Signature": signature, "X-Operation-Comment": "OA"}
    )
    assert invalid_signature.status_code == 401
    async with sessions() as session:
        assert await session.scalar(select(OAOffboardLog).where(OAOffboardLog.event_id == "r02-oa-exact")) is None
    first = await signed(raw)
    # 核对 first.status_code 满足 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 的预期契约
    assert first.status_code == 200, first.text
    # 核对 first.json 满足 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 的预期契约
    assert first.json()["data"]["status"] == "user_not_found"
    # 核对 Await.json、first.json、signed、raw 满足 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 的预期契约
    assert (await signed(raw)).json()["data"] == first.json()["data"]
    # 为 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 准备 before 场景数据
    before = await financial_snapshot(sessions)
    # 保留 response 的实际执行结果，供 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 核对行为
    response = await signed(json.dumps({"event_id": "r02-oa-overflow", "reason": "x" * 1024}).encode())
    # 核对 response.status_code 满足 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 的预期契约
    assert response.status_code == 413, response.text
    # 核对 before、financial_snapshot、sessions 满足 oa_signature_preserves_exact_raw_bytes_and_rejects_overflow 的预期契约
    assert await financial_snapshot(sessions) == before
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as session:
        # 核对 session.scalar、select(…).select_from(…).where、OAOffboardLog.even… 满足 oa_signature_preserves_exact_raw_byte…
        assert (
            await session.scalar(
                select(func.count()).select_from(OAOffboardLog).where(OAOffboardLog.event_id == "r02-oa-overflow")
            )
            == 0
        )


@pytest.mark.asyncio
async def test_real_http_chunking_timeout_and_disconnect(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify ASGI behavior through an owned loopback Uvicorn socket, not only mocks."""
    # 为 real_http_chunking_timeout_and_disconnect 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_BODY_MAX_BYTES", 1024)
    # 为 real_http_chunking_timeout_and_disconnect 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "REQUEST_BODY_TIMEOUT_SECONDS", 0.15)
    # 为 real_http_chunking_timeout_and_disconnect 准备 app 场景数据
    app = FastAPI()
    # 调用 app.add_middleware 完成 test_real_http_chunking_timeout_and_disconnect 此阶段的边界操作
    app.add_middleware(RequestBodyLimitMiddleware)
    # 为 real_http_chunking_timeout_and_disconnect 准备 accepted 场景数据
    accepted = []

    @app.post("/input")
    async def receive_body(request: Request) -> Any:
        """A normal typed app consumer sees only complete admitted bodies."""
        # 为 receive_body 准备 raw 场景数据
        raw = await request.body()
        # 通过 accepted.append 维护 receive_body 的阶段集合，使后续成员处理基于最新状态
        accepted.append(len(raw))
        # 将 len、raw 交还调用方，作为 receive_body 的处理结果
        return {"bytes": len(raw)}

    # Bind an ephemeral local port and pass the actual socket to our own server task.
    with socket.socket() as listener:
        # 调用 listener.bind 完成 test_real_http_chunking_timeout_and_disconnect 此阶段的边界操作
        listener.bind(("127.0.0.1", 0))
        # 为 real_http_chunking_timeout_and_disconnect 准备 port 场景数据
        port = listener.getsockname()[1]
        # 为 real_http_chunking_timeout_and_disconnect 准备 server 场景数据
        server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, lifespan="off", ws="none"))
        # 为 real_http_chunking_timeout_and_disconnect 准备 task 场景数据
        task = asyncio.create_task(server.serve(sockets=[listener]))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 anyio.fail_after(5) 内，退出时交还上下文管理器收尾
            with anyio.fail_after(5):
                # 逐轮处理 server.started，使 test_real_http_chunking_timeout_and_disconnect 按声明的范围推进
                while not server.started:
                    # 等待 asyncio.sleep 完成 test_real_http_chunking_timeout_and_disconnect 此阶段的边界操作
                    await asyncio.sleep(0.01)

            async def exchange(raw: bytes, *, disconnect: bool = False) -> Any:
                """Send unmodified HTTP bytes and always close the owned client socket."""
                # 为 exchange 准备 (reader, writer) 场景数据
                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 通过 writer.write 交付 exchange 的输出，使调用方或后续步骤取得结果
                    writer.write(raw)
                    # 等待 writer.drain 完成 exchange 此阶段的边界操作
                    await writer.drain()
                    # 根据 disconnect 识别可提前完成的路径，避免继续执行后续步骤
                    if disconnect:
                        # 将 此分支约定的值 交还调用方，作为 exchange 的处理结果
                        return b""
                    # 把资源使用限定在 anyio.fail_after(3) 内，退出时交还上下文管理器收尾
                    with anyio.fail_after(3):
                        # 将 reader.read 交还调用方，作为 exchange 的处理结果
                        return await reader.read()
                # 无论前面成功或失败，均执行此处的最终收尾
                finally:
                    # 完成 writer.close 的资源收尾，避免 exchange 结束后继续占用该资源
                    writer.close()
                    # 等待 writer.wait_closed 完成 exchange 此阶段的边界操作
                    await writer.wait_closed()

            # The body need not be sent for a declared oversize to receive 413.
            prefix = b"POST /input HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n"
            # 保留 response 的实际执行结果，供 real_http_chunking_timeout_and_disconnect 核对行为
            response = await exchange(prefix + b"Content-Length: 1025\r\n\r\n")
            # 核对 response.split 满足 real_http_chunking_timeout_and_disconnect 的预期契约
            assert b" 413 " in response.split(b"\r\n", 1)[0]
            # No Content-Length is available for chunked requests; count decoded body bytes.
            chunked = b"Transfer-Encoding: chunked\r\n\r\n400\r\n" + b"x" * 1024 + b"\r\n1\r\ny\r\n0\r\n\r\n"
            # 保留 response 的实际执行结果，供 real_http_chunking_timeout_and_disconnect 核对行为
            response = await exchange(prefix + chunked)
            # 核对 response.split 满足 real_http_chunking_timeout_and_disconnect 的预期契约
            assert b" 413 " in response.split(b"\r\n", 1)[0]
            # 保留 response 的实际执行结果，供 real_http_chunking_timeout_and_disconnect 核对行为
            response = await exchange(prefix + b"Content-Encoding: gzip\r\nContent-Length: 10\r\n\r\n")
            # 核对 response.split 满足 real_http_chunking_timeout_and_disconnect 的预期契约
            assert b" 415 " in response.split(b"\r\n", 1)[0]
            # 保留 response 的实际执行结果，供 real_http_chunking_timeout_and_disconnect 核对行为
            response = await exchange(prefix + b"Content-Length: 10\r\n\r\na")
            # 核对 response.split 满足 real_http_chunking_timeout_and_disconnect 的预期契约
            assert b" 408 " in response.split(b"\r\n", 1)[0]
            # 等待 exchange 完成 test_real_http_chunking_timeout_and_disconnect 此阶段的边界操作
            await exchange(prefix + b"Content-Length: 10\r\n\r\na", disconnect=True)
            # 等待 asyncio.sleep 完成 test_real_http_chunking_timeout_and_disconnect 此阶段的边界操作
            await asyncio.sleep(0.03)
            # 核对 accepted 满足 real_http_chunking_timeout_and_disconnect 的预期契约
            assert not accepted
            # The same server must recover and accept the inclusive limit afterwards.
            response = await exchange(prefix + b"Content-Length: 1024\r\n\r\n" + b"x" * 1024)
            # 核对 response.split 满足 real_http_chunking_timeout_and_disconnect 的预期契约
            assert b" 200 " in response.split(b"\r\n", 1)[0]
            # 核对 accepted 满足 real_http_chunking_timeout_and_disconnect 的预期契约
            assert accepted == [1024]
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 为 real_http_chunking_timeout_and_disconnect 准备 server.should_exit 场景数据
            server.should_exit = True
            # 把资源使用限定在 anyio.fail_after(5) 内，退出时交还上下文管理器收尾
            with anyio.fail_after(5):
                # 求值 await task
                await task
