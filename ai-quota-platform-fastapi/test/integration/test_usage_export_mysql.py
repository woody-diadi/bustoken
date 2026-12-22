"""Real MySQL snapshot, paging, visibility and memory acceptance for usage CSV."""

# Only the guarded, disposable schema below is seeded or removed by these tests.
import asyncio

# 装配 AsyncGenerator, AsyncIterator, Iterator 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
from collections.abc import AsyncGenerator, AsyncIterator, Iterator

# 装配 aclosing 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
from contextlib import aclosing

# 装配 csv 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
import csv

# 装配 UTC, datetime, timedelta 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 StringIO 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
from io import StringIO

# 装配 json 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 sys 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
import sys

# 装配 time 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
from typing import Any

# HTTP tests run the actual router; SQL instrumentation observes data columns and connection returns.
from fastapi import Depends, FastAPI, Request

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_usage_export_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, event, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import api

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import usage_export as exports

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import UsageCostProjection

# 导出测试的商业前置状态由临时私钥签发，生产准入和真实 MySQL 均不替换。
from app.domains.platform.models.licensing import LicensingInstallation

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.schemas.licensing，避免在本模块复制其规则
from app.domains.platform.schemas.licensing import LicensingImportInput

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_enforcement, licensing_service

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import bulk

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer


# Fifty thousand rows fit exactly before END; the last row exercises the limit+1 refusal.
START = datetime(2026, 9, 1)
# 为 usage_export_mysql 准备 END 场景数据
END = START + timedelta(seconds=50)
# 为 usage_export_mysql 准备 ROW_COUNT 场景数据
ROW_COUNT = 50001


def clone_columns(row: Any) -> dict[str, Any]:
    """Copy a persisted test record while allowing MySQL to regenerate computed columns."""
    # Generated primary-attempt keys must be calculated by the real database.
    return {column.name: getattr(row, column.name) for column in row.__table__.columns if column.computed is None}


