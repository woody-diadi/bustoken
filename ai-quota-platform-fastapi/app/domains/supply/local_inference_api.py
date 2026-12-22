"""Management API for local inference supply resources.

本地推理供应资源管理 API。

管理网络策略、本地供应商/账户、模型同步任务、模型矩阵映射与试推理。
适用场景：企业内网 Ollama/vLLM/OpenAI-compatible 节点接入平台，作为与
公网上游代理互补的供应来源；所有出站调用受网络策略 SSRF 护栏约束。

API 分组索引：
- 网络策略：/network-policies
- 本地供应商与账户：/providers、/accounts
- 探测与诊断：/probe、/diagnostics
- 模型同步：/model-syncs、/model-matrix、/model-bindings
- 试推理：/inference-tests
"""

# 模块说明：实现 local_inference_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 defaultdict, deque 依赖，使 local_inference_api 使用标准接口完成其职责
from collections import defaultdict, deque

# 装配 Decimal 依赖，使 local_inference_api 使用标准接口完成其职责
from decimal import Decimal

# 装配 ipaddress 依赖，使 local_inference_api 使用标准接口完成其职责
import ipaddress

# 装配 re 依赖，使 local_inference_api 使用标准接口完成其职责
import re

# 装配 monotonic 依赖，使 local_inference_api 使用标准接口完成其职责
from time import monotonic

# 装配 Any, Literal 依赖，使 local_inference_api 使用标准接口完成其职责
from typing import Any, Literal

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Header, Query, Request

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, model_validator

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import error_response, public_model, response

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import (
    LOCAL_PROVIDER_TYPES,
    LocalInferenceError,
    normalize_endpoint,
    validate_adapter_config,
)

# 复用共享边界 app.domains.supply.local_inference_service，避免在本模块复制其规则
from app.domains.supply.local_inference_service import (
    adapter_for_account,
    pool_test_account,
    probe_account,
)

# 复用共享边界 app.domains.supply.membership，避免在本模块复制其规则
from app.domains.supply.membership import PoolMembershipError, add_account_to_pool

# 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity, upstream_model_name

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountPool,
    LocalInferenceModelSync,
    LocalInferenceNetworkPolicy,
    Provider,
    ProviderAccount,
)

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用共享边界 app.domains.supply.provider_credentials，避免在本模块复制其规则
from app.domains.supply.provider_credentials import create_api_key_credential

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as _now

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(
    prefix="/api/v1/management/local-inference",
    tags=["Local Inference Supply"],
)

# 调用 frozenset 获取 _READ_ROLES，供后续业务分支继续处理。
_READ_ROLES = frozenset({"admin", "enterprise_owner", "finance_admin", "operations_admin", "department_admin"})
# 调用 frozenset 获取 _MANAGE_ROLES，供后续业务分支继续处理。
_MANAGE_ROLES = frozenset({"enterprise_owner"})
# 调用 compile 获取 _CODE_PATTERN，供后续业务分支继续处理。
_CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
# 调用 defaultdict 获取 _TEST_CALLS，供后续业务分支继续处理。
_TEST_CALLS: dict[int, deque[float]] = defaultdict(deque)


# 业务意图：创建/更新网络策略的请求体。
class NetworkPolicyBody(BaseModel):
    """创建/更新网络策略的请求体。"""

    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope: Literal["system", "enterprise"] = "enterprise"
    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 name，供后续业务分支继续处理。
    name: str = Field(min_length=1, max_length=128)
    # 调用 Field 获取 allowed_cidrs，供后续业务分支继续处理。
    allowed_cidrs: list[str] = Field(min_length=1, max_length=64)
    # 调用 Field 获取 allowed_host_patterns，供后续业务分支继续处理。
    allowed_host_patterns: list[str] = Field(default_factory=list, max_length=64)
    # 调用 Field 获取 allowed_dns_suffixes，供后续业务分支继续处理。
    allowed_dns_suffixes: list[str] = Field(default_factory=list, max_length=64)
    # 调用 Field 获取 allowed_ports，供后续业务分支继续处理。
    allowed_ports: list[int] = Field(min_length=1, max_length=64)
    # 调用 Field 获取 allowed_schemes，供后续业务分支继续处理。
    allowed_schemes: list[Literal["http", "https"]] = Field(min_length=1, max_length=2)
    # 准备 allow_loopback，作为当前流程的中间状态或输出数据。
    allow_loopback: bool = False
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["active", "disabled"] = "active"


# 业务意图：创建本地推理供应商的请求体。
class LocalProviderBody(BaseModel):
    """创建本地推理供应商的请求体。"""

    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope: Literal["enterprise"] = "enterprise"
    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 code，供后续业务分支继续处理。
    code: str = Field(min_length=2, max_length=64)
    # 调用 Field 获取 name，供后续业务分支继续处理。
    name: str = Field(min_length=1, max_length=128)
    # 准备 provider_type，作为当前流程的中间状态或输出数据。
    provider_type: Literal[
        "ollama",
        "vllm_openai",
        "localai_openai",
        "openai_compatible_local",
    ]
    # 调用 Field 获取 adapter_config，供后续业务分支继续处理。
    adapter_config: dict[str, Any] = Field(default_factory=dict)
    # 调用 Field 获取 request_timeout_ms，供后续业务分支继续处理。
    request_timeout_ms: int = Field(default=10000, ge=100, le=30000)
    # 准备 probe_enabled，作为当前流程的中间状态或输出数据。
    probe_enabled: bool = True
    # 调用 Field 获取 probe_recovery_minutes，供后续业务分支继续处理。
    probe_recovery_minutes: int = Field(default=10, ge=1, le=1440)
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["active", "disabled"] = "active"


# 业务意图：更新本地推理供应商的请求体。
class LocalProviderUpdateBody(BaseModel):
    """更新本地推理供应商的请求体。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 name，供后续业务分支继续处理。
    name: str | None = Field(default=None, min_length=1, max_length=128)
    # 准备 adapter_config，作为当前流程的中间状态或输出数据。
    adapter_config: dict[str, Any] | None = None
    # 调用 Field 获取 request_timeout_ms，供后续业务分支继续处理。
    request_timeout_ms: int | None = Field(default=None, ge=100, le=30000)
    # 准备 probe_enabled，作为当前流程的中间状态或输出数据。
    probe_enabled: bool | None = None
    # 调用 Field 获取 probe_recovery_minutes，供后续业务分支继续处理。
    probe_recovery_minutes: int | None = Field(default=None, ge=1, le=1440)
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: Literal["active", "disabled"] | None = None


# 业务意图：创建本地推理账户的请求体。
class LocalAccountBody(BaseModel):
    """创建本地推理账户的请求体。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 account_label，供后续业务分支继续处理。
    account_label: str = Field(min_length=1, max_length=128)
    # 调用 Field 获取 endpoint，供后续业务分支继续处理。
    endpoint: str = Field(min_length=1, max_length=512)
    # 调用 Field 获取 network_policy_id，供后续业务分支继续处理。
    network_policy_id: int = Field(gt=0)
    # 准备 auth_scheme，作为当前流程的中间状态或输出数据。
    auth_scheme: Literal["none", "api_key"] = "none"
    # 调用 Field 获取 api_key，供后续业务分支继续处理。
    api_key: str | None = Field(default=None, min_length=1, max_length=8192)
    # 调用 Field 获取 max_concurrency，供后续业务分支继续处理。
    max_concurrency: int = Field(default=1, ge=1, le=100000)
    # 调用 Field 获取 priority，供后续业务分支继续处理。
    priority: int = Field(default=100, ge=0, le=100000)
    # 调用 Field 获取 weight，供后续业务分支继续处理。
    weight: Decimal = Field(default=Decimal("1"), gt=0)
    # 准备 manual_status，作为当前流程的中间状态或输出数据。
    manual_status: Literal["enabled", "disabled"] = "enabled"
    # 准备 governance_mode，作为当前流程的中间状态或输出数据。
    governance_mode: Literal["payg", "exempt"] = "payg"
    # 调用 Field 获取 governance_exemption_reason，供后续业务分支继续处理。
    governance_exemption_reason: str | None = Field(default=None, min_length=1, max_length=512)
    # 调用 Field 获取 initial_pool_id，供后续业务分支继续处理。
    initial_pool_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 system_zero_cost_reason，供后续业务分支继续处理。
    system_zero_cost_reason: str | None = Field(default=None, max_length=512)
    # 调用 Field 获取 system_zero_cost_purpose，供后续业务分支继续处理。
    system_zero_cost_purpose: str | None = Field(default=None, max_length=512)

    # 业务意图：校验 auth_scheme 与密钥字段组合是否合法。
    @model_validator(mode="after")
    def validate_auth(self):
        """校验 auth_scheme 与密钥字段组合是否合法。"""
        # api_key 模式必须收到明文密钥，供凭据保险库存储。
        if self.auth_scheme == "api_key" and not self.api_key:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("api_key is required for api_key auth")
        # none 模式不允许同时携带密钥，避免误把秘密留在请求对象中。
        if self.auth_scheme == "none" and self.api_key:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("api_key must be empty for none auth")
        # exempt 治理模式必须有审批依据，确保零成本路径可审计。
        if self.governance_mode == "exempt" and not self.governance_exemption_reason:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("governance_exemption_reason is required for exempt mode")
        # 非 exempt 模式不接受豁免原因，防止状态和审批字段不一致。
        if self.governance_mode != "exempt" and self.governance_exemption_reason:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("governance_exemption_reason is only valid for exempt mode")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self


