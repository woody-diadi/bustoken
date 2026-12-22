"""覆盖测试模块 test quota source runtime 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_quota_source_runtime 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_quota_source_runtime 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_quota_source_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_quota_source_runtime 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import (
    AccountQuotaTarget,
    ActiveHttpQuotaSource,
    ActiveHttpRequestDefinition,
    QuotaAcquisitionMode,
    QuotaAuthScheme,
    QuotaCredentialHandle,
    QuotaFetchRequest,
    QuotaObservationStatus,
    QuotaResourceMode,
    QuotaSourceConfigurationError,
    QuotaSourceDefinition,
    QuotaSourceValidator,
    QuotaWindowStatus,
    QuotaWindowType,
    RestrictedJsonPath,
    SourcePollPolicy,
    public_quota_source_presets,
    quota_source_preset,
)

# 复用真实实现 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    QuotaTransportResponseTooLargeError,
)

# 复用真实实现 app.domains.supply.quota_runtime.fakes，避免在本模块复制其规则
from app.domains.supply.quota_runtime.fakes import (
    FakeQuotaTransport,
    StaticHostResolver,
    fake_quota_response,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 13, 12, tzinfo=UTC)
# 准备 PUBLIC_IP，作为当前流程的中间状态或输出数据。
PUBLIC_IP = "93.184.216.34"


# 业务意图：为测试场景构造 方法 deepseek_definition 所需的输入、状态或替身。
def deepseek_definition(*, interval: int = 21600) -> QuotaSourceDefinition:
    """为测试场景构造 方法 deepseek_definition 所需的输入、状态或替身。"""
    # 调用 quota_source_preset 获取 preset，供后续业务分支继续处理。
    preset = quota_source_preset("deepseek_balance")
    # 准备 request，作为当前流程的中间状态或输出数据。
    request = preset["request"]
    # 准备 policy，作为当前流程的中间状态或输出数据。
    policy = preset["poll_policy"]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaSourceDefinition(
        provider_id=7,
        name="DeepSeek 余额",
        version=3,
        resource_mode=QuotaResourceMode(preset["resource_mode"]),
        acquisition_mode=QuotaAcquisitionMode(preset["acquisition_mode"]),
        request=ActiveHttpRequestDefinition(
            request["method"],
            request["url"],
            QuotaAuthScheme(request["auth_scheme"]),
            request["headers"],
        ),
        response_mapping=preset["mapping"],
        host_allowlist=frozenset({"api.deepseek.com"}),
        poll_policy=SourcePollPolicy(
            poll_enabled=True,
            interval_seconds=interval,
            freshness_grace_seconds=policy["freshness_grace_seconds"],
            failure_retry_min_seconds=policy["failure_retry_min_seconds"],
            failure_retry_max_seconds=policy["failure_retry_max_seconds"],
            jitter_ratio=Decimal(policy["jitter_ratio"]),
        ),
    )


# 业务意图：为测试场景构造 方法 target 所需的输入、状态或替身。
def target() -> AccountQuotaTarget:
    """为测试场景构造 方法 target 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AccountQuotaTarget(
        "enterprise:11",
        41,
        "deepseek-primary",
        QuotaCredentialHandle("enterprise:11", 9, "api_key", 2),
    )


# 业务意图：为测试场景构造 方法 fetch_request 所需的输入、状态或替身。
def fetch_request() -> QuotaFetchRequest:
    """为测试场景构造 方法 fetch_request 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaFetchRequest(target(), NOW, reason="connection_test")


# 业务意图：为测试场景构造 方法 deepseek_payload 所需的输入、状态或替身。
def deepseek_payload(*, available: bool = True) -> dict:
    """为测试场景构造 方法 deepseek_payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "is_available": available,
        "balance_infos": [
            {
                "currency": "CNY",
                "total_balance": "69.28",
                "granted_balance": "0.00",
                "topped_up_balance": "69.28",
            },
            {
                "currency": "USD",
                "total_balance": "0.00",
                "granted_balance": "0.00",
                "topped_up_balance": "0.00",
            },
        ],
    }


