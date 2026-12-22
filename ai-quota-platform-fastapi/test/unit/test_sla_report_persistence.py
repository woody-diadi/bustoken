"""Exercise SLA report JSON persistence through creation, worker, and download."""

# Standard helpers keep fixtures deterministic and validate actual file bytes.
from collections.abc import AsyncIterator

# 装配 deepcopy 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
from copy import deepcopy

# 装配 csv 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
import csv

# 装配 UTC, datetime, timedelta 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
import hashlib

# 装配 io 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
import io

# 装配 Path 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
from unittest.mock import AsyncMock

# Use a real isolated SQLAlchemy JSON column and in-process HTTP transport.
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_sla_report_persistence 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Import only the SLA boundary and its durable job model; no application startup runs.
from app.domains.analytics import sla_api, sla_service

# 复用真实实现 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import SlaOperationJob

# Calendar-dependent queries use a real owner row in the isolated database.
from test.business_time_support import add_calendar_enterprise

# 此模块验证既有内容/角色行为，授权准入由独立真实签名场景覆盖。
pytestmark = pytest.mark.usefixtures("licensed_sla_content")


# Each test owns an in-memory database; dispose it even when a regression fails.
@pytest_asyncio.fixture
async def report_sessions() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Provide real JSON serialization without accessing any configured database."""
    # Creating only this table avoids unrelated business schema and seed data.
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # MySQL does not populate server defaults through INSERT RETURNING either.
    engine.sync_engine.dialect.insert_returning = False
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 add_calendar_enterprise 完成 report_sessions 此阶段的边界操作
            await add_calendar_enterprise(connection, "UTC")
            # 等待 connection.run_sync 完成 report_sessions 此阶段的边界操作
            await connection.run_sync(SlaOperationJob.__table__.create)
        # 向调用方逐项交付 async_sessionmaker(engine, expire_on_commit=False)
        yield async_sessionmaker(engine, expire_on_commit=False)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Dispose the connection pool so the ephemeral database is removed.
        await engine.dispose()


# Both output formats must survive default and explicit timezone-aware windows.
@pytest.mark.asyncio
@pytest.mark.parametrize("output_format", ["csv", "json"])
@pytest.mark.parametrize("explicit_window", [False, True])
async def test_report_api_persists_runs_and_downloads(
    report_sessions: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    output_format: str,
    explicit_window: bool,
) -> None:
    """Verify 202, JSON round trip, worker completion, and downloadable report bytes."""
    # Freeze API defaults so the same request has a stable idempotency hash.
    now = datetime(2026, 9, 19, 8, 30, 15, 123456)
    # The default is a natural UTC enterprise day, while explicit custom windows remain exact.
    start = now - timedelta(days=1) if explicit_window else now.replace(hour=0, minute=0, second=0, microsecond=0)
    # 为 report_api_persists_runs_and_downloads 准备 expected_end 场景数据
    expected_end = now if explicit_window else start + timedelta(days=1)
    # 为 report_api_persists_runs_and_downloads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_api, "utc_now", lambda: now)
    # 为 report_api_persists_runs_and_downloads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service, "utc_now", lambda: now)
    # 为 report_api_persists_runs_and_downloads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service.settings, "EXPORT_OUTPUT_DIRECTORY", str(tmp_path))
    # 为 report_api_persists_runs_and_downloads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_api.AuditService, "log", AsyncMock())

    # Auth and audit are outside this regression; the route and DB commits stay real.
    app = FastAPI()
    # 调用 app.include_router 完成 test_report_api_persists_runs_and_downloads 此阶段的边界操作
    app.include_router(sla_api.router)
    # 为 report_api_persists_runs_and_downloads 准备 user 场景数据
    user = SimpleNamespace(id=19, role="admin", enterprise_id=None)

    async def database() -> AsyncIterator[AsyncSession]:
        """Give every HTTP request a new session to expose JSON deserialization."""
        # Closing requests prevents identity-map reuse from masking persistence defects.
        async with report_sessions() as db:
            # 向调用方逐项交付 db
            yield db

    # 为 report_api_persists_runs_and_downloads 准备 app.dependency_overrides[sla_api.get_db] 场景数据
    app.dependency_overrides[sla_api.get_db] = database
    # 为 test_report_api_persists_runs_and_downloads 绑定 app.dependency_overrides[sla_api.get_current_user] 回调，使后续调用复用同一处…
    app.dependency_overrides[sla_api.get_current_user] = lambda: user
    # 保留 observed_windows 的实际执行结果，供 report_api_persists_runs_and_downloads 核对行为
    observed_windows: list[tuple[datetime, datetime]] = []

    async def summary(_db: AsyncSession, **filters: Any) -> dict[str, Any]:
        """Represent query results while requiring the worker's typed date boundary."""
        # Arithmetic mirrors the real query layer, where persisted strings are invalid.
        assert isinstance(filters["start_at"], datetime)
        # 核对 isinstance、datetime、filters 满足 summary 的预期契约
        assert isinstance(filters["end_at"], datetime)
        # 核对 timedelta、filters 满足 summary 的预期契约
        assert filters["end_at"] - filters["start_at"] == timedelta(days=1)
        # 通过 observed_windows.append 维护 summary 的阶段集合，使后续成员处理基于最新状态
        observed_windows.append((filters["start_at"], filters["end_at"]))
        # 将 now、Decimal 交还调用方，作为 summary 的处理结果
        return {
            "requests": 2,
            "success_rate": Decimal("0.5"),
            "error_rate": Decimal("0.5"),
            "p50_latency_ms": 10,
            "p95_latency_ms": 20,
            "p99_latency_ms": 20,
            "healthy_accounts": 1,
            "unavailable_pools": 0,
            "watermark_at": now,
            "data_fresh_until": now,
            "is_stale": False,
        }

    # Keep report_preview, worker state transitions, JSON writes, and file output real.
    monkeypatch.setattr(sla_service, "_summary", summary)
    # 为 report_api_persists_runs_and_downloads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service, "_trends", AsyncMock(return_value={"points": []}))
    # 为 report_api_persists_runs_and_downloads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service, "_account_health_rows", AsyncMock(return_value={"items": []}))
    # 为 report_api_persists_runs_and_downloads 准备 body 场景数据
    body: dict[str, Any] = {"mode": "generate", "output_format": output_format, "enterprise_id": 7}
    # 依据 explicit_window 区分处理路径，保证 test_report_api_persists_runs_and_downloads 只执行适用分支
    if explicit_window:
        # Offset input must retain its instant and become naive UTC before persistence.
        body.update(start_at="2026-09-18T16:30:15.123456+08:00", end_at="2026-09-19T16:30:15.123456+08:00")
    # 为 report_api_persists_runs_and_downloads 准备 headers 场景数据
    headers = {"Idempotency-Key": "sla-report-persistence"}
    # 为 report_api_persists_runs_and_downloads 准备 url 场景数据
    url = "/api/v1/operations/sla/reports"
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # A real flush must succeed before the route can acknowledge the queued report.
        created = await client.post(url, json=body, headers=headers)
        # 核对 created.status_code 满足 report_api_persists_runs_and_downloads 的预期契约
        assert created.status_code == 202, created.text
        # 为 report_api_persists_runs_and_downloads 准备 job_id 场景数据
        job_id = created.json()["data"]["id"]
        # 为 report_api_persists_runs_and_downloads 准备 repeated 场景数据
        repeated = await client.post(url, json=body, headers=headers)
        # 核对 repeated.status_code 满足 report_api_persists_runs_and_downloads 的预期契约
        assert repeated.status_code == 202
        # 核对 job_id、repeated.json 满足 report_api_persists_runs_and_downloads 的预期契约
        assert repeated.json()["data"]["id"] == job_id
        # 为 report_api_persists_runs_and_downloads 准备 conflict 场景数据
        conflict = await client.post(url, json={**body, "granularity": "hour"}, headers=headers)
        # 核对 conflict.status_code 满足 report_api_persists_runs_and_downloads 的预期契约
        assert conflict.status_code == 409

        # Read from another session so JSON strings cannot be mistaken for live datetimes.
        async with report_sessions() as db:
            # 为 report_api_persists_runs_and_downloads 准备 job 场景数据
            job = await db.get(SlaOperationJob, job_id)
            # 核对 job 满足 report_api_persists_runs_and_downloads 的预期契约
            assert job is not None
            # 核对 isinstance、str、job.filter_snapshot 满足 report_api_persists_runs_and_downloads 的预期契约
            assert isinstance(job.filter_snapshot["start_at"], str)
            # 核对 datetime.fromisoformat、start.replace、job.filter_snapshot、UTC 满足 report_api_persists_runs_and_downloads…
            assert datetime.fromisoformat(job.filter_snapshot["start_at"]) == start.replace(tzinfo=UTC)
            # 核对 datetime.fromisoformat、expected_end.replace、job.filter_snapshot、… 满足 report_api_persists_runs_and_down…
            assert datetime.fromisoformat(job.filter_snapshot["end_at"]) == expected_end.replace(tzinfo=UTC)
            # 为 report_api_persists_runs_and_downloads 准备 snapshot 场景数据
            snapshot = deepcopy(job.filter_snapshot)
            # 核对 db.scalar、select(…).select_from、SlaOperationJob、select、func.count 满足 report_api_persists_runs_and_down…
            assert await db.scalar(select(func.count()).select_from(SlaOperationJob)) == 1
            # 保留 result 的实际执行结果，供 report_api_persists_runs_and_downloads 核对行为
            result = await sla_service.run_sla_operation_jobs_pass(db)
            # 核对 result 满足 report_api_persists_runs_and_downloads 的预期契约
            assert result == {"completed": 1, "failed": 0, "expired": 0}
            # 提交事务，使本次数据库变更生效
            await db.commit()

        # Result snapshots must also pass JSON binding and remain available after restart.
        async with report_sessions() as db:
            # 为 report_api_persists_runs_and_downloads 准备 job 场景数据
            job = await db.get(SlaOperationJob, job_id)
            # 核对 job、job.status 满足 report_api_persists_runs_and_downloads 的预期契约
            assert job is not None and job.status == "succeeded"
            # 核对 job.filter_snapshot、snapshot 满足 report_api_persists_runs_and_downloads 的预期契约
            assert job.filter_snapshot == snapshot
            # 核对 isinstance、str、job.result_snapshot 满足 report_api_persists_runs_and_downloads 的预期契约
            assert isinstance(job.result_snapshot["watermark_at"], str)
            # 为 report_api_persists_runs_and_downloads 准备 expected_hash 场景数据
            expected_hash = job.file_sha256
        # 核对 observed_windows、start、expected_end 满足 report_api_persists_runs_and_downloads 的预期契约
        assert observed_windows == [(start, expected_end)]
        # 为 report_api_persists_runs_and_downloads 准备 detail 场景数据
        detail = await client.get(f"{url}/{job_id}")
        # 核对 detail.status_code、detail.json 满足 report_api_persists_runs_and_downloads 的预期契约
        assert detail.status_code == 200 and detail.json()["data"]["download_ready"] is True
        # 为 report_api_persists_runs_and_downloads 准备 downloaded 场景数据
        downloaded = await client.get(f"{url}/{job_id}/download")
        # 核对 downloaded.status_code 满足 report_api_persists_runs_and_downloads 的预期契约
        assert downloaded.status_code == 200
        # 核对 expected_hash、hashlib.sha256(…).hexdigest、hashlib.sha256、downloa… 满足 report_api_persists_runs_and_download…
        assert hashlib.sha256(downloaded.content).hexdigest() == expected_hash
        # 依据 output_format 区分处理路径，保证 test_report_api_persists_runs_and_downloads 只执行适用分支
        if output_format == "json":
            # The JSON file exposes the same statistical window used by query execution.
            payload = downloaded.json()
            # 核对 start、datetime.fromisoformat、payload 满足 report_api_persists_runs_and_downloads 的预期契约
            assert datetime.fromisoformat(payload["statistical_window"]["start_at"]) == start
            # 核对 payload 满足 report_api_persists_runs_and_downloads 的预期契约
            assert payload["summary"]["requests"] == 2
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # Parse the actual BOM-prefixed CSV so encoding and row structure are covered.
            rows = list(csv.DictReader(io.StringIO(downloaded.content.decode("utf-8-sig"))))
            # 核对 len、rows 满足 report_api_persists_runs_and_downloads 的预期契约
            assert len(rows) == 1 and rows[0]["requests"] == "2"
            # 核对 start、datetime.fromisoformat、rows 满足 report_api_persists_runs_and_downloads 的预期契约
            assert datetime.fromisoformat(rows[0]["start_at"]) == start
            # 核对 expected_end、datetime.fromisoformat、rows 满足 report_api_persists_runs_and_downloads 的预期契约
            assert datetime.fromisoformat(rows[0]["end_at"]) == expected_end


