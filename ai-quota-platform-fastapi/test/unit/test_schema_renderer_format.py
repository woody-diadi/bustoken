"""Formatting contracts for the deterministic accounting SQL renderer."""

# 模块说明：实现 test_schema_renderer_format 的职责、边界和可观察行为。

# 复用真实实现 tools.render_schema，避免在本模块复制其规则
from tools.render_schema import render, target_metadata


# 业务意图：验证 方法 test_rendered_release_sql_has_canonical_line_endings 覆盖的业务场景、约束条件和异常边界。
def test_rendered_release_sql_has_canonical_line_endings() -> None:
    """验证 方法 test_rendered_release_sql_has_canonical_line_endings 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 render 获取 sql，供后续业务分支继续处理。
    sql = render(target_metadata())

    # 保证内部不变量成立，避免无效状态继续传播。
    assert sql.endswith("\n")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "\r" not in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(line == line.rstrip() for line in sql.splitlines())


# 业务意图：验证 方法 test_rendered_release_sql_creates_all_foreign_keys_inline 覆盖的业务场景、约束条件和异常边界。
def test_rendered_release_sql_creates_all_foreign_keys_inline() -> None:
    """验证 方法 test_rendered_release_sql_creates_all_foreign_keys_inline 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 render 获取 sql，供后续业务分支继续处理。
    sql = render(target_metadata())

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "ALTER TABLE" not in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "SET FOREIGN_KEY_CHECKS = 0;" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "SET FOREIGN_KEY_CHECKS = 1;" in sql
