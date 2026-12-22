"""Enterprise-aware management APIs for retained domain configuration capabilities.

企业管理 API：归档策略/状态、供应商模型同步，以及保留域配置资源的通用 CRUD。
"""

# 模块说明：实现 management_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 批量导出保留输入迭代顺序，只在同步处理相同类型时复用列元数据。
from collections.abc import AsyncGenerator, Iterable, Mapping

# Model discovery may stop before EOF; close its iterator before returning the error.
from contextlib import aclosing

# 装配 UTC, date, datetime 依赖，使 management_api 使用标准接口完成其职责
from datetime import UTC, date, datetime

# 装配 Decimal 依赖，使 management_api 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 management_api 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 management_api 使用标准接口完成其职责
import json

# 装配 Any, NamedTuple, cast 依赖，使 management_api 使用标准接口完成其职责
from typing import Any, NamedTuple, cast

# 装配 urlsplit, urlunsplit 依赖，使 management_api 使用标准接口完成其职责
from urllib.parse import urlsplit, urlunsplit

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, Query

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# HTTP instants require an explicit offset; naive UTC is reserved for persistence.
from pydantic import AwareDatetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Column, func, inspect, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import require_admin_or_enterprise_owner

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import created, error, success

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord

# 复用共享边界 app.domains.accounting.service_tier_policy_api，避免在本模块复制其规则
from app.domains.accounting.service_tier_policy_api import router as service_tier_policy_router

# 复用共享边界 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import (
    AccountHealthHourly,
    ActiveSubjectDaily,
    AggregationWatermark,
    ProjectDepartmentDaily,
    UsageDaily,
    UsageHourly,
    UsageStatement,
    UsageStatementLine,
)

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用共享边界 app.domains.archival.models，避免在本模块复制其规则
from app.domains.archival.models import ArchiveManifest

# 复用共享边界 app.domains.archival.policy，避免在本模块复制其规则
from app.domains.archival.policy import ArchivePolicy

# 复用共享边界 app.domains.archival.runtime，避免在本模块复制其规则
from app.domains.archival.runtime import (
    resolve_cold_directory,
    run_archive_for_enterprise,
)

# 通用资源仍限定为同一声明式 ORM 注册表，保留 select/inspect 的模型类型。
from app.domains.base import Base

# 复用共享边界 app.domains.business_time，避免在本模块复制其规则
from app.domains.business_time import inherited_timezone

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import (
    ExportSchedule,
    NotificationChannel,
    OAConfig,
    SSOConfig,
)

# 复用共享边界 app.domains.configuration.secrets，避免在本模块复制其规则
from app.domains.configuration.secrets import (
    create_configuration_secret,
    update_configuration_secret,
)

# 复用共享边界 app.domains.credentials，避免在本模块复制其规则
from app.domains.credentials import (
    CredentialScope,
    CredentialSecretBinding,
    CredentialSecretReference,
    CredentialVault,
    SqlAlchemyCredentialRepository,
)

# 复用共享边界 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import (
    ProviderApiKeyCredential,
    ProviderCredential,
)

# 共享防懒加载读取；管理接口仍使用 mapper 的列 key 和自己的值格式。
from app.domains.model_support import serialize_loaded_columns

# 复用共享边界 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用共享边界 app.domains.platform.models.audit_log_archive，避免在本模块复制其规则
from app.domains.platform.models.audit_log_archive import AuditLogArchive

# 复用共享边界 app.domains.platform.models.employee_oauth_identity，避免在本模块复制其规则
from app.domains.platform.models.employee_oauth_identity import EmployeeOAuthIdentity

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.oa_offboard_log，避免在本模块复制其规则
from app.domains.platform.models.oa_offboard_log import OAOffboardLog

# 认证依赖提供 User，企业作用域读取沿用其可空整数字段契约。
from app.domains.platform.models.user import User

# 商业资源写入和报表动作共用授权准入；列表及历史读取保持可用。
from app.domains.platform.services.licensing_enforcement import require_components, require_report_delivery

# 复用共享边界 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import _credential_key_provider, _fingerprint_keyring

# 复用共享边界 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import LOCAL_PROVIDER_TYPES

# 复用共享边界 app.domains.supply.model_discovery，避免在本模块复制其规则
from app.domains.supply.model_discovery import record_account_discovery

# 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用共享边界 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import QuotaTransportError

# 复用共享边界 app.domains.supply.quota_runtime.http_transport，避免在本模块复制其规则
from app.domains.supply.quota_runtime.http_transport import _resolve_public_ips

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value

# 管理查询与 OA 回调共用 Decimal 字符串转换，微小额度和零也不用科学计数法。
from app.utils.time_utils import db_datetime, parse_api_datetime


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/management", tags=["domain-management"])
# 调用 router.include_router 完成 management_api 此阶段的边界操作
router.include_router(service_tier_policy_router)


# 业务意图：可管理资源的模型、写权限与隐藏字段。
class Resource(NamedTuple):
    """可管理资源的模型、写权限与隐藏字段。"""

    # 管理资源只能绑定领域 ORM 模型，而非任意 Python 类型。
    model: type[Base]
    # 准备 writable，作为当前流程的中间状态或输出数据。
    writable: bool = True
    # 准备 admin_only，作为当前流程的中间状态或输出数据。
    admin_only: bool = False
    # 调用 frozenset 获取 hidden，供后续业务分支继续处理。
    hidden: frozenset[str] = frozenset()


# 业务意图：部分资源的关键字、状态和时间过滤字段。
class RecordQuerySpec(NamedTuple):
    """部分资源的关键字、状态和时间过滤字段。"""

    # 准备 search_fields，作为当前流程的中间状态或输出数据。
    search_fields: tuple[str, ...]
    # 准备 status_field，作为当前流程的中间状态或输出数据。
    status_field: str | None
    # 准备 time_field，作为当前流程的中间状态或输出数据。
    time_field: str


# 准备 RESOURCES，作为当前流程的中间状态或输出数据。
RESOURCES = {
    "sso-configs": Resource(SSOConfig),
    "oa-configs": Resource(OAConfig),
    "notification-channels": Resource(NotificationChannel),
    "export-schedules": Resource(ExportSchedule),
    "employee-oauth-identities": Resource(EmployeeOAuthIdentity, writable=False),
    "oa-offboard-logs": Resource(OAOffboardLog, writable=False),
    "provider-models": Resource(ProviderModel, writable=False),
    "provider-account-models": Resource(ProviderAccountModel, writable=False),
    "usage-hourly": Resource(UsageHourly, writable=False),
    "usage-daily": Resource(UsageDaily, writable=False),
    "active-subject-daily": Resource(ActiveSubjectDaily, writable=False),
    "account-health-hourly": Resource(AccountHealthHourly, writable=False),
    "project-department-daily": Resource(ProjectDepartmentDaily, writable=False),
    "aggregation-watermarks": Resource(AggregationWatermark, writable=False),
    "usage-statements": Resource(UsageStatement, writable=False),
    "usage-statement-lines": Resource(UsageStatementLine, writable=False),
}

# 准备 RECORD_QUERY_SPECS，作为当前流程的中间状态或输出数据。
RECORD_QUERY_SPECS = {
    "oa-offboard-logs": RecordQuerySpec(
        ("email", "employee_no", "event_id", "dept_code", "reason", "source_ip"),
        "status",
        "created_at",
    ),
    "employee-oauth-identities": RecordQuerySpec(
        ("subject", "email"),
        None,
        "bound_at",
    ),
}

# 管理资源的只读查询保留；仅其配置写操作需要对应商业组件。
RESOURCE_LICENSE_COMPONENTS = {
    "sso-configs": "integrations.sso",
    "oa-configs": "integrations.oa_offboarding",
}


def _is_component_deactivation_only(resource_name: str, body: dict[str, Any], current: dict[str, Any]) -> bool:
    """Allow an idempotent SSO/OA disable without granting other unlicensed edits."""
    # A component recovery path may turn an integration off, but cannot alter any other submitted field.
    if resource_name not in RESOURCE_LICENSE_COMPONENTS:
        # 将 此分支约定的值 交还调用方，作为 _is_component_deactivation_only 的处理结果
        return False
    # 保存 active_field 的阶段状态，供 _is_component_deactivation_only 后续判断与输出复用
    active_field = "enabled" if resource_name == "sso-configs" else "is_active"
    # 将 active_field、current、all、body.get、key 交还调用方，作为 _is_component_deactivation_only 的处理结果
    return (
        active_field in current
        and body.get(active_field) is False
        and all(key == active_field or value == current.get(key) for key, value in body.items())
    )


# 准备 _MODEL_SYNC_MAX_RESPONSE_BYTES，作为当前流程的中间状态或输出数据。
_MODEL_SYNC_MAX_RESPONSE_BYTES = 1024 * 1024
# 准备 _MODEL_SYNC_MAX_ITEMS，作为当前流程的中间状态或输出数据。
_MODEL_SYNC_MAX_ITEMS = 1000


