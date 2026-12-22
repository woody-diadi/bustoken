"""Copy public provider presets into a new enterprise's own configuration."""

# 模块说明：实现 enterprise_initialization 的职责、边界和可观察行为。

# 装配 deepcopy 依赖，使 enterprise_initialization 使用标准接口完成其职责
from copy import deepcopy

# 装配 urlsplit 依赖，使 enterprise_initialization 使用标准接口完成其职责
from urllib.parse import urlsplit

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.supply.default_pools，避免在本模块复制其规则
from app.domains.supply.default_pools import ensure_default_pool

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderQuotaSource

# 复用共享边界 app.domains.supply.provider_registry，避免在本模块复制其规则
from app.domains.supply.provider_registry import BUILTIN_PROVIDER_REGISTRY, BuiltinProviderDescriptor

# 复用共享边界 app.domains.supply.quota_runtime.presets，避免在本模块复制其规则
from app.domains.supply.quota_runtime.presets import quota_source_preset


# 业务意图：Create an unverified enterprise source without credentials or network I/O.
async def ensure_builtin_quota_source(
    db: AsyncSession, provider: Provider, descriptor: BuiltinProviderDescriptor
) -> None:
    """Create an unverified enterprise source without credentials or network I/O."""
    # 只有企业供应商及其通用查询模板可以生成企业额度来源。
    if not descriptor.quota_source_preset_code or provider.enterprise_id is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 调用 scalar 获取 existing，供后续业务分支继续处理。
    existing = await db.scalar(
        select(ProviderQuotaSource.id).where(
            ProviderQuotaSource.provider_id == provider.id,
            ProviderQuotaSource.scope_key == provider.scope_key,
            ProviderQuotaSource.preset_code == descriptor.quota_source_preset_code,
        )
    )
    # 根据 existing is not None 选择对应业务分支。
    if existing is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 调用 quota_source_preset 获取 preset，供后续业务分支继续处理。
    preset = quota_source_preset(descriptor.quota_source_preset_code)
    # 调用 deepcopy 获取 request，供后续业务分支继续处理。
    request = deepcopy(preset.get("request") or {})
    # 准备 policy，作为当前流程的中间状态或输出数据。
    policy = preset.get("poll_policy") or {}
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(
        ProviderQuotaSource(
            enterprise_id=provider.enterprise_id,
            scope="enterprise",
            scope_key=provider.scope_key,
            provider_id=provider.id,
            provider_scope_key=provider.scope_key,
            name=f"{descriptor.name} official balance",
            preset_code=descriptor.quota_source_preset_code,
            resource_mode=preset["resource_mode"],
            acquisition_mode=preset["acquisition_mode"],
            auth_scheme=request.pop("auth_scheme", "none"),
            request_config=request,
            response_mapping=deepcopy(preset.get("mapping") or {}),
            host_allowlist={"hosts": list(preset.get("host_allowlist") or [urlsplit(request.get("url", "")).hostname])},
            timeout_ms=preset.get("timeout_ms", 5000),
            max_response_bytes=preset.get("max_response_bytes", 262144),
            poll_enabled=policy.get("poll_enabled", True),
            poll_interval_seconds=policy.get("interval_seconds", 21600),
            freshness_grace_seconds=policy.get("freshness_grace_seconds", 900),
            failure_retry_min_seconds=policy.get("failure_retry_min_seconds", 60),
            failure_retry_max_seconds=policy.get("failure_retry_max_seconds", 3600),
            jitter_ratio=policy.get("jitter_ratio", "0.1"),
            is_default=True,
            verification_status="untested",
            enabled=False,
            version=1,
        )
    )


# 业务意图：Seed missing presets in the caller's transaction, preserving tenant edits.
async def ensure_enterprise_providers(db: AsyncSession, enterprise_id: int) -> int:
    """Seed missing presets in the caller's transaction, preserving tenant edits."""
    # 根据 isinstance(enterprise_id, bool) or enterprise_id <= 0 选择对应业务分支。
    if isinstance(enterprise_id, bool) or enterprise_id <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("enterprise_id must be positive")
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key = f"enterprise:{enterprise_id}"
    # 调用 set 获取 existing_codes，供后续业务分支继续处理。
    existing_codes = set((await db.scalars(select(Provider.code).where(Provider.enterprise_id == enterprise_id))).all())
    # 准备 created，作为当前流程的中间状态或输出数据。
    created = 0
    # 遍历 BUILTIN_PROVIDER_REGISTRY.values()，逐项执行当前集合的处理逻辑。
    for descriptor in BUILTIN_PROVIDER_REGISTRY.values():
        # 根据 descriptor.provider_code in existing_codes 选择对应业务分支。
        if descriptor.provider_code in existing_codes:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 Provider 获取 provider，供后续业务分支继续处理。
        provider = Provider(
            enterprise_id=enterprise_id,
            scope="enterprise",
            scope_key=scope_key,
            code=descriptor.provider_code,
            name=descriptor.name,
            api_base_url=descriptor.api_base_url,
            provider_type=descriptor.provider_type,
            builtin_provider_code=descriptor.code,
            adapter_config={"supported_protocols": list(descriptor.protocols), "credential_required": True},
            request_timeout_ms=30000,
            status="active",
            version=1,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(provider)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 ensure_default_pool 完成当前阶段的外部交互或状态处理。
        await ensure_default_pool(db, provider)
        # 调用 ensure_builtin_quota_source 完成当前阶段的外部交互或状态处理。
        await ensure_builtin_quota_source(db, provider, descriptor)
        # 准备 created，作为当前流程的中间状态或输出数据。
        created += 1
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return created
