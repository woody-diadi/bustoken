"""Protect deployment boundaries without touching host services or application databases."""

# Real Git fixtures and filesystem artifacts complement the isolated systemd/MySQL acceptance run.
import json

# 装配 Path 依赖，使 test_linux_deploy 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_linux_deploy 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_linux_deploy 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy 使用标准接口完成其职责
from tools import linux_deploy as deploy


@pytest.mark.parametrize("value", ["1.12.01", "1.12", "1.12.1-rc1", "v1.12.1", "-1.12.1"])
def test_ambiguous_versions_fail(value: str) -> None:
    """Deployment state uses canonical versions rather than silently normalizing corrupt records."""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 ambiguous_versions_fail 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.version 完成 test_ambiguous_versions_fail 此阶段的边界操作
        deploy.version(value)


def test_env_reader_preserves_json_and_never_executes_shell(tmp_path: Path) -> None:
    """Private values remain literal; loading a profile cannot execute shell substitutions."""
    # 为 env_reader_preserves_json_and_never_executes_shell 准备 path 场景数据
    path = tmp_path / "app.env"
    # 通过 path.write_text 交付 test_env_reader_preserves_json_and_never_executes_shell 的输出，使调用方或后续步骤取得结果
    path.write_text('JSON=\' {"key":"value"} \'\nTOKEN=$(touch /tmp/do-not-create)\nPORT=8000\n')
    # 核对 deploy.read_environment、path 满足 env_reader_preserves_json_and_never_executes_shell 的预期契约
    assert deploy.read_environment(path) == {
        "JSON": ' {"key":"value"} ',
        "TOKEN": "$(touch /tmp/do-not-create)",
        "PORT": "8000",
    }


@pytest.mark.parametrize(
    "source",
    ["export KEY=value\n", "KEY='unfinished\n", "KEY=${ANOTHER}\n", "KEY=value # comment\n", "KEY=back\\slash\n"],
)
def test_unsupported_frontend_environment_syntax_is_rejected_without_values(tmp_path: Path, source: str) -> None:
    """Vite keeps its existing dotenv guard when the service environment gains systemd escapes."""
    # Frontend files still use dotenv, independently of the API/Poller service environment.
    path = tmp_path / "app.env"
    # 通过 path.write_text 交付 test_unsupported_frontend_environment_syntax_is_rejected_without_values 的输出，使调用方或后续步骤取得结果
    path.write_text(source)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unsupported_frontend_environment_syntax_is_rejected_without_values 通过
    with pytest.raises(deploy.DeploymentError) as error:
        # 调用 deploy.read_frontend_environment 完成 test_unsupported_frontend_environment_syntax_is_rejected_without_value…
        deploy.read_frontend_environment(path)
    # 核对 source.strip、str、error.value 满足 unsupported_frontend_environment_syntax_is_rejected_without_values 的预期契约
    assert source.strip() not in str(error.value)


def test_atomic_state_is_private_and_complete(tmp_path: Path) -> None:
    """A published checkpoint is always parseable and owner-only, including replacement writes."""
    # 为 atomic_state_is_private_and_complete 准备 path 场景数据
    path = tmp_path / "state.json"
    # 调用 deploy.atomic_json 完成 test_atomic_state_is_private_and_complete 此阶段的边界操作
    deploy.atomic_json(path, {"database_version": "1.12.0"})
    # 调用 deploy.atomic_json 完成 test_atomic_state_is_private_and_complete 此阶段的边界操作
    deploy.atomic_json(path, {"database_version": "1.12.1", "application_version": "1.12.0"})
    # 核对 json.loads、path.read_text 满足 atomic_state_is_private_and_complete 的预期契约
    assert json.loads(path.read_text())["application_version"] == "1.12.0"
    # 核对 path.stat(…).st_mode、path.stat 满足 atomic_state_is_private_and_complete 的预期契约
    assert path.stat().st_mode & 0o777 == 0o600
    # 核对 list、path、tmp_path.iterdir 满足 atomic_state_is_private_and_complete 的预期契约
    assert list(tmp_path.iterdir()) == [path]


