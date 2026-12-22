"""Count repeated field preparation and snapshot copies without performance timing."""

# Synthetic response evidence exercises the real cleanup, serialization and digest paths.
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 test_content_safety_evidence_fields 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 dataclass 依赖，使 test_content_safety_evidence_fields 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 gc 依赖，使 test_content_safety_evidence_fields 使用标准接口完成其职责
import gc

# 装配 hashlib 依赖，使 test_content_safety_evidence_fields 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_content_safety_evidence_fields 使用标准接口完成其职责
import json

# 装配 re 依赖，使 test_content_safety_evidence_fields 使用标准接口完成其职责
import re

# 装配 sys 依赖，使 test_content_safety_evidence_fields 使用标准接口完成其职责
import sys

# 装配 FrameType, SimpleNamespace 依赖，使 test_content_safety_evidence_fields 使用标准接口完成其职责
from types import FrameType, SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_evidence_fields 使用标准接口完成其职责
from typing import Any

# 装配 weakref 依赖，使 test_content_safety_evidence_fields 使用标准接口完成其职责
import weakref

# 装配 pytest 依赖，使 test_content_safety_evidence_fields 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_evidence as evidence

# 复用真实实现 test.unit.test_content_safety_evidence_redaction_order，避免在本模块复制其规则
from test.unit.test_content_safety_evidence_redaction_order import SECRETS, decision_body


@dataclass
class EvidenceWork:
    """Keep counts only so instrumentation cannot extend the lifetime of private data."""

    # Encoding counts are restricted to the final snapshot, separate from string repair.
    normalizations: int = 0
    # 为 content_safety_evidence_fields 准备 snapshot_encodes 场景数据
    snapshot_encodes: int = 0
    # 为 content_safety_evidence_fields 准备 snapshot_decodes 场景数据
    snapshot_decodes: int = 0
    # 为 content_safety_evidence_fields 准备 preview_bytes 场景数据
    preview_bytes: int = 0


@contextmanager
def evidence_work() -> Iterator[EvidenceWork]:
    """Observe actual regex and builtin calls without replacing their implementations."""
    # Match production frames so test assertions and fixture construction are excluded.
    counts = EvidenceWork()
    # 为 evidence_work 准备 snapshot_code 场景数据
    snapshot_code = evidence._response_snapshot.__code__
    # 为 evidence_work 准备 source 场景数据
    source = evidence._redact_value.__code__.co_filename
    # 为 evidence_work 准备 sub_code 场景数据
    sub_code = re.sub.__code__
    # 为 evidence_work 准备 previous 场景数据
    previous = sys.getprofile()

    def observe(frame: FrameType, event: str, call: Any) -> None:
        """Accumulate operations, retaining neither frame objects nor response values."""
        # 依据 event、frame.f_code、sub_code 区分处理路径，保证 observe 只执行适用分支
        if event == "call" and frame.f_code is sub_code:
            # Credential-field normalization is the only re.sub in this production module.
            if frame.f_back is not None and frame.f_back.f_code.co_filename == source:
                # 推进 counts.normalizations 的累计状态，让后续判定包含本轮处理结果
                counts.normalizations += 1
        # 依据 event、frame.f_code、snapshot_code 区分处理路径，保证 observe 只执行适用分支
        elif event == "c_call" and frame.f_code is snapshot_code:
            # The preview's bytes slice can be measured at its original decode call.
            name = getattr(call, "__name__", None)
            # 为 observe 准备 owner 场景数据
            owner = getattr(call, "__self__", None)
            # 依据 name、isinstance、owner、str 区分处理路径，保证 observe 只执行适用分支
            if name == "encode" and isinstance(owner, str):
                # 推进 counts.snapshot_encodes 的累计状态，让后续判定包含本轮处理结果
                counts.snapshot_encodes += 1
            # 依据 name、isinstance、owner、bytes 区分处理路径，保证 observe 只执行适用分支
            elif name == "decode" and isinstance(owner, bytes):
                # 推进 counts.snapshot_decodes 的累计状态，让后续判定包含本轮处理结果
                counts.snapshot_decodes += 1
                # 推进 counts.preview_bytes 的累计状态，让后续判定包含本轮处理结果
                counts.preview_bytes += len(owner)

    # Restore profiler state even if cleanup rejects an unsupported custom object.
    sys.setprofile(observe)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 counts
        yield counts
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 sys.setprofile 完成 evidence_work 此阶段的边界操作
        sys.setprofile(previous)


