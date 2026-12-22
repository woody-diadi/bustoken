"""Regression test for the single-domain architecture boundary."""

# 模块说明：实现 test_architecture_scan 的职责、边界和可观察行为。

# 装配 Path 依赖，使 test_architecture_scan 使用标准接口完成其职责
from pathlib import Path

# 复用真实实现 tools.architecture_scan，避免在本模块复制其规则
from tools.architecture_scan import scan


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[2]


# 业务意图：验证 方法 test_single_domain_architecture_scan_is_empty 覆盖的业务场景、约束条件和异常边界。
def test_single_domain_architecture_scan_is_empty() -> None:
    """验证 方法 test_single_domain_architecture_scan_is_empty 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert scan(PROJECT_ROOT) == []
