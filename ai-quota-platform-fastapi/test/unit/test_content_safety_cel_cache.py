"""CEL cache correctness, freshness and bounded retention without load generation."""

# Functional assertions compare decisions/evidence and compile counts, never elapsed-time thresholds.
from collections.abc import Iterator

# 装配 asdict 依赖，使 test_content_safety_cel_cache 使用标准接口完成其职责
from dataclasses import asdict

# 装配 UTC, datetime 依赖，使 test_content_safety_cel_cache 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 lru_cache 依赖，使 test_content_safety_cel_cache 使用标准接口完成其职责
from functools import lru_cache

# 装配 SimpleNamespace 依赖，使 test_content_safety_cel_cache 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_cel_cache 使用标准接口完成其职责
from typing import Any

# Real CEL and an in-memory database exercise parsing and rule selection without external services.
from celpy import Environment, Expression

# 装配 pytest 依赖，使 test_content_safety_cel_cache 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# Reuse the production pipeline and existing synthetic policy builder.
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_cel as cache

# 复用真实实现 app.domains.platform.models.cel_rule，避免在本模块复制其规则
from app.domains.platform.models.cel_rule import CelRule

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy


@pytest.fixture(autouse=True)
def empty_cache() -> Iterator[None]:
    """Keep tests independent of warmed expressions from other content-safety cases."""
    # Clear before and after each case so no order-dependent cache hit hides a compilation.
    cache._compiled_ast.cache_clear()
    # 向调用方逐项交付 空值
    yield
    # 调用 cache._compiled_ast.cache_clear 完成 empty_cache 此阶段的边界操作
    cache._compiled_ast.cache_clear()


