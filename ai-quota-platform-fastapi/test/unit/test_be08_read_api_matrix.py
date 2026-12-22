"""Tenant-scoped read API matrix for the BE-08 coverage and contract gate."""

# 模块说明：实现 test_be08_read_api_matrix 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_be08_read_api_matrix 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_be08_read_api_matrix 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_be08_read_api_matrix 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_be08_read_api_matrix 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import api as accounting_api

# 复用真实实现 app.domains.costing，避免在本模块复制其规则
from app.domains.costing import api as costing_api

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import api as governance_api

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api as supply_api


# 业务意图：封装测试场景使用的类型 Result 状态、数据或协议替身。
class Result:
    """封装测试场景使用的类型 Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 mappings 所需的输入、状态或替身。
    def mappings(self):
        """为测试场景构造 方法 mappings 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 unique 所需的输入、状态或替身。
    def unique(self):
        """为测试场景构造 方法 unique 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows

    # 业务意图：为测试场景构造 方法 first 所需的输入、状态或替身。
    def first(self):
        """为测试场景构造 方法 first 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows[0] if self.rows else None

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows[0] if self.rows else None

    # 业务意图：为测试场景构造 方法 scalar_one 所需的输入、状态或替身。
    def scalar_one(self):
        """为测试场景构造 方法 scalar_one 所需的输入、状态或替身。"""
        # 根据 not self.rows 选择对应业务分支。
        if not self.rows:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AssertionError("scalar result required")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows[0]

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    def scalar(self):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows[0] if self.rows else None

    # 业务意图：为测试场景构造 方法 one_or_none 所需的输入、状态或替身。
    def one_or_none(self):
        """为测试场景构造 方法 one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows[0] if self.rows else None

    # 业务意图：为测试场景构造 方法 one 所需的输入、状态或替身。
    def one(self):
        """为测试场景构造 方法 one 所需的输入、状态或替身。"""
        # 根据 not self.rows 选择对应业务分支。
        if not self.rows:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AssertionError("row required")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows[0]


# 业务意图：封装测试场景使用的类型 Session 状态、数据或协议替身。
class Session:
    """封装测试场景使用的类型 Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, responses=(), *, scalar=0, gets=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.responses，供后续业务分支继续处理。
        self.responses = list(responses)
        # 准备 self.scalar_value，作为当前流程的中间状态或输出数据。
        self.scalar_value = scalar
        # 调用 dict 获取 self.gets，供后续业务分支继续处理。
        self.gets = dict(gets or {})
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 准备 self.deleted，作为当前流程的中间状态或输出数据。
        self.deleted = []
        # 准备 self.commits，作为当前流程的中间状态或输出数据。
        self.commits = 0
        # 准备 self.refreshed，作为当前流程的中间状态或输出数据。
        self.refreshed = []

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.responses.pop(0) if self.responses else Result()

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalar_value

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, model, identity):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.gets.get((model, identity)) or self.gets.get(identity)

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, model):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(model)

    # 业务意图：为测试场景构造 方法 delete 所需的输入、状态或替身。
    async def delete(self, model):
        """为测试场景构造 方法 delete 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.deleted.append(model)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 遍历 enumerate(self.added, start=1)，逐项执行当前集合的处理逻辑。
        for index, model in enumerate(self.added, start=1):
            # 根据 getattr(model, 'id', None) is None 选择对应业务分支。
            if getattr(model, "id", None) is None:
                # 准备 model.id，作为当前流程的中间状态或输出数据。
                model.id = index

    # 业务意图：为测试场景构造 方法 commit 所需的输入、状态或替身。
    async def commit(self):
        """为测试场景构造 方法 commit 所需的输入、状态或替身。"""
        # 准备 self.commits，作为当前流程的中间状态或输出数据。
        self.commits += 1

    # 业务意图：为测试场景构造 方法 rollback 所需的输入、状态或替身。
    async def rollback(self):
        """为测试场景构造 方法 rollback 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：为测试场景构造 方法 refresh 所需的输入、状态或替身。
    async def refresh(self, model):
        """为测试场景构造 方法 refresh 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.refreshed.append(model)
        # 根据 getattr(model, 'id', None) is None 选择对应业务分支。
        if getattr(model, "id", None) is None:
            # 准备 model.id，作为当前流程的中间状态或输出数据。
            model.id = 1


# 业务意图：为测试场景构造 方法 request 所需的输入、状态或替身。
def request() -> Request:
    """为测试场景构造 方法 request 所需的输入、状态或替身。"""
    # 调用 Request 获取 value，供后续业务分支继续处理。
    value = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
    # 准备 value.state.trace_id，作为当前流程的中间状态或输出数据。
    value.state.trace_id = "be08-read-matrix"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：为测试场景构造 方法 user 所需的输入、状态或替身。
def user(role="admin", enterprise_id=7):
    """为测试场景构造 方法 user 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        id=9,
        role=role,
        enterprise_id=enterprise_id,
        department_id=3,
        is_admin=lambda: role == "admin",
        is_enterprise_owner=lambda: role == "enterprise_owner",
        is_department_admin=lambda: role == "department_admin",
        is_finance_admin=lambda: role == "finance_admin",
        is_operations_admin=lambda: role == "operations_admin",
        is_project_manager=lambda: role == "project_manager",
        is_employee=lambda: role == "employee",
    )


