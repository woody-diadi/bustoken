"""覆盖测试模块 test be08 gateway admission acceptance 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_gateway_admission_acceptance 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_gateway_admission_acceptance 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 SimpleNamespace 依赖，使 test_be08_gateway_admission_acceptance 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_gateway_admission_acceptance 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_gateway_admission_acceptance 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_admission as admission

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError

# 复用真实实现 app.domains.accounting.gateway_admission，避免在本模块复制其规则
from app.domains.accounting.gateway_admission import (
    ProductionGatewayAdmission,
    SqlAlchemyRoutingResolver,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 9, 3, tzinfo=UTC)


# 业务意图：封装测试场景使用的类型 Result 状态、数据或协议替身。
class Result:
    """封装测试场景使用的类型 Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows=(), scalar=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)
        # 准备 self.scalar，作为当前流程的中间状态或输出数据。
        self.scalar = scalar

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalar


# 业务意图：封装测试场景使用的类型 Session 状态、数据或协议替身。
class Session:
    """封装测试场景使用的类型 Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results=(), gets=None, scalar=NOW):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 准备 self.gets，作为当前流程的中间状态或输出数据。
        self.gets = gets or {}
        # 准备 self.scalar_value，作为当前流程的中间状态或输出数据。
        self.scalar_value = scalar
        # 准备 self.commits，作为当前流程的中间状态或输出数据。
        self.commits = 0

    # 业务意图：为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。
    async def __aenter__(self):
        """为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。
    async def __aexit__(self, *_args):
        """为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.results.pop(0)

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, model, identity, **_kwargs):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.gets.get((model.__name__, identity))

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalar_value

    # 业务意图：为测试场景构造 方法 commit 所需的输入、状态或替身。
    async def commit(self):
        """为测试场景构造 方法 commit 所需的输入、状态或替身。"""
        # 准备 self.commits，作为当前流程的中间状态或输出数据。
        self.commits += 1


# 业务意图：封装测试场景使用的类型 Factory 状态、数据或协议替身。
class Factory:
    """封装测试场景使用的类型 Factory 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, session):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.session，作为当前流程的中间状态或输出数据。
        self.session = session

    # 业务意图：为测试场景构造 方法 __call__ 所需的输入、状态或替身。
    def __call__(self):
        """为测试场景构造 方法 __call__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.session


# 业务意图：为测试场景构造 方法 routing_rows 所需的输入、状态或替身。
def routing_rows(*, provider_type="openai"):
    """为测试场景构造 方法 routing_rows 所需的输入、状态或替身。"""
    # 调用 SimpleNamespace 获取 policy，供后续业务分支继续处理。
    policy = SimpleNamespace(
        id=1,
        revision=2,
        publication_version=None,
        code="default",
        name="Default",
        scope_key="enterprise:7",
        enabled=True,
        priority=100,
        condition_config={},
        condition_type="default",
        source_model=None,
        target_pool_id=10,
        target_provider_id=20,
        traffic_percent=100,
    )
    # 调用 SimpleNamespace 获取 pool，供后续业务分支继续处理。
    pool = SimpleNamespace(id=10, scope_key="enterprise:7", status="active", provider_id=20)
    # 调用 SimpleNamespace 获取 model，供后续业务分支继续处理。
    model = SimpleNamespace(id=40, model_name="gpt", collection_id=30)
    # 调用 SimpleNamespace 获取 membership，供后续业务分支继续处理。
    membership = SimpleNamespace(priority_override=None)
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(
        id=50,
        scope_key="enterprise:7",
        priority=5,
        max_concurrency=3,
        availability_mode="quota_aware",
        unknown_usage_sla_seconds=60,
    )
    # 调用 SimpleNamespace 获取 provider，供后续业务分支继续处理。
    provider = SimpleNamespace(
        id=20,
        scope_key="enterprise:7",
        provider_type=provider_type,
        adapter_config={},
    )
    # 调用 SimpleNamespace 获取 account_model，供后续业务分支继续处理。
    account_model = SimpleNamespace(
        provider_model_id=40,
        remote_model_id="account-remote-gpt",
        is_manually_disabled=False,
        discovery_status="available",
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return policy, pool, model, (membership, account, provider, account_model)


# 业务意图：验证 方法 test_routing_resolution_builds_sorted_candidate_snapshot 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_routing_resolution_builds_sorted_candidate_snapshot(monkeypatch):

    # 装配 AsyncMock 依赖，使 test_routing_resolution_builds_sorted_candidate_snapshot 使用标准接口完成其职责
    from unittest.mock import AsyncMock

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import collection_candidates
    # 为 routing_resolution_builds_sorted_candidate_snapshot 准备 (policy, *_) 场景数据
    policy, *_ = routing_rows()
    # 为 routing_resolution_builds_sorted_candidate_snapshot 准备 candidate 场景数据
    candidate = {"provider_id": 20, "provider_account_id": 50,
                 "target_pool_id": 10, "target_id": "primary",
                 "account_model_binding_id": 41, "collection_source_id": 42,
                 "provider_model_name": "account-remote-gpt", "served_collection_id": 30}
    # 为 routing_resolution_builds_sorted_candidate_snapshot 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(collection_candidates, "resolve_collection_candidates", AsyncMock(return_value=[candidate]))
    # 为 routing_resolution_builds_sorted_candidate_snapshot 准备 collection 场景数据
    collection = SimpleNamespace(enterprise_id=7, status="active", version=3)
    # 为 routing_resolution_builds_sorted_candidate_snapshot 准备 session 场景数据
    session = Session(results=(Result((policy,)),), gets={("ModelCollection",30): collection})
    # 保留 result 的实际执行结果，供 routing_resolution_builds_sorted_candidate_snapshot 核对行为
    result = await SqlAlchemyRoutingResolver(session).resolve(enterprise_id=7, access_key_id=40,
        source_collection_id=30, requested_model="gpt", protocol="openai_chat", at=NOW)
    # 核对 result.policy_id、result.policy_version 满足 routing_resolution_builds_sorted_candidate_snapshot 的预期契约
    assert result.policy_id == 1 and result.policy_version == 2
    # 核对 result.candidate_snapshot、candidate 满足 routing_resolution_builds_sorted_candidate_snapshot 的预期契约
    assert result.candidate_snapshot["candidates"] == [{**candidate, "collection_version":3}]


# 验证 routing_resolution_fails_closed_for_each_unavailable_stage 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_routing_resolution_fails_closed_for_each_unavailable_stage(monkeypatch):

    # 装配 AsyncMock 依赖，使 test_routing_resolution_fails_closed_for_each_unavailable_stage 使用标准接口完成其职责
    from unittest.mock import AsyncMock

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import collection_candidates
    # 为 routing_resolution_fails_closed_for_each_unavailable_stage 准备 (policy, *_) 场景数据
    policy, *_ = routing_rows()
    # 为 routing_resolution_fails_closed_for_each_unavailable_stage 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(collection_candidates, "resolve_collection_candidates", AsyncMock(return_value=[]))
    # 为 routing_resolution_fails_closed_for_each_unavailable_stage 准备 active 场景数据
    active = SimpleNamespace(enterprise_id=7,status="active",version=1)
    # 逐轮处理 active、policy、SimpleNamespace，使 test_routing_resolution_fails_closed_for_each_unavailable_stage 按声明的范围推进
    for rows, collection, code in [
        ((), active, "routing_policy_unavailable"),
        ((policy,), None, "collection_unavailable"),
        ((policy,), SimpleNamespace(enterprise_id=8,status="active"), "collection_unavailable"),
        ((policy,), SimpleNamespace(enterprise_id=7,status="disabled"), "collection_unavailable"),
        ((policy,), active, "no_schedulable_account"),
    ]:
        # 为 routing_resolution_fails_closed_for_each_unavailable_stage 准备 session 场景数据
        session=Session(results=(Result(rows),),gets={("ModelCollection",30):collection})
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 routing_resolution_fails_closed_for_each_unavailable_stage 通过
        with pytest.raises(GatewayError,match=code):
            # 等待 SqlAlchemyRoutingResolver(…).resolve 完成 test_routing_resolution_fails_closed_for_each_unavailable_stag…
            await SqlAlchemyRoutingResolver(session).resolve(enterprise_id=7,access_key_id=40,
                source_collection_id=30,requested_model="gpt",protocol="openai_chat",at=NOW)


# 业务意图：为测试场景构造 方法 common 所需的输入、状态或替身。
def common():
    """为测试场景构造 方法 common 所需的输入、状态或替身。"""
    # 调用 SimpleNamespace 获取 authenticated，供后续业务分支继续处理。
    authenticated = SimpleNamespace(
        key=SimpleNamespace(id=40, enterprise_id=7),
        user=SimpleNamespace(id=100, requests_per_minute=20, max_concurrency=2),
    )
    # 调用 SimpleNamespace 获取 scope，供后续业务分支继续处理。
    scope = SimpleNamespace(
        user_id=100,
        user_primary_department_id=10,
        accounting_scope="project",
        department_id=None,
        project_id=20,
        project_department_allocation_id=30,
    )
    # 调用 SimpleNamespace 获取 lease，供后续业务分支继续处理。
    lease = SimpleNamespace(id="limit-lease")
    # 准备 services，作为当前流程的中间状态或输出数据。
    services = {
        "access_keys": SimpleNamespace(authenticate=AsyncMock(return_value=authenticated)),
        "scope_resolver": SimpleNamespace(resolve=AsyncMock(return_value=scope)),
        "user_request_limiter": SimpleNamespace(acquire=AsyncMock(return_value=lease), release=AsyncMock()),
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return authenticated, scope, lease, services


# 业务意图：验证 方法 test_production_admission_authenticates_secures_limits_values_and_routes 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(("max_attempts", "reservation_seconds"), [(3, 600), (4, 90)])
async def test_production_admission_authenticates_secures_limits_values_and_routes(
    monkeypatch: pytest.MonkeyPatch,
    max_attempts: int,
    reservation_seconds: int,
) -> None:
    """验证 方法 test_production_admission_authenticates_secures_limits_values_and_routes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 common 获取 (authenticated, _scope, lease, services)，供后续业务分支继续处理。
    monkeypatch.setattr(admission.settings, "GATEWAY_MAX_BILLABLE_ATTEMPTS", max_attempts)
    # 为 production_admission_authenticates_secures_limits_values_and_routes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(admission.settings, "GATEWAY_QUOTA_RESERVATION_SECONDS", reservation_seconds)
    # 为 production_admission_authenticates_secures_limits_values_and_routes 准备 (authenticated, _scope, lease, services)…
    authenticated, _scope, lease, services = common()
    # 调用 SimpleNamespace 获取 quota_account，供后续业务分支继续处理。
    quota_account = SimpleNamespace(id=4005)
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(results=(Result(scalar=quota_account),))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        admission.SecurityService,
        "check_ip_whitelist",
        AsyncMock(return_value={"passed": True}),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(admission, "validate_content", AsyncMock(return_value={"model": "gpt"}))
    # 调用 SimpleNamespace 获取 alias，供后续业务分支继续处理。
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
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        admission,
        "SqlAlchemyRateCatalogSource",
        lambda _session, _enterprise: SimpleNamespace(find_aliases=AsyncMock(return_value=[alias])),
    )
    # 调用 SimpleNamespace 获取 routing，供后续业务分支继续处理。
    routing = SimpleNamespace(
        policy_id=1,
        policy_version=2,
        candidate_snapshot={"candidates": [{"provider_account_id": 50}]},
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        admission,
        "SqlAlchemyRoutingResolver",
        lambda _session: SimpleNamespace(resolve=AsyncMock(return_value=routing)),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(admission, "AdmissionContext", lambda **values: SimpleNamespace(**values))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(admission, "RequestIdentity", lambda **values: SimpleNamespace(**values))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(admission, "AdmissionCommand", lambda **values: SimpleNamespace(**values))

    # 调用 外部操作 获取 result，供后续业务分支继续处理。
    result = await ProductionGatewayAdmission(Factory(session), services)(
        raw_key="sk-test",
        body={"model": "gpt"},
        protocol="openai_chat",
        idempotency_key=None,
        client_ip="203.0.113.1",
        stream=True,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.authenticated is authenticated and result.user_limit_lease is lease
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.command.context.quota_account_id == 4005
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.command.context.routing_policy_version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.command.pricing_input.collection_alias.collection.id == 30
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 1
    # 准入后更改配置也不能重写这次请求的冻结策略。
    monkeypatch.setattr(admission.settings, "GATEWAY_MAX_BILLABLE_ATTEMPTS", max_attempts + 2)
    # 核对 result.command.context.max_billable_attempts、max_attempts 满足 production_admission_authenticates_secures_limits…
    assert result.command.context.max_billable_attempts == max_attempts
    # 核对 max_attempts、result.command.request_snapshot 满足 production_admission_authenticates_secures_limits_values_and_r…
    assert result.command.request_snapshot["retry_policy"]["max_billable_attempts"] == max_attempts
    # 核对 result.command.request_snapshot、BinOp.isoformat、NOW、timedelta、re… 满足 production_admission_authenticates_secure…
    assert (
        result.command.request_snapshot["reservation_expires_at"]
        == (NOW + timedelta(seconds=reservation_seconds)).isoformat()
    )


# 业务意图：验证 方法 test_production_admission_rejects_unsupported_protocol_and_missing_ip 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_production_admission_rejects_unsupported_protocol_and_missing_ip() -> None:
    """验证 方法 test_production_admission_rejects_unsupported_protocol_and_missing_ip 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 common 获取 (_authenticated, _scope, _lease, services)，供后续业务分支继续处理。
    _authenticated, _scope, _lease, services = common()
    # 调用 ProductionGatewayAdmission 获取 gateway，供后续业务分支继续处理。
    gateway = ProductionGatewayAdmission(Factory(Session()), services)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="client_protocol_unsupported"):
        # 调用 gateway 完成当前阶段的外部交互或状态处理。
        await gateway(
            raw_key="key",
            body={},
            protocol="unknown",
            idempotency_key=None,
            client_ip="203.0.113.1",
            stream=False,
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="client_ip_required"):
        # 调用 gateway 完成当前阶段的外部交互或状态处理。
        await gateway(
            raw_key="key",
            body={},
            protocol="openai_chat",
            idempotency_key=None,
            client_ip=None,
            stream=False,
        )


@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
async def test_limiter_unavailable_prevents_valuation_and_admission(
    monkeypatch: pytest.MonkeyPatch, protocol: str
) -> None:
    """A shared limiter failure cannot reach pricing, routing or durable admission."""

    # 保留生产准入流程，只有外部端口使用替身。
    from app.domains.platform.services.user_request_limiter import UserLimitBackendUnavailableError

    # 为 limiter_unavailable_prevents_valuation_and_admission 准备 (_, _, _, services) 场景数据
    _, _, _, services = common()
    # 为 limiter_unavailable_prevents_valuation_and_admission 准备 services['user_request_limiter'].acquire.side_effect 场景…
    services["user_request_limiter"].acquire.side_effect = UserLimitBackendUnavailableError()
    # 为 limiter_unavailable_prevents_valuation_and_admission 准备 session 场景数据
    session = Session(results=())
    # 为 limiter_unavailable_prevents_valuation_and_admission 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(admission.SecurityService, "check_ip_whitelist", AsyncMock(return_value={"passed": True}))
    # 为 limiter_unavailable_prevents_valuation_and_admission 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(admission, "validate_content", AsyncMock(return_value={"model": "gpt"}))
    # 为 limiter_unavailable_prevents_valuation_and_admission 准备 catalog 场景数据
    catalog = AsyncMock(side_effect=AssertionError("valuation must not start"))
    # 为 limiter_unavailable_prevents_valuation_and_admission 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(admission, "SqlAlchemyRateCatalogSource", catalog)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 limiter_unavailable_prevents_valuation_and_admission 通过
    with pytest.raises(GatewayError) as info:
        # 等待 ProductionGatewayAdmission(…) 完成 test_limiter_unavailable_prevents_valuation_and_admission 此阶段的边界操作
        await ProductionGatewayAdmission(Factory(session), services)(
            raw_key="sk-test", body={"model": "gpt"}, protocol=protocol,
            idempotency_key=None, client_ip="203.0.113.1", stream=False,
        )
    # 核对 info.value.code 满足 limiter_unavailable_prevents_valuation_and_admission 的预期契约
    assert info.value.code == "USER_LIMIT_BACKEND_UNAVAILABLE"
    # 核对 info.value.status_code 满足 limiter_unavailable_prevents_valuation_and_admission 的预期契约
    assert info.value.status_code == 503
    # 内容审计仍需提交；用户请求尚未进入定价、额度预占与派发。
    assert session.commits == 1
    # 核对 limiter_unavailable_prevents_valuation_and_admission 的调用或失败契约，防止仅返回成功而漏验副作用
    catalog.assert_not_called()
    # 核对 limiter_unavailable_prevents_valuation_and_admission 的调用或失败契约，防止仅返回成功而漏验副作用
    services["user_request_limiter"].release.assert_not_awaited()
