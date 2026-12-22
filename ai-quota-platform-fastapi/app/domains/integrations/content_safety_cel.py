"""Bounded CEL syntax-tree reuse without retaining request inputs or decisions."""

# Standard-library LRU bounds each worker independently and does not retain failed compilations.
from functools import lru_cache

# Compile with the same default environment used by content safety; runners remain request-local.
from celpy import Environment, Expression


# Bound both entry count and admitted source length; larger valid rules still execute uncached.
CEL_AST_CACHE_SIZE = 256
# 保存 CEL_AST_CACHE_MAX_CHARS 的阶段状态，供 content_safety_cel 后续判断与输出复用
CEL_AST_CACHE_MAX_CHARS = 4096
# Bump when changing compilation annotations/options; hot workers must not mix compiler semantics.
CEL_AST_CACHE_ABI = 1


@lru_cache(maxsize=CEL_AST_CACHE_SIZE)
def _compiled_ast(enterprise_id: int, rule_id: int, expression: str, compiler_abi: int) -> Expression:
    """Partition parse trees by tenant, rule, exact source and compilation semantics."""
    # Identity arguments intentionally participate only in the key; no policy or request is cached.
    return Environment().compile(expression)


def compile_cel_expression(enterprise_id: int, rule_id: int, expression: str) -> Expression:
    """Return a read-only parse tree; preserve parse errors and oversized-rule behavior."""
    # Do not truncate/reject existing long rules merely to limit retained cache memory.
    if len(expression) > CEL_AST_CACHE_MAX_CHARS:
        # 将 Environment(…).compile、expression、Environment 交还调用方，作为 compile_cel_expression 的处理结果
        return Environment().compile(expression)
    # Exact source makes edits and draft previews effective immediately without caching rule selection.
    return _compiled_ast(enterprise_id, rule_id, expression, CEL_AST_CACHE_ABI)
