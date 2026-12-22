"""Exercise the copied current-release entry using private profiles and local Git only."""

# 装配 json 依赖，使 test_deploy_entry 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_deploy_entry 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_deploy_entry 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_deploy_entry 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_deploy_entry 使用标准接口完成其职责
import sys

# 装配 pytest 依赖，使 test_deploy_entry 使用标准接口完成其职责
import pytest


# 为 deploy_entry 准备 ENTRY 场景数据
ENTRY = Path(__file__).resolve().parents[3] / "deploy.sh"
# 为 deploy_entry 准备 pytestmark 场景数据
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux deployment entry")


# 定义函数 git，接收 repo
def git(repo: Path, *args: str) -> str:
    # 将 subprocess.check_output(…).strip、subprocess.check_out… 交还调用方，作为 git 的处理结果
    return subprocess.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args],
        stderr=subprocess.DEVNULL,
        text=True,
    ).strip()


# 定义函数 site，接收 tmp_path
@pytest.fixture
def site(tmp_path: Path) -> dict:
    # 为 site 准备 repo 场景数据
    repo = tmp_path / "checkout"
    # 调用 repo.mkdir 完成 site 此阶段的边界操作
    repo.mkdir()
    # 调用 git 完成 site 此阶段的边界操作
    git(repo, "init", "-b", "main")
    # 调用 git 完成 site 此阶段的边界操作
    git(repo, "config", "user.name", "Local deployment test")
    # 调用 git 完成 site 此阶段的边界操作
    git(repo, "config", "user.email", "deploy@example.invalid")
    # 为 site 准备 tools 场景数据
    tools = repo / "ai-quota-platform-fastapi/tools"
    # 调用 tools.mkdir 完成 site 此阶段的边界操作
    tools.mkdir(parents=True)
    # 通过 BinOp.write_text 交付 site 的输出，使调用方或后续步骤取得结果
    (tools / "linux_deploy.py").write_text(
        "import json, sys\nSOURCE = 'old'\nprint(json.dumps({'source': SOURCE, 'args': sys.argv[1:]}))\n"
    )
    # 调用 git 完成 site 此阶段的边界操作
    git(repo, "add", ".")
    # 调用 git 完成 site 此阶段的边界操作
    git(repo, "commit", "-m", "old")
    # 为 site 准备 before 场景数据
    before = git(repo, "rev-parse", "HEAD")
    # 为 site 准备 runner 场景数据
    runner = tools / "linux_deploy.py"
    # 通过 runner.write_text 交付 site 的输出，使调用方或后续步骤取得结果
    runner.write_text(runner.read_text().replace("SOURCE = 'old'", "SOURCE = 'reviewed'"))
    # 调用 git 完成 site 此阶段的边界操作
    git(repo, "commit", "-am", "target")
    # 为 site 准备 target 场景数据
    target = git(repo, "rev-parse", "HEAD")
    # 调用 git 完成 site 此阶段的边界操作
    git(repo, "switch", "--detach", before)
    # 为 site 准备 profile 场景数据
    profile = tmp_path / "private configuration.json"
    # 通过 profile.write_text 交付 site 的输出，使调用方或后续步骤取得结果
    profile.write_text(
        json.dumps(
            {
                "format_version": 1,
                "project_dir": str(repo),
                "state_dir": str(tmp_path / "state"),
                "environment_file": str(tmp_path / "never-read.env"),
                "mysql_defaults_file": str(tmp_path / "mysql.cnf"),
                "database": "beta_app",
                "api_services": ["custom-api.service"],
                "poller_services": ["custom-worker@east.service"],
                "password": "DO-NOT-DISPLAY",
            }
        )
    )
    # 调用 profile.chmod 完成 site 此阶段的边界操作
    profile.chmod(0o600)
    # 为 site 准备 entry 场景数据
    entry = tmp_path / "new-entry.sh"
    # 通过 entry.write_bytes 交付 site 的输出，使调用方或后续步骤取得结果
    entry.write_bytes(ENTRY.read_bytes())
    # 将 repo、profile、entry、target、before 交还调用方，作为 site 的处理结果
    return {"repo": repo, "profile": profile, "entry": entry, "target": target, "before": before}


