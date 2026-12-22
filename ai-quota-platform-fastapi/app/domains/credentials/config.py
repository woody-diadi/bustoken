"""Fail-closed configuration parsing for credential key providers.

This module intentionally does not depend on ``app.core.config`` so credential
encryption can be initialized before application models or global settings.
Secret-bearing files must be absolute, regular, non-symlink files outside any
detected Git worktree. POSIX owner-only permissions are enforced. Python's
standard library cannot reliably validate Windows ACLs, so that limitation is
reported explicitly through provider health diagnostics.
"""

# 模块说明：实现 config 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 config 使用标准接口完成其职责
import base64

# 装配 Mapping 依赖，使 config 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 dataclass 依赖，使 config 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 json 依赖，使 config 使用标准接口完成其职责
import json

# 装配 math 依赖，使 config 使用标准接口完成其职责
import math

# 装配 os 依赖，使 config 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 config 使用标准接口完成其职责
from pathlib import Path

# 装配 stat 依赖，使 config 使用标准接口完成其职责
import stat

# 装配 Any 依赖，使 config 使用标准接口完成其职责
from typing import Any

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 复用共享边界 app.domains.credentials.errors，避免在本模块复制其规则
from app.domains.credentials.errors import CredentialConfigurationError

# 复用共享边界 app.domains.credentials.key_provider，避免在本模块复制其规则
from app.domains.credentials.key_provider import (
    KeyProvider,
    KeyStatus,
    LocalKeyringProvider,
    VaultTransitKeyProvider,
)


# 准备 _MAX_KEYRING_FILE_BYTES，作为当前流程的中间状态或输出数据。
_MAX_KEYRING_FILE_BYTES = 1024 * 1024
# 准备 _MAX_TOKEN_FILE_BYTES，作为当前流程的中间状态或输出数据。
_MAX_TOKEN_FILE_BYTES = 8192
# 调用 frozenset 获取 _LOCAL_ENV_FIELDS，供后续业务分支继续处理。
_LOCAL_ENV_FIELDS = frozenset(
    {
        "CREDENTIAL_KEY_PROVIDER",
        "CREDENTIAL_LOCAL_KEYRING_JSON",
        "CREDENTIAL_LOCAL_KEYRING_FILE",
    }
)
# 调用 frozenset 获取 _VAULT_ENV_FIELDS，供后续业务分支继续处理。
_VAULT_ENV_FIELDS = frozenset(
    {
        "CREDENTIAL_KEY_PROVIDER",
        "CREDENTIAL_VAULT_ADDR",
        "CREDENTIAL_VAULT_TOKEN",
        "CREDENTIAL_VAULT_TOKEN_FILE",
        "CREDENTIAL_VAULT_KEYS_JSON",
        "CREDENTIAL_VAULT_TRANSIT_MOUNT",
        "CREDENTIAL_VAULT_NAMESPACE",
        "CREDENTIAL_VAULT_TIMEOUT_SECONDS",
        "CREDENTIAL_VAULT_VERIFY_TLS",
        "CREDENTIAL_VAULT_ALLOW_INSECURE_HTTP",
    }
)


# 业务意图：Internal marker used to avoid echoing duplicate secret fields.
class _DuplicateJSONField(ValueError):
    """Internal marker used to avoid echoing duplicate secret fields."""


# 业务意图：已完成路径与权限检查的秘密文件内容及其安全诊断。
@dataclass(frozen=True)
class _SecretFile:
    """已完成路径与权限检查的秘密文件内容及其安全诊断。"""

    # 准备 content，作为当前流程的中间状态或输出数据。
    content: str
    # 准备 security，作为当前流程的中间状态或输出数据。
    security: str
    # 准备 checks，作为当前流程的中间状态或输出数据。
    checks: Mapping[str, bool | str]


