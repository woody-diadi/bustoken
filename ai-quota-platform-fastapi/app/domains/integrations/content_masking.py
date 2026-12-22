"""输入正文的确定性前置脱敏；只改写内容字段，保留协议结构和标识。"""

# 模块说明：实现 content_masking 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 标准库 LRU 仅保存不可变规则准备结果；请求正文仍只由当前评估持有。
from functools import lru_cache

# 装配 json 依赖，使 content_masking 使用标准接口完成其职责
import json

# 装配 re 依赖，使 content_masking 使用标准接口完成其职责
import re

# 装配 Any 依赖，使 content_masking 使用标准接口完成其职责
from typing import Any


# 仅限制请求内复用的准入，超过上限的参数仍完整解析与脱敏。
_ARGUMENT_CACHE_MAX_ENTRIES = 32
# 保存 _ARGUMENT_CACHE_MAX_CHARS 的阶段状态，供 content_masking 后续判断与输出复用
_ARGUMENT_CACHE_MAX_CHARS = 65_536

# 限制每 worker 保留的配置数及单条模式/替换原文总字符；超限不影响规则执行。
_PATTERN_CACHE_MAX_ENTRIES = 128
# 保存 _PATTERN_CACHE_MAX_CHARS 的阶段状态，供 content_masking 后续判断与输出复用
_PATTERN_CACHE_MAX_CHARS = 4096


class MaskingArgumentCache:
    """单次前置脱敏共享成功解析的工具参数；调用方必须保持解析对象只读。"""

    # 不保存企业或规则状态，也不把参数正文暴露在调试表示中。
    __slots__ = ("_characters", "_parsed")

    def __init__(self) -> None:
        """延迟创建条目集合，纯文本请求不分配参数字典。"""
        # 状态由当前评估独占，不使用全局缓存或跨请求上下文。
        self._parsed: dict[str, Any] | None = None
        # 保存 self._characters 的阶段状态，供 __init__ 后续判断与输出复用
        self._characters = 0

    def parse(self, text: str) -> Any:
        """按完整原文复用成功解析；非法 JSON 的异常仍在原调用点抛出。"""
        # 用键存在性判断命中，不能把 JSON null 的 None 误当成未解析。
        entries = self._parsed
        # 根据 entries、text 识别可提前完成的路径，避免继续执行后续步骤
        if entries is not None and text in entries:
            # 将 entries、text 交还调用方，作为 parse 的处理结果
            return entries[text]
        # 先完成原有解析，失败不加入缓存；文本改变后自然使用新键。
        parsed = json.loads(text)
        # 字符准入是原文预算，不能把它视作解析对象的堆内存字节上限。
        if len(text) <= _ARGUMENT_CACHE_MAX_CHARS - self._characters and (
            entries is None or len(entries) < _ARGUMENT_CACHE_MAX_ENTRIES
        ):
            # 首个合格参数才创建字典，过大参数继续原路径且不保留额外解析对象。
            if entries is None:
                # 为 parse 固定 entries 的成员与顺序，后续处理以此集合为边界
                entries = {}
                # 保存 self._parsed 的阶段状态，供 parse 后续判断与输出复用
                self._parsed = entries
            # 保存 entries[text] 的阶段状态，供 parse 后续判断与输出复用
            entries[text] = parsed
            # 推进 self._characters 的累计状态，让后续判定包含本轮处理结果
            self._characters += len(text)
        # 将 parsed 交还调用方，作为 parse 的处理结果
        return parsed

    def clear(self) -> None:
        """结束脱敏阶段时释放全部解析原文和结果。"""
        # 正常结束、阻断或异常退出均在调用方 finally 中释放，再进入后续异步阶段。
        self._parsed = None
        # 保存 self._characters 的阶段状态，供 clear 后续判断与输出复用
        self._characters = 0


def _prepare_masking_pattern(kind: str, pattern: str, replacement: str) -> re.Pattern[str]:
    """准备忽略大小写的模式并校验替换模板，失败仍由公共入口统一转换。"""
    # re.compile 自带缓存；本层额外避免重复关键词转义及空串替换模板校验。
    compiled = re.compile(re.escape(pattern) if kind == "keyword" else pattern, re.IGNORECASE)
    # 调用 compiled.sub 完成 _prepare_masking_pattern 此阶段的边界操作
    compiled.sub(replacement, "")
    # 将 compiled 交还调用方，作为 _prepare_masking_pattern 的处理结果
    return compiled