@pytest.mark.parametrize("nested_json", [False, True], ids=["cloud", "local"])
def test_repeated_response_fields_normalize_once(nested_json: bool) -> None:
    """Shared schema keys reuse preparation, while every response value is redacted."""
    # Repeated reason/category keys have different values and must not reuse cleaned values.
    body = decision_body(128, "allow")
    # 为 repeated_response_fields_normalize_once 准备 expected 场景数据
    expected = decision_body(128, "allow", sanitized=True)
    # 为 repeated_response_fields_normalize_once 准备 value 场景数据
    value: Any = {"response": json.dumps(body)} if nested_json else body
    # 为 repeated_response_fields_normalize_once 准备 cleaned 场景数据
    cleaned: Any = {"response": json.dumps(expected)} if nested_json else expected
    # 把资源使用限定在 evidence_work() 内，退出时交还上下文管理器收尾
    with evidence_work() as counts:
        # 保留 result 的实际执行结果，供 repeated_response_fields_normalize_once 核对行为
        result = evidence._redact(value, list(SECRETS))
    # 核对 result、cleaned 满足 repeated_response_fields_normalize_once 的预期契约
    assert result == cleaned
    # 核对 counts.normalizations、nested_json 满足 repeated_response_fields_normalize_once 的预期契约
    assert counts.normalizations == (5 if nested_json else 4)
    # 核对 body、decision_body 满足 repeated_response_fields_normalize_once 的预期契约
    assert body == decision_body(128, "allow")


@pytest.mark.parametrize("offset", [-1, 0, 1], ids=["below", "exact", "over"])
def test_ascii_snapshot_skips_unneeded_byte_buffers(offset: int) -> None:
    """ASCII limits and fingerprints are identical without redundant encoding/preview decoding."""
    # JSON quotes count toward the same 16 KiB byte budget as the original implementation.
    value = "x" * (evidence.MAX_RESPONSE_BYTES - 2 + offset)
    # 为 ascii_snapshot_skips_unneeded_byte_buffers 准备 serialized 场景数据
    serialized = '"' + value + '"'
    # 把资源使用限定在 evidence_work() 内，退出时交还上下文管理器收尾
    with evidence_work() as counts:
        # 保留 result 的实际执行结果，供 ascii_snapshot_skips_unneeded_byte_buffers 核对行为
        result = evidence._response_snapshot(value, [])
    # 依据 offset 区分处理路径，保证 test_ascii_snapshot_skips_unneeded_byte_buffers 只执行适用分支
    if offset <= 0:
        # 核对 result、value 满足 ascii_snapshot_skips_unneeded_byte_buffers 的预期契约
        assert result == {"truncated": False, "data": value}
        # 核对 counts.snapshot_encodes 满足 ascii_snapshot_skips_unneeded_byte_buffers 的预期契约
        assert counts.snapshot_encodes == 0
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 result、len、serialized、hashlib.sha256(…).hexdigest、evidence.MAX_R… 满足 ascii_snapshot_skips_unneeded_byte_bu…
        assert result == {
            "truncated": True,
            "sanitized_bytes": len(serialized),
            "sha256": hashlib.sha256(serialized.encode()).hexdigest(),
            "preview": serialized[: evidence.MAX_RESPONSE_BYTES],
        }
        # 核对 counts.snapshot_encodes 满足 ascii_snapshot_skips_unneeded_byte_buffers 的预期契约
        assert counts.snapshot_encodes == 1
    # 核对 counts.snapshot_decodes、counts.preview_bytes 满足 ascii_snapshot_skips_unneeded_byte_buffers 的预期契约
    assert counts.snapshot_decodes == counts.preview_bytes == 0


