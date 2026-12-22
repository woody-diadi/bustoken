"""ORM foundation for provider credentials and encrypted secret envelopes."""

# 模块说明：实现 models 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 models 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import VARBINARY

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import TimestampMixin, UtcDateTime, VersionMixin


# 准备 SCOPE_KEY_ENTERPRISE_CHECK，作为当前流程的中间状态或输出数据。
SCOPE_KEY_ENTERPRISE_CHECK = (
    "(scope_key = 'system' AND enterprise_id IS NULL) OR "
    "(enterprise_id IS NOT NULL AND scope_key = CONCAT('enterprise:', enterprise_id))"
)


# 业务意图：System/enterprise-scoped identity and lifecycle root for persisted secrets.
class Credential(TimestampMixin, VersionMixin, Base):
    """System/enterprise-scoped identity and lifecycle root for persisted secrets."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "credentials"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint(
            "scope_key",
            "domain",
            "label",
            name="uq_credentials_scope_domain_label",
        ),
        UniqueConstraint("id", "enterprise_id", name="uq_credentials_id_enterprise"),
        UniqueConstraint("id", "scope_key", name="uq_credentials_id_scope"),
        CheckConstraint("scope IN ('system','enterprise')", name="credentials_scope"),
        CheckConstraint(
            "(scope = 'system' AND enterprise_id IS NULL AND scope_key = 'system') OR "
            "(scope = 'enterprise' AND enterprise_id IS NOT NULL "
            "AND scope_key = CONCAT('enterprise:', enterprise_id))",
            name="credentials_scope_enterprise",
        ),
        CheckConstraint(
            "domain IN ('provider','employee_sso','oa','content_safety','notification','system','integration')",
            name="credentials_domain",
        ),
        CheckConstraint("CHAR_LENGTH(label) > 0", name="credentials_label"),
        CheckConstraint(
            "status IN ('active','disabled','reauth_required','unreadable','revoked')",
            name="credentials_status",
        ),
        Index(
            "ix_credentials_scope_domain_status",
            "scope_key",
            "domain",
            "status",
        ),
        {"info": {"domain": "credentials", "contains_secrets": False, "secret_owner": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 scope，供后续业务分支继续处理。
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 domain，供后续业务分支继续处理。
    domain: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 label，供后续业务分支继续处理。
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    # 调用 mapped_column 获取 last_verified_at，供后续业务分支继续处理。
    last_verified_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 disabled_reason，供后续业务分支继续处理。
    disabled_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


# 业务意图：Provider-specific extension; scoped lifecycle lives on ``credentials``.
class ProviderCredential(TimestampMixin, VersionMixin, Base):
    """Provider-specific extension; scoped lifecycle lives on ``credentials``."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_credentials"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("credential_id", name="uq_provider_credentials_credential"),
        UniqueConstraint(
            "id",
            "enterprise_id",
            name="uq_provider_credentials_id_enterprise",
        ),
        UniqueConstraint(
            "id",
            "scope_key",
            name="uq_provider_credentials_id_scope",
        ),
        ForeignKeyConstraint(
            ["credential_id", "scope_key"],
            ["credentials.id", "credentials.scope_key"],
            ondelete="CASCADE",
            name="fk_provider_credentials_root_owner",
        ),
        CheckConstraint(
            SCOPE_KEY_ENTERPRISE_CHECK,
            name="provider_credentials_scope_enterprise",
        ),
        CheckConstraint("credential_type = 'api_key'", name="provider_credentials_type"),
        Index(
            "ix_provider_credentials_provider_type",
            "scope_key",
            "provider_id",
            "credential_type",
        ),
        {"info": {"domain": "credentials", "contains_secrets": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 credential_id，供后续业务分支继续处理。
    credential_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 provider_id，供后续业务分支继续处理。
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=False)
    # 调用 mapped_column 获取 credential_type，供后续业务分支继续处理。
    credential_type: Mapped[str] = mapped_column(String(16), nullable=False)


# 业务意图：Self-describing AEAD envelope; plaintext and KEKs are never persisted.
class CredentialSecretEnvelope(TimestampMixin, VersionMixin, Base):
    """Self-describing AEAD envelope; plaintext and KEKs are never persisted."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "credential_secret_envelopes"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("credential_id", "secret_purpose", name="uq_credential_secret_envelopes_purpose"),
        UniqueConstraint(
            "id",
            "scope_key",
            name="uq_credential_secret_envelopes_id_scope",
        ),
        ForeignKeyConstraint(
            ["credential_id", "scope_key"],
            ["credentials.id", "credentials.scope_key"],
            ondelete="CASCADE",
            name="fk_credential_secret_envelopes_owner",
        ),
        CheckConstraint(
            SCOPE_KEY_ENTERPRISE_CHECK,
            name="credential_secret_envelopes_scope_enterprise",
        ),
        CheckConstraint("encryption_version > 0", name="credential_secret_envelopes_encryption_version"),
        CheckConstraint("aad_version > 0", name="credential_secret_envelopes_aad_version"),
        CheckConstraint(
            "OCTET_LENGTH(aad_digest) = 32",
            name="credential_secret_envelopes_aad_digest",
        ),
        CheckConstraint(
            "CHAR_LENGTH(TRIM(fingerprint_key_id)) > 0",
            name="credential_secret_envelopes_fingerprint_key_id",
        ),
        CheckConstraint("algorithm = 'AES-256-GCM'", name="credential_secret_envelopes_algorithm"),
        CheckConstraint(
            "migrated_from IN ('native_v2','fernet_v1','plaintext_legacy')",
            name="credential_secret_envelopes_migrated_from",
        ),
        Index("ix_credential_secret_envelopes_key", "key_provider", "key_id"),
        {"info": {"domain": "credentials", "contains_encrypted_secrets": True}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 credential_id，供后续业务分支继续处理。
    credential_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 secret_purpose，供后续业务分支继续处理。
    secret_purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 encryption_version，供后续业务分支继续处理。
    encryption_version: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    # 调用 mapped_column 获取 algorithm，供后续业务分支继续处理。
    algorithm: Mapped[str] = mapped_column(String(32), nullable=False, default="AES-256-GCM")
    # 调用 mapped_column 获取 key_provider，供后续业务分支继续处理。
    key_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 key_id，供后续业务分支继续处理。
    key_id: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 ciphertext，供后续业务分支继续处理。
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    # 调用 mapped_column 获取 nonce，供后续业务分支继续处理。
    nonce: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
    # 调用 mapped_column 获取 wrapped_dek，供后续业务分支继续处理。
    wrapped_dek: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    # 调用 mapped_column 获取 aad_version，供后续业务分支继续处理。
    aad_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # 调用 mapped_column 获取 aad_digest，供后续业务分支继续处理。
    aad_digest: Mapped[bytes] = mapped_column(VARBINARY(32), nullable=False)
    # 调用 mapped_column 获取 fingerprint_key_id，供后续业务分支继续处理。
    fingerprint_key_id: Mapped[str] = mapped_column(String(255), nullable=False)
    # 调用 mapped_column 获取 secret_fingerprint，供后续业务分支继续处理。
    secret_fingerprint: Mapped[bytes] = mapped_column(VARBINARY(64), nullable=False)
    # 调用 mapped_column 获取 migrated_from，供后续业务分支继续处理。
    migrated_from: Mapped[str] = mapped_column(String(32), nullable=False, default="native_v2")
    # 调用 mapped_column 获取 migration_batch_id，供后续业务分支继续处理。
    migration_batch_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用 mapped_column 获取 encrypted_at，供后续业务分支继续处理。
    encrypted_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 调用 mapped_column 获取 rewrapped_at，供后续业务分支继续处理。
    rewrapped_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


# 业务意图：API-key protocol metadata referencing exactly one encrypted envelope.
class ProviderApiKeyCredential(TimestampMixin, VersionMixin, Base):
    """API-key protocol metadata referencing exactly one encrypted envelope."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "provider_api_key_credentials"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("credential_id", name="uq_provider_api_key_credentials_credential"),
        UniqueConstraint("secret_envelope_id", name="uq_provider_api_key_credentials_envelope"),
        ForeignKeyConstraint(
            ["credential_id", "scope_key"],
            ["provider_credentials.id", "provider_credentials.scope_key"],
            ondelete="CASCADE",
            name="fk_provider_api_key_credentials_owner",
        ),
        ForeignKeyConstraint(
            ["secret_envelope_id", "scope_key"],
            ["credential_secret_envelopes.id", "credential_secret_envelopes.scope_key"],
            name="fk_provider_api_key_credentials_envelope_owner",
        ),
        CheckConstraint(
            SCOPE_KEY_ENTERPRISE_CHECK,
            name="provider_api_key_credentials_scope_enterprise",
        ),
        CheckConstraint("placement IN ('header','query')", name="provider_api_key_credentials_placement"),
        {"info": {"domain": "credentials", "contains_secrets": False}},
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("enterprises.id"),
        nullable=True,
    )
    # 调用 mapped_column 获取 scope_key，供后续业务分支继续处理。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 credential_id，供后续业务分支继续处理。
    credential_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 secret_envelope_id，供后续业务分支继续处理。
    secret_envelope_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 placement，供后续业务分支继续处理。
    placement: Mapped[str] = mapped_column(String(16), nullable=False, default="header")
    # 调用 mapped_column 获取 parameter_name，供后续业务分支继续处理。
    parameter_name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 调用 mapped_column 获取 value_prefix，供后续业务分支继续处理。
    value_prefix: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 调用 mapped_column 获取 fingerprint_hint，供后续业务分支继续处理。
    fingerprint_hint: Mapped[str | None] = mapped_column(String(32), nullable=True)
