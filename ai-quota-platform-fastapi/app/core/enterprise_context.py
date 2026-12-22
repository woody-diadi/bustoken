"""
多企业上下文管理模块.

该模块通过 ContextVar 为每个请求维护企业隔离上下文,存储当前请求的
企业 ID 和管理员标识.在整个请求生命周期内,业务层可随时获取当前企业
信息以实现数据隔离,无需在每个函数调用中显式传递 enterprise_id.
"""

# 模块说明：实现 enterprise_context 的职责、边界和可观察行为。

# 装配 ContextVar 依赖，使 enterprise_context 使用标准接口完成其职责
from contextvars import ContextVar


# 调用 ContextVar 获取 _enterprise_id，供后续业务分支继续处理。
_enterprise_id: ContextVar[int | None] = ContextVar("enterprise_id", default=None)
# 调用 ContextVar 获取 _is_admin，供后续业务分支继续处理。
_is_admin: ContextVar[bool] = ContextVar("is_admin", default=False)


# 业务意图：设置当前请求的企业上下文.
def set_enterprise_context(enterprise_id: int | None, is_admin: bool = False) -> None:
    """
    设置当前请求的企业上下文.

    通过 ContextVar 在请求级别存储 enterprise_id 和 is_admin
    标识,实现协程隔离的多企业数据访问控制.由认证中间件
    或依赖注入函数在请求进入时调用,确保后续业务逻辑可
    通过 get_current_enterprise_id() 和 is_current_admin()
    获取当前企业信息.

    Args:
        enterprise_id: 当前请求所属企业 ID,
            系统管理员为 None.
        is_admin: 是否为系统管理员,默认 False.
    """
    # 调用 set 完成当前阶段的外部交互或状态处理。
    _enterprise_id.set(enterprise_id)
    # 调用 set 完成当前阶段的外部交互或状态处理。
    _is_admin.set(is_admin)


# 业务意图：获取当前请求的企业 ID.
def get_current_enterprise_id() -> int | None:
    """
    获取当前请求的企业 ID.

    从 ContextVar 中读取由 set_enterprise_context() 设置的
    enterprise_id,用于数据查询时的企业隔离过滤.

    Returns:
        当前企业 ID,系统管理员请求返回 None.
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _enterprise_id.get()


# 业务意图：判断当前请求是否为系统管理员.
def is_current_admin() -> bool:
    """
    判断当前请求是否为系统管理员.

    读取由 set_enterprise_context() 设置的 is_admin 标识,
    用于接口权限校验和数据范围控制.

    Returns:
        True 表示当前请求为系统管理员,
        False 表示普通用户.
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _is_admin.get()
