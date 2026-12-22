"""Real MySQL JSON predicates and response lookup/index contracts."""

# 装配 UTC, datetime 依赖，使 test_response_cache_mysql 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 test_response_cache_mysql 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_response_cache_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_response_cache_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.cache_observation，避免在本模块复制其规则
from app.domains.accounting.cache_observation import cache_observation

# 复用真实实现 app.domains.accounting.cache_observation_sql，避免在本模块复制其规则
from app.domains.accounting.cache_observation_sql import cache_expressions

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用真实实现 app.domains.accounting.response_affinity，避免在本模块复制其规则
from app.domains.accounting.response_affinity import continuation_route

# 复用真实实现 app.domains.analytics.cache_api，避免在本模块复制其规则
from app.domains.analytics.cache_api import cache_window

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import request


# 定义异步函数 query_cache，接收 db
async def query_cache(db, **changes):
    # 为 query_cache 准备 kwargs 场景数据
    kwargs = dict(
        enterprise_id=1,
        start_at=datetime(2026, 1, 1, tzinfo=UTC),
        end_at=datetime(2026, 1, 8, tzinfo=UTC),
        access_key_id=None,
        provider_id=None,
        account_id=None,
        collection_id=None,
        target_pool_id=None,
        remote_model_id=None,
        department_id=None,
        project_id=None,
        request_id=None,
        protocol=None,
        model=None,
        status=None,
        observation=None,
        routing_reason=None,
        current_user=SimpleNamespace(role="finance_admin", enterprise_id=1, id=100),
        db=db,
    )
    # 通过 kwargs.update 维护 query_cache 的阶段集合，使后续成员处理基于最新状态
    kwargs.update(changes)
    # 保留 result 的实际执行结果，供 query_cache 核对行为
    result = await cache_window(request(), **kwargs)
    # 将 result.status_code、json.loads、result.body 交还调用方，作为 query_cache 的处理结果
    return result.status_code, json.loads(result.body)


