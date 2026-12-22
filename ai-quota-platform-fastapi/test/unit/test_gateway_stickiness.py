"""Conversation identity, production routing, success boundaries and HTTP affinity regressions."""

# Exercise real gateway components with inert providers; SQL persistence has separate MySQL coverage.
from dataclasses import replace

# 装配 timedelta 依赖，使 test_gateway_stickiness 使用标准接口完成其职责
from datetime import timedelta

# 装配 hashlib 依赖，使 test_gateway_stickiness 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_gateway_stickiness 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_gateway_stickiness 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_gateway_stickiness 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_gateway_stickiness 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_production as production

# 复用真实实现 app.domains.accounting.client_context，避免在本模块复制其规则
from app.domains.accounting.client_context import (
    coding_session_from_snapshot,
    conversation_key_hash,
    forwarding_context,
)

# 复用真实实现 app.domains.supply.stickiness，避免在本模块复制其规则
from app.domains.supply.stickiness import StickyRoute

# 复用真实实现 test.unit.test_be08_gateway_adapters，避免在本模块复制其规则
from test.unit.test_be08_gateway_adapters import _ChunkStream, command, upstream_with_transport

# 复用真实实现 test.unit.test_be08_gateway_production_lifecycle，避免在本模块复制其规则
from test.unit.test_be08_gateway_production_lifecycle import NOW, _lifecycle, _Result, _Session

# 复用真实实现 test.unit.test_supply_scheduler_runtime，避免在本模块复制其规则
from test.unit.test_supply_scheduler_runtime import _request


# Stable synthetic values let tests distinguish requests without retaining real client content.
BODY = {"messages": [{"role": "user", "content": "first question"}]}
# 为 gateway_stickiness 准备 IDENTITY 场景数据
IDENTITY = {"enterprise_id": 7, "access_key_id": 8, "protocol": "openai_chat", "model_id": 5}
# 为 gateway_stickiness 准备 KEY 场景数据
KEY = hashlib.sha256(b"conversation-a").digest()


def test_conversation_digest_is_stable_private_and_scoped() -> None:
    """Appending history preserves affinity while each authorization/model boundary separates it."""
    # Output length is fixed and contains no raw conversation material.
    first = conversation_key_hash(BODY, **IDENTITY)
    # 为 conversation_digest_is_stable_private_and_scoped 准备 later 场景数据
    later = {
        "messages": [
            *BODY["messages"],
            {"role": "assistant", "content": "answer"},
            {"role": "user", "content": "next question"},
        ]
    }
    # 核对 isinstance、first、bytes、len 满足 conversation_digest_is_stable_private_and_scoped 的预期契约
    assert isinstance(first, bytes) and len(first) == 32
    # 核对 first、conversation_key_hash、later、IDENTITY 满足 conversation_digest_is_stable_private_and_scoped 的预期契约
    assert conversation_key_hash(later, **IDENTITY) == first
    # Different clients sharing system pools cannot reuse each other's binding.
    for field, value in [
        ("enterprise_id", 9),
        ("access_key_id", 10),
        ("model_id", 11),
        ("protocol", "anthropic_messages"),
    ]:
        # 核对 first、conversation_key_hash、BODY、field、IDENTITY 满足 conversation_digest_is_stable_private_and_scoped 的预期契约
        assert conversation_key_hash(BODY, **{**IDENTITY, field: value}) != first
    # 核对 conversation_key_hash、IDENTITY 满足 conversation_digest_is_stable_private_and_scoped 的预期契约
    assert conversation_key_hash({"messages": []}, **IDENTITY) is None
    # 核对 first、conversation_key_hash、IDENTITY 满足 conversation_digest_is_stable_private_and_scoped 的预期契约
    assert conversation_key_hash({"input": "first question"}, **IDENTITY) == first


