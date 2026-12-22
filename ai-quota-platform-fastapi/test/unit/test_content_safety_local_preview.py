"""BUG-10: selected preview snapshots execute the same local review as live input."""

# 模块说明：实现 test_content_safety_local_preview 的职责、边界和可观察行为。

# 装配 deepcopy 依赖，使 test_content_safety_local_preview 使用标准接口完成其职责
from copy import deepcopy

# 装配 SimpleNamespace 依赖，使 test_content_safety_local_preview 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_content_safety_local_preview 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_local_preview 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Session


# 业务意图：Give draft and active snapshots deliberately different local supply references.
def snapshot(version: str, cloud: bool = False, **changes) -> dict:
    """Give draft and active snapshots deliberately different local supply references."""
    # 准备 offset，作为当前流程的中间状态或输出数据。
    offset = 100 if version == "active" else 200
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return api._clean_workspace(
        {
            "policy": {
                "enabled": True,
                "input_validation_enabled": True,
                "local_llm_enabled": True,
                "local_account_pool_id": offset + 1,
                "local_collection_id": offset + 2,
                "system_prompt": version,
                "review_prompt": version + ": {{message}}",
                "cloud_enabled": cloud,
                "llm_failure_mode": "block",
                "cloud_failure_mode": "block",
                **changes,
            },
            "providers": [{"provider": version + "-cloud", "enabled": True, "public_config": {}}],
        }
    )


