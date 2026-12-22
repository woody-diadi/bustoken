"""Render the full MySQL install script from canonical domain metadata."""

# 模块说明：实现 render_schema 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 render_schema 使用标准接口完成其职责
import argparse

# 装配 Path 依赖，使 render_schema 使用标准接口完成其职责
from pathlib import Path

# 装配 sys 依赖，使 render_schema 使用标准接口完成其职责
import sys

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import DateTime, MetaData, UniqueConstraint

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects import mysql

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.schema import CreateIndex, CreateTable


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
# 根据 str(PROJECT_ROOT) not in sys.path 选择对应业务分支。
if str(PROJECT_ROOT) not in sys.path:
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    sys.path.insert(0, str(PROJECT_ROOT))

# 复用共享边界 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models  # noqa: E402

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base  # noqa: E402

# 复用共享边界 tools.quota_eq_be00_contract，避免在本模块复制其规则
from tools.quota_eq_be00_contract import TARGET_SCHEMA_CONTRACTS  # noqa: E402

# 复用共享边界 tools.schema_comments_zh，避免在本模块复制其规则
from tools.schema_comments_zh import apply_schema_comments_zh  # noqa: E402


# 准备 OUTPUT，作为当前流程的中间状态或输出数据。
OUTPUT = PROJECT_ROOT / "docs/sql/full/initial_schema.sql"
# 准备 DATABASE_NAME，作为当前流程的中间状态或输出数据。
DATABASE_NAME = "tokenplatform"
# 准备 TARGET_TABLE_ORDER，作为当前流程的中间状态或输出数据。
TARGET_TABLE_ORDER = {contract.table: contract.order for contract in TARGET_SCHEMA_CONTRACTS}


# 业务意图：为维护工具提供 方法 _constraint_sort_key 的输入处理、校验或结果生成。
def _constraint_sort_key(constraint) -> tuple[object, ...]:
    """为维护工具提供 方法 _constraint_sort_key 的输入处理、校验或结果生成。"""
    # 调用 tuple 获取 columns，供后续业务分支继续处理。
    columns = tuple(column.name for column in getattr(constraint, "columns", ()))
    # 调用 tuple 获取 remote，供后续业务分支继续处理。
    remote = tuple(element.target_fullname for element in getattr(constraint, "elements", ()))
    # 调用 str 获取 sqltext，供后续业务分支继续处理。
    sqltext = str(getattr(constraint, "sqltext", ""))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        constraint.__class__.__name__,
        constraint.name or "",
        columns,
        remote,
        sqltext,
    )


# 业务意图：Remove hash-seed-dependent constraint ordering from SQLAlchemy clones.
def _stabilize_constraint_order(metadata: MetaData) -> None:
    """Remove hash-seed-dependent constraint ordering from SQLAlchemy clones."""

    # 遍历 metadata.tables.values()，逐项执行当前集合的处理逻辑。
    for table in metadata.tables.values():
        # 调用 sorted 获取 constraints，供后续业务分支继续处理。
        constraints = sorted(table.constraints, key=_constraint_sort_key)
        # 遍历 enumerate(constraints)，逐项执行当前集合的处理逻辑。
        for order, constraint in enumerate(constraints):
            # ``CreateTable`` renders ``Table._sorted_constraints``, which is
            # ordered by this SQLAlchemy creation marker. ``to_metadata()``
            # otherwise recreates constraints by iterating a set, so two fresh
            # Python processes can produce byte-different release artifacts.
            constraint._creation_order = order


# 业务意图：Clone the single domain registry into deterministic release metadata.
def target_metadata() -> MetaData:
    """Clone the single domain registry into deterministic release metadata."""

    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 MetaData 获取 target，供后续业务分支继续处理。
    target = MetaData()
    # 遍历 sorted(Base.metadata.tables)，逐项执行当前集合的处理逻辑。
    for table_name in sorted(Base.metadata.tables):
        # 调用 to_metadata 完成当前阶段的外部交互或状态处理。
        Base.metadata.tables[table_name].to_metadata(target)

    # OAuth authorization flows are enterprise-only and bind their initiating user
    # through (id, enterprise_id). The retained users.id primary key is already
    # globally unique; this redundant key makes that ownership FK legal on
    # MySQL without changing user identity semantics.
    users = target.tables["users"]
    # 调用 append_constraint 完成当前阶段的外部交互或状态处理。
    users.append_constraint(
        UniqueConstraint(
            users.c.id,
            users.c.enterprise_id,
            name="uq_users_id_enterprise",
        )
    )

    # The physical baseline standardizes timestamp precision.
    for table in target.tables.values():
        # 遍历 table.columns，逐项执行当前集合的处理逻辑。
        for column in table.columns:
            # 根据 isinstance(column.type, DateTime) 选择对应业务分支。
            if isinstance(column.type, DateTime):
                # 调用 DATETIME 获取 column.type，供后续业务分支继续处理。
                column.type = mysql.DATETIME(fsp=6)

    # Resolve every FK now so an accidentally excluded dependency fails before
    # any SQL artifact is written.
    for table in target.tables.values():
        # 遍历 table.foreign_keys，逐项执行当前集合的处理逻辑。
        for foreign_key in table.foreign_keys:
            # 准备 _，作为当前流程的中间状态或输出数据。
            _ = foreign_key.column
    # 调用 _stabilize_constraint_order 完成当前阶段的外部交互或状态处理。
    _stabilize_constraint_order(target)
    # Attach Chinese table/column comments for the release SQL artifact.
    apply_schema_comments_zh(target)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return target


