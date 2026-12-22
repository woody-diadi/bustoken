"""用真实 Ed25519、SQLite 事务和 HTTP 验证 P1 的授权闭环。"""

# 测试私钥在每个用例中临时生成，永不使用本机正式签发私钥。
from collections.abc import AsyncIterator

# 装配 dataclass 依赖，使 test_licensing_p1 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 test_licensing_p1 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 test_licensing_p1 使用标准接口完成其职责
import json
from pathlib import Path

# 装配 Any 依赖，使 test_licensing_p1 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_licensing_p1 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 uuid4 依赖，使 test_licensing_p1 使用标准接口完成其职责
from uuid import uuid4

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_licensing_p1 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Column, Integer, Table, func, insert, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 只替换测试信任根与会话，生产验签、权限、导入和审计逻辑全部实际执行。
from app.domains.platform import licensing_crypto as crypto

# 复用真实实现 app.domains.platform.licensing_catalog，避免在本模块复制其规则
from app.domains.platform.licensing_catalog import CATALOG_REVISION, COMPONENT_CATALOG

# 复用真实实现 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicenseVerifier, LicensingError, TrustedLicenseKey

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.models.licensing，避免在本模块复制其规则
from app.domains.platform.models.licensing import LicensingInstallation

# 复用真实实现 app.domains.platform.schemas.licensing，避免在本模块复制其规则
from app.domains.platform.schemas.licensing import LicensingImportInput

# 复用真实实现 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用真实实现 app.domains.platform.services.licensing_service，避免在本模块复制其规则
from app.domains.platform.services.licensing_service import (
    get_licensing_status,
    import_license,
    initialize_installation,
    preview_license,
)

# 复用真实实现 test.unit.test_licensing_p0，避免在本模块复制其规则
from test.unit.test_licensing_p0 import make_api, people_db, seed_people  # noqa: F401 - shared fixture


@dataclass(frozen=True)
class Issuer:
    """临时签发者和匹配的测试公钥验证器。"""

    # 商业默认文件只含报表分发；不会自动包含 SLA 或全部商业组件。
    private_key: Ed25519PrivateKey
    # 固定 verifier 的字段类型边界，供构造与后续校验保持一致
    verifier: LicenseVerifier
    # 固定 deployment_id 的字段类型边界，供构造与后续校验保持一致
    deployment_id: str
    # 固定 now 的字段类型边界，供构造与后续校验保持一致
    now: int

    def document(self, overrides: dict[str, Any] | None = None, *, key_id: str = "test-issuer") -> str:
        """直接签原始对象，以覆盖合法签名但业务字段不合法的情况。"""
        # 无生产密钥；故意不经生产签发器归一化，避免掩盖验证器缺陷。
        payload: dict[str, Any] = {
            "issuer": "bustoken",
            "audience": "bustoken-self-hosted",
            "kind": "commercial_license",
            "edition": "commercial",
            "catalog_revision": CATALOG_REVISION,
            "license_id": "a" * 32,
            "revision": 1,
            "deployment_id": self.deployment_id,
            "count_scope": "deployment",
            "user_count_policy": "enabled_undeleted_accounts",
            "max_users": 20,
            "components": ["reports.delivery_automation"],
            "issued_at": self.now - 10,
            "not_before": self.now - 10,
            "expires_at": self.now + 3600,
        }
        # 通过 payload.update 维护 document 的阶段集合，使后续成员处理基于最新状态
        payload.update(overrides or {})
        # 为 document 准备 encoded 场景数据
        encoded = crypto.canonical_json(payload)
        # 测试以协议约定独立组装签名消息，涵盖 key_id 受保护的要求。
        message = b"bustoken-license-v1\x00Ed25519\x00" + key_id.encode() + b"\x00" + encoded
        # 将 json.dumps、key_id、crypto.encode_base64url、encoded、sel… 交还调用方，作为 document 的处理结果
        return json.dumps(
            {
                "format": "bustoken-license-v1",
                "algorithm": "Ed25519",
                "key_id": key_id,
                "payload": crypto.encode_base64url(encoded),
                "signature": crypto.encode_base64url(self.private_key.sign(message)),
            }
        )


