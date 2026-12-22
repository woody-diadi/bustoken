"""覆盖测试模块 test be08 quota worker 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_quota_worker 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 base64 依赖，使 test_be08_quota_worker 使用标准接口完成其职责
import base64

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_quota_worker 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_be08_quota_worker 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 test_be08_quota_worker 使用标准接口完成其职责
import hashlib

# 装配 SimpleNamespace 依赖，使 test_be08_quota_worker 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_be08_quota_worker 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import worker

# 复用真实实现 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    QuotaAuthScheme,
    QuotaDataQuality,
    QuotaErrorCategory,
    QuotaFailure,
    QuotaObservationResult,
    QuotaObservationStatus,
    QuotaResourceMode,
    QuotaWindowStatus,
    QuotaWindowType,
)

# 复用真实实现 app.domains.supply.quota_runtime.worker，避免在本模块复制其规则
from app.domains.supply.quota_runtime.worker import (
    AccountQuotaRuntimeError,
    _advance_poll_state,
    _credential_context,
    _decode_key_material,
    _fingerprint_keyring,
    _jittered_due,
    _poll_policy,
    _previous_resource,
    _utc,
    quota_source_definition,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 9, 0, tzinfo=UTC)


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


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 准备 self.flushes，作为当前流程的中间状态或输出数据。
        self.flushes = 0

    # 业务意图：为测试场景构造 方法 _next 所需的输入、状态或替身。
    def _next(self):
        """为测试场景构造 方法 _next 所需的输入、状态或替身。"""
        # 调用 pop 获取 value，供后续业务分支继续处理。
        value = self.results.pop(0)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.value if isinstance(value, _Result) else value

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 调用 pop 获取 value，供后续业务分支继续处理。
        value = self.results.pop(0)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value if isinstance(value, _Result) else _Result(value=value)

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._next()

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 准备 self.flushes，作为当前流程的中间状态或输出数据。
        self.flushes += 1


# 业务意图：为测试场景构造 方法 _account 所需的输入、状态或替身。
def _account(**changes):
    """为测试场景构造 方法 _account 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "id": 4,
        "credential_id": 3,
        "scope": "enterprise",
        "scope_key": "enterprise:7",
        "enterprise_id": 7,
        "account_label": "account",
        "provider_id": 2,
        "provider_scope_key": "enterprise:7",
        "manual_status": "enabled",
        "availability_mode": "prepaid_balance",
        "quota_source_id": 8,
        "quota_source_scope_key": "enterprise:7",
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：为测试场景构造 方法 _source_row 所需的输入、状态或替身。
def _source_row(**changes):
    """为测试场景构造 方法 _source_row 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "id": 8,
        "provider_id": 2,
        "name": "DeepSeek 余额",
        "version": 1,
        "resource_mode": "prepaid_balance",
        "acquisition_mode": "active_http",
        "auth_scheme": "bearer_api_key",
        "request_config": {
            "method": "GET",
            "url": "https://api.deepseek.com/user/balance",
            "headers": {"Authorization": "Bearer {{credential.api_key}}"},
        },
        "response_mapping": {
            "balance:CNY.remaining_value": {"path": "$.balance_infos[?(@.currency=='CNY')].total_balance"},
            "balance:CNY.unit": {"path": "$.balance_infos[?(@.currency=='CNY')].currency"},
        },
        "host_allowlist": {"hosts": ["api.deepseek.com"]},
        "poll_enabled": True,
        "poll_interval_seconds": 21600,
        "freshness_grace_seconds": 900,
        "failure_retry_min_seconds": 60,
        "failure_retry_max_seconds": 3600,
        "jitter_ratio": Decimal("0"),
        "timeout_ms": 1000,
        "max_response_bytes": 4096,
        "enabled": True,
        "scope_key": "enterprise:7",
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：为测试场景构造 方法 _observation 所需的输入、状态或替身。
def _observation(*, succeeded: bool = True) -> QuotaObservationResult:
    """为测试场景构造 方法 _observation 所需的输入、状态或替身。"""
    # 准备 failure，作为当前流程的中间状态或输出数据。
    failure = None
    # 准备 status，作为当前流程的中间状态或输出数据。
    status = QuotaObservationStatus.SUCCEEDED
    # 准备 resources，作为当前流程的中间状态或输出数据。
    resources = ()
    # 根据 succeeded 选择对应业务分支。
    if succeeded:
        # 准备 resources，作为当前流程的中间状态或输出数据。
        resources = (
            _previous_resource(
                SimpleNamespace(
                    window_type="balance",
                    native_resource_code="CNY",
                    status="available",
                    limit_value=None,
                    used_value=None,
                    remaining_value=10,
                    utilization=None,
                    unit="CNY",
                    reset_at=None,
                    observed_at=NOW.replace(tzinfo=None),
                    stale_at=(NOW + timedelta(hours=1)).replace(tzinfo=None),
                    source="active_http",
                    quality="exact",
                    attributes={},
                )
            ),
        )
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = QuotaObservationStatus.FAILED
        # 调用 QuotaFailure 获取 failure，供后续业务分支继续处理。
        failure = QuotaFailure(
            QuotaErrorCategory.TRANSPORT,
            "quota_transport_unavailable",
            True,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaObservationResult(
        account_id=4,
        source_code="source_deepseek",
        source_version="v1",
        status=status,
        resources=resources,
        observed_at=NOW,
        completed_at=NOW + timedelta(seconds=1),
        payload_hash=None,
        failure=failure,
    )


# 业务意图：验证 方法 test_load_target_rejects_disabled_or_mismatched_configuration 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_load_target_rejects_disabled_or_mismatched_configuration() -> None:
    """验证 方法 test_load_target_rejects_disabled_or_mismatched_configuration 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountQuotaRuntimeError, match="provider_disabled"):
        # 调用 _load_target 完成当前阶段的外部交互或状态处理。
        await worker._load_target(
            _Session([_account(), SimpleNamespace(status="disabled")]),
            4,
            "enterprise:7",
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountQuotaRuntimeError, match="provider_account_disabled"):
        # 调用 _load_target 完成当前阶段的外部交互或状态处理。
        await worker._load_target(
            _Session([_account(manual_status="disabled"), SimpleNamespace(status="active")]),
            4,
            "enterprise:7",
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountQuotaRuntimeError, match="quota_source_not_applicable"):
        # 调用 _load_target 完成当前阶段的外部交互或状态处理。
        await worker._load_target(
            _Session([_account(availability_mode="unlimited"), SimpleNamespace(status="active")]),
            4,
            "enterprise:7",
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountQuotaRuntimeError, match="quota_source_account_mode_mismatch"):
        # 调用 _load_target 完成当前阶段的外部交互或状态处理。
        await worker._load_target(
            _Session(
                [
                    _account(),
                    SimpleNamespace(status="active"),
                    _source_row(resource_mode="quota_windows"),
                ]
            ),
            4,
            "enterprise:7",
        )


