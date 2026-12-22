"""Request-local immutable calendar evidence, using the existing calendar evaluator."""

# Only this calendar boundary freezes Pydantic data; no shared cache or alternate evaluator is introduced.
from collections.abc import Iterator, Mapping

# 装配 dataclass 依赖，使 pricing_calendar 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 datetime 依赖，使 pricing_calendar 使用标准接口完成其职责
from datetime import datetime

# 装配 MappingProxyType 依赖，使 pricing_calendar 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Any, cast 依赖，使 pricing_calendar 使用标准接口完成其职责
from typing import Any, cast

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel

# 复用共享边界 app.domains.accounting.payg_schedule，避免在本模块复制其规则
from app.domains.accounting.payg_schedule import PaygSchedule


@dataclass(frozen=True, slots=True)
class _CalendarView:
    """Expose validated calendar model attributes without permitting nested mutation."""

    # Pydantic calendar fields become immutable attribute data, not another mutable model copy.
    values: Mapping[str, Any]

    def __getattr__(self, name: str) -> Any:
        """Keep the original evaluator's attribute reads and ordinary missing-attribute behavior."""
        # Restrict access to the original validated fields; arbitrary attributes cannot be installed.
        try:
            # 将 self.values、name 交还调用方，作为 __getattr__ 的处理结果
            return self.values[name]
        # 捕获此处列出的异常，按该分支的规则处理失败
        except KeyError:
            # 终止 __getattr__ 此条失败路径，将异常交给调用方决定后续处理
            raise AttributeError(name) from None


def _freeze_calendar(value: Any) -> Any:
    """Freeze the bounded calendar tree, including all nested model fields and containers."""
    # Preserve date/time scalar types required by the original DST and interval helpers.
    if isinstance(value, BaseModel):
        # 将 _CalendarView、MappingProxyType、key、_freeze_calendar、t… 交还调用方，作为 _freeze_calendar 的处理结果
        return _CalendarView(
            MappingProxyType({key: _freeze_calendar(getattr(value, key)) for key in type(value).model_fields})
        )
    # 根据 isinstance、value、Mapping 识别可提前完成的路径，避免继续执行后续步骤
    if isinstance(value, Mapping):
        # 将 MappingProxyType、key、_freeze_calendar、item、value.items 交还调用方，作为 _freeze_calendar 的处理结果
        return MappingProxyType({key: _freeze_calendar(item) for key, item in value.items()})
    # 根据 isinstance、value、list、tuple 识别可提前完成的路径，避免继续执行后续步骤
    if isinstance(value, (list, tuple)):
        # 将 tuple、_freeze_calendar、item、value 交还调用方，作为 _freeze_calendar 的处理结果
        return tuple(_freeze_calendar(item) for item in value)
    # 将 value 交还调用方，作为 _freeze_calendar 的处理结果
    return value


def calendar_json(value: Any) -> Any:
    """Return detached JSON containers, never an alias to the request's immutable evidence."""
    # A new container at every depth lets callers serialize or edit output without changing pricing.
    if isinstance(value, Mapping):
        # 将 key、calendar_json、item、value.items 交还调用方，作为 calendar_json 的处理结果
        return {key: calendar_json(item) for key, item in value.items()}
    # 根据 isinstance、value、list、tuple 识别可提前完成的路径，避免继续执行后续步骤
    if isinstance(value, (list, tuple)):
        # 将 calendar_json、item、value 交还调用方，作为 calendar_json 的处理结果
        return [calendar_json(item) for item in value]
    # 将 value 交还调用方，作为 calendar_json 的处理结果
    return value


@dataclass(frozen=True, slots=True, init=False)
class ValidatedCalendar(Mapping[str, Any]):
    """Immutable JSON-facing evidence plus a validated view of the same calendar."""

    # Neither view is exported into a process cache; dataclass replacements may share them in one request.
    _payload: Mapping[str, Any]
    # 固定 _model 的字段类型边界，供构造与后续校验保持一致
    _model: _CalendarView

    def __init__(self, value: Mapping[str, Any]) -> None:
        """Validate external calendar data once and own independent frozen representations."""
        # Use the existing input validators for dimensions, overlap, timezone and dated DST boundaries.
        parsed = PaygSchedule.model_validate(calendar_json(value))
        # 调用 object.__setattr__ 完成 __init__ 此阶段的边界操作
        object.__setattr__(self, "_payload", _freeze_calendar(parsed.model_dump(mode="json")))
        # 调用 object.__setattr__ 完成 __init__ 此阶段的边界操作
        object.__setattr__(self, "_model", _freeze_calendar(parsed))

    def __getitem__(self, key: str) -> Any:
        """Read the normalized calendar payload through the existing mapping contract."""
        # Nested containers are also immutable; a shallow dict conversion cannot expose mutable evidence.
        return self._payload[key]

    def __iter__(self) -> Iterator[str]:
        """Enumerate the same fields that the validated calendar serializes."""
        # Mapping callers retain the normalized JSON field order.
        return iter(self._payload)

    def __len__(self) -> int:
        """Return the number of normalized top-level calendar fields."""
        # No model or container reconstruction is needed for mapping operations.
        return len(self._payload)

    def resolve(self, model_id: int, tier: str, at: datetime) -> dict:
        """Evaluate the immutable attribute view using the sole existing pricing algorithm."""
        # PaygSchedule.resolve only reads validated attributes; the view preserves their scalar types.
        # The cast describes that read-only attribute contract, not an unchecked input-validation bypass.
        return PaygSchedule.resolve(cast(PaygSchedule, self._model), model_id, tier, at)
