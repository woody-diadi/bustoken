"""覆盖测试模块 test be08 gateway production lifecycle 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_gateway_production_lifecycle 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_gateway_production_lifecycle 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_be08_gateway_production_lifecycle 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 test_be08_gateway_production_lifecycle 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_be08_gateway_production_lifecycle 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_be08_gateway_production_lifecycle 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_gateway_production_lifecycle 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_gateway_production_lifecycle 使用标准接口完成其职责
import pytest

# 窗口回归保留真实查询结果与 ORM 预留写入。
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import canonical_digest

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError, GatewayOrchestrator

# 复用真实实现 app.domains.accounting.gateway_admission，避免在本模块复制其规则
from app.domains.accounting.gateway_admission import ProductionGatewayAdmission

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    AttemptLifecycleStatus,
    GatewayAttemptState,
    GatewayStateError,
    GatewayStateMachine,
)

# 复用真实实现 app.domains.accounting.rate_resolver，避免在本模块复制其规则
from app.domains.accounting.rate_resolver import AliasRecord

# Batch query fixtures expose the same four entity identities as the production JOIN.
from app.domains.supply.models import Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import WindowType

# 别名测试源只提供公共身份解析，计费冻结由网关准入单独负责。
from test.support.alias_source import FakeAliasSource


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, 12, tzinfo=UTC)


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, value=None, values=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.value，作为当前流程的中间状态或输出数据。
        self.value = value
        # 调用 list 获取 self.values，供后续业务分支继续处理。
        self.values = list(values)

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value

    def one_or_none(self):
        """Expose SQLAlchemy row results for the locked enterprise policy read."""
        # 将 self.value 交还调用方，作为 one_or_none 的处理结果
        return self.value

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.values

    # 业务意图：为测试场景构造 方法 first 所需的输入、状态或替身。
    def first(self):
        """为测试场景构造 方法 first 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.values[0] if self.values else None


# 业务意图：封装测试场景使用的类型 _Begin 状态、数据或协议替身。
class _Begin:
    """封装测试场景使用的类型 _Begin 状态、数据或协议替身。"""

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


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results=(), gets=None, events=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 准备 self.gets，作为当前流程的中间状态或输出数据。
        self.gets = gets or {}
        # 准备 self.events，作为当前流程的中间状态或输出数据。
        self.events = events
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []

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

    # 业务意图：为测试场景构造 方法 begin 所需的输入、状态或替身。
    def begin(self):
        """为测试场景构造 方法 begin 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _Begin()

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # Existing lifecycle cases describe entities; adapt their metadata result to the batched tuple shape.
        # Publication gate locks do not consume the business query result queue.
        sql = str(_statement)
        # 根据 sql.startswith 识别可提前完成的路径，避免继续执行后续步骤
        if sql.startswith("SELECT enterprises.config"):
            # 将 _Result 交还调用方，作为 execute 的处理结果
            return _Result(value=(None,))
        # 根据 sql 识别可提前完成的路径，避免继续执行后续步骤
        if "FROM quota_eq_valuation_policies" in sql or "FROM enterprises" in sql:
            # 将 _Result 交还调用方，作为 execute 的处理结果
            return _Result()
        # 按此处筛选与映射规则准备 entities，限定后续处理的数据范围
        entities = [item.get("entity") for item in getattr(_statement, "column_descriptions", [])]
        # 依据 entities、Provider、ProviderAccount、ProviderModel、ProviderAccountM… 区分处理路径，保证 execute 只执行适用分支
        if entities == [Provider, ProviderAccount, ProviderModel, ProviderAccountModel]:
            # 为 execute 准备 capability 场景数据
            capability = self.results.pop(0).value
            # 为 execute 准备 rows 场景数据
            rows = []
            # 逐轮处理 self.gets.items，使 execute 按声明的范围推进
            for (name, account_id), account in self.gets.items():
                # 依据 name 区分处理路径，保证 execute 只执行适用分支
                if name != "ProviderAccount":
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 逐轮处理 self.gets.items，使 execute 按声明的范围推进
                for (model_name, model_id), model in self.gets.items():
                    # 依据 model_name 区分处理路径，保证 execute 只执行适用分支
                    if model_name == "ProviderModel":
                        # 为 execute 准备 (account.id, model.id) 场景数据
                        account.id, model.id = account_id, model_id
                        # 通过 rows.append 维护 execute 的阶段集合，使后续成员处理基于最新状态
                        rows.append((self.gets.get(("Provider", account.provider_id)), account, model, capability))
            # 将 _Result、rows 交还调用方，作为 execute 的处理结果
            return _Result(values=rows)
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
        # 调用 pop 获取 result，供后续业务分支继续处理。
        # 发布门禁取得数据库时钟时返回固定 UTC，不消耗其他业务查询结果队列。
        if "utc_timestamp" in str(_statement):
            # 将 NOW.replace 交还调用方，作为 scalar 的处理结果
            return NOW.replace(tzinfo=None)
        # 保留 result 的实际执行结果，供 scalar 核对行为
        result = self.results.pop(0)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result.value

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 根据 self.events is not None 选择对应业务分支。
        if self.events is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.events.append("attempt:flush")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：为测试场景构造 方法 commit 所需的输入、状态或替身。
    async def commit(self):
        """为测试场景构造 方法 commit 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)
        # 根据 self.events is not None 选择对应业务分支。
        if self.events is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.events.append("attempt:add")


# 业务意图：封装测试场景使用的类型 _Factory 状态、数据或协议替身。
class _Factory:
    """封装测试场景使用的类型 _Factory 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *sessions):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.sessions，供后续业务分支继续处理。
        self.sessions = list(sessions)

    # 业务意图：为测试场景构造 方法 __call__ 所需的输入、状态或替身。
    def __call__(self):
        """为测试场景构造 方法 __call__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.sessions.pop(0)


# 业务意图：为测试场景构造 方法 _lifecycle 所需的输入、状态或替身。
def _lifecycle(*sessions):
    """为测试场景构造 方法 _lifecycle 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SqlAlchemyGatewayLifecycle(_Factory(*sessions), redis=SimpleNamespace())


# 业务意图：为测试场景构造 方法 _attempt_state 所需的输入、状态或替身。
def _attempt_state(**changes):
    """为测试场景构造 方法 _attempt_state 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "request_id": "request-1",
        "attempt_no": 1,
        "status": AttemptLifecycleStatus.PREPARED,
        "prepared_at": NOW,
        "heartbeat_at": NOW,
        "outbound_payload_hash": "a" * 64,
        "upstream_idempotency_key": "upstream-key",
        "enterprise_id": 7,
        "provider_id": 2,
        "provider_scope_key": "enterprise:7",
        "provider_account_id": 3,
        "account_scope_key": "enterprise:7",
        "provider_model_id": 4,
        "served_collection_id": 5,
        "valuation_model_id": 5,
        "quota_reservation_id": 8,
        "pricing_rule_id": 9,
        "pricing_rule_checksum": "c" * 64,
        "pricing_snapshot": {"route": {"provider_account_id": 3}},
        "estimated_quota_eq": Decimal("2"),
        "protocol": "openai",
        "provider_model_name": "gpt",
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return GatewayAttemptState(**values)