@pytest.mark.parametrize("header", ["x-opencode-session", "x-session-id", "session_id"])
def test_explicit_session_survives_truncated_history(header: str) -> None:
    """A supplied conversation ID takes priority over changing prompt contents."""
    # Two simultaneous conversations beginning with the same text must remain distinguishable.
    with forwarding_context({header: "session-a"}):
        # 为 explicit_session_survives_truncated_history 准备 first 场景数据
        first = conversation_key_hash(BODY, **IDENTITY)
        # 核对 first、conversation_key_hash、IDENTITY 满足 explicit_session_survives_truncated_history 的预期契约
        assert conversation_key_hash({"input": "truncated history"}, **IDENTITY) == first
    # 将数据库操作限定在 forwarding_context({header: 'session-b'}) 的生命周期内，由上下文完成退出处理
    with forwarding_context({header: "session-b"}):
        # 核对 first、conversation_key_hash、BODY、IDENTITY 满足 explicit_session_survives_truncated_history 的预期契约
        assert conversation_key_hash(BODY, **IDENTITY) != first
    # Leaving the request context restores fallback identity instead of leaking the previous client.
    assert conversation_key_hash(BODY, **IDENTITY) != first


@pytest.mark.parametrize(
    "identity",
    [
        {"prompt_cache_key": "session-a"},
        {"metadata": {"session_id": "session-a"}},
        {"metadata": {"conversation_id": "session-a"}},
    ],
)
def test_body_session_identifiers_are_stable(identity: dict) -> None:
    """Supported body metadata identifies a conversation independently of the prompt."""
    # Request bodies may omit an explicit header, including Responses clients.
    assert conversation_key_hash({**BODY, **identity}, **IDENTITY) == conversation_key_hash(
        {"input": "next question", **identity}, **IDENTITY
    )


@pytest.mark.parametrize("value", ["bad\r\nheader", "x" * 257, "", 7, None])
def test_invalid_identity_uses_safe_fallback(value) -> None:
    """Invalid client metadata cannot inject a header or disable an otherwise valid conversation."""
    # Reject bad metadata before hashing it as an explicit session ID.
    assert conversation_key_hash({**BODY, "prompt_cache_key": value}, **IDENTITY) == conversation_key_hash(
        BODY, **IDENTITY
    )


