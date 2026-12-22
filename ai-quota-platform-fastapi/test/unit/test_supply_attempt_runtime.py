"""覆盖测试模块 test supply attempt runtime 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_supply_attempt_runtime 的职责、边界和可观察行为。
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_supply_attempt_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_supply_attempt_runtime 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import (
    InMemoryProviderCapRepository,
    PolicyScope,
    PolicyStatus,
    ProviderCapLine,
    ProviderCapPolicy,
    ProviderCapReservationService,
    ReserveProviderCapCommand,
    publish_policy,
)

# 复用真实实现 app.domains.supply.scheduler_runtime，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime import (
    AcquireSupplyAttemptCommand,
    CandidateFacts,
    InMemorySupplySchedulerRepository,
    SchedulingRequest,
    SupplyOrchestrator,
    SupplyScheduler,
    UpstreamWindow,
    UpstreamWindowStatus,
    WindowPolicy,
    WindowReservationService,
    WindowType,
)

# 复用真实实现 app.domains.supply.scheduler_runtime.fakes，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.fakes import (
    FakeAtomicAccountSlotBackend,
    InMemoryAccountLeaseRepository,
)

# 复用真实实现 app.domains.supply.scheduler_runtime.leases，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.leases import AccountLeaseManager


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 1, tzinfo=UTC)


# 业务意图：封装测试场景使用的类型 FakeAccounting 状态、数据或协议替身。
class FakeAccounting:
    """封装测试场景使用的类型 FakeAccounting 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, cap_repository):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.cap_repository，作为当前流程的中间状态或输出数据。
        self.cap_repository = cap_repository
        # 准备 self.commands，作为当前流程的中间状态或输出数据。
        self.commands = []

    # 业务意图：为测试场景构造 方法 start_attempt 所需的输入、状态或替身。
    async def start_attempt(self, command):
        """为测试场景构造 方法 start_attempt 所需的输入、状态或替身。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert self.cap_repository.reservations, "cap must reserve before provider attempt"
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.commands.append(command)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"attempt_no": command.attempt_no}, False


# 业务意图：为测试场景构造 方法 _published_policy 所需的输入、状态或替身。
def _published_policy():
    """为测试场景构造 方法 _published_policy 所需的输入、状态或替身。"""
    # 调用 ProviderCapPolicy 获取 draft，供后续业务分支继续处理。
    draft = ProviderCapPolicy(
        id=1,
        enterprise_id=7,
        scope_type=PolicyScope.ACCESS_KEY,
        scope_id=11,
        version_no=1,
        status=PolicyStatus.DRAFT,
        effective_from_cycle_key="2026-09-01T00:00:00+00:00",
        effective_to_cycle_key=None,
        lines=(ProviderCapLine(3, Decimal("1")),),
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return publish_policy(draft, next_cycle_key="2026-09-01T00:00:00+00:00", approved_by_user_id=9, published_at=NOW)


# 业务意图：为测试场景构造 方法 _window_policy 所需的输入、状态或替身。
def _window_policy():
    """为测试场景构造 方法 _window_policy 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return WindowPolicy(
        id=1,
        enterprise_id=7,
        scope_key="enterprise:7",
        account_id=5,
        window_type=WindowType.MONTHLY,
        enabled=True,
        reserve_mode="observed_only",
        safety_ratio=Decimal("1"),
        native_balance_floor=None,
        native_balance_unit=None,
        fallback_only=False,
        configured_at=NOW,
        version=1,
    )


# 业务意图：为测试场景构造 方法 _provider_cap_command 所需的输入、状态或替身。
def _provider_cap_command() -> ReserveProviderCapCommand:
    """为测试场景构造 方法 _provider_cap_command 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ReserveProviderCapCommand(
        enterprise_id=7,
        access_key_id=11,
        quota_cycle_id=22,
        cycle_key="2026-09-01T00:00:00+00:00",
        provider_id=3,
        request_id="request-1",
        attempt_no=1,
        policy=_published_policy(),
        cycle_issued_quota_eq=Decimal("100"),
        cycle_exemption_quota_eq=Decimal("0"),
        authorized_quota_eq=Decimal("10"),
        expires_at=NOW + timedelta(minutes=5),
    )


# 业务意图：为测试场景构造 方法 _enterprise_scheduling_request 所需的输入、状态或替身。
def _enterprise_scheduling_request(enterprise_id: int) -> SchedulingRequest:
    """为测试场景构造 方法 _enterprise_scheduling_request 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SchedulingRequest(
        enterprise_id=enterprise_id,
        scope_key=f"enterprise:{enterprise_id}",
        pool_id=2,
        requested_model="gpt-4.1",
        estimated_quota_eq=Decimal("10"),
        now=NOW,
        required_windows=(WindowType.MONTHLY,),
    )


