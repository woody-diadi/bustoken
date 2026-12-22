"""Retired management resources must fail before touching the database."""

# Exercise real route handlers and their common not-found behavior for every prior operation.
# Resolve historical scripts from the repository archive, independently of the working directory.
import json

# 装配 Path 依赖，使 test_unused_business_tables 使用标准接口完成其职责
# 装配 AsyncMock 依赖，使 test_unused_business_tables 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_unused_business_tables 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import management_api as api

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import user


@pytest.mark.parametrize("resource_name", ["agent-identities", "system-configs"])
@pytest.mark.parametrize("role", ["admin", "enterprise_owner"])
@pytest.mark.parametrize("operation", ["list", "create", "update", "delete"])
@pytest.mark.asyncio
async def test_retired_resources_return_not_found(resource_name: str, role: str, operation: str) -> None:
    """Old links and clients get a stable 404 instead of querying a deleted table."""
    # Observe every session method so even a harmless read cannot reach a retired table.
    session = AsyncMock(spec=AsyncSession)
    # 为 retired_resources_return_not_found 准备 current 场景数据
    current = user(role, 7)
    # 依据 operation 区分处理路径，保证 test_retired_resources_return_not_found 只执行适用分支
    if operation == "list":
        # 保留 response 的实际执行结果，供 retired_resources_return_not_found 核对行为
        response = await api.list_resources(
            resource_name,
            enterprise_id=None,
            keyword="",
            status=None,
            start_at=None,
            end_at=None,
            page=1,
            per_page=20,
            db=session,
            current_user=current,
        )
    # 依据 operation 区分处理路径，保证 test_retired_resources_return_not_found 只执行适用分支
    elif operation == "create":
        # 保留 response 的实际执行结果，供 retired_resources_return_not_found 核对行为
        response = await api.create_resource(resource_name, {}, db=session, current_user=current)
    # 依据 operation 区分处理路径，保证 test_retired_resources_return_not_found 只执行适用分支
    elif operation == "update":
        # 保留 response 的实际执行结果，供 retired_resources_return_not_found 核对行为
        response = await api.update_resource(resource_name, 1, {}, db=session, current_user=current)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 保留 response 的实际执行结果，供 retired_resources_return_not_found 核对行为
        response = await api.delete_resource(resource_name, 1, db=session, current_user=current)
    # Verify HTTP and envelope failure, with no database method called at all.
    assert response.status_code == 404
    # 核对 json.loads、response.body 满足 retired_resources_return_not_found 的预期契约
    assert json.loads(response.body)["code"] == 404
    # 核对 session.mock_calls 满足 retired_resources_return_not_found 的预期契约
    assert session.mock_calls == []
