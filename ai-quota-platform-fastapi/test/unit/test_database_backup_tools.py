"""Security contracts for current recovery artifact streams and key generation."""

# 模块说明：实现 test_database_backup_tools 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 test_database_backup_tools 使用标准接口完成其职责
import base64

# 装配 BytesIO 依赖，使 test_database_backup_tools 使用标准接口完成其职责
from io import BytesIO

# 装配 json 依赖，使 test_database_backup_tools 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_database_backup_tools 使用标准接口完成其职责
from pathlib import Path

# 装配 secrets 依赖，使 test_database_backup_tools 使用标准接口完成其职责
import secrets

# 装配 pytest 依赖，使 test_database_backup_tools 使用标准接口完成其职责
import pytest

# 装配 backup 依赖，使 test_database_backup_tools 使用标准接口完成其职责
from tools import database_backup as backup

# 装配 restore 依赖，使 test_database_backup_tools 使用标准接口完成其职责
from tools import database_restore as restore

# 装配 generate_key 依赖，使 test_database_backup_tools 使用标准接口完成其职责
from tools import generate_database_backup_key as generate_key
from tools import recovery_bundle as bundle


DATABASE = "test_recovery"
MYSQL = backup.MySQLConnection("127.0.0.1", 3306, "test", "unit-test-only")


@pytest.fixture(autouse=True)
def _explicit_connection():
    with backup.use_connection(MYSQL):
        yield


