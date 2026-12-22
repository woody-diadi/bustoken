"""Compare the release MySQL DDL with the combined accounting metadata.

The comparison is deliberately structural and bidirectional: release SQL may
neither omit nor invent tables, column types/defaults/nullability, primary or
unique constraints, checks, indexes, or foreign keys. Composite foreign keys
retain the complete ordered local and remote column tuples.
"""

# 模块说明：实现 schema_diff 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 schema_diff 使用标准接口完成其职责
import argparse

# 装配 dataclass, field 依赖，使 schema_diff 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 Path 依赖，使 schema_diff 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 schema_diff 使用标准接口完成其职责
import re

# 装配 sys 依赖，使 schema_diff 使用标准接口完成其职责
import sys

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import CheckConstraint, PrimaryKeyConstraint, UniqueConstraint

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects import mysql

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.schema import CreateColumn


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
# 根据 str(PROJECT_ROOT) not in sys.path 选择对应业务分支。
if str(PROJECT_ROOT) not in sys.path:
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    sys.path.insert(0, str(PROJECT_ROOT))

# 复用共享边界 tools.render_schema，避免在本模块复制其规则
from tools.render_schema import target_metadata  # noqa: E402


# 准备 FULL_DDL，作为当前流程的中间状态或输出数据。
FULL_DDL = PROJECT_ROOT / "docs/sql/full/initial_schema.sql"

# 准备 IDENTIFIER，作为当前流程的中间状态或输出数据。
IDENTIFIER = r"(?:`(?:``|[^`])+`|[A-Za-z_][A-Za-z0-9_]*)"
# 调用 compile 获取 CREATE_TABLE_RE，供后续业务分支继续处理。
CREATE_TABLE_RE = re.compile(
    rf"^\s*CREATE\s+(?:TEMPORARY\s+)?TABLE"
    rf"(?:\s+IF\s+NOT\s+EXISTS)?\s+(?P<name>{IDENTIFIER})\s*(?P<open>\()",
    re.IGNORECASE | re.DOTALL,
)
# 调用 compile 获取 COLUMN_RE，供后续业务分支继续处理。
COLUMN_RE = re.compile(
    rf"^(?P<name>{IDENTIFIER})\s+(?P<definition>.+)$",
    re.IGNORECASE | re.DOTALL,
)
# 调用 compile 获取 UNIQUE_RE，供后续业务分支继续处理。
UNIQUE_RE = re.compile(
    rf"^(?:CONSTRAINT\s+{IDENTIFIER}\s+)?UNIQUE"
    rf"(?:\s+(?:KEY|INDEX))?(?:\s+{IDENTIFIER})?\s*\((?P<columns>.+)\)$",
    re.IGNORECASE | re.DOTALL,
)
# 调用 compile 获取 INDEX_RE，供后续业务分支继续处理。
INDEX_RE = re.compile(
    rf"^(?:KEY|INDEX)\s+{IDENTIFIER}\s*\((?P<columns>.+)\)"
    r"(?:\s+USING\s+[A-Za-z_][A-Za-z0-9_]*)?$",
    re.IGNORECASE | re.DOTALL,
)
# 调用 compile 获取 FOREIGN_KEY_RE，供后续业务分支继续处理。
FOREIGN_KEY_RE = re.compile(
    r"FOREIGN\s+KEY\s*\((?P<columns>[^)]+)\)\s+"
    rf"REFERENCES\s+(?P<table>{IDENTIFIER})\s*\((?P<remote_columns>[^)]+)\)",
    re.IGNORECASE | re.DOTALL,
)
# 调用 compile 获取 PRIMARY_KEY_RE，供后续业务分支继续处理。
PRIMARY_KEY_RE = re.compile(
    rf"^(?:CONSTRAINT\s+{IDENTIFIER}\s+)?PRIMARY\s+KEY\s*\((?P<columns>.+)\)$",
    re.IGNORECASE | re.DOTALL,
)
# 调用 compile 获取 CHECK_RE，供后续业务分支继续处理。
CHECK_RE = re.compile(
    rf"^(?:CONSTRAINT\s+{IDENTIFIER}\s+)?CHECK\s*\((?P<expression>.*)\)"
    r"(?:\s+(?:NOT\s+)?ENFORCED)?$",
    re.IGNORECASE | re.DOTALL,
)
# 调用 compile 获取 ALTER_TABLE_RE，供后续业务分支继续处理。
ALTER_TABLE_RE = re.compile(
    rf"^\s*ALTER\s+TABLE\s+(?P<name>{IDENTIFIER})\s+(?P<body>.*)$",
    re.IGNORECASE | re.DOTALL,
)
# 调用 compile 获取 CREATE_INDEX_RE，供后续业务分支继续处理。
CREATE_INDEX_RE = re.compile(
    rf"^\s*CREATE\s+(?P<unique>UNIQUE\s+)?INDEX\s+{IDENTIFIER}\s+"
    rf"ON\s+(?P<table>{IDENTIFIER})\s*(?P<open>\()",
    re.IGNORECASE | re.DOTALL,
)

# 准备 ForeignKeyShape，作为当前流程的中间状态或输出数据。
ForeignKeyShape = tuple[tuple[str, ...], str, tuple[str, ...]]