# 业务意图：为测试场景构造 方法 _attempt_row 所需的输入、状态或替身。
def _attempt_row(**changes):
    """为测试场景构造 方法 _attempt_row 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        # 真实 attempt 使用 VersionMixin，终态和恢复领取都会推进版本。
        "version": 1,
        "request_id": "request-1",
        "attempt_no": 1,
        "status": "dispatching",
        "prepared_at": NOW.replace(tzinfo=None),
        "heartbeat_at": NOW.replace(tzinfo=None),
        "outbound_payload_hash": "a" * 64,
        "upstream_idempotency_key": "upstream-key",
        "may_have_consumed": True,
        "first_byte_received": False,
        "dispatch_started_at": NOW.replace(tzinfo=None),
        "terminal_at": None,
        "latency_ms": None,
        "remote_model_id": "gpt",
        "unknown_usage_deadline_at": None,
        "reconciliation_required": False,
        "response_snapshot": None,
        "enterprise_id": 7,
        "provider_id": 2,
        "provider_scope_key": "enterprise:7",
        "account_id": 3,
        "account_scope_key": "enterprise:7",
        "provider_model_id": 4,
        "served_collection_id": 5,
        "valuation_model_id": 5,
        "quota_reservation_id": 8,
        "quota_eq_pricing_rule_id": 9,
        "pricing_rule_checksum": "c" * 64,
        "pricing_snapshot": {"route": {"provider_account_id": 3}},
        "estimated_quota_eq": Decimal("2"),
        "cost_version_id_at_dispatch": None,
        "cost_resolution_status": "missing",
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：验证 方法 test_production_gateway_uses_authenticated_enterprise_for_routing_before_upstream 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_production_gateway_uses_authenticated_enterprise_for_routing_before_upstream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_production_gateway_uses_authenticated_enterprise_for_routing_before_upstream 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway_admission as module

    # 调用 FakeRateCatalogSource 获取 source，供后续业务分支继续处理。
    # 别名解析替身不再暴露目录取价接口，防止误接旧计费路径。
    source = FakeAliasSource(
        aliases=[
            AliasRecord(
                id=1,
                alias="gpt-5",
                normalized_alias="gpt-5",
                client_type=None,
                normalization_version="alias-v1",
                collection_id=2,
                collection_code="gpt-5",
                model_family="gpt-5",
            )
        ]
    )
    # 调用 SimpleNamespace 获取 authenticated，供后续业务分支继续处理。
    authenticated = SimpleNamespace(
        key=SimpleNamespace(id=40, enterprise_id=7),
        user=SimpleNamespace(
            id=50,
            requests_per_minute=60,
            max_concurrency=2,
        ),
    )
    # 调用 AsyncMock 获取 authenticate，供后续业务分支继续处理。
    authenticate = AsyncMock(return_value=authenticated)
    # 调用 SimpleNamespace 获取 limiter，供后续业务分支继续处理。
    limiter = SimpleNamespace(
        acquire=AsyncMock(return_value=object()),
        release=AsyncMock(),
    )
    # 准备 common，作为当前流程的中间状态或输出数据。
    common = {
        "access_keys": SimpleNamespace(authenticate=authenticate),
        "scope_resolver": SimpleNamespace(resolve=AsyncMock()),
        "user_request_limiter": limiter,
    }
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(value=NOW.replace(tzinfo=None))])
    # 调用 _Factory 获取 session_factory，供后续业务分支继续处理。
    session_factory = _Factory(session)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(module, "SqlAlchemyRateCatalogSource", lambda _session, _enterprise: source)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        module.SecurityService,
        "check_ip_whitelist",
        AsyncMock(return_value={"passed": True}),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        module,
        "validate_content",
        AsyncMock(side_effect=lambda _session, **values: values["value"]),
    )
    # 调用 AsyncMock 获取 resolve，供后续业务分支继续处理。
    resolve = AsyncMock(side_effect=GatewayError("routing_policy_unavailable", status_code=503))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        module,
        "SqlAlchemyRoutingResolver",
        lambda _session: SimpleNamespace(resolve=resolve),
    )
    # 调用 SimpleNamespace 获取 upstream，供后续业务分支继续处理。
    upstream = SimpleNamespace(dispatch=AsyncMock())
    # 调用 GatewayOrchestrator 获取 gateway，供后续业务分支继续处理。
    gateway = GatewayOrchestrator(
        {
            "gateway_admission": ProductionGatewayAdmission(session_factory, common),
            "gateway_state_machine": GatewayStateMachine(SimpleNamespace(), upstream),
        }
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayError, match="routing_policy_unavailable"):
        # 调用 handle_non_stream 完成当前阶段的外部交互或状态处理。
        await gateway.handle_non_stream(
            raw_key="authenticated-key",
            body={"model": "gpt-5"},
            protocol="openai_chat",
            idempotency_key=None,
            client_ip="127.0.0.1",
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    # 明确断言旧目录查询能力不存在，而不只是本次没有被调用。
    assert not hasattr(source, "find_catalogs")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolve.await_args.kwargs["enterprise_id"] == 7
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    upstream.dispatch.assert_not_awaited()


# 业务意图：验证 方法 test_idempotency_and_locked_query_helpers 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_idempotency_and_locked_query_helpers() -> None:
    """验证 方法 test_idempotency_and_locked_query_helpers 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 command，供后续业务分支继续处理。
    command = SimpleNamespace(
        identity=SimpleNamespace(
            client_idempotency_key=None,
            enterprise_id=7,
            access_key_id=8,
            client_type="openai",
            payload_hash="a" * 64,
        )
    )
    # 调用 _lifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _lifecycle()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle._idempotent_request(_Session(), command, request_pk=1) is None
    # 准备 command.identity.client_idempotency_key，作为当前流程的中间状态或输出数据。
    command.identity.client_idempotency_key = "idempotency"
    # 调用 SimpleNamespace 获取 row，供后续业务分支继续处理。
    row = SimpleNamespace(request_payload_hash="a" * 64)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle._idempotent_request(_Session([_Result(value=row)]), command, request_pk=1) is row
    # 准备 row.request_payload_hash，作为当前流程的中间状态或输出数据。
    row.request_payload_hash = "b" * 64
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="idempotency_payload_conflict"):
        # 调用 _idempotent_request 完成当前阶段的外部交互或状态处理。
        await lifecycle._idempotent_request(_Session([_Result(value=row)]), command, request_pk=1)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle._locked_request(_Session([_Result(value="request")]), 7, "r") == "request"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="gateway_request_not_found"):
        # 调用 _locked_request 完成当前阶段的外部交互或状态处理。
        await lifecycle._locked_request(_Session([_Result(value=None)]), 7, "r", lock=False)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle._locked_attempt(_Session([_Result(value="attempt")]), 7, "r", 1) == "attempt"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await lifecycle._locked_attempt(_Session([_Result(value=None)]), 7, "r", 1, required=False, lock=False) is None
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="provider_attempt_not_found"):
        # 调用 _locked_attempt 完成当前阶段的外部交互或状态处理。
        await lifecycle._locked_attempt(_Session([_Result(value=None)]), 7, "r", 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle._quota_by_request(_Session([_Result(value="quota")]), 7, "r", 2) == "quota"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle._locked_quota(_Session([_Result(value="quota")]), 7, "r", 2) == "quota"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="quota_reservation_not_found"):
        # 调用 _locked_quota 完成当前阶段的外部交互或状态处理。
        await lifecycle._locked_quota(_Session([_Result(value=None)]), 7, "r", 2)