# 业务意图：封装测试场景使用的类型 RecordingStdin 状态、数据或协议替身。
class RecordingStdin:
    """封装测试场景使用的类型 RecordingStdin 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 bytearray 获取 self.data，供后续业务分支继续处理。
        self.data = bytearray()
        # 准备 self.closed，作为当前流程的中间状态或输出数据。
        self.closed = False

    # 业务意图：为测试场景构造 方法 write 所需的输入、状态或替身。
    def write(self, value: bytes) -> int:
        """为测试场景构造 方法 write 所需的输入、状态或替身。"""
        # 根据 self.closed 选择对应业务分支。
        if self.closed:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("write to closed stdin")
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        self.data.extend(value)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return len(value)

    # 业务意图：为测试场景构造 方法 close 所需的输入、状态或替身。
    def close(self) -> None:
        """为测试场景构造 方法 close 所需的输入、状态或替身。"""
        # 准备 self.closed，作为当前流程的中间状态或输出数据。
        self.closed = True


# 业务意图：封装测试场景使用的类型 FakePopen 状态、数据或协议替身。
class FakePopen:
    """封装测试场景使用的类型 FakePopen 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(
        self,
        *,
        stdout: bytes = b"",
        stderr: bytes = b"",
        returncode: int = 0,
        with_stdin: bool = False,
    ) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.stdout，作为当前流程的中间状态或输出数据。
        self.stdout = BytesIO(stdout) if not with_stdin else None
        # 调用 BytesIO 获取 self.stderr，供后续业务分支继续处理。
        self.stderr = BytesIO(stderr)
        # 准备 self.stdin，作为当前流程的中间状态或输出数据。
        self.stdin = RecordingStdin() if with_stdin else None
        # 准备 self._final_returncode，作为当前流程的中间状态或输出数据。
        self._final_returncode = returncode
        # 准备 self.returncode，作为当前流程的中间状态或输出数据。
        self.returncode: int | None = None
        # 准备 self.killed，作为当前流程的中间状态或输出数据。
        self.killed = False

    # 业务意图：为测试场景构造 方法 wait 所需的输入、状态或替身。
    def wait(self) -> int:
        """为测试场景构造 方法 wait 所需的输入、状态或替身。"""
        # 根据 self.returncode is None 选择对应业务分支。
        if self.returncode is None:
            # 准备 self.returncode，作为当前流程的中间状态或输出数据。
            self.returncode = self._final_returncode
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.returncode

    # 业务意图：为测试场景构造 方法 poll 所需的输入、状态或替身。
    def poll(self) -> int | None:
        """为测试场景构造 方法 poll 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.returncode

    # 业务意图：为测试场景构造 方法 kill 所需的输入、状态或替身。
    def kill(self) -> None:
        """为测试场景构造 方法 kill 所需的输入、状态或替身。"""
        # 准备 self.killed，作为当前流程的中间状态或输出数据。
        self.killed = True
        # 准备 self.returncode，作为当前流程的中间状态或输出数据。
        self.returncode = -9


# 业务意图：为测试场景构造 方法 write_key_file 所需的输入、状态或替身。
def write_key_file(path: Path, material: bytes | None = None) -> Path:
    """为测试场景构造 方法 write_key_file 所需的输入、状态或替身。"""
    # 准备 key，作为当前流程的中间状态或输出数据。
    key = material or secrets.token_bytes(32)
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    path.write_text(base64.b64encode(key).decode("ascii") + "\n", encoding="ascii")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return path


# 业务意图：为测试场景构造 方法 build_backup 所需的输入、状态或替身。
def build_backup(
    tmp_path: Path,
    *,
    plaintext: bytes,
    key_material: bytes | None = None,
) -> tuple[Path, Path, backup.BackupKey, restore.RestorePackage]:
    """为测试场景构造 方法 build_backup 所需的输入、状态或替身。"""
    # 准备 backup_dir，作为当前流程的中间状态或输出数据。
    backup_dir = tmp_path / "encrypted-backup"
    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    backup_dir.mkdir()
    # 调用 write_key_file 获取 key_file，供后续业务分支继续处理。
    key_file = write_key_file(tmp_path / "backup-kek.b64", key_material)
    # 调用 load_backup_key 获取 backup_key，供后续业务分支继续处理。
    backup_key = backup.load_backup_key(key_file)
    # 准备 created_at，作为当前流程的中间状态或输出数据。
    created_at = "2026-07-18T08:00:00.123456+00:00"
    # 调用 backup_aad_fields 获取 aad_fields，供后续业务分支继续处理。
    aad_fields = backup.backup_aad_fields(
        database=DATABASE,
        created_at=created_at,
        key_id=backup_key.key_id,
    )
    # 调用 canonical_backup_aad 获取 aad，供后续业务分支继续处理。
    aad = backup.canonical_backup_aad(aad_fields)
    # 准备 ciphertext_path，作为当前流程的中间状态或输出数据。
    ciphertext_path = backup_dir / f"{DATABASE}.sql.aes256gcm"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with ciphertext_path.open("xb") as destination:
        # 调用 encrypt_stream 获取 encrypted，供后续业务分支继续处理。
        encrypted = backup.encrypt_stream(
            BytesIO(plaintext),
            destination,
            key=backup_key,
            aad=aad,
        )
    item = bundle.artifact_metadata(encrypted, ciphertext_path.name, "database")
    manifest = {
        "database": DATABASE,
        "started_at": created_at,
        "key_id": backup_key.key_id,
        "artifacts": [item],
    }
    bundle.write_json(backup_dir / "manifest.json", bundle.seal(manifest, backup_key))
    package = bundle.package_for(backup_dir, manifest, item)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return backup_dir, key_file, backup_key, package


# 业务意图：验证 方法 test_streaming_encryption_roundtrip_and_manifest_never_store_plaintext_or_key 覆盖的业务场景、约束条件和异常边界。
def test_streaming_encryption_roundtrip_and_manifest_never_store_plaintext_or_key(
    tmp_path: Path,
) -> None:
    """验证 方法 test_streaming_encryption_roundtrip_and_manifest_never_store_plaintext_or_key 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 plaintext，作为当前流程的中间状态或输出数据。
    plaintext = (
        b"-- private recovery dump\nINSERT INTO users VALUES (1, 'sensitive-row-marker-6d238ca9');\n"
    ) * 4096
    # 调用 build_backup 获取 (backup_dir, _key_file, backup_key, package)，供后续业务分支继续处理。
    backup_dir, _key_file, backup_key, package = build_backup(
        tmp_path,
        plaintext=plaintext,
    )

    # 调用 BytesIO 获取 restored，供后续业务分支继续处理。
    restored = BytesIO()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with package.ciphertext_path.open("rb") as source:
        # 调用 decrypt_stream 获取 actual，供后续业务分支继续处理。
        actual = backup.decrypt_stream(
            source,
            key=backup_key,
            aad=package.aad,
            nonce=package.nonce,
            tag=package.tag,
            destination=restored,
        )
    # 调用 _assert_integrity 完成当前阶段的外部交互或状态处理。
    restore._assert_integrity(package, actual)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert restored.getvalue() == plaintext

    # 调用 read_text 获取 manifest_text，供后续业务分支继续处理。
    manifest_text = (backup_dir / "manifest.json").read_text(encoding="utf-8")
    # 调用 decode 获取 encoded_key，供后续业务分支继续处理。
    encoded_key = base64.b64encode(backup_key.material).decode("ascii")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert encoded_key not in manifest_text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert str(backup_key.source_path) not in manifest_text
    assert '"nonce"' in manifest_text
    assert '"tag"' in manifest_text
    assert plaintext[:80].decode() not in manifest_text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert plaintext not in package.ciphertext_path.read_bytes()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not list(backup_dir.glob("*.sql"))


