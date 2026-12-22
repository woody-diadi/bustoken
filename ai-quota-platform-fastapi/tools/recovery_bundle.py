"""Authenticated, streamed database/file bundles for maintenance-window recovery."""

# The ordinary bundle contains encrypted data and signed metadata, never its own decryption key.
from __future__ import annotations

# 装配 base64 依赖，使 recovery_bundle 使用标准接口完成其职责
import base64

# 装配 asdict 依赖，使 recovery_bundle 使用标准接口完成其职责
from dataclasses import asdict

# 装配 UTC, datetime 依赖，使 recovery_bundle 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 recovery_bundle 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 recovery_bundle 使用标准接口完成其职责
import hmac

# 装配 os 依赖，使 recovery_bundle 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 recovery_bundle 使用标准接口完成其职责
from pathlib import Path

# 装配 secrets 依赖，使 recovery_bundle 使用标准接口完成其职责
import secrets

# 装配 shutil 依赖，使 recovery_bundle 使用标准接口完成其职责
import shutil

# 装配 tempfile 依赖，使 recovery_bundle 使用标准接口完成其职责
import tempfile

# 装配 time 依赖，使 recovery_bundle 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 recovery_bundle 使用标准接口完成其职责
from typing import Any

# 装配 backup 依赖，使 recovery_bundle 使用标准接口完成其职责
from tools import database_backup as backup

# 装配 restore 依赖，使 recovery_bundle 使用标准接口完成其职责
from tools import database_restore as restore

# 复用共享边界 tools.recovery_mysql，避免在本模块复制其规则
from tools.recovery_mysql import database_inventory, require_empty_target, server_identity

# 复用共享边界 tools.recovery_plan，避免在本模块复制其规则
from tools.recovery_plan import (
    MAX_FILES,
    MAX_METADATA_BYTES,
    RESOURCE_NAMES,
    BackupPlan,
    RestorePlan,
    canonical,
    disjoint,
    portable_relative,
    read_metadata,
    require_external,
    safe_path,
    secret_fingerprint,
    validate_secret_copies,
)

# 复用共享边界 tools.recovery_secrets，避免在本模块复制其规则
from tools.recovery_secrets import validate_application_secrets, validate_material_scope


# This identifier belongs to the recovery manifest. Encrypted streams carry their own format.
FORMAT = "bustoken-recovery-bundle/v1"


def utc_now() -> str:
    """Return an unambiguous UTC timestamp for recovery evidence."""
    # Recovery point and elapsed duration are distinct fields.
    return datetime.now(UTC).isoformat(timespec="microseconds")


def seal(payload: dict[str, Any], key: backup.BackupKey) -> dict[str, Any]:
    """Authenticate all artifact identities, exclusions and recovery metadata together."""
    # Domain separation prevents a file/metadata substitution across bundle purposes.
    signature = hmac.new(key.material, b"bustoken-recovery-manifest/v1\0" + canonical(payload), hashlib.sha256)
    # 将 payload、signature.hexdigest 交还调用方，作为 seal 的处理结果
    return {"payload": payload, "signature": signature.hexdigest()}


def write_json(path: Path, value: dict[str, Any]) -> None:
    """Exclusively persist bounded evidence without replacing an existing artifact."""
    # A completion marker is written only after every artifact and verification succeeds.
    encoded = canonical(value)
    # 用 MAX_METADATA_BYTES、len、encoded 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(encoded) > MAX_METADATA_BYTES:
        # 终止 write_json 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("bundle metadata exceeds its size budget")
    # 把资源使用限定在 path.open('xb') 内，退出时交还上下文管理器收尾
    with path.open("xb") as target:
        # 通过 target.write 交付 write_json 的输出，使调用方或后续步骤取得结果
        target.write(encoded)
        # 调用 target.flush 执行其约定操作
        target.flush()
        # 调用 os.fsync 完成 write_json 此阶段的边界操作
        os.fsync(target.fileno())


