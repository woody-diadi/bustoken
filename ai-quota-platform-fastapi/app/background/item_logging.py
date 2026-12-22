"""统一后台单项诊断，关联执行轮次并对重复等待结果做有界采样。"""

# 模块说明：实现 item_logging 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 OrderedDict 依赖，使 item_logging 使用标准接口完成其职责
from collections import OrderedDict

# 装配 Iterator, Mapping 依赖，使 item_logging 使用标准接口完成其职责
from collections.abc import Iterator, Mapping

# 装配 contextmanager 依赖，使 item_logging 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 ContextVar 依赖，使 item_logging 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 dataclass 依赖，使 item_logging 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 item_logging 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 item_logging 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 item_logging 使用标准接口完成其职责
import logging

# 装配 Path 依赖，使 item_logging 使用标准接口完成其职责
from pathlib import Path

# 装配 monotonic 依赖，使 item_logging 使用标准接口完成其职责
from time import monotonic

# 装配 extract_tb 依赖，使 item_logging 使用标准接口完成其职责
from traceback import extract_tb

# 后台动作与请求共用预期拒绝分类，真正的检查或数据库故障必须可见。
from app.core.request_errors import is_expected_rejection


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger("app.scheduled_tasks.items")
# 准备 ItemIdentifiers，作为当前流程的中间状态或输出数据。
ItemIdentifiers = Mapping[str, str | int | None]


# 业务意图：按业务项记住最近状态；失败每次记录，等待/跳过在变化或到期时记录。
class ItemLogSampler:
    """按业务项记住最近状态；失败每次记录，等待/跳过在变化或到期时记录。"""

    # 业务意图：配置重复状态的最小输出间隔和进程内缓存上限。
    def __init__(self, repeat_seconds: int = 1800, *, capacity: int = 4096) -> None:
        """配置重复状态的最小输出间隔和进程内缓存上限。"""
        # 根据 repeat_seconds <= 0 or capacity <= 0 选择对应业务分支。
        if repeat_seconds <= 0 or capacity <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("positive repeat interval and cache capacity are required")
        # 准备 self.repeat_seconds，作为当前流程的中间状态或输出数据。
        self.repeat_seconds = repeat_seconds
        # 准备 self.capacity，作为当前流程的中间状态或输出数据。
        self.capacity = capacity
        # 调用 OrderedDict 获取 self._seen，供后续业务分支继续处理。
        self._seen: OrderedDict[tuple[str, str, str], tuple[str, float, int]] = OrderedDict()

    # 业务意图：返回被采样掉的重复次数；None 表示本次仍应抑制。
    def observe(self, key: tuple[str, str, str], state: str, *, always: bool = False) -> int | None:
        """返回被采样掉的重复次数；None 表示本次仍应抑制。"""
        # 调用 monotonic 获取 now，供后续业务分支继续处理。
        now = monotonic()
        # 调用 pop 获取 previous，供后续业务分支继续处理。
        previous = self._seen.pop(key, None)
        # 准备 suppressed，作为当前流程的中间状态或输出数据。
        suppressed = previous[2] if previous else 0
        # 根据 previous and previous[0] == state and (not always) and (now - previous[1] < self.… 选择对应业务分支。
        if previous and previous[0] == state and not always and now - previous[1] < self.repeat_seconds:
            # 准备 self._seen[key]，作为当前流程的中间状态或输出数据。
            self._seen[key] = (state, previous[1], suppressed + 1)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 准备 self._seen[key]，作为当前流程的中间状态或输出数据。
        self._seen[key] = (state, now, 0)
        # 根据 len(self._seen) > self.capacity 选择对应业务分支。
        if len(self._seen) > self.capacity:
            # 调用 popitem 完成当前阶段的外部交互或状态处理。
            self._seen.popitem(last=False)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return suppressed


# 业务意图：由 Poller 注入并自动传递给 asyncio 子任务的只读轮次信息。
@dataclass(frozen=True, slots=True)
class PassLogContext:
    """由 Poller 注入并自动传递给 asyncio 子任务的只读轮次信息。"""

    # 准备 name，作为当前流程的中间状态或输出数据。
    name: str
    # 准备 pass_id，作为当前流程的中间状态或输出数据。
    pass_id: str
    # 准备 owner，作为当前流程的中间状态或输出数据。
    owner: str
    # 准备 sampler，作为当前流程的中间状态或输出数据。
    sampler: ItemLogSampler


# 调用 ContextVar 获取 _current_pass，供后续业务分支继续处理。
_current_pass: ContextVar[PassLogContext | None] = ContextVar("poller_item_log_context", default=None)


