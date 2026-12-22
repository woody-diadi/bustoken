"""Account evidence, weighted routing and management ownership invariants."""

# 装配 datetime 依赖，使 test_collection_supply 使用标准接口完成其职责
from datetime import datetime

# 装配 NS 依赖，使 test_collection_supply 使用标准接口完成其职责
from types import SimpleNamespace as NS

# 装配 AsyncMock 依赖，使 test_collection_supply 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 装配 pytest 依赖，使 test_collection_supply 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import _is_configuration_manager

# 复用真实实现 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import save_collection_route, weighted_rank

# 复用真实实现 app.domains.supply.model_discovery，避免在本模块复制其规则
from app.domains.supply.model_discovery import record_account_discovery

# 复用真实实现 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity, upstream_model_name

# 复用真实实现 app.domains.supply.routing_api，避免在本模块复制其规则
from app.domains.supply.routing_api import authorize_write


# 定义函数 identities，封装此处处理步骤
def identities():
    # 将 NS 交还调用方，作为 identities 的处理结果
    return NS(
        id=1,
        enterprise_id=7,
        provider_id=3,
        base_url=None,
        credential_id=9,
        credential_generation=1,
        auth_scheme="api_key",
    ), NS(id=3, enterprise_id=7, api_base_url="https://one.example/v1")


# 验证 endpoint_and_credential_generation_fence_evidence 场景，使用独立测试输入和断言
def test_endpoint_and_credential_generation_fence_evidence():
    # 为 endpoint_and_credential_generation_fence_evidence 准备 (account, provider) 场景数据
    account, provider = identities()
    # 为 endpoint_and_credential_generation_fence_evidence 准备 original 场景数据
    original = binding_endpoint_identity(account, provider)
    # 推进 account.credential_generation 的累计状态，让后续判定包含本轮处理结果
    account.credential_generation += 1
    # 核对 original、binding_endpoint_identity、account、provider 满足 endpoint_and_credential_generation_fence_evidence 的预期契约
    assert binding_endpoint_identity(account, provider) != original
    # 为 endpoint_and_credential_generation_fence_evidence 准备 account.credential_generation 场景数据
    account.credential_generation = 1
    # 为 endpoint_and_credential_generation_fence_evidence 准备 provider.api_base_url 场景数据
    provider.api_base_url = "https://two.example/v1"
    # 核对 original、binding_endpoint_identity、account、provider 满足 endpoint_and_credential_generation_fence_evidence 的预期契约
    assert binding_endpoint_identity(account, provider) != original
    # 为 endpoint_and_credential_generation_fence_evidence 准备 account.base_url 场景数据
    account.base_url = "https://one.example/v1"
    # 核对 original、binding_endpoint_identity、account、provider 满足 endpoint_and_credential_generation_fence_evidence 的预期契约
    assert binding_endpoint_identity(account, provider) == original


# 验证 remote_model_is_not_alias_normalized 场景，使用独立测试输入和断言
def test_remote_model_is_not_alias_normalized():
    # 核对 upstream_model_name、NS 满足 remote_model_is_not_alias_normalized 的预期契约
    assert upstream_model_name(NS(remote_model_id=" Model/Case ")) == " Model/Case "


# 验证 repeat_discovery_preserves_manual_disable_and_does_not_remove_absent_models 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_repeat_discovery_preserves_manual_disable_and_does_not_remove_absent_models():
    # 为 repeat_discovery_preserves_manual_disable_and_does_not_remove_absent_models 准备 (account, provider) 场景数据
    account, provider = identities()
    # 为 repeat_discovery_preserves_manual_disable_and_does_not_remove_absent_models 准备 binding 场景数据
    binding = NS(
        remote_model_id="astra",
        provider_model_id=4,
        endpoint_identity=binding_endpoint_identity(account, provider),
        is_active=False,
        is_manually_disabled=True,
        discovery_status="disabled",
    )
    # 为 repeat_discovery_preserves_manual_disable_and_does_not_remove_absent_models 准备 absent 场景数据
    absent = NS(remote_model_id="sol", provider_model_id=5, is_active=True)
    # 为 repeat_discovery_preserves_manual_disable_and_does_not_remove_absent_models 准备 db 场景数据
    db = NS(
        get=AsyncMock(return_value=provider),
        scalars=AsyncMock(return_value=NS(all=lambda: [binding, absent])),
        flush=AsyncMock(),
    )
    # 等待 record_account_discovery 完成 test_repeat_discovery_preserves_manual_disable_and_does_not_remove_absent_models 此…
    await record_account_discovery(db, account, [NS(id=4, model_name="astra")], datetime(2026, 1, 1))
    # 核对 binding.discovery_status 满足 repeat_discovery_preserves_manual_disable_and_does_not_remove_absent_models 的预期契约
    assert binding.discovery_status == "disabled"
    # 核对 binding.is_active 满足 repeat_discovery_preserves_manual_disable_and_does_not_remove_absent_models 的预期契约
    assert not binding.is_active
    # 核对 absent.is_active 满足 repeat_discovery_preserves_manual_disable_and_does_not_remove_absent_models 的预期契约
    assert absent.is_active
    # 核对 binding.discovery_evidence 满足 repeat_discovery_preserves_manual_disable_and_does_not_remove_absent_models 的预期契约
    assert binding.discovery_evidence["kind"] == "remote_list"


