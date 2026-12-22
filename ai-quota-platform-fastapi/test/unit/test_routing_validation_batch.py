"""Batched route writes reject cross-tenant references and preserve explicit finite targets."""

# 装配 NS 依赖，使 test_routing_validation_batch 使用标准接口完成其职责
from types import SimpleNamespace as NS

# 装配 AsyncMock 依赖，使 test_routing_validation_batch 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_routing_validation_batch 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import save_collection_route


# 验证 target_validation_reads_in_constant_number_of_queries 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize('count',[1,10,100])
async def test_target_validation_reads_in_constant_number_of_queries(count):
    # 按此处筛选与映射规则准备 pools，限定后续处理的数据范围
    pools=[NS(id=i+1,enterprise_id=7,provider_id=3) for i in range(count)]
    # 为 target_validation_reads_in_constant_number_of_queries 准备 db 场景数据
    db=NS(scalars=AsyncMock(side_effect=[NS(all=lambda:pools),NS(all=lambda:[])]),add=lambda row:None,flush=AsyncMock())
    # 为 target_validation_reads_in_constant_number_of_queries 准备 route 场景数据
    route=await save_collection_route(db,7,9,[{'pool_id':row.id,'provider_id':3} for row in pools],1)
    # 核对 db.scalars.await_count 满足 target_validation_reads_in_constant_number_of_queries 的预期契约
    assert db.scalars.await_count==2
    # 核对 count、len、route.targets 满足 target_validation_reads_in_constant_number_of_queries 的预期契约
    assert len(route.targets)==count
    # 核对 route.collection_id、route.enterprise_id 满足 target_validation_reads_in_constant_number_of_queries 的预期契约
    assert route.collection_id==9 and route.enterprise_id==7


# 验证 invalid_target_sets_fail_before_database_read 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize('targets,reason',[
    ([], 'targets_required'),
    ([{'pool_id':1,'provider_id':3}]*2,'target_duplicate'),
    ([{'pool_id':True,'provider_id':3}],'target_invalid'),
    ([{'pool_id':i+1,'provider_id':3} for i in range(101)],'targets_required'),
])
async def test_invalid_target_sets_fail_before_database_read(targets,reason):
    # 为 invalid_target_sets_fail_before_database_read 准备 db 场景数据
    db=NS(scalars=AsyncMock())
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_target_sets_fail_before_database_read 通过
    with pytest.raises(ValueError,match=reason):
        # 等待 save_collection_route 完成 test_invalid_target_sets_fail_before_database_read 此阶段的边界操作
        await save_collection_route(db,7,9,targets,1)
    # 核对 invalid_target_sets_fail_before_database_read 的调用或失败契约，防止仅返回成功而漏验副作用
    db.scalars.assert_not_awaited()


# 验证 explicit_provider_must_match_pool_provider 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_explicit_provider_must_match_pool_provider():
    # 为 explicit_provider_must_match_pool_provider 准备 db 场景数据
    db=NS(scalars=AsyncMock(return_value=NS(all=lambda:[NS(id=1,enterprise_id=7,provider_id=4)])))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 explicit_provider_must_match_pool_provider 通过
    with pytest.raises(ValueError,match='scope_mismatch'):
        # 等待 save_collection_route 完成 test_explicit_provider_must_match_pool_provider 此阶段的边界操作
        await save_collection_route(db,7,9,[{'pool_id':1,'provider_id':3}],1)
