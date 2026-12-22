"""Behavioral regression tests for shared bulk limits, cursors and file cleanup."""

# SQLite exercises actual SQL; network delivery is never invoked by these tests.
from __future__ import annotations

# 装配 asyncio 依赖，使 test_bulk_resources 使用标准接口完成其职责
import asyncio

# 装配 datetime 依赖，使 test_bulk_resources 使用标准接口完成其职责
from datetime import datetime

# 装配 gzip 依赖，使 test_bulk_resources 使用标准接口完成其职责
import gzip

# 装配 hashlib 依赖，使 test_bulk_resources 使用标准接口完成其职责
import hashlib

# 装配 io 依赖，使 test_bulk_resources 使用标准接口完成其职责
import io

# 装配 json 依赖，使 test_bulk_resources 使用标准接口完成其职责
import json

# 装配 load_workbook 依赖，使 test_bulk_resources 使用标准接口完成其职责
from openpyxl import load_workbook

# 装配 pytest 依赖，使 test_bulk_resources 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_bulk_resources 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import DateTime, Integer, String, Text, event, literal, select, union_all

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import bulk

# 复用真实实现 app.utils.bulk，避免在本模块复制其规则
from app.utils.bulk import bounded_query_rows, bounded_work, check_query_budget

# 复用真实实现 app.utils.file_io，避免在本模块复制其规则
from app.utils.file_io import atomic_text_output, file_sha256, read_bounded, read_file_bounded

# 复用真实实现 app.utils.record_export，避免在本模块复制其规则
from app.utils.record_export import RecordEncoder, record_file_writer


class Base(DeclarativeBase):
    """Keep test tables independent of the application's production schema."""


class Fact(Base):
    """Represent tied timestamps, tenant filters and wide payload fields."""

    # 为 bulk_resources 准备 __tablename__ 场景数据
    __tablename__ = "bulk_test_fact"
    # 为 bulk_resources 准备 id 场景数据
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 为 bulk_resources 准备 tenant 场景数据
    tenant: Mapped[int] = mapped_column(Integer)
    # 为 bulk_resources 准备 occurred 场景数据
    occurred: Mapped[datetime | None] = mapped_column(DateTime)
    # 为 bulk_resources 准备 label 场景数据
    label: Mapped[str] = mapped_column(String(100))
    # 为 bulk_resources 准备 payload 场景数据
    payload: Mapped[str] = mapped_column(Text)


@pytest_asyncio.fixture
async def database():
    """Create an isolated real SQL database and record emitted SELECT statements."""
    # 为 database 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 为 database 准备 statements 场景数据
    statements = []
    # 调用 event.listen 完成 database 此阶段的边界操作
    event.listen(engine.sync_engine, "before_cursor_execute", lambda _c, _u, sql, _p, _x, _m: statements.append(sql))
    # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
    async with engine.begin() as connection:
        # 等待 connection.run_sync 完成 database 此阶段的边界操作
        await connection.run_sync(Base.metadata.create_all)
        # 等待 connection.execute 完成 database 此阶段的边界操作
        await connection.execute(
            Fact.__table__.insert(),
            [
                {
                    "id": index,
                    "tenant": 7 if index < 8 else 8,
                    "occurred": None if index < 3 else datetime(2026, 9, 20),
                    "label": f"row-{index}",
                    "payload": "x" * 1000,
                }
                for index in range(1, 10)
            ],
        )
    # 将数据库操作限定在 async_sessionmaker(engine, expire_on_commit=False… 的生命周期内，由上下文完成退出处理
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        # 向调用方逐项交付 (session, statements)
        yield session, statements
    # 完成 engine.dispose 的资源收尾，避免 database 结束后继续占用该资源
    await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("descending", [False, True])
