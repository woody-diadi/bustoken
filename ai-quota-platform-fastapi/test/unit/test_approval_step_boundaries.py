"""Exercise approval order validation before persistence and state transitions."""

# Keep production schema/service execution while replacing database side effects with observable ports.
import json

# 装配 SimpleNamespace 依赖，使 test_approval_step_boundaries 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_approval_step_boundaries 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_approval_step_boundaries 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_approval_step_boundaries 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import approvals

# 复用真实实现 app.domains.platform.schemas.approval，避免在本模块复制其规则
from app.domains.platform.schemas.approval import ApprovalRequestCreate, TemplateCreate, TemplateStepCreate

# 复用真实实现 app.domains.platform.services.approval_service，避免在本模块复制其规则
from app.domains.platform.services.approval_service import ApprovalError, ApprovalService

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# 复用真实实现 test.unit.test_be08_approval_matrix，避免在本模块复制其规则
from test.unit.test_be08_approval_matrix import _Session, _user


def _steps(orders: list[Any]) -> list[SimpleNamespace]:
    """Build legacy/in-memory steps without passing through request validation."""
    # A permitted actor can approve every step, so rejection cannot hide behind a permission failure.
    return [
        SimpleNamespace(step_order=order, approver_type="role", approver_value="enterprise_owner") for order in orders
    ]


def _payload(orders: list[int]) -> dict[str, Any]:
    """Return a template request whose only varying input is the step sequence."""
    # Explicit false prevents duplicate orders from being interpreted as a request for parallel approval.
    return {
        "name": "Step boundary",
        "code": "step-boundary",
        "biz_type": "quota_change",
        "steps": [dict(vars(step), is_parallel=False) for step in _steps(orders)],
    }


# Missing, duplicate, gapped and nonpositive sequences must never become persisted templates.
@pytest.mark.parametrize("orders", [[1, 1], [2], [1, 3], [], [0], [1, 2, 2]])
def test_schema_rejects_invalid_step_sequences(orders: list[int]) -> None:
    """Validate the collection as well as the individual positive step numbers."""
    # All samples must fail before a service or database is involved.
    with pytest.raises(ValidationError):
        # 调用 TemplateCreate.model_validate 完成 test_schema_rejects_invalid_step_sequences 此阶段的边界操作
        TemplateCreate.model_validate(_payload(orders))


# Array order may differ from step order; the sequence itself must contain exactly 1 through N.
@pytest.mark.parametrize("orders", [[1], [1, 2], [3, 1, 2]])
def test_schema_accepts_complete_sequences_without_renumbering(orders: list[int]) -> None:
    """Keep caller-assigned actor/order associations intact."""
    # Validation does not silently rewrite the meaning of a submitted step.
    body = TemplateCreate.model_validate(_payload(orders))
    # 核对 orders、step.step_order、body.steps 满足 schema_accepts_complete_sequences_without_renumbering 的预期契约
    assert [step.step_order for step in body.steps] == orders


# Service callers can bypass Pydantic; the write boundary must still reject an invalid sequence.
@pytest.mark.parametrize("orders", [[1, 1], [2], [1, 3], []])
async def test_service_rejects_invalid_templates_before_writes(orders: list[int]) -> None:
    """Protect direct service use as well as HTTP clients."""
    # Construct deliberately unvalidated models to exercise the service's own guard.
    body = TemplateCreate.model_construct(
        **{
            **_payload(orders),
            "steps": [TemplateStepCreate.model_construct(**step) for step in _payload(orders)["steps"]],
        }
    )
    # 为 service_rejects_invalid_templates_before_writes 准备 db 场景数据
    db = _Session()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 service_rejects_invalid_templates_before_writes 通过
    with pytest.raises(ApprovalError, match="APPROVAL_STEPS_INVALID"):
        # 等待 ApprovalService.create_template 完成 test_service_rejects_invalid_templates_before_writes 此阶段的边界操作
        await ApprovalService.create_template(db, owner=_user(), body=body)
    # 核对 db.added 满足 service_rejects_invalid_templates_before_writes 的预期契约
    assert db.added == []
    # 核对 service_rejects_invalid_templates_before_writes 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_not_awaited()