# 业务意图：将 JSON 键值对组装为对象，并拒绝重复键覆盖旧值。
def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """将 JSON 键值对组装为对象，并拒绝重复键覆盖旧值。"""
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload: dict[str, Any] = {}
    # 遍历 pairs，逐项执行当前集合的处理逻辑。
    for key, value in pairs:
        # 根据 key in payload 选择对应业务分支。
        if key in payload:
            # 重复键会让不同解析器得到不同配置，密钥配置必须 fail-closed。
            raise _DuplicateJSONField
        # 准备 payload[key]，作为当前流程的中间状态或输出数据。
        payload[key] = value
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return payload


# 业务意图：拒绝 JSON 非标准常量 NaN/Infinity 等值。
def _reject_json_constant(_value: str) -> None:
    """拒绝 JSON 非标准常量 NaN/Infinity 等值。"""
    # 显式终止当前流程并向上层传递可识别的错误。
    raise _DuplicateJSONField


# 业务意图：解析严格 JSON 对象，并把解析错误统一转换为配置错误。
def _json_object(value: str | None, field: str) -> dict[str, Any]:
    """解析严格 JSON 对象，并把解析错误统一转换为配置错误。"""
    # 根据 not isinstance(value, str) or not value.strip() 选择对应业务分支。
    if not isinstance(value, str) or not value.strip():
        # 空值不代表空配置；密钥来源缺失必须显式报错。
        raise CredentialConfigurationError(f"{field} is required")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # object_pairs_hook 与 parse_constant 同时收紧键重复和非标准数字。
        payload = json.loads(
            value,
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_json_constant,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, json.JSONDecodeError, _DuplicateJSONField):
        # 对外只报告配置字段无效，不回显可能包含秘密材料的原文。
        raise CredentialConfigurationError(f"{field} must be strict valid JSON") from None
    # 根据 not isinstance(payload, dict) 选择对应业务分支。
    if not isinstance(payload, dict):
        # 后续状态解析依赖对象键，数组/标量不能作为密钥环配置。
        raise CredentialConfigurationError(f"{field} must be a JSON object")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return payload


# 业务意图：拒绝未列入白名单的配置字段。
def _require_exact_fields(
    payload: Mapping[str, Any],
    allowed: frozenset[str],
    description: str,
) -> None:
    """拒绝未列入白名单的配置字段。"""
    # 根据 any((not isinstance(field, str) or field not in allowed for field in payload)) 选择对应业务分支。
    if any(not isinstance(field, str) or field not in allowed for field in payload):
        # 配置拼写错误不能静默降级为默认值，避免使用错误的密钥来源。
        raise CredentialConfigurationError(f"{description} contains unknown fields")


# 业务意图：把配置中的状态字符串转换为受控的 KeyStatus 枚举。
def _key_status(value: Any) -> KeyStatus:
    """把配置中的状态字符串转换为受控的 KeyStatus 枚举。"""
    # 根据 not isinstance(value, str) 选择对应业务分支。
    if not isinstance(value, str):
        # 状态缺失或非字符串时无法确定密钥是否可用，直接拒绝启动。
        raise CredentialConfigurationError("credential key status is missing or invalid")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return KeyStatus(value)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 不接受未来/拼写错误状态，避免把未知状态当作 active 或 retired。
        raise CredentialConfigurationError("credential key status is invalid") from None


# 业务意图：解析环境变量布尔值，未提供时使用调用方给出的默认值。
def _parse_bool(value: str | None, *, default: bool) -> bool:
    """解析环境变量布尔值，未提供时使用调用方给出的默认值。"""
    # 根据 value is None 选择对应业务分支。
    if value is None:
        # 默认值由具体配置项决定；这里不把缺失统一解释成 False。
        return default
    # 调用 lower 获取 normalized，供后续业务分支继续处理。
    normalized = value.strip().lower()
    # 根据 normalized in {'1', 'true', 'yes', 'on'} 选择对应业务分支。
    if normalized in {"1", "true", "yes", "on"}:
        # 兼容常见环境变量写法，统一映射为 True。
        return True
    # 根据 normalized in {'0', 'false', 'no', 'off'} 选择对应业务分支。
    if normalized in {"0", "false", "no", "off"}:
        # 兼容常见环境变量写法，统一映射为 False。
        return False
    # 其他字符串不做 truthy 推断，避免误关闭 TLS 等安全选项。
    raise CredentialConfigurationError("credential boolean configuration is invalid")