# 业务意图：为维护工具提供 方法 _mysql_statement 的输入处理、校验或结果生成。
def _mysql_statement(value: object) -> str:
    """为维护工具提供 方法 _mysql_statement 的输入处理、校验或结果生成。"""
    # 调用 strip 获取 compiled，供后续业务分支继续处理。
    compiled = str(value.compile(dialect=mysql.dialect())).strip()
    # MySQL 9 rejects ``DEFAULT now()`` for microsecond ``DATETIME(6)`` in
    # strict mode.  SQLAlchemy emits that spelling for ``func.now()`` even
    # though the portable release form is ``CURRENT_TIMESTAMP(6)``.
    compiled = compiled.replace(
        "DEFAULT now()",
        "DEFAULT CURRENT_TIMESTAMP(6)",
    )
    # SQLAlchemy's MySQL compiler emits one space after the comma on many
    # multi-line CREATE TABLE rows. Keep the checked-in release artifact
    # byte-stable and compatible with Git whitespace gates.
    return "\n".join(line.rstrip() for line in compiled.splitlines())


# 业务意图：为维护工具提供 方法 _create_table_sql 的输入处理、校验或结果生成。
def _create_table_sql(table, inline_foreign_keys) -> str:
    """为维护工具提供 方法 _create_table_sql 的输入处理、校验或结果生成。"""
    # 调用 _mysql_statement 获取 statement，供后续业务分支继续处理。
    statement = _mysql_statement(
        CreateTable(
            table,
            include_foreign_key_constraints=inline_foreign_keys,
        )
    )
    # SQLAlchemy emits ")COMMENT='...'" without a space; normalize for readability.
    if ")COMMENT=" in statement:
        # 调用 replace 获取 statement，供后续业务分支继续处理。
        statement = statement.replace(")COMMENT=", ") COMMENT=", 1)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"{statement} ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;"


