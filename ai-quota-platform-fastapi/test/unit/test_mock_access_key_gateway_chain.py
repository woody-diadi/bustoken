"""End-to-end mock verification for a quota-backed claimed Access Key."""

# 模块说明：实现 test_mock_access_key_gateway_chain 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 replace 依赖，使 test_mock_access_key_gateway_chain 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime, timedelta 依赖，使 test_mock_access_key_gateway_chain 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_mock_access_key_gateway_chain 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_mock_access_key_gateway_chain 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_mock_access_key_gateway_chain 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_mock_access_key_gateway_chain 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    ModelCollectionIdentity,
    CollectionAliasIdentity,
    NormalizedQuantitySnapshot,
)

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayOrchestrator

# 复用真实实现 app.domains.accounting.gateway_admission，避免在本模块复制其规则
from app.domains.accounting.gateway_admission import GatewayAdmissionResult, SqlAlchemyRoutingResolver

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 替身网关也从持久化的尝试快照恢复金额，覆盖真实 Key 到预留的契约。
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    AdmissionCommand,
    AdmissionContext,
    DispatchEvidence,
    # 准入输入只携带模型和数量，不能夹带旧目录估值结果。
    GatewayAdmissionPricing,
    GatewayAttemptState,
    GatewayRequestState,
    GatewayStateMachine,
    PrepareAttemptCommand,
    RequestIdentity,
    RequestLifecycleStatus,
    request_payload_hash,
)

# 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import normalize_provider_usage

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    GovernancePrincipal,
    ReservationAuthorization,
    SettlementInstruction,
)

# 复用真实实现 app.domains.governance.fakes，避免在本模块复制其规则
from app.domains.governance.fakes import FakeGovernanceRepository

# 复用真实实现 app.domains.governance.key_lifecycle，避免在本模块复制其规则
from app.domains.governance.key_lifecycle import (
    AccessKeyLifecycleService,
    GovernanceKeyring,
)

# 复用真实实现 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    Department,
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaReservation,
    QuotaTransaction,
)

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import (
    AuthenticatedAccessKey,
    AccessKeyAuthenticator,
    AccessKeyKeyring,
    ScopeResolver,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 21, 1, 0, tzinfo=UTC)
# 准备 PEPPER，作为当前流程的中间状态或输出数据。
PEPPER = b"mock-gateway-pepper-material-32!!"
# 准备 CLIENT_TYPES，作为当前流程的中间状态或输出数据。
CLIENT_TYPES = ("openai_chat", "anthropic_messages", "openai_responses")


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, rows=(), scalar=None) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)
        # 准备 self.scalar_value，作为当前流程的中间状态或输出数据。
        self.scalar_value = scalar

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self) -> _Result:
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self) -> list[Any]:
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self) -> Any:
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalar_value


# 业务意图：封装测试场景使用的类型 _AuthenticationSession 状态、数据或协议替身。
class _AuthenticationSession:
    """封装测试场景使用的类型 _AuthenticationSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, key, user, enterprise) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.results，作为当前流程的中间状态或输出数据。
        # The single authentication read preserves all three nullable JOIN identities.
        self.results = [_Result(rows=((key, user, enterprise),))]
        # 准备 self.enterprise，作为当前流程的中间状态或输出数据。
        self.enterprise = enterprise

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement) -> _Result:
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.results.pop(0)

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, _model, _identity):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.enterprise


# 业务意图：封装测试场景使用的类型 _ScopeSession 状态、数据或协议替身。
class _ScopeSession:
    """封装测试场景使用的类型 _ScopeSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, department: Department) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.department，作为当前流程的中间状态或输出数据。
        self.department = department

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement) -> _Result:
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _Result(scalar=self.department)


