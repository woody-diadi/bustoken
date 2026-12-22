"""Verify protocol digest compatibility without weakening financial snapshots."""

# Protocol payloads are tested independently of HTTP, databases and upstream services.
from collections.abc import Callable

# 装配 Decimal 依赖，使 test_gateway_payload_hash 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 test_gateway_payload_hash 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_gateway_payload_hash 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import canonical_digest, safe_snapshot

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError, GatewayOrchestrator

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    GatewayStateMachine,
    outbound_payload_hash,
    request_payload_hash,
)

# Reuse immutable valuation fixtures while executing the real orchestration and state machine.
from test.unit.test_gateway_state_machine import _admission, _admitted, _evidence


# Both persisted request identity and upstream retry identity must accept the same JSON values.
@pytest.mark.parametrize("digest", [request_payload_hash, outbound_payload_hash])
def test_protocol_digest_accepts_finite_floats_without_mutation(digest: Callable[..., str]) -> None:
    """Preserve finite numeric values, nested values and caller ownership."""
    # Real inference parameters and nested values must remain numbers after hashing.
    body = {"model": "audit", "temperature": 0.7, "top_p": 0.9, "metadata": {"values": [-0.25, 1e-20, 1e100]}}
    # 保留 result 的实际执行结果，供 protocol_digest_accepts_finite_floats_without_mutation 核对行为
    result = digest(body)
    # 核对 len、result 满足 protocol_digest_accepts_finite_floats_without_mutation 的预期契约
    assert len(result) == 64
    # 核对 result、digest、dict、reversed、list 满足 protocol_digest_accepts_finite_floats_without_mutation 的预期契约
    assert digest(dict(reversed(list(body.items())))) == result
    # 核对 isinstance、float、body 满足 protocol_digest_accepts_finite_floats_without_mutation 的预期契约
    assert body["temperature"] == 0.7 and isinstance(body["temperature"], float)
    # 核对 body 满足 protocol_digest_accepts_finite_floats_without_mutation 的预期契约
    assert body["metadata"] == {"values": [-0.25, 1e-20, 1e100]}


# Golden digests protect stored identities even if another canonical encoder changes later.
def test_existing_protocol_digest_bytes_remain_compatible() -> None:
    """Keep the current request digest and version-one outbound wrapper unchanged."""
    # These values were captured from the committed implementation before the fix.
    body = {"model": "audit", "messages": [{"role": "user", "content": "hello"}]}
    # 核对 request_payload_hash、body 满足 existing_protocol_digest_bytes_remain_compatible 的预期契约
    assert request_payload_hash(body) == "ee7fcdf99182641ce09f8b6bd7229074e1e454b4655643a4bcac16b24851a24c"
    # 核对 outbound_payload_hash、body 满足 existing_protocol_digest_bytes_remain_compatible 的预期契约
    assert outbound_payload_hash(body) == "674d4f0aee70ff971411432226fb6094fd41578914f9121a78a5041dde0f2459"


# Compatibility includes Unicode, empty structures and exact integer/null/boolean representations.
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"model": "模型", "messages": [{"role": "user", "content": "你好🙂"}]},
        {"model": "audit", "max_tokens": 2**63 - 1, "stream": False, "stop": None},
        {"z": [], "a": {"c": True, "b": [0, -2, "1", None]}},
    ],
)
def test_legacy_json_matches_accounting_digest(body: dict[str, Any]) -> None:
    """Retain old idempotency behavior for previously accepted native JSON."""
    # Only native JSON is compared; Decimal/datetime remain financial snapshot types.
    assert request_payload_hash(body) == canonical_digest(body)
    # 核对 outbound_payload_hash、body、canonical_digest 满足 legacy_json_matches_accounting_digest 的预期契约
    assert outbound_payload_hash(body) == canonical_digest({"outbound": body, "version": 1})


