"""配额来源、原生资源和供应管理 API。

供应管理主 API：配额源、供应商账户、账户池、用量 cap 策略与容量/护栏。

路由统一挂载在 /api/v1，依赖 _require_supply_access 做能力门禁；企业 scope
由 _enterprise_id / _scope_predicate 强制，管理员可跨企业操作。

API 分组索引：
1. 配额源（Quota Source）
   - GET  /provider-quota-source-presets
   - GET/POST /provider-quota-sources
   - PATCH/DELETE /provider-quota-sources/{source_id}
   - POST /provider-quota-sources/{source_id}/test
   - PUT  /provider-accounts/{account_id}/quota-source
   - POST /provider-accounts/{account_id}/quota/refresh
2. 供应商用量 Cap 策略
   - CRUD /provider-usage-cap-policies*
   - 投影/预留只读：/provider-usage-cap-projections|reservations
3. 供应商与账户
   - CRUD /providers、/provider-accounts
   - 账户池成员：/provider-accounts/{id}/pool-memberships
4. 账户池
   - CRUD /account-pools 与 memberships
   - GET  /account-pools/{pool_id}/availability-summary
5. 原生窗口与护栏
   - quota-windows（保留上游原始窗口，并展示周窗口可能赠送重置次数）
   - window-guardrail-policies（只使用最新窗口投影或原生余额）
"""

# 模块说明：实现 api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Decimal 依赖，使 api 使用标准接口完成其职责
from decimal import Decimal, InvalidOperation

# 装配 logging 依赖，使 api 使用标准接口完成其职责
import logging

# 数据库更新行数用于识别版本竞争，不能用读取后的 Python 比较代替原子条件。
from typing import cast

# 装配 urlsplit, urlunsplit 依赖，使 api 使用标准接口完成其职责
from urllib.parse import urlsplit, urlunsplit

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, delete, func, or_, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import CursorResult

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 条件更新已推进数据库版本，ORM 需要同步基线，避免 flush 再覆盖同一计数。
from sqlalchemy.orm.attributes import set_committed_value

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderAccountCostVersion

# 复用共享边界 app.domains.costing.schemas，避免在本模块复制其规则
from app.domains.costing.schemas import CostRateLineCreate, CostVersionCreate

# 复用共享边界 app.domains.costing.version_mutations，避免在本模块复制其规则
from app.domains.costing.version_mutations import (
    create_cost_rate_line,
    create_cost_version_draft,
    publish_cost_version_draft,
)

# 复用共享边界 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import ProviderApiKeyCredential

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 列表展示当前窗口的真实请求、Token 和原生金额，复用账务事实批量汇总。
from app.domains.supply.account_window_usage import account_usage_summary

# 复用共享边界 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import (
    SupplyApiError,
    _commit,
    _enterprise_id,
    _error,
    _is_admin,
    _is_configuration_manager,
    _positive,
    _public,
    _response,
    _scope_predicate,
    _text,
    db_datetime,
    utc_now,
)

# 复用共享边界 app.domains.supply.capacity_models，避免在本模块复制其规则
from app.domains.supply.cap_schedule import current_boundary, next_boundary

# Capacity settings and results share the existing account quota detail and permission boundary.
from app.domains.supply.capacity_estimation import CapacityEstimationUpdate, capacity_detail
from app.domains.supply.capacity_models import SubscriptionCapacityCycle

# 复用共享边界 app.domains.supply.default_pools，避免在本模块复制其规则
from app.domains.supply.default_pools import DEFAULT_ACCOUNT_POOL_CODE, ensure_default_pool

# 复用共享边界 app.domains.supply.membership，避免在本模块复制其规则
from app.domains.supply.membership import PoolMembershipError, add_account_to_pool

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountPool,
    AccountPoolMembership,
    AccountQuotaObservation,
    AccountQuotaPollState,
    AccountQuotaWindow,
    AccountWindowGuardrailPolicy,
    Provider,
    ProviderAccount,
    ProviderQuotaSource,
    ProviderUsageCapPolicy,
    ProviderUsageCapPolicyLine,
    ProviderUsageCapProjection,
    ProviderUsageCapReservation,
)

# 复用共享边界 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import (
    PolicyScope,
    PolicyStatus,
    ProviderCapError,
    ProviderCapLine,
    boundary_time,
    effective_window,
)

# 复用共享边界 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import (
    ProviderCapPolicy as CapPolicyContract,
)

# 复用共享边界 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import (
    publish_policy as publish_cap_policy,
)

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderModel

# 复用共享边界 app.domains.supply.provider_credentials，避免在本模块复制其规则
from app.domains.supply.provider_credentials import (
    api_key_credentials_by_id,
    create_api_key_credential,
    update_api_key_credential,
)

# 复用共享边界 app.domains.supply.provider_registry，避免在本模块复制其规则
from app.domains.supply.provider_registry import (
    BuiltinProviderDescriptor,
    ProviderCapability,
    builtin_provider,
    descriptor_for_provider,
    public_builtin_providers,
)

# 复用共享边界 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    QuotaAcquisitionMode,
    QuotaAuthScheme,
    QuotaObservationStatus,
    QuotaResourceMode,
)

# 复用共享边界 app.domains.supply.quota_runtime.http_transport，避免在本模块复制其规则
from app.domains.supply.quota_runtime.http_transport import (
    _lookup_host_ips,
    normalize_outbound_proxy_url,
)

# 复用共享边界 app.domains.supply.quota_runtime.mapping_preview，避免在本模块复制其规则
from app.domains.supply.quota_runtime.mapping_preview import preview_response_mapping

# 复用共享边界 app.domains.supply.quota_runtime.presets，避免在本模块复制其规则
from app.domains.supply.quota_runtime.presets import (
    public_quota_source_presets,
    quota_source_preset,
)

# 复用共享边界 app.domains.supply.quota_runtime.source，避免在本模块复制其规则
from app.domains.supply.quota_runtime.source import (
    ActiveHttpRequestDefinition,
    QuotaSourceConfigurationError,
    QuotaSourceDefinition,
    QuotaSourceValidator,
    SourcePollPolicy,
)

# 复用共享边界 app.domains.supply.quota_runtime.worker，避免在本模块复制其规则
from app.domains.supply.quota_runtime.worker import (
    AccountQuotaRuntimeError,
    fetch_account_quota,
    test_quota_source,
)

# 复用共享边界 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import (
    ProviderSubscriptionProduct,
    ProviderSubscriptionProductVersion,
)

# 复用共享边界 app.domains.supply.subscription_service，避免在本模块复制其规则
from app.domains.supply.subscription_service import (
    SubscriptionProductError,
    SubscriptionProductService,
)


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)


# 业务意图：校验当前用户是否具备供应管理能力。
async def _require_supply_access(request: Request, current_user: User = Depends(get_current_user)) -> None:
    """校验当前用户是否具备供应管理能力。

    允许 admin/enterprise_owner/finance_admin/operations_admin/department_admin。
    作为路由级 dependencies 注入，失败抛出 HTTP 403。
    """
    # 用 request.method、current_user.role 守住此处前置约束，不满足合法路径时立即拒绝继续
    if request.method not in {"GET", "HEAD", "OPTIONS"} and current_user.role == "admin":
        # 终止 _require_supply_access 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(status_code=403, detail="ENTERPRISE_BUSINESS_READ_ONLY")
    # 只有供应管理能力角色才允许进入该路由组，其他角色在依赖阶段直接以 403 结束。
    if current_user.role not in {
        "admin",
        "enterprise_owner",
        "finance_admin",
        "operations_admin",
        "department_admin",
    }:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise HTTPException(status_code=403, detail="SUPPLY_CAPABILITY_NOT_GRANTED")


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(
    prefix="/api/v1",
    tags=["Accounting Supply"],
    dependencies=[Depends(_require_supply_access)],
)


# 准备 _WINDOW_TYPES，作为当前流程的中间状态或输出数据。
_WINDOW_TYPES = {"five_hour", "weekly", "monthly", "balance"}
# 调用 frozenset 获取 _SAFE_REQUEST_PREVIEW_HEADERS，供后续业务分支继续处理。
_SAFE_REQUEST_PREVIEW_HEADERS = frozenset({"accept", "content-type"})
# 准备 _SAFE_REQUEST_PREVIEW_VALUES，作为当前流程的中间状态或输出数据。
_SAFE_REQUEST_PREVIEW_VALUES = {"application/json"}


# 业务意图：将配额源 host 解析为公网 IP，供 SSRF 校验使用。
class _PublicHostResolver:
    """将配额源 host 解析为公网 IP，供 SSRF 校验使用。"""

    # 业务意图：解析主机名并返回排序后的公网 IP 元组。
    async def resolve(self, hostname: str):
        """解析主机名并返回排序后的公网 IP 元组。"""
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # DNS 解析结果交给配额源校验器继续检查公网/白名单约束。
            return tuple(sorted(await _lookup_host_ips(hostname)))
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 任何解析异常都转成配置错误，结束当前来源校验而不暴露底层 DNS 细节。
            raise QuotaSourceConfigurationError("quota_source_dns_resolution_failed") from exc


# 业务意图：构造配额源校验器；配置出口代理时由代理承担公网地址固定。
def _quota_source_validator() -> QuotaSourceValidator:
    """构造配额源校验器；配置出口代理时由代理承担公网地址固定。"""
    # 构造校验器前先处理出口代理配置，失败时不返回半成品 validator。
    try:
        # 先规范化出口代理地址；非法配置不能继续构造来源校验器。
        proxy_url = normalize_outbound_proxy_url(settings.OUTBOUND_PROXY_URL)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 代理配置格式错误统一为配额源配置错误，调用方可安全展示稳定 code。
        raise QuotaSourceConfigurationError("quota_source_outbound_proxy_invalid") from exc
    # 有代理时不做本机公网 IP 固定校验；否则注入公网 DNS resolver 做地址校验。
    return QuotaSourceValidator(None if proxy_url else _PublicHostResolver())


# 业务意图：将配额源配置错误转换为 API 消息，并附带安全的解析详情。
def _quota_source_error_message(exc: QuotaSourceConfigurationError) -> str:
    """将配额源配置错误转换为 API 消息，并附带安全的解析详情。"""

    # 复用共享边界 app.core.response，避免在本模块复制其规则
    from app.core.response import _current_language

    # 复用共享边界 app.i18n，避免在本模块复制其规则
    from app.i18n import resolve_error_message

    # 调用 resolve_error_message 获取 message，供后续业务分支继续处理。
    message = resolve_error_message(
        exc.code,
        lang=_current_language.get(None),
        fallback=exc.code.replace("_", " "),
    )
    # 有附加 detail 时拼接到已本地化的主消息后，便于定位具体配置项。
    if exc.detail:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{message}: {exc.detail}"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return message


# 业务意图：按 ID 与企业 scope 加载供应商账户。
async def _account(db: AsyncSession, account_id: int, owner: int | None) -> ProviderAccount | None:
    """按 ID 与企业 scope 加载供应商账户。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        await db.execute(
            select(ProviderAccount).where(
                ProviderAccount.id == account_id,
                *_scope_predicate(ProviderAccount, owner),
            )
        )
    ).scalar_one_or_none()


# 业务意图：从请求体（可含 preset_code）构建 QuotaSourceDefinition。
def _source_definition(body: dict, provider_id: int, version: int) -> QuotaSourceDefinition:
    """从请求体（可含 preset_code）构建 QuotaSourceDefinition。

    合并预设与覆盖字段，校验 request/mapping/host_allowlist/poll_policy。

    Args:
        body: 请求字典。
        provider_id: 供应商 ID。
        version: 定义版本号。

    Returns:
        QuotaSourceDefinition。

    Raises:
        QuotaSourceConfigurationError: 字段非法。
    """
    # 调用 dict 获取 effective，供后续业务分支继续处理。
    if "parser_profile" in body:
        # 终止 _source_definition 此条失败路径，将异常交给调用方决定后续处理
        raise QuotaSourceConfigurationError("quota_source_definition_invalid")
    # 经 dict 取得 effective，供 _source_definition 后续步骤使用
    effective = dict(body)
    # 调用 get 获取 preset_code，供后续业务分支继续处理。
    preset_code = effective.get("preset_code")
    # 指定 preset 时先加载模板，再把请求中非 None 字段合并为本次定义。
    if preset_code:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # preset_code 必须登记在预设表中，未知值立即结束为配置错误。
            preset = quota_source_preset(str(preset_code))
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except KeyError as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_preset_invalid") from exc
        # 遍历请求覆盖项；None 表示沿用 preset 的原值。
        for key, value in effective.items():
            # None 表示“沿用 preset”，避免前端未传字段把预设覆盖成空
            if value is None:
                # 根据当前条件调整循环控制流。
                continue
            # request/poll_policy 是嵌套字典，采用浅层合并保留模板中未覆盖字段。
            if key in {"request", "poll_policy"} and isinstance(value, dict):
                # 调用 get 获取 base，供后续业务分支继续处理。
                base = preset.get(key)
                # 准备 preset[key]，作为当前流程的中间状态或输出数据。
                preset[key] = {**(base if isinstance(base, dict) else {}), **value}
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 准备 preset[key]，作为当前流程的中间状态或输出数据。
                preset[key] = value
        # 准备 effective，作为当前流程的中间状态或输出数据。
        effective = preset
    # 调用 get 获取 request_value，供后续业务分支继续处理。
    request_value = effective.get("request")
    # 准备 request，作为当前流程的中间状态或输出数据。
    request = None
    # 请求必须是对象并完成认证字段解析；缺失由公共定义校验拒绝。
    if request_value is not None:
        # 非字典无法读取 method/url/headers，立即结束为 request 配置错误。
        if not isinstance(request_value, dict):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_request_invalid")
        # 调用 get 获取 headers_value，供后续业务分支继续处理。
        headers_value = request_value.get("headers", {})
        # headers 缺省或显式 None 都按空字典处理。
        if headers_value is None:
            # 准备 headers，作为当前流程的中间状态或输出数据。
            headers = {}
        # 提供 headers 时必须保持对象形态，避免后续转发任意结构。
        elif not isinstance(headers_value, dict):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_header_invalid")
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 headers，作为当前流程的中间状态或输出数据。
            headers = headers_value
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 未提供认证方案默认 none；非法枚举值终止定义构造。
            auth_scheme = QuotaAuthScheme(str(request_value.get("auth_scheme") or "none"))
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_auth_scheme_invalid") from exc
        # 调用 ActiveHttpRequestDefinition 获取 request，供后续业务分支继续处理。
        request = ActiveHttpRequestDefinition(
            method=str(request_value.get("method", "GET")),
            url=str(request_value.get("url", "")),
            auth_scheme=auth_scheme,
            headers=headers,
        )
    # 调用 get 获取 mapping_value，供后续业务分支继续处理。
    mapping_value = effective.get("mapping", {})
    # mapping 缺省/None 表示无映射；其他非字典值不能建立字段映射。
    if mapping_value is None:
        # 准备 mapping，作为当前流程的中间状态或输出数据。
        mapping = {}
    # 根据 not isinstance(mapping_value, dict) 选择对应业务分支。
    elif not isinstance(mapping_value, dict):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise QuotaSourceConfigurationError("quota_source_mapping_invalid")
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 mapping，作为当前流程的中间状态或输出数据。
        mapping = mapping_value
    # 调用 get 获取 allowlist，供后续业务分支继续处理。
    allowlist = effective.get("host_allowlist")
    # 未显式配置 host allowlist 时，从 request URL 推导单一 host，避免空白放行。
    if allowlist is None and request is not None:
        # 准备 hostname，作为当前流程的中间状态或输出数据。
        hostname = urlsplit(request.url).hostname
        # 准备 allowlist，作为当前流程的中间状态或输出数据。
        allowlist = [hostname] if hostname else []
    # 仍无 allowlist 时按空列表处理，随后由校验器决定是否允许该来源。
    if allowlist is None:
        # 准备 allowlist，作为当前流程的中间状态或输出数据。
        allowlist = []
    # allowlist 必须为列表，保证来源集合可预测。
    if not isinstance(allowlist, list):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise QuotaSourceConfigurationError("quota_source_host_allowlist_invalid")
    # 调用 get 获取 policy_value，供后续业务分支继续处理。
    policy_value = effective.get("poll_policy", {})
    # poll_policy 缺省/None 使用默认轮询参数，其他类型直接拒绝。
    if policy_value is None:
        # 准备 policy，作为当前流程的中间状态或输出数据。
        policy = {}
    # 显式 poll_policy 只能是字典，不能把字符串等值隐式转换。
    elif not isinstance(policy_value, dict):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise QuotaSourceConfigurationError("quota_source_poll_policy_invalid")
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 policy，作为当前流程的中间状态或输出数据。
        policy = policy_value
    # 调用 get 获取 poll_enabled，供后续业务分支继续处理。
    poll_enabled = policy.get("poll_enabled", True)
    # 轮询开关必须是 bool，避免 truthy 字符串改变调度语义。
    if not isinstance(poll_enabled, bool):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise QuotaSourceConfigurationError("quota_source_poll_policy_invalid")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 枚举、数值和轮询策略在同一转换块内校验，任一类型/范围错误都会结束定义构造。
        resource_mode = QuotaResourceMode(str(effective.get("resource_mode") or "prepaid_balance"))
        # 调用 QuotaAcquisitionMode 获取 acquisition_mode，供后续业务分支继续处理。
        acquisition_mode = QuotaAcquisitionMode(str(effective.get("acquisition_mode") or "active_http"))
        # 调用 int 获取 timeout_ms，供后续业务分支继续处理。
        timeout_ms = int(effective.get("timeout_ms", 5000))
        # 调用 int 获取 max_response_bytes，供后续业务分支继续处理。
        max_response_bytes = int(effective.get("max_response_bytes", 262144))
        # 调用 SourcePollPolicy 获取 poll_policy，供后续业务分支继续处理。
        poll_policy = SourcePollPolicy(
            poll_enabled=poll_enabled,
            interval_seconds=int(policy.get("interval_seconds", 21600)),
            freshness_grace_seconds=int(policy.get("freshness_grace_seconds", 900)),
            failure_retry_min_seconds=int(policy.get("failure_retry_min_seconds", 60)),
            failure_retry_max_seconds=int(policy.get("failure_retry_max_seconds", 3600)),
            jitter_ratio=Decimal(str(policy.get("jitter_ratio", "0.1"))),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ArithmeticError, TypeError, ValueError) as exc:
        # 数值转换或 Decimal 运算失败时统一映射为定义非法。
        raise QuotaSourceConfigurationError("quota_source_definition_invalid") from exc
    # 调用 _text 获取 name，供后续业务分支继续处理。
    name = _text(effective.get("name"), "name", maximum=64)
    # 来源名称是必填可展示字段，缺失/非法时不返回部分定义。
    if name is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise QuotaSourceConfigurationError("quota_source_definition_invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaSourceDefinition(
        provider_id=provider_id,
        name=name,
        version=version,
        resource_mode=resource_mode,
        acquisition_mode=acquisition_mode,
        request=request,
        response_mapping=dict(mapping),
        host_allowlist=frozenset(str(value) for value in allowlist if value),
        timeout_ms=timeout_ms,
        max_response_bytes=max_response_bytes,
        poll_policy=poll_policy,
    )


# 业务意图：列出公开的配额源预设模板。
@router.get("/provider-quota-source-presets")
async def list_quota_source_presets(request: Request) -> JSONResponse:
    """列出公开的配额源预设模板。

    业务用途：创建配额源时选择公共 HTTP 查询预设（URL/字段映射等）。

    权限要求：供应访问角色（路由级）。

    Returns:
        {items: 预设列表}。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, {"items": public_quota_source_presets()})


# 业务意图：在调用方事务内应用账户与配额源的绑定关系。
async def _set_account_quota_source(
    db: AsyncSession,
    *,
    account: ProviderAccount,
    source_id: int | None,
) -> None:
    """在调用方事务内应用账户与配额源的绑定关系。"""
    # source_id 为空表示解除绑定，同时删除账户对应轮询状态。
    if source_id is None:
        # 准备 account.quota_source_id，作为当前流程的中间状态或输出数据。
        account.quota_source_id = None
        # 准备 account.quota_source_scope_key，作为当前流程的中间状态或输出数据。
        account.quota_source_scope_key = None
        # 调用 scalar 获取 poll_state，供后续业务分支继续处理。
        poll_state = await db.scalar(
            select(AccountQuotaPollState).where(
                AccountQuotaPollState.account_id == account.id,
                AccountQuotaPollState.scope_key == account.scope_key,
            )
        )
        # 只有存在状态行时才删除，避免对空状态执行无意义写操作。
        if poll_state is not None:
            # 调用 delete 完成当前阶段的外部交互或状态处理。
            await db.delete(poll_state)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 有 source_id 时要求来源与账户 scope 可见，并允许企业账户引用系统来源。
        source = await db.scalar(
            select(ProviderQuotaSource).where(
                ProviderQuotaSource.id == _positive(source_id, "quota_source_id"),
                ProviderQuotaSource.scope == "enterprise",
                ProviderQuotaSource.scope_key == account.scope_key,
                ProviderQuotaSource.enterprise_id == account.enterprise_id,
            )
        )
        # 来源不存在或不满足 scope 条件时结束为稳定 not_found。
        if source is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SupplyApiError(
                "quota_source_not_found",
                "quota source was not found",
                status_code=404,
            )
        # provider 与 resource_mode 必须同时匹配，否则来源不能解释该账户的配额。
        if source.provider_id != account.provider_id or source.resource_mode != account.availability_mode:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SupplyApiError(
                "quota_source_account_mode_mismatch",
                "quota source provider and resource mode must match the account",
            )
        # 准备 account.quota_source_id，作为当前流程的中间状态或输出数据。
        account.quota_source_id = source.id
        # 准备 account.quota_source_scope_key，作为当前流程的中间状态或输出数据。
        account.quota_source_scope_key = source.scope_key
        # 调用 scalar 获取 poll_state，供后续业务分支继续处理。
        poll_state = await db.scalar(
            select(AccountQuotaPollState).where(
                AccountQuotaPollState.account_id == account.id,
                AccountQuotaPollState.scope_key == account.scope_key,
            )
        )
        # 公共 HTTP 来源启用后才需要轮询；首次绑定创建状态行，重复绑定则重置为立即到期。
        if source.poll_enabled and source.acquisition_mode == "active_http":
            # 没有状态行时创建初始 next_poll_at。
            if poll_state is None:
                # 调用 add 完成当前阶段的外部交互或状态处理。
                db.add(
                    AccountQuotaPollState(
                        enterprise_id=account.enterprise_id,
                        scope=account.scope,
                        scope_key=account.scope_key,
                        account_id=account.id,
                        next_poll_at=db_datetime(utc_now()),
                        consecutive_failures=0,
                    )
                )
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 已有状态行重新安排立即轮询并清理失败/租约信息。
                poll_state.next_poll_at = db_datetime(utc_now())
                # 准备 poll_state.consecutive_failures，作为当前流程的中间状态或输出数据。
                poll_state.consecutive_failures = 0
                # 准备 poll_state.last_error_code，作为当前流程的中间状态或输出数据。
                poll_state.last_error_code = None
                # 准备 poll_state.version，作为当前流程的中间状态或输出数据。
                poll_state.version += 1
        # 根据 poll_state is not None 选择对应业务分支。
        elif poll_state is not None:
            # 来源不轮询时删除遗留状态，防止后台继续领取。
            await db.delete(poll_state)