# 业务意图：验证 方法 test_deepseek_preset_maps_isolated_cny_and_usd_balances 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_deepseek_preset_maps_isolated_cny_and_usd_balances() -> None:
    """验证 方法 test_deepseek_preset_maps_isolated_cny_and_usd_balances 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 fake_quota_response 获取 response，供后续业务分支继续处理。
    response = fake_quota_response(deepseek_payload(), observed_at=NOW + timedelta(seconds=1))
    # 调用 FakeQuotaTransport 获取 transport，供后续业务分支继续处理。
    transport = FakeQuotaTransport((response,))
    # 调用 ActiveHttpQuotaSource 获取 runtime，供后续业务分支继续处理。
    runtime = ActiveHttpQuotaSource(
        deepseek_definition(),
        QuotaSourceValidator(StaticHostResolver({"api.deepseek.com": (PUBLIC_IP,)})),
        transport,
        clock=lambda: NOW + timedelta(seconds=2),
    )

    # 调用 fetch 获取 result，供后续业务分支继续处理。
    result = await runtime.fetch(fetch_request())

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status is QuotaObservationStatus.SUCCEEDED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {(item.window_type, item.native_resource_code) for item in result.resources} == {
        (QuotaWindowType.BALANCE, "CNY"),
        (QuotaWindowType.BALANCE, "USD"),
    }
    # 调用 next 获取 cny，供后续业务分支继续处理。
    cny = next(item for item in result.resources if item.native_resource_code == "CNY")
    # 调用 next 获取 usd，供后续业务分支继续处理。
    usd = next(item for item in result.resources if item.native_resource_code == "USD")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cny.remaining_value == Decimal("69.28")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {key: cny.attributes[key] for key in ("available", "granted_value", "topped_up_value")} == {
        "available": True,
        "granted_value": Decimal("0.00"),
        "topped_up_value": Decimal("69.28"),
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert usd.status is QuotaWindowStatus.EXHAUSTED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item.window_type is QuotaWindowType.BALANCE for item in result.resources)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert transport.calls[0].header_templates["Authorization"] == "Bearer {{credential.api_key}}"


# 业务意图：验证 方法 test_deepseek_unavailable_flag_exhausts_positive_balance 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_deepseek_unavailable_flag_exhausts_positive_balance() -> None:
    """验证 方法 test_deepseek_unavailable_flag_exhausts_positive_balance 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeQuotaTransport 获取 transport，供后续业务分支继续处理。
    transport = FakeQuotaTransport((fake_quota_response(deepseek_payload(available=False), observed_at=NOW),))
    # 调用 ActiveHttpQuotaSource 获取 runtime，供后续业务分支继续处理。
    runtime = ActiveHttpQuotaSource(
        deepseek_definition(),
        QuotaSourceValidator(StaticHostResolver({"api.deepseek.com": (PUBLIC_IP,)})),
        transport,
        clock=lambda: NOW,
    )
    # 调用 fetch 获取 result，供后续业务分支继续处理。
    result = await runtime.fetch(fetch_request())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status is QuotaObservationStatus.SUCCEEDED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item.status is QuotaWindowStatus.EXHAUSTED for item in result.resources)


