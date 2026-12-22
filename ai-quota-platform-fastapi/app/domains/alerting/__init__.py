"""Enterprise-owned, built-in-scenario alerting domain."""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 复用共享边界 app.domains.alerting.models，避免在本模块复制其规则
from app.domains.alerting.models import (
    DeliveryTest,
    EnterpriseAlertDelivery,
    EnterpriseAlertEvent,
    EnterpriseAlertInboxItem,
    EnterpriseAlertPolicy,
    EnterpriseAlertRecipient,
)

# 复用共享边界 app.domains.alerting.scenarios，避免在本模块复制其规则
from app.domains.alerting.scenarios import BUILTIN_SCENARIOS


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "BUILTIN_SCENARIOS",
    "DeliveryTest",
    "EnterpriseAlertDelivery",
    "EnterpriseAlertEvent",
    "EnterpriseAlertInboxItem",
    "EnterpriseAlertPolicy",
    "EnterpriseAlertRecipient",
]
