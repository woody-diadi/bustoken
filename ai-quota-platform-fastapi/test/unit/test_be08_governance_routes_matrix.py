"""覆盖测试模块 test be08 governance routes matrix 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_governance_routes_matrix 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 Decimal 依赖，使 test_be08_governance_routes_matrix 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_be08_governance_routes_matrix 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_governance_routes_matrix 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_governance_routes_matrix 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_be08_governance_routes_matrix 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import api

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError, OperationReasonScene, ResolvedOperationReason

# 复用真实实现 app.domains.governance.schemas，避免在本模块复制其规则
from app.domains.governance.schemas import (
    ProjectCloseRequest,
    ProjectDepartmentAllocationRequest,
    ProjectQuotaAdjustmentRequest,
    ProjectQuotaAllocationRequest,
    QuotaAdjustmentRequest,
    QuotaAllocationRequest,
    QuotaGrantRequest,
    QuotaReclaimRequest,
)

# 复用真实实现 test.support.asgi_middleware，避免在本模块复制其规则
from test.support.asgi_middleware import dispatch

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import payload, request, user


# 业务意图：为测试场景构造 方法 idempotent_request 所需的输入、状态或替身。
def idempotent_request() -> Request:
    """为测试场景构造 方法 idempotent_request 所需的输入、状态或替身。"""
    # 调用 Request 获取 value，供后续业务分支继续处理。
    value = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/",
            "headers": [(b"idempotency-key", b"route-matrix")],
        }
    )
    # 准备 value.state.trace_id，作为当前流程的中间状态或输出数据。
    value.state.trace_id = "be08-route-matrix"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, values=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.values，供后续业务分支继续处理。
        self.values = list(values)

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.values


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, scalars=(), rows=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.scalars，供后续业务分支继续处理。
        self.scalars = list(scalars)
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)
        # 调用 AsyncMock 获取 self.commit，供后续业务分支继续处理。
        self.commit = AsyncMock()
        # 调用 AsyncMock 获取 self.rollback，供后续业务分支继续处理。
        self.rollback = AsyncMock()
        # 调用 AsyncMock 获取 self.refresh，供后续业务分支继续处理。
        self.refresh = AsyncMock()
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalars.pop(0) if self.scalars else None

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 准备 values，作为当前流程的中间状态或输出数据。
        values = self.rows.pop(0) if self.rows else []
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _Result(values)

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)


# 业务意图：构造带 Accept-Language 请求头的测试请求。
def _request_with_language(language: str) -> Request:
    """构造带 Accept-Language 请求头的测试请求。"""
    # 调用 request 获取 value，供后续业务分支继续处理。
    value = request()
    # 准备 value.scope['query_string']，作为当前流程的中间状态或输出数据。
    value.scope["query_string"] = b""
    # 准备 value.scope['headers']，作为当前流程的中间状态或输出数据。
    value.scope["headers"] = [(b"accept-language", language.encode())]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：验证 方法 test_governance_scope_errors_are_localized 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("language", "expected_message"),
    [
        ("zh-CN", "请选择系统级或具体企业范围"),
        ("en", "Please select system scope or a specific enterprise"),
    ],
)
async def test_governance_scope_errors_are_localized(language: str, expected_message: str) -> None:
    """验证 方法 test_governance_scope_errors_are_localized 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：为测试场景构造 方法 call_next 所需的输入、状态或替身。
    async def call_next(current_request):
        """为测试场景构造 方法 call_next 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await api.list_projects(
            current_request,
            None,
            1,
            20,
            _Session(),
            user("admin", enterprise_id=None),
        )

    # 调用 dispatch 获取 response，供后续业务分支继续处理。
    response = await dispatch(
        LanguageMiddleware,
        _request_with_language(language),
        call_next,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["message"] == expected_message
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["data"]["error_code"] == "enterprise_scope_required"


# 业务意图：验证 方法 test_governance_errors_fall_back_when_locale_parameters_are_missing 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_governance_errors_fall_back_when_locale_parameters_are_missing() -> None:
    """验证 方法 test_governance_errors_fall_back_when_locale_parameters_are_missing 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 fallback，作为当前流程的中间状态或输出数据。
    fallback = "quota account has insufficient available QUOTA-EQ"

    # 业务意图：为测试场景构造 方法 call_next 所需的输入、状态或替身。
    async def call_next(current_request):
        """为测试场景构造 方法 call_next 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return api._error(
            current_request,
            GovernanceError(
                "quota_insufficient",
                fallback,
                status_code=429,
                details={"available_quota_eq": "1"},
            ),
        )

    # 调用 dispatch 获取 response，供后续业务分支继续处理。
    response = await dispatch(
        LanguageMiddleware,
        _request_with_language("zh-CN"),
        call_next,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["message"] == fallback


# 业务意图：为测试场景构造 方法 public 所需的输入、状态或替身。
@pytest.fixture
def public(monkeypatch: pytest.MonkeyPatch):
    """为测试场景构造 方法 public 所需的输入、状态或替身。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        api,
        "_public",
        lambda value, **_kwargs: {
            "id": getattr(value, "id", 1),
            "status": getattr(value, "status", None),
        },
    )