# 定义函数 run，接收 site
def run(site: dict, *args: str) -> subprocess.CompletedProcess:
    # 将 subprocess.run、str、args、os.environ、sys.executable 交还调用方，作为 run 的处理结果
    return subprocess.run(
        ["bash", str(site["entry"]), *args, "--repo", str(site["repo"])],
        env={**os.environ, "BUSTOKEN_DEPLOY_PYTHON": sys.executable},
        input="",
        text=True,
        capture_output=True,
        check=False,
    )


# 验证 saved_profile_survives_replacing_entry_without_init 场景，使用独立测试输入和断言
def test_saved_profile_survives_replacing_entry_without_init(site: dict) -> None:
    # 保留 result 的实际执行结果，供 saved_profile_survives_replacing_entry_without_init 核对行为
    result = run(site, "set-default", "--config", str(site["profile"]))
    # 核对 result.returncode 满足 saved_profile_survives_replacing_entry_without_init 的预期契约
    assert result.returncode == 0, result.stderr
    # 保存 original 的本次读取快照，后续校验以同一份输入为准
    original = site["profile"].read_bytes()
    # 保留 result 的实际执行结果，供 saved_profile_survives_replacing_entry_without_init 核对行为
    result = run(site, "show-config", "--fetch")
    # 核对 result.returncode 满足 saved_profile_survives_replacing_entry_without_init 的预期契约
    assert result.returncode == 0, result.stderr
    # 恢复 shown 的结构化输入，后续逻辑只处理解析后的数据形状
    shown = json.loads(result.stdout)
    # 核对 shown、str、site 满足 saved_profile_survives_replacing_entry_without_init 的预期契约
    assert shown["configuration"] == str(site["profile"])
    # 核对 shown[索引].endswith、shown 满足 saved_profile_survives_replacing_entry_without_init 的预期契约
    assert shown["environment_file"].endswith("never-read.env")
    # 核对 shown 满足 saved_profile_survives_replacing_entry_without_init 的预期契约
    assert shown["api_services"] == ["custom-api.service"]
    # 核对 result.stdout、result.stderr 满足 saved_profile_survives_replacing_entry_without_init 的预期契约
    assert "DO-NOT-DISPLAY" not in result.stdout + result.stderr
    # 核对 original、site[索引].read_bytes、site 满足 saved_profile_survives_replacing_entry_without_init 的预期契约
    assert site["profile"].read_bytes() == original
    # 核对 git、site 满足 saved_profile_survives_replacing_entry_without_init 的预期契约
    assert git(site["repo"], "rev-parse", "HEAD") == site["before"]


# 验证 explicit_profile_is_one_invocation_only 场景，使用独立测试输入和断言
def test_explicit_profile_is_one_invocation_only(site: dict, tmp_path: Path) -> None:
    # 核对 run(…).returncode、run、site、str 满足 explicit_profile_is_one_invocation_only 的预期契约
    assert run(site, "set-default", "--config", str(site["profile"])).returncode == 0
    # 为 explicit_profile_is_one_invocation_only 准备 second 场景数据
    second = tmp_path / "second.json"
    # 通过 second.write_bytes 交付 test_explicit_profile_is_one_invocation_only 的输出，使调用方或后续步骤取得结果
    second.write_bytes(site["profile"].read_bytes())
    # 调用 second.chmod 完成 test_explicit_profile_is_one_invocation_only 此阶段的边界操作
    second.chmod(0o600)
    # 保留 result 的实际执行结果，供 explicit_profile_is_one_invocation_only 核对行为
    result = run(site, "show-config", "--config", str(second))
    # 核对 result.returncode 满足 explicit_profile_is_one_invocation_only 的预期契约
    assert result.returncode == 0, result.stderr
    # 核对 str、second、json.loads、result.stdout 满足 explicit_profile_is_one_invocation_only 的预期契约
    assert json.loads(result.stdout)["configuration"] == str(second)
    # 核对 git、str、site 满足 explicit_profile_is_one_invocation_only 的预期契约
    assert git(site["repo"], "config", "--local", "--get", "bustoken.deployConfig") == str(site["profile"])


