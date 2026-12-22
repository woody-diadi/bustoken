"""BUG-21：预览按企业与服务标识读取当前凭据，公开快照不保存密钥。"""

# 模块说明：实现 test_content_safety_preview_credentials 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_content_safety_preview_credentials 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 deepcopy 依赖，使 test_content_safety_preview_credentials 使用标准接口完成其职责
from copy import deepcopy

# 装配 datetime 依赖，使 test_content_safety_preview_credentials 使用标准接口完成其职责
from datetime import datetime

# 装配 json 依赖，使 test_content_safety_preview_credentials 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_preview_credentials 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_preview_credentials 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_content_safety_preview_credentials 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_preview_credentials 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.configuration，避免在本模块复制其规则
from app.domains.configuration import secrets

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ContentSafetyProviderConfig

# 复用真实实现 app.domains.credentials.fakes，避免在本模块复制其规则
from app.domains.credentials.fakes import InMemoryCredentialRepository

# 复用真实实现 app.domains.credentials.vault，避免在本模块复制其规则
from app.domains.credentials.vault import CredentialVault

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 app.domains.integrations.content_safety_evidence，避免在本模块复制其规则
from app.domains.integrations.content_safety_evidence import DetectionEvidence

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent
from test.support.content_events import collect_content_event

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Session

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import event_db as event_db

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import REAL_HTTP_CLIENT, SECRET, cloud_transport

# 复用真实实现 test.unit.test_content_safety_provider_selection，避免在本模块复制其规则
from test.unit.test_content_safety_provider_selection import create_provider_tables, workspace

# 复用真实实现 test.unit.test_credential_vault，避免在本模块复制其规则
from test.unit.test_credential_vault import fingerprinter, provider


# 准备 ROTATED_SECRET，作为当前流程的中间状态或输出数据。
ROTATED_SECRET = "synthetic-preview-rotated-key"
# 准备 FOREIGN_SECRET，作为当前流程的中间状态或输出数据。
FOREIGN_SECRET = "synthetic-preview-foreign-key"


