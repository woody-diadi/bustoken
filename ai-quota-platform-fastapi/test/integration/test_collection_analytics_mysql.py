"""Real MySQL report projection acceptance; independent of request ingestion/authentication.

A connection-local table copies the full release UsageRecord schema (MySQL LIKE does
not copy foreign keys). This isolates aggregation of already validated frozen facts;
it does not claim to create a second enterprise's entire billing dependency graph.
"""

# 装配 Decimal 依赖，使 test_collection_analytics_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_collection_analytics_mysql 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_collection_analytics_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 装配 pytest 依赖，使 test_collection_analytics_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord

# 复用真实实现 app.domains.analytics.api，避免在本模块复制其规则
from app.domains.analytics.api import analytics_breakdown

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# 验证 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate(settlement_schema):
    # 为 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.connect(), AsyncSession(bind=connection, expire_on_commit=Fa… 的生命周期内，由上下文完成退出处理
        async with engine.connect() as connection, AsyncSession(bind=connection,expire_on_commit=False) as db:
            # 为 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 准备 template 场景数据
            template = await db.scalar(select(UsageRecord).limit(1))
            # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
            values = {column.key:getattr(template,column.key) for column in UsageRecord.__table__.columns
                      if column.computed is None}
            # 等待 db.execute 完成 test_same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 此阶段的边界操作
            await db.execute(text('CREATE TEMPORARY TABLE report_usage LIKE usage_records'))
            # 等待 db.execute 完成 test_same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 此阶段的边界操作
            await db.execute(text('CREATE TEMPORARY TABLE usage_records LIKE report_usage'))
            # 等待 db.execute 完成 test_same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 此阶段的边界操作
            await db.execute(text('DROP TEMPORARY TABLE report_usage'))
            # 为 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 准备 records 场景数据
            records=[]
            # 逐轮处理 此处限定的输入，使 test_same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 按声明的范围推进
            for index, enterprise, collection, pool, amount in [(1,1,10001,3001,'1'),(2,1,10001,3002,'2'),(3,2,20001,6001,'7')]:
                # 通过 records.append 维护 test_same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 的阶段…
                records.append({**values,'id':90000+index,'enterprise_id':enterprise,
                    'request_id':f'aggregation-{index}','fact_key':str(index)*64,'provider_attempt_id':90000+index,
                    'requested_model_raw':'shared-alias',
                    'requested_collection_id':collection,'served_collection_id':collection,'valuation_model_id':collection,
                    'target_pool_id':pool,'quota_eq_amount':Decimal(amount),'request_count':1})
            # 等待 db.execute 完成 test_same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 此阶段的边界操作
            await db.execute(UsageRecord.__table__.insert(),records)
            # 为 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 准备 request 场景数据
            request=Request({'type':'http','method':'GET','path':'/api/v1/analytics/breakdown','headers':[]})
            # 为 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 准备 admin 场景数据
            admin=SimpleNamespace(id=1,role='admin',enterprise_id=None)
            # 定义异步函数 breakdown，接收 dimension, user, enterprise
            async def breakdown(dimension,user=admin,enterprise=None):
                # 保留 response 的实际执行结果，供 breakdown 核对行为
                response=await analytics_breakdown(request,dimension=dimension,enterprise_id=enterprise,
                    start_at=None,end_at=None,page=1,per_page=50,db=db,current_user=user)
                # 核对 response.status_code 满足 breakdown 的预期契约
                assert response.status_code==200
                # 将 json.loads、response.body 交还调用方，作为 breakdown 的处理结果
                return json.loads(response.body)['data']['items']
            # 为 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 准备 alias 场景数据
            alias=await breakdown('requested_model')
            # 核对 x、alias、Decimal 满足 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 的预期契约
            assert {(x['enterprise_id'],x['key'],x['requests'],Decimal(x['quota_eq_amount'])) for x in alias}=={
                (1,'shared-alias',2,Decimal('3')),(2,'shared-alias',1,Decimal('7'))}
            # 为 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 准备 collection 场景数据
            collection=await breakdown('collection')
            # 核对 x、collection 满足 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 的预期契约
            assert {(x['enterprise_id'],x['key'],x['requests']) for x in collection}=={(1,10001,2),(2,20001,1)}
            # 为 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 准备 pools 场景数据
            pools=await breakdown('account_pool')
            # 核对 x、pools 满足 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 的预期契约
            assert {(x['enterprise_id'],x['key']) for x in pools}=={(1,3001),(1,3002),(2,6001)}
            # 为 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 准备 owner 场景数据
            owner=SimpleNamespace(id=101,role='enterprise_owner',enterprise_id=1)
            # 核对 x、breakdown、owner 满足 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 的预期契约
            assert [x['enterprise_id'] for x in await breakdown('requested_model',owner)]==[1]
            # 为 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 准备 rejected 场景数据
            rejected=await analytics_breakdown(request,dimension='requested_model',enterprise_id=2,
                start_at=None,end_at=None,page=1,per_page=50,db=db,current_user=owner)
            # 核对 rejected.status_code 满足 same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 的预期契约
            assert rejected.status_code==403
            # 等待 db.execute 完成 test_same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 此阶段的边界操作
            await db.execute(text('DROP TEMPORARY TABLE usage_records'))
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_same_alias_breakdown_keeps_enterprises_and_frozen_target_pools_separate 结束后继续…
        await engine.dispose()
