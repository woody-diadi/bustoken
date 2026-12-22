"""Version plans must not skip patches, cross series or accept changed migration bytes."""

# Synthetic repository metadata exercises planning without an application database or service.
import hashlib

# 装配 json 依赖，使 test_release_version 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_release_version 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_release_version 使用标准接口完成其职责
import subprocess

# 装配 pytest 依赖，使 test_release_version 使用标准接口完成其职责
import pytest

# 复用真实实现 tools.check_release_version，避免在本模块复制其规则
from tools.check_release_version import check, plan, version


def release(root: Path, current: str = "1.12.10") -> Path:
    """Build a minimal release whose patch ordering differs from lexical ordering."""
    # Every declared version belongs to the same fixture; actual third-party locks are not needed.
    app = root / "application"
    # 为 release 准备 files 场景数据
    files = {
        "pyproject.toml": f'[project]\nversion = "{current}"\n',
        "app/core/redis_cache_versions.py": f'REDIS_CACHE_VERSIONS = {{"branding": "{current}"}}\n',
        "app/core/config.py": f'class Settings:\n    APP_VERSION: str = "{current}"\n',
        "frontend/package.json": json.dumps({"version": current}),
        "frontend/package-lock.json": json.dumps({"version": current, "packages": {"": {"version": current}}}),
        "docs/documentation.json": json.dumps({"version": current}),
        "docs/openapi/quota_eq_backend_openapi.json": json.dumps({"info": {"version": current}}),
    }
    # 为 release 准备 migrations 场景数据
    migrations = []
    # 逐轮处理 此处限定的输入，使 release 按声明的范围推进
    for patch in (9, 10):
        # 为 release 准备 filename 场景数据
        filename = f"v1.12.{patch}__synthetic.sql"
        # 为 release 准备 content 场景数据
        content = f"-- Synthetic migration {patch}; never executed.\n"
        # 为 release 准备 files[f'migrations/{filename}'] 场景数据
        files[f"migrations/{filename}"] = content
        # 通过 migrations.append 维护 release 的阶段集合，使后续成员处理基于最新状态
        migrations.append({"version": f"1.12.{patch}", "file": filename,
                           "sha256": hashlib.sha256(content.encode()).hexdigest(),
                           "baseline": "synthetic", "code_only_rollback": False})
    # 生成 files['release-migrations.json'] 的传输或持久化表示，保持边界上的数据形状明确
    files["release-migrations.json"] = json.dumps({
        "format_version": 1, "minimum_supported_version": "1.12.0",
        "automatic_series": "1.12", "migrations": migrations,
    })
    # 逐轮处理 files.items，使 release 按声明的范围推进
    for name, content in files.items():
        # 为 release 准备 path 场景数据
        path = app / name
        # 调用 path.parent.mkdir 完成 release 此阶段的边界操作
        path.parent.mkdir(parents=True, exist_ok=True)
        # Fixtures hash exact UTF-8 bytes, independent of the host's default newline translation.
        path.write_text(content, encoding="utf-8", newline="\n")
    # 将 app 交还调用方，作为 release 的处理结果
    return app


def test_numeric_intervals_skip_completed_migrations(tmp_path: Path) -> None:
    """A multi-patch update chooses numeric order, while a same-version retry chooses nothing."""
    # 为 numeric_intervals_skip_completed_migrations 准备 manifest 场景数据
    manifest = check(release(tmp_path))
    # 核对 version 满足 numeric_intervals_skip_completed_migrations 的预期契约
    assert version("v1.12.10") > version("1.12.9")
    # 核对 row、plan、manifest 满足 numeric_intervals_skip_completed_migrations 的预期契约
    assert [row["version"] for row in plan("1.12.0", "1.12.10", manifest)] == ["1.12.9", "1.12.10"]
    # 核对 row、plan、manifest 满足 numeric_intervals_skip_completed_migrations 的预期契约
    assert [row["version"] for row in plan("1.12.9", "1.12.10", manifest)] == ["1.12.10"]
    # 核对 plan、manifest 满足 numeric_intervals_skip_completed_migrations 的预期契约
    assert plan("1.12.10", "1.12.10", manifest) == []


