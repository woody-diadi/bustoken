"""Validate the BE-08 backend cutover against the frozen BE-00 decisions."""

# 模块说明：实现 validate_quota_eq_cutover 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Counter 依赖，使 validate_quota_eq_cutover 使用标准接口完成其职责
from collections import Counter

# 装配 Path 依赖，使 validate_quota_eq_cutover 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 validate_quota_eq_cutover 使用标准接口完成其职责
import re

# 装配 sys 依赖，使 validate_quota_eq_cutover 使用标准接口完成其职责
import sys


# 准备 ROOT，作为当前流程的中间状态或输出数据。
ROOT = Path(__file__).resolve().parents[1]
# 根据 str(ROOT) not in sys.path 选择对应业务分支。
if str(ROOT) not in sys.path:
    # 调用 insert 完成当前阶段的外部交互或状态处理。
    sys.path.insert(0, str(ROOT))

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base  # noqa: E402

# 复用共享边界 tools.http_contract，避免在本模块复制其规则
from tools.http_contract import current_routes as http_routes  # noqa: E402

# 复用共享边界 tools.quota_eq_be00_contract，避免在本模块复制其规则
from tools.quota_eq_be00_contract import (  # noqa: E402
    DELETE_ROUTE_DECISIONS,
    DELETE_TABLE_DECISIONS,
    LEGACY_FIELD_DECISIONS,
)

# 复用共享边界 tools.quota_eq_be00_inventory，避免在本模块复制其规则
from tools.quota_eq_be00_inventory import classify_route, collect_baseline_routes  # noqa: E402


# 准备 RELEASE_ASSETS，作为当前流程的中间状态或输出数据。
RELEASE_ASSETS = (
    ROOT / "docs" / "sql" / "full" / "initial_schema.sql",
    ROOT / "docs" / "sql" / "seed" / "seed_data_full.sql",
)
# 调用 tuple 获取 PRODUCTION_SOURCES，供后续业务分支继续处理。
PRODUCTION_SOURCES = tuple((ROOT / "app").rglob("*.py"))

# The August upstream clean cut supersedes only these historical BE-00 retain decisions.
UPSTREAM_RETIRED_ROUTES = {
    ("GET", "/api/v1/health"),
    ("POST", "/api/v1/access-keys"),
    ("DELETE", "/api/v1/provider-accounts/{account_id}/oauth/chatgpt"),
    ("POST", "/api/v1/provider-accounts/{account_id}/oauth/chatgpt/flows"),
    ("POST", "/api/v1/provider-accounts/{account_id}/oauth/chatgpt/verify"),
    ("DELETE", "/api/v1/provider-oauth-flows/{flow_id}"),
    ("GET", "/api/v1/provider-oauth-flows/{flow_id}"),
    ("POST", "/api/v1/provider-oauth-flows/{flow_id}/complete"),
    ("POST", "/api/v1/provider-oauth-flows/{flow_id}/poll"),
    ("GET", "/api/v1/provider-oauth/callback/chatgpt"),
    ("GET", "/api/v1/provider-oauth/callback/chatgpt/result"),
}
# 准备 UPSTREAM_RETIRED_TABLES，作为当前流程的中间状态或输出数据。
UPSTREAM_RETIRED_TABLES = {
    "provider_oauth_credentials",
    "oauth_authorization_flows",
    "oauth_credential_events",
    "account_runtime_states",
}


# 业务意图：为维护工具提供 方法 _legacy_class_name 的输入处理、校验或结果生成。
def _legacy_class_name(table: str) -> str:
    """为维护工具提供 方法 _legacy_class_name 的输入处理、校验或结果生成。"""
    # 准备 singular，作为当前流程的中间状态或输出数据。
    singular = table[:-3] + "y" if table.endswith("ies") else table[:-1]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "".join(part.capitalize() for part in singular.split("_"))


