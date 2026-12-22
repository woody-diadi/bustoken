"""覆盖测试模块 test oauth2 client 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_oauth2_client 的职责、边界和可观察行为。
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_oauth2_client 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.platform.services.oauth2_client，避免在本模块复制其规则
from app.domains.platform.services.oauth2_client import OAuth2Client, OAuth2Config, OAuth2Error


# 业务意图：为测试场景构造 方法 oauth_client 所需的输入、状态或替身。
def oauth_client() -> OAuth2Client:
    """为测试场景构造 方法 oauth_client 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return OAuth2Client(
        OAuth2Config(
            client_id="client",
            client_secret=None,
            scopes="openid",
            redirect_uri="https://app.example.com/callback",
        )
    )


# 业务意图：验证 方法 test_oauth_endpoint_must_be_in_global_allowlist 覆盖的业务场景、约束条件和异常边界。
def test_oauth_endpoint_must_be_in_global_allowlist(monkeypatch):
    """验证 方法 test_oauth_endpoint_must_be_in_global_allowlist 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("app.domains.platform.services.oauth2_client.settings.OAUTH_ALLOWED_HOSTS", "idp.example.com")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        "app.domains.platform.services.oauth2_client.socket.getaddrinfo",
        lambda *args, **kwargs: [(2, 1, 6, "", ("8.8.8.8", 0))],
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert OAuth2Client._validate_https_url("https://idp.example.com/token", "token_endpoint")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error):
        # 调用 _validate_https_url 完成当前阶段的外部交互或状态处理。
        OAuth2Client._validate_https_url("https://attacker.example/token", "token_endpoint")


# 业务意图：验证 方法 test_token_request_revalidates_endpoint_before_network_access 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_token_request_revalidates_endpoint_before_network_access(monkeypatch):
    """验证 方法 test_token_request_revalidates_endpoint_before_network_access 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("app.domains.platform.services.oauth2_client.settings.OAUTH_ALLOWED_HOSTS", "idp.example.com")
    # 调用 AsyncMock 获取 http_client，供后续业务分支继续处理。
    http_client = AsyncMock()

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(OAuth2Error):
        # 调用 _token_request 完成当前阶段的外部交互或状态处理。
        await oauth_client()._token_request(http_client, "https://attacker.example/token", {})

    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    http_client.post.assert_not_awaited()