# 验证 normal_runner_is_loaded_from_reviewed_fixed_commit 场景，使用独立测试输入和断言
def test_normal_runner_is_loaded_from_reviewed_fixed_commit(site: dict) -> None:
    # 核对 run(…).returncode、run、site、str 满足 normal_runner_is_loaded_from_reviewed_fixed_commit 的预期契约
    assert run(site, "set-default", "--config", str(site["profile"])).returncode == 0
    # 保留 result 的实际执行结果，供 normal_runner_is_loaded_from_reviewed_fixed_commit 核对行为
    result = run(site, "plan", "--mode", "upgrade", "--ref", site["target"])
    # 核对 result.returncode 满足 normal_runner_is_loaded_from_reviewed_fixed_commit 的预期契约
    assert result.returncode == 0, result.stderr
    # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
    payload = json.loads(result.stdout)
    # 核对 payload 满足 normal_runner_is_loaded_from_reviewed_fixed_commit 的预期契约
    assert payload["source"] == "reviewed"
    # 为 normal_runner_is_loaded_from_reviewed_fixed_commit 准备 args 场景数据
    args = payload["args"]
    # 核对 args、site、args.index 满足 normal_runner_is_loaded_from_reviewed_fixed_commit 的预期契约
    assert args[args.index("--runner-ref") + 1] == site["target"]
    # 核对 args、str、site、args.index 满足 normal_runner_is_loaded_from_reviewed_fixed_commit 的预期契约
    assert args[args.index("--config") + 1] == str(site["profile"])
    # 核对 args、args.index 满足 normal_runner_is_loaded_from_reviewed_fixed_commit 的预期契约
    assert args[args.index("--mode") + 1] == "upgrade"
    # 核对 args 满足 normal_runner_is_loaded_from_reviewed_fixed_commit 的预期契约
    assert "--reset-database" not in args and "--reset-redis-db" not in args
    # 核对 git、site 满足 normal_runner_is_loaded_from_reviewed_fixed_commit 的预期契约
    assert git(site["repo"], "rev-parse", "HEAD") == site["before"]
    # 核对 git、site 满足 normal_runner_is_loaded_from_reviewed_fixed_commit 的预期契约
    assert git(site["repo"], "status", "--porcelain") == ""


# 验证 retired_operations_refuse_before_config_or_fetch 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "args",
    [
        ["apply", "--mode", "rebuild"],
        ["rollback"],
        ["resume"],
        ["adopt"],
        ["repair-layout"],
    ],
)
def test_retired_operations_refuse_before_config_or_fetch(site: dict, args: list[str]) -> None:
    # 保留 result 的实际执行结果，供 retired_operations_refuse_before_config_or_fetch 核对行为
    result = run(site, *args, "--fetch", "--lang", "en")
    # 核对 result.returncode 满足 retired_operations_refuse_before_config_or_fetch 的预期契约
    assert result.returncode != 0
    # 核对 any、word、result.stderr 满足 retired_operations_refuse_before_config_or_fetch 的预期契约
    assert any(word in result.stderr for word in ("Unsupported action", "forbidden"))
    # 核对 result.stderr 满足 retired_operations_refuse_before_config_or_fetch 的预期契约
    assert "Git operation failed" not in result.stderr
    # 核对 git、site 满足 retired_operations_refuse_before_config_or_fetch 的预期契约
    assert git(site["repo"], "status", "--porcelain") == ""


