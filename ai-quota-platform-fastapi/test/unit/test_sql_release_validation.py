"""覆盖测试模块 test sql release validation 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_sql_release_validation 的职责、边界和可观察行为。
from pathlib import Path

# 装配 re 依赖，使 test_sql_release_validation 使用标准接口完成其职责
# 装配 subprocess 依赖，使 test_sql_release_validation 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_sql_release_validation 使用标准接口完成其职责
import sys

# 装配 SimpleNamespace 依赖，使 test_sql_release_validation 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pymysql 依赖，使 test_sql_release_validation 使用标准接口完成其职责
import pymysql

# 装配 pytest 依赖，使 test_sql_release_validation 使用标准接口完成其职责
import pytest

# 发布校验同时覆盖领域契约和 ORM 对照，防止两套检查对已删除表的判断分歧。
from tools.schema_contract import validate_schema

# 复用真实实现 tools.schema_diff，避免在本模块复制其规则
from tools.schema_diff import (
    FULL_DDL,
    SqlTable,
    compare,
    parse_sql,
    validate_foreign_key_targets,
    validate_schema_file,
)

# 复用真实实现 tools.validate_mysql_release，避免在本模块复制其规则
from tools.validate_mysql_release import (
    _mysql_client_major,
    _probe_check_constraint_enforcement,
    _probe_cross_provider_pool_membership,
    _probe_cross_scope_credential_account,
    _probe_projection_equation,
    _transactional_rejection_probe,
    assert_idempotent_snapshots,
    mysql_client,
    rewrite_release_database,
)

# 复用真实实现 tools.validate_seed_sql，避免在本模块复制其规则
from tools.validate_seed_sql import (
    PRODUCTION_SEED,
)

# 复用真实实现 tools.validate_seed_sql，避免在本模块复制其规则
from tools.validate_seed_sql import (
    validate as validate_seed_release,
)


# 业务意图：验证 方法 test_release_sql_matches_domain_target_metadata 覆盖的业务场景、约束条件和异常边界。
def test_release_sql_matches_domain_target_metadata() -> None:
    """验证 方法 test_release_sql_matches_domain_target_metadata 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 validate_schema_file 获取 differences，供后续业务分支继续处理。
    differences = validate_schema_file()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert differences == [], "\n".join(differences)


def test_release_sql_satisfies_domain_contract() -> None:
    """The delivered full SQL must also pass the standalone domain contract checker."""
    # 直接核验实际交付 SQL 与契约清单，能捕获遗漏更新的表数量、字段和旧结构门禁。
    errors = validate_schema()
    # 核对 errors 满足 release_sql_satisfies_domain_contract 的预期契约
    assert errors == [], "\n".join(errors)


# 业务意图：验证 方法 test_release_seed_contracts_are_safe 覆盖的业务场景、约束条件和异常边界。
def test_release_seed_contracts_are_safe() -> None:
    """验证 方法 test_release_seed_contracts_are_safe 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 validate_seed_release 获取 errors，供后续业务分支继续处理。
    errors = validate_seed_release()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert errors == [], "\n".join(errors)


# 业务意图：验证 方法 test_missing_release_sql_is_an_explicit_failure 覆盖的业务场景、约束条件和异常边界。
def test_missing_release_sql_is_an_explicit_failure(tmp_path: Path) -> None:
    """验证 方法 test_missing_release_sql_is_an_explicit_failure 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 missing，作为当前流程的中间状态或输出数据。
    missing = tmp_path / "not-rendered.sql"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert validate_schema_file(missing) == [f"missing release artifact: {missing}"]


