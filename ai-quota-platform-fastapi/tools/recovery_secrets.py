"""Read-only validation of restored local keyrings, credential envelopes and access-key peppers."""

# This module never logs decrypted values or changes application/global environment configuration.
from __future__ import annotations

# 装配 asyncio 依赖，使 recovery_secrets 使用标准接口完成其职责
import asyncio

# 装配 UTC 依赖，使 recovery_secrets 使用标准接口完成其职责
from datetime import UTC

# 装配 hmac 依赖，使 recovery_secrets 使用标准接口完成其职责
import hmac

# 装配 StringIO 依赖，使 recovery_secrets 使用标准接口完成其职责
from io import StringIO

# 装配 json 依赖，使 recovery_secrets 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 recovery_secrets 使用标准接口完成其职责
from pathlib import Path

# 装配 Any 依赖，使 recovery_secrets 使用标准接口完成其职责
from typing import Any

# 装配 dotenv_values 依赖，使 recovery_secrets 使用标准接口完成其职责
from dotenv import dotenv_values

# 装配 pymysql 依赖，使 recovery_secrets 使用标准接口完成其职责
import pymysql

# 复用共享边界 app.domains.credentials.config，避免在本模块复制其规则
from app.domains.credentials.config import load_key_provider_from_env

# 复用共享边界 app.domains.credentials.contracts，避免在本模块复制其规则
from app.domains.credentials.contracts import HMACSHA256Fingerprinter

# 复用共享边界 app.domains.credentials.envelope，避免在本模块复制其规则
from app.domains.credentials.envelope import EnvelopeContext, SecretEnvelope, SecretEnvelopeService

# 复用共享边界 app.domains.platform.services.two_factor_service，避免在本模块复制其规则
from app.domains.platform.services.two_factor_service import secret_context

# 复用共享边界 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import AccessKeyKeyring, _decode_key_material

# 装配 backup 依赖，使 recovery_secrets 使用标准接口完成其职责
from tools import database_backup as backup

# 复用共享边界 tools.recovery_plan，避免在本模块复制其规则
from tools.recovery_plan import MAX_METADATA_BYTES, BackupPlan, safe_path


def recovery_environment(files: dict[str, Path]) -> dict[str, str]:
    """Load the exported effective environment and remap its external secret-file references."""
    # Interpolation is disabled so the recovery machine cannot silently substitute different secrets.
    with safe_path(files["application_env"], must_exist=True).open("rb") as source:
        # 保存 data 的本次读取快照，后续校验以同一份输入为准
        data = source.read(MAX_METADATA_BYTES + 1)
    # 用 MAX_METADATA_BYTES、len、data 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(data) > MAX_METADATA_BYTES:
        # 终止 recovery_environment 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("effective environment file is too large")
    # 按此处筛选与映射规则准备 environment，限定后续处理的数据范围
    environment = {
        k: v for k, v in dotenv_values(stream=StringIO(data.decode("utf-8")), interpolate=False).items() if v
    }
    # 用 environment.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not environment.get("SECRET_KEY"):
        # 终止 recovery_environment 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("effective environment must include the application signing key")
    # Vault recovery needs its own verified disaster-recovery procedure; local bundles cannot claim to back it up.
    if environment.get("CREDENTIAL_KEY_PROVIDER") != "local":
        # 终止 recovery_environment 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError(
            "this recovery version requires an external local keyring; Vault needs its own recovery"
        )
    # 依据 environment.get 区分处理路径，保证 recovery_environment 只执行适用分支
    if environment.get("CREDENTIAL_LOCAL_KEYRING_FILE"):
        # 用 files 守住此处前置约束，不满足合法路径时立即拒绝继续
        if "credential_keyring" not in files:
            # 终止 recovery_environment 此条失败路径，将异常交给调用方决定后续处理
            raise backup.BackupSecurityError("external credential_keyring recovery file is required")
        # 经 str 取得 environment['CREDENTIAL_LOCAL_KEYRING_FILE']，供 recovery_environment 后续步骤使用
        environment["CREDENTIAL_LOCAL_KEYRING_FILE"] = str(safe_path(files["credential_keyring"], must_exist=True))
    # 将 environment 交还调用方，作为 recovery_environment 的处理结果
    return environment