@pytest.fixture
def issuer(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Issuer:
    """构造临时社区策略，测试时固定信任范围但仍执行真实签名验证。"""
    # 社区默认策略与商业文件共享测试签发者；生产资源未被修改。
    private_key = Ed25519PrivateKey.generate()
    # 为 issuer 准备 keys 场景数据
    keys = {
        "test-issuer": TrustedLicenseKey(
            private_key.public_key(), frozenset({"community_policy", "commercial_license"})
        ),
        "alternate": TrustedLicenseKey(private_key.public_key(), frozenset({"community_policy", "commercial_license"})),
        "community-only": TrustedLicenseKey(private_key.public_key(), frozenset({"community_policy"})),
    }
    # 为 issuer 准备 instance 场景数据
    instance = Issuer(private_key, LicenseVerifier(keys), uuid4().hex, int(datetime.now(UTC).timestamp()))
    # 为 issuer 准备 policy 场景数据
    policy = instance.document(
        {
            "kind": "community_policy",
            "edition": "community",
            "deployment_id": None,
            "max_users": 5,
            "components": sorted(item.key for item in COMPONENT_CATALOG if item.edition == "community"),
            "expires_at": None,
        }
    )
    # 通过 BinOp.write_text 交付 issuer 的输出，使调用方或后续步骤取得结果
    (tmp_path / "community-policy.json").write_text(policy, encoding="utf-8")
    # 为 issuer 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(crypto, "RESOURCE_DIRECTORY", tmp_path)
    # 将 instance 交还调用方，作为 issuer 的处理结果
    return instance


@pytest.fixture
async def licensing_db(people_db: AsyncSession) -> AsyncIterator[AsyncSession]:  # noqa: F811 - pytest resolves shared fixture
    """扩展人数内存库，运行真实授权行和事务审计 outbox。"""
    # 拷贝生产审计表；SQLite 自增需要 INTEGER，原始 MySQL 元数据保持不变。
    metadata = people_db.info["people_test_metadata"]
    # 调用 Table 完成 licensing_db 此阶段的边界操作
    Table("enterprises", metadata, Column("id", Integer, primary_key=True))
    # 为 licensing_db 准备 audit 场景数据
    audit = AuditOutboxEvent.__table__.to_metadata(metadata)
    # 为 licensing_db 准备 audit.c.id.type 场景数据
    audit.c.id.type = Integer()
    # 核对 people_db.bind 满足 licensing_db 的预期契约
    assert people_db.bind is not None
    # 将数据库操作限定在 people_db.bind.begin() 的生命周期内，由上下文完成退出处理
    async with people_db.bind.begin() as connection:
        # 等待 connection.run_sync 完成 licensing_db 此阶段的边界操作
        await connection.run_sync(metadata.create_all)
    # 等待 seed_people 完成 licensing_db 此阶段的边界操作
    await seed_people(people_db, 6)
    # 向调用方逐项交付 people_db
    yield people_db


def _tamper(document: str, field: str, value: Any) -> str:
    """改变被签名载荷但保留原签名，模拟直接改人数或组件。"""
    # 测试修改真实文件字节，而不是直接模拟验证器抛错。
    envelope = json.loads(document)
    # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
    payload = json.loads(crypto.decode_base64url(envelope["payload"]))
    # 为 _tamper 准备 payload[field] 场景数据
    payload[field] = value
    # 为 _tamper 准备 envelope['payload'] 场景数据
    envelope["payload"] = crypto.encode_base64url(crypto.canonical_json(payload))
    # 将 json.dumps、envelope 交还调用方，作为 _tamper 的处理结果
    return json.dumps(envelope)


@pytest.mark.parametrize(
    "field,value", [("max_users", 500), ("components", ["branding.customization"]), ("expires_at", None)]
)
def test_changing_authorization_values_breaks_signature(issuer: Issuer, field: str, value: Any) -> None:
    """人数、组件和永久授权均不能通过编辑文件获得。"""
    # 原始签名有效，修改三个不同权益维度都必须失败。
    document = issuer.document()
    # 核对 issuer.verifier.verify、document、issuer.deployment_id 满足 changing_authorization_values_breaks_signature 的预期契约
    assert issuer.verifier.verify(document, kind="commercial_license", deployment_id=issuer.deployment_id)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 changing_authorization_values_breaks_signature 通过
    with pytest.raises(LicensingError, match="LICENSE_SIGNATURE_INVALID"):
        # 调用 issuer.verifier.verify 完成 test_changing_authorization_values_breaks_signature 此阶段的边界操作
        issuer.verifier.verify(
            _tamper(document, field, value), kind="commercial_license", deployment_id=issuer.deployment_id
        )


@pytest.mark.parametrize(
    "overrides,code",
    [
        ({"issuer": "someone-else"}, "LICENSE_DOCUMENT_INVALID"),
        ({"audience": "another-product"}, "LICENSE_DOCUMENT_INVALID"),
        ({"max_users": True}, "LICENSE_DOCUMENT_INVALID"),
        ({"max_users": "500"}, "LICENSE_DOCUMENT_INVALID"),
        ({"max_users": 0}, "LICENSE_DOCUMENT_INVALID"),
        ({"revision": 1.0}, "LICENSE_DOCUMENT_INVALID"),
        ({"components": ["*"]}, "LICENSE_DOCUMENT_INVALID"),
        ({"components": ["unknown.feature"]}, "LICENSE_COMPONENT_INVALID"),
        ({"components": ["costing.core"]}, "LICENSE_COMPONENT_INVALID"),
        ({"components": ["integrations.sso", "integrations.sso"]}, "LICENSE_DOCUMENT_INVALID"),
        ({"catalog_revision": "old-catalog"}, "LICENSE_CATALOG_MISMATCH"),
        ({"tenant_scope": [1]}, "LICENSE_DOCUMENT_INVALID"),
        ({"deployment_id": None}, "LICENSE_DOCUMENT_INVALID"),
        ({"edition": "community"}, "LICENSE_DOCUMENT_INVALID"),
        ({"count_scope": "tenant"}, "LICENSE_DOCUMENT_INVALID"),
    ],
)
def test_valid_signature_does_not_accept_invalid_claims(issuer: Issuer, overrides: dict[str, Any], code: str) -> None:
    """即使签名正确，也必须验证产品、人数类型、组件集合和部署范围。"""
    # 测试签发者可以签任意对象，不能据此绕过运行时语义校验。
    with pytest.raises(LicensingError, match=code):
        # 调用 issuer.verifier.verify 完成 test_valid_signature_does_not_accept_invalid_claims 此阶段的边界操作
        issuer.verifier.verify(
            issuer.document(overrides), kind="commercial_license", deployment_id=issuer.deployment_id
        )


@pytest.mark.parametrize(
    "field,value", [("algorithm", "none"), ("jku", "https://example.invalid/key"), ("format", "v0")]
)
def test_envelope_rejects_algorithm_and_external_trust_injection(issuer: Issuer, field: str, value: str) -> None:
    """固定信封不接受算法降级或授权文件指定的公钥来源。"""
    # 载荷签名未动，额外或不支持的头字段仍应被拒绝。
    envelope = json.loads(issuer.document())
    # 为 envelope_rejects_algorithm_and_external_trust_injection 准备 envelope[field] 场景数据
    envelope[field] = value
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 envelope_rejects_algorithm_and_external_trust_injection 通过
    with pytest.raises(LicensingError, match="LICENSE_DOCUMENT_INVALID"):
        # 调用 issuer.verifier.decode 完成 test_envelope_rejects_algorithm_and_external_trust_injection 此阶段的边界操作
        issuer.verifier.decode(json.dumps(envelope))


def test_key_id_is_signed_and_key_purpose_is_checked(issuer: Issuer) -> None:
    """相同公钥不能通过换 key_id 头跨用途复用签名。"""
    # alternate 也信任同一公钥，必须由受保护头阻止直接换 key_id。
    envelope = json.loads(issuer.document())
    # 为 key_id_is_signed_and_key_purpose_is_checked 准备 envelope['key_id'] 场景数据
    envelope["key_id"] = "alternate"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 key_id_is_signed_and_key_purpose_is_checked 通过
    with pytest.raises(LicensingError, match="LICENSE_SIGNATURE_INVALID"):
        # 调用 issuer.verifier.decode 完成 test_key_id_is_signed_and_key_purpose_is_checked 此阶段的边界操作
        issuer.verifier.decode(json.dumps(envelope))
    # 为 key_id_is_signed_and_key_purpose_is_checked 准备 envelope['key_id'] 场景数据
    envelope["key_id"] = "unknown"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 key_id_is_signed_and_key_purpose_is_checked 通过
    with pytest.raises(LicensingError, match="LICENSE_KEY_UNKNOWN"):
        # 调用 issuer.verifier.decode 完成 test_key_id_is_signed_and_key_purpose_is_checked 此阶段的边界操作
        issuer.verifier.decode(json.dumps(envelope))
    # 用正确签名重新签仍不能突破社区用途限制。
    with pytest.raises(LicensingError, match="LICENSE_KEY_PURPOSE_INVALID"):
        # 调用 issuer.verifier.decode 完成 test_key_id_is_signed_and_key_purpose_is_checked 此阶段的边界操作
        issuer.verifier.decode(issuer.document(key_id="community-only"))


@pytest.mark.parametrize(
    "document",
    ['{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}', "[]", '{"x":', "x" * 64001],
    ids=["duplicate-key", "nan", "infinity", "array", "malformed", "oversized"],
)
def test_document_parser_is_bounded_and_rejects_ambiguous_json(document: str) -> None:
    """解析拒绝重复键、非有限值、非对象及过大文件。"""
    # 输入解析错误必须变成统一错误码，不泄露原始文档。
    with pytest.raises(LicensingError, match="LICENSE_DOCUMENT_INVALID"):
        # 调用 crypto.load_json_object 完成 test_document_parser_is_bounded_and_rejects_ambiguous_json 此阶段的边界操作
        crypto.load_json_object(document)


def test_cached_signature_still_checks_scope_and_expiry(issuer: Issuer) -> None:
    """缓存命中不能跨部署使用，也不能在到期后继续返回有效授权。"""
    # 同一文档先验签成功，再跨越边界检查；验证签名缓存与有效性分离。
    document = issuer.document({"expires_at": issuer.now + 1})
    # 为 cached_signature_still_checks_scope_and_expiry 准备 at 场景数据
    at = datetime.fromtimestamp(issuer.now, UTC)
    # 为 cached_signature_still_checks_scope_and_expiry 准备 verified 场景数据
    verified = issuer.verifier.verify(document, kind="commercial_license", deployment_id=issuer.deployment_id, at=at)
    # 核对 verified.payload.max_users 满足 cached_signature_still_checks_scope_and_expiry 的预期契约
    assert verified.payload.max_users == 20
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cached_signature_still_checks_scope_and_expiry 通过
    with pytest.raises(LicensingError, match="LICENSE_DEPLOYMENT_MISMATCH"):
        # 调用 issuer.verifier.verify 完成 test_cached_signature_still_checks_scope_and_expiry 此阶段的边界操作
        issuer.verifier.verify(document, kind="commercial_license", deployment_id=uuid4().hex, at=at)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cached_signature_still_checks_scope_and_expiry 通过
    with pytest.raises(LicensingError, match="LICENSE_EXPIRED"):
        # 调用 issuer.verifier.verify 完成 test_cached_signature_still_checks_scope_and_expiry 此阶段的边界操作
        issuer.verifier.verify(
            document,
            kind="commercial_license",
            deployment_id=issuer.deployment_id,
            at=datetime.fromtimestamp(issuer.now + 1, UTC),
        )
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cached_signature_still_checks_scope_and_expiry 通过
    with pytest.raises(LicensingError, match="LICENSE_NOT_YET_VALID"):
        # 调用 issuer.verifier.verify 完成 test_cached_signature_still_checks_scope_and_expiry 此阶段的边界操作
        issuer.verifier.verify(
            issuer.document({"not_before": issuer.now + 100}),
            kind="commercial_license",
            deployment_id=issuer.deployment_id,
            at=at,
        )


async def test_signed_community_policy_is_the_only_people_limit_source(
    licensing_db: AsyncSession, issuer: Issuer
) -> None:
    """更换为有效签名的策略能改变观察上限；修改未重签的文件不能改变它。"""
    # 六人超过默认五人，P1 保持观察模式，不接入已有业务门禁。
    status = await get_licensing_status(licensing_db, verifier=issuer.verifier)
    # 核对 status.community_user_limit、status.user_limit_exceeded 满足 signed_community_policy_is_the_only_people_limit_sou…
    assert status.community_user_limit == 5 and status.user_limit_exceeded is True
    # 为 signed_community_policy_is_the_only_people_limit_source 准备 policy_path 场景数据
    policy_path = crypto.RESOURCE_DIRECTORY / "community-policy.json"
    # 保存 document 的本次读取快照，后续校验以同一份输入为准
    document = policy_path.read_text(encoding="utf-8")
    # 通过 policy_path.write_text 交付 test_signed_community_policy_is_the_only_people_limit_source 的输出，使调用方或后续步骤取得结果
    policy_path.write_text(_tamper(document, "max_users", 500), encoding="utf-8")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 signed_community_policy_is_the_only_people_limit_source 通过
    with pytest.raises(LicensingError, match="LICENSE_COMMUNITY_POLICY_INVALID"):
        # 等待 get_licensing_status 完成 test_signed_community_policy_is_the_only_people_limit_source 此阶段的边界操作
        await get_licensing_status(licensing_db, verifier=issuer.verifier)
    # 仅受信签发者重新签名的变化可以被读取，证明不存在运行时人数常量兜底。
    payload = json.loads(crypto.decode_base64url(json.loads(document)["payload"]))
    # 为 signed_community_policy_is_the_only_people_limit_source 准备 payload['max_users'] 场景数据
    payload["max_users"] = 7
    # 通过 policy_path.write_text 交付 test_signed_community_policy_is_the_only_people_limit_source 的输出，使调用方或后续步骤取得结果
    policy_path.write_text(issuer.document(payload), encoding="utf-8")
    # 为 signed_community_policy_is_the_only_people_limit_source 准备 status 场景数据
    status = await get_licensing_status(licensing_db, verifier=issuer.verifier)
    # 核对 status.community_user_limit、status.user_limit_exceeded 满足 signed_community_policy_is_the_only_people_limit_sou…
    assert status.community_user_limit == 7 and status.user_limit_exceeded is False


async def test_initialize_is_explicit_and_idempotent(licensing_db: AsyncSession, issuer: Issuer) -> None:
    """GET 不写部署行；显式初始化重试保持同一个 ID 且只写一次审计。"""
    # 空表也能观察社区规则，不要求启动阶段自动插入或执行 DDL。
    assert (await get_licensing_status(licensing_db, verifier=issuer.verifier)).deployment_id is None
    # 核对 licensing_db.scalar、select(…).select_from、LicensingInstallation、… 满足 initialize_is_explicit_and_idempotent 的预期…
    assert await licensing_db.scalar(select(func.count()).select_from(LicensingInstallation)) == 0
    # 为 initialize_is_explicit_and_idempotent 准备 first 场景数据
    first = await initialize_installation(licensing_db, user_id=1)
    # 为 initialize_is_explicit_and_idempotent 准备 second 场景数据
    second = await initialize_installation(licensing_db, user_id=1)
    # 核对 first、second、len、first.deployment_id 满足 initialize_is_explicit_and_idempotent 的预期契约
    assert first == second and len(first.deployment_id) == 32
    # 核对 licensing_db.scalar、select(…).select_from、AuditOutboxEvent、selec… 满足 initialize_is_explicit_and_idempotent 的预期…
    assert await licensing_db.scalar(select(func.count()).select_from(AuditOutboxEvent)) == 1


async def _document_for_deployment(db: AsyncSession, issuer: Issuer, overrides: dict[str, Any] | None = None) -> str:
    """通过实际初始化得到部署 ID 后签发商业文件。"""
    # 测试不能把请求提供的任意部署 ID 写入数据库。
    installed = await initialize_installation(db, user_id=1)
    # 将 issuer.document、installed.deployment_id、overrides 交还调用方，作为 _document_for_deployment 的处理结果
    return issuer.document({"deployment_id": installed.deployment_id, **(overrides or {})})


async def _import(db: AsyncSession, issuer: Issuer, document: str) -> Any:
    """按真实预览返回的版本和摘要导入文件。"""
    # 所有成功导入都经过生产预览，覆盖管理员审阅后提交的协议。
    preview = await preview_license(db, document, verifier=issuer.verifier)
    # 将 import_license、db、LicensingImportInput、issuer.verifie… 交还调用方，作为 _import 的处理结果
    return await import_license(
        db,
        LicensingImportInput(
            document=document, expected_version=preview.installation_version, preview_hash=preview.preview_hash
        ),
        user_id=1,
        verifier=issuer.verifier,
    )


async def test_import_replaces_full_snapshot_and_survives_new_session(
    licensing_db: AsyncSession, issuer: Issuer
) -> None:
    """A → A+B → A 必须移除旧权益；重启式新会话重新验签恢复状态。"""
    # 预览不写入：初始化之后仍只有社区策略和一个审计事件。
    document = await _document_for_deployment(licensing_db, issuer)
    # 为 import_replaces_full_snapshot_and_survives_new_session 准备 preview 场景数据
    preview = await preview_license(licensing_db, document, verifier=issuer.verifier)
    # 核对 preview.added_components 满足 import_replaces_full_snapshot_and_survives_new_session 的预期契约
    assert preview.added_components == ("reports.delivery_automation",)
    # 核对 Await.effective_edition、get_licensing_status、licensing_db、issuer… 满足 import_replaces_full_snapshot_and_survive…
    assert (await get_licensing_status(licensing_db, verifier=issuer.verifier)).effective_edition == "community"
    # 为 import_replaces_full_snapshot_and_survives_new_session 准备 first 场景数据
    first = await _import(licensing_db, issuer, document)
    # 核对 first.effective_edition、first.authorized_user_limit 满足 import_replaces_full_snapshot_and_survives_new_session …
    assert first.effective_edition == "commercial" and first.authorized_user_limit == 20
    # 核对 first.authorized_components 满足 import_replaces_full_snapshot_and_survives_new_session 的预期契约
    assert "operations.sla" not in first.authorized_components
    # 为 import_replaces_full_snapshot_and_survives_new_session 准备 second 场景数据
    second = await _document_for_deployment(
        licensing_db,
        issuer,
        {"revision": 2, "components": ["reports.delivery_automation", "branding.customization"], "max_users": 40},
    )
    # 为 import_replaces_full_snapshot_and_survives_new_session 准备 expanded 场景数据
    expanded = await _import(licensing_db, issuer, second)
    # 核对 expanded.authorized_components、expanded.authorized_user_limit 满足 import_replaces_full_snapshot_and_survives_ne…
    assert "branding.customization" in expanded.authorized_components and expanded.authorized_user_limit == 40
    # 为 import_replaces_full_snapshot_and_survives_new_session 准备 third 场景数据
    third = await _document_for_deployment(licensing_db, issuer, {"revision": 3})
    # 为 import_replaces_full_snapshot_and_survives_new_session 准备 shrink 场景数据
    shrink = await preview_license(licensing_db, third, verifier=issuer.verifier)
    # 核对 shrink.removed_components 满足 import_replaces_full_snapshot_and_survives_new_session 的预期契约
    assert shrink.removed_components == ("branding.customization",)
    # 为 import_replaces_full_snapshot_and_survives_new_session 准备 final 场景数据
    final = await _import(licensing_db, issuer, third)
    # 核对 final.authorized_components 满足 import_replaces_full_snapshot_and_survives_new_session 的预期契约
    assert "branding.customization" not in final.authorized_components
    # 核对 final.license_revision、final.enforcement_enabled 满足 import_replaces_full_snapshot_and_survives_new_session 的预期…
    assert final.license_revision == 3 and final.enforcement_enabled is True
    # 新会话读取真实持久化文件；没有靠导入进程的全局变量保存权益。
    async with AsyncSession(licensing_db.bind, expire_on_commit=False) as restarted:
        # 为 import_replaces_full_snapshot_and_survives_new_session 准备 recovered 场景数据
        recovered = await get_licensing_status(restarted, verifier=issuer.verifier)
    # 核对 recovered.authorized_components、final.authorized_components 满足 import_replaces_full_snapshot_and_survives_new_…
    assert recovered.authorized_components == final.authorized_components
    # 核对 recovered.installation_version 满足 import_replaces_full_snapshot_and_survives_new_session 的预期契约
    assert recovered.installation_version == 4
    # 核对 licensing_db.scalar、select(…).select_from、AuditOutboxEvent、selec… 满足 import_replaces_full_snapshot_and_survive…
    assert await licensing_db.scalar(select(func.count()).select_from(AuditOutboxEvent)) == 4
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 import_replaces_full_snapshot_and_survives_new_session 通过
    with pytest.raises(LicensingError, match="LICENSE_REVISION_REPLAY"):
        # 等待 preview_license 完成 test_import_replaces_full_snapshot_and_survives_new_session 此阶段的边界操作
        await preview_license(licensing_db, document, verifier=issuer.verifier)


async def test_stale_preview_or_different_document_does_not_replace_license(
    licensing_db: AsyncSession, issuer: Issuer
) -> None:
    """预览摘要必须绑定文件和人数，过期审阅不能写入状态或审计。"""
    # 同版本另一份合法文件也必须重做预览，而不能沿用之前的确认。
    document = await _document_for_deployment(licensing_db, issuer)
    # 为 stale_preview_or_different_document_does_not_replace_license 准备 preview 场景数据
    preview = await preview_license(licensing_db, document, verifier=issuer.verifier)
    # 为 stale_preview_or_different_document_does_not_replace_license 准备 changed 场景数据
    changed = await _document_for_deployment(licensing_db, issuer, {"max_users": 500})
    # 为 stale_preview_or_different_document_does_not_replace_license 准备 body 场景数据
    body = LicensingImportInput(
        document=changed, expected_version=preview.installation_version, preview_hash=preview.preview_hash
    )
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 stale_preview_or_different_document_does_not_replace_license 通过
    with pytest.raises(LicensingError, match="LICENSE_PREVIEW_STALE"):
        # 等待 import_license 完成 test_stale_preview_or_different_document_does_not_replace_license 此阶段的边界操作
        await import_license(licensing_db, body, user_id=1, verifier=issuer.verifier)
    # 真实用户表变化也使管理员之前审阅的超限信息过期。
    users = licensing_db.info["people_test_metadata"].tables["users"]
    # 等待 licensing_db.execute 完成 test_stale_preview_or_different_document_does_not_replace_license 此阶段的边界操作
    await licensing_db.execute(
        insert(users), {"id": 102, "role": "employee", "enterprise_id": 10, "is_active": True, "deleted_at": None}
    )
    # 提交事务，使本次数据库变更生效
    await licensing_db.commit()
    # 为 stale_preview_or_different_document_does_not_replace_license 准备 body 场景数据
    body = body.model_copy(update={"document": document})
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 stale_preview_or_different_document_does_not_replace_license 通过
    with pytest.raises(LicensingError, match="LICENSE_PREVIEW_STALE"):
        # 等待 import_license 完成 test_stale_preview_or_different_document_does_not_replace_license 此阶段的边界操作
        await import_license(licensing_db, body, user_id=1, verifier=issuer.verifier)
    # 为 stale_preview_or_different_document_does_not_replace_license 准备 status 场景数据
    status = await get_licensing_status(licensing_db, verifier=issuer.verifier)
    # 核对 status.effective_edition、status.installation_version 满足 stale_preview_or_different_document_does_not_replace_l…
    assert status.effective_edition == "community" and status.installation_version == 1
    # 核对 licensing_db.scalar、select(…).select_from、AuditOutboxEvent、selec… 满足 stale_preview_or_different_document_does_…
    assert await licensing_db.scalar(select(func.count()).select_from(AuditOutboxEvent)) == 1


async def test_revision_conflict_and_audit_failure_are_atomic(
    licensing_db: AsyncSession, issuer: Issuer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """审计写入失败回滚授权变化；较旧的预览版本不能覆盖成功导入。"""
    # 在 CAS 已更新之后让审计失败，检查数据库没有留下半份授权。
    document = await _document_for_deployment(licensing_db, issuer)
    # 为 revision_conflict_and_audit_failure_are_atomic 准备 preview 场景数据
    preview = await preview_license(licensing_db, document, verifier=issuer.verifier)
    # 为 revision_conflict_and_audit_failure_are_atomic 准备 body 场景数据
    body = LicensingImportInput(
        document=document, expected_version=preview.installation_version, preview_hash=preview.preview_hash
    )
    # 把资源使用限定在 monkeypatch.context() 内，退出时交还上下文管理器收尾
    with monkeypatch.context() as patch:
        # 为 revision_conflict_and_audit_failure_are_atomic 替换此处依赖，使测试输入和外部副作用可控
        patch.setattr(AuditService, "log", AsyncMock(side_effect=RuntimeError("audit unavailable")))
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 revision_conflict_and_audit_failure_are_atomic 通过
        with pytest.raises(RuntimeError, match="audit unavailable"):
            # 等待 import_license 完成 test_revision_conflict_and_audit_failure_are_atomic 此阶段的边界操作
            await import_license(licensing_db, body, user_id=1, verifier=issuer.verifier)
    # 核对 Await.effective_edition、get_licensing_status、licensing_db、issuer… 满足 revision_conflict_and_audit_failure_are_a…
    assert (await get_licensing_status(licensing_db, verifier=issuer.verifier)).effective_edition == "community"
    # 等待 import_license 完成 test_revision_conflict_and_audit_failure_are_atomic 此阶段的边界操作
    await import_license(licensing_db, body, user_id=1, verifier=issuer.verifier)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 revision_conflict_and_audit_failure_are_atomic 通过
    with pytest.raises(LicensingError, match="LICENSE_STATE_CONFLICT"):
        # 等待 import_license 完成 test_revision_conflict_and_audit_failure_are_atomic 此阶段的边界操作
        await import_license(licensing_db, body, user_id=1, verifier=issuer.verifier)
    # 核对 licensing_db.scalar、select(…).select_from、AuditOutboxEvent、selec… 满足 revision_conflict_and_audit_failure_are_a…
    assert await licensing_db.scalar(select(func.count()).select_from(AuditOutboxEvent)) == 2


@pytest.mark.parametrize("corruption", ["document", "digest", "revision"])
async def test_stored_state_is_reverified_not_trusted(
    licensing_db: AsyncSession, issuer: Issuer, corruption: str
) -> None:
    """编辑数据库授权文件、摘要或修订不能得到有效权益。"""
    # 先完成合法导入，再直接改持久化状态模拟篡改或不一致恢复。
    document = await _document_for_deployment(licensing_db, issuer)
    # 等待 _import 完成 test_stored_state_is_reverified_not_trusted 此阶段的边界操作
    await _import(licensing_db, issuer, document)
    # 为 stored_state_is_reverified_not_trusted 准备 changes 场景数据
    changes = (
        {"signed_document": _tamper(document, "max_users", 500)}
        if corruption == "document"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"document_digest": "0" * 64}
        if corruption == "digest"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"accepted_revision": 100}
    )
    # 等待 licensing_db.execute 完成 test_stored_state_is_reverified_not_trusted 此阶段的边界操作
    await licensing_db.execute(update(LicensingInstallation).values(**changes))
    # 提交事务，使本次数据库变更生效
    await licensing_db.commit()
    # 为 stored_state_is_reverified_not_trusted 准备 status 场景数据
    status = await get_licensing_status(licensing_db, verifier=issuer.verifier)
    # 核对 status.license_verification 满足 stored_state_is_reverified_not_trusted 的预期契约
    assert status.license_verification == "invalid"
    # 核对 status.effective_edition、status.authorized_components 满足 stored_state_is_reverified_not_trusted 的预期契约
    assert status.effective_edition is None and status.authorized_components == ()
    # 核对 status.authorized_user_limit 满足 stored_state_is_reverified_not_trusted 的预期契约
    assert status.authorized_user_limit is None
    # 坏文件仍显示修订高水位，签发者能生成可恢复的新修订；它不会授予权益。
    assert status.accepted_revision == (100 if corruption == "revision" else 1)


