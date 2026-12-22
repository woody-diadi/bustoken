"""Real dump/restore between two owned MySQL processes, including application acceptance."""

# Synthetic secrets and business records are confined to owned temporary instances and directories.
from __future__ import annotations

# Standard-library helpers keep synthetic secrets private from the moment of file creation.
import asyncio

# 装配 base64 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
import base64

# 装配 AsyncIterator 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 timedelta 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 json 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 secrets 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
import secrets

# 装配 time 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives import hashes

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.twofactor.totp import TOTP

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pymysql 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
import pymysql

# 装配 pytest 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import database as database_module

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import set_enterprise_context

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import DispatchEvidence

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord

# 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import normalize_provider_usage

# 复用真实实现 app.domains.credentials.config，避免在本模块复制其规则
from app.domains.credentials.config import load_key_provider_from_env

# 复用真实实现 app.domains.credentials.contracts，避免在本模块复制其规则
from app.domains.credentials.contracts import HMACSHA256Fingerprinter

# 复用真实实现 app.domains.credentials.envelope，避免在本模块复制其规则
from app.domains.credentials.envelope import EnvelopeContext, SecretEnvelopeService

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaTransaction

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity as integrity

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity_verification as verification

# 复用真实实现 app.domains.integrations.content_integrity_anchors，避免在本模块复制其规则
from app.domains.integrations.content_integrity_anchors import AnchorStore

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import auth, two_factor

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import two_factor_service

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import AccessKeyAuthenticator, AccessKeyKeyring

# 复用真实实现 test.integration.test_gateway_recovery_mysql，避免在本模块复制其规则
from test.integration.test_gateway_recovery_mysql import NOW, gateway_case

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema

# 复用真实实现 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import owned_mysql

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import private_event

# 装配 backup 依赖，使 test_recovery_bundle_mysql 使用标准接口完成其职责
from tools import database_backup as backup

# 复用真实实现 tools.recovery_bundle，避免在本模块复制其规则
from tools.recovery_bundle import create_bundle, restore_bundle, verify_bundle

# 复用真实实现 tools.recovery_mysql，避免在本模块复制其规则
from tools.recovery_mysql import database_inventory, server_identity

# 复用真实实现 tools.recovery_plan，避免在本模块复制其规则
from tools.recovery_plan import RESOURCE_NAMES, BackupPlan, Resource, RestorePlan

# 复用真实实现 tools.recovery_secrets，避免在本模块复制其规则
from tools.recovery_secrets import recovery_environment


# This module runs without an opt-in switch: it never connects to a configured business database.
pytestmark = pytest.mark.integration
# 为 recovery_bundle_mysql 准备 PASSWORD 场景数据
PASSWORD = "R03-Test-Password-For-Recovery!"
# 为 recovery_bundle_mysql 准备 TOTP_SECRET 场景数据
TOTP_SECRET = b"r03-restored-authenticator"
# 为 recovery_bundle_mysql 准备 UPSTREAM_SECRET 场景数据
UPSTREAM_SECRET = b"r03-test-only-provider-key"


def write_secret_file(path: Path, content: bytes) -> None:
    """Create a new owner-only secret fixture without relying on the caller's umask."""
    # Exclusive creation avoids overwriting a fixture or following a pre-existing symlink.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    # The restrictive creation mode applies before any secret bytes reach the filesystem.
    with os.fdopen(descriptor, "wb") as stream:
        # 通过 stream.write 交付 write_secret_file 的输出，使调用方或后续步骤取得结果
        stream.write(content)


def engine_for(endpoint: Any) -> Any:
    """Create application sessions against an explicitly owned test endpoint."""
    # URL objects avoid password quoting or interpolation into shell commands.
    return create_async_engine(
        URL.create(
            "mysql+aiomysql",
            username=endpoint.user,
            password="",
            host=endpoint.host,
            port=endpoint.port,
            database=endpoint.database,
        )
    )


