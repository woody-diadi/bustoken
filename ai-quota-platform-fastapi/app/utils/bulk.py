"""Shared admission, bounded queries and response lifetimes for bulk work."""

# Keep read limits independent of domain filters and preserve tenant guards.
from __future__ import annotations

# 装配 AsyncGenerator, Awaitable, Callable, Sequence 依赖，使 bulk 使用标准接口完成其职责
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence

# 装配 aclosing, asynccontextmanager 依赖，使 bulk 使用标准接口完成其职责
from contextlib import aclosing, asynccontextmanager

# 装配 ContextVar 依赖，使 bulk 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 dataclass 依赖，使 bulk 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 wraps 依赖，使 bulk 使用标准接口完成其职责
from functools import wraps

# 装配 logging 依赖，使 bulk 使用标准接口完成其职责
import logging

# 装配 Lock 依赖，使 bulk 使用标准接口完成其职责
from threading import Lock

# 装配 Any 依赖，使 bulk 使用标准接口完成其职责
from typing import Any

# 装配 anyio 依赖，使 bulk 使用标准接口完成其职责
import anyio

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse, StreamingResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Integer, Select, String, and_, cast, func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

# 装配 BackgroundTask 依赖，使 bulk 使用标准接口完成其职责
from starlette.background import BackgroundTask

# 装配 Receive, Scope, Send 依赖，使 bulk 使用标准接口完成其职责
from starlette.types import Receive, Scope, Send

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import EnterpriseAwareAsyncSession, apply_enterprise_filter

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError, error_response


# One budget covers nested helpers; independent requests/jobs share process admission.
# One product rule across application exports. Per-file and per-page safety limits remain independent.
DIRECT_DOWNLOAD_ROWS = 100_000


class EmailExportQueued(Exception):
    """Raised only after the durable delivery intent has committed, before any file headers."""

    def __init__(self, job_id: str) -> None:
        self.job_id = job_id


def email_export_response(job_id: str) -> JSONResponse:
    """Distinct from a JSON file so the UI never downloads the acceptance notice."""
    return JSONResponse(
        {"code": 202, "data": {"delivery": "email", "job_id": job_id}},
        status_code=202,
        headers={"Cache-Control": "no-store"},
    )


_lock = Lock()
# 保存 _active_exports 的阶段状态，供 bulk 后续判断与输出复用
_active_exports = 0
# 经 ContextVar 取得 _current_budget，供 bulk 后续步骤使用
_current_budget: ContextVar[ReadBudget | None] = ContextVar("bulk_read_budget", default=None)
# 经 logging.getLogger 取得 _logger，供 bulk 后续步骤使用
_logger = logging.getLogger(__name__)


@dataclass
class ReadBudget:
    """Bound retained input across every query in one logical operation."""

    # Payload bytes are a separate limit from rows; neither is an RSS promise.
    payload_bytes: int = 0

    def charge(self, size: int) -> None:
        """Reject cumulative input before decoding large ORM/JSON result sets."""
        # Charge conservatively across nested calls instead of resetting for every query.
        self.payload_bytes += size
        # 用 self.payload_bytes、settings.BULK_MAX_INPUT_BYTES 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.payload_bytes > settings.BULK_MAX_INPUT_BYTES:
            # 终止 charge 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("BULK_INPUT_TOO_LARGE", status_code=413)


def input_budget() -> ReadBudget:
    """Return the operation meter, or a local meter for standalone helpers."""
    # Callers spanning multiple queries retain this object to share cumulative limits.
    return _current_budget.get() or ReadBudget()


@asynccontextmanager
async def bulk_operation() -> AsyncGenerator[None, None]:
    """Acquire without waiting and enforce a deadline across nested bulk calls."""
    # Helpers called within an existing operation reuse its slot and deadline.
    if _current_budget.get() is not None:
        # 向调用方逐项交付 空值
        yield
        # 在 bulk_operation 此路径结束处理，避免落入后续不适用的操作
        return
    # 明确修改模块级状态 _active_exports
    global _active_exports
    # 在 _lock 的协调范围内处理共享状态，避免未受控的并发交错
    with _lock:
        # 用 _active_exports、settings.BULK_MAX_CONCURRENT 守住此处前置约束，不满足合法路径时立即拒绝继续
        if _active_exports >= settings.BULK_MAX_CONCURRENT:
            # 终止 bulk_operation 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("BULK_BUSY", status_code=429)
        # 推进 _active_exports 的累计状态，让后续判定包含本轮处理结果
        _active_exports += 1
    # 经 _current_budget.set 取得 token，供 bulk_operation 后续步骤使用
    token = _current_budget.set(ReadBudget())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Cancellation interrupts DB work and blocked HTTP sends.
        try:
            # 把资源使用限定在 anyio.fail_after(settings.BULK_TIMEOUT_SECONDS) 内，退出时交还上下文管理器收尾
            with anyio.fail_after(settings.BULK_TIMEOUT_SECONDS):
                # 向调用方逐项交付 空值
                yield
        # 捕获此处列出的异常，按该分支的规则处理失败
        except TimeoutError as exc:
            # 终止 bulk_operation 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("BULK_TIMEOUT", status_code=504) from exc
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Always return admission, including cancellation during preflight.
        _current_budget.reset(token)
        # 在 _lock 的协调范围内处理共享状态，避免未受控的并发交错
        with _lock:
            # 推进 _active_exports 的累计状态，让后续判定包含本轮处理结果
            _active_exports -= 1


