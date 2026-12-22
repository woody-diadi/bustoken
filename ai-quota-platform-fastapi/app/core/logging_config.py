"""统一应用入口、Uvicorn 与后台任务的日志格式和初始化行为。"""

# 模块说明：实现 logging_config 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 copy 依赖，使 logging_config 使用标准接口完成其职责
from copy import copy

# 装配 UTC, datetime 依赖，使 logging_config 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 logging_config 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 logging_config 使用标准接口完成其职责
import logging

# 装配 sys 依赖，使 logging_config 使用标准接口完成其职责
import sys

# 装配 Any, TextIO 依赖，使 logging_config 使用标准接口完成其职责
from typing import Any, TextIO

# 复用共享边界 app.core.event_context，避免在本模块复制其规则
from app.core.event_context import event_identity

# 复用共享边界 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id

# Redaction and completion logging reuse the handlers supplied by the deployment configuration.
from app.core.log_safety import redact_text, safe_url

# 复用共享边界 app.core.request_logging，避免在本模块复制其规则
from app.core.request_logging import current as request_log_context

# 复用共享边界 app.core.service_role，避免在本模块复制其规则
from app.core.service_role import service_identity


# 准备 _LOG_FORMAT，作为当前流程的中间状态或输出数据。
_LOG_FORMAT = "[%(asctime)s] %(levelname)s | %(name)s | [%(trace_id)s] %(message)s | %(service_context)s"
# 准备 _LOGGER_NAMES，作为当前流程的中间状态或输出数据。
_LOGGER_NAMES = ("", "app", "app.scheduled_tasks", "uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi")


