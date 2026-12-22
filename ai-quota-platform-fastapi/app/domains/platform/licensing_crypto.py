"""仅公钥的离线授权验证核心；不包含签发私钥或任意远端取钥逻辑。"""

# 原始字节验证与业务语义分开；缓存只缓存签名结果，时效和部署范围每次检查。
import base64

# 装配 Mapping 依赖，使 licensing_crypto 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 dataclass 依赖，使 licensing_crypto 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 licensing_crypto 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 lru_cache 依赖，使 licensing_crypto 使用标准接口完成其职责
from functools import lru_cache

# 装配 hashlib 依赖，使 licensing_crypto 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 licensing_crypto 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 licensing_crypto 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 licensing_crypto 使用标准接口完成其职责
import re

# 装配 MappingProxyType 依赖，使 licensing_crypto 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Any, cast 依赖，使 licensing_crypto 使用标准接口完成其职责
from typing import Any, cast

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.exceptions import InvalidSignature

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 显式组件目录只用于识别键和依赖；授权集合必须来自签名文件。
from app.domains.platform.licensing_catalog import CATALOG_REVISION, COMPONENT_CATALOG

# 复用共享边界 app.domains.platform.schemas.licensing，避免在本模块复制其规则
from app.domains.platform.schemas.licensing import LicenseKind, LicensingPayload, LicensingSignedDocument


# 文件大小是解析资源限额，社区人数上限不在代码常量中定义。
MAX_DOCUMENT_BYTES = 64000
# 经 Path(…).with_name 取得 RESOURCE_DIRECTORY，供 licensing_crypto 后续步骤使用
RESOURCE_DIRECTORY = Path(__file__).with_name("licensing_resources")


class LicensingError(Exception):
    """对外只携带稳定错误码，避免回显授权载荷和内部验签异常。"""

    def __init__(self, code: str, status_code: int = 400) -> None:
        """保存可国际化的错误码与对应 HTTP 状态。"""
        # 原始文件及密钥数据不进入异常消息或日志。
        super().__init__(code)
        # 保存 self.code 的阶段状态，供 __init__ 后续判断与输出复用
        self.code = code
        # 保存 self.status_code 的阶段状态，供 __init__ 后续判断与输出复用
        self.status_code = status_code


def canonical_json(value: Any) -> bytes:
    """产生项目内固定的 JSON 字节表示，不宣称兼容外部规范化标准。"""
    # 禁止 NaN/Infinity，排序对象键；数组顺序仍是被签名内容的一部分。
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def encode_base64url(value: bytes) -> str:
    """编码为无 padding 的规范 base64url；编码仅作封装，不是加密。"""
    # 同一字节串只有一种表示，避免不同编码绕过摘要或缓存标识。
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def decode_base64url(value: str) -> bytes:
    """拒绝非规范字符、padding 及尾部非零位。"""
    # 必须在解码前限制字符集，标准库默认的宽松行为不用于授权文件。
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        # 终止 decode_base64url 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError("LICENSE_DOCUMENT_INVALID")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 base64.b64decode 取得 decoded，供 decode_base64url 后续步骤使用
        decoded = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError as exc:
        # 终止 decode_base64url 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError("LICENSE_DOCUMENT_INVALID") from exc
    # 重新编码后必须字节一致，避免一个签名有多个文本表示。
    if encode_base64url(decoded) != value:
        # 终止 decode_base64url 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError("LICENSE_DOCUMENT_INVALID")
    # 将 decoded 交还调用方，作为 decode_base64url 的处理结果
    return decoded