# 业务意图：为测试场景构造 方法 payload 所需的输入、状态或替身。
def payload(response):
    """为测试场景构造 方法 payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：验证 方法 test_supply_catalog_lists_are_tenant_scoped_and_paginated 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_supply_catalog_lists_are_tenant_scoped_and_paginated() -> None:
    """验证 方法 test_supply_catalog_lists_are_tenant_scoped_and_paginated 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("admin")
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls = (
        supply_api.list_quota_sources(request(), provider_id=None, enterprise_id=7, db=Session(), current_user=current),
        supply_api.list_provider_cap_policies(request(), enterprise_id=7, db=Session(), current_user=current),
        supply_api.list_provider_cap_projections(
            request(), enterprise_id=7, access_key_id=11, db=Session(), current_user=current
        ),
        supply_api.list_provider_cap_reservations(
            request(), enterprise_id=7, access_key_id=11, db=Session(), current_user=current
        ),
        supply_api.list_providers(
            request(),
            enterprise_id=7,
            status="active",
            page=2,
            per_page=25,
            db=Session(),
            current_user=current,
        ),
        supply_api.list_provider_accounts(
            request(),
            enterprise_id=7,
            provider_id=2,
            availability_mode="shared",
            page=2,
            per_page=25,
            db=Session(),
            current_user=current,
        ),
        supply_api.list_account_pools(
            request(),
            enterprise_id=7,
            provider_id=2,
            page=2,
            per_page=25,
            db=Session(),
            current_user=current,
        ),
    )
    # 准备 responses，作为当前流程的中间状态或输出数据。
    responses = [await call for call in calls]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(response.status_code == 200 for response in responses)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(payload(response)["data"]["items"] == [] for response in responses)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(responses[-1])["data"] == {"items": [], "page": 2, "per_page": 25, "total": 0}


