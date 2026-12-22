"""Side-effect-free notification and report delivery verification.

通知通道与报表投递的人工校验。

英文摘要写 side-effect-free，实际会按目标通道真实外呼；测试载荷带 [TEST] 水印，不是空跑。限流：同一企业 running<=2、同一用户每分钟<=5、同一目标每天<=10、同一企业每天<=100。非管理员邮件收件人必须是本人或已验证名单。
"""

# 模块说明：实现 delivery_verification 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

import asyncio
from contextlib import ExitStack

# 装配 csv 依赖，使 delivery_verification 使用标准接口完成其职责
import csv

# 装配 timedelta 依赖，使 delivery_verification 使用标准接口完成其职责
from datetime import timedelta

# 装配 hashlib 依赖，使 delivery_verification 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 delivery_verification 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 delivery_verification 使用标准接口完成其职责
from pathlib import Path

# 装配 tempfile 依赖，使 delivery_verification 使用标准接口完成其职责
import tempfile

# 装配 time 依赖，使 delivery_verification 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 delivery_verification 使用标准接口完成其职责
from typing import Any

# 装配 uuid 依赖，使 delivery_verification 使用标准接口完成其职责
import uuid

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 Workbook 依赖，使 delivery_verification 使用标准接口完成其职责
from openpyxl import Workbook

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.alerting.models，避免在本模块复制其规则
from app.domains.alerting.models import DeliveryTest

# 复用共享边界 app.domains.alerting.transports，避免在本模块复制其规则
from app.domains.alerting.transports import (
    deliver_smtp,
    deliver_webhook,
    delivery_failure_code,
)

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ExportSchedule, NotificationChannel

# 复用共享边界 app.domains.configuration.secrets，避免在本模块复制其规则
from app.domains.configuration.secrets import read_configuration_secret
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 渠道测试仍属基础能力，只有报表日程测试检查商业组件与人数。
from app.domains.platform.services.licensing_enforcement import require_report_delivery

# 复用共享边界 app.utils.file_io，避免在本模块复制其规则
from app.utils.file_io import file_sha256

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as _now


# 业务意图：Safe validation/rate-limit failure exposed by the API boundary.
class DeliveryTestError(ValueError):
    """Safe validation/rate-limit failure exposed by the API boundary.

    投递校验在 API 边界暴露的安全失败，含稳定错误码与 HTTP 状态。
    """

    # 业务意图：记录错误码，默认 HTTP 400。
    def __init__(self, code: str, *, status_code: int = 400) -> None:
        """记录错误码，默认 HTTP 400。"""
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(code)


# 业务意图：按通道类型取出限流与脱敏用的目标地址。
def _target(channel_type: str, config: dict[str, Any]) -> str:
    """按通道类型取出限流与脱敏用的目标地址。"""
    # 根据 channel_type == 'smtp' 选择对应业务分支。
    if channel_type == "smtp":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return str(config.get("recipient") or "")
    # IM 与 webhook 共用 URL 作为限流目标。
    if channel_type in {"webhook", "im"}:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return str(config.get("url") or "")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "in-app"


# 业务意图：对邮箱或 URL 做脱敏，避免测试记录泄露完整目标。
def _mask(value: str) -> str:
    """对邮箱或 URL 做脱敏，避免测试记录泄露完整目标。"""
    # 根据 '@' in value 选择对应业务分支。
    if "@" in value:
        # 调用 rsplit 获取 (local, domain)，供后续业务分支继续处理。
        local, domain = value.rsplit("@", 1)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{local[:1]}***@{domain}"
    # 根据 value.startswith('http') 选择对应业务分支。
    if value.startswith("http"):
        # 装配 urlparse 依赖，使 _mask 使用标准接口完成其职责
        from urllib.parse import urlparse

        # 调用 urlparse 获取 parsed，供后续业务分支继续处理。
        parsed = urlparse(value)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{parsed.scheme}://{parsed.hostname or 'invalid'}/***"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value[:2] + "***" if len(value) > 2 else "***"