@pytest.mark.parametrize(("before", "after"), [
    ("1.12.10", "1.13.0"), ("1.11.9", "1.12.10"), ("1.12.10", "1.12.9"),
    ("1.12.0", "1.12.11"), ("1.12.01", "1.12.10"),
])
def test_plan_rejects_unsupported_transitions(tmp_path: Path, before: str, after: str) -> None:
    """Unknown, downgrade and cross-series targets never silently yield an executable plan."""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 plan_rejects_unsupported_transitions 通过
    with pytest.raises(ValueError):
        # 调用 plan 完成 test_plan_rejects_unsupported_transitions 此阶段的边界操作
        plan(before, after, check(release(tmp_path)))


def test_checksum_and_unregistered_sql_are_rejected(tmp_path: Path) -> None:
    """A renamed or edited SQL file cannot bypass the reviewed inventory."""
    # 为 checksum_and_unregistered_sql_are_rejected 准备 app 场景数据
    app = release(tmp_path)
    # 为 checksum_and_unregistered_sql_are_rejected 准备 script 场景数据
    script = app / "migrations/v1.12.10__synthetic.sql"
    # 通过 script.write_text 交付 test_checksum_and_unregistered_sql_are_rejected 的输出，使调用方或后续步骤取得结果
    script.write_text("-- Different contents.\n")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 checksum_and_unregistered_sql_are_rejected 通过
    with pytest.raises(ValueError, match="checksum"):
        # 调用 check 完成 test_checksum_and_unregistered_sql_are_rejected 此阶段的边界操作
        check(app)
    # 为 checksum_and_unregistered_sql_are_rejected 准备 app 场景数据
    app = release(tmp_path)
    # 通过 BinOp.write_text 交付 test_checksum_and_unregistered_sql_are_rejected 的输出，使调用方或后续步骤取得结果
    (app / "migrations/unregistered.sql").write_text("-- Unregistered.\n")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 checksum_and_unregistered_sql_are_rejected 通过
    with pytest.raises(ValueError, match="unregistered"):
        # 调用 check 完成 test_checksum_and_unregistered_sql_are_rejected 此阶段的边界操作
        check(app)


def test_runtime_version_drift_is_rejected(tmp_path: Path) -> None:
    """Correct package metadata cannot hide the old version still exposed by the API."""
    # 为 runtime_version_drift_is_rejected 准备 app 场景数据
    app = release(tmp_path)
    # 通过 BinOp.write_text 交付 test_runtime_version_drift_is_rejected 的输出，使调用方或后续步骤取得结果
    (app / "app/core/config.py").write_text('class Settings:\n    APP_VERSION: str = "1.12.0"\n')
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 runtime_version_drift_is_rejected 通过
    with pytest.raises(ValueError, match="must match"):
        # 调用 check 完成 test_runtime_version_drift_is_rejected 此阶段的边界操作
        check(app)


