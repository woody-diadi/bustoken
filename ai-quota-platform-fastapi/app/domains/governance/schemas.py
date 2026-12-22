"""Pydantic contracts for operation reasons and governed financial requests."""

# 模块说明：实现 schemas 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 schemas 使用标准接口完成其职责
from datetime import datetime

# 装配 Literal 依赖，使 schemas 使用标准接口完成其职责
from typing import Literal

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, field_validator

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    OperationReasonNotePolicy,
    OperationReasonScene,
    OperationReasonStatus,
)


# 准备 _REASON_CODE_PATTERN，作为当前流程的中间状态或输出数据。
_REASON_CODE_PATTERN = r"^[a-z][a-z0-9_]{1,63}$"
# 金额只接受正十进制文本，避免 JSON 浮点和零/负数进入额度变更。
_POSITIVE_DECIMAL_PATTERN = r"^(?:0*[1-9]\d*)(?:\.\d+)?$|^0*\.\d*[1-9]\d*$"


# 业务意图：Reject legacy and unknown request fields during the clean cut.
class StrictRequest(BaseModel):
    """Reject legacy and unknown request fields during the clean cut."""

    # 治理写请求拒绝未知字段，防止历史参数被静默接受。
    model_config = ConfigDict(extra="forbid")


# 业务意图：Create one immutable-code operation reason dictionary item.
class OperationReasonCreate(StrictRequest):
    """Create one immutable-code operation reason dictionary item."""

    # 企业范围可由当前主体补全，code/名称/备注策略由 schema 先做形状校验。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 准备 scene，作为当前流程的中间状态或输出数据。
    scene: OperationReasonScene
    # 调用 Field 获取 code，供后续业务分支继续处理。
    code: str = Field(min_length=2, max_length=64, pattern=_REASON_CODE_PATTERN)
    # 调用 Field 获取 name_zh_cn，供后续业务分支继续处理。
    name_zh_cn: str = Field(min_length=1, max_length=128)
    # 调用 Field 获取 name_en，供后续业务分支继续处理。
    name_en: str | None = Field(default=None, max_length=128)
    # 调用 Field 获取 description，供后续业务分支继续处理。
    description: str | None = Field(default=None, max_length=512)
    # 准备 note_policy，作为当前流程的中间状态或输出数据。
    note_policy: OperationReasonNotePolicy = OperationReasonNotePolicy.OPTIONAL
    # 准备 is_default，作为当前流程的中间状态或输出数据。
    is_default: bool = False
    # 调用 Field 获取 sort_order，供后续业务分支继续处理。
    sort_order: int = Field(default=0, ge=0)

    # 业务意图：Normalize the immutable machine code before pattern validation.
    @field_validator("code", mode="before")
    @classmethod
    def normalize_code(cls, value: object) -> object:
        """Normalize the immutable machine code before pattern validation."""
        # code 的大小写和首尾空格不参与业务身份，统一为小写再校验。
        return value.strip().lower() if isinstance(value, str) else value

    # 业务意图：Trim text while preserving explicit null for optional fields.
    @field_validator("name_zh_cn", "name_en", "description", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        """Trim text while preserving explicit null for optional fields."""
        # 可选文本保留 None 语义，字符串则去除首尾空白。
        return value.strip() if isinstance(value, str) else value


# 业务意图：Update mutable fields with optimistic concurrency control.
class OperationReasonUpdate(StrictRequest):
    """Update mutable fields with optimistic concurrency control."""

    # expected_version 是更新的并发闸门，其余字段均为显式可选 patch。
    expected_version: int = Field(gt=0)
    # 调用 Field 获取 name_zh_cn，供后续业务分支继续处理。
    name_zh_cn: str | None = Field(default=None, min_length=1, max_length=128)
    # 调用 Field 获取 name_en，供后续业务分支继续处理。
    name_en: str | None = Field(default=None, max_length=128)
    # 调用 Field 获取 description，供后续业务分支继续处理。
    description: str | None = Field(default=None, max_length=512)
    # 准备 note_policy，作为当前流程的中间状态或输出数据。
    note_policy: OperationReasonNotePolicy | None = None
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: OperationReasonStatus | None = None
    # 准备 is_default，作为当前流程的中间状态或输出数据。
    is_default: bool | None = None
    # 调用 Field 获取 replacement_default_id，供后续业务分支继续处理。
    replacement_default_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 sort_order，供后续业务分支继续处理。
    sort_order: int | None = Field(default=None, ge=0)

    # 业务意图：Trim text while retaining explicit null for clearable fields.
    @field_validator("name_zh_cn", "name_en", "description", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        """Trim text while retaining explicit null for clearable fields."""
        # 允许显式 None 清除可清空字段，但不保留无意义空白。
        return value.strip() if isinstance(value, str) else value


# 业务意图：Management representation of one operation reason.
class OperationReasonRead(BaseModel):
    """Management representation of one operation reason."""

    # from_attributes 允许直接投影 ORM 行，同时状态/策略仍受 enum 限制。
    model_config = ConfigDict(from_attributes=True)

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 scene，作为当前流程的中间状态或输出数据。
    scene: OperationReasonScene
    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 name_zh_cn，作为当前流程的中间状态或输出数据。
    name_zh_cn: str
    # 准备 name_en，作为当前流程的中间状态或输出数据。
    name_en: str | None = None
    # 准备 description，作为当前流程的中间状态或输出数据。
    description: str | None = None
    # 准备 note_policy，作为当前流程的中间状态或输出数据。
    note_policy: OperationReasonNotePolicy
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: OperationReasonStatus
    # 准备 is_default，作为当前流程的中间状态或输出数据。
    is_default: bool
    # 准备 sort_order，作为当前流程的中间状态或输出数据。
    sort_order: int
    # 准备 created_by_user_id，作为当前流程的中间状态或输出数据。
    created_by_user_id: int | None = None
    # 准备 updated_by_user_id，作为当前流程的中间状态或输出数据。
    updated_by_user_id: int | None = None
    # 准备 created_at，作为当前流程的中间状态或输出数据。
    created_at: datetime | None = None
    # 准备 updated_at，作为当前流程的中间状态或输出数据。
    updated_at: datetime | None = None
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int


# 业务意图：Minimal active option returned to business forms.
class OperationReasonOptionRead(BaseModel):
    """Minimal active option returned to business forms."""

    # 表单选项只返回业务决策所需字段，不携带审计写入者。
    id: int
    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 name，作为当前流程的中间状态或输出数据。
    name: str
    # 准备 description，作为当前流程的中间状态或输出数据。
    description: str | None = None
    # 准备 note_policy，作为当前流程的中间状态或输出数据。
    note_policy: OperationReasonNotePolicy
    # 准备 is_default，作为当前流程的中间状态或输出数据。
    is_default: bool
    # 准备 sort_order，作为当前流程的中间状态或输出数据。
    sort_order: int


# 业务意图：Static scene metadata sourced from the code enum.
class OperationReasonSceneRead(BaseModel):
    """Static scene metadata sourced from the code enum."""

    # scene 元数据来自代码枚举，label_key 交给前端 i18n 解析。
    code: OperationReasonScene
    # 准备 label_key，作为当前流程的中间状态或输出数据。
    label_key: str


# 业务意图：Paginated operation reason management result.
class OperationReasonPageRead(BaseModel):
    """Paginated operation reason management result."""

    # 管理列表显式返回 total，避免前端把当前页长度当作全量。
    items: list[OperationReasonRead]
    # 准备 page，作为当前流程的中间状态或输出数据。
    page: int
    # 准备 per_page，作为当前流程的中间状态或输出数据。
    per_page: int
    # 准备 total，作为当前流程的中间状态或输出数据。
    total: int


# 业务意图：Shared operation-reason and note fields for financial mutations.
class FinancialReasonRequest(StrictRequest):
    """Shared operation-reason and note fields for financial mutations."""

    # 所有额度变更都必须带字典原因 code，备注是否必填由服务层策略决定。
    enterprise_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 operation_reason_code，供后续业务分支继续处理。
    operation_reason_code: str = Field(min_length=2, max_length=64, pattern=_REASON_CODE_PATTERN)
    # 调用 Field 获取 note，供后续业务分支继续处理。
    note: str | None = Field(default=None, max_length=512)

    # 业务意图：Trim reason codes and free-form notes before business validation.
    @field_validator("operation_reason_code", "note", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        """Trim reason codes and free-form notes before business validation."""
        # reason code 与 note 都先去除首尾空白，再由领域层解析字典项。
        return value.strip() if isinstance(value, str) else value


# 业务意图：Allocate quota between two fixed hierarchy accounts.
class QuotaAllocationRequest(FinancialReasonRequest):
    """Allocate quota between two fixed hierarchy accounts."""

    # 分配在固定源/目标账户之间移动已有额度，金额必须为正。
    source_quota_account_id: int = Field(gt=0)
    # 调用 Field 获取 target_quota_account_id，供后续业务分支继续处理。
    target_quota_account_id: int = Field(gt=0)
    # 调用 Field 获取 amount_quota_eq，供后续业务分支继续处理。
    amount_quota_eq: str = Field(pattern=_POSITIVE_DECIMAL_PATTERN)


# 业务意图：Reclaim quota between two fixed hierarchy accounts.
class QuotaReclaimRequest(QuotaAllocationRequest):
    """Reclaim quota between two fixed hierarchy accounts."""


# 业务意图：Apply a positive manual credit or debit to one quota account.
class QuotaAdjustmentRequest(FinancialReasonRequest):
    """Apply a positive manual credit or debit to one quota account."""

    # credit/debit 方向由服务层映射到台账正负号，接口金额始终为正数。
    direction: Literal["credit", "debit"]
    # 调用 Field 获取 quota_account_id，供后续业务分支继续处理。
    quota_account_id: int = Field(gt=0)
    # 调用 Field 获取 amount_quota_eq，供后续业务分支继续处理。
    amount_quota_eq: str = Field(pattern=_POSITIVE_DECIMAL_PATTERN)


# 业务意图：Grant new quota from one immutable business source event.
class QuotaGrantRequest(FinancialReasonRequest):
    """Grant new quota from one immutable business source event."""

    # 增发必须关联不可变 source_event_id，避免把补贴伪装成普通调账。
    grant_kind: Literal[
        "temporary_discount",
        "service_compensation",
        "manual_entitlement",
    ]
    # 调用 Field 获取 source_event_id，供后续业务分支继续处理。
    source_event_id: str = Field(min_length=1, max_length=96)
    # 调用 Field 获取 quota_account_id，供后续业务分支继续处理。
    quota_account_id: int = Field(gt=0)
    # 调用 Field 获取 amount_quota_eq，供后续业务分支继续处理。
    amount_quota_eq: str = Field(pattern=_POSITIVE_DECIMAL_PATTERN)

    # 业务意图：Normalize the external source identifier before idempotency checks.
    @field_validator("source_event_id", mode="before")
    @classmethod
    def trim_source_event_id(cls, value: object) -> object:
        """Normalize the external source identifier before idempotency checks."""
        # 外部来源标识只做空白归一化，具体唯一性由台账约束保证。
        return value.strip() if isinstance(value, str) else value


# 业务意图：Allocate enterprise or manager quota to a project.
class ProjectQuotaAllocationRequest(FinancialReasonRequest):
    """Allocate enterprise or manager quota to a project."""

    # source account 可为空表示由服务层按项目/主体权限选择默认来源。
    source_quota_account_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 amount_quota_eq，供后续业务分支继续处理。
    amount_quota_eq: str = Field(pattern=_POSITIVE_DECIMAL_PATTERN)


# 业务意图：Apply a positive credit or debit to a project quota account.
class ProjectQuotaAdjustmentRequest(FinancialReasonRequest):
    """Apply a positive credit or debit to a project quota account."""

    # 项目调账同样以正金额配合显式方向表达。
    direction: Literal["credit", "debit"]
    # 调用 Field 获取 source_quota_account_id，供后续业务分支继续处理。
    source_quota_account_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 amount_quota_eq，供后续业务分支继续处理。
    amount_quota_eq: str = Field(pattern=_POSITIVE_DECIMAL_PATTERN)


# 业务意图：Allocate project quota to a department.
class ProjectDepartmentAllocationRequest(FinancialReasonRequest):
    """Allocate project quota to a department."""

    # 部门分配必须指定目标部门，项目账户可由当前项目上下文补全。
    department_id: int = Field(gt=0)
    # 调用 Field 获取 project_quota_account_id，供后续业务分支继续处理。
    project_quota_account_id: int | None = Field(default=None, gt=0)
    # 调用 Field 获取 amount_quota_eq，供后续业务分支继续处理。
    amount_quota_eq: str = Field(pattern=_POSITIVE_DECIMAL_PATTERN)


# 业务意图：Close a project with a required dictionary reason.
class ProjectCloseRequest(FinancialReasonRequest):
    """Close a project with a required dictionary reason."""

    # 关闭请求复用统一原因和备注字段，实际关闭/回收由项目服务完成。


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "FinancialReasonRequest",
    "OperationReasonCreate",
    "OperationReasonOptionRead",
    "OperationReasonPageRead",
    "OperationReasonRead",
    "OperationReasonSceneRead",
    "OperationReasonUpdate",
    "ProjectCloseRequest",
    "ProjectDepartmentAllocationRequest",
    "ProjectQuotaAdjustmentRequest",
    "ProjectQuotaAllocationRequest",
    "QuotaAdjustmentRequest",
    "QuotaAllocationRequest",
    "QuotaGrantRequest",
    "QuotaReclaimRequest",
    "StrictRequest",
]