def source_files(plan: BackupPlan) -> tuple[list[tuple[str, str, Path, tuple[int, ...]]], list[str]]:
    """Enumerate regular files and empty directories with a fixed entry budget."""
    # Reject overlapping roots and secrets nested in an included directory before encryption.
    roots = [safe_path(item.path, must_exist=True) for item in plan.resources.values() if item.path is not None]
    # 经 safe_path 取得 output，供 source_files 后续步骤使用
    output = safe_path(plan.output_directory, must_exist=True)
    # 调用 require_external 完成 source_files 此阶段的边界操作
    require_external(output)
    # 为 source_files 固定 forbidden 的成员与顺序，后续处理以此集合为边界
    forbidden = [
        output,
        *(safe_path(x.source, must_exist=True) for x in plan.secrets.values()),
        *(safe_path(x.recovery_copy, must_exist=True) for x in plan.secrets.values()),
    ]
    # 逐轮处理 enumerate、roots，使 source_files 按声明的范围推进
    for i, root in enumerate(roots):
        # 用 any、other、disjoint、root、forbidden 守住此处前置约束，不满足合法路径时立即拒绝继续
        if any(not disjoint(root, other) for other in [*roots[:i], *forbidden]):
            # 终止 source_files 此条失败路径，将异常交给调用方决定后续处理
            raise backup.BackupSecurityError("resource directories overlap each other, secrets or backup output")
    # 为 source_files 固定 files 的成员与顺序，后续处理以此集合为边界
    files: list[tuple[str, str, Path, tuple[int, ...]]] = []
    # 为 source_files 固定 directories 的成员与顺序，后续处理以此集合为边界
    directories: list[str] = []
    # 经 set 取得 names，供 source_files 后续步骤使用
    names: set[str] = set()

    # 定义函数 walk_error，接收 error
    def walk_error(error: OSError) -> None:
        # 默认 os.walk 会跳过不可读目录；完整备份必须明确失败。
        raise backup.BackupSecurityError("resource directory could not be read") from error

    # 逐轮处理 sorted、plan.resources.items，使 source_files 按声明的范围推进
    for label, resource in sorted(plan.resources.items()):
        # 依据 resource.path 区分处理路径，保证 source_files 只执行适用分支
        if resource.path is None:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 resource.path.resolve 取得 root，供 source_files 后续步骤使用
        root = resource.path.resolve()
        # os.walk does not follow symlinks; safe_path also rejects junctions before descending.
        for current, folders, leaves in os.walk(root, onerror=walk_error):
            # 调用 folders.sort 完成 source_files 此阶段的边界操作
            folders.sort()
            # 调用 leaves.sort 完成 source_files 此阶段的边界操作
            leaves.sort()
            # 逐轮处理 Path、current、x、folders、leaves，使 source_files 按声明的范围推进
            for item in [Path(current), *(Path(current) / x for x in folders), *(Path(current) / x for x in leaves)]:
                # 调用 safe_path 完成 source_files 此阶段的边界操作
                safe_path(item, must_exist=True)
            # 经 Path(…).relative_to(…).as_posix 取得 relative_dir，供 source_files 后续步骤使用
            relative_dir = Path(current).relative_to(root).as_posix()
            # 保存 directory 的阶段状态，供 source_files 后续判断与输出复用
            directory = label if relative_dir == "." else f"{label}/{relative_dir}"
            # 调用 portable_relative 完成 source_files 此阶段的边界操作
            portable_relative(directory)
            # 用 names、directory.casefold 守住此处前置约束，不满足合法路径时立即拒绝继续
            if directory.casefold() in names:
                # 终止 source_files 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("case-colliding directory paths cannot be restored portably")
            # 通过 names.add 维护 source_files 的阶段集合，使后续成员处理基于最新状态
            names.add(directory.casefold())
            # 通过 directories.append 维护 source_files 的阶段集合，使后续成员处理基于最新状态
            directories.append(directory)
            # 逐轮处理 leaves，使 source_files 按声明的范围推进
            for leaf in leaves:
                # 保存 path 的阶段状态，供 source_files 后续判断与输出复用
                path = Path(current) / leaf
                # 经 path.relative_to(…).as_posix 取得 relative，供 source_files 后续步骤使用
                relative = path.relative_to(root).as_posix()
                # 保存 name 的阶段状态，供 source_files 后续判断与输出复用
                name = f"{label}/{relative}"
                # 调用 portable_relative 完成 source_files 此阶段的边界操作
                portable_relative(name)
                # 用 names、name.casefold 守住此处前置约束，不满足合法路径时立即拒绝继续
                if name.casefold() in names:
                    # 终止 source_files 此条失败路径，将异常交给调用方决定后续处理
                    raise backup.BackupSecurityError("case-colliding file paths cannot be restored portably")
                # 通过 names.add 维护 source_files 的阶段集合，使后续成员处理基于最新状态
                names.add(name.casefold())
                # 经 path.stat 取得 stat，供 source_files 后续步骤使用
                stat = path.stat()
                # 用 stat.st_nlink、path.is_file 守住此处前置约束，不满足合法路径时立即拒绝继续
                if not path.is_file() or stat.st_nlink != 1:
                    # 终止 source_files 此条失败路径，将异常交给调用方决定后续处理
                    raise backup.BackupSecurityError("only ordinary, non-hardlinked files are supported")
                # 通过 files.append 维护 source_files 的阶段集合，使后续成员处理基于最新状态
                files.append((label, relative, path, (stat.st_size, stat.st_mtime_ns, stat.st_ino, stat.st_dev)))
            # 用 MAX_FILES、len、files、directories 守住此处前置约束，不满足合法路径时立即拒绝继续
            if len(files) + len(directories) > MAX_FILES:
                # 终止 source_files 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("file/directory count budget exceeded")
    # 将 files、directories 交还调用方，作为 source_files 的处理结果
    return files, directories


