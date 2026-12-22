"""
日志链路追踪上下文模块.

该模块基于 Python 的 ContextVar 实现请求级别的链路追踪 ID 管理,
为每个请求生成唯一的 trace_id 并在异步上下文中安全传递.公共日志格式器通过
get_trace_id 读取上下文并输出独立字段,便于分布式场景下
快速定位同一请求链路中的所有日志.
"""

# 模块说明：实现 log_context 的职责、边界和可观察行为。

# 请求作用域必须恢复原上下文，避免顺序请求或取消后沿用其他请求的编号。
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 log_context 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 ContextVar 依赖，使 log_context 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 uuid 依赖，使 log_context 使用标准接口完成其职责
import uuid


# 调用 ContextVar 获取 _trace_id，供后续业务分支继续处理。
_trace_id: ContextVar[str] = ContextVar("trace_id", default="")


@contextmanager
def trace_id_context(trace_id: str) -> Iterator[None]:
    """Keep one identifier through response completion and restore the caller's context."""
    # 外层 ASGI 作用域覆盖提前拒绝、500 和流式清理，子任务继承同一编号。
    token = _trace_id.set(trace_id)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 空值
        yield
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 异常或取消也必须恢复，不能让后续请求继承已经结束的追踪编号。
        _trace_id.reset(token)


# 业务意图：获取当前请求上下文中的追踪ID.
def get_trace_id() -> str:
    """
    获取当前请求上下文中的追踪ID.

    从 ContextVar 中读取 trace_id,用于日志追踪和请求链路关联.
    若未设置则返回空字符串.

    Returns:
        str: 当前请求的追踪ID,未设置时为空字符串.
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _trace_id.get()


# 业务意图：设置当前请求上下文中的追踪ID.
def set_trace_id(trace_id: str | None = None) -> str:
    """
    设置当前请求上下文中的追踪ID.

    将 trace_id 存入 ContextVar,供后续日志输出和请求链路追踪使用.
    若未提供 trace_id,则自动生成12位随机十六进制字符串.

    Args:
        trace_id (str): 要设置的追踪ID,为 None 时自动生成.

    Returns:
        str: 实际设置的追踪ID.
    """
    # 根据 trace_id is None 选择对应业务分支。
    if trace_id is None:
        # 准备 trace_id，作为当前流程的中间状态或输出数据。
        trace_id = uuid.uuid4().hex[:12]
    # 调用 set 完成当前阶段的外部交互或状态处理。
    _trace_id.set(trace_id)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return trace_id