@pytest.mark.parametrize("value", ['\u0000\t\n\r"\\', "[maximum depth exceeded]", {"secret": "private"}, 123, []])
def test_ascii_fast_path_keeps_escaping_depth_marker_and_secret_fields(value: Any) -> None:
    """A byte-free size check follows full serialization and credential cleanup."""
    # Build the original byte-based result independently, including JSON escaping overhead.
    cleaned = evidence._redact(value, [])
    # 为 ascii_fast_path_keeps_escaping_depth_marker_and_secret_fields 准备 encoded 场景数据
    encoded = json.dumps(cleaned, ensure_ascii=False, separators=(",", ":")).encode("utf-8", errors="replace")
    # 把资源使用限定在 evidence_work() 内，退出时交还上下文管理器收尾
    with evidence_work() as counts:
        # 保留 result 的实际执行结果，供 ascii_fast_path_keeps_escaping_depth_marker_and_secret_fields 核对行为
        result = evidence._response_snapshot(value, [])
    # 核对 result、cleaned、encoded 满足 ascii_fast_path_keeps_escaping_depth_marker_and_secret_fields 的预期契约
    assert result == {"truncated": b"[maximum depth exceeded]" in encoded, "data": cleaned}
    # 核对 counts.snapshot_encodes、counts.snapshot_decodes 满足 ascii_fast_path_keeps_escaping_depth_marker_and_secret_fiel…
    assert counts.snapshot_encodes == counts.snapshot_decodes == 0


@pytest.mark.parametrize(
    "value",
    ["中文", "🙂", "a\ud800b", "中" * 6000, "🙂" * 5000],
    ids=["chinese", "emoji", "surrogate", "long-chinese", "long-emoji"],
)
def test_non_ascii_snapshot_keeps_byte_budget_and_partial_codepoint_preview(value: str) -> None:
    """Non-ASCII output retains UTF-8 sizing, repaired surrogates and incomplete-tail handling."""
    # Surrogate repair may produce ASCII; classify the serialized result after cleanup.
    cleaned = value.encode("utf-8", errors="replace").decode("utf-8")
    # 生成 serialized 的传输或持久化表示，保持边界上的数据形状明确
    serialized = json.dumps(cleaned, ensure_ascii=False, separators=(",", ":"))
    # 为 non_ascii_snapshot_keeps_byte_budget_and_partial_codepoint_preview 准备 encoded 场景数据
    encoded = serialized.encode("utf-8", errors="replace")
    # 为 non_ascii_snapshot_keeps_byte_budget_and_partial_codepoint_preview 准备 expected 场景数据
    expected = (
        {"truncated": False, "data": cleaned}
        if len(encoded) <= evidence.MAX_RESPONSE_BYTES
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {
            "truncated": True,
            "sanitized_bytes": len(encoded),
            "sha256": hashlib.sha256(encoded).hexdigest(),
            "preview": encoded[: evidence.MAX_RESPONSE_BYTES].decode("utf-8", errors="ignore"),
        }
    )
    # 把资源使用限定在 evidence_work() 内，退出时交还上下文管理器收尾
    with evidence_work() as counts:
        # 核对 expected、evidence._response_snapshot、value 满足 non_ascii_snapshot_keeps_byte_budget_and_partial_codepoint_p…
        assert evidence._response_snapshot(value, []) == expected
    # 核对 counts.snapshot_encodes、int、evidence.MAX_RESPONSE_BYTES、serializ… 满足 non_ascii_snapshot_keeps_byte_budget_and_…
    assert counts.snapshot_encodes == int(not serialized.isascii() or len(encoded) > evidence.MAX_RESPONSE_BYTES)
    # 核对 counts.snapshot_decodes、int、evidence.MAX_RESPONSE_BYTES、len、enco… 满足 non_ascii_snapshot_keeps_byte_budget_and_…
    assert counts.snapshot_decodes == int(len(encoded) > evidence.MAX_RESPONSE_BYTES and not serialized.isascii())


