"""Protocol declarations are evaluated per request without cross-provider state."""

# 装配 pytest 依赖，使 test_routing_protocol_work 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.protocols，避免在本模块复制其规则
from app.domains.supply.protocols import supported_client_protocols


# 验证 protocol_defaults_remain_explicit 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "provider,expected",
    [
        ("openai", {"openai_chat", "openai_responses"}),
        ("anthropic", {"anthropic_messages"}),
        ("ollama", {"openai_chat"}),
        ("unregistered", set()),
    ],
)
def test_protocol_defaults_remain_explicit(provider, expected):
    # 核对 expected、supported_client_protocols、provider 满足 protocol_defaults_remain_explicit 的预期契约
    assert supported_client_protocols(provider, None) == expected


# 验证 protocol_changes_are_not_frozen_in_process_global_cache 场景，使用独立测试输入和断言
def test_protocol_changes_are_not_frozen_in_process_global_cache():
    # 为 protocol_changes_are_not_frozen_in_process_global_cache 准备 config 场景数据
    config = {"protocols": ["chat_completions"]}
    # 核对 supported_client_protocols、config 满足 protocol_changes_are_not_frozen_in_process_global_cache 的预期契约
    assert "openai_chat" in supported_client_protocols("openai", config)
    # 为 protocol_changes_are_not_frozen_in_process_global_cache 准备 config['protocols'] 场景数据
    config["protocols"] = ["messages"]
    # 核对 supported_client_protocols、config 满足 protocol_changes_are_not_frozen_in_process_global_cache 的预期契约
    assert "openai_chat" not in supported_client_protocols("openai", config)
    # 核对 supported_client_protocols、config 满足 protocol_changes_are_not_frozen_in_process_global_cache 的预期契约
    assert "anthropic_messages" in supported_client_protocols("openai", config)


# 验证 invalid_protocol_declaration_does_not_fallback_to_provider_defaults 场景，使用独立测试输入和断言
def test_invalid_protocol_declaration_does_not_fallback_to_provider_defaults():
    # 核对 supported_client_protocols 满足 invalid_protocol_declaration_does_not_fallback_to_provider_defaults 的预期契约
    assert not supported_client_protocols("openai", {"protocols": ["invalid"]})
