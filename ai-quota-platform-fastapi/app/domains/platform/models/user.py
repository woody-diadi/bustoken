"""
用户模块,定义 User 模型,映射数据库中的 users 表.

该模型是系统的核心用户实体,支持多企业架构下的用户隔离管理.实现了基于 RBAC
的权限体系,包含系统预定义角色(admin,enterprise_owner,department_admin,
employee)以及自定义角色绑定能力.内置密码安全机制,包括密码哈希存储,登录失败
锁定策略(连续失败5次后锁定30分钟).支持软删除.

字段说明:
    - username: 用户名,全局唯一
    - password_hash: 密码哈希值
    - email: 邮箱
    - role: 角色(admin/enterprise_owner/department_admin/employee)
    - enterprise_id: 所属企业ID
    - department_id: 所属部门ID
    - position: 职位
    - custom_role_id: 自定义角色ID
    - is_active: 是否启用
    - failed_login_attempts: 连续登录失败次数
    - locked_until: 锁定截止时间

关联关系:
    - enterprise_rel: 所属企业(多对一)
    - department: 所属部门(多对一)
    - quotas: 用户的额度分配记录(一对多)
    - usage_logs: 用户的用量日志(一对多)
    - audit_logs: 用户的审计日志(一对多)
    - custom_role: 绑定的自定义角色(多对一)
    - api_keys: 用户的API Key(一对多)
"""

# 模块说明：实现 user 的职责、边界和可观察行为。

# 装配 UTC, datetime, timedelta 依赖，使 user 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 登录服务的瞬时状态仅用于类型检查，不新增数据库列。
from typing import TYPE_CHECKING

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column, relationship

# 装配 check_password_hash, generate_password_hash 依赖，使 user 使用标准接口完成其职责
from werkzeug.security import check_password_hash, generate_password_hash

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public instants carry UTC and must not trigger an expired-column database load.
from app.domains.model_support import loaded_column_value

# 复用共享边界 app.domains.platform.role_policy，避免在本模块复制其规则
from app.domains.platform.role_policy import can_create_role

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 准备 ROLE_ADMIN，作为当前流程的中间状态或输出数据。
ROLE_ADMIN = "admin"
# 准备 ROLE_ENTERPRISE_OWNER，作为当前流程的中间状态或输出数据。
ROLE_ENTERPRISE_OWNER = "enterprise_owner"
# 准备 ROLE_FINANCE_ADMIN，作为当前流程的中间状态或输出数据。
ROLE_FINANCE_ADMIN = "finance_admin"
# 准备 ROLE_OPERATIONS_ADMIN，作为当前流程的中间状态或输出数据。
ROLE_OPERATIONS_ADMIN = "operations_admin"
# 准备 ROLE_DEPARTMENT_ADMIN，作为当前流程的中间状态或输出数据。
ROLE_DEPARTMENT_ADMIN = "department_admin"
# 准备 ROLE_PROJECT_MANAGER，作为当前流程的中间状态或输出数据。
ROLE_PROJECT_MANAGER = "project_manager"
# 准备 ROLE_EMPLOYEE，作为当前流程的中间状态或输出数据。
ROLE_EMPLOYEE = "employee"
# 准备 MAX_FAILED_ATTEMPTS，作为当前流程的中间状态或输出数据。
MAX_FAILED_ATTEMPTS = 5
# 准备 LOCKOUT_MINUTES，作为当前流程的中间状态或输出数据。
LOCKOUT_MINUTES = 30


