"""Platform metadata and enterprise rate-catalog publication workflows."""

# 模块说明：实现 test_be08_rate_catalog_workflows 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 test_be08_rate_catalog_workflows 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 test_be08_rate_catalog_workflows 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_be08_rate_catalog_workflows 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_be08_rate_catalog_workflows 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql import visitors

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql.elements import BinaryExpression

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import rate_api as api

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import ALIAS_NORMALIZATION_VERSION, USAGE_NORMALIZATION_VERSION

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import (
    QuotaEqModelRate,
    QuotaEqRateCatalog,
)

# 复用真实实现 app.domains.accounting.rate_schemas，避免在本模块复制其规则
from app.domains.accounting.rate_schemas import CatalogRateRead, RateCatalogCreate, RateCatalogRead

# 复用真实实现 app.domains.accounting.valuation_models，避免在本模块复制其规则
from app.domains.accounting.valuation_models import (
    QuotaEqValuationPolicy,
)

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session, request, user


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 payload 所需的输入、状态或替身。
def payload(response):
    """为测试场景构造 方法 payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：Return literal equality predicates from a SQLAlchemy statement.
def _bound_values(statement: object) -> dict[str, object]:
    """Return literal equality predicates from a SQLAlchemy statement."""
    # 调用 getattr 获取 whereclause，供后续业务分支继续处理。
    whereclause = getattr(statement, "whereclause", None)
    # 根据 whereclause is None 选择对应业务分支。
    if whereclause is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {}
    # 准备 values，作为当前流程的中间状态或输出数据。
    values: dict[str, object] = {}
    # 遍历 visitors.iterate(whereclause)，逐项执行当前集合的处理逻辑。
    for criterion in visitors.iterate(whereclause):
        # 根据 isinstance(criterion, BinaryExpression) 选择对应业务分支。
        if isinstance(criterion, BinaryExpression):
            # 调用 getattr 获取 key，供后续业务分支继续处理。
            key = getattr(criterion.left, "key", None)
            # 根据 key and hasattr(criterion.right, 'value') 选择对应业务分支。
            if key and hasattr(criterion.right, "value"):
                # 准备 values[key]，作为当前流程的中间状态或输出数据。
                values[key] = criterion.right.value
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return values


# 业务意图：Execute catalog statements against overlapping in-memory enterprise rows.
class EnterpriseCatalogSession(Session):
    """Execute catalog statements against overlapping in-memory enterprise rows."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(
        self,
        *,
        catalogs=(),
        rates=(),
        profiles=None,
        dimensions=(),
        valuation_policy=None,
        conversion_rates=(),
    ) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 tuple 获取 catalog_rows，供后续业务分支继续处理。
        catalog_rows = tuple(catalogs)
        # 准备 gets，作为当前流程的中间状态或输出数据。
        gets = {(QuotaEqRateCatalog, row.id): row for row in catalog_rows}
        # 调用 update 完成当前阶段的外部交互或状态处理。
        gets.update(profiles or {})
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(gets=gets)
        # 准备 self.catalogs，作为当前流程的中间状态或输出数据。
        self.catalogs = catalog_rows
        # 调用 tuple 获取 self.rates，供后续业务分支继续处理。
        self.rates = tuple(rates)
        # 调用 tuple 获取 self.dimensions，供后续业务分支继续处理。
        self.dimensions = tuple(dimensions)
        # 准备 self.valuation_policy，作为当前流程的中间状态或输出数据。
        self.valuation_policy = valuation_policy or QuotaEqValuationPolicy(
            id=1,
            quota_eq_currency="CNY",
        )
        # 调用 tuple 获取 self.conversion_rates，供后续业务分支继续处理。
        self.conversion_rates = tuple(conversion_rates)
        # 准备 self.statements，作为当前流程的中间状态或输出数据。
        self.statements: list[object] = []

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.statements.append(statement)
        # 调用 getattr 获取 table_name，供后续业务分支继续处理。
        table_name = getattr(statement._raw_columns[0], "name", None)
        # 调用 _bound_values 获取 bound，供后续业务分支继续处理。
        bound = _bound_values(statement)
        # 根据 table_name == 'quota_eq_rate_catalogs' 选择对应业务分支。
        if table_name == "quota_eq_rate_catalogs":
            # 准备 rows，作为当前流程的中间状态或输出数据。
            rows = self.catalogs
        # 根据 table_name == 'quota_eq_model_rates' 选择对应业务分支。
        elif table_name == "quota_eq_model_rates":
            # 准备 rows，作为当前流程的中间状态或输出数据。
            rows = self.rates
        # 根据 table_name == 'canonical_model_billing_dimensions' 选择对应业务分支。
        elif table_name == "canonical_model_billing_dimensions":
            # 准备 rows，作为当前流程的中间状态或输出数据。
            rows = self.dimensions
        # 根据 table_name == 'quota_eq_valuation_policies' 选择对应业务分支。
        elif table_name == "quota_eq_valuation_policies":
            # 准备 rows，作为当前流程的中间状态或输出数据。
            rows = (self.valuation_policy,)
        # 根据 table_name == 'quota_eq_conversion_rate_versions' 选择对应业务分支。
        elif table_name == "quota_eq_conversion_rate_versions":
            # 准备 rows，作为当前流程的中间状态或输出数据。
            rows = self.conversion_rates
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return Result()
        # 遍历 ('enterprise_id', 'id', 'catalog_id', 'billing_profile_id')，逐项执行当前集合的处理逻辑。
        for key in ("enterprise_id", "id", "catalog_id", "billing_profile_id"):
            # 根据 key in bound 选择对应业务分支。
            if key in bound:
                # 调用 tuple 获取 rows，供后续业务分支继续处理。
                rows = tuple(row for row in rows if getattr(row, key) == bound[key])
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Result(rows)

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.statements.append(statement)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0


