"""Pagination envelopes independent of query, authorization and row serialization."""

# 模块说明：实现 pagination 的职责、边界和可观察行为。

# 装配 ceil 依赖，使 pagination 使用标准接口完成其职责
from math import ceil

# 装配 Any 依赖，使 pagination 使用标准接口完成其职责
from typing import Any


# 业务意图：Keep each endpoint's existing envelope, including optional page count.
def page_payload(
    items: list[Any],
    *,
    page: int,
    per_page: int,
    total: int,
    include_pages: bool = True,
) -> dict[str, Any]:
    """Keep each endpoint's existing envelope, including optional page count."""
    # 准备 result，作为当前流程的中间状态或输出数据。
    result = {"items": items, "page": page, "per_page": per_page, "total": total}
    # 根据 include_pages 选择对应业务分支。
    if include_pages:
        # 准备 result['pages']，作为当前流程的中间状态或输出数据。
        result["pages"] = ceil(total / per_page) if total else 0
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result