# 业务意图：验证 方法 test_quota_worker_key_policy_source_and_resource_helpers 覆盖的业务场景、约束条件和异常边界。
def test_quota_worker_key_policy_source_and_resource_helpers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_quota_worker_key_policy_source_and_resource_helpers 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 digest 获取 material，供后续业务分支继续处理。
    material = hashlib.sha256(b"quota-worker-key").digest()
    # 调用 decode 获取 encoded，供后续业务分支继续处理。
    encoded = base64.b64encode(material).decode()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _decode_key_material("base64:" + encoded, "field") == material
    # 遍历 (None, '', 'bad', base64.b64encode(b'short').decode())，逐项执行当前集合的处理逻辑。
    for value in (None, "", "bad", base64.b64encode(b"short").decode()):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(ValueError):
            # 调用 _decode_key_material 完成当前阶段的外部交互或状态处理。
            _decode_key_material(value, "field")
    # 调用 setenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.setenv("CREDENTIAL_FINGERPRINT_KEYS_JSON", '{"active":"' + encoded + '"}')
    # 调用 setenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.setenv("CREDENTIAL_FINGERPRINT_ACTIVE_KEY_ID", "active")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _fingerprint_keyring().active_key_id == "active"
    # 调用 setenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.setenv("CREDENTIAL_FINGERPRINT_KEYS_JSON", "[]")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountQuotaRuntimeError, match="credential_fingerprint_keyring_invalid"):
        # 调用 _fingerprint_keyring 完成当前阶段的外部交互或状态处理。
        _fingerprint_keyring()

    # 调用 _poll_policy 获取 policy，供后续业务分支继续处理。
    policy = _poll_policy(_source_row())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy.interval_seconds == 21600
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy.failure_retry_max_seconds == 3600
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _utc(NOW.replace(tzinfo=None)).tzinfo is UTC
    # 调用 quota_source_definition 获取 definition，供后续业务分支继续处理。
    definition = quota_source_definition(_source_row())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert definition.resource_mode is QuotaResourceMode.PREPAID_BALANCE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert definition.request and definition.request.auth_scheme is QuotaAuthScheme.BEARER_API_KEY

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountQuotaRuntimeError, match="quota_source_poll_policy_invalid"):
        # 调用 _poll_policy 完成当前阶段的外部交互或状态处理。
        _poll_policy(_source_row(poll_interval_seconds=59))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountQuotaRuntimeError, match="quota_source_method_invalid"):
        # 调用 quota_source_definition 完成当前阶段的外部交互或状态处理。
        quota_source_definition(_source_row(request_config={"method": "DELETE", "url": "https://api.deepseek.com"}))

    # 调用 SimpleNamespace 获取 row，供后续业务分支继续处理。
    row = SimpleNamespace(
        window_type="weekly",
        native_resource_code="weekly",
        status="available",
        limit_value=100,
        used_value=25,
        remaining_value=75,
        utilization="0.25",
        unit="requests",
        reset_at=(NOW + timedelta(days=1)).replace(tzinfo=None),
        observed_at=NOW.replace(tzinfo=None),
        stale_at=(NOW + timedelta(hours=1)).replace(tzinfo=None),
        source="active_http",
        quality="exact",
        attributes={"profile": "default"},
    )
    # 调用 _previous_resource 获取 snapshot，供后续业务分支继续处理。
    snapshot = _previous_resource(row)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert snapshot.window_type is QuotaWindowType.WEEKLY
    # 保证内部不变量成立，避免无效状态继续传播。
    assert snapshot.status is QuotaWindowStatus.AVAILABLE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert snapshot.quality is QuotaDataQuality.EXACT
    # 保证内部不变量成立，避免无效状态继续传播。
    assert snapshot.attributes["profile"] == "default"
    row.limit_value = row.used_value = row.remaining_value = None
    with pytest.raises(ValueError, match="unit must be None"):
        _previous_resource(row)
    row.unit = None
    assert _previous_resource(row).unit is None