# 仅成功返回值进入 LRU，不保留编译或模板校验异常。
@lru_cache(maxsize=_PATTERN_CACHE_MAX_ENTRIES)
def _cached_masking_pattern(kind: str, pattern: str, replacement: str) -> re.Pattern[str]:
    """按完整配置共享不可变模式，不保存规则身份、正文、命中或审核决定。"""
    # 替换文本也参与键，防止配置更新沿用旧模板的验证结果。
    return _prepare_masking_pattern(kind, pattern, replacement)


def compile_masking_rule(rule: Any) -> tuple[re.Pattern[str], str]:
    """验证当前支持的完整匹配替换，配置与运行时共用同一入口。"""
    # 每次读取当前字段；缓存不能绕过即时配置、模式及类型验证。
    kind = getattr(rule, "rule_type", "regex")
    # 经 getattr 取得 mode，供 compile_masking_rule 后续步骤使用
    mode = getattr(rule, "mask_mode", "full")
    # 经 getattr 取得 pattern，供 compile_masking_rule 后续步骤使用
    pattern = getattr(rule, "pattern", None)
    # 经 getattr 取得 replacement，供 compile_masking_rule 后续步骤使用
    replacement = getattr(rule, "replacement", "****")
    # 仅支持原有完整替换配置，热缓存同样拒绝非法字段。
    if (
        kind not in ("regex", "keyword")
        or mode != "full"
        or not isinstance(pattern, str)
        or not pattern
        or not isinstance(replacement, str)
    ):
        # 终止 compile_masking_rule 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("CONTENT_MASK_CONFIGURATION_INVALID")
    # 准入只接受精确内置字符串；自定义对象或过大配置保留原准备路径。
    try:
        # 依据 str、_PATTERN_CACHE_MAX_CHARS、type、kind、pattern 区分处理路径，保证 compile_masking_rule 只执行适用分支
        if (
            type(kind) is str
            and type(pattern) is str
            and type(replacement) is str
            and len(pattern) + len(replacement) <= _PATTERN_CACHE_MAX_CHARS
        ):
            # 经 _cached_masking_pattern 取得 compiled，供 compile_masking_rule 后续步骤使用
            compiled = _cached_masking_pattern(kind, pattern, replacement)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 经 _prepare_masking_pattern 取得 compiled，供 compile_masking_rule 后续步骤使用
            compiled = _prepare_masking_pattern(kind, pattern, replacement)
    # 编译与模板错误保持原错误码和异常优先级，失败不污染准备缓存。
    except (re.error, IndexError):
        # 终止 compile_masking_rule 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("CONTENT_MASK_CONFIGURATION_INVALID") from None
    # 返回本次读取的替换文本，规则实际执行与证据仍逐条处理。
    return compiled, replacement


