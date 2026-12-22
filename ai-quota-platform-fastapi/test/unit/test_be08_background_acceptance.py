"""覆盖测试模块 test be08 background acceptance 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_background_acceptance 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 datetime, timedelta 依赖，使 test_be08_background_acceptance 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 test_be08_background_acceptance 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_be08_background_acceptance 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_background_acceptance 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_background_acceptance 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import background_runtime as runtime


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 9, 3, 0)


# 业务意图：封装测试场景使用的类型 Result 状态、数据或协议替身。
class Result:
    """封装测试场景使用的类型 Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def one(self):
        """Return the single aggregate row used by bulk preflight."""
        # 核对 len、self.rows 满足 one 的预期契约
        assert len(self.rows) == 1
        # 将 self.rows 交还调用方，作为 one 的处理结果
        return self.rows[0]

    def one_or_none(self):
        """The tenant-scoped usage record ID selects at most one row."""
        return self.one() if self.rows else None

    def __iter__(self):
        """Expose SQLAlchemy-style scalar iteration for bounded query pages."""
        # 将 iter、self.rows 交还调用方，作为 __iter__ 的处理结果
        return iter(self.rows)

    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows


# 业务意图：封装测试场景使用的类型 Session 状态、数据或协议替身。
class Session:
    """封装测试场景使用的类型 Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results=(), scalars=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 调用 list 获取 self.scalars，供后续业务分支继续处理。
        self.scalars = list(scalars)
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 模拟当前待flush集合供有界输出批次检查。
        self.new = []

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement, parameters=None):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # Capture batched projection values without simulating generated IDs or database execution.
        if parameters is not None:
            # 复用真实实现 app.domains.analytics.models，避免在本模块复制其规则
            from app.domains.analytics.models import ActiveSubjectDaily, ProjectDepartmentDaily

            # 按此处筛选与映射规则准备 models，限定后续处理的数据范围
            models = {model.__tablename__: model for model in (ActiveSubjectDaily, ProjectDepartmentDaily)}
            # 通过 self.added.extend 维护 execute 的阶段集合，使后续成员处理基于最新状态
            self.added.extend(models[_statement.table.name](**row) for row in parameters)
            # 将 Result 交还调用方，作为 execute 的处理结果
            return Result()

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.results.pop(0)

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalars.pop(0) if self.scalars else None

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, row):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(row)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 遍历 enumerate(self.added, 1)，逐项执行当前集合的处理逻辑。
        for index, row in enumerate(self.added, 1):
            # 根据 getattr(row, 'id', None) is None 选择对应业务分支。
            if getattr(row, "id", None) is None:
                # 准备 row.id，作为当前流程的中间状态或输出数据。
                row.id = index


# 业务意图：为测试场景构造 方法 usage_record 所需的输入、状态或替身。
def usage_record(record_id=1, *, kind="usage", project_id=20):
    """为测试场景构造 方法 usage_record 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        id=record_id,
        enterprise_id=7,
        accounting_kind=kind,
        request_count=1,
        input_tokens=10,
        output_tokens=5,
        cache_read_tokens=2,
        cache_creation_tokens=1,
        reasoning_tokens=3,
        quota_eq_amount=Decimal("1.25"),
        user_id=100,
        access_key_id=40,
        user_primary_department_id=10,
        project_id=project_id,
        accounted_at=NOW + timedelta(minutes=record_id),
        request_id=f"request-{record_id}",
        requested_model_raw="gpt-test",
        requested_collection_id=31,
        collection_version=2,
        remote_model_id="upstream-test",
        provider_id=2,
        provider_account_id=5,
        target_pool_id=7,
        route_target_id="target-7",
        account_model_binding_id=11,
        routing_snapshot={},
    )