@pytest.fixture
def compile_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Observe actual parses while retaining the real engine and failure behavior."""
    # Spy on the class method used by both cold and uncached paths.
    calls: list[str] = []
    # 为 compile_calls 准备 original 场景数据
    original = Environment.compile

    def compile_recorded(environment: Environment, expression: str) -> Expression:
        """Record one parse, including attempts that fail."""
        # Record before compiling so malformed rules cannot masquerade as cached successes.
        calls.append(expression)
        # 将 original、environment、expression 交还调用方，作为 compile_recorded 的处理结果
        return original(environment, expression)

    # 为 compile_calls 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(Environment, "compile", compile_recorded)
    # 将 calls 交还调用方，作为 compile_calls 的处理结果
    return calls


def rule(expression: str, *, rule_id: int = 3, action: str = "block") -> SimpleNamespace:
    """Build a rule with explicit behavior and no stored request state."""
    # Draft previews may use negative IDs; production selection supplies tenant identity separately.
    return SimpleNamespace(
        id=rule_id, expression=expression, action=action, severity="high", enabled=True, scope="both"
    )


async def evaluate(
    rules: list[SimpleNamespace] | None,
    *,
    value: str = "合成秘密",
    enterprise_id: int = 7,
    model: str = "gpt-5",
    protocol: str = "openai_chat",
    failure_mode: str = "block",
    session: AsyncSession | None = None,
) -> safety.ContentSafetyEvaluation:
    """Run real content safety with unrelated detectors explicitly disabled."""
    # Explicit masking/provider lists isolate this feature without weakening production selection.
    return await safety.evaluate_content(
        session,
        enterprise_id=enterprise_id,
        protocol=protocol,
        model=model,
        stage="input",
        value=value,
        policy=policy(regex_enabled=False, cel_enabled=True, llm_failure_mode=failure_mode),
        detection_rules=[],
        masking_rules=[],
        cel_rules=rules,
        provider_configs=[],
    )


def without_timings(value: Any) -> Any:
    """Exclude only measured latency from complete result/evidence comparisons."""
    # Decisions, hashes, rule snapshots, errors and coverage counts remain exact assertions.
    if isinstance(value, dict):
        # 将 key、without_timings、item、value.items 交还调用方，作为 without_timings 的处理结果
        return {key: without_timings(item) for key, item in value.items() if key != "latency_ms"}
    # 根据 isinstance、value、list、tuple 识别可提前完成的路径，避免继续执行后续步骤
    if isinstance(value, (list, tuple)):
        # 将 without_timings、item、value 交还调用方，作为 without_timings 的处理结果
        return [without_timings(item) for item in value]
    # 将 value 交还调用方，作为 without_timings 的处理结果
    return value


async def test_cache_reuses_parse_but_evaluates_fresh_inputs(compile_calls: list[str]) -> None:
    """Different content/model/protocol values must never inherit a cached decision."""
    # Each variable independently changes the result after the same expression has been warmed.
    detector = rule('content.contains("秘密") && model == "gpt-5" && protocol == "openai_chat"')
    # 为 cache_reuses_parse_but_evaluates_fresh_inputs 准备 outcomes 场景数据
    outcomes = [
        await evaluate([detector]),
        await evaluate([detector], value="ordinary"),
        await evaluate([detector], model="other"),
        await evaluate([detector], protocol="anthropic"),
        await evaluate([detector]),
    ]
    # 核对 item.action、outcomes 满足 cache_reuses_parse_but_evaluates_fresh_inputs 的预期契约
    assert [item.action for item in outcomes] == ["block", "allow", "allow", "allow", "block"]
    # 核对 compile_calls、detector.expression 满足 cache_reuses_parse_but_evaluates_fresh_inputs 的预期契约
    assert compile_calls == [detector.expression]


async def test_edits_actions_disable_scope_and_preview_take_effect(compile_calls: list[str]) -> None:
    """A warm parse cannot freeze mutable rule configuration or preview contents."""
    # The same negative draft ID must distinguish both source edits and non-source policy changes.
    detector = rule("true", rule_id=-1, action="log")
    # 核对 Await.action、evaluate、detector 满足 edits_actions_disable_scope_and_preview_take_effect 的预期契约
    assert (await evaluate([detector])).action == "log"
    # 为 edits_actions_disable_scope_and_preview_take_effect 准备 detector.action 场景数据
    detector.action = "block"
    # 核对 Await.action、evaluate、detector 满足 edits_actions_disable_scope_and_preview_take_effect 的预期契约
    assert (await evaluate([detector])).action == "block"
    # 为 edits_actions_disable_scope_and_preview_take_effect 准备 detector.expression 场景数据
    detector.expression = "false"
    # 核对 Await.action、evaluate、detector 满足 edits_actions_disable_scope_and_preview_take_effect 的预期契约
    assert (await evaluate([detector])).action == "allow"
    # 为 edits_actions_disable_scope_and_preview_take_effect 准备 detector.expression 场景数据
    detector.expression = "true"
    # 为 edits_actions_disable_scope_and_preview_take_effect 准备 detector.enabled 场景数据
    detector.enabled = False
    # 核对 Await.matched_paths、evaluate、detector 满足 edits_actions_disable_scope_and_preview_take_effect 的预期契约
    assert (await evaluate([detector])).matched_paths == []
    # 为 edits_actions_disable_scope_and_preview_take_effect 准备 (detector.enabled, detector.scope) 场景数据
    detector.enabled, detector.scope = True, "output"
    # 核对 Await.matched_paths、evaluate、detector 满足 edits_actions_disable_scope_and_preview_take_effect 的预期契约
    assert (await evaluate([detector])).matched_paths == []
    # 为 edits_actions_disable_scope_and_preview_take_effect 准备 detector.scope 场景数据
    detector.scope = "both"
    # 核对 Await.action、evaluate、detector 满足 edits_actions_disable_scope_and_preview_take_effect 的预期契约
    assert (await evaluate([detector])).action == "block"
    # 核对 compile_calls 满足 edits_actions_disable_scope_and_preview_take_effect 的预期契约
    assert compile_calls == ["true", "false"]


def test_tenant_rule_and_compiler_identity_partition_cache(
    compile_calls: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """No parse entry is shared across tenant/rule/compiler identity boundaries."""
    # Repeated identical identity hits once; each changed identity creates a separate entry.
    for enterprise_id, rule_id in [(7, 3), (7, 3), (8, 3), (7, 4)]:
        # 调用 cache.compile_cel_expression 完成 test_tenant_rule_and_compiler_identity_partition_cache 此阶段的边界操作
        cache.compile_cel_expression(enterprise_id, rule_id, "true")
    # 为 tenant_rule_and_compiler_identity_partition_cache 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(cache, "CEL_AST_CACHE_ABI", cache.CEL_AST_CACHE_ABI + 1)
    # 调用 cache.compile_cel_expression 完成 test_tenant_rule_and_compiler_identity_partition_cache 此阶段的边界操作
    cache.compile_cel_expression(7, 3, "true")
    # 核对 compile_calls 满足 tenant_rule_and_compiler_identity_partition_cache 的预期契约
    assert compile_calls == ["true"] * 4


def test_lru_eviction_preserves_recent_entry(monkeypatch: pytest.MonkeyPatch, compile_calls: list[str]) -> None:
    """Use three expressions and a two-slot cache to test eviction without load."""
    # Shrink only the test wrapper, retaining the production compiler and LRU implementation.
    monkeypatch.setattr(cache, "_compiled_ast", lru_cache(maxsize=2)(cache._compiled_ast.__wrapped__))
    # 逐轮处理 此处限定的输入，使 test_lru_eviction_preserves_recent_entry 按声明的范围推进
    for expression in ["true", "false", "true", "1 == 1", "true", "false"]:
        # 调用 cache.compile_cel_expression 完成 test_lru_eviction_preserves_recent_entry 此阶段的边界操作
        cache.compile_cel_expression(7, 3, expression)
    # 核对 compile_calls 满足 lru_eviction_preserves_recent_entry 的预期契约
    assert compile_calls == ["true", "false", "1 == 1", "false"]
    # 核对 cache._compiled_ast.cache_info(…).currsize、cache._compiled_ast.c… 满足 lru_eviction_preserves_recent_entry 的预期契约
    assert cache._compiled_ast.cache_info().currsize == 2


async def test_oversized_sources_execute_without_retention(
    monkeypatch: pytest.MonkeyPatch, compile_calls: list[str]
) -> None:
    """The cache admission limit must not reject or truncate a valid rule."""
    # A tiny test threshold exercises the boundary without creating a large synthetic expression.
    monkeypatch.setattr(cache, "CEL_AST_CACHE_MAX_CHARS", 3)
    # 逐轮处理 range，使 test_oversized_sources_execute_without_retention 按声明的范围推进
    for _ in range(2):
        # 核对 Await.action、evaluate、rule 满足 oversized_sources_execute_without_retention 的预期契约
        assert (await evaluate([rule("true")])).action == "block"
    # 核对 compile_calls 满足 oversized_sources_execute_without_retention 的预期契约
    assert compile_calls == ["true", "true"]
    # 核对 cache._compiled_ast.cache_info(…).currsize、cache._compiled_ast.c… 满足 oversized_sources_execute_without_retenti…
    assert cache._compiled_ast.cache_info().currsize == 0


@pytest.mark.parametrize("failure_mode", ["allow", "block"])
@pytest.mark.parametrize("expression,parses", [("[", 2), ("missing_variable == 1", 1), ('content.matches("[")', 1)])
async def test_errors_keep_failure_policy_and_coverage(
    failure_mode: str, expression: str, parses: int, compile_calls: list[str]
) -> None:
    """Parse errors are retried; cached runtime failures still evaluate and audit every time."""
    # Repeating a failure verifies that neither a decision nor an exception replaces evaluation.
    results = [await evaluate([rule(expression)], failure_mode=failure_mode) for _ in range(2)]
    # 逐轮处理 results，使 test_errors_keep_failure_policy_and_coverage 按声明的范围推进
    for result in results:
        # 核对 result.action、failure_mode 满足 errors_keep_failure_policy_and_coverage 的预期契约
        assert result.action == failure_mode
        # 核对 result.coverage 满足 errors_keep_failure_policy_and_coverage 的预期契约
        assert result.coverage is not None
        # 为 errors_keep_failure_policy_and_coverage 准备 detector 场景数据
        detector = next(item for item in result.coverage["detectors"] if item["source"] == "cel")
        # 核对 detector 满足 errors_keep_failure_policy_and_coverage 的预期契约
        assert detector["status"] == "error" and detector["rules_failed"] == 1
    # 核对 parses、len、compile_calls 满足 errors_keep_failure_policy_and_coverage 的预期契约
    assert len(compile_calls) == parses


@pytest.mark.parametrize(
    "expression",
    ['content.matches("合成(?=秘密)")', r'content.matches(r"\w{4}")', r'(content + content).matches(r"^(.+)\1$")'],
)
async def test_warm_results_match_uncached_evidence(expression: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Warm cache preserves legacy Python regex behavior and all non-timing evidence."""
    # A log rule precedes a blocker; invalid trailing CEL must remain unevaluated.
    detectors = [rule("true", rule_id=1, action="log"), rule(expression), rule("[", rule_id=5)]
    # 为 warm_results_match_uncached_evidence 准备 cold 场景数据
    cold = await evaluate(detectors)
    # 为 warm_results_match_uncached_evidence 准备 warm 场景数据
    warm = await evaluate(detectors)
    # 把资源使用限定在 monkeypatch.context() 内，退出时交还上下文管理器收尾
    with monkeypatch.context() as context:
        # 为 warm_results_match_uncached_evidence 替换此处依赖，使测试输入和外部副作用可控
        context.setattr(
            safety, "compile_cel_expression", lambda enterprise, identifier, source: Environment().compile(source)
        )
        # 为 warm_results_match_uncached_evidence 准备 uncached 场景数据
        uncached = await evaluate(detectors)
    # 核对 cold.action、warm.action、uncached.action 满足 warm_results_match_uncached_evidence 的预期契约
    assert cold.action == warm.action == uncached.action == "block"
    # 核对 warm.matched_paths 满足 warm_results_match_uncached_evidence 的预期契约
    assert warm.matched_paths == ["cel:1", "cel:3"]
    # 核对 without_timings、asdict、cold、warm、uncached 满足 warm_results_match_uncached_evidence 的预期契约
    assert without_timings(asdict(cold)) == without_timings(asdict(warm)) == without_timings(asdict(uncached))