def test_sql_change_under_same_release_is_rejected(tmp_path: Path) -> None:
    """Even an updated manifest checksum cannot bypass the mandatory patch bump."""
    # 为 sql_change_under_same_release_is_rejected 准备 app 场景数据
    app = release(tmp_path)
    # The isolated Git repository has no remote, inherited hooks or user identity requirements.
    commands = [
        ["git", "init", "-q", str(tmp_path)],
        ["git", "add", "."],
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "user.name=Fixture", "-c",
         "user.email=fixture@example.invalid", "commit", "-qm", "synthetic baseline"],
    ]
    # 逐轮处理 commands，使 test_sql_change_under_same_release_is_rejected 按声明的范围推进
    for command in commands:
        # 调用 subprocess.run 完成 test_sql_change_under_same_release_is_rejected 此阶段的边界操作
        subprocess.run(command, cwd=tmp_path, check=True, capture_output=True)
    # 为 sql_change_under_same_release_is_rejected 准备 script 场景数据
    script = app / "migrations/v1.12.10__synthetic.sql"
    # 通过 script.write_text 交付 test_sql_change_under_same_release_is_rejected 的输出，使调用方或后续步骤取得结果
    script.write_text("-- Modified SQL with unchanged application version.\n")
    # 为 sql_change_under_same_release_is_rejected 准备 manifest_path 场景数据
    manifest_path = app / "release-migrations.json"
    # 恢复 manifest 的结构化输入，后续逻辑只处理解析后的数据形状
    manifest = json.loads(manifest_path.read_text())
    # 为 sql_change_under_same_release_is_rejected 准备 manifest['migrations'][-1]['sha256'] 场景数据
    manifest["migrations"][-1]["sha256"] = hashlib.sha256(script.read_bytes()).hexdigest()
    # 通过 manifest_path.write_text 交付 test_sql_change_under_same_release_is_rejected 的输出，使调用方或后续步骤取得结果
    manifest_path.write_text(json.dumps(manifest))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 sql_change_under_same_release_is_rejected 通过
    with pytest.raises(ValueError, match="higher patch"):
        # 调用 check 完成 test_sql_change_under_same_release_is_rejected 此阶段的边界操作
        check(app, base_ref="HEAD")


# Cache inventory checks use real isolated Git history, without running any application declaration.
def commit_release(root: Path) -> None:
    """Record a reviewed baseline in a disposable repository."""
    # 逐轮处理 str、root，使 commit_release 按声明的范围推进
    for command in (["git", "init", "-q", str(root)], ["git", "add", "."],
                    ["git", "-c", "core.hooksPath=/dev/null", "-c", "user.name=Fixture", "-c",
                     "user.email=fixture@example.invalid", "commit", "-qm", "cache baseline"]):
        # 调用 subprocess.run 完成 commit_release 此阶段的边界操作
        subprocess.run(command, cwd=root, check=True, capture_output=True)


def inventory(app: Path, source: str) -> None:
    """Replace only the synthetic cache inventory."""
    # 通过 BinOp.write_text 交付 inventory 的输出，使调用方或后续步骤取得结果
    (app / "app/core/redis_cache_versions.py").write_text(source, encoding="utf-8")


@pytest.mark.parametrize("source", [
    'REDIS_CACHE_VERSIONS = {"branding": "1.12.11"}',
    'REDIS_CACHE_VERSIONS = {"branding": "1.13.0"}',
    'REDIS_CACHE_VERSIONS = {"branding": "v1.12.10"}',
    'REDIS_CACHE_VERSIONS = {"branding": "1.12.010"}',
    'REDIS_CACHE_VERSIONS = {"branding": 10}',
    'REDIS_CACHE_VERSIONS = {"bad name": "1.12.10"}',
    'REDIS_CACHE_VERSIONS = {"branding": "1.12.9", "branding": "1.12.10"}',
    'REDIS_CACHE_VERSIONS = dict(branding="1.12.10")',
    'REDIS_CACHE_VERSIONS: dict[str, str] = {"branding": "1.12.10"}',
    'REDIS_CACHE_VERSIONS = {**{"branding": "1.12.10"}}',
    'REDIS_CACHE_VERSIONS = {"branding": "1.12.10"}\nraise RuntimeError("executed")',
    'REDIS_CACHE_VERSIONS = {"branding": __import__("os").getcwd()}',
    'OTHER = {}',
    '',
])
def test_cache_inventory_rejects_invalid_or_executable_declarations(tmp_path: Path, source: str) -> None:
    """Reject future, ambiguous and executable input using syntax alone."""
    # 为 cache_inventory_rejects_invalid_or_executable_declarations 准备 app 场景数据
    app = release(tmp_path)
    # 调用 inventory 完成 test_cache_inventory_rejects_invalid_or_executable_declarations 此阶段的边界操作
    inventory(app, source)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cache_inventory_rejects_invalid_or_executable_declarations 通过
    with pytest.raises(ValueError, match="Redis cache"):
        # 调用 check 完成 test_cache_inventory_rejects_invalid_or_executable_declarations 此阶段的边界操作
        check(app)