async def test_keyset_pages_preserve_ties_nulls_and_tenant_scope(database, monkeypatch, descending):
    """Every matching ID appears exactly once even at NULL and equal-time boundaries."""
    # 为 keyset_pages_preserve_ties_nulls_and_tenant_scope 准备 (session, statements) 场景数据
    session, statements = database
    # 为 keyset_pages_preserve_ties_nulls_and_tenant_scope 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "BULK_READ_BATCH_SIZE", 2)
    # 为 keyset_pages_preserve_ties_nulls_and_tenant_scope 准备 rows 场景数据
    rows = await bounded_query_rows(
        session,
        select(Fact).where(Fact.tenant == 7),
        keys=[Fact.occurred, Fact.id],
        max_rows=7,
        descending=descending,
    )
    # 核对 row.id、list、rows、descending、range 满足 keyset_pages_preserve_ties_nulls_and_tenant_scope 的预期契约
    assert [row.id for row in rows] == list(range(7, 0, -1) if descending else range(1, 8))
    # All result-bearing queries have explicit SQL limits.
    assert all("LIMIT" in sql for sql in statements if sql.lstrip().startswith("SELECT"))


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["rows", "bytes"])
async def test_admission_rejects_before_fetching_payload(database, monkeypatch, failure):
    """Count/size refusal executes only the SQL aggregate and never fetches wide JSON."""
    # 为 admission_rejects_before_fetching_payload 准备 (session, statements) 场景数据
    session, statements = database
    # 通过 statements.clear 维护 test_admission_rejects_before_fetching_payload 的阶段集合，使后续成员处理基于最新状态
    statements.clear()
    # 依据 failure 区分处理路径，保证 test_admission_rejects_before_fetching_payload 只执行适用分支
    if failure == "bytes":
        # 为 admission_rejects_before_fetching_payload 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(settings, "BULK_MAX_INPUT_BYTES", 100)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 admission_rejects_before_fetching_payload 通过
    with pytest.raises(ApiBoundaryError) as caught:
        # 等待 bounded_query_rows 完成 test_admission_rejects_before_fetching_payload 此阶段的边界操作
        await bounded_query_rows(
            session,
            select(Fact),
            keys=[Fact.id],
            max_rows=8 if failure == "rows" else 9,
        )
    # 核对 caught.value.status_code 满足 admission_rejects_before_fetching_payload 的预期契约
    assert caught.value.status_code == 413
    # 核对 len、statements、statements[索引].lower 满足 admission_rejects_before_fetching_payload 的预期契约
    assert len(statements) == 1 and "count(" in statements[0].lower()


@pytest.mark.asyncio
async def test_nested_queries_share_cumulative_input_budget(database, monkeypatch):
    """A caller cannot bypass the input limit by splitting its dataset across queries."""
    # 为 nested_queries_share_cumulative_input_budget 准备 (session, _) 场景数据
    session, _ = database
    # 为 nested_queries_share_cumulative_input_budget 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "BULK_MAX_INPUT_BYTES", 1700)
    # 把资源使用限定在 bulk.bulk_operation() 内，退出时交还上下文管理器收尾
    async with bulk.bulk_operation():
        # 等待 check_query_budget 完成 test_nested_queries_share_cumulative_input_budget 此阶段的边界操作
        await check_query_budget(session, select(Fact).where(Fact.id == 1), max_rows=1)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 nested_queries_share_cumulative_input_budget 通过
        with pytest.raises(ApiBoundaryError) as caught:
            # 等待 check_query_budget 完成 test_nested_queries_share_cumulative_input_budget 此阶段的边界操作
            await check_query_budget(session, select(Fact).where(Fact.id == 2), max_rows=1)
        # 核对 caught.value.code 满足 nested_queries_share_cumulative_input_budget 的预期契约
        assert caught.value.code == "BULK_INPUT_TOO_LARGE"
    # 核对 bulk._active_exports 满足 nested_queries_share_cumulative_input_budget 的预期契约
    assert bulk._active_exports == 0


