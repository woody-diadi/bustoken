"""脱敏规则准备和参数树复制的工作量、配置更新及隔离边界回归。"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 观察实际调用和容器返回身份，不使用计时阈值或替换生产匹配器。
from collections import Counter

# 装配 Iterator 依赖，使 test_content_masking_preparation_work 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 test_content_masking_preparation_work 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 deepcopy 依赖，使 test_content_masking_preparation_work 使用标准接口完成其职责
from copy import deepcopy

# 装配 json 依赖，使 test_content_masking_preparation_work 使用标准接口完成其职责
import json

# 装配 re 依赖，使 test_content_masking_preparation_work 使用标准接口完成其职责
import re

# 装配 sys 依赖，使 test_content_masking_preparation_work 使用标准接口完成其职责
import sys

# 装配 FrameType 依赖，使 test_content_masking_preparation_work 使用标准接口完成其职责
from types import FrameType

# 装配 Any 依赖，使 test_content_masking_preparation_work 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_content_masking_preparation_work 使用标准接口完成其职责
import pytest

# 复用协议样本与真实审核入口，保持规则覆盖和证据生成路径完整。
from app.domains.integrations import content_masking as masking

# 复用真实实现 test.unit.test_content_masking_arguments_cache，避免在本模块复制其规则
from test.unit.test_content_masking_arguments_cache import (
    OPENAI_PROTOCOLS,
    body,
    evaluate,
    mask_rule,
    tool_arguments,
    unmatched_rules,
)


@pytest.fixture(autouse=True)
def clear_preparation_cache() -> Iterator[None]:
    """隔离进程级准备缓存；也允许在修改前运行工作量回归取得基线。"""
    # 只清理本模块新引入的状态，不能把标准库自身缓存收益算作本次优化。
    cached = getattr(masking, "_cached_masking_pattern", None)
    # 依据 cached 区分处理路径，保证 clear_preparation_cache 只执行适用分支
    if cached is not None:
        # 调用 cached.cache_clear 完成 clear_preparation_cache 此阶段的边界操作
        cached.cache_clear()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 空值
        yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 保证失败测试也不会影响后续用例的冷热状态。
        if cached is not None:
            # 调用 cached.cache_clear 完成 clear_preparation_cache 此阶段的边界操作
            cached.cache_clear()


@contextmanager
def masking_work() -> Iterator[Counter[str]]:
    """统计真实转义、校验、匹配和参数容器复制，不持有输入或栈帧。"""
    # 以生产文件定位调用点，兼容准备逻辑提取到辅助函数前后的实现。
    source = masking.compile_masking_rule.__code__.co_filename
    # 为 masking_work 准备 work 场景数据
    work: Counter[str] = Counter()

    def observe(frame: FrameType, event: str, arg: Any) -> None:
        """只累计调用数，不让观察器改变对象生命周期。"""
        # Python 包装层计数包含关键词转义与 re.compile 调用，非底层重新编译次数。
        if event == "call" and frame.f_back is not None and frame.f_back.f_code.co_filename == source:
            # 依据 frame.f_code、re.escape.__code__ 区分处理路径，保证 observe 只执行适用分支
            if frame.f_code is re.escape.__code__:
                # 推进 work['escape'] 的累计状态，让后续判定包含本轮处理结果
                work["escape"] += 1
            # 依据 frame.f_code、re.compile.__code__ 区分处理路径，保证 observe 只执行适用分支
            elif frame.f_code is re.compile.__code__:
                # 推进 work['compile_wrapper'] 的累计状态，让后续判定包含本轮处理结果
                work["compile_wrapper"] += 1
        # C 层 sub 是替换模板校验；正文匹配仍必须逐字段执行 subn。
        if frame.f_code.co_filename == source:
            # 依据 event、isinstance、re.Pattern、getattr、arg 区分处理路径，保证 observe 只执行适用分支
            if event == "c_call" and isinstance(getattr(arg, "__self__", None), re.Pattern):
                # 依据 arg.__name__ 区分处理路径，保证 observe 只执行适用分支
                if arg.__name__ == "sub":
                    # 推进 work['validate'] 的累计状态，让后续判定包含本轮处理结果
                    work["validate"] += 1
                # 依据 arg.__name__ 区分处理路径，保证 observe 只执行适用分支
                elif arg.__name__ == "subn":
                    # 推进 work['match'] 的累计状态，让后续判定包含本轮处理结果
                    work["match"] += 1
            # 新返回的 list/dict 才是参数树复制，不计算协议外壳或缓存保存的解析对象。
            if event == "return" and frame.f_code.co_name == "data":
                # 为 observe 准备 item 场景数据
                item = frame.f_locals["item"]
                # 依据 isinstance、item、list、dict 区分处理路径，保证 observe 只执行适用分支
                if isinstance(item, (list, dict)):
                    # 推进 work['containers'] 的累计状态，让后续判定包含本轮处理结果
                    work["containers"] += 1
                    # 推进 work['copies'] 的累计状态，让后续判定包含本轮处理结果
                    work["copies"] += arg is not item

    # 嵌套测试或调试器已安装观察器时，退出必须还原原状态。
    previous = sys.getprofile()
    # 调用 sys.setprofile 完成 masking_work 此阶段的边界操作
    sys.setprofile(observe)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 work
        yield work
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 sys.setprofile 完成 masking_work 此阶段的边界操作
        sys.setprofile(previous)


@pytest.mark.parametrize("kind", ["keyword", "regex"])
def test_repeated_rule_preparation_is_reused_without_skipping_matching(kind: str) -> None:
    """24 次准备只校验一次，每次实际脱敏仍完整执行。"""
    # 不同规则身份共享同一不可变配置时，准备复用不能合并独立的匹配次数。
    with masking_work() as work:
        # 逐轮处理 range，使 test_repeated_rule_preparation_is_reused_without_skipping_matching 按声明的范围推进
        for index in range(24):
            # 为 repeated_rule_preparation_is_reused_without_skipping_matching 准备 rule 场景数据
            rule = mask_rule(index + 1, "secret", "safe")
            # 为 repeated_rule_preparation_is_reused_without_skipping_matching 准备 rule.rule_type 场景数据
            rule.rule_type = kind
            # 为 repeated_rule_preparation_is_reused_without_skipping_matching 准备 (compiled, replacement) 场景数据
            compiled, replacement = masking.compile_masking_rule(rule)
            # 核对 masking.mask_input、compiled、replacement 满足 repeated_rule_preparation_is_reused_without_skipping_matchi…
            assert masking.mask_input("SECRET secret", "openai_chat", compiled, replacement) == ("safe safe", 2)
    # 标准库本身已缓存正则；证据只声称减少包装调用、转义和空串校验。
    assert work["validate"] == work["compile_wrapper"] == 1
    # 核对 work、kind 满足 repeated_rule_preparation_is_reused_without_skipping_matching 的预期契约
    assert work["escape"] == (1 if kind == "keyword" else 0)
    # 核对 work 满足 repeated_rule_preparation_is_reused_without_skipping_matching 的预期契约
    assert work["match"] == 24


def test_current_configuration_is_read_even_after_preparation_warms() -> None:
    """修改类型、模式、替换模板或匹配模式时，下一次调用立即按新配置执行。"""
    # 使用同一个可变规则对象，避免仅测试不同对象掩盖陈旧配置缓存。
    rule = mask_rule(1, "a.b", "first")
    # 为 current_configuration_is_read_even_after_preparation_warms 准备 (compiled, replacement) 场景数据
    compiled, replacement = masking.compile_masking_rule(rule)
    # 核对 compiled.sub、replacement 满足 current_configuration_is_read_even_after_preparation_warms 的预期契约
    assert compiled.sub(replacement, "a-b a.b") == "first first"
    # 为 current_configuration_is_read_even_after_preparation_warms 准备 rule.rule_type 场景数据
    rule.rule_type = "keyword"
    # 为 current_configuration_is_read_even_after_preparation_warms 准备 (compiled, replacement) 场景数据
    compiled, replacement = masking.compile_masking_rule(rule)
    # 核对 compiled.sub、replacement 满足 current_configuration_is_read_even_after_preparation_warms 的预期契约
    assert compiled.sub(replacement, "a-b a.b") == "a-b first"
    # 为 current_configuration_is_read_even_after_preparation_warms 准备 rule.replacement 场景数据
    rule.replacement = "second"
    # 为 current_configuration_is_read_even_after_preparation_warms 准备 (compiled, replacement) 场景数据
    compiled, replacement = masking.compile_masking_rule(rule)
    # 核对 compiled.sub、replacement 满足 current_configuration_is_read_even_after_preparation_warms 的预期契约
    assert compiled.sub(replacement, "a.b") == "second"
    # 为 current_configuration_is_read_even_after_preparation_warms 准备 rule.pattern 场景数据
    rule.pattern = "other"
    # 为 current_configuration_is_read_even_after_preparation_warms 准备 (compiled, replacement) 场景数据
    compiled, replacement = masking.compile_masking_rule(rule)
    # 核对 compiled.sub、replacement 满足 current_configuration_is_read_even_after_preparation_warms 的预期契约
    assert compiled.sub(replacement, "a.b other") == "a.b second"
    # 热缓存不能绕过不支持的模式、类型或空配置检查。
    for field, invalid in (("mask_mode", "partial"), ("rule_type", "cel"), ("pattern", ""), ("replacement", None)):
        # 为 current_configuration_is_read_even_after_preparation_warms 准备 original 场景数据
        original = getattr(rule, field)
        # 调用 setattr 完成 test_current_configuration_is_read_even_after_preparation_warms 此阶段的边界操作
        setattr(rule, field, invalid)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 current_configuration_is_read_even_after_preparation_warms 通过
        with pytest.raises(ValueError, match=r"^CONTENT_MASK_CONFIGURATION_INVALID$"):
            # 调用 masking.compile_masking_rule 完成 test_current_configuration_is_read_even_after_preparation_warms 此阶段的边界…
            masking.compile_masking_rule(rule)
        # 调用 setattr 完成 test_current_configuration_is_read_even_after_preparation_warms 此阶段的边界操作
        setattr(rule, field, original)


@pytest.mark.parametrize("pattern,replacement", [("(", "safe"), ("secret", r"\g<missing>"), ("secret", r"\9")])
def test_invalid_preparation_is_retried_and_remains_a_configuration_error(pattern: str, replacement: str) -> None:
    """编译及替换模板错误仍按原错误码拒绝，失败不占用复用条目。"""
    # 第二次失败仍经过编译包装层，不能把异常当成成功准备结果缓存。
    with masking_work() as work:
        # 逐轮处理 range，使 test_invalid_preparation_is_retried_and_remains_a_configuration_error 按声明的范围推进
        for _ in range(2):
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_preparation_is_retried_and_remains_a_configuration_error 通过
            with pytest.raises(ValueError, match=r"^CONTENT_MASK_CONFIGURATION_INVALID$"):
                # 调用 masking.compile_masking_rule 完成 test_invalid_preparation_is_retried_and_remains_a_configuration_er…
                masking.compile_masking_rule(mask_rule(1, pattern, replacement))
    # 核对 work 满足 invalid_preparation_is_retried_and_remains_a_configuration_error 的预期契约
    assert work["compile_wrapper"] == 2


@pytest.mark.parametrize("size,expected", [(4096, 1), (4097, 2)], ids=["admitted", "over-budget"])
def test_pattern_and_replacement_share_a_bounded_source_budget(size: int, expected: int) -> None:
    """条目按模式加替换原文字符准入，超限规则照常执行但不留在缓存。"""
    # 替换文本参与同一预算，不能只限制短模式而保留无限长替换值。
    rule = mask_rule(1, "x", "y" * (size - 1))
    # 把资源使用限定在 masking_work() 内，退出时交还上下文管理器收尾
    with masking_work() as work:
        # 逐轮处理 range，使 test_pattern_and_replacement_share_a_bounded_source_budget 按声明的范围推进
        for _ in range(2):
            # 为 pattern_and_replacement_share_a_bounded_source_budget 准备 (compiled, replacement) 场景数据
            compiled, replacement = masking.compile_masking_rule(rule)
            # 核对 rule.replacement、compiled.sub、replacement 满足 pattern_and_replacement_share_a_bounded_source_budget 的预期…
            assert compiled.sub(replacement, "x") == rule.replacement
    # 核对 expected、work 满足 pattern_and_replacement_share_a_bounded_source_budget 的预期契约
    assert work["validate"] == expected


def test_preparation_cache_evicts_oldest_configuration_at_128_entries() -> None:
    """不同配置达到条目上限后淘汰旧项，继续按当前配置正确准备。"""
    # 恰好填满后第一个配置仍可命中；第 129 个配置使最早未使用项失效。
    with masking_work() as work:
        # 逐轮处理 range，使 test_preparation_cache_evicts_oldest_configuration_at_128_entries 按声明的范围推进
        for index in range(128):
            # 调用 masking.compile_masking_rule 完成 test_preparation_cache_evicts_oldest_configuration_at_128_entries 此阶段的…
            masking.compile_masking_rule(mask_rule(index, f"marker-{index}"))
        # 调用 masking.compile_masking_rule 完成 test_preparation_cache_evicts_oldest_configuration_at_128_entries 此阶段的边界操作
        masking.compile_masking_rule(mask_rule(0, "marker-0"))
        # 核对 work 满足 preparation_cache_evicts_oldest_configuration_at_128_entries 的预期契约
        assert work["validate"] == 128
        # 调用 masking.compile_masking_rule 完成 test_preparation_cache_evicts_oldest_configuration_at_128_entries 此阶段的边界操作
        masking.compile_masking_rule(mask_rule(128, "marker-128"))
        # 调用 masking.compile_masking_rule 完成 test_preparation_cache_evicts_oldest_configuration_at_128_entries 此阶段的边界操作
        masking.compile_masking_rule(mask_rule(1, "marker-1"))
    # 核对 work 满足 preparation_cache_evicts_oldest_configuration_at_128_entries 的预期契约
    assert work["validate"] == 130


@pytest.mark.parametrize("field", ["rule_type", "pattern", "replacement"])
def test_string_subclasses_keep_the_uncached_preparation_path(field: str) -> None:
    """自定义字符串对象不成为新增缓存键，也不被强制转换成普通字符串。"""

    # 子类可带自定义行为；复用仅适用于精确内置 str 配置。
    class Text(str):
        """模拟非 ORM 调用方传入的自定义配置字段。"""

    # 所有字段分别覆盖，避免只约束模式却遗漏规则类型和替换文本。
    rule = mask_rule(1, "secret", "safe")
    # 调用 setattr 完成 test_string_subclasses_keep_the_uncached_preparation_path 此阶段的边界操作
    setattr(rule, field, Text(getattr(rule, field)))
    # 把资源使用限定在 masking_work() 内，退出时交还上下文管理器收尾
    with masking_work() as work:
        # 逐轮处理 range，使 test_string_subclasses_keep_the_uncached_preparation_path 按声明的范围推进
        for _ in range(2):
            # 为 string_subclasses_keep_the_uncached_preparation_path 准备 (compiled, replacement) 场景数据
            compiled, replacement = masking.compile_masking_rule(rule)
            # 核对 compiled.sub、replacement 满足 string_subclasses_keep_the_uncached_preparation_path 的预期契约
            assert compiled.sub(replacement, "SECRET") == "safe"
    # 核对 work 满足 string_subclasses_keep_the_uncached_preparation_path 的预期契约
    assert work["validate"] == 2


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
async def test_unmatched_argument_rules_do_not_copy_any_parsed_container(protocol: str) -> None:
    """24 条规则遍历 4 个各含 5 层容器的参数，全部匹配照常做、容器复制归零。"""
    # 每个参数 5 个容器、3 个字符串叶子，加协议正文每条规则共匹配 13 次。
    arguments = [
        json.dumps({"id": index, "query": ["ordinary", {"nested": ["plain", {"q": "text"}]}]}, indent=2)
        for index in range(4)
    ]
    # 为 unmatched_argument_rules_do_not_copy_any_parsed_container 准备 value 场景数据
    value = body(protocol, arguments)
    # 为 unmatched_argument_rules_do_not_copy_any_parsed_container 准备 original 场景数据
    original = deepcopy(value)
    # 把资源使用限定在 masking_work() 内，退出时交还上下文管理器收尾
    with masking_work() as work:
        # 保留 result 的实际执行结果，供 unmatched_argument_rules_do_not_copy_any_parsed_container 核对行为
        result = await evaluate(value, protocol, unmatched_rules())
    # 不跳过无命中规则、参数遍历和原格式保留，只减少最终要丢弃的容器。
    assert work["containers"] == 24 * 4 * 5
    # 核对 work 满足 unmatched_argument_rules_do_not_copy_any_parsed_container 的预期契约
    assert work["copies"] == 0
    # 核对 work 满足 unmatched_argument_rules_do_not_copy_any_parsed_container 的预期契约
    assert work["match"] == 24 * 13
    # 核对 result.output、value、original 满足 unmatched_argument_rules_do_not_copy_any_parsed_container 的预期契约
    assert result.output is value and value == original
    # 核对 arguments、tool_arguments、result.output、protocol 满足 unmatched_argument_rules_do_not_copy_any_parsed_container 的…
    assert tool_arguments(result.output, protocol) == arguments
    # 核对 result.coverage 满足 unmatched_argument_rules_do_not_copy_any_parsed_container 的预期契约
    assert result.coverage is not None and result.coverage["detectors"][0]["rules_checked"] == 24


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
@pytest.mark.parametrize("dense,expected_copies", [(False, 4), (True, 6)], ids=["sparse", "dense"])
def test_only_changed_argument_paths_are_copied(protocol: str, dense: bool, expected_copies: int) -> None:
    """稀疏改写只复制命中路径；完整改写仍复制全部容器且缓存原树不可变。"""
    # 6 个容器中，左侧深路径命中时只需 4 个新容器；右侧未命中分支继续只读共享。
    parsed = {"left": [{"deep": ["secret"]}], "right": [{"q": "secret" if dense else "plain"}]}
    # 生成 raw 的传输或持久化表示，保持边界上的数据形状明确
    raw = json.dumps(parsed, indent=2)
    # 为 only_changed_argument_paths_are_copied 准备 cache 场景数据
    cache = masking.MaskingArgumentCache()
    # 为 only_changed_argument_paths_are_copied 准备 original_tree 场景数据
    original_tree = cache.parse(raw)
    # 为 only_changed_argument_paths_are_copied 准备 value 场景数据
    value = body(protocol, [raw])
    # 为 only_changed_argument_paths_are_copied 准备 (compiled, replacement) 场景数据
    compiled, replacement = masking.compile_masking_rule(mask_rule(1, "secret", "safe"))
    # 把资源使用限定在 masking_work() 内，退出时交还上下文管理器收尾
    with masking_work() as work:
        # 保留 (output, count) 的实际执行结果，供 only_changed_argument_paths_are_copied 核对行为
        output, count = masking.mask_input(value, protocol, compiled, replacement, argument_cache=cache)
    # 输出仍是合法 JSON 字符串，内部共享树不会逃逸给协议调用方。
    assert work["containers"] == 6 and work["copies"] == expected_copies
    # 核对 count、dense 满足 only_changed_argument_paths_are_copied 的预期契约
    assert count == (2 if dense else 1)
    # 核对 json.loads、tool_arguments、output、protocol、dense 满足 only_changed_argument_paths_are_copied 的预期契约
    assert json.loads(tool_arguments(output, protocol)[0]) == {
        "left": [{"deep": ["safe"]}],
        "right": [{"q": "safe" if dense else "plain"}],
    }
    # 核对 original_tree、parsed、cache.parse、raw 满足 only_changed_argument_paths_are_copied 的预期契约
    assert cache.parse(raw) is original_tree and original_tree == parsed
    # 核对 tool_arguments、value、protocol、raw 满足 only_changed_argument_paths_are_copied 的预期契约
    assert tool_arguments(value, protocol) == [raw]


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
@pytest.mark.parametrize("position", [0, 1, 2], ids=["first", "middle", "last"])
def test_list_copy_preserves_prefix_suffix_and_original_tree(protocol: str, position: int) -> None:
    """任一位置首次命中时，列表前缀、后缀、顺序与缓存原树都保持。"""
    # 三种位置覆盖延迟分配的空前缀、已有前缀和无后缀边界。
    values = ["before", "between", "after"]
    # 为 list_copy_preserves_prefix_suffix_and_original_tree 准备 values[position] 场景数据
    values[position] = "secret"
    # 生成 raw 的传输或持久化表示，保持边界上的数据形状明确
    raw = json.dumps({"items": values}, indent=2)
    # 为 list_copy_preserves_prefix_suffix_and_original_tree 准备 cache 场景数据
    cache = masking.MaskingArgumentCache()
    # 为 list_copy_preserves_prefix_suffix_and_original_tree 准备 tree 场景数据
    tree = cache.parse(raw)
    # 为 list_copy_preserves_prefix_suffix_and_original_tree 准备 (compiled, replacement) 场景数据
    compiled, replacement = masking.compile_masking_rule(mask_rule(1, "secret", "safe"))
    # 保留 (output, count) 的实际执行结果，供 list_copy_preserves_prefix_suffix_and_original_tree 核对行为
    output, count = masking.mask_input(body(protocol, [raw]), protocol, compiled, replacement, argument_cache=cache)
    # 修改预期值的副本，独立确认结果顺序与输入保留。
    expected = list(values)
    # 为 list_copy_preserves_prefix_suffix_and_original_tree 准备 expected[position] 场景数据
    expected[position] = "safe"
    # 核对 count、json.loads、expected、tool_arguments、output 满足 list_copy_preserves_prefix_suffix_and_original_tree 的预期契约
    assert count == 1 and json.loads(tool_arguments(output, protocol)[0]) == {"items": expected}
    # 核对 tree、values、cache.parse、raw 满足 list_copy_preserves_prefix_suffix_and_original_tree 的预期契约
    assert tree == {"items": values} and cache.parse(raw) is tree


@pytest.mark.parametrize("protocol", OPENAI_PROTOCOLS)
def test_equal_replacement_still_counts_and_reserializes_arguments(protocol: str) -> None:
    """替换前后相同不能被当成无命中，仍产生原有匹配计数和紧凑 JSON。"""
    # 身份只决定是否复制容器，序列化与审计必须继续由实际 subn 命中数决定。
    raw = '{ "q": ["secret"], "number": 12 }'
    # 为 equal_replacement_still_counts_and_reserializes_arguments 准备 (compiled, replacement) 场景数据
    compiled, replacement = masking.compile_masking_rule(mask_rule(1, "secret", "secret"))
    # 保留 (output, count) 的实际执行结果，供 equal_replacement_still_counts_and_reserializes_arguments 核对行为
    output, count = masking.mask_input(body(protocol, [raw]), protocol, compiled, replacement)
    # 核对 count、tool_arguments、output、protocol 满足 equal_replacement_still_counts_and_reserializes_arguments 的预期契约
    assert count == 1 and tool_arguments(output, protocol) == ['{"q":["secret"],"number":12}']


async def test_hot_rule_preparation_preserves_separate_rule_coverage() -> None:
    """热配置跨评估复用准备时，规则身份、优先级和重复命中证据仍独立生成。"""
    # 相同替换文本仍重复命中，两条同配置不同身份的规则不能被合并。
    rules = [mask_rule(1, "secret", "secret", priority=1), mask_rule(2, "secret", "secret", priority=2)]
    # 把资源使用限定在 masking_work() 内，退出时交还上下文管理器收尾
    with masking_work() as work:
        # 为 hot_rule_preparation_preserves_separate_rule_coverage 准备 first 场景数据
        first = await evaluate("SECRET", "openai_chat", rules)
        # 为 hot_rule_preparation_preserves_separate_rule_coverage 准备 second 场景数据
        second = await evaluate("SECRET", "openai_chat", rules, enterprise_id=8)
    # 企业和审核结果不进入准备缓存；输出、规则顺序与计数仍按各次请求计算。
    assert work["validate"] == 1 and work["match"] == 4
    # 逐轮处理 first、second，使 test_hot_rule_preparation_preserves_separate_rule_coverage 按声明的范围推进
    for result in (first, second):
        # 核对 result.output、result.matched_paths 满足 hot_rule_preparation_preserves_separate_rule_coverage 的预期契约
        assert result.output == "secret" and result.matched_paths == ["mask:2", "mask:1"]
        # 核对 len、result.matched_rules 满足 hot_rule_preparation_preserves_separate_rule_coverage 的预期契约
        assert len(result.matched_rules) == 2
        # 核对 result.coverage 满足 hot_rule_preparation_preserves_separate_rule_coverage 的预期契约
        assert result.coverage is not None and result.coverage["detectors"][0]["replacements"] == 2


def test_structured_tool_input_preserves_nested_copy_isolation() -> None:
    """Anthropic 结构化输入返回对象仍复制未命中子树，不暴露新的可变别名。"""
    # 正文命中使 mask_input 返回新对象，此时未命中工具参数也必须与原请求隔离。
    protocol = "anthropic_messages"
    # 为 structured_tool_input_preserves_nested_copy_isolation 准备 value 场景数据
    value = body(protocol, ['{"q":[{"nested":["ordinary"]}]}'])
    # 为 structured_tool_input_preserves_nested_copy_isolation 准备 value['system'] 场景数据
    value["system"] = "secret"
    # 为 structured_tool_input_preserves_nested_copy_isolation 准备 original 场景数据
    original = deepcopy(value)
    # 为 structured_tool_input_preserves_nested_copy_isolation 准备 (compiled, replacement) 场景数据
    compiled, replacement = masking.compile_masking_rule(mask_rule(1, "secret", "safe"))
    # 把资源使用限定在 masking_work() 内，退出时交还上下文管理器收尾
    with masking_work() as work:
        # 保留 (output, count) 的实际执行结果，供 structured_tool_input_preserves_nested_copy_isolation 核对行为
        output, count = masking.mask_input(value, protocol, compiled, replacement)
    # 4 层容器保持原有复制数；修改输出工具数据不能污染输入。
    assert count == 1 and work["containers"] == work["copies"] == 4
    # 通过 output[索引][索引][索引][索引][索引][索引][索引][索引].append 维护 test_structured_tool_input_preserves_nested_copy_isolation 的阶…
    output["messages"][0]["content"][0]["input"]["q"][0]["nested"].append("new")
    # 核对 value、original 满足 structured_tool_input_preserves_nested_copy_isolation 的预期契约
    assert value == original
