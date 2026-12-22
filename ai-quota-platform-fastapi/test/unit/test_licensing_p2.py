"""真实数据库和签名验证 P2 的人数、组件、HTTP 和后台准入。"""

# 复用 P1 临时签发者，绝不读取正式私钥或用伪造的验签结果替代商业权益。
from collections.abc import AsyncIterator

# 装配 UTC, datetime 依赖，使 test_licensing_p2 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 test_licensing_p2 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 test_licensing_p2 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 test_licensing_p2 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_licensing_p2 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_licensing_p2 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_licensing_p2 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_licensing_p2 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Column, Integer, MetaData, Table, literal, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 装配 Request 依赖，使 test_licensing_p2 使用标准接口完成其职责
from starlette.requests import Request

# 最小恢复库使用项目支持的软删除，完整物理关联约束交给 MySQL 场景验证。
from app.core.config import settings

# 生产入口与真实模型保持一致；只替换数据库来源、已认证身份和外部传输。
from app.core.database import EnterpriseAwareAsyncSession, get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import set_enterprise_context

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import background_runtime, management_api

# The real production adapter proves a denied model request stops before routing.
from app.domains.accounting import gateway_admission, proxy_api

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError

# 复用真实实现 app.domains.alerting，避免在本模块复制其规则
from app.domains.alerting import delivery_api, delivery_verification

# 复用真实实现 app.domains.analytics，避免在本模块复制其规则
from app.domains.analytics import sla_service

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ExportSchedule, NotificationChannel, OAConfig, SSOConfig

# 组件 API 回归装配生产路由，并复用隔离的真实签名授权 fixture。
from app.domains.integrations import api as integrations_api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import approvals as approvals_api

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import audit_compliance as audit_api

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import auth as auth_api

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import branding as branding_api

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import licensing, users

# 复用真实实现 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicensingError

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.models.licensing，避免在本模块复制其规则
from app.domains.platform.models.licensing import LicensingInstallation

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.schemas.licensing，避免在本模块复制其规则
from app.domains.platform.schemas.licensing import LicensingImportInput

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_enforcement as gate

# 观察接口与动作守卫共用临时验签根，不读取正式私钥。
from app.domains.platform.services import licensing_service

# 复用真实实现 app.domains.platform.services.licensing_service，避免在本模块复制其规则
from app.domains.platform.services.licensing_service import (
    count_enabled_users,
    get_licensing_status,
    import_license,
    initialize_installation,
    preview_license,
)

# 复用真实实现 app.domains.platform.services.user_service，避免在本模块复制其规则
from app.domains.platform.services.user_service import UserService

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer


@pytest.fixture
async def admission_db(issuer: Issuer, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncSession]:
    """保留生产用户、日程和审计字段，外键目标仅提供最小隔离表。"""
    # 临时库不访问实际业务数据库；保留模型约束和真实 SQL 查询。
    metadata = MetaData()
    # 凭证只保留外键目标，测试不会读取实际金库或外部通知服务。
    for name in ("enterprises", "departments", "roles", "credentials"):
        # 调用 Table 完成 admission_db 此阶段的边界操作
        Table(name, metadata, Column("id", Integer, primary_key=True))
    # 通知凭证保留企业复合外键列，SQLite 不承载实际金库业务。
    metadata.tables["credentials"].append_column(Column("enterprise_id", Integer))
    # 逐轮处理 User、LicensingInstallation、AuditOutboxEvent、NotificationChann…，使 admission_db 按声明的范围推进
    for model in (
        User,
        LicensingInstallation,
        AuditOutboxEvent,
        NotificationChannel,
        ExportSchedule,
        SSOConfig,
        OAConfig,
    ):
        # 调用 model.__table__.to_metadata 完成 admission_db 此阶段的边界操作
        model.__table__.to_metadata(metadata)
    # 为 admission_db 准备 metadata.tables['audit_outbox_events'].c.id.type 场景数据
    metadata.tables["audit_outbox_events"].c.id.type = Integer()
    # 为 admission_db 准备 metadata.tables['notification_channels'].c.id.type 场景数据
    metadata.tables["notification_channels"].c.id.type = Integer()
    # 为 admission_db 准备 metadata.tables['export_schedules'].c.id.type 场景数据
    metadata.tables["export_schedules"].c.id.type = Integer()
    # 为 admission_db 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 服务 getter 信任临时公钥，仍验证实际签名、部署绑定、时间和摘要。
    monkeypatch.setattr(gate, "get_license_verifier", lambda: issuer.verifier)
    # 为 admission_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(licensing_service, "get_license_verifier", lambda: issuer.verifier)
    # 为 admission_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "DELETE_MODE", "logical")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 为 admission_db 准备 raw 场景数据
            raw = await connection.get_raw_connection()
            # 等待 raw.driver_connection.create_function 完成 admission_db 此阶段的边界操作
            await raw.driver_connection.create_function("CHAR_LENGTH", 1, len)
            # 等待 connection.run_sync 完成 admission_db 此阶段的边界操作
            await connection.run_sync(metadata.create_all)
        # 将数据库操作限定在 EnterpriseAwareAsyncSession(engine, expire_on_com… 的生命周期内，由上下文完成退出处理
        async with EnterpriseAwareAsyncSession(engine, expire_on_commit=False) as db:
            # HTTP 依赖使用同一真实签名验证器。
            db.info["p2_verifier"] = issuer.verifier
            # 四个计费名额加一个固定抵扣的管理员，社区仍只剩一个名额。
            db.add_all(
                [
                    User(id=i, username=f"active-{i}", password_hash="test", role="admin", is_active=True)
                    for i in range(1, 5)
                ]
                + [
                    User(id=99, username="bootstrap-admin", password_hash="test", role="admin", is_active=True),
                    User(id=100, username="disabled", password_hash="test", role="employee", is_active=False),
                    User(
                        id=101,
                        username="deleted",
                        password_hash="test",
                        role="employee",
                        is_active=True,
                        deleted_at=datetime.now(UTC).replace(tzinfo=None),
                    ),
                ]
            )
            # 提交事务，使本次数据库变更生效
            await db.commit()
            # 向调用方逐项交付 db
            yield db
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 撤销上下文和连接，企业感知测试不能污染后续单元用例。
        set_enterprise_context(None)
        # 完成 engine.dispose 的资源收尾，避免 admission_db 结束后继续占用该资源
        await engine.dispose()


async def install(
    db: AsyncSession, issuer: Issuer, *, components: list[str], limit: int = 5, revision: int = 1
) -> None:
    """用真实预览和原子导入安装完整商业快照。"""
    # 允许下一次调用做组件扩展或缩减，修订和摘要均由生产服务检查。
    identity = await initialize_installation(db, user_id=1)
    # 为 install 准备 document 场景数据
    document = issuer.document(
        {"deployment_id": identity.deployment_id, "components": components, "max_users": limit, "revision": revision}
    )
    # 为 install 准备 preview 场景数据
    preview = await preview_license(db, document, verifier=issuer.verifier)
    # 等待 import_license 完成 install 此阶段的边界操作
    await import_license(
        db,
        LicensingImportInput(
            document=document, expected_version=preview.installation_version, preview_hash=preview.preview_hash
        ),
        user_id=1,
        verifier=issuer.verifier,
    )


