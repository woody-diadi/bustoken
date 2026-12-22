"""Real SQL preview/apply boundaries; external catalog is a controlled immutable fixture."""

# 装配 asyncio 依赖，使 test_models_dev_import_races_mysql 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime 依赖，使 test_models_dev_import_races_mysql 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_models_dev_import_races_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_models_dev_import_races_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import models_dev_import

# 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import ModelPriceService, PriceImport, PriceImportTarget

# 复用真实实现 app.domains.accounting.models_dev，避免在本模块复制其规则
from app.domains.accounting.models_dev import ModelsDevCache, Snapshot

# 复用真实实现 app.domains.accounting.models_dev_import，避免在本模块复制其规则
from app.domains.accounting.models_dev_import import ModelsDevImport, ModelsDevImportService

# 复用真实实现 app.domains.accounting.models_dev_models，避免在本模块复制其规则
from app.domains.accounting.models_dev_models import ModelsDevImportReceipt

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import QuotaEqModelRate

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema

# 复用真实实现 test.support.payg，避免在本模块复制其规则
from test.support.payg import publish_fixture_payg


# 为 models_dev_import_races_mysql 准备 pytestmark 场景数据
pytestmark = pytest.mark.integration


# 定义函数 source，接收 monkeypatch
@pytest.fixture
def source(monkeypatch):
    # 为 source 准备 cache 场景数据
    cache = ModelsDevCache()
    # 为 source 准备 cache.snapshot 场景数据
    cache.snapshot = Snapshot(
        "a" * 64,
        datetime.now(UTC).isoformat(),
        {
            "fixture-provider": {
                "models": {
                    "namespace/new-variant": {
                        "name": "External unregistered variant",
                        "cost": {"input": Decimal("3"), "output": Decimal("9")},
                    }
                }
            },
        },
    )
    # 为 source 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(models_dev_import, "cache", cache)
    # 将 cache 交还调用方，作为 source 的处理结果
    return cache


# 定义函数 selection，封装此处处理步骤
def selection(**changes):
    # 将 ModelsDevImport.model_validate、changes 交还调用方，作为 selection 的处理结果
    return ModelsDevImport.model_validate(
        {
            "provider_id": "fixture-provider",
            "snapshot_id": "a" * 64,
            "selections": [{"model_id": "namespace/new-variant", "target_model": "deepseek-chat"}],
            **changes,
        }
    )