# 业务意图：更新本地推理账户的请求体。
class LocalAccountUpdateBody(BaseModel):
    """更新本地推理账户的请求体。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 account_label，供后续业务分支继续处理。
    account_label: str | None = Field(default=None, min_length=1, max_length=128)
    # 调用 Field 获取 endpoint，供后续业务分支继续处理。
    endpoint: str | None = Field(default=None, min_length=1, max_length=512)
    # 调用 Field 获取 network_policy_id，供后续业务分支继续处理。
    network_policy_id: int | None = Field(default=None, gt=0)
    # 准备 auth_scheme，作为当前流程的中间状态或输出数据。
    auth_scheme: Literal["none", "api_key"] | None = None
    # 调用 Field 获取 api_key，供后续业务分支继续处理。
    api_key: str | None = Field(default=None, min_length=1, max_length=8192)
    # 调用 Field 获取 max_concurrency，供后续业务分支继续处理。
    max_concurrency: int | None = Field(default=None, ge=1, le=100000)
    # 调用 Field 获取 priority，供后续业务分支继续处理。
    priority: int | None = Field(default=None, ge=0, le=100000)
    # 调用 Field 获取 weight，供后续业务分支继续处理。
    weight: Decimal | None = Field(default=None, gt=0)
    # 准备 manual_status，作为当前流程的中间状态或输出数据。
    manual_status: Literal["enabled", "disabled"] | None = None
    # 准备 governance_mode，作为当前流程的中间状态或输出数据。
    governance_mode: Literal["payg", "exempt"] | None = None
    # 调用 Field 获取 governance_exemption_reason，供后续业务分支继续处理。
    governance_exemption_reason: str | None = Field(default=None, min_length=1, max_length=512)


# 业务意图：试推理请求体。
class InferenceTestBody(BaseModel):
    """试推理请求体。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 account_id，供后续业务分支继续处理。
    account_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 pool_id，供后续业务分支继续处理。
    pool_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 model_binding_id，供后续业务分支继续处理。
    model_binding_id: int = Field(gt=0)
    # 调用 Field 获取 prompt，供后续业务分支继续处理。
    prompt: str = Field(min_length=1, max_length=2000)
    # 调用 Field 获取 max_output_tokens，供后续业务分支继续处理。
    max_output_tokens: int = Field(default=64, ge=1, le=128)

    # 业务意图：校验试推理目标类型与 ID。
    @model_validator(mode="after")
    def validate_target(self):
        """校验试推理目标类型与 ID。"""
        # account_id 与 pool_id 必须二选一：等同或同时为空都不能确定测试目标。
        if (self.account_id is None) == (self.pool_id is None):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("exactly one of account_id or pool_id is required")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self


# 业务意图：模型绑定映射更新请求体。
class ModelMappingBody(BaseModel):
    """确认账号能力；集合归属由集合 API 单独维护。"""

    # 经 ConfigDict 取得 model_config，供 local_inference_api 后续步骤使用
    model_config = ConfigDict(extra="forbid")

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 准备 enabled，作为当前流程的中间状态或输出数据。
    enabled: bool = True


# 业务意图：校验本地推理读权限。
def _require_read(user: User) -> None:
    """校验本地推理读权限。"""
    # 读角色集合之外的用户不能访问本地供应资源，异常会由 API 入口统一转换。
    if user.role not in _READ_ROLES:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_PERMISSION_DENIED", "无本地推理查看权限", status_code=403)


# 业务意图：校验本地推理管理权限。
def _require_manage(user: User, *, platform: bool = False) -> None:
    """校验本地推理管理权限。"""
    # 平台网络策略仍由管理员配置；企业凭据与执行动作禁止管理员旁路。
    if platform and user.is_admin():
        # 在 _require_manage 此路径结束处理，避免落入后续不适用的操作
        return
    # 用 user.role、_MANAGE_ROLES、user.enterprise_id 守住此处前置约束，不满足合法路径时立即拒绝继续
    if user.role not in _MANAGE_ROLES or user.enterprise_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_PERMISSION_DENIED", "无本地推理管理权限", status_code=403)


# 业务意图：解析当前用户企业 scope_key。
def _scope(user: User, requested: int | None, *, system: bool = False) -> tuple[int | None, str, str]:
    """解析当前用户企业 scope_key。"""
    # 根据 system 选择对应业务分支。
    if system:
        # 系统作用域只允许平台管理员，其他角色在此处提前结束。
        if user.role != "admin":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_PERMISSION_DENIED", "系统资源仅平台管理员可管理", status_code=403)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None, "system", "system"
    # 根据 user.role == 'admin' 选择对应业务分支。
    if user.role == "admin":
        # 管理员访问企业作用域时必须显式指定企业，避免把目标落到不明确的 scope。
        if requested is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("enterprise_selection_required", "请选择企业", status_code=400)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return requested, "enterprise", f"enterprise:{requested}"
    # 准备 owner，作为当前流程的中间状态或输出数据。
    owner = user.enterprise_id
    # 普通用户必须有自身企业且不能用不同 requested 值跨企业访问。
    if not isinstance(owner, int) or (requested is not None and requested != owner):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_PERMISSION_DENIED", "禁止跨企业访问", status_code=403)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return owner, "enterprise", f"enterprise:{owner}"


# 业务意图：判断资源在当前用户 scope 下是否可见。
def _visible(model, user: User, enterprise_id: int | None):
    """判断资源在当前用户 scope 下是否可见。"""
    # 根据 user.role == 'admin' 选择对应业务分支。
    if user.role == "admin":
        # 管理员未指定企业时可见系统资源和所有企业资源，返回空条件交给调用方保持全量查询。
        if enterprise_id is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return ()
        # 指定企业时只保留系统资源或该企业 scope 内的资源。
        return (
            or_(
                and_(model.enterprise_id.is_(None), model.scope_key == "system"),
                and_(model.enterprise_id == enterprise_id, model.scope_key == f"enterprise:{enterprise_id}"),
            ),
        )
    # 根据 user.enterprise_id is None 选择对应业务分支。
    if user.enterprise_id is None:
        # 没有关联企业的非管理员没有可见资源，用不可能的 enterprise_id 保持查询形状一致。
        return (model.enterprise_id == -1,)
    # 企业业务供给只属于本企业；系统网络策略仍可作为平台参数读取。
    if model in (Provider, ProviderAccount, AccountPool):
        # 用 enterprise_id、user.enterprise_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if enterprise_id not in (None, user.enterprise_id):
            # 终止 _visible 此条失败路径，将异常交给调用方决定后续处理
            raise LocalInferenceError("LOCAL_PERMISSION_DENIED", "禁止跨企业访问", status_code=403)
        # 将 model.enterprise_id、user.enterprise_id、model.scope_key 交还调用方，作为 _visible 的处理结果
        return (model.enterprise_id == user.enterprise_id, model.scope_key == f"enterprise:{user.enterprise_id}")
    # 非业务系统资源的既有可见性保持不变。
    return (
        or_(
            and_(model.enterprise_id.is_(None), model.scope_key == "system"),
            and_(model.enterprise_id == user.enterprise_id, model.scope_key == f"enterprise:{user.enterprise_id}"),
        ),
    )


