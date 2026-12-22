"""Atomic joint cutover and stale confirmations on test-owned disposable MySQL."""

# Every connection uses the guarded random schema fixture; no existing database is used.
import asyncio

# 装配 UTC, datetime 依赖，使 test_pricing_publication_mysql 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 pytest 依赖，使 test_pricing_publication_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import ModelPriceService, PriceImport, PriceImportTarget

# 复用真实实现 app.domains.accounting.pricing_lock，避免在本模块复制其规则
from app.domains.accounting.pricing_lock import lock_pricing_configuration

# 复用真实实现 app.domains.accounting.pricing_models，避免在本模块复制其规则
from app.domains.accounting.pricing_models import QuotaEqPricingRuleVersion

# 复用真实实现 app.domains.accounting.pricing_publication，避免在本模块复制其规则
from app.domains.accounting.pricing_publication import PricingPublicationService, PublicationApply, PublicationSelection

# 复用真实实现 app.domains.accounting.pricing_service，避免在本模块复制其规则
from app.domains.accounting.pricing_service import GovernancePricingAdminService

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import QuotaEqModelRate, QuotaEqRateCatalog

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用真实实现 test.integration.test_payg_original_prices_mysql，避免在本模块复制其规则
from test.integration.test_payg_original_prices_mysql import document

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema

# 复用真实实现 test.support.payg，避免在本模块复制其规则
from test.support.payg import publish_fixture_payg


# Tests require root's explicitly provisioned isolated service, not the application DB.
pytestmark = pytest.mark.integration


# 定义异步函数 prepare，接收 sessions
async def prepare(sessions):
    # Establish an actual published baseline and new drafts through production commands.
    async with sessions.begin() as db:
        # 等待 publish_fixture_payg 完成 prepare 此阶段的边界操作
        await publish_fixture_payg(db)
        # 为 prepare 准备 old_catalog 场景数据
        old_catalog = await ModelPriceService(db).current(1)
        # 为 prepare 准备 receipt 场景数据
        receipt = await ModelPriceService(db).import_prices(
            1,
            PriceImport.model_validate(
                {
                    "preview": False,
                    "expected_target": PriceImportTarget.from_catalog(await ModelPriceService(db).current(1)),
                    "document": document("3"),
                }
            ),
        )
        # 为 prepare 准备 rule 场景数据
        rule = await GovernancePricingAdminService(db).create_draft(
            enterprise_id=1,
            user_id=100,
            payload={
                "provider_id": 1001,
                "scope_type": "provider_default",
                "upstream_billing_multiplier": "0.7",
            },
        )
        # 为 prepare 准备 selected 场景数据
        selected = PublicationSelection(provider_id=1001, catalog_id=receipt["catalog_id"], rule_id=rule.id)
        # 为 prepare 准备 old_id 场景数据
        old_id = old_catalog.id
    # 将 selected、old_id 交还调用方，作为 prepare 的处理结果
    return selected, old_id


# 定义异步函数 confirmation，接收 sessions, selection
async def confirmation(sessions, selection):
    # Preview locks end with this transaction; apply must revalidate in another transaction.
    async with sessions.begin() as db:
        # 为 confirmation 准备 preview 场景数据
        preview = await PricingPublicationService(db).preview(1, 100, selection)
    # 将 PublicationApply、selection.model_dump、preview 交还调用方，作为 confirmation 的处理结果
    return PublicationApply(**selection.model_dump(), preview_key=preview["preview_key"])