# 业务意图：将配额源绑定到供应商账户。
@router.put("/provider-accounts/{account_id}/quota-source")
async def bind_quota_source(
    account_id: int,
    request: Request,
    body: dict = Body(...),
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """将配额源绑定到供应商账户。

    业务用途：指定账户从哪个 ProviderQuotaSource 拉取原生配额。

    权限要求：配置管理角色。

    Args:
        account_id: 账户 ID。
        body: 含 source_id 等绑定字段。
        enterprise_id: 管理员可选企业。

    Returns:
        更新后的账户公开信息。
    """
    # 绑定会修改账户和轮询状态，只有配置管理角色能执行。
    if not _is_configuration_manager(current_user):
        # 非配置管理角色在加载账户前结束为权限错误。
        return _error(request, "permission_denied", "management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id)
    # 调用 _account 获取 account，供后续业务分支继续处理。
    account = await _account(db, _positive(account_id, "account_id"), owner)
    # 账户不存在或不在当前企业 scope 时不进入绑定事务。
    if account is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_account_not_found", "provider account was not found", 404)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 绑定/解除绑定由共用函数处理，异常会在此处回滚当前请求事务。
        await _set_account_quota_source(
            db,
            account=account,
            source_id=body.get("quota_source_id"),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except SupplyApiError as exc:
        # 领域绑定错误按稳定 code/status 返回，不继续递增版本或提交。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc.code, str(exc), exc.status_code)
    # 准备 account.version，作为当前流程的中间状态或输出数据。
    account.version += 1
    # 调用 _commit 完成当前阶段的外部交互或状态处理。
    await _commit(db, account)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, _public(account))


# 业务意图：分页/过滤列出配额源定义。
@router.get("/provider-quota-sources")
async def list_quota_sources(
    request: Request,
    provider_id: int | None = Query(None, gt=0),
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """分页/过滤列出配额源定义。

    权限要求：供应读；非管理员限本企业。

    Args:
        provider_id: 可选按供应商过滤。
        enterprise_id: 管理员可选企业。
    """
    # 列表查询依赖 _enterprise_id 的 scope 过滤；非管理员不能指定其他企业。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    # 系统模板由独立的只读接口提供，配置列表只列出企业副本。
    conditions = [ProviderQuotaSource.scope == "enterprise"]
    # 依据 owner 区分处理路径，保证 list_quota_sources 只执行适用分支
    if owner is not None:
        # 通过 conditions.extend 维护 list_quota_sources 的阶段集合，使后续成员处理基于最新状态
        conditions.extend(_scope_predicate(ProviderQuotaSource, owner))
    # 指定 provider_id 时追加供应商过滤；缺省则列出当前可见 scope 的全部来源。
    if provider_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderQuotaSource.provider_id == provider_id)
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        await db.execute(
            select(ProviderQuotaSource, Provider.name)
            .outerjoin(
                Provider,
                and_(
                    Provider.id == ProviderQuotaSource.provider_id,
                    Provider.scope_key == ProviderQuotaSource.provider_scope_key,
                ),
            )
            .where(*conditions)
            .order_by(ProviderQuotaSource.id)
        )
    ).all()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(
        request,
        {"items": [{**_quota_source_public(row), "provider_name": provider_name} for row, provider_name in rows]},
    )


# 业务意图：创建配额源定义。
@router.post("/provider-quota-sources")
async def create_quota_source(
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建配额源定义。

    业务用途：配置主动 HTTP 拉配额的请求、映射与轮询策略。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 创建来源需要配置管理权限，普通读角色在事务开始前被拒绝。
        return _error(request, "permission_denied", "management permission is required", 403)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 内置模板不可修改或直接执行；所有新配置必须明确绑定企业。
        if body.get("scope") == "system":
            # 将 _error、request 交还调用方，作为 create_quota_source 的处理结果
            return _error(request, "quota_source_enterprise_required", "enterprise configuration is required", 400)
        # 经 body.get 取得 requested，供 create_quota_source 后续步骤使用
        requested = body.get("enterprise_id")
        # 经 _enterprise_id 取得 owner，供 create_quota_source 后续步骤使用
        owner = _enterprise_id(current_user, _positive(requested, "enterprise_id") if requested is not None else None)
        # 调用 _positive 获取 provider_id，供后续业务分支继续处理。
        provider_id = _positive(body.get("provider_id"), "provider_id")
        # 准备 provider_scope，作为当前流程的中间状态或输出数据。
        provider_scope = _scope_predicate(Provider, None) if owner is None else _catalog_scope(Provider, owner)
        # 调用 scalar_one_or_none 获取 provider，供后续业务分支继续处理。
        provider = (
            await db.execute(select(Provider).where(Provider.id == provider_id, *provider_scope))
        ).scalar_one_or_none()
        # provider 不存在或不属于目标 scope 时不创建来源。
        if provider is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "provider_not_found", "provider was not found", 404)
        # 调用 _source_definition 获取 definition，供后续业务分支继续处理。
        definition = _source_definition(body, provider.id, 1)
        # 调用 validate 获取 validated，供后续业务分支继续处理。
        validated = await _quota_source_validator().validate(definition)
        # 调用 ProviderQuotaSource 获取 source，供后续业务分支继续处理。
        source = ProviderQuotaSource(
            enterprise_id=owner,
            scope="system" if owner is None else "enterprise",
            scope_key="system" if owner is None else f"enterprise:{owner}",
            provider_id=provider.id,
            provider_scope_key=provider.scope_key,
            name=definition.name,
            preset_code=body.get("preset_code"),
            resource_mode=definition.resource_mode.value,
            acquisition_mode=definition.acquisition_mode.value,
            auth_scheme=(
                definition.request.auth_scheme.value if definition.request is not None else QuotaAuthScheme.NONE.value
            ),
            request_config=(
                {
                    "method": definition.request.method,
                    "url": definition.request.url,
                    "headers": dict(definition.request.headers),
                    "approved_ips": list(validated.approved_ips),
                }
                if definition.request is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else {}
            ),
            response_mapping=dict(definition.response_mapping),
            host_allowlist={"hosts": sorted(definition.host_allowlist)},
            timeout_ms=definition.timeout_ms,
            max_response_bytes=definition.max_response_bytes,
            poll_enabled=definition.poll_policy.poll_enabled,
            poll_interval_seconds=definition.poll_policy.interval_seconds,
            freshness_grace_seconds=definition.poll_policy.freshness_grace_seconds,
            failure_retry_min_seconds=definition.poll_policy.failure_retry_min_seconds,
            failure_retry_max_seconds=definition.poll_policy.failure_retry_max_seconds,
            jitter_ratio=definition.poll_policy.jitter_ratio,
            verification_status="untested",
            enabled=False,
            version=1,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        await _set_default_quota_source(db, source, bool(body.get("is_default", False)))
        # 通过 db.add 维护 create_quota_source 的阶段集合，使后续成员处理基于最新状态
        db.add(source)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, source)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _quota_source_public(source), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except QuotaSourceConfigurationError as exc:
        # 定义/SSRF 校验错误回滚事务并返回可展示的本地化信息。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc.code, _quota_source_error_message(exc), 400)


# 企业默认项仅影响今后新建账号，现有账号的显式绑定不被批量覆盖。
async def _set_default_quota_source(db: AsyncSession, source: ProviderQuotaSource, enabled: bool) -> None:
    """Serialize default selection per provider, then clear sibling defaults."""
    # 依据 enabled 区分处理路径，保证 _set_default_quota_source 只执行适用分支
    if enabled:
        # 先取得供应商锁再刷新配置行，避免两个默认项切换以相反顺序锁住彼此。
        with db.no_autoflush:
            # 等待 db.scalar 完成 _set_default_quota_source 此阶段的边界操作
            await db.scalar(select(Provider.id).where(Provider.id == source.provider_id).with_for_update())
        # 等锁期间另一个配置可能已切换默认项，刷新此字段后再赋值，避免 ORM 将本次写入当成无变化。
        if source.id is not None:
            # 从数据库重新读取实体状态
            await db.refresh(source, attribute_names=["is_default"])
        # 按查询约定提取 siblings，让后续逻辑区分空结果和实际记录
        siblings = (
            await db.scalars(
                select(ProviderQuotaSource).where(
                    ProviderQuotaSource.provider_id == source.provider_id,
                    ProviderQuotaSource.scope_key == source.scope_key,
                    ProviderQuotaSource.is_default.is_(True),
                )
            )
        ).all()
        # 逐轮处理 siblings，使 _set_default_quota_source 按声明的范围推进
        for sibling in siblings:
            # 依据 sibling.id、source.id 区分处理路径，保证 _set_default_quota_source 只执行适用分支
            if sibling.id != source.id:
                # 保存 sibling.is_default 的阶段状态，供 _set_default_quota_source 后续判断与输出复用
                sibling.is_default = False
    # 保存 source.is_default 的阶段状态，供 _set_default_quota_source 后续判断与输出复用
    source.is_default = enabled


# 业务意图：按 ID 与 scope 加载配额源。
async def _quota_source(db: AsyncSession, source_id: int, owner: int | None) -> ProviderQuotaSource | None:
    """按 ID 与 scope 加载配额源。"""
    # 调用 scalar 获取 row，供后续业务分支继续处理。
    row = await db.scalar(
        select(ProviderQuotaSource).where(
            ProviderQuotaSource.id == source_id,
            ProviderQuotaSource.scope == "enterprise",
            *_scope_predicate(ProviderQuotaSource, owner),
        )
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return row if isinstance(row, ProviderQuotaSource) else None


async def _advance_quota_source_version(db: AsyncSession, source: ProviderQuotaSource, expected_version: int) -> None:
    """Atomically reserve the next source version until the caller commits or rolls back."""
    # 固定租户身份；失败回滚会 expire ORM 对象，后续错误分类不能再懒加载它。
    identity = (
        ProviderQuotaSource.id == source.id,
        ProviderQuotaSource.scope == "enterprise",
        *_scope_predicate(ProviderQuotaSource, source.enterprise_id),
    )
    # 待保存字段不能提前 autoflush；这条条件 UPDATE 取得行锁后才允许提交同一事务的变更。
    result = await db.execute(
        update(ProviderQuotaSource)
        .where(*identity, ProviderQuotaSource.version == expected_version)
        .values(version=expected_version + 1)
        .execution_options(autoflush=False, synchronize_session=False)
    )
    # 依据 cast(…).rowcount、cast、CursorResult、result 区分处理路径，保证 _advance_quota_source_version 只执行适用分支
    if cast(CursorResult, result).rowcount != 1:
        # 丢弃旧快照的全部修改，并在新事务中区分已删除和版本冲突；复查不产生任何写回。
        await db.rollback()
        # 异步调用完成后保留 exists，供 _advance_quota_source_version 后续步骤使用
        exists = await db.scalar(select(ProviderQuotaSource.id).where(*identity))
        # 用 exists 守住此处前置约束，不满足合法路径时立即拒绝继续
        if exists is None:
            # 终止 _advance_quota_source_version 此条失败路径，将异常交给调用方决定后续处理
            raise AccountQuotaRuntimeError("quota_source_not_found", status_code=404)
        # 终止 _advance_quota_source_version 此条失败路径，将异常交给调用方决定后续处理
        raise AccountQuotaRuntimeError("quota_source_version_conflict", status_code=409)
    # 版本推进与随后 ORM 字段写入属于同一事务，失败时一起回滚。
    set_committed_value(source, "version", expected_version + 1)


# 业务意图：从 ORM 配额源组装可编辑/可测试的 body 字典。
def _source_body(row: ProviderQuotaSource) -> dict:
    """从 ORM 配额源组装可编辑/可测试的 body 字典。"""
    # 调用 dict 获取 request，供后续业务分支继续处理。
    request = dict(row.request_config or {})
    # 对外编辑对象保留认证方案但移除已批准 IP，避免把内部解析结果当作用户配置回显。
    if request:
        # 准备 request['auth_scheme']，作为当前流程的中间状态或输出数据。
        request["auth_scheme"] = row.auth_scheme
        # 调用 pop 完成当前阶段的外部交互或状态处理。
        request.pop("approved_ips", None)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "name": row.name,
        "resource_mode": row.resource_mode,
        "acquisition_mode": row.acquisition_mode,
        "request": request or None,
        "mapping": row.response_mapping or {},
        "host_allowlist": (row.host_allowlist or {}).get("hosts", []),
        "timeout_ms": row.timeout_ms,
        "max_response_bytes": row.max_response_bytes,
        "poll_policy": {
            "poll_enabled": row.poll_enabled,
            "interval_seconds": row.poll_interval_seconds,
            "freshness_grace_seconds": row.freshness_grace_seconds,
            "failure_retry_min_seconds": row.failure_retry_min_seconds,
            "failure_retry_max_seconds": row.failure_retry_max_seconds,
            "jitter_ratio": str(row.jitter_ratio),
        },
    }


# 业务意图：移除请求 URL 中的凭据、查询参数和片段后返回展示值。
def _safe_request_url(value: object) -> str:
    """移除请求 URL 中的凭据、查询参数和片段后返回展示值。"""
    # 调用 str 获取 text，供后续业务分支继续处理。
    text = str(value or "")
    # 空 URL 没有可展示内容，直接返回空字符串。
    if not text:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 urlsplit 获取 parsed，供后续业务分支继续处理。
        parsed = urlsplit(text)
        # 缺少主机时不返回路径/协议等可能误导前端的残片。
        if not parsed.hostname:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return ""
        # 准备 host，作为当前流程的中间状态或输出数据。
        host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
        # 准备 port，作为当前流程的中间状态或输出数据。
        port = parsed.port
        # 准备 netloc，作为当前流程的中间状态或输出数据。
        netloc = host if port in {None, 443} else f"{host}:{port}"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return urlunsplit((parsed.scheme, netloc, parsed.path, "", ""))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # URL 端口等字段解析失败时返回空展示值，不把异常传播到 DTO 序列化。
        return ""


# 业务意图：构造不含凭据的请求配置展示 DTO。
def _public_request_config(value: object) -> dict[str, object]:
    """构造不含凭据的请求配置展示 DTO。"""
    # 非字典或空配置没有可公开字段，直接返回空对象。
    if not isinstance(value, dict) or not value:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {}
    # 调用 get 获取 configured_headers，供后续业务分支继续处理。
    configured_headers = value.get("headers")
    # headers 不是对象时按空集合处理，避免遍历任意结构。
    if not isinstance(configured_headers, dict):
        # 准备 configured_headers，作为当前流程的中间状态或输出数据。
        configured_headers = {}
    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers = {}
    # 逐个 header 只放行安全名称和值，其余统一掩码。
    for name, header_value in configured_headers.items():
        # 调用 lower 获取 normalized_name，供后续业务分支继续处理。
        normalized_name = str(name).lower()
        # 调用 lower 获取 normalized_value，供后续业务分支继续处理。
        normalized_value = str(header_value).strip().lower()
        # 调用 get 获取 display_name，供后续业务分支继续处理。
        display_name = {
            "accept": "Accept",
            "content-type": "Content-Type",
        }.get(normalized_name, str(name))
        # 准备 headers[display_name]，作为当前流程的中间状态或输出数据。
        headers[display_name] = (
            # 只有白名单名称且值为 application/json 才原样展示。
            normalized_value
            if normalized_name in _SAFE_REQUEST_PREVIEW_HEADERS and normalized_value in _SAFE_REQUEST_PREVIEW_VALUES
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "********"
        )
    # 调用 setdefault 完成当前阶段的外部交互或状态处理。
    headers.setdefault("Accept", "application/json")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "method": str(value.get("method") or "GET").upper(),
        "url": _safe_request_url(value.get("url")),
        "headers": headers,
    }


# 业务意图：将额度来源序列化为不暴露请求凭据的公开 DTO。
def _quota_source_public(row: ProviderQuotaSource) -> dict[str, object]:
    """将额度来源序列化为不暴露请求凭据的公开 DTO。"""
    # 调用 _public 获取 payload，供后续业务分支继续处理。
    payload = _public(row)
    # 调用 _public_request_config 获取 payload['request_config']，供后续业务分支继续处理。
    payload["request_config"] = _public_request_config(row.request_config)
    # 企业副本公开可编辑定义；认证值仍由账户凭据受控注入。
    payload["definition"] = _source_body(row)
    # 为 _quota_source_public 固定 payload['definition']['request'] 的成员与顺序，后续处理以此集合为边界
    payload["definition"]["request"] = {**payload["request_config"], "auth_scheme": row.auth_scheme}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return payload


# 业务意图：构造试连用的脱敏请求摘要，不暴露任何凭据明文。
def _request_summary(
    source: ProviderQuotaSource,
    account: ProviderAccount | None,
) -> dict[str, object] | None:
    """构造试连用的脱敏请求摘要，不暴露任何凭据明文。"""
    # 调用 _public_request_config 获取 request_config，供后续业务分支继续处理。
    request_config = _public_request_config(source.request_config)
    # 来源没有可公开的请求配置时，试连摘要为空并提前结束。
    if not request_config:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 准备 headers_value，作为当前流程的中间状态或输出数据。
    headers_value = request_config["headers"]
    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers = dict(headers_value) if isinstance(headers_value, dict) else {}
    # 调用 str 获取 auth_scheme，供后续业务分支继续处理。
    auth_scheme = str(source.auth_scheme or "none")
    # 调用 get 获取 auth_header，供后续业务分支继续处理。
    auth_header = {
        "bearer_api_key": ("Authorization", "Bearer ********"),
        "x_api_key": ("X-Api-Key", "********"),
    }.get(auth_scheme)
    # 只有已知的 bearer/x-api-key 方案需要补写掩码认证头。
    if auth_header is not None:
        # 准备 headers[auth_header[0]]，作为当前流程的中间状态或输出数据。
        headers[auth_header[0]] = auth_header[1]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "method": request_config["method"],
        "url": request_config["url"],
        "headers": headers,
        "body": None,
        "auth_scheme": auth_scheme,
        "credential_source": {
            "account_id": account.id if account is not None else None,
            "account_label": account.account_label if account is not None else None,
            "account_auth_scheme": account.auth_scheme if account is not None else None,
        },
    }


# 业务意图：配额源变更后同步关联账户的轮询状态行。
async def _sync_source_poll_states(
    db: AsyncSession,
    source: ProviderQuotaSource,
    *,
    force_due: bool = False,
) -> None:
    """配额源变更后同步关联账户的轮询状态行。"""
    # 调用 all 获取 accounts，供后续业务分支继续处理。
    accounts = (
        (
            await db.execute(
                select(ProviderAccount).where(
                    ProviderAccount.quota_source_id == source.id,
                    ProviderAccount.quota_source_scope_key == source.scope_key,
                )
            )
        )
        .scalars()
        .all()
    )
    # 准备 states，作为当前流程的中间状态或输出数据。
    states = (
        {
            row.account_id: row
            for row in (
                await db.execute(
                    select(AccountQuotaPollState).where(
                        AccountQuotaPollState.scope_key == source.scope_key,
                        AccountQuotaPollState.account_id.in_([account.id for account in accounts]),
                    )
                )
            )
            .scalars()
            .all()
        }
        # 没有关联账户时跳过状态查询，避免生成空 IN 条件。
        if accounts
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {}
    )
    # 准备 should_poll，作为当前流程的中间状态或输出数据。
    should_poll = source.poll_enabled and source.acquisition_mode == "active_http"
    # 调用 db_datetime 获取 now，供后续业务分支继续处理。
    now = db_datetime(utc_now())
    # 对每个已绑定账户按来源当前轮询能力同步状态行。
    for account in accounts:
        # 调用 get 获取 state，供后续业务分支继续处理。
        state = states.get(account.id)
        # 关闭轮询时删除遗留状态，并结束当前账户分支。
        if not should_poll:
            # 只有已有状态时才执行删除。
            if state is not None:
                # 调用 delete 完成当前阶段的外部交互或状态处理。
                await db.delete(state)
            # 根据当前条件调整循环控制流。
            continue
        # 需要轮询但尚无状态时创建立即可领取的状态行。
        if state is None:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(
                AccountQuotaPollState(
                    enterprise_id=account.enterprise_id,
                    scope=account.scope,
                    scope_key=account.scope_key,
                    account_id=account.id,
                    next_poll_at=now,
                    consecutive_failures=0,
                )
            )
        # 根据 force_due 选择对应业务分支。
        elif force_due:
            # 来源定义发生变更且要求 force_due 时，清空失败/租约并立即重试。
            state.next_poll_at = now
            # 准备 state.consecutive_failures，作为当前流程的中间状态或输出数据。
            state.consecutive_failures = 0
            # 准备 state.last_error_code，作为当前流程的中间状态或输出数据。
            state.last_error_code = None
            # 准备 state.lease_owner，作为当前流程的中间状态或输出数据。
            state.lease_owner = None
            # 准备 state.lease_expires_at，作为当前流程的中间状态或输出数据。
            state.lease_expires_at = None
            # 准备 state.version，作为当前流程的中间状态或输出数据。
            state.version += 1


