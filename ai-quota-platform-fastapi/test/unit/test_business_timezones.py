"""Regression coverage for UTC boundaries, inherited calendars and DST-safe schedules."""

# Use fixed instants and an isolated SQLite table; never access the configured application database.
from datetime import UTC, datetime, timedelta

# 装配 json 依赖，使 test_business_timezones 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_business_timezones 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 ZoneInfo 依赖，使 test_business_timezones 使用标准接口完成其职责
from zoneinfo import ZoneInfo

# 装配 pytest 依赖，使 test_business_timezones 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Column, DateTime, Integer, MetaData, Table, create_engine, select

# 装配 Request 依赖，使 test_business_timezones 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.domains.analytics.time_buckets，避免在本模块复制其规则
from app.domains.analytics.time_buckets import bucket_expression, calendar_buckets

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用真实实现 app.domains.business_time，避免在本模块复制其规则
from app.domains.business_time import inherited_timezone

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ExportSchedule

# 复用真实实现 app.domains.management_api，避免在本模块复制其规则
from app.domains.management_api import _coerce

# 复用真实实现 app.domains.platform.api.audit，避免在本模块复制其规则
from app.domains.platform.api import audit

# 复用真实实现 app.domains.platform.api.enterprises，避免在本模块复制其规则
from app.domains.platform.api.enterprises import read_business_time

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.schedule_calendar，避免在本模块复制其规则
from app.domains.schedule_calendar import next_run, schedule_period

# 复用真实实现 app.utils.business_calendar，避免在本模块复制其规则
from app.utils.business_calendar import business_period, local_boundary

# 复用真实实现 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


@pytest.mark.parametrize("day,hours", [("2026-03-08", 23), ("2026-11-01", 25)])
def test_dst_days_and_repeated_hour_buckets(day: str, hours: int) -> None:
    """Calendar days vary in duration and repeated hours must not merge."""
    # Noon unambiguously selects the intended local date for both seasonal transitions.
    now = datetime.fromisoformat(day + "T12:00:00").replace(tzinfo=ZoneInfo("America/New_York"))
    # 为 dst_days_and_repeated_hour_buckets 准备 (start, end) 场景数据
    start, end = business_period(now, "America/New_York")
    # 核对 end、start、timedelta、hours 满足 dst_days_and_repeated_hour_buckets 的预期契约
    assert end - start == timedelta(hours=hours)
    # 为 dst_days_and_repeated_hour_buckets 准备 buckets 场景数据
    buckets = calendar_buckets(start, end, "America/New_York", "hour")
    # 核对 hours、len、buckets 满足 dst_days_and_repeated_hour_buckets 的预期契约
    assert len(buckets) == hours
    # 核对 hours、len、label、buckets、_ 满足 dst_days_and_repeated_hour_buckets 的预期契约
    assert len({label for _, _, label in buckets}) == hours
    # 核对 all、right、index、enumerate、buckets 满足 dst_days_and_repeated_hour_buckets 的预期契约
    assert all(right == buckets[index + 1][0] for index, (_, right, _) in enumerate(buckets[:-1]))


def test_gap_and_overlap_resolution_are_deterministic() -> None:
    """Missing times advance to the first valid minute; overlaps select the first occurrence."""
    # A 02:30 gap becomes 03:00 and a repeated 01:30 uses the earlier UTC instant.
    zone = ZoneInfo("America/New_York")
    # 核对 local_boundary、zone、datetime、UTC 满足 gap_and_overlap_resolution_are_deterministic 的预期契约
    assert local_boundary(datetime(2026, 3, 8, 2, 30), zone) == datetime(2026, 3, 8, 7, tzinfo=UTC)
    # 核对 local_boundary、zone、datetime、UTC 满足 gap_and_overlap_resolution_are_deterministic 的预期契约
    assert local_boundary(datetime(2026, 11, 1, 1, 30), zone) == datetime(2026, 11, 1, 5, 30, tzinfo=UTC)


