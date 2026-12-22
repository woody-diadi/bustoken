"""Authenticated stream verification and import for recovery bundles."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 database_restore 使用标准接口完成其职责
import base64

# 装配 Iterator, Mapping 依赖，使 database_restore 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 contextmanager, suppress 依赖，使 database_restore 使用标准接口完成其职责
from contextlib import contextmanager, suppress

# 装配 dataclass 依赖，使 database_restore 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 os 依赖，使 database_restore 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 database_restore 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 database_restore 使用标准接口完成其职责
import re

# 装配 subprocess 依赖，使 database_restore 使用标准接口完成其职责
import subprocess

# 装配 IO 依赖，使 database_restore 使用标准接口完成其职责
from typing import IO

from tools.database_backup import (
    BackupAuthenticationError,
    BackupKey,
    BackupSecurityError,
    DecryptedStreamResult,
    _client_env,
    _collect_stderr,
    _mysql_args,
    _terminate_process,
    decrypt_stream,
)


# 调用 compile 获取 SHA256_HEX，供后续业务分支继续处理。
SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")


# 业务意图：Validated public metadata and path for one encrypted dump.
@dataclass(frozen=True)
class RestorePackage:
    """Validated public metadata and path for one encrypted dump."""

    # 准备 ciphertext_path，作为当前流程的中间状态或输出数据。
    ciphertext_path: Path
    # 准备 key_id，作为当前流程的中间状态或输出数据。
    key_id: str
    # 准备 aad，作为当前流程的中间状态或输出数据。
    aad: bytes
    # 准备 nonce，作为当前流程的中间状态或输出数据。
    nonce: bytes
    # 准备 tag，作为当前流程的中间状态或输出数据。
    tag: bytes
    # 准备 plaintext_sha256，作为当前流程的中间状态或输出数据。
    plaintext_sha256: str
    # 准备 ciphertext_sha256，作为当前流程的中间状态或输出数据。
    ciphertext_sha256: str
    # 准备 plaintext_bytes，作为当前流程的中间状态或输出数据。
    plaintext_bytes: int
    # 准备 ciphertext_bytes，作为当前流程的中间状态或输出数据。
    ciphertext_bytes: int


# 业务意图：为维护工具提供 方法 _decode_base64 的输入处理、校验或结果生成。
def _decode_base64(value: object, *, label: str, expected_length: int) -> bytes:
    """为维护工具提供 方法 _decode_base64 的输入处理、校验或结果生成。"""
    # 根据 not isinstance(value, str) 选择对应业务分支。
    if not isinstance(value, str):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError(f"{label} must be a base64 string")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 b64decode 获取 decoded，供后续业务分支继续处理。
        decoded = base64.b64decode(value.encode("ascii"), validate=True)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (UnicodeEncodeError, ValueError) as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError(f"{label} is not valid base64") from exc
    # 根据 len(decoded) != expected_length 选择对应业务分支。
    if len(decoded) != expected_length:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError(f"{label} must decode to {expected_length} bytes")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return decoded


# 业务意图：为维护工具提供 方法 _require_sha256 的输入处理、校验或结果生成。
def _require_sha256(value: object, *, label: str) -> str:
    """为维护工具提供 方法 _require_sha256 的输入处理、校验或结果生成。"""
    # 根据 not isinstance(value, str) or not SHA256_HEX.fullmatch(value) 选择对应业务分支。
    if not isinstance(value, str) or not SHA256_HEX.fullmatch(value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError(f"{label} must be a lowercase SHA-256 digest")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：为维护工具提供 方法 _require_nonnegative_int 的输入处理、校验或结果生成。
def _require_nonnegative_int(value: object, *, label: str) -> int:
    """为维护工具提供 方法 _require_nonnegative_int 的输入处理、校验或结果生成。"""
    # 根据 not isinstance(value, int) or isinstance(value, bool) or value < 0 选择对应业务分支。
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError(f"{label} must be a non-negative integer")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：为维护工具提供 方法 _assert_integrity 的输入处理、校验或结果生成。
def _assert_integrity(
    package: RestorePackage,
    actual: DecryptedStreamResult,
) -> None:
    """为维护工具提供 方法 _assert_integrity 的输入处理、校验或结果生成。"""
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = (
        package.plaintext_sha256,
        package.ciphertext_sha256,
        package.plaintext_bytes,
        package.ciphertext_bytes,
    )
    # 准备 observed，作为当前流程的中间状态或输出数据。
    observed = (
        actual.plaintext_sha256,
        actual.ciphertext_sha256,
        actual.plaintext_bytes,
        actual.ciphertext_bytes,
    )
    # 根据 observed != expected 选择对应业务分支。
    if observed != expected:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupAuthenticationError("backup checksum or byte count mismatch")


# 业务意图：为维护工具提供 方法 _verify_encrypted_backup 的输入处理、校验或结果生成。
def _verify_encrypted_backup(
    source: IO[bytes],
    *,
    package: RestorePackage,
    backup_key: BackupKey,
) -> DecryptedStreamResult:
    """为维护工具提供 方法 _verify_encrypted_backup 的输入处理、校验或结果生成。"""
    # 根据 backup_key.key_id != package.key_id 选择对应业务分支。
    if backup_key.key_id != package.key_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupAuthenticationError("backup key_id does not match manifest")
    # 调用 seek 完成当前阶段的外部交互或状态处理。
    source.seek(0)
    # 调用 decrypt_stream 获取 actual，供后续业务分支继续处理。
    actual = decrypt_stream(
        source,
        key=backup_key,
        aad=package.aad,
        nonce=package.nonce,
        tag=package.tag,
    )
    # 调用 _assert_integrity 完成当前阶段的外部交互或状态处理。
    _assert_integrity(package, actual)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return actual


# 业务意图：Hold a cooperative read lock across verification and mysql replay.
@contextmanager
def _locked_ciphertext(path: Path) -> Iterator[IO[bytes]]:
    """Hold a cooperative read lock across verification and mysql replay."""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 open 获取 source，供后续业务分支继续处理。
        source = path.open("rb")
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OSError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BackupSecurityError("could not open encrypted backup for restore") from exc
    # 准备 locked，作为当前流程的中间状态或输出数据。
    locked = False
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 seek 完成当前阶段的外部交互或状态处理。
            source.seek(0)
            # 根据 os.name == 'nt' 选择对应业务分支。
            if os.name == "nt":

                # 装配 msvcrt 依赖，使 _locked_ciphertext 使用标准接口完成其职责
                import msvcrt

                # 调用 locking 完成当前阶段的外部交互或状态处理。
                msvcrt.locking(source.fileno(), msvcrt.LK_NBRLCK, 1)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:

                # 装配 import_module 依赖，使 _locked_ciphertext 使用标准接口完成其职责
                from importlib import import_module

                # 经 import_module 取得 fcntl，供 _locked_ciphertext 后续步骤使用
                fcntl = import_module("fcntl")

                # 调用 flock 完成当前阶段的外部交互或状态处理。
                fcntl.flock(source.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
            # 准备 locked，作为当前流程的中间状态或输出数据。
            locked = True
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except OSError as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BackupSecurityError("could not lock encrypted backup for restore") from exc
        # 执行当前表达式，保持其副作用和初始化时序。
        yield source
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 根据 locked 选择对应业务分支。
        if locked:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with suppress(OSError):
                # 调用 seek 完成当前阶段的外部交互或状态处理。
                source.seek(0)
                # 根据 os.name == 'nt' 选择对应业务分支。
                if os.name == "nt":

                    # 装配 msvcrt 依赖，使 _locked_ciphertext 使用标准接口完成其职责
                    import msvcrt

                    # 调用 locking 完成当前阶段的外部交互或状态处理。
                    msvcrt.locking(source.fileno(), msvcrt.LK_UNLCK, 1)
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:

                    # 装配 import_module 依赖，使 _locked_ciphertext 使用标准接口完成其职责
                    from importlib import import_module

                    # 经 import_module 取得 fcntl，供 _locked_ciphertext 后续步骤使用
                    fcntl = import_module("fcntl")

                    # 调用 flock 完成当前阶段的外部交互或状态处理。
                    fcntl.flock(source.fileno(), fcntl.LOCK_UN)
        # 调用 close 完成当前阶段的外部交互或状态处理。
        source.close()


# 业务意图：为维护工具提供 方法 _restore_to_mysql 的输入处理、校验或结果生成。
def _restore_to_mysql(
    source: IO[bytes],
    *,
    package: RestorePackage,
    backup_key: BackupKey,
    mysql: str,
    database: str,
) -> None:
    """为维护工具提供 方法 _restore_to_mysql 的输入处理、校验或结果生成。"""
    # 准备 args，作为当前流程的中间状态或输出数据。
    args = [*_mysql_args(mysql), "--binary-mode", "--database", database]
    # 调用 Popen 获取 process，供后续业务分支继续处理。
    process = subprocess.Popen(
        args,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        env=_client_env(),
        shell=False,
    )
    # 调用 _collect_stderr 获取 (stderr_thread, stderr_bytes)，供后续业务分支继续处理。
    stderr_thread, stderr_bytes = _collect_stderr(process)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 根据 process.stdin is None 选择对应业务分支。
        if process.stdin is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("mysql stdin pipe was not created")
        # 调用 seek 完成当前阶段的外部交互或状态处理。
        source.seek(0)
        # 调用 decrypt_stream 获取 actual，供后续业务分支继续处理。
        actual = decrypt_stream(
            source,
            key=backup_key,
            aad=package.aad,
            nonce=package.nonce,
            tag=package.tag,
            destination=process.stdin,
        )
        # 调用 _assert_integrity 完成当前阶段的外部交互或状态处理。
        _assert_integrity(package, actual)
        # 调用 close 完成当前阶段的外部交互或状态处理。
        process.stdin.close()
        # 调用 wait 获取 return_code，供后续业务分支继续处理。
        return_code = process.wait()
        # 调用 join 完成当前阶段的外部交互或状态处理。
        stderr_thread.join()
        # 根据 return_code != 0 选择对应业务分支。
        if return_code != 0:
            # 调用 strip 获取 error，供后续业务分支继续处理。
            error = stderr_bytes.decode("utf-8", errors="replace").strip()
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError(error or "mysql restore failed")
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BaseException:
        # 调用 _terminate_process 完成当前阶段的外部交互或状态处理。
        _terminate_process(process)
        # 调用 join 完成当前阶段的外部交互或状态处理。
        stderr_thread.join()
        # 显式终止当前流程并向上层传递可识别的错误。
        raise
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 根据 process.stdin is not None and (not process.stdin.closed) 选择对应业务分支。
        if process.stdin is not None and not process.stdin.closed:
            # 调用 close 完成当前阶段的外部交互或状态处理。
            process.stdin.close()
        # 根据 process.stderr is not None 选择对应业务分支。
        if process.stderr is not None:
            # 调用 close 完成当前阶段的外部交互或状态处理。
            process.stderr.close()
