"""Metadata cache isolation must never capture event data or change SQL assignment order."""

# Exercise production expression construction with the real MySQL dialect, without opening a database.
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, case

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql.aiomysql import dialect

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry

# 复用真实实现 app.domains.integrations.request_audit_projection，避免在本模块复制其规则
from app.domains.integrations.request_audit_projection import _mysql_projection


def test_projection_cache_keys_and_parameter_isolation() -> None:
    """Actual dialect identity and ordered shape separate entries while values remain execution-only."""
    # Different dialect objects can carry different server capabilities and must not share lambda identity.
    first, second = dialect(), dialect()
    # 为 projection_cache_keys_and_parameter_isolation 准备 first.server_version_info, second.server_version_info 场景数据
    first.server_version_info = second.server_version_info = (8, 0, 46)
    # 为 projection_cache_keys_and_parameter_isolation 准备 shape 场景数据
    shape = ("id", "sequence", "reason")
    # 为 projection_cache_keys_and_parameter_isolation 准备 expression 场景数据
    expression = _mysql_projection(first, shape)
    # 核对 expression、_mysql_projection、first、shape 满足 projection_cache_keys_and_parameter_isolation 的预期契约
    assert expression is _mysql_projection(first, shape)
    # 核对 expression._generate_cache_key、_mysql_projection(…)._generate_ca… 满足 projection_cache_keys_and_parameter_isola…
    assert expression._generate_cache_key() != _mysql_projection(second, shape)._generate_cache_key()
    # 核对 expression._generate_cache_key、_mysql_projection(…)._generate_ca… 满足 projection_cache_keys_and_parameter_isola…
    assert expression._generate_cache_key() != _mysql_projection(first, tuple(reversed(shape)))._generate_cache_key()
    # The actual compiled-cache execution path must hit without retaining the first event's values.
    cache: dict = {}
    # 为 projection_cache_keys_and_parameter_isolation 准备 (compiled, _, initial) 场景数据
    compiled, _, initial = expression._compile_w_cache(dialect=first, compiled_cache=cache, column_keys=list(shape))
    # 为 projection_cache_keys_and_parameter_isolation 准备 (repeated, _, hit) 场景数据
    repeated, _, hit = expression._compile_w_cache(dialect=first, compiled_cache=cache, column_keys=list(shape))
    # 核对 initial.name、hit.name、repeated、compiled 满足 projection_cache_keys_and_parameter_isolation 的预期契约
    assert initial.name == "CACHE_MISS" and hit.name == "CACHE_HIT" and repeated is compiled
    # 核对 compiled.construct_params 满足 projection_cache_keys_and_parameter_isolation 的预期契约
    assert compiled.construct_params({"id": "a", "sequence": 1, "reason": "keep"})["reason"] == "keep"
    # 核对 compiled.construct_params 满足 projection_cache_keys_and_parameter_isolation 的预期契约
    assert compiled.construct_params({"id": "b", "sequence": 2, "reason": None})["reason"] is None
    # 核对 str(…).rfind、str、compiled 满足 projection_cache_keys_and_parameter_isolation 的预期契约
    assert str(compiled).rfind("sequence = CASE") > str(compiled).rfind("reason = CASE")
    # Cache values are structural only; unknown snapshot keys are rejected rather than silently dropped.
    with pytest.raises(KeyError, match="not_a_column"):
        # 调用 _mysql_projection 完成 test_projection_cache_keys_and_parameter_isolation 此阶段的边界操作
        _mysql_projection(first, ("id", "sequence", "not_a_column"))
    # The original complete projection also rejects during its CASE construction, before INSERT compilation.
    table: Table = RequestAuditEntry.__table__  # type: ignore[assignment]
    # 为 projection_cache_keys_and_parameter_isolation 准备 original 场景数据
    original = insert(table).values(id="a", sequence=1, not_a_column="x")
    # 为 projection_cache_keys_and_parameter_isolation 准备 newer 场景数据
    newer = original.inserted.sequence > table.c.sequence
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 projection_cache_keys_and_parameter_isolation 通过
    with pytest.raises(KeyError, match="not_a_column"):
        # 求值 [(key, case((newer, original.inserted[key]), else_=table.c[key])) for key in ('id…
        [
            (key, case((newer, original.inserted[key]), else_=table.c[key]))
            for key in ("id", "sequence", "not_a_column")
            if key not in {"id", "sequence"}
        ]


def test_projection_expression_lru_is_bounded() -> None:
    """Evicted expressions rebuild with the same valid cache identity and no stale parameters."""
    # Separate dialect identities exercise the bounded outer cache without inventing business column names.
    _mysql_projection.cache_clear()
    # 为 projection_expression_lru_is_bounded 准备 first 场景数据
    first = dialect()
    # 为 projection_expression_lru_is_bounded 准备 shape 场景数据
    shape = ("id", "sequence")
    # 为 projection_expression_lru_is_bounded 准备 key 场景数据
    key = _mysql_projection(first, shape)._generate_cache_key()
    # 逐轮处理 range，使 test_projection_expression_lru_is_bounded 按声明的范围推进
    for _ in range(130):
        # 调用 _mysql_projection 完成 test_projection_expression_lru_is_bounded 此阶段的边界操作
        _mysql_projection(dialect(), shape)
    # 核对 _mysql_projection.cache_info(…).currsize、_mysql_projection.cache… 满足 projection_expression_lru_is_bounded 的预期契约
    assert _mysql_projection.cache_info().currsize == 128
    # 核对 key、_mysql_projection(…)._generate_cache_key、_mysql_projection、f… 满足 projection_expression_lru_is_bounded 的预期契约
    assert _mysql_projection(first, shape)._generate_cache_key() == key