@pytest.mark.asyncio
async def test_admission_shared_by_independent_jobs_and_nested_work(monkeypatch):
    """Mixed callers share slots while nested helpers cannot deadlock themselves."""
    # 为 admission_shared_by_independent_jobs_and_nested_work 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "BULK_MAX_CONCURRENT", 1)
    # 为 admission_shared_by_independent_jobs_and_nested_work 准备 (entered, release) 场景数据
    entered, release = asyncio.Event(), asyncio.Event()

    @bounded_work
    async def inner():
        """A nested helper reuses the current job's admission."""
        # 核对 bulk._active_exports 满足 inner 的预期契约
        assert bulk._active_exports == 1

    @bounded_work
    async def outer():
        """Hold admission while a separate caller attempts to enter."""
        # 等待 inner 完成 outer 此阶段的边界操作
        await inner()
        # 调用 entered.set 完成 outer 此阶段的边界操作
        entered.set()
        # 等待 release.wait 完成 outer 此阶段的边界操作
        await release.wait()

    # 为 admission_shared_by_independent_jobs_and_nested_work 准备 task 场景数据
    task = asyncio.create_task(outer())
    # 等待 entered.wait 完成 test_admission_shared_by_independent_jobs_and_nested_work 此阶段的边界操作
    await entered.wait()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 admission_shared_by_independent_jobs_and_nested_work 通过
        with pytest.raises(ApiBoundaryError) as caught:
            # 等待 inner 完成 test_admission_shared_by_independent_jobs_and_nested_work 此阶段的边界操作
            await inner()
        # 核对 caught.value.code 满足 admission_shared_by_independent_jobs_and_nested_work 的预期契约
        assert caught.value.code == "BULK_BUSY"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 release.set 完成 test_admission_shared_by_independent_jobs_and_nested_work 此阶段的边界操作
        release.set()
        # 求值 await task
        await task
    # 核对 bulk._active_exports 满足 admission_shared_by_independent_jobs_and_nested_work 的预期契约
    assert bulk._active_exports == 0


def test_file_digest_reads_and_decompression_are_bounded(tmp_path):
    """Hash in chunks and reject both oversized files and compressed expansion."""
    # 为 file_digest_reads_and_decompression_are_bounded 准备 path 场景数据
    path = tmp_path / "report.bin"
    # 为 file_digest_reads_and_decompression_are_bounded 准备 data 场景数据
    data = b"content" * 20000
    # 通过 path.write_bytes 交付 test_file_digest_reads_and_decompression_are_bounded 的输出，使调用方或后续步骤取得结果
    path.write_bytes(data)
    # 核对 file_sha256、path、hashlib.sha256(…).hexdigest、hashlib.sha256、data 满足 file_digest_reads_and_decompression_are_bo…
    assert file_sha256(path) == hashlib.sha256(data).hexdigest()
    # 核对 data、read_file_bounded、path、len 满足 file_digest_reads_and_decompression_are_bounded 的预期契约
    assert read_file_bounded(path, max_bytes=len(data)) == data
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 file_digest_reads_and_decompression_are_bounded 通过
    with pytest.raises(ApiBoundaryError):
        # 调用 read_file_bounded 完成 test_file_digest_reads_and_decompression_are_bounded 此阶段的边界操作
        read_file_bounded(path, max_bytes=len(data) - 1)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 file_digest_reads_and_decompression_are_bounded 通过
    with gzip.GzipFile(fileobj=io.BytesIO(gzip.compress(b"x" * 10000))) as handle, pytest.raises(ApiBoundaryError):
        # 调用 read_bounded 完成 test_file_digest_reads_and_decompression_are_bounded 此阶段的边界操作
        read_bounded(handle, max_bytes=100)


