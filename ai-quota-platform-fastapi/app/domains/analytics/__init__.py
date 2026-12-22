"""Read models for accounting analytics and internal usage statements."""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 复用共享边界 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import (
    AccountHealthHourly,
    ActiveSubjectDaily,
    AggregationWatermark,
    ProjectDepartmentDaily,
    UsageDaily,
    UsageHourly,
    UsageStatement,
    UsageStatementLine,
)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AccountHealthHourly",
    "ActiveSubjectDaily",
    "AggregationWatermark",
    "ProjectDepartmentDaily",
    "UsageDaily",
    "UsageHourly",
    "UsageStatement",
    "UsageStatementLine",
]
