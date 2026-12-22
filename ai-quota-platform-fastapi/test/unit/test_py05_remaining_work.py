"""PY-05 剩余重复工作的一次性回归，功能与操作计数均使用有限合成输入。"""

# 只观察真实调用，不依赖网络、业务数据库或计时阈值。
from collections.abc import Iterator

# 装配 contextmanager, nullcontext 依赖，使 test_py05_remaining_work 使用标准接口完成其职责
from contextlib import contextmanager, nullcontext

# 装配 deepcopy 依赖，使 test_py05_remaining_work 使用标准接口完成其职责
from copy import deepcopy

# 装配 json 依赖，使 test_py05_remaining_work 使用标准接口完成其职责
import json

# 装配 sys 依赖，使 test_py05_remaining_work 使用标准接口完成其职责
import sys

# 装配 FrameType, SimpleNamespace 依赖，使 test_py05_remaining_work 使用标准接口完成其职责
from types import FrameType, SimpleNamespace

# 装配 Any, cast 依赖，使 test_py05_remaining_work 使用标准接口完成其职责
from typing import Any, cast

# 装配 AsyncMock, Mock 依赖，使 test_py05_remaining_work 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# pytest 隔离工作量观察点，数据库类型仅用于内存会话替身标注。
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 使用真实用量、错误映射、审计捕获和完整性摘要。
from app.core.log_context import trace_id_context

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway, proxy_api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity, response_capture

# 单元测试公共夹具会替换 append_event；在夹具运行前固定真实完整性入口。
from app.domains.integrations.content_integrity import append_event as append_integrity_event

# 复用真实实现 app.domains.supply.error_mapping，避免在本模块复制其规则
from app.domains.supply.error_mapping import MessageRule, ResponseErrorMapper

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import private_event


@contextmanager
def calls() -> Iterator[dict[str, int]]:
    """记录 JSON 解析、字节拆行和解码，结束后恢复原 profiler。"""
    # 计数不代表 CPU 时间；夹具构造在上下文之外执行。
    counts = {"loads": 0, "splitlines": 0, "decode": 0, "mapper_splits": 0}
    # 为 calls 准备 previous 场景数据
    previous = sys.getprofile()

    def observe(frame: FrameType, event: str, argument: Any) -> None:
        """只累计目标方法，保留实际函数执行和异常行为。"""
        # JSON 是 Python 函数，字节准备是内建方法，分别观察。
        if event == "call" and frame.f_code is json.loads.__code__:
            # 推进 counts['loads'] 的累计状态，让后续判定包含本轮处理结果
            counts["loads"] += 1
        # 依据 event、name、getattr、argument 区分处理路径，保证 observe 只执行适用分支
        elif event == "c_call" and (name := getattr(argument, "__name__", "")) in {"splitlines", "decode"}:
            # 推进 counts[name] 的累计状态，让后续判定包含本轮处理结果
            counts[name] += 1
            if name == "splitlines" and frame.f_code is proxy_api._mapped_sse_event.__code__:
                counts["mapper_splits"] += 1

    # 失败也恢复观察状态，避免后续测试受到污染。
    sys.setprofile(observe)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 counts
        yield counts
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 sys.setprofile 完成 calls 此阶段的边界操作
        sys.setprofile(previous)


# JSON 普通转义无法拼出 error/response.failed；Unicode 转义仍由原分类器处理。
@pytest.mark.parametrize("escape", [rb"\n", rb"\r", rb"\t", rb"\b", rb"\f", rb"\"", rb"\\", rb"\/"])
def test_ordinary_json_escapes_skip_error_preparation(escape: bytes) -> None:
    """正常转义内容省去错误分类的拆行和 JSON 解析。"""
    # 原始事件和 data 内预筛都覆盖，注释含 error 只允许触发拆行。
    for header in (b"", b": error marker outside data\n"):
        # 为 ordinary_json_escapes_skip_error_preparation 准备 event 场景数据
        event = header + b'data: {"delta":"prefix' + escape + b'suffix"}\n\n'
        # 把资源使用限定在 calls() 内，退出时交还上下文管理器收尾
        with calls() as counts:
            # 核对 response_capture.sse_error_payload、event 满足 ordinary_json_escapes_skip_error_preparation 的预期契约
            assert response_capture.sse_error_payload(event) == (None, False)
        # 核对 counts 满足 ordinary_json_escapes_skip_error_preparation 的预期契约
        assert counts["loads"] == 0
        # 核对 counts、int、bool、header 满足 ordinary_json_escapes_skip_error_preparation 的预期契约
        assert counts["splitlines"] == int(bool(header))


