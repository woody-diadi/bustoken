"""IP 白名单共用解析与匹配；是否启用规则由调用入口决定。"""

# 模块说明：实现 ip_whitelist 的职责、边界和可观察行为。

# 装配 ipaddress 依赖，使 ip_whitelist 使用标准接口完成其职责
import ipaddress

# 装配 logging 依赖，使 ip_whitelist 使用标准接口完成其职责
import logging

# 装配 Any 依赖，使 ip_whitelist 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import get_message


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)


# 业务意图：完整校验名单后返回网段，非法条目整单拒绝，不跳过坏条目。
def _parse_allowed_networks(ips: object) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    """完整校验名单后返回网段，非法条目整单拒绝，不跳过坏条目。"""
    # 根据 not isinstance(ips, list) 选择对应业务分支。
    if not isinstance(ips, list):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BusinessError("WHITELIST_IPS_FORMAT", 400)
    # 根据 not ips 选择对应业务分支。
    if not ips:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BusinessError("WHITELIST_IPS_EMPTY", 400)
    # 准备 networks，作为当前流程的中间状态或输出数据。
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    # 遍历 enumerate(ips, 1)，逐项执行当前集合的处理逻辑。
    for index, ip_str in enumerate(ips, 1):
        # 根据 not isinstance(ip_str, str) 选择对应业务分支。
        if not isinstance(ip_str, str):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("WHITELIST_IP_ITEM_FORMAT", 400, index=index)
        # 调用 strip 获取 ip_str，供后续业务分支继续处理。
        ip_str = ip_str.strip()
        # 根据 not ip_str 选择对应业务分支。
        if not ip_str:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("WHITELIST_IP_ITEM_EMPTY", 400, index=index)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            networks.append(ipaddress.ip_network(ip_str, strict=False))
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("WHITELIST_IP_INVALID", 400, index=index, ip=ip_str) from exc
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return networks


# 业务意图：返回去空格、规范化并按输入顺序去重的 IP/CIDR；非法条目整单拒绝。
def normalize_allowed_ips(ips: object) -> list[str]:
    """返回去空格、规范化并按输入顺序去重的 IP/CIDR；非法条目整单拒绝。

    CIDR 沿用 strict=False 的网络范围，单地址网段保存为 IP，不合并相邻或重叠网段。
    校验失败抛出 BusinessError，输入列表不会被修改。
    """
    # 准备 normalized_ips，作为当前流程的中间状态或输出数据。
    normalized_ips: list[str] = []
    # 调用 set 获取 seen，供后续业务分支继续处理。
    seen: set[str] = set()
    # 遍历 _parse_allowed_networks(ips)，逐项执行当前集合的处理逻辑。
    for network in _parse_allowed_networks(ips):
        # 准备 normalized，作为当前流程的中间状态或输出数据。
        normalized = str(network.network_address) if network.num_addresses == 1 else str(network)
        # 根据 normalized not in seen 选择对应业务分支。
        if normalized not in seen:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            seen.add(normalized)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            normalized_ips.append(normalized)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized_ips


# 业务意图：匹配已生效名单；先完整校验配置，空/坏名单及缺失/非法来源一律拒绝。
def check_ip_in_list(ip_address: object, allowed_ips: object) -> dict[str, Any]:
    """匹配已生效名单；先完整校验配置，空/坏名单及缺失/非法来源一律拒绝。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _parse_allowed_networks 获取 networks，供后续业务分支继续处理。
        networks = _parse_allowed_networks(allowed_ips)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as exc:
        # 准备 error_code，作为当前流程的中间状态或输出数据。
        error_code = (
            "WHITELIST_CONFIG_EMPTY" if exc.raw_message == "WHITELIST_IPS_EMPTY" else "WHITELIST_CONFIG_INVALID"
        )
        # 调用 error 完成当前阶段的外部交互或状态处理。
        logger.error(
            "%s: IP whitelist configuration rejected; validation=%s entry=%s; access denied",
            error_code,
            exc.raw_message,
            exc.kwargs.get("index"),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"passed": False, "error_code": error_code, "reason": get_message(error_code)}

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 根据 not isinstance(ip_address, str) 选择对应业务分支。
        if not isinstance(ip_address, str):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("source IP must be a string")
        # 调用 ip_address 获取 client_ip，供后续业务分支继续处理。
        client_ip = ipaddress.ip_address(ip_address)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "passed": False,
            "error_code": "WHITELIST_SOURCE_IP_INVALID",
            "reason": get_message("WHITELIST_SOURCE_IP_INVALID"),
        }

    # 根据 any((client_ip in network for network in networks)) 选择对应业务分支。
    if any(client_ip in network for network in networks):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"passed": True}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "passed": False,
        "error_code": "IP_NOT_IN_WHITELIST",
        "reason": get_message("IP_NOT_IN_WHITELIST"),
    }
