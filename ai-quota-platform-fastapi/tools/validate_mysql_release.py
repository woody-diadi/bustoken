"""Validate accounting release SQL in a disposable MySQL 8/9 schema.

The configured application database is never selected, created, altered, or
dropped.  Every statement is rewritten to a cryptographically random
``tokenplatform_sql_review_*`` schema whose absence is verified first.
"""

# 模块说明：实现 validate_mysql_release 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Callable, Iterable 依赖，使 validate_mysql_release 使用标准接口完成其职责
from collections.abc import Callable, Iterable

# 装配 date, datetime 依赖，使 validate_mysql_release 使用标准接口完成其职责
from datetime import date, datetime

# 装配 Decimal 依赖，使 validate_mysql_release 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 validate_mysql_release 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 validate_mysql_release 使用标准接口完成其职责
import json

# 装配 os 依赖，使 validate_mysql_release 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 validate_mysql_release 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 validate_mysql_release 使用标准接口完成其职责
import re

# 装配 shutil 依赖，使 validate_mysql_release 使用标准接口完成其职责
import shutil

# 装配 subprocess 依赖，使 validate_mysql_release 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 validate_mysql_release 使用标准接口完成其职责
import sys

# 装配 Any, Optional 依赖，使 validate_mysql_release 使用标准接口完成其职责
from typing import Any, Optional

# 装配 uuid 依赖，使 validate_mysql_release 使用标准接口完成其职责
import uuid

# 装配 pymysql 依赖，使 validate_mysql_release 使用标准接口完成其职责
import pymysql

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Numeric


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
# 根据 str(PROJECT_ROOT) not in sys.path 选择对应业务分支。
if str(PROJECT_ROOT) not in sys.path:
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    sys.path.insert(0, str(PROJECT_ROOT))

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings  # noqa: E402

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base  # noqa: E402

# 复用共享边界 tools.mysql_client_support，避免在本模块复制其规则
from tools.mysql_client_support import client_arguments, client_environment, execute_sql  # noqa: E402

# 复用共享边界 tools.render_schema，避免在本模块复制其规则
from tools.render_schema import target_metadata  # noqa: E402

# 复用共享边界 tools.schema_contract，避免在本模块复制其规则
from tools.schema_contract import (  # noqa: E402
    FORBIDDEN_LEGACY_TABLES,
    REQUIRED_DOMAIN_TABLES,
    REQUIRED_MONEY_COLUMNS,
)

# 复用共享边界 tools.schema_diff，避免在本模块复制其规则
from tools.schema_diff import parse_sql, validate_foreign_key_targets  # noqa: E402

# 复用共享边界 tools.validate_seed_sql，避免在本模块复制其规则
from tools.validate_seed_sql import (  # noqa: E402
    FULL_DDL,
    PRODUCTION_SEED,
    inserted_tables,
)

# 复用共享边界 tools.validate_seed_sql，避免在本模块复制其规则
from tools.validate_seed_sql import (  # noqa: E402
    validate as validate_static_release,
)


# 准备 TEMP_SCHEMA_PREFIX，作为当前流程的中间状态或输出数据。
TEMP_SCHEMA_PREFIX = "tokenplatform_sql_review_"
# 调用 compile 获取 SAFE_SCHEMA_RE，供后续业务分支继续处理。
SAFE_SCHEMA_RE = re.compile(r"^tokenplatform_sql_review_[0-9a-f]{12}$")
# 准备 IDEMPOTENCY_KEY_GROUPS，作为当前流程的中间状态或输出数据。
IDEMPOTENCY_KEY_GROUPS = {
    "gateway_requests": ("enterprise_id", "access_key_id", "client_type", "client_idempotency_key"),
    "quota_transactions": ("enterprise_id", "idempotency_key"),
    "usage_cost_entries": ("enterprise_id", "idempotency_key"),
    "usage_records": ("enterprise_id", "fact_key"),
}


# 业务意图：为维护工具提供 方法 _mysql_client_major 的输入处理、校验或结果生成。
def _mysql_client_major(executable: str) -> Optional[int]:  # noqa: UP045 - Python 3.9
    """为维护工具提供 方法 _mysql_client_major 的输入处理、校验或结果生成。"""
    # 调用 run 获取 result，供后续业务分支继续处理。
    result = subprocess.run(
        [executable, "--version"],
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
    )
    # 准备 output，作为当前流程的中间状态或输出数据。
    output = f"{result.stdout}\n{result.stderr}"
    # 调用 search 获取 match，供后续业务分支继续处理。
    match = re.search(r"\b(?:Ver|Distrib)\s+([0-9]+)\.", output, re.IGNORECASE)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(match.group(1)) if match else None


# 业务意图：为维护工具提供 方法 _versioned_client_candidates 的输入处理、校验或结果生成。
def _versioned_client_candidates(search_roots: Iterable[Path]) -> list[Path]:
    """为维护工具提供 方法 _versioned_client_candidates 的输入处理、校验或结果生成。"""
    # 准备 candidates，作为当前流程的中间状态或输出数据。
    candidates: list[Path] = []
    # 遍历 search_roots，逐项执行当前集合的处理逻辑。
    for root in search_roots:
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        candidates.extend(root.glob("MySQL/MySQL Server 9.*/bin/mysql.exe"))
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        candidates.extend(root.glob("MySQL/MySQL Server 8.*/bin/mysql.exe"))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return sorted(set(candidates), reverse=True)


