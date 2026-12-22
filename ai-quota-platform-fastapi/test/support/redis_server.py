"""Owned Redis lifecycle shared by dependency recovery tests and Ubuntu CI."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Iterator 依赖，使 redis_server 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 redis_server 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 dataclass 依赖，使 redis_server 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 os 依赖，使 redis_server 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 redis_server 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 redis_server 使用标准接口完成其职责
import re

# 装配 secrets 依赖，使 redis_server 使用标准接口完成其职责
import secrets

# 装配 shutil 依赖，使 redis_server 使用标准接口完成其职责
import shutil

# 装配 socket 依赖，使 redis_server 使用标准接口完成其职责
import socket

# 装配 subprocess 依赖，使 redis_server 使用标准接口完成其职责
import subprocess

# 装配 tempfile 依赖，使 redis_server 使用标准接口完成其职责
import tempfile

# 装配 time 依赖，使 redis_server 使用标准接口完成其职责
import time

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
import redis


@dataclass
class OwnedRedis:
    """Control only the child Redis process and its private authenticated endpoint."""

    # 密码随机生成且仅用于隔离测试；不会复用实际部署连接。
    root: Path
    # 固定 port 的字段类型边界，供构造与后续校验保持一致
    port: int
    # 固定 password 的字段类型边界，供构造与后续校验保持一致
    password: str
    # 为 redis_server 准备 process 场景数据
    process: subprocess.Popen[bytes] | None = None

    def start(self) -> None:
        """Start without persistence and prove its configured directory before use."""
        # 仅使用本机已有 Redis；缺少验收依赖时显式失败。
        binary = shutil.which("redis-server")
        # 用 binary 守住此处前置约束，不满足合法路径时立即拒绝继续
        if binary is None:
            # 终止 start 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("isolated Redis acceptance requires redis-server")
        # 为 start 准备 self.process 场景数据
        self.process = subprocess.Popen(
            [
                binary,
                "--bind",
                "127.0.0.1",
                "--port",
                str(self.port),
                "--dir",
                str(self.root),
                "--requirepass",
                self.password,
                "--save",
                "",
                "--appendonly",
                "no",
                "--maxmemory",
                "32mb",
                "--logfile",
                str(self.root / "redis.log"),
            ],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # 临时口令和数据目录双重核对，拒绝端口争抢后连接到其他服务。
        deadline = time.monotonic() + 10
        # 把资源使用限定在 redis.Redis(host='127.0.0.1', port=self.port, pas… 内，退出时交还上下文管理器收尾
        with redis.Redis(
            host="127.0.0.1",
            port=self.port,
            password=self.password,
            socket_connect_timeout=0.2,
            socket_timeout=0.2,
            decode_responses=True,
        ) as client:
            # 逐轮处理 deadline、time.monotonic，使 start 按声明的范围推进
            while time.monotonic() < deadline:
                # 用 self.process.poll 守住此处前置约束，不满足合法路径时立即拒绝继续
                if self.process.poll() is not None:
                    # 终止 start 此条失败路径，将异常交给调用方决定后续处理
                    raise RuntimeError("owned Redis startup failed")
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 为 start 准备 raw_directory 场景数据
                    raw_directory = client.config_get("dir")["dir"]
                    # 本机 Redis 使用 Cygwin 路径；精确转换 drive 后仍核对完整绝对目录。
                    cygwin = re.fullmatch(r"/cygdrive/([a-zA-Z])/(.*)", raw_directory)
                    # 保留 actual 的实际执行结果，供 start 核对行为
                    actual = (
                        Path(cygwin[1] + ":/" + cygwin[2]) if os.name == "nt" and cygwin else Path(raw_directory)
                    ).resolve()
                    # 用 actual、self.root.resolve 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if actual != self.root.resolve():
                        # 终止 start 此条失败路径，将异常交给调用方决定后续处理
                        raise RuntimeError(
                            f"Redis directory is not test-owned: {actual!s}; expected {self.root.resolve()!s}"
                        )
                    # 在 start 此路径结束处理，避免落入后续不适用的操作
                    return
                # 捕获此处列出的异常，按该分支的规则处理失败
                except redis.ConnectionError:
                    # 调用 time.sleep 完成 start 此阶段的边界操作
                    time.sleep(0.05)
        # 终止 start 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("owned Redis startup timed out")

    def stop(self) -> None:
        """Terminate only the known owned child; never send shutdown to an unknown port."""
        # 句柄来自本测试的 Popen，不向按端口猜测的服务发送停止命令。
        if self.process is not None:
            # 完成 self.process.terminate 的资源收尾，避免 stop 结束后继续占用该资源
            self.process.terminate()
            # 调用 self.process.wait 完成 stop 此阶段的边界操作
            self.process.wait(timeout=10)
            # 为 stop 准备 self.process 场景数据
            self.process = None


@contextmanager
def owned_redis() -> Iterator[OwnedRedis]:
    """Allocate a private directory and ephemeral port, then clean the owned child."""
    # 临时目录与随机端口绑定本轮验收，退出前先确认子进程已关闭。
    with tempfile.TemporaryDirectory(prefix="bustoken-r04-redis-") as temporary:
        # 为 owned_redis 准备 root 场景数据
        root = Path(temporary).resolve()
        # 把资源使用限定在 socket.socket() 内，退出时交还上下文管理器收尾
        with socket.socket() as listener:
            # 调用 listener.bind 完成 owned_redis 此阶段的边界操作
            listener.bind(("127.0.0.1", 0))
            # 为 owned_redis 准备 port 场景数据
            port = listener.getsockname()[1]
        # 为 owned_redis 准备 server 场景数据
        server = OwnedRedis(root, port, secrets.token_hex(24))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 调用 server.start 完成 owned_redis 此阶段的边界操作
            server.start()
            # 向调用方逐项交付 server
            yield server
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 server.stop 的资源收尾，避免 owned_redis 结束后继续占用该资源
            server.stop()
            # 用 root、root.is_symlink、root.is_junction、Path(…).resolve、Path 守住此处前置约束，不满足合法路径时立即拒绝继续
            if root != Path(temporary).resolve() or root.is_symlink() or root.is_junction():
                # 终止 owned_redis 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("refusing unsafe temporary Redis cleanup")
