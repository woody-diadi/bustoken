"""Real isolated filesystem checks for destructive, secret-preserving application cleanup."""

# 装配 hashlib 依赖，使 test_linux_deploy_cleanup 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_linux_deploy_cleanup 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_linux_deploy_cleanup 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_linux_deploy_cleanup 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_linux_deploy_cleanup 使用标准接口完成其职责
import pytest

# 复用真实实现 tools.beta_reset_cleanup，避免在本模块复制其规则
from tools.beta_reset_cleanup import CleanupError, execute_cleanup, plan_cleanup, refresh_cleanup


# 定义函数 put，接收 path, contents
def put(path: Path, contents: str = "fixture") -> Path:
    # 调用 path.parent.mkdir 完成 put 此阶段的边界操作
    path.parent.mkdir(parents=True, exist_ok=True)
    # 通过 path.write_text 交付 put 的输出，使调用方或后续步骤取得结果
    path.write_text(contents)
    # 将 path 交还调用方，作为 put 的处理结果
    return path


# 定义函数 identity，接收 path
def identity(path: Path):
    # 为 identity 准备 value 场景数据
    value = path.lstat()
    # 将 value.st_dev、value.st_ino、value.st_mode、value.st_uid、… 交还调用方，作为 identity 的处理结果
    return value.st_dev, value.st_ino, value.st_mode, value.st_uid, value.st_gid


# 验证 cleans_logs_artifacts_and_preserves_root_and_secret_files 场景，使用独立测试输入和断言
def test_cleans_logs_artifacts_and_preserves_root_and_secret_files(tmp_path):
    # 为 cleans_logs_artifacts_and_preserves_root_and_secret_files 准备 root 场景数据
    root = tmp_path / "application"
    # 为 cleans_logs_artifacts_and_preserves_root_and_secret_files 准备 secret 场景数据
    secret = "never emit or back up this synthetic secret"
    # 为 cleans_logs_artifacts_and_preserves_root_and_secret_files 准备 names 场景数据
    names = [
        ".env", ".env.local", ".env.production", "frontend/.env.production.local",
        "server.pem", "private.key", "public.crt", "cert.cer", "identity.p12", "identity.pfx",
        "identity.jks", "trust.keystore", "local-keyring.json", "id_ed25519", "license.key",
        "demo.license.json", "var/secrets/token", "keys/extensionless", "certs/ca", ".ssh/id_rsa",
        ".git/config",
    ]
    # 逐轮处理 names，使 test_cleans_logs_artifacts_and_preserves_root_and_secret_files 按声明的范围推进
    for name in names:
        # 调用 put 完成 test_cleans_logs_artifacts_and_preserves_root_and_secret_files 此阶段的边界操作
        put(root / name, secret)
    # 调用 put 完成 test_cleans_logs_artifacts_and_preserves_root_and_secret_files 此阶段的边界操作
    put(root / "logs/old.log")
    # 调用 put 完成 test_cleans_logs_artifacts_and_preserves_root_and_secret_files 此阶段的边界操作
    put(root / "dist/assets/old.js")
    # 调用 put 完成 test_cleans_logs_artifacts_and_preserves_root_and_secret_files 此阶段的边界操作
    put(root / "var/cache/old.json")
    # 调用 put 完成 test_cleans_logs_artifacts_and_preserves_root_and_secret_files 此阶段的边界操作
    put(root / ".env.example")
    # 调用 root.chmod 完成 test_cleans_logs_artifacts_and_preserves_root_and_secret_files 此阶段的边界操作
    root.chmod(0o700)
    # 为 cleans_logs_artifacts_and_preserves_root_and_secret_files 准备 before 场景数据
    before = identity(root)
    # 为 cleans_logs_artifacts_and_preserves_root_and_secret_files 准备 plan 场景数据
    plan = plan_cleanup([root], [])
    # 核对 secret、json.dumps、plan 满足 cleans_logs_artifacts_and_preserves_root_and_secret_files 的预期契约
    assert secret not in json.dumps(plan)
    # 调用 execute_cleanup 完成 test_cleans_logs_artifacts_and_preserves_root_and_secret_files 此阶段的边界操作
    execute_cleanup(json.loads(json.dumps(plan)))
    # 核对 before、identity、root 满足 cleans_logs_artifacts_and_preserves_root_and_secret_files 的预期契约
    assert identity(root) == before
    # 核对 all、secret、name、names、BinOp.read_text 满足 cleans_logs_artifacts_and_preserves_root_and_secret_files 的预期契约
    assert all((root / name).read_text() == secret for name in names)
    # 核对 any、BinOp.exists、name、root 满足 cleans_logs_artifacts_and_preserves_root_and_secret_files 的预期契约
    assert not any((root / name).exists() for name in ("logs", "dist", "var/cache", ".env.example"))


# 验证 nested_roots_are_deduplicated_but_keep_each_original_directory 场景，使用独立测试输入和断言
def test_nested_roots_are_deduplicated_but_keep_each_original_directory(tmp_path):
    # 为 nested_roots_are_deduplicated_but_keep_each_original_directory 准备 root 场景数据
    root = tmp_path / "app"
    # 为 nested_roots_are_deduplicated_but_keep_each_original_directory 准备 nested 场景数据
    nested = root / "runtime/logs"
    # 调用 put 完成 test_nested_roots_are_deduplicated_but_keep_each_original_directory 此阶段的边界操作
    put(nested / "old.log")
    # 调用 put 完成 test_nested_roots_are_deduplicated_but_keep_each_original_directory 此阶段的边界操作
    put(root / "old.cache")
    # 为 nested_roots_are_deduplicated_but_keep_each_original_directory 准备 before 场景数据
    before = identity(root), identity(nested)
    # 为 nested_roots_are_deduplicated_but_keep_each_original_directory 准备 plan 场景数据
    plan = plan_cleanup([root, nested, root], [])
    # 核对 plan、str、root 满足 nested_roots_are_deduplicated_but_keep_each_original_directory 的预期契约
    assert plan["scan_roots"] == [str(root)]
    # 调用 execute_cleanup 完成 test_nested_roots_are_deduplicated_but_keep_each_original_directory 此阶段的边界操作
    execute_cleanup(plan)
    # 核对 before、identity、root、nested 满足 nested_roots_are_deduplicated_but_keep_each_original_directory 的预期契约
    assert (identity(root), identity(nested)) == before
    # 核对 list、nested.iterdir 满足 nested_roots_are_deduplicated_but_keep_each_original_directory 的预期契约
    assert list(nested.iterdir()) == []


