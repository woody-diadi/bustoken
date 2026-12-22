"""Production candidate and HTTP binding gates against an isolated real MySQL database."""

# 装配 UTC, datetime, timedelta 依赖，使 test_collection_gateway_dispatch_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 test_collection_gateway_dispatch_mysql 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_collection_gateway_dispatch_mysql 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_collection_gateway_dispatch_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_collection_gateway_dispatch_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_collection_gateway_dispatch_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Session

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import UpstreamDispatchCommand, UpstreamDispatchError, GatewayStateError

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpUpstream, endpoint_identity

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollectionSource

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import CredentialMaterial

# 复用真实实现 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import resolve_collection_candidates

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import collection_database, collection_fixture, policy_for, async_database


# 验证 real_production_selection_and_last_moment_dispatch_gate 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("revoke", ["source", "endpoint", "none"])
async def test_real_production_selection_and_last_moment_dispatch_gate(revoke):
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 为 real_production_selection_and_last_moment_dispatch_gate 准备 fixture 场景数据
        fixture = collection_fixture(database)
        # 为 real_production_selection_and_last_moment_dispatch_gate 准备 (engine, sessions) 场景数据
        engine, sessions = async_database(database)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 real_production_selection_and_last_moment_dispatch_gate 准备 candidates 场景数据
                candidates = await resolve_collection_candidates(
                    db, 7101, fixture.collections[0].id, policy_for(fixture), "openai_chat", "independent-request"
                )
            # 为 real_production_selection_and_last_moment_dispatch_gate 准备 snapshot 场景数据
            snapshot = {
                "candidates": candidates,
                "candidate_checksum": hashlib.sha256(
                    json.dumps(candidates, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
            }
            # 为 real_production_selection_and_last_moment_dispatch_gate 准备 lifecycle 场景数据
            lifecycle = SqlAlchemyGatewayLifecycle(sessions, redis=SimpleNamespace())
            # 为 real_production_selection_and_last_moment_dispatch_gate 准备 request 场景数据
            request = SimpleNamespace(
                enterprise_id=7101, request_id="dispatch-gate", routing_candidate_snapshot=snapshot
            )
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 real_production_selection_and_last_moment_dispatch_gate 准备 selected 场景数据
                selected = await lifecycle._select_candidate(db, request, 1)
            # 核对 fixture.accounts[索引].id、selected、fixture.accounts 满足 real_production_selection_and_last_moment_dispatc…
            assert selected["provider_account_id"] == fixture.accounts[0].id
            # 核对 selected 满足 real_production_selection_and_last_moment_dispatch_gate 的预期契约
            assert selected["provider_model_name"] == "astra"
            # 为 real_production_selection_and_last_moment_dispatch_gate 准备 calls 场景数据
            calls = []

            # 定义异步函数 transport，接收 request
            async def transport(request):
                # 通过 calls.append 维护 transport 的阶段集合，使后续成员处理基于最新状态
                calls.append(json.loads(request.content))
                # 将 httpx.Response 交还调用方，作为 transport 的处理结果
                return httpx.Response(
                    200,
                    json={
                        "id": "mock-response",
                        "model": "irrelevant-upstream-name",
                        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                        "usage": {
                            "prompt_tokens": 1000,
                            "completion_tokens": 10,
                            "prompt_tokens_details": {"cached_tokens": 800},
                        },
                    },
                )

            # 为 real_production_selection_and_last_moment_dispatch_gate 准备 credentials 场景数据
            credentials = SimpleNamespace(material=AsyncMock(return_value=CredentialMaterial(headers={}, query={})))
            # 为 real_production_selection_and_last_moment_dispatch_gate 准备 command 场景数据
            command = UpstreamDispatchCommand(
                enterprise_id=7101,
                request_id="dispatch-gate",
                attempt_no=1,
                provider_id=selected["provider_id"],
                provider_scope_key="enterprise:7101",
                provider_account_id=selected["provider_account_id"],
                account_scope_key="enterprise:7101",
                provider_model_id=selected["provider_model_id"],
                served_collection_id=fixture.collections[0].id,
                valuation_model_id=fixture.collections[0].id,
                protocol="openai_chat",
                outbound_body={"model": "astra", "messages": [{"role": "user", "content": "mock"}]},
                upstream_idempotency_key="dispatch-gate-1",
                deadline=datetime.now(UTC) + timedelta(seconds=30),
                endpoint_identity=endpoint_identity(fixture.provider.api_base_url, "openai_chat"),
                credential_identity="none",
                source_snapshot={**selected, "binding_endpoint_identity": selected["endpoint_identity"]},
            )
            # Another worker revokes after preparation but before the HTTP adapter reads credentials.
            if revoke != "none":
                # 将数据库操作限定在 Session(database) 的生命周期内，由上下文完成退出处理
                with Session(database) as db:
                    # 依据 revoke 区分处理路径，保证 test_real_production_selection_and_last_moment_dispatch_gate 只执行适用分支
                    if revoke == "source":
                        # 调用 db.execute 完成 test_real_production_selection_and_last_moment_dispatch_gate 此阶段的边界操作
                        db.execute(
                            update(ModelCollectionSource)
                            .where(ModelCollectionSource.id == selected["collection_source_id"])
                            .values(status="disabled")
                        )
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else:
                        # 调用 db.execute 完成 test_real_production_selection_and_last_moment_dispatch_gate 此阶段的边界操作
                        db.execute(
                            update(ProviderAccount)
                            .where(ProviderAccount.id == selected["provider_account_id"])
                            .values(base_url="http://127.0.0.1:18082/v1")
                        )
                    # 提交事务，使本次数据库变更生效
                    db.commit()
            # 把资源使用限定在 httpx.AsyncClient(transport=httpx.MockTransport(t… 内，退出时交还上下文管理器收尾
            async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
                # 为 real_production_selection_and_last_moment_dispatch_gate 准备 upstream 场景数据
                upstream = ProductionHttpUpstream(sessions, credentials, client=client)
                # 依据 revoke 区分处理路径，保证 test_real_production_selection_and_last_moment_dispatch_gate 只执行适用分支
                if revoke == "none":
                    # 为 real_production_selection_and_last_moment_dispatch_gate 准备 evidence 场景数据
                    evidence = await upstream.dispatch(command)
                    # 核对 evidence.status_code 满足 real_production_selection_and_last_moment_dispatch_gate 的预期契约
                    assert evidence.status_code == 200
                    # 核对 calls 满足 real_production_selection_and_last_moment_dispatch_gate 的预期契约
                    assert calls[0]["model"] == "astra"
                    # 核对 evidence.normalization.normalized_quantities.inpu… 满足 real_production_selection_and_last_momen…
                    assert evidence.normalization.normalized_quantities.input_tokens == 200
                    # 核对 evidence.normalization.normalized_quantities.cach… 满足 real_production_selection_and_last_momen…
                    assert evidence.normalization.normalized_quantities.cache_read_tokens == 800
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 核对此路径按约定抛出异常，避免把无错误返回误判为 real_production_selection_and_last_moment_dispatch_gate 通过
                    with pytest.raises(UpstreamDispatchError, match="collection_source_revoked"):
                        # 等待 upstream.dispatch 完成 test_real_production_selection_and_last_moment_dispatch_gate 此阶段的边界操作
                        await upstream.dispatch(command)
                    # 核对 calls 满足 real_production_selection_and_last_moment_dispatch_gate 的预期契约
                    assert not calls
                    # 核对 real_production_selection_and_last_moment_dispatch_gate 的调用或失败契约，防止仅返回成功而漏验副作用
                    credentials.material.assert_not_awaited()
                    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                    async with sessions() as db:
                        # 核对此路径按约定抛出异常，避免把无错误返回误判为 real_production_selection_and_last_moment_dispatch_gate 通过
                        with pytest.raises(GatewayStateError, match="no_schedulable_account"):
                            # 等待 lifecycle._select_candidate 完成 test_real_production_selection_and_last_moment_dispatch…
                            await lifecycle._select_candidate(db, request, 1)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_real_production_selection_and_last_moment_dispatch_gate 结束后继续占用该资源
            await engine.dispose()
