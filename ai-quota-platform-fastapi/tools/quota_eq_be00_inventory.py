"""Validate the current release and inspect the frozen BE-00 design inventory.

The default check verifies current API, navigation and schema contracts.
Use compare-baseline only to inspect differences with the pre-migration application.
That report exits with status 1 when the old and current versions differ.
"""

from __future__ import annotations

# 装配 argparse 依赖，使 quota_eq_be00_inventory 使用标准接口完成其职责
import argparse

# 装配 Iterable 依赖，使 quota_eq_be00_inventory 使用标准接口完成其职责
from collections.abc import Iterable

# 装配 asdict 依赖，使 quota_eq_be00_inventory 使用标准接口完成其职责
from dataclasses import asdict

# 装配 hashlib 依赖，使 quota_eq_be00_inventory 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 quota_eq_be00_inventory 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 quota_eq_be00_inventory 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 quota_eq_be00_inventory 使用标准接口完成其职责
import re

# 装配 sys 依赖，使 quota_eq_be00_inventory 使用标准接口完成其职责
import sys

# 装配 Any 依赖，使 quota_eq_be00_inventory 使用标准接口完成其职责
from typing import Any


# 准备 _IMPORT_ROOT，作为当前流程的中间状态或输出数据。
_IMPORT_ROOT = Path(__file__).resolve().parents[1]
# 根据 str(_IMPORT_ROOT) not in sys.path 选择对应业务分支。
if str(_IMPORT_ROOT) not in sys.path:
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    sys.path.insert(0, str(_IMPORT_ROOT))

# 复用共享边界 tools.quota_eq_be00_contract，避免在本模块复制其规则
from tools.quota_eq_be00_contract import (  # noqa: E402
    API_COMMON_CONTRACT,
    BASELINE_COUNTS,
    DELETE_TABLE_DECISIONS,
    EXCLUDED_TARGET_TABLES,
    LEGACY_FIELD_DECISIONS,
    TARGET_SCHEMA_CONTRACTS,
    classify_frontend_call,
    classify_route,
    classify_table,
)


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
# 准备 QUOTA_EQ_FIXTURE_ROOT，作为当前流程的中间状态或输出数据。
QUOTA_EQ_FIXTURE_ROOT = PROJECT_ROOT / "test/fixtures/quota_eq"
# 准备 BASELINE_DOCUMENT，作为当前流程的中间状态或输出数据。
# 准备 PARITY_DOCUMENT，作为当前流程的中间状态或输出数据。
# 准备 NAVIGATION_FILE，作为当前流程的中间状态或输出数据。
NAVIGATION_FILE = PROJECT_ROOT / "frontend/src/router/navigation.js"
# 准备 FRONTEND_ROOT，作为当前流程的中间状态或输出数据。
FRONTEND_ROOT = PROJECT_ROOT / "frontend/src"
# 准备 TEST_ROOT，作为当前流程的中间状态或输出数据。
TEST_ROOT = PROJECT_ROOT / "test/unit"
# 准备 DDL_FILE，作为当前流程的中间状态或输出数据。
DDL_FILE = PROJECT_ROOT / "docs/sql/full/initial_schema.sql"
# 准备 PRODUCTION_SEED，作为当前流程的中间状态或输出数据。
PRODUCTION_SEED = PROJECT_ROOT / "docs/sql/seed/seed_data_full.sql"
# 准备 BE00_CONTRACT_TEST，作为当前流程的中间状态或输出数据。
BE00_CONTRACT_TEST = "test/unit/test_quota_eq_be00_contract.py"


# 调用 compile 获取 ROUTE_ROW_RE，供后续业务分支继续处理。
ROUTE_ROW_RE = re.compile(r"^\| `(?P<method>[^`]*)` \| `(?P<path>[^`]+)` \|$")
# 调用 compile 获取 NAVIGATION_ROW_RE，供后续业务分支继续处理。
NAVIGATION_ROW_RE = re.compile(r"^\| `(?P<path>[^`]+)` \| `(?P<name>[^`]+)` \| `(?P<component>[^`]+)` \|$")
# 调用 compile 获取 PARITY_NAV_ROW_RE，供后续业务分支继续处理。
PARITY_NAV_ROW_RE = re.compile(
    r"^\| (?P<id>UI-\d+) \| `(?P<path>[^`]+)` \| `(?P<capability>[^`]+)` \| "
    r"(?P<action>retain|replace|add|delete) \| (?P<target>.*?) \| (?P<task>.*?) \| (?P<status>.*?) \|"
)
# 调用 compile 获取 DDL_TABLE_RE，供后续业务分支继续处理。
DDL_TABLE_RE = re.compile(r"CREATE\s+TABLE\s+`?(?P<table>[A-Za-z0-9_]+)`?", re.IGNORECASE)
# 调用 compile 获取 SEED_TABLE_RE，供后续业务分支继续处理。
SEED_TABLE_RE = re.compile(r"INSERT\s+INTO\s+`?(?P<table>[A-Za-z0-9_]+)`?", re.IGNORECASE)
# 调用 compile 获取 FRONTEND_REQUEST_RE，供后续业务分支继续处理。
FRONTEND_REQUEST_RE = re.compile(
    r"request\.(?P<method>get|post|put|patch|delete)\(\s*(?P<quote>[`'\"])(?P<path>.*?)(?P=quote)",
    re.DOTALL,
)
# 调用 compile 获取 NAVIGATION_SOURCE_RE，供后续业务分支继续处理。
NAVIGATION_SOURCE_RE = re.compile(
    r"\{\s*path:\s*'(?P<path>[^']+)'\s*,\s*name:\s*'(?P<name>[^']+)'.*?"
    r"component:\s*\(\)\s*=>\s*import\('(?P<component>[^']+)'\)\s*\}",
)