@pytest.mark.parametrize("source", ["cloud", "local_llm"])
def test_complete_capture_keeps_decision_identity_and_credentials(source: str) -> None:
    """The optimization is used by complete successful and rejected detection evidence."""
    # Both sources retain current identity and separate sanitized decision/response snapshots.
    result = evidence.DetectionEvidence()
    # 为 complete_capture_keeps_decision_identity_and_credentials 准备 body 场景数据
    body = decision_body(128, "block")
    # 保留 response 的实际执行结果，供 complete_capture_keeps_decision_identity_and_credentials 核对行为
    response = body if source == "cloud" else json.dumps(body)
    # 把资源使用限定在 evidence_work(), result.capture(source, SimpleNamespace(active_ver… 内，退出时交还上下文管理器收尾
    with (
        evidence_work() as counts,
        result.capture(source, SimpleNamespace(active_version=7), {"provider_id": 12}) as attempt,
    ):
        # 通过 attempt.secrets.extend 维护 test_complete_capture_keeps_decision_identity_and_credentials 的阶段集合，使后续成员处理基于最新状态
        attempt.secrets.extend(SECRETS)
        # 为 complete_capture_keeps_decision_identity_and_credentials 准备 attempt.decision 场景数据
        attempt.decision = {"decision": "block", "sensitive": True, "severity": "high"}
        # 保留 attempt.response 的实际执行结果，供 complete_capture_keeps_decision_identity_and_credentials 核对行为
        attempt.response = response
        # 为 complete_capture_keeps_decision_identity_and_credentials 准备 attempt.http_status 场景数据
        attempt.http_status = 200
    # 为 complete_capture_keeps_decision_identity_and_credentials 准备 saved 场景数据
    saved = result.attempts[0]
    # 核对 source、saved 满足 complete_capture_keeps_decision_identity_and_credentials 的预期契约
    assert saved["source"] == source and saved["policy_version"] == 7 and saved["provider_id"] == 12
    # 核对 saved 满足 complete_capture_keeps_decision_identity_and_credentials 的预期契约
    assert saved["result"] == {"decision": "block", "sensitive": True, "severity": "high"}
    # 核对 saved、evidence._response_snapshot、response、list、SECRETS 满足 complete_capture_keeps_decision_identity_and_creden…
    assert saved["response"] == evidence._response_snapshot(response, list(SECRETS))
    # 核对 any、secret、SECRETS、json.dumps、saved 满足 complete_capture_keeps_decision_identity_and_credentials 的预期契约
    assert not any(secret and secret in json.dumps(saved) for secret in SECRETS)
    # 核对 counts.normalizations 满足 complete_capture_keeps_decision_identity_and_credentials 的预期契约
    assert counts.normalizations == 10
    # 核对 counts.snapshot_encodes、counts.snapshot_decodes 满足 complete_capture_keeps_decision_identity_and_credentials 的预…
    assert counts.snapshot_encodes == counts.snapshot_decodes == 0


@pytest.mark.parametrize("count", [0, 127, 128, 129])
def test_key_reuse_is_bounded_without_skipping_extra_fields(count: int) -> None:
    """Excess field names still normalize on every occurrence instead of being dropped."""
    # Two occurrences expose whether over-budget names incorrectly bypass validation.
    row = {f"field-{index}": index for index in range(count)}
    # 为 key_reuse_is_bounded_without_skipping_extra_fields 准备 state 场景数据
    state = evidence._RedactionState([])
    # 把资源使用限定在 evidence_work() 内，退出时交还上下文管理器收尾
    with evidence_work() as work:
        # 保留 result 的实际执行结果，供 key_reuse_is_bounded_without_skipping_extra_fields 核对行为
        result = evidence._redact_value([row, row], state, depth=0)
    # 核对 result、row 满足 key_reuse_is_bounded_without_skipping_extra_fields 的预期契约
    assert result == [row, row] and result[0] is not row and result[1] is not row
    # 核对 work.normalizations、min、count、max 满足 key_reuse_is_bounded_without_skipping_extra_fields 的预期契约
    assert work.normalizations == min(count, 128) + 2 * max(0, count - 128)
    # 核对 len、min、count、state.normalized_keys 满足 key_reuse_is_bounded_without_skipping_extra_fields 的预期契约
    assert len(state.normalized_keys or {}) == min(count, 128)
    # 核对 count、state.normalized_keys 满足 key_reuse_is_bounded_without_skipping_extra_fields 的预期契约
    assert state.normalized_keys is None if count == 0 else state.normalized_keys is not None