def test_cache_inventory_is_required(tmp_path: Path) -> None:
    """The current release cannot silently omit its cache contract."""
    # 为 cache_inventory_is_required 准备 app 场景数据
    app = release(tmp_path)
    # 调用 BinOp.unlink 完成 test_cache_inventory_is_required 此阶段的边界操作
    (app / "app/core/redis_cache_versions.py").unlink()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cache_inventory_is_required 通过
    with pytest.raises(FileNotFoundError):
        # 调用 check 完成 test_cache_inventory_is_required 此阶段的边界操作
        check(app)


@pytest.mark.parametrize("changed", [True, False])
def test_cache_numeric_release_change_without_sql(tmp_path: Path, changed: bool) -> None:
    """Numeric 9-to-10 changes work without inventing an SQL migration; unchanged caches retain 9."""
    # 为 cache_numeric_release_change_without_sql 准备 app 场景数据
    app = release(tmp_path, "1.12.9")
    # 为 cache_numeric_release_change_without_sql 准备 migration 场景数据
    migration = app / "migrations/v1.12.10__synthetic.sql"
    # 调用 migration.unlink 完成 test_cache_numeric_release_change_without_sql 此阶段的边界操作
    migration.unlink()
    # 为 cache_numeric_release_change_without_sql 准备 manifest_path 场景数据
    manifest_path = app / "release-migrations.json"
    # 恢复 manifest 的结构化输入，后续逻辑只处理解析后的数据形状
    manifest = json.loads(manifest_path.read_text())
    # 为 cache_numeric_release_change_without_sql 准备 manifest['migrations'] 场景数据
    manifest["migrations"] = manifest["migrations"][:1]
    # 通过 manifest_path.write_text 交付 test_cache_numeric_release_change_without_sql 的输出，使调用方或后续步骤取得结果
    manifest_path.write_text(json.dumps(manifest))
    # 调用 commit_release 完成 test_cache_numeric_release_change_without_sql 此阶段的边界操作
    commit_release(tmp_path)
    # Advance only release declarations, preserving the complete SQL tree byte for byte.
    for name in ("pyproject.toml", "app/core/config.py", "frontend/package.json", "frontend/package-lock.json",
                 "docs/documentation.json", "docs/openapi/quota_eq_backend_openapi.json"):
        # 为 cache_numeric_release_change_without_sql 准备 path 场景数据
        path = app / name
        # 通过 path.write_text 交付 test_cache_numeric_release_change_without_sql 的输出，使调用方或后续步骤取得结果
        path.write_text(path.read_text().replace("1.12.9", "1.12.10"))
    # 依据 changed 区分处理路径，保证 test_cache_numeric_release_change_without_sql 只执行适用分支
    if changed:
        # 调用 inventory 完成 test_cache_numeric_release_change_without_sql 此阶段的边界操作
        inventory(app, 'REDIS_CACHE_VERSIONS = {"branding": "1.12.10", "new_cache": "1.12.10"}')
    # 核对 check、app 满足 cache_numeric_release_change_without_sql 的预期契约
    assert check(app, base_ref="HEAD")["version"] == "1.12.10"


@pytest.mark.parametrize("source,match", [
    ('REDIS_CACHE_VERSIONS = {"branding": "1.12.10"}', "higher patch"),
    ('REDIS_CACHE_VERSIONS = {"branding": "1.12.9", "new_cache": "1.12.10"}', "higher patch"),
    ('REDIS_CACHE_VERSIONS = {"branding": "1.12.8"}', "backwards"),
    ('REDIS_CACHE_VERSIONS = {"branding": "1.12.9", "new_cache": "1.12.9"}', "higher patch"),
])
def test_cache_changes_obey_reviewed_release_boundary(tmp_path: Path, source: str, match: str) -> None:
    """Changed and added caches need a new patch; old cache versions cannot regress."""
    # 为 cache_changes_obey_reviewed_release_boundary 准备 app 场景数据
    app = release(tmp_path)
    # 调用 inventory 完成 test_cache_changes_obey_reviewed_release_boundary 此阶段的边界操作
    inventory(app, 'REDIS_CACHE_VERSIONS = {"branding": "1.12.9"}')
    # 调用 commit_release 完成 test_cache_changes_obey_reviewed_release_boundary 此阶段的边界操作
    commit_release(tmp_path)
    # 调用 inventory 完成 test_cache_changes_obey_reviewed_release_boundary 此阶段的边界操作
    inventory(app, source)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cache_changes_obey_reviewed_release_boundary 通过
    with pytest.raises(ValueError, match=match):
        # 调用 check 完成 test_cache_changes_obey_reviewed_release_boundary 此阶段的边界操作
        check(app, base_ref="HEAD")