def artifact_metadata(encrypted: backup.EncryptedStreamResult, filename: str, destination: str) -> dict[str, Any]:
    """Describe one ciphertext; the outer signature binds its intended restore location."""
    # Binary AEAD fields are represented explicitly, never interpolated into SQL or paths.
    result = asdict(encrypted)
    # 经 base64.b64encode(…).decode 取得 result['nonce']，供 artifact_metadata 后续步骤使用
    result["nonce"] = base64.b64encode(encrypted.nonce).decode()
    # 经 base64.b64encode(…).decode 取得 result['tag']，供 artifact_metadata 后续步骤使用
    result["tag"] = base64.b64encode(encrypted.tag).decode()
    # 将 result、filename、destination 交还调用方，作为 artifact_metadata 的处理结果
    return {**result, "filename": filename, "destination": destination}


def package_for(root: Path, manifest: dict[str, Any], item: dict[str, Any]) -> restore.RestorePackage:
    """Adapt a signed bundle artifact to the shared authenticated streaming reader."""
    # Canonical v1 AAD is retained for every stream; the outer signature binds stream membership.
    aad = backup.canonical_backup_aad(
        backup.backup_aad_fields(
            database=manifest["database"],
            created_at=manifest["started_at"],
            key_id=manifest["key_id"],
        )
    )
    # 将 restore.RestorePackage、root、aad、item、manifest 交还调用方，作为 package_for 的处理结果
    return restore.RestorePackage(
        ciphertext_path=root / item["filename"],
        key_id=manifest["key_id"],
        aad=aad,
        nonce=restore._decode_base64(item["nonce"], label="nonce", expected_length=12),
        tag=restore._decode_base64(item["tag"], label="tag", expected_length=16),
        plaintext_sha256=restore._require_sha256(item["plaintext_sha256"], label="plaintext"),
        ciphertext_sha256=restore._require_sha256(item["ciphertext_sha256"], label="ciphertext"),
        plaintext_bytes=restore._require_nonnegative_int(item["plaintext_bytes"], label="plaintext"),
        ciphertext_bytes=restore._require_nonnegative_int(item["ciphertext_bytes"], label="ciphertext"),
    )