async def test_fifth_create_succeeds_sixth_and_reactivation_are_atomic(admission_db: AsyncSession) -> None:
    """社区第 5 人成功，第 6 人和重新启用均拒绝；停用后名额立即可用。"""
    # 使用实际用户服务，拒绝不留下账号或已启用状态。
    fifth = await UserService.create_user(admission_db, username="fifth", password="test-password")
    # 核对 count_enabled_users、admission_db 满足 fifth_create_succeeds_sixth_and_reactivation_are_atomic 的预期契约
    assert await count_enabled_users(admission_db) == 5
    # 为 fifth_create_succeeds_sixth_and_reactivation_are_atomic 准备 identity 场景数据
    identity = (await get_licensing_status(admission_db)).deployment_id
    # 核对 identity 满足 fifth_create_succeeds_sixth_and_reactivation_are_atomic 的预期契约
    assert identity is not None
    # 逐轮处理 UserService.create_user、admission_db、UserService.update_user，使 test_fifth_create_succeeds_sixth_and_reactiva…
    for action in (
        lambda: UserService.create_user(admission_db, username="sixth", password="test-password"),
        lambda: UserService.update_user(admission_db, 100, is_active=True),
    ):
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 fifth_create_succeeds_sixth_and_reactivation_are_atomic 通过
        with pytest.raises(LicensingError, match="LICENSE_USER_LIMIT_EXCEEDED"):
            # 等待 action 完成 test_fifth_create_succeeds_sixth_and_reactivation_are_atomic 此阶段的边界操作
            await action()
    # 核对 count_enabled_users、admission_db 满足 fifth_create_succeeds_sixth_and_reactivation_are_atomic 的预期契约
    assert await count_enabled_users(admission_db) == 5
    # 核对 admission_db.scalar、select(…).where、User.username、select、User.id 满足 fifth_create_succeeds_sixth_and_reactivati…
    assert await admission_db.scalar(select(User.id).where(User.username == "sixth")) is None
    # 重复 active 不增加人数，资料、停用和删除不应被超额或缺组件拦住。
    await UserService.update_user(admission_db, fifth["id"], is_active=True, position="unchanged admission")
    # 等待 UserService.update_user 完成 test_fifth_create_succeeds_sixth_and_reactivation_are_atomic 此阶段的边界操作
    await UserService.update_user(admission_db, fifth["id"], is_active=False)
    # 等待 UserService.update_user 完成 test_fifth_create_succeeds_sixth_and_reactivation_are_atomic 此阶段的边界操作
    await UserService.update_user(admission_db, 100, is_active=True)
    # 核对 count_enabled_users、admission_db 满足 fifth_create_succeeds_sixth_and_reactivation_are_atomic 的预期契约
    assert await count_enabled_users(admission_db) == 5
    # 核对 Await.deployment_id、identity、get_licensing_status、admission_db 满足 fifth_create_succeeds_sixth_and_reactivation…
    assert (await get_licensing_status(admission_db)).deployment_id == identity


async def test_people_only_license_does_not_grant_reports(admission_db: AsyncSession, issuer: Issuer) -> None:
    """仅扩人数可创建第 6 人，但人数少或 admin 角色不能代替报表组件。"""
    # 完整空组件快照属于合法的人数授权。
    await install(admission_db, issuer, components=[], limit=6)
    # 等待 UserService.create_user 完成 test_people_only_license_does_not_grant_reports 此阶段的边界操作
    await UserService.create_user(admission_db, username="fifth", password="test-password")
    # 等待 UserService.create_user 完成 test_people_only_license_does_not_grant_reports 此阶段的边界操作
    await UserService.create_user(admission_db, username="sixth", password="test-password")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 people_only_license_does_not_grant_reports 通过
    with pytest.raises(LicensingError, match="LICENSE_COMPONENT_NOT_AUTHORIZED"):
        # 等待 gate.require_report_delivery 完成 test_people_only_license_does_not_grant_reports 此阶段的边界操作
        await gate.require_report_delivery(admission_db)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 people_only_license_does_not_grant_reports 通过
    with pytest.raises(LicensingError, match="LICENSE_USER_LIMIT_EXCEEDED"):
        # 等待 UserService.create_user 完成 test_people_only_license_does_not_grant_reports 此阶段的边界操作
        await UserService.create_user(admission_db, username="seventh", password="test-password")


async def test_model_inference_uses_signed_user_limit_without_component_entitlement(
    admission_db: AsyncSession, issuer: Issuer
) -> None:
    """基础模型能力按签名人数准入，空商业组件集合不会关闭基础推理。"""
    # 社区五人边界可用；商业授权只提高到六人且不附送任何商业组件。
    await gate.require_model_inference(admission_db)
    # 等待 UserService.create_user 完成 test_model_inference_uses_signed_user_limit_without_component_entitlement 此阶段的边界操作
    await UserService.create_user(admission_db, username="fifth", password="test-password")
    # 等待 gate.require_model_inference 完成 test_model_inference_uses_signed_user_limit_without_component_entitlement 此阶段的…
    await gate.require_model_inference(admission_db)
    # 等待 install 完成 test_model_inference_uses_signed_user_limit_without_component_entitlement 此阶段的边界操作
    await install(admission_db, issuer, components=[], limit=6)
    # 等待 UserService.create_user 完成 test_model_inference_uses_signed_user_limit_without_component_entitlement 此阶段的边界操作
    await UserService.create_user(admission_db, username="sixth", password="test-password")
    # 等待 gate.require_model_inference 完成 test_model_inference_uses_signed_user_limit_without_component_entitlement 此阶段的…
    await gate.require_model_inference(admission_db)
    # 缩减签名人数不删账号，但会拒绝后续模型请求并同步 capability。
    await install(admission_db, issuer, components=[], limit=5, revision=2)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 model_inference_uses_signed_user_limit_without_component_entitlement 通过
    with pytest.raises(LicensingError, match="LICENSE_USER_LIMIT_EXCEEDED"):
        # 等待 gate.require_model_inference 完成 test_model_inference_uses_signed_user_limit_without_component_entitlement …
        await gate.require_model_inference(admission_db)
    # 核对 Await.actions[索引].allowed、Await.actions、gate.get_licensing_capab… 满足 model_inference_uses_signed_user_limit_wi…
    assert not (await gate.get_licensing_capabilities(admission_db)).actions["model.inference"].allowed


@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
async def test_production_model_admission_rejects_over_limit_before_routing(
    admission_db: AsyncSession, protocol: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """所有模型协议均在上游路由、预占和派发前执行真实签名人数守卫。"""
    # 写入仅供本用例模拟迁移存量超额；生产账号写入口仍拒绝超过社区上限。
    admission_db.add_all(
        [
            User(
                id=200 + index,
                username=f"legacy-overage-{index}",
                password_hash="test",
                role="employee",
                is_active=True,
            )
            for index in range(2)
        ]
    )
    # 提交事务，使本次数据库变更生效
    await admission_db.commit()
    # 核对 admission_db.bind 满足 production_model_admission_rejects_over_limit_before_routing 的预期契约
    assert admission_db.bind is not None
    # 数据库时间由同一个 SQLite 临时 session 提供，授权判断继续调用实际验签服务。
    monkeypatch.setattr(
        gateway_admission,
        "func",
        SimpleNamespace(utc_timestamp=lambda _precision: literal(datetime.now(UTC))),
    )
    # 为 production_model_admission_rejects_over_limit_before_routing 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        gateway_admission.SecurityService,
        "check_ip_whitelist",
        AsyncMock(return_value={"passed": True}),
    )
    # 为 production_model_admission_rejects_over_limit_before_routing 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        gateway_admission,
        "validate_content",
        AsyncMock(side_effect=lambda _session, **values: values["value"]),
    )
    # 路由目录在人数拒绝之后才可访问，误序会令本替身立即失败。
    monkeypatch.setattr(
        gateway_admission,
        "SqlAlchemyRateCatalogSource",
        lambda _session: pytest.fail("Over-limit model requests must be rejected before routing."),
    )

    # 复用真实实现 test.unit.test_be08_gateway_admission_acceptance，避免在本模块复制其规则
    from test.unit.test_be08_gateway_admission_acceptance import common

    # 外部鉴权与限流只提供已认证身份；人数/签名判断仍由生产准入服务执行。
    _, _, _, services = common()
    # 为 production_model_admission_rejects_over_limit_before_routing 准备 factory 场景数据
    factory = async_sessionmaker(admission_db.bind, expire_on_commit=False)
    # 为 production_model_admission_rejects_over_limit_before_routing 准备 production 场景数据
    production = gateway_admission.ProductionGatewayAdmission(factory, services)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 production_model_admission_rejects_over_limit_before_routing 通过
    with pytest.raises(GatewayError, match="LICENSE_USER_LIMIT_EXCEEDED") as failure:
        # 等待 production 完成 test_production_model_admission_rejects_over_limit_before_routing 此阶段的边界操作
        await production(
            raw_key="test-key",
            body={"model": "gpt"},
            protocol=protocol,
            idempotency_key=None,
            client_ip="203.0.113.1",
            stream=protocol == "openai_responses",
        )
    # 核对 failure.value.status_code 满足 production_model_admission_rejects_over_limit_before_routing 的预期契约
    assert failure.value.status_code == 403
    # 核对 production_model_admission_rejects_over_limit_before_routing 的调用或失败契约，防止仅返回成功而漏验副作用
    services["user_request_limiter"].release.assert_awaited_once()


