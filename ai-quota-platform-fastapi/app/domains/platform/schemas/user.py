"""
============================================
用户管理 Pydantic 模型定义模块
============================================

本模块定义了与用户管理相关的请求/响应数据结构，包括：
    - 登录请求（管理后台登录）
    - 创建用户请求
    - 更新用户请求

所有模型均继承自 pydantic.BaseModel，利用 Pydantic 的运行时类型校验能力
确保 API 层接收的数据格式正确、字段类型合法。

使用方式：
    from app.domains.platform.schemas.user import UserCreateRequest
    data = UserCreateRequest(username='test', password='xxx', role='employee')
"""

# 模块说明：实现 user 的职责、边界和可观察行为。

# 装配 Annotated 依赖，使 user 使用标准接口完成其职责
from typing import Annotated

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, BeforeValidator, Field


def _normalize_profile_text(value: object) -> object:
    """创建和更新统一将空白资料保存为 NULL，非法类型仍交给字段校验拒绝。"""
    # 仅处理文本，不能把 0、False、列表等错误输入隐式当作清空。
    return (value.strip() or None) if isinstance(value, str) else value


# 邮箱、工号和职位允许清空；验证前去空白，随后沿用各字段的类型和长度约束。
OptionalProfileText = Annotated[str | None, BeforeValidator(_normalize_profile_text)]


# 业务意图：管理后台登录请求模型。
class LoginRequest(BaseModel):
    """
    管理后台登录请求模型。

    用于管理员或企业主登录管理后台时提交身份凭证，包含用户名和密码两个必填字段。
    与 app.domains.platform.schemas.auth.LoginRequest 字段名相同但使用场景不同：
    本模型专用于管理后台登录流程，auth 模块的 LoginRequest 用于通用认证入口。

    字段说明：
        - username: 用户登录名，字符串类型，必填
        - password: 用户登录密码，字符串类型，必填（传输时建议使用 HTTPS）
    """

    # 调用 Field 获取 username，供后续业务分支继续处理。
    username: str = Field(..., min_length=1, max_length=50)
    # 调用 Field 获取 password，供后续业务分支继续处理。
    password: str = Field(..., min_length=1, max_length=128)


# 业务意图：创建用户请求模型。
class UserCreateRequest(BaseModel):
    """
    创建用户请求模型。

    用于管理员在管理后台创建新用户时提交的表单数据。
    包含用户身份信息、角色分配、企业归属等字段。

    字段说明：
        - username: 用户名，必填，需全局唯一（由业务层校验）
        - password: 用户密码，必填，建议符合密码复杂度策略
        - email: 用户邮箱，可选，用于通知和密码找回
        - role: 用户角色，默认为 'employee'（普通员工），可选值由业务层定义
        - enterprise_id: 所属企业 ID，可选，关联到具体的企业/企业
        - department_id: 所属部门 ID，可选，用户可暂不归属部门
        - position: 职位名称，可选，如"高级工程师"
        - custom_role_id: 自定义角色 ID，可选，用于分配自定义权限角色

    校验规则：
        - username 和 password 为必填字段，不可为 None 或空字符串
        - role 默认值为 'employee'，若未传入则自动赋值为普通员工角色
    """

    # 调用 Field 获取 username，供后续业务分支继续处理。
    username: str = Field(..., min_length=1, max_length=50)
    # 调用 Field 获取 password，供后续业务分支继续处理。
    password: str = Field(..., min_length=1, max_length=128)
    # 调用 Field 获取 email，供后续业务分支继续处理。
    email: OptionalProfileText = Field(None, max_length=255)
    # 调用 Field 获取 employee_no，供后续业务分支继续处理。
    employee_no: OptionalProfileText = Field(None, max_length=64)
    # 调用 Field 获取 role，供后续业务分支继续处理。
    role: str = Field("employee", max_length=50)
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None = None
    # 准备 department_id，作为当前流程的中间状态或输出数据。
    department_id: int | None = None
    # 调用 Field 获取 position，供后续业务分支继续处理。
    position: OptionalProfileText = Field(None, max_length=64)
    # 准备 custom_role_id，作为当前流程的中间状态或输出数据。
    custom_role_id: int | None = None
    # 调用 Field 获取 requests_per_minute，供后续业务分支继续处理。
    requests_per_minute: int = Field(0, ge=0, le=1_000_000)
    # 调用 Field 获取 max_concurrency，供后续业务分支继续处理。
    max_concurrency: int = Field(0, ge=0, le=100_000)


