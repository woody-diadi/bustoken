"""Shared SQLAlchemy primitives for the domain model registry."""

# 模块说明：实现 model_support 的职责、边界和可观察行为。

# 字段名由各导出入口提供，保留 mapper key 与 table name 的不同契约。
from collections.abc import Callable, Iterable

# 装配 datetime 依赖，使 model_support 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 model_support 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 model_support 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import DECIMAL, Integer, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import inspect as sa_inspect

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import DATETIME

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import NoInspectionAvailable

# 复用活动 InstanceState，仍逐列读取当前值与过期状态。
from sqlalchemy.orm import InstanceState, Mapped, mapped_column

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm.exc import UnmappedInstanceError

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as utc_naive_now


# 准备 AMOUNT_PRECISION，作为当前流程的中间状态或输出数据。
AMOUNT_PRECISION = 24
# 准备 AMOUNT_SCALE，作为当前流程的中间状态或输出数据。
AMOUNT_SCALE = 12
# 调用 DECIMAL 获取 AmountType，供后续业务分支继续处理。
AmountType: DECIMAL[Decimal] = DECIMAL(AMOUNT_PRECISION, AMOUNT_SCALE)
# 调用 DATETIME 获取 UtcDateTime，供后续业务分支继续处理。
UtcDateTime = DATETIME(fsp=6)
# 调用 Decimal 获取 ZERO_AMOUNT，供后续业务分支继续处理。
ZERO_AMOUNT = Decimal("0")


# 业务意图：Read a mapped column without implicit sync IO.
def loaded_column_value(model: Any, name: str) -> Any:
    """Read a mapped column without implicit sync IO.

    Server-side ``onupdate`` / ``server_default`` columns expire after flush or
    commit.  ``getattr`` would then run a sync SELECT and raise MissingGreenlet
    under AsyncSession.
    """

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 sa_inspect 获取 state，供后续业务分支继续处理。
        state = sa_inspect(model)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (NoInspectionAvailable, UnmappedInstanceError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return getattr(model, name)
    # 单列读取与整行导出共用安全取值，避免过期列退回同步懒加载。
    return _state_column_value(model, name, state)


def _state_column_value(model: Any, name: str, state: InstanceState[Any]) -> Any:
    """读取当前 ORM 状态，保留已加载、committed 和未加载字段的原优先级。"""
    # 不复制状态或字段字典；前一个 serializer 的修改必须对下一列可见。
    loaded = state.dict
    # 根据 loaded is not None and name in loaded 选择对应业务分支。
    if loaded is not None and name in loaded:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return loaded[name]
    # 根据 name in state.unloaded or name in state.expired_attributes 选择对应业务分支。
    if name in state.unloaded or name in state.expired_attributes:
        # 准备 committed，作为当前流程的中间状态或输出数据。
        committed = state.committed_state
        # 根据 committed is not None and name in committed 选择对应业务分支。
        if committed is not None and name in committed:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return committed[name]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return getattr(model, name)


# 业务意图：Export loaded public columns without triggering synchronous ORM I/O.
def public_columns(
    model: Any,
    *,
    serializer: Callable[[Any], Any],
    hidden: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Export loaded public columns without triggering synchronous ORM I/O."""
    # 准备 blocked，作为当前流程的中间状态或输出数据。
    blocked = hidden or frozenset()
    # 惰性筛选仍在每列读取前执行，serializer 对隐藏集合的修改保持可见。
    names = (column.name for column in model.__table__.columns if column.name not in blocked)
    # 将 serialize_loaded_columns、model、names、serializer 交还调用方，作为 public_columns 的处理结果
    return serialize_loaded_columns(model, names, serializer=serializer)


def serialize_loaded_columns(model: Any, names: Iterable[str], *, serializer: Callable[[Any], Any]) -> dict[str, Any]:
    """按调用方原字段顺序安全导出，在当前同步遍历内复用实例状态。"""
    # 只在遇到首个公开字段时检查一次；空表和全部隐藏时不做准备工作。
    state: InstanceState[Any] | None = None
    # 保存 inspected 的阶段状态，供 serialize_loaded_columns 后续判断与输出复用
    inspected = False
    # 为 serialize_loaded_columns 固定 result 的成员与顺序，后续处理以此集合为边界
    result: dict[str, Any] = {}
    # 逐轮处理 names，使 serialize_loaded_columns 按声明的范围推进
    for name in names:
        # 只复用活动状态引用，不把未加载字段转为隐式 getattr 查询。
        if not inspected:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 经 sa_inspect 取得 state，供 serialize_loaded_columns 后续步骤使用
                state = sa_inspect(model)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except (NoInspectionAvailable, UnmappedInstanceError):
                # 普通对象沿用 getattr，不把缺失属性或其异常转换成空值。
                state = None
            # 保存 inspected 的阶段状态，供 serialize_loaded_columns 后续判断与输出复用
            inspected = True
        # 只复用 inspection 结果，不缓存列值；serializer 顺序和每列调用次数保持。
        value = getattr(model, name) if state is None else _state_column_value(model, name, state)
        # 经 serializer 取得 result[name]，供 serialize_loaded_columns 后续步骤使用
        result[name] = serializer(value)
    # 将 result 交还调用方，作为 serialize_loaded_columns 的处理结果
    return result


# 业务意图：UTC microsecond timestamps used by domain tables.
class TimestampMixin:
    """UTC microsecond timestamps used by domain tables.

    MySQL sessions are required to run in UTC.  ``DATETIME(6)`` is deliberate:
    timezone conversion happens at the API boundary while the database keeps a
    single UTC representation.

    ``updated_at`` uses a Python onupdate so UPDATE does not expire the column
    and async serializers can read it without a hidden refresh query.
    """

    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, server_default=func.now())
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=utc_naive_now,
    )


# 业务意图：Optimistic concurrency version shared by mutable and projected rows.
class VersionMixin:
    """Optimistic concurrency version shared by mutable and projected rows."""

    # 调用 mapped_column 获取 version，供后续业务分支继续处理。
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
