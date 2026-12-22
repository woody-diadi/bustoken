"""Static contracts for deterministic, secret-free QUOTA-EQ seed data."""

# 模块说明：实现 test_seed_contract 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass 依赖，使 test_seed_contract 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 Path 依赖，使 test_seed_contract 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 test_seed_contract 使用标准接口完成其职责
import re

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 tools.quota_eq_be00_contract，避免在本模块复制其规则
from tools.quota_eq_be00_contract import (
    DELETE_TABLE_DECISIONS,
    EXCLUDED_TARGET_TABLES,
    LEGACY_FIELD_DECISIONS,
)


# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()

# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[2]
# 准备 PRODUCTION_SEED，作为当前流程的中间状态或输出数据。
PRODUCTION_SEED = PROJECT_ROOT / "docs/sql/seed/seed_data_full.sql"

# 调用 compile 获取 INSERT_RE，供后续业务分支继续处理。
INSERT_RE = re.compile(
    r"""
    INSERT\s+INTO\s+`(?P<table>[^`]+)`\s*
    \((?P<columns>.*?)\)\s*
    VALUES\s*(?P<values>.*?)\s*
    ON\s+DUPLICATE\s+KEY\s+UPDATE\s*(?P<updates>.*?);
    """,
    re.IGNORECASE | re.DOTALL | re.VERBOSE,
)

# 准备 PRODUCTION_TABLES，作为当前流程的中间状态或输出数据。
PRODUCTION_TABLES = {
    "enterprises", "operation_reason_codes", "quota_accounts",
    "quota_balance_projections", "roles", "quota_eq_valuation_policies",
}

# 准备 DELETED_TABLES，作为当前流程的中间状态或输出数据。
DELETED_TABLES = set(DELETE_TABLE_DECISIONS) | set(EXCLUDED_TARGET_TABLES)

# 准备 CREDENTIAL_TABLES，作为当前流程的中间状态或输出数据。
CREDENTIAL_TABLES = {
    "credential_secret_envelopes",
    "credentials",
    "provider_api_key_credentials",
    "provider_credentials",
}


# 业务意图：封装测试场景使用的类型 SeedInsert 状态、数据或协议替身。
@dataclass(frozen=True)
class SeedInsert:
    """封装测试场景使用的类型 SeedInsert 状态、数据或协议替身。"""

    # 准备 table，作为当前流程的中间状态或输出数据。
    table: str
    # 准备 columns，作为当前流程的中间状态或输出数据。
    columns: tuple[str, ...]
    # 准备 values，作为当前流程的中间状态或输出数据。
    values: str
    # 准备 updates，作为当前流程的中间状态或输出数据。
    updates: str