# 业务意图：Exercise actual text/file routes with isolated authentication and database boundaries.
async def preview(monkeypatch, endpoint: str, version: str, active: dict, draft: dict, stage: str = "input"):
    """Exercise actual text/file routes with isolated authentication and database boundaries."""
    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router)
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session()

    # 验证 database 场景，覆盖预期结果与失败语义。
    async def database():
        # 执行当前表达式，保持其副作用和初始化时序。
        yield session

    # 验证 user 场景，覆盖预期结果与失败语义。
    async def user():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(id=9, enterprise_id=7, is_admin=lambda: False)

    # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_db] = database
    # 准备 application.dependency_overrides[api.require_admin_or_enter…，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.require_admin_or_enterprise_owner] = user
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        api, "_active_snapshot", AsyncMock(return_value=(SimpleNamespace(draft_snapshot=draft), active))
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_audit", AsyncMock())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        # 准备 data，作为当前流程的中间状态或输出数据。
        data = {"stage": stage, "policy_version": version}
        # 根据 endpoint == 'text' 选择对应业务分支。
        if endpoint == "text":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await client.post(
                "/api/v1/content-safety/previews/text", json={**data, "content": "synthetic input"}
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await client.post(
            "/api/v1/content-safety/previews/files",
            data=data,
            files={"file": ("sample.txt", b"synthetic input", "text/plain")},
        )


# 业务意图：Explicit cloud lists must not disable the selected local model in either preview route.
@pytest.mark.parametrize("endpoint", ["text", "files"])
@pytest.mark.parametrize("version", ["draft", "active"])
@pytest.mark.parametrize("cloud", [False, True])
@pytest.mark.parametrize("decision", ["allow", "block", "error"])
async def test_preview_local_execution_matches_live_snapshot(monkeypatch, endpoint, version, cloud, decision):
    """Explicit cloud lists must not disable the selected local model in either preview route."""
    # 准备 (active, draft)，作为当前流程的中间状态或输出数据。
    active, draft = snapshot("active", cloud), snapshot("draft", cloud)
    # 调用 AsyncMock 获取 local，供后续业务分支继续处理。
    local = AsyncMock(return_value=(SimpleNamespace(id="local:1"), {"decision": decision}))
    # 根据 decision == 'error' 选择对应业务分支。
    if decision == "error":
        # 调用 TimeoutError 获取 local.side_effect，供后续业务分支继续处理。
        local.side_effect = TimeoutError()
    # 调用 AsyncMock 获取 clouds，供后续业务分支继续处理。
    clouds = AsyncMock(return_value=[])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", clouds)
    # 调用 preview 获取 response，供后续业务分支继续处理。
    response = await preview(monkeypatch, endpoint, version, active, draft)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 result，作为当前流程的中间状态或输出数据。
    result = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["action"] == ("allow" if decision == "allow" else "block")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["error_code"] == ("content_provider_unavailable" if decision == "error" else None)
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    local.assert_awaited_once()
    # 准备 called，作为当前流程的中间状态或输出数据。
    called = local.call_args.kwargs
    # 准备 selected，作为当前流程的中间状态或输出数据。
    selected = active if version == "active" else draft
    # 保证内部不变量成立，避免无效状态继续传播。
    assert called["enterprise_id"] == 7 and called["stage"] == "input"
    # 遍历 ('local_account_pool_id', 'local_collection_id', 'system_prompt', '…，逐项执行当前集合的处理逻辑。
    for field in ("local_account_pool_id", "local_collection_id", "system_prompt", "review_prompt"):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert getattr(called["policy"], field) == selected["policy"][field]
    # 准备 configs，作为当前流程的中间状态或输出数据。
    configs = clouds.call_args.kwargs["configs"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item.provider for item in configs] == ([version + "-cloud"] if cloud else [])
    # 调用 _preview_objects 获取 objects，供后续业务分支继续处理。
    objects = api._preview_objects(selected)
    # 调用 evaluate_content 获取 live，供后续业务分支继续处理。
    live = await safety.evaluate_content(
        Session(),
        enterprise_id=7,
        protocol="openai_chat",
        model="preview-model",
        stage="input",
        value="synthetic input",
        policy=objects[0],
        detection_rules=objects[1],
        masking_rules=objects[2],
        cel_rules=objects[3],
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert live.action == result["action"] and live.error_code == result["error_code"]


# 业务意图：The fix must not run a model after an earlier rejection or an explicit disabled stage.
@pytest.mark.parametrize("endpoint", ["text", "files"])
@pytest.mark.parametrize(
    "reason", ["local_disabled", "policy_disabled", "stage_disabled", "regex_block", "cel_block", "output"]
)
async def test_preview_preserves_skips_and_block_shortcuts(monkeypatch, endpoint, reason):
    """The fix must not run a model after an earlier rejection or an explicit disabled stage."""
    # 调用 snapshot 获取 active，供后续业务分支继续处理。
    active = snapshot("active")
    # 准备 changes，作为当前流程的中间状态或输出数据。
    changes = {
        "local_disabled": "local_llm_enabled",
        "policy_disabled": "enabled",
        "stage_disabled": "input_validation_enabled",
    }
    # 根据 reason in changes 选择对应业务分支。
    if reason in changes:
        # 准备 active['policy'][changes[reason]]，作为当前流程的中间状态或输出数据。
        active["policy"][changes[reason]] = False
    # 根据 reason == 'regex_block' 选择对应业务分支。
    if reason == "regex_block":
        # 准备 active['detection_rules']，作为当前流程的中间状态或输出数据。
        active["detection_rules"] = [{"name": "block", "pattern": "synthetic", "action": "block", "severity": "high"}]
    # 根据 reason == 'cel_block' 选择对应业务分支。
    if reason == "cel_block":
        # 准备 active['policy']['cel_enabled']，作为当前流程的中间状态或输出数据。
        active["policy"]["cel_enabled"] = True
        # 准备 active['cel_rules']，作为当前流程的中间状态或输出数据。
        active["cel_rules"] = [{"name": "block", "expression": "true", "action": "block", "severity": "high"}]
    # 准备 (local, clouds)，作为当前流程的中间状态或输出数据。
    local, clouds = AsyncMock(), AsyncMock(return_value=[])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", clouds)
    # 调用 preview 获取 response，供后续业务分支继续处理。
    response = await preview(
        monkeypatch, endpoint, "active", active, deepcopy(active), "output" if reason == "output" else "input"
    )
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    local.assert_not_awaited()
    # 根据 reason == 'output' 选择对应业务分支。
    if reason == "output":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 400
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 200
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.json()["data"]["action"] == ("block" if reason.endswith("block") else "allow")
    # 根据 reason != 'local_disabled' 选择对应业务分支。
    if reason != "local_disabled":
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        clouds.assert_not_awaited()


# 业务意图：An explicitly permissive failure policy still reports the actual model failure.
@pytest.mark.parametrize("endpoint", ["text", "files"])
async def test_local_failure_continue_is_reported_by_preview(monkeypatch, endpoint):
    """An explicitly permissive failure policy still reports the actual model failure."""
    # 调用 snapshot 获取 active，供后续业务分支继续处理。
    active = snapshot("active", llm_failure_mode="continue")
    # 调用 AsyncMock 获取 local，供后续业务分支继续处理。
    local = AsyncMock(side_effect=TimeoutError())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 调用 preview 获取 response，供后续业务分支继续处理。
    response = await preview(monkeypatch, endpoint, "active", active, deepcopy(active))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["action"] == "log"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["decision"] == "allowed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["error_code"] == "content_provider_unavailable"
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    local.assert_awaited_once()
