"""Static gate for the single-domain architecture and public API contract."""

# 模块说明：实现 architecture_scan 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 ast 依赖，使 architecture_scan 使用标准接口完成其职责
import ast

# 装配 Path 依赖，使 architecture_scan 使用标准接口完成其职责
from pathlib import Path


# 准备 PROJECT_ROOT，作为当前流程的中间状态或输出数据。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
# 准备 VERSIONED_MARKER，作为当前流程的中间状态或输出数据。
VERSIONED_MARKER = "v" + "2"

# 调用 frozenset 获取 FORBIDDEN_PATHS，供后续业务分支继续处理。
FORBIDDEN_PATHS = frozenset(
    {
        "app/models",
        "app/routers",
        "app/schemas",
        "app/services",
        "app/core/services",
        f"frontend/src/views/{VERSIONED_MARKER}",
        f"frontend/src/utils/{VERSIONED_MARKER}Request.js",
        f"frontend/src/api/accounting{VERSIONED_MARKER.upper()}.js",
    }
)
# 准备 FORBIDDEN_IMPORT_PREFIXES，作为当前流程的中间状态或输出数据。
FORBIDDEN_IMPORT_PREFIXES = (
    "app.models",
    "app.routers",
    "app.schemas",
    "app.services",
    "app.core.services",
)
# 准备 SOURCE_ROOTS，作为当前流程的中间状态或输出数据。
SOURCE_ROOTS = (
    PROJECT_ROOT / "app",
    PROJECT_ROOT / "frontend/src",
    PROJECT_ROOT / "tools",
)


# 业务意图：为维护工具提供 方法 _module_name 的输入处理、校验或结果生成。
def _module_name(path: Path, project_root: Path) -> str:
    """为维护工具提供 方法 _module_name 的输入处理、校验或结果生成。"""
    # 调用 with_suffix 获取 relative，供后续业务分支继续处理。
    relative = path.relative_to(project_root).with_suffix("")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ".".join(relative.parts)


# 业务意图：为维护工具提供 方法 _python_imports 的输入处理、校验或结果生成。
def _python_imports(path: Path, project_root: Path) -> set[str]:
    """为维护工具提供 方法 _python_imports 的输入处理、校验或结果生成。"""
    # 调用 parse 获取 tree，供后续业务分支继续处理。
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    # 调用 set 获取 imports，供后续业务分支继续处理。
    imports: set[str] = set()
    # 调用 _module_name 获取 current_module，供后续业务分支继续处理。
    current_module = _module_name(path, project_root)
    # 遍历 ast.walk(tree)，逐项执行当前集合的处理逻辑。
    for node in ast.walk(tree):
        # 根据 isinstance(node, ast.Import) 选择对应业务分支。
        if isinstance(node, ast.Import):
            # 调用 update 完成当前阶段的外部交互或状态处理。
            imports.update(alias.name for alias in node.names)
        # 根据 isinstance(node, ast.ImportFrom) 选择对应业务分支。
        elif isinstance(node, ast.ImportFrom):
            # 准备 module，作为当前流程的中间状态或输出数据。
            module = node.module or ""
            # 根据 node.level 选择对应业务分支。
            if node.level:
                # 准备 base，作为当前流程的中间状态或输出数据。
                base = current_module.split(".")[: -node.level]
                # 调用 join 获取 module，供后续业务分支继续处理。
                module = ".".join(base + ([module] if module else []))
            # 调用 add 完成当前阶段的外部交互或状态处理。
            imports.add(module)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return imports