# 业务意图：验证 方法 test_usage_and_account_health_aggregates_rebuild_all_dimensions 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_usage_and_account_health_aggregates_rebuild_all_dimensions() -> None:
    """验证 方法 test_usage_and_account_health_aggregates_rebuild_all_dimensions 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 records，作为当前流程的中间状态或输出数据。
    records = [usage_record(1), usage_record(2, project_id=None)]
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(
        # 企业日只读一次事实与一次按fact分组成本，然后删除四类旧投影。
        results=(
            Result(records),
            Result(
                (
                    (NOW.hour, 20, 10, "USD", Decimal("1.25"), Decimal("0")),
                    (NOW.hour, None, 10, "USD", Decimal("1.25"), Decimal("1")),
                )
            ),
            Result(),
            Result(),
            Result(),
            Result(),
        ),
        scalars=(None,),
    )
    # 调用 _rebuild_usage_bucket 完成当前阶段的外部交互或状态处理。
    await runtime._rebuild_usage_bucket(session, enterprise_id=7, bucket_start=NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {type(row).__name__ for row in session.added} >= {
        "UsageHourly",
        "UsageDaily",
        "ActiveSubjectDaily",
        "ProjectDepartmentDaily",
        "AggregationWatermark",
    }

    # The database now returns the same counters as a scalar aggregate, without attempt payloads.
    totals = SimpleNamespace(
        requests=2, successes=1, errors=1, rate_limited=1, failovers=1, latency_total=30, latency_max=30
    )
    # 调用 SimpleNamespace 获取 watermark，供后续业务分支继续处理。
    watermark = SimpleNamespace(
        watermark_at=None,
        data_fresh_until=None,
        is_stale=True,
        data_quality="stale",
        version=2,
    )
    # 调用 Session 获取 health，供后续业务分支继续处理。
    health = Session(results=(Result([totals]), Result()), scalars=(watermark,))
    # 调用 _rebuild_account_health_bucket 完成当前阶段的外部交互或状态处理。
    await runtime._rebuild_account_health_bucket(health, enterprise_id=7, account_id=3101, bucket_start=NOW)
    # 调用 next 获取 row，供后续业务分支继续处理。
    row = next(item for item in health.added if type(item).__name__ == "AccountHealthHourly")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (row.success_count, row.error_count, row.rate_limited_count, row.failover_count) == (
        1,
        1,
        1,
        1,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert watermark.version == 3 and watermark.is_stale is False


# 业务意图：验证 方法 test_outbox_routes_usage_and_attempt_aggregates 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_outbox_routes_usage_and_attempt_aggregates(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_outbox_routes_usage_and_attempt_aggregates 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 AsyncMock 获取 consume，供后续业务分支继续处理。
    consume = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        runtime,
        "UsageValuedCostingConsumer",
        lambda _factory: SimpleNamespace(consume=consume),
    )
    # 调用 AsyncMock 获取 rebuild_usage，供后续业务分支继续处理。
    rebuild_usage = AsyncMock()
    # 调用 AsyncMock 获取 rebuild_health，供后续业务分支继续处理。
    rebuild_health = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "_rebuild_usage_bucket", rebuild_usage)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "_rebuild_account_health_bucket", rebuild_health)
    # 调用 usage_record 获取 record，供后续业务分支继续处理。
    record = usage_record()
    # 调用 SimpleNamespace 获取 attempt，供后续业务分支继续处理。
    attempt = SimpleNamespace(
        enterprise_id=7,
        account_id=3101,
        dispatch_started_at=NOW,
        prepared_at=NOW,
        created_at=NOW,
    )
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(results=(Result((record,)),), scalars=(attempt,))
    # 调用 SimpleNamespace 获取 event，供后续业务分支继续处理。
    event = SimpleNamespace(
        event_type="usage_valued",
        event_id="event-1",
        payload_hash="a" * 64,
        payload={"usage_record_id": 1, "request_id": "request-1", "attempt_no": 1},
        aggregate_type="provider_attempt",
    )
    # 调用 _process_outbox_event 完成当前阶段的外部交互或状态处理。
    await runtime._process_outbox_event(session, event)
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    consume.assert_awaited_once()
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    rebuild_usage.assert_awaited_once_with(session, enterprise_id=7, bucket_start=NOW)
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    rebuild_health.assert_awaited_once_with(session, enterprise_id=7, account_id=3101, bucket_start=NOW)


# 业务意图：验证 方法 test_removed_generic_alert_notification_orchestration_does_not_return 覆盖的业务场景、约束条件和异常边界。
def test_removed_generic_alert_notification_orchestration_does_not_return() -> None:
    """验证 方法 test_removed_generic_alert_notification_orchestration_does_not_return 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not hasattr(runtime, "_queue_notifications")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not hasattr(runtime, "_deliver_external")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not hasattr(runtime, "run_notification_delivery_pass")


