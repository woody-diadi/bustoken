"""Current deployment selectors and pinned inputs fail closed before mutation."""

# 装配 os 依赖，使 test_linux_deploy_primitives 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_linux_deploy_primitives 使用标准接口完成其职责
from pathlib import Path

# 装配 pwd 依赖，使 test_linux_deploy_primitives 使用标准接口完成其职责
import pwd

# 装配 subprocess 依赖，使 test_linux_deploy_primitives 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_linux_deploy_primitives 使用标准接口完成其职责
import sys

# 装配 pytest 依赖，使 test_linux_deploy_primitives 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_primitives 使用标准接口完成其职责
from tools import linux_deploy as deploy


# 定义函数 configuration，接收 tmp_path, monkeypatch
@pytest.fixture
def configuration(tmp_path, monkeypatch):
    # 为 configuration 准备 repo 场景数据
    repo = tmp_path / "repo"
    # 调用 repo.mkdir 完成 configuration 此阶段的边界操作
    repo.mkdir()
    # 为 configuration 准备 environment 场景数据
    environment = tmp_path / "private/runtime.env"
    # 调用 environment.parent.mkdir 完成 configuration 此阶段的边界操作
    environment.parent.mkdir()
    # 通过 environment.write_text 交付 configuration 的输出，使调用方或后续步骤取得结果
    environment.write_text("SECRET_KEY=synthetic-only\n")
    # 调用 environment.chmod 完成 configuration 此阶段的边界操作
    environment.chmod(0o600)
    # 为 configuration 准备 mysql 场景数据
    mysql = tmp_path / "private/mysql.cnf"
    # 通过 mysql.write_text 交付 configuration 的输出，使调用方或后续步骤取得结果
    mysql.write_text("[client]\npassword=synthetic-only\n")
    # 调用 mysql.chmod 完成 configuration 此阶段的边界操作
    mysql.chmod(0o600)
    # 为 configuration 准备 config 场景数据
    config = {
        "format_version": deploy.FORMAT,
        "manager": "systemd",
        "single_host_writers": True,
        "project_dir": str(repo),
        "state_dir": str(tmp_path / "state"),
        "runtime_user": pwd.getpwuid(os.getuid()).pw_name,
        "python": sys.executable,
        "venv": str(tmp_path / "artifacts/venv"),
        "frontend_dist": str(tmp_path / "artifacts/dist"),
        "environment_file": str(environment),
        "mysql_defaults_file": str(mysql),
        "database": "fixture",
    }
    # 调用 deploy.configure_split_layout 完成 configuration 此阶段的边界操作
    deploy.configure_split_layout(config)
    # 为 configuration 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(deploy, "git", lambda *args: b"")
    # 将 config、repo、tmp_path 交还调用方，作为 configuration 的处理结果
    return config, repo, tmp_path / "profile.json"


# 定义函数 load，接收 configuration
def load(configuration):
    # 为 load 准备 (config, repo, path) 场景数据
    config, repo, path = configuration
    # 调用 deploy.atomic_json 完成 load 此阶段的边界操作
    deploy.atomic_json(path, config)
    # 将 deploy.load_config、path、repo 交还调用方，作为 load 的处理结果
    return deploy.load_config(path, repo)


# 验证 valid_private_profile_keeps_paths_and_credentials 场景，使用独立测试输入和断言
def test_valid_private_profile_keeps_paths_and_credentials(configuration):
    # 为 valid_private_profile_keeps_paths_and_credentials 准备 (config, _, _) 场景数据
    config, _, _ = configuration
    # 保存 original 的本次读取快照，后续校验以同一份输入为准
    original = Path(config["environment_file"]).read_bytes()
    # 核对 config、load、configuration 满足 valid_private_profile_keeps_paths_and_credentials 的预期契约
    assert load(configuration)["environment_file"] == config["environment_file"]
    # 核对 original、Path(…).read_bytes、Path、config 满足 valid_private_profile_keeps_paths_and_credentials 的预期契约
    assert Path(config["environment_file"]).read_bytes() == original


