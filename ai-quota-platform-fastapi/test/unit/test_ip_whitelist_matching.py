"""公共白名单匹配：整单校验、来源类型、地址族和网段边界。"""

# 模块说明：实现 test_ip_whitelist_matching 的职责、边界和可观察行为。

# 装配 pytest 依赖，使 test_ip_whitelist_matching 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.ip_whitelist，避免在本模块复制其规则
from app.core.ip_whitelist import check_ip_in_list

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


# 业务意图：合法条目已命中也必须检查后续配置，错误日志标明坏条目位置。
@pytest.mark.parametrize("invalid", ["broken", "192.0.2.1/33", "2001:db8::/129", " \t", None, 123, True, {}])
@pytest.mark.parametrize("invalid_first", [True, False])
def test_matching_entry_cannot_mask_invalid_configuration(invalid, invalid_first, caplog) -> None:
    """合法条目已命中也必须检查后续配置，错误日志标明坏条目位置。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = [invalid, "192.0.2.0/24"] if invalid_first else ["192.0.2.0/24", invalid]
    # 调用 copy 获取 original，供后续业务分支继续处理。
    original = values.copy()
    # 调用 check_ip_in_list 获取 result，供后续业务分支继续处理。
    result = check_ip_in_list("192.0.2.1", values)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["passed"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["error_code"] == "WHITELIST_CONFIG_INVALID"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert values == original
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "WHITELIST_CONFIG_INVALID" in caplog.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert f"entry={1 if invalid_first else 2}" in caplog.text


# 业务意图：空配置及非列表值必须拒绝，不能转换为可匹配的地址集合。
@pytest.mark.parametrize(
    ("values", "code"),
    [
        ([], "WHITELIST_CONFIG_EMPTY"),
        (None, "WHITELIST_CONFIG_INVALID"),
        ("192.0.2.1", "WHITELIST_CONFIG_INVALID"),
        ({"allowed_ips": ["192.0.2.1"]}, "WHITELIST_CONFIG_INVALID"),
        (True, "WHITELIST_CONFIG_INVALID"),
    ],
)
def test_empty_or_malformed_configuration_is_denied(values, code, caplog) -> None:
    """空配置及非列表值必须拒绝，不能转换为可匹配的地址集合。"""
    # 调用 check_ip_in_list 获取 result，供后续业务分支继续处理。
    result = check_ip_in_list("192.0.2.1", values)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["passed"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["error_code"] == code
    # 保证内部不变量成立，避免无效状态继续传播。
    assert code in caplog.text


# 业务意图：缺失、非 IP 或非字符串来源不能被 ipaddress 隐式转换后放行。
@pytest.mark.parametrize("source", [None, "", "bad-ip", "192.0.2.1/24", " 192.0.2.1 ", 1, True, b"\x00\x00\x00\x01"])
def test_invalid_source_cannot_match_even_unrestricted_networks(source) -> None:
    """缺失、非 IP 或非字符串来源不能被 ipaddress 隐式转换后放行。"""
    # 调用 check_ip_in_list 获取 result，供后续业务分支继续处理。
    result = check_ip_in_list(source, ["0.0.0.0/0", "::/0"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["passed"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["error_code"] == "WHITELIST_SOURCE_IP_INVALID"


# 业务意图：合法名单沿用 strict=False，不改变 CIDR 边界或混淆 IPv4 与 IPv6。
@pytest.mark.parametrize(
    ("source", "configured", "passed"),
    [
        ("192.0.2.1", [" 192.0.2.1/32 "], True),
        ("192.0.2.2", ["192.0.2.1"], False),
        ("192.0.2.0", ["192.0.2.129/24"], True),
        ("192.0.2.255", ["192.0.2.129/24"], True),
        ("192.0.1.255", ["192.0.2.129/24"], False),
        ("192.0.3.0", ["192.0.2.129/24"], False),
        ("2001:db8::1", ["2001:0DB8:0:0:0:0:0:1/128"], True),
        ("2001:db8::2", ["2001:db8::1/128"], False),
        ("2001:db8::", ["2001:db8::1234/64"], True),
        ("2001:db8::ffff:ffff:ffff:ffff", ["2001:db8::1234/64"], True),
        ("2001:db8:0:1::", ["2001:db8::1234/64"], False),
        ("192.0.2.1", ["::/0"], False),
        ("::ffff:192.0.2.1", ["192.0.2.0/24"], False),
        ("2001:db8::1", ["0.0.0.0/0", "2001:db8::/32"], True),
    ],
)
def test_valid_configuration_preserves_address_boundaries(source, configured, passed) -> None:
    """合法名单沿用 strict=False，不改变 CIDR 边界或混淆 IPv4 与 IPv6。"""
    # 调用 check_ip_in_list 获取 result，供后续业务分支继续处理。
    result = check_ip_in_list(source, configured)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["passed"] is passed
    # 根据 not passed 选择对应业务分支。
    if not passed:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result["error_code"] == "IP_NOT_IN_WHITELIST"


# 业务意图：运行时新增错误码具备中英文提示。
@pytest.mark.parametrize("lang", ["zh-CN", "en"])
@pytest.mark.parametrize("code", ["WHITELIST_CONFIG_INVALID", "WHITELIST_SOURCE_IP_INVALID"])
def test_matching_errors_are_translated(lang, code) -> None:
    """运行时新增错误码具备中英文提示。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert get_message(code, lang=lang) != code
