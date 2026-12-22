"""Second-resolution, half-open daily windows used by pricing and rate validation."""

# 模块说明：实现 time_windows 的职责、边界和可观察行为。

# 引入当前逻辑所需依赖，保持模块边界清晰。
from datetime import time


# 业务意图：Split overnight windows at midnight; equal boundaries describe an empty window.
def time_segments(start: time, end: time) -> tuple[tuple[int, int], ...]:
    """Split overnight windows at midnight; equal boundaries describe an empty window."""
    # 准备 start_seconds，作为当前流程的中间状态或输出数据。
    start_seconds = start.hour * 3600 + start.minute * 60 + start.second
    # 准备 end_seconds，作为当前流程的中间状态或输出数据。
    end_seconds = end.hour * 3600 + end.minute * 60 + end.second
    # 根据 start_seconds < end_seconds 选择对应业务分支。
    if start_seconds < end_seconds:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ((start_seconds, end_seconds),)
    # 根据 start_seconds > end_seconds 选择对应业务分支。
    if start_seconds > end_seconds:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ((start_seconds, 24 * 3600), (0, end_seconds))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ()


# 业务意图：Return whether two half-open segment sets overlap; touching edges do not.
def segments_overlap(left: tuple[tuple[int, int], ...], right: tuple[tuple[int, int], ...]) -> bool:
    """Return whether two half-open segment sets overlap; touching edges do not."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return any(a < d and c < b for a, b in left for c, d in right)
