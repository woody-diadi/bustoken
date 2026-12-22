"""Executable BE-00 inventory and contract gates."""

# 模块说明：实现 test_quota_eq_be00_contract 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 pytest 依赖，使 test_quota_eq_be00_contract 使用标准接口完成其职责
import pytest

from tools import quota_eq_be00_inventory as inventory_tool

# 复用真实实现 tools.quota_eq_be00_contract，避免在本模块复制其规则
from tools.quota_eq_be00_contract import (
    API_COMMON_CONTRACT,
    DELETE_ROUTE_DECISIONS,
    DELETE_TABLE_DECISIONS,
    EXCLUDED_TARGET_TABLES,
    TARGET_SCHEMA_CONTRACTS,
)

# 复用真实实现 tools.quota_eq_be00_inventory，避免在本模块复制其规则
from tools.quota_eq_be00_inventory import SURFACE_CONTRACT_SHA256, build_inventory


# 业务意图：为测试场景构造 方法 inventory 所需的输入、状态或替身。
@pytest.fixture(scope="module")
def inventory():
    """为测试场景构造 方法 inventory 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return build_inventory()


# 业务意图：验证 方法 test_be00_inventory_is_reproducible_and_fully_classified 覆盖的业务场景、约束条件和异常边界。
def test_public_inventory_references_only_the_distributed_contract(inventory) -> None:
    assert inventory["metadata"] == {
        "task": "BE-00",
        "surface_contract": "test/fixtures/quota_eq/surface_contract.json",
        "surface_contract_sha256": SURFACE_CONTRACT_SHA256,
    }


def test_be00_inventory_is_reproducible_and_fully_classified(inventory) -> None:
    """验证 方法 test_be00_inventory_is_reproducible_and_fully_classified 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(inventory["routes"]["baseline"]) == 145
    # 准备 actions，作为当前流程的中间状态或输出数据。
    actions = [row["decision"]["action"] for row in inventory["routes"]["baseline"]]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {action: actions.count(action) for action in set(actions)} == {
        "retain": 79,
        "replace": 58,
        "delete": 8,
    }


