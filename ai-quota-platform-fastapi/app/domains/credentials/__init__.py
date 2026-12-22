"""Credential metadata and fail-closed secret handling for accounting."""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 复用共享边界 app.domains.credentials.contracts，避免在本模块复制其规则
from app.domains.credentials.contracts import (
    CredentialScope,
    CredentialSecretBinding,
    CredentialSecretReference,
    HMACSHA256Fingerprinter,
)

# 复用共享边界 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import (
    Credential,
    CredentialSecretEnvelope,
    ProviderApiKeyCredential,
    ProviderCredential,
)

# 复用共享边界 app.domains.credentials.repository，避免在本模块复制其规则
from app.domains.credentials.repository import SqlAlchemyCredentialRepository

# 复用共享边界 app.domains.credentials.vault，避免在本模块复制其规则
from app.domains.credentials.vault import CredentialVault


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "Credential",
    "CredentialScope",
    "CredentialSecretBinding",
    "CredentialSecretEnvelope",
    "CredentialSecretReference",
    "CredentialVault",
    "HMACSHA256Fingerprinter",
    "ProviderApiKeyCredential",
    "ProviderCredential",
    "SqlAlchemyCredentialRepository",
]