def create_bundle(plan: BackupPlan, key: backup.BackupKey, *, confirm_quiesced: str) -> dict[str, Any]:
    """Produce a complete encrypted bundle during an operator-established maintenance window."""
    # A confirmation records the maintenance prerequisite; this command does not stop running services.
    if confirm_quiesced != plan.source.database:
        # 终止 create_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("confirm-quiesced must exactly match the source database")
    # 用 backup.DISALLOWED_DATABASES、plan.source.database.lower 守住此处前置约束，不满足合法路径时立即拒绝继续
    if plan.source.database.lower() in backup.DISALLOWED_DATABASES:
        # 终止 create_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("refusing protected source database")
    # 调用 validate_material_scope 完成 create_bundle 此阶段的边界操作
    validate_material_scope(plan)
    # 经 source_files 取得 (files, directories)，供 create_bundle 后续步骤使用
    files, directories = source_files(plan)
    # 用 any、disjoint、key.source_path、plan.output_directory.resolve、item 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not disjoint(key.source_path, plan.output_directory.resolve()) or any(
        not disjoint(key.source_path, item.path.resolve()) for item in plan.resources.values() if item.path is not None
    ):
        # 终止 create_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("backup key must be outside data roots and backup output")
    # 备份密钥丢失同样会使整个包不可恢复，因此也先核对独立副本。
    recovery_key_path = safe_path(plan.backup_key_recovery_file, must_exist=True)
    # 用 recovery_key_path.samefile、key.source_path、any、disjoint、plan.out… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (
        recovery_key_path.samefile(key.source_path)
        or not disjoint(recovery_key_path, plan.output_directory.resolve())
        or any(
            not disjoint(recovery_key_path, item.path.resolve())
            for item in plan.resources.values()
            if item.path is not None
        )
    ):
        # 终止 create_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("backup key recovery copy must be independently held")
    # 经 backup.load_backup_key 取得 recovered_key，供 create_bundle 后续步骤使用
    recovered_key = backup.load_backup_key(recovery_key_path, environ={})
    # 用 recovered_key.key_id、key.key_id、hmac.compare_digest、recovered_ke… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if recovered_key.key_id != key.key_id or not hmac.compare_digest(recovered_key.material, key.material):
        # 终止 create_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupAuthenticationError("backup key recovery copy or its key-id metadata does not match")
    # 经 validate_secret_copies 取得 secret_hashes，供 create_bundle 后续步骤使用
    secret_hashes = validate_secret_copies(plan, key)
    # 经 utc_now 取得 started，供 create_bundle 后续步骤使用
    started = utc_now()
    # 为 timer 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
    timer = time.monotonic()
    # 经 backup.canonical_backup_aad 取得 aad，供 create_bundle 后续步骤使用
    aad = backup.canonical_backup_aad(
        backup.backup_aad_fields(
            database=plan.source.database,
            created_at=started,
            key_id=key.key_id,
        )
    )
    # Incomplete directories never receive manifest.json and therefore cannot be restored as complete.
    directory = plan.output_directory / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{secrets.token_hex(8)}"
    # 调用 directory.mkdir 完成 create_bundle 此阶段的边界操作
    directory.mkdir(mode=0o700)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 backup.use_connection(plan.source.connection()) 内，退出时交还上下文管理器收尾
        with backup.use_connection(plan.source.connection()):
            # 经 server_identity 取得 identity，供 create_bundle 后续步骤使用
            identity = server_identity()
            # 经 database_inventory 取得 before，供 create_bundle 后续步骤使用
            before = database_inventory(plan.source.database)
            # 在源库上先验证恢复副本能解开所有历史密文，再开始生成备份包。
            crypto = validate_application_secrets(
                plan.source.database,
                {name: item.recovery_copy for name, item in plan.secrets.items()},
            )
            # 为 create_bundle 固定 artifacts 的成员与顺序，后续处理以此集合为边界
            artifacts = []
            # 保存 filename 的阶段状态，供 create_bundle 后续判断与输出复用
            filename = "00000000.aes256gcm"
            # 经 backup._dump_database_encrypted 取得 encrypted，供 create_bundle 后续步骤使用
            encrypted = backup._dump_database_encrypted(
                plan.source.database,
                directory / filename,
                backup_key=key,
                aad=aad,
                max_bytes=plan.max_total_bytes,
            )
            # 保存 total 的阶段状态，供 create_bundle 后续判断与输出复用
            total = encrypted.plaintext_bytes
            # 通过 artifacts.append 维护 create_bundle 的阶段集合，使后续成员处理基于最新状态
            artifacts.append(artifact_metadata(encrypted, filename, "database"))
            # 逐轮处理 enumerate、files，使 create_bundle 按声明的范围推进
            for index, (label, relative, path, state) in enumerate(files, 1):
                # 保存 filename 的阶段状态，供 create_bundle 后续判断与输出复用
                filename = f"{index:08d}.aes256gcm"
                # Enforce the aggregate limit while streaming, including files that grow mid-read.
                with path.open("rb") as source, (directory / filename).open("xb") as target:
                    # 经 backup.encrypt_stream 取得 encrypted，供 create_bundle 后续步骤使用
                    encrypted = backup.encrypt_stream(
                        source,
                        target,
                        key=key,
                        aad=aad,
                        max_bytes=plan.max_total_bytes - total,
                    )
                    # 调用 target.flush 执行其约定操作
                    target.flush()
                    # 调用 os.fsync 完成 create_bundle 此阶段的边界操作
                    os.fsync(target.fileno())
                # 推进 total 的累计状态，让后续判定包含本轮处理结果
                total += encrypted.plaintext_bytes
                # 用 encrypted.plaintext_bytes、state 守住此处前置约束，不满足合法路径时立即拒绝继续
                if encrypted.plaintext_bytes != state[0]:
                    # 终止 create_bundle 此条失败路径，将异常交给调用方决定后续处理
                    raise backup.BackupSecurityError("source file changed during backup")
                # 通过 artifacts.append 维护 create_bundle 的阶段集合，使后续成员处理基于最新状态
                artifacts.append(artifact_metadata(encrypted, filename, f"{label}/{relative}"))
            # Compare both inventory and directory membership after collection; never label changed input complete.
            if source_files(plan) != (files, directories) or database_inventory(plan.source.database) != before:
                # 终止 create_bundle 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("source changed during maintenance backup")
            # 用 secret_hashes、validate_secret_copies、plan、key 守住此处前置约束，不满足合法路径时立即拒绝继续
            if validate_secret_copies(plan, key) != secret_hashes:
                # 终止 create_bundle 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("secret material changed during backup")
        # 为 create_bundle 固定 manifest 的成员与顺序，后续处理以此集合为边界
        manifest = {
            "format": FORMAT,
            "database": plan.source.database,
            "key_id": key.key_id,
            "source": identity,
            "started_at": started,
            "completed_at": utc_now(),
            "elapsed_seconds": round(time.monotonic() - timer, 3),
            "code_revision": plan.code_revision,
            "consistency": "operator_quiesced_with_before_after_fingerprints",
            "database_inventory": before,
            "secret_fingerprints": secret_hashes,
            "crypto_inventory": crypto,
            "source_roots": [str(x.path.resolve()) for x in plan.resources.values() if x.path is not None],
            "omissions": {name: item.omitted_reason for name, item in plan.resources.items() if item.path is None},
            "directories": directories,
            "artifacts": artifacts,
            "total_plaintext_bytes": total,
        }
        # Read back every stream before publishing the signed completion manifest.
        for item in artifacts:
            # 经 package_for 取得 package，供 create_bundle 后续步骤使用
            package = package_for(directory, manifest, item)
            # 在 restore._locked_ciphertext(package.ciphertext_pat… 的协调范围内处理共享状态，避免未受控的并发交错
            with restore._locked_ciphertext(package.ciphertext_path) as source:
                # 调用 restore._verify_encrypted_backup 完成 create_bundle 此阶段的边界操作
                restore._verify_encrypted_backup(source, package=package, backup_key=key)
        # 调用 write_json 完成 create_bundle 此阶段的边界操作
        write_json(directory / "manifest.json", seal(manifest, key))
        # 将 started、str、directory、len、artifacts 交还调用方，作为 create_bundle 的处理结果
        return {
            "backup_directory": str(directory),
            "file_count": len(artifacts),
            "recovery_point": started,
            "elapsed_seconds": manifest["elapsed_seconds"],
            "status": "backup_verified",
            "omissions": manifest["omissions"],
        }
    # 捕获此处列出的异常，按该分支的规则处理失败
    except BaseException:
        # Only delete files in the newly owned directory, with a fresh absolute containment check.
        resolved = safe_path(directory, must_exist=True)
        # 用 resolved.parent、plan.output_directory.resolve 守住此处前置约束，不满足合法路径时立即拒绝继续
        if resolved.parent != plan.output_directory.resolve():
            # 终止 create_bundle 此条失败路径，将异常交给调用方决定后续处理
            raise backup.BackupSecurityError("refusing unsafe incomplete-backup cleanup") from None
        # 调用 shutil.rmtree 完成 create_bundle 此阶段的边界操作
        shutil.rmtree(resolved)
        # 终止 create_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise


def load_manifest(directory: Path, key: backup.BackupKey) -> dict[str, Any]:
    """Authenticate the manifest and validate every relative destination before any restore write."""
    # Bounded parsing precedes authentication; the signature covers inventories and omissions too.
    root = safe_path(directory, must_exist=True)
    # 经 read_metadata 取得 signed，供 load_manifest 后续步骤使用
    signed = read_metadata(root / "manifest.json")
    # 经 signed.get 取得 value，供 load_manifest 后续步骤使用
    value = signed.get("payload")
    # 用 isinstance、value、dict、str、signed.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(value, dict) or not isinstance(signed.get("signature"), str):
        # 终止 load_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("invalid signed manifest")
    # 用 hmac.compare_digest、signed、seal、value、key 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not hmac.compare_digest(seal(value, key)["signature"], signed["signature"]):
        # 终止 load_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupAuthenticationError("bundle manifest authentication failed")
    # 用 FORMAT、key.key_id、value.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if value.get("format") != FORMAT or value.get("key_id") != key.key_id:
        # 终止 load_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("unsupported bundle or wrong backup key identifier")
    # Require exactly one SQL stream and unique portable paths; reject malicious signed metadata too.
    artifacts = value.get("artifacts")
    # 经 value.get 取得 directories，供 load_manifest 后续步骤使用
    directories = value.get("directories")
    # 用 artifacts、isinstance、list、directories 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(artifacts, list) or not artifacts or not isinstance(directories, list):
        # 终止 load_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("bundle artifacts/directories are missing")
    # 用 MAX_FILES、len、artifacts、directories 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(artifacts) + len(directories) > MAX_FILES + 1:
        # 终止 load_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("bundle entry budget exceeded")
    # 经 set 取得 names，供 load_manifest 后续步骤使用
    names: set[str] = set()
    # 逐轮处理 directories，使 load_manifest 按声明的范围推进
    for directory_name in directories:
        # 调用 portable_relative 完成 load_manifest 此阶段的边界操作
        portable_relative(directory_name)
        # 用 RESOURCE_NAMES、names、directory_name.casefold、directory_name.split 守住此处前置约束，不满足合法路径时立即拒绝继续
        if directory_name.split("/")[0] not in RESOURCE_NAMES or directory_name.casefold() in names:
            # 终止 load_manifest 此条失败路径，将异常交给调用方决定后续处理
            raise backup.BackupSecurityError("invalid or duplicate directory")
        # 通过 names.add 维护 load_manifest 的阶段集合，使后续成员处理基于最新状态
        names.add(directory_name.casefold())
    # 保存 total 的阶段状态，供 load_manifest 后续判断与输出复用
    total = 0
    # 逐轮处理 enumerate、artifacts，使 load_manifest 按声明的范围推进
    for index, item in enumerate(artifacts):
        # 用 item.get、index 守住此处前置约束，不满足合法路径时立即拒绝继续
        if item.get("filename") != f"{index:08d}.aes256gcm":
            # 终止 load_manifest 此条失败路径，将异常交给调用方决定后续处理
            raise backup.BackupSecurityError("invalid artifact filename or order")
        # 经 item.get 取得 destination，供 load_manifest 后续步骤使用
        destination = item.get("destination", "")
        # 依据 index 区分处理路径，保证 load_manifest 只执行适用分支
        if index == 0:
            # 用 destination 守住此处前置约束，不满足合法路径时立即拒绝继续
            if destination != "database":
                # 终止 load_manifest 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("first artifact must be the database")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 经 portable_relative 取得 relative，供 load_manifest 后续步骤使用
            relative = portable_relative(destination)
            # 用 RESOURCE_NAMES、len、relative.parts 守住此处前置约束，不满足合法路径时立即拒绝继续
            if len(relative.parts) < 2 or relative.parts[0] not in RESOURCE_NAMES:
                # 终止 load_manifest 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("file destination escapes declared resources")
            # 用 names、destination.casefold、str(…).casefold、str、relative.parent 守住此处前置约束，不满足合法路径时立即拒绝继续
            if destination.casefold() in names or str(relative.parent).casefold() not in names:
                # 终止 load_manifest 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("duplicate file or undeclared parent directory")
            # 通过 names.add 维护 load_manifest 的阶段集合，使后续成员处理基于最新状态
            names.add(destination.casefold())
        # 经 package_for 取得 package，供 load_manifest 后续步骤使用
        package = package_for(root, value, item)
        # 推进 total 的累计状态，让后续判定包含本轮处理结果
        total += package.plaintext_bytes
    # 用 total、value.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if total != value.get("total_plaintext_bytes"):
        # 终止 load_manifest 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("bundle total size does not match")
    # 将 value 交还调用方，作为 load_manifest 的处理结果
    return value