async def prepare_records(
    endpoint: Any, environment: dict[str, str], old_environment: dict[str, str]
) -> dict[str, Any]:
    """Write real encrypted credentials, an old-pepper API key and a 2FA-enabled user before backup."""
    # Old and active versions use real local key providers, not fake cryptographic ports.
    old_provider = load_key_provider_from_env(old_environment)
    # 为 prepare_records 准备 current_provider 场景数据
    current_provider = load_key_provider_from_env(environment)
    # 为 prepare_records 准备 services 场景数据
    services = [SecretEnvelopeService(old_provider), SecretEnvelopeService(current_provider)]
    # 为 prepare_records 准备 fingerprint_bytes 场景数据
    fingerprint_bytes = base64.b64decode(json.loads(environment["CREDENTIAL_FINGERPRINT_KEYS_JSON"])["fp-old"])
    # 为 prepare_records 准备 fingerprinter 场景数据
    fingerprinter = HMACSHA256Fingerprinter({"fp-old": fingerprint_bytes}, active_key_id="fp-old")
    # 按此处筛选与映射规则准备 pepper_bytes，限定后续处理的数据范围
    pepper_bytes = {
        name: base64.b64decode(value) for name, value in json.loads(environment["ACCESS_KEY_PEPPERS_JSON"]).items()
    }
    # 为 prepare_records 准备 old_peppers 场景数据
    old_peppers = AccessKeyKeyring(pepper_bytes, active_key_id="pepper-old")
    # 为 prepare_records 准备 (raw_key, prefix, digest, pepper_id) 场景数据
    raw_key, prefix, digest, pepper_id = old_peppers.generate()
    # 独立构造两条真实信封，避免通用夹具没有凭据数据时出现空集合通过。
    with backup.use_connection(endpoint.connection()):
        # 为 prepare_records 准备 connection 场景数据
        connection = backup._connect(database=endpoint.database)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 connection.cursor(pymysql.cursors.DictCursor) 内，退出时交还上下文管理器收尾
            with connection.cursor(pymysql.cursors.DictCursor) as cursor:
                # 逐轮处理 enumerate，使 prepare_records 按声明的范围推进
                for index, domain in enumerate(("provider", "notification")):
                    # 调用 cursor.execute 完成 prepare_records 此阶段的边界操作
                    cursor.execute(
                        "INSERT INTO credentials (enterprise_id,scope,scope_key,domain,label,status) "
                        "VALUES (1,'enterprise','enterprise:1',%s,%s,'active')",
                        (domain, f"r03-recovery-{domain}"),
                    )
                    # 为 prepare_records 准备 credential_id 场景数据
                    credential_id = cursor.lastrowid
                    # 核对 credential_id 满足 prepare_records 的预期契约
                    assert credential_id is not None
                    # 为 prepare_records 准备 context 场景数据
                    context = EnvelopeContext(
                        "enterprise:1",
                        1,
                        credential_id,
                        "provider_api_key" if domain == "provider" else domain,
                        "api_key",
                    )
                    # 为 prepare_records 准备 encrypted 场景数据
                    encrypted = await services[index].encrypt(UPSTREAM_SECRET, context)
                    # 调用 cursor.execute 完成 prepare_records 此阶段的边界操作
                    cursor.execute(
                        "INSERT INTO credential_secret_envelopes "
                        "(credential_id,scope_key,enterprise_id,secret_purpose,encryption_version,algorithm,"
                        "key_provider,key_id,ciphertext,nonce,wrapped_dek,aad_version,aad_digest,encrypted_at,"
                        "fingerprint_key_id,secret_fingerprint,migrated_from) "
                        "VALUES (%s,'enterprise:1',1,'api_key',%s,%s,'local',%s,%s,%s,%s,%s,%s,%s,"
                        "'fp-old',%s,'native_v2')",
                        (
                            credential_id,
                            encrypted.encryption_version,
                            encrypted.algorithm,
                            encrypted.key_id,
                            encrypted.ciphertext,
                            encrypted.nonce,
                            encrypted.wrapped_dek,
                            encrypted.aad_version,
                            encrypted.aad_digest,
                            encrypted.encrypted_at.replace(tzinfo=None),
                            fingerprinter.fingerprint(UPSTREAM_SECRET),
                        ),
                    )
                # 调用 cursor.execute 完成 prepare_records 此阶段的边界操作
                cursor.execute("UPDATE access_keys SET pepper_key_id='pepper-old' WHERE pepper_key_id IS NOT NULL")
                # 调用 cursor.execute 完成 prepare_records 此阶段的边界操作
                cursor.execute(
                    "UPDATE access_keys SET key_prefix=%s,key_hash=%s,pepper_key_id=%s,hash_version=1,expires_at=NULL,status='active' WHERE id=40",
                    (prefix, digest, pepper_id),
                )
                # 调用 cursor.execute 完成 prepare_records 此阶段的边界操作
                cursor.execute("UPDATE enterprises SET is_active=1")
            # Enable real password and 2FA authentication only inside the owned source instance.
            engine = engine_for(endpoint)
            # 为 prepare_records 准备 sessions 场景数据
            sessions = async_sessionmaker(engine, expire_on_commit=False)
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 prepare_records 准备 owner 场景数据
                owner = await db.get(User, 100)
                # 核对 owner 满足 prepare_records 的预期契约
                assert owner is not None
                # 为 prepare_records 准备 owner.is_active 场景数据
                owner.is_active = True
                # 为 prepare_records 准备 owner.failed_login_attempts 场景数据
                owner.failed_login_attempts = 0
                # 为 prepare_records 准备 owner.locked_until 场景数据
                owner.locked_until = None
                # 调用 owner.set_password 完成 prepare_records 此阶段的边界操作
                owner.set_password(PASSWORD)
                # 生成 owner.totp_secret 的传输或持久化表示，保持边界上的数据形状明确
                owner.totp_secret = json.dumps(
                    (await services[0].encrypt(TOTP_SECRET, two_factor_service.secret_context(100))).to_dict()
                )
                # 为 prepare_records 准备 owner.totp_pending_secret 场景数据
                owner.totp_pending_secret = None
                # 为 prepare_records 准备 owner.totp_last_used_step 场景数据
                owner.totp_last_used_step = None
                # 为 prepare_records 准备 username 场景数据
                username = owner.username
                # 使用真实链写入器和独立签名存储，验收恢复后的审计证据可读且与数据库对应。
                event = private_event(1, 1, "input", "block")
                # 为 prepare_records 准备 event.id 场景数据
                event.id = None
                # 等待 integrity.append_event 完成 prepare_records 此阶段的边界操作
                await integrity.append_event(db, event)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 prepare_records 准备 head 场景数据
                head = await db.get(ContentEventChainHead, 1)
                # 核对 head 满足 prepare_records 的预期契约
                assert head is not None
                # 为 prepare_records 准备 store 场景数据
                store = AnchorStore(
                    Path(environment["CONTENT_INTEGRITY_ANCHOR_DIRECTORY"]),
                    json.loads(environment["CONTENT_INTEGRITY_ANCHOR_KEYS"]),
                    environment["CONTENT_INTEGRITY_ACTIVE_KEY_ID"],
                )
                # 通过 store.write 交付 prepare_records 的输出，使调用方或后续步骤取得结果
                store.write(
                    {
                        "enterprise_id": 1,
                        "chain_id": head.chain_id,
                        "baseline_event_id": head.baseline_event_id,
                        "genesis_hash": head.genesis_hash,
                        "sequence": head.last_sequence,
                        "event_hash": head.last_hash,
                    }
                )
                # 为 prepare_records 准备 head.checkpoint_sequence 场景数据
                head.checkpoint_sequence = head.last_sequence
            # 完成 engine.dispose 的资源收尾，避免 prepare_records 结束后继续占用该资源
            await engine.dispose()
            # 将 raw_key、username 交还调用方，作为 prepare_records 的处理结果
            return {"raw_key": raw_key, "username": username, "credentials": 2}
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 connection.close 的资源收尾，避免 prepare_records 结束后继续占用该资源
            connection.close()