# 业务意图：验证 方法 test_insert_admission_persists_route_independent_estimate_and_cycle 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["pass", "filter", "force_priority", "block"])
async def test_insert_admission_persists_route_independent_estimate_and_cycle(
    monkeypatch: pytest.MonkeyPatch,
    action: str,
) -> None:
    """验证 方法 test_insert_admission_persists_route_independent_estimate_and_cycle 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway_production as module

    # 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
    from app.domains.governance.models import QuotaCycle

    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(version=4)
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    # 提供可计费账号给准入候选，让价格冻结路径具备完整路由身份。
    route_account = SimpleNamespace(
        id=3,
        enterprise_id=7,
        scope_key="enterprise:7",
        auth_scheme="api_key",
        credential_id=None,
        base_url="https://api.openai.com",
        governance_mode="payg",
        governance_exemption_reason=None,
        governance_exemption_approved_by_user_id=None,
        governance_exemption_approved_at=None,
    )
    # The production admission now loads owner-scoped accounts in one SELECT, retaining the same fixture identity.
    session = _Session(
        [_Result(value=account), _Result(values=[route_account])],
        gets={("ProviderAccount", 3): route_account},
    )
    # 调用 QuotaCycle 获取 cycle，供后续业务分支继续处理。
    cycle = QuotaCycle(
        id=8,
        status="active",
        period_start=NOW - timedelta(days=1),
        period_end=NOW + timedelta(days=1),
        credited_quota_eq=Decimal("100"),
    )
    # 调用 AsyncMock 获取 ensure_open，供后续业务分支继续处理。
    ensure_open = AsyncMock(return_value=cycle)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        module,
        "QuotaCycleGate",
        lambda _factory: SimpleNamespace(ensure_open=ensure_open),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(module, "request_state_from_model", lambda row, quota: (row, quota))
    # 调用 SimpleNamespace 获取 context，供后续业务分支继续处理。
    context = SimpleNamespace(
        user_id=100,
        user_primary_department_id=10,
        accounting_scope=SimpleNamespace(value="project"),
        department_id=None,
        project_id=20,
        project_department_allocation_id=30,
        scope_snapshot=SimpleNamespace(to_json=lambda: {"project_id": 20}),
        quota_account_id=4005,
        routing_policy_id=1,
        routing_policy_version=2,
        # 候选身份必须足够构造冻结路线键，不能只用空列表绕过准入报价。
        routing_candidate_snapshot={
            "candidates": [
                {
                    "provider_id": 2,
                    "provider_account_id": 3,
                    "provider_model_id": 4,
                    "served_collection_id": 10001,
                    "provider_model_name": "gpt",
                    "account_scope_key": "enterprise:7",
                }
            ]
        },
        max_billable_attempts=3,
    )
    # 调用 SimpleNamespace 获取 pricing_input，供后续业务分支继续处理。
    pricing_input = SimpleNamespace(
        collection_alias=SimpleNamespace(
            id=10301,
            collection=SimpleNamespace(id=10001),
            to_json=lambda: {"id": 10301},
        ),
        estimated_quantities=SimpleNamespace(to_json=lambda: {"input_tokens": "10"}),
        normalized_service_tier="default",
        admitted_at=NOW,
    )
    # 调用 SimpleNamespace 获取 command，供后续业务分支继续处理。
    command = SimpleNamespace(
        context=context,
        identity=SimpleNamespace(
            enterprise_id=7,
            access_key_id=40,
            client_idempotency_key="idem-1",
            payload_hash="a" * 64,
        ),
        request_snapshot={
            "request_id": "request-1",
            "retry_policy": {"max_billable_attempts": 3},
            "reservation_expires_at": (NOW + timedelta(minutes=5)).isoformat(),
        },
        pricing_input=pricing_input,
        requested_model_raw="gpt",
        protocol="openai_chat",
        stream=True,
        received_at=NOW,
    )

    # 调用 _insert_admission 获取 (state, replayed)，供后续业务分支继续处理。
    # Admission stores every route quote before a queue or provider retry can intervene.
    # 只替换外部价格计算与成本解析，准入快照持久化和摘要由真实实现完成。
    lifecycle = _lifecycle()
    # 为 insert_admission_persists_route_independent_estimate_and_cycle 准备 lifecycle._resolve_cost 场景数据
    lifecycle._resolve_cost = AsyncMock(return_value=(None, "missing"))

    # 复用真实实现 app.domains.accounting.service_tier_policy，避免在本模块复制其规则
    from app.domains.accounting.service_tier_policy import PolicyRule, PolicySnapshot

    # 为 insert_admission_persists_route_independent_estimate_and_cycle 准备 command.request_snapshot['client_service_tier…
    command.request_snapshot["client_service_tier"] = {"present": True, "raw": "fast", "normalized": "priority"}
    # 为 insert_admission_persists_route_independent_estimate_and_cycle 准备 snapshot 场景数据
    snapshot = PolicySnapshot(version=4, rules=(PolicyRule(id="rule1", tier="priority", action=action),))
    # 为 insert_admission_persists_route_independent_estimate_and_cycle 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module, "load_policy_snapshot", AsyncMock(return_value=snapshot))

    # Use a full domain quote: the real compact writer no longer accepts placeholder price dictionaries.
    from test.unit.test_quota_eq_s3_gateway import _frozen_pricing

    # 为 insert_admission_persists_route_independent_estimate_and_cycle 准备 quote 场景数据
    quote = _frozen_pricing(provider_id=2, provider_account_id=3, rule_id=9, output_rate="2").to_json()
    # 为 insert_admission_persists_route_independent_estimate_and_cycle 准备 prepare 场景数据
    prepare = AsyncMock(return_value=SimpleNamespace(to_json=lambda: quote))
    # 为 insert_admission_persists_route_independent_estimate_and_cycle 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.accounting.pricing_materials.RequestPricingMaterials", lambda *_args: object())
    # 为 insert_admission_persists_route_independent_estimate_and_cycle 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        module,
        "GatewayAttemptPricingService",
        lambda _db, **_kwargs: SimpleNamespace(prepare=prepare, preload=AsyncMock()),
    )

    # Policy-blocked routes must never read otherwise unused credential selectors.
    from app.domains.accounting import response_affinity

    # 为 insert_admission_persists_route_independent_estimate_and_cycle 准备 identities 场景数据
    identities = AsyncMock(wraps=response_affinity.credential_identities)
    # 为 insert_admission_persists_route_independent_estimate_and_cycle 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(response_affinity, "credential_identities", identities)
    # 为 insert_admission_persists_route_independent_estimate_and_cycle 准备 (state, replayed) 场景数据
    state, replayed = await lifecycle._insert_admission(session, command)
    # 核对 insert_admission_persists_route_independent_estimate_and_cycle 的调用或失败契约，防止仅返回成功而漏验副作用
    identities.assert_awaited_once_with(session, [] if action == "block" else [route_account])

    # 准备 (row, returned_reservation)，作为当前流程的中间状态或输出数据。
    row, returned_reservation = state
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replayed is False and returned_reservation is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.status == "admitted" and row.quota_account_id == 4005
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.estimated_quota_eq is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.estimate_snapshot["quota_cycle_id"] == 8
    # 核对 row.estimate_snapshot 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
    assert row.estimate_snapshot["overdraft"]["quota_cycle_id"] == 8
    # 核对 Decimal、row.estimate_snapshot 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
    assert Decimal(row.estimate_snapshot["overdraft"]["base_quota_eq"]) == Decimal("100")
    # 核对 Decimal、row.estimate_snapshot 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
    assert Decimal(row.estimate_snapshot["overdraft"]["limit_quota_eq"]) == Decimal("0")
    # 核对 row.estimate_snapshot 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
    assert row.estimate_snapshot["overdraft"]["enabled"] is False
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    ensure_open.assert_awaited_once()

    # 断言快照内容、摘要和锁内时点同时匹配，防止仅保存首层占位字段。
    # Assert expanded equality while the persisted candidate collection shares local materials.
    from app.domains.accounting.pricing_snapshot import expand_admission_route

    # 为 insert_admission_persists_route_independent_estimate_and_cycle 准备 route 场景数据
    route = expand_admission_route(row.estimate_snapshot["admission_routes"], "2:3:4")
    # 核对 action、route 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
    assert route["service_tier_policy"]["action"] == action
    # 核对 route 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
    assert route["service_tier_policy"]["policy_version"] == 4
    # 依据 action 区分处理路径，保证 test_insert_admission_persists_route_independent_estimate_and_cycle 只执行适用分支
    if action == "block":
        # 核对 insert_admission_persists_route_independent_estimate_and_cycle 的调用或失败契约，防止仅返回成功而漏验副作用
        prepare.assert_not_awaited()
        # 核对 route 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
        assert "pricing" not in route
        # 核对 route 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
        assert "credential_identity" not in route
        # 在 test_insert_admission_persists_route_independent_estimate_and_cycle 此路径结束处理，避免落入后续不适用的操作
        return

    # 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
    from app.domains.accounting.upstream_http import endpoint_identity

    # 核对 route、endpoint_identity 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
    assert route["endpoint_identity"] == endpoint_identity("https://api.openai.com", "openai_chat")
    # 核对 quote、route 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
    assert route["pricing"] == quote
    # 核对 prepare.await_args.kwargs、action 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
    assert prepare.await_args.kwargs["service_tier"] == ("default" if action == "filter" else "priority")
    # 核对 row.estimate_snapshot、canonical_digest 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
    assert row.estimate_snapshot["admission_routes_checksum"] == canonical_digest(
        row.estimate_snapshot["admission_routes"]
    )
    # 核对 NOW、prepare.await_args.kwargs 满足 insert_admission_persists_route_independent_estimate_and_cycle 的预期契约
    assert prepare.await_args.kwargs["at"] == NOW


# 业务意图：验证 方法 test_insert_admission_rejects_bad_expiry_and_waits_for_cycle 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_insert_admission_rejects_bad_expiry_and_waits_for_cycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_insert_admission_rejects_bad_expiry_and_waits_for_cycle 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway_production as module

    # 调用 SimpleNamespace 获取 context，供后续业务分支继续处理。
    context = SimpleNamespace(
        user_id=1,
        user_primary_department_id=1,
        accounting_scope=SimpleNamespace(value="access_key"),
        department_id=None,
        project_id=None,
        project_department_allocation_id=None,
        scope_snapshot=SimpleNamespace(to_json=lambda: {}),
        quota_account_id=2,
        routing_policy_id=11,
        routing_policy_version=5,
        routing_candidate_snapshot={"routes": []},
    )
    value = SimpleNamespace(
        collection_alias=SimpleNamespace(id=61, collection=SimpleNamespace(id=60), to_json=lambda: {}),
        estimated_quantities=SimpleNamespace(to_json=lambda: {}),
        normalized_service_tier="default",
        admitted_at=NOW,
    )
    # 调用 SimpleNamespace 获取 command，供后续业务分支继续处理。
    command = SimpleNamespace(
        context=context,
        identity=SimpleNamespace(
            enterprise_id=7,
            access_key_id=40,
            client_idempotency_key=None,
            payload_hash="a" * 64,
        ),
        request_snapshot={"request_id": "request-2", "reservation_expires_at": "bad"},
        pricing_input=value,
        requested_model_raw="gpt",
        protocol="openai_chat",
        stream=False,
        received_at=NOW,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="reservation_expiry_invalid"):
        # 调用 _insert_admission 完成当前阶段的外部交互或状态处理。
        await _lifecycle()._insert_admission(_Session([_Result(value=SimpleNamespace(version=1))]), command)

    # 调用 isoformat 获取 command.request_snapshot['reservation_expires_at']，供后续业务分支继续处理。
    command.request_snapshot["reservation_expires_at"] = (NOW + timedelta(minutes=2)).isoformat()
    # 调用 AsyncMock 获取 ensure_open，供后续业务分支继续处理。
    ensure_open = AsyncMock(return_value=SimpleNamespace(waiting=True, request_metadata={}))
    monkeypatch.setattr(module.SqlAlchemyGatewayLifecycle, "_quote_admission_routes", AsyncMock(return_value=({}, {})))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        module,
        "QuotaCycleGate",
        lambda _factory: SimpleNamespace(ensure_open=ensure_open),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(module, "request_state_from_model", lambda row, quota: (row, quota))
    # 调用 _insert_admission 获取 (state, replayed)，供后续业务分支继续处理。
    state, replayed = await _lifecycle()._insert_admission(
        _Session([_Result(value=SimpleNamespace(version=1))]), command
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replayed is False and state[1] is None and state[0].status == "waiting_quota_cycle"
    row = state[0]
    assert row.admitted_at is None and row.estimated_quota_eq is None
    assert row.requested_collection_id == 60 and row.collection_alias_id == 61
    assert row.routing_policy_id == 11 and row.routing_policy_version == 5
    assert row.quota_account_id == 2 and row.estimate_snapshot["waiting_quote_hash"]


# 业务意图：验证 方法 test_admit_replays_idempotency_and_recovers_concurrent_insert 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_admit_replays_idempotency_and_recovers_concurrent_insert(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_admit_replays_idempotency_and_recovers_concurrent_insert 覆盖的业务场景、约束条件和异常边界。"""

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.exc import IntegrityError

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway_production as module

    # 调用 SimpleNamespace 获取 command，供后续业务分支继续处理。
    command = SimpleNamespace(
        context=SimpleNamespace(),
        identity=SimpleNamespace(enterprise_id=7, client_idempotency_key="idem"),
    )
    # 调用 SimpleNamespace 获取 existing，供后续业务分支继续处理。
    existing = SimpleNamespace(request_id="request-1")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        module,
        "request_state_from_model",
        lambda row, quota: (row.request_id, quota),
    )

    # 调用 _lifecycle 获取 replay，供后续业务分支继续处理。
    replay = _lifecycle(_Session())
    # 调用 AsyncMock 获取 replay._idempotent_request，供后续业务分支继续处理。
    replay._replay_admission = AsyncMock(return_value=(existing.request_id, None))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await replay.admit(command) == (("request-1", None), True)

    # 调用 _lifecycle 获取 concurrent，供后续业务分支继续处理。
    concurrent = _lifecycle(_Session(), _Session())
    # 调用 AsyncMock 获取 concurrent._idempotent_request，供后续业务分支继续处理。
    # The unique conflict now comes from the INSERT, after the separate discovery misses.
    duplicate = IntegrityError(
        "insert", {}, RuntimeError(1062, "Duplicate entry 'x' for key 'uq_gateway_requests_client_idempotency'")
    )
    # 为 admit_replays_idempotency_and_recovers_concurrent_insert 准备 concurrent._replay_admission 场景数据
    concurrent._replay_admission = AsyncMock(side_effect=(None, (existing.request_id, None)))
    # 为 admit_replays_idempotency_and_recovers_concurrent_insert 准备 concurrent._insert_admission 场景数据
    concurrent._insert_admission = AsyncMock(side_effect=duplicate)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await concurrent.admit(command) == (("request-1", None), True)

    # 调用 _lifecycle 获取 missing，供后续业务分支继续处理。
    missing = _lifecycle(_Session(), _Session())
    # 调用 AsyncMock 获取 missing._idempotent_request，供后续业务分支继续处理。
    missing._replay_admission = AsyncMock(return_value=None)
    # 为 admit_replays_idempotency_and_recovers_concurrent_insert 准备 missing._insert_admission 场景数据
    missing._insert_admission = AsyncMock(side_effect=duplicate)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="gateway_admission_integrity_conflict"):
        # 调用 admit 完成当前阶段的外部交互或状态处理。
        await missing.admit(command)

    # 准备 command.context，作为当前流程的中间状态或输出数据。
    command.context = None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="admission_context_missing"):
        # 调用 admit 完成当前阶段的外部交互或状态处理。
        await replay.admit(command)


