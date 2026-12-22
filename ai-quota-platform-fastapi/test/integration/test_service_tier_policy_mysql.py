"""Independent policy save races and audit rollback against a disposable MySQL schema."""

# 装配 asyncio 依赖，使 test_service_tier_policy_mysql 使用标准接口完成其职责
import asyncio

# 装配 SimpleNamespace 依赖，使 test_service_tier_policy_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_service_tier_policy_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_service_tier_policy_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.accounting.service_tier_policy，避免在本模块复制其规则
from app.domains.accounting.service_tier_policy import evaluate_policy, load_policy_snapshot, parse_client_tier

# 复用真实实现 app.domains.accounting.service_tier_policy_api，避免在本模块复制其规则
from app.domains.accounting.service_tier_policy_api import router

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema


# 为 service_tier_policy_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


# 验证 policy_asgi_racing_saves_audit_failure_and_frozen_revision 场景，使用独立测试输入和断言
async def test_policy_asgi_racing_saves_audit_failure_and_frozen_revision(account_schema, monkeypatch):
    # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_policy_asgi_racing_saves_audit_failure_and_frozen_revision 此阶段的边界操作
    app.include_router(router, prefix="/api/v1/management")
    # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 barrier 场景数据
    barrier = asyncio.Barrier(4)
    # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 racing 场景数据
    racing = True

    # 定义异步函数 database，封装此处处理步骤
    async def database():
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # Synchronize before row ownership, retaining production Enterprise FOR UPDATE semantics.
            if racing:
                # 等待 asyncio.wait_for 完成 database 此阶段的边界操作
                await asyncio.wait_for(barrier.wait(), 10)
            # 向调用方逐项交付 db
            yield db

    # 定义异步函数 actor，封装此处处理步骤
    async def actor():
        # 将 SimpleNamespace 交还调用方，作为 actor 的处理结果
        return SimpleNamespace(id=100, enterprise_id=1, is_admin=lambda: False, is_enterprise_owner=lambda: True)

    # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = actor
    # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 target 场景数据
    target = "/api/v1/management/service-tier-policy"
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
        ) as client:
            # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 payload 场景数据
            payload = {"expected_version": 0, "rules": [{"id": "r", "tier": "priority", "action": "filter"}]}
            # 保留 responses 的实际执行结果，供 policy_asgi_racing_saves_audit_failure_and_frozen_revision 核对行为
            responses = await asyncio.wait_for(
                asyncio.gather(*(client.put(target, json=payload) for _ in range(4))), 30
            )
            # 核对 sorted、response.status_code、responses 满足 policy_asgi_racing_saves_audit_failure_and_frozen_revision 的预…
            assert sorted(response.status_code for response in responses) == [200, 409, 409, 409]
            # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 racing 场景数据
            racing = False
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 company 场景数据
                company = await db.get(Enterprise, 1)
                # 核对 company.config 满足 policy_asgi_racing_saves_audit_failure_and_frozen_revision 的预期契约
                assert company.config["service_tier_policy"]["version"] == 1
                # 核对 db.scalar、select(…).select_from(…).where、AuditOutboxEvent.enterp… 满足 policy_asgi_racing_saves_audi…
                assert (
                    await db.scalar(
                        select(func.count()).select_from(AuditOutboxEvent).where(AuditOutboxEvent.enterprise_id == 1)
                    )
                    == 1
                )
                # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 frozen 场景数据
                frozen = await load_policy_snapshot(db, 1)
            # A failed audit must roll back the config update, preserving the current revision.
            with monkeypatch.context() as patch:
                # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 替换此处依赖，使测试输入和外部副作用可控
                patch.setattr(
                    "app.domains.accounting.service_tier_policy_api.AuditService.log",
                    AsyncMock(side_effect=RuntimeError("audit unavailable")),
                )
                # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 failed 场景数据
                failed = await client.put(target, json={"expected_version": 1, "rules": []})
                # 核对 failed.status_code 满足 policy_asgi_racing_saves_audit_failure_and_frozen_revision 的预期契约
                assert failed.status_code == 500
            # 核对 Await.json、client.get、target 满足 policy_asgi_racing_saves_audit_failure_and_frozen_revision 的预期契约
            assert (await client.get(target)).json()["data"]["version"] == 1
            # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 replacement 场景数据
            replacement = {"expected_version": 1, "rules": [{"id": "r", "tier": "priority", "action": "block"}]}
            # 核对 Await.status_code、client.put、target、replacement 满足 policy_asgi_racing_saves_audit_failure_and_frozen_r…
            assert (await client.put(target, json=replacement)).status_code == 200
            # A previously admitted snapshot cannot observe the successful subsequent edit.
            old_decision = evaluate_policy(
                frozen,
                parse_client_tier({"service_tier": "fast"}),
                user_id=100,
                account_type="apikey",
                outbound_model="deepseek-chat",
            )
            # 核对 old_decision.action、old_decision.policy_version 满足 policy_asgi_racing_saves_audit_failure_and_frozen_r…
            assert old_decision.action == "filter" and old_decision.policy_version == 1
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 policy_asgi_racing_saves_audit_failure_and_frozen_revision 准备 current 场景数据
                current = await load_policy_snapshot(db, 1)
                # 核对 current.version、current.rules[索引].action、current.rules 满足 policy_asgi_racing_saves_audit_failure_a…
                assert current.version == 2 and current.rules[0].action == "block"
                # 核对 db.scalar、select(…).select_from(…).where、AuditOutboxEvent.enterp… 满足 policy_asgi_racing_saves_audi…
                assert (
                    await db.scalar(
                        select(func.count()).select_from(AuditOutboxEvent).where(AuditOutboxEvent.enterprise_id == 1)
                    )
                    == 2
                )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_policy_asgi_racing_saves_audit_failure_and_frozen_revision 结束后继续占用该资源
        await engine.dispose()