# 业务意图：Record catalog locking and child persistence order.
class LockOrderCatalogSession(EnterpriseCatalogSession):
    """Record catalog locking and child persistence order."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, **kwargs) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(**kwargs)
        # 准备 self.events，作为当前流程的中间状态或输出数据。
        self.events: list[str] = []

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 根据 getattr(statement._raw_columns[0], 'name', None) == 'quota_eq_rate_catalogs' 选择对应业务分支。
        if getattr(statement._raw_columns[0], "name", None) == "quota_eq_rate_catalogs":
            # 准备 lock_state，作为当前流程的中间状态或输出数据。
            lock_state = "lock" if statement._for_update_arg is not None else "read"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.events.append(f"catalog:{lock_state}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await super().execute(statement)

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, model):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 根据 isinstance(model, QuotaEqModelRate) 选择对应业务分支。
        if isinstance(model, QuotaEqModelRate):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.events.append("rate:add")
        # 调用 add 完成当前阶段的外部交互或状态处理。
        super().add(model)


# 业务意图：Expose the current catalog state only to a locking read.
class ConcurrentCatalogTransitionSession(LockOrderCatalogSession):
    """Expose the current catalog state only to a locking read."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, transition_status: str, **kwargs) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(**kwargs)
        # 准备 self.transition_status，作为当前流程的中间状态或输出数据。
        self.transition_status = transition_status

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 根据 getattr(statement._raw_columns[0], 'name', None) == 'quota_eq_rate_catalogs' and… 选择对应业务分支。
        if (
            getattr(statement._raw_columns[0], "name", None) == "quota_eq_rate_catalogs"
            and statement._for_update_arg is not None
        ):
            # 遍历 self.catalogs，逐项执行当前集合的处理逻辑。
            for catalog in self.catalogs:
                # 准备 catalog.status，作为当前流程的中间状态或输出数据。
                catalog.status = self.transition_status
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await super().execute(statement)


# 业务意图：Issue a real ASGI request through routing, validation, and language middleware.
async def endpoint_request(
    current_user,
    db,
    method: str,
    path: str,
    *,
    json_body: dict | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    """Issue a real ASGI request through routing, validation, and language middleware."""
    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    application.add_middleware(LanguageMiddleware)
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router)

    # 业务意图：为测试场景构造 方法 override_user 所需的输入、状态或替身。
    async def override_user():
        """为测试场景构造 方法 override_user 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return current_user

    # 业务意图：为测试场景构造 方法 override_db 所需的输入、状态或替身。
    async def override_db():
        """为测试场景构造 方法 override_db 所需的输入、状态或替身。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield db

    # 准备 application.dependency_overrides[api.get_current_user]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_current_user] = override_user
    # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_db] = override_db
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await client.request(
            method,
            path,
            json=json_body,
            headers=headers,
        )