# 定义异步函数 assert_states，接收 sessions, selected, old_id, status
async def assert_states(sessions, selected, old_id, status):
    # Verify persisted state through a fresh connection, not mutated ORM objects.
    async with sessions() as db:
        # 为 assert_states 准备 catalog 场景数据
        catalog = await db.get(QuotaEqRateCatalog, selected.catalog_id)
        # 为 assert_states 准备 rule 场景数据
        rule = await db.get(QuotaEqPricingRuleVersion, selected.rule_id)
        # 为 assert_states 准备 old 场景数据
        old = await db.get(QuotaEqRateCatalog, old_id)
        # 核对 catalog.status、rule.status、status 满足 assert_states 的预期契约
        assert (catalog.status, rule.status) == (status, status)
        # 核对 old.status、status 满足 assert_states 的预期契约
        assert old.status == ("retired" if status == "published" else "published")
        # 依据 status 区分处理路径，保证 assert_states 只执行适用分支
        if status == "published":
            # 核对 catalog.effective_from、rule.effective_from、catalog.published_at、… 满足 assert_states 的预期契约
            assert catalog.effective_from == rule.effective_from == catalog.published_at == rule.published_at
            # 核对 old.effective_to、catalog.effective_from 满足 assert_states 的预期契约
            assert old.effective_to == catalog.effective_from


# 验证 joint_publish_has_one_identical_cutover 场景，使用独立测试输入和断言
async def test_joint_publish_has_one_identical_cutover(account_schema):
    # 为 joint_publish_has_one_identical_cutover 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 joint_publish_has_one_identical_cutover 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 joint_publish_has_one_identical_cutover 准备 (selected, old_id) 场景数据
        selected, old_id = await prepare(sessions)
        # 为 joint_publish_has_one_identical_cutover 准备 payload 场景数据
        payload = await confirmation(sessions, selected)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 保留 result 的实际执行结果，供 joint_publish_has_one_identical_cutover 核对行为
            result = await PricingPublicationService(db).publish(1, 100, payload)
            # 核对 result 满足 joint_publish_has_one_identical_cutover 的预期契约
            assert result["catalog"]["status"] == result["rule"]["status"] == "published"
        # 核对 joint_publish_has_one_identical_cutover 的调用或失败契约，防止仅返回成功而漏验副作用
        await assert_states(sessions, selected, old_id, "published")
        # Replaying a committed draft cannot publish a second version or change its cutover.
        with pytest.raises(ApiBoundaryError) as failed:
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 等待 PricingPublicationService(…).publish 完成 test_joint_publish_has_one_identical_cutover 此阶段的边界操作
                await PricingPublicationService(db).publish(1, 100, payload)
        # 核对 failed.value.code 满足 joint_publish_has_one_identical_cutover 的预期契约
        assert failed.value.code == "pricing_publication_stale"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_joint_publish_has_one_identical_cutover 结束后继续占用该资源
        await engine.dispose()


# 验证 second_validation_failure_rolls_back_catalog_retirement 场景，使用独立测试输入和断言
async def test_second_validation_failure_rolls_back_catalog_retirement(account_schema):
    # 为 second_validation_failure_rolls_back_catalog_retirement 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 second_validation_failure_rolls_back_catalog_retirement 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 second_validation_failure_rolls_back_catalog_retirement 准备 (selected, old_id) 场景数据
        selected, old_id = await prepare(sessions)
        # Invalid calendar reaches real second-command validation after the catalog has been staged.
        async with sessions.begin() as db:
            # 为 second_validation_failure_rolls_back_catalog_retirement 准备 row 场景数据
            row = await db.get(QuotaEqPricingRuleVersion, selected.rule_id)
            # 为 second_validation_failure_rolls_back_catalog_retirement 准备 row.payg_schedule 场景数据
            row.payg_schedule = {"timezone": "Invalid/Controlled-Test", "models": []}
        # 为 second_validation_failure_rolls_back_catalog_retirement 准备 payload 场景数据
        payload = await confirmation(sessions, selected)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 second_validation_failure_rolls_back_catalog_retirement 通过
        with pytest.raises(ValueError):
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 等待 PricingPublicationService(…).publish 完成 test_second_validation_failure_rolls_back_catalog_retireme…
                await PricingPublicationService(db).publish(1, 100, payload)
        # 核对 second_validation_failure_rolls_back_catalog_retirement 的调用或失败契约，防止仅返回成功而漏验副作用
        await assert_states(sessions, selected, old_id, "draft")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_second_validation_failure_rolls_back_catalog_retirement 结束后继续占用该资源
        await engine.dispose()


