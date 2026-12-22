"""覆盖测试模块 test billing scripts removal 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_billing_scripts_removal 的职责、边界和可观察行为。
import ast

# 装配 json 依赖，使 test_billing_scripts_removal 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_billing_scripts_removal 使用标准接口完成其职责
from pathlib import Path

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 tools.http_contract，避免在本模块复制其规则
from tools.http_contract import full_schema


# 准备 ROOT，作为当前流程的中间状态或输出数据。
ROOT = Path(__file__).resolve().parents[2]
# 准备 LEGACY_NAME，作为当前流程的中间状态或输出数据。
LEGACY_NAME = "billing" + "_scripts"
# 准备 LEGACY_NAMESPACE，作为当前流程的中间状态或输出数据。
LEGACY_NAMESPACE = "billing" + "Scripts"
# 准备 LEGACY_ERROR，作为当前流程的中间状态或输出数据。
LEGACY_ERROR = "SCRIPT_" + "NOT_FOUND"


# 业务意图：为测试场景构造 方法 _python_sources 所需的输入、状态或替身。
def _python_sources() -> list[Path]:
    """为测试场景构造 方法 _python_sources 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [path for path in (ROOT / "app").rglob("*.py") if "__pycache__" not in path.parts]


# 业务意图：验证 方法 test_billing_script_table_is_forbidden_and_typed_accounting_remains 覆盖的业务场景、约束条件和异常边界。
def test_billing_script_table_is_forbidden_and_typed_accounting_remains() -> None:
    """验证 方法 test_billing_script_table_is_forbidden_and_typed_accounting_remains 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 set 获取 tables，供后续业务分支继续处理。
    tables = set(Base.metadata.tables)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert LEGACY_NAME not in tables
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "provider_account_cost_versions",
        "provider_statement_items",
        "reconciliation_batches",
        "reconciliation_matches",
        "quota_eq_model_rates",
        "usage_records",
    } <= tables

    # 调用 read_text 获取 schema_and_seed，供后续业务分支继续处理。
    schema_and_seed = (ROOT / "docs/sql/full/initial_schema.sql").read_text(encoding="utf-8")
    # 调用 join 获取 schema_and_seed，供后续业务分支继续处理。
    schema_and_seed += "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "docs/sql/seed").rglob("*.sql"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert LEGACY_NAME not in schema_and_seed.lower()


# 业务意图：验证 方法 test_openapi_has_no_code_submission_or_billing_script_contract 覆盖的业务场景、约束条件和异常边界。
def test_openapi_has_no_code_submission_or_billing_script_contract() -> None:
    """验证 方法 test_openapi_has_no_code_submission_or_billing_script_contract 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 lower 获取 openapi，供后续业务分支继续处理。
    openapi = json.dumps(full_schema(), ensure_ascii=False).lower()
    # 准备 forbidden，作为当前流程的中间状态或输出数据。
    forbidden = {
        LEGACY_NAME,
        LEGACY_NAMESPACE.lower(),
        "billing" + "-scripts",
        "script" + "_content",
        "script" + "_timeout",
        "script" + "_type",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(marker in openapi for marker in forbidden)


# 业务意图：验证 方法 test_frontend_does_not_load_billing_script_namespace 覆盖的业务场景、约束条件和异常边界。
def test_frontend_does_not_load_billing_script_namespace() -> None:
    """验证 方法 test_frontend_does_not_load_billing_script_namespace 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 ('en', 'zh-CN')，逐项执行当前集合的处理逻辑。
    for locale in ("en", "zh-CN"):
        # 准备 locale_root，作为当前流程的中间状态或输出数据。
        locale_root = ROOT / "frontend/src/locales" / locale
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not (locale_root / f"{LEGACY_NAME}.json").exists()
        # 调用 read_text 获取 index_source，供后续业务分支继续处理。
        index_source = (locale_root / "index.ts").read_text(encoding="utf-8")
        # 调用 read_text 获取 settings，供后续业务分支继续处理。
        settings = (locale_root / "enterprise_settings.json").read_text(encoding="utf-8")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert LEGACY_NAME not in index_source
        # 保证内部不变量成立，避免无效状态继续传播。
        assert LEGACY_NAMESPACE not in index_source
        # 保证内部不变量成立，避免无效状态继续传播。
        assert LEGACY_NAMESPACE not in settings


# 业务意图：验证 方法 test_runtime_cannot_execute_tenant_supplied_python 覆盖的业务场景、约束条件和异常边界。
def test_runtime_cannot_execute_tenant_supplied_python() -> None:
    """验证 方法 test_runtime_cannot_execute_tenant_supplied_python 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 dynamic_import_files，供后续业务分支继续处理。
    dynamic_import_files: set[str] = set()
    # 准备 explicit_imports，作为当前流程的中间状态或输出数据。
    explicit_imports: list[tuple[str, object]] = []
    # 遍历 _python_sources()，逐项执行当前集合的处理逻辑。
    for path in _python_sources():
        # 调用 as_posix 获取 relative，供后续业务分支继续处理。
        relative = path.relative_to(ROOT).as_posix()
        # 调用 read_text 获取 source，供后续业务分支继续处理。
        source = path.read_text(encoding="utf-8")
        # 调用 lower 获取 lowered，供后续业务分支继续处理。
        lowered = source.lower()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert LEGACY_NAME not in lowered
        # 保证内部不变量成立，避免无效状态继续传播。
        assert LEGACY_NAMESPACE.lower() not in lowered

        # 调用 parse 获取 tree，供后续业务分支继续处理。
        tree = ast.parse(source, filename=str(path))
        # 遍历 ast.walk(tree)，逐项执行当前集合的处理逻辑。
        for node in ast.walk(tree):
            # 根据 isinstance(node, (ast.Import, ast.ImportFrom)) 选择对应业务分支。
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                # 准备 names，作为当前流程的中间状态或输出数据。
                names = [alias.name for alias in node.names]
                # 保证内部不变量成立，避免无效状态继续传播。
                assert "subprocess" not in names
            # 根据 not isinstance(node, ast.Call) 选择对应业务分支。
            if not isinstance(node, ast.Call):
                # 根据当前条件调整循环控制流。
                continue
            # 根据 isinstance(node.func, ast.Name) 选择对应业务分支。
            if isinstance(node.func, ast.Name):
                # 保证内部不变量成立，避免无效状态继续传播。
                assert node.func.id not in {"exec", "eval"}
                # 根据 node.func.id == '__import__' 选择对应业务分支。
                if node.func.id == "__import__":
                    # 准备 value，作为当前流程的中间状态或输出数据。
                    value = ast.literal_eval(node.args[0]) if node.args else None
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    explicit_imports.append((relative, value))
            # 根据 isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) an… 选择对应业务分支。
            if (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "importlib"
                and node.func.attr == "import_module"
            ):
                # 调用 add 完成当前阶段的外部交互或状态处理。
                dynamic_import_files.add(relative)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert explicit_imports == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert dynamic_import_files <= {
        "app/domains/__init__.py",
        "app/domains/platform/models/__init__.py",
    }


# 旧迁移映射已退役，继续保护当前语言包，避免废弃计费脚本错误码回流。
def test_legacy_error_is_absent_from_active_locales() -> None:
    """验证有效语言包不再包含已退役计费脚本的错误码。"""
    # 同时检查两个现行语言包，不再读取已经删除的一次性迁移脚本。
    for locale in ("en", "zh-CN"):
        # 调用 loads 获取 errors，供后续业务分支继续处理。
        errors = json.loads((ROOT / "app/i18n/locales" / locale / "errors.json").read_text(encoding="utf-8"))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert LEGACY_ERROR not in errors
