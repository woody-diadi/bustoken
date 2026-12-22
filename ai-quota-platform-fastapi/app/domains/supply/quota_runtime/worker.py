"""供应侧账户公共 HTTP 额度查询与可持久轮询编排.

负责生产环境公共额度查询与持久轮询。

负责：
- 手动/定时主动 HTTP 拉取并落库；
- 轮询租约（lease）与进程内 in-flight 去重。

与 governance/消费台账的边界：本模块只写供应侧观测与窗口投影，
不执行用户额度冻结/扣减/释放。
"""

# 模块说明：实现 worker 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 worker 使用标准接口完成其职责
import asyncio

# 装配 base64 依赖，使 worker 使用标准接口完成其职责
import base64

# 装配 dataclass 依赖，使 worker 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime, timedelta 依赖，使 worker 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 worker 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 worker 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 worker 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 worker 使用标准接口完成其职责
import logging

# 装配 os 依赖，使 worker 使用标准接口完成其职责
import os

# 装配 cast 依赖，使 worker 使用标准接口完成其职责
from typing import cast

# 装配 uuid4 依赖，使 worker 使用标准接口完成其职责
from uuid import uuid4

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, or_, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import CursorResult

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import log_item_result

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.credentials，避免在本模块复制其规则
from app.domains.credentials import HMACSHA256Fingerprinter

# 复用共享边界 app.domains.credentials.config，避免在本模块复制其规则
from app.domains.credentials.config import load_key_provider_from_env

# 复用共享边界 app.domains.credentials.key_provider，避免在本模块复制其规则
from app.domains.credentials.key_provider import LocalKeyringProvider

# 复用共享边界 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import (
    CredentialSecretEnvelope,
    ProviderApiKeyCredential,
    ProviderCredential,
)

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountQuotaPollState,
    AccountQuotaWindow,
    Provider,
    ProviderAccount,
    ProviderQuotaSource,
)

# 复用共享边界 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    AccountQuotaTarget,
    QuotaAcquisitionMode,
    QuotaAuthScheme,
    QuotaCredentialHandle,
    QuotaDataQuality,
    QuotaFetchReason,
    QuotaFetchRequest,
    QuotaObservationResult,
    QuotaObservationSource,
    QuotaObservationStatus,
    QuotaResourceMode,
    QuotaWindowSnapshot,
    QuotaWindowStatus,
    QuotaWindowType,
)

# 复用共享边界 app.domains.supply.quota_runtime.http_transport，避免在本模块复制其规则
from app.domains.supply.quota_runtime.http_transport import HttpQuotaTransport, normalize_outbound_proxy_url

# 复用共享边界 app.domains.supply.quota_runtime.persistence，避免在本模块复制其规则
from app.domains.supply.quota_runtime.persistence import (
    AccountQuotaProjectionService,
    PersistQuotaObservationCommand,
    QuotaProjectionPersistenceResult,
    SqlAlchemyQuotaProjectionRepository,
)

# 复用共享边界 app.domains.supply.quota_runtime.source，避免在本模块复制其规则
from app.domains.supply.quota_runtime.source import (
    ActiveHttpQuotaSource,
    ActiveHttpRequestDefinition,
    QuotaSourceConfigurationError,
    QuotaSourceDefinition,
    QuotaSourceValidator,
    SourcePollPolicy,
)

# 复用共享边界 app.utils.task_lease，避免在本模块复制其规则
from app.utils.task_lease import LeaseLostError, run_with_lease

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now as utc_now


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger("app.scheduled_tasks.quota_poll")
# 准备 _UTC，作为当前流程的中间状态或输出数据。
_UTC = UTC
# 调用 Lock 获取 _flight_guard，供后续业务分支继续处理。
_flight_guard = asyncio.Lock()
# 准备 _flights，作为当前流程的中间状态或输出数据。
_flights: dict[tuple[str, int], asyncio.Task[DurableQuotaObservation]] = {}

# 进程内 in-flight 去重：键=(scope_key, account_id)，避免并发重复打上游


class AccountQuotaRuntimeError(RuntimeError):
    """运行时业务错误；code 可落库为 last_error_code，status_code 供 API 映射。"""

    # 业务意图：初始化错误.
    def __init__(self, code: str, *, status_code: int = 409) -> None:
        """初始化错误.

        Args:
            code: 稳定错误码。
            status_code: 建议 HTTP 状态（默认 409）。
        """
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(code)


# 业务意图：一次可持久采集的返回：观测结果 + 落库摘要 + 下次轮询时间.
@dataclass(frozen=True)
class DurableQuotaObservation:
    """一次可持久采集的返回：观测结果 + 落库摘要 + 下次轮询时间."""

    # 准备 result，作为当前流程的中间状态或输出数据。
    result: QuotaObservationResult
    # 准备 persistence，作为当前流程的中间状态或输出数据。
    persistence: QuotaProjectionPersistenceResult | None
    # 准备 next_poll_at，作为当前流程的中间状态或输出数据。
    next_poll_at: datetime | None


# 业务意图：轮询租约声明：谁在何范围下负责某账户的一次 poll.
@dataclass(frozen=True)
class _PollClaim:
    """轮询租约声明：谁在何范围下负责某账户的一次 poll."""

    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 lease_owner，作为当前流程的中间状态或输出数据。
    lease_owner: str