# 业务意图：为维护工具提供 方法 _section 的输入处理、校验或结果生成。


# 业务意图：为维护工具提供 方法 _decision_dict 的输入处理、校验或结果生成。
def _decision_dict(decision: Any) -> dict[str, Any]:
    """为维护工具提供 方法 _decision_dict 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return asdict(decision)


# 业务意图：为维护工具提供 方法 _checksum 的输入处理、校验或结果生成。
def _checksum(value: Any) -> str:
    """为维护工具提供 方法 _checksum 的输入处理、校验或结果生成。"""
    # 调用 dumps 获取 payload，供后续业务分支继续处理。
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


SURFACE_CONTRACT = QUOTA_EQ_FIXTURE_ROOT / "surface_contract.json"
SURFACE_CONTRACT_SHA256 = "cffd36dd7e5c28b768930efd33b1e2801c65e509502c85a95a9c6e5317ce3406"


def _surface_contract():
    payload = SURFACE_CONTRACT.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(payload).hexdigest() != SURFACE_CONTRACT_SHA256:
        raise ValueError("reviewed surface contract checksum mismatch")
    return json.loads(payload)


# 业务意图：为维护工具提供 方法 collect_baseline_routes 的输入处理、校验或结果生成。
def collect_baseline_routes():
    """Load the reviewed machine-readable surface contract."""
    return _surface_contract()["routes"]


# 业务意图：为维护工具提供 方法 collect_current_routes 的输入处理、校验或结果生成。
def collect_current_routes() -> list[dict[str, str]]:
    """为维护工具提供 方法 collect_current_routes 的输入处理、校验或结果生成。"""

    # 复用共享边界 tools.http_contract，避免在本模块复制其规则
    from tools.http_contract import current_routes

    # 将 current_routes 交还调用方，作为 collect_current_routes 的处理结果
    return current_routes()


# 业务意图：为维护工具提供 方法 collect_baseline_navigation 的输入处理、校验或结果生成。
def collect_baseline_navigation():
    """Load the reviewed machine-readable surface contract."""
    return _surface_contract()["navigation"]


# 业务意图：为维护工具提供 方法 collect_current_navigation 的输入处理、校验或结果生成。
def collect_current_navigation() -> list[dict[str, str]]:
    """为维护工具提供 方法 collect_current_navigation 的输入处理、校验或结果生成。"""
    # 调用 read_text 获取 text，供后续业务分支继续处理。
    text = NAVIGATION_FILE.read_text(encoding="utf-8")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [match.groupdict() for match in NAVIGATION_SOURCE_RE.finditer(text)]


# 业务意图：为维护工具提供 方法 collect_navigation_parity 的输入处理、校验或结果生成。
def collect_navigation_parity():
    """Load the reviewed machine-readable surface contract."""
    return _surface_contract()["navigation_parity"]


# 业务意图：为维护工具提供 方法 _baseline_bullets 的输入处理、校验或结果生成。


# 业务意图：为维护工具提供 方法 collect_baseline_vue_files 的输入处理、校验或结果生成。
def collect_baseline_vue_files():
    """Load the reviewed machine-readable surface contract."""
    return _surface_contract()["vue_files"]


# 业务意图：为维护工具提供 方法 collect_current_vue_files 的输入处理、校验或结果生成。
def collect_current_vue_files() -> list[str]:
    """为维护工具提供 方法 collect_current_vue_files 的输入处理、校验或结果生成。"""
    # 准备 frontend，作为当前流程的中间状态或输出数据。
    frontend = PROJECT_ROOT / "frontend"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return sorted(path.relative_to(frontend).as_posix() for path in FRONTEND_ROOT.rglob("*.vue"))


# 业务意图：为维护工具提供 方法 collect_baseline_tests 的输入处理、校验或结果生成。
def collect_baseline_tests():
    """Load the reviewed machine-readable surface contract."""
    return _surface_contract()["tests"]


# 业务意图：为维护工具提供 方法 collect_current_tests 的输入处理、校验或结果生成。
def collect_current_tests() -> list[str]:
    """为维护工具提供 方法 collect_current_tests 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return sorted(
        relative
        for path in TEST_ROOT.glob("test_*.py")
        if (relative := path.relative_to(PROJECT_ROOT).as_posix()) != BE00_CONTRACT_TEST
    )