@pytest.mark.parametrize("length", [127, 128, 129])
def test_key_length_bound_preserves_credential_matching(length: int) -> None:
    """A long credential key is fully recognized even when it cannot enter reuse."""
    # Punctuation disappears during normalization but still counts toward admission.
    key = "Authorization" + "-" * (length - len("Authorization"))
    # 为 key_length_bound_preserves_credential_matching 准备 state 场景数据
    state = evidence._RedactionState([])
    # 把资源使用限定在 evidence_work() 内，退出时交还上下文管理器收尾
    with evidence_work() as work:
        # 保留 result 的实际执行结果，供 key_length_bound_preserves_credential_matching 核对行为
        result = evidence._redact_value([{key: "private"}, {key: "private"}], state, depth=0)
    # 核对 result、key 满足 key_length_bound_preserves_credential_matching 的预期契约
    assert result == [{key: "[REDACTED]"}, {key: "[REDACTED]"}]
    # 核对 work.normalizations、length 满足 key_length_bound_preserves_credential_matching 的预期契约
    assert work.normalizations == (1 if length <= 128 else 2)
    # 核对 len、int、state.normalized_keys、length 满足 key_length_bound_preserves_credential_matching 的预期契约
    assert len(state.normalized_keys or {}) == int(length <= 128)


@pytest.mark.parametrize(
    "key,secret",
    [("Authorİzatİon", True), ("X_API-Key", True), ("Ｐassword", False), ("", False), ("123-_", False)],
)
def test_normalization_keeps_unicode_case_and_empty_results(key: str, secret: bool) -> None:
    """Unicode lowercasing and removing non-ASCII letters retain their original order."""
    # An empty normalized name must count as a cache hit, while membership remains exact.
    expected = "[REDACTED]" if secret else "value"
    # 把资源使用限定在 evidence_work() 内，退出时交还上下文管理器收尾
    with evidence_work() as work:
        # 核对 evidence._redact、key、expected 满足 normalization_keeps_unicode_case_and_empty_results 的预期契约
        assert evidence._redact([{key: "value"}, {key: "value"}], []) == [{key: expected}, {key: expected}]
    # 核对 work.normalizations 满足 normalization_keeps_unicode_case_and_empty_results 的预期契约
    assert work.normalizations == 1


@pytest.mark.parametrize("failure", [False, True], ids=["conversion", "conversion-error"])
def test_custom_keys_keep_both_original_conversions(failure: bool) -> None:
    """Custom conversion can differ between display and credential classification."""
    # A cache keyed by str(key) would change these observable conversion calls.
    calls = 0

    class CustomKey:
        """Expose conversion order without containing real private material."""

        def __str__(self) -> str:
            """Return a display name first and a sensitive field name second."""
            # 复用并允许修改外层函数的状态 calls
            nonlocal calls
            # 推进 calls 的累计状态，让后续判定包含本轮处理结果
            calls += 1
            # 依据 calls 区分处理路径，保证 __str__ 只执行适用分支
            if calls % 2 == 0:
                # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
                if failure:
                    # 终止 __str__ 此条失败路径，将异常交给调用方决定后续处理
                    raise ValueError("synthetic key failure")
                # 将 此分支约定的值 交还调用方，作为 __str__ 的处理结果
                return "Authorization"
            # 将 此分支约定的值 交还调用方，作为 __str__ 的处理结果
            return "display"

    # Each appearance is converted twice; custom objects never enter the ordinary-key cache.
    row = {CustomKey(): "private"}
    # 依据 failure 区分处理路径，保证 test_custom_keys_keep_both_original_conversions 只执行适用分支
    if failure:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 custom_keys_keep_both_original_conversions 通过
        with pytest.raises(ValueError, match="synthetic key failure"):
            # 调用 evidence._redact 完成 test_custom_keys_keep_both_original_conversions 此阶段的边界操作
            evidence._redact(row, [])
        # 核对 calls 满足 custom_keys_keep_both_original_conversions 的预期契约
        assert calls == 2
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 evidence._redact、row 满足 custom_keys_keep_both_original_conversions 的预期契约
        assert evidence._redact([row, row], []) == [{"display": "[REDACTED]"}] * 2
        # 核对 calls 满足 custom_keys_keep_both_original_conversions 的预期契约
        assert calls == 4


