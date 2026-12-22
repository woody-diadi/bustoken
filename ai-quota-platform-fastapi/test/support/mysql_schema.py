"""Disposable release-schema lifecycle shared by real MySQL integration fixtures."""

# 模块说明：实现 mysql_schema 的职责、边界和可观察行为。

# 装配 Iterator, Sequence 依赖，使 mysql_schema 使用标准接口完成其职责
from collections.abc import Iterator, Sequence

# 装配 contextmanager 依赖，使 mysql_schema 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 json 依赖，使 mysql_schema 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 mysql_schema 使用标准接口完成其职责
from pathlib import Path

# 装配 uuid 依赖，使 mysql_schema 使用标准接口完成其职责
import uuid

# 装配 pymysql 依赖，使 mysql_schema 使用标准接口完成其职责
import pymysql

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 tools.render_schema，避免在本模块复制其规则
from tools.render_schema import target_metadata

# 复用真实实现 tools.validate_mysql_release，避免在本模块复制其规则
from tools.validate_mysql_release import (
    FULL_DDL,
    PRODUCTION_SEED,
    TEMP_SCHEMA_PREFIX,
    _require_safe_schema,
    mysql_client,
    rewrite_release_database,
    run_sql,
)


# 业务意图：Read definitions and row values only from a guarded disposable test schema.
def schema_snapshot(schema: str) -> dict[str, tuple[str, tuple[str, ...]]]:
    """Read definitions and row values only from a guarded disposable test schema."""
    # Reject business database names before inspecting any table or row.
    _require_safe_schema(schema)
    # 调用 connect 获取 connection，供后续业务分支继续处理。
    connection = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        database=schema,
        charset="utf8mb4",
    )
    # Read the complete table set so accidental deletion or mutation cannot hide behind counts.
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with connection.cursor() as cursor:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute("SHOW TABLES")
            # 准备 names，作为当前流程的中间状态或输出数据。
            names = [row[0] for row in cursor.fetchall()]
            # 准备 result，作为当前流程的中间状态或输出数据。
            result = {}
            # 遍历 names，逐项执行当前集合的处理逻辑。
            for name in names:
                # Quote metadata identifiers and capture definitions before reading explicit columns.
                quoted = "`" + name.replace("`", "``") + "`"
                # 调用 execute 完成当前阶段的外部交互或状态处理。
                cursor.execute(f"SHOW CREATE TABLE {quoted}")
                # 准备 definition，作为当前流程的中间状态或输出数据。
                definition = cursor.fetchone()[1]
                # 调用 execute 完成当前阶段的外部交互或状态处理。
                cursor.execute(f"SHOW COLUMNS FROM {quoted}")
                # 调用 join 获取 columns，供后续业务分支继续处理。
                columns = ", ".join("`" + row[0].replace("`", "``") + "`" for row in cursor.fetchall())
                # 调用 execute 完成当前阶段的外部交互或状态处理。
                cursor.execute(f"SELECT {columns} FROM {quoted}")
                # Compare stable row multisets rather than depending on physical MySQL row order.
                result[name] = (definition, tuple(sorted(repr(row) for row in cursor.fetchall())))
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return result
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # Snapshot failures must not leave a connection holding locks on the disposable schema.
        connection.close()