# 业务意图：Find a supported MySQL 8 or 9 CLI from PATH or standard Windows roots.
def mysql_client(
    search_roots: Optional[Iterable[Path]] = None,  # noqa: UP045 - Python 3.9
) -> str:
    """Find a supported MySQL 8 or 9 CLI from PATH or standard Windows roots."""

    # 准备 candidates，作为当前流程的中间状态或输出数据。
    candidates: list[str] = []
    # 调用 which 获取 executable，供后续业务分支继续处理。
    executable = shutil.which("mysql")
    # 根据 executable 选择对应业务分支。
    if executable:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        candidates.append(executable)

    # 根据 search_roots is None 选择对应业务分支。
    if search_roots is None:
        # 准备 roots，作为当前流程的中间状态或输出数据。
        roots = [
            Path(os.environ.get("PROGRAMFILES", "C:/Program Files")),
            Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")),
        ]
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 list 获取 roots，供后续业务分支继续处理。
        roots = list(search_roots)
    # 调用 extend 完成当前阶段的外部交互或状态处理。
    candidates.extend(str(path) for path in _versioned_client_candidates(roots))

    # 调用 set 获取 checked，供后续业务分支继续处理。
    checked: set[str] = set()
    # 遍历 candidates，逐项执行当前集合的处理逻辑。
    for candidate in candidates:
        # 调用 str 获取 normalized，供后续业务分支继续处理。
        normalized = str(Path(candidate))
        # 根据 normalized in checked or not Path(normalized).is_file() 选择对应业务分支。
        if normalized in checked or not Path(normalized).is_file():
            # 根据当前条件调整循环控制流。
            continue
        # 调用 add 完成当前阶段的外部交互或状态处理。
        checked.add(normalized)
        # 根据 _mysql_client_major(normalized) in {8, 9} 选择对应业务分支。
        if _mysql_client_major(normalized) in {8, 9}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return normalized
    # 显式终止当前流程并向上层传递可识别的错误。
    raise RuntimeError("MySQL 8/9 client was not found")


# 业务意图：Keep release validation credentials in the child environment.
def client_env() -> dict[str, str]:
    """Keep release validation credentials in the child environment."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return client_environment(settings.MYSQL_PASSWORD)


# 业务意图：Preserve binary/warning output and explicit expected-failure assertions.
def run_sql(executable: str, sql: str, *, expect_success: bool = True) -> subprocess.CompletedProcess:
    """Preserve binary/warning output and explicit expected-failure assertions."""
    # 调用 client_arguments 获取 command，供后续业务分支继续处理。
    command = client_arguments(
        executable,
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        options=("--binary-mode", "--show-warnings"),
    )
    # 调用 execute_sql 获取 result，供后续业务分支继续处理。
    result = execute_sql(command, sql, client_env())
    # 根据 expect_success and result.returncode != 0 选择对应业务分支。
    if expect_success and result.returncode != 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "mysql client failed")
    # 根据 not expect_success and result.returncode == 0 选择对应业务分支。
    if not expect_success and result.returncode == 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("SQL unexpectedly succeeded")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：为维护工具提供 方法 _require_safe_schema 的输入处理、校验或结果生成。
def _require_safe_schema(schema: str) -> None:
    """为维护工具提供 方法 _require_safe_schema 的输入处理、校验或结果生成。"""
    # 根据 not SAFE_SCHEMA_RE.fullmatch(schema) 选择对应业务分支。
    if not SAFE_SCHEMA_RE.fullmatch(schema):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError(f"unsafe temporary schema name: {schema}")
    # 根据 schema.casefold() == settings.MYSQL_DB.casefold() 选择对应业务分支。
    if schema.casefold() == settings.MYSQL_DB.casefold():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("temporary schema unexpectedly matches the configured application database")


# 业务意图：Rewrite only the fixed release database identifier/literal.
def rewrite_release_database(sql: str, schema: str) -> str:
    """Rewrite only the fixed release database identifier/literal."""

    # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
    _require_safe_schema(schema)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return sql.replace("`tokenplatform`", f"`{schema}`").replace("'tokenplatform'", f"'{schema}'")


# 业务意图：为维护工具提供 方法 _normalize_cell 的输入处理、校验或结果生成。
def _normalize_cell(value):
    """为维护工具提供 方法 _normalize_cell 的输入处理、校验或结果生成。"""
    # 根据 isinstance(value, bytes) 选择对应业务分支。
    if isinstance(value, bytes):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"bytes": value.hex()}
    # 根据 isinstance(value, (datetime, date)) 选择对应业务分支。
    if isinstance(value, (datetime, date)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"datetime": value.isoformat()}
    # 根据 isinstance(value, Decimal) 选择对应业务分支。
    if isinstance(value, Decimal):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"decimal": str(value)}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：Capture seeded table row counts and deterministic content digests.
def table_snapshots(connection, schema: str, tables: set[str]) -> dict[str, tuple[int, str]]:
    """Capture seeded table row counts and deterministic content digests."""

    # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
    _require_safe_schema(schema)
    # 准备 snapshots，作为当前流程的中间状态或输出数据。
    snapshots: dict[str, tuple[int, str]] = {}
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with connection.cursor() as cursor:
        # 遍历 sorted(tables)，逐项执行当前集合的处理逻辑。
        for table in sorted(tables):
            # 根据 not re.fullmatch('[A-Za-z0-9_]+', table) 选择对应业务分支。
            if not re.fullmatch(r"[A-Za-z0-9_]+", table):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError(f"unsafe table name in seed snapshot: {table}")
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(f"SELECT * FROM `{schema}`.`{table}`")
            # 准备 normalized_rows，作为当前流程的中间状态或输出数据。
            normalized_rows = [
                json.dumps(
                    [_normalize_cell(value) for value in row],
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                    default=str,
                )
                for row in cursor.fetchall()
            ]
            # 调用 sort 完成当前阶段的外部交互或状态处理。
            normalized_rows.sort()
            # 调用 encode 获取 payload，供后续业务分支继续处理。
            payload = "\n".join(normalized_rows).encode("utf-8")
            # 准备 snapshots[table]，作为当前流程的中间状态或输出数据。
            snapshots[table] = (len(normalized_rows), hashlib.sha256(payload).hexdigest())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return snapshots


# 业务意图：Check table-set, row-count, and row-content idempotency independently.
def assert_idempotent_snapshots(
    before: dict[str, tuple[int, str]],
    after: dict[str, tuple[int, str]],
    *,
    label: str,
) -> None:
    """Check table-set, row-count, and row-content idempotency independently."""

    # 根据 set(before) != set(after) 选择对应业务分支。
    if set(before) != set(after):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError(f"{label} changed its seeded table set")
    # 遍历 sorted(before)，逐项执行当前集合的处理逻辑。
    for table in sorted(before):
        # 准备 (before_count, before_digest)，作为当前流程的中间状态或输出数据。
        before_count, before_digest = before[table]
        # 准备 (after_count, after_digest)，作为当前流程的中间状态或输出数据。
        after_count, after_digest = after[table]
        # 根据 before_count != after_count 选择对应业务分支。
        if before_count != after_count:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError(f"{label} is not row-count idempotent for {table}: {before_count} -> {after_count}")
        # 根据 before_digest != after_digest 选择对应业务分支。
        if before_digest != after_digest:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError(f"{label} is not row-content idempotent for {table}")


# 业务意图：为维护工具提供 方法 _assert_schema_absent 的输入处理、校验或结果生成。
def _assert_schema_absent(connection, schema: str) -> None:
    """为维护工具提供 方法 _assert_schema_absent 的输入处理、校验或结果生成。"""
    # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
    _require_safe_schema(schema)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with connection.cursor() as cursor:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name=%s",
            (schema,),
        )
        # 根据 cursor.fetchone()[0] != 0 选择对应业务分支。
        if cursor.fetchone()[0] != 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError(f"random review schema already exists: {schema}")


# 业务意图：为维护工具提供 方法 _existing_table_names 的输入处理、校验或结果生成。
def _existing_table_names(connection, schema: str) -> set[str]:
    """为维护工具提供 方法 _existing_table_names 的输入处理、校验或结果生成。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with connection.cursor() as cursor:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema=%s AND table_type='BASE TABLE'",
            (schema,),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {row[0] for row in cursor.fetchall()}