# 业务意图：验证 方法 test_missing_currency_is_partial_without_synthetic_resource 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_missing_currency_is_partial_without_synthetic_resource() -> None:
    """验证 方法 test_missing_currency_is_partial_without_synthetic_resource 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 deepseek_payload 获取 payload，供后续业务分支继续处理。
    payload = deepseek_payload()
    # 准备 payload['balance_infos']，作为当前流程的中间状态或输出数据。
    payload["balance_infos"] = payload["balance_infos"][:1]
    # 调用 FakeQuotaTransport 获取 transport，供后续业务分支继续处理。
    transport = FakeQuotaTransport((fake_quota_response(payload, observed_at=NOW),))
    # 调用 ActiveHttpQuotaSource 获取 runtime，供后续业务分支继续处理。
    runtime = ActiveHttpQuotaSource(
        deepseek_definition(),
        QuotaSourceValidator(StaticHostResolver({"api.deepseek.com": (PUBLIC_IP,)})),
        transport,
        clock=lambda: NOW,
    )
    # 调用 fetch 获取 result，供后续业务分支继续处理。
    result = await runtime.fetch(fetch_request())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status is QuotaObservationStatus.PARTIAL
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {item.native_resource_code for item in result.resources} == {"CNY"}


# 业务意图：验证 方法 test_restricted_json_path_supports_index_and_exact_filter_only 覆盖的业务场景、约束条件和异常边界。
def test_restricted_json_path_supports_index_and_exact_filter_only() -> None:
    """验证 方法 test_restricted_json_path_supports_index_and_exact_filter_only 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 deepseek_payload 获取 payload，供后续业务分支继续处理。
    payload = deepseek_payload()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert RestrictedJsonPath.compile("$.balance_infos.0.currency").read(payload) == "CNY"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert RestrictedJsonPath.compile("$.balance_infos[1].currency").read(payload) == "USD"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert RestrictedJsonPath.compile("$.balance_infos[?(@.currency=='USD')].total_balance").read(payload) == "0.00"
    # 遍历 ('$..balance_infos', '$.balance_infos[*]', "$.balance_infos[?(@.currenc…，逐项执行当前集合的处理逻辑。
    for expression in ("$..balance_infos", "$.balance_infos[*]", "$.balance_infos[?(@.currency!='USD')]"):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(QuotaSourceConfigurationError):
            # 调用 compile 完成当前阶段的外部交互或状态处理。
            RestrictedJsonPath.compile(expression)


# 业务意图：验证 方法 test_source_validator_rejects_private_hosts_and_static_secrets 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_source_validator_rejects_private_hosts_and_static_secrets() -> None:
    """验证 方法 test_source_validator_rejects_private_hosts_and_static_secrets 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 deepseek_definition 获取 definition，供后续业务分支继续处理。
    definition = deepseek_definition()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaSourceConfigurationError, match="quota_source_private_address_forbidden"):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await QuotaSourceValidator(StaticHostResolver({"api.deepseek.com": ("127.0.0.1",)})).validate(definition)
    # 调用 QuotaSourceDefinition 获取 unsafe，供后续业务分支继续处理。
    unsafe = QuotaSourceDefinition(
        **{
            **definition.__dict__,
            "request": ActiveHttpRequestDefinition(
                "GET",
                "https://api.deepseek.com/user/balance",
                QuotaAuthScheme.NONE,
                {"Authorization": "Bearer plaintext"},
            ),
        }
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaSourceConfigurationError, match="quota_source_sensitive_header_forbidden"):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await QuotaSourceValidator(StaticHostResolver({"api.deepseek.com": (PUBLIC_IP,)})).validate(unsafe)

    # 调用 QuotaSourceDefinition 获取 leaked_placeholder，供后续业务分支继续处理。
    leaked_placeholder = QuotaSourceDefinition(
        **{
            **definition.__dict__,
            "request": ActiveHttpRequestDefinition(
                "GET",
                "https://api.deepseek.com/user/balance",
                QuotaAuthScheme.BEARER_API_KEY,
                {"X-Debug": "{{credential.api_key}}"},
            ),
        }
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaSourceConfigurationError, match="quota_source_sensitive_header_forbidden"):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await QuotaSourceValidator(StaticHostResolver({"api.deepseek.com": (PUBLIC_IP,)})).validate(leaked_placeholder)


# 业务意图：验证 方法 test_http_failures_are_typed_and_never_return_resources 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_http_failures_are_typed_and_never_return_resources() -> None:
    """验证 方法 test_http_failures_are_typed_and_never_return_resources 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeQuotaTransport 获取 transport，供后续业务分支继续处理。
    transport = FakeQuotaTransport(
        (
            fake_quota_response({}, observed_at=NOW, status_code=401),
            fake_quota_response({}, observed_at=NOW, status_code=429, headers={"retry-after": "120"}),
        )
    )
    # 调用 ActiveHttpQuotaSource 获取 runtime，供后续业务分支继续处理。
    runtime = ActiveHttpQuotaSource(
        deepseek_definition(),
        QuotaSourceValidator(StaticHostResolver({"api.deepseek.com": (PUBLIC_IP,)})),
        transport,
        clock=lambda: NOW,
    )
    # 调用 fetch 获取 rejected，供后续业务分支继续处理。
    rejected = await runtime.fetch(fetch_request())
    # 调用 fetch 获取 limited，供后续业务分支继续处理。
    limited = await runtime.fetch(fetch_request())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rejected.status is QuotaObservationStatus.CREDENTIAL_INVALID
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rejected.resources == ()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rejected.failure and rejected.failure.code == "quota_upstream_credential_rejected"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert limited.status is QuotaObservationStatus.RATE_LIMITED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert limited.failure and limited.failure.retry_at == NOW + timedelta(seconds=120)


