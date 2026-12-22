"""Process identity chosen before importing database-backed application modules."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 os 依赖，使 service_role 使用标准接口完成其职责
import os

# 装配 socket 依赖，使 service_role 使用标准接口完成其职责
import socket

# 装配 sys 依赖，使 service_role 使用标准接口完成其职责
import sys


# 经 frozenset 取得 HTTP_ROLES，供 service_role 后续步骤使用
HTTP_ROLES = frozenset({"management", "gateway", "audit"})
# 保存 PROCESS_ROLES 的阶段状态，供 service_role 后续判断与输出复用
PROCESS_ROLES = HTTP_ROLES | {"poller", "audit-consumer"}


# 定义函数 process_role，封装此处处理步骤
def process_role() -> str:
    # 读取 role 的环境覆盖值，使部署或测试参数由调用环境明确选择
    role = os.environ.get("BUSTOKEN_PROCESS_ROLE", "management")
    # 用 role、PROCESS_ROLES 守住此处前置约束，不满足合法路径时立即拒绝继续
    if role not in PROCESS_ROLES:
        # 终止 process_role 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError(f"Invalid BUSTOKEN_PROCESS_ROLE: {role!r}")
    # 将 role 交还调用方，作为 process_role 的处理结果
    return role


# 定义函数 select_process_role，接收 role
def select_process_role(role: str) -> str:
    # 用 role、PROCESS_ROLES 守住此处前置约束，不满足合法路径时立即拒绝继续
    if role not in PROCESS_ROLES:
        # 终止 select_process_role 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError(f"Invalid process role: {role!r}")
    # 经 sys.modules.get 取得 database，供 select_process_role 后续步骤使用
    database = sys.modules.get("app.core.database")
    # 用 database、role、getattr 守住此处前置约束，不满足合法路径时立即拒绝继续
    if database is not None and getattr(database, "_PROCESS_ROLE", None) != role:
        # 终止 select_process_role 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("service roles require independent processes; database role already selected")
    # 读取 configured 的环境覆盖值，使部署或测试参数由调用环境明确选择
    configured = os.environ.get("BUSTOKEN_PROCESS_ROLE")
    # 用 configured、role 守住此处前置约束，不满足合法路径时立即拒绝继续
    if configured is not None and configured != role:
        # 终止 select_process_role 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError(f"entrypoint role {role!r} conflicts with BUSTOKEN_PROCESS_ROLE {configured!r}")
    # 保存 os.environ['BUSTOKEN_PROCESS_ROLE'] 的阶段状态，供 select_process_role 后续判断与输出复用
    os.environ["BUSTOKEN_PROCESS_ROLE"] = role
    # 将 role 交还调用方，作为 select_process_role 的处理结果
    return role


# 定义函数 service_identity，封装此处处理步骤
def service_identity() -> dict[str, str]:
    # 经 process_role 取得 role，供 service_identity 后续步骤使用
    role = process_role()
    # 将 role、os.environ.get、socket.gethostname、os.getpid 交还调用方，作为 service_identity 的处理结果
    return {
        "service_name": "audit" if role == "audit-consumer" else role,
        "process_role": role,
        "instance_id": os.environ.get("BUSTOKEN_INSTANCE_ID") or f"{socket.gethostname()}:{os.getpid()}",
    }