# 业务意图：校验 方法 _validate_constraints 负责的输入或发布约束，并在不满足时报告失败。
def _validate_constraints(connection, schema: str, tables: set[str]) -> None:
    """校验 方法 _validate_constraints 负责的输入或发布约束，并在不满足时报告失败。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with connection.cursor() as cursor:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute("SELECT @@SESSION.foreign_key_checks")
        # 根据 cursor.fetchone()[0] != 1 选择对应业务分支。
        if cursor.fetchone()[0] != 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("foreign_key_checks is not enabled")

        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.referential_constraints WHERE constraint_schema=%s",
            (schema,),
        )
        # 根据 cursor.fetchone()[0] == 0 选择对应业务分支。
        if cursor.fetchone()[0] == 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("release schema contains no foreign keys")

        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            "SELECT COUNT(*), "
            "SUM(CASE WHEN tc.enforced='NO' THEN 1 ELSE 0 END) "
            "FROM information_schema.table_constraints tc "
            "WHERE tc.constraint_schema=%s AND tc.constraint_type='CHECK'",
            (schema,),
        )
        # 调用 fetchone 获取 (check_count, unenforced_count)，供后续业务分支继续处理。
        check_count, unenforced_count = cursor.fetchone()
        # 根据 check_count == 0 选择对应业务分支。
        if check_count == 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("release schema contains no CHECK constraints")
        # 根据 unenforced_count 选择对应业务分支。
        if unenforced_count:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError(f"release schema has {unenforced_count} unenforced CHECK constraints")

        # 遍历 sorted(tables)，逐项执行当前集合的处理逻辑。
        for table in sorted(tables):
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(f"CHECK TABLE `{schema}`.`{table}`")
            # 调用 fetchall 获取 rows，供后续业务分支继续处理。
            rows = cursor.fetchall()
            # 根据 not rows or any((row[2].lower() == 'error' or row[3].lower() != 'ok' for row in r… 选择对应业务分支。
            if not rows or any(row[2].lower() == "error" or row[3].lower() != "ok" for row in rows):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError(f"CHECK TABLE failed for {table}: {rows}")


# 业务意图：Require MySQL to reject a transaction-local invalid provider row.
def _probe_check_constraint_enforcement(connection, schema: str) -> None:
    """Require MySQL to reject a transaction-local invalid provider row."""

    # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
    _require_safe_schema(schema)
    # 准备 probe_code，作为当前流程的中间状态或输出数据。
    probe_code = f"release-check-{uuid.uuid4().hex[:12]}"
    # 准备 rejected_by_check，作为当前流程的中间状态或输出数据。
    rejected_by_check = False
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with connection.cursor() as cursor:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute("START TRANSACTION")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(
                f"INSERT INTO `{schema}`.`providers` "
                "(`enterprise_id`,`scope`,`scope_key`,`code`,`name`,`api_base_url`,"
                "`provider_type`,`adapter_config`,`request_timeout_ms`,`status`,`version`) "
                "VALUES (1,'enterprise','enterprise:1',%s,'Release CHECK probe',"
                "'https://invalid.example','check_probe',NULL,0,'active',1)",
                (probe_code,),
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except pymysql.MySQLError as exc:
            # MySQL uses ER_CHECK_CONSTRAINT_VIOLATED=3819.  MariaDB's 4025 is
            # accepted for developer compatibility, although release targets
            # are MySQL 8/9.
            error_code = exc.args[0] if exc.args else None
            # 根据 error_code not in {3819, 4025} 选择对应业务分支。
            if error_code not in {3819, 4025}:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError(f"CHECK probe failed for an unrelated reason: {exc}") from exc
            # 准备 rejected_by_check，作为当前流程的中间状态或输出数据。
            rejected_by_check = True
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute("ROLLBACK")
    # 根据 not rejected_by_check 选择对应业务分支。
    if not rejected_by_check:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("MySQL accepted a row that violates providers.request_timeout_ms CHECK")


# 业务意图：Require one isolated DML statement to fail, then always roll it back.
def _transactional_rejection_probe(
    connection,
    schema: str,
    *,
    label: str,
    expected_error_codes: set[int],
    prepare: Callable[[Any], Any],
    violate: Callable[[Any, Any], None],
    expected_constraint_markers: tuple[str, ...] = (),
) -> None:
    """Require one isolated DML statement to fail, then always roll it back."""

    # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
    _require_safe_schema(schema)
    # 准备 rejected，作为当前流程的中间状态或输出数据。
    rejected = False
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with connection.cursor() as cursor:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute("START TRANSACTION")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 prepare 获取 context，供后续业务分支继续处理。
                context = prepare(cursor)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except pymysql.MySQLError as exc:
                # 准备 error_code，作为当前流程的中间状态或输出数据。
                error_code = exc.args[0] if exc.args else None
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError(f"{label} setup failed with MySQL error code {error_code}") from exc

            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 violate 完成当前阶段的外部交互或状态处理。
                violate(cursor, context)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except pymysql.MySQLError as exc:
                # 准备 error_code，作为当前流程的中间状态或输出数据。
                error_code = exc.args[0] if exc.args else None
                # 根据 error_code not in expected_error_codes 选择对应业务分支。
                if error_code not in expected_error_codes:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise RuntimeError(f"{label} failed for unrelated MySQL error code {error_code}") from exc
                # 调用 casefold 获取 error_text，供后续业务分支继续处理。
                error_text = str(exc).casefold()
                # 根据 expected_constraint_markers and (not any((marker.casefold() in error_text for mar… 选择对应业务分支。
                if expected_constraint_markers and not any(
                    marker.casefold() in error_text for marker in expected_constraint_markers
                ):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise RuntimeError(f"{label} failed without naming its target constraint") from exc
                # 准备 rejected，作为当前流程的中间状态或输出数据。
                rejected = True
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute("ROLLBACK")
    # 根据 not rejected 选择对应业务分支。
    if not rejected:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError(f"MySQL accepted invalid row for {label}")


# 业务意图：为维护工具提供 方法 _insert_probe_provider 的输入处理、校验或结果生成。
def _insert_probe_provider(cursor, schema: str, token: str) -> int:
    """为维护工具提供 方法 _insert_probe_provider 的输入处理、校验或结果生成。"""
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    cursor.execute(
        f"INSERT INTO `{schema}`.`providers` "
        "(`enterprise_id`,`scope`,`scope_key`,`code`,`name`,`api_base_url`,"
        "`provider_type`,`adapter_config`,`request_timeout_ms`,`status`) "
        "VALUES (1,'enterprise','enterprise:1',%s,%s,%s,%s,NULL,30000,'active')",
        (
            f"release-probe-{token}",
            f"Release probe {token}",
            "https://release-probe.invalid",
            f"release_probe_{token}",
        ),
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(cursor.lastrowid)


# 业务意图：创建与探针供应商同属测试企业的账户。
def _insert_probe_enterprise_account(
    cursor,
    schema: str,
    *,
    provider_id: int,
    token: str,
) -> int:
    """创建与探针供应商同属测试企业的账户。"""
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    cursor.execute(
        f"INSERT INTO `{schema}`.`provider_accounts` "
        "(`enterprise_id`,`scope`,`scope_key`,`provider_id`,`provider_scope_key`,"
        "`account_label`,`base_url`,`availability_mode`,`subscription_product_id`,`purchase_tier`,`auth_scheme`,"
        "`credential_id`,`credential_generation`,`quota_source_id`,`quota_source_scope_key`,"
        "`manual_status`,`max_concurrency`,`priority`,`weight`,`evidence_mode`,"
        "`system_zero_cost_approved_by_user_id`,`system_zero_cost_approved_at`,"
        "`system_zero_cost_reason`,`system_zero_cost_purpose`,"
        "`unknown_usage_sla_seconds`,`unknown_usage_policy_version`) "
        "VALUES (1,'enterprise','enterprise:1',%s,'enterprise:1',%s,NULL,'unlimited',NULL,NULL,"
        "'none',NULL,1,NULL,NULL,'disabled',1,100,1.000000,'response_usage',"
        "NULL,NULL,NULL,NULL,86400,'unknown-v1')",
        (provider_id, f"Release probe account {token}"),
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(cursor.lastrowid)


# 业务意图：为维护工具提供 方法 _required_enterprise_id 的输入处理、校验或结果生成。
def _required_enterprise_id(cursor, schema: str) -> int:
    """为维护工具提供 方法 _required_enterprise_id 的输入处理、校验或结果生成。"""
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    cursor.execute(f"SELECT `id` FROM `{schema}`.`enterprises` ORDER BY `id` LIMIT 1")
    # 调用 fetchone 获取 row，供后续业务分支继续处理。
    row = cursor.fetchone()
    # 根据 not row 选择对应业务分支。
    if not row:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("negative release probes require one seeded enterprise")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(row[0])


# 业务意图：A enterprise account must not reference a system-scoped credential.
def _probe_cross_scope_credential_account(connection, schema: str) -> None:
    """A enterprise account must not reference a system-scoped credential."""

    # 准备 token，作为当前流程的中间状态或输出数据。
    token = uuid.uuid4().hex[:12]

    # 业务意图：为维护工具提供 方法 prepare 的输入处理、校验或结果生成。
    def prepare(cursor):
        """为维护工具提供 方法 prepare 的输入处理、校验或结果生成。"""
        # 调用 _required_enterprise_id 获取 enterprise_id，供后续业务分支继续处理。
        enterprise_id = _required_enterprise_id(cursor, schema)
        # 调用 _insert_probe_provider 获取 provider_id，供后续业务分支继续处理。
        provider_id = _insert_probe_provider(cursor, schema, f"scope-{token}")
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            f"INSERT INTO `{schema}`.`credentials` "
            "(`enterprise_id`,`scope`,`scope_key`,`domain`,`label`,`status`,"
            "`last_verified_at`,`disabled_reason`) "
            "VALUES (NULL,'system','system','provider',%s,'active',NULL,NULL)",
            (f"Release probe credential {token}",),
        )
        # 调用 int 获取 root_credential_id，供后续业务分支继续处理。
        root_credential_id = int(cursor.lastrowid)
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            f"INSERT INTO `{schema}`.`provider_credentials` "
            "(`enterprise_id`,`scope_key`,`credential_id`,`provider_id`,`credential_type`) "
            "VALUES (NULL,'system',%s,%s,'api_key')",
            (root_credential_id, provider_id),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return enterprise_id, provider_id, int(cursor.lastrowid)

    # 业务意图：为维护工具提供 方法 violate 的输入处理、校验或结果生成。
    def violate(cursor, context):
        """为维护工具提供 方法 violate 的输入处理、校验或结果生成。"""
        # 准备 (enterprise_id, provider_id, credential_id)，作为当前流程的中间状态或输出数据。
        enterprise_id, provider_id, credential_id = context
        # 准备 scope_key，作为当前流程的中间状态或输出数据。
        scope_key = f"enterprise:{enterprise_id}"
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            f"INSERT INTO `{schema}`.`provider_accounts` "
            "(`enterprise_id`,`scope`,`scope_key`,`provider_id`,`provider_scope_key`,"
            "`account_label`,`base_url`,`availability_mode`,`subscription_product_id`,`purchase_tier`,`auth_scheme`,"
            "`credential_id`,`credential_generation`,`quota_source_id`,`quota_source_scope_key`,"
            "`manual_status`,`max_concurrency`,`priority`,`weight`,`evidence_mode`,"
            "`unknown_usage_sla_seconds`,`unknown_usage_policy_version`) "
            "VALUES (%s,'enterprise',%s,%s,'enterprise:1',%s,NULL,'unlimited',NULL,NULL,"
            "'api_key',%s,1,NULL,NULL,'disabled',1,100,1.000000,'response_usage',86400,'unknown-v1')",
            (
                enterprise_id,
                scope_key,
                provider_id,
                f"Release cross-scope account {token}",
                credential_id,
            ),
        )

    # 调用 _transactional_rejection_probe 完成当前阶段的外部交互或状态处理。
    _transactional_rejection_probe(
        connection,
        schema,
        label="cross-scope provider account credential",
        expected_error_codes={1452},
        prepare=prepare,
        violate=violate,
        expected_constraint_markers=("fk_provider_accounts_credential_scope",),
    )


# 业务意图：A membership must not connect a pool and account from different providers.
def _probe_cross_provider_pool_membership(connection, schema: str) -> None:
    """A membership must not connect a pool and account from different providers."""

    # 准备 token，作为当前流程的中间状态或输出数据。
    token = uuid.uuid4().hex[:12]

    # 业务意图：为维护工具提供 方法 prepare 的输入处理、校验或结果生成。
    def prepare(cursor):
        """为维护工具提供 方法 prepare 的输入处理、校验或结果生成。"""
        # 调用 _insert_probe_provider 获取 pool_provider_id，供后续业务分支继续处理。
        pool_provider_id = _insert_probe_provider(cursor, schema, f"pool-{token}")
        # 调用 _insert_probe_provider 获取 account_provider_id，供后续业务分支继续处理。
        account_provider_id = _insert_probe_provider(cursor, schema, f"account-{token}")
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            f"INSERT INTO `{schema}`.`account_pools` "
            "(`enterprise_id`,`scope`,`scope_key`,`provider_id`,`provider_scope_key`,"
            "`code`,`name`,`routing_policy`,`supported_models`,`fallback_pool_id`,`status`) "
            "VALUES (1,'enterprise','enterprise:1',%s,'enterprise:1',%s,%s,'priority',"
            "NULL,NULL,'active')",
            (
                pool_provider_id,
                f"release-pool-{token}",
                f"Release probe pool {token}",
            ),
        )
        # 调用 int 获取 pool_id，供后续业务分支继续处理。
        pool_id = int(cursor.lastrowid)
        # 调用 _insert_probe_enterprise_account 获取 account_id，供后续业务分支继续处理。
        account_id = _insert_probe_enterprise_account(
            cursor,
            schema,
            provider_id=account_provider_id,
            token=token,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return pool_provider_id, pool_id, account_id

    # 业务意图：为维护工具提供 方法 violate 的输入处理、校验或结果生成。
    def violate(cursor, context):
        """为维护工具提供 方法 violate 的输入处理、校验或结果生成。"""
        # 准备 (pool_provider_id, pool_id, account_id)，作为当前流程的中间状态或输出数据。
        pool_provider_id, pool_id, account_id = context
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            f"INSERT INTO `{schema}`.`account_pool_memberships` "
            "(`enterprise_id`,`scope`,`scope_key`,`provider_id`,`pool_id`,`account_id`,"
            "`enabled`,`priority_override`,`weight_override`) "
            "VALUES (1,'enterprise','enterprise:1',%s,%s,%s,0,NULL,NULL)",
            (pool_provider_id, pool_id, account_id),
        )

    # 调用 _transactional_rejection_probe 完成当前阶段的外部交互或状态处理。
    _transactional_rejection_probe(
        connection,
        schema,
        label="cross-provider pool membership",
        expected_error_codes={1452},
        prepare=prepare,
        violate=violate,
        expected_constraint_markers=("fk_pool_memberships_account_scope",),
    )


# 业务意图：A projection whose available balance breaks the equation must fail.
def _probe_projection_equation(connection, schema: str) -> None:
    """A projection whose available balance breaks the equation must fail."""

    # 业务意图：为维护工具提供 方法 prepare 的输入处理、校验或结果生成。
    def prepare(cursor):
        """为维护工具提供 方法 prepare 的输入处理、校验或结果生成。"""
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            f"SELECT enterprise_id, quota_account_id FROM `{schema}`.`quota_balance_projections` ORDER BY id LIMIT 1"
        )
        # 调用 fetchone 获取 row，供后续业务分支继续处理。
        row = cursor.fetchone()
        # 根据 row is None 选择对应业务分支。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("quota projection probe requires a seeded projection")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return int(row[0]), int(row[1])

    # 业务意图：为维护工具提供 方法 violate 的输入处理、校验或结果生成。
    def violate(cursor, context):
        """为维护工具提供 方法 violate 的输入处理、校验或结果生成。"""
        # 准备 (enterprise_id, quota_account_id)，作为当前流程的中间状态或输出数据。
        enterprise_id, quota_account_id = context
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            f"UPDATE `{schema}`.`quota_balance_projections` SET "
            "credited_quota_eq=100.000000000000, debited_quota_eq=0.000000000000, "
            "reserved_quota_eq=30.000000000000, available_quota_eq=99.000000000000, overdrawn=0 "
            "WHERE enterprise_id=%s AND quota_account_id=%s",
            (enterprise_id, quota_account_id),
        )

    # 调用 _transactional_rejection_probe 完成当前阶段的外部交互或状态处理。
    _transactional_rejection_probe(
        connection,
        schema,
        label="quota projection balance equation",
        expected_error_codes={3819, 4025},
        prepare=prepare,
        violate=violate,
    )


# 业务意图：校验 方法 _validate_negative_constraint_probes 负责的输入或发布约束，并在不满足时报告失败。
def _validate_negative_constraint_probes(connection, schema: str) -> None:
    """校验 方法 _validate_negative_constraint_probes 负责的输入或发布约束，并在不满足时报告失败。"""
    # 调用 _probe_cross_scope_credential_account 完成当前阶段的外部交互或状态处理。
    _probe_cross_scope_credential_account(connection, schema)
    # 调用 _probe_cross_provider_pool_membership 完成当前阶段的外部交互或状态处理。
    _probe_cross_provider_pool_membership(connection, schema)
    # 调用 _probe_projection_equation 完成当前阶段的外部交互或状态处理。
    _probe_projection_equation(connection, schema)


# 业务意图：为维护工具提供 方法 _foreign_key_shapes 的输入处理、校验或结果生成。
def _foreign_key_shapes(connection, schema: str):
    """为维护工具提供 方法 _foreign_key_shapes 的输入处理、校验或结果生成。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with connection.cursor() as cursor:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        cursor.execute(
            "SELECT constraint_name,table_name,column_name,"
            "referenced_table_name,referenced_column_name,ordinal_position "
            "FROM information_schema.key_column_usage "
            "WHERE constraint_schema=%s AND referenced_table_name IS NOT NULL "
            "ORDER BY table_name,constraint_name,ordinal_position",
            (schema,),
        )
        # 调用 fetchall 获取 rows，供后续业务分支继续处理。
        rows = cursor.fetchall()

    # 准备 grouped，作为当前流程的中间状态或输出数据。
    grouped: dict[tuple[str, str, str], list[tuple[int, str, str]]] = {}
    # 遍历 rows，逐项执行当前集合的处理逻辑。
    for constraint_name, table, column, remote_table, remote_column, ordinal in rows:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        grouped.setdefault((constraint_name, table, remote_table), []).append((ordinal, column, remote_column))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return grouped