# 业务意图：写入本地推理相关审计日志。
async def _audit(
    db: AsyncSession,
    user_id: int,
    action: str,
    target_type: str,
    target_id: int,
    enterprise_id: int | None,
    detail: dict[str, Any] | None = None,
) -> None:
    """写入本地推理相关审计日志。"""
    # 调用 log 完成当前阶段的外部交互或状态处理。
    await AuditService.log(
        db,
        user_id=user_id,
        enterprise_id=enterprise_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=detail,
        is_privileged=True,
    )


# 业务意图：将 LocalInferenceError 转为统一错误响应。
def _error(request: Request, exc: Exception):
    """将 LocalInferenceError 转为统一错误响应。"""
    # 领域错误可安全暴露稳定 code/message；其他异常统一隐藏底层细节。
    if isinstance(exc, LocalInferenceError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc.code, exc.safe_message, exc.status_code)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return error_response(request, "LOCAL_OPERATION_FAILED", "本地推理操作失败", 400)


# 业务意图：校验网络策略字段组合。
def _validate_policy(body: NetworkPolicyBody) -> None:
    """校验网络策略字段组合。"""
    # 每个 CIDR 都必须能解析，且 loopback/链路本地网段遵守显式安全策略。
    for value in body.allowed_cidrs:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 ip_network 获取 network，供后续业务分支继续处理。
            network = ipaddress.ip_network(value, strict=False)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError:
            # 解析失败无法形成可靠 IP 白名单，立即结束为 endpoint 错误。
            raise LocalInferenceError("LOCAL_ENDPOINT_NOT_ALLOWED", f"无效 CIDR: {value}") from None
        # loopback 只有请求显式打开 allow_loopback 才可进入策略。
        if network.is_loopback and not body.allow_loopback:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_ENDPOINT_NOT_ALLOWED", "loopback CIDR 需要显式允许 loopback")
        # 链路本地网段包含云元数据风险，无论其他字段如何配置都拒绝。
        if network.network_address.is_link_local:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_ENDPOINT_METADATA_BLOCKED", "禁止授权链路本地网段")
    # 端口必须落在 TCP 有效范围内，否则策略无法用于连接。
    if any(port < 1 or port > 65535 for port in body.allowed_ports):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_ENDPOINT_NOT_ALLOWED", "网络策略端口无效")
    # 没有 host pattern/DNS suffix 时，至少要提供字面单 IP CIDR 才能限制目标。
    if not body.allowed_host_patterns and not body.allowed_dns_suffixes:
        # 准备 literals，作为当前流程的中间状态或输出数据。
        literals = []
        # 只收集 /32 或 /128 精确地址；更宽网段不能替代主机限制。
        for value in body.allowed_cidrs:
            # 根据 ipaddress.ip_network(value, strict=False).prefixlen in {32, 128} 选择对应业务分支。
            if ipaddress.ip_network(value, strict=False).prefixlen in {32, 128}:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                literals.append(value)
        # 没有任何精确地址时结束为策略不安全。
        if not literals:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_ENDPOINT_NOT_ALLOWED", "网络策略必须限制主机或 DNS 后缀")


