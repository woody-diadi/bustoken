"""证据清理的 ASCII 快路径省去编解码，保留凭据、Unicode 和快照字节语义。"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 调用计数只观察实际函数的 C 调用，不替换清理逻辑或保留正文和认证材料。
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 test_content_safety_evidence_ascii 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 deepcopy 依赖，使 test_content_safety_evidence_ascii 使用标准接口完成其职责
from copy import deepcopy

# 装配 dataclass 依赖，使 test_content_safety_evidence_ascii 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 hashlib 依赖，使 test_content_safety_evidence_ascii 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_content_safety_evidence_ascii 使用标准接口完成其职责
import json

# 装配 sys 依赖，使 test_content_safety_evidence_ascii 使用标准接口完成其职责
import sys

# 装配 FrameType, SimpleNamespace 依赖，使 test_content_safety_evidence_ascii 使用标准接口完成其职责
from types import FrameType, SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_evidence_ascii 使用标准接口完成其职责
from typing import Any

# 复用现有合成认证值与独立的期望结果，所有测试均为有限函数调用。
import pytest

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_evidence as evidence

# 复用真实实现 test.unit.test_content_safety_evidence_redaction_order，避免在本模块复制其规则
from test.unit.test_content_safety_evidence_redaction_order import SECRETS, decision_body

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import SECRET


@dataclass
class StringOperationCounts:
    """保存清理函数的操作次数，不保存字符串或临时缓冲。"""

    # 只统计 _redact_value 内的规范化；快照自身的序列化与编码由独立回归覆盖。
    encode: int = 0
    # 为 content_safety_evidence_ascii 准备 decode 场景数据
    decode: int = 0
    # 为 content_safety_evidence_ascii 准备 decoded_bytes 场景数据
    decoded_bytes: int = 0
    # 为 content_safety_evidence_ascii 准备 replace 场景数据
    replace: int = 0


@contextmanager
def string_operation_counts() -> Iterator[StringOperationCounts]:
    """观察真实编解码和凭据替换，退出后恢复原线程的 profiler。"""
    # 限定到生产函数的 code，排除 fixtures、JSON 与测试断言自身的调用。
    counts = StringOperationCounts()
    # 为 string_operation_counts 准备 code 场景数据
    code = evidence._redact_value.__code__
    # 为 string_operation_counts 准备 previous 场景数据
    previous = sys.getprofile()

    def observe(frame: FrameType, event: str, call: Any) -> None:
        """仅累加实际 C 方法调用，不改变返回值或异常。"""
        # 普通函数进入/退出和其他模块的调用不能计入本次优化。
        if event != "c_call" or frame.f_code is not code:
            # 在 observe 此路径结束处理，避免落入后续不适用的操作
            return
        # 临时方法引用只在当前回调内存在，计数器不持有响应字段。
        name = getattr(call, "__name__", None)
        # 为 observe 准备 owner 场景数据
        owner = getattr(call, "__self__", None)
        # 依据 name、isinstance、owner、str 区分处理路径，保证 observe 只执行适用分支
        if name == "encode" and isinstance(owner, str):
            # 推进 counts.encode 的累计状态，让后续判定包含本轮处理结果
            counts.encode += 1
        # 依据 name、isinstance、owner、bytes 区分处理路径，保证 observe 只执行适用分支
        elif name == "decode" and isinstance(owner, bytes):
            # 推进 counts.decode 的累计状态，让后续判定包含本轮处理结果
            counts.decode += 1
            # 推进 counts.decoded_bytes 的累计状态，让后续判定包含本轮处理结果
            counts.decoded_bytes += len(owner)
        # 依据 name、isinstance、owner、str 区分处理路径，保证 observe 只执行适用分支
        elif name == "replace" and isinstance(owner, str):
            # 推进 counts.replace 的累计状态，让后续判定包含本轮处理结果
            counts.replace += 1

    # 功能测试只用 profiler 做调用计数，不测耗时；所有退出路径都恢复线程状态。
    sys.setprofile(observe)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 counts
        yield counts
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 sys.setprofile 完成 string_operation_counts 此阶段的边界操作
        sys.setprofile(previous)


@pytest.mark.parametrize("nested_json", (False, True), ids=("cloud", "local"))
@pytest.mark.parametrize("mixed_unicode", (False, True), ids=("ascii", "mixed-unicode"))
def test_response_snapshot_skips_only_ascii_normalization(nested_json: bool, mixed_unicode: bool) -> None:
    """大量字段与嵌套 JSON 省去 ASCII 编解码，全部凭据替换和完整响应保留。"""
    # 每条明细含认证值，期望结果独立生成；中文字段仍走原 Unicode 修复路径。
    body = decision_body(128, "allow")
    # 为 response_snapshot_skips_only_ascii_normalization 准备 expected 场景数据
    expected = decision_body(128, "allow", sanitized=True)
    # 依据 mixed_unicode 区分处理路径，保证 test_response_snapshot_skips_only_ascii_normalization 只执行适用分支
    if mixed_unicode:
        # 为 response_snapshot_skips_only_ascii_normalization 准备 body['reason'] 场景数据
        body["reason"] = f"审核结果 {SECRET}"
        # 为 response_snapshot_skips_only_ascii_normalization 准备 expected['reason'] 场景数据
        expected["reason"] = "审核结果 [REDACTED]"
    # 为 response_snapshot_skips_only_ascii_normalization 准备 value 场景数据
    value: Any = {"response": json.dumps(body, ensure_ascii=False)} if nested_json else body
    # 为 response_snapshot_skips_only_ascii_normalization 准备 cleaned 场景数据
    cleaned: Any = {"response": json.dumps(expected, ensure_ascii=False)} if nested_json else expected
    # 为 response_snapshot_skips_only_ascii_normalization 准备 original 场景数据
    original = deepcopy(value)
    # 为 response_snapshot_skips_only_ascii_normalization 准备 secrets 场景数据
    secrets = list(SECRETS)
    # 把资源使用限定在 string_operation_counts() 内，退出时交还上下文管理器收尾
    with string_operation_counts() as counts:
        # 为 response_snapshot_skips_only_ascii_normalization 准备 snapshot 场景数据
        snapshot = evidence._response_snapshot(value, secrets)
    # 本场景在 16KiB 内，数据与调用方输入分别检查，不能靠截断隐藏遗漏替换。
    assert snapshot == {"truncated": False, "data": cleaned}
    # 核对 value、original、secrets、SECRETS 满足 response_snapshot_skips_only_ascii_normalization 的预期契约
    assert value == original and secrets == SECRETS
    # 核对 SECRET、json.dumps、snapshot 满足 response_snapshot_skips_only_ascii_normalization 的预期契约
    assert SECRET not in json.dumps(snapshot, ensure_ascii=False)
    # 核对 counts.encode、counts.decode、int、mixed_unicode 满足 response_snapshot_skips_only_ascii_normalization 的预期契约
    assert counts.encode == counts.decode == int(mixed_unicode)
    # 核对 counts.replace、nested_json 满足 response_snapshot_skips_only_ascii_normalization 的预期契约
    assert counts.replace == (1036 if nested_json else 1034)


@pytest.mark.parametrize("size", (128, 128 * 1024), ids=("all-codepoints", "128KiB"))
def test_ascii_control_characters_and_long_values_skip_normalization(size: int) -> None:
    """ASCII 全范围和长字符串保持内容，快照最终编码、长度与哈希继续执行。"""
    # 全码位包含控制字符，JSON 的转义与 UTF-8 字节限制仍按原方式计算。
    value = "".join(chr(code) for code in range(128)) if size == 128 else "a" * size
    # 为 ascii_control_characters_and_long_values_skip_normalization 准备 encoded 场景数据
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    # 为 ascii_control_characters_and_long_values_skip_normalization 准备 expected 场景数据
    expected: dict[str, Any] = (
        {"truncated": False, "data": value}
        if len(encoded) <= evidence.MAX_RESPONSE_BYTES
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {
            "truncated": True,
            "sanitized_bytes": len(encoded),
            "sha256": hashlib.sha256(encoded).hexdigest(),
            "preview": encoded[: evidence.MAX_RESPONSE_BYTES].decode("utf-8"),
        }
    )
    # 把资源使用限定在 string_operation_counts() 内，退出时交还上下文管理器收尾
    with string_operation_counts() as counts:
        # 核对 expected、evidence._response_snapshot、value 满足 ascii_control_characters_and_long_values_skip_normalization …
        assert evidence._response_snapshot(value, []) == expected
    # 只省去字段清理中的缓冲；不能省略快照最终序列化、截断和 SHA-256。
    assert counts == StringOperationCounts()


@pytest.mark.parametrize(
    "value,expected",
    [
        ("中文", "中文"),
        ("🙂", "🙂"),
        ("café", "café"),
        ("e\u0301", "e\u0301"),
        ("a\ud800b", "a?b"),
        ("a\udfffb", "a?b"),
        ("a\ud800\udc00b", "a??b"),
        ("中\ud800文", "中?文"),
    ],
)
def test_non_ascii_keeps_original_unicode_repair(value: str, expected: str) -> None:
    """普通非 ASCII 字符及孤立 surrogate 仍完整执行原编解码。"""
    # 快路径不做 NFC 等额外规范化，替换错误字符的数量也必须保持。
    with string_operation_counts() as counts:
        # 保留 result 的实际执行结果，供 non_ascii_keeps_original_unicode_repair 核对行为
        result = evidence._redact(value, [])
    # 核对 result、expected 满足 non_ascii_keeps_original_unicode_repair 的预期契约
    assert result == expected
    # 核对 counts.encode、counts.decode 满足 non_ascii_keeps_original_unicode_repair 的预期契约
    assert counts.encode == counts.decode == 1
    # 核对 counts.decoded_bytes、len、expected.encode 满足 non_ascii_keeps_original_unicode_repair 的预期契约
    assert counts.decoded_bytes == len(expected.encode("utf-8"))


def test_non_ascii_secret_is_removed_before_ascii_check() -> None:
    """ASCII 判断必须放在全部凭据替换之后，不能提前返回敏感值。"""
    # 一次替换把非 ASCII 输入变成 ASCII；另一字段检验原本 ASCII 的认证值仍清理。
    value = ["before中文secretafter", "before-ascii-secret-after"]
    # 为 non_ascii_secret_is_removed_before_ascii_check 准备 secrets 场景数据
    secrets = ["中文secret", "ascii-secret"]
    # 把资源使用限定在 string_operation_counts() 内，退出时交还上下文管理器收尾
    with string_operation_counts() as counts:
        # 保留 result 的实际执行结果，供 non_ascii_secret_is_removed_before_ascii_check 核对行为
        result = evidence._redact(value, secrets)
    # 核对 result 满足 non_ascii_secret_is_removed_before_ascii_check 的预期契约
    assert result == ["before[REDACTED]after", "before-[REDACTED]-after"]
    # 核对 value 满足 non_ascii_secret_is_removed_before_ascii_check 的预期契约
    assert value == ["before中文secretafter", "before-ascii-secret-after"]
    # 核对 secrets 满足 non_ascii_secret_is_removed_before_ascii_check 的预期契约
    assert secrets == ["中文secret", "ascii-secret"]
    # 核对 counts.encode、counts.decode、counts.replace 满足 non_ascii_secret_is_removed_before_ascii_check 的预期契约
    assert counts.encode == counts.decode == 0 and counts.replace == 4


@pytest.mark.parametrize("failure", (False, True), ids=("custom-output", "custom-error"))
def test_str_subclass_keeps_custom_encoding_and_never_calls_isascii(failure: bool) -> None:
    """str 子类仍执行原编码方法，不能引入或跳过自定义可观察行为。"""
    # 精确类型判断必须在 isascii 之前；子类的方法一旦被新调用就暴露兼容性变化。
    error = ValueError("synthetic subclass encoding failure")
    # 为 str_subclass_keeps_custom_encoding_and_never_calls_isascii 准备 calls 场景数据
    calls: list[tuple[str, str]] = []

    class CustomString(str):
        """合成响应中的自定义字符串，不携带认证材料。"""

        def isascii(self) -> bool:
            """原清理逻辑不调用此方法。"""
            # 即使内容是 ASCII，子类也必须留在原 fallback 分支。
            raise AssertionError("custom isascii must not be called")

        def encode(self, encoding: str = "utf-8", errors: str = "strict") -> bytes:
            """记录原方法的参数，并保留合成输出或同一异常。"""
            # 原 UTF-8 修复参数不能改变，异常也不能被快路径吞掉。
            calls.append((encoding, errors))
            # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
            if failure:
                # 终止 encode 此条失败路径，将异常交给调用方决定后续处理
                raise error
            # 将 此分支约定的值 交还调用方，作为 encode 的处理结果
            return b"custom-encoded-result"

    # 空凭据列表防止 replace 提前把子类转为普通 str，实际覆盖类型兼容分支。
    value = CustomString("ascii")
    # 依据 failure 区分处理路径，保证 test_str_subclass_keeps_custom_encoding_and_never_calls_isascii 只执行适用分支
    if failure:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 str_subclass_keeps_custom_encoding_and_never_calls_isascii 通过
        with pytest.raises(ValueError) as captured:
            # 调用 evidence._redact 完成 test_str_subclass_keeps_custom_encoding_and_never_calls_isascii 此阶段的边界操作
            evidence._redact(value, [])
        # 核对 captured.value、error 满足 str_subclass_keeps_custom_encoding_and_never_calls_isascii 的预期契约
        assert captured.value is error
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 evidence._redact、value 满足 str_subclass_keeps_custom_encoding_and_never_calls_isascii 的预期契约
        assert evidence._redact(value, []) == "custom-encoded-result"
    # 核对 calls 满足 str_subclass_keeps_custom_encoding_and_never_calls_isascii 的预期契约
    assert calls == [("utf-8", "replace")]


@pytest.mark.parametrize("offset", (-1, 0, 1), ids=("below", "exact", "over"))
def test_ascii_snapshot_keeps_byte_limit_and_digest(offset: int) -> None:
    """跳过字符串规范化不能改变 16KiB 快照边界及超限指纹。"""
    # 普通 ASCII 字符串外侧 JSON 引号占两个字节，精确覆盖边界两侧。
    value = "x" * (evidence.MAX_RESPONSE_BYTES - 2 + offset)
    # 为 ascii_snapshot_keeps_byte_limit_and_digest 准备 encoded 场景数据
    encoded = ('"' + value + '"').encode("utf-8")
    # 把资源使用限定在 string_operation_counts() 内，退出时交还上下文管理器收尾
    with string_operation_counts() as counts:
        # 为 ascii_snapshot_keeps_byte_limit_and_digest 准备 snapshot 场景数据
        snapshot = evidence._response_snapshot(value, [])
    # 核对 snapshot 满足 ascii_snapshot_keeps_byte_limit_and_digest 的预期契约
    assert snapshot is not None
    # 依据 offset 区分处理路径，保证 test_ascii_snapshot_keeps_byte_limit_and_digest 只执行适用分支
    if offset <= 0:
        # 核对 snapshot、value 满足 ascii_snapshot_keeps_byte_limit_and_digest 的预期契约
        assert snapshot == {"truncated": False, "data": value}
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 snapshot、len、encoded、hashlib.sha256(…).hexdigest、encoded[索引].dec… 满足 ascii_snapshot_keeps_byte_limit_and_d…
        assert snapshot == {
            "truncated": True,
            "sanitized_bytes": len(encoded),
            "sha256": hashlib.sha256(encoded).hexdigest(),
            "preview": encoded[: evidence.MAX_RESPONSE_BYTES].decode("utf-8"),
        }
    # 核对 counts、StringOperationCounts 满足 ascii_snapshot_keeps_byte_limit_and_digest 的预期契约
    assert counts == StringOperationCounts()


@pytest.mark.parametrize("source", ("cloud", "local_llm"))
def test_capture_finally_uses_ascii_path_for_identity_result_and_response(source: str) -> None:
    """完整证据采集继续处理身份、结论和响应，不能只优化孤立辅助函数。"""
    # 所有身份和服务数据均为合成值；本地响应仍采用实际的嵌套 JSON 形式。
    body = decision_body(128, "allow")
    # 为 capture_finally_uses_ascii_path_for_identity_result_and_response 准备 expected 场景数据
    expected = decision_body(128, "allow", sanitized=True)
    # 保留 response 的实际执行结果，供 capture_finally_uses_ascii_path_for_identity_result_and_response 核对行为
    response: Any = body if source == "cloud" else json.dumps({"response": json.dumps(body)})
    # 为 capture_finally_uses_ascii_path_for_identity_result_and_response 准备 cleaned 场景数据
    cleaned: Any = expected if source == "cloud" else json.dumps({"response": json.dumps(expected)})
    # 为 capture_finally_uses_ascii_path_for_identity_result_and_response 准备 collected 场景数据
    collected = evidence.DetectionEvidence()
    # 把资源使用限定在 string_operation_counts(), collected.capture(source, SimpleNamespace(active_… 内，退出时交还上下文管理器收尾
    with (
        string_operation_counts() as counts,
        collected.capture(source, SimpleNamespace(active_version=9), {"provider": "synthetic-provider"}) as attempt,
    ):
        # 调用 attempt.use_headers 完成 test_capture_finally_uses_ascii_path_for_identity_result_and_response 此阶段的边界操作
        attempt.use_headers({"Authorization": f"Bearer {SECRET}"})
        # 保留 attempt.response 的实际执行结果，供 capture_finally_uses_ascii_path_for_identity_result_and_response 核对行为
        attempt.response = response
        # 为 capture_finally_uses_ascii_path_for_identity_result_and_response 准备 attempt.decision 场景数据
        attempt.decision = body
        # 为 capture_finally_uses_ascii_path_for_identity_result_and_response 准备 attempt.http_status 场景数据
        attempt.http_status = 200
    # finally 落下的业务字段与完整脱敏结果仍保留，时间值只检查原有非负约束。
    snapshot = collected.for_source(source)
    # 核对 snapshot 满足 capture_finally_uses_ascii_path_for_identity_result_and_response 的预期契约
    assert snapshot is not None
    # 为 capture_finally_uses_ascii_path_for_identity_result_and_response 准备 item 场景数据
    item = snapshot["attempts"][0]
    # 核对 source、item 满足 capture_finally_uses_ascii_path_for_identity_result_and_response 的预期契约
    assert item["source"] == source and item["policy_version"] == 9
    # 核对 item 满足 capture_finally_uses_ascii_path_for_identity_result_and_response 的预期契约
    assert item["status"] == "success" and item["http_status"] == 200 and item["latency_ms"] >= 0
    # 核对 item 满足 capture_finally_uses_ascii_path_for_identity_result_and_response 的预期契约
    assert item["result"] == {"decision": "allow", "sensitive": None, "severity": None}
    # 核对 item、cleaned 满足 capture_finally_uses_ascii_path_for_identity_result_and_response 的预期契约
    assert item["response"] == {"truncated": False, "data": cleaned}
    # 核对 SECRET、json.dumps、snapshot 满足 capture_finally_uses_ascii_path_for_identity_result_and_response 的预期契约
    assert SECRET not in json.dumps(snapshot)
    # 核对 counts.encode、counts.decode 满足 capture_finally_uses_ascii_path_for_identity_result_and_response 的预期契约
    assert counts.encode == counts.decode == 0