def test_monthly_schedule_retains_original_day_and_retry_window() -> None:
    """Clamping February cannot turn a 31st schedule into a permanent 28th schedule."""
    # next_run_at and last_run_at use naive UTC, while the persisted anchor keeps local intent.
    schedule = ExportSchedule(
        frequency="monthly", timezone="Asia/Shanghai", next_run_at=datetime(2026, 1, 30, 16), schedule_spec={}
    )
    # 为 monthly_schedule_retains_original_day_and_retry_window 准备 february 场景数据
    february = next_run(schedule, datetime(2026, 1, 30, 16))
    # 核对 february、datetime 满足 monthly_schedule_retains_original_day_and_retry_window 的预期契约
    assert february == datetime(2026, 2, 27, 16)
    # 为 monthly_schedule_retains_original_day_and_retry_window 准备 schedule.next_run_at 场景数据
    schedule.next_run_at = february
    # 核对 next_run、schedule、february、datetime 满足 monthly_schedule_retains_original_day_and_retry_window 的预期契约
    assert next_run(schedule, february) == datetime(2026, 3, 30, 16)
    # 为 monthly_schedule_retains_original_day_and_retry_window 准备 first 场景数据
    first = schedule_period(schedule, february + timedelta(minutes=2))
    # 核对 first、schedule_period、schedule、february、timedelta 满足 monthly_schedule_retains_original_day_and_retry_window 的预…
    assert first == schedule_period(schedule, february + timedelta(minutes=40))
    # 核对 first、february、datetime 满足 monthly_schedule_retains_original_day_and_retry_window 的预期契约
    assert first == (datetime(2026, 1, 30, 16), february)


def test_daily_schedule_recovers_from_gap_without_clock_drift() -> None:
    """A skipped 02:30 runs at 03:00 that day and returns to 02:30 the following day."""
    # Keeping the original anchor avoids adding 24 hours to a DST-adjusted occurrence.
    schedule = ExportSchedule(
        frequency="daily", timezone="America/New_York", next_run_at=datetime(2026, 3, 7, 7, 30), schedule_spec={}
    )
    # 核对 next_run、schedule、datetime 满足 daily_schedule_recovers_from_gap_without_clock_drift 的预期契约
    assert next_run(schedule, datetime(2026, 3, 7, 7, 30)) == datetime(2026, 3, 8, 7)
    # 核对 next_run、schedule、datetime 满足 daily_schedule_recovers_from_gap_without_clock_drift 的预期契约
    assert next_run(schedule, datetime(2026, 3, 8, 7)) == datetime(2026, 3, 9, 6, 30)


@pytest.mark.parametrize("zone", ["Asia/Shanghai", "Asia/Kathmandu", "America/New_York"])
def test_real_sql_assigns_midnight_to_next_business_day(zone: str) -> None:
    """Half-open UTC filters and business buckets agree, including 45-minute offsets."""
    # Use the same bound-parameter CASE expression as production, with no SQL timezone tables.
    start, boundary = business_period(datetime(2026, 9, 28, 12, tzinfo=UTC), zone)
    # 为 real_sql_assigns_midnight_to_next_business_day 准备 (_, end) 场景数据
    _, end = business_period(boundary, zone)
    # 为 real_sql_assigns_midnight_to_next_business_day 准备 metadata 场景数据
    metadata = MetaData()
    # 为 real_sql_assigns_midnight_to_next_business_day 准备 events 场景数据
    events = Table("timezone_events", metadata, Column("id", Integer, primary_key=True), Column("at", DateTime))
    # 为 real_sql_assigns_midnight_to_next_business_day 准备 engine 场景数据
    engine = create_engine("sqlite:///:memory:")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 metadata.create_all 完成 test_real_sql_assigns_midnight_to_next_business_day 此阶段的边界操作
        metadata.create_all(engine)
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        with engine.begin() as connection:
            # 调用 connection.execute 完成 test_real_sql_assigns_midnight_to_next_business_day 此阶段的边界操作
            connection.execute(
                events.insert(),
                [
                    {"id": i, "at": at.replace(tzinfo=None)}
                    for i, at in enumerate([start, boundary - timedelta(microseconds=1), boundary, end])
                ],
            )
            # 为 real_sql_assigns_midnight_to_next_business_day 准备 bucket 场景数据
            bucket = bucket_expression(events.c.at, start, end, zone, "day")
            # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
            rows = connection.execute(
                select(events.c.id, bucket)
                .where(events.c.at >= start.replace(tzinfo=None), events.c.at < end.replace(tzinfo=None))
                .order_by(events.c.id)
            ).all()
            # 核对 len、rows 满足 real_sql_assigns_midnight_to_next_business_day 的预期契约
            assert len(rows) == 3
            # 核对 rows 满足 real_sql_assigns_midnight_to_next_business_day 的预期契约
            assert rows[0][1] == rows[1][1]
            # 核对 rows 满足 real_sql_assigns_midnight_to_next_business_day 的预期契约
            assert rows[2][1] != rows[1][1]
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Every database resource belongs to this test and is released on failure too.
        engine.dispose()


