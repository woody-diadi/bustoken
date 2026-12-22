"""订阅产品代码的真实 HTTP 校验遵循请求语言，并保留名称中的空格。"""

# 模块说明：实现 test_subscription_product_validation_i18n 的职责、边界和可观察行为。

# 引入当前逻辑所需依赖，保持模块边界清晰。
from collections.abc import Iterator

# 装配 AsyncMock 依赖，使 test_subscription_product_validation_i18n 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.testclient import TestClient

# 装配 pytest 依赖，使 test_subscription_product_validation_i18n 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.accounting.valuation_service，避免在本模块复制其规则
from app.domains.accounting.valuation_service import ValuationConfigurationError

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import subscription_api as api

# 复用真实实现 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import ProviderSubscriptionProduct

# 复用真实实现 app.domains.supply.subscription_schemas，避免在本模块复制其规则
from app.domains.supply.subscription_schemas import SubscriptionProductCreate

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


# 业务意图：挂载真实路由和语言中间件，替换认证及数据库写入以隔离业务数据。
@pytest.fixture
def validation_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, AsyncMock, AsyncMock]]:
    """挂载真实路由和语言中间件，替换认证及数据库写入以隔离业务数据。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 User 获取 current_user，供后续业务分支继续处理。
    current_user = User(id=9, username="test-enterprise", role="enterprise_owner", enterprise_id=7)
    # 调用 AsyncMock 获取 db，供后续业务分支继续处理。
    db = AsyncMock(spec=AsyncSession)
    # 调用 AsyncMock 获取 create_product，供后续业务分支继续处理。
    create_product = AsyncMock(
        return_value=ProviderSubscriptionProduct(
            id=21,
            enterprise_id=7,
            scope="enterprise",
            scope_key="enterprise:7",
            provider_id=1002,
            provider_scope_key="system",
            code="opencode-go",
            name="opencode go",
            status="active",
        )
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.SubscriptionProductService, "create_product", create_product)
    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    application.add_middleware(LanguageMiddleware)
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router)
    # 准备 application.dependency_overrides[api.get_current_user]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_current_user] = lambda: current_user
    # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_db] = lambda: db
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with TestClient(application) as client:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield client, create_product, db


# 业务意图：格式错误显示可读中英文规则，且在进入业务写入前拒绝请求。
@pytest.mark.parametrize("code", ["opencode go", "OpenCode", "1opencode", "产品", "a" * 65, "opencode-go\n"])
@pytest.mark.parametrize("language", [None, "zh-CN", "en"])
def test_invalid_product_code_returns_localized_validation(
    validation_client: tuple[TestClient, AsyncMock, AsyncMock], code: str, language: str | None
) -> None:
    """格式错误显示可读中英文规则，且在进入业务写入前拒绝请求。"""
    # 准备 (client, create_product, db)，作为当前流程的中间状态或输出数据。
    client, create_product, db = validation_client
    # 调用 post 获取 response，供后续业务分支继续处理。
    response = client.post(
        "/api/v1/subscription-products",
        json={"provider_id": 1002, "code": code, "name": "opencode go"},
        headers={"Accept-Language": language} if language else {},
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 422, response.text
    # 准备 error，作为当前流程的中间状态或输出数据。
    error = response.json()["detail"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error["loc"] == ["body", "code"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("Product code" if language == "en" else "产品代码") in error["msg"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error["msg"] == get_message("SUBSCRIPTION_PRODUCT_CODE_INVALID", lang=language)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error["type"] == "subscription_product_code_invalid"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "String should match pattern" not in response.text
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    create_product.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    db.commit.assert_not_awaited()


# 业务意图：产品代码作为标识符校验，显示名称仍允许空格。
def test_valid_code_keeps_spaces_in_the_product_name(
    validation_client: tuple[TestClient, AsyncMock, AsyncMock],
) -> None:
    """产品代码作为标识符校验，显示名称仍允许空格。"""
    # 准备 (client, create_product, db)，作为当前流程的中间状态或输出数据。
    client, create_product, db = validation_client
    # 调用 post 获取 response，供后续业务分支继续处理。
    response = client.post(
        "/api/v1/subscription-products",
        json={"provider_id": 1002, "code": "opencode-go", "name": "opencode go"},
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 201, response.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["name"] == "opencode go"
    # 准备 call，作为当前流程的中间状态或输出数据。
    call = create_product.await_args
    # 保证内部不变量成立，避免无效状态继续传播。
    assert call is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert call.kwargs["code"] == "opencode-go"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert call.kwargs["name"] == "opencode go"
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    db.commit.assert_awaited_once()


# 业务意图：有效字符和长度边界与既有接口契约一致。
@pytest.mark.parametrize("code", ["a", "opencode-go", "opencode_go", "opencode.go", "opencode9", "a" * 64])
def test_valid_code_contract_is_unchanged(code: str) -> None:
    """有效字符和长度边界与既有接口契约一致。"""
    # 调用 SubscriptionProductCreate 获取 product，供后续业务分支继续处理。
    product = SubscriptionProductCreate(provider_id=1002, code=code, name="opencode go", )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert product.code == code
    # 保证内部不变量成立，避免无效状态继续传播。
    assert SubscriptionProductCreate.model_json_schema()["properties"]["code"]["pattern"] == r"^[a-z][a-z0-9_.-]{0,63}$"


# 业务意图：REQUEST/CREDITS 发布保留配置错误的状态码，实际 HTTP 返回对应语言而非原始错误码。
@pytest.mark.parametrize("language", ["zh-CN", "en"])
@pytest.mark.parametrize(
    "error_code",
    ["quota_eq_conversion_rate_missing", "quota_eq_conversion_rate_ambiguous", "quota_eq_valuation_policy_missing"],
)
def test_governance_publication_configuration_errors_follow_request_language(
    validation_client: tuple[TestClient, AsyncMock, AsyncMock],
    monkeypatch: pytest.MonkeyPatch,
    language: str,
    error_code: str,
) -> None:
    """REQUEST/CREDITS 发布保留配置错误的状态码，实际 HTTP 返回对应语言而非原始错误码。"""
    # 准备 (client, _, db)，作为当前流程的中间状态或输出数据。
    client, _, db = validation_client
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.SubscriptionProductService, "product", AsyncMock())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.SubscriptionProductService, "product_version", AsyncMock())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        api.SubscriptionProductService,
        "publish_version",
        AsyncMock(side_effect=ValuationConfigurationError(error_code, status_code=503)),
    )
    # 调用 post 获取 result，供后续业务分支继续处理。
    result = client.post(
        "/api/v1/subscription-products/21/versions/31/publish", json={}, headers={"Accept-Language": language}
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status_code == 503, result.text
    # 调用 json 获取 error，供后续业务分支继续处理。
    error = result.json()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error["data"]["error_code"] == error_code
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error["message"] == get_message(error_code.upper(), lang=language)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error["message"] not in (error_code, error_code.upper(), error_code.replace("_", " "))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error["message"].isascii() == (language == "en")
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    db.rollback.assert_awaited_once()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    db.commit.assert_not_awaited()