# 业务意图：按路径名取资源定义。
def _resource(name: str) -> Resource:
    """按路径名取资源定义。"""

    # 调用 get 获取 resource，供后续业务分支继续处理。
    resource = RESOURCES.get(name)
    # 根据 resource is None 选择对应业务分支。
    if resource is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise KeyError(name)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return resource


# 业务意图：admin_only 资源仅系统管理员可访问。
def _allowed(resource: Resource, user) -> bool:
    """admin_only 资源仅系统管理员可访问。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return not resource.admin_only or user.is_admin()


# 业务意图：把日期、Decimal、bytes 转成响应值。
def _value(value: Any) -> Any:
    """把日期、Decimal、bytes 转成响应值。"""

    # 根据 isinstance(value, (date, datetime)) 选择对应业务分支。
    if isinstance(value, (date, datetime)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        # Shared serialization identifies database instants as UTC.
        return json_value(value)
    # 与 OA 和其他领域共用转换器，保持十进制文本精度而不经过浮点数。
    if isinstance(value, Decimal):
        # 将 json_value、value 交还调用方，作为 _value 的处理结果
        return json_value(value)
    # 根据 isinstance(value, bytes) 选择对应业务分支。
    if isinstance(value, bytes):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.hex()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：查询时间转 UTC naive。
def _query_datetime(value: datetime | None) -> datetime | None:
    """查询时间转 UTC naive。"""

    # 根据 value is None or value.tzinfo is None 选择对应业务分支。
    if value is None or value.tzinfo is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC).replace(tzinfo=None)


# 业务意图：仅导出已经加载且允许公开的字段。
def _public(item: Any, resource: Resource, *, columns: Iterable[Column[Any]] | None = None) -> dict[str, Any]:
    """仅导出已经加载且允许公开的字段。"""

    # 单对象即时解析 mapper；列表可传入同次扫描的列集合，隐藏规则仍逐字段检查。
    if columns is None:
        # 保存 columns 的阶段状态，供 _public 后续判断与输出复用
        columns = inspect(type(item)).columns
    # 按此处筛选与映射规则准备 names，限定后续处理的数据范围
    names = (column.key for column in columns if column.key not in resource.hidden)
    # 将 serialize_loaded_columns、item、names、_value 交还调用方，作为 _public 的处理结果
    return serialize_loaded_columns(item, names, serializer=_value)


def _public_many(items: Iterable[Any], resource: Resource) -> list[dict[str, Any]]:
    """批量导出管理响应，相邻同类型复用 mapper 列但不共享实例状态或字段值。"""
    # 状态只属于当前同步调用；空列表不检查 mapper，混合类型立即切换列集合。
    previous_type: type[Any] | None = None
    # 为 _public_many 固定 columns 的成员与顺序，后续处理以此集合为边界
    columns: Iterable[Column[Any]] = ()
    # 为 _public_many 固定 result 的成员与顺序，后续处理以此集合为边界
    result: list[dict[str, Any]] = []
    # 逐轮处理 items，使 _public_many 按声明的范围推进
    for item in items:
        # 经 type 取得 item_type，供 _public_many 后续步骤使用
        item_type = type(item)
        # 依据 item_type、previous_type 区分处理路径，保证 _public_many 只执行适用分支
        if item_type is not previous_type:
            # 保存 columns 的阶段状态，供 _public_many 后续判断与输出复用
            columns = inspect(item_type).columns
            # 保存 previous_type 的阶段状态，供 _public_many 后续判断与输出复用
            previous_type = item_type
        # 每个对象仍独立检查其当前 loaded/expired/committed 状态及隐藏字段。
        result.append(_public(item, resource, columns=columns))
    # 将 result 交还调用方，作为 _public_many 的处理结果
    return result


# 业务意图：管理员可用 body 选企业，租户用户固定本企业。
def _enterprise_id(user: User, body: dict[str, Any] | None = None) -> int | None:
    """管理员可用 body 选企业，租户用户固定本企业。"""

    # 调用 get 获取 requested，供后续业务分支继续处理。
    requested = (body or {}).get("enterprise_id")
    # 根据 user.is_admin() 选择对应业务分支。
    if user.is_admin():
        # 根据 requested is None 选择对应业务分支。
        if requested is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 int 获取 enterprise_id，供后续业务分支继续处理。
            enterprise_id = int(requested)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (TypeError, ValueError):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return enterprise_id if enterprise_id > 0 else None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return user.enterprise_id


# 业务意图：读取正整数外键，非法则视为空。
def _reference_id(body: dict[str, Any], field: str) -> int | None:
    """读取正整数外键，非法则视为空。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 int 获取 reference_id，供后续业务分支继续处理。
        reference_id = int(body[field]) if body.get(field) is not None else 0
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return reference_id if reference_id > 0 else None