@pytest.mark.parametrize("format", ["csv", "json", "xlsx"])
def test_all_file_formats_round_trip_and_cleanup_on_failure(tmp_path, monkeypatch, format):
    """Every writer preserves values and removes failed temporary files."""
    # 为 all_file_formats_round_trip_and_cleanup_on_failure 准备 path 场景数据
    path = tmp_path / f"export.{format}"
    # 为 all_file_formats_round_trip_and_cleanup_on_failure 准备 fields 场景数据
    fields = ["name", "amount"]
    # 为 all_file_formats_round_trip_and_cleanup_on_failure 准备 rows 场景数据
    rows = [{"name": '中文,"quote"\nnext', "amount": "1.123456789012"}]
    # 把资源使用限定在 record_file_writer(path, fields, format=format) 内，退出时交还上下文管理器收尾
    with record_file_writer(path, fields, format=format) as append:
        # 调用 append 完成 test_all_file_formats_round_trip_and_cleanup_on_failure 此阶段的边界操作
        append(rows)
    # 依据 format 区分处理路径，保证 test_all_file_formats_round_trip_and_cleanup_on_failure 只执行适用分支
    if format == "json":
        # 核对 rows、json.loads、path.read_text 满足 all_file_formats_round_trip_and_cleanup_on_failure 的预期契约
        assert json.loads(path.read_text(encoding="utf-8")) == rows
    # 依据 format 区分处理路径，保证 test_all_file_formats_round_trip_and_cleanup_on_failure 只执行适用分支
    elif format == "xlsx":
        # 把资源使用限定在 path.open('rb') 内，退出时交还上下文管理器收尾
        with path.open("rb") as handle:
            # 为 all_file_formats_round_trip_and_cleanup_on_failure 准备 workbook 场景数据
            workbook = load_workbook(handle, read_only=True)
            # 核对 tuple、list、workbook.active.values、rows[索引].values、rows 满足 all_file_formats_round_trip_and_cleanup_on_f…
            assert list(workbook.active.values)[1] == tuple(rows[0].values())
            # 完成 workbook.close 的资源收尾，避免 test_all_file_formats_round_trip_and_cleanup_on_failure 结束后继续占用该资源
            workbook.close()
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 装配 csv 依赖，使 test_all_file_formats_round_trip_and_cleanup_on_failure 使用标准接口完成其职责
        import csv

        # 把资源使用限定在 path.open(encoding='utf-8-sig', newline='') 内，退出时交还上下文管理器收尾
        with path.open(encoding="utf-8-sig", newline="") as handle:
            # 核对 rows、list、csv.DictReader、handle 满足 all_file_formats_round_trip_and_cleanup_on_failure 的预期契约
            assert list(csv.DictReader(handle)) == rows
    # 保存 previous 的本次读取快照，后续校验以同一份输入为准
    previous = path.read_bytes()
    # An input failure cannot replace a prior valid report or leave hidden temporary files.
    with (
        pytest.raises(RuntimeError, match="interrupted"),
        record_file_writer(path, fields, format=format) as append,
    ):
        # 调用 append 完成 test_all_file_formats_round_trip_and_cleanup_on_failure 此阶段的边界操作
        append(rows)
        # 终止 test_all_file_formats_round_trip_and_cleanup_on_failure 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("interrupted")
    # 核对 previous、path.read_bytes 满足 all_file_formats_round_trip_and_cleanup_on_failure 的预期契约
    assert path.read_bytes() == previous
    # 核对 sorted、path.name、item.name、tmp_path.iterdir 满足 all_file_formats_round_trip_and_cleanup_on_failure 的预期契约
    assert sorted(item.name for item in tmp_path.iterdir()) == [path.name]


def test_atomic_text_rejects_before_publishing_overlarge_output(tmp_path, monkeypatch):
    """The destination is absent when the configured output limit is exceeded."""
    # 为 atomic_text_rejects_before_publishing_overlarge_output 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "EXPORT_MAX_FILE_BYTES", 10)
    # 为 atomic_text_rejects_before_publishing_overlarge_output 准备 path 场景数据
    path = tmp_path / "report.csv"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 atomic_text_rejects_before_publishing_overlarge_output 通过
    with pytest.raises(ApiBoundaryError), atomic_text_output(path) as handle:
        # 通过 handle.write 交付 test_atomic_text_rejects_before_publishing_overlarge_output 的输出，使调用方或后续步骤取得结果
        handle.write("a" * 11)
    # 核对 list、tmp_path.iterdir 满足 atomic_text_rejects_before_publishing_overlarge_output 的预期契约
    assert not list(tmp_path.iterdir())