async def application_acceptance(
    target: Any,
    secret_files: dict[str, Path],
    identity: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    restored_directory: Path,
) -> dict[str, Any]:
    """Log in over HTTP, authenticate an existing API key and settle controlled usage after recovery."""
    # Configure only local test dependencies; no Poller, email, webhook or real provider is started.
    environment = recovery_environment(secret_files)
    # 为 application_acceptance 准备 peppers 场景数据
    peppers = AccessKeyKeyring(
        {name: base64.b64decode(value) for name, value in json.loads(environment["ACCESS_KEY_PEPPERS_JSON"]).items()},
        active_key_id=environment["ACCESS_KEY_ACTIVE_PEPPER_ID"],
    )
    # 为 application_acceptance 准备 engine 场景数据
    engine = engine_for(target)
    # 为 application_acceptance 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 application_acceptance 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database_module, "async_session", sessions)
    # The development dotenv may define the alternate inline source. Restore a complete
    # isolated keyring configuration rather than combining it with the runner's source.
    for name in ("CREDENTIAL_LOCAL_KEYRING_JSON", "CREDENTIAL_LOCAL_KEYRING_FILE"):
        # 为 application_acceptance 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.delenv(name, raising=False)
    # 逐轮处理 environment.items，使 application_acceptance 按声明的范围推进
    for name, value in environment.items():
        # 按恢复后的有效配置加载真实提供者，不替换业务加解密入口。
        monkeypatch.setenv(name, value)
    # 为 application_acceptance 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "SECRET_KEY", environment["SECRET_KEY"])
    # 为 application_acceptance 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth.AuthService, "get_management_ip_access_error", AsyncMock(return_value=None))
    # 为 application_acceptance 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth, "rate_limit_check", AsyncMock(return_value=True))
    # 为 application_acceptance 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(two_factor, "rate_limit_check", AsyncMock(return_value=True))

    # 定义异步函数 database，封装此处处理步骤
    async def database() -> AsyncIterator[AsyncSession]:
        # Every real HTTP request receives its own session and tenant context.
        set_enterprise_context(None, False)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 向调用方逐项交付 db
                yield db
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 调用 set_enterprise_context 完成 database 此阶段的边界操作
                set_enterprise_context(None, False)

    # 为 application_acceptance 准备 app 场景数据
    app = FastAPI()
    # 调用 app.add_middleware 完成 application_acceptance 此阶段的边界操作
    app.add_middleware(LanguageMiddleware)
    # 调用 app.include_router 完成 application_acceptance 此阶段的边界操作
    app.include_router(auth.router, prefix="/api/v1")
    # 为 application_acceptance 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://recovery.test") as client:
            # 保留 response 的实际执行结果，供 application_acceptance 核对行为
            response = await client.post(
                "/api/v1/auth/login", json={"username": identity["username"], "password": PASSWORD}
            )
            # 核对 response.status_code 满足 application_acceptance 的预期契约
            assert response.status_code == 200, response.text
            # 为 application_acceptance 准备 challenge 场景数据
            challenge = response.json()["data"]
            # 核对 challenge 满足 application_acceptance 的预期契约
            assert "challenge_token" in challenge
            # 为 application_acceptance 准备 otp 场景数据
            otp = TOTP(TOTP_SECRET, 6, hashes.SHA1(), 30).generate(time.time()).decode()
            # 为 application_acceptance 准备 verified 场景数据
            verified = await client.post(
                "/api/v1/auth/2fa/verify", json={"challenge_token": challenge["challenge_token"], "code": otp}
            )
            # 核对 verified.status_code 满足 application_acceptance 的预期契约
            assert verified.status_code == 200, verified.text
            # 核对 verified.json 满足 application_acceptance 的预期契约
            assert verified.json()["data"]["token"]
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 application_acceptance 准备 authenticated 场景数据
            authenticated = await AccessKeyAuthenticator(peppers).authenticate(db, identity["raw_key"])
            # 核对 authenticated.key.id 满足 application_acceptance 的预期契约
            assert authenticated.key.id == 40
        # 读取恢复后的签名文件，并用真实业务核验器核对数据库中的整条链。
        store = AnchorStore(
            restored_directory / "audit_checkpoints",
            json.loads(environment["CONTENT_INTEGRITY_ANCHOR_KEYS"]),
            environment["CONTENT_INTEGRITY_ACTIVE_KEY_ID"],
        )
        # 为 application_acceptance 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(verification, "configured_store", lambda: (store, "configured"))
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 application_acceptance 准备 chain 场景数据
            chain = await verification.verify_chain(db, 1)
            # 核对 chain 满足 application_acceptance 的预期契约
            assert chain["status"] == "verified", chain
        # Use the real MySQL pricing/reservation lifecycle with an explicitly controlled upstream transport.
        lifecycle, request, attempt = await gateway_case(sessions)
        # 为 application_acceptance 准备 calls 场景数据
        calls = [0]

        # 定义函数 upstream，接收 request
        def upstream(request: httpx.Request) -> httpx.Response:
            # 推进 calls[0] 的累计状态，让后续判定包含本轮处理结果
            calls[0] += 1
            # 将 httpx.Response 交还调用方，作为 upstream 的处理结果
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "recovery-ok"}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                },
            )

        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.MockTransport(u… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            # 保留 response 的实际执行结果，供 application_acceptance 核对行为
            response = await client.post(
                "https://controlled.invalid/v1/chat/completions",
                json={"model": "deepseek-chat", "messages": [{"role": "user", "content": "test"}]},
            )
            # 调用 response.raise_for_status 完成 application_acceptance 此阶段的边界操作
            response.raise_for_status()
        # 为 application_acceptance 准备 evidence 场景数据
        evidence = DispatchEvidence(
            payload=response.json(),
            normalization=normalize_provider_usage(response.json(), protocol="openai_chat"),
            first_byte_received=True,
            status_code=200,
        )
        # 为 application_acceptance 准备 (request, attempt) 场景数据
        request, attempt = await lifecycle.persist_attempt_evidence(
            request, attempt, evidence, at=NOW + timedelta(seconds=1)
        )
        # 为 application_acceptance 准备 (request, attempt, amount) 场景数据
        request, attempt, amount = await lifecycle.account_usage(request, attempt, evidence, final_attempt=True, at=NOW)
        # Replay the same settlement after restoration; financial facts and balances must remain idempotent.
        request, attempt, replayed_amount = await lifecycle.account_usage(
            request, attempt, evidence, final_attempt=True, at=NOW
        )
        # 核对 amount、replayed_amount 满足 application_acceptance 的预期契约
        assert amount == replayed_amount
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 逐轮处理 UsageRecord、QuotaTransaction，使 application_acceptance 按声明的范围推进
            for model in (UsageRecord, QuotaTransaction):
                # 为 application_acceptance 准备 count 场景数据
                count = await db.scalar(
                    select(func.count()).select_from(model).where(model.request_id == request.request_id)
                )
                # 核对 count 满足 application_acceptance 的预期契约
                assert count == 1
        # 将 calls 交还调用方，作为 application_acceptance 的处理结果
        return {
            "password_login": True,
            "two_factor_login": True,
            "old_access_key": True,
            "audit_chain_and_checkpoint": True,
            "controlled_upstream_calls": calls[0],
            "settlement_replay_no_duplicate": True,
        }
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 set_enterprise_context 完成 application_acceptance 此阶段的边界操作
        set_enterprise_context(None, False)
        # 完成 engine.dispose 的资源收尾，避免 application_acceptance 结束后继续占用该资源
        await engine.dispose()


def test_real_backup_restore_and_application_acceptance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Prove recovery using two real MySQL processes, all files and historical secret versions."""
    # Both server endpoints and their cleanup are owned by this test; app configuration is scoped to source fixture setup.
    monkeypatch.setenv("R03_MYSQL_PASSWORD", "")
    # 把资源使用限定在 owned_mysql('R03_MYSQL_PASSWORD'), owned_mysql('R03_MYSQL_PASSWORD') 内，退出时交还上下文管理器收尾
    with owned_mysql("R03_MYSQL_PASSWORD") as source, owned_mysql("R03_MYSQL_PASSWORD") as target:
        # 逐轮处理 Dict.items、source.host、source.port、source.user，使 test_real_backup_restore_and_application_acceptance 按声明…
        for name, value in {
            "MYSQL_HOST": source.host,
            "MYSQL_PORT": source.port,
            "MYSQL_USER": source.user,
            "MYSQL_PASSWORD": "",
        }.items():
            # 为 real_backup_restore_and_application_acceptance 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(settings, name, value)
        # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
        with temporary_acceptance_schema() as schema:
            # 为 real_backup_restore_and_application_acceptance 准备 source 场景数据
            source = source.model_copy(update={"database": schema})
            # 为 real_backup_restore_and_application_acceptance 准备 target 场景数据
            target = target.model_copy(update={"database": schema})
            # 保留 output 的实际执行结果，供 real_backup_restore_and_application_acceptance 核对行为
            output = tmp_path / "backups"
            # 调用 output.mkdir 完成 test_real_backup_restore_and_application_acceptance 此阶段的边界操作
            output.mkdir()
            # 为 real_backup_restore_and_application_acceptance 准备 resources 场景数据
            resources = {}
            # 逐轮处理 RESOURCE_NAMES，使 test_real_backup_restore_and_application_acceptance 按声明的范围推进
            for name in RESOURCE_NAMES:
                # 为 real_backup_restore_and_application_acceptance 准备 root 场景数据
                root = tmp_path / "source-files" / name
                # 调用 root.mkdir 完成 test_real_backup_restore_and_application_acceptance 此阶段的边界操作
                root.mkdir(parents=True)
                # 通过 BinOp.write_bytes 交付 test_real_backup_restore_and_application_acceptance 的输出，使调用方或后续步骤取得结果
                (root / "evidence.dat").write_bytes(f"r03-{name}-evidence".encode())
                # 为 real_backup_restore_and_application_acceptance 准备 resources[name] 场景数据
                resources[name] = Resource(path=root)
            # 为 real_backup_restore_and_application_acceptance 准备 secret_root 场景数据
            secret_root = tmp_path / "source-secrets"
            # 为 real_backup_restore_and_application_acceptance 准备 copy_root 场景数据
            copy_root = tmp_path / "recovery-secrets"
            # Both original secrets and recovery copies use owner-only fixture directories.
            secret_root.mkdir(mode=0o700)
            # 调用 copy_root.mkdir 完成 test_real_backup_restore_and_application_acceptance 此阶段的边界操作
            copy_root.mkdir(mode=0o700)
            # 按此处筛选与映射规则准备 keys，限定后续处理的数据范围
            keys = {name: base64.b64encode(secrets.token_bytes(32)).decode() for name in ("kek-old", "kek-new")}
            # 为 real_backup_restore_and_application_acceptance 准备 keyring 场景数据
            keyring = {
                "keys": {
                    name: {"status": "active" if name == "kek-new" else "decrypt_only", "material_b64": value}
                    for name, value in keys.items()
                }
            }
            # 为 real_backup_restore_and_application_acceptance 准备 keyring_path 场景数据
            keyring_path = secret_root / "keyring.json"
            # Production keyring validation must pass under ordinary Linux umasks too.
            write_secret_file(keyring_path, json.dumps(keyring).encode("utf-8"))
            # 为 real_backup_restore_and_application_acceptance 准备 keyring_copy 场景数据
            keyring_copy = copy_root / "keyring.json"
            # 调用 write_secret_file 完成 test_real_backup_restore_and_application_acceptance 此阶段的边界操作
            write_secret_file(keyring_copy, keyring_path.read_bytes())
            # 为 real_backup_restore_and_application_acceptance 准备 environment 场景数据
            environment = {
                "SECRET_KEY": secrets.token_urlsafe(64),
                "MYSQL_DB": schema,
                "CREDENTIAL_KEY_PROVIDER": "local",
                "CREDENTIAL_LOCAL_KEYRING_FILE": str(keyring_path),
                "ACCESS_KEY_PEPPERS_JSON": json.dumps(
                    {name: base64.b64encode(secrets.token_bytes(32)).decode() for name in ("pepper-old", "pepper-new")}
                ),
                "ACCESS_KEY_ACTIVE_PEPPER_ID": "pepper-new",
                "CREDENTIAL_FINGERPRINT_KEYS_JSON": json.dumps(
                    {"fp-old": base64.b64encode(secrets.token_bytes(32)).decode()}
                ),
                "CREDENTIAL_FINGERPRINT_ACTIVE_KEY_ID": "fp-old",
                "BRAND_ASSET_OBJECT_ROOT": str(resources["brand_assets"].path),
                "REQUEST_AUDIT_SPOOL_DIRECTORY": str(resources["request_audit_spool"].path),
                "ARCHIVE_COLD_ROOT": str(resources["archives"].path),
                "CONTENT_INTEGRITY_ANCHOR_DIRECTORY": str(resources["audit_checkpoints"].path),
                "CONTENT_INTEGRITY_ANCHOR_KEYS": json.dumps({"audit-old": secrets.token_urlsafe(48)}),
                "CONTENT_INTEGRITY_ACTIVE_KEY_ID": "audit-old",
            }
            # 为 real_backup_restore_and_application_acceptance 准备 old_keyring 场景数据
            old_keyring = {
                "keys": {
                    name: {"status": "active" if name == "kek-old" else "decrypt_only", "material_b64": value}
                    for name, value in keys.items()
                }
            }
            # 按此处筛选与映射规则准备 old_environment，限定后续处理的数据范围
            old_environment = {k: v for k, v in environment.items() if k != "CREDENTIAL_LOCAL_KEYRING_FILE"}
            # 生成 old_environment['CREDENTIAL_LOCAL_KEYRING_JSON'] 的传输或持久化表示，保持边界上的数据形状明确
            old_environment["CREDENTIAL_LOCAL_KEYRING_JSON"] = json.dumps(old_keyring)
            # 为 real_backup_restore_and_application_acceptance 准备 effective 场景数据
            effective = secret_root / "effective.env"
            # Environment files contain signing keys and peppers, including in their recovery copy.
            write_secret_file(
                effective, "\n".join(f"{name}='{value}'" for name, value in environment.items()).encode("utf-8")
            )
            # 为 real_backup_restore_and_application_acceptance 准备 effective_copy 场景数据
            effective_copy = copy_root / "effective.env"
            # 调用 write_secret_file 完成 test_real_backup_restore_and_application_acceptance 此阶段的边界操作
            write_secret_file(effective_copy, effective.read_bytes())
            # Backup encryption keys require the same private creation policy as application secrets.
            backup_key = secret_root / "backup.b64"
            # 调用 write_secret_file 完成 test_real_backup_restore_and_application_acceptance 此阶段的边界操作
            write_secret_file(backup_key, base64.b64encode(secrets.token_bytes(32)))
            # 为 real_backup_restore_and_application_acceptance 准备 backup_key_copy 场景数据
            backup_key_copy = copy_root / "backup.b64"
            # 调用 write_secret_file 完成 test_real_backup_restore_and_application_acceptance 此阶段的边界操作
            write_secret_file(backup_key_copy, backup_key.read_bytes())
            # 为 real_backup_restore_and_application_acceptance 准备 identity 场景数据
            identity = asyncio.run(prepare_records(source, environment, old_environment))
            # 为 real_backup_restore_and_application_acceptance 准备 plan 场景数据
            plan = BackupPlan(
                format="bustoken-backup-plan/v1",
                source=source,
                output_directory=output,
                backup_key_recovery_file=backup_key_copy,
                code_revision="a" * 40,
                resources=resources,
                secrets={
                    "application_env": {"source": effective, "recovery_copy": effective_copy},
                    "credential_keyring": {"source": keyring_path, "recovery_copy": keyring_copy},
                },
            )
            # 为 real_backup_restore_and_application_acceptance 准备 key 场景数据
            key = backup.load_backup_key(backup_key, environ={})
            # 保留 result 的实际执行结果，供 real_backup_restore_and_application_acceptance 核对行为
            result = create_bundle(plan, key, confirm_quiesced=schema)
            # 为 real_backup_restore_and_application_acceptance 准备 directory 场景数据
            directory = Path(result["backup_directory"])
            # 把资源使用限定在 backup.use_connection(target.connection()) 内，退出时交还上下文管理器收尾
            with backup.use_connection(target.connection()):
                # 为 real_backup_restore_and_application_acceptance 准备 target_uuid 场景数据
                target_uuid = server_identity()["server_uuid"]
            # 为 real_backup_restore_and_application_acceptance 准备 restore_plan 场景数据
            restore_plan = RestorePlan(
                format="bustoken-restore-plan/v1",
                target=target,
                expected_server_uuid=target_uuid,
                destination_directory=tmp_path / "restored",
                secret_files={"application_env": effective_copy, "credential_keyring": keyring_copy},
            )
            # 为 real_backup_restore_and_application_acceptance 准备 manifest 场景数据
            manifest = verify_bundle(
                directory, backup.load_backup_key(backup_key_copy, environ={}), restore_plan.secret_files
            )
            # A source alias and a wrong UUID are refused before creating either schema or file target.
            with backup.use_connection(source.connection()):
                # 为 real_backup_restore_and_application_acceptance 准备 source_uuid 场景数据
                source_uuid = server_identity()["server_uuid"]
            # 为 real_backup_restore_and_application_acceptance 准备 wrong 场景数据
            wrong = restore_plan.model_copy(update={"target": source, "expected_server_uuid": source_uuid})
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 real_backup_restore_and_application_acceptance 通过
            with pytest.raises(backup.BackupSecurityError, match="different MySQL"):
                # 调用 restore_bundle 完成 test_real_backup_restore_and_application_acceptance 此阶段的边界操作
                restore_bundle(directory, key, wrong, confirm_target=f"{source_uuid}/{schema}")
            # 核对 restore_plan.destination_directory.exists 满足 real_backup_restore_and_application_acceptance 的预期契约
            assert not restore_plan.destination_directory.exists()
            # 为 real_backup_restore_and_application_acceptance 准备 restored 场景数据
            restored = restore_bundle(directory, key, restore_plan, confirm_target=f"{target_uuid}/{schema}")
            # 核对 identity、restored 满足 real_backup_restore_and_application_acceptance 的预期契约
            assert restored["crypto_inventory"]["credential_envelopes"] == identity["credentials"]
            # 核对 restored 满足 real_backup_restore_and_application_acceptance 的预期契约
            assert restored["crypto_inventory"]["totp_envelopes"] == 1
            # 核对 restored 满足 real_backup_restore_and_application_acceptance 的预期契约
            assert restored["crypto_inventory"]["credential_key_ids"] == ["kek-new", "kek-old"]
            # 逐轮处理 resources.items，使 test_real_backup_restore_and_application_acceptance 按声明的范围推进
            for name, resource in resources.items():
                # 核对 BinOp.read_bytes、resource.path、restore_plan.destination_director… 满足 real_backup_restore_and_appli…
                assert (restore_plan.destination_directory / name / "evidence.dat").read_bytes() == (
                    resource.path / "evidence.dat"
                ).read_bytes()
            # 为 real_backup_restore_and_application_acceptance 准备 repeated 场景数据
            repeated = restore_plan.model_copy(update={"destination_directory": tmp_path / "repeat"})
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 real_backup_restore_and_application_acceptance 通过
            with pytest.raises(backup.BackupSecurityError, match="must not exist"):
                # 调用 restore_bundle 完成 test_real_backup_restore_and_application_acceptance 此阶段的边界操作
                restore_bundle(directory, key, repeated, confirm_target=f"{target_uuid}/{schema}")
            # 核对 repeated.destination_directory.exists 满足 real_backup_restore_and_application_acceptance 的预期契约
            assert not repeated.destination_directory.exists()
            # 为 real_backup_restore_and_application_acceptance 准备 acceptance 场景数据
            acceptance = asyncio.run(
                application_acceptance(
                    target, restore_plan.secret_files, identity, monkeypatch, restore_plan.destination_directory
                )
            )
            # Source is unchanged after the backup, restore and target-only application exercise.
            with backup.use_connection(source.connection()):
                # 核对 database_inventory、schema、manifest 满足 real_backup_restore_and_application_acceptance 的预期契约
                assert database_inventory(schema) == manifest["database_inventory"]
            # 为 real_backup_restore_and_application_acceptance 准备 report 场景数据
            report = {
                "backup": result,
                "restore": restored,
                "application": acceptance,
                "source_unchanged": True,
                "mysql_version": manifest["source"]["mysql_version"],
            }
            # 调用 Path(…).mkdir 完成 test_real_backup_restore_and_application_acceptance 此阶段的边界操作
            Path("var").mkdir(exist_ok=True)
            # 通过 Path(…).write_text 交付 test_real_backup_restore_and_application_acceptance 的输出，使调用方或后续步骤取得结果
            Path("var/r03-real-recovery.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )
