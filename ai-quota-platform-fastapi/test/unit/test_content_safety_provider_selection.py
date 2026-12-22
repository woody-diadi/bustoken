"""BUG-22：正式检测与预览统一筛选服务，显式诊断独立于策略启停。"""

# 模块说明：实现 test_content_safety_provider_selection 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_content_safety_provider_selection 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 deepcopy 依赖，使 test_content_safety_provider_selection 使用标准接口完成其职责
from copy import deepcopy

# 装配 datetime 依赖，使 test_content_safety_provider_selection 使用标准接口完成其职责
from datetime import datetime

# 装配 json 依赖，使 test_content_safety_provider_selection 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_provider_selection 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_provider_selection 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, Mock 依赖，使 test_content_safety_provider_selection 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_provider_selection 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ContentSafetyProviderConfig

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 app.domains.integrations.content_safety_evidence，避免在本模块复制其规则
from app.domains.integrations.content_safety_evidence import DetectionEvidence

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import event_db as event_db

# 复用真实实现 test.unit.test_content_safety_local_preview，避免在本模块复制其规则
from test.unit.test_content_safety_local_preview import preview

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import SECRET, cloud_config, cloud_transport, local_adapter


# 业务意图：保留一启用、一停用的服务，停用项可返回与启用项相反的结论。
def workspace() -> dict[str, Any]:
    """保留一启用、一停用的服务，停用项可返回与启用项相反的结论。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return api._clean_workspace(
        {
            "policy": {
                "enabled": True,
                "input_validation_enabled": True,
                "regex_enabled": False,
                "cel_enabled": False,
                "local_llm_enabled": False,
                "cloud_enabled": True,
                "cloud_combine_strategy": "or",
                "cloud_failure_mode": "block",
            },
            "providers": [
                {
                    "provider": f"cloud-{identifier}",
                    "enabled": identifier == 7,
                    "public_config": {"tier": "cloud", "endpoint": f"https://safety.example.test/{identifier}"},
                }
                for identifier in (7, 8)
            ],
        }
    )


# 业务意图：真实预览路由不得把内容发送给停用、未启用或非云服务，也不合并其阻断结果。
@pytest.mark.parametrize("endpoint", ["text", "files"])
@pytest.mark.parametrize("version", ["active", "draft"])
@pytest.mark.parametrize("case", ["disabled", "non_cloud", "missing_enabled", "all_disabled"])
async def test_preview_calls_only_eligible_services(
    monkeypatch: pytest.MonkeyPatch,
    endpoint: str,
    version: str,
    # 匹配此模式时执行对应分支；守卫条件仍须成立
    case: str,
) -> None:
    """真实预览路由不得把内容发送给停用、未启用或非云服务，也不合并其阻断结果。"""
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls: list[str] = []

    # 业务意图：只有启用的云服务允许；若错误调用第二项，预览会被阻断。
    def response(request: httpx.Request) -> httpx.Response:
        """只有启用的云服务允许；若错误调用第二项，预览会被阻断。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        calls.append(request.url.path)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": "allow" if request.url.path == "/7" else "block"})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 准备 (active, draft)，作为当前流程的中间状态或输出数据。
    active, draft = workspace(), workspace()
    # 准备 selected，作为当前流程的中间状态或输出数据。
    selected = active if version == "active" else draft
    # 根据 case == 'non_cloud' 选择对应业务分支。
    if case == "non_cloud":
        # 调用 update 完成当前阶段的外部交互或状态处理。
        selected["providers"][1].update(
            enabled=True, public_config={"tier": "local", "endpoint": "https://safety.example.test/8"}
        )
    # 根据 case == 'missing_enabled' 选择对应业务分支。
    elif case == "missing_enabled":
        # 调用 pop 完成当前阶段的外部交互或状态处理。
        selected["providers"][1].pop("enabled")
    # 根据 case == 'all_disabled' 选择对应业务分支。
    elif case == "all_disabled":
        # 准备 selected['providers'][0]['enabled']，作为当前流程的中间状态或输出数据。
        selected["providers"][0]["enabled"] = False
    # 调用 deepcopy 获取 original，供后续业务分支继续处理。
    original = deepcopy(selected)
    # 调用 preview 获取 result，供后续业务分支继续处理。
    result = await preview(monkeypatch, endpoint, version, active, draft)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert calls == ([] if case == "all_disabled" else ["/7"])
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = result.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["decision"] == "allowed" and data["error_code"] is None
    # 调用 next 获取 cloud，供后续业务分支继续处理。
    cloud = next(item for item in data["coverage"]["detectors"] if item["source"] == "cloud")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cloud["status"] == ("skipped" if case == "all_disabled" else "passed")
    # 根据 case == 'all_disabled' 选择对应业务分支。
    if case == "all_disabled":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert cloud["reason"] == "no_providers" and cloud["services"] == []
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len(cloud["services"]) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert selected == original  # 停用配置继续留在工作区中供编辑。