def test_json_encoder_emits_valid_empty_and_multi_page_documents():
    """Separators and the terminal bracket span pages without a complete list buffer."""
    # 为 json_encoder_emits_valid_empty_and_multi_page_documents 准备 encoder 场景数据
    encoder = RecordEncoder([], format="json")
    # 为 json_encoder_emits_valid_empty_and_multi_page_documents 准备 body 场景数据
    body = (
        encoder.header() + encoder.page([{"id": 1}]) + encoder.page([]) + encoder.page([{"id": 2}]) + encoder.footer()
    )
    # 核对 json.loads、body 满足 json_encoder_emits_valid_empty_and_multi_page_documents 的预期契约
    assert json.loads(body) == [{"id": 1}, {"id": 2}]
    # 为 json_encoder_emits_valid_empty_and_multi_page_documents 准备 empty 场景数据
    empty = RecordEncoder([], format="json")
    # 核对 json.loads、empty.header、empty.footer 满足 json_encoder_emits_valid_empty_and_multi_page_documents 的预期契约
    assert json.loads(empty.header() + empty.footer()) == []


@pytest.mark.asyncio
async def test_mapping_cursor_handles_boolean_tier_with_duplicate_ids(database, monkeypatch):
    """A hot/archive-style union retains both boolean tiers at every page boundary."""
    # 为 mapping_cursor_handles_boolean_tier_with_duplicate_ids 准备 (session, _) 场景数据
    session, _ = database
    # 为 mapping_cursor_handles_boolean_tier_with_duplicate_ids 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "BULK_READ_BATCH_SIZE", 3)
    # 为 mapping_cursor_handles_boolean_tier_with_duplicate_ids 准备 source 场景数据
    source = union_all(
        select(Fact.id, literal(False).label("archived")),
        select(Fact.id, literal(True).label("archived")),
    ).subquery()
    # 为 mapping_cursor_handles_boolean_tier_with_duplicate_ids 准备 statement 场景数据
    statement = select(source)
    # 为 mapping_cursor_handles_boolean_tier_with_duplicate_ids 准备 total 场景数据
    total = await check_query_budget(session, statement, max_rows=18)
    # 为 mapping_cursor_handles_boolean_tier_with_duplicate_ids 准备 rows 场景数据
    rows = []
    # 逐轮处理 bulk.query_pages、session、statement、total、source.c.id，使 test_mapping_cursor_handles_boolean_tier_with_duplica…
    async for page in bulk.query_pages(
        session,
        statement,
        keys=[source.c.id, source.c.archived],
        total=total,
        descending=True,
        mappings=True,
    ):
        # 通过 rows.extend 维护 test_mapping_cursor_handles_boolean_tier_with_duplicate_ids 的阶段集合，使后续成员处理基于最新状态
        rows.extend((row["id"], row["archived"]) for row in page)
    # 核对 rows、identity、tier、range 满足 mapping_cursor_handles_boolean_tier_with_duplicate_ids 的预期契约
    assert rows == [(identity, tier) for identity in range(9, 0, -1) for tier in (True, False)]


def test_formula_like_text_stays_literal_and_signed_amounts_survive(tmp_path):
    import csv
    from io import StringIO
    import json

    from openpyxl import load_workbook

    from app.utils.record_export import RecordEncoder, write_record_file

    row = {"name": "=1+1", "note": " \t@SUM(2)", "amount": "-0.123456789012"}
    encoder = RecordEncoder(list(row))
    parsed = next(csv.DictReader(StringIO((encoder.header() + encoder.page([row])).decode())))
    assert parsed == {"name": "'=1+1", "note": "' \t@SUM(2)", "amount": row["amount"]}
    encoder = RecordEncoder(list(row), format="json")
    assert json.loads(encoder.header() + encoder.page([row]) + encoder.footer()) == [row]
    destination = tmp_path / "safe.xlsx"
    write_record_file(destination, [row], list(row), format="xlsx")
    workbook = load_workbook(destination, read_only=True)
    try:
        cell = workbook.active["A2"]
        assert cell.data_type == "s" and cell.value == row["name"]
    finally:
        workbook.close()


