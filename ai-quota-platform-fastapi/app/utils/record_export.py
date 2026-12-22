"""Incremental CSV/JSON encoding and bounded CSV/JSON/XLSX report writers."""

# Every format consumes records in order without building an entire rendered document.
from __future__ import annotations

# 装配 Callable, Iterable, Iterator, Sequence 依赖，使 record_export 使用标准接口完成其职责
from collections.abc import Callable, Iterable, Iterator, Sequence

# 装配 contextmanager 依赖，使 record_export 使用标准接口完成其职责
from contextlib import ExitStack, contextmanager

# 装配 csv 依赖，使 record_export 使用标准接口完成其职责
import csv
from datetime import datetime

# 装配 StringIO 依赖，使 record_export 使用标准接口完成其职责
from io import StringIO

# 装配 json 依赖，使 record_export 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 record_export 使用标准接口完成其职责
from pathlib import Path
import re

# 装配 Any 依赖，使 record_export 使用标准接口完成其职责
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用共享边界 app.utils.file_io，避免在本模块复制其规则
from app.utils.file_io import atomic_output, atomic_text_output


_DECIMAL = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


def schedule_stem(enterprise_id: int | None, schedule_id: int, now: datetime) -> str:
    """Identifiers are server-owned. A schedule code is only unique inside a tenant."""
    scope = "platform" if enterprise_id is None else f"enterprise-{int(enterprise_id)}"
    return f"{scope}-schedule-{int(schedule_id)}-{now:%Y%m%dT%H%M%SZ}"


def spreadsheet_cell(value: Any) -> Any:
    """Treat imported text as literal data in spreadsheets while retaining signed numeric costs."""
    if not isinstance(value, str):
        return value
    stripped = value.lstrip(" \t\r\n\v\f\ufeff")
    if stripped.startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")) and not _DECIMAL.fullmatch(stripped):
        return "'" + value
    return value


def spreadsheet_row(row: dict[str, Any]) -> dict[str, Any]:
    return {name: spreadsheet_cell(value) for name, value in row.items()}


class RecordEncoder:
    """Encode headers and one page at a time for either HTTP or file output."""

    def __init__(self, fields: Sequence[str], *, format: str = "csv", bom: bool = False) -> None:
        """Remember only field order and whether a JSON separator is needed."""
        # 为 __init__ 固定 (self.fields, self.format, self.bom) 的成员与顺序，后续处理以此集合为边界
        self.fields, self.format, self.bom = fields, format, bom
        # 保存 self.first_record 的阶段状态，供 __init__ 后续判断与输出复用
        self.first_record = True

    def header(self) -> bytes:
        """Emit one array opener or CSV header, optionally with UTF-8 BOM."""
        # 根据 self.format 识别可提前完成的路径，避免继续执行后续步骤
        if self.format == "json":
            # 将 此分支约定的值 交还调用方，作为 header 的处理结果
            return b"["
        # 把资源使用限定在 StringIO(newline='') 内，退出时交还上下文管理器收尾
        with StringIO(newline="") as buffer:
            # 调用 csv.DictWriter(…).writeheader 完成 header 此阶段的边界操作
            csv.DictWriter(buffer, fieldnames=self.fields).writeheader()
            # 将 buffer.getvalue(…).encode、self.bom、buffer.getvalue 交还调用方，作为 header 的处理结果
            return buffer.getvalue().encode("utf-8-sig" if self.bom else "utf-8")

    def page(self, rows: Iterable[dict[str, Any]]) -> bytes:
        """Encode a checked page while preserving CSV escaping and JSON scalar types."""
        # 把资源使用限定在 StringIO(newline='') 内，退出时交还上下文管理器收尾
        with StringIO(newline="") as buffer:
            # 依据 self.format 区分处理路径，保证 page 只执行适用分支
            if self.format == "json":
                # 逐轮处理 rows，使 page 按声明的范围推进
                for row in rows:
                    # 依据 self.first_record 区分处理路径，保证 page 只执行适用分支
                    if not self.first_record:
                        # 通过 buffer.write 交付 page 的输出，使调用方或后续步骤取得结果
                        buffer.write(",")
                    # 通过 json.dump 交付 page 的输出，使调用方或后续步骤取得结果
                    json.dump(row, buffer, ensure_ascii=False, default=str)
                    # 保存 self.first_record 的阶段状态，供 page 后续判断与输出复用
                    self.first_record = False
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 调用 csv.DictWriter(…).writerows 完成 page 此阶段的边界操作
                csv.DictWriter(buffer, fieldnames=self.fields, extrasaction="ignore").writerows(
                    spreadsheet_row(row) for row in rows
                )
            # 将 buffer.getvalue(…).encode、buffer.getvalue 交还调用方，作为 page 的处理结果
            return buffer.getvalue().encode("utf-8")

    def footer(self) -> bytes:
        """Close the JSON array only after all pages have completed."""
        # 将 self.format 交还调用方，作为 footer 的处理结果
        return b"]" if self.format == "json" else b""