# 业务意图：直接调用共用服务入口也先筛选，跳过项不读取密钥、不校验地址、不产生调用证据。
@pytest.mark.parametrize("cloud_enabled", [False, True])
@pytest.mark.parametrize("enabled", [False, True, None])
@pytest.mark.parametrize("tier", ["cloud", "local", "unknown"])
async def test_explicit_service_list_cannot_bypass_selection(
    monkeypatch: pytest.MonkeyPatch,
    cloud_enabled: bool,
    enabled: bool | None,
    tier: str,
) -> None:
    """直接调用共用服务入口也先筛选，跳过项不读取密钥、不校验地址、不产生调用证据。"""
    # 调用 Mock 获取 request，供后续业务分支继续处理。
    request = Mock(return_value=httpx.Response(200, json={"decision": "allow"}))
    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, request)
    # 调用 Mock 获取 endpoint，供后续业务分支继续处理。
    endpoint = Mock(side_effect=lambda value: value)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_validate_provider_endpoint", endpoint)
    # 调用 cloud_config 获取 config，供后续业务分支继续处理。
    config = cloud_config()
    # 根据 enabled is not None 选择对应业务分支。
    if enabled is not None:
        # 准备 config.enabled，作为当前流程的中间状态或输出数据。
        config.enabled = enabled
    # 根据 hasattr(config, 'enabled') 选择对应业务分支。
    elif hasattr(config, "enabled"):
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del config.enabled
    # 准备 config.public_config['tier']，作为当前流程的中间状态或输出数据。
    config.public_config["tier"] = tier
    # 调用 DetectionEvidence 获取 evidence，供后续业务分支继续处理。
    evidence = DetectionEvidence()
    # 调用 _provider_decisions 获取 result，供后续业务分支继续处理。
    result = await safety._provider_decisions(
        Session([Result([3])]),
        policy=policy(cloud_enabled=cloud_enabled),
        enterprise_id=7,
        stage="input",
        text="synthetic input",
        model="synthetic-model",
        protocol="openai_chat",
        configs=[config],
        evidence=evidence,
    )
    # 调用 int 获取 called，供后续业务分支继续处理。
    called = int(cloud_enabled and enabled is True and tier == "cloud")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(result) == request.call_count == endpoint.call_count == len(evidence.attempts) == called
    # 保证内部不变量成立，避免无效状态继续传播。
    assert safety.read_configuration_secret.await_count == called


# 业务意图：在隔离 SQLite 创建策略及服务表，补齐 MySQL 的长度约束函数。
async def create_provider_tables(db: AsyncSession) -> None:
    """在隔离 SQLite 创建策略及服务表，补齐 MySQL 的长度约束函数。"""
    # 调用 connection 获取 connection，供后续业务分支继续处理。
    connection = await db.connection()
    # 调用 run_sync 完成当前阶段的外部交互或状态处理。
    await connection.run_sync(lambda conn: conn.connection.create_function("CHAR_LENGTH", 1, len))
    # 遍历 (api.ContentSafetyPolicy, api.ContentDetectionRule, api.MaskingRule, ap…，逐项执行当前集合的处理逻辑。
    for model in (
        api.ContentSafetyPolicy,
        api.ContentDetectionRule,
        api.MaskingRule,
        api.CelRule,
        ContentSafetyProviderConfig,
    ):
        # 调用 run_sync 完成当前阶段的外部交互或状态处理。
        await connection.run_sync(model.__table__.create)


