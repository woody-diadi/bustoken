"""R09 通知状态机验收：真实 MySQL，SMTP 显式替身，绝不投递外部邮件。"""

# 通知测试复用现有隔离流程，只替换 SMTP 和凭据读取边界。
from datetime import timedelta

# 装配 AsyncMock 依赖，使 test_r09_notification_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 uuid4 依赖，使 test_r09_notification_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_r09_notification_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.alerting，避免在本模块复制其规则
from app.domains.alerting import runtime

# 复用真实实现 app.domains.alerting.models，避免在本模块复制其规则
from app.domains.alerting.models import EnterpriseAlertDelivery

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import NotificationChannel

# 复用真实实现 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import Credential

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import (
    LocalFlow,
)

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import (
    local_flow as local_flow,
)

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import (
    local_schema as local_schema,
)

# 复用真实实现 test.integration.test_tasking_concurrency，避免在本模块复制其规则
from test.integration.test_tasking_concurrency import _delivery


async def notification_target(sessions: async_sessionmaker[AsyncSession]) -> tuple[int, int]:
    """建立随机测试通知，收件人固定使用不可投递的 .invalid 地址。"""
    # 使用已有的事件/投递样本构造器，真实写入关联表与队列。
    delivery_id = await _delivery(sessions)
    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
    async with sessions.begin() as db:
        # 为 notification_target 准备 credential 场景数据
        credential = Credential(
            enterprise_id=1,
            scope="enterprise",
            scope_key="enterprise:1",
            domain="notification",
            label="R09 local only",
            status="active",
        )
        # 通过 db.add 维护 notification_target 的阶段集合，使后续成员处理基于最新状态
        db.add(credential)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 notification_target 准备 channel 场景数据
        channel = NotificationChannel(
            enterprise_id=1,
            credential_id=credential.id,
            channel_code=uuid4().hex,
            name="R09",
            channel_type="smtp",
            public_config={},
            status="active",
        )
        # 通过 db.add 维护 notification_target 的阶段集合，使后续成员处理基于最新状态
        db.add(channel)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 notification_target 准备 delivery 场景数据
        delivery = await db.get(EnterpriseAlertDelivery, delivery_id)
        # 核对 delivery 满足 notification_target 的预期契约
        assert delivery is not None
        # 为 notification_target 准备 delivery.notification_channel_id 场景数据
        delivery.notification_channel_id = channel.id
        # 将 delivery_id、channel.id 交还调用方，作为 notification_target 的处理结果
        return delivery_id, channel.id