def test_cached_normalization_does_not_cache_credential_membership(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only stable normalization is reused; the current sensitive-field set is still checked."""
    # Altering membership cannot expose a field merely because its name was seen earlier.
    state = evidence._RedactionState([])
    # 核对 evidence._redact_value、state 满足 cached_normalization_does_not_cache_credential_membership 的预期契约
    assert evidence._redact_value({"custom": "private"}, state, depth=0) == {"custom": "private"}
    # 为 cached_normalization_does_not_cache_credential_membership 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(evidence, "SECRET_FIELDS", evidence.SECRET_FIELDS | {"custom"})
    # 把资源使用限定在 evidence_work() 内，退出时交还上下文管理器收尾
    with evidence_work() as work:
        # 核对 evidence._redact_value、state 满足 cached_normalization_does_not_cache_credential_membership 的预期契约
        assert evidence._redact_value({"custom": "private"}, state, depth=0) == {"custom": "[REDACTED]"}
    # 核对 work.normalizations 满足 cached_normalization_does_not_cache_credential_membership 的预期契约
    assert work.normalizations == 0


@pytest.mark.parametrize("failure", [False, True], ids=["success", "failure"])
def test_private_key_state_is_released_without_cyclic_gc(monkeypatch: pytest.MonkeyPatch, failure: bool) -> None:
    """A prepared cache must not survive success or an exception during recursive cleanup."""
    # Weak references observe lifetime without keeping the private keys alive themselves.
    references: list[weakref.ReferenceType[Any]] = []

    class TrackedState(evidence._RedactionState):
        """Give the existing slotted state weak-reference support solely for observation."""

        def __init__(self, secrets: list[str]) -> None:
            """Record state construction without retaining a strong reference."""
            # 调用 super(…).__init__ 完成 __init__ 此阶段的边界操作
            super().__init__(secrets)
            # 通过 references.append 维护 __init__ 的阶段集合，使后续成员处理基于最新状态
            references.append(weakref.ref(self))

    class BrokenKey:
        """Raise only after an earlier key has populated the cache."""

        def __str__(self) -> str:
            """Abort traversal without copying private state into the error."""
            # 终止 __str__ 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("synthetic traversal failure")

    # 为 private_key_state_is_released_without_cyclic_gc 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(evidence, "_RedactionState", TrackedState)
    # 为 private_key_state_is_released_without_cyclic_gc 准备 value 场景数据
    value: Any = {"private-field-name": "value", **({BrokenKey(): "value"} if failure else {})}
    # 为 private_key_state_is_released_without_cyclic_gc 准备 was_enabled 场景数据
    was_enabled = gc.isenabled()
    # 调用 gc.disable 完成 test_private_key_state_is_released_without_cyclic_gc 此阶段的边界操作
    gc.disable()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Do not retain traceback objects: they intentionally retain active function frames.
        try:
            # 调用 evidence._redact 完成 test_private_key_state_is_released_without_cyclic_gc 此阶段的边界操作
            evidence._redact(value, [])
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ValueError:
            # 核对 failure 满足 private_key_state_is_released_without_cyclic_gc 的预期契约
            assert failure
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 failure 满足 private_key_state_is_released_without_cyclic_gc 的预期契约
            assert not failure
        # 核对 len、references 满足 private_key_state_is_released_without_cyclic_gc 的预期契约
        assert len(references) == 1 and references[0]() is None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Restore global GC state even when lifetime assertions fail.
        if was_enabled:
            # 调用 gc.enable 完成 test_private_key_state_is_released_without_cyclic_gc 此阶段的边界操作
            gc.enable()


def test_key_state_is_private_and_never_shared_across_calls() -> None:
    """Raw field names stay out of repr and fresh calls cannot reuse secret-bearing results."""
    # A caller may place a credential in a key as well as in a value.
    private = "synthetic-private-key"
    # 为 key_state_is_private_and_never_shared_across_calls 准备 state 场景数据
    state = evidence._RedactionState([private])
    # 核对 evidence._redact_value、state、private 满足 key_state_is_private_and_never_shared_across_calls 的预期契约
    assert evidence._redact_value({private: private}, state, depth=0) == {"[REDACTED]": "[REDACTED]"}
    # 核对 state.normalized_keys、private 满足 key_state_is_private_and_never_shared_across_calls 的预期契约
    assert state.normalized_keys is not None and private in state.normalized_keys
    # 核对 private、repr、state 满足 key_state_is_private_and_never_shared_across_calls 的预期契约
    assert private not in repr(state)
    # 核对 evidence._redact、private 满足 key_state_is_private_and_never_shared_across_calls 的预期契约
    assert evidence._redact({private: private}, []) == {private: private}
    # 核对 evidence._redact、private 满足 key_state_is_private_and_never_shared_across_calls 的预期契约
    assert evidence._redact({private: private}, [private]) == {"[REDACTED]": "[REDACTED]"}
