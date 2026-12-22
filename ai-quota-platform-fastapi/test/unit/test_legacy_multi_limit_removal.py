"""覆盖测试模块 test legacy multi limit removal 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_legacy_multi_limit_removal 的职责、边界和可观察行为。
import json

# 装配 Path 依赖，使 test_legacy_multi_limit_removal 使用标准接口完成其职责
from pathlib import Path

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount, RoutingPolicy

# 复用真实实现 tools.http_contract，避免在本模块复制其规则
from tools.http_contract import full_schema


# 准备 ROOT，作为当前流程的中间状态或输出数据。
ROOT = Path(__file__).resolve().parents[2]
# 准备 LEGACY_LIMIT_MARKER，作为当前流程的中间状态或输出数据。
LEGACY_LIMIT_MARKER = "quota" + "_limit"
# 准备 LEGACY_DOWNGRADE_MARKER，作为当前流程的中间状态或输出数据。
LEGACY_DOWNGRADE_MARKER = "downgrade" + "_mapping"
# 准备 FORBIDDEN_TABLE_MARKERS，作为当前流程的中间状态或输出数据。
FORBIDDEN_TABLE_MARKERS = (
    LEGACY_LIMIT_MARKER,
    LEGACY_DOWNGRADE_MARKER,
)
# 准备 FORBIDDEN_API_MARKERS，作为当前流程的中间状态或输出数据。
FORBIDDEN_API_MARKERS = (
    "/quota" + "-limits",
    "/quota" + "-limit-events",
    "/downgrade" + "-mappings",
)
# 准备 FORBIDDEN_RUNTIME_TOKENS，作为当前流程的中间状态或输出数据。
FORBIDDEN_RUNTIME_TOKENS = (
    "QUOTA_" + "LIMITS_ENABLED",
    "check" + "_limits(",
    "deduct" + "_usage(",
    "acquire" + "_concurrency(",
    "Downgrade" + "Mapping",
    LEGACY_DOWNGRADE_MARKER,
)


# 业务意图：验证 方法 test_legacy_limit_tables_are_absent_and_current_governance_is_preserved 覆盖的业务场景、约束条件和异常边界。
def test_legacy_limit_tables_are_absent_and_current_governance_is_preserved() -> None:
    """验证 方法 test_legacy_limit_tables_are_absent_and_current_governance_is_preserved 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 set 获取 tables，供后续业务分支继续处理。
    tables = set(Base.metadata.tables)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(marker in table for marker in FORBIDDEN_TABLE_MARKERS for table in tables)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "quota_accounts",
        "quota_cycles",
        "quota_reservations",
        "quota_transactions",
        "quota_ledger_entries",
        "quota_balance_projections",
        "provider_accounts",
        "routing_policies",
        "users",
    } <= tables
    # 调用 read_text 获取 schema_and_seed，供后续业务分支继续处理。
    schema_and_seed = (ROOT / "docs/sql/full/initial_schema.sql").read_text(encoding="utf-8")
    # 调用 join 获取 schema_and_seed，供后续业务分支继续处理。
    schema_and_seed += "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "docs/sql/seed").rglob("*.sql"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(marker in schema_and_seed for marker in FORBIDDEN_TABLE_MARKERS)


# 业务意图：验证 方法 test_legacy_limit_and_downgrade_apis_are_absent 覆盖的业务场景、约束条件和异常边界。
def test_legacy_limit_and_downgrade_apis_are_absent() -> None:
    """验证 方法 test_legacy_limit_and_downgrade_apis_are_absent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 paths，供后续业务分支继续处理。
    paths = set(full_schema()["paths"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(marker in path for marker in FORBIDDEN_API_MARKERS for path in paths)


# 业务意图：验证 方法 test_runtime_has_no_legacy_limit_or_implicit_downgrade_branch 覆盖的业务场景、约束条件和异常边界。
def test_runtime_has_no_legacy_limit_or_implicit_downgrade_branch() -> None:
    """验证 方法 test_runtime_has_no_legacy_limit_or_implicit_downgrade_branch 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 runtime_roots，作为当前流程的中间状态或输出数据。
    runtime_roots = (ROOT / "app",)
    # 调用 join 获取 source，供后续业务分支继续处理。
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for root in runtime_roots
        for path in root.rglob("*.py")
        if "__pycache__" not in path.parts
    )
    # 遍历 FORBIDDEN_RUNTIME_TOKENS，逐项执行当前集合的处理逻辑。
    for token in FORBIDDEN_RUNTIME_TOKENS:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert token not in source