# 业务意图：实际数据库筛选保留企业/删除边界，预览与正式评估只访问同一个可用服务。
async def test_database_runtime_and_explicit_preview_select_the_same_services(
    event_db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """实际数据库筛选保留企业/删除边界，预览与正式评估只访问同一个可用服务。"""
    # 调用 create_provider_tables 完成当前阶段的外部交互或状态处理。
    await create_provider_tables(event_db)
    # 调用 workspace 获取 current，供后续业务分支继续处理。
    current = workspace()
    # 调用 append 完成当前阶段的外部交互或状态处理。
    current["providers"].append(
        {
            "provider": "non-cloud",
            "enabled": True,
            "public_config": {"tier": "local", "endpoint": "https://safety.example.test/9"},
        }
    )
    # 遍历 enumerate(current['providers'], start=7)，逐项执行当前集合的处理逻辑。
    for identifier, row in enumerate(current["providers"], start=7):
        # 调用 add 完成当前阶段的外部交互或状态处理。
        event_db.add(ContentSafetyProviderConfig(id=identifier, enterprise_id=7, **row))
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(
        ContentSafetyProviderConfig(
            id=10,
            enterprise_id=8,
            provider="foreign",
            enabled=True,
            public_config={"endpoint": "https://safety.example.test/10"},
        )
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(
        ContentSafetyProviderConfig(
            id=11,
            enterprise_id=7,
            provider="deleted",
            enabled=True,
            deleted_at=datetime(2026, 9, 1),
            public_config={"endpoint": "https://safety.example.test/11"},
        )
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls: list[str] = []

    # 业务意图：任何错误选入的服务都会返回阻断。
    def response(request: httpx.Request) -> httpx.Response:
        """任何错误选入的服务都会返回阻断。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        calls.append(request.url.path)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": "allow" if request.url.path == "/7" else "block"})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 调用 _preview_objects 获取 objects，供后续业务分支继续处理。
    objects = api._preview_objects(current)
    # 调用 evaluate_content 获取 runtime，供后续业务分支继续处理。
    runtime = await safety.evaluate_content(
        event_db,
        enterprise_id=7,
        policy=objects[0],
        stage="input",
        protocol="openai_chat",
        model="synthetic-model",
        value="synthetic input",
        masking_rules=[],
        detection_rules=[],
        cel_rules=[],
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert calls == ["/7"] and runtime.decision == "allowed"
    # 调用 clear 完成当前阶段的外部交互或状态处理。
    calls.clear()
    # 调用 _run_preview 获取 result，供后续业务分支继续处理。
    result = await api._run_preview(event_db, 7, current, "input", "synthetic-model", "openai_chat", "synthetic input")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert calls == ["/7"] and result["decision"] == "allowed"


# 业务意图：云服务全停用不影响独立的本地检测，也不会产生云服务失败记录。
@pytest.mark.parametrize("endpoint", ["text", "files"])
async def test_skipping_all_cloud_services_still_executes_the_local_model(
    monkeypatch: pytest.MonkeyPatch,
    endpoint: str,
) -> None:
    """云服务全停用不影响独立的本地检测，也不会产生云服务失败记录。"""
    # 调用 Mock 获取 cloud，供后续业务分支继续处理。
    cloud = Mock(side_effect=AssertionError("disabled cloud service called"))
    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, cloud)
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, {"response": json.dumps({"decision": "block"})})
    # 调用 workspace 获取 current，供后续业务分支继续处理。
    current = workspace()
    # 准备 current['providers'][0]['enabled']，作为当前流程的中间状态或输出数据。
    current["providers"][0]["enabled"] = False
    # 调用 update 完成当前阶段的外部交互或状态处理。
    current["policy"].update(local_llm_enabled=True, local_account_pool_id=3, local_collection_id=4)
    # 调用 preview 获取 result，供后续业务分支继续处理。
    result = await preview(monkeypatch, endpoint, "active", current, deepcopy(current))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cloud.call_count == 0
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = result.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["decision"] == "rejected" and data["error_code"] is None
    # 准备 detectors，作为当前流程的中间状态或输出数据。
    detectors = {item["source"]: item for item in data["coverage"]["detectors"]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert detectors["cloud"]["reason"] == "no_providers"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert detectors["local_llm"]["status"] == "matched"


# 业务意图：实际诊断路由只探测所选企业服务，使用固定文本与已有凭据，无需启用检测策略。
@pytest.mark.parametrize("state", ["enabled", "disabled", "foreign", "deleted", "missing", "unsafe_endpoint"])
async def test_explicit_diagnostics_work_for_disabled_services_with_tenant_boundaries(
    event_db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    state: str,
) -> None:
    """实际诊断路由只探测所选企业服务，使用固定文本与已有凭据，无需启用检测策略。"""
    # 调用 create_provider_tables 完成当前阶段的外部交互或状态处理。
    await create_provider_tables(event_db)
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {**api._default_policy(), "enabled": False, "input_validation_enabled": False, "cloud_enabled": False}
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(api.ContentSafetyPolicy(enterprise_id=7, **values))
    # 根据 state != 'missing' 选择对应业务分支。
    if state != "missing":
        # 调用 add 完成当前阶段的外部交互或状态处理。
        event_db.add(
            ContentSafetyProviderConfig(
                id=7,
                enterprise_id=8 if state == "foreign" else 7,
                provider="synthetic",
                enabled=state == "enabled",
                credential_id=3,
                deleted_at=datetime(2026, 9, 1) if state == "deleted" else None,
                public_config={
                    "endpoint": "http://safety.example.test/7"
                    if state == "unsafe_endpoint"
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else "https://safety.example.test/7"
                },
            )
        )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 准备 requests，作为当前流程的中间状态或输出数据。
    requests: list[httpx.Request] = []

    # 业务意图：保留真实探测请求并响应通过。
    def response(request: httpx.Request) -> httpx.Response:
        """保留真实探测请求并响应通过。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        requests.append(request)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": "allow"})

    # 准备 endpoint_validator，作为当前流程的中间状态或输出数据。
    endpoint_validator = safety._validate_provider_endpoint
    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 根据 state == 'unsafe_endpoint' 选择对应业务分支。
    if state == "unsafe_endpoint":
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(safety, "_validate_provider_endpoint", endpoint_validator)
    # 调用 AsyncMock 获取 audit，供后续业务分支继续处理。
    audit = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_audit", audit)
    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router)

    # 业务意图：只连接本例的内存数据库。
    async def database() -> AsyncIterator[AsyncSession]:
        """只连接本例的内存数据库。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield event_db

    # 业务意图：企业主只能诊断企业 7 的服务。
    async def user() -> SimpleNamespace:
        """企业主只能诊断企业 7 的服务。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(id=9, enterprise_id=7, is_admin=lambda: False)

    # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_db] = database
    # 准备 application.dependency_overrides[api.require_admin_or_enter…，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.require_admin_or_enterprise_owner] = user
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        # 调用 post 获取 result，供后续业务分支继续处理。
        result = await client.post(
            "/api/v1/content-safety/providers/7/diagnostics",
            json={"comment": "synthetic diagnostic", "enterprise_id": 7},
        )
    # 根据 state in {'foreign', 'deleted', 'missing'} 选择对应业务分支。
    if state in {"foreign", "deleted", "missing"}:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result.status_code == 404 and requests == []
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        audit.assert_not_awaited()
    # 根据 state == 'unsafe_endpoint' 选择对应业务分支。
    elif state == "unsafe_endpoint":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result.status_code == 200 and result.json()["data"]["status"] == "failed"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert requests == []
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        safety.read_configuration_secret.assert_not_awaited()
        # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
        audit.assert_awaited_once()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result.status_code == 200 and result.json()["data"]["status"] == "success"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len(requests) == 1 and requests[0].url.path == "/7"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert json.loads(requests[0].content)["content"] == "content safety diagnostic"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert requests[0].headers["Authorization"] == f"Bearer {SECRET}"
        # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
        audit.assert_awaited_once()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert audit.call_args.args[4]["provider_id"] == 7
