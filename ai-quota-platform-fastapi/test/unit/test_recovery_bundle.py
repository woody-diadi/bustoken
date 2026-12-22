"""Failure boundaries for authenticated recovery bundles; no real database is touched here."""

# Test files use generated keys and owned temporary directories, never deployment secrets.
from __future__ import annotations

# 装配 base64 依赖，使 test_recovery_bundle 使用标准接口完成其职责
import base64

# 装配 replace 依赖，使 test_recovery_bundle 使用标准接口完成其职责
from dataclasses import replace

# 装配 BytesIO 依赖，使 test_recovery_bundle 使用标准接口完成其职责
from io import BytesIO

# 装配 json 依赖，使 test_recovery_bundle 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_recovery_bundle 使用标准接口完成其职责
from pathlib import Path

# 装配 secrets 依赖，使 test_recovery_bundle 使用标准接口完成其职责
import secrets

# 装配 Any 依赖，使 test_recovery_bundle 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_recovery_bundle 使用标准接口完成其职责
import pytest

# 装配 backup 依赖，使 test_recovery_bundle 使用标准接口完成其职责
from tools import database_backup as backup

# 装配 bundle 依赖，使 test_recovery_bundle 使用标准接口完成其职责
from tools import recovery_bundle as bundle

# 复用真实实现 tools.recovery，避免在本模块复制其规则
from tools.recovery import main

# 复用真实实现 tools.recovery_plan，避免在本模块复制其规则
from tools.recovery_plan import BackupPlan, Endpoint, Resource, RestorePlan, portable_relative, read_metadata


# UUIDs are synthetic and deliberately distinct; the actual endpoint is never opened.
SOURCE_UUID = "11111111-1111-1111-1111-111111111111"
# 为 recovery_bundle 准备 TARGET_UUID 场景数据
TARGET_UUID = "22222222-2222-2222-2222-222222222222"