def validate_material_scope(plan: BackupPlan) -> None:
    """Reject omitted configured persistent data and untracked external secret files."""
    # The operator exports the effective runtime environment; source path matching detects stale plans.
    files = {name: item.source for name, item in plan.secrets.items()}
    # 经 recovery_environment 取得 environment，供 validate_material_scope 后续步骤使用
    environment = recovery_environment(files)
    # 用 environment.get、plan.source.database 守住此处前置约束，不满足合法路径时立即拒绝继续
    if environment.get("MYSQL_DB") and environment["MYSQL_DB"] != plan.source.database:
        # 终止 validate_material_scope 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("effective runtime database does not match the backup plan")
    # 为 validate_material_scope 固定 mapping 的成员与顺序，后续处理以此集合为边界
    mapping = {
        "brand_assets": "BRAND_ASSET_OBJECT_ROOT",
        "request_audit_spool": "REQUEST_AUDIT_SPOOL_DIRECTORY",
        "archives": "ARCHIVE_COLD_ROOT",
        "audit_checkpoints": "CONTENT_INTEGRITY_ANCHOR_DIRECTORY",
    }
    # 逐轮处理 mapping.items，使 validate_material_scope 按声明的范围推进
    for label, variable in mapping.items():
        # Effective absolute paths are mandatory: relative defaults depend on an unknown service working directory.
        value = environment.get(variable)
        # 依据 value 区分处理路径，保证 validate_material_scope 只执行适用分支
        if not value:
            # 用 label 守住此处前置约束，不满足合法路径时立即拒绝继续
            if label != "audit_checkpoints":
                # 终止 validate_material_scope 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("effective runtime must declare absolute persistent data paths")
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 经 safe_path 取得 path，供 validate_material_scope 后续步骤使用
        path = safe_path(Path(value), must_exist=False)
        # 保存 resource 的阶段状态，供 validate_material_scope 后续判断与输出复用
        resource = plan.resources[label]
        # 依据 resource.path 区分处理路径，保证 validate_material_scope 只执行适用分支
        if resource.path is not None:
            # 用 path、resource.path.resolve 守住此处前置约束，不满足合法路径时立即拒绝继续
            if path != resource.path.resolve():
                # 终止 validate_material_scope 此条失败路径，将异常交给调用方决定后续处理
                raise backup.BackupSecurityError("resource does not match the effective runtime path")
        # 用 path.exists、path.is_dir、next、path.iterdir 守住此处前置约束，不满足合法路径时立即拒绝继续
        elif path.exists() and (not path.is_dir() or next(path.iterdir(), None) is not None):
            # 终止 validate_material_scope 此条失败路径，将异常交给调用方决定后续处理
            raise backup.BackupSecurityError("configured non-empty persistent data cannot be omitted")


