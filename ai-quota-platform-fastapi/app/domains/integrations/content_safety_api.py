"""Enterprise content-safety operations control plane.

内容安全控制面：草稿工作区、发布/回滚、预览、事件统计与云厂商凭据。发布后通过 Redis 频道通知网关失效缓存。
"""

# 模块说明：实现 content_safety_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 content_safety_api 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 content_safety_api 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 content_safety_api 使用标准接口完成其职责
import json

# 装配 re 依赖，使 content_safety_api 使用标准接口完成其职责
import re

# 装配 SimpleNamespace 依赖，使 content_safety_api 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any, Literal 依赖，使 content_safety_api 使用标准接口完成其职责
from typing import Any, Literal

# 装配 uuid4 依赖，使 content_safety_api 使用标准接口完成其职责
from uuid import uuid4

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile

# HTTP instants require an explicit offset; naive UTC is reserved for persistence.
from pydantic import AwareDatetime, BaseModel, Field

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import case, func, literal_column, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql.elements import ColumnElement

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import require_admin_or_enterprise_owner

# 复用共享边界 app.core.request_body，避免在本模块复制其规则
from app.core.request_body import InputBoundaryError

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import json_value

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ContentSafetyProviderConfig

# 复用共享边界 app.domains.configuration.secrets，避免在本模块复制其规则
from app.domains.configuration.secrets import create_configuration_secret, update_configuration_secret

# 复用共享边界 app.domains.integrations.content_integrity，避免在本模块复制其规则
from app.domains.integrations.content_integrity import record_status

# 复用共享边界 app.domains.integrations.content_integrity_api，避免在本模块复制其规则
from app.domains.integrations.content_integrity_api import router as integrity_router

# 复用共享边界 app.domains.integrations.content_masking，避免在本模块复制其规则
from app.domains.integrations.content_masking import compile_masking_rule

# 复用共享边界 app.domains.integrations.content_safety，避免在本模块复制其规则
from app.domains.integrations.content_safety import (
    CONTENT_SAFETY_SOURCES,
    ContentSafetyRejectedError,
    _provider_decision,
    evaluate_content,
    validate_content_limit,
)

# 复用共享边界 app.domains.integrations.content_safety_actions，避免在本模块复制其规则
from app.domains.integrations.content_safety_actions import CONTENT_ACTIONS, DETECTION_ACTIONS, resolve_rule_action

# 复用共享边界 app.domains.integrations.content_safety_coverage，避免在本模块复制其规则
from app.domains.integrations.content_safety_coverage import output_validation_available, public_coverage

# 复用共享边界 app.domains.integrations.content_safety_statistics，避免在本模块复制其规则
from app.domains.integrations.content_safety_statistics import provider_statistics

# 复用共享边界 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用共享边界 app.domains.integrations.review_usage，避免在本模块复制其规则
from app.domains.integrations.review_usage import ReviewContext

# 复用共享边界 app.domains.integrations.review_usage_api，避免在本模块复制其规则
from app.domains.integrations.review_usage_api import router as review_usage_router

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import loaded_column_value

# 复用共享边界 app.domains.platform.models.cel_rule，避免在本模块复制其规则
from app.domains.platform.models.cel_rule import CelRule

# 复用共享边界 app.domains.platform.models.content_detection_rule，避免在本模块复制其规则
from app.domains.platform.models.content_detection_rule import ContentDetectionRule

# 复用共享边界 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import (
    DEFAULT_MAX_CONTENT_CHARS,
    DEFAULT_REVIEW_PROMPT,
    DEFAULT_SYSTEM_PROMPT,
    ContentSafetyPolicy,
)

# 复用共享边界 app.domains.platform.models.masking_rule，避免在本模块复制其规则
from app.domains.platform.models.masking_rule import MaskingRule

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 内容安全配置与预览统一使用签名组件准入。
from app.domains.platform.services.licensing_enforcement import require_components

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool

# 复用共享边界 app.utils.inference_parameters，避免在本模块复制其规则
from app.utils.inference_parameters import validate_inference_parameters

# 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
from app.utils.redis_client import get_redis

# 文件预览与品牌上传复用同一读取和关闭路径。
from app.utils.uploads import BoundedUploadRoute, read_upload_bytes


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/content-safety", tags=["内容安全控制中心"], route_class=BoundedUploadRoute)
# 调用 include_router 完成当前阶段的外部交互或状态处理。
router.include_router(review_usage_router)
# 调用 include_router 完成当前阶段的外部交互或状态处理。
router.include_router(integrity_router)

# 准备 POLICY_FIELDS，作为当前流程的中间状态或输出数据。
POLICY_FIELDS = (
    "enabled",
    "input_validation_enabled",
    "output_validation_enabled",
    "regex_enabled",
    "local_llm_enabled",
    "cel_enabled",
    "cloud_enabled",
    "default_action",
    "local_account_pool_id",
    "local_collection_id",
    "system_prompt",
    "review_prompt",
    "llm_temperature",
    "llm_max_tokens",
    "llm_timeout_ms",
    "llm_failure_mode",
    "cloud_combine_strategy",
    "cloud_failure_mode",
    "stream_validation_mode",
    "max_content_chars",
)
# 准备 DETECTION_FIELDS，作为当前流程的中间状态或输出数据。
DETECTION_FIELDS = (
    "name",
    "description",
    "rule_type",
    "pattern",
    "scope",
    "action",
    "category",
    "severity",
    "priority",
    "enabled",
)
# 准备 MASKING_FIELDS，作为当前流程的中间状态或输出数据。
MASKING_FIELDS = (
    "name",
    "rule_type",
    "pattern",
    "replacement",
    "mask_mode",
    "priority",
    "is_active",
)
# 准备 CEL_FIELDS，作为当前流程的中间状态或输出数据。
CEL_FIELDS = (
    "name",
    "description",
    "expression",
    "scope",
    "action",
    "severity",
    "priority",
    "enabled",
)
# 准备 PROVIDER_FIELDS，作为当前流程的中间状态或输出数据。
PROVIDER_FIELDS = ("provider", "public_config", "enabled")
# 事件查询只公开定位字段；新增数据库列需显式审核后才能进入接口。
EVENT_PUBLIC_FIELDS = (
    "id",
    "enterprise_id",
    "user_id",
    "access_key_id",
    "request_id",
    "protocol_type",
    "request_model",
    "stage",
    "tier",
    "event_type",
    "rule_id",
    "provider",
    "decision",
    "action",
    "severity",
    "content_hash",
    "matched_paths",
    "llm_sensitive",
    "latency_ms",
    "error_code",
    "created_at",
)
# 调用 compile 获取 EVENT_MATCH_REFERENCE，供后续业务分支继续处理。
EVENT_MATCH_REFERENCE = re.compile(r"(?:(?:mask|regex|cel):[0-9]+(?::error)?|provider:(?:[0-9]+|local:[0-9]+|error))")
# 准备 MAX_PREVIEW_BYTES，作为当前流程的中间状态或输出数据。
MAX_PREVIEW_BYTES = 4 * 1024 * 1024
# 准备 SUPPORTED_PREVIEW_EXTENSIONS，作为当前流程的中间状态或输出数据。
SUPPORTED_PREVIEW_EXTENSIONS = {".txt", ".md", ".csv", ".json"}


# 业务意图：保存草稿工作区的乐观锁请求体。
class WorkspaceUpdate(BaseModel):
    """保存草稿工作区的乐观锁请求体。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 expected_draft_revision，供后续业务分支继续处理。
    expected_draft_revision: int = Field(ge=0)
    # 准备 workspace，作为当前流程的中间状态或输出数据。
    workspace: dict[str, Any]
    # 调用 Field 获取 comment，供后续业务分支继续处理。
    comment: str = Field(min_length=1, max_length=500)


# 业务意图：把当前草稿发布为生效版本。
class PublishRequest(BaseModel):
    """把当前草稿发布为生效版本。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 expected_active_version，供后续业务分支继续处理。
    expected_active_version: int = Field(ge=0)
    # 调用 Field 获取 comment，供后续业务分支继续处理。
    comment: str = Field(min_length=1, max_length=500)


# 业务意图：把历史版本拷回草稿并立即发布。
class RollbackRequest(PublishRequest):
    """把历史版本拷回草稿并立即发布。"""

    # 调用 Field 获取 target_version，供后续业务分支继续处理。
    target_version: int = Field(gt=0)


