"""BUG-14: HTTP admission, real detection/persistence, delivery and investigation.

SQLite stores policies, events and internal review usage in isolated sessions.
Authentication, routing, customer accounting and network services use test doubles.
The proxy, admission, state machine, streaming and audit code run unchanged.
"""

# 模块说明：实现 test_request_audit_acceptance 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_request_audit_acceptance 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 dataclass, replace 依赖，使 test_request_audit_acceptance 使用标准接口完成其职责
from dataclasses import dataclass, replace

# 装配 datetime 依赖，使 test_request_audit_acceptance 使用标准接口完成其职责
from datetime import datetime

# 装配 hashlib 依赖，使 test_request_audit_acceptance 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_request_audit_acceptance 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_request_audit_acceptance 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_request_audit_acceptance 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_request_audit_acceptance 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_request_audit_acceptance 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_admission as admission

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import AccountingScope, ScopeSnapshot

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    AdmissionCommand,
    DispatchEvidence,
    GatewayRequestState,
    GatewayStateMachine,
    UpstreamDispatchCommand,
)

# 复用真实实现 app.domains.accounting.gateway_streaming，避免在本模块复制其规则
from app.domains.accounting.gateway_streaming import ProductionGatewayStreamAdapter

# 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import normalize_provider_usage

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ContentSafetyProviderConfig

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaAccount

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import (
    content_integrity,
    content_safety_api,
    request_audit,
    request_audit_api,
    review_usage,
)

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用真实实现 app.domains.integrations.request_audit_middleware，避免在本模块复制其规则
from app.domains.integrations.request_audit_middleware import RequestAuditMiddleware

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry

# 复用真实实现 app.domains.integrations.review_usage_models，避免在本模块复制其规则
from app.domains.integrations.review_usage_models import ContentReviewCall

# 复用真实实现 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import utc_naive_now

# 复用真实实现 app.domains.platform.models.cel_rule，避免在本模块复制其规则
from app.domains.platform.models.cel_rule import CelRule

# 复用真实实现 app.domains.platform.models.content_detection_rule，避免在本模块复制其规则
from app.domains.platform.models.content_detection_rule import ContentDetectionRule

# 复用真实实现 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import ContentSafetyPolicy

# 复用真实实现 app.domains.platform.models.licensing，避免在本模块复制其规则
from app.domains.platform.models.licensing import LicensingInstallation

# 复用真实实现 app.domains.platform.models.masking_rule，避免在本模块复制其规则
from app.domains.platform.models.masking_rule import MaskingRule

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import LocalInferenceError

# 复用真实实现 test.unit.test_be08_gateway_admission_acceptance，避免在本模块复制其规则
from test.unit.test_be08_gateway_admission_acceptance import common

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import SECRET, cloud_transport, local_adapter

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import audit_db as audit_db


# 准备 RAW_MARKERS，作为当前流程的中间状态或输出数据。
RAW_MARKERS = ("SYNTHETIC_PHONE", "SYNTHETIC_EMAIL")
# 准备 PRIVATE_REPLY，作为当前流程的中间状态或输出数据。
PRIVATE_REPLY = "SYNTHETIC_PROVIDER_PRIVATE_REPLY"
# 准备 PROTOCOLS，作为当前流程的中间状态或输出数据。
PROTOCOLS = (
    ("openai_chat", "/v1/chat/completions"),
    ("openai_responses", "/v1/responses"),
    ("anthropic_messages", "/v1/messages"),
)


# 业务意图：Define expected observable outcomes independently of the evaluator.
@dataclass(frozen=True)
class Scenario:
    """Define expected observable outcomes independently of the evaluator."""

    # 准备 name，作为当前流程的中间状态或输出数据。
    name: str
    # 准备 action，作为当前流程的中间状态或输出数据。
    action: str = "mask"
    # 准备 cloud，作为当前流程的中间状态或输出数据。
    cloud: str = "allow"
    # 准备 local，作为当前流程的中间状态或输出数据。
    local: str = "allow"
    # 准备 cloud_mode，作为当前流程的中间状态或输出数据。
    cloud_mode: str = "continue"
    # 准备 local_mode，作为当前流程的中间状态或输出数据。
    local_mode: str = "continue"
    # 准备 strategy，作为当前流程的中间状态或输出数据。
    strategy: str = "or"
    # 准备 cloud_calls，作为当前流程的中间状态或输出数据。
    cloud_calls: int = 1
    # 准备 local_calls，作为当前流程的中间状态或输出数据。
    local_calls: int = 1