@pytest.mark.asyncio
async def test_mail_parts_can_be_rejoined_and_each_one_rechecks_permissions(tmp_path, monkeypatch):
    import hashlib
    from io import BytesIO
    from unittest.mock import AsyncMock
    from zipfile import ZipFile

    from app.domains import export_delivery as delivery

    monkeypatch.setattr(delivery.settings, "EXPORT_MAX_ATTACHMENT_BYTES", 192)
    source = b"".join(hashlib.sha256(str(i).encode()).digest() for i in range(41))

    async def blocks():
        yield source[:221]
        yield source[221:]

    sent = []
    verify = AsyncMock()

    async def collect(config, metadata, password, *, attachment_path):
        assert attachment_path.name == f"data.zip.{len(sent) + 1:03d}"
        assert metadata["part"] == len(sent) + 1 and verify.await_count == metadata["part"]
        assert attachment_path.stat().st_size <= 192
        sent.append((metadata, attachment_path.read_bytes()))

    monkeypatch.setattr(delivery, "deliver_smtp", collect)
    await delivery.send_archive(tmp_path, "data.csv", blocks(), {}, "test-only", {}, verify=verify)
    assert len(sent) > 1 and len(sent) == sent[0][0]["parts"]
    archive = b"".join(chunk for _, chunk in sent)
    assert hashlib.sha256(archive).hexdigest() == sent[0][0]["file_sha256"]
    with ZipFile(BytesIO(archive)) as opened:
        assert opened.read("data.csv") == source


@pytest.mark.parametrize("format_name", ["json", "csv", "xlsx"])
def test_scheduled_zip_is_complete_bounded_and_tenant_specific(tmp_path, monkeypatch, format_name):
    import csv
    from zipfile import ZipFile

    from app.utils.record_export import archived_record_writer, schedule_stem

    now = datetime(2026, 4, 8)
    stem = schedule_stem(20, 7, now)
    assert stem != schedule_stem(21, 7, now) and stem != schedule_stem(20, 8, now)
    output = tmp_path / f"{stem}.zip"
    rows = [{"row_no": i, "example": "额度" * 110} for i in range(100)]
    monkeypatch.setattr(settings, "EXPORT_MAX_FILE_BYTES", 32 * 1024)
    assert len(json.dumps(rows).encode()) > settings.EXPORT_MAX_FILE_BYTES
    with archived_record_writer(output, ("row_no", "example"), format=format_name) as append:
        append(rows[:50])
        append(rows[50:])
    assert output.stat().st_size < settings.EXPORT_MAX_FILE_BYTES
    with ZipFile(output) as bundle:
        members = bundle.namelist()
        assert all(name.endswith("." + format_name) for name in members)
        if format_name == "xlsx":
            assert len(members) > 1
            result = []
            for name in members:
                workbook = load_workbook(io.BytesIO(bundle.read(name)), read_only=True)
                try:
                    data = workbook.active.values
                    names = next(data)
                    result.extend(dict(zip(names, values, strict=True)) for values in data)
                finally:
                    workbook.close()
        else:
            [name] = members
            data = bundle.read(name).decode("utf-8-sig")
            if format_name == "csv":
                result = [dict(row, row_no=int(row["row_no"])) for row in csv.DictReader(io.StringIO(data))]
            else:
                result = json.loads(data)
        assert result == rows
    before = output.read_bytes()
    with (
        pytest.raises(RuntimeError, match="generation failed"),
        archived_record_writer(output, ("row_no", "example"), format=format_name) as append,
    ):
        append(rows)
        raise RuntimeError("generation failed")
    assert output.read_bytes() == before and list(tmp_path.iterdir()) == [output]