# 业务意图：Release-relevant structure for one table.
@dataclass
class SqlTable:
    """Release-relevant structure for one table."""

    # 调用 field 获取 columns，供后续业务分支继续处理。
    columns: dict[str, str] = field(default_factory=dict)
    # 准备 primary_key，作为当前流程的中间状态或输出数据。
    primary_key: tuple[str, ...] = ()
    # 调用 field 获取 unique_constraints，供后续业务分支继续处理。
    unique_constraints: set[tuple[str, ...]] = field(default_factory=set)
    # 调用 field 获取 checks，供后续业务分支继续处理。
    checks: set[str] = field(default_factory=set)
    # 调用 field 获取 indexes，供后续业务分支继续处理。
    indexes: set[tuple[str, ...]] = field(default_factory=set)
    # 调用 field 获取 foreign_keys，供后续业务分支继续处理。
    foreign_keys: set[ForeignKeyShape] = field(default_factory=set)


# 业务意图：Split a CREATE/ALTER body on commas outside quotes and parentheses.
def split_definitions(body: str) -> list[str]:
    """Split a CREATE/ALTER body on commas outside quotes and parentheses."""

    # 准备 definitions，作为当前流程的中间状态或输出数据。
    definitions: list[str] = []
    # 准备 start，作为当前流程的中间状态或输出数据。
    start = 0
    # 准备 depth，作为当前流程的中间状态或输出数据。
    depth = 0
    # 准备 quote，作为当前流程的中间状态或输出数据。
    quote: str | None = None
    # 准备 escaped，作为当前流程的中间状态或输出数据。
    escaped = False
    # 遍历 enumerate(body)，逐项执行当前集合的处理逻辑。
    for index, char in enumerate(body):
        # 根据 escaped 选择对应业务分支。
        if escaped:
            # 准备 escaped，作为当前流程的中间状态或输出数据。
            escaped = False
            # 根据当前条件调整循环控制流。
            continue
        # 根据 char == '\\' and quote 选择对应业务分支。
        if char == "\\" and quote:
            # 准备 escaped，作为当前流程的中间状态或输出数据。
            escaped = True
            # 根据当前条件调整循环控制流。
            continue
        # 根据 quote 选择对应业务分支。
        if quote:
            # 根据 char == quote 选择对应业务分支。
            if char == quote:
                # 根据 index + 1 < len(body) and body[index + 1] == quote 选择对应业务分支。
                if index + 1 < len(body) and body[index + 1] == quote:
                    # 准备 escaped，作为当前流程的中间状态或输出数据。
                    escaped = True
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:
                    # 准备 quote，作为当前流程的中间状态或输出数据。
                    quote = None
            # 根据当前条件调整循环控制流。
            continue
        # 根据 char in {"'", '"', '`'} 选择对应业务分支。
        if char in {"'", '"', "`"}:
            # 准备 quote，作为当前流程的中间状态或输出数据。
            quote = char
        # 根据 char == '(' 选择对应业务分支。
        elif char == "(":
            # 准备 depth，作为当前流程的中间状态或输出数据。
            depth += 1
        # 根据 char == ')' 选择对应业务分支。
        elif char == ")":
            # 准备 depth，作为当前流程的中间状态或输出数据。
            depth -= 1
            # 根据 depth < 0 选择对应业务分支。
            if depth < 0:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("unbalanced closing parenthesis in SQL definition")
        # 根据 char == ',' and depth == 0 选择对应业务分支。
        elif char == "," and depth == 0:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            definitions.append(body[start:index].strip())
            # 准备 start，作为当前流程的中间状态或输出数据。
            start = index + 1
    # 根据 quote 选择对应业务分支。
    if quote:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("unterminated quoted value in SQL definition")
    # 根据 depth 选择对应业务分支。
    if depth:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("unbalanced parenthesis in SQL definition")
    # 调用 append 完成当前阶段的外部交互或状态处理。
    definitions.append(body[start:].strip())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [definition for definition in definitions if definition]


# 业务意图：为维护工具提供 方法 _identifier 的输入处理、校验或结果生成。
def _identifier(value: str) -> str:
    """为维护工具提供 方法 _identifier 的输入处理、校验或结果生成。"""
    # 根据 value.startswith('`') and value.endswith('`') 选择对应业务分支。
    if value.startswith("`") and value.endswith("`"):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value[1:-1].replace("``", "`")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：Return the first offset after one SQL string or quoted identifier.
def _quoted_end(value: str, start: int) -> int:
    """Return the first offset after one SQL string or quoted identifier."""

    # 准备 quote，作为当前流程的中间状态或输出数据。
    quote = value[start]
    # 准备 index，作为当前流程的中间状态或输出数据。
    index = start + 1
    # 持续处理当前状态，直到业务退出条件成立。
    while index < len(value):
        # 准备 char，作为当前流程的中间状态或输出数据。
        char = value[index]
        # 根据 char == '\\' and quote in {"'", '"'} 选择对应业务分支。
        if char == "\\" and quote in {"'", '"'}:
            # 准备 index，作为当前流程的中间状态或输出数据。
            index += 2
            # 根据当前条件调整循环控制流。
            continue
        # 根据 char == quote 选择对应业务分支。
        if char == quote:
            # 根据 index + 1 < len(value) and value[index + 1] == quote 选择对应业务分支。
            if index + 1 < len(value) and value[index + 1] == quote:
                # 准备 index，作为当前流程的中间状态或输出数据。
                index += 2
                # 根据当前条件调整循环控制流。
                continue
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return index + 1
        # 准备 index，作为当前流程的中间状态或输出数据。
        index += 1
    # 显式终止当前流程并向上层传递可识别的错误。
    raise ValueError("unterminated quoted value in SQL")