def verify_bundle(directory: Path, key: backup.BackupKey, secret_files: dict[str, Path]) -> dict[str, Any]:
    """Verify every data artifact and external recovery secret without touching a database."""
    # Exact label coverage prevents accidentally omitting a historical keyring/configuration file.
    root = safe_path(directory, must_exist=True)
    # 经 load_manifest 取得 manifest，供 verify_bundle 后续步骤使用
    manifest = load_manifest(root, key)
    # 经 manifest.get 取得 expected，供 verify_bundle 后续步骤使用
    expected = manifest.get("secret_fingerprints")
    # 用 isinstance、expected、dict、set、secret_files 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(expected, dict) or set(expected) != set(secret_files):
        # 终止 verify_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("recovery secret file inventory does not match")
    # 逐轮处理 secret_files.items，使 verify_bundle 按声明的范围推进
    for label, path in secret_files.items():
        # 用 hmac.compare_digest、secret_fingerprint、path、key、expected 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not hmac.compare_digest(secret_fingerprint(path, key), expected[label]):
            # 终止 verify_bundle 此条失败路径，将异常交给调用方决定后续处理
            raise backup.BackupAuthenticationError("recovery secret material does not match the backup")
    # 逐轮处理 manifest，使 verify_bundle 按声明的范围推进
    for item in manifest["artifacts"]:
        # 经 package_for 取得 package，供 verify_bundle 后续步骤使用
        package = package_for(root, manifest, item)
        # 经 safe_path 取得 path，供 verify_bundle 后续步骤使用
        path = safe_path(package.ciphertext_path, must_exist=True)
        # 用 path.stat(…).st_size、package.ciphertext_bytes、path.stat 守住此处前置约束，不满足合法路径时立即拒绝继续
        if path.stat().st_size != package.ciphertext_bytes:
            # 终止 verify_bundle 此条失败路径，将异常交给调用方决定后续处理
            raise backup.BackupAuthenticationError("ciphertext file length mismatch")
        # 在 restore._locked_ciphertext(path) 的协调范围内处理共享状态，避免未受控的并发交错
        with restore._locked_ciphertext(path) as source:
            # 调用 restore._verify_encrypted_backup 完成 verify_bundle 此阶段的边界操作
            restore._verify_encrypted_backup(source, package=package, backup_key=key)
    # 将 manifest 交还调用方，作为 verify_bundle 的处理结果
    return manifest