# 验证 scope_validation_observes_committed_user_move_after_rr_snapshot 场景，使用独立测试输入和断言
async def test_scope_validation_observes_committed_user_move_after_rr_snapshot(account_schema):

    # 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
    from fastapi import HTTPException

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import update

    # 复用真实实现 app.domains.accounting.service_tier_policy，避免在本模块复制其规则
    from app.domains.accounting.service_tier_policy import PolicyRule

    # 复用真实实现 app.domains.accounting.service_tier_policy_api，避免在本模块复制其规则
    from app.domains.accounting.service_tier_policy_api import _validate_users

    # 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
    from app.domains.platform.models.user import User

    # 为 scope_validation_observes_committed_user_move_after_rr_snapshot 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 scope_validation_observes_committed_user_move_after_rr_snapshot 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as writer:
            # 为 scope_validation_observes_committed_user_move_after_rr_snapshot 准备 destination 场景数据
            destination = Enterprise(code="policy-move-target", name="Policy move target")
            # 通过 writer.add 维护 test_scope_validation_observes_committed_user_move_after_rr_snapshot 的阶段集合，使后续成员处理基于最新状态
            writer.add(destination)
            # 调用 writer.flush 执行其约定操作
            await writer.flush()
            # 为 scope_validation_observes_committed_user_move_after_rr_snapshot 准备 moved_user 场景数据
            moved_user = User(
                username="policy-moving-user", password_hash="fixture-only", role="employee", enterprise_id=1
            )
            # 通过 writer.add 维护 test_scope_validation_observes_committed_user_move_after_rr_snapshot 的阶段集合，使后续成员处理基于最新状态
            writer.add(moved_user)
            # 调用 writer.flush 执行其约定操作
            await writer.flush()
            # 为 scope_validation_observes_committed_user_move_after_rr_snapshot 准备 (destination_id, user_id) 场景数据
            destination_id, user_id = destination.id, moved_user.id
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as reader:
            # JWT/permission reads can establish RR before another administrator commits the transfer.
            assert await reader.scalar(select(User.enterprise_id).where(User.id == user_id)) == 1
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as writer:
                # 等待 writer.execute 完成 test_scope_validation_observes_committed_user_move_after_rr_snapshot 此阶段的边界操作
                await writer.execute(update(User).where(User.id == user_id).values(enterprise_id=destination_id))
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 scope_validation_observes_committed_user_move_after_rr_snapshot 通过
            with pytest.raises(HTTPException) as failure:
                # 等待 _validate_users 完成 test_scope_validation_observes_committed_user_move_after_rr_snapshot 此阶段的边界操作
                await _validate_users(reader, 1, [PolicyRule(id="r", tier="all", action="pass", user_ids=(user_id,))])
            # 核对 failure.value.detail 满足 scope_validation_observes_committed_user_move_after_rr_snapshot 的预期契约
            assert failure.value.detail == "policy_user_scope_invalid"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_scope_validation_observes_committed_user_move_after_rr_snapshot 结束后继续占用该资源
        await engine.dispose()
