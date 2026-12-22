"""Real query-count benchmarks and atomic failures for both original-price imports."""

# 装配 UTC, datetime 依赖，使 test_price_import_batch_mysql 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 test_price_import_batch_mysql 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_price_import_batch_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 time 依赖，使 test_price_import_batch_mysql 使用标准接口完成其职责
import time

# 装配 pytest 依赖，使 test_price_import_batch_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import models_dev_import

# 复用真实实现 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import ModelPriceService, PriceImport

# 复用真实实现 app.domains.accounting.models_dev，避免在本模块复制其规则
from app.domains.accounting.models_dev import ModelsDevCache, Snapshot

# 复用真实实现 app.domains.accounting.models_dev_import，避免在本模块复制其规则
from app.domains.accounting.models_dev_import import ModelsDevImport, ModelsDevImportService

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import (
    ModelCollection,
    QuotaEqRateCatalog,
)

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema


# 为 price_import_batch_mysql 准备 pytestmark 场景数据
pytestmark = pytest.mark.integration


# 验证 batch_import_query_count_is_bounded_and_invalid_item_never_writes 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_batch_import_query_count_is_bounded_and_invalid_item_never_writes(account_schema, monkeypatch):
    # 为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 准备 statements 场景数据
    statements = []
    # 保留 results 的实际执行结果，供 batch_import_query_count_is_bounded_and_invalid_item_never_writes 核对行为
    results = []

    # 定义函数 observe，接收 conn, cursor, statement, parameters, context, executem…
    def observe(conn, cursor, statement, parameters, context, executemany):
        # 依据 statement.lstrip(…).upper(…).startswith、statement.lstrip(…).uppe… 区分处理路径，保证 observe 只执行适用分支
        if statement.lstrip().upper().startswith("SELECT"):
            # 通过 statements.append 维护 observe 的阶段集合，使后续成员处理基于最新状态
            statements.append(statement)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 准备 now 场景数据
            now = datetime.now(UTC).replace(tzinfo=None)
            # 按此处筛选与映射规则准备 models，限定后续处理的数据范围
            models = [ModelCollection(enterprise_id=1,code=f"batch-{i}", display_name=f"Batch {i}", model_family="test") for i in range(2000)]
            # 调用 db.add_all 完成 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 此阶段的边界操作
            db.add_all(models)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
        # 为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 准备 cache 场景数据
        cache = ModelsDevCache()
        # 为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 准备 cache.snapshot 场景数据
        cache.snapshot = Snapshot("a"*64, datetime.now(UTC).isoformat(), {"batch-source": {"models": {
            f"external-{i}": {"cost": {"input": 2}} for i in range(2000)}}})
        # 为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(models_dev_import, "cache", cache)
        # 调用 event.listen 完成 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 此阶段的边界操作
        event.listen(engine.sync_engine, "before_cursor_execute", observe)
        # 逐轮处理 此处限定的输入，使 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 按声明的范围推进
        for size in (1, 100, 2000):
            # 为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 准备 document 场景数据
            document = {"format_version": 1, "models": [{"model": f"batch-{i}", "currency": "USD",
                "prices": {"input_tokens": {"price": "2", "unit_size": "1000000"}}} for i in range(size)]}
            # 逐轮处理 此处限定的输入，使 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 按声明的范围推进
            for kind in ("json", "models.dev"):
                # 通过 statements.clear 维护 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 的阶段集合，使…
                statements.clear()
                # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                started = time.perf_counter()
                # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                async with sessions.begin() as db:
                    # 依据 kind 区分处理路径，保证 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 只执行适用分支
                    if kind == "json":
                        # 保留 result 的实际执行结果，供 batch_import_query_count_is_bounded_and_invalid_item_never_writes 核对行为
                        result = await ModelPriceService(db).import_prices(1, PriceImport.model_validate({"document": document}))
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else:
                        # 保留 result 的实际执行结果，供 batch_import_query_count_is_bounded_and_invalid_item_never_writes 核对行为
                        result = await ModelsDevImportService(db).run(1, 100, ModelsDevImport.model_validate({
                            "provider_id": "batch-source", "snapshot_id": "a"*64,
                            "selections": [{"model_id": f"external-{i}", "target_model": f"batch-{i}"} for i in range(size)]}))
                        # 核对 result 满足 batch_import_query_count_is_bounded_and_invalid_item_never_writes 的预期契约
                        assert not result["blocked"]
                    # 核对 result、size 满足 batch_import_query_count_is_bounded_and_invalid_item_never_writes 的预期契约
                    assert result["added"] == size * 7
                # 为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 准备 record 场景数据
                record = {"kind": kind, "models": size, "selects": len(statements), "elapsed_ms": round((time.perf_counter()-started)*1000, 2)}
                # 通过 results.append 维护 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 的阶段集合，使后续…
                results.append(record)
                # 通过 print 交付 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 的输出，使调用方或后续步骤取得结果
                print("import-benchmark", json.dumps(record))
        # 逐轮处理 此处限定的输入，使 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 按声明的范围推进
        for kind in ("json", "models.dev"):
            # 按此处筛选与映射规则准备 counts，限定后续处理的数据范围
            counts = [row["selects"] for row in results if row["kind"] == kind]
            # 核对 max、counts、min 满足 batch_import_query_count_is_bounded_and_invalid_item_never_writes 的预期契约
            assert max(counts) == min(counts), results
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 准备 before 场景数据
            before = await db.scalar(select(func.count()).select_from(QuotaEqRateCatalog))
            # 为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 准备 bad 场景数据
            bad = {"document": {"format_version": 1, "models": [
                {"model": "batch-0", "currency": "USD", "prices": {"input_tokens": {"price": "3", "unit_size": "1000000"}}},
                {"model": "missing-model", "currency": "USD", "prices": {"input_tokens": {"price": "3", "unit_size": "1000000"}}},
            ]}, "preview": False, "expected_target": {"catalog_id": None, "version": None}}
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 batch_import_query_count_is_bounded_and_invalid_item_never_writes 通过
            with pytest.raises(ApiBoundaryError) as invalid:
                # 等待 ModelPriceService(…).import_prices 完成 test_batch_import_query_count_is_bounded_and_invalid_item_ne…
                await ModelPriceService(db).import_prices(1, PriceImport.model_validate(bad))
            # 核对 invalid.value.code 满足 batch_import_query_count_is_bounded_and_invalid_item_never_writes 的预期契约
            assert invalid.value.code == "payg_import_model_unknown"
            # 核对 before、db.scalar、select(…).select_from、QuotaEqRateCatalog、select 满足 batch_import_query_count_is_bounde…
            assert await db.scalar(select(func.count()).select_from(QuotaEqRateCatalog)) == before
        # 通过 Path(…).write_text 交付 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 的输出，使调用方或后续步骤…
        Path("/tmp/bustoken-import-batch-benchmark.json").write_text(json.dumps(results, indent=2))
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 event.contains、engine.sync_engine、observe 区分处理路径，保证 test_batch_import_query_count_is_bounded_and_invalid_i…
        if event.contains(engine.sync_engine, "before_cursor_execute", observe):
            # 通过 event.remove 维护 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 的阶段集合，使后续成员处理基于…
            event.remove(engine.sync_engine, "before_cursor_execute", observe)
        # 完成 engine.dispose 的资源收尾，避免 test_batch_import_query_count_is_bounded_and_invalid_item_never_writes 结束后继续占用该资源
        await engine.dispose()


