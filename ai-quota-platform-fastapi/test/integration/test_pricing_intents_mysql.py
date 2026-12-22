"""Tenant independence and bootstrap ordering on guarded disposable MySQL."""

# 装配 asyncio 依赖，使 test_pricing_intents_mysql 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime 依赖，使 test_pricing_intents_mysql 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 time 依赖，使 test_pricing_intents_mysql 使用标准接口完成其职责
import time

# 装配 pytest 依赖，使 test_pricing_intents_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.pricing_lock，避免在本模块复制其规则
from app.domains.accounting.pricing_lock import lock_pricing_configuration

# 复用真实实现 app.domains.accounting.pricing_service，避免在本模块复制其规则
from app.domains.accounting.pricing_service import GovernancePricingAdminService

# 复用真实实现 app.domains.accounting.valuation_models，避免在本模块复制其规则
from app.domains.accounting.valuation_models import QuotaEqValuationPolicy

# 复用真实实现 app.domains.accounting.valuation_service，避免在本模块复制其规则
from app.domains.accounting.valuation_service import QuotaEqValuationService

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.supply.workspace_pricing，避免在本模块复制其规则
from app.domains.supply.workspace_pricing import publish_pricing

# 复用真实实现 app.domains.supply.workspace_schemas，避免在本模块复制其规则
from app.domains.supply.workspace_schemas import WorkspacePricingInput

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema

# 复用真实实现 test.support.payg，避免在本模块复制其规则
from test.support.payg import publish_fixture_payg


# 为 pricing_intents_mysql 准备 pytestmark 场景数据
pytestmark = pytest.mark.integration


# 定义异步函数 setup_tenants，接收 sessions, frozen
async def setup_tenants(sessions, *, frozen=True):
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 通过 db.add 维护 setup_tenants 的阶段集合，使后续成员处理基于最新状态
        db.add(Enterprise(id=99001, code="pricing-other", name="Pricing other"))
        # 依据 frozen 区分处理路径，保证 setup_tenants 只执行适用分支
        if frozen:
            # 等待 publish_fixture_payg 完成 setup_tenants 此阶段的边界操作
            await publish_fixture_payg(db)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 db.execute 完成 setup_tenants 此阶段的边界操作
            await db.execute(update(QuotaEqValuationPolicy).values(locked_at=None, locked_reason=None))


