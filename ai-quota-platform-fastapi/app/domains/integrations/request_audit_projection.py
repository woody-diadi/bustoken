"""Apply complete request-audit snapshots without locking an absent projection range."""

# Snapshot timestamps retain the same UTC conversion used by the audit consumer.
from collections.abc import Sequence

# 装配 datetime 依赖，使 request_audit_projection 使用标准接口完成其职责
from datetime import datetime

# 装配 lru_cache 依赖，使 request_audit_projection 使用标准接口完成其职责
from functools import lru_cache

# 装配 groupby 依赖，使 request_audit_projection 使用标准接口完成其职责
from itertools import groupby

# 装配 json 依赖，使 request_audit_projection 使用标准接口完成其职责
import json

# 装配 Any, cast 依赖，使 request_audit_projection 使用标准接口完成其职责
from typing import Any, cast

# Dialect upserts serialize a single projection identity and keep its sequence monotonic.
from sqlalchemy import JSON, BigInteger, Boolean, Integer, String, Table, bindparam, case, lambda_stmt, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import insert as mysql_insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import Dialect

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql.lambdas import StatementLambdaElement

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.util import LRUCache

# Count only bounded SQL work; event identities and snapshot values never become labels.
from app.core import performance

# 复用共享边界 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry


def _projection_values(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Decode persisted timestamp strings without mutating the immutable event snapshot."""
    # Consumers must leave the original JSON untouched for identical-redelivery checks.
    values = {key: value for key, value in snapshot.items() if key != "_delivery"}
    # 逐轮处理 此处限定的输入，使 _projection_values 按声明的范围推进
    for key in ("created_at", "updated_at", "finished_at"):
        # 依据 values.get、key 区分处理路径，保证 _projection_values 只执行适用分支
        if values.get(key):
            # 经 datetime.fromisoformat 取得 values[key]，供 _projection_values 后续步骤使用
            values[key] = datetime.fromisoformat(values[key])
    # 将 values 交还调用方，作为 _projection_values 的处理结果
    return values


# Bound lambda analysis independently of engine compiled caches; cached entries contain no event data.
_MYSQL_LAMBDA_CACHE: LRUCache[Any, Any] = LRUCache(128)


@lru_cache(maxsize=128)
def _mysql_projection(dialect: Dialect, shape: tuple[str, ...]) -> StatementLambdaElement:
    """Reuse a typed single-row expression for one actual dialect and ordered column shape."""
    # Required per-execution binds preserve missing columns, explicit NULL and mapped type/default processing.
    table = cast(Table, RequestAuditEntry.__table__)
    # 经 mysql_insert(…).values 取得 statement，供 _mysql_projection 后续步骤使用
    statement = mysql_insert(table).values(
        {key: bindparam(key, type_=table.c[key].type, required=True) for key in shape}
    )
    # 保存 newer 的阶段状态，供 _mysql_projection 后续判断与输出复用
    newer = statement.inserted.sequence > table.c.sequence
    # 按此处筛选与映射规则准备 updates，限定后续处理的数据范围
    updates = [
        (key, case((newer, statement.inserted[key]), else_=table.c[key]))
        for key in shape
        if key not in {"id", "sequence"}
    ]
    # MySQL assignments are ordered: every field must compare against the original stored sequence.
    updates.append(("sequence", case((newer, statement.inserted.sequence), else_=table.c.sequence)))
    # 经 statement.on_duplicate_key_update 取得 expression，供 _mysql_projection 后续步骤使用
    expression = statement.on_duplicate_key_update(updates)
    # Fixed-length metadata tracking supplies the complete structure key without capturing snapshot values.
    return lambda_stmt(
        lambda: expression,
        track_closure_variables=False,
        track_bound_values=False,
        track_on=(dialect, "|".join(shape)),
        lambda_cache=_MYSQL_LAMBDA_CACHE,
    )


async def project_snapshot(db: AsyncSession, snapshot: dict[str, Any]) -> None:
    """Advance one projection within the caller's event-marking transaction."""
    # Projecting an older delivery may mark the event consumed, but must never regress the searchable row.
    values = _projection_values(snapshot)
    # 经 cast 取得 table，供 project_snapshot 后续步骤使用
    table = cast(Table, RequestAuditEntry.__table__)
    # 保存 dialect 的阶段状态，供 project_snapshot 后续判断与输出复用
    dialect = db.get_bind().dialect
    # 依据 dialect.name 区分处理路径，保证 project_snapshot 只执行适用分支
    if dialect.name == "mysql":
        # Execute every immutable event separately through the original session and transaction/hooks.
        await db.execute(_mysql_projection(dialect, tuple(values)), values)
    # 依据 dialect.name 区分处理路径，保证 project_snapshot 只执行适用分支
    elif dialect.name == "sqlite":
        # SQLite tests use the same conditional write, without a read-then-create race.
        statement_sqlite = sqlite_insert(table).values(**values)
        # 等待 db.execute 完成 project_snapshot 此阶段的边界操作
        await db.execute(
            statement_sqlite.on_conflict_do_update(
                index_elements=[table.c.id],
                set_={key: statement_sqlite.excluded[key] for key in values if key != "id"},
                where=table.c.sequence < statement_sqlite.excluded.sequence,
            )
        )
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # Preserve the existing ORM fallback for other test/embedded dialects; production uses MySQL.
        row = await db.scalar(select(RequestAuditEntry).where(RequestAuditEntry.id == values["id"]).with_for_update())
        # 依据 row 区分处理路径，保证 project_snapshot 只执行适用分支
        if row is None:
            # 通过 db.add 维护 project_snapshot 的阶段集合，使后续成员处理基于最新状态
            db.add(RequestAuditEntry(**values))
        # 依据 row.sequence、values 区分处理路径，保证 project_snapshot 只执行适用分支
        elif row.sequence < values["sequence"]:
            # 逐轮处理 values.items，使 project_snapshot 按声明的范围推进
            for key, value in values.items():
                # 调用 setattr 完成 project_snapshot 此阶段的边界操作
                setattr(row, key, value)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()


async def project_snapshots(db: AsyncSession, snapshots: Sequence[dict[str, Any]]) -> None:
    """Project ordered events in bounded executemany groups inside the caller's transaction."""
    # Coalesce only valid ascending snapshots of the same adjacent identity; raw events and acknowledgements remain intact.
    snapshots = _coalesce_snapshots(snapshots)
    # Different shapes cannot share SQL: an omitted column and explicit NULL have different update semantics.
    if db.get_bind().dialect.name != "mysql":
        # 逐轮处理 snapshots，使 project_snapshots 按声明的范围推进
        for snapshot in snapshots:
            # 等待 project_snapshot 完成 project_snapshots 此阶段的边界操作
            await project_snapshot(db, snapshot)
        # 在 project_snapshots 此路径结束处理，避免落入后续不适用的操作
        return
    # 保存 dialect 的阶段状态，供 project_snapshots 后续判断与输出复用
    dialect = db.get_bind().dialect
    # 逐轮处理 range、len、snapshots，使 project_snapshots 按声明的范围推进
    for offset in range(0, len(snapshots), 100):
        # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
        values = [_projection_values(item) for item in snapshots[offset : offset + 100]]
        # 逐轮处理 groupby、values、tuple，使 project_snapshots 按声明的范围推进
        for shape, group in groupby(values, key=tuple):
            # 经 list 取得 batch，供 project_snapshots 后续步骤使用
            batch = list(group)
            # Never use a second connection, reorder identities or acknowledge before all writes succeed.
            await db.execute(_mysql_projection(dialect, shape), batch)
            # 调用 performance.count 完成 project_snapshots 此阶段的边界操作
            performance.count("audit.projection_batches")
            # 调用 performance.count 完成 project_snapshots 此阶段的边界操作
            performance.count("audit.projected_events", len(batch))


def _coalescible(snapshot: dict[str, Any]) -> bool:
    """Recognize safe projection values; questionable deliveries retain their original SQL failure path."""
    # Only this fixed table shape is eligible; schema additions with unknown types automatically disable coalescing.
    columns = RequestAuditEntry.__table__.c
    # 根据 snapshot.keys 识别可提前完成的路径，避免继续执行后续步骤
    if not {"id", "sequence", "protocol", "stage", "status", "created_at", "updated_at"} <= snapshot.keys():
        # 将 此分支约定的值 交还调用方，作为 _coalescible 的处理结果
        return False
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 snapshot.items，使 _coalescible 按声明的范围推进
        for key, value in snapshot.items():
            # 依据 key 区分处理路径，保证 _coalescible 只执行适用分支
            if key == "_delivery":
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 根据 key、columns 识别可提前完成的路径，避免继续执行后续步骤
            if key not in columns:
                # 将 此分支约定的值 交还调用方，作为 _coalescible 的处理结果
                return False
            # 保存 column 的阶段状态，供 _coalescible 后续判断与输出复用
            column = columns[key]
            # 依据 value 区分处理路径，保证 _coalescible 只执行适用分支
            if value is None:
                # 根据 column.nullable 识别可提前完成的路径，避免继续执行后续步骤
                if not column.nullable:
                    # 将 此分支约定的值 交还调用方，作为 _coalescible 的处理结果
                    return False
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # Timestamp conversion is identical to projection; reject values MySQL cannot store exactly.
            if key in {"created_at", "updated_at", "finished_at"}:
                # 经 datetime.fromisoformat 取得 parsed，供 _coalescible 后续步骤使用
                parsed = datetime.fromisoformat(value)
                # 根据 parsed.year、parsed.tzinfo 识别可提前完成的路径，避免继续执行后续步骤
                if parsed.year < 1000 or parsed.tzinfo is not None:
                    # 将 此分支约定的值 交还调用方，作为 _coalescible 的处理结果
                    return False
            # 依据 isinstance、column.type、Boolean 区分处理路径，保证 _coalescible 只执行适用分支
            elif isinstance(column.type, Boolean):
                # 根据 bool、type、value 识别可提前完成的路径，避免继续执行后续步骤
                if type(value) is not bool:
                    # 将 此分支约定的值 交还调用方，作为 _coalescible 的处理结果
                    return False
            # 依据 isinstance、column.type、Integer 区分处理路径，保证 _coalescible 只执行适用分支
            elif isinstance(column.type, Integer):
                # 保存 bits 的阶段状态，供 _coalescible 后续判断与输出复用
                bits = 64 if isinstance(column.type, BigInteger) else 32
                # 根据 int、type、value、bits 识别可提前完成的路径，避免继续执行后续步骤
                if type(value) is not int or not -(2 ** (bits - 1)) <= value < 2 ** (bits - 1):
                    # 将 此分支约定的值 交还调用方，作为 _coalescible 的处理结果
                    return False
            # 依据 isinstance、column.type、String 区分处理路径，保证 _coalescible 只执行适用分支
            elif isinstance(column.type, String):
                # 根据 str、type、value、column.type.length、len 识别可提前完成的路径，避免继续执行后续步骤
                if type(value) is not str or (column.type.length is not None and len(value) > column.type.length):
                    # 将 此分支约定的值 交还调用方，作为 _coalescible 的处理结果
                    return False
            # 根据 isinstance、column.type、JSON 识别可提前完成的路径，避免继续执行后续步骤
            elif not isinstance(column.type, JSON):
                # 将 此分支约定的值 交还调用方，作为 _coalescible 的处理结果
                return False
        # Original events are JSON; reject NaN, unsupported objects and invalid Unicode before skipping any write.
        json.dumps(snapshot, ensure_ascii=False, allow_nan=False).encode("utf-8")
        # 将 此分支约定的值 交还调用方，作为 _coalescible 的处理结果
        return True
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (TypeError, ValueError, UnicodeError):
        # 将 此分支约定的值 交还调用方，作为 _coalescible 的处理结果
        return False


def _coalesce_snapshots(snapshots: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the last cumulative snapshot only when it subsumes every earlier column in that adjacent run."""
    # Adjacency preserves cross-identity lock ordering; equal/descending sequences retain first-writer semantics.
    result: list[dict[str, Any]] = []
    # 保存 previous_safe 的阶段状态，供 _coalesce_snapshots 后续判断与输出复用
    previous_safe = False
    # 逐轮处理 snapshots，使 _coalesce_snapshots 按声明的范围推进
    for snapshot in snapshots:
        # 经 _coalescible 取得 safe，供 _coalesce_snapshots 后续步骤使用
        safe = _coalescible(snapshot)
        # 依据 result、previous_safe、safe、snapshot、result[索引].keys 区分处理路径，保证 _coalesce_snapshots 只执行适用分支
        if (
            result
            and previous_safe
            and safe
            and result[-1]["id"] == snapshot["id"]
            and result[-1]["sequence"] < snapshot["sequence"]
            and result[-1].keys() <= snapshot.keys()
        ):
            # 保存 result[-1] 的阶段状态，供 _coalesce_snapshots 后续判断与输出复用
            result[-1] = snapshot
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # Sparse, invalid or unordered events still execute individually and cannot be silently acknowledged.
            result.append(snapshot)
        # 保存 previous_safe 的阶段状态，供 _coalesce_snapshots 后续判断与输出复用
        previous_safe = safe
    # 将 result 交还调用方，作为 _coalesce_snapshots 的处理结果
    return result