async def test_gateway_idempotent_replay_bypasses_new_model_license_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """已持久化请求的同键重放不被新模型准入门禁误当成新业务操作。"""

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway_production

    # 复用真实实现 test.unit.test_be08_gateway_admission_acceptance，避免在本模块复制其规则
    from test.unit.test_be08_gateway_admission_acceptance import common

    # 命中的对象代表已受理的历史记录；请求摘要仍按生产规范逐字节匹配。
    body = {"model": "gpt"}
    # 为 gateway_idempotent_replay_bypasses_new_model_license_check 准备 existing 场景数据
    existing = SimpleNamespace(
        request_payload_hash=gateway_admission.request_payload_hash(body),
        status="accounted",
        request_id="existing-request",
    )
    # 为 gateway_idempotent_replay_bypasses_new_model_license_check 准备 replay_state 场景数据
    replay_state = SimpleNamespace(status="completed", response_snapshot={"id": "stored-response"})

    # 数据库替身只返回时间和预置历史请求，不创建额度、供应商或网关请求行。
    class ReplaySession:
        """Return one existing idempotent row without adding durable work."""

        async def __aenter__(self) -> "ReplaySession":
            """Provide the connection-shaped context used by the gateway adapter."""
            # 将 self 交还调用方，作为 __aenter__ 的处理结果
            return self

        async def __aexit__(self, *_args: object) -> bool:
            """Leave the inert replay fixture without suppressing exceptions."""
            # 将 此分支约定的值 交还调用方，作为 __aexit__ 的处理结果
            return False

        async def scalar(self, _statement: object) -> datetime:
            """Return the database-time value needed before replay lookup."""
            # 将 datetime.now、UTC 交还调用方，作为 scalar 的处理结果
            return datetime.now(UTC)

        async def commit(self) -> None:
            """Keep the tested content-validation commit side effect inert."""
            # 将 此分支约定的值 交还调用方，作为 commit 的处理结果
            return None

        async def execute(self, _statement: object) -> SimpleNamespace:
            """Expose only the previously accepted idempotent request row."""
            # 将 SimpleNamespace、existing 交还调用方，作为 execute 的处理结果
            return SimpleNamespace(scalar_one_or_none=lambda: existing)

    # If the guard moves ahead of replay lookup, this test fails before it can return stored state.
    guard = AsyncMock(side_effect=AssertionError("A stored idempotent replay is not a new model request."))
    # 为 gateway_idempotent_replay_bypasses_new_model_license_check 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_admission, "require_model_inference", guard)
    # 为 gateway_idempotent_replay_bypasses_new_model_license_check 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_admission, "validate_content", AsyncMock(return_value=body))
    # 为 gateway_idempotent_replay_bypasses_new_model_license_check 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        gateway_admission.SecurityService,
        "check_ip_whitelist",
        AsyncMock(return_value={"passed": True}),
    )
    # 为 gateway_idempotent_replay_bypasses_new_model_license_check 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_production, "request_state_from_model", lambda *_args: replay_state)
    # 为 gateway_idempotent_replay_bypasses_new_model_license_check 准备 (_, _, _, services) 场景数据
    _, _, _, services = common()
    # 保留 result 的实际执行结果，供 gateway_idempotent_replay_bypasses_new_model_license_check 核对行为
    result = await gateway_admission.ProductionGatewayAdmission(lambda: ReplaySession(), services)(
        raw_key="test-key",
        body=body,
        protocol="openai_chat",
        idempotency_key="existing-idempotency-key",
        client_ip="203.0.113.1",
        stream=False,
    )
    # 核对 result.replay_request、replay_state 满足 gateway_idempotent_replay_bypasses_new_model_license_check 的预期契约
    assert result.replay_request is replay_state
    # 核对 gateway_idempotent_replay_bypasses_new_model_license_check 的调用或失败契约，防止仅返回成功而漏验副作用
    guard.assert_not_awaited()


async def test_report_extension_reduction_and_sla_dependency(admission_db: AsyncSession, issuer: Issuer) -> None:
    """A → A+B → A 的缩减立即生效，SLA 定时内容必须同时具备两项权益。"""
    # 自动分发只授予普通报表，不能顺便开放 SLA 周期内容。
    await install(admission_db, issuer, components=["reports.delivery_automation"])
    # 等待 gate.require_report_delivery 完成 test_report_extension_reduction_and_sla_dependency 此阶段的边界操作
    await gate.require_report_delivery(admission_db)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 report_extension_reduction_and_sla_dependency 通过
    with pytest.raises(LicensingError, match="LICENSE_COMPONENT_NOT_AUTHORIZED"):
        # 等待 gate.require_report_delivery 完成 test_report_extension_reduction_and_sla_dependency 此阶段的边界操作
        await gate.require_report_delivery(admission_db, {"report_type": "sla"})
    # 等待 install 完成 test_report_extension_reduction_and_sla_dependency 此阶段的边界操作
    await install(admission_db, issuer, components=["reports.delivery_automation", "operations.sla"], revision=2)
    # 等待 gate.require_report_delivery 完成 test_report_extension_reduction_and_sla_dependency 此阶段的边界操作
    await gate.require_report_delivery(admission_db, {"report_type": "sla"})
    # 等待 install 完成 test_report_extension_reduction_and_sla_dependency 此阶段的边界操作
    await install(admission_db, issuer, components=["operations.sla"], revision=3)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 report_extension_reduction_and_sla_dependency 通过
    with pytest.raises(LicensingError, match="LICENSE_COMPONENT_NOT_AUTHORIZED"):
        # 等待 gate.require_report_delivery 完成 test_report_extension_reduction_and_sla_dependency 此阶段的边界操作
        await gate.require_report_delivery(admission_db, {"report_type": "sla"})


