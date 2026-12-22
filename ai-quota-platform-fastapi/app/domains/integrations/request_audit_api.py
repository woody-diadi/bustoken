"""Safe unified investigation of request arrivals and their authorized evidence."""

# 模块说明：实现 request_audit_api 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 request_audit_api 使用标准接口完成其职责
import asyncio

# 装配 Callable 依赖，使 request_audit_api 使用标准接口完成其职责
from collections.abc import Callable

# 装配 timedelta 依赖，使 request_audit_api 使用标准接口完成其职责
from datetime import timedelta

# 装配 Any 依赖，使 request_audit_api 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query

# HTTP instants require an explicit offset; naive UTC is reserved for persistence.
from pydantic import AwareDatetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 列表只加载摘要，避免分页读取两份大响应正文。
from sqlalchemy.orm import defer

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import require_admin_or_enterprise_owner

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用共享边界 app.domains.accounting.pricing_snapshot，避免在本模块复制其规则
from app.domains.accounting.pricing_snapshot import pricing_snapshot_price_source

# 复用共享边界 app.domains.accounting.service_tier_observation，避免在本模块复制其规则
from app.domains.accounting.service_tier_observation import public_tier_audit

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import db_datetime, json_value, public_model

# 复用共享边界 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用共享边界 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry, RequestAuditEvent

# 复用共享边界 app.domains.integrations.review_usage_models，避免在本模块复制其规则
from app.domains.integrations.review_usage_models import ContentReviewCall

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import loaded_column_value, utc_naive_now


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/request-audit", tags=["Request audit"])
# 大正文只在已授权的详情视图返回，列表和阶段时间线不展开或重复暴露。
_RESPONSE_FIELDS = {"upstream_response", "client_response"}


# 业务意图：Unknown identities belong only to the platform; never to a client-selected tenant.
def visible_conditions(user, enterprise_id: int | None) -> list:
    """Unknown identities belong only to the platform; never to a client-selected tenant."""
    # 根据 not user.is_admin() 选择对应业务分支。
    if not user.is_admin():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [RequestAuditEntry.enterprise_id == user.enterprise_id] if user.enterprise_id else [False]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [RequestAuditEntry.enterprise_id == enterprise_id] if enterprise_id else []


# 业务意图：Page arrivals, including requests rejected before gateway persistence.
@router.get("")
async def list_entries(
    enterprise_id: int | None = Query(None, gt=0),
    unidentified: bool = Query(False),
    entry_id: str | None = Query(None, max_length=32),
    request_id: str | None = Query(None, max_length=64),
    status: str | None = Query(None, max_length=16),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(require_admin_or_enterprise_owner),
):
    """Page arrivals, including requests rejected before gateway persistence."""
    # 准备 entry，作为当前流程的中间状态或输出数据。
    entry = RequestAuditEntry
    # 调用 visible_conditions 获取 conditions，供后续业务分支继续处理。
    conditions = visible_conditions(user, enterprise_id)
    # 遍历 ((entry.id, entry_id), (entry.status, status))，逐项执行当前集合的处理逻辑。
    for column, value in ((entry.id, entry_id), (entry.status, status)):
        # 根据 value 选择对应业务分支。
        if value:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(column == value)
    # 根据 request_id 选择对应业务分支。
    if request_id:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(or_(entry.request_id == request_id, entry.validation_request_id == request_id))
    # 根据 unidentified 选择对应业务分支。
    if unidentified:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(entry.enterprise_id.is_(None))
    # 调用 extend 完成当前阶段的外部交互或状态处理。
    conditions.extend(
        [
            entry.created_at >= db_datetime(start_at or utc_naive_now() - timedelta(days=7)),
            entry.created_at <= db_datetime(end_at or utc_naive_now()),
        ]
    )
    # 调用 scalar 获取 total，供后续业务分支继续处理。
    total = await db.scalar(select(func.count()).select_from(entry).where(*conditions))
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        await db.scalars(
            select(entry)
            .options(defer(entry.upstream_response), defer(entry.client_response))
            .where(*conditions)
            .order_by(entry.created_at.desc(), entry.id.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
        )
    ).all()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={
            "items": [public_model(row, hidden=_RESPONSE_FIELDS) for row in rows],
            "total": total,
            "page": page,
            "per_page": per_page,
            "projection": "asynchronous",
            "output_validation": "deferred_v2",
        }
    )


