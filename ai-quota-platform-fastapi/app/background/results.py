"""管理每个后台 pass 的业务计数，并通过 ContextVar 隔离并发任务。"""

# 模块说明：实现 results 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Iterator 依赖，使 results 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 results 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 ContextVar 依赖，使 results 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 dataclass, field 依赖，使 results 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 Any 依赖，使 results 使用标准接口完成其职责
from typing import Any


# 业务意图：记录领取、处理结果和命名业务指标。
@dataclass(slots=True)
class PassCounts:
    """记录领取、处理结果和命名业务指标。

    ``reported`` 区分 runner 明确报告的零工作与完全没有报告计数的 pass；后者
    仍可完成，但不会被误判为已知空跑。
    """

    # 准备 claimed，作为当前流程的中间状态或输出数据。
    claimed: int | None = None
    # 准备 succeeded，作为当前流程的中间状态或输出数据。
    succeeded: int = 0
    # 准备 failed，作为当前流程的中间状态或输出数据。
    failed: int = 0
    # 准备 skipped，作为当前流程的中间状态或输出数据。
    skipped: int = 0
    # 准备 pending，作为当前流程的中间状态或输出数据。
    pending: int = 0
    # 调用 field 获取 details，供后续业务分支继续处理。
    details: dict[str, int] = field(default_factory=dict)
    # 准备 reported，作为当前流程的中间状态或输出数据。
    reported: bool = False

    # 业务意图：返回已有成功、失败或待处理结果的项目数。
    @property
    def processed(self) -> int:
        """返回已有成功、失败或待处理结果的项目数。"""

        # skipped 表示没有进入处理，不计入 processed；claimed 也可能只表示领取。
        return self.succeeded + self.failed + self.pending

    # 业务意图：只有已报告且所有计数/明细均为零时才判定为已知空跑。
    @property
    def empty(self) -> bool:
        """只有已报告且所有计数/明细均为零时才判定为已知空跑。"""

        # 未报告的默认零值不能证明没有工作，因此必须先检查 reported。
        return self.reported and not (self.processed or self.skipped or self.claimed or any(self.details.values()))

    # 业务意图：按报告状态、失败、待处理和跳过计数生成 pass 终态名称。
    @property
    def outcome(self) -> str:
        """按报告状态、失败、待处理和跳过计数生成 pass 终态名称。"""

        # 没有显式计数时只说明 runner 返回完成，不能推断业务项成功。
        if not self.reported:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "completed"
        # 存在失败项时，仍有成功项则是 partial，否则整批失败。
        if self.failed:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "partial" if self.succeeded else "failed"
        # 没有失败但仍有待处理项，表示本轮未完成全部工作。
        if self.pending:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "pending"
        # 只有跳过且没有任何 processed 项时，才把结果标记为 skipped。
        if self.skipped and not self.processed:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "skipped"
        # 已知零工作是 idle；其余已报告且无失败/待处理的项视为 succeeded。
        return "idle" if self.empty else "succeeded"

    # 业务意图：转换为可持久化的计数摘要，未报告的结果计数保持为 ``None``。
    def to_dict(self) -> dict[str, Any]:
        """转换为可持久化的计数摘要，未报告的结果计数保持为 ``None``。"""

        # details 只复制命名整数指标，避免把 runner 返回的任意对象写入任务状态。
        return {
            "claimed": self.claimed,
            "processed": self.processed if self.reported else None,
            "succeeded": self.succeeded if self.reported else None,
            "failed": self.failed if self.reported else None,
            "skipped": self.skipped if self.reported else None,
            "pending": self.pending if self.reported else None,
            "details": dict(self.details),
        }

    # 业务意图：采纳 runner 返回的显式计数字典，不猜测普通整数的业务含义。
    def adopt_returned_counts(self, value: object) -> None:
        """采纳 runner 返回的显式计数字典，不猜测普通整数的业务含义。"""

        # 已由子任务记录、非字典或没有 failed 标记的返回值不覆盖当前上下文计数。
        if self.reported or not isinstance(value, dict) or "failed" not in value:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 准备 names，作为当前流程的中间状态或输出数据。
        names = {"claimed", "succeeded", "completed", "failed", "skipped", "pending"}
        # 准备 counts，作为当前流程的中间状态或输出数据。
        counts = {key: count for key, count in value.items() if key in names}
        # 所有已识别计数都必须是非负的真正 int，bool 等子类也不接受。
        if any(type(count) is not int or count < 0 for count in counts.values()):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("pass counters must be nonnegative integers")
        # completed 是旧 runner 使用的成功字段；明确的 succeeded 优先于 completed。
        self.claimed = counts.get("claimed")
        # 调用 get 获取 self.succeeded，供后续业务分支继续处理。
        self.succeeded = counts.get("succeeded", counts.get("completed", 0))
        # 调用 get 获取 self.failed，供后续业务分支继续处理。
        self.failed = counts.get("failed", 0)
        # 调用 get 获取 self.skipped，供后续业务分支继续处理。
        self.skipped = counts.get("skipped", 0)
        # 调用 get 获取 self.pending，供后续业务分支继续处理。
        self.pending = counts.get("pending", 0)
        # 准备 self.reported，作为当前流程的中间状态或输出数据。
        self.reported = True