# 业务意图：用户模型,映射数据库中的 users 表.
class User(Base):
    """
    用户模型,映射数据库中的 users 表.

    该模型是系统的核心用户实体,支持多企业架构下的用户隔离管理.
    实现了基于 RBAC(基于角色的访问控制)的权限体系,包含系统预定义角色(admin,
    enterprise_owner,department_admin,employee)以及自定义角色绑定能力.
    内置密码安全机制,包括密码哈希存储,登录失败锁定策略(连续失败 MAX_FAILED_ATTEMPTS
    次后锁定 LOCKOUT_MINUTES 分钟).支持软删除,通过 deleted_at 字段标记已删除用户.
    用户可归属于特定企业和部门,形成清晰的组织架构层级关系.

    关联关系:
        - enterprise_rel: 所属企业(多对一)
        - department: 所属部门(多对一)
        - quotas: 用户的额度分配记录(一对多)
        - usage_logs: 用户的用量日志(一对多)
        - audit_logs: 用户的审计日志(一对多)
        - custom_role: 绑定的自定义角色(多对一)
        - api_keys: 用户的 API Key(一对多)
        - alert_notifications: 用户的告警通知(一对多)
        - administered_departments: 用户管理的部门(一对多)
        - created_roles: 用户创建的自定义角色(一对多)
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "users"

    # 现有登录时间只保存在实例中，保持原有未映射属性的运行语义。
    if TYPE_CHECKING:
        # 固定 last_login_at 的字段类型边界，供构造与后续校验保持一致
        last_login_at: datetime

    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", "id", name="uq_users_enterprise_id"),
        UniqueConstraint("enterprise_id", "employee_no", name="uq_user_enterprise_empno"),
        CheckConstraint("requests_per_minute >= 0", name="ck_users_requests_per_minute_nonnegative"),
        CheckConstraint("max_concurrency >= 0", name="ck_users_max_concurrency_nonnegative"),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    # 调用 mapped_column 获取 username，供后续业务分支继续处理。
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True, comment="用户名,唯一")
    # 调用 mapped_column 获取 password_hash，供后续业务分支继续处理。
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False, comment="密码哈希值")
    # 调用 mapped_column 获取 email，供后续业务分支继续处理。
    email: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True, comment="邮箱,唯一")
    # 调用 mapped_column 获取 employee_no，供后续业务分支继续处理。
    employee_no: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="员工工号(OA系统对齐)")
    # 调用 mapped_column 获取 role，供后续业务分支继续处理。
    role: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ROLE_EMPLOYEE,
        comment="角色:admin/enterprise_owner/finance_admin/operations_admin/department_admin/project_manager/employee",
    )
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("enterprises.id"), nullable=True, index=True, comment="所属企业ID"
    )
    # 调用 mapped_column 获取 department_id，供后续业务分支继续处理。
    department_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("departments.id"), nullable=True, index=True, comment="所属部门ID"
    )
    # 调用 mapped_column 获取 position，供后续业务分支继续处理。
    position: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="职位")
    # 调用 mapped_column 获取 custom_role_id，供后续业务分支继续处理。
    custom_role_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("roles.id"), nullable=True, index=True, comment="自定义角色ID"
    )
    # 调用 mapped_column 获取 requests_per_minute，供后续业务分支继续处理。
    requests_per_minute: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="每分钟最大代理请求数，0表示不限制",
    )
    # 调用 mapped_column 获取 max_concurrency，供后续业务分支继续处理。
    max_concurrency: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="最大代理并发请求数，0表示不限制",
    )
    # 调用 mapped_column 获取 is_active，供后续业务分支继续处理。
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, comment="是否启用")
    # 调用 mapped_column 获取 totp_secret，供后续业务分支继续处理。
    totp_secret: Mapped[str | None] = mapped_column(Text, nullable=True, comment="TOTP 密钥加密信封")
    # 调用 mapped_column 获取 totp_pending_secret，供后续业务分支继续处理。
    totp_pending_secret: Mapped[str | None] = mapped_column(Text, nullable=True, comment="待确认 TOTP 密钥加密信封")
    # 调用 mapped_column 获取 totp_pending_expires_at，供后续业务分支继续处理。
    totp_pending_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, comment="绑定确认截止时间"
    )
    # 调用 mapped_column 获取 totp_last_used_step，供后续业务分支继续处理。
    totp_last_used_step: Mapped[int | None] = mapped_column(BigInteger, nullable=True, comment="最后使用的 TOTP 时间步")
    # 调用 mapped_column 获取 totp_failed_attempts，供后续业务分支继续处理。
    totp_failed_attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", comment="2FA 连续失败次数"
    )
    # 调用 mapped_column 获取 totp_locked_until，供后续业务分支继续处理。
    totp_locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="2FA 锁定截止时间")
    # 调用 mapped_column 获取 auth_version，供后续业务分支继续处理。
    auth_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", comment="会话撤销版本")
    # 调用 mapped_column 获取 failed_login_attempts，供后续业务分支继续处理。
    failed_login_attempts: Mapped[int | None] = mapped_column(Integer, default=0, comment="连续登录失败次数")
    # 调用 mapped_column 获取 locked_until，供后续业务分支继续处理。
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="锁定截止时间")
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now(), comment="创建时间")
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
        comment="更新时间",
    )
    # 调用 mapped_column 获取 preferred_language，供后续业务分支继续处理。
    preferred_language: Mapped[str | None] = mapped_column(
        String(10), nullable=True, server_default="zh-CN", comment="语言偏好"
    )
    # 调用 mapped_column 获取 deleted_at，供后续业务分支继续处理。
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, default=None, comment="软删除时间(NULL表示未删除)"
    )

    # 调用 relationship 获取 enterprise_rel，供后续业务分支继续处理。
    enterprise_rel = relationship("Enterprise", back_populates="users", foreign_keys=[enterprise_id], lazy="selectin")
    # 调用 relationship 获取 department，供后续业务分支继续处理。
    department = relationship("Department", back_populates="users", foreign_keys=[department_id], lazy="selectin")
    # 调用 relationship 获取 administered_departments，供后续业务分支继续处理。
    administered_departments = relationship(
        "Department", back_populates="admin", foreign_keys="Department.admin_user_id"
    )
    # 调用 relationship 获取 audit_logs，供后续业务分支继续处理。
    audit_logs = relationship("AuditLog", back_populates="user")
    # 调用 relationship 获取 custom_role，供后续业务分支继续处理。
    custom_role = relationship("Role", foreign_keys=[custom_role_id], back_populates="assigned_users", lazy="selectin")
    # 调用 relationship 获取 created_roles，供后续业务分支继续处理。
    created_roles = relationship("Role", foreign_keys="Role.created_by", back_populates="creator")

    # 业务意图：设置用户密码的哈希值.
    def set_password(self, password: str) -> None:
        """
        设置用户密码的哈希值.

        使用 werkzeug.security.generate_password_hash 对明文密码进行哈希处理,
        哈希结果存储在 password_hash 字段中.不保存明文密码,确保密码安全.

        参数:
            password (str): 用户设置的明文密码.
        """
        # 调用 generate_password_hash 获取 self.password_hash，供后续业务分支继续处理。
        self.password_hash = generate_password_hash(password)

    # 业务意图：校验用户输入的明文密码是否与存储的哈希值匹配.
    def check_password(self, password: str) -> bool:
        """
        校验用户输入的明文密码是否与存储的哈希值匹配.

        使用 werkzeug.security.check_password_hash 将输入的明文密码与已存储的
        哈希值进行比对验证.

        参数:
            password (str): 用户输入的待验证明文密码.

        返回:
            bool: 密码匹配返回 True,否则返回 False.
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return check_password_hash(self.password_hash, password)

    # 业务意图：判断当前用户是否为系统管理员.
    def is_admin(self) -> bool:
        """
        判断当前用户是否为系统管理员.

        系统管理员拥有最高权限,可管理所有企业和系统全局配置.

        返回:
            bool: 如果是系统管理员返回 True,否则返回 False.
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == ROLE_ADMIN

    # 业务意图：判断当前用户是否为企业主.
    def is_enterprise_owner(self) -> bool:
        """
        判断当前用户是否为企业主.

        企业主拥有所属企业的完整管理权限,可管理企业内的用户,配额和订阅等资源.

        返回:
            bool: 如果是企业主返回 True,否则返回 False.
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == ROLE_ENTERPRISE_OWNER

    # 业务意图：Return whether this user manages enterprise quota and reset policy.
    def is_finance_admin(self) -> bool:
        """Return whether this user manages enterprise quota and reset policy."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == ROLE_FINANCE_ADMIN

    # 业务意图：Return whether this user manages enterprise supply operations.
    def is_operations_admin(self) -> bool:
        """Return whether this user manages enterprise supply operations."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == ROLE_OPERATIONS_ADMIN

    # 业务意图：判断当前用户是否为部门管理员.
    def is_department_admin(self) -> bool:
        """
        判断当前用户是否为部门管理员.

        部门管理员拥有所属部门内的用户管理和配额查看权限.

        返回:
            bool: 如果是部门管理员返回 True,否则返回 False.
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == ROLE_DEPARTMENT_ADMIN

    # 业务意图：Return whether this user manages project budgets.
    def is_project_manager(self) -> bool:
        """Return whether this user manages project budgets."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == ROLE_PROJECT_MANAGER

    # 业务意图：判断当前用户是否为普通员工.
    def is_employee(self) -> bool:
        """
        判断当前用户是否为普通员工.

        普通员工是最低权限角色,只能查看自身的配额和使用情况.

        返回:
            bool: 如果是普通员工返回 True,否则返回 False.
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.role == ROLE_EMPLOYEE

    # 业务意图：判断当前用户是否为系统管理员或企业主.
    def is_admin_or_enterprise_owner(self) -> bool:
        """
        判断当前用户是否为系统管理员或企业主.

        这两个角色都属于高层管理角色,拥有企业级别的管理权限.

        返回:
            bool: 如果是系统管理员或企业主返回 True,否则返回 False.
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.is_admin() or self.is_enterprise_owner()

    # 业务意图：判断当前用户是否属于任何管理角色.
    def is_manager(self) -> bool:
        """
        判断当前用户是否属于任何管理角色.

        管理角色包括:系统管理员,企业主和部门管理员.该方法用于通用的
        权限判断场景,只要有管理权限即可.

        返回:
            bool: 如果是管理角色用户返回 True,否则返回 False.
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            self.is_admin()
            or self.is_enterprise_owner()
            or self.is_finance_admin()
            or self.is_operations_admin()
            or self.is_department_admin()
            or self.is_project_manager()
        )

    # 业务意图：判断用户账号当前是否处于锁定状态.
    def is_locked(self) -> bool:
        """
        判断用户账号当前是否处于锁定状态.

        检查 locked_until 字段,如果当前时间小于锁定截止时间则判定为锁定状态.
        处理了时区信息缺失的兼容情况,确保时区感知的比较.

        返回:
            bool: 如果账号被锁定返回 True,否则返回 False.
        """
        # 根据 not self.locked_until 选择对应业务分支。
        if not self.locked_until:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
        # 准备 locked_until，作为当前流程的中间状态或输出数据。
        locked_until = self.locked_until
        # 根据 locked_until.tzinfo is None 选择对应业务分支。
        if locked_until.tzinfo is None:
            # 调用 replace 获取 locked_until，供后续业务分支继续处理。
            locked_until = locked_until.replace(tzinfo=UTC)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return datetime.now(UTC) < locked_until

    # 业务意图：记录一次登录失败并检查是否需要锁定账号.
    def record_failed_attempt(self) -> None:
        """
        记录一次登录失败并检查是否需要锁定账号.

        每次调用将 failed_login_attempts 增加 1.当连续失败次数达到 MAX_FAILED_ATTEMPTS
        (5 次)时,设置 locked_until 为当前时间 + LOCKOUT_MINUTES(30 分钟),
        从而锁定用户账号,防止暴力破解攻击.

        参数:无
        返回:无
        """
        # 准备 self.failed_login_attempts，作为当前流程的中间状态或输出数据。
        self.failed_login_attempts = (self.failed_login_attempts or 0) + 1
        # 根据 self.failed_login_attempts >= MAX_FAILED_ATTEMPTS 选择对应业务分支。
        if self.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
            # 准备 self.locked_until，作为当前流程的中间状态或输出数据。
            self.locked_until = datetime.now(UTC) + timedelta(minutes=LOCKOUT_MINUTES)

    # 业务意图：重置登录失败计数并解锁账号.
    def reset_login_attempts(self) -> None:
        """
        重置登录失败计数并解锁账号.

        在用户成功登录后调用,将 failed_login_attempts 重置为 0,
        并将 locked_until 设置为 None,清除锁定状态.

        参数:无
        返回:无
        """
        # 准备 self.failed_login_attempts，作为当前流程的中间状态或输出数据。
        self.failed_login_attempts = 0
        # 准备 self.locked_until，作为当前流程的中间状态或输出数据。
        self.locked_until = None

    # 业务意图：Check creation rights separately from the permissions to manage a user.
    def can_create_role_type(self, target_role_str: str) -> bool:
        """Check creation rights separately from the permissions to manage a user."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return can_create_role(self.role, target_role_str)

    # 业务意图：判断当前用户是否有权限查看指定企业的数据.
    def can_view_data(self, data_enterprise_id: int) -> bool:
        """
        判断当前用户是否有权限查看指定企业的数据.

        系统管理员可以查看所有企业的数据,其他用户只能查看自己所属企业的数据.
        该方法用于跨企业数据访问控制.

        参数:
            data_enterprise_id (int): 待查看数据所属的企业 ID.

        返回:
            bool: 如果有查看权限返回 True,否则返回 False.
        """
        # 根据 self.is_admin() 选择对应业务分支。
        if self.is_admin():
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.enterprise_id == data_enterprise_id

    # 业务意图：将用户对象转换为字典形式,用于 API 响应序列化.
    def to_dict(self) -> dict:
        """
        将用户对象转换为字典形式,用于 API 响应序列化.

        输出包含用户的所有公开字段,包括关联对象(企业,部门,自定义角色)的名称,
        以及计算字段(is_locked 锁定状态).密码哈希值等敏感信息不会被包含在输出中.

        返回:
            dict: 包含用户所有公开信息的字典.
        """

        # 复用共享边界 app.domains.platform.permission_catalog，避免在本模块复制其规则
        from app.domains.platform.permission_catalog import effective_custom_permissions

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "employee_no": self.employee_no,
            "role": self.role,
            "enterprise_id": self.enterprise_id,
            "enterprise_name": self.enterprise_rel.name if self.enterprise_id and self.enterprise_rel else None,
            "department_id": self.department_id,
            "department_name": self.department.name if self.department_id and self.department else None,
            "position": self.position,
            "custom_role_id": self.custom_role_id,
            "custom_role_name": self.custom_role.name if self.custom_role_id and self.custom_role else None,
            "custom_permissions": effective_custom_permissions(self),
            "requests_per_minute": self.requests_per_minute,
            "max_concurrency": self.max_concurrency,
            "is_active": self.is_active,
            "two_factor_enabled": bool(self.totp_secret),
            "failed_login_attempts": self.failed_login_attempts or 0,
            "is_locked": self.is_locked(),
            "locked_until": json_value(loaded_column_value(self, "locked_until")),
            "preferred_language": self.preferred_language or "zh-CN",
            "created_at": json_value(loaded_column_value(self, "created_at")),
            "updated_at": json_value(loaded_column_value(self, "updated_at")),
        }
