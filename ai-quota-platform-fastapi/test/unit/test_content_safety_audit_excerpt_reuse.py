"""内容安全审计复用最终序列化前缀，保留正文、哈希与事件记录边界。"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 预期 JSON 独立生成；有限操作计数不依赖计时、网络服务或业务数据库。
from copy import deepcopy

# 装配 fields, replace 依赖，使 test_content_safety_audit_excerpt_reuse 使用标准接口完成其职责
from dataclasses import fields, replace

# 装配 hashlib 依赖，使 test_content_safety_audit_excerpt_reuse 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_content_safety_audit_excerpt_reuse 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_audit_excerpt_reuse 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_audit_excerpt_reuse 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_content_safety_audit_excerpt_reuse 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 使用真实评估、事件构造与现有假会话，仅替换外部规则和检测服务 I/O。
import pytest

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_coverage as coverage
from test.support.content_events import collect_content_event

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy, rule

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session


# 三协议共用合成正文标记，避免用真实请求材料构造审计证据。
SECRET = "SYNTHETIC_SECRET"
# 为 content_safety_audit_excerpt_reuse 准备 PROTOCOLS 场景数据
PROTOCOLS = ("openai_chat", "openai_responses", "anthropic_messages")


def serialized(value: Any) -> str:
    """按既有规范生成独立预期值，不计入生产序列化调用。"""
    # 保留字符、字段顺序和紧凑分隔符，验证前缀包含同一 JSON 引号与转义。
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def body(protocol: str, text: str) -> dict[str, Any]:
    """构造实际支持的三协议输入正文。"""
    # 仅协议内容字段不同，其余字段同时参与内容哈希与审计摘要。
    field_name = "input" if protocol == "openai_responses" else "messages"
    # 将 field_name、text 交还调用方，作为 body 的处理结果
    return {"model": "synthetic-model", field_name: [{"role": "user", "content": text}]}


@pytest.fixture
def serialized_chars(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """只记录实际完整正文序列化生成的字符数，不保留额外正文副本。"""
    # 包装当前实现，不能通过替换序列化结果影响业务判断或伪造收益。
    original = safety._serialized
    # 为 serialized_chars 准备 lengths 场景数据
    lengths: list[int] = []

    def counted(value: Any) -> str:
        """返回原有序列化结果，同时留下有限工作量计数。"""
        # 计数器不保存字符串，避免测试本身延长大正文文本的生命周期。
        text = original(value)
        # 通过 lengths.append 维护 counted 的阶段集合，使后续成员处理基于最新状态
        lengths.append(len(text))
        # 将 text 交还调用方，作为 counted 的处理结果
        return text

    # 每个测试独立安装计数器，其他请求和模块回归不继承本例状态。
    monkeypatch.setattr(safety, "_serialized", counted)
    # 将 lengths 交还调用方，作为 serialized_chars 的处理结果
    return lengths


async def validate(session: Session, value: Any, protocol: str, *, stage: str = "input") -> Any:
    """执行真实 runtime 校验入口，观察拒绝前的审计事件写入。"""
    # 保留身份、协议和阶段参数，事件构造仍由生产函数负责。
    return await collect_content_event(
        session, safety.validate_content, session,
        enterprise_id=7,
        user_id=9,
        access_key_id=11,
        request_id="synthetic-excerpt",
        protocol=protocol,
        model="synthetic-model",
        stage=stage,
        value=value,
    )


async def evaluate(
    value: Any,
    *,
    active_policy: SimpleNamespace,
    enterprise_id: int = 7,
    detection: list[Any] | None = None,
    cel: list[Any] | None = None,
) -> safety.ContentSafetyEvaluation:
    """固定规则输入，检查请求内结果携带的有界前缀。"""
    # 显式提供本地规则以隔离数据库；云端/本地服务只在相应场景中启用替身。
    return await safety.evaluate_content(
        Session(),
        enterprise_id=enterprise_id,
        protocol="openai_chat",
        model="synthetic-model",
        stage="input",
        value=value,
        policy=active_policy,
        masking_rules=[],
        detection_rules=detection or [],
        cel_rules=cel or [],
    )


async def write(session: Session, result: safety.ContentSafetyEvaluation, *, enterprise_id: int = 7) -> None:
    """通过真实审计事件写入函数收集本次检测结果。"""
    # 所有事件字段和摘录均由生产代码填入，假会话只收集事件。
    await collect_content_event(
        session, safety._write_content_event,
        result=result,
        enterprise_id=enterprise_id,
        user_id=9,
        access_key_id=11,
        request_id="synthetic-excerpt",
        protocol="openai_chat",
        model="synthetic-model",
        stage="input",
    )


@pytest.mark.parametrize("protocol", PROTOCOLS)
@pytest.mark.parametrize("size", (1024, 65536, 524288))
@pytest.mark.parametrize("action", ("log", "block"))
async def test_actual_writer_avoids_second_full_body_serialization(
    protocol: str, size: int, action: str, serialized_chars: list[int]
) -> None:
    """大正文命中 log/block 时省掉审计重复序列化，业务输出与原始哈希一致。"""
    # 大小固定且远低于内容字符上限，只执行一次合成请求的函数链。
    text = SECRET + " " + "x" * (size - len(SECRET) - 1)
    # 为 actual_writer_avoids_second_full_body_serialization 准备 value 场景数据
    value = body(protocol, text)
    # 为 actual_writer_avoids_second_full_body_serialization 准备 original 场景数据
    original = deepcopy(value)
    # 为 actual_writer_avoids_second_full_body_serialization 准备 expected 场景数据
    expected = serialized(value)
    # 为 actual_writer_avoids_second_full_body_serialization 准备 detector 场景数据
    detector = rule(1, SECRET, action, rule_type="keyword")
    # 为 actual_writer_avoids_second_full_body_serialization 准备 session 场景数据
    session = Session((Result(), Result([detector])), scalar=policy(max_content_chars=1_000_000))
    # 阻断仍在审计事件写入后抛出；允许路径返回同一内容。
    if action == "block":
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 actual_writer_avoids_second_full_body_serialization 通过
        with pytest.raises(safety.ContentSafetyRejectedError, match="content_policy_blocked") as rejected:
            # 等待 validate 完成 test_actual_writer_avoids_second_full_body_serialization 此阶段的边界操作
            await validate(session, value, protocol)
        # 核对 rejected.value.status_code 满足 actual_writer_avoids_second_full_body_serialization 的预期契约
        assert rejected.value.status_code == 400
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 original、validate、session、value、protocol 满足 actual_writer_avoids_second_full_body_serialization 的预期契约
        assert await validate(session, value, protocol) == original
    # 事件仍绑定本次身份并记录原始 JSON 的哈希和字符前缀，不额外编码整个正文。
    event = session.added[0]
    # 核对 value、original 满足 actual_writer_avoids_second_full_body_serialization 的预期契约
    assert value == original
    # 核对 serialized_chars、len、expected 满足 actual_writer_avoids_second_full_body_serialization 的预期契约
    assert serialized_chars == [len(expected)]
    # 核对 event.masked_excerpt、expected 满足 actual_writer_avoids_second_full_body_serialization 的预期契约
    assert event.masked_excerpt == expected[:512]
    # 核对 event.content_hash、hashlib.sha256(…).hexdigest、hashlib.sha256、ex… 满足 actual_writer_avoids_second_full_body_ser…
    assert event.content_hash == hashlib.sha256(expected.encode("utf-8")).hexdigest()
    # 核对 event.enterprise_id、event.user_id、event.access_key_id 满足 actual_writer_avoids_second_full_body_serialization 的…
    assert (event.enterprise_id, event.user_id, event.access_key_id) == (7, 9, 11)
    # 核对 event.action、action、event.matched_paths 满足 actual_writer_avoids_second_full_body_serialization 的预期契约
    assert event.action == action and event.matched_paths == ["regex:1"]
    # 核对 event.metadata_json 满足 actual_writer_avoids_second_full_body_serialization 的预期契约
    assert event.metadata_json["sources"] == ["regex"]


@pytest.mark.parametrize("protocol", PROTOCOLS)
@pytest.mark.parametrize("mask_count", (1, 2))
@pytest.mark.parametrize("outcome", ("mask", "log", "block"))
async def test_masked_excerpt_reuses_final_text(
    protocol: str, mask_count: int, outcome: str, serialized_chars: list[int]
) -> None:
    """连续脱敏后复用最后一份文本，不能把原始或中间正文写入摘录。"""
    # 标记位于前缀内，任何误用旧文本都会使摘录比较失败。
    text = SECRET + ' 中文😀\\"\n' + "x" * 65536
    # 为 masked_excerpt_reuses_final_text 准备 value 场景数据
    value = body(protocol, text)
    # 为 masked_excerpt_reuses_final_text 准备 original 场景数据
    original = deepcopy(value)
    # 为 masked_excerpt_reuses_final_text 准备 masks 场景数据
    masks = [rule(1, SECRET, "mask", replacement="[MASKED]", rule_type="keyword")]
    # 为 masked_excerpt_reuses_final_text 准备 versions 场景数据
    versions = [serialized(value), serialized(body(protocol, text.replace(SECRET, "[MASKED]")))]
    # 第二条规则匹配第一条的产物，验证实际执行顺序和最终前缀更新。
    if mask_count == 2:
        # 通过 masks.append 维护 test_masked_excerpt_reuses_final_text 的阶段集合，使后续成员处理基于最新状态
        masks.append(rule(2, "MASKED", "mask", replacement="HIDDEN", rule_type="keyword"))
        # 通过 versions.append 维护 test_masked_excerpt_reuses_final_text 的阶段集合，使后续成员处理基于最新状态
        versions.append(serialized(body(protocol, text.replace(SECRET, "[HIDDEN]"))))
    # 恢复 final 的结构化输入，后续逻辑只处理解析后的数据形状
    final = json.loads(versions[-1])
    # 为 masked_excerpt_reuses_final_text 准备 marker 场景数据
    marker = "HIDDEN" if mask_count == 2 else "MASKED"
    # 为 masked_excerpt_reuses_final_text 准备 detectors 场景数据
    detectors = [] if outcome == "mask" else [rule(3, marker, outcome, rule_type="keyword")]
    # 为 masked_excerpt_reuses_final_text 准备 session 场景数据
    session = Session((Result(masks), Result(detectors)), scalar=policy(max_content_chars=1_000_000))
    # 后续 block 仍拒绝请求，其他命中动作不改变已经完成的确定性脱敏结果。
    if outcome == "block":
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 masked_excerpt_reuses_final_text 通过
        with pytest.raises(safety.ContentSafetyRejectedError, match="content_policy_blocked"):
            # 等待 validate 完成 test_masked_excerpt_reuses_final_text 此阶段的边界操作
            await validate(session, value, protocol)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 final、validate、session、value、protocol 满足 masked_excerpt_reuses_final_text 的预期契约
        assert await validate(session, value, protocol) == final
    # 每次实际改写必须重新序列化一次，writer 不再为同一最终结果增加一次。
    event = session.added[0]
    # 核对 value、original 满足 masked_excerpt_reuses_final_text 的预期契约
    assert value == original
    # 核对 serialized_chars、len、version、versions 满足 masked_excerpt_reuses_final_text 的预期契约
    assert serialized_chars == [len(version) for version in versions]
    # 核对 event.masked_excerpt、versions 满足 masked_excerpt_reuses_final_text 的预期契约
    assert event.masked_excerpt == versions[-1][:512]
    # 核对 SECRET、event.masked_excerpt 满足 masked_excerpt_reuses_final_text 的预期契约
    assert SECRET not in event.masked_excerpt
    # 核对 event.content_hash、hashlib.sha256(…).hexdigest、hashlib.sha256、ve… 满足 masked_excerpt_reuses_final_text 的预期契约
    assert event.content_hash == hashlib.sha256(versions[0].encode("utf-8")).hexdigest()
    # 核对 event.matched_paths、index、outcome、range、mask_count 满足 masked_excerpt_reuses_final_text 的预期契约
    assert event.matched_paths == [f"mask:{index + 1}" for index in range(mask_count)] + (
        [] if outcome == "mask" else ["regex:3"]
    )


@pytest.mark.parametrize(
    "value", ("", False, 17, 0.25, {"引号": '"\\\n', "正文": "中文😀" * 300}, ["中", {"文本": "😀" * 300}], None)
)
async def test_excerpt_preserves_character_and_json_semantics(value: Any, serialized_chars: list[int]) -> None:
    """512 为字符数，保留 JSON 转义和非 ASCII 内容，null 输出仍不记录摘录。"""
    # 一个普通正则即可命中任意合法 JSON 文本，包括空字符串和数值。
    expected = serialized(value)
    # 为 excerpt_preserves_character_and_json_semantics 准备 session 场景数据
    session = Session((Result(), Result([rule(1, "^", "log")])), scalar=policy(max_content_chars=1_000_000))
    # 核对 value、validate、session 满足 excerpt_preserves_character_and_json_semantics 的预期契约
    assert await validate(session, value, "openai_chat") == value
    # 不能用 UTF-8 字节切片替代字符切片，也不能把合法的假值当成无正文。
    assert serialized_chars == [len(expected)]
    # 核对 session.added[索引].masked_excerpt、session.added、value、expected 满足 excerpt_preserves_character_and_json_semantic…
    assert session.added[0].masked_excerpt == (expected[:512] if value is not None else None)


@pytest.mark.parametrize(
    "scenario",
    (
        "unmatched",
        "disabled",
        "output-deferred",
        "oversize",
        "invalid-limit",
        "invalid-mask",
        "unsupported-mask",
        "expanding-mask",
    ),
)
async def test_no_excerpt_without_match_or_output(
    scenario: str, serialized_chars: list[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    """跳过或无输出的失败场景不新增摘录，也不因此增加序列化或绕过校验。"""
    # 固定实际发布边界，其他模块中为 V2 回归打开的替身不能改变本例前提。
    monkeypatch.setattr(coverage, "OUTPUT_VALIDATION_AVAILABLE", False)
    # 为 no_excerpt_without_match_or_output 准备 value 场景数据
    value: Any = body("openai_chat", SECRET)
    # 为 no_excerpt_without_match_or_output 准备 active 场景数据
    active = policy(max_content_chars=1_000_000)
    # 为 no_excerpt_without_match_or_output 准备 masks 场景数据
    masks: list[Any] = []
    # 为 no_excerpt_without_match_or_output 准备 detectors 场景数据
    detectors = [rule(1, "absent", "block", rule_type="keyword")]
    # 为 no_excerpt_without_match_or_output 准备 stage 场景数据
    stage = "input"
    # 为 no_excerpt_without_match_or_output 准备 expected_code 场景数据
    expected_code = None
    # 这些入口返回无命中或 output=None；必须保留各自原有停止原因。
    if scenario == "disabled":
        # 为 no_excerpt_without_match_or_output 准备 active.enabled 场景数据
        active.enabled = False
    # 依据 scenario 区分处理路径，保证 test_no_excerpt_without_match_or_output 只执行适用分支
    elif scenario == "output-deferred":
        # 为 no_excerpt_without_match_or_output 准备 stage 场景数据
        stage = "output"
    # 依据 scenario 区分处理路径，保证 test_no_excerpt_without_match_or_output 只执行适用分支
    elif scenario == "oversize":
        # 为 no_excerpt_without_match_or_output 准备 active.max_content_chars 场景数据
        active.max_content_chars = 1
        # 为 no_excerpt_without_match_or_output 准备 expected_code 场景数据
        expected_code = "CONTENT_INPUT_TOO_LARGE"
    # 依据 scenario 区分处理路径，保证 test_no_excerpt_without_match_or_output 只执行适用分支
    elif scenario == "invalid-limit":
        # 为 no_excerpt_without_match_or_output 准备 active.max_content_chars 场景数据
        active.max_content_chars = True
        # 为 no_excerpt_without_match_or_output 准备 expected_code 场景数据
        expected_code = "CONTENT_MAX_CHARS_INVALID"
    # 依据 scenario 区分处理路径，保证 test_no_excerpt_without_match_or_output 只执行适用分支
    elif scenario == "invalid-mask":
        # 为 no_excerpt_without_match_or_output 准备 masks 场景数据
        masks = [rule(1, "[", "mask")]
        # 为 no_excerpt_without_match_or_output 准备 expected_code 场景数据
        expected_code = "CONTENT_MASK_CONFIGURATION_INVALID"
    # 依据 scenario 区分处理路径，保证 test_no_excerpt_without_match_or_output 只执行适用分支
    elif scenario == "unsupported-mask":
        # 为 no_excerpt_without_match_or_output 准备 value 场景数据
        value = {"messages": [{"content": {"type": "unknown"}}]}
        # 为 no_excerpt_without_match_or_output 准备 masks 场景数据
        masks = [rule(1, SECRET, "mask")]
        # 为 no_excerpt_without_match_or_output 准备 expected_code 场景数据
        expected_code = "CONTENT_MASK_CONTENT_UNSUPPORTED"
    # 依据 scenario 区分处理路径，保证 test_no_excerpt_without_match_or_output 只执行适用分支
    elif scenario == "expanding-mask":
        # 为 no_excerpt_without_match_or_output 准备 masks 场景数据
        masks = [rule(1, SECRET, "mask", replacement="x" * 1000, rule_type="keyword")]
        # 为 no_excerpt_without_match_or_output 准备 active.max_content_chars 场景数据
        active.max_content_chars = 100
        # 为 no_excerpt_without_match_or_output 准备 expected_code 场景数据
        expected_code = "CONTENT_INPUT_TOO_LARGE"
    # 真实 writer 在抛拒绝异常前仍写事件；超限错误继续映射为 413。
    session = Session((Result(masks), Result(detectors)), scalar=active)
    # 依据 expected_code 区分处理路径，保证 test_no_excerpt_without_match_or_output 只执行适用分支
    if expected_code:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 no_excerpt_without_match_or_output 通过
        with pytest.raises(safety.ContentSafetyRejectedError, match=expected_code) as rejected:
            # 等待 validate 完成 test_no_excerpt_without_match_or_output 此阶段的边界操作
            await validate(session, value, "openai_chat", stage=stage)
        # 核对 rejected.value.status_code、expected_code 满足 no_excerpt_without_match_or_output 的预期契约
        assert rejected.value.status_code == (413 if expected_code == "CONTENT_INPUT_TOO_LARGE" else 400)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 value、validate、session、stage 满足 no_excerpt_without_match_or_output 的预期契约
        assert await validate(session, value, "openai_chat", stage=stage) == value
    # 输出暂缓不序列化；实际改写后超限保留第二次判长，其余场景只处理原始文本一次。
    assert session.added[0].masked_excerpt is None
    # 核对 session.added[索引].error_code、expected_code、session.added 满足 no_excerpt_without_match_or_output 的预期契约
    assert session.added[0].error_code == expected_code
    # 为 no_excerpt_without_match_or_output 准备 expected_calls 场景数据
    expected_calls = 0 if scenario in {"output-deferred", "disabled"} else 2 if scenario == "expanding-mask" else 1
    # 核对 expected_calls、len、serialized_chars 满足 no_excerpt_without_match_or_output 的预期契约
    assert len(serialized_chars) == expected_calls


@pytest.mark.parametrize("source", ("cel", "cloud", "local_llm"))
@pytest.mark.parametrize("action", ("log", "block"))
async def test_detector_returns_reuse_bounded_prefix(
    source: str, action: str, serialized_chars: list[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    """CEL 短路和云/本地最终返回均携带同一前缀，服务调用仍独立执行。"""
    # 服务只返回合成决策，不发网络请求；CEL 继续使用实际编译和执行器。
    cloud = AsyncMock(return_value=[(SimpleNamespace(id=4), {"decision": action, "severity": "high"})])
    # 为 detector_returns_reuse_bounded_prefix 准备 local 场景数据
    local = AsyncMock(return_value=(SimpleNamespace(id="local:5"), {"decision": action, "severity": "high"}))
    # 为 detector_returns_reuse_bounded_prefix 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 为 detector_returns_reuse_bounded_prefix 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 为 detector_returns_reuse_bounded_prefix 准备 value 场景数据
    value = body("openai_chat", SECRET + "x" * 65536)
    # 为 detector_returns_reuse_bounded_prefix 准备 expected 场景数据
    expected = serialized(value)
    # 为 detector_returns_reuse_bounded_prefix 准备 cel_rule 场景数据
    cel_rule = SimpleNamespace(id=2, expression=f'content.contains("{SECRET}")', action=action, severity="high")
    # 保留 result 的实际执行结果，供 detector_returns_reuse_bounded_prefix 核对行为
    result = await evaluate(
        value,
        active_policy=policy(
            max_content_chars=1_000_000,
            regex_enabled=False,
            cel_enabled=source == "cel",
            cloud_enabled=source == "cloud",
            local_llm_enabled=source == "local_llm",
        ),
        cel=[cel_rule] if source == "cel" else [],
    )
    # 结果只持有有界前缀，writer 保留决策与原始输入哈希。
    assert result.action == action
    # 核对 result._audit_excerpt、expected 满足 detector_returns_reuse_bounded_prefix 的预期契约
    assert result._audit_excerpt == expected[:512]
    # 为 detector_returns_reuse_bounded_prefix 准备 session 场景数据
    session = Session()
    # 等待 write 完成 test_detector_returns_reuse_bounded_prefix 此阶段的边界操作
    await write(session, result)
    # 核对 serialized_chars、len、expected 满足 detector_returns_reuse_bounded_prefix 的预期契约
    assert serialized_chars == [len(expected)]
    # 核对 session.added[索引].masked_excerpt、expected、session.added 满足 detector_returns_reuse_bounded_prefix 的预期契约
    assert session.added[0].masked_excerpt == expected[:512]
    # 核对 session.added[索引].content_hash、hashlib.sha256(…).hexdigest、sessi… 满足 detector_returns_reuse_bounded_prefix 的预期…
    assert session.added[0].content_hash == hashlib.sha256(expected.encode("utf-8")).hexdigest()
    # 不得通过省略外部检查取得这项收益，未启用来源也不能被额外调用。
    if source == "cloud":
        # 核对 detector_returns_reuse_bounded_prefix 的调用或失败契约，防止仅返回成功而漏验副作用
        cloud.assert_awaited_once()
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 detector_returns_reuse_bounded_prefix 的调用或失败契约，防止仅返回成功而漏验副作用
        cloud.assert_not_awaited()
    # 依据 source 区分处理路径，保证 test_detector_returns_reuse_bounded_prefix 只执行适用分支
    if source == "local_llm":
        # 核对 detector_returns_reuse_bounded_prefix 的调用或失败契约，防止仅返回成功而漏验副作用
        local.assert_awaited_once()
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 detector_returns_reuse_bounded_prefix 的调用或失败契约，防止仅返回成功而漏验副作用
        local.assert_not_awaited()


@pytest.mark.parametrize("source", ("regex", "cel"))
async def test_failed_rule_keeps_audit_excerpt(source: str, serialized_chars: list[int]) -> None:
    """规则执行失败后的 fail-closed 返回仍保留旧正文证据和稳定错误码。"""
    # 解析失败应命中独立失败分支，不能绕过审计或触发后续服务。
    value = body("openai_chat", SECRET)
    # 为 failed_rule_keeps_audit_excerpt 准备 expected 场景数据
    expected = serialized(value)
    # 保留 result 的实际执行结果，供 failed_rule_keeps_audit_excerpt 核对行为
    result = await evaluate(
        value,
        active_policy=policy(regex_enabled=source == "regex", cel_enabled=source == "cel", llm_failure_mode="block"),
        detection=[rule(1, "[", "block")] if source == "regex" else [],
        cel=[SimpleNamespace(id=2, expression="[", action="block", severity="high")] if source == "cel" else [],
    )
    # 失败匹配仍有实际正文，内部前缀不改变错误快照的来源或动作。
    assert result.action == "block"
    # 核对 result.error_code、source 满足 failed_rule_keeps_audit_excerpt 的预期契约
    assert result.error_code == ("content_rule_invalid" if source == "regex" else "cel_rule_evaluation_failed")
    # 核对 result._audit_excerpt、expected 满足 failed_rule_keeps_audit_excerpt 的预期契约
    assert result._audit_excerpt == expected[:512]
    # 为 failed_rule_keeps_audit_excerpt 准备 session 场景数据
    session = Session()
    # 等待 write 完成 test_failed_rule_keeps_audit_excerpt 此阶段的边界操作
    await write(session, result)
    # 核对 serialized_chars、len、expected 满足 failed_rule_keeps_audit_excerpt 的预期契约
    assert serialized_chars == [len(expected)]
    # 核对 session.added[索引].masked_excerpt、expected、session.added 满足 failed_rule_keeps_audit_excerpt 的预期契约
    assert session.added[0].masked_excerpt == expected[:512]


@pytest.mark.parametrize("value", ("", False, 0, {}, None))
async def test_writer_never_recreates_a_missing_excerpt(value: Any, serialized_chars: list[int]) -> None:
    """Only the bounded excerpt supplied by the evaluator may be persisted."""
    result = safety.ContentSafetyEvaluation(value, "log", "high", ["regex:1"], "a" * 64, 0)
    session = Session()
    await write(session, result)
    assert serialized_chars == []
    assert session.added[0].masked_excerpt is None


def test_internal_prefix_preserves_repr_equality_and_positional_pattern() -> None:
    """内部派生前缀不进入表示或业务相等比较，也不改变位置匹配字段。"""
    # 同一业务结果的派生前缀不同，不应造成日志泄露或结果比较差异。
    result = safety.ContentSafetyEvaluation({}, "log", None, ["regex:1"], "a" * 64, 0)
    # 为 internal_prefix_preserves_repr_equality_and_positional_pattern 准备 cached 场景数据
    cached = replace(result, _audit_excerpt="private-prefix")
    # 核对 cached、result、repr 满足 internal_prefix_preserves_repr_equality_and_positional_pattern 的预期契约
    assert cached == result and repr(cached) == repr(result)
    # 核对 repr、cached 满足 internal_prefix_preserves_repr_equality_and_positional_pattern 的预期契约
    assert "private-prefix" not in repr(cached)
    # 为 internal_prefix_preserves_repr_equality_and_positional_pattern 准备 prefix_field 场景数据
    prefix_field = next(item for item in fields(result) if item.name == "_audit_excerpt")
    # 核对 prefix_field.kw_only、prefix_field.compare、prefix_field.repr 满足 internal_prefix_preserves_repr_equality_and_pos…
    assert prefix_field.kw_only and not prefix_field.compare and not prefix_field.repr
    # 核对 safety.ContentSafetyEvaluation.__match_args__ 满足 internal_prefix_preserves_repr_equality_and_positional_patter…
    assert "_audit_excerpt" not in safety.ContentSafetyEvaluation.__match_args__


async def test_request_prefixes_remain_independent(serialized_chars: list[int]) -> None:
    """不同企业结果交错写入时，各自前缀、哈希和身份不能串用。"""
    # 先产生两个结果再反序写事件，能识别错误的共享最近一次前缀缓存。
    active = policy(max_content_chars=1_000_000)
    # 为 request_prefixes_remain_independent 准备 first_value 场景数据
    first_value = body("openai_chat", SECRET + " first " + "x" * 65536)
    # 为 request_prefixes_remain_independent 准备 second_value 场景数据
    second_value = body("openai_chat", SECRET + " second " + "中" * 65536)
    # 为 request_prefixes_remain_independent 准备 first 场景数据
    first = await evaluate(first_value, active_policy=active, detection=[rule(1, SECRET, "log")], enterprise_id=7)
    # 为 request_prefixes_remain_independent 准备 second 场景数据
    second = await evaluate(second_value, active_policy=active, detection=[rule(2, SECRET, "log")], enterprise_id=8)
    # 为 request_prefixes_remain_independent 准备 (first_session, second_session) 场景数据
    first_session, second_session = Session(), Session()
    # 等待 write 完成 test_request_prefixes_remain_independent 此阶段的边界操作
    await write(second_session, second, enterprise_id=8)
    # 等待 write 完成 test_request_prefixes_remain_independent 此阶段的边界操作
    await write(first_session, first, enterprise_id=7)
    # 每次评估只序列化自己的正文，两个 writer 都不增加完整副本。
    assert serialized_chars == [len(serialized(first_value)), len(serialized(second_value))]
    # 核对 first_session.added[索引].masked_excerpt、first_session.added、seria… 满足 request_prefixes_remain_independent 的预期契约
    assert first_session.added[0].masked_excerpt == serialized(first_value)[:512]
    # 核对 second_session.added[索引].masked_excerpt、second_session.added、ser… 满足 request_prefixes_remain_independent 的预期契约
    assert second_session.added[0].masked_excerpt == serialized(second_value)[:512]
    # 核对 first_session.added[索引].enterprise_id、second_session.added[索引].e… 满足 request_prefixes_remain_independent 的预期契约
    assert first_session.added[0].enterprise_id == 7 and second_session.added[0].enterprise_id == 8


@pytest.mark.parametrize("value,matched", ((None, ["regex:1"]), ({"content": SECRET}, [])))
async def test_internal_prefix_cannot_override_excerpt_conditions(
    value: Any, matched: list[str], serialized_chars: list[int]
) -> None:
    """携带内部前缀也不能为无正文或无命中的结果新增审计摘录。"""
    # 即使旧调用方显式传入前缀，writer 仍先遵守已有记录条件。
    result = safety.ContentSafetyEvaluation(value, "log", None, matched, "a" * 64, 0, _audit_excerpt="unused-prefix")
    # 为 internal_prefix_cannot_override_excerpt_conditions 准备 session 场景数据
    session = Session()
    # 等待 write 完成 test_internal_prefix_cannot_override_excerpt_conditions 此阶段的边界操作
    await write(session, result)
    # 核对 serialized_chars、session.added[索引].masked_excerpt、session.added 满足 internal_prefix_cannot_override_excerpt_con…
    assert serialized_chars == [] and session.added[0].masked_excerpt is None
