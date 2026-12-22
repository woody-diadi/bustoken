"""Render reviewed Linux systemd units with an explicit whole-host memory budget."""

# Rendering is offline: this tool never installs, starts, stops or changes services.
from __future__ import annotations

# 装配 argparse 依赖，使 linux_services 使用标准接口完成其职责
import argparse

# 装配 asdict, dataclass 依赖，使 linux_services 使用标准接口完成其职责
from dataclasses import asdict, dataclass

# 装配 json 依赖，使 linux_services 使用标准接口完成其职责
import json

# 装配 Path, PurePosixPath 依赖，使 linux_services 使用标准接口完成其职责
from pathlib import Path, PurePosixPath

# 装配 re 依赖，使 linux_services 使用标准接口完成其职责
import re


@dataclass(frozen=True)
class ServiceBudget:
    """Require a pressure threshold below each service's hard cgroup limit."""

    # MiB values cover the entire service cgroup, including all API workers.
    high_mib: int
    # 固定 max_mib 的字段类型边界，供构造与后续校验保持一致
    max_mib: int

    def validate(self) -> None:
        """Reject absent, inverted or non-positive limits before writing anything."""
        # No default is advertised as sufficient for an unknown deployment workload.
        if not 0 < self.high_mib < self.max_mib:
            # 终止 validate 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("memory high must be positive and strictly below memory max")


def linux_path(value: str) -> str:
    """Accept unambiguous absolute paths usable in systemd directives without expansion."""
    # Disallow whitespace, specifiers, shell characters and traversal instead of interpolating unsafe unit text.
    path = PurePosixPath(value)
    # 用 path.parts、value.startswith、re.fullmatch 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not value.startswith("/") or ".." in path.parts or not re.fullmatch(r"/[A-Za-z0-9_./-]+", value):
        # 终止 linux_path 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("use an absolute Linux path without spaces, '..' or special characters")
    # 将 str、path 交还调用方，作为 linux_path 的处理结果
    return str(path)


def render_unit(
    *,
    role: str,
    app_dir: str,
    python: str,
    env_file: str,
    user: str,
    budget: ServiceBudget,
    # Each HTTP role has an explicit worker budget.
    workers: int = 1,
    port: int = 8000,
) -> str:
    """Render one of the five current roles with its own memory and restart boundaries."""
    # All roles share supervision policy; their entry points remain independent.
    budget.validate()
    # 按此处筛选与映射规则准备 (app_dir, python, env_file)，限定后续处理的数据范围
    app_dir, python, env_file = (linux_path(value) for value in (app_dir, python, env_file))
    # 用 role、re.fullmatch、user 守住此处前置约束，不满足合法路径时立即拒绝继续
    if role not in {"management", "gateway", "audit", "audit-consumer", "poller"} or not re.fullmatch(
        r"[a-z_][a-z0-9_-]*", user
    ):
        # 终止 render_unit 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid service role or unprivileged user name")
    # 用 user、workers、port 守住此处前置约束，不满足合法路径时立即拒绝继续
    if user == "root" or not 1 <= workers <= 32 or not 1024 <= port <= 65535:
        # 终止 render_unit 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("use a non-root user, 1..32 workers and an unprivileged TCP port")
    # Bind to loopback; the existing trusted TLS reverse proxy is the only public entry point.
    entry = {
        "management": "app.management:app",
        "gateway": "app.gateway:app",
        "audit": "app.audit:app",
        "poller": "app.poller",
        "audit-consumer": "app.audit_consumer",
    }[role]
    # 保存 command 的阶段状态，供 render_unit 后续判断与输出复用
    command = (
        f"{python} -m uvicorn {entry} --host 127.0.0.1 --port {port} --workers {workers} "
        "--timeout-keep-alive 5 --timeout-graceful-shutdown 60 --backlog 128 --ws none "
        "--proxy-headers --forwarded-allow-ips 127.0.0.1"
        if role in {"management", "gateway", "audit"}
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else f"{python} -m {entry}"
    )
    # 将 role、user、app_dir、env_file、command 交还调用方，作为 render_unit 的处理结果
    return f"""# Generated from an explicit budget; validate on the target host before installation.
[Unit]
Description=Bustoken {role}
Wants=network-online.target
After=network-online.target
# Stop restart storms; alert on failed/start-limit-hit and fix the cause before reset-failed.
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
# exec detects missing executables/users; readiness remains an HTTP/Poller health responsibility.
Type=exec
User={user}
Group={user}
WorkingDirectory={app_dir}
EnvironmentFile={env_file}
Environment=PYTHONUNBUFFERED=1
Environment=PYTHONDONTWRITEBYTECODE=1
# Each entry point selects its own DB pool role; shared secrets must not override it.
UnsetEnvironment=BUSTOKEN_PROCESS_ROLE
ExecStart={command}
# Crash/OOM restart stays outside Python; stopping the unit intentionally does not restart it.
Restart=on-failure
RestartSec=5
OOMPolicy=kill
KillMode=control-group
# Allow the configured 60-second application shutdown to finish before forced cleanup.
TimeoutStopSec=75
# These limits cover ALL workers and children in this service, not each worker separately.
MemoryAccounting=true
MemoryHigh={budget.high_mib}M
MemoryMax={budget.max_mib}M
MemorySwapMax=0
# Bound native tasks and open sockets; these are starting operational limits to measure.
TasksMax=512
LimitNOFILE=8192
# Private temporary files and restricted creation permissions protect spooled inputs.
NoNewPrivileges=true
PrivateTmp=true
UMask=0077
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
"""