@pytest.mark.parametrize("entry", ["saved_test", "draft_test", "sla_create", "sla_write", "export_write"])
async def test_direct_services_refuse_before_files_or_transport(
    admission_db: AsyncSession, entry: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """服务内部直接调用也拒绝，未授权不能生成附件、读取金库或向外发送。"""
    # 外部传输替身只用于证明没有触发副作用，许可检查和数据库均为真实实现。
    transport, secret = AsyncMock(), AsyncMock()
    # 为 direct_services_refuse_before_files_or_transport 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(delivery_verification, "_execute", transport)
    # 为 direct_services_refuse_before_files_or_transport 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(delivery_verification, "_secret", secret)
    # 为 direct_services_refuse_before_files_or_transport 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_runtime.settings, "EXPORT_OUTPUT_DIRECTORY", str(tmp_path))
    # 临时社区签名策略已存在，只检查执行入口是否额外生成任何文件。
    existing_files = set(tmp_path.iterdir())
    # 为 direct_services_refuse_before_files_or_transport 准备 schedule 场景数据
    schedule = ExportSchedule(id=1, enterprise_id=10, filter_spec={"report_type": "sla"}, format="csv")
    # 为 direct_services_refuse_before_files_or_transport 准备 actor 场景数据
    actor = User(id=1, role="admin", is_active=True)
    # 为 direct_services_refuse_before_files_or_transport 准备 now 场景数据
    now = datetime.now(UTC).replace(tzinfo=None)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 direct_services_refuse_before_files_or_transport 通过
    with pytest.raises(LicensingError, match="LICENSE_COMPONENT_NOT_AUTHORIZED"):
        # 依据 entry.endswith 区分处理路径，保证 test_direct_services_refuse_before_files_or_transport 只执行适用分支
        if entry.endswith("test"):
            # 等待 delivery_verification.test_schedule 完成 test_direct_services_refuse_before_files_or_transport 此阶段的边界操作
            await delivery_verification.test_schedule(
                admission_db,
                user=actor,
                enterprise_id=10,
                schedule=schedule if entry == "saved_test" else None,
                draft={"format": "csv"} if entry == "draft_test" else None,
            )
        # 依据 entry 区分处理路径，保证 test_direct_services_refuse_before_files_or_transport 只执行适用分支
        elif entry == "sla_create":
            # 等待 sla_service.create_report_schedule 完成 test_direct_services_refuse_before_files_or_transport 此阶段的边界操作
            await sla_service.create_report_schedule(
                admission_db,
                enterprise_id=10,
                name="SLA",
                frequency="daily",
                timezone_name="UTC",
                output_format="csv",
                notification_channel_id=None,
                filters={},
            )
        # 依据 entry 区分处理路径，保证 test_direct_services_refuse_before_files_or_transport 只执行适用分支
        elif entry == "sla_write":
            # 等待 sla_service.write_scheduled_report 完成 test_direct_services_refuse_before_files_or_transport 此阶段的边界操作
            await sla_service.write_scheduled_report(admission_db, schedule, now)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 background_runtime._write_export 完成 test_direct_services_refuse_before_files_or_transport 此阶段的边界操作
            await background_runtime._write_export(admission_db, schedule, now)
    # 核对 direct_services_refuse_before_files_or_transport 的调用或失败契约，防止仅返回成功而漏验副作用
    transport.assert_not_awaited()
    # 核对 direct_services_refuse_before_files_or_transport 的调用或失败契约，防止仅返回成功而漏验副作用
    secret.assert_not_awaited()
    # 核对 existing_files、set、tmp_path.iterdir 满足 direct_services_refuse_before_files_or_transport 的预期契约
    assert set(tmp_path.iterdir()) == existing_files


async def test_expired_tampered_and_over_limit_licenses_keep_recovery_open(
    admission_db: AsyncSession, issuer: Issuer
) -> None:
    """失效与超额拒绝新报表和人数增长，管理员可编辑、停用、删除和重新导入。"""
    # 用合法快照降低到三人，保留四个现有账号且明确报告超额。
    await install(admission_db, issuer, components=["reports.delivery_automation"], limit=3)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 expired_tampered_and_over_limit_licenses_keep_recovery_open 通过
    with pytest.raises(LicensingError, match="LICENSE_USER_LIMIT_EXCEEDED"):
        # 等待 gate.require_report_delivery 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
        await gate.require_report_delivery(admission_db)
    # 等待 UserService.update_user 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
    await UserService.update_user(admission_db, 4, is_active=False, position="recovery")
    # 等待 gate.require_report_delivery 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
    await gate.require_report_delivery(admission_db)
    # 损坏文件不回退社区成功；安全操作和许可更高修订恢复仍可用。
    await admission_db.execute(update(LicensingInstallation).values(signed_document="damaged"))
    # 提交事务，使本次数据库变更生效
    await admission_db.commit()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 expired_tampered_and_over_limit_licenses_keep_recovery_open 通过
    with pytest.raises(LicensingError, match="LICENSE_DOCUMENT_INVALID"):
        # 等待 UserService.update_user 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
        await UserService.update_user(admission_db, 100, is_active=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 expired_tampered_and_over_limit_licenses_keep_recovery_open 通过
    with pytest.raises(LicensingError, match="LICENSE_DOCUMENT_INVALID"):
        # 等待 gate.require_model_inference 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
        await gate.require_model_inference(admission_db)
    # 等待 UserService.update_user 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
    await UserService.update_user(admission_db, 3, is_active=False)
    # 等待 UserService.delete_user 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
    await UserService.delete_user(admission_db, 100)
    # 等待 install 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
    await install(admission_db, issuer, components=["reports.delivery_automation"], revision=2)
    # 等待 gate.require_report_delivery 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
    await gate.require_report_delivery(admission_db)
    # 即使数据库摘要匹配真实过期签名，时效校验仍不得放行。
    identity = (await get_licensing_status(admission_db, verifier=issuer.verifier)).deployment_id
    # 为 expired_tampered_and_over_limit_licenses_keep_recovery_open 准备 expired 场景数据
    expired = issuer.document(
        {
            "deployment_id": identity,
            "revision": 3,
            "issued_at": issuer.now - 30,
            "not_before": issuer.now - 30,
            "expires_at": issuer.now - 1,
        }
    )
    # 有效签名的原始解码保留摘要，过期拒绝由实际动作时效校验完成。
    envelope = issuer.verifier._decode_document(expired)
    # 等待 admission_db.execute 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
    await admission_db.execute(
        update(LicensingInstallation).values(
            signed_document=expired, accepted_revision=3, document_digest=envelope.digest
        )
    )
    # 提交事务，使本次数据库变更生效
    await admission_db.commit()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 expired_tampered_and_over_limit_licenses_keep_recovery_open 通过
    with pytest.raises(LicensingError, match="LICENSE_EXPIRED"):
        # 等待 gate.require_report_delivery 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
        await gate.require_report_delivery(admission_db)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 expired_tampered_and_over_limit_licenses_keep_recovery_open 通过
    with pytest.raises(LicensingError, match="LICENSE_EXPIRED"):
        # 等待 gate.require_model_inference 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
        await gate.require_model_inference(admission_db)
    # 到期不阻断离线预览与完整换发；更高修订恢复准入且保留现有账号。
    await install(admission_db, issuer, components=["reports.delivery_automation"], revision=4)
    # 等待 gate.require_report_delivery 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
    await gate.require_report_delivery(admission_db)
    # 等待 gate.require_model_inference 完成 test_expired_tampered_and_over_limit_licenses_keep_recovery_open 此阶段的边界操作
    await gate.require_model_inference(admission_db)
    # 核对 Await.accepted_revision、get_licensing_status、admission_db、issuer… 满足 expired_tampered_and_over_limit_licenses_…
    assert (await get_licensing_status(admission_db, verifier=issuer.verifier)).accepted_revision == 4


@pytest.mark.parametrize(
    ("language", "protocol", "expected"),
    [
        ("en", "openai_chat", "enabled account limit"),
        ("zh-CN", "openai_responses", "启用账号"),
        ("en", "anthropic_messages", "enabled account limit"),
    ],
)
def test_model_license_error_is_localized_in_each_protocol_envelope(
    language: str, protocol: str, expected: str
) -> None:
    """模型准入错误保留稳定机器码，并在公开协议响应中返回本地化原因。"""
    # 只有请求语言上下文被设置，错误码和 HTTP 状态仍经过真实响应渲染器。
    token = proxy_api._current_language.set(language)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留 response 的实际执行结果，供 model_license_error_is_localized_in_each_protocol_envelope 核对行为
        response = proxy_api._error_response(GatewayError("LICENSE_USER_LIMIT_EXCEEDED", status_code=403), protocol)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 proxy_api._current_language.reset 完成 test_model_license_error_is_localized_in_each_protocol_envelope 此阶段的边…
        proxy_api._current_language.reset(token)
    # 恢复 body 的结构化输入，后续逻辑只处理解析后的数据形状
    body = json.loads(response.body)
    # 所有协议均把稳定授权机器码放在顶层 error 对象中。
    assert response.status_code == 403
    # 核对 body 满足 model_license_error_is_localized_in_each_protocol_envelope 的预期契约
    assert body["error"]["code"] == "LICENSE_USER_LIMIT_EXCEEDED"
    # 核对 expected、body 满足 model_license_error_is_localized_in_each_protocol_envelope 的预期契约
    assert expected in body["error"]["message"]


async def test_owner_capabilities_count_all_enterprises_without_leaking_totals(admission_db: AsyncSession) -> None:
    """企业感知会话仍按部署总人数判定，非管理员响应中没有人数或标识。"""
    # Core 更新模拟其他企业账号，不影响 ORM 的既有租户过滤。
    await admission_db.execute(update(User.__table__).where(User.id == 4).values(enterprise_id=11))
    # 提交事务，使本次数据库变更生效
    await admission_db.commit()
    # 调用 set_enterprise_context 完成 test_owner_capabilities_count_all_enterprises_without_leaking_totals 此阶段的边界操作
    set_enterprise_context(10)
    # 核对 count_enabled_users、admission_db 满足 owner_capabilities_count_all_enterprises_without_leaking_totals 的预期契约
    assert await count_enabled_users(admission_db) == 4
    # 生成 capabilities 的传输或持久化表示，保持边界上的数据形状明确
    capabilities = (await gate.get_licensing_capabilities(admission_db)).model_dump()
    # 核对 capabilities 满足 owner_capabilities_count_all_enterprises_without_leaking_totals 的预期契约
    assert capabilities["actions"]["user.create_enabled"]["allowed"] is True
    # 核对 capabilities.keys 满足 owner_capabilities_count_all_enterprises_without_leaking_totals 的预期契约
    assert not {"user_count", "authorized_user_limit", "community_user_limit", "deployment_id"} & capabilities.keys()
    # 核对 admission_db.scalar、select、LicensingInstallation.id 满足 owner_capabilities_count_all_enterprises_without_leakin…
    assert await admission_db.scalar(select(LicensingInstallation.id)) is None


def api_for(db: AsyncSession, role: str) -> FastAPI:
    """装配生产路由、认证权限和异常处理，只替换已登录身份及会话来源。"""
    # 语言中间件和生产异常处理器实际通电验证英文错误，不直接测试翻译函数。
    api = FastAPI()
    # 逐轮处理 licensing.router、users.router、delivery_api.router、management_…，使 api_for 按声明的范围推进
    for router in (
        licensing.router,
        users.router,
        delivery_api.router,
        management_api.router,
        audit_api.router,
        auth_api.router,
        approvals_api.router,
        branding_api.router,
        integrations_api.router,
        content_safety_api.router,
    ):
        # 调用 api.include_router 完成 api_for 此阶段的边界操作
        api.include_router(router)
    # 调用 api.add_middleware 完成 api_for 此阶段的边界操作
    api.add_middleware(LanguageMiddleware)
    # 调用 api.add_exception_handler 完成 api_for 此阶段的边界操作
    api.add_exception_handler(LicensingError, gate.licensing_error_handler)

    async def database() -> AsyncIterator[AsyncSession]:
        """请求共享隔离会话，错误时与生产依赖一样撤销未完成事务。"""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 db
            yield db
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception:
            # 回滚事务，撤销尚未提交的数据库变更
            await db.rollback()
            # 终止 database 此条失败路径，将异常交给调用方决定后续处理
            raise

    # 用户服务的真实角色判断不会被替身许可放行覆盖。
    api.dependency_overrides[get_db] = database
    # 为 api_for 绑定 api.dependency_overrides[licensing.get_license_verifie… 回调，使后续调用复用同一处理规则
    api.dependency_overrides[licensing.get_license_verifier] = lambda: db.info["p2_verifier"]
    # 为 api_for 绑定 api.dependency_overrides[get_current_user] 回调，使后续调用复用同一处理规则
    api.dependency_overrides[get_current_user] = lambda: User(id=1, role=role, enterprise_id=10, is_active=True)
    # 将 api 交还调用方，作为 api_for 的处理结果
    return api


@pytest.mark.parametrize("role", ["admin", "enterprise_owner", "employee"])
async def test_http_role_boundary_capabilities_and_english_refusal(admission_db: AsyncSession, role: str) -> None:
    """权限拒绝优先保留，能管理报表的角色也必须具备商业授权。"""
    # 草稿服务在商业拒绝前没有外部调用，人数原始值只向平台管理员开放。
    async with AsyncClient(transport=ASGITransport(app=api_for(admission_db, role)), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 http_role_boundary_capabilities_and_english_refusal 核对行为
        response = await client.get("/api/v1/licensing/capabilities")
        # 核对 response.status_code 满足 http_role_boundary_capabilities_and_english_refusal 的预期契约
        assert response.status_code == 200
        # 核对 json.dumps、response.json 满足 http_role_boundary_capabilities_and_english_refusal 的预期契约
        assert "user_count" not in json.dumps(response.json())
        # 为 http_role_boundary_capabilities_and_english_refusal 准备 status 场景数据
        status = await client.get("/api/v1/licensing/status")
        # 核对 status.status_code、role 满足 http_role_boundary_capabilities_and_english_refusal 的预期契约
        assert status.status_code == (200 if role == "admin" else 403)
        # 为 http_role_boundary_capabilities_and_english_refusal 准备 rejected 场景数据
        rejected = await client.post(
            "/api/v1/exports/schedule-drafts/tests", json={"enterprise_id": 10}, headers={"Accept-Language": "en"}
        )
        # 核对 rejected.status_code 满足 http_role_boundary_capabilities_and_english_refusal 的预期契约
        assert rejected.status_code == 403
        # 依据 role 区分处理路径，保证 test_http_role_boundary_capabilities_and_english_refusal 只执行适用分支
        if role != "employee":
            # 核对 rejected.json 满足 http_role_boundary_capabilities_and_english_refusal 的预期契约
            assert rejected.json()["data"]["reason_code"] == "LICENSE_COMPONENT_NOT_AUTHORIZED"
            # 核对 rejected.json 满足 http_role_boundary_capabilities_and_english_refusal 的预期契约
            assert "commercial component" in rejected.json()["message"]


async def test_worker_marks_unlicensed_schedule_without_writing(
    admission_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """后台领取后再次验权，拒绝走现有 error 状态，保留到期边界与历史。"""
    # 使用真实到期日程行，scope 查询、savepoint 和诊断落库均沿用生产逻辑。
    schedule = ExportSchedule(
        enterprise_id=10,
        schedule_code="guarded",
        name="guarded",
        scope_type="enterprise",
        scope_key="enterprise:10",
        filter_spec={},
        filter_hash=b"a" * 32,
        frequency="daily",
        schedule_spec={},
        timezone="UTC",
        format="csv",
        status="active",
        next_run_at=datetime(2026, 10, 1),
        version=1,
    )
    # 通过 admission_db.add 维护 test_worker_marks_unlicensed_schedule_without_writing 的阶段集合，使后续成员处理基于最新状态
    admission_db.add(schedule)
    # 提交事务，使本次数据库变更生效
    await admission_db.commit()

    class SessionContext:
        """后台 pass 复用隔离库，不关闭测试拥有的会话。"""

        async def __aenter__(self) -> AsyncSession:
            """提供真实会话。"""
            # 领取边界单独替换，其余授权与数据库写入仍为真实 SQL。
            return admission_db

        async def __aexit__(self, *args: object) -> None:
            """由生产 pass 负责提交，测试在后续检查结果。"""
            # 上下文退出不丢弃测试仍需检查的对象。
            return None

    # 为 worker_marks_unlicensed_schedule_without_writing 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_runtime, "async_session", SessionContext)
    # 最小 enterprise 外键桩不承载领取查询；真实 MySQL 专项覆盖企业有效性与行锁。
    monkeypatch.setattr(background_runtime, "_claim_export_schedules", AsyncMock(return_value=[schedule]))
    # 为 worker_marks_unlicensed_schedule_without_writing 准备 write 场景数据
    write = AsyncMock()
    # 为 worker_marks_unlicensed_schedule_without_writing 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_runtime, "_write_export", write)
    # 核对 background_runtime.run_export_schedule_pass 满足 worker_marks_unlicensed_schedule_without_writing 的预期契约
    assert await background_runtime.run_export_schedule_pass() == 0
    # 核对 worker_marks_unlicensed_schedule_without_writing 的调用或失败契约，防止仅返回成功而漏验副作用
    write.assert_not_awaited()
    # 从数据库重新读取实体状态
    await admission_db.refresh(schedule)
    # 核对 schedule.status、schedule.last_error_code 满足 worker_marks_unlicensed_schedule_without_writing 的预期契约
    assert schedule.status == "error" and schedule.last_error_code == "LICENSE_COMPONENT_NOT_AUTHORIZED"
    # 核对 schedule.next_run_at、schedule.last_run_at、datetime 满足 worker_marks_unlicensed_schedule_without_writing 的预期契约
    assert schedule.next_run_at == datetime(2026, 10, 1) and schedule.last_run_at is None


async def test_http_user_creation_and_reactivation_refuse_at_five(admission_db: AsyncSession) -> None:
    """直调实际用户路由也拒绝第六人，失败不写用户或审计。"""
    # 先占满名额，随后调用实际事务、角色检查和服务，而非直接模拟 HTTP 响应。
    await UserService.create_user(admission_db, username="fifth", password="test-password")
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api_for(a… 内，退出时交还上下文管理器收尾
    async with AsyncClient(
        transport=ASGITransport(app=api_for(admission_db, "admin")), base_url="http://test"
    ) as client:
        # 逐轮处理 此处限定的输入，使 test_http_user_creation_and_reactivation_refuse_at_five 按声明的范围推进
        for method, path, body in (
            # 保留原角色矩阵，平台管理员可创建企业主而不能创建第二个系统管理员。
            (
                "POST",
                "/api/v1/users",
                {
                    "username": "http-sixth",
                    "password": "test-password",
                    "role": "enterprise_owner",
                    "enterprise_id": 10,
                },
            ),
            ("PUT", "/api/v1/users/100", {"is_active": True}),
        ):
            # 保留 response 的实际执行结果，供 http_user_creation_and_reactivation_refuse_at_five 核对行为
            response = await client.request(method, path, json=body, headers={"Accept-Language": "en"})
            # 核对 response.status_code 满足 http_user_creation_and_reactivation_refuse_at_five 的预期契约
            assert response.status_code == 403
            # 核对 response.json(…)[索引].get、response.json 满足 http_user_creation_and_reactivation_refuse_at_five 的预期契约
            assert response.json()["data"].get("reason_code") == "LICENSE_USER_LIMIT_EXCEEDED", response.json()
            # 核对 response.json 满足 http_user_creation_and_reactivation_refuse_at_five 的预期契约
            assert "account limit" in response.json()["message"]
    # 核对 count_enabled_users、admission_db 满足 http_user_creation_and_reactivation_refuse_at_five 的预期契约
    assert await count_enabled_users(admission_db) == 5
    # 核对 admission_db.scalar、select(…).where、User.username、select、User.id 满足 http_user_creation_and_reactivation_refuse…
    assert await admission_db.scalar(select(User.id).where(User.username == "http-sixth")) is None


async def test_generic_schedule_http_blocks_create_activation_but_allows_pause_delete(
    admission_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """通用管理入口不能绕过组件，原有日程可在无授权时暂停或删除。"""
    # 本例只隔离外键引用业务验证，角色依赖、真实许可、CRUD 和事务均保持实际实现。
    monkeypatch.setattr(management_api, "_references_allowed", AsyncMock(return_value=True))
    # 为 generic_schedule_http_blocks_create_activation_but_allows_pause_delete 准备 row 场景数据
    row = ExportSchedule(
        enterprise_id=10,
        schedule_code="legacy",
        name="legacy",
        scope_type="enterprise",
        scope_key="enterprise:10",
        filter_spec={},
        filter_hash=b"a" * 32,
        frequency="daily",
        schedule_spec={},
        timezone="UTC",
        format="csv",
        status="active",
        next_run_at=datetime(2026, 10, 1),
        version=1,
    )
    # 通过 admission_db.add 维护 test_generic_schedule_http_blocks_create_activation_but_allows_pause_delete 的阶段集合，使后续成员处理基…
    admission_db.add(row)
    # 提交事务，使本次数据库变更生效
    await admission_db.commit()
    # 为 generic_schedule_http_blocks_create_activation_but_allows_pause_delete 准备 row_id 场景数据
    row_id = row.id
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api_for(a… 内，退出时交还上下文管理器收尾
    async with AsyncClient(
        transport=ASGITransport(app=api_for(admission_db, "admin")), base_url="http://test"
    ) as client:
        # 为 generic_schedule_http_blocks_create_activation_but_allows_pause_delete 准备 denied 场景数据
        denied = await client.post(
            "/api/v1/management/export-schedules", json={"enterprise_id": 10, "status": "paused"}
        )
        # 核对 denied.status_code 满足 generic_schedule_http_blocks_create_activation_but_allows_pause_delete 的预期契约
        assert denied.status_code == 403
        # 为 generic_schedule_http_blocks_create_activation_but_allows_pause_delete 准备 paused 场景数据
        paused = await client.put(f"/api/v1/management/export-schedules/{row_id}", json={"status": "paused"})
        # 核对 paused.status_code 满足 generic_schedule_http_blocks_create_activation_but_allows_pause_delete 的预期契约
        assert paused.status_code == 200
        # 为 generic_schedule_http_blocks_create_activation_but_allows_pause_delete 准备 denied 场景数据
        denied = await client.put(f"/api/v1/management/export-schedules/{row_id}", json={"status": "active"})
        # 核对 denied.status_code 满足 generic_schedule_http_blocks_create_activation_but_allows_pause_delete 的预期契约
        assert denied.status_code == 403
        # 从数据库重新读取实体状态
        await admission_db.refresh(row)
        # 核对 row.status 满足 generic_schedule_http_blocks_create_activation_but_allows_pause_delete 的预期契约
        assert row.status == "paused"
        # 为 generic_schedule_http_blocks_create_activation_but_allows_pause_delete 准备 deleted 场景数据
        deleted = await client.delete(f"/api/v1/management/export-schedules/{row_id}")
        # 核对 deleted.status_code 满足 generic_schedule_http_blocks_create_activation_but_allows_pause_delete 的预期契约
        assert deleted.status_code == 200


async def test_bad_community_policy_fails_closed_and_rolls_back_first_write(
    admission_db: AsyncSession, issuer: Issuer
) -> None:
    """签名策略损坏时不会回退可编辑常量或零人，首次写入也不能遗留部署行。"""

    # 仅篡改测试临时策略，正式签名资源不参与此场景。
    from app.domains.platform import licensing_crypto

    # 通过 BinOp.write_text 交付 test_bad_community_policy_fails_closed_and_rolls_back_first_write 的输出，使调用方或后续步骤取得结果
    (licensing_crypto.RESOURCE_DIRECTORY / "community-policy.json").write_text("{}", encoding="utf-8")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 bad_community_policy_fails_closed_and_rolls_back_first_write 通过
    with pytest.raises(LicensingError, match="LICENSE_COMMUNITY_POLICY_INVALID"):
        # 等待 UserService.create_user 完成 test_bad_community_policy_fails_closed_and_rolls_back_first_write 此阶段的边界操作
        await UserService.create_user(admission_db, username="unverified", password="test-password")
    # 核对 admission_db.scalar、select、LicensingInstallation.id 满足 bad_community_policy_fails_closed_and_rolls_back_first_…
    assert await admission_db.scalar(select(LicensingInstallation.id)) is None
    # 核对 count_enabled_users、admission_db 满足 bad_community_policy_fails_closed_and_rolls_back_first_write 的预期契约
    assert await count_enabled_users(admission_db) == 4
    # HTTP 明确报资源故障，管理动作不会被成功状态掩盖。
    async with AsyncClient(
        transport=ASGITransport(app=api_for(admission_db, "admin")), base_url="http://test"
    ) as client:
        # 保留 response 的实际执行结果，供 bad_community_policy_fails_closed_and_rolls_back_first_write 核对行为
        response = await client.get("/api/v1/licensing/capabilities", headers={"Accept-Language": "en"})
        # 核对 response.status_code 满足 bad_community_policy_fails_closed_and_rolls_back_first_write 的预期契约
        assert response.status_code == 503
        # 核对 response.json 满足 bad_community_policy_fails_closed_and_rolls_back_first_write 的预期契约
        assert response.json()["data"]["reason_code"] == "LICENSE_COMMUNITY_POLICY_INVALID"


# 后续六项商业动作按独立组件签发，任何单项权益都不得隐式扩展到其他项。
COMPONENT_ACTIONS = {
    "audit.compliance": "audit.compliance",
    "integrations.sso": "integrations.sso",
    "integrations.oa_offboarding": "integrations.oa_offboarding",
    "workflow.approval_templates": "workflow.approval_templates",
    "branding.customization": "branding.customization",
    "security.content_safety": "security.content_safety",
}


@pytest.mark.parametrize("component", COMPONENT_ACTIONS)
async def test_remaining_component_entitlements_are_independent(
    admission_db: AsyncSession, issuer: Issuer, component: str
) -> None:
    """真实签名的单组件文件只打开该动作，不把同版其他组件一并授予。"""
    # 等待 install 完成 test_remaining_component_entitlements_are_independent 此阶段的边界操作
    await install(admission_db, issuer, components=[component])
    # 为 remaining_component_entitlements_are_independent 准备 capabilities 场景数据
    capabilities = await gate.get_licensing_capabilities(admission_db)
    # 核对 capabilities.actions[索引].allowed、capabilities.actions、component 满足 remaining_component_entitlements_are_indepe…
    assert capabilities.actions[component].allowed
    # 逐轮处理 COMPONENT_ACTIONS，使 test_remaining_component_entitlements_are_independent 按声明的范围推进
    for other in COMPONENT_ACTIONS:
        # 依据 other、component 区分处理路径，保证 test_remaining_component_entitlements_are_independent 只执行适用分支
        if other != component:
            # 核对 capabilities.actions[索引].allowed、capabilities.actions、other 满足 remaining_component_entitlements_are_in…
            assert not capabilities.actions[other].allowed
    # 等待 gate.require_components 完成 test_remaining_component_entitlements_are_independent 此阶段的边界操作
    await gate.require_components(admission_db, (component,))
    # 为 remaining_component_entitlements_are_independent 准备 other 场景数据
    other = next(key for key in COMPONENT_ACTIONS if key != component)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 remaining_component_entitlements_are_independent 通过
    with pytest.raises(LicensingError, match="LICENSE_COMPONENT_NOT_AUTHORIZED"):
        # 等待 gate.require_components 完成 test_remaining_component_entitlements_are_independent 此阶段的边界操作
        await gate.require_components(admission_db, (other,))


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/v1/audit/compliance/summary", None),
        # 匿名发现改为 200 空列表；真正开始 OAuth 仍必须拒绝且不能创建 state。
        ("GET", "/auth/sso/1/login/start", None),
        (
            "POST",
            "/api/v1/approval/templates",
            {
                "name": "Custom quota approval",
                "code": "custom-quota",
                "biz_type": "quota",
                "steps": [{"step_order": 1, "approver_type": "role", "approver_value": "admin"}],
            },
        ),
        ("POST", "/api/v1/management/oa-configs", {}),
        ("POST", "/api/v1/management/sso-configs", {}),
        (
            "PUT",
            "/api/v1/content-safety/workspace",
            {"enterprise_id": 10, "expected_draft_revision": 0, "workspace": {}, "comment": "test"},
        ),
    ],
)
async def test_component_http_entrypoints_reject_community_writes(
    admission_db: AsyncSession, method: str, path: str, body: dict | None
) -> None:
    """HTTP/API 入口在读取敏感配置、聚合或写数据前执行组件准入。"""
    # 企业内容审核先通过真实企业写权限，再验证许可拒绝；平台接口保留 admin。
    role = "enterprise_owner" if path.startswith("/api/v1/content-safety/") else "admin"
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api_for(a… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api_for(admission_db, role)), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 component_http_entrypoints_reject_community_writes 核对行为
        response = await client.request(method, path, json=body)
    # 核对 response.status_code 满足 component_http_entrypoints_reject_community_writes 的预期契约
    assert response.status_code == 403
    # 核对 response.json 满足 component_http_entrypoints_reject_community_writes 的预期契约
    assert response.json()["data"]["reason_code"] == "LICENSE_COMPONENT_NOT_AUTHORIZED"


async def test_brand_draft_write_rejects_before_persisting(admission_db: AsyncSession) -> None:
    """品牌 helper 与 HTTP 共享准入，拒绝先于品牌服务和审计写入。"""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 brand_draft_write_rejects_before_persisting 通过
    with pytest.raises(LicensingError, match="LICENSE_COMPONENT_NOT_AUTHORIZED"):
        # 等待 branding_api._save 完成 test_brand_draft_write_rejects_before_persisting 此阶段的边界操作
        await branding_api._save(
            None,
            {"display_name": "New brand"},
            "brand-request",
            admission_db,
            User(id=1, role="admin", is_active=True),
            object(),
        )


def test_unlicensed_sso_oa_recovery_only_accepts_an_inert_disable() -> None:
    """组件撤权可重复停用，但不能夹带新的 SSO/OA 配置变更。"""
    # 核对 management_api._is_component_deactivation_only 满足 unlicensed_sso_oa_recovery_only_accepts_an_inert_disable 的预期…
    assert management_api._is_component_deactivation_only("sso-configs", {"enabled": False}, {"enabled": True})
    # 核对 management_api._is_component_deactivation_only 满足 unlicensed_sso_oa_recovery_only_accepts_an_inert_disable 的预期…
    assert management_api._is_component_deactivation_only("sso-configs", {"enabled": False}, {"enabled": False})
    # 核对 management_api._is_component_deactivation_only 满足 unlicensed_sso_oa_recovery_only_accepts_an_inert_disable 的预期…
    assert management_api._is_component_deactivation_only("oa-configs", {"is_active": False}, {"is_active": True})
    # 核对 management_api._is_component_deactivation_only 满足 unlicensed_sso_oa_recovery_only_accepts_an_inert_disable 的预期…
    assert not management_api._is_component_deactivation_only(
        "oa-configs", {"is_active": False, "name": "Changed"}, {"is_active": True, "name": "HR"}
    )
    # 核对 management_api._is_component_deactivation_only 满足 unlicensed_sso_oa_recovery_only_accepts_an_inert_disable 的预期…
    assert not management_api._is_component_deactivation_only("oa-configs", {"is_active": False}, {})


@pytest.mark.parametrize(
    ("resource_name", "model", "active_field", "fields"),
    [
        (
            "sso-configs",
            SSOConfig,
            "enabled",
            {
                "provider_type": "oidc",
                "code": "company-sso",
                "name": "Company SSO",
                "client_id": "test-client",
                "scopes": "openid profile",
                "redirect_uri": "https://example.test/callback",
                "priority": 0,
            },
        ),
        ("oa-configs", OAConfig, "is_active", {"name": "Company OA", "allowed_ips": ["127.0.0.1"]}),
    ],
)
async def test_unlicensed_integrations_can_only_be_deactivated_over_http(
    admission_db: AsyncSession,
    resource_name: str,
    model: type[SSOConfig] | type[OAConfig],
    active_field: str,
    fields: dict,
) -> None:
    """The real management API keeps disable available and rejects bundled config edits."""
    # 为 unlicensed_integrations_can_only_be_deactivated_over_http 准备 config 场景数据
    config = model(id=1, enterprise_id=10, **fields, **{active_field: True})
    # 通过 admission_db.add 维护 test_unlicensed_integrations_can_only_be_deactivated_over_http 的阶段集合，使后续成员处理基于最新状态
    admission_db.add(config)
    # 提交事务，使本次数据库变更生效
    await admission_db.commit()

    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api_for(a… 内，退出时交还上下文管理器收尾
    async with AsyncClient(
        transport=ASGITransport(app=api_for(admission_db, "admin")), base_url="http://test"
    ) as client:
        # 为 unlicensed_integrations_can_only_be_deactivated_over_http 准备 changed 场景数据
        changed = await client.put(
            f"/api/v1/management/{resource_name}/1", json={active_field: False, "name": "Changed config"}
        )
        # 核对 changed.status_code 满足 unlicensed_integrations_can_only_be_deactivated_over_http 的预期契约
        assert changed.status_code == 403
        # 核对 changed.json 满足 unlicensed_integrations_can_only_be_deactivated_over_http 的预期契约
        assert changed.json()["data"]["reason_code"] == "LICENSE_COMPONENT_NOT_AUTHORIZED"
        # 为 unlicensed_integrations_can_only_be_deactivated_over_http 准备 disabled 场景数据
        disabled = await client.put(f"/api/v1/management/{resource_name}/1", json={active_field: False})
        # 核对 disabled.status_code 满足 unlicensed_integrations_can_only_be_deactivated_over_http 的预期契约
        assert disabled.status_code == 200

    # 从数据库重新读取实体状态
    await admission_db.refresh(config)
    # 核对 getattr、config、active_field 满足 unlicensed_integrations_can_only_be_deactivated_over_http 的预期契约
    assert getattr(config, active_field) is False
    # 核对 config.name、fields 满足 unlicensed_integrations_can_only_be_deactivated_over_http 的预期契约
    assert config.name == fields["name"]


async def test_existing_oa_offboard_webhook_still_revokes_identity_after_license_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """现有 OA 回调继续完成离职停用和 Key 回收，不因组件缩减留下有效身份。"""
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 准备 payload 场景数据
    payload = {"event_id": "employee-left-1", "employee_no": "E-1", "email": "staff1@example.invalid"}
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 准备 raw 场景数据
    raw = json.dumps(payload, separators=(",", ":")).encode()
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 准备 secret 场景数据
    secret = "isolated-test-webhook-secret"
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 准备 signature 场景数据
    signature = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 准备 config 场景数据
    config = SimpleNamespace(enterprise_id=10, credential_id=30, allowed_ips=["127.0.0.1"])
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 准备 log 场景数据
    log = SimpleNamespace(status="completed", to_dict=lambda: {"status": "completed", "event_id": payload["event_id"]})
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 准备 database 场景数据
    database = SimpleNamespace(
        scalar=AsyncMock(return_value=config),
        commit=AsyncMock(),
        rollback=AsyncMock(),
        refresh=AsyncMock(),
    )
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 准备 process 场景数据
    process = AsyncMock(return_value=log)
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrations_api, "process_offboard", process)
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrations_api, "read_configuration_secret", AsyncMock(return_value=secret))
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrations_api, "get_client_ip", lambda _request: "127.0.0.1")
    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrations_api, "check_ip_in_list", lambda *_args: {"passed": True})

    # 定义异步函数 receive，封装此处处理步骤
    async def receive():
        # 将 raw 交还调用方，作为 receive 的处理结果
        return {"type": "http.request", "body": raw, "more_body": False}

    # 为 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 准备 request 场景数据
    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/integrations/oa/1/offboard",
            "raw_path": b"/api/v1/integrations/oa/1/offboard",
            "query_string": b"",
            "headers": [(b"content-type", b"application/json"), (b"x-oa-signature", signature.encode())],
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        },
        receive,
    )
    # 保留 response 的实际执行结果，供 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 核对行为
    response = await integrations_api.oa_offboard(1, request, database)
    # 核对 response.status_code 满足 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 的预期契约
    assert response.status_code == 200
    # 核对 payload、json.loads、response.body 满足 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 的…
    assert json.loads(response.body)["data"]["event_id"] == payload["event_id"]
    # 核对 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 的调用或失败契约，防止仅返回成功而漏验副作用
    process.assert_awaited_once()
    # 核对 existing_oa_offboard_webhook_still_revokes_identity_after_license_change 的调用或失败契约，防止仅返回成功而漏验副作用
    database.commit.assert_awaited_once()


