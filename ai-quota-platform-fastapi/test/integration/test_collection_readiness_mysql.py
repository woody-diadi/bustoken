"""CLI, workspace and simulation share explicit-source diagnostics on real MySQL."""

# 装配 json 依赖，使 test_collection_readiness_mysql 使用标准接口完成其职责
import json

# 装配 NS 依赖，使 test_collection_readiness_mysql 使用标准接口完成其职责
from types import SimpleNamespace as NS

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 装配 pytest 依赖，使 test_collection_readiness_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import update

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import CollectionAlias

# 复用真实实现 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import save_collection_route

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel

# 复用真实实现 app.domains.supply.routing_api，避免在本模块复制其规则
from app.domains.supply.routing_api import simulate

# 复用真实实现 app.domains.supply.workspace_readiness，避免在本模块复制其规则
from app.domains.supply.workspace_readiness import workspace_readiness

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture

# 复用真实实现 tools.audit_key_gateway_readiness，避免在本模块复制其规则
from tools.audit_key_gateway_readiness import _collection_readiness


# 验证 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree():
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as engine:
        # 为 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 准备 fixture 场景数据
        fixture = collection_fixture(engine)
        # 为 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 准备 (async_engine, sessions) 场景数据
        async_engine, sessions = async_database(engine)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 准备 collection 场景数据
                collection = fixture.collections[1]
                # 为 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 准备 route 场景数据
                route = await save_collection_route(
                    db,
                    7101,
                    collection.id,
                    [
                        {
                            "pool_id": fixture.pools[0].id,
                            "provider_id": fixture.provider.id,
                            "priority": 100,
                            "weight": 1,
                        }
                    ],
                    7101,
                )
                # 调用 db.add_all 完成 test_cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 此阶段的边界操作
                db.add_all(
                    [
                        CollectionAlias(
                            enterprise_id=7101,
                            collection_id=collection.id,
                            alias=name,
                            normalized_alias=name,
                            normalization_version="v1",
                            status=status,
                        )
                        for name, status in [("sol-active", "active"), ("sol-disabled", "disabled")]
                    ]
                )
                # 等待 db.execute 完成 test_cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 此阶段的边界操作
                await db.execute(
                    update(ProviderAccountModel)
                    .where(ProviderAccountModel.provider_account_id == fixture.accounts[1].id)
                    .values(is_manually_disabled=True)
                )
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 准备 report 场景数据
                report = await _collection_readiness(db, 7101)
                # 为 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 准备 row 场景数据
                row = next(item for item in report if item["collection_id"] == collection.id)
                # 为 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 准备 detail 场景数据
                detail = next(item for item in row["route_protocol_details"] if item["protocol"] == "openai_chat")
                # 核对 row 满足 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 的预期契约
                assert row["alias_count"] == 1
                # 核对 row 满足 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 的预期契约
                assert row["eligible_account_count"] == 1
                # 核对 row 满足 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 的预期契约
                assert not row["routing_conditions_evaluated"]
                # 核对 _collection_readiness、db 满足 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agre…
                assert await _collection_readiness(db, 7102) == []
                # 保留 result 的实际执行结果，供 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 核对行为
                result = await simulate(
                    Request({"type": "http", "method": "POST", "headers": []}),
                    {
                        "enterprise_id": 7101,
                        "collection_id": collection.id,
                        "request_id": "readiness",
                        "protocol": "openai_chat",
                        "model": "sol-active",
                    },
                    db,
                    NS(id=7101, role="enterprise_owner", enterprise_id=7101),
                )
                # 为 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 准备 simulation 场景数据
                simulation = json.loads(result.body)["data"]
                # 为 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 准备 workspace 场景数据
                workspace = await workspace_readiness(
                    db,
                    fixture.provider.id,
                    NS(
                        account_id=fixture.accounts[0].id,
                        enterprise_id=7101,
                        access_key_id=None,
                        model_names=["sol"],
                        requested_model="sol-active",
                        protocol="openai_chat",
                    ),
                )
                # 为 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 准备 workspace_detail 场景数据
                workspace_detail = next(
                    item for item in workspace["checks"][0]["route_diagnostics"] if item["route_id"] == route.id
                )
                # 核对 workspace_detail、simulation 满足 cli_workspace_simulation_candidates_exclusions_and_active_aliases_a…
                assert workspace_detail["candidates"] == simulation["candidates"]
                # 核对 workspace_detail、simulation、detail 满足 cli_workspace_simulation_candidates_exclusions_and_active_al…
                assert workspace_detail["exclusions"] == simulation["excluded"] == detail["exclusions"]
                # 核对 detail、key、candidate、simulation 满足 cli_workspace_simulation_candidates_exclusions_and_active_alias…
                assert detail["candidates"] == [
                    {key: candidate[key] for key in detail["candidates"][0]} for candidate in simulation["candidates"]
                ]
                # 核对 detail 满足 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 的预期契约
                assert detail["exclusions"][0]["reason"] == "account_model_manually_disabled"
                # 生成 serialized 的传输或持久化表示，保持边界上的数据形状明确
                serialized = json.dumps(report)
                # 核对 serialized 满足 cli_workspace_simulation_candidates_exclusions_and_active_aliases_agree 的预期契约
                assert "endpoint_identity" not in serialized and "base_url" not in serialized
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 async_engine.dispose 的资源收尾，避免 test_cli_workspace_simulation_candidates_exclusions_and_active_aliases_a…
            await async_engine.dispose()