# 业务意图：验证 方法 test_every_route_and_frontend_call_has_a_parity_decision 覆盖的业务场景、约束条件和异常边界。
def test_every_route_and_frontend_call_has_a_parity_decision(inventory) -> None:
    """验证 方法 test_every_route_and_frontend_call_has_a_parity_decision 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 route_actions，作为当前流程的中间状态或输出数据。
    route_actions = {row["decision"]["action"] for row in inventory["routes"]["baseline"]}
    # 准备 frontend_actions，作为当前流程的中间状态或输出数据。
    frontend_actions = {row["decision"]["action"] for row in inventory["frontend_calls"]}

    # 保证内部不变量成立，避免无效状态继续传播。
    assert route_actions == {"retain", "replace", "delete"}
    # Deleted frontend calls must disappear; surviving calls may therefore no
    # longer contain the `delete` category after the terminal cutover.
    assert frontend_actions <= {"retain", "replace", "delete"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "unclassified" not in frontend_actions
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"retain", "replace"} <= frontend_actions
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(row["decision"]["design_refs"] for row in inventory["routes"]["baseline"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(row["decision"]["design_refs"] for row in inventory["frontend_calls"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        (row["method"], row["path"]) for row in inventory["routes"]["baseline"] if row["decision"]["action"] == "delete"
    } == set(DELETE_ROUTE_DECISIONS)


# 业务意图：验证 方法 test_terminal_orm_and_ddl_are_aligned_after_the_frozen_baseline 覆盖的业务场景、约束条件和异常边界。
def test_terminal_orm_and_ddl_are_aligned_after_the_frozen_baseline(inventory) -> None:
    """验证 方法 test_terminal_orm_and_ddl_are_aligned_after_the_frozen_baseline 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 orm_tables，作为当前流程的中间状态或输出数据。
    orm_tables = inventory["schema"]["orm_tables"]

    # 1.12.7 企业集合最终全量结构，移除旧路由发布表。
    assert len(orm_tables) == 131
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {row["table"] for row in orm_tables} == set(inventory["schema"]["ddl_order"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(DELETE_TABLE_DECISIONS).isdisjoint(row["table"] for row in orm_tables)


# 业务意图：验证 方法 test_target_schema_placeholders_cover_every_approved_add_or_rebuild 覆盖的业务场景、约束条件和异常边界。
def test_target_schema_placeholders_cover_every_approved_add_or_rebuild() -> None:
    """验证 方法 test_target_schema_placeholders_cover_every_approved_add_or_rebuild 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 names，作为当前流程的中间状态或输出数据。
    names = [contract.table for contract in TARGET_SCHEMA_CONTRACTS]
    # 准备 order_by_name，作为当前流程的中间状态或输出数据。
    order_by_name = {contract.table: contract.order for contract in TARGET_SCHEMA_CONTRACTS}

    # 保证内部不变量成立，避免无效状态继续传播。
    # 原生账本退出，两个容量观测契约加入；其余领域身份保持稳定。
    assert len(names) == 39
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(names) == len(set(names))
    # 保证内部不变量成立，避免无效状态继续传播。
    # 移除的历史序号不重新分配，其他契约顺序保持稳定。
    assert [contract.order for contract in TARGET_SCHEMA_CONTRACTS] == [n for n in range(1, 43) if n not in (32, 33, 35)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(names).isdisjoint(EXCLUDED_TARGET_TABLES)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {contract.table for contract in TARGET_SCHEMA_CONTRACTS if contract.action == "rebuild"} == {
        "account_window_reservations",
        "quota_balance_projections",
        "quota_ledger_entries",
        "quota_reservations",
        "usage_records",
    }
    # 遍历 TARGET_SCHEMA_CONTRACTS，逐项执行当前集合的处理逻辑。
    for contract in TARGET_SCHEMA_CONTRACTS:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert contract.required_columns
        # 保证内部不变量成立，避免无效状态继续传播。
        assert contract.design_refs
        # 保证内部不变量成立，避免无效状态继续传播。
        assert all(
            dependency not in order_by_name or order_by_name[dependency] < contract.order
            for dependency in contract.dependencies
        )


# 业务意图：验证 方法 test_common_api_contract_freezes_precision_time_permission_and_idempotency 覆盖的业务场景、约束条件和异常边界。
def test_common_api_contract_freezes_precision_time_permission_and_idempotency() -> None:
    """验证 方法 test_common_api_contract_freezes_precision_time_permission_and_idempotency 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert API_COMMON_CONTRACT["response_envelope"]["required_keys"] == ("code", "message", "data")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert API_COMMON_CONTRACT["pagination"]["data_keys"] == (
        "items",
        "page",
        "per_page",
        "total",
        "pages",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert API_COMMON_CONTRACT["decimal"]["transport"].startswith("JSON string")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert API_COMMON_CONTRACT["decimal"]["zero"] == "0.000000000000"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert API_COMMON_CONTRACT["time"]["database"] == "UTC DATETIME(6)"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert API_COMMON_CONTRACT["time"]["interval"] == "[start, end)"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert API_COMMON_CONTRACT["permission"]["authorization_order"][0] == "enterprise_id"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert API_COMMON_CONTRACT["idempotency"]["same_key_different_hash"].startswith("409")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "SHA-256" in API_COMMON_CONTRACT["idempotency"]["payload_hash"]

def test_current_validation_keeps_historical_differences_separate(inventory, monkeypatch, capsys):
    from tools import validate_fullstack_release

    monkeypatch.setattr(inventory_tool, "build_inventory", lambda: inventory)
    monkeypatch.setattr(validate_fullstack_release, "validate", lambda: [])
    assert inventory_tool.main([]) == 0
    current = capsys.readouterr().out
    assert "Current inventory and full-stack checks passed" in current
    assert "current_routes=" in current and "baseline_routes=145" in current
    assert f"current_http_operations={sum(bool(r['method']) for r in inventory['routes']['current'])}" in current
    assert inventory_tool.main(["compare-baseline"]) == 1
    assert "frozen 145-route baseline" in capsys.readouterr().out
    monkeypatch.setattr(validate_fullstack_release, "validate", lambda: ["missing required route"])
    assert inventory_tool.main(["check"]) == 1
    assert "missing required route" in capsys.readouterr().out


def test_current_inventory_keeps_rejecting_real_contract_drift(inventory):
    modified = dict(inventory, schema=dict(inventory["schema"]))
    schema = modified["schema"]
    schema["ddl_order"] = schema["ddl_order"][:-1]
    schema["target_tables"] = [dict(row) for row in schema["target_tables"]]
    schema["target_tables"][0]["order"] = 32
    errors = inventory_tool.validate_inventory(modified)
    assert any("ORM/DDL table set mismatch" in failure for failure in errors)
    assert any("target schema order" in failure for failure in errors)