# 业务意图：为测试场景构造 方法 _read 所需的输入、状态或替身。
def _read(path: Path) -> str:
    """为测试场景构造 方法 _read 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return path.read_text(encoding="utf-8")


# 业务意图：为测试场景构造 方法 _parse_inserts 所需的输入、状态或替身。
def _parse_inserts(sql: str) -> list[SeedInsert]:
    """为测试场景构造 方法 _parse_inserts 所需的输入、状态或替身。"""
    # 准备 parsed，作为当前流程的中间状态或输出数据。
    parsed = [
        SeedInsert(
            table=match.group("table"),
            columns=tuple(re.findall(r"`([^`]+)`", match.group("columns"))),
            values=match.group("values"),
            updates=match.group("updates"),
        )
        for match in INSERT_RE.finditer(re.sub(r"(?m)^\s*--.*$", "", sql))
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(parsed) == len(re.findall(r"\bINSERT\s+INTO\b", sql, re.IGNORECASE))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return parsed


# 业务意图：为测试场景构造 方法 _split_top_level_sql_values 所需的输入、状态或替身。
def _split_top_level_sql_values(value: str) -> list[str]:
    """为测试场景构造 方法 _split_top_level_sql_values 所需的输入、状态或替身。"""
    # 准备 result，作为当前流程的中间状态或输出数据。
    result: list[str] = []
    # 准备 start，作为当前流程的中间状态或输出数据。
    start = 0
    # 准备 depth，作为当前流程的中间状态或输出数据。
    depth = 0
    # 准备 in_string，作为当前流程的中间状态或输出数据。
    in_string = False
    # 准备 index，作为当前流程的中间状态或输出数据。
    index = 0
    # 持续处理当前状态，直到业务退出条件成立。
    while index < len(value):
        # 准备 char，作为当前流程的中间状态或输出数据。
        char = value[index]
        # 根据 char == "'" and (index == 0 or value[index - 1] != '\\') 选择对应业务分支。
        if char == "'" and (index == 0 or value[index - 1] != "\\"):
            # 根据 in_string and index + 1 < len(value) and (value[index + 1] == "'") 选择对应业务分支。
            if in_string and index + 1 < len(value) and value[index + 1] == "'":
                # 准备 index，作为当前流程的中间状态或输出数据。
                index += 2
                # 根据当前条件调整循环控制流。
                continue
            # 准备 in_string，作为当前流程的中间状态或输出数据。
            in_string = not in_string
        # 根据 not in_string 选择对应业务分支。
        elif not in_string:
            # 根据 char == '(' 选择对应业务分支。
            if char == "(":
                # 准备 depth，作为当前流程的中间状态或输出数据。
                depth += 1
            # 根据 char == ')' 选择对应业务分支。
            elif char == ")":
                # 准备 depth，作为当前流程的中间状态或输出数据。
                depth -= 1
            # 根据 char == ',' and depth == 0 选择对应业务分支。
            elif char == "," and depth == 0:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                result.append(value[start:index].strip())
                # 准备 start，作为当前流程的中间状态或输出数据。
                start = index + 1
        # 准备 index，作为当前流程的中间状态或输出数据。
        index += 1
    # 调用 append 完成当前阶段的外部交互或状态处理。
    result.append(value[start:].strip())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：为测试场景构造 方法 _value_rows 所需的输入、状态或替身。
def _value_rows(insert: SeedInsert) -> list[dict[str, str]]:
    """为测试场景构造 方法 _value_rows 所需的输入、状态或替身。"""
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows: list[dict[str, str]] = []
    # 遍历 _split_top_level_sql_values(insert.values)，逐项执行当前集合的处理逻辑。
    for raw_row in _split_top_level_sql_values(insert.values):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert raw_row.startswith("(") and raw_row.endswith(")")
        # 调用 _split_top_level_sql_values 获取 values，供后续业务分支继续处理。
        values = _split_top_level_sql_values(raw_row[1:-1])
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len(values) == len(insert.columns), insert.table
        # 调用 append 完成当前阶段的外部交互或状态处理。
        rows.append(dict(zip(insert.columns, values, strict=True)))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return rows


# 业务意图：为测试场景构造 方法 _insert_map 所需的输入、状态或替身。
def _insert_map(path: Path) -> dict[str, SeedInsert]:
    """为测试场景构造 方法 _insert_map 所需的输入、状态或替身。"""
    # 调用 _parse_inserts 获取 inserts，供后续业务分支继续处理。
    inserts = _parse_inserts(_read(path))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(inserts) == len({insert.table for insert in inserts})
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {insert.table: insert for insert in inserts}


# 业务意图：为测试场景构造 方法 _rows_by_id 所需的输入、状态或替身。
def _rows_by_id(insert: SeedInsert) -> dict[str, dict[str, str]]:
    """为测试场景构造 方法 _rows_by_id 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {row["id"]: row for row in _value_rows(insert)}