# 验证 unsafe_or_foreign_profiles_do_not_fall_back 场景，使用独立测试输入和断言
def test_unsafe_or_foreign_profiles_do_not_fall_back(site: dict) -> None:
    # 核对 run(…).returncode、run、site、str 满足 unsafe_or_foreign_profiles_do_not_fall_back 的预期契约
    assert run(site, "set-default", "--config", str(site["profile"])).returncode == 0
    # 调用 site[索引].chmod 完成 test_unsafe_or_foreign_profiles_do_not_fall_back 此阶段的边界操作
    site["profile"].chmod(0o644)
    # 保留 result 的实际执行结果，供 unsafe_or_foreign_profiles_do_not_fall_back 核对行为
    result = run(site, "show-config")
    # 核对 result.returncode 满足 unsafe_or_foreign_profiles_do_not_fall_back 的预期契约
    assert result.returncode != 0
    # 核对 result.stdout、result.stderr 满足 unsafe_or_foreign_profiles_do_not_fall_back 的预期契约
    assert "DO-NOT-DISPLAY" not in result.stdout + result.stderr
    # 调用 site[索引].chmod 完成 test_unsafe_or_foreign_profiles_do_not_fall_back 此阶段的边界操作
    site["profile"].chmod(0o600)
    # 恢复 profile 的结构化输入，后续逻辑只处理解析后的数据形状
    profile = json.loads(site["profile"].read_text())
    # 为 unsafe_or_foreign_profiles_do_not_fall_back 准备 profile['project_dir'] 场景数据
    profile["project_dir"] = str(site["repo"].parent)
    # 通过 site[索引].write_text 交付 test_unsafe_or_foreign_profiles_do_not_fall_back 的输出，使调用方或后续步骤取得结果
    site["profile"].write_text(json.dumps(profile))
    # 保留 result 的实际执行结果，供 unsafe_or_foreign_profiles_do_not_fall_back 核对行为
    result = run(site, "show-config")
    # 核对 result.returncode 满足 unsafe_or_foreign_profiles_do_not_fall_back 的预期契约
    assert result.returncode != 0
    # 核对 result.stdout、result.stderr 满足 unsafe_or_foreign_profiles_do_not_fall_back 的预期契约
    assert "DO-NOT-DISPLAY" not in result.stdout + result.stderr


# 验证 missing_explicit_profile_never_uses_saved_profile 场景，使用独立测试输入和断言
def test_missing_explicit_profile_never_uses_saved_profile(site: dict) -> None:
    # 核对 run(…).returncode、run、site、str 满足 missing_explicit_profile_never_uses_saved_profile 的预期契约
    assert run(site, "set-default", "--config", str(site["profile"])).returncode == 0
    # 保留 result 的实际执行结果，供 missing_explicit_profile_never_uses_saved_profile 核对行为
    result = run(site, "show-config", "--config", str(site["profile"].with_name("missing.json")))
    # 核对 result.returncode 满足 missing_explicit_profile_never_uses_saved_profile 的预期契约
    assert result.returncode != 0
    # 核对 result.stdout 满足 missing_explicit_profile_never_uses_saved_profile 的预期契约
    assert result.stdout == ""


# 验证 normal_entry_rejects_every_destructive_selector_before_fetch 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "args",
    [
        ["apply", "--mode", "rebuild"],
        ["plan", "--reset-database", "beta_app"],
        ["apply", "--reset-redis-db", "7"],
    ],
)
def test_normal_entry_rejects_every_destructive_selector_before_fetch(site, args):
    # 保留 result 的实际执行结果，供 normal_entry_rejects_every_destructive_selector_before_fetch 核对行为
    result = run(site, *args, "--fetch", "--lang", "en")
    # 核对 result.returncode 满足 normal_entry_rejects_every_destructive_selector_before_fetch 的预期契约
    assert result.returncode != 0
    # 核对 result.stderr 满足 normal_entry_rejects_every_destructive_selector_before_fetch 的预期契约
    assert "Git operation failed" not in result.stderr
    # 核对 git、site 满足 normal_entry_rejects_every_destructive_selector_before_fetch 的预期契约
    assert git(site["repo"], "rev-parse", "HEAD") == site["before"]
    # 核对 git、site 满足 normal_entry_rejects_every_destructive_selector_before_fetch 的预期契约
    assert git(site["repo"], "status", "--porcelain") == ""


# 验证 default_apply_forwards_normal_upgrade_without_reset_flags 场景，使用独立测试输入和断言
def test_default_apply_forwards_normal_upgrade_without_reset_flags(site):
    # 保留 result 的实际执行结果，供 default_apply_forwards_normal_upgrade_without_reset_flags 核对行为
    result = run(site, "apply", "--config", str(site["profile"]), "--ref", site["target"])
    # 核对 result.returncode 满足 default_apply_forwards_normal_upgrade_without_reset_flags 的预期契约
    assert result.returncode == 0, result.stderr
    # 为 default_apply_forwards_normal_upgrade_without_reset_flags 准备 args 场景数据
    args = json.loads(result.stdout)["args"]
    assert "--mode" not in args  # The normal runner owns the documented upgrade default.
    # 核对 any、arg.startswith、args 满足 default_apply_forwards_normal_upgrade_without_reset_flags 的预期契约
    assert not any(arg.startswith("--reset") for arg in args)