# 业务意图：为维护工具提供 方法 collect_added_contract_tests 的输入处理、校验或结果生成。
def collect_added_contract_tests() -> list[str]:
    """为维护工具提供 方法 collect_added_contract_tests 的输入处理、校验或结果生成。"""
    # 准备 path，作为当前流程的中间状态或输出数据。
    path = PROJECT_ROOT / BE00_CONTRACT_TEST
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [BE00_CONTRACT_TEST] if path.exists() else []


# 业务意图：为维护工具提供 方法 collect_orm_tables 的输入处理、校验或结果生成。
def collect_orm_tables() -> list[dict[str, Any]]:
    """为维护工具提供 方法 collect_orm_tables 的输入处理、校验或结果生成。"""

    # 复用共享边界 app.domains，避免在本模块复制其规则
    from app.domains import load_domain_models

    # 复用共享边界 app.domains.base，避免在本模块复制其规则
    from app.domains.base import Base

    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 准备 mapper_by_table，作为当前流程的中间状态或输出数据。
    mapper_by_table = {
        mapper.local_table.name: f"{mapper.class_.__module__}.{mapper.class_.__name__}"
        for mapper in Base.registry.mappers
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [
        {
            "table": table_name,
            "model": mapper_by_table.get(table_name, ""),
            "columns": [column.name for column in Base.metadata.tables[table_name].columns],
            "decision": _decision_dict(classify_table(table_name)),
        }
        for table_name in sorted(Base.metadata.tables)
    ]


# 业务意图：为维护工具提供 方法 collect_ddl_order 的输入处理、校验或结果生成。
def collect_ddl_order() -> list[str]:
    """为维护工具提供 方法 collect_ddl_order 的输入处理、校验或结果生成。"""
    # 调用 read_text 获取 sql，供后续业务分支继续处理。
    sql = DDL_FILE.read_text(encoding="utf-8")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [match.group("table") for match in DDL_TABLE_RE.finditer(sql)]


# 业务意图：为维护工具提供 方法 collect_seed_tables 的输入处理、校验或结果生成。
def collect_seed_tables(path: Path) -> list[str]:
    """为维护工具提供 方法 collect_seed_tables 的输入处理、校验或结果生成。"""
    # 调用 read_text 获取 sql，供后续业务分支继续处理。
    sql = path.read_text(encoding="utf-8")
    # 准备 result，作为当前流程的中间状态或输出数据。
    result: list[str] = []
    # 遍历 SEED_TABLE_RE.finditer(sql)，逐项执行当前集合的处理逻辑。
    for match in SEED_TABLE_RE.finditer(sql):
        # 调用 group 获取 table，供后续业务分支继续处理。
        table = match.group("table")
        # 根据 table not in result 选择对应业务分支。
        if table not in result:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            result.append(table)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：为维护工具提供 方法 collect_schema_contract 的输入处理、校验或结果生成。
def collect_schema_contract() -> dict[str, Any]:
    """为维护工具提供 方法 collect_schema_contract 的输入处理、校验或结果生成。"""

    # 装配 schema_contract 依赖，使 collect_schema_contract 使用标准接口完成其职责
    from tools import schema_contract

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "required_domain_tables": sorted(schema_contract.REQUIRED_DOMAIN_TABLES),
        "forbidden_legacy_tables": sorted(schema_contract.FORBIDDEN_LEGACY_TABLES),
        "forbidden_column_tokens": sorted(schema_contract.FORBIDDEN_COLUMN_TOKENS),
        "required_money_columns": sorted([list(item) for item in schema_contract.REQUIRED_MONEY_COLUMNS]),
    }


# 业务意图：为维护工具提供 方法 collect_frontend_calls 的输入处理、校验或结果生成。
def collect_frontend_calls() -> list[dict[str, Any]]:
    """为维护工具提供 方法 collect_frontend_calls 的输入处理、校验或结果生成。"""
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows: list[dict[str, Any]] = []
    # 调用 sorted 获取 paths，供后续业务分支继续处理。
    paths = sorted([*FRONTEND_ROOT.rglob("*.js"), *FRONTEND_ROOT.rglob("*.vue")])
    # 遍历 paths，逐项执行当前集合的处理逻辑。
    for path in paths:
        # 调用 read_text 获取 text，供后续业务分支继续处理。
        text = path.read_text(encoding="utf-8")
        # 调用 splitlines 获取 lines，供后续业务分支继续处理。
        lines = text.splitlines()
        # 遍历 FRONTEND_REQUEST_RE.finditer(text)，逐项执行当前集合的处理逻辑。
        for match in FRONTEND_REQUEST_RE.finditer(text):
            # 准备 line，作为当前流程的中间状态或输出数据。
            line = text.count("\n", 0, match.start()) + 1
            # 准备 source_line，作为当前流程的中间状态或输出数据。
            source_line = lines[line - 1].lstrip() if line <= len(lines) else ""
            # 根据 source_line.startswith(('*', '//')) 选择对应业务分支。
            if source_line.startswith(("*", "//")):
                # 根据当前条件调整循环控制流。
                continue
            # 调用 append 完成当前阶段的外部交互或状态处理。
            rows.append(
                {
                    "method": match.group("method").upper(),
                    "path": " ".join(match.group("path").split()),
                    "source": path.relative_to(PROJECT_ROOT).as_posix(),
                    "line": line,
                }
            )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return rows