# 业务意图：验证 方法 test_frontend_does_not_register_legacy_pages_or_locales 覆盖的业务场景、约束条件和异常边界。
def test_frontend_does_not_register_legacy_pages_or_locales() -> None:
    """验证 方法 test_frontend_does_not_register_legacy_pages_or_locales 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 ('en', 'zh-CN')，逐项执行当前集合的处理逻辑。
    for locale in ("en", "zh-CN"):
        # 准备 locale_root，作为当前流程的中间状态或输出数据。
        locale_root = ROOT / "frontend/src/locales" / locale
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not (locale_root / f"{LEGACY_LIMIT_MARKER}s.json").exists()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not (locale_root / ("quota" + "_events.json")).exists()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not (locale_root / f"{LEGACY_DOWNGRADE_MARKER}s.json").exists()
        # 调用 read_text 获取 index_source，供后续业务分支继续处理。
        index_source = (locale_root / "index.ts").read_text(encoding="utf-8")
        # 准备 menu，作为当前流程的中间状态或输出数据。
        menu = json.loads((locale_root / "menu.json").read_text(encoding="utf-8"))["menu"]
        # 准备 errors，作为当前流程的中间状态或输出数据。
        errors = json.loads((locale_root / "errors.json").read_text(encoding="utf-8"))["errors"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert f"{LEGACY_LIMIT_MARKER}s" not in index_source
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "quota" + "_events" not in index_source
        # 保证内部不变量成立，避免无效状态继续传播。
        assert f"{LEGACY_DOWNGRADE_MARKER}s" not in index_source
        # 准备 old_menu_keys，作为当前流程的中间状态或输出数据。
        old_menu_keys = {
            "quota" + "Limits",
            "quota" + "LimitDashboard",
            "quota" + "LimitEvents",
            "downgrade" + "Mappings",
        }
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not old_menu_keys & menu.keys()
        # 准备 old_error_keys，作为当前流程的中间状态或输出数据。
        old_error_keys = {
            "QUOTA_" + "LIMIT_NOT_FOUND",
            "QUOTA_" + "EXCEEDED",
            "FALLBACK_" + "CHAIN_NOT_FOUND",
        }
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not old_error_keys & errors.keys()


# 业务意图：验证 方法 test_new_boundaries_keep_model_and_limit_concerns_separate 覆盖的业务场景、约束条件和异常边界。
def test_new_boundaries_keep_model_and_limit_concerns_separate() -> None:
    """验证 方法 test_new_boundaries_keep_model_and_limit_concerns_separate 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"requests_per_minute", "max_concurrency"} <= set(User.__table__.columns.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"max_concurrency", "priority", "weight"} <= set(ProviderAccount.__table__.columns.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert RoutingPolicy.__table__.info["priority_semantics"] == "evaluation_order_only"
    # 保证内部不变量成立，避免无效状态继续传播。
    # 集合是稳定条件，目标只指定供应商与池，不重引入隐式模型降级。
    assert "collection_id" in RoutingPolicy.__table__.columns
    # 核对 RoutingPolicy.__table__.columns 满足 new_boundaries_keep_model_and_limit_concerns_separate 的预期契约
    assert "targets" in RoutingPolicy.__table__.columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "target_model" not in RoutingPolicy.__table__.columns
    # 调用 read_text 获取 gateway_source，供后续业务分支继续处理。
    gateway_source = (ROOT / "app/domains/accounting/gateway.py").read_text(encoding="utf-8")
    # 调用 read_text 获取 admission_source，供后续业务分支继续处理。
    admission_source = (ROOT / "app/domains/accounting/gateway_admission.py").read_text(encoding="utf-8")
    # 调用 read_text 获取 production_source，供后续业务分支继续处理。
    production_source = (ROOT / "app/domains/accounting/gateway_production.py").read_text(encoding="utf-8")
    # 调用 read_text 获取 ledger_source，供后续业务分支继续处理。
    ledger_source = (ROOT / "app/domains/governance/ledger.py").read_text(encoding="utf-8")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'body["model"] =' not in gateway_source + admission_source
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ".create_reservation(" in production_source
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(
        marker in (gateway_source + admission_source + production_source).lower()
        for marker in ("local_model", "local_inference", "quota_exempt", "skip_quota")
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "quota_insufficient" in ledger_source
    # 保证内部不变量成立，避免无效状态继续传播。
    # 活跃准入继续使用共享映射，不能把错误码重新散落回生产调用方。
    limits_source = (ROOT / "app/domains/accounting/gateway_limits.py").read_text(encoding="utf-8")
    # 核对 admission_source 满足 new_boundaries_keep_model_and_limit_concerns_separate 的预期契约
    assert "await acquire_user_limit(" in admission_source
    # 核对 limits_source 满足 new_boundaries_keep_model_and_limit_concerns_separate 的预期契约
    assert "user_rate_exceeded" in limits_source
    # 核对 limits_source 满足 new_boundaries_keep_model_and_limit_concerns_separate 的预期契约
    assert "user_concurrency_exceeded" in limits_source
    # 核对 limits_source 满足 new_boundaries_keep_model_and_limit_concerns_separate 的预期契约
    assert "USER_LIMIT_BACKEND_UNAVAILABLE" in limits_source
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "no_schedulable_account" in admission_source
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "routing_policy_unavailable" in admission_source
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "no_schedulable_account" in admission_source


# 业务意图：验证 方法 test_backend_error_catalog_does_not_expose_legacy_codes 覆盖的业务场景、约束条件和异常边界。
def test_backend_error_catalog_does_not_expose_legacy_codes() -> None:
    """验证 方法 test_backend_error_catalog_does_not_expose_legacy_codes 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 forbidden，作为当前流程的中间状态或输出数据。
    forbidden = {
        "QUOTA_" + "EXCEEDED",
        "QUOTA_" + "LIMIT_NOT_FOUND",
        "QUOTA_" + "LIMIT_CREATED",
        "FALLBACK_" + "CHAIN_NOT_FOUND",
        "FALLBACK_" + "CHAIN_ACCESS_DENIED",
        "DOWNGRADE_" + "MAPPING_NOT_FOUND",
    }
    # 遍历 ('en', 'zh-CN')，逐项执行当前集合的处理逻辑。
    for locale in ("en", "zh-CN"):
        # 调用 loads 获取 catalog，供后续业务分支继续处理。
        catalog = json.loads((ROOT / "app/i18n/locales" / locale / "errors.json").read_text(encoding="utf-8"))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not forbidden & catalog.keys()