@pytest.mark.asyncio
async def test_failed_notification_retries_then_stops_after_acceptance(
    local_flow: LocalFlow,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """失败与下次时间落库；到期后接受一次，成功记录不再被领取。"""
    # SMTP 替身只记录参数并返回本地结果，不调用任何真实传输。
    flow = local_flow
    # 为 failed_notification_retries_then_stops_after_acceptance 准备 (delivery_id, _) 场景数据
    delivery_id, _ = await notification_target(flow.sessions)
    # 为 failed_notification_retries_then_stops_after_acceptance 准备 sender 场景数据
    sender = AsyncMock(side_effect=[OSError("local simulated failure"), {"transport": "smtp", "accepted": True}])
    # 为 failed_notification_retries_then_stops_after_acceptance 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "async_session", flow.sessions)
    # 为 failed_notification_retries_then_stops_after_acceptance 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "read_configuration_secret", AsyncMock(return_value="r09-test-only"))
    # 为 failed_notification_retries_then_stops_after_acceptance 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "deliver_smtp", sender)
    # 为 failed_notification_retries_then_stops_after_acceptance 准备 first 场景数据
    first = await runtime.run_enterprise_alert_delivery_pass()
    # 核对 first 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
    assert first["failed"] == 1 and first["sent"] == 0
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as db:
        # 为 failed_notification_retries_then_stops_after_acceptance 准备 delivery 场景数据
        delivery = await db.get(EnterpriseAlertDelivery, delivery_id)
        # 核对 delivery 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
        assert delivery is not None
        # 核对 delivery.status、delivery.attempt_count 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
        assert delivery.status == "failed" and delivery.attempt_count == 1
        # 核对 delivery.failure_code 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
        assert delivery.failure_code == "notification_smtp_error"
        # 核对 delivery.next_attempt_at、utc_naive_now 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
        assert delivery.next_attempt_at is not None and delivery.next_attempt_at > utc_naive_now()
        # 核对 delivery.sent_at 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
        assert delivery.sent_at is None
    # 不等待真实退避周期；先证明未到期不发送，再只调整自有测试行的计划时间。
    assert (await runtime.run_enterprise_alert_delivery_pass())["claimed"] == 0
    # 将数据库操作限定在 flow.sessions.begin() 的生命周期内，由上下文完成退出处理
    async with flow.sessions.begin() as db:
        # 为 failed_notification_retries_then_stops_after_acceptance 准备 delivery 场景数据
        delivery = await db.get(EnterpriseAlertDelivery, delivery_id)
        # 核对 delivery 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
        assert delivery is not None
        # 为 failed_notification_retries_then_stops_after_acceptance 准备 delivery.next_attempt_at 场景数据
        delivery.next_attempt_at = utc_naive_now() - timedelta(seconds=1)
    # 为 failed_notification_retries_then_stops_after_acceptance 准备 retried 场景数据
    retried = await runtime.run_enterprise_alert_delivery_pass()
    # 核对 retried 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
    assert retried["sent"] == 1 and retried["failed"] == 0
    # 核对 sender.await_count 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
    assert sender.await_count == 2
    # 核对 sender.await_args.args[索引][索引].endswith、sender.await_args.args 满足 failed_notification_retries_then_stops_after…
    assert sender.await_args.args[0]["recipient"].endswith(".invalid")
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as db:
        # 为 failed_notification_retries_then_stops_after_acceptance 准备 delivery 场景数据
        delivery = await db.get(EnterpriseAlertDelivery, delivery_id)
        # 核对 delivery 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
        assert delivery is not None
        # 核对 delivery.status、delivery.attempt_count 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
        assert delivery.status == "sent" and delivery.attempt_count == 2
        # 核对 delivery.sent_at、delivery.failure_code 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
        assert delivery.sent_at is not None and delivery.failure_code is None
        # 核对 delivery.next_attempt_at 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
        assert delivery.next_attempt_at is None
        # 核对 delivery.response_metadata_redacted 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
        assert delivery.response_metadata_redacted == {"transport": "smtp", "accepted": True}
    # 核对 runtime.run_enterprise_alert_delivery_pass 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
    assert (await runtime.run_enterprise_alert_delivery_pass())["claimed"] == 0
    # 核对 sender.await_count 满足 failed_notification_retries_then_stops_after_acceptance 的预期契约
    assert sender.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "boundary, expected",
    [
        ("inactive_channel", "alert_email_channel_unavailable"),
        ("missing_channel", "alert_email_channel_unavailable"),
        ("inactive_recipient", "alert_delivery_target_unavailable"),
    ],
)
async def test_unavailable_notification_cannot_report_sent(
    local_flow: LocalFlow,
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
    expected: str,
) -> None:
    """停用或缺少必要配置时不调用 SMTP，并持久化可定位错误。"""
    # 通过真实配置行制造异常，不能把模拟接口的 HTTP 200 作为成功依据。
    flow = local_flow
    # 为 unavailable_notification_cannot_report_sent 准备 (delivery_id, channel_id) 场景数据
    delivery_id, channel_id = await notification_target(flow.sessions)
    # 为 unavailable_notification_cannot_report_sent 准备 sender 场景数据
    sender = AsyncMock(side_effect=AssertionError("unavailable target must not send"))
    # 为 unavailable_notification_cannot_report_sent 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "async_session", flow.sessions)
    # 为 unavailable_notification_cannot_report_sent 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "deliver_smtp", sender)
    # 将数据库操作限定在 flow.sessions.begin() 的生命周期内，由上下文完成退出处理
    async with flow.sessions.begin() as db:
        # 为 unavailable_notification_cannot_report_sent 准备 channel 场景数据
        channel = await db.get(NotificationChannel, channel_id)
        # 为 unavailable_notification_cannot_report_sent 准备 delivery 场景数据
        delivery = await db.get(EnterpriseAlertDelivery, delivery_id)
        # 核对 channel、delivery 满足 unavailable_notification_cannot_report_sent 的预期契约
        assert channel is not None and delivery is not None
        # 依据 boundary 区分处理路径，保证 test_unavailable_notification_cannot_report_sent 只执行适用分支
        if boundary == "inactive_channel":
            # 为 unavailable_notification_cannot_report_sent 准备 channel.status 场景数据
            channel.status = "disabled"
        # 依据 boundary 区分处理路径，保证 test_unavailable_notification_cannot_report_sent 只执行适用分支
        elif boundary == "missing_channel":
            # 活跃渠道无凭据已被 DDL 拒绝；这里覆盖队列未绑定渠道的可达配置缺口。
            delivery.notification_channel_id = None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 unavailable_notification_cannot_report_sent 准备 user 场景数据
            user = await db.get(User, delivery.recipient_user_id)
            # 核对 user 满足 unavailable_notification_cannot_report_sent 的预期契约
            assert user is not None
            # 为 unavailable_notification_cannot_report_sent 准备 user.is_active 场景数据
            user.is_active = False
    # 为 unavailable_notification_cannot_report_sent 准备 counts 场景数据
    counts = await runtime.run_enterprise_alert_delivery_pass()
    # 核对 counts 满足 unavailable_notification_cannot_report_sent 的预期契约
    assert counts["failed"] == 1 and counts["sent"] == 0
    # 核对 unavailable_notification_cannot_report_sent 的调用或失败契约，防止仅返回成功而漏验副作用
    sender.assert_not_awaited()
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as db:
        # 为 unavailable_notification_cannot_report_sent 准备 delivery 场景数据
        delivery = await db.get(EnterpriseAlertDelivery, delivery_id)
        # 核对 delivery 满足 unavailable_notification_cannot_report_sent 的预期契约
        assert delivery is not None
        # 核对 delivery.status、delivery.failure_code、expected 满足 unavailable_notification_cannot_report_sent 的预期契约
        assert delivery.status == "failed" and delivery.failure_code == expected
        # 核对 delivery.sent_at 满足 unavailable_notification_cannot_report_sent 的预期契约
        assert delivery.sent_at is None