# 业务意图：为维护工具提供 方法 _route_decisions 的输入处理、校验或结果生成。
def _route_decisions(routes: Iterable[dict[str, str]]) -> list[dict[str, Any]]:
    """为维护工具提供 方法 _route_decisions 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [
        {
            **route,
            "decision": _decision_dict(classify_route(route["method"], route["path"])),
        }
        for route in routes
    ]


# 业务意图：为维护工具提供 方法 _frontend_decisions 的输入处理、校验或结果生成。
def _frontend_decisions(calls: Iterable[dict[str, Any]], baseline_routes: list[dict[str, str]]) -> list[dict[str, Any]]:
    """为维护工具提供 方法 _frontend_decisions 的输入处理、校验或结果生成。"""
    # 准备 route_pairs，作为当前流程的中间状态或输出数据。
    route_pairs = [(row["method"], row["path"]) for row in baseline_routes]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [
        {
            **call,
            "decision": _decision_dict(classify_frontend_call(call["method"], call["path"], route_pairs)),
        }
        for call in calls
    ]


# 业务意图：为维护工具提供 方法 _field_inventory 的输入处理、校验或结果生成。
def _field_inventory(orm_tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """为维护工具提供 方法 _field_inventory 的输入处理、校验或结果生成。"""
    # 准备 columns_by_table，作为当前流程的中间状态或输出数据。
    columns_by_table = {row["table"]: set(row["columns"]) for row in orm_tables}
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows: list[dict[str, Any]] = []
    # 遍历 sorted(LEGACY_FIELD_DECISIONS.items())，逐项执行当前集合的处理逻辑。
    for table, fields in sorted(LEGACY_FIELD_DECISIONS.items()):
        # 遍历 sorted(fields.items())，逐项执行当前集合的处理逻辑。
        for field, decision in sorted(fields.items()):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            rows.append(
                {
                    "table": table,
                    "field": field,
                    "present_in_baseline": field in columns_by_table.get(table, set()),
                    "decision": _decision_dict(decision),
                }
            )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return rows


# 业务意图：为维护工具提供 方法 build_inventory 的输入处理、校验或结果生成。
def build_inventory() -> dict[str, Any]:
    """为维护工具提供 方法 build_inventory 的输入处理、校验或结果生成。"""
    # 调用 collect_baseline_routes 获取 baseline_routes，供后续业务分支继续处理。
    baseline_routes = collect_baseline_routes()
    # 调用 collect_current_routes 获取 current_routes，供后续业务分支继续处理。
    current_routes = collect_current_routes()
    # 调用 collect_orm_tables 获取 orm_tables，供后续业务分支继续处理。
    orm_tables = collect_orm_tables()
    # 调用 collect_frontend_calls 获取 frontend_calls，供后续业务分支继续处理。
    frontend_calls = collect_frontend_calls()
    # 准备 target_contracts，作为当前流程的中间状态或输出数据。
    target_contracts = [asdict(contract) for contract in TARGET_SCHEMA_CONTRACTS]
    # 准备 inventory，作为当前流程的中间状态或输出数据。
    inventory = {
        "metadata": {
            "task": "BE-00",
            "surface_contract": SURFACE_CONTRACT.relative_to(PROJECT_ROOT).as_posix(),
            "surface_contract_sha256": SURFACE_CONTRACT_SHA256,
        },
        "baseline_counts": BASELINE_COUNTS,
        "routes": {
            "baseline": _route_decisions(baseline_routes),
            "current": current_routes,
        },
        "navigation": {
            "baseline": collect_baseline_navigation(),
            "current": collect_current_navigation(),
            "parity": collect_navigation_parity(),
        },
        "vue_files": {
            "baseline": collect_baseline_vue_files(),
            "current": collect_current_vue_files(),
        },
        "tests": {
            "baseline": collect_baseline_tests(),
            "current": collect_current_tests(),
            "added_contract_tests": collect_added_contract_tests(),
        },
        "schema": {
            "orm_tables": orm_tables,
            "ddl_order": collect_ddl_order(),
            "production_seed_tables": collect_seed_tables(PRODUCTION_SEED),
            "existing_schema_contract": collect_schema_contract(),
            "legacy_fields": _field_inventory(orm_tables),
            "target_tables": target_contracts,
            "excluded_target_tables": EXCLUDED_TARGET_TABLES,
        },
        # Frontend parity is checked against the frozen baseline plus the
        # terminal route surface. New replacement endpoints must not be
        # misclassified merely because they did not exist at BE-00.
        "frontend_calls": _frontend_decisions(frontend_calls, [*baseline_routes, *current_routes]),
        "api_common_contract": API_COMMON_CONTRACT,
    }
    # 准备 inventory['checksums']，作为当前流程的中间状态或输出数据。
    inventory["checksums"] = {
        "routes": _checksum([(row["method"], row["path"]) for row in inventory["routes"]["baseline"]]),
        "navigation": _checksum(inventory["navigation"]["baseline"]),
        "vue_files": _checksum(inventory["vue_files"]["baseline"]),
        "tests": _checksum(inventory["tests"]["baseline"]),
        "orm": _checksum([(row["table"], row["model"], row["columns"]) for row in inventory["schema"]["orm_tables"]]),
        "ddl_order": _checksum(inventory["schema"]["ddl_order"]),
        "frontend_calls": _checksum(
            [(row["method"], row["path"], row["source"], row["line"]) for row in inventory["frontend_calls"]]
        ),
        "target_schema": _checksum(inventory["schema"]["target_tables"]),
        "api_common_contract": _checksum(inventory["api_common_contract"]),
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return inventory


def validate_inventory(inventory: dict[str, Any], *, compare_baseline: bool = False) -> list[str]:
    """Verify the inventory, keeping comparisons to the retired layout explicitly opt-in."""
    errors: list[str] = []
    # 准备 routes，作为当前流程的中间状态或输出数据。
    routes = inventory["routes"]
    # 准备 navigation，作为当前流程的中间状态或输出数据。
    navigation = inventory["navigation"]
    # 准备 schema，作为当前流程的中间状态或输出数据。
    schema = inventory["schema"]

    # 准备 actual_counts，作为当前流程的中间状态或输出数据。
    actual_counts = {
        "fastapi_routes": len(routes["baseline"]),
        "authenticated_navigation": len(navigation["baseline"]),
        "vue_files": len(inventory["vue_files"]["baseline"]),
        "backend_test_files": len(inventory["tests"]["baseline"]),
        "orm_tables": len(schema["orm_tables"]),
        "ddl_tables": len(schema["ddl_order"]),
        "production_seed_tables": len(schema["production_seed_tables"]),
        "frontend_request_calls": len(inventory["frontend_calls"]),
        "frontend_unique_request_calls": len({(row["method"], row["path"]) for row in inventory["frontend_calls"]}),
        "schema_contract_required_tables": len(schema["existing_schema_contract"]["required_domain_tables"]),
    }
    # These four inventories are immutable parts of the distributed historical fixture.
    frozen = {"fastapi_routes", "authenticated_navigation", "vue_files", "backend_test_files"}
    for key, expected in BASELINE_COUNTS.items():
        if (compare_baseline or key in frozen) and actual_counts.get(key) != expected:
            errors.append(f"{key}: expected {expected}, found {actual_counts.get(key)}")
    if not compare_baseline:
        for key in ("orm_tables", "ddl_tables", "production_seed_tables", "frontend_request_calls"):
            if not actual_counts[key]:
                errors.append(f"current inventory is empty: {key}")

    # 准备 baseline_route_pairs，作为当前流程的中间状态或输出数据。
    baseline_route_pairs = [(row["method"], row["path"]) for row in routes["baseline"]]
    # 准备 current_route_pairs，作为当前流程的中间状态或输出数据。
    current_route_pairs = [(row["method"], row["path"]) for row in routes["current"]]
    # 根据 baseline_route_pairs != current_route_pairs 选择对应业务分支。
    if compare_baseline and baseline_route_pairs != current_route_pairs:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("current FastAPI route snapshot differs from the frozen 145-route baseline")
    # 准备 invalid_route_actions，作为当前流程的中间状态或输出数据。
    invalid_route_actions = [
        (row["method"], row["path"], row["decision"]["action"])
        for row in routes["baseline"]
        if row["decision"]["action"] not in {"retain", "replace", "delete"}
    ]
    # 根据 invalid_route_actions 选择对应业务分支。
    if invalid_route_actions:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"unclassified baseline routes: {invalid_route_actions}")
    # 准备 unexplained_route_deletes，作为当前流程的中间状态或输出数据。
    unexplained_route_deletes = [
        (row["method"], row["path"])
        for row in routes["baseline"]
        if row["decision"]["action"] == "delete" and not row["decision"]["design_refs"]
    ]
    # 根据 unexplained_route_deletes 选择对应业务分支。
    if unexplained_route_deletes:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"route deletes without design references: {unexplained_route_deletes}")

    # 根据 navigation['baseline'] != navigation['current'] 选择对应业务分支。
    if compare_baseline and navigation["baseline"] != navigation["current"]:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("current authenticated navigation differs from the frozen 17-item baseline")
    # 准备 parity_by_path，作为当前流程的中间状态或输出数据。
    parity_by_path = {row["path"]: row for row in navigation["parity"] if row["id"].startswith("UI-")}
    # 准备 missing_navigation_parity，作为当前流程的中间状态或输出数据。
    missing_navigation_parity = [row["path"] for row in navigation["baseline"] if row["path"] not in parity_by_path]
    # 根据 missing_navigation_parity 选择对应业务分支。
    if missing_navigation_parity:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"navigation without parity decision: {missing_navigation_parity}")
    # 准备 invalid_navigation_actions，作为当前流程的中间状态或输出数据。
    invalid_navigation_actions = [
        (path, row["action"])
        for path, row in parity_by_path.items()
        if row["action"] not in {"retain", "replace", "delete"}
    ]
    # 根据 invalid_navigation_actions 选择对应业务分支。
    if invalid_navigation_actions:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"invalid navigation parity actions: {invalid_navigation_actions}")

    # 根据 inventory['vue_files']['baseline'] != inventory['vue_files']['current'] 选择对应业务分支。
    if compare_baseline and inventory["vue_files"]["baseline"] != inventory["vue_files"]["current"]:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("current Vue file list differs from the frozen 49-file baseline")
    # 根据 inventory['tests']['baseline'] != inventory['tests']['current'] 选择对应业务分支。
    if compare_baseline and inventory["tests"]["baseline"] != inventory["tests"]["current"]:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("current backend test list differs from the frozen 48-file baseline")
    # 根据 inventory['tests']['added_contract_tests'] != [BE00_CONTRACT_TEST] 选择对应业务分支。
    if inventory["tests"]["added_contract_tests"] != [BE00_CONTRACT_TEST]:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"missing BE-00 contract test skeleton: {BE00_CONTRACT_TEST}")

    # 准备 orm_names，作为当前流程的中间状态或输出数据。
    orm_names = [row["table"] for row in schema["orm_tables"]]
    # 准备 ddl_names，作为当前流程的中间状态或输出数据。
    ddl_names = schema["ddl_order"]
    # 根据 set(orm_names) != set(ddl_names) 选择对应业务分支。
    if set(orm_names) != set(ddl_names):
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(
            "ORM/DDL table set mismatch: "
            f"orm_only={sorted(set(orm_names) - set(ddl_names))}, "
            f"ddl_only={sorted(set(ddl_names) - set(orm_names))}"
        )
    # 调用 sorted 获取 missing_delete_tables，供后续业务分支继续处理。
    retired = set(DELETE_TABLE_DECISIONS)
    if not compare_baseline and retired.intersection(orm_names):
        errors.append(f"retired tables still in current ORM: {sorted(retired.intersection(orm_names))}")
    missing_delete_tables = sorted(retired - set(orm_names))
    # 根据 missing_delete_tables 选择对应业务分支。
    if compare_baseline and missing_delete_tables:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"approved legacy delete tables missing from baseline inventory: {missing_delete_tables}")
    # 准备 invalid_table_actions，作为当前流程的中间状态或输出数据。
    invalid_table_actions = [
        (row["table"], row["decision"]["action"])
        for row in schema["orm_tables"]
        if row["decision"]["action"] not in {"retain", "replace", "delete"}
    ]
    # 根据 invalid_table_actions 选择对应业务分支。
    if invalid_table_actions:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"unclassified ORM tables: {invalid_table_actions}")
    # 准备 missing_legacy_fields，作为当前流程的中间状态或输出数据。
    missing_legacy_fields = [
        f"{row['table']}.{row['field']}" for row in schema["legacy_fields"] if not row["present_in_baseline"]
    ]
    # 根据 missing_legacy_fields 选择对应业务分支。
    if compare_baseline and missing_legacy_fields:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"legacy field decisions do not match current ORM: {missing_legacy_fields}")

    # 调用 set 获取 ddl_set，供后续业务分支继续处理。
    ddl_set = set(ddl_names)
    # 遍历 (('production', schema['production_seed_tables']),)，逐项执行当前集合的处理逻辑。
    for seed_name, seed_tables in (("production", schema["production_seed_tables"]),):
        # 调用 sorted 获取 unknown，供后续业务分支继续处理。
        unknown = sorted(set(seed_tables) - ddl_set)
        # 根据 unknown 选择对应业务分支。
        if unknown:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"{seed_name} seed references tables outside DDL: {unknown}")
    # 调用 set 获取 required_contract，供后续业务分支继续处理。
    required_contract = set(schema["existing_schema_contract"]["required_domain_tables"])
    # 根据 not required_contract.issubset(ddl_set) 选择对应业务分支。
    if not required_contract.issubset(ddl_set):
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"existing schema contract references missing DDL tables: {sorted(required_contract - ddl_set)}")

    # 准备 target_rows，作为当前流程的中间状态或输出数据。
    target_rows = schema["target_tables"]
    # 准备 target_names，作为当前流程的中间状态或输出数据。
    target_names = [row["table"] for row in target_rows]
    # 根据 len(target_rows) != 39 选择对应业务分支。
    if len(target_rows) != 39:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"target Schema contract must contain 39 add/rebuild tables, found {len(target_rows)}")
    # Slots 32, 33 and 35 were retired. The remaining IDs preserve their reviewed order.
    expected_order = [n for n in range(1, 43) if n not in (32, 33, 35)]
    if [row["order"] for row in target_rows] != expected_order:
        errors.append("target schema order differs from the reviewed contract")
    # 根据 len(target_names) != len(set(target_names)) 选择对应业务分支。
    if len(target_names) != len(set(target_names)):
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append("target Schema contract contains duplicate table names")
    # 准备 order_by_name，作为当前流程的中间状态或输出数据。
    order_by_name = {row["table"]: row["order"] for row in target_rows}
    # 遍历 target_rows，逐项执行当前集合的处理逻辑。
    for row in target_rows:
        # 根据 row['action'] not in {'add', 'rebuild'} 选择对应业务分支。
        if row["action"] not in {"add", "rebuild"}:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"invalid target table action: {row['table']}={row['action']}")
        # 根据 not row['required_columns'] 选择对应业务分支。
        if not row["required_columns"]:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"target table has no required-column placeholder: {row['table']}")
        # 遍历 row['dependencies']，逐项执行当前集合的处理逻辑。
        for dependency in row["dependencies"]:
            # 根据 dependency in order_by_name and order_by_name[dependency] >= row['order'] 选择对应业务分支。
            if dependency in order_by_name and order_by_name[dependency] >= row["order"]:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                errors.append(f"target table order violation: {dependency} must precede {row['table']}")
    # 调用 sorted 获取 forbidden_targets，供后续业务分支继续处理。
    forbidden_targets = sorted(set(target_names) & set(EXCLUDED_TARGET_TABLES))
    # 根据 forbidden_targets 选择对应业务分支。
    if forbidden_targets:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"approved excluded target tables are present: {forbidden_targets}")
    # 准备 rebuild_names，作为当前流程的中间状态或输出数据。
    rebuild_names = {row["table"] for row in target_rows if row["action"] == "rebuild"}
    # 准备 expected_rebuild，作为当前流程的中间状态或输出数据。
    expected_rebuild = {
        "account_window_reservations",
        "quota_balance_projections",
        "quota_ledger_entries",
        "quota_reservations",
        "usage_records",
    }
    # 根据 rebuild_names != expected_rebuild 选择对应业务分支。
    if rebuild_names != expected_rebuild:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(
            f"target rebuild table set mismatch: expected {sorted(expected_rebuild)}, found {sorted(rebuild_names)}"
        )

    # 准备 unclassified_frontend，作为当前流程的中间状态或输出数据。
    unclassified_frontend = [
        f"{row['source']}:{row['line']} {row['method']} {row['path']}"
        for row in inventory["frontend_calls"]
        if row["decision"]["action"] not in {"retain", "replace", "delete"}
    ]
    # 根据 unclassified_frontend 选择对应业务分支。
    if unclassified_frontend:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"frontend calls without backend parity decision: {unclassified_frontend}")

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return errors


# 业务意图：为维护工具提供 方法 _summary 的输入处理、校验或结果生成。
def _summary(inventory: dict[str, Any]) -> str:
    """为维护工具提供 方法 _summary 的输入处理、校验或结果生成。"""
    # 准备 route_actions，作为当前流程的中间状态或输出数据。
    route_actions: dict[str, int] = {}
    # 遍历 inventory['routes']['baseline']，逐项执行当前集合的处理逻辑。
    for row in inventory["routes"]["baseline"]:
        # 准备 action，作为当前流程的中间状态或输出数据。
        action = row["decision"]["action"]
        # 准备 route_actions[action]，作为当前流程的中间状态或输出数据。
        route_actions[action] = route_actions.get(action, 0) + 1
    # 准备 table_actions，作为当前流程的中间状态或输出数据。
    table_actions: dict[str, int] = {}
    # 遍历 inventory['schema']['orm_tables']，逐项执行当前集合的处理逻辑。
    for row in inventory["schema"]["orm_tables"]:
        # 准备 action，作为当前流程的中间状态或输出数据。
        action = row["decision"]["action"]
        # 准备 table_actions[action]，作为当前流程的中间状态或输出数据。
        table_actions[action] = table_actions.get(action, 0) + 1
    # 准备 frontend_actions，作为当前流程的中间状态或输出数据。
    frontend_actions: dict[str, int] = {}
    # 遍历 inventory['frontend_calls']，逐项执行当前集合的处理逻辑。
    for row in inventory["frontend_calls"]:
        # 准备 action，作为当前流程的中间状态或输出数据。
        action = row["decision"]["action"]
        # 准备 frontend_actions[action]，作为当前流程的中间状态或输出数据。
        frontend_actions[action] = frontend_actions.get(action, 0) + 1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "\n".join(
        [
            f"surface_contract_sha256={SURFACE_CONTRACT_SHA256}",
            f"current_routes={len(inventory['routes']['current'])}",
            f"current_http_operations={sum(bool(r['method']) for r in inventory['routes']['current'])}",
            f"baseline_routes={len(inventory['routes']['baseline'])} actions={route_actions}",
            f"current_navigation={len(inventory['navigation']['current'])}",
            f"baseline_navigation={len(inventory['navigation']['baseline'])}",
            f"current_vue_files={len(inventory['vue_files']['current'])}",
            f"baseline_vue_files={len(inventory['vue_files']['baseline'])}",
            f"current_backend_tests={len(inventory['tests']['current'])}",
            f"baseline_backend_tests={len(inventory['tests']['baseline'])}",
            f"orm_tables={len(inventory['schema']['orm_tables'])} actions={table_actions}",
            f"ddl_tables={len(inventory['schema']['ddl_order'])}",
            f"frontend_calls={len(inventory['frontend_calls'])} actions={frontend_actions}",
            f"target_schema_tables={len(inventory['schema']['target_tables'])}",
            *(f"checksum.{key}={value}" for key, value in inventory["checksums"].items()),
        ]
    )


# 业务意图：为维护工具提供 方法 _markdown_table 的输入处理、校验或结果生成。
def _markdown_table(headers: tuple[str, ...], rows: Iterable[tuple[Any, ...]]) -> str:
    """为维护工具提供 方法 _markdown_table 的输入处理、校验或结果生成。"""
    # 准备 lines，作为当前流程的中间状态或输出数据。
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    # 调用 extend 完成当前阶段的外部交互或状态处理。
    lines.extend("| " + " | ".join(str(value).replace("|", "\\|") for value in row) + " |" for row in rows)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "\n".join(lines)


# 业务意图：为维护工具提供 方法 render_routes 的输入处理、校验或结果生成。
def render_routes(inventory: dict[str, Any]) -> str:
    """为维护工具提供 方法 render_routes 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _markdown_table(
        ("Method", "Baseline Path", "Decision", "Target", "Design"),
        (
            (
                row["method"] or "MOUNT",
                f"`{row['path']}`",
                row["decision"]["action"],
                row["decision"]["target"] or "—",
                ", ".join(row["decision"]["design_refs"]),
            )
            for row in inventory["routes"]["baseline"]
        ),
    )