# 业务意图：校验 方法 _validate_foreign_key_relationships 负责的输入或发布约束，并在不满足时报告失败。
def _validate_foreign_key_relationships(connection, schema: str) -> None:
    """校验 方法 _validate_foreign_key_relationships 负责的输入或发布约束，并在不满足时报告失败。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with connection.cursor() as cursor:
        # 遍历 _foreign_key_shapes(connection, schema).items()，逐项执行当前集合的处理逻辑。
        for (constraint_name, table, remote_table), columns in _foreign_key_shapes(
            connection,
            schema,
        ).items():
            # 调用 sorted 获取 ordered，供后续业务分支继续处理。
            ordered = sorted(columns)
            # 调用 join 获取 join_sql，供后续业务分支继续处理。
            join_sql = " AND ".join(f"local_row.`{local}` = remote_row.`{remote}`" for _, local, remote in ordered)
            # 调用 join 获取 nonnull_sql，供后续业务分支继续处理。
            nonnull_sql = " AND ".join(f"local_row.`{local}` IS NOT NULL" for _, local, _ in ordered)
            # 准备 first_remote，作为当前流程的中间状态或输出数据。
            first_remote = ordered[0][2]
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(
                f"SELECT COUNT(*) FROM `{schema}`.`{table}` local_row "
                f"LEFT JOIN `{schema}`.`{remote_table}` remote_row ON {join_sql} "
                f"WHERE {nonnull_sql} AND remote_row.`{first_remote}` IS NULL"
            )
            # 准备 orphan_count，作为当前流程的中间状态或输出数据。
            orphan_count = cursor.fetchone()[0]
            # 根据 orphan_count 选择对应业务分支。
            if orphan_count:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError(f"{constraint_name} has {orphan_count} orphan row(s): {table} -> {remote_table}")


# 业务意图：Verify unique idempotency indexes even when a clean release has no request facts.
def _validate_business_idempotency(connection, schema: str) -> None:
    """Verify unique idempotency indexes even when a clean release has no request facts."""

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with connection.cursor() as cursor:
        # 遍历 IDEMPOTENCY_KEY_GROUPS.items()，逐项执行当前集合的处理逻辑。
        for table, columns in IDEMPOTENCY_KEY_GROUPS.items():
            # 调用 join 获取 column_sql，供后续业务分支继续处理。
            column_sql = ",".join(f"`{column}`" for column in columns)
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(
                "SELECT index_name,column_name FROM information_schema.statistics "
                "WHERE table_schema=%s AND table_name=%s AND non_unique=0 ORDER BY index_name,seq_in_index",
                (schema, table),
            )
            # 准备 indexes，作为当前流程的中间状态或输出数据。
            indexes: dict[str, list[str]] = {}
            # 遍历 cursor.fetchall()，逐项执行当前集合的处理逻辑。
            for index_name, column_name in cursor.fetchall():
                # 调用 append 完成当前阶段的外部交互或状态处理。
                indexes.setdefault(index_name, []).append(column_name)
            # 根据 columns not in {tuple(names) for names in indexes.values()} 选择对应业务分支。
            if columns not in {tuple(names) for names in indexes.values()}:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError(f"{table} has no unique index for its idempotency key")
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(
                f"SELECT COUNT(*) FROM ("
                f"SELECT {column_sql} FROM `{schema}`.`{table}` "
                f"GROUP BY {column_sql} HAVING COUNT(*) > 1"
                f") duplicate_keys"
            )
            # 准备 duplicate_count，作为当前流程的中间状态或输出数据。
            duplicate_count = cursor.fetchone()[0]
            # 根据 duplicate_count 选择对应业务分支。
            if duplicate_count:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError(f"{table} has {duplicate_count} duplicate idempotency key group(s)")


# 业务意图：为维护工具提供 方法 _money_contract 的输入处理、校验或结果生成。
def _money_contract() -> set[tuple[str, str]]:
    """为维护工具提供 方法 _money_contract 的输入处理、校验或结果生成。"""
    # 调用 target_metadata 完成当前阶段的外部交互或状态处理。
    target_metadata()
    # 调用 set 获取 expected，供后续业务分支继续处理。
    expected = set(REQUIRED_MONEY_COLUMNS)
    # 遍历 Base.metadata.tables.items()，逐项执行当前集合的处理逻辑。
    for table_name, table in Base.metadata.tables.items():
        # 遍历 table.columns，逐项执行当前集合的处理逻辑。
        for column in table.columns:
            # 准备 semantic_money，作为当前流程的中间状态或输出数据。
            semantic_money = column.name.endswith(("_amount", "_rate", "_price", "_cost")) or column.name in {
                "metric_value",
                "threshold_value",
                "current_value",
            }
            # 根据 not semantic_money 选择对应业务分支。
            if not semantic_money:
                # 根据当前条件调整循环控制流。
                continue
            # 根据 not isinstance(column.type, Numeric) or (column.type.precision, column.type.scale… 选择对应业务分支。
            if not isinstance(column.type, Numeric) or (
                column.type.precision,
                column.type.scale,
            ) != (24, 12):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError(f"metadata money precision is not DECIMAL(24,12): {table_name}.{column.name}")
            # 调用 add 完成当前阶段的外部交互或状态处理。
            expected.add((table_name, column.name))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return expected


# 业务意图：校验 方法 _validate_money_precision 负责的输入或发布约束，并在不满足时报告失败。
def _validate_money_precision(connection, schema: str) -> None:
    """校验 方法 _validate_money_precision 负责的输入或发布约束，并在不满足时报告失败。"""
    # 调用 _money_contract 获取 expected，供后续业务分支继续处理。
    expected = _money_contract()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with connection.cursor() as cursor:
        # 遍历 sorted(expected)，逐项执行当前集合的处理逻辑。
        for table_name, column_name in sorted(expected):
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(
                "SELECT data_type,numeric_precision,numeric_scale "
                "FROM information_schema.columns "
                "WHERE table_schema=%s AND table_name=%s AND column_name=%s",
                (schema, table_name, column_name),
            )
            # 调用 fetchone 获取 row，供后续业务分支继续处理。
            row = cursor.fetchone()
            # 根据 row != ('decimal', 24, 12) 选择对应业务分支。
            if row != ("decimal", 24, 12):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError(f"{table_name}.{column_name} must be DECIMAL(24,12), found {row}")


# 业务意图：Run release-wide structure, constraint, precision, and relation checks.
def validate_queries(connection, schema: str, expected_tables: set[str]) -> None:
    """Run release-wide structure, constraint, precision, and relation checks."""

    # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
    _require_safe_schema(schema)
    # 调用 select_db 完成当前阶段的外部交互或状态处理。
    connection.select_db(schema)
    # 调用 _existing_table_names 获取 actual_tables，供后续业务分支继续处理。
    actual_tables = _existing_table_names(connection, schema)
    # 根据 actual_tables != expected_tables 选择对应业务分支。
    if actual_tables != expected_tables:
        # 调用 sorted 获取 missing，供后续业务分支继续处理。
        missing = sorted(expected_tables - actual_tables)
        # 调用 sorted 获取 extra，供后续业务分支继续处理。
        extra = sorted(actual_tables - expected_tables)
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError(f"release table set differs: missing={missing}, extra={extra}")

    # 调用 sorted 获取 missing_required，供后续业务分支继续处理。
    missing_required = sorted(REQUIRED_DOMAIN_TABLES - actual_tables)
    # 调用 sorted 获取 legacy_present，供后续业务分支继续处理。
    legacy_present = sorted(FORBIDDEN_LEGACY_TABLES & actual_tables)
    # 根据 missing_required 选择对应业务分支。
    if missing_required:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError(f"release schema misses required domain tables: {missing_required}")
    # 根据 legacy_present 选择对应业务分支。
    if legacy_present:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError(f"release schema contains legacy tables: {legacy_present}")

    # 调用 _validate_constraints 完成当前阶段的外部交互或状态处理。
    _validate_constraints(connection, schema, actual_tables)
    # 调用 _probe_check_constraint_enforcement 完成当前阶段的外部交互或状态处理。
    _probe_check_constraint_enforcement(connection, schema)
    # 调用 _validate_negative_constraint_probes 完成当前阶段的外部交互或状态处理。
    _validate_negative_constraint_probes(connection, schema)
    # 调用 _validate_foreign_key_relationships 完成当前阶段的外部交互或状态处理。
    _validate_foreign_key_relationships(connection, schema)
    # 调用 _validate_business_idempotency 完成当前阶段的外部交互或状态处理。
    _validate_business_idempotency(connection, schema)
    # 调用 _validate_money_precision 完成当前阶段的外部交互或状态处理。
    _validate_money_precision(connection, schema)


# 业务意图：执行 方法 main 对应的维护工具入口，处理输入并报告结果。
def main() -> int:
    """执行 方法 main 对应的维护工具入口，处理输入并报告结果。"""
    # 调用 validate_static_release 获取 static_errors，供后续业务分支继续处理。
    static_errors = validate_static_release()
    # 根据 static_errors 选择对应业务分支。
    if static_errors:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("static release validation failed:\n" + "\n".join(static_errors))

    # 调用 read_text 获取 full_source，供后续业务分支继续处理。
    full_source = FULL_DDL.read_text(encoding="utf-8")
    # 调用 read_text 获取 production_source，供后续业务分支继续处理。
    production_source = PRODUCTION_SEED.read_text(encoding="utf-8")
    # 调用 parse_sql 获取 parsed_release，供后续业务分支继续处理。
    parsed_release = parse_sql(full_source)
    # 调用 validate_foreign_key_targets 获取 foreign_key_target_errors，供后续业务分支继续处理。
    foreign_key_target_errors = validate_foreign_key_targets(
        parsed_release,
        source="release SQL",
    )
    # 根据 foreign_key_target_errors 选择对应业务分支。
    if foreign_key_target_errors:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError(
            "release foreign-key candidate-key validation failed:\n" + "\n".join(foreign_key_target_errors)
        )
    # 调用 set 获取 expected_tables，供后续业务分支继续处理。
    expected_tables = set(parsed_release)
    # 调用 inserted_tables 获取 production_tables，供后续业务分支继续处理。
    production_tables = inserted_tables(production_source)

    # 准备 schema，作为当前流程的中间状态或输出数据。
    schema = f"{TEMP_SCHEMA_PREFIX}{uuid.uuid4().hex[:12]}"
    # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
    _require_safe_schema(schema)
    # 调用 mysql_client 获取 executable，供后续业务分支继续处理。
    executable = mysql_client()
    # 调用 connect 获取 connection，供后续业务分支继续处理。
    connection = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        charset="utf8mb4",
        autocommit=True,
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _assert_schema_absent 完成当前阶段的外部交互或状态处理。
        _assert_schema_absent(connection, schema)
        # 调用 rewrite_release_database 获取 full，供后续业务分支继续处理。
        full = rewrite_release_database(full_source, schema)
        # 调用 rewrite_release_database 获取 production，供后续业务分支继续处理。
        production = rewrite_release_database(production_source, schema)

        # 调用 run_sql 完成当前阶段的外部交互或状态处理。
        run_sql(executable, full)
        # 调用 run_sql 获取 rerun，供后续业务分支继续处理。
        rerun = run_sql(executable, full, expect_success=False)
        # 准备 rerun_output，作为当前流程的中间状态或输出数据。
        rerun_output = f"{rerun.stdout}\n{rerun.stderr}"
        # 根据 'requires an empty schema' not in rerun_output 选择对应业务分支。
        if "requires an empty schema" not in rerun_output:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("full DDL rerun did not fail at the empty-schema guard")

        # 调用 run_sql 完成当前阶段的外部交互或状态处理。
        run_sql(executable, production)
        # 调用 table_snapshots 获取 production_first，供后续业务分支继续处理。
        production_first = table_snapshots(connection, schema, production_tables)
        # 调用 run_sql 完成当前阶段的外部交互或状态处理。
        run_sql(executable, production)
        # 调用 table_snapshots 获取 production_second，供后续业务分支继续处理。
        production_second = table_snapshots(connection, schema, production_tables)
        # 调用 assert_idempotent_snapshots 完成当前阶段的外部交互或状态处理。
        assert_idempotent_snapshots(
            production_first,
            production_second,
            label="production seed",
        )

        # 调用 validate_queries 完成当前阶段的外部交互或状态处理。
        validate_queries(connection, schema, expected_tables)
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print(f"Disposable MySQL 8/9 release validation passed ({schema})")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
        _require_safe_schema(schema)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with connection.cursor() as cursor:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            cursor.execute(f"DROP DATABASE IF EXISTS `{schema}`")
        # 调用 close 完成当前阶段的外部交互或状态处理。
        connection.close()


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SystemExit(main())