# 业务意图：判断失败是否值得重试：超时、OS 错误或 HTTP 5xx。
def _retryable(exc: Exception) -> bool:
    """判断失败是否值得重试：超时、OS 错误或 HTTP 5xx。"""
    # 根据 isinstance(exc, (httpx.TimeoutException, OSError)) 选择对应业务分支。
    if isinstance(exc, (httpx.TimeoutException, OSError)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True
    # 根据 isinstance(exc, httpx.HTTPStatusError) 选择对应业务分支。
    if isinstance(exc, httpx.HTTPStatusError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return exc.response.status_code >= 500
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return False


# 业务意图：把内部失败码映射成可展示的排查建议，不回传原始异常。
def _safe_failure_detail(code: str) -> str:
    """把内部失败码映射成可展示的排查建议，不回传原始异常。"""
    # 准备 suggestions，作为当前流程的中间状态或输出数据。
    suggestions = {
        "delivery_test_sample_failed": "样例报表生成失败，请检查临时目录权限和剩余空间。",
        "delivery_test_interrupted": "投递验证已中断，请核实收件结果后再试。",
        "delivery_test_lease_expired": "投递验证超时，结果未知，请核实收件结果后再试。",
        "notification_timeout": "检查网络连通性、代理配置和目标端响应时间。",
        "notification_smtp_error": "检查 SMTP 端口、TLS、认证信息和收件人策略。",
        "notification_host_not_allowed": "将目标主机加入通知主机白名单后重试。",
        "notification_host_unresolvable": "检查 DNS 配置和目标主机名。",
        "notification_host_unsafe": "目标解析到受限地址，不能用于外部投递。",
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return suggestions.get(code, "检查通道公开配置、凭据和目标服务状态后重试。")


# 业务意图：覆盖测试收件人与 [TEST] 主题，并校验非管理员权限。
def _smtp_recipient(config: dict[str, Any], user: User, requested: Any) -> dict[str, Any]:
    """覆盖测试收件人与 [TEST] 主题，并校验非管理员权限。

    Raises:
        DeliveryTestError: 缺少收件人或收件人不在允许名单。
    """
    # 调用 dict 获取 updated，供后续业务分支继续处理。
    updated = dict(config)
    # 调用 strip 获取 recipient，供后续业务分支继续处理。
    recipient = str(requested or user.email or "").strip()
    # 准备 verified，作为当前流程的中间状态或输出数据。
    verified = {str(item).lower() for item in config.get("verified_recipients", []) if item}
    # 调用 lower 获取 own，供后续业务分支继续处理。
    own = str(user.email or "").lower()
    # 根据 not recipient 选择对应业务分支。
    if not recipient:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise DeliveryTestError("delivery_test_recipient_required")
    # 非管理员只能测给自己或已验证收件人。
    if not user.is_admin() and recipient.lower() not in verified | ({own} if own else set()):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise DeliveryTestError("delivery_test_recipient_forbidden", status_code=403)
    # 准备 updated['recipient']，作为当前流程的中间状态或输出数据。
    updated["recipient"] = recipient
    # 测试邮件主题强制带 [TEST]，避免被当成正式告警。
    updated["subject"] = "[TEST] QUOTA-EQ delivery verification"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return updated


# 业务意图：按企业并发、用户分钟级、目标日级和企业日级限制测试次数。
TEST_LEASE = timedelta(minutes=5)
TRANSPORT_TIMEOUT = 90


async def reap_delivery_tests(db: AsyncSession, enterprise_id: int | None = None) -> int:
    """Release only abandoned attempts. Never retry a potentially accepted message."""
    now = _now()
    conditions = [DeliveryTest.status == "running", DeliveryTest.created_at <= now - TEST_LEASE]
    if enterprise_id is not None:
        conditions.append(DeliveryTest.enterprise_id == enterprise_id)
    abandoned = (
        await db.scalars(
            select(DeliveryTest)
            .where(*conditions)
            .order_by(DeliveryTest.id)
            .limit(100)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
    ).all()
    for item in abandoned:
        item.status = "failed"
        item.completed_at = now
        item.failure_code = "delivery_test_lease_expired"
        item.failure_detail = _safe_failure_detail(item.failure_code)
        item.stages = [{"stage": "execution", "status": "failed", "error_code": item.failure_code}]
        item.retryable = False
    if abandoned:
        await db.flush()
    return len(abandoned)


async def _enforce_limits(
    db: AsyncSession,
    *,
    enterprise_id: int,
    user_id: int,
    target_hash: bytes,
) -> None:
    """Serialize admission and the running-row insert, even when there are no test rows yet."""
    await db.scalar(select(Enterprise.id).where(Enterprise.id == enterprise_id).with_for_update())
    await db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    await reap_delivery_tests(db, enterprise_id)
    now = _now()
    tenant = DeliveryTest.enterprise_id == enterprise_id
    day = DeliveryTest.created_at >= now - timedelta(days=1)
    for limit, conditions, error in (
        (2, (tenant, DeliveryTest.status == "running"), "delivery_test_concurrency_limited"),
        (
            5,
            (DeliveryTest.requested_by_user_id == user_id, DeliveryTest.created_at >= now - timedelta(minutes=1)),
            "delivery_test_rate_limited",
        ),
        (10, (tenant, DeliveryTest.target_hash == target_hash, day), "delivery_test_rate_limited"),
        (100, (tenant, day), "delivery_test_rate_limited"),
    ):
        ids = (await db.scalars(select(DeliveryTest.id).where(*conditions).limit(limit).with_for_update())).all()
        if len(ids) >= limit:
            raise DeliveryTestError(error, status_code=429)


async def _new_test(
    db: AsyncSession,
    *,
    enterprise_id: int,
    user_id: int,
    test_type: str,
    channel_type: str,
    target: str,
    channel_id: int | None = None,
    schedule_id: int | None = None,
) -> DeliveryTest:
    """校验限流后写入一条 running 测试记录并提交。"""
    # 用小写规范化后的目标做日限额哈希，避免大小写绕过。
    target_hash = hashlib.sha256(target.strip().lower().encode("utf-8")).digest()
    # 调用 _enforce_limits 完成当前阶段的外部交互或状态处理。
    await _enforce_limits(
        db,
        enterprise_id=enterprise_id,
        user_id=user_id,
        target_hash=target_hash,
    )
    # 调用 DeliveryTest 获取 item，供后续业务分支继续处理。
    item = DeliveryTest(
        enterprise_id=enterprise_id,
        requested_by_user_id=user_id,
        notification_channel_id=channel_id,
        export_schedule_id=schedule_id,
        test_type=test_type,
        channel_type=channel_type,
        target_masked=_mask(target),
        target_hash=target_hash,
        status="running",
        correlation_id=uuid.uuid4().hex,
        stages=[],
        created_at=_now(),
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(item)
    await db.commit()
    return item


async def _secret(db: AsyncSession, channel: NotificationChannel) -> str:
    """读取通道凭据：SMTP 用 smtp_password，其余用 webhook_secret。"""
    # 根据 channel.credential_id is None 选择对应业务分支。
    if channel.credential_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise DeliveryTestError("notification_channel_credential_missing")
    # 准备 purpose，作为当前流程的中间状态或输出数据。
    purpose = "smtp_password" if channel.channel_type == "smtp" else "webhook_secret"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await read_configuration_secret(
        db,
        enterprise_id=channel.enterprise_id,
        credential_id=channel.credential_id,
        domain="notification",
        purpose=purpose,
    )


# 业务意图：按通道类型真实投递；IM 复用 webhook，站内信只记成功不外呼。
async def _run_transport(
    *,
    channel_type: str,
    config: dict[str, Any],
    secret: str,
    payload: dict[str, Any],
    attachment: Path | None,
    stages: list[dict[str, Any]],
) -> dict[str, Any]:
    """按通道类型真实投递；IM 复用 webhook，站内信只记成功不外呼。"""
    # 根据 channel_type == 'smtp' 选择对应业务分支。
    if channel_type == "smtp":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await deliver_smtp(
            config,
            payload,
            secret,
            attachment_path=attachment,
            diagnostics=stages,
        )
    # IM 复用 webhook 传输与签名，不单独实现协议。
    if channel_type in {"webhook", "im"}:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await deliver_webhook(config, payload, secret, diagnostics=stages)
    # 站内信不外呼，只记成功阶段供界面展示。
    if channel_type == "in_app":
        # 调用 append 完成当前阶段的外部交互或状态处理。
        stages.append({"stage": "in_app", "status": "succeeded"})
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"transport": "in_app", "accepted": True}
    # 显式终止当前流程并向上层传递可识别的错误。
    raise DeliveryTestError("notification_channel_type_invalid")


# 业务意图：执行一次外呼或站内校验，并回写成功/失败、耗时与阶段。
async def _complete_test(db, item, *, started, stages, metadata, code, retryable):
    """A separate transaction lets a failed caller or cancellation still release the slot."""
    async with AsyncSession(bind=db.bind, expire_on_commit=False) as completion:
        attempt = await completion.scalar(
            select(DeliveryTest)
            .where(
                DeliveryTest.id == item.id,
                DeliveryTest.enterprise_id == item.enterprise_id,
                DeliveryTest.correlation_id == item.correlation_id,
                DeliveryTest.requested_by_user_id == item.requested_by_user_id,
            )
            .with_for_update()
        )
        if attempt is None:
            raise DeliveryTestError("delivery_test_not_found", status_code=404)
        if attempt.status != "running":
            return attempt
        attempt.status = "failed" if code else "succeeded"
        attempt.result_redacted = metadata
        attempt.stages = stages
        attempt.failure_code = code
        attempt.failure_detail = _safe_failure_detail(code) if code else None
        attempt.retryable = retryable
        attempt.duration_ms = max(0, int((time.monotonic() - started) * 1000))
        attempt.completed_at = _now()
        await completion.commit()
        return attempt


async def _execute(
    db: AsyncSession,
    item: DeliveryTest,
    *,
    config: dict[str, Any],
    secret: str,
    payload: dict[str, Any],
    sample_format: str | None = None,
) -> DeliveryTest:
    """Prepare, hash, deliver and close one bounded attempt under its server-generated owner token."""
    started = time.monotonic()
    stages: list[dict[str, Any]] = []
    stage = "sample" if sample_format is not None else "send"
    code, metadata, retryable = None, None, False
    try:
        with ExitStack() as stack:
            attachment = None
            if sample_format is not None:
                temp = stack.enter_context(tempfile.TemporaryDirectory(prefix="quota-eq-delivery-test-"))
                report = _write_sample_report(Path(temp), sample_format, item.correlation_id)
                payload.update(file_name=report.name, file_sha256=file_sha256(report))
                if item.channel_type == "smtp":
                    attachment = report
                stages.append({"stage": stage, "status": "succeeded"})
            stage = "send"
            if _now() + timedelta(seconds=TRANSPORT_TIMEOUT) >= item.created_at + TEST_LEASE:
                raise DeliveryTestError("delivery_test_lease_expired")
            async with asyncio.timeout(TRANSPORT_TIMEOUT):
                metadata = await _run_transport(
                    channel_type=item.channel_type,
                    config=config,
                    secret=secret,
                    payload=payload,
                    attachment=attachment,
                    stages=stages,
                )
    except asyncio.CancelledError:
        code = "delivery_test_interrupted"
        stages.append({"stage": stage, "status": "failed", "error_code": code})
        await asyncio.shield(
            _complete_test(db, item, started=started, stages=stages, metadata=None, code=code, retryable=False)
        )
        raise
    except Exception as exc:
        if stage == "sample":
            code = "delivery_test_sample_failed"
        elif isinstance(exc, DeliveryTestError):
            code = exc.code
        elif isinstance(exc, TimeoutError):
            code = "notification_timeout"
        else:
            code = delivery_failure_code(exc)
        retryable = _retryable(exc)
        if not stages or stages[-1].get("status") != "failed":
            stages.append({"stage": stage, "status": "failed", "error_code": code})
    return await asyncio.shield(
        _complete_test(db, item, started=started, stages=stages, metadata=metadata, code=code, retryable=retryable)
    )


async def test_channel(
    db: AsyncSession,
    *,
    user: User,
    enterprise_id: int,
    channel: NotificationChannel | None,
    draft: dict[str, Any] | None,
    recipient: Any = None,
) -> DeliveryTest:
    """对已保存通道或草稿配置做一次真实投递校验。

    草稿通道除 in_app 外必须带 secret。SMTP 会改写收件人与 [TEST] 主题。
    """
    # 根据 channel is not None 选择对应业务分支。
    if channel is not None:
        # 准备 channel_type，作为当前流程的中间状态或输出数据。
        channel_type = channel.channel_type
        # 调用 dict 获取 config，供后续业务分支继续处理。
        config = dict(channel.public_config or {})
        # 准备 secret，作为当前流程的中间状态或输出数据。
        secret = await _secret(db, channel) if channel_type != "in_app" else ""
        # 准备 channel_id，作为当前流程的中间状态或输出数据。
        channel_id = channel.id
        # 准备 test_type，作为当前流程的中间状态或输出数据。
        test_type = "channel"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 draft，作为当前流程的中间状态或输出数据。
        draft = draft or {}
        # 调用 str 获取 channel_type，供后续业务分支继续处理。
        channel_type = str(draft.get("channel_type") or "")
        # 调用 dict 获取 config，供后续业务分支继续处理。
        config = dict(draft.get("public_config") or {})
        # 调用 str 获取 secret，供后续业务分支继续处理。
        secret = str(draft.get("secret") or "")
        # 准备 channel_id，作为当前流程的中间状态或输出数据。
        channel_id = None
        # 准备 test_type，作为当前流程的中间状态或输出数据。
        test_type = "channel_draft"
        # 根据 channel_type != 'in_app' and (not secret) 选择对应业务分支。
        if channel_type != "in_app" and not secret:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise DeliveryTestError("notification_channel_credential_missing")
    # 根据 channel_type == 'smtp' 选择对应业务分支。
    if channel_type == "smtp":
        # 调用 _smtp_recipient 获取 config，供后续业务分支继续处理。
        config = _smtp_recipient(config, user, recipient)
    # 调用 _target 获取 target，供后续业务分支继续处理。
    target = _target(channel_type, config)
    # 根据 not target 选择对应业务分支。
    if not target:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise DeliveryTestError("delivery_test_target_required")
    # 调用 _new_test 获取 item，供后续业务分支继续处理。
    item = await _new_test(
        db,
        enterprise_id=enterprise_id,
        user_id=user.id,
        test_type=test_type,
        channel_type=channel_type,
        target=target,
        channel_id=channel_id,
    )
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "type": "delivery_test",
        # 外呼载荷带 [TEST] 水印，便于对端识别测试流量。
        "marker": "[TEST]",
        "correlation_id": item.correlation_id,
        "message": "QUOTA-EQ notification channel verification",
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await _execute(db, item, config=config, secret=secret, payload=payload)


# 业务意图：生成带 TEST DATA 水印的样例报表，避免测试投递真实业务数据。
def _write_sample_report(directory: Path, file_format: str, correlation_id: str) -> Path:
    """生成带 TEST DATA 水印的样例报表，避免测试投递真实业务数据。"""
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = [["watermark", "correlation_id", "sample"], ["TEST DATA - NOT FOR PRODUCTION", correlation_id, "1"]]
    # 根据 file_format == 'xlsx' 选择对应业务分支。
    if file_format == "xlsx":
        # 准备 path，作为当前流程的中间状态或输出数据。
        path = directory / "quota-eq-test-report.xlsx"
        # 调用 Workbook 获取 workbook，供后续业务分支继续处理。
        workbook = Workbook()
        # 准备 sheet，作为当前流程的中间状态或输出数据。
        sheet = workbook.active
        # 准备 sheet.title，作为当前流程的中间状态或输出数据。
        sheet.title = "TEST"
        # 遍历 rows，逐项执行当前集合的处理逻辑。
        for row in rows:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            sheet.append(row)
        # 调用 save 完成当前阶段的外部交互或状态处理。
        workbook.save(path)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return path
    # 根据 file_format == 'json' 选择对应业务分支。
    if file_format == "json":
        # 准备 path，作为当前流程的中间状态或输出数据。
        path = directory / "quota-eq-test-report.json"
        # 调用 write_text 完成当前阶段的外部交互或状态处理。
        path.write_text(
            json.dumps({"watermark": rows[1][0], "correlation_id": correlation_id, "sample": 1}),
            encoding="utf-8",
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return path
    # 准备 path，作为当前流程的中间状态或输出数据。
    path = directory / "quota-eq-test-report.csv"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        # 调用 writerows 完成当前阶段的外部交互或状态处理。
        csv.writer(stream).writerows(rows)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return path


# 业务意图：对导出计划或其草稿做一次带样例附件的真实投递校验。
async def test_schedule(
    db: AsyncSession,
    *,
    user: User,
    enterprise_id: int,
    schedule: ExportSchedule | None,
    draft: dict[str, Any] | None,
    recipient: Any = None,
) -> DeliveryTest:
    """对导出计划或其草稿做一次带样例附件的真实投递校验。"""
    # 查询凭证、生成附件和外部投递前检查，服务内部调用也不能绕过。
    filters = schedule.filter_spec if schedule is not None else (draft or {}).get("filter_spec")
    # 等待 require_report_delivery 完成 test_schedule 此阶段的边界操作
    await require_report_delivery(db, filters)
    # 根据 schedule is not None 选择对应业务分支。
    if schedule is not None:
        # 准备 channel_id，作为当前流程的中间状态或输出数据。
        channel_id = schedule.notification_channel_id
        # 准备 file_format，作为当前流程的中间状态或输出数据。
        file_format = schedule.format
        # 准备 schedule_id，作为当前流程的中间状态或输出数据。
        schedule_id = schedule.id
        # 准备 test_type，作为当前流程的中间状态或输出数据。
        test_type = "schedule"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 draft，作为当前流程的中间状态或输出数据。
        draft = draft or {}
        # 调用 get 获取 channel_id，供后续业务分支继续处理。
        channel_id = draft.get("notification_channel_id")
        # 调用 str 获取 file_format，供后续业务分支继续处理。
        file_format = str(draft.get("format") or "csv")
        # 准备 schedule_id，作为当前流程的中间状态或输出数据。
        schedule_id = None
        # 准备 test_type，作为当前流程的中间状态或输出数据。
        test_type = "schedule_draft"
    # 根据 not isinstance(channel_id, int) 选择对应业务分支。
    if not isinstance(channel_id, int):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise DeliveryTestError("export_notification_channel_required")
    # 调用 scalar 获取 channel，供后续业务分支继续处理。
    channel = await db.scalar(
        select(NotificationChannel).where(
            NotificationChannel.id == channel_id,
            NotificationChannel.enterprise_id == enterprise_id,
        )
    )
    # 根据 channel is None 选择对应业务分支。
    if channel is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise DeliveryTestError("export_notification_channel_unavailable", status_code=404)
    # 调用 dict 获取 config，供后续业务分支继续处理。
    config = dict(channel.public_config or {})
    # 根据 channel.channel_type == 'smtp' 选择对应业务分支。
    if channel.channel_type == "smtp":
        # 调用 _smtp_recipient 获取 config，供后续业务分支继续处理。
        config = _smtp_recipient(config, user, recipient)
    # 调用 _target 获取 target，供后续业务分支继续处理。
    target = _target(channel.channel_type, config)
    # 准备 secret，作为当前流程的中间状态或输出数据。
    secret = await _secret(db, channel) if channel.channel_type != "in_app" else ""
    # 调用 _new_test 获取 item，供后续业务分支继续处理。
    item = await _new_test(
        db,
        enterprise_id=enterprise_id,
        user_id=user.id,
        test_type=test_type,
        channel_type=channel.channel_type,
        target=target,
        channel_id=channel.id,
        schedule_id=schedule_id,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    return await _execute(
        db,
        item,
        config=config,
        secret=secret,
        sample_format=file_format,
        payload={"type": "report_delivery_test", "marker": "[TEST]", "correlation_id": item.correlation_id},
    )


__all__ = ["DeliveryTestError", "test_channel", "test_schedule"]