# 业务意图：用草稿或生效策略预览一段文本。
class TextPreviewRequest(BaseModel):
    """用草稿或生效策略预览一段文本。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 准备 stage，作为当前流程的中间状态或输出数据。
    stage: Literal["input", "output"] = "input"
    # 调用 Field 获取 model，供后续业务分支继续处理。
    model: str = Field(default="preview-model", min_length=1, max_length=128)
    # 调用 Field 获取 protocol，供后续业务分支继续处理。
    protocol: str = Field(default="openai_chat", min_length=1, max_length=32)
    # 准备 policy_version，作为当前流程的中间状态或输出数据。
    policy_version: Literal["active", "draft"] = "draft"
    # 准备 content，作为当前流程的中间状态或输出数据。
    content: Any
    # 调用 Field 获取 comment，供后续业务分支继续处理。
    comment: str = Field(default="内容安全文本预览", min_length=1, max_length=500)


# 业务意图：手动广播策略缓存失效。
class CacheRefreshRequest(BaseModel):
    """手动广播策略缓存失效。"""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 comment，供后续业务分支继续处理。
    comment: str = Field(min_length=1, max_length=500)


# 业务意图：写入云内容安全提供商 API Key。
class ProviderCredentialRequest(CacheRefreshRequest):
    """写入云内容安全提供商 API Key。"""

    # 调用 Field 获取 api_key，供后续业务分支继续处理。
    api_key: str = Field(min_length=1, max_length=8192)


# 业务意图：管理员可用 query 选企业，租户用户固定本企业。
def _enterprise_id(user: User, requested: int | None) -> int | None:
    """管理员可用 query 选企业，租户用户固定本企业。"""

    # 根据 user.is_admin() 选择对应业务分支。
    if user.is_admin():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return requested
    # 企业参数只允许筛选自身，不能静默接受其他企业上下文。
    if requested not in (None, user.enterprise_id):
        # 将 此分支约定的值 交还调用方，作为 _enterprise_id 的处理结果
        return None
    # 将 user.enterprise_id 交还调用方，作为 _enterprise_id 的处理结果
    return user.enterprise_id


# 业务意图：新建工作区时的默认关闭策略。
def _default_policy() -> dict[str, Any]:
    """新建工作区时的默认关闭策略。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "enabled": False,
        "input_validation_enabled": True,
        "output_validation_enabled": False,
        "regex_enabled": True,
        "local_llm_enabled": False,
        "cel_enabled": False,
        "cloud_enabled": False,
        "default_action": "block",
        "local_account_pool_id": None,
        "local_collection_id": None,
        "system_prompt": DEFAULT_SYSTEM_PROMPT,
        "review_prompt": DEFAULT_REVIEW_PROMPT,
        "llm_temperature": 0.0,
        "llm_max_tokens": 512,
        "llm_timeout_ms": 30000,
        "llm_failure_mode": "continue",
        "cloud_combine_strategy": "or",
        "cloud_failure_mode": "continue",
        "stream_validation_mode": "strict",
        "max_content_chars": DEFAULT_MAX_CONTENT_CHARS,
    }


# 业务意图：展示与保存当前可用能力，不原地修改旧草稿或发布历史。
def _available_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """展示与保存当前可用能力，不原地修改旧草稿或发布历史。"""
    # 根据 output_validation_available() 选择对应业务分支。
    if output_validation_available():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return snapshot
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {**snapshot, "policy": {**snapshot["policy"], "output_validation_enabled": False}}


