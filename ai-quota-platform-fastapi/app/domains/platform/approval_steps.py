"""Shared serial approval ordering rules for request and stored-template validation."""

# Keep this rule independent of HTTP, Pydantic and ORM objects so every entry point uses it.
from collections.abc import Iterable


def valid_approval_step_orders(orders: Iterable[int]) -> bool:
    """Accept a nonempty set of integer orders containing exactly 1 through N."""
    # Materialize only configured steps; a hostile large order must never allocate a matching range.
    values = list(orders)
    # 根据 values、any、int、value、type 识别可提前完成的路径，避免继续执行后续步骤
    if not values or any(type(value) is not int for value in values):
        # 将 此分支约定的值 交还调用方，作为 valid_approval_step_orders 的处理结果
        return False
    # Sorting compares identities without renumbering their associated approvers or mutating the caller.
    return sorted(values) == list(range(1, len(values) + 1))
