"""Behavioral tests for notification, statement, and strict stream workers."""

# 模块说明：实现 test_background_runtime 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 test_background_runtime 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 test_background_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_background_runtime 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_background_runtime 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord

# 复用真实实现 app.domains.alerting，避免在本模块复制其规则
from app.domains.alerting import transports

# 复用真实实现 app.domains.alerting.transports，避免在本模块复制其规则
from app.domains.alerting.transports import validate_notification_host

# 复用真实实现 app.domains.background_runtime，避免在本模块复制其规则
from app.domains.background_runtime import (
    _freeze_usage_statement,
    _schedule_usage_conditions,
)

# 复用真实实现 app.domains.integrations.content_safety，避免在本模块复制其规则
from app.domains.integrations.content_safety import _validate_provider_endpoint


# 业务意图：为测试场景构造 方法 _public_dns 所需的输入、状态或替身。
def _public_dns(*_args, **_kwargs):
    """为测试场景构造 方法 _public_dns 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [(2, 1, 6, "", ("8.8.8.8", 0))]


# 业务意图：验证 方法 test_external_targets_require_allowlist_and_reject_private_resolution 覆盖的业务场景、约束条件和异常边界。
def test_external_targets_require_allowlist_and_reject_private_resolution(monkeypatch) -> None:
    """验证 方法 test_external_targets_require_allowlist_and_reject_private_resolution 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import background_runtime

    # 复用真实实现 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import content_safety

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(background_runtime.settings, "NOTIFICATION_ALLOWED_HOSTS", "hooks.example.com")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(content_safety.settings, "CONTENT_SAFETY_ALLOWED_HOSTS", "safety.example.com")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(transports.socket, "getaddrinfo", _public_dns)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(content_safety.socket, "getaddrinfo", _public_dns)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert validate_notification_host("hooks.example.com") == "hooks.example.com"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _validate_provider_endpoint("https://safety.example.com/review").endswith("/review")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="not_allowed"):
        # 调用 validate_notification_host 完成当前阶段的外部交互或状态处理。
        validate_notification_host("other.example.com")

    # 业务意图：为测试场景构造 方法 private_dns 所需的输入、状态或替身。
    def private_dns(*_args, **_kwargs):
        """为测试场景构造 方法 private_dns 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [(2, 1, 6, "", ("127.0.0.1", 0))]

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(transports.socket, "getaddrinfo", private_dns)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="unsafe"):
        # 调用 validate_notification_host 完成当前阶段的外部交互或状态处理。
        validate_notification_host("hooks.example.com")


# 业务意图：封装测试场景使用的类型 _StatementSession 状态、数据或协议替身。
class _StatementSession:
    """封装测试场景使用的类型 _StatementSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.items，作为当前流程的中间状态或输出数据。
        self.items = []

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(all=lambda: [])

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, item):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.items.append(item)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 准备 self.items[0].id，作为当前流程的中间状态或输出数据。
        self.items[0].id = 42


# 业务意图：验证 方法 test_export_freezes_statement_and_traceable_lines 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_export_freezes_statement_and_traceable_lines() -> None:
    """验证 方法 test_export_freezes_statement_and_traceable_lines 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _StatementSession 获取 session，供后续业务分支继续处理。
    session = _StatementSession()
    # 调用 SimpleNamespace 获取 schedule，供后续业务分支继续处理。
    schedule = SimpleNamespace(
        id=7,
        enterprise_id=3,
        scope_type="enterprise",
        scope_key="enterprise:3",
        filter_spec={"provider_id": 2},
        filter_hash=b"f" * 32,
    )
    # 调用 SimpleNamespace 获取 record，供后续业务分支继续处理。
    record = SimpleNamespace(
        id=11,
        # 对齐生产导出显式加载的租户字段。
        enterprise_id=3,
        accounting_kind="usage",
        requested_model_raw="gpt-test",
        requested_collection_id=8,
        remote_model_id="remote-test",
        provider_id=2,
        provider_account_id=5,
        target_pool_id=10,
        request_count=1,
        input_tokens=10,
        output_tokens=5,
        cache_read_tokens=0,
        cache_creation_tokens=0,
        reasoning_tokens=0,
        quota_eq_amount=Decimal("0.25"),
    )
    # 调用 _freeze_usage_statement 获取 statement，供后续业务分支继续处理。
    statement = await _freeze_usage_statement(
        session,
        schedule,
        period_start=datetime(2026, 7, 22),
        period_end=datetime(2026, 7, 23),
        rows=[record],
        partial=False,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert statement.status == "published"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert statement.total_tokens == 15
    # 保证内部不变量成立，避免无效状态继续传播。
    assert statement.quota_eq_amount == Decimal("0.25")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert statement.recognized_base_cost == Decimal("0")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert statement.source_event_watermark == "11"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.items) == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.items[1].statement_id == 42
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.items[1].source_record_count == 1


# 业务意图：验证 方法 test_export_scope_key_uses_typed_scope_id 覆盖的业务场景、约束条件和异常边界。
def test_export_scope_key_uses_typed_scope_id() -> None:
    """验证 方法 test_export_scope_key_uses_typed_scope_id 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 schedule，供后续业务分支继续处理。
    schedule = SimpleNamespace(
        enterprise_id=1,
        scope_type="project",
        scope_key="project:100",
        filter_spec={},
    )

    # 调用 _schedule_usage_conditions 获取 conditions，供后续业务分支继续处理。
    conditions = _schedule_usage_conditions(
        schedule,
        period_start=datetime(2026, 7, 22),
        period_end=datetime(2026, 7, 23),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert conditions[-1].compare(UsageRecord.project_id == 100)