# 业务意图：Remove real SQL comments without touching comment markers in literals.
def _strip_sql_comments(value: str) -> str:
    """Remove real SQL comments without touching comment markers in literals."""

    # 准备 output，作为当前流程的中间状态或输出数据。
    output: list[str] = []
    # 准备 index，作为当前流程的中间状态或输出数据。
    index = 0
    # 持续处理当前状态，直到业务退出条件成立。
    while index < len(value):
        # 准备 char，作为当前流程的中间状态或输出数据。
        char = value[index]
        # 根据 char in {"'", '"', '`'} 选择对应业务分支。
        if char in {"'", '"', "`"}:
            # 调用 _quoted_end 获取 end，供后续业务分支继续处理。
            end = _quoted_end(value, index)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            output.append(value[index:end])
            # 准备 index，作为当前流程的中间状态或输出数据。
            index = end
            # 根据当前条件调整循环控制流。
            continue
        # 根据 value.startswith('/*', index) 选择对应业务分支。
        if value.startswith("/*", index):
            # 调用 find 获取 end，供后续业务分支继续处理。
            end = value.find("*/", index + 2)
            # 根据 end < 0 选择对应业务分支。
            if end < 0:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("unterminated block comment in SQL")
            # 调用 append 完成当前阶段的外部交互或状态处理。
            output.append(" ")
            # 准备 index，作为当前流程的中间状态或输出数据。
            index = end + 2
            # 根据当前条件调整循环控制流。
            continue
        # 根据 char == '号' 选择对应业务分支。
        if char == "#":
            # 调用 find 获取 end，供后续业务分支继续处理。
            end = value.find("\n", index + 1)
            # 根据 end < 0 选择对应业务分支。
            if end < 0:
                # 根据当前条件调整循环控制流。
                break
            # 调用 append 完成当前阶段的外部交互或状态处理。
            output.append("\n")
            # 准备 index，作为当前流程的中间状态或输出数据。
            index = end + 1
            # 根据当前条件调整循环控制流。
            continue
        # 根据 value.startswith('--', index) and (index + 2 == len(value) or value[index + 2].is… 选择对应业务分支。
        if value.startswith("--", index) and (index + 2 == len(value) or value[index + 2].isspace()):
            # 调用 find 获取 end，供后续业务分支继续处理。
            end = value.find("\n", index + 2)
            # 根据 end < 0 选择对应业务分支。
            if end < 0:
                # 根据当前条件调整循环控制流。
                break
            # 调用 append 完成当前阶段的外部交互或状态处理。
            output.append("\n")
            # 准备 index，作为当前流程的中间状态或输出数据。
            index = end + 1
            # 根据当前条件调整循环控制流。
            continue
        # 调用 append 完成当前阶段的外部交互或状态处理。
        output.append(char)
        # 准备 index，作为当前流程的中间状态或输出数据。
        index += 1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "".join(output)


# 业务意图：Split on statement terminators outside strings and identifiers.
def _split_sql_statements(value: str) -> list[str]:
    """Split on statement terminators outside strings and identifiers."""

    # 调用 _strip_sql_comments 获取 value，供后续业务分支继续处理。
    value = _strip_sql_comments(value)
    # 准备 statements，作为当前流程的中间状态或输出数据。
    statements: list[str] = []
    # 准备 start，作为当前流程的中间状态或输出数据。
    start = 0
    # 准备 index，作为当前流程的中间状态或输出数据。
    index = 0
    # 持续处理当前状态，直到业务退出条件成立。
    while index < len(value):
        # 准备 char，作为当前流程的中间状态或输出数据。
        char = value[index]
        # 根据 char in {"'", '"', '`'} 选择对应业务分支。
        if char in {"'", '"', "`"}:
            # 调用 _quoted_end 获取 index，供后续业务分支继续处理。
            index = _quoted_end(value, index)
            # 根据当前条件调整循环控制流。
            continue
        # 根据 char == ';' 选择对应业务分支。
        if char == ";":
            # 调用 strip 获取 statement，供后续业务分支继续处理。
            statement = value[start:index].strip()
            # 根据 statement 选择对应业务分支。
            if statement:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                statements.append(statement)
            # 准备 start，作为当前流程的中间状态或输出数据。
            start = index + 1
        # 准备 index，作为当前流程的中间状态或输出数据。
        index += 1
    # 调用 strip 获取 trailing，供后续业务分支继续处理。
    trailing = value[start:].strip()
    # 根据 trailing 选择对应业务分支。
    if trailing:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        statements.append(trailing)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return statements