# 验证 explicit_extensionless_secret_and_protected_subtree_survive 场景，使用独立测试输入和断言
def test_explicit_extensionless_secret_and_protected_subtree_survive(tmp_path):
    # 为 explicit_extensionless_secret_and_protected_subtree_survive 准备 root 场景数据
    root = tmp_path / "app"
    # 为 explicit_extensionless_secret_and_protected_subtree_survive 准备 secret 场景数据
    secret = put(root / "configuration/opaque", "private")
    # 为 explicit_extensionless_secret_and_protected_subtree_survive 准备 subtree 场景数据
    subtree = root / "private-config"
    # 调用 put 完成 test_explicit_extensionless_secret_and_protected_subtree_survive 此阶段的边界操作
    put(subtree / "arbitrary.json", "private")
    # 调用 put 完成 test_explicit_extensionless_secret_and_protected_subtree_survive 此阶段的边界操作
    put(root / "configuration/old.log")
    # 为 explicit_extensionless_secret_and_protected_subtree_survive 准备 plan 场景数据
    plan = plan_cleanup([root], [secret, subtree])
    # 调用 execute_cleanup 完成 test_explicit_extensionless_secret_and_protected_subtree_survive 此阶段的边界操作
    execute_cleanup(plan)
    # 核对 secret.read_text 满足 explicit_extensionless_secret_and_protected_subtree_survive 的预期契约
    assert secret.read_text() == "private"
    # 核对 BinOp.exists、subtree 满足 explicit_extensionless_secret_and_protected_subtree_survive 的预期契约
    assert (subtree / "arbitrary.json").exists()
    # 核对 BinOp.exists、root 满足 explicit_extensionless_secret_and_protected_subtree_survive 的预期契约
    assert not (root / "configuration/old.log").exists()


# 验证 git_worktree_pointer_file_is_preserved_without_reading_it 场景，使用独立测试输入和断言
def test_git_worktree_pointer_file_is_preserved_without_reading_it(tmp_path, monkeypatch):
    # 为 git_worktree_pointer_file_is_preserved_without_reading_it 准备 root 场景数据
    root = tmp_path / "worktree"
    # 为 git_worktree_pointer_file_is_preserved_without_reading_it 准备 marker 场景数据
    marker = put(root / ".git", "gitdir: /unrelated/git-metadata")
    # 调用 put 完成 test_git_worktree_pointer_file_is_preserved_without_reading_it 此阶段的边界操作
    put(root / "old.log")
    # 为 git_worktree_pointer_file_is_preserved_without_reading_it 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(Path, "read_text", lambda *a, **kw: pytest.fail("must not inspect file contents"))
    # 为 git_worktree_pointer_file_is_preserved_without_reading_it 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(Path, "read_bytes", lambda *a, **kw: pytest.fail("must not inspect file contents"))
    # 调用 execute_cleanup 完成 test_git_worktree_pointer_file_is_preserved_without_reading_it 此阶段的边界操作
    execute_cleanup(plan_cleanup([root], []))
    # 核对 marker.is_file 满足 git_worktree_pointer_file_is_preserved_without_reading_it 的预期契约
    assert marker.is_file()


# 验证 removable_symlink_does_not_touch_external_directory 场景，使用独立测试输入和断言
def test_removable_symlink_does_not_touch_external_directory(tmp_path):
    # 为 removable_symlink_does_not_touch_external_directory 准备 root 场景数据
    root = tmp_path / "app"
    # 调用 root.mkdir 完成 test_removable_symlink_does_not_touch_external_directory 此阶段的边界操作
    root.mkdir()
    # 为 removable_symlink_does_not_touch_external_directory 准备 external 场景数据
    external = put(tmp_path / "outside/data.log")
    # 调用 BinOp.symlink_to 完成 test_removable_symlink_does_not_touch_external_directory 此阶段的边界操作
    (root / "external-cache").symlink_to(external.parent, target_is_directory=True)
    # 调用 execute_cleanup 完成 test_removable_symlink_does_not_touch_external_directory 此阶段的边界操作
    execute_cleanup(plan_cleanup([root], []))
    # 核对 external.exists 满足 removable_symlink_does_not_touch_external_directory 的预期契约
    assert external.exists()
    # 核对 BinOp.is_symlink、root 满足 removable_symlink_does_not_touch_external_directory 的预期契约
    assert not (root / "external-cache").is_symlink()


# 验证 protected_symlink_preserves_target_within_another_cleanup_root 场景，使用独立测试输入和断言
def test_protected_symlink_preserves_target_within_another_cleanup_root(tmp_path):
    # 为 protected_symlink_preserves_target_within_another_cleanup_root 准备 (app, data) 场景数据
    app, data = tmp_path / "app", tmp_path / "data"
    # 调用 app.mkdir 完成 test_protected_symlink_preserves_target_within_another_cleanup_root 此阶段的边界操作
    app.mkdir()
    # 为 protected_symlink_preserves_target_within_another_cleanup_root 准备 target 场景数据
    target = put(data / "private/opaque", "private")
    # 为 protected_symlink_preserves_target_within_another_cleanup_root 准备 link 场景数据
    link = app / "private.key"
    # 调用 link.symlink_to 完成 test_protected_symlink_preserves_target_within_another_cleanup_root 此阶段的边界操作
    link.symlink_to(target)
    # 调用 put 完成 test_protected_symlink_preserves_target_within_another_cleanup_root 此阶段的边界操作
    put(data / "private/old.log")
    # 调用 put 完成 test_protected_symlink_preserves_target_within_another_cleanup_root 此阶段的边界操作
    put(app / "old.log")
    # 调用 execute_cleanup 完成 test_protected_symlink_preserves_target_within_another_cleanup_root 此阶段的边界操作
    execute_cleanup(plan_cleanup([app, data], []))
    # 核对 link.is_symlink、target.read_text 满足 protected_symlink_preserves_target_within_another_cleanup_root 的预期契约
    assert link.is_symlink() and target.read_text() == "private"
    # 核对 BinOp.exists、data 满足 protected_symlink_preserves_target_within_another_cleanup_root 的预期契约
    assert not (data / "private/old.log").exists()


# 验证 explicit_link_root_preserves_link_and_target_directory_identity 场景，使用独立测试输入和断言
def test_explicit_link_root_preserves_link_and_target_directory_identity(tmp_path):
    # 为 explicit_link_root_preserves_link_and_target_directory_identity 准备 app 场景数据
    app = tmp_path / "app"
    # 调用 app.mkdir 完成 test_explicit_link_root_preserves_link_and_target_directory_identity 此阶段的边界操作
    app.mkdir()
    # 为 explicit_link_root_preserves_link_and_target_directory_identity 准备 target 场景数据
    target = tmp_path / "artifact-store"
    # 调用 put 完成 test_explicit_link_root_preserves_link_and_target_directory_identity 此阶段的边界操作
    put(target / "old.js")
    # 为 explicit_link_root_preserves_link_and_target_directory_identity 准备 link 场景数据
    link = app / "dist"
    # 调用 link.symlink_to 完成 test_explicit_link_root_preserves_link_and_target_directory_identity 此阶段的边界操作
    link.symlink_to(target, target_is_directory=True)
    # 为 explicit_link_root_preserves_link_and_target_directory_identity 准备 before 场景数据
    before = identity(app), identity(link), identity(target)
    # 调用 execute_cleanup 完成 test_explicit_link_root_preserves_link_and_target_directory_identity 此阶段的边界操作
    execute_cleanup(plan_cleanup([app, link], []))
    # 核对 before、identity、app、link、target 满足 explicit_link_root_preserves_link_and_target_directory_identity 的预期契约
    assert (identity(app), identity(link), identity(target)) == before
    # 核对 list、target.iterdir 满足 explicit_link_root_preserves_link_and_target_directory_identity 的预期契约
    assert list(target.iterdir()) == []


