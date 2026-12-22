"""覆盖测试模块 test be08 gateway sql port 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_gateway_sql_port 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_gateway_sql_port 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 SimpleNamespace 依赖，使 test_be08_gateway_sql_port 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_be08_gateway_sql_port 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    NormalizedQuantitySnapshot,
    RawUsageSnapshot,
    UsageNormalizationResult,
)

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import DispatchEvidence, GatewayStateError

# 复用真实实现 app.domains.accounting.gateway_sql，避免在本模块复制其规则
from app.domains.accounting.gateway_sql import (
    SqlAlchemyProviderAttemptPort,
    _db_time,
    _required_identity,
)

# 复用真实实现 app.domains.supply.scheduler_runtime.attempts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.attempts import AttemptStartCommand, SupplyAttemptBinding


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, 12, tzinfo=UTC)
# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()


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
    def __init__(self, results):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 准备 self.flushes，作为当前流程的中间状态或输出数据。
        self.flushes = 0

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
    async def scalar(self, statement):
        assert "utc_timestamp" in str(statement).lower()
        return NOW.replace(tzinfo=None)

    async def execute(self, _statement):
        return self.results.pop(0)

    def add(self, value):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 准备 self.flushes，作为当前流程的中间状态或输出数据。
        self.flushes += 1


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


# 业务意图：为测试场景构造 方法 _command 所需的输入、状态或替身。
def _command(**changes):
    """为测试场景构造 方法 _command 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "enterprise_id": 7,
        "request_id": "req-1",
        "attempt_no": 1,
        "binding": SupplyAttemptBinding(2, 3, "enterprise:7", "lease", "exact", (5,), 6),
        "requested_model": "gpt",
        "served_model": "gpt",
        "started_at": NOW,
        "provider_model_id": 10,
        "target_pool_id": 1, "route_target_id": "1", "collection_version": 1,
        "account_model_binding_id": 1, "collection_source_id": 1, "remote_model_id": "gpt",
        "served_collection_id": 11,
        "valuation_model_id": 12,
        "outbound_payload_hash": "a" * 64,
        "upstream_idempotency_key": "upstream-1",
        "cost_version_id_at_dispatch": 14,
        "cost_resolution_status": "resolved",
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AttemptStartCommand(**values)


# 业务意图：为测试场景构造 方法 _request 所需的输入、状态或替身。
def _request(**changes):
    """为测试场景构造 方法 _request 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {"status": "reserved", "billable_attempt_count": 0, "version": 1, "updated_at": None}
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：为测试场景构造 方法 _attempt 所需的输入、状态或替身。
def _attempt(**changes):
    """为测试场景构造 方法 _attempt 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "status": "prepared",
        "may_have_consumed": False,
        "version": 1,
        "updated_at": None,
        "raw_usage_hash": None,
        # Mirror nullable ORM timing columns so terminal persistence exercises the real field contract.
        "dispatch_started_at": None,
        "terminal_at": None,
        "latency_ms": None,
        # Mirror the durable task fields on both newly persisted and replayed ORM rows.
        "settlement_status": None,
        "settlement_attempts": 0,
        "settlement_next_attempt_at": None,
        "settlement_lease_until": None,
        "settlement_last_error": None,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：验证 方法 test_identity_and_db_time_validation 覆盖的业务场景、约束条件和异常边界。