# 业务意图：验证 方法 test_insert_admission_rejects_invalid_request_and_quota_account 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_insert_admission_rejects_invalid_request_and_quota_account() -> None:
    """验证 方法 test_insert_admission_rejects_invalid_request_and_quota_account 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 command，供后续业务分支继续处理。
    command = SimpleNamespace(
        context=SimpleNamespace(quota_account_id=4005),
        identity=SimpleNamespace(enterprise_id=7, access_key_id=40),
        request_snapshot={"request_id": ""},
        valuation=SimpleNamespace(
            rate_snapshot=SimpleNamespace(enterprise_id=7),
        ),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="request_id_invalid"):
        # 调用 _insert_admission 完成当前阶段的外部交互或状态处理。
        await _lifecycle()._insert_admission(_Session(), command)

    # 准备 command.request_snapshot['request_id']，作为当前流程的中间状态或输出数据。
    command.request_snapshot["request_id"] = "request-1"
    # A valid request row is now inserted before quota validation; supply its complete immutable identity.
    command.context = SimpleNamespace(
        quota_account_id=4005,
        user_id=100,
        user_primary_department_id=10,
        accounting_scope=SimpleNamespace(value="department"),
        department_id=10,
        project_id=None,
        project_department_allocation_id=None,
        scope_snapshot=SimpleNamespace(to_json=lambda: {}),
    )
    # 为 insert_admission_rejects_invalid_request_and_quota_account 准备 command.identity.client_idempotency_key 场景数据
    command.identity.client_idempotency_key = None
    # 为 insert_admission_rejects_invalid_request_and_quota_account 准备 command.identity.payload_hash 场景数据
    command.identity.payload_hash = "a" * 64
    # 为 insert_admission_rejects_invalid_request_and_quota_account 准备 command.pricing_input 场景数据
    command.pricing_input = SimpleNamespace(
        collection_alias=SimpleNamespace(to_json=lambda: {}),
        estimated_quantities=SimpleNamespace(to_json=lambda: {}),
    )
    # 为 insert_admission_rejects_invalid_request_and_quota_account 准备 (command.protocol, command.requested_model_raw, c…
    command.protocol, command.requested_model_raw, command.stream, command.received_at = (
        "openai_chat",
        "gpt",
        False,
        NOW,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="quota_account_unavailable"):
        # 调用 _insert_admission 完成当前阶段的外部交互或状态处理。
        await _lifecycle()._insert_admission(_Session([_Result(value=None)]), command)


# 业务意图：验证 方法 test_prepare_attempt_replay_and_precondition_fail_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_prepare_attempt_replay_and_precondition_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_prepare_attempt_replay_and_precondition_fail_closed 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway_production as module

    # 调用 SimpleNamespace 获取 request_state，供后续业务分支继续处理。
    request_state = SimpleNamespace(
        identity=SimpleNamespace(enterprise_id=7),
        request_id="request-1",
        admission_context=SimpleNamespace(routing_candidate_snapshot={}),
        pricing_input=SimpleNamespace(),
    )
    # 调用 SimpleNamespace 获取 command，供后续业务分支继续处理。
    command = SimpleNamespace(request=request_state, attempt_no=1)
    # 调用 _attempt_row 获取 attempt，供后续业务分支继续处理。
    attempt = _attempt_row(status="prepared")
    # 调用 _lifecycle 获取 replay，供后续业务分支继续处理。
    replay = _lifecycle(_Session([_Result(value="gpt")]))
    # 调用 AsyncMock 获取 replay._locked_request，供后续业务分支继续处理。
    replay._locked_request = AsyncMock(return_value=SimpleNamespace(client_type="openai_chat"))
    # 调用 AsyncMock 获取 replay._prepared_attempt，供后续业务分支继续处理。
    replay._prepared_attempt = AsyncMock(return_value=attempt)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(module, "attempt_state_from_model", lambda row, **_values: row)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await replay.prepare_attempt(command) == (attempt, True)

    # 调用 _lifecycle 获取 invalid_status，供后续业务分支继续处理。
    invalid_status = _lifecycle(_Session())
    # 调用 AsyncMock 获取 invalid_status._locked_request，供后续业务分支继续处理。
    invalid_status._locked_request = AsyncMock(
        return_value=SimpleNamespace(status="completed", billable_attempt_count=0)
    )
    # 调用 AsyncMock 获取 invalid_status._prepared_attempt，供后续业务分支继续处理。
    invalid_status._prepared_attempt = AsyncMock(return_value=None)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="gateway_request_not_dispatchable"):
        # 调用 prepare_attempt 完成当前阶段的外部交互或状态处理。
        await invalid_status.prepare_attempt(command)

    # 调用 _lifecycle 获取 bad_sequence，供后续业务分支继续处理。
    bad_sequence = _lifecycle(_Session())
    # 调用 AsyncMock 获取 bad_sequence._locked_request，供后续业务分支继续处理。
    bad_sequence._locked_request = AsyncMock(return_value=SimpleNamespace(status="admitted", billable_attempt_count=1))
    # 调用 AsyncMock 获取 bad_sequence._prepared_attempt，供后续业务分支继续处理。
    bad_sequence._prepared_attempt = AsyncMock(return_value=None)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="attempt_sequence_invalid"):
        # 调用 prepare_attempt 完成当前阶段的外部交互或状态处理。
        await bad_sequence.prepare_attempt(command)

    # 准备 request_state.admission_context，作为当前流程的中间状态或输出数据。
    request_state.admission_context = None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="request_admission_snapshot_missing"):
        # 调用 prepare_attempt 完成当前阶段的外部交互或状态处理。
        await replay.prepare_attempt(command)


# 业务意图：验证 方法 test_candidate_selection_cost_and_window_policy_queries 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_candidate_selection_cost_and_window_policy_queries(monkeypatch) -> None:
    """验证 方法 test_candidate_selection_cost_and_window_policy_queries 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import Provider, ProviderAccount

    # 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
    from app.domains.supply.provider_catalog import ProviderModel

    # This unit isolates selection/status/cost ordering. Source revocation and availability use real MySQL tests.
    monkeypatch.setattr(
        "app.domains.supply.collection_candidates.validate_frozen_collection_candidate", AsyncMock(return_value=True)
    )
    # 为 candidate_selection_cost_and_window_policy_queries 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        "app.domains.supply.collection_candidates.candidate_account_available", AsyncMock(return_value=True)
    )
    # 为 candidate_selection_cost_and_window_policy_queries 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.supply.account_health.available", AsyncMock(return_value=True))
    # 为 candidate_selection_cost_and_window_policy_queries 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.supply.account_health_policy.load_policy", AsyncMock(return_value=None))
    # 准备 candidate，作为当前流程的中间状态或输出数据。
    candidate = {
        "provider_account_id": 3,
        "provider_id": 2,
        "provider_model_id": 4,
        "account_scope_key": "enterprise:7",
        "provider_scope_key": "enterprise:7",
        "served_collection_id": 5,
        "provider_model_name": "gpt",
        "max_concurrency": 2,
    }
    # 调用 hexdigest 获取 candidate_checksum，供后续业务分支继续处理。
    candidate_checksum = hashlib.sha256(
        json.dumps([candidate], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    # 调用 SimpleNamespace 获取 request，供后续业务分支继续处理。
    request = SimpleNamespace(
        routing_candidate_snapshot={
            "candidate_checksum": candidate_checksum,
            "candidates": [candidate],
        },
        enterprise_id=7,
        request_id="request-1",
    )
    # 调用 SimpleNamespace 获取 provider，供后续业务分支继续处理。
    provider = SimpleNamespace(
        status="active",
        provider_type="openai_api",
        scope_key="enterprise:7",
        enterprise_id=7,
    )
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(
        manual_status="enabled",
        provider_id=2,
        provider_scope_key="enterprise:7",
        scope_key="enterprise:7",
        enterprise_id=7,
    )
    # 调用 SimpleNamespace 获取 model，供后续业务分支继续处理。
    model = SimpleNamespace(
        is_active=True,
        availability_status="available",
        provider_id=2,
        collection_id=5,
    )
    # 调用 SimpleNamespace 获取 capability，供后续业务分支继续处理。
    capability = SimpleNamespace(is_manually_disabled=False, discovery_status="available", remote_model_id="gpt")
    # 准备 gets，作为当前流程的中间状态或输出数据。
    gets = {
        (Provider.__name__, 2): provider,
        (ProviderAccount.__name__, 3): account,
        (ProviderModel.__name__, 4): model,
    }
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(values=[]), _Result(value=capability)], gets=gets)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _lifecycle()._select_candidate(session, request, 1) == candidate

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="no_schedulable_account"):
        # 调用 _select_candidate 完成当前阶段的外部交互或状态处理。
        await _lifecycle()._select_candidate(_Session([_Result(values=[3])], gets=gets), request, 2)
    # 准备 capability.remote_model_id，作为当前流程的中间状态或输出数据。
    capability.remote_model_id = "changed-after-admission"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="no_schedulable_account"):
        # 调用 _select_candidate 完成当前阶段的外部交互或状态处理。
        await _lifecycle()._select_candidate(
            _Session([_Result(values=[]), _Result(value=capability)], gets=gets),
            request,
            1,
        )
    # 准备 capability.remote_model_id，作为当前流程的中间状态或输出数据。
    capability.remote_model_id = "gpt"
    # 准备 account.enterprise_id，作为当前流程的中间状态或输出数据。
    account.enterprise_id = 8
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="no_schedulable_account"):
        # 调用 _select_candidate 完成当前阶段的外部交互或状态处理。
        await _lifecycle()._select_candidate(
            _Session([_Result(values=[]), _Result(value=capability)], gets=gets),
            request,
            1,
        )
    # 准备 account.enterprise_id，作为当前流程的中间状态或输出数据。
    account.enterprise_id = 7
    # 准备 request.routing_candidate_snapshot['candidate_checksum']，作为当前流程的中间状态或输出数据。
    request.routing_candidate_snapshot["candidate_checksum"] = "0" * 64
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="routing_candidate_snapshot_invalid"):
        # 调用 _select_candidate 完成当前阶段的外部交互或状态处理。
        await _lifecycle()._select_candidate(_Session(), request, 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _lifecycle()._resolve_cost(
        _Session(), enterprise_id=7, account_scope_key="system", account_id=3, at=NOW
    ) == (None, "not_applicable")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _lifecycle()._resolve_cost(
        _Session([_Result(values=[SimpleNamespace(id=9)])]),
        enterprise_id=7,
        account_scope_key="enterprise:7",
        account_id=3,
        at=NOW,
    ) == (SimpleNamespace(id=9), "resolved")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await _lifecycle()._resolve_cost(
        _Session([_Result(values=[])]),
        enterprise_id=7,
        account_scope_key="enterprise:7",
        account_id=3,
        at=NOW,
    ) == (None, "missing")
    # 调用 _window_policies 获取 policies，供后续业务分支继续处理。
    policies = await _lifecycle()._window_policies(
        _Session(
            [
                _Result(
                    values=[
                        SimpleNamespace(window_type="five_hour", version=3),
                        SimpleNamespace(window_type="five_hour", version=2),
                        SimpleNamespace(window_type="weekly", version=4),
                    ]
                )
            ]
        ),
        scope_key="enterprise:7",
        account_id=3,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policies == {WindowType.FIVE_HOUR: 3, WindowType.WEEKLY: 4}


# 业务意图：验证 方法 test_prepare_attempt_obeys_cap_attempt_window_lease_order 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(("lease_seconds", "quota_seconds"), [(120, 300), (75, 420)])
@pytest.mark.parametrize("policy_changes_during_reservation", [False, True])
async def test_prepare_attempt_obeys_cap_attempt_window_lease_order(
    monkeypatch: pytest.MonkeyPatch,
    window_db: AsyncSession,
    lease_seconds: int,
    quota_seconds: int,
    policy_changes_during_reservation: bool,
) -> None:
    """验证真实窗口预留成功后才申请账号租约，其他领域使用替身。"""

    # 直接调用生产网关、窗口服务及仓储，覆盖之前被模拟结果掩盖的类型边界。
    from app.domains.accounting import gateway_production as module

    # 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
    from app.domains.governance.models import QuotaCycle

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import AccountWindowGuardrailPolicy, AccountWindowReservation, ProviderAccount

    # 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
    from app.domains.supply.scheduler_runtime.contracts import ReservationBundle, ReserveWindowsCommand

    # 复用真实实现 app.domains.supply.scheduler_runtime.repository，避免在本模块复制其规则
    from app.domains.supply.scheduler_runtime.repository import SqlAlchemyWindowReservationRepository

    # 复用真实实现 app.domains.supply.scheduler_runtime.reservations，避免在本模块复制其规则
    from app.domains.supply.scheduler_runtime.reservations import WindowReservationService

    # 改动部署 TTL 只影响新资源，不能覆盖已冻结的额度预留期限。
    monkeypatch.setattr(module.settings, "GATEWAY_RESOURCE_LEASE_SECONDS", lease_seconds)
    # 为 prepare_attempt_obeys_cap_attempt_window_lease_order 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module.settings, "GATEWAY_QUOTA_RESERVATION_SECONDS", 900)
    # 将启用策略真实写入数据库；本用例不再模拟窗口查询及预留结果。
    window_db.add(
        AccountWindowGuardrailPolicy(
            id=1,
            enterprise_id=7,
            scope="enterprise",
            scope_key="enterprise:7",
            account_id=3,
            window_type="five_hour",
            enabled=True,
            reserve_mode="observed_only",
            safety_ratio=Decimal("0.8"),
            fallback_only=True,
            configured_at=NOW.replace(tzinfo=None),
            version=1,
        )
    )
    # 提交事务，使本次数据库变更生效
    await window_db.commit()

    # 准备 events，作为当前流程的中间状态或输出数据。
    events: list[str] = []
    # 调用 SimpleNamespace 获取 cycle，供后续业务分支继续处理。
    cycle = SimpleNamespace(
        id=8,
        status="active",
        cycle_key="cycle-1",
        credited_quota_eq=Decimal("0"),
        quota_account_id=4005,
        period_start=NOW - timedelta(hours=1),
        period_end=NOW + timedelta(hours=1),
    )
    monkeypatch.setattr(module.SqlAlchemyGovernanceRepository, "cycle", AsyncMock(return_value=cycle))
    monkeypatch.setattr(module.SqlAlchemyGovernanceRepository, "database_time", AsyncMock(return_value=NOW))
    # 调用 SimpleNamespace 获取 selected_account，供后续业务分支继续处理。
    selected_account = SimpleNamespace(
        provider_id=2,
        enterprise_id=7,
        governance_mode="payg",
    )
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session(
        gets={
            (QuotaCycle.__name__, 8): cycle,
            (ProviderAccount.__name__, 3): selected_account,
        },
        events=events,
    )
    # 其他领域继续隔离，窗口策略查询由真实 SQLAlchemy 会话执行。
    monkeypatch.setattr(session, "execute", window_db.execute)
    # 调用 _lifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _lifecycle(session)
    # 调用 SimpleNamespace 获取 request，供后续业务分支继续处理。
    request = SimpleNamespace(
        enterprise_id=7,
        request_id="request-1",
        access_key_id=11,
        user_primary_department_id=3,
        requested_collection_id=5,
        normalized_service_tier="default",
        quota_account_id=4005,
        estimate_snapshot={
            "quota_cycle_id": 8,
            "reservation_expires_at": (NOW + timedelta(seconds=quota_seconds)).isoformat(),
        },
        billable_attempt_count=0,
        status="admitted",
        client_type="openai_chat",
        routing_candidate_snapshot={},
    )
    # 调用 SimpleNamespace 获取 reservation，供后续业务分支继续处理。
    reservation = SimpleNamespace(id=6, quota_cycle_id=8)
    # 调用 SimpleNamespace 获取 pricing，供后续业务分支继续处理。
    pricing = SimpleNamespace(
        quota_eq_amount=Decimal("2"),
        provider_id=2,
        provider_account_id=3,
        provider_model_id=4,
        collection_id=5,
        service_tier="default",
        # 恢复后的报价携带完整租户和路线键，供生产身份校验使用。
        rule=SimpleNamespace(id=9, enterprise_id=7, checksum="c" * 64, pricing_mode=SimpleNamespace(value="payg")),
        route_key=(2, 3, 4, 5, "default"),
        # The fixture isolates monetary resolution, but supplies a real serializable quote to storage.
        to_json=lambda: stored_pricing.to_json(),
        to_snapshot=lambda: stored_pricing.to_snapshot(),
    )

    # 准备 candidate，作为当前流程的中间状态或输出数据。
    # 构造已准入候选及其摘要，尝试准备只能恢复这份证据。
    from app.domains.accounting.pricing_snapshot import pack_admission_routes

    # 复用真实实现 test.unit.test_quota_eq_s3_gateway，避免在本模块复制其规则
    from test.unit.test_quota_eq_s3_gateway import _frozen_pricing

    # 为 prepare_attempt_obeys_cap_attempt_window_lease_order 准备 stored_pricing 场景数据
    stored_pricing = _frozen_pricing(provider_id=2, provider_account_id=3, rule_id=9, output_rate="2")
    # 为 prepare_attempt_obeys_cap_attempt_window_lease_order 准备 frozen_routes 场景数据
    frozen_routes = pack_admission_routes({"2:3:4": {"mode": "payg", "pricing": pricing.to_json()}})
    # 通过 request.estimate_snapshot.update 维护 test_prepare_attempt_obeys_cap_attempt_window_lease_order 的阶段集合，使后续成员处理基于最…
    request.estimate_snapshot.update(
        admission_routes=frozen_routes, admission_routes_checksum=canonical_digest(frozen_routes)
    )
    # 为 prepare_attempt_obeys_cap_attempt_window_lease_order 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module.FrozenAttemptPricing, "from_json", lambda _data: pricing)
    # 为 prepare_attempt_obeys_cap_attempt_window_lease_order 准备 candidate 场景数据
    candidate = {
        "provider_id": 2,
        "provider_scope_key": "enterprise:7",
        "provider_account_id": 3,
        "account_scope_key": "enterprise:7",
        "provider_model_id": 4,
        "served_collection_id": 5,
        "provider_model_name": "provider-model",
        "target_pool_id": 10,
        "target_id": "primary",
        "collection_version": 1,
        "account_model_binding_id": 11,
        "collection_source_id": 12,
        "endpoint_identity": "endpoint",
        "max_concurrency": 2,
    }
    # 调用 AsyncMock 获取 lifecycle._locked_request，供后续业务分支继续处理。
    lifecycle._locked_request = AsyncMock(return_value=request)
    # 调用 AsyncMock 获取 lifecycle._locked_attempt，供后续业务分支继续处理。
    lifecycle._prepared_attempt = AsyncMock(return_value=None)

    # 调用 AsyncMock 获取 lifecycle._select_candidate，供后续业务分支继续处理。
    async def select_with_diagnostic(*args, diagnostic, **kwargs):
        # 为 select_with_diagnostic 准备 diagnostic['reason'] 场景数据
        diagnostic["reason"] = "affinity_retained"
        # 将 candidate 交还调用方，作为 select_with_diagnostic 的处理结果
        return candidate

    # 为 prepare_attempt_obeys_cap_attempt_window_lease_order 准备 lifecycle._select_candidate 场景数据
    lifecycle._select_candidate = AsyncMock(side_effect=select_with_diagnostic)
    # 调用 AsyncMock 获取 lifecycle._resolve_cost，供后续业务分支继续处理。
    lifecycle._resolve_cost = AsyncMock(
        return_value=(
            SimpleNamespace(
                id=9,
                subscription_product_version_id=None,
                cost_mode="payg",
            ),
            "resolved",
        )
    )
    # 调用 AsyncMock 获取 lifecycle._provider_cap_policy，供后续业务分支继续处理。
    lifecycle._provider_cap_policy = AsyncMock(
        side_effect=lambda *_args, **_kwargs: events.append("cap:read") or SimpleNamespace()
    )
    # Observe the real version lookup so a later refactor cannot move SQL back under the quota mutex.
    read_windows = lifecycle._window_policies

    async def record_window_read(*args: object, **kwargs: object) -> dict:
        """Read real metadata while no shared quota reservation lock has been acquired."""
        # 核对 events 满足 record_window_read 的预期契约
        assert "quota:reserve" not in events
        # 保留 result 的实际执行结果，供 record_window_read 核对行为
        result = await read_windows(*args, **kwargs)
        # 通过 events.append 维护 record_window_read 的阶段集合，使后续成员处理基于最新状态
        events.append("window:read")
        # 将 result 交还调用方，作为 record_window_read 的处理结果
        return result

    # 为 prepare_attempt_obeys_cap_attempt_window_lease_order 准备 lifecycle._window_policies 场景数据
    lifecycle._window_policies = record_window_read

    async def record_quota_reservation(_authorization: object) -> SimpleNamespace:
        """隔离治理侧持久化，同时保留跨领域预留顺序断言。"""
        # 记录治理预留完成后，返回窗口路径所需的额度预留标识。
        events.append("quota:reserve")
        # 依据 policy_changes_during_reservation 区分处理路径，保证 record_quota_reservation 只执行适用分支
        if policy_changes_during_reservation:
            # A policy update after early discovery must still fail the original locked version fence.
            policy = await window_db.get(AccountWindowGuardrailPolicy, 1)
            # 为 record_quota_reservation 准备 policy.version 场景数据
            policy.version = 2
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await window_db.flush()
        # 将 reservation 交还调用方，作为 record_quota_reservation 的处理结果
        return reservation

    # 治理侧继续使用替身，仅窗口侧执行真实数据库交互。
    create_reservation = AsyncMock(side_effect=record_quota_reservation)
    # 调用 AsyncMock 获取 pricing_prepare，供后续业务分支继续处理。
    pricing_prepare = AsyncMock(return_value=pricing)
    # 调用 SimpleNamespace 获取 cap_service，供后续业务分支继续处理。
    cap_service = SimpleNamespace(
        reserve=AsyncMock(side_effect=lambda _command, *, issuance: events.append("cap:reserve"))
    )
    # 使用生产仓储与服务完成窗口预留，仅包装事件记录以验证业务顺序。
    window_repository = SqlAlchemyWindowReservationRepository(window_db)
    # 为 prepare_attempt_obeys_cap_attempt_window_lease_order 准备 window_service 场景数据
    window_service = WindowReservationService(window_repository)
    # 为 prepare_attempt_obeys_cap_attempt_window_lease_order 准备 reserve_windows 场景数据
    reserve_windows = window_service.reserve

    async def record_window_reservation(command: ReserveWindowsCommand) -> ReservationBundle:
        """在真实窗口预留成功后记录时序，失败必须继续向外传播。"""
        # 只有真实查询和写入成功，才允许测试观察到窗口已预留。
        bundle = await reserve_windows(command)
        # 通过 events.append 维护 record_window_reservation 的阶段集合，使后续成员处理基于最新状态
        events.append("window:reserve")
        # 将 bundle 交还调用方，作为 record_window_reservation 的处理结果
        return bundle

    # 包装实例方法只观察执行顺序，不替换真实预留结果。
    monkeypatch.setattr(window_service, "reserve", record_window_reservation)
    # 调用 SimpleNamespace 获取 lease_manager，供后续业务分支继续处理。
    lease_manager = SimpleNamespace(acquire=AsyncMock(side_effect=lambda _command: events.append("lease:acquire")))
    # 准备 lifecycle._lease_manager，作为当前流程的中间状态或输出数据。
    lifecycle._lease_manager = lambda _session: lease_manager
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        module,
        "GatewayAttemptPricingService",
        lambda _session: SimpleNamespace(prepare=pricing_prepare),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        module,
        "QuotaLedgerService",
        lambda _repository: SimpleNamespace(create_reservation=create_reservation),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(module, "SqlAlchemyProviderCapRepository", lambda _session: object())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(module, "ProviderCapReservationService", lambda _repository: cap_service)
    # 将外围会话替身映射到窗口专用真实仓储，保留生产窗口服务的全部逻辑。
    monkeypatch.setattr(module, "SqlAlchemyWindowReservationRepository", lambda _session: window_repository)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(module, "WindowReservationService", lambda _repository: window_service)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(module, "ReserveProviderCapCommand", lambda **values: SimpleNamespace(**values))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(module, "AcquireAccountLeaseCommand", lambda **values: SimpleNamespace(**values))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(module, "attempt_state_from_model", lambda row, **_values: row)

    # 调用 SimpleNamespace 获取 request_state，供后续业务分支继续处理。
    request_state = SimpleNamespace(
        identity=SimpleNamespace(enterprise_id=7),
        request_id="request-1",
        admission_context=SimpleNamespace(routing_candidate_snapshot={}),
        pricing_input=SimpleNamespace(
            estimated_quantities=SimpleNamespace(),
            to_json=lambda: {"estimated_quantities": {}},
        ),
    )
    # 调用 SimpleNamespace 获取 command，供后续业务分支继续处理。
    command = SimpleNamespace(
        request=request_state,
        attempt_no=1,
        outbound_body={"model": "alias"},
        prepared_at=NOW,
    )
    # 调用 prepare_attempt 获取 (attempt, replayed)，供后续业务分支继续处理。
    if policy_changes_during_reservation:
        # Reject before Redis acquisition or a stale window reservation can survive the policy change.
        lifecycle._fail_unstarted_request = AsyncMock()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 prepare_attempt_obeys_cap_attempt_window_lease_order 通过
        with pytest.raises(GatewayStateError, match="window_policy_fence_conflict"):
            # 等待 lifecycle.prepare_attempt 完成 test_prepare_attempt_obeys_cap_attempt_window_lease_order 此阶段的边界操作
            await lifecycle.prepare_attempt(command)
        # 核对 Await.scalars(…).all、Await.scalars、window_db.execute、select、Acco… 满足 prepare_attempt_obeys_cap_attempt_win…
        assert (await window_db.execute(select(AccountWindowReservation))).scalars().all() == []
        # 核对 prepare_attempt_obeys_cap_attempt_window_lease_order 的调用或失败契约，防止仅返回成功而漏验副作用
        lease_manager.acquire.assert_not_awaited()
        # 核对 prepare_attempt_obeys_cap_attempt_window_lease_order 的调用或失败契约，防止仅返回成功而漏验副作用
        lifecycle._fail_unstarted_request.assert_awaited_once_with(command, code="window_policy_fence_conflict")
        # 在 test_prepare_attempt_obeys_cap_attempt_window_lease_order 此路径结束处理，避免落入后续不适用的操作
        return
    # 为 prepare_attempt_obeys_cap_attempt_window_lease_order 准备 (attempt, replayed) 场景数据
    attempt, replayed = await lifecycle.prepare_attempt(command)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert replayed is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.provider_id == 2
    # 核对 attempt.pricing_snapshot 满足 prepare_attempt_obeys_cap_attempt_window_lease_order 的预期契约
    assert attempt.pricing_snapshot["routing_diagnostic"]["reason"] == "affinity_retained"
    # 核对 attempt.pricing_snapshot 满足 prepare_attempt_obeys_cap_attempt_window_lease_order 的预期契约
    assert attempt.pricing_snapshot["routing_diagnostic"]["selection_ms"] >= 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.quota_reservation_id == 6
    # Policy discovery precedes the account mutex while all financial writes retain their prior order.
    assert events.index("cap:read") < events.index("quota:reserve")
    # 核对 events.index 满足 prepare_attempt_obeys_cap_attempt_window_lease_order 的预期契约
    assert events.index("window:read") < events.index("quota:reserve")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert events.index("quota:reserve") < events.index("cap:reserve")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert events.index("cap:reserve") < events.index("attempt:add")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert events.index("attempt:flush") < events.index("window:reserve")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert events.index("window:reserve") < events.index("lease:acquire")
    # 准备成功必须伴随真实窗口责任记录，不能只凭模拟服务的调用次数判断。
    windows = (await window_db.execute(select(AccountWindowReservation))).scalars().all()
    # 核对 len、windows 满足 prepare_attempt_obeys_cap_attempt_window_lease_order 的预期契约
    assert len(windows) == 1
    # 核对 windows[索引].request_id、windows[索引].policy_version、windows[索引].es… 满足 prepare_attempt_obeys_cap_attempt_window_…
    assert (windows[0].request_id, windows[0].policy_version, windows[0].estimated_quota_eq) == (
        "request-1",
        1,
        Decimal("2"),
    )
    # 初始 cap、账户槽位和真实窗口记录采用同一资源期限。
    expires = NOW + timedelta(seconds=lease_seconds)
    # 核对 cap_service.reserve.await_args.args[索引].expires_at、expires、cap_s… 满足 prepare_attempt_obeys_cap_attempt_window_…
    assert cap_service.reserve.await_args.args[0].expires_at == expires
    # 核对 lease_manager.acquire.await_args.args[索引].expires…、expires、lease… 满足 prepare_attempt_obeys_cap_attempt_window_…
    assert lease_manager.acquire.await_args.args[0].expires_at == expires
    # 核对 windows[索引].expires_at、expires.replace、windows 满足 prepare_attempt_obeys_cap_attempt_window_lease_order 的预期契约
    assert windows[0].expires_at == expires.replace(tzinfo=None)
    # 核对 create_reservation.await_args.args[索引].expires_at、NOW、create_res… 满足 prepare_attempt_obeys_cap_attempt_window_…
    assert create_reservation.await_args.args[0].expires_at == NOW + timedelta(seconds=quota_seconds)
    # 核对 windows[索引].status、windows 满足 prepare_attempt_obeys_cap_attempt_window_lease_order 的预期契约
    assert windows[0].status == "reserved"
    # 核对 request.status 满足 prepare_attempt_obeys_cap_attempt_window_lease_order 的预期契约
    assert request.status == "reserved"


# 业务意图：A failed slot claim rolls back preparation and ends the unstarted request.
@pytest.mark.asyncio
@pytest.mark.parametrize("reason,status", [("account_lease_capacity_exhausted", 429), ("quota_cycle_unavailable", 409)])
async def test_capacity_rejection_is_429_and_does_not_leave_request_in_progress(reason: str, status: int) -> None:
    """A failed slot claim rolls back preparation and ends the unstarted request."""

    # 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
    from app.domains.supply.scheduler_runtime.contracts import AccountLeaseCapacityError

    # 调用 SimpleNamespace 获取 row，供后续业务分支继续处理。
    row = SimpleNamespace(status="admitted", billable_attempt_count=0, failure_code=None, completed_at=None)
    # 调用 _lifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _lifecycle(_Session())
    # 调用 AsyncMock 获取 lifecycle._locked_request，供后续业务分支继续处理。
    lifecycle._locked_request = AsyncMock(return_value=row)
    # 准备 failure，作为当前流程的中间状态或输出数据。
    failure = AccountLeaseCapacityError() if status == 429 else GatewayStateError(reason, status_code=status)
    # 调用 AsyncMock 获取 lifecycle._prepare_attempt_transaction，供后续业务分支继续处理。
    lifecycle._prepare_attempt_transaction = AsyncMock(side_effect=failure)
    # 调用 SimpleNamespace 获取 command，供后续业务分支继续处理。
    command = SimpleNamespace(
        request=SimpleNamespace(
            identity=SimpleNamespace(enterprise_id=7), request_id="request-1", admission_context=None
        ),
        attempt_no=1,
        prepared_at=NOW,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError) as caught:
        # 调用 prepare_attempt 完成当前阶段的外部交互或状态处理。
        await lifecycle.prepare_attempt(command)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.status_code == status
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.code == reason
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.status == "failed" and row.failure_code == caught.value.code
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.completed_at == NOW.replace(tzinfo=None)


# 业务意图：验证 方法 test_prepare_attempt_releases_redis_slot_when_mysql_commit_fails 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_prepare_attempt_releases_redis_slot_when_mysql_commit_fails() -> None:
    """验证 方法 test_prepare_attempt_releases_redis_slot_when_mysql_commit_fails 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _lifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _lifecycle()
    # 调用 SimpleNamespace 获取 claim，供后续业务分支继续处理。
    claim = SimpleNamespace(version=3)
    # 调用 SimpleNamespace 获取 grant，供后续业务分支继续处理。
    grant = SimpleNamespace(slot_claim=claim)

    # 业务意图：为测试场景构造 方法 fail_commit 所需的输入、状态或替身。
    async def fail_commit(_command, lease_grants, **_kwargs):
        """为测试场景构造 方法 fail_commit 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        lease_grants.append(grant)
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("mysql commit failed")

    # 准备 lifecycle._prepare_attempt_transaction，作为当前流程的中间状态或输出数据。
    lifecycle._prepare_attempt_transaction = fail_commit
    # 调用 SimpleNamespace 获取 lifecycle._slot_backend，供后续业务分支继续处理。
    lifecycle._slot_backend = SimpleNamespace(release=AsyncMock())
    # 调用 SimpleNamespace 获取 command，供后续业务分支继续处理。
    command = SimpleNamespace(prepared_at=NOW, request=SimpleNamespace(admission_context=None))

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="mysql commit failed"):
        # 调用 prepare_attempt 完成当前阶段的外部交互或状态处理。
        await lifecycle.prepare_attempt(command)

    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    lifecycle._slot_backend.release.assert_awaited_once_with(
        claim=claim,
        expected_version=3,
        now=NOW,
    )


# 业务意图：验证 方法 test_attempt_wrappers_and_identity_helpers 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_attempt_wrappers_and_identity_helpers(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_attempt_wrappers_and_identity_helpers 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _attempt_row 获取 row，供后续业务分支继续处理。
    row = _attempt_row()
    # 调用 _lifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _lifecycle(_Session())
    # 调用 SimpleNamespace 获取 lifecycle._attempt_port，供后续业务分支继续处理。
    lifecycle._attempt_port = SimpleNamespace(
        mark_dispatching=AsyncMock(return_value=row), heartbeat=AsyncMock(return_value=row)
    )
    # 调用 AsyncMock 获取 lifecycle._replay_lease_grant，供后续业务分支继续处理。
    lifecycle._replay_lease_grant = AsyncMock(return_value=None)
    # 调用 mark_dispatching 获取 marked，供后续业务分支继续处理。
    marked = await lifecycle.mark_dispatching(_attempt_state(), at=NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert marked.status is AttemptLifecycleStatus.DISPATCHING
    # The SQL port now owns both fences in one transaction; wrapper must pass the backend and preserve rejection.
    assert (await lifecycle.heartbeat(_attempt_state(), at=NOW)).status is AttemptLifecycleStatus.DISPATCHING
    # 核对 lifecycle._slot_backend、lifecycle._attempt_port.heartbeat.await_… 满足 attempt_wrappers_and_identity_helpers 的预期…
    assert lifecycle._attempt_port.heartbeat.await_args.kwargs["slot_backend"] is lifecycle._slot_backend
    # 核对 attempt_wrappers_and_identity_helpers 的调用或失败契约，防止仅返回成功而漏验副作用
    lifecycle._replay_lease_grant.assert_not_awaited()
    # 为 attempt_wrappers_and_identity_helpers 准备 lifecycle._attempt_port.heartbeat.side_effect 场景数据
    lifecycle._attempt_port.heartbeat.side_effect = GatewayStateError("account_lease_inactive")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 attempt_wrappers_and_identity_helpers 通过
    with pytest.raises(GatewayStateError, match="account_lease_inactive"):
        # 等待 lifecycle.heartbeat 完成 test_attempt_wrappers_and_identity_helpers 此阶段的边界操作
        await lifecycle.heartbeat(_attempt_state(), at=NOW)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle._lease_id("enterprise:7", "request", 1, 3).startswith("lease-")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle._enterprise(_attempt_state()) == 7
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="attempt_enterprise_missing"):
        # 调用 _enterprise 完成当前阶段的外部交互或状态处理。
        lifecycle._enterprise(_attempt_state(enterprise_id=None))

    # 调用 SimpleNamespace 获取 canonical，供后续业务分支继续处理。
    canonical = SimpleNamespace(id=5, code="gpt", model_family="gpt")
    # 调用 _collection_identity 获取 identity，供后续业务分支继续处理。
    identity = await lifecycle._collection_identity(_Session(gets={("ModelCollection", 5): canonical}), 5)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert identity.code == "gpt"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="collection_missing"):
        # 调用 _collection_identity 完成当前阶段的外部交互或状态处理。
        await lifecycle._collection_identity(_Session(), 5)