# 业务意图：验证 方法 test_attempt_rejects_mismatched_enterprise_scope_scheduling_enterprise 覆盖的业务场景、约束条件和异常边界。
def test_attempt_rejects_mismatched_enterprise_scope_scheduling_enterprise() -> None:
    """验证 方法 test_attempt_rejects_mismatched_enterprise_scope_scheduling_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="scheduling request enterprise"):
        # 调用 AcquireSupplyAttemptCommand 完成当前阶段的外部交互或状态处理。
        AcquireSupplyAttemptCommand(
            enterprise_id=7,
            request_id="request-1",
            attempt_no=1,
            scheduling_request=_enterprise_scheduling_request(8),
            served_model="gpt-4.1",
            expected_policy_versions={},
            provider_cap_command=_provider_cap_command(),
        )


# 业务意图：验证 方法 test_attempt_accepts_matching_enterprise_scope_scheduling_enterprise 覆盖的业务场景、约束条件和异常边界。
def test_attempt_accepts_matching_enterprise_scope_scheduling_enterprise() -> None:
    """验证 方法 test_attempt_accepts_matching_enterprise_scope_scheduling_enterprise 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 AcquireSupplyAttemptCommand 获取 command，供后续业务分支继续处理。
    command = AcquireSupplyAttemptCommand(
        enterprise_id=7,
        request_id="request-1",
        attempt_no=1,
        scheduling_request=_enterprise_scheduling_request(7),
        served_model="gpt-4.1",
        expected_policy_versions={},
        provider_cap_command=_provider_cap_command(),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert command.enterprise_id == command.scheduling_request.enterprise_id == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert command.scheduling_request.scope_key == "enterprise:7"


# 业务意图：验证 方法 test_attempt_reserves_provider_cap_before_accounting_and_retains_unknown_liability 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_attempt_reserves_provider_cap_before_accounting_and_retains_unknown_liability() -> None:
    """验证 方法 test_attempt_reserves_provider_cap_before_accounting_and_retains_unknown_liability 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 CandidateFacts 获取 candidate，供后续业务分支继续处理。
    candidate = CandidateFacts(
        scope_key="enterprise:7",
        pool_id=2,
        provider_id=3,
        account_id=5,
        availability_mode="quota_windows",
        windows=(
            UpstreamWindow(
                window_type=WindowType.MONTHLY,
                status=UpstreamWindowStatus.AVAILABLE,
                observed_at=NOW,
                stale_at=NOW + timedelta(minutes=10),
                quality="exact",
            ),
        ),
        max_concurrency=2,
    )
    # 调用 InMemorySupplySchedulerRepository 获取 supply_repository，供后续业务分支继续处理。
    supply_repository = InMemorySupplySchedulerRepository(
        candidates=(candidate,),
        policies=(_window_policy(),),
    )
    # 调用 InMemoryProviderCapRepository 获取 cap_repository，供后续业务分支继续处理。
    cap_repository = InMemoryProviderCapRepository()
    # 调用 ProviderCapReservationService 获取 cap_service，供后续业务分支继续处理。
    cap_service = ProviderCapReservationService(cap_repository)
    # 调用 FakeAccounting 获取 accounting，供后续业务分支继续处理。
    accounting = FakeAccounting(cap_repository)
    # 调用 SupplyOrchestrator 获取 orchestrator，供后续业务分支继续处理。
    orchestrator = SupplyOrchestrator(
        SupplyScheduler(supply_repository),
        AccountLeaseManager(
            InMemoryAccountLeaseRepository(),
            slot_backend=FakeAtomicAccountSlotBackend(),
        ),
        WindowReservationService(supply_repository),
        accounting,
        provider_caps=cap_service,
    )
    # 调用 _provider_cap_command 获取 cap_command，供后续业务分支继续处理。
    cap_command = _provider_cap_command()
    # 调用 acquire_attempt 获取 attempt，供后续业务分支继续处理。
    attempt = await orchestrator.acquire_attempt(
        AcquireSupplyAttemptCommand(
            enterprise_id=7,
            request_id="request-1",
            attempt_no=1,
            scheduling_request=SchedulingRequest(
                enterprise_id=7,
                scope_key="enterprise:7",
                pool_id=2,
                requested_model="gpt-4.1",
                estimated_quota_eq=Decimal("10"),
                now=NOW,
                required_windows=(WindowType.MONTHLY,),
            ),
            served_model="gpt-4.1",
            expected_policy_versions={WindowType.MONTHLY: 1},
            provider_cap_command=cap_command,
            provider_model_id=31,
            served_collection_id=41,
            valuation_model_id=41,
            outbound_payload_hash="a" * 64,
            upstream_idempotency_key="gw-request-1-attempt-1",
            cost_version_id_at_dispatch=61,
            cost_resolution_status="resolved",
        )
    )
    # 调用 defer_attempt_for_reconciliation 获取 deferred，供后续业务分支继续处理。
    deferred = await orchestrator.defer_attempt_for_reconciliation(
        attempt,
        now=NOW + timedelta(seconds=1),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert deferred.provider_cap_reservation.status.value == "reserved"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert deferred.reservation_bundle.reservations[0].status == "reserved"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert deferred.lease_grant.record.released_at is not None
    # 准备 persisted，作为当前流程的中间状态或输出数据。
    persisted = accounting.commands[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.provider_model_id == 31
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.valuation_model_id == 41
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.outbound_payload_hash == "a" * 64
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.cost_version_id_at_dispatch == 61
