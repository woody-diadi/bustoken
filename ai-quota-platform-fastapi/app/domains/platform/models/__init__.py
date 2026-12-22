"""Platform models registered on the canonical domain metadata."""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 importlib 依赖，使 __init__ 使用标准接口完成其职责
import importlib


# 准备 MODEL_MODULES，作为当前流程的中间状态或输出数据。
MODEL_MODULES = (
    "approval_record",
    "approval_request",
    "approval_template",
    "audit_compliance",
    "audit_log",
    "audit_log_archive",
    "audit_task",
    "background_task",
    "branding",
    "cel_rule",
    "content_detection_rule",
    "content_safety_policy",
    "employee_oauth_identity",
    "ip_whitelist",
    # 授权状态加入统一元数据，签名载荷仍由独立验证核心解释。
    "licensing",
    "masking_rule",
    "oa_offboard_log",
    "role",
    "enterprise",
    "token_blacklist",
    "user",
    "user_preference",
)


# 业务意图：按固定模块清单导入平台模型，使其注册到统一 ORM 元数据。
def load_models() -> None:
    """按固定模块清单导入平台模型，使其注册到统一 ORM 元数据。"""
    # 遍历 MODEL_MODULES，逐项执行当前集合的处理逻辑。
    for module_name in MODEL_MODULES:
        # 调用 import_module 完成当前阶段的外部交互或状态处理。
        importlib.import_module(f"{__name__}.{module_name}")


# 调用 load_models 完成当前阶段的外部交互或状态处理。
load_models()

# 复用共享边界 app.domains.platform.models.audit_compliance，避免在本模块复制其规则
from app.domains.platform.models.audit_compliance import (  # noqa: E402
    AuditComplianceReportJob,
    AuditIntegrityVerificationRun,
)

# 复用共享边界 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog  # noqa: E402

# 复用共享边界 app.domains.platform.models.audit_log_archive，避免在本模块复制其规则
from app.domains.platform.models.audit_log_archive import AuditLogArchive  # noqa: E402

# 复用共享边界 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import (  # noqa: E402
    AuditChainHead,
    AuditOutboxEvent,
)

# 复用共享边界 app.domains.platform.models.background_task，避免在本模块复制其规则
from app.domains.platform.models.background_task import BackgroundTaskRun  # noqa: E402

# 复用共享边界 app.domains.platform.models.branding，避免在本模块复制其规则
from app.domains.platform.models.branding import (  # noqa: E402
    BrandAsset,
    BrandProfile,
    BrandProfileVersion,
    EnterpriseBrandDomain,
)

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise  # noqa: E402

# 复用共享边界 app.domains.platform.models.ip_whitelist，避免在本模块复制其规则
from app.domains.platform.models.ip_whitelist import IpWhitelist  # noqa: E402

# 显式导出部署授权状态，确保模型注册和工具生成 SQL 使用相同实体。
from app.domains.platform.models.licensing import LicensingInstallation  # noqa: E402

# 复用共享边界 app.domains.platform.models.role，避免在本模块复制其规则
from app.domains.platform.models.role import Role  # noqa: E402

# 复用共享边界 app.domains.platform.models.token_blacklist，避免在本模块复制其规则
from app.domains.platform.models.token_blacklist import TokenBlacklist  # noqa: E402

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User  # noqa: E402

# 复用共享边界 app.domains.platform.models.user_preference，避免在本模块复制其规则
from app.domains.platform.models.user_preference import UserPreference  # noqa: E402


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AuditChainHead",
    "AuditComplianceReportJob",
    "AuditIntegrityVerificationRun",
    "AuditLog",
    "AuditLogArchive",
    "AuditOutboxEvent",
    "BackgroundTaskRun",
    "BrandAsset",
    "BrandProfile",
    "BrandProfileVersion",
    "Enterprise",
    "EnterpriseBrandDomain",
    "IpWhitelist",
    "LicensingInstallation",
    "Role",
    "TokenBlacklist",
    "User",
    "UserPreference",
    "load_models",
]
