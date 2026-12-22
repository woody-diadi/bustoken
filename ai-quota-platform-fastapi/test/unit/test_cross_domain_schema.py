"""Cross-domain invariants for the combined accounting release metadata."""

# 模块说明：实现 test_cross_domain_schema 的职责、边界和可观察行为。

# 装配 defaultdict 依赖，使 test_cross_domain_schema 使用标准接口完成其职责
from collections import defaultdict

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects import mysql

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 tools.render_schema，避免在本模块复制其规则
from tools.render_schema import target_metadata

# 复用真实实现 tools.schema_contract，避免在本模块复制其规则
from tools.schema_contract import (
    FORBIDDEN_LEGACY_TABLES,
    FORBIDDEN_TABLE_COLUMNS,
    REQUIRED_DOMAIN_TABLES,
    TARGET_TABLE_REQUIRED_COLUMNS,
)


# 业务意图：为测试场景构造 方法 _mysql_type 所需的输入、状态或替身。
def _mysql_type(column) -> str:
    """为测试场景构造 方法 _mysql_type 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return column.type.compile(dialect=mysql.dialect()).upper()


# 业务意图：验证 方法 test_combined_metadata_contains_complete_domain_table_set_without_legacy_facts 覆盖的业务场景、约束条件和异常边界。
def test_combined_metadata_contains_complete_domain_table_set_without_legacy_facts() -> None:
    """验证 方法 test_combined_metadata_contains_complete_domain_table_set_without_legacy_facts 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 target_metadata 获取 metadata，供后续业务分支继续处理。
    metadata = target_metadata()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(Base.metadata.tables) == REQUIRED_DOMAIN_TABLES
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(metadata.tables) == REQUIRED_DOMAIN_TABLES
    # 保证内部不变量成立，避免无效状态继续传播。
    assert FORBIDDEN_LEGACY_TABLES.isdisjoint(metadata.tables)


# 业务意图：验证 方法 test_target_tables_have_frozen_required_columns_and_no_deleted_columns 覆盖的业务场景、约束条件和异常边界。
def test_target_tables_have_frozen_required_columns_and_no_deleted_columns() -> None:
    """验证 方法 test_target_tables_have_frozen_required_columns_and_no_deleted_columns 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 target_metadata 获取 metadata，供后续业务分支继续处理。
    metadata = target_metadata()
    # 遍历 TARGET_TABLE_REQUIRED_COLUMNS.items()，逐项执行当前集合的处理逻辑。
    for table_name, required_columns in TARGET_TABLE_REQUIRED_COLUMNS.items():
        # 保证内部不变量成立，避免无效状态继续传播。
        assert table_name in metadata.tables
        # 保证内部不变量成立，避免无效状态继续传播。
        assert required_columns <= set(metadata.tables[table_name].c.keys())

    # 遍历 FORBIDDEN_TABLE_COLUMNS.items()，逐项执行当前集合的处理逻辑。
    for table_name, forbidden_columns in FORBIDDEN_TABLE_COLUMNS.items():
        # 根据 table_name in metadata.tables 选择对应业务分支。
        if table_name in metadata.tables:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert forbidden_columns.isdisjoint(metadata.tables[table_name].c.keys())


# 业务意图：验证 方法 test_every_combined_foreign_key_resolves_with_exact_mysql_column_types 覆盖的业务场景、约束条件和异常边界。
def test_every_combined_foreign_key_resolves_with_exact_mysql_column_types() -> None:
    """验证 方法 test_every_combined_foreign_key_resolves_with_exact_mysql_column_types 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 target_metadata 获取 metadata，供后续业务分支继续处理。
    metadata = target_metadata()
    # 准备 checked，作为当前流程的中间状态或输出数据。
    checked = 0
    # 遍历 metadata.tables.values()，逐项执行当前集合的处理逻辑。
    for table in metadata.tables.values():
        # 遍历 table.foreign_key_constraints，逐项执行当前集合的处理逻辑。
        for constraint in table.foreign_key_constraints:
            # 遍历 constraint.elements，逐项执行当前集合的处理逻辑。
            for element in constraint.elements:
                # 准备 remote，作为当前流程的中间状态或输出数据。
                remote = element.column
                # 保证内部不变量成立，避免无效状态继续传播。
                assert remote.table.name in metadata.tables
                # 保证内部不变量成立，避免无效状态继续传播。
                assert _mysql_type(element.parent) == _mysql_type(remote), (
                    f"{table.name}.{element.parent.name} {_mysql_type(element.parent)} != "
                    f"{remote.table.name}.{remote.name} {_mysql_type(remote)}"
                )
                # 准备 checked，作为当前流程的中间状态或输出数据。
                checked += 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert checked > 0


# 业务意图：验证 方法 test_domain_constraint_names_are_present_and_globally_unique 覆盖的业务场景、约束条件和异常边界。
def test_domain_constraint_names_are_present_and_globally_unique() -> None:
    """验证 方法 test_domain_constraint_names_are_present_and_globally_unique 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 target_metadata 完成当前阶段的外部交互或状态处理。
    target_metadata()
    # 调用 defaultdict 获取 owners，供后续业务分支继续处理。
    owners: dict[str, list[str]] = defaultdict(list)
    # 遍历 Base.metadata.tables.items()，逐项执行当前集合的处理逻辑。
    for table_name, table in Base.metadata.tables.items():
        # 遍历 table.constraints，逐项执行当前集合的处理逻辑。
        for constraint in table.constraints:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert constraint.name, f"{table_name} has an unnamed {type(constraint).__name__}"
            # 调用 append 完成当前阶段的外部交互或状态处理。
            owners[str(constraint.name)].append(table_name)

    # 准备 duplicates，作为当前流程的中间状态或输出数据。
    duplicates = {name: tables for name, tables in owners.items() if len(tables) > 1}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert duplicates == {}
