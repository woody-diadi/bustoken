"""BE-06 independent router contract and forbidden segment proof."""

# 模块说明：实现 test_costing_api_contract 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 test_costing_api_contract 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 signature 依赖，使 test_costing_api_contract 使用标准接口完成其职责
from inspect import signature

# 装配 SimpleNamespace 依赖，使 test_costing_api_contract 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_costing_api_contract 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql.elements import BindParameter

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql.visitors import iterate

# 装配 Request 依赖，使 test_costing_api_contract 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.domains.costing.api，避免在本模块复制其规则
from app.domains.costing.api import _authorize_read, list_reconciliation_batches, router

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError


# 业务意图：Return an empty scalar result for the reconciliation list query.
class _EmptyResult:
    """Return an empty scalar result for the reconciliation list query."""

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self) -> "_EmptyResult":
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self) -> list[object]:
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return []


# 业务意图：Capture statements so the test can verify actual time predicates.
class _RecordingSession:
    """Capture statements so the test can verify actual time predicates."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.statements，作为当前流程的中间状态或输出数据。
        self.statements: list[object] = []

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, statement: object) -> int:
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.statements.append(statement)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, statement: object) -> _EmptyResult:
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.statements.append(statement)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _EmptyResult()


# 业务意图：验证 方法 test_costing_router_exposes_the_approved_contract_without_segments 覆盖的业务场景、约束条件和异常边界。
def test_costing_router_exposes_the_approved_contract_without_segments() -> None:
    """验证 方法 test_costing_router_exposes_the_approved_contract_without_segments 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 routes，作为当前流程的中间状态或输出数据。
    routes = {(method, route.path) for route in router.routes for method in route.methods}
    # 准备 required，作为当前流程的中间状态或输出数据。
    required = {
        ("GET", "/api/v1/cost-versions"),
        ("GET", "/api/v1/provider-accounts/{account_id}/cost-versions"),
        ("POST", "/api/v1/provider-accounts/{account_id}/cost-versions"),
        ("POST", "/api/v1/provider-accounts/{account_id}/cost-versions/{version_id}/rate-lines"),
        ("POST", "/api/v1/provider-accounts/{account_id}/cost-versions/{version_id}/publish"),
        ("GET", "/api/v1/enterprise-fx-rate-versions"),
        ("POST", "/api/v1/enterprise-fx-rate-versions"),
        ("POST", "/api/v1/enterprise-fx-rate-versions/{version_id}/publish"),
        ("GET", "/api/v1/subscription-billing-cycles"),
        ("GET", "/api/v1/subscription-cost-periods"),
        ("POST", "/api/v1/subscription-billing-cycles/{cycle_id}/close"),
        ("POST", "/api/v1/subscription-billing-cycles/{cycle_id}/retry"),
        ("GET", "/api/v1/usage-cost-entries"),
        ("GET", "/api/v1/costs/overview"),
        ("POST", "/api/v1/reconciliation/batches/{batch_id}/apply-cost-adjustments"),
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert required <= routes
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any("subscription-cost-segments" in path for _, path in routes)


# 业务意图：验证 方法 test_costing_read_contract_rejects_department_and_employee_roles 覆盖的业务场景、约束条件和异常边界。
def test_costing_read_contract_rejects_department_and_employee_roles() -> None:
    """验证 方法 test_costing_read_contract_rejects_department_and_employee_roles 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 ('department_admin', 'project_manager', 'employee')，逐项执行当前集合的处理逻辑。
    for role in ("department_admin", "project_manager", "employee"):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(CostingError, match="costing_read_forbidden"):
            # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
            _authorize_read(SimpleNamespace(role=role))
    # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
    _authorize_read(SimpleNamespace(role="finance_admin"))


# 业务意图：The reconciliation time filter must constrain both count and page queries.
@pytest.mark.asyncio
async def test_reconciliation_batches_filter_started_at_by_inclusive_time_range() -> None:
    """The reconciliation time filter must constrain both count and page queries."""
    # 准备 parameters，作为当前流程的中间状态或输出数据。
    parameters = signature(list_reconciliation_batches).parameters
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"start_at", "end_at"} <= set(parameters)

    # 调用 datetime 获取 start_at，供后续业务分支继续处理。
    start_at = datetime(2026, 8, 1, tzinfo=UTC)
    # 调用 datetime 获取 end_at，供后续业务分支继续处理。
    end_at = datetime(2026, 8, 25, 23, 59, 59, tzinfo=UTC)
    # 调用 _RecordingSession 获取 session，供后续业务分支继续处理。
    session = _RecordingSession()
    # 调用 Request 获取 request，供后续业务分支继续处理。
    request = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
    # 准备 request.state.trace_id，作为当前流程的中间状态或输出数据。
    request.state.trace_id = "reconciliation-time-range"
    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(role="admin", enterprise_id=None)

    # 调用 list_reconciliation_batches 获取 response，供后续业务分支继续处理。
    response = await list_reconciliation_batches(
        request,
        enterprise_id=7,
        status=None,
        source=None,
        provider_id=None,
        account_id=None,
        start_at=start_at,
        end_at=end_at,
        page=1,
        per_page=20,
        db=session,
        current_user=user,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 expected_values，作为当前流程的中间状态或输出数据。
    expected_values = {start_at.replace(tzinfo=None), end_at.replace(tzinfo=None)}
    # 遍历 session.statements，逐项执行当前集合的处理逻辑。
    for statement in session.statements:
        # 准备 bound_values，作为当前流程的中间状态或输出数据。
        bound_values = {node.value for node in iterate(statement) if isinstance(node, BindParameter)}
        # 保证内部不变量成立，避免无效状态继续传播。
        assert expected_values <= bound_values
