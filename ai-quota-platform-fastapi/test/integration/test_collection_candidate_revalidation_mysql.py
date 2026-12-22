"""Current revalidation retains revocation and transaction boundaries under real MySQL RR."""

# 装配 asyncio 依赖，使 test_collection_candidate_revalidation_mysql 使用标准接口完成其职责
import asyncio

# 装配 suppress 依赖，使 test_collection_candidate_revalidation_mysql 使用标准接口完成其职责
from contextlib import suppress

# 装配 UTC, datetime, timedelta 依赖，使 test_collection_candidate_revalidation_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 SimpleNamespace 依赖，使 test_collection_candidate_revalidation_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_collection_candidate_revalidation_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_collection_candidate_revalidation_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, select, text, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import EnterpriseAwareAsyncSession

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import get_current_enterprise_id, is_current_admin, set_enterprise_context

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    ConsumptionDisposition,
    UpstreamDispatchCommand,
    UpstreamDispatchError,
)

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection, ModelCollectionSource

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpUpstream

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import collection_candidates as candidates

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, AccountPoolMembership, Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture, policy_for


# 定义函数 database，封装此处处理步骤
@pytest.fixture
def database():
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as engine:
        # 向调用方逐项交付 engine
        yield engine


async def admitted_candidate(db, fixture):
    """Admission uses ordinary reads and creates no dispatch locks."""
    # 将 candidates.resolve_collection_candidates、db、fixture.c… 交还调用方，作为 admitted_candidate 的处理结果
    return (
        await candidates.resolve_collection_candidates(
            db, 7101, fixture.collections[0].id, policy_for(fixture), "openai_chat"
        )
    )[0]


# 验证 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mutation", ["source_removed", "membership_removed", "model_unavailable", "credential_generation"]
)
async def test_current_read_waits_then_rejects_committed_revocation_despite_old_rr_view(database, mutation):
    # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 fixture 场景数据
    fixture = collection_fixture(database)
    # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 task 场景数据
    task = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions(), sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as reader, sessions() as writer:
            # 核对 reader.scalar、text 满足 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 的预期契约
            assert await reader.scalar(text("SELECT @@transaction_isolation")) == "REPEATABLE-READ"
            # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 candidate 场景数据
            candidate = await admitted_candidate(reader, fixture)
            # Strong references deliberately retain pre-edit ORM state in the caller's identity map.
            account = await reader.get(ProviderAccount, candidate["provider_account_id"])
            # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 model 场景数据
            model = await reader.get(ProviderModel, candidate["provider_model_id"])
            # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 source 场景数据
            source = await reader.get(ModelCollectionSource, candidate["collection_source_id"])
            # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 connection_id 场景数据
            connection_id = await reader.scalar(text("SELECT CONNECTION_ID()"))
            # 依据 mutation 区分处理路径，保证 test_current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 只执行适用…
            if mutation == "source_removed":
                # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 statement 场景数据
                statement = delete(ModelCollectionSource).where(ModelCollectionSource.id == source.id)
            # 依据 mutation 区分处理路径，保证 test_current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 只执行适用…
            elif mutation == "membership_removed":
                # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 statement 场景数据
                statement = delete(AccountPoolMembership).where(
                    AccountPoolMembership.account_id == account.id,
                    AccountPoolMembership.pool_id == candidate["target_pool_id"],
                )
            # 依据 mutation 区分处理路径，保证 test_current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 只执行适用…
            elif mutation == "model_unavailable":
                # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 statement 场景数据
                statement = (
                    update(ProviderModel).where(ProviderModel.id == model.id).values(availability_status="missing")
                )
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 statement 场景数据
                statement = (
                    update(ProviderAccount)
                    .where(ProviderAccount.id == account.id)
                    .values(credential_generation=account.credential_generation + 1)
                )
            # The change remains uncommitted until a genuine InnoDB lock wait is observed.
            await writer.execute(statement)
            # 为 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 准备 task 场景数据
            task = asyncio.create_task(
                candidates.validate_frozen_collection_candidate(reader, 7101, fixture.collections[0].id, candidate)
            )
            # 把资源使用限定在 engine.connect(), asyncio.timeout(10) 内，退出时交还上下文管理器收尾
            async with engine.connect() as observer, asyncio.timeout(10):
                # 逐轮处理 observer.scalar、text、connection_id，使 test_current_read_waits_then_rejects_committed_revocation_d…
                while not await observer.scalar(
                    text(
                        "SELECT COUNT(*) FROM performance_schema.data_lock_waits w "
                        "JOIN performance_schema.threads t ON t.THREAD_ID=w.REQUESTING_THREAD_ID "
                        "WHERE t.PROCESSLIST_ID=:connection"
                    ),
                    {"connection": connection_id},
                ):
                    # 核对 task.done 满足 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 的预期契约
                    assert not task.done(), "validation returned before the revocation transaction resolved"
                    # 等待 asyncio.sleep 完成 test_current_read_waits_then_rejects_committed_revocation_despite_old_rr_view…
                    await asyncio.sleep(0.01)
            # 调用 writer.commit 执行其约定操作
            await writer.commit()
            # 核对 asyncio.wait_for、task 满足 current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 的预期契约
            assert await asyncio.wait_for(task, 10) is False
            # 调用 reader.rollback 执行其约定操作
            await reader.rollback()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 task、task.done 区分处理路径，保证 test_current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 只执行…
        if task is not None and not task.done():
            # 调用 task.cancel 完成 test_current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 此阶段的边界操作
            task.cancel()
            # 把资源使用限定在 suppress(asyncio.CancelledError) 内，退出时交还上下文管理器收尾
            with suppress(asyncio.CancelledError):
                # 求值 await task
                await task
        # 完成 engine.dispose 的资源收尾，避免 test_current_read_waits_then_rejects_committed_revocation_despite_old_rr_view 结束后继…
        await engine.dispose()