async def test_basic_approval_requests_remain_available_without_custom_template_license(
    admission_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """必要审批申请沿用社区功能；商业组件只控制模板与工作流配置。"""
    # 为 basic_approval_requests_remain_available_without_custom_template_license 准备 item 场景数据
    item = SimpleNamespace(
        biz_type="quota_change", biz_detail={}, enterprise_id=10, to_dict=lambda: {"status": "pending"}
    )
    # 为 basic_approval_requests_remain_available_without_custom_template_license 准备 service 场景数据
    service = AsyncMock(return_value=item)
    # 为 basic_approval_requests_remain_available_without_custom_template_license 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(approvals_api.ApprovalService, "create_request", service)
    # 保留 response 的实际执行结果，供 basic_approval_requests_remain_available_without_custom_template_license 核对行为
    response = await approvals_api.create_request(
        object(), current_user=User(id=1, role="admin", is_active=True), db=admission_db
    )
    # 核对 response.status_code 满足 basic_approval_requests_remain_available_without_custom_template_license 的预期契约
    assert response.status_code == 200
    # 核对 basic_approval_requests_remain_available_without_custom_template_license 的调用或失败契约，防止仅返回成功而漏验副作用
    service.assert_awaited_once()


async def test_capabilities_with_real_auth_and_restrictive_custom_role(
    admission_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real authenticated HTTP path works without granting the new function or admin powers."""

    # 复用真实实现 app.core，避免在本模块复制其规则
    from app.core import deps

    # 复用真实实现 app.domains.platform.models.role，避免在本模块复制其规则
    from app.domains.platform.models.role import Role

    # 复用真实实现 app.domains.platform.services.auth_service，避免在本模块复制其规则
    from app.domains.platform.services.auth_service import AuthService

    # Expand the fixture's FK stub so real ORM authentication loads the custom role.
    async with admission_db.bind.begin() as connection:
        # 等待 connection.exec_driver_sql 完成 test_capabilities_with_real_auth_and_restrictive_custom_role 此阶段的边界操作
        await connection.exec_driver_sql("DROP TABLE roles")
        # 等待 connection.run_sync 完成 test_capabilities_with_real_auth_and_restrictive_custom_role 此阶段的边界操作
        await connection.run_sync(Role.__table__.create)
    # 通过 admission_db.add 维护 test_capabilities_with_real_auth_and_restrictive_custom_role 的阶段集合，使后续成员处理基于最新状态
    admission_db.add(
        Role(
            id=7,
            code="restricted",
            name="Restricted",
            is_active=True,
            permissions=["menu.user_management", "function.list_users"],
        )
    )
    # 等待 admission_db.execute 完成 test_capabilities_with_real_auth_and_restrictive_custom_role 此阶段的边界操作
    await admission_db.execute(update(User).where(User.id == 1).values(role="employee", custom_role_id=7))
    # 提交事务，使本次数据库变更生效
    await admission_db.commit()
    # 为 capabilities_with_real_auth_and_restrictive_custom_role 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deps, "verify_token", lambda token: {"user_id": 1, "auth_version": 0, "jti": "test"})
    # 为 capabilities_with_real_auth_and_restrictive_custom_role 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deps, "is_token_blacklisted", AsyncMock(return_value=False))
    # 为 capabilities_with_real_auth_and_restrictive_custom_role 准备 access_check 场景数据
    access_check = AsyncMock(return_value=None)
    # 为 capabilities_with_real_auth_and_restrictive_custom_role 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(AuthService, "get_management_ip_access_error", access_check)
    # 为 capabilities_with_real_auth_and_restrictive_custom_role 准备 api 场景数据
    api = api_for(admission_db, "employee")
    # 删除 api.dependency_overrides[get_current_user]
    del api.dependency_overrides[get_current_user]
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        # 核对 Await.status_code、client.get 满足 capabilities_with_real_auth_and_restrictive_custom_role 的预期契约
        assert (await client.get("/api/v1/licensing/capabilities")).status_code == 401
        # 为 capabilities_with_real_auth_and_restrictive_custom_role 准备 headers 场景数据
        headers = {"Authorization": "Bearer test"}
        # 逐轮处理 此处限定的输入，使 test_capabilities_with_real_auth_and_restrictive_custom_role 按声明的范围推进
        for endpoint in ("capabilities", "components"):
            # 保留 response 的实际执行结果，供 capabilities_with_real_auth_and_restrictive_custom_role 核对行为
            response = await client.get(f"/api/v1/licensing/{endpoint}", headers=headers)
            # 核对 response.status_code 满足 capabilities_with_real_auth_and_restrictive_custom_role 的预期契约
            assert response.status_code == 200
            # 核对 json.dumps、response.json 满足 capabilities_with_real_auth_and_restrictive_custom_role 的预期契约
            assert "user_count" not in json.dumps(response.json())
        # 核对 access_check.await_count 满足 capabilities_with_real_auth_and_restrictive_custom_role 的预期契约
        assert access_check.await_count == 2
        # 核对 Await.status_code、client.get、headers 满足 capabilities_with_real_auth_and_restrictive_custom_role 的预期契约
        assert (await client.get("/api/v1/licensing/status", headers=headers)).status_code == 403
        # 为 capabilities_with_real_auth_and_restrictive_custom_role 准备 denied 场景数据
        denied = await client.post(
            "/api/v1/users", headers=headers, json={"username": "denied", "password": "test-password"}
        )
        # 核对 denied.status_code 满足 capabilities_with_real_auth_and_restrictive_custom_role 的预期契约
        assert denied.status_code == 403
        # Common reads still enforce network policy and disabled-account checks.
        access_check.return_value = "AUTH_PERMISSION_DENIED"
        # 核对 Await.status_code、client.get、headers 满足 capabilities_with_real_auth_and_restrictive_custom_role 的预期契约
        assert (await client.get("/api/v1/licensing/capabilities", headers=headers)).status_code == 403
        # 为 capabilities_with_real_auth_and_restrictive_custom_role 准备 access_check.return_value 场景数据
        access_check.return_value = None
        # 等待 admission_db.execute 完成 test_capabilities_with_real_auth_and_restrictive_custom_role 此阶段的边界操作
        await admission_db.execute(update(User).where(User.id == 1).values(is_active=False))
        # 提交事务，使本次数据库变更生效
        await admission_db.commit()
        # 核对 Await.status_code、client.get、headers 满足 capabilities_with_real_auth_and_restrictive_custom_role 的预期契约
        assert (await client.get("/api/v1/licensing/capabilities", headers=headers)).status_code == 401