# 准备 SCENARIOS，作为当前流程的中间状态或输出数据。
SCENARIOS = (
    Scenario("clean", action="allow"),
    Scenario("mask"),
    Scenario("policy_disabled", cloud_calls=0, local_calls=0),
    Scenario("stage_disabled", cloud_calls=0, local_calls=0),
    Scenario("regex_block", action="block", cloud_calls=0, local_calls=0),
    Scenario("cel_block", action="block", cloud_calls=0, local_calls=0),
    Scenario("invalid_mask", action="block", cloud_calls=0, local_calls=0),
    Scenario("oversize", action="block", cloud_calls=0, local_calls=0),
    Scenario("cloud_block", action="block", cloud="block", local_calls=0),
    Scenario("cloud_error_block", action="block", cloud="error", cloud_mode="block", local_calls=0),
    Scenario("cloud_error_continue", cloud="error"),
    Scenario("cloud_error_local_block", action="block", cloud="error", local="block"),
    Scenario("local_error_block", action="block", local="error", local_mode="block"),
    Scenario("local_error_continue", local="error"),
    Scenario("and_allow", cloud="block", strategy="and"),
    Scenario("and_error", action="block", cloud="block", local="error", strategy="and"),
    Scenario("warn_then_log", action="warn", local="log"),
    Scenario("warn_then_regex_log", action="warn"),
    Scenario("warn_then_cel_log", action="warn"),
    Scenario("warn_then_cloud_log", action="warn", cloud="log"),
)