def route_snapshot(candidates: list[dict]) -> dict:
    """Build the same frozen candidate checksum and affinity metadata as admission."""
    # Candidate checksums stay unchanged when selection moves the bound account to the front.
    return {
        "candidate_checksum": hashlib.sha256(
            json.dumps(candidates, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "candidates": candidates,
        "enterprise_id": 7,
        "collection_id": 5,
        "policy_id": 1,
        "policy_revision": 1,
        "sticky_key_hash": KEY.hex(),
    }


def selection_fixture():
    """Two healthy account-model capabilities, with account 3 first in ordinary routing."""
    # Distinct accounts let the regression reproduce recovery of the original preferred account.
    candidates = [
        dict(
            provider_account_id=a,
            provider_id=2,
            provider_model_id=4,
            account_scope_key="enterprise:7",
            provider_scope_key="enterprise:7",
            served_collection_id=5,
            target_pool_id=11,
            collection_source_id=a + 200,
            account_model_binding_id=a + 100,
            provider_model_name="gpt",
            max_concurrency=2,
        )
        for a in (3, 6)
    ]
    # 为 selection_fixture 准备 request 场景数据
    request = SimpleNamespace(
        routing_candidate_snapshot=route_snapshot(candidates), enterprise_id=7, request_id="request-1"
    )
    # 为 selection_fixture 准备 provider 场景数据
    provider = SimpleNamespace(status="active", provider_type="openai_api", scope_key="enterprise:7", enterprise_id=7)
    # 按此处筛选与映射规则准备 accounts，限定后续处理的数据范围
    accounts = {
        a: SimpleNamespace(
            manual_status="enabled",
            provider_id=2,
            provider_scope_key="enterprise:7",
            scope_key="enterprise:7",
            enterprise_id=7,
        )
        for a in (3, 6)
    }
    # 为 selection_fixture 准备 model 场景数据
    model = SimpleNamespace(id=4, is_active=True, availability_status="available", provider_id=2)
    # 为 selection_fixture 准备 capability 场景数据
    capability = SimpleNamespace(is_manually_disabled=False, discovery_status="available", remote_model_id="gpt")
    # 为 selection_fixture 准备 gets 场景数据
    gets = {
        ("Provider", 2): provider,
        ("ProviderModel", 4): model,
        **{("ProviderAccount", a): account for a, account in accounts.items()},
    }

    # 复用真实实现 app.domains.supply.model_identity，避免在本模块复制其规则
    from app.domains.supply.model_identity import binding_endpoint_identity

    # 为 selection_fixture 准备 (provider.id, provider.api_base_url, provider.adapter_… 场景数据
    provider.id, provider.api_base_url, provider.adapter_config = 2, "https://mock.invalid", None
    # 为 selection_fixture 准备 gets['ModelCollection', 5] 场景数据
    gets[("ModelCollection", 5)] = SimpleNamespace(id=5, enterprise_id=7, status="active")
    # 为 selection_fixture 准备 gets['AccountPool', 11] 场景数据
    gets[("AccountPool", 11)] = SimpleNamespace(id=11, enterprise_id=7, provider_id=2, status="active")
    # 逐轮处理 accounts.items，使 selection_fixture 按声明的范围推进
    for a, account in accounts.items():
        # 为 selection_fixture 准备 (account.id, account.base_url, account.credential_id) 场景数据
        account.id, account.base_url, account.credential_id = a, None, None
        # 为 selection_fixture 准备 (account.auth_scheme, account.credential_generation, a… 场景数据
        account.auth_scheme, account.credential_generation, account.availability_mode = "none", 1, "unlimited"
        # 为 selection_fixture 准备 identity 场景数据
        identity = binding_endpoint_identity(account, provider)
        # 为 selection_fixture 准备 gets['ProviderAccountModel', a + 100] 场景数据
        gets[("ProviderAccountModel", a + 100)] = SimpleNamespace(
            id=a + 100,
            enterprise_id=7,
            provider_account_id=a,
            provider_model_id=4,
            provider_id=2,
            is_active=True,
            is_manually_disabled=False,
            discovery_status="available",
            remote_model_id="gpt",
            endpoint_identity=identity,
        )
        # 为 selection_fixture 准备 gets['ModelCollectionSource', a + 200] 场景数据
        gets[("ModelCollectionSource", a + 200)] = SimpleNamespace(
            id=a + 200,
            enterprise_id=7,
            collection_id=5,
            account_model_binding_id=a + 100,
            endpoint_identity=identity,
            status="active",
        )
        # 为 selection_fixture 准备 next((row for row in candidates if row['provider_accou… 场景数据
        next(row for row in candidates if row["provider_account_id"] == a)["endpoint_identity"] = identity
    # 为 selection_fixture 准备 request.routing_candidate_snapshot 场景数据
    request.routing_candidate_snapshot = route_snapshot(candidates)

    # 定义 CandidateSession，集中描述该类型的数据与行为
    class CandidateSession(_Session):
        # 定义异步函数 get，接收 self, model, identity
        async def get(self, model, identity, **kwargs):
            # 将 self.gets.get、model.__name__、identity 交还调用方，作为 get 的处理结果
            return self.gets.get((model.__name__, identity))

        # 定义异步函数 scalar，接收 self, statement
        async def scalar(self, statement):
            # 根据 str、statement 识别可提前完成的路径，避免继续执行后续步骤
            if "account_pool_memberships" in str(statement):
                # 将 此分支约定的值 交还调用方，作为 scalar 的处理结果
                return 1
            # 根据 str、statement 识别可提前完成的路径，避免继续执行后续步骤
            if "sticky_bindings" in str(statement):
                # 将 此分支约定的值 交还调用方，作为 scalar 的处理结果
                return None
            # 将 super(…).scalar、statement、super 交还调用方，作为 scalar 的处理结果
            return await super().scalar(statement)

    # 定义函数 session，接收 used
    def session(used=()):
        # 将 CandidateSession、gets、_Result、used、capability 交还调用方，作为 session 的处理结果
        return CandidateSession([_Result(values=used), _Result(value=capability), _Result(value=capability)], gets=gets)

    # 将 request、accounts、session 交还调用方，作为 selection_fixture 的处理结果
    return request, accounts, session


@pytest.mark.asyncio
async def test_successful_fallback_remains_bound_after_preferred_account_recovers(monkeypatch) -> None:
    """The exact previously broken sequence now returns account 6 on the next request."""
    # Selection alone must never create a binding; only the completion hook updates it.
    request, accounts, sessions = selection_fixture()
    # 为 successful_fallback_remains_bound_after_preferred_account_recovers 准备 lifecycle 场景数据
    lifecycle = _lifecycle()
    # 为 successful_fallback_remains_bound_after_preferred_account_recovers 准备 saved 场景数据
    saved = {}

    # 定义异步函数 load，接收 _session, route, at
    async def load(_session, route, *, at):
        # Persistence itself is exercised against MySQL in the integration test.
        return saved.get(route)

    # 定义异步函数 save，接收 _session, route, account_id, at
    async def save(_session, route, *, account_id, at):
        # 为 save 准备 saved[route] 场景数据
        saved[route] = account_id

    # 为 successful_fallback_remains_bound_after_preferred_account_recovers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(production, "load_sticky_account_id", load)
    # 为 successful_fallback_remains_bound_after_preferred_account_recovers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(production, "save_sticky_binding", save)
    # 为 successful_fallback_remains_bound_after_preferred_account_recovers 准备 accounts[3].manual_status 场景数据
    accounts[3].manual_status = "disabled"
    # 为 successful_fallback_remains_bound_after_preferred_account_recovers 准备 first 场景数据
    first = await lifecycle._select_candidate(sessions(), request, 1, at=NOW)
    # 核对 saved、first 满足 successful_fallback_remains_bound_after_preferred_account_recovers 的预期契约
    assert first["provider_account_id"] == 6 and not saved
    # Successful completion survives a new request object and the absence of ContextVar state.
    await lifecycle._remember_successful_route(
        sessions(),
        request,
        SimpleNamespace(account_id=6, account_scope_key="enterprise:7", target_pool_id=11),
        SimpleNamespace(status_code=200, cancelled_upstream=False, payload={}),
        final_attempt=True,
        at=NOW,
    )
    # 为 successful_fallback_remains_bound_after_preferred_account_recovers 准备 accounts[3].manual_status 场景数据
    accounts[3].manual_status = "enabled"
    # 为 successful_fallback_remains_bound_after_preferred_account_recovers 准备 request.request_id 场景数据
    request.request_id = "request-2"
    # 核对 lifecycle._select_candidate、request、sessions、NOW 满足 successful_fallback_remains_bound_after_preferred_account_…
    assert (await lifecycle._select_candidate(sessions(), request, 1, at=NOW))["provider_account_id"] == 6
    # 核对 request.routing_candidate_snapshot 满足 successful_fallback_remains_bound_after_preferred_account_recovers 的预期契约
    assert request.routing_candidate_snapshot["candidates"][0]["provider_account_id"] == 3
    # Hard account gates and prior-attempt exclusion take precedence over affinity.
    accounts[6].manual_status = "disabled"
    # 核对 lifecycle._select_candidate、request、sessions、NOW 满足 successful_fallback_remains_bound_after_preferred_account_…
    assert (await lifecycle._select_candidate(sessions(), request, 1, at=NOW))["provider_account_id"] == 3
    # 为 successful_fallback_remains_bound_after_preferred_account_recovers 准备 accounts[6].manual_status 场景数据
    accounts[6].manual_status = "enabled"
    # 核对 lifecycle._select_candidate、request、sessions、NOW 满足 successful_fallback_remains_bound_after_preferred_account_…
    assert (await lifecycle._select_candidate(sessions((6,)), request, 2, at=NOW))["provider_account_id"] == 3
    # 通过 saved.clear 维护 test_successful_fallback_remains_bound_after_preferred_account_recovers 的阶段集合，使后续成员处理基于最新状态
    saved.clear()
    # 核对 lifecycle._select_candidate、request、sessions、NOW 满足 successful_fallback_remains_bound_after_preferred_account_…
    assert (await lifecycle._select_candidate(sessions(), request, 1, at=NOW))["provider_account_id"] == 3


@pytest.mark.parametrize(
    "status,cancelled,final,payload,expected",
    [
        (200, False, True, {}, True),
        (201, False, True, {}, True),
        (500, False, True, {}, False),
        (429, False, True, {}, False),
        (None, False, True, {}, False),
        (200, True, True, {}, False),
        (200, False, False, {}, False),
        (200, False, True, {"error": "failed"}, False),
        (200, False, True, {"status": "incomplete"}, False),
    ],
)
@pytest.mark.asyncio
async def test_only_successful_completion_creates_affinity(
    monkeypatch, status, cancelled, final, payload, expected
) -> None:
    """Billed errors, unfinished attempts and cancellation cannot establish a binding."""
    # Match production completion classification independently of its billing state label.
    writer = AsyncMock()
    # 为 only_successful_completion_creates_affinity 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(production, "save_sticky_binding", writer)
    # 为 only_successful_completion_creates_affinity 准备 (request, _accounts, sessions) 场景数据
    request, _accounts, sessions = selection_fixture()
    # 等待 _lifecycle(…)._remember_successful_route 完成 test_only_successful_completion_creates_affinity 此阶段的边界操作
    await _lifecycle()._remember_successful_route(
        sessions(),
        request,
        SimpleNamespace(account_id=6, account_scope_key="enterprise:7", target_pool_id=11),
        SimpleNamespace(status_code=status, cancelled_upstream=cancelled, payload=payload),
        final_attempt=final,
        at=NOW,
    )
    # 核对 writer.await_count、int、expected 满足 only_successful_completion_creates_affinity 的预期契约
    assert writer.await_count == int(expected)


# 验证 scheduler_rejects_system_scope_before_reading_affinity 场景，使用独立测试输入和断言
def test_scheduler_rejects_system_scope_before_reading_affinity():
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 scheduler_rejects_system_scope_before_reading_affinity 通过
    with pytest.raises(ValueError, match="scope_key"):
        # 调用 _request 完成 test_scheduler_rejects_system_scope_before_reading_affinity 此阶段的边界操作
        _request(scope_key="system", sticky_key_hash=KEY)


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.asyncio
async def test_upstream_http_uses_frozen_session_after_context_ends(monkeypatch, streaming: bool) -> None:
    """Both real HTTP adapter paths carry the same identity for different request IDs."""
    # The HTTP transport is in-memory; no credentials or traffic leave this process.
    seen = []

    # 定义函数 handler，接收 request
    def handler(request):
        # 通过 seen.append 维护 handler 的阶段集合，使后续成员处理基于最新状态
        seen.append(request.headers["x-opencode-session"])
        # 根据 streaming 识别可提前完成的路径，避免继续执行后续步骤
        if streaming:
            # 将 httpx.Response、_ChunkStream 交还调用方，作为 handler 的处理结果
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"}, stream=_ChunkStream([b"data: [DONE]\n\n"])
            )
        # 将 httpx.Response 交还调用方，作为 handler 的处理结果
        return httpx.Response(200, json={"usage": {"prompt_tokens": 1, "completion_tokens": 1}})

    # 为 upstream_http_uses_frozen_session_after_context_ends 准备 adapter 场景数据
    adapter = upstream_with_transport(monkeypatch, handler)
    # 为 upstream_http_uses_frozen_session_after_context_ends 准备 original 场景数据
    original = adapter._load_binding

    # 定义异步函数 binding，接收 dispatch
    async def binding(dispatch):
        # Enable the production OpenCode branch without changing any network behavior.
        provider, account, model, credential, policy = await original(dispatch)
        # 为 binding 准备 provider.builtin_provider_code 场景数据
        provider.builtin_provider_code = "opencode_go"
        # 将 provider、account、model、credential、policy 交还调用方，作为 binding 的处理结果
        return provider, account, model, credential, policy

    # 为 upstream_http_uses_frozen_session_after_context_ends 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(adapter, "_load_binding", binding)
    # 为 upstream_http_uses_frozen_session_after_context_ends 准备 frozen 场景数据
    frozen = coding_session_from_snapshot({"sticky_key_hash": KEY.hex()})
    # 逐轮处理 此处限定的输入，使 test_upstream_http_uses_frozen_session_after_context_ends 按声明的范围推进
    for number in (1, 2):
        # 为 upstream_http_uses_frozen_session_after_context_ends 准备 dispatch 场景数据
        dispatch = replace(command(), request_id=f"request-{number}", coding_session=frozen)
        # 依据 streaming 区分处理路径，保证 test_upstream_http_uses_frozen_session_after_context_ends 只执行适用分支
        if streaming:
            # 保留 response 的实际执行结果，供 upstream_http_uses_frozen_session_after_context_ends 核对行为
            response = await adapter.open_stream(dispatch)
            # 核对 chunk、response.iter_bytes 满足 upstream_http_uses_frozen_session_after_context_ends 的预期契约
            assert [chunk async for chunk in response.iter_bytes()]
            # 完成 response.aclose 的资源收尾，避免 test_upstream_http_uses_frozen_session_after_context_ends 结束后继续占用该资源
            await response.aclose()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 adapter.dispatch 完成 test_upstream_http_uses_frozen_session_after_context_ends 此阶段的边界操作
            await adapter.dispatch(dispatch)
    # 核对 seen、frozen 满足 upstream_http_uses_frozen_session_after_context_ends 的预期契约
    assert seen == [frozen, frozen]


@pytest.mark.parametrize(
    "snapshot",
    [
        {},
        {"sticky_key_hash": "bad"},
        {"target_pool_scope_key": "enterprise:bad", "target_pool_id": 1, "sticky_key_hash": KEY.hex()},
    ],
)
def test_legacy_or_invalid_snapshots_cannot_create_bindings(snapshot: dict) -> None:
    """Incomplete historical metadata must not invent a scope or pool."""
    # No malformed route is passed to SQL or interpreted as another tenant.
    assert StickyRoute.from_snapshot(snapshot) is None


@pytest.mark.asyncio
async def test_shared_pool_cache_cannot_override_session_affinity() -> None:
    """A per-session lookup must not reuse another session's cached account preference."""

    # The source result represents the current session; the cache must not be consulted.
    from app.domains.supply.scheduler_runtime.snapshots import SnapshotCandidateRepository

    # 为 shared_pool_cache_cannot_override_session_affinity 准备 source 场景数据
    source = SimpleNamespace(load_candidates=AsyncMock(return_value=("current-session",)))
    # 为 shared_pool_cache_cannot_override_session_affinity 准备 reader 场景数据
    reader = SimpleNamespace(read_candidates=AsyncMock())
    # 为 shared_pool_cache_cannot_override_session_affinity 准备 repository 场景数据
    repository = SnapshotCandidateRepository(
        source,
        reader,
        fallback_timeout=timedelta(seconds=1),
        fallback_limiter=SimpleNamespace(try_acquire=AsyncMock(return_value=True)),
    )
    # 为 shared_pool_cache_cannot_override_session_affinity 准备 request 场景数据
    request = _request(sticky_key_hash=KEY)
    # 核对 repository.load_candidates、request 满足 shared_pool_cache_cannot_override_session_affinity 的预期契约
    assert await repository.load_candidates(request) == ("current-session",)
    # 核对 shared_pool_cache_cannot_override_session_affinity 的调用或失败契约，防止仅返回成功而漏验副作用
    source.load_candidates.assert_awaited_once_with(request)
    # 核对 shared_pool_cache_cannot_override_session_affinity 的调用或失败契约，防止仅返回成功而漏验副作用
    reader.read_candidates.assert_not_awaited()


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.asyncio
async def test_production_admission_freezes_the_scoped_conversation(monkeypatch, streaming: bool) -> None:
    """Exercise actual admission so identity cannot be lost between the HTTP context and storage."""

    # Reuse the existing authentication fixture while keeping all services and SQL inert.
    from app.domains.accounting import gateway_admission as admission

    # 复用真实实现 test.unit.test_be08_gateway_admission_acceptance，避免在本模块复制其规则
    from test.unit.test_be08_gateway_admission_acceptance import Factory, Result, Session, common

    # 为 production_admission_freezes_the_scoped_conversation 准备 (authenticated, _scope, _lease, services) 场景数据
    authenticated, _scope, _lease, services = common()
    # 为 production_admission_freezes_the_scoped_conversation 准备 session 场景数据
    session = Session(results=(Result(scalar=SimpleNamespace(id=4005)),))
    # 为 production_admission_freezes_the_scoped_conversation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(admission.SecurityService, "check_ip_whitelist", AsyncMock(return_value={"passed": True}))
    # 为 production_admission_freezes_the_scoped_conversation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(admission, "validate_content", AsyncMock(return_value={"model": "gpt"}))
    # 为 production_admission_freezes_the_scoped_conversation 准备 alias 场景数据
    alias = SimpleNamespace(
        id=31,
        alias="gpt",
        normalized_alias="gpt",
        client_type="openai_chat",
        normalization_version="alias-v1",
        collection_id=30,
        collection_code="gpt",
        model_family="gpt",
    )
    # 为 production_admission_freezes_the_scoped_conversation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        admission,
        "SqlAlchemyRateCatalogSource",
        lambda _session, _enterprise_id: SimpleNamespace(find_aliases=AsyncMock(return_value=[alias])),
    )
    # 为 production_admission_freezes_the_scoped_conversation 准备 snapshot 场景数据
    snapshot = route_snapshot([{"provider_account_id": 50, "target_pool_id": 11}])
    # 通过 snapshot.pop 维护 test_production_admission_freezes_the_scoped_conversation 的阶段集合，使后续成员处理基于最新状态
    snapshot.pop("sticky_key_hash")
    # 为 production_admission_freezes_the_scoped_conversation 准备 routing 场景数据
    routing = SimpleNamespace(policy_id=1, policy_version=2, candidate_snapshot=snapshot)
    # 为 production_admission_freezes_the_scoped_conversation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        admission,
        "SqlAlchemyRoutingResolver",
        lambda _session: SimpleNamespace(resolve=AsyncMock(return_value=routing)),
    )
    # These constructors are pure contracts; capturing arguments verifies the persisted context boundary.
    monkeypatch.setattr(admission, "AdmissionContext", lambda **values: SimpleNamespace(**values))
    # 为 production_admission_freezes_the_scoped_conversation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(admission, "RequestIdentity", lambda **values: SimpleNamespace(**values))
    # 为 production_admission_freezes_the_scoped_conversation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(admission, "AdmissionCommand", lambda **values: SimpleNamespace(**values))
    # 将数据库操作限定在 forwarding_context({'x-opencode-session': 'privat… 的生命周期内，由上下文完成退出处理
    with forwarding_context({"x-opencode-session": "private-conversation"}):
        # 保留 result 的实际执行结果，供 production_admission_freezes_the_scoped_conversation 核对行为
        result = await admission.ProductionGatewayAdmission(Factory(session), services)(
            raw_key="sk-test",
            body={"model": "gpt"},
            protocol="openai_chat",
            idempotency_key=None,
            client_ip="203.0.113.1",
            stream=streaming,
        )
        # 为 production_admission_freezes_the_scoped_conversation 准备 expected 场景数据
        expected = conversation_key_hash(
            {"model": "gpt"},
            enterprise_id=result.command.identity.enterprise_id,
            access_key_id=authenticated.key.id,
            protocol="openai_chat",
            model_id=30,
        )
    # 为 production_admission_freezes_the_scoped_conversation 准备 frozen 场景数据
    frozen = result.command.context.routing_candidate_snapshot
    # 核对 expected、frozen、expected.hex 满足 production_admission_freezes_the_scoped_conversation 的预期契约
    assert expected is not None and frozen["sticky_key_hash"] == expected.hex()
    # 核对 StickyRoute.from_snapshot、frozen 满足 production_admission_freezes_the_scoped_conversation 的预期契约
    assert StickyRoute.from_snapshot(frozen, pool_id=11) is not None
    # 核对 json.dumps、frozen 满足 production_admission_freezes_the_scoped_conversation 的预期契约
    assert "private-conversation" not in json.dumps(frozen)
    # 核对 routing.candidate_snapshot 满足 production_admission_freezes_the_scoped_conversation 的预期契约
    assert "sticky_key_hash" not in routing.candidate_snapshot