def test_offsets_convert_before_becoming_naive_utc() -> None:
    """Audit queries and management writes must select/store the same instant."""
    # The old implementation stripped +08:00 without converting, moving the instant eight hours.
    value = "2026-09-28T10:00:00+08:00"
    # 为 offsets_convert_before_becoming_naive_utc 准备 expected 场景数据
    expected = datetime(2026, 9, 28, 2)
    conditions = audit._conditions(
        model=audit.AuditLog,
        user=SimpleNamespace(is_employee=lambda: False, is_department_admin=lambda: False, is_admin=lambda: True),
        user_id=None,
        action="",
        resource_type="",
        is_privileged=None,
        enterprise_id=None,
        start_date=datetime.fromisoformat(value),
        end_date=datetime.fromisoformat("2026-09-28T10:00:00.999999+08:00"),
    )
    assert [condition.right.value for condition in conditions] == [expected, expected.replace(microsecond=999999)]
    # 核对 expected、_coerce、value、Column、DateTime 满足 offsets_convert_before_becoming_naive_utc 的预期契约
    assert _coerce(Column("at", DateTime), value) == expected
    # 核对 json_value、expected 满足 offsets_convert_before_becoming_naive_utc 的预期契约
    assert json_value(expected) == "2026-09-28T02:00:00+00:00"


@pytest.mark.parametrize("path", ["/api/v1/audit/logs", "/api/v1/audit-logs/export"])
def test_audit_filters_require_offset_and_valid_instant(path: str) -> None:
    """Reject ambiguous or invalid dates before running queries or starting a download."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(audit.router)
    app.dependency_overrides[audit.get_current_user] = lambda: object()
    app.dependency_overrides[audit.get_db] = lambda: object()
    with TestClient(app) as client:
        for key in ("start_date", "end_date"):
            for value in ("2026-08-10", "2026-08-10T00:00:00", "2026-02-30T00:00:00Z"):
                assert client.get(path, params={key: value}).status_code == 422


class CalendarSession:
    """Serve one explicit enterprise while recording cross-tenant lookups."""

    # 定义函数 __init__，接收 self
    def __init__(self) -> None:
        # Lookup recording verifies authorization happens before storage access.
        self.lookups: list[int] = []

    async def get(self, model: type, identity: int) -> Enterprise:
        """Return the test enterprise's business calendar."""
        # The production resolver must request the enterprise model, never a user/browser setting.
        assert model is Enterprise
        # 通过 self.lookups.append 维护 get 的阶段集合，使后续成员处理基于最新状态
        self.lookups.append(identity)
        # 将 Enterprise、identity 交还调用方，作为 get 的处理结果
        return Enterprise(id=identity, financial_timezone="America/New_York")

    async def rollback(self) -> None:
        """Support the real route's failed-validation transaction cleanup."""
        # This session contains no writes; rollback intentionally has no external effect.
        return None


async def test_context_is_tenant_scoped_and_independent_of_browser() -> None:
    """Two browser offsets receive one enterprise calendar; foreign tenant selection is rejected."""
    # Browser timezone headers are intentionally irrelevant to server business scope.
    db = CalendarSession()
    # 为 context_is_tenant_scoped_and_independent_of_browser 准备 user 场景数据
    user = SimpleNamespace(role="employee", enterprise_id=7)
    # 为 context_is_tenant_scoped_and_independent_of_browser 准备 payloads 场景数据
    payloads = []
    # 逐轮处理 此处限定的输入，使 test_context_is_tenant_scoped_and_independent_of_browser 按声明的范围推进
    for browser in ("Asia/Shanghai", "Pacific/Honolulu"):
        # 为 context_is_tenant_scoped_and_independent_of_browser 准备 request 场景数据
        request = Request({"type": "http", "headers": [(b"x-timezone", browser.encode())]})
        # 保留 response 的实际执行结果，供 context_is_tenant_scoped_and_independent_of_browser 核对行为
        response = await read_business_time(request, enterprise_id=7, db=db, current_user=user)
        # 通过 payloads.append 维护 test_context_is_tenant_scoped_and_independent_of_browser 的阶段集合，使后续成员处理基于最新状态
        payloads.append(json.loads(response.body)["data"])
    # 核对 payloads 满足 context_is_tenant_scoped_and_independent_of_browser 的预期契约
    assert payloads[0]["timezone"] == payloads[1]["timezone"] == "America/New_York"
    # 核对 payloads 满足 context_is_tenant_scoped_and_independent_of_browser 的预期契约
    assert payloads[0]["periods"] == payloads[1]["periods"]
    # 为 context_is_tenant_scoped_and_independent_of_browser 准备 before 场景数据
    before = len(db.lookups)
    # 为 context_is_tenant_scoped_and_independent_of_browser 准备 rejected 场景数据
    rejected = await read_business_time(request, enterprise_id=8, db=db, current_user=user)
    # 核对 rejected.status_code、before、len、db.lookups 满足 context_is_tenant_scoped_and_independent_of_browser 的预期契约
    assert rejected.status_code == 403 and len(db.lookups) == before