# 业务意图：A profile created using HTTP defaults can be resolved by the gateway.


# 业务意图：验证 方法 test_create_model_profile_dimension_and_publish_profile 覆盖的业务场景、约束条件和异常边界。








# 业务意图：验证 方法 test_catalog_list_returns_only_authenticated_enterprise_rows 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_catalog_list_returns_only_authenticated_enterprise_rows() -> None:
    """验证 方法 test_catalog_list_returns_only_authenticated_enterprise_rows 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 QuotaEqRateCatalog 获取 own，供后续业务分支继续处理。
    own = QuotaEqRateCatalog(
        quota_eq_currency="CNY",
        id=7,
        enterprise_id=7,
        catalog_code="enterprise-quota-eq",
        version_no=1,
        name="Enterprise Seven",
        source_type="official",
        status="draft",
        effective_from=NOW,
    )
    # 调用 QuotaEqRateCatalog 获取 foreign，供后续业务分支继续处理。
    foreign = QuotaEqRateCatalog(
        quota_eq_currency="CNY",
        id=8,
        enterprise_id=8,
        catalog_code="enterprise-quota-eq",
        version_no=1,
        name="Enterprise Eight",
        source_type="official",
        status="draft",
        effective_from=NOW,
    )
    # 调用 endpoint_request 获取 response，供后续业务分支继续处理。
    response = await endpoint_request(
        user("finance_admin", enterprise_id=7),
        EnterpriseCatalogSession(catalogs=(own, foreign)),
        "GET",
        "/api/v1/quota-eq-rate-catalogs",
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [(row["enterprise_id"], row["id"]) for row in response.json()["data"]["items"]] == [(7, 7)]






# 业务意图：验证 方法 test_read_only_rate_list_does_not_lock_catalog_parent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_read_only_rate_list_does_not_lock_catalog_parent() -> None:
    """验证 方法 test_read_only_rate_list_does_not_lock_catalog_parent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 QuotaEqRateCatalog 获取 catalog，供后续业务分支继续处理。
    catalog = QuotaEqRateCatalog(
        quota_eq_currency="CNY",
        id=1,
        enterprise_id=7,
        catalog_code="enterprise-quota-eq",
        version_no=1,
        name="Enterprise Seven",
        source_type="official",
        status="draft",
        effective_from=NOW,
    )
    # 调用 EnterpriseCatalogSession 获取 session，供后续业务分支继续处理。
    session = EnterpriseCatalogSession(catalogs=(catalog,))

    # 调用 list_catalog_rates 获取 response，供后续业务分支继续处理。
    response = await api.list_catalog_rates(
        catalog.id,
        request(),
        enterprise_id=7,
        page=1,
        per_page=50,
        db=session,
        current_user=user("enterprise_owner", enterprise_id=7),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.statements[0]._for_update_arg is None


# 业务意图：验证 方法 test_catalog_idor_returns_same_404_as_unknown_id 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_catalog_idor_returns_same_404_as_unknown_id() -> None:
    """验证 方法 test_catalog_idor_returns_same_404_as_unknown_id 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 QuotaEqRateCatalog 获取 foreign，供后续业务分支继续处理。
    foreign = QuotaEqRateCatalog(
        quota_eq_currency="CNY",
        id=8,
        enterprise_id=8,
        catalog_code="enterprise-quota-eq",
        version_no=1,
        name="Enterprise Eight",
        source_type="official",
        status="draft",
        effective_from=NOW,
    )
    # 调用 endpoint_request 获取 cross_tenant，供后续业务分支继续处理。
    cross_tenant = await endpoint_request(
        user("enterprise_owner", enterprise_id=7),
        EnterpriseCatalogSession(catalogs=(foreign,)),
        "GET",
        "/api/v1/quota-eq-rate-catalogs/8/rates?enterprise_id=7",
    )
    # 调用 endpoint_request 获取 unknown，供后续业务分支继续处理。
    unknown = await endpoint_request(
        user("enterprise_owner", enterprise_id=7),
        EnterpriseCatalogSession(),
        "GET",
        "/api/v1/quota-eq-rate-catalogs/999/rates?enterprise_id=7",
    )

    # 业务意图：为测试场景构造 方法 error_identity 所需的输入、状态或替身。
    def error_identity(response: httpx.Response) -> tuple[int, str, str]:
        """为测试场景构造 方法 error_identity 所需的输入、状态或替身。"""
        # 调用 json 获取 body，供后续业务分支继续处理。
        body = response.json()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response.status_code, body["data"]["error_code"], body["message"]

    # 保证内部不变量成立，避免无效状态继续传播。
    assert error_identity(cross_tenant) == error_identity(unknown)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error_identity(unknown)[:2] == (404, "quota_eq_catalog_not_found")




# 业务意图：验证 方法 test_admin_catalog_request_requires_explicit_enterprise_in_english 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_admin_catalog_request_requires_explicit_enterprise_in_english() -> None:
    """验证 方法 test_admin_catalog_request_requires_explicit_enterprise_in_english 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 endpoint_request 获取 response，供后续业务分支继续处理。
    response = await endpoint_request(
        user("admin", enterprise_id=None),
        EnterpriseCatalogSession(),
        "GET",
        "/api/v1/quota-eq-rate-catalogs",
        headers={"Accept-Language": "en"},
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["error_code"] == "enterprise_scope_required"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["message"] == "Please select system scope or a specific enterprise"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["message"] != "enterprise_scope_required"


# 业务意图：验证 方法 test_admin_create_rejects_non_strict_body_enterprise_identity 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("enterprise_id", [True, 1.0, "1"])
async def test_admin_create_rejects_non_strict_body_enterprise_identity(
    enterprise_id: object,
) -> None:
    """验证 方法 test_admin_create_rejects_non_strict_body_enterprise_identity 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 EnterpriseCatalogSession 获取 session，供后续业务分支继续处理。
    session = EnterpriseCatalogSession()

    # 调用 endpoint_request 获取 response，供后续业务分支继续处理。
    response = await endpoint_request(
        user("admin", enterprise_id=None),
        session,
        "POST",
        "/api/v1/quota-eq-rate-catalogs",
        json_body={
            "enterprise_id": enterprise_id,
            "catalog_code": "enterprise-quota-eq",
            "name": "Invalid Enterprise Identity",
            "source_type": "official",
            "effective_from": NOW.isoformat(),
        },
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 422
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.added == []


# 业务意图：验证 方法 test_admin_query_enterprise_identity_keeps_normal_string_parsing 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_admin_query_enterprise_identity_keeps_normal_string_parsing() -> None:
    """验证 方法 test_admin_query_enterprise_identity_keeps_normal_string_parsing 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 endpoint_request 获取 response，供后续业务分支继续处理。
    response = await endpoint_request(
        user("admin", enterprise_id=None),
        EnterpriseCatalogSession(),
        "GET",
        "/api/v1/quota-eq-rate-catalogs?enterprise_id=7",
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200


# 业务意图：验证 方法 test_non_admin_cannot_override_catalog_enterprise_in_query_or_body 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_non_admin_cannot_override_catalog_enterprise_in_query_or_body() -> None:
    """验证 方法 test_non_admin_cannot_override_catalog_enterprise_in_query_or_body 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner", enterprise_id=7)
    # 调用 endpoint_request 获取 query_response，供后续业务分支继续处理。
    query_response = await endpoint_request(
        current,
        EnterpriseCatalogSession(),
        "GET",
        "/api/v1/quota-eq-rate-catalogs?enterprise_id=8",
    )
    # 调用 endpoint_request 获取 body_response，供后续业务分支继续处理。
    body_response = await endpoint_request(
        current,
        EnterpriseCatalogSession(),
        "POST",
        "/api/v1/quota-eq-rate-catalogs",
        json_body={
            "enterprise_id": 8,
            "name": "Forbidden Override",
        },
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert query_response.status_code == 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert query_response.json()["data"]["error_code"] == "enterprise_scope_forbidden"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body_response.status_code == 403
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body_response.json()["data"]["error_code"] == "enterprise_scope_forbidden"






# 业务意图：验证 方法 test_create_and_publish_normalized_model_alias 覆盖的业务场景、约束条件和异常边界。


# 业务意图：验证 方法 test_platform_metadata_service_rejects_non_admin_before_lock_or_mutation 覆盖的业务场景、约束条件和异常边界。


# 业务意图：验证 方法 test_non_admin_platform_metadata_writes_remain_forbidden 覆盖的业务场景、约束条件和异常边界。




# 业务意图：验证 方法 test_catalog_schemas_expose_validated_enterprise_identity 覆盖的业务场景、约束条件和异常边界。
def test_catalog_schemas_expose_validated_enterprise_identity() -> None:
    """验证 方法 test_catalog_schemas_expose_validated_enterprise_identity 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 model_validate 获取 body，供后续业务分支继续处理。
    body = RateCatalogCreate.model_validate(
        {
            "enterprise_id": 7,
            "name": "Enterprise Seven",
        }
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert body.enterprise_id == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert RateCatalogRead.model_fields["enterprise_id"].is_required()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert CatalogRateRead.model_fields["enterprise_id"].is_required()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 model_validate 完成当前阶段的外部交互或状态处理。
        RateCatalogCreate.model_validate(
            {
                "enterprise_id": 0,
                "name": "Invalid Enterprise",
            }
        )


# 业务意图：验证 方法 test_catalog_not_found_has_explicit_http_status 覆盖的业务场景、约束条件和异常边界。
def test_catalog_not_found_has_explicit_http_status() -> None:
    """验证 方法 test_catalog_not_found_has_explicit_http_status 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _rate_error 获取 response，供后续业务分支继续处理。
    response = api._rate_error(
        request(),
        api.RatePublicationError("quota_eq_catalog_not_found"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 404


# 业务意图：验证 方法 test_enterprise_catalog_errors_are_localized 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    "code",
    [
        "enterprise_scope_required",
        "enterprise_scope_forbidden",
        "quota_eq_catalog_not_found",
        "quota_eq_catalog_effective_interval_overlap",
        "quota_eq_catalog_enterprise_mismatch",
        "quota_eq_rate_catalog_unavailable",
    ],
)
def test_enterprise_catalog_errors_are_localized(code: str) -> None:
    """验证 方法 test_enterprise_catalog_errors_are_localized 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert get_message(code.upper(), lang="zh-CN") != code.upper()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert get_message(code.upper(), lang="en") != code.upper()


# 验证 replaced_global_metadata_endpoints_are_absent 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("path",["/canonical-models","/canonical-model-billing-profiles","/model-aliases"])
async def test_replaced_global_metadata_endpoints_are_absent(path):
    # 保留 result 的实际执行结果，供 replaced_global_metadata_endpoints_are_absent 核对行为
    result = await endpoint_request(user("admin", enterprise_id=None),EnterpriseCatalogSession(),"POST","/api/v1"+path,json_body={})
    # 核对 result.status_code 满足 replaced_global_metadata_endpoints_are_absent 的预期契约
    assert result.status_code == 404

# 验证 admin_cannot_write_enterprise_collection_even_with_explicit_scope 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_admin_cannot_write_enterprise_collection_even_with_explicit_scope():
    # 为 admin_cannot_write_enterprise_collection_even_with_explicit_scope 准备 session 场景数据
    session = EnterpriseCatalogSession()
    # 保留 result 的实际执行结果，供 admin_cannot_write_enterprise_collection_even_with_explicit_scope 核对行为
    result = await endpoint_request(user("admin",enterprise_id=None),session,"POST","/api/v1/model-collections",
        json_body={"enterprise_id":7,"display_name":"forbidden","aliases":["same"],"prices":{}})
    # 核对 result.status_code 满足 admin_cannot_write_enterprise_collection_even_with_explicit_scope 的预期契约
    assert result.status_code == 403
    # 核对 session.added 满足 admin_cannot_write_enterprise_collection_even_with_explicit_scope 的预期契约
    assert session.added == []