# 业务意图：判断 path 是否位于 root 目录及其子路径内。
def _is_within(path: Path, root: Path) -> bool:
    """判断 path 是否位于 root 目录及其子路径内。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 relative_to 完成当前阶段的外部交互或状态处理。
        path.relative_to(root)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # relative_to 抛出 ValueError 表示 path 不在该 root 下。
        return False
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return True


# 业务意图：从模块目录和当前目录向上发现 Git 工作树根目录。
def _detected_git_roots() -> tuple[Path, ...]:
    """从模块目录和当前目录向上发现 Git 工作树根目录。"""
    # 调用 set 获取 roots，供后续业务分支继续处理。
    roots: set[Path] = set()
    # 准备 anchors，作为当前流程的中间状态或输出数据。
    anchors = (Path(__file__).resolve().parent, Path.cwd().resolve())
    # 遍历 anchors，逐项执行当前集合的处理逻辑。
    for anchor in anchors:
        # 遍历 (anchor, *anchor.parents)，逐项执行当前集合的处理逻辑。
        for candidate in (anchor, *anchor.parents):
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 根据 (candidate / '.git').exists() 选择对应业务分支。
                if (candidate / ".git").exists():
                    # 记录规范化根路径，后续同时检查配置路径和真实解析路径。
                    roots.add(candidate.resolve())
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except OSError:
                # 某个父目录不可读时跳过该候选，不影响其他锚点的安全检查。
                continue
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return tuple(roots)


# 业务意图：检查路径自身及所有父目录是否含符号链接或 Windows junction。
def _path_has_symlink(path: Path) -> bool:
    """检查路径自身及所有父目录是否含符号链接或 Windows junction。"""
    # 准备 candidate，作为当前流程的中间状态或输出数据。
    candidate = path
    # 持续处理当前状态，直到业务退出条件成立。
    while True:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 根据 candidate.is_symlink() 选择对应业务分支。
            if candidate.is_symlink():
                # 任一路径组件可被替换时，不能把文件位置视为稳定安全边界。
                return True
            # 调用 getattr 获取 is_junction，供后续业务分支继续处理。
            is_junction = getattr(candidate, "is_junction", None)
            # 根据 is_junction is not None and is_junction() 选择对应业务分支。
            if is_junction is not None and is_junction():
                # junction 与符号链接一样可能把秘密文件导向未预期位置。
                return True
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except OSError:
            # 无法完成安全检查时按不安全处理，而不是放行未知路径。
            return True
        # 根据 candidate.parent == candidate 选择对应业务分支。
        if candidate.parent == candidate:
            # 已检查到文件系统根目录，路径链路没有发现链接。
            return False
        # 准备 candidate，作为当前流程的中间状态或输出数据。
        candidate = candidate.parent


# 业务意图：读取经过路径、工作树、链接、权限、大小和编码检查的秘密文件。
def _read_secret_file(
    configured_path: str | None,
    *,
    max_bytes: int,
    description: str,
) -> _SecretFile:
    """读取经过路径、工作树、链接、权限、大小和编码检查的秘密文件。"""
    # 根据 not isinstance(configured_path, str) or not configured_path.strip() 选择对应业务分支。
    if not isinstance(configured_path, str) or not configured_path.strip():
        # 秘密文件必须由配置明确指定，不能从相对路径或隐式默认位置读取。
        raise CredentialConfigurationError(f"{description} file path is required")

    # 调用 Path 获取 path，供后续业务分支继续处理。
    path = Path(configured_path)
    # 根据 not path.is_absolute() 选择对应业务分支。
    if not path.is_absolute():
        # 相对路径会随进程工作目录变化，无法稳定证明秘密文件位于安全边界内。
        raise CredentialConfigurationError(f"{description} file path must be absolute")

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # lexical_path 保留用户配置的路径语义，resolved_path 用于验证实际目标文件。
        lexical_path = Path(os.path.abspath(path))
        # 调用 resolve 获取 resolved_path，供后续业务分支继续处理。
        resolved_path = path.resolve(strict=True)
        # 调用 stat 获取 file_stat，供后续业务分支继续处理。
        file_stat = resolved_path.stat()
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (OSError, RuntimeError):
        # 路径不存在、循环链接或不可读时统一拒绝，不继续尝试其他默认来源。
        raise CredentialConfigurationError(f"{description} file is missing or unreadable") from None
    # 根据 not stat.S_ISREG(file_stat.st_mode) 选择对应业务分支。
    if not stat.S_ISREG(file_stat.st_mode):
        # 目录、设备或管道都不是可控的秘密文件来源。
        raise CredentialConfigurationError(f"{description} file must be a regular file")

    # 调用 _detected_git_roots 获取 git_roots，供后续业务分支继续处理。
    git_roots = _detected_git_roots()
    # 根据 any((_is_within(lexical_path, root) or _is_within(resolved_path, root) for root i… 选择对应业务分支。
    if any(_is_within(lexical_path, root) or _is_within(resolved_path, root) for root in git_roots):
        # 配置文件不能落在当前 Git 工作树内，避免秘密随源码提交或打包。
        raise CredentialConfigurationError(f"{description} file must be outside the Git worktree")
    # 根据 _path_has_symlink(path) 选择对应业务分支。
    if _path_has_symlink(path):
        # 即使最终目标是普通文件，路径链中存在链接也会削弱位置校验。
        raise CredentialConfigurationError(f"{description} file must not use symlinks")

    # 准备 checks，作为当前流程的中间状态或输出数据。
    checks: dict[str, bool | str] = {
        "absolute_path": True,
        "regular_file": True,
        "symlink_free": True,
        "outside_detected_git_worktrees": True,
    }
    # 根据 os.name == 'nt' 选择对应业务分支。
    if os.name == "nt":
        # 标准库无法可靠读取 Windows ACL，只记录诊断并交由部署侧控制 ACL。
        security = "windows_acl_not_verified"
        # 准备 checks['owner_only_permissions']，作为当前流程的中间状态或输出数据。
        checks["owner_only_permissions"] = "not_reliably_verifiable"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 getattr 获取 getuid，供后续业务分支继续处理。
        getuid = getattr(os, "getuid", None)
        # 根据 getuid is None or file_stat.st_uid != getuid() or stat.S_IMODE(file_stat.st_mode)… 选择对应业务分支。
        if getuid is None or file_stat.st_uid != getuid() or stat.S_IMODE(file_stat.st_mode) & 0o077:
            # POSIX 文件必须由当前用户拥有且不向组/其他用户开放权限。
            raise CredentialConfigurationError(f"{description} file permissions must be owner-only")
        # 准备 security，作为当前流程的中间状态或输出数据。
        security = "posix_owner_only"
        # 准备 checks['owner_only_permissions']，作为当前流程的中间状态或输出数据。
        checks["owner_only_permissions"] = True

    # 根据 file_stat.st_size > max_bytes 选择对应业务分支。
    if file_stat.st_size > max_bytes:
        # 先检查 stat 大小，避免为超大输入分配不受控的内存。
        raise CredentialConfigurationError(f"{description} file is too large")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 多读一个字节，用于识别恰好超过上限的文件而不是静默截断。
        with resolved_path.open("rb") as secret_file:
            # 调用 read 获取 raw，供后续业务分支继续处理。
            raw = secret_file.read(max_bytes + 1)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OSError:
        # 读取阶段失败同样按秘密不可用处理，不返回部分内容。
        raise CredentialConfigurationError(f"{description} file is missing or unreadable") from None
    # 根据 len(raw) > max_bytes 选择对应业务分支。
    if len(raw) > max_bytes:
        # 文件在检查后发生增长时仍拒绝，避免竞争窗口导致截断配置被接受。
        raise CredentialConfigurationError(f"{description} file is too large")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 decode 获取 content，供后续业务分支继续处理。
        content = raw.decode("utf-8")
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except UnicodeDecodeError:
        # 配置内容必须可稳定解析，不能用替换字符掩盖损坏或二进制输入。
        raise CredentialConfigurationError(f"{description} file must be UTF-8") from None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _SecretFile(content=content, security=security, checks=checks)


# 业务意图：拒绝未被当前 provider 白名单声明的 CREDENTIAL_* 环境变量。
def _reject_unknown_environment(
    source: Mapping[str, str],
    allowed: frozenset[str],
) -> None:
    """拒绝未被当前 provider 白名单声明的 CREDENTIAL_* 环境变量。"""
    # 根据 any((not isinstance(key, str) or (key.startswith('CREDENTIAL_') and key not in al… 选择对应业务分支。
    if any(not isinstance(key, str) or (key.startswith("CREDENTIAL_") and key not in allowed) for key in source):
        # provider 配错字段时 fail-closed，防止误以为配置已生效。
        raise CredentialConfigurationError("unknown credential configuration field")


# 业务意图：校验密钥条目并按状态分组，同时选出唯一 active key。
def _status_groups(
    raw_keys: Mapping[str, Any],
    *,
    entry_fields: frozenset[str],
    material_field: str,
    description: str,
) -> tuple[dict[str, Any], str, dict[KeyStatus, set[str]]]:
    """校验密钥条目并按状态分组，同时选出唯一 active key。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values: dict[str, Any] = {}
    # 准备 groups，作为当前流程的中间状态或输出数据。
    groups: dict[KeyStatus, set[str]] = {status: set() for status in KeyStatus}
    # 遍历 raw_keys.items()，逐项执行当前集合的处理逻辑。
    for key_id, raw_entry in raw_keys.items():
        # 根据 not isinstance(key_id, str) or not isinstance(raw_entry, dict) 选择对应业务分支。
        if not isinstance(key_id, str) or not isinstance(raw_entry, dict):
            # 键 ID 和条目都必须是可预测的对象结构，避免后续状态访问触发隐式转换。
            raise CredentialConfigurationError(f"{description} key entry is invalid")
        # 调用 _require_exact_fields 完成当前阶段的外部交互或状态处理。
        _require_exact_fields(raw_entry, entry_fields, f"{description} key entry")
        # 调用 _key_status 获取 status_value，供后续业务分支继续处理。
        status_value = _key_status(raw_entry.get("status"))
        # 调用 get 获取 material，供后续业务分支继续处理。
        material = raw_entry.get(material_field)
        # 根据 not isinstance(material, str) or not material.strip() 选择对应业务分支。
        if not isinstance(material, str) or not material.strip():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CredentialConfigurationError(f"{description} key material is missing")
        # 准备 values[key_id]，作为当前流程的中间状态或输出数据。
        values[key_id] = material
        # 调用 add 完成当前阶段的外部交互或状态处理。
        groups[status_value].add(key_id)

    # 准备 active，作为当前流程的中间状态或输出数据。
    active = groups[KeyStatus.ACTIVE]
    # 根据 len(active) != 1 选择对应业务分支。
    if len(active) != 1:
        # 必须恰好一个 active，才能确定新加密使用的密钥且避免双主状态。
        raise CredentialConfigurationError(f"{description} keyring must have exactly one active key")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return values, next(iter(active)), groups


