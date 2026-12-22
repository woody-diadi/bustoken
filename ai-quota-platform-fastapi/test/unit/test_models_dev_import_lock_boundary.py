"""Source work must finish before publication locks, including replay races."""

# 装配 asyncio 依赖，使 test_models_dev_import_lock_boundary 使用标准接口完成其职责
import asyncio

# 装配 SimpleNamespace 依赖，使 test_models_dev_import_lock_boundary 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_models_dev_import_lock_boundary 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_models_dev_import_lock_boundary 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import models_dev_import as module

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import canonical_digest

# 复用真实实现 app.domains.accounting.models_dev_import，避免在本模块复制其规则
from app.domains.accounting.models_dev_import import ModelsDevImport, ModelsDevImportService

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError


# 定义函数 body，封装此处处理步骤
def body():
    # 将 ModelsDevImport 交还调用方，作为 body 的处理结果
    return ModelsDevImport(provider_id="p", snapshot_id="a" * 64,
        selections=[{"model_id": "m", "target_model": "local"}],
        preview=False, preview_token="b" * 64)


# 定义函数 receipt，接收 request, actor
def receipt(request, actor=100):
    # 将 SimpleNamespace、actor、canonical_digest、request.model_… 交还调用方，作为 receipt 的处理结果
    return SimpleNamespace(actor_user_id=actor, payload={
        "input_digest": canonical_digest(request.model_dump(exclude={"preview", "preview_token", "enterprise_id"})),
        "result": {"catalog_id": 42, "preview": False}})


# 验证 committed_receipt_replays_without_source_or_gate 场景，使用独立测试输入和断言
async def test_committed_receipt_replays_without_source_or_gate(monkeypatch):
    # 为 committed_receipt_replays_without_source_or_gate 准备 request 场景数据
    request = body()
    # 为 committed_receipt_replays_without_source_or_gate 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(return_value=receipt(request)))
    # 为 committed_receipt_replays_without_source_or_gate 准备 source 场景数据
    source = AsyncMock(side_effect=AssertionError("replay accessed source"))
    # 为 committed_receipt_replays_without_source_or_gate 准备 gate 场景数据
    gate = AsyncMock(side_effect=AssertionError("replay acquired gate"))
    # 为 committed_receipt_replays_without_source_or_gate 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module.cache, "get", source)
    # 为 committed_receipt_replays_without_source_or_gate 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module, "lock_pricing_configuration", gate)
    # 核对 ModelsDevImportService(…).run、request、ModelsDevImportService、db 满足 committed_receipt_replays_without_source_or…
    assert await ModelsDevImportService(db).run(1, 100, request) == {"catalog_id": 42, "preview": False}
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 committed_receipt_replays_without_source_or_gate 通过
    with pytest.raises(ApiBoundaryError) as denied:
        # 等待 ModelsDevImportService(…).run 完成 test_committed_receipt_replays_without_source_or_gate 此阶段的边界操作
        await ModelsDevImportService(db).run(1, 101, request)
    # 核对 denied.value.code 满足 committed_receipt_replays_without_source_or_gate 的预期契约
    assert denied.value.code == "models_dev_preview_actor_mismatch"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 committed_receipt_replays_without_source_or_gate 通过
    with pytest.raises(ApiBoundaryError) as stale:
        # 等待 ModelsDevImportService(…).run 完成 test_committed_receipt_replays_without_source_or_gate 此阶段的边界操作
        await ModelsDevImportService(db).run(1, 100, request.model_copy(update={"provider_id": "other"}))
    # 核对 stale.value.code 满足 committed_receipt_replays_without_source_or_gate 的预期契约
    assert stale.value.code == "models_dev_preview_stale"
    # 核对 committed_receipt_replays_without_source_or_gate 的调用或失败契约，防止仅返回成功而漏验副作用
    source.assert_not_called()
    # 核对 committed_receipt_replays_without_source_or_gate 的调用或失败契约，防止仅返回成功而漏验副作用
    gate.assert_not_called()