# 业务意图：为维护工具提供 方法 current_routes 的输入处理、校验或结果生成。
def current_routes() -> list[tuple[str, str]]:
    """为维护工具提供 方法 current_routes 的输入处理、校验或结果生成。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return sorted((row["method"], row["path"]) for row in http_routes() if row["method"])


# 业务意图：校验 方法 validate 负责的输入或发布约束，并在不满足时报告失败。
def validate() -> list[str]:
    """校验 方法 validate 负责的输入或发布约束，并在不满足时报告失败。"""
    # 准备 failures，作为当前流程的中间状态或输出数据。
    failures: list[str] = []

    # 复用共享边界 app.domains，避免在本模块复制其规则
    from app.domains import load_domain_models

    # 调用 load_domain_models 完成 validate 此阶段的边界操作
    load_domain_models()
    # 准备 metadata，作为当前流程的中间状态或输出数据。
    metadata = Base.metadata
    # 调用 set 获取 current_tables，供后续业务分支继续处理。
    current_tables = set(metadata.tables)
    # 准备 deleted_tables，作为当前流程的中间状态或输出数据。
    deleted_tables = set(DELETE_TABLE_DECISIONS) | UPSTREAM_RETIRED_TABLES
    # 遍历 sorted(deleted_tables & current_tables)，逐项执行当前集合的处理逻辑。
    for table in sorted(deleted_tables & current_tables):
        # 调用 append 完成当前阶段的外部交互或状态处理。
        failures.append(f"deleted ORM table remains: {table}")

    # 遍历 LEGACY_FIELD_DECISIONS.items()，逐项执行当前集合的处理逻辑。
    for table_name, decisions in LEGACY_FIELD_DECISIONS.items():
        # 调用 get 获取 table，供后续业务分支继续处理。
        table = metadata.tables.get(table_name)
        # 根据 table is None 选择对应业务分支。
        if table is None:
            # 根据当前条件调整循环控制流。
            continue
        # 遍历 decisions.items()，逐项执行当前集合的处理逻辑。
        for field, decision in decisions.items():
            # 根据 decision.action == 'delete' and field in table.c 选择对应业务分支。
            if decision.action == "delete" and field in table.c:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                failures.append(f"deleted ORM field remains: {table_name}.{field}")

    # 调用 current_routes 获取 routes，供后续业务分支继续处理。
    routes = current_routes()
    # 准备 duplicates，作为当前流程的中间状态或输出数据。
    duplicates = [key for key, count in Counter(routes).items() if count > 1]
    # 调用 extend 完成当前阶段的外部交互或状态处理。
    failures.extend(f"duplicate route operation: {method} {path}" for method, path in duplicates)
    # 调用 set 获取 route_set，供后续业务分支继续处理。
    route_set = set(routes)
    # 遍历 sorted(set(DELETE_ROUTE_DECISIONS) | UPSTREAM_RETIRED_ROUTES)，逐项执行当前集合的处理逻辑。
    for route in sorted(set(DELETE_ROUTE_DECISIONS) | UPSTREAM_RETIRED_ROUTES):
        # 根据 route in route_set 选择对应业务分支。
        if route in route_set:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            failures.append(f"deleted route remains: {route[0]} {route[1]}")
    # 遍历 collect_baseline_routes()，逐项执行当前集合的处理逻辑。
    for row in collect_baseline_routes():
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (row["method"], row["path"])
        # 根据 not key[0] 选择对应业务分支。
        if not key[0]:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 classify_route 获取 decision，供后续业务分支继续处理。
        decision = classify_route(*key)
        # 根据 decision.action == 'retain' and key not in UPSTREAM_RETIRED_ROUTES and (key not i… 选择对应业务分支。
        if decision.action == "retain" and key not in UPSTREAM_RETIRED_ROUTES and key not in route_set:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            failures.append(f"retained route is missing: {key[0]} {key[1]}")

    # 遍历 RELEASE_ASSETS，逐项执行当前集合的处理逻辑。
    for asset in RELEASE_ASSETS:
        # 调用 lower 获取 text，供后续业务分支继续处理。
        text = asset.read_text(encoding="utf-8").lower()
        # 遍历 sorted(deleted_tables)，逐项执行当前集合的处理逻辑。
        for table in sorted(deleted_tables):
            # 根据 re.search(f'(?<![a-z0-9_]){re.escape(table.lower())}(?![a-z0-9_])', text) 选择对应业务分支。
            if re.search(rf"(?<![a-z0-9_]){re.escape(table.lower())}(?![a-z0-9_])", text):
                # 调用 append 完成当前阶段的外部交互或状态处理。
                failures.append(f"deleted table symbol remains in {asset.relative_to(ROOT)}: {table}")
    # 遍历 PRODUCTION_SOURCES，逐项执行当前集合的处理逻辑。
    for source in PRODUCTION_SOURCES:
        # 调用 read_text 获取 text，供后续业务分支继续处理。
        text = source.read_text(encoding="utf-8")
        # 遍历 sorted(deleted_tables)，逐项执行当前集合的处理逻辑。
        for table in sorted(deleted_tables):
            # 调用 _legacy_class_name 获取 class_name，供后续业务分支继续处理。
            class_name = _legacy_class_name(table)
            # 准备 table_pattern，作为当前流程的中间状态或输出数据。
            table_pattern = rf"(?<![a-z0-9_]){re.escape(table)}(?![a-z0-9_])"
            # 准备 class_pattern，作为当前流程的中间状态或输出数据。
            class_pattern = rf"(?<![A-Za-z0-9_]){re.escape(class_name)}(?![A-Za-z0-9_])"
            # 根据 re.search(table_pattern, text, flags=re.IGNORECASE) or re.search(class_pattern, t… 选择对应业务分支。
            if re.search(table_pattern, text, flags=re.IGNORECASE) or re.search(class_pattern, text):
                # 调用 append 完成当前阶段的外部交互或状态处理。
                failures.append(
                    f"deleted production symbol remains in {source.relative_to(ROOT)}: {table}/{class_name}"
                )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return failures


# 业务意图：执行 方法 main 对应的维护工具入口，处理输入并报告结果。
def main() -> None:
    """执行 方法 main 对应的维护工具入口，处理输入并报告结果。"""
    # 调用 validate 获取 failures，供后续业务分支继续处理。
    failures = validate()
    # 根据 failures 选择对应业务分支。
    if failures:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SystemExit("BE-08 cutover validation failed:\n- " + "\n- ".join(failures))
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print("BE-08 cutover validation passed")
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print(f"current routes={len(current_routes())}")
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print(f"current ORM tables={len(Base.metadata.tables)}")
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print(f"deleted tables={len(DELETE_TABLE_DECISIONS)}; deleted routes={len(DELETE_ROUTE_DECISIONS)}")


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 调用 main 完成当前阶段的外部交互或状态处理。
    main()