# 验证 concurrent_apply_replay_creates_one_draft_and_receipt 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_concurrent_apply_replay_creates_one_draft_and_receipt(account_schema, source):
    # 为 concurrent_apply_replay_creates_one_draft_and_receipt 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 concurrent_apply_replay_creates_one_draft_and_receipt 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 publish_fixture_payg 完成 test_concurrent_apply_replay_creates_one_draft_and_receipt 此阶段的边界操作
            await publish_fixture_payg(db)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 concurrent_apply_replay_creates_one_draft_and_receipt 准备 preview 场景数据
            preview = await ModelsDevImportService(db).run(1, 100, selection())
            # 核对 preview 满足 concurrent_apply_replay_creates_one_draft_and_receipt 的预期契约
            assert not preview["blocked"], preview
            # 核对 db.scalar、select(…).select_from、ModelsDevImportReceipt、select、fu… 满足 concurrent_apply_replay_creates_o…
            assert await db.scalar(select(func.count()).select_from(ModelsDevImportReceipt)) == 0
        # 为 concurrent_apply_replay_creates_one_draft_and_receipt 准备 body 场景数据
        body = selection(preview=False, preview_token=preview["preview_token"])

        # 定义异步函数 apply，封装此处处理步骤
        async def apply():
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 将 ModelsDevImportService(…).run、body、ModelsDevImportSer… 交还调用方，作为 apply 的处理结果
                return await ModelsDevImportService(db).run(1, 100, body)

        # 保留 results 的实际执行结果，供 concurrent_apply_replay_creates_one_draft_and_receipt 核对行为
        results = await asyncio.gather(apply(), apply())
        # 核对 results 满足 concurrent_apply_replay_creates_one_draft_and_receipt 的预期契约
        assert results[0] == results[1]
        # The token remains bound to its original actor after a durable receipt
        # exists, not merely during the initial preview/apply HMAC validation.
        async with sessions.begin() as db:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 concurrent_apply_replay_creates_one_draft_and_receipt 通过
            with pytest.raises(ApiBoundaryError) as denied:
                # 等待 ModelsDevImportService(…).run 完成 test_concurrent_apply_replay_creates_one_draft_and_receipt 此阶段的边界…
                await ModelsDevImportService(db).run(1, 101, body)
            # 核对 denied.value.code 满足 concurrent_apply_replay_creates_one_draft_and_receipt 的预期契约
            assert denied.value.code == "models_dev_preview_actor_mismatch"
            # 核对 denied.value.status_code 满足 concurrent_apply_replay_creates_one_draft_and_receipt 的预期契约
            assert denied.value.status_code == 403
        # 核对 results、apply 满足 concurrent_apply_replay_creates_one_draft_and_receipt 的预期契约
        assert await apply() == results[0]
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对 db.scalar、select(…).select_from、ModelsDevImportReceipt、select、fu… 满足 concurrent_apply_replay_creates_o…
            assert await db.scalar(select(func.count()).select_from(ModelsDevImportReceipt)) == 1
            # 为 concurrent_apply_replay_creates_one_draft_and_receipt 准备 catalog 场景数据
            catalog = await ModelPriceService(db).catalog(1, results[0]["catalog_id"])
            # 核对 catalog.status 满足 concurrent_apply_replay_creates_one_draft_and_receipt 的预期契约
            assert catalog.status == "draft"
            # 核对 Await.id、catalog.id、ModelPriceService(…).current、ModelPriceServi… 满足 concurrent_apply_replay_creates_o…
            assert (await ModelPriceService(db).current(1)).id != catalog.id
            # 为 concurrent_apply_replay_creates_one_draft_and_receipt 准备 rates 场景数据
            rates = list(
                (await db.scalars(select(QuotaEqModelRate).where(QuotaEqModelRate.catalog_id == catalog.id))).all()
            )
            # 核对 r.usage_dimension、r.price_amount、rates、Decimal、dimension 满足 concurrent_apply_replay_creates_one_draft_…
            assert {r.usage_dimension: r.price_amount for r in rates} == {
                "input_tokens": Decimal("3"),
                "output_tokens": Decimal("9"),
                **{dimension: Decimal("0") for dimension in (
                    "cache_read_tokens", "cache_creation_tokens", "reasoning_tokens", "image", "audio_second",
                )},
            }
        # A recorded mapping is reused, and selecting only input cannot overwrite output.
        partial = selection(
            catalog_id=results[0]["catalog_id"],
            selections=[
                {
                    "model_id": "namespace/new-variant",
                    "dimensions": ["input_tokens"],
                }
            ],
        )
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 concurrent_apply_replay_creates_one_draft_and_receipt 准备 mapped 场景数据
            mapped = await ModelsDevImportService(db).run(1, 100, partial)
            # 核对 mapped 满足 concurrent_apply_replay_creates_one_draft_and_receipt 的预期契约
            assert not mapped["blocked"], mapped
            # 核对 mapped 满足 concurrent_apply_replay_creates_one_draft_and_receipt 的预期契约
            assert mapped["items"][0]["target_model"] == "deepseek-chat"
            # 核对 len、mapped 满足 concurrent_apply_replay_creates_one_draft_and_receipt 的预期契约
            assert len(mapped["items"][0]["changes"]) == 1
            # 等待 ModelsDevImportService(…).run 完成 test_concurrent_apply_replay_creates_one_draft_and_receipt 此阶段的边界操作
            await ModelsDevImportService(db).run(
                1,
                100,
                partial.model_copy(
                    update={
                        "preview": False,
                        "preview_token": mapped["preview_token"],
                    }
                ),
            )
            # 保留 output 的实际执行结果，供 concurrent_apply_replay_creates_one_draft_and_receipt 核对行为
            output = await db.scalar(
                select(QuotaEqModelRate).where(
                    QuotaEqModelRate.catalog_id == results[0]["catalog_id"],
                    QuotaEqModelRate.usage_dimension == "output_tokens",
                )
            )
            # 核对 output.price_amount、Decimal 满足 concurrent_apply_replay_creates_one_draft_and_receipt 的预期契约
            assert output.price_amount == Decimal("9")
        # Durable receipt replay does not depend on the process retaining its source cache.
        source.snapshot = None
        # 核对 results、apply 满足 concurrent_apply_replay_creates_one_draft_and_receipt 的预期契约
        assert await apply() == results[0]
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_concurrent_apply_replay_creates_one_draft_and_receipt 结束后继续占用该资源
        await engine.dispose()


