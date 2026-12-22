"""
Webhook URL SSRF 防护验证模块。

提供 webhook URL 的安全验证功能，防止 SSRF（服务器端请求伪造）攻击。
验证规则：
- 仅允许 http/https 协议
- 阻止私有 IP 地址（10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16）
- 阻止回环地址（127.0.0.0/8, ::1）
- 阻止链路本地地址（169.254.0.0/16, fe80::/10）
- 阻止云元数据地址（169.254.169.254）
- 阻止危险协议（file://, gopher://, dict://, ftp://）

使用方式:
    from app.utils.url_validator import validate_webhook_url

    if not validate_webhook_url(webhook_url):
        raise ValueError("不安全的 webhook URL")
"""

# 模块说明：实现 url_validator 的职责、边界和可观察行为。

# 装配 ipaddress 依赖，使 url_validator 使用标准接口完成其职责
import ipaddress

# 装配 logging 依赖，使 url_validator 使用标准接口完成其职责
import logging

# 装配 urlparse 依赖，使 url_validator 使用标准接口完成其职责
from urllib.parse import urlparse


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)

# 允许的协议
ALLOWED_SCHEMES = {"http", "https"}

# 阻止的协议（明确列出已知危险协议）
BLOCKED_SCHEMES = {"file", "gopher", "dict", "ftp", "smb", "ldap", "tftp"}


# 业务意图：检查 IP 地址是否为私有/危险地址。
def _is_private_ip(ip_str: str) -> bool:
    """检查 IP 地址是否为私有/危险地址。

    包括：
    - 私有地址（10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16）
    - 回环地址（127.0.0.0/8, ::1）
    - 链路本地地址（169.254.0.0/16, fe80::/10）
    - 云元数据地址（169.254.169.254）
    - 未指定地址（0.0.0.0, ::）

    Args:
        ip_str: IP 地址字符串

    Returns:
        True 如果是私有/危险地址，应被阻止
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 ip_address 获取 ip，供后续业务分支继续处理。
        ip = ipaddress.ip_address(ip_str)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 无法解析为 IP 地址，可能是主机名
        return False


# 业务意图：验证 webhook URL 是否安全（防止 SSRF 攻击）。
def validate_webhook_url(url: str | None) -> bool:
    """验证 webhook URL 是否安全（防止 SSRF 攻击）。

    Args:
        url: 待验证的 URL 字符串

    Returns:
        True 如果 URL 安全可用，False 如果应被阻止

    示例:
        >>> validate_webhook_url("https://oapi.dingtalk.com/robot/send?token=xxx")
        True
        >>> validate_webhook_url("http://169.254.169.254/latest/meta-data/")
        False
        >>> validate_webhook_url("file:///etc/passwd")
        False
    """
    # 空 URL 不安全
    if not url or not isinstance(url, str):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 去除首尾空白
    url = url.strip()
    # 根据 not url 选择对应业务分支。
    if not url:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 解析 URL
    try:
        # 调用 urlparse 获取 parsed，供后续业务分支继续处理。
        parsed = urlparse(url)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning(f"[URL验证] URL解析失败: {url[:100]}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 1. 检查协议
    scheme = parsed.scheme.lower()
    # 根据 not scheme 选择对应业务分支。
    if not scheme:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning(f"[URL验证] URL缺少协议: {url[:100]}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 根据 scheme in BLOCKED_SCHEMES 选择对应业务分支。
    if scheme in BLOCKED_SCHEMES:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning(f"[URL验证] 危险协议被阻止: {scheme}:// (URL: {url[:100]})")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 根据 scheme not in ALLOWED_SCHEMES 选择对应业务分支。
    if scheme not in ALLOWED_SCHEMES:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning(f"[URL验证] 不允许的协议: {scheme}:// (URL: {url[:100]})")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 2. 获取主机名
    hostname = parsed.hostname
    # 根据 not hostname 选择对应业务分支。
    if not hostname:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning(f"[URL验证] URL缺少主机名: {url[:100]}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 3. 检查主机名是否为 IP 地址
    # 移除 IPv6 方括号
    clean_hostname = hostname.strip("[]")

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 尝试解析为 IP 地址
        ipaddress.ip_address(clean_hostname)
        # 根据 _is_private_ip(clean_hostname) 选择对应业务分支。
        if _is_private_ip(clean_hostname):
            # 调用 warning 完成当前阶段的外部交互或状态处理。
            logger.warning(f"[URL验证] 私有/危险IP地址被阻止: {clean_hostname} (URL: {url[:100]})")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 不是 IP 地址，是主机名
        # 检查是否为 localhost
        if clean_hostname.lower() in ("localhost", "localhost.localdomain"):
            # 调用 warning 完成当前阶段的外部交互或状态处理。
            logger.warning(f"[URL验证] localhost 被阻止: {url[:100]}")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False

        # 对于主机名，我们允许通过
        # 注意：DNS 解析后的 IP 需要在实际请求时再次验证（防御 DNS rebinding）
        # 但这里只做静态验证，因为 webhook 通常是合法的第三方服务

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return True


# 业务意图：验证 webhook URL，不安全时抛出异常。
def validate_webhook_url_or_raise(url: str | None) -> str:
    """验证 webhook URL，不安全时抛出异常。

    Args:
        url: 待验证的 URL 字符串

    Returns:
        验证通过的 URL

    Raises:
        ValueError: URL 不安全时抛出
    """
    # 根据 not validate_webhook_url(url) 选择对应业务分支。
    if url is None or not validate_webhook_url(url):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("不安全的 webhook URL。仅允许 http/https 协议的公网地址，禁止私有 IP、回环地址和危险协议。")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return url