def test_identity_and_db_time_validation() -> None:
    """验证 方法 test_identity_and_db_time_validation 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _db_time(NOW).tzinfo is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _db_time(NOW.replace(tzinfo=None)).tzinfo is None
    # 调用 _required_identity 完成当前阶段的外部交互或状态处理。
    _required_identity(_command())
    # 准备 invalid，作为当前流程的中间状态或输出数据。
    invalid = [
        (_command(provider_model_id=None), "attempt_model_identity_incomplete"),
        (_command(outbound_payload_hash="bad"), "attempt_payload_hash_missing"),
        (_command(upstream_idempotency_key=None), "upstream_idempotency_key_missing"),
        (_command(cost_resolution_status="bad"), "cost_resolution_status_invalid"),
    ]
    # 遍历 invalid，逐项执行当前集合的处理逻辑。
    for command, code in invalid:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(GatewayStateError, match=code):
            # 调用 _required_identity 完成当前阶段的外部交互或状态处理。
            _required_identity(command)


# 业务意图：验证 方法 test_start_attempt_creates_and_replays_with_conflict_fence 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_start_attempt_creates_and_replays_with_conflict_fence() -> None:
    """验证 方法 test_start_attempt_creates_and_replays_with_conflict_fence 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _request 获取 request，供后续业务分支继续处理。
    request = _request()
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(value=request), _Result(value=None)])
    # 调用 start_attempt 获取 (row, replay)，供后续业务分支继续处理。
    row, replay = await SqlAlchemyProviderAttemptPort(_Factory(session)).start_attempt(_command())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not replay and row.status == "prepared"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.added == [row] and session.flushes == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request.billable_attempt_count == 1

    # 调用 SimpleNamespace 获取 existing，供后续业务分支继续处理。
    existing = SimpleNamespace(
        provider_id=2,
        account_id=3,
        provider_model_id=10,
        target_pool_id=1, route_target_id="1", collection_version=1,
        account_model_binding_id=1, collection_source_id=1, remote_model_id="gpt",
        served_collection_id=11,
        valuation_model_id=12,
        outbound_payload_hash="a" * 64,
        upstream_idempotency_key="upstream-1",
    )
    # 调用 start_attempt 获取 (replayed, replay)，供后续业务分支继续处理。
    replayed, replay = await SqlAlchemyProviderAttemptPort(
        _Factory(_Session([_Result(value=_request()), _Result(value=existing)]))
    ).start_attempt(_command())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replay and replayed is existing

    # 准备 existing.account_id，作为当前流程的中间状态或输出数据。
    existing.account_id = 99
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="attempt_idempotency_conflict"):
        # 调用 start_attempt 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyProviderAttemptPort(
            _Factory(_Session([_Result(value=_request()), _Result(value=existing)]))
        ).start_attempt(_command())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="gateway_request_not_found"):
        # 调用 start_attempt 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyProviderAttemptPort(_Factory(_Session([_Result(value=None)]))).start_attempt(_command())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="gateway_request_not_dispatchable"):
        # 调用 start_attempt 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyProviderAttemptPort(
            _Factory(_Session([_Result(value=_request(status="failed"))]))
        ).start_attempt(_command())


# 业务意图：为测试场景构造 方法 _liabilities 所需的输入、状态或替身。
def _open_cycle():
    return SimpleNamespace(
        id=27, quota_account_id=17, status="active", period_start=NOW, period_end=NOW + timedelta(days=1)
    )


def _liabilities(*, attempt_status="prepared"):
    """为测试场景构造 方法 _liabilities 所需的输入、状态或替身。"""
    # 调用 SimpleNamespace 获取 quota，供后续业务分支继续处理。
    quota = SimpleNamespace(
        quota_cycle_id=27,
        quota_account_id=17,
        status="active",
        heartbeat_at=None,
        expires_at=NOW.replace(tzinfo=None),
        version=1,
    )
    # 调用 SimpleNamespace 获取 cap，供后续业务分支继续处理。
    cap = SimpleNamespace(
        enterprise_id=7,
        access_key_id=8,
        quota_cycle_id=9,
        provider_id=2,
        status="reserved",
        expires_at=(NOW + timedelta(minutes=1)).replace(tzinfo=None),
        version=1,
    )
    # 调用 SimpleNamespace 获取 window，供后续业务分支继续处理。
    window = SimpleNamespace(
        status="reserved",
        expires_at=(NOW + timedelta(minutes=1)).replace(tzinfo=None),
        window_ends_at=(NOW + timedelta(hours=1)).replace(tzinfo=None),
        heartbeat_at=None,
        version=1,
    )
    # 调用 SimpleNamespace 获取 lease，供后续业务分支继续处理。
    lease = SimpleNamespace(
        released_at=None,
        expires_at=(NOW + timedelta(minutes=1)).replace(tzinfo=None),
        heartbeat_at=None,
        version=1,
    )
    # 调用 _attempt 获取 attempt，供后续业务分支继续处理。
    attempt = _attempt(status=attempt_status, may_have_consumed=attempt_status == "dispatching")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return quota, cap, window, lease, attempt


