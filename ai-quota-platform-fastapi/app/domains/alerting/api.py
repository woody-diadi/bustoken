"""Enterprise alert template, policy, recipient, and event control API."""

# 模块说明：实现 api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 uuid 依赖，使 api 使用标准接口完成其职责
import uuid

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user, require_admin_or_enterprise_owner

# 复用共享边界 app.domains.alerting.models，避免在本模块复制其规则
from app.domains.alerting.models import (
    EnterpriseAlertEvent,
    EnterpriseAlertInboxItem,
    EnterpriseAlertPolicy,
    EnterpriseAlertRecipient,
)

# 复用共享边界 app.domains.alerting.runtime，避免在本模块复制其规则
from app.domains.alerting.runtime import has_scenario_evaluator

# 复用共享边界 app.domains.alerting.scenarios，避免在本模块复制其规则
from app.domains.alerting.scenarios import (
    builtin_scenarios,
    normalize_scenario_settings,
    require_scenario,
)

# 复用共享边界 app.domains.alerting.schemas，避免在本模块复制其规则
from app.domains.alerting.schemas import (
    EnterpriseAlertPolicyCreate,
    EnterpriseAlertPolicyUpdate,
    RecipientBindingInput,
)

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import (
    ApiBoundaryError,
    commit,
    enterprise_scope,
    error_response,
    public_model,
    response,
)

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import NotificationChannel

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as _now


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/enterprise-alerting", tags=["Enterprise Alerting"])


# 业务意图：解析当前用户可访问的企业范围，并返回确定的企业编号。
def _owner(user: User, requested: int | None) -> int:
    """解析当前用户可访问的企业范围，并返回确定的企业编号。"""
    # 调用 enterprise_scope 获取 owner，供后续业务分支继续处理。
    owner = enterprise_scope(user, requested)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert owner is not None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return owner


