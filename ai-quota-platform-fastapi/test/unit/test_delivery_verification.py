"""覆盖测试模块 test delivery verification 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_delivery_verification 的职责、边界和可观察行为。
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_delivery_verification 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_delivery_verification 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.alerting，避免在本模块复制其规则
from app.domains.alerting import delivery_api

# 复用真实实现 app.domains.alerting，避免在本模块复制其规则
from app.domains.alerting import delivery_verification as verification


# 业务意图：验证 方法 test_delivery_verification_routes_cover_saved_drafts_and_history 覆盖的业务场景、约束条件和异常边界。
def test_delivery_verification_routes_cover_saved_drafts_and_history():
    """验证 方法 test_delivery_verification_routes_cover_saved_drafts_and_history 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 paths，作为当前流程的中间状态或输出数据。
    paths = {route.path for route in delivery_api.router.routes}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert paths == {
        "/api/v1/notifications/channels/{channel_id}/tests",
        "/api/v1/notifications/channel-drafts/tests",
        "/api/v1/exports/schedules/{schedule_id}/tests",
        "/api/v1/exports/schedule-drafts/tests",
        "/api/v1/delivery-tests",
        "/api/v1/delivery-tests/{test_id}",
    }


# 业务意图：验证 方法 test_sample_report_is_small_watermarked_and_correlation_scoped 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize("file_format", ["csv", "json", "xlsx"])
def test_sample_report_is_small_watermarked_and_correlation_scoped(tmp_path: Path, file_format: str):
    """验证 方法 test_sample_report_is_small_watermarked_and_correlation_scoped 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _write_sample_report 获取 path，供后续业务分支继续处理。
    path = verification._write_sample_report(tmp_path, file_format, "correlation-123")

    # 保证内部不变量成立，避免无效状态继续传播。
    assert path.exists()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert path.stat().st_size < 20_000
    # 根据 file_format != 'xlsx' 选择对应业务分支。
    if file_format != "xlsx":
        # 调用 read_text 获取 content，供后续业务分支继续处理。
        content = path.read_text(encoding="utf-8-sig")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "TEST" in content
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "correlation-123" in content


# 业务意图：验证 方法 test_test_transport_reuses_production_smtp_sender 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_test_transport_reuses_production_smtp_sender(monkeypatch):
    """验证 方法 test_test_transport_reuses_production_smtp_sender 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 observed，作为当前流程的中间状态或输出数据。
    observed = {}

    # 业务意图：为测试场景构造 方法 fake_sender 所需的输入、状态或替身。
    async def fake_sender(config, payload, secret, *, attachment_path=None, diagnostics=None):
        """为测试场景构造 方法 fake_sender 所需的输入、状态或替身。"""
        # 调用 update 完成当前阶段的外部交互或状态处理。
        observed.update(
            config=config,
            payload=payload,
            secret=secret,
            attachment_path=attachment_path,
        )
        # 调用 append 完成当前阶段的外部交互或状态处理。
        diagnostics.append({"stage": "send", "status": "succeeded"})
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"transport": "smtp", "accepted": True}

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(verification, "deliver_smtp", fake_sender)
    # 准备 stages，作为当前流程的中间状态或输出数据。
    stages = []
    # 调用 _run_transport 获取 result，供后续业务分支继续处理。
    result = await verification._run_transport(
        channel_type="smtp",
        config={"recipient": "a@example.com"},
        secret="transient-secret",
        payload={"marker": "[TEST]"},
        attachment=None,
        stages=stages,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == {"transport": "smtp", "accepted": True}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert observed["payload"] == {"marker": "[TEST]"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stages == [{"stage": "send", "status": "succeeded"}]


# 业务意图：验证 方法 test_non_system_admin_cannot_redirect_smtp_to_unverified_recipient 覆盖的业务场景、约束条件和异常边界。
def test_non_system_admin_cannot_redirect_smtp_to_unverified_recipient():
    """验证 方法 test_non_system_admin_cannot_redirect_smtp_to_unverified_recipient 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：封装测试场景使用的类型 EnterpriseOwner 状态、数据或协议替身。
    class EnterpriseOwner:
        """封装测试场景使用的类型 EnterpriseOwner 状态、数据或协议替身。"""

        # 准备 email，作为当前流程的中间状态或输出数据。
        email = "owner@example.com"

        # 业务意图：为测试场景构造 方法 is_admin 所需的输入、状态或替身。
        @staticmethod
        def is_admin():
            """为测试场景构造 方法 is_admin 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(verification.DeliveryTestError) as exc:
        # 调用 _smtp_recipient 完成当前阶段的外部交互或状态处理。
        verification._smtp_recipient(
            {"verified_recipients": ["verified@example.com"]},
            EnterpriseOwner(),
            "outside@example.com",
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert exc.value.code == "delivery_test_recipient_forbidden"


# 业务意图：验证 方法 test_masking_never_returns_full_target 覆盖的业务场景、约束条件和异常边界。
def test_masking_never_returns_full_target():
    """验证 方法 test_masking_never_returns_full_target 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert verification._mask("owner@example.com") != "owner@example.com"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert verification._mask("https://hooks.example.com/private/token") == "https://hooks.example.com/***"


# 业务意图：验证 方法 test_schedule_test_does_not_advance_production_schedule 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
# 本用例只验证已授权后的内容/日历，真实门禁由 P2 独立场景覆盖。
@pytest.mark.usefixtures("licensed_report_content")
async def test_schedule_test_does_not_advance_production_schedule(monkeypatch):
    """验证 方法 test_schedule_test_does_not_advance_production_schedule 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 schedule，供后续业务分支继续处理。
    schedule = SimpleNamespace(
        filter_spec={},
        id=7,
        enterprise_id=3,
        notification_channel_id=11,
        format="csv",
        last_run_at="unchanged-last",
        next_run_at="unchanged-next",
        status="active",
    )
    # 调用 copy 获取 before，供后续业务分支继续处理。
    before = vars(schedule).copy()
    # 调用 SimpleNamespace 获取 channel，供后续业务分支继续处理。
    channel = SimpleNamespace(
        id=11,
        enterprise_id=3,
        channel_type="in_app",
        public_config={},
    )

    # 业务意图：封装测试场景使用的类型 Session 状态、数据或协议替身。
    class Session:
        """封装测试场景使用的类型 Session 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
        async def scalar(self, _statement):
            """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return channel

    # 调用 SimpleNamespace 获取 item，供后续业务分支继续处理。
    item = SimpleNamespace(correlation_id="test-correlation", channel_type="in_app")

    # 业务意图：为测试场景构造 方法 fake_new_test 所需的输入、状态或替身。
    async def fake_new_test(*_args, **_kwargs):
        """为测试场景构造 方法 fake_new_test 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return item

    # 业务意图：为测试场景构造 方法 fake_execute 所需的输入、状态或替身。
    async def fake_execute(*_args, **_kwargs):
        """为测试场景构造 方法 fake_execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return item

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(verification, "_new_test", fake_new_test)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(verification, "_execute", fake_execute)

    # 调用 test_schedule 获取 result，供后续业务分支继续处理。
    result = await verification.test_schedule(
        Session(),
        user=SimpleNamespace(id=5, email="owner@example.com"),
        enterprise_id=3,
        schedule=schedule,
        draft=None,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result is item
    # 保证内部不变量成立，避免无效状态继续传播。
    assert vars(schedule) == before
