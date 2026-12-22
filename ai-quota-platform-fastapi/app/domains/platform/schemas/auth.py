"""
============================================
认证鉴权 Pydantic 模型定义模块
============================================

本模块定义了与用户认证和令牌管理相关的请求/响应数据结构，包括：
    - 登录请求：用户提交的身份凭证
    - 令牌响应：认证成功后返回的 JWT Token 信息

认证模块使用 JWT（JSON Web Token）实现无状态鉴权，
客户端在登录成功后获取 access_token，后续请求在 HTTP Header 中携带
Authorization: Bearer <token> 来访问受保护的 API 接口。

使用方式：
    from app.domains.platform.schemas.auth import LoginRequest, TokenResponse
    login_data = LoginRequest(username='admin', password='secret')
"""

# 模块说明：实现 auth 的职责、边界和可观察行为。

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, Field, model_validator


# 业务意图：用户登录请求模型。
class LoginRequest(BaseModel):
    """
    用户登录请求模型。

    用于用户登录认证时提交身份凭证，包含用户名和密码两个必填字段。
    该模型适用于所有用户的登录入口（包括管理员、企业主、员工等）。

    字段说明：
        - username: 用户登录名，字符串类型，必填
        - password: 用户登录密码，字符串类型，必填

    安全说明：
        - 密码在传输过程中应使用 HTTPS 加密
        - 服务端对密码进行哈希存储和比对，不保存明文
    """

    # 调用 Field 获取 username，供后续业务分支继续处理。
    username: str = Field(..., min_length=1, max_length=50)
    # 调用 Field 获取 password，供后续业务分支继续处理。
    password: str = Field(..., min_length=1, max_length=128)


# 业务意图：令牌响应模型。
class TokenResponse(BaseModel):
    """
    令牌响应模型。

    用户登录成功后返回的 JWT 令牌信息，包含访问令牌和令牌类型。
    客户端应将该令牌在后续请求中通过 Authorization 请求头发送。

    字段说明：
        - access_token: JWT 访问令牌字符串，客户端需妥善保存
        - token_type: 令牌类型标识，固定为 'bearer'，表示 Bearer 认证方案

    使用示例：
        客户端在请求头中添加：Authorization: Bearer <access_token>
    """

    # 调用 Field 获取 access_token，供后续业务分支继续处理。
    access_token: str = Field(..., max_length=2048)
    # 调用 Field 获取 token_type，供后续业务分支继续处理。
    token_type: str = Field("bearer", max_length=20)


# 业务意图：修改密码请求模型.
class ChangePasswordRequest(BaseModel):
    """修改密码请求模型."""

    # 调用 Field 获取 old_password，供后续业务分支继续处理。
    old_password: str = Field(..., min_length=1, max_length=128, description="当前密码")
    # 调用 Field 获取 new_password，供后续业务分支继续处理。
    new_password: str = Field(..., min_length=8, max_length=128, description="新密码")


# 业务意图：重置登录锁定请求模型.
class ResetLockRequest(BaseModel):
    """重置登录锁定请求模型."""

    # 调用 Field 获取 user_id，供后续业务分支继续处理。
    user_id: int = Field(..., gt=0, description="目标用户ID")


# 业务意图：Authorization code and opaque state returned by an enterprise IdP.
class OAuthCallbackRequest(BaseModel):
    """Authorization code and opaque state returned by an enterprise IdP."""

    # 调用 Field 获取 code，供后续业务分支继续处理。
    code: str = Field(..., min_length=1, max_length=4096)
    # 调用 Field 获取 state，供后续业务分支继续处理。
    state: str = Field(..., min_length=20, max_length=8192)