@pytest.mark.parametrize("role", [None, "enterprise_owner", "finance_admin", "operations_admin", "employee"])
@pytest.mark.parametrize("endpoint", ["installation", "preview", "import"])
async def test_licensing_write_routes_require_platform_admin(
    licensing_db: AsyncSession, issuer: Issuer, role: str | None, endpoint: str
) -> None:
    """匿名和企业角色都不能初始化、预览或导入全局授权。"""
    # 原始 require_admin 不覆盖；测试信任根不影响角色验证。
    api = make_api(licensing_db, role)
    # 为 test_licensing_write_routes_require_platform_admin 绑定 api.dependency_overrides[crypto.get_license_verifier] 回调，…
    api.dependency_overrides[crypto.get_license_verifier] = lambda: issuer.verifier
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        # 保留 response 的实际执行结果，供 licensing_write_routes_require_platform_admin 核对行为
        response = await client.post(
            "/api/v1/licensing/" + endpoint,
            json={"document": issuer.document(), "expected_version": 1, "preview_hash": "0" * 64}
            if endpoint == "import"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else {"document": issuer.document()}
            if endpoint == "preview"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else {},
        )
    # 核对 response.status_code、role 满足 licensing_write_routes_require_platform_admin 的预期契约
    assert response.status_code == (401 if role is None else 403)
    # 核对 licensing_db.scalar、select(…).select_from、LicensingInstallation、… 满足 licensing_write_routes_require_platform_a…
    assert await licensing_db.scalar(select(func.count()).select_from(LicensingInstallation)) == 0