# 业务意图：验证 方法 test_cap_window_and_lease_replay_helpers 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_cap_window_and_lease_replay_helpers() -> None:
    """验证 方法 test_cap_window_and_lease_replay_helpers 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _lifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _lifecycle()
    # 调用 _attempt_row 获取 attempt，供后续业务分支继续处理。
    attempt = _attempt_row()
    # 调用 SimpleNamespace 获取 cap，供后续业务分支继续处理。
    cap = SimpleNamespace(id=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle._cap_row(_Session([_Result(value=cap)]), attempt) is cap
    # 准备 windows，作为当前流程的中间状态或输出数据。
    windows = [SimpleNamespace(window_type="five_hour", version=1)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle._window_rows(_Session([_Result(values=windows)]), attempt) == tuple(windows)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle._replay_lease_grant(_Session([_Result(value=None)]), attempt, at=NOW) is None
    # 调用 SimpleNamespace 获取 expired，供后续业务分支继续处理。
    expired = SimpleNamespace(released_at=None, expires_at=(NOW - timedelta(seconds=1)).replace(tzinfo=None))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await lifecycle._replay_lease_grant(_Session([_Result(value=expired)]), attempt, at=NOW) is None
    # 调用 SimpleNamespace 获取 active，供后续业务分支继续处理。
    active = SimpleNamespace(
        released_at=None,
        expires_at=(NOW + timedelta(minutes=1)).replace(tzinfo=None),
        enterprise_id=7,
        scope_key="enterprise:7",
        account_id=3,
        request_id="request-1",
        attempt_no=1,
        lease_id="lease-id",
        acquired_at=NOW.replace(tzinfo=None),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="provider_account_missing"):
        # 调用 _replay_lease_grant 完成当前阶段的外部交互或状态处理。
        await lifecycle._replay_lease_grant(_Session([_Result(value=active)]), attempt, at=NOW)


# 业务意图：验证 方法 test_terminal_unknown_recovery_and_settlement_transactions 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_terminal_unknown_recovery_and_settlement_transactions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_terminal_unknown_recovery_and_settlement_transactions 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway_production as module

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(module, "request_state_from_model", lambda row, _reservation: row.status)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    # 返回真正的状态投影，恢复领取需要在投影上携带版本。
    monkeypatch.setattr(
        module,
        "attempt_state_from_model",
        lambda row, **_kwargs: _attempt_state(status=AttemptLifecycleStatus(row.status)),
    )
    # 调用 SimpleNamespace 获取 request_state，供后续业务分支继续处理。
    request_state = SimpleNamespace(request_id="request-1", identity=SimpleNamespace(enterprise_id=7))
    # 调用 _attempt_state 获取 attempt_state，供后续业务分支继续处理。
    attempt_state = _attempt_state()
    # 调用 SimpleNamespace 获取 request_row，供后续业务分支继续处理。
    request_row = SimpleNamespace(
        enterprise_id=7,
        request_id="request-1",
        status="upstream_running",
        completed_at=None,
        client_type="openai",
    )
    # 调用 SimpleNamespace 获取 reservation，供后续业务分支继续处理。
    reservation = SimpleNamespace(id=8)
    # 调用 _attempt_row 获取 attempt_row，供后续业务分支继续处理。
    attempt_row = _attempt_row(status="prepared")
    # 调用 _lifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _lifecycle(_Session())
    # 调用 AsyncMock 获取 lifecycle._locked_request，供后续业务分支继续处理。
    lifecycle._locked_request = AsyncMock(return_value=request_row)
    # 调用 AsyncMock 获取 lifecycle._locked_quota，供后续业务分支继续处理。
    lifecycle._locked_quota = AsyncMock(return_value=reservation)
    # 调用 AsyncMock 获取 lifecycle._locked_attempt，供后续业务分支继续处理。
    lifecycle._locked_attempt = AsyncMock(return_value=attempt_row)
    # 调用 AsyncMock 获取 lifecycle._release_supply_rows，供后续业务分支继续处理。
    lifecycle._release_supply_rows = AsyncMock()
    # 调用 AsyncMock 获取 release_reservation，供后续业务分支继续处理。
    release_reservation = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        module,
        "QuotaLedgerService",
        lambda _repository: SimpleNamespace(release_reservation=release_reservation),
    )
    # 调用 finish_without_usage 获取 finished，供后续业务分支继续处理。
    finished = await lifecycle.finish_without_usage(request_state, attempt_state, final_attempt=False, at=NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert finished[0] == "admitted" and finished[1].status is AttemptLifecycleStatus.CANCELLED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not attempt_row.may_have_consumed
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    release_reservation.assert_awaited_once()

    # 准备 request_row.status，作为当前流程的中间状态或输出数据。
    request_row.status = "upstream_running"
    # 准备 attempt_row.status，作为当前流程的中间状态或输出数据。
    attempt_row.status = "dispatching"
    # 调用 _lifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _lifecycle(_Session())
    # 调用 AsyncMock 获取 lifecycle._locked_request，供后续业务分支继续处理。
    lifecycle._locked_request = AsyncMock(return_value=request_row)
    # 调用 AsyncMock 获取 lifecycle._locked_quota，供后续业务分支继续处理。
    lifecycle._locked_quota = AsyncMock(return_value=reservation)
    # 调用 AsyncMock 获取 lifecycle._locked_attempt，供后续业务分支继续处理。
    lifecycle._locked_attempt = AsyncMock(return_value=attempt_row)
    # 调用 AsyncMock 获取 lifecycle._release_lease，供后续业务分支继续处理。
    lifecycle._release_lease = AsyncMock()
    # 调用 mark_unknown 获取 unknown，供后续业务分支继续处理。
    unknown = await lifecycle.mark_unknown(
        request_state,
        attempt_state,
        deadline_at=NOW + timedelta(hours=1),
        at=NOW,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert unknown[0] == "unknown_usage" and unknown[1].status is AttemptLifecycleStatus.UNKNOWN_USAGE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt_row.reconciliation_required

    # 调用 _lifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _lifecycle(_Session([_Result(value=None), _Result(values=[])]))
    lifecycle._locked_attempt = AsyncMock(return_value=attempt_row)
    # 调用 AsyncMock 获取 lifecycle._release_lease，供后续业务分支继续处理。
    lifecycle._release_lease = AsyncMock()
    # 调用 settle_supply 完成当前阶段的外部交互或状态处理。
    # 供应完成与请求终态必须在同一事务，因此替身也提供请求行。
    lifecycle._locked_request = AsyncMock(return_value=request_row)
    # 等待 lifecycle.settle_supply 完成 test_terminal_unknown_recovery_and_settlement_transactions 此阶段的边界操作
    await lifecycle.settle_supply(attempt_state, confirmed_quota_eq=Decimal("1"), at=NOW)
    # 核对 attempt_row.settlement_status 满足 terminal_unknown_recovery_and_settlement_transactions 的预期契约
    assert attempt_row.settlement_status == "completed"
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    lifecycle._release_lease.assert_awaited_once()

    # 准备 request_row.status，作为当前流程的中间状态或输出数据。
    request_row.status = "accounting_pending"
    # This next scenario represents a legacy unresolved attempt, not the task just completed above.
    attempt_row.settlement_status = None
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = [(attempt_row.enterprise_id, attempt_row.request_id, attempt_row.attempt_no)]
    # 调用 _lifecycle 获取 lifecycle，供后续业务分支继续处理。
    # Discovery, request guard, attempt guard and provider name now belong to sequential short transactions.
    attempt_row.heartbeat_at = NOW.replace(tzinfo=None)
    # 为 terminal_unknown_recovery_and_settlement_transactions 准备 lifecycle 场景数据
    lifecycle = _lifecycle(
        _Session([_Result(values=rows)]),
        _Session([_Result(value=request_row), _Result(value=attempt_row), _Result(value="gpt")]),
    )
    # 调用 AsyncMock 获取 lifecycle._quota_by_request，供后续业务分支继续处理。
    lifecycle._quota_by_request = AsyncMock(return_value=reservation)
    # 调用 recovery_candidates 获取 recovered，供后续业务分支继续处理。
    recovered = await lifecycle.recovery_candidates(stale_before=NOW, limit=0)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert recovered[0][0] == "accounting_pending"
    # 核对 recovered[索引][索引].status、AttemptLifecycleStatus.UNKNOWN_USAGE、re… 满足 terminal_unknown_recovery_and_settlement_…
    assert recovered[0][1].status is AttemptLifecycleStatus.UNKNOWN_USAGE
    # 核对 recovered[索引][索引].recovery_version、attempt_row.version、recovered 满足 terminal_unknown_recovery_and_settlement_t…
    assert recovered[0][1].recovery_version == attempt_row.version

    # 调用 _lifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _lifecycle(_Session())
    # 调用 AsyncMock 获取 lifecycle._locked_attempt，供后续业务分支继续处理。
    lifecycle._locked_attempt = AsyncMock(return_value=SimpleNamespace(raw_usage_snapshot=None))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="accounting_evidence_missing"):
        # 调用 resume_accounting 完成当前阶段的外部交互或状态处理。
        await lifecycle.resume_accounting(request_state, attempt_state, at=NOW)


# 验证 selected_block_is_terminal_before_cost_prices_or_reservations 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_selected_block_is_terminal_before_cost_prices_or_reservations(monkeypatch):

    # 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
    from app.domains.accounting.contracts import canonical_digest

    # 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
    from app.domains.accounting.gateway_runtime import PrepareAttemptCommand

    # 为 selected_block_is_terminal_before_cost_prices_or_reservations 准备 route 场景数据
    route = {"mode": "payg", "service_tier_policy": {"action": "block", "block_message": "Fast is disabled"}}

    # A blocked route has no quote but still uses the sole current admission envelope.
    from app.domains.accounting.pricing_snapshot import pack_admission_routes

    # 为 selected_block_is_terminal_before_cost_prices_or_reservations 准备 routes 场景数据
    routes = pack_admission_routes({"2:3:4": route})
    # 为 selected_block_is_terminal_before_cost_prices_or_reservations 准备 row 场景数据
    row = SimpleNamespace(
        enterprise_id=7,
        request_id="blocked",
        status="admitted",
        billable_attempt_count=0,
        estimate_snapshot={"admission_routes": routes, "admission_routes_checksum": canonical_digest(routes)},
    )
    # 为 selected_block_is_terminal_before_cost_prices_or_reservations 准备 lifecycle 场景数据
    lifecycle = _lifecycle(_Session(), _Session())
    # 为 selected_block_is_terminal_before_cost_prices_or_reservations 准备 lifecycle._locked_request 场景数据
    lifecycle._locked_request = AsyncMock(return_value=row)
    # 为 selected_block_is_terminal_before_cost_prices_or_reservations 准备 lifecycle._prepared_attempt 场景数据
    lifecycle._prepared_attempt = AsyncMock(return_value=None)
    # 为 selected_block_is_terminal_before_cost_prices_or_reservations 准备 lifecycle._select_candidate 场景数据
    lifecycle._select_candidate = AsyncMock(
        return_value={"provider_id": 2, "provider_account_id": 3, "provider_model_id": 4}
    )
    # 为 selected_block_is_terminal_before_cost_prices_or_reservations 准备 lifecycle._resolve_cost 场景数据
    lifecycle._resolve_cost = AsyncMock(side_effect=AssertionError("blocked routes cannot resolve costs"))
    # 为 selected_block_is_terminal_before_cost_prices_or_reservations 准备 request 场景数据
    request = SimpleNamespace(
        admission_context=SimpleNamespace(routing_candidate_snapshot={}),
        pricing_input=object(),
        identity=SimpleNamespace(enterprise_id=7),
        request_id="blocked",
    )
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 selected_block_is_terminal_before_cost_prices_or_reservations 通过
    with pytest.raises(GatewayStateError, match="Fast is disabled") as error:
        # 等待 lifecycle.prepare_attempt 完成 test_selected_block_is_terminal_before_cost_prices_or_reservations 此阶段的边界操作
        await lifecycle.prepare_attempt(PrepareAttemptCommand(request, 1, {}, NOW))
    # 核对 error.value.status_code 满足 selected_block_is_terminal_before_cost_prices_or_reservations 的预期契约
    assert error.value.status_code == 403
    # 核对 error.value.code 满足 selected_block_is_terminal_before_cost_prices_or_reservations 的预期契约
    assert error.value.code == "service_tier_blocked"
    # 核对 row.status 满足 selected_block_is_terminal_before_cost_prices_or_reservations 的预期契约
    assert row.status == "failed"
    # 核对 row.estimate_snapshot、route 满足 selected_block_is_terminal_before_cost_prices_or_reservations 的预期契约
    assert row.estimate_snapshot["rejected_service_tier_policy"] == route["service_tier_policy"]
    # 核对 selected_block_is_terminal_before_cost_prices_or_reservations 的调用或失败契约，防止仅返回成功而漏验副作用
    lifecycle._select_candidate.assert_awaited_once()
    # 核对 selected_block_is_terminal_before_cost_prices_or_reservations 的调用或失败契约，防止仅返回成功而漏验副作用
    lifecycle._resolve_cost.assert_not_awaited()