# 业务意图：OAuth-only enterprise SSO provider configuration.
class SSOConfigCreateRequest(BaseModel):
    """OAuth-only enterprise SSO provider configuration."""

    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(None, gt=0)
    # 调用 Field 获取 code，供后续业务分支继续处理。
    code: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    # 调用 Field 获取 name，供后续业务分支继续处理。
    name: str = Field(..., min_length=1, max_length=128)
    # 调用 Field 获取 client_id，供后续业务分支继续处理。
    client_id: str = Field(..., min_length=1, max_length=255)
    # 调用 Field 获取 client_secret，供后续业务分支继续处理。
    client_secret: str | None = Field(None, max_length=2048)
    # 调用 Field 获取 scopes，供后续业务分支继续处理。
    scopes: str = Field("openid profile email", min_length=1, max_length=512)
    # 调用 Field 获取 redirect_uri，供后续业务分支继续处理。
    redirect_uri: str = Field(..., min_length=8, max_length=1024)
    # 调用 Field 获取 issuer_url，供后续业务分支继续处理。
    issuer_url: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 discovery_url，供后续业务分支继续处理。
    discovery_url: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 authorization_endpoint，供后续业务分支继续处理。
    authorization_endpoint: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 token_endpoint，供后续业务分支继续处理。
    token_endpoint: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 userinfo_endpoint，供后续业务分支继续处理。
    userinfo_endpoint: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 jwks_uri，供后续业务分支继续处理。
    jwks_uri: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 subject_claim，供后续业务分支继续处理。
    subject_claim: str = Field("sub", min_length=1, max_length=64)
    # 调用 Field 获取 email_claim，供后续业务分支继续处理。
    email_claim: str = Field("email", min_length=1, max_length=64)
    # 准备 enabled，作为当前流程的中间状态或输出数据。
    enabled: bool = True
    # SSO 可以信任外部认证，但缺省保持本地已绑定 2FA 的现有安全策略。
    require_two_factor: bool = Field(True, strict=True)
    # 调用 Field 获取 priority，供后续业务分支继续处理。
    priority: int = Field(0, ge=0, le=1000)

    # 业务意图：确保 SSO 配置至少提供发现地址或完整的显式端点对。
    @model_validator(mode="after")
    def validate_endpoints(self):
        """确保 SSO 配置至少提供发现地址或完整的显式端点对。"""
        # 调用 bool 获取 has_discovery，供后续业务分支继续处理。
        has_discovery = bool(self.discovery_url or self.issuer_url)
        # 调用 bool 获取 has_explicit，供后续业务分支继续处理。
        has_explicit = bool(self.authorization_endpoint and self.token_endpoint)
        # 根据 not has_discovery and (not has_explicit) 选择对应业务分支。
        if not has_discovery and not has_explicit:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("issuer/discovery or authorization+token endpoints are required")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self


# 业务意图：Partial update for an enterprise OAuth provider.
class SSOConfigUpdateRequest(BaseModel):
    """Partial update for an enterprise OAuth provider."""

    # 调用 Field 获取 name，供后续业务分支继续处理。
    name: str | None = Field(None, min_length=1, max_length=128)
    # 调用 Field 获取 client_id，供后续业务分支继续处理。
    client_id: str | None = Field(None, min_length=1, max_length=255)
    # 调用 Field 获取 client_secret，供后续业务分支继续处理。
    client_secret: str | None = Field(None, max_length=2048)
    # 准备 clear_client_secret，作为当前流程的中间状态或输出数据。
    clear_client_secret: bool = False
    # 调用 Field 获取 scopes，供后续业务分支继续处理。
    scopes: str | None = Field(None, min_length=1, max_length=512)
    # 调用 Field 获取 redirect_uri，供后续业务分支继续处理。
    redirect_uri: str | None = Field(None, min_length=8, max_length=1024)
    # 调用 Field 获取 issuer_url，供后续业务分支继续处理。
    issuer_url: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 discovery_url，供后续业务分支继续处理。
    discovery_url: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 authorization_endpoint，供后续业务分支继续处理。
    authorization_endpoint: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 token_endpoint，供后续业务分支继续处理。
    token_endpoint: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 userinfo_endpoint，供后续业务分支继续处理。
    userinfo_endpoint: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 jwks_uri，供后续业务分支继续处理。
    jwks_uri: str | None = Field(None, max_length=1024)
    # 调用 Field 获取 subject_claim，供后续业务分支继续处理。
    subject_claim: str | None = Field(None, min_length=1, max_length=64)
    # 调用 Field 获取 email_claim，供后续业务分支继续处理。
    email_claim: str | None = Field(None, min_length=1, max_length=64)
    # 准备 enabled，作为当前流程的中间状态或输出数据。
    enabled: bool | None = None
    # 省略不修改策略；不把字符串 false 或数字隐式解释为关闭二次验证。
    require_two_factor: bool | None = Field(None, strict=True)
    # 调用 Field 获取 priority，供后续业务分支继续处理。
    priority: int | None = Field(None, ge=0, le=1000)