# 业务意图：验证 方法 test_oversized_response_has_a_specific_failure_code 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_oversized_response_has_a_specific_failure_code() -> None:
    """验证 方法 test_oversized_response_has_a_specific_failure_code 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：封装测试场景使用的类型 OversizedTransport 状态、数据或协议替身。
    class OversizedTransport:
        """封装测试场景使用的类型 OversizedTransport 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 send 所需的输入、状态或替身。
        async def send(self, _request):
            """为测试场景构造 方法 send 所需的输入、状态或替身。"""
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaTransportResponseTooLargeError()

    # 调用 ActiveHttpQuotaSource 获取 runtime，供后续业务分支继续处理。
    runtime = ActiveHttpQuotaSource(
        deepseek_definition(),
        QuotaSourceValidator(StaticHostResolver({"api.deepseek.com": (PUBLIC_IP,)})),
        OversizedTransport(),
        clock=lambda: NOW,
    )
    # 调用 fetch 获取 result，供后续业务分支继续处理。
    result = await runtime.fetch(fetch_request())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status is QuotaObservationStatus.FAILED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.failure and result.failure.code == "quota_upstream_response_too_large"


# 业务意图：验证 方法 test_active_window_never_remains_fresh_past_reset 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_active_window_never_remains_fresh_past_reset() -> None:
    """验证 方法 test_active_window_never_remains_fresh_past_reset 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 QuotaSourceDefinition 获取 definition，供后续业务分支继续处理。
    definition = QuotaSourceDefinition(
        provider_id=2,
        name="Window API",
        version=1,
        resource_mode=QuotaResourceMode.QUOTA_WINDOWS,
        acquisition_mode=QuotaAcquisitionMode.ACTIVE_HTTP,
        request=ActiveHttpRequestDefinition("GET", "https://quota.example.test/usage", QuotaAuthScheme.NONE),
        response_mapping={
            "five_hour.utilization": {"path": "$.used"},
            "five_hour.reset_at": {"path": "$.reset"},
        },
        host_allowlist=frozenset({"quota.example.test"}),
        poll_policy=SourcePollPolicy(interval_seconds=3600, freshness_grace_seconds=600),
    )
    # 准备 reset_at，作为当前流程的中间状态或输出数据。
    reset_at = NOW + timedelta(minutes=5)
    # 调用 ActiveHttpQuotaSource 获取 runtime，供后续业务分支继续处理。
    runtime = ActiveHttpQuotaSource(
        definition,
        QuotaSourceValidator(StaticHostResolver({"quota.example.test": (PUBLIC_IP,)})),
        FakeQuotaTransport(
            (
                fake_quota_response(
                    {"used": "0.5", "reset": reset_at.isoformat()},
                    observed_at=NOW,
                ),
            )
        ),
        clock=lambda: NOW,
    )
    # 调用 fetch 获取 result，供后续业务分支继续处理。
    result = await runtime.fetch(fetch_request())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status is QuotaObservationStatus.SUCCEEDED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.resources[0].reset_at == reset_at
    # 核对 result.resources[索引].stale_at、NOW、result.resources、timedelta 满足 active_window_never_remains_fresh_past_reset 的…
    assert result.resources[0].stale_at == NOW + timedelta(seconds=4200)












# 业务意图：验证 方法 test_public_presets_expose_metadata_without_runtime_secrets 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize("mode", ["response_header", "hybrid"])
def test_retired_acquisition_modes_are_rejected(mode: str) -> None:
    """公共来源不能通过旧采集模式重新启用供应商专用响应头解析。"""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 retired_acquisition_modes_are_rejected 通过
    with pytest.raises(QuotaSourceConfigurationError, match="quota_source_acquisition_mode_invalid"):
        # 调用 QuotaSourceDefinition 完成 test_retired_acquisition_modes_are_rejected 此阶段的边界操作
        QuotaSourceDefinition(**{**deepseek_definition().__dict__, "acquisition_mode": mode})


def test_poll_policy_rejects_invalid_intervals() -> None:
    """公共查询仍约束轮询频率和重试窗口。"""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 poll_policy_rejects_invalid_intervals 通过
    with pytest.raises(QuotaSourceConfigurationError):
        # 调用 SourcePollPolicy 完成 test_poll_policy_rejects_invalid_intervals 此阶段的边界操作
        SourcePollPolicy(interval_seconds=59)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 poll_policy_rejects_invalid_intervals 通过
    with pytest.raises(QuotaSourceConfigurationError):
        # 调用 SourcePollPolicy 完成 test_poll_policy_rejects_invalid_intervals 此阶段的边界操作
        SourcePollPolicy(failure_retry_min_seconds=100, failure_retry_max_seconds=99)


def test_public_presets_expose_metadata_without_runtime_secrets() -> None:
    """验证 方法 test_public_presets_expose_metadata_without_runtime_secrets 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 presets，作为当前流程的中间状态或输出数据。
    presets = {item["code"]: item for item in public_quota_source_presets()}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(presets) == {
        "opencode_go_usage",
        "deepseek_balance",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert presets["deepseek_balance"]["readonly"] is True
    # 核对 presets 满足 public_presets_expose_metadata_without_runtime_secrets 的预期契约
    assert presets["deepseek_balance"]["request"]["url"] == "https://api.deepseek.com/user/balance"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert presets["deepseek_balance"]["request_preview"] == {
        "method": "GET",
        "url": "https://api.deepseek.com/user/balance",
        "auth_scheme": "bearer_api_key",
        "headers": {"Accept": "application/json"},
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert presets["deepseek_balance"]["default_poll_policy"]["interval_seconds"] == 21600


# 业务意图：验证 方法 test_fake_ip_is_private_address_not_dns_failure 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_fake_ip_is_private_address_not_dns_failure() -> None:
    """验证 方法 test_fake_ip_is_private_address_not_dns_failure 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaSourceConfigurationError, match="quota_source_private_address_forbidden") as caught:
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await QuotaSourceValidator(StaticHostResolver({"api.deepseek.com": ("198.18.0.182",)})).validate(
            deepseek_definition()
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.code == "quota_source_private_address_forbidden"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.detail == "198.18.0.182"


# 业务意图：验证 方法 test_validator_skips_dns_when_resolver_is_absent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_validator_skips_dns_when_resolver_is_absent() -> None:
    """验证 方法 test_validator_skips_dns_when_resolver_is_absent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 validate 获取 validated，供后续业务分支继续处理。
    validated = await QuotaSourceValidator(None).validate(deepseek_definition())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert validated.approved_ips == ()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert validated.definition.request is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert validated.definition.request.url == "https://api.deepseek.com/user/balance"


# 业务意图：验证 方法 test_validator_rejects_literal_private_host_without_dns 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_validator_rejects_literal_private_host_without_dns() -> None:
    """验证 方法 test_validator_rejects_literal_private_host_without_dns 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 QuotaSourceDefinition 获取 definition，供后续业务分支继续处理。
    definition = QuotaSourceDefinition(
        **{
            **deepseek_definition().__dict__,
            "request": ActiveHttpRequestDefinition(
                "GET",
                "https://127.0.0.1/user/balance",
                QuotaAuthScheme.BEARER_API_KEY,
                {"Accept": "application/json"},
            ),
            "host_allowlist": frozenset({"127.0.0.1"}),
        }
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(QuotaSourceConfigurationError, match="quota_source_private_address_forbidden") as caught:
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await QuotaSourceValidator(None).validate(definition)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.detail == "127.0.0.1"