# 业务意图：Explicit whitelist avoids exposing gateway payload snapshots or provider bodies.
def fields(row, names: tuple[str, ...]) -> dict:
    """Explicit whitelist avoids exposing gateway payload snapshots or provider bodies."""
    # 按此处筛选与映射规则准备 payload，限定后续处理的数据范围
    payload = {name: loaded_column_value(row, name) for name in names}
    # Match accounting's public tier contract without widening this endpoint's
    # existing field allowlist or exposing the enclosing financial snapshots.
    evidence: dict[str, Any]
    # 依据 isinstance、row、GatewayRequest 区分处理路径，保证 fields 只执行适用分支
    if isinstance(row, GatewayRequest):
        # 保存 snapshot 的阶段状态，供 fields 后续判断与输出复用
        snapshot = loaded_column_value(row, "estimate_snapshot") or {}
        # 为 fields 固定 evidence 的成员与顺序，后续处理以此集合为边界
        evidence = {
            "client": snapshot.get("client_service_tier"),
            "policy": snapshot.get("rejected_service_tier_policy"),
        }
    # 依据 isinstance、row、ProviderAttempt 区分处理路径，保证 fields 只执行适用分支
    elif isinstance(row, ProviderAttempt):
        # 保存 pricing 的阶段状态，供 fields 后续判断与输出复用
        pricing = loaded_column_value(row, "pricing_snapshot") or {}
        # 为 fields 固定 evidence 的成员与顺序，后续处理以此集合为边界
        evidence = {
            "policy": pricing.get("service_tier_policy"),
            "response_observation": (loaded_column_value(row, "raw_usage_snapshot") or {}).get(
                "service_tier_observation"
            ),
            "response_contract": pricing.get("response_tier_contract"),
            "price_source": pricing_snapshot_price_source(pricing),
        }
    # 依据 isinstance、row、UsageRecord 区分处理路径，保证 fields 只执行适用分支
    elif isinstance(row, UsageRecord):
        # 保存 evidence 的阶段状态，供 fields 后续判断与输出复用
        evidence = (loaded_column_value(row, "evidence_snapshot") or {}).get("service_tier") or {}
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 将 payload 交还调用方，作为 fields 的处理结果
        return payload
    # 经 public_tier_audit 取得 payload['service_tier_audit']，供 fields 后续步骤使用
    payload["service_tier_audit"] = public_tier_audit(evidence)
    # 将 payload 交还调用方，作为 fields 的处理结果
    return payload


@router.get("/recording-status")
async def recording_status(user=Depends(require_admin_or_enterprise_owner), db: AsyncSession = Depends(get_db)):
    """Independent infrastructure status is restricted to platform administrators."""
    # 根据 user.is_admin 识别可提前完成的路径，避免继续执行后续步骤
    if not user.is_admin():
        # 将 error 交还调用方，作为 recording_status 的处理结果
        return error("forbidden", 403)

    # 复用共享边界 app.domains.integrations.request_audit_monitor，避免在本模块复制其规则
    from app.domains.integrations.request_audit_monitor import shared_recording_status

    # 保存 data 的本次读取快照，后续校验以同一份输入为准
    data = await asyncio.to_thread(shared_recording_status)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 asyncio.timeout(1.0) 内，退出时交还上下文管理器收尾
        async with asyncio.timeout(1.0):
            # 经 Await.one 取得 (pending, oldest)，供 recording_status 后续步骤使用
            pending, oldest = (
                await db.execute(
                    select(func.count(), func.min(RequestAuditEvent.created_at))
                    .select_from(RequestAuditEvent)
                    .where(RequestAuditEvent.projected_at.is_(None))
                )
            ).one()
        # 为 recording_status 固定 data['database_backlog'] 的成员与顺序，后续处理以此集合为边界
        data["database_backlog"] = {
            "pending": pending,
            "oldest_age_seconds": max(0, (utc_naive_now() - oldest).total_seconds()) if oldest else 0,
        }
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception:
        # 为 recording_status 固定 data['database_backlog'] 的成员与顺序，后续处理以此集合为边界
        data["database_backlog"] = {"state": "unavailable"}
    # 将 success、data 交还调用方，作为 recording_status 的处理结果
    return success(data=data)