# 业务意图：解析本地 base64 KEK 配置并构造带状态分组的 keyring provider。
def _parse_local_keyring(
    payload: Mapping[str, Any],
    *,
    source: str,
    source_security: str,
    source_checks: Mapping[str, bool | str],
) -> LocalKeyringProvider:
    """解析本地 base64 KEK 配置并构造带状态分组的 keyring provider。"""
    # 调用 _require_exact_fields 完成当前阶段的外部交互或状态处理。
    _require_exact_fields(payload, frozenset({"keys"}), "local credential keyring")
    # 调用 get 获取 raw_keys，供后续业务分支继续处理。
    raw_keys = payload.get("keys")
    # 根据 not isinstance(raw_keys, dict) or not raw_keys 选择对应业务分支。
    if not isinstance(raw_keys, dict) or not raw_keys:
        # 空或非对象 keyring 无法完成加密初始化，不能启动为“无密钥”状态。
        raise CredentialConfigurationError("local credential keyring has no keys")

    # 调用 _status_groups 获取 (encoded_keys, active_key_id, groups)，供后续业务分支继续处理。
    encoded_keys, active_key_id, groups = _status_groups(
        raw_keys,
        entry_fields=frozenset({"status", "material_b64"}),
        material_field="material_b64",
        description="local credential",
    )
    # 准备 keys，作为当前流程的中间状态或输出数据。
    keys: dict[str, bytes] = {}
    # 遍历 encoded_keys.items()，逐项执行当前集合的处理逻辑。
    for key_id, encoded_material in encoded_keys.items():
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # validate=True 拒绝非 base64 字符，避免容错解码得到意外短密钥。
            material = base64.b64decode(encoded_material, validate=True)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (TypeError, ValueError):
            # 不回显原始材料，统一返回非敏感配置错误。
            raise CredentialConfigurationError("local credential key material is invalid") from None
        # 根据 len(material) != 32 or len(set(material)) < 8 选择对应业务分支。
        if len(material) != 32 or len(set(material)) < 8:
            # KEK 固定为 32 字节且需有足够字节多样性，避免弱测试值进入生产配置。
            raise CredentialConfigurationError("local credential KEKs must be strong, exactly 32-byte values")
        # 准备 keys[key_id]，作为当前流程的中间状态或输出数据。
        keys[key_id] = material

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return LocalKeyringProvider(
        keys,
        active_key_id=active_key_id,
        decrypt_only_key_ids=groups[KeyStatus.DECRYPT_ONLY],
        retired_key_ids=groups[KeyStatus.RETIRED],
        unavailable_key_ids=groups[KeyStatus.UNAVAILABLE],
        source=source,
        source_security=source_security,
        source_checks=source_checks,
    )