async def test_internal_rules_cannot_override_inherited_zone() -> None:
    """Inheritance works without a timezone parameter and rejects an independent override."""
    # Matching echoes from old clients remain compatible, but browser-based choices do not.
    db = CalendarSession()
    # 核对 inherited_timezone、db 满足 internal_rules_cannot_override_inherited_zone 的预期契约
    assert await inherited_timezone(db, 7) == "America/New_York"
    # 核对 inherited_timezone、db 满足 internal_rules_cannot_override_inherited_zone 的预期契约
    assert await inherited_timezone(db, 7, "America/New_York") == "America/New_York"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 internal_rules_cannot_override_inherited_zone 通过
    with pytest.raises(ApiBoundaryError, match="business timezone inherited"):
        # 等待 inherited_timezone 完成 test_internal_rules_cannot_override_inherited_zone 此阶段的边界操作
        await inherited_timezone(db, 7, "Asia/Shanghai")


def test_invalid_platform_timezone_fails_at_startup() -> None:
    """Typos must not silently fall back to a machine-dependent calendar."""
    # Validate only the configured model field; no environment/database connection is required.
    with pytest.raises(ValueError, match="business_timezone_invalid"):
        # 调用 Settings 完成 test_invalid_platform_timezone_fails_at_startup 此阶段的边界操作
        Settings(_env_file=None, BUSINESS_TIMEZONE="Mars/Olympus")


@pytest.mark.parametrize("date,hours,count", [("2026-10-04", 23.5, 24), ("2026-04-05", 24.5, 25)])
def test_partial_hour_dst_buckets(date: str, hours: float, count: int) -> None:
    """Lord Howe's thirty-minute transitions cannot merge a partial repeated hour."""
    # Verify total duration and distinct buckets independently of the production SQL expression.
    now = datetime.fromisoformat(date + "T12:00:00").replace(tzinfo=ZoneInfo("Australia/Lord_Howe"))
    # 为 partial_hour_dst_buckets 准备 (start, end) 场景数据
    start, end = business_period(now, "Australia/Lord_Howe")
    # 为 partial_hour_dst_buckets 准备 buckets 场景数据
    buckets = calendar_buckets(start, end, "Australia/Lord_Howe", "hour")
    # 核对 count、len、buckets 满足 partial_hour_dst_buckets 的预期契约
    assert len(buckets) == count
    # 核对 sum、hours、BinOp.total_seconds、buckets、left 满足 partial_hour_dst_buckets 的预期契约
    assert sum((right - left).total_seconds() for left, right, _label in buckets) == hours * 3600


def test_calendar_comparison_keeps_whole_previous_day() -> None:
    """A 23-hour business day compares against the complete preceding 24-hour day."""

    # Custom windows still compare by duration; full natural periods preserve calendar intent.
    from app.domains.analytics.time_buckets import previous_window

    # 为 calendar_comparison_keeps_whole_previous_day 准备 (start, end) 场景数据
    start, end = business_period(datetime(2026, 3, 8, 12, tzinfo=UTC), "America/New_York")
    # 为 calendar_comparison_keeps_whole_previous_day 准备 (previous_start, previous_end) 场景数据
    previous_start, previous_end = previous_window(start, end, "America/New_York")
    # 核对 previous_end、start 满足 calendar_comparison_keeps_whole_previous_day 的预期契约
    assert previous_end == start
    # 核对 previous_end、previous_start、timedelta 满足 calendar_comparison_keeps_whole_previous_day 的预期契约
    assert previous_end - previous_start == timedelta(days=1)