# 业务意图：为维护工具提供 方法 render_tables 的输入处理、校验或结果生成。
def render_tables(inventory: dict[str, Any]) -> str:
    """为维护工具提供 方法 render_tables 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _markdown_table(
        ("Table", "ORM", "Decision", "Target", "Design"),
        (
            (
                f"`{row['table']}`",
                f"`{row['model']}`",
                row["decision"]["action"],
                row["decision"]["target"] or "—",
                ", ".join(row["decision"]["design_refs"]),
            )
            for row in inventory["schema"]["orm_tables"]
        ),
    )


# 业务意图：为维护工具提供 方法 render_fields 的输入处理、校验或结果生成。
def render_fields(inventory: dict[str, Any]) -> str:
    """为维护工具提供 方法 render_fields 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _markdown_table(
        ("Legacy Field", "Decision", "Target", "Design"),
        (
            (
                f"`{row['table']}.{row['field']}`",
                row["decision"]["action"],
                row["decision"]["target"] or "—",
                ", ".join(row["decision"]["design_refs"]),
            )
            for row in inventory["schema"]["legacy_fields"]
        ),
    )


# 业务意图：为维护工具提供 方法 render_frontend 的输入处理、校验或结果生成。
def render_frontend(inventory: dict[str, Any]) -> str:
    """为维护工具提供 方法 render_frontend 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _markdown_table(
        ("Source", "Method", "Call", "Decision", "Target", "Design"),
        (
            (
                f"`{row['source']}:{row['line']}`",
                row["method"],
                f"`{row['path']}`",
                row["decision"]["action"],
                row["decision"]["target"] or "—",
                ", ".join(row["decision"]["design_refs"]),
            )
            for row in inventory["frontend_calls"]
        ),
    )


# 业务意图：为维护工具提供 方法 render_targets 的输入处理、校验或结果生成。
def render_targets(inventory: dict[str, Any]) -> str:
    """为维护工具提供 方法 render_targets 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _markdown_table(
        ("Order", "Target Table", "Action", "Owner", "Depends On", "Required Placeholder Columns", "Design"),
        (
            (
                row["order"],
                f"`{row['table']}`",
                row["action"],
                f"`{row['owner']}`",
                ", ".join(row["dependencies"]) or "—",
                ", ".join(row["required_columns"]),
                ", ".join(row["design_refs"]),
            )
            for row in inventory["schema"]["target_tables"]
        ),
    )


