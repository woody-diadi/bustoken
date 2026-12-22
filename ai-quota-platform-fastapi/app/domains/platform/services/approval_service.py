"""Application service for enterprise-aware approval workflows.

企业感知的审批工作流服务。
本模块实现模板范围校验、审批状态机，以及终审通过后的业务落地。
调用方：app.domains.platform.api.approvals 的模板/申请/待办接口。
员工发放、部门补额和项目拨款使用固定的授权规则，企业入账和成本发布使用可配置的串行模板。
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessError
from app.domains.costing.models import ProviderAccountCostVersion
from app.domains.costing.version_mutations import publish_cost_version_draft
from app.domains.governance.contracts import (
    OperationReasonScene,
    QuotaTransactionActorType,
    QuotaTransactionEventCode,
)
from app.domains.governance.ledger import QuotaLedgerService
from app.domains.governance.models import QuotaAccount, QuotaBalanceProjection
from app.domains.governance.operation_reason_service import OperationReasonService
from app.domains.governance.repository import SqlAlchemyGovernanceRepository
from app.domains.platform.approval_steps import valid_approval_step_orders
from app.domains.platform.models.approval_record import ApprovalRecord
from app.domains.platform.models.approval_request import ApprovalRequest
from app.domains.platform.models.approval_template import ApprovalTemplate, ApprovalTemplateStep
from app.domains.platform.models.user import User
from app.domains.platform.schemas.approval import TemplateUpdate
from app.domains.platform.services.approval_policy import (
    BUILTINS,
    CONFIGURABLE,
    DEPARTMENT,
    EMPLOYEE,
    FINANCE_ROLES,
    PROJECT,
    RESERVED_PREFIX,
    ApprovalError,
    approval_scope,
    can_submit,
    decision_scope,
    public_request,
    save_state,
    workflow_state,
)
from app.domains.platform.services.approval_quota import (
    CLIENT_TYPES,
    employee_detail,
    employee_targets,
    execute_allocation,
    funding_details,
    positive_id,
)
from app.domains.platform.services.approval_quota import (
    amount as quota_amount,
)
from app.utils.time_utils import utc_naive_now as _now


async def _execute_quota_change(db: AsyncSession, request: ApprovalRequest, *, approver_id: int) -> None:
    """终审通过后给企业额度账户入账。

    从 biz_detail 读取 quota_account_id 与 amount_quota_eq，锁定企业 active 账户后
    调用 QuotaLedgerService.post_transaction。幂等键为 approval:quota-change:{request.id}，
    避免重复审批或重放导致重复入账。
    """
    detail = request.biz_detail or {}
    account_id = detail.get("quota_account_id")
    amount_value = detail.get("amount_quota_eq")
    if not isinstance(account_id, int) or isinstance(account_id, bool) or account_id <= 0:
        raise ApprovalError("quota_change 缺少有效的 quota_account_id")
    amount = quota_amount(amount_value)
    if request.enterprise_id is None:
        raise ApprovalError("quota_change 必须属于企业")
    account = await db.scalar(
        select(QuotaAccount)
        .where(
            QuotaAccount.id == account_id,
            QuotaAccount.enterprise_id == request.enterprise_id,
            QuotaAccount.scope_type == "enterprise",
            QuotaAccount.status == "active",
        )
        .with_for_update()
    )
    if account is None:
        raise ApprovalError("目标企业额度账户不存在、已停用或不属于当前企业")
    repository = SqlAlchemyGovernanceRepository(db)
    reason_code = detail.get("operation_reason_code")
    if not isinstance(reason_code, str) or not reason_code.strip():
        options = await repository.operation_reason_options(
            request.enterprise_id,
            OperationReasonScene.QUOTA_ADJUSTMENT_CREDIT,
        )
        default_reason = next((item for item in options if item.is_default), None)
        if default_reason is None:
            raise ApprovalError("quota_adjustment_credit 场景缺少默认操作原因")
        reason_code = default_reason.code
    note = detail.get("note") or request.title or "approved quota change"
    operation_reason = await OperationReasonService(repository).resolve_active_reason(
        request.enterprise_id,
        OperationReasonScene.QUOTA_ADJUSTMENT_CREDIT,
        reason_code,
        str(note),
    )
    await QuotaLedgerService(repository).post_transaction(
        enterprise_id=request.enterprise_id,
        transaction_type="manual_credit",
        event_code=QuotaTransactionEventCode.APPROVED_MANUAL_CREDIT,
        target_quota_account_id=account.id,
        quota_eq_amount=amount,
        idempotency_key=f"approval:quota-change:{request.id}",
        operator_user_id=request.applicant_id,
        actor_type=QuotaTransactionActorType.APPROVAL,
        operation_reason=operation_reason,
        note=operation_reason.note,
        approved_by_user_id=approver_id,
        approved_at=_now(),
    )


async def _cost_draft(db: AsyncSession, owner: int, detail: dict) -> ProviderAccountCostVersion:
    version_id = positive_id(detail.get("cost_version_id"), "cost_version_id")
    account_id = positive_id(detail.get("provider_account_id"), "provider_account_id")
    version = await db.scalar(
        select(ProviderAccountCostVersion).where(
            ProviderAccountCostVersion.enterprise_id == owner,
            ProviderAccountCostVersion.id == version_id,
            ProviderAccountCostVersion.provider_account_id == account_id,
            ProviderAccountCostVersion.status == "draft",
        )
    )
    if version is None:
        raise ApprovalError("请选择当前企业、当前供应商账号下的草稿成本版本", 409)
    return version


async def _execute_cost_version_publish(db: AsyncSession, request: ApprovalRequest, *, approver_id: int) -> None:
    if not request.enterprise_id:
        raise ApprovalError("成本发布须指定企业")
    detail = request.biz_detail or {}
    version = await _cost_draft(db, request.enterprise_id, detail)
    await publish_cost_version_draft(
        db,
        version=version,
        account_id=detail["provider_account_id"],
        approved_by_user_id=approver_id,
        supersede_active=detail.get("supersede_active") is True,
        expected_version=positive_id(detail.get("cost_revision"), "cost_revision"),
    )


_BUSINESS_HANDLERS = {
    "quota_change": _execute_quota_change,
    "cost_version_publish": _execute_cost_version_publish,
}


async def _execute_business_action(db: AsyncSession, request: ApprovalRequest, *, approver_id: int) -> None:
    handler = _BUSINESS_HANDLERS.get(request.biz_type)
    if handler is None:
        raise ApprovalError("不支持的审批业务类型，请撤回并重新发起")
    await handler(db, request, approver_id=approver_id)


async def _actor(db: AsyncSession, user_id: int, owner: int | None) -> User:
    actor = await db.scalar(
        select(User)
        .where(
            User.id == user_id,
            User.enterprise_id == owner,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if actor is None:
        raise ApprovalError("用户已停用或所属企业已变更", 403)
    return actor


async def _lock(db: AsyncSession, request_id: int) -> ApprovalRequest:
    locked = await db.scalar(
        select(ApprovalRequest)
        .where(ApprovalRequest.id == request_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not locked:
        raise ApprovalError("审批请求不存在", 404)
    return locked


async def _lock_family(db: AsyncSession, request: ApprovalRequest) -> tuple[ApprovalRequest, ApprovalRequest | None]:
    # Every paired transition locks the employee request first, even on cancellation.
    parent = None
    if request.biz_type in {DEPARTMENT, PROJECT}:
        parent = await _lock(
            db, positive_id((request.biz_detail or {}).get("original_request_id"), "original_request_id")
        )
        if parent.enterprise_id != request.enterprise_id or parent.biz_type != EMPLOYEE:
            raise ApprovalError("关联的员工申请不属于该企业", 409)
    return await _lock(db, request.id), parent


async def _builtin(db: AsyncSession, kind: str) -> ApprovalTemplate:
    """Provision an immutable, reserved system template once under the unique code."""
    name, mode, value = BUILTINS[kind]
    code = RESERVED_PREFIX + kind
    stmt = insert(ApprovalTemplate).values(
        code=code, name=name, biz_type=kind, scope_type="system", is_active=True, is_admin_only=True, enterprise_id=None
    )
    await db.execute(stmt.on_duplicate_key_update(code=ApprovalTemplate.code))
    template = await db.scalar(
        select(ApprovalTemplate)
        .where(ApprovalTemplate.code == code)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        not template
        or template.biz_type != kind
        or template.scope_type != "system"
        or template.enterprise_id is not None
        or not template.is_admin_only
        or not template.is_active
        or template.deleted_at is not None
    ):
        raise ApprovalError("内置审批模板不可用", 409)
    steps = (
        await db.scalars(
            select(ApprovalTemplateStep).where(ApprovalTemplateStep.template_id == template.id).with_for_update()
        )
    ).all()
    if not steps:
        template.steps = [ApprovalTemplateStep(step_order=1, approver_type=mode, approver_value=value)]
        await db.flush()
    elif len(steps) != 1 or (steps[0].step_order, steps[0].approver_type, steps[0].approver_value) != (1, mode, value):
        raise ApprovalError("内置审批步骤异常", 409)
    return template


async def _validate_steps(db, steps, owner: int | None) -> None:
    if not valid_approval_step_orders(step.step_order for step in steps):
        raise ApprovalError("APPROVAL_STEPS_INVALID")
    for step in steps:
        if step.is_parallel:
            raise ApprovalError("当前仅支持串行审批")
        if step.approver_type == "role" and step.approver_value in FINANCE_ROLES:
            continue
        if step.approver_type == "user" and owner and step.approver_value.isascii() and step.approver_value.isdigit():
            identifier = int(step.approver_value)
            if str(identifier) == step.approver_value and 0 < identifier < 2**31:
                user = await _actor(db, identifier, owner)
                if user.role in FINANCE_ROLES:
                    continue
        raise ApprovalError("企业级事项只能由本企业的企业主或财务审批，个人请填写用户 ID")


async def _configured_detail(db, applicant, kind: str, raw: dict) -> dict:
    owner = applicant.enterprise_id
    if kind == "quota_change":
        account = positive_id(raw.get("quota_account_id"), "quota_account_id")
        if not await db.scalar(
            select(QuotaAccount.id).where(
                QuotaAccount.id == account,
                QuotaAccount.enterprise_id == owner,
                QuotaAccount.scope_type == "enterprise",
                QuotaAccount.status == "active",
            )
        ):
            raise ApprovalError("请选择本企业有效的总额度账户")
        detail = {"quota_account_id": account, "amount_quota_eq": format(quota_amount(raw.get("amount_quota_eq")), "f")}
        for field, limit in (("operation_reason_code", 64), ("note", 512)):
            if field in raw:
                if not isinstance(raw[field], str) or len(raw[field]) > limit:
                    raise ApprovalError("操作原因或说明格式不正确")
                detail[field] = raw[field].strip()
        return detail
    if kind == "cost_version_publish":
        draft = await _cost_draft(db, owner, raw)
        replace = raw.get("supersede_active", False)
        if type(replace) is not bool:
            raise ApprovalError("替换当前版本必须为布尔值")
        return {
            "provider_account_id": draft.provider_account_id,
            "cost_version_id": draft.id,
            "supersede_active": replace,
            "cost_revision": draft.version,
            "effective_from": draft.effective_from.isoformat() + "Z",
            "effective_to": draft.effective_to.isoformat() + "Z" if draft.effective_to is not None else None,
            "cost_mode": draft.cost_mode,
            "settlement_currency": draft.settlement_currency,
        }
    raise ApprovalError("不支持的审批业务类型")


def _resolve_funding(original: ApprovalRequest | None, child: ApprovalRequest) -> None:
    if original is None:
        return
    state = workflow_state(original)
    if original.status != "pending" or state.get("funding_request_id") != child.id:
        raise ApprovalError("原单已结束或已关联其他补额申请", 409)
    state["funding_status"] = child.status
    save_state(original, state)


async def _finish(db: AsyncSession, request: ApprovalRequest) -> ApprovalRequest:
    await db.commit()
    await db.refresh(request)
    return request


class ApprovalService:
    """Serial approval and atomic fulfillment in the same database transaction."""

    @staticmethod
    async def create_template(db: AsyncSession, *, owner, body) -> ApprovalTemplate:
        """创建审批模板。

        调用方：POST /templates。
        admin 可建 system 或 enterprise 模板；企业主只能建本企业 enterprise 模板。
        模板编码全局唯一。

        Raises:
            ApprovalError: 编码重复、范围与企业绑定不合法。
        """
        if not valid_approval_step_orders(step.step_order for step in body.steps):
            raise ApprovalError("APPROVAL_STEPS_INVALID")
        if body.biz_type not in CONFIGURABLE or body.code.lower().startswith(RESERVED_PREFIX):
            raise ApprovalError("不支持的审批业务类型或保留模板编码")
        duplicate = await db.scalar(select(ApprovalTemplate.id).where(ApprovalTemplate.code == body.code))
        if duplicate:
            raise ApprovalError("模板编码已存在")

        requested_scope = body.scope_type
        requested_enterprise_id = body.enterprise_id
        if owner.is_admin():
            requested_scope = requested_scope or ("enterprise" if requested_enterprise_id is not None else "system")
            if requested_scope == "system" and requested_enterprise_id is not None:
                raise ApprovalError("系统级审批模板不能绑定企业")
            if requested_scope == "enterprise" and requested_enterprise_id is None:
                raise ApprovalError("企业级审批模板必须绑定企业")
            enterprise_id = requested_enterprise_id
        else:
            requested_scope = requested_scope or "enterprise"
            owner_enterprise_id = getattr(owner, "enterprise_id", None)
            if owner_enterprise_id is None:
                raise ApprovalError("企业主未绑定企业")
            if requested_scope != "enterprise":
                raise ApprovalError("企业主只能创建企业级审批模板")
            if requested_enterprise_id not in (None, owner_enterprise_id):
                raise ApprovalError("审批模板只能绑定当前企业")
            enterprise_id = owner_enterprise_id

        await _validate_steps(db, body.steps, enterprise_id)
        template = ApprovalTemplate(
            name=body.name,
            code=body.code,
            description=body.description,
            biz_type=body.biz_type,
            scope_type=requested_scope,
            enterprise_id=enterprise_id,
            is_active=True,
        )
        template.steps = [ApprovalTemplateStep(**step.model_dump()) for step in body.steps]
        db.add(template)
        await db.commit()
        await db.refresh(template)
        return template

    @staticmethod
    async def update_template(db: AsyncSession, template: ApprovalTemplate, values: dict) -> None:
        """按传入字段更新模板并提交。

        调用方：PUT /templates/{id}、启停开关与工作流开关。
        """
        try:
            patch = TemplateUpdate.model_validate(values).model_dump(exclude_unset=True)
        except ValidationError:
            raise BusinessError("COMMON_VALIDATION_ERROR", 422) from None
        for key, value in patch.items():
            setattr(template, key, value)
        await db.commit()
        await db.refresh(template)

    @staticmethod
    async def delete_template(db: AsyncSession, template: ApprovalTemplate) -> None:
        """软删除模板：写 deleted_at 并停用，保留历史申请仍能读到模板。

        调用方：DELETE /templates/{id}。
        """
        template.deleted_at = _now()
        template.is_active = False
        await db.commit()

    @staticmethod
    async def catalog(db: AsyncSession, user: User) -> dict[str, Any]:
        options = []
        if can_submit(user, EMPLOYEE):
            options.append(
                {
                    "biz_type": EMPLOYEE,
                    "template_code": RESERVED_PREFIX + EMPLOYEE,
                    "name": BUILTINS[EMPLOYEE][0],
                    "required_fields": ["source_quota_account_id", "amount_quota_eq"],
                    "new_key_fields": ["key_name", "allowed_client_types"],
                    "targets": await employee_targets(db, user),
                    "client_types": CLIENT_TYPES,
                }
            )
        kinds = [kind for kind in CONFIGURABLE if can_submit(user, kind)]
        if kinds:
            templates = (
                await db.scalars(
                    select(ApprovalTemplate)
                    .where(
                        ApprovalTemplate.biz_type.in_(kinds),
                        ApprovalTemplate.is_active.is_(True),
                        ApprovalTemplate.deleted_at.is_(None),
                        ApprovalTemplate.is_admin_only.is_(False),
                        or_(
                            ApprovalTemplate.scope_type == "system",
                            and_(
                                ApprovalTemplate.scope_type == "enterprise",
                                ApprovalTemplate.enterprise_id == user.enterprise_id,
                            ),
                        ),
                    )
                    .order_by(ApprovalTemplate.id)
                )
            ).all()
            options.extend(
                {
                    "biz_type": template.biz_type,
                    "template_code": template.code,
                    "name": template.name,
                    "required_fields": CONFIGURABLE[template.biz_type],
                }
                for template in templates
                if all(step.approver_type != "user" or step.approver_value != str(user.id) for step in template.steps)
            )
        return {
            "options": options,
            "template_types": list(CONFIGURABLE) if user.is_admin() or user.is_enterprise_owner() else [],
            "approver_roles": sorted(FINANCE_ROLES),
        }

    @staticmethod
    async def create_request(db: AsyncSession, *, applicant, body) -> ApprovalRequest:
        owner = applicant.enterprise_id
        if not owner:
            raise ApprovalError("审批申请必须绑定企业")
        applicant = await _actor(db, applicant.id, owner)
        kind = body.biz_type
        template: ApprovalTemplate | None
        raw = body.biz_detail or {}
        if kind not in CONFIGURABLE and kind != EMPLOYEE:
            raise ApprovalError("不支持的审批业务类型，请使用对应业务入口")
        if not can_submit(applicant, kind):
            raise ApprovalError("没有发起此类型申请的权限", 403)
        if not body.title.strip():
            raise ApprovalError("请填写申请标题")
        if kind == EMPLOYEE:
            if body.template_code != RESERVED_PREFIX + kind:
                raise ApprovalError("请选择员工额度申请入口")
            detail = await employee_detail(db, applicant, raw)
            template = await _builtin(db, kind)
        else:
            template = await db.scalar(
                select(ApprovalTemplate)
                .where(
                    ApprovalTemplate.code == body.template_code,
                    ApprovalTemplate.biz_type == kind,
                    ApprovalTemplate.is_admin_only.is_(False),
                    ApprovalTemplate.is_active.is_(True),
                    ApprovalTemplate.deleted_at.is_(None),
                    or_(
                        ApprovalTemplate.scope_type == "system",
                        and_(ApprovalTemplate.scope_type == "enterprise", ApprovalTemplate.enterprise_id == owner),
                    ),
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if not template:
                raise ApprovalError("审批模板不存在或未启用")
            await _validate_steps(db, template.steps, template.enterprise_id)
            if any(
                step.approver_type == "user" and step.approver_value == str(applicant.id) for step in template.steps
            ):
                raise ApprovalError("申请人不能审批自己的申请，请使用其他审批模板")
            detail = await _configured_detail(db, applicant, kind, raw)
        request = ApprovalRequest(
            template_id=template.id,
            applicant_id=applicant.id,
            title=body.title.strip(),
            description=body.description,
            biz_type=kind,
            biz_detail={**detail, "_workflow": {"version": 1}},
            enterprise_id=owner,
            status="pending",
            current_step=1,
            template=template,
            applicant=applicant,
        )
        db.add(request)
        return await _finish(db, request)

    @staticmethod
    async def fund(db: AsyncSession, *, request: ApprovalRequest, user, expected_version: int) -> ApprovalRequest:
        original = await _lock(db, request.id)
        manager = await _actor(db, user.id, original.enterprise_id)
        state = workflow_state(original)
        if state.get("funding_status") == "pending" or expected_version != state.get("version", 1):
            raise ApprovalError("补额状态已变更，请刷新原单", 409)
        kind, detail = await funding_details(db, original, manager)
        template = await _builtin(db, kind)
        child = ApprovalRequest(
            template_id=template.id,
            applicant_id=manager.id,
            title=f"{template.name} · #{original.id}",
            biz_type=kind,
            biz_detail={**detail, "_workflow": {"version": 1}},
            enterprise_id=manager.enterprise_id,
            status="pending",
            current_step=1,
            template=template,
            applicant=manager,
        )
        db.add(child)
        await db.flush()
        state.update(funding_status="pending", funding_request_id=child.id)
        save_state(original, state)
        return await _finish(db, child)

    @staticmethod
    async def act(
        db: AsyncSession,
        *,
        request: ApprovalRequest,
        approver,
        action: str,
        expected_step: int,
        expected_version: int,
        decision_id: str,
        comment: str | None,
        operator_ip: str | None,
        operator_ua: str | None,
    ) -> ApprovalRequest:
        request, original = await _lock_family(db, request)
        state = workflow_state(request)
        decisions = dict(state.get("decisions", {}))
        comment = (comment or "").strip()
        fingerprint = {
            "actor": approver.id,
            "action": action,
            "comment": comment,
            "step": expected_step,
            "version": expected_version,
        }
        previous = decisions.get(decision_id)
        if previous is not None:
            if previous.get("input") != fingerprint:
                raise ApprovalError("本次决定标识已用于其他审批操作", 409)
            return request
        if action not in {"approved", "rejected"} or (action == "rejected" and not comment):
            raise ApprovalError("驳回时须填写原因")
        if (
            request.status != "pending"
            or request.current_step != expected_step
            or state.get("version", 1) != expected_version
        ):
            raise ApprovalError("申请步骤或版本已变更，请刷新后重新确认", 409)
        steps = request.template.steps
        if not valid_approval_step_orders(item.step_order for item in steps):
            raise ApprovalError("APPROVAL_STEPS_INVALID")
        if request.biz_type not in CONFIGURABLE and request.biz_type not in BUILTINS:
            raise ApprovalError("请撤回此申请并从对应业务入口重新发起")
        approver = await _actor(db, approver.id, request.enterprise_id)
        step = next((item for item in steps if item.step_order == request.current_step), None)
        if not step or not await db.scalar(
            select(ApprovalRequest.id)
            .where(ApprovalRequest.id == request.id, decision_scope(approver))
            .with_for_update()
        ):
            raise ApprovalError("当前用户不是本步骤审批人", 403)
        if request.biz_type == EMPLOYEE and state.get("funding_status") == "pending":
            raise ApprovalError("补额申请待处理，请先等待结果或撤回补额单", 409)
        if action == "rejected":
            request.status = "rejected"
            request.completed_at = _now()
        elif request.current_step < len(steps):
            request.current_step += 1
        else:
            if request.biz_type in BUILTINS:
                await execute_allocation(db, request, approver, original)
            else:
                applicant = await _actor(db, request.applicant_id, request.enterprise_id)
                if not can_submit(applicant, request.biz_type):
                    raise ApprovalError("申请人已无该业务权限，请撤回并重新发起", 409)
                await _execute_business_action(db, request, approver_id=approver.id)
            request.status = "approved"
            request.completed_at = _now()
        db.add(
            ApprovalRecord(
                request_id=request.id,
                step_order=step.step_order,
                approver_id=approver.id,
                action=action,
                comment=comment,
                operator_ip=operator_ip,
                operator_ua=(operator_ua or "")[:256],
            )
        )
        decisions[decision_id] = {
            "input": fingerprint,
            "authority": {
                "actor_id": approver.id,
                "role": approver.role,
                "department_id": approver.department_id,
                "approver_type": step.approver_type,
                "approver_value": step.approver_value,
                "step": step.step_order,
            },
            "result": {"status": request.status, "current_step": request.current_step, "version": expected_version + 1},
        }
        state["decisions"] = decisions
        save_state(request, state)
        _resolve_funding(original, request)
        return await _finish(db, request)

    @staticmethod
    async def cancel(db: AsyncSession, *, request: ApprovalRequest, user) -> ApprovalRequest:
        request, original = await _lock_family(db, request)
        if request.applicant_id != user.id and not user.is_admin():
            raise ApprovalError("只能取消自己的申请", 403)
        if request.status != "pending":
            raise ApprovalError("审批请求已结束", 409)
        state = workflow_state(request)
        if request.biz_type == EMPLOYEE and state.get("funding_status") == "pending":
            child = await _lock(db, state["funding_request_id"])
            if (child.biz_detail or {}).get("original_request_id") != request.id or child.status != "pending":
                raise ApprovalError("补额单状态已变更，请刷新原单", 409)
            child.status = "cancelled"
            child.completed_at = _now()
            save_state(child, workflow_state(child))
            state["funding_status"] = "cancelled"
        request.status = "cancelled"
        request.completed_at = _now()
        save_state(request, state)
        _resolve_funding(original, request)
        return await _finish(db, request)

    @staticmethod
    async def pending_tasks(
        db: AsyncSession,
        *,
        user,
        page: int,
        per_page: int,
        keyword: str = "",
        view: str = "pending",
        status: str | None = None,
    ) -> dict:
        if view == "pending" and (not user.enterprise_id or user.is_admin()):
            return {"data": [], "total": 0}
        conditions = [approval_scope(user, view)]
        if status:
            conditions.append(ApprovalRequest.status == status)
        if keyword.strip():
            pattern = f"%{keyword.strip()}%"
            conditions.append(
                or_(
                    ApprovalRequest.title.ilike(pattern),
                    ApprovalRequest.description.ilike(pattern),
                    ApprovalRequest.biz_type.ilike(pattern),
                )
            )
        total = await db.scalar(select(func.count(ApprovalRequest.id)).where(*conditions))
        rows = (
            (
                await db.scalars(
                    select(ApprovalRequest)
                    .where(*conditions)
                    .order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .unique()
            .all()
        )
        output = [public_request(row, user) for row in rows]
        if view == "pending" and user.role == "department_admin":
            employee_rows = [row for row in output if row["biz_type"] == EMPLOYEE]
            sources = {row["biz_detail"]["source_quota_account_id"] for row in employee_rows}
            if sources:
                balances = {
                    account: balance
                    for account, balance in (
                        (
                            await db.execute(
                                select(
                                    QuotaBalanceProjection.quota_account_id,
                                    QuotaBalanceProjection.available_quota_eq,
                                ).where(
                                    QuotaBalanceProjection.enterprise_id == user.enterprise_id,
                                    QuotaBalanceProjection.quota_account_id.in_(sources),
                                )
                            )
                        ).all()
                    )
                }
                for row in employee_rows:
                    detail = row["biz_detail"]
                    missing = quota_amount(detail["amount_quota_eq"]) - balances.get(
                        detail["source_quota_account_id"], 0
                    )
                    row["funding_needed"] = format(missing, "f") if missing > 0 else None
        return {"data": output, "total": total or 0}