@contextmanager
def record_file_writer(
    path: Path,
    fields: Sequence[str],
    *,
    format: str,
) -> Iterator[Callable[[Iterable[dict[str, Any]]], None]]:
    """Accept record pages and atomically publish a bounded CSV/JSON/XLSX."""
    # 依据 format 区分处理路径，保证 record_file_writer 只执行适用分支
    if format == "xlsx":
        # Write-only worksheets store XML on disk rather than retaining cell objects.
        from openpyxl import Workbook
        from openpyxl.cell import WriteOnlyCell

        # 经 Workbook 取得 workbook，供 record_file_writer 后续步骤使用
        workbook = Workbook(write_only=True)
        # 经 workbook.create_sheet 取得 sheet，供 record_file_writer 后续步骤使用
        sheet = workbook.create_sheet()
        # 把资源使用限定在 atomic_output(path) 内，退出时交还上下文管理器收尾
        with atomic_output(path) as temporary:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 通过 sheet.append 维护 record_file_writer 的阶段集合，使后续成员处理基于最新状态
                sheet.append(list(fields))
                # 保存 raw_bytes 的阶段状态，供 record_file_writer 后续判断与输出复用
                raw_bytes = 0

                def append_xlsx(rows: Iterable[dict[str, Any]]) -> None:
                    """Append one page while bounding uncompressed worksheet input."""
                    # 复用并允许修改外层函数的状态 raw_bytes
                    nonlocal raw_bytes
                    # 逐轮处理 rows，使 append_xlsx 按声明的范围推进
                    for row in rows:
                        # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
                        values = [row.get(field) for field in fields]
                        # 推进 raw_bytes 的累计状态，让后续判定包含本轮处理结果
                        raw_bytes += sum(len(str(value).encode("utf-8")) for value in values)
                        # 用 raw_bytes、settings.EXPORT_MAX_FILE_BYTES 守住此处前置约束，不满足合法路径时立即拒绝继续
                        if raw_bytes > settings.EXPORT_MAX_FILE_BYTES:
                            # 终止 append_xlsx 此条失败路径，将异常交给调用方决定后续处理
                            raise ApiBoundaryError("BULK_FILE_TOO_LARGE", status_code=413)
                        # 通过 sheet.append 维护 append_xlsx 的阶段集合，使后续成员处理基于最新状态
                        for i, value in enumerate(values):
                            if isinstance(value, str) and value.startswith("="):
                                literal = WriteOnlyCell(sheet, value=value)
                                literal.data_type = "s"
                                values[i] = literal
                        sheet.append(values)

                # 向调用方逐项交付 append_xlsx
                yield append_xlsx
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # Finish failed temporaries too, releasing openpyxl's worksheet temp files.
                workbook.save(temporary)
                # 完成 workbook.close 的资源收尾，避免 record_file_writer 结束后继续占用该资源
                workbook.close()
        # 在 record_file_writer 此路径结束处理，避免落入后续不适用的操作
        return
    # 把资源使用限定在 atomic_text_output(path, bom=format != 'json') 内，退出时交还上下文管理器收尾
    with atomic_text_output(path, bom=format != "json") as handle:
        # 经 RecordEncoder 取得 encoder，供 record_file_writer 后续步骤使用
        encoder = RecordEncoder(fields, format=format)
        # 通过 handle.write 交付 record_file_writer 的输出，使调用方或后续步骤取得结果
        handle.write(encoder.header().decode("utf-8"))

        def append_text(rows: Iterable[dict[str, Any]]) -> None:
            """Encode only one supplied page before checking the output byte limit."""
            # 通过 handle.write 交付 append_text 的输出，使调用方或后续步骤取得结果
            handle.write(encoder.page(rows).decode("utf-8"))

        # 向调用方逐项交付 append_text
        yield append_text
        # 通过 handle.write 交付 record_file_writer 的输出，使调用方或后续步骤取得结果
        handle.write(encoder.footer().decode("utf-8"))