def test_complete_capture_avoids_intermediate_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    """完整普通帧无需不可变副本，错误和尾帧仍在原字节预算内保留。"""
    # 仅观察捕获器的 bytes 构造；分类与 append 均运行真实实现。
    materialize = Mock(side_effect=bytes)
    # 为 complete_capture_avoids_intermediate_bytes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(response_capture, "bytes", materialize, raising=False)
    # 为 complete_capture_avoids_intermediate_bytes 准备 normal 场景数据
    normal = b'data: {"delta":"normal"}\n\n'
    # 为 complete_capture_avoids_intermediate_bytes 准备 error 场景数据
    error = b'data: {"error":{"message":"busy"}}\n\n'
    # 为 complete_capture_avoids_intermediate_bytes 准备 tail 场景数据
    tail = b'data: {"error":{"message":"tail"}}'
    # 为 complete_capture_avoids_intermediate_bytes 准备 selector 场景数据
    selector = response_capture.SSEErrorCapture(response_capture.ResponseCapture(max_bytes=31))
    # 最后无分隔符错误按原终态规则捕获，不能因为零副本而丢失证据。
    for event in (normal, error, tail):
        # 调用 selector.feed 完成 test_complete_capture_avoids_intermediate_bytes 此阶段的边界操作
        selector.feed(event)
    # 调用 selector.feed 完成 test_complete_capture_avoids_intermediate_bytes 此阶段的边界操作
    selector.feed(b"", final=True)
    # 调用 selector.feed 完成 test_complete_capture_avoids_intermediate_bytes 此阶段的边界操作
    selector.feed(b"", final=True)
    # 核对 bytes、selector.capture.data、error、tail 满足 complete_capture_avoids_intermediate_bytes 的预期契约
    assert bytes(selector.capture.data) == (error + tail)[:31]
    # 核对 selector.capture.total_bytes、len、error、tail 满足 complete_capture_avoids_intermediate_bytes 的预期契约
    assert selector.capture.total_bytes == len(error + tail)
    # 核对 selector.pending 满足 complete_capture_avoids_intermediate_bytes 的预期契约
    assert not selector.pending
    # 核对 materialize.call_count 满足 complete_capture_avoids_intermediate_bytes 的预期契约
    assert materialize.call_count == 0


# 三种结束形式及多 data 行都必须保留原重写规则，包括 CR-only 转为 LF。
@pytest.mark.parametrize("ending", [b"\n", b"\r\n", b"\r"])
def test_mapped_error_splits_event_once(ending: bytes) -> None:
    """映射前后复用同一事件行列表，输出和原事件元数据保持一致。"""
    # 实际输入带注释、ID 和被折叠的 data 行，不能只验证最简单单行错误。
    event = ending.join([b": keep", b"id: 7", b'data: {"error":', b'data: {"message":"busy"}}', b"", b""])
    # 为 mapped_error_splits_event_once 准备 payload 场景数据
    payload = {"error": {"message": "busy"}}
    # 为 mapped_error_splits_event_once 准备 mapper 场景数据
    mapper = ResponseErrorMapper(7, 9, (MessageRule(3, "exact", "busy", "retry later"),))
    # 把资源使用限定在 trace_id_context('py05-batch'), calls() 内，退出时交还上下文管理器收尾
    with trace_id_context("py05-batch"), calls() as counts:
        # 保留 actual 的实际执行结果，供 mapped_error_splits_event_once 核对行为
        actual = proxy_api._mapped_sse_event(event, mapper, payload, named_error=False)
    # JSON 仅出现在 data 替换段，原注释和 ID 字节保持；原 payload 不被 mapper 修改。
    assert actual.startswith(b": keep" + ending + b"id: 7" + ending)
    # 核对 response_capture.sse_error_payload、actual 满足 mapped_error_splits_event_once 的预期契约
    assert response_capture.sse_error_payload(actual)[0] == {
        "error": {"message": "retry later"},
        "trace_id": "py05-batch",
    }
    # 核对 payload 满足 mapped_error_splits_event_once 的预期契约
    assert payload == {"error": {"message": "busy"}}
    # 核对 counts 满足 mapped_error_splits_event_once 的预期契约
    # Reuse the original line list for both mapping passes. Redaction has its own parsing.
    assert counts["mapper_splits"] == 1
    assert counts["splitlines"] <= 3


