"""Request contracts for approval workflow management."""

# 模块说明：实现 approval 的职责、边界和可观察行为。

# 装配 Any, Literal 依赖，使 approval 使用标准接口完成其职责
from typing import Any, Literal

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, Field, ValidationInfo, field_validator

# 省略字段的内部 None 不属于公开输入合同；错误消息沿用 Pydantic 的标准字段错误。
from pydantic.json_schema import SkipJsonSchema

# 依赖 pydantic_core 的正式接口处理输入结构和字段约束
from pydantic_core import PydanticCustomError, PydanticKnownError

# 请求校验使用既有语言上下文，步骤集合规则与运行时共用。
from app.core.response import _current_language

# 复用共享边界 app.domains.platform.approval_steps，避免在本模块复制其规则
from app.domains.platform.approval_steps import valid_approval_step_orders

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


# 业务意图：审批模板中的单个步骤及审批人解析方式。
class TemplateStepCreate(BaseModel):
    """审批模板中的单个步骤及审批人解析方式。"""

    # 调用 Field 获取 step_order，供后续业务分支继续处理。
    step_order: int = Field(ge=1)
    # 调用 Field 获取 approver_type，供后续业务分支继续处理。
    approver_type: str = Field(pattern="^(user|role|department_admin)$")
    # 调用 Field 获取 approver_value，供后续业务分支继续处理。
    approver_value: str = Field(min_length=1, max_length=128)
    # 准备 is_parallel，作为当前流程的中间状态或输出数据。
    is_parallel: bool = False
    # 调用 Field 获取 timeout_hours，供后续业务分支继续处理。
    timeout_hours: int | None = Field(default=48, ge=1)


# 业务意图：创建审批模板的请求，包含作用域和至少一个审批步骤。
class TemplateCreate(BaseModel):
    """创建审批模板的请求，包含作用域和至少一个审批步骤。"""

    # 调用 Field 获取 name，供后续业务分支继续处理。
    name: str = Field(min_length=1, max_length=128)
    # 调用 Field 获取 code，供后续业务分支继续处理。
    code: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    # 调用 Field 获取 description，供后续业务分支继续处理。
    description: str | None = Field(default=None, max_length=512)
    # 调用 Field 获取 biz_type，供后续业务分支继续处理。
    biz_type: str = Field(min_length=1, max_length=64)
    # The server derives the scope for enterprise owners.  System administrators
    # may explicitly create an enterprise-scoped template for a target enterprise.
    scope_type: Literal["system", "enterprise"] | None = None
    # 调用 Field 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 steps，供后续业务分支继续处理。
    steps: list[TemplateStepCreate] = Field(min_length=1)

    @field_validator("steps")
    @classmethod
    def validate_step_sequence(cls, steps: list[TemplateStepCreate]) -> list[TemplateStepCreate]:
        """Require one unambiguous serial step for every order from one through N."""
        # 单项大于零不足以保证流程完整；拒绝重复或缺号，不替调用方重新编号。
        if not valid_approval_step_orders(step.step_order for step in steps):
            # 终止 validate_step_sequence 此条失败路径，将异常交给调用方决定后续处理
            raise PydanticCustomError(
                "approval_steps_invalid",
                get_message("APPROVAL_STEPS_INVALID", lang=_current_language.get(None)),
            )
        # 将 steps 交还调用方，作为 validate_step_sequence 的处理结果
        return steps


# 业务意图：更新审批模板可编辑字段的请求。
class TemplateUpdate(BaseModel):
    """更新审批模板可编辑字段的请求。"""

    # None 仅作省略字段的内部默认值，不在 OpenAPI 中声明可空；显式 null 由下方校验器拒绝。
    name: str | SkipJsonSchema[None] = Field(default=None, min_length=1, max_length=128)
    # 调用 Field 获取 description，供后续业务分支继续处理。
    description: str | None = Field(default=None, max_length=512)
    # 省略不修改，显式 null 拒绝；false 是有效的停用操作，不能按真值过滤。
    is_active: bool | SkipJsonSchema[None] = None

    @field_validator("name", "is_active", mode="before")
    @classmethod
    def validate_non_nullable_fields(cls, value: object, info: ValidationInfo) -> object:
        """显式非空字段先拒绝 null，名称再去空白并沿用类型及长度校验。"""
        # 缺省值不会执行字段校验器；显式 null 必须产生标准字符串/布尔字段错误。
        if value is None:
            # 终止 validate_non_nullable_fields 此条失败路径，将异常交给调用方决定后续处理
            raise PydanticKnownError("string_type" if info.field_name == "name" else "bool_type")
        # 纯空白名称会变为空串而被拒绝；其他类型和布尔兼容输入继续由原字段规则处理。
        return value.strip() if info.field_name == "name" and isinstance(value, str) else value


# 业务意图：切换审批模板启用状态的请求。
class TemplateToggleActive(BaseModel):
    """切换审批模板启用状态的请求。"""

    # 准备 is_active，作为当前流程的中间状态或输出数据。
    is_active: bool


# 业务意图：按模板发起业务审批请求的输入。
class ApprovalRequestCreate(BaseModel):
    """按模板发起业务审批请求的输入。"""

    # 调用 Field 获取 template_code，供后续业务分支继续处理。
    template_code: str = Field(min_length=1, max_length=64)
    # 调用 Field 获取 biz_type，供后续业务分支继续处理。
    biz_type: str = Field(min_length=1, max_length=64)
    # 准备 biz_detail，作为当前流程的中间状态或输出数据。
    biz_detail: dict[str, Any] | None = None
    # 调用 Field 获取 title，供后续业务分支继续处理。
    title: str = Field(min_length=1, max_length=256)
    # 调用 Field 获取 description，供后续业务分支继续处理。
    description: str | None = Field(default=None, max_length=1024)


# 业务意图：审批人提交通过或驳回意见时绑定所见步骤、申请版本和本次操作标识。
class FundingRequest(BaseModel):
    """申请补额须基于部门主正在查看的那一版员工申请。"""

    expected_version: int = Field(strict=True, ge=1)


class ApprovalAction(BaseModel):
    """审批人提交通过或驳回意见时绑定所见步骤、申请版本和本次操作标识。"""

    # 调用 Field 获取 comment，供后续业务分支继续处理。
    expected_step: int = Field(strict=True, ge=1)
    expected_version: int = Field(strict=True, ge=1)
    decision_id: str = Field(min_length=12, max_length=96, pattern=r"^[A-Za-z0-9_.:-]+$")
    comment: str | None = Field(default=None, max_length=2000)