def write_record_file(path: Path, rows: Iterable[dict[str, Any]], fields: Sequence[str], *, format: str) -> None:
    """Write an iterable through the same page writer used by asynchronous jobs."""
    # 把资源使用限定在 record_file_writer(path, fields, format=format) 内，退出时交还上下文管理器收尾
    with record_file_writer(path, fields, format=format) as append:
        # 逐轮处理 rows，使 write_record_file 按声明的范围推进
        for row in rows:
            # 调用 append 完成 write_record_file 此阶段的边界操作
            append([row])


@contextmanager
def archived_record_writer(
    path: Path,
    fields: Sequence[str],
    *,
    format: str,
) -> Iterator[Callable[[Iterable[dict[str, Any]]], None]]:
    """Stream scheduled exports directly into one size-checked, atomically published ZIP."""
    with (
        atomic_output(path) as temporary,
        ZipFile(temporary, "w", compression=ZIP_DEFLATED, compresslevel=5) as archive,
    ):

        def check_size() -> None:
            if temporary.stat().st_size > settings.EXPORT_MAX_FILE_BYTES:
                raise ApiBoundaryError("BULK_FILE_TOO_LARGE", status_code=413)

        if format == "xlsx":
            # A workbook is already compressed. Rotate before Excel's sheet or our raw input limit.
            with TemporaryDirectory(dir=path.parent) as root, ExitStack() as stack:
                part = count = size = 0
                workbook = Path(root) / "export.xlsx"
                writer = None

                def finish_part() -> None:
                    stack.close()
                    archive.write(workbook, f"{path.stem}-{part:03d}.xlsx", compress_type=ZIP_STORED)
                    check_size()

                def append_workbooks(rows: Iterable[dict[str, Any]]) -> None:
                    nonlocal writer, part, count, size
                    for row in rows:
                        length = sum(len(str(row.get(field)).encode("utf-8")) for field in fields)
                        if writer is None or count >= 1_048_575 or size + length > settings.EXPORT_MAX_FILE_BYTES:
                            if writer is not None:
                                finish_part()
                            part += 1
                            count = size = 0
                            writer = stack.enter_context(record_file_writer(workbook, fields, format="xlsx"))
                        writer((row,))
                        count += 1
                        size += length

                yield append_workbooks
                if writer is not None:
                    finish_part()
            return
        if format not in {"csv", "json"}:
            raise ValueError("invalid_archive_format")
        encoder = RecordEncoder(fields, format=format, bom=format == "csv")
        with archive.open(f"{path.stem}.{format}", "w", force_zip64=True) as handle:
            handle.write(encoder.header())

            def append(rows: Iterable[dict[str, Any]]) -> None:
                handle.write(encoder.page(rows))
                check_size()

            yield append
            handle.write(encoder.footer())