# 业务意图：为维护工具提供 方法 _foreign_key_sort_key 的输入处理、校验或结果生成。
def _foreign_key_sort_key(constraint) -> tuple[object, ...]:
    """为维护工具提供 方法 _foreign_key_sort_key 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        constraint.table.name,
        constraint.name or "",
        tuple(element.parent.name for element in constraint.elements),
        tuple(element.target_fullname for element in constraint.elements),
    )


# 业务意图：为维护工具提供 方法 _table_sort_key 的输入处理、校验或结果生成。
def _table_sort_key(table) -> tuple[int, int, str]:
    """为维护工具提供 方法 _table_sort_key 的输入处理、校验或结果生成。"""
    # 调用 get 获取 target_order，供后续业务分支继续处理。
    target_order = TARGET_TABLE_ORDER.get(table.name)
    # 根据 target_order is None 选择对应业务分支。
    if target_order is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (0, 0, table.name)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (1, target_order, table.name)


# 业务意图：为维护工具提供 方法 render 的输入处理、校验或结果生成。
def render(metadata: MetaData) -> str:
    """为维护工具提供 方法 render 的输入处理、校验或结果生成。"""
    # 准备 lines，作为当前流程的中间状态或输出数据。
    lines = [
        "-- ============================================================",
        "-- Bustoken Accounting 全量数据库初始化脚本",
        "-- 唯一基线: initial_schema | MySQL 8.0+/9.0 | utf8mb4",
        "-- 由 tools/render_schema.py 从目标 metadata 确定性生成。",
        "-- 中文表/字段注释: tools/schema_comments_zh.py（模型 comment 优先）。",
        "-- 此脚本只允许在空 schema 执行; 业务种子与 Demo 数据分离。",
        "-- ============================================================",
        "",
        "SET NAMES utf8mb4;",
        "SET time_zone = '+00:00';",
        f"CREATE DATABASE IF NOT EXISTS `{DATABASE_NAME}`",
        "  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;",
        f"USE `{DATABASE_NAME}`;",
        "",
        "DROP PROCEDURE IF EXISTS `_bustoken_require_empty_schema`;",
        "DELIMITER $$",
        "CREATE PROCEDURE `_bustoken_require_empty_schema`()",
        "BEGIN",
        "  IF EXISTS (",
        "    SELECT 1 FROM information_schema.tables",
        f"    WHERE table_schema = '{DATABASE_NAME}'",
        "  ) THEN",
        "    SIGNAL SQLSTATE '45000'",
        "      SET MESSAGE_TEXT = 'initial_schema requires an empty schema';",
        "  END IF;",
        "END$$",
        "DELIMITER ;",
        "CALL `_bustoken_require_empty_schema`();",
        "DROP PROCEDURE `_bustoken_require_empty_schema`;",
        "",
        "SET FOREIGN_KEY_CHECKS = 0;",
        "",
    ]

    # 遍历 sorted(metadata.tables.values(), key=_table_sort_key)，逐项执行当前集合的处理逻辑。
    for table in sorted(metadata.tables.values(), key=_table_sort_key):
        # 调用 sorted 获取 inline_foreign_keys，供后续业务分支继续处理。
        inline_foreign_keys = sorted(
            table.foreign_key_constraints,
            key=_foreign_key_sort_key,
        )
        # 调用 append 完成当前阶段的外部交互或状态处理。
        lines.append(_create_table_sql(table, inline_foreign_keys))
        # 调用 append 完成当前阶段的外部交互或状态处理。
        lines.append("")

    # SQLAlchemy's ``CreateTable`` deliberately omits standalone ``Index``
    # objects.  Emit every explicit ORM index after tables/foreign keys so the
    # release artifact matches online query and scheduler access paths.
    for table in sorted(metadata.tables.values(), key=lambda item: item.name):
        # 遍历 sorted(table.indexes, key=lambda item: item.name or '')，逐项执行当前集合的处理逻辑。
        for index in sorted(table.indexes, key=lambda item: item.name or ""):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            lines.append(f"{_mysql_statement(CreateIndex(index))};")
    # 调用 append 完成当前阶段的外部交互或状态处理。
    lines.append("")
    # 调用 append 完成当前阶段的外部交互或状态处理。
    lines.append("SET FOREIGN_KEY_CHECKS = 1;")
    # 调用 append 完成当前阶段的外部交互或状态处理。
    lines.append("")

    # 调用 extend 完成当前阶段的外部交互或状态处理。
    lines.extend(
        [
            f"SELECT 'initial_schema installed: {len(metadata.tables)} application tables' AS status;",
            "",
        ]
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "\n".join(lines)


# 业务意图：执行 方法 main 对应的维护工具入口，处理输入并报告结果。
def schema_contract(sql: str) -> str:
    """Compare executable SQL while preserving existing standalone documentation."""
    # 只忽略独立 -- 说明和空行；字段 COMMENT、字符串及可执行注释仍严格比较。
    return "\n".join(line for line in sql.splitlines() if line.strip() and not line.lstrip().startswith("-- "))


def main(argv: list[str] | None = None) -> int:
    """执行 方法 main 对应的维护工具入口，处理输入并报告结果。"""
    # 调用 target_metadata 获取 metadata，供后续业务分支继续处理。
    # 检查模式必须只读，不能先重写 SQL 再宣布一致。
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--check", action="store_true")
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args(argv)
    # 经 target_metadata 取得 metadata，供 main 后续步骤使用
    metadata = target_metadata()
    # 调用 render 获取 sql，供后续业务分支继续处理。
    sql = render(metadata)
    # 依据 args.check 区分处理路径，保证 main 只执行适用分支
    if args.check:
        # 依据 OUTPUT.is_file、schema_contract、sql、OUTPUT.read_text 区分处理路径，保证 main 只执行适用分支
        if not OUTPUT.is_file() or schema_contract(OUTPUT.read_text(encoding="utf-8")) != schema_contract(sql):
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print("initial_schema.sql is stale; regenerate it with tools/render_schema.py")
            # 将 此分支约定的值 交还调用方，作为 main 的处理结果
            return 1
        # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
        print("Release schema matches ORM metadata")
        # 将 此分支约定的值 交还调用方，作为 main 的处理结果
        return 0
    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    OUTPUT.write_text(sql, encoding="utf-8", newline="\n")
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print(f"Rendered {OUTPUT.relative_to(PROJECT_ROOT)} ({len(metadata.tables)} application tables)")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return 0


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SystemExit(main())