# 业务意图：Find a balanced closing parenthesis while respecting SQL literals.
def _matching_parenthesis(value: str, start: int) -> int:
    """Find a balanced closing parenthesis while respecting SQL literals."""

    # 根据 start >= len(value) or value[start] != '(' 选择对应业务分支。
    if start >= len(value) or value[start] != "(":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("SQL parenthesis scan did not start at an opening parenthesis")
    # 准备 depth，作为当前流程的中间状态或输出数据。
    depth = 0
    # 准备 index，作为当前流程的中间状态或输出数据。
    index = start
    # 持续处理当前状态，直到业务退出条件成立。
    while index < len(value):
        # 准备 char，作为当前流程的中间状态或输出数据。
        char = value[index]
        # 根据 char in {"'", '"', '`'} 选择对应业务分支。
        if char in {"'", '"', "`"}:
            # 调用 _quoted_end 获取 index，供后续业务分支继续处理。
            index = _quoted_end(value, index)
            # 根据当前条件调整循环控制流。
            continue
        # 根据 char == '(' 选择对应业务分支。
        if char == "(":
            # 准备 depth，作为当前流程的中间状态或输出数据。
            depth += 1
        # 根据 char == ')' 选择对应业务分支。
        elif char == ")":
            # 准备 depth，作为当前流程的中间状态或输出数据。
            depth -= 1
            # 根据 depth == 0 选择对应业务分支。
            if depth == 0:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return index
            # 根据 depth < 0 选择对应业务分支。
            if depth < 0:
                # 根据当前条件调整循环控制流。
                break
        # 准备 index，作为当前流程的中间状态或输出数据。
        index += 1
    # 显式终止当前流程并向上层传递可识别的错误。
    raise ValueError("unbalanced parenthesis in SQL statement")


# 业务意图：Normalize insignificant renderer/parser whitespace and identifier quoting.
def _canonical_sql(value: str, *, normalize_column_defaults: bool = False) -> str:
    """Normalize insignificant renderer/parser whitespace and identifier quoting."""

    # 准备 protected，作为当前流程的中间状态或输出数据。
    protected: dict[str, str] = {}
    # 准备 unquoted，作为当前流程的中间状态或输出数据。
    unquoted: list[str] = []
    # 准备 index，作为当前流程的中间状态或输出数据。
    index = 0
    # 持续处理当前状态，直到业务退出条件成立。
    while index < len(value):
        # 准备 char，作为当前流程的中间状态或输出数据。
        char = value[index]
        # 根据 char in {"'", '"'} 选择对应业务分支。
        if char in {"'", '"'}:
            # 调用 _quoted_end 获取 end，供后续业务分支继续处理。
            end = _quoted_end(value, index)
            # 准备 marker，作为当前流程的中间状态或输出数据。
            marker = f"\x00literal{len(protected)}\x00"
            # 准备 protected[marker]，作为当前流程的中间状态或输出数据。
            protected[marker] = value[index:end]
            # 调用 append 完成当前阶段的外部交互或状态处理。
            unquoted.append(marker)
            # 准备 index，作为当前流程的中间状态或输出数据。
            index = end
            # 根据当前条件调整循环控制流。
            continue
        # 根据 char == '`' 选择对应业务分支。
        if char == "`":
            # 调用 _quoted_end 获取 end，供后续业务分支继续处理。
            end = _quoted_end(value, index)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            unquoted.append(_identifier(value[index:end]).lower())
            # 准备 index，作为当前流程的中间状态或输出数据。
            index = end
            # 根据当前条件调整循环控制流。
            continue
        # 调用 append 完成当前阶段的外部交互或状态处理。
        unquoted.append(char.lower())
        # 准备 index，作为当前流程的中间状态或输出数据。
        index += 1

    # 调用 join 获取 normalized，供后续业务分支继续处理。
    normalized = "".join(unquoted)
    # 调用 lower 获取 normalized，供后续业务分支继续处理。
    normalized = re.sub(r"\s+", " ", normalized).strip().lower()
    # 调用 sub 获取 normalized，供后续业务分支继续处理。
    normalized = re.sub(r"\s*([(),=<>+\-*/])\s*", r"\1", normalized)
    # 根据 normalize_column_defaults 选择对应业务分支。
    if normalize_column_defaults:
        # 调用 sub 获取 normalized，供后续业务分支继续处理。
        normalized = re.sub(
            r"\bdefault\s*\(?now\(\)\)?",
            "default current_timestamp(6)",
            normalized,
        )
    # 遍历 protected.items()，逐项执行当前集合的处理逻辑。
    for marker, literal in protected.items():
        # 调用 replace 获取 normalized，供后续业务分支继续处理。
        normalized = normalized.replace(marker, literal)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized


# 业务意图：为维护工具提供 方法 _canonical_column_definition 的输入处理、校验或结果生成。
def _canonical_column_definition(value: str) -> str:
    """为维护工具提供 方法 _canonical_column_definition 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _canonical_sql(value, normalize_column_defaults=True)


# 业务意图：Return ordered quoted or unquoted column names from an index/FK list.
def parse_column_names(value: str) -> tuple[str, ...]:
    """Return ordered quoted or unquoted column names from an index/FK list."""

    # 准备 columns，作为当前流程的中间状态或输出数据。
    columns: list[str] = []
    # 遍历 split_definitions(value)，逐项执行当前集合的处理逻辑。
    for definition in split_definitions(value):
        # 调用 match 获取 match，供后续业务分支继续处理。
        match = re.match(rf"^\s*(?P<name>{IDENTIFIER})", definition)
        # 根据 match 选择对应业务分支。
        if match:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            columns.append(_identifier(match.group("name")))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return tuple(columns)


# 业务意图：解析或读取 方法 _parse_foreign_keys 所需的输入，并整理为后续校验使用的值。
def _parse_foreign_keys(value: str) -> set[ForeignKeyShape]:
    """解析或读取 方法 _parse_foreign_keys 所需的输入，并整理为后续校验使用的值。"""
    # 调用 set 获取 foreign_keys，供后续业务分支继续处理。
    foreign_keys: set[ForeignKeyShape] = set()
    # 遍历 FOREIGN_KEY_RE.finditer(value)，逐项执行当前集合的处理逻辑。
    for match in FOREIGN_KEY_RE.finditer(value):
        # 调用 parse_column_names 获取 local_columns，供后续业务分支继续处理。
        local_columns = parse_column_names(match.group("columns"))
        # 调用 parse_column_names 获取 remote_columns，供后续业务分支继续处理。
        remote_columns = parse_column_names(match.group("remote_columns"))
        # 根据 not local_columns or len(local_columns) != len(remote_columns) 选择对应业务分支。
        if not local_columns or len(local_columns) != len(remote_columns):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError(f"invalid foreign key column shape: {match.group(0)}")
        # 调用 add 完成当前阶段的外部交互或状态处理。
        foreign_keys.add((local_columns, _identifier(match.group("table")), remote_columns))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return foreign_keys


# 业务意图：解析或读取 方法 _parse_table_definition 所需的输入，并整理为后续校验使用的值。
def _parse_table_definition(table: SqlTable, definition: str) -> None:
    """解析或读取 方法 _parse_table_definition 所需的输入，并整理为后续校验使用的值。"""
    # 调用 sub 获取 definition，供后续业务分支继续处理。
    definition = re.sub(r"^ADD\s+", "", definition.strip(), flags=re.IGNORECASE)
    # 调用 sub 获取 definition，供后续业务分支继续处理。
    definition = re.sub(r"^COLUMN\s+", "", definition, flags=re.IGNORECASE)
    # 调用 sub 获取 definition，供后续业务分支继续处理。
    definition = re.sub(
        r"^IF\s+NOT\s+EXISTS\s+",
        "",
        definition,
        flags=re.IGNORECASE,
    )
    # 调用 upper 获取 first_word，供后续业务分支继续处理。
    first_word = definition.split(maxsplit=1)[0].strip("`").upper()
    # 准备 is_constraint，作为当前流程的中间状态或输出数据。
    is_constraint = not definition.startswith("`") and first_word in {
        "CHECK",
        "CONSTRAINT",
        "FOREIGN",
        "INDEX",
        "KEY",
        "PRIMARY",
        "UNIQUE",
    }
    # 准备 column_match，作为当前流程的中间状态或输出数据。
    column_match = None if is_constraint else COLUMN_RE.match(definition)
    # 根据 column_match 选择对应业务分支。
    if column_match:
        # 调用 _identifier 获取 name，供后续业务分支继续处理。
        name = _identifier(column_match.group("name"))
        # 调用 group 获取 column_definition，供后续业务分支继续处理。
        column_definition = column_match.group("definition")
        # 调用 _canonical_column_definition 获取 table.columns[name]，供后续业务分支继续处理。
        table.columns[name] = _canonical_column_definition(column_definition)
        # 根据 re.search('\\bUNIQUE\\b', column_definition, re.IGNORECASE) 选择对应业务分支。
        if re.search(r"\bUNIQUE\b", column_definition, re.IGNORECASE):
            # 调用 add 完成当前阶段的外部交互或状态处理。
            table.unique_constraints.add((name,))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return

    # 调用 match 获取 primary_match，供后续业务分支继续处理。
    primary_match = PRIMARY_KEY_RE.match(definition)
    # 根据 primary_match 选择对应业务分支。
    if primary_match:
        # 调用 parse_column_names 获取 table.primary_key，供后续业务分支继续处理。
        table.primary_key = parse_column_names(primary_match.group("columns"))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return

    # 调用 match 获取 unique_match，供后续业务分支继续处理。
    unique_match = UNIQUE_RE.match(definition)
    # 根据 unique_match 选择对应业务分支。
    if unique_match:
        # 调用 parse_column_names 获取 columns，供后续业务分支继续处理。
        columns = parse_column_names(unique_match.group("columns"))
        # 根据 columns 选择对应业务分支。
        if columns:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            table.unique_constraints.add(columns)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return

    # 调用 match 获取 check_match，供后续业务分支继续处理。
    check_match = CHECK_RE.match(definition)
    # 根据 check_match 选择对应业务分支。
    if check_match:
        # 调用 add 完成当前阶段的外部交互或状态处理。
        table.checks.add(_canonical_sql(check_match.group("expression")))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return

    # 调用 match 获取 index_match，供后续业务分支继续处理。
    index_match = INDEX_RE.match(definition)
    # 根据 index_match 选择对应业务分支。
    if index_match:
        # 调用 parse_column_names 获取 columns，供后续业务分支继续处理。
        columns = parse_column_names(index_match.group("columns"))
        # 根据 columns 选择对应业务分支。
        if columns:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            table.indexes.add(columns)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return

    # 调用 update 完成当前阶段的外部交互或状态处理。
    table.foreign_keys.update(_parse_foreign_keys(definition))


# 业务意图：Parse release DDL into the same structural contract used for metadata.
def parse_sql(sql: str) -> dict[str, SqlTable]:
    """Parse release DDL into the same structural contract used for metadata."""

    # 准备 tables，作为当前流程的中间状态或输出数据。
    tables: dict[str, SqlTable] = {}
    # 准备 deferred_alters，作为当前流程的中间状态或输出数据。
    deferred_alters: list[tuple[str, str]] = []
    # 准备 deferred_indexes，作为当前流程的中间状态或输出数据。
    deferred_indexes: list[tuple[str, bool, str]] = []
    # 遍历 _split_sql_statements(sql)，逐项执行当前集合的处理逻辑。
    for statement in _split_sql_statements(sql):
        # 调用 match 获取 create_table_match，供后续业务分支继续处理。
        create_table_match = CREATE_TABLE_RE.match(statement)
        # 根据 create_table_match 选择对应业务分支。
        if create_table_match:
            # 调用 start 获取 opening，供后续业务分支继续处理。
            opening = create_table_match.start("open")
            # 调用 _matching_parenthesis 获取 closing，供后续业务分支继续处理。
            closing = _matching_parenthesis(statement, opening)
            # 调用 SqlTable 获取 table，供后续业务分支继续处理。
            table = SqlTable()
            # 遍历 split_definitions(statement[opening + 1:closing])，逐项执行当前集合的处理逻辑。
            for definition in split_definitions(statement[opening + 1 : closing]):
                # 调用 _parse_table_definition 完成当前阶段的外部交互或状态处理。
                _parse_table_definition(table, definition)
            # 准备 tables[_identifier(create_table_match.group('name'))]，作为当前流程的中间状态或输出数据。
            tables[_identifier(create_table_match.group("name"))] = table
            # 根据当前条件调整循环控制流。
            continue

        # 调用 match 获取 alter_match，供后续业务分支继续处理。
        alter_match = ALTER_TABLE_RE.match(statement)
        # 根据 alter_match 选择对应业务分支。
        if alter_match:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            deferred_alters.append(
                (
                    _identifier(alter_match.group("name")),
                    alter_match.group("body"),
                )
            )
            # 根据当前条件调整循环控制流。
            continue

        # 调用 match 获取 create_index_match，供后续业务分支继续处理。
        create_index_match = CREATE_INDEX_RE.match(statement)
        # 根据 create_index_match 选择对应业务分支。
        if create_index_match:
            # 调用 start 获取 opening，供后续业务分支继续处理。
            opening = create_index_match.start("open")
            # 调用 _matching_parenthesis 获取 closing，供后续业务分支继续处理。
            closing = _matching_parenthesis(statement, opening)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            deferred_indexes.append(
                (
                    _identifier(create_index_match.group("table")),
                    bool(create_index_match.group("unique")),
                    statement[opening + 1 : closing],
                )
            )

    # 遍历 deferred_alters，逐项执行当前集合的处理逻辑。
    for table_name, body in deferred_alters:
        # 调用 get 获取 table，供后续业务分支继续处理。
        table = tables.get(table_name)
        # 根据 table is None 选择对应业务分支。
        if table is None:
            # 根据当前条件调整循环控制流。
            continue
        # 遍历 split_definitions(body)，逐项执行当前集合的处理逻辑。
        for definition in split_definitions(body):
            # 调用 _parse_table_definition 完成当前阶段的外部交互或状态处理。
            _parse_table_definition(table, definition)

    # 遍历 deferred_indexes，逐项执行当前集合的处理逻辑。
    for table_name, unique, column_list in deferred_indexes:
        # 调用 get 获取 table，供后续业务分支继续处理。
        table = tables.get(table_name)
        # 根据 table is None 选择对应业务分支。
        if table is None:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 parse_column_names 获取 columns，供后续业务分支继续处理。
        columns = parse_column_names(column_list)
        # 根据 not columns 选择对应业务分支。
        if not columns:
            # 根据当前条件调整循环控制流。
            continue
        # 根据 unique 选择对应业务分支。
        if unique:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            table.unique_constraints.add(columns)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            table.indexes.add(columns)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return tables


# 业务意图：Build the expected release structure from canonical domain metadata.
def metadata_contract() -> dict[str, SqlTable]:
    """Build the expected release structure from canonical domain metadata."""

    # 调用 target_metadata 获取 metadata，供后续业务分支继续处理。
    metadata = target_metadata()
    # 准备 tables，作为当前流程的中间状态或输出数据。
    tables: dict[str, SqlTable] = {}
    # 遍历 metadata.tables.values()，逐项执行当前集合的处理逻辑。
    for model_table in metadata.tables.values():
        # 调用 SqlTable 获取 table，供后续业务分支继续处理。
        table = SqlTable()
        # 遍历 model_table.columns，逐项执行当前集合的处理逻辑。
        for column in model_table.columns:
            # 调用 strip 获取 rendered，供后续业务分支继续处理。
            rendered = str(CreateColumn(column).compile(dialect=mysql.dialect())).strip()
            # 调用 split 获取 (_, definition)，供后续业务分支继续处理。
            _, definition = rendered.split(maxsplit=1)
            # 调用 _canonical_column_definition 获取 table.columns[column.name]，供后续业务分支继续处理。
            table.columns[column.name] = _canonical_column_definition(definition)

        # 遍历 model_table.constraints，逐项执行当前集合的处理逻辑。
        for constraint in model_table.constraints:
            # 根据 isinstance(constraint, UniqueConstraint) 选择对应业务分支。
            if isinstance(constraint, UniqueConstraint):
                # 调用 add 完成当前阶段的外部交互或状态处理。
                table.unique_constraints.add(tuple(column.name for column in constraint.columns))
            # 根据 isinstance(constraint, PrimaryKeyConstraint) 选择对应业务分支。
            elif isinstance(constraint, PrimaryKeyConstraint):
                # 调用 tuple 获取 table.primary_key，供后续业务分支继续处理。
                table.primary_key = tuple(column.name for column in constraint.columns)
            # 根据 isinstance(constraint, CheckConstraint) 选择对应业务分支。
            elif isinstance(constraint, CheckConstraint):
                # 调用 str 获取 expression，供后续业务分支继续处理。
                expression = str(constraint.sqltext.compile(dialect=mysql.dialect()))
                # 调用 add 完成当前阶段的外部交互或状态处理。
                table.checks.add(_canonical_sql(expression))

        # 遍历 model_table.indexes，逐项执行当前集合的处理逻辑。
        for index in model_table.indexes:
            # 调用 tuple 获取 columns，供后续业务分支继续处理。
            columns = tuple(column.name for column in index.columns)
            # 根据 index.unique 选择对应业务分支。
            if index.unique:
                # 调用 add 完成当前阶段的外部交互或状态处理。
                table.unique_constraints.add(columns)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 add 完成当前阶段的外部交互或状态处理。
                table.indexes.add(columns)

        # 遍历 model_table.foreign_key_constraints，逐项执行当前集合的处理逻辑。
        for constraint in model_table.foreign_key_constraints:
            # 调用 tuple 获取 elements，供后续业务分支继续处理。
            elements = tuple(constraint.elements)
            # 准备 remote_tables，作为当前流程的中间状态或输出数据。
            remote_tables = {element.column.table.name for element in elements}
            # 根据 len(remote_tables) != 1 选择对应业务分支。
            if len(remote_tables) != 1:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{model_table.name}: foreign key spans multiple remote tables")
            # 调用 tuple 获取 local_columns，供后续业务分支继续处理。
            local_columns = tuple(element.parent.name for element in elements)
            # 调用 tuple 获取 remote_columns，供后续业务分支继续处理。
            remote_columns = tuple(element.column.name for element in elements)
            # 调用 add 完成当前阶段的外部交互或状态处理。
            table.foreign_keys.add((local_columns, remote_tables.pop(), remote_columns))
        # 准备 tables[model_table.name]，作为当前流程的中间状态或输出数据。
        tables[model_table.name] = table

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return tables


# 业务意图：为维护工具提供 方法 _compare_contract_set 的输入处理、校验或结果生成。
def _compare_contract_set(
    *,
    table_name: str,
    label: str,
    sql_values: set,
    orm_values: set,
) -> list[str]:
    """为维护工具提供 方法 _compare_contract_set 的输入处理、校验或结果生成。"""
    # 准备 differences，作为当前流程的中间状态或输出数据。
    differences: list[str] = []
    # 遍历 sorted(orm_values - sql_values)，逐项执行当前集合的处理逻辑。
    for value in sorted(orm_values - sql_values):
        # 调用 append 完成当前阶段的外部交互或状态处理。
        differences.append(f"{table_name}: missing SQL {label} {value}")
    # 遍历 sorted(sql_values - orm_values)，逐项执行当前集合的处理逻辑。
    for value in sorted(sql_values - orm_values):
        # 调用 append 完成当前阶段的外部交互或状态处理。
        differences.append(f"{table_name}: extra SQL {label} {value}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return differences


# 业务意图：Require every FK target tuple to be an exact ordered PK/UNIQUE key.
def validate_foreign_key_targets(
    tables: dict[str, SqlTable],
    *,
    source: str,
) -> list[str]:
    """Require every FK target tuple to be an exact ordered PK/UNIQUE key."""

    # 准备 differences，作为当前流程的中间状态或输出数据。
    differences: list[str] = []
    # 遍历 sorted(tables)，逐项执行当前集合的处理逻辑。
    for table_name in sorted(tables):
        # 准备 table，作为当前流程的中间状态或输出数据。
        table = tables[table_name]
        # 遍历 sorted(table.foreign_keys)，逐项执行当前集合的处理逻辑。
        for local_columns, remote_table_name, remote_columns in sorted(table.foreign_keys):
            # 调用 get 获取 remote_table，供后续业务分支继续处理。
            remote_table = tables.get(remote_table_name)
            # 根据 remote_table is None 选择对应业务分支。
            if remote_table is None:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                differences.append(
                    f"{source}: {table_name} foreign key {local_columns} references missing table {remote_table_name}"
                )
                # 根据当前条件调整循环控制流。
                continue
            # 调用 set 获取 candidate_keys，供后续业务分支继续处理。
            candidate_keys = set(remote_table.unique_constraints)
            # 根据 remote_table.primary_key 选择对应业务分支。
            if remote_table.primary_key:
                # 调用 add 完成当前阶段的外部交互或状态处理。
                candidate_keys.add(remote_table.primary_key)
            # 根据 remote_columns not in candidate_keys 选择对应业务分支。
            if remote_columns not in candidate_keys:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                differences.append(
                    f"{source}: {table_name} foreign key {local_columns} references "
                    f"{remote_table_name}{remote_columns}, which is not an exact "
                    "ordered primary/unique key"
                )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return differences


# 业务意图：Return every structural difference between parsed SQL and metadata.
def compare(sql_tables: dict[str, SqlTable], orm_tables: dict[str, SqlTable]) -> list[str]:
    """Return every structural difference between parsed SQL and metadata."""

    # 准备 differences，作为当前流程的中间状态或输出数据。
    differences: list[str] = []
    # 遍历 sorted(set(sql_tables) | set(orm_tables))，逐项执行当前集合的处理逻辑。
    for table_name in sorted(set(sql_tables) | set(orm_tables)):
        # 调用 get 获取 sql_table，供后续业务分支继续处理。
        sql_table = sql_tables.get(table_name)
        # 调用 get 获取 orm_table，供后续业务分支继续处理。
        orm_table = orm_tables.get(table_name)
        # 根据 sql_table is None 选择对应业务分支。
        if sql_table is None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            differences.append(f"{table_name}: missing table in SQL")
            # 根据当前条件调整循环控制流。
            continue
        # 根据 orm_table is None 选择对应业务分支。
        if orm_table is None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            differences.append(f"{table_name}: table is not present in ORM metadata")
            # 根据当前条件调整循环控制流。
            continue

        # 遍历 sorted(set(sql_table.columns) | set(orm_table.columns))，逐项执行当前集合的处理逻辑。
        for column_name in sorted(set(sql_table.columns) | set(orm_table.columns)):
            # 根据 column_name not in sql_table.columns 选择对应业务分支。
            if column_name not in sql_table.columns:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                differences.append(f"{table_name}.{column_name}: missing column in SQL")
            # 根据 column_name not in orm_table.columns 选择对应业务分支。
            elif column_name not in orm_table.columns:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                differences.append(f"{table_name}.{column_name}: column is not present in ORM")
            # 根据 sql_table.columns[column_name] != orm_table.columns[column_name] 选择对应业务分支。
            elif sql_table.columns[column_name] != orm_table.columns[column_name]:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                differences.append(
                    f"{table_name}.{column_name}: definition SQL={sql_table.columns[column_name]} "
                    f"ORM={orm_table.columns[column_name]}"
                )

        # 根据 sql_table.primary_key != orm_table.primary_key 选择对应业务分支。
        if sql_table.primary_key != orm_table.primary_key:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            differences.append(f"{table_name}: primary key SQL={sql_table.primary_key} ORM={orm_table.primary_key}")
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        differences.extend(
            _compare_contract_set(
                table_name=table_name,
                label="unique",
                sql_values=sql_table.unique_constraints,
                orm_values=orm_table.unique_constraints,
            )
        )
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        differences.extend(
            _compare_contract_set(
                table_name=table_name,
                label="check",
                sql_values=sql_table.checks,
                orm_values=orm_table.checks,
            )
        )
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        differences.extend(
            _compare_contract_set(
                table_name=table_name,
                label="index",
                sql_values=sql_table.indexes,
                orm_values=orm_table.indexes,
            )
        )
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        differences.extend(
            _compare_contract_set(
                table_name=table_name,
                label="foreign key",
                sql_values=sql_table.foreign_keys,
                orm_values=orm_table.foreign_keys,
            )
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return differences


# 业务意图：Validate one artifact and report missing/unloadable inputs explicitly.
def validate_schema_file(sql_file: Path = FULL_DDL) -> list[str]:
    """Validate one artifact and report missing/unloadable inputs explicitly."""

    # 根据 not sql_file.exists() 选择对应业务分支。
    if not sql_file.exists():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [f"missing release artifact: {sql_file}"]
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 metadata_contract 获取 expected，供后续业务分支继续处理。
        expected = metadata_contract()
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:  # pragma: no cover - exact driver/import error varies
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [f"unable to build domain metadata: {exc}"]
    # 调用 parse_sql 获取 parsed，供后续业务分支继续处理。
    parsed = parse_sql(sql_file.read_text(encoding="utf-8"))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        validate_foreign_key_targets(expected, source="ORM metadata")
        + validate_foreign_key_targets(parsed, source="release SQL")
        + compare(parsed, expected)
    )


# 业务意图：执行 方法 main 对应的维护工具入口，处理输入并报告结果。
def main() -> int:
    """执行 方法 main 对应的维护工具入口，处理输入并报告结果。"""
    # 调用 ArgumentParser 获取 parser，供后续业务分支继续处理。
    parser = argparse.ArgumentParser()
    # 调用 add_argument 完成当前阶段的外部交互或状态处理。
    parser.add_argument("sql_file", nargs="?", type=Path, default=FULL_DDL)
    # 调用 parse_args 获取 args，供后续业务分支继续处理。
    args = parser.parse_args()
    # 调用 validate_schema_file 获取 differences，供后续业务分支继续处理。
    differences = validate_schema_file(args.sql_file)
    # 根据 differences 选择对应业务分支。
    if differences:
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print("\n".join(differences))
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print(f"\n{len(differences)} schema difference(s)", file=sys.stderr)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 1
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print(f"Schema matches domain metadata: {len(metadata_contract())} release tables")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return 0


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SystemExit(main())