# 验证 current_validation_refreshes_retained_records_and_rechecks_after_transaction_boundary 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_current_validation_refreshes_retained_records_and_rechecks_after_transaction_boundary(database):
    # 为 current_validation_refreshes_retained_records_and_rechecks_after_transaction_boundary 准备 fixture 场景数据
    fixture = collection_fixture(database)
    # 为 current_validation_refreshes_retained_records_and_rechecks_after_transaction_boundary 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as reader:
            # 为 current_validation_refreshes_retained_records_and_rechecks_after_transaction_boundary 准备 candidate 场景数据
            candidate = await admitted_candidate(reader, fixture)
            # 为 current_validation_refreshes_retained_records_and_rechecks_after_transaction_boundary 准备 old_account 场景…
            old_account = await reader.get(ProviderAccount, candidate["provider_account_id"])
            # 为 current_validation_refreshes_retained_records_and_rechecks_after_transaction_boundary 准备 old_model 场景数据
            old_model = await reader.get(ProviderModel, candidate["provider_model_id"])
            # Ordinary capacity/display edits preserve source identity but must refresh retained ORM records.
            async with sessions.begin() as writer:
                # 等待 writer.execute 完成 test_current_validation_refreshes_retained_records_and_rechecks_after_transactio…
                await writer.execute(
                    update(ProviderAccount)
                    .where(ProviderAccount.id == old_account.id)
                    .values(max_concurrency=9, priority=2)
                )
                # 等待 writer.execute 完成 test_current_validation_refreshes_retained_records_and_rechecks_after_transactio…
                await writer.execute(
                    update(ProviderModel).where(ProviderModel.id == old_model.id).values(display_name="current display")
                )
            # Validation performs current reads with populate_existing, refreshing these strongly retained objects.
            assert await candidates.validate_frozen_collection_candidate(
                reader, 7101, fixture.collections[0].id, candidate
            )
            # 核对 old_account.max_concurrency、old_account.priority 满足 current_validation_refreshes_retained_records_and_…
            assert old_account.max_concurrency == 9 and old_account.priority == 2
            # 核对 old_model.display_name 满足 current_validation_refreshes_retained_records_and_rechecks_after_transaction…
            assert old_model.display_name == "current display"
            # 调用 reader.commit 执行其约定操作
            await reader.commit()
            # A new transaction on the same Session must revalidate after an earlier positive result.
            async with sessions.begin() as writer:
                # 等待 writer.execute 完成 test_current_validation_refreshes_retained_records_and_rechecks_after_transactio…
                await writer.execute(
                    update(ProviderAccount).where(ProviderAccount.id == old_account.id).values(manual_status="disabled")
                )
            # 核对 candidates.validate_frozen_collection_candidate、reader、fixture.c… 满足 current_validation_refreshes_reta…
            assert not await candidates.validate_frozen_collection_candidate(
                reader, 7101, fixture.collections[0].id, candidate
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_current_validation_refreshes_retained_records_and_rechecks_after_transaction_…
        await engine.dispose()


# 验证 old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_boundaries 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_boundaries(database):
    # 为 old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_boundaries 准备 fixture 场景数据
    fixture = collection_fixture(database)
    # 为 old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_boundaries 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_boundaries 准备 candidate 场景数据
            candidate = await admitted_candidate(db, fixture)
        # 为 old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_boundaries 准备 mutations 场景数据
        mutations = [
            (ModelCollection, fixture.collections[0].id, "status", "disabled"),
            (ModelCollectionSource, candidate["collection_source_id"], "status", "disabled"),
            (ProviderAccountModel, candidate["account_model_binding_id"], "is_manually_disabled", True),
            (ProviderAccount, candidate["provider_account_id"], "manual_status", "disabled"),
            (Provider, candidate["provider_id"], "status", "disabled"),
            (AccountPool, candidate["target_pool_id"], "status", "disabled"),
            (Provider, candidate["provider_id"], "adapter_config", {"protocols": ["anthropic_messages"]}),
            (ProviderAccount, candidate["provider_account_id"], "base_url", "http://127.0.0.1:18082/changed"),
        ]
        # 逐轮处理 mutations，使 test_old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_boundaries 按声明的范…
        for model_type, identity, field, revoked_value in mutations:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as reader:
                # 为 old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_boundaries 准备 retained 场景数据
                retained = await reader.get(model_type, identity)
                # 为 old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_boundaries 准备 original_value…
                original_value = getattr(retained, field)
                # Establish the RR view before a separate transaction publishes the revocation.
                await reader.scalar(select(ModelCollection.id).where(ModelCollection.id == fixture.collections[0].id))
                # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                async with sessions.begin() as writer:
                    # 等待 writer.execute 完成 test_old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_…
                    await writer.execute(
                        update(model_type).where(model_type.id == identity).values({field: revoked_value})
                    )
                # 核对 candidates.validate_frozen_collection_candidate、reader、fixture.c… 满足 old_view_rechecks_other_autho…
                assert not await candidates.validate_frozen_collection_candidate(
                    reader, 7101, fixture.collections[0].id, candidate
                ), (model_type.__name__, field)
                # 调用 reader.rollback 执行其约定操作
                await reader.rollback()
                # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                async with sessions.begin() as writer:
                    # 等待 writer.execute 完成 test_old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_…
                    await writer.execute(
                        update(model_type).where(model_type.id == identity).values({field: original_value})
                    )
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 candidates.validate_frozen_collection_candidate、db、fixture.colle… 满足 old_view_rechecks_other_authoriti…
            assert not await candidates.validate_frozen_collection_candidate(
                db, 7102, fixture.collections[0].id, candidate
            )
            # 核对 candidates.validate_frozen_collection_candidate、db、fixture.colle… 满足 old_view_rechecks_other_authoriti…
            assert not await candidates.validate_frozen_collection_candidate(
                db, 7101, fixture.collections[0].id, {**candidate, "provider_model_name": "different-remote"}
            )
            # 核对 candidates.validate_frozen_collection_candidate、db、fixture.colle… 满足 old_view_rechecks_other_authoriti…
            assert await candidates.validate_frozen_collection_candidate(db, 7101, fixture.collections[0].id, candidate)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_old_view_rechecks_other_authorities_and_cross_tenant_protocol_endpoint_bounda…
        await engine.dispose()


# 验证 transport_rejection_preserves_binding_error_precedence_without_credentials_or_send 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_transport_rejection_preserves_binding_error_precedence_without_credentials_or_send(database):
    # 为 transport_rejection_preserves_binding_error_precedence_without_credentials_or_send 准备 fixture 场景数据
    fixture = collection_fixture(database)
    # 为 transport_rejection_preserves_binding_error_precedence_without_credentials_or_send 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 为 transport_rejection_preserves_binding_error_precedence_without_credentials_or_send 准备 credentials 场景数据
    credentials = SimpleNamespace(material=AsyncMock(side_effect=AssertionError("credentials must not be read")))

    # 定义函数 unexpected_send，接收 request
    def unexpected_send(request):
        # 核对 unexpected_send 的调用或失败契约，防止仅返回成功而漏验副作用
        pytest.fail("revoked source reached upstream transport")

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as reader:
            # 为 transport_rejection_preserves_binding_error_precedence_without_credentials_or_send 准备 candidate 场景数据
            candidate = await admitted_candidate(reader, fixture)
        # 为 transport_rejection_preserves_binding_error_precedence_without_credentials_or_send 准备 command 场景数据
        command = UpstreamDispatchCommand(
            enterprise_id=7101,
            request_id="recheck-classification",
            attempt_no=1,
            provider_id=candidate["provider_id"],
            provider_scope_key="enterprise:7101",
            provider_account_id=candidate["provider_account_id"],
            account_scope_key="enterprise:7101",
            provider_model_id=candidate["provider_model_id"],
            served_collection_id=fixture.collections[0].id,
            valuation_model_id=fixture.collections[0].id,
            protocol="openai_chat",
            outbound_body={"model": candidate["provider_model_name"], "messages": []},
            upstream_idempotency_key="recheck-classification",
            deadline=datetime.now(UTC) + timedelta(minutes=5),
            source_snapshot={**candidate, "binding_endpoint_identity": candidate["endpoint_identity"]},
        )
        # Actual committed mutations exercise transport binding checks and source validation error precedence.
        cases = [
            ("active", "disabled", True, "collection_source_revoked"),
            ("active", "active", False, "attempt_binding_unavailable"),
            ("active", "disabled", False, "attempt_binding_unavailable"),
            ("disabled", "active", False, "attempt_binding_unavailable"),
        ]
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.MockTransport(u… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.MockTransport(unexpected_send)) as client:
            # 为 transport_rejection_preserves_binding_error_precedence_without_credentials_or_send 准备 adapter 场景数据
            adapter = ProductionHttpUpstream(sessions, credentials, client=client)
            # 逐轮处理 cases，使 test_transport_rejection_preserves_binding_error_precedence_without_credentials_or_send 按声明的…
            for collection_status, source_status, binding_active, expected in cases:
                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as writer:
                    # 等待 writer.execute 完成 test_transport_rejection_preserves_binding_error_precedence_without_credenti…
                    await writer.execute(
                        update(ModelCollection)
                        .where(ModelCollection.id == fixture.collections[0].id)
                        .values(status=collection_status)
                    )
                    # 等待 writer.execute 完成 test_transport_rejection_preserves_binding_error_precedence_without_credenti…
                    await writer.execute(
                        update(ModelCollectionSource)
                        .where(ModelCollectionSource.id == candidate["collection_source_id"])
                        .values(status=source_status)
                    )
                    # 等待 writer.execute 完成 test_transport_rejection_preserves_binding_error_precedence_without_credenti…
                    await writer.execute(
                        update(ProviderAccountModel)
                        .where(ProviderAccountModel.id == candidate["account_model_binding_id"])
                        .values(is_active=binding_active)
                    )
                    # 调用 writer.commit 执行其约定操作
                    await writer.commit()
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 transport_rejection_preserves_binding_error_precedence_without_credentials_o…
                with pytest.raises(UpstreamDispatchError) as caught:
                    # 等待 adapter._dispatch 完成 test_transport_rejection_preserves_binding_error_precedence_without_crede…
                    await adapter._dispatch(command)
                # 核对 caught.value.code、expected 满足 transport_rejection_preserves_binding_error_precedence_without_crede…
                assert caught.value.code == expected
                # 核对 caught.value.disposition、ConsumptionDisposition.CONFIRMED_NO_USA… 满足 transport_rejection_preserves…
                assert caught.value.disposition == ConsumptionDisposition.CONFIRMED_NO_USAGE
                # 核对 caught.value.retryable 满足 transport_rejection_preserves_binding_error_precedence_without_credentia…
                assert caught.value.retryable is True
                # 核对 transport_rejection_preserves_binding_error_precedence_without_credentials_or_send 的调用或失败契约，防止仅返回成…
                credentials.material.assert_not_awaited()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_transport_rejection_preserves_binding_error_precedence_without_credentials_or…
        await engine.dispose()


# 验证 transport_preserves_ambient_tenant_filter_with_real_scoped_session 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ambient_enterprise,admin,allowed",
    [(7102, False, False), (7101, False, True), (None, False, True), (7102, True, True)],
    ids=["mismatched-tenant", "matching-tenant", "background-none", "admin-context"],
)
async def test_transport_preserves_ambient_tenant_filter_with_real_scoped_session(
    database, ambient_enterprise, admin, allowed
):
    # 为 transport_preserves_ambient_tenant_filter_with_real_scoped_session 准备 fixture 场景数据
    fixture = collection_fixture(database)
    # 为 transport_preserves_ambient_tenant_filter_with_real_scoped_session 准备 (engine, sessions) 场景数据
    engine, sessions = async_database(database)
    # 为 transport_preserves_ambient_tenant_filter_with_real_scoped_session 准备 scoped_sessions 场景数据
    scoped_sessions = async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=False)
    # 为 transport_preserves_ambient_tenant_filter_with_real_scoped_session 准备 previous_context 场景数据
    previous_context = (get_current_enterprise_id(), is_current_admin())
    # 为 transport_preserves_ambient_tenant_filter_with_real_scoped_session 准备 credentials 场景数据
    credentials = SimpleNamespace(material=AsyncMock(return_value=object()))

    # 定义函数 unexpected_send，接收 request
    def unexpected_send(request):
        # 核对 unexpected_send 的调用或失败契约，防止仅返回成功而漏验副作用
        pytest.fail("ambient tenant rejection reached upstream transport")

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as reader:
            # 为 transport_preserves_ambient_tenant_filter_with_real_scoped_session 准备 candidate 场景数据
            candidate = await admitted_candidate(reader, fixture)
        # 为 transport_preserves_ambient_tenant_filter_with_real_scoped_session 准备 command 场景数据
        command = UpstreamDispatchCommand(
            enterprise_id=7101,
            request_id="ambient-tenant-recheck",
            attempt_no=1,
            provider_id=candidate["provider_id"],
            provider_scope_key="enterprise:7101",
            provider_account_id=candidate["provider_account_id"],
            account_scope_key="enterprise:7101",
            provider_model_id=candidate["provider_model_id"],
            served_collection_id=fixture.collections[0].id,
            valuation_model_id=fixture.collections[0].id,
            protocol="openai_chat",
            outbound_body={"model": candidate["provider_model_name"], "messages": []},
            upstream_idempotency_key="ambient-tenant-recheck",
            deadline=datetime.now(UTC) + timedelta(minutes=5),
            source_snapshot={**candidate, "binding_endpoint_identity": candidate["endpoint_identity"]},
        )
        # Use the production session subclass: plain AsyncSession cannot expose ambient execute filtering.
        set_enterprise_context(ambient_enterprise, is_admin=admin)
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.MockTransport(u… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.MockTransport(unexpected_send)) as client:
            # 为 transport_preserves_ambient_tenant_filter_with_real_scoped_session 准备 adapter 场景数据
            adapter = ProductionHttpUpstream(scoped_sessions, credentials, client=client)
            # 依据 allowed 区分处理路径，保证 test_transport_preserves_ambient_tenant_filter_with_real_scoped_session 只执行适用分支
            if allowed:
                # 为 transport_preserves_ambient_tenant_filter_with_real_scoped_session 准备 (provider, account, model, ma…
                provider, account, model, material, _ = await adapter._load_binding(command)
                # 核对 provider.enterprise_id、account.enterprise_id 满足 transport_preserves_ambient_tenant_filter_with_rea…
                assert provider.enterprise_id == account.enterprise_id == 7101
                # 核对 account.id、candidate 满足 transport_preserves_ambient_tenant_filter_with_real_scoped_session 的预期契约
                assert account.id == candidate["provider_account_id"]
                # 核对 model.id、candidate 满足 transport_preserves_ambient_tenant_filter_with_real_scoped_session 的预期契约
                assert model.id == candidate["provider_model_id"]
                # 核对 material、credentials.material.return_value 满足 transport_preserves_ambient_tenant_filter_with_real_…
                assert material is credentials.material.return_value
                # 核对 transport_preserves_ambient_tenant_filter_with_real_scoped_session 的调用或失败契约，防止仅返回成功而漏验副作用
                credentials.material.assert_awaited_once()
                # 核对 credentials.material.await_args.kwargs 满足 transport_preserves_ambient_tenant_filter_with_real_scop…
                assert credentials.material.await_args.kwargs["enterprise_id"] == 7101
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 transport_preserves_ambient_tenant_filter_with_real_scoped_session 通过
                with pytest.raises(UpstreamDispatchError) as caught:
                    # 等待 adapter._dispatch 完成 test_transport_preserves_ambient_tenant_filter_with_real_scoped_session 此…
                    await adapter._dispatch(command)
                # 核对 caught.value.code 满足 transport_preserves_ambient_tenant_filter_with_real_scoped_session 的预期契约
                assert caught.value.code == "attempt_binding_unavailable"
                # 核对 caught.value.disposition、ConsumptionDisposition.CONFIRMED_NO_USA… 满足 transport_preserves_ambient_t…
                assert caught.value.disposition == ConsumptionDisposition.CONFIRMED_NO_USAGE
                # 核对 transport_preserves_ambient_tenant_filter_with_real_scoped_session 的调用或失败契约，防止仅返回成功而漏验副作用
                credentials.material.assert_not_awaited()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 set_enterprise_context 完成 test_transport_preserves_ambient_tenant_filter_with_real_scoped_session 此阶段的边界操作
        set_enterprise_context(previous_context[0], is_admin=previous_context[1])
        # 完成 engine.dispose 的资源收尾，避免 test_transport_preserves_ambient_tenant_filter_with_real_scoped_session 结束后继续占用该资源
        await engine.dispose()