# 验证 native_sql_matches_python_and_request_final_attempt_contract 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_native_sql_matches_python_and_request_final_attempt_contract(account_schema):
    # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 按查询约定提取 attempt，让后续逻辑区分空结果和实际记录
            attempt = (await db.execute(select(ProviderAttempt))).scalars().first()
            # 按查询约定提取 gateway，让后续逻辑区分空结果和实际记录
            gateway = (await db.execute(select(GatewayRequest))).scalars().first()
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 gateway.status 场景数据
            gateway.status = "accounted"
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 gateway.completed_at 场景数据
            gateway.completed_at = datetime(2026, 8, 7)
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 gateway.client_type 场景数据
            gateway.client_type = "openai_responses"
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 attempt.prepared_at 场景数据
            attempt.prepared_at = datetime(2026, 1, 2)
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 attempt.dispatch_started_at 场景数据
            attempt.dispatch_started_at = datetime(2026, 1, 2)
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 attempt.status 场景数据
            attempt.status = "succeeded"
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 attempt.status_code 场景数据
            attempt.status_code = 200
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 attempt.usage_quality 场景数据
            attempt.usage_quality = "exact"
            # 逐轮处理 此处限定的输入，使 test_native_sql_matches_python_and_request_final_attempt_contract 按声明的范围推进
            for protocol, usage in [
                ("openai_chat", {"prompt_tokens": 100, "prompt_tokens_details": {"cached_tokens": 40}}),
                ("openai_responses", {"input_tokens": 100, "input_tokens_details": {"cached_tokens": 0}}),
                (
                    "anthropic_messages",
                    {"input_tokens": 50, "cache_read_input_tokens": 40, "cache_creation_input_tokens": 10},
                ),
                ("openai_chat", {"prompt_tokens": 100}),
                ("openai_chat", {"prompt_tokens": 100, "prompt_tokens_details": {"cached_tokens": True}}),
                ("openai_chat", {"prompt_tokens": 100, "prompt_tokens_details": {"cached_tokens": None}}),
                ("openai_chat", {"prompt_tokens": 100, "prompt_cache_hit_tokens": 80, "prompt_cache_miss_tokens": 20}),
                ("openai_chat", {"prompt_tokens": 100, "prompt_cache_miss_tokens": 20}),
                ("openai_chat", {"prompt_tokens": 100, "prompt_cache_hit_tokens": 80, "prompt_cache_miss_tokens": 30}),
                ("openai_chat", {"prompt_tokens": 100, "prompt_cache_hit_tokens": True}),
                ("openai_chat", {"prompt_tokens": 100, "prompt_cache_miss_tokens": 101}),
                (
                    "openai_chat",
                    {
                        "prompt_tokens": 100,
                        "prompt_cache_hit_tokens": 80,
                        "prompt_tokens_details": {"cached_tokens": 20},
                    },
                ),
            ]:
                # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 snapshot 场景数据
                snapshot = {"protocol": protocol, "provider_usage": usage}
                # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 attempt.raw_usage_snapshot 场景数据
                attempt.raw_usage_snapshot = snapshot
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 (known, read, total) 场景数据
                known, read, total = cache_expressions(ProviderAttempt)
                # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 row 场景数据
                row = (await db.execute(select(known, read, total).where(ProviderAttempt.id == attempt.id))).one()
                # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 expected 场景数据
                expected = cache_observation(snapshot, quality="exact")
                # 核对 bool、row、expected 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
                assert bool(row[0]) == (expected["status"] == "known")
                # 依据 row 区分处理路径，保证 test_native_sql_matches_python_and_request_final_attempt_contract 只执行适用分支
                if row[0]:
                    # 核对 int、expected、row 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
                    assert [int(row[1]), int(row[2])] == [expected["cache_read_tokens"], expected["total_input_tokens"]]
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 attempt.raw_usage_snapshot 场景数据
            attempt.raw_usage_snapshot = {
                "protocol": "openai_responses",
                "provider_usage": {"input_tokens": 100, "input_tokens_details": {"cached_tokens": 40}},
            }
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 attempt.pricing_snapshot 场景数据
            attempt.pricing_snapshot = {
                **attempt.pricing_snapshot,
                "routing_diagnostic": {"reason": "affinity_retained"},
                "credential_identity": "opaque",
                "endpoint_identity": "endpoint",
                "upstream_model_name": "m",
            }
            # 保留 attempt.upstream_response_id 的实际执行结果，供 native_sql_matches_python_and_request_final_attempt_contract 核对…
            attempt.upstream_response_id = "resp_CASE"
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 attempt.remote_model_id 场景数据
            attempt.remote_model_id = " actual-remote "
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 (status, body) 场景数据
            status, body = await query_cache(db)
            # 核对 status 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert status == 200, body
            # 核对 body 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert body["data"]["read_ratio"] == 0.4 and body["data"]["request_summary"]["hit_ratio"] == 1
            # Filters use immutable actual-attempt identities, never the current pool membership
            # or a contradictory request-level pricing JSON model name.
            assert (await query_cache(db, collection_id=attempt.served_collection_id))[1]["data"]["attempts"] == 1
            # 核对 query_cache、db、attempt.served_collection_id 满足 native_sql_matches_python_and_request_final_attempt_con…
            assert (await query_cache(db, collection_id=attempt.served_collection_id + 999))[1]["data"]["attempts"] == 0
            # 核对 query_cache、db、attempt.target_pool_id 满足 native_sql_matches_python_and_request_final_attempt_contract …
            assert (await query_cache(db, target_pool_id=attempt.target_pool_id))[1]["data"]["attempts"] == 1
            # 核对 query_cache、db、attempt.target_pool_id 满足 native_sql_matches_python_and_request_final_attempt_contract …
            assert (await query_cache(db, target_pool_id=attempt.target_pool_id + 999))[1]["data"]["attempts"] == 0
            # 核对 query_cache、db 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert (await query_cache(db, remote_model_id=" actual-remote "))[1]["data"]["attempts"] == 1
            # 核对 query_cache、db 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert (await query_cache(db, remote_model_id="actual-remote"))[1]["data"]["attempts"] == 0
            # 核对 query_cache、db 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert (await query_cache(db, remote_model_id=" actual-REMOTE "))[1]["data"]["attempts"] == 0
            # 核对 query_cache、db 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert (await query_cache(db, model="m"))[1]["data"]["attempts"] == 0
            # 核对 query_cache、db 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert (await query_cache(db, observation="unknown"))[1]["data"]["attempts"] == 0
            # 核对 query_cache、db 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert (await query_cache(db, enterprise_id=2))[0] == 403
            # 核对 query_cache、db、SimpleNamespace 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert (await query_cache(db, current_user=SimpleNamespace(role="employee", enterprise_id=1, id=100)))[
                0
            ] == 403
            # 核对 query_cache、db、datetime、UTC 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert (await query_cache(db, start_at=datetime(2025, 1, 1, tzinfo=UTC)))[0] == 400
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 kwargs 场景数据
            kwargs = dict(enterprise_id=1, access_key_id=gateway.access_key_id, previous_response_id="resp_CASE")
            # 核对 attempt.account_id、continuation_route、db、kwargs 满足 native_sql_matches_python_and_request_final_attempt…
            assert (await continuation_route(db, **kwargs))["provider_account_id"] == attempt.account_id
            # 核对 continuation_route、db、kwargs 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert await continuation_route(db, **{**kwargs, "access_key_id": 999}) is None
            # 核对 continuation_route、db、kwargs 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert await continuation_route(db, **{**kwargs, "previous_response_id": "resp_case"}) is None
            # Add an unknown final attempt: older successful cached evidence cannot become logical-request hit.
            values = {
                col.key: getattr(attempt, col.key) for col in ProviderAttempt.__table__.columns if col.key != "id"
            }
            # 通过 values.update 维护 test_native_sql_matches_python_and_request_final_attempt_contract 的阶段集合，使后续成员处理基于最新状态
            values.update(
                attempt_no=attempt.attempt_no + 1,
                status="unknown_usage",
                raw_usage_snapshot=None,
                upstream_response_id=None,
                upstream_idempotency_key="cache-second-attempt",
            )
            # 通过 db.add 维护 test_native_sql_matches_python_and_request_final_attempt_contract 的阶段集合，使后续成员处理基于最新状态
            db.add(ProviderAttempt(**values))
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 native_sql_matches_python_and_request_final_attempt_contract 准备 (_, body) 场景数据
            _, body = await query_cache(db)
            # 核对 body 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert body["data"]["attempts"] == 2 and body["data"]["coverage_ratio"] == 0.5
            # 核对 body 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert body["data"]["request_summary"]["requests"] == 1
            # 核对 body 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert body["data"]["request_summary"]["known_requests"] == 0
            # 核对 body 满足 native_sql_matches_python_and_request_final_attempt_contract 的预期契约
            assert body["data"]["request_summary"]["hit_ratio"] is None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_native_sql_matches_python_and_request_final_attempt_contract 结束后继续占用该资源
        await engine.dispose()
