"""Validated calendars and admission-local values cannot weaken restore boundaries."""

# 装配 deepcopy 依赖，使 test_pricing_materials 使用标准接口完成其职责
from copy import deepcopy

# 装配 timedelta 依赖，使 test_pricing_materials 使用标准接口完成其职责
from datetime import timedelta

# 装配 AsyncMock 依赖，使 test_pricing_materials 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_pricing_materials 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing

# 复用真实实现 app.domains.accounting.payg_schedule，避免在本模块复制其规则
from app.domains.accounting.payg_schedule import PaygSchedule

# 复用真实实现 app.domains.accounting.pricing_materials，避免在本模块复制其规则
from app.domains.accounting.pricing_materials import RequestPricingMaterials

# 复用真实实现 test.unit.test_service_tier_pricing，避免在本模块复制其规则
from test.unit.test_service_tier_pricing import AT, quote


# 验证 materials_require_one_session_transaction_tenant_and_instant 场景，使用独立测试输入和断言
async def test_materials_require_one_session_transaction_tenant_and_instant():
    # 将数据库操作限定在 AsyncSession() 的生命周期内，由上下文完成退出处理
    async with AsyncSession() as session:
        # 将数据库操作限定在 pytest.raises(ValueError, match='transaction') 的生命周期内，由上下文完成退出处理
        with pytest.raises(ValueError, match='transaction'):
            # 调用 RequestPricingMaterials 完成 test_materials_require_one_session_transaction_tenant_and_instant 此阶段的边界操作
            RequestPricingMaterials(session, 1, AT)
        # 将数据库操作限定在 session.begin() 的生命周期内，由上下文完成退出处理
        async with session.begin():
            # 为 materials_require_one_session_transaction_tenant_and_instant 准备 material 场景数据
            material = RequestPricingMaterials(session, 1, AT)
            # 为 materials_require_one_session_transaction_tenant_and_instant 准备 load 场景数据
            load = AsyncMock(return_value=object())
            # 核对 material.read、load 满足 materials_require_one_session_transaction_tenant_and_instant 的预期契约
            assert await material.read(('catalog', None), load) is await material.read(('catalog', None), load)
            # 核对 materials_require_one_session_transaction_tenant_and_instant 的调用或失败契约，防止仅返回成功而漏验副作用
            load.assert_awaited_once()
            # 逐轮处理 AT、timedelta，使 test_materials_require_one_session_transaction_tenant_and_instant 按声明的范围推进
            for owner, at in [(2, AT), (1, AT + timedelta(seconds=1))]:
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 materials_require_one_session_transaction_tenant_and_instant 通过
                with pytest.raises(ValueError, match='boundaries'):
                    # 调用 material.check 完成 test_materials_require_one_session_transaction_tenant_and_instant 此阶段的边界操作
                    material.check(session, owner, at)
            # 将数据库操作限定在 AsyncSession() 的生命周期内，由上下文完成退出处理
            async with AsyncSession() as other:
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 materials_require_one_session_transaction_tenant_and_instant 通过
                with pytest.raises(ValueError, match='boundaries'):
                    # 调用 material.check 完成 test_materials_require_one_session_transaction_tenant_and_instant 此阶段的边界操作
                    material.check(other, 1, AT)
        # 将数据库操作限定在 session.begin() 的生命周期内，由上下文完成退出处理
        async with session.begin():
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 materials_require_one_session_transaction_tenant_and_instant 通过
            with pytest.raises(ValueError, match='boundaries'):
                # 等待 material.read 完成 test_materials_require_one_session_transaction_tenant_and_instant 此阶段的边界操作
                await material.read(('catalog', None), load)