# 验证 json_import_review_target_rejects_publication_and_draft_edits 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_json_import_review_target_rejects_publication_and_draft_edits(account_schema):

    # 复用真实实现 test.support.payg，避免在本模块复制其规则
    from test.support.payg import publish_fixture_payg

    # 为 json_import_review_target_rejects_publication_and_draft_edits 准备 engine 场景数据
    engine = _account_engine(account_schema)
    # 为 json_import_review_target_rejects_publication_and_draft_edits 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 json_import_review_target_rejects_publication_and_draft_edits 准备 document 场景数据
    document = {"format_version": 1, "models": [{"model": "deepseek-chat", "currency": "CNY",
        "prices": {"input_tokens": {"price": "3", "unit_size": "1000000"}}}]}
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 publish_fixture_payg 完成 test_json_import_review_target_rejects_publication_and_draft_edits 此阶段的边界操作
            await publish_fixture_payg(db)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 json_import_review_target_rejects_publication_and_draft_edits 准备 preview 场景数据
            preview = await ModelPriceService(db).import_prices(1, PriceImport(document=document))
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 json_import_review_target_rejects_publication_and_draft_edits 准备 changed 场景数据
            changed = await ModelPriceService(db).import_prices(
                1, PriceImport(document=document, preview=False, expected_target=preview["target"])
            )
            # 等待 ModelPriceService(…).publish 完成 test_json_import_review_target_rejects_publication_and_draft_edits 此阶段…
            await ModelPriceService(db).publish(1, changed["catalog_id"], 100)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 json_import_review_target_rejects_publication_and_draft_edits 通过
            with pytest.raises(ApiBoundaryError) as stale:
                # 等待 ModelPriceService(…).import_prices 完成 test_json_import_review_target_rejects_publication_and_draft…
                await ModelPriceService(db).import_prices(1, PriceImport(
                    document=document, preview=False, expected_target=preview["target"]))
            # 核对 stale.value.code 满足 json_import_review_target_rejects_publication_and_draft_edits 的预期契约
            assert stale.value.code == "payg_import_target_stale"
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 json_import_review_target_rejects_publication_and_draft_edits 准备 draft 场景数据
            draft = await ModelPriceService(db).draft(1)
            # 为 json_import_review_target_rejects_publication_and_draft_edits 准备 draft_id 场景数据
            draft_id = draft.id
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as stale_db:
            # 为 json_import_review_target_rejects_publication_and_draft_edits 准备 original 场景数据
            original = await ModelPriceService(stale_db).catalog(1, draft_id)
            # 为 json_import_review_target_rejects_publication_and_draft_edits 准备 preview 场景数据
            preview = await ModelPriceService(stale_db).import_prices(1, PriceImport(document=document, catalog_id=draft_id))
            # 提交事务，使本次数据库变更生效
            await stale_db.commit()
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as other:
                # 为 json_import_review_target_rejects_publication_and_draft_edits 准备 changed_document 场景数据
                changed_document = {**document, "models": [{**document["models"][0],
                    "prices": {"input_tokens": {"price": "8", "unit_size": "1000000"}}}]}
                # 等待 ModelPriceService(…).import_prices 完成 test_json_import_review_target_rejects_publication_and_draft…
                await ModelPriceService(other).import_prices(
                    1, PriceImport(document=changed_document, catalog_id=draft_id,
                                   preview=False, expected_target=preview["target"])
                )
            # 核对 original.version、preview 满足 json_import_review_target_rejects_publication_and_draft_edits 的预期契约
            assert original.version == preview["target"]["version"]
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 json_import_review_target_rejects_publication_and_draft_edits 通过
            with pytest.raises(ApiBoundaryError) as stale:
                # 等待 ModelPriceService(…).import_prices 完成 test_json_import_review_target_rejects_publication_and_draft…
                await ModelPriceService(stale_db).import_prices(1, PriceImport(
                    document=document, catalog_id=draft_id, preview=False, expected_target=preview["target"]))
            # 核对 stale.value.code 满足 json_import_review_target_rejects_publication_and_draft_edits 的预期契约
            assert stale.value.code == "payg_import_target_stale"
            # 回滚事务，撤销尚未提交的数据库变更
            await stale_db.rollback()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_json_import_review_target_rejects_publication_and_draft_edits 结束后继续占用该资源
        await engine.dispose()