# 业务意图：按字段表导出模型公开值。
def _model_dict(model: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    """按字段表导出模型公开值。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {field: json_value(loaded_column_value(model, field)) for field in fields}


# 业务意图：读取当前生效策略与规则快照。
async def _active_snapshot(db: AsyncSession, enterprise_id: int) -> tuple[ContentSafetyPolicy | None, dict[str, Any]]:
    """读取当前生效策略与规则快照。"""

    # 调用 scalar 获取 policy，供后续业务分支继续处理。
    policy = await db.scalar(
        select(ContentSafetyPolicy).where(
            ContentSafetyPolicy.enterprise_id == enterprise_id,
            ContentSafetyPolicy.deleted_at.is_(None),
        )
    )
    # 调用 list 获取 detection，供后续业务分支继续处理。
    detection = list(
        (
            await db.execute(
                select(ContentDetectionRule)
                .where(
                    ContentDetectionRule.enterprise_id == enterprise_id,
                    ContentDetectionRule.deleted_at.is_(None),
                )
                .order_by(ContentDetectionRule.priority.desc(), ContentDetectionRule.id)
            )
        )
        .scalars()
        .all()
    )
    # 调用 list 获取 masking，供后续业务分支继续处理。
    masking = list(
        (
            await db.execute(
                select(MaskingRule)
                .where(
                    MaskingRule.enterprise_id == enterprise_id,
                    MaskingRule.deleted_at.is_(None),
                )
                .order_by(MaskingRule.priority.desc(), MaskingRule.id)
            )
        )
        .scalars()
        .all()
    )
    # 调用 list 获取 cel，供后续业务分支继续处理。
    cel = list(
        (
            await db.execute(
                select(CelRule)
                .where(
                    CelRule.enterprise_id == enterprise_id,
                    CelRule.deleted_at.is_(None),
                )
                .order_by(CelRule.priority.desc(), CelRule.id)
            )
        )
        .scalars()
        .all()
    )
    # 调用 list 获取 providers，供后续业务分支继续处理。
    providers = list(
        (
            await db.execute(
                select(ContentSafetyProviderConfig)
                .where(
                    ContentSafetyProviderConfig.enterprise_id == enterprise_id,
                    ContentSafetyProviderConfig.deleted_at.is_(None),
                )
                .order_by(ContentSafetyProviderConfig.provider)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return policy, _available_snapshot(
        {
            "policy": _model_dict(policy, POLICY_FIELDS) if policy else _default_policy(),
            "detection_rules": [_model_dict(item, DETECTION_FIELDS) for item in detection],
            "masking_rules": [_model_dict(item, MASKING_FIELDS) for item in masking],
            "cel_rules": [_model_dict(item, CEL_FIELDS) for item in cel],
            "providers": [
                {
                    **_model_dict(item, PROVIDER_FIELDS),
                    "id": item.id,
                    "credential_configured": item.credential_id is not None,
                }
                for item in providers
            ],
        }
    )


# 业务意图：只保留白名单字段。
def _clean_item(item: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    """只保留白名单字段。"""

    # 根据 not isinstance(item, dict) 选择对应业务分支。
    if not isinstance(item, dict):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("workspace_item_invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {field: item[field] for field in fields if field in item}


# 业务意图：规范化工作区并拒绝把密钥写进 public_config。
def _clean_workspace(value: Any) -> dict[str, Any]:
    """规范化工作区并拒绝把密钥写进 public_config。"""

    # 根据 not isinstance(value, dict) 选择对应业务分支。
    if not isinstance(value, dict):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("workspace_invalid")
    # 准备 policy，作为当前流程的中间状态或输出数据。
    policy = {**_default_policy(), **_clean_item(value.get("policy") or {}, POLICY_FIELDS)}
    # 调用 validate_content_limit 获取 policy['max_content_chars']，供后续业务分支继续处理。
    policy["max_content_chars"] = validate_content_limit(policy["max_content_chars"])
    # 调用 validate_inference_parameters 完成当前阶段的外部交互或状态处理。
    validate_inference_parameters(
        timeout_ms=policy["llm_timeout_ms"],
        temperature=policy["llm_temperature"],
        max_output_tokens=policy["llm_max_tokens"],
    )
    # 调用 float 获取 policy['llm_temperature']，供后续业务分支继续处理。
    policy["llm_temperature"] = float(policy["llm_temperature"])
    # 根据 not output_validation_available() 选择对应业务分支。
    if not output_validation_available():
        # 准备 policy['output_validation_enabled']，作为当前流程的中间状态或输出数据。
        policy["output_validation_enabled"] = False
    # 本地评审必须同时绑定账户池和模型，避免半配置上线。
    if bool(policy.get("local_account_pool_id")) != bool(policy.get("local_collection_id")):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("content_local_supply_reference_incomplete")
    # 根据 policy.get('default_action') not in DETECTION_ACTIONS 选择对应业务分支。
    if policy.get("default_action") not in DETECTION_ACTIONS:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("CONTENT_DEFAULT_ACTION_INVALID")
    # 准备 detection，作为当前流程的中间状态或输出数据。
    detection = [_clean_item(item, DETECTION_FIELDS) for item in value.get("detection_rules") or []]
    # 准备 cel，作为当前流程的中间状态或输出数据。
    cel = [_clean_item(item, CEL_FIELDS) for item in value.get("cel_rules") or []]
    # 遍历 (('regex', detection), ('cel', cel))，逐项执行当前集合的处理逻辑。
    for source, rules in (("regex", detection), ("cel", cel)):
        # 遍历 rules，逐项执行当前集合的处理逻辑。
        for rule in rules:
            # 调用 resolve_rule_action 完成当前阶段的外部交互或状态处理。
            resolve_rule_action(SimpleNamespace(**rule), SimpleNamespace(**policy), source)
    # 准备 masking，作为当前流程的中间状态或输出数据。
    masking = [_clean_item(item, MASKING_FIELDS) for item in value.get("masking_rules") or []]
    # 遍历 masking，逐项执行当前集合的处理逻辑。
    for rule in masking:
        # 草稿即验证，预览、发布和运行时共享相同规则语义。
        compile_masking_rule(SimpleNamespace(**rule))
    # 准备 providers，作为当前流程的中间状态或输出数据。
    providers = []
    # 遍历 value.get('providers') or []，逐项执行当前集合的处理逻辑。
    for item in value.get("providers") or []:
        # 调用 _clean_item 获取 cleaned，供后续业务分支继续处理。
        cleaned = _clean_item(item, PROVIDER_FIELDS)
        # 准备 public，作为当前流程的中间状态或输出数据。
        public = cleaned.get("public_config") or {}
        # 工作区快照禁止携带密钥字段，密钥只能走独立凭据接口。
        if any(key in public for key in ("api_key", "secret", "token", "password", "endpoint_key")):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("content_provider_secret_forbidden")
        # 调用 append 完成当前阶段的外部交互或状态处理。
        providers.append(cleaned)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "policy": policy,
        "detection_rules": detection,
        "masking_rules": masking,
        "cel_rules": cel,
        "providers": providers,
    }


# 业务意图：对快照做稳定 SHA-256，供审计和冲突检测。
def _checksum(snapshot: dict[str, Any]) -> str:
    """对快照做稳定 SHA-256，供审计和冲突检测。"""

    # 调用 dumps 获取 payload，供后续业务分支继续处理。
    payload = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# 业务意图：比较生效稿与草稿的差异路径。
def _diff_paths(active: Any, draft: Any, prefix: str = "") -> list[str]:
    """比较生效稿与草稿的差异路径。"""

    # 根据 type(active) is not type(draft) 选择对应业务分支。
    if type(active) is not type(draft):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [prefix or "workspace"]
    # 根据 isinstance(active, dict) 选择对应业务分支。
    if isinstance(active, dict):
        # 准备 paths，作为当前流程的中间状态或输出数据。
        paths: list[str] = []
        # 遍历 sorted(set(active) | set(draft))，逐项执行当前集合的处理逻辑。
        for key in sorted(set(active) | set(draft)):
            # 调用 extend 完成当前阶段的外部交互或状态处理。
            paths.extend(_diff_paths(active.get(key), draft.get(key), f"{prefix}.{key}".strip(".")))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return paths
    # 根据 isinstance(active, list) 选择对应业务分支。
    if isinstance(active, list):
        # 根据 active == draft 选择对应业务分支。
        if active == draft:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return []
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [prefix or "workspace"]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [] if active == draft else [prefix or "workspace"]


# 业务意图：没有策略行时先插入默认策略。
async def _ensure_policy(db: AsyncSession, enterprise_id: int) -> ContentSafetyPolicy:
    """没有策略行时先插入默认策略。"""

    # 调用 scalar 获取 policy，供后续业务分支继续处理。
    policy = await db.scalar(select(ContentSafetyPolicy).where(ContentSafetyPolicy.enterprise_id == enterprise_id))
    # 根据 policy is None 选择对应业务分支。
    if policy is None:
        # 调用 ContentSafetyPolicy 获取 policy，供后续业务分支继续处理。
        policy = ContentSafetyPolicy(enterprise_id=enterprise_id, **_default_policy())
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(policy)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return policy


# 业务意图：按 name 同步规则；未出现的旧行打 deleted_at。
async def _sync_named_rows(
    db: AsyncSession, model, enterprise_id: int, rows: list[dict[str, Any]], fields: tuple[str, ...]
) -> None:
    """按 name 同步规则；未出现的旧行打 deleted_at。"""

    # 调用 list 获取 existing，供后续业务分支继续处理。
    existing = list((await db.execute(select(model).where(model.enterprise_id == enterprise_id))).scalars().all())
    # 准备 by_name，作为当前流程的中间状态或输出数据。
    by_name = {str(item.name): item for item in existing}
    # 调用 set 获取 seen，供后续业务分支继续处理。
    seen: set[str] = set()
    # 调用 replace 获取 now，供后续业务分支继续处理。
    now = datetime.now(UTC).replace(tzinfo=None)
    # 遍历 rows，逐项执行当前集合的处理逻辑。
    for values in rows:
        # 调用 strip 获取 name，供后续业务分支继续处理。
        name = str(values.get("name") or "").strip()
        # 根据 not name or name in seen 选择对应业务分支。
        if not name or name in seen:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("content_rule_name_invalid")
        # 调用 add 完成当前阶段的外部交互或状态处理。
        seen.add(name)
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = by_name.get(name)
        # 根据 row is None 选择对应业务分支。
        if row is None:
            # 调用 model 获取 row，供后续业务分支继续处理。
            row = model(enterprise_id=enterprise_id)
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(row)
        # 遍历 fields，逐项执行当前集合的处理逻辑。
        for field in fields:
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            setattr(row, field, values.get(field))
        # 根据 hasattr(row, 'deleted_at') 选择对应业务分支。
        if hasattr(row, "deleted_at"):
            # 准备 row.deleted_at，作为当前流程的中间状态或输出数据。
            row.deleted_at = None
    # 遍历 by_name.items()，逐项执行当前集合的处理逻辑。
    for name, row in by_name.items():
        # 未提交的旧规则逻辑删除，保留审计痕迹。
        if name not in seen and hasattr(row, "deleted_at"):
            # 准备 row.deleted_at，作为当前流程的中间状态或输出数据。
            row.deleted_at = now


# 业务意图：按 provider 同步云配置；未见的提供商逻辑删除。
async def _sync_providers(db: AsyncSession, enterprise_id: int, rows: list[dict[str, Any]]) -> None:
    """按 provider 同步云配置；未见的提供商逻辑删除。"""

    # 调用 list 获取 existing，供后续业务分支继续处理。
    existing = list(
        (
            await db.execute(
                select(ContentSafetyProviderConfig).where(
                    ContentSafetyProviderConfig.enterprise_id == enterprise_id,
                )
            )
        )
        .scalars()
        .all()
    )
    # 准备 by_provider，作为当前流程的中间状态或输出数据。
    by_provider = {item.provider: item for item in existing}
    # 调用 set 获取 seen，供后续业务分支继续处理。
    seen: set[str] = set()
    # 调用 replace 获取 now，供后续业务分支继续处理。
    now = datetime.now(UTC).replace(tzinfo=None)
    # 遍历 rows，逐项执行当前集合的处理逻辑。
    for values in rows:
        # 调用 strip 获取 provider，供后续业务分支继续处理。
        provider = str(values.get("provider") or "").strip()
        # 根据 not provider or provider in seen 选择对应业务分支。
        if not provider or provider in seen:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("content_provider_invalid")
        # 调用 add 完成当前阶段的外部交互或状态处理。
        seen.add(provider)
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = by_provider.get(provider)
        # 根据 row is None 选择对应业务分支。
        if row is None:
            # 调用 ContentSafetyProviderConfig 获取 row，供后续业务分支继续处理。
            row = ContentSafetyProviderConfig(enterprise_id=enterprise_id, provider=provider)
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(row)
        # 准备 row.public_config，作为当前流程的中间状态或输出数据。
        row.public_config = values.get("public_config") or {}
        # 调用 bool 获取 row.enabled，供后续业务分支继续处理。
        row.enabled = bool(values.get("enabled"))
        # 准备 row.deleted_at，作为当前流程的中间状态或输出数据。
        row.deleted_at = None
        # 根据 hasattr(row, 'version') 选择对应业务分支。
        if hasattr(row, "version"):
            # 准备 row.version，作为当前流程的中间状态或输出数据。
            row.version = int(row.version or 0) + 1
    # 遍历 by_provider.items()，逐项执行当前集合的处理逻辑。
    for provider, row in by_provider.items():
        # 根据 provider not in seen 选择对应业务分支。
        if provider not in seen:
            # 准备 row.deleted_at，作为当前流程的中间状态或输出数据。
            row.deleted_at = now


# 业务意图：把快照写回策略、规则和提供商表。
async def _apply_snapshot(db: AsyncSession, policy: ContentSafetyPolicy, snapshot: dict[str, Any]) -> None:
    """把快照写回策略、规则和提供商表。"""

    # 发布前验证审核来源的集合与池所有权，数据库外键不能代替租户校验。
    values = snapshot["policy"]
    # 依据 values.get 区分处理路径，保证 _apply_snapshot 只执行适用分支
    if values.get("local_collection_id") is not None:
        # 异步调用完成后保留 collection，供 _apply_snapshot 后续步骤使用
        collection = await db.get(ModelCollection, values["local_collection_id"])
        # 异步调用完成后保留 pool，供 _apply_snapshot 后续步骤使用
        pool = await db.get(AccountPool, values["local_account_pool_id"])
        # 用 collection、pool、collection.enterprise_id、policy.enterprise_id、po… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (
            collection is None
            or pool is None
            or collection.enterprise_id != policy.enterprise_id
            or pool.enterprise_id != policy.enterprise_id
        ):
            # 终止 _apply_snapshot 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("content_local_supply_unavailable")
        # 依据 values.get 区分处理路径，保证 _apply_snapshot 只执行适用分支
        if values.get("local_llm_enabled"):

            # 复用共享边界 app.domains.integrations.content_review_admission，避免在本模块复制其规则
            from app.domains.integrations.content_review_admission import validate_review_configuration

            # 等待 validate_review_configuration 完成 _apply_snapshot 此阶段的边界操作
            await validate_review_configuration(
                db, enterprise_id=policy.enterprise_id, collection_id=collection.id, pool=pool
            )
    # 遍历 POLICY_FIELDS，逐项执行当前集合的处理逻辑。
    for field in POLICY_FIELDS:
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        setattr(policy, field, snapshot["policy"].get(field))
    # 准备 policy.deleted_at，作为当前流程的中间状态或输出数据。
    policy.deleted_at = None
    # 调用 _sync_named_rows 完成当前阶段的外部交互或状态处理。
    await _sync_named_rows(
        db, ContentDetectionRule, policy.enterprise_id, snapshot["detection_rules"], DETECTION_FIELDS
    )
    # 调用 _sync_named_rows 完成当前阶段的外部交互或状态处理。
    await _sync_named_rows(db, MaskingRule, policy.enterprise_id, snapshot["masking_rules"], MASKING_FIELDS)
    # 调用 _sync_named_rows 完成当前阶段的外部交互或状态处理。
    await _sync_named_rows(db, CelRule, policy.enterprise_id, snapshot["cel_rules"], CEL_FIELDS)
    # 调用 _sync_providers 完成当前阶段的外部交互或状态处理。
    await _sync_providers(db, policy.enterprise_id, snapshot["providers"])


# 业务意图：把快照变成内存对象，预览不落库。
def _preview_objects(snapshot: dict[str, Any]) -> tuple[Any, list[Any], list[Any], list[Any], list[Any]]:
    """把快照变成内存对象，预览不落库。"""

    # 调用 SimpleNamespace 获取 policy，供后续业务分支继续处理。
    policy = SimpleNamespace(**snapshot["policy"])
    # 准备 detection，作为当前流程的中间状态或输出数据。
    detection = [SimpleNamespace(id=-(index + 1), **row) for index, row in enumerate(snapshot["detection_rules"])]
    # 准备 masking，作为当前流程的中间状态或输出数据。
    masking = [SimpleNamespace(id=-(index + 1), **row) for index, row in enumerate(snapshot["masking_rules"])]
    # 准备 cel，作为当前流程的中间状态或输出数据。
    cel = [SimpleNamespace(id=-(index + 1), **row) for index, row in enumerate(snapshot["cel_rules"])]
    # 快照不承载凭据；检测器选中服务后按企业和 provider 读取当前绑定。
    providers = [
        SimpleNamespace(id=-(index + 1), credential_id=None, **row) for index, row in enumerate(snapshot["providers"])
    ]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return policy, detection, masking, cel, providers


# 业务意图：向 Redis 频道广播失效；失败返回异常名而不是抛出。
async def _publish_invalidation(enterprise_id: int, version: int) -> str | None:
    """向 Redis 频道广播失效；失败返回异常名而不是抛出。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 get_redis 获取 redis，供后续业务分支继续处理。
        redis = await get_redis()
        # 根据 redis is None 选择对应业务分支。
        if redis is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "redis_unavailable"
        # 调用 publish 完成当前阶段的外部交互或状态处理。
        await redis.publish(
            "content-safety:invalidate", json.dumps({"enterprise_id": enterprise_id, "version": version})
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return type(exc).__name__


# 业务意图：记录内容安全控制面操作审计。
async def _audit(db: AsyncSession, user, action: str, enterprise_id: int, detail: dict[str, Any], comment: str) -> None:
    """记录内容安全控制面操作审计。"""

    # 调用 log 完成当前阶段的外部交互或状态处理。
    await AuditService.log(
        db,
        user_id=user.id,
        action=action,
        target_type="content_safety",
        enterprise_id=enterprise_id,
        resource_type="content_safety_workspace",
        resource_id=str(enterprise_id),
        detail=detail,
        comment=comment,
    )


# 业务意图：获取内容安全工作区。
@router.get("/workspace")
async def get_workspace(
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """获取内容安全工作区。

    业务用途：返回生效稿、草稿、差异和近 20 条发布历史。

    权限要求：admin 或 enterprise_owner。管理员必须传 enterprise_id。

    Args:
        enterprise_id: 管理员选择的企业。
    """

    # 调用 _enterprise_id 获取 selected，供后续业务分支继续处理。
    selected = _enterprise_id(current_user, enterprise_id)
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 调用 _active_snapshot 获取 (policy, active)，供后续业务分支继续处理。
    policy, active = await _active_snapshot(db, selected)
    # 准备 draft，作为当前流程的中间状态或输出数据。
    draft = _available_snapshot(policy.draft_snapshot) if policy and policy.draft_snapshot else active
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data=json_value(
            {
                "enterprise_id": selected,
                "active_version": int(getattr(policy, "active_version", 0) or 0),
                "cache_version": int(getattr(policy, "cache_version", 0) or 0),
                "draft_revision": int(getattr(policy, "draft_revision", 0) or 0),
                "active": active,
                "draft": draft,
                "diff": _diff_paths(active, draft),
                "has_draft": bool(policy and policy.draft_snapshot),
                "history": list(reversed((policy.version_history or [])[-20:])) if policy else [],
                "cache": {
                    "last_refreshed_at": getattr(policy, "last_cache_refresh_at", None),
                    "last_published_at": getattr(policy, "last_published_at", None),
                    "error": getattr(policy, "cache_refresh_error", None),
                    "consistent": bool(policy is None or policy.active_version == policy.cache_version),
                },
            }
        )
    )


# 业务意图：保存内容安全草稿。
@router.put("/workspace")
async def update_workspace(
    body: WorkspaceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """保存内容安全草稿。

    业务用途：按 expected_draft_revision 乐观锁写入 draft_snapshot。

    权限要求：admin 或 enterprise_owner。
    """

    # 此动作会修改企业策略或使用企业上游，平台总览无执行权限。
    if current_user.is_admin():
        # 将 error 交还调用方，作为 update_workspace 的处理结果
        return error("forbidden", 403)
    # 调用 _enterprise_id 获取 selected，供后续业务分支继续处理。
    selected = _enterprise_id(current_user, body.enterprise_id)
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 策略草稿会改变自定义检测和遮罩规则，写入前核对组件权益。
    await require_components(db, ("security.content_safety",))
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _clean_workspace 获取 snapshot，供后续业务分支继续处理。
        snapshot = _clean_workspace(body.workspace)
        # 调用 _ensure_policy 获取 policy，供后续业务分支继续处理。
        policy = await _ensure_policy(db, selected)
        # draft_revision 不一致说明他人已改草稿，避免覆盖。
        if int(policy.draft_revision or 0) != body.expected_draft_revision:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("content_safety_draft_conflict", 409)
        # 准备 policy.draft_snapshot，作为当前流程的中间状态或输出数据。
        policy.draft_snapshot = snapshot
        # 准备 policy.draft_revision，作为当前流程的中间状态或输出数据。
        policy.draft_revision = int(policy.draft_revision or 0) + 1
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(
            db,
            current_user,
            "content_safety.draft.update",
            selected,
            {"checksum": _checksum(snapshot), "draft_revision": policy.draft_revision},
            body.comment,
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return success(data={"draft_revision": policy.draft_revision, "checksum": _checksum(snapshot)})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(str(exc), 400)


# 业务意图：发布内容安全草稿。
@router.post("/publish")
async def publish_workspace(
    body: PublishRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """发布内容安全草稿。

    业务用途：把草稿写成生效版本并广播缓存失效。Idempotency-Key 可防重复发布。

    权限要求：admin 或 enterprise_owner。
    """

    # 此动作会修改企业策略或使用企业上游，平台总览无执行权限。
    if current_user.is_admin():
        # 将 error 交还调用方，作为 publish_workspace 的处理结果
        return error("forbidden", 403)
    # 调用 _enterprise_id 获取 selected，供后续业务分支继续处理。
    selected = _enterprise_id(current_user, body.enterprise_id)
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 正式发布商业策略前重新验权，不依赖页面按钮状态。
    await require_components(db, ("security.content_safety",))
    # 调用 _ensure_policy 获取 policy，供后续业务分支继续处理。
    policy = await _ensure_policy(db, selected)
    # 同一 Idempotency-Key 直接返回上次发布结果。
    if idempotency_key and policy.last_publish_key == idempotency_key:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return success(
            data={"active_version": policy.active_version, "cache_version": policy.cache_version, "idempotent": True}
        )
    # 根据 int(policy.active_version or 0) != body.expected_active_version 选择对应业务分支。
    if int(policy.active_version or 0) != body.expected_active_version:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("content_safety_version_conflict", 409)
    # 根据 not policy.draft_snapshot 选择对应业务分支。
    if not policy.draft_snapshot:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("content_safety_draft_missing", 409)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _clean_workspace 获取 snapshot，供后续业务分支继续处理。
        snapshot = _clean_workspace(policy.draft_snapshot)
        # 调用 _apply_snapshot 完成当前阶段的外部交互或状态处理。
        await _apply_snapshot(db, policy, snapshot)
        # 调用 replace 获取 now，供后续业务分支继续处理。
        now = datetime.now(UTC).replace(tzinfo=None)
        # 准备 next_version，作为当前流程的中间状态或输出数据。
        next_version = int(policy.active_version or 0) + 1
        # 调用 list 获取 history，供后续业务分支继续处理。
        history = list(policy.version_history or [])
        # 调用 append 完成当前阶段的外部交互或状态处理。
        history.append(
            {
                "version": next_version,
                "published_at": now.isoformat(),
                "checksum": _checksum(snapshot),
                "snapshot": snapshot,
            }
        )
        # 准备 policy.version_history，作为当前流程的中间状态或输出数据。
        policy.version_history = history[-50:]
        # 准备 policy.published_snapshot，作为当前流程的中间状态或输出数据。
        policy.published_snapshot = snapshot
        # 准备 policy.draft_snapshot，作为当前流程的中间状态或输出数据。
        policy.draft_snapshot = None
        # 准备 policy.active_version，作为当前流程的中间状态或输出数据。
        policy.active_version = next_version
        # 准备 policy.last_published_at，作为当前流程的中间状态或输出数据。
        policy.last_published_at = now
        # 准备 policy.last_cache_refresh_at，作为当前流程的中间状态或输出数据。
        policy.last_cache_refresh_at = now
        # 准备 policy.last_publish_key，作为当前流程的中间状态或输出数据。
        policy.last_publish_key = idempotency_key
        # 调用 _publish_invalidation 获取 policy.cache_refresh_error，供后续业务分支继续处理。
        policy.cache_refresh_error = await _publish_invalidation(selected, next_version)
        # 根据 policy.cache_refresh_error is None 选择对应业务分支。
        if policy.cache_refresh_error is None:
            # 准备 policy.cache_version，作为当前流程的中间状态或输出数据。
            policy.cache_version = next_version
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(
            db,
            current_user,
            "content_safety.publish",
            selected,
            {"version": next_version, "checksum": _checksum(snapshot), "cache_error": policy.cache_refresh_error},
            body.comment,
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return success(
            data={
                "active_version": next_version,
                "cache_version": policy.cache_version,
                "cache_error": policy.cache_refresh_error,
            }
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(str(exc), 400)


# 业务意图：回滚到历史版本。
@router.post("/rollback")
async def rollback_workspace(
    body: RollbackRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """回滚到历史版本。

    业务用途：把目标历史快照拷回草稿后立即发布。

    权限要求：admin 或 enterprise_owner。
    """

    # 此动作会修改企业策略或使用企业上游，平台总览无执行权限。
    if current_user.is_admin():
        # 将 error 交还调用方，作为 rollback_workspace 的处理结果
        return error("forbidden", 403)
    # 调用 _enterprise_id 获取 selected，供后续业务分支继续处理。
    selected = _enterprise_id(current_user, body.enterprise_id)
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 调用 _ensure_policy 获取 policy，供后续业务分支继续处理。
    policy = await _ensure_policy(db, selected)
    # 根据 int(policy.active_version or 0) != body.expected_active_version 选择对应业务分支。
    if int(policy.active_version or 0) != body.expected_active_version:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("content_safety_version_conflict", 409)
    # 调用 next 获取 target，供后续业务分支继续处理。
    target = next(
        (item for item in policy.version_history or [] if int(item.get("version") or 0) == body.target_version), None
    )
    # 根据 target is None or not isinstance(target.get('snapshot'), dict) 选择对应业务分支。
    if target is None or not isinstance(target.get("snapshot"), dict):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("content_safety_version_not_found", 404)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _clean_workspace 获取 snapshot，供后续业务分支继续处理。
        snapshot = _clean_workspace(target["snapshot"])
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(str(exc), 400)
    # 回滚先写入草稿再走正式发布，复用版本冲突与缓存失效逻辑。
    policy.draft_snapshot = snapshot
    # 准备 policy.draft_revision，作为当前流程的中间状态或输出数据。
    policy.draft_revision = int(policy.draft_revision or 0) + 1
    # 调用 _audit 完成当前阶段的外部交互或状态处理。
    await _audit(
        db,
        current_user,
        "content_safety.rollback",
        selected,
        {"target_version": body.target_version, "active_version": body.expected_active_version},
        body.comment,
    )
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 调用 PublishRequest 获取 publish_body，供后续业务分支继续处理。
    publish_body = PublishRequest(
        enterprise_id=selected, expected_active_version=body.expected_active_version, comment=body.comment
    )
    # 调用 publish_workspace 获取 response，供后续业务分支继续处理。
    response = await publish_workspace(
        publish_body, f"rollback:{selected}:{body.target_version}:{body.expected_active_version}", db, current_user
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response


# 业务意图：用指定快照走一遍 evaluate_content，供文本/文件预览。
async def _run_preview(
    db: AsyncSession,
    selected: int,
    snapshot: dict[str, Any],
    stage: str,
    model: str,
    protocol: str,
    content: Any,
    *,
    review_context: ReviewContext | None = None,
):
    """用指定快照走一遍 evaluate_content，供文本/文件预览。"""

    # 调用 _preview_objects 获取 (policy, detection, masking, cel, providers)，供后续业务分支继续处理。
    policy, detection, masking, cel, providers = _preview_objects(snapshot)
    # 准备 review_context，作为当前流程的中间状态或输出数据。
    review_context = review_context or ReviewContext("preview", uuid4().hex, policy_source="snapshot")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 evaluate_content 获取 result，供后续业务分支继续处理。
        result = await evaluate_content(
            db,
            enterprise_id=selected,
            protocol=protocol,
            model=model,
            stage=stage,
            value=content,
            policy=policy,
            detection_rules=detection,
            masking_rules=masking,
            cel_rules=cel,
            provider_configs=providers if policy.cloud_enabled else [],
            review_context=review_context,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "preview_id": review_context.context_id,
            "decision": result.decision,
            "action": result.action,
            "severity": result.severity,
            "matched_paths": result.matched_paths,
            "masked_content": result.output,
            "content_hash": result.content_hash,
            "latency_ms": result.latency_ms,
            "provider": result.provider,
            "error_code": result.error_code,
            "coverage": public_coverage({"coverage": result.coverage}),
        }
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ContentSafetyRejectedError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "decision": "rejected",
            "action": "block",
            "error_code": exc.reason_code,
            "matched_paths": [],
            "masked_content": None,
        }


# 业务意图：文本预览。
@router.post(
    "/previews/text",
    responses={413: {"description": "Content exceeds the selected policy limit; compress the context and retry."}},
)
async def preview_text(
    body: TextPreviewRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """文本预览。

    业务用途：用草稿或生效策略评估一段内容，不改变已发布配置。

    权限要求：admin 或 enterprise_owner。
    """

    # 此动作会修改企业策略或使用企业上游，平台总览无执行权限。
    if current_user.is_admin():
        # 将 error 交还调用方，作为 preview_text 的处理结果
        return error("forbidden", 403)
    # 调用 _enterprise_id 获取 selected，供后续业务分支继续处理。
    selected = _enterprise_id(current_user, body.enterprise_id)
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 内容预览会执行规则或外部检测，拒绝必须发生在聚合和外调之前。
    await require_components(db, ("security.content_safety",))
    # 根据 body.stage == 'output' and (not output_validation_available()) 选择对应业务分支。
    if body.stage == "output" and not output_validation_available():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("CONTENT_OUTPUT_VALIDATION_DEFERRED", 400)
    # 调用 _active_snapshot 获取 (policy, active)，供后续业务分支继续处理。
    policy, active = await _active_snapshot(db, selected)
    # 准备 snapshot，作为当前流程的中间状态或输出数据。
    snapshot = policy.draft_snapshot if body.policy_version == "draft" and policy and policy.draft_snapshot else active
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _clean_workspace 获取 snapshot，供后续业务分支继续处理。
        snapshot = _clean_workspace(snapshot)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(str(exc), 400)
    # 准备 source，作为当前流程的中间状态或输出数据。
    source = "draft" if body.policy_version == "draft" and policy and policy.draft_snapshot else "active"
    # 调用 getattr 获取 version，供后续业务分支继续处理。
    version = getattr(policy, "draft_revision" if source == "draft" else "active_version", None)
    # 调用 _run_preview 获取 result，供后续业务分支继续处理。
    result = await _run_preview(
        db,
        selected,
        snapshot,
        body.stage,
        body.model,
        body.protocol,
        body.content,
        review_context=ReviewContext("preview", uuid4().hex, policy_source=source, policy_version=version),
    )
    # 调用 _audit 完成当前阶段的外部交互或状态处理。
    await _audit(
        db,
        current_user,
        "content_safety.preview.text",
        selected,
        {
            "stage": body.stage,
            "policy_version": body.policy_version,
            "content_hash": result.get("content_hash"),
            "action": result.get("action"),
            "error_code": result.get("error_code"),
            "coverage": result.get("coverage"),
        },
        body.comment,
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 根据 result.get('error_code') == 'CONTENT_INPUT_TOO_LARGE' 选择对应业务分支。
    if result.get("error_code") == "CONTENT_INPUT_TOO_LARGE":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("CONTENT_INPUT_TOO_LARGE", 413, data=json_value(result), **result["coverage"]["content_size"])
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=json_value(result))


# 业务意图：文件预览。
@router.post(
    "/previews/files",
    responses={
        413: {
            "description": "Upload body exceeds its byte limit, file exceeds 4 MiB, or content exceeds the policy character limit."
        }
    },
)
async def preview_file(
    file: UploadFile = File(...),
    stage: Literal["input", "output"] = Form("input"),
    model: str = Form("preview-model"),
    protocol: str = Form("openai_chat"),
    policy_version: Literal["active", "draft"] = Form("draft"),
    enterprise_id: int | None = Form(None),
    comment: str = Form("内容安全文件预览"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """文件预览。

    业务用途：仅接受小型文本类文件，拒绝压缩包/可执行文件和超大内容。

    权限要求：admin 或 enterprise_owner。
    """

    # 此动作会修改企业策略或使用企业上游，平台总览无执行权限。
    if current_user.is_admin():
        # 将 error 交还调用方，作为 preview_file 的处理结果
        return error("forbidden", 403)
    # 调用 _enterprise_id 获取 selected，供后续业务分支继续处理。
    selected = _enterprise_id(current_user, enterprise_id)
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 文件预览先验权，避免未授权请求读取、解码或外发上传内容。
    await require_components(db, ("security.content_safety",))
    # 根据 stage == 'output' and (not output_validation_available()) 选择对应业务分支。
    if stage == "output" and not output_validation_available():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("CONTENT_OUTPUT_VALIDATION_DEFERRED", 400)
    # 准备 suffix，作为当前流程的中间状态或输出数据。
    suffix = "." + (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    # 根据 suffix not in SUPPORTED_PREVIEW_EXTENSIONS 选择对应业务分支。
    if suffix not in SUPPORTED_PREVIEW_EXTENSIONS:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("content_preview_file_type_unsupported", 415)
    # 调用 read 获取 payload，供后续业务分支继续处理。
    try:
        # 异步调用完成后保留 payload，供 preview_file 后续步骤使用
        payload = await read_upload_bytes(file, MAX_PREVIEW_BYTES)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except InputBoundaryError:
        # 保留已有文件预览错误码，底层统一负责限量读取与关闭。
        return error("CONTENT_PREVIEW_FILE_TOO_LARGE", 413, max_bytes=MAX_PREVIEW_BYTES)
    # 拒绝 zip/PE 和含 NUL 的二进制，预览只处理纯文本。
    if payload.startswith((b"PK\x03\x04", b"MZ")) or b"\x00" in payload:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("content_preview_file_rejected", 400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 decode 获取 text，供后续业务分支继续处理。
        text = payload.decode("utf-8")
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except UnicodeDecodeError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("content_preview_file_encoding_invalid", 400)
    # 调用 _active_snapshot 获取 (policy, active)，供后续业务分支继续处理。
    policy, active = await _active_snapshot(db, selected)
    # 准备 snapshot，作为当前流程的中间状态或输出数据。
    snapshot = policy.draft_snapshot if policy_version == "draft" and policy and policy.draft_snapshot else active
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _clean_workspace 获取 snapshot，供后续业务分支继续处理。
        snapshot = _clean_workspace(snapshot)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(str(exc), 400)
    # 准备 source，作为当前流程的中间状态或输出数据。
    source = "draft" if policy_version == "draft" and policy and policy.draft_snapshot else "active"
    # 调用 getattr 获取 version，供后续业务分支继续处理。
    version = getattr(policy, "draft_revision" if source == "draft" else "active_version", None)
    # 调用 _run_preview 获取 result，供后续业务分支继续处理。
    result = await _run_preview(
        db,
        selected,
        snapshot,
        stage,
        model,
        protocol,
        text,
        review_context=ReviewContext("preview", uuid4().hex, policy_source=source, policy_version=version),
    )
    # 调用 hexdigest 获取 file_hash，供后续业务分支继续处理。
    file_hash = hashlib.sha256(payload).hexdigest()
    # 调用 _audit 完成当前阶段的外部交互或状态处理。
    await _audit(
        db,
        current_user,
        "content_safety.preview.file",
        selected,
        {
            "file_hash": file_hash,
            "file_size": len(payload),
            "stage": stage,
            "content_hash": result.get("content_hash"),
            "action": result.get("action"),
            "error_code": result.get("error_code"),
            "coverage": result.get("coverage"),
        },
        comment,
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 根据 result.get('error_code') == 'CONTENT_INPUT_TOO_LARGE' 选择对应业务分支。
    if result.get("error_code") == "CONTENT_INPUT_TOO_LARGE":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("CONTENT_INPUT_TOO_LARGE", 413, data=json_value(result), **result["coverage"]["content_size"])
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data=json_value({**result, "file_name": file.filename, "file_hash": file_hash, "extracted_chars": len(text)})
    )


# 业务意图：按可信规则引用返回白名单快照；历史记录缺失的名称和版本保持未知。
def _public_matched_rules(paths: list[str], metadata: Any) -> list[dict[str, Any]]:
    """按可信规则引用返回白名单快照；历史记录缺失的名称和版本保持未知。"""
    # 准备 snapshots，作为当前流程的中间状态或输出数据。
    snapshots = (
        metadata.get("matched_rules")
        if isinstance(metadata, dict) and metadata.get("rule_snapshot_version") == 1
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None
    )
    # 准备 saved，作为当前流程的中间状态或输出数据。
    saved = {}
    # 遍历 snapshots if isinstance(snapshots, list) else []，逐项执行当前集合的处理逻辑。
    for item in snapshots if isinstance(snapshots, list) else []:
        # 根据 isinstance(item, dict) and item.get('source') in ('mask', 'regex', 'cel') and (ty… 选择对应业务分支。
        if (
            isinstance(item, dict)
            and item.get("source") in ("mask", "regex", "cel")
            and type(item.get("rule_id")) is int
            and item["rule_id"] > 0
        ):
            # 准备 saved[item['source'], item['rule_id']]，作为当前流程的中间状态或输出数据。
            saved[(item["source"], item["rule_id"])] = item
    # 准备 findings，作为当前流程的中间状态或输出数据。
    findings: dict[tuple[str, int], dict[str, Any]] = {}
    # 遍历 paths，逐项执行当前集合的处理逻辑。
    for path in paths:
        # 调用 fullmatch 获取 reference，供后续业务分支继续处理。
        reference = re.fullmatch(r"((?:mask|regex|cel):[1-9][0-9]{0,18}(?::error)?)", path)
        # 根据 not reference 选择对应业务分支。
        if not reference:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 split 获取 (source, identifier, *suffix)，供后续业务分支继续处理。
        source, identifier, *suffix = path.split(":")
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (source, int(identifier))
        # 调用 get 获取 item，供后续业务分支继续处理。
        item = saved.get(key, {})
        # 准备 (name, config_hash, version)，作为当前流程的中间状态或输出数据。
        name, config_hash, version = item.get("name"), item.get("config_hash"), item.get("policy_version")
        # 准备 findings[key]，作为当前流程的中间状态或输出数据。
        findings[key] = {
            "source": source,
            "rule_id": key[1],
            "name": name if isinstance(name, str) and 0 < len(name) <= 100 else None,
            "action": item.get("action") if item.get("action") in (*CONTENT_ACTIONS, "inherit") else None,
            "severity": item.get("severity") if item.get("severity") in ("low", "medium", "high", "critical") else None,
            "config_hash": config_hash
            if isinstance(config_hash, str) and re.fullmatch(r"[0-9a-f]{64}", config_hash)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None,
            "policy_version": version if type(version) is int and version >= 0 else None,
            "outcome": "error" if suffix else "match",
        }
        # 不使用当前策略推断事件发生时未记录的动作。
        if "effective_action" in item:
            # 调用 update 完成当前阶段的外部交互或状态处理。
            findings[key].update(
                {
                    "effective_action": item.get("effective_action")
                    if item.get("effective_action") in CONTENT_ACTIONS
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else None,
                    "action_source": item.get("action_source")
                    if item.get("action_source") in ("rule", "policy_default", "failure_mode", "invalid_configuration")
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else None,
                    "policy_default_action": item.get("policy_default_action")
                    if item.get("policy_default_action") in CONTENT_ACTIONS
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else None,
                }
            )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return list(findings.values())


# 业务意图：按带来源的命中引用筛选，总数和分页共用同一条件。
def _event_rule_condition(db: AsyncSession, rule_id: int | None, rule_source: str | None) -> ColumnElement[bool]:
    """按带来源的命中引用筛选，总数和分页共用同一条件。"""
    # 准备 paths，作为当前流程的中间状态或输出数据。
    paths = ContentValidationEvent.matched_paths
    # 调用 case 获取 array，供后续业务分支继续处理。
    array = case((func.lower(func.json_type(paths)) == "array", paths), else_="[]")
    # 准备 reference，作为当前流程的中间状态或输出数据。
    reference: ColumnElement[str]
    # 生产库使用 MySQL JSON_TABLE；SQLite 测试库使用等价的逐项展开函数。
    if db.get_bind().dialect.name == "sqlite":
        # 调用 alias 获取 references，供后续业务分支继续处理。
        references = func.json_each(array).table_valued("value", "type").alias("rule_references")
        # 准备 reference，作为当前流程的中间状态或输出数据。
        reference = references.c.value
        # 准备 string_value，作为当前流程的中间状态或输出数据。
        string_value = references.c.type == "text"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 alias 获取 references，供后续业务分支继续处理。
        references = (
            func.json_table(array, literal_column("'$[*]' COLUMNS (reference JSON PATH '$')"))
            .table_valued("reference")
            .alias("rule_references")
        )
        # 调用 json_unquote 获取 reference，供后续业务分支继续处理。
        reference = func.json_unquote(references.c.reference)
        # 准备 string_value，作为当前流程的中间状态或输出数据。
        string_value = func.json_type(references.c.reference) == "STRING"
    # 准备 sources，作为当前流程的中间状态或输出数据。
    sources = (rule_source,) if rule_source else ("mask", "regex", "cel")
    # 准备 matches，作为当前流程的中间状态或输出数据。
    matches: ColumnElement[bool]
    # 根据 rule_id is not None 选择对应业务分支。
    if rule_id is not None:
        # 准备 allowed，作为当前流程的中间状态或输出数据。
        allowed = [f"{source}:{rule_id}" for source in sources]
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        allowed.extend(f"{source}:{rule_id}:error" for source in sources)
        # 调用 in_ 获取 matches，供后续业务分支继续处理。
        matches = reference.in_(allowed)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 pattern，作为当前流程的中间状态或输出数据。
        pattern = rf"^{rule_source}:[1-9][0-9]{{0,18}}(:error)?$"
        # 准备 matches，作为当前流程的中间状态或输出数据。
        matches = reference.regexp_match(pattern) & reference.not_like("%\n%")
    return (
        select(func.count())
        .select_from(references)
        .where(string_value, matches)
        .correlate(ContentValidationEvent)
        .scalar_subquery()
        > 0
    )


# 业务意图：返回事件定位信息，历史命中证据也仅保留规则/provider 标识。
def _public_event(row: ContentValidationEvent) -> dict[str, Any]:
    """返回事件定位信息，历史命中证据也仅保留规则/provider 标识。"""
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = {name: loaded_column_value(row, name) for name in EVENT_PUBLIC_FIELDS}
    # 调用 record_status 获取 data['integrity']，供后续业务分支继续处理。
    data["integrity"] = record_status(row)
    # 准备 paths，作为当前流程的中间状态或输出数据。
    paths = data["matched_paths"]
    # 准备 data['matched_paths']，作为当前流程的中间状态或输出数据。
    data["matched_paths"] = (
        [path for path in paths if isinstance(path, str) and EVENT_MATCH_REFERENCE.fullmatch(path)]
        if isinstance(paths, list)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else []
    )
    # 检测来源只取自结构化证据，不根据展示层级推断。
    metadata = loaded_column_value(row, "metadata_json")
    # 准备 raw_sources，作为当前流程的中间状态或输出数据。
    raw_sources = (
        metadata.get("sources") if isinstance(metadata, dict) and metadata.get("source_version") == 1 else None
    )
    # 准备 sources，作为当前流程的中间状态或输出数据。
    sources = (
        [source for source in CONTENT_SAFETY_SOURCES if source in raw_sources] if isinstance(raw_sources, list) else []
    )
    # 调用 public_coverage 获取 data['coverage']，供后续业务分支继续处理。
    data["coverage"] = public_coverage(metadata)
    # 准备 data['sources']，作为当前流程的中间状态或输出数据。
    data["sources"] = sources
    # 准备 data['tier']，作为当前流程的中间状态或输出数据。
    data["tier"] = sources[0] if len(sources) == 1 else ("mixed" if sources else "unknown")
    # 调用 _public_matched_rules 获取 data['matched_rules']，供后续业务分支继续处理。
    data["matched_rules"] = _public_matched_rules(data["matched_paths"], metadata)
    # 准备 primary_source，作为当前流程的中间状态或输出数据。
    primary_source = metadata.get("primary_rule_source") if isinstance(metadata, dict) else None
    # 调用 next 获取 data['primary_rule_source']，供后续业务分支继续处理。
    data["primary_rule_source"] = next(
        (
            item["source"]
            for item in data["matched_rules"]
            if item["source"] == primary_source and item["rule_id"] == data["rule_id"]
        ),
        None,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return data


# 业务意图：查询内容校验事件。
@router.get("/events")
async def events(
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    user_id: int | None = Query(None, gt=0),
    access_key_id: int | None = Query(None, gt=0),
    model: str | None = Query(None, max_length=128),
    stage: str | None = Query(None, max_length=16),
    action: str | None = Query(None, max_length=16),
    rule_id: int | None = Query(None, gt=0),
    rule_source: Literal["mask", "regex", "cel"] | None = Query(None),
    severity: str | None = Query(None, max_length=16),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """查询内容校验事件。

    业务用途：分页查看匹配/阻断定位信息，摘录及原始响应仅保留在数据库。

    权限要求：admin 或 enterprise_owner。
    """

    # 调用 _enterprise_id 获取 selected，供后续业务分支继续处理。
    selected = _enterprise_id(current_user, enterprise_id)
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [ContentValidationEvent.enterprise_id == selected]
    # 遍历 ((ContentValidationEvent.user_id, user_id), (ContentValidationEvent.acc…，逐项执行当前集合的处理逻辑。
    for column, value in (
        (ContentValidationEvent.user_id, user_id),
        (ContentValidationEvent.access_key_id, access_key_id),
        (ContentValidationEvent.request_model, model),
        (ContentValidationEvent.stage, stage),
        (ContentValidationEvent.action, action),
        (ContentValidationEvent.severity, severity),
    ):
        # 根据 value is not None and value != '' 选择对应业务分支。
        if value is not None and value != "":
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(column == value)
    # 根据 rule_id is not None or rule_source is not None 选择对应业务分支。
    if rule_id is not None or rule_source is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(_event_rule_condition(db, rule_id, rule_source))
    # 根据 start_at 选择对应业务分支。
    if start_at:
        # 无时区参数按 UTC 解释；先归一化时间，再构造完整 SQL 比较表达式。
        start = start_at.astimezone(UTC).replace(tzinfo=None) if start_at.tzinfo else start_at
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ContentValidationEvent.created_at >= start)
    # 根据 end_at 选择对应业务分支。
    if end_at:
        # 准备 end，作为当前流程的中间状态或输出数据。
        end = end_at.astimezone(UTC).replace(tzinfo=None) if end_at.tzinfo else end_at
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(ContentValidationEvent.created_at <= end)
    # 调用 int 获取 total，供后续业务分支继续处理。
    total = int(await db.scalar(select(func.count()).select_from(ContentValidationEvent).where(*conditions)) or 0)
    # 调用 list 获取 rows，供后续业务分支继续处理。
    rows = list(
        (
            await db.execute(
                select(ContentValidationEvent)
                .where(*conditions)
                .order_by(ContentValidationEvent.created_at.desc(), ContentValidationEvent.id.desc())
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data=json_value(
            {"items": [_public_event(row) for row in rows], "total": total, "page": page, "per_page": per_page}
        )
    )


# 业务意图：内容安全统计。
@router.get("/statistics")
async def statistics(
    enterprise_id: int | None = Query(None, gt=0),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """内容安全统计。

    业务用途：默认近 7 天的阻断率、趋势、规则排名和提供商失败率。

    权限要求：admin 或 enterprise_owner。
    """

    # 调用 _enterprise_id 获取 selected，供后续业务分支继续处理。
    selected = _enterprise_id(current_user, enterprise_id)
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 准备 start，作为当前流程的中间状态或输出数据。
    start = start_at or datetime.now(UTC) - timedelta(days=7)
    # 准备 end，作为当前流程的中间状态或输出数据。
    end = end_at or datetime.now(UTC)
    # 准备 start_db，作为当前流程的中间状态或输出数据。
    start_db = start.astimezone(UTC).replace(tzinfo=None) if start.tzinfo else start
    # 准备 end_db，作为当前流程的中间状态或输出数据。
    end_db = end.astimezone(UTC).replace(tzinfo=None) if end.tzinfo else end
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [
        ContentValidationEvent.enterprise_id == selected,
        ContentValidationEvent.created_at >= start_db,
        ContentValidationEvent.created_at <= end_db,
    ]
    # 调用 int 获取 total，供后续业务分支继续处理。
    total = int(await db.scalar(select(func.count()).select_from(ContentValidationEvent).where(*conditions)) or 0)
    # 调用 as_string 获取 coverage_status，供后续业务分支继续处理。
    coverage_status = ContentValidationEvent.metadata_json["coverage"]["status"].as_string()
    # 调用 as_integer 获取 coverage_version，供后续业务分支继续处理。
    coverage_version = ContentValidationEvent.metadata_json["coverage"]["version"].as_integer()
    # 旧记录只有命中样本，不能充当检测次数分母；直通和跳过阶段同样单独统计。
    known = coverage_version == 1
    # 准备 detected_conditions，作为当前流程的中间状态或输出数据。
    detected_conditions = [*conditions, known, coverage_status.in_(("passed", "matched", "error"))]
    # 调用 int 获取 detected，供后续业务分支继续处理。
    detected = int(
        await db.scalar(select(func.count()).select_from(ContentValidationEvent).where(*detected_conditions)) or 0
    )
    # 调用 int 获取 skipped，供后续业务分支继续处理。
    skipped = int(
        await db.scalar(
            select(func.count())
            .select_from(ContentValidationEvent)
            .where(*conditions, known, coverage_status == "skipped")
        )
        or 0
    )
    # 调用 all 获取 action_rows，供后续业务分支继续处理。
    action_rows = (
        await db.execute(
            select(ContentValidationEvent.action, func.count())
            .where(*detected_conditions)
            .group_by(ContentValidationEvent.action)
        )
    ).all()
    # 准备 actions，作为当前流程的中间状态或输出数据。
    actions = {str(key): int(count) for key, count in action_rows}
    # 调用 int 获取 masked，供后续业务分支继续处理。
    masked = int(
        await db.scalar(
            select(func.count())
            .select_from(ContentValidationEvent)
            .where(
                *detected_conditions,
                ContentValidationEvent.metadata_json["coverage"]["detectors"][0]["source"].as_string() == "mask",
                ContentValidationEvent.metadata_json["coverage"]["detectors"][0]["status"].as_string() == "matched",
            )
        )
        or 0
    )
    # 调用 all 获取 trend_rows，供后续业务分支继续处理。
    trend_rows = (
        await db.execute(
            select(func.date(ContentValidationEvent.created_at), ContentValidationEvent.action, func.count())
            .where(*detected_conditions)
            .group_by(func.date(ContentValidationEvent.created_at), ContentValidationEvent.action)
            .order_by(func.date(ContentValidationEvent.created_at))
        )
    ).all()
    # 调用 provider_statistics 获取 (providers, unattributed_failures)，供后续业务分支继续处理。
    providers, unattributed_failures = await provider_statistics(db, conditions)
    # 调用 list 获取 matched_rows，供后续业务分支继续处理。
    matched_rows = list(
        (
            await db.execute(
                select(ContentValidationEvent.matched_paths)
                .where(*conditions, ContentValidationEvent.matched_paths[0].as_string().is_not(None))
                .limit(5000)
            )
        )
        .scalars()
        .all()
    )
    # 准备 ranking，作为当前流程的中间状态或输出数据。
    ranking: dict[str, int] = {}
    # 遍历 matched_rows，逐项执行当前集合的处理逻辑。
    for paths in matched_rows:
        # 遍历 paths or []，逐项执行当前集合的处理逻辑。
        for path in paths or []:
            # 准备 ranking[str(path)]，作为当前流程的中间状态或输出数据。
            ranking[str(path)] = ranking.get(str(path), 0) + 1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data=json_value(
            {
                "summary": {
                    "total": total,
                    "detected": detected,
                    "skipped": skipped,
                    "unknown": total - detected - skipped,
                    "block_rate": actions.get("block", 0) / detected if detected else 0,
                    "mask_rate": masked / detected if detected else 0,
                    "actions": actions,
                },
                "trend": [
                    {"date": str(day), "action": action, "count": int(count)} for day, action, count in trend_rows
                ],
                "rule_ranking": [
                    {"rule": key, "count": value}
                    for key, value in sorted(ranking.items(), key=lambda item: item[1], reverse=True)[:20]
                ],
                "providers": providers,
                "provider_unattributed_failures": unattributed_failures,
            }
        )
    )


# 业务意图：诊断云内容安全提供商。
@router.post("/providers/{provider_id}/diagnostics")
async def diagnose_provider(
    provider_id: int,
    body: CacheRefreshRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """诊断云内容安全提供商。

    业务用途：对单个提供商发探测请求，返回成功/失败与耗时。

    权限要求：admin 或 enterprise_owner。
    """

    # 此动作会修改企业策略或使用企业上游，平台总览无执行权限。
    if current_user.is_admin():
        # 将 error 交还调用方，作为 diagnose_provider 的处理结果
        return error("forbidden", 403)
    # 调用 _enterprise_id 获取 selected，供后续业务分支继续处理。
    selected = _enterprise_id(current_user, body.enterprise_id)
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 手动探测会产生外部请求，不能被视为只读配置浏览。
    await require_components(db, ("security.content_safety",))
    # 调用 scalar 获取 config，供后续业务分支继续处理。
    config = await db.scalar(
        select(ContentSafetyProviderConfig).where(
            ContentSafetyProviderConfig.id == provider_id,
            ContentSafetyProviderConfig.enterprise_id == selected,
            ContentSafetyProviderConfig.deleted_at.is_(None),
        )
    )
    # 根据 config is None 选择对应业务分支。
    if config is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("content_provider_not_found", 404)
    # 调用 _active_snapshot 获取 (policy, _active)，供后续业务分支继续处理。
    policy, _active = await _active_snapshot(db, selected)
    # 兜底使用同一策略类型，保持 transient 状态，不加入数据库会话。
    runtime_policy = policy if policy is not None else ContentSafetyPolicy(**_default_policy())
    # 调用 now 获取 started，供后续业务分支继续处理。
    started = datetime.now(UTC)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 手动诊断只探测指定服务，不借用正式检测的策略开关或服务列表。
        result = await _provider_decision(
            db,
            config=config,
            policy=runtime_policy,
            enterprise_id=selected,
            stage="input",
            text="content safety diagnostic",
            model="diagnostic",
            protocol="openai_chat",
        )
        # 根据 result.get('decision') == 'error' 选择对应业务分支。
        if result.get("decision") == "error":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError(result["error_code"])
        # 准备 diagnostic，作为当前流程的中间状态或输出数据。
        diagnostic = {
            "status": "success",
            "decision": result.get("decision"),
            "latency_ms": int((datetime.now(UTC) - started).total_seconds() * 1000),
            "response_keys": sorted(result.keys()),
        }
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 准备 diagnostic，作为当前流程的中间状态或输出数据。
        diagnostic = {
            "status": "failed",
            "error_code": str(exc),
            "latency_ms": int((datetime.now(UTC) - started).total_seconds() * 1000),
        }
    # 调用 _audit 完成当前阶段的外部交互或状态处理。
    await _audit(
        db,
        current_user,
        "content_safety.provider.diagnose",
        selected,
        {"provider_id": provider_id, **diagnostic},
        body.comment,
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=diagnostic)


# 业务意图：更新提供商密钥。
@router.put("/providers/{provider_id}/credential")
async def update_provider_credential(
    provider_id: int,
    body: ProviderCredentialRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """更新提供商密钥。

    业务用途：把 API Key 写入配置密钥金库，不回显明文。

    权限要求：admin 或 enterprise_owner。
    """

    # 此动作会修改企业策略或使用企业上游，平台总览无执行权限。
    if current_user.is_admin():
        # 将 error 交还调用方，作为 update_provider_credential 的处理结果
        return error("forbidden", 403)
    # 调用 _enterprise_id 获取 selected，供后续业务分支继续处理。
    selected = _enterprise_id(current_user, body.enterprise_id)
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 凭据轮换属于内容安全商业组件配置，授权失败时不接触密钥库。
    await require_components(db, ("security.content_safety",))
    # 调用 scalar 获取 config，供后续业务分支继续处理。
    config = await db.scalar(
        select(ContentSafetyProviderConfig).where(
            ContentSafetyProviderConfig.id == provider_id,
            ContentSafetyProviderConfig.enterprise_id == selected,
            ContentSafetyProviderConfig.deleted_at.is_(None),
        )
    )
    # 根据 config is None 选择对应业务分支。
    if config is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("content_provider_not_found", 404)
    # 根据 config.credential_id is None 选择对应业务分支。
    if config.credential_id is None:
        # 调用 create_configuration_secret 获取 config.credential_id，供后续业务分支继续处理。
        config.credential_id = await create_configuration_secret(
            db,
            enterprise_id=selected,
            domain="content_safety",
            purpose="api_key",
            label=f"content_safety:{config.provider}",
            secret=body.api_key,
        )
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 update_configuration_secret 完成当前阶段的外部交互或状态处理。
        await update_configuration_secret(
            db,
            enterprise_id=selected,
            credential_id=config.credential_id,
            domain="content_safety",
            purpose="api_key",
            secret=body.api_key,
        )
    # 调用 _audit 完成当前阶段的外部交互或状态处理。
    await _audit(
        db,
        current_user,
        "content_safety.provider.credential",
        selected,
        {"provider_id": provider_id, "provider": config.provider},
        body.comment,
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data={"provider_id": provider_id, "credential_configured": True})


# 业务意图：刷新策略缓存。
@router.post("/cache-refreshes")
async def refresh_cache(
    body: CacheRefreshRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """刷新策略缓存。

    业务用途：按当前生效版本再次广播失效；成功则对齐 cache_version。

    权限要求：admin 或 enterprise_owner。
    """

    # 此动作会修改企业策略或使用企业上游，平台总览无执行权限。
    if current_user.is_admin():
        # 将 error 交还调用方，作为 refresh_cache 的处理结果
        return error("forbidden", 403)
    # 调用 _enterprise_id 获取 selected，供后续业务分支继续处理。
    selected = _enterprise_id(current_user, body.enterprise_id)
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 调用 _ensure_policy 获取 policy，供后续业务分支继续处理。
    policy = await _ensure_policy(db, selected)
    # 调用 _publish_invalidation 获取 policy.cache_refresh_error，供后续业务分支继续处理。
    policy.cache_refresh_error = await _publish_invalidation(selected, int(policy.active_version or 0))
    # 调用 replace 获取 policy.last_cache_refresh_at，供后续业务分支继续处理。
    policy.last_cache_refresh_at = datetime.now(UTC).replace(tzinfo=None)
    # 根据 policy.cache_refresh_error is None 选择对应业务分支。
    if policy.cache_refresh_error is None:
        # 调用 int 获取 policy.cache_version，供后续业务分支继续处理。
        policy.cache_version = int(policy.active_version or 0)
    # 调用 _audit 完成当前阶段的外部交互或状态处理。
    await _audit(
        db,
        current_user,
        "content_safety.cache.refresh",
        selected,
        {
            "active_version": policy.active_version,
            "cache_version": policy.cache_version,
            "error": policy.cache_refresh_error,
        },
        body.comment,
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data=json_value(
            {
                "active_version": policy.active_version,
                "cache_version": policy.cache_version,
                "last_refreshed_at": policy.last_cache_refresh_at,
                "error": policy.cache_refresh_error,
            }
        )
    )