# 业务意图：转为库内 naive UTC（去 tzinfo）.
def _db_datetime(value: datetime) -> datetime:
    """转为库内 naive UTC（去 tzinfo）."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(_UTC).replace(tzinfo=None)


# 业务意图：库内 naive 视为 UTC；已带 tz 则转 UTC.
def _utc(value: datetime) -> datetime:
    """库内 naive 视为 UTC；已带 tz 则转 UTC."""
    # 无时区值按数据库约定解释为 UTC；已有时区值统一换算到 UTC。
    return value.replace(tzinfo=_UTC) if value.tzinfo is None else value.astimezone(_UTC)


# 业务意图：解码 base64 密钥材料（可选 base64: 前缀），至少 32 字节.
def _decode_key_material(value: object, field_name: str) -> bytes:
    """解码 base64 密钥材料（可选 base64: 前缀），至少 32 字节."""
    # 环境值必须是非空字符串，避免把任意对象或空值当作密钥材料。
    if not isinstance(value, str) or not value.strip():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a base64 string")
    # 准备 encoded，作为当前流程的中间状态或输出数据。
    encoded = value.strip()[7:] if value.strip().startswith("base64:") else value.strip()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # validate=True 要求输入只含合法 Base64 字符，防止静默忽略脏数据。
        material = base64.b64decode(encoded, validate=True)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ValueError, TypeError):
        # 解码失败以字段名标识错误，调用方再映射为不可用 keyring。
        raise ValueError(f"{field_name} is not valid base64") from None
    # 指纹/密钥材料至少 32 字节，保证下游 HMAC/KEK 不接受过短秘密。
    if len(material) < 32:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must contain at least 32 bytes")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return material


# 业务意图：从环境加载指纹钥钥环；DEBUG 下可从 SECRET_KEY 派生.
def _fingerprint_keyring() -> HMACSHA256Fingerprinter:
    """从环境加载指纹钥钥环；DEBUG 下可从 SECRET_KEY 派生."""
    # 调用 strip 获取 raw，供后续业务分支继续处理。
    raw = os.getenv("CREDENTIAL_FINGERPRINT_KEYS_JSON", "").strip()
    # 调用 strip 获取 active，供后续业务分支继续处理。
    active = os.getenv("CREDENTIAL_FINGERPRINT_ACTIVE_KEY_ID", "").strip()
    # DEBUG 且未配置生产 keyring 时使用派生材料，便于本地运行；生产环境不走该回退。
    if not raw and getattr(settings, "DEBUG", False):
        # 调用 digest 获取 material，供后续业务分支继续处理。
        material = hashlib.sha256((str(settings.SECRET_KEY) + ":fingerprint").encode()).digest()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return HMACSHA256Fingerprinter({"debug-derived": material}, active_key_id="debug-derived")
    # 生产 keyring 必须同时有 JSON 密钥集合和当前激活 key id，缺一即拒绝启动采集。
    if not raw or not active:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("credential_fingerprint_keyring_unavailable", status_code=503)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 解析并逐个校验密钥材料，确保 active id 最终指向可用集合。
        values = json.loads(raw)
        # 顶层必须是对象，列表/标量无法表达 key_id 到材料的映射。
        if not isinstance(values, dict):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError
        # 准备 keys，作为当前流程的中间状态或输出数据。
        keys = {key: _decode_key_material(value, f"fingerprint {key}") for key, value in values.items()}
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return HMACSHA256Fingerprinter(keys, active_key_id=active)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ValueError, json.JSONDecodeError) as exc:
        # JSON 或材料校验失败都转为稳定的 503 配置错误，阻止使用不完整 keyring。
        raise AccountQuotaRuntimeError("credential_fingerprint_keyring_invalid", status_code=503) from exc


# 业务意图：加载凭据 KEK 提供方；DEBUG 下可用内存派生钥.
def _credential_key_provider():
    """加载凭据 KEK 提供方；DEBUG 下可用内存派生钥."""
    # DEBUG 未配置外部 provider 时使用内存派生钥，仅服务本地测试生命周期。
    if not os.getenv("CREDENTIAL_KEY_PROVIDER", "").strip() and getattr(settings, "DEBUG", False):
        # 调用 digest 获取 material，供后续业务分支继续处理。
        material = hashlib.sha256((str(settings.SECRET_KEY) + ":credential-kek").encode()).digest()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return LocalKeyringProvider(
            {"debug-derived": material},
            active_key_id="debug-derived",
            source="memory",
        )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 非 DEBUG 或已显式配置时交给环境配置加载真实 KEK provider。
        return load_key_provider_from_env()
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # provider 初始化失败意味着无法解密凭据，转换为服务不可用错误并停止采集。
        raise AccountQuotaRuntimeError("credential_key_provider_unavailable", status_code=503) from exc


# 业务意图：构造绑定当前 DB/Vault 的 HTTP 传输.
def _transport() -> HttpQuotaTransport:
    """构造绑定当前 DB/Vault 的 HTTP 传输."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 代理 URL 先做统一规范化，非法值不能进入传输层。
        proxy_url = normalize_outbound_proxy_url(settings.OUTBOUND_PROXY_URL)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 代理配置错误属于服务配置不可用，使用 503 供 API/任务层区分。
        raise AccountQuotaRuntimeError("quota_source_outbound_proxy_invalid", status_code=503) from exc
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return HttpQuotaTransport(
        session_factory=async_session,
        key_provider=_credential_key_provider(),
        fingerprinter=_fingerprint_keyring(),
        operation_urls={},
        outbound_proxy_url=proxy_url,
    )


# 业务意图：配置代理时跳过本机公网 IP 固定，否则注入 transport 作为 DNS resolver。
def _source_validator(transport: HttpQuotaTransport) -> QuotaSourceValidator:
    """配置代理时跳过本机公网 IP 固定，否则注入 transport 作为 DNS resolver。"""
    # 代理负责最终目的地时不能把本机解析结果当成代理目标；直连则启用 IP 固定防 DNS rebinding。
    return QuotaSourceValidator(None if transport.outbound_proxy_url else transport)