# 业务意图：把 scope_key 解析成系统或企业凭证范围。
def _credential_scope(scope_key: str) -> CredentialScope:
    """把 scope_key 解析成系统或企业凭证范围。"""

    # 根据 scope_key == 'system' 选择对应业务分支。
    if scope_key == "system":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CredentialScope.system()
    # 调用 partition 获取 (prefix, separator, value)，供后续业务分支继续处理。
    prefix, separator, value = scope_key.partition(":")
    # 根据 prefix != 'enterprise' or separator != ':' or (not value.isdigit()) or (int(value… 选择对应业务分支。
    if prefix != "enterprise" or separator != ":" or not value.isdigit() or int(value) <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("provider credential scope is invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CredentialScope.enterprise(int(value))


# 业务意图：Read one provider account secret just long enough to call its model API.
async def _provider_sync_auth(
    db: AsyncSession,
    account: ProviderAccount,
) -> tuple[dict[str, str], dict[str, str]]:
    """Read one provider account secret just long enough to call its model API.

    只为调用模型列表 API 短暂取出明文，用完关闭。
    """

    # 无鉴权是账号明确的上游契约，公开模型端点不需要伪造一份密钥。
    if account.auth_scheme == "none":
        # 将 此分支约定的值 交还调用方，作为 _provider_sync_auth 的处理结果
        return {}, {}
    # 根据 account.credential_id is None 选择对应业务分支。
    if account.credential_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("供应商账户没有可用凭据")
    # 调用 scalar 获取 provider_credential，供后续业务分支继续处理。
    provider_credential = await db.scalar(
        select(ProviderCredential).where(
            ProviderCredential.id == account.credential_id,
            ProviderCredential.scope_key == account.scope_key,
        )
    )
    # 根据 provider_credential is None 选择对应业务分支。
    if provider_credential is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("供应商账户凭据不存在")

    # 调用 _credential_scope 获取 scope，供后续业务分支继续处理。
    scope = _credential_scope(account.scope_key)
    # 调用 CredentialVault 获取 vault，供后续业务分支继续处理。
    vault = CredentialVault(
        SqlAlchemyCredentialRepository(db),
        _credential_key_provider(),
        _fingerprint_keyring(),
    )
    # 根据 provider_credential.credential_type == 'api_key' 选择对应业务分支。
    if provider_credential.credential_type == "api_key":
        # 调用 scalar 获取 binding，供后续业务分支继续处理。
        binding = await db.scalar(
            select(ProviderApiKeyCredential).where(
                ProviderApiKeyCredential.credential_id == provider_credential.id,
                ProviderApiKeyCredential.scope_key == account.scope_key,
            )
        )
        # 根据 binding is None 选择对应业务分支。
        if binding is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("供应商 API 密钥配置不存在")
        # 调用 CredentialSecretReference 获取 reference，供后续业务分支继续处理。
        reference = CredentialSecretReference(
            scope=scope,
            credential_id=provider_credential.credential_id,
            binding=CredentialSecretBinding("provider_api_key", "api_key"),
        )
        # 调用 read_secret 获取 read，供后续业务分支继续处理。
        read = await vault.read_secret(reference)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 reveal_text 获取 secret，供后续业务分支继续处理。
            secret = read.secret.reveal_text()
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 close 完成当前阶段的外部交互或状态处理。
            read.secret.close()
        # 准备 prefix，作为当前流程的中间状态或输出数据。
        prefix = binding.value_prefix or ("Bearer " if binding.parameter_name.lower() == "authorization" else "")
        # 准备 value，作为当前流程的中间状态或输出数据。
        value = f"{prefix}{secret}"
        # 根据 binding.placement == 'query' 选择对应业务分支。
        if binding.placement == "query":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {}, {binding.parameter_name: value}
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {binding.parameter_name: value}, {}

    # 显式终止当前流程并向上层传递可识别的错误。
    raise ValueError("供应商账户凭据类型不支持自动拉取模型")


# 业务意图：拼出 https 模型列表地址，拒绝内嵌凭据。
def _provider_models_url(provider: Provider, account: ProviderAccount) -> str:
    """拼出 https 模型列表地址，拒绝内嵌凭据。"""

    # 调用 strip 获取 base_url，供后续业务分支继续处理。
    base_url = str(account.base_url or provider.api_base_url or "").strip()
    # 调用 urlsplit 获取 parsed，供后续业务分支继续处理。
    parsed = urlsplit(base_url)
    # 根据 parsed.scheme.lower() != 'https' or not parsed.hostname or parsed.username is not… 选择对应业务分支。
    if (
        parsed.scheme.lower() != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("供应商接口地址必须使用不含凭据的 HTTPS 地址")

    # 准备 config，作为当前流程的中间状态或输出数据。
    config = provider.adapter_config if isinstance(provider.adapter_config, Mapping) else {}
    # 准备 configured_path，作为当前流程的中间状态或输出数据。
    configured_path = config.get("models_endpoint")
    # 根据 configured_path 选择对应业务分支。
    if configured_path:
        # 调用 strip 获取 endpoint_path，供后续业务分支继续处理。
        endpoint_path = str(configured_path).strip()
        # 根据 not endpoint_path.startswith('/') or endpoint_path.startswith('//') 选择对应业务分支。
        if not endpoint_path.startswith("/") or endpoint_path.startswith("//"):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("供应商模型接口路径无效")
        # 准备 path，作为当前流程的中间状态或输出数据。
        path = endpoint_path
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 path，作为当前流程的中间状态或输出数据。
        path = f"{parsed.path.rstrip('/')}/models"
    # 根据 not path.startswith('/') 选择对应业务分支。
    if not path.startswith("/"):
        # 准备 path，作为当前流程的中间状态或输出数据。
        path = f"/{path}"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return urlunsplit((parsed.scheme.lower(), parsed.netloc, path, parsed.query, ""))


# 业务意图：从常见包络字段取出模型数组。
def _remote_model_items(payload: Any) -> list[Any]:
    """从常见包络字段取出模型数组。"""

    # 根据 isinstance(payload, list) 选择对应业务分支。
    if isinstance(payload, list):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return payload
    # 根据 isinstance(payload, Mapping) 选择对应业务分支。
    if isinstance(payload, Mapping):
        # 遍历 ('data', 'models', 'items', 'results')，逐项执行当前集合的处理逻辑。
        for key in ("data", "models", "items", "results"):
            # 根据 key in payload 选择对应业务分支。
            if key in payload:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return _remote_model_items(payload[key])
    # 显式终止当前流程并向上层传递可识别的错误。
    raise ValueError("供应商模型接口返回格式不支持")


# 业务意图：归一远程模型并限制最大条数。
def _normalize_remote_models(payload: Any) -> list[dict[str, Any]]:
    """归一远程模型并限制最大条数。"""

    # 准备 normalized，作为当前流程的中间状态或输出数据。
    normalized: list[dict[str, Any]] = []
    # 调用 set 获取 seen，供后续业务分支继续处理。
    seen: set[str] = set()
    # 遍历 _remote_model_items(payload)，逐项执行当前集合的处理逻辑。
    for item in _remote_model_items(payload):
        # 根据 isinstance(item, str) 选择对应业务分支。
        if isinstance(item, str):
            # 调用 strip 获取 model_name，供后续业务分支继续处理。
            model_name = item
            # 准备 display_name，作为当前流程的中间状态或输出数据。
            display_name = model_name
            # 准备 metadata，作为当前流程的中间状态或输出数据。
            metadata = None
        # 根据 isinstance(item, Mapping) 选择对应业务分支。
        elif isinstance(item, Mapping):
            # 调用 strip 获取 model_name，供后续业务分支继续处理。
            model_name = str(item.get("id") or item.get("model_name") or item.get("model") or item.get("name") or "")
            # 调用 strip 获取 display_name，供后续业务分支继续处理。
            display_name = str(item.get("display_name") or item.get("name") or model_name).strip()
            # 准备 metadata，作为当前流程的中间状态或输出数据。
            metadata = {
                str(key): value
                for key, value in item.items()
                if key not in {"id", "model_name", "model", "name", "display_name"}
            }
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 根据当前条件调整循环控制流。
            continue
        # 根据 not model_name or len(model_name) > 128 or model_name in seen 选择对应业务分支。
        if not model_name.strip() or len(model_name) > 255 or model_name in seen:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 add 完成当前阶段的外部交互或状态处理。
        seen.add(model_name)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        normalized.append(
            {
                "model_name": model_name,
                "display_name": display_name[:128] or model_name,
                "model_metadata": metadata or None,
            }
        )
        # 根据 len(normalized) >= _MODEL_SYNC_MAX_ITEMS 选择对应业务分支。
        if len(normalized) >= _MODEL_SYNC_MAX_ITEMS:
            # 根据当前条件调整循环控制流。
            break
    # 根据 not normalized 选择对应业务分支。
    if not normalized:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("供应商模型接口没有返回可用模型")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized


# 业务意图：流式读取响应，超过 1MB 直接拒绝。
async def _read_bounded_model_response(response: httpx.Response) -> bytes:
    """流式读取响应，超过 1MB 直接拒绝。"""

    # 调用 bytearray 获取 body，供后续业务分支继续处理。
    body = bytearray()
    # HTTPX's iterator is an async generator; close it here instead of deferring cleanup to loop shutdown.
    async with aclosing(cast(AsyncGenerator[bytes, None], response.aiter_bytes())) as chunks:
        # 逐轮处理 chunks，使 _read_bounded_model_response 按声明的范围推进
        async for chunk in chunks:
            # Reject oversized data before it enters the retained model response.
            if len(body) + len(chunk) > _MODEL_SYNC_MAX_RESPONSE_BYTES:
                # 终止 _read_bounded_model_response 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("供应商模型接口响应过大")
            # The caller only parses a complete, bounded response.
            body.extend(chunk)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return bytes(body)


# 业务意图：解析公网地址后拉取模型列表，失败转成业务错误。
async def _fetch_provider_models(
    provider: Provider,
    account: ProviderAccount,
    db: AsyncSession,
) -> tuple[str, list[dict[str, Any]]]:
    """解析公网地址后拉取模型列表，失败转成业务错误。"""

    # 调用 _provider_models_url 获取 url，供后续业务分支继续处理。
    url = _provider_models_url(provider, account)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 hostname，作为当前流程的中间状态或输出数据。
        hostname = urlsplit(url).hostname
        # 根据 not hostname 选择对应业务分支。
        if not hostname:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("供应商接口地址缺少主机名")
        # 调用 _resolve_public_ips 完成当前阶段的外部交互或状态处理。
        await _resolve_public_ips(hostname)
        # 调用 _provider_sync_auth 获取 (headers, params)，供后续业务分支继续处理。
        headers, params = await _provider_sync_auth(db, account)
        # 调用 max 获取 timeout，供后续业务分支继续处理。
        timeout = max(1.0, int(provider.request_timeout_ms or 30000) / 1000)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with (
            httpx.AsyncClient(
                timeout=timeout,
                # 关闭环境代理并禁止重定向，降低 SSRF。
                follow_redirects=False,
                trust_env=False,
            ) as client,
            client.stream("GET", url, headers=headers, params=params) as response,
        ):
            # 调用 _read_bounded_model_response 获取 body，供后续业务分支继续处理。
            body = await _read_bounded_model_response(response)
            # 准备 status_code，作为当前流程的中间状态或输出数据。
            status_code = response.status_code
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except QuotaTransportError:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("供应商模型接口地址不可访问") from None
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except httpx.TimeoutException:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("供应商模型接口请求超时") from None
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (httpx.HTTPError, OSError):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("供应商模型接口请求失败") from None

    # 根据 status_code >= 400 选择对应业务分支。
    if status_code >= 400:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"供应商模型接口返回 HTTP {status_code}")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 loads 获取 payload，供后续业务分支继续处理。
        payload = json.loads(body)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("供应商模型接口返回的不是 JSON") from None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return url, _normalize_remote_models(payload)


# 业务意图：按列 Python 类型把请求值写入模型。
def _coerce(column, value: Any) -> Any:
    """按列 Python 类型把请求值写入模型。"""

    # 根据 value is None 选择对应业务分支。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 python_type，作为当前流程的中间状态或输出数据。
        python_type = column.type.python_type
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except NotImplementedError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value
    # 根据 python_type is datetime and isinstance(value, str) 选择对应业务分支。
    if python_type is datetime and isinstance(value, str):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        # Convert the instant before dropping its offset for the UTC-only database.
        return db_datetime(parse_api_datetime(value))
    # 根据 python_type is date and isinstance(value, str) 选择对应业务分支。
    if python_type is date and isinstance(value, str):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return date.fromisoformat(value)
    # 根据 python_type is Decimal 选择对应业务分支。
    if python_type is Decimal:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Decimal(str(value))
    # 根据 python_type is bytes and isinstance(value, str) 选择对应业务分支。
    if python_type is bytes and isinstance(value, str):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return bytes.fromhex(value)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：写入可变字段；更新时不允许改 enterprise_id。
def _apply(item, resource: Resource, body: dict[str, Any], *, creating: bool) -> None:
    """写入可变字段；更新时不允许改 enterprise_id。"""

    # 通用管理接口也必须严格校验安全开关，禁止 null、数字或字符串误关 2FA。
    if isinstance(item, SSOConfig) and "require_two_factor" in body and type(body["require_two_factor"]) is not bool:
        # 终止 _apply 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("require_two_factor must be a boolean")
    # 准备 columns，作为当前流程的中间状态或输出数据。
    columns = {column.key: column for column in inspect(resource.model).columns}
    # Retain the server-owned anchor unless the user actually reschedules the occurrence.
    old_anchor = (item.schedule_spec or {}).get("calendar_anchor_v1") if isinstance(item, ExportSchedule) else None
    # 保存 reset_calendar 的阶段状态，供 _apply 后续判断与输出复用
    reset_calendar = creating or (
        isinstance(item, ExportSchedule)
        and any(
            key in body and _coerce(columns[key], body[key]) != getattr(item, key)
            for key in ("frequency", "next_run_at")
        )
    )
    # 准备 blocked，作为当前流程的中间状态或输出数据。
    blocked = {"id", "created_at", "updated_at", *resource.hidden}
    # Execution watermarks belong to the worker; form round trips must not rewrite report history.
    if isinstance(item, ExportSchedule):
        # 通过 blocked.update 维护 _apply 的阶段集合，使后续成员处理基于最新状态
        blocked.update({"last_run_at", "last_error_code"})
    # 遍历 body.items()，逐项执行当前集合的处理逻辑。
    for key, value in body.items():
        # 根据 key in blocked or key not in columns 选择对应业务分支。
        if key in blocked or key not in columns:
            # 根据当前条件调整循环控制流。
            continue
        # 更新禁止改 enterprise_id，防止记录被挪到其他租户。
        if key == "enterprise_id" and not creating:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        setattr(item, key, _coerce(columns[key], value))
    # 根据 isinstance(item, ExportSchedule) 选择对应业务分支。
    if isinstance(item, ExportSchedule):
        # Ignore client attempts to inject/erase internal anchor metadata, including advanced JSON edits.
        spec = {key: value for key, value in (item.schedule_spec or {}).items() if key != "calendar_anchor_v1"}
        # 依据 reset_calendar、old_anchor 区分处理路径，保证 _apply 只执行适用分支
        if not reset_calendar and old_anchor is not None:
            # 保存 spec['calendar_anchor_v1'] 的阶段状态，供 _apply 后续判断与输出复用
            spec["calendar_anchor_v1"] = old_anchor
        # 保存 item.schedule_spec 的阶段状态，供 _apply 后续判断与输出复用
        item.schedule_spec = spec
        # 调用 dumps 获取 canonical，供后续业务分支继续处理。
        canonical = json.dumps(item.filter_spec or {}, sort_keys=True, separators=(",", ":"))
        # 调用 digest 获取 item.filter_hash，供后续业务分支继续处理。
        item.filter_hash = hashlib.sha256(canonical.encode()).digest()


# 业务意图：识别需要进金库的密钥字段及其 domain/purpose。
def _secret_spec(model: type, body: dict[str, Any]) -> tuple[str, str, str] | None:
    """识别需要进金库的密钥字段及其 domain/purpose。"""

    # 根据 model is SSOConfig 选择对应业务分支。
    if model is SSOConfig:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ("client_secret", "employee_sso", "client_secret")
    # 根据 model is OAConfig 选择对应业务分支。
    if model is OAConfig:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ("webhook_secret", "oa", "webhook_secret")
    # 根据 model is NotificationChannel 选择对应业务分支。
    if model is NotificationChannel:
        # 准备 purpose，作为当前流程的中间状态或输出数据。
        purpose = "smtp_password" if body.get("channel_type") == "smtp" else "webhook_secret"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ("secret", "notification", purpose)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：按企业范围构造查询；无企业的非管理员得到空结果。
def _scope_statement(resource: Resource, user, body: dict[str, Any] | None = None):
    """按企业范围构造查询；无企业的非管理员得到空结果。"""

    # 调用 select 获取 statement，供后续业务分支继续处理。
    statement = select(resource.model)
    # 根据 resource.model is ProviderModel 选择对应业务分支。
    if resource.model is ProviderModel:
        # 调用 _enterprise_id 获取 enterprise_id，供后续业务分支继续处理。
        enterprise_id = _enterprise_id(user, body)
        # 调用 join 获取 statement，供后续业务分支继续处理。
        statement = statement.join(Provider, Provider.id == ProviderModel.provider_id)
        # 根据 enterprise_id is not None 选择对应业务分支。
        if enterprise_id is not None:
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(Provider.enterprise_id == enterprise_id)
        # 根据 not user.is_admin() 选择对应业务分支。
        elif not user.is_admin():
            # 非管理员未解析到企业时用 -1 过滤，结果为空而不是扫全表。
            statement = statement.where(Provider.enterprise_id == -1)
    # 根据 resource.model is ProviderAccountModel 选择对应业务分支。
    elif resource.model is ProviderAccountModel:
        # 调用 _enterprise_id 获取 enterprise_id，供后续业务分支继续处理。
        enterprise_id = _enterprise_id(user, body)
        # 调用 join 获取 statement，供后续业务分支继续处理。
        statement = statement.join(
            ProviderAccount,
            ProviderAccount.id == ProviderAccountModel.provider_account_id,
        )
        # 根据 enterprise_id is not None 选择对应业务分支。
        if enterprise_id is not None:
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(ProviderAccount.enterprise_id == enterprise_id)
        # 根据 not user.is_admin() 选择对应业务分支。
        elif not user.is_admin():
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(ProviderAccount.enterprise_id == -1)
    # 根据 resource.model is EmployeeOAuthIdentity 选择对应业务分支。
    elif resource.model is EmployeeOAuthIdentity:
        # 调用 _enterprise_id 获取 enterprise_id，供后续业务分支继续处理。
        enterprise_id = _enterprise_id(user, body)
        # 调用 join 获取 statement，供后续业务分支继续处理。
        statement = statement.join(SSOConfig, SSOConfig.id == EmployeeOAuthIdentity.sso_config_id)
        # 根据 enterprise_id is not None 选择对应业务分支。
        if enterprise_id is not None:
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(SSOConfig.enterprise_id == enterprise_id)
        # 根据 not user.is_admin() 选择对应业务分支。
        elif not user.is_admin():
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(SSOConfig.enterprise_id == -1)
    # 根据 hasattr(resource.model, 'enterprise_id') 选择对应业务分支。
    elif hasattr(resource.model, "enterprise_id"):
        # 调用 _enterprise_id 获取 enterprise_id，供后续业务分支继续处理。
        enterprise_id = _enterprise_id(user, body)
        # 根据 enterprise_id is not None 选择对应业务分支。
        if enterprise_id is not None:
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(resource.model.enterprise_id == enterprise_id)
        # 根据 not user.is_admin() 选择对应业务分支。
        elif not user.is_admin():
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(resource.model.enterprise_id == -1)
    # 根据 hasattr(resource.model, 'deleted_at') 选择对应业务分支。
    if hasattr(resource.model, "deleted_at"):
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = statement.where(resource.model.deleted_at.is_(None))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return statement


# 业务意图：创建/更新时校验外键与当前企业一致。
async def _references_allowed(
    db: AsyncSession,
    resource: Resource,
    user,
    body: dict[str, Any],
) -> bool:
    """创建/更新时校验外键与当前企业一致。"""

    # 调用 _enterprise_id 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id = _enterprise_id(user, body)
    # 根据 enterprise_id is None and (not user.is_admin()) 选择对应业务分支。
    if enterprise_id is None and not user.is_admin():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 根据 resource.model is ProviderModel 选择对应业务分支。
    if resource.model is ProviderModel:
        # 调用 _reference_id 获取 provider_id，供后续业务分支继续处理。
        provider_id = _reference_id(body, "provider_id")
        # 根据 provider_id is None 选择对应业务分支。
        if provider_id is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
        # 调用 where 获取 provider_query，供后续业务分支继续处理。
        provider_query = select(Provider.id).where(Provider.id == provider_id)
        # 根据 enterprise_id is not None 选择对应业务分支。
        if enterprise_id is not None:
            # 调用 where 获取 provider_query，供后续业务分支继续处理。
            provider_query = provider_query.where(Provider.enterprise_id == enterprise_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await db.scalar(provider_query) is not None
    # 根据 resource.model is ProviderAccountModel 选择对应业务分支。
    if resource.model is ProviderAccountModel:
        # 调用 _reference_id 获取 account_id，供后续业务分支继续处理。
        account_id = _reference_id(body, "provider_account_id")
        # 调用 _reference_id 获取 model_id，供后续业务分支继续处理。
        model_id = _reference_id(body, "provider_model_id")
        # 根据 account_id is None or model_id is None 选择对应业务分支。
        if account_id is None or model_id is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
        # 调用 where 获取 account_query，供后续业务分支继续处理。
        account_query = select(ProviderAccount.id, ProviderAccount.enterprise_id, ProviderAccount.provider_id).where(
            ProviderAccount.id == account_id,
        )
        # 调用 where 获取 model_query，供后续业务分支继续处理。
        model_query = (
            select(ProviderModel.id, Provider.enterprise_id, Provider.id, Provider.scope)
            .select_from(ProviderModel)
            .join(Provider, Provider.id == ProviderModel.provider_id)
            .where(ProviderModel.id == model_id)
        )
        # 根据 enterprise_id is not None 选择对应业务分支。
        if enterprise_id is not None:
            # 调用 where 获取 account_query，供后续业务分支继续处理。
            account_query = account_query.where(ProviderAccount.enterprise_id == enterprise_id)
        # 调用 first 获取 account_row，供后续业务分支继续处理。
        account_row = (await db.execute(account_query)).first()
        # 调用 first 获取 model_row，供后续业务分支继续处理。
        model_row = (await db.execute(model_query)).first()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            account_row is not None
            and model_row is not None
            and account_row[2] == model_row[2]
            and model_row[3] == "enterprise"
            and account_row[1] is not None
            and account_row[1] == model_row[1]
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return True


# 业务意图：叠加关键字、状态和时间过滤。
def _record_query_statement(
    statement,
    resource_name: str,
    resource: Resource,
    *,
    keyword: str,
    status: str | None,
    start_at: datetime | None,
    end_at: datetime | None,
):
    """叠加关键字、状态和时间过滤。"""

    # 调用 get 获取 spec，供后续业务分支继续处理。
    spec = RECORD_QUERY_SPECS.get(resource_name)
    # 根据 spec is None 选择对应业务分支。
    if spec is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return statement
    # 准备 model，作为当前流程的中间状态或输出数据。
    model = resource.model
    # 根据 keyword.strip() 选择对应业务分支。
    if keyword.strip():
        # 准备 pattern，作为当前流程的中间状态或输出数据。
        pattern = f"%{keyword.strip()}%"
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = statement.where(or_(*(getattr(model, field).ilike(pattern) for field in spec.search_fields)))
    # 根据 status and spec.status_field 选择对应业务分支。
    if status and spec.status_field:
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = statement.where(getattr(model, spec.status_field) == status)
    # 调用 getattr 获取 time_column，供后续业务分支继续处理。
    time_column = getattr(model, spec.time_field)
    # 根据 start_at is not None 选择对应业务分支。
    if start_at is not None:
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = statement.where(time_column >= start_at)
    # 根据 end_at is not None 选择对应业务分支。
    if end_at is not None:
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = statement.where(time_column <= end_at)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return statement


# 业务意图：从企业 config 读出已校验的归档策略。
def _storage_settings(enterprise: Enterprise) -> dict[str, Any]:
    """从企业 config 读出已校验的归档策略。"""

    # 准备 config，作为当前流程的中间状态或输出数据。
    config = enterprise.config if isinstance(enterprise.config, dict) else {}
    # 调用 from_config 获取 policy，供后续业务分支继续处理。
    policy = ArchivePolicy.from_config(config)
    # 调用 validate 完成当前阶段的外部交互或状态处理。
    policy.validate()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "enterprise_id": enterprise.id,
        "archive_enabled": policy.enabled,
        "usage_log_retention_days": policy.usage_hot_days,
        "usage_log_warm_retention_days": policy.usage_warm_days,
        "audit_log_hot_retention_days": policy.audit_hot_days,
        "audit_log_warm_retention_days": policy.audit_warm_days,
        "cold_data_export_path": policy.cold_export_path,
    }


# 业务意图：解析并加载当前可管理的企业。
async def _storage_enterprise(
    db: AsyncSession,
    user,
    requested_enterprise_id: int | None,
    *,
    lock: bool = False,
) -> Enterprise | None:
    """解析并加载当前可管理的企业。"""

    # 调用 _enterprise_id 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id = _enterprise_id(
        user,
        {"enterprise_id": requested_enterprise_id} if requested_enterprise_id is not None else None,
    )
    # 根据 enterprise_id is None 选择对应业务分支。
    if enterprise_id is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 保留原有 scalar 查询边界；模型查询结果明确为企业或不存在，不改变会话调用契约。
    statement = select(Enterprise).where(Enterprise.id == enterprise_id)
    # 依据 lock 区分处理路径，保证 _storage_enterprise 只执行适用分支
    if lock:
        # All config writers merge under the same lock so unrelated sections survive concurrent saves.
        statement = statement.with_for_update().execution_options(populate_existing=True)
    # 异步调用完成后保留 enterprise，供 _storage_enterprise 后续步骤使用
    enterprise: Enterprise | None = await db.scalar(statement)
    # 将 enterprise 交还调用方，作为 _storage_enterprise 的处理结果
    return enterprise