# 业务意图：真实路由、SQLite 配置和加密金库；仅替换身份、密钥基础设施、操作日志和网络。
@pytest.fixture
async def preview_env(event_db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[SimpleNamespace]:
    """真实路由、SQLite 配置和加密金库；仅替换身份、密钥基础设施、操作日志和网络。"""
    # 调用 create_provider_tables 完成当前阶段的外部交互或状态处理。
    await create_provider_tables(event_db)
    # 调用 CredentialVault 获取 vault，供后续业务分支继续处理。
    vault = CredentialVault(InMemoryCredentialRepository(), provider(), fingerprinter())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(secrets, "_vault", lambda db: vault)
    # 调用 workspace 获取 snapshot，供后续业务分支继续处理。
    snapshot = workspace()
    # 调用 ContentSafetyPolicy 获取 current，供后续业务分支继续处理。
    current = api.ContentSafetyPolicy(enterprise_id=7, draft_snapshot=deepcopy(snapshot), **snapshot["policy"])
    # 准备 configs，作为当前流程的中间状态或输出数据。
    configs = []
    # 遍历 ((7, 7, SECRET), (8, 8, FOREIGN_SECRET))，逐项执行当前集合的处理逻辑。
    for identifier, enterprise_id, key in ((7, 7, SECRET), (8, 8, FOREIGN_SECRET)):
        # 调用 create_configuration_secret 获取 credential_id，供后续业务分支继续处理。
        credential_id = await secrets.create_configuration_secret(
            event_db,
            enterprise_id=enterprise_id,
            domain="content_safety",
            purpose="api_key",
            label="synthetic preview service",
            secret=key,
        )
        # 调用 ContentSafetyProviderConfig 获取 config，供后续业务分支继续处理。
        config = ContentSafetyProviderConfig(
            id=identifier,
            enterprise_id=enterprise_id,
            credential_id=credential_id,
            **snapshot["providers"][0],
        )
        # 调用 append 完成当前阶段的外部交互或状态处理。
        configs.append(config)
        # 调用 add 完成当前阶段的外部交互或状态处理。
        event_db.add(config)
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(current)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 SimpleNamespace 获取 state，供后续业务分支继续处理。
    state = SimpleNamespace(
        db=event_db,
        policy=current,
        config=configs[0],
        foreign=configs[1],
        requests=[],
        expected_key=SECRET,
        require_auth=True,
        decision="allow",
        evaluations=[],
    )

    # 业务意图：观察真实预览评估结果中的内部证据，预览本身只写操作审计。
    async def evaluate(*args: Any, **kwargs: Any) -> safety.ContentSafetyEvaluation:
        """观察真实预览评估结果中的内部证据，预览本身只写操作审计。"""
        # 调用 evaluate_content 获取 result，供后续业务分支继续处理。
        result = await safety.evaluate_content(*args, **kwargs)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        state.evaluations.append(result)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "evaluate_content", evaluate)

    # 业务意图：保留真实 HTTP 认证头，返回合成回显以验证审计清理。
    def response(request: httpx.Request) -> httpx.Response:
        """保留真实 HTTP 认证头，返回合成回显以验证审计清理。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        state.requests.append(request)
        # 根据 state.require_auth and request.headers.get('Authorization') != f'Bearer {state.ex… 选择对应业务分支。
        if state.require_auth and request.headers.get("Authorization") != f"Bearer {state.expected_key}":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return httpx.Response(401, json={"error": "synthetic authentication required"})
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": state.decision, "echo": state.expected_key})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 调用 AsyncMock 获取 state.read_secret，供后续业务分支继续处理。
    state.read_secret = AsyncMock(wraps=secrets.read_configuration_secret)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "read_configuration_secret", state.read_secret)
    # 调用 AsyncMock 获取 state.audit，供后续业务分支继续处理。
    state.audit = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_audit", state.audit)
    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router)

    # 业务意图：预览和诊断使用同一个隔离企业配置库。
    async def database() -> AsyncIterator[AsyncSession]:
        """预览和诊断使用同一个隔离企业配置库。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield event_db

    # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_db] = database
    # 准备 application.dependency_overrides[api.require_admin_or_enter…，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.require_admin_or_enterprise_owner] = lambda: SimpleNamespace(
        id=9,
        enterprise_id=7,
        is_admin=lambda: False,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with REAL_HTTP_CLIENT(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        # 准备 state.client，作为当前流程的中间状态或输出数据。
        state.client = client
        # 执行当前表达式，保持其副作用和初始化时序。
        yield state


# 业务意图：通过公开接口分别提交文本或文件，不绕过快照清洗和企业权限。
async def send_preview(env: SimpleNamespace, endpoint: str = "text", version: str = "draft") -> httpx.Response:
    """通过公开接口分别提交文本或文件，不绕过快照清洗和企业权限。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {"policy_version": version, "stage": "input", "model": "synthetic-model"}
    # 根据 endpoint == 'text' 选择对应业务分支。
    if endpoint == "text":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await env.client.post(
            "/api/v1/content-safety/previews/text", json={**values, "content": "synthetic input"}
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await env.client.post(
        "/api/v1/content-safety/previews/files",
        data=values,
        files={"file": ("input.txt", b"synthetic input", "text/plain")},
    )


# 业务意图：两种预览均携带当前企业密钥；轮换后立即生效，诊断及正式检测保持一致。
@pytest.mark.parametrize("endpoint", ["text", "files"])
@pytest.mark.parametrize("version", ["active", "draft"])
@pytest.mark.parametrize("failure_mode", ["continue", "block"])
async def test_preview_uses_saved_key_and_observes_rotation(
    preview_env: SimpleNamespace,
    endpoint: str,
    version: str,
    failure_mode: str,
) -> None:
    """两种预览均携带当前企业密钥；轮换后立即生效，诊断及正式检测保持一致。"""
    # 准备 env，作为当前流程的中间状态或输出数据。
    env = preview_env
    # 调用 deepcopy 获取 draft，供后续业务分支继续处理。
    draft = deepcopy(env.policy.draft_snapshot)
    # 准备 draft['policy']['cloud_failure_mode']，作为当前流程的中间状态或输出数据。
    draft["policy"]["cloud_failure_mode"] = failure_mode
    # 准备 env.policy.draft_snapshot，作为当前流程的中间状态或输出数据。
    env.policy.draft_snapshot = draft
    # 准备 env.policy.cloud_failure_mode，作为当前流程的中间状态或输出数据。
    env.policy.cloud_failure_mode = failure_mode
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await env.db.commit()
    # 调用 deepcopy 获取 before，供后续业务分支继续处理。
    before = deepcopy(draft)
    # 遍历 (SECRET, ROTATED_SECRET)，逐项执行当前集合的处理逻辑。
    for key in (SECRET, ROTATED_SECRET):
        # 根据 key == ROTATED_SECRET 选择对应业务分支。
        if key == ROTATED_SECRET:
            # 调用 put 获取 result，供后续业务分支继续处理。
            result = await env.client.put(
                "/api/v1/content-safety/providers/7/credential", json={"api_key": key, "comment": "synthetic rotation"}
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert result.status_code == 200, result.text
            # 准备 env.expected_key，作为当前流程的中间状态或输出数据。
            env.expected_key = key
        # 调用 send_preview 获取 result，供后续业务分支继续处理。
        result = await send_preview(env, endpoint, version)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result.status_code == 200
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result.json()["data"]["decision"] == "allowed"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result.json()["data"]["error_code"] is None
        # 保证内部不变量成立，避免无效状态继续传播。
        assert env.requests[-1].headers["Authorization"] == f"Bearer {key}"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert key not in result.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert env.read_secret.await_count == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert env.policy.draft_snapshot == before
    # 调用 _active_snapshot 获取 (_, active)，供后续业务分支继续处理。
    _, active = await api._active_snapshot(env.db, 7)
    # 调用 _clean_workspace 获取 cleaned，供后续业务分支继续处理。
    cleaned = api._clean_workspace(active)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert active["providers"][0]["credential_configured"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all("credential_id" not in row and "secret" not in row for row in cleaned["providers"])
    # 调用 post 获取 diagnostic，供后续业务分支继续处理。
    diagnostic = await env.client.post(
        "/api/v1/content-safety/providers/7/diagnostics", json={"comment": "synthetic diagnostic"}
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert diagnostic.status_code == 200 and diagnostic.json()["data"]["status"] == "success"
    # 调用 evaluate_content 获取 runtime，供后续业务分支继续处理。
    runtime = await safety.evaluate_content(
        env.db,
        enterprise_id=7,
        policy=env.policy,
        stage="input",
        protocol="openai_chat",
        model="synthetic-model",
        value="synthetic input",
        masking_rules=[],
        detection_rules=[],
        cel_rules=[],
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert runtime.decision == "allowed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert env.requests[-1].headers["Authorization"] == f"Bearer {ROTATED_SECRET}"
    # 遍历 env.read_secret.await_args_list，逐项执行当前集合的处理逻辑。
    for call in env.read_secret.await_args_list:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert call.kwargs["enterprise_id"] == 7
        # 保证内部不变量成立，避免无效状态继续传播。
        assert call.kwargs["credential_id"] == env.config.credential_id
        # 保证内部不变量成立，避免无效状态继续传播。
        assert call.kwargs["domain"] == "content_safety" and call.kwargs["purpose"] == "api_key"
    # 调用 _write_content_event 完成当前阶段的外部交互或状态处理。
    await collect_content_event(
        env.db, safety._write_content_event,
        result=runtime,
        enterprise_id=7,
        user_id=9,
        access_key_id=11,
        request_id="synthetic-credential-event",
        protocol="openai_chat",
        model="synthetic-model",
        stage="input",
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await env.db.commit()
    # 调用 all 获取 events，供后续业务分支继续处理。
    events = (await env.db.execute(select(ContentValidationEvent))).scalars().all()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert events
    # 调用 dumps 获取 evidence，供后续业务分支继续处理。
    evidence = json.dumps([event.provider_response_json for event in [*events, *env.evaluations]])
    # 准备 public_and_audit，作为当前流程的中间状态或输出数据。
    public_and_audit = json.dumps(active) + str(env.audit.await_args_list)
    # 遍历 (SECRET, ROTATED_SECRET, FOREIGN_SECRET)，逐项执行当前集合的处理逻辑。
    for key in (SECRET, ROTATED_SECRET, FOREIGN_SECRET):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert key not in evidence and key not in public_and_audit


# 业务意图：草稿启用/恢复同名服务时保留草稿地址、超时和提示词，只复用发布时会保留的凭据。
@pytest.mark.parametrize("saved_state", ["enabled", "disabled", "deleted"])
async def test_draft_keeps_its_config_and_matches_publish_identity(
    preview_env: SimpleNamespace,
    saved_state: str,
) -> None:
    """草稿启用/恢复同名服务时保留草稿地址、超时和提示词，只复用发布时会保留的凭据。"""
    # 准备 env，作为当前流程的中间状态或输出数据。
    env = preview_env
    # 准备 env.config.enabled，作为当前流程的中间状态或输出数据。
    env.config.enabled = saved_state == "enabled"
    # 准备 env.config.deleted_at，作为当前流程的中间状态或输出数据。
    env.config.deleted_at = datetime(2026, 9, 1) if saved_state == "deleted" else None
    # 调用 deepcopy 获取 draft，供后续业务分支继续处理。
    draft = deepcopy(env.policy.draft_snapshot)
    # 调用 update 完成当前阶段的外部交互或状态处理。
    draft["providers"][0].update(
        provider="  cloud-7  ",
        id=8,
        credential_id=env.foreign.credential_id,
        credential_configured=False,
        public_config={"endpoint": "https://safety.example.test/draft", "timeout_ms": 2700},
    )
    # 调用 update 完成当前阶段的外部交互或状态处理。
    draft["policy"].update(system_prompt="draft system", review_prompt="draft review")
    # 准备 env.policy.draft_snapshot，作为当前流程的中间状态或输出数据。
    env.policy.draft_snapshot = draft
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await env.db.commit()
    # 调用 send_preview 获取 result，供后续业务分支继续处理。
    result = await send_preview(env)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status_code == 200 and result.json()["data"]["decision"] == "allowed"
    # 准备 request，作为当前流程的中间状态或输出数据。
    request = env.requests[-1]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request.url.path == "/draft" and request.extensions["timeout"]["read"] == 2.7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request.headers["Authorization"] == f"Bearer {SECRET}"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json.loads(request.content)["system_prompt"] == "draft system"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json.loads(request.content)["review_prompt"] == "draft review"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert env.config.public_config["endpoint"].endswith("/7") and env.policy.draft_snapshot == draft
    # 发布以企业 + 去空白 provider 复用原行，恢复软删除项也保留其凭据。
    await api._sync_providers(env.db, 7, api._clean_workspace(draft)["providers"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert env.config.credential_id == env.read_secret.await_args.kwargs["credential_id"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert env.config.deleted_at is None and env.config.enabled is True


# 业务意图：没有本企业已存凭据的服务可以匿名访问，传入其他企业 ID 或同名项不能借用其密钥。
@pytest.mark.parametrize("case", ["no_binding", "new_service", "foreign_only"])
async def test_unconfigured_preview_does_not_borrow_foreign_credentials(
    preview_env: SimpleNamespace, case: str
) -> None:
    """没有本企业已存凭据的服务可以匿名访问，传入其他企业 ID 或同名项不能借用其密钥。"""
    # 准备 env，作为当前流程的中间状态或输出数据。
    env = preview_env
    # 准备 env.require_auth，作为当前流程的中间状态或输出数据。
    env.require_auth = False
    # 调用 deepcopy 获取 draft，供后续业务分支继续处理。
    draft = deepcopy(env.policy.draft_snapshot)
    # 根据 case == 'no_binding' 选择对应业务分支。
    if case == "no_binding":
        # 准备 env.config.credential_id，作为当前流程的中间状态或输出数据。
        env.config.credential_id = None
    # 根据 case == 'new_service' 选择对应业务分支。
    elif case == "new_service":
        # 准备 draft['providers'][0]['provider']，作为当前流程的中间状态或输出数据。
        draft["providers"][0]["provider"] = "new-provider"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 delete 完成当前阶段的外部交互或状态处理。
        await env.db.delete(env.config)
    # 调用 update 完成当前阶段的外部交互或状态处理。
    draft["providers"][0].update(id=8, credential_id=env.foreign.credential_id, credential_configured=True)
    # 准备 env.policy.draft_snapshot，作为当前流程的中间状态或输出数据。
    env.policy.draft_snapshot = draft
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await env.db.commit()
    # 调用 send_preview 获取 result，供后续业务分支继续处理。
    result = await send_preview(env)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status_code == 200 and result.json()["data"]["decision"] == "allowed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(env.requests) == 1 and "Authorization" not in env.requests[0].headers
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    env.read_secret.assert_not_awaited()


# 业务意图：不存在或越权的金库绑定记为真实失败；继续时后续服务仍检测，禁止无凭据重试。
@pytest.mark.parametrize("endpoint", ["text", "files"])
@pytest.mark.parametrize("failure_mode", ["continue", "block"])
@pytest.mark.parametrize("failure", ["missing", "foreign_binding"])
async def test_unreadable_preview_key_follows_failure_policy_without_anonymous_retry(
    preview_env: SimpleNamespace,
    endpoint: str,
    failure_mode: str,
    failure: str,
) -> None:
    """不存在或越权的金库绑定记为真实失败；继续时后续服务仍检测，禁止无凭据重试。"""
    # 准备 env，作为当前流程的中间状态或输出数据。
    env = preview_env
    # 准备 env.config.credential_id，作为当前流程的中间状态或输出数据。
    env.config.credential_id = 999 if failure == "missing" else env.foreign.credential_id
    # 调用 deepcopy 获取 draft，供后续业务分支继续处理。
    draft = deepcopy(env.policy.draft_snapshot)
    # 准备 draft['policy']['cloud_failure_mode']，作为当前流程的中间状态或输出数据。
    draft["policy"]["cloud_failure_mode"] = failure_mode
    # 准备 draft['providers'][1]['enabled']，作为当前流程的中间状态或输出数据。
    draft["providers"][1]["enabled"] = True
    # 准备 env.policy.draft_snapshot，作为当前流程的中间状态或输出数据。
    env.policy.draft_snapshot = draft
    # 准备 env.require_auth，作为当前流程的中间状态或输出数据。
    env.require_auth = False
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await env.db.commit()
    # 调用 send_preview 获取 result，供后续业务分支继续处理。
    result = await send_preview(env, endpoint)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status_code == 200
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = result.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["decision"] == ("allowed" if failure_mode == "continue" else "rejected")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["error_code"] == "content_provider_unavailable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [request.url.path for request in env.requests] == (["/8"] if failure_mode == "continue" else [])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert env.read_secret.await_count == 1
    # 调用 next 获取 cloud，供后续业务分支继续处理。
    cloud = next(item for item in data["coverage"]["detectors"] if item["source"] == "cloud")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cloud["status"] == "error"
    # 准备 attempts，作为当前流程的中间状态或输出数据。
    attempts = env.evaluations[-1].provider_response_json["attempts"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempts[0]["status"] == "error" and attempts[0]["provider"] == "cloud-7"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempts[0]["http_status"] is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert FOREIGN_SECRET not in json.dumps(attempts) and FOREIGN_SECRET not in result.text


# 业务意图：总开关、类型筛选和 OR 短路发生在凭据查询前，跳过服务不会触碰金库。
@pytest.mark.parametrize(
    "case", ["policy_disabled", "cloud_disabled", "service_disabled", "non_cloud", "short_circuit"]
)
async def test_skipped_preview_services_do_not_resolve_credentials(
    preview_env: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    # 匹配此模式时执行对应分支；守卫条件仍须成立
    case: str,
) -> None:
    """总开关、类型筛选和 OR 短路发生在凭据查询前，跳过服务不会触碰金库。"""
    # 准备 env，作为当前流程的中间状态或输出数据。
    env = preview_env
    # 调用 deepcopy 获取 draft，供后续业务分支继续处理。
    draft = deepcopy(env.policy.draft_snapshot)
    # 根据 case == 'policy_disabled' 选择对应业务分支。
    if case == "policy_disabled":
        # 准备 draft['policy']['enabled']，作为当前流程的中间状态或输出数据。
        draft["policy"]["enabled"] = False
    # 根据 case == 'cloud_disabled' 选择对应业务分支。
    elif case == "cloud_disabled":
        # 准备 draft['policy']['cloud_enabled']，作为当前流程的中间状态或输出数据。
        draft["policy"]["cloud_enabled"] = False
    # 根据 case == 'service_disabled' 选择对应业务分支。
    elif case == "service_disabled":
        # 准备 draft['providers'][0]['enabled']，作为当前流程的中间状态或输出数据。
        draft["providers"][0]["enabled"] = False
    # 根据 case == 'non_cloud' 选择对应业务分支。
    elif case == "non_cloud":
        # 准备 draft['providers'][0]['public_config']['tier']，作为当前流程的中间状态或输出数据。
        draft["providers"][0]["public_config"]["tier"] = "local"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 draft['providers'][1]['enabled']，作为当前流程的中间状态或输出数据。
        draft["providers"][1]["enabled"] = True
        # 调用 reverse 完成当前阶段的外部交互或状态处理。
        draft["providers"].reverse()
        # 准备 env.decision，作为当前流程的中间状态或输出数据。
        env.decision = "block"
        # 准备 env.require_auth，作为当前流程的中间状态或输出数据。
        env.require_auth = False
    # 准备 env.policy.draft_snapshot，作为当前流程的中间状态或输出数据。
    env.policy.draft_snapshot = draft
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await env.db.commit()
    # 准备 original_execute，作为当前流程的中间状态或输出数据。
    original_execute = env.db.execute
    # 准备 lookups，作为当前流程的中间状态或输出数据。
    lookups = []

    # 业务意图：记录只取凭据引用的查询，避免把工作区公开配置读取误算成密钥解析。
    async def execute(statement: Any, *args: Any, **kwargs: Any) -> Any:
        """记录只取凭据引用的查询，避免把工作区公开配置读取误算成密钥解析。"""
        # 根据 str(statement).startswith('SELECT content_safety_provider_configs.credential_id') 选择对应业务分支。
        if str(statement).startswith("SELECT content_safety_provider_configs.credential_id"):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            lookups.append(statement)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await original_execute(statement, *args, **kwargs)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(env.db, "execute", execute)
    # 调用 send_preview 获取 result，供后续业务分支继续处理。
    result = await send_preview(env)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(lookups) == len(env.requests) == int(case == "short_circuit")
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    env.read_secret.assert_not_awaited()


# 业务意图：引用查询失败也进入单服务证据和失败策略，不发送匿名请求、不泄漏异常正文。
@pytest.mark.parametrize("failure_mode", ["continue", "block"])
async def test_reference_lookup_failure_is_recorded_as_a_service_failure(
    monkeypatch: pytest.MonkeyPatch,
    failure_mode: str,
) -> None:
    """引用查询失败也进入单服务证据和失败策略，不发送匿名请求、不泄漏异常正文。"""
    # 调用 workspace 获取 snapshot，供后续业务分支继续处理。
    snapshot = workspace()
    # 准备 snapshot['policy']['cloud_failure_mode']，作为当前流程的中间状态或输出数据。
    snapshot["policy"]["cloud_failure_mode"] = failure_mode
    # 调用 _preview_objects 获取 (current_policy, _, _, _, configs)，供后续业务分支继续处理。
    current_policy, _, _, _, configs = api._preview_objects(snapshot)
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session()
    # 调用 AsyncMock 获取 session.execute，供后续业务分支继续处理。
    session.execute = AsyncMock(side_effect=RuntimeError(SECRET))
    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, lambda request: pytest.fail("anonymous retry must not occur"))
    # 调用 DetectionEvidence 获取 evidence，供后续业务分支继续处理。
    evidence = DetectionEvidence()
    # 调用 _provider_decisions 获取 results，供后续业务分支继续处理。
    results = await safety._provider_decisions(
        session,
        policy=current_policy,
        enterprise_id=7,
        stage="input",
        text="synthetic input",
        model="synthetic-model",
        protocol="openai_chat",
        configs=configs,
        evidence=evidence,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert results[0][1] == {
        "decision": "error",
        "error_code": "content_provider_unavailable",
        "failure_mode": failure_mode,
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert evidence.attempts[0]["provider"] == "cloud-7" and evidence.attempts[0]["status"] == "error"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert SECRET not in json.dumps(evidence.attempts)
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    safety.read_configuration_secret.assert_not_awaited()