# 调用 ContextVar 获取 _current_counts，供后续业务分支继续处理。
_current_counts: ContextVar[PassCounts | None] = ContextVar("poller_pass_counts", default=None)


# 业务意图：为一个 pass 及其上下文继承的子任务提供独立可变计数集。
@contextmanager
def collect_pass_counts() -> Iterator[PassCounts]:
    """为一个 pass 及其上下文继承的子任务提供独立可变计数集。"""

    # 调用 PassCounts 获取 counts，供后续业务分支继续处理。
    counts = PassCounts()
    # ContextVar token 用于 finally 中精确恢复进入上下文前的计数集。
    token = _current_counts.set(counts)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # yield 让调用方在上下文内执行 runner，并可由子任务追加同一 pass 的计数。
        yield counts
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 无论 runner 正常返回还是抛出异常，都不能把本 pass 的上下文泄漏给外层任务。
        _current_counts.reset(token)


# 业务意图：追加已知业务结果，不改变 runner 原有返回值契约。
def record_pass_counts(
    *,
    claimed: int | None = None,
    succeeded: int = 0,
    failed: int = 0,
    skipped: int = 0,
    pending: int = 0,
    details: dict[str, int] | None = None,
) -> None:
    """追加已知业务结果，不改变 runner 原有返回值契约。"""

    # 调用 get 获取 counts，供后续业务分支继续处理。
    counts = _current_counts.get()
    # 没有采集上下文时保持 no-op，使业务函数可独立调用而不依赖 Poller。
    if counts is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = [succeeded, failed, skipped, pending, *(details or {}).values()]
    # 根据 claimed is not None 选择对应业务分支。
    if claimed is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        values.append(claimed)
    # 计数必须是非负整数；details 也进入同一校验，防止状态摘要出现负数。
    if any(type(value) is not int or value < 0 for value in values):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("pass counters must be nonnegative integers")
    # 准备 counts.reported，作为当前流程的中间状态或输出数据。
    counts.reported = True
    # 根据 claimed is not None 选择对应业务分支。
    if claimed is not None:
        # 准备 counts.claimed，作为当前流程的中间状态或输出数据。
        counts.claimed = (counts.claimed or 0) + claimed
    # 准备 counts.succeeded，作为当前流程的中间状态或输出数据。
    counts.succeeded += succeeded
    # 准备 counts.failed，作为当前流程的中间状态或输出数据。
    counts.failed += failed
    # 准备 counts.skipped，作为当前流程的中间状态或输出数据。
    counts.skipped += skipped
    # 准备 counts.pending，作为当前流程的中间状态或输出数据。
    counts.pending += pending
    # 相同名称的明细跨子任务累加，而不是以后一次值覆盖先前结果。
    for name, value in (details or {}).items():
        # 准备 counts.details[name]，作为当前流程的中间状态或输出数据。
        counts.details[name] = counts.details.get(name, 0) + value