# Stringifying numbers would alias distinct payloads and undermine idempotency conflicts.
@pytest.mark.parametrize("digest", [request_payload_hash, outbound_payload_hash])
def test_protocol_digest_distinguishes_values_and_json_types(digest: Callable[..., str]) -> None:
    """Keep changed parameters, strings, booleans, null and missing fields distinct."""
    # A retry is identical only when the typed JSON payload is unchanged.
    bodies = [{"value": value} for value in (0.7, 0.9, "0.7", 0, False, None)] + [{}]
    # 核对 len、bodies、digest、body 满足 protocol_digest_distinguishes_values_and_json_types 的预期契约
    assert len({digest(body) for body in bodies}) == len(bodies)


# Non-finite numbers can occur through Python's permissive JSON decoder at any nesting level.
@pytest.mark.parametrize("digest", [request_payload_hash, outbound_payload_hash])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_protocol_digest_rejects_nonfinite_values(digest: Callable[..., str], value: float) -> None:
    """Reject NaN and both infinities without reflecting payload keys or contents."""
    # The dynamic key is intentionally sensitive-looking and must not appear in the error.
    with pytest.raises(ValueError, match="finite") as caught:
        # 调用 digest 完成 test_protocol_digest_rejects_nonfinite_values 此阶段的边界操作
        digest({"private-marker": {"values": [value]}})
    # 核对 str、caught.value 满足 protocol_digest_rejects_nonfinite_values 的预期契约
    assert "private-marker" not in str(caught.value)


# A protocol digest must not silently coerce Python-only objects or non-string object keys.
@pytest.mark.parametrize("digest", [request_payload_hash, outbound_payload_hash])
@pytest.mark.parametrize("value", [Decimal("0.7"), b"bytes", (1, 2), {1: "non-string key"}, "\ud800"])
def test_protocol_digest_rejects_non_json_values(digest: Callable[..., str], value: Any) -> None:
    """Keep digest input limited to valid UTF-8 JSON rather than default=str coercion."""
    # Rejection occurs before serialization can alias unsupported types to valid strings.
    with pytest.raises(ValueError):
        # 调用 digest 完成 test_protocol_digest_rejects_non_json_values 此阶段的边界操作
        digest({"value": value})


# The outbound version envelope is internal metadata, not an extra client-controlled nesting level.
@pytest.mark.parametrize("digest", [request_payload_hash, outbound_payload_hash])
def test_protocol_nesting_budget_and_cycles(digest: Callable[..., str]) -> None:
    """Bound recursion consistently for incoming and outgoing protocol bodies."""
    # The leaf is exactly twelve levels below the client body root.
    body: dict[str, Any] = {"value": None}
    # 逐轮处理 range，使 test_protocol_nesting_budget_and_cycles 按声明的范围推进
    for _ in range(11):
        # 为 protocol_nesting_budget_and_cycles 准备 body 场景数据
        body = {"nested": body}
    # 核对 len、digest、body 满足 protocol_nesting_budget_and_cycles 的预期契约
    assert len(digest(body)) == 64
    # One additional client level and cyclic in-memory objects must fail predictably.
    with pytest.raises(ValueError, match="nesting"):
        # 调用 digest 完成 test_protocol_nesting_budget_and_cycles 此阶段的边界操作
        digest({"nested": body})
    # 为 protocol_nesting_budget_and_cycles 准备 cycle 场景数据
    cycle: dict[str, Any] = {}
    # 为 protocol_nesting_budget_and_cycles 准备 cycle['loop'] 场景数据
    cycle["loop"] = cycle
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 protocol_nesting_budget_and_cycles 通过
    with pytest.raises(ValueError, match="nesting"):
        # 调用 digest 完成 test_protocol_nesting_budget_and_cycles 此阶段的边界操作
        digest(cycle)