# 业务意图：验证 方法 test_missing_seed_artifacts_are_explicit_failures 覆盖的业务场景、约束条件和异常边界。
def test_missing_seed_artifacts_are_explicit_failures(tmp_path: Path) -> None:
    """验证 方法 test_missing_seed_artifacts_are_explicit_failures 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 validate_seed_release 获取 errors，供后续业务分支继续处理。
    errors = validate_seed_release(
        full_ddl=tmp_path / "missing-domain.sql",
        production_seed=tmp_path / "missing-production.sql",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert errors == [
        f"missing release artifact: {tmp_path / 'missing-domain.sql'}",
        f"missing release artifact: {tmp_path / 'missing-production.sql'}",
    ]


# 业务意图：验证 方法 test_schema_parser_preserves_composite_foreign_keys 覆盖的业务场景、约束条件和异常边界。
def test_schema_parser_preserves_composite_foreign_keys() -> None:
    """验证 方法 test_schema_parser_preserves_composite_foreign_keys 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 sql，作为当前流程的中间状态或输出数据。
    sql = """
    CREATE TABLE `parents` (
      `enterprise_id` INTEGER NOT NULL,
      `code` VARCHAR(32) NOT NULL,
      CONSTRAINT `uq_parents_enterprise_code` UNIQUE (`enterprise_id`, `code`)
    ) ENGINE=InnoDB;
    CREATE TABLE `children` (
      `enterprise_id` INTEGER NOT NULL,
      `parent_code` VARCHAR(32) NOT NULL,
      KEY `ix_children_parent` (`enterprise_id`, `parent_code`),
      CONSTRAINT `fk_children_parent` FOREIGN KEY (`enterprise_id`, `parent_code`)
        REFERENCES `parents` (`enterprise_id`, `code`)
    ) ENGINE=InnoDB;
    """
    # 调用 parse_sql 获取 parsed，供后续业务分支继续处理。
    parsed = parse_sql(sql)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert parsed["children"].foreign_keys == {(("enterprise_id", "parent_code"), "parents", ("enterprise_id", "code"))}


