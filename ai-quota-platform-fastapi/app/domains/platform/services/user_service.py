"""
用户管理服务模块.

该模块提供用户的增删改查（CRUD）写操作，包括创建用户、更新用户、删除用户等功能。
所有方法均使用 @transactional 装饰器确保数据库事务一致性。

主要功能:
    - 创建用户：支持用户名唯一性校验、邮箱唯一性校验、自定义角色绑定
    - 更新用户：支持部分字段更新、密码更新、自定义角色更新
    - 删除用户：支持物理删除和逻辑删除

使用方式:
    from app.domains.platform.services.user_service import UserService
    result = await UserService.create_user(db, username="test", password="xxx")
"""

# 模块说明：实现 user_service 的职责、边界和可观察行为。

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 增加启用账号才检查名额，密码、停用与删除继续沿用既有安全流程。
from app.domains.platform.services.licensing_enforcement import lock_user_admission, require_user_slot


# 业务意图：用户管理写操作服务.
class UserService:
    """用户管理写操作服务.

    提供用户的增删改查（CRUD）写操作，所有方法均为静态方法。

    Attributes:
        无实例属性，所有方法均为静态方法
    """

    # 业务意图：创建新用户.
    @staticmethod
    @transactional
    async def create_user(db: AsyncSession, *, username: str, password: str, **kwargs) -> dict:
        """创建新用户.

        创建用户时会依次检查：
        - 用户名的唯一性
        - 邮箱的唯一性（如果提供）
        - 自定义角色是否存在（如果提供）

        Args:
            db: 异步数据库会话，用于执行数据库操作
            username: 用户名，需全局唯一
            password: 用户密码（明文）
            **kwargs: 可选参数，包括:
                - email: 邮箱地址
                - employee_no: 员工工号
                - role: 用户角色，默认为 "employee"
                - enterprise_id: 企业ID
                - department_id: 部门ID
                - position: 职位
                - custom_role_id: 自定义角色ID

        Returns:
            dict: 创建成功的用户信息（字典格式）

        Raises:
            BusinessError: 当用户名已存在时抛出
            BusinessError: 当邮箱已存在时抛出
            BusinessError: 当指定的自定义角色不存在时抛出
        """
        # 调用 execute 获取 existing，供后续业务分支继续处理。
        existing = await db.execute(select(User).where(User.username == username))
        # 根据 existing.scalar_one_or_none() 选择对应业务分支。
        if existing.scalar_one_or_none():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("USER_EXISTS")
        # 调用 get 获取 email，供后续业务分支继续处理。
        email = kwargs.get("email")
        # 根据 email 选择对应业务分支。
        if email:
            # 调用 execute 获取 existing_email，供后续业务分支继续处理。
            existing_email = await db.execute(select(User).where(User.email == email))
            # 根据 existing_email.scalar_one_or_none() 选择对应业务分支。
            if existing_email.scalar_one_or_none():
                # 显式终止当前流程并向上层传递可识别的错误。
                raise BusinessError("USER_EMAIL_EXISTS")
        # 调用 User 获取 user，供后续业务分支继续处理。
        # 与许可导入和其他 worker 共用部署锁，名额和用户写入随业务事务提交。
        await lock_user_admission(db)
        # 增长准入采用目标角色，与固定管理员抵扣后的实际计数一致。
        await require_user_slot(db, role=kwargs.get("role", "employee"))
        # 新账号仍沿用原角色、组织和密码处理。
        user = User(
            username=username,
            email=email,
            employee_no=kwargs.get("employee_no"),
            role=kwargs.get("role", "employee"),
            enterprise_id=kwargs.get("enterprise_id"),
            department_id=kwargs.get("department_id"),
            position=kwargs.get("position"),
            requests_per_minute=kwargs.get("requests_per_minute", 0),
            max_concurrency=kwargs.get("max_concurrency", 0),
            is_active=True,
        )
        # 调用 set_password 完成当前阶段的外部交互或状态处理。
        user.set_password(password)
        # 根据 kwargs.get('custom_role_id') 选择对应业务分支。
        if kwargs.get("custom_role_id"):

            # 复用共享边界 app.domains.platform.models.role，避免在本模块复制其规则
            from app.domains.platform.models.role import Role

            # 调用 execute 获取 r，供后续业务分支继续处理。
            r = await db.execute(select(Role).where(Role.id == kwargs["custom_role_id"], Role.deleted_at.is_(None)))
            # 调用 scalar_one_or_none 获取 custom_role，供后续业务分支继续处理。
            custom_role = r.scalar_one_or_none()
            # 根据 not custom_role 选择对应业务分支。
            if not custom_role:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise BusinessError("ROLE_NOT_FOUND")
            # 准备 user.custom_role_id，作为当前流程的中间状态或输出数据。
            user.custom_role_id = custom_role.id
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(user)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(user)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return user.to_dict()

    # 业务意图：更新用户信息.
    @staticmethod
    @transactional
    async def update_user(db: AsyncSession, user_id: int, **kwargs) -> dict:
        """更新用户信息.

        支持部分字段更新，仅更新 kwargs 中提供的字段；资料字段的显式 None 写入 NULL。
        HTTP 入口负责规范化空白和过滤不允许清空的其他字段。
        如果提供 password 参数，会同时更新用户密码。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            user_id: 用户ID
            **kwargs: 可选参数，包括:
                - email: 邮箱地址
                - employee_no: 员工工号
                - enterprise_id: 所属企业ID
                - department_id: 部门ID
                - position: 职位
                - is_active: 是否启用
                - role: 用户角色
                - password: 新密码（明文）
                - custom_role_id: 自定义角色ID

        Returns:
            dict: 更新后的用户信息（字典格式）

        Raises:
            BusinessError: 当用户不存在时抛出（错误码404）
            BusinessError: 当指定的自定义角色不存在时抛出
        """
        # 调用 execute 获取 r，供后续业务分支继续处理。
        # 管理员重置和自助改密共用用户行锁，保证认证版本递增不会丢失。
        # 启用意图先取得部署锁，防止与 API 的用户行锁形成反向锁序。
        if kwargs.get("is_active") is True:
            # 等待 lock_user_admission 完成 update_user 此阶段的边界操作
            await lock_user_admission(db)
        # 锁定刷新目标，不使用早先鉴权阶段的旧状态判断是否增加人数。
        r = await db.execute(
            select(User)
            .where(User.id == user_id, User.deleted_at.is_(None))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        # 调用 scalar_one_or_none 获取 user，供后续业务分支继续处理。
        user = r.scalar_one_or_none()
        # 根据 not user 选择对应业务分支。
        if not user:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("USER_NOT_FOUND", 404)
        # 通用用户编辑不能隐式迁移仍绑定旧租户的成员关系、额度与身份凭据。
        # 重复设置 active 不占新名额；重新启用必须验签并检查一个剩余名额。
        if kwargs.get("is_active") is True and not user.is_active:
            # 等待 require_user_slot 完成 update_user 此阶段的边界操作
            await require_user_slot(db, role=user.role)

        # 授权名额不改变原企业隔离规则。
        if "enterprise_id" in kwargs and kwargs["enterprise_id"] != user.enterprise_id:
            # 终止 update_user 此条失败路径，将异常交给调用方决定后续处理
            raise BusinessError("AUTH_PERMISSION_DENIED", 403)
        # Deactivation is also session revocation; re-enabling must never restore stolen pre-disable tokens.
        revoke_sessions = kwargs.get("is_active") is False and user.is_active
        # 遍历 ('email', 'employee_no', 'department_id', 'enterprise_id', 'position',…，逐项执行当前集合的处理逻辑。
        for field in (
            "email",
            "employee_no",
            "department_id",
            "enterprise_id",
            "position",
            "is_active",
            "role",
            "requests_per_minute",
            "max_concurrency",
        ):
            # 根据 field in kwargs 选择对应业务分支。
            if field in kwargs:
                # 调用 setattr 完成当前阶段的外部交互或状态处理。
                setattr(user, field, kwargs[field])
        # 根据 kwargs.get('custom_role_id') is not None 选择对应业务分支。
        if kwargs.get("custom_role_id") is not None:

            # 复用共享边界 app.domains.platform.models.role，避免在本模块复制其规则
            from app.domains.platform.models.role import Role

            # 根据 kwargs['custom_role_id'] > 0 选择对应业务分支。
            if kwargs["custom_role_id"] > 0:
                # 调用 execute 获取 r，供后续业务分支继续处理。
                r = await db.execute(select(Role).where(Role.id == kwargs["custom_role_id"], Role.deleted_at.is_(None)))
                # 调用 scalar_one_or_none 获取 custom_role，供后续业务分支继续处理。
                custom_role = r.scalar_one_or_none()
                # 根据 not custom_role 选择对应业务分支。
                if not custom_role:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise BusinessError("ROLE_NOT_FOUND")
                # 准备 user.custom_role_id，作为当前流程的中间状态或输出数据。
                user.custom_role_id = custom_role.id
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 准备 user.custom_role_id，作为当前流程的中间状态或输出数据。
                user.custom_role_id = None
        # 根据 kwargs.get('password') 选择对应业务分支。
        if kwargs.get("password"):
            # Password replacement stays in the same locked transaction as credential revocation.
            user.set_password(kwargs["password"])
        # A single version change invalidates every access/refresh token, OTP challenge and SSO ticket.
        if kwargs.get("password") or revoke_sessions:
            # 保存 user.auth_version 的阶段状态，供 update_user 后续判断与输出复用
            user.auth_version = (user.auth_version or 0) + 1
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(user)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return user.to_dict()

    # 业务意图：Apply one or both gateway limits to several users in one transaction.
    @staticmethod
    @transactional
    async def update_user_limits_batch(
        db: AsyncSession,
        user_ids: list[int],
        *,
        requests_per_minute: int | None = None,
        max_concurrency: int | None = None,
    ) -> list[User]:
        """Apply one or both gateway limits to several users in one transaction."""
        # 调用 execute 获取 result，供后续业务分支继续处理。
        result = await db.execute(select(User).where(User.id.in_(user_ids), User.deleted_at.is_(None)))
        # 调用 all 获取 users，供后续业务分支继续处理。
        users = list(result.scalars().all())
        # 遍历 users，逐项执行当前集合的处理逻辑。
        for user in users:
            # 根据 requests_per_minute is not None 选择对应业务分支。
            if requests_per_minute is not None:
                # 准备 user.requests_per_minute，作为当前流程的中间状态或输出数据。
                user.requests_per_minute = requests_per_minute
            # 根据 max_concurrency is not None 选择对应业务分支。
            if max_concurrency is not None:
                # 准备 user.max_concurrency，作为当前流程的中间状态或输出数据。
                user.max_concurrency = max_concurrency
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return users

    # 业务意图：删除用户.
    @staticmethod
    @transactional
    async def delete_user(db: AsyncSession, user_id: int) -> dict:
        """删除用户.

        根据 DELETE_MODE 配置执行物理删除或逻辑删除。
        删除前会清除用户的自定义角色关联。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            user_id: 用户ID

        Returns:
            dict: 包含以下字段的字典:
                - id (int): 被删除的用户ID

        Raises:
            BusinessError: 当用户不存在时抛出（错误码404）
        """
        # 调用 execute 获取 r，供后续业务分支继续处理。
        r = await db.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
        # 调用 scalar_one_or_none 获取 user，供后续业务分支继续处理。
        user = r.scalar_one_or_none()
        # 根据 not user 选择对应业务分支。
        if not user:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("USER_NOT_FOUND", 404)
        # 准备 user.custom_role_id，作为当前流程的中间状态或输出数据。
        user.custom_role_id = None

        # 复用共享边界 app.utils.delete_utils，避免在本模块复制其规则
        from app.utils.delete_utils import perform_delete

        # 调用 perform_delete 完成当前阶段的外部交互或状态处理。
        await perform_delete(db, user)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"id": user_id}
