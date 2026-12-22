"""Enterprise alert evaluation, lifecycle, and notification orchestration.

企业告警的评估编排、事件生命周期与通知投递。

评估器只读，本模块负责开单、提醒、恢复和投递。冷却默认来自策略 cooldown_seconds（创建契约默认 86400 秒）。reminder 的 delivery_key 用 timestamp//cooldown 分桶去抖。邮件重试间隔 60 * 2^(attempt-1) 秒，封顶 3600，最多 5 次后 suppressed。claimed 超过 5 分钟会重领。站内信在排队时直接写 inbox；邮件由独立投递回合外呼 SMTP。
"""

# 模块说明：实现 runtime 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Awaitable, Callable 依赖，使 runtime 使用标准接口完成其职责
from collections.abc import Awaitable, Callable

# 装配 datetime, timedelta 依赖，使 runtime 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 hashlib 依赖，使 runtime 使用标准接口完成其职责
import hashlib

# 装配 Any 依赖，使 runtime 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, or_, select

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import item_scope, log_item_result

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session
from app.domains.alerting.delivery_verification import reap_delivery_tests

# 复用共享边界 app.domains.alerting.evaluators，避免在本模块复制其规则
from app.domains.alerting.evaluators import BUILTIN_EVALUATORS, Observation, WindowReadings

# 复用共享边界 app.domains.alerting.models，避免在本模块复制其规则
from app.domains.alerting.models import (
    EnterpriseAlertDelivery,
    EnterpriseAlertEvent,
    EnterpriseAlertInboxItem,
    EnterpriseAlertPolicy,
    EnterpriseAlertRecipient,
)

# 复用共享边界 app.domains.alerting.scenarios，避免在本模块复制其规则
from app.domains.alerting.scenarios import get_scenario, normalize_scenario_settings

# 复用共享边界 app.domains.alerting.transports，避免在本模块复制其规则
from app.domains.alerting.transports import deliver_smtp, delivery_failure_code

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import NotificationChannel

# 复用共享边界 app.domains.configuration.secrets，避免在本模块复制其规则
from app.domains.configuration.secrets import read_configuration_secret

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as _now


# 准备 ScenarioEvaluator，作为当前流程的中间状态或输出数据。
ScenarioEvaluator = Callable[[Any, EnterpriseAlertPolicy], Awaitable[list[Observation]]]
# 调用 dict 获取 _EVALUATORS，供后续业务分支继续处理。
_EVALUATORS: dict[str, ScenarioEvaluator] = dict(BUILTIN_EVALUATORS)
# 邮件最多尝试 5 次，之后标 suppressed 不再重试。
MAX_DELIVERY_ATTEMPTS = 5


# 业务意图：Register a code-owned evaluator; custom scenario HTTP APIs stay closed.
def register_scenario_evaluator(key: str, evaluator: ScenarioEvaluator) -> None:
    """Register a code-owned evaluator; custom scenario HTTP APIs stay closed.

    注册代码侧评估器；自定义场景仍不通过 HTTP 开放。

    Raises:
        ValueError: 键为空或已被占用。
    """

    # 根据 not key or key in _EVALUATORS 选择对应业务分支。
    if not key or key in _EVALUATORS:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("alert_evaluator_already_registered")
    # 准备 _EVALUATORS[key]，作为当前流程的中间状态或输出数据。
    _EVALUATORS[key] = evaluator