async def test_admin_http_import_flow_and_english_errors(licensing_db: AsyncSession, issuer: Issuer) -> None:
    """管理员 HTTP 完整调用链包含真实验签、预览、导入和国际化错误。"""
    # 独立 FastAPI 装配生产路由；不依赖测试绕过授权服务。
    api = make_api(licensing_db, "admin")
    # 为 test_admin_http_import_flow_and_english_errors 绑定 api.dependency_overrides[crypto.get_license_verifier] 回调，使后续调…
    api.dependency_overrides[crypto.get_license_verifier] = lambda: issuer.verifier
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        # 为 admin_http_import_flow_and_english_errors 准备 initialized 场景数据
        initialized = (await client.post("/api/v1/licensing/installation")).json()["data"]
        # 为 admin_http_import_flow_and_english_errors 准备 document 场景数据
        document = issuer.document({"deployment_id": initialized["deployment_id"]})
        # 保留 response 的实际执行结果，供 admin_http_import_flow_and_english_errors 核对行为
        response = await client.post("/api/v1/licensing/preview", json={"document": document})
        # 核对 response.status_code 满足 admin_http_import_flow_and_english_errors 的预期契约
        assert response.status_code == 200
        # 为 admin_http_import_flow_and_english_errors 准备 preview 场景数据
        preview = response.json()["data"]
        # 保留 response 的实际执行结果，供 admin_http_import_flow_and_english_errors 核对行为
        response = await client.post(
            "/api/v1/licensing/import",
            json={
                "document": document,
                "expected_version": preview["installation_version"],
                "preview_hash": preview["preview_hash"],
            },
        )
        # 核对 response.status_code 满足 admin_http_import_flow_and_english_errors 的预期契约
        assert response.status_code == 200
        # 核对 response.json 满足 admin_http_import_flow_and_english_errors 的预期契约
        assert response.json()["data"]["authorized_user_limit"] == 20
        # 核对 response.json 满足 admin_http_import_flow_and_english_errors 的预期契约
        assert response.json()["data"]["enforcement_enabled"] is True
        # 为 admin_http_import_flow_and_english_errors 准备 damaged 场景数据
        damaged = _tamper(document, "max_users", 500)
        # 保留 response 的实际执行结果，供 admin_http_import_flow_and_english_errors 核对行为
        response = await client.post(
            "/api/v1/licensing/preview", json={"document": damaged}, headers={"Accept-Language": "en"}
        )
        # 核对 response.status_code 满足 admin_http_import_flow_and_english_errors 的预期契约
        assert response.status_code == 400
        # 核对 response.json 满足 admin_http_import_flow_and_english_errors 的预期契约
        assert response.json()["data"]["reason_code"] == "LICENSE_SIGNATURE_INVALID"
        # 核对 response.json(…)[索引].startswith、response.json 满足 admin_http_import_flow_and_english_errors 的预期契约
        assert response.json()["message"].startswith("License signature verification failed")
        # 核对 Await.json、client.get 满足 admin_http_import_flow_and_english_errors 的预期契约
        assert (await client.get("/api/v1/licensing/status")).json()["data"]["authorized_user_limit"] == 20
