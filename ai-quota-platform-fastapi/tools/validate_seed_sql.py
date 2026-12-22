"""Fail-closed static checks for accounting release DDL and seed SQL."""

# 模块说明：实现 validate_seed_sql 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Path 依赖，使 validate_seed_sql 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 validate_seed_sql 使用标准接口完成其职责
import re

# 装配 sys 依赖，使 validate_seed_sql 使用标准接口完成其职责
import sys

# 装配 Optional 依赖，使 validate_seed_sql 使用标准接口完成其职责
from typing import Optional


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
# 根据 str(PROJECT_ROOT) not in sys.path 选择对应业务分支。
if str(PROJECT_ROOT) not in sys.path:
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    sys.path.insert(0, str(PROJECT_ROOT))

# 复用共享边界 tools.schema_contract，避免在本模块复制其规则
from tools.schema_contract import (  # noqa: E402
    FORBIDDEN_COLUMN_TOKENS,
    FORBIDDEN_LEGACY_TABLES,
    REQUIRED_DOMAIN_TABLES,
)

# 复用共享边界 tools.schema_diff，避免在本模块复制其规则
from tools.schema_diff import parse_sql  # noqa: E402


# 准备 PRODUCTION_SEED，作为当前流程的中间状态或输出数据。
PRODUCTION_SEED = PROJECT_ROOT / "docs/sql/seed/seed_data_full.sql"
# 准备 FULL_DDL，作为当前流程的中间状态或输出数据。
FULL_DDL = PROJECT_ROOT / "docs/sql/full/initial_schema.sql"

# 调用 compile 获取 INSERT_RE，供后续业务分支继续处理。
INSERT_RE = re.compile(
    r"\bINSERT\s+(?P<ignore>IGNORE\s+)?INTO\s+`(?P<table>[^`]+)`"
    r"\s*(?:\((?P<columns>.*?)\))?(?P<body>.*?);",
    re.IGNORECASE | re.DOTALL,
)

