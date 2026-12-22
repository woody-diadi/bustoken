"""Shared enterprise selection checks with domain-specific error adapters."""

# 模块说明：实现 enterprise_scope 的职责、边界和可观察行为。

# 装配 Any 依赖，使 enterprise_scope 使用标准接口完成其职责
from typing import Any


# 业务意图：Carry the failed scope check without choosing an HTTP or domain error code.
class EnterpriseScopeError(ValueError):
    """Carry the failed scope check without choosing an HTTP or domain error code."""

    # 业务意图：Keep the stable selection, missing or forbidden reason for adapters.
    def __init__(self, reason: str) -> None:
        """Keep the stable selection, missing or forbidden reason for adapters."""
        # 准备 self.reason，作为当前流程的中间状态或输出数据。
        self.reason = reason
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(reason)


# 业务意图：Resolve admin selection or enforce the authenticated enterprise's ownership.
def resolve_enterprise_scope(
    user: Any,
    requested: int | None,
    *,
    required: bool = True,
    integer_owner: bool = False,
) -> int | None:
    """Resolve admin selection or enforce the authenticated enterprise's ownership.

    integer_owner retains supply's stricter ORM boundary. Other domains have
    historically accepted int-convertible owner values; requested IDs stay intact.
    """
    # 根据 getattr(user, 'role', None) == 'admin' 选择对应业务分支。
    if getattr(user, "role", None) == "admin":
        # 根据 requested is None and required 选择对应业务分支。
        if requested is None and required:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise EnterpriseScopeError("selection")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return requested
    # 调用 getattr 获取 owner，供后续业务分支继续处理。
    owner = getattr(user, "enterprise_id", None)
    # 根据 owner is None 选择对应业务分支。
    if owner is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise EnterpriseScopeError("missing")
    # 根据 requested is not None and requested != owner 选择对应业务分支。
    if requested is not None and requested != owner:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise EnterpriseScopeError("forbidden")
    # 根据 integer_owner and (not isinstance(owner, int)) 选择对应业务分支。
    if integer_owner and not isinstance(owner, int):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise EnterpriseScopeError("missing")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return owner if integer_owner else int(owner)