async def test_database_rule_selection_remains_live(compile_calls: list[str]) -> None:
    """Real ORM reads still enforce tenant, scope, disable, deletion and expression edits."""
    # A disposable in-memory schema tests SQL selection without writing to the updated development DB.
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 connection.run_sync 完成 test_database_rule_selection_remains_live 此阶段的边界操作
            await connection.run_sync(CelRule.__table__.create)
        # 将数据库操作限定在 AsyncSession(engine, expire_on_commit=False) 的生命周期内，由上下文完成退出处理
        async with AsyncSession(engine, expire_on_commit=False) as session:
            # 为 database_rule_selection_remains_live 准备 detector 场景数据
            detector = CelRule(enterprise_id=7, name="cache-rule", expression="true", action="block", scope="both")
            # 通过 session.add 维护 test_database_rule_selection_remains_live 的阶段集合，使后续成员处理基于最新状态
            session.add(detector)
            # 提交事务，使本次数据库变更生效
            await session.commit()
            # 核对 Await.action、evaluate、session 满足 database_rule_selection_remains_live 的预期契约
            assert (await evaluate(None, session=session)).action == "block"
            # 核对 Await.action、evaluate、session 满足 database_rule_selection_remains_live 的预期契约
            assert (await evaluate(None, session=session, enterprise_id=8)).action == "allow"
            # Each committed edit is observed by the next normal rule query, with no TTL delay.
            for field, value in [
                ("expression", "false"),
                ("expression", "true"),
                ("enabled", False),
                ("enabled", True),
                ("scope", "output"),
                ("scope", "both"),
                ("deleted_at", datetime.now(UTC).replace(tzinfo=None)),
            ]:
                # 调用 setattr 完成 test_database_rule_selection_remains_live 此阶段的边界操作
                setattr(detector, field, value)
                # 提交事务，使本次数据库变更生效
                await session.commit()
                # 为 database_rule_selection_remains_live 准备 expected 场景数据
                expected = (
                    "block"
                    if detector.expression == "true"
                    and detector.enabled
                    and detector.scope == "both"
                    and detector.deleted_at is None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else "allow"
                )
                # 核对 Await.action、expected、evaluate、session 满足 database_rule_selection_remains_live 的预期契约
                assert (await evaluate(None, session=session)).action == expected
        # 核对 compile_calls 满足 database_rule_selection_remains_live 的预期契约
        assert compile_calls == ["true", "false"]
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Always dispose the owned engine; this fixture never touches a configured MySQL endpoint.
        await engine.dispose()