# 验证 private_validated_calendar_never_changes_persistent_format_or_trusts_mutation 场景，使用独立测试输入和断言
def test_private_validated_calendar_never_changes_persistent_format_or_trusts_mutation():
    # 为 private_validated_calendar_never_changes_persistent_format_or_trusts_mutation 准备 frozen 场景数据
    frozen = quote('default', '2', schedule={'models': [{
        'collection_id': 1, 'service_tier': 'default', 'default_multipliers': {'input_tokens': '2'}}]})
    # 为 private_validated_calendar_never_changes_persistent_format_or_trusts_mutation 准备 snapshot 场景数据
    snapshot = frozen.rule
    # 核对 snapshot._validated_schedule、snapshot._schedule_for_calculation 满足 private_validated_calendar_never_changes_pe…
    assert snapshot._schedule_for_calculation() is snapshot._validated_schedule
    # 为 private_validated_calendar_never_changes_persistent_format_or_trusts_mutation 准备 payload 场景数据
    payload = frozen.to_json()
    # 核对 payload 满足 private_validated_calendar_never_changes_persistent_format_or_trusts_mutation 的预期契约
    assert '_validated_schedule' not in payload['pricing_rule']
    # 核对 payload、FrozenAttemptPricing.from_json(…).to_json、FrozenAttemptP… 满足 private_validated_calendar_never_changes_…
    assert FrozenAttemptPricing.from_json(payload).to_json() == payload
    # 请求内共享的是深不可变日历，调用方不能污染后续计算。
    with pytest.raises(TypeError):
        # 为 private_validated_calendar_never_changes_persistent_format_or_trusts_mutation 准备 snapshot.payg_schedule['mo…
        snapshot.payg_schedule['models'][0]['default_multipliers']['input_tokens'] = '-1'
    # 展开输出是独立 JSON；编辑它不能影响已冻结的日历或下一次输出。
    changed = snapshot.to_json()
    # 为 private_validated_calendar_never_changes_persistent_format_or_trusts_mutation 准备 changed['payg_schedule']['mode…
    changed['payg_schedule']['models'][0]['default_multipliers']['input_tokens'] = '-1'
    # 核对 snapshot.to_json 满足 private_validated_calendar_never_changes_persistent_format_or_trusts_mutation 的预期契约
    assert snapshot.to_json()['payg_schedule']['models'][0]['default_multipliers']['input_tokens'] == '2'
    # 为 private_validated_calendar_never_changes_persistent_format_or_trusts_mutation 准备 damaged 场景数据
    damaged = deepcopy(payload)
    # 为 private_validated_calendar_never_changes_persistent_format_or_trusts_mutation 准备 damaged['pricing_rule']['payg_…
    damaged['pricing_rule']['payg_schedule']['models'][0]['default_multipliers']['input_tokens'] = '0'
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 private_validated_calendar_never_changes_persistent_format_or_trusts_mutation 通过
    with pytest.raises(ValueError):
        # 调用 FrozenAttemptPricing.from_json 完成 test_private_validated_calendar_never_changes_persistent_format_or_trust…
        FrozenAttemptPricing.from_json(damaged)


# 验证 sorted_interval_validation_keeps_half_open_and_nested_semantics 场景，使用独立测试输入和断言
@pytest.mark.parametrize('windows,invalid', [
    ([('08:00', '09:00'), ('09:00', '10:00')], False),
    ([('08:00', '12:00'), ('09:00', '10:00')], True),
    ([('09:00', '10:00'), ('08:00', '12:00')], True),
    ([('08:00', '10:00'), ('09:00', '11:00')], True),
])
def test_sorted_interval_validation_keeps_half_open_and_nested_semantics(windows, invalid):
    # 为 sorted_interval_validation_keeps_half_open_and_nested_semantics 准备 model 场景数据
    model = {'default_multipliers': {'input_tokens': '1'}, 'weekly': [
        {'label': str(i), 'weekdays': [1], 'start': start, 'end': end, 'multipliers': {'input_tokens': '1'}}
        for i, (start, end) in enumerate(windows)]}
    # 依据 invalid 区分处理路径，保证 test_sorted_interval_validation_keeps_half_open_and_nested_semantics 只执行适用分支
    if invalid:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 sorted_interval_validation_keeps_half_open_and_nested_semantics 通过
        with pytest.raises(ValueError, match='overlap'):
            # 调用 PaygSchedule.model_validate 完成 test_sorted_interval_validation_keeps_half_open_and_nested_semantics 此阶…
            PaygSchedule.model_validate({'models': [model]})
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 调用 PaygSchedule.model_validate 完成 test_sorted_interval_validation_keeps_half_open_and_nested_semantics 此阶段的边界…
        PaygSchedule.model_validate({'models': [model]})