@pytest.fixture
def recovery_case(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Build a real encrypted bundle while substituting only database/state inspection."""
    # All filesystem and cryptographic code remains real, including readback authentication.
    output = tmp_path / "backups"
    # 调用 output.mkdir 完成 recovery_case 此阶段的边界操作
    output.mkdir()
    # 为 recovery_case 准备 data 场景数据
    data = tmp_path / "assets"
    # 调用 data.mkdir 完成 recovery_case 此阶段的边界操作
    data.mkdir()
    # 调用 BinOp.mkdir 完成 recovery_case 此阶段的边界操作
    (data / "empty").mkdir()
    # 通过 BinOp.write_bytes 交付 recovery_case 的输出，使调用方或后续步骤取得结果
    (data / "logo.bin").write_bytes(b"private-file-payload" * 100)
    # 为 recovery_case 准备 secret_dir 场景数据
    secret_dir = tmp_path / "secrets"
    # 调用 secret_dir.mkdir 完成 recovery_case 此阶段的边界操作
    secret_dir.mkdir()
    # 为 recovery_case 准备 copy_dir 场景数据
    copy_dir = tmp_path / "recovery-secrets"
    # 调用 copy_dir.mkdir 完成 recovery_case 此阶段的边界操作
    copy_dir.mkdir()
    # 为 recovery_case 准备 material 场景数据
    material = secrets.token_bytes(32)
    # 为 recovery_case 准备 key_path 场景数据
    key_path = secret_dir / "backup.b64"
    # 为 recovery_case 准备 copy_key 场景数据
    copy_key = copy_dir / "backup.b64"
    # 通过 key_path.write_bytes 交付 recovery_case 的输出，使调用方或后续步骤取得结果
    key_path.write_bytes(base64.b64encode(material))
    # 通过 copy_key.write_bytes 交付 recovery_case 的输出，使调用方或后续步骤取得结果
    copy_key.write_bytes(key_path.read_bytes())
    # 为 recovery_case 准备 runtime 场景数据
    runtime = secret_dir / "effective.env"
    # 为 recovery_case 准备 runtime_copy 场景数据
    runtime_copy = copy_dir / "effective.env"
    # 通过 runtime.write_bytes 交付 recovery_case 的输出，使调用方或后续步骤取得结果
    runtime.write_bytes(b"fixture-runtime-secret")
    # 通过 runtime_copy.write_bytes 交付 recovery_case 的输出，使调用方或后续步骤取得结果
    runtime_copy.write_bytes(runtime.read_bytes())
    # 为 recovery_case 准备 key 场景数据
    key = backup.load_backup_key(key_path, environ={})
    # 为 recovery_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("RECOVERY_TEST_PASSWORD", "")
    # 为 recovery_case 准备 endpoint 场景数据
    endpoint = Endpoint(
        host="127.0.0.1", port=33060, user="test", database="recovery_fixture", password_env="RECOVERY_TEST_PASSWORD"
    )
    # 按此处筛选与映射规则准备 resources，限定后续处理的数据范围
    resources = {name: Resource(omitted_reason="not enabled in fixture") for name in bundle.RESOURCE_NAMES}
    # 为 recovery_case 准备 resources['brand_assets'] 场景数据
    resources["brand_assets"] = Resource(path=data)
    # 为 recovery_case 准备 plan 场景数据
    plan = BackupPlan(
        format="bustoken-backup-plan/v1",
        source=endpoint,
        output_directory=output,
        backup_key_recovery_file=copy_key,
        code_revision="a" * 40,
        resources=resources,
        secrets={"application_env": {"source": runtime, "recovery_copy": runtime_copy}},
    )
    # 为 recovery_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bundle, "server_identity", lambda: {"server_uuid": SOURCE_UUID, "event_scheduler": "OFF"})
    # 为 recovery_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bundle, "database_inventory", lambda database: {"ledger": {"rows": 1, "rows_sha256": "f" * 64}})
    # 为 recovery_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bundle, "validate_material_scope", lambda plan: None)
    # 为 recovery_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bundle, "validate_application_secrets", lambda *args: {"credential_envelopes": 1})

    # 定义函数 dump，接收 database, destination, backup_key, aad, max_bytes
    def dump(
        database: str, destination: Path, *, backup_key: backup.BackupKey, aad: bytes, max_bytes: int | None = None
    ) -> backup.EncryptedStreamResult:
        # The dump transport is the only substituted producer; encryption still streams real bytes.
        with destination.open("xb") as target:
            # 将 backup.encrypt_stream、target、BytesIO、backup_key、aad 交还调用方，作为 dump 的处理结果
            return backup.encrypt_stream(
                BytesIO(b"CREATE TABLE ledger (id INT PRIMARY KEY);"),
                target,
                key=backup_key,
                aad=aad,
                max_bytes=max_bytes,
            )

    # 为 recovery_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(backup, "_dump_database_encrypted", dump)
    # 保留 result 的实际执行结果，供 recovery_case 核对行为
    result = bundle.create_bundle(plan, key, confirm_quiesced=endpoint.database)
    # 为 recovery_case 准备 directory 场景数据
    directory = Path(result["backup_directory"])
    # 为 recovery_case 准备 target 场景数据
    target = RestorePlan(
        format="bustoken-restore-plan/v1",
        target=endpoint,
        expected_server_uuid=TARGET_UUID,
        destination_directory=tmp_path / "restored",
        secret_files={"application_env": runtime_copy},
    )
    # 将 plan、key、directory、target 交还调用方，作为 recovery_case 的处理结果
    return plan, key, directory, target


def test_bundle_encrypts_data_and_authenticates_all_metadata(recovery_case: Any) -> None:
    """No plaintext files/keys are packed, and the signed inventory covers files and SQL."""
    # Inspect actual ciphertext bytes, not a mock of the encryption API.
    plan, key, directory, target = recovery_case
    # 为 bundle_encrypts_data_and_authenticates_all_metadata 准备 manifest 场景数据
    manifest = bundle.verify_bundle(directory, key, target.secret_files)
    # 核对 len、manifest 满足 bundle_encrypts_data_and_authenticates_all_metadata 的预期契约
    assert len(manifest["artifacts"]) == 2
    # 核对 manifest 满足 bundle_encrypts_data_and_authenticates_all_metadata 的预期契约
    assert "brand_assets/empty" in manifest["directories"]
    # 核对 len、manifest 满足 bundle_encrypts_data_and_authenticates_all_metadata 的预期契约
    assert len(manifest["omissions"]) == 5
    # 逐轮处理 directory.iterdir，使 test_bundle_encrypts_data_and_authenticates_all_metadata 按声明的范围推进
    for path in directory.iterdir():
        # 核对 path.read_bytes 满足 bundle_encrypts_data_and_authenticates_all_metadata 的预期契约
        assert b"private-file-payload" not in path.read_bytes()
        # 核对 base64.b64encode、key.material、path.read_bytes 满足 bundle_encrypts_data_and_authenticates_all_metadata 的预期契约
        assert base64.b64encode(key.material) not in path.read_bytes()
        # 核对 path.read_bytes 满足 bundle_encrypts_data_and_authenticates_all_metadata 的预期契约
        assert b"fixture-runtime-secret" not in path.read_bytes()
    # 核对 Path(…).read_bytes、Path、plan.secrets[索引].source、plan.secrets 满足 bundle_encrypts_data_and_authenticates_all_met…
    assert Path(plan.secrets["application_env"].source).read_bytes() == b"fixture-runtime-secret"


@pytest.mark.parametrize(
    "failure",
    ["wrong_key", "manifest", "missing_file", "truncated_file", "tampered_file", "missing_secret", "wrong_secret"],
)
def test_invalid_material_fails_before_any_target_connection(
    recovery_case: Any,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """Authenticate the whole bundle, including the final attachment, before even opening target MySQL."""
    # A tripwire proves a failure did not reach target preparation.
    plan, key, directory, target = recovery_case
    # 依据 failure 区分处理路径，保证 test_invalid_material_fails_before_any_target_connection 只执行适用分支
    if failure == "wrong_key":
        # 为 invalid_material_fails_before_any_target_connection 准备 key 场景数据
        key = replace(key, material=secrets.token_bytes(32))
    # 依据 failure 区分处理路径，保证 test_invalid_material_fails_before_any_target_connection 只执行适用分支
    elif failure == "manifest":
        # 为 invalid_material_fails_before_any_target_connection 准备 value 场景数据
        value = read_metadata(directory / "manifest.json")
        # 为 invalid_material_fails_before_any_target_connection 准备 value['payload']['code_revision'] 场景数据
        value["payload"]["code_revision"] = "b" * 40
        # 通过 BinOp.write_text 交付 test_invalid_material_fails_before_any_target_connection 的输出，使调用方或后续步骤取得结果
        (directory / "manifest.json").write_text(json.dumps(value))
    # 依据 failure 区分处理路径，保证 test_invalid_material_fails_before_any_target_connection 只执行适用分支
    elif failure == "missing_file":
        # 调用 BinOp.unlink 完成 test_invalid_material_fails_before_any_target_connection 此阶段的边界操作
        (directory / "00000001.aes256gcm").unlink()
    # 依据 failure 区分处理路径，保证 test_invalid_material_fails_before_any_target_connection 只执行适用分支
    elif failure == "truncated_file":
        # 通过 BinOp.write_bytes 交付 test_invalid_material_fails_before_any_target_connection 的输出，使调用方或后续步骤取得结果
        (directory / "00000001.aes256gcm").write_bytes(b"short")
    # 依据 failure 区分处理路径，保证 test_invalid_material_fails_before_any_target_connection 只执行适用分支
    elif failure == "tampered_file":
        # 为 invalid_material_fails_before_any_target_connection 准备 path 场景数据
        path = directory / "00000001.aes256gcm"
        # 为 invalid_material_fails_before_any_target_connection 准备 payload 场景数据
        payload = bytearray(path.read_bytes())
        # 推进 payload[-1] 的累计状态，让后续判定包含本轮处理结果
        payload[-1] ^= 1
        # 通过 path.write_bytes 交付 test_invalid_material_fails_before_any_target_connection 的输出，使调用方或后续步骤取得结果
        path.write_bytes(payload)
    # 依据 failure 区分处理路径，保证 test_invalid_material_fails_before_any_target_connection 只执行适用分支
    elif failure == "missing_secret":
        # 为 invalid_material_fails_before_any_target_connection 准备 target 场景数据
        target = target.model_copy(update={"secret_files": {}})
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 通过 target.secret_files[索引].write_bytes 交付 test_invalid_material_fails_before_any_target_connection 的输出，使调用方或后…
        target.secret_files["application_env"].write_bytes(b"changed")
    # 为 invalid_material_fails_before_any_target_connection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bundle, "require_empty_target", lambda *args: pytest.fail("target connection must not occur"))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_material_fails_before_any_target_connection 通过
    with pytest.raises((backup.BackupSecurityError, OSError)):
        # 调用 bundle.restore_bundle 完成 test_invalid_material_fails_before_any_target_connection 此阶段的边界操作
        bundle.restore_bundle(directory, key, target, confirm_target=f"{TARGET_UUID}/{plan.source.database}")
    # 核对 target.destination_directory.exists 满足 invalid_material_fails_before_any_target_connection 的预期契约
    assert not target.destination_directory.exists()


@pytest.mark.parametrize(
    "path",
    [
        "../escape",
        "/escape",
        "C:/escape",
        "a\\b",
        "a/../b",
        "a//b",
        "a/./b",
        "a/file:stream",
        "a/NUL",
        "a/COM1.txt",
        "a/trailing.",
        "a/trailing ",
        "a/\x00bad",
    ],
)
def test_portable_paths_reject_escapes_and_windows_aliases(path: str) -> None:
    """Portable backups reject names interpreted differently by Windows and POSIX."""
    # Validation is platform-independent and must happen before directory creation.
    with pytest.raises(backup.BackupSecurityError):
        # 调用 portable_relative 完成 test_portable_paths_reject_escapes_and_windows_aliases 此阶段的边界操作
        portable_relative(path)


@pytest.mark.parametrize("mutation", ["duplicate", "traversal", "directory_collision", "wrong_order", "total"])
def test_even_signed_invalid_manifest_is_rejected(recovery_case: Any, mutation: str) -> None:
    """A valid signature does not grant authority to write arbitrary filesystem paths."""
    # Sign malformed fixtures with the test key to exercise semantic validation after authentication.
    _, key, directory, target = recovery_case
    # 为 even_signed_invalid_manifest_is_rejected 准备 signed 场景数据
    signed = read_metadata(directory / "manifest.json")
    # 为 even_signed_invalid_manifest_is_rejected 准备 manifest 场景数据
    manifest = signed["payload"]
    # 依据 mutation 区分处理路径，保证 test_even_signed_invalid_manifest_is_rejected 只执行适用分支
    if mutation == "duplicate":
        # 通过 manifest[索引].append 维护 test_even_signed_invalid_manifest_is_rejected 的阶段集合，使后续成员处理基于最新状态
        manifest["artifacts"].append(dict(manifest["artifacts"][1]))
    # 依据 mutation 区分处理路径，保证 test_even_signed_invalid_manifest_is_rejected 只执行适用分支
    elif mutation == "traversal":
        # 为 even_signed_invalid_manifest_is_rejected 准备 manifest['artifacts'][1]['destination'] 场景数据
        manifest["artifacts"][1]["destination"] = "brand_assets/../../escape"
    # 依据 mutation 区分处理路径，保证 test_even_signed_invalid_manifest_is_rejected 只执行适用分支
    elif mutation == "directory_collision":
        # 通过 manifest[索引].append 维护 test_even_signed_invalid_manifest_is_rejected 的阶段集合，使后续成员处理基于最新状态
        manifest["directories"].append("brand_assets/logo.bin")
    # 依据 mutation 区分处理路径，保证 test_even_signed_invalid_manifest_is_rejected 只执行适用分支
    elif mutation == "wrong_order":
        # 为 even_signed_invalid_manifest_is_rejected 准备 manifest['artifacts'][0]['destination'] 场景数据
        manifest["artifacts"][0]["destination"] = "brand_assets/other"
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 推进 manifest['total_plaintext_bytes'] 的累计状态，让后续判定包含本轮处理结果
        manifest["total_plaintext_bytes"] += 1
    # 通过 BinOp.write_text 交付 test_even_signed_invalid_manifest_is_rejected 的输出，使调用方或后续步骤取得结果
    (directory / "manifest.json").write_text(json.dumps(bundle.seal(manifest, key)))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 even_signed_invalid_manifest_is_rejected 通过
    with pytest.raises(backup.BackupSecurityError):
        # 调用 bundle.verify_bundle 完成 test_even_signed_invalid_manifest_is_rejected 此阶段的边界操作
        bundle.verify_bundle(directory, key, target.secret_files)


@pytest.mark.parametrize(
    "failure", ["missing_copy", "changed_copy", "same_copy", "key_copy", "budget", "source_changed", "omitted_category"]
)
def test_backup_preconditions_or_change_remove_incomplete_output(
    recovery_case: Any,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """No failed backup can leave a complete manifest or erase a previous good backup."""
    # Keep the already verified backup as evidence that cleanup is scoped to the new directory only.
    plan, key, directory, _target = recovery_case
    # 为 backup_preconditions_or_change_remove_incomplete_output 准备 original 场景数据
    original = set(plan.output_directory.iterdir())
    # 依据 failure 区分处理路径，保证 test_backup_preconditions_or_change_remove_incomplete_output 只执行适用分支
    if failure == "missing_copy":
        # 调用 plan.secrets[索引].recovery_copy.unlink 完成 test_backup_preconditions_or_change_remove_incomplete_output 此阶段的…
        plan.secrets["application_env"].recovery_copy.unlink()
    # 依据 failure 区分处理路径，保证 test_backup_preconditions_or_change_remove_incomplete_output 只执行适用分支
    elif failure == "changed_copy":
        # 通过 plan.secrets[索引].recovery_copy.write_bytes 交付 test_backup_preconditions_or_change_remove_incomplete_output…
        plan.secrets["application_env"].recovery_copy.write_bytes(b"wrong")
    # 依据 failure 区分处理路径，保证 test_backup_preconditions_or_change_remove_incomplete_output 只执行适用分支
    elif failure == "same_copy":
        # 为 backup_preconditions_or_change_remove_incomplete_output 准备 plan.secrets['application_env'].recovery_copy 场景…
        plan.secrets["application_env"].recovery_copy = plan.secrets["application_env"].source
    # 依据 failure 区分处理路径，保证 test_backup_preconditions_or_change_remove_incomplete_output 只执行适用分支
    elif failure == "key_copy":
        # 通过 plan.backup_key_recovery_file.write_bytes 交付 test_backup_preconditions_or_change_remove_incomplete_output …
        plan.backup_key_recovery_file.write_bytes(base64.b64encode(secrets.token_bytes(32)))
    # 依据 failure 区分处理路径，保证 test_backup_preconditions_or_change_remove_incomplete_output 只执行适用分支
    elif failure == "budget":
        # 为 backup_preconditions_or_change_remove_incomplete_output 准备 plan 场景数据
        plan = plan.model_copy(update={"max_total_bytes": 1024})
    # 依据 failure 区分处理路径，保证 test_backup_preconditions_or_change_remove_incomplete_output 只执行适用分支
    elif failure == "omitted_category":
        # 通过 plan.resources.pop 维护 test_backup_preconditions_or_change_remove_incomplete_output 的阶段集合，使后续成员处理基于最新状态
        plan.resources.pop("archives")
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 backup_preconditions_or_change_remove_incomplete_output 通过
        with pytest.raises(ValueError):
            # 调用 BackupPlan.model_validate 完成 test_backup_preconditions_or_change_remove_incomplete_output 此阶段的边界操作
            BackupPlan.model_validate(plan.model_dump())
        # 在 test_backup_preconditions_or_change_remove_incomplete_output 此路径结束处理，避免落入后续不适用的操作
        return
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 backup_preconditions_or_change_remove_incomplete_output 准备 calls 场景数据
        calls = [0]

        # 定义函数 changed，接收 database
        def changed(database: str) -> dict[str, int]:
            # Simulate a writer changing the source between the before/after snapshots.
            calls[0] += 1
            # 将 calls 交还调用方，作为 changed 的处理结果
            return {"rows": calls[0]}

        # 为 backup_preconditions_or_change_remove_incomplete_output 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(bundle, "database_inventory", changed)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 backup_preconditions_or_change_remove_incomplete_output 通过
    with pytest.raises((backup.BackupSecurityError, OSError)):
        # 调用 bundle.create_bundle 完成 test_backup_preconditions_or_change_remove_incomplete_output 此阶段的边界操作
        bundle.create_bundle(plan, key, confirm_quiesced=plan.source.database)
    # 核对 original、set、plan.output_directory.iterdir 满足 backup_preconditions_or_change_remove_incomplete_output 的预期契约
    assert set(plan.output_directory.iterdir()) == original
    # 核对 BinOp.exists、directory 满足 backup_preconditions_or_change_remove_incomplete_output 的预期契约
    assert (directory / "manifest.json").exists()


def test_success_and_failure_markers_do_not_drop_target(recovery_case: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A verified restore publishes a completion marker; partial SQL failures leave an explicit failure marker."""
    # Only SQL transport is substituted; all directory and decrypted file writes remain real.
    plan, key, directory, target = recovery_case
    # 为 success_and_failure_markers_do_not_drop_target 准备 sql 场景数据
    sql: list[str] = []
    # 为 success_and_failure_markers_do_not_drop_target 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bundle, "require_empty_target", lambda *args: {"server_uuid": TARGET_UUID})
    # 为 success_and_failure_markers_do_not_drop_target 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(backup, "_find_mysql_tool", lambda name: "mysql")
    # 为 success_and_failure_markers_do_not_drop_target 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(backup, "_run_sql", lambda executable, statement: sql.append(statement))
    # 为 success_and_failure_markers_do_not_drop_target 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bundle.restore, "_restore_to_mysql", lambda *args, **kwargs: None)
    # 保留 result 的实际执行结果，供 success_and_failure_markers_do_not_drop_target 核对行为
    result = bundle.restore_bundle(directory, key, target, confirm_target=f"{TARGET_UUID}/{plan.source.database}")
    # 核对 result 满足 success_and_failure_markers_do_not_drop_target 的预期契约
    assert result["status"] == "data_verified_application_acceptance_required"
    # 核对 BinOp.read_bytes、target.destination_directory 满足 success_and_failure_markers_do_not_drop_target 的预期契约
    assert (target.destination_directory / "brand_assets/logo.bin").read_bytes() == b"private-file-payload" * 100
    # 核对 BinOp.is_dir、target.destination_directory 满足 success_and_failure_markers_do_not_drop_target 的预期契约
    assert (target.destination_directory / "brand_assets/empty").is_dir()
    # 核对 any、statement、sql 满足 success_and_failure_markers_do_not_drop_target 的预期契约
    assert not any("DROP" in statement for statement in sql)
    # 为 success_and_failure_markers_do_not_drop_target 准备 failed 场景数据
    failed = target.model_copy(update={"destination_directory": target.destination_directory.with_name("failed")})

    # 定义函数 fail，封装此处处理步骤
    def fail(*args: Any, **kwargs: Any) -> None:
        # 终止 fail 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("injected import failure")

    # 为 success_and_failure_markers_do_not_drop_target 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bundle.restore, "_restore_to_mysql", fail)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 success_and_failure_markers_do_not_drop_target 通过
    with pytest.raises(RuntimeError, match="injected"):
        # 调用 bundle.restore_bundle 完成 test_success_and_failure_markers_do_not_drop_target 此阶段的边界操作
        bundle.restore_bundle(directory, key, failed, confirm_target=f"{TARGET_UUID}/{plan.source.database}")
    # 核对 BinOp.exists、failed.destination_directory 满足 success_and_failure_markers_do_not_drop_target 的预期契约
    assert (failed.destination_directory / "restore-failed.json").exists()
    # 核对 BinOp.exists、failed.destination_directory 满足 success_and_failure_markers_do_not_drop_target 的预期契约
    assert not (failed.destination_directory / "restore-verified.json").exists()
    # 核对 any、statement、sql 满足 success_and_failure_markers_do_not_drop_target 的预期契约
    assert not any("DROP" in statement for statement in sql)


def test_duplicate_json_and_cli_errors_do_not_leak_secrets(tmp_path: Path, capsys: Any) -> None:
    """Plans reject ambiguous JSON and CLI failures keep secret-bearing exception data private."""
    # No operation should begin for invalid metadata or a missing key.
    path = tmp_path / "plan.json"
    # 通过 path.write_text 交付 test_duplicate_json_and_cli_errors_do_not_leak_secrets 的输出，使调用方或后续步骤取得结果
    path.write_text('{"source":1,"source":2}')
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 duplicate_json_and_cli_errors_do_not_leak_secrets 通过
    with pytest.raises(backup.BackupSecurityError, match="duplicate"):
        # 调用 read_metadata 完成 test_duplicate_json_and_cli_errors_do_not_leak_secrets 此阶段的边界操作
        read_metadata(path)
    # 核对 main、str、path、tmp_path 满足 duplicate_json_and_cli_errors_do_not_leak_secrets 的预期契约
    assert main(["verify", "--plan", str(path), "--backup-key-file", str(tmp_path / "missing")]) == 1
    # 核对 json.loads、capsys.readouterr(…).err、capsys.readouterr 满足 duplicate_json_and_cli_errors_do_not_leak_secrets 的预期…
    assert json.loads(capsys.readouterr().err)["status"] == "failed"

def test_missing_mysql_endpoint_fails_before_database_access() -> None:
    """Recovery tools never inherit the application's active database."""
    with pytest.raises(backup.BackupSecurityError, match="recovery plan"):
        backup._mysql_args("mysql")
    endpoint = backup.MySQLConnection("127.0.0.1", 3306, "test", "")
    with backup.use_connection(endpoint):
        assert backup.current_connection() is endpoint
    with pytest.raises(backup.BackupSecurityError, match="recovery plan"):
        backup.current_connection()


def test_unreadable_directory_is_not_silently_skipped(recovery_case: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """os.walk errors abort instead of producing a successful but incomplete material inventory."""
    # Invoke the actual error callback used by os.walk for an unreadable source directory.
    plan, _key, _directory, _target = recovery_case

    # 定义函数 failed_walk，接收 root, onerror
    def failed_walk(root: Path, *, onerror: Any) -> list[Any]:
        # 调用 onerror 完成 failed_walk 此阶段的边界操作
        onerror(PermissionError("fixture denied"))
        # 将 此分支约定的值 交还调用方，作为 failed_walk 的处理结果
        return []

    # 为 unreadable_directory_is_not_silently_skipped 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bundle.os, "walk", failed_walk)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unreadable_directory_is_not_silently_skipped 通过
    with pytest.raises(backup.BackupSecurityError, match="could not be read"):
        # 调用 bundle.source_files 完成 test_unreadable_directory_is_not_silently_skipped 此阶段的边界操作
        bundle.source_files(plan)


def test_entry_budget_and_nested_backup_key_are_rejected(recovery_case: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Neither unbounded file counts nor a decryption-key copy can enter a data resource."""
    # First prove the count limit, then restore it to isolate key placement validation.
    plan, key, _directory, _target = recovery_case
    # 把资源使用限定在 monkeypatch.context() 内，退出时交还上下文管理器收尾
    with monkeypatch.context() as patch:
        # 为 entry_budget_and_nested_backup_key_are_rejected 替换此处依赖，使测试输入和外部副作用可控
        patch.setattr(bundle, "MAX_FILES", 1)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 entry_budget_and_nested_backup_key_are_rejected 通过
        with pytest.raises(backup.BackupSecurityError, match="count budget"):
            # 调用 bundle.source_files 完成 test_entry_budget_and_nested_backup_key_are_rejected 此阶段的边界操作
            bundle.source_files(plan)
    # 为 entry_budget_and_nested_backup_key_are_rejected 准备 nested 场景数据
    nested = plan.resources["brand_assets"].path / "backup-copy.b64"
    # 通过 nested.write_bytes 交付 test_entry_budget_and_nested_backup_key_are_rejected 的输出，使调用方或后续步骤取得结果
    nested.write_bytes(base64.b64encode(key.material))
    # 为 entry_budget_and_nested_backup_key_are_rejected 准备 plan 场景数据
    plan = plan.model_copy(update={"backup_key_recovery_file": nested})
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 entry_budget_and_nested_backup_key_are_rejected 通过
    with pytest.raises(backup.BackupSecurityError, match="independently held"):
        # 调用 bundle.create_bundle 完成 test_entry_budget_and_nested_backup_key_are_rejected 此阶段的边界操作
        bundle.create_bundle(plan, key, confirm_quiesced=plan.source.database)


def test_remote_mysql_requires_identity_verified_tls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Remote backup SQL traffic must explicitly verify a server certificate."""
    # Assert both the subprocess and Python driver receive the same verified TLS policy.
    monkeypatch.setenv("R03_TLS_PASSWORD", "test-private-password")
    # 为 remote_mysql_requires_identity_verified_tls 准备 endpoint 场景数据
    endpoint = Endpoint(
        host="database.internal", port=3306, user="backup", database="bustoken", password_env="R03_TLS_PASSWORD"
    )
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 remote_mysql_requires_identity_verified_tls 通过
    with pytest.raises(backup.BackupSecurityError, match="ssl_ca"):
        # 调用 endpoint.connection 完成 test_remote_mysql_requires_identity_verified_tls 此阶段的边界操作
        endpoint.connection()
    # 为 remote_mysql_requires_identity_verified_tls 准备 ca 场景数据
    ca = tmp_path / "ca.pem"
    # 通过 ca.write_text 交付 test_remote_mysql_requires_identity_verified_tls 的输出，使调用方或后续步骤取得结果
    ca.write_text("fixture-certificate-read-by-the-real-driver-only")
    # 为 remote_mysql_requires_identity_verified_tls 准备 endpoint 场景数据
    endpoint = endpoint.model_copy(update={"ssl_ca": ca})
    # 为 remote_mysql_requires_identity_verified_tls 准备 connection 场景数据
    connection = endpoint.connection()
    # 为 remote_mysql_requires_identity_verified_tls 准备 captured 场景数据
    captured: dict[str, Any] = {}

    # 定义函数 connect，封装此处处理步骤
    def connect(**kwargs: Any) -> object:
        # 通过 captured.update 维护 connect 的阶段集合，使后续成员处理基于最新状态
        captured.update(kwargs)
        # 将 object 交还调用方，作为 connect 的处理结果
        return object()

    # 为 remote_mysql_requires_identity_verified_tls 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(backup.pymysql, "connect", connect)
    # 把资源使用限定在 backup.use_connection(connection) 内，退出时交还上下文管理器收尾
    with backup.use_connection(connection):
        # 为 remote_mysql_requires_identity_verified_tls 准备 arguments 场景数据
        arguments = backup._mysql_args("mysql")
        # 调用 backup._connect 完成 test_remote_mysql_requires_identity_verified_tls 此阶段的边界操作
        backup._connect()
    # 核对 arguments 满足 remote_mysql_requires_identity_verified_tls 的预期契约
    assert "--ssl-mode=VERIFY_IDENTITY" in arguments
    # 核对 captured、str、ca 满足 remote_mysql_requires_identity_verified_tls 的预期契约
    assert captured["ssl"] == {"ca": str(ca), "check_hostname": True}
    # 核对 repr、connection 满足 remote_mysql_requires_identity_verified_tls 的预期契约
    assert "test-private-password" not in repr(connection)
    # 核对 arguments 满足 remote_mysql_requires_identity_verified_tls 的预期契约
    assert "test-private-password" not in arguments


def test_insufficient_staging_space_fails_before_target_connection(
    recovery_case: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lack of recovery disk space cannot create a partial target database."""

    # Only the free-space observation is replaced; manifest authentication remains real.
    from types import SimpleNamespace

    # 为 insufficient_staging_space_fails_before_target_connection 准备 (plan, key, directory, target) 场景数据
    plan, key, directory, target = recovery_case
    # 为 insufficient_staging_space_fails_before_target_connection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bundle.shutil, "disk_usage", lambda path: SimpleNamespace(free=0))
    # 为 insufficient_staging_space_fails_before_target_connection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bundle, "require_empty_target", lambda *args: pytest.fail("no target access"))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 insufficient_staging_space_fails_before_target_connection 通过
    with pytest.raises(backup.BackupSecurityError, match="free space"):
        # 调用 bundle.restore_bundle 完成 test_insufficient_staging_space_fails_before_target_connection 此阶段的边界操作
        bundle.restore_bundle(directory, key, target, confirm_target=f"{TARGET_UUID}/{plan.source.database}")
    # 核对 target.destination_directory.exists 满足 insufficient_staging_space_fails_before_target_connection 的预期契约
    assert not target.destination_directory.exists()


def test_custom_backup_key_id_requires_matching_recovery_metadata(recovery_case: Any) -> None:
    """Equal key bytes without a custom key-id sidecar cannot be declared restorable."""
    # The restore loader also checks key_id; the backup preflight must validate that exact recovery behavior.
    plan, key, _directory, _target = recovery_case
    # 为 custom_backup_key_id_requires_matching_recovery_metadata 准备 custom 场景数据
    custom = replace(key, key_id="custom-backup-key-v1")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 custom_backup_key_id_requires_matching_recovery_metadata 通过
    with pytest.raises(backup.BackupAuthenticationError, match="key-id"):
        # 调用 bundle.create_bundle 完成 test_custom_backup_key_id_requires_matching_recovery_metadata 此阶段的边界操作
        bundle.create_bundle(plan, custom, confirm_quiesced=plan.source.database)
