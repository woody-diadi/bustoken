"""
敏感数据脱敏工具模块.

用于审计日志记录前对敏感字段进行脱敏处理.
"""

# 模块说明：实现 masking 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Any 依赖，使 masking 使用标准接口完成其职责
from typing import Any


# 业务意图：对单个字符串值进行脱敏.
def mask_value(val: str) -> str:
    """
    对单个字符串值进行脱敏.

    Args:
        val: 待脱敏的字符串

    Returns:
        脱敏后的字符串.空值或长度<=8时返回'***',
        否则保留前2位和后2位,中间用***替代.
    """
    # 根据 not val 选择对应业务分支。
    if not val:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return val
    # 根据 len(val) <= 8 选择对应业务分支。
    if len(val) <= 8:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "***"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return val[:2] + "***" + val[-2:]


# 业务意图：递归遍历字典,对匹配的字段进行脱敏.
def _mask_dict(data: dict[str, Any], mask_fields: list[str], _depth: int = 0, _max_depth: int = 10) -> dict[str, Any]:
    """
    递归遍历字典,对匹配的字段进行脱敏.

    Args:
        data: 待处理的字典
        mask_fields: 需要脱敏的字段名列表(小写)
        _depth: 当前递归深度(内部参数)
        _max_depth: 最大递归深度(默认10,防止无限递归)

    Returns:
        脱敏后的字典
    """
    # 根据 _depth >= _max_depth 选择对应业务分支。
    if _depth >= _max_depth:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return data
    # 准备 result，作为当前流程的中间状态或输出数据。
    result: dict[str, Any] = {}
    # 遍历 data.items()，逐项执行当前集合的处理逻辑。
    for key, value in data.items():
        # 根据 key.lower() in mask_fields 选择对应业务分支。
        if key.lower() in mask_fields:
            # 准备 result[key]，作为当前流程的中间状态或输出数据。
            result[key] = mask_value(str(value)) if value is not None else value
        # 根据 isinstance(value, dict) 选择对应业务分支。
        elif isinstance(value, dict):
            # 调用 _mask_dict 获取 result[key]，供后续业务分支继续处理。
            result[key] = _mask_dict(value, mask_fields, _depth + 1, _max_depth)
        # 根据 isinstance(value, list) 选择对应业务分支。
        elif isinstance(value, list):
            # 准备 result[key]，作为当前流程的中间状态或输出数据。
            result[key] = [
                _mask_dict(item, mask_fields, _depth + 1, _max_depth) if isinstance(item, dict) else item
                for item in value
            ]
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 result[key]，作为当前流程的中间状态或输出数据。
            result[key] = value
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：对字典中的敏感字段进行脱敏处理.
def mask_sensitive_fields(
    data: dict[str, Any] | None,
    mask_fields: list[str] | None = None,
) -> dict[str, Any] | None:
    """
    对字典中的敏感字段进行脱敏处理.

    Args:
        data: 待脱敏的数据字典
        mask_fields: 需要脱敏的字段名列表.为None时使用配置文件中的默认列表.

    Returns:
        脱敏后的字典,输入为None时返回None.
    """
    # 根据 data is None 选择对应业务分支。
    if data is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 根据 mask_fields is None 选择对应业务分支。
    if mask_fields is None:

        # 复用共享边界 app.core.config，避免在本模块复制其规则
        from app.core.config import settings

        # 准备 mask_fields，作为当前流程的中间状态或输出数据。
        mask_fields = settings.AUDIT_MASK_FIELDS.split(",") if settings.AUDIT_MASK_FIELDS else []
        # 准备 mask_fields，作为当前流程的中间状态或输出数据。
        mask_fields = [f.strip().lower() for f in mask_fields]

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _mask_dict(data, [f.lower() for f in mask_fields])