# 准备 FORBIDDEN_SECRET_COLUMNS，作为当前流程的中间状态或输出数据。
FORBIDDEN_SECRET_COLUMNS = {
    "api_key",
    "api_key_encrypted",
    "access_token",
    "refresh_token",
    "id_token",
    "client_secret",
    "flow_token",
    "code_verifier",
    "device_code",
    "password",
    "private_key",
}
# 准备 PLAINTEXT_SECRET_PATTERNS，作为当前流程的中间状态或输出数据。
PLAINTEXT_SECRET_PATTERNS = {
    "OpenAI-style API key": re.compile(r"(?i)['\"]sk-[A-Za-z0-9_-]{8,}['\"]"),
    "GitHub-style token": re.compile(r"(?i)['\"]gh[opusr]_[A-Za-z0-9]{12,}['\"]"),
    "Slack-style token": re.compile(r"(?i)['\"]xox[a-z]-[A-Za-z0-9-]{12,}['\"]"),
    "JWT-like token": re.compile(r"['\"]eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\."),
    "private key block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
# 准备 FORBIDDEN_CREDENTIAL_TEXT，作为当前流程的中间状态或输出数据。
FORBIDDEN_CREDENTIAL_TEXT = {
    "admin123",
    "user123",
    "password123",
    "encrypted_openai_key_placeholder",
}


# 业务意图：为维护工具提供 方法 _without_comments 的输入处理、校验或结果生成。
def _without_comments(sql: str) -> str:
    """为维护工具提供 方法 _without_comments 的输入处理、校验或结果生成。"""
    # 调用 sub 获取 value，供后续业务分支继续处理。
    value = re.sub(r"/\*.*?\*/", "", sql, flags=re.DOTALL)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return re.sub(r"(?m)^\s*--.*$", "", value)


# 业务意图：Return tables targeted by backtick-quoted INSERT statements.
def inserted_tables(sql: str) -> set[str]:
    """Return tables targeted by backtick-quoted INSERT statements."""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {match.group("table") for match in INSERT_RE.finditer(_without_comments(sql))}


# 业务意图：Return explicitly listed INSERT columns grouped by table.
def inserted_columns(sql: str) -> dict[str, set[str]]:
    """Return explicitly listed INSERT columns grouped by table."""

    # 准备 columns_by_table，作为当前流程的中间状态或输出数据。
    columns_by_table: dict[str, set[str]] = {}
    # 遍历 INSERT_RE.finditer(_without_comments(sql))，逐项执行当前集合的处理逻辑。
    for match in INSERT_RE.finditer(_without_comments(sql)):
        # 调用 set 获取 columns，供后续业务分支继续处理。
        columns = set(re.findall(r"`([^`]+)`", match.group("columns") or ""))
        # 调用 update 完成当前阶段的外部交互或状态处理。
        columns_by_table.setdefault(match.group("table"), set()).update(columns)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return columns_by_table


# 业务意图：解析或读取 方法 _read_required 所需的输入，并整理为后续校验使用的值。
def _read_required(path: Path, errors: list[str]) -> Optional[str]:  # noqa: UP045 - Python 3.9
    """解析或读取 方法 _read_required 所需的输入，并整理为后续校验使用的值。"""
    # 根据 not path.exists() 选择对应业务分支。
    if not path.exists():
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 relative_to 获取 display_path，供后续业务分支继续处理。
            display_path = path.relative_to(PROJECT_ROOT)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError:
            # 准备 display_path，作为当前流程的中间状态或输出数据。
            display_path = path
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"missing release artifact: {display_path}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return path.read_text(encoding="utf-8")


# 业务意图：校验 方法 _validate_idempotent_inserts 负责的输入或发布约束，并在不满足时报告失败。
def _validate_idempotent_inserts(label: str, sql: str) -> list[str]:
    """校验 方法 _validate_idempotent_inserts 负责的输入或发布约束，并在不满足时报告失败。"""
    # 准备 errors，作为当前流程的中间状态或输出数据。
    errors: list[str] = []
    # 调用 list 获取 matches，供后续业务分支继续处理。
    matches = list(INSERT_RE.finditer(_without_comments(sql)))
    # 根据 not matches 选择对应业务分支。
    if not matches:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [f"{label} contains no seed INSERT statements"]
    # 遍历 matches，逐项执行当前集合的处理逻辑。
    for match in matches:
        # 调用 group 获取 body，供后续业务分支继续处理。
        body = match.group("body")
        # 调用 bool 获取 is_idempotent，供后续业务分支继续处理。
        is_idempotent = bool(
            match.group("ignore")
            or re.search(r"\bON\s+DUPLICATE\s+KEY\s+UPDATE\b", body, re.IGNORECASE)
            or re.search(r"\bWHERE\s+NOT\s+EXISTS\b", body, re.IGNORECASE)
        )
        # 根据 not is_idempotent 选择对应业务分支。
        if not is_idempotent:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{label} has non-idempotent INSERT into {match.group('table')}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return errors


# 业务意图：校验 方法 _validate_no_plaintext_secrets 负责的输入或发布约束，并在不满足时报告失败。
def _validate_no_plaintext_secrets(label: str, sql: str) -> list[str]:
    """校验 方法 _validate_no_plaintext_secrets 负责的输入或发布约束，并在不满足时报告失败。"""
    # 准备 errors，作为当前流程的中间状态或输出数据。
    errors: list[str] = []
    # 调用 _without_comments 获取 without_comments，供后续业务分支继续处理。
    without_comments = _without_comments(sql)
    # 遍历 inserted_columns(without_comments).items()，逐项执行当前集合的处理逻辑。
    for table, columns in inserted_columns(without_comments).items():
        # 调用 sorted 获取 forbidden，供后续业务分支继续处理。
        forbidden = sorted(columns & FORBIDDEN_SECRET_COLUMNS)
        # 根据 forbidden 选择对应业务分支。
        if forbidden:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{label} inserts plaintext-secret columns in {table}: {forbidden}")
    # 调用 lower 获取 lowered，供后续业务分支继续处理。
    lowered = without_comments.lower()
    # 遍历 sorted(FORBIDDEN_CREDENTIAL_TEXT)，逐项执行当前集合的处理逻辑。
    for text in sorted(FORBIDDEN_CREDENTIAL_TEXT):
        # 根据 text in lowered 选择对应业务分支。
        if text in lowered:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{label} contains forbidden credential text: {text}")
    # 遍历 PLAINTEXT_SECRET_PATTERNS.items()，逐项执行当前集合的处理逻辑。
    for description, pattern in PLAINTEXT_SECRET_PATTERNS.items():
        # 根据 pattern.search(without_comments) 选择对应业务分支。
        if pattern.search(without_comments):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{label} contains a plaintext {description}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return errors


# 业务意图：校验 方法 _validate_forbidden_tokens 负责的输入或发布约束，并在不满足时报告失败。
def _validate_forbidden_tokens(label: str, sql: str) -> list[str]:
    """校验 方法 _validate_forbidden_tokens 负责的输入或发布约束，并在不满足时报告失败。"""
    # 准备 errors，作为当前流程的中间状态或输出数据。
    errors: list[str] = []
    # 调用 _without_comments 获取 without_comments，供后续业务分支继续处理。
    without_comments = _without_comments(sql)
    # 遍历 sorted(FORBIDDEN_COLUMN_TOKENS)，逐项执行当前集合的处理逻辑。
    for token in sorted(FORBIDDEN_COLUMN_TOKENS):
        # 根据 re.search(f'(?i)(?<![A-Za-z0-9_])`?{re.escape(token)}`?(?![A-Za-z0-9_])', without… 选择对应业务分支。
        if re.search(rf"(?i)(?<![A-Za-z0-9_])`?{re.escape(token)}`?(?![A-Za-z0-9_])", without_comments):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{label} contains forbidden legacy/commercial column: {token}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return errors


# 业务意图：Validate release artifacts without assuming a historical table count.
def validate(
    *,
    full_ddl: Path = FULL_DDL,
    production_seed: Path = PRODUCTION_SEED,
) -> list[str]:
    """Validate release artifacts without assuming a historical table count."""

    # 准备 errors，作为当前流程的中间状态或输出数据。
    errors: list[str] = []
    # 调用 _read_required 获取 ddl，供后续业务分支继续处理。
    ddl = _read_required(full_ddl, errors)
    # 调用 _read_required 获取 production，供后续业务分支继续处理。
    production = _read_required(production_seed, errors)

    # 根据 ddl is not None 选择对应业务分支。
    if ddl is not None:
        # 调用 _without_comments 获取 ddl_without_comments，供后续业务分支继续处理。
        ddl_without_comments = _without_comments(ddl)
        # 调用 set 获取 ddl_tables，供后续业务分支继续处理。
        ddl_tables = set(parse_sql(ddl))
        # 调用 sorted 获取 missing_tables，供后续业务分支继续处理。
        missing_tables = sorted(REQUIRED_DOMAIN_TABLES - ddl_tables)
        # 调用 sorted 获取 forbidden_tables，供后续业务分支继续处理。
        forbidden_tables = sorted(FORBIDDEN_LEGACY_TABLES & ddl_tables)
        # 根据 missing_tables 选择对应业务分支。
        if missing_tables:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"DDL misses required tables: {missing_tables}")
        # 根据 forbidden_tables 选择对应业务分支。
        if forbidden_tables:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"DDL contains forbidden legacy tables: {forbidden_tables}")
        # 根据 re.search('CREATE\\s+TABLE\\s+IF\\s+NOT\\s+EXISTS', ddl_without_comments, re.IGNO… 选择对应业务分支。
        if re.search(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS", ddl_without_comments, re.IGNORECASE):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append("DDL contains CREATE TABLE IF NOT EXISTS")
        # 根据 re.search('(?m)^\\s*DROP\\s+TABLE', ddl_without_comments, re.IGNORECASE) 选择对应业务分支。
        if re.search(r"(?m)^\s*DROP\s+TABLE", ddl_without_comments, re.IGNORECASE):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append("DDL contains DROP TABLE")
        # 根据 re.search('NOT\\s+NULL\\s+DEFAULT\\s+NULL', ddl_without_comments, re.IGNORECASE) 选择对应业务分支。
        if re.search(r"NOT\s+NULL\s+DEFAULT\s+NULL", ddl_without_comments, re.IGNORECASE):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append("DDL contains NOT NULL DEFAULT NULL")
        # 根据 'requires an empty schema' not in ddl 选择对应业务分支。
        if "requires an empty schema" not in ddl:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append("DDL has no empty-schema guard")
        # 根据 not re.search('CREATE\\s+DATABASE\\b', ddl_without_comments, re.IGNORECASE) 选择对应业务分支。
        if not re.search(r"CREATE\s+DATABASE\b", ddl_without_comments, re.IGNORECASE):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append("DDL does not create the release database")
        # 根据 not re.search('USE\\s+`tokenplatform`', ddl_without_comments, re.IGNORECASE) 选择对应业务分支。
        if not re.search(r"USE\s+`tokenplatform`", ddl_without_comments, re.IGNORECASE):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append("DDL does not select tokenplatform")
        # 调用 inserted_tables 获取 ddl_dml，供后续业务分支继续处理。
        ddl_dml = inserted_tables(ddl)
        # 根据 ddl_dml 选择对应业务分支。
        if ddl_dml:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"DDL contains non-release-marker seed DML: {sorted(ddl_dml)}")
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        errors.extend(_validate_forbidden_tokens("DDL", ddl))
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 set 获取 ddl_tables，供后续业务分支继续处理。
        ddl_tables = set()

    # 遍历 (('production seed', production),)，逐项执行当前集合的处理逻辑。
    for label, seed in (("production seed", production),):
        # 根据 seed is None 选择对应业务分支。
        if seed is None:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 inserted_tables 获取 tables，供后续业务分支继续处理。
        tables = inserted_tables(seed)
        # 根据 'users' in tables 选择对应业务分支。
        if "users" in tables:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{label} must not initialize login accounts; use environment bootstrap")
        # 调用 sorted 获取 legacy_tables，供后续业务分支继续处理。
        legacy_tables = sorted(tables & FORBIDDEN_LEGACY_TABLES)
        # 准备 unknown_tables，作为当前流程的中间状态或输出数据。
        unknown_tables = sorted(tables - ddl_tables) if ddl is not None else []
        # 根据 legacy_tables 选择对应业务分支。
        if legacy_tables:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{label} inserts forbidden legacy tables: {legacy_tables}")
        # 根据 unknown_tables 选择对应业务分支。
        if unknown_tables:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{label} inserts tables absent from DDL: {unknown_tables}")
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        errors.extend(_validate_forbidden_tokens(label, seed))
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        errors.extend(_validate_no_plaintext_secrets(label, seed))
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        errors.extend(_validate_idempotent_inserts(label, seed))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return errors


# 业务意图：执行 方法 main 对应的维护工具入口，处理输入并报告结果。
def main() -> int:
    """执行 方法 main 对应的维护工具入口，处理输入并报告结果。"""
    # 调用 validate 获取 errors，供后续业务分支继续处理。
    errors = validate()
    # 根据 errors 选择对应业务分支。
    if errors:
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print("\n".join(errors), file=sys.stderr)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 1
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print("Release SQL and seed contracts validated")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return 0


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SystemExit(main())