# 验证 target_edit_and_source_refresh_invalidate_preview_atomically 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_target_edit_and_source_refresh_invalidate_preview_atomically(account_schema, source):
    # 为 target_edit_and_source_refresh_invalidate_preview_atomically 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 target_edit_and_source_refresh_invalidate_preview_atomically 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 publish_fixture_payg 完成 test_target_edit_and_source_refresh_invalidate_preview_atomically 此阶段的边界操作
            await publish_fixture_payg(db)
            # 为 target_edit_and_source_refresh_invalidate_preview_atomically 准备 draft 场景数据
            draft = await ModelPriceService(db).draft(1)
            # 为 target_edit_and_source_refresh_invalidate_preview_atomically 准备 catalog_id 场景数据
            catalog_id = draft.id
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 target_edit_and_source_refresh_invalidate_preview_atomically 准备 preview 场景数据
            preview = await ModelsDevImportService(db).run(1, 100, selection(catalog_id=catalog_id))
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 ModelPriceService(…).import_prices 完成 test_target_edit_and_source_refresh_invalidate_preview_atomicall…
            await ModelPriceService(db).import_prices(
                1,
                PriceImport.model_validate(
                    {
                        "preview": False,
                        "expected_target": PriceImportTarget.from_catalog(await ModelPriceService(db).catalog(1, catalog_id)),
                        "catalog_id": catalog_id,
                        "document": {
                            "format_version": 1,
                            "models": [
                                {
                                    "model": "deepseek-chat",
                                    "currency": "CNY",
                                    "prices": {"input_tokens": {"price": "7", "unit_size": "1000000"}},
                                }
                            ],
                        },
                    }
                ),
            )
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 target_edit_and_source_refresh_invalidate_preview_atomically 通过
            with pytest.raises(ApiBoundaryError):
                # 等待 ModelsDevImportService(…).run 完成 test_target_edit_and_source_refresh_invalidate_preview_atomically…
                await ModelsDevImportService(db).run(
                    1, 100, selection(catalog_id=catalog_id, preview=False, preview_token=preview["preview_token"])
                )
            # 核对 db.scalar、select(…).select_from、ModelsDevImportReceipt、select、fu… 满足 target_edit_and_source_refresh_in…
            assert await db.scalar(select(func.count()).select_from(ModelsDevImportReceipt)) == 0
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 target_edit_and_source_refresh_invalidate_preview_atomically 准备 fresh 场景数据
            fresh = await ModelsDevImportService(db).run(1, 100, selection(catalog_id=catalog_id))
        # 为 target_edit_and_source_refresh_invalidate_preview_atomically 准备 source.snapshot 场景数据
        source.snapshot = Snapshot("b" * 64, source.snapshot.fetched_at, source.snapshot.data)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 target_edit_and_source_refresh_invalidate_preview_atomically 通过
            with pytest.raises(ApiBoundaryError):
                # 等待 ModelsDevImportService(…).run 完成 test_target_edit_and_source_refresh_invalidate_preview_atomically…
                await ModelsDevImportService(db).run(
                    1, 100, selection(catalog_id=catalog_id, preview=False, preview_token=fresh["preview_token"])
                )
            # 核对 db.scalar、select(…).select_from、ModelsDevImportReceipt、select、fu… 满足 target_edit_and_source_refresh_in…
            assert await db.scalar(select(func.count()).select_from(ModelsDevImportReceipt)) == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_target_edit_and_source_refresh_invalidate_preview_atomically 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.asyncio