def signing_bytes(key_id: str, payload: bytes) -> bytes:
    """把产品格式和受信 key_id 一并绑定到被签名消息。"""
    # 固定算法由严格信封约束，key_id 不能通过换头跨用途复用签名。
    return b"bustoken-license-v1\x00Ed25519\x00" + key_id.encode("ascii") + b"\x00" + payload


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """拒绝重复 JSON 键，避免签发与运行环境对同一载荷作不同解释。"""
    # 每层对象都走此 hook，不只校验外层信封。
    result: dict[str, Any] = {}
    # 逐轮处理 pairs，使 _unique_object 按声明的范围推进
    for key, value in pairs:
        # 用 key、result 守住此处前置约束，不满足合法路径时立即拒绝继续
        if key in result:
            # 终止 _unique_object 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("duplicate JSON key")
        # 保存 result[key] 的阶段状态，供 _unique_object 后续判断与输出复用
        result[key] = value
    # 将 result 交还调用方，作为 _unique_object 的处理结果
    return result


def _reject_constant(value: str) -> None:
    """拒绝 JSON 扩展常量。"""
    # 接受 NaN 会让摘要及边界比较产生不可验证语义。
    raise ValueError("non-finite JSON constant")


def load_json_object(document: str | bytes) -> dict[str, Any]:
    """以有界、无重复键的方式读取 JSON 对象。"""
    # 大小控制基于 UTF-8 字节，不能通过多字节字符绕过上限。
    try:
        # 保存 encoded 的阶段状态，供 load_json_object 后续判断与输出复用
        encoded = document.encode("utf-8") if isinstance(document, str) else document
        # 用 MAX_DOCUMENT_BYTES、len、encoded 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(encoded) > MAX_DOCUMENT_BYTES:
            # 终止 load_json_object 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("document too large")
        # 恢复 value 的结构化输入，后续逻辑只处理解析后的数据形状
        value = json.loads(encoded, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        # 用 isinstance、value、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not isinstance(value, dict):
            # 终止 load_json_object 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("document must be an object")
        # 将 cast、value、dict、str、Any 交还调用方，作为 load_json_object 的处理结果
        return cast(dict[str, Any], value)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, RecursionError, UnicodeError) as exc:
        # 终止 load_json_object 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError("LICENSE_DOCUMENT_INVALID") from exc


@dataclass(frozen=True)
class TrustedLicenseKey:
    """由发行物显式提供公钥及允许签发的用途。"""

    # 信任范围不由客户授权文件声明；不支持 URL 或动态 jwk。
    public_key: Ed25519PublicKey
    # 固定 kinds 的字段类型边界，供构造与后续校验保持一致
    kinds: frozenset[LicenseKind]


@dataclass(frozen=True)
class VerifiedLicense:
    """不可变的已验证完整载荷及稳定摘要。"""

    # 摘要包括受保护头、载荷和签名，文件格式化不会产生另一份授权。
    payload: LicensingPayload
    # 固定 digest 的字段类型边界，供构造与后续校验保持一致
    digest: str