def bounded_work[**P, T](function: Callable[P, Awaitable[T]]) -> Callable[P, Awaitable[T]]:
    """Apply the shared operation budget to an async service entry point."""

    # wraps retains the signature used by dependency inspection and tests.
    @wraps(function)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
        """Run the complete service operation under shared admission."""
        # 把资源使用限定在 bulk_operation() 内，退出时交还上下文管理器收尾
        async with bulk_operation():
            # 将 function、args、kwargs 交还调用方，作为 wrapped 的处理结果
            return await function(*args, **kwargs)

    # 将 wrapped 交还调用方，作为 bounded_work 的处理结果
    return wrapped


@asynccontextmanager
async def read_snapshot(bind: AsyncEngine | AsyncConnection) -> AsyncGenerator[AsyncSession, None]:
    """Own a repeatable-read session through response completion/disconnection."""
    # Request dependency sessions can close before a streaming response is consumed.
    session = EnterpriseAwareAsyncSession(bind=bind, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保存 options 的阶段状态，供 read_snapshot 后续判断与输出复用
        options = {"isolation_level": "REPEATABLE READ"} if bind.dialect.name == "mysql" else {}
        # 等待 session.connection 完成 read_snapshot 此阶段的边界操作
        await session.connection(execution_options=options)
        # 向调用方逐项交付 session
        yield session
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Rollback/close must survive cancellation so pooled connections are returned.
        with anyio.CancelScope(shield=True):
            # 完成 session.close 的资源收尾，避免 read_snapshot 结束后继续占用该资源
            await session.close()


async def check_query_budget(
    session: AsyncSession,
    statement: Select,
    *,
    max_rows: int,
    columns: Sequence[Any] | None = None,
    error_code: str = "BULK_TOO_MANY_ROWS",
    budget: ReadBudget | None = None,
) -> int:
    """Count at most limit+1 rows and measure payload in SQL before fetching it."""
    # Apply the ORM tenant guard before replacing entity selection with an aggregate.
    guarded = apply_enterprise_filter(statement).order_by(None)
    # 保存 selected 的阶段状态，供 check_query_budget 后续判断与输出复用
    selected = list(columns) if columns is not None else list(statement.selected_columns)
    # 经 guarded.with_only_columns(…).limit(…).subquery 取得 candidates，供 check_query_budget 后续步骤使用
    candidates = guarded.with_only_columns(*selected, maintain_column_froms=True).limit(max_rows + 1).subquery()
    # Measuring values inside SQL avoids materializing wide JSON merely to reject it.
    size = sum((func.coalesce(func.length(cast(column, String)), 0) for column in candidates.c), 0)
    # 经 Await.one 取得 result，供 check_query_budget 后续步骤使用
    result = (
        await session.execute(select(func.count(), func.coalesce(func.sum(size), 0)).select_from(candidates))
    ).one()
    # 为 check_query_budget 固定 (total, payload_bytes) 的成员与顺序，后续处理以此集合为边界
    total, payload_bytes = int(result[0]), int(result[1])
    # 用 total、max_rows 守住此处前置约束，不满足合法路径时立即拒绝继续
    if total > max_rows:
        # 终止 check_query_budget 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError(error_code, status_code=413)
    # Account for per-row scalar metadata as well as serialized input bytes.
    meter = budget or _current_budget.get() or ReadBudget()
    # 调用 meter.charge 完成 check_query_budget 此阶段的边界操作
    meter.charge(payload_bytes + total * 128)
    # 将 total 交还调用方，作为 check_query_budget 的处理结果
    return total


async def query_pages(
    session: AsyncSession,
    statement: Select,
    *,
    keys: Sequence[Any],
    total: int,
    descending: bool = False,
    mappings: bool = False,
) -> AsyncGenerator[list[Any], None]:
    """Read a checked query with a unique lexicographic cursor and a fixed page size."""
    # Callers must include a unique tie-breaker (e.g. timestamp/id/archive tier).
    cursor: tuple[Any, ...] | None = None
    # 保存 emitted 的阶段状态，供 query_pages 后续判断与输出复用
    emitted = 0
    # 逐轮处理 emitted、total，使 query_pages 按声明的范围推进
    while emitted < total:
        # 经 statement.order_by 取得 page，供 query_pages 后续步骤使用
        page = statement.order_by(None)
        # 依据 cursor 区分处理路径，保证 query_pages 只执行适用分支
        if cursor is not None:
            # 为 query_pages 固定 comparisons 的成员与顺序，后续处理以此集合为边界
            comparisons = []
            # 逐轮处理 enumerate、keys，使 query_pages 按声明的范围推进
            for index, column in enumerate(keys):
                # 保存 value 的阶段状态，供 query_pages 后续判断与输出复用
                value = cursor[index]
                # SQL NULL sorts first ascending and last descending on supported databases.
                if value is None:
                    # 保存 advance 的阶段状态，供 query_pages 后续判断与输出复用
                    advance = column.is_not(None) if not descending else column.is_(None) & False
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # SQLAlchemy forbids ordering Python booleans directly; compare their numeric ordering.
                    ordered = cast(column, Integer) if isinstance(value, bool) else column
                    # 保存 ordered_value 的阶段状态，供 query_pages 后续判断与输出复用
                    ordered_value = int(value) if isinstance(value, bool) else value
                    # 保存 advance 的阶段状态，供 query_pages 后续判断与输出复用
                    advance = or_(ordered < ordered_value, column.is_(None)) if descending else ordered > ordered_value
                # 按此处筛选与映射规则准备 equals，限定后续处理的数据范围
                equals = [
                    key.is_(None) if previous is None else key == previous
                    for key, previous in zip(keys[:index], cursor[:index], strict=True)
                ]
                # 通过 comparisons.append 维护 query_pages 的阶段集合，使后续成员处理基于最新状态
                comparisons.append(and_(*equals, advance))
            # 经 page.where 取得 page，供 query_pages 后续步骤使用
            page = page.where(or_(*comparisons))
        # Never over-fetch beyond the preflight count or build a full-export IN clause.
        result = await session.execute(
            page.order_by(*(key.desc() if descending else key.asc() for key in keys)).limit(
                min(settings.BULK_READ_BATCH_SIZE, total - emitted)
            )
        )
        # 经 list 取得 rows，供 query_pages 后续步骤使用
        rows = list(result.mappings() if mappings else result.scalars())
        # 用 rows 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not rows:
            # 终止 query_pages 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("bulk snapshot ended before its checked row count")
        # Column keys match ORM attributes and mapping labels.
        cursor = tuple(rows[-1][key.key] if mappings else getattr(rows[-1], key.key) for key in keys)
        # 推进 emitted 的累计状态，让后续判定包含本轮处理结果
        emitted += len(rows)
        # 向调用方逐项交付 rows
        yield rows
        # Explicit checkpoints also cover CPU-only page consumers.
        await anyio.lowlevel.checkpoint()


async def bounded_query_rows(
    session: AsyncSession,
    statement: Select,
    *,
    keys: Sequence[Any],
    max_rows: int,
    columns: Sequence[Any] | None = None,
    error_code: str = "BULK_TOO_MANY_ROWS",
    descending: bool = False,
    mappings: bool = False,
    budget: ReadBudget | None = None,
) -> list[Any]:
    """Collect complete data only after both row and input-byte admission succeed."""
    # Exact domain algorithms can retain a checked small dataset without truncating it.
    total = await check_query_budget(
        session, statement, max_rows=max_rows, columns=columns, error_code=error_code, budget=budget
    )
    # 为 bounded_query_rows 固定 rows 的成员与顺序，后续处理以此集合为边界
    rows: list[Any] = []
    # 逐轮处理 query_pages、session、statement、keys、total，使 bounded_query_rows 按声明的范围推进
    async for page in query_pages(session, statement, keys=keys, total=total, descending=descending, mappings=mappings):
        # 通过 rows.extend 维护 bounded_query_rows 的阶段集合，使后续成员处理基于最新状态
        rows.extend(page)
    # 将 rows 交还调用方，作为 bounded_query_rows 的处理结果
    return rows


class BulkExportResponse(StreamingResponse):
    """Share admission, preflight errors, deadlines and disconnect cleanup across downloads."""

    def __init__(
        self,
        request: Request,
        chunks: Callable[[], AsyncGenerator[bytes, None]],
        *,
        filename: str,
        media_type: str,
        background: BackgroundTask | None = None,
    ) -> None:
        """Defer all resources until ASGI consumes the response."""
        # Filenames are application-generated constants, never raw user input.
        super().__init__(
            iter(()),
            media_type=media_type,
            background=background,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
                "X-Accel-Buffering": "no",
            },
        )
        # 为 __init__ 固定 (self.request, self.chunks) 的成员与顺序，后续处理以此集合为边界
        self.request, self.chunks = request, chunks

    async def _send_export(self, send: Send) -> None:
        """Emit a JSON error before headers; abort errors after the stream starts."""
        # 保存 started 的阶段状态，供 _send_export 后续判断与输出复用
        started = False
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 bulk_operation() 内，退出时交还上下文管理器收尾
            async with bulk_operation():
                # 把资源使用限定在 aclosing(self.chunks()) 内，退出时交还上下文管理器收尾
                async with aclosing(self.chunks()) as chunks:
                    # Generators finish admission before their first header/data chunk.
                    first = await anext(chunks)
                    # 保存 started 的阶段状态，供 _send_export 后续判断与输出复用
                    started = True
                    # 等待 send 完成 _send_export 此阶段的边界操作
                    await send({"type": "http.response.start", "status": 200, "headers": self.raw_headers})
                    # 保存 written 的阶段状态，供 _send_export 后续判断与输出复用
                    written = 0

                    async def emit(chunk: bytes) -> None:
                        """Bound complete output bytes, including slow-client sends."""
                        # 复用并允许修改外层函数的状态 written
                        nonlocal written
                        # 推进 written 的累计状态，让后续判定包含本轮处理结果
                        written += len(chunk)
                        # 用 written、settings.EXPORT_MAX_FILE_BYTES 守住此处前置约束，不满足合法路径时立即拒绝继续
                        if written > settings.EXPORT_MAX_FILE_BYTES:
                            # 终止 emit 此条失败路径，将异常交给调用方决定后续处理
                            raise ApiBoundaryError("BULK_FILE_TOO_LARGE", status_code=413)
                        # 等待 send 完成 emit 此阶段的边界操作
                        await send({"type": "http.response.body", "body": chunk, "more_body": True})

                    # 等待 emit 完成 _send_export 此阶段的边界操作
                    await emit(first)
                    # 逐轮处理 chunks，使 _send_export 按声明的范围推进
                    async for chunk in chunks:
                        # 等待 emit 完成 _send_export 此阶段的边界操作
                        await emit(chunk)
                # 等待 send 完成 _send_export 此阶段的边界操作
                await send({"type": "http.response.body", "body": b"", "more_body": False})
        # 捕获此处列出的异常，按该分支的规则处理失败
        except EmailExportQueued as queued:
            if started:
                raise
            await email_export_response(queued.job_id)(self.request.scope, self.request.receive, send)
        except ApiBoundaryError as exc:
            # A partial CSV/JSON must never finish with a successful terminal frame.
            if started:
                # 终止 _send_export 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 等待 error_response(…) 完成 _send_export 此阶段的边界操作
            await error_response(self.request, exc)(self.request.scope, self.request.receive, send)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except Exception:
            # 记录 _send_export 此路径的可观察结果，供问题定位与运行追踪使用
            _logger.exception("Bulk export failed")
            # 用 started 守住此处前置约束，不满足合法路径时立即拒绝继续
            if started:
                # 终止 _send_export 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 等待 error_response(…) 完成 _send_export 此阶段的边界操作
            await error_response(self.request, ApiBoundaryError("COMMON_SERVER_ERROR", status_code=500))(
                self.request.scope, self.request.receive, send
            )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Listen for disconnects during preflight and sends on every ASGI version."""
        # 把资源使用限定在 anyio.create_task_group() 内，退出时交还上下文管理器收尾
        async with anyio.create_task_group() as group:

            async def watch_disconnect() -> None:
                """Cancel queries and release the shared budget when the client leaves."""
                # 等待 self.listen_for_disconnect 完成 watch_disconnect 此阶段的边界操作
                await self.listen_for_disconnect(receive)
                # 调用 group.cancel_scope.cancel 完成 watch_disconnect 此阶段的边界操作
                group.cancel_scope.cancel()

            # 调用 group.start_soon 完成 __call__ 此阶段的边界操作
            group.start_soon(watch_disconnect)
            # 等待 self._send_export 完成 __call__ 此阶段的边界操作
            await self._send_export(send)
            # 调用 group.cancel_scope.cancel 完成 __call__ 此阶段的边界操作
            group.cancel_scope.cancel()
        # Preserve Starlette background behavior for callers that attach cleanup work.
        if self.background is not None:
            # 等待 self.background 完成 __call__ 此阶段的边界操作
            await self.background()