# 验证 changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map 场景，使用独立测试输入和断言
async def test_changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map(account_schema):
    # 为 changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map 准备 (selected, old_id) 场景数据
        selected, old_id = await prepare(sessions)
        # 为 changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map 准备 payload 场景数据
        payload = await confirmation(sessions, selected)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as stale:
            # Seed both an old RR snapshot and ORM identity objects before another editor commits.
            await stale.get(QuotaEqRateCatalog, selected.catalog_id)
            # 等待 stale.execute 完成 test_changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map 此阶段的边界操作
            await stale.execute(select(QuotaEqModelRate).where(QuotaEqModelRate.catalog_id == selected.catalog_id))
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as editor:
                # 等待 lock_pricing_configuration 完成 test_changed_price_row_rejects_confirmation_with_stale_rr_and_identi…
                await lock_pricing_configuration(editor, 1, intent="draft")
                # 等待 editor.execute 完成 test_changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map 此阶段的边…
                await editor.execute(
                    update(QuotaEqModelRate)
                    .where(
                        QuotaEqModelRate.catalog_id == selected.catalog_id,
                        QuotaEqModelRate.usage_dimension == "input_tokens",
                    )
                    .values(price_amount="9")
                )
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map 通过
            with pytest.raises(ApiBoundaryError) as failed:
                # 等待 PricingPublicationService(…).publish 完成 test_changed_price_row_rejects_confirmation_with_stale_rr_…
                await PricingPublicationService(stale).publish(1, 100, payload)
            # 核对 failed.value.code 满足 changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map 的预期契约
            assert failed.value.code == "pricing_publication_stale"
            # 调用 stale.rollback 执行其约定操作
            await stale.rollback()
        # 核对 changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map 的调用或失败契约，防止仅返回成功而漏验副作用
        await assert_states(sessions, selected, old_id, "draft")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_changed_price_row_rejects_confirmation_with_stale_rr_and_identity_map 结束后继续占用…
        await engine.dispose()


# 验证 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 场景，使用独立测试输入和断言
async def test_joint_cutover_waits_for_admission_and_admission_sees_both_new_versions(account_schema):
    # 为 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 准备 (selected, old_id) 场景数据
        selected, old_id = await prepare(sessions)
        # 为 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 准备 payload 场景数据
        payload = await confirmation(sessions, selected)
        # 为 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 准备 started 场景数据
        started = asyncio.Event()

        # 定义异步函数 publish，封装此处处理步骤
        async def publish():
            # The writer cannot cross the pre-existing admission's tenant shared gate.
            async with sessions.begin() as db:
                # 调用 started.set 完成 publish 此阶段的边界操作
                started.set()
                # 将 PricingPublicationService(…).publish、payload、PricingP… 交还调用方，作为 publish 的处理结果
                return await PricingPublicationService(db).publish(1, 100, payload)

        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as admission:
            # 等待 lock_pricing_configuration 完成 test_joint_cutover_waits_for_admission_and_admission_sees_both_new_versi…
            await lock_pricing_configuration(admission, 1)
            # 为 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 准备 task 场景数据
            task = asyncio.create_task(publish())
            # 等待 started.wait 完成 test_joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 此阶段的边界操作
            await started.wait()
            # 等待 asyncio.sleep 完成 test_joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 此阶段的边界操作
            await asyncio.sleep(0.08)
            # 核对 task.done 满足 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 的预期契约
            assert not task.done()
            # 核对 Await.id、old_id、ModelPriceService(…).current、ModelPriceService、a… 满足 joint_cutover_waits_for_admission…
            assert (await ModelPriceService(admission).current(1)).id == old_id
        # 等待 asyncio.wait_for 完成 test_joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 此阶段的边界操作
        await asyncio.wait_for(task, 5)
        # 核对 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 的调用或失败契约，防止仅返回成功而漏验副作用
        await assert_states(sessions, selected, old_id, "published")
        # A subsequent production-order admission observes the pair, never a committed half-pair.
        async with sessions.begin() as admission:
            # 为 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 准备 at 场景数据
            at = await lock_pricing_configuration(admission, 1)
            # 核对 at、datetime.now、UTC 满足 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 的预期契约
            assert at <= datetime.now(UTC)
            # 核对 Await.id、selected.catalog_id、ModelPriceService(…).current、ModelP… 满足 joint_cutover_waits_for_admission…
            assert (await ModelPriceService(admission).current(1)).id == selected.catalog_id
            # 为 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 准备 current_rule 场景数据
            current_rule = await admission.scalar(
                select(QuotaEqPricingRuleVersion).where(
                    QuotaEqPricingRuleVersion.id == selected.rule_id,
                    QuotaEqPricingRuleVersion.status == "published",
                )
            )
            # 核对 current_rule 满足 joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 的预期契约
            assert current_rule is not None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_joint_cutover_waits_for_admission_and_admission_sees_both_new_versions 结束后继续占…
        await engine.dispose()


