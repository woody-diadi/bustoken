"""Owned MySQL instances for destructive recovery acceptance, never deployment databases."""

# Each process has a unique data directory and loopback port; cleanup touches only its owned child.
from __future__ import annotations

# 装配 Iterator 依赖，使 recovery_mysql 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 contextmanager, suppress 依赖，使 recovery_mysql 使用标准接口完成其职责
from contextlib import contextmanager, suppress

# 装配 Path 依赖，使 recovery_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 socket 依赖，使 recovery_mysql 使用标准接口完成其职责
import socket

# 装配 subprocess 依赖，使 recovery_mysql 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 recovery_mysql 使用标准接口完成其职责
import sys

# 装配 tempfile 依赖，使 recovery_mysql 使用标准接口完成其职责
import tempfile

# 装配 time 依赖，使 recovery_mysql 使用标准接口完成其职责
import time

# 装配 pymysql 依赖，使 recovery_mysql 使用标准接口完成其职责
import pymysql

# 复用真实实现 tools.database_backup，避免在本模块复制其规则
from tools.database_backup import _find_mysql_tool

# 复用真实实现 tools.recovery_plan，避免在本模块复制其规则
from tools.recovery_plan import Endpoint


def local_socket_options(data: Path, *, platform: str | None = None) -> list[str]:
    """Keep POSIX sockets and PID files inside the owned temporary directory."""
    # Windows 不使用 Unix socket；Linux 不依赖系统服务的共享 /run/mysqld 目录。
    if (sys.platform if platform is None else platform) == "win32":
        # 将 此分支约定的值 交还调用方，作为 local_socket_options 的处理结果
        return []
    # 将 data 交还调用方，作为 local_socket_options 的处理结果
    return [f"--socket={data / 'mysql.sock'}", f"--pid-file={data / 'mysql.pid'}"]


@contextmanager
def owned_mysql(password_env: str) -> Iterator[Endpoint]:
    """Start an isolated server and prove data-directory ownership before yielding an endpoint."""
    # Bypass service configuration, replication, event scheduling and external network exposure.
    binary = _find_mysql_tool("mysqld")
    # 为 owned_mysql 准备 flags 场景数据
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    # 把资源使用限定在 tempfile.TemporaryDirectory(prefix='bustoken-r03-… 内，退出时交还上下文管理器收尾
    with tempfile.TemporaryDirectory(prefix="bustoken-r03-mysql-") as temporary:
        # 为 owned_mysql 准备 root 场景数据
        root = Path(temporary).resolve()
        # 为 owned_mysql 准备 data 场景数据
        data = root / "data"
        # 调用 data.mkdir 完成 owned_mysql 此阶段的边界操作
        data.mkdir()
        # 为 owned_mysql 准备 initialized 场景数据
        initialized = subprocess.run(
            [binary, "--no-defaults", "--initialize-insecure", f"--datadir={data}"],
            capture_output=True,
            timeout=90,
            creationflags=flags,
        )
        # 用 initialized.returncode 守住此处前置约束，不满足合法路径时立即拒绝继续
        if initialized.returncode:
            # 终止 owned_mysql 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("owned MySQL initialization failed")
        # 把资源使用限定在 socket.socket() 内，退出时交还上下文管理器收尾
        with socket.socket() as listener:
            # 调用 listener.bind 完成 owned_mysql 此阶段的边界操作
            listener.bind(("127.0.0.1", 0))
            # 为 owned_mysql 准备 port 场景数据
            port = listener.getsockname()[1]
        # 为 owned_mysql 准备 log 场景数据
        log = root / "mysql.log"
        # 为 owned_mysql 准备 process 场景数据
        process = subprocess.Popen(
            [
                binary,
                "--no-defaults",
                f"--datadir={data}",
                "--bind-address=127.0.0.1",
                f"--port={port}",
                "--mysqlx=OFF",
                "--skip-log-bin",
                "--event-scheduler=OFF",
                "--innodb-buffer-pool-size=64M",
                f"--log-error={log}",
                *local_socket_options(data),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
        # 为 owned_mysql 准备 connection 场景数据
        connection = None
        # 为 owned_mysql 准备 owned 场景数据
        owned = False
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # Port reuse races cannot authorize SQL: require the exact owned datadir first.
            deadline = time.monotonic() + 60
            # 逐轮处理 deadline、time.monotonic，使 owned_mysql 按声明的范围推进
            while time.monotonic() < deadline:
                # 用 process.poll 守住此处前置约束，不满足合法路径时立即拒绝继续
                if process.poll() is not None:
                    # 终止 owned_mysql 此条失败路径，将异常交给调用方决定后续处理
                    raise RuntimeError("owned MySQL exited during startup")
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 为 owned_mysql 准备 connection 场景数据
                    connection = pymysql.connect(host="127.0.0.1", port=port, user="root", connect_timeout=1)
                    # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
                    with connection.cursor() as cursor:
                        # 调用 cursor.execute 完成 owned_mysql 此阶段的边界操作
                        cursor.execute("SELECT @@datadir")
                        # 保留 actual 的实际执行结果，供 owned_mysql 核对行为
                        actual = Path(cursor.fetchone()[0]).resolve()
                    # 用 actual、data 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if actual != data:
                        # 终止 owned_mysql 此条失败路径，将异常交给调用方决定后续处理
                        raise RuntimeError("MySQL endpoint is not the owned instance")
                    # 为 owned_mysql 准备 owned 场景数据
                    owned = True
                    # 结束当前循环，继续执行循环后的步骤
                    break
                # 捕获此处列出的异常，按该分支的规则处理失败
                except pymysql.OperationalError:
                    # 调用 time.sleep 完成 owned_mysql 此阶段的边界操作
                    time.sleep(0.2)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 终止 owned_mysql 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("owned MySQL startup timed out")
            # 向调用方逐项交付 Endpoint(host='127.0.0.1', port=port, user='root', database='r03_placeholder', pa…
            yield Endpoint(
                host="127.0.0.1", port=port, user="root", database="r03_placeholder", password_env=password_env
            )
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Graceful shutdown uses only the connection already proven to point at this datadir.
            if connection is not None and owned:
                # 把资源使用限定在 suppress(pymysql.Error), connection.cursor() 内，退出时交还上下文管理器收尾
                with suppress(pymysql.Error), connection.cursor() as cursor:
                    # 调用 cursor.execute 完成 owned_mysql 此阶段的边界操作
                    cursor.execute("SHUTDOWN")
                # 完成 connection.close 的资源收尾，避免 owned_mysql 结束后继续占用该资源
                connection.close()
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 调用 process.wait 完成 owned_mysql 此阶段的边界操作
                process.wait(timeout=15)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except subprocess.TimeoutExpired:
                # 完成 process.terminate 的资源收尾，避免 owned_mysql 结束后继续占用该资源
                process.terminate()
                # 调用 process.wait 完成 owned_mysql 此阶段的边界操作
                process.wait(timeout=10)
            # 用 data.resolve(…).is_relative_to、root、data.resolve 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not data.resolve().is_relative_to(root):
                # 终止 owned_mysql 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("refusing unsafe MySQL temporary-directory cleanup")
