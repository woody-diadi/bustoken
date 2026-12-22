"""保留停用引擎的历史回归；当前发布边界由 output_deferred 测试单独验证。"""

# 模块说明：实现 content_safety_v2 的职责、边界和可观察行为。

# 装配 pytest 依赖，使 content_safety_v2 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_coverage


# 业务意图：仅由历史引擎测试显式导入，模拟 V2 恢复输出能力，不影响其他模块。
@pytest.fixture(autouse=True)
def enable_deferred_output_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """仅由历史引擎测试显式导入，模拟 V2 恢复输出能力，不影响其他模块。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(content_safety_coverage, "OUTPUT_VALIDATION_AVAILABLE", True)