# 验证 account_confirmation_rejects_changed_inherited_provider_rule 场景，使用独立测试输入和断言
async def test_account_confirmation_rejects_changed_inherited_provider_rule(account_schema):
    # 为 account_confirmation_rejects_changed_inherited_provider_rule 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 account_confirmation_rejects_changed_inherited_provider_rule 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 account_confirmation_rejects_changed_inherited_provider_rule 准备 (selected, _) 场景数据
        selected, _ = await prepare(sessions)
        # An account contract changes only its multiplier; provider tier/calendar remains inherited.
        async with sessions.begin() as db:
            # 为 account_confirmation_rejects_changed_inherited_provider_rule 准备 account 场景数据
            account = await GovernancePricingAdminService(db).create_draft(
                enterprise_id=1,
                user_id=100,
                payload={
                    "provider_id": 1001,
                    "provider_account_id": 3101,
                    "scope_type": "account_contract",
                    "upstream_billing_multiplier": "0.6",
                },
            )
            # 为 account_confirmation_rejects_changed_inherited_provider_rule 准备 account_id 场景数据
            account_id = account.id
        # 为 account_confirmation_rejects_changed_inherited_provider_rule 准备 account_selection 场景数据
        account_selection = PublicationSelection(provider_id=1001, provider_account_id=3101, rule_id=account_id)
        # 为 account_confirmation_rejects_changed_inherited_provider_rule 准备 payload 场景数据
        payload = await confirmation(sessions, account_selection)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # Another administrator publishes a different inherited rule after the account confirmation.
            row = await GovernancePricingAdminService(db).rule_for_enterprise(selected.rule_id, enterprise_id=1)
            # 等待 GovernancePricingAdminService(…).publish 完成 test_account_confirmation_rejects_changed_inherited_provid…
            await GovernancePricingAdminService(db).publish(row, publisher_user_id=100, published_at=datetime.now(UTC))
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 account_confirmation_rejects_changed_inherited_provider_rule 通过
        with pytest.raises(ApiBoundaryError) as failed:
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 等待 PricingPublicationService(…).publish 完成 test_account_confirmation_rejects_changed_inherited_provid…
                await PricingPublicationService(db).publish(1, 100, payload)
        # 核对 failed.value.code 满足 account_confirmation_rejects_changed_inherited_provider_rule 的预期契约
        assert failed.value.code == "pricing_publication_stale"
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 Await.status、db.get、QuotaEqPricingRuleVersion、account_id 满足 account_confirmation_rejects_changed_inher…
            assert (await db.get(QuotaEqPricingRuleVersion, account_id)).status == "draft"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_account_confirmation_rejects_changed_inherited_provider_rule 结束后继续占用该资源
        await engine.dispose()