# 业务意图：使用本地时间、毫秒和 trace ID，保留原始消息与参数供其他 handler 使用。
class LogFormatter(logging.Formatter):
    """使用本地时间、毫秒和 trace ID，保留原始消息与参数供其他 handler 使用。"""

    # 业务意图：采用标准库的本地时间和毫秒格式，避免各入口另行定义日期格式。
    def __init__(self) -> None:
        """采用标准库的本地时间和毫秒格式，避免各入口另行定义日期格式。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(_LOG_FORMAT)

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        """Render server local time with milliseconds and an unambiguous UTC offset."""
        # The record epoch is an instant; converting it preserves the server log convention.
        local = datetime.fromtimestamp(record.created, UTC).astimezone()
        # 将 datefmt、local.strftime、local.isoformat 交还调用方，作为 formatTime 的处理结果
        return local.strftime(datefmt) if datefmt else local.isoformat(sep=" ", timespec="milliseconds")

    # 业务意图：补充一次 trace ID 字段，不向业务消息重复拼接前缀。
    def format(self, record: logging.LogRecord) -> str:
        """补充一次 trace ID 字段，不向业务消息重复拼接前缀。"""
        # 调用 setdefault 完成当前阶段的外部交互或状态处理。
        record.__dict__.setdefault("trace_id", get_trace_id() or "-")
        # 逐轮处理 Dict.items、service_identity、event_identity，使 format 按声明的范围推进
        for key, value in {**service_identity(), **event_identity()}.items():
            # 通过 record.__dict__.setdefault 维护 format 的阶段集合，使后续成员处理基于最新状态
            record.__dict__.setdefault(key, value)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        # Each handler gets its own exception cache and redacted message, leaving the original record intact.
        rendered = copy(record)
        # 按此处筛选与映射规则准备 identity，限定后续处理的数据范围
        identity: dict[str, Any] = {
            key: record.__dict__[key]
            for key in (
                "service_name",
                "process_role",
                "instance_id",
                "trace_id",
                "request_id",
                "attempt_no",
                "provider_attempt_id",
                "event_id",
                "enterprise_id",
                "trace_missing",
            )
            if key in record.__dict__
        }
        # 经 record.__dict__.get 取得 identity['event']，供 format 后续步骤使用
        identity["event"] = record.__dict__.get("event", record.name)
        # 经 redact_text 取得 rendered.service_context，供 format 后续步骤使用
        rendered.service_context = redact_text(json.dumps(identity, ensure_ascii=False, default=str))
        # 依据 record.name、isinstance、record.args、tuple、len 区分处理路径，保证 format 只执行适用分支
        if record.name == "uvicorn.access" and isinstance(record.args, tuple) and len(record.args) == 5:
            # 经 list 取得 args，供 format 后续步骤使用
            args = list(record.args)
            # 经 safe_url 取得 args[2]，供 format 后续步骤使用
            args[2] = safe_url(str(args[2]))
            # 经 tuple 取得 rendered.args，供 format 后续步骤使用
            rendered.args = tuple(args)
        # 为 format 固定 (rendered.msg, rendered.args) 的成员与顺序，后续处理以此集合为边界
        rendered.msg, rendered.args = redact_text(rendered.getMessage()), ()
        # 保存 rendered.exc_text 的阶段状态，供 format 后续判断与输出复用
        rendered.exc_text = None
        # 经 super(…).format 取得 output，供 format 后续步骤使用
        output = super().format(rendered)
        # Standard handlers/collectors inspect these derived fields after formatting; expose only protected text.
        record.message, record.asctime = rendered.message, rendered.asctime
        # 将 output 交还调用方，作为 format 的处理结果
        return output

    def formatException(self, ei: tuple) -> str:
        """Retain stack frames while masking credentials echoed in exception messages."""
        # 将 redact_text、super(…).formatException、ei、super 交还调用方，作为 formatException 的处理结果
        return redact_text(super().formatException(ei))


class AccessCompletionFilter(logging.Filter):
    """Replace only the native response-start summary for requests observed by the application."""

    # 定义函数 filter，接收 self, record
    def filter(self, record: logging.LogRecord) -> bool:
        # Protocol/server records outside the observer and structured SSE start/finish events remain visible.
        native = record.msg == '%s - "%s %s HTTP/%s" %d'
        # 经 request_log_context.get 取得 context，供 filter 后续步骤使用
        context = request_log_context.get()
        # 将 native、context、context.closed 交还调用方，作为 filter 的处理结果
        return not (native and context is not None and not context.closed)


# 业务意图：统一已有 handler 的格式；未配置时输出到 stdout，重复调用不增加 handler。
def configure_logging(*, stream: TextIO | None = None) -> None:
    """统一已有 handler 的格式；未配置时输出到 stdout，重复调用不增加 handler。

    保留 Uvicorn/YAML 已配置的输出位置和级别。机器可读的 CLI 输出可将普通日志
    定向到 stderr，避免污染 stdout 上的 JSON。
    """
    # 调用 basicConfig 完成当前阶段的外部交互或状态处理。
    logging.basicConfig(level=logging.INFO, stream=sys.stdout if stream is None else stream)
    # 调用 LogFormatter 获取 formatter，供后续业务分支继续处理。
    formatter = LogFormatter()
    # 准备 handlers，作为当前流程的中间状态或输出数据。
    handlers = {handler for name in _LOGGER_NAMES for handler in logging.getLogger(name).handlers}
    # 遍历 handlers，逐项执行当前集合的处理逻辑。
    for handler in handlers:
        # 调用 setFormatter 完成当前阶段的外部交互或状态处理。
        handler.setFormatter(formatter)
    # Initialization remains idempotent and does not change filenames, handler levels or propagation.
    access = logging.getLogger("uvicorn.access")
    # 依据 any、isinstance、item、AccessCompletionFilter、access.filters 区分处理路径，保证 configure_logging 只执行适用分支
    if not any(isinstance(item, AccessCompletionFilter) for item in access.filters):
        # 调用 access.addFilter 完成 configure_logging 此阶段的边界操作
        access.addFilter(AccessCompletionFilter())