# 业务意图：规范化场景配置，并把配置校验错误转换为 API 边界错误。
def _settings(scenario, supplied: dict | None) -> dict:
    """规范化场景配置，并把配置校验错误转换为 API 边界错误。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return normalize_scenario_settings(scenario, supplied)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("alert_scenario_settings_invalid", str(exc)) from exc


# 业务意图：校验启用策略所需的场景评估器和收件人绑定。
def _ensure_enable_ready(scenario, enabled: bool, bindings: list[RecipientBindingInput]) -> None:
    """校验启用策略所需的场景评估器和收件人绑定。"""
    # 根据 not enabled 选择对应业务分支。
    if not enabled:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 根据 not has_scenario_evaluator(scenario.evaluator_key) 选择对应业务分支。
    if not has_scenario_evaluator(scenario.evaluator_key):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError(
            "alert_scenario_evaluator_not_ready",
            "the built-in scenario evaluator has not been connected yet",
            status_code=409,
        )
    # 根据 not any((binding.user_ids for binding in bindings)) 选择对应业务分支。
    if not any(binding.user_ids for binding in bindings):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError(
            "alert_recipient_required",
            "an enabled alert policy requires at least one recipient",
        )


# 业务意图：校验收件人绑定的唯一性、用户归属和通知渠道状态。
async def _validated_recipients(
    db: AsyncSession,
    *,
    enterprise_id: int,
    bindings: list[RecipientBindingInput],
) -> tuple[list[tuple[RecipientBindingInput, User]], dict[int, NotificationChannel]]:
    """校验收件人绑定的唯一性、用户归属和通知渠道状态。"""
    # 准备 channels，作为当前流程的中间状态或输出数据。
    channels = [binding.channel_type for binding in bindings]
    # 根据 len(channels) != len(set(channels)) 选择对应业务分支。
    if len(channels) != len(set(channels)):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("alert_recipient_channel_duplicate")
    # 遍历 bindings，逐项执行当前集合的处理逻辑。
    for binding in bindings:
        # 根据 binding.channel_type == 'in_app' and binding.notification_channel_id is not None 选择对应业务分支。
        if binding.channel_type == "in_app" and binding.notification_channel_id is not None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("alert_recipient_channel_invalid")
        # 根据 binding.channel_type == 'email' and binding.user_ids and (binding.notification_ch… 选择对应业务分支。
        if binding.channel_type == "email" and binding.user_ids and binding.notification_channel_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("alert_email_channel_required")

    # 准备 user_ids，作为当前流程的中间状态或输出数据。
    user_ids = {user_id for binding in bindings for user_id in binding.user_ids}
    # 准备 users，作为当前流程的中间状态或输出数据。
    users = []
    # 根据 user_ids 选择对应业务分支。
    if user_ids:
        # 调用 list 获取 users，供后续业务分支继续处理。
        users = list(
            (
                await db.execute(
                    select(User).where(
                        User.enterprise_id == enterprise_id,
                        User.id.in_(user_ids),
                        User.is_active.is_(True),
                        User.deleted_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
    # 准备 users_by_id，作为当前流程的中间状态或输出数据。
    users_by_id = {user.id: user for user in users}
    # 根据 set(users_by_id) != user_ids 选择对应业务分支。
    if set(users_by_id) != user_ids:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError(
            "alert_recipient_not_eligible",
            "recipients must be active users of the selected enterprise",
        )

    # 准备 channel_ids，作为当前流程的中间状态或输出数据。
    channel_ids = {
        binding.notification_channel_id for binding in bindings if binding.notification_channel_id is not None
    }
    # 准备 notification_channels，作为当前流程的中间状态或输出数据。
    notification_channels: list[NotificationChannel] = []
    # 根据 channel_ids 选择对应业务分支。
    if channel_ids:
        # 调用 list 获取 notification_channels，供后续业务分支继续处理。
        notification_channels = list(
            (
                await db.execute(
                    select(NotificationChannel).where(
                        NotificationChannel.enterprise_id == enterprise_id,
                        NotificationChannel.id.in_(channel_ids),
                        NotificationChannel.channel_type == "smtp",
                        NotificationChannel.status == "active",
                    )
                )
            )
            .scalars()
            .all()
        )
    # 准备 channel_by_id，作为当前流程的中间状态或输出数据。
    channel_by_id = {channel.id: channel for channel in notification_channels}
    # 根据 set(channel_by_id) != channel_ids 选择对应业务分支。
    if set(channel_by_id) != channel_ids:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError(
            "alert_email_channel_unavailable",
            "email recipients require an active SMTP channel owned by the enterprise",
        )

    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows: list[tuple[RecipientBindingInput, User]] = []
    # 遍历 bindings，逐项执行当前集合的处理逻辑。
    for binding in bindings:
        # 遍历 binding.user_ids，逐项执行当前集合的处理逻辑。
        for user_id in binding.user_ids:
            # 准备 user，作为当前流程的中间状态或输出数据。
            user = users_by_id[user_id]
            # 根据 binding.channel_type == 'email' and (not str(user.email or '').strip()) 选择对应业务分支。
            if binding.channel_type == "email" and not str(user.email or "").strip():
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ApiBoundaryError(
                    "alert_recipient_email_missing",
                    f"user {user.username} has no email address",
                )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            rows.append((binding, user))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return rows, channel_by_id


# 业务意图：用新的收件人绑定替换策略下现有的收件人记录。
async def _replace_recipients(
    db: AsyncSession,
    *,
    policy: EnterpriseAlertPolicy,
    bindings: list[RecipientBindingInput],
) -> None:
    """用新的收件人绑定替换策略下现有的收件人记录。"""
    # 调用 _validated_recipients 获取 (validated, _)，供后续业务分支继续处理。
    validated, _ = await _validated_recipients(
        db,
        enterprise_id=policy.enterprise_id,
        bindings=bindings,
    )
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    await db.execute(delete(EnterpriseAlertRecipient).where(EnterpriseAlertRecipient.policy_id == policy.id))
    # 遍历 validated，逐项执行当前集合的处理逻辑。
    for binding, user in validated:
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(
            EnterpriseAlertRecipient(
                enterprise_id=policy.enterprise_id,
                policy_id=policy.id,
                user_id=user.id,
                channel_type=binding.channel_type,
                notification_channel_id=binding.notification_channel_id,
                enabled=True,
                version=1,
            )
        )


# 业务意图：批量加载策略收件人，并组装策略响应载荷。
async def _policy_payloads(
    db: AsyncSession,
    policies: list[EnterpriseAlertPolicy],
) -> list[dict]:
    """批量加载策略收件人，并组装策略响应载荷。"""
    # 准备 policy_ids，作为当前流程的中间状态或输出数据。
    policy_ids = [policy.id for policy in policies]
    # 准备 recipients，作为当前流程的中间状态或输出数据。
    recipients: list[EnterpriseAlertRecipient] = []
    # 根据 policy_ids 选择对应业务分支。
    if policy_ids:
        # 调用 list 获取 recipients，供后续业务分支继续处理。
        recipients = list(
            (
                await db.execute(
                    select(EnterpriseAlertRecipient)
                    .where(
                        EnterpriseAlertRecipient.policy_id.in_(policy_ids),
                        EnterpriseAlertRecipient.enabled.is_(True),
                    )
                    .order_by(
                        EnterpriseAlertRecipient.policy_id,
                        EnterpriseAlertRecipient.channel_type,
                        EnterpriseAlertRecipient.id,
                    )
                )
            )
            .scalars()
            .all()
        )
    # 准备 user_ids，作为当前流程的中间状态或输出数据。
    user_ids = {recipient.user_id for recipient in recipients}
    # 准备 users，作为当前流程的中间状态或输出数据。
    users: list[User] = []
    # 根据 user_ids 选择对应业务分支。
    if user_ids:
        # 调用 list 获取 users，供后续业务分支继续处理。
        users = list((await db.execute(select(User).where(User.id.in_(user_ids)))).scalars().all())
    # 准备 users_by_id，作为当前流程的中间状态或输出数据。
    users_by_id = {user.id: user for user in users}
    # 准备 grouped，作为当前流程的中间状态或输出数据。
    grouped: dict[int, list[dict]] = {policy_id: [] for policy_id in policy_ids}
    # 遍历 recipients，逐项执行当前集合的处理逻辑。
    for recipient in recipients:
        # 调用 get 获取 user，供后续业务分支继续处理。
        user = users_by_id.get(recipient.user_id)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        grouped.setdefault(recipient.policy_id, []).append(
            {
                "id": recipient.id,
                "channel_type": recipient.channel_type,
                "notification_channel_id": recipient.notification_channel_id,
                "user_id": recipient.user_id,
                "username": getattr(user, "username", None),
                "email": getattr(user, "email", None),
                "email_configured": bool(str(getattr(user, "email", None) or "").strip()),
            }
        )

    # 准备 payloads，作为当前流程的中间状态或输出数据。
    payloads = []
    # 遍历 policies，逐项执行当前集合的处理逻辑。
    for policy in policies:
        # 调用 public_model 获取 value，供后续业务分支继续处理。
        value = public_model(policy, hidden={"deleted_at"})
        # 调用 require_scenario 获取 scenario，供后续业务分支继续处理。
        scenario = require_scenario(policy.scenario_code)
        value["settings"] = _settings(scenario, policy.settings)
        # 调用 get 获取 value['recipients']，供后续业务分支继续处理。
        value["recipients"] = grouped.get(policy.id, [])
        # 准备 value['scenario']，作为当前流程的中间状态或输出数据。
        value["scenario"] = {
            "name": scenario.name,
            "category": scenario.category,
            "evaluation_status": ("ready" if has_scenario_evaluator(scenario.evaluator_key) else "skeleton"),
        }
        # 调用 append 完成当前阶段的外部交互或状态处理。
        payloads.append(value)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return payloads


# 业务意图：按企业范围读取未删除的策略，可选地锁定记录。
async def _policy(
    db: AsyncSession,
    *,
    policy_id: int,
    enterprise_id: int,
    lock: bool = False,
) -> EnterpriseAlertPolicy:
    """按企业范围读取未删除的策略，可选地锁定记录。"""
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(EnterpriseAlertPolicy).where(
        EnterpriseAlertPolicy.id == policy_id,
        EnterpriseAlertPolicy.enterprise_id == enterprise_id,
        EnterpriseAlertPolicy.deleted_at.is_(None),
    )
    # 根据 lock 选择对应业务分支。
    if lock:
        # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
        statement = statement.with_for_update()
    # 调用 scalar 获取 policy，供后续业务分支继续处理。
    policy = await db.scalar(statement)
    # 根据 policy is None 选择对应业务分支。
    if policy is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("alert_policy_not_found", status_code=404)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return policy


# 业务意图：列出当前企业可用的告警场景。
@router.get("/scenarios")
async def list_scenarios(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    current_user: User = Depends(require_admin_or_enterprise_owner),
) -> JSONResponse:
    """列出当前企业可用的告警场景。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _owner 完成当前阶段的外部交互或状态处理。
        _owner(current_user, enterprise_id)
        # 准备 items，作为当前流程的中间状态或输出数据。
        items = []
        # 遍历 builtin_scenarios()，逐项执行当前集合的处理逻辑。
        for scenario in builtin_scenarios():
            # 调用 public 获取 item，供后续业务分支继续处理。
            item = scenario.public()
            # 准备 item['evaluation_status']，作为当前流程的中间状态或输出数据。
            item["evaluation_status"] = "ready" if has_scenario_evaluator(scenario.evaluator_key) else "skeleton"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            items.append(item)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "items": items,
                "custom_scenarios_supported": False,
                "extension_contract": "register_scenario_evaluator",
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：分页查询当前企业中可作为收件人的用户。
@router.get("/recipient-candidates")
async def list_recipient_candidates(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    keyword: str = Query("", max_length=128),
    page: int = Query(1, ge=1),
    per_page: int = Query(100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin_or_enterprise_owner),
) -> JSONResponse:
    """分页查询当前企业中可作为收件人的用户。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [
            User.enterprise_id == owner,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        ]
        # 根据 keyword.strip() 选择对应业务分支。
        if keyword.strip():
            # 准备 pattern，作为当前流程的中间状态或输出数据。
            pattern = f"%{keyword.strip()}%"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(or_(User.username.like(pattern), User.email.like(pattern)))
        # 调用 int 获取 total，供后续业务分支继续处理。
        total = int(await db.scalar(select(func.count()).select_from(User).where(*conditions)) or 0)
        # 调用 list 获取 users，供后续业务分支继续处理。
        users = list(
            (
                await db.execute(
                    select(User)
                    .where(*conditions)
                    .order_by(User.username, User.id)
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "items": [
                    {
                        "id": user.id,
                        "username": user.username,
                        "email": user.email,
                        "email_configured": bool(str(user.email or "").strip()),
                        "role": user.role,
                    }
                    for user in users
                ],
                "page": page,
                "per_page": per_page,
                "total": total,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：分页查询当前企业的告警策略及其收件人。
@router.get("/policies")
async def list_policies(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin_or_enterprise_owner),
) -> JSONResponse:
    """分页查询当前企业的告警策略及其收件人。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [
            EnterpriseAlertPolicy.enterprise_id == owner,
            EnterpriseAlertPolicy.deleted_at.is_(None),
        ]
        # 调用 int 获取 total，供后续业务分支继续处理。
        total = int(await db.scalar(select(func.count()).select_from(EnterpriseAlertPolicy).where(*conditions)) or 0)
        # 调用 list 获取 policies，供后续业务分支继续处理。
        policies = list(
            (
                await db.execute(
                    select(EnterpriseAlertPolicy)
                    .where(*conditions)
                    .order_by(EnterpriseAlertPolicy.created_at.desc(), EnterpriseAlertPolicy.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "items": await _policy_payloads(db, policies),
                "page": page,
                "per_page": per_page,
                "total": total,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ApiBoundaryError, ValueError) as exc:
        # 准备 boundary，作为当前流程的中间状态或输出数据。
        boundary = exc if isinstance(exc, ApiBoundaryError) else ApiBoundaryError(str(exc))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, boundary)


# 业务意图：创建企业告警策略并校验场景、配置和收件人。
@router.post("/policies")
async def create_policy(
    body: EnterpriseAlertPolicyCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin_or_enterprise_owner),
) -> JSONResponse:
    """创建企业告警策略并校验场景、配置和收件人。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, body.enterprise_id)
        # 调用 require_scenario 获取 scenario，供后续业务分支继续处理。
        scenario = require_scenario(body.scenario_code)
        # 调用 _ensure_enable_ready 完成当前阶段的外部交互或状态处理。
        _ensure_enable_ready(scenario, body.enabled, body.recipients)
        # 调用 EnterpriseAlertPolicy 获取 policy，供后续业务分支继续处理。
        policy = EnterpriseAlertPolicy(
            enterprise_id=owner,
            policy_code=f"{scenario.code}-{uuid.uuid4().hex[:12]}",
            scenario_code=scenario.code,
            template_version=scenario.version,
            name=(body.name or scenario.name).strip(),
            severity=body.severity or scenario.default_severity,
            settings=_settings(scenario, body.settings),
            target_scope={"mode": "all_enterprise_resources"},
            cooldown_seconds=body.cooldown_seconds,
            notify_on_recovery=body.notify_on_recovery,
            enabled=body.enabled,
            created_by_user_id=current_user.id,
            updated_by_user_id=current_user.id,
            version=1,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(policy)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 _replace_recipients 完成当前阶段的外部交互或状态处理。
        await _replace_recipients(db, policy=policy, bindings=body.recipients)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, policy)
        # 调用 public_model 获取 payload，供后续业务分支继续处理。
        payload = public_model(policy, hidden={"deleted_at"})
        # 准备 payload['recipients']，作为当前流程的中间状态或输出数据。
        payload["recipients"] = [
            {
                "channel_type": binding.channel_type,
                "notification_channel_id": binding.notification_channel_id,
                "user_id": user_id,
            }
            for binding in body.recipients
            for user_id in binding.user_ids
        ]
        # 准备 payload['scenario']，作为当前流程的中间状态或输出数据。
        payload["scenario"] = {
            "name": scenario.name,
            "category": scenario.category,
            "evaluation_status": ("ready" if has_scenario_evaluator(scenario.evaluator_key) else "skeleton"),
        }
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, payload, status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, ApiBoundaryError(str(exc)))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：更新企业告警策略，并在需要时替换其收件人绑定。
@router.put("/policies/{policy_id}")
async def update_policy(
    policy_id: int,
    body: EnterpriseAlertPolicyUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin_or_enterprise_owner),
) -> JSONResponse:
    """更新企业告警策略，并在需要时替换其收件人绑定。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, body.enterprise_id)
        # 调用 _policy 获取 policy，供后续业务分支继续处理。
        policy = await _policy(db, policy_id=policy_id, enterprise_id=owner, lock=True)
        # 调用 require_scenario 获取 scenario，供后续业务分支继续处理。
        scenario = require_scenario(policy.scenario_code)
        # 调用 list 获取 existing_recipients，供后续业务分支继续处理。
        existing_recipients = list(
            (
                await db.execute(
                    select(EnterpriseAlertRecipient).where(
                        EnterpriseAlertRecipient.policy_id == policy.id,
                        EnterpriseAlertRecipient.enabled.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        # 准备 bindings，作为当前流程的中间状态或输出数据。
        bindings = body.recipients
        # 根据 bindings is None 选择对应业务分支。
        if bindings is None:
            # 准备 grouped，作为当前流程的中间状态或输出数据。
            grouped: dict[tuple[str, int | None], list[int]] = {}
            # 遍历 existing_recipients，逐项执行当前集合的处理逻辑。
            for recipient in existing_recipients:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                grouped.setdefault((recipient.channel_type, recipient.notification_channel_id), []).append(
                    recipient.user_id
                )
            # 准备 bindings，作为当前流程的中间状态或输出数据。
            bindings = [
                RecipientBindingInput.model_validate(
                    {
                        "channel_type": channel_type,
                        "notification_channel_id": channel_id,
                        "user_ids": user_ids,
                    }
                )
                for (channel_type, channel_id), user_ids in grouped.items()
            ]
        # 准备 target_enabled，作为当前流程的中间状态或输出数据。
        target_enabled = body.enabled if body.enabled is not None else policy.enabled
        # 调用 _ensure_enable_ready 完成当前阶段的外部交互或状态处理。
        _ensure_enable_ready(scenario, target_enabled, bindings)
        # 根据 body.name is not None 选择对应业务分支。
        if body.name is not None:
            # 调用 strip 获取 policy.name，供后续业务分支继续处理。
            policy.name = body.name.strip()
        # 根据 body.severity is not None 选择对应业务分支。
        if body.severity is not None:
            # 准备 policy.severity，作为当前流程的中间状态或输出数据。
            policy.severity = body.severity
        # 根据 body.settings is not None 选择对应业务分支。
        if body.settings is not None:
            # 调用 _settings 获取 policy.settings，供后续业务分支继续处理。
            policy.settings = _settings(scenario, body.settings)
            # 准备 policy.template_version，作为当前流程的中间状态或输出数据。
            policy.template_version = scenario.version
        # 根据 body.cooldown_seconds is not None 选择对应业务分支。
        if body.cooldown_seconds is not None:
            # 准备 policy.cooldown_seconds，作为当前流程的中间状态或输出数据。
            policy.cooldown_seconds = body.cooldown_seconds
        # 根据 body.notify_on_recovery is not None 选择对应业务分支。
        if body.notify_on_recovery is not None:
            # 准备 policy.notify_on_recovery，作为当前流程的中间状态或输出数据。
            policy.notify_on_recovery = body.notify_on_recovery
        # 根据 body.enabled is not None 选择对应业务分支。
        if body.enabled is not None:
            # 准备 policy.enabled，作为当前流程的中间状态或输出数据。
            policy.enabled = body.enabled
        # 根据 body.recipients is not None 选择对应业务分支。
        if body.recipients is not None:
            # 调用 _replace_recipients 完成当前阶段的外部交互或状态处理。
            await _replace_recipients(db, policy=policy, bindings=body.recipients)
        # 准备 policy.updated_by_user_id，作为当前流程的中间状态或输出数据。
        policy.updated_by_user_id = current_user.id
        # 准备 policy.version，作为当前流程的中间状态或输出数据。
        policy.version += 1
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, policy)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, (await _policy_payloads(db, [policy]))[0])
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, ApiBoundaryError(str(exc)))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：软删除指定企业的告警策略。
@router.delete("/policies/{policy_id}")
async def delete_policy(
    policy_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin_or_enterprise_owner),
) -> JSONResponse:
    """软删除指定企业的告警策略。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, enterprise_id)
        # 调用 _policy 获取 policy，供后续业务分支继续处理。
        policy = await _policy(db, policy_id=policy_id, enterprise_id=owner, lock=True)
        # 准备 policy.enabled，作为当前流程的中间状态或输出数据。
        policy.enabled = False
        # 调用 _now 获取 policy.deleted_at，供后续业务分支继续处理。
        policy.deleted_at = _now()
        # 准备 policy.updated_by_user_id，作为当前流程的中间状态或输出数据。
        policy.updated_by_user_id = current_user.id
        # 准备 policy.version，作为当前流程的中间状态或输出数据。
        policy.version += 1
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await db.execute(delete(EnterpriseAlertRecipient).where(EnterpriseAlertRecipient.policy_id == policy.id))
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, {"id": policy.id})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：分页查询当前企业的告警事件，并支持状态过滤。
@router.get("/events")
async def list_events(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    status: str | None = Query(None, pattern="^(open|ack|resolved)$"),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin_or_enterprise_owner),
) -> JSONResponse:
    """分页查询当前企业的告警事件，并支持状态过滤。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [EnterpriseAlertEvent.enterprise_id == owner]
        # 根据 status 选择对应业务分支。
        if status:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(EnterpriseAlertEvent.status == status)
        # 调用 int 获取 total，供后续业务分支继续处理。
        total = int(await db.scalar(select(func.count()).select_from(EnterpriseAlertEvent).where(*conditions)) or 0)
        # 调用 list 获取 events，供后续业务分支继续处理。
        events = list(
            (
                await db.execute(
                    select(EnterpriseAlertEvent)
                    .where(*conditions)
                    .order_by(EnterpriseAlertEvent.last_seen_at.desc(), EnterpriseAlertEvent.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "items": [public_model(event) for event in events],
                "page": page,
                "per_page": per_page,
                "total": total,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：Return only the authenticated enterprise user's in-app alerts.
@router.get("/inbox")
async def list_inbox(
    request: Request,
    unread_only: bool = Query(False),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Return only the authenticated enterprise user's in-app alerts."""

    # 根据 current_user.enterprise_id is None 选择对应业务分支。
    if current_user.enterprise_id is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {"items": [], "page": page, "per_page": per_page, "total": 0, "unread": 0},
        )
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [
        EnterpriseAlertInboxItem.enterprise_id == current_user.enterprise_id,
        EnterpriseAlertInboxItem.recipient_user_id == current_user.id,
    ]
    # 根据 unread_only 选择对应业务分支。
    if unread_only:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(EnterpriseAlertInboxItem.is_read.is_(False))
    # 调用 int 获取 total，供后续业务分支继续处理。
    total = int(await db.scalar(select(func.count()).select_from(EnterpriseAlertInboxItem).where(*conditions)) or 0)
    # 调用 int 获取 unread，供后续业务分支继续处理。
    unread = int(
        await db.scalar(
            select(func.count())
            .select_from(EnterpriseAlertInboxItem)
            .where(
                EnterpriseAlertInboxItem.enterprise_id == current_user.enterprise_id,
                EnterpriseAlertInboxItem.recipient_user_id == current_user.id,
                EnterpriseAlertInboxItem.is_read.is_(False),
            )
        )
        or 0
    )
    # 调用 list 获取 items，供后续业务分支继续处理。
    items = list(
        (
            await db.execute(
                select(EnterpriseAlertInboxItem)
                .where(*conditions)
                .order_by(
                    EnterpriseAlertInboxItem.created_at.desc(),
                    EnterpriseAlertInboxItem.id.desc(),
                )
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response(
        request,
        {
            "items": [public_model(item) for item in items],
            "page": page,
            "per_page": per_page,
            "total": total,
            "unread": unread,
        },
    )


# 业务意图：将当前用户所属企业的指定站内信标记为已读。
@router.post("/inbox/{item_id}/read")
async def mark_inbox_read(
    item_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """将当前用户所属企业的指定站内信标记为已读。"""
    # 根据 current_user.enterprise_id is None 选择对应业务分支。
    if current_user.enterprise_id is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, ApiBoundaryError("alert_inbox_item_not_found", status_code=404))
    # 调用 scalar 获取 item，供后续业务分支继续处理。
    item = await db.scalar(
        select(EnterpriseAlertInboxItem)
        .where(
            EnterpriseAlertInboxItem.id == item_id,
            EnterpriseAlertInboxItem.enterprise_id == current_user.enterprise_id,
            EnterpriseAlertInboxItem.recipient_user_id == current_user.id,
        )
        .with_for_update()
    )
    # 根据 item is None 选择对应业务分支。
    if item is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, ApiBoundaryError("alert_inbox_item_not_found", status_code=404))
    # 根据 not item.is_read 选择对应业务分支。
    if not item.is_read:
        # 准备 item.is_read，作为当前流程的中间状态或输出数据。
        item.is_read = True
        # 调用 _now 获取 item.read_at，供后续业务分支继续处理。
        item.read_at = _now()
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, item)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response(request, public_model(item))


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