# 业务意图：Return architecture violations without importing the application.
def scan(project_root: Path = PROJECT_ROOT) -> list[str]:
    """Return architecture violations without importing the application."""

    # 准备 errors，作为当前流程的中间状态或输出数据。
    errors: list[str] = []
    # 遍历 sorted(FORBIDDEN_PATHS)，逐项执行当前集合的处理逻辑。
    for relative in sorted(FORBIDDEN_PATHS):
        # 根据 (project_root / relative).exists() 选择对应业务分支。
        if (project_root / relative).exists():
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(f"legacy architecture path exists: {relative}")

    # 遍历 SOURCE_ROOTS，逐项执行当前集合的处理逻辑。
    for configured_root in SOURCE_ROOTS:
        # 准备 root，作为当前流程的中间状态或输出数据。
        root = project_root / configured_root.relative_to(PROJECT_ROOT)
        # 根据 not root.exists() 选择对应业务分支。
        if not root.exists():
            # 根据当前条件调整循环控制流。
            continue
        # 遍历 sorted(root.rglob('*'))，逐项执行当前集合的处理逻辑。
        for path in sorted(root.rglob("*")):
            # 根据 not path.is_file() or '__pycache__' in path.parts 选择对应业务分支。
            if not path.is_file() or "__pycache__" in path.parts:
                # 根据当前条件调整循环控制流。
                continue
            # 根据 path.suffix.lower() not in {'.py', '.js', '.ts', '.vue'} 选择对应业务分支。
            if path.suffix.lower() not in {".py", ".js", ".ts", ".vue"}:
                # 根据当前条件调整循环控制流。
                continue
            # 调用 as_posix 获取 relative，供后续业务分支继续处理。
            relative = path.relative_to(project_root).as_posix()
            # 根据 VERSIONED_MARKER in path.name.lower() 选择对应业务分支。
            if VERSIONED_MARKER in path.name.lower():
                # 调用 append 完成当前阶段的外部交互或状态处理。
                errors.append(f"versioned architecture filename: {relative}")
            # 调用 read_text 获取 text，供后续业务分支继续处理。
            text = path.read_text(encoding="utf-8", errors="replace")
            # 根据 relative != 'tools/architecture_scan.py' and (f'/api/{VERSIONED_MARKER}' in text… 选择对应业务分支。
            if relative != "tools/architecture_scan.py" and (
                f"/api/{VERSIONED_MARKER}" in text
                or f"views/{VERSIONED_MARKER}" in text
                or f"{VERSIONED_MARKER}Request" in text
            ):
                # 调用 append 完成当前阶段的外部交互或状态处理。
                errors.append(f"versioned internal API reference: {relative}")
            # 根据 path.suffix.lower() == '.py' 选择对应业务分支。
            if path.suffix.lower() == ".py":
                # 遍历 _python_imports(path, project_root)，逐项执行当前集合的处理逻辑。
                for imported in _python_imports(path, project_root):
                    # 根据 imported.startswith(FORBIDDEN_IMPORT_PREFIXES) 选择对应业务分支。
                    if imported.startswith(FORBIDDEN_IMPORT_PREFIXES):
                        # 调用 append 完成当前阶段的外部交互或状态处理。
                        errors.append(f"legacy architecture import: {relative}: {imported}")

    # 准备 base_declarations，作为当前流程的中间状态或输出数据。
    base_declarations = []
    # 遍历 (project_root / 'app').rglob('*.py')，逐项执行当前集合的处理逻辑。
    for path in (project_root / "app").rglob("*.py"):
        # 根据 'DeclarativeBase' in path.read_text(encoding='utf-8', errors='replace') 选择对应业务分支。
        if "DeclarativeBase" in path.read_text(encoding="utf-8", errors="replace"):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            base_declarations.append(path.relative_to(project_root).as_posix())
    # 根据 base_declarations != ['app/domains/base.py'] 选择对应业务分支。
    if base_declarations != ["app/domains/base.py"]:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        errors.append(f"canonical ORM base violation: {sorted(base_declarations)}")

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return sorted(set(errors))


# 业务意图：执行 方法 main 对应的维护工具入口，处理输入并报告结果。
def main() -> int:
    """执行 方法 main 对应的维护工具入口，处理输入并报告结果。"""
    # 调用 scan 获取 errors，供后续业务分支继续处理。
    errors = scan()
    # 根据 errors 选择对应业务分支。
    if errors:
        # 调用 print 完成当前阶段的外部交互或状态处理。
        print("\n".join(errors))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 1
    # 调用 print 完成当前阶段的外部交互或状态处理。
    print("Single-domain architecture scan passed")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return 0


# 根据 __name__ == '__main__' 选择对应业务分支。
if __name__ == "__main__":
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SystemExit(main())