# Legacy templates may predate both the request validator and the database uniqueness constraint.
@pytest.mark.parametrize("orders", [[1, 1], [2], [1, 3], []])
async def test_invalid_legacy_template_cannot_create_request(orders: list[int]) -> None:
    """Reject new applications against malformed stored workflows."""
    # A matching template lookup succeeds, leaving its step structure as the only reason to reject.
    template = SimpleNamespace(id=3, enterprise_id=7, steps=_steps(orders))
    # 为 invalid_legacy_template_cannot_create_request 准备 db 场景数据
    db = _Session(scalars=[_user(), template])
    # 为 invalid_legacy_template_cannot_create_request 准备 body 场景数据
    body = ApprovalRequestCreate(template_code="step-boundary", biz_type="quota_change", title="Apply")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_legacy_template_cannot_create_request 通过
    with pytest.raises(ApprovalError, match="APPROVAL_STEPS_INVALID"):
        # 等待 ApprovalService.create_request 完成 test_invalid_legacy_template_cannot_create_request 此阶段的边界操作
        await ApprovalService.create_request(db, applicant=_user(), body=body)
    # 核对 db.added 满足 invalid_legacy_template_cannot_create_request 的预期契约
    assert db.added == []
    # 核对 invalid_legacy_template_cannot_create_request 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_not_awaited()


# Both decisions write approval records, so both must validate the legacy template first.
@pytest.mark.parametrize("action", ["approved", "rejected"])
@pytest.mark.parametrize("orders", [[1, 1], [2], [1, 3], [], [None], [True]])
async def test_invalid_pending_workflow_has_no_side_effects(orders: list[Any], action: str) -> None:
    """Leave malformed pending applications unchanged rather than skipping approvers."""
    # The request starts at step one, matching production request initialization.
    request = SimpleNamespace(
        id=7,
        enterprise_id=7,
        biz_type="quota_change",
        biz_detail={},
        status="pending",
        current_step=1,
        completed_at=None,
        template=SimpleNamespace(steps=_steps(orders)),
    )
    # 为 invalid_pending_workflow_has_no_side_effects 准备 db 场景数据
    db = _Session(scalars=[request])
    with pytest.raises(ApprovalError, match="APPROVAL_STEPS_INVALID"):
        await ApprovalService.act(
            db,
            request=request,
            approver=_user(),
            action=action,
            comment="reviewed",
            operator_ip=None,
            operator_ua=None,
            expected_step=1,
            expected_version=1,
            decision_id="decision-0001",
        )
    # 核对 request.status、request.current_step、request.completed_at 满足 invalid_pending_workflow_has_no_side_effects 的预期契约
    assert (request.status, request.current_step, request.completed_at) == ("pending", 1, None)
    # 核对 db.added 满足 invalid_pending_workflow_has_no_side_effects 的预期契约
    assert db.added == []
    # 核对 invalid_pending_workflow_has_no_side_effects 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_not_awaited()


async def test_valid_steps_advance_in_order_and_repeated_final_decision_fails(monkeypatch) -> None:
    request = SimpleNamespace(
        id=7,
        enterprise_id=7,
        applicant_id=11,
        biz_type="quota_change",
        biz_detail={},
        status="pending",
        current_step=1,
        completed_at=None,
        template=SimpleNamespace(steps=_steps([1, 3, 2])),
    )
    db = _Session(scalars=[request, _user(), 7] * 3 + [_user("finance_admin", user_id=11), request])
    execute = AsyncMock()
    monkeypatch.setattr("app.domains.platform.services.approval_service._execute_business_action", execute)

    async def act(n):
        return await ApprovalService.act(
            db,
            request=request,
            approver=_user(),
            action="approved",
            comment=None,
            operator_ip=None,
            operator_ua=None,
            expected_step=n,
            expected_version=n,
            decision_id=f"decision-{n:04d}",
        )

    for current, expected in [(1, ("pending", 2)), (2, ("pending", 3)), (3, ("approved", 3))]:
        assert request.current_step == current
        await act(current)
        assert (request.status, request.current_step) == expected
    assert [record.step_order for record in db.added] == [1, 2, 3]
    with pytest.raises(ApprovalError, match="已变更"):
        await act(4)
    assert len(db.added) == 3
    execute.assert_awaited_once()