# 验证 source_conversion_precedes_gate_and_concurrent_receipt_recheck 场景，使用独立测试输入和断言
async def test_source_conversion_precedes_gate_and_concurrent_receipt_recheck(monkeypatch):
    # 为 source_conversion_precedes_gate_and_concurrent_receipt_recheck 准备 request 场景数据
    request = body()
    # 为 source_conversion_precedes_gate_and_concurrent_receipt_recheck 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(side_effect=[None, receipt(request)]))
    # 为 source_conversion_precedes_gate_and_concurrent_receipt_recheck 准备 events 场景数据
    events = []

    # 定义异步函数 source，封装此处处理步骤
    async def source(**kwargs):
        # 通过 events.append 维护 source 的阶段集合，使后续成员处理基于最新状态
        events.append("source")
        # 将 object 交还调用方，作为 source 的处理结果
        return object()

    # 定义函数 convert，接收 snapshot, provider
    def convert(snapshot, provider):
        # 通过 events.append 维护 convert 的阶段集合，使后续成员处理基于最新状态
        events.append("convert")
        # 将 此分支约定的值 交还调用方，作为 convert 的处理结果
        return []

    # 定义异步函数 gate，封装此处处理步骤
    async def gate(*args, **kwargs):
        # 通过 events.append 维护 gate 的阶段集合，使后续成员处理基于最新状态
        events.append("gate")

    # 为 source_conversion_precedes_gate_and_concurrent_receipt_recheck 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module.cache, "get", source)
    # 为 source_conversion_precedes_gate_and_concurrent_receipt_recheck 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module, "provider_rows", convert)
    # 为 source_conversion_precedes_gate_and_concurrent_receipt_recheck 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module, "lock_pricing_configuration", gate)
    # 核对 ModelsDevImportService(…).run、request、ModelsDevImportService、db 满足 source_conversion_precedes_gate_and_concurr…
    assert (await ModelsDevImportService(db).run(1, 100, request))["catalog_id"] == 42
    # 核对 events 满足 source_conversion_precedes_gate_and_concurrent_receipt_recheck 的预期契约
    assert events == ["source", "convert", "gate"]
    # 核对 db.scalar.call_args.args[索引]._for_update_arg、db.scalar.call_args… 满足 source_conversion_precedes_gate_and_concu…
    assert db.scalar.call_args.args[0]._for_update_arg is not None


# 验证 source_failure_precedes_gate_and_replay_uses_current_read 场景，使用独立测试输入和断言
@pytest.mark.parametrize("concurrent_receipt", [False, True])
async def test_source_failure_precedes_gate_and_replay_uses_current_read(monkeypatch, concurrent_receipt):
    # 为 source_failure_precedes_gate_and_replay_uses_current_read 准备 request 场景数据
    request = body()
    # 为 source_failure_precedes_gate_and_replay_uses_current_read 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(side_effect=[None, receipt(request) if concurrent_receipt else None]))
    # 为 source_failure_precedes_gate_and_replay_uses_current_read 准备 events 场景数据
    events = []
    # 为 source_failure_precedes_gate_and_replay_uses_current_read 准备 failure 场景数据
    failure = ApiBoundaryError("models_dev_fetch_failed", status_code=503)

    # 定义异步函数 source，封装此处处理步骤
    async def source(**kwargs):
        # 通过 events.append 维护 source 的阶段集合，使后续成员处理基于最新状态
        events.append("source_failed")
        # 终止 source 此条失败路径，将异常交给调用方决定后续处理
        raise failure

    # 定义异步函数 gate，封装此处处理步骤
    async def gate(*args, **kwargs):
        # 通过 events.append 维护 gate 的阶段集合，使后续成员处理基于最新状态
        events.append("gate")

    # 为 source_failure_precedes_gate_and_replay_uses_current_read 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module.cache, "get", source)
    # 为 source_failure_precedes_gate_and_replay_uses_current_read 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module, "lock_pricing_configuration", gate)
    # 依据 concurrent_receipt 区分处理路径，保证 test_source_failure_precedes_gate_and_replay_uses_current_read 只执行适用分支
    if concurrent_receipt:
        # 核对 ModelsDevImportService(…).run、request、ModelsDevImportService、db 满足 source_failure_precedes_gate_and_replay…
        assert (await ModelsDevImportService(db).run(1, 100, request))["catalog_id"] == 42
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 source_failure_precedes_gate_and_replay_uses_current_read 通过
        with pytest.raises(ApiBoundaryError) as raised:
            # 等待 ModelsDevImportService(…).run 完成 test_source_failure_precedes_gate_and_replay_uses_current_read 此阶段的边界…
            await ModelsDevImportService(db).run(1, 100, request)
        # 核对 raised.value、failure 满足 source_failure_precedes_gate_and_replay_uses_current_read 的预期契约
        assert raised.value is failure
    # 核对 events 满足 source_failure_precedes_gate_and_replay_uses_current_read 的预期契约
    assert events == ["source_failed", "gate"]


# 验证 unexpected_source_failure_does_not_acquire_gate 场景，使用独立测试输入和断言
@pytest.mark.parametrize("failure", [RuntimeError("programming error"), asyncio.CancelledError()])
async def test_unexpected_source_failure_does_not_acquire_gate(monkeypatch, failure):
    # 为 unexpected_source_failure_does_not_acquire_gate 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(return_value=None))
    # 为 unexpected_source_failure_does_not_acquire_gate 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module.cache, "get", AsyncMock(side_effect=failure))
    # 为 unexpected_source_failure_does_not_acquire_gate 准备 gate 场景数据
    gate = AsyncMock()
    # 为 unexpected_source_failure_does_not_acquire_gate 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module, "lock_pricing_configuration", gate)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unexpected_source_failure_does_not_acquire_gate 通过
    with pytest.raises(type(failure)):
        # 等待 ModelsDevImportService(…).run 完成 test_unexpected_source_failure_does_not_acquire_gate 此阶段的边界操作
        await ModelsDevImportService(db).run(1, 100, body())
    # 核对 unexpected_source_failure_does_not_acquire_gate 的调用或失败契约，防止仅返回成功而漏验副作用
    gate.assert_not_called()
