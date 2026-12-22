"""Mappings that connect platform features to domain identities."""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 复用共享边界 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead

# 复用共享边界 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用共享边界 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry, RequestAuditEvent

# 复用共享边界 app.domains.integrations.review_usage_models，避免在本模块复制其规则
from app.domains.integrations.review_usage_models import ContentReviewCall


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ContentEventChainHead",
    "ContentReviewCall",
    "ContentValidationEvent",
    "RequestAuditEntry",
    "RequestAuditEvent",
]