# 业务意图：验证 方法 test_credential_context_matches_source_auth_scheme 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_credential_context_matches_source_auth_scheme() -> None:
    """验证 方法 test_credential_context_matches_source_auth_scheme 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _credential_context 获取 (label, handle)，供后续业务分支继续处理。
    label, handle = await _credential_context(
        _Session(),
        _account(credential_id=None),
        auth_scheme=QuotaAuthScheme.NONE,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert label == "account" and handle is None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountQuotaRuntimeError, match="quota_credential_missing"):
        # 调用 _credential_context 完成当前阶段的外部交互或状态处理。
        await _credential_context(
            _Session(),
            _account(credential_id=None),
            auth_scheme=QuotaAuthScheme.BEARER_API_KEY,
        )

    # 调用 SimpleNamespace 获取 oauth_credential，供后续业务分支继续处理。
    oauth_credential = SimpleNamespace(id=3, credential_id=30, credential_type="oauth")
    # 调用 SimpleNamespace 获取 envelope，供后续业务分支继续处理。
    envelope = SimpleNamespace(version=4)

    # 调用 SimpleNamespace 获取 api_credential，供后续业务分支继续处理。
    api_credential = SimpleNamespace(id=3, credential_id=31, credential_type="api_key")
    # 调用 SimpleNamespace 获取 api_binding，供后续业务分支继续处理。
    api_binding = SimpleNamespace(secret_envelope_id=6)
    # 调用 _credential_context 获取 (label, handle)，供后续业务分支继续处理。
    label, handle = await _credential_context(
        _Session([api_credential, api_binding, envelope]),
        _account(),
        auth_scheme=QuotaAuthScheme.X_API_KEY,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert label == "account" and handle.purpose == "api_key"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountQuotaRuntimeError, match="quota_source_auth_account_mismatch"):
        # 调用 _credential_context 完成当前阶段的外部交互或状态处理。
        await _credential_context(
            _Session([oauth_credential]),
            _account(),
            auth_scheme=QuotaAuthScheme.BEARER_API_KEY,
        )


# 业务意图：验证 方法 test_poll_state_uses_configured_interval_and_exponential_failure_backoff 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_poll_state_uses_configured_interval_and_exponential_failure_backoff() -> None:
    """验证 方法 test_poll_state_uses_configured_interval_and_exponential_failure_backoff 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _account 获取 account，供后续业务分支继续处理。
    account = _account()
    # 调用 _source_row 获取 source，供后续业务分支继续处理。
    source = _source_row()
    # 调用 SimpleNamespace 获取 state，供后续业务分支继续处理。
    state = SimpleNamespace(
        lease_owner=None,
        lease_expires_at=None,
        next_poll_at=NOW.replace(tzinfo=None),
        last_attempt_at=None,
        last_success_at=None,
        consecutive_failures=0,
        last_error_code=None,
        version=1,
    )
    # 调用 _advance_poll_state 获取 due，供后续业务分支继续处理。
    due = await _advance_poll_state(
        _Session([state]),
        account,
        source,
        _observation(),
        lease_owner=None,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert due == NOW + timedelta(seconds=21601)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert state.consecutive_failures == 0 and state.last_success_at is not None

    # 调用 _observation 获取 failed，供后续业务分支继续处理。
    failed = _observation(succeeded=False)
    # 调用 _advance_poll_state 获取 first_retry，供后续业务分支继续处理。
    first_retry = await _advance_poll_state(
        _Session([state]),
        account,
        source,
        failed,
        lease_owner=None,
    )
    # 调用 _advance_poll_state 获取 second_retry，供后续业务分支继续处理。
    second_retry = await _advance_poll_state(
        _Session([state]),
        account,
        source,
        failed,
        lease_owner=None,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first_retry == NOW + timedelta(seconds=61)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert second_retry == NOW + timedelta(seconds=121)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert state.consecutive_failures == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert state.last_error_code == "quota_transport_unavailable"

    # 保证内部不变量成立，避免无效状态继续传播。
    assert _jittered_due(
        account_id=4,
        source_id=8,
        completed_at=NOW,
        seconds=60,
        jitter_ratio=Decimal("0"),
    ) == NOW + timedelta(seconds=60)
    # 调用 _jittered_due 获取 jittered，供后续业务分支继续处理。
    jittered = _jittered_due(
        account_id=4,
        source_id=8,
        completed_at=NOW,
        seconds=100,
        jitter_ratio=Decimal("0.1"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert NOW + timedelta(seconds=90) <= jittered <= NOW + timedelta(seconds=100)