def test_service_fingerprint_ignores_restart_timestamps_but_keeps_command(monkeypatch: pytest.MonkeyPatch) -> None:
    """A restart is not configuration drift; changing the executable remains visible."""
    # 为 service_fingerprint_ignores_restart_timestamps_but_keeps_command 准备 values 场景数据
    values = iter(
        [
            b"Id=custom.service\nExecStart={ path=/app/python ; argv[]=/app/python -m app.poller ; ignore_errors=no ; start_time=[first] ; pid=1 ; status=0 }\n",
            b"Id=custom.service\nExecStart={ path=/app/python ; argv[]=/app/python -m app.poller ; ignore_errors=no ; start_time=[second] ; pid=2 ; status=0 }\n",
            b"Id=custom.service\nExecStart={ path=/other/python ; argv[]=/other/python -m app.poller ; ignore_errors=no ; start_time=[second] ; pid=2 ; status=0 }\n",
        ]
    )
    # 为 service_fingerprint_ignores_restart_timestamps_but_keeps_command 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "systemctl", lambda *_: next(values))
    # 为 service_fingerprint_ignores_restart_timestamps_but_keeps_command 准备 first 场景数据
    first = deploy.unit_info("custom.service")
    # 核对 first、deploy.unit_info 满足 service_fingerprint_ignores_restart_timestamps_but_keeps_command 的预期契约
    assert first == deploy.unit_info("custom.service")
    # 核对 first、deploy.unit_info 满足 service_fingerprint_ignores_restart_timestamps_but_keeps_command 的预期契约
    assert first != deploy.unit_info("custom.service")


def test_mysql_uses_private_defaults_and_forces_error_stop(monkeypatch: pytest.MonkeyPatch) -> None:
    """A defaults file cannot accidentally opt the schema client into --force."""
    # 为 mysql_uses_private_defaults_and_forces_error_stop 准备 seen 场景数据
    seen = []
    # 为 mysql_uses_private_defaults_and_forces_error_stop 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "command", lambda args, **kwargs: seen.append((args, kwargs)) or b"1\n")
    # 为 mysql_uses_private_defaults_and_forces_error_stop 准备 database 场景数据
    database = deploy.Database({"database": "custom_beta", "mysql_defaults_file": "/private/mysql.cnf"})
    # 核对 database.sql 满足 mysql_uses_private_defaults_and_forces_error_stop 的预期契约
    assert database.sql("SELECT 1", database="custom_beta") == "1"
    # 为 mysql_uses_private_defaults_and_forces_error_stop 准备 (args, kwargs) 场景数据
    args, kwargs = seen[0]
    # 核对 args 满足 mysql_uses_private_defaults_and_forces_error_stop 的预期契约
    assert args[1] == "--defaults-file=/private/mysql.cnf" and "--skip-force" in args
    # 核对 any、value、args 满足 mysql_uses_private_defaults_and_forces_error_stop 的预期契约
    assert not any("password" in value for value in args)
    # 核对 kwargs 满足 mysql_uses_private_defaults_and_forces_error_stop 的预期契约
    assert kwargs["data"] == b"SELECT 1"


def test_reference_schema_cleanup_cannot_drop_a_preexisting_database(monkeypatch: pytest.MonkeyPatch) -> None:
    """Name collision is checked before entering the cleanup ownership boundary."""
    # 为 reference_schema_cleanup_cannot_drop_a_preexisting_database 准备 database 场景数据
    database = deploy.Database({"database": "business", "mysql_defaults_file": "/private/mysql.cnf"})
    # 为 reference_schema_cleanup_cannot_drop_a_preexisting_database 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "exists", lambda *_: True)
    # 为 reference_schema_cleanup_cannot_drop_a_preexisting_database 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(database, "sql", lambda *_: pytest.fail("must not execute or drop anything"))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 reference_schema_cleanup_cannot_drop_a_preexisting_database 通过
    with pytest.raises(deploy.DeploymentError, match="exists"):
        # 调用 database.reference 完成 test_reference_schema_cleanup_cannot_drop_a_preexisting_database 此阶段的边界操作
        database.reference("CREATE DATABASE `tokenplatform`;")