# 业务意图：更新配额源定义并同步轮询状态。
@router.patch("/provider-quota-sources/{source_id}")
async def update_quota_source(
    source_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """更新配额源定义并同步轮询状态。

    权限要求：配置管理角色。

    Args:
        source_id: 配额源 ID。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 更新来源属于写操作，权限不足时不加载来源。
        return _error(request, "permission_denied", "management permission is required", 403)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.get("enterprise_id"), required=False)
        # 调用 _quota_source 获取 source，供后续业务分支继续处理。
        source = await _quota_source(db, _positive(source_id, "source_id"), owner)
        # 不存在或系统来源由非 admin 请求时统一返回 not_found。
        if source is None or (source.scope == "system" and not _is_admin(current_user)):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "quota_source_not_found", "quota source was not found", 404)
        # 保存本次编辑读取的版本；验证完成前不修改 enabled，避免后续查询提前 flush。
        expected_version = source.version
        # 保存 enabled 的阶段状态，供 update_quota_source 后续判断与输出复用
        enabled = source.enabled
        # 根据 'enabled' in body 选择对应业务分支。
        if "enabled" in body:
            # 调用 bool 获取 enabled，供后续业务分支继续处理。
            enabled = bool(body["enabled"])
            # 额度来源必须先通过试拉验证，才能从 disabled 转为 enabled。
            if enabled and source.verified_at is None:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return _error(
                    request,
                    "quota_source_verification_required",
                    "active quota source must pass a connection test before it can be enabled",
                    409,
                )
        # 准备 definition_fields，作为当前流程的中间状态或输出数据。
        if "parser_profile" in body:
            # 终止 update_quota_source 此条失败路径，将异常交给调用方决定后续处理
            raise QuotaSourceConfigurationError("quota_source_definition_invalid")
        # 为 update_quota_source 固定 definition_fields 的成员与顺序，后续处理以此集合为边界
        definition_fields = {
            "name",
            "resource_mode",
            "acquisition_mode",
            "request",
            "mapping",
            "host_allowlist",
            "timeout_ms",
            "max_response_bytes",
            "poll_policy",
        }
        # 只有提交定义字段时才重建/校验配额源定义；只改 enabled 可复用原定义。
        if definition_fields.intersection(body):
            # 调用 _source_body 获取 definition_body，供后续业务分支继续处理。
            definition_body = _source_body(source)
            # 调用 _source_definition 获取 previous_definition，供后续业务分支继续处理。
            previous_definition = _source_definition(definition_body, source.provider_id, source.version)
            # 未出现在 patch 中的字段沿用数据库值，嵌套 request/poll_policy 再按对象合并。
            for key in definition_fields:
                # 仅处理请求实际提供的字段，避免把缺省值写回。
                if key not in body:
                    # 根据当前条件调整循环控制流。
                    continue
                # poll_policy 对象与已有轮询配置合并，未提交的子字段继续沿用旧值。
                if key == "poll_policy" and isinstance(body[key], dict):
                    # 准备 definition_body[key]，作为当前流程的中间状态或输出数据。
                    definition_body[key] = {
                        **definition_body["poll_policy"],
                        **body[key],
                    }
                # request 对象与已有请求配置合并，保留认证等未修改字段。
                elif key == "request" and isinstance(body[key], dict):
                    # 准备 definition_body[key]，作为当前流程的中间状态或输出数据。
                    # 读取接口中的脱敏占位符表示保留，不得把掩码保存成真实请求参数。
                    existing_request = definition_body.get("request") or {}
                    # 经 dict 取得 incoming_request，供 update_quota_source 后续步骤使用
                    incoming_request = dict(body[key])
                    # 保存 existing_headers 的阶段状态，供 update_quota_source 后续判断与输出复用
                    existing_headers = existing_request.get("headers") or {}
                    # 依据 isinstance、dict、incoming_request.get 区分处理路径，保证 update_quota_source 只执行适用分支
                    if isinstance(incoming_request.get("headers"), dict):
                        # 按此处筛选与映射规则准备 incoming_request['headers']，限定后续处理的数据范围
                        incoming_request["headers"] = {
                            name: existing_headers.get(name, value) if value == "********" else value
                            for name, value in incoming_request["headers"].items()
                        }
                    # 依据 incoming_request.get、_safe_request_url、existing_request.get 区分处理路径，保证 update_quota_source 只执行适…
                    if incoming_request.get("url") == _safe_request_url(existing_request.get("url")):
                        # 经 existing_request.get 取得 incoming_request['url']，供 update_quota_source 后续步骤使用
                        incoming_request["url"] = existing_request.get("url")
                    # 为 update_quota_source 固定 definition_body[key] 的成员与顺序，后续处理以此集合为边界
                    definition_body[key] = {**existing_request, **incoming_request}
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:
                    # 非嵌套字段直接覆盖原定义。
                    definition_body[key] = body[key]
            # 调用 _source_definition 获取 definition，供后续业务分支继续处理。
            definition = _source_definition(definition_body, source.provider_id, source.version + 1)
            # 调用 validate 获取 validated，供后续业务分支继续处理。
            validated = await _quota_source_validator().validate(definition)
            # 调用 any 获取 requires_verification，供后续业务分支继续处理。
            requires_verification = any(
                getattr(previous_definition, field) != getattr(definition, field)
                for field in (
                    "resource_mode",
                    "acquisition_mode",
                    "request",
                    "response_mapping",
                    "host_allowlist",
                )
            )
            # 已绑定账户时禁止改变 resource_mode，避免账户与来源的资源语义失配。
            if definition.resource_mode.value != source.resource_mode and int(
                await db.scalar(
                    select(func.count())
                    .select_from(ProviderAccount)
                    .where(
                        ProviderAccount.quota_source_id == source.id,
                        ProviderAccount.quota_source_scope_key == source.scope_key,
                    )
                )
                or 0
            ):
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return _error(
                    request,
                    "quota_source_in_use",
                    "unbind accounts before changing the resource mode",
                    409,
                )
            # 准备 source.name，作为当前流程的中间状态或输出数据。
            source.name = definition.name
            # 准备 source.resource_mode，作为当前流程的中间状态或输出数据。
            source.resource_mode = definition.resource_mode.value
            # 准备 source.acquisition_mode，作为当前流程的中间状态或输出数据。
            source.acquisition_mode = definition.acquisition_mode.value
            # 准备 source.auth_scheme，作为当前流程的中间状态或输出数据。
            source.auth_scheme = (
                definition.request.auth_scheme.value if definition.request is not None else QuotaAuthScheme.NONE.value
            )
            # 准备 source.request_config，作为当前流程的中间状态或输出数据。
            source.request_config = (
                {
                    "method": definition.request.method,
                    "url": definition.request.url,
                    "headers": dict(definition.request.headers),
                    "approved_ips": list(validated.approved_ips),
                }
                if definition.request is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else {}
            )
            # 调用 dict 获取 source.response_mapping，供后续业务分支继续处理。
            source.response_mapping = dict(definition.response_mapping)
            # 准备 source.host_allowlist，作为当前流程的中间状态或输出数据。
            source.host_allowlist = {"hosts": sorted(definition.host_allowlist)}
            # 准备 source.timeout_ms，作为当前流程的中间状态或输出数据。
            source.timeout_ms = definition.timeout_ms
            # 准备 source.max_response_bytes，作为当前流程的中间状态或输出数据。
            source.max_response_bytes = definition.max_response_bytes
            # 准备 source.poll_enabled，作为当前流程的中间状态或输出数据。
            source.poll_enabled = definition.poll_policy.poll_enabled
            # 准备 source.poll_interval_seconds，作为当前流程的中间状态或输出数据。
            source.poll_interval_seconds = definition.poll_policy.interval_seconds
            # 准备 source.freshness_grace_seconds，作为当前流程的中间状态或输出数据。
            source.freshness_grace_seconds = definition.poll_policy.freshness_grace_seconds
            # 准备 source.failure_retry_min_seconds，作为当前流程的中间状态或输出数据。
            source.failure_retry_min_seconds = definition.poll_policy.failure_retry_min_seconds
            # 准备 source.failure_retry_max_seconds，作为当前流程的中间状态或输出数据。
            source.failure_retry_max_seconds = definition.poll_policy.failure_retry_max_seconds
            # 准备 source.jitter_ratio，作为当前流程的中间状态或输出数据。
            source.jitter_ratio = definition.poll_policy.jitter_ratio
            # 根据 requires_verification 选择对应业务分支。
            if requires_verification:
                # 定义变化必须使本次待保存的启用意图失效，重新测试后才可启用。
                enabled = False
                # 准备 source.verification_status，作为当前流程的中间状态或输出数据。
                source.verification_status = "untested"
                # 准备 source.verified_at，作为当前流程的中间状态或输出数据。
                source.verified_at = None
                # 准备 source.last_test_code，作为当前流程的中间状态或输出数据。
                source.last_test_code = None
        # 定义校验已结束，启停与其他待写字段一起受下方原子版本条件保护。
        source.enabled = enabled
        # 默认选择必须与本次配置变更一起提交。
        if "is_default" in body:
            # 保持先锁供应商、再锁来源的既有顺序，且不在版本校验前 flush 待写字段。
            with db.no_autoflush:
                # 等待 _set_default_quota_source 完成 update_quota_source 此阶段的边界操作
                await _set_default_quota_source(db, source, bool(body["is_default"]))
        # 编辑、启停及默认项操作都推进版本，旧试连结果不能覆盖任何已提交的新意图。
        await _advance_quota_source_version(db, source, expected_version)
        # 调用 _sync_source_poll_states 完成当前阶段的外部交互或状态处理。
        await _sync_source_poll_states(
            db,
            source,
            force_due=bool(definition_fields.intersection(body)),
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, source)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _quota_source_public(source))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except QuotaSourceConfigurationError as exc:
        # 配置/SSRF 校验失败时回滚并返回稳定来源错误。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc.code, _quota_source_error_message(exc), 400)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 其他异常也回滚；优先使用异常提供的 code/status，缺省时返回通用失败。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(
            request, getattr(exc, "code", "quota_source_update_failed"), str(exc), getattr(exc, "status_code", 400)
        )


# 业务意图：对已保存配额源发起一次试拉。
@router.post("/provider-quota-sources/{source_id}/test")
async def test_saved_quota_source(
    source_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """对已保存配额源发起一次试拉。

    业务用途：验证 URL/鉴权/映射是否可用，不必然写观测。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 试拉会读取/更新来源验证状态，必须由配置管理角色执行。
        return _error(request, "permission_denied", "management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, body.get("enterprise_id"), required=False)
    # 调用 _quota_source 获取 source，供后续业务分支继续处理。
    source = await _quota_source(db, _positive(source_id, "source_id"), owner)
    # 来源不存在或系统来源未由 admin 访问时不执行外部请求。
    if source is None or (source.scope == "system" and not _is_admin(current_user)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "quota_source_not_found", "quota source was not found", 404)
    # 准备 source_id_value，作为当前流程的中间状态或输出数据。
    source_id_value = source.id
    # 请求摘要、运行时定义与最终写回必须绑定同一个版本，rollback 后保留纯值快照。
    expected_version = source.version
    # 调用 _positive 获取 account_id，供后续业务分支继续处理。
    account_id = _positive(body.get("account_id"), "account_id")
    # 调用 _account 获取 account，供后续业务分支继续处理。
    account = await _account(db, account_id, owner)
    # 调用 _request_summary 获取 request_summary，供后续业务分支继续处理。
    request_summary = _request_summary(source, account)
    # 调用 rollback 完成当前阶段的外部交互或状态处理。
    await db.rollback()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 外部试拉使用独立 runtime 会话；当前请求会话已在上方释放事务。
        result = await test_quota_source(
            source_id=source_id_value,
            account_id=account_id,
            enterprise_id=owner,
            expected_version=expected_version,
        )
        # 运行时结果已携带实际请求版本；拒绝其他版本的结果进入验证状态写回。
        if result.source_version != f"v{expected_version}":
            # 终止 test_saved_quota_source 此条失败路径，将异常交给调用方决定后续处理
            raise AccountQuotaRuntimeError("quota_source_version_conflict", status_code=409)
        # 调用 _quota_source 获取 source，供后续业务分支继续处理。
        source = await _quota_source(db, source_id_value, owner)
        # 等待上游期间允许删除，结束后返回明确不存在，不恢复已删除来源。
        if source is None:
            # 终止 test_saved_quota_source 此条失败路径，将异常交给调用方决定后续处理
            raise AccountQuotaRuntimeError("quota_source_not_found", status_code=404)
        # 即使上面的读取已过时，条件 UPDATE 仍只允许实际测试的版本写入。
        await _advance_quota_source_version(db, source, expected_version)
        # 准备 succeeded，作为当前流程的中间状态或输出数据。
        succeeded = result.status in {
            QuotaObservationStatus.SUCCEEDED,
            QuotaObservationStatus.PARTIAL,
        }
        # 调用 db_datetime 获取 source.last_tested_at，供后续业务分支继续处理。
        source.last_tested_at = db_datetime(utc_now())
        # 准备 source.verification_status，作为当前流程的中间状态或输出数据。
        source.verification_status = "verified" if succeeded else "failed"
        # 准备 source.verified_at，作为当前流程的中间状态或输出数据。
        source.verified_at = source.last_tested_at if succeeded else None
        # 准备 source.last_test_code，作为当前流程的中间状态或输出数据。
        source.last_test_code = result.failure.code if result.failure else result.status.value
        # 只有成功或部分成功才算验证通过；请求显式 enable 时同步启用来源。
        if succeeded and bool(body.get("enable", False)):
            # 准备 source.enabled，作为当前流程的中间状态或输出数据。
            source.enabled = True
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            {
                "succeeded": succeeded,
                "status": result.status.value,
                "resources": [
                    {
                        "window_type": item.window_type.value,
                        "native_resource_code": item.native_resource_code,
                        "status": item.status.value,
                        "remaining_value": item.remaining_value,
                        "limit_value": item.limit_value,
                        "utilization": item.utilization,
                        "unit": item.unit,
                        "reset_at": item.reset_at,
                        "attributes": dict(item.attributes),
                    }
                    for item in result.resources
                ],
                "failure_code": result.failure.code if result.failure else None,
                "request_summary": request_summary,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except AccountQuotaRuntimeError as exc:
        # 版本冲突和删除同样释放本次事务，不保留旧结果或部分验证状态。
        await db.rollback()
        # 将 _error、request、exc.code、exc.status_code、exc.code.repl… 交还调用方，作为 test_saved_quota_source 的处理结果
        return _error(request, exc.code, exc.code.replace("_", " "), exc.status_code)


# 业务意图：删除配额源（需无账户引用等约束由业务校验）。
@router.delete("/provider-quota-sources/{source_id}")
async def delete_quota_source(
    source_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """删除配额源（需无账户引用等约束由业务校验）。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 删除属于配置写操作，权限不足时不查询来源引用情况。
        return _error(request, "permission_denied", "management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 _quota_source 获取 source，供后续业务分支继续处理。
    source = await _quota_source(db, _positive(source_id, "source_id"), owner)
    # 不存在或无权访问系统来源时统一返回 not_found。
    if source is None or (source.scope == "system" and not _is_admin(current_user)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "quota_source_not_found", "quota source was not found", 404)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 删除前统计账户引用；仍有引用时提前结束并要求先解绑。
        if int(
            await db.scalar(
                select(func.count())
                .select_from(ProviderAccount)
                .where(
                    ProviderAccount.quota_source_id == source.id,
                    ProviderAccount.quota_source_scope_key == source.scope_key,
                )
            )
            or 0
        ):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "quota_source_in_use", "unbind this quota source before deleting it", 409)
        # 调用 delete 完成当前阶段的外部交互或状态处理。
        await db.delete(source)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, {"id": source_id, "deleted": True})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except IntegrityError:
        # 数据库仍检测到外部引用时回滚删除并返回 in_use。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "quota_source_in_use", "quota source is still referenced", 409)


# 业务意图：读取账户最新配额观测与窗口摘要（内部/组合用）。
@router.get("/provider-accounts/{account_id}/quota-detail")
async def get_account_quota(
    account_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """读取账户最新配额观测与窗口摘要（内部/组合用）。"""
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id)
    # 调用 _account 获取 account，供后续业务分支继续处理。
    account = await _account(db, _positive(account_id, "account_id"), owner)
    # 账户不存在或不在可见 scope 时提前返回，后续窗口/观测查询不执行。
    if account is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_account_not_found", "provider account was not found", 404)
    # 调用 all 获取 windows，供后续业务分支继续处理。
    windows = (
        (
            await db.execute(
                select(AccountQuotaWindow)
                .where(AccountQuotaWindow.scope_key == account.scope_key, AccountQuotaWindow.account_id == account.id)
                .order_by(AccountQuotaWindow.window_type)
            )
        )
        .scalars()
        .all()
    )
    # 调用 all 获取 observations，供后续业务分支继续处理。
    observations = (
        (
            await db.execute(
                select(AccountQuotaObservation)
                .where(
                    AccountQuotaObservation.scope_key == account.scope_key,
                    AccountQuotaObservation.account_id == account.id,
                )
                .order_by(AccountQuotaObservation.fetched_at.desc())
                .limit(20)
            )
        )
        .scalars()
        .all()
    )
    # 调用 _latest_policies 获取 policies，供后续业务分支继续处理。
    policies = await _latest_policies(db, account)
    # 准备 quota_source，作为当前流程的中间状态或输出数据。
    quota_source = (
        # 只有账户绑定 source_id 时查询来源；未绑定返回 None。
        await db.scalar(
            select(ProviderQuotaSource).where(
                ProviderQuotaSource.id == account.quota_source_id,
                ProviderQuotaSource.scope_key == account.quota_source_scope_key,
            )
        )
        if account.quota_source_id is not None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None
    )
    # 调用 scalar 获取 poll_state，供后续业务分支继续处理。
    poll_state = await db.scalar(
        select(AccountQuotaPollState).where(
            AccountQuotaPollState.account_id == account.id,
            AccountQuotaPollState.scope_key == account.scope_key,
        )
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(
        request,
        {
            "account": _public(account),
            "quota_source": _quota_source_public(quota_source) if quota_source is not None else None,
            "poll_state": _public(poll_state) if poll_state is not None else None,
            "windows": [_public(row) for row in windows],
            "policies": [_public(row) for row in policies],
            "observations": [_public(row) for row in observations],
            # Estimated capacity is separate from unmodified provider-reported quota fields.
            "capacity": await capacity_detail(db, account),
        },
    )


# The account drawer owns configuration; no additional product or pricing page is required.
@router.put("/provider-accounts/{account_id}/capacity-estimation")
async def configure_capacity_estimation(
    account_id: int,
    request: Request,
    body: CapacityEstimationUpdate,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Configure informational package-capacity sampling on the existing account."""
    # Reuse supply configuration permissions and tenant ownership before taking a write lock.
    if not _is_configuration_manager(current_user):
        # 将 _error、request 交还调用方，作为 configure_capacity_estimation 的处理结果
        return _error(request, "permission_denied", "management permission is required", 403)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 管理员必须明确企业，企业用户不得通过参数越权选择其他企业。
        owner = _enterprise_id(current_user, enterprise_id)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except SupplyApiError as exc:
        # 将 _error、request、exc.code、exc.status_code、str 交还调用方，作为 configure_capacity_estimation 的处理结果
        return _error(request, exc.code, str(exc), exc.status_code)
    # 异步调用完成后保留 account，供 configure_capacity_estimation 后续步骤使用
    account = await db.scalar(
        select(ProviderAccount)
        .where(
            ProviderAccount.id == account_id,
            ProviderAccount.enterprise_id == owner,
            ProviderAccount.scope_key == f"enterprise:{owner}",
        )
        .with_for_update()
    )
    # 根据 account 识别可提前完成的路径，避免继续执行后续步骤
    if account is None:
        # 将 _error、request 交还调用方，作为 configure_capacity_estimation 的处理结果
        return _error(request, "provider_account_not_found", "provider account was not found", 404)
    # An outdated drawer must reload rather than replacing another administrator's selection.
    if account.version != body.version:
        # 将 _error、request 交还调用方，作为 configure_capacity_estimation 的处理结果
        return _error(request, "capacity_configuration_conflict", "account configuration changed", 409)
    # 根据 body.enabled、account.subscription_product_id、account.quota_sourc… 识别可提前完成的路径，避免继续执行后续步骤
    if body.enabled and (account.subscription_product_id is None or account.quota_source_id is None):
        # 将 _error、request 交还调用方，作为 configure_capacity_estimation 的处理结果
        return _error(
            request, "capacity_subscription_source_required", "bind a subscription and quota source first", 400
        )
    # 只能选择账号已经观测到的套餐资源；不能凭空填写积分名或短窗口限额。
    if body.enabled:
        # 异步调用完成后保留 window，供 configure_capacity_estimation 后续步骤使用
        window = await db.scalar(
            select(AccountQuotaWindow).where(
                AccountQuotaWindow.account_id == account.id,
                AccountQuotaWindow.scope_key == account.scope_key,
                AccountQuotaWindow.window_type == body.window_type,
                AccountQuotaWindow.native_resource_code == body.native_resource_code,
            )
        )
        # 根据 window、window.limit_value、window.remaining_value、window.unit 识别可提前完成的路径，避免继续执行后续步骤
        if window is None or window.limit_value is None or window.remaining_value is None or not window.unit:
            # 将 _error、request 交还调用方，作为 configure_capacity_estimation 的处理结果
            return _error(
                request, "capacity_resource_required", "select an observed package total and remaining resource", 400
            )
    # Resource changes close the old baseline, preserving all previously observed results.
    config = body.model_dump(exclude={"version"}) if body.enabled else {"enabled": False}
    # 依据 config、dict、account.capacity_estimation_config 区分处理路径，保证 configure_capacity_estimation 只执行适用分支
    if config != dict(account.capacity_estimation_config or {"enabled": False}):
        # 按查询约定提取 cycles，让后续逻辑区分空结果和实际记录
        cycles = (
            await db.scalars(
                select(SubscriptionCapacityCycle)
                .where(
                    SubscriptionCapacityCycle.enterprise_id == owner,
                    SubscriptionCapacityCycle.account_id == account.id,
                    SubscriptionCapacityCycle.status.in_(("active", "completed")),
                )
                .with_for_update()
            )
        ).all()
        # 逐轮处理 cycles，使 configure_capacity_estimation 按声明的范围推进
        for cycle in cycles:
            # 保存 cycle.status 的阶段状态，供 configure_capacity_estimation 后续判断与输出复用
            cycle.status = "replaced" if body.enabled else "disabled"
        # 保存 account.capacity_estimation_config 的阶段状态，供 configure_capacity_estimation 后续判断与输出复用
        account.capacity_estimation_config = config
        # 推进 account.version 的累计状态，让后续判定包含本轮处理结果
        account.version += 1
    # Refresh ORM defaults before returning the same detail payload used to render the drawer.
    await _commit(db, account)
    # 将 _response、request、_public、account、capacity_detail 交还调用方，作为 configure_capacity_estimation 的处理结果
    return _response(request, {"account": _public(account), "capacity": await capacity_detail(db, account)})


# 映射预览使用与采集相同的公共方法，供企业配置编辑器验证 JSON 样例。
@router.post("/provider-quota-sources/preview")
async def preview_quota_source(
    request: Request,
    body: dict = Body(...),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Preview fields without making an upstream request or saving configuration."""
    # 根据 _is_configuration_manager、current_user 识别可提前完成的路径，避免继续执行后续步骤
    if not _is_configuration_manager(current_user):
        # 将 _error、request 交还调用方，作为 preview_quota_source 的处理结果
        return _error(request, "permission_denied", "management permission is required", 403)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 _source_definition 取得 definition，供 preview_quota_source 后续步骤使用
        definition = _source_definition(body.get("definition") or {}, 1, 1)
        # 将 _response、request、preview_response_mapping、definition… 交还调用方，作为 preview_quota_source 的处理结果
        return _response(request, preview_response_mapping(definition, body.get("payload")))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except QuotaSourceConfigurationError as exc:
        # 将 _error、request、exc.code、_quota_source_error_message 交还调用方，作为 preview_quota_source 的处理结果
        return _error(request, exc.code, _quota_source_error_message(exc), 400)


# 只有展开选中账号时才汇总本平台派发，供应商列表不对数百个账号运行统计查询。
@router.get("/provider-accounts/{account_id}/usage-summary")
async def get_account_usage_summary(
    account_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Return platform-only 5h/today/week usage with an explicit timezone."""
    # 经 _enterprise_id 取得 owner，供 get_account_usage_summary 后续步骤使用
    owner = _enterprise_id(current_user, enterprise_id)
    # 异步调用完成后保留 account，供 get_account_usage_summary 后续步骤使用
    account = await _account(db, _positive(account_id, "account_id"), owner)
    # 根据 account 识别可提前完成的路径，避免继续执行后续步骤
    if account is None:
        # 将 _error、request 交还调用方，作为 get_account_usage_summary 的处理结果
        return _error(request, "provider_account_not_found", "provider account was not found", 404)
    # 管理员查看共享账号时也必须明确企业，避免统计跨租户派发。
    if owner is None:
        # 将 _error、request 交还调用方，作为 get_account_usage_summary 的处理结果
        return _error(request, "enterprise_id_required", "enterprise_id is required", 400)
    # 将 _response、request、account_usage_summary、db、account 交还调用方，作为 get_account_usage_summary 的处理结果
    return _response(request, await account_usage_summary(db, account, utc_now(), owner))


# 业务意图：立即刷新账户配额（主动拉取）。
@router.post("/provider-accounts/{account_id}/quota/refresh")
async def fetch_account_quota_now(
    account_id: int,
    request: Request,
    body: dict = Body(default_factory=dict),
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """立即刷新账户配额（主动拉取）。

    业务用途：运营手动触发，立即采集；账户查询保留并发保护，跳过定时轮询冷却。

    权限要求：供应访问角色；写观测落库。

    Args:
        account_id: 账户 ID。
        body: 可选刷新参数。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 手动刷新会写入观测结果，权限不足时在外部调用前结束。
        return _error(request, "permission_denied", "management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 _positive 获取 resolved_account_id，供后续业务分支继续处理。
    resolved_account_id = _positive(account_id, "account_id")
    # 调用 _account 获取 account，供后续业务分支继续处理。
    account = await _account(db, resolved_account_id, owner)
    # 账户不存在时不释放事务，也不发起远程配额请求。
    if account is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_account_not_found", "provider account was not found", 404)
    # fetch_account_quota() opens its own session. Rollback first so this
    # request session does not hold a transaction, and capture primitive ids
    # before expire-on-rollback can trigger a sync lazy refresh.
    await db.rollback()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 独立 runtime 负责实际抓取、解析和持久化配额。
        result = await fetch_account_quota(
            account_id=resolved_account_id,
            enterprise_id=owner,
            reason=str(body.get("reason", "manual")),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except AccountQuotaRuntimeError as exc:
        # runtime 分类错误直接返回；不构造部分资源响应。
        return _error(request, exc.code, exc.code.replace("_", " "), exc.status_code)
    # 准备 resources，作为当前流程的中间状态或输出数据。
    resources = []
    # 将 runtime 资源快照逐项转换为 API DTO，保留窗口/质量/来源字段。
    for snapshot in result.result.resources:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        resources.append(
            {
                "window_type": snapshot.window_type.value,
                "native_resource_code": snapshot.native_resource_code,
                "status": snapshot.status.value,
                "limit_value": snapshot.limit_value,
                "used_value": snapshot.used_value,
                "remaining_value": snapshot.remaining_value,
                "utilization": snapshot.utilization,
                "unit": snapshot.unit,
                "reset_at": snapshot.reset_at,
                "observed_at": snapshot.observed_at,
                "stale_at": snapshot.stale_at,
                "source": snapshot.source.value,
                "quality": snapshot.quality.value,
                "attributes": dict(snapshot.attributes),
            }
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(
        request,
        {
            "status": result.result.status.value,
            "authoritative": not (result.persistence is not None and result.persistence.stale_resources),
            "next_poll_at": result.next_poll_at,
            "resources": resources,
        },
    )


# 业务意图：加载账户各窗口类型最新护栏策略。
async def _latest_policies(db: AsyncSession, account: ProviderAccount) -> list[AccountWindowGuardrailPolicy]:
    """加载账户各窗口类型最新护栏策略。"""
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        (
            await db.execute(
                select(AccountWindowGuardrailPolicy)
                .where(
                    AccountWindowGuardrailPolicy.scope_key == account.scope_key,
                    AccountWindowGuardrailPolicy.account_id == account.id,
                )
                .order_by(
                    AccountWindowGuardrailPolicy.window_type,
                    AccountWindowGuardrailPolicy.configured_at,
                    AccountWindowGuardrailPolicy.version,
                    AccountWindowGuardrailPolicy.id,
                )
            )
        )
        .scalars()
        .all()
    )
    # 准备 latest，作为当前流程的中间状态或输出数据。
    latest = {}
    # 同一 window_type 按已排序结果覆盖，最后一行即最新配置。
    for row in rows:
        # 准备 latest[row.window_type]，作为当前流程的中间状态或输出数据。
        latest[row.window_type] = row
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [latest[key] for key in sorted(latest)]


# 业务意图：批量更新账户窗口护栏策略（内部写路径）。
async def update_account_window_policies(
    account_id: int,
    request: Request,
    body: dict = Body(...),
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """批量更新账户窗口护栏策略（内部写路径）。"""
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 批量写策略需要配置管理权限。
        return _error(request, "permission_denied", "management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id)
    # 调用 _account 获取 account，供后续业务分支继续处理。
    account = await _account(db, _positive(account_id, "account_id"), owner)
    # 账户不可见/不存在时不解析策略数组。
    if account is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_account_not_found", "provider account was not found", 404)
    # 调用 get 获取 values，供后续业务分支继续处理。
    values = body.get("policies")
    # policies 必须是非空数组，否则没有可写入的策略集合。
    if not isinstance(values, list) or not values:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "invalid_request", "policies must be a non-empty array", 400)
    # 准备 existing，作为当前流程的中间状态或输出数据。
    existing = {row.window_type: row for row in await _latest_policies(db, account)}
    # 准备 created，作为当前流程的中间状态或输出数据。
    created = []
    # 逐项校验并构造新版本策略；任一项非法立即返回，外层调用方负责事务边界。
    for item in values:
        # 每项必须是对象且 window_type 属于受支持集合。
        if not isinstance(item, dict) or item.get("window_type") not in _WINDOW_TYPES:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "invalid_request", "window_type is invalid", 400)
        # 调用 str 获取 window_type，供后续业务分支继续处理。
        window_type = str(item["window_type"])
        # 调用 bool 获取 enabled，供后续业务分支继续处理。
        enabled = bool(item.get("enabled", True))
        # 调用 str 获取 reserve_mode，供后续业务分支继续处理。
        reserve_mode = str(item.get("reserve_mode", "observed_only"))
        # reserve_mode 只能使用已登记的两种护栏语义。
        if reserve_mode not in {"observed_only", "native_balance_only"}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "invalid_request", "reserve_mode is invalid", 400)
        # native_balance_only 仅适用于 balance 原生余额窗口。
        if reserve_mode == "native_balance_only" and window_type != "balance":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "invalid_request", "native_balance_only requires balance", 400)
        # 调用 Decimal 获取 safety_ratio，供后续业务分支继续处理。
        safety_ratio = Decimal(str(item.get("safety_ratio", "0.9")))
        # 安全比例必须严格大于 0 且不超过 1。
        if not (Decimal("0") < safety_ratio <= Decimal("1")):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "invalid_request", "guardrail ratios are invalid", 400)
        # 调用 get 获取 native_floor，供后续业务分支继续处理。
        native_floor = item.get("native_balance_floor")
        # 调用 get 获取 native_unit，供后续业务分支继续处理。
        native_unit = item.get("native_balance_unit")
        # 原生余额下限和单位必须成对配置，避免生成不可解释的护栏。
        if (native_floor is None) != (native_unit is None):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "invalid_request", "native balance floor and unit must be configured together", 400)
        # 调用 get 获取 previous，供后续业务分支继续处理。
        previous = existing.get(window_type)
        # 调用 AccountWindowGuardrailPolicy 获取 row，供后续业务分支继续处理。
        row = AccountWindowGuardrailPolicy(
            enterprise_id=owner,
            scope=account.scope,
            scope_key=account.scope_key,
            account_id=account.id,
            window_type=window_type,
            enabled=enabled,
            reserve_mode=reserve_mode,
            native_balance_floor=(Decimal(str(native_floor)) if native_floor is not None else None),
            native_balance_unit=(
                _text(native_unit, "native_balance_unit", maximum=64) if native_unit is not None else None
            ),
            safety_ratio=safety_ratio,
            fallback_only=bool(item.get("fallback_only", True)),
            configured_at=db_datetime(utc_now()),
            version=(previous.version + 1 if previous is not None else 1),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(row)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        created.append(row)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 调用 _commit 完成当前阶段的外部交互或状态处理。
    await _commit(db, *created)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, {"items": [_public(row) for row in created]})


# 业务意图：将 ORM cap 策略转为领域 CapPolicyContract。
def _cap_contract(
    row: ProviderUsageCapPolicy,
    lines: list[ProviderUsageCapPolicyLine],
) -> CapPolicyContract:
    """将 ORM cap 策略转为领域 CapPolicyContract。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CapPolicyContract(
        id=row.id,
        enterprise_id=row.enterprise_id,
        scope_type=PolicyScope(row.scope_type),
        scope_id=row.scope_id,
        version_no=row.version_no,
        status=PolicyStatus(row.status),
        effective_from_cycle_key=row.effective_from_cycle_key,
        effective_to_cycle_key=row.effective_to_cycle_key,
        lines=tuple(ProviderCapLine(item.provider_id, item.ratio) for item in lines),
        checksum=row.checksum,
        approved_by_user_id=row.approved_by_user_id,
        published_at=(
            row.published_at.replace(tzinfo=utc_now().tzinfo)
            if row.published_at is not None and row.published_at.tzinfo is None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else row.published_at
        ),
    )


# 业务意图：cap 策略公开响应载荷。
def _cap_policy_payload(
    row: ProviderUsageCapPolicy,
    lines: list[ProviderUsageCapPolicyLine],
) -> dict:
    """cap 策略公开响应载荷。"""
    # 调用 _public 获取 payload，供后续业务分支继续处理。
    payload = _public(row)
    # 准备 payload['lines']，作为当前流程的中间状态或输出数据。
    payload["lines"] = [_public(line) for line in lines]
    # 调用 str 获取 payload['ratio_total']，供后续业务分支继续处理。
    payload["ratio_total"] = str(sum((line.ratio for line in lines), Decimal("0")))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return payload


# 业务意图：加载策略占比行。
async def _cap_policy_lines(
    db: AsyncSession,
    owner: int,
    policy_ids: list[int],
) -> dict[int, list[ProviderUsageCapPolicyLine]]:
    """加载策略占比行。"""
    # 准备 grouped，作为当前流程的中间状态或输出数据。
    grouped: dict[int, list[ProviderUsageCapPolicyLine]] = {policy_id: [] for policy_id in policy_ids}
    # 没有 policy_id 时直接返回空分组，避免执行无意义查询。
    if not policy_ids:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return grouped
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        (
            await db.execute(
                select(ProviderUsageCapPolicyLine)
                .where(
                    ProviderUsageCapPolicyLine.enterprise_id == owner,
                    ProviderUsageCapPolicyLine.policy_id.in_(policy_ids),
                )
                .order_by(ProviderUsageCapPolicyLine.policy_id, ProviderUsageCapPolicyLine.provider_id)
            )
        )
        .scalars()
        .all()
    )
    # 按 policy_id 聚合行，调用方可通过策略 ID 直接取得其占比列表。
    for row in rows:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        grouped.setdefault(int(row.policy_id), []).append(row)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return grouped


# 业务意图：列出供应商用量 cap 策略。
@router.get("/provider-usage-cap-policies")
async def list_provider_cap_policies(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    scope_type: str | None = None,
    status: str | None = None,
    page: int = 1,
    per_page: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """列出供应商用量 cap 策略。

    业务用途：查看企业/部门/AccessKey 维度的占比策略版本。

    权限要求：供应读；scope 受限。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id)
    # cap 策略必须归属企业；管理员未选择企业时无法确定查询范围。
    if owner is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "enterprise_selection_required", "system administrator must select a enterprise", 400)
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [ProviderUsageCapPolicy.enterprise_id == owner]
    # scope_type/status 只在调用方提供时加入过滤，缺省保持当前企业全量。
    if scope_type:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderUsageCapPolicy.scope_type == scope_type)
    # 根据 status 选择对应业务分支。
    if status:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderUsageCapPolicy.status == status)
    # 调用 int 获取 total，供后续业务分支继续处理。
    total = int(await db.scalar(select(func.count()).select_from(ProviderUsageCapPolicy).where(*conditions)) or 0)
    # 调用 list 获取 rows，供后续业务分支继续处理。
    rows = list(
        (
            await db.execute(
                select(ProviderUsageCapPolicy)
                .where(*conditions)
                .order_by(
                    ProviderUsageCapPolicy.scope_type,
                    ProviderUsageCapPolicy.scope_id,
                    ProviderUsageCapPolicy.version_no.desc(),
                )
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .scalars()
        .all()
    )
    # 调用 _cap_policy_lines 获取 lines，供后续业务分支继续处理。
    lines = await _cap_policy_lines(db, owner, [int(row.id) for row in rows])
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(
        request,
        {
            "items": [_cap_policy_payload(row, lines.get(int(row.id), [])) for row in rows],
            "page": page,
            "per_page": per_page,
            "total": total,
        },
    )


# 业务意图：获取单条 cap 策略详情（含 lines）。
@router.get("/provider-usage-cap-policies/{policy_id}")
async def get_provider_cap_policy(
    policy_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """获取单条 cap 策略详情（含 lines）。

    Args:
        policy_id: 策略 ID。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id)
    # 未解析出企业 owner 时不允许通过 policy_id 查询跨企业数据。
    if owner is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "enterprise_selection_required", "system administrator must select a enterprise", 400)
    # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
    row = (
        await db.execute(
            select(ProviderUsageCapPolicy).where(
                ProviderUsageCapPolicy.id == _positive(policy_id, "policy_id"),
                ProviderUsageCapPolicy.enterprise_id == owner,
            )
        )
    ).scalar_one_or_none()
    # 不存在或不属于当前企业的策略统一返回 not_found。
    if row is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_cap_policy_not_found", "policy was not found", 404)
    # 调用 _cap_policy_lines 获取 line_map，供后续业务分支继续处理。
    line_map = await _cap_policy_lines(db, owner, [int(row.id)])
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, _cap_policy_payload(row, line_map.get(int(row.id), [])))


# 业务意图：解析指定 AccessKey/部门在 cycle 下生效的 cap 策略。
@router.get("/provider-usage-cap-policy-resolution")
async def resolve_provider_cap_policy_view(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    access_key_id: int | None = Query(None, gt=0),
    department_id: int | None = Query(None, gt=0),
    cycle_key: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """解析指定 AccessKey/部门在 cycle 下生效的 cap 策略。

    业务用途：预览覆盖顺序结果（key→部门→企业）。

    权限要求：供应读。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id)
    # 解析视图同样要求明确企业 scope。
    if owner is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "enterprise_selection_required", "system administrator must select a enterprise", 400)
    # 准备 chain，作为当前流程的中间状态或输出数据。
    chain: list[tuple[str, int]] = []
    # 按 access_key -> department -> enterprise 的优先级构造回退链。
    if access_key_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        chain.append(("access_key", access_key_id))
    # 根据 department_id is not None 选择对应业务分支。
    if department_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        chain.append(("department", department_id))
    # 调用 append 完成当前阶段的外部交互或状态处理。
    chain.append(("enterprise", owner))
    try:
        if cycle_key is None:
            cycle_key = await current_boundary(db, owner, *chain[0])
        boundary_time(cycle_key)
    except ProviderCapError as exc:
        return _error(request, exc.code, "a period start with timezone is required", 400)
    except SupplyApiError as exc:
        return _error(request, exc.code, str(exc), exc.status_code)
    # 调用 all 获取 candidates，供后续业务分支继续处理。
    candidates = (
        (
            await db.execute(
                select(ProviderUsageCapPolicy)
                .where(
                    ProviderUsageCapPolicy.enterprise_id == owner,
                    ProviderUsageCapPolicy.status == "published",
                    or_(
                        *[
                            and_(
                                ProviderUsageCapPolicy.scope_type == scope_type,
                                ProviderUsageCapPolicy.scope_id == scope_id,
                            )
                            for scope_type, scope_id in chain
                        ]
                    ),
                )
                .order_by(
                    ProviderUsageCapPolicy.version_no.desc(),
                )
            )
        )
        .scalars()
        .all()
    )
    # 准备 selected，作为当前流程的中间状态或输出数据。
    selected = None
    # 准备 source_index，作为当前流程的中间状态或输出数据。
    source_index = None
    # 先按高优先级 scope，再在候选 publication 中寻找 cycle 生效的策略。
    for index, (scope_type, scope_id) in enumerate(chain):
        # 遍历 candidates，逐项执行当前集合的处理逻辑。
        for row in candidates:
            # 准备 effective，作为当前流程的中间状态或输出数据。
            effective = effective_window(row.effective_from_cycle_key, row.effective_to_cycle_key, cycle_key)
            if row.scope_type == scope_type and int(row.scope_id) == int(scope_id) and effective:
                # 准备 selected，作为当前流程的中间状态或输出数据。
                selected = row
                # 准备 source_index，作为当前流程的中间状态或输出数据。
                source_index = index
                # 当前 scope 已选中策略，结束候选扫描。
                break
        # 已在更高优先级 scope 命中时不再考虑继承层级。
        if selected is not None:
            # 根据当前条件调整循环控制流。
            break
    # 调用 _cap_policy_lines 获取 line_map，供后续业务分支继续处理。
    line_map = await _cap_policy_lines(db, owner, [int(selected.id)] if selected is not None else [])
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(
        request,
        {
            "requested_chain": [{"scope_type": scope_type, "scope_id": scope_id} for scope_type, scope_id in chain],
            "resolved_from_scope_type": selected.scope_type if selected is not None else None,
            "resolved_from_scope_id": selected.scope_id if selected is not None else None,
            "inherited": source_index is not None and source_index > 0,
            "policy": (
                _cap_policy_payload(selected, line_map.get(int(selected.id), [])) if selected is not None else None
            ),
        },
    )


# 业务意图：创建 cap 策略草稿。
def _parse_cap_lines(items: object) -> dict[int, Decimal]:
    """Validate every decimal and the full allocation before touching the draft."""
    if not isinstance(items, list) or not items or len(items) > 1000:
        raise SupplyApiError("invalid_request", "provide 1 to 1000 provider ratios", status_code=400)
    ratios: dict[int, Decimal] = {}
    for item in items:
        if not isinstance(item, dict):
            raise SupplyApiError("invalid_request", "line must be an object", status_code=400)
        provider_id = _positive(item.get("provider_id"), "provider_id")
        if provider_id in ratios:
            raise SupplyApiError("provider_cap_duplicate_provider", "provider is duplicated", status_code=400)
        try:
            ratio = Decimal(str(item.get("ratio")))
            if not ratio.is_finite() or not 0 < ratio <= 1 or ratio.quantize(Decimal("0.000000000001")) != ratio:
                raise InvalidOperation
        except (ValueError, InvalidOperation):
            raise SupplyApiError(
                "invalid_request", "ratio must be in (0, 1] with at most 12 decimal places", status_code=400
            ) from None
        ratios[provider_id] = ratio
    if sum(ratios.values()) != 1:
        raise SupplyApiError("provider_cap_ratio_must_equal_one", "provider ratios must total one", status_code=400)
    return ratios


async def _write_cap_lines(
    db: AsyncSession,
    policy: ProviderUsageCapPolicy,
    ratios: dict[int, Decimal],
) -> list[ProviderUsageCapPolicyLine]:
    """Retain the identity of unchanged providers and delete only removed rows."""
    providers = (
        (
            await db.execute(
                select(Provider.id)
                .where(
                    Provider.enterprise_id == policy.enterprise_id,
                    Provider.id.in_(list(ratios)),
                )
                .with_for_update(read=True)
            )
        )
        .scalars()
        .all()
    )
    if set(providers) != set(ratios):
        raise SupplyApiError("provider_not_found", "provider not found in this enterprise", status_code=404)
    existing = (
        (
            await db.execute(
                select(ProviderUsageCapPolicyLine)
                .where(
                    ProviderUsageCapPolicyLine.enterprise_id == policy.enterprise_id,
                    ProviderUsageCapPolicyLine.policy_id == policy.id,
                )
                .order_by(ProviderUsageCapPolicyLine.provider_id)
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    by_id = {line.provider_id: line for line in existing}
    result = []
    for provider_id, ratio in sorted(ratios.items()):
        line = by_id.pop(provider_id, None)
        if line is None:
            line = ProviderUsageCapPolicyLine(
                enterprise_id=policy.enterprise_id,
                policy_id=policy.id,
                provider_id=provider_id,
                ratio=ratio,
            )
            db.add(line)
        elif line.ratio != ratio:
            line.ratio = ratio
            line.version += 1
        result.append(line)
    for removed in by_id.values():
        await db.delete(removed)
    return result


def _check_cap_revision(policy: ProviderUsageCapPolicy, version: object) -> None:
    if policy.status != "draft":
        raise SupplyApiError("provider_cap_policy_immutable", "published policy is immutable")
    if type(version) is not int or version != policy.version:
        raise SupplyApiError("provider_cap_draft_changed", "reload the current draft before saving")


async def _save_cap_draft(
    request: Request,
    body: dict,
    db: AsyncSession,
    current_user: User,
    *,
    policy_id: int | None = None,
    lines_only: bool = False,
) -> JSONResponse:
    if not _is_configuration_manager(current_user):
        return _error(request, "permission_denied", "supply management permission is required", 403)
    try:
        owner = _enterprise_id(current_user, body.get("enterprise_id"))
        assert owner is not None
        row: ProviderUsageCapPolicy | None
        ratios = _parse_cap_lines(body.get("lines")) if lines_only or "lines" in body else None
        if policy_id is None:
            scope = str(body.get("scope_type", ""))
            subject = _positive(body.get("scope_id"), "scope_id")
            row = ProviderUsageCapPolicy(
                enterprise_id=owner,
                scope_type=scope,
                scope_id=subject,
                version_no=_positive(body.get("version_no", 1), "version_no"),
                status="draft",
                unlisted_provider_mode="deny",
                created_by_user_id=current_user.id,
            )
        else:
            row = (
                await db.execute(
                    select(ProviderUsageCapPolicy)
                    .where(
                        ProviderUsageCapPolicy.id == _positive(policy_id, "policy_id"),
                        ProviderUsageCapPolicy.enterprise_id == owner,
                    )
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).scalar_one_or_none()
            if row is None:
                raise SupplyApiError("provider_cap_policy_not_found", "policy was not found", status_code=404)
            _check_cap_revision(row, body.get("version"))
            row.version += 1
        if not lines_only:
            boundary = await next_boundary(db, owner, row.scope_type, row.scope_id)
            if body.get("effective_from_cycle_key") not in (None, boundary):
                raise SupplyApiError("provider_cap_boundary_changed", "reload the next calendar boundary")
            row.effective_from_cycle_key = boundary
            if "effective_to_cycle_key" in body:
                row.effective_to_cycle_key = body.get("effective_to_cycle_key")
            if row.effective_to_cycle_key is not None and boundary_time(row.effective_to_cycle_key) < boundary_time(
                boundary
            ):
                raise SupplyApiError("invalid_request", "end is earlier than start", status_code=400)
        if policy_id is None:
            db.add(row)
            await db.flush()
        saved = await _write_cap_lines(db, row, ratios) if ratios is not None else []
        await db.flush()
        await _commit(db, row, *saved)
        if lines_only:
            return _response(request, {"version": row.version, "items": [_public(line) for line in saved]})
        return _response(request, _public(row), status_code=201 if policy_id is None else 200)
    except (SupplyApiError, ProviderCapError) as exc:
        await db.rollback()
        return _error(request, exc.code, str(exc), exc.status_code)
    except IntegrityError as exc:
        await db.rollback()
        if "uq_provider_cap_policies_version" not in str(exc.orig):
            raise
        return _error(request, "provider_cap_draft_changed", "version already exists", 409)


@router.post("/provider-usage-cap-policies")
async def create_provider_cap_policy(
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Create a draft and optional lines atomically, returning the server's next boundary."""
    return await _save_cap_draft(request, body, db, current_user)


@router.patch("/provider-usage-cap-policies/{policy_id}")
async def patch_provider_cap_policy(
    policy_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Save a version-checked draft and its optional lines together."""
    return await _save_cap_draft(request, body, db, current_user, policy_id=policy_id)


@router.post("/provider-usage-cap-policies/{policy_id}/lines")
async def replace_provider_cap_lines(
    policy_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Replace a draft's lines without changing the boundary."""
    return await _save_cap_draft(request, body, db, current_user, policy_id=policy_id, lines_only=True)


@router.post("/provider-usage-cap-policies/{policy_id}/publish")
async def publish_provider_cap_policy(
    policy_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """发布 cap 策略到后续治理周期。

    业务用途：ratio 之和必须为 1，生成 checksum，状态 published。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 发布 cap 策略需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, body.get("enterprise_id"))
    # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
    row = (
        await db.execute(
            select(ProviderUsageCapPolicy)
            .where(
                ProviderUsageCapPolicy.id == _positive(policy_id, "policy_id"),
                ProviderUsageCapPolicy.enterprise_id == owner,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    # 策略不存在时不能发布。
    if row is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_cap_policy_not_found", "policy was not found", 404)
    # 调用 all 获取 lines，供后续业务分支继续处理。
    lines = (
        (
            await db.execute(
                select(ProviderUsageCapPolicyLine)
                .where(
                    ProviderUsageCapPolicyLine.enterprise_id == owner,
                    ProviderUsageCapPolicyLine.policy_id == row.id,
                )
                .order_by(ProviderUsageCapPolicyLine.provider_id)
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 utc_now 获取 published_at，供后续业务分支继续处理。
        _check_cap_revision(row, body.get("version"))
        next_cycle_key = await next_boundary(db, row.enterprise_id, row.scope_type, row.scope_id)
        if next_cycle_key != row.effective_from_cycle_key or body.get("next_cycle_key") != next_cycle_key:
            raise SupplyApiError("provider_cap_boundary_changed", "save the draft again to refresh its calendar")
        from app.domains.governance.repository import SqlAlchemyGovernanceRepository
        from app.utils.time_utils import as_utc

        published_at = as_utc(await SqlAlchemyGovernanceRepository(db).database_time())
        contract = publish_cap_policy(
            _cap_contract(row, list(lines)),
            next_cycle_key=next_cycle_key,
            approved_by_user_id=current_user.id,
            published_at=published_at,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ProviderCapError, SupplyApiError) as exc:
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc.code, str(exc), exc.status_code)
    # 准备 row.status，作为当前流程的中间状态或输出数据。
    row.status = "published"
    # 准备 row.checksum，作为当前流程的中间状态或输出数据。
    row.checksum = contract.checksum
    # 准备 row.approved_by_user_id，作为当前流程的中间状态或输出数据。
    row.approved_by_user_id = current_user.id
    # 调用 db_datetime 获取 row.published_at，供后续业务分支继续处理。
    row.published_at = db_datetime(published_at)
    # 准备 row.version，作为当前流程的中间状态或输出数据。
    row.version += 1
    # 调用 _commit 完成当前阶段的外部交互或状态处理。
    await _commit(db, row)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, _public(row))


# 业务意图：只读列出 cap 使用投影（settled/inflight）。
@router.get("/provider-usage-cap-projections")
async def list_provider_cap_projections(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    access_key_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """只读列出 cap 使用投影（settled/inflight）。

    权限要求：供应读。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id)
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [ProviderUsageCapProjection.enterprise_id == owner]
    # 指定 access_key 时追加过滤；缺省返回当前企业全部投影。
    if access_key_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderUsageCapProjection.access_key_id == access_key_id)
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (await db.execute(select(ProviderUsageCapProjection).where(*conditions))).scalars().all()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, {"items": [_public(row) for row in rows]})


# 业务意图：只读列出 cap 预留记录。
@router.get("/provider-usage-cap-reservations")
async def list_provider_cap_reservations(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    access_key_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """只读列出 cap 预留记录。

    权限要求：供应读。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id)
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [ProviderUsageCapReservation.enterprise_id == owner]
    # 指定 access_key 时只保留对应预留记录。
    if access_key_id is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderUsageCapReservation.access_key_id == access_key_id)
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (await db.execute(select(ProviderUsageCapReservation).where(*conditions))).scalars().all()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, {"items": [_public(row) for row in rows]})


# 业务意图：解析估值目录相关 scope 辅助信息。
def _catalog_scope(model, owner: int | None):
    """解析估值目录相关 scope 辅助信息。"""
    # 根据 model is Provider 选择对应业务分支。
    if model is Provider:
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = (Provider.scope == "enterprise", Provider.enterprise_id.is_not(None))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return conditions if owner is None else (*conditions, Provider.enterprise_id == owner)
    # 根据 owner is None 选择对应业务分支。
    if owner is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        or_(
            and_(model.scope_key == "system", model.enterprise_id.is_(None)),
            and_(model.scope_key == f"enterprise:{owner}", model.enterprise_id == owner),
        ),
    )


# 业务意图：导出账户公开字段并附带可编辑的凭证元数据。
def _account_public(
    account: ProviderAccount,
    credential: object | None = None,
    provider_name: str | None = None,
    provider_type: str | None = None,
) -> dict:
    """导出账户公开字段并附带可编辑的凭证元数据。

    Args:
        account: 供应商账户。
        credential: 可选 API Key 协议元数据，不含密钥。
        provider_name: 可选供应商名称，供编辑下拉回填。

    Returns:
        可 JSON 序列化的账户字典。
    """
    # 调用 _public 获取 payload，供后续业务分支继续处理。
    payload = _public(
        account,
        hidden={
            "credential_id",
        },
    )
    # 准备 payload['api_key_configured']，作为当前流程的中间状态或输出数据。
    payload["api_key_configured"] = credential is not None
    # 调用 getattr 获取 payload['api_key_placement']，供后续业务分支继续处理。
    payload["api_key_placement"] = getattr(credential, "placement", None)
    # 调用 getattr 获取 payload['api_key_parameter']，供后续业务分支继续处理。
    payload["api_key_parameter"] = getattr(credential, "parameter_name", None)
    # 调用 getattr 获取 payload['api_key_prefix']，供后续业务分支继续处理。
    payload["api_key_prefix"] = getattr(credential, "value_prefix", None)
    # provider_name/provider_type 只在调用方有 join 结果时写入，列表接口可复用同一 DTO。
    if provider_name is not None:
        # 准备 payload['provider_name']，作为当前流程的中间状态或输出数据。
        payload["provider_name"] = provider_name
    # 根据 provider_type is not None 选择对应业务分支。
    if provider_type is not None:
        # 准备 payload['provider_type']，作为当前流程的中间状态或输出数据。
        payload["provider_type"] = provider_type
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return payload


# 业务意图：组装单个账户响应，补齐供应商名称与 API Key 元数据。
async def _account_response_payload(db: AsyncSession, account: ProviderAccount) -> dict:
    """组装单个账户响应，补齐供应商名称与 API Key 元数据。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (await _account_list_items(db, [account]))[0]


# 业务意图：在提交前构造响应，避免提交后的读取失败伪装成写入失败。
async def _prepare_account_response_and_commit(
    db: AsyncSession,
    account: ProviderAccount,
) -> dict:
    """在提交前构造响应，避免提交后的读取失败伪装成写入失败。"""
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 调用 refresh 完成当前阶段的外部交互或状态处理。
    await db.refresh(account)
    # 调用 _account_response_payload 获取 payload，供后续业务分支继续处理。
    payload = await _account_response_payload(db, account)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return payload


# 业务意图：在当前事务中创建并发布账户成本版本。
async def _save_account_cost_profile(
    db: AsyncSession,
    *,
    account: ProviderAccount,
    profile: object,
    current_user: User,
) -> ProviderAccountCostVersion:
    """在当前事务中创建并发布账户成本版本。"""
    # 只有成本写角色可以创建账户成本配置。
    if current_user.role not in {"admin", "enterprise_owner", "finance_admin"}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("costing_write_forbidden", status_code=403)
    # 成本配置要求企业账户，系统账户没有企业计价归属。
    if account.scope != "enterprise" or account.enterprise_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("enterprise_provider_account_required")
    # profile.version 必须是对象，作为 CostVersionCreate 的输入。
    if not isinstance(profile, dict) or not isinstance(profile.get("version"), dict):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SupplyApiError(
            "invalid_request",
            "cost_profile.version must be an object",
            status_code=400,
        )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 先校验版本，再按可选 rate_line 解析费率行；任一 Pydantic 错误都结束保存。
        version_input = CostVersionCreate.model_validate(profile["version"])
        # 准备 rate_line_input，作为当前流程的中间状态或输出数据。
        rate_line_input = (
            CostRateLineCreate.model_validate(profile["rate_line"]) if profile.get("rate_line") is not None else None
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValidationError as exc:
        # 将结构校验错误包装为供应 API 的稳定 invalid_request。
        raise SupplyApiError("invalid_request", str(exc), status_code=400) from exc
    # 调用 int 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id = int(account.enterprise_id)
    # 调用 create_cost_version_draft 获取 version，供后续业务分支继续处理。
    version = await create_cost_version_draft(
        db,
        account=account,
        enterprise_id=enterprise_id,
        payload=version_input.model_dump(),
        created_by_user_id=current_user.id,
    )
    # dimension_rates 计价必须提供 rate_line，其他策略不接受多余费率行。
    if version.pricing_strategy == "dimension_rates":
        # 缺少费率行时不能发布不完整的成本版本。
        if rate_line_input is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("provider_cost_rate_lines_missing")
        # 调用 create_cost_rate_line 完成当前阶段的外部交互或状态处理。
        await create_cost_rate_line(
            db,
            version=version,
            enterprise_id=enterprise_id,
            payload=rate_line_input.model_dump(),
        )
    # 根据 rate_line_input is not None 选择对应业务分支。
    elif rate_line_input is not None:
        # 非 dimension_rates 携带 rate_line 表示请求组合不合法。
        raise SupplyApiError(
            "invalid_request",
            "cost_profile.rate_line requires dimension_rates pricing",
            status_code=400,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await publish_cost_version_draft(
        db,
        version=version,
        account_id=int(account.id),
        approved_by_user_id=current_user.id,
        supersede_active=bool(profile.get("supersede_active", False)),
    )


# 业务意图：将稳定的订阅产品选择解析为最新已发布版本并绑定账户。
async def _bind_account_product(
    db: AsyncSession,
    *,
    account: ProviderAccount,
    product_id: int,
    activation_mode: str,
    current_user: User,
    billing_timezone: str | None = None,
    recognition_method: str | None = None,
    recognition_proration_basis: str | None = None,
) -> ProviderAccountCostVersion:
    """将稳定的订阅产品选择解析为最新已发布版本并绑定账户。"""
    # 系统账户没有企业产品作用域，不能绑定订阅产品。
    if account.enterprise_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SubscriptionProductError(
            "subscription_product_enterprise_account_required",
            status_code=400,
        )
    # 调用 SubscriptionProductService 获取 service，供后续业务分支继续处理。
    service = SubscriptionProductService(db)
    # 调用 product 获取 product，供后续业务分支继续处理。
    product = await service.product(product_id, enterprise_id=int(account.enterprise_id))
    # 调用 latest_published_version 获取 version，供后续业务分支继续处理。
    version = await service.latest_published_version(
        int(product.id),
        enterprise_id=int(account.enterprise_id),
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await service.bind_account(
        account,
        product,
        version,
        user_id=int(current_user.id),
        activation_mode=activation_mode,
        at=utc_now(),
        billing_timezone=billing_timezone,
        recognition_method=recognition_method,
        recognition_proration_basis=recognition_proration_basis,
    )


# 准备 _ACCOUNT_LIST_WINDOW_FIELDS，作为当前流程的中间状态或输出数据。
_ACCOUNT_LIST_WINDOW_FIELDS = (
    "window_type",
    "native_resource_code",
    "remaining_value",
    "limit_value",
    "used_value",
    "utilization",
    "unit",
    "reset_at",
    # 展示必须使用通用字段映射的原值元数据。
    "attributes",
    "observed_at",
    "stale_at",
    "status",
    "quality",
)


# 业务意图：压缩额度窗口，供账号列表进度条预览。
def _quota_window_preview(window: AccountQuotaWindow) -> dict:
    """压缩额度窗口，供账号列表进度条预览。"""
    # 调用 _public 获取 payload，供后续业务分支继续处理。
    payload = _public(window)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {name: payload.get(name) for name in _ACCOUNT_LIST_WINDOW_FIELDS}


# 业务意图：导出当前页账号，并批量挂上额度窗口与 API Key 元数据，避免列表 N+1。
# enterprise_id 仅用于共享系统账号的统计边界，企业账号始终使用自身归属。
async def _account_list_items(
    db: AsyncSession, rows: list[ProviderAccount], enterprise_id: int | None = None
) -> list[dict]:
    """导出当前页账号，并批量挂上额度窗口与 API Key 元数据，避免列表 N+1。"""
    # 准备 credential_map，作为当前流程的中间状态或输出数据。
    credential_map: dict[int, ProviderApiKeyCredential] = {}
    # 准备 provider_names，作为当前流程的中间状态或输出数据。
    provider_names: dict[int, str] = {}
    # 准备 provider_types，作为当前流程的中间状态或输出数据。
    provider_types: dict[int, str] = {}
    # 有当前页账户时批量查询凭据/供应商信息，避免每个账户单独发起查询。
    if rows:
        # 调用 api_key_credentials_by_id 获取 credential_map，供后续业务分支继续处理。
        credential_map = await api_key_credentials_by_id(
            db,
            [int(row.credential_id) for row in rows if row.credential_id is not None],
        )
        # 准备 provider_ids，作为当前流程的中间状态或输出数据。
        provider_ids = {int(row.provider_id) for row in rows if row.provider_id is not None}
        # 只有存在供应商 ID 时才执行供应商名称/类型查询。
        if provider_ids:
            # 调用 list 获取 provider_rows，供后续业务分支继续处理。
            provider_rows = list(
                (
                    await db.execute(
                        select(Provider.id, Provider.name, Provider.provider_type).where(Provider.id.in_(provider_ids))
                    )
                ).all()
            )
            # 准备 provider_names，作为当前流程的中间状态或输出数据。
            provider_names = {int(provider_id): name for provider_id, name, _ in provider_rows}
            # 准备 provider_types，作为当前流程的中间状态或输出数据。
            provider_types = {int(provider_id): kind for provider_id, _, kind in provider_rows}
    # 准备 items，作为当前流程的中间状态或输出数据。
    items = [
        _account_public(
            row,
            credential=credential_map.get(int(row.credential_id)) if row.credential_id is not None else None,
            provider_name=provider_names.get(int(row.provider_id)) if row.provider_id is not None else None,
            provider_type=provider_types.get(int(row.provider_id)) if row.provider_id is not None else None,
        )
        for row in rows
    ]
    # 空列表不需要后续窗口/订阅查询，直接返回批量结果。
    if not rows:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return items
    # 调用 db_datetime 获取 now，供后续业务分支继续处理。
    now = db_datetime(utc_now())
    # 准备 account_ids，作为当前流程的中间状态或输出数据。
    account_ids = [int(row.id) for row in rows]
    # 调用 any 获取 has_subscription_bindings，供后续业务分支继续处理。
    has_subscription_bindings = any(row.subscription_product_id is not None for row in rows)
    # 准备 cost_versions，作为当前流程的中间状态或输出数据。
    cost_versions = (
        list(
            (
                await db.execute(
                    select(ProviderAccountCostVersion)
                    .where(
                        ProviderAccountCostVersion.provider_account_id.in_(account_ids),
                        ProviderAccountCostVersion.status == "active",
                        ProviderAccountCostVersion.subscription_product_version_id.is_not(None),
                    )
                    .order_by(
                        ProviderAccountCostVersion.provider_account_id,
                        ProviderAccountCostVersion.effective_from,
                        ProviderAccountCostVersion.version_no,
                    )
                )
            )
            .scalars()
            .all()
        )
        # 没有任何订阅绑定时跳过成本版本查询。
        if has_subscription_bindings
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else []
    )
    # 准备 product_version_ids，作为当前流程的中间状态或输出数据。
    product_version_ids = {
        int(version.subscription_product_version_id)
        for version in cost_versions
        if version.subscription_product_version_id is not None
    }
    # 准备 product_versions，作为当前流程的中间状态或输出数据。
    product_versions = (
        list(
            (
                await db.execute(
                    select(ProviderSubscriptionProductVersion).where(
                        ProviderSubscriptionProductVersion.id.in_(product_version_ids)
                    )
                )
            )
            .scalars()
            .all()
            # 没有成本版本引用时不执行空 IN 查询。
        )
        if product_version_ids
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else []
    )
    # 准备 product_versions_by_id，作为当前流程的中间状态或输出数据。
    product_versions_by_id = {int(version.id): version for version in product_versions}
    # 准备 product_ids，作为当前流程的中间状态或输出数据。
    product_ids = {int(row.subscription_product_id) for row in rows if row.subscription_product_id is not None} | {
        int(version.product_id) for version in product_versions
    }
    # 准备 products，作为当前流程的中间状态或输出数据。
    products = (
        list(
            (
                await db.execute(
                    select(ProviderSubscriptionProduct).where(ProviderSubscriptionProduct.id.in_(product_ids))
                )
            )
            .scalars()
            .all()
        )
        # 没有关联产品 ID 时直接使用空产品集合。
        if product_ids
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else []
    )
    # 准备 products_by_id，作为当前流程的中间状态或输出数据。
    products_by_id = {int(product.id): product for product in products}
    # 准备 costs_by_account，作为当前流程的中间状态或输出数据。
    costs_by_account: dict[int, list[ProviderAccountCostVersion]] = {account_id: [] for account_id in account_ids}
    # 将成本版本按账户预分组，后续组装当前/待生效版本时无需重复扫描全量。
    for cost_version in cost_versions:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        costs_by_account.setdefault(int(cost_version.provider_account_id), []).append(cost_version)

    # 业务意图：处理 方法 product_version_payload 对应的领域操作、校验或转换。
    def product_version_payload(cost_version: ProviderAccountCostVersion | None) -> dict | None:
        # 无成本版本或未绑定产品版本时没有可展示的订阅版本。
        """处理 方法 product_version_payload 对应的领域操作、校验或转换。"""
        # 根据 cost_version is None or cost_version.subscription_product_version_id is None 选择对应业务分支。
        if cost_version is None or cost_version.subscription_product_version_id is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 调用 get 获取 product_version，供后续业务分支继续处理。
        product_version = product_versions_by_id.get(int(cost_version.subscription_product_version_id))
        # 关联产品版本缺失时返回 None，避免构造不完整的版本 DTO。
        if product_version is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 调用 get 获取 product，供后续业务分支继续处理。
        product = products_by_id.get(int(product_version.product_id))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "cost_version_id": int(cost_version.id),
            "effective_from": cost_version.effective_from,
            "product_id": int(product_version.product_id),
            "product_code": product.code if product is not None else None,
            "product_name": product.name if product is not None else None,
            "product_version_id": int(product_version.id),
            "product_version_no": int(product_version.version_no),
            "subscription_amount": format(Decimal(product_version.subscription_amount), "f"),
            "payment_currency": product_version.payment_currency,
        }

    # 逐账户补充配置产品、当前有效版本和未来待生效版本。
    for item in items:
        # 调用 int 获取 account_id，供后续业务分支继续处理。
        account_id = int(item["id"])
        # 调用 next 获取 account，供后续业务分支继续处理。
        account = next(row for row in rows if int(row.id) == account_id)
        # 准备 configured_product，作为当前流程的中间状态或输出数据。
        configured_product = (
            products_by_id.get(int(account.subscription_product_id))
            if account.subscription_product_id is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 调用 get 获取 versions，供后续业务分支继续处理。
        versions = costs_by_account.get(account_id, [])
        # 调用 next 获取 current，供后续业务分支继续处理。
        current = next(
            (
                version
                for version in reversed(versions)
                if version.effective_from <= now and (version.effective_to is None or version.effective_to > now)
            ),
            None,
        )
        # pending 只选择尚未生效的最早成本版本。
        pending = next((version for version in versions if version.effective_from > now), None)
        # 准备 item['subscription_product']，作为当前流程的中间状态或输出数据。
        item["subscription_product"] = (
            {
                "id": int(configured_product.id),
                "code": configured_product.code,
                "name": configured_product.name,
            }
            if configured_product is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 调用 product_version_payload 获取 item['current_subscription_version']，供后续业务分支继续处理。
        item["current_subscription_version"] = product_version_payload(current)
        # 调用 product_version_payload 获取 item['pending_subscription_version']，供后续业务分支继续处理。
        item["pending_subscription_version"] = product_version_payload(pending)
    # 调用 list 获取 windows，供后续业务分支继续处理。
    windows = list(
        (
            await db.execute(
                select(AccountQuotaWindow)
                .where(AccountQuotaWindow.account_id.in_([row.id for row in rows]))
                .order_by(
                    AccountQuotaWindow.account_id,
                    AccountQuotaWindow.window_type,
                    AccountQuotaWindow.native_resource_code,
                )
            )
        )
        .scalars()
        .all()
    )
    # 准备 grouped，作为当前流程的中间状态或输出数据。
    grouped: dict[int, list[dict]] = {int(row.id): [] for row in rows}
    # 先按 account_id 聚合窗口预览，再回填每个列表项。
    for window in windows:
        # 每个窗口只进入其账户对应的列表，缺失账户键时 setdefault 会建立空分组。
        grouped.setdefault(int(window.account_id), []).append(_quota_window_preview(window))
    # 遍历 items，逐项执行当前集合的处理逻辑。
    for item in items:
        # 没有窗口的账户回填空数组，保证列表响应字段形状一致。
        item["quota_windows"] = grouped.get(int(item["id"]), [])
    # 列表只读取快照；本平台调用统计在打开右侧详情时按需查询。
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return items


# 业务意图：在一个企业自有产品作用域内物化供应商预设。
async def _materialize_builtin_subscription_products(
    db: AsyncSession,
    *,
    provider: Provider,
    descriptor: BuiltinProviderDescriptor,
    enterprise_id: int,
    current_user: User,
) -> None:
    """在一个企业自有产品作用域内物化供应商预设。"""

    # 调用 SubscriptionProductService 获取 service，供后续业务分支继续处理。
    service = SubscriptionProductService(db)
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key = f"enterprise:{enterprise_id}"
    # 每个预设只创建一份 active 产品；已存在时保留现有产品并继续检查下一个预设。
    for preset in descriptor.subscription_presets:
        # 调用 scalar 获取 product，供后续业务分支继续处理。
        product = await db.scalar(
            select(ProviderSubscriptionProduct).where(
                ProviderSubscriptionProduct.enterprise_id == enterprise_id,
                ProviderSubscriptionProduct.scope_key == scope_key,
                ProviderSubscriptionProduct.provider_id == provider.id,
                ProviderSubscriptionProduct.provider_scope_key == provider.scope_key,
                ProviderSubscriptionProduct.builtin_product_code == preset.code,
                ProviderSubscriptionProduct.status == "active",
            )
        )
        # 已有 active 内置产品表示该预设已物化，跳过创建以保持幂等。
        if product is not None:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 create_product 获取 product，供后续业务分支继续处理。
        product = await service.create_product(
            enterprise_id=enterprise_id,
            provider_id=int(provider.id),
            code=preset.code,
            name=preset.name,
            description=None,
            user_id=int(current_user.id),
            builtin_product_code=preset.code,
        )
        # 调用 create_version 获取 version，供后续业务分支继续处理。
        version = await service.create_version(
            product,
            payload={
                "subscription_amount": preset.subscription_amount,
                "payment_currency": preset.payment_currency,
                "billing_interval": preset.billing_interval,
                "billing_interval_count": preset.billing_interval_count,
            },
            user_id=int(current_user.id),
        )
        # 调用 publish_version 完成当前阶段的外部交互或状态处理。
        await service.publish_version(
            product,
            version,
            user_id=int(current_user.id),
            published_at=utc_now(),
            activation_mode="next_cycle",
            apply_to_all_accounts=False,
        )


# 业务意图：为一个内置供应商创建声明的配额源和订阅资产。
async def _materialize_builtin_provider_assets(
    db: AsyncSession,
    *,
    provider: Provider,
    descriptor: BuiltinProviderDescriptor,
    current_user: User,
) -> None:
    """为一个内置供应商创建声明的配额源和订阅资产。"""

    # 为企业供应商物化模板副本，内置模板本身不能执行。
    if descriptor.quota_source_preset_code and provider.enterprise_id is not None:
        # 调用 _source_definition 获取 definition，供后续业务分支继续处理。
        definition = _source_definition(
            {
                "preset_code": descriptor.quota_source_preset_code,
                "name": f"{descriptor.name} official balance",
            },
            int(provider.id),
            1,
        )
        # 准备 request_definition，作为当前流程的中间状态或输出数据。
        request_definition = definition.request
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(
            ProviderQuotaSource(
                enterprise_id=provider.enterprise_id,
                scope=provider.scope,
                scope_key=provider.scope_key,
                provider_id=int(provider.id),
                provider_scope_key=provider.scope_key,
                name=definition.name,
                preset_code=descriptor.quota_source_preset_code,
                resource_mode=definition.resource_mode.value,
                acquisition_mode=definition.acquisition_mode.value,
                auth_scheme=(
                    request_definition.auth_scheme.value
                    if request_definition is not None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else QuotaAuthScheme.NONE.value
                ),
                request_config=(
                    {
                        "method": request_definition.method,
                        "url": request_definition.url,
                        "headers": dict(request_definition.headers),
                        "approved_ips": [],
                    }
                    if request_definition is not None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else {}
                ),
                response_mapping=dict(definition.response_mapping),
                host_allowlist={"hosts": sorted(definition.host_allowlist)},
                timeout_ms=definition.timeout_ms,
                max_response_bytes=definition.max_response_bytes,
                poll_enabled=definition.poll_policy.poll_enabled,
                poll_interval_seconds=definition.poll_policy.interval_seconds,
                freshness_grace_seconds=definition.poll_policy.freshness_grace_seconds,
                failure_retry_min_seconds=definition.poll_policy.failure_retry_min_seconds,
                failure_retry_max_seconds=definition.poll_policy.failure_retry_max_seconds,
                jitter_ratio=definition.poll_policy.jitter_ratio,
                verification_status="untested",
                is_default=True,
                enabled=False,
                version=1,
            )
        )
    # 企业级 provider 需要同步物化企业订阅产品；系统 provider 没有企业产品作用域。
    if provider.enterprise_id is not None:
        # 调用 _materialize_builtin_subscription_products 完成当前阶段的外部交互或状态处理。
        await _materialize_builtin_subscription_products(
            db,
            provider=provider,
            descriptor=descriptor,
            enterprise_id=int(provider.enterprise_id),
            current_user=current_user,
        )


# 业务意图：在内置声明明确且支持查询时返回官方配额源。
async def _default_builtin_quota_source(
    db: AsyncSession,
    provider: Provider,
    enterprise_id: int | None = None,
) -> ProviderQuotaSource | None:
    """选择当前企业为该供应商指定的默认配置。"""

    # 默认项来自企业配置；不再把内置模板当成可执行来源。
    owner = enterprise_id or provider.enterprise_id
    # 根据 owner 识别可提前完成的路径，避免继续执行后续步骤
    if owner is None:
        # 将 此分支约定的值 交还调用方，作为 _default_builtin_quota_source 的处理结果
        return None
    # 默认查询不跨企业，系统供应商目录也只能绑定当前企业的配置。
    return (
        (
            await db.execute(
                select(ProviderQuotaSource)
                .where(
                    ProviderQuotaSource.provider_id == provider.id,
                    ProviderQuotaSource.scope_key == f"enterprise:{owner}",
                    ProviderQuotaSource.is_default.is_(True),
                    ProviderQuotaSource.scope == "enterprise",
                )
                .order_by(ProviderQuotaSource.id)
            )
        )
        .scalars()
        .first()
    )


# 业务意图：自动选择或按需物化企业唯一的内置订阅产品。
async def _default_builtin_subscription_product_id(
    db: AsyncSession,
    provider: Provider,
    *,
    enterprise_id: int | None = None,
    current_user: User | None = None,
) -> int | None:
    """自动选择或按需物化企业唯一的内置订阅产品。"""

    # 调用 descriptor_for_provider 获取 descriptor，供后续业务分支继续处理。
    descriptor = descriptor_for_provider(provider)
    # 只有声明了恰好一个订阅预设的 provider 才能自动选择。
    if (
        descriptor is None
        or not descriptor.supports(ProviderCapability.SUBSCRIPTION_PRESET)
        or len(descriptor.subscription_presets) != 1
    ):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 准备 target_enterprise_id，作为当前流程的中间状态或输出数据。
    target_enterprise_id = enterprise_id or provider.enterprise_id
    # 目标企业缺失时无法构造产品 scope，直接返回无默认产品。
    if target_enterprise_id is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 准备 target_scope_key，作为当前流程的中间状态或输出数据。
    target_scope_key = f"enterprise:{target_enterprise_id}"
    # 调用 scalar 获取 product，供后续业务分支继续处理。
    product = await db.scalar(
        select(ProviderSubscriptionProduct).where(
            ProviderSubscriptionProduct.enterprise_id == target_enterprise_id,
            ProviderSubscriptionProduct.scope_key == target_scope_key,
            ProviderSubscriptionProduct.provider_id == provider.id,
            ProviderSubscriptionProduct.provider_scope_key == provider.scope_key,
            ProviderSubscriptionProduct.builtin_product_code == descriptor.subscription_presets[0].code,
            ProviderSubscriptionProduct.status == "active",
        )
    )
    # 未找到 active 产品时，要求调用方提供用户上下文以执行审计化物化。
    if product is None:
        # 后台/内部调用没有用户上下文时拒绝静默创建产品。
        if current_user is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SupplyApiError(
                "builtin_subscription_product_materialization_context_missing",
                "a user context is required to materialize a built-in subscription product",
                status_code=503,
            )
        # 调用 _materialize_builtin_subscription_products 完成当前阶段的外部交互或状态处理。
        await _materialize_builtin_subscription_products(
            db,
            provider=provider,
            descriptor=descriptor,
            enterprise_id=int(target_enterprise_id),
            current_user=current_user,
        )
        # 物化后再次查询，只有数据库中的 active 产品才作为绑定目标返回。
        product = await db.scalar(
            select(ProviderSubscriptionProduct).where(
                ProviderSubscriptionProduct.enterprise_id == target_enterprise_id,
                ProviderSubscriptionProduct.scope_key == target_scope_key,
                ProviderSubscriptionProduct.provider_id == provider.id,
                ProviderSubscriptionProduct.provider_scope_key == provider.scope_key,
                ProviderSubscriptionProduct.builtin_product_code == descriptor.subscription_presets[0].code,
                ProviderSubscriptionProduct.status == "active",
            )
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(product.id) if product is not None else None


# 业务意图：列出管理表单可用的声明式内置供应商选项。
@router.get("/providers/builtin-presets")
async def list_builtin_provider_presets(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """列出管理表单可用的声明式内置供应商选项。"""

    # 清理不再需要的状态或资源，避免残留影响后续流程。
    del current_user
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, {"items": list(public_builtin_providers())})


# 业务意图：列出供应商。
@router.get("/providers")
async def list_providers(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    scope: str | None = Query(None, pattern="^(system|enterprise)$"),
    status: str | None = Query(None),
    keyword: str = "",
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """列出供应商。

    权限要求：供应读。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, enterprise_id, required=False)
        # 调用 list 获取 conditions，供后续业务分支继续处理。
        conditions = list(_catalog_scope(Provider, owner))
        # scope/status/keyword 仅在传入时追加，缺省保留当前可见 provider 集合。
        # scope 过滤只在显式传入时加入，空值表示不过滤 system/enterprise。
        if scope is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(Provider.scope == scope)
        # status 过滤只在非空时加入，缺省保留所有可见状态。
        if status:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(Provider.status == status)
        # 调用 strip 获取 normalized_keyword，供后续业务分支继续处理。
        normalized_keyword = keyword.strip()
        # 去除首尾空白后再执行名称/code 模糊匹配。
        if normalized_keyword:
            # 准备 pattern，作为当前流程的中间状态或输出数据。
            pattern = f"%{normalized_keyword}%"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(or_(Provider.name.like(pattern), Provider.code.like(pattern)))
        # 调用 int 获取 total，供后续业务分支继续处理。
        total = int(await db.scalar(select(func.count()).select_from(Provider).where(*conditions)) or 0)
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(Provider)
                    .where(*conditions)
                    .order_by(Provider.id)
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            {"items": [_public(row) for row in rows], "page": page, "per_page": per_page, "total": total},
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 列表查询异常统一映射为 provider list 错误，避免暴露 SQL 细节。
        return _error(request, getattr(exc, "code", "provider_list_failed"), str(exc), getattr(exc, "status_code", 400))


# 业务意图：创建供应商。
@router.post("/providers")
async def create_provider(
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建供应商。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # provider 创建需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key = ""
    # 准备 provider_code，作为当前流程的中间状态或输出数据。
    provider_code = ""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 根据 body.get('scope', 'enterprise') != 'enterprise' 选择对应业务分支。
        if body.get("scope", "enterprise") != "enterprise":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "provider_enterprise_required", "providers must belong to an enterprise", 400)
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.get("enterprise_id"))
        # 准备 scope，作为当前流程的中间状态或输出数据。
        scope = "enterprise"
        # 准备 scope_key，作为当前流程的中间状态或输出数据。
        scope_key = f"enterprise:{owner}"
        # 调用 get 获取 builtin_code，供后续业务分支继续处理。
        builtin_code = body.get("builtin_provider_code")
        # 准备 descriptor，作为当前流程的中间状态或输出数据。
        descriptor = builtin_provider(str(builtin_code)) if builtin_code is not None else None
        # 指定 builtin code 却找不到声明时立即结束，不构造半成品 provider。
        if builtin_code is not None and descriptor is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(
                request,
                "builtin_provider_not_found",
                "built-in provider preset was not found",
                400,
            )
        # 准备 provider_code，作为当前流程的中间状态或输出数据。
        provider_code = (
            descriptor.provider_code if descriptor is not None else _text(body.get("code"), "code", maximum=64) or ""
        )
        # 调用 scalar_one_or_none 获取 existing，供后续业务分支继续处理。
        existing = (
            await db.execute(select(Provider).where(Provider.scope_key == scope_key, Provider.code == provider_code))
        ).scalar_one_or_none()
        # scope/code 唯一键已存在时回滚并结束为冲突。
        if existing is not None:
            # 调用 rollback 完成当前阶段的外部交互或状态处理。
            await db.rollback()
            # 调用 warning 完成当前阶段的外部交互或状态处理。
            logger.warning(
                "provider create conflict scope_key=%s code=%s error_type=existing",
                scope_key,
                provider_code,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(
                request,
                "provider_code_exists",
                "provider code already exists in this scope",
                409,
            )
        # 准备 provider_type，作为当前流程的中间状态或输出数据。
        provider_type = (
            descriptor.provider_type
            if descriptor is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else _text(body.get("provider_type"), "provider_type", maximum=64)
        )
        # 自定义 provider 只允许通用 OpenAI/Anthropic 协议，其他类型必须使用内置 descriptor。
        if descriptor is None and provider_type not in {"openai_api", "anthropic_api"}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(
                request,
                "provider_type_invalid",
                "custom providers must use a generic OpenAI or Anthropic protocol",
                400,
            )

        # 复用共享边界 app.domains.accounting.protocol_headers，避免在本模块复制其规则
        from app.domains.accounting.protocol_headers import validate_protocol_headers

        # 依据 isinstance、dict、body.get 区分处理路径，保证 create_provider 只执行适用分支
        if isinstance(body.get("adapter_config"), dict) and "protocol_headers" in body["adapter_config"]:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 调用 validate_protocol_headers 完成 create_provider 此阶段的边界操作
                validate_protocol_headers(body["adapter_config"]["protocol_headers"])
            # 捕获此处列出的异常，按该分支的规则处理失败
            except ValueError:
                # 将 _error、request 交还调用方，作为 create_provider 的处理结果
                return _error(
                    request, "invalid_protocol_headers_config", "invalid protocol capability configuration", 400
                )
        # 调用 Provider 获取 model，供后续业务分支继续处理。
        model = Provider(
            enterprise_id=owner,
            scope=scope,
            scope_key=scope_key,
            code=provider_code,
            name=(descriptor.name if descriptor is not None else _text(body.get("name"), "name", maximum=128)),
            api_base_url=(
                descriptor.api_base_url
                if descriptor is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else _text(body.get("api_base_url"), "api_base_url", maximum=512)
            ),
            provider_type=provider_type,
            builtin_provider_code=(descriptor.code if descriptor is not None else None),
            adapter_config=(
                {
                    **(body.get("adapter_config") or {}),
                    "supported_protocols": list(descriptor.protocols),
                }
                if descriptor is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else body.get("adapter_config") or {}
            ),
            request_timeout_ms=int(body.get("request_timeout_ms", 30000)),
            status=str(body.get("status") or "active"),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(model)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 ensure_default_pool 获取 default_pool，供后续业务分支继续处理。
        default_pool = await ensure_default_pool(db, model)
        # 内置 provider 还需物化其声明的配额源/订阅产品资产。
        if descriptor is not None:
            # 调用 _materialize_builtin_provider_assets 完成当前阶段的外部交互或状态处理。
            await _materialize_builtin_provider_assets(
                db,
                provider=model,
                descriptor=descriptor,
                current_user=current_user,
            )
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(model)
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(default_pool)
        # 调用 _public 获取 payload，供后续业务分支继续处理。
        payload = _public(model)
        # 调用 _public 获取 payload['default_pool']，供后续业务分支继续处理。
        payload["default_pool"] = _public(default_pool)
        # 调用 _response 获取 response，供后续业务分支继续处理。
        response = _response(request, payload, status_code=201)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except IntegrityError as exc:
        # 解析唯一约束错误；仅 provider scope/code 冲突映射为可重试的 409。
        await db.rollback()
        # 调用 getattr 获取 original，供后续业务分支继续处理。
        original = getattr(exc, "orig", exc)
        # 调用 lower 获取 error_text，供后续业务分支继续处理。
        error_text = str(original).lower()
        # 调用 lower 获取 statement，供后续业务分支继续处理。
        statement = str(getattr(exc, "statement", "") or "").lower()
        # 调用 getattr 获取 original_args，供后续业务分支继续处理。
        original_args = getattr(original, "args", ())
        # 准备 duplicate_provider，作为当前流程的中间状态或输出数据。
        duplicate_provider = (
            "uq_providers_scope_code" in error_text
            or ("duplicate" in error_text and "insert into providers" in statement)
            or ("unique constraint failed" in error_text and "providers" in error_text)
            or (original_args and original_args[0] == 1062 and "insert into providers" in statement)
        )
        # 根据数据库错误文本判断是否确认为 provider code 重复。
        if duplicate_provider:
            # 调用 warning 完成当前阶段的外部交互或状态处理。
            logger.warning(
                "provider create conflict scope_key=%s code=%s error_type=%s",
                scope_key,
                provider_code,
                type(original).__name__,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(
                request,
                "provider_code_exists",
                "provider code already exists in this scope",
                409,
            )
        # 调用 error 完成当前阶段的外部交互或状态处理。
        logger.error(
            "provider create integrity failure scope_key=%s code=%s error_type=%s",
            scope_key,
            provider_code,
            type(original).__name__,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_create_failed", "provider creation failed", 500)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 其他创建异常回滚，并保留稳定 code/status（缺省为通用失败）。
        await db.rollback()
        # 调用 error 完成当前阶段的外部交互或状态处理。
        logger.error(
            "provider create failed scope_key=%s code=%s error_type=%s",
            scope_key,
            provider_code,
            type(exc).__name__,
        )
        # 调用 getattr 获取 error_code，供后续业务分支继续处理。
        error_code = getattr(exc, "code", None)
        # 调用 getattr 获取 status_code，供后续业务分支继续处理。
        status_code = getattr(exc, "status_code", None)
        # 根据 isinstance(error_code, str) and isinstance(status_code, int) 选择对应业务分支。
        if isinstance(error_code, str) and isinstance(status_code, int):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, error_code, str(exc), status_code)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_create_failed", "provider creation failed", 500)


# 业务意图：更新供应商元数据/状态。
@router.patch("/providers/{provider_id}")
async def update_provider(
    provider_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """更新供应商元数据/状态。

    权限要求：配置管理角色。

    Args:
        provider_id: 供应商 ID。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # provider 更新需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, body.get("enterprise_id"), required=False)
    # 调用 scalar_one_or_none 获取 provider，供后续业务分支继续处理。
    provider = (
        await db.execute(select(Provider).where(Provider.id == provider_id, *_catalog_scope(Provider, owner)))
    ).scalar_one_or_none()
    # provider 不存在、不可见或是非 admin 访问的系统 provider 时统一 not_found。
    if provider is None or (provider.scope == "system" and not _is_admin(current_user)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_not_found", "provider was not found", 404)
    # 只更新请求中出现的允许字段，保持其他 provider 元数据不变。
    for field in ("name", "api_base_url", "request_timeout_ms", "status"):
        # 根据 field in body 选择对应业务分支。
        if field in body:
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            setattr(provider, field, body[field])
    # adapter_config 只有在提交对象时覆盖，其他类型不进入更新分支。
    if "adapter_config" in body and isinstance(body["adapter_config"], dict):
        # 准备 provider.adapter_config，作为当前流程的中间状态或输出数据。
        from app.domains.accounting.protocol_headers import validate_protocol_headers

        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 调用 validate_protocol_headers 完成 update_provider 此阶段的边界操作
            validate_protocol_headers(body["adapter_config"].get("protocol_headers"))
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ValueError:
            # 将 _error、request 交还调用方，作为 update_provider 的处理结果
            return _error(request, "invalid_protocol_headers_config", "invalid protocol capability configuration", 400)
        # 保存 provider.adapter_config 的阶段状态，供 update_provider 后续判断与输出复用
        provider.adapter_config = body["adapter_config"]
    # 准备 provider.version，作为当前流程的中间状态或输出数据。
    provider.version += 1
    # 调用 _commit 完成当前阶段的外部交互或状态处理。
    await _commit(db, provider)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, _public(provider))


# 业务意图：删除供应商（需满足无账户等约束）。
@router.delete("/providers/{provider_id}")
async def delete_provider(
    provider_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """删除供应商（需满足无账户等约束）。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 删除 provider 需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 scalar_one_or_none 获取 provider，供后续业务分支继续处理。
    provider = (
        await db.execute(select(Provider).where(Provider.id == provider_id, *_catalog_scope(Provider, owner)))
    ).scalar_one_or_none()
    # provider 不存在、不可见或系统资源越权时不执行删除。
    if provider is None or (provider.scope == "system" and not _is_admin(current_user)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_not_found", "provider was not found", 404)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 空预设附带的默认池和来源可随配置删除；任何业务引用都会回滚整个事务。
        if await db.scalar(select(ProviderAccount.id).where(ProviderAccount.provider_id == provider_id).limit(1)):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "provider_in_use", "provider still has accounts", 409)
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await db.execute(
            delete(AccountPool).where(AccountPool.provider_id == provider_id, AccountPool.code == "default")
        )
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await db.execute(delete(ProviderQuotaSource).where(ProviderQuotaSource.provider_id == provider_id))
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await db.execute(delete(ProviderModel).where(ProviderModel.provider_id == provider_id))
        # 调用 delete 完成当前阶段的外部交互或状态处理。
        await db.delete(provider)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, {"id": provider_id, "deleted": True})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except IntegrityError:
        # 引用约束冲突回滚删除，并提示调用方先迁移/解绑下游资源。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(
            request,
            "provider_in_use",
            "delete or move this provider's accounts, pools, quota sources, and policies first",
            409,
        )


# 业务意图：列出供应商账户。
@router.get("/provider-accounts")
async def list_provider_accounts(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    scope: str | None = Query(None, pattern="^(system|enterprise)$"),
    provider_id: int | None = Query(None, gt=0),
    availability_mode: str | None = Query(None),
    auth_scheme: str | None = Query(None, pattern="^(api_key|none)$"),
    manual_status: str | None = None,
    keyword: str = "",
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """列出供应商账户。

    权限要求：供应读。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 list 获取 conditions，供后续业务分支继续处理。
    conditions = list(_catalog_scope(ProviderAccount, owner))
    # 每个可选筛选字段仅在提供时追加，缺省返回当前 scope 的全部账户。
    # scope 只在调用方指定时限制账户归属，否则沿用 catalog scope。
    if scope is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAccount.scope == scope)
    # provider_id 为正值时限定供应商；缺省不缩小账户集合。
    if provider_id:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAccount.provider_id == provider_id)
    # availability_mode 非空时限定供应可用性模式。
    if availability_mode:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAccount.availability_mode == availability_mode)
    # auth_scheme 非空时限定是否使用 API Key 认证。
    if auth_scheme:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAccount.auth_scheme == auth_scheme)
    # manual_status 非空时限定人工启停/重新认证状态。
    if manual_status:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ProviderAccount.manual_status == manual_status)
    # 调用 strip 获取 normalized_keyword，供后续业务分支继续处理。
    normalized_keyword = keyword.strip()
    # 关键字同时匹配账户标签和订阅产品名称/code。
    if normalized_keyword:
        # 准备 pattern，作为当前流程的中间状态或输出数据。
        pattern = f"%{normalized_keyword}%"
        # 调用 where 获取 product_ids，供后续业务分支继续处理。
        product_ids = select(ProviderSubscriptionProduct.id).where(
            ProviderSubscriptionProduct.name.like(pattern) | ProviderSubscriptionProduct.code.like(pattern)
        )
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(
            or_(
                ProviderAccount.account_label.like(pattern),
                ProviderAccount.subscription_product_id.in_(product_ids),
            )
        )
    # 调用 int 获取 total，供后续业务分支继续处理。
    total = int(await db.scalar(select(func.count()).select_from(ProviderAccount).where(*conditions)) or 0)
    # 调用 list 获取 rows，供后续业务分支继续处理。
    rows = list(
        (
            await db.execute(
                select(ProviderAccount)
                .where(*conditions)
                .order_by(ProviderAccount.id)
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .scalars()
        .all()
    )

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(
        request,
        {
            # 共享系统资源只显示当前筛选企业的请求，禁止跨企业累计。
            "items": await _account_list_items(db, rows, owner),
            "page": page,
            "per_page": per_page,
            "total": total,
        },
    )


# 业务意图：解析允许用于目标资源作用域的供应商。
async def _available_provider(
    db: AsyncSession,
    *,
    provider_id: int,
    enterprise_id: int | None,
    resource_scope: str,
) -> Provider | None:
    """解析允许用于目标资源作用域的供应商。"""

    # 根据 resource_scope == 'enterprise' and enterprise_id is not None 选择对应业务分支。
    if resource_scope == "enterprise" and enterprise_id is not None:
        # 调用 _catalog_scope 获取 scope_conditions，供后续业务分支继续处理。
        scope_conditions = _catalog_scope(Provider, enterprise_id)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 未知资源 scope 或缺少企业 ID 时无法构造安全查询，返回 None。
        return None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        await db.execute(
            select(Provider).where(
                Provider.id == provider_id,
                *scope_conditions,
            )
        )
    ).scalar_one_or_none()


# 业务意图：校验认证前缀长度，并保留 Bearer 等协议所需的末尾空格。
def _api_key_prefix(value: object) -> str | None:
    """校验认证前缀长度，并保留 Bearer 等协议所需的末尾空格。"""
    # 根据 value is None 选择对应业务分支。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 根据 not isinstance(value, str) or len(value) > 32 or (value and (not value.strip())) 选择对应业务分支。
    if not isinstance(value, str) or len(value) > 32 or (value and not value.strip()):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SupplyApiError("invalid_request", "api_key_prefix is invalid", status_code=400)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value or None


# 业务意图：创建供应商账户并可同时创建 API Key 凭证。
@router.post("/provider-accounts")
async def create_provider_account(
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建供应商账户并可同时创建 API Key 凭证。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 账户创建属于配置写操作，非管理角色在创建凭据前结束。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 system_scope，作为当前流程的中间状态或输出数据。
        system_scope = body.get("scope") == "system"
        # 系统账户仅管理员可创建；企业账户继承当前用户/请求企业 scope。
        if system_scope and not _is_admin(current_user):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "permission_denied", "system account management requires administrator access", 403)
        # 准备 owner，作为当前流程的中间状态或输出数据。
        owner = None if system_scope else _enterprise_id(current_user, body.get("enterprise_id"))
        # 准备 scope，作为当前流程的中间状态或输出数据。
        scope = "system" if owner is None else "enterprise"
        # 准备 scope_key，作为当前流程的中间状态或输出数据。
        scope_key = "system" if owner is None else f"enterprise:{owner}"
        # 调用 _available_provider 获取 provider，供后续业务分支继续处理。
        provider = await _available_provider(
            db,
            provider_id=_positive(body.get("provider_id"), "provider_id"),
            enterprise_id=owner,
            resource_scope=scope,
        )
        # provider 不存在或 scope 不匹配时不创建账户。
        if provider is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "provider_not_found", "provider scope does not match account scope", 404)
        # 系统账户必须同时提供零成本原因和用途，作为治理审批依据。
        if system_scope and not all(
            body.get(field) for field in ("system_zero_cost_reason", "system_zero_cost_purpose")
        ):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(
                request,
                "system_zero_cost_approval_required",
                "system account requires zero-cost approval evidence",
                409,
            )
        # 调用 db_datetime 获取 now，供后续业务分支继续处理。
        now = db_datetime(utc_now())
        # 调用 str 获取 requested_auth_scheme，供后续业务分支继续处理。
        requested_auth_scheme = str(body.get("auth_scheme") or "none")
        # 账户认证协议仅接受 api_key/none 两种值。
        if requested_auth_scheme not in {"api_key", "none"}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "invalid_request", "auth_scheme is invalid", 400)
        # 准备 default_quota_source，作为当前流程的中间状态或输出数据。
        default_quota_source = (
            await _default_builtin_quota_source(db, provider, owner)
            if "availability_mode" not in body and "quota_source_id" not in body
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 调用 str 获取 governance_mode，供后续业务分支继续处理。
        governance_mode = str(body.get("governance_mode") or "payg")
        # 调用 get 获取 governance_exemption_reason，供后续业务分支继续处理。
        governance_exemption_reason = body.get("governance_exemption_reason")
        # governance_mode 只能落在已登记的计费/豁免状态。
        if governance_mode not in {"payg", "exempt"}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "invalid_request", "governance_mode is invalid", 400)
        # exempt 模式规范化并要求原因；其他模式拒绝携带豁免原因。
        if governance_mode == "exempt":
            # 调用 _text 获取 governance_exemption_reason，供后续业务分支继续处理。
            governance_exemption_reason = _text(
                governance_exemption_reason,
                "governance_exemption_reason",
                maximum=512,
            )
        # 根据 governance_exemption_reason is not None 选择对应业务分支。
        elif governance_exemption_reason is not None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(
                request,
                "invalid_request",
                "governance_exemption_reason is only valid for exempt mode",
                400,
            )
        # 准备 auth_scheme，作为当前流程的中间状态或输出数据。
        auth_scheme = requested_auth_scheme
        # 准备 credential_id，作为当前流程的中间状态或输出数据。
        credential_id = None
        # 所有 API Key 账号统一创建加密凭据，查询时按账户注入。
        if requested_auth_scheme == "api_key":
            # 调用 str 获取 placement，供后续业务分支继续处理。
            placement = str(body.get("api_key_placement") or "header")
            # 凭据只能放在 header 或 query，其他位置没有受控注入语义。
            if placement not in {"header", "query"}:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return _error(request, "invalid_request", "api_key_placement is invalid", 400)
            # 调用 _text 获取 secret，供后续业务分支继续处理。
            secret = _text(body.get("api_key"), "api_key", maximum=8192)
            # 调用 _text 获取 parameter_name，供后续业务分支继续处理。
            parameter_name = _text(
                body.get("api_key_parameter") or "Authorization",
                "api_key_parameter",
                maximum=128,
            )
            # secret 与参数名任一缺失都无法构造可用凭据。
            if secret is None or parameter_name is None:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return _error(request, "invalid_request", "api_key is invalid", 400)
            # 调用 create_api_key_credential 获取 credential_id，供后续业务分支继续处理。
            credential_id = await create_api_key_credential(
                db,
                enterprise_id=owner,
                provider_id=provider.id,
                label=f"provider-account-{_text(body.get('account_label'), 'account_label', maximum=128)}",
                secret=secret,
                parameter_name=parameter_name,
                placement=placement,
                value_prefix=_api_key_prefix(body.get("api_key_prefix")),
            )
        # 调用 ProviderAccount 获取 model，供后续业务分支继续处理。
        model = ProviderAccount(
            enterprise_id=owner,
            scope=scope,
            scope_key=scope_key,
            provider_id=provider.id,
            provider_scope_key=provider.scope_key,
            account_label=_text(body.get("account_label"), "account_label", maximum=128),
            base_url=body.get("base_url"),
            availability_mode=str(
                body.get("availability_mode")
                or (default_quota_source.resource_mode if default_quota_source is not None else "unlimited")
            ),
            subscription_product_id=None,
            purchase_tier=body.get("purchase_tier"),
            auth_scheme=auth_scheme,
            credential_id=credential_id,
            manual_status=str(body.get("manual_status") or "enabled"),
            max_concurrency=int(body.get("max_concurrency", 1)),
            priority=int(body.get("priority", 100)),
            weight=Decimal(str(body.get("weight", "1"))),
            evidence_mode=str(body.get("evidence_mode") or "response_usage"),
            governance_mode=governance_mode,
            governance_exemption_reason=governance_exemption_reason,
            governance_exemption_approved_by_user_id=(current_user.id if governance_mode == "exempt" else None),
            governance_exemption_approved_at=(now if governance_mode == "exempt" else None),
            system_zero_cost_approved_by_user_id=current_user.id if system_scope else None,
            system_zero_cost_approved_at=now if system_scope else None,
            system_zero_cost_reason=body.get("system_zero_cost_reason") if system_scope else None,
            system_zero_cost_purpose=body.get("system_zero_cost_purpose") if system_scope else None,
            unknown_usage_sla_seconds=int(body.get("unknown_usage_sla_seconds", 86400)),
            unknown_usage_policy_version=str(body.get("unknown_usage_policy_version") or "unknown-usage-v1"),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(model)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 get 获取 requested_product_id，供后续业务分支继续处理。
        requested_product_id = body.get("subscription_product_id")
        # 未显式提交 product 字段时，尝试选择 provider 唯一内置订阅产品。
        if requested_product_id is None and "subscription_product_id" not in body:
            # 调用 _default_builtin_subscription_product_id 获取 requested_product_id，供后续业务分支继续处理。
            requested_product_id = await _default_builtin_subscription_product_id(
                db,
                provider,
                enterprise_id=owner,
                current_user=current_user,
            )
        # 指定产品时禁止同时提交 cost_profile，避免两套计价来源竞争。
        if requested_product_id is not None:
            # cost_profile 与 subscription_product_id 互斥。
            if "cost_profile" in body:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise SupplyApiError(
                    "subscription_product_cost_profile_conflict",
                    "subscription_product_id and cost_profile cannot be combined",
                )
            # 调用 _bind_account_product 完成当前阶段的外部交互或状态处理。
            await _bind_account_product(
                db,
                account=model,
                product_id=_positive(
                    requested_product_id,
                    "subscription_product_id",
                ),
                activation_mode="immediate",
                current_user=current_user,
                billing_timezone=body.get("billing_timezone"),
                recognition_method=body.get("recognition_method"),
                recognition_proration_basis=body.get("recognition_proration_basis"),
            )
        # 显式提交成本配置时创建并发布账户成本版本。
        if "cost_profile" in body:
            # 调用 _save_account_cost_profile 完成当前阶段的外部交互或状态处理。
            await _save_account_cost_profile(
                db,
                account=model,
                profile=body.get("cost_profile"),
                current_user=current_user,
            )
        # 账号使用显式选择的企业配置，未指定时读取企业默认配置。
        if "quota_source_id" in body or default_quota_source is not None:
            # 准备 source_id，作为当前流程的中间状态或输出数据。
            source_id = (
                body.get("quota_source_id")
                if "quota_source_id" in body
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else int(default_quota_source.id)
                if default_quota_source is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None
            )
            # 非 unlimited 账户必须有具体配额源，不能用 None 继续创建。
            if model.availability_mode != "unlimited" and source_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise SupplyApiError(
                    "quota_source_required",
                    "quota source is required for this availability mode",
                )
            # 调用 _set_account_quota_source 完成当前阶段的外部交互或状态处理。
            await _set_account_quota_source(db, account=model, source_id=source_id)
        # 提供 pool_ids 时整体替换账户池成员关系。
        if "pool_ids" in body:
            # 调用 _replace_account_pool_membership_rows 完成当前阶段的外部交互或状态处理。
            await _replace_account_pool_membership_rows(
                db,
                account=model,
                raw_pool_ids=body.get("pool_ids"),
            )
        # 调用 _prepare_account_response_and_commit 获取 response_payload，供后续业务分支继续处理。
        response_payload = await _prepare_account_response_and_commit(db, model)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, response_payload, status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 任一校验、凭据、产品或成员写入失败都回滚整单创建事务。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(
            request, getattr(exc, "code", "provider_account_create_failed"), str(exc), getattr(exc, "status_code", 400)
        )


# 业务意图：更新账户优先级/状态/标签等。
@router.patch("/provider-accounts/{account_id}")
async def update_provider_account(
    account_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """更新账户优先级/状态/标签等。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 账户更新需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.get("enterprise_id"), required=False)
        # 调用 _account 获取 account，供后续业务分支继续处理。
        account = await _account(db, account_id, owner)
        # 账户不存在、不可见或系统账户越权时不继续更新。
        if account is None or (account.scope == "system" and not _is_admin(current_user)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SupplyApiError(
                "provider_account_not_found",
                "provider account was not found",
                status_code=404,
            )
        # 准备 previous_mode，作为当前流程的中间状态或输出数据。
        previous_mode = account.availability_mode
        # 调用 get 获取 provider，供后续业务分支继续处理。
        # 准备 immutable，作为当前流程的中间状态或输出数据。
        immutable = {
            "enterprise_id",
            "scope",
            "scope_key",
            "provider_id",
            "provider_scope_key",
            "credential_id",
        }
        # 仅遍历允许修改的业务字段；immutable 集合中的字段即使出现在 body 也不写入。
        for field in (
            "account_label",
            "base_url",
            "availability_mode",
            "purchase_tier",
            "manual_status",
            "max_concurrency",
            "priority",
            "weight",
            "evidence_mode",
            "unknown_usage_sla_seconds",
            "unknown_usage_policy_version",
        ):
            # 请求字段必须出现且不属于 immutable 才应用到账户实体。
            if field in body and field not in immutable:
                # 调用 setattr 完成当前阶段的外部交互或状态处理。
                setattr(account, field, body[field])
        # 只有提交治理字段时才重算治理状态和审批元数据。
        if "governance_mode" in body or "governance_exemption_reason" in body:
            # 调用 str 获取 governance_mode，供后续业务分支继续处理。
            governance_mode = str(body.get("governance_mode") or account.governance_mode)
            # 更新后的治理模式必须是已登记值。
            if governance_mode not in {"payg", "exempt"}:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise SupplyApiError("invalid_request", "governance_mode is invalid")
            # exempt 模式沿用或校验原因，并重新记录当前审批人。
            if governance_mode == "exempt":
                # 调用 _text 获取 reason，供后续业务分支继续处理。
                reason = _text(
                    body.get("governance_exemption_reason") or account.governance_exemption_reason,
                    "governance_exemption_reason",
                    maximum=512,
                )
                # 准备 account.governance_mode，作为当前流程的中间状态或输出数据。
                account.governance_mode = governance_mode
                # 准备 account.governance_exemption_reason，作为当前流程的中间状态或输出数据。
                account.governance_exemption_reason = reason
                # 准备 account.governance_exemption_approved_by_user_id，作为当前流程的中间状态或输出数据。
                account.governance_exemption_approved_by_user_id = current_user.id
                # 调用 db_datetime 获取 account.governance_exemption_approved_at，供后续业务分支继续处理。
                account.governance_exemption_approved_at = db_datetime(utc_now())
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 非 exempt 模式不允许继续携带豁免原因，并清理旧审批信息。
                if body.get("governance_exemption_reason") is not None:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise SupplyApiError(
                        "invalid_request",
                        "governance_exemption_reason is only valid for exempt mode",
                    )
                # 准备 account.governance_mode，作为当前流程的中间状态或输出数据。
                account.governance_mode = governance_mode
                # 准备 account.governance_exemption_reason，作为当前流程的中间状态或输出数据。
                account.governance_exemption_reason = None
                # 准备 account.governance_exemption_approved_by_user_id，作为当前流程的中间状态或输出数据。
                account.governance_exemption_approved_by_user_id = None
                # 准备 account.governance_exemption_approved_at，作为当前流程的中间状态或输出数据。
                account.governance_exemption_approved_at = None
        # 调用 any 获取 credential_fields，供后续业务分支继续处理。
        credential_fields = any(
            field in body for field in ("api_key", "api_key_placement", "api_key_parameter", "api_key_prefix")
        )
        # 只有提交任一凭据字段时才进入凭据更新分支。
        if credential_fields:
            # 推进 account.credential_generation 的累计状态，让后续判定包含本轮处理结果
            account.credential_generation += 1
            # 账户必须是已有 api_key 认证且有凭据 ID，否则不能修改凭据元数据。
            if account.auth_scheme != "api_key" or account.credential_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise SupplyApiError(
                    "invalid_request",
                    "api key credentials can only be updated for api_key accounts",
                    status_code=400,
                )
            # 调用 get 获取 secret，供后续业务分支继续处理。
            secret = body.get("api_key")
            # api_key 只有显式提供时才更新，缺省表示保留旧秘密。
            if secret is not None:
                # 调用 _text 获取 secret，供后续业务分支继续处理。
                secret = _text(secret, "api_key", maximum=8192)
            # 准备 parameter_name，作为当前流程的中间状态或输出数据。
            parameter_name = (
                _text(body.get("api_key_parameter"), "api_key_parameter", maximum=128)
                if "api_key_parameter" in body
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None
            )
            # 准备 value_prefix，作为当前流程的中间状态或输出数据。
            value_prefix = None
            # 显式传空前缀表示清除前缀；未提交则保持原前缀。
            if "api_key_prefix" in body:
                # 准备 value_prefix，作为当前流程的中间状态或输出数据。
                value_prefix = _api_key_prefix(body.get("api_key_prefix")) or ""
            # 调用 update_api_key_credential 完成当前阶段的外部交互或状态处理。
            await update_api_key_credential(
                db,
                account=account,
                secret=secret,
                placement=body.get("api_key_placement") if "api_key_placement" in body else None,
                parameter_name=parameter_name,
                value_prefix=value_prefix if "api_key_prefix" in body else None,
            )
        # 准备 source_binding_requested，作为当前流程的中间状态或输出数据。
        source_binding_requested = "quota_source_id" in body
        # 改变来源或资源模式时同步账户的企业查询配置绑定。
        if source_binding_requested or account.availability_mode != previous_mode:
            # 准备 source_id，作为当前流程的中间状态或输出数据。
            source_id = body.get("quota_source_id") if source_binding_requested else None
            # 改成非 unlimited 时显式来源不能为空。
            if source_binding_requested and account.availability_mode != "unlimited" and source_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise SupplyApiError(
                    "quota_source_required",
                    "quota source is required for this availability mode",
                )
            # 调用 _set_account_quota_source 完成当前阶段的外部交互或状态处理。
            await _set_account_quota_source(db, account=account, source_id=source_id)
        # cost_profile 与 subscription_product_id 互斥，且成本版本在当前事务发布。
        if "cost_profile" in body:
            # 同时提交产品 ID 会产生两套成本契约，直接拒绝。
            if body.get("subscription_product_id") is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise SupplyApiError(
                    "subscription_product_cost_profile_conflict",
                    "subscription_product_id and cost_profile cannot be combined",
                )
            # 调用 _save_account_cost_profile 完成当前阶段的外部交互或状态处理。
            await _save_account_cost_profile(
                db,
                account=account,
                profile=body.get("cost_profile"),
                current_user=current_user,
            )
        # 提交产品 ID 时绑定对应最新发布版本；None 不支持直接解绑。
        if "subscription_product_id" in body:
            # 调用 get 获取 product_id，供后续业务分支继续处理。
            product_id = body.get("subscription_product_id")
            # 清空产品会丢失成本契约，必须通过替换产品完成变更。
            if product_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise SupplyApiError(
                    "subscription_product_unbind_not_supported",
                    "subscription product cannot be cleared without a replacement cost contract",
                )
            # 调用 _bind_account_product 完成当前阶段的外部交互或状态处理。
            await _bind_account_product(
                db,
                account=account,
                product_id=_positive(product_id, "subscription_product_id"),
                activation_mode=str(body.get("activation_mode") or "next_cycle"),
                current_user=current_user,
                billing_timezone=body.get("billing_timezone"),
                recognition_method=body.get("recognition_method"),
                recognition_proration_basis=body.get("recognition_proration_basis"),
            )
        # 根据 'activation_mode' in body 选择对应业务分支。
        elif "activation_mode" in body:
            # 没有 product_id 时 activation_mode 没有作用对象，直接拒绝。
            raise SupplyApiError(
                "subscription_product_required",
                "activation_mode requires subscription_product_id",
            )
        # 提供 pool_ids 时整体替换账户池成员关系。
        if "pool_ids" in body:
            # 调用 _replace_account_pool_membership_rows 完成当前阶段的外部交互或状态处理。
            await _replace_account_pool_membership_rows(
                db,
                account=account,
                raw_pool_ids=body.get("pool_ids"),
            )
        # 准备 account.version，作为当前流程的中间状态或输出数据。
        account.version += 1
        # 调用 _prepare_account_response_and_commit 获取 response_payload，供后续业务分支继续处理。
        response_payload = await _prepare_account_response_and_commit(db, account)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, response_payload)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (CostingError, PoolMembershipError, SupplyApiError, ValueError) as exc:
        # 已知业务/输入错误回滚并返回其稳定 code/status。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(
            request,
            getattr(exc, "code", "invalid_request"),
            str(exc),
            getattr(exc, "status_code", 400),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 未分类更新异常也回滚，避免账户和关联资源只写入一半。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(
            request,
            getattr(exc, "code", "provider_account_update_failed"),
            str(exc),
            getattr(exc, "status_code", 400),
        )


# 业务意图：组装账户所属池成员关系列表。
async def _account_pool_membership_items(
    db: AsyncSession,
    account: ProviderAccount,
) -> list[dict]:
    """组装账户所属池成员关系列表。"""
    # 调用 execute 获取 membership_result，供后续业务分支继续处理。
    membership_result = await db.execute(
        select(AccountPoolMembership)
        .where(
            AccountPoolMembership.account_id == account.id,
            AccountPoolMembership.provider_id == account.provider_id,
            AccountPoolMembership.scope_key == account.scope_key,
        )
        .order_by(AccountPoolMembership.id)
    )
    # 调用 list 获取 memberships，供后续业务分支继续处理。
    memberships = list(membership_result.scalars().all())
    # 没有成员关系时直接返回空列表，不再查询池实体。
    if not memberships:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return []
    # 准备 pool_ids，作为当前流程的中间状态或输出数据。
    pool_ids = {membership.pool_id for membership in memberships}
    # 调用 execute 获取 pool_result，供后续业务分支继续处理。
    pool_result = await db.execute(
        select(AccountPool).where(
            AccountPool.id.in_(pool_ids),
            AccountPool.provider_id == account.provider_id,
            AccountPool.scope_key == account.scope_key,
        )
    )
    # 调用 list 获取 pools，供后续业务分支继续处理。
    pools = list(pool_result.scalars().all())
    # 准备 pools_by_id，作为当前流程的中间状态或输出数据。
    pools_by_id = {pool.id: pool for pool in pools}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [
        {**_public(membership), "pool": _public(pools_by_id[membership.pool_id])}
        for membership in memberships
        if membership.pool_id in pools_by_id
    ]


# 业务意图：列出账户加入的所有池成员关系。
@router.get("/provider-accounts/{account_id}/pool-memberships")
async def list_account_pool_memberships(
    account_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """列出账户加入的所有池成员关系。

    Args:
        account_id: 账户 ID。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 _account 获取 account，供后续业务分支继续处理。
    account = await _account(db, account_id, owner)
    # 账户不存在或不可见时提前结束，避免继续读取其成员关系。
    if account is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_account_not_found", "provider account was not found", 404)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, {"items": await _account_pool_membership_items(db, account)})


# 业务意图：在调用方事务内整体替换账户池成员关系。
async def _replace_account_pool_membership_rows(
    db: AsyncSession,
    *,
    account: ProviderAccount,
    raw_pool_ids: object,
) -> None:
    """在调用方事务内整体替换账户池成员关系。"""
    # 输入必须是最多 200 项的列表，避免一次请求生成无界成员变更。
    if not isinstance(raw_pool_ids, list) or len(raw_pool_ids) > 200:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SupplyApiError(
            "invalid_request",
            "pool_ids must be an array with at most 200 items",
            status_code=400,
        )
    # 调用 list 获取 desired_pool_ids，供后续业务分支继续处理。
    desired_pool_ids = list(dict.fromkeys(_positive(value, "pool_id") for value in raw_pool_ids))
    # 调用 scalar_one_or_none 获取 default_pool，供后续业务分支继续处理。
    default_pool = (
        await db.execute(
            select(AccountPool).where(
                AccountPool.code == DEFAULT_ACCOUNT_POOL_CODE,
                AccountPool.provider_id == account.provider_id,
                AccountPool.provider_scope_key == account.provider_scope_key,
                AccountPool.scope_key == account.scope_key,
                AccountPool.enterprise_id == account.enterprise_id,
            )
        )
    ).scalar_one_or_none()
    # 系统供应商的企业账号使用本企业默认池，首次配置时在同一事务中补建。
    if default_pool is None:
        # 调用 _available_provider 获取 provider，供后续业务分支继续处理。
        provider = await _available_provider(
            db,
            provider_id=account.provider_id,
            enterprise_id=account.enterprise_id,
            resource_scope=account.scope,
        )
        # 根据 provider is None 选择对应业务分支。
        if provider is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SupplyApiError(
                "default_account_pool_not_found",
                "the provider default pool was not found",
            )
        # 调用 ensure_default_pool 获取 default_pool，供后续业务分支继续处理。
        default_pool = await ensure_default_pool(db, provider, enterprise_id=account.enterprise_id)
    # 默认池不在请求列表时插入到首位，保证账户始终有基础路由目标。
    if default_pool.id not in desired_pool_ids:
        # 调用 insert 完成当前阶段的外部交互或状态处理。
        desired_pool_ids.insert(0, default_pool.id)

    # 调用 list 获取 pools，供后续业务分支继续处理。
    pools = list(
        (
            await db.execute(
                select(AccountPool)
                .where(
                    AccountPool.id.in_(desired_pool_ids),
                    AccountPool.provider_id == account.provider_id,
                    AccountPool.scope_key == account.scope_key,
                )
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    # 所有目标池都必须属于同一 provider/scope，缺任一项则拒绝整体替换。
    if {pool.id for pool in pools} != set(desired_pool_ids):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SupplyApiError(
            "pool_or_account_not_found",
            "every pool must belong to the account provider and scope",
            status_code=404,
        )

    # 调用 list 获取 existing，供后续业务分支继续处理。
    existing = list(
        (
            await db.execute(
                select(AccountPoolMembership).where(
                    AccountPoolMembership.account_id == account.id,
                    AccountPoolMembership.provider_id == account.provider_id,
                    AccountPoolMembership.scope_key == account.scope_key,
                )
            )
        )
        .scalars()
        .all()
    )
    # 准备 existing_by_pool_id，作为当前流程的中间状态或输出数据。
    existing_by_pool_id = {membership.pool_id: membership for membership in existing}
    # 调用 set 获取 desired_pool_id_set，供后续业务分支继续处理。
    desired_pool_id_set = set(desired_pool_ids)
    # 删除数据库中不再请求的旧成员关系。
    for pool_id, membership in existing_by_pool_id.items():
        # 旧成员不在目标集合时删除；仍在目标集合的成员保留原覆盖配置。
        if pool_id not in desired_pool_id_set:
            # 调用 delete 完成当前阶段的外部交互或状态处理。
            await db.delete(membership)

    # 准备 pools_by_id，作为当前流程的中间状态或输出数据。
    pools_by_id = {pool.id: pool for pool in pools}
    # 对请求中尚不存在的池创建新成员关系，已有关系保持其覆盖字段。
    for pool_id in desired_pool_ids:
        # 目标池已有成员时跳过创建；缺失成员才经过成本/审批前置校验后新增。
        if pool_id not in existing_by_pool_id:
            # 调用 add_account_to_pool 完成当前阶段的外部交互或状态处理。
            await add_account_to_pool(
                db,
                pool=pools_by_id[pool_id],
                account=account,
                at=utc_now(),
            )


# 业务意图：整体替换账户的池成员关系集合。
@router.put("/provider-accounts/{account_id}/pool-memberships")
async def replace_account_pool_memberships(
    account_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """整体替换账户的池成员关系集合。

    业务用途：一次提交账户所属池及优先级覆盖。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 替换成员关系需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.get("enterprise_id"), required=False)
        # 调用 _account 获取 account，供后续业务分支继续处理。
        account = await _account(db, account_id, owner)
        # 账户不存在/越权时不触碰成员表。
        if account is None or (account.scope == "system" and not _is_admin(current_user)):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "provider_account_not_found", "provider account was not found", 404)
        # 调用 _replace_account_pool_membership_rows 完成当前阶段的外部交互或状态处理。
        await _replace_account_pool_membership_rows(
            db,
            account=account,
            raw_pool_ids=body.get("pool_ids"),
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, {"items": await _account_pool_membership_items(db, account)})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except SupplyApiError as exc:
        # 输入或 scope 约束错误回滚并返回稳定供应错误。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc.code, str(exc), exc.status_code)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except PoolMembershipError as exc:
        # 成员领域约束失败同样回滚，不保留部分成员修改。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc.code, str(exc), exc.status_code)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 其他替换异常回滚整笔事务。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(
            request,
            getattr(exc, "code", "pool_membership_replace_failed"),
            str(exc),
            getattr(exc, "status_code", 400),
        )


# 业务意图：删除供应商账户。
@router.delete("/provider-accounts/{account_id}")
async def delete_provider_account(
    account_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """删除供应商账户。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 删除账户需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 _account 获取 account，供后续业务分支继续处理。
    account = await _account(db, account_id, owner)
    # 账户不存在或系统账户越权时不执行删除。
    if account is None or (account.scope == "system" and not _is_admin(current_user)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_account_not_found", "provider account was not found", 404)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 删除可能受配额、成本、用量或路由历史外键约束。
        await db.delete(account)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, {"id": account_id, "deleted": True})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except IntegrityError:
        # 有历史引用时回滚并要求禁用账户而非删除。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(
            request,
            "provider_account_in_use",
            "provider account has quota, cost, usage, or routing history and cannot be deleted; disable it instead",
            409,
        )


# 业务意图：列出账户池。
@router.get("/account-pools")
async def list_account_pools(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    provider_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """列出账户池。

    权限要求：供应读。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调度池是所属企业的资源，不沿用供应商目录的“系统 + 企业”可见范围。
    conditions = list(_scope_predicate(AccountPool, owner))
    # provider_id 仅在显式传入时过滤账户池。
    if provider_id:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(AccountPool.provider_id == provider_id)
    # 调用 int 获取 total，供后续业务分支继续处理。
    total = int(await db.scalar(select(func.count()).select_from(AccountPool).where(*conditions)) or 0)
    # 调用 list 获取 rows，供后续业务分支继续处理。
    rows = list(
        (
            await db.execute(
                select(AccountPool)
                .where(*conditions)
                .order_by(AccountPool.id)
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .scalars()
        .all()
    )

    # 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
    from app.domains.supply.collection_candidates import pool_capabilities

    # 异步调用完成后保留 coverage，供 list_account_pools 后续步骤使用
    coverage = await pool_capabilities(db, rows)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(
        request,
        {
            "items": [{**_public(row), "supported_models": coverage.get(row.id, [])} for row in rows],
            "page": page,
            "per_page": per_page,
            "total": total,
        },
    )


# 业务意图：创建账户池。
@router.post("/account-pools")
async def create_account_pool(
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建账户池。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 创建账户池需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.get("enterprise_id"))
        # 准备 scope_key，作为当前流程的中间状态或输出数据。
        scope_key = f"enterprise:{owner}"
        # 调用 _available_provider 获取 provider，供后续业务分支继续处理。
        provider = await _available_provider(
            db,
            provider_id=_positive(body.get("provider_id"), "provider_id"),
            enterprise_id=owner,
            resource_scope="enterprise",
        )
        # provider 不存在或不属于企业 scope 时不创建池。
        if provider is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "provider_not_found", "enterprise provider was not found", 404)
        # 调用 AccountPool 获取 pool，供后续业务分支继续处理。
        pool = AccountPool(
            enterprise_id=owner,
            scope="enterprise",
            scope_key=scope_key,
            provider_id=provider.id,
            provider_scope_key=provider.scope_key,
            code=_text(body.get("code"), "code", maximum=64),
            name=_text(body.get("name"), "name", maximum=128),
            routing_policy=str(body.get("routing_policy") or "priority"),
            supported_models=None,
            fallback_pool_id=None,
            status=str(body.get("status") or "active"),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(pool)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, pool)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(pool), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 账户池创建失败时统一返回稳定错误。
        return _error(
            request, getattr(exc, "code", "account_pool_create_failed"), str(exc), getattr(exc, "status_code", 400)
        )


# 业务意图：更新账户池元数据。
@router.patch("/account-pools/{pool_id}")
async def update_account_pool(
    pool_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """更新账户池元数据。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 更新账户池需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, body.get("enterprise_id"), required=False)
    # 调用 _pool 获取 pool，供后续业务分支继续处理。
    pool = await _pool(db, pool_id, owner)
    # 池不存在或系统池由非 admin 访问时不修改。
    if pool is None or (pool.scope == "system" and not _is_admin(current_user)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "account_pool_not_found", "account pool was not found", 404)
    # 只应用请求中出现的池元数据字段。
    for field in ("name", "routing_policy", "status"):
        # 未提交的字段保持原值，已提交的字段才覆盖当前池配置。
        if field in body:
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            setattr(pool, field, body[field])
    # 准备 pool.version，作为当前流程的中间状态或输出数据。
    pool.version += 1
    # 调用 _commit 完成当前阶段的外部交互或状态处理。
    await _commit(db, pool)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, _public(pool))


# 业务意图：删除账户池。
@router.delete("/account-pools/{pool_id}")
async def delete_account_pool(
    pool_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """删除账户池。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 删除账户池需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 _pool 获取 pool，供后续业务分支继续处理。
    pool = await _pool(db, pool_id, owner)
    # 池不存在或系统池越权时不执行删除。
    if pool is None or (pool.scope == "system" and not _is_admin(current_user)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "account_pool_not_found", "account pool was not found", 404)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 删除可能被路由或 fallback 配置引用。
        await db.delete(pool)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, {"id": pool_id, "deleted": True})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except IntegrityError:
        # 引用约束冲突回滚，并要求先停用而不是删除。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(
            request,
            "account_pool_in_use",
            "account pool is referenced by routing or fallback configuration; disable it instead",
            409,
        )


# 业务意图：按 ID 与 scope 加载账户池。
async def _pool(db: AsyncSession, pool_id: int, owner: int | None) -> AccountPool | None:
    """按 ID 与 scope 加载账户池。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        await db.execute(select(AccountPool).where(AccountPool.id == pool_id, *_catalog_scope(AccountPool, owner)))
    ).scalar_one_or_none()


# 业务意图：列出池内成员账户。
@router.get("/account-pools/{pool_id}/memberships")
async def list_pool_memberships(
    pool_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """列出池内成员账户。

    Args:
        pool_id: 池 ID。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 _pool 获取 pool，供后续业务分支继续处理。
    pool = await _pool(db, pool_id, owner)
    # 池不存在时不查询成员表。
    if pool is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "account_pool_not_found", "account pool was not found", 404)
    # 调用 list 获取 rows，供后续业务分支继续处理。
    rows = list(
        (
            await db.execute(
                select(AccountPoolMembership)
                .where(
                    AccountPoolMembership.scope_key == pool.scope_key,
                    AccountPoolMembership.pool_id == pool.id,
                )
                .order_by(AccountPoolMembership.id)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, {"items": [_public(row) for row in rows]})


# 业务意图：向池添加账户成员。
@router.post("/account-pools/{pool_id}/memberships")
async def add_pool_membership(
    pool_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """向池添加账户成员。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 添加成员需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = _enterprise_id(current_user, body.get("enterprise_id"))
        # 调用 _pool 获取 pool，供后续业务分支继续处理。
        pool = await _pool(db, pool_id, owner)
        # 调用 _account 获取 account，供后续业务分支继续处理。
        account = await _account(db, _positive(body.get("account_id"), "account_id"), owner)
        # 池或账户任一不可见/不存在时不创建成员关系。
        if pool is None or account is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, "pool_or_account_not_found", "pool or provider account was not found", 404)
        # 调用 add_account_to_pool 获取 membership，供后续业务分支继续处理。
        membership = await add_account_to_pool(
            db,
            pool=pool,
            account=account,
            at=utc_now(),
            priority_override=body.get("priority_override"),
            weight_override=body.get("weight_override"),
        )
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db, membership)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(membership), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except PoolMembershipError as exc:
        # 成员业务约束失败时返回稳定错误。
        return _error(request, exc.code, str(exc), exc.status_code)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 未分类异常统一映射为成员创建失败。
        return _error(
            request, getattr(exc, "code", "pool_membership_create_failed"), str(exc), getattr(exc, "status_code", 400)
        )


# 业务意图：更新池成员优先级/启用状态。
@router.patch("/account-pools/{pool_id}/memberships/{membership_id}")
async def update_pool_membership(
    pool_id: int,
    membership_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """更新池成员优先级/启用状态。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 更新成员优先级/启用状态需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, body.get("enterprise_id"), required=False)
    # 调用 _pool 获取 pool，供后续业务分支继续处理。
    pool = await _pool(db, pool_id, owner)
    # 池不存在或系统池越权时不加载成员。
    if pool is None or (pool.scope == "system" and not _is_admin(current_user)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "account_pool_not_found", "account pool was not found", 404)
    # 调用 scalar_one_or_none 获取 membership，供后续业务分支继续处理。
    membership = (
        await db.execute(
            select(AccountPoolMembership).where(
                AccountPoolMembership.id == membership_id,
                AccountPoolMembership.pool_id == pool.id,
                AccountPoolMembership.scope_key == pool.scope_key,
            )
        )
    ).scalar_one_or_none()
    # 成员不属于该池时结束为 not_found，避免跨池更新。
    if membership is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "pool_membership_not_found", "pool membership was not found", 404)
    # 只更新请求中提交的成员覆盖字段。
    for field in ("enabled", "priority_override", "weight_override"):
        # 未提交的字段保持原值，避免部分更新把已有覆盖值清空。
        if field in body:
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            setattr(membership, field, body[field])
    # 准备 membership.version，作为当前流程的中间状态或输出数据。
    membership.version += 1
    # 调用 _commit 完成当前阶段的外部交互或状态处理。
    await _commit(db, membership)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, _public(membership))


# 业务意图：移除池成员。
@router.delete("/account-pools/{pool_id}/memberships/{membership_id}")
async def delete_pool_membership(
    pool_id: int,
    membership_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """移除池成员。

    权限要求：配置管理角色。
    """
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 删除成员需要配置管理权限。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 _pool 获取 pool，供后续业务分支继续处理。
    pool = await _pool(db, pool_id, owner)
    # 池不存在或系统池越权时不加载成员。
    if pool is None or (pool.scope == "system" and not _is_admin(current_user)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "account_pool_not_found", "account pool was not found", 404)
    # 调用 scalar_one_or_none 获取 membership，供后续业务分支继续处理。
    membership = (
        await db.execute(
            select(AccountPoolMembership).where(
                AccountPoolMembership.id == membership_id,
                AccountPoolMembership.pool_id == pool.id,
                AccountPoolMembership.scope_key == pool.scope_key,
            )
        )
    ).scalar_one_or_none()
    # 成员不属于当前池时不执行删除。
    if membership is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "pool_membership_not_found", "pool membership was not found", 404)
    # 调用 delete 完成当前阶段的外部交互或状态处理。
    await db.delete(membership)
    # 调用 _commit 完成当前阶段的外部交互或状态处理。
    await _commit(db)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, {"id": membership_id, "deleted": True})


# 业务意图：汇总池内账户可用性（健康/配额窗口等）。
@router.get("/account-pools/{pool_id}/availability-summary")
async def account_pool_availability_summary(
    pool_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """汇总池内账户可用性（健康/配额窗口等）。

    业务用途：调度与运营观察池水位，不修改状态。

    权限要求：供应读。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 _pool 获取 pool，供后续业务分支继续处理。
    pool = await _pool(db, pool_id, owner)
    # 池不存在时不生成可用性统计。
    if pool is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "account_pool_not_found", "account pool was not found", 404)
    # 调用 where 获取 account_ids，供后续业务分支继续处理。
    account_ids = select(AccountPoolMembership.account_id).where(
        AccountPoolMembership.scope_key == pool.scope_key,
        AccountPoolMembership.pool_id == pool.id,
        AccountPoolMembership.enabled.is_(True),
    )
    # 调用 int 获取 schedulable，供后续业务分支继续处理。
    schedulable = int(
        await db.scalar(
            select(func.count())
            .select_from(ProviderAccount)
            .where(
                ProviderAccount.id.in_(account_ids),
                ProviderAccount.manual_status == "enabled",
            )
        )
        or 0
    )
    # 统计启用成员中 manual_status=enabled 的账户数量，再按窗口字段分组。
    window_rows = (
        await db.execute(
            select(
                AccountQuotaWindow.window_type,
                AccountQuotaWindow.native_resource_code,
                AccountQuotaWindow.status,
                func.count(),
            )
            .where(AccountQuotaWindow.account_id.in_(account_ids))
            .group_by(
                AccountQuotaWindow.window_type,
                AccountQuotaWindow.native_resource_code,
                AccountQuotaWindow.status,
            )
            .order_by(AccountQuotaWindow.window_type, AccountQuotaWindow.native_resource_code)
        )
    ).all()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(
        request,
        {
            "pool_id": pool.id,
            "schedulable_account_count": schedulable,
            "window_distribution": [
                {
                    "window_type": window_type,
                    "native_resource_code": native_resource_code,
                    "status": status,
                    "account_count": int(count),
                }
                for window_type, native_resource_code, status, count in window_rows
            ],
            "cross_resource_total": None,
        },
    )


# 业务意图：列出账户原生配额窗口。
@router.get("/provider-accounts/{account_id}/quota-windows")
async def list_account_quota_windows(
    account_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """列出账户原生配额窗口。

    Args:
        account_id: 账户 ID。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 _account 获取 account，供后续业务分支继续处理。
    account = await _account(db, account_id, owner)
    # 账户不存在或不可见时不查询窗口。
    if account is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_account_not_found", "provider account was not found", 404)
    # 调用 list 获取 rows，供后续业务分支继续处理。
    rows = list(
        (
            await db.execute(
                select(AccountQuotaWindow)
                .where(
                    AccountQuotaWindow.scope_key == account.scope_key,
                    AccountQuotaWindow.account_id == account.id,
                )
                .order_by(AccountQuotaWindow.window_type, AccountQuotaWindow.native_resource_code)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, {"items": [_public(row) for row in rows]})


# 业务意图：列出账户窗口护栏策略。
@router.get("/provider-accounts/{account_id}/window-guardrail-policies")
async def list_window_guardrail_policies(
    account_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """列出账户窗口护栏策略。

    权限要求：供应读。
    """
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, enterprise_id, required=False)
    # 调用 _account 获取 account，供后续业务分支继续处理。
    account = await _account(db, account_id, owner)
    # 账户不存在或不可见时不查询护栏策略。
    if account is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_account_not_found", "provider account was not found", 404)
    # 调用 list 获取 rows，供后续业务分支继续处理。
    rows = list(
        (
            await db.execute(
                select(AccountWindowGuardrailPolicy)
                .where(
                    AccountWindowGuardrailPolicy.scope_key == account.scope_key,
                    AccountWindowGuardrailPolicy.account_id == account.id,
                )
                .order_by(AccountWindowGuardrailPolicy.window_type)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, {"items": [_public(row) for row in rows]})


# 业务意图：创建或更新窗口护栏策略的共用写路径。
async def _write_guardrail_policy(
    *,
    account_id: int,
    request: Request,
    body: dict,
    db: AsyncSession,
    current_user: User,
    patch: bool,
) -> JSONResponse:
    """创建或更新窗口护栏策略的共用写路径。"""
    # 根据 not _is_configuration_manager(current_user) 选择对应业务分支。
    if not _is_configuration_manager(current_user):
        # 创建/更新护栏属于配置写操作，权限不足时不读取账户。
        return _error(request, "permission_denied", "supply management permission is required", 403)
    # 调用 _enterprise_id 获取 owner，供后续业务分支继续处理。
    owner = _enterprise_id(current_user, body.get("enterprise_id"), required=False)
    # 调用 _account 获取 account，供后续业务分支继续处理。
    account = await _account(db, account_id, owner)
    # 账户不存在或不可见时不写入护栏策略。
    if account is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "provider_account_not_found", "provider account was not found", 404)
    # 调用 str 获取 window_type，供后续业务分支继续处理。
    window_type = str(_text(body.get("window_type"), "window_type", maximum=32))
    # window_type 必须属于受支持的原生窗口集合。
    if window_type not in _WINDOW_TYPES:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "window_type_invalid", "window type is not supported", 400)
    # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
    row = (
        await db.execute(
            select(AccountWindowGuardrailPolicy).where(
                AccountWindowGuardrailPolicy.scope_key == account.scope_key,
                AccountWindowGuardrailPolicy.account_id == account.id,
                AccountWindowGuardrailPolicy.window_type == window_type,
            )
        )
    ).scalar_one_or_none()
    # patch 模式要求已有策略；create 模式允许后续新建。
    if row is None and patch:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "window_guardrail_policy_not_found", "guardrail policy was not found", 404)
    # 调用 str 获取 reserve_mode，供后续业务分支继续处理。
    reserve_mode = str(body.get("reserve_mode") or (row.reserve_mode if row is not None else "observed_only"))
    # reserve_mode 只能选择 observed_only/native_balance_only。
    if reserve_mode not in {"observed_only", "native_balance_only"}:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "invalid_request", "reserve_mode is invalid", 400)
    # native_balance_only 只适用于 balance 窗口。
    if reserve_mode == "native_balance_only" and window_type != "balance":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "invalid_request", "native_balance_only requires balance", 400)
    # 调用 Decimal 获取 safety_ratio，供后续业务分支继续处理。
    safety_ratio = Decimal(str(body.get("safety_ratio", row.safety_ratio if row is not None else "0.9")))
    # safety_ratio 必须落在开区间 0 和闭区间 1 内。
    if not (Decimal("0") < safety_ratio <= Decimal("1")):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "invalid_request", "safety_ratio must be in (0, 1]", 400)
    # 调用 get 获取 native_floor，供后续业务分支继续处理。
    native_floor = body.get(
        "native_balance_floor",
        row.native_balance_floor if row is not None else None,
    )
    # 调用 get 获取 native_unit，供后续业务分支继续处理。
    native_unit = body.get(
        "native_balance_unit",
        row.native_balance_unit if row is not None else None,
    )
    # floor 与 unit 必须同时提供或同时缺省，避免单位缺失导致错误比较。
    if (native_floor is None) != (native_unit is None):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "invalid_request", "native balance floor and unit must be configured together", 400)
    # 配置的原生余额下限不能为负。
    if native_floor is not None and Decimal(str(native_floor)) < 0:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, "invalid_request", "native_balance_floor cannot be negative", 400)
    # 不存在行时创建初始版本。
    if row is None:
        # 调用 AccountWindowGuardrailPolicy 获取 row，供后续业务分支继续处理。
        row = AccountWindowGuardrailPolicy(
            enterprise_id=account.enterprise_id,
            scope=account.scope,
            scope_key=account.scope_key,
            account_id=account.id,
            window_type=window_type,
            enabled=bool(body.get("enabled", True)),
            reserve_mode=reserve_mode,
            native_balance_floor=native_floor,
            native_balance_unit=native_unit,
            safety_ratio=safety_ratio,
            fallback_only=bool(body.get("fallback_only", False)),
            configured_at=db_datetime(utc_now()),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(row)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 已有行只更新请求中的开关字段，其他规范化字段按本次输入整体刷新。
        for field in (
            "enabled",
            "fallback_only",
        ):
            # 未提交的开关保持旧值，已提交的字段覆盖旧值。
            if field in body:
                # 调用 setattr 完成当前阶段的外部交互或状态处理。
                setattr(row, field, body[field])
        # 准备 row.reserve_mode，作为当前流程的中间状态或输出数据。
        row.reserve_mode = reserve_mode
        # 准备 row.native_balance_floor，作为当前流程的中间状态或输出数据。
        row.native_balance_floor = native_floor
        # 准备 row.native_balance_unit，作为当前流程的中间状态或输出数据。
        row.native_balance_unit = native_unit
        # 准备 row.safety_ratio，作为当前流程的中间状态或输出数据。
        row.safety_ratio = safety_ratio
        # 调用 db_datetime 获取 row.configured_at，供后续业务分支继续处理。
        row.configured_at = db_datetime(utc_now())
        # 准备 row.version，作为当前流程的中间状态或输出数据。
        row.version += 1
    # 调用 _commit 完成当前阶段的外部交互或状态处理。
    await _commit(db, row)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _response(request, _public(row), status_code=200 if patch else 201)


# 业务意图：创建账户窗口护栏策略。
@router.post("/provider-accounts/{account_id}/window-guardrail-policies")
async def create_window_guardrail_policy(
    account_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建账户窗口护栏策略。

    业务用途：限制某 window_type 的使用护栏阈值。

    权限要求：配置管理角色。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await _write_guardrail_policy(
        account_id=account_id, request=request, body=body, db=db, current_user=current_user, patch=False
    )


# 业务意图：修补账户窗口护栏策略。
@router.patch("/provider-accounts/{account_id}/window-guardrail-policies")
async def patch_window_guardrail_policy(
    account_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """修补账户窗口护栏策略。

    权限要求：配置管理角色。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await _write_guardrail_policy(
        account_id=account_id, request=request, body=body, db=db, current_user=current_user, patch=True
    )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