# 业务意图：封装测试场景使用的类型 _RoutingSession 状态、数据或协议替身。
class _RoutingSession:
    """封装测试场景使用的类型 _RoutingSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, protocol: str) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 SimpleNamespace 获取 self.publication，供后续业务分支继续处理。
        self.publication = SimpleNamespace(version_number=1)
        # 调用 SimpleNamespace 获取 self.policy，供后续业务分支继续处理。
        self.policy = SimpleNamespace(
            id=700,
            revision=1,
            publication_version=1,
            code="mock-route",
            name="Mock route",
            scope_key="enterprise:1",
            enabled=True,
            priority=10,
            condition_config={"protocols": list(CLIENT_TYPES)},
            condition_type="default",
            source_model=None,
            target_pool_id=800,
            target_provider_id=900,
            traffic_percent=100,
        )
        # 调用 SimpleNamespace 获取 self.pool，供后续业务分支继续处理。
        self.pool = SimpleNamespace(
            id=800,
            scope_key="enterprise:1",
            status="active",
            provider_id=900,
        )
        # 调用 SimpleNamespace 获取 self.provider_model，供后续业务分支继续处理。
        self.provider_model = SimpleNamespace(
            id=901,
            provider_id=900,
            model_name="mock-provider-model",
            collection_id=101,
        )
        # 调用 SimpleNamespace 获取 membership，供后续业务分支继续处理。
        membership = SimpleNamespace(priority_override=None)
        # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
        account = SimpleNamespace(
            id=902,
            scope_key="enterprise:1",
            priority=1,
            max_concurrency=4,
            availability_mode="quota_windows",
            unknown_usage_sla_seconds=60,
        )
        # 调用 SimpleNamespace 获取 provider，供后续业务分支继续处理。
        provider = SimpleNamespace(
            id=900,
            scope_key="enterprise:1",
            provider_type="mock",
            adapter_config={"supported_protocols": list(CLIENT_TYPES)},
        )
        # 调用 SimpleNamespace 获取 account_model，供后续业务分支继续处理。
        account_model = SimpleNamespace(
            provider_model_id=901,
            remote_model_id="mock-provider-model",
            is_manually_disabled=False,
            discovery_status="available",
        )
        # 准备 self.results，作为当前流程的中间状态或输出数据。
        self.results = [
            _Result(rows=(self.policy,)),
            _Result(rows=(self.provider_model,)),
            _Result(rows=((membership, account, provider, account_model),)),
        ]
        # 准备 self.protocol，作为当前流程的中间状态或输出数据。
        self.protocol = protocol

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.publication

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement) -> _Result:
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.results.pop(0)

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, _model, identity: int):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        if identity == 101:
            # 将 SimpleNamespace 交还调用方，作为 get 的处理结果
            return SimpleNamespace(enterprise_id=1,status="active",version=1)
        # 将 self.pool、identity、self.pool.id 交还调用方，作为 get 的处理结果
        return self.pool if identity == self.pool.id else None


# 业务意图：Connect the durable gateway fake to the real in-memory quota ledger.
class _QuotaBackedLifecycle(FakeGatewayLifecycle):
    """Connect the durable gateway fake to the real in-memory quota ledger."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, repository: FakeGovernanceRepository) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__()
        # 调用 QuotaLedgerService 获取 self.ledger，供后续业务分支继续处理。
        self.ledger = QuotaLedgerService(repository)
        # 准备 self.repository，作为当前流程的中间状态或输出数据。
        self.repository = repository
        # 准备 self.usage_records，作为当前流程的中间状态或输出数据。
        self.usage_records: list[dict[str, Any]] = []

    # 业务意图：为测试场景构造 方法 admit 所需的输入、状态或替身。
    async def admit(
        self,
        command: AdmissionCommand,
    ) -> tuple[GatewayRequestState, bool]:
        """为测试场景构造 方法 admit 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await super().admit(command)

    # 业务意图：为测试场景构造 方法 prepare_attempt 所需的输入、状态或替身。
    async def prepare_attempt(
        self,
        command: PrepareAttemptCommand,
    ) -> tuple[GatewayAttemptState, bool]:
        """为测试场景构造 方法 prepare_attempt 所需的输入、状态或替身。"""
        # 调用 prepare_attempt 获取 (attempt, replayed)，供后续业务分支继续处理。
        attempt, replayed = await super().prepare_attempt(command)
        # 根据 replayed 选择对应业务分支。
        if replayed:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return attempt, True
        # 保证内部不变量成立，避免无效状态继续传播。
        assert command.request.admission_context is not None
        # 准备 candidate，作为当前流程的中间状态或输出数据。
        candidate = command.request.admission_context.routing_candidate_snapshot["candidates"][0]
        # 准备 valuation，作为当前流程的中间状态或输出数据。
        valuation = command.request.pricing_input
        # 预留使用尝试已经冻结的报价，不能从请求上下文重读当前价格。
        pricing = FrozenAttemptPricing.from_snapshot(attempt.pricing_snapshot)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert valuation is not None
        # 调用 create_reservation 获取 reservation，供后续业务分支继续处理。
        reservation = await self.ledger.create_reservation(
            ReservationAuthorization(
                enterprise_id=command.request.identity.enterprise_id,
                request_id=command.request.request_id,
                attempt_no=command.attempt_no,
                quota_account_id=command.request.admission_context.quota_account_id,
                access_key_id=command.request.identity.access_key_id,
                # 预留额度和规则身份共同来自同一快照，便于检查幂等结算一致性。
                estimated_quota_eq=pricing.quota_eq_amount,
                pricing_rule_id=pricing.rule.id,
                pricing_rule_checksum="c" * 64,
                provider_id=candidate["provider_id"],
                provider_account_id=candidate["provider_account_id"],
                provider_model_id=candidate["provider_model_id"],
                requested_collection_id=valuation.collection_alias.collection.id,
                service_tier=valuation.normalized_service_tier,
                estimate_snapshot={
                    "requested_model_raw": valuation.requested_model_raw,
                    "estimated_quantities": valuation.estimated_quantities.to_json(),
                    # 证据中的预估金额与真正预留额度一致，避免展示和账务来源分叉。
                    "estimated_quota_eq": format(pricing.quota_eq_amount, "f"),
                },
                max_billable_attempts=1,
                expires_at=command.request.received_at + timedelta(minutes=10),
            )
        )
        # 调用 replace 获取 attempt，供后续业务分支继续处理。
        attempt = replace(
            attempt,
            provider_id=candidate["provider_id"],
            provider_scope_key=candidate["provider_scope_key"],
            provider_account_id=candidate["provider_account_id"],
            account_scope_key=candidate["account_scope_key"],
            provider_model_id=candidate["provider_model_id"],
            served_collection_id=candidate["served_collection_id"],
            quota_reservation_id=reservation.id,
        )
        # 准备 self.attempts[attempt.request_id, attempt.attempt_no]，作为当前流程的中间状态或输出数据。
        self.attempts[(attempt.request_id, attempt.attempt_no)] = attempt
        # 调用 replace 获取 self.requests[attempt.request_id]，供后续业务分支继续处理。
        self.requests[attempt.request_id] = replace(
            self.requests[attempt.request_id],
            quota_reservation_id=reservation.id,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return attempt, False

    # 业务意图：为测试场景构造 方法 account_usage 所需的输入、状态或替身。
    async def account_usage(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        evidence: DispatchEvidence,
        *,
        final_attempt: bool,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState, Decimal]:
        """为测试场景构造 方法 account_usage 所需的输入、状态或替身。"""
        # 调用 account_usage 获取 (request, attempt, amount)，供后续业务分支继续处理。
        request, attempt, amount = await super().account_usage(
            request,
            attempt,
            evidence,
            final_attempt=final_attempt,
            at=at,
        )
        # 准备 usage_record_id，作为当前流程的中间状态或输出数据。
        usage_record_id = 10_000 + attempt.attempt_no
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.usage_records.append(
            {
                "id": usage_record_id,
                "request_id": request.request_id,
                "provider_attempt": (attempt.request_id, attempt.attempt_no),
                "quota_eq_amount": amount,
            }
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert attempt.quota_reservation_id is not None
        # 调用 settle 完成当前阶段的外部交互或状态处理。
        await self.ledger.settle(
            request.identity.enterprise_id,
            SettlementInstruction(
                reservation_id=attempt.quota_reservation_id,
                usage_record_id=usage_record_id,
                quota_eq_amount=amount,
                final_attempt=True,
                occurred_at=at,
            ),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return request, attempt, amount


# 业务意图：为测试场景构造 方法 _projection 所需的输入、状态或替身。
def _projection(account_id: int, available: str) -> QuotaBalanceProjection:
    """为测试场景构造 方法 _projection 所需的输入、状态或替身。"""
    # 调用 Decimal 获取 value，供后续业务分支继续处理。
    value = Decimal(available)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaBalanceProjection(
        id=account_id,
        enterprise_id=1,
        quota_account_id=account_id,
        credited_quota_eq=value,
        debited_quota_eq=Decimal("0"),
        reserved_quota_eq=Decimal("0"),
        available_quota_eq=value,
        overdrawn=False,
        version=1,
    )


# 业务意图：为测试场景构造 方法 _valuation 所需的输入、状态或替身。
def _valuation() -> GatewayAdmissionPricing:
    """Mock access-key requests use the production admission input shape."""
    # Monetary snapshots are frozen by the lifecycle, after route identities are known.
    model = ModelCollectionIdentity(101, "mock-model", "mock-model")
    # 为 _valuation 准备 alias 场景数据
    alias = CollectionAliasIdentity(201, "mock-model", "mock-model", None, "alias-v1", model)
    # 将 GatewayAdmissionPricing、alias、NOW、NormalizedQuantityS… 交还调用方，作为 _valuation 的处理结果
    return GatewayAdmissionPricing("mock-model", alias, "default", NormalizedQuantitySnapshot(100, 100), NOW)


# 业务意图：为测试场景构造 方法 _upstream_payload 所需的输入、状态或替身。
def _upstream_payload(protocol: str) -> dict[str, Any]:
    """为测试场景构造 方法 _upstream_payload 所需的输入、状态或替身。"""
    # 根据 protocol == 'anthropic_messages' 选择对应业务分支。
    if protocol == "anthropic_messages":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": "msg_mock",
            "model": "mock-provider-model",
            "content": [{"type": "text", "text": "ok"}],
            "usage": {"input_tokens": 20, "output_tokens": 10},
        }
    # 根据 protocol == 'openai_responses' 选择对应业务分支。
    if protocol == "openai_responses":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": "resp_mock",
            "model": "mock-provider-model",
            "output": [],
            "usage": {"input_tokens": 20, "output_tokens": 10, "total_tokens": 30},
        }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "id": "chatcmpl_mock",
        "model": "mock-provider-model",
        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
        "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
    }


# 业务意图：为测试场景构造 方法 _claimed_key 所需的输入、状态或替身。
async def _claimed_key():
    """为测试场景构造 方法 _claimed_key 所需的输入、状态或替身。"""
    # 调用 Enterprise 获取 enterprise，供后续业务分支继续处理。
    enterprise = Enterprise(id=1, code="mock", name="Mock", is_active=True)
    # 调用 Department 获取 department，供后续业务分支继续处理。
    department = Department(
        id=10,
        enterprise_id=1,
        code="engineering",
        name="Engineering",
        status="active",
        version=1,
    )
    # 调用 User 获取 owner，供后续业务分支继续处理。
    owner = User(
        id=100,
        username="department-admin",
        password_hash="unused",
        role="department_admin",
        enterprise_id=1,
        department_id=10,
        is_active=True,
        deleted_at=None,
    )
    # 调用 QuotaAccount 获取 root，供后续业务分支继续处理。
    root = QuotaAccount(
        id=1,
        enterprise_id=1,
        code="enterprise-1",
        name="Mock root",
        scope_type="enterprise",
        subject_key="enterprise:1",
        parent_quota_account_id=None,
        status="active",
        version=1,
    )
    # 调用 QuotaAccount 获取 department_account，供后续业务分支继续处理。
    department_account = QuotaAccount(
        id=2,
        enterprise_id=1,
        code="department-10",
        name="Engineering quota",
        scope_type="department",
        subject_key="department:10",
        parent_quota_account_id=1,
        department_id=10,
        status="active",
        version=1,
    )
    # 调用 FakeGovernanceRepository 获取 repository，供后续业务分支继续处理。
    repository = FakeGovernanceRepository()
    # 调用 seed 完成当前阶段的外部交互或状态处理。
    repository.seed(
        enterprise,
        department,
        owner,
        root,
        department_account,
        _projection(1, "0"),
        _projection(2, "10"),
    )
    # 调用 AccessKeyLifecycleService 获取 service，供后续业务分支继续处理。
    service = AccessKeyLifecycleService(
        repository,
        keyring=GovernanceKeyring({"mock": PEPPER}, active_key_id="mock"),
    )
    # 调用 GovernancePrincipal 获取 principal，供后续业务分支继续处理。
    principal = GovernancePrincipal(1, 100, "department_admin", department_id=10)
    # 调用 issue 获取 issuance，供后续业务分支继续处理。
    issuance = await service.issue(
        principal=principal,
        owner_user_id=100,
        name="mock-full-chain",
        scope_type="department",
        department_id=10,
        project_id=None,
        project_department_allocation_id=None,
        source_quota_account_id=2,
        allocated_quota_eq="5",
        allowed_client_types=list(CLIENT_TYPES),
        request_policy={"max_output_tokens": 4096},
        claim_expires_at=datetime.now(UTC) + timedelta(hours=1),
        expires_at=datetime.now(UTC) + timedelta(days=1),
        idempotency_key="mock-chain-issuance",
    )
    # 调用 claim 获取 (issuance, key, raw_key)，供后续业务分支继续处理。
    issuance, key, raw_key = await service.claim(
        principal=principal,
        issuance_id=issuance.id,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return repository, enterprise, department, owner, issuance, key, raw_key


# 业务意图：验证 方法 test_claimed_bt2_key_reaches_mock_provider_and_settles_quota 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("protocol", CLIENT_TYPES)
async def test_claimed_bt2_key_reaches_mock_provider_and_settles_quota(
    protocol: str, monkeypatch,
) -> None:
    """验证 方法 test_claimed_bt2_key_reaches_mock_provider_and_settles_quota 覆盖的业务场景、约束条件和异常边界。"""

    # 调用 _claimed_key 获取 (repository, enterprise, department, owner, issuance, key,…，供后续业务分支继续处理。
    from unittest.mock import AsyncMock

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import collection_candidates
    # 为 claimed_bt2_key_reaches_mock_provider_and_settles_quota 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(collection_candidates,"resolve_collection_candidates",AsyncMock(return_value=[{
        "provider_id":900,"provider_scope_key":"enterprise:1","provider_account_id":902,
        "account_scope_key":"enterprise:1","provider_model_id":901,"served_collection_id":101,
        "provider_model_name":"mock-provider-model","target_pool_id":800,"target_id":"primary",
        "account_model_binding_id":903,"collection_source_id":904,"endpoint_identity":"controlled",
        "max_concurrency":4,"unknown_usage_sla_seconds":60}]))
    # 为 claimed_bt2_key_reaches_mock_provider_and_settles_quota 准备 (repository, enterprise, department, owner, issuance…
    repository, enterprise, department, owner, issuance, key, raw_key = await _claimed_key()
    # 调用 projection 获取 key_projection，供后续业务分支继续处理。
    key_projection = await repository.projection(1, issuance.key_quota_account_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key_projection is not None
    # 准备 balance_before，作为当前流程的中间状态或输出数据。
    balance_before = key_projection.available_quota_eq
    # 调用 _valuation 获取 valuation，供后续业务分支继续处理。
    valuation = _valuation()
    # 调用 _QuotaBackedLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _QuotaBackedLifecycle(repository)
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 _upstream_payload 获取 payload，供后续业务分支继续处理。
    payload = _upstream_payload(protocol)
    # 调用 DispatchEvidence 获取 upstream.dispatch_result，供后续业务分支继续处理。
    upstream.dispatch_result = DispatchEvidence(
        payload=payload,
        normalization=normalize_provider_usage(payload, protocol),
        first_byte_received=True,
        status_code=200,
        upstream_request_id=f"mock-upstream-{protocol}",
    )
    # 调用 GatewayStateMachine 获取 machine，供后续业务分支继续处理。
    machine = GatewayStateMachine(lifecycle, upstream)

    # 业务意图：为测试场景构造 方法 admission_adapter 所需的输入、状态或替身。
    async def admission_adapter(**values: Any) -> GatewayAdmissionResult:
        """为测试场景构造 方法 admission_adapter 所需的输入、状态或替身。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert values["raw_key"] == raw_key
        # 保证内部不变量成立，避免无效状态继续传播。
        assert values["protocol"] == protocol
        # 调用 authenticate 获取 authenticated，供后续业务分支继续处理。
        authenticated = await AccessKeyAuthenticator(
            AccessKeyKeyring({"mock": PEPPER}, active_key_id="mock")
        ).authenticate(
            _AuthenticationSession(key, owner, enterprise),
            values["raw_key"],
        )
        # 调用 resolve 获取 scope，供后续业务分支继续处理。
        scope = await ScopeResolver().resolve(
            _ScopeSession(department),
            authenticated,
            client_type=protocol,
            now=NOW,
        )
        # 调用 resolve 获取 routing，供后续业务分支继续处理。
        routing = await SqlAlchemyRoutingResolver(_RoutingSession(protocol)).resolve(
            enterprise_id=1,
            access_key_id=key.id,
            source_collection_id=101,
            requested_model="mock-model",
            protocol=protocol,
            at=NOW,
        )
        # 调用 AdmissionContext 获取 context，供后续业务分支继续处理。
        context = AdmissionContext(
            user_id=owner.id,
            user_primary_department_id=department.id,
            accounting_scope=scope.accounting_scope,
            department_id=department.id,
            project_id=None,
            project_department_allocation_id=None,
            scope_snapshot=scope,
            quota_account_id=issuance.key_quota_account_id,
            routing_policy_id=routing.policy_id,
            routing_policy_version=routing.policy_version,
            routing_candidate_snapshot=routing.candidate_snapshot,
            max_billable_attempts=1,
        )
        # 准备 body，作为当前流程的中间状态或输出数据。
        body = values["body"]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        command = AdmissionCommand(
            identity=RequestIdentity(
                enterprise_id=1,
                access_key_id=key.id,
                client_type=protocol,
                client_idempotency_key=values["idempotency_key"],
                payload_hash=request_payload_hash(body),
            ),
            requested_model_raw="mock-model",
            protocol=protocol,
            stream=False,
            pricing_input=valuation,
            received_at=NOW,
            request_snapshot={"mock_upstream": True},
            context=context,
        )
        return GatewayAdmissionResult(command, body, authenticated, None)

    # 调用 GatewayOrchestrator 获取 gateway，供后续业务分支继续处理。
    gateway = GatewayOrchestrator(
        {
            "gateway_admission": admission_adapter,
            "gateway_state_machine": machine,
        }
    )
    # 调用 handle_non_stream 获取 result，供后续业务分支继续处理。
    result = await gateway.handle_non_stream(
        raw_key=raw_key,
        body={"model": "mock-model", "messages": [{"role": "user", "content": "hello"}]},
        protocol=protocol,
        idempotency_key=f"mock-{protocol}",
        client_ip="127.0.0.1",
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.data == payload
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key.status == "active" and issuance.status == "claimed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(lifecycle.requests) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(lifecycle.attempts) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(lifecycle.usage_records) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(upstream.dispatch_calls) == 1
    # 调用 next 获取 request，供后续业务分支继续处理。
    request = next(iter(lifecycle.requests.values()))
    # 调用 next 获取 attempt，供后续业务分支继续处理。
    attempt = next(iter(lifecycle.attempts.values()))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request.status is RequestLifecycleStatus.ACCOUNTED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request.identity.client_type == protocol
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.provider_id == 900
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.provider_account_id == 902
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt.provider_model_id == 901
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lifecycle.supply_settlements[(request.request_id, 1)] == request.accumulated_quota_eq
    # 准备 reservations，作为当前流程的中间状态或输出数据。
    reservations = repository.rows[QuotaReservation]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(reservations) == 1 and reservations[0].status == "settled"
    # 准备 usage_transactions，作为当前流程的中间状态或输出数据。
    usage_transactions = [
        transaction
        for transaction in repository.rows[QuotaTransaction]
        if transaction.transaction_type == "usage_settlement"
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(usage_transactions) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key_projection.reserved_quota_eq == Decimal("0")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key_projection.available_quota_eq == balance_before - request.accumulated_quota_eq


# 业务意图：验证 方法 test_mock_chain_replays_idempotent_response_without_second_dispatch 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_mock_chain_replays_idempotent_response_without_second_dispatch() -> None:
    """验证 方法 test_mock_chain_replays_idempotent_response_without_second_dispatch 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _claimed_key 获取 (repository, _enterprise, _department, _owner, issuance, ke…，供后续业务分支继续处理。
    repository, _enterprise, _department, owner, issuance, key, raw_key = await _claimed_key()
    # 调用 _valuation 获取 valuation，供后续业务分支继续处理。
    valuation = _valuation()
    # 调用 _QuotaBackedLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = _QuotaBackedLifecycle(repository)
    # 调用 FakeUpstream 获取 upstream，供后续业务分支继续处理。
    upstream = FakeUpstream()
    # 调用 _upstream_payload 获取 payload，供后续业务分支继续处理。
    payload = _upstream_payload("openai_chat")
    # 调用 DispatchEvidence 获取 upstream.dispatch_result，供后续业务分支继续处理。
    upstream.dispatch_result = DispatchEvidence(
        payload=payload,
        normalization=normalize_provider_usage(payload, "openai_chat"),
        first_byte_received=True,
        status_code=200,
    )
    # 准备 candidate，作为当前流程的中间状态或输出数据。
    candidate = {
        "provider_id": 900,
        "provider_scope_key": "enterprise:1",
        "provider_account_id": 902,
        "account_scope_key": "enterprise:1",
        "provider_model_id": 901,
        "served_collection_id": 101,
    }

    # 装配 hashlib 依赖，使 test_mock_chain_replays_idempotent_response_without_second_dispatch 使用标准接口完成其职责
    import hashlib

    # 装配 json 依赖，使 test_mock_chain_replays_idempotent_response_without_second_dispatch 使用标准接口完成其职责
    import json

    # 调用 hexdigest 获取 checksum，供后续业务分支继续处理。
    checksum = hashlib.sha256(json.dumps([candidate], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    # 调用 resolve 获取 scope，供后续业务分支继续处理。
    scope = await ScopeResolver().resolve(
        _ScopeSession(
            Department(
                id=10,
                enterprise_id=1,
                code="engineering",
                name="Engineering",
                status="active",
            )
        ),
        SimpleNamespace(
            key=key,
            user=User(
                id=100,
                username="department-admin",
                password_hash="unused",
                role="department_admin",
                enterprise_id=1,
                department_id=10,
                is_active=True,
            ),
        ),
        client_type="openai_chat",
        now=NOW,
    )
    # 调用 AdmissionContext 获取 context，供后续业务分支继续处理。
    context = AdmissionContext(
        user_id=100,
        user_primary_department_id=10,
        accounting_scope=scope.accounting_scope,
        department_id=10,
        project_id=None,
        project_department_allocation_id=None,
        scope_snapshot=scope,
        quota_account_id=issuance.key_quota_account_id,
        routing_policy_id=700,
        routing_policy_version=1,
        routing_candidate_snapshot={
            "candidate_checksum": checksum,
            "candidates": [candidate],
        },
    )
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = {"model": "mock-model"}
    # 调用 AdmissionCommand 获取 command，供后续业务分支继续处理。
    command = AdmissionCommand(
        RequestIdentity(1, key.id, "openai_chat", "same-request", request_payload_hash(body)),
        "mock-model",
        "openai_chat",
        False,
        valuation,
        NOW,
        {},
        context,
    )

    # 业务意图：为测试场景构造 方法 admission_adapter 所需的输入、状态或替身。
    async def admission_adapter(**_values: Any) -> GatewayAdmissionResult:
        return GatewayAdmissionResult(command, body, AuthenticatedAccessKey(key, owner), None)

    # 调用 GatewayOrchestrator 获取 gateway，供后续业务分支继续处理。
    gateway = GatewayOrchestrator(
        {
            "gateway_admission": admission_adapter,
            "gateway_state_machine": GatewayStateMachine(lifecycle, upstream),
        }
    )
    # 调用 handle_non_stream 获取 first，供后续业务分支继续处理。
    first = await gateway.handle_non_stream(
        raw_key=raw_key,
        body=body,
        protocol="openai_chat",
        idempotency_key="same-request",
        client_ip="127.0.0.1",
    )
    # 调用 handle_non_stream 获取 replay，供后续业务分支继续处理。
    replay = await gateway.handle_non_stream(
        raw_key=raw_key,
        body=body,
        protocol="openai_chat",
        idempotency_key="same-request",
        client_ip="127.0.0.1",
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay.data == first.data
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(upstream.dispatch_calls) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(repository.rows[QuotaReservation]) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(lifecycle.usage_records) == 1