# 业务意图：Join safe references without requiring a GatewayRequest or disclosing raw evidence.
@router.get("/{entry_id}")
async def entry_detail(
    entry_id: str,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    user=Depends(require_admin_or_enterprise_owner),
):
    """Join safe references without requiring a GatewayRequest or disclosing raw evidence."""

    # 复用共享边界 app.domains.integrations.content_safety_api，避免在本模块复制其规则
    from app.domains.integrations.content_safety_api import _public_event

    # 调用 scalar 获取 row，供后续业务分支继续处理。
    row = await db.scalar(
        select(RequestAuditEntry).where(RequestAuditEntry.id == entry_id, *visible_conditions(user, enterprise_id))
    )
    # 根据 row is None 选择对应业务分支。
    if row is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("gateway_request_not_found", 404)
    # 调用 all 获取 timeline，供后续业务分支继续处理。
    timeline = (
        await db.scalars(
            select(RequestAuditEvent)
            .where(RequestAuditEvent.entry_id == row.id)
            .order_by(RequestAuditEvent.sequence)
            .limit(101)
        )
    ).all()
    # 异步调用完成后保留 latest，供 entry_detail 后续步骤使用
    latest = await db.scalar(
        select(RequestAuditEvent)
        .where(RequestAuditEvent.entry_id == row.id)
        .order_by(RequestAuditEvent.sequence.desc())
        .limit(1)
    )
    # 准备 data，作为当前流程的中间状态或输出数据。
    data: dict[str, Any] = {
        "entry": public_model(row, hidden=_RESPONSE_FIELDS),
        "recording": latest.snapshot.get("_delivery", {}).get("recording", {"complete": None})
        if latest
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"complete": None},
        "recording_at": "latest_persisted_stage",
        "final_recording": (
            "recorded_with_gaps"
            if latest.snapshot.get("_delivery", {}).get("recording", {}).get("gap_count")
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "recorded"
        )
        if latest and latest.snapshot.get("finished_at")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else "not_confirmed",
        "response_header_recording_at": "response-start",
        "timeline": [
            {key: value for key, value in item.snapshot.items() if key not in _RESPONSE_FIELDS}
            for item in timeline[:100]
        ],
        # 映射响应查看沿用本功能企业主权限，平台管理员保留原有安全元数据视图。
        "response": {
            "client": loaded_column_value(row, "client_response"),
            "upstream": loaded_column_value(row, "upstream_response"),
            "mapped_rule_ids": loaded_column_value(row, "mapped_rule_ids") or [],
        }
        if getattr(user, "role", None) == "enterprise_owner"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None,
        "truncated": {"timeline": len(timeline) > 100},
        "gateway_request": None,
        "content_events": [],
        "review_calls": [],
        "attempts": [],
        "usage_facts": [],
        "output_validation": "deferred_v2",
    }
    # 根据 row.enterprise_id is not None 选择对应业务分支。
    if row.enterprise_id is not None:
        # 准备 safety_ids，作为当前流程的中间状态或输出数据。
        safety_ids = {value for value in (row.validation_request_id, row.request_id) if value}
        # 准备 queries，作为当前流程的中间状态或输出数据。
        queries: list[tuple[str, Any, set[str], Callable[[Any], dict]]] = [
            ("content_events", ContentValidationEvent, safety_ids, _public_event),
            ("review_calls", ContentReviewCall, safety_ids, public_model),
            (
                "attempts",
                ProviderAttempt,
                {row.request_id} if row.request_id else set(),
                lambda item: fields(
                    item,
                    (
                        "id",
                        "attempt_no",
                        "request_id",
                        "account_id",
                        "status",
                        "status_code",
                        "error_code",
                        "raw_input_tokens",
                        "raw_output_tokens",
                        "prepared_at",
                        "terminal_at",
                    ),
                ),
            ),
            (
                "usage_facts",
                UsageRecord,
                {row.request_id} if row.request_id else set(),
                lambda item: fields(
                    item,
                    (
                        "id",
                        "request_id",
                        "input_tokens",
                        "output_tokens",
                        "accounted_at",
                        "quota_eq_amount",
                    ),
                ),
            ),
        ]
        # 遍历 queries，逐项执行当前集合的处理逻辑。
        for name, model, ids, serialize in queries:
            # 准备 results，作为当前流程的中间状态或输出数据。
            results = (
                (
                    await db.scalars(
                        select(model)
                        .where(model.enterprise_id == row.enterprise_id, model.request_id.in_(ids))
                        .order_by(model.id)
                        .limit(101)
                    )
                ).all()
                if ids
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else []
            )
            # 准备 data[name]，作为当前流程的中间状态或输出数据。
            data[name] = [serialize(item) for item in results[:100]]
            # 准备 data['truncated'][name]，作为当前流程的中间状态或输出数据。
            data["truncated"][name] = len(results) > 100
        # 根据 row.request_id 选择对应业务分支。
        if row.request_id:
            # 调用 scalar 获取 gateway，供后续业务分支继续处理。
            gateway = await db.scalar(
                select(GatewayRequest).where(
                    GatewayRequest.enterprise_id == row.enterprise_id, GatewayRequest.request_id == row.request_id
                )
            )
            # 根据 gateway is not None 选择对应业务分支。
            if gateway is not None:
                # 调用 fields 获取 data['gateway_request']，供后续业务分支继续处理。
                data["gateway_request"] = fields(
                    gateway, ("request_id", "status", "failure_code", "received_at", "completed_at", "accounted_at")
                )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=json_value(data))