# 业务意图：从 ORM 行构造轮询策略；非法则映射为运行时错误.
def _poll_policy(row: ProviderQuotaSource) -> SourcePollPolicy:
    """从 ORM 行构造轮询策略；非法则映射为运行时错误."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # ORM 值先显式转换为运行时类型，再由 SourcePollPolicy 执行范围校验。
        return SourcePollPolicy(
            poll_enabled=bool(row.poll_enabled),
            interval_seconds=int(row.poll_interval_seconds),
            freshness_grace_seconds=int(row.freshness_grace_seconds),
            failure_retry_min_seconds=int(row.failure_retry_min_seconds),
            failure_retry_max_seconds=int(row.failure_retry_max_seconds),
            jitter_ratio=Decimal(str(row.jitter_ratio)),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (QuotaSourceConfigurationError, TypeError, ValueError) as exc:
        # 任一字段转换或范围校验失败都拒绝该来源，避免生成不安全调度参数。
        raise AccountQuotaRuntimeError("quota_source_poll_policy_invalid") from exc


# 业务意图：将 DB 中的 ProviderQuotaSource 转为运行时定义对象.
def quota_source_definition(row: ProviderQuotaSource) -> QuotaSourceDefinition:
    """将 DB 中的 ProviderQuotaSource 转为运行时定义对象.

    Args:
        row: 供应商额度来源 ORM 行。

    Returns:
        QuotaSourceDefinition。

    Raises:
        AccountQuotaRuntimeError: 配置字段非法。
    """
    # 非字典 JSON 配置视为空对象，随后由运行时定义校验决定是否允许继续。
    request_config = row.request_config if isinstance(row.request_config, dict) else {}
    # 准备 mapping，作为当前流程的中间状态或输出数据。
    mapping = row.response_mapping if isinstance(row.response_mapping, dict) else {}
    # 准备 allowlist，作为当前流程的中间状态或输出数据。
    allowlist = row.host_allowlist if isinstance(row.host_allowlist, dict) else {}
    # 调用 get 获取 raw_hosts，供后续业务分支继续处理。
    raw_hosts = allowlist.get("hosts")
    # host 列表只有在 JSON 字段确实为 list 时才作为白名单输入，否则按空列表处理。
    hosts = raw_hosts if isinstance(raw_hosts, list) else []
    # 准备 request，作为当前流程的中间状态或输出数据。
    request = None
    # 仅为支持的公共 HTTP 模式构造请求；其他值交给定义校验拒绝。
    if row.acquisition_mode == "active_http":
        # 调用 get 获取 raw_headers，供后续业务分支继续处理。
        raw_headers = request_config.get("headers")
        # 非字典 headers 无法安全展开，按空自定义头处理并交由定义校验其余字段。
        headers = raw_headers if isinstance(raw_headers, dict) else {}
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 将持久化字符串转换为请求定义，认证枚举错误在这里被捕获并映射。
            request = ActiveHttpRequestDefinition(
                method=str(request_config.get("method", "GET")),
                url=str(request_config.get("url", "")),
                auth_scheme=QuotaAuthScheme(row.auth_scheme),
                headers={str(key): str(value) for key, value in headers.items()},
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (QuotaSourceConfigurationError, ValueError) as exc:
            # 请求级配置非法时保留稳定 code，供 API/轮询记录而不泄露底层异常。
            raise AccountQuotaRuntimeError(getattr(exc, "code", "quota_source_definition_invalid")) from exc
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 组装完整来源定义；其中 poll policy、模式、映射和大小限制会再次校验。
        return QuotaSourceDefinition(
            provider_id=row.provider_id,
            name=row.name,
            version=row.version,
            resource_mode=QuotaResourceMode(row.resource_mode),
            acquisition_mode=QuotaAcquisitionMode(row.acquisition_mode),
            request=request,
            response_mapping=dict(mapping),
            host_allowlist=frozenset(str(value) for value in hosts),
            poll_policy=_poll_policy(row),
            timeout_ms=row.timeout_ms,
            max_response_bytes=row.max_response_bytes,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (QuotaSourceConfigurationError, TypeError, ValueError) as exc:
        # 来源任一字段非法都终止本次采集，并统一转为运行时业务错误。
        raise AccountQuotaRuntimeError(getattr(exc, "code", "quota_source_definition_invalid")) from exc


# 业务意图：将库内窗口行转为上次资源快照（供 fetch 对比/推导）.
def _previous_resource(row: AccountQuotaWindow) -> QuotaWindowSnapshot:
    """将库内窗口行转为上次资源快照（供 fetch 对比/推导）."""
    # 每个可空数值只在数据库有值时转换，缺失保持 None 以便运行时继续推导。
    return QuotaWindowSnapshot(
        window_type=QuotaWindowType(row.window_type),
        native_resource_code=row.native_resource_code,
        status=QuotaWindowStatus(row.status),
        limit_value=Decimal(str(row.limit_value)) if row.limit_value is not None else None,
        used_value=Decimal(str(row.used_value)) if row.used_value is not None else None,
        remaining_value=Decimal(str(row.remaining_value)) if row.remaining_value is not None else None,
        utilization=Decimal(str(row.utilization)) if row.utilization is not None else None,
        unit=row.unit,
        reset_at=_utc(row.reset_at) if row.reset_at is not None else None,
        observed_at=_utc(row.observed_at),
        stale_at=_utc(row.stale_at),
        source=QuotaObservationSource(row.source),
        quality=QuotaDataQuality(row.quality),
        attributes=row.attributes or {},
    )


# 业务意图：按 auth_scheme 解析外部账号 ID 与凭据句柄.
async def _credential_context(
    session,
    account: ProviderAccount,
    *,
    auth_scheme: QuotaAuthScheme,
) -> tuple[str, QuotaCredentialHandle | None]:
    """按 auth_scheme 解析外部账号 ID 与凭据句柄.

    前置：账户已加载；后置：返回 (external_id, handle|None)。
    仅解析 API Key 凭据，不执行 OAuth 刷新或账户恢复。

    Args:
        session: 异步会话。
        account: 供应商账户。
        auth_scheme: 来源要求的鉴权方案。

    Returns:
        (external_account_id, credential_handle)。

    Raises:
        AccountQuotaRuntimeError: 缺凭据/类型不匹配/绑定失效。
    """
    # NONE 不需要查询凭据，直接使用账户标签并返回空句柄作为传输层输入。
    if auth_scheme is QuotaAuthScheme.NONE:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return account.account_label, None
    # 需要鉴权却没有绑定凭据时立即失败，避免发出无认证请求。
    if account.credential_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("quota_credential_missing")
    # 调用 scalar_one_or_none 获取 credential，供后续业务分支继续处理。
    credential = (
        await session.execute(
            select(ProviderCredential).where(
                ProviderCredential.id == account.credential_id,
                ProviderCredential.scope_key == account.scope_key,
            )
        )
    ).scalar_one_or_none()
    # 查询必须命中同一 scope 下的凭据，否则视为凭据不存在。
    if credential is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("quota_credential_missing")
    # 当前运行时只支持 API key；其他 credential 类型不能套用此解密/绑定路径。
    if credential.credential_type != "api_key":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("quota_source_auth_account_mismatch")
    # API key 分支继续查具体绑定和密文信封，成功后才能构造句柄。
    if credential.credential_type == "api_key":
        # 调用 scalar 获取 binding，供后续业务分支继续处理。
        binding = await session.scalar(
            select(ProviderApiKeyCredential).where(ProviderApiKeyCredential.credential_id == credential.id)
        )
        # 主凭据缺少 API key 绑定表示数据不完整，立即终止。
        if binding is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountQuotaRuntimeError("quota_api_key_credential_invalid")
        # 调用 scalar 获取 envelope，供后续业务分支继续处理。
        envelope = await session.scalar(
            select(CredentialSecretEnvelope).where(CredentialSecretEnvelope.id == binding.secret_envelope_id)
        )
        # 绑定引用的密文信封不存在时无法解密，不能继续采集。
        if envelope is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountQuotaRuntimeError("quota_api_key_credential_invalid")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return account.account_label, QuotaCredentialHandle(
            account.scope_key,
            credential.credential_id,
            "api_key",
            envelope.version,
        )
    # 理论上前面的类型检查已覆盖所有类型；保留终点防止未来新增类型被静默接受。
    raise AccountQuotaRuntimeError("quota_credential_type_unsupported")


# 业务意图：加载并校验 account/provider/source 三元组.
async def _load_target(session, account_id: int, scope_key: str):
    """加载并校验 account/provider/source 三元组.

    前置：已知 account_id 与 scope_key；后置：返回可采集目标。
    """
    # 调用 scalar 获取 account，供后续业务分支继续处理。
    account = await session.scalar(
        select(ProviderAccount).where(
            ProviderAccount.id == account_id,
            ProviderAccount.scope_key == scope_key,
        )
    )
    # 账户不存在时以 404 结束，不再查询供应商和来源。
    if account is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("provider_account_not_found", status_code=404)
    # 调用 scalar 获取 provider，供后续业务分支继续处理。
    provider = await session.scalar(
        select(Provider).where(
            Provider.id == account.provider_id,
            Provider.scope_key == account.provider_scope_key,
        )
    )
    # 账户关联的供应商不存在时同样结束目标加载。
    if provider is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("provider_not_found", status_code=404)
    # 供应商和账户都必须处于启用状态，禁用目标不能发起上游请求。
    if provider.status != "active":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("provider_disabled")
    # 根据 account.manual_status != 'enabled' 选择对应业务分支。
    if account.manual_status != "enabled":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("provider_account_disabled")
    # unlimited 账户没有可采集的窗口/余额资源，直接标记为不适用。
    if account.availability_mode == "unlimited":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("quota_source_not_applicable")
    # 没有绑定来源时无法决定请求和解析规则，结束为未配置错误。
    if account.quota_source_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("quota_source_not_configured")
    # 调用 scalar 获取 source，供后续业务分支继续处理。
    source = await session.scalar(
        select(ProviderQuotaSource).where(
            ProviderQuotaSource.id == account.quota_source_id,
            ProviderQuotaSource.scope_key == account.quota_source_scope_key,
        )
    )
    # 账户引用的来源不存在时以 404 结束，避免使用其他来源替代。
    if source is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("quota_source_not_found", status_code=404)
    # 来源必须属于同一 provider 且资源模式一致，防止跨供应商/跨模式投影。
    if source.provider_id != account.provider_id or source.resource_mode != account.availability_mode:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("quota_source_account_mode_mismatch")
    # 通用查询定义必须通过采集方式和解析器契约校验。
    # 企业配置只能用于同企业账号；系统模板不进入执行路径。
    if (
        source.scope != "enterprise"
        or source.enterprise_id != account.enterprise_id
        or source.scope_key != account.scope_key
    ):
        # 终止 _load_target 此条失败路径，将异常交给调用方决定后续处理
        raise AccountQuotaRuntimeError("quota_source_not_found", status_code=404)
    # 将 account、provider、source 交还调用方，作为 _load_target 的处理结果
    return account, provider, source


# 业务意图：获取并落库账户额度（进程内去重入口）.
async def fetch_account_quota(
    *,
    account_id: int,
    enterprise_id: int | None,
    reason: str = "manual",
    allow_unverified: bool = False,
    lease_owner: str | None = None,
) -> DurableQuotaObservation:
    """获取并落库账户额度（进程内去重入口）.

    生命周期：
    1) 以 (scope_key, account_id) 查 in-flight；命中则共享同一 Task；
    2) shield 等待结果，命中方取消不会取消底层采集；
    3) Task 完成后从 _flights 移除。

    Args:
        account_id: 供应商账户 ID。
        enterprise_id: 企业 ID；None 表示 system 范围。
        reason: 采集原因（manual/scheduled 等）。
        allow_unverified: 是否允许对未启用来源拉取。
        lease_owner: 定时轮询租约所有者；手动调用可为 None。

    Returns:
        DurableQuotaObservation。

    Raises:
        AccountQuotaRuntimeError: 配置/凭据/目标状态不允许采集。
    """
    # 企业 ID 决定数据隔离范围；None 映射到 system，其余映射到 enterprise:<id>。
    scope_key = "system" if enterprise_id is None else f"enterprise:{enterprise_id}"
    # 定时调用已有持久租约，必须独占执行并允许租约心跳续期/丢失取消。
    if lease_owner is not None:
        # 调用 _PollClaim 获取 claim，供后续业务分支继续处理。
        claim = _PollClaim(account_id, enterprise_id, scope_key, lease_owner)

        # 业务意图：处理 方法 scheduled_fetch 对应的领域操作、校验或转换。
        async def scheduled_fetch() -> DurableQuotaObservation:
            # 带租约的实际采集不进入普通 in-flight 共享表，避免跨 owner 共享结果。
            """处理 方法 scheduled_fetch 对应的领域操作、校验或转换。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await _fetch_account_quota(
                account_id=account_id,
                enterprise_id=enterprise_id,
                scope_key=scope_key,
                reason=reason,
                allow_unverified=allow_unverified,
                lease_owner=lease_owner,
            )

        # run_with_lease 负责按 interval 续租，并在当前 owner 失效时传播取消。
        return await run_with_lease(
            scheduled_fetch,
            renew=lambda: _renew_poll_claim(claim),
            interval=settings.ACCOUNT_QUOTA_POLL_LEASE_SECONDS / 3,
        )
    # 准备 key，作为当前流程的中间状态或输出数据。
    key = (scope_key, account_id)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with _flight_guard:
        # 锁住映射表，保证并发请求对同一 scope/account 只创建一个底层 Task。
        task = _flights.get(key)
        # 根据 task is None 选择对应业务分支。
        if task is None:
            # 没有现存任务时由首个请求创建；后续请求在锁外共享该任务。
            task = asyncio.create_task(
                _fetch_account_quota(
                    account_id=account_id,
                    enterprise_id=enterprise_id,
                    scope_key=scope_key,
                    reason=reason,
                    allow_unverified=allow_unverified,
                    lease_owner=lease_owner,
                )
            )
            # 准备 _flights[key]，作为当前流程的中间状态或输出数据。
            _flights[key] = task
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # shield 使调用方取消只影响当前等待者，不取消负责落库的底层采集任务。
        return await asyncio.shield(task)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with _flight_guard:
            # 仅当表中仍指向同一个且已结束的 Task 时清理，避免误删新一轮任务。
            if _flights.get(key) is task and task.done():
                # 调用 pop 完成当前阶段的外部交互或状态处理。
                _flights.pop(key, None)


