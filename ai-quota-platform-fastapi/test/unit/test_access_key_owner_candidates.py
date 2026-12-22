"""HTTP owner-candidate filtering and unavailable-reason tests."""

# 模块说明：实现 test_access_key_owner_candidates 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_access_key_owner_candidates 使用标准接口完成其职责
import json

# 装配 pytest 依赖，使 test_access_key_owner_candidates 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance.api，避免在本模块复制其规则
from app.domains.governance.api import list_access_key_owner_candidates

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Department

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, request, user


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, scalars=(), rows=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.scalars，供后续业务分支继续处理。
        self.scalars = list(scalars)
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalars.pop(0) if self.scalars else None

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Result(self.rows)


# 业务意图：为测试场景构造 方法 _candidate 所需的输入、状态或替身。
def _candidate(
    user_id: int,
    role: str,
    *,
    department_id: int,
    active: bool = True,
) -> User:
    """为测试场景构造 方法 _candidate 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return User(
        id=user_id,
        username=f"candidate-{user_id}",
        password_hash="unused",
        role=role,
        enterprise_id=7,
        department_id=department_id,
        is_active=active,
        deleted_at=None,
    )


# 业务意图：为测试场景构造 方法 _payload 所需的输入、状态或替身。
def _payload(response):
    """为测试场景构造 方法 _payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：验证 方法 test_department_admin_candidates_include_self_and_inactive_reason 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_department_admin_candidates_include_self_and_inactive_reason() -> None:
    """验证 方法 test_department_admin_candidates_include_self_and_inactive_reason 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Department 获取 department，供后续业务分支继续处理。
    department = Department(
        id=3,
        enterprise_id=7,
        code="engineering",
        name="Engineering",
        status="active",
    )
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = [
        _candidate(9, "department_admin", department_id=3),
        _candidate(10, "employee", department_id=3),
        _candidate(11, "employee", department_id=3, active=False),
    ]
    # 调用 list_access_key_owner_candidates 获取 response，供后续业务分支继续处理。
    response = await list_access_key_owner_candidates(
        request(),
        scope_type="department",
        enterprise_id=None,
        department_id=3,
        project_id=None,
        project_department_allocation_id=None,
        keyword="",
        page=1,
        per_page=20,
        db=_Session(scalars=[department, 3], rows=rows),
        current_user=user("department_admin"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 items，作为当前流程的中间状态或输出数据。
    items = _payload(response)["data"]["items"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items[0]["id"] == 9 and items[0]["eligible"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items[0]["role"] == "department_admin"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items[2]["eligible"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items[2]["unavailable_reason"] == "inactive"


# 业务意图：验证 方法 test_enterprise_owner_sees_wrong_department_as_disabled 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_enterprise_owner_sees_wrong_department_as_disabled() -> None:
    """验证 方法 test_enterprise_owner_sees_wrong_department_as_disabled 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Department 获取 department，供后续业务分支继续处理。
    department = Department(
        id=3,
        enterprise_id=7,
        code="engineering",
        name="Engineering",
        status="active",
    )
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = [
        _candidate(10, "employee", department_id=3),
        _candidate(20, "department_admin", department_id=4),
    ]
    # 调用 list_access_key_owner_candidates 获取 response，供后续业务分支继续处理。
    response = await list_access_key_owner_candidates(
        request(),
        scope_type="department",
        enterprise_id=None,
        department_id=3,
        project_id=None,
        project_department_allocation_id=None,
        keyword="",
        page=1,
        per_page=20,
        db=_Session(scalars=[department, 2], rows=rows),
        current_user=user("enterprise_owner"),
    )

    # 准备 items，作为当前流程的中间状态或输出数据。
    items = _payload(response)["data"]["items"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items[0]["eligible"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items[1]["eligible"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items[1]["unavailable_reason"] == "department_mismatch"


# 业务意图：验证 方法 test_department_admin_cannot_query_another_department_candidates 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_department_admin_cannot_query_another_department_candidates() -> None:
    """验证 方法 test_department_admin_cannot_query_another_department_candidates 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Department 获取 department，供后续业务分支继续处理。
    department = Department(
        id=4,
        enterprise_id=7,
        code="sales",
        name="Sales",
        status="active",
    )
    # 调用 list_access_key_owner_candidates 获取 response，供后续业务分支继续处理。
    response = await list_access_key_owner_candidates(
        request(),
        scope_type="department",
        enterprise_id=None,
        department_id=4,
        project_id=None,
        project_department_allocation_id=None,
        keyword="",
        page=1,
        per_page=20,
        db=_Session(scalars=[department]),
        current_user=user("department_admin"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _payload(response)["data"]["error_code"] == "department_scope_forbidden"


# 业务意图：验证 方法 test_finance_admin_has_no_key_owner_lookup_capability 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_finance_admin_has_no_key_owner_lookup_capability() -> None:
    """验证 方法 test_finance_admin_has_no_key_owner_lookup_capability 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 list_access_key_owner_candidates 获取 response，供后续业务分支继续处理。
    response = await list_access_key_owner_candidates(
        request(),
        scope_type="department",
        enterprise_id=None,
        department_id=3,
        project_id=None,
        project_department_allocation_id=None,
        keyword="",
        page=1,
        per_page=20,
        db=_Session(),
        current_user=user("finance_admin"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _payload(response)["data"]["error_code"] == "capability_forbidden"