async def test_cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token(
    account_schema, source, monkeypatch,
):
    """An independent pricing transaction finishes while apply awaits its source."""

    # 复用真实实现 app.domains.accounting.pricing_lock，避免在本模块复制其规则
    from app.domains.accounting.pricing_lock import lock_pricing_configuration

    # 为 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 准备 (started, release) 场景数据
    started, release = asyncio.Event(), asyncio.Event()
    # 为 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 准备 task 场景数据
    task = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 publish_fixture_payg 完成 test_cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 此阶段…
            await publish_fixture_payg(db)
            # 为 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 准备 draft 场景数据
            draft = await ModelPriceService(db).draft(1)
            # 为 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 准备 catalog_id 场景数据
            catalog_id = draft.id
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 准备 preview 场景数据
            preview = await ModelsDevImportService(db).run(1, 100, selection(catalog_id=catalog_id))
        # 为 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 准备 snapshot 场景数据
        snapshot = source.snapshot

        # 定义异步函数 cold_get，封装此处处理步骤
        async def cold_get(**kwargs):
            # 调用 started.set 完成 cold_get 此阶段的边界操作
            started.set()
            # 等待 release.wait 完成 cold_get 此阶段的边界操作
            await release.wait()
            # 将 snapshot 交还调用方，作为 cold_get 的处理结果
            return snapshot

        # 为 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(source, "get", cold_get)

        # 定义异步函数 apply，封装此处处理步骤
        async def apply():
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # Preserve a stale ORM identity as well as an older RR view.
                loaded = await ModelPriceService(db).catalog(1, catalog_id)
                # 提交事务，使本次数据库变更生效
                await db.commit()
                # 等待 db.begin 完成 apply 此阶段的边界操作
                await db.begin()
                # 核对 loaded.id、catalog_id 满足 apply 的预期契约
                assert loaded.id == catalog_id
                # 将 ModelsDevImportService(…).run、selection、ModelsDevImpo… 交还调用方，作为 apply 的处理结果
                return await ModelsDevImportService(db).run(1, 100, selection(
                    catalog_id=catalog_id, preview=False, preview_token=preview["preview_token"]))

        # 为 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 准备 task 场景数据
        task = asyncio.create_task(apply())
        # 等待 asyncio.wait_for 完成 test_cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 此阶段的边界操作
        await asyncio.wait_for(started.wait(), 5)

        # 定义异步函数 edit_target，封装此处处理步骤
        async def edit_target():
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # Same singleton gate used by another enterprise's admission.
                await lock_pricing_configuration(db, 1)
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 等待 ModelPriceService(…).import_prices 完成 edit_target 此阶段的边界操作
                await ModelPriceService(db).import_prices(1, PriceImport.model_validate({
                    "preview": False,
                    "expected_target": PriceImportTarget.from_catalog(await ModelPriceService(db).catalog(1, catalog_id)),
                    "catalog_id": catalog_id,
                    "document": {"format_version": 1, "models": [{
                        "model": "deepseek-chat", "currency": "USD",
                        "prices": {"input_tokens": {"price": "7", "unit_size": "1000000"}},
                    }]},
                }))

        # 等待 asyncio.wait_for 完成 test_cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 此阶段的边界操作
        await asyncio.wait_for(edit_target(), 5)
        # 调用 release.set 完成 test_cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 此阶段的边界操作
        release.set()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 通过
        with pytest.raises(ApiBoundaryError) as stale:
            # 求值 await task
            await task
        # 核对 stale.value.code 满足 cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 的预期契约
        assert stale.value.code == "models_dev_preview_stale_or_blocked"
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对 db.scalar、select(…).select_from、ModelsDevImportReceipt、select、fu… 满足 cold_source_wait_does_not_hold_ga…
            assert await db.scalar(select(func.count()).select_from(ModelsDevImportReceipt)) == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 release.set 完成 test_cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 此阶段的边界操作
        release.set()
        # 依据 task、task.done 区分处理路径，保证 test_cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 只执行适用分支
        if task is not None and not task.done():
            # 调用 task.cancel 完成 test_cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 此阶段的边界操作
            task.cancel()
            # 等待 asyncio.gather 完成 test_cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 此阶段的边界操作
            await asyncio.gather(task, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_cold_source_wait_does_not_hold_gate_and_target_edit_invalidates_token 结束后继续占用…
        await engine.dispose()


# 验证 stale_rr_view_replays_new_receipt_even_when_source_is_unavailable 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_stale_rr_view_replays_new_receipt_even_when_source_is_unavailable(account_schema, source, monkeypatch):
    # 为 stale_rr_view_replays_new_receipt_even_when_source_is_unavailable 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 stale_rr_view_replays_new_receipt_even_when_source_is_unavailable 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 publish_fixture_payg 完成 test_stale_rr_view_replays_new_receipt_even_when_source_is_unavailable 此阶段的边界操作
            await publish_fixture_payg(db)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 stale_rr_view_replays_new_receipt_even_when_source_is_unavailable 准备 preview 场景数据
            preview = await ModelsDevImportService(db).run(1, 100, selection())
        # 为 stale_rr_view_replays_new_receipt_even_when_source_is_unavailable 准备 body 场景数据
        body = selection(preview=False, preview_token=preview["preview_token"])
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as stale_db:
            # 核对 stale_db.scalar、select(…).select_from、ModelsDevImportReceipt、sel… 满足 stale_rr_view_replays_new_receipt…
            assert await stale_db.scalar(select(func.count()).select_from(ModelsDevImportReceipt)) == 0
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 stale_rr_view_replays_new_receipt_even_when_source_is_unavailable 准备 applied 场景数据
                applied = await ModelsDevImportService(db).run(1, 100, body)

            # 定义异步函数 unavailable，封装此处处理步骤
            async def unavailable(**kwargs):
                # 终止 unavailable 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("models_dev_fetch_failed", status_code=503)

            # 为 stale_rr_view_replays_new_receipt_even_when_source_is_unavailable 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(source, "get", unavailable)
            # 核对 applied、ModelsDevImportService(…).run、body、ModelsDevImportServic… 满足 stale_rr_view_replays_new_receipt…
            assert await ModelsDevImportService(stale_db).run(1, 100, body) == applied
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对 db.scalar、select(…).select_from、ModelsDevImportReceipt、select、fu… 满足 stale_rr_view_replays_new_receipt…
            assert await db.scalar(select(func.count()).select_from(ModelsDevImportReceipt)) == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_stale_rr_view_replays_new_receipt_even_when_source_is_unavailable 结束后继续占用该资源
        await engine.dispose()