# 业务意图：验证 方法 test_transfer_adjustment_and_cycle_routes 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_transfer_adjustment_and_cycle_routes(monkeypatch: pytest.MonkeyPatch, public) -> None:
    """验证 方法 test_transfer_adjustment_and_cycle_routes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 transaction，供后续业务分支继续处理。
    transaction = SimpleNamespace(id=1)
    # 调用 SimpleNamespace 获取 ledger，供后续业务分支继续处理。
    ledger = SimpleNamespace(
        post_transaction=AsyncMock(return_value=transaction),
        grant_quota=AsyncMock(return_value=transaction),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "QuotaLedgerService", lambda _repository: ledger)
    # 调用 SimpleNamespace 获取 reason_service，供后续业务分支继续处理。
    reason_service = SimpleNamespace(
        resolve_active_reason=AsyncMock(
            return_value=ResolvedOperationReason(
                id=10,
                enterprise_id=7,
                scene=OperationReasonScene.QUOTA_ALLOCATION,
                code="budget_distribution",
                note=None,
            )
        )
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "OperationReasonService", lambda _repository: reason_service)
    # 准备 base，作为当前流程的中间状态或输出数据。
    base = {
        "enterprise_id": 7,
        "source_quota_account_id": 1,
        "target_quota_account_id": 2,
        "amount_quota_eq": "10",
        "operation_reason_code": "budget_distribution",
    }
    # 准备 requests，作为当前流程的中间状态或输出数据。
    requests = (
        (api.allocate_quota_transaction, QuotaAllocationRequest.model_validate(base)),
        (api.reclaim_quota_transaction, QuotaReclaimRequest.model_validate(base)),
    )
    # 遍历 requests，逐项执行当前集合的处理逻辑。
    for endpoint, body in requests:
        # 调用 endpoint 获取 response，供后续业务分支继续处理。
        response = await endpoint(idempotent_request(), body, _Session(), user("finance_admin"))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 201, payload(response)
    # 调用 model_validate 获取 credit，供后续业务分支继续处理。
    credit = QuotaAdjustmentRequest.model_validate(
        {
            "enterprise_id": 7,
            "direction": "credit",
            "quota_account_id": 2,
            "amount_quota_eq": "10",
            "operation_reason_code": "manual_correction",
        }
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.adjust_quota_transaction(idempotent_request(), credit, _Session(), user("finance_admin"))
    ).status_code == 201
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ledger.post_transaction.await_args.kwargs["transaction_type"] == "adjustment"
    # 调用 model_validate 获取 grant，供后续业务分支继续处理。
    grant = QuotaGrantRequest.model_validate(
        {
            "enterprise_id": 7,
            "grant_kind": "service_compensation",
            "source_event_id": "INC-42",
            "quota_account_id": 1,
            "amount_quota_eq": "2",
            "operation_reason_code": "service_compensation",
            "note": "incident INC-42",
        }
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.grant_quota_transaction(idempotent_request(), grant, _Session(), user("finance_admin"))
    ).status_code == 201
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ledger.grant_quota.await_args.kwargs["source_event_id"] == "INC-42"

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.list_quota_cycle_policies(request(), None, _Session(rows=[[]]), user("finance_admin"))
    ).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.list_quota_cycles(request(), None, 2, 1, 20, _Session(scalars=[0], rows=[[]]), user("finance_admin"))
    ).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.list_quota_cycle_waiting_requests(request(), None, 2, _Session(rows=[[]]), user("finance_admin"))
    ).status_code == 200
    # 调用 SimpleNamespace 获取 cycle，供后续业务分支继续处理。
    cycle = SimpleNamespace(id=3, status="active")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    close = AsyncMock(return_value=True)
    # 为 transfer_adjustment_and_cycle_routes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api, "close_cycle", close)
    # Route delegates current row acquisition before changing closing state.
    monkeypatch.setattr(api, "discover_cycle", AsyncMock(return_value=object()))
    # 为 transfer_adjustment_and_cycle_routes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        api,
        "lock_cycle_accounts",
        AsyncMock(return_value=SimpleNamespace(cycles={3: cycle}, policy=SimpleNamespace(calendar_rule_version="v1"))),
    )
    # 为 transfer_adjustment_and_cycle_routes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api, "lock_cycle_rows", AsyncMock())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.close_quota_cycle(3, request(), None, _Session(scalars=[cycle]), user("finance_admin"))
    ).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    # The route delegates closure without overwriting an already terminal domain state.
    close.assert_awaited_once()
    # 核对 cycle.id、close.await_args.args 满足 transfer_adjustment_and_cycle_routes 的预期契约
    assert close.await_args.args[1] == cycle.id
    # 核对 cycle.status 满足 transfer_adjustment_and_cycle_routes 的预期契约
    assert cycle.status == "active"


# 业务意图：验证 方法 test_key_issue_claim_cancel_rotate_revoke_routes 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_key_issue_claim_cancel_rotate_revoke_routes(monkeypatch: pytest.MonkeyPatch, public) -> None:
    """验证 方法 test_key_issue_claim_cancel_rotate_revoke_routes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 issuance，供后续业务分支继续处理。
    issuance = SimpleNamespace(id=1, status="pending")
    # 调用 SimpleNamespace 获取 key，供后续业务分支继续处理。
    key = SimpleNamespace(id=2)
    # 调用 SimpleNamespace 获取 service，供后续业务分支继续处理。
    service = SimpleNamespace(
        issue=AsyncMock(return_value=issuance),
        claim=AsyncMock(return_value=(issuance, key, "raw-key")),
        cancel_pending=AsyncMock(return_value=issuance),
        rotate=AsyncMock(return_value=(key, "new-key")),
        revoke=AsyncMock(return_value=key),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "AccessKeyLifecycleService", lambda _repository: service)
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = {
        "enterprise_id": 7,
        "scope_type": "department",
        "department_id": 4,
        "owner_user_id": 9,
        "source_quota_account_id": 5,
        "allocated_quota_eq": "10",
        "idempotency_key": "issue-1",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.create_access_key_issuance(request(), body, _Session(), user("enterprise_owner"))
    ).status_code == 201
    assert service.issue.await_args.kwargs["allocated_quota_eq"] == "10"
    assert not any(route.path.endswith("/access-keys") and "POST" in route.methods for route in api.router.routes)
    # 准备 invalid，作为当前流程的中间状态或输出数据。
    invalid = {**body, "owner_user_id": None}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.create_access_key_issuance(request(), invalid, _Session(), user("enterprise_owner"))
    ).status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.claim_access_key_issuance(1, request(), None, _Session(), user("enterprise_owner"))
    ).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.cancel_access_key_issuance(1, request(), {}, None, _Session(), user("enterprise_owner"))
    ).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await api.rotate_access_key(2, request(), None, _Session(), user("enterprise_owner"))).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.revoke_access_key(2, request(), {}, None, _Session(), user("enterprise_owner"))
    ).status_code == 200

    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.list_access_key_issuances(
            request(), None, None, "pending", 1, 20, _Session(scalars=[0], rows=[[]]), user("employee")
        )
    ).status_code == 200
    # 调用 user 获取 department_admin，供后续业务分支继续处理。
    department_admin = user("department_admin")
    # 准备 department_admin.department_id，作为当前流程的中间状态或输出数据。
    department_admin.department_id = None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.list_access_keys(request(), None, 1, 20, _Session(scalars=[0], rows=[[]]), department_admin)
    ).status_code == 200