def test_ambiguous_management_timestamp_is_rejected() -> None:
    """An unqualified wall-clock timestamp cannot silently become UTC in a new write."""
    # UTC database datetimes remain supported by db_datetime; this guard is only at the API boundary.
    with pytest.raises(ValueError, match="timezone-aware"):
        # 调用 _coerce 完成 test_ambiguous_management_timestamp_is_rejected 此阶段的边界操作
        _coerce(Column("at", DateTime), "2026-09-28T10:00:00")


async def test_http_query_rejects_an_ambiguous_instant_before_reading_data() -> None:
    """The real analytics route must reject a missing offset at request validation."""

    # Dependency overrides provide identity only; any business query would fail this test.
    from fastapi import FastAPI

    # 依赖 httpx 的正式接口处理上游 HTTP 交互
    from httpx import ASGITransport, AsyncClient

    # 复用真实实现 app.domains.analytics，避免在本模块复制其规则
    from app.domains.analytics import api

    # 为 http_query_rejects_an_ambiguous_instant_before_reading_data 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_http_query_rejects_an_ambiguous_instant_before_reading_data 此阶段的边界操作
    app.include_router(api.router)
    # 为 test_http_query_rejects_an_ambiguous_instant_before_reading_data 绑定 app.dependency_overrides[api.get_db] 回调，使后续…
    app.dependency_overrides[api.get_db] = lambda: object()
    # 为 test_http_query_rejects_an_ambiguous_instant_before_reading_data 绑定 app.dependency_overrides[api.get_current_us…
    app.dependency_overrides[api.get_current_user] = lambda: SimpleNamespace(role="admin", enterprise_id=None)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://calendar.invalid") as client:
        # 保留 response 的实际执行结果，供 http_query_rejects_an_ambiguous_instant_before_reading_data 核对行为
        response = await client.get("/api/v1/analytics/overview", params={"start_at": "2026-09-28T10:00:00"})
        # 核对 response.status_code 满足 http_query_rejects_an_ambiguous_instant_before_reading_data 的预期契约
        assert response.status_code == 422
        # 核对 response.json 满足 http_query_rejects_an_ambiguous_instant_before_reading_data 的预期契约
        assert response.json()["detail"][0]["type"] == "timezone_aware"


def test_schedule_form_roundtrip_cannot_erase_month_end_anchor() -> None:
    """Editing a name or replaying unchanged frequency/next-run must retain the original 31st."""

    # Generic form JSON may echo server metadata, but cannot forge anchors or execution watermarks.
    from app.domains.management_api import RESOURCES, _apply

    # 为 schedule_form_roundtrip_cannot_erase_month_end_anchor 准备 schedule 场景数据
    schedule = ExportSchedule(
        frequency="monthly",
        timezone="UTC",
        next_run_at=datetime(2026, 2, 28),
        last_run_at=datetime(2026, 1, 31),
        schedule_spec={"calendar_anchor_v1": "2026-01-31T00:00:00"},
    )
    # 调用 _apply 完成 test_schedule_form_roundtrip_cannot_erase_month_end_anchor 此阶段的边界操作
    _apply(
        schedule,
        RESOURCES["export-schedules"],
        {
            "name": "Renamed",
            "frequency": "monthly",
            "next_run_at": "2026-02-28T00:00:00Z",
            "schedule_spec": {"calendar_anchor_v1": "2026-02-28T00:00:00"},
            "last_run_at": "2099-01-01T00:00:00Z",
        },
        creating=False,
    )
    # 核对 schedule.last_run_at、datetime 满足 schedule_form_roundtrip_cannot_erase_month_end_anchor 的预期契约
    assert schedule.last_run_at == datetime(2026, 1, 31)
    # 核对 next_run、schedule、datetime 满足 schedule_form_roundtrip_cannot_erase_month_end_anchor 的预期契约
    assert next_run(schedule, datetime(2026, 2, 28)) == datetime(2026, 3, 31)