async def _validate(database: str, environment: dict[str, str]) -> dict[str, Any]:
    """Decrypt all persisted envelopes and check every referenced pepper/fingerprint key version."""
    # Loading the real key provider validates active/decrypt-only key material without rewriting it.
    provider = load_key_provider_from_env(environment)
    # 经 SecretEnvelopeService 取得 service，供 _validate 后续步骤使用
    service = SecretEnvelopeService(provider)
    # 恢复 peppers 的结构化输入，后续逻辑只处理解析后的数据形状
    peppers = json.loads(environment.get("ACCESS_KEY_PEPPERS_JSON", "{}"))
    # 经 AccessKeyKeyring 取得 keyring，供 _validate 后续步骤使用
    keyring = AccessKeyKeyring(
        {name: _decode_key_material(value, "recovery pepper") for name, value in peppers.items()},
        active_key_id=environment.get("ACCESS_KEY_ACTIVE_PEPPER_ID", ""),
    )
    # 恢复 fingerprints 的结构化输入，后续逻辑只处理解析后的数据形状
    fingerprints = json.loads(environment.get("CREDENTIAL_FINGERPRINT_KEYS_JSON", "{}"))
    # 经 set 取得 fingerprint_ids，供 _validate 后续步骤使用
    fingerprint_ids = set(fingerprints)
    # 经 environment.get 取得 active_fingerprint，供 _validate 后续步骤使用
    active_fingerprint = environment.get("CREDENTIAL_FINGERPRINT_ACTIVE_KEY_ID")
    # 用 active_fingerprint、fingerprint_ids、isinstance、str 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(active_fingerprint, str) or active_fingerprint not in fingerprint_ids:
        # 终止 _validate 此条失败路径，将异常交给调用方决定后续处理
        raise backup.BackupSecurityError("credential fingerprint keyring is incomplete")
    # Fingerprint key bytes are checked even when the current database has no credential rows.
    fingerprinter = HMACSHA256Fingerprinter(
        {name: _decode_key_material(value, "recovery credential fingerprint") for name, value in fingerprints.items()},
        active_key_id=active_fingerprint,
    )
    # 经 backup._connect 取得 connection，供 _validate 后续步骤使用
    connection = backup._connect(database=database)
    # 保存 count 的阶段状态，供 _validate 后续判断与输出复用
    count = 0
    # 保存 totp_count 的阶段状态，供 _validate 后续判断与输出复用
    totp_count = 0
    # 经 set 取得 ids，供 _validate 后续步骤使用
    ids: set[str] = set()
    # 经 set 取得 pepper_ids，供 _validate 后续步骤使用
    pepper_ids: set[str] = set()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 connection.cursor(pymysql.cursors.SSDictCursor) 内，退出时交还上下文管理器收尾
        with connection.cursor(pymysql.cursors.SSDictCursor) as cursor:
            # Domain is stored on the credential owner; provider API keys use their established specialized binding.
            cursor.execute(
                "SELECT e.credential_id, e.scope_key, e.enterprise_id, e.secret_purpose, e.encryption_version, "
                "e.algorithm, e.key_id, e.ciphertext, e.nonce, e.wrapped_dek, e.aad_version, e.aad_digest, "
                "e.encrypted_at, e.fingerprint_key_id, e.secret_fingerprint, c.domain FROM credential_secret_envelopes e "
                "JOIN credentials c ON c.id=e.credential_id ORDER BY e.id"
            )
            # 逐轮处理 rows、cursor.fetchmany，使 _validate 按声明的范围推进
            while rows := cursor.fetchmany(128):
                # 逐轮处理 rows，使 _validate 按声明的范围推进
                for row in rows:
                    # 经 EnvelopeContext 取得 context，供 _validate 后续步骤使用
                    context = EnvelopeContext(
                        row["scope_key"],
                        row["enterprise_id"],
                        row["credential_id"],
                        "provider_api_key" if row["domain"] == "provider" else row["domain"],
                        row["secret_purpose"],
                    )
                    # 经 SecretEnvelope 取得 envelope，供 _validate 后续步骤使用
                    envelope = SecretEnvelope(
                        encryption_version=row["encryption_version"],
                        algorithm=row["algorithm"],
                        key_id=row["key_id"],
                        ciphertext=bytes(row["ciphertext"]),
                        nonce=bytes(row["nonce"]),
                        wrapped_dek=bytes(row["wrapped_dek"]),
                        aad_version=row["aad_version"],
                        aad_digest=bytes(row["aad_digest"]),
                        encrypted_at=row["encrypted_at"].replace(tzinfo=UTC),
                    )
                    # Discard plaintext immediately; the report records only counts and logical key versions.
                    plaintext = await service.decrypt(envelope, context)
                    # 用 hmac.compare_digest、fingerprinter.fingerprint、plaintext、bytes、row 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if not hmac.compare_digest(
                        fingerprinter.fingerprint(plaintext, key_id=row["fingerprint_key_id"]),
                        bytes(row["secret_fingerprint"]),
                    ):
                        # 终止 _validate 此条失败路径，将异常交给调用方决定后续处理
                        raise backup.BackupSecurityError("credential fingerprint does not match restored secret")
                    # 删除 plaintext
                    del plaintext
                    # 用 fingerprint_ids、row 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if row["fingerprint_key_id"] not in fingerprint_ids:
                        # 终止 _validate 此条失败路径，将异常交给调用方决定后续处理
                        raise backup.BackupSecurityError("historical credential fingerprint key is missing")
                    # 通过 ids.add 维护 _validate 的阶段集合，使后续成员处理基于最新状态
                    ids.add(envelope.key_id)
                    # 推进 count 的累计状态，让后续判定包含本轮处理结果
                    count += 1
        # 把资源使用限定在 connection.cursor(pymysql.cursors.SSDictCursor) 内，退出时交还上下文管理器收尾
        with connection.cursor(pymysql.cursors.SSDictCursor) as cursor:
            # 调用 cursor.execute 完成 _validate 此阶段的边界操作
            cursor.execute("SELECT id, totp_secret, totp_pending_secret FROM users ORDER BY id")
            # 逐轮处理 rows、cursor.fetchmany，使 _validate 按声明的范围推进
            while rows := cursor.fetchmany(128):
                # 逐轮处理 rows，使 _validate 按声明的范围推进
                for row in rows:
                    # 逐轮处理 此处限定的输入，使 _validate 按声明的范围推进
                    for column in ("totp_secret", "totp_pending_secret"):
                        # 依据 row、column 区分处理路径，保证 _validate 只执行适用分支
                        if row[column]:
                            # 恢复 envelope 的结构化输入，后续逻辑只处理解析后的数据形状
                            envelope = SecretEnvelope.from_dict(json.loads(row[column]))
                            # 等待 service.decrypt 完成 _validate 此阶段的边界操作
                            await service.decrypt(envelope, secret_context(row["id"]))
                            # 通过 ids.add 维护 _validate 的阶段集合，使后续成员处理基于最新状态
                            ids.add(envelope.key_id)
                            # 推进 totp_count 的累计状态，让后续判定包含本轮处理结果
                            totp_count += 1
        # 把资源使用限定在 connection.cursor(pymysql.cursors.SSCursor) 内，退出时交还上下文管理器收尾
        with connection.cursor(pymysql.cursors.SSCursor) as cursor:
            # 调用 cursor.execute 完成 _validate 此阶段的边界操作
            cursor.execute("SELECT DISTINCT pepper_key_id FROM access_keys WHERE pepper_key_id IS NOT NULL")
            # 逐轮处理 cursor，使 _validate 按声明的范围推进
            for (key_id,) in cursor:
                # A challenge checks availability; preservation of the exact secret copy protects existing hashes.
                keyring.digest("recovery-availability-check", key_id=key_id)
                # 通过 pepper_ids.add 维护 _validate 的阶段集合，使后续成员处理基于最新状态
                pepper_ids.add(key_id)
        # 将 count、totp_count、sorted、ids、pepper_ids 交还调用方，作为 _validate 的处理结果
        return {
            "credential_envelopes": count,
            "totp_envelopes": totp_count,
            "credential_key_ids": sorted(ids),
            "pepper_key_ids": sorted(pepper_ids),
        }
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 connection.close 的资源收尾，避免 _validate 结束后继续占用该资源
        connection.close()


def validate_application_secrets(database: str, files: dict[str, Path]) -> dict[str, Any]:
    """Run real local cryptographic recovery checks without starting API, Poller or outbound calls."""
    # Maintenance CLI is synchronous; async callers run it in a worker thread.
    return asyncio.run(_validate(database, recovery_environment(files)))
