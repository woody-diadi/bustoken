"""提供领域模块 scheduled logging 的对象、操作和边界辅助。"""

# 模块说明：实现 scheduled_logging 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 logging 依赖，使 scheduled_logging 使用标准接口完成其职责
import logging

# 装配 RotatingFileHandler 依赖，使 scheduled_logging 使用标准接口完成其职责
from logging.handlers import RotatingFileHandler

# 装配 os 依赖，使 scheduled_logging 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 scheduled_logging 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 scheduled_logging 使用标准接口完成其职责
import re

# 装配 socket 依赖，使 scheduled_logging 使用标准接口完成其职责
import socket

# 装配 sys 依赖，使 scheduled_logging 使用标准接口完成其职责
import sys

# 复用共享边界 app.core.logging_config，避免在本模块复制其规则
from app.core.logging_config import LogFormatter


# 准备 SCHEDULED_TASK_LOGGER，作为当前流程的中间状态或输出数据。
SCHEDULED_TASK_LOGGER = "app.scheduled_tasks"


# 业务意图：Give each host/process its own rotation target, including after a fork.
def process_log_filename(filename: str) -> str:
    """Give each host/process its own rotation target, including after a fork."""
    # 调用 Path 获取 path，供后续业务分支继续处理。
    path = Path(filename)
    # 调用 sub 获取 host，供后续业务分支继续处理。
    host = re.sub(r"[^a-zA-Z0-9_-]", "_", socket.gethostname())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return str(path.with_name(f"{path.stem}.{host}.{os.getpid()}{path.suffix}"))


# 业务意图：Own one handler: stdout or a per-process rotating file, replacing prior YAML handlers.
def configure_scheduled_task_logging(
    *, debug: bool, log_directory: str, log_filename: str, max_bytes: int, backup_count: int, output: str = "auto"
) -> logging.Logger:
    """Own one handler: stdout or a per-process rotating file, replacing prior YAML handlers."""
    # 根据 output not in {'auto', 'stdout', 'file'} 选择对应业务分支。
    if output not in {"auto", "stdout", "file"}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("scheduled log output must be auto, stdout or file")
    # 准备 mode，作为当前流程的中间状态或输出数据。
    mode = ("stdout" if debug else "file") if output == "auto" else output
    # 调用 getLogger 获取 logger，供后续业务分支继续处理。
    logger = logging.getLogger(SCHEDULED_TASK_LOGGER)
    # 准备 logger.propagate，作为当前流程的中间状态或输出数据。
    logger.propagate = False
    # 调用 setLevel 完成当前阶段的外部交互或状态处理。
    logger.setLevel(logging.INFO)
    # 调用 resolve 获取 target，供后续业务分支继续处理。
    target = (Path(log_directory).expanduser() / process_log_filename(log_filename)).resolve()
    # 准备 signature，作为当前流程的中间状态或输出数据。
    signature = (mode, id(sys.stdout) if mode == "stdout" else str(target), max_bytes, backup_count)
    # 调用 next 获取 selected，供后续业务分支继续处理。
    selected = next(
        (handler for handler in logger.handlers if getattr(handler, "_scheduled_signature", None) == signature), None
    )
    # 遍历 list(logger.handlers)，逐项执行当前集合的处理逻辑。
    for handler in list(logger.handlers):
        # 根据 handler is not selected 选择对应业务分支。
        if handler is not selected:
            # 调用 removeHandler 完成当前阶段的外部交互或状态处理。
            logger.removeHandler(handler)
            # 调用 close 完成当前阶段的外部交互或状态处理。
            handler.close()
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 根据 mode == 'stdout' 选择对应业务分支。
        if mode == "stdout":
            # 调用 StreamHandler 获取 selected，供后续业务分支继续处理。
            selected = logging.StreamHandler(sys.stdout)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 mkdir 完成当前阶段的外部交互或状态处理。
            target.parent.mkdir(parents=True, exist_ok=True)
            # 调用 RotatingFileHandler 获取 selected，供后续业务分支继续处理。
            selected = RotatingFileHandler(
                target,
                maxBytes=max(1, int(max_bytes)),
                backupCount=max(1, int(backup_count)),
                encoding="utf-8",
                delay=True,
            )
        # 标准库 Handler 的实例元数据保存本模块签名，不假定第三方类声明了该属性。
        vars(selected)["_scheduled_signature"] = signature
        # 调用 setLevel 完成当前阶段的外部交互或状态处理。
        selected.setLevel(logging.INFO)
        # 调用 setFormatter 完成当前阶段的外部交互或状态处理。
        selected.setFormatter(LogFormatter())
        # 调用 addHandler 完成当前阶段的外部交互或状态处理。
        logger.addHandler(selected)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return logger