def test_inventory_distinguishes_supplier_terms_and_legacy_internal_snapshots() -> None:
    """Valid supplier differences are retained; internal historical mismatches need review."""

    # A read-only inventory reports differences without suggesting an automatic eight-hour shift.
    from tools.audit_business_timezones import classify

    # 核对 classify 满足 inventory_distinguishes_supplier_terms_and_legacy_internal_snapshots 的预期契约
    assert classify("provider_cost_versions", "America/New_York", "Asia/Shanghai") == "supplier_contract_retained"
    # 核对 classify 满足 inventory_distinguishes_supplier_terms_and_legacy_internal_snapshots 的预期契约
    assert classify("quota_cycle_policies", "UTC", "Asia/Shanghai") == "historical_snapshot_review"
    # 核对 classify 满足 inventory_distinguishes_supplier_terms_and_legacy_internal_snapshots 的预期契约
    assert classify("export_schedules", "Asia/Shanghai", "Asia/Shanghai") == "aligned"
    # 核对 classify 满足 inventory_distinguishes_supplier_terms_and_legacy_internal_snapshots 的预期契约
    assert classify("enterprises", "not/a-zone", None) == "invalid_timezone"


async def test_enterprise_calendar_is_validated_and_locked_after_creation() -> None:
    """Invalid creation values and ordinary edits cannot replace the business calendar."""

    # Exercise the real route before any commit; this fake has no mutation methods.
    from app.domains.platform.api.enterprises import create_enterprise, update_enterprise

    # 为 enterprise_calendar_is_validated_and_locked_after_creation 准备 request 场景数据
    request = Request({"type": "http", "headers": []})
    # 为 enterprise_calendar_is_validated_and_locked_after_creation 准备 user 场景数据
    user = SimpleNamespace(role="admin", enterprise_id=None)
    # 为 enterprise_calendar_is_validated_and_locked_after_creation 准备 db 场景数据
    db = CalendarSession()
    # 为 enterprise_calendar_is_validated_and_locked_after_creation 准备 invalid 场景数据
    invalid = await create_enterprise(
        request,
        body={"name": "Calendar", "code": "calendar", "financial_timezone": "Mars/Olympus"},
        db=db,
        current_user=user,
    )
    # 核对 invalid.status_code 满足 enterprise_calendar_is_validated_and_locked_after_creation 的预期契约
    assert invalid.status_code == 400
    # 核对 db.lookups 满足 enterprise_calendar_is_validated_and_locked_after_creation 的预期契约
    assert db.lookups == []
    # 为 enterprise_calendar_is_validated_and_locked_after_creation 准备 locked 场景数据
    locked = await update_enterprise(
        request,
        enterprise_id=7,
        body={"name": "Calendar", "financial_timezone": "Asia/Shanghai"},
        db=db,
        current_user=user,
    )
    # 核对 locked.status_code 满足 enterprise_calendar_is_validated_and_locked_after_creation 的预期契约
    assert locked.status_code == 409
    # 核对 db.lookups 满足 enterprise_calendar_is_validated_and_locked_after_creation 的预期契约
    assert db.lookups == [7]


# 此场景隔离 SLA 授权，只验证既有窗口或网关事实计算。
@pytest.mark.usefixtures("licensed_sla_content")
@pytest.mark.parametrize("snapshot, expected", [({}, "America/New_York"), ({"timezone": "UTC"}, "UTC")])
async def test_sla_reports_share_one_calendar(
    monkeypatch: pytest.MonkeyPatch, snapshot: dict[str, str], expected: str
) -> None:
    """Use the enterprise calendar unless the report already has a frozen timezone."""

    # The real preview must pass UTC to trends and expose the same timezone in the exported metadata.
    from unittest.mock import AsyncMock

    # 复用真实实现 app.domains.analytics，避免在本模块复制其规则
    from app.domains.analytics import sla_service

    # 为 legacy_sla_job_preserves_implicit_utc_snapshot 准备 summary 场景数据
    summary = {"watermark_at": None, "data_fresh_until": None, "is_stale": False}
    # 为 legacy_sla_job_preserves_implicit_utc_snapshot 准备 trend 场景数据
    trend = AsyncMock(return_value={"points": []})
    # 为 legacy_sla_job_preserves_implicit_utc_snapshot 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service, "_summary", AsyncMock(return_value=summary))
    # 为 legacy_sla_job_preserves_implicit_utc_snapshot 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service, "_trends", trend)
    # 为 legacy_sla_job_preserves_implicit_utc_snapshot 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service, "_account_health_rows", AsyncMock(return_value={"items": []}))
    payload = await sla_service.report_preview(CalendarSession(), {"enterprise_id": 7, **snapshot})
    assert trend.call_args.kwargs["timezone"] == expected
    assert payload["statistical_window"]["timezone"] == expected