# 业务意图：按 ID 与可见性加载本地供应商。
async def _provider(
    db: AsyncSession, provider_id: int, user: User, enterprise_id: int | None = None
) -> Provider | None:
    """按 ID 与可见性加载本地供应商。"""
    # 调用 scalar 获取 row，供后续业务分支继续处理。
    row = await db.scalar(
        select(Provider).where(
            Provider.id == provider_id,
            Provider.provider_type.in_(LOCAL_PROVIDER_TYPES),
            *_visible(Provider, user, enterprise_id),
        )
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return row if isinstance(row, Provider) else None


# 业务意图：按 ID 与可见性加载本地账户。
async def _account(
    db: AsyncSession, account_id: int, user: User, enterprise_id: int | None = None
) -> ProviderAccount | None:
    """按 ID 与可见性加载本地账户。"""
    # 调用 scalar 获取 row，供后续业务分支继续处理。
    row = await db.scalar(
        select(ProviderAccount)
        .join(Provider, Provider.id == ProviderAccount.provider_id)
        .where(
            ProviderAccount.id == account_id,
            Provider.provider_type.in_(LOCAL_PROVIDER_TYPES),
            *_visible(ProviderAccount, user, enterprise_id),
        )
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return row if isinstance(row, ProviderAccount) else None


# 业务意图：列出本地推理网络策略。
@router.get("/network-policies")
async def list_network_policies(
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """列出本地推理网络策略。

    业务用途：查看允许访问的 CIDR/Host/端口策略。

    权限要求：本地推理读权限。

    Returns:
        策略列表。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_read 完成当前阶段的外部交互或状态处理。
        _require_read(user)
        # 调用 _visible 获取 criteria，供后续业务分支继续处理。
        criteria = _visible(LocalInferenceNetworkPolicy, user, enterprise_id)
        # 根据 user.role != 'admin' 选择对应业务分支。
        if user.role != "admin":
            # 调用 _scope 获取 (owner, _scope_type, scope_key)，供后续业务分支继续处理。
            owner, _scope_type, scope_key = _scope(user, enterprise_id)
            # 准备 criteria，作为当前流程的中间状态或输出数据。
            criteria = (
                LocalInferenceNetworkPolicy.enterprise_id == owner,
                LocalInferenceNetworkPolicy.scope_key == scope_key,
            )
        # 调用 all 获取 rows，供后续业务分支继续处理。
        rows = (
            (
                await db.execute(
                    select(LocalInferenceNetworkPolicy)
                    .where(*criteria)
                    .order_by(LocalInferenceNetworkPolicy.scope, LocalInferenceNetworkPolicy.name)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, {"items": [public_model(row) for row in rows]})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 读操作不需要显式 rollback，但统一错误映射保持 API 响应格式一致。
        return _error(request, exc)


# 业务意图：创建网络策略。
@router.post("/network-policies")
async def create_network_policy(
    request: Request,
    body: NetworkPolicyBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """创建网络策略。

    业务用途：定义本地节点出站访问白名单，防 SSRF。

    权限要求：本地推理管理权限。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
        _require_manage(user, platform=True)
        # 调用 _scope 获取 (owner, scope, scope_key)，供后续业务分支继续处理。
        owner, scope, scope_key = _scope(
            user,
            body.enterprise_id,
            system=body.scope == "system",
        )
        # 调用 _validate_policy 完成当前阶段的外部交互或状态处理。
        _validate_policy(body)
        # 调用 LocalInferenceNetworkPolicy 获取 row，供后续业务分支继续处理。
        row = LocalInferenceNetworkPolicy(
            enterprise_id=owner,
            scope=scope,
            scope_key=scope_key,
            name=body.name.strip(),
            allowed_cidrs=sorted(set(body.allowed_cidrs)),
            allowed_host_patterns=sorted({value.lower().rstrip(".") for value in body.allowed_host_patterns}),
            allowed_dns_suffixes=sorted({value.lower().lstrip(".").rstrip(".") for value in body.allowed_dns_suffixes}),
            allowed_ports=sorted(set(body.allowed_ports)),
            allowed_schemes=sorted(set(body.allowed_schemes)),
            allow_loopback=body.allow_loopback,
            status=body.status,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(row)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(
            db, user.id, "local_inference.network_policy.create", "local_inference_network_policy", row.id, owner
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 校验、审计或提交任一失败都回滚，避免留下半条网络策略记录。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：更新网络策略。
@router.put("/network-policies/{policy_id}")
async def update_network_policy(
    policy_id: int,
    request: Request,
    body: NetworkPolicyBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """更新网络策略。

    权限要求：本地推理管理权限。

    Args:
        policy_id: 策略 ID。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
        _require_manage(user, platform=True)
        # 调用 _scope 获取 (owner, _scope_type, scope_key)，供后续业务分支继续处理。
        owner, _scope_type, scope_key = _scope(
            user,
            body.enterprise_id,
            system=body.scope == "system",
        )
        # 调用 where 获取 statement，供后续业务分支继续处理。
        statement = select(LocalInferenceNetworkPolicy).where(LocalInferenceNetworkPolicy.id == policy_id)
        # 根据 user.role != 'admin' 选择对应业务分支。
        if user.role != "admin":
            # 查询就限定认证企业，不能通过策略 ID 修改系统或其他企业的行。
            statement = statement.where(
                LocalInferenceNetworkPolicy.enterprise_id == owner,
                LocalInferenceNetworkPolicy.scope_key == scope_key,
            )
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        row = await db.scalar(statement)
        # 根据 row is None 选择对应业务分支。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_NETWORK_POLICY_NOT_FOUND", "网络策略不存在", status_code=404)
        # 作用域一旦创建不可迁移，防止策略被改挂到其他企业。
        if row.scope_key != scope_key:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_NETWORK_POLICY_SCOPE_IMMUTABLE", "网络策略作用域不可修改", status_code=409)
        # 调用 _validate_policy 完成当前阶段的外部交互或状态处理。
        _validate_policy(body)
        # 调用 strip 获取 row.name，供后续业务分支继续处理。
        row.name = body.name.strip()
        # 调用 sorted 获取 row.allowed_cidrs，供后续业务分支继续处理。
        row.allowed_cidrs = sorted(set(body.allowed_cidrs))
        # 调用 sorted 获取 row.allowed_host_patterns，供后续业务分支继续处理。
        row.allowed_host_patterns = sorted({value.lower().rstrip(".") for value in body.allowed_host_patterns})
        # 调用 sorted 获取 row.allowed_dns_suffixes，供后续业务分支继续处理。
        row.allowed_dns_suffixes = sorted(
            {value.lower().lstrip(".").rstrip(".") for value in body.allowed_dns_suffixes}
        )
        # 调用 sorted 获取 row.allowed_ports，供后续业务分支继续处理。
        row.allowed_ports = sorted(set(body.allowed_ports))
        # 调用 sorted 获取 row.allowed_schemes，供后续业务分支继续处理。
        row.allowed_schemes = sorted(set(body.allowed_schemes))
        # 准备 row.allow_loopback，作为当前流程的中间状态或输出数据。
        row.allow_loopback = body.allow_loopback
        # 准备 row.status，作为当前流程的中间状态或输出数据。
        row.status = body.status
        # 准备 row.version，作为当前流程的中间状态或输出数据。
        row.version += 1
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(
            db, user.id, "local_inference.network_policy.update", "local_inference_network_policy", row.id, owner
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 更新或审计失败时回滚字段修改，统一转换为安全错误响应。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：列出本地推理供应商。
@router.get("/providers")
async def list_local_providers(
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    status: str | None = Query(default=None),
    keyword: str = Query(default="", max_length=200),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """列出本地推理供应商。

    权限要求：读权限。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_read 完成当前阶段的外部交互或状态处理。
        _require_read(user)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [Provider.provider_type.in_(LOCAL_PROVIDER_TYPES), *_visible(Provider, user, enterprise_id)]
        # status/keyword 是可选筛选，缺省时保持本地供应商全集。
        if status:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(Provider.status == status)
        # 根据 keyword.strip() 选择对应业务分支。
        if keyword.strip():
            # 准备 pattern，作为当前流程的中间状态或输出数据。
            pattern = f"%{keyword.strip()}%"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(or_(Provider.name.like(pattern), Provider.code.like(pattern)))
        # 调用 int 获取 total，供后续业务分支继续处理。
        total = int(await db.scalar(select(func.count()).select_from(Provider).where(*conditions)) or 0)
        # 调用 all 获取 rows，供后续业务分支继续处理。
        rows = (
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
        # 仅按当前分页父集合合批；HTTP 每页最多 200 家，空页不查询节点或模型。
        accounts_by_provider: dict[int, list[ProviderAccount]] = defaultdict(list)
        # 为 list_local_providers 固定 enabled_model_counts 的成员与顺序，后续处理以此集合为边界
        enabled_model_counts: dict[int, int] = {}
        # 依据 rows 区分处理路径，保证 list_local_providers 只执行适用分支
        if rows:
            # ID 与 scope 必须成对保留，不能用两个独立 IN 扩大账户可见范围。
            account_conditions = or_(
                *(
                    and_(ProviderAccount.provider_id == row.id, ProviderAccount.scope_key == row.scope_key)
                    for row in rows
                )
            )
            # 继续读取 ORM 实体保留 identity map/autoflush；归组 ID 单独取 SQL 值，避免陈旧实体归错组。
            for provider_id, account in (
                await db.execute(select(ProviderAccount.provider_id, ProviderAccount).where(account_conditions))
            ).all():
                # 通过 accounts_by_provider[索引].append 维护 list_local_providers 的阶段集合，使后续成员处理基于最新状态
                accounts_by_provider[provider_id].append(account)
            # 原模型条件保持，只在数据库按供应商汇总计数；不加载全部模型实体。
            enabled_model_counts = {
                provider_id: int(model_count)
                for provider_id, model_count in (
                    await db.execute(
                        select(ProviderModel.provider_id, func.count())
                        .where(
                            ProviderModel.provider_id.in_([row.id for row in rows]),
                            ProviderModel.is_active.is_(True),
                            ProviderModel.availability_status == "available",
                        )
                        .group_by(ProviderModel.provider_id)
                    )
                ).all()
            }
        # 按原父行顺序生成摘要；消费后释放该组引用，健康判断仍使用原 Python 语义。
        items = []
        # 逐轮处理 rows，使 list_local_providers 按声明的范围推进
        for row in rows:
            # 经 accounts_by_provider.pop 取得 accounts，供 list_local_providers 后续步骤使用
            accounts = accounts_by_provider.pop(row.id, [])
            # 经 public_model 取得 payload，供 list_local_providers 后续步骤使用
            payload = public_model(row)
            # 经 enabled_model_counts.get 取得 enabled_model_count，供 list_local_providers 后续步骤使用
            enabled_model_count = enabled_model_counts.get(row.id, 0)
            # 调用 update 完成当前阶段的外部交互或状态处理。
            payload.update(
                {
                    "node_count": len(accounts),
                    "healthy_node_count": sum(item.last_probe_status == "healthy" for item in accounts),
                    "enabled_model_count": enabled_model_count,
                    "overall_status": "healthy"
                    if accounts and all(item.last_probe_status == "healthy" for item in accounts)
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else "degraded"
                    if any(item.last_probe_status in {"healthy", "degraded"} for item in accounts)
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else "unavailable",
                    "last_probe_at": max((item.last_probe_at for item in accounts if item.last_probe_at), default=None),
                }
            )
            # 统计结果已经折叠到供应商摘要，继续处理下一行。
            items.append(payload)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, {"items": items, "page": page, "per_page": per_page, "total": total})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 任一供应商或模型统计查询失败时返回统一错误，不暴露底层查询细节。
        return _error(request, exc)


# 业务意图：创建本地推理供应商（Ollama/vLLM 等类型）。
@router.post("/providers")
async def create_local_provider(
    request: Request,
    body: LocalProviderBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """创建本地推理供应商（Ollama/vLLM 等类型）。

    权限要求：管理权限。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
        _require_manage(user)
        # code 是外部稳定标识，只接受约定的小写起始格式。
        if not _CODE_PATTERN.fullmatch(body.code):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_PROVIDER_CODE_INVALID", "Provider code 格式无效")
        # 调用 _scope 获取 (owner, scope, scope_key)，供后续业务分支继续处理。
        owner, scope, scope_key = _scope(user, body.enterprise_id)
        # 调用 Provider 获取 row，供后续业务分支继续处理。
        row = Provider(
            enterprise_id=owner,
            scope=scope,
            scope_key=scope_key,
            code=body.code,
            name=body.name.strip(),
            api_base_url="",
            provider_type=body.provider_type,
            adapter_config=validate_adapter_config(body.adapter_config),
            request_timeout_ms=body.request_timeout_ms,
            probe_enabled=body.probe_enabled,
            probe_recovery_minutes=body.probe_recovery_minutes,
            status=body.status,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(row)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(
            db, user.id, "local_inference.provider.create", "provider", row.id, owner, {"adapter": row.provider_type}
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # provider、审计或提交失败时回滚创建事务，避免留下不可用的 provider。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：获取本地供应商详情。
@router.get("/providers/{provider_id}")
async def get_local_provider(
    provider_id: int,
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取本地供应商详情。

    Args:
        provider_id: 供应商 ID。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_read 完成当前阶段的外部交互或状态处理。
        _require_read(user)
        # 调用 _provider 获取 row，供后续业务分支继续处理。
        row = await _provider(db, provider_id, user, enterprise_id)
        # 不存在或不可见的 provider 统一转换为 not_found。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_PROVIDER_NOT_FOUND", "本地 Provider 不存在", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 查询或响应序列化异常统一映射为本地推理错误。
        return _error(request, exc)


# 业务意图：更新本地供应商配置。
@router.put("/providers/{provider_id}")
async def update_local_provider(
    provider_id: int,
    request: Request,
    body: LocalProviderUpdateBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """更新本地供应商配置。

    权限要求：管理权限。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
        _require_manage(user)
        # 调用 _provider 获取 row，供后续业务分支继续处理。
        row = await _provider(db, provider_id, user, body.enterprise_id)
        # 系统 provider 只有 admin 可管理；普通用户也不能更新不可见 provider。
        if row is None or (row.scope == "system" and user.role != "admin"):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_PROVIDER_NOT_FOUND", "本地 Provider 不存在", status_code=404)
        # 调用 model_dump 获取 values，供后续业务分支继续处理。
        values = body.model_dump(exclude_unset=True, exclude={"enterprise_id"})
        # 根据 'adapter_config' in values 选择对应业务分支。
        if "adapter_config" in values:
            # 只有提交 adapter_config 时重新执行敏感字段和路径校验。
            values["adapter_config"] = validate_adapter_config(values["adapter_config"])
        # 仅应用请求中出现的字段，未提供字段保持原值。
        for key, value in values.items():
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            setattr(row, key, value)
        # 准备 row.version，作为当前流程的中间状态或输出数据。
        row.version += 1
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(
            db,
            user.id,
            "local_inference.provider.update",
            "provider",
            row.id,
            row.enterprise_id,
            {"adapter": row.provider_type},
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # provider 更新、配置校验或审计提交失败时回滚本次修改。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：列出某供应商下的本地账户/节点。
@router.get("/providers/{provider_id}/accounts")
async def list_local_accounts(
    provider_id: int,
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """列出某供应商下的本地账户/节点。

    Args:
        provider_id: 供应商 ID。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_read 完成当前阶段的外部交互或状态处理。
        _require_read(user)
        # 调用 _provider 获取 provider，供后续业务分支继续处理。
        provider = await _provider(db, provider_id, user, enterprise_id)
        # provider 不存在或超出 scope 时不查询其账户。
        if provider is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_PROVIDER_NOT_FOUND", "本地 Provider 不存在", status_code=404)
        # 调用 all 获取 rows，供后续业务分支继续处理。
        rows = (
            (
                await db.execute(
                    select(ProviderAccount)
                    .where(
                        ProviderAccount.provider_id == provider.id,
                        ProviderAccount.scope_key == provider.scope_key,
                    )
                    .order_by(ProviderAccount.priority, ProviderAccount.id)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {"items": [public_model(row, hidden={"credential_id"}) for row in rows]},
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 账户列表查询失败时不继续组装响应，直接返回统一安全错误。
        return _error(request, exc)


# 业务意图：为本地供应商创建账户（endpoint+鉴权）。
@router.post("/providers/{provider_id}/accounts")
async def create_local_account(
    provider_id: int,
    request: Request,
    body: LocalAccountBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """为本地供应商创建账户（endpoint+鉴权）。

    权限要求：管理权限。密钥经凭证保险库存储。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
        _require_manage(user)
        # 调用 _provider 获取 provider，供后续业务分支继续处理。
        provider = await _provider(db, provider_id, user, body.enterprise_id)
        # provider 不存在、不可见或为非管理员不可管理的系统资源时立即结束。
        if provider is None or (provider.scope == "system" and user.role != "admin"):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_PROVIDER_NOT_FOUND", "本地 Provider 不存在", status_code=404)
        # 调用 scalar 获取 policy，供后续业务分支继续处理。
        policy = await db.scalar(
            select(LocalInferenceNetworkPolicy).where(
                LocalInferenceNetworkPolicy.id == body.network_policy_id,
                LocalInferenceNetworkPolicy.scope_key == provider.scope_key,
                LocalInferenceNetworkPolicy.status == "active",
            )
        )
        # 账户引用的网络策略必须与 provider 同 scope 且保持 active。
        if policy is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_NETWORK_POLICY_NOT_FOUND", "网络策略不可用", status_code=404)
        # 系统账号必须提供零成本审批依据，避免绕过治理计费规则。
        if provider.scope == "system" and not body.system_zero_cost_reason:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError(
                "system_zero_cost_approval_required", "系统账号需要零成本审批依据", status_code=409
            )
        # 准备 credential_id，作为当前流程的中间状态或输出数据。
        credential_id = None
        # 仅 api_key 模式创建凭据；none 模式保持 credential_id 为空。
        if body.auth_scheme == "api_key":
            # 调用 create_api_key_credential 获取 credential_id，供后续业务分支继续处理。
            credential_id = await create_api_key_credential(
                db,
                enterprise_id=provider.enterprise_id,
                provider_id=provider.id,
                label=f"local-inference:{body.account_label}",
                secret=str(body.api_key),
            )
        # 调用 ProviderAccount 获取 row，供后续业务分支继续处理。
        row = ProviderAccount(
            enterprise_id=provider.enterprise_id,
            scope=provider.scope,
            scope_key=provider.scope_key,
            provider_id=provider.id,
            provider_scope_key=provider.scope_key,
            account_label=body.account_label.strip(),
            base_url=normalize_endpoint(provider.provider_type, body.endpoint),
            availability_mode="unlimited",
            purchase_tier=None,
            auth_scheme=body.auth_scheme,
            credential_id=credential_id,
            network_policy_id=body.network_policy_id,
            manual_status=body.manual_status,
            max_concurrency=body.max_concurrency,
            priority=body.priority,
            weight=body.weight,
            evidence_mode="response_usage",
            governance_mode=body.governance_mode,
            governance_exemption_reason=body.governance_exemption_reason,
            governance_exemption_approved_by_user_id=(user.id if body.governance_mode == "exempt" else None),
            governance_exemption_approved_at=(_now() if body.governance_mode == "exempt" else None),
            system_zero_cost_approved_by_user_id=user.id if provider.scope == "system" else None,
            system_zero_cost_approved_at=_now() if provider.scope == "system" else None,
            system_zero_cost_reason=body.system_zero_cost_reason if provider.scope == "system" else None,
            system_zero_cost_purpose=body.system_zero_cost_purpose or "local inference"
            if provider.scope == "system"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None,
            unknown_usage_sla_seconds=86400,
            unknown_usage_policy_version="unknown-usage-v1",
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(row)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 指定初始池时校验池属于同一 scope/provider，再写入成员关系。
        if body.initial_pool_id is not None:
            # 调用 scalar 获取 pool，供后续业务分支继续处理。
            pool = await db.scalar(
                select(AccountPool).where(
                    AccountPool.id == body.initial_pool_id,
                    AccountPool.scope_key == provider.scope_key,
                    AccountPool.provider_id == provider.id,
                )
            )
            # 池不存在或指向其他供应商时拒绝创建关联，整个事务随后回滚。
            if pool is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise LocalInferenceError("LOCAL_POOL_NOT_FOUND", "账号池不存在或作用域不匹配", status_code=404)
            # 调用 add_account_to_pool 完成当前阶段的外部交互或状态处理。
            await add_account_to_pool(db, pool=pool, account=row, at=utc_now())
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(
            db,
            user.id,
            "local_inference.account.create",
            "provider_account",
            row.id,
            row.enterprise_id,
            {"adapter": provider.provider_type},
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row, hidden={"credential_id"}), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except PoolMembershipError as exc:
        # 成员约束异常使用其稳定业务码返回，并回滚账户创建事务。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc.code, str(exc), exc.status_code)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 其他创建异常同样回滚，避免留下半成品账户或凭据。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：更新本地账户 endpoint/鉴权/状态。
@router.put("/accounts/{account_id}")
async def update_local_account(
    account_id: int,
    request: Request,
    body: LocalAccountUpdateBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """更新本地账户 endpoint/鉴权/状态。

    权限要求：管理权限。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
        _require_manage(user)
        # 调用 _account 获取 row，供后续业务分支继续处理。
        row = await _account(db, account_id, user, body.enterprise_id)
        # 不存在、不可见或非 admin 访问系统账号时不继续修改。
        if row is None or (row.scope == "system" and user.role != "admin"):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_ACCOUNT_NOT_FOUND", "本地推理节点不存在", status_code=404)
        # 调用 get 获取 provider，供后续业务分支继续处理。
        provider = await db.get(Provider, row.provider_id)
        # provider 被删除时账户无法再规范化 endpoint，直接结束为 not_found。
        if provider is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_PROVIDER_NOT_FOUND", "本地 Provider 不存在", status_code=404)
        # 调用 model_dump 获取 values，供后续业务分支继续处理。
        values = body.model_dump(
            exclude_unset=True,
            exclude={"enterprise_id", "api_key", "auth_scheme", "governance_exemption_reason"},
        )
        # endpoint 变更需要重新走协议、host 和路径规范化。
        if "endpoint" in values:
            # 调用 normalize_endpoint 获取 row.base_url，供后续业务分支继续处理。
            row.base_url = normalize_endpoint(provider.provider_type, values.pop("endpoint"))
        # 根据 'network_policy_id' in values 选择对应业务分支。
        if "network_policy_id" in values:
            # 调用 scalar 获取 policy，供后续业务分支继续处理。
            policy = await db.scalar(
                select(LocalInferenceNetworkPolicy).where(
                    LocalInferenceNetworkPolicy.id == values["network_policy_id"],
                    LocalInferenceNetworkPolicy.scope_key == row.scope_key,
                    LocalInferenceNetworkPolicy.status == "active",
                )
            )
            # 新策略必须属于账户 scope 且仍为 active。
            if policy is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise LocalInferenceError("LOCAL_NETWORK_POLICY_NOT_FOUND", "网络策略不可用", status_code=404)
        # 只写入请求中出现且已排除敏感认证字段的普通属性。
        for key, value in values.items():
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            setattr(row, key, value)
        # 准备 target_governance_mode，作为当前流程的中间状态或输出数据。
        target_governance_mode = body.governance_mode or row.governance_mode
        # exempt 模式要求新原因或沿用旧原因，并记录当前审批人/时间。
        if target_governance_mode == "exempt":
            # 准备 reason，作为当前流程的中间状态或输出数据。
            reason = body.governance_exemption_reason or row.governance_exemption_reason
            # 没有任何原因时拒绝进入豁免状态。
            if not reason:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise LocalInferenceError(
                    "LOCAL_GOVERNANCE_EXEMPTION_REASON_REQUIRED",
                    "显式治理豁免必须提供原因",
                )
            # 准备 row.governance_exemption_reason，作为当前流程的中间状态或输出数据。
            row.governance_exemption_reason = reason
            # 准备 row.governance_exemption_approved_by_user_id，作为当前流程的中间状态或输出数据。
            row.governance_exemption_approved_by_user_id = user.id
            # 调用 _now 获取 row.governance_exemption_approved_at，供后续业务分支继续处理。
            row.governance_exemption_approved_at = _now()
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 非豁免模式不允许携带原因，并清理历史审批字段。
            if body.governance_exemption_reason is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise LocalInferenceError(
                    "LOCAL_GOVERNANCE_EXEMPTION_REASON_INVALID",
                    "非豁免模式不能设置治理豁免原因",
                )
            # 准备 row.governance_exemption_reason，作为当前流程的中间状态或输出数据。
            row.governance_exemption_reason = None
            # 准备 row.governance_exemption_approved_by_user_id，作为当前流程的中间状态或输出数据。
            row.governance_exemption_approved_by_user_id = None
            # 准备 row.governance_exemption_approved_at，作为当前流程的中间状态或输出数据。
            row.governance_exemption_approved_at = None
        # none 会清除旧凭据；api_key 必须提供新密钥后才替换凭据引用。
        if body.auth_scheme == "none":
            # 准备 row.auth_scheme，作为当前流程的中间状态或输出数据。
            row.auth_scheme = "none"
            # 准备 row.credential_id，作为当前流程的中间状态或输出数据。
            row.credential_id = None
        # 根据 body.auth_scheme == 'api_key' 选择对应业务分支。
        elif body.auth_scheme == "api_key":
            # api_key 更新缺少新秘密时结束为认证错误，避免复用未知旧值。
            if not body.api_key:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise LocalInferenceError("LOCAL_AUTH_FAILED", "更新 API Key 认证时必须提交新密钥")
            # 调用 create_api_key_credential 获取 row.credential_id，供后续业务分支继续处理。
            row.credential_id = await create_api_key_credential(
                db,
                enterprise_id=row.enterprise_id,
                provider_id=row.provider_id,
                label=f"local-inference:{row.account_label}",
                secret=body.api_key,
            )
            # 准备 row.auth_scheme，作为当前流程的中间状态或输出数据。
            row.auth_scheme = "api_key"
        # 凭据/鉴权改变必须使旧发现确认和已冻结来源失效。
        if body.auth_scheme is not None:
            # 保存 row.credential_generation 的阶段状态，供 update_local_account 后续判断与输出复用
            row.credential_generation = (row.credential_generation or 1) + 1
        # 准备 row.version，作为当前流程的中间状态或输出数据。
        row.version += 1
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(db, user.id, "local_inference.account.update", "provider_account", row.id, row.enterprise_id)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row, hidden={"credential_id"}))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # endpoint、认证、治理或审计更新失败时回滚，避免账户只应用部分字段。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：对本地账户做连通诊断（不含写模型同步）。
@router.post("/accounts/{account_id}/diagnostics")
async def diagnose_local_account(
    account_id: int,
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """对本地账户做连通诊断（不含写模型同步）。

    权限要求：管理或运维读权限。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
        _require_manage(user)
        # 调用 _account 获取 row，供后续业务分支继续处理。
        row = await _account(db, account_id, user, enterprise_id)
        # 账户不可见或不存在时不执行网络探测。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_ACCOUNT_NOT_FOUND", "本地推理节点不存在", status_code=404)
        # 探测会结束读事务，先保留审计身份，避免之后读取已过期的 ORM 对象。
        actor_id, target_id, owner = user.id, row.id, row.enterprise_id
        # 调用 probe_account 获取 result，供后续业务分支继续处理。
        result = await probe_account(db, row, commit_result=False)
        # 准备 stages，作为当前流程的中间状态或输出数据。
        stages = [
            {"stage": "configuration", "status": "passed", "code": "LOCAL_CONFIG_VALID"},
            {"stage": "network_policy", "status": "passed", "code": "LOCAL_NETWORK_POLICY_ALLOWED"},
            {
                "stage": "protocol",
                "status": "passed" if result["status"] == "healthy" else "failed",
                "code": result["diagnostic_code"],
            },
        ]
        # 诊断只写入审计记录和探测结果，不在此处排队模型同步。
        await _audit(
            db,
            actor_id,
            "local_inference.diagnostic.run",
            "provider_account",
            target_id,
            owner,
            {"result_code": result["diagnostic_code"], "latency_ms": result.get("latency_ms")},
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, {"account_id": target_id, "stages": stages, "result": result})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 探测或审计提交失败时回滚本次诊断结果，并隐藏底层异常细节。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：触发本地账户健康探测并落库结果。
@router.post("/accounts/{account_id}/probe")
async def probe_local_account(
    account_id: int,
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """触发本地账户健康探测并落库结果。

    权限要求：管理权限。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
        _require_manage(user)
        # 调用 _account 获取 row，供后续业务分支继续处理。
        row = await _account(db, account_id, user, enterprise_id)
        # 账户不可见或不存在时拒绝手动探测。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_ACCOUNT_NOT_FOUND", "本地推理节点不存在", status_code=404)
        # 准备 (actor_id, target_id, owner)，作为当前流程的中间状态或输出数据。
        actor_id, target_id, owner = user.id, row.id, row.enterprise_id
        # 调用 probe_account 获取 result，供后续业务分支继续处理。
        result = await probe_account(db, row, commit_result=False)
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(
            db,
            actor_id,
            "local_inference.probe.run",
            "provider_account",
            target_id,
            owner,
            {"result_code": result["diagnostic_code"], "latency_ms": result.get("latency_ms")},
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, result)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 手动探测写入失败时回滚，避免将不完整的健康状态留在数据库中。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：创建模型同步任务并入队。
async def _queue_sync(
    request: Request,
    db: AsyncSession,
    user: User,
    *,
    target_type: str,
    target_id: int,
    enterprise_id: int | None,
    idempotency_key: str | None,
):
    """创建模型同步任务并入队。"""
    # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
    _require_manage(user)
    # 准备 target，作为当前流程的中间状态或输出数据。
    target: ProviderAccount | Provider | AccountPool | None
    # target_type 决定加载账户、供应商或账户池，并沿用当前用户可见 scope。
    if target_type == "account":
        # account 目标只解析一个可见账户，找不到时由下方统一返回 target_not_found。
        target = await _account(db, target_id, user, enterprise_id)
    # 根据 target_type == 'provider' 选择对应业务分支。
    elif target_type == "provider":
        # provider 目标保留供应商 scope，后台 worker 后续再展开其账户集合。
        target = await _provider(db, target_id, user, enterprise_id)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 其余入口按 pool 处理，并用同一可见性谓词限制账户池查询。
        conditions = [AccountPool.id == target_id, *_visible(AccountPool, user, enterprise_id)]
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        row = await db.scalar(select(AccountPool).where(*conditions))
        # 准备 target，作为当前流程的中间状态或输出数据。
        target = row if isinstance(row, AccountPool) else None
    # 目标不存在时不创建任务，避免形成无法消费的孤儿同步记录。
    if target is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_SYNC_TARGET_NOT_FOUND", "同步目标不存在", status_code=404)
    # 提供幂等键时返回同 scope 下已有任务，结束本次请求而不重复入队。
    if idempotency_key:
        # 调用 scalar 获取 existing，供后续业务分支继续处理。
        existing = await db.scalar(
            select(LocalInferenceModelSync).where(
                LocalInferenceModelSync.scope_key == target.scope_key,
                LocalInferenceModelSync.idempotency_key == idempotency_key,
            )
        )
        # 已有任务直接返回 200；后续建任务和审计逻辑不再执行。
        if existing is not None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return response(
                request,
                public_model(existing, hidden={"claim_token", "claim_expires_at"}),
                status_code=200,
            )
    # 调用 LocalInferenceModelSync 获取 task，供后续业务分支继续处理。
    task = LocalInferenceModelSync(
        enterprise_id=target.enterprise_id,
        scope=target.scope,
        scope_key=target.scope_key,
        target_type=target_type,
        target_id=target_id,
        requested_by_user_id=user.id,
        idempotency_key=idempotency_key,
        status="queued",
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(task)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 调用 _audit 完成当前阶段的外部交互或状态处理。
    await _audit(
        db,
        user.id,
        "local_inference.model_sync.create",
        "local_inference_model_sync",
        task.id,
        task.enterprise_id,
        {"target_type": target_type, "target_id": target_id},
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 调用 refresh 完成当前阶段的外部交互或状态处理。
    await db.refresh(task)
    # 新任务已提交并刷新 ID，202 表示交由后台 worker 异步执行。
    return response(request, public_model(task, hidden={"claim_token", "claim_expires_at"}), status_code=202)


# 业务意图：为单个账户排队模型发现同步。
@router.post("/accounts/{account_id}/model-syncs")
async def queue_account_sync(
    account_id: int,
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """为单个账户排队模型发现同步。

    业务用途：拉取节点模型列表并更新绑定。

    权限要求：管理权限。

    Args:
        account_id: 账户 ID。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 单账户入口只负责指定 target_type/ID，实际权限和幂等逻辑由共用函数处理。
        return await _queue_sync(
            request,
            db,
            user,
            target_type="account",
            target_id=account_id,
            enterprise_id=enterprise_id,
            idempotency_key=idempotency_key,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 入队失败回滚事务并转换为统一本地推理错误。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：为供应商下全部账户排队模型同步。
@router.post("/providers/{provider_id}/model-syncs")
async def queue_provider_sync(
    provider_id: int,
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """为供应商下全部账户排队模型同步。

    Args:
        provider_id: 供应商 ID。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # provider 入口将其名下账户作为后台同步目标集合。
        return await _queue_sync(
            request,
            db,
            user,
            target_type="provider",
            target_id=provider_id,
            enterprise_id=enterprise_id,
            idempotency_key=idempotency_key,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # provider 同步入队失败时回滚，避免生成半成品任务或审计记录。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：为账户池成员排队模型同步。
@router.post("/account-pools/{pool_id}/model-syncs")
async def queue_pool_sync(
    pool_id: int,
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """为账户池成员排队模型同步。

    Args:
        pool_id: 池 ID。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # pool 入口将启用成员账户作为后台同步目标集合。
        return await _queue_sync(
            request,
            db,
            user,
            target_type="pool",
            target_id=pool_id,
            enterprise_id=enterprise_id,
            idempotency_key=idempotency_key,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 账户池同步入队失败时回滚，保持任务与审计记录的一致性。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：查询模型同步任务状态与计数。
@router.get("/model-syncs/{sync_id}")
async def get_model_sync(
    sync_id: int,
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """查询模型同步任务状态与计数。

    Args:
        sync_id: 任务 ID。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_read 完成当前阶段的外部交互或状态处理。
        _require_read(user)
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        row = await db.scalar(
            select(LocalInferenceModelSync).where(
                LocalInferenceModelSync.id == sync_id,
                *_visible(LocalInferenceModelSync, user, enterprise_id),
            )
        )
        # 不可见或不存在的任务统一结束为 not_found，隐藏其他 scope 的任务。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_MODEL_SYNC_NOT_FOUND", "模型同步任务不存在", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row, hidden={"claim_token", "claim_expires_at"}))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 任务查询或权限校验失败时统一返回安全错误，不暴露其他 scope 的存在性。
        return _error(request, exc)


# 业务意图：查看供应商模型矩阵（发现名与平台绑定）。
@router.get("/providers/{provider_id}/model-matrix")
async def provider_model_matrix(
    provider_id: int,
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """查看供应商模型矩阵（发现名与平台绑定）。

    权限要求：读权限。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_read 完成当前阶段的外部交互或状态处理。
        _require_read(user)
        # 调用 _provider 获取 provider，供后续业务分支继续处理。
        provider = await _provider(db, provider_id, user, enterprise_id)
        # 供应商不存在时不加载其账户和绑定矩阵。
        if provider is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_PROVIDER_NOT_FOUND", "本地 Provider 不存在", status_code=404)
        # 调用 all 获取 accounts，供后续业务分支继续处理。
        accounts = (
            (
                await db.execute(
                    select(ProviderAccount).where(
                        ProviderAccount.provider_id == provider.id,
                        ProviderAccount.scope_key == provider.scope_key,
                    )
                )
            )
            .scalars()
            .all()
        )
        # 准备 account_ids，作为当前流程的中间状态或输出数据。
        account_ids = [row.id for row in accounts]
        # 准备 bindings，作为当前流程的中间状态或输出数据。
        bindings = []
        # 没有账户时跳过绑定查询，返回空 cells；有账户才执行批量 join。
        if account_ids:
            # 调用 list 获取 bindings，供后续业务分支继续处理。
            bindings = list(
                (
                    await db.execute(
                        select(ProviderAccountModel, ProviderModel)
                        .join(ProviderModel, ProviderModel.id == ProviderAccountModel.provider_model_id)
                        .where(ProviderAccountModel.provider_account_id.in_(account_ids))
                    )
                ).all()
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "provider": public_model(provider),
                "accounts": [public_model(row, hidden={"credential_id"}) for row in accounts],
                "cells": [
                    {
                        "binding_id": binding.id,
                        "account_id": binding.provider_account_id,
                        "provider_model_id": model.id,
                        "provider_model_name": model.model_name,
                        "remote_model_id": binding.remote_model_id,
                        "display_name": model.display_name or model.model_name,
                        "endpoint_identity": binding.endpoint_identity,
                        "discovery_evidence": binding.discovery_evidence,
                        "status": binding.discovery_status,
                        "enabled": binding.is_active,
                        "manually_disabled": binding.is_manually_disabled,
                        "capabilities": binding.capabilities,
                        "last_seen_at": binding.last_seen_at,
                        "missing_since": binding.missing_since,
                    }
                    for binding, model in bindings
                ],
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 供应商、账户或绑定矩阵查询失败时不输出半成品矩阵。
        return _error(request, exc)


# 业务意图：更新模型绑定映射（启用/平台模型关联）。
@router.put("/model-bindings/{binding_id}")
async def update_model_mapping(
    binding_id: int,
    request: Request,
    body: ModelMappingBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """更新模型绑定映射（启用/平台模型关联）。

    权限要求：管理权限。

    Args:
        binding_id: 绑定 ID。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
        _require_manage(user)
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        row = await db.scalar(
            select(ProviderAccountModel)
            .join(ProviderAccount, ProviderAccount.id == ProviderAccountModel.provider_account_id)
            .where(
                ProviderAccountModel.id == binding_id,
                *_visible(ProviderAccount, user, body.enterprise_id),
            )
        )
        # 绑定不存在或不在当前用户 scope 时不修改任何模型记录。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_MODEL_NOT_AVAILABLE", "节点模型映射不存在", status_code=404)
        # 调用 get 获取 account，供后续业务分支继续处理。
        account = await db.get(ProviderAccount, row.provider_account_id)
        # 调用 get 获取 model，供后续业务分支继续处理。
        model = await db.get(ProviderModel, row.provider_model_id)
        # 账号能力确认与集合归组分开：此处只确认本账号、本端点的发现证据。
        provider = await db.get(Provider, account.provider_id) if account is not None else None
        # 用 account、model、provider、account.enterprise_id、user.enterprise_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if account is None or model is None or provider is None or account.enterprise_id != user.enterprise_id:
            # 终止 update_model_mapping 此条失败路径，将异常交给调用方决定后续处理
            raise LocalInferenceError("LOCAL_MODEL_NOT_AVAILABLE", "模型绑定目标不存在", status_code=404)
        # 经 binding_endpoint_identity 取得 current_identity，供 update_model_mapping 后续步骤使用
        current_identity = binding_endpoint_identity(account, provider)
        # 用 body.enabled、row.endpoint_identity、current_identity 守住此处前置约束，不满足合法路径时立即拒绝继续
        if body.enabled and row.endpoint_identity != current_identity:
            # 终止 update_model_mapping 此条失败路径，将异常交给调用方决定后续处理
            raise LocalInferenceError("LOCAL_MODEL_NOT_AVAILABLE", "账号身份变化后需要重新发现", status_code=409)
        # 准备 row.is_active，作为当前流程的中间状态或输出数据。
        row.is_active = body.enabled
        # 准备 row.is_manually_disabled，作为当前流程的中间状态或输出数据。
        row.is_manually_disabled = not body.enabled
        # 准备 row.discovery_status，作为当前流程的中间状态或输出数据。
        row.discovery_status = "available" if body.enabled else "disabled"
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(
            db,
            user.id,
            "local_inference.model_mapping.update",
            "provider_account_model",
            row.id,
            account.enterprise_id,
            {"binding_id": row.id, "enabled": body.enabled, "endpoint_identity": row.endpoint_identity},
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, {"binding": public_model(row), "provider_model": public_model(model)})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 映射目标校验、审计或提交失败时回滚，避免模型和绑定只更新一侧。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：校验试推理频率/配额限制。
def _check_test_limit(user_id: int) -> None:
    """校验试推理频率/配额限制。"""
    # 调用 monotonic 获取 now，供后续业务分支继续处理。
    now = monotonic()
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls = _TEST_CALLS[user_id]
    # 清掉 60 秒窗口之外的调用，只保留当前限流窗口内的时间戳。
    while calls and calls[0] <= now - 60:
        # 调用 popleft 完成当前阶段的外部交互或状态处理。
        calls.popleft()
    # 窗口内已有 10 次调用时拒绝本次测试，不追加新的时间戳。
    if len(calls) >= 10:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise LocalInferenceError("LOCAL_INFERENCE_TEST_LIMITED", "推理测试调用过于频繁", status_code=429)
    # 调用 append 完成当前阶段的外部交互或状态处理。
    calls.append(now)


# 业务意图：对账户或池执行一次试推理。
@router.post("/inference-tests")
async def run_inference_test(
    request: Request,
    body: InferenceTestBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """对账户或池执行一次试推理。

    业务用途：验证节点可真正完成最小推理，而不仅是 TCP/健康检查。

    权限要求：管理权限；受试推理限流约束。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
        _require_manage(user)
        # 调用 _check_test_limit 完成当前阶段的外部交互或状态处理。
        _check_test_limit(user.id)
        # account_id 与 pool_id 已由 Pydantic 二选一校验，这里按目标类型加载可测试账户。
        if body.account_id is not None:
            # 调用 _account 获取 account，供后续业务分支继续处理。
            account = await _account(db, body.account_id, user, body.enterprise_id)
        # 根据 body.pool_id is not None 选择对应业务分支。
        elif body.pool_id is not None:
            # 调用 _scope 获取 (owner, _scope_type, scope_key)，供后续业务分支继续处理。
            owner, _scope_type, scope_key = _scope(user, body.enterprise_id)
            # 调用 pool_test_account 获取 account，供后续业务分支继续处理。
            account = await pool_test_account(
                db, pool_id=body.pool_id, scope_key=scope_key, binding_id=body.model_binding_id
            )
            # 池挑选的账户还必须属于当前用户 owner，否则视为不可用。
            if account is not None and account.enterprise_id != owner:
                # 准备 account，作为当前流程的中间状态或输出数据。
                account = None
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 理论上不会绕过模型校验；保留运行时保护，避免无目标发起探测。
            raise LocalInferenceError("LOCAL_ACCOUNT_NOT_AVAILABLE", "没有可用于测试的健康节点", status_code=409)
        # 账户筛选失败时不继续查询绑定或建立网络连接。
        if account is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_ACCOUNT_NOT_AVAILABLE", "没有可用于测试的健康节点", status_code=409)
        # 调用 scalar 获取 binding，供后续业务分支继续处理。
        binding = await db.scalar(
            select(ProviderAccountModel).where(
                ProviderAccountModel.id == body.model_binding_id,
                ProviderAccountModel.provider_account_id == account.id,
                ProviderAccountModel.is_active.is_(True),
                ProviderAccountModel.is_manually_disabled.is_(False),
                ProviderAccountModel.discovery_status == "available",
            )
        )
        # 绑定必须启用、未手动禁用且处于 available，才能作为试推理模型。
        if binding is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LocalInferenceError("LOCAL_MODEL_NOT_AVAILABLE", "节点未启用该模型", status_code=409)
        # 调用 adapter_for_account 获取 (provider, adapter)，供后续业务分支继续处理。
        provider, adapter = await adapter_for_account(db, account)
        # 试推理同样不能沿用端点或凭据变化前的能力确认。
        if binding.endpoint_identity != binding_endpoint_identity(account, provider):
            # 终止 run_inference_test 此条失败路径，将异常交给调用方决定后续处理
            raise LocalInferenceError("LOCAL_MODEL_NOT_AVAILABLE", "账号身份变化后需要重新发现", status_code=409)
        # 准备 provider_id，作为当前流程的中间状态或输出数据。
        provider_id = provider.id
        # 准备 provider_type，作为当前流程的中间状态或输出数据。
        provider_type = provider.provider_type
        # 准备 account_id，作为当前流程的中间状态或输出数据。
        account_id = account.id
        # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
        enterprise_id = account.enterprise_id
        # 调用 upstream_model_name 获取 remote_model_id，供后续业务分支继续处理。
        remote_model_id = upstream_model_name(binding)
        # 准备 actor_id，作为当前流程的中间状态或输出数据。
        actor_id = user.id
        # 先结束当前数据库读事务，再执行远程 I/O；返回后重新写审计并提交。
        await db.rollback()
        # 调用 test_inference 获取 result，供后续业务分支继续处理。
        result = await adapter.test_inference(
            model=remote_model_id,
            prompt=body.prompt,
            max_output_tokens=body.max_output_tokens,
        )
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(
            db,
            actor_id,
            "local_inference.inference_test.run",
            "provider_account",
            account_id,
            enterprise_id,
            {
                "adapter": provider_type,
                "model_binding_id": body.model_binding_id,
                "prompt_chars": len(body.prompt),
                "latency_ms": result["latency_ms"],
            },
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "route": {"provider_id": provider_id, "account_id": account_id, "pool_id": body.pool_id},
                "model_binding_id": body.model_binding_id,
                **result,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 远程失败或审计失败都回滚当前会话，统一返回安全错误信息。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