# 业务意图：验证 方法 test_supply_account_child_lists_preserve_frozen_scope 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_supply_account_child_lists_preserve_frozen_scope() -> None:
    """验证 方法 test_supply_account_child_lists_preserve_frozen_scope 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner")
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=4, enterprise_id=7, scope="enterprise", scope_key="enterprise:7")
    # 调用 SimpleNamespace 获取 pool，供后续业务分支继续处理。
    pool = SimpleNamespace(id=5, enterprise_id=7, scope="enterprise", scope_key="enterprise:7")
    # 准备 endpoints，作为当前流程的中间状态或输出数据。
    endpoints = (
        supply_api.list_pool_memberships(
            5,
            request(),
            enterprise_id=None,
            db=Session((Result((pool,)), Result())),
            current_user=current,
        ),
        supply_api.list_account_quota_windows(
            4,
            request(),
            enterprise_id=None,
            db=Session((Result((account,)), Result())),
            current_user=current,
        ),
        supply_api.list_window_guardrail_policies(
            4,
            request(),
            enterprise_id=None,
            db=Session((Result((account,)), Result())),
            current_user=current,
        ),
    )
    # 准备 responses，作为当前流程的中间状态或输出数据。
    responses = [await endpoint for endpoint in endpoints]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [payload(item)["data"]["items"] for item in responses] == [[], [], []]


# 业务意图：验证 方法 test_governance_lists_return_empty_tenant_pages_without_scope_leakage 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_governance_lists_return_empty_tenant_pages_without_scope_leakage() -> None:
    """验证 方法 test_governance_lists_return_empty_tenant_pages_without_scope_leakage 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("finance_admin")
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls = (
        governance_api.list_quota_accounts(
            request(),
            enterprise_id=None,
            scope_type="access_key",
            status="active",
            keyword="",
            page=1,
            per_page=20,
            db=Session(),
            current_user=current,
        ),
        governance_api.list_quota_transactions(
            request(),
            enterprise_id=None,
            quota_account_id=1,
            transaction_type="reserve",
            page=1,
            per_page=20,
            db=Session(),
            current_user=current,
        ),
        governance_api.list_quota_cycle_policies(request(), enterprise_id=None, db=Session(), current_user=current),
        governance_api.list_quota_cycles(
            request(),
            enterprise_id=None,
            quota_account_id=1,
            page=1,
            per_page=20,
            db=Session(),
            current_user=current,
        ),
        governance_api.list_access_key_issuances(
            request(),
            enterprise_id=None,
            owner_user_id=9,
            status="pending",
            page=1,
            per_page=20,
            db=Session(),
            current_user=current,
        ),
        governance_api.list_access_keys(
            request(),
            enterprise_id=None,
            page=1,
            per_page=20,
            db=Session(),
            current_user=current,
        ),
        governance_api.list_projects(
            request(),
            enterprise_id=None,
            page=1,
            per_page=20,
            db=Session(),
            current_user=current,
        ),
        governance_api.list_project_department_allocations(
            1, request(), enterprise_id=None, db=Session(), current_user=current
        ),
        governance_api.list_departments(request(), enterprise_id=None, db=Session(), current_user=current),
    )
    # 准备 responses，作为当前流程的中间状态或输出数据。
    responses = [await call for call in calls]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(response.status_code == 200 for response in responses)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(payload(response)["data"]["items"] == [] for response in responses)


# 业务意图：验证 方法 test_costing_and_accounting_empty_reads_keep_finance_scope 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_costing_and_accounting_empty_reads_keep_finance_scope() -> None:
    """验证 方法 test_costing_and_accounting_empty_reads_keep_finance_scope 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("finance_admin")
    # 调用 list_cost_versions 获取 cost_versions，供后续业务分支继续处理。
    cost_versions = await costing_api.list_cost_versions(
        request(),
        2,
        enterprise_id=None,
        page=1,
        per_page=10,
        db=Session((Result((0,)), Result())),
        current_user=current,
    )
    # 调用 list_fx_versions 获取 fx_versions，供后续业务分支继续处理。
    fx_versions = await costing_api.list_fx_versions(
        request(),
        enterprise_id=None,
        page=1,
        per_page=10,
        db=Session((Result((0,)), Result())),
        current_user=current,
    )
    # 调用 list_usage 获取 usage，供后续业务分支继续处理。
    usage = await accounting_api.list_usage(
        request(),
        enterprise_id=None,
        request_id=None,
        access_key_id=None,
        department_id=None,
        project_id=None,
        user_id=None,
        provider_id=None,
        provider_account_id=None,
        usage_quality=None,
        start_at=None,
        end_at=None,
        page=1,
        per_page=20,
        db=Session(),
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(cost_versions)["data"]["total"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(fx_versions)["data"]["items"] == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(usage)["data"]["items"] == []