# 验证 tenant_writes_allow_other_tenant_and_central_change_excludes_admission 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission(account_schema):
    # 为 tenant_writes_allow_other_tenant_and_central_change_excludes_admission 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 tenant_writes_allow_other_tenant_and_central_change_excludes_admission 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 tenant_writes_allow_other_tenant_and_central_change_excludes_admission 准备 tasks 场景数据
    tasks = []
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 setup_tenants 完成 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 此阶段的边界操作
        await setup_tenants(sessions)

        # 定义异步函数 enter，接收 owner, intent
        async def enter(owner, intent="admission"):
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 将 lock_pricing_configuration、db、owner、intent 交还调用方，作为 enter 的处理结果
                return await lock_pricing_configuration(db, owner, intent=intent)

        # 逐轮处理 此处限定的输入，使 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 按声明的范围推进
        for intent in ("draft", "publish"):
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as holder:
                # 等待 lock_pricing_configuration 完成 test_tenant_writes_allow_other_tenant_and_central_change_excludes_ad…
                await lock_pricing_configuration(holder, 1, intent=intent)
                # 为 start 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                start = time.perf_counter()
                # 等待 asyncio.wait_for 完成 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 此阶…
                await asyncio.wait_for(enter(99001), 3)
                # 等待 asyncio.wait_for 完成 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 此阶…
                await asyncio.wait_for(enter(99001, "draft"), 3)
                # 通过 print 交付 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 的输出，使调用方或后续步骤…
                print(f"pricing-lock {intent}: independent tenant read+write {(time.perf_counter()-start)*1000:.2f}ms")
                # 为 tenant_writes_allow_other_tenant_and_central_change_excludes_admission 准备 same 场景数据
                same = asyncio.create_task(enter(1))
                # 通过 tasks.append 维护 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 的阶段集合，…
                tasks.append(same)
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 tenant_writes_allow_other_tenant_and_central_change_excludes_admission 通过
                with pytest.raises(TimeoutError):
                    # 等待 asyncio.wait_for 完成 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admissio…
                    await asyncio.wait_for(asyncio.shield(same), .15)
            # 等待 asyncio.wait_for 完成 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 此阶段的边界…
            await asyncio.wait_for(same, 3)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as central:
            # 等待 QuotaEqValuationService(…).policy 完成 test_tenant_writes_allow_other_tenant_and_central_change_excludes…
            await QuotaEqValuationService(central).policy(lock=True, current=True)
            # 按此处筛选与映射规则准备 readers，限定后续处理的数据范围
            readers = [asyncio.create_task(enter(owner)) for owner in (1, 99001)]
            # 通过 tasks.extend 维护 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 的阶段集合，使后续成…
            tasks.extend(readers)
            # 逐轮处理 readers，使 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 按声明的范围推进
            for reader in readers:
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 tenant_writes_allow_other_tenant_and_central_change_excludes_admission 通过
                with pytest.raises(TimeoutError):
                    # 等待 asyncio.wait_for 完成 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admissio…
                    await asyncio.wait_for(asyncio.shield(reader), .15)
        # 等待 asyncio.wait_for 完成 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 此阶段的边界操作
        await asyncio.wait_for(asyncio.gather(*readers), 3)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 逐轮处理 tasks，使 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 按声明的范围推进
        for task in tasks:
            # 依据 task.done 区分处理路径，保证 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 只执行适用分支
            if not task.done():
                # 调用 task.cancel 完成 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 此阶段的边界操作
                task.cancel()
        # 等待 asyncio.gather 完成 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 此阶段的边界操作
        await asyncio.gather(*tasks, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_tenant_writes_allow_other_tenant_and_central_change_excludes_admission 结束后继续占…
        await engine.dispose()


# 验证 simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic(account_schema):
    # 为 simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 setup_tenants 完成 test_simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 此阶段的边界操作
        await setup_tenants(sessions, frozen=False)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 准备 original 场景数据
            original = await db.scalar(select(QuotaEqValuationPolicy.version))
        # 为 simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 准备 ready 场景数据
        ready = asyncio.Event()
        # 为 simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 准备 arrived 场景数据
        arrived = 0

        # 定义异步函数 freeze，接收 owner
        async def freeze(owner):
            # 复用并允许修改外层函数的状态 arrived
            nonlocal arrived
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # Both callers pin the unfrozen policy in an old RR view.
                assert await db.scalar(select(QuotaEqValuationPolicy.locked_at)) is None
                # 推进 arrived 的累计状态，让后续判定包含本轮处理结果
                arrived += 1
                # 依据 arrived 区分处理路径，保证 freeze 只执行适用分支
                if arrived == 2:
                    # 调用 ready.set 完成 freeze 此阶段的边界操作
                    ready.set()
                # 等待 ready.wait 完成 freeze 此阶段的边界操作
                await ready.wait()
                # 为 freeze 准备 at 场景数据
                at = await lock_pricing_configuration(db, owner, intent="publish")
                # 等待 QuotaEqValuationService(…).lock_policy 完成 freeze 此阶段的边界操作
                await QuotaEqValuationService(db).lock_policy(reason="test-first", at=at)

        # 等待 asyncio.wait_for 完成 test_simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 此阶段的边界操作
        await asyncio.wait_for(asyncio.gather(freeze(1), freeze(99001)), 5)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 准备 policy 场景数据
            policy = await QuotaEqValuationService(db).policy()
            # 核对 policy.locked_at、policy.version、original 满足 simultaneous_first_freeze_has_no_upgrade_deadlock_and_roll…
            assert policy.locked_at is not None and policy.version == original + 1
            # 核对 policy.locked_reason 满足 simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 的预期契约
            assert policy.locked_reason == "test-first"
            # 等待 db.execute 完成 test_simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 此阶段的边界操作
            await db.execute(update(QuotaEqValuationPolicy).values(locked_at=None, locked_reason=None))
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 通过
        with pytest.raises(RuntimeError, match="rollback"):
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 准备 at 场景数据
                at = await lock_pricing_configuration(db, 1, intent="publish")
                # 等待 QuotaEqValuationService(…).lock_policy 完成 test_simultaneous_first_freeze_has_no_upgrade_deadlock_a…
                await QuotaEqValuationService(db).lock_policy(reason="rolled-back", at=at)
                # 终止 test_simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("rollback")
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对 db.scalar、select、QuotaEqValuationPolicy.locked_at 满足 simultaneous_first_freeze_has_no_upgrade_deadlock…
            assert await db.scalar(select(QuotaEqValuationPolicy.locked_at)) is None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_simultaneous_first_freeze_has_no_upgrade_deadlock_and_rollback_is_atomic 结束后继…
        await engine.dispose()


# 验证 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared(account_schema):
    # 为 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 准备 state 场景数据
    state = {"provider": {"id": 1001, "enterprise_id": 1}}
    # 为 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 准备 payload 场景数据
    payload = {"provider_id": 1001, "scope_type": "provider_default", "tier_pricing": {"fast_multiplier": "3"}}
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 publish_fixture_payg 完成 test_workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_sha…
            await publish_fixture_payg(db)
            # 为 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 准备 service 场景数据
            service = GovernancePricingAdminService(db)
            # 为 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 准备 rule 场景数据
            rule = await service.create_draft(enterprise_id=1, payload=payload, user_id=100)
            # 等待 service.publish 完成 test_workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 此…
            await service.publish(rule, publisher_user_id=100, published_at=datetime.now(UTC))
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            with pytest.raises(ApiBoundaryError) as missing_tiers:
                await publish_pricing(db, state, WorkspacePricingInput(), None, 100, datetime.now(UTC))
            assert missing_tiers.value.code == "provider_tier_pricing_required"
            reviewed = WorkspacePricingInput(upstream_billing_multiplier="2", tier_pricing=payload["tier_pricing"])
            retained_id = await publish_pricing(db, state, reviewed, None, 100, datetime.now(UTC))
            # 为 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 准备 retained 场景数据
            retained = await GovernancePricingAdminService(db).rule_for_enterprise(retained_id, enterprise_id=1)
            # 核对 retained.tier_pricing 满足 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared …
            assert retained.tier_pricing["fast_multiplier"] == "3"
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 准备 cleared_id 场景数据
            cleared_id = await publish_pricing(db, state, WorkspacePricingInput(tier_pricing={}), None, 100, datetime.now(UTC))
            # 为 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 准备 cleared 场景数据
            cleared = await GovernancePricingAdminService(db).rule_for_enterprise(cleared_id, enterprise_id=1)
            # 核对 cleared.tier_pricing 满足 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 的…
            assert cleared.tier_pricing == {}
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 通过
            with pytest.raises(ApiBoundaryError) as denied:
                # 等待 publish_pricing 完成 test_workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shar…
                await publish_pricing(db, state, WorkspacePricingInput(tier_pricing={"fast_multiplier": "3"}), 3101, 100, datetime.now(UTC))
            # 核对 denied.value.code 满足 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 的预期契约
            assert denied.value.code == "payg_account_tier_pricing_forbidden"

        # 定义异步函数 create，封装此处处理步骤
        async def create():
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 create 准备 row 场景数据
                row = await GovernancePricingAdminService(db).create_draft(enterprise_id=1, payload=payload, user_id=100)
                # 将 row.version_no 交还调用方，作为 create 的处理结果
                return row.version_no
        # 为 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 准备 versions 场景数据
        versions = await asyncio.wait_for(asyncio.gather(create(), create()), 5)
        # 核对 abs、versions 满足 workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared 的预期契约
        assert abs(versions[0] - versions[1]) == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_workspace_preserves_or_explicitly_clears_tiers_and_draft_versions_are_shared …
        await engine.dispose()


# 验证 first_freeze_prevents_a_waiting_base_currency_change 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_first_freeze_prevents_a_waiting_base_currency_change(account_schema):

    # 复用真实实现 app.domains.accounting.valuation_service，避免在本模块复制其规则
    from app.domains.accounting.valuation_service import ValuationConfigurationError

    # 为 first_freeze_prevents_a_waiting_base_currency_change 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 first_freeze_prevents_a_waiting_base_currency_change 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 first_freeze_prevents_a_waiting_base_currency_change 准备 task 场景数据
    task = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 setup_tenants 完成 test_first_freeze_prevents_a_waiting_base_currency_change 此阶段的边界操作
        await setup_tenants(sessions, frozen=False)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as publisher:
            # 为 first_freeze_prevents_a_waiting_base_currency_change 准备 at 场景数据
            at = await lock_pricing_configuration(publisher, 1, intent="publish")
            # 为 first_freeze_prevents_a_waiting_base_currency_change 准备 policy 场景数据
            policy = await QuotaEqValuationService(publisher).policy(current=True)
            # 为 first_freeze_prevents_a_waiting_base_currency_change 准备 old_currency 场景数据
            old_currency = policy.quota_eq_currency

            # 定义异步函数 change_currency，封装此处处理步骤
            async def change_currency():
                # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                async with sessions.begin() as db:
                    # 将 QuotaEqValuationService(…).update_policy、QuotaEqValua… 交还调用方，作为 change_currency 的处理结果
                    return await QuotaEqValuationService(db).update_policy(
                        quota_eq_currency="USD" if old_currency == "CNY" else "CNY", user_id=100)

            # 为 first_freeze_prevents_a_waiting_base_currency_change 准备 task 场景数据
            task = asyncio.create_task(change_currency())
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 first_freeze_prevents_a_waiting_base_currency_change 通过
            with pytest.raises(TimeoutError):
                # 等待 asyncio.wait_for 完成 test_first_freeze_prevents_a_waiting_base_currency_change 此阶段的边界操作
                await asyncio.wait_for(asyncio.shield(task), .15)
            # 等待 QuotaEqValuationService(…).lock_policy 完成 test_first_freeze_prevents_a_waiting_base_currency_change 此阶…
            await QuotaEqValuationService(publisher).lock_policy(reason="first-publication", at=at)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 first_freeze_prevents_a_waiting_base_currency_change 通过
        with pytest.raises(ValuationConfigurationError) as rejected:
            # 等待 asyncio.wait_for 完成 test_first_freeze_prevents_a_waiting_base_currency_change 此阶段的边界操作
            await asyncio.wait_for(task, 3)
        # 核对 rejected.value.code 满足 first_freeze_prevents_a_waiting_base_currency_change 的预期契约
        assert rejected.value.code == "quota_eq_valuation_policy_locked"
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对 Await.quota_eq_currency、old_currency、QuotaEqValuationService(…).… 满足 first_freeze_prevents_a_waiting_b…
            assert (await QuotaEqValuationService(db).policy()).quota_eq_currency == old_currency
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 task、task.done 区分处理路径，保证 test_first_freeze_prevents_a_waiting_base_currency_change 只执行适用分支
        if task is not None and not task.done():
            # 调用 task.cancel 完成 test_first_freeze_prevents_a_waiting_base_currency_change 此阶段的边界操作
            task.cancel()
            # 等待 asyncio.gather 完成 test_first_freeze_prevents_a_waiting_base_currency_change 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_first_freeze_prevents_a_waiting_base_currency_change 结束后继续占用该资源
        await engine.dispose()


# 验证 two_real_first_catalog_publications_freeze_once 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_two_real_first_catalog_publications_freeze_once(account_schema):

    # 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
    from app.domains.accounting.model_prices import ModelPriceService, PriceImport, PriceImportTarget

    # 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
    from app.domains.accounting.rate_models import ModelCollection

    # 为 two_real_first_catalog_publications_freeze_once 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 two_real_first_catalog_publications_freeze_once 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 setup_tenants 完成 test_two_real_first_catalog_publications_freeze_once 此阶段的边界操作
        await setup_tenants(sessions, frozen=False)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # Each enterprise owns its independent collection; no platform profile publication exists.
            db.add(ModelCollection(enterprise_id=99001, code="deepseek-chat", display_name="Other tenant model", status="draft"))
        # 为 two_real_first_catalog_publications_freeze_once 准备 drafts 场景数据
        drafts = {}
        # 逐轮处理 此处限定的输入，使 test_two_real_first_catalog_publications_freeze_once 按声明的范围推进
        for owner in (1, 99001):
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 保留 result 的实际执行结果，供 two_real_first_catalog_publications_freeze_once 核对行为
                result = await ModelPriceService(db).import_prices(owner, PriceImport.model_validate({
                    "preview": False,
                    "expected_target": PriceImportTarget.from_catalog(await ModelPriceService(db).current(owner)),
                    "document": {"format_version": 1, "models": [{
                        "model": "deepseek-chat", "currency": "CNY", "prices": {
                            "input_tokens": {"price": "1", "unit_size": "1000000"},
                            "output_tokens": {"price": "2", "unit_size": "1000000"}}}]}}))
                # 为 two_real_first_catalog_publications_freeze_once 准备 drafts[owner] 场景数据
                drafts[owner] = result["catalog_id"]
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 two_real_first_catalog_publications_freeze_once 准备 original 场景数据
            original = await db.scalar(select(QuotaEqValuationPolicy.version))
        # 定义异步函数 publish，接收 owner
        async def publish(owner):
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 publish 准备 row 场景数据
                row = await ModelPriceService(db).publish(owner, drafts[owner], 100)
                # 将 row.status、row.quota_eq_currency 交还调用方，作为 publish 的处理结果
                return row.status, row.quota_eq_currency
        # 保留 results 的实际执行结果，供 two_real_first_catalog_publications_freeze_once 核对行为
        results = await asyncio.wait_for(asyncio.gather(publish(1), publish(99001)), 5)
        # 核对 results 满足 two_real_first_catalog_publications_freeze_once 的预期契约
        assert results == [("published", "CNY"), ("published", "CNY")]
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 two_real_first_catalog_publications_freeze_once 准备 policy 场景数据
            policy = await QuotaEqValuationService(db).policy()
            # 核对 policy.version、policy.locked_at、original 满足 two_real_first_catalog_publications_freeze_once 的预期契约
            assert policy.version == original + 1 and policy.locked_at is not None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_two_real_first_catalog_publications_freeze_once 结束后继续占用该资源
        await engine.dispose()


# 验证 base_change_sees_rate_published_after_its_rr_snapshot 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_base_change_sees_rate_published_after_its_rr_snapshot(account_schema):

    # 复用真实实现 app.domains.accounting.valuation_models，避免在本模块复制其规则
    from app.domains.accounting.valuation_models import QuotaEqConversionRateVersion

    # 复用真实实现 app.domains.accounting.valuation_service，避免在本模块复制其规则
    from app.domains.accounting.valuation_service import ValuationConfigurationError

    # 为 base_change_sees_rate_published_after_its_rr_snapshot 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 base_change_sees_rate_published_after_its_rr_snapshot 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 setup_tenants 完成 test_base_change_sees_rate_published_after_its_rr_snapshot 此阶段的边界操作
        await setup_tenants(sessions, frozen=False)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as stale:
            # 核对 stale.scalar、select(…).limit、select、QuotaEqConversionRateVersion… 满足 base_change_sees_rate_published_a…
            assert await stale.scalar(select(QuotaEqConversionRateVersion.id).limit(1)) is None
            # 为 base_change_sees_rate_published_after_its_rr_snapshot 准备 policy 场景数据
            policy = await QuotaEqValuationService(stale).policy()
            # 为 base_change_sees_rate_published_after_its_rr_snapshot 准备 other_currency 场景数据
            other_currency = "USD" if policy.quota_eq_currency == "CNY" else "CNY"
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as writer:
                # 等待 QuotaEqValuationService(…).publish_rate 完成 test_base_change_sees_rate_published_after_its_rr_snaps…
                await QuotaEqValuationService(writer).publish_rate(
                    source_currency=other_currency, rate="1", effective_from=datetime.now(UTC),
                    source_reference="isolated-current-read-regression", user_id=100)
            # Confirm this transaction really retains an empty consistent-read view.
            assert await stale.scalar(select(QuotaEqConversionRateVersion.id).limit(1)) is None
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 base_change_sees_rate_published_after_its_rr_snapshot 通过
            with pytest.raises(ValuationConfigurationError) as rejected:
                # 等待 QuotaEqValuationService(…).update_policy 完成 test_base_change_sees_rate_published_after_its_rr_snap…
                await QuotaEqValuationService(stale).update_policy(
                    quota_eq_currency=other_currency, user_id=100)
            # 核对 rejected.value.code 满足 base_change_sees_rate_published_after_its_rr_snapshot 的预期契约
            assert rejected.value.code == "quota_eq_valuation_policy_has_rates"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_base_change_sees_rate_published_after_its_rr_snapshot 结束后继续占用该资源
        await engine.dispose()