# 验证 endpoint_change_requires_fresh_confirmation_even_after_positive_discovery 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_endpoint_change_requires_fresh_confirmation_even_after_positive_discovery():
    # 为 endpoint_change_requires_fresh_confirmation_even_after_positive_discovery 准备 (account, provider) 场景数据
    account, provider = identities()
    # 为 endpoint_change_requires_fresh_confirmation_even_after_positive_discovery 准备 binding 场景数据
    binding = NS(
        remote_model_id="astra",
        provider_model_id=4,
        endpoint_identity="old",
        is_active=True,
        is_manually_disabled=False,
    )
    # 为 endpoint_change_requires_fresh_confirmation_even_after_positive_discovery 准备 db 场景数据
    db = NS(
        get=AsyncMock(return_value=provider),
        scalars=AsyncMock(return_value=NS(all=lambda: [binding])),
        flush=AsyncMock(),
    )
    # 等待 record_account_discovery 完成 test_endpoint_change_requires_fresh_confirmation_even_after_positive_discovery 此阶段…
    await record_account_discovery(db, account, [NS(id=4, model_name="astra")], datetime(2026, 1, 1))
    # 核对 binding.is_active 满足 endpoint_change_requires_fresh_confirmation_even_after_positive_discovery 的预期契约
    assert not binding.is_active
    # 核对 binding.discovery_status 满足 endpoint_change_requires_fresh_confirmation_even_after_positive_discovery 的预期契约
    assert binding.discovery_status == "pending_review"


# 验证 weight_is_proportional_and_stable_separate_from_traffic_percentage 场景，使用独立测试输入和断言
def test_weight_is_proportional_and_stable_separate_from_traffic_percentage():
    # 为 weight_is_proportional_and_stable_separate_from_traffic_percentage 准备 wins 场景数据
    wins = sum(weighted_rank(str(i), "a", 3) < weighted_rank(str(i), "b", 1) for i in range(4000))
    # 核对 wins 满足 weight_is_proportional_and_stable_separate_from_traffic_percentage 的预期契约
    assert 2850 < wins < 3150
    # 核对 weighted_rank 满足 weight_is_proportional_and_stable_separate_from_traffic_percentage 的预期契约
    assert weighted_rank("same-request", "a", 3) == weighted_rank("same-request", "a", 3)


# 验证 platform_admin_cannot_write_enterprise_supply_even_with_wildcard 场景，使用独立测试输入和断言
def test_platform_admin_cannot_write_enterprise_supply_even_with_wildcard():
    # 为 platform_admin_cannot_write_enterprise_supply_even_with_wildcard 准备 user 场景数据
    user = NS(role="admin", enterprise_id=7, permissions=["*"])
    # 核对 _is_configuration_manager、user 满足 platform_admin_cannot_write_enterprise_supply_even_with_wildcard 的预期契约
    assert not _is_configuration_manager(user)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 platform_admin_cannot_write_enterprise_supply_even_with_wildcard 通过
    with pytest.raises(HTTPException) as error:
        # 调用 authorize_write 完成 test_platform_admin_cannot_write_enterprise_supply_even_with_wildcard 此阶段的边界操作
        authorize_write(user, 7)
    # 核对 error.value.status_code 满足 platform_admin_cannot_write_enterprise_supply_even_with_wildcard 的预期契约
    assert error.value.status_code == 403


# 验证 route_rejects_cross_enterprise_pool_before_any_mutation 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_route_rejects_cross_enterprise_pool_before_any_mutation():
    # 为 route_rejects_cross_enterprise_pool_before_any_mutation 准备 db 场景数据
    db = NS(
        scalars=AsyncMock(return_value=NS(all=lambda: [NS(id=4, enterprise_id=8, provider_id=3)])),
        add=lambda _: pytest.fail("must not write"),
    )
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 route_rejects_cross_enterprise_pool_before_any_mutation 通过
    with pytest.raises(ValueError, match="scope_mismatch"):
        # 等待 save_collection_route 完成 test_route_rejects_cross_enterprise_pool_before_any_mutation 此阶段的边界操作
        await save_collection_route(db, 7, 9, [{"pool_id": 4, "provider_id": 3}], 1)