# 业务意图：判断评估器键是否已注册。
def has_scenario_evaluator(key: str) -> bool:
    """判断评估器键是否已注册。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return key in _EVALUATORS


# 业务意图：按企业、策略和主体生成事件指纹，用于同一主体去重。
def _fingerprint(policy: EnterpriseAlertPolicy, observation: Observation) -> bytes:
    """按企业、策略和主体生成事件指纹，用于同一主体去重。"""
    # 准备 identity，作为当前流程的中间状态或输出数据。
    identity = (
        f"enterprise-alert:v1:{policy.enterprise_id}:{policy.id}:"
        f"{observation['subject_type']}:{observation['subject_key']}"
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(identity.encode("utf-8")).digest()


# 业务意图：按 opened/reminder/recovered 生成通知标题与正文。
def _notification_content(event: EnterpriseAlertEvent, kind: str) -> tuple[str, str]:
    """按 opened/reminder/recovered 生成通知标题与正文。"""
    # 根据 kind == 'recovered' 选择对应业务分支。
    if kind == "recovered":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"预警已恢复：{event.title}"[:255], "该场景已不再满足预警条件。"
    # 根据 kind == 'reminder' 选择对应业务分支。
    if kind == "reminder":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"预警提醒：{event.title}"[:255], event.message
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return event.title[:255], event.message


# 业务意图：生成投递幂等键。
def _delivery_key(
    event: EnterpriseAlertEvent,
    recipient: EnterpriseAlertRecipient,
    kind: str,
    now: datetime,
    cooldown_seconds: int,
    sequence_hint: str | None = None,
) -> str:
    """生成投递幂等键。

    opened/recovered 用 sequence_hint 或当前时间；reminder 在冷却大于 0 时用 timestamp//cooldown 分桶，同一冷却窗口只投一次。
    """
    # 根据 kind in {'opened', 'recovered'} 选择对应业务分支。
    if kind in {"opened", "recovered"}:
        # 准备 sequence，作为当前流程的中间状态或输出数据。
        sequence = sequence_hint or now.isoformat()
    # 根据 cooldown_seconds > 0 选择对应业务分支。
    elif cooldown_seconds > 0:
        # reminder 按冷却窗口分桶，同一窗口内 delivery_key 相同。
        sequence = str(int(now.timestamp()) // cooldown_seconds)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 str 获取 sequence，供后续业务分支继续处理。
        sequence = str(int(now.timestamp()))
    # 准备 digest，作为当前流程的中间状态或输出数据。
    digest = hashlib.sha256(f"{event.id}:{recipient.id}:{kind}:{sequence}".encode()).hexdigest()[:32]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"alert:{event.id}:{recipient.id}:{kind}:{digest}"[:160]


# 业务意图：为策略收件人排队投递。
async def _queue_deliveries(
    session,
    *,
    policy: EnterpriseAlertPolicy,
    event: EnterpriseAlertEvent,
    kind: str,
    now: datetime,
    sequence_hint: str | None = None,
) -> int:
    """为策略收件人排队投递。

    站内信当场写 inbox 并标 sent；缺少邮箱的邮件收件人直接 suppressed。已存在相同 delivery_key 则跳过。
    """
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        await session.execute(
            select(EnterpriseAlertRecipient, User)
            .join(
                User,
                (User.enterprise_id == EnterpriseAlertRecipient.enterprise_id)
                & (User.id == EnterpriseAlertRecipient.user_id),
            )
            .where(
                EnterpriseAlertRecipient.enterprise_id == policy.enterprise_id,
                EnterpriseAlertRecipient.policy_id == policy.id,
                EnterpriseAlertRecipient.enabled.is_(True),
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
            .order_by(EnterpriseAlertRecipient.id)
        )
    ).all()
    # 准备 queued，作为当前流程的中间状态或输出数据。
    queued = 0
    # 调用 _notification_content 获取 (title, message)，供后续业务分支继续处理。
    title, message = _notification_content(event, kind)
    # 遍历 rows，逐项执行当前集合的处理逻辑。
    for recipient, user in rows:
        # 调用 _delivery_key 获取 delivery_key，供后续业务分支继续处理。
        delivery_key = _delivery_key(
            event,
            recipient,
            kind,
            now,
            policy.cooldown_seconds,
            sequence_hint,
        )
        # 调用 scalar 获取 exists，供后续业务分支继续处理。
        exists = await session.scalar(
            select(EnterpriseAlertDelivery.id).where(
                EnterpriseAlertDelivery.enterprise_id == policy.enterprise_id,
                EnterpriseAlertDelivery.delivery_key == delivery_key,
            )
        )
        # 根据 exists is not None 选择对应业务分支。
        if exists is not None:
            # 根据当前条件调整循环控制流。
            continue
        # 准备 payload，作为当前流程的中间状态或输出数据。
        payload = {
            "event_id": event.id,
            "policy_id": policy.id,
            "scenario_code": event.scenario_code,
            "notification_kind": kind,
            "severity": event.severity,
            "status": event.status,
            "subject_type": event.subject_type,
            "subject_key": event.subject_key,
            "title": title,
            "message": message,
            "observed_at": (event.data_observed_at or event.last_seen_at).isoformat(),
        }
        # 准备 missing_email，作为当前流程的中间状态或输出数据。
        missing_email = recipient.channel_type == "email" and not str(user.email or "").strip()
        # 准备 in_app，作为当前流程的中间状态或输出数据。
        in_app = recipient.channel_type == "in_app"
        # 调用 EnterpriseAlertDelivery 获取 delivery，供后续业务分支继续处理。
        delivery = EnterpriseAlertDelivery(
            enterprise_id=policy.enterprise_id,
            alert_event_id=event.id,
            recipient_user_id=user.id,
            notification_channel_id=recipient.notification_channel_id,
            delivery_key=delivery_key,
            channel_type=recipient.channel_type,
            notification_kind=kind,
            recipient_snapshot={
                "user_id": user.id,
                "username": user.username,
                "email": user.email if recipient.channel_type == "email" else None,
            },
            payload_redacted=payload,
            # 站内信同步写 inbox；缺邮箱的邮件直接抑制，避免无效重试。
            status="sent" if in_app else ("suppressed" if missing_email else "pending"),
            attempt_count=1 if in_app else 0,
            next_attempt_at=None if in_app or missing_email else now,
            sent_at=now if in_app else None,
            failure_code="alert_recipient_email_missing" if missing_email else None,
            response_metadata_redacted={"transport": "in_app"} if in_app else None,
            version=1,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        session.add(delivery)
        # 站内信不走 SMTP 回合，打开/提醒/恢复都直接落收件箱。
        if in_app:
            # 调用 scalar 获取 inbox，供后续业务分支继续处理。
            inbox = await session.scalar(
                select(EnterpriseAlertInboxItem).where(
                    EnterpriseAlertInboxItem.alert_event_id == event.id,
                    EnterpriseAlertInboxItem.recipient_user_id == user.id,
                    EnterpriseAlertInboxItem.notification_kind == kind,
                )
            )
            # 根据 inbox is None 选择对应业务分支。
            if inbox is None:
                # 调用 add 完成当前阶段的外部交互或状态处理。
                session.add(
                    EnterpriseAlertInboxItem(
                        enterprise_id=policy.enterprise_id,
                        alert_event_id=event.id,
                        recipient_user_id=user.id,
                        notification_kind=kind,
                        title=title,
                        message=message,
                        is_read=False,
                    )
                )
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 准备 inbox.title，作为当前流程的中间状态或输出数据。
                inbox.title = title
                # 准备 inbox.message，作为当前流程的中间状态或输出数据。
                inbox.message = message
                # 准备 inbox.is_read，作为当前流程的中间状态或输出数据。
                inbox.is_read = False
                # 准备 inbox.read_at，作为当前流程的中间状态或输出数据。
                inbox.read_at = None
        # 准备 queued，作为当前流程的中间状态或输出数据。
        queued += 1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return queued


# 业务意图：取各事件最近一次 pending/claimed/sent 投递时间，供冷却判断。
async def _last_delivery_times(session, policy_id: int) -> dict[int, datetime]:
    """取各事件最近一次 pending/claimed/sent 投递时间，供冷却判断。"""
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        await session.execute(
            select(
                EnterpriseAlertDelivery.alert_event_id,
                func.max(EnterpriseAlertDelivery.created_at),
            )
            .join(
                EnterpriseAlertEvent,
                (EnterpriseAlertEvent.enterprise_id == EnterpriseAlertDelivery.enterprise_id)
                & (EnterpriseAlertEvent.id == EnterpriseAlertDelivery.alert_event_id),
            )
            .where(
                EnterpriseAlertEvent.policy_id == policy_id,
                EnterpriseAlertDelivery.status.in_(("pending", "claimed", "sent")),
            )
            .group_by(EnterpriseAlertDelivery.alert_event_id)
        )
    ).all()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {int(event_id): created_at for event_id, created_at in rows if created_at is not None}


# 业务意图：把评估观察写入事件生命周期。
async def _apply_observations(
    session,
    *,
    policy: EnterpriseAlertPolicy,
    observations: list[Observation],
    now: datetime,
) -> dict[str, int]:
    """把评估观察写入事件生命周期。

    新主体或已恢复主体重新开单并投 opened；仍 open 且冷却到期则投 reminder；本轮未再命中的 open/ack 标 resolved，并按策略决定是否投 recovered。
    """
    # 调用 list 获取 events，供后续业务分支继续处理。
    events = list(
        (
            await session.execute(
                select(EnterpriseAlertEvent)
                .where(
                    EnterpriseAlertEvent.enterprise_id == policy.enterprise_id,
                    EnterpriseAlertEvent.policy_id == policy.id,
                )
                .order_by(EnterpriseAlertEvent.id)
            )
        )
        .scalars()
        .all()
    )
    # 准备 existing，作为当前流程的中间状态或输出数据。
    existing = {(event.subject_type, event.subject_key): event for event in events}
    # 调用 _last_delivery_times 获取 last_deliveries，供后续业务分支继续处理。
    last_deliveries = await _last_delivery_times(session, policy.id)
    # 调用 set 获取 active，供后续业务分支继续处理。
    active: set[tuple[str, str]] = set()
    # 准备 counts，作为当前流程的中间状态或输出数据。
    counts = {"opened": 0, "reminded": 0, "recovered": 0, "deliveries": 0}

    # 遍历 observations，逐项执行当前集合的处理逻辑。
    for observation in observations:
        # 调用 str 获取 subject_type，供后续业务分支继续处理。
        subject_type = str(observation["subject_type"])
        # 准备 subject_key，作为当前流程的中间状态或输出数据。
        subject_key = str(observation["subject_key"])[:160]
        # 准备 identity，作为当前流程的中间状态或输出数据。
        identity = (subject_type, subject_key)
        # 调用 add 完成当前阶段的外部交互或状态处理。
        active.add(identity)
        # 调用 get 获取 event，供后续业务分支继续处理。
        event = existing.get(identity)
        # 根据 event is None 选择对应业务分支。
        if event is None:
            # 调用 EnterpriseAlertEvent 获取 event，供后续业务分支继续处理。
            event = EnterpriseAlertEvent(
                enterprise_id=policy.enterprise_id,
                policy_id=policy.id,
                scenario_code=policy.scenario_code,
                subject_type=subject_type,
                subject_key=subject_key,
                fingerprint=_fingerprint(policy, observation),
                title=str(observation["title"])[:255],
                message=str(observation["message"]),
                evidence=dict(observation.get("evidence") or {}),
                data_observed_at=observation.get("observed_at"),
                severity=policy.severity,
                status="open",
                occurrence_count=1,
                first_seen_at=now,
                last_seen_at=now,
                opened_at=now,
                version=1,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            session.add(event)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await session.flush()
            # 准备 existing[identity]，作为当前流程的中间状态或输出数据。
            existing[identity] = event
            # 准备 counts['opened']，作为当前流程的中间状态或输出数据。
            counts["opened"] += 1
            # 调用 _queue_deliveries 获取 counts['deliveries']，供后续业务分支继续处理。
            counts["deliveries"] += await _queue_deliveries(
                session,
                policy=policy,
                event=event,
                kind="opened",
                now=now,
                sequence_hint=now.isoformat(),
            )
            # 根据当前条件调整循环控制流。
            continue

        # 准备 was_resolved，作为当前流程的中间状态或输出数据。
        was_resolved = event.status == "resolved"
        # 准备 event.title，作为当前流程的中间状态或输出数据。
        event.title = str(observation["title"])[:255]
        # 调用 str 获取 event.message，供后续业务分支继续处理。
        event.message = str(observation["message"])
        # 调用 dict 获取 event.evidence，供后续业务分支继续处理。
        event.evidence = dict(observation.get("evidence") or {})
        # 调用 get 获取 event.data_observed_at，供后续业务分支继续处理。
        event.data_observed_at = observation.get("observed_at")
        # 准备 event.severity，作为当前流程的中间状态或输出数据。
        event.severity = policy.severity
        # 准备 event.last_seen_at，作为当前流程的中间状态或输出数据。
        event.last_seen_at = now
        # 准备 event.occurrence_count，作为当前流程的中间状态或输出数据。
        event.occurrence_count += 1
        # 准备 event.version，作为当前流程的中间状态或输出数据。
        event.version += 1
        # 根据 was_resolved 选择对应业务分支。
        if was_resolved:
            # 准备 event.status，作为当前流程的中间状态或输出数据。
            event.status = "open"
            # 准备 event.opened_at，作为当前流程的中间状态或输出数据。
            event.opened_at = now
            # 准备 event.acknowledged_at，作为当前流程的中间状态或输出数据。
            event.acknowledged_at = None
            # 准备 event.acknowledged_by_user_id，作为当前流程的中间状态或输出数据。
            event.acknowledged_by_user_id = None
            # 准备 event.resolved_at，作为当前流程的中间状态或输出数据。
            event.resolved_at = None
            # 准备 event.resolution_reason，作为当前流程的中间状态或输出数据。
            event.resolution_reason = None
            # 准备 counts['opened']，作为当前流程的中间状态或输出数据。
            counts["opened"] += 1
            # 调用 _queue_deliveries 获取 counts['deliveries']，供后续业务分支继续处理。
            counts["deliveries"] += await _queue_deliveries(
                session,
                policy=policy,
                event=event,
                kind="opened",
                now=now,
                sequence_hint=now.isoformat(),
            )
            # 根据当前条件调整循环控制流。
            continue

        # 调用 get 获取 last_delivery，供后续业务分支继续处理。
        last_delivery = last_deliveries.get(event.id)
        # 最近一次有效投递未过冷却则不再发 reminder。
        cooldown_elapsed = (
            last_delivery is None
            or policy.cooldown_seconds == 0
            or now - last_delivery >= timedelta(seconds=policy.cooldown_seconds)
        )
        # 根据 event.status == 'open' and cooldown_elapsed 选择对应业务分支。
        if event.status == "open" and cooldown_elapsed:
            # 调用 _queue_deliveries 获取 queued，供后续业务分支继续处理。
            queued = await _queue_deliveries(
                session,
                policy=policy,
                event=event,
                kind="reminder",
                now=now,
            )
            # 根据 queued 选择对应业务分支。
            if queued:
                # 准备 counts['reminded']，作为当前流程的中间状态或输出数据。
                counts["reminded"] += 1
                # 准备 counts['deliveries']，作为当前流程的中间状态或输出数据。
                counts["deliveries"] += queued

    # 遍历 events，逐项执行当前集合的处理逻辑。
    for event in events:
        # 根据 event.status not in {'open', 'ack'} 选择对应业务分支。
        if event.status not in {"open", "ack"}:
            # 根据当前条件调整循环控制流。
            continue
        # 根据 (event.subject_type, event.subject_key) in active 选择对应业务分支。
        if (event.subject_type, event.subject_key) in active:
            # 根据当前条件调整循环控制流。
            continue
        # 准备 event.status，作为当前流程的中间状态或输出数据。
        if isinstance(observations, WindowReadings):
            if event.subject_key in observations.covered:
                event.status = "resolved"
                event.resolved_at = now
                event.resolution_reason = "covered_by_prepaid_rule"
                event.version += 1
                continue
            if event.subject_key not in observations.measured:
                # Missing or expired data is not a recovery. Do not send a reminder either.
                continue
        event.status = "resolved"
        event.resolved_at = now
        event.resolution_reason = "scenario_condition_cleared"
        # 准备 event.version，作为当前流程的中间状态或输出数据。
        event.version += 1
        # 准备 counts['recovered']，作为当前流程的中间状态或输出数据。
        counts["recovered"] += 1
        # 仅策略开启恢复通知时投 recovered。
        if policy.notify_on_recovery:
            # 调用 _queue_deliveries 获取 counts['deliveries']，供后续业务分支继续处理。
            counts["deliveries"] += await _queue_deliveries(
                session,
                policy=policy,
                event=event,
                kind="recovered",
                now=now,
                sequence_hint=now.isoformat(),
            )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return counts


# 业务意图：投递一条已 claimed 的邮件。
async def _deliver_one(delivery_id: int, claim_version: int) -> str:
    """投递一条已 claimed 的邮件。

    成功标 sent；失败按次数退避，达到 MAX_DELIVERY_ATTEMPTS 后 suppressed。
    """
    # 调用 _now 获取 now，供后续业务分支继续处理。
    now = _now()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 scalar 获取 delivery，供后续业务分支继续处理。
        delivery = await session.scalar(
            select(EnterpriseAlertDelivery)
            .where(
                EnterpriseAlertDelivery.id == delivery_id,
                EnterpriseAlertDelivery.version == claim_version,
                EnterpriseAlertDelivery.status == "claimed",
            )
            # Keep this individual row locked through SMTP and its commit.
            # A stale-claim scanner must skip a delivery that is still sending.
            .with_for_update(skip_locked=True)
        )
        # 根据 delivery is None or delivery.status != 'claimed' 选择对应业务分支。
        if delivery is None or delivery.status != "claimed":
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "skipped",
                entity="alert_delivery",
                identifiers={"delivery_id": delivery_id},
                reason_code="delivery_not_owned",
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "skipped"
        # 调用 scalar 获取 event，供后续业务分支继续处理。
        event = await session.scalar(
            select(EnterpriseAlertEvent).where(
                EnterpriseAlertEvent.id == delivery.alert_event_id,
                EnterpriseAlertEvent.enterprise_id == delivery.enterprise_id,
            )
        )
        # 调用 scalar 获取 user，供后续业务分支继续处理。
        user = await session.scalar(
            select(User).where(
                User.id == delivery.recipient_user_id,
                User.enterprise_id == delivery.enterprise_id,
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
        )
        # 准备 channel，作为当前流程的中间状态或输出数据。
        channel = None
        # 根据 delivery.notification_channel_id is not None 选择对应业务分支。
        if delivery.notification_channel_id is not None:
            # 调用 scalar 获取 channel，供后续业务分支继续处理。
            channel = await session.scalar(
                select(NotificationChannel).where(
                    NotificationChannel.id == delivery.notification_channel_id,
                    NotificationChannel.enterprise_id == delivery.enterprise_id,
                    NotificationChannel.channel_type == "smtp",
                    NotificationChannel.status == "active",
                )
            )
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 根据 event is None or user is None 选择对应业务分支。
            if event is None or user is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("alert_delivery_target_unavailable")
            # 根据 not str(user.email or '').strip() 选择对应业务分支。
            if not str(user.email or "").strip():
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("alert_recipient_email_missing")
            # 根据 channel is None or channel.credential_id is None 选择对应业务分支。
            if channel is None or channel.credential_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("alert_email_channel_unavailable")
            # 调用 read_configuration_secret 获取 secret，供后续业务分支继续处理。
            secret = await read_configuration_secret(
                session,
                enterprise_id=delivery.enterprise_id,
                credential_id=channel.credential_id,
                domain="notification",
                purpose="smtp_password",
            )
            # 调用 dict 获取 config，供后续业务分支继续处理。
            config = dict(channel.public_config or {})
            # 调用 update 完成当前阶段的外部交互或状态处理。
            config.update(
                {
                    "recipient": str(user.email).strip(),
                    "subject": str(delivery.payload_redacted.get("title") or event.title)[:255],
                }
            )
            # 调用 deliver_smtp 获取 metadata，供后续业务分支继续处理。
            metadata = await deliver_smtp(config, delivery.payload_redacted, secret)
            # 准备 delivery.status，作为当前流程的中间状态或输出数据。
            delivery.status = "sent"
            # 准备 delivery.sent_at，作为当前流程的中间状态或输出数据。
            delivery.sent_at = now
            # 准备 delivery.next_attempt_at，作为当前流程的中间状态或输出数据。
            delivery.next_attempt_at = None
            # 准备 delivery.failure_code，作为当前流程的中间状态或输出数据。
            delivery.failure_code = None
            # 准备 delivery.response_metadata_redacted，作为当前流程的中间状态或输出数据。
            delivery.response_metadata_redacted = metadata
            # 准备 delivery.version，作为当前流程的中间状态或输出数据。
            delivery.version += 1
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await session.commit()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "sent"
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 准备 failure，作为当前流程的中间状态或输出数据。
            failure = (
                str(exc)[:64]
                if isinstance(exc, ValueError) and str(exc).startswith("alert_")
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else delivery_failure_code(exc)
            )
            # 准备 delivery.failure_code，作为当前流程的中间状态或输出数据。
            delivery.failure_code = failure
            # 准备 delivery.claimed_at，作为当前流程的中间状态或输出数据。
            delivery.claimed_at = None
            # 准备 delivery.version，作为当前流程的中间状态或输出数据。
            delivery.version += 1
            # 根据 delivery.attempt_count >= MAX_DELIVERY_ATTEMPTS 选择对应业务分支。
            if delivery.attempt_count >= MAX_DELIVERY_ATTEMPTS:
                # 准备 delivery.status，作为当前流程的中间状态或输出数据。
                delivery.status = "suppressed"
                # 准备 delivery.next_attempt_at，作为当前流程的中间状态或输出数据。
                delivery.next_attempt_at = None
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 准备 delivery.status，作为当前流程的中间状态或输出数据。
                delivery.status = "failed"
                # 退避 60、120、240... 秒，封顶 1 小时。
                retry_seconds = min(3600, 60 * (2 ** max(delivery.attempt_count - 1, 0)))
                # 准备 delivery.next_attempt_at，作为当前流程的中间状态或输出数据。
                delivery.next_attempt_at = now + timedelta(seconds=retry_seconds)
            # 准备 item_ids，作为当前流程的中间状态或输出数据。
            item_ids = {
                "delivery_id": delivery_id,
                "enterprise_id": delivery.enterprise_id,
                "alert_event_id": delivery.alert_event_id,
                "attempt_count": delivery.attempt_count,
            }
            # 准备 retry_at，作为当前流程的中间状态或输出数据。
            retry_at = delivery.next_attempt_at
            # 准备 delivery_status，作为当前流程的中间状态或输出数据。
            delivery_status = delivery.status
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await session.commit()
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "failed",
                entity="alert_delivery",
                identifiers=item_ids,
                reason_code=failure,
                retry_at=retry_at,
                error=exc,
            )
            # 根据 delivery_status == 'suppressed' 选择对应业务分支。
            if delivery_status == "suppressed":
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "skipped",
                    entity="alert_delivery",
                    identifiers={"delivery_id": delivery_id},
                    reason_code="delivery_retry_limit_reached",
                )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "failed"


# 业务意图：Claim and deliver queued enterprise emails with bounded retry.
async def run_enterprise_alert_delivery_pass(*, limit: int = 100) -> dict[str, int]:
    """Claim and deliver queued enterprise emails with bounded retry.

    领取并投递排队中的企业邮件，带次数上限与过期重领。

    只处理 email 通道。pending/failed 且到期，或 claimed 超过 5 分钟，会被领取。
    """

    # 调用 _now 获取 now，供后续业务分支继续处理。
    now = _now()
    # claimed 超过 5 分钟视为卡死，允许其他回合重领。
    stale_claim = now - timedelta(minutes=5)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 list 获取 deliveries，供后续业务分支继续处理。
        deliveries = list(
            (
                await session.execute(
                    select(EnterpriseAlertDelivery)
                    .join(
                        Enterprise,
                        Enterprise.id == EnterpriseAlertDelivery.enterprise_id,
                    )
                    .where(
                        Enterprise.is_active.is_(True),
                        # 投递回合只外呼邮件；站内信已在排队时完成。
                        EnterpriseAlertDelivery.channel_type == "email",
                        or_(
                            (
                                EnterpriseAlertDelivery.status.in_(("pending", "failed"))
                                & EnterpriseAlertDelivery.next_attempt_at.is_not(None)
                                & (EnterpriseAlertDelivery.next_attempt_at <= now)
                            ),
                            (
                                (EnterpriseAlertDelivery.status == "claimed")
                                & (EnterpriseAlertDelivery.claimed_at < stale_claim)
                            ),
                        ),
                    )
                    .order_by(EnterpriseAlertDelivery.id)
                    .limit(limit)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        # 准备 claims，作为当前流程的中间状态或输出数据。
        claims: list[tuple[int, int]] = []
        # 遍历 deliveries，逐项执行当前集合的处理逻辑。
        for delivery in deliveries:
            # 准备 delivery.status，作为当前流程的中间状态或输出数据。
            delivery.status = "claimed"
            # 准备 delivery.claimed_at，作为当前流程的中间状态或输出数据。
            delivery.claimed_at = now
            # 准备 delivery.attempt_count，作为当前流程的中间状态或输出数据。
            delivery.attempt_count += 1
            # 准备 delivery.next_attempt_at，作为当前流程的中间状态或输出数据。
            delivery.next_attempt_at = None
            # 准备 delivery.version，作为当前流程的中间状态或输出数据。
            delivery.version += 1
            # 调用 append 完成当前阶段的外部交互或状态处理。
            claims.append((delivery.id, delivery.version))
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()

    # 准备 counts，作为当前流程的中间状态或输出数据。
    counts = {"claimed": len(claims), "sent": 0, "failed": 0, "skipped": 0}
    # 遍历 claims，逐项执行当前集合的处理逻辑。
    for delivery_id, claim_version in claims:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with item_scope("alert_delivery", {"delivery_id": delivery_id}):
            # 调用 _deliver_one 获取 result，供后续业务分支继续处理。
            result = await _deliver_one(delivery_id, claim_version)
            # 准备 counts[result]，作为当前流程的中间状态或输出数据。
            counts[result] = counts.get(result, 0) + 1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return counts


# 业务意图：Evaluate all enabled enterprise policies and process their notifications.
async def run_enterprise_alerting_pass() -> dict[str, int]:
    """Evaluate all enabled enterprise policies and process their notifications.

    评估全部启用中的企业策略，再跑一轮邮件投递。

    策略用 skip_locked 领取。评估在嵌套事务中执行，失败只回写 last_error_code，不中断整轮。
    """

    # 准备 counts，作为当前流程的中间状态或输出数据。
    counts = {
        "policies": 0,
        "evaluated": 0,
        "skipped": 0,
        "failed": 0,
        "opened": 0,
        "reminded": 0,
        "recovered": 0,
        "deliveries": 0,
        "emails_sent": 0,
        "emails_failed": 0,
    }
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 list 获取 policies，供后续业务分支继续处理。
        await reap_delivery_tests(session)
        policies = list(
            (
                await session.execute(
                    select(EnterpriseAlertPolicy)
                    .join(Enterprise, Enterprise.id == EnterpriseAlertPolicy.enterprise_id)
                    .where(
                        EnterpriseAlertPolicy.enabled.is_(True),
                        EnterpriseAlertPolicy.deleted_at.is_(None),
                        Enterprise.is_active.is_(True),
                    )
                    .order_by(EnterpriseAlertPolicy.id)
                    # 多 worker 并发时跳过已被锁定的策略，避免重复评估。
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        # 调用 len 获取 counts['policies']，供后续业务分支继续处理。
        counts["policies"] = len(policies)
        prepaid: set[tuple[int, str]] = set()
        policies.sort(key=lambda row: row.scenario_code != "upstream_prepaid_balance_low")
        for policy in policies:
            # 准备 policy_ids，作为当前流程的中间状态或输出数据。
            policy_ids = {"policy_id": policy.id, "enterprise_id": policy.enterprise_id}
            # 调用 get_scenario 获取 scenario，供后续业务分支继续处理。
            scenario = get_scenario(policy.scenario_code)
            # 准备 evaluator，作为当前流程的中间状态或输出数据。
            evaluator = _EVALUATORS.get(scenario.evaluator_key) if scenario else None
            # 根据 evaluator is None 选择对应业务分支。
            if scenario is None or evaluator is None:
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "skipped",
                    entity="alert_policy",
                    identifiers={
                        "policy_id": policy.id,
                        "enterprise_id": policy.enterprise_id,
                        "scenario_code": policy.scenario_code,
                    },
                    reason_code="scenario_evaluator_missing",
                )
                # 准备 counts['skipped']，作为当前流程的中间状态或输出数据。
                counts["skipped"] += 1
                # 根据当前条件调整循环控制流。
                continue
            # 调用 _now 获取 now，供后续业务分支继续处理。
            now = _now()
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 在受控上下文中执行操作，退出时自动释放或提交资源。
                async with session.begin_nested():
                    policy.settings = normalize_scenario_settings(scenario, policy.settings)
                    # 调用 evaluator 获取 observations，供后续业务分支继续处理。
                    observations = await evaluator(session, policy)
                    if isinstance(observations, WindowReadings) and policy.scenario_code == "upstream_quota_window_low":
                        observations.covered = {
                            key for key in observations.measured if (policy.enterprise_id, key) in prepaid
                        }
                        observations[:] = [
                            row for row in observations if row["subject_key"] not in observations.covered
                        ]
                    # 调用 _apply_observations 获取 result，供后续业务分支继续处理。
                    result = await _apply_observations(
                        session,
                        policy=policy,
                        observations=observations,
                        now=now,
                    )
                    # 准备 policy.last_evaluated_at，作为当前流程的中间状态或输出数据。
                    policy.last_evaluated_at = now
                    # 准备 policy.last_error_code，作为当前流程的中间状态或输出数据。
                    policy.last_error_code = (
                        next(iter(observations.unavailable.values()), None)
                        if isinstance(observations, WindowReadings)
                        else None
                    )
                    policy.version += 1
                if policy.scenario_code == "upstream_prepaid_balance_low":
                    prepaid.update((policy.enterprise_id, row["subject_key"]) for row in observations)
                counts["evaluated"] += 1
                # 遍历 ('opened', 'reminded', 'recovered', 'deliveries')，逐项执行当前集合的处理逻辑。
                for key in ("opened", "reminded", "recovered", "deliveries"):
                    # 准备 counts[key]，作为当前流程的中间状态或输出数据。
                    counts[key] += result[key]
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception as exc:
                # 准备 counts['failed']，作为当前流程的中间状态或输出数据。
                counts["failed"] += 1
                # 准备 policy.last_evaluated_at，作为当前流程的中间状态或输出数据。
                policy.last_evaluated_at = now
                # 准备 policy.last_error_code，作为当前流程的中间状态或输出数据。
                policy.last_error_code = f"evaluation_{type(exc).__name__}"[:64]
                # 准备 policy.version，作为当前流程的中间状态或输出数据。
                policy.version += 1
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "failed",
                    entity="alert_policy",
                    identifiers=policy_ids,
                    reason_code=policy.last_error_code,
                    error=exc,
                )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()

    # 调用 run_enterprise_alert_delivery_pass 获取 delivery_counts，供后续业务分支继续处理。
    delivery_counts = await run_enterprise_alert_delivery_pass()
    # 准备 counts['emails_sent']，作为当前流程的中间状态或输出数据。
    counts["emails_sent"] = delivery_counts["sent"]
    # 准备 counts['emails_failed']，作为当前流程的中间状态或输出数据。
    counts["emails_failed"] = delivery_counts["failed"]

    # 复用共享边界 app.background.results，避免在本模块复制其规则
    from app.background.results import record_pass_counts

    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(
        claimed=counts["policies"] + delivery_counts["claimed"],
        succeeded=counts["evaluated"] + delivery_counts["sent"],
        failed=counts["failed"] + delivery_counts["failed"],
        skipped=counts["skipped"] + delivery_counts["skipped"],
        details=counts,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return counts


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "has_scenario_evaluator",
    "register_scenario_evaluator",
    "run_enterprise_alert_delivery_pass",
    "run_enterprise_alerting_pass",
]
