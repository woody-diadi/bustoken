"""Governance policy, project, department, and validation mutation matrix."""

# 模块说明：实现 test_be08_governance_mutations 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_be08_governance_mutations 使用标准接口完成其职责
import json

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_be08_governance_mutations 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import api

# 复用真实实现 app.domains.governance.schemas，避免在本模块复制其规则
from app.domains.governance.schemas import QuotaAllocationRequest

# New cycle policies inherit this explicit enterprise calendar.
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Session, request, user


# 业务意图：为测试场景构造 方法 payload 所需的输入、状态或替身。
def payload(response):
    """为测试场景构造 方法 payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：验证 方法 test_monthly_quota_cycle_policy_create_and_update 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_monthly_quota_cycle_policy_create_and_update() -> None:
    """验证 方法 test_monthly_quota_cycle_policy_create_and_update 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("finance_admin")
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(gets={(Enterprise, 7): Enterprise(id=7, financial_timezone="Asia/Shanghai")})
    # 调用 create_quota_cycle_policy 获取 created，供后续业务分支继续处理。
    created = await api.create_quota_cycle_policy(
        request(),
        {
            "enterprise_id": 7,
            "quota_account_id": 5,
            "period_type": "monthly",
            "timezone": "Asia/Shanghai",
            "anchor_day": 1,
            "anchor_hour": 0,
            "allocation_quota_eq": "1000",
            "queue_enabled": True,
        },
        db=session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created.status_code == 201
    # 准备 policy，作为当前流程的中间状态或输出数据。
    policy = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy.period_type == "monthly" and policy.queue_enabled

    # 准备 policy.version，作为当前流程的中间状态或输出数据。
    policy.version = 1
    # 调用 Session 获取 update_session，供后续业务分支继续处理。
    update_session = Session(scalar=policy)
    # 调用 update_quota_cycle_policy 获取 updated，供后续业务分支继续处理。
    updated = await api.update_quota_cycle_policy(
        policy.id,
        request(),
        {"anchor_day": 2, "queue_enabled": False},
        enterprise_id=None,
        db=update_session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy.anchor_day == 2 and not policy.queue_enabled


# 业务意图：验证 方法 test_quota_transfer_shape_and_missing_cycle_fail_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_quota_transfer_shape_and_missing_cycle_fail_closed() -> None:
    """验证 方法 test_quota_transfer_shape_and_missing_cycle_fail_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValidationError):
        # 调用 model_validate 完成当前阶段的外部交互或状态处理。
        QuotaAllocationRequest.model_validate(
            {"enterprise_id": 7, "idempotency_key": "alloc-1", "amount_quota_eq": "10"}
        )
    # 调用 close_quota_cycle 获取 missing，供后续业务分支继续处理。
    missing = await api.close_quota_cycle(
        99,
        request(),
        enterprise_id=None,
        db=Session(scalar=None),
        current_user=user("finance_admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing.status_code == 404
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(missing)["data"]["error_code"] == "quota_cycle_not_found"


# 业务意图：验证 方法 test_project_creation_and_validation_are_enterprise_scoped 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_project_creation_and_validation_are_enterprise_scoped() -> None:
    """验证 方法 test_project_creation_and_validation_are_enterprise_scoped 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(scalar=9)
    # 调用 create_project 获取 response，供后续业务分支继续处理。
    response = await api.create_project(
        request(),
        {
            "enterprise_id": 7,
            "code": "migration",
            "name": "Migration",
            "project_manager_id": 9,
            "description": "BE-08 project",
        },
        db=session,
        current_user=user("finance_admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 201
    # 准备 project，作为当前流程的中间状态或输出数据。
    project = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert project.lifecycle == "planned" and project.enterprise_id == 7

    # 调用 create_project 获取 invalid，供后续业务分支继续处理。
    invalid = await api.create_project(
        request(),
        {"enterprise_id": 7, "code": "missing-name"},
        db=Session(),
        current_user=user("finance_admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(invalid)["data"]["error_code"] == "project_invalid"


# 业务意图：验证 方法 test_department_create_parent_validation_and_update 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_department_create_parent_validation_and_update() -> None:
    """验证 方法 test_department_create_parent_validation_and_update 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner")
    # 调用 create_department 获取 missing_parent，供后续业务分支继续处理。
    missing_parent = await api.create_department(
        request(),
        {"enterprise_id": 7, "code": "child", "name": "Child", "parent_department_id": 88},
        db=Session(scalar=None),
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing_parent.status_code == 404

    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(scalar=1)
    # 调用 create_department 获取 created，供后续业务分支继续处理。
    created = await api.create_department(
        request(),
        {
            "enterprise_id": 7,
            "code": "engineering",
            "name": "Engineering",
            "parent_department_id": 1,
        },
        db=session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created.status_code == 201
    # 准备 department，作为当前流程的中间状态或输出数据。
    department = session.added[0]
    # 准备 department.version，作为当前流程的中间状态或输出数据。
    department.version = 1
    # 调用 Session 获取 update_session，供后续业务分支继续处理。
    update_session = Session(scalar=department)
    # 调用 update_department 获取 updated，供后续业务分支继续处理。
    updated = await api.update_department(
        department.id,
        request(),
        {"enterprise_id": 7, "name": "Platform Engineering", "status": "disabled"},
        db=update_session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert department.name == "Platform Engineering" and department.status == "disabled" and department.version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert update_session.refreshed == [department]


# 拒绝空白、错误类型和超长文本，不能把无效输入写成字符串。
@pytest.mark.parametrize("field", ["code", "name"])
@pytest.mark.parametrize("invalid", [None, "", " \t\n", 42, False, [], {}, "x" * 129])
async def test_department_create_rejects_invalid_text(field: str, invalid: object) -> None:
    """无效组织标识必须在持久化及额度账户初始化之前被拒绝。"""
    # 禁用状态排除账户初始化依赖，直接观察接口是否接受坏数据。
    body = {"code": "engineering", "name": "Engineering", "status": "disabled", field: invalid}
    # 为 department_create_rejects_invalid_text 准备 session 场景数据
    session = Session()
    # 保留 response 的实际执行结果，供 department_create_rejects_invalid_text 核对行为
    response = await api.create_department(request(), body, db=session, current_user=user("enterprise_owner"))
    # 返回稳定业务错误且没有新对象或提交，避免客户端报错却已落库。
    assert response.status_code == 400
    # 核对 payload、response 满足 department_create_rejects_invalid_text 的预期契约
    assert payload(response)["data"]["error_code"] == "department_payload_invalid"
    # 核对 session.added 满足 department_create_rejects_invalid_text 的预期契约
    assert session.added == []
    # 核对 session.commits 满足 department_create_rejects_invalid_text 的预期契约
    assert session.commits == 0


# 缺字段必须得到和无效文本相同的可识别错误，不能抛出未处理异常。
@pytest.mark.parametrize("field", ["code", "name"])
async def test_department_create_requires_text_fields(field: str) -> None:
    """直接调用接口也必须同时提供部门编码和名称。"""
    # 逐个省略必填字段，保留其余输入有效。
    body = {"code": "engineering", "name": "Engineering"}
    # 删除 body[field]
    del body[field]
    # 为 department_create_requires_text_fields 准备 session 场景数据
    session = Session()
    # 保留 response 的实际执行结果，供 department_create_requires_text_fields 核对行为
    response = await api.create_department(request(), body, db=session, current_user=user("enterprise_owner"))
    # 缺字段不得产生部分创建结果。
    assert response.status_code == 400
    # 核对 payload、response 满足 department_create_requires_text_fields 的预期契约
    assert payload(response)["data"]["error_code"] == "department_payload_invalid"
    # 核对 session.added 满足 department_create_requires_text_fields 的预期契约
    assert session.added == []


async def test_department_text_is_trimmed_and_accepts_column_limits() -> None:
    """合法边界按规范化后的字符数校验，创建和编辑保持一致。"""
    # 字段上限来自部门数据库契约：编码 64、名称 128 个字符。
    session = Session()
    # 保留 response 的实际执行结果，供 department_text_is_trimmed_and_accepts_column_limits 核对行为
    response = await api.create_department(
        request(),
        {"code": "  " + "c" * 64 + "  ", "name": "  " + "名" * 128 + "  ", "status": "disabled"},
        db=session,
        current_user=user("enterprise_owner"),
    )
    # 核对 response.status_code 满足 department_text_is_trimmed_and_accepts_column_limits 的预期契约
    assert response.status_code == 201
    # 为 department_text_is_trimmed_and_accepts_column_limits 准备 department 场景数据
    department = session.added[0]
    # 核对 department.code 满足 department_text_is_trimmed_and_accepts_column_limits 的预期契约
    assert department.code == "c" * 64
    # 核对 department.name 满足 department_text_is_trimmed_and_accepts_column_limits 的预期契约
    assert department.name == "名" * 128
    # PATCH 同样去掉首尾空白，同时不开放编码修改权限。
    department.version = 1
    # 保留 response 的实际执行结果，供 department_text_is_trimmed_and_accepts_column_limits 核对行为
    response = await api.update_department(
        department.id,
        request(),
        {"name": "  Renamed  ", "code": "ignored"},
        db=Session(scalar=department),
        current_user=user("enterprise_owner"),
    )
    # 核对 response.status_code 满足 department_text_is_trimmed_and_accepts_column_limits 的预期契约
    assert response.status_code == 200
    # 核对 department.name 满足 department_text_is_trimmed_and_accepts_column_limits 的预期契约
    assert department.name == "Renamed"
    # 核对 department.code 满足 department_text_is_trimmed_and_accepts_column_limits 的预期契约
    assert department.code == "c" * 64


# 编辑不能绕过创建校验，也不能在拒绝请求时提前修改已有对象。
@pytest.mark.parametrize("invalid", [None, "", " \t\n", 42, False, [], {}, "x" * 129])
async def test_department_update_rejects_invalid_name(invalid: object) -> None:
    """无效名称不能覆盖既有部门或递增版本号。"""
    # 使用真实 ORM 实例核对失败前后的业务字段。
    department = api.Department(id=3, enterprise_id=7, code="engineering", name="Engineering", version=2)
    # 为 department_update_rejects_invalid_name 准备 session 场景数据
    session = Session(scalar=department)
    # 保留 response 的实际执行结果，供 department_update_rejects_invalid_name 核对行为
    response = await api.update_department(
        3, request(), {"name": invalid}, db=session, current_user=user("enterprise_owner")
    )
    # 核对 response.status_code 满足 department_update_rejects_invalid_name 的预期契约
    assert response.status_code == 400
    # 核对 payload、response 满足 department_update_rejects_invalid_name 的预期契约
    assert payload(response)["data"]["error_code"] == "department_payload_invalid"
    # 核对 department.name 满足 department_update_rejects_invalid_name 的预期契约
    assert department.name == "Engineering"
    # 核对 department.version 满足 department_update_rejects_invalid_name 的预期契约
    assert department.version == 2
    # 核对 session.commits 满足 department_update_rejects_invalid_name 的预期契约
    assert session.commits == 0


# 业务意图：验证 方法 test_finance_admin_cannot_update_department 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_finance_admin_cannot_update_department() -> None:
    """验证 方法 test_finance_admin_cannot_update_department 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 update_department 获取 response，供后续业务分支继续处理。
    response = await api.update_department(
        3,
        request(),
        {"enterprise_id": 7, "status": "disabled"},
        db=Session(),
        current_user=user("finance_admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["data"]["error_code"] == "capability_forbidden"


# 业务意图：验证 方法 test_restricted_roles_cannot_mutate_financial_governance 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_restricted_roles_cannot_mutate_financial_governance() -> None:
    """验证 方法 test_restricted_roles_cannot_mutate_financial_governance 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 create_quota_cycle_policy 获取 response，供后续业务分支继续处理。
    response = await api.create_quota_cycle_policy(
        request(),
        {"enterprise_id": 7, "quota_account_id": 5, "period_type": "monthly"},
        db=Session(),
        current_user=user("employee"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["data"]["error_code"] == "capability_forbidden"