async def seed_export_rows(schema: str) -> None:
    """Create realistic foreign-key-valid facts in bounded insertion batches."""
    # The helper's caller owns a random disposable schema, never the configured business database.
    engine = _account_engine(schema)
    # 为 seed_export_rows 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 seed_export_rows 准备 usage 场景数据
            usage = clone_columns((await db.execute(select(UsageRecord))).scalars().one())
            # 为 seed_export_rows 准备 attempt 场景数据
            attempt = clone_columns((await db.execute(select(ProviderAttempt))).scalars().one())
            # 为 seed_export_rows 准备 cost 场景数据
            cost = clone_columns((await db.execute(select(UsageCostProjection))).scalars().one())
            # 逐轮处理 range、ROW_COUNT，使 seed_export_rows 按声明的范围推进
            for offset in range(0, ROW_COUNT, 500):
                # Seed only one bounded batch; IDs and attempt numbers remain unique and deterministic.
                indexes = range(offset, min(offset + 500, ROW_COUNT))
                # 等待 db.execute 完成 seed_export_rows 此阶段的边界操作
                await db.execute(
                    ProviderAttempt.__table__.insert(),
                    [dict(attempt, id=200000 + i, attempt_no=i + 2) for i in indexes],
                )
                # 等待 db.execute 完成 seed_export_rows 此阶段的边界操作
                await db.execute(
                    UsageRecord.__table__.insert(),
                    [
                        dict(
                            usage,
                            id=100000 + i,
                            provider_attempt_id=200000 + i,
                            fact_key=f"export-test-{i}",
                            accounted_at=START + timedelta(seconds=i // 1000),
                            requested_model_raw=f"model-{i}",
                            input_tokens=i,
                            quota_eq_amount=Decimal("1.123456789012"),
                        )
                        for i in indexes
                    ],
                )
                # 等待 db.execute 完成 seed_export_rows 此阶段的边界操作
                await db.execute(
                    UsageCostProjection.__table__.insert(),
                    [
                        dict(
                            cost,
                            id=300000 + i,
                            usage_record_id=100000 + i,
                            recognized_base_cost=Decimal("0.123456789012"),
                        )
                        for i in indexes
                    ],
                )
                # 提交事务，使本次数据库变更生效
                await db.commit()
            # CSV escaping and unused large JSON evidence are covered without bloating every fixture row.
            await db.execute(
                update(UsageRecord)
                .where(UsageRecord.id == 100000)
                .values(
                    requested_model_raw='模型,"复杂"\nname',
                    raw_usage_snapshot={"unused": "x" * 100000},
                )
            )
            # 提交事务，使本次数据库变更生效
            await db.commit()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 seed_export_rows 结束后继续占用该资源
        await engine.dispose()


@pytest.fixture(scope="module")
def export_schema() -> Iterator[str]:
    """Install release DDL/seed and test facts only in an owned disposable MySQL database."""
    # The shared guard verifies absence before creation and only drops the schema it created.
    with temporary_acceptance_schema() as schema:
        # 调用 asyncio.run 完成 export_schema 此阶段的边界操作
        asyncio.run(seed_export_rows(schema))
        # 向调用方逐项交付 schema
        yield schema


@pytest.fixture
async def export_engine(export_schema: str) -> AsyncIterator[AsyncEngine]:
    """Use a fresh pool per event loop while reusing the module's inert data."""
    # Production-like pooling allows tests to observe leaked connections.
    engine = _account_engine(export_schema)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 engine
        yield engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 export_engine 结束后继续占用该资源
        await engine.dispose()


async def identity(engine: AsyncEngine, role: str = "enterprise_owner", user_id: int = 101) -> User:
    """Return a detached, loaded identity without changing the stored test user."""
    # Role substitutions only select visibility policies; they are never committed.
    async with AsyncSession(engine, expire_on_commit=False) as db:
        # 为 identity 准备 user 场景数据
        user = await db.get(User, user_id)
        # 核对 user 满足 identity 的预期契约
        assert user is not None
        # 调用 db.expunge 完成 identity 此阶段的边界操作
        db.expunge(user)
        # 为 identity 准备 user.role 场景数据
        user.role = role
        # 将 user 交还调用方，作为 identity 的处理结果
        return user


@pytest.fixture
async def licensed_exports(
    export_engine: AsyncEngine, export_schema: str, issuer: Issuer, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """只为显式选择的导出内容回归安装真实商业授权，结束后移除临时授权行。"""
    # 用生产预览、导入和验签准备前置条件，不能让内容上限测试绕过生产守卫。
    monkeypatch.setattr(licensing_enforcement, "get_license_verifier", lambda: issuer.verifier)
    # 为 licensed_exports 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(licensing_service, "get_license_verifier", lambda: issuer.verifier)
    # 将数据库操作限定在 AsyncSession(export_engine, expire_on_commit=Fals… 的生命周期内，由上下文完成退出处理
    async with AsyncSession(export_engine, expire_on_commit=False) as db:
        # 为 licensed_exports 准备 identity 场景数据
        identity = await licensing_service.initialize_installation(db, user_id=101)
        # 为 licensed_exports 准备 document 场景数据
        document = issuer.document(
            {"deployment_id": identity.deployment_id, "components": ["operations.sla", "reports.delivery_automation"]}
        )
        # 为 licensed_exports 准备 preview 场景数据
        preview = await licensing_service.preview_license(db, document, verifier=issuer.verifier)
        # 等待 licensing_service.import_license 完成 licensed_exports 此阶段的边界操作
        await licensing_service.import_license(
            db,
            LicensingImportInput(
                document=document, expected_version=preview.installation_version, preview_hash=preview.preview_hash
            ),
            user_id=101,
            verifier=issuer.verifier,
        )
    # 商业导出会话必须提供独立授权池，实际执行验签和当前读，不能绕过守卫。
    admission_engine = _account_engine(export_schema)
    # 为 licensed_exports 准备 sessions 场景数据
    sessions = async_sessionmaker(
        export_engine,
        expire_on_commit=False,
        info={"licensing_session_factory": async_sessionmaker(admission_engine, expire_on_commit=False)},
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 sessions
        yield sessions
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 仅删除本夹具在随机隔离库中的部署行，且清理失败仍归还自有授权池。
        try:
            # 将数据库操作限定在 AsyncSession(export_engine) 的生命周期内，由上下文完成退出处理
            async with AsyncSession(export_engine) as db:
                # 等待 db.execute 完成 licensed_exports 此阶段的边界操作
                await db.execute(
                    delete(LicensingInstallation).where(LicensingInstallation.deployment_id == identity.deployment_id)
                )
                # 提交事务，使本次数据库变更生效
                await db.commit()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 admission_engine.dispose 的资源收尾，避免 licensed_exports 结束后继续占用该资源
            await admission_engine.dispose()


def chunks_for(engine: AsyncEngine, user: User, end: datetime = END) -> AsyncGenerator[bytes, None]:
    """Call the production exporter with the same visibility and serialization as its route."""
    # Combine real enterprise/subject visibility with a left-closed/right-open time window.
    conditions = api._visible_usage_conditions(user, user.enterprise_id)
    # 通过 conditions.extend 维护 chunks_for 的阶段集合，使后续成员处理基于最新状态
    conditions.extend([UsageRecord.accounted_at >= START, UsageRecord.accounted_at < end])
    # 为 chunks_for 准备 fields 场景数据
    fields = exports.USAGE_CSV_FIELDS + (exports.USAGE_CSV_COST_FIELDS if api._can_view_sensitive_supply(user) else ())
    # 将 exports.usage_csv_chunks、engine、conditions、fields、api… 交还调用方，作为 chunks_for 的处理结果
    return exports.usage_csv_chunks(
        engine,
        conditions,
        fields,
        lambda payload, cost: api._attach_usage_cost(payload, cost, user),
    )


@pytest.mark.asyncio
async def test_mysql_pages_preserve_csv_and_snapshot(
    export_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """All pages use one snapshot, including costs updated by another transaction."""
    # Three small pages cross timestamp ties; this test does not need to receive all 50,000 rows.
    monkeypatch.setattr(bulk.settings, "BULK_READ_BATCH_SIZE", 37)
    # 为 mysql_pages_preserve_csv_and_snapshot 准备 owner 场景数据
    owner = await identity(export_engine)
    # 为 mysql_pages_preserve_csv_and_snapshot 准备 statements 场景数据
    statements = []

    def observe(_conn: Any, _cursor: Any, statement: str, _parameters: Any, _context: Any, _many: bool) -> None:
        # Retain SELECT shapes only; no credentials or SQL parameter values enter test reports.
        """Inspect only SELECT shapes executed on the export snapshot connection."""
        # 依据 statement.startswith、_conn.get_execution_options(…).get、_conn.ge… 区分处理路径，保证 observe 只执行适用分支
        if statement.startswith("SELECT") and _conn.get_execution_options().get("isolation_level") == "REPEATABLE READ":
            # 通过 statements.append 维护 observe 的阶段集合，使后续成员处理基于最新状态
            statements.append(statement)

    # 调用 event.listen 完成 test_mysql_pages_preserve_csv_and_snapshot 此阶段的边界操作
    event.listen(export_engine.sync_engine, "before_cursor_execute", observe)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 aclosing(chunks_for(export_engine, owner, START +… 内，退出时交还上下文管理器收尾
        async with aclosing(chunks_for(export_engine, owner, START + timedelta(seconds=1))) as stream:
            # 为 mysql_pages_preserve_csv_and_snapshot 准备 header 场景数据
            header = await anext(stream)
            # This concurrent write occurs after preflight established the snapshot, before page one.
            async with AsyncSession(export_engine) as other:
                # 等待 other.execute 完成 test_mysql_pages_preserve_csv_and_snapshot 此阶段的边界操作
                await other.execute(
                    update(UsageCostProjection)
                    .where(
                        UsageCostProjection.usage_record_id == 100999,
                    )
                    .values(recognized_base_cost=Decimal("9"))
                )
                # A newly committed fact inside the time window must not enter this existing snapshot.
                base_attempt = await other.get(ProviderAttempt, 200000)
                # 为 mysql_pages_preserve_csv_and_snapshot 准备 base_usage 场景数据
                base_usage = await other.get(UsageRecord, 100000)
                # 等待 other.execute 完成 test_mysql_pages_preserve_csv_and_snapshot 此阶段的边界操作
                await other.execute(
                    ProviderAttempt.__table__.insert().values(
                        **dict(clone_columns(base_attempt), id=260000, attempt_no=60002),
                    )
                )
                # 等待 other.execute 完成 test_mysql_pages_preserve_csv_and_snapshot 此阶段的边界操作
                await other.execute(
                    UsageRecord.__table__.insert().values(
                        **dict(
                            clone_columns(base_usage),
                            id=160000,
                            provider_attempt_id=260000,
                            fact_key="after-export-preflight",
                            input_tokens=999999,
                        ),
                    )
                )
                # 调用 other.commit 执行其约定操作
                await other.commit()
            # 为 mysql_pages_preserve_csv_and_snapshot 准备 content 场景数据
            content = header + b"".join([chunk async for chunk in stream])
        # 为 mysql_pages_preserve_csv_and_snapshot 准备 rows 场景数据
        rows = list(csv.DictReader(StringIO(content.decode("utf-8"))))
        # 核对 len、rows 满足 mysql_pages_preserve_csv_and_snapshot 的预期契约
        assert len(rows) == 1000
        # 核对 list、int、row、rows、range 满足 mysql_pages_preserve_csv_and_snapshot 的预期契约
        assert [int(row["input_tokens"]) for row in rows] == list(range(999, -1, -1))
        # 核对 rows 满足 mysql_pages_preserve_csv_and_snapshot 的预期契约
        assert rows[0]["recognized_base_cost"] == "0.123456789012"
        # 核对 rows 满足 mysql_pages_preserve_csv_and_snapshot 的预期契约
        assert rows[-1]["requested_model_raw"] == '模型,"复杂"\nname'
        # 核对 all、row、rows 满足 mysql_pages_preserve_csv_and_snapshot 的预期契约
        assert all(row["quota_eq_amount"] == "1.123456789012" for row in rows)
        # No wide JSON evidence columns may enter an export page query.
        page_queries = [sql for sql in statements if "usage_records.request_id" in sql]
        # 核对 page_queries、all、sql 满足 mysql_pages_preserve_csv_and_snapshot 的预期契约
        assert page_queries and all("LIMIT" in sql and "raw_usage_snapshot" not in sql for sql in page_queries)
        # 核对 export_engine.pool.checkedout 满足 mysql_pages_preserve_csv_and_snapshot 的预期契约
        assert export_engine.pool.checkedout() == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Restore the single mutable cost projection for other independent cases.
        event.remove(export_engine.sync_engine, "before_cursor_execute", observe)
        # 将数据库操作限定在 AsyncSession(export_engine) 的生命周期内，由上下文完成退出处理
        async with AsyncSession(export_engine) as db:
            # Remove only the two concurrency-probe rows created above, inside the disposable schema.
            await db.execute(delete(UsageRecord).where(UsageRecord.id == 160000))
            # 等待 db.execute 完成 test_mysql_pages_preserve_csv_and_snapshot 此阶段的边界操作
            await db.execute(delete(ProviderAttempt).where(ProviderAttempt.id == 260000))
            # 等待 db.execute 完成 test_mysql_pages_preserve_csv_and_snapshot 此阶段的边界操作
            await db.execute(
                update(UsageCostProjection)
                .where(
                    UsageCostProjection.usage_record_id == 100999,
                )
                .values(recognized_base_cost=Decimal("0.123456789012"))
            )
            # 提交事务，使本次数据库变更生效
            await db.commit()


@pytest.mark.asyncio
async def test_http_limits_filters_and_redaction(export_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch) -> None:
    """Drive the real endpoint for row-limit, time-range, role and tenant boundaries."""
    # A small total limit makes equality and overflow easy to verify against the 1,000-row time slice.
    monkeypatch.setattr(bulk, "DIRECT_DOWNLOAD_ROWS", 1000)
    # 为 http_limits_filters_and_redaction 准备 current 场景数据
    current = await identity(export_engine)

    async def database() -> AsyncIterator[AsyncSession]:
        """Use only the disposable MySQL schema for this HTTP request."""
        # 将数据库操作限定在 AsyncSession(export_engine) 的生命周期内，由上下文完成退出处理
        async with AsyncSession(export_engine) as db:
            # 向调用方逐项交付 db
            yield db

    async def actor(_db: AsyncSession = Depends(api.get_db)) -> User:
        """Provide the loaded test identity to the real route."""
        # 将 current 交还调用方，作为 actor 的处理结果
        return current

    # 为 http_limits_filters_and_redaction 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_http_limits_filters_and_redaction 此阶段的边界操作
    app.include_router(api.router)
    # 为 http_limits_filters_and_redaction 准备 app.dependency_overrides[api.get_db] 场景数据
    app.dependency_overrides[api.get_db] = database
    # 为 http_limits_filters_and_redaction 准备 app.dependency_overrides[api.get_current_user] 场景数据
    app.dependency_overrides[api.get_current_user] = actor
    # HTTP timestamps are explicit UTC; MySQL fixture values remain naive UTC.
    start_at = START.replace(tzinfo=UTC)
    # 为 http_limits_filters_and_redaction 准备 end_at 场景数据
    end_at = END.replace(tzinfo=UTC)
    # 为 http_limits_filters_and_redaction 准备 params 场景数据
    params = {"start_at": start_at.isoformat(), "end_at": (start_at + timedelta(seconds=1)).isoformat()}
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # At the limit the complete CSV is returned; no records are silently removed.
        result = await client.get("/api/v1/usage/export", params=params)
        # 核对 result.status_code 满足 http_limits_filters_and_redaction 的预期契约
        assert result.status_code == 200, result.text
        # 核对 len、list、csv.DictReader、StringIO、result.text 满足 http_limits_filters_and_redaction 的预期契约
        assert len(list(csv.DictReader(StringIO(result.text)))) == 1000
        # 核对 result.text.splitlines 满足 http_limits_filters_and_redaction 的预期契约
        assert "recognized_base_cost" in result.text.splitlines()[0]
        # 为 http_limits_filters_and_redaction 准备 overflow 场景数据
        overflow = await client.get("/api/v1/usage/export", params={"start_at": start_at.isoformat()})
        # 核对 overflow.status_code 满足 http_limits_filters_and_redaction 的预期契约
        assert overflow.status_code in (409, 422)
        # 核对 overflow.json 满足 http_limits_filters_and_redaction 的预期契约
        assert overflow.json()["data"]["error_code"] in {"EXPORT_SMTP_REQUIRED", "EXPORT_EMAIL_REQUIRED"}
        # 核对 overflow.headers 满足 http_limits_filters_and_redaction 的预期契约
        assert "content-disposition" not in overflow.headers
        # 为 http_limits_filters_and_redaction 准备 invalid 场景数据
        invalid = await client.get(
            "/api/v1/usage/export", params={"start_at": end_at.isoformat(), "end_at": start_at.isoformat()}
        )
        # 核对 invalid.status_code 满足 http_limits_filters_and_redaction 的预期契约
        assert invalid.status_code == 400
        # Existing request and model-source filters must still be honored before preflight.
        empty = await client.get("/api/v1/usage/export", params={**params, "request_id": "absent"})
        # 核对 empty.status_code、len、list、csv.DictReader、StringIO 满足 http_limits_filters_and_redaction 的预期契约
        assert empty.status_code == 200 and len(list(csv.DictReader(StringIO(empty.text)))) == 0
        # 为 http_limits_filters_and_redaction 准备 forbidden 场景数据
        forbidden = await client.get("/api/v1/usage/export", params={**params, "enterprise_id": 2})
        # 核对 forbidden.status_code 满足 http_limits_filters_and_redaction 的预期契约
        assert forbidden.status_code == 403
        # Employees cannot see other subjects or supply-side columns, while own records still export.
        current = await identity(export_engine, "employee", 100)
        # 为 http_limits_filters_and_redaction 准备 employee 场景数据
        employee = await client.get("/api/v1/usage/export", params=params)
        # 核对 employee.status_code 满足 http_limits_filters_and_redaction 的预期契约
        assert employee.status_code == 200
        # 核对 len、list、csv.DictReader、StringIO、employee.text 满足 http_limits_filters_and_redaction 的预期契约
        assert len(list(csv.DictReader(StringIO(employee.text)))) == 1000
        # 核对 employee.text.splitlines 满足 http_limits_filters_and_redaction 的预期契约
        assert "provider_id" not in employee.text.splitlines()[0]
        # 核对 employee.text.splitlines 满足 http_limits_filters_and_redaction 的预期契约
        assert "recognized_base_cost" not in employee.text.splitlines()[0]
        # 为 http_limits_filters_and_redaction 准备 current 场景数据
        current = await identity(export_engine, "employee", 103)
        # 为 http_limits_filters_and_redaction 准备 hidden 场景数据
        hidden = await client.get("/api/v1/usage/export", params=params)
        # 核对 hidden.status_code、len、list、csv.DictReader、StringIO 满足 http_limits_filters_and_redaction 的预期契约
        assert hidden.status_code == 200 and len(list(csv.DictReader(StringIO(hidden.text)))) == 0
    # 核对 export_engine.pool.checkedout 满足 http_limits_filters_and_redaction 的预期契约
    assert export_engine.pool.checkedout() == 0
    # 核对 bulk._active_exports 满足 http_limits_filters_and_redaction 的预期契约
    assert bulk._active_exports == 0


@pytest.mark.asyncio
async def test_mysql_disconnect_returns_connection(export_engine: AsyncEngine) -> None:
    """A slow client disconnect closes the real MySQL snapshot before releasing its slot."""
    # Request one page, then disconnect while its send is blocked.
    owner = await identity(export_engine)
    # 为 mysql_disconnect_returns_connection 准备 sent 场景数据
    sent = asyncio.Event()
    # 为 mysql_disconnect_returns_connection 准备 disconnect 场景数据
    disconnect = asyncio.Event()
    # 为 mysql_disconnect_returns_connection 准备 req 场景数据
    req = Request({"type": "http", "method": "GET", "path": "/api/v1/usage/export", "headers": []})
    # 保留 response 的实际执行结果，供 mysql_disconnect_returns_connection 核对行为
    response = exports.UsageExportResponse(req, lambda: chunks_for(export_engine, owner))

    async def receive() -> dict:
        """Deliver the simulated disconnect only after the test releases it."""
        # 等待 disconnect.wait 完成 receive 此阶段的边界操作
        await disconnect.wait()
        # 将 此分支约定的值 交还调用方，作为 receive 的处理结果
        return {"type": "http.disconnect"}

    async def send(frame: dict) -> None:
        """Observe ASGI output at the required test boundary."""
        # 依据 frame.get(…).startswith、frame.get 区分处理路径，保证 send 只执行适用分支
        if frame.get("body", b"").startswith(b"2026"):
            # 调用 sent.set 完成 send 此阶段的边界操作
            sent.set()
            # 等待 asyncio.Event(…).wait 完成 send 此阶段的边界操作
            await asyncio.Event().wait()

    # 为 mysql_disconnect_returns_connection 准备 task 场景数据
    task = asyncio.create_task(response(req.scope, receive, send))
    # 等待 asyncio.wait_for 完成 test_mysql_disconnect_returns_connection 此阶段的边界操作
    await asyncio.wait_for(sent.wait(), 10)
    # 核对 export_engine.pool.checkedout 满足 mysql_disconnect_returns_connection 的预期契约
    assert export_engine.pool.checkedout() == 1
    # 调用 disconnect.set 完成 test_mysql_disconnect_returns_connection 此阶段的边界操作
    disconnect.set()
    # 等待 asyncio.wait_for 完成 test_mysql_disconnect_returns_connection 此阶段的边界操作
    await asyncio.wait_for(task, 5)
    # 核对 export_engine.pool.checkedout 满足 mysql_disconnect_returns_connection 的预期契约
    assert export_engine.pool.checkedout() == 0
    # 核对 bulk._active_exports 满足 mysql_disconnect_returns_connection 的预期契约
    assert bulk._active_exports == 0


def resident_bytes() -> int:
    """Read the process working set on the supported Windows/Linux test hosts."""
    # Use native counters so memory measurement does not require an extra production/test dependency.
    if sys.platform == "win32":
        # 装配 ctypes 依赖，使 resident_bytes 使用标准接口完成其职责
        import ctypes

        # 装配 wintypes 依赖，使 resident_bytes 使用标准接口完成其职责
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            """Match PROCESS_MEMORY_COUNTERS including pointer-sized fields."""

            # Windows exposes current working set separately from lifetime peak.
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in (
                    "peak_working_set",
                    "working_set",
                    "peak_paged",
                    "paged",
                    "peak_nonpaged",
                    "nonpaged",
                    "pagefile",
                    "peak_pagefile",
                )
            ]

        # Set handle width explicitly; default ctypes integer returns truncate 64-bit handles.
        current = ctypes.windll.kernel32.GetCurrentProcess
        # 为 resident_bytes 准备 current.restype 场景数据
        current.restype = wintypes.HANDLE
        # 为 resident_bytes 准备 read 场景数据
        read = ctypes.windll.psapi.GetProcessMemoryInfo
        # 为 resident_bytes 准备 read.argtypes 场景数据
        read.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        # 为 resident_bytes 准备 counters 场景数据
        counters = Counters()
        # 为 resident_bytes 准备 counters.cb 场景数据
        counters.cb = ctypes.sizeof(counters)
        # 用 read、counters.cb、current、ctypes.byref 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not read(current(), ctypes.byref(counters), counters.cb):
            # 终止 resident_bytes 此条失败路径，将异常交给调用方决定后续处理
            raise ctypes.WinError()
        # 将 int、counters.working_set 交还调用方，作为 resident_bytes 的处理结果
        return int(counters.working_set)
    # Linux statm provides current resident pages, rather than a lifetime-only high watermark.
    return int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")


@pytest.mark.asyncio
async def test_mysql_large_exports_keep_memory_bounded(export_engine: AsyncEngine) -> None:
    """Measure real pages without a collecting HTTP test client masking streaming behavior."""
    # Warm model/driver caches before comparing a 1,000-row export to two simultaneous 50,000-row exports.
    owner = await identity(export_engine)
    # 把资源使用限定在 aclosing(chunks_for(export_engine, owner, START +… 内，退出时交还上下文管理器收尾
    async with aclosing(chunks_for(export_engine, owner, START + timedelta(seconds=1))) as warm:
        # 逐轮处理 warm，使 test_mysql_large_exports_keep_memory_bounded 按声明的范围推进
        async for _ in warm:
            # 此分支无需额外操作，保留合法的空语句体
            pass
    # 为 mysql_large_exports_keep_memory_bounded 准备 metrics 场景数据
    metrics = []
    # 逐轮处理 此处限定的输入，使 test_mysql_large_exports_keep_memory_bounded 按声明的范围推进
    for rows, concurrent in [(1000, 1), (50000, 1), (50000, 2)]:
        # Sample actual process working set while discarding chunks; collecting a client body would distort RSS.
        before = resident_bytes()
        # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
        started = time.monotonic()
        # 为 mysql_large_exports_keep_memory_bounded 准备 samples 场景数据
        samples = []

        async def consume(row_count: int, samples: list[int]) -> int:
            """Discard CSV pages while sampling the current process working set."""
            # 为 consume 准备 count 场景数据
            count = 0
            # 把资源使用限定在 aclosing(chunks_for(export_engine, owner, START +… 内，退出时交还上下文管理器收尾
            async with aclosing(
                chunks_for(export_engine, owner, START + timedelta(seconds=row_count // 1000))
            ) as stream:
                # 逐轮处理 stream，使 consume 按声明的范围推进
                async for chunk in stream:
                    # 推进 count 的累计状态，让后续判定包含本轮处理结果
                    count += len(chunk)
                    # 通过 samples.append 维护 consume 的阶段集合，使后续成员处理基于最新状态
                    samples.append(resident_bytes())
            # 将 count 交还调用方，作为 consume 的处理结果
            return count

        # 为 mysql_large_exports_keep_memory_bounded 准备 sizes 场景数据
        sizes = await asyncio.gather(*(consume(rows, samples) for _ in range(concurrent)))
        # 通过 metrics.append 维护 test_mysql_large_exports_keep_memory_bounded 的阶段集合，使后续成员处理基于最新状态
        metrics.append(
            {
                "rows_per_export": rows,
                "concurrent": concurrent,
                "csv_bytes": sizes,
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "rss_before_bytes": before,
                "rss_peak_bytes": max(samples),
                "rss_after_bytes": resident_bytes(),
                "rss_page_samples": samples,
            }
        )
        # 核对 export_engine.pool.checkedout 满足 mysql_large_exports_keep_memory_bounded 的预期契约
        assert export_engine.pool.checkedout() == 0
    # Compare against the warmed process, allowing driver/allocator noise without permitting full-export buffering.
    assert metrics[1]["rss_peak_bytes"] - metrics[0]["rss_peak_bytes"] < 64 * 1024 * 1024
    # 核对 metrics 满足 mysql_large_exports_keep_memory_bounded 的预期契约
    assert metrics[2]["rss_peak_bytes"] - metrics[0]["rss_peak_bytes"] < 128 * 1024 * 1024
    # 为 mysql_large_exports_keep_memory_bounded 准备 target 场景数据
    target = Path("var/r01-memory.json")
    # 调用 target.parent.mkdir 完成 test_mysql_large_exports_keep_memory_bounded 此阶段的边界操作
    target.parent.mkdir(parents=True, exist_ok=True)
    # 通过 target.write_text 交付 test_mysql_large_exports_keep_memory_bounded 的输出，使调用方或后续步骤取得结果
    target.write_text(json.dumps(metrics, indent=2), encoding="utf-8")


@pytest.mark.asyncio
async def test_audit_exports_share_limits_and_combined_tier_cursor(export_engine, monkeypatch):
    """Actual MySQL audit exports reject oversized input and retain both equal-ID tiers."""

    # 复用真实实现 app.domains.api_support，避免在本模块复制其规则
    from app.domains.api_support import ApiBoundaryError

    # 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
    from app.domains.platform.api import audit

    # 复用真实实现 app.domains.platform.models.audit_log，避免在本模块复制其规则
    from app.domains.platform.models.audit_log import AuditLog

    # 复用真实实现 app.domains.platform.models.audit_log_archive，避免在本模块复制其规则
    from app.domains.platform.models.audit_log_archive import AuditLogArchive

    # 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
    from app.domains.platform.services import audit_compliance

    # 为 audit_exports_share_limits_and_combined_tier_cursor 准备 current 场景数据
    current = await identity(export_engine)
    # 为 audit_exports_share_limits_and_combined_tier_cursor 准备 first_id 场景数据
    first_id = 700000
    # 为 audit_exports_share_limits_and_combined_tier_cursor 准备 timestamp 场景数据
    timestamp = START + timedelta(days=2)
    # Use separate table identities with tied timestamps to exercise the third cursor component.
    async with AsyncSession(export_engine) as db:
        # 逐轮处理 AuditLog、AuditLogArchive，使 test_audit_exports_share_limits_and_combined_tier_cursor 按声明的范围推进
        for model in (AuditLog, AuditLogArchive):
            # 等待 db.execute 完成 test_audit_exports_share_limits_and_combined_tier_cursor 此阶段的边界操作
            await db.execute(
                model.__table__.insert(),
                [
                    dict(
                        id=first_id + i,
                        enterprise_id=current.enterprise_id,
                        user_id=current.id,
                        action="bulk.regression",
                        created_at=timestamp,
                        is_privileged=False,
                        canonicalization_version="audit-json-v1",
                        detail={"message": "宽" * 2000},
                        log_hash=None,
                        prev_hash=None,
                    )
                    for i in range(11)
                ],
            )
        # 提交事务，使本次数据库变更生效
        await db.commit()

    async def database():
        """Keep every API query inside this test's disposable MySQL schema."""
        # 将数据库操作限定在 AsyncSession(export_engine) 的生命周期内，由上下文完成退出处理
        async with AsyncSession(export_engine) as db:
            # 向调用方逐项交付 db
            yield db

    # 为 audit_exports_share_limits_and_combined_tier_cursor 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_audit_exports_share_limits_and_combined_tier_cursor 此阶段的边界操作
    app.include_router(audit.router)
    # 为 audit_exports_share_limits_and_combined_tier_cursor 准备 app.dependency_overrides[audit.get_db] 场景数据
    app.dependency_overrides[audit.get_db] = database
    # 为 test_audit_exports_share_limits_and_combined_tier_cursor 绑定 app.dependency_overrides[audit.get_current_user] 回调…
    app.dependency_overrides[audit.get_current_user] = lambda: current
    # 为 audit_exports_share_limits_and_combined_tier_cursor 准备 params 场景数据
    params = {
        "start_date": timestamp.replace(tzinfo=UTC).isoformat(),
        "end_date": (timestamp.replace(tzinfo=UTC) + timedelta(seconds=1)).isoformat(),
        "include_archived": True,
    }
    # 为 audit_exports_share_limits_and_combined_tier_cursor 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bulk.settings, "BULK_READ_BATCH_SIZE", 3)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 为 audit_exports_share_limits_and_combined_tier_cursor 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(bulk, "DIRECT_DOWNLOAD_ROWS", 21)
            # 为 audit_exports_share_limits_and_combined_tier_cursor 准备 refused 场景数据
            refused = await client.get("/api/v1/audit-logs/export", params=params)
            # 核对 refused.status_code、refused.headers 满足 audit_exports_share_limits_and_combined_tier_cursor 的预期契约
            assert refused.status_code in (409, 422) and "content-disposition" not in refused.headers
            # 为 audit_exports_share_limits_and_combined_tier_cursor 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(bulk, "DIRECT_DOWNLOAD_ROWS", 22)
            # 保留 result 的实际执行结果，供 audit_exports_share_limits_and_combined_tier_cursor 核对行为
            result = await client.get("/api/v1/audit-logs/export", params={**params, "format": "json"})
            # 核对 result.status_code 满足 audit_exports_share_limits_and_combined_tier_cursor 的预期契约
            assert result.status_code == 200, result.text
            # 为 audit_exports_share_limits_and_combined_tier_cursor 准备 records 场景数据
            records = result.json()
            # 核对 len、records 满足 audit_exports_share_limits_and_combined_tier_cursor 的预期契约
            assert len(records) == 22
            # 核对 len、row、records 满足 audit_exports_share_limits_and_combined_tier_cursor 的预期契约
            assert len({(row["id"], row["is_archived"]) for row in records}) == 22
            # 核对 sorted、row、records 满足 audit_exports_share_limits_and_combined_tier_cursor 的预期契约
            assert [(row["id"], row["is_archived"]) for row in records] == sorted(
                [(row["id"], row["is_archived"]) for row in records],
                reverse=True,
            )
            # Large details are rejected for JSON but never loaded for the narrow CSV projection.
            monkeypatch.setattr(bulk.settings, "BULK_MAX_INPUT_BYTES", 10000)
            # 为 audit_exports_share_limits_and_combined_tier_cursor 准备 wide 场景数据
            wide = await client.get("/api/v1/audit-logs/export", params={**params, "format": "json"})
            # 核对 wide.status_code 满足 audit_exports_share_limits_and_combined_tier_cursor 的预期契约
            assert wide.status_code == 413
            # 为 audit_exports_share_limits_and_combined_tier_cursor 准备 narrow 场景数据
            narrow = await client.get("/api/v1/audit-logs/export", params={**params, "format": "csv"})
            # 核对 narrow.status_code 满足 audit_exports_share_limits_and_combined_tier_cursor 的预期契约
            assert narrow.status_code == 200, narrow.text
            # 核对 len、list、csv.DictReader、StringIO、narrow.content.decode 满足 audit_exports_share_limits_and_combined_tier…
            assert len(list(csv.DictReader(StringIO(narrow.content.decode("utf-8-sig"))))) == 22
        # The complete compliance chain cap covers hot plus archive rows before any payload is decoded.
        monkeypatch.setattr(bulk.settings, "BULK_MAX_INPUT_BYTES", 32 * 1024 * 1024)
        # 为 audit_exports_share_limits_and_combined_tier_cursor 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(bulk.settings, "AUDIT_COMPLIANCE_MAX_REPORT_ROWS", 21)
        # 将数据库操作限定在 AsyncSession(export_engine) 的生命周期内，由上下文完成退出处理
        async with AsyncSession(export_engine) as db:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 audit_exports_share_limits_and_combined_tier_cursor 通过
            with pytest.raises(ApiBoundaryError) as caught:
                # 等待 audit_compliance.load_audit_entries 完成 test_audit_exports_share_limits_and_combined_tier_cursor 此阶…
                await audit_compliance.load_audit_entries(
                    db,
                    enterprise_id=current.enterprise_id,
                    start_at=timestamp,
                    end_at=timestamp + timedelta(seconds=1),
                    include_archived=True,
                )
            # 核对 caught.value.code 满足 audit_exports_share_limits_and_combined_tier_cursor 的预期契约
            assert caught.value.code == "AUDIT_REPORT_TOO_LARGE"
        # 核对 bulk._active_exports 满足 audit_exports_share_limits_and_combined_tier_cursor 的预期契约
        assert bulk._active_exports == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Remove only this test's explicit IDs, retaining the module's usage acceptance data.
        async with AsyncSession(export_engine) as db:
            # 逐轮处理 AuditLog、AuditLogArchive，使 test_audit_exports_share_limits_and_combined_tier_cursor 按声明的范围推进
            for model in (AuditLog, AuditLogArchive):
                # 等待 db.execute 完成 test_audit_exports_share_limits_and_combined_tier_cursor 此阶段的边界操作
                await db.execute(delete(model).where(model.id.between(first_id, first_id + 10)))
            # 提交事务，使本次数据库变更生效
            await db.commit()


@pytest.mark.asyncio
async def test_sla_and_scheduled_exports_reject_complete_input_before_rendering(
    export_engine, monkeypatch, tmp_path, licensed_exports
):
    """Shared row/byte admission also protects actual SLA and scheduled-report queries."""

    # 装配 SimpleNamespace 依赖，使 test_sla_and_scheduled_exports_reject_complete_input_before_rendering 使用标准接口完成其职责
    from types import SimpleNamespace

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import background_runtime

    # 复用真实实现 app.domains.analytics，避免在本模块复制其规则
    from app.domains.analytics import sla_service

    # 复用真实实现 app.domains.api_support，避免在本模块复制其规则
    from app.domains.api_support import ApiBoundaryError

    # 签名策略和导出产物使用不同目录，空输出断言只观察业务文件。
    tmp_path = tmp_path / "exports"
    # 调用 tmp_path.mkdir 完成 test_sla_and_scheduled_exports_reject_complete_input_before_rendering 此阶段的边界操作
    tmp_path.mkdir()
    # 为 sla_and_scheduled_exports_reject_complete_input_before_rendering 准备 current 场景数据
    current = await identity(export_engine)
    # 为 sla_and_scheduled_exports_reject_complete_input_before_rendering 准备 filters 场景数据
    filters = dict(
        enterprise_id=current.enterprise_id,
        start_at=None,
        end_at=None,
        provider_id=None,
        pool_id=None,
        account_id=None,
        model_id=None,
        protocol=None,
    )
    # 为 sla_and_scheduled_exports_reject_complete_input_before_rendering 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bulk.settings, "SLA_MAX_INPUT_ROWS", 1000)
    # 内容上限验收先经过真实组件准入，使用带独立授权工厂的业务会话。
    async with licensed_exports() as db:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 sla_and_scheduled_exports_reject_complete_input_before_rendering 通过
        with pytest.raises(ApiBoundaryError) as caught:
            # 等待 sla_service.summary 完成 test_sla_and_scheduled_exports_reject_complete_input_before_rendering 此阶段的边界操作
            await sla_service.summary(db, **filters)
        # 核对 caught.value.code 满足 sla_and_scheduled_exports_reject_complete_input_before_rendering 的预期契约
        assert caught.value.code == "BULK_TOO_MANY_ROWS"
    # The exact request/attempt projection excludes JSON evidence, even with a tiny byte budget.
    monkeypatch.setattr(bulk.settings, "SLA_MAX_INPUT_ROWS", 100000)
    # 为 sla_and_scheduled_exports_reject_complete_input_before_rendering 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bulk.settings, "BULK_MAX_INPUT_BYTES", 1000)
    # 把资源使用限定在 licensed_exports() 内，退出时交还上下文管理器收尾
    async with licensed_exports() as db:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 sla_and_scheduled_exports_reject_complete_input_before_rendering 通过
        with pytest.raises(ApiBoundaryError) as caught:
            # 等待 sla_service.summary 完成 test_sla_and_scheduled_exports_reject_complete_input_before_rendering 此阶段的边界操作
            await sla_service.summary(db, **filters)
        # 核对 caught.value.code 满足 sla_and_scheduled_exports_reject_complete_input_before_rendering 的预期契约
        assert caught.value.code == "BULK_INPUT_TOO_LARGE"
    # 为 sla_and_scheduled_exports_reject_complete_input_before_rendering 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bulk.settings, "BULK_MAX_INPUT_BYTES", 32 * 1024 * 1024)
    # 为 sla_and_scheduled_exports_reject_complete_input_before_rendering 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bulk, "DIRECT_DOWNLOAD_ROWS", 1000)
    # 为 sla_and_scheduled_exports_reject_complete_input_before_rendering 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bulk.settings, "EXPORT_OUTPUT_DIRECTORY", str(tmp_path))
    # 为 sla_and_scheduled_exports_reject_complete_input_before_rendering 准备 schedule 场景数据
    schedule = SimpleNamespace(
        id=800000,
        enterprise_id=current.enterprise_id,
        scope_type="enterprise",
        scope_key=f"enterprise:{current.enterprise_id}",
        filter_spec={},
        schedule_code="bulk-overflow",
        frequency="daily",
        timezone="UTC",
        schedule_spec={},
        next_run_at=END,
        last_run_at=START,
        format="xlsx",
    )
    # 核对 background_runtime._schedule_period、schedule、END、START 满足 sla_and_scheduled_exports_reject_complete_input_befo…
    assert background_runtime._schedule_period(schedule, END) == (START, END)
    # 把资源使用限定在 licensed_exports() 内，退出时交还上下文管理器收尾
    async with licensed_exports() as db:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 sla_and_scheduled_exports_reject_complete_input_before_rendering 通过
        with pytest.raises(ApiBoundaryError) as caught:
            # 等待 background_runtime._write_export 完成 test_sla_and_scheduled_exports_reject_complete_input_before_render…
            await background_runtime._write_export(db, schedule, END)
        # 核对 caught.value.code 满足 sla_and_scheduled_exports_reject_complete_input_before_rendering 的预期契约
        assert caught.value.code == "EXPORT_SMTP_REQUIRED"
        # 核对 db.new 满足 sla_and_scheduled_exports_reject_complete_input_before_rendering 的预期契约
        assert not db.new
    # 核对 list、tmp_path.iterdir 满足 sla_and_scheduled_exports_reject_complete_input_before_rendering 的预期契约
    assert not list(tmp_path.iterdir())
    # 核对 bulk._active_exports、export_engine.pool.checkedout 满足 sla_and_scheduled_exports_reject_complete_input_before_r…
    assert export_engine.pool.checkedout() == 0 and bulk._active_exports == 0


# 按不可变实际落点筛选，候选快照及后来的池成员关系不能替代请求归属。
@pytest.mark.asyncio
@pytest.mark.parametrize("row_limit", [2, 1], ids=["exact-pool-limit", "pool-overflow"])
async def test_scheduled_account_pool_export_filters_before_admission(
    export_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    row_limit: int,
    licensed_exports: async_sessionmaker[AsyncSession],
) -> None:
    """实际账户池过滤先于行数准入；候选快照不串池，超限不生成文件或冻结报表。"""

    # 使用现行导出、冻结报表与 MySQL 查询，避免继续验证已废弃的内存筛选器。
    from types import SimpleNamespace

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import JSON, func

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import background_runtime

    # 复用真实实现 app.domains.analytics.models，避免在本模块复制其规则
    from app.domains.analytics.models import UsageStatement, UsageStatementLine

    # 复用真实实现 app.domains.api_support，避免在本模块复制其规则
    from app.domains.api_support import ApiBoundaryError

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import AccountPool

    # 输出仅写入 pytest 临时目录；整租户有五万条记录，目标池固定为两条。
    # 签名策略和导出产物使用不同目录，空输出断言只观察业务文件。
    tmp_path = tmp_path / "exports"
    # 调用 tmp_path.mkdir 完成 test_scheduled_account_pool_export_filters_before_admission 此阶段的边界操作
    tmp_path.mkdir()
    # 为 scheduled_account_pool_export_filters_before_admission 准备 current 场景数据
    current = await identity(export_engine)
    # 为 scheduled_account_pool_export_filters_before_admission 准备 target_pool_id 场景数据
    target_pool_id = 910000
    # 为 scheduled_account_pool_export_filters_before_admission 准备 pool_key 场景数据
    pool_key = f"account_pool:{target_pool_id}"
    # 为 scheduled_account_pool_export_filters_before_admission 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bulk, "DIRECT_DOWNLOAD_ROWS", row_limit)
    # 为 scheduled_account_pool_export_filters_before_admission 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background_runtime.settings, "EXPORT_OUTPUT_DIRECTORY", str(tmp_path))
    # 为 scheduled_account_pool_export_filters_before_admission 准备 schedule 场景数据
    schedule = SimpleNamespace(
        id=810000,
        enterprise_id=current.enterprise_id,
        scope_type="account_pool",
        scope_key=pool_key,
        filter_spec={},
        filter_hash=b"p" * 32,
        schedule_code="account-pool-admission",
        frequency="daily",
        timezone="UTC",
        schedule_spec={},
        next_run_at=END,
        last_run_at=START,
        format="json",
    )
    # 核对 background_runtime._schedule_period、schedule、END、START 满足 scheduled_account_pool_export_filters_before_admissi…
    assert background_runtime._schedule_period(schedule, END) == (START, END)
    # 同池、异池、空对象、JSON null 与缺失/空 pool_id 全部由真实数据库判定。
    snapshots = [
        {"pool_id": pool_key},
        {"pool_id": pool_key},
        {"pool_id": "another-export-pool"},
        {},
        JSON.NULL,
        {"pool_id": None},
        {"unrelated": pool_key},
    ]
    # 主事务保留筛选样本；授权检查仍在独立池内观察已提交的许可。
    async with licensed_exports() as db:
        # 修改只处于本测试事务，退出后回滚，不污染其他复用此临时 schema 的用例。
        try:
            # 按查询约定提取 template_pool，让后续逻辑区分空结果和实际记录
            template_pool = (await db.scalars(select(AccountPool))).first()
            # 核对 template_pool 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
            assert template_pool is not None
            # 等待 db.execute 完成 test_scheduled_account_pool_export_filters_before_admission 此阶段的边界操作
            await db.execute(
                AccountPool.__table__.insert(),
                dict(clone_columns(template_pool), id=target_pool_id, code="cleanup-export-pool", is_default=False),
            )
            # 逐轮处理 enumerate、snapshots，使 test_scheduled_account_pool_export_filters_before_admission 按声明的范围推进
            for offset, snapshot in enumerate(snapshots):
                # 为 scheduled_account_pool_export_filters_before_admission 准备 changes 场景数据
                changes = {"routing_snapshot": snapshot}
                # 依据 offset 区分处理路径，保证 test_scheduled_account_pool_export_filters_before_admission 只执行适用分支
                if offset < 2:
                    # 为 scheduled_account_pool_export_filters_before_admission 准备 changes['target_pool_id'] 场景数据
                    changes["target_pool_id"] = target_pool_id
                # 等待 db.execute 完成 test_scheduled_account_pool_export_filters_before_admission 此阶段的边界操作
                await db.execute(update(UsageRecord).where(UsageRecord.id == 100000 + offset).values(**changes))
            # 显式证明整租户超过上限，防止实现退回先限流再过滤仍让测试通过。
            tenant_rows = await db.scalar(
                select(func.count())
                .select_from(UsageRecord)
                .where(
                    UsageRecord.enterprise_id == current.enterprise_id,
                    UsageRecord.accounted_at >= START,
                    UsageRecord.accounted_at < END,
                )
            )
            # 核对 tenant_rows 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
            assert tenant_rows is not None and tenant_rows > 2
            # 为 scheduled_account_pool_export_filters_before_admission 准备 statement_query 场景数据
            statement_query = select(UsageStatement).where(UsageStatement.scope_key == pool_key)
            # 核对 db.scalar、statement_query 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
            assert await db.scalar(statement_query) is None
            # 两条目标记录超过单行上限时，文件生成和报表冻结都必须尚未发生。
            if row_limit == 1:
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 scheduled_account_pool_export_filters_before_admission 通过
                with pytest.raises(ApiBoundaryError) as caught:
                    # 等待 background_runtime._write_export 完成 test_scheduled_account_pool_export_filters_before_admissio…
                    await background_runtime._write_export(db, schedule, END)
                # 核对 caught.value.code 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
                assert caught.value.code == "EXPORT_SMTP_REQUIRED"
                # 核对 db.new、list、tmp_path.iterdir 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
                assert not list(tmp_path.iterdir()) and not db.new
                # 核对 db.scalar、statement_query 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
                assert await db.scalar(statement_query) is None
                # 核对 db.scalar、select(…).select_from(…).where、UsageStatementLine.scop… 满足 scheduled_account_pool_export…
                assert (
                    await db.scalar(
                        select(func.count())
                        .select_from(UsageStatementLine)
                        .where(UsageStatementLine.scope_key == pool_key)
                    )
                    == 0
                )
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 目标池恰好达到上限仍应成功，只导出两条并冻结完整的相同合计。
                await background_runtime._write_export(db, schedule, END)
                # 保留 outputs 的实际执行结果，供 scheduled_account_pool_export_filters_before_admission 核对行为
                outputs = list(tmp_path.glob("*.json"))
                # 核对 len、outputs 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
                assert len(outputs) == 1
                # 恢复 rows 的结构化输入，后续逻辑只处理解析后的数据形状
                rows = json.loads(outputs[0].read_text(encoding="utf-8"))
                # 核对 len、rows 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
                assert len(rows) == 2
                # 核对 target_pool_id、row、rows 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
                assert {row["target_pool_id"] for row in rows} == {target_pool_id}
                # 核对 row、rows 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
                assert {row["requested_model_raw"] for row in rows} == {'模型,"复杂"\nname', "model-1"}
                # 为 scheduled_account_pool_export_filters_before_admission 准备 statement 场景数据
                statement = await db.scalar(statement_query)
                # 核对 statement 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
                assert statement is not None
                # 核对 statement.data_quality、statement.request_count 满足 scheduled_account_pool_export_filters_before_adm…
                assert statement.data_quality == "exact" and statement.request_count == 2
                # 核对 statement.input_tokens 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
                assert statement.input_tokens == 1
                # 核对 statement.quota_eq_amount、Decimal 满足 scheduled_account_pool_export_filters_before_admission 的预期契约
                assert statement.quota_eq_amount == Decimal("2.246913578024")
                # 核对 db.scalar、select(…).select_from(…).where、UsageStatementLine.stat… 满足 scheduled_account_pool_export…
                assert (
                    await db.scalar(
                        select(func.count())
                        .select_from(UsageStatementLine)
                        .where(UsageStatementLine.statement_id == statement.id)
                    )
                    == 2
                )
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 撤销本测试的 JSON 修改与冻结记录，归还连接且释放共享导出占位。
            await db.rollback()
    # 核对 bulk._active_exports、export_engine.pool.checkedout 满足 scheduled_account_pool_export_filters_before_admission 的…
    assert export_engine.pool.checkedout() == 0 and bulk._active_exports == 0


@pytest.mark.asyncio
async def test_over_threshold_exports_use_bound_address_and_recheck_permissions(export_engine, monkeypatch):
    """Exercise the actual SQL queue, Poller, ZIP and HTTP 202. SMTP is replaced by an in-memory collector."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from zipfile import ZipFile

    from app.domains import export_delivery as delivery

    assert bulk.DIRECT_DOWNLOAD_ROWS == 100_000
    sessions = async_sessionmaker(export_engine, expire_on_commit=False)
    monkeypatch.setattr(delivery, "async_session", sessions)
    monkeypatch.setattr(bulk, "DIRECT_DOWNLOAD_ROWS", 999)
    channel = SimpleNamespace(id=1, credential_id=4, public_config={"recipient": "other@example.invalid"})
    monkeypatch.setattr(delivery, "_channel", AsyncMock(return_value=channel))
    monkeypatch.setattr(delivery, "read_configuration_secret", AsyncMock(return_value="test-only"))
    deliveries = []

    async def smtp(config, payload, secret, *, attachment_path):
        assert config["recipient"] == "requester@example.invalid"
        reference = first.json()["data"]["job_id"]
        assert payload["job_id"] == reference
        assert attachment_path.name == f"usage-{reference}.zip"
        assert reference in config["subject"]
        with ZipFile(attachment_path) as archive:
            content = archive.read("usage.csv").decode()
        deliveries.append(list(csv.DictReader(StringIO(content))))

    monkeypatch.setattr(delivery, "deliver_smtp", smtp)
    async with sessions.begin() as db:
        user = await db.get(User, 101)
        original, was_active = user.email, user.is_active
        user.is_active = True
        user.email = "requester@example.invalid"

    async def database():
        async with sessions() as db:
            yield db

    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[api.get_db] = database
    app.dependency_overrides[api.get_current_user] = lambda: user
    params = {
        "start_at": START.replace(tzinfo=UTC).isoformat(),
        "end_at": (START.replace(tzinfo=UTC) + timedelta(seconds=1)).isoformat(),
    }
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            first = await client.get("/api/v1/usage/export", params=params)
            assert first.status_code == 202 and first.json()["data"]["delivery"] == "email"
            job_path = "/api/v1/export-jobs/" + first.json()["data"]["job_id"]
            assert (await client.get(job_path)).json()["data"]["status"] == "queued"
            outsider = await identity(export_engine, "employee", 103)
            app.dependency_overrides[api.get_current_user] = lambda: outsider
            assert (await client.get(job_path)).status_code == 404
            app.dependency_overrides[api.get_current_user] = lambda: user
            duplicate = await client.get("/api/v1/usage/export", params=params)
            assert duplicate.json() == first.json()
            assert await delivery.run_email_export_pass() == 1
            assert len(deliveries) == 1 and len(deliveries[0]) == 1000
            assert (await client.get(job_path)).json()["data"]["status"] == "accepted"
            assert await delivery.run_email_export_pass() == 0
            second = await client.get("/api/v1/usage/export", params=params)
            assert second.status_code == 202
            second_path = "/api/v1/export-jobs/" + second.json()["data"]["job_id"]
            async with sessions.begin() as db:
                await db.execute(update(User).where(User.id == 101).values(email="changed@example.invalid"))
            assert await delivery.run_email_export_pass() == 0
            assert len(deliveries) == 1
            assert (await client.get(second_path)).json()["data"]["status"] == "failed"
    finally:
        async with sessions.begin() as db:
            await db.execute(update(User).where(User.id == 101).values(email=original, is_active=was_active))


@pytest.mark.asyncio
async def test_exact_download_cutoff_and_zip_for_one_more_audit_record(export_engine, monkeypatch):
    """Use the production threshold and real rows. SMTP only collects bytes in memory."""
    from io import BytesIO
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from zipfile import ZipFile

    from app.domains import export_delivery as delivery
    from app.domains.platform.api import audit
    from app.domains.platform.models.audit_log import AuditLog

    assert bulk.DIRECT_DOWNLOAD_ROWS == 100000
    sessions = async_sessionmaker(export_engine, expire_on_commit=False)
    monkeypatch.setattr(delivery, "async_session", sessions)
    channel = SimpleNamespace(id=19, credential_id=123, public_config={"recipient": "noreply@example.invalid"})
    monkeypatch.setattr(delivery, "_channel", AsyncMock(return_value=channel))
    monkeypatch.setattr(delivery, "read_configuration_secret", AsyncMock(return_value="test-only"))
    received = []

    async def collect(config, payload, secret, *, attachment_path):
        assert config["recipient"] == "audit-export@example.invalid"
        received.append(attachment_path.read_bytes())

    monkeypatch.setattr(delivery, "deliver_smtp", collect)

    async def database():
        async with sessions() as db:
            yield db

    app = FastAPI()
    app.include_router(audit.router)
    app.dependency_overrides[audit.get_db] = database
    tag = "audit.export.cutoff"
    common = {
        "enterprise_id": 1,
        "action": tag,
        "resource_type": "quota",
        "user_id": 101,
        "is_privileged": False,
        "canonicalization_version": "audit-json-v1",
        "created_at": START,
    }
    async with sessions.begin() as db:
        user = await db.get(User, 101)
        original = (user.email, user.is_active)
        user.email, user.is_active = "audit-export@example.invalid", True
        for step in range(100):
            await db.execute(
                AuditLog.__table__.insert(), [dict(common, target_id=step * 1000 + n) for n in range(1000)]
            )
        await db.execute(AuditLog.__table__.insert(), [dict(common, is_privileged=True)])
    app.dependency_overrides[audit.get_current_user] = lambda: user
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            params = {"action": tag, "enterprise_id": 1, "is_privileged": False, "resource_type": "quota"}
            direct = await client.get("/api/v1/audit-logs/export", params=params)
            assert direct.status_code == 200 and direct.content.count(b"\n") == 100001
            async with sessions.begin() as db:
                await db.execute(AuditLog.__table__.insert(), dict(common, target_id=100000))
            queued = await client.get("/api/v1/audit-logs/export", params=params)
            assert queued.status_code == 202 and queued.json()["data"]["delivery"] == "email"
            assert "content-disposition" not in queued.headers and not received
            async with sessions.begin() as db:
                await db.execute(AuditLog.__table__.insert(), dict(common, target_id=100001))
            assert await delivery.run_email_export_pass() == 1
            with ZipFile(BytesIO(b"".join(received))) as archive:
                content = archive.read("audit-logs.csv").decode("utf-8-sig")
            ids = [int(row["target_id"]) for row in csv.DictReader(StringIO(content))]
            assert ids == list(range(100000, -1, -1))
    finally:
        async with sessions.begin() as db:
            await db.execute(delete(AuditLog).where(AuditLog.action == tag))
            await db.execute(update(User).where(User.id == 101).values(email=original[0], is_active=original[1]))
