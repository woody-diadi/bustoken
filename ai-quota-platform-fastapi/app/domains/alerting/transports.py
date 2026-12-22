"""Reusable notification transports, independent from alert orchestration.

可复用的通知传输实现，与告警编排解耦。

Webhook 仅允许 HTTPS，禁止 URL 内嵌用户名/密码；签名为 HMAC-SHA256(secret, 紧凑 raw JSON)，请求头 X-Notification-Signature: sha256=<hex>，且不跟随重定向。SMTP 禁止明文，必须 SSL 或 STARTTLS。IM 通道由调用方复用 webhook。主机须命中 NOTIFICATION_ALLOWED_HOSTS，且 DNS 解析不得落入私网/回环/链路本地/组播/保留/未指定地址。
"""

# 模块说明：实现 transports 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 transports 使用标准接口完成其职责
import asyncio

# 装配 EmailMessage 依赖，使 transports 使用标准接口完成其职责
from email.message import EmailMessage

# 装配 hashlib 依赖，使 transports 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 transports 使用标准接口完成其职责
import hmac

# 装配 ipaddress 依赖，使 transports 使用标准接口完成其职责
import ipaddress

# 装配 json 依赖，使 transports 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 transports 使用标准接口完成其职责
from pathlib import Path

# 装配 smtplib 依赖，使 transports 使用标准接口完成其职责
import smtplib

# 装配 socket 依赖，使 transports 使用标准接口完成其职责
import socket

# 装配 ssl 依赖，使 transports 使用标准接口完成其职责
import ssl

# 装配 urlparse 依赖，使 transports 使用标准接口完成其职责
from urllib.parse import urlparse

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用共享边界 app.utils.file_io，避免在本模块复制其规则
from app.utils.file_io import read_file_bounded