# 业务意图：在运行/续租任务创建前注入上下文，并在异常或取消后恢复外层上下文。
@contextmanager
def pass_log_context(name: str, pass_id: str, owner: str, sampler: ItemLogSampler) -> Iterator[None]:
    """在运行/续租任务创建前注入上下文，并在异常或取消后恢复外层上下文。"""
    # 调用 set 获取 token，供后续业务分支继续处理。
    token = _current_pass.set(PassLogContext(name, pass_id, owner, sampler))
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 reset 完成当前阶段的外部交互或状态处理。
        _current_pass.reset(token)


# 业务意图：记录显式业务标识和原因；正常跳过只写 DEBUG，不序列化业务对象或异常消息。
def log_item_result(
    status: str,
    *,
    entity: str,
    identifiers: ItemIdentifiers,
    reason_code: str | None = None,
    retry_at: datetime | None = None,
    error: BaseException | None = None,
    routine: bool = False,
) -> None:
    """记录显式业务标识和原因；正常跳过只写 DEBUG，不序列化业务对象或异常消息。"""
    # 调用 get 获取 context，供后续业务分支继续处理。
    context = _current_pass.get()
    # 调用 dumps 获取 identity，供后续业务分支继续处理。
    identity = json.dumps(dict(identifiers), ensure_ascii=False, sort_keys=True)
    # 准备 code，作为当前流程的中间状态或输出数据。
    code = (
        reason_code or (getattr(error, "code", None) if error else None) or (type(error).__name__ if error else status)
    )
    # 准备 code，作为当前流程的中间状态或输出数据。
    code = str(code).replace("\r", " ").replace("\n", " ")[:256]
    # 准备 level，作为当前流程的中间状态或输出数据。
    level = (
        logging.ERROR
        if error is not None and not is_expected_rejection(error)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else logging.DEBUG
        if routine
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else logging.WARNING
        if status in {"failed", "unknown", "partial"} or error
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else logging.INFO
    )
    # 根据 not logger.isEnabledFor(level) 选择对应业务分支。
    if not logger.isEnabledFor(level):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 准备 suppressed，作为当前流程的中间状态或输出数据。
    suppressed = 0
    # 根据 context and (not routine) 选择对应业务分支。
    if context and not routine:
        # 调用 observe 获取 sampled，供后续业务分支继续处理。
        sampled = context.sampler.observe(
            (context.name, entity, identity),
            f"{status}:{code}:{type(error).__name__ if error else '-'}",
            always=status in {"failed", "partial"},
        )
        # 根据 sampled is None 选择对应业务分支。
        if sampled is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 准备 suppressed，作为当前流程的中间状态或输出数据。
        suppressed = sampled
    # 准备 retry_text，作为当前流程的中间状态或输出数据。
    retry_text = "-"
    # 根据 retry_at is not None 选择对应业务分支。
    if retry_at is not None:
        # 准备 retry_text，作为当前流程的中间状态或输出数据。
        retry_text = (
            retry_at.replace(tzinfo=UTC).isoformat()
            if retry_at.tzinfo is None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else retry_at.astimezone(UTC).isoformat()
        )
    # 保留异常位置供定位，同时不把异常消息中的凭证、原始响应或 SQL 参数写入明细。
    error_at = "-"
    # 根据 error is not None and error.__traceback__ is not None 选择对应业务分支。
    if error is not None and error.__traceback__ is not None:
        # 调用 join 获取 error_at，供后续业务分支继续处理。
        error_at = " > ".join(
            f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}" for frame in extract_tb(error.__traceback__)[-6:]
        )
    # 调用 log 完成当前阶段的外部交互或状态处理。
    logger.log(
        level,
        "job item name=%s pass_id=%s owner=%s status=%s entity=%s identifiers=%s "
        "reason_code=%s retry_at=%s error_type=%s error_at=%s suppressed=%s",
        context.name if context else "-",
        context.pass_id if context else "-",
        context.owner if context else "-",
        status,
        entity,
        identity,
        code,
        retry_text,
        type(error).__name__ if error else "-",
        error_at,
        suppressed,
    )


# 业务意图：让未被业务层捕获的单项异常也携带标识，原样传播异常且不改变处理策略。
@contextmanager
def item_scope(entity: str, identifiers: ItemIdentifiers) -> Iterator[None]:
    """让未被业务层捕获的单项异常也携带标识，原样传播异常且不改变处理策略。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
        log_item_result("failed", entity=entity, identifiers=identifiers, error=exc)
        # 显式终止当前流程并向上层传递可识别的错误。
        raise