def test_reviewed_base_requires_cache_inventory(tmp_path: Path) -> None:
    """Without the base inventory a version change cannot be validated."""
    app = release(tmp_path)
    (app / "app/core/redis_cache_versions.py").unlink()
    commit_release(tmp_path)
    inventory(app, 'REDIS_CACHE_VERSIONS = {"branding": "1.12.10"}')
    with pytest.raises(ValueError, match="reviewed base requires a Redis cache inventory"):
        check(app, base_ref="HEAD")


def test_invalid_base_inventory_is_rejected(tmp_path: Path) -> None:
    """Reject an invalid inventory in the reviewed release."""
    # 为 invalid_base_inventory_is_rejected 准备 app 场景数据
    app = release(tmp_path)
    # 调用 inventory 完成 test_invalid_base_inventory_is_rejected 此阶段的边界操作
    inventory(app, 'REDIS_CACHE_VERSIONS = {"branding": 1}')
    # 调用 commit_release 完成 test_invalid_base_inventory_is_rejected 此阶段的边界操作
    commit_release(tmp_path)
    # 调用 inventory 完成 test_invalid_base_inventory_is_rejected 此阶段的边界操作
    inventory(app, 'REDIS_CACHE_VERSIONS = {"branding": "1.12.10"}')
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_base_inventory_is_rejected 通过
    with pytest.raises(ValueError, match="canonical"):
        # 调用 check 完成 test_invalid_base_inventory_is_rejected 此阶段的边界操作
        check(app, base_ref="HEAD")



def test_multi_release_upgrade_accepts_intermediate_cache_change(tmp_path: Path) -> None:
    """A change released between base and target need not be relabeled at every later release."""
    # 为 multi_release_upgrade_accepts_intermediate_cache_change 准备 app 场景数据
    app = release(tmp_path, "1.12.6")
    # 调用 inventory 完成 test_multi_release_upgrade_accepts_intermediate_cache_change 此阶段的边界操作
    inventory(app, 'REDIS_CACHE_VERSIONS = {"branding": "1.12.6"}')
    # 调用 commit_release 完成 test_multi_release_upgrade_accepts_intermediate_cache_change 此阶段的边界操作
    commit_release(tmp_path)
    # 调用 release 完成 test_multi_release_upgrade_accepts_intermediate_cache_change 此阶段的边界操作
    release(tmp_path, "1.12.10")
    # 调用 inventory 完成 test_multi_release_upgrade_accepts_intermediate_cache_change 此阶段的边界操作
    inventory(app, 'REDIS_CACHE_VERSIONS = {"branding": "1.12.8", "new_cache": "1.12.7"}')
    # 核对 check、app 满足 multi_release_upgrade_accepts_intermediate_cache_change 的预期契约
    assert check(app, base_ref="HEAD")["version"] == "1.12.10"


def test_unknown_reviewed_base_is_rejected(tmp_path: Path) -> None:
    """Resolve the reviewed commit before comparing cache inventories."""
    # 为 unknown_reviewed_base_is_rejected 准备 app 场景数据
    app = release(tmp_path)
    # 调用 commit_release 完成 test_unknown_reviewed_base_is_rejected 此阶段的边界操作
    commit_release(tmp_path)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unknown_reviewed_base_is_rejected 通过
    with pytest.raises(subprocess.CalledProcessError):
        # 调用 check 完成 test_unknown_reviewed_base_is_rejected 此阶段的边界操作
        check(app, base_ref="missing-reviewed-release")