def main(argv: list[str] | None = None) -> int:
    """Separate current release checks from a historical comparison."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "report",
        nargs="?",
        default="check",
        choices=("check", "compare-baseline", "summary", "json", "routes", "tables", "fields", "frontend", "targets"),
    )
    args = parser.parse_args(argv)
    inventory = build_inventory()
    if args.report in {"check", "compare-baseline"}:
        compare = args.report == "compare-baseline"
        errors = validate_inventory(inventory, compare_baseline=compare)
        if not compare:
            # The release validator imports the route collectors above.
            from tools.validate_fullstack_release import validate

            errors.extend(validate())
        if errors:
            print("Historical baseline differences" if compare else "Current release validation failed")
            print("\n".join(errors))
            return 1
        print("Historical baseline matched" if compare else "Current inventory and full-stack checks passed")
        print(_summary(inventory))
        return 0
    if args.report == "summary":
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print(_summary(inventory))
    # 根据 args.report == 'json' 选择对应业务分支。
    elif args.report == "json":
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print(json.dumps(inventory, ensure_ascii=False, indent=2, sort_keys=True))
    # 根据 args.report == 'routes' 选择对应业务分支。
    elif args.report == "routes":
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print(render_routes(inventory))
    # 根据 args.report == 'tables' 选择对应业务分支。
    elif args.report == "tables":
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print(render_tables(inventory))
    # 根据 args.report == 'fields' 选择对应业务分支。
    elif args.report == "fields":
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print(render_fields(inventory))
    # 根据 args.report == 'frontend' 选择对应业务分支。
    elif args.report == "frontend":
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print(render_frontend(inventory))
    # 根据 args.report == 'targets' 选择对应业务分支。
    elif args.report == "targets":
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print(render_targets(inventory))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return 0


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SystemExit(main())