# 业务意图：验证 方法 test_schema_parser_respects_comments_literals_and_statement_boundaries 覆盖的业务场景、约束条件和异常边界。
def test_schema_parser_respects_comments_literals_and_statement_boundaries() -> None:
    """验证 方法 test_schema_parser_respects_comments_literals_and_statement_boundaries 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 sql，作为当前流程的中间状态或输出数据。
    sql = r"""
    -- A real comment with ), a comma, and a statement terminator ;
    CREATE TABLE `edge_items` (
      `id` BIGINT NOT NULL,
      `label` VARCHAR(255) NOT NULL
        DEFAULT 'MiXeD,);--still-a-literal'
        COMMENT 'semi; parenthesis ) and comma,',
      `payload` JSON,
      CONSTRAINT `pk_edge_items` PRIMARY KEY (`id`),
      CONSTRAINT `ck_edge_items_payload` CHECK (
        (`label` <> 'CaseSensitive')
        AND (JSON_EXTRACT(`payload`, '$.a,b') IS NULL)
      )
    ) ENGINE=InnoDB COMMENT='table; boundary';
    # This whole CREATE-looking line is a comment:
    # CREATE TABLE ignored (id INTEGER);
    /* CREATE TABLE also_ignored (id INTEGER); */
    CREATE INDEX `ix_edge_items_label`
      ON `edge_items` (`label`(16) DESC);
    """
    # 调用 parse_sql 获取 parsed，供后续业务分支继续处理。
    parsed = parse_sql(sql)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(parsed) == {"edge_items"}
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = parsed["edge_items"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.primary_key == ("id",)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.indexes == {("label",)}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "'MiXeD,);--still-a-literal'" in table.columns["label"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "'semi; parenthesis ) and comma,'" in table.columns["label"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(table.checks) == 1
    # 调用 next 获取 check，供后续业务分支继续处理。
    check = next(iter(table.checks))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "'CaseSensitive'" in check
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "'$.a,b'" in check


# 业务意图：验证 方法 test_schema_parser_handles_engine_less_create_and_multi_action_alter 覆盖的业务场景、约束条件和异常边界。
def test_schema_parser_handles_engine_less_create_and_multi_action_alter() -> None:
    """验证 方法 test_schema_parser_handles_engine_less_create_and_multi_action_alter 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 sql，作为当前流程的中间状态或输出数据。
    sql = r"""
    CREATE TABLE alter_items (
      id BIGINT NOT NULL,
      CONSTRAINT pk_alter_items PRIMARY KEY (id)
    );
    ALTER TABLE alter_items
      ADD COLUMN note VARCHAR(64) DEFAULT 'A,b;)',
      ADD CONSTRAINT ck_alter_items_note CHECK (note <> 'x,y;'),
      ADD UNIQUE INDEX uq_alter_items_note (id, note),
      ADD INDEX ix_alter_items_note (note(8) DESC) USING BTREE;
    CREATE UNIQUE INDEX uq_alter_items_note_only
      ON alter_items (note(8));
    """
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = parse_sql(sql)["alter_items"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.primary_key == ("id",)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.columns["note"] == "varchar(64)default 'A,b;)'"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.checks == {"note<>'x,y;'"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.unique_constraints == {("id", "note"), ("note",)}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.indexes == {("note",)}


# 业务意图：验证 方法 test_schema_parser_rejects_unbalanced_boundaries 覆盖的业务场景、约束条件和异常边界。
def test_schema_parser_rejects_unbalanced_boundaries() -> None:
    """验证 方法 test_schema_parser_rejects_unbalanced_boundaries 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="unbalanced parenthesis"):
        # 调用 parse_sql 完成当前阶段的外部交互或状态处理。
        parse_sql("CREATE TABLE broken (id INTEGER;")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="unterminated quoted value"):
        # 调用 parse_sql 完成当前阶段的外部交互或状态处理。
        parse_sql("CREATE TABLE broken (label VARCHAR(8) DEFAULT 'open);")


# 业务意图：验证 方法 test_schema_compare_preserves_case_inside_default_literals 覆盖的业务场景、约束条件和异常边界。
def test_schema_compare_preserves_case_inside_default_literals() -> None:
    """验证 方法 test_schema_compare_preserves_case_inside_default_literals 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 actual，作为当前流程的中间状态或输出数据。
    actual = {"items": SqlTable(columns={"label": "varchar(8) default 'Alpha'"})}
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = {"items": SqlTable(columns={"label": "varchar(8) default 'alpha'"})}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compare(actual, expected) == [
        "items.label: definition SQL=varchar(8) default 'Alpha' ORM=varchar(8) default 'alpha'"
    ]


# 业务意图：验证 方法 test_foreign_key_targets_require_an_exact_ordered_candidate_key 覆盖的业务场景、约束条件和异常边界。
def test_foreign_key_targets_require_an_exact_ordered_candidate_key() -> None:
    """验证 方法 test_foreign_key_targets_require_an_exact_ordered_candidate_key 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 tables，作为当前流程的中间状态或输出数据。
    tables = {
        "lots": SqlTable(
            columns={
                "id": "bigint not null",
                "provider_account_id": "integer not null",
                "scope_key": "varchar(128) not null",
                "unit": "varchar(24) not null",
            },
            primary_key=("id",),
            unique_constraints={
                ("id", "provider_account_id", "scope_key", "unit"),
            },
            indexes={("id", "scope_key", "unit")},
        ),
        "ledger": SqlTable(
            foreign_keys={
                (
                    ("lot_id", "scope_key", "unit"),
                    "lots",
                    ("id", "scope_key", "unit"),
                )
            }
        ),
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert validate_foreign_key_targets(tables, source="test metadata") == [
        "test metadata: ledger foreign key ('lot_id', 'scope_key', 'unit') "
        "references lots('id', 'scope_key', 'unit'), which is not an exact "
        "ordered primary/unique key"
    ]

    # 调用 add 完成当前阶段的外部交互或状态处理。
    tables["lots"].unique_constraints.add(("id", "scope_key", "unit"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert validate_foreign_key_targets(tables, source="test metadata") == []


# 业务意图：验证 方法 test_current_release_foreign_keys_all_target_exact_candidate_keys 覆盖的业务场景、约束条件和异常边界。
def test_current_release_foreign_keys_all_target_exact_candidate_keys() -> None:
    """验证 方法 test_current_release_foreign_keys_all_target_exact_candidate_keys 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 parse_sql 获取 parsed，供后续业务分支继续处理。
    parsed = parse_sql(FULL_DDL.read_text(encoding="utf-8"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert validate_foreign_key_targets(parsed, source="release SQL") == []


# 业务意图：验证 方法 test_full_schema_projects_enterprise_catalog_ownership 覆盖的业务场景、约束条件和异常边界。
def test_full_schema_projects_enterprise_catalog_ownership() -> None:
    """验证 方法 test_full_schema_projects_enterprise_catalog_ownership 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 parse_sql 获取 parsed，供后续业务分支继续处理。
    parsed = parse_sql(FULL_DDL.read_text(encoding="utf-8"))
    # 准备 catalogs，作为当前流程的中间状态或输出数据。
    catalogs = parsed["quota_eq_rate_catalogs"]
    # 准备 rates，作为当前流程的中间状态或输出数据。
    rates = parsed["quota_eq_model_rates"]

    # 保证内部不变量成立，避免无效状态继续传播。
    assert catalogs.columns["enterprise_id"].startswith("integer not null")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "id") in catalogs.unique_constraints
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "catalog_code", "version_no") in catalogs.unique_constraints
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("enterprise_id", "status", "effective_from", "effective_to") in catalogs.indexes
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        ("enterprise_id",),
        "enterprises",
        ("id",),
    ) in catalogs.foreign_keys
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rates.columns["enterprise_id"].startswith("integer not null")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        "enterprise_id",
        "catalog_id",
        "collection_id",
        "service_tier",
        "usage_dimension",
    ) in rates.unique_constraints
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        ("enterprise_id", "catalog_id"),
        "quota_eq_rate_catalogs",
        ("enterprise_id", "id"),
    ) in rates.foreign_keys


# 业务意图：验证 方法 test_full_schema_projects_raw_windows_and_tenant_safe_facts 覆盖的业务场景、约束条件和异常边界。
def test_full_schema_projects_raw_windows_and_tenant_safe_facts() -> None:
    """验证 方法 test_full_schema_projects_raw_windows_and_tenant_safe_facts 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 parse_sql 获取 parsed，供后续业务分支继续处理。
    parsed = parse_sql(FULL_DDL.read_text(encoding="utf-8"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "account_quota_window_epochs",
        "account_window_capacity_estimates",
        "account_window_capacity_valuations",
    }.isdisjoint(parsed)
    # 准备 windows，作为当前流程的中间状态或输出数据。
    windows = parsed["account_quota_windows"]
    # 准备 guardrails，作为当前流程的中间状态或输出数据。
    guardrails = parsed["account_window_guardrail_policies"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "native_resource_code",
        "remaining_value",
        "utilization",
        "reset_at",
        "reset_count_cycle_id",
        "current_cycle_reset_count",
        "last_reset_marker",
    } <= set(windows.columns)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"epoch_id", "capacity_estimate_id", "reset_detected_at"}.isdisjoint(windows.columns)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"minimum_confidence_score", "pinned_capacity_estimate_id", "reset_rule"}.isdisjoint(guardrails.columns)

    # 遍历 (('gateway_requests', 'quota_eq_rate_catalog_id'), ('quota_reservations…，逐项执行当前集合的处理逻辑。
    for table_name, catalog_column in (
        ("usage_records", "quota_eq_rate_catalog_id"),
    ):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (
            ("enterprise_id", catalog_column),
            "quota_eq_rate_catalogs",
            ("enterprise_id", "id"),
        ) in parsed[table_name].foreign_keys












# 业务意图：验证 方法 test_schema_compare_is_bidirectional_for_unique_index_and_foreign_key 覆盖的业务场景、约束条件和异常边界。
def test_schema_compare_is_bidirectional_for_unique_index_and_foreign_key() -> None:
    """验证 方法 test_schema_compare_is_bidirectional_for_unique_index_and_foreign_key 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = {
        "items": SqlTable(
            columns={
                "id": "bigint not null",
                "enterprise_id": "integer not null",
                "parent_id": "bigint",
            },
            primary_key=("id",),
            unique_constraints={("enterprise_id", "id")},
            checks={"enterprise_id>0"},
            indexes={("parent_id",)},
            foreign_keys={(("parent_id",), "parents", ("id",))},
        )
    }
    # 准备 actual，作为当前流程的中间状态或输出数据。
    actual = {
        "items": SqlTable(
            columns={
                "id": "bigint not null",
                "enterprise_id": "integer not null",
                "parent_id": "integer",
            },
            primary_key=("enterprise_id", "id"),
            unique_constraints={("id",)},
            checks={"enterprise_id>=0"},
            indexes={("enterprise_id",)},
            foreign_keys={(("enterprise_id",), "parents", ("id",))},
        )
    }
    # 调用 compare 获取 differences，供后续业务分支继续处理。
    differences = compare(actual, expected)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "items: missing SQL unique ('enterprise_id', 'id')" in differences
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "items: extra SQL unique ('id',)" in differences
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "items: primary key SQL=('enterprise_id', 'id') ORM=('id',)" in differences
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "items.parent_id: definition SQL=integer ORM=bigint" in differences
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "items: missing SQL check enterprise_id>0" in differences
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "items: extra SQL check enterprise_id>=0" in differences
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "items: missing SQL index ('parent_id',)" in differences
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "items: extra SQL index ('enterprise_id',)" in differences
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "items: missing SQL foreign key (('parent_id',), 'parents', ('id',))" in differences
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "items: extra SQL foreign key (('enterprise_id',), 'parents', ('id',))" in differences


# 业务意图：验证 方法 test_mysql_client_major_accepts_mysql_8_and_9 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    ("version_output", "expected"),
    [
        ("mysql  Ver 8.4.5 for Win64 on x86_64", 8),
        ("mysql  Ver 9.3.0 for Win64 on x86_64", 9),
    ],
)
def test_mysql_client_major_accepts_mysql_8_and_9(
    monkeypatch: pytest.MonkeyPatch,
    version_output: str,
    expected: int,
) -> None:
    """验证 方法 test_mysql_client_major_accepts_mysql_8_and_9 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        "tools.validate_mysql_release.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(stdout=version_output, stderr="", returncode=0),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _mysql_client_major("mysql") == expected


# 业务意图：验证 方法 test_mysql_client_discovers_versioned_windows_installations 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize("major", [8, 9])
def test_mysql_client_discovers_versioned_windows_installations(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    major: int,
) -> None:
    """验证 方法 test_mysql_client_discovers_versioned_windows_installations 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 executable，作为当前流程的中间状态或输出数据。
    executable = tmp_path / "MySQL" / f"MySQL Server {major}.4" / "bin" / "mysql.exe"
    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    executable.parent.mkdir(parents=True)
    # 调用 write_bytes 完成当前阶段的外部交互或状态处理。
    executable.write_bytes(b"test executable placeholder")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("tools.validate_mysql_release.shutil.which", lambda name: None)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        "tools.validate_mysql_release._mysql_client_major",
        lambda candidate: major,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert mysql_client(search_roots=[tmp_path]) == str(executable)


# 业务意图：验证 方法 test_release_database_rewrite_never_accepts_configured_or_unsafe_schema 覆盖的业务场景、约束条件和异常边界。
def test_release_database_rewrite_never_accepts_configured_or_unsafe_schema() -> None:
    """验证 方法 test_release_database_rewrite_never_accepts_configured_or_unsafe_schema 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 review_schema，作为当前流程的中间状态或输出数据。
    review_schema = "tokenplatform_sql_review_abcdef123456"
    # 调用 rewrite_release_database 获取 rewritten，供后续业务分支继续处理。
    rewritten = rewrite_release_database(
        "CREATE DATABASE `tokenplatform`; USE `tokenplatform`; "
        "SELECT * FROM `tokenplatform`.`providers` "
        "WHERE table_schema='tokenplatform';",
        review_schema,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "`tokenplatform`" not in rewritten
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "'tokenplatform'" not in rewritten
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rewritten.count(review_schema) == 4

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="unsafe temporary schema"):
        # 调用 rewrite_release_database 完成当前阶段的外部交互或状态处理。
        rewrite_release_database("USE `tokenplatform`;", "tokenplatform")


# 业务意图：验证 方法 test_seed_snapshot_idempotency_checks_table_count_and_content 覆盖的业务场景、约束条件和异常边界。
def test_seed_snapshot_idempotency_checks_table_count_and_content() -> None:
    """验证 方法 test_seed_snapshot_idempotency_checks_table_count_and_content 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 baseline，作为当前流程的中间状态或输出数据。
    baseline = {"providers": (2, "digest-a"), "roles": (5, "digest-b")}
    # 调用 assert_idempotent_snapshots 完成当前阶段的外部交互或状态处理。
    assert_idempotent_snapshots(baseline, dict(baseline), label="seed")

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="row-count idempotent"):
        # 调用 assert_idempotent_snapshots 完成当前阶段的外部交互或状态处理。
        assert_idempotent_snapshots(
            baseline,
            {"providers": (3, "digest-a"), "roles": (5, "digest-b")},
            label="seed",
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="row-content idempotent"):
        # 调用 assert_idempotent_snapshots 完成当前阶段的外部交互或状态处理。
        assert_idempotent_snapshots(
            baseline,
            {"providers": (2, "changed"), "roles": (5, "digest-b")},
            label="seed",
        )


# 业务意图：验证 方法 test_mysql_check_probe_requires_a_real_constraint_violation 覆盖的业务场景、约束条件和异常边界。
def test_mysql_check_probe_requires_a_real_constraint_violation() -> None:
    """验证 方法 test_mysql_check_probe_requires_a_real_constraint_violation 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 statements，作为当前流程的中间状态或输出数据。
    statements: list[str] = []

    # 业务意图：封装测试场景使用的类型 FakeCursor 状态、数据或协议替身。
    class FakeCursor:
        """封装测试场景使用的类型 FakeCursor 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 __enter__ 所需的输入、状态或替身。
        def __enter__(self):
            """为测试场景构造 方法 __enter__ 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self

        # 业务意图：为测试场景构造 方法 __exit__ 所需的输入、状态或替身。
        def __exit__(self, exc_type, exc, traceback):
            """为测试场景构造 方法 __exit__ 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False

        # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
        def execute(self, statement, parameters=None):
            """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
            # 调用 append 完成当前阶段的外部交互或状态处理。
            statements.append(statement)
            # 根据 statement.startswith('INSERT') 选择对应业务分支。
            if statement.startswith("INSERT"):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise pymysql.err.OperationalError(3819, "check constraint violated")

    # 业务意图：封装测试场景使用的类型 FakeConnection 状态、数据或协议替身。
    class FakeConnection:
        """封装测试场景使用的类型 FakeConnection 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 cursor 所需的输入、状态或替身。
        def cursor(self):
            """为测试场景构造 方法 cursor 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return FakeCursor()

    # 调用 _probe_check_constraint_enforcement 完成当前阶段的外部交互或状态处理。
    _probe_check_constraint_enforcement(
        FakeConnection(),
        "tokenplatform_sql_review_abcdef123456",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert statements[0] == "START TRANSACTION"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert statements[-1] == "ROLLBACK"


# 业务意图：验证 方法 test_mysql_negative_probes_use_real_dml_and_always_rollback 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    ("probe", "target_table", "error_code", "error_message"),
    [
        (
            _probe_cross_scope_credential_account,
            "provider_accounts",
            1452,
            "CONSTRAINT `fk_provider_accounts_credential_scope` fails",
        ),
        (
            _probe_cross_provider_pool_membership,
            "account_pool_memberships",
            1452,
            "CONSTRAINT `fk_pool_memberships_account_scope` fails",
        ),
        (
            _probe_projection_equation,
            "quota_balance_projections",
            3819,
            "Check constraint 'projection equation' is violated",
        ),
    ],
)
def test_mysql_negative_probes_use_real_dml_and_always_rollback(
    probe,
    target_table: str,
    error_code: int,
    error_message: str,
) -> None:
    """验证 方法 test_mysql_negative_probes_use_real_dml_and_always_rollback 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 statements，作为当前流程的中间状态或输出数据。
    statements: list[tuple[str, object]] = []

    # 业务意图：封装测试场景使用的类型 FakeCursor 状态、数据或协议替身。
    class FakeCursor:
        """封装测试场景使用的类型 FakeCursor 状态、数据或协议替身。"""

        # 准备 lastrowid，作为当前流程的中间状态或输出数据。
        lastrowid = 1000

        # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
        def __init__(self):
            """初始化 方法 __init__ 所属对象的状态和依赖。"""
            # 准备 self.row，作为当前流程的中间状态或输出数据。
            self.row = None

        # 业务意图：为测试场景构造 方法 __enter__ 所需的输入、状态或替身。
        def __enter__(self):
            """为测试场景构造 方法 __enter__ 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self

        # 业务意图：为测试场景构造 方法 __exit__ 所需的输入、状态或替身。
        def __exit__(self, exc_type, exc, traceback):
            """为测试场景构造 方法 __exit__ 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False

        # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
        def execute(self, statement, parameters=None):
            """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
            # 调用 append 完成当前阶段的外部交互或状态处理。
            statements.append((statement, parameters))
            # 调用 join 获取 normalized，供后续业务分支继续处理。
            normalized = " ".join(statement.split())
            # 根据 normalized.startswith('SELECT `id` FROM') and '`.`enterprises`' in normalized 选择对应业务分支。
            if normalized.startswith("SELECT `id` FROM") and "`.`enterprises`" in normalized:
                # 准备 self.row，作为当前流程的中间状态或输出数据。
                self.row = (1,)
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return
            # 根据 normalized.startswith('SELECT enterprise_id, quota_account_id') 选择对应业务分支。
            if normalized.startswith("SELECT enterprise_id, quota_account_id"):
                # 准备 self.row，作为当前流程的中间状态或输出数据。
                self.row = (1, 4001)
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return
            # 根据 normalized.startswith(('INSERT INTO', 'UPDATE')) 选择对应业务分支。
            if normalized.startswith(("INSERT INTO", "UPDATE")):
                # 根据 f'`.`{target_table}`' in normalized 选择对应业务分支。
                if f"`.`{target_table}`" in normalized:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise pymysql.err.OperationalError(error_code, error_message)
                # 准备 self.lastrowid，作为当前流程的中间状态或输出数据。
                self.lastrowid += 1

        # 业务意图：为测试场景构造 方法 fetchone 所需的输入、状态或替身。
        def fetchone(self):
            """为测试场景构造 方法 fetchone 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self.row

    # 业务意图：封装测试场景使用的类型 FakeConnection 状态、数据或协议替身。
    class FakeConnection:
        """封装测试场景使用的类型 FakeConnection 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 cursor 所需的输入、状态或替身。
        def cursor(self):
            """为测试场景构造 方法 cursor 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return FakeCursor()

    # 调用 probe 完成当前阶段的外部交互或状态处理。
    probe(FakeConnection(), "tokenplatform_sql_review_abcdef123456")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert statements[0][0] == "START TRANSACTION"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert statements[-1][0] == "ROLLBACK"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(statement == "START TRANSACTION" for statement, _ in statements) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(statement == "ROLLBACK" for statement, _ in statements) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert any(f"`.`{target_table}`" in " ".join(statement.split()) for statement, _ in statements)


# 业务意图：验证 方法 test_mysql_rejection_probe_does_not_count_fixture_failure_as_success 覆盖的业务场景、约束条件和异常边界。
def test_mysql_rejection_probe_does_not_count_fixture_failure_as_success() -> None:
    """验证 方法 test_mysql_rejection_probe_does_not_count_fixture_failure_as_success 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 statements，作为当前流程的中间状态或输出数据。
    statements: list[str] = []

    # 业务意图：封装测试场景使用的类型 FakeCursor 状态、数据或协议替身。
    class FakeCursor:
        """封装测试场景使用的类型 FakeCursor 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 __enter__ 所需的输入、状态或替身。
        def __enter__(self):
            """为测试场景构造 方法 __enter__ 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self

        # 业务意图：为测试场景构造 方法 __exit__ 所需的输入、状态或替身。
        def __exit__(self, exc_type, exc, traceback):
            """为测试场景构造 方法 __exit__ 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False

        # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
        def execute(self, statement, parameters=None):
            """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
            # 调用 append 完成当前阶段的外部交互或状态处理。
            statements.append(statement)

    # 业务意图：封装测试场景使用的类型 FakeConnection 状态、数据或协议替身。
    class FakeConnection:
        """封装测试场景使用的类型 FakeConnection 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 cursor 所需的输入、状态或替身。
        def cursor(self):
            """为测试场景构造 方法 cursor 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return FakeCursor()

    # 业务意图：为测试场景构造 方法 fail_prepare 所需的输入、状态或替身。
    def fail_prepare(_cursor):
        """为测试场景构造 方法 fail_prepare 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise pymysql.err.OperationalError(1452, "fixture foreign key failed")

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="setup failed with MySQL error code 1452"):
        # 调用 _transactional_rejection_probe 完成当前阶段的外部交互或状态处理。
        _transactional_rejection_probe(
            FakeConnection(),
            "tokenplatform_sql_review_abcdef123456",
            label="fixture failure",
            expected_error_codes={1452},
            prepare=fail_prepare,
            violate=lambda cursor, context: None,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert statements == ["START TRANSACTION", "ROLLBACK"]


# 业务意图：验证 方法 test_mysql_rejection_probe_rejects_an_unenforced_constraint 覆盖的业务场景、约束条件和异常边界。
def test_mysql_rejection_probe_rejects_an_unenforced_constraint() -> None:
    """验证 方法 test_mysql_rejection_probe_rejects_an_unenforced_constraint 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 statements，作为当前流程的中间状态或输出数据。
    statements: list[str] = []

    # 业务意图：封装测试场景使用的类型 FakeCursor 状态、数据或协议替身。
    class FakeCursor:
        """封装测试场景使用的类型 FakeCursor 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 __enter__ 所需的输入、状态或替身。
        def __enter__(self):
            """为测试场景构造 方法 __enter__ 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self

        # 业务意图：为测试场景构造 方法 __exit__ 所需的输入、状态或替身。
        def __exit__(self, exc_type, exc, traceback):
            """为测试场景构造 方法 __exit__ 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False

        # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
        def execute(self, statement, parameters=None):
            """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
            # 调用 append 完成当前阶段的外部交互或状态处理。
            statements.append(statement)

    # 业务意图：封装测试场景使用的类型 FakeConnection 状态、数据或协议替身。
    class FakeConnection:
        """封装测试场景使用的类型 FakeConnection 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 cursor 所需的输入、状态或替身。
        def cursor(self):
            """为测试场景构造 方法 cursor 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return FakeCursor()

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="accepted invalid row"):
        # 调用 _transactional_rejection_probe 完成当前阶段的外部交互或状态处理。
        _transactional_rejection_probe(
            FakeConnection(),
            "tokenplatform_sql_review_abcdef123456",
            label="unenforced constraint",
            expected_error_codes={3819},
            prepare=lambda cursor: None,
            violate=lambda cursor, context: None,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert statements == ["START TRANSACTION", "ROLLBACK"]


# 业务意图：验证 方法 test_release_paths_point_only_to_domain_artifacts 覆盖的业务场景、约束条件和异常边界。
def test_release_paths_point_only_to_domain_artifacts() -> None:
    """验证 方法 test_release_paths_point_only_to_domain_artifacts 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert FULL_DDL.name == "initial_schema.sql"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRODUCTION_SEED.name == "seed_data_full.sql"


# 业务意图：验证 方法 test_renderer_is_byte_deterministic_across_fresh_processes 覆盖的业务场景、约束条件和异常边界。
def test_renderer_is_byte_deterministic_across_fresh_processes() -> None:
    """验证 方法 test_renderer_is_byte_deterministic_across_fresh_processes 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 script，作为当前流程的中间状态或输出数据。
    script = (
        "import hashlib;"
        "from tools.render_schema import render,target_metadata;"
        "print(hashlib.sha256(render(target_metadata()).encode('utf-8')).hexdigest())"
    )
    # 准备 hashes，作为当前流程的中间状态或输出数据。
    hashes = {
        subprocess.check_output(
            [sys.executable, "-c", script],
            cwd=FULL_DDL.parents[3],
            text=True,
        ).strip()
        for _ in range(2)
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(hashes) == 1
