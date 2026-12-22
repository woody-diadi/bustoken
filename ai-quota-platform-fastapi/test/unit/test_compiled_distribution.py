"""Protect installation boundaries independently of the compiler implementation."""

# 装配 hashlib 依赖，使 test_compiled_distribution 使用标准接口完成其职责
import hashlib

# 装配 io 依赖，使 test_compiled_distribution 使用标准接口完成其职责
import io

# 装配 json 依赖，使 test_compiled_distribution 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_compiled_distribution 使用标准接口完成其职责
from pathlib import Path

# 装配 tarfile 依赖，使 test_compiled_distribution 使用标准接口完成其职责
import tarfile

# 装配 pytest 依赖，使 test_compiled_distribution 使用标准接口完成其职责
import pytest

# 装配 distribution 依赖，使 test_compiled_distribution 使用标准接口完成其职责
from tools import verify_distribution as distribution


@pytest.fixture
def candidate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Model the declared target to exercise archive/file boundaries on any test host."""
    # 平台模拟仅限这组标准库安装器测试；实际扩展在 Ubuntu 3.12 中独立验收。
    monkeypatch.setattr(distribution, "current_target", lambda: dict(distribution.TARGET))
    # 为 candidate 准备 suffix 场景数据
    suffix = distribution.sysconfig.get_config_var("EXT_SUFFIX")
    # 为 candidate 准备 root 场景数据
    root = tmp_path / "candidate"
    # 调用 root.mkdir 完成 candidate 此阶段的边界操作
    root.mkdir()
    # 按此处筛选与映射规则准备 files，限定后续处理的数据范围
    files = {module.replace(".", "/") + suffix: b"synthetic-extension" for module in distribution.COMPILED_MODULES}
    # 通过 files.update 维护 candidate 的阶段集合，使后续成员处理基于最新状态
    files.update(
        {
            "app/__init__.py": b"",
            ".env.example": b"example",
            "INSTALL.md": b"guide",
            "LICENSE": b"existing license",
            "NOTICE": b"copyright attribution",
            "SOURCE.md": b"matching source location and build revision",
            "THIRD_PARTY_NOTICES.md": b"notices",
            "requirements.txt": b"locked",
            "pyproject.toml": b'[project]\nversion="1.12.0"\nrequires-python=">=3.12"\n',
            "verify_distribution.py": b"verifier",
            "frontend/dist/index.html": b"html",
            "app/domains/platform/licensing_resources/public-keys.json": b"{}",
            "app/domains/platform/licensing_resources/community-policy.json": b"{}",
        }
    )
    # 逐轮处理 files.items，使 candidate 按声明的范围推进
    for name, content in files.items():
        # 为 candidate 准备 path 场景数据
        path = root / name
        # 调用 path.parent.mkdir 完成 candidate 此阶段的边界操作
        path.parent.mkdir(parents=True, exist_ok=True)
        # 通过 path.write_bytes 交付 candidate 的输出，使调用方或后续步骤取得结果
        path.write_bytes(content)
    # 为 candidate 准备 manifest 场景数据
    manifest = {
        "format": "bustoken-compiled-v1",
        "version": "1.12.0",
        "target": distribution.TARGET,
        "extension_suffix": suffix,
        "compiled_modules": list(distribution.COMPILED_MODULES),
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
    }
    # 通过 BinOp.write_text 交付 candidate 的输出，使调用方或后续步骤取得结果
    (root / "distribution.json").write_text(json.dumps(manifest))
    # 将 root 交还调用方，作为 candidate 的处理结果
    return root


def archive_tree(candidate: Path, archive: Path, extra: tuple[str, str] | None = None) -> Path:
    """Create a fixture archive independently of the production packaging tool."""
    # 可控的异常成员覆盖外部归档输入，不能依赖构建器只会生成正确归档。
    with tarfile.open(archive, "w:gz") as package:
        # 逐轮处理 sorted、path、candidate.rglob、path.is_file，使 archive_tree 按声明的范围推进
        for path in sorted(path for path in candidate.rglob("*") if path.is_file()):
            # 通过 package.add 维护 archive_tree 的阶段集合，使后续成员处理基于最新状态
            package.add(path, arcname=path.relative_to(candidate).as_posix(), recursive=False)
        # 依据 extra 区分处理路径，保证 archive_tree 只执行适用分支
        if extra:
            # 为 archive_tree 准备 (name, kind) 场景数据
            name, kind = extra
            # 为 archive_tree 准备 info 场景数据
            info = tarfile.TarInfo(name)
            # 依据 kind 区分处理路径，保证 archive_tree 只执行适用分支
            if kind == "link":
                # 为 archive_tree 准备 info.type 场景数据
                info.type = tarfile.SYMTYPE
                # 为 archive_tree 准备 info.linkname 场景数据
                info.linkname = "../../outside"
                # 调用 package.addfile 完成 archive_tree 此阶段的边界操作
                package.addfile(info)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 为 archive_tree 准备 info.size 场景数据
                info.size = 4
                # 调用 package.addfile 完成 archive_tree 此阶段的边界操作
                package.addfile(info, io.BytesIO(b"evil"))
    # 将 archive 交还调用方，作为 archive_tree 的处理结果
    return archive


def test_install_update_and_rollback_keep_existing_configuration(candidate: Path, tmp_path: Path) -> None:
    """Side-by-side installs preserve the old release and shared runtime files."""
    # 回滚依赖旧目录仍然完整；安装器不覆盖旧树、配置或部署数据。
    shared = tmp_path / "shared"
    # 调用 shared.mkdir 完成 test_install_update_and_rollback_keep_existing_configuration 此阶段的边界操作
    shared.mkdir()
    # 通过 BinOp.write_text 交付 test_install_update_and_rollback_keep_existing_configuration 的输出，使调用方或后续步骤取得结果
    (shared / ".env").write_text("synthetic deployment configuration")
    # 为 install_update_and_rollback_keep_existing_configuration 准备 archive 场景数据
    archive = archive_tree(candidate, tmp_path / "candidate.tar.gz")
    # 为 install_update_and_rollback_keep_existing_configuration 准备 (old, new) 场景数据
    old, new = tmp_path / "release-1", tmp_path / "release-2"
    # 调用 distribution.install_archive 完成 test_install_update_and_rollback_keep_existing_configuration 此阶段的边界操作
    distribution.install_archive(archive, old)
    # 保存 before 的本次读取快照，后续校验以同一份输入为准
    before = (old / "distribution.json").read_bytes()
    # 调用 distribution.install_archive 完成 test_install_update_and_rollback_keep_existing_configuration 此阶段的边界操作
    distribution.install_archive(archive, new)
    # 核对 distribution.verify_directory、old、new 满足 install_update_and_rollback_keep_existing_configuration 的预期契约
    assert distribution.verify_directory(old) == distribution.verify_directory(new)
    # 核对 before、BinOp.read_bytes、old 满足 install_update_and_rollback_keep_existing_configuration 的预期契约
    assert (old / "distribution.json").read_bytes() == before
    # 核对 BinOp.read_text、shared 满足 install_update_and_rollback_keep_existing_configuration 的预期契约
    assert (shared / ".env").read_text() == "synthetic deployment configuration"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 install_update_and_rollback_keep_existing_configuration 通过
    with pytest.raises(FileExistsError):
        # 调用 distribution.install_archive 完成 test_install_update_and_rollback_keep_existing_configuration 此阶段的边界操作
        distribution.install_archive(archive, old)


@pytest.mark.parametrize(
    "extra",
    [
        ("../outside", "file"),
        ("app/link", "link"),
        (".env", "file"),
        ("uploads/customer.txt", "file"),
        ("app/__init__.py", "file"),
    ],
)
def test_invalid_archive_never_creates_destination(candidate: Path, tmp_path: Path, extra: tuple[str, str]) -> None:
    """Traversal, links, private runtime files and duplicate members fail before installation."""
    # 拒绝时不能留下半成品，也不能借 tar 路径改写外部文件。
    destination = tmp_path / "installation"
    # 为 invalid_archive_never_creates_destination 准备 archive 场景数据
    archive = archive_tree(candidate, tmp_path / "bad.tar.gz", extra)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_archive_never_creates_destination 通过
    with pytest.raises(ValueError):
        # 调用 distribution.install_archive 完成 test_invalid_archive_never_creates_destination 此阶段的边界操作
        distribution.install_archive(archive, destination)
    # 核对 destination.exists 满足 invalid_archive_never_creates_destination 的预期契约
    assert not destination.exists()
    # 核对 BinOp.exists、tmp_path 满足 invalid_archive_never_creates_destination 的预期契约
    assert not (tmp_path / "outside").exists()


def test_corrupt_payload_and_extra_source_are_rejected(candidate: Path, tmp_path: Path) -> None:
    """An intact manifest cannot hide changed files or source replacing a compiled guard."""
    # 摘要与精确清单双重检查，防止只查版本字段就接受错误制品。
    (candidate / "requirements.txt").write_bytes(b"changed")
    # 为 corrupt_payload_and_extra_source_are_rejected 准备 archive 场景数据
    archive = archive_tree(candidate, tmp_path / "changed.tar.gz")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 corrupt_payload_and_extra_source_are_rejected 通过
    with pytest.raises(ValueError, match="digest mismatch"):
        # 调用 distribution.install_archive 完成 test_corrupt_payload_and_extra_source_are_rejected 此阶段的边界操作
        distribution.install_archive(archive, tmp_path / "installation")
    # 为 corrupt_payload_and_extra_source_are_rejected 准备 path 场景数据
    path = candidate / "app/domains/platform/licensing_crypto.py"
    # 通过 path.write_text 交付 test_corrupt_payload_and_extra_source_are_rejected 的输出，使调用方或后续步骤取得结果
    path.write_text("source shadow")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 corrupt_payload_and_extra_source_are_rejected 通过
    with pytest.raises(ValueError, match="inventory"):
        # 调用 distribution.verify_directory 完成 test_corrupt_payload_and_extra_source_are_rejected 此阶段的边界操作
        distribution.verify_directory(candidate)


def test_wrong_python_abi_rejected_before_filesystem_mutation(candidate: Path, tmp_path: Path) -> None:
    """A client with the wrong Python ABI gets no partial installation."""
    # 必须验证当前解释器，不能因包名写了 cp312 就让其他 ABI 安装成功。
    path = candidate / "distribution.json"
    # 恢复 manifest 的结构化输入，后续逻辑只处理解析后的数据形状
    manifest = json.loads(path.read_text())
    # 为 wrong_python_abi_rejected_before_filesystem_mutation 准备 manifest['extension_suffix'] 场景数据
    # This must differ from the test host's suffix even when the host is running Python 3.13.
    manifest["extension_suffix"] = ".incompatible" + manifest["extension_suffix"]
    # 通过 path.write_text 交付 test_wrong_python_abi_rejected_before_filesystem_mutation 的输出，使调用方或后续步骤取得结果
    path.write_text(json.dumps(manifest))
    # 为 wrong_python_abi_rejected_before_filesystem_mutation 准备 archive 场景数据
    archive = archive_tree(candidate, tmp_path / "wrong-abi.tar.gz")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 wrong_python_abi_rejected_before_filesystem_mutation 通过
    with pytest.raises(ValueError, match="matching extension ABI"):
        # 调用 distribution.install_archive 完成 test_wrong_python_abi_rejected_before_filesystem_mutation 此阶段的边界操作
        distribution.install_archive(archive, tmp_path / "installation")
    # 核对 BinOp.exists、tmp_path 满足 wrong_python_abi_rejected_before_filesystem_mutation 的预期契约
    assert not (tmp_path / "installation").exists()


def test_inventoried_python_core_cannot_shadow_extension(candidate: Path, tmp_path: Path) -> None:
    """A consistent digest is insufficient when source can replace compiled enforcement."""
    # 为 inventoried_python_core_cannot_shadow_extension 准备 name 场景数据
    name = "app/domains/platform/licensing_crypto.py"
    # 为 inventoried_python_core_cannot_shadow_extension 准备 payload 场景数据
    payload = b"source shadow"
    # 通过 BinOp.write_bytes 交付 test_inventoried_python_core_cannot_shadow_extension 的输出，使调用方或后续步骤取得结果
    (candidate / name).write_bytes(payload)
    # 为 inventoried_python_core_cannot_shadow_extension 准备 path 场景数据
    path = candidate / "distribution.json"
    # 恢复 manifest 的结构化输入，后续逻辑只处理解析后的数据形状
    manifest = json.loads(path.read_text())
    # 为 inventoried_python_core_cannot_shadow_extension 准备 manifest['files'][name] 场景数据
    manifest["files"][name] = hashlib.sha256(payload).hexdigest()
    # 通过 path.write_text 交付 test_inventoried_python_core_cannot_shadow_extension 的输出，使调用方或后续步骤取得结果
    path.write_text(json.dumps(manifest))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 inventoried_python_core_cannot_shadow_extension 通过
    with pytest.raises(ValueError, match="shadowed"):
        # 调用 distribution.install_archive 完成 test_inventoried_python_core_cannot_shadow_extension 此阶段的边界操作
        distribution.install_archive(archive_tree(candidate, tmp_path / "shadow.tar.gz"), tmp_path / "installation")
    # 核对 BinOp.exists、tmp_path 满足 inventoried_python_core_cannot_shadow_extension 的预期契约
    assert not (tmp_path / "installation").exists()


@pytest.mark.parametrize("required", ["pyproject.toml", "NOTICE", "SOURCE.md"])
def test_missing_startup_baseline_is_rejected_before_install(
    candidate: Path, tmp_path: Path, required: str,
) -> None:
    """A complete file inventory must still carry the dependency startup baseline."""
    # 启动会读取 pyproject.toml，不能让完整但缺少元数据的包通过安装。
    (candidate / required).unlink()
    # 为 missing_startup_baseline_is_rejected_before_install 准备 path 场景数据
    path = candidate / "distribution.json"
    # 恢复 manifest 的结构化输入，后续逻辑只处理解析后的数据形状
    manifest = json.loads(path.read_text())
    # 通过 manifest[索引].pop 维护 test_missing_startup_baseline_is_rejected_before_install 的阶段集合，使后续成员处理基于最新状态
    manifest["files"].pop(required)
    # 通过 path.write_text 交付 test_missing_startup_baseline_is_rejected_before_install 的输出，使调用方或后续步骤取得结果
    path.write_text(json.dumps(manifest))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 missing_startup_baseline_is_rejected_before_install 通过
    with pytest.raises(ValueError, match="runtime or trust resources"):
        # 调用 distribution.install_archive 完成 test_missing_startup_baseline_is_rejected_before_install 此阶段的边界操作
        distribution.install_archive(archive_tree(candidate, tmp_path / "incomplete.tar.gz"), tmp_path / "installation")
    # 核对 BinOp.exists、tmp_path 满足 missing_startup_baseline_is_rejected_before_install 的预期契约
    assert not (tmp_path / "installation").exists()