# 业务意图：验证 方法 test_export_writer_persists_each_supported_format 覆盖的业务场景、约束条件和异常边界。
# 文件格式验证从已准入边界开始，运行时授权拒绝由 P2 真实签名用例覆盖。
@pytest.mark.usefixtures("licensed_report_content")
@pytest.mark.asyncio
@pytest.mark.parametrize("format_name", ("json", "csv", "xlsx"))
@pytest.mark.parametrize("compressed", (False, True))
async def test_export_writer_persists_each_supported_format(
    format_name: str,
    compressed: bool,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_export_writer_persists_each_supported_format 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime.settings, "EXPORT_OUTPUT_DIRECTORY", str(tmp_path))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(runtime, "_freeze_usage_statement", AsyncMock())
    # 调用 usage_record 获取 row，供后续业务分支继续处理。
    row = usage_record()
    # 调用 SimpleNamespace 获取 projection，供后续业务分支继续处理。
    costs = (row.id, "USD", Decimal("1.5"), Decimal("1"))
    from zipfile import ZipFile

    from app.domains import export_delivery as delivery
    from app.domains.platform.services import branding

    monkeypatch.setattr(
        branding, "resolve_public_brand", AsyncMock(return_value={"display_name": "Test", "copyright_text": "Example"})
    )
    mail = AsyncMock()
    monkeypatch.setattr(delivery, "deliver_smtp", mail)
    monkeypatch.setattr(runtime, "read_configuration_secret", AsyncMock(return_value="test-only"))
    channel = SimpleNamespace(
        id=5, credential_id=9, channel_type="smtp", public_config={"recipient": "reports@example.invalid"}
    )
    if compressed:
        monkeypatch.setattr(runtime.bulk, "DIRECT_DOWNLOAD_ROWS", 0)
    session = Session(
        results=(Result(((1, 100),)), Result((row,)), Result((costs,))),
        scalars=(1, 0, 1, channel, channel) if compressed else (1, 0),
    )
    schedule = SimpleNamespace(
        id=1,
        schedule_code=f"be08-{format_name}",
        notification_channel_id=channel.id if compressed else None,
        enterprise_id=7,
        scope_type="enterprise",
        scope_key="enterprise:7",
        filter_spec={},
        filter_hash=b"f" * 32,
        # Calendar scheduling now reads the persisted timezone and anchor metadata.
        frequency="daily",
        timezone="UTC",
        schedule_spec={},
        last_run_at=NOW - timedelta(days=1),
        next_run_at=NOW,
        format=format_name,
    )
    # 调用 _write_export 完成当前阶段的外部交互或状态处理。
    await runtime._write_export(session, schedule, NOW)
    # 准备 output，作为当前流程的中间状态或输出数据。
    stem = "enterprise-7-schedule-1-20260809T030000Z"
    output = tmp_path / f"{stem}.{'zip' if compressed else format_name}"
    if compressed:
        mail.assert_awaited_once()
        assert mail.await_args.kwargs["attachment_path"] == output
        assert mail.await_args.args[0]["recipient"] == "reports@example.invalid"
        with ZipFile(output) as archive:
            [name] = archive.namelist()
            assert name.endswith("." + format_name)
            assert archive.read(name)
        assert list(tmp_path.iterdir()) == [output]
    else:
        mail.assert_not_awaited()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert output.exists() and output.stat().st_size > 0
    totals = runtime._freeze_usage_statement.await_args.kwargs["rows"].currencies["USD"]
    assert totals.recognized == Decimal("1.5")
    assert totals.confirmed == Decimal("1")