@pytest.mark.parametrize("name", ["*.service", "api.service;reboot", "api", "../api.service"])
def test_service_selectors_never_expand_wildcards_or_shell(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only exact unit names can reach systemctl, even in locally edited configurations."""
    # 为 service_selectors_never_expand_wildcards_or_shell 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "systemctl", lambda *_: pytest.fail("invalid name reached systemd"))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 service_selectors_never_expand_wildcards_or_shell 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.unit_info 完成 test_service_selectors_never_expand_wildcards_or_shell 此阶段的边界操作
        deploy.unit_info(name)


def controller(tmp_path: Path) -> deploy.Deployment:
    """Provide an isolated controller with only local fake selectors, never host service credentials."""
    # 为 controller 准备 repo 场景数据
    repo = tmp_path / "repo"
    # 调用 repo.mkdir 完成 controller 此阶段的边界操作
    repo.mkdir()
    # 为 controller 准备 config 场景数据
    config = {
        "project_dir": str(repo),
        "state_dir": str(tmp_path / "state"),
        "runtime_user": "unused",
        "api_services": ["company-http.service"],
        "poller_services": ["team-worker@east.service"],
        "database": "isolated",
        "mysql_defaults_file": str(tmp_path / "mysql.cnf"),
        "venv": str(repo / "venv"),
        "frontend_dist": str(repo / "dist"),
    }
    # 调用 deploy.configure_split_layout 完成 controller 此阶段的边界操作
    deploy.configure_split_layout(config)
    # 将 deploy.Deployment、config、repo、tmp_path 交还调用方，作为 controller 的处理结果
    return deploy.Deployment(config, repo, "a" * 40, tmp_path / "deploy.sh")


def test_private_frontend_configuration_is_fingerprinted_without_exposing_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Manual Vite settings participate in artifact-build/drift checks without appearing in a public plan."""
    # 为 private_frontend_configuration_is_fingerprinted_without_exposing_values 准备 instance 场景数据
    instance = controller(tmp_path)
    # 为 private_frontend_configuration_is_fingerprinted_without_exposing_values 准备 frontend 场景数据
    frontend = instance.app / "frontend"
    # 调用 frontend.mkdir 完成 test_private_frontend_configuration_is_fingerprinted_without_exposing_values 此阶段的边界操作
    frontend.mkdir(parents=True)
    # 为 private_frontend_configuration_is_fingerprinted_without_exposing_values 准备 private 场景数据
    private = frontend / ".env.production.local"
    # 通过 private.write_text 交付 test_private_frontend_configuration_is_fingerprinted_without_exposing_values 的输出，使调用方或后续…
    private.write_text('VITE_API_BASE="https://example.invalid/first"\n')
    # 为 private_frontend_configuration_is_fingerprinted_without_exposing_values 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "git", lambda *_: b"")
    # 为 private_frontend_configuration_is_fingerprinted_without_exposing_values 准备 original 场景数据
    original = instance.frontend_files()
    # 核对 original、private.name、deploy.file_digest 满足 private_frontend_configuration_is_fingerprinted_without_exposing_v…
    assert original == {private.name: deploy.file_digest(private)}
    # 核对 json.dumps、original 满足 private_frontend_configuration_is_fingerprinted_without_exposing_values 的预期契约
    assert "example.invalid" not in json.dumps(original)
    # 通过 private.write_text 交付 test_private_frontend_configuration_is_fingerprinted_without_exposing_values 的输出，使调用方或后续…
    private.write_text('VITE_API_BASE="https://example.invalid/second"\n')
    # 核对 original、instance.frontend_files 满足 private_frontend_configuration_is_fingerprinted_without_exposing_values 的预…
    assert instance.frontend_files() != original


@pytest.mark.parametrize("linked", [False, True])
def test_frontend_publication_preserves_original_directory(tmp_path: Path, linked: bool) -> None:
    """Both physical roots and existing links retain identities/access metadata during publication."""
    # 为 frontend_publication_preserves_original_directory 准备 original 场景数据
    original = tmp_path / "physical-dist"
    # 调用 original.mkdir 完成 test_frontend_publication_preserves_original_directory 此阶段的边界操作
    original.mkdir(mode=0o750)
    # 通过 BinOp.write_text 交付 test_frontend_publication_preserves_original_directory 的输出，使调用方或后续步骤取得结果
    (original / "index.html").write_text("old")
    # 调用 BinOp.chmod 完成 test_frontend_publication_preserves_original_directory 此阶段的边界操作
    (original / "index.html").chmod(0o640)
    # 为 frontend_publication_preserves_original_directory 准备 live 场景数据
    live = tmp_path / "dist"
    # 依据 linked 区分处理路径，保证 test_frontend_publication_preserves_original_directory 只执行适用分支
    if linked:
        # 调用 live.symlink_to 完成 test_frontend_publication_preserves_original_directory 此阶段的边界操作
        live.symlink_to(original.name, target_is_directory=True)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 调用 original.rename 完成 test_frontend_publication_preserves_original_directory 此阶段的边界操作
        original.rename(live)
    # 为 frontend_publication_preserves_original_directory 准备 layout 场景数据
    layout = deploy.path_layout(live)
    # 核对 BinOp.read_text、live 满足 frontend_publication_preserves_original_directory 的预期契约
    assert (live / "index.html").read_text() == "old"
    # 调用 deploy.verify_layout 完成 test_frontend_publication_preserves_original_directory 此阶段的边界操作
    deploy.verify_layout(layout)
    # 为 frontend_publication_preserves_original_directory 准备 candidate 场景数据
    candidate = tmp_path / "build"
    # 调用 candidate.mkdir 完成 test_frontend_publication_preserves_original_directory 此阶段的边界操作
    candidate.mkdir()
    # 通过 BinOp.write_text 交付 test_frontend_publication_preserves_original_directory 的输出，使调用方或后续步骤取得结果
    (candidate / "index.html").write_text("new")
    # 通过 BinOp.write_text 交付 test_frontend_publication_preserves_original_directory 的输出，使调用方或后续步骤取得结果
    (candidate / "new-asset.js").write_text("new asset")
    # 为 frontend_publication_preserves_original_directory 准备 inode 场景数据
    inode = (live / "index.html").stat().st_ino
    # 调用 deploy.publish_frontend 完成 test_frontend_publication_preserves_original_directory 此阶段的边界操作
    deploy.publish_frontend(candidate, live)
    # 调用 deploy.verify_layout 完成 test_frontend_publication_preserves_original_directory 此阶段的边界操作
    deploy.verify_layout(layout)
    # 核对 BinOp.read_text、live 满足 frontend_publication_preserves_original_directory 的预期契约
    assert (live / "index.html").read_text() == "new"
    # 核对 BinOp.stat(…).st_ino、inode、BinOp.stat、live 满足 frontend_publication_preserves_original_directory 的预期契约
    assert (live / "index.html").stat().st_ino == inode
    # 核对 BinOp.stat(…).st_mode、BinOp.stat、live 满足 frontend_publication_preserves_original_directory 的预期契约
    assert (live / "index.html").stat().st_mode & 0o777 == 0o640


def test_discovery_uses_working_directory_and_role_not_default_service_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Custom API and template instances are found; another installation stays outside the profile."""
    # 为 discovery_uses_working_directory_and_role_not_default_service_names 准备 repo 场景数据
    repo = tmp_path / "repo"
    # 为 discovery_uses_working_directory_and_role_not_default_service_names 准备 entries 场景数据
    entries = {
        "corp-api.service": {
            "Id": "corp-api.service",
            "WorkingDirectory": str(repo / deploy.APP),
            "ExecStart": "python -m uvicorn app.management:app",
            "User": "owner",
            "ActiveState": "active",
        },
        "worker@west.service": {
            "Id": "worker@west.service",
            "WorkingDirectory": str(repo / deploy.APP),
            "ExecStart": "python -m app.poller",
            "User": "owner",
            "ActiveState": "active",
        },
        "unrelated.service": {
            "Id": "unrelated.service",
            "WorkingDirectory": str(tmp_path / "other"),
            "ExecStart": "python -m uvicorn app.management:app",
        },
    }
    # 为 discovery_uses_working_directory_and_role_not_default_service_names 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "systemctl", lambda *_: "\n".join(entries).encode())
    # 为 discovery_uses_working_directory_and_role_not_default_service_names 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "unit_info", entries.__getitem__)
    # 为 discovery_uses_working_directory_and_role_not_default_service_names 准备 found 场景数据
    found = deploy.discover(repo)
    # 核对 row、found 满足 discovery_uses_working_directory_and_role_not_default_service_names 的预期契约
    assert [(row["name"], row["role"]) for row in found] == [
        ("corp-api.service", "management"),
        ("worker@west.service", "poller"),
    ]


def test_command_errors_do_not_echo_private_args_or_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed external command reports its operation and status, not secrets returned by a tool."""
    # 为 command_errors_do_not_echo_private_args_or_output 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        deploy.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(returncode=1, stdout=b"private-token", stderr=b"private-password"),
    )
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 command_errors_do_not_echo_private_args_or_output 通过
    with pytest.raises(deploy.DeploymentError) as error:
        # 调用 deploy.command 完成 test_command_errors_do_not_echo_private_args_or_output 此阶段的边界操作
        deploy.command(["tool", "private-argument"], label="test operation")
    # 核对 str、error.value 满足 command_errors_do_not_echo_private_args_or_output 的预期契约
    assert "private" not in str(error.value)