@pytest.mark.parametrize("orders", [[1, 1], [2], []])
async def test_applicant_can_cancel_invalid_pending_workflow(orders: list[int]) -> None:
    """Retain the applicant's escape path for historical malformed requests."""
    # An authorized applicant cancels without generating an approval or executing business actions.
    request = SimpleNamespace(
        id=7,
        applicant_id=9,
        biz_detail={},
        biz_type="quota_change",
        status="pending",
        current_step=1,
        template=SimpleNamespace(steps=_steps(orders)),
    )
    # 为 applicant_can_cancel_invalid_pending_workflow 准备 db 场景数据
    db = _Session(scalars=[request])
    await ApprovalService.cancel(db, request=request, user=_user())
    # 核对 request.status 满足 applicant_can_cancel_invalid_pending_workflow 的预期契约
    assert request.status == "cancelled"
    # 核对 db.added 满足 applicant_can_cancel_invalid_pending_workflow 的预期契约
    assert db.added == []
    # 核对 applicant_can_cancel_invalid_pending_workflow 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_awaited_once()


# The actual FastAPI validation path must render a readable localized error rather than a bare key or 500.
@pytest.mark.parametrize("language", ["zh-CN", "en"])
async def test_invalid_order_http_error_is_localized(language: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject invalid order collections before the route invokes template persistence."""
    # Reuse authentication dependencies but isolate the database and all template writes.
    app = FastAPI()
    # 调用 app.add_middleware 完成 test_invalid_order_http_error_is_localized 此阶段的边界操作
    app.add_middleware(LanguageMiddleware)
    # 调用 app.include_router 完成 test_invalid_order_http_error_is_localized 此阶段的边界操作
    app.include_router(approvals.router)
    # 为 invalid_order_http_error_is_localized 准备 app.dependency_overrides[approvals.require_admin_or_en… 场景数据
    app.dependency_overrides[approvals.require_admin_or_enterprise_owner] = _user
    # 为 invalid_order_http_error_is_localized 准备 app.dependency_overrides[approvals.get_db] 场景数据
    app.dependency_overrides[approvals.get_db] = _Session
    # 为 invalid_order_http_error_is_localized 准备 create 场景数据
    create = AsyncMock()
    # 为 invalid_order_http_error_is_localized 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(ApprovalService, "create_template", create)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://approval.invalid") as client:
        # 保留 response 的实际执行结果，供 invalid_order_http_error_is_localized 核对行为
        response = await client.post(
            "/api/v1/approval/templates", json=_payload([1, 1]), headers={"Accept-Language": language}
        )
    # 核对 response.status_code 满足 invalid_order_http_error_is_localized 的预期契约
    assert response.status_code == 422
    # 为 invalid_order_http_error_is_localized 准备 detail 场景数据
    detail = response.json()["detail"][0]
    # 核对 detail 满足 invalid_order_http_error_is_localized 的预期契约
    assert detail["loc"] == ["body", "steps"]
    # 核对 detail 满足 invalid_order_http_error_is_localized 的预期契约
    assert detail["type"] == "approval_steps_invalid"
    # 核对 detail、get_message、language 满足 invalid_order_http_error_is_localized 的预期契约
    assert detail["msg"] == get_message("APPROVAL_STEPS_INVALID", lang=language)
    # 核对 json.dumps、detail 满足 invalid_order_http_error_is_localized 的预期契约
    assert "APPROVAL_STEPS_INVALID" not in json.dumps(detail)
    # 核对 invalid_order_http_error_is_localized 的调用或失败契约，防止仅返回成功而漏验副作用
    create.assert_not_awaited()
