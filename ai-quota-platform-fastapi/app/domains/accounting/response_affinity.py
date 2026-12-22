"""Strict Responses continuation identity; no plaintext prompts or credential material."""

# Request-local identity batches share the scalar selector contract without caching secret material.
from collections.abc import Mapping, Sequence

# 装配 hashlib 依赖，使 response_affinity 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 response_affinity 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 response_affinity 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, tuple_

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import MultipleResultsFound

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用共享边界 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import CredentialSecretEnvelope, ProviderApiKeyCredential, ProviderCredential

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount


# 定义函数 response_id，接收 value
def response_id(value: Any) -> str | None:
    # 将 value、isinstance、str、all、len 交还调用方，作为 response_id 的处理结果
    return (
        value if isinstance(value, str) and 0 < len(value) <= 255 and all(33 <= ord(c) < 127 for c in value) else None
    )


async def credential_identity(session: AsyncSession, account: Any) -> str | None:
    """Hash only versioned credential selectors; never load encrypted or plaintext values."""
    # 经 getattr 取得 scheme，供 credential_identity 后续步骤使用
    scheme = getattr(account, "auth_scheme", None)
    # 根据 scheme 识别可提前完成的路径，避免继续执行后续步骤
    if scheme == "none":
        # 将 此分支约定的值 交还调用方，作为 credential_identity 的处理结果
        return "none"
    # 经 getattr 取得 key，供 credential_identity 后续步骤使用
    key = getattr(account, "credential_id", None)
    # 根据 scheme、key 识别可提前完成的路径，避免继续执行后续步骤
    if scheme != "api_key" or key is None:
        # 将 此分支约定的值 交还调用方，作为 credential_identity 的处理结果
        return None
    # 经 Await.one_or_none 取得 row，供 credential_identity 后续步骤使用
    row = (
        await session.execute(
            select(
                ProviderCredential.id,
                ProviderCredential.credential_id,
                ProviderCredential.version,
                CredentialSecretEnvelope.version,
                ProviderApiKeyCredential.version,
            )
            .join(CredentialSecretEnvelope, CredentialSecretEnvelope.credential_id == ProviderCredential.credential_id)
            .join(ProviderApiKeyCredential, ProviderApiKeyCredential.credential_id == ProviderCredential.id)
            .where(
                ProviderCredential.id == key,
                ProviderCredential.scope_key == account.scope_key,
                CredentialSecretEnvelope.scope_key == account.scope_key,
                CredentialSecretEnvelope.secret_purpose == "api_key",
                ProviderApiKeyCredential.scope_key == account.scope_key,
                ProviderApiKeyCredential.secret_envelope_id == CredentialSecretEnvelope.id,
            )
        )
    ).one_or_none()
    # 根据 row 识别可提前完成的路径，避免继续执行后续步骤
    if row is None:
        # 将 此分支约定的值 交还调用方，作为 credential_identity 的处理结果
        return None
    # 将 hashlib.sha256(…).hexdigest、hashlib.sha256、json.dumps… 交还调用方，作为 credential_identity 的处理结果
    return hashlib.sha256(json.dumps(list(row), separators=(",", ":")).encode()).hexdigest()