# 业务意图：解析配置中的通知主机白名单，去空白并统一小写。
def allowed_notification_hosts() -> set[str]:
    """解析配置中的通知主机白名单，去空白并统一小写。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {host.strip().lower().rstrip(".") for host in settings.NOTIFICATION_ALLOWED_HOSTS.split(",") if host.strip()}


# 业务意图：校验主机在白名单内，且解析地址不落受限网段。
def validate_notification_host(hostname: str) -> str:
    """校验主机在白名单内，且解析地址不落受限网段。

    Raises:
        ValueError: 主机未授权、无法解析或解析到不安全地址。
    """
    # 调用 rstrip 获取 normalized，供后续业务分支继续处理。
    normalized = hostname.lower().rstrip(".")
    # 根据 normalized not in allowed_notification_hosts() 选择对应业务分支。
    if normalized not in allowed_notification_hosts():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("notification_host_not_allowed")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 getaddrinfo 获取 addresses，供后续业务分支继续处理。
        addresses = socket.getaddrinfo(
            normalized,
            None,
            family=socket.AF_UNSPEC,
            type=socket.SOCK_STREAM,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except socket.gaierror:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("notification_host_unresolvable") from None
    # 遍历 addresses，逐项执行当前集合的处理逻辑。
    for _, _, _, _, sockaddr in addresses:
        # 调用 ip_address 获取 address，供后续业务分支继续处理。
        address = ipaddress.ip_address(sockaddr[0])
        # 根据 address.is_private or address.is_loopback or address.is_link_local or address.is_… 选择对应业务分支。
        if (
            # 解析到内网或特殊用途地址时拒绝，防止 SSRF。
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or address.is_reserved
            or address.is_unspecified
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("notification_host_unsafe")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized


# 业务意图：将投递异常收敛为稳定短码，供审计与重试分类。
def delivery_failure_code(exc: Exception) -> str:
    """将投递异常收敛为稳定短码，供审计与重试分类。"""
    # 根据 isinstance(exc, ValueError) and str(exc).startswith('notification_') 选择对应业务分支。
    # Shared file-size rejection is actionable and must survive transport classification.
    if isinstance(exc, ApiBoundaryError) and exc.code == "BULK_FILE_TOO_LARGE":
        # 将 此分支约定的值 交还调用方，作为 delivery_failure_code 的处理结果
        return "notification_attachment_too_large"
    # 根据 isinstance、exc、ValueError、str(…).startswith、str 识别可提前完成的路径，避免继续执行后续步骤
    if isinstance(exc, ValueError) and str(exc).startswith("notification_"):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return str(exc)[:64]
    # 根据 isinstance(exc, httpx.TimeoutException) 选择对应业务分支。
    if isinstance(exc, httpx.TimeoutException):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "notification_timeout"
    # 根据 isinstance(exc, httpx.HTTPStatusError) 选择对应业务分支。
    if isinstance(exc, httpx.HTTPStatusError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"notification_http_{exc.response.status_code}"[:64]
    # 根据 isinstance(exc, httpx.HTTPError) 选择对应业务分支。
    if isinstance(exc, httpx.HTTPError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "notification_http_error"
    # 根据 isinstance(exc, (smtplib.SMTPException, OSError)) 选择对应业务分支。
    if isinstance(exc, (smtplib.SMTPException, OSError)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "notification_smtp_error"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "notification_delivery_error"


# 业务意图：向 HTTPS webhook 投递已签名 JSON。
async def deliver_webhook(
    config: dict,
    payload: dict,
    secret: str,
    *,
    diagnostics: list[dict] | None = None,
) -> dict:
    """向 HTTPS webhook 投递已签名 JSON。

    仅允许 https 且无内嵌凭据；签名覆盖紧凑 JSON 字节，不跟随重定向。成功以 2xx 为准。

    Args:
        config: 至少包含 url。
        payload: 将被序列化为请求体的字典。
        secret: HMAC 密钥。
        diagnostics: 可选分阶段诊断列表。

    Returns:
        含 transport 与 status_code 的结果。
    """
    # 调用 get 获取 url，供后续业务分支继续处理。
    url = config.get("url")
    # 根据 not isinstance(url, str) 选择对应业务分支。
    if not isinstance(url, str):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("notification_webhook_url_invalid")
    # 调用 urlparse 获取 parsed，供后续业务分支继续处理。
    parsed = urlparse(url)
    # 只允许无内嵌凭据的 HTTPS，避免明文与凭据泄漏。
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("notification_webhook_url_invalid")
    # 调用 validate_notification_host 完成当前阶段的外部交互或状态处理。
    validate_notification_host(parsed.hostname)
    # 根据 diagnostics is not None 选择对应业务分支。
    if diagnostics is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        diagnostics.append({"stage": "dns", "status": "succeeded"})
    # 调用 encode 获取 body，供后续业务分支继续处理。
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    # HMAC-SHA256(secret, raw_json)；头格式 sha256=<hex>。
    signature = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    # 根据 diagnostics is not None 选择对应业务分支。
    if diagnostics is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        diagnostics.append({"stage": "signature", "status": "succeeded"})
    # 调用 Timeout 获取 timeout，供后续业务分支继续处理。
    timeout = httpx.Timeout(settings.NOTIFICATION_HTTP_TIMEOUT_SECONDS)
    # 禁止跟随重定向，避免签名请求被转到非白名单主机。
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        # 调用 post 获取 response，供后续业务分支继续处理。
        response = await client.post(
            url,
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Notification-Signature": f"sha256={signature}",
            },
        )
        # 调用 raise_for_status 完成当前阶段的外部交互或状态处理。
        response.raise_for_status()
    # 根据 diagnostics is not None 选择对应业务分支。
    if diagnostics is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        diagnostics.append({"stage": "send", "status": "succeeded", "status_code": response.status_code})
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {"transport": "https", "status_code": response.status_code}


# 业务意图：通过 SMTP 投递告警或测试邮件。
async def deliver_smtp(
    config: dict,
    payload: dict,
    password: str,
    *,
    attachment_path: Path | None = None,
    diagnostics: list[dict] | None = None,
) -> dict:
    """通过 SMTP 投递告警或测试邮件。

    默认 SSL 端口 465；非 SSL 时必须 STARTTLS，否则拒绝。登录与收发在工作线程中执行。

    Args:
        config: host/username/sender/recipient，可选 port/use_ssl/starttls/subject。
        payload: 写入正文的 JSON。
        password: SMTP 密码。
        attachment_path: 可选附件。
        diagnostics: 可选分阶段诊断。

    Returns:
        含 transport=smtp 与 accepted=True。
    """
    # 调用 get 获取 host，供后续业务分支继续处理。
    host = config.get("host")
    # 调用 get 获取 username，供后续业务分支继续处理。
    username = config.get("username")
    # 调用 get 获取 sender，供后续业务分支继续处理。
    sender = config.get("sender")
    # 调用 get 获取 recipient，供后续业务分支继续处理。
    recipient = config.get("recipient")
    # 根据 not all((isinstance(value, str) and value for value in (host, username, sender, r… 选择对应业务分支。
    if not all(isinstance(value, str) and value for value in (host, username, sender, recipient)):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("notification_smtp_config_invalid")
    # 调用 validate_notification_host 完成当前阶段的外部交互或状态处理。
    assert isinstance(host, str)
    # 调用 validate_notification_host 完成 deliver_smtp 此阶段的边界操作
    validate_notification_host(host)
    # 根据 diagnostics is not None 选择对应业务分支。
    if diagnostics is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        diagnostics.append({"stage": "dns", "status": "succeeded"})
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 int 获取 port，供后续业务分支继续处理。
        port = int(config.get("port", 465))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("notification_smtp_config_invalid") from None
    # 根据 not 1 <= port <= 65535 选择对应业务分支。
    if not 1 <= port <= 65535:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("notification_smtp_config_invalid")
    # 调用 EmailMessage 获取 message，供后续业务分支继续处理。
    message = EmailMessage()
    # 准备 message['Subject']，作为当前流程的中间状态或输出数据。
    message["Subject"] = str(config.get("subject") or "Platform alert")[:255]
    # 准备 message['From']，作为当前流程的中间状态或输出数据。
    message["From"] = sender
    # 准备 message['To']，作为当前流程的中间状态或输出数据。
    message["To"] = recipient
    # 调用 set_content 完成当前阶段的外部交互或状态处理。
    message.set_content(json.dumps(payload, ensure_ascii=False, indent=2))
    # 根据 attachment_path is not None 选择对应业务分支。
    if attachment_path is not None:
        # 调用 add_attachment 完成当前阶段的外部交互或状态处理。
        message.add_attachment(
            read_file_bounded(attachment_path, max_bytes=settings.EXPORT_MAX_ATTACHMENT_BYTES),
            maintype="application",
            subtype="octet-stream",
            filename=attachment_path.name,
        )

    # 业务意图：向 diagnostics 追加一个传输阶段。
    def record(stage: str, status: str = "succeeded", **details) -> None:
        """向 diagnostics 追加一个传输阶段。"""
        # 根据 diagnostics is not None 选择对应业务分支。
        if diagnostics is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            diagnostics.append({"stage": stage, "status": status, **details})

    # 业务意图：SMTP 应答非 2xx 时记失败并抛出。
    def ensure_smtp_ok(stage: str, reply: tuple[int, bytes]) -> None:
        """SMTP 应答非 2xx 时记失败并抛出。"""
        # 准备 (code, smtp_message)，作为当前流程的中间状态或输出数据。
        code, smtp_message = reply
        # 根据 not 200 <= code < 300 选择对应业务分支。
        if not 200 <= code < 300:
            # 调用 record 完成当前阶段的外部交互或状态处理。
            record(stage, "failed", response_code=code)
            # 显式终止当前流程并向上层传递可识别的错误。
            raise smtplib.SMTPResponseException(code, smtp_message)
        # 调用 record 完成当前阶段的外部交互或状态处理。
        record(stage, response_code=code)

    # 业务意图：登录后按 MAIL/RCPT/DATA 发送。
    def transmit(client) -> None:
        """登录后按 MAIL/RCPT/DATA 发送。"""
        # 调用 login 完成当前阶段的外部交互或状态处理。
        client.login(username, password)
        # 调用 record 完成当前阶段的外部交互或状态处理。
        record("authentication")
        # 调用 ensure_smtp_ok 完成当前阶段的外部交互或状态处理。
        ensure_smtp_ok("mail_from", client.mail(sender))
        # 调用 ensure_smtp_ok 完成当前阶段的外部交互或状态处理。
        ensure_smtp_ok("rcpt_to", client.rcpt(recipient))
        # 调用 ensure_smtp_ok 完成当前阶段的外部交互或状态处理。
        ensure_smtp_ok("send", client.data(message.as_bytes()))

    # 业务意图：按 use_ssl/starttls 建立加密会话并发送。
    def send() -> None:
        """按 use_ssl/starttls 建立加密会话并发送。"""
        # 准备 timeout，作为当前流程的中间状态或输出数据。
        timeout = settings.NOTIFICATION_HTTP_TIMEOUT_SECONDS
        # 调用 create_default_context 获取 context，供后续业务分支继续处理。
        context = ssl.create_default_context()
        # 根据 bool(config.get('use_ssl', True)) 选择对应业务分支。
        if bool(config.get("use_ssl", True)):
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with smtplib.SMTP_SSL(host, port, timeout=timeout, context=context) as client:
                # 调用 record 完成当前阶段的外部交互或状态处理。
                record("tcp")
                # 调用 record 完成当前阶段的外部交互或状态处理。
                record("tls")
                # 调用 transmit 完成当前阶段的外部交互或状态处理。
                transmit(client)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with smtplib.SMTP(host, port, timeout=timeout) as client:
                # 调用 record 完成当前阶段的外部交互或状态处理。
                record("tcp")
                # 调用 ehlo 完成当前阶段的外部交互或状态处理。
                client.ehlo()
                # 根据 bool(config.get('starttls', True)) 选择对应业务分支。
                if bool(config.get("starttls", True)):
                    # 调用 starttls 完成当前阶段的外部交互或状态处理。
                    client.starttls(context=context)
                    # 调用 ehlo 完成当前阶段的外部交互或状态处理。
                    client.ehlo()
                    # 调用 record 完成当前阶段的外部交互或状态处理。
                    record("tls")
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:
                    # 明文 SMTP 一律拒绝，必须 SSL 或 STARTTLS。
                    raise ValueError("notification_smtp_tls_required")
                # 调用 transmit 完成当前阶段的外部交互或状态处理。
                transmit(client)

    # 调用 to_thread 完成当前阶段的外部交互或状态处理。
    await asyncio.to_thread(send)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {"transport": "smtp", "accepted": True}


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "allowed_notification_hosts",
    "deliver_smtp",
    "deliver_webhook",
    "delivery_failure_code",
    "validate_notification_host",
]