class LicenseVerifier:
    """验证签名、用途、目录、依赖、部署和 UTC 时效。"""

    def __init__(self, keys: Mapping[str, TrustedLicenseKey]) -> None:
        """固定当前验证器的信任根，禁止调用方在缓存存活期替换公钥。"""
        # 一次公钥轮换需要构造新验证器，旧缓存不用于新信任根。
        self._keys = MappingProxyType(dict(keys))
        # 缓存属于当前信任根实例，避免方法级全局缓存长期保留旧公钥实例。
        self._decode_cached = lru_cache(maxsize=64)(self._decode_document)

    def decode(self, document: str) -> VerifiedLicense:
        """返回当前验证器缓存的签名结果，不将时效判定放入缓存。"""
        # 缓存只接受验签成功的不可变载荷，异常不会被缓存。
        return self._decode_cached(document)

    def _decode_document(self, document: str) -> VerifiedLicense:
        """只缓存签名和静态语义；时间和部署校验由 verify 每次执行。"""
        # 信封验证先于取钥，alg=none 或额外信任字段直接拒绝。
        try:
            # 恢复 envelope 的结构化输入，后续逻辑只处理解析后的数据形状
            envelope = LicensingSignedDocument.model_validate(load_json_object(document))
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ValidationError as exc:
            # 终止 _decode_document 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_DOCUMENT_INVALID") from exc
        # 经 self._keys.get 取得 trusted，供 _decode_document 后续步骤使用
        trusted = self._keys.get(envelope.key_id)
        # 用 trusted 守住此处前置约束，不满足合法路径时立即拒绝继续
        if trusted is None:
            # 终止 _decode_document 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_KEY_UNKNOWN")
        # 经 decode_base64url 取得 payload_bytes，供 _decode_document 后续步骤使用
        payload_bytes = decode_base64url(envelope.payload)
        # 经 decode_base64url 取得 signature，供 _decode_document 后续步骤使用
        signature = decode_base64url(envelope.signature)
        # 验签完成后才解释载荷中的组件或上限。
        try:
            # 调用 trusted.public_key.verify 完成 _decode_document 此阶段的边界操作
            trusted.public_key.verify(signature, signing_bytes(envelope.key_id, payload_bytes))
        # 捕获此处列出的异常，按该分支的规则处理失败
        except InvalidSignature as exc:
            # 终止 _decode_document 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_SIGNATURE_INVALID") from exc
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 恢复 payload 的结构化输入，后续逻辑只处理解析后的数据形状
            payload = LicensingPayload.model_validate(load_json_object(payload_bytes))
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ValidationError as exc:
            # 终止 _decode_document 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_DOCUMENT_INVALID") from exc
        # 一个仅用于社区策略的公钥不能签发商业权益。
        if payload.kind not in trusted.kinds:
            # 终止 _decode_document 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_KEY_PURPOSE_INVALID")
        # 用 payload.catalog_revision、CATALOG_REVISION 守住此处前置约束，不满足合法路径时立即拒绝继续
        if payload.catalog_revision != CATALOG_REVISION:
            # 终止 _decode_document 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_CATALOG_MISMATCH")
        # 按此处筛选与映射规则准备 by_key，限定后续处理的数据范围
        by_key = {component.key: component for component in COMPONENT_CATALOG}
        # 保存 expected_edition 的阶段状态，供 _decode_document 后续判断与输出复用
        expected_edition = "community" if payload.kind == "community_policy" else "commercial"
        # 用 any、key、payload.components、by_key、by_key[索引].edition 守住此处前置约束，不满足合法路径时立即拒绝继续
        if any(key not in by_key or by_key[key].edition != expected_edition for key in payload.components):
            # 终止 _decode_document 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_COMPONENT_INVALID")
        # 社区基础集合完整列举；商业仅列举购买项，空集合允许只购买人数范围。
        community = {key for key, component in by_key.items() if component.edition == "community"}
        # 用 payload.kind、community、set、payload.components 守住此处前置约束，不满足合法路径时立即拒绝继续
        if payload.kind == "community_policy" and set(payload.components) != community:
            # 终止 _decode_document 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_COMPONENT_INVALID")
        # 保存 available 的阶段状态，供 _decode_document 后续判断与输出复用
        available = community | set(payload.components)
        # 逐轮处理 payload.components，使 _decode_document 按声明的范围推进
        for key in payload.components:
            # 用 any、dependency、available、by_key[索引].dependencies、by_key 守住此处前置约束，不满足合法路径时立即拒绝继续
            if any(dependency not in available for dependency in by_key[key].dependencies):
                # 终止 _decode_document 此条失败路径，将异常交给调用方决定后续处理
                raise LicensingError("LICENSE_COMPONENT_DEPENDENCY_MISSING")
        # 条件依赖保持场景语义，不会因购买报表分发就附送 SLA。
        digest = hashlib.sha256(signing_bytes(envelope.key_id, payload_bytes) + signature).hexdigest()
        # 将 VerifiedLicense、payload、digest 交还调用方，作为 _decode_document 的处理结果
        return VerifiedLicense(payload=payload, digest=digest)

    def verify(
        self,
        document: str,
        *,
        kind: LicenseKind,
        deployment_id: str | None = None,
        at: datetime | None = None,
    ) -> VerifiedLicense:
        """在每次使用缓存结果时重新检查用途、实际部署及当前 UTC 时间。"""
        # 服务器时间不能由请求文件或前端传入；at 仅用于调用方的确定性时间测试。
        verified = self.decode(document)
        # 保存 payload 的阶段状态，供 verify 后续判断与输出复用
        payload = verified.payload
        # 用 payload.kind、kind 守住此处前置约束，不满足合法路径时立即拒绝继续
        if payload.kind != kind:
            # 终止 verify 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_KIND_INVALID")
        # 用 kind、deployment_id、payload.deployment_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if kind == "commercial_license" and (deployment_id is None or payload.deployment_id != deployment_id):
            # 终止 verify 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_DEPLOYMENT_MISMATCH")
        # 保存 now 的阶段状态，供 verify 后续判断与输出复用
        now = at or datetime.now(UTC)
        # 用 now.tzinfo 守住此处前置约束，不满足合法路径时立即拒绝继续
        if now.tzinfo is None:
            # 终止 verify 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("license verification requires an aware UTC instant")
        # 经 int 取得 epoch，供 verify 后续步骤使用
        epoch = int(now.timestamp())
        # 用 epoch、payload.not_before 守住此处前置约束，不满足合法路径时立即拒绝继续
        if epoch < payload.not_before:
            # 终止 verify 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_NOT_YET_VALID")
        # 用 payload.expires_at、epoch 守住此处前置约束，不满足合法路径时立即拒绝继续
        if payload.expires_at is not None and epoch >= payload.expires_at:
            # 终止 verify 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_EXPIRED")
        # 将 verified 交还调用方，作为 verify 的处理结果
        return verified