# 业务意图：验证 方法 test_authentication_failure_happens_before_any_database_action 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize("failure_mode", ["wrong_key", "tampered_ciphertext"])
def test_stream_authentication_rejects_invalid_material(tmp_path: Path, failure_mode: str) -> None:
    """Verify each stream with the same reader as the recovery CLI."""
    _backup_dir, key_file, _backup_key, package = build_backup(
        tmp_path,
        plaintext=b"CREATE TABLE verified_only_after_authentication (id INT);\n",
    )
    # 根据 failure_mode == 'wrong_key' 选择对应业务分支。
    if failure_mode == "wrong_key":
        # 调用 write_key_file 获取 key_file，供后续业务分支继续处理。
        key_file = write_key_file(tmp_path / "wrong-kek.b64")
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 bytearray 获取 ciphertext，供后续业务分支继续处理。
        ciphertext = bytearray(package.ciphertext_path.read_bytes())
        # 准备 ciphertext[len(ciphertext) // 2]，作为当前流程的中间状态或输出数据。
        ciphertext[len(ciphertext) // 2] ^= 1
        # 调用 write_bytes 完成当前阶段的外部交互或状态处理。
        package.ciphertext_path.write_bytes(ciphertext)

    with package.ciphertext_path.open("rb") as source, pytest.raises(backup.BackupAuthenticationError):
        restore._verify_encrypted_backup(source, package=package, backup_key=backup.load_backup_key(key_file))


# 业务意图：验证 方法 test_dump_subprocess_streams_to_ciphertext_without_password_in_argv 覆盖的业务场景、约束条件和异常边界。
def test_dump_subprocess_streams_to_ciphertext_without_password_in_argv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_dump_subprocess_streams_to_ciphertext_without_password_in_argv 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 write_key_file 获取 key_file，供后续业务分支继续处理。
    key_file = write_key_file(tmp_path / "backup-kek.b64")
    # 调用 load_backup_key 获取 backup_key，供后续业务分支继续处理。
    backup_key = backup.load_backup_key(key_file)
    # 调用 canonical_backup_aad 获取 aad，供后续业务分支继续处理。
    aad = backup.canonical_backup_aad(
        backup.backup_aad_fields(
            database=DATABASE,
            created_at="2026-07-18T08:00:00+00:00",
            key_id=backup_key.key_id,
        )
    )
    # 准备 captured，作为当前流程的中间状态或输出数据。
    captured: dict[str, object] = {}
    # 调用 FakePopen 获取 process，供后续业务分支继续处理。
    process = FakePopen(stdout=b"CREATE TABLE streamed_dump (id INT);\n")

    # 业务意图：为测试场景构造 方法 fake_popen 所需的输入、状态或替身。
    def fake_popen(args, **kwargs):
        """为测试场景构造 方法 fake_popen 所需的输入、状态或替身。"""
        # 准备 captured['args']，作为当前流程的中间状态或输出数据。
        captured["args"] = args
        # 准备 captured['kwargs']，作为当前流程的中间状态或输出数据。
        captured["kwargs"] = kwargs
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return process

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(backup, "_find_mysql_tool", lambda _name: "mysqldump.exe")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(backup.subprocess, "Popen", fake_popen)
    # 准备 destination，作为当前流程的中间状态或输出数据。
    destination = tmp_path / "dump.aes256gcm"
    # 调用 _dump_database_encrypted 获取 encrypted，供后续业务分支继续处理。
    encrypted = backup._dump_database_encrypted(
        DATABASE,
        destination,
        backup_key=backup_key,
        aad=aad,
    )

    # 准备 args，作为当前流程的中间状态或输出数据。
    args = captured["args"]
    # 准备 kwargs，作为当前流程的中间状态或输出数据。
    kwargs = captured["kwargs"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert kwargs["shell"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert kwargs["stdout"] == backup.subprocess.PIPE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert kwargs["env"]["MYSQL_PWD"] == MYSQL.password
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(not argument.startswith("--password") for argument in args)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert encrypted.plaintext_bytes > 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert destination.exists()


# 业务意图：验证 方法 test_dump_subprocess_failure_removes_incomplete_ciphertext 覆盖的业务场景、约束条件和异常边界。
def test_dump_subprocess_failure_removes_incomplete_ciphertext(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_dump_subprocess_failure_removes_incomplete_ciphertext 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 write_key_file 获取 key_file，供后续业务分支继续处理。
    key_file = write_key_file(tmp_path / "backup-kek.b64")
    # 调用 load_backup_key 获取 backup_key，供后续业务分支继续处理。
    backup_key = backup.load_backup_key(key_file)
    # 调用 canonical_backup_aad 获取 aad，供后续业务分支继续处理。
    aad = backup.canonical_backup_aad(
        backup.backup_aad_fields(
            database=DATABASE,
            created_at="2026-07-18T08:00:00+00:00",
            key_id=backup_key.key_id,
        )
    )
    # 调用 FakePopen 获取 process，供后续业务分支继续处理。
    process = FakePopen(
        stdout=b"partial dump",
        stderr=b"mysqldump failed safely",
        returncode=2,
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(backup, "_find_mysql_tool", lambda _name: "mysqldump.exe")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(backup.subprocess, "Popen", lambda *_args, **_kwargs: process)
    # 准备 destination，作为当前流程的中间状态或输出数据。
    destination = tmp_path / "partial.aes256gcm"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="mysqldump failed safely"):
        # 调用 _dump_database_encrypted 完成当前阶段的外部交互或状态处理。
        backup._dump_database_encrypted(
            DATABASE,
            destination,
            backup_key=backup_key,
            aad=aad,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not destination.exists()


# 业务意图：验证 方法 test_restore_streams_verified_plaintext_to_mysql_stdin_without_password_in_argv 覆盖的业务场景、约束条件和异常边界。
def test_restore_streams_verified_plaintext_to_mysql_stdin_without_password_in_argv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_restore_streams_verified_plaintext_to_mysql_stdin_without_password_in_argv 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 plaintext，作为当前流程的中间状态或输出数据。
    plaintext = b"CREATE TABLE restore_stream (id INT);\n"
    # 调用 build_backup 获取 (_backup_dir, _key_file, backup_key, package)，供后续业务分支继续处理。
    _backup_dir, _key_file, backup_key, package = build_backup(
        tmp_path,
        plaintext=plaintext,
    )
    # 准备 captured，作为当前流程的中间状态或输出数据。
    captured: dict[str, object] = {}
    # 调用 FakePopen 获取 process，供后续业务分支继续处理。
    process = FakePopen(with_stdin=True)

    # 业务意图：为测试场景构造 方法 fake_popen 所需的输入、状态或替身。
    def fake_popen(args, **kwargs):
        """为测试场景构造 方法 fake_popen 所需的输入、状态或替身。"""
        # 准备 captured['args']，作为当前流程的中间状态或输出数据。
        captured["args"] = args
        # 准备 captured['kwargs']，作为当前流程的中间状态或输出数据。
        captured["kwargs"] = kwargs
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return process

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(restore.subprocess, "Popen", fake_popen)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with package.ciphertext_path.open("rb") as source:
        # 调用 _restore_to_mysql 完成当前阶段的外部交互或状态处理。
        restore._restore_to_mysql(
            source,
            package=package,
            backup_key=backup_key,
            mysql="mysql.exe",
            database=DATABASE,
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert bytes(process.stdin.data) == plaintext
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured["kwargs"]["shell"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(not argument.startswith("--password") for argument in captured["args"])


# 业务意图：验证 方法 test_key_file_and_database_guards_fail_closed 覆盖的业务场景、约束条件和异常边界。
def test_key_file_and_database_guards_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_key_file_and_database_guards_fail_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 write_key_file 获取 weak_key，供后续业务分支继续处理。
    weak_key = write_key_file(tmp_path / "weak.b64", b"\0" * 32)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(backup.BackupSecurityError, match="weak-key"):
        # 调用 load_backup_key 完成当前阶段的外部交互或状态处理。
        backup.load_backup_key(weak_key)

    # 调用 write_key_file 获取 short_key，供后续业务分支继续处理。
    short_key = write_key_file(tmp_path / "short.b64", secrets.token_bytes(16))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(backup.BackupSecurityError, match="exactly 32 bytes"):
        # 调用 load_backup_key 完成当前阶段的外部交互或状态处理。
        backup.load_backup_key(short_key)

    # 准备 fake_workspace，作为当前流程的中间状态或输出数据。
    fake_workspace = tmp_path / "workspace"
    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    fake_workspace.mkdir()
    # 调用 write_key_file 获取 workspace_key，供后续业务分支继续处理。
    workspace_key = write_key_file(fake_workspace / "key.b64")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(backup, "PROJECT_ROOT", fake_workspace)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(backup.BackupSecurityError, match="outside Git"):
        # 调用 load_backup_key 完成当前阶段的外部交互或状态处理。
        backup.load_backup_key(workspace_key)

    with pytest.raises(backup.BackupSecurityError):
        backup._validate_mysql_identifier("invalid-name")


def test_key_generator_requires_explicit_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A missing destination must stop argument parsing before creating any key."""
    monkeypatch.setattr("sys.argv", ["generate_database_backup_key"])
    with pytest.raises(SystemExit) as missing:
        generate_key._parse_args()
    assert missing.value.code == 2
    assert "--output" in capsys.readouterr().err

    destination = tmp_path / "backup-kek.b64"
    monkeypatch.setattr("sys.argv", ["generate_database_backup_key", "--output", str(destination)])
    assert generate_key._parse_args().output == str(destination)


# 业务意图：验证 方法 test_key_generator_exclusively_creates_base64_key_and_optional_key_id 覆盖的业务场景、约束条件和异常边界。
def test_key_generator_exclusively_creates_base64_key_and_optional_key_id(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_key_generator_exclusively_creates_base64_key_and_optional_key_id 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 output，作为当前流程的中间状态或输出数据。
    output = tmp_path / "generated-backup-kek.b64"
    # 调用 generate_key_file 获取 result，供后续业务分支继续处理。
    result = generate_key.generate_key_file(
        output,
        key_id="dev-db-backup-2026-07",
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert output.exists()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(base64.b64decode(output.read_bytes().strip(), validate=True)) == 32
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["key_id"] == "dev-db-backup-2026-07"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert Path(result["metadata_file"]).exists()
    # 调用 load_backup_key 获取 loaded，供后续业务分支继续处理。
    loaded = backup.load_backup_key(output)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert loaded.key_id == "dev-db-backup-2026-07"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert base64.b64encode(loaded.material).decode("ascii") not in json.dumps(result)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(backup.BackupSecurityError, match="refusing to overwrite"):
        # 调用 generate_key_file 完成当前阶段的外部交互或状态处理。
        generate_key.generate_key_file(output)

    # 准备 raced_output，作为当前流程的中间状态或输出数据。
    raced_output = tmp_path / "raced-backup-kek.b64"
    # 准备 original_exclusive_write，作为当前流程的中间状态或输出数据。
    original_exclusive_write = generate_key._exclusive_write

    # 业务意图：为测试场景构造 方法 simulate_competing_creator 所需的输入、状态或替身。
    def simulate_competing_creator(path: Path, content: bytes) -> None:
        """为测试场景构造 方法 simulate_competing_creator 所需的输入、状态或替身。"""
        # 根据 path == raced_output 选择对应业务分支。
        if path == raced_output:
            # 调用 write_bytes 完成当前阶段的外部交互或状态处理。
            path.write_bytes(b"created-by-another-process")
        # 调用 original_exclusive_write 完成当前阶段的外部交互或状态处理。
        original_exclusive_write(path, content)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        generate_key,
        "_exclusive_write",
        simulate_competing_creator,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(backup.BackupSecurityError, match="refusing to overwrite"):
        # 调用 generate_key_file 完成当前阶段的外部交互或状态处理。
        generate_key.generate_key_file(raced_output)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert raced_output.read_bytes() == b"created-by-another-process"

    # 准备 fake_workspace，作为当前流程的中间状态或输出数据。
    fake_workspace = tmp_path / "workspace"
    # 准备 disallowed_parent，作为当前流程的中间状态或输出数据。
    disallowed_parent = fake_workspace / "docs/generated-secret"
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(generate_key, "PROJECT_ROOT", fake_workspace)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        generate_key,
        "LOCAL_SECRET_ROOT",
        fake_workspace / "var/secrets",
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(backup.BackupSecurityError, match="outside Git"):
        # 调用 generate_key_file 完成当前阶段的外部交互或状态处理。
        generate_key.generate_key_file(disallowed_parent / "backup-kek.b64")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not disallowed_parent.exists()

    # 调用 read_text 获取 gitignore，供后续业务分支继续处理。
    gitignore = (backup.PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "var/secrets/" in gitignore


# 业务意图：验证 方法 test_inventory_identifier_quoting_rejects_database_supplied_sql_syntax 覆盖的业务场景、约束条件和异常边界。
def test_inventory_identifier_quoting_rejects_database_supplied_sql_syntax() -> None:
    """验证 方法 test_inventory_identifier_quoting_rejects_database_supplied_sql_syntax 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert backup._quote_mysql_identifier("usage_records", label="table") == "`usage_records`"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(backup.BackupSecurityError, match="table must match"):
        # 调用 _quote_mysql_identifier 完成当前阶段的外部交互或状态处理。
        backup._quote_mysql_identifier("usage_records` WHERE 1=1 --", label="table")
