"""Bounded file reads, streaming digests and atomic report publication."""

# Keep all bulk file consumers on the same size checks and failure cleanup.
from __future__ import annotations

# 装配 Iterator 依赖，使 file_io 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 file_io 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 hashlib 依赖，使 file_io 使用标准接口完成其职责
import hashlib

# 装配 os 依赖，使 file_io 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 file_io 使用标准接口完成其职责
from pathlib import Path

# 装配 Protocol, TextIO 依赖，使 file_io 使用标准接口完成其职责
from typing import Protocol, TextIO

# 装配 uuid4 依赖，使 file_io 使用标准接口完成其职责
from uuid import uuid4

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError


# One fixed block bounds digest memory independently of file size.
FILE_CHUNK_BYTES = 64 * 1024


def file_sha256(path: Path) -> str:
    """Compute a digest with a fixed block buffer."""
    # 经 hashlib.sha256 取得 digest，供 file_sha256 后续步骤使用
    digest = hashlib.sha256()
    # 把资源使用限定在 path.open('rb') 内，退出时交还上下文管理器收尾
    with path.open("rb") as handle:
        # 逐轮处理 iter、handle.read、FILE_CHUNK_BYTES，使 file_sha256 按声明的范围推进
        for chunk in iter(lambda: handle.read(FILE_CHUNK_BYTES), b""):
            # 通过 digest.update 维护 file_sha256 的阶段集合，使后续成员处理基于最新状态
            digest.update(chunk)
    # 将 digest.hexdigest 交还调用方，作为 file_sha256 的处理结果
    return digest.hexdigest()


class BinaryReader(Protocol):
    """Minimal read protocol shared by files and gzip streams."""

    def read(self, size: int = -1, /) -> bytes:
        """Read binary data without requiring seek or file descriptors."""
        # 求值 ...
        ...


def read_bounded(handle: BinaryReader, *, max_bytes: int) -> bytes:
    """Read at most limit+1 bytes even if a file grows or compressed input expands."""
    # The extra byte detects oversize without trusting stat metadata.
    content = handle.read(max_bytes + 1)
    # 用 max_bytes、len、content 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(content) > max_bytes:
        # 终止 read_bounded 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("BULK_FILE_TOO_LARGE", status_code=413)
    # 将 content 交还调用方，作为 read_bounded 的处理结果
    return content


def read_file_bounded(path: Path, *, max_bytes: int) -> bytes:
    """Reject large files before reading, then verify the limit on the open handle."""
    # 把资源使用限定在 path.open('rb') 内，退出时交还上下文管理器收尾
    with path.open("rb") as handle:
        # 用 os.fstat(…).st_size、max_bytes、os.fstat、handle.fileno 守住此处前置约束，不满足合法路径时立即拒绝继续
        if os.fstat(handle.fileno()).st_size > max_bytes:
            # 终止 read_file_bounded 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("BULK_FILE_TOO_LARGE", status_code=413)
        # 将 read_bounded、handle、max_bytes 交还调用方，作为 read_file_bounded 的处理结果
        return read_bounded(handle, max_bytes=max_bytes)


class LimitedTextWriter:
    """Bound generated UTF-8 files before writing each text fragment."""

    def __init__(self, handle: TextIO, max_bytes: int) -> None:
        """Track bytes independently of text-mode seek positions."""
        # 为 __init__ 固定 (self.handle, self.max_bytes, self.written) 的成员与顺序，后续处理以此集合为边界
        self.handle, self.max_bytes, self.written = handle, max_bytes, 0

    def write(self, value: str) -> int:
        """Fail before appending a fragment that would exceed the file limit."""
        # 推进 self.written 的累计状态，让后续判定包含本轮处理结果
        self.written += len(value.encode("utf-8"))
        # 用 self.written、self.max_bytes 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.written > self.max_bytes:
            # 终止 write 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("BULK_FILE_TOO_LARGE", status_code=413)
        # 将 self.handle.write、value 交还调用方，作为 write 的处理结果
        return self.handle.write(value)


@contextmanager
def atomic_output(path: Path) -> Iterator[Path]:
    """Publish a completed file atomically; remove only this operation's temporary."""
    # 调用 path.parent.mkdir 完成 atomic_output 此阶段的边界操作
    path.parent.mkdir(parents=True, exist_ok=True)
    # 经 path.with_name 取得 temporary，供 atomic_output 后续步骤使用
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    # Exclusive creation avoids colliding with another process's report.
    with temporary.open("xb"):
        # 此分支无需额外操作，保留合法的空语句体
        pass
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 temporary
        yield temporary
        # 用 temporary.stat(…).st_size、settings.EXPORT_MAX_FILE_BYTES、tempora… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if temporary.stat().st_size > settings.EXPORT_MAX_FILE_BYTES:
            # 终止 atomic_output 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("BULK_FILE_TOO_LARGE", status_code=413)
        # 调用 os.replace 完成 atomic_output 此阶段的边界操作
        os.replace(temporary, path)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 temporary.unlink 完成 atomic_output 此阶段的边界操作
        temporary.unlink(missing_ok=True)


@contextmanager
def atomic_text_output(path: Path, *, bom: bool = False) -> Iterator[LimitedTextWriter]:
    """Write bounded CSV/JSON text and expose only the completed result."""
    # 把资源使用限定在 atomic_output(path), temporary.open('w', encoding='utf-8-sig' if bom e… 内，退出时交还上下文管理器收尾
    with (
        atomic_output(path) as temporary,
        temporary.open("w", encoding="utf-8-sig" if bom else "utf-8", newline="") as handle,
    ):
        # Reserve BOM bytes because the wrapper counts only application text.
        yield LimitedTextWriter(handle, settings.EXPORT_MAX_FILE_BYTES - (3 if bom else 0))
        # 调用 handle.flush 执行其约定操作
        handle.flush()
        # 调用 os.fsync 完成 atomic_text_output 此阶段的边界操作
        os.fsync(handle.fileno())