# 业务意图：获取归档存储设置。
@router.get("/storage-settings")
async def get_storage_settings(
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """获取归档存储设置。

    业务用途：返回热/温保留天数和冷导出路径。

    权限要求：admin 或 enterprise_owner。管理员必须传 enterprise_id。
    """

    # 调用 _storage_enterprise 获取 enterprise，供后续业务分支继续处理。
    enterprise = await _storage_enterprise(db, current_user, enterprise_id)
    # 根据 enterprise is None 选择对应业务分支。
    if enterprise is None:
        # 准备 code，作为当前流程的中间状态或输出数据。
        code = "enterprise_id_required" if current_user.is_admin() and enterprise_id is None else "enterprise_not_found"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(code, 400 if code == "enterprise_id_required" else 404)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=_storage_settings(enterprise))


# 业务意图：更新归档存储设置。
@router.put("/storage-settings")
async def update_storage_settings(
    body: dict[str, Any] = Body(...),
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """更新归档存储设置。

    业务用途：校验热<温层级后再写入企业 config。

    权限要求：admin 或 enterprise_owner。
    """

    # 调用 _storage_enterprise 获取 enterprise，供后续业务分支继续处理。
    enterprise = await _storage_enterprise(db, current_user, enterprise_id, lock=True)
    # 根据 enterprise is None 选择对应业务分支。
    if enterprise is None:
        # 准备 code，作为当前流程的中间状态或输出数据。
        code = "enterprise_id_required" if current_user.is_admin() and enterprise_id is None else "enterprise_not_found"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(code, 400 if code == "enterprise_id_required" else 404)
    # 调用 _storage_settings 获取 current_settings，供后续业务分支继续处理。
    current_settings = _storage_settings(enterprise)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 get 获取 archive_enabled，供后续业务分支继续处理。
        archive_enabled = body.get(
            "archive_enabled",
            current_settings["archive_enabled"],
        )
        # 根据 isinstance(archive_enabled, str) 选择对应业务分支。
        if isinstance(archive_enabled, str):
            # 准备 archive_enabled，作为当前流程的中间状态或输出数据。
            archive_enabled = archive_enabled.strip().lower() in {
                "1",
                "true",
                "yes",
                "on",
            }
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 bool 获取 archive_enabled，供后续业务分支继续处理。
            archive_enabled = bool(archive_enabled)
        # 调用 int 获取 usage_days，供后续业务分支继续处理。
        usage_days = int(
            body.get(
                "usage_log_retention_days",
                current_settings["usage_log_retention_days"],
            )
        )
        # 调用 int 获取 usage_warm_days，供后续业务分支继续处理。
        usage_warm_days = int(
            body.get(
                "usage_log_warm_retention_days",
                current_settings["usage_log_warm_retention_days"],
            )
        )
        # 调用 int 获取 audit_hot_days，供后续业务分支继续处理。
        audit_hot_days = int(
            body.get(
                "audit_log_hot_retention_days",
                current_settings["audit_log_hot_retention_days"],
            )
        )
        # 调用 int 获取 audit_warm_days，供后续业务分支继续处理。
        audit_warm_days = int(
            body.get(
                "audit_log_warm_retention_days",
                current_settings["audit_log_warm_retention_days"],
            )
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("storage_retention_invalid", 400)
    # 根据 not 7 <= usage_days <= 1095 or not 7 <= audit_hot_days <= 1095 选择对应业务分支。
    if not 7 <= usage_days <= 1095 or not 7 <= audit_hot_days <= 1095:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("storage_retention_invalid", 400)
    # 根据 not usage_days < usage_warm_days <= 3650 选择对应业务分支。
    if not usage_days < usage_warm_days <= 3650:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("usage_storage_tier_order_invalid", 400)
    # 根据 not audit_hot_days < audit_warm_days <= 3650 选择对应业务分支。
    if not audit_hot_days < audit_warm_days <= 3650:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("storage_tier_order_invalid", 400)
    # 调用 strip 获取 cold_path，供后续业务分支继续处理。
    cold_path = str(
        body.get(
            "cold_data_export_path",
            current_settings["cold_data_export_path"],
        )
        or ""
    ).strip()
    # 根据 len(cold_path) > 1024 选择对应业务分支。
    if len(cold_path) > 1024:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("cold_data_export_path_invalid", 400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 ArchivePolicy 获取 policy，供后续业务分支继续处理。
        policy = ArchivePolicy(
            enabled=archive_enabled,
            usage_hot_days=usage_days,
            usage_warm_days=usage_warm_days,
            audit_hot_days=audit_hot_days,
            audit_warm_days=audit_warm_days,
            cold_export_path=cold_path,
        )
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        policy.validate()
        # 调用 resolve_cold_directory 完成当前阶段的外部交互或状态处理。
        resolve_cold_directory(
            cold_path,
            enterprise_id=enterprise.id,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(str(exc), 400)

    # 准备 config，作为当前流程的中间状态或输出数据。
    config = dict(enterprise.config) if isinstance(enterprise.config, dict) else {}
    # 调用 update 完成当前阶段的外部交互或状态处理。
    config.update(
        {
            "archive_enabled": archive_enabled,
            "usage_log_retention_days": usage_days,
            "usage_log_warm_retention_days": usage_warm_days,
            "audit_log_hot_retention_days": audit_hot_days,
            "audit_log_warm_retention_days": audit_warm_days,
            "cold_data_export_path": cold_path,
        }
    )
    # 准备 enterprise.config，作为当前流程的中间状态或输出数据。
    enterprise.config = config
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 调用 refresh 完成当前阶段的外部交互或状态处理。
    await db.refresh(enterprise)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=_storage_settings(enterprise))


# 业务意图：查询归档水位。
@router.get("/archive-status")
async def get_archive_status(
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """查询归档水位。

    业务用途：统计用量/审计的热温冷数量及最近清单。

    权限要求：admin 或 enterprise_owner。
    """

    # 调用 _storage_enterprise 获取 enterprise，供后续业务分支继续处理。
    enterprise = await _storage_enterprise(db, current_user, enterprise_id)
    # 根据 enterprise is None 选择对应业务分支。
    if enterprise is None:
        # 准备 code，作为当前流程的中间状态或输出数据。
        code = "enterprise_id_required" if current_user.is_admin() and enterprise_id is None else "enterprise_not_found"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(code, 400 if code == "enterprise_id_required" else 404)

    # 业务意图：统计某层级归档记录数。
    async def count(model, *conditions) -> int:
        """统计某层级归档记录数。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return int(await db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0)

    # 调用 scalar 获取 last_manifest，供后续业务分支继续处理。
    last_manifest = await db.scalar(
        select(ArchiveManifest)
        .where(ArchiveManifest.enterprise_id == enterprise.id)
        .order_by(ArchiveManifest.completed_at.desc())
        .limit(1)
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={
            "enterprise_id": enterprise.id,
            "usage": {
                "hot": await count(
                    UsageRecord,
                    UsageRecord.enterprise_id == enterprise.id,
                    UsageRecord.archive_tier == "hot",
                ),
                "warm": await count(
                    UsageRecord,
                    UsageRecord.enterprise_id == enterprise.id,
                    UsageRecord.archive_tier == "warm",
                ),
                "cold": await count(
                    UsageRecord,
                    UsageRecord.enterprise_id == enterprise.id,
                    UsageRecord.archive_tier == "cold",
                ),
            },
            "audit": {
                "hot": await count(
                    AuditLog,
                    AuditLog.enterprise_id == enterprise.id,
                ),
                "warm": await count(
                    AuditLogArchive,
                    AuditLogArchive.enterprise_id == enterprise.id,
                    AuditLogArchive.storage_tier == "warm",
                ),
                "cold": await count(
                    AuditLogArchive,
                    AuditLogArchive.enterprise_id == enterprise.id,
                    AuditLogArchive.storage_tier == "cold",
                ),
            },
            "last_manifest": (
                {
                    "id": last_manifest.id,
                    "record_type": last_manifest.record_type,
                    "record_count": last_manifest.record_count,
                    "object_key": last_manifest.object_key,
                    "completed_at": (last_manifest.completed_at.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")),
                }
                if last_manifest is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None
            ),
        }
    )


# 业务意图：立即执行一次归档。
@router.post("/archive-runs")
async def run_archive_now(
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """立即执行一次归档。

    业务用途：对当前企业跑有界热温冷迁移。

    权限要求：admin 或 enterprise_owner。
    """

    # 调用 _storage_enterprise 获取 enterprise，供后续业务分支继续处理。
    enterprise = await _storage_enterprise(db, current_user, enterprise_id)
    # 根据 enterprise is None 选择对应业务分支。
    if enterprise is None:
        # 准备 code，作为当前流程的中间状态或输出数据。
        code = "enterprise_id_required" if current_user.is_admin() and enterprise_id is None else "enterprise_not_found"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(code, 400 if code == "enterprise_id_required" else 404)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 run_archive_for_enterprise 获取 result，供后续业务分支继续处理。
        result = await run_archive_for_enterprise(enterprise.id)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(str(exc), 400)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=result.to_dict())


# 业务意图：同步供应商模型。
@router.post("/provider-models/sync")
async def sync_provider_models(
    body: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """同步供应商模型。

    业务用途：用账户凭据拉取远程模型并 upsert。本地推理供应商请走专用接口。

    权限要求：企业负责人；平台管理员不能执行企业账号发现。
    """

    # 发现会消耗企业凭据；平台总览和通配权限均不能执行企业发现。
    if current_user.is_admin() or current_user.enterprise_id is None:
        # 将 error 交还调用方，作为 sync_provider_models 的处理结果
        return error("forbidden", 403)
    # 根据 body.get、current_user.enterprise_id 识别可提前完成的路径，避免继续执行后续步骤
    if body.get("enterprise_id") not in (None, current_user.enterprise_id):
        # 将 error 交还调用方，作为 sync_provider_models 的处理结果
        return error("forbidden", 403)

    # 准备 resource，作为当前流程的中间状态或输出数据。
    resource = RESOURCES["provider-models"]
    # 根据 not _allowed(resource, current_user) 选择对应业务分支。
    if not _allowed(resource, current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("forbidden", 403)

    # 调用 _reference_id 获取 provider_id，供后续业务分支继续处理。
    provider_id = _reference_id(body, "provider_id")
    # 根据 provider_id is None 选择对应业务分支。
    if provider_id is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("provider_id_required", 400)
    # 准备 provider_conditions，作为当前流程的中间状态或输出数据。
    provider_conditions = [Provider.id == provider_id]
    # 根据 current_user.is_admin() 选择对应业务分支。
    if current_user.is_admin():
        # 根据 body.get('enterprise_id') is not None 选择对应业务分支。
        if body.get("enterprise_id") is not None:
            # 调用 _reference_id 获取 requested_enterprise_id，供后续业务分支继续处理。
            requested_enterprise_id = _reference_id(body, "enterprise_id")
            # 根据 requested_enterprise_id is None 选择对应业务分支。
            if requested_enterprise_id is None:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return error("enterprise_id_invalid", 400)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            provider_conditions.append(Provider.enterprise_id == requested_enterprise_id)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 根据 current_user.enterprise_id is None 选择对应业务分支。
        if current_user.enterprise_id is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("enterprise_not_found", 404)
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        provider_conditions.extend(
            [
                Provider.enterprise_id == current_user.enterprise_id,
                Provider.scope_key == f"enterprise:{current_user.enterprise_id}",
            ]
        )
    # 调用 scalar 获取 provider，供后续业务分支继续处理。
    provider = await db.scalar(select(Provider).where(*provider_conditions))
    # 根据 provider is None 选择对应业务分支。
    if provider is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("provider_not_found", 404)
    # 根据 provider.provider_type in LOCAL_PROVIDER_TYPES 选择对应业务分支。
    if provider.provider_type in LOCAL_PROVIDER_TYPES:
        # 本地推理模型同步有单独通道，避免和公网 /models 混用。
        return error("use_local_inference_model_sync", 409)
    # 根据 provider.status != 'active' 选择对应业务分支。
    if provider.status != "active":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("provider_disabled", 400)

    # 准备 account_conditions，作为当前流程的中间状态或输出数据。
    account_conditions = [
        ProviderAccount.provider_id == provider.id,
        ProviderAccount.provider_scope_key == provider.scope_key,
        ProviderAccount.scope_key == provider.scope_key,
        ProviderAccount.manual_status == "enabled",
        or_(ProviderAccount.auth_scheme == "none", ProviderAccount.credential_id.is_not(None)),
    ]
    # 根据 provider.enterprise_id is None 选择对应业务分支。
    if provider.enterprise_id is None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        account_conditions.append(ProviderAccount.enterprise_id.is_(None))
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        account_conditions.append(ProviderAccount.enterprise_id == provider.enterprise_id)
    # 调用 _reference_id 获取 account_id，供后续业务分支继续处理。
    account_id = _reference_id(body, "account_id")
    # 根据 body.get('account_id') is not None and account_id is None 选择对应业务分支。
    if body.get("account_id") is not None and account_id is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("account_id_invalid", 400)
    # 根据 account_id is not None 选择对应业务分支。
    if account_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        account_conditions.append(ProviderAccount.id == account_id)
    # 调用 scalar_one_or_none 获取 account，供后续业务分支继续处理。
    account = (
        await db.execute(
            select(ProviderAccount)
            .where(*account_conditions)
            .order_by(ProviderAccount.priority.desc(), ProviderAccount.id)
            .limit(1)
        )
    ).scalar_one_or_none()
    # 根据 account is None 选择对应业务分支。
    if account is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("provider_account_required", 400)

    # 发现证据绑定网络调用前的实际账号身份；并发修改不能替换证据归属。
    observed_identity = binding_endpoint_identity(account, provider)
    # 为 sync_provider_models 固定 (observed_provider_id, observed_account_id) 的成员与顺序，后续处理以此集合为边界
    observed_provider_id, observed_account_id = provider.id, account.id
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _fetch_provider_models 获取 (_endpoint, remote_models)，供后续业务分支继续处理。
        _endpoint, remote_models = await _fetch_provider_models(provider, account, db)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(str(exc), 502)

    # 用当前锁定行重新核对端点/凭据，隔离 RR 读视图和会话 identity map。
    provider = await db.scalar(
        select(Provider)
        .where(Provider.id == observed_provider_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 异步调用完成后保留 account，供 sync_provider_models 后续步骤使用
    account = await db.scalar(
        select(ProviderAccount)
        .where(ProviderAccount.id == observed_account_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 依据 provider、account、observed_identity、binding_endpoint_identity 区分处理路径，保证 sync_provider_models 只执行适用分支
    if provider is None or account is None or binding_endpoint_identity(account, provider) != observed_identity:
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 将 error 交还调用方，作为 sync_provider_models 的处理结果
        return error("account_model_identity_changed", 409)
    # 准备 model_names，作为当前流程的中间状态或输出数据。
    model_names = [item["model_name"] for item in remote_models]
    # 调用 all 获取 existing_rows，供后续业务分支继续处理。
    existing_rows = (
        (
            await db.execute(
                select(ProviderModel).where(
                    ProviderModel.provider_id == provider.id,
                    ProviderModel.model_name.in_(model_names),
                )
            )
        )
        .scalars()
        .all()
    )
    # 准备 by_name，作为当前流程的中间状态或输出数据。
    by_name = {row.model_name: row for row in existing_rows}
    # 准备 synced_rows，作为当前流程的中间状态或输出数据。
    synced_rows = []
    # 调用 replace 获取 now，供后续业务分支继续处理。
    now = datetime.now(UTC).replace(tzinfo=None)
    # 准备 created_count，作为当前流程的中间状态或输出数据。
    created_count = 0
    # 准备 updated_count，作为当前流程的中间状态或输出数据。
    updated_count = 0
    # 遍历 remote_models，逐项执行当前集合的处理逻辑。
    for item in remote_models:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = by_name.get(item["model_name"])
        # 根据 row is None 选择对应业务分支。
        if row is None:
            # 调用 ProviderModel 获取 row，供后续业务分支继续处理。
            row = ProviderModel(provider_id=provider.id, model_name=item["model_name"])
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(row)
            # 准备 created_count，作为当前流程的中间状态或输出数据。
            created_count += 1
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 updated_count，作为当前流程的中间状态或输出数据。
            updated_count += 1
        # 准备 row.display_name，作为当前流程的中间状态或输出数据。
        row.display_name = item["display_name"]
        # 准备 row.model_metadata，作为当前流程的中间状态或输出数据。
        row.model_metadata = item["model_metadata"]
        # 准备 row.availability_status，作为当前流程的中间状态或输出数据。
        row.availability_status = "available"
        # 准备 row.last_synced_at，作为当前流程的中间状态或输出数据。
        row.last_synced_at = now
        # 调用 append 完成当前阶段的外部交互或状态处理。
        synced_rows.append(row)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 record_account_discovery 完成当前阶段的外部交互或状态处理。
        await record_account_discovery(db, account, synced_rows, now)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 遍历 synced_rows，逐项执行当前集合的处理逻辑。
        for row in synced_rows:
            # 调用 refresh 完成当前阶段的外部交互或状态处理。
            await db.refresh(row)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("provider_models_sync_failed", 409)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={
            "provider_id": provider.id,
            "provider_name": provider.name,
            "account_id": account.id,
            "count": len(synced_rows),
            "created": created_count,
            "updated": updated_count,
            # 同步结果和列表共用逐行安全导出，保留上游模型顺序。
            "items": _public_many(synced_rows, resource),
        }
    )


# 业务意图：列出管理资源。
@router.get("/{resource_name}")
async def list_resources(
    resource_name: str,
    enterprise_id: int | None = Query(None, gt=0),
    keyword: str = Query("", max_length=200),
    status: str | None = Query(None, max_length=32),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(1000, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """列出管理资源。

    业务用途：按企业范围分页查询 RESOURCES 中的配置或只读聚合。

    权限要求：admin 或 enterprise_owner。
    """

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _resource 获取 resource，供后续业务分支继续处理。
        resource = _resource(resource_name)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except KeyError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_not_found", 404)
    # 根据 not _allowed(resource, current_user) 选择对应业务分支。
    if not _allowed(resource, current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("forbidden", 403)
    # 调用 _query_datetime 获取 start_at，供后续业务分支继续处理。
    start_at = _query_datetime(start_at)
    # 调用 _query_datetime 获取 end_at，供后续业务分支继续处理。
    end_at = _query_datetime(end_at)
    # 根据 start_at is not None and end_at is not None and (start_at > end_at) 选择对应业务分支。
    if start_at is not None and end_at is not None and start_at > end_at:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("invalid_time_range", 400)
    # 准备 scope_body，作为当前流程的中间状态或输出数据。
    scope_body = {"enterprise_id": enterprise_id} if enterprise_id is not None else None
    # 调用 _scope_statement 获取 statement，供后续业务分支继续处理。
    statement = _scope_statement(resource, current_user, scope_body)
    # 调用 _record_query_statement 获取 statement，供后续业务分支继续处理。
    statement = _record_query_statement(
        statement,
        resource_name,
        resource,
        keyword=keyword,
        status=status,
        start_at=start_at,
        end_at=end_at,
    )
    # 准备 total，作为当前流程的中间状态或输出数据。
    total = await db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    # 调用 get 获取 query_spec，供后续业务分支继续处理。
    query_spec = RECORD_QUERY_SPECS.get(resource_name)
    # 准备 order_column，作为当前流程的中间状态或输出数据。
    # 通用注册表从映射表读取主键表达式，避免要求声明式基类拥有所有业务字段。
    order_column = getattr(resource.model, query_spec.time_field) if query_spec else resource.model.__table__.c.id
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        (
            await db.execute(
                statement.order_by(order_column.desc(), resource.model.__table__.c.id.desc())
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={
            # 分页结果复用本次 mapper 列信息，字段和值仍按每个 ORM 对象读取。
            "items": _public_many(rows, resource),
            "total": total,
            "page": page,
            "per_page": per_page,
        }
    )


# 业务意图：创建管理资源。
@router.post("/{resource_name}")
async def create_resource(
    resource_name: str,
    body: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """创建管理资源。

    业务用途：可写资源入库；密钥字段转入凭证金库。

    权限要求：admin 或 enterprise_owner。
    """

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _resource 获取 resource，供后续业务分支继续处理。
        resource = _resource(resource_name)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except KeyError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_not_found", 404)
    # 根据 not resource.writable or not _allowed(resource, current_user) 选择对应业务分支。
    if not resource.writable or not _allowed(resource, current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_is_read_only", 403)
    # 配置新建会改变后续认证或离职联动，先验权再读取凭据或写入配置。
    if component := RESOURCE_LICENSE_COMPONENTS.get(resource_name):
        # 等待 require_components 完成 create_resource 此阶段的边界操作
        await require_components(db, (component,))
    # 调用 model 获取 item，供后续业务分支继续处理。
    item = resource.model()
    # 根据 hasattr(resource.model, 'enterprise_id') 选择对应业务分支。
    if hasattr(resource.model, "enterprise_id"):
        # 调用 _enterprise_id 获取 enterprise_id，供后续业务分支继续处理。
        enterprise_id = _enterprise_id(current_user, body)
        # 根据 enterprise_id is None 选择对应业务分支。
        if enterprise_id is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("enterprise_id_required", 400)
        # 准备 body，作为当前流程的中间状态或输出数据。
        body = {**body, "enterprise_id": enterprise_id}
    # 根据 not await _references_allowed(db, resource, current_user, body) 选择对应业务分支。
    if not await _references_allowed(db, resource, current_user, body):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_reference_forbidden", 403)
    # 调用 _secret_spec 获取 secret_spec，供后续业务分支继续处理。
    secret_spec = _secret_spec(resource.model, body)
    # 新建日程包括暂停草稿均属于商业动作，先验权再写文件或凭证。
    if isinstance(item, ExportSchedule):
        # 等待 require_report_delivery 完成 create_resource 此阶段的边界操作
        await require_report_delivery(db, body.get("filter_spec"))
    # 准备 secret_value，作为当前流程的中间状态或输出数据。
    secret_value = body.pop(secret_spec[0], None) if secret_spec else None
    # 根据 secret_value 选择对应业务分支。
    if secret_value and secret_spec is not None:
        # 准备 (_field, domain, purpose)，作为当前流程的中间状态或输出数据。
        _field, domain, purpose = secret_spec
        # 调用 create_configuration_secret 获取 body['credential_id']，供后续业务分支继续处理。
        body["credential_id"] = await create_configuration_secret(
            db,
            enterprise_id=body["enterprise_id"],
            domain=domain,
            purpose=purpose,
            label=f"{domain}:{body.get('code') or body.get('name') or body.get('channel_code') or 'config'}",
            secret=secret_value,
        )
    # 调用 _apply 完成当前阶段的外部交互或状态处理。
    # Validate calendar ownership before persisting a new internal schedule.
    try:
        # 依据 isinstance、item、ExportSchedule 区分处理路径，保证 create_resource 只执行适用分支
        if isinstance(item, ExportSchedule):
            # 为 create_resource 固定 body 的成员与顺序，后续处理以此集合为边界
            body = {**body, "timezone": await inherited_timezone(db, body["enterprise_id"], body.get("timezone"))}
        # 调用 _apply 完成 create_resource 此阶段的边界操作
        _apply(item, resource, body, creating=True)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ApiBoundaryError, ValueError, TypeError) as exc:
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 将 error、exc.code、isinstance、ApiBoundaryError 交还调用方，作为 create_resource 的处理结果
        return error(exc.code if isinstance(exc, ApiBoundaryError) else "invalid_request", 400)
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(item)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(item)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_create_conflict", 409)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return created(data=_public(item, resource))


# 业务意图：更新管理资源。
@router.put("/{resource_name}/{resource_id}")
async def update_resource(
    resource_name: str,
    resource_id: int,
    body: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """更新管理资源。

    业务用途：带行锁更新；密钥轮换走金库 CAS。

    权限要求：admin 或 enterprise_owner。
    """

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _resource 获取 resource，供后续业务分支继续处理。
        resource = _resource(resource_name)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except KeyError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_not_found", 404)
    # 根据 not resource.writable or not _allowed(resource, current_user) 选择对应业务分支。
    if not resource.writable or not _allowed(resource, current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_is_read_only", 403)
    # 调用 scalar 获取 item，供后续业务分支继续处理。
    item = await db.scalar(
        _scope_statement(resource, current_user).where(resource.model.__table__.c.id == resource_id).with_for_update()
    )
    # 根据 item is None 选择对应业务分支。
    if item is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_not_found", 404)
    # 准备 combined_body，作为当前流程的中间状态或输出数据。
    combined_body = {**_public(item, resource), **body}
    # 允许只停用 SSO/OA 配置作为应急撤权；其他更新仍检查对应组件权益。
    component = RESOURCE_LICENSE_COMPONENTS.get(resource_name)
    # 经 _public 取得 current_values，供 update_resource 后续步骤使用
    current_values = _public(item, resource)
    # 经 _is_component_deactivation_only 取得 deactivating_only，供 update_resource 后续步骤使用
    deactivating_only = _is_component_deactivation_only(resource_name, body, current_values)
    # 依据 component、deactivating_only 区分处理路径，保证 update_resource 只执行适用分支
    if component and not deactivating_only:
        # 等待 require_components 完成 update_resource 此阶段的边界操作
        await require_components(db, (component,))
    # 停用/暂停和历史管理保留，启用或修改仍会运行的日程重新检查。
    if isinstance(item, ExportSchedule) and combined_body.get("status") not in {"paused", "disabled"}:
        # 等待 require_report_delivery 完成 update_resource 此阶段的边界操作
        await require_report_delivery(db, combined_body.get("filter_spec"))
    # 根据 not await _references_allowed(db, resource, current_user, combined_body) 选择对应业务分支。
    if not await _references_allowed(db, resource, current_user, combined_body):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_reference_forbidden", 403)
    # 调用 _secret_spec 获取 secret_spec，供后续业务分支继续处理。
    secret_spec = _secret_spec(resource.model, combined_body)
    # 准备 secret_value，作为当前流程的中间状态或输出数据。
    secret_value = body.pop(secret_spec[0], None) if secret_spec else None
    # 根据 secret_value 选择对应业务分支。
    if secret_value and secret_spec is not None:
        # 准备 (_field, domain, purpose)，作为当前流程的中间状态或输出数据。
        _field, domain, purpose = secret_spec
        # 根据 item.credential_id is None 选择对应业务分支。
        if item.credential_id is None:
            # 调用 create_configuration_secret 获取 item.credential_id，供后续业务分支继续处理。
            item.credential_id = await create_configuration_secret(
                db,
                enterprise_id=item.enterprise_id,
                domain=domain,
                purpose=purpose,
                label=f"{domain}:{getattr(item, 'code', None) or getattr(item, 'name', None) or getattr(item, 'channel_code', None) or item.id}",
                secret=secret_value,
            )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 update_configuration_secret 完成当前阶段的外部交互或状态处理。
            await update_configuration_secret(
                db,
                enterprise_id=item.enterprise_id,
                credential_id=item.credential_id,
                domain=domain,
                purpose=purpose,
                secret=secret_value,
            )
    # 调用 _apply 完成当前阶段的外部交互或状态处理。
    # Existing schedules keep their original timezone across ordinary edits.
    if isinstance(item, ExportSchedule) and "timezone" in body and body["timezone"] != item.timezone:
        # 将 error 交还调用方，作为 update_resource 的处理结果
        return error("business_timezone_locked", 409)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 _apply 完成 update_resource 此阶段的边界操作
        _apply(item, resource, body, creating=False)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, TypeError):
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 将 error 交还调用方，作为 update_resource 的处理结果
        return error("invalid_request", 400)
    # 根据 hasattr(item, 'version') 选择对应业务分支。
    if hasattr(item, "version"):
        # 准备 item.version，作为当前流程的中间状态或输出数据。
        item.version += 1
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(item)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_update_conflict", 409)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=_public(item, resource))


# 业务意图：删除管理资源。
@router.delete("/{resource_name}/{resource_id}")
async def delete_resource(
    resource_name: str,
    resource_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """删除管理资源。

    业务用途：有 deleted_at 则逻辑删除，否则物理删除。

    权限要求：admin 或 enterprise_owner。
    """

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _resource 获取 resource，供后续业务分支继续处理。
        resource = _resource(resource_name)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except KeyError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_not_found", 404)
    # 根据 not resource.writable or not _allowed(resource, current_user) 选择对应业务分支。
    if not resource.writable or not _allowed(resource, current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_is_read_only", 403)
    # 删除商业配置也属于写操作；只读历史和已受理业务不在此入口拦截。
    if component := RESOURCE_LICENSE_COMPONENTS.get(resource_name):
        # 等待 require_components 完成 delete_resource 此阶段的边界操作
        await require_components(db, (component,))
    # 调用 scalar 获取 item，供后续业务分支继续处理。
    item = await db.scalar(
        _scope_statement(resource, current_user).where(resource.model.__table__.c.id == resource_id).with_for_update()
    )
    # 根据 item is None 选择对应业务分支。
    if item is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("resource_not_found", 404)
    # 根据 hasattr(item, 'deleted_at') 选择对应业务分支。
    if hasattr(item, "deleted_at"):
        # 调用 replace 获取 item.deleted_at，供后续业务分支继续处理。
        item.deleted_at = datetime.now(UTC).replace(tzinfo=None)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 delete 完成当前阶段的外部交互或状态处理。
        await db.delete(item)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data={"id": resource_id})
