"""IP 白名单规范化的格式、等价表示、匹配范围与输入原子性。"""

# 模块说明：实现 test_ip_whitelist_normalization 的职责、边界和可观察行为。

# 装配 ipaddress 依赖，使 test_ip_whitelist_normalization 使用标准接口完成其职责
import ipaddress

# 装配 pytest 依赖，使 test_ip_whitelist_normalization 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用真实实现 app.core.ip_whitelist，避免在本模块复制其规则
from app.core.ip_whitelist import check_ip_in_list, normalize_allowed_ips

# 复用真实实现 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


# 业务意图：等价条目去重且顺序稳定，不合并网段、不混淆 IPv4 和 IPv6。
@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([" 192.0.2.1 ", "192.0.2.1/32", "192.0.2.1"], ["192.0.2.1"]),
        ([" 2001:0DB8:0:0:0:0:0:1 ", "2001:db8::1/128", "2001:db8::1"], ["2001:db8::1"]),
        (["192.0.2.129/24", "192.0.2.0/255.255.255.0"], ["192.0.2.0/24"]),
        (["2001:db8:abcd:12::1/48", "2001:db8:abcd::/48"], ["2001:db8:abcd::/48"]),
        (
            ["198.51.100.0/25", "198.51.100.128/25", "198.51.100.1"],
            ["198.51.100.0/25", "198.51.100.128/25", "198.51.100.1"],
        ),
        (
            ["::ffff:192.0.2.1", "::ffff:c000:201", "192.0.2.1"],
            [str(ipaddress.IPv6Address("::ffff:192.0.2.1")), "192.0.2.1"],
        ),
        (["0.0.0.0/0", "::/0"], ["0.0.0.0/0", "::/0"]),
    ],
)
def test_normalized_list_preserves_order_and_network_ranges(values: list[str], expected: list[str]) -> None:
    """等价条目去重且顺序稳定，不合并网段、不混淆 IPv4 和 IPv6。"""
    # 调用 copy 获取 original，供后续业务分支继续处理。
    original = values.copy()
    # 调用 normalize_allowed_ips 获取 result，供后续业务分支继续处理。
    result = normalize_allowed_ips(values)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert values == original
    # 保证内部不变量成立，避免无效状态继续传播。
    assert normalize_allowed_ips(result) == result
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {ipaddress.ip_network(item.strip(), strict=False) for item in values} == {
        ipaddress.ip_network(item, strict=False) for item in result
    }


# 业务意图：合法条目不能掩盖后续非法条目，失败也不能原地修改输入。
@pytest.mark.parametrize(
    ("values", "error_code"),
    [
        (None, "WHITELIST_IPS_FORMAT"),
        ("192.0.2.1", "WHITELIST_IPS_FORMAT"),
        ({}, "WHITELIST_IPS_FORMAT"),
        ([], "WHITELIST_IPS_EMPTY"),
        (["192.0.2.1", None], "WHITELIST_IP_ITEM_FORMAT"),
        (["192.0.2.1", 123], "WHITELIST_IP_ITEM_FORMAT"),
        (["192.0.2.1", " \t\n"], "WHITELIST_IP_ITEM_EMPTY"),
        (["192.0.2.1", "abcd"], "WHITELIST_IP_INVALID"),
        (["192.0.2.1", "192.0.2.1/99"], "WHITELIST_IP_INVALID"),
        (["192.0.2.1", "2001:db8::/129"], "WHITELIST_IP_INVALID"),
    ],
)
def test_invalid_item_rejects_entire_input(values: object, error_code: str) -> None:
    """合法条目不能掩盖后续非法条目，失败也不能原地修改输入。"""
    # 准备 original，作为当前流程的中间状态或输出数据。
    original = values.copy() if isinstance(values, list) else values
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(BusinessError) as caught:
        # 调用 normalize_allowed_ips 完成当前阶段的外部交互或状态处理。
        normalize_allowed_ips(values)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.raw_message == error_code
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert values == original
    # 根据 isinstance(values, list) and values 选择对应业务分支。
    if isinstance(values, list) and values:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert caught.value.kwargs["index"] == 2


# 业务意图：用具体网段边界验证入库值可匹配，范围外地址仍被拒绝。
@pytest.mark.parametrize(
    ("source", "allowed", "denied"),
    [
        (" 192.0.2.1 ", "192.0.2.1", "192.0.2.2"),
        (" 192.0.2.129/24 ", "192.0.2.0", "192.0.3.0"),
        (" 192.0.2.129/24 ", "192.0.2.255", "192.0.1.255"),
        (" 2001:0DB8:0:0:0:0:0:1 ", "2001:db8::1", "2001:db8::2"),
        (" 2001:db8:abcd:12::1/48 ", "2001:db8:abcd:ffff::1", "2001:db8:abce::1"),
    ],
)
def test_runtime_matches_normalized_entries_without_expanding_access(source: str, allowed: str, denied: str) -> None:
    """用具体网段边界验证入库值可匹配，范围外地址仍被拒绝。"""
    # 调用 normalize_allowed_ips 获取 values，供后续业务分支继续处理。
    values = normalize_allowed_ips([source])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert check_ip_in_list(allowed, values)["passed"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert check_ip_in_list(denied, values)["passed"] is False


# 业务意图：中英文错误消息包含条目位置且不存在未展开占位符。
@pytest.mark.parametrize("lang", ["zh-CN", "en"])
@pytest.mark.parametrize("key", ["WHITELIST_IP_ITEM_FORMAT", "WHITELIST_IP_ITEM_EMPTY", "WHITELIST_IP_INVALID"])
def test_normalization_errors_have_parameterized_translations(lang: str, key: str) -> None:
    """中英文错误消息包含条目位置且不存在未展开占位符。"""
    # 调用 get_message 获取 message，供后续业务分支继续处理。
    message = get_message(key, lang=lang, index=2, ip="bad-ip")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert message != key
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "2" in message
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "{" not in message
