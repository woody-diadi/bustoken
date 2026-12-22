"""Pure response-field preview shared with active quota collection."""

# 只解析用户提交的样例，不发送网络请求，也不读取账户凭据。
from decimal import InvalidOperation

# 装配 json 依赖，使 mapping_preview 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 mapping_preview 使用标准接口完成其职责
from typing import Any

# 装配 QuotaSourceConfigurationError, QuotaSourceDefinition, QuotaSourceValidator, extract_response_fields 依赖，使 mappi…
from .source import QuotaSourceConfigurationError, QuotaSourceDefinition, QuotaSourceValidator, extract_response_fields


def preview_response_mapping(definition: QuotaSourceDefinition, payload: Any) -> dict[str, Any]:
    """Preview the exact compiled paths and scalar type checks used by polling."""
    # 样例和映射都有固定上限，不能借预览接口执行代码或扩展网络白名单。
    if (
        not isinstance(payload, dict)
        or len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) > definition.max_response_bytes
    ):
        # 终止 preview_response_mapping 此条失败路径，将异常交给调用方决定后续处理
        raise QuotaSourceConfigurationError("quota_upstream_payload_invalid")
    # 按查询约定提取 mappings，让后续逻辑区分空结果和实际记录
    mappings = QuotaSourceValidator.compile_mappings(definition)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 extract_response_fields 取得 (groups, missing_count)，供 preview_response_mapping 后续步骤使用
        groups, missing_count = extract_response_fields(mappings, payload)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, TypeError, InvalidOperation) as exc:
        # 终止 preview_response_mapping 此条失败路径，将异常交给调用方决定后续处理
        raise QuotaSourceConfigurationError("quota_upstream_payload_invalid") from exc
    # 展示原始值而非推导快照；found 将零、false、null 与缺失路径区分开。
    fields = []
    # 逐轮处理 mappings，使 preview_response_mapping 按声明的范围推进
    for item in mappings:
        # 保存 values 的阶段状态，供 preview_response_mapping 后续判断与输出复用
        values = groups[item.resource_key]
        # 通过 fields.append 维护 preview_response_mapping 的阶段集合，使后续成员处理基于最新状态
        fields.append(
            {
                "window_type": item.resource_key.window_type.value,
                "native_resource_code": item.resource_key.native_resource_code,
                "field": item.field_name,
                "label": item.label or item.field_name,
                "type": item.data_type,
                "unit": item.unit,
                "found": item.field_name in values,
                "value": values.get(item.field_name),
            }
        )
    # 将 fields、missing_count 交还调用方，作为 preview_response_mapping 的处理结果
    return {"fields": fields, "missing_count": missing_count}