# 验证 profile_rejects_unsafe_resource_selection 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "damage",
    [
        "different_checkout",
        "state_inside_repo",
        "artifact_overlap",
        "secret_inside_artifact",
        "relative_path",
        "shared_artifact",
        "unsafe_schema",
        "wildcard_unit",
    ],
)
def test_profile_rejects_unsafe_resource_selection(configuration, damage):
    # 为 profile_rejects_unsafe_resource_selection 准备 (config, repo, _) 场景数据
    config, repo, _ = configuration
    # 依据 damage 区分处理路径，保证 test_profile_rejects_unsafe_resource_selection 只执行适用分支
    if damage == "different_checkout":
        # 为 profile_rejects_unsafe_resource_selection 准备 config['project_dir'] 场景数据
        config["project_dir"] = str(repo.parent / "other")
    # 依据 damage 区分处理路径，保证 test_profile_rejects_unsafe_resource_selection 只执行适用分支
    elif damage == "state_inside_repo":
        # 为 profile_rejects_unsafe_resource_selection 准备 config['state_dir'] 场景数据
        config["state_dir"] = str(repo / "state")
    # 依据 damage 区分处理路径，保证 test_profile_rejects_unsafe_resource_selection 只执行适用分支
    elif damage == "artifact_overlap":
        # 为 profile_rejects_unsafe_resource_selection 准备 config['frontend_dist'] 场景数据
        config["frontend_dist"] = config["venv"] + "/nested"
    # 依据 damage 区分处理路径，保证 test_profile_rejects_unsafe_resource_selection 只执行适用分支
    elif damage == "secret_inside_artifact":
        # 为 profile_rejects_unsafe_resource_selection 准备 config['venv'] 场景数据
        config["venv"] = str(Path(config["environment_file"]).parent)
    # 依据 damage 区分处理路径，保证 test_profile_rejects_unsafe_resource_selection 只执行适用分支
    elif damage == "relative_path":
        # 为 profile_rejects_unsafe_resource_selection 准备 config['venv'] 场景数据
        config["venv"] = "relative/venv"
    # 依据 damage 区分处理路径，保证 test_profile_rejects_unsafe_resource_selection 只执行适用分支
    elif damage == "shared_artifact":
        # 为 profile_rejects_unsafe_resource_selection 准备 config['frontend_dist'] 场景数据
        config["frontend_dist"] = config["venv"]
    # 依据 damage 区分处理路径，保证 test_profile_rejects_unsafe_resource_selection 只执行适用分支
    elif damage == "unsafe_schema":
        # 为 profile_rejects_unsafe_resource_selection 准备 config['database'] 场景数据
        config["database"] = "fixture`; DROP DATABASE other;--"
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 profile_rejects_unsafe_resource_selection 准备 config['api_services'][0] 场景数据
        config["api_services"][0] = "*.service"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 profile_rejects_unsafe_resource_selection 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 load 完成 test_profile_rejects_unsafe_resource_selection 此阶段的边界操作
        load(configuration)
    # 核对 Path(…).exists、Path、config 满足 profile_rejects_unsafe_resource_selection 的预期契约
    assert not Path(config["state_dir"]).exists()


# 验证 profile_checks_real_symlink_target_for_secret_overlap 场景，使用独立测试输入和断言
def test_profile_checks_real_symlink_target_for_secret_overlap(configuration):
    # 为 profile_checks_real_symlink_target_for_secret_overlap 准备 (config, repo, _) 场景数据
    config, repo, _ = configuration
    # 为 profile_checks_real_symlink_target_for_secret_overlap 准备 alias 场景数据
    alias = repo.parent / "artifact-alias"
    # 调用 alias.symlink_to 完成 test_profile_checks_real_symlink_target_for_secret_overlap 此阶段的边界操作
    alias.symlink_to(Path(config["environment_file"]).parent, target_is_directory=True)
    # 为 profile_checks_real_symlink_target_for_secret_overlap 准备 config['venv'] 场景数据
    config["venv"] = str(alias)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 profile_checks_real_symlink_target_for_secret_overlap 通过
    with pytest.raises(deploy.DeploymentError, match="environment"):
        # 调用 load 完成 test_profile_checks_real_symlink_target_for_secret_overlap 此阶段的边界操作
        load(configuration)
    # 核对 alias.is_symlink 满足 profile_checks_real_symlink_target_for_secret_overlap 的预期契约
    assert alias.is_symlink()


# 验证 git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 场景，使用独立测试输入和断言
def test_git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout(tmp_path):
    # 为 git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 准备 repo 场景数据
    repo = tmp_path / "repo"
    # 调用 repo.mkdir 完成 test_git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 此阶段的边界操作
    repo.mkdir()

    # 定义函数 git，封装此处处理步骤
    def git(*args):
        # 将 subprocess.check_output(…).decode(…).strip、subprocess… 交还调用方，作为 git 的处理结果
        return (
            subprocess.check_output(
                ["git", "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args], stderr=subprocess.DEVNULL
            )
            .decode()
            .strip()
        )

    # 调用 git 完成 test_git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 此阶段的边界操作
    git("init", "-b", "main")
    # 为 git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 准备 target 场景数据
    target = repo / "contract.json"
    # 通过 target.write_text 交付 test_git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 的输出，使调用方或后续步骤取得结果
    target.write_text('{"reviewed":true}\n')
    # 调用 git 完成 test_git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 此阶段的边界操作
    git("add", ".")
    # 调用 git 完成 test_git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 此阶段的边界操作
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "reviewed")
    # 为 git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 准备 revision 场景数据
    revision = git("rev-parse", "HEAD")
    # 通过 target.write_text 交付 test_git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 的输出，使调用方或后续步骤取得结果
    target.write_text('{"reviewed":false}\n')
    # 通过 BinOp.write_text 交付 test_git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 的输出，使调用方或后续步骤取得结果
    (repo / "untracked.json").write_text("unreviewed")
    # 核对 deploy.git_file、repo、revision 满足 git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 的预期契约
    assert deploy.git_file(repo, revision, "contract.json") == b'{"reviewed":true}\n'
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 通过
    with pytest.raises(deploy.DeploymentError):
        # 调用 deploy.git_file 完成 test_git_file_reads_fixed_commit_despite_dirty_or_untracked_checkout 此阶段的边界操作
        deploy.git_file(repo, revision, "untracked.json")