@lru_cache(maxsize=1)
def get_license_verifier() -> LicenseVerifier:
    """从随应用发布的固定公钥资源建立验证器。"""
    # 信任根配置错误只报告服务不可用，不回退到免验签或客户端提供的公钥。
    try:
        # 经 load_json_object 取得 data，供 get_license_verifier 后续步骤使用
        data = load_json_object((RESOURCE_DIRECTORY / "public-keys.json").read_bytes())
        # 按此处筛选与映射规则准备 keys，限定后续处理的数据范围
        keys = {
            key_id: TrustedLicenseKey(
                public_key=Ed25519PublicKey.from_public_bytes(decode_base64url(value["public_key"])),
                kinds=frozenset(value["kinds"]),
            )
            for key_id, value in data.items()
        }
        # 用 keys、any、key、key.kinds、keys.values 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not keys or any(
            not key.kinds or not key.kinds <= {"community_policy", "commercial_license"} for key in keys.values()
        ):
            # 终止 get_license_verifier 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid trust root purposes")
        # 将 LicenseVerifier、keys 交还调用方，作为 get_license_verifier 的处理结果
        return LicenseVerifier(keys)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, ValueError, TypeError, KeyError, LicensingError) as exc:
        # 终止 get_license_verifier 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError("LICENSE_TRUST_ROOT_INVALID", 503) from exc


def get_community_policy(verifier: LicenseVerifier, *, at: datetime | None = None) -> VerifiedLicense:
    """读取并验证内置社区策略，不提供可编辑人数常量的兜底路径。"""
    # 每次管理读取可识别资源文件篡改；验签缓存仍按完整文件内容命中。
    try:
        # 保存 document 的本次读取快照，后续校验以同一份输入为准
        document = (RESOURCE_DIRECTORY / "community-policy.json").read_text(encoding="utf-8")
        # 将 verifier.verify、document、at 交还调用方，作为 get_community_policy 的处理结果
        return verifier.verify(document, kind="community_policy", at=at)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (OSError, UnicodeError, LicensingError) as exc:
        # 终止 get_community_policy 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError("LICENSE_COMMUNITY_POLICY_INVALID", 503) from exc