# 业务意图：Keep the admission-generated identity while using in-memory customer accounting.
class ArrivalLifecycle(FakeGatewayLifecycle):
    """Keep the admission-generated identity while using in-memory customer accounting."""

    # 业务意图：Mirror production request identity selection; retain the existing lifecycle fake.
    async def admit(self, command: AdmissionCommand) -> tuple[GatewayRequestState, bool]:
        """Mirror production request identity selection; retain the existing lifecycle fake."""
        # 调用 admit 获取 (state, replayed)，供后续业务分支继续处理。
        state, replayed = await super().admit(command)
        # 准备 original_id，作为当前流程的中间状态或输出数据。
        original_id = state.request_id
        # 调用 replace 获取 state，供后续业务分支继续处理。
        state = replace(state, request_id=command.request_snapshot["request_id"])
        # 调用 pop 完成当前阶段的外部交互或状态处理。
        self.requests.pop(original_id)
        # 准备 self.requests[state.request_id]，作为当前流程的中间状态或输出数据。
        self.requests[state.request_id] = state
        # 将现行冻结计价绑定到准入生成的请求标识，供后续预留与结算使用。
        self.pricings[state.request_id] = self.pricings.pop(original_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return state, replayed


# 业务意图：Capture the actual outbound command and provide deterministic model bytes/usage.
class SyntheticUpstream(FakeUpstream):
    """Capture the actual outbound command and provide deterministic model bytes/usage."""

    # 业务意图：Initialize delivery observations and a synthetic successful completion.
    def __init__(self) -> None:
        """Initialize delivery observations and a synthetic successful completion."""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__()
        # 准备 self.commands，作为当前流程的中间状态或输出数据。
        self.commands: list[UpstreamDispatchCommand] = []
        # 准备 self.closed，作为当前流程的中间状态或输出数据。
        self.closed = False
        # 准备 self.payload，作为当前流程的中间状态或输出数据。
        self.payload = {"id": "reply", "choices": [{"message": {"content": PRIVATE_REPLY}}]}
        # 准备 self.chunks，作为当前流程的中间状态或输出数据。
        self.chunks = [b'data: {"delta":"SYNTHETIC_PROVIDER_', b'PRIVATE_REPLY"}\n\n', b"data: [DONE]\n\n"]

    # 业务意图：Keep customer model usage distinct from the internal review's 120/15 tokens.
    def evidence(self) -> DispatchEvidence:
        """Keep customer model usage distinct from the internal review's 120/15 tokens."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return DispatchEvidence(
            payload=self.payload,
            normalization=normalize_provider_usage(
                {"usage": {"prompt_tokens": 21, "completion_tokens": 8}}, "openai_chat"
            ),
            first_byte_received=True,
            status_code=200,
        )

    # 业务意图：Observe the non-streaming request at the network boundary.
    async def dispatch(self, command: UpstreamDispatchCommand) -> DispatchEvidence:
        """Observe the non-streaming request at the network boundary."""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.commands.append(command)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.evidence()

    # 业务意图：Observe the streaming request before any response bytes are delivered.
    async def open_stream(self, command: UpstreamDispatchCommand) -> "SyntheticUpstream":
        """Observe the streaming request before any response bytes are delivered."""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.commands.append(command)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：Return split response bytes to exercise the actual streaming relay.
    async def iter_bytes(self) -> AsyncIterator[bytes]:
        """Return split response bytes to exercise the actual streaming relay."""
        # 遍历 self.chunks，逐项执行当前集合的处理逻辑。
        for chunk in self.chunks:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield chunk

    # 业务意图：Track ownership cleanup after relay completion.
    async def aclose(self) -> None:
        """Track ownership cleanup after relay completion."""
        # 准备 self.closed，作为当前流程的中间状态或输出数据。
        self.closed = True


# 业务意图：Extend the isolated audit database with real policy, rule and integrity tables.
@pytest.fixture
async def chain_db(
    audit_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Extend the isolated audit database with real policy, rule and integrity tables."""
    # 准备 engine，作为当前流程的中间状态或输出数据。
    engine = audit_db.kw["bind"]

    # 业务意图：Supply MySQL's UTC clock for the production admission query on SQLite.
    def functions(connection: Any, _record: Any) -> None:
        """Supply MySQL's UTC clock for the production admission query on SQLite."""
        # 调用 create_function 完成当前阶段的外部交互或状态处理。
        connection.create_function("utc_timestamp", 1, lambda _precision: utc_naive_now().isoformat(" "))

    # 调用 listen 完成当前阶段的外部交互或状态处理。
    event.listen(engine.sync_engine, "connect", functions)
    # 调用 dispose 完成当前阶段的外部交互或状态处理。
    await engine.dispose()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with engine.begin() as connection:
        # 遍历 (ContentEventChainHead, ContentSafetyPolicy, MaskingRule, ContentDetect…，逐项执行当前集合的处理逻辑。
        for model in (
            ContentEventChainHead,
            ContentSafetyPolicy,
            MaskingRule,
            ContentDetectionRule,
            CelRule,
            ContentSafetyProviderConfig,
            QuotaAccount,
            # 保留真实授权读取与人数统计；空部署按社区策略处理，不替换运行时守卫。
            LicensingInstallation,
            User,
        ):
            # 准备 table，作为当前流程的中间状态或输出数据。
            table = model.__table__
            # 保证内部不变量成立，避免无效状态继续传播。
            assert isinstance(table, Table)
            # 调用 run_sync 完成当前阶段的外部交互或状态处理。
            await connection.run_sync(table.create)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(review_usage, "async_session", audit_db)
    # SQLite user functions return text; this adapts the test clock, not admission decisions.
    to_utc = admission._utc
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(admission, "_utc", lambda value: to_utc(datetime.fromisoformat(value)))
    # 执行当前表达式，保持其副作用和初始化时序。
    yield audit_db


# 业务意图：Persist enabled settings and two ordered masking rules for real runtime queries.
async def configure(factory: async_sessionmaker[AsyncSession], case: Scenario) -> None:
    """Persist enabled settings and two ordered masking rules for real runtime queries."""
    # 准备 settings，作为当前流程的中间状态或输出数据。
    settings = {
        **content_safety_api._default_policy(),
        "enabled": case.name != "policy_disabled",
        "input_validation_enabled": case.name != "stage_disabled",
        "output_validation_enabled": True,  # Even a true stored flag must remain deferred.
        "local_llm_enabled": True,
        "cloud_enabled": True,
        "cel_enabled": True,
        "local_account_pool_id": 3,
        "local_collection_id": 4,
        "llm_timeout_ms": 60000,
        "llm_temperature": 0.7,
        "llm_max_tokens": 512,
        "cloud_combine_strategy": case.strategy,
        "cloud_failure_mode": case.cloud_mode,
        "llm_failure_mode": case.local_mode,
        "max_content_chars": 100 if case.name == "oversize" else 10000,
    }
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with factory() as db:
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(ContentSafetyPolicy(id=1, enterprise_id=7, active_version=9, **settings))
        # 遍历 enumerate(RAW_MARKERS, start=1)，逐项执行当前集合的处理逻辑。
        for index, marker in enumerate(RAW_MARKERS, start=1):
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(
                MaskingRule(
                    id=index,
                    enterprise_id=7,
                    name=f"mask-{index}",
                    rule_type="keyword",
                    pattern=marker,
                    replacement=f"[MASKED-{index}]",
                    priority=3 - index,
                    mask_mode="full",
                )
            )
        # 根据 case.name == 'invalid_mask' 选择对应业务分支。
        if case.name == "invalid_mask":
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(
                MaskingRule(
                    id=3,
                    enterprise_id=7,
                    name="broken",
                    rule_type="regex",
                    pattern="[",
                    replacement="x",
                    priority=0,
                )
            )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(
            ContentDetectionRule(
                id=1,
                enterprise_id=7,
                name="residual-regex",
                rule_type="keyword",
                scope="input",
                pattern="RESIDUAL_RISK" if case.name == "regex_block" or case.action == "warn" else "UNMATCHED",
                action="warn" if case.action == "warn" else "inherit",
                priority=10,
            )
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(
            CelRule(
                id=1,
                enterprise_id=7,
                name="residual-cel",
                scope="input",
                expression='content.contains("RESIDUAL_RISK")'
                if case.name in {"cel_block", "warn_then_cel_log"}
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else "false",
                action="log" if case.name == "warn_then_cel_log" else "inherit",
            )
        )
        # 根据 case.name == 'warn_then_regex_log' 选择对应业务分支。
        if case.name == "warn_then_regex_log":
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(
                ContentDetectionRule(
                    id=2,
                    enterprise_id=7,
                    name="later-log",
                    rule_type="keyword",
                    scope="input",
                    pattern="RESIDUAL_RISK",
                    action="log",
                    priority=0,
                )
            )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(
            ContentSafetyProviderConfig(
                id=7,
                enterprise_id=7,
                provider="synthetic-cloud",
                enabled=True,
                credential_id=3,
                public_config={"endpoint": "https://safety.example.test/7"},
            )
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(
            QuotaAccount(
                id=4005,
                enterprise_id=7,
                code="synthetic",
                name="synthetic",
                scope_type="access_key",
                subject_key="access_key:40",
                access_key_id=40,
                status="active",
            )
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()


# 业务意图：Use real proxy/admission/state machine while replacing unrelated identity and routing ports.
def runtime(
    monkeypatch: pytest.MonkeyPatch, factory: async_sessionmaker[AsyncSession], upstream: SyntheticUpstream
) -> tuple[dict[str, Any], ArrivalLifecycle]:
    """Use real proxy/admission/state machine while replacing unrelated identity and routing ports."""
    # 调用 common 获取 (_, scope, _, services)，供后续业务分支继续处理。
    _, scope, _, services = common()
    # 调用 ScopeSnapshot 获取 services['scope_resolver'].resolve.return_value，供后续业务分支继续处理。
    services["scope_resolver"].resolve.return_value = ScopeSnapshot(
        **{**vars(scope), "accounting_scope": AccountingScope.PROJECT, "access_key_id": 40}
    )
    # 调用 AsyncMock 获取 services['user_request_limiter'].renew，供后续业务分支继续处理。
    services["user_request_limiter"].renew = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(admission.SecurityService, "check_ip_whitelist", AsyncMock(return_value={"passed": True}))
    # 调用 SimpleNamespace 获取 alias，供后续业务分支继续处理。
    alias = SimpleNamespace(
        id=31,
        alias="gpt",
        normalized_alias="gpt",
        client_type=None,
        normalization_version="alias-v1",
        collection_id=30,
        collection_code="gpt",
        model_family="gpt",
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        admission,
        "SqlAlchemyRateCatalogSource",
        lambda _db, _enterprise_id: SimpleNamespace(
            find_aliases=AsyncMock(return_value=[alias]),
        ),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        admission,
        "SqlAlchemyRoutingResolver",
        lambda _db: SimpleNamespace(
            resolve=AsyncMock(
                return_value=SimpleNamespace(
                    policy_id=1,
                    policy_version=2,
                    candidate_snapshot={
                        "candidates": [{"provider_account_id": 50}],
                        "candidate_checksum": "a" * 64,
                    },
                ),
            )
        ),
    )
    # 调用 ProductionGatewayAdmission 获取 production，供后续业务分支继续处理。
    production = admission.ProductionGatewayAdmission(factory, services)
    # 调用 ArrivalLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = ArrivalLifecycle()
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)
    # 准备 result，作为当前流程的中间状态或输出数据。
    result = {
        **services,
        "session_factory": factory,
        "gateway_admission": production,
        "gateway_state_machine": machine,
        "gateway_stream": ProductionGatewayStreamAdapter(
            session_factory=factory,
            admission=production,
            machine=machine,
            user_request_limiter=services["user_request_limiter"],
        ),
    }
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value=result))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result, lifecycle


# 业务意图：Expose the real proxy and investigation routes with an isolated authorized admin identity.
def application(factory: async_sessionmaker[AsyncSession]) -> FastAPI:
    """Expose the real proxy and investigation routes with an isolated authorized admin identity."""
    # 调用 FastAPI 获取 app，供后续业务分支继续处理。
    app = FastAPI()
    # 遍历 (proxy_api.router, content_safety_api.router, request_audit_api.router)，逐项执行当前集合的处理逻辑。
    for router in (proxy_api.router, content_safety_api.router, request_audit_api.router):
        # 调用 include_router 完成当前阶段的外部交互或状态处理。
        app.include_router(router)
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    app.add_middleware(RequestAuditMiddleware)

    # 业务意图：Each API query observes committed rows in its own session.
    async def database() -> AsyncIterator[AsyncSession]:
        """Each API query observes committed rows in its own session."""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with factory() as db:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield db

    # 业务意图：Use a tenant owner without bypassing endpoint data filtering.
    async def owner() -> SimpleNamespace:
        """Use a tenant owner without bypassing endpoint data filtering."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(enterprise_id=7, is_admin=lambda: False)

    # 准备 app.dependency_overrides[content_safety_api.get_db]，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[content_safety_api.get_db] = database
    # 准备 app.dependency_overrides[content_safety_api.require_admin_o…，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[content_safety_api.require_admin_or_enterprise_owner] = owner
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return app


# 业务意图：Compare observed bytes, persisted evidence and public investigation for the same arrival.
@pytest.mark.parametrize("protocol,path", PROTOCOLS)
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("case", SCENARIOS, ids=lambda case: case.name)
async def test_request_chain_acceptance(
    chain_db: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
    protocol: str,
    path: str,
    stream: bool,
    # 匹配此模式时执行对应分支；守卫条件仍须成立
    case: Scenario,
) -> None:
    """Compare observed bytes, persisted evidence and public investigation for the same arrival."""
    # 调用 configure 完成当前阶段的外部交互或状态处理。
    await configure(chain_db, case)
    # 准备 cloud_requests，作为当前流程的中间状态或输出数据。
    cloud_requests: list[dict[str, Any]] = []

    # 业务意图：Capture precisely what the cloud service receives after all masking has finished.
    def cloud(request: httpx.Request) -> httpx.Response:
        """Capture precisely what the cloud service receives after all masking has finished."""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        cloud_requests.append(json.loads(request.content))
        # 根据 case.cloud == 'error' 选择对应业务分支。
        if case.cloud == "error":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise httpx.ReadTimeout(PRIVATE_REPLY, request=request)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": case.cloud, "reason": PRIVATE_REPLY})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, cloud)
    # 调用 local_adapter 获取 adapter，供后续业务分支继续处理。
    adapter = local_adapter(
        monkeypatch,
        {
            "response": json.dumps(
                {"decision": case.local, "sensitive": case.local == "block", "reason": PRIVATE_REPLY}
            ),
            "prompt_eval_count": 120,
            "eval_count": 15,
        },
        failure=LocalInferenceError("LOCAL_ENDPOINT_TIMEOUT", PRIVATE_REPLY, status_code=504)
        if case.local == "error"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None,
        metering=True,
    )
    # 调用 SyntheticUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = SyntheticUpstream()
    # 调用 runtime 获取 (ports, lifecycle)，供后续业务分支继续处理。
    ports, lifecycle = runtime(monkeypatch, chain_db, upstream)
    # 准备 text，作为当前流程的中间状态或输出数据。
    text = "ordinary content" if case.name == "clean" else " ".join((*RAW_MARKERS, "RESIDUAL_RISK"))
    # 准备 body，作为当前流程的中间状态或输出数据。
    body: dict[str, Any] = {"model": "gpt", "stream": stream}
    # 根据 protocol == 'anthropic_messages' 选择对应业务分支。
    if protocol == "anthropic_messages":
        # 准备 body['anthropic_version']，作为当前流程的中间状态或输出数据。
        body["anthropic_version"] = "2023-06-01"
    # 根据 protocol == 'openai_responses' 选择对应业务分支。
    if protocol == "openai_responses":
        # 准备 body['input']，作为当前流程的中间状态或输出数据。
        body["input"] = [{"role": "user", "content": [{"type": "input_text", "text": text}]}]
        # 准备 body['max_output_tokens']，作为当前流程的中间状态或输出数据。
        body["max_output_tokens"] = 32
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 body['messages']，作为当前流程的中间状态或输出数据。
        body["messages"] = [{"role": "user", "content": [{"type": "text", "text": text}]}]
        # 准备 body['max_tokens']，作为当前流程的中间状态或输出数据。
        body["max_tokens"] = 32
    # 调用 loads 获取 expected_body，供后续业务分支继续处理。
    expected_body = json.loads(
        json.dumps(body).replace(RAW_MARKERS[0], "[MASKED-1]").replace(RAW_MARKERS[1], "[MASKED-2]")
    )
    # 调用 application 获取 app，供后续业务分支继续处理。
    app = application(chain_db)
    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers = {"Authorization": "Bearer synthetic", "x-api-key": "synthetic", "anthropic-version": "2023-06-01"}
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 调用 post 获取 response，供后续业务分支继续处理。
        response = await client.post(path, json=body, headers=headers)
        # 准备 blocked，作为当前流程的中间状态或输出数据。
        blocked = case.action == "block"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == (413 if case.name == "oversize" else 400 if blocked else 200), response.text
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len(upstream.commands) == int(not blocked)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len(cloud_requests) == case.cloud_calls
        # 准备 local_request，作为当前流程的中间状态或输出数据。
        local_request = adapter.client.request
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(local_request, AsyncMock)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert local_request.await_count == case.local_calls
        # 遍历 cloud_requests，逐项执行当前集合的处理逻辑。
        for request in cloud_requests:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert json.loads(request["content"]) == expected_body
        # 根据 case.local_calls 选择对应业务分支。
        if case.local_calls:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert local_request.call_args is not None
            # 准备 sent，作为当前流程的中间状态或输出数据。
            sent = local_request.call_args.kwargs
            # 保证内部不变量成立，避免无效状态继续传播。
            assert sent["timeout_ms"] == 60000
            # 保证内部不变量成立，避免无效状态继续传播。
            assert sent["json_body"]["options"] == {"num_predict": 512, "temperature": 0.7}
            # 准备 prompt，作为当前流程的中间状态或输出数据。
            prompt = sent["json_body"]["prompt"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert all(marker not in prompt for marker in RAW_MARKERS)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert "ordinary content" in prompt if case.name == "clean" else "[MASKED-2]" in prompt
        # 根据 not blocked 选择对应业务分支。
        if not blocked:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert dict(upstream.commands[0].outbound_body) == expected_body
            # 保证内部不变量成立，避免无效状态继续传播。
            assert response.content == b"".join(upstream.chunks) if stream else response.json() == upstream.payload
            # 保证内部不变量成立，避免无效状态继续传播。
            assert upstream.closed is stream
            # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
            ports["user_request_limiter"].release.assert_awaited_once()
            # 保证内部不变量成立，避免无效状态继续传播。
            assert len(lifecycle.usage_amounts) == 1
            # 调用 next 获取 evidence，供后续业务分支继续处理。
            evidence = next(iter(lifecycle.evidence.values()))
            # 保证内部不变量成立，避免无效状态继续传播。
            assert evidence.normalization is not None
            # 保证内部不变量成立，避免无效状态继续传播。
            assert evidence.normalization.normalized_quantities.input_tokens == 21
            # 保证内部不变量成立，避免无效状态继续传播。
            assert evidence.normalization.normalized_quantities.output_tokens == 8
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert not lifecycle.requests and not lifecycle.usage_amounts
            # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
            ports["user_request_limiter"].acquire.assert_not_awaited()

        # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
        await request_audit.run_request_audit_pass()
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with chain_db() as db:
            # 调用 one 获取 entry，供后续业务分支继续处理。
            entry = (await db.scalars(select(RequestAuditEntry))).one()
            # 调用 list 获取 events，供后续业务分支继续处理。
            events = list((await db.scalars(select(ContentValidationEvent).order_by(ContentValidationEvent.id))).all())
            # 调用 list 获取 calls，供后续业务分支继续处理。
            calls = list((await db.scalars(select(ContentReviewCall))).all())
            # 保证内部不变量成立，避免无效状态继续传播。
            assert entry.id == response.headers["x-request-audit-id"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert (entry.status, entry.stage) == (("rejected", "content") if blocked else ("completed", "settlement"))
            # 保证内部不变量成立，避免无效状态继续传播。
            assert entry.enterprise_id == 7 and entry.streaming == stream
            # 准备 input_event，作为当前流程的中间状态或输出数据。
            input_event = next(item for item in events if item.stage == "input")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert input_event.request_id == entry.validation_request_id
            # 保证内部不变量成立，避免无效状态继续传播。
            assert input_event.protocol_type == protocol
            # 保证内部不变量成立，避免无效状态继续传播。
            assert (
                input_event.content_hash
                == hashlib.sha256(json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert len(events) == (1 if blocked else 2)
            # 遍历 events，逐项执行当前集合的处理逻辑。
            for item in events:
                # 保证内部不变量成立，避免无效状态继续传播。
                assert content_integrity.record_status(item)["status"] == "record_valid"
                # 保证内部不变量成立，避免无效状态继续传播。
                assert item.metadata_json is not None
                # 保证内部不变量成立，避免无效状态继续传播。
                if item.stage == "input":
                    # 核对 item.metadata_json 满足 request_chain_acceptance 的预期契约
                    assert item.metadata_json["coverage"]["policy_version"] == 9
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 核对 item.metadata_json 满足 request_chain_acceptance 的预期契约
                    assert item.metadata_json["coverage"]["policy_version"] is None
            # 保证内部不变量成立，避免无效状态继续传播。
            assert len(calls) == case.local_calls
            # 根据 calls 选择对应业务分支。
            if calls:
                # 准备 call，作为当前流程的中间状态或输出数据。
                call = calls[0]
                # 保证内部不变量成立，避免无效状态继续传播。
                assert (call.request_id, call.policy_version, call.purpose) == (input_event.request_id, 9, "runtime")
                # 保证内部不变量成立，避免无效状态继续传播。
                assert input_event.llm_response_json is not None
                # 保证内部不变量成立，避免无效状态继续传播。
                assert call.id == input_event.llm_response_json["attempts"][0]["review_call_id"]
                # 保证内部不变量成立，避免无效状态继续传播。
                assert call.status == ("error" if case.local == "error" else "success")
                # 保证内部不变量成立，避免无效状态继续传播。
                assert (call.input_tokens, call.output_tokens, call.usage_quality) == (
                    (None, None, "unknown") if case.local == "error" else (120, 15, "known")
                )
            # 根据 case.cloud_calls 选择对应业务分支。
            if case.cloud_calls:
                # 保证内部不变量成立，避免无效状态继续传播。
                assert input_event.provider_response_json is not None
                # 准备 attempt，作为当前流程的中间状态或输出数据。
                attempt = input_event.provider_response_json["attempts"][0]
                # 保证内部不变量成立，避免无效状态继续传播。
                assert attempt["status"] == ("error" if case.cloud == "error" else "success")
                # 保证内部不变量成立，避免无效状态继续传播。
                assert attempt["policy_version"] == 9
            # 准备 error，作为当前流程的中间状态或输出数据。
            error = (case.cloud == "error" and case.cloud_calls) or (case.local == "error" and case.local_calls)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert input_event.metadata_json is not None
            # 准备 coverage，作为当前流程的中间状态或输出数据。
            coverage = input_event.metadata_json["coverage"]
            # 根据 error 选择对应业务分支。
            if error:
                # 保证内部不变量成立，避免无效状态继续传播。
                assert coverage["status"] == "error"
                # 保证内部不变量成立，避免无效状态继续传播。
                assert coverage["failure_disposition"] == ("rejected" if blocked else "allowed")
            # 根据 not blocked 选择对应业务分支。
            if not blocked:
                # 准备 output_event，作为当前流程的中间状态或输出数据。
                output_event = next(item for item in events if item.stage == "output")
                # 保证内部不变量成立，避免无效状态继续传播。
                assert output_event.request_id == entry.request_id == input_event.request_id
                # 保证内部不变量成立，避免无效状态继续传播。
                assert output_event.metadata_json is not None
                # 保证内部不变量成立，避免无效状态继续传播。
                assert output_event.metadata_json["coverage"]["reason"] == "output_validation_deferred"
                # 保证内部不变量成立，避免无效状态继续传播。
                assert output_event.event_type == "content_validation_skipped" and output_event.content_hash is None

        # 调用 get 获取 detail_response，供后续业务分支继续处理。
        detail_response = await client.get(f"/api/v1/request-audit/{entry.id}")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert detail_response.status_code == 200
        # 准备 detail，作为当前流程的中间状态或输出数据。
        detail = detail_response.json()["data"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len(detail["content_events"]) == len(events)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len(detail["review_calls"]) == len(calls)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert all(marker not in detail_response.text for marker in (*RAW_MARKERS, PRIVATE_REPLY, SECRET))
        # 调用 get 获取 event_response，供后续业务分支继续处理。
        event_response = await client.get(
            "/api/v1/content-safety/events", params={"request_id": entry.validation_request_id}
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert event_response.status_code == 200
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len(event_response.json()["data"]["items"]) == len(events)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert all(marker not in event_response.text for marker in (*RAW_MARKERS, PRIVATE_REPLY, SECRET))
        # 调用 next 获取 public_input，供后续业务分支继续处理。
        public_input = next(item for item in detail["content_events"] if item["stage"] == "input")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert public_input["action"] == input_event.action
        # 根据 case.action == 'warn' 选择对应业务分支。
        if case.action == "warn":
            # 保证内部不变量成立，避免无效状态继续传播。
            assert any(rule["effective_action"] == "warn" for rule in public_input["matched_rules"])
            # 调用 get 获取 warnings，供后续业务分支继续处理。
            warnings = await client.get(
                "/api/v1/content-safety/events", params={"request_id": entry.validation_request_id, "action": "warn"}
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert warnings.status_code == 200 and warnings.json()["data"]["total"] == 1
        # 准备 app.dependency_overrides[content_safety_api.require_admin_o…，作为当前流程的中间状态或输出数据。
        app.dependency_overrides[content_safety_api.require_admin_or_enterprise_owner] = lambda: SimpleNamespace(
            enterprise_id=8, is_admin=lambda: False
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await client.get(f"/api/v1/request-audit/{entry.id}")).status_code == 404
        # 调用 get 获取 foreign_events，供后续业务分支继续处理。
        foreign_events = await client.get(
            "/api/v1/content-safety/events", params={"request_id": entry.validation_request_id}
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert foreign_events.status_code == 200 and foreign_events.json()["data"]["total"] == 0
        # 保证内部不变量成立，避免无效状态继续传播。
        assert input_event.decision == ("rejected" if blocked else "allowed")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert input_event.action == case.action