@pytest.mark.parametrize("ending", [b"\n", b"\r\n", b"\r"])
def test_mapped_sse_error_still_redacts_credentials(ending: bytes) -> None:
    """Mapping must keep SSE metadata while withholding sensitive fields."""
    event = ending.join([b"id: 7", b'data: {"error":{"message":"busy","token":"fixture"}}', b"", b""])
    payload = {"error": {"message": "busy", "token": "fixture"}}
    mapper = ResponseErrorMapper(7, 9, (MessageRule(3, "exact", "busy", "retry later"),))
    with trace_id_context("py05-redaction"):
        actual = proxy_api._mapped_sse_event(event, mapper, payload, named_error=False)
    assert actual.startswith(b"id: 7" + ending)
    assert b"fixture" not in actual
    assert response_capture.sse_error_payload(actual)[0] == {
        "error": {"message": "retry later", "token": "[REDACTED]"},
        "trace_id": "py05-redaction",
    }
    assert payload["error"]["token"] == "fixture"




def test_usage_blank_lines_do_not_decode(monkeypatch: pytest.MonkeyPatch) -> None:
    """普通双 LF 事件只处理 data 行，空行不构造和解码中间对象。"""
    # 真正的内容帧仍完整解析，末尾原生证据不因跳过空行而变化。
    accumulator = gateway.StreamUsageAccumulator("openai_chat")
    # 为 usage_blank_lines_do_not_decode 准备 consume 场景数据
    consume = Mock(wraps=accumulator._consume_line)
    # 为 usage_blank_lines_do_not_decode 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(accumulator, "_consume_line", consume)
    # 把资源使用限定在 calls() 内，退出时交还上下文管理器收尾
    with calls() as counts:
        # 调用 accumulator.feed 完成 test_usage_blank_lines_do_not_decode 此阶段的边界操作
        accumulator.feed(b'data: {"delta":"ordinary"}\n\n' * 32)
    # 核对 accumulator.payload 满足 usage_blank_lines_do_not_decode 的预期契约
    assert accumulator.payload == {"delta": "ordinary"}
    # 核对 counts 满足 usage_blank_lines_do_not_decode 的预期契约
    assert counts["loads"] == 32
    # 核对 consume.call_count、counts 满足 usage_blank_lines_do_not_decode 的预期契约
    assert counts["decode"] == consume.call_count == 32


