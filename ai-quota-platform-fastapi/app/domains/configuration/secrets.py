"""Credential-domain adapter for configuration-owned secrets.

配置域密钥适配：经凭证金库读写企业级配置密钥，调用方负责关闭明文。
"""

# 模块说明：实现 secrets 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.credentials，避免在本模块复制其规则
from app.domains.credentials import (
    CredentialScope,
    CredentialSecretBinding,
    CredentialSecretReference,
    CredentialVault,
    SqlAlchemyCredentialRepository,
)

# 复用共享边界 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import _credential_key_provider, _fingerprint_keyring


# 业务意图：构造企业范围的凭证作用域。
def _scope(enterprise_id: int) -> CredentialScope:
    """构造企业范围的凭证作用域。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CredentialScope.enterprise(enterprise_id)


# 业务意图：用当前会话和进程级密钥环组装 CredentialVault。
def _vault(db: AsyncSession) -> CredentialVault:
    """用当前会话和进程级密钥环组装 CredentialVault。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CredentialVault(
        SqlAlchemyCredentialRepository(db),
        _credential_key_provider(),
        _fingerprint_keyring(),
    )


# 业务意图：按 domain/purpose 绑定一条密钥引用。
def _reference(enterprise_id: int, credential_id: int, domain: str, purpose: str):
    """按 domain/purpose 绑定一条密钥引用。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CredentialSecretReference(
        scope=_scope(enterprise_id),
        credential_id=credential_id,
        binding=CredentialSecretBinding(domain, purpose),
    )


# 业务意图：创建凭证并激活首个密钥版本。
async def create_configuration_secret(
    db: AsyncSession,
    *,
    enterprise_id: int,
    domain: str,
    purpose: str,
    label: str,
    secret: str,
) -> int:
    """创建凭证并激活首个密钥版本。

    Args:
        db: 异步数据库会话。
        enterprise_id: 企业 ID。
        domain: 密钥所属业务域。
        purpose: 密钥用途，如 api_key。
        label: 凭证展示名。
        secret: 明文密钥。

    Returns:
        新凭证 ID。
    """

    # 调用 _vault 获取 vault，供后续业务分支继续处理。
    vault = _vault(db)
    # 调用 create_credential 获取 root，供后续业务分支继续处理。
    root = await vault.create_credential(scope=_scope(enterprise_id), domain=domain, label=label)
    # 调用 activate_secret_version 完成当前阶段的外部交互或状态处理。
    await vault.activate_secret_version(
        _reference(enterprise_id, root.credential.id, domain, purpose),
        secret,
        expected_version=None,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return root.credential.id


# 业务意图：按当前信封版本做 CAS 轮换，失败也要关闭明文。
async def update_configuration_secret(
    db: AsyncSession,
    *,
    enterprise_id: int,
    credential_id: int,
    domain: str,
    purpose: str,
    secret: str,
) -> None:
    """按当前信封版本做 CAS 轮换，失败也要关闭明文。

    Args:
        db: 异步数据库会话。
        enterprise_id: 企业 ID。
        credential_id: 已有凭证 ID。
        domain: 密钥所属业务域。
        purpose: 密钥用途。
        secret: 新明文密钥。
    """

    # 调用 _vault 获取 vault，供后续业务分支继续处理。
    vault = _vault(db)
    # expected_version 做乐观并发控制，防止覆盖他人刚写入的版本。
    reference = _reference(enterprise_id, credential_id, domain, purpose)
    # 调用 read_secret 获取 current，供后续业务分支继续处理。
    current = await vault.read_secret(reference)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 activate_secret_version 完成当前阶段的外部交互或状态处理。
        await vault.activate_secret_version(
            # 无论轮换成败都关闭明文，避免密钥泄漏到会话之外。
            reference,
            secret,
            expected_version=current.envelope_version,
        )
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 close 完成当前阶段的外部交互或状态处理。
        current.secret.close()


# 业务意图：读取明文后立即关闭信封，避免密钥在内存中滞留。
async def read_configuration_secret(
    db: AsyncSession,
    *,
    enterprise_id: int,
    credential_id: int,
    domain: str,
    purpose: str,
) -> str:
    """读取明文后立即关闭信封，避免密钥在内存中滞留。

    Args:
        db: 异步数据库会话。
        enterprise_id: 企业 ID。
        credential_id: 凭证 ID。
        domain: 密钥所属业务域。
        purpose: 密钥用途。

    Returns:
        明文密钥。
    """

    # 调用 read_secret 获取 result，供后续业务分支继续处理。
    result = await _vault(db).read_secret(
        # reveal 后必须 close，金库信封不能跨调用复用。
        _reference(enterprise_id, credential_id, domain, purpose)
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result.secret.reveal_text()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 close 完成当前阶段的外部交互或状态处理。
        result.secret.close()