@pytest.mark.asyncio
async def test_retry_limit_is_persisted_and_excludes_future_claims(
    local_flow: LocalFlow,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """持续失败达到上限后停止自动重试，保留错误供人工处理。"""
    # 每一轮均真实领取和提交，只有重试时间由测试推进。
    flow = local_flow
    # 为 retry_limit_is_persisted_and_excludes_future_claims 准备 (delivery_id, _) 场景数据
    delivery_id, _ = await notification_target(flow.sessions)
    # 为 retry_limit_is_persisted_and_excludes_future_claims 准备 sender 场景数据
    sender = AsyncMock(side_effect=OSError("local simulated failure"))
    # 为 retry_limit_is_persisted_and_excludes_future_claims 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "async_session", flow.sessions)
    # 为 retry_limit_is_persisted_and_excludes_future_claims 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "read_configuration_secret", AsyncMock(return_value="r09-test-only"))
    # 为 retry_limit_is_persisted_and_excludes_future_claims 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(runtime, "deliver_smtp", sender)
    # 逐轮处理 range、runtime.MAX_DELIVERY_ATTEMPTS，使 test_retry_limit_is_persisted_and_excludes_future_claims 按声明的范围推进
    for attempt in range(1, runtime.MAX_DELIVERY_ATTEMPTS + 1):
        # 将数据库操作限定在 flow.sessions.begin() 的生命周期内，由上下文完成退出处理
        async with flow.sessions.begin() as db:
            # 为 retry_limit_is_persisted_and_excludes_future_claims 准备 delivery 场景数据
            delivery = await db.get(EnterpriseAlertDelivery, delivery_id)
            # 核对 delivery 满足 retry_limit_is_persisted_and_excludes_future_claims 的预期契约
            assert delivery is not None
            # 为 retry_limit_is_persisted_and_excludes_future_claims 准备 delivery.next_attempt_at 场景数据
            delivery.next_attempt_at = utc_naive_now() - timedelta(seconds=1)
        # 核对 runtime.run_enterprise_alert_delivery_pass 满足 retry_limit_is_persisted_and_excludes_future_claims 的预期契约
        assert (await runtime.run_enterprise_alert_delivery_pass())["failed"] == 1
        # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
        async with flow.sessions() as db:
            # 为 retry_limit_is_persisted_and_excludes_future_claims 准备 delivery 场景数据
            delivery = await db.get(EnterpriseAlertDelivery, delivery_id)
            # 核对 delivery、delivery.attempt_count、attempt 满足 retry_limit_is_persisted_and_excludes_future_claims 的预期契约
            assert delivery is not None and delivery.attempt_count == attempt
    # suppressed 不会被下一次正常扫描当成可重试工作。
    async with flow.sessions() as db:
        # 为 retry_limit_is_persisted_and_excludes_future_claims 准备 delivery 场景数据
        delivery = await db.get(EnterpriseAlertDelivery, delivery_id)
        # 核对 delivery 满足 retry_limit_is_persisted_and_excludes_future_claims 的预期契约
        assert delivery is not None
        # 核对 delivery.status、delivery.next_attempt_at 满足 retry_limit_is_persisted_and_excludes_future_claims 的预期契约
        assert delivery.status == "suppressed" and delivery.next_attempt_at is None
        # 核对 delivery.failure_code 满足 retry_limit_is_persisted_and_excludes_future_claims 的预期契约
        assert delivery.failure_code == "notification_smtp_error"
    # 核对 runtime.run_enterprise_alert_delivery_pass 满足 retry_limit_is_persisted_and_excludes_future_claims 的预期契约
    assert (await runtime.run_enterprise_alert_delivery_pass())["claimed"] == 0
    # 核对 sender.await_count、runtime.MAX_DELIVERY_ATTEMPTS 满足 retry_limit_is_persisted_and_excludes_future_claims 的预期契约
    assert sender.await_count == runtime.MAX_DELIVERY_ATTEMPTS