# 业务意图：更新用户信息请求模型。
class UserUpdateRequest(BaseModel):
    """
    更新用户信息请求模型。

    用于管理员修改已有用户的部分属性。所有字段均为可选（Optional），
    支持局部更新（PATCH 语义），仅需传入需要修改的字段。

    字段说明：
        - email / employee_no / position: 省略保留原值；显式 None、空串或纯空白表示清空
        - role: 用户角色
        - password: 新密码
        - is_active: 用户是否启用，False 可冻结用户账号
        - enterprise_id: 重新分配的企业 ID
        - department_id: 重新分配的部门 ID，用于调动用户归属部门
        - custom_role_id: 重新分配的自定义角色 ID

    校验规则：
        - 三个资料字段支持清空，其他字段仍只更新非 None 值
        - is_active 为布尔类型，设为 False 时用户将无法登录系统
    """

    # 调用 Field 获取 email，供后续业务分支继续处理。
    email: OptionalProfileText = Field(None, max_length=255)
    # 调用 Field 获取 employee_no，供后续业务分支继续处理。
    employee_no: OptionalProfileText = Field(None, max_length=64)
    # 调用 Field 获取 position，供后续业务分支继续处理。
    position: OptionalProfileText = Field(None, max_length=64)
    # 调用 Field 获取 role，供后续业务分支继续处理。
    role: str | None = Field(None, max_length=50)
    # 调用 Field 获取 password，供后续业务分支继续处理。
    password: str | None = Field(None, min_length=6, max_length=128)
    # 准备 is_active，作为当前流程的中间状态或输出数据。
    is_active: bool | None = None
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None = None
    # 准备 department_id，作为当前流程的中间状态或输出数据。
    department_id: int | None = None
    # 准备 custom_role_id，作为当前流程的中间状态或输出数据。
    custom_role_id: int | None = None
    # 调用 Field 获取 requests_per_minute，供后续业务分支继续处理。
    requests_per_minute: int | None = Field(None, ge=0, le=1_000_000)
    # 调用 Field 获取 max_concurrency，供后续业务分支继续处理。
    max_concurrency: int | None = Field(None, ge=0, le=100_000)


# 业务意图：Partial update for a single user's gateway limits.
class UserRateLimitUpdateRequest(BaseModel):
    """Partial update for a single user's gateway limits."""

    # 调用 Field 获取 requests_per_minute，供后续业务分支继续处理。
    requests_per_minute: int | None = Field(None, ge=0, le=1_000_000)
    # 调用 Field 获取 max_concurrency，供后续业务分支继续处理。
    max_concurrency: int | None = Field(None, ge=0, le=100_000)


# 业务意图：Apply one or both gateway limits to a set of users.
class UserRateLimitBatchUpdateRequest(BaseModel):
    """Apply one or both gateway limits to a set of users."""

    # 调用 Field 获取 user_ids，供后续业务分支继续处理。
    user_ids: list[int] = Field(..., min_length=1, max_length=500)
    # 调用 Field 获取 requests_per_minute，供后续业务分支继续处理。
    requests_per_minute: int | None = Field(None, ge=0, le=1_000_000)
    # 调用 Field 获取 max_concurrency，供后续业务分支继续处理。
    max_concurrency: int | None = Field(None, ge=0, le=100_000)