# 业务意图：Install into a verified-absent random schema and clean partial installs as well.
@contextmanager
def temporary_release_schema(
    sources: Sequence[Path] = (FULL_DDL, PRODUCTION_SEED),
) -> Iterator[str]:
    """Install into a verified-absent random schema and clean partial installs as well.

    An existing schema is never installed into or dropped. Only the generated,
    guarded schema is eligible for cleanup; the configured business database is
    never selected. Each fixture invocation owns an independent schema.
    """
    # 调用 target_metadata 完成当前阶段的外部交互或状态处理。
    target_metadata()
    # 准备 schema，作为当前流程的中间状态或输出数据。
    schema = f"{TEMP_SCHEMA_PREFIX}{uuid.uuid4().hex[:12]}"
    # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
    _require_safe_schema(schema)
    # 调用 connect 获取 connection，供后续业务分支继续处理。
    connection = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        charset="utf8mb4",
        autocommit=True,
    )
    # 准备 owned，作为当前流程的中间状态或输出数据。
    owned = False
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with connection.cursor() as cursor:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name=%s", (schema,))
            # 根据 cursor.fetchone()[0] != 0 选择对应业务分支。
            if cursor.fetchone()[0] != 0:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError("disposable schema already exists")
        # 准备 owned，作为当前流程的中间状态或输出数据。
        owned = True
        # 调用 mysql_client 获取 executable，供后续业务分支继续处理。
        executable = mysql_client()
        # 遍历 sources，逐项执行当前集合的处理逻辑。
        for source in sources:
            # 调用 run_sql 完成当前阶段的外部交互或状态处理。
            run_sql(executable, rewrite_release_database(Path(source).read_text(encoding="utf-8"), schema))
        # 执行当前表达式，保持其副作用和初始化时序。
        yield schema
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 根据 owned 选择对应业务分支。
            if owned:
                # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
                _require_safe_schema(schema)
                # 在受控上下文中执行操作，退出时自动释放或提交资源。
                with connection.cursor() as cursor:
                    # 调用 execute 完成当前阶段的外部交互或状态处理。
                    cursor.execute(f"DROP DATABASE IF EXISTS `{schema}`")
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 close 完成当前阶段的外部交互或状态处理。
            connection.close()


# 业务意图：Load inert regression records only into a newly owned disposable test schema.
@contextmanager
def temporary_acceptance_schema() -> Iterator[str]:
    """Load inert regression records only into a newly owned disposable test schema.

    Production installation and bootstrap never call this fixture. Existing integration
    cases explicitly opt in because they clone these request, quota and costing records.
    The accounts have disabled, unusable passwords; login cases activate them explicitly.
    """
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with temporary_release_schema() as schema:
        # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
        _require_safe_schema(schema)
        # 调用 loads 获取 records，供后续业务分支继续处理。
        records = json.loads(
            (Path(__file__).resolve().parents[1] / "fixtures/mysql_acceptance_records.json").read_text(encoding="utf-8")
        )
        # 调用 target_metadata 获取 metadata，供后续业务分支继续处理。
        metadata = target_metadata()
        # 调用 connect 获取 connection，供后续业务分支继续处理。
        connection = pymysql.connect(
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            user=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            database=schema,
            charset="utf8mb4",
        )
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with connection.cursor() as cursor:
                # 遍历 records.items()，逐项执行当前集合的处理逻辑。
                for table_name, rows in records.items():
                    # 准备 table，作为当前流程的中间状态或输出数据。
                    table = metadata.tables[table_name]
                    # 遍历 rows，逐项执行当前集合的处理逻辑。
                    for row in rows:
                        # 准备 columns，作为当前流程的中间状态或输出数据。
                        columns = [table.c[name].name for name in row]
                        # 调用 join 获取 names，供后续业务分支继续处理。
                        names = ",".join(f"`{name}`" for name in columns)
                        # 调用 join 获取 placeholders，供后续业务分支继续处理。
                        placeholders = ",".join("%s" for _ in columns)
                        # 调用 tuple 获取 values，供后续业务分支继续处理。
                        values = tuple(bytes.fromhex(v["hex"]) if isinstance(v, dict) else v for v in row.values())
                        # 调用 execute 完成当前阶段的外部交互或状态处理。
                        cursor.execute(f"INSERT INTO `{table.name}` ({names}) VALUES ({placeholders})", values)
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            connection.commit()
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 close 完成当前阶段的外部交互或状态处理。
            connection.close()
        # 执行当前表达式，保持其副作用和初始化时序。
        yield schema
