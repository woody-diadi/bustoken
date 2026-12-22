"""供应商账户凭据的共用创建和短时读取。

供应商账户凭证的创建与短时读取工具。

本模块封装 CredentialVault 调用，统一处理企业/系统 scope，以及 API Key 凭证
的写入与 Header 组装。密钥仅在调用瞬间从保险库读取并尽快关闭，避免长生命周期
明文滞留在业务层。
"""

# 模块说明：实现 provider_credentials 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.credentials，避免在本模块复制其规则
from app.domains.credentials import (
    CredentialScope,
    CredentialSecretBinding,
    CredentialSecretReference,
    CredentialVault,
    ProviderApiKeyCredential,
    ProviderCredential,
    SqlAlchemyCredentialRepository,
)

# 复用共享边界 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import CredentialSecretEnvelope

# 复用共享边界 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import _credential_key_provider, _fingerprint_keyring

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount


# 业务意图：按 enterprise_id 解析凭证作用域。
def credential_scope(enterprise_id: int | None) -> CredentialScope:
    """按 enterprise_id 解析凭证作用域。

    系统级账户（enterprise_id 为 None）映射到 CredentialScope.system()，
    企业账户映射到 enterprise scope，确保凭证与账户归属一致。

    Args:
        enterprise_id: 企业 ID；None 表示系统级。

    Returns:
        对应的 CredentialScope。
    """
    # None 表示平台共享账户，其他值必须落到对应企业 scope，避免跨企业复用凭证。
    return CredentialScope.system() if enterprise_id is None else CredentialScope.enterprise(enterprise_id)