# 验证 filesystem_drift_is_rejected_before_any_removal 场景，使用独立测试输入和断言
@pytest.mark.parametrize("change", ["file", "new_file", "directory", "root", "root_link", "ancestor_link"])
def test_filesystem_drift_is_rejected_before_any_removal(tmp_path, change):
    # 保留 actual 的实际执行结果，供 filesystem_drift_is_rejected_before_any_removal 核对行为
    actual = tmp_path / "actual"
    # 为 filesystem_drift_is_rejected_before_any_removal 准备 marker 场景数据
    marker = put(actual / "a-first.log")
    # 为 filesystem_drift_is_rejected_before_any_removal 准备 file 场景数据
    file = put(actual / "z-tree/old.log")
    # 为 filesystem_drift_is_rejected_before_any_removal 准备 alias 场景数据
    alias = tmp_path / "alias"
    # 调用 alias.symlink_to 完成 test_filesystem_drift_is_rejected_before_any_removal 此阶段的边界操作
    alias.symlink_to(actual, target_is_directory=True)
    # 为 filesystem_drift_is_rejected_before_any_removal 准备 root 场景数据
    root = alias if change == "root_link" else alias / "z-tree" if change == "ancestor_link" else actual
    # 为 filesystem_drift_is_rejected_before_any_removal 准备 plan 场景数据
    plan = plan_cleanup([root], [])
    # 依据 change 区分处理路径，保证 test_filesystem_drift_is_rejected_before_any_removal 只执行适用分支
    if change == "file":
        # 通过 file.write_text 交付 test_filesystem_drift_is_rejected_before_any_removal 的输出，使调用方或后续步骤取得结果
        file.write_text("changed")
    # 依据 change 区分处理路径，保证 test_filesystem_drift_is_rejected_before_any_removal 只执行适用分支
    elif change == "new_file":
        # 调用 put 完成 test_filesystem_drift_is_rejected_before_any_removal 此阶段的边界操作
        put(actual / "new.log")
    # 依据 change 区分处理路径，保证 test_filesystem_drift_is_rejected_before_any_removal 只执行适用分支
    elif change == "directory":
        # 调用 BinOp.rename 完成 test_filesystem_drift_is_rejected_before_any_removal 此阶段的边界操作
        (actual / "z-tree").rename(actual / "moved")
        # 调用 BinOp.mkdir 完成 test_filesystem_drift_is_rejected_before_any_removal 此阶段的边界操作
        (actual / "z-tree").mkdir()
    # 依据 change 区分处理路径，保证 test_filesystem_drift_is_rejected_before_any_removal 只执行适用分支
    elif change == "root":
        # 调用 actual.rename 完成 test_filesystem_drift_is_rejected_before_any_removal 此阶段的边界操作
        actual.rename(tmp_path / "moved-root")
        # 调用 actual.mkdir 完成 test_filesystem_drift_is_rejected_before_any_removal 此阶段的边界操作
        actual.mkdir()
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 filesystem_drift_is_rejected_before_any_removal 准备 other 场景数据
        other = tmp_path / "other"
        # 调用 BinOp.mkdir 完成 test_filesystem_drift_is_rejected_before_any_removal 此阶段的边界操作
        (other / "z-tree").mkdir(parents=True)
        # 调用 alias.unlink 完成 test_filesystem_drift_is_rejected_before_any_removal 此阶段的边界操作
        alias.unlink()
        # 调用 alias.symlink_to 完成 test_filesystem_drift_is_rejected_before_any_removal 此阶段的边界操作
        alias.symlink_to(other, target_is_directory=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 filesystem_drift_is_rejected_before_any_removal 通过
    with pytest.raises(CleanupError):
        # 调用 execute_cleanup 完成 test_filesystem_drift_is_rejected_before_any_removal 此阶段的边界操作
        execute_cleanup(plan)
    # 核对 change、marker.exists、BinOp.exists、tmp_path 满足 filesystem_drift_is_rejected_before_any_removal 的预期契约
    assert marker.exists() if change != "root" else (tmp_path / "moved-root/a-first.log").exists()


# 验证 protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 场景，使用独立测试输入和断言
def test_protected_ancestor_symlink_cannot_retarget_between_plan_and_execute(tmp_path):
    # 为 protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 准备 root 场景数据
    root = tmp_path / "app"
    # 为 protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 准备 first 场景数据
    first = put(root / "first/token", "first")
    # 为 protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 准备 second 场景数据
    second = put(root / "second/token", "second")
    # 为 protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 准备 alias 场景数据
    alias = tmp_path / "private-alias"
    # 调用 alias.symlink_to 完成 test_protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 此阶段的边界操作
    alias.symlink_to(first.parent, target_is_directory=True)
    # 为 protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 准备 plan 场景数据
    plan = plan_cleanup([root], [alias / "token"])
    # 调用 alias.unlink 完成 test_protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 此阶段的边界操作
    alias.unlink()
    # 调用 alias.symlink_to 完成 test_protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 此阶段的边界操作
    alias.symlink_to(second.parent, target_is_directory=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 通过
    with pytest.raises(CleanupError, match="identity changed"):
        # 调用 execute_cleanup 完成 test_protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 此阶段的边界操作
        execute_cleanup(plan)
    # 核对 first.exists、second.exists 满足 protected_ancestor_symlink_cannot_retarget_between_plan_and_execute 的预期契约
    assert first.exists() and second.exists()


# 验证 future_journal_and_in_place_environment_update_are_allowed 场景，使用独立测试输入和断言
def test_future_journal_and_in_place_environment_update_are_allowed(tmp_path):
    # 为 future_journal_and_in_place_environment_update_are_allowed 准备 root 场景数据
    root = tmp_path / "app"
    # 为 future_journal_and_in_place_environment_update_are_allowed 准备 env 场景数据
    env = put(root / ".env", "SYNTHETIC_KEY=unchanged\n")
    # 调用 put 完成 test_future_journal_and_in_place_environment_update_are_allowed 此阶段的边界操作
    put(root / "logs/old.log")
    # 为 future_journal_and_in_place_environment_update_are_allowed 准备 journal 场景数据
    journal = root / "logs/new-run/journal.json"
    # 为 future_journal_and_in_place_environment_update_are_allowed 准备 plan 场景数据
    plan = plan_cleanup([root], [env, journal])
    # 为 future_journal_and_in_place_environment_update_are_allowed 准备 before 场景数据
    before = identity(env)
    # 把资源使用限定在 env.open('a') 内，退出时交还上下文管理器收尾
    with env.open("a") as output:
        # 通过 output.write 交付 test_future_journal_and_in_place_environment_update_are_allowed 的输出，使调用方或后续步骤取得结果
        output.write("AUTH_TOKEN_NOT_BEFORE=123\n")
    # 调用 put 完成 test_future_journal_and_in_place_environment_update_are_allowed 此阶段的边界操作
    put(journal, "new journal")
    # 调用 execute_cleanup 完成 test_future_journal_and_in_place_environment_update_are_allowed 此阶段的边界操作
    execute_cleanup(plan)
    # 核对 before、identity、env 满足 future_journal_and_in_place_environment_update_are_allowed 的预期契约
    assert identity(env) == before
    # 核对 env.read_text 满足 future_journal_and_in_place_environment_update_are_allowed 的预期契约
    assert "SYNTHETIC_KEY=unchanged" in env.read_text()
    # 核对 journal.read_text 满足 future_journal_and_in_place_environment_update_are_allowed 的预期契约
    assert journal.read_text() == "new journal"
    # 核对 BinOp.exists、root 满足 future_journal_and_in_place_environment_update_are_allowed 的预期契约
    assert not (root / "logs/old.log").exists()


# 验证 shared_and_system_roots_are_rejected 场景，使用独立测试输入和断言
@pytest.mark.parametrize("root", ["/", "/etc", "/var", "/var/log", "/var/lib", "/tmp", "/home", "/workspace", "/var/log/journal", "/run/log/journal/session"])
def test_shared_and_system_roots_are_rejected(root):
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 shared_and_system_roots_are_rejected 通过
    with pytest.raises(CleanupError, match="Refusing"):
        # 调用 plan_cleanup 完成 test_shared_and_system_roots_are_rejected 此阶段的边界操作
        plan_cleanup([Path(root)], [])


# 验证 alias_to_shared_parent_is_rejected 场景，使用独立测试输入和断言
def test_alias_to_shared_parent_is_rejected(tmp_path):
    # 为 alias_to_shared_parent_is_rejected 准备 alias 场景数据
    alias = tmp_path / "cache"
    # 调用 alias.symlink_to 完成 test_alias_to_shared_parent_is_rejected 此阶段的边界操作
    alias.symlink_to("/var/log", target_is_directory=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 alias_to_shared_parent_is_rejected 通过
    with pytest.raises(CleanupError, match="shared/system"):
        # 调用 plan_cleanup 完成 test_alias_to_shared_parent_is_rejected 此阶段的边界操作
        plan_cleanup([alias], [])


# 验证 unrelated_aliases_to_overlapping_roots_are_ambiguous 场景，使用独立测试输入和断言
def test_unrelated_aliases_to_overlapping_roots_are_ambiguous(tmp_path):
    # 为 unrelated_aliases_to_overlapping_roots_are_ambiguous 准备 root 场景数据
    root = tmp_path / "app"
    # 调用 put 完成 test_unrelated_aliases_to_overlapping_roots_are_ambiguous 此阶段的边界操作
    put(root / "logs/old.log")
    # 为 unrelated_aliases_to_overlapping_roots_are_ambiguous 准备 alias 场景数据
    alias = tmp_path / "other-root"
    # 调用 alias.symlink_to 完成 test_unrelated_aliases_to_overlapping_roots_are_ambiguous 此阶段的边界操作
    alias.symlink_to(root / "logs", target_is_directory=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unrelated_aliases_to_overlapping_roots_are_ambiguous 通过
    with pytest.raises(CleanupError, match="Ambiguous"):
        # 调用 plan_cleanup 完成 test_unrelated_aliases_to_overlapping_roots_are_ambiguous 此阶段的边界操作
        plan_cleanup([root, alias], [])


# 验证 missing_root_is_recorded_and_not_created 场景，使用独立测试输入和断言
def test_missing_root_is_recorded_and_not_created(tmp_path):
    # 为 missing_root_is_recorded_and_not_created 准备 missing 场景数据
    missing = tmp_path / "app/missing"
    # 为 missing_root_is_recorded_and_not_created 准备 plan 场景数据
    plan = plan_cleanup([missing], [])
    # 核对 plan、str、missing 满足 missing_root_is_recorded_and_not_created 的预期契约
    assert plan["roots"] == [{"path": str(missing), "resolved": str(missing), "exists": False}]
    # 调用 execute_cleanup 完成 test_missing_root_is_recorded_and_not_created 此阶段的边界操作
    execute_cleanup(plan)
    # 核对 missing.exists 满足 missing_root_is_recorded_and_not_created 的预期契约
    assert not missing.exists()
    # 调用 missing.mkdir 完成 test_missing_root_is_recorded_and_not_created 此阶段的边界操作
    missing.mkdir(parents=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 missing_root_is_recorded_and_not_created 通过
    with pytest.raises(CleanupError, match="absent cleanup root"):
        # 调用 execute_cleanup 完成 test_missing_root_is_recorded_and_not_created 此阶段的边界操作
        execute_cleanup(plan)


# 验证 special_files_are_rejected_without_partial_deletion 场景，使用独立测试输入和断言
def test_special_files_are_rejected_without_partial_deletion(tmp_path):
    # 为 special_files_are_rejected_without_partial_deletion 准备 root 场景数据
    root = tmp_path / "app"
    # 为 special_files_are_rejected_without_partial_deletion 准备 keep 场景数据
    keep = put(root / "a.log")
    # 调用 os.mkfifo 完成 test_special_files_are_rejected_without_partial_deletion 此阶段的边界操作
    os.mkfifo(root / "z.pipe")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 special_files_are_rejected_without_partial_deletion 通过
    with pytest.raises(CleanupError, match="Unsupported"):
        # 调用 plan_cleanup 完成 test_special_files_are_rejected_without_partial_deletion 此阶段的边界操作
        plan_cleanup([root], [])
    # 核对 keep.exists 满足 special_files_are_rejected_without_partial_deletion 的预期契约
    assert keep.exists()


# 验证 protected_multihop_link_keeps_every_link_and_target 场景，使用独立测试输入和断言
@pytest.mark.parametrize("absolute", [False, True])
def test_protected_multihop_link_keeps_every_link_and_target(tmp_path, absolute):
    # 为 protected_multihop_link_keeps_every_link_and_target 准备 root 场景数据
    root = tmp_path / "app"
    # 为 protected_multihop_link_keeps_every_link_and_target 准备 target 场景数据
    target = put(root / "runtime/opaque", "private")
    # 为 protected_multihop_link_keeps_every_link_and_target 准备 middle 场景数据
    middle = root / "indirection"
    # 调用 middle.symlink_to 完成 test_protected_multihop_link_keeps_every_link_and_target 此阶段的边界操作
    middle.symlink_to(target if absolute else Path("runtime/opaque"))
    # 为 protected_multihop_link_keeps_every_link_and_target 准备 secret 场景数据
    secret = root / "private.key"
    # 调用 secret.symlink_to 完成 test_protected_multihop_link_keeps_every_link_and_target 此阶段的边界操作
    secret.symlink_to(middle if absolute else Path("indirection"))
    # 调用 put 完成 test_protected_multihop_link_keeps_every_link_and_target 此阶段的边界操作
    put(root / "runtime/old.log")
    # 为 protected_multihop_link_keeps_every_link_and_target 准备 before 场景数据
    before = identity(secret), identity(middle), identity(target)
    # 调用 execute_cleanup 完成 test_protected_multihop_link_keeps_every_link_and_target 此阶段的边界操作
    execute_cleanup(plan_cleanup([root], []))
    # 核对 secret.read_text 满足 protected_multihop_link_keeps_every_link_and_target 的预期契约
    assert secret.read_text() == "private"
    # 核对 before、identity、secret、middle、target 满足 protected_multihop_link_keeps_every_link_and_target 的预期契约
    assert (identity(secret), identity(middle), identity(target)) == before
    # 核对 BinOp.exists、root 满足 protected_multihop_link_keeps_every_link_and_target 的预期契约
    assert not (root / "runtime/old.log").exists()


# 验证 protected_multihop_link_drift_rejects_before_any_deletion 场景，使用独立测试输入和断言
def test_protected_multihop_link_drift_rejects_before_any_deletion(tmp_path):
    # 为 protected_multihop_link_drift_rejects_before_any_deletion 准备 root 场景数据
    root = tmp_path / "app"
    # 为 protected_multihop_link_drift_rejects_before_any_deletion 准备 target 场景数据
    target = put(root / "opaque", "private")
    # 为 protected_multihop_link_drift_rejects_before_any_deletion 准备 first 场景数据
    first = put(root / "a-first.log")
    # 为 protected_multihop_link_drift_rejects_before_any_deletion 准备 middle 场景数据
    middle = root / "indirection"
    # 调用 middle.symlink_to 完成 test_protected_multihop_link_drift_rejects_before_any_deletion 此阶段的边界操作
    middle.symlink_to(target)
    # 调用 BinOp.symlink_to 完成 test_protected_multihop_link_drift_rejects_before_any_deletion 此阶段的边界操作
    (root / "private.key").symlink_to("indirection")
    # 为 protected_multihop_link_drift_rejects_before_any_deletion 准备 plan 场景数据
    plan = plan_cleanup([root], [])
    # 调用 middle.unlink 完成 test_protected_multihop_link_drift_rejects_before_any_deletion 此阶段的边界操作
    middle.unlink()
    middle.symlink_to("opaque")  # Same final referent still has different link identity/target.
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 protected_multihop_link_drift_rejects_before_any_deletion 通过
    with pytest.raises(CleanupError, match="identity changed"):
        # 调用 execute_cleanup 完成 test_protected_multihop_link_drift_rejects_before_any_deletion 此阶段的边界操作
        execute_cleanup(plan)
    # 核对 first.exists、target.exists 满足 protected_multihop_link_drift_rejects_before_any_deletion 的预期契约
    assert first.exists() and target.exists()


# 验证 preserved_directory_references_protect_targets_transitively 场景，使用独立测试输入和断言
@pytest.mark.parametrize("explicit", [False, True])
def test_preserved_directory_references_protect_targets_transitively(tmp_path, explicit):
    # 为 preserved_directory_references_protect_targets_transitively 准备 root 场景数据
    root = tmp_path / "app"
    # 为 preserved_directory_references_protect_targets_transitively 准备 directory 场景数据
    directory = root / ("private-config" if explicit else "secrets")
    # 调用 directory.mkdir 完成 test_preserved_directory_references_protect_targets_transitively 此阶段的边界操作
    directory.mkdir(parents=True)
    # 调用 put 完成 test_preserved_directory_references_protect_targets_transitively 此阶段的边界操作
    put(root / "runtime/opaque", "private")
    # 调用 BinOp.symlink_to 完成 test_preserved_directory_references_protect_targets_transitively 此阶段的边界操作
    (directory / "vault-token").symlink_to("../runtime/opaque")
    # 为 preserved_directory_references_protect_targets_transitively 准备 linked_directory 场景数据
    linked_directory = root / "linked-config"
    # 调用 linked_directory.mkdir 完成 test_preserved_directory_references_protect_targets_transitively 此阶段的边界操作
    linked_directory.mkdir()
    # 调用 BinOp.symlink_to 完成 test_preserved_directory_references_protect_targets_transitively 此阶段的边界操作
    (directory / "nested").symlink_to(linked_directory, target_is_directory=True)
    # 为 preserved_directory_references_protect_targets_transitively 准备 second 场景数据
    second = put(root / "artifacts/other", "other private")
    # 调用 BinOp.symlink_to 完成 test_preserved_directory_references_protect_targets_transitively 此阶段的边界操作
    (linked_directory / "other-token").symlink_to(second)
    # 调用 BinOp.symlink_to 完成 test_preserved_directory_references_protect_targets_transitively 此阶段的边界操作
    (linked_directory / "cycle").symlink_to(directory, target_is_directory=True)
    # 调用 put 完成 test_preserved_directory_references_protect_targets_transitively 此阶段的边界操作
    put(root / "runtime/old.log")
    # 调用 execute_cleanup 完成 test_preserved_directory_references_protect_targets_transitively 此阶段的边界操作
    execute_cleanup(plan_cleanup([root], [directory] if explicit else []))
    # 核对 BinOp.read_text、directory 满足 preserved_directory_references_protect_targets_transitively 的预期契约
    assert (directory / "vault-token").read_text() == "private"
    # 核对 BinOp.read_text、directory 满足 preserved_directory_references_protect_targets_transitively 的预期契约
    assert (directory / "nested/other-token").read_text() == "other private"
    # 核对 BinOp.exists、root 满足 preserved_directory_references_protect_targets_transitively 的预期契约
    assert not (root / "runtime/old.log").exists()


# 验证 protected_file_through_directory_symlink_keeps_link_but_cleans_sibling 场景，使用独立测试输入和断言
def test_protected_file_through_directory_symlink_keeps_link_but_cleans_sibling(tmp_path):
    # 为 protected_file_through_directory_symlink_keeps_link_but_cleans_sibling 准备 root 场景数据
    root = tmp_path / "app"
    # 为 protected_file_through_directory_symlink_keeps_link_but_cleans_sibling 准备 target 场景数据
    target = put(root / "runtime/opaque", "private")
    # 为 protected_file_through_directory_symlink_keeps_link_but_cleans_sibling 准备 alias 场景数据
    alias = root / "directory-alias"
    # 调用 alias.symlink_to 完成 test_protected_file_through_directory_symlink_keeps_link_but_cleans_sibling 此阶段的边界操作
    alias.symlink_to("runtime", target_is_directory=True)
    # 调用 put 完成 test_protected_file_through_directory_symlink_keeps_link_but_cleans_sibling 此阶段的边界操作
    put(root / "runtime/old.log")
    # 调用 execute_cleanup 完成 test_protected_file_through_directory_symlink_keeps_link_but_cleans_sibling 此阶段的边界操作
    execute_cleanup(plan_cleanup([root], [alias / "opaque"]))
    # 核对 alias.is_symlink、BinOp.read_text 满足 protected_file_through_directory_symlink_keeps_link_but_cleans_sibling 的预期…
    assert alias.is_symlink() and (alias / "opaque").read_text() == "private"
    # 核对 target.exists、BinOp.exists、root 满足 protected_file_through_directory_symlink_keeps_link_but_cleans_sibling 的预期契约
    assert target.exists() and not (root / "runtime/old.log").exists()


# 验证 link_target_parent_traversal_keeps_required_directory 场景，使用独立测试输入和断言
def test_link_target_parent_traversal_keeps_required_directory(tmp_path):
    # 为 link_target_parent_traversal_keeps_required_directory 准备 root 场景数据
    root = tmp_path / "app"
    # 为 link_target_parent_traversal_keeps_required_directory 准备 target 场景数据
    target = put(root / "opaque", "private")
    # 调用 put 完成 test_link_target_parent_traversal_keeps_required_directory 此阶段的边界操作
    put(root / "traversed/old.log")
    # 为 link_target_parent_traversal_keeps_required_directory 准备 link 场景数据
    link = root / "private.key"
    # 调用 link.symlink_to 完成 test_link_target_parent_traversal_keeps_required_directory 此阶段的边界操作
    link.symlink_to("traversed/../opaque")
    # 调用 execute_cleanup 完成 test_link_target_parent_traversal_keeps_required_directory 此阶段的边界操作
    execute_cleanup(plan_cleanup([root], []))
    # 核对 BinOp.is_dir、list、root、BinOp.iterdir 满足 link_target_parent_traversal_keeps_required_directory 的预期契约
    assert (root / "traversed").is_dir() and list((root / "traversed").iterdir()) == []
    # 核对 link.read_text、target.read_text 满足 link_target_parent_traversal_keeps_required_directory 的预期契约
    assert link.read_text() == target.read_text() == "private"


# 验证 cyclic_protected_file_links_fail_closed 场景，使用独立测试输入和断言
def test_cyclic_protected_file_links_fail_closed(tmp_path):
    # 为 cyclic_protected_file_links_fail_closed 准备 root 场景数据
    root = tmp_path / "app"
    # 调用 root.mkdir 完成 test_cyclic_protected_file_links_fail_closed 此阶段的边界操作
    root.mkdir()
    # 调用 BinOp.symlink_to 完成 test_cyclic_protected_file_links_fail_closed 此阶段的边界操作
    (root / "private.key").symlink_to("middle")
    # 调用 BinOp.symlink_to 完成 test_cyclic_protected_file_links_fail_closed 此阶段的边界操作
    (root / "middle").symlink_to("private.key")
    # 为 cyclic_protected_file_links_fail_closed 准备 marker 场景数据
    marker = put(root / "old.log")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cyclic_protected_file_links_fail_closed 通过
    with pytest.raises(CleanupError, match="symlink hops"):
        # 调用 plan_cleanup 完成 test_cyclic_protected_file_links_fail_closed 此阶段的边界操作
        plan_cleanup([root], [])
    # 核对 marker.exists 满足 cyclic_protected_file_links_fail_closed 的预期契约
    assert marker.exists()


# 验证 new_link_inside_protected_directory_rejects_before_deleting_its_target 场景，使用独立测试输入和断言
def test_new_link_inside_protected_directory_rejects_before_deleting_its_target(tmp_path):
    # 为 new_link_inside_protected_directory_rejects_before_deleting_its_target 准备 root 场景数据
    root = tmp_path / "app"
    # 为 new_link_inside_protected_directory_rejects_before_deleting_its_target 准备 protected 场景数据
    protected = root / "secrets"
    # 调用 protected.mkdir 完成 test_new_link_inside_protected_directory_rejects_before_deleting_its_target 此阶段的边界操作
    protected.mkdir(parents=True)
    # 为 new_link_inside_protected_directory_rejects_before_deleting_its_target 准备 target 场景数据
    target = put(root / "runtime/opaque", "private")
    # 为 new_link_inside_protected_directory_rejects_before_deleting_its_target 准备 plan 场景数据
    plan = plan_cleanup([root], [])
    # 调用 BinOp.symlink_to 完成 test_new_link_inside_protected_directory_rejects_before_deleting_its_target 此阶段的边界操作
    (protected / "new-token").symlink_to(target)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 new_link_inside_protected_directory_rejects_before_deleting_its_target 通过
    with pytest.raises(CleanupError, match="gained a symlink"):
        # 调用 execute_cleanup 完成 test_new_link_inside_protected_directory_rejects_before_deleting_its_target 此阶段的边界操作
        execute_cleanup(plan)
    # 核对 target.read_text 满足 new_link_inside_protected_directory_rejects_before_deleting_its_target 的预期契约
    assert target.read_text() == "private"


# 验证 system_and_preserved_service_subtrees_rejected 场景，使用独立测试输入和断言
@pytest.mark.parametrize("path", [
    "/usr/local/lib", "/bin/application", "/sbin/application", "/lib/application",
    "/lib64/application", "/boot/application", "/etc/mysql", "/etc/nginx/sites-enabled",
    "/etc/ssl/private", "/etc/letsencrypt/live", "/var/lib/mysql/data",
    "/var/lib/redis", "/var/log/nginx/old",
])
def test_system_and_preserved_service_subtrees_rejected(path):

    # 复用真实实现 tools.beta_reset_cleanup，避免在本模块复制其规则
    from tools.beta_reset_cleanup import _root_scope

    # 核对此路径按约定抛出异常，避免把无错误返回误判为 system_and_preserved_service_subtrees_rejected 通过
    with pytest.raises(CleanupError, match="Refusing"):
        # 调用 _root_scope 完成 test_system_and_preserved_service_subtrees_rejected 此阶段的边界操作
        _root_scope(Path(path))


# 验证 application_specific_system_parent_paths_remain_allowed 场景，使用独立测试输入和断言
@pytest.mark.parametrize("path", ["/var/lib/bustoken", "/var/log/bustoken-api", "/opt/bustoken"])
def test_application_specific_system_parent_paths_remain_allowed(path):

    # 复用真实实现 tools.beta_reset_cleanup，避免在本模块复制其规则
    from tools.beta_reset_cleanup import _root_scope

    # 调用 _root_scope 完成 test_application_specific_system_parent_paths_remain_allowed 此阶段的边界操作
    _root_scope(Path(path))


# 验证 alias_to_system_service_tree_rejected_without_traversing_it 场景，使用独立测试输入和断言
def test_alias_to_system_service_tree_rejected_without_traversing_it(tmp_path):
    # 为 alias_to_system_service_tree_rejected_without_traversing_it 准备 alias 场景数据
    alias = tmp_path / "artifacts"
    # 调用 alias.symlink_to 完成 test_alias_to_system_service_tree_rejected_without_traversing_it 此阶段的边界操作
    alias.symlink_to("/var/lib/mysql", target_is_directory=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 alias_to_system_service_tree_rejected_without_traversing_it 通过
    with pytest.raises(CleanupError, match="system/service"):
        # 调用 plan_cleanup 完成 test_alias_to_system_service_tree_rejected_without_traversing_it 此阶段的边界操作
        plan_cleanup([alias], [])


# 验证 refresh_accepts_live_log_changes_and_adds_new_secret_protection 场景，使用独立测试输入和断言
def test_refresh_accepts_live_log_changes_and_adds_new_secret_protection(tmp_path):
    # 为 refresh_accepts_live_log_changes_and_adds_new_secret_protection 准备 root 场景数据
    root = tmp_path / "app"
    # 为 refresh_accepts_live_log_changes_and_adds_new_secret_protection 准备 log 场景数据
    log = put(root / "logs/old.log")
    # 为 refresh_accepts_live_log_changes_and_adds_new_secret_protection 准备 secret 场景数据
    secret = put(root / "private.key", "private")
    # 为 refresh_accepts_live_log_changes_and_adds_new_secret_protection 准备 future_journal 场景数据
    future_journal = root / "logs/run/journal.json"
    # 为 refresh_accepts_live_log_changes_and_adds_new_secret_protection 准备 plan 场景数据
    plan = plan_cleanup([root], [future_journal])
    # 通过 log.write_text 交付 test_refresh_accepts_live_log_changes_and_adds_new_secret_protection 的输出，使调用方或后续步骤取得结果
    log.write_text("writer appended new records")
    # 调用 put 完成 test_refresh_accepts_live_log_changes_and_adds_new_secret_protection 此阶段的边界操作
    put(root / "logs/new.log")
    # 调用 put 完成 test_refresh_accepts_live_log_changes_and_adds_new_secret_protection 此阶段的边界操作
    put(future_journal, "current run")
    # 为 refresh_accepts_live_log_changes_and_adds_new_secret_protection 准备 new_secret 场景数据
    new_secret = put(root / "runtime/token.pem", "new private")
    # 为 refresh_accepts_live_log_changes_and_adds_new_secret_protection 准备 refreshed 场景数据
    refreshed = refresh_cleanup(plan)
    # 核对 refreshed、plan 满足 refresh_accepts_live_log_changes_and_adds_new_secret_protection 的预期契约
    assert refreshed["roots"] == plan["roots"]
    # 调用 execute_cleanup 完成 test_refresh_accepts_live_log_changes_and_adds_new_secret_protection 此阶段的边界操作
    execute_cleanup(refreshed)
    # 核对 secret.read_text、new_secret.read_text 满足 refresh_accepts_live_log_changes_and_adds_new_secret_protection 的预期契约
    assert secret.read_text() == "private" and new_secret.read_text() == "new private"
    # 核对 future_journal.read_text 满足 refresh_accepts_live_log_changes_and_adds_new_secret_protection 的预期契约
    assert future_journal.read_text() == "current run"
    # 核对 log.exists、BinOp.exists、root 满足 refresh_accepts_live_log_changes_and_adds_new_secret_protection 的预期契约
    assert not log.exists() and not (root / "logs/new.log").exists()


# 验证 refresh_rejects_root_and_secret_identity_drift 场景，使用独立测试输入和断言
@pytest.mark.parametrize("change", ["root", "protected", "link"])
def test_refresh_rejects_root_and_secret_identity_drift(tmp_path, change):
    # 为 refresh_rejects_root_and_secret_identity_drift 准备 root 场景数据
    root = tmp_path / "app"
    # 为 refresh_rejects_root_and_secret_identity_drift 准备 target 场景数据
    target = put(root / "opaque", "private")
    # 为 refresh_rejects_root_and_secret_identity_drift 准备 link 场景数据
    link = root / "private.key"
    # 调用 link.symlink_to 完成 test_refresh_rejects_root_and_secret_identity_drift 此阶段的边界操作
    link.symlink_to("opaque")
    # 为 refresh_rejects_root_and_secret_identity_drift 准备 marker 场景数据
    marker = put(root / "old.log")
    # 为 refresh_rejects_root_and_secret_identity_drift 准备 plan 场景数据
    plan = plan_cleanup([root], [])
    # 依据 change 区分处理路径，保证 test_refresh_rejects_root_and_secret_identity_drift 只执行适用分支
    if change == "root":
        # 调用 root.rename 完成 test_refresh_rejects_root_and_secret_identity_drift 此阶段的边界操作
        root.rename(tmp_path / "old-app")
        # 调用 root.mkdir 完成 test_refresh_rejects_root_and_secret_identity_drift 此阶段的边界操作
        root.mkdir()
    # 依据 change 区分处理路径，保证 test_refresh_rejects_root_and_secret_identity_drift 只执行适用分支
    elif change == "protected":
        # 调用 target.rename 完成 test_refresh_rejects_root_and_secret_identity_drift 此阶段的边界操作
        target.rename(root / "old-opaque")
        # 调用 put 完成 test_refresh_rejects_root_and_secret_identity_drift 此阶段的边界操作
        put(target, "replacement")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 调用 link.unlink 完成 test_refresh_rejects_root_and_secret_identity_drift 此阶段的边界操作
        link.unlink()
        # 调用 link.symlink_to 完成 test_refresh_rejects_root_and_secret_identity_drift 此阶段的边界操作
        link.symlink_to(target)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 refresh_rejects_root_and_secret_identity_drift 通过
    with pytest.raises(CleanupError, match="identity changed"):
        # 调用 refresh_cleanup 完成 test_refresh_rejects_root_and_secret_identity_drift 此阶段的边界操作
        refresh_cleanup(plan)
    # 核对 change、marker.exists、BinOp.exists、tmp_path 满足 refresh_rejects_root_and_secret_identity_drift 的预期契约
    assert marker.exists() if change != "root" else (tmp_path / "old-app/old.log").exists()


# 定义函数 reviewed_source，接收 path
def reviewed_source(path: Path) -> dict[str, str]:
    # 将 str、path、hashlib.sha256(…).hexdigest、hashlib.sha256、p… 交还调用方，作为 reviewed_source 的处理结果
    return {str(path): hashlib.sha256(path.read_bytes()).hexdigest()}


# 验证 reviewed_source_inside_sensitive_directory_does_not_exempt_private_siblings 场景，使用独立测试输入和断言
def test_reviewed_source_inside_sensitive_directory_does_not_exempt_private_siblings(tmp_path):
    # 为 reviewed_source_inside_sensitive_directory_does_not_exempt_private_siblings 准备 root 场景数据
    root = tmp_path / "app"
    # 为 reviewed_source_inside_sensitive_directory_does_not_exempt_private_siblings 准备 module 场景数据
    module = put(root / "domains/credentials/module.py", "# reviewed public source\n")
    # 为 reviewed_source_inside_sensitive_directory_does_not_exempt_private_siblings 准备 secret 场景数据
    secret = put(root / "domains/credentials/opaque", "private")
    # 为 reviewed_source_inside_sensitive_directory_does_not_exempt_private_siblings 准备 nested_secret 场景数据
    nested_secret = put(root / "domains/credentials/private-config/value", "other private")
    # 为 reviewed_source_inside_sensitive_directory_does_not_exempt_private_siblings 准备 plan 场景数据
    plan = plan_cleanup([root], [], source_files=reviewed_source(module))
    # 调用 execute_cleanup 完成 test_reviewed_source_inside_sensitive_directory_does_not_exempt_private_siblings 此阶段的边界操作
    execute_cleanup(plan)
    # 核对 module.exists 满足 reviewed_source_inside_sensitive_directory_does_not_exempt_private_siblings 的预期契约
    assert not module.exists()
    # 核对 secret.read_text、nested_secret.read_text 满足 reviewed_source_inside_sensitive_directory_does_not_exempt_private…
    assert secret.read_text() == "private" and nested_secret.read_text() == "other private"


# 验证 explicit_or_referenced_secret_overrides_public_source_selector 场景，使用独立测试输入和断言
@pytest.mark.parametrize("protection", ["file", "parent", "reference"])
def test_explicit_or_referenced_secret_overrides_public_source_selector(tmp_path, protection, monkeypatch):
    # 为 explicit_or_referenced_secret_overrides_public_source_selector 准备 root 场景数据
    root = tmp_path / "app"
    # 为 explicit_or_referenced_secret_overrides_public_source_selector 准备 module 场景数据
    module = put(root / "credentials/module.py", "private despite source-like name")
    # 为 explicit_or_referenced_secret_overrides_public_source_selector 准备 selector 场景数据
    selector = reviewed_source(module)
    # 依据 protection 区分处理路径，保证 test_explicit_or_referenced_secret_overrides_public_source_selector 只执行适用分支
    if protection == "reference":
        # 调用 BinOp.symlink_to 完成 test_explicit_or_referenced_secret_overrides_public_source_selector 此阶段的边界操作
        (root / "private.key").symlink_to(module)
        # 为 explicit_or_referenced_secret_overrides_public_source_selector 准备 protected 场景数据
        protected = []
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 explicit_or_referenced_secret_overrides_public_source_selector 准备 protected 场景数据
        protected = [module if protection == "file" else module.parent]
    # No source-hash read is allowed after the path proves to be a secret/reference.
    monkeypatch.setattr(hashlib, "file_digest", lambda *_: pytest.fail("must not hash protected secrets"))
    # 调用 execute_cleanup 完成 test_explicit_or_referenced_secret_overrides_public_source_selector 此阶段的边界操作
    execute_cleanup(plan_cleanup([root], protected, source_files=selector))
    # 核对 module.read_text 满足 explicit_or_referenced_secret_overrides_public_source_selector 的预期契约
    assert module.read_text() == "private despite source-like name"


# 验证 hard_secret_names_cannot_be_exempted_as_source 场景，使用独立测试输入和断言
@pytest.mark.parametrize("name", [".env", ".env.production", "private.key", "cert.pem", "local-keyring.json", ".git"])
def test_hard_secret_names_cannot_be_exempted_as_source(tmp_path, name, monkeypatch):
    # 为 hard_secret_names_cannot_be_exempted_as_source 准备 root 场景数据
    root = tmp_path / "app"
    # 为 hard_secret_names_cannot_be_exempted_as_source 准备 secret 场景数据
    secret = put(root / name, "private")
    # 为 hard_secret_names_cannot_be_exempted_as_source 准备 selector 场景数据
    selector = reviewed_source(secret)
    # 为 hard_secret_names_cannot_be_exempted_as_source 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(hashlib, "file_digest", lambda *_: pytest.fail("must not hash protected secrets"))
    # 调用 execute_cleanup 完成 test_hard_secret_names_cannot_be_exempted_as_source 此阶段的边界操作
    execute_cleanup(plan_cleanup([root], [], source_files=selector))
    # 核对 secret.read_text 满足 hard_secret_names_cannot_be_exempted_as_source 的预期契约
    assert secret.read_text() == "private"


# 验证 source_hash_must_match_reviewed_blob_when_planning 场景，使用独立测试输入和断言
def test_source_hash_must_match_reviewed_blob_when_planning(tmp_path):
    # 为 source_hash_must_match_reviewed_blob_when_planning 准备 root 场景数据
    root = tmp_path / "app"
    # 为 source_hash_must_match_reviewed_blob_when_planning 准备 module 场景数据
    module = put(root / "credentials/module.py", "reviewed")
    # 为 source_hash_must_match_reviewed_blob_when_planning 准备 selector 场景数据
    selector = reviewed_source(module)
    # 通过 module.write_text 交付 test_source_hash_must_match_reviewed_blob_when_planning 的输出，使调用方或后续步骤取得结果
    module.write_text("dirty")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 source_hash_must_match_reviewed_blob_when_planning 通过
    with pytest.raises(CleanupError, match="source content changed"):
        # 调用 plan_cleanup 完成 test_source_hash_must_match_reviewed_blob_when_planning 此阶段的边界操作
        plan_cleanup([root], [], source_files=selector)
    # 核对 module.read_text 满足 source_hash_must_match_reviewed_blob_when_planning 的预期契约
    assert module.read_text() == "dirty"


# 验证 source_changes_after_plan_rejected_before_any_deletion 场景，使用独立测试输入和断言
@pytest.mark.parametrize("action", [execute_cleanup, refresh_cleanup])
def test_source_changes_after_plan_rejected_before_any_deletion(tmp_path, action):
    # 为 source_changes_after_plan_rejected_before_any_deletion 准备 root 场景数据
    root = tmp_path / "app"
    # 为 source_changes_after_plan_rejected_before_any_deletion 准备 module 场景数据
    module = put(root / "credentials/module.py", "reviewed")
    # 为 source_changes_after_plan_rejected_before_any_deletion 准备 marker 场景数据
    marker = put(root / "a-first.log")
    # 为 source_changes_after_plan_rejected_before_any_deletion 准备 plan 场景数据
    plan = plan_cleanup([root], [], source_files=reviewed_source(module))
    # 通过 module.write_text 交付 test_source_changes_after_plan_rejected_before_any_deletion 的输出，使调用方或后续步骤取得结果
    module.write_text("dirty")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 source_changes_after_plan_rejected_before_any_deletion 通过
    with pytest.raises(CleanupError, match="source identity changed"):
        # 调用 action 完成 test_source_changes_after_plan_rejected_before_any_deletion 此阶段的边界操作
        action(plan)
    # 核对 marker.exists、module.read_text 满足 source_changes_after_plan_rejected_before_any_deletion 的预期契约
    assert marker.exists() and module.read_text() == "dirty"


# 验证 refresh_preserves_exact_public_source_exceptions 场景，使用独立测试输入和断言
def test_refresh_preserves_exact_public_source_exceptions(tmp_path):
    # 为 refresh_preserves_exact_public_source_exceptions 准备 root 场景数据
    root = tmp_path / "app"
    # 为 refresh_preserves_exact_public_source_exceptions 准备 module 场景数据
    module = put(root / "credentials/module.py", "reviewed")
    # 为 refresh_preserves_exact_public_source_exceptions 准备 secret 场景数据
    secret = put(root / "credentials/opaque", "private")
    # 为 refresh_preserves_exact_public_source_exceptions 准备 plan 场景数据
    plan = plan_cleanup([root], [], source_files=reviewed_source(module))
    # 调用 put 完成 test_refresh_preserves_exact_public_source_exceptions 此阶段的边界操作
    put(root / "new.log")
    # 为 refresh_preserves_exact_public_source_exceptions 准备 refreshed 场景数据
    refreshed = refresh_cleanup(plan)
    # 核对 refreshed、plan 满足 refresh_preserves_exact_public_source_exceptions 的预期契约
    assert refreshed["source_files"] == plan["source_files"]
    # 调用 execute_cleanup 完成 test_refresh_preserves_exact_public_source_exceptions 此阶段的边界操作
    execute_cleanup(refreshed)
    # 核对 module.exists、secret.read_text 满足 refresh_preserves_exact_public_source_exceptions 的预期契约
    assert not module.exists() and secret.read_text() == "private"