async def test_identical_audit_delivery_does_not_hash_existing_twice(monkeypatch: pytest.MonkeyPatch) -> None:
    """幂等审计重送复用同一已读记录的摘要，不跳过入参或存储哈希校验。"""
    # 仅替换已存在记录的只读查询，摘要和元数据验证仍由生产函数执行。
    existing = private_event(1, 7, "input", "block")
    # 为 identical_audit_delivery_does_not_hash_existing_twice 准备 (existing.chain_version, existing.chain_sequence) 场景数据
    existing.chain_version, existing.chain_sequence = content_integrity.VERSION, 1
    # 为 identical_audit_delivery_does_not_hash_existing_twice 准备 (existing.event_uid, existing.chain_id, existing.previ…
    existing.event_uid, existing.chain_id, existing.previous_event_hash = "event-1", "chain-1", "0" * 64
    # 为 identical_audit_delivery_does_not_hash_existing_twice 准备 existing.event_hash 场景数据
    existing.event_hash = content_integrity.event_digest(existing)
    # 为 identical_audit_delivery_does_not_hash_existing_twice 准备 incoming 场景数据
    incoming = deepcopy(existing)
    # 为 identical_audit_delivery_does_not_hash_existing_twice 准备 session 场景数据
    session = SimpleNamespace(no_autoflush=nullcontext(), scalar=AsyncMock(return_value=existing))
    # 为 identical_audit_delivery_does_not_hash_existing_twice 准备 digest 场景数据
    digest = Mock(wraps=content_integrity.event_digest)
    # 为 identical_audit_delivery_does_not_hash_existing_twice 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(content_integrity, "event_digest", digest)
    # 等待 append_integrity_event 完成 test_identical_audit_delivery_does_not_hash_existing_twice 此阶段的边界操作
    await append_integrity_event(cast(AsyncSession, session), incoming)
    # 核对 digest.call_count 满足 identical_audit_delivery_does_not_hash_existing_twice 的预期契约
    assert digest.call_count == 2
    # 核对 identical_audit_delivery_does_not_hash_existing_twice 的调用或失败契约，防止仅返回成功而漏验副作用
    session.scalar.assert_awaited_once()


# 复用摘要不能跳过存储哈希、版本、序号或入参差异这四类已有拒绝条件。
@pytest.mark.parametrize("change", ["stored_hash", "incoming_content", "version", "sequence"])
async def test_duplicate_audit_still_rejects_inconsistent_evidence(change: str) -> None:
    """幂等分支保留完整校验，已存在记录不会因为摘要复用而被覆盖。"""
    # 两份独立记录区分既有证据与重送输入，不使用同一对象掩盖变化。
    existing = private_event(1, 7, "input", "block")
    # 为 duplicate_audit_still_rejects_inconsistent_evidence 准备 (existing.chain_version, existing.chain_sequence) 场景数据
    existing.chain_version, existing.chain_sequence = content_integrity.VERSION, 1
    # 为 duplicate_audit_still_rejects_inconsistent_evidence 准备 (existing.event_uid, existing.chain_id, existing.previ… …
    existing.event_uid, existing.chain_id, existing.previous_event_hash = "event-1", "chain-1", "0" * 64
    # 为 duplicate_audit_still_rejects_inconsistent_evidence 准备 existing.event_hash 场景数据
    existing.event_hash = content_integrity.event_digest(existing)
    # 为 duplicate_audit_still_rejects_inconsistent_evidence 准备 incoming 场景数据
    incoming = deepcopy(existing)
    # 错误元数据在两份记录上保持相同，确保摘要相等也必须经过元数据校验。
    if change == "stored_hash":
        # 为 duplicate_audit_still_rejects_inconsistent_evidence 准备 existing.event_hash 场景数据
        existing.event_hash = "f" * 64
    # 依据 change 区分处理路径，保证 test_duplicate_audit_still_rejects_inconsistent_evidence 只执行适用分支
    elif change == "incoming_content":
        # 为 duplicate_audit_still_rejects_inconsistent_evidence 准备 incoming.content_hash 场景数据
        incoming.content_hash = "f" * 64
    # 依据 change 区分处理路径，保证 test_duplicate_audit_still_rejects_inconsistent_evidence 只执行适用分支
    elif change == "version":
        # 为 duplicate_audit_still_rejects_inconsistent_evidence 准备 existing.chain_version, incoming.chain_version 场景数据
        existing.chain_version = incoming.chain_version = content_integrity.VERSION + 1
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 duplicate_audit_still_rejects_inconsistent_evidence 准备 existing.chain_sequence, incoming.chain_sequence 场景数据
        existing.chain_sequence = incoming.chain_sequence = 0
    # 为 duplicate_audit_still_rejects_inconsistent_evidence 准备 session 场景数据
    session = SimpleNamespace(no_autoflush=nullcontext(), scalar=AsyncMock(return_value=existing))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 duplicate_audit_still_rejects_inconsistent_evidence 通过
    with pytest.raises(ValueError, match="content_event_identity_conflict"):
        # 等待 append_integrity_event 完成 test_duplicate_audit_still_rejects_inconsistent_evidence 此阶段的边界操作
        await append_integrity_event(cast(AsyncSession, session), incoming)
    # 核对 duplicate_audit_still_rejects_inconsistent_evidence 的调用或失败契约，防止仅返回成功而漏验副作用
    session.scalar.assert_awaited_once()


