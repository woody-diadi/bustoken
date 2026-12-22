"""Durable review metering, isolated from gateway transactions and billing."""

# 模块说明：实现 review_usage 的职责、边界和可观察行为。

# 装配 dataclass 依赖，使 review_usage 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 hashlib 依赖，使 review_usage 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 review_usage 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 review_usage 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 review_usage 使用标准接口完成其职责
from uuid import uuid4

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.integrations.review_usage_models，避免在本模块复制其规则
from app.domains.integrations.review_usage_models import ContentReviewCall

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import utc_naive_now


# 业务意图：Server-owned correlation for one runtime evaluation or preview.
@dataclass(frozen=True)
class ReviewContext:
    """Server-owned correlation for one runtime evaluation or preview."""

    # 准备 purpose，作为当前流程的中间状态或输出数据。
    purpose: str
    # 准备 context_id，作为当前流程的中间状态或输出数据。
    context_id: str
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str | None = None
    # 准备 policy_source，作为当前流程的中间状态或输出数据。
    policy_source: str = "active"
    # 准备 policy_version，作为当前流程的中间状态或输出数据。
    policy_version: int | None = None


@dataclass(frozen=True)
class ReviewReplay:
    """A repeated review exposes the persisted source, never today's selected candidate."""

    # 固定 decision 的字段类型边界，供构造与后续校验保持一致
    decision: str
    # 固定 identity 的字段类型边界，供构造与后续校验保持一致
    identity: dict[str, Any]


# 业务意图：Reject coercions/overflow and distinguish missing values from real zero.
def normalize_usage(raw: Any) -> dict[str, Any]:
    """Reject coercions/overflow and distinguish missing values from real zero."""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = raw if isinstance(raw, dict) else {}
    # 准备 normalized，作为当前流程的中间状态或输出数据。
    normalized: dict[str, Any] = {}
    # 准备 invalid，作为当前流程的中间状态或输出数据。
    invalid = False
    # 遍历 ('input_tokens', 'output_tokens')，逐项执行当前集合的处理逻辑。
    for key in ("input_tokens", "output_tokens"):
        # 调用 get 获取 value，供后续业务分支继续处理。
        value = values.get(key)
        # 准备 valid，作为当前流程的中间状态或输出数据。
        valid = type(value) is int and 0 <= value <= 2**63 - 1
        # 准备 invalid，作为当前流程的中间状态或输出数据。
        invalid |= value is not None and not valid
        # 准备 normalized[key]，作为当前流程的中间状态或输出数据。
        normalized[key] = value if valid else None
    # 调用 sum 获取 known，供后续业务分支继续处理。
    known = sum(value is not None for value in normalized.values())
    # 准备 normalized['usage_quality']，作为当前流程的中间状态或输出数据。
    normalized["usage_quality"] = "invalid" if invalid else ("unknown", "partial", "known")[known]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized


# 业务意图：Freeze the actual invocation identity before account session rollback.
def new_call(
    *, policy: Any, enterprise_id: int, stage: str, identity: dict, context: ReviewContext | None, text: str = ""
) -> dict:
    """Freeze the actual invocation identity before account session rollback."""
    # 准备 context，作为当前流程的中间状态或输出数据。
    context = context or ReviewContext("evaluation", uuid4().hex)
    # 准备 snapshot，作为当前流程的中间状态或输出数据。
    snapshot = {
        key: getattr(policy, key, None)
        for key in (
            "local_account_pool_id",
            "local_collection_id",
            "system_prompt",
            "review_prompt",
            "llm_temperature",
            "llm_max_tokens",
            "llm_timeout_ms",
            "llm_failure_mode",
            "default_action",
        )
    }
    # 服务端上下文决定一次调用，输入及策略摘要阻止同一上下文悄悄变更后再次消费。
    correlation = [enterprise_id, context.purpose, context.context_id, stage]
    # 保存 call_id 的阶段状态，供 new_call 后续判断与输出复用
    call_id = hashlib.sha256(json.dumps(correlation, ensure_ascii=False).encode()).hexdigest()[:32]
    # 经 hashlib.sha256(…).hexdigest 取得 request_digest，供 new_call 后续步骤使用
    request_digest = hashlib.sha256(
        json.dumps({"policy": snapshot, "text": text}, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    # 将 call_id、request_digest、enterprise_id、context.purpose、… 交还调用方，作为 new_call 的处理结果
    return {
        "id": call_id,
        "request_digest": request_digest,
        "enterprise_id": enterprise_id,
        "purpose": context.purpose,
        "context_id": context.context_id,
        "request_id": context.request_id,
        "stage": stage,
        "policy_source": context.policy_source,
        "policy_version": context.policy_version
        if context.policy_version is not None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else getattr(policy, "active_version", None),
        "policy_hash": hashlib.sha256(json.dumps(snapshot, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
        "account_pool_id": policy.local_account_pool_id,
        "provider_model_id": identity["provider_model_id"],
        "collection_id": identity["collection_id"],
        "provider_id": identity["provider_id"],
        "endpoint_identity": identity["endpoint_identity"],
        "provider_account_id": identity["provider_account_id"],
        "binding_id": identity["binding_id"],
        "remote_model": identity["model"],
    }


# 业务意图：Commit before invoking the model; duplicate delivery cannot add consumption.
async def begin_call(values: dict) -> ReviewReplay | None:
    """Claim one invocation or replay its completed decision; never resend an uncertain call."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as db:
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(ContentReviewCall(**values))
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except IntegrityError:
            # 调用 rollback 完成当前阶段的外部交互或状态处理。
            await db.rollback()
            # 调用 get 获取 existing，供后续业务分支继续处理。
            existing = await db.get(ContentReviewCall, values["id"])
            # 根据 existing is None or any((getattr(existing, key) != value for key, value in values… 选择对应业务分支。
            if existing is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise
            # 用 any、key、getattr、existing、values 守住此处前置约束，不满足合法路径时立即拒绝继续
            if any(
                getattr(existing, key) != values[key]
                for key in ("enterprise_id", "purpose", "context_id", "stage", "request_digest")
            ):
                # 终止 begin_call 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("content_review_request_conflict") from None
            # 可能已发送的失败/未完成调用不重试，不因新候选或新端点再次消耗。
            if existing.status == "success" and existing.decision in {"allow", "block", "warn", "log"}:
                # 将 ReviewReplay、existing.decision、existing.account_pool_… 交还调用方，作为 begin_call 的处理结果
                return ReviewReplay(
                    existing.decision,
                    {
                        "account_pool_id": existing.account_pool_id,
                        "provider_account_id": existing.provider_account_id,
                        "provider_model_id": existing.provider_model_id,
                        "provider_id": existing.provider_id,
                        "collection_id": existing.collection_id,
                        "binding_id": existing.binding_id,
                        "model": existing.remote_model,
                        "endpoint_identity": existing.endpoint_identity,
                    },
                )
            # 终止 begin_call 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("content_review_call_unresolved") from None
    # 将 此分支约定的值 交还调用方，作为 begin_call 的处理结果
    return None


# 业务意图：Complete once; failures before token reporting retain unknown consumption.
async def finish_call(call_id: str, *, response: dict, decision: str | None, failure: BaseException | None) -> None:
    """Complete once; failures before token reporting retain unknown consumption."""
    # 准备 status，作为当前流程的中间状态或输出数据。
    status = "success" if failure is None else "error" if isinstance(failure, Exception) else "interrupted"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as db:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await db.execute(
            update(ContentReviewCall)
            .where(ContentReviewCall.id == call_id, ContentReviewCall.status == "started")
            .values(
                status=status,
                decision=decision,
                error_type=type(failure).__name__[:64] if failure else None,
                http_status=response.get("http_status"),
                finished_at=utc_naive_now(),
                **normalize_usage(response.get("usage")),
            )
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()


async def rebind_pending_call(call_id: str, *, enterprise_id: int, candidate: dict) -> None:
    """Record the actual pre-send fallback source while preserving review idempotency identity."""

    # 装配 cast 依赖，使 rebind_pending_call 使用标准接口完成其职责
    from typing import cast

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.engine import CursorResult

    # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
    async with async_session() as session:
        # 在当前会话执行查询并保留 result，由后续步骤按返回形状提取结果
        result = await session.execute(
            update(ContentReviewCall)
            .where(
                ContentReviewCall.id == call_id,
                ContentReviewCall.enterprise_id == enterprise_id,
                ContentReviewCall.status == "started",
            )
            .values(
                provider_id=candidate["provider_id"],
                provider_account_id=candidate["provider_account_id"],
                provider_model_id=candidate["provider_model_id"],
                binding_id=candidate["account_model_binding_id"],
                account_pool_id=candidate["target_pool_id"],
                remote_model=candidate["provider_model_name"],
                endpoint_identity=candidate["endpoint_identity"],
            )
        )
        # 用 cast(…).rowcount、cast、CursorResult、result 守住此处前置约束，不满足合法路径时立即拒绝继续
        if cast(CursorResult, result).rowcount != 1:
            # 终止 rebind_pending_call 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("content_review_call_not_pending")
        # 提交事务，使本次数据库变更生效
        await session.commit()