# 业务意图：为测试场景构造 方法 _updated_columns 所需的输入、状态或替身。
def _updated_columns(insert: SeedInsert) -> set[str]:
    """为测试场景构造 方法 _updated_columns 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return set(re.findall(r"`([^`]+)`\s*=", insert.updates))


# 业务意图：为测试场景构造 方法 _required_columns 所需的输入、状态或替身。
def _required_columns(table_name: str) -> set[str]:
    """为测试场景构造 方法 _required_columns 所需的输入、状态或替身。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = Base.metadata.tables[table_name]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        column.name
        for column in table.columns
        if not column.nullable
        and not (column.primary_key and column.autoincrement in {True, "auto"})
        and column.server_default is None
        and column.default is None
    }


# 业务意图：验证 方法 test_seed_inserts_match_current_metadata_and_required_columns 覆盖的业务场景、约束条件和异常边界。
def test_seed_inserts_match_current_metadata_and_required_columns():
    """验证 方法 test_seed_inserts_match_current_metadata_and_required_columns 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 (PRODUCTION_SEED,)，逐项执行当前集合的处理逻辑。
    for path in (PRODUCTION_SEED,):
        # 遍历 _parse_inserts(_read(path))，逐项执行当前集合的处理逻辑。
        for insert in _parse_inserts(_read(path)):
            # 保证内部不变量成立，避免无效状态继续传播。
            assert insert.table in Base.metadata.tables
            # 保证内部不变量成立，避免无效状态继续传播。
            assert len(insert.columns) == len(set(insert.columns))
            # 保证内部不变量成立，避免无效状态继续传播。
            assert set(insert.columns).issubset(Base.metadata.tables[insert.table].c.keys())
            # 保证内部不变量成立，避免无效状态继续传播。
            assert _required_columns(insert.table).issubset(insert.columns)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert _value_rows(insert)


# 业务意图：验证 方法 test_seed_table_sets_match_be01_contract_and_exclude_deleted_models 覆盖的业务场景、约束条件和异常边界。
def test_seed_table_sets_match_be01_contract_and_exclude_deleted_models():
    """验证 方法 test_seed_table_sets_match_be01_contract_and_exclude_deleted_models 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _insert_map 获取 production，供后续业务分支继续处理。
    production = _insert_map(PRODUCTION_SEED)
    # 调用 set 获取 all_tables，供后续业务分支继续处理。
    all_tables = set(production)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(production) == PRODUCTION_TABLES
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "users" not in production
    # 保证内部不变量成立，避免无效状态继续传播。
    assert DELETED_TABLES.isdisjoint(all_tables)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert CREDENTIAL_TABLES.isdisjoint(all_tables)

    # 遍历 production.values()，逐项执行当前集合的处理逻辑。
    for insert in production.values():
        # 准备 deleted_columns，作为当前流程的中间状态或输出数据。
        deleted_columns = {
            column
            for column, decision in LEGACY_FIELD_DECISIONS.get(insert.table, {}).items()
            if decision.action == "delete"
        }
        # 保证内部不变量成立，避免无效状态继续传播。
        assert deleted_columns.isdisjoint(insert.columns), insert.table