# 业务意图：实际执行主动采集、落库与推进 poll 状态.
async def _fetch_account_quota(
    *,
    account_id: int,
    enterprise_id: int | None,
    scope_key: str,
    reason: str,
    allow_unverified: bool,
    lease_owner: str | None,
) -> DurableQuotaObservation:
    """实际执行主动采集、落库与推进 poll 状态.

    阶段：加载目标 -> ActiveHttp 拉取 -> 投影 persist -> 推进 next_poll_at -> commit。
    """
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 _load_target 获取 (account, _provider, source)，供后续业务分支继续处理。
        account, _provider, source = await _load_target(session, account_id, scope_key)
        # 来源必须使用当前支持的公共 HTTP 查询模式。
        if source.acquisition_mode != "active_http":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountQuotaRuntimeError("quota_source_acquisition_mode_invalid")
        # 未启用来源默认禁止主动采集；allow_unverified 只供连通性测试绕过该门槛。
        if not source.enabled and not allow_unverified:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountQuotaRuntimeError("quota_source_disabled")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # reason 允许调用方传入枚举或其持久化字符串，其他值立即转为配置错误。
            fetch_reason = reason if isinstance(reason, QuotaFetchReason) else QuotaFetchReason(reason)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError as exc:
            # 原因不在枚举集合中时不应继续构造请求。
            raise AccountQuotaRuntimeError("quota_source_definition_invalid") from exc
        # 手动刷新和试连立即执行；定时采集仍检查冷却，所有触发方式保留并发保护。
        await _guard_quota_poll(session, account, reason=fetch_reason, lease_owner=lease_owner)
        # 调用 quota_source_definition 获取 definition，供后续业务分支继续处理。
        definition = quota_source_definition(source)
        # 准备 request_definition，作为当前流程的中间状态或输出数据。
        request_definition = definition.request
        # 上面对来源模式的检查保证主动来源具有 request；断言保护内部不变量。
        assert request_definition is not None
        # 调用 _credential_context 获取 (external_id, credential_handle)，供后续业务分支继续处理。
        external_id, credential_handle = await _credential_context(
            session,
            account,
            auth_scheme=request_definition.auth_scheme,
        )
        # 调用 all 获取 rows，供后续业务分支继续处理。
        rows = (
            (
                await session.execute(
                    select(AccountQuotaWindow).where(
                        AccountQuotaWindow.scope_key == account.scope_key,
                        AccountQuotaWindow.account_id == account.id,
                    )
                )
            )
            .scalars()
            .all()
        )
        # 保留历史观测供调度与失败诊断使用，不据此补算上游字段。
        previous_resources = tuple(_previous_resource(row) for row in rows)
        # 准备 previous，作为当前流程的中间状态或输出数据。
        previous = {resource.key: resource for resource in previous_resources}
        # 调用 _transport 获取 transport，供后续业务分支继续处理。
        transport = _transport()
        # 调用 quota_runtime 获取 runtime，供后续业务分支继续处理。
        runtime = ActiveHttpQuotaSource(
            definition,
            _source_validator(transport),
            transport,
        )
        # 所有主动查询统一使用 ActiveHttpQuotaSource.fetch。
        fetch = runtime.fetch
        # 定时采集释放数据库锁后再等待 HTTP，让租约心跳能更新同一 poll 状态。
        if lease_owner is not None:
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await session.commit()
        # 调用 fetch 获取 result，供后续业务分支继续处理。
        result = await fetch(
            QuotaFetchRequest(
                target=AccountQuotaTarget(
                    scope_key=account.scope_key,
                    account_id=account.id,
                    external_account_id=external_id,
                    credential_handle=credential_handle,
                ),
                requested_at=utc_now(),
                previous_resources=previous,
                reason=fetch_reason,
            )
        )
        # HTTP 返回后仍按账号 → poll 租约 → 窗口加锁，与手动查询保持相同顺序。
        account = await session.scalar(select(ProviderAccount).where(
            ProviderAccount.id == account_id, ProviderAccount.scope_key == scope_key,
        ).with_for_update().execution_options(populate_existing=True))
        # 用 account 守住此处前置约束，不满足合法路径时立即拒绝继续
        if account is None:
            # 终止 _fetch_account_quota 此条失败路径，将异常交给调用方决定后续处理
            raise AccountQuotaRuntimeError("provider_account_not_found", status_code=404)
        # 旧来源的迟到响应不能污染新来源的额度或估算基线。
        if account.quota_source_id != source.id:
            # 终止 _fetch_account_quota 此条失败路径，将异常交给调用方决定后续处理
            raise AccountQuotaRuntimeError("quota_source_version_conflict", status_code=409)
        # 依据 lease_owner 区分处理路径，保证 _fetch_account_quota 只执行适用分支
        if lease_owner is not None:
            # 丢失租约必须在任何投影写入前停止，并由任务收尾释放当前事务。
            await _lock_poll_claim(session, account_id, scope_key, lease_owner)
        # 成功响应中已缺失的旧资源不能继续展示；失败时保留上次观测并显示采集错误。
        if result.status in {QuotaObservationStatus.SUCCEEDED, QuotaObservationStatus.PARTIAL}:
            # HTTP 期间其他查询可能已写入新数据；重新加锁读取，旧响应不得清空更新的快照。
            rows = (
                (
                    await session.execute(
                        select(AccountQuotaWindow)
                        .where(
                            AccountQuotaWindow.scope_key == account.scope_key,
                            AccountQuotaWindow.account_id == account.id,
                        )
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                )
                .scalars()
                .all()
            )
            # 按此处筛选与映射规则准备 observed_keys，限定后续处理的数据范围
            observed_keys = {resource.key for resource in result.resources}
            # 经 _db_datetime 取得 observed_at，供 _fetch_account_quota 后续步骤使用
            observed_at = _db_datetime(result.observed_at)
            # 逐轮处理 rows，使 _fetch_account_quota 按声明的范围推进
            for row in rows:
                # 依据 _previous_resource(…).key、observed_keys、row.observed_at、observed… 区分处理路径，保证 _fetch_account_quota 只…
                if _previous_resource(row).key not in observed_keys and row.observed_at < observed_at:
                    # 保存 row.status, row.quality 的阶段状态，供 _fetch_account_quota 后续判断与输出复用
                    row.status = row.quality = "unknown"
                    # 保存 row.limit_value, row.used_value, row.remaining_value, row.uti… 的阶段状态，供 _fetch_account_quota 后续…
                    row.limit_value = row.used_value = row.remaining_value = row.utilization = None
                    # 保存 row.unit, row.reset_at 的阶段状态，供 _fetch_account_quota 后续判断与输出复用
                    row.unit = row.reset_at = None
                    # 保存 row.stale_at, row.observed_at 的阶段状态，供 _fetch_account_quota 后续判断与输出复用
                    row.stale_at = row.observed_at = observed_at
                    # 推进 row.version 的累计状态，让后续判定包含本轮处理结果
                    row.version += 1
                    # 为 _fetch_account_quota 固定 row.attributes 的成员与顺序，后续处理以此集合为边界
                    row.attributes = {"data_origin": "upstream", "missing_resource": True}
        # 调用 persist 获取 persistence，供后续业务分支继续处理。
        persistence = await AccountQuotaProjectionService(SqlAlchemyQuotaProjectionRepository(session)).persist(
            # 落库委托投影层：幂等观测 + LWW 窗口（非消费台账）。
            PersistQuotaObservationCommand(
                enterprise_id=enterprise_id,
                scope_key=scope_key,
                source=QuotaObservationSource.ACTIVE_HTTP,
                result=result,
            )
        )

        # Only applied supplier observations may advance capacity; stale/replayed resources are ignored.
        from app.domains.supply.capacity_estimation import observe_subscription_capacity

        # 等待 observe_subscription_capacity 完成 _fetch_account_quota 此阶段的边界操作
        await observe_subscription_capacity(
            session, account, source, observation_id=persistence.observation_id, observed_at=result.observed_at,
            applied_keys={(key.window_type.value, key.native_resource_code) for key in persistence.applied_resources},
        )
        # 调用 _advance_poll_state 获取 next_poll_at，供后续业务分支继续处理。
        next_poll_at = await _advance_poll_state(
            session,
            account,
            source,
            result,
            lease_owner=lease_owner,
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return DurableQuotaObservation(result, persistence, next_poll_at)


# 业务意图：跨进程序列化账户查询；仅定时采集受持久化冷却约束。
async def _guard_quota_poll(
    session: AsyncSession,
    account: ProviderAccount,
    *,
    reason: QuotaFetchReason,
    lease_owner: str | None,
) -> None:
    """跨进程序列化账户查询；仅定时采集受持久化冷却约束。"""
    # 对账户行加锁并刷新对象，保证 manual_status 检查与本次账户查询使用同一最新状态。
    await session.scalar(
        select(ProviderAccount)
        .where(
            ProviderAccount.id == account.id,
            ProviderAccount.scope_key == account.scope_key,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 账户已被解绑/禁用时要求重新绑定，不能在旧身份上继续查询。
    if account.manual_status != "enabled":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("quota_source_account_disabled")
    # 锁住 poll 状态后检查下次时间和其他 owner 的有效租约。
    state = await session.scalar(
        select(AccountQuotaPollState)
        .where(
            AccountQuotaPollState.account_id == account.id,
            AccountQuotaPollState.scope_key == account.scope_key,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 调用 _db_datetime 获取 now，供后续业务分支继续处理。
    now = _db_datetime(utc_now())
    # 正在执行的查询不能被其他调用覆盖；与定时冷却区分，避免要求用户等待轮询周期。
    if (
        state is not None
        and state.lease_owner not in {None, lease_owner}
        and state.lease_expires_at is not None
        and state.lease_expires_at > now
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("quota_source_poll_in_progress", status_code=409)
    # 根据 state is not None and reason is QuotaFetchReason.SCHEDULED and (state.next_poll_a… 选择对应业务分支。
    if state is not None and reason is QuotaFetchReason.SCHEDULED and state.next_poll_at > now:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AccountQuotaRuntimeError("quota_source_poll_throttled", status_code=429)


# 业务意图：连通性测试返回观测结果，供企业配置验证和启用。
async def test_quota_source(
    *,
    source_id: int,
    account_id: int,
    enterprise_id: int | None,
    # 试连必须执行 API 发起时的定义，防止释放请求事务后悄悄换测新配置。
    expected_version: int,
) -> QuotaObservationResult:
    """连通性测试返回观测结果，供企业配置验证和启用。

    Args:
        source_id: 来源 ID。
        account_id: 用于取凭据的账户 ID。
        enterprise_id: 范围。
        expected_version: 发起试连时读取的配置版本。

    Returns:
        仅观测结果（无 persistence）。

    Raises:
        AccountQuotaRuntimeError: 目标不存在或来源配置非法。
    """
    # 与正式采集使用相同的 scope 规则，保证账户和来源不会跨范围混用。
    scope_key = "system" if enterprise_id is None else f"enterprise:{enterprise_id}"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 scalar 获取 account，供后续业务分支继续处理。
        account = await session.scalar(
            select(ProviderAccount).where(
                ProviderAccount.id == account_id,
                ProviderAccount.scope_key == scope_key,
            )
        )
        # 调用 scalar 获取 source，供后续业务分支继续处理。
        source = await session.scalar(
            select(ProviderQuotaSource).where(
                ProviderQuotaSource.id == source_id,
                ProviderQuotaSource.scope_key == scope_key,
            )
        )
        # 任一测试目标不存在都以 404 结束，避免使用不相关的账户/来源继续测试。
        if account is None or source is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountQuotaRuntimeError("quota_source_test_target_not_found", status_code=404)
        # 来源必须属于该账户的 provider 且资源模式一致。
        if source.provider_id != account.provider_id or source.resource_mode != account.availability_mode:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AccountQuotaRuntimeError("quota_source_account_mode_mismatch")
        # 测试同样拒绝系统来源，避免绕过企业配置的执行边界。
        if source.scope != "enterprise" or source.enterprise_id != account.enterprise_id:
            # 终止 test_quota_source 此条失败路径，将异常交给调用方决定后续处理
            raise AccountQuotaRuntimeError("quota_source_test_target_not_found", status_code=404)
        # 独立会话读取后先检查版本，配置已改变时不读取凭据、不发出上游请求。
        if source.version != expected_version:
            # 终止 test_quota_source 此条失败路径，将异常交给调用方决定后续处理
            raise AccountQuotaRuntimeError("quota_source_version_conflict", status_code=409)
        # 先转换通用查询定义；非法配置由 quota_source_definition 映射为运行时错误。
        definition = quota_source_definition(source)
        # 主动定义必须带 request，断言保护 validator/definition 的内部不变量。
        assert definition.request is not None
        # 调用 _credential_context 获取 (external_id, credential_handle)，供后续业务分支继续处理。
        external_id, credential_handle = await _credential_context(
            session,
            account,
            auth_scheme=definition.request.auth_scheme,
        )
        # 调用 _transport 获取 transport，供后续业务分支继续处理。
        transport = _transport()
        # 调用 ActiveHttpQuotaSource 获取 runtime，供后续业务分支继续处理。
        runtime = ActiveHttpQuotaSource(definition, _source_validator(transport), transport)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await runtime.fetch(
            QuotaFetchRequest(
                target=AccountQuotaTarget(
                    account.scope_key,
                    account.id,
                    external_id,
                    credential_handle,
                ),
                requested_at=utc_now(),
                reason=QuotaFetchReason.CONNECTION_TEST,
            )
        )


# 业务意图：计算带确定性 jitter 的下次到期时间。
def _jittered_due(
    *,
    account_id: int,
    source_id: int,
    completed_at: datetime,
    seconds: int,
    jitter_ratio: Decimal,
) -> datetime:
    """计算带确定性 jitter 的下次到期时间。

    jitter 只会提前轮询，不会让本来新鲜的数据在下次计划采集前过期。
    """
    # 使用账户、来源和完成时间生成稳定样本，使同一结果的调度不会随进程随机变化。
    digest = hashlib.sha256(f"{account_id}:{source_id}:{completed_at.isoformat()}".encode()).digest()
    # 准备 sample，作为当前流程的中间状态或输出数据。
    sample = Decimal(int.from_bytes(digest[:8], "big")) / Decimal(2**64)
    # factor 位于 [1-jitter_ratio, 1]，因此只缩短间隔，不把下一次采集推迟到基础间隔之后。
    factor = Decimal("1") - sample * jitter_ratio
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return completed_at + timedelta(seconds=float(Decimal(seconds) * factor))


# 业务意图：根据采集结果推进 poll 状态并释放租约.
async def _advance_poll_state(
    session,
    account: ProviderAccount,
    source: ProviderQuotaSource,
    result: QuotaObservationResult,
    *,
    lease_owner: str | None,
) -> datetime | None:
    """根据采集结果推进 poll 状态并释放租约.

    阶段：
    - 成功/PARTIAL：清零连续失败，按 interval 计算 next_poll_at；
    - 失败：连续失败加一，按指数退避计算重试间隔；
    - 若 failure.retry_at 更晚，取 max；
    - 清空 lease_owner/过期时间。

    锁：对 AccountQuotaPollState ``with_for_update``。
    若 lease 已被他人持有（与传入 lease_owner 不符），不覆盖 next_poll_at。
    """
    # 调用 scalar 获取 state，供后续业务分支继续处理。
    state = await session.scalar(
        select(AccountQuotaPollState)
        .where(
            AccountQuotaPollState.account_id == account.id,
            AccountQuotaPollState.scope_key == account.scope_key,
        )
        .with_for_update()
    )
    # 只有启用轮询且尚无状态行时才创建初始状态。
    if state is None and source.poll_enabled:
        # 调用 AccountQuotaPollState 获取 state，供后续业务分支继续处理。
        state = AccountQuotaPollState(
            enterprise_id=account.enterprise_id,
            scope=account.scope,
            scope_key=account.scope_key,
            account_id=account.id,
            next_poll_at=_db_datetime(result.completed_at),
            consecutive_failures=0,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        session.add(state)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await session.flush()
    # 停轮询来源没有状态行时不需要推进调度，返回 None 结束本次更新。
    if state is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 定时采集必须仍持有原 owner；owner 已变化时抛出 LeaseLostError，阻止覆盖他人状态。
    if lease_owner is not None and state.lease_owner != lease_owner:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LeaseLostError("quota poll result no longer owns its claim")
    # 调用 _poll_policy 获取 policy，供后续业务分支继续处理。
    policy = _poll_policy(source)
    # 调用 _db_datetime 获取 state.last_attempt_at，供后续业务分支继续处理。
    state.last_attempt_at = _db_datetime(result.completed_at)
    # SUCCEEDED/PARTIAL 都代表本次有可用观测，成功分支清零失败次数并使用正常间隔。
    succeeded = result.status in {
        QuotaObservationStatus.SUCCEEDED,
        QuotaObservationStatus.PARTIAL,
    }
    # 根据 succeeded 选择对应业务分支。
    if succeeded:
        # 调用 _db_datetime 获取 state.last_success_at，供后续业务分支继续处理。
        state.last_success_at = _db_datetime(result.completed_at)
        # 准备 state.consecutive_failures，作为当前流程的中间状态或输出数据。
        state.consecutive_failures = 0
        # 准备 state.last_error_code，作为当前流程的中间状态或输出数据。
        state.last_error_code = None
        # 准备 seconds，作为当前流程的中间状态或输出数据。
        seconds = policy.interval_seconds
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 失败分支累计连续失败并按指数退避，防止异常来源被高频重试。
        state.consecutive_failures += 1
        # 准备 state.last_error_code，作为当前流程的中间状态或输出数据。
        state.last_error_code = result.failure.code if result.failure else "quota_source_failed"
        # 调用 min 获取 seconds，供后续业务分支继续处理。
        seconds = min(
            policy.failure_retry_max_seconds,
            policy.failure_retry_min_seconds * (2 ** min(state.consecutive_failures - 1, 16)),
        )
        # 退避被 failure_retry_max_seconds 截断，指数最高 2^16 以限制计算增长。
    # 调用 _jittered_due 获取 due，供后续业务分支继续处理。
    due = _jittered_due(
        account_id=account.id,
        source_id=source.id,
        completed_at=result.completed_at,
        seconds=seconds,
        jitter_ratio=policy.jitter_ratio,
    )
    # 上游明确给出更晚的 retry_at 时不能早于该时间，取两者较晚值。
    if result.failure is not None and result.failure.retry_at is not None:
        # 调用 max 获取 due，供后续业务分支继续处理。
        due = max(due, result.failure.retry_at)
    # 调用 _db_datetime 获取 state.next_poll_at，供后续业务分支继续处理。
    state.next_poll_at = _db_datetime(due)
    # 准备 state.lease_owner，作为当前流程的中间状态或输出数据。
    state.lease_owner = None
    # 准备 state.lease_expires_at，作为当前流程的中间状态或输出数据。
    state.lease_expires_at = None
    # 准备 state.version，作为当前流程的中间状态或输出数据。
    state.version += 1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return due




# 业务意图：找取到期且无效租约的 poll 状态并占领租约.
async def _claim_due_poll_states(limit: int = 200) -> list[_PollClaim]:
    """找取到期且无效租约的 poll 状态并占领租约.

    锁策略：``with_for_update(skip_locked=True)``，多 worker 并发时跳过已锁行，
    避免死锁与重复占领。租约默认 60s。

    Args:
        limit: 单次最多占领条数。

    Returns:
        已写入 lease_owner 的 claim 列表。
    """
    # 调用 utc_now 获取 now，供后续业务分支继续处理。
    now = utc_now()
    # 准备 lease_until，作为当前流程的中间状态或输出数据。
    lease_until = now + timedelta(seconds=settings.ACCOUNT_QUOTA_POLL_LEASE_SECONDS)
    # 准备 owner，作为当前流程的中间状态或输出数据。
    owner = f"quota-poll-{uuid4().hex}"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 只查询到期、来源仍启用且企业仍有效的公共 HTTP 来源，并跳过其他 worker 已锁行。
        rows = (
            await session.execute(
                select(AccountQuotaPollState, ProviderAccount)
                .join(
                    ProviderAccount,
                    and_(
                        ProviderAccount.id == AccountQuotaPollState.account_id,
                        ProviderAccount.scope_key == AccountQuotaPollState.scope_key,
                    ),
                )
                .join(
                    ProviderQuotaSource,
                    and_(
                        ProviderQuotaSource.id == ProviderAccount.quota_source_id,
                        ProviderQuotaSource.scope_key == ProviderAccount.quota_source_scope_key,
                    ),
                )
                .join(
                    Provider,
                    and_(
                        Provider.id == ProviderAccount.provider_id,
                        Provider.scope_key == ProviderAccount.provider_scope_key,
                    ),
                )
                .outerjoin(Enterprise, Enterprise.id == ProviderAccount.enterprise_id)
                .where(
                    AccountQuotaPollState.next_poll_at <= _db_datetime(now),
                    or_(
                        AccountQuotaPollState.lease_expires_at.is_(None),
                        AccountQuotaPollState.lease_expires_at <= _db_datetime(now),
                    ),
                    ProviderAccount.manual_status == "enabled",
                    Provider.status == "active",
                    ProviderQuotaSource.enabled.is_(True),
                    ProviderQuotaSource.scope == "enterprise",
                    ProviderQuotaSource.scope_key == ProviderAccount.scope_key,
                    ProviderQuotaSource.enterprise_id == ProviderAccount.enterprise_id,
                    ProviderQuotaSource.poll_enabled.is_(True),
                    ProviderQuotaSource.acquisition_mode == "active_http",
                    or_(ProviderAccount.enterprise_id.is_(None), Enterprise.is_active.is_(True)),
                )
                .order_by(AccountQuotaPollState.next_poll_at, AccountQuotaPollState.id)
                .limit(limit)
                .with_for_update(skip_locked=True)
                # skip_locked：他 worker 已锁的行直接跳过，防止坐等死锁
            )
        ).all()
        # 准备 claims，作为当前流程的中间状态或输出数据。
        claims = []
        # 将查询结果逐行写入本次 owner 和租约过期时间，再生成供执行阶段使用的 claim。
        for state, account in rows:
            # 准备 state.lease_owner，作为当前流程的中间状态或输出数据。
            state.lease_owner = owner
            # 调用 _db_datetime 获取 state.lease_expires_at，供后续业务分支继续处理。
            state.lease_expires_at = _db_datetime(lease_until)
            # 准备 state.version，作为当前流程的中间状态或输出数据。
            state.version += 1
            # 占领租约：过期后可被其他 worker 重新 claim（崩溃恢复）
            claims.append(_PollClaim(account.id, account.enterprise_id, account.scope_key, owner))
        # 一次提交原子化发布所有 claim；提交后其他 worker 才能看到新的租约。
        await session.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return claims


# 业务意图：在短事务中仅续期当前且未过期的轮询 owner。
async def _renew_poll_claim(claim: _PollClaim) -> bool:
    """在短事务中仅续期当前且未过期的轮询 owner。"""
    # 调用 _db_datetime 获取 now，供后续业务分支继续处理。
    now = _db_datetime(utc_now())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session, session.begin():
        # 调用 execute 获取 result，供后续业务分支继续处理。
        result = await session.execute(
            update(AccountQuotaPollState)
            .where(
                AccountQuotaPollState.account_id == claim.account_id,
                AccountQuotaPollState.scope_key == claim.scope_key,
                AccountQuotaPollState.lease_owner == claim.lease_owner,
                AccountQuotaPollState.lease_expires_at > now,
            )
            .values(lease_expires_at=now + timedelta(seconds=settings.ACCOUNT_QUOTA_POLL_LEASE_SECONDS))
        )
        # 仅更新一行才表示 owner 和租约仍匹配；0 行表示租约已丢失或被接管。
        return bool(cast(CursorResult, result).rowcount == 1)


# 业务意图：在包括投影在内的所有观测写入前栅栏式校验租约。
async def _lock_poll_claim(session, account_id: int, scope_key: str, lease_owner: str) -> None:
    """在包括投影在内的所有观测写入前栅栏式校验租约。"""
    # 调用 scalar 获取 state，供后续业务分支继续处理。
    state = await session.scalar(
        select(AccountQuotaPollState)
        .where(
            AccountQuotaPollState.account_id == account_id,
            AccountQuotaPollState.scope_key == scope_key,
            AccountQuotaPollState.lease_owner == lease_owner,
            AccountQuotaPollState.lease_expires_at > _db_datetime(utc_now()),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 没有匹配的未过期 owner 时禁止继续写观测，防止旧 worker 覆盖新 owner 的结果。
    if state is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LeaseLostError("quota poll claim expired or was replaced")


# 业务意图：采集异常/业务错误时释放租约并按退避推迟 next_poll_at。
async def _release_failed_claim(claim: _PollClaim, code: str) -> None:
    """采集异常/业务错误时释放租约并按退避推迟 next_poll_at。

    若 lease_owner 已不匹配（被他人接管）则直接返回，避免误释放。
    """
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 scalar 获取 state，供后续业务分支继续处理。
        state = await session.scalar(
            select(AccountQuotaPollState)
            .where(
                AccountQuotaPollState.account_id == claim.account_id,
                AccountQuotaPollState.scope_key == claim.scope_key,
            )
            .with_for_update()
        )
        # 状态不存在、owner 已变化或租约过期都表示当前 claim 无权修改，直接结束。
        if (
            state is None
            or state.lease_owner != claim.lease_owner
            or state.lease_expires_at is None
            or state.lease_expires_at <= _db_datetime(utc_now())
        ):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 调用 get 获取 account，供后续业务分支继续处理。
        account = await session.get(ProviderAccount, claim.account_id)
        # 账户或来源可能已删除；来源缺失时使用保守的 60 秒重试默认值。
        source = (
            await session.get(ProviderQuotaSource, account.quota_source_id)
            if account is not None and account.quota_source_id is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 准备 state.consecutive_failures，作为当前流程的中间状态或输出数据。
        state.consecutive_failures += 1
        # 调用 _db_datetime 获取 state.last_attempt_at，供后续业务分支继续处理。
        state.last_attempt_at = _db_datetime(utc_now())
        # 准备 state.last_error_code，作为当前流程的中间状态或输出数据。
        state.last_error_code = code[:64]
        # 准备 retry_seconds，作为当前流程的中间状态或输出数据。
        retry_seconds = 60
        # 来源存在时按其退避策略计算，否则保留默认重试间隔。
        if source is not None:
            # 调用 _poll_policy 获取 policy，供后续业务分支继续处理。
            policy = _poll_policy(source)
            # 调用 min 获取 retry_seconds，供后续业务分支继续处理。
            retry_seconds = min(
                policy.failure_retry_max_seconds,
                policy.failure_retry_min_seconds * (2 ** min(state.consecutive_failures - 1, 16)),
            )
        # 调用 _db_datetime 获取 state.next_poll_at，供后续业务分支继续处理。
        state.next_poll_at = _db_datetime(utc_now() + timedelta(seconds=retry_seconds))
        # 准备 state.lease_owner，作为当前流程的中间状态或输出数据。
        state.lease_owner = None
        # 准备 state.lease_expires_at，作为当前流程的中间状态或输出数据。
        state.lease_expires_at = None
        # 准备 state.version，作为当前流程的中间状态或输出数据。
        state.version += 1
        # 提交后租约被清空，后续 worker 可在 next_poll_at 到期时重新 claim。
        await session.commit()


# 业务意图：执行一轮到期账户轮询。
async def run_account_quota_poll_pass() -> int:
    """执行一轮到期账户轮询。

    先 claim，再以信号量限制并发调用 ``fetch_account_quota``；
    失败则 ``_release_failed_claim`` 并记日志。

    Returns:
        成功完成的账户数。
    """

    # 复用共享边界 app.background.results，避免在本模块复制其规则
    from app.background.results import record_pass_counts

    # 初始化本轮指标，避免上一轮 worker 的计数残留。
    record_pass_counts(claimed=0)
    # 调用 max 获取 concurrency，供后续业务分支继续处理。
    concurrency = max(1, int(getattr(settings, "ACCOUNT_QUOTA_POLL_CONCURRENCY", 10)))
    # 并发度至少为 1；信号量限制同一进程同时执行的主动采集数。
    semaphore = asyncio.Semaphore(concurrency)

    # 业务意图：执行单个 claim：成功返回 True，失败释放租约并返回 False.
    async def execute(claim: _PollClaim) -> bool:
        """执行单个 claim：成功返回 True，失败释放租约并返回 False."""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with semaphore:
            # 准备 item_ids，作为当前流程的中间状态或输出数据。
            item_ids = {"enterprise_id": claim.enterprise_id, "account_id": claim.account_id}
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # claim 在租约上下文中执行；结果即使带业务 failure 也代表本次采集完成。
                observation = await fetch_account_quota(
                    account_id=claim.account_id,
                    enterprise_id=claim.enterprise_id,
                    reason=QuotaFetchReason.SCHEDULED,
                    lease_owner=claim.lease_owner,
                )
                # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
                record_pass_counts(
                    succeeded=int(observation.result.failure is None),
                    failed=int(observation.result.failure is not None),
                )
                # 根据 observation.result.failure is not None 选择对应业务分支。
                if observation.result.failure is not None:
                    # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                    log_item_result(
                        "failed",
                        entity="quota_account",
                        identifiers=item_ids,
                        reason_code=observation.result.failure.code,
                    )
                # fetch_account_quota 已完成结果处理，True 表示该 claim 正常走完持久化路径。
                return True
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except LeaseLostError:
                # owner 丢失时不能释放他人的租约，仅计为 skipped 并记录信息。
                record_pass_counts(skipped=1)
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "skipped",
                    entity="quota_account",
                    identifiers=item_ids,
                    reason_code="lease_lost",
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except AccountQuotaRuntimeError as exc:
                # 可预期的业务/配置错误计为 skipped，并按错误码释放当前 claim 进入退避。
                record_pass_counts(skipped=1)
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "skipped",
                    entity="quota_account",
                    identifiers=item_ids,
                    reason_code=exc.code,
                    error=exc,
                )
                # 调用 _release_failed_claim 完成当前阶段的外部交互或状态处理。
                await _release_failed_claim(claim, exc.code)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception as exc:
                # 未分类异常计为 failed，使用通用错误码释放 claim 后继续其他账户。
                record_pass_counts(failed=1)
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "failed",
                    entity="quota_account",
                    identifiers=item_ids,
                    error=exc,
                )
                # 调用 _release_failed_claim 完成当前阶段的外部交互或状态处理。
                await _release_failed_claim(claim, "quota_poll_exception")
            # 三类异常都在本处结束单个 claim，返回 False 不计入 completed。
            return False

    # 准备 completed，作为当前流程的中间状态或输出数据。
    completed = 0
    # 准备 remaining，作为当前流程的中间状态或输出数据。
    remaining = 200
    # 分批 claim，最多处理 200 条；每批完成后再领取下一批避免一次性占满租约。
    while remaining > 0:
        # 调用 _claim_due_poll_states 获取 claims，供后续业务分支继续处理。
        claims = await _claim_due_poll_states(limit=min(concurrency, remaining))
        # 没有可领取的到期状态时本轮自然结束。
        if not claims:
            # 根据当前条件调整循环控制流。
            break
        # 调用 len 获取 remaining，供后续业务分支继续处理。
        remaining -= len(claims)
        # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
        record_pass_counts(claimed=len(claims))
        # 同批任务并发执行；TaskGroup 退出后才汇总每个任务的布尔完成结果。
        async with asyncio.TaskGroup() as group:
            # 准备 tasks，作为当前流程的中间状态或输出数据。
            tasks = [group.create_task(execute(claim)) for claim in claims]
        # 调用 sum 获取 completed，供后续业务分支继续处理。
        completed += sum(task.result() for task in tasks)

    # Finalize pending bands even when an exhausted account has no new quota query to claim.
    from app.domains.supply.capacity_estimation import finalize_pending_capacities

    # 等待 finalize_pending_capacities 完成 run_account_quota_poll_pass 此阶段的边界操作
    await finalize_pending_capacities(async_session)
    # 返回正常完成的 claim 数，不把 skipped/failed 计入成功数。
    return completed


# 业务意图：后台循环：按配置间隔反复执行 poll pass，传播取消。
async def account_quota_poll_loop() -> None:
    """后台循环：按配置间隔反复执行 poll pass，传播取消。

    单轮异常不会打断循环；CancelledError 向上抛出。
    """
    # 调用 max 获取 interval，供后续业务分支继续处理。
    interval = max(5, int(getattr(settings, "ACCOUNT_QUOTA_POLL_SCAN_SECONDS", 15)))
    # 常驻循环持续扫描；每轮结束后等待 interval 秒再开始下一轮。
    while True:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 run_account_quota_poll_pass 完成当前阶段的外部交互或状态处理。
            await run_account_quota_poll_pass()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except asyncio.CancelledError:
            # 任务取消是关闭信号，必须原样抛出让宿主完成优雅退出。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception:
            # 单轮普通异常只记录并继续下一轮，避免一次故障终止后台扫描器。
            logger.exception("Account quota poll pass failed")
        # 调用 sleep 完成当前阶段的外部交互或状态处理。
        await asyncio.sleep(interval)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AccountQuotaRuntimeError",
    "DurableQuotaObservation",
    "account_quota_poll_loop",
    "fetch_account_quota",
    "quota_source_definition",
    "run_account_quota_poll_pass",
    "test_quota_source",
]
