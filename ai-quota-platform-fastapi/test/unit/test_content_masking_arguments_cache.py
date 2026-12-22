"""工具参数在单次脱敏内复用解析，保留规则执行、原文格式与失败边界。"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 使用合成协议正文和解析器计数，不通过耗时或并发请求判断正确性。
from copy import deepcopy

# 装配 hashlib 依赖，使 test_content_masking_arguments_cache 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_content_masking_arguments_cache 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_masking_arguments_cache 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_masking_arguments_cache 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, Mock 依赖，使 test_content_masking_arguments_cache 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 pytest 依赖，使 test_content_masking_arguments_cache 使用标准接口完成其职责
import pytest

# 真实评估入口执行规则循环，已有策略替身隔离数据库和外部检测服务。
from app.domains.integrations import content_masking as masking

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety
from test.support.content_events import collect_content_event

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session


# 只为字符串参数协议设计解析复用；结构化协议另作无收益对照。
OPENAI_PROTOCOLS = ("openai_chat", "openai_responses")


def mask_rule(rule_id: int, pattern: str, replacement: str = "[MASK]", *, priority: int = 0) -> SimpleNamespace:
    """构造有明确身份与优先级的独立前置规则。"""
    # 各规则必须照常保留命中计数、配置指纹和生效顺序。
    return SimpleNamespace(
        id=rule_id,
        name=f"synthetic-{rule_id}",
        rule_type="regex",
        mask_mode="full",
        pattern=pattern,
        replacement=replacement,
        priority=priority,
        is_active=True,
        action="mask",
        severity="high",
    )


def unmatched_rules(count: int = 24) -> list[SimpleNamespace]:
    """生成不会匹配测试正文的规则，以观察相同参数跨规则的重复工作。"""
    # 优先级递减，计数优化不能省略任何一条规则。
    return [mask_rule(index + 1, f"missing-marker-{index:02d}", priority=count - index) for index in range(count)]


def body(protocol: str, arguments: list[str]) -> dict[str, Any]:
    """构造三协议支持的工具调用，模型、函数名和调用标识保持不变。"""
    # OpenAI 参数是字符串；Anthropic 原本就是结构化对象，不需要重复 JSON 解析。
    if protocol == "openai_chat":
        # 将 text、index、enumerate、arguments 交还调用方，作为 body 的处理结果
        return {
            "model": "synthetic",
            "messages": [
                {
                    "role": "assistant",
                    "content": "ordinary text",
                    "tool_calls": [
                        {
                            "id": f"call-{index}",
                            "type": "function",
                            "function": {"name": "synthetic", "arguments": text},
                        }
                        for index, text in enumerate(arguments)
                    ],
                }
            ],
        }
    # 根据 protocol 识别可提前完成的路径，避免继续执行后续步骤
    if protocol == "openai_responses":
        # 将 text、index、enumerate、arguments 交还调用方，作为 body 的处理结果
        return {
            "model": "synthetic",
            "instructions": "ordinary text",
            "input": [
                {"type": "function_call", "call_id": f"call-{index}", "name": "synthetic", "arguments": text}
                for index, text in enumerate(arguments)
            ],
        }
    # 将 json.loads、text、index、enumerate、arguments 交还调用方，作为 body 的处理结果
    return {
        "model": "synthetic",
        "messages": [
            {
                "role": "assistant",
                "content": [
                    {"type": "tool_use", "id": f"call-{index}", "name": "synthetic", "input": json.loads(text)}
                    for index, text in enumerate(arguments)
                ],
            }
        ],
    }


@pytest.fixture
def argument_loads(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """仅计数脱敏模块调用的真实解析器，不修改全局 JSON 模块。"""
    # 替换模块引用而非 json.loads 本身，评估序列化和测试预期值不进入计数。
    parser = Mock(wraps=json.loads)
    # 为 argument_loads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(masking, "json", SimpleNamespace(loads=parser, dumps=json.dumps))
    # 将 parser 交还调用方，作为 argument_loads 的处理结果
    return parser


async def evaluate(
    value: Any,
    protocol: str,
    rules: list[SimpleNamespace],
    *,
    active_policy: SimpleNamespace | None = None,
    enterprise_id: int = 7,
) -> safety.ContentSafetyEvaluation:
    """运行真实前置脱敏，显式提供规则避免访问业务数据库。"""
    # None 会话能暴露意外查询；本测试不启用真实云或本地 LLM 服务。
    return await safety.evaluate_content(
        None,
        enterprise_id=enterprise_id,
        protocol=protocol,
        model="synthetic",
        stage="input",
        value=value,
        policy=active_policy or policy(regex_enabled=False, max_content_chars=1_000_000),
        masking_rules=rules,
        detection_rules=[],
        cel_rules=[],
        provider_configs=[],
    )


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
async def test_each_unchanged_argument_is_parsed_once_per_evaluation(protocol: str, argument_loads: Mock) -> None:
    """24 条规则和 4 个不同参数只解析 4 次，全部规则仍执行且未命中正文原样返回。"""
    # 参数内容各不相同，避免把同一规则内重复工具调用去重误算成跨规则收益。
    arguments = [json.dumps({"id": index, "query": "ordinary text"}, indent=2) for index in range(4)]
    # 为 each_unchanged_argument_is_parsed_once_per_evaluation 准备 value 场景数据
    value = body(protocol, arguments)
    # 为 each_unchanged_argument_is_parsed_once_per_evaluation 准备 original 场景数据
    original = deepcopy(value)
    # 保留 result 的实际执行结果，供 each_unchanged_argument_is_parsed_once_per_evaluation 核对行为
    result = await evaluate(value, protocol, unmatched_rules())
    # 操作次数是确定证据，不能只断言最后内容相同而漏掉重复工作。
    assert argument_loads.call_count == 4
    # 核对 set、arguments、call.args、argument_loads.call_args_list 满足 each_unchanged_argument_is_parsed_once_per_evaluation…
    assert {call.args[0] for call in argument_loads.call_args_list} == set(arguments)
    # 原有零命中返回身份与独立规则覆盖记录都必须保留。
    assert result.output is value and value == original and result.action == "allow"
    # 核对 result.coverage 满足 each_unchanged_argument_is_parsed_once_per_evaluation 的预期契约
    assert result.coverage is not None
    # 为 each_unchanged_argument_is_parsed_once_per_evaluation 准备 detector 场景数据
    detector = result.coverage["detectors"][0]
    # 核对 detector 满足 each_unchanged_argument_is_parsed_once_per_evaluation 的预期契约
    assert detector["rules_checked"] == 24 and detector["replacements"] == 0 and detector["status"] == "passed"


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
async def test_continually_changed_arguments_have_no_false_hits(protocol: str, argument_loads: Mock) -> None:
    """每条规则改写全部参数时仍解析每个新版本，不能为了计数收益跳过规则。"""
    # 各参数带独立 ID；所有阶段都产生不同原文，所以这类请求没有解析次数收益。
    value = body(protocol, [json.dumps({"id": index, "a": "stage-00"}) for index in range(4)])
    # 按此处筛选与映射规则准备 rules，限定后续处理的数据范围
    rules = [
        mask_rule(index + 1, f"stage-{index:02d}", f"stage-{index + 1:02d}", priority=24 - index) for index in range(24)
    ]
    # 保留 result 的实际执行结果，供 continually_changed_arguments_have_no_false_hits 核对行为
    result = await evaluate(value, protocol, rules)
    # 核对 argument_loads.call_count 满足 continually_changed_arguments_have_no_false_hits 的预期契约
    assert argument_loads.call_count == 96
    # 核对 json.loads、text、index、tool_arguments、result.output 满足 continually_changed_arguments_have_no_false_hits 的预期契约
    assert [json.loads(text) for text in tool_arguments(result.output, protocol)] == [
        {"id": index, "a": "stage-24"} for index in range(4)
    ]
    # 核对 result.coverage 满足 continually_changed_arguments_have_no_false_hits 的预期契约
    assert result.coverage is not None and result.coverage["detectors"][0]["replacements"] == 96


def tool_arguments(value: Any, protocol: str) -> list[str]:
    """从输出取出参数字符串，独立验证格式和连续改写结果。"""
    # 只读取已知合成输入的工具字段，不借助生产解析逻辑生成预期值。
    if protocol == "openai_chat":
        # 将 item、value 交还调用方，作为 tool_arguments 的处理结果
        return [item["function"]["arguments"] for item in value["messages"][0]["tool_calls"]]
    # 将 item、value 交还调用方，作为 tool_arguments 的处理结果
    return [item["arguments"] for item in value["input"]]


@pytest.fixture
def created_caches(monkeypatch: pytest.MonkeyPatch) -> list[masking.MaskingArgumentCache]:
    """保留实际缓存对象引用以核对阶段释放，不替换它的解析或清理实现。"""
    # 每次调用工厂仍创建独立生产对象，测试仅观察生命周期。
    original = safety.MaskingArgumentCache
    # 为 created_caches 准备 created 场景数据
    created: list[masking.MaskingArgumentCache] = []

    def create() -> masking.MaskingArgumentCache:
        """记录当前评估创建的状态。"""
        # 不读取或更改任何解析数据，工厂不会提供跨请求共享实例。
        cache = original()
        # 通过 created.append 维护 create 的阶段集合，使后续成员处理基于最新状态
        created.append(cache)
        # 将 cache 交还调用方，作为 create 的处理结果
        return cache

    # 仅替换评估入口的构造器引用，mask_input 的缓存类型和行为保持真实。
    monkeypatch.setattr(safety, "MaskingArgumentCache", create)
    # 将 created 交还调用方，作为 created_caches 的处理结果
    return created


def assert_released(caches: list[masking.MaskingArgumentCache]) -> None:
    """核对所有已观察状态都不再持有参数原文与解析树。"""
    # 保留测试引用仍应为空；不能仅依赖函数返回后对象可能被 GC 回收。
    assert len(caches) == 1
    # 核对 caches[索引]._parsed、caches[索引]._characters、caches 满足 assert_released 的预期契约
    assert caches[0]._parsed is None and caches[0]._characters == 0


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
async def test_changed_arguments_are_parsed_again_in_priority_order(protocol: str, argument_loads: Mock) -> None:
    """后续规则匹配上一条改写的产物，新参数版本不能命中旧解析树。"""
    # 输入顺序故意与优先级不同，复用不能改变真实排序和规则覆盖。
    original_text = '{ "query": "secret" }'
    # 为 changed_arguments_are_parsed_again_in_priority_order 准备 value 场景数据
    value = body(protocol, [original_text])
    # 为 changed_arguments_are_parsed_again_in_priority_order 准备 original 场景数据
    original = deepcopy(value)
    # 为 changed_arguments_are_parsed_again_in_priority_order 准备 rules 场景数据
    rules = [
        mask_rule(2, "safe", "finished", priority=10),
        mask_rule(1, "secret", "safe", priority=20),
        mask_rule(3, "missing", priority=0),
    ]
    # 保留 result 的实际执行结果，供 changed_arguments_are_parsed_again_in_priority_order 核对行为
    result = await evaluate(value, protocol, rules)
    # 原文、第一次产物与第二次产物分别解析；任何错误复用都会破坏下一条匹配。
    assert [call.args[0] for call in argument_loads.call_args_list] == [
        original_text,
        '{"query":"safe"}',
        '{"query":"finished"}',
    ]
    # 核对 tool_arguments、result.output、protocol 满足 changed_arguments_are_parsed_again_in_priority_order 的预期契约
    assert tool_arguments(result.output, protocol) == ['{"query":"finished"}']
    # 核对 value、original、result.action、result.matched_paths 满足 changed_arguments_are_parsed_again_in_priority_order 的预期契约
    assert value == original and result.action == "mask" and result.matched_paths == ["mask:1", "mask:2"]
    # 核对 result.coverage 满足 changed_arguments_are_parsed_again_in_priority_order 的预期契约
    assert result.coverage is not None
    # 核对 result.coverage 满足 changed_arguments_are_parsed_again_in_priority_order 的预期契约
    assert result.coverage["detectors"][0]["rules_checked"] == 3
    # 核对 result.coverage 满足 changed_arguments_are_parsed_again_in_priority_order 的预期契约
    assert result.coverage["detectors"][0]["replacements"] == 2


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
@pytest.mark.parametrize("text,expected_parses", [('{"a":"secret"}', 1), ('{ "a": "secret" }', 2)])
async def test_same_text_replacement_retains_match_evidence(
    protocol: str,
    text: str,
    expected_parses: int,
    argument_loads: Mock,
) -> None:
    """替换成相同文本也保留实际匹配数；格式规范化造成的新字符串按新键解析。"""
    # 参数值相同不代表没有命中，不能为减少解析把规则结果改成零替换。
    rules = [
        mask_rule(1, "secret", "secret", priority=20),
        mask_rule(2, "secret", "secret", priority=10),
        mask_rule(3, "missing"),
    ]
    # 保留 result 的实际执行结果，供 same_text_replacement_retains_match_evidence 核对行为
    result = await evaluate(body(protocol, [text]), protocol, rules)
    # 两条规则都命中，最终仍按旧格式规则输出紧凑 JSON。
    assert argument_loads.call_count == expected_parses
    # 核对 tool_arguments、result.output、protocol 满足 same_text_replacement_retains_match_evidence 的预期契约
    assert tool_arguments(result.output, protocol) == ['{"a":"secret"}']
    # 核对 result.matched_paths、result.action 满足 same_text_replacement_retains_match_evidence 的预期契约
    assert result.matched_paths == ["mask:1", "mask:2"] and result.action == "mask"
    # 核对 result.coverage 满足 same_text_replacement_retains_match_evidence 的预期契约
    assert result.coverage is not None and result.coverage["detectors"][0]["replacements"] == 2


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
async def test_cache_key_is_full_original_text(protocol: str, argument_loads: Mock) -> None:
    """等价 JSON 的不同原文分别解析，未命中时保留各自空格、重复键和转义。"""
    # 函数名和调用标识相同也不能使不同参数文本相互覆盖。
    texts = ['{ "a": "ordinary", "a": "last" }', '{"a":"last"}', '{"a":"中文\\n🙂"}']
    # 为 cache_key_is_full_original_text 准备 value 场景数据
    value = body(protocol, texts)
    # 为 cache_key_is_full_original_text 准备 calls 场景数据
    calls = value["messages"][0]["tool_calls"] if protocol == "openai_chat" else value["input"]
    # 逐轮处理 calls，使 test_cache_key_is_full_original_text 按声明的范围推进
    for item in calls:
        # 标识不参与缓存身份，也不得作为内容字段被改写。
        item["id" if protocol == "openai_chat" else "call_id"] = "same-call"
    # 保留 result 的实际执行结果，供 cache_key_is_full_original_text 核对行为
    result = await evaluate(value, protocol, unmatched_rules(3))
    # 返回原对象和逐个原文，不能返回缓存解析对象或其规范化序列化结果。
    assert result.output is value and tool_arguments(result.output, protocol) == texts
    # 核对 texts、call.args、argument_loads.call_args_list 满足 cache_key_is_full_original_text 的预期契约
    assert [call.args[0] for call in argument_loads.call_args_list] == texts


@pytest.mark.parametrize("text", ["null", "true", "17", "[]", '[null,12,"中文🙂",{"a":"ordinary"}]'])
async def test_successful_json_values_are_reusable(text: str, argument_loads: Mock) -> None:
    """null、标量及嵌套容器都复用成功解析，不能按结果真值判断是否命中。"""
    # 这些参数都未命中，原有标量支持与原文返回行为不应变化。
    value = body("openai_chat", [text])
    # 保留 result 的实际执行结果，供 successful_json_values_are_reusable 核对行为
    result = await evaluate(value, "openai_chat", unmatched_rules(3))
    # 核对 argument_loads.call_count、result.output、value 满足 successful_json_values_are_reusable 的预期契约
    assert argument_loads.call_count == 1 and result.output is value
    # 核对 tool_arguments、result.output、text 满足 successful_json_values_are_reusable 的预期契约
    assert tool_arguments(result.output, "openai_chat") == [text]


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
async def test_reused_parse_tree_is_not_mutated(protocol: str, argument_loads: Mock) -> None:
    """一次缓存命中产生新改写对象，不能修改缓存树或传入正文。"""
    # 缓存原文先经未命中规则，第二条命中才会暴露原地修改造成的污染。
    parsed_references: list[Any] = []

    def record(text: str) -> Any:
        """保留标准库返回对象的测试引用。"""
        # 只观测解析器真实结果，不能改写它来模拟缓存正确性。
        parsed = json.loads(text)
        # 通过 parsed_references.append 维护 record 的阶段集合，使后续成员处理基于最新状态
        parsed_references.append(parsed)
        # 将 parsed 交还调用方，作为 record 的处理结果
        return parsed

    # 为 reused_parse_tree_is_not_mutated 准备 argument_loads.side_effect 场景数据
    argument_loads.side_effect = record
    # 为 reused_parse_tree_is_not_mutated 准备 parsed 场景数据
    parsed = {"secret": [{"a": "secret", "values": [True, None, 17]}, "中文🙂 secret"]}
    # 生成 text 的传输或持久化表示，保持边界上的数据形状明确
    text = json.dumps(parsed, ensure_ascii=False)
    # 为 reused_parse_tree_is_not_mutated 准备 value 场景数据
    value = body(protocol, [text])
    # 为 reused_parse_tree_is_not_mutated 准备 original 场景数据
    original = deepcopy(value)
    # 为 reused_parse_tree_is_not_mutated 准备 rules 场景数据
    rules = [
        mask_rule(1, "missing", priority=30),
        mask_rule(2, "secret", "safe", priority=20),
        mask_rule(3, "safe", "finished", priority=10),
    ]
    # 保留 result 的实际执行结果，供 reused_parse_tree_is_not_mutated 核对行为
    result = await evaluate(value, protocol, rules)
    # 第二次真实解析针对 safe 版本，原解析树、键名与数值类型均保持原值。
    assert argument_loads.call_count == 2 and parsed_references[0] == parsed
    # 核对 value、original、result.matched_paths 满足 reused_parse_tree_is_not_mutated 的预期契约
    assert value == original and result.matched_paths == ["mask:2", "mask:3"]
    # 核对 json.loads、tool_arguments、result.output、protocol 满足 reused_parse_tree_is_not_mutated 的预期契约
    assert json.loads(tool_arguments(result.output, protocol)[0]) == {
        "secret": [{"a": "finished", "values": [True, None, 17]}, "中文🙂 finished"],
    }


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
@pytest.mark.parametrize("length,expected_parses", [(65_535, 1), (65_536, 1), (65_537, 3)])
async def test_argument_character_admission_is_inclusive(
    protocol: str,
    length: int,
    expected_parses: int,
    argument_loads: Mock,
) -> None:
    """原文字符上限精确准入，超限参数仍完整接受和处理。"""
    # 包含 JSON 引号的有效原文恰好位于边界，不能截断或改变请求限制。
    text = '"' + "ordinary"[0] * (length - 2) + '"'
    # 为 argument_character_admission_is_inclusive 准备 value 场景数据
    value = body(protocol, [text])
    # 保留 result 的实际执行结果，供 argument_character_admission_is_inclusive 核对行为
    result = await evaluate(value, protocol, unmatched_rules(3))
    # 核对 length、argument_loads.call_count、expected_parses、len、text 满足 argument_character_admission_is_inclusive 的预期契约
    assert len(text) == length and argument_loads.call_count == expected_parses
    # 核对 result.output、value、result.error_code 满足 argument_character_admission_is_inclusive 的预期契约
    assert result.output is value and result.error_code is None


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
async def test_entry_limit_preserves_existing_hits(protocol: str, argument_loads: Mock) -> None:
    """32 项填满后旧项仍命中，第 33 项在每条规则中按原路径解析。"""
    # 33 个不同参数和 3 条规则固定规模；准入限制不能拒绝额外工具调用。
    arguments = [json.dumps({"id": index}) for index in range(33)]
    # 为 entry_limit_preserves_existing_hits 准备 value 场景数据
    value = body(protocol, arguments)
    # 保留 result 的实际执行结果，供 entry_limit_preserves_existing_hits 核对行为
    result = await evaluate(value, protocol, unmatched_rules(3))
    # 核对 argument_loads.call_count、result.output、value、result.error_code 满足 entry_limit_preserves_existing_hits 的预期契约
    assert argument_loads.call_count == 35 and result.output is value and result.error_code is None
    # 核对 result.coverage 满足 entry_limit_preserves_existing_hits 的预期契约
    assert result.coverage is not None and result.coverage["detectors"][0]["rules_checked"] == 3


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
async def test_total_character_budget_does_not_reject_input(protocol: str, argument_loads: Mock) -> None:
    """累计预算只能容纳前两个参数，其余参数仍逐规则完整解析。"""
    # 四个参数各约 22K 字符，前两项占约 44K，第三项会超过 65,536。
    arguments = [json.dumps({"id": index, "a": "ordinary"[0] * 22_000}) for index in range(4)]
    # 为 total_character_budget_does_not_reject_input 准备 value 场景数据
    value = body(protocol, arguments)
    # 保留 result 的实际执行结果，供 total_character_budget_does_not_reject_input 核对行为
    result = await evaluate(value, protocol, unmatched_rules())
    # 核对 argument_loads.call_count、result.output、value、result.error_code 满足 total_character_budget_does_not_reject_inpu…
    assert argument_loads.call_count == 50 and result.output is value and result.error_code is None


def test_failed_parse_is_not_cached(argument_loads: Mock) -> None:
    """解析异常不复用，也不破坏同一状态中已有的成功解析。"""
    # 连续两次非法输入都调用真实解析器，成功条目仍按原文命中。
    cache = masking.MaskingArgumentCache()
    # 为 failed_parse_is_not_cached 准备 first 场景数据
    first = cache.parse('{"a":"ordinary"}')
    # 逐轮处理 range，使 test_failed_parse_is_not_cached 按声明的范围推进
    for _ in range(2):
        # 原异常类型和来源必须保留，不能用空对象代替非法 JSON。
        with pytest.raises(json.JSONDecodeError):
            # 调用 cache.parse 完成 test_failed_parse_is_not_cached 此阶段的边界操作
            cache.parse("{")
    # 核对 first、argument_loads.call_count、cache.parse 满足 failed_parse_is_not_cached 的预期契约
    assert cache.parse('{"a":"ordinary"}') is first and argument_loads.call_count == 3
    # 测试主动结束其独立生命周期，不把解析材料保留给后续用例。
    cache.clear()


@pytest.mark.parametrize(
    "protocol,rule_count,expected_parses",
    [
        ("openai_chat", 0, 0),
        ("openai_chat", 1, 1),
        ("openai_responses", 1, 1),
        ("anthropic_messages", 3, 0),
    ],
)
async def test_inapplicable_paths_do_not_create_cache(
    protocol: str,
    rule_count: int,
    expected_parses: int,
    argument_loads: Mock,
    created_caches: list[masking.MaskingArgumentCache],
) -> None:
    """零规则、单规则与结构化参数协议不分配共享解析状态。"""
    # 条件在筛选有效规则之后判断，不增加无复用收益路径的状态成本。
    value = body(protocol, ['{"a":"ordinary"}'])
    # 保留 result 的实际执行结果，供 inapplicable_paths_do_not_create_cache 核对行为
    result = await evaluate(value, protocol, unmatched_rules(rule_count))
    # 核对 created_caches、argument_loads.call_count、expected_parses、result.… 满足 inapplicable_paths_do_not_create_cache 的预…
    assert created_caches == [] and argument_loads.call_count == expected_parses and result.output is value


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
async def test_cache_eligibility_counts_only_active_rules(
    protocol: str,
    argument_loads: Mock,
    created_caches: list[masking.MaskingArgumentCache],
) -> None:
    """已停用规则不参与复用准入，也不能触发其配置错误或匹配。"""
    # 只有一条有效规则；另一条停用的非法规则不能使请求启用缓存。
    inactive = mask_rule(2, "[", priority=100)
    # 为 cache_eligibility_counts_only_active_rules 准备 inactive.is_active 场景数据
    inactive.is_active = False
    # 为 cache_eligibility_counts_only_active_rules 准备 value 场景数据
    value = body(protocol, ['{"a":"ordinary"}'])
    # 保留 result 的实际执行结果，供 cache_eligibility_counts_only_active_rules 核对行为
    result = await evaluate(value, protocol, [mask_rule(1, "missing"), inactive])
    # 核对 created_caches、argument_loads.call_count 满足 cache_eligibility_counts_only_active_rules 的预期契约
    assert created_caches == [] and argument_loads.call_count == 1
    # 核对 result.output、value、result.coverage 满足 cache_eligibility_counts_only_active_rules 的预期契约
    assert result.output is value and result.coverage is not None
    # 核对 result.coverage 满足 cache_eligibility_counts_only_active_rules 的预期契约
    assert result.coverage["detectors"][0]["rules_checked"] == 1


@pytest.mark.parametrize("value", ["secret", {"messages": [{"content": "secret"}]}])
async def test_protocol_eligibility_does_not_preempt_original_validation(
    value: Any,
    argument_loads: Mock,
    created_caches: list[masking.MaskingArgumentCache],
) -> None:
    """非字符串协议的既有校验仍在原位置执行，准入判断不能提前抛出新异常。"""
    # 非 HTTP 正常输入只用于兼容边界：原实现纯字符串正文不读取协议哈希。
    invalid_protocol: Any = []
    # 保留 result 的实际执行结果，供 protocol_eligibility_does_not_preempt_original_validation 核对行为
    result = await evaluate(
        value, invalid_protocol, [mask_rule(1, "secret", "safe", priority=10), mask_rule(2, "missing")]
    )
    # 核对 created_caches、argument_loads.call_count 满足 protocol_eligibility_does_not_preempt_original_validation 的预期契约
    assert created_caches == [] and argument_loads.call_count == 0
    # 依据 isinstance、value、str 区分处理路径，保证 test_protocol_eligibility_does_not_preempt_original_validation 只执行适用分支
    if isinstance(value, str):
        # 独立文本调用保留原来的确定性替换行为。
        assert result.output == "safe" and result.action == "mask"
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 结构化输入仍由 mask_input 的原校验捕获 TypeError 并按原错误策略阻断。
        assert result.output is None and result.error_code == "CONTENT_MASK_CONFIGURATION_INVALID"


async def test_no_arguments_never_parses_normal_text(
    argument_loads: Mock,
    created_caches: list[masking.MaskingArgumentCache],
) -> None:
    """纯文本请求不把普通正文送入参数解析器，临时条目字典保持空状态。"""
    # 多条规则仍匹配所有正常文本，只有实际工具参数才使用解析缓存。
    value = body("openai_chat", [])
    # 保留 result 的实际执行结果，供 no_arguments_never_parses_normal_text 核对行为
    result = await evaluate(value, "openai_chat", unmatched_rules())
    # 核对 result.output、value、argument_loads.call_count 满足 no_arguments_never_parses_normal_text 的预期契约
    assert result.output is value and argument_loads.call_count == 0
    # 核对 no_arguments_never_parses_normal_text 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_released(created_caches)


async def test_cache_does_not_cross_requests_or_enterprises(
    argument_loads: Mock,
    created_caches: list[masking.MaskingArgumentCache],
) -> None:
    """相同参数的两次评估各自解析，租户和规则修改在下一次调用立即生效。"""
    # 第一条规则未命中、第二条规则命中；两租户拥有不同的即时替换配置。
    value = body("openai_chat", ['{"a":"secret"}'])
    # 为 cache_does_not_cross_requests_or_enterprises 准备 first 场景数据
    first = await evaluate(
        value, "openai_chat", [mask_rule(1, "missing", priority=10), mask_rule(2, "secret", "first")]
    )
    # 为 cache_does_not_cross_requests_or_enterprises 准备 second 场景数据
    second = await evaluate(
        value, "openai_chat", [mask_rule(1, "missing", priority=10), mask_rule(2, "secret", "second")], enterprise_id=8
    )
    # 核对 argument_loads.call_count、len、created_caches 满足 cache_does_not_cross_requests_or_enterprises 的预期契约
    assert argument_loads.call_count == 2 and len(created_caches) == 2 and created_caches[0] is not created_caches[1]
    # 核对 tool_arguments、first.output 满足 cache_does_not_cross_requests_or_enterprises 的预期契约
    assert tool_arguments(first.output, "openai_chat") == ['{"a":"first"}']
    # 核对 tool_arguments、second.output 满足 cache_does_not_cross_requests_or_enterprises 的预期契约
    assert tool_arguments(second.output, "openai_chat") == ['{"a":"second"}']
    # 核对 all、cache、created_caches、cache._parsed、cache._characters 满足 cache_does_not_cross_requests_or_enterprises 的预期契约
    assert all(cache._parsed is None and cache._characters == 0 for cache in created_caches)


@pytest.mark.parametrize(
    "termination", ["success", "invalid_arguments", "invalid_configuration", "oversize", "unexpected_error"]
)
async def test_cache_is_released_on_every_stage_exit(
    termination: str,
    argument_loads: Mock,
    created_caches: list[masking.MaskingArgumentCache],
) -> None:
    """成功、拒绝和未被业务处理器捕获的异常都清空已经解析的状态。"""
    # 非成功样例先读入一个合法参数，再在后续处理失败，避免只测试空缓存。
    texts = ['{"a":"x"}']
    # 为 cache_is_released_on_every_stage_exit 准备 rules 场景数据
    rules = unmatched_rules(2)
    # 为 cache_is_released_on_every_stage_exit 准备 active 场景数据
    active = policy(regex_enabled=False, max_content_chars=1_000_000)
    # 为 cache_is_released_on_every_stage_exit 准备 expected_error 场景数据
    expected_error = None
    # 依据 termination 区分处理路径，保证 test_cache_is_released_on_every_stage_exit 只执行适用分支
    if termination == "invalid_arguments":
        # 通过 texts.append 维护 test_cache_is_released_on_every_stage_exit 的阶段集合，使后续成员处理基于最新状态
        texts.append("{")
        # 为 cache_is_released_on_every_stage_exit 准备 expected_error 场景数据
        expected_error = "CONTENT_MASK_CONTENT_UNSUPPORTED"
    # 依据 termination 区分处理路径，保证 test_cache_is_released_on_every_stage_exit 只执行适用分支
    elif termination == "invalid_configuration":
        # 为 cache_is_released_on_every_stage_exit 准备 rules[1].pattern 场景数据
        rules[1].pattern = "["
        # 为 cache_is_released_on_every_stage_exit 准备 expected_error 场景数据
        expected_error = "CONTENT_MASK_CONFIGURATION_INVALID"
    # 依据 termination 区分处理路径，保证 test_cache_is_released_on_every_stage_exit 只执行适用分支
    elif termination == "oversize":
        # 第一条改写超限必须立即退出，不能让第二条再把文本缩短。
        rules = [mask_rule(1, "x", "z" * 2000, priority=10), mask_rule(2, "z+", "x")]
        # 为 cache_is_released_on_every_stage_exit 准备 active.max_content_chars 场景数据
        active.max_content_chars = 700
        # 为 cache_is_released_on_every_stage_exit 准备 expected_error 场景数据
        expected_error = "CONTENT_INPUT_TOO_LARGE"
    # 依据 termination 区分处理路径，保证 test_cache_is_released_on_every_stage_exit 只执行适用分支
    elif termination == "unexpected_error":
        # 通过 texts.append 维护 test_cache_is_released_on_every_stage_exit 的阶段集合，使后续成员处理基于最新状态
        texts.append('{"a":"later"}')
        # 为 cache_is_released_on_every_stage_exit 准备 failure 场景数据
        failure = RuntimeError("synthetic parser failure")

        def fail_later(text: str) -> Any:
            """在第二个参数传播原始未处理异常。"""
            # 第一个参数已经准入缓存，finally 必须清理它且不覆盖异常对象。
            if text == texts[1]:
                # 终止 fail_later 此条失败路径，将异常交给调用方决定后续处理
                raise failure
            # 将 json.loads、text 交还调用方，作为 fail_later 的处理结果
            return json.loads(text)

        # 为 cache_is_released_on_every_stage_exit 准备 argument_loads.side_effect 场景数据
        argument_loads.side_effect = fail_later
    # 为 cache_is_released_on_every_stage_exit 准备 value 场景数据
    value = body("openai_chat", texts)
    # 依据 termination 区分处理路径，保证 test_cache_is_released_on_every_stage_exit 只执行适用分支
    if termination == "unexpected_error":
        # 异常清理不能把未捕获异常转换成放行或另一个错误。
        with pytest.raises(RuntimeError) as raised:
            # 等待 evaluate 完成 test_cache_is_released_on_every_stage_exit 此阶段的边界操作
            await evaluate(value, "openai_chat", rules, active_policy=active)
        # 核对 raised.value、failure 满足 cache_is_released_on_every_stage_exit 的预期契约
        assert raised.value is failure
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 保留 result 的实际执行结果，供 cache_is_released_on_every_stage_exit 核对行为
        result = await evaluate(value, "openai_chat", rules, active_policy=active)
        # 核对 result.error_code、expected_error 满足 cache_is_released_on_every_stage_exit 的预期契约
        assert result.error_code == expected_error
        # 依据 expected_error 区分处理路径，保证 test_cache_is_released_on_every_stage_exit 只执行适用分支
        if expected_error is not None:
            # 早退不能返回之前规则产物；超限场景只执行第一条规则。
            assert result.output is None and result.action == "block"
        # 依据 termination 区分处理路径，保证 test_cache_is_released_on_every_stage_exit 只执行适用分支
        if termination == "oversize":
            # 核对 result.coverage 满足 cache_is_released_on_every_stage_exit 的预期契约
            assert result.coverage is not None and result.coverage["detectors"][0]["rules_checked"] == 1
    # 核对 cache_is_released_on_every_stage_exit 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_released(created_caches)


@pytest.mark.parametrize("next_phase", ["rule_query", "cloud"])
async def test_cache_is_released_before_next_async_phase(
    next_phase: str,
    monkeypatch: pytest.MonkeyPatch,
    argument_loads: Mock,
    created_caches: list[masking.MaskingArgumentCache],
) -> None:
    """后续真实规则查询或检测入口开始时不再保留脱敏解析原文。"""

    # 只替换下一阶段的 I/O，它仍由 evaluate_content 按原流程调用。
    async def query(_statement: Any) -> Result:
        """在检测规则查询边界核对已释放状态。"""
        # 核对 query 的调用或失败契约，防止仅返回成功而漏验副作用
        assert_released(created_caches)
        # 将 Result 交还调用方，作为 query 的处理结果
        return Result()

    async def cloud(*_args: Any, **_kwargs: Any) -> list[Any]:
        """在云检测边界核对已释放状态。"""
        # 核对 cloud 的调用或失败契约，防止仅返回成功而漏验副作用
        assert_released(created_caches)
        # 将 此分支约定的值 交还调用方，作为 cloud 的处理结果
        return []

    # 为 cache_is_released_before_next_async_phase 准备 (query_call, cloud_call) 场景数据
    query_call, cloud_call = AsyncMock(side_effect=query), AsyncMock(side_effect=cloud)
    # 为 cache_is_released_before_next_async_phase 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "_provider_decisions", cloud_call)
    # 为 cache_is_released_before_next_async_phase 准备 active 场景数据
    active = policy(regex_enabled=next_phase == "rule_query", cloud_enabled=next_phase == "cloud")
    # 保留 result 的实际执行结果，供 cache_is_released_before_next_async_phase 核对行为
    result = await safety.evaluate_content(
        SimpleNamespace(execute=query_call),
        enterprise_id=7,
        protocol="openai_chat",
        model="synthetic",
        stage="input",
        value=body("openai_chat", ['{"a":"ordinary"}']),
        policy=active,
        masking_rules=unmatched_rules(3),
        detection_rules=None if next_phase == "rule_query" else [],
        cel_rules=[],
        provider_configs=[],
    )
    # 云分派函数在原流程中统一调用，再由它按开关短路；查询只在相应来源启用时发生。
    assert result.action == "allow" and argument_loads.call_count == 1
    # 核对 query_call.await_count、int、next_phase 满足 cache_is_released_before_next_async_phase 的预期契约
    assert query_call.await_count == int(next_phase == "rule_query")
    # 核对 cloud_call.await_count 满足 cache_is_released_before_next_async_phase 的预期契约
    assert cloud_call.await_count == 1
    # 核对 cache_is_released_before_next_async_phase 的调用或失败契约，防止仅返回成功而漏验副作用
    assert_released(created_caches)


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
async def test_runtime_event_and_outbound_body_use_same_masked_arguments(protocol: str, argument_loads: Mock) -> None:
    """真实 validate_content 保留原始哈希、最终摘录和逐规则证据，并返回同一脱敏正文。"""
    # 使用既有事件持久化替身；配置与规则仍由运行时查询流程读取。
    value = body(protocol, ['{ "a": "secret" }'])
    # 为 runtime_event_and_outbound_body_use_same_masked_arguments 准备 original 场景数据
    original = deepcopy(value)
    # 为 runtime_event_and_outbound_body_use_same_masked_arguments 准备 rules 场景数据
    rules = [
        mask_rule(1, "missing", priority=30),
        mask_rule(2, "secret", "safe", priority=20),
        mask_rule(3, "missing", priority=10),
    ]
    # 为 runtime_event_and_outbound_body_use_same_masked_arguments 准备 session 场景数据
    session = Session((Result(rules),), scalar=policy(regex_enabled=False, max_content_chars=1_000_000))
    # 保留 output 的实际执行结果，供 runtime_event_and_outbound_body_use_same_masked_arguments 核对行为
    output = await collect_content_event(
        session, safety.validate_content, session,
        enterprise_id=7,
        user_id=9,
        access_key_id=11,
        request_id="synthetic-argument-cache",
        protocol=protocol,
        model="synthetic",
        stage="input",
        value=value,
    )
    # 原参数在前两条规则间复用，第三条重新解析 safe 版本；事件仍独立记录。
    assert argument_loads.call_count == 2 and value == original and len(session.added) == 1
    # 核对 tool_arguments、output、protocol 满足 runtime_event_and_outbound_body_use_same_masked_arguments 的预期契约
    assert tool_arguments(output, protocol) == ['{"a":"safe"}']
    # 为 runtime_event_and_outbound_body_use_same_masked_arguments 准备 event 场景数据
    event = session.added[0]
    # 核对 event.content_hash、hashlib.sha256(…).hexdigest、hashlib.sha256、js… 满足 runtime_event_and_outbound_body_use_same_…
    assert (
        event.content_hash
        == hashlib.sha256(json.dumps(original, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    )
    # 核对 event.masked_excerpt、json.dumps、output 满足 runtime_event_and_outbound_body_use_same_masked_arguments 的预期契约
    assert event.masked_excerpt == json.dumps(output, ensure_ascii=False, separators=(",", ":"))[:512]
    # 核对 event.action、event.matched_paths 满足 runtime_event_and_outbound_body_use_same_masked_arguments 的预期契约
    assert event.action == "mask" and event.matched_paths == ["mask:2"]
    # 核对 event.metadata_json 满足 runtime_event_and_outbound_body_use_same_masked_arguments 的预期契约
    assert event.metadata_json["coverage"]["detectors"][0]["rules_checked"] == 3
    # 核对 event.metadata_json 满足 runtime_event_and_outbound_body_use_same_masked_arguments 的预期契约
    assert event.metadata_json["coverage"]["detectors"][0]["replacements"] == 1