def main() -> int:
    """Validate total memory allocation and emit reviewable unit files plus a budget manifest."""
    # Explicit arguments prevent copying a guessed memory limit into a production machine.
    parser = argparse.ArgumentParser(description=__doc__)
    # 逐轮处理 此处限定的输入，使 main 按声明的范围推进
    for name in ("app-dir", "python", "env-file", "user", "output"):
        # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
        parser.add_argument("--" + name, required=True)
    # 逐轮处理 此处限定的输入，使 main 按声明的范围推进
    for name in ("poller-high-mib", "poller-max-mib", "host-mib", "reserved-mib"):
        # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
        parser.add_argument("--" + name, required=name in {"host-mib", "reserved-mib"}, type=int)
    # 逐轮处理 此处限定的输入，使 main 按声明的范围推进
    for role in ("management", "gateway", "audit", "audit-consumer"):
        # 逐轮处理 此处限定的输入，使 main 按声明的范围推进
        for limit in ("high", "max"):
            # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
            parser.add_argument(f"--{role}-{limit}-mib", type=int)
        # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
        parser.add_argument(f"--{role}-workers", type=int, default=1)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--management-port", type=int, default=8000)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--gateway-port", type=int, default=8001)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--audit-port", type=int, default=8002)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 为 main 固定 roles 的成员与顺序，后续处理以此集合为边界
    roles = ("management", "gateway", "audit", "audit-consumer", "poller")
    # 为 main 固定 budgets 的成员与顺序，后续处理以此集合为边界
    budgets = {}
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 roles，使 main 按声明的范围推进
        for role in roles:
            # 按此处筛选与映射规则准备 (high, maximum)，限定后续处理的数据范围
            high, maximum = (getattr(args, role.replace("-", "_") + "_" + key + "_mib") for key in ("high", "max"))
            # 用 high、maximum 守住此处前置约束，不满足合法路径时立即拒绝继续
            if high is None or maximum is None:
                # 终止 main 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError(f"Explicit --{role}-high-mib and --{role}-max-mib are required")
            # 经 ServiceBudget 取得 budgets[role]，供 main 后续步骤使用
            budgets[role] = ServiceBudget(high, maximum)
        # Reserved memory must include OS, MySQL, Redis, proxy and any other colocated services.
        if (
            args.reserved_mib <= 0
            or sum(budget.max_mib for budget in budgets.values()) + args.reserved_mib > args.host_mib
        ):
            # 终止 main 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("Services + reserved memory exceeds the declared host budget")
        # 按此处筛选与映射规则准备 content，限定后续处理的数据范围
        content = {
            role: render_unit(
                role=role,
                app_dir=args.app_dir,
                python=args.python,
                env_file=args.env_file,
                user=args.user,
                budget=budget,
                workers=getattr(args, role.replace("-", "_") + "_workers", 1),
                port=getattr(args, role + "_port", 8000),
            )
            for role, budget in budgets.items()
        }
        # 经 Path 取得 output，供 main 后续步骤使用
        output = Path(args.output)
        # Refuse overwrite so a reviewed deployment configuration cannot be silently replaced.
        output.mkdir(parents=True, exist_ok=False)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, FileExistsError) as exc:
        # 记录 main 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error(str(exc))
    # 逐轮处理 content.items，使 main 按声明的范围推进
    for role, unit in content.items():
        # 通过 BinOp.write_text 交付 main 的输出，使调用方或后续步骤取得结果
        (output / f"bustoken-{role}.service").write_text(unit, encoding="utf-8", newline="\n")
    # 为 main 固定 manifest 的成员与顺序，后续处理以此集合为边界
    manifest = {
        "status": "unvalidated_on_target_host",
        **{role: asdict(budget) for role, budget in budgets.items()},
        "layout": "split",
        "http_workers": {role: getattr(args, role + "_workers") for role in ("management", "gateway", "audit")},
        "host_mib": args.host_mib,
        "reserved_mib": args.reserved_mib,
        "service_limits_are_aggregate": True,
    }
    # 通过 BinOp.write_text 交付 main 的输出，使调用方或后续步骤取得结果
    (output / "budget.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print(f"Rendered {len(content)} units in {output}; no services were installed or started.")
    # 将 此分支约定的值 交还调用方，作为 main 的处理结果
    return 0


# 用 __name__ 守住此处前置约束，不满足合法路径时立即拒绝继续
if __name__ == "__main__":
    # Module import remains safe for contract tests and offline tooling.
    raise SystemExit(main())