def test_public_record_check_recomputes_after_mutation(monkeypatch: pytest.MonkeyPatch) -> None:
    """私有同步复用不会让后续公开校验使用过期摘要。"""
    # 首次校验后修改持久字段，第二次必须发现哈希失配。
    event = private_event(1, 7, "input", "block")
    # 为 public_record_check_recomputes_after_mutation 准备 (event.chain_version, event.chain_sequence) 场景数据
    event.chain_version, event.chain_sequence = content_integrity.VERSION, 1
    # 为 public_record_check_recomputes_after_mutation 准备 (event.event_uid, event.chain_id, event.previous_event… 场景数据
    event.event_uid, event.chain_id, event.previous_event_hash = "event-1", "chain-1", "0" * 64
    # 为 public_record_check_recomputes_after_mutation 准备 event.event_hash 场景数据
    event.event_hash = content_integrity.event_digest(event)
    # 为 public_record_check_recomputes_after_mutation 准备 digest 场景数据
    digest = Mock(wraps=content_integrity.event_digest)
    # 为 public_record_check_recomputes_after_mutation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(content_integrity, "event_digest", digest)
    # 核对 content_integrity.record_status、event 满足 public_record_check_recomputes_after_mutation 的预期契约
    assert content_integrity.record_status(event)["status"] == "record_valid"
    # 为 public_record_check_recomputes_after_mutation 准备 event.content_hash 场景数据
    event.content_hash = "f" * 64
    # 核对 content_integrity.record_status、event 满足 public_record_check_recomputes_after_mutation 的预期契约
    assert content_integrity.record_status(event)["status"] == "record_mismatch"
    # 核对 digest.call_count 满足 public_record_check_recomputes_after_mutation 的预期契约
    assert digest.call_count == 2


# 宽编码和真正的 Unicode 转义都必须继续完整解析，具名非法 UTF-8 保留 fallback。
@pytest.mark.parametrize(
    "event",
    [
        rb'data: {"\u0065rror":{"message":"busy\n"}}' + b"\n\n",
        b"data: " + '{"error":{"message":"busy"}}'.encode("utf-16-le") + b"\n\n",
        b"data: " + '{"type":"response.failed"}'.encode("utf-32-be") + b"\n\n",
        b"event:error\ndata: \xff\n\n",
        b"event:response.failed\ndata: null\n\n",
    ],
)
def test_borrowed_buffer_keeps_error_encoding_semantics(event: bytes) -> None:
    """可变缓冲只用于同步读取，分类结果与不可变字节一致且不修改输入。"""
    # 捕获器必须能在分类之后复制原始错误前缀，包括非法编码证据。
    pending = bytearray(event)
    # 为 borrowed_buffer_keeps_error_encoding_semantics 准备 expected 场景数据
    expected = response_capture.sse_error_payload(event)
    # 核对 expected 满足 borrowed_buffer_keeps_error_encoding_semantics 的预期契约
    assert expected[0] is not None
    # 核对 expected、response_capture.sse_error_payload、pending 满足 borrowed_buffer_keeps_error_encoding_semantics 的预期契约
    assert response_capture.sse_error_payload(pending) == expected
    # 核对 event、bytes、pending 满足 borrowed_buffer_keeps_error_encoding_semantics 的预期契约
    assert bytes(pending) == event