# 业务意图：验证 方法 test_mark_dispatching_and_heartbeat_renew_every_liability 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(("lease_seconds", "explicit"), [(120, False), (180, False), (180, True)])
async def test_mark_dispatching_and_heartbeat_renew_every_liability(
    monkeypatch: pytest.MonkeyPatch, lease_seconds: int, explicit: bool
) -> None:
    """验证 方法 test_mark_dispatching_and_heartbeat_renew_every_liability 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _request 获取 request，供后续业务分支继续处理。
    monkeypatch.setattr(settings, "GATEWAY_RESOURCE_LEASE_SECONDS", lease_seconds)

    # 装配 AsyncMock 依赖，使 test_mark_dispatching_and_heartbeat_renew_every_liability 使用标准接口完成其职责
    from unittest.mock import AsyncMock
    # 为 mark_dispatching_and_heartbeat_renew_every_liability 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(SqlAlchemyProviderAttemptPort, "_validate_prepared_source", AsyncMock())
    # 为 mark_dispatching_and_heartbeat_renew_every_liability 准备 request 场景数据
    request = _request()
    # 调用 _liabilities 获取 (quota, cap, window, lease, attempt)，供后续业务分支继续处理。
    quota, cap, window, lease, attempt = _liabilities()
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session(
        [
            _Result(value=request),
            _Result(value=quota),
            _Result(values=[cap]),
            _Result(value=object()),
            _Result(values=[window]),
            _Result(value=lease),
            _Result(value=attempt),
            _Result(value=_open_cycle()),
        ]
    )
    result = await SqlAlchemyProviderAttemptPort(_Factory(session)).mark_dispatching(
        enterprise_id=7, request_id="req-1", attempt_no=1, at=NOW
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status == "dispatching" and result.may_have_consumed
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request.status == "upstream_running"

    # 调用 _request 获取 request，供后续业务分支继续处理。
    request = _request(status="upstream_running")
    # 调用 _liabilities 获取 (quota, cap, window, lease, attempt)，供后续业务分支继续处理。
    quota, cap, window, lease, attempt = _liabilities(attempt_status="dispatching")
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session(
        [
            _Result(value=request),
            _Result(value=quota),
            _Result(values=[cap]),
            _Result(value=object()),
            _Result(values=[window]),
            _Result(value=lease),
            _Result(value=attempt),
        ]
    )
    # 调用 heartbeat 获取 result，供后续业务分支继续处理。
    result = await SqlAlchemyProviderAttemptPort(_Factory(session)).heartbeat(
        enterprise_id=7,
        request_id="req-1",
        attempt_no=1,
        at=NOW,
        ttl=timedelta(seconds=lease_seconds + 30) if explicit else None,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert quota.version == cap.version == window.version == lease.version == 2
    # 四种责任共用相同的新期限，不能让 SQL 与共享槽位采用不同的 TTL。
    expires = (NOW + timedelta(seconds=lease_seconds + (30 if explicit else 0))).replace(tzinfo=None)
    # 核对 quota.expires_at、cap.expires_at、window.expires_at、lease.expires_… 满足 mark_dispatching_and_heartbeat_renew_ever…
    assert quota.expires_at == cap.expires_at == window.expires_at == lease.expires_at == expires
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="positive"):
        # 调用 heartbeat 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyProviderAttemptPort(_Factory()).heartbeat(
            enterprise_id=7, request_id="req-1", attempt_no=1, at=NOW, ttl=timedelta(0)
        )


# 业务意图：为测试场景构造 方法 _evidence 所需的输入、状态或替身。
def _evidence():
    """为测试场景构造 方法 _evidence 所需的输入、状态或替身。"""
    # 调用 RawUsageSnapshot 获取 raw，供后续业务分支继续处理。
    raw = RawUsageSnapshot(
        "openai",
        10,
        20,
        raw_cache_read_tokens=2,
        raw_cache_creation_tokens=3,
        raw_reasoning_tokens=4,
        upstream_reported_model="gpt",
    )
    # 调用 NormalizedQuantitySnapshot 获取 normalized，供后续业务分支继续处理。
    normalized = NormalizedQuantitySnapshot(10, 20, 2, 3, 4)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return DispatchEvidence(
        {"ok": True},
        UsageNormalizationResult(raw, normalized, "usage-v2"),
        True,
        200,
        "up-1",
    )


# 业务意图：验证 方法 test_persist_attempt_evidence_writes_raw_facts_and_replays 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_persist_attempt_evidence_writes_raw_facts_and_replays() -> None:
    """验证 方法 test_persist_attempt_evidence_writes_raw_facts_and_replays 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _request 获取 request，供后续业务分支继续处理。
    request = _request(status="upstream_running")
    # 调用 _attempt 获取 attempt，供后续业务分支继续处理。
    attempt = _attempt(status="dispatching", may_have_consumed=True)
    # 调用 SqlAlchemyProviderAttemptPort 获取 port，供后续业务分支继续处理。
    port = SqlAlchemyProviderAttemptPort(_Factory(_Session([_Result(value=request), _Result(value=attempt)])))
    # 调用 persist_attempt_evidence 获取 result，供后续业务分支继续处理。
    result = await port.persist_attempt_evidence(
        enterprise_id=7, request_id="req-1", attempt_no=1, evidence=_evidence(), at=NOW
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status == "succeeded"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.raw_input_tokens == 10 and result.raw_output_tokens == 20
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.usage_normalization_version == "usage-v2"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request.status == "accounting_pending"

    # 调用 _attempt 获取 replay，供后续业务分支继续处理。
    replay = _attempt(status="succeeded", raw_usage_hash=result.raw_usage_hash)
    # 调用 persist_attempt_evidence 获取 returned，供后续业务分支继续处理。
    returned = await SqlAlchemyProviderAttemptPort(
        _Factory(_Session([_Result(value=_request()), _Result(value=replay)]))
    ).persist_attempt_evidence(enterprise_id=7, request_id="req-1", attempt_no=1, evidence=_evidence(), at=NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert returned is replay

    # 调用 _attempt 获取 conflict，供后续业务分支继续处理。
    conflict = _attempt(status="partial", raw_usage_hash="different")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="attempt_evidence_conflict"):
        # 调用 persist_attempt_evidence 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyProviderAttemptPort(
            _Factory(_Session([_Result(value=_request()), _Result(value=conflict)]))
        ).persist_attempt_evidence(enterprise_id=7, request_id="req-1", attempt_no=1, evidence=_evidence(), at=NOW)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="terminal usage"):
        # 调用 persist_attempt_evidence 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyProviderAttemptPort(_Factory()).persist_attempt_evidence(
            enterprise_id=7,
            request_id="req-1",
            attempt_no=1,
            evidence=DispatchEvidence(None, None, False),
            at=NOW,
        )


# 业务意图：验证 方法 test_locked_helpers_return_typed_not_found_errors 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_locked_helpers_return_typed_not_found_errors() -> None:
    """验证 方法 test_locked_helpers_return_typed_not_found_errors 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="gateway_request_not_found"):
        # 调用 _locked_request 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyProviderAttemptPort._locked_request(_Session([_Result(value=None)]), 7, "r")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GatewayStateError, match="provider_attempt_not_found"):
        # 调用 _locked_attempt 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyProviderAttemptPort._locked_attempt(_Session([_Result(value=None)]), 7, "r", 1)
