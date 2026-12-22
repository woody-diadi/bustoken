"""Real MySQL target ownership validation and immutable collection route revisions."""

# 装配 pytest 依赖，使 test_routing_validation_batch_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event

# 复用真实实现 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import save_collection_route

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import collection_database, collection_fixture, async_database


# 验证 target_pairs_scope_and_batch_validation 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_target_pairs_scope_and_batch_validation():
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as engine:
        # 为 target_pairs_scope_and_batch_validation 准备 fixture 场景数据
        fixture=collection_fixture(engine,pools=20)
        # 为 target_pairs_scope_and_batch_validation 准备 (async_engine, sessions) 场景数据
        async_engine,sessions=async_database(engine)
        # 为 target_pairs_scope_and_batch_validation 准备 statements 场景数据
        statements=[]
        # 调用 event.listen 完成 test_target_pairs_scope_and_batch_validation 此阶段的边界操作
        event.listen(async_engine.sync_engine,'before_cursor_execute',lambda conn,cursor,sql,*args:statements.append(sql))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 按此处筛选与映射规则准备 targets，限定后续处理的数据范围
                targets=[{'pool_id':p.id,'provider_id':fixture.provider.id} for p in fixture.pools]
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 target_pairs_scope_and_batch_validation 通过
                with pytest.raises(ValueError,match='scope_mismatch'):
                    # 等待 save_collection_route 完成 test_target_pairs_scope_and_batch_validation 此阶段的边界操作
                    await save_collection_route(db,7102,fixture.collections[0].id,targets,7102)
                # 通过 statements.clear 维护 test_target_pairs_scope_and_batch_validation 的阶段集合，使后续成员处理基于最新状态
                statements.clear()
                # 为 target_pairs_scope_and_batch_validation 准备 route 场景数据
                route=await save_collection_route(db,7101,fixture.collections[0].id,targets,7101)
                # 核对 len、route.targets 满足 target_pairs_scope_and_batch_validation 的预期契约
                assert len(route.targets)==20
                # 核对 sum、sql.lstrip(…).upper(…).startswith、statements、sql.lstrip(…).u… 满足 target_pairs_scope_and_batch_…
                assert sum(sql.lstrip().upper().startswith('SELECT') for sql in statements)==2
                # 回滚事务，撤销尚未提交的数据库变更
                await db.rollback()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 async_engine.dispose 的资源收尾，避免 test_target_pairs_scope_and_batch_validation 结束后继续占用该资源
            await async_engine.dispose()