# 业务意图：处理三协议正文及工具数据；返回新对象和实际替换次数，不修改原请求。
def mask_input(
    value: Any,
    protocol: str,
    pattern: re.Pattern[str],
    replacement: str,
    *,
    argument_cache: MaskingArgumentCache | None = None,
) -> tuple[Any, int]:
    """处理三协议正文及工具数据；返回新对象和实际替换次数，不修改原请求。"""
    # 准备 count，作为当前流程的中间状态或输出数据。
    count = 0

    # 业务意图：在原始文本上匹配，避免 JSON 转义改变规则语义。
    def text(item: Any) -> Any:
        """在原始文本上匹配，避免 JSON 转义改变规则语义。"""
        # 明确当前作用域对外部状态的读写边界。
        nonlocal count
        # 根据 not isinstance(item, str) 选择对应业务分支。
        if not isinstance(item, str):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("CONTENT_MASK_CONTENT_UNSUPPORTED")
        # 调用 subn 获取 (result, matches)，供后续业务分支继续处理。
        result, matches = pattern.subn(replacement, item)
        # 准备 count，作为当前流程的中间状态或输出数据。
        count += matches
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result

    def data(item: Any, *, reuse_unchanged: bool = False) -> Any:
        """只替换工具数据中的字符串值；内部 JSON 树允许只复制变化路径。"""
        # 每个字符串仍执行原匹配并累计真实命中，不能因对象身份相同跳过计数。
        if isinstance(item, str):
            # 将 text、item 交还调用方，作为 data 的处理结果
            return text(item)
        # 对外返回的结构化工具数据保持原复制隔离，自定义容器不用新增切片/复制操作。
        if isinstance(item, list):
            # 根据 reuse_unchanged、list、type、item 识别可提前完成的路径，避免继续执行后续步骤
            if not reuse_unchanged or type(item) is not list:
                # 将 data、child、item、reuse_unchanged 交还调用方，作为 data 的处理结果
                return [data(child, reuse_unchanged=reuse_unchanged) for child in item]
            # 首次变化才分配列表；此前元素只读共享，随后逐项追加以保持原顺序。
            changed_list: list[Any] | None = None
            # 逐轮处理 enumerate、item，使 data 按声明的范围推进
            for index, child in enumerate(item):
                # 经 data 取得 masked_child，供 data 后续步骤使用
                masked_child = data(child, reuse_unchanged=True)
                # 依据 changed_list 区分处理路径，保证 data 只执行适用分支
                if changed_list is not None:
                    # 通过 changed_list.append 维护 data 的阶段集合，使后续成员处理基于最新状态
                    changed_list.append(masked_child)
                # 依据 masked_child、child 区分处理路径，保证 data 只执行适用分支
                elif masked_child is not child:
                    # 保存 changed_list 的阶段状态，供 data 后续判断与输出复用
                    changed_list = item[:index]
                    # 通过 changed_list.append 维护 data 的阶段集合，使后续成员处理基于最新状态
                    changed_list.append(masked_child)
            # 将 item、changed_list 交还调用方，作为 data 的处理结果
            return item if changed_list is None else changed_list
        # 字典仍遍历全部值并保留键与插入顺序，仅在发生变化时创建新容器。
        if isinstance(item, dict):
            # 根据 reuse_unchanged、dict、type、item 识别可提前完成的路径，避免继续执行后续步骤
            if not reuse_unchanged or type(item) is not dict:
                # 将 key、data、child、reuse_unchanged、item.items 交还调用方，作为 data 的处理结果
                return {key: data(child, reuse_unchanged=reuse_unchanged) for key, child in item.items()}
            # 浅复制后只写回变化子树，绝不改写请求内缓存共享的解析对象。
            changed_dict: dict[Any, Any] | None = None
            # 逐轮处理 item.items，使 data 按声明的范围推进
            for key, child in item.items():
                # 经 data 取得 masked_child，供 data 后续步骤使用
                masked_child = data(child, reuse_unchanged=True)
                # 依据 masked_child、child 区分处理路径，保证 data 只执行适用分支
                if masked_child is not child:
                    # 依据 changed_dict 区分处理路径，保证 data 只执行适用分支
                    if changed_dict is None:
                        # 经 item.copy 取得 changed_dict，供 data 后续步骤使用
                        changed_dict = item.copy()
                    # 保存 changed_dict[key] 的阶段状态，供 data 后续判断与输出复用
                    changed_dict[key] = masked_child
            # 将 item、changed_dict 交还调用方，作为 data 的处理结果
            return item if changed_dict is None else changed_dict
        # 数值、布尔、null 等非字符串叶子原样保留。
        return item

    # 业务意图：JSON 参数先解析再替换，避免破坏工具调用的 JSON 语法。
    def arguments(item: Any) -> str:
        """JSON 参数先解析再替换，避免破坏工具调用的 JSON 语法。"""
        # 根据 not isinstance(item, str) 选择对应业务分支。
        if not isinstance(item, str):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("CONTENT_MASK_CONTENT_UNSUPPORTED")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 当前评估可复用相同原文的解析；独立调用默认仍按原路径逐次解析。
            parsed = json.loads(item) if argument_cache is None else argument_cache.parse(item)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("CONTENT_MASK_CONTENT_UNSUPPORTED") from None
        # 准备 before，作为当前流程的中间状态或输出数据。
        before = count
        # 内部参数树仅在变化路径创建新容器，输出始终为字符串，共享子树不会逃逸。
        masked = data(parsed, reuse_unchanged=True)
        # 即便替换前后文本相同，实际命中也须触发原有 JSON 序列化与后续审核证据。
        return json.dumps(masked, ensure_ascii=False, separators=(",", ":")) if count != before else item

    # 业务意图：正文支持文本块和工具消息；媒体引用不作为文本改写。
    def content(item: Any) -> Any:
        """正文支持文本块和工具消息；媒体引用不作为文本改写。"""
        # 根据 item is None 选择对应业务分支。
        if item is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 根据 isinstance(item, str) 选择对应业务分支。
        if isinstance(item, str):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return text(item)
        # 根据 isinstance(item, list) 选择对应业务分支。
        if isinstance(item, list):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return [content(child) for child in item]
        # 根据 not isinstance(item, dict) 选择对应业务分支。
        if not isinstance(item, dict):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("CONTENT_MASK_CONTENT_UNSUPPORTED")
        # 调用 dict 获取 result，供后续业务分支继续处理。
        result = dict(item)
        # 调用 get 获取 kind，供后续业务分支继续处理。
        kind = item.get("type")
        # 根据 kind in {'text', 'input_text', 'output_text'} 选择对应业务分支。
        if kind in {"text", "input_text", "output_text"}:
            # 调用 text 获取 result['text']，供后续业务分支继续处理。
            result["text"] = text(item.get("text"))
        # 根据 kind in {None, 'message', 'tool_result'} 选择对应业务分支。
        elif kind in {None, "message", "tool_result"}:
            # 根据 'content' in item 选择对应业务分支。
            if "content" in item:
                # 调用 content 获取 result['content']，供后续业务分支继续处理。
                result["content"] = content(item["content"])
            # 遍历 ('tool_calls', 'function_call')，逐项执行当前集合的处理逻辑。
            for key in ("tool_calls", "function_call"):
                # 根据 key in item 选择对应业务分支。
                if key in item:
                    # 调用 calls 获取 result[key]，供后续业务分支继续处理。
                    result[key] = calls(item[key])
        # 根据 kind == 'tool_use' 选择对应业务分支。
        elif kind == "tool_use":
            # 调用 data 获取 result['input']，供后续业务分支继续处理。
            result["input"] = data(item.get("input"))
        # 根据 kind == 'function_call' 选择对应业务分支。
        elif kind == "function_call":
            # 调用 arguments 获取 result['arguments']，供后续业务分支继续处理。
            result["arguments"] = arguments(item.get("arguments"))
        # 根据 kind == 'function_call_output' 选择对应业务分支。
        elif kind == "function_call_output":
            # 调用 content 获取 result['output']，供后续业务分支继续处理。
            result["output"] = content(item.get("output"))
        # 根据 kind not in {'image', 'image_url', 'input_image', 'input_audio', 'audio', 'file',… 选择对应业务分支。
        elif kind not in {
            "image",
            "image_url",
            "input_image",
            "input_audio",
            "audio",
            "file",
            "input_file",
            "document",
            "thinking",
            "redacted_thinking",
            "reasoning",
            "item_reference",
        }:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("CONTENT_MASK_CONTENT_UNSUPPORTED")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result

    # 业务意图：保持调用 ID、函数名和结构，仅改写参数数据。
    def calls(item: Any) -> Any:
        """保持调用 ID、函数名和结构，仅改写参数数据。"""
        # 根据 isinstance(item, list) 选择对应业务分支。
        if isinstance(item, list):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return [calls(child) for child in item]
        # 根据 not isinstance(item, dict) 选择对应业务分支。
        if not isinstance(item, dict):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("CONTENT_MASK_CONTENT_UNSUPPORTED")
        # 根据 item.get('type') not in (None, 'function') or not {'function', 'arguments'} & ite… 选择对应业务分支。
        if item.get("type") not in (None, "function") or not ({"function", "arguments"} & item.keys()):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("CONTENT_MASK_CONTENT_UNSUPPORTED")
        # 调用 dict 获取 result，供后续业务分支继续处理。
        result = dict(item)
        # 根据 'function' in item 选择对应业务分支。
        if "function" in item:
            # 调用 calls 获取 result['function']，供后续业务分支继续处理。
            result["function"] = calls(item["function"])
        # 根据 'arguments' in item 选择对应业务分支。
        if "arguments" in item:
            # 调用 arguments 获取 result['arguments']，供后续业务分支继续处理。
            result["arguments"] = arguments(item["arguments"])
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result

    # 准备 result，作为当前流程的中间状态或输出数据。
    result: Any
    # 根据 isinstance(value, str) 选择对应业务分支。
    if isinstance(value, str):
        # 调用 text 获取 result，供后续业务分支继续处理。
        result = text(value)
    # 根据 isinstance(value, dict) and protocol in {'openai_chat', 'openai_responses', 'anth… 选择对应业务分支。
    elif isinstance(value, dict) and protocol in {"openai_chat", "openai_responses", "anthropic_messages"}:
        # 调用 dict 获取 result，供后续业务分支继续处理。
        result = dict(value)
        # 准备 fields，作为当前流程的中间状态或输出数据。
        fields = {
            "openai_chat": ("messages",),
            "openai_responses": ("input", "instructions"),
            "anthropic_messages": ("messages", "system"),
        }[protocol]
        # 遍历 fields，逐项执行当前集合的处理逻辑。
        for field in fields:
            # 根据 field in value 选择对应业务分支。
            if field in value:
                # 调用 content 获取 result[field]，供后续业务分支继续处理。
                result[field] = content(value[field])
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("CONTENT_MASK_CONTENT_UNSUPPORTED")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (result if count else value), count
