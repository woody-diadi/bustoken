"""Strict full-schema equivalence for current install/upgrade verification."""

# 装配 deepcopy 依赖，使 test_linux_deploy_schema_recovery 使用标准接口完成其职责
from copy import deepcopy

# 装配 pytest 依赖，使 test_linux_deploy_schema_recovery 使用标准接口完成其职责
import pytest

# 装配 deploy 依赖，使 test_linux_deploy_schema_recovery 使用标准接口完成其职责
from tools import linux_deploy as deploy


def definitions() -> dict:
    """Use the incident's two JSON columns without any production row values."""
    # 将 此分支约定的值 交还调用方，作为 definitions 的处理结果
    return {
        "tables": [["rules", "BASE TABLE", "InnoDB", "utf8mb4_0900_ai_ci"]],
        "columns": [
            ["rules", "tier_pricing", 13, "json", "YES", None, "", None, ""],
            ["rules", "payg_schedule", 14, "json", "YES", None, "", None, ""],
        ],
        "indexes": [["rules", "ordered_index", 0, 1, "a"], ["rules", "ordered_index", 0, 2, "b"]],
        "keys": [["rules", "ordered_fk", "a", 1], ["rules", "ordered_fk", "b", 2]],
    }


def reordered(expected: dict) -> dict:
    """Change only physical column order, preserving each column's complete definition."""
    # 保留 actual 的实际执行结果，供 reordered 核对行为
    actual = deepcopy(expected)
    # 调用 actual[索引].reverse 完成 reordered 此阶段的边界操作
    actual["columns"].reverse()
    # 逐轮处理 enumerate、actual，使 reordered 按声明的范围推进
    for position, row in enumerate(actual["columns"], 13):
        # 为 reordered 准备 row[2] 场景数据
        row[2] = position
    # 将 actual 交还调用方，作为 reordered 的处理结果
    return actual


# 验证 release_comparison_ignores_only_physical_column_order 场景，使用独立测试输入和断言
def test_release_comparison_ignores_only_physical_column_order() -> None:
    # 为 release_comparison_ignores_only_physical_column_order 准备 expected 场景数据
    expected = definitions()
    # 保留 actual 的实际执行结果，供 release_comparison_ignores_only_physical_column_order 核对行为
    actual = reordered(expected)
    # 为 release_comparison_ignores_only_physical_column_order 准备 preserved 场景数据
    preserved = deepcopy(actual)
    # 核对 deploy.schema_differences、actual、expected 满足 release_comparison_ignores_only_physical_column_order 的预期契约
    assert deploy.schema_differences(actual, expected) == []
    # 核对 actual、preserved 满足 release_comparison_ignores_only_physical_column_order 的预期契约
    assert actual == preserved
    # Saved drift evidence remains byte-for-byte sensitive, including column position.
    assert deploy.digest(deploy.encode(actual)) != deploy.digest(deploy.encode(expected))


# 验证 column_definition_changes_still_fail 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "field,value",
    [
        (0, "other"),
        (1, "renamed"),
        (3, "text"),
        (4, "NO"),
        (5, "{}"),
        (6, "INVISIBLE"),
        (7, "utf8mb4_bin"),
        (8, "1 + 1"),
    ],
)
def test_column_definition_changes_still_fail(field: int, value: str) -> None:
    # 为 column_definition_changes_still_fail 准备 expected 场景数据
    expected = definitions()
    # 保留 actual 的实际执行结果，供 column_definition_changes_still_fail 核对行为
    actual = reordered(expected)
    # 保留 actual['columns'][0][field] 的实际执行结果，供 column_definition_changes_still_fail 核对行为
    actual["columns"][0][field] = value
    # 核对 deploy.schema_differences、actual、expected 满足 column_definition_changes_still_fail 的预期契约
    assert deploy.schema_differences(actual, expected) == ["columns"]


# 验证 order_inside_indexes_and_foreign_keys_is_significant 场景，使用独立测试输入和断言
@pytest.mark.parametrize("group", ["indexes", "keys"])
def test_order_inside_indexes_and_foreign_keys_is_significant(group: str) -> None:
    # 为 order_inside_indexes_and_foreign_keys_is_significant 准备 expected 场景数据
    expected = definitions()
    # 保留 actual 的实际执行结果，供 order_inside_indexes_and_foreign_keys_is_significant 核对行为
    actual = deepcopy(expected)
    # 调用 actual[索引].reverse 完成 test_order_inside_indexes_and_foreign_keys_is_significant 此阶段的边界操作
    actual[group].reverse()
    # 核对 deploy.schema_differences、actual、expected、group 满足 order_inside_indexes_and_foreign_keys_is_significant 的预期契约
    assert deploy.schema_differences(actual, expected) == [group]


# 验证 missing_or_extra_definitions_cannot_pass 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "change", ["missing_column", "extra_column", "duplicate_column", "missing_group", "extra_group"]
)
def test_missing_or_extra_definitions_cannot_pass(change: str) -> None:
    # 为 missing_or_extra_definitions_cannot_pass 准备 expected 场景数据
    expected = definitions()
    # 保留 actual 的实际执行结果，供 missing_or_extra_definitions_cannot_pass 核对行为
    actual = deepcopy(expected)
    # 依据 change 区分处理路径，保证 test_missing_or_extra_definitions_cannot_pass 只执行适用分支
    if change == "missing_column":
        # 通过 actual[索引].pop 维护 test_missing_or_extra_definitions_cannot_pass 的阶段集合，使后续成员处理基于最新状态
        actual["columns"].pop()
    # 依据 change 区分处理路径，保证 test_missing_or_extra_definitions_cannot_pass 只执行适用分支
    elif change in {"extra_column", "duplicate_column"}:
        # 通过 actual[索引].append 维护 test_missing_or_extra_definitions_cannot_pass 的阶段集合，使后续成员处理基于最新状态
        actual["columns"].append(deepcopy(actual["columns"][0]))
        # 依据 change 区分处理路径，保证 test_missing_or_extra_definitions_cannot_pass 只执行适用分支
        if change == "extra_column":
            # 保留 actual['columns'][-1][1] 的实际执行结果，供 missing_or_extra_definitions_cannot_pass 核对行为
            actual["columns"][-1][1] = "extra"
    # 依据 change 区分处理路径，保证 test_missing_or_extra_definitions_cannot_pass 只执行适用分支
    elif change == "missing_group":
        # 删除 actual['indexes']
        del actual["indexes"]
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 保留 actual['views'] 的实际执行结果，供 missing_or_extra_definitions_cannot_pass 核对行为
        actual["views"] = []
    # 核对 deploy.schema_differences、actual、expected 满足 missing_or_extra_definitions_cannot_pass 的预期契约
    assert deploy.schema_differences(actual, expected)