def test_protocol_keys_are_not_financial_snapshot_fields() -> None:
    """Hash arbitrary protocol object keys without relaxing persisted snapshot privacy."""
    # Model tool schemas may legitimately describe a field named password; only its digest is produced.
    body = {"tools": [{"parameters": {"properties": {"password": {"type": "string"}}}}]}
    # 核对 len、request_payload_hash、body 满足 protocol_keys_are_not_financial_snapshot_fields 的预期契约
    assert len(request_payload_hash(body)) == 64
    # Financial snapshots still reject both binary floats and sensitive key names.
    with pytest.raises(ValueError, match="binary float"):
        # 调用 canonical_digest 完成 test_protocol_keys_are_not_financial_snapshot_fields 此阶段的边界操作
        canonical_digest({"amount": 0.7})
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 protocol_keys_are_not_financial_snapshot_fields 通过
    with pytest.raises(ValueError, match="binary float"):
        # 调用 safe_snapshot 完成 test_protocol_keys_are_not_financial_snapshot_fields 此阶段的边界操作
        safe_snapshot({"amount": 0.7}, field_name="invoice")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 protocol_keys_are_not_financial_snapshot_fields 通过
    with pytest.raises(ValueError, match="sensitive key"):
        # 调用 safe_snapshot 完成 test_protocol_keys_are_not_financial_snapshot_fields 此阶段的边界操作
        safe_snapshot({"password": "sample"}, field_name="invoice")


async def test_finite_parameters_replay_once_and_changed_parameters_conflict() -> None:
    """Replay finite-parameter requests without a second upstream call or identity collision."""
    # Financial persistence and the upstream are in-memory ports; orchestration/digests remain production code.
    lifecycle = FakeGatewayLifecycle()
    # 为 finite_parameters_replay_once_and_changed_parameters_conflict 准备 upstream 场景数据
    upstream = FakeUpstream()
    # 保留 upstream.dispatch_result 的实际执行结果，供 finite_parameters_replay_once_and_changed_parameters_conflict 核对行为
    upstream.dispatch_result = _evidence()
    # 为 finite_parameters_replay_once_and_changed_parameters_conflict 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream)

    async def admit(**kwargs: Any):
        """Bind the actual typed request body to its requested idempotency key."""
        # Build the same frozen valuation fixture while hashing each new client payload.
        return _admitted(_admission(key=kwargs["idempotency_key"], body=kwargs["body"]), kwargs["body"])

    # A successful retry keeps the original body/key and must reuse the saved response.
    gateway = GatewayOrchestrator({"gateway_admission": admit, "gateway_state_machine": machine})
    # 为 finite_parameters_replay_once_and_changed_parameters_conflict 准备 body 场景数据
    body = {"model": "gpt-5", "temperature": 0.7, "top_p": 0.9}
    # 为 finite_parameters_replay_once_and_changed_parameters_conflict 准备 kwargs 场景数据
    kwargs = {
        "raw_key": "test-key",
        "protocol": "openai_chat",
        "idempotency_key": "finite-replay",
        "client_ip": "127.0.0.1",
    }
    # 为 finite_parameters_replay_once_and_changed_parameters_conflict 准备 first 场景数据
    first = await gateway.handle_non_stream(body=body, **kwargs)
    # 为 finite_parameters_replay_once_and_changed_parameters_conflict 准备 replay 场景数据
    replay = await gateway.handle_non_stream(body=dict(reversed(list(body.items()))), **kwargs)
    # 核对 first.data、replay.data 满足 finite_parameters_replay_once_and_changed_parameters_conflict 的预期契约
    assert first.data == replay.data
    # 核对 len、upstream.dispatch_calls 满足 finite_parameters_replay_once_and_changed_parameters_conflict 的预期契约
    assert len(upstream.dispatch_calls) == 1
    # 核对 upstream.dispatch_commands[索引].outbound_body、upstream.dispatch_c… 满足 finite_parameters_replay_once_and_changed…
    assert upstream.dispatch_commands[0].outbound_body["temperature"] == 0.7
    # Both a numeric change and a type change conflict under the original key.
    for temperature in (0.9, "0.7"):
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 finite_parameters_replay_once_and_changed_parameters_conflict 通过
        with pytest.raises(GatewayError, match="idempotency_payload_conflict"):
            # 等待 gateway.handle_non_stream 完成 test_finite_parameters_replay_once_and_changed_parameters_conflict 此阶段的边界…
            await gateway.handle_non_stream(body={**body, "temperature": temperature}, **kwargs)
    # 核对 len、lifecycle.requests、upstream.dispatch_calls 满足 finite_parameters_replay_once_and_changed_parameters_conflic…
    assert len(lifecycle.requests) == len(upstream.dispatch_calls) == 1