# 业务意图：解析 Vault Transit key 名称及其轮换状态。
def _parse_vault_keys(
    payload: Mapping[str, Any],
) -> tuple[dict[str, str], str, dict[KeyStatus, set[str]]]:
    """解析 Vault Transit key 名称及其轮换状态。"""
    # 调用 _require_exact_fields 完成当前阶段的外部交互或状态处理。
    _require_exact_fields(payload, frozenset({"keys"}), "Vault credential keyring")
    # 调用 get 获取 raw_keys，供后续业务分支继续处理。
    raw_keys = payload.get("keys")
    # 根据 not isinstance(raw_keys, dict) or not raw_keys 选择对应业务分支。
    if not isinstance(raw_keys, dict) or not raw_keys:
        # Vault 也必须有明确的 active key，不能依赖服务端默认 key。
        raise CredentialConfigurationError("Vault credential keyring has no keys")

    # 调用 _status_groups 获取 (raw_names, active_key_id, groups)，供后续业务分支继续处理。
    raw_names, active_key_id, groups = _status_groups(
        raw_keys,
        entry_fields=frozenset({"status", "transit_key"}),
        material_field="transit_key",
        description="Vault credential",
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {key_id: str(name) for key_id, name in raw_names.items()}, active_key_id, groups


# 业务意图：从环境映射加载本地 keyring，并强制 JSON 与文件来源二选一。
def _load_local_provider(source: Mapping[str, str]) -> LocalKeyringProvider:
    """从环境映射加载本地 keyring，并强制 JSON 与文件来源二选一。"""
    # 调用 _reject_unknown_environment 完成当前阶段的外部交互或状态处理。
    _reject_unknown_environment(source, _LOCAL_ENV_FIELDS)
    # 准备 has_json，作为当前流程的中间状态或输出数据。
    has_json = "CREDENTIAL_LOCAL_KEYRING_JSON" in source
    # 准备 has_file，作为当前流程的中间状态或输出数据。
    has_file = "CREDENTIAL_LOCAL_KEYRING_FILE" in source
    # 根据 has_json == has_file 选择对应业务分支。
    if has_json == has_file:
        # 同时配置或同时缺失都会产生来源歧义，因此都拒绝。
        raise CredentialConfigurationError("configure exactly one local credential keyring source")
    # 根据 has_json 选择对应业务分支。
    if has_json:
        # 环境变量适合短期注入；解析后仍执行相同的严格状态与材料校验。
        payload = _json_object(
            source.get("CREDENTIAL_LOCAL_KEYRING_JSON"),
            "CREDENTIAL_LOCAL_KEYRING_JSON",
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _parse_local_keyring(
            payload,
            source="env",
            source_security="process_environment",
            source_checks={},
        )

    # 调用 _read_secret_file 获取 keyring_file，供后续业务分支继续处理。
    keyring_file = _read_secret_file(
        source.get("CREDENTIAL_LOCAL_KEYRING_FILE"),
        max_bytes=_MAX_KEYRING_FILE_BYTES,
        description="local credential keyring",
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _parse_local_keyring(
        _json_object(keyring_file.content, "local credential keyring file"),
        source="file",
        source_security=keyring_file.security,
        source_checks=keyring_file.checks,
    )


# 业务意图：从环境映射加载 Vault Transit provider 及其 token/key 轮换配置。
def _load_vault_provider(
    source: Mapping[str, str],
    *,
    http_client: httpx.AsyncClient | None,
) -> VaultTransitKeyProvider:
    """从环境映射加载 Vault Transit provider 及其 token/key 轮换配置。"""
    # 调用 _reject_unknown_environment 完成当前阶段的外部交互或状态处理。
    _reject_unknown_environment(source, _VAULT_ENV_FIELDS)
    # 准备 has_token，作为当前流程的中间状态或输出数据。
    has_token = "CREDENTIAL_VAULT_TOKEN" in source
    # 准备 has_token_file，作为当前流程的中间状态或输出数据。
    has_token_file = "CREDENTIAL_VAULT_TOKEN_FILE" in source
    # 根据 has_token == has_token_file 选择对应业务分支。
    if has_token == has_token_file:
        # token 只能来自环境或受安全检查的文件之一，避免来源优先级不明确。
        raise CredentialConfigurationError("configure exactly one Vault token source")

    # 根据 has_token 选择对应业务分支。
    if has_token:
        # 环境 token 原样交给 provider，不在此处打印或拼接到诊断信息。
        token = source.get("CREDENTIAL_VAULT_TOKEN", "")
        # 准备 token_source，作为当前流程的中间状态或输出数据。
        token_source = "env"
        # 准备 token_security，作为当前流程的中间状态或输出数据。
        token_security = "process_environment"
        # 准备 token_checks，作为当前流程的中间状态或输出数据。
        token_checks: Mapping[str, bool | str] = {}
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 _read_secret_file 获取 token_file，供后续业务分支继续处理。
        token_file = _read_secret_file(
            source.get("CREDENTIAL_VAULT_TOKEN_FILE"),
            max_bytes=_MAX_TOKEN_FILE_BYTES,
            description="Vault token",
        )
        # 准备 token，作为当前流程的中间状态或输出数据。
        token = token_file.content
        # 根据 token.endswith('\r\n') 选择对应业务分支。
        if token.endswith("\r\n"):
            # 允许秘密文件末尾保留一个 Windows 换行，但不允许换行进入实际 token。
            token = token[:-2]
        # 根据 token.endswith('\n') 选择对应业务分支。
        elif token.endswith("\n"):
            # 允许秘密文件末尾保留一个 Unix 换行。
            token = token[:-1]
        # 根据 not token or token != token.strip() or '\r' in token or ('\n' in token) 选择对应业务分支。
        if not token or token != token.strip() or "\r" in token or "\n" in token:
            # 去除单个末尾换行后仍含空白/换行，说明文件内容不是单一 token。
            raise CredentialConfigurationError("Vault token file content is invalid")
        # 准备 token_source，作为当前流程的中间状态或输出数据。
        token_source = "file"
        # 准备 token_security，作为当前流程的中间状态或输出数据。
        token_security = token_file.security
        # 准备 token_checks，作为当前流程的中间状态或输出数据。
        token_checks = token_file.checks

    # 调用 _parse_vault_keys 获取 (key_names, active_key_id, groups)，供后续业务分支继续处理。
    key_names, active_key_id, groups = _parse_vault_keys(
        _json_object(
            source.get("CREDENTIAL_VAULT_KEYS_JSON"),
            "CREDENTIAL_VAULT_KEYS_JSON",
        )
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # timeout 以秒解析为有限浮点数，避免 NaN/Infinity 破坏 HTTP 客户端配置。
        timeout_seconds = float(source.get("CREDENTIAL_VAULT_TIMEOUT_SECONDS", "5"))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CredentialConfigurationError("Vault timeout is invalid") from None
    # 根据 not math.isfinite(timeout_seconds) 选择对应业务分支。
    if not math.isfinite(timeout_seconds):
        # 有限性检查独立于类型解析，明确拒绝特殊 IEEE 浮点值。
        raise CredentialConfigurationError("Vault timeout is invalid")

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return VaultTransitKeyProvider(
        base_url=source.get("CREDENTIAL_VAULT_ADDR", ""),
        token=token,
        key_names=key_names,
        active_key_id=active_key_id,
        decrypt_only_key_ids=groups[KeyStatus.DECRYPT_ONLY],
        retired_key_ids=groups[KeyStatus.RETIRED],
        unavailable_key_ids=groups[KeyStatus.UNAVAILABLE],
        mount_path=source.get("CREDENTIAL_VAULT_TRANSIT_MOUNT", "transit"),
        namespace=source.get("CREDENTIAL_VAULT_NAMESPACE"),
        timeout_seconds=timeout_seconds,
        verify_tls=_parse_bool(
            source.get("CREDENTIAL_VAULT_VERIFY_TLS"),
            default=True,
        ),
        allow_insecure_http=_parse_bool(
            source.get("CREDENTIAL_VAULT_ALLOW_INSECURE_HTTP"),
            default=False,
        ),
        token_source=token_source,
        token_source_security=token_security,
        token_source_checks=token_checks,
        client=http_client,
    )


# 业务意图：Build a key provider without secret-bearing or insecure defaults.
def load_key_provider_from_env(
    environ: Mapping[str, str] | None = None,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> KeyProvider:
    """Build a key provider without secret-bearing or insecure defaults.

    Local keys may come from ``CREDENTIAL_LOCAL_KEYRING_JSON`` or the mutually
    exclusive ``CREDENTIAL_LOCAL_KEYRING_FILE``. Vault tokens may come from
    ``CREDENTIAL_VAULT_TOKEN`` or the mutually exclusive
    ``CREDENTIAL_VAULT_TOKEN_FILE``.
    """

    # 完整运行配置同时包含指纹 HMAC 密钥；它们由独立的 fingerprinter 校验，不属于 KEK 后端参数。
    # 仅排除已定义的两个字段，其他未知 CREDENTIAL_* 仍由后端白名单拒绝。
    runtime_source = os.environ if environ is None else environ
    # 按此处筛选与映射规则准备 source，限定后续处理的数据范围
    source = {
        name: value
        for name, value in runtime_source.items()
        if name not in {"CREDENTIAL_FINGERPRINT_KEYS_JSON", "CREDENTIAL_FINGERPRINT_ACTIVE_KEY_ID"}
    }
    # 调用 lower 获取 provider_type，供后续业务分支继续处理。
    provider_type = source.get("CREDENTIAL_KEY_PROVIDER", "").strip().lower()
    if provider_type == "local":
        return _load_local_provider(source)
    # 根据 provider_type == 'vault_transit' 选择对应业务分支。
    if provider_type == "vault_transit":
        # Vault 模式要求 token、Transit key 和 TLS 配置全部由专用加载器校验。
        return _load_vault_provider(source, http_client=http_client)
    # 根据 not provider_type 选择对应业务分支。
    if not provider_type:
        # 缺省 provider 不安全：不能猜测本地密钥或生成临时密钥。
        raise CredentialConfigurationError("CREDENTIAL_KEY_PROVIDER is required")
    # 未知 provider 不回退到其他实现，防止部署拼写错误时使用错误密钥。
    raise CredentialConfigurationError("unsupported credential key provider")