# 业务意图：验证 方法 test_every_insert_is_deterministic_idempotent_and_explicitly_scoped 覆盖的业务场景、约束条件和异常边界。
def test_every_insert_is_deterministic_idempotent_and_explicitly_scoped():
    """验证 方法 test_every_insert_is_deterministic_idempotent_and_explicitly_scoped 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 compile 获取 dynamic_sql，供后续业务分支继续处理。
    dynamic_sql = re.compile(
        r"\b(?:NOW|UTC_TIMESTAMP|CURRENT_TIMESTAMP|CURRENT_DATE|UUID)\s*\(",
        re.IGNORECASE,
    )
    # 调用 compile 获取 second_precision_timestamp，供后续业务分支继续处理。
    second_precision_timestamp = re.compile(r"'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}'")

    # 遍历 (PRODUCTION_SEED,)，逐项执行当前集合的处理逻辑。
    for path in (PRODUCTION_SEED,):
        # 调用 _read 获取 sql，供后续业务分支继续处理。
        sql = _read(path)
        # 调用 _parse_inserts 获取 inserts，供后续业务分支继续处理。
        inserts = _parse_inserts(sql)

        # 保证内部不变量成立，避免无效状态继续传播。
        assert sql.count("START TRANSACTION;") == 1
        # 保证内部不变量成立，避免无效状态继续传播。
        assert sql.count("COMMIT;") == 1
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "INSERT IGNORE" not in sql.upper()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "REPLACE INTO" not in sql.upper()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "DELETE FROM" not in sql.upper()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not dynamic_sql.search(sql)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not second_precision_timestamp.search(sql)

        # 遍历 inserts，逐项执行当前集合的处理逻辑。
        for insert in inserts:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert "id" in insert.columns
            # 保证内部不变量成立，避免无效状态继续传播。
            assert "ON DUPLICATE KEY UPDATE" in sql
            # 根据 'enterprise_id' in Base.metadata.tables[insert.table].c 选择对应业务分支。
            if "enterprise_id" in Base.metadata.tables[insert.table].c:
                # 保证内部不变量成立，避免无效状态继续传播。
                assert "enterprise_id" in insert.columns


# 业务意图：验证 方法 test_seed_files_contain_no_secret_material 覆盖的业务场景、约束条件和异常边界。
def test_seed_files_contain_no_secret_material():
    """验证 方法 test_seed_files_contain_no_secret_material 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _read 获取 combined，供后续业务分支继续处理。
    combined = _read(PRODUCTION_SEED)
    # 准备 secret_patterns，作为当前流程的中间状态或输出数据。
    secret_patterns = {
        "OpenAI-style key": r"\bsk-[A-Za-z0-9_-]{8,}",
        "JWT": r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",
        "Bearer credential": r"\bBearer\s+[A-Za-z0-9._~+/-]{8,}",
        "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        "serialized OAuth token": r'"(?:access_token|refresh_token|id_token)"\s*:',
    }
    # 遍历 secret_patterns.items()，逐项执行当前集合的处理逻辑。
    for label, pattern in secret_patterns.items():
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not re.search(pattern, combined, re.IGNORECASE), label

    # 遍历 DELETED_TABLES，逐项执行当前集合的处理逻辑。
    for table in DELETED_TABLES:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert f"`{table}`" not in combined


# 业务意图：验证 方法 test_production_seed_preserves_identity_and_requires_explicit_business_setup 覆盖的业务场景、约束条件和异常边界。
def test_production_seed_preserves_identity_and_requires_explicit_business_setup():
    """验证 方法 test_production_seed_preserves_identity_and_requires_explicit_business_setup 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _insert_map 获取 production，供后续业务分支继续处理。
    production = _insert_map(PRODUCTION_SEED)
    # 准备 enterprise，作为当前流程的中间状态或输出数据。
    enterprise = _value_rows(production["enterprises"])[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert enterprise["base_currency"] == "'CNY'"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert enterprise["financial_timezone"] == "'Asia/Shanghai'"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert enterprise["cost_rounding_scale"] == "6"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert enterprise["cost_rounding_mode"] == "'ROUND_HALF_UP'"

    # Business supply and identity require explicit enterprise configuration.
    assert not {"providers", "provider_models", "model_collections", "collection_aliases",
                "model_collection_sources", "quota_eq_model_rates", "quota_eq_rate_catalogs"} & production.keys()
    # 核对 _updated_columns、production 满足 production_seed_preserves_identity_and_requires_explicit_business_setup 的预期契约
    assert _updated_columns(production["enterprises"]) == {"id"}
    # 核对 _updated_columns、production 满足 production_seed_preserves_identity_and_requires_explicit_business_setup 的预期契约
    assert _updated_columns(production["roles"]) == {"id"}

    # 准备 policy，作为当前流程的中间状态或输出数据。
    policy = _value_rows(production["quota_eq_valuation_policies"])[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy["id"] == "1"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy["quota_eq_currency"] == "'CNY'"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy["updated_by_user_id"] == "NULL"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _updated_columns(production["quota_eq_valuation_policies"]) == {"id"}