async def credential_identities(
    session: AsyncSession, accounts: Sequence[ProviderAccount]
) -> dict[int, str | None]:
    """Freeze credential selectors for one admission; never cache secrets or later live checks."""
    # The admission resolver bounds accounts; scope is part of each lookup even for shared credentials.
    result: dict[int, str | None] = {
        account.id: "none" if account.auth_scheme == "none" else None for account in accounts
    }
    # 按此处筛选与映射规则准备 selectors，限定后续处理的数据范围
    selectors = {
        (account.scope_key, account.credential_id)
        for account in accounts
        if account.auth_scheme == "api_key" and account.credential_id is not None
    }
    # None-auth, unsupported and absent selectors do not trigger any credential query.
    if not selectors:
        # 将 result 交还调用方，作为 credential_identities 的处理结果
        return result
    # Match the scalar live-check predicates and hash tuple, selecting no encrypted or plaintext material.
    rows = (
        await session.execute(
            select(
                ProviderCredential.scope_key,
                ProviderCredential.id,
                ProviderCredential.credential_id,
                ProviderCredential.version,
                CredentialSecretEnvelope.version,
                ProviderApiKeyCredential.version,
            )
            .join(CredentialSecretEnvelope, CredentialSecretEnvelope.credential_id == ProviderCredential.credential_id)
            .join(ProviderApiKeyCredential, ProviderApiKeyCredential.credential_id == ProviderCredential.id)
            .where(
                tuple_(ProviderCredential.scope_key, ProviderCredential.id).in_(sorted(selectors)),
                CredentialSecretEnvelope.scope_key == ProviderCredential.scope_key,
                CredentialSecretEnvelope.secret_purpose == "api_key",
                ProviderApiKeyCredential.scope_key == ProviderCredential.scope_key,
                ProviderApiKeyCredential.secret_envelope_id == CredentialSecretEnvelope.id,
            )
        )
    ).all()
    # Preserve scope in the intermediate map even when many real accounts share one credential.
    identities: dict[tuple[str, int], str] = {}
    # 逐轮处理 rows，使 credential_identities 按声明的范围推进
    for row in rows:
        # 为 credential_identities 固定 selector 的成员与顺序，后续处理以此集合为边界
        selector = (row[0], row[1])
        # Preserve scalar one_or_none's fail-closed behavior if stored identity evidence is ambiguous.
        if selector in identities:
            # 终止 credential_identities 此条失败路径，将异常交给调用方决定后续处理
            raise MultipleResultsFound("ambiguous credential identity")
        # 经 hashlib.sha256(…).hexdigest 取得 identities[selector]，供 credential_identities 后续步骤使用
        identities[selector] = hashlib.sha256(json.dumps(list(row[1:]), separators=(",", ":")).encode()).hexdigest()
    # Every account receives its own frozen lookup result; missing evidence remains unavailable.
    for account in accounts:
        # 依据 account.auth_scheme、account.credential_id 区分处理路径，保证 credential_identities 只执行适用分支
        if account.auth_scheme == "api_key" and account.credential_id is not None:
            # 经 identities.get 取得 result[account.id]，供 credential_identities 后续步骤使用
            result[account.id] = identities.get((account.scope_key, account.credential_id))
    # 将 result 交还调用方，作为 credential_identities 的处理结果
    return result


async def continuation_route(
    session: AsyncSession, *, enterprise_id: int, access_key_id: int, previous_response_id: str
) -> dict[str, Any] | None:
    """Resolve only new, successful, same-key observations; collisions fail closed."""
    # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
    rows = (
        (
            await session.execute(
                select(ProviderAttempt)
                .join(
                    GatewayRequest,
                    (GatewayRequest.enterprise_id == ProviderAttempt.enterprise_id)
                    & (GatewayRequest.request_id == ProviderAttempt.request_id),
                )
                .where(
                    ProviderAttempt.enterprise_id == enterprise_id,
                    ProviderAttempt.upstream_response_id == previous_response_id,
                    ProviderAttempt.status == "succeeded",
                    ProviderAttempt.status_code >= 200,
                    ProviderAttempt.status_code < 300,
                    GatewayRequest.access_key_id == access_key_id,
                    GatewayRequest.client_type == "openai_responses",
                )
                .limit(2)
            )
        )
        .scalars()
        .all()
    )
    # 根据 len、rows 识别可提前完成的路径，避免继续执行后续步骤
    if len(rows) != 1:
        # 将 此分支约定的值 交还调用方，作为 continuation_route 的处理结果
        return None
    # 保存 attempt 的阶段状态，供 continuation_route 后续判断与输出复用
    attempt = rows[0]
    # 保存 pricing 的阶段状态，供 continuation_route 后续判断与输出复用
    pricing = attempt.pricing_snapshot or {}
    # 根据 isinstance、pricing、Mapping、pricing.get 识别可提前完成的路径，避免继续执行后续步骤
    if (
        not isinstance(pricing, Mapping)
        or not pricing.get("credential_identity")
        or not pricing.get("endpoint_identity")
    ):
        # 将 此分支约定的值 交还调用方，作为 continuation_route 的处理结果
        return None
    # 将 attempt.served_collection_id、attempt.provider_id、atte… 交还调用方，作为 continuation_route 的处理结果
    return {
        "served_collection_id": attempt.served_collection_id,
        "provider_id": attempt.provider_id,
        "provider_account_id": attempt.account_id,
        "provider_model_id": attempt.provider_model_id,
        "endpoint_identity": pricing["endpoint_identity"],
        "credential_identity": pricing["credential_identity"],
        "upstream_model_name": pricing.get("upstream_model_name"),
    }
