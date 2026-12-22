"""
Token 黑名单模块，定义 TokenBlacklist 模型，映射数据库中的 token_blacklist 表。

该模型用于存储已注销的 JWT Token，实现 Token 的即时失效功能。当用户注销登录
或管理员强制使 Token 失效时，Token 的唯一标识（jti）被加入黑名单。后续 API
请求在验证 Token 时会检查黑名单，如果 jti 存在于黑名单中则拒绝访问。
过期的黑名单记录可定期清理。

字段说明：
    - jti: Token 的唯一标识（JTI），全局唯一
    - user_id: 用户ID
    - expires_at: Token 过期时间
    - token_type: Token 类型（access/refresh）
    - token_family: Token 家族ID，用于 Refresh Token 轮换检测
    - used_at: Token 使用时间（轮换标记）
"""

# 模块说明：实现 token_blacklist 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 token_blacklist 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import DateTime, ForeignKey, Integer, String, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base


# 业务意图：Token 黑名单模型，映射数据库中的 token_blacklist 表。
class TokenBlacklist(Base):
    """
    Token 黑名单模型，映射数据库中的 token_blacklist 表。

    该模型用于存储已注销的 JWT Token，实现 Token 的即时失效功能。当用户注销登录
    或管理员强制使 Token 失效时，Token 的唯一标识（jti）被加入黑名单。后续的 API
    请求在验证 Token 时会检查黑名单，如果 Token 的 jti 存在于黑名单中则拒绝访问。
    每条黑名单记录包含用户 ID（user_id）和 Token 的过期时间（expires_at），
    用于定期清理已过期的黑名单记录。jti 字段具有唯一约束，确保同一个 Token 不会被
    重复加入黑名单。

    支持 Refresh Token 轮换检测：
    - token_type: 区分 access/refresh Token
    - token_family: 同一登录会话的 Token 家族 ID，用于检测异常轮换
    - used_at: Refresh Token 使用标记，用于轮换逻辑
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "token_blacklist"
    # SQLAlchemy 接受末项为表选项的元组，避免覆盖基类注解为 ClassVar。
    __table_args__ = ({"comment": "Token黑名单表 - 存储已注销的JWT Token"},)

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    # 调用 mapped_column 获取 jti，供后续业务分支继续处理。
    jti: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True, comment="Token JTI，唯一")
    # 调用 mapped_column 获取 user_id，供后续业务分支继续处理。
    user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="用户ID",
    )
    # 调用 mapped_column 获取 expires_at，供后续业务分支继续处理。
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, comment="Token 过期时间")

    # Refresh Token 轮换相关字段
    token_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default="access", comment="Token类型: access/refresh"
    )
    # 调用 mapped_column 获取 token_family，供后续业务分支继续处理。
    token_family: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True, comment="Token家族ID，用于轮换检测"
    )
    # 调用 mapped_column 获取 used_at，供后续业务分支继续处理。
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="Token使用时间（轮换标记）")

    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
