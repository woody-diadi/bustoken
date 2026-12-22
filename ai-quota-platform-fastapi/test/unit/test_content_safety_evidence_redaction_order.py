"""证据脱敏在单次遍历中复用凭据顺序，保留替换、限长及凭据生命周期。"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 预期值由合成已脱敏数据生成；操作计数不依赖计时、外部服务或业务数据库。
import builtins

# 装配 Callable, Iterable 依赖，使 test_content_safety_evidence_redaction_order 使用标准接口完成其职责
from collections.abc import Callable, Iterable

# 装配 deepcopy 依赖，使 test_content_safety_evidence_redaction_order 使用标准接口完成其职责
from copy import deepcopy

# 装配 gc 依赖，使 test_content_safety_evidence_redaction_order 使用标准接口完成其职责
import gc

# 装配 hashlib 依赖，使 test_content_safety_evidence_redaction_order 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_content_safety_evidence_redaction_order 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 test_content_safety_evidence_redaction_order 使用标准接口完成其职责
from typing import Any

# 装配 weakref 依赖，使 test_content_safety_evidence_redaction_order 使用标准接口完成其职责
import weakref

# 实际检测与事件写入继续执行，仅复用项目现有的传输与内存会话替身。
import httpx

# 装配 pytest 依赖，使 test_content_safety_evidence_redaction_order 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_evidence as evidence

# 复用真实实现 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import LocalInferenceError

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import (
    SECRET,
    cloud_transport,
    local_adapter,
    run_validation,
    writer,
)


# 两种认证形式和重复项检验长值优先、去重及空值兼容，全部为合成材料。
SECRETS = [f"Bearer {SECRET}", SECRET, "", SECRET]


def decision_body(size: int, action: str, *, sanitized: bool = False) -> dict[str, Any]:
    """生成合法服务结果及独立的预期脱敏结果。"""
    # 原因同时包含完整认证头与短密钥，逐条明细必须继续执行敏感值替换。
    credential = "[REDACTED]" if sanitized else f"Bearer {SECRET}"
    # 为 decision_body 准备 reason 场景数据
    reason = "review [REDACTED]" if sanitized else f"review {SECRET}"
    # 将 action、credential、reason、index、range 交还调用方，作为 decision_body 的处理结果
    return {
        "decision": action,
        "reason": credential,
        "details": [{"category": f"label-{index}", "reason": reason} for index in range(size)],
    }


@pytest.fixture
def preparation_counts(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """计数真实去重与排序，同时返回内建函数原本的结果。"""
    # 只留下次数，不能保留参数或返回列表，避免计数器延长认证材料的生命周期。
    counts = {"set": 0, "sort": 0}

    def counted_set(values: Iterable[str]) -> set[str]:
        """原样去重，不跳过任何认证值。"""
        # 计数与原操作同步执行，不能用伪造列表代替被测路径。
        counts["set"] += 1
        # 将 builtins.set、values 交还调用方，作为 counted_set 的处理结果
        return builtins.set(values)

    def counted_sorted(values: Iterable[str], *, key: Callable[[str], int], reverse: bool) -> list[str]:
        """保留原排序键和方向，记录准备次数。"""
        # 使用同一输入和关键字参数，长值优先的语义由实际函数负责。
        counts["sort"] += 1
        # 将 builtins.sorted、values、key、reverse 交还调用方，作为 counted_sorted 的处理结果
        return builtins.sorted(values, key=key, reverse=reverse)

    # 每个用例单独安装计数器，结束时恢复模块的内建名称查找。
    monkeypatch.setattr(evidence, "set", counted_set, raising=False)
    # 为 preparation_counts 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(evidence, "sorted", counted_sorted, raising=False)
    # 将 counts 交还调用方，作为 preparation_counts 的处理结果
    return counts


@pytest.mark.parametrize("local", (False, True), ids=("cloud", "local"))
@pytest.mark.parametrize("size", (0, 1, 8, 128, 1024))
def test_nested_response_prepares_secrets_once(local: bool, size: int, preparation_counts: dict[str, int]) -> None:
    """多个字段及嵌套 JSON 字符串只准备一次，所有字段仍完整脱敏。"""
    # 本地推理使用内嵌 JSON 字符串；云端响应直接使用同一结构的 JSON 对象。
    value: Any = decision_body(size, "allow")
    # 为 nested_response_prepares_secrets_once 准备 expected 场景数据
    expected: Any = decision_body(size, "allow", sanitized=True)
    # 依据 local 区分处理路径，保证 test_nested_response_prepares_secrets_once 只执行适用分支
    if local:
        # 为 nested_response_prepares_secrets_once 准备 value 场景数据
        value = {"response": json.dumps(value, ensure_ascii=False)}
        # 为 nested_response_prepares_secrets_once 准备 expected 场景数据
        expected = {"response": json.dumps(expected, ensure_ascii=False)}
    # 原对象与认证列表属于调用方，脱敏不能原地改写或排序它们。
    original = deepcopy(value)
    # 为 nested_response_prepares_secrets_once 准备 secrets 场景数据
    secrets = list(SECRETS)
    # 核对 expected、evidence._redact、value、secrets 满足 nested_response_prepares_secrets_once 的预期契约
    assert evidence._redact(value, secrets) == expected
    # 核对 value、original、secrets、SECRETS 满足 nested_response_prepares_secrets_once 的预期契约
    assert value == original and secrets == SECRETS
    # 核对 preparation_counts 满足 nested_response_prepares_secrets_once 的预期契约
    assert preparation_counts == {"set": 1, "sort": 1}


@pytest.mark.parametrize(
    "value,expected",
    [
        (None, None),
        ({}, {}),
        ([], []),
        ((), []),
        (True, True),
        (1, 1),
        (1.5, 1.5),
        ([None, False, 0, float("nan"), float("inf"), -float("inf")], [None, False, 0, None, None, None]),
        ("{}", "{}"),
        (" []", "[]"),
        ("[null,true,1]", "[null, true, 1]"),
    ],
)
def test_inputs_without_plain_strings_skip_preparation(
    value: Any, expected: Any, preparation_counts: dict[str, int]
) -> None:
    """空结构、标量及仅含数值的内嵌 JSON 不额外创建排序列表。"""
    # JSON 字符串仍完整解析和重编码；只有真正需要替换的字符串才触发准备。
    assert evidence._redact(value, list(SECRETS)) == expected
    # 核对 preparation_counts 满足 inputs_without_plain_strings_skip_preparation 的预期契约
    assert preparation_counts == {"set": 0, "sort": 0}


@pytest.mark.parametrize(
    "value,secrets,expected",
    [
        ("abcde abc abcde", ["abc", "abcde", "abc"], "[REDACTED] [REDACTED] [REDACTED]"),
        (
            ["alpha bravo", {"alpha": "bravo"}],
            ["bravo", "alpha"],
            ["[REDACTED] [REDACTED]", {"[REDACTED]": "[REDACTED]"}],
        ),
        ("[REDACTED] abcde abc", ["[REDACTED]", "abc", "abcde"], "[REDACTED] [REDACTED] [REDACTED]"),
        (
            {"中文密钥": "Bearer 中文密钥 中文"},
            ["中文", "中文密钥", "Bearer 中文密钥"],
            {"[REDACTED]": "[REDACTED] [REDACTED]"},
        ),
        (
            {"safe": "kept", "Authorization": "hidden", "X-API-Key": "hidden"},
            [],
            {"safe": "kept", "Authorization": "[REDACTED]", "X-API-Key": "[REDACTED]"},
        ),
        (["kept", "also-kept"], ["", ""], ["kept", "also-kept"]),
        (("abc", "kept"), ["abc"], ["[REDACTED]", "kept"]),
        ("{invalid " + SECRET, SECRETS, "{invalid [REDACTED]"),
        ("a\ud800" + SECRET, SECRETS, "a?[REDACTED]"),
        ('{"credentials":"hidden","items":["abc"]}', ["abc"], '{"credentials": "[REDACTED]", "items": ["[REDACTED]"]}'),
    ],
)
def test_secret_order_and_string_boundaries(
    value: Any, secrets: list[str], expected: Any, preparation_counts: dict[str, int]
) -> None:
    """保留重叠认证值、同长度值、空值、异常 JSON 与 UTF-8 清理结果。"""
    # 所有字符串字段仍经过完整替换，去重与排序仅执行一次。
    original_secrets = list(secrets)
    # 核对 expected、evidence._redact、value、secrets 满足 secret_order_and_string_boundaries 的预期契约
    assert evidence._redact(value, secrets) == expected
    # 核对 secrets、original_secrets 满足 secret_order_and_string_boundaries 的预期契约
    assert secrets == original_secrets
    # 核对 preparation_counts 满足 secret_order_and_string_boundaries 的预期契约
    assert preparation_counts == {"set": 1, "sort": 1}


@pytest.mark.parametrize("levels", (15, 16, 17, 20))
def test_depth_limit_keeps_original_boundary(levels: int, preparation_counts: dict[str, int]) -> None:
    """深度 16 的值仍清理，超过深度的子树仍按原位置裁剪。"""
    # 使用列表排除字段名带来的准备，让被裁剪的敏感值确实不会进入替换循环。
    value: Any = SECRET
    # 为 depth_limit_keeps_original_boundary 准备 expected 场景数据
    expected: Any = "[REDACTED]" if levels <= 16 else "[maximum depth exceeded]"
    # 逐轮处理 range、levels，使 test_depth_limit_keeps_original_boundary 按声明的范围推进
    for _ in range(levels):
        # 为 depth_limit_keeps_original_boundary 准备 value 场景数据
        value = [value]
    # 逐轮处理 range、min、levels，使 test_depth_limit_keeps_original_boundary 按声明的范围推进
    for _ in range(min(levels, 17)):
        # 为 depth_limit_keeps_original_boundary 准备 expected 场景数据
        expected = [expected]
    # 核对 expected、evidence._redact、value、list、SECRETS 满足 depth_limit_keeps_original_boundary 的预期契约
    assert evidence._redact(value, list(SECRETS)) == expected
    # 为 depth_limit_keeps_original_boundary 准备 calls 场景数据
    calls = int(levels <= 16)
    # 核对 preparation_counts、calls 满足 depth_limit_keeps_original_boundary 的预期契约
    assert preparation_counts == {"set": calls, "sort": calls}


def test_cyclic_structure_stays_depth_bounded(preparation_counts: dict[str, int]) -> None:
    """非标准第三方数据的循环引用仍被原深度限制终止。"""
    # 循环输入始终为列表，不应因此创建凭据排序或触发 repr。
    value: list[Any] = []
    # 通过 value.append 维护 test_cyclic_structure_stays_depth_bounded 的阶段集合，使后续成员处理基于最新状态
    value.append(value)
    # 为 cyclic_structure_stays_depth_bounded 准备 expected 场景数据
    expected: Any = "[maximum depth exceeded]"
    # 逐轮处理 range，使 test_cyclic_structure_stays_depth_bounded 按声明的范围推进
    for _ in range(17):
        # 为 cyclic_structure_stays_depth_bounded 准备 expected 场景数据
        expected = [expected]
    # 核对 expected、evidence._redact、value、list、SECRETS 满足 cyclic_structure_stays_depth_bounded 的预期契约
    assert evidence._redact(value, list(SECRETS)) == expected
    # 核对 preparation_counts 满足 cyclic_structure_stays_depth_bounded 的预期契约
    assert preparation_counts == {"set": 0, "sort": 0}


@pytest.mark.parametrize("extra", (-1, 0, 1))
def test_snapshot_exact_byte_limit(extra: int, preparation_counts: dict[str, int]) -> None:
    """JSON 引号也参与 16 KiB 字节预算，边界上的截断判断保持不变。"""
    # 输入不含认证值，清理后的编码只比正文多两个 JSON 引号。
    limit = evidence.MAX_RESPONSE_BYTES
    # 为 snapshot_exact_byte_limit 准备 value 场景数据
    value = "x" * (limit - 2 + extra)
    # 为 snapshot_exact_byte_limit 准备 encoded 场景数据
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    # 为 snapshot_exact_byte_limit 准备 snapshot 场景数据
    snapshot = evidence._response_snapshot(value, list(SECRETS))
    # 依据 extra 区分处理路径，保证 test_snapshot_exact_byte_limit 只执行适用分支
    if extra <= 0:
        # 未超过原字节上限时继续保存完整清理结果。
        assert snapshot == {"truncated": False, "data": value}
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 超限快照的长度、指纹与预览都从同一份清理结果计算。
        assert snapshot == {
            "truncated": True,
            "sanitized_bytes": len(encoded),
            "sha256": hashlib.sha256(encoded).hexdigest(),
            "preview": encoded[:limit].decode("utf-8"),
        }
    # 核对 preparation_counts 满足 snapshot_exact_byte_limit 的预期契约
    assert preparation_counts == {"set": 1, "sort": 1}


def test_truncated_unicode_snapshot_keeps_fingerprint(preparation_counts: dict[str, int]) -> None:
    """预览切在多字节字符中间时沿用 ignore 解码，指纹仍覆盖全部脱敏正文。"""
    # 预期编码由独立的已脱敏正文构造，确保先脱敏再指纹与截断。
    value = "中文🙂" * 6000 + f"Bearer {SECRET}"
    # 为 truncated_unicode_snapshot_keeps_fingerprint 准备 cleaned 场景数据
    cleaned = "中文🙂" * 6000 + "[REDACTED]"
    # 为 truncated_unicode_snapshot_keeps_fingerprint 准备 encoded 场景数据
    encoded = json.dumps(cleaned, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    # 为 truncated_unicode_snapshot_keeps_fingerprint 准备 limit 场景数据
    limit = evidence.MAX_RESPONSE_BYTES
    # 核对 evidence._response_snapshot、value、list、SECRETS、len 满足 truncated_unicode_snapshot_keeps_fingerprint 的预期契约
    assert evidence._response_snapshot(value, list(SECRETS)) == {
        "truncated": True,
        "sanitized_bytes": len(encoded),
        "sha256": hashlib.sha256(encoded).hexdigest(),
        "preview": encoded[:limit].decode("utf-8", errors="ignore"),
    }
    # 核对 preparation_counts 满足 truncated_unicode_snapshot_keeps_fingerprint 的预期契约
    assert preparation_counts == {"set": 1, "sort": 1}


@pytest.mark.parametrize("provider", ("cloud", "local"))
@pytest.mark.parametrize(
    "action,size",
    (("allow", 0), ("block", 0), ("allow", 128), ("block", 128), ("http_error", 128), ("timeout", 0)),
)
async def test_actual_validation_prepares_each_evidence_part_once(
    monkeypatch: pytest.MonkeyPatch, provider: str, action: str, size: int, preparation_counts: dict[str, int]
) -> None:
    """实际检测、策略合并和事件写入最多为身份、结论、响应各准备一次。"""
    # 所有服务请求通过既有传输替身处理，实际 evaluator 和 writer 保持运行。
    decision = "block" if action == "block" else "allow"
    # 为 actual_validation_prepares_each_evidence_part_once 准备 payload 场景数据
    payload = decision_body(size, decision)

    def respond(request: httpx.Request) -> httpx.Response:
        """提供正常、HTTP 错误或超时，不连接服务端。"""
        # 失败仍由真实 provider 函数转换，并进入原策略与审计分支。
        if action == "timeout":
            # 终止 respond 此条失败路径，将异常交给调用方决定后续处理
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        # 将 httpx.Response、payload、action 交还调用方，作为 respond 的处理结果
        return httpx.Response(503 if action == "http_error" else 200, json=payload)

    # 调用 cloud_transport 完成 test_actual_validation_prepares_each_evidence_part_once 此阶段的边界操作
    cloud_transport(monkeypatch, respond)
    # 调用 local_adapter 完成 test_actual_validation_prepares_each_evidence_part_once 此阶段的边界操作
    local_adapter(
        monkeypatch,
        {"response": json.dumps(payload, ensure_ascii=False)},
        status=503 if action == "http_error" else 200,
        failure=LocalInferenceError("LOCAL_ENDPOINT_TIMEOUT", "synthetic timeout", status_code=504)
        if action == "timeout"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None,
    )
    # 为 actual_validation_prepares_each_evidence_part_once 准备 session 场景数据
    session = writer(cloud=provider == "cloud", local=provider == "local", failure_mode="block")
    # 等待 run_validation 完成 test_actual_validation_prepares_each_evidence_part_once 此阶段的边界操作
    await run_validation(session)
    # 放行、阻断和失败策略沿用原动作，证据保存仍发生在拒绝异常之前。
    assert len(session.added) == 1
    # 为 actual_validation_prepares_each_evidence_part_once 准备 event 场景数据
    event = session.added[0]
    # 核对 event.stage、event.action、action 满足 actual_validation_prepares_each_evidence_part_once 的预期契约
    assert event.stage == "input" and event.action == ("allow" if action == "allow" else "block")
    # 为 actual_validation_prepares_each_evidence_part_once 准备 details 场景数据
    details = event.provider_response_json if provider == "cloud" else event.llm_response_json
    # 为 actual_validation_prepares_each_evidence_part_once 准备 item 场景数据
    item = details["attempts"][0]
    # 核对 SECRET、json.dumps、details 满足 actual_validation_prepares_each_evidence_part_once 的预期契约
    assert SECRET not in json.dumps(details, ensure_ascii=False)
    # 核对 item、action 满足 actual_validation_prepares_each_evidence_part_once 的预期契约
    assert item["status"] == ("error" if action in ("http_error", "timeout") else "success")
    # 依据 action 区分处理路径，保证 test_actual_validation_prepares_each_evidence_part_once 只执行适用分支
    if action == "timeout":
        # 没有响应与规范化结论时只清理身份，不凭空生成两份准备结果。
        assert item["response"] is None and item["result"] is None
        # 为 actual_validation_prepares_each_evidence_part_once 准备 calls 场景数据
        calls = 1
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 本地传输与云 HTTP 错误保存原 JSON 字符串，正常云检测保存解析对象。
        cleaned: Any = decision_body(size, decision, sanitized=True)
        # 依据 provider 区分处理路径，保证 test_actual_validation_prepares_each_evidence_part_once 只执行适用分支
        if provider == "local":
            # 生成 cleaned 的传输或持久化表示，保持边界上的数据形状明确
            cleaned = json.dumps({"response": json.dumps(cleaned, ensure_ascii=False)}, ensure_ascii=False)
        # 依据 action 区分处理路径，保证 test_actual_validation_prepares_each_evidence_part_once 只执行适用分支
        elif action == "http_error":
            # 生成 cleaned 的传输或持久化表示，保持边界上的数据形状明确
            cleaned = json.dumps(cleaned, ensure_ascii=False)
        # 核对 item、cleaned 满足 actual_validation_prepares_each_evidence_part_once 的预期契约
        assert item["response"] == {"truncated": False, "data": cleaned}
        # 为 actual_validation_prepares_each_evidence_part_once 准备 calls 场景数据
        calls = 2 if action == "http_error" else 3
    # 核对 preparation_counts、calls 满足 actual_validation_prepares_each_evidence_part_once 的预期契约
    assert preparation_counts == {"set": calls, "sort": calls}


def test_calls_and_credential_changes_are_isolated(preparation_counts: dict[str, int]) -> None:
    """不同调用及同列表后续变更都重新准备凭据，不能复用旧认证值。"""
    # 同一正文用两组认证材料依次处理，前次缓存不能影响后次输出。
    value = {"first": "synthetic-first", "second": "synthetic-second"}
    # 核对 evidence._redact、value 满足 calls_and_credential_changes_are_isolated 的预期契约
    assert evidence._redact(value, ["synthetic-first"]) == {"first": "[REDACTED]", "second": "synthetic-second"}
    # 核对 evidence._redact、value 满足 calls_and_credential_changes_are_isolated 的预期契约
    assert evidence._redact(value, ["synthetic-second"]) == {"first": "synthetic-first", "second": "[REDACTED]"}
    # 原列表在调用间增加认证值后，下一次必须清理新增材料。
    secrets = ["synthetic-first"]
    # 调用 evidence._redact 完成 test_calls_and_credential_changes_are_isolated 此阶段的边界操作
    evidence._redact(value, secrets)
    # 通过 secrets.append 维护 test_calls_and_credential_changes_are_isolated 的阶段集合，使后续成员处理基于最新状态
    secrets.append("synthetic-second")
    # 核对 evidence._redact、value、secrets 满足 calls_and_credential_changes_are_isolated 的预期契约
    assert evidence._redact(value, secrets) == {"first": "[REDACTED]", "second": "[REDACTED]"}
    # 核对 preparation_counts 满足 calls_and_credential_changes_are_isolated 的预期契约
    assert preparation_counts == {"set": 4, "sort": 4}


# 可弱引用的容器和值使测试能直接检查凭据释放，避免依赖内存计时或大小估算。
class TrackedSecrets(list[str]):
    """仅用于观察调用方认证列表的生命周期。"""


class TrackedSecret(str):
    """仅用于观察排序列表是否额外持有认证值。"""


class BrokenKey:
    """在首个字段完成脱敏后模拟原字典遍历的同步异常。"""

    def __str__(self) -> str:
        """保留异常路径，不在异常文本中加入任何认证材料。"""
        # 受控异常只用于验证已准备的凭据也会随失败释放。
        raise ValueError("synthetic key failure")


@pytest.mark.parametrize("failure", (False, True), ids=("success", "exception"))
def test_prepared_credentials_are_released_without_cyclic_gc(failure: bool) -> None:
    """成功或准备后抛错都立即释放认证材料，不依赖稍后的循环垃圾回收。"""
    # 第一个字符串字段必定完成准备；第二个字段按用例正常清理或抛错。
    credentials = TrackedSecrets([TrackedSecret(SECRET)])
    # 为 prepared_credentials_are_released_without_cyclic_gc 准备 list_reference 场景数据
    list_reference = weakref.ref(credentials)
    # 为 prepared_credentials_are_released_without_cyclic_gc 准备 value_reference 场景数据
    value_reference = weakref.ref(credentials[0])
    # 为 prepared_credentials_are_released_without_cyclic_gc 准备 value 场景数据
    value: dict[Any, Any] = {"first": SECRET}
    # 为 prepared_credentials_are_released_without_cyclic_gc 准备 value[BrokenKey() if failure else 'second'] 场景数据
    value[BrokenKey() if failure else "second"] = SECRET
    # 为 prepared_credentials_are_released_without_cyclic_gc 准备 was_enabled 场景数据
    was_enabled = gc.isenabled()
    # 调用 gc.disable 完成 test_prepared_credentials_are_released_without_cyclic_gc 此阶段的边界操作
    gc.disable()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 不保存 ExceptionInfo 或 traceback，避免测试自身延长认证对象生命周期。
        try:
            # 保留 result 的实际执行结果，供 prepared_credentials_are_released_without_cyclic_gc 核对行为
            result = evidence._redact(value, credentials)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ValueError as exc:
            # 核对 failure、str、exc 满足 prepared_credentials_are_released_without_cyclic_gc 的预期契约
            assert failure and str(exc) == "synthetic key failure"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 failure、result 满足 prepared_credentials_are_released_without_cyclic_gc 的预期契约
            assert not failure and result == {"first": "[REDACTED]", "second": "[REDACTED]"}
        # 同时核对原列表和被缓存排序的值，容器释放不能掩盖值仍残留。
        del credentials
        # 核对 list_reference、value_reference 满足 prepared_credentials_are_released_without_cyclic_gc 的预期契约
        assert list_reference() is None and value_reference() is None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 恢复进入测试前的 GC 配置，其他功能测试不继承本例状态。
        if was_enabled:
            # 调用 gc.enable 完成 test_prepared_credentials_are_released_without_cyclic_gc 此阶段的边界操作
            gc.enable()


@pytest.mark.parametrize("prepared", (False, True))
def test_private_state_repr_excludes_credentials(prepared: bool) -> None:
    """状态调试表示不能输出原认证值或准备后的认证列表。"""
    # 初始化与完成排序两个阶段都使用含合成敏感值的内部状态。
    state = evidence._RedactionState(list(SECRETS))
    # 依据 prepared 区分处理路径，保证 test_private_state_repr_excludes_credentials 只执行适用分支
    if prepared:
        # 为 private_state_repr_excludes_credentials 准备 state.replacement_order 场景数据
        state.replacement_order = [f"Bearer {SECRET}", SECRET]
    # 核对 SECRET、repr、state 满足 private_state_repr_excludes_credentials 的预期契约
    assert SECRET not in repr(state)


def test_unsupported_objects_never_call_repr(preparation_counts: dict[str, int]) -> None:
    """任意第三方对象仍只输出类型名，不能暴露对象内部状态。"""

    # 自定义 repr 一旦被调用立即失败，避免仅检查最终文本而遗漏危险求值。
    class ForbiddenRepr:
        """模拟带内部认证材料的未知响应对象。"""

        def __repr__(self) -> str:
            """原脱敏契约禁止调用该方法。"""
            # 返回值不应被生成，因此以断言准确识别意外 repr。
            raise AssertionError("unexpected repr")

    # 核对 evidence._redact、list、SECRETS、ForbiddenRepr 满足 unsupported_objects_never_call_repr 的预期契约
    assert evidence._redact([ForbiddenRepr(), b"bytes"], list(SECRETS)) == ["[ForbiddenRepr]", "[bytes]"]
    # 核对 preparation_counts 满足 unsupported_objects_never_call_repr 的预期契约
    assert preparation_counts == {"set": 0, "sort": 0}