# 业务意图：创建供应商 API Key 凭证并返回 provider_credential.id。
async def create_api_key_credential(
    db: AsyncSession,
    *,
    enterprise_id: int | None,
    provider_id: int,
    label: str,
    secret: str,
    parameter_name: str = "Authorization",
    placement: str = "header",
    value_prefix: str | None = "Bearer ",
) -> int:
    """创建供应商 API Key 凭证并返回 provider_credential.id。

    流程：在保险库创建根凭证 → 写入 ProviderCredential 行 → 激活 secret 版本 →
    绑定 ProviderApiKeyCredential（placement/header 前缀等）。调用方负责外层事务。

    Args:
        db: 异步数据库会话。
        enterprise_id: 企业 ID；None 表示系统级。
        provider_id: 供应商 ID。
        label: 凭证展示标签。
        secret: API Key 明文（仅传入保险库，不落业务表）。
        parameter_name: HTTP 参数名，默认 Authorization。
        placement: 放置位置，默认 header。
        value_prefix: 值前缀，默认 "Bearer "。

    Returns:
        provider_credentials 表主键 ID。

    Raises:
        ValueError: secret envelope 未创建成功时抛出。
    """
    # 调用 credential_scope 获取 scope，供后续业务分支继续处理。
    scope = credential_scope(enterprise_id)
    # 调用 CredentialVault 获取 vault，供后续业务分支继续处理。
    vault = CredentialVault(
        SqlAlchemyCredentialRepository(db),
        _credential_key_provider(),
        _fingerprint_keyring(),
    )
    # 调用 create_credential 获取 root，供后续业务分支继续处理。
    root = await vault.create_credential(scope=scope, domain="provider", label=label)
    # 调用 ProviderCredential 获取 provider_credential，供后续业务分支继续处理。
    provider_credential = ProviderCredential(
        enterprise_id=enterprise_id,
        scope_key=scope.scope_key,
        credential_id=root.credential.id,
        provider_id=provider_id,
        credential_type="api_key",
        version=1,
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(provider_credential)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 调用 CredentialSecretReference 获取 reference，供后续业务分支继续处理。
    reference = CredentialSecretReference(
        scope=scope,
        credential_id=root.credential.id,
        binding=CredentialSecretBinding("provider_api_key", "api_key"),
    )
    # 调用 activate_secret_version 完成当前阶段的外部交互或状态处理。
    await vault.activate_secret_version(reference, secret, expected_version=None)
    # 调用 scalar 获取 envelope，供后续业务分支继续处理。
    envelope = await db.scalar(
        select(CredentialSecretEnvelope).where(
            CredentialSecretEnvelope.credential_id == root.credential.id,
            CredentialSecretEnvelope.scope_key == scope.scope_key,
            CredentialSecretEnvelope.secret_purpose == "api_key",
        )
    )
    # 只有保险库激活后确实生成密文信封，才能把协议绑定写入业务表；缺失说明创建链路未完成。
    if envelope is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("provider credential envelope was not created")
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(
        ProviderApiKeyCredential(
            enterprise_id=enterprise_id,
            scope_key=scope.scope_key,
            credential_id=provider_credential.id,
            secret_envelope_id=envelope.id,
            placement=placement,
            parameter_name=parameter_name,
            value_prefix=value_prefix,
        )
    )
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(provider_credential.id)


# 业务意图：为供应商账户组装鉴权 HTTP Header。
async def provider_account_headers(db: AsyncSession, account: ProviderAccount) -> dict[str, str]:
    """为供应商账户组装鉴权 HTTP Header。

    仅支持 auth_scheme 为 none（返回空字典）或 api_key 且 placement=header。
    读取密钥后立即 close，防止敏感内存泄露。

    Args:
        db: 异步数据库会话。
        account: 供应商账户模型。

    Returns:
        Header 字典，如 {"Authorization": "Bearer xxx"}。

    Raises:
        ValueError: 鉴权方案不支持、凭证缺失或 placement 非 header 时，
            错误码为 LOCAL_AUTH_FAILED。
    """
    # none 表示该账户不需要认证，直接返回空 Header 并结束当前函数。
    if account.auth_scheme == "none":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {}
    # 只有 api_key 且带有关联凭证 ID 的账户才进入密钥读取流程；其他方案统一视为认证失败。
    if account.auth_scheme != "api_key" or account.credential_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("LOCAL_AUTH_FAILED")
    # 调用 scalar 获取 credential，供后续业务分支继续处理。
    credential = await db.scalar(
        select(ProviderCredential).where(
            ProviderCredential.id == account.credential_id,
            ProviderCredential.scope_key == account.scope_key,
            ProviderCredential.credential_type == "api_key",
        )
    )
    # 查询条件同时限定主键、scope 和类型，缺行时不继续访问可能属于其他账户的凭证。
    if credential is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("LOCAL_AUTH_FAILED")
    # 调用 scalar 获取 binding，供后续业务分支继续处理。
    binding = await db.scalar(
        select(ProviderApiKeyCredential).where(
            ProviderApiKeyCredential.credential_id == credential.id,
            ProviderApiKeyCredential.scope_key == account.scope_key,
        )
    )
    # 当前 Header 组装只接受 header placement；缺少绑定或配置为 query 时交由调用方处理失败。
    if binding is None or binding.placement != "header":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("LOCAL_AUTH_FAILED")
    # 调用 CredentialVault 获取 vault，供后续业务分支继续处理。
    vault = CredentialVault(
        SqlAlchemyCredentialRepository(db),
        _credential_key_provider(),
        _fingerprint_keyring(),
    )
    # 调用 CredentialSecretReference 获取 reference，供后续业务分支继续处理。
    reference = CredentialSecretReference(
        scope=credential_scope(account.enterprise_id),
        credential_id=credential.credential_id,
        binding=CredentialSecretBinding("provider_api_key", "api_key"),
    )
    # 调用 read_secret 获取 secret，供后续业务分支继续处理。
    secret = await vault.read_secret(reference)
    # 明文只在 reveal_text 的短窗口内使用；无论组装 Header 是否成功，都必须执行 close。
    try:
        # 调用 reveal_text 获取 value，供后续业务分支继续处理。
        value = secret.secret.reveal_text()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # finally 覆盖正常返回和异常路径，确保密文缓冲区在离开 reveal 窗口时立即关闭。
        secret.secret.close()
    # 显式前缀优先；未配置前缀时，仅 Authorization 参数默认使用 Bearer，其余参数不添加前缀。
    prefix = binding.value_prefix or ("Bearer " if binding.parameter_name.casefold() == "authorization" else "")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {binding.parameter_name: f"{prefix}{value}"}


# 业务意图：按 provider_credential.id 批量读取 API Key 协议元数据。
async def api_key_credentials_by_id(
    db: AsyncSession,
    credential_ids: list[int],
) -> dict[int, ProviderApiKeyCredential]:
    """按 provider_credential.id 批量读取 API Key 协议元数据。

    按 provider_credential.id 批量读取 API Key 协议元数据（不含密钥）。

    Args:
        db: 异步数据库会话。
        credential_ids: provider_credentials 主键列表。

    Returns:
        credential_id 到 ProviderApiKeyCredential 的映射。
    """
    # 过滤空值后再查询，避免把无效 ID 送入 IN 条件；保留原列表顺序不影响映射结果。
    ids = [int(item) for item in credential_ids if item]
    # 没有可查询的 ID 时提前返回空映射，避免无意义的数据库请求。
    if not ids:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {}
    # 调用 list 获取 rows，供后续业务分支继续处理。
    rows = list(
        (await db.execute(select(ProviderApiKeyCredential).where(ProviderApiKeyCredential.credential_id.in_(ids))))
        .scalars()
        .all()
    )
    # 一行对应一个 credential_id；返回协议元数据，不读取也不暴露密钥内容。
    return {int(row.credential_id): row for row in rows}


# 业务意图：轮换已有供应商账户 API Key 的秘密版本。
async def rotate_api_key_secret(
    db: AsyncSession,
    *,
    account: ProviderAccount,
    secret: str,
) -> None:
    """轮换已有供应商账户 API Key 的秘密版本。

    轮换供应商账户已有 API Key 的密文版本。

    Args:
        db: 异步数据库会话。
        account: 供应商账户。
        secret: 新的 API Key 明文，仅写入保险库。

    Raises:
        ValueError: 凭证或密文信封不存在。
    """
    # 调用 scalar 获取 credential，供后续业务分支继续处理。
    credential = await db.scalar(
        select(ProviderCredential).where(
            ProviderCredential.id == account.credential_id,
            ProviderCredential.scope_key == account.scope_key,
            ProviderCredential.credential_type == "api_key",
        )
    )
    # 只有现有 API Key 凭证才能轮换版本；缺少关联行时不创建隐式凭证。
    if credential is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("provider credential was not found")
    # 调用 scalar 获取 envelope，供后续业务分支继续处理。
    envelope = await db.scalar(
        select(CredentialSecretEnvelope).where(
            CredentialSecretEnvelope.credential_id == credential.credential_id,
            CredentialSecretEnvelope.scope_key == credential.scope_key,
            CredentialSecretEnvelope.secret_purpose == "api_key",
        )
    )
    # 没有当前密文信封就无法提供 expected_version，因而不能安全执行版本轮换。
    if envelope is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("provider credential envelope was not found")
    # 调用 CredentialVault 获取 vault，供后续业务分支继续处理。
    vault = CredentialVault(
        SqlAlchemyCredentialRepository(db),
        _credential_key_provider(),
        _fingerprint_keyring(),
    )
    # 调用 CredentialSecretReference 获取 reference，供后续业务分支继续处理。
    reference = CredentialSecretReference(
        scope=credential_scope(account.enterprise_id),
        credential_id=credential.credential_id,
        binding=CredentialSecretBinding("provider_api_key", "api_key"),
    )
    # 调用 activate_secret_version 完成当前阶段的外部交互或状态处理。
    await vault.activate_secret_version(reference, secret, expected_version=envelope.version)


# 业务意图：更新 API Key 协议元数据，并按需轮换秘密。
async def update_api_key_credential(
    db: AsyncSession,
    *,
    account: ProviderAccount,
    secret: str | None = None,
    placement: str | None = None,
    parameter_name: str | None = None,
    value_prefix: str | None = None,
) -> ProviderApiKeyCredential:
    """更新 API Key 协议元数据，并按需轮换秘密。

    更新 API Key 协议元数据，并在传入 secret 时轮换密钥。

    Args:
        db: 异步数据库会话。
        account: 供应商账户。
        secret: 可选新密钥；为空则保留原密钥。
        placement: 可选放置位置 header/query。
        parameter_name: 可选 HTTP 参数名。
        value_prefix: 可选值前缀；空字符串视为清除。

    Returns:
        更新后的 ProviderApiKeyCredential。

    Raises:
        ValueError: 凭证不存在或 placement 非法。
    """
    # 没有关联的根凭证时，协议元数据和密文都无从定位，立即报告缺失。
    if account.credential_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("provider credential was not found")
    # 调用 scalar 获取 binding，供后续业务分支继续处理。
    binding = await db.scalar(
        select(ProviderApiKeyCredential).where(
            ProviderApiKeyCredential.credential_id == account.credential_id,
            ProviderApiKeyCredential.scope_key == account.scope_key,
        )
    )
    # 绑定行是 API Key 的协议配置；缺失时不能只更新账户对象而伪造成功。
    if binding is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("provider api key credential was not found")
    # 仅允许已支持的 header/query 位置；非法值在修改持久化对象前被拒绝。
    if placement is not None:
        # 该内层条件区分可接受的 HTTP 放置位置和调用方输入错误。
        if placement not in {"header", "query"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("api_key_placement is invalid")
        # 准备 binding.placement，作为当前流程的中间状态或输出数据。
        binding.placement = placement
    # None 表示保持原参数名，非 None 表示按调用方请求替换它。
    if parameter_name is not None:
        # 准备 binding.parameter_name，作为当前流程的中间状态或输出数据。
        binding.parameter_name = parameter_name
    # None 表示保持原前缀；空字符串被规范成 None，表示清除已有前缀。
    if value_prefix is not None:
        # 准备 binding.value_prefix，作为当前流程的中间状态或输出数据。
        binding.value_prefix = value_prefix or None
    # 只有传入非空 secret 才轮换密文；空值表示本次只更新协议元数据。
    if secret:
        # 调用 rotate_api_key_secret 完成当前阶段的外部交互或状态处理。
        await rotate_api_key_secret(db, account=account, secret=secret)
    # 准备 binding.version，作为当前流程的中间状态或输出数据。
    binding.version += 1
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return binding


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "api_key_credentials_by_id",
    "create_api_key_credential",
    "credential_scope",
    "provider_account_headers",
    "rotate_api_key_secret",
    "update_api_key_credential",
]
