"""Enterprise and department API flows initialize derived quota identities."""

# 模块说明：实现 test_quota_account_creation_flows 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_quota_account_creation_flows 使用标准接口完成其职责
import json

# 装配 AsyncMock 依赖，使 test_quota_account_creation_flows 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_quota_account_creation_flows 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import api as governance_api

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaAccount, QuotaBalanceProjection

# 复用真实实现 app.domains.platform.api.enterprises，避免在本模块复制其规则
from app.domains.platform.api.enterprises import create_enterprise

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Session, request, user


# 业务意图：为测试场景构造 方法 _payload 所需的输入、状态或替身。
def _payload(response):
    """为测试场景构造 方法 _payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：验证 方法 test_enterprise_create_initializes_root_and_projection_in_same_commit 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_enterprise_create_initializes_root_and_projection_in_same_commit(monkeypatch) -> None:
    """验证 方法 test_enterprise_create_initializes_root_and_projection_in_same_commit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session()
    # 调用 AsyncMock 获取 initialize，供后续业务分支继续处理。
    initialize = AsyncMock(return_value=6)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("app.domains.platform.api.enterprises.ensure_enterprise_providers", initialize)
    # 调用 create_enterprise 获取 response，供后续业务分支继续处理。
    response = await create_enterprise(
        request(),
        {
            "name": "Acme",
            "code": "acme",
            "base_currency": "CNY",
            "financial_timezone": "Asia/Shanghai",
        },
        db=session,
        current_user=user("admin"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 201
    # 准备 roots，作为当前流程的中间状态或输出数据。
    roots = [row for row in session.added if isinstance(row, QuotaAccount)]
    # 准备 projections，作为当前流程的中间状态或输出数据。
    projections = [row for row in session.added if isinstance(row, QuotaBalanceProjection)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(roots) == 1 and roots[0].scope_type == "enterprise"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert roots[0].subject_key == "enterprise:1"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert roots[0].parent_quota_account_id is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(projections) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projections[0].quota_account_id == roots[0].id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 1
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    initialize.assert_awaited_once_with(session, 1)


# 业务意图：验证 方法 test_active_department_create_initializes_child_and_both_projections 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_active_department_create_initializes_child_and_both_projections() -> None:
    """验证 方法 test_active_department_create_initializes_child_and_both_projections 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session()
    # 调用 create_department 获取 response，供后续业务分支继续处理。
    response = await governance_api.create_department(
        request(),
        {
            "enterprise_id": 7,
            "code": "engineering",
            "name": "Engineering",
            "status": "active",
        },
        db=session,
        current_user=user("enterprise_owner"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 201
    # 准备 accounts，作为当前流程的中间状态或输出数据。
    accounts = [row for row in session.added if isinstance(row, QuotaAccount)]
    # 准备 roots，作为当前流程的中间状态或输出数据。
    roots = [row for row in accounts if row.scope_type == "enterprise"]
    # 准备 departments，作为当前流程的中间状态或输出数据。
    departments = [row for row in accounts if row.scope_type == "department"]
    # 准备 projections，作为当前流程的中间状态或输出数据。
    projections = [row for row in session.added if isinstance(row, QuotaBalanceProjection)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(roots) == len(departments) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert departments[0].parent_quota_account_id == roots[0].id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert departments[0].subject_key == "department:1"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {row.quota_account_id for row in projections} == {
        roots[0].id,
        departments[0].id,
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 1


# 业务意图：验证 方法 test_inactive_department_defers_account_until_enabled 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_inactive_department_defers_account_until_enabled() -> None:
    """验证 方法 test_inactive_department_defers_account_until_enabled 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session()
    # 调用 create_department 获取 response，供后续业务分支继续处理。
    response = await governance_api.create_department(
        request(),
        {
            "enterprise_id": 7,
            "code": "future",
            "name": "Future",
            "status": "disabled",
        },
        db=session,
        current_user=user("enterprise_owner"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 201
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not [row for row in session.added if isinstance(row, QuotaAccount)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _payload(response)["data"]["status"] == "disabled"