# 验证 current_verification_uses_pinned_runner_without_publishing_checkout 场景，使用独立测试输入和断言
@pytest.mark.parametrize("record", [False, True])
def test_current_verification_uses_pinned_runner_without_publishing_checkout(site, record):
    # 保存 original 的本次读取快照，后续校验以同一份输入为准
    original = site["profile"].read_bytes()
    # 保留 result 的实际执行结果，供 current_verification_uses_pinned_runner_without_publishing_checkout 核对行为
    result = run(site, "verify-current", "--config", str(site["profile"]), "--ref", site["target"],
                 *(["--record"] if record else []))
    # 核对 result.returncode 满足 current_verification_uses_pinned_runner_without_publishing_checkout 的预期契约
    assert result.returncode == 0, result.stderr
    # 为 current_verification_uses_pinned_runner_without_publishing_checkout 准备 args 场景数据
    args = json.loads(result.stdout)["args"]
    # 核对 args 满足 current_verification_uses_pinned_runner_without_publishing_checkout 的预期契约
    assert args[0] == "verify-current"
    # 核对 record、args 满足 current_verification_uses_pinned_runner_without_publishing_checkout 的预期契约
    assert ("--record" in args) is record
    # 核对 args、site、args.index 满足 current_verification_uses_pinned_runner_without_publishing_checkout 的预期契约
    assert args[args.index("--runner-ref") + 1] == site["target"]
    # 核对 any、arg.startswith、args 满足 current_verification_uses_pinned_runner_without_publishing_checkout 的预期契约
    assert not any(arg.startswith("--reset") for arg in args)
    # 核对 original、site[索引].read_bytes、site 满足 current_verification_uses_pinned_runner_without_publishing_checkout 的预期契约
    assert site["profile"].read_bytes() == original
    # 核对 git、site 满足 current_verification_uses_pinned_runner_without_publishing_checkout 的预期契约
    assert git(site["repo"], "rev-parse", "HEAD") == site["before"]


# 验证 normal_entry_forwards_exact_failed_run_for_reviewed_publication_retry 场景，使用独立测试输入和断言
@pytest.mark.parametrize("action", ["plan", "apply"])
def test_normal_entry_forwards_exact_failed_run_for_reviewed_publication_retry(site, action):
    # 为 normal_entry_forwards_exact_failed_run_for_reviewed_publication_retry 准备 identifier 场景数据
    identifier = "20261024T010101Z-123456789abc"
    # 保留 result 的实际执行结果，供 normal_entry_forwards_exact_failed_run_for_reviewed_publication_retry 核对行为
    result = run(site, action, "--config", str(site["profile"]), "--ref", site["target"], "--retry-run", identifier)
    # 核对 result.returncode 满足 normal_entry_forwards_exact_failed_run_for_reviewed_publication_retry 的预期契约
    assert result.returncode == 0, result.stderr
    # 为 normal_entry_forwards_exact_failed_run_for_reviewed_publication_retry 准备 args 场景数据
    args = json.loads(result.stdout)["args"]
    # 核对 identifier、args、args.index 满足 normal_entry_forwards_exact_failed_run_for_reviewed_publication_retry 的预期契约
    assert args[args.index("--retry-run") + 1] == identifier
    # 核对 args、site、args.index 满足 normal_entry_forwards_exact_failed_run_for_reviewed_publication_retry 的预期契约
    assert args[args.index("--runner-ref") + 1] == site["target"]
    # 核对 any、arg.startswith、args 满足 normal_entry_forwards_exact_failed_run_for_reviewed_publication_retry 的预期契约
    assert not any(arg.startswith("--reset") for arg in args)
    # 核对 git、site 满足 normal_entry_forwards_exact_failed_run_for_reviewed_publication_retry 的预期契约
    assert git(site["repo"], "rev-parse", "HEAD") == site["before"]