# 业务意图：Pending authorizations remain identifiable before their keys enter the active directory.
@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["enterprise_owner", "department_admin", "employee"])
async def test_pending_issuance_includes_display_metadata_without_key_secrets(role: str, public) -> None:
    """Pending authorizations remain identifiable before their keys enter the active directory."""
    # 调用 SimpleNamespace 获取 issuance，供后续业务分支继续处理。
    issuance = SimpleNamespace(id=8, access_key_id=12, owner_user_id=9, status="pending")
    # 调用 SimpleNamespace 获取 key，供后续业务分支继续处理。
    key = SimpleNamespace(
        id=12,
        name="department-test",
        scope_type="department",
        department_id=4,
        project_id=None,
        key_hash="must-not-leak",
        pepper_key_id="must-not-leak",
    )
    # 调用 list_access_key_issuances 获取 response，供后续业务分支继续处理。
    response = await api.list_access_key_issuances(
        request(),
        None,
        None,
        "pending",
        1,
        20,
        _Session(scalars=[1], rows=[[issuance], [key]]),
        user(role),
    )
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = payload(response)["data"]["items"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (item["name"], item["scope_type"], item["department_id"]) == ("department-test", "department", 4)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["project_id"] is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "key_hash" not in item and "pepper_key_id" not in item


# 业务意图：验证 方法 test_project_source_allocation_adjustment_and_lifecycle_routes 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_project_source_allocation_adjustment_and_lifecycle_routes(
    monkeypatch: pytest.MonkeyPatch, public
) -> None:
    """验证 方法 test_project_source_allocation_adjustment_and_lifecycle_routes 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 project，供后续业务分支继续处理。
    project = SimpleNamespace(id=3, enterprise_id=7, project_manager_id=9)
    # 调用 SimpleNamespace 获取 existing，供后续业务分支继续处理。
    existing = SimpleNamespace(parent_quota_account_id=5)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await api._derive_project_source(_Session(scalars=[existing]), project, user("finance_admin"), 5) == 5
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError):
        # 调用 _derive_project_source 完成当前阶段的外部交互或状态处理。
        await api._derive_project_source(_Session(scalars=[existing]), project, user("finance_admin"), 6)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await api._derive_project_source(_Session(scalars=[None, 7]), project, user("finance_admin"), None) == 7
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(GovernanceError):
        # 调用 _derive_project_source 完成当前阶段的外部交互或状态处理。
        await api._derive_project_source(_Session(scalars=[None, None]), project, user("finance_admin"), None)

    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=4, parent_quota_account_id=5)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "allocate_to_project", AsyncMock(return_value=account))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "adjust_project_quota", AsyncMock(return_value=Decimal("2")))

    # 业务意图：为测试场景构造 方法 resolve_reason 所需的输入、状态或替身。
    async def resolve_reason(enterprise_id, scene, code, note):
        """为测试场景构造 方法 resolve_reason 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ResolvedOperationReason(
            id=10,
            enterprise_id=enterprise_id,
            scene=scene,
            code=code,
            note=note,
        )

    # 调用 SimpleNamespace 获取 reason_service，供后续业务分支继续处理。
    reason_service = SimpleNamespace(resolve_active_reason=AsyncMock(side_effect=resolve_reason))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "OperationReasonService", lambda _repository: reason_service)
    # 调用 model_validate 获取 allocation_body，供后续业务分支继续处理。
    allocation_body = ProjectQuotaAllocationRequest.model_validate(
        {
            "enterprise_id": 7,
            "source_quota_account_id": 5,
            "amount_quota_eq": "10",
            "operation_reason_code": "project_budget_allocation",
        }
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.project_quota_allocation(
            3,
            idempotent_request(),
            allocation_body,
            _Session(scalars=[project, None, 5]),
            user("finance_admin"),
        )
    ).status_code == 201
    # 调用 model_validate 获取 adjustment_body，供后续业务分支继续处理。
    adjustment_body = ProjectQuotaAdjustmentRequest.model_validate(
        {
            "enterprise_id": 7,
            "direction": "credit",
            "source_quota_account_id": 5,
            "amount_quota_eq": "10",
            "operation_reason_code": "project_budget_increase",
        }
    )
    # 调用 _Session 获取 adjustment_session，供后续业务分支继续处理。
    adjustment_session = _Session(scalars=[project, account])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.project_quota_adjustment(
            3, idempotent_request(), adjustment_body, adjustment_session, user("finance_admin")
        )
    ).status_code == 200
    # 调用 model_validate 获取 conflict，供后续业务分支继续处理。
    conflict = ProjectQuotaAdjustmentRequest.model_validate(
        {**adjustment_body.model_dump(), "source_quota_account_id": 99}
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.project_quota_adjustment(
            3,
            idempotent_request(),
            conflict,
            _Session(scalars=[project, account]),
            user("finance_admin"),
        )
    ).status_code == 409

    # 调用 SimpleNamespace 获取 department_allocation，供后续业务分支继续处理。
    department_allocation = SimpleNamespace(id=6)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "allocate_project_to_department", AsyncMock(return_value=department_allocation))
    # 调用 model_validate 获取 department_body，供后续业务分支继续处理。
    department_body = ProjectDepartmentAllocationRequest.model_validate(
        {
            "enterprise_id": 7,
            "department_id": 4,
            "project_quota_account_id": 5,
            "amount_quota_eq": "10",
            "operation_reason_code": "department_budget_allocation",
        }
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.create_project_department_allocation(
            3,
            idempotent_request(),
            department_body,
            _Session(),
            user("finance_admin"),
        )
    ).status_code == 201
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.list_project_department_allocations(3, request(), None, _Session(rows=[[]]), user("finance_admin"))
    ).status_code == 200

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "start_project_closing", AsyncMock(return_value=project))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "close_project", AsyncMock(return_value=SimpleNamespace(id=7)))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "create_successor_project", AsyncMock(return_value=project))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await api.end_project(3, request(), None, _Session(), user("project_manager"))).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.close_project_route(
            3,
            idempotent_request(),
            ProjectCloseRequest.model_validate(
                {
                    "enterprise_id": 7,
                    "operation_reason_code": "project_completed",
                }
            ),
            _Session(),
            user("project_manager"),
        )
    ).status_code == 200
    # 准备 successor_body，作为当前流程的中间状态或输出数据。
    successor_body = {"code": "next", "name": "Next", "project_manager_id": 9}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.successor_project_route(3, request(), successor_body, None, _Session(), user("finance_admin"))
    ).status_code == 201


# 业务意图：验证 方法 test_project_and_department_list_role_filters 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_project_and_department_list_role_filters(public) -> None:
    """验证 方法 test_project_and_department_list_role_filters 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 project_manager，供后续业务分支继续处理。
    project_manager = user("project_manager")
    # 调用 user 获取 department_admin，供后续业务分支继续处理。
    department_admin = user("department_admin")
    # 准备 department_admin.department_id，作为当前流程的中间状态或输出数据。
    department_admin.department_id = 4
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await api.list_projects(request(), None, 1, 20, _Session(scalars=[0], rows=[[]]), project_manager)
    ).status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await api.list_departments(request(), None, _Session(rows=[[]]), department_admin)).status_code == 200
