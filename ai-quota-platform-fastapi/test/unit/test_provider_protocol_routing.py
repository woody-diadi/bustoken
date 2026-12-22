"""Protocol capability contracts remain in the supply domain."""

# 模块说明：实现 test_provider_protocol_routing 的职责、边界和可观察行为。

# 装配 pytest 依赖，使 test_provider_protocol_routing 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.protocols，避免在本模块复制其规则
from app.domains.supply.protocols import (
    configure_client_protocols,
    normalize_client_protocols,
    supported_client_protocols,
)


# 业务意图：验证 方法 test_provider_protocol_configuration_normalizes_adapter_names 覆盖的业务场景、约束条件和异常边界。
def test_provider_protocol_configuration_normalizes_adapter_names() -> None:
    """验证 方法 test_provider_protocol_configuration_normalizes_adapter_names 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 configure_client_protocols 获取 config，供后续业务分支继续处理。
    config = configure_client_protocols(
        {"credential_required": True},
        ["openai_chat", "anthropic_messages"],
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert config == {
        "credential_required": True,
        "protocols": ["messages", "chat_completions"],
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert supported_client_protocols("openai_api", config) == {
        "openai_chat",
        "anthropic_messages",
    }


# 业务意图：验证 方法 test_empty_or_unknown_protocol_set_fails_before_routing 覆盖的业务场景、约束条件和异常边界。
def test_empty_or_unknown_protocol_set_fails_before_routing() -> None:
    """验证 方法 test_empty_or_unknown_protocol_set_fails_before_routing 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 normalize_client_protocols 完成当前阶段的外部交互或状态处理。
        normalize_client_protocols([])
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 normalize_client_protocols 完成当前阶段的外部交互或状态处理。
        normalize_client_protocols(["translated-protocol"])


# 业务意图：验证 方法 test_unknown_provider_does_not_get_invented_protocols 覆盖的业务场景、约束条件和异常边界。
def test_unknown_provider_does_not_get_invented_protocols() -> None:
    """验证 方法 test_unknown_provider_does_not_get_invented_protocols 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert supported_client_protocols("relay-without-contract", None) == frozenset()