# The service also accepts direct callers; normalization must never mutate their input.
@pytest.mark.asyncio
async def test_create_job_preserves_filters_and_persisted_idempotency(
    report_sessions: async_sessionmaker[AsyncSession],
) -> None:
    """Verify JSON normalization leaves caller dates intact and preserves conflict checks."""
    # Retain non-date filters to ensure the full snapshot, rather than just dates, survives.
    filters = {"start_at": datetime(2026, 9, 18), "end_at": datetime(2026, 9, 19), "provider_id": 3}
    # 为 create_job_preserves_filters_and_persisted_idempotency 准备 original 场景数据
    original = deepcopy(filters)
    # 为 create_job_preserves_filters_and_persisted_idempotency 准备 kwargs 场景数据
    kwargs = dict(
        user=SimpleNamespace(id=19),
        enterprise_id=7,
        job_type="report",
        target_type="report",
        target_id=None,
        idempotency_key="service-persistence",
        output_format="csv",
    )
    # 将数据库操作限定在 report_sessions() 的生命周期内，由上下文完成退出处理
    async with report_sessions() as db:
        # Creating a durable snapshot must not replace datetime values in the caller's dict.
        job, created = await sla_service.create_job(db, filters=filters, **kwargs)
        # 核对 created、filters、original 满足 create_job_preserves_filters_and_persisted_idempotency 的预期契约
        assert created is True and filters == original
        # 核对 isinstance、datetime、filters 满足 create_job_preserves_filters_and_persisted_idempotency 的预期契约
        assert isinstance(filters["start_at"], datetime)
        # 为 create_job_preserves_filters_and_persisted_idempotency 准备 job_id 场景数据
        job_id = job.id
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 将数据库操作限定在 report_sessions() 的生命周期内，由上下文完成退出处理
    async with report_sessions() as db:
        # A fresh session must reuse equivalent input and reject a changed time window.
        duplicate, created = await sla_service.create_job(db, filters=deepcopy(filters), **kwargs)
        # 核对 duplicate.id、job_id、created 满足 create_job_preserves_filters_and_persisted_idempotency 的预期契约
        assert duplicate.id == job_id and created is False
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 create_job_preserves_filters_and_persisted_idempotency 通过
        with pytest.raises(ValueError, match="idempotency_conflict"):
            # 等待 sla_service.create_job 完成 test_create_job_preserves_filters_and_persisted_idempotency 此阶段的边界操作
            await sla_service.create_job(db, filters={**filters, "end_at": datetime(2026, 9, 20)}, **kwargs)
        # 核对 filters、original 满足 create_job_preserves_filters_and_persisted_idempotency 的预期契约
        assert filters == original