def restore_bundle(
    directory: Path,
    key: backup.BackupKey,
    plan: RestorePlan,
    *,
    confirm_target: str,
) -> dict[str, Any]:
    """Restore verified data into a different, empty MySQL instance and a new private file directory."""
    # A target acknowledgment is separate from the source maintenance acknowledgment.
    expected_confirmation = f"{plan.expected_server_uuid}/{plan.target.database}"
    # 用 confirm_target、expected_confirmation 守住此处前置约束，不满足合法路径时立即拒绝继续
    if confirm_target != expected_confirmation:
        # 终止 restore_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("confirm-target must match target server UUID/database")
    # 经 safe_path 取得 destination，供 restore_bundle 后续步骤使用
    destination = safe_path(plan.destination_directory, must_exist=False)
    # 调用 require_external 完成 restore_bundle 此阶段的边界操作
    require_external(destination)
    # 经 safe_path 取得 root，供 restore_bundle 后续步骤使用
    root = safe_path(directory, must_exist=True)
    # 用 destination.exists、destination.parent.is_dir、disjoint、root 守住此处前置约束，不满足合法路径时立即拒绝继续
    if destination.exists() or not destination.parent.is_dir() or not disjoint(destination, root):
        # 终止 restore_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("restore destination must be absent with an existing independent parent")
    # 经 load_manifest 取得 manifest，供 restore_bundle 后续步骤使用
    manifest = load_manifest(root, key)
    # 用 plan.target.database、manifest 守住此处前置约束，不满足合法路径时立即拒绝继续
    if manifest["database"] != plan.target.database:
        # 终止 restore_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("restore database name must match; SQL is never rewritten")
    # 逐轮处理 manifest，使 restore_bundle 按声明的范围推进
    for source_root in manifest["source_roots"]:
        # 用 disjoint、destination、Path(…).resolve、Path、source_root 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not disjoint(destination, Path(source_root).resolve()):
            # 终止 restore_bundle 此条失败路径，将异常交给调用方决定后续处理
            raise backup.BackupSecurityError("restore directory overlaps source data")
    # 用 any、path、disjoint、destination、key.source_path 守住此处前置约束，不满足合法路径时立即拒绝继续
    if any(not disjoint(destination, path.resolve()) for path in [key.source_path, *plan.secret_files.values()]):
        # 终止 restore_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("restore directory overlaps secret material")
    # 保存 required_space 的阶段状态，供 restore_bundle 后续判断与输出复用
    required_space = manifest["total_plaintext_bytes"] * 2
    # 用 shutil.disk_usage(…).free、required_space、shutil.disk_usage、desti… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if shutil.disk_usage(destination.parent).free < required_space:
        # 终止 restore_bundle 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("insufficient free space for recovery staging and files")
    # 为 timer 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
    timer = time.monotonic()
    # Copy only ciphertext into private staging to keep verified bytes stable across verification and import.
    with tempfile.TemporaryDirectory(prefix=".bustoken-restore-", dir=destination.parent) as temporary:
        # 经 Path 取得 stage，供 restore_bundle 后续步骤使用
        stage = Path(temporary)
        # 用 stage.resolve(…).parent、destination.parent.resolve、stage.resolve 守住此处前置约束，不满足合法路径时立即拒绝继续
        if stage.resolve().parent != destination.parent.resolve():
            # 终止 restore_bundle 此条失败路径，将异常交给调用方决定后续处理
            raise backup.BackupSecurityError("invalid staging location")
        # 逐轮处理 manifest，使 restore_bundle 按声明的范围推进
        for item in manifest["artifacts"]:
            # 经 safe_path 取得 source_path，供 restore_bundle 后续步骤使用
            source_path = safe_path(root / item["filename"], must_exist=True)
            # 把资源使用限定在 source_path.open('rb'), (stage / item['filename']).open('xb') 内，退出时交还上下文管理器收尾
            with source_path.open("rb") as source, (stage / item["filename"]).open("xb") as target:
                # 保存 copied 的阶段状态，供 restore_bundle 后续判断与输出复用
                copied = 0
                # 逐轮处理 chunk、source.read，使 restore_bundle 按声明的范围推进
                while chunk := source.read(1024 * 1024):
                    # 推进 copied 的累计状态，让后续判定包含本轮处理结果
                    copied += len(chunk)
                    # 用 copied、item 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if copied > item["ciphertext_bytes"]:
                        # 终止 restore_bundle 此条失败路径，将异常交给调用方决定后续处理
                        raise backup.BackupAuthenticationError("ciphertext changed while staging")
                    # 通过 target.write 交付 restore_bundle 的输出，使调用方或后续步骤取得结果
                    target.write(chunk)
        # 调用 write_json 完成 restore_bundle 此阶段的边界操作
        write_json(stage / "manifest.json", seal(manifest, key))
        # 经 verify_bundle 取得 verified，供 restore_bundle 后续步骤使用
        verified = verify_bundle(stage, key, plan.secret_files)
        # 把资源使用限定在 backup.use_connection(plan.target.connection()) 内，退出时交还上下文管理器收尾
        with backup.use_connection(plan.target.connection()):
            # 经 require_empty_target 取得 identity，供 restore_bundle 后续步骤使用
            identity = require_empty_target(plan.target, plan.expected_server_uuid, manifest["source"]["server_uuid"])
            # Target writes start only after all files/secrets authenticate and identity checks pass.
            destination.mkdir(mode=0o700)
            # 调用 write_json 完成 restore_bundle 此阶段的边界操作
            write_json(
                destination / "restore-started.json",
                {
                    "status": "incomplete",
                    "source_backup_time": manifest["started_at"],
                    "target": identity,
                },
            )
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 经 backup._find_mysql_tool 取得 mysql，供 restore_bundle 后续步骤使用
                mysql = backup._find_mysql_tool("mysql")
                # 调用 backup._run_sql 完成 restore_bundle 此阶段的边界操作
                backup._run_sql(
                    mysql, f"CREATE DATABASE `{plan.target.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
                )
                # 经 package_for 取得 package，供 restore_bundle 后续步骤使用
                package = package_for(stage, verified, verified["artifacts"][0])
                # 在 restore._locked_ciphertext(package.ciphertext_pat… 的协调范围内处理共享状态，避免未受控的并发交错
                with restore._locked_ciphertext(package.ciphertext_path) as source:
                    # 调用 restore._restore_to_mysql 完成 restore_bundle 此阶段的边界操作
                    restore._restore_to_mysql(
                        source, package=package, backup_key=key, mysql=mysql, database=plan.target.database
                    )
                # 逐轮处理 verified，使 restore_bundle 按声明的范围推进
                for name in verified["directories"]:
                    # 调用 BinOp.mkdir 完成 restore_bundle 此阶段的边界操作
                    (destination / name).mkdir(parents=True, exist_ok=True, mode=0o700)
                # 逐轮处理 verified，使 restore_bundle 按声明的范围推进
                for item in verified["artifacts"][1:]:
                    # 经 package_for 取得 package，供 restore_bundle 后续步骤使用
                    package = package_for(stage, verified, item)
                    # 把资源使用限定在 package.ciphertext_path.open('rb'), (destination / item['destination']).open('xb') 内，退出时…
                    with (
                        package.ciphertext_path.open("rb") as source,
                        (destination / item["destination"]).open("xb") as target,
                    ):
                        # 经 backup.decrypt_stream 取得 actual，供 restore_bundle 后续步骤使用
                        actual = backup.decrypt_stream(
                            source,
                            key=key,
                            aad=package.aad,
                            nonce=package.nonce,
                            tag=package.tag,
                            destination=target,
                        )
                        # 调用 restore._assert_integrity 完成 restore_bundle 此阶段的边界操作
                        restore._assert_integrity(package, actual)
                        # 调用 target.flush 执行其约定操作
                        target.flush()
                        # 调用 os.fsync 完成 restore_bundle 此阶段的边界操作
                        os.fsync(target.fileno())
                # This verifies every table row/definition, including ledger and balance projections.
                if database_inventory(plan.target.database) != manifest["database_inventory"]:
                    # 终止 restore_bundle 此条失败路径，将异常交给调用方决定后续处理
                    raise backup.BackupAuthenticationError("restored database does not match backup inventory")
                # 在恢复库重新执行真实解密，防止只恢复表数据却遗漏历史密钥。
                crypto = validate_application_secrets(plan.target.database, plan.secret_files)
                # 用 crypto、manifest 守住此处前置约束，不满足合法路径时立即拒绝继续
                if crypto != manifest["crypto_inventory"]:
                    # 终止 restore_bundle 此条失败路径，将异常交给调用方决定后续处理
                    raise backup.BackupAuthenticationError("restored cryptographic inventory does not match")
                # 为 restore_bundle 固定 result 的成员与顺序，后续处理以此集合为边界
                result = {
                    "crypto_inventory": crypto,
                    "status": "data_verified_application_acceptance_required",
                    "backup_started_at": manifest["started_at"],
                    "restored_at": utc_now(),
                    "elapsed_seconds": round(time.monotonic() - timer, 3),
                    "target_server_uuid": identity["server_uuid"],
                    "database": plan.target.database,
                    "table_count": len(manifest["database_inventory"]),
                    "file_count": len(manifest["artifacts"]) - 1,
                    "code_revision": manifest["code_revision"],
                    "omissions": manifest["omissions"],
                }
                # 调用 write_json 完成 restore_bundle 此阶段的边界操作
                write_json(destination / "restore-verified.json", result)
                # 将 result 交还调用方，作为 restore_bundle 的处理结果
                return result
            # 捕获此处列出的异常，按该分支的规则处理失败
            except BaseException as exc:
                # Preserve partial targets for diagnosis; never DROP or publish them as a completed recovery.
                write_json(destination / "restore-failed.json", {"status": "failed", "error_type": type(exc).__name__})
                # 终止 restore_bundle 此条失败路径，将异常交给调用方决定后续处理
                raise
