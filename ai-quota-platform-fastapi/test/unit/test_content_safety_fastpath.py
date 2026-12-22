"""Authoritative per-request capability reads and release-disabled output work."""

# 装配 AsyncMock, Mock 依赖，使 test_content_safety_fastpath 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 pytest 依赖，使 test_content_safety_fastpath 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.platform.models.content_detection_rule，避免在本模块复制其规则
from app.domains.platform.models.content_detection_rule import ContentDetectionRule

# 复用真实实现 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import ContentSafetyPolicy

# 复用真实实现 app.domains.platform.models.masking_rule，避免在本模块复制其规则
from app.domains.platform.models.masking_rule import MaskingRule

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy, rule

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session


# 定义异步函数 evaluate，接收 session, value
async def evaluate(session, value, **kwargs):
    # 将 safety.evaluate_content、session、value、kwargs 交还调用方，作为 evaluate 的处理结果
    return await safety.evaluate_content(
        session, enterprise_id=7, protocol="openai_chat", model="test", stage="input", value=value, **kwargs
    )


# 验证 confirmed_no_processing_skips_full_body_work 场景，使用独立测试输入和断言
@pytest.mark.parametrize("active", [None, policy(enabled=False), policy(input_validation_enabled=False)])
async def test_confirmed_no_processing_skips_full_body_work(monkeypatch, active):
    # 为 confirmed_no_processing_skips_full_body_work 准备 session 场景数据
    session = Session((Result([]),), scalar=active)
    # 为 confirmed_no_processing_skips_full_body_work 准备 serialization 场景数据
    serialization = Mock(side_effect=AssertionError("inactive content must not be serialized"))
    # 为 confirmed_no_processing_skips_full_body_work 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "_serialized", serialization)
    # 为 confirmed_no_processing_skips_full_body_work 准备 body 场景数据
    body = {"messages": [{"content": "x" * 524288}]}
    # 保留 result 的实际执行结果，供 confirmed_no_processing_skips_full_body_work 核对行为
    result = await evaluate(session, body)
    # 核对 result.output、body、result.action 满足 confirmed_no_processing_skips_full_body_work 的预期契约
    assert result.output is body and result.action == "allow"
    # 核对 result.content_hash、result.coverage 满足 confirmed_no_processing_skips_full_body_work 的预期契约
    assert result.content_hash is None and result.coverage["status"] == "skipped"
    # 核对 confirmed_no_processing_skips_full_body_work 的调用或失败契约，防止仅返回成功而漏验副作用
    serialization.assert_not_called()


# 验证 unknown_configuration_cannot_take_disabled_path 场景，使用独立测试输入和断言
@pytest.mark.parametrize("failed_read", ["policy", "mask"])
async def test_unknown_configuration_cannot_take_disabled_path(failed_read):
    # 为 unknown_configuration_cannot_take_disabled_path 准备 session 场景数据
    session = Session(scalar=None)
    # 为 unknown_configuration_cannot_take_disabled_path 准备 failure 场景数据
    failure = RuntimeError("authoritative configuration unavailable")
    # 依据 failed_read 区分处理路径，保证 test_unknown_configuration_cannot_take_disabled_path 只执行适用分支
    if failed_read == "policy":
        # 为 unknown_configuration_cannot_take_disabled_path 准备 session.scalar 场景数据
        session.scalar = AsyncMock(side_effect=failure)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 unknown_configuration_cannot_take_disabled_path 准备 session.execute 场景数据
        session.execute = AsyncMock(side_effect=failure)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unknown_configuration_cannot_take_disabled_path 通过
    with pytest.raises(RuntimeError, match="authoritative configuration unavailable"):
        # 等待 evaluate 完成 test_unknown_configuration_cannot_take_disabled_path 此阶段的边界操作
        await evaluate(session, {})


# 验证 mask_only_configuration_still_redacts_before_dispatch 场景，使用独立测试输入和断言
async def test_mask_only_configuration_still_redacts_before_dispatch():
    # 为 mask_only_configuration_still_redacts_before_dispatch 准备 session 场景数据
    session = Session((Result([rule(1, "secret", "mask")]),), scalar=None)
    # 为 mask_only_configuration_still_redacts_before_dispatch 准备 body 场景数据
    body = {"messages": [{"role": "user", "content": "secret"}]}
    # 保留 result 的实际执行结果，供 mask_only_configuration_still_redacts_before_dispatch 核对行为
    result = await evaluate(session, body)
    # 核对 result.output 满足 mask_only_configuration_still_redacts_before_dispatch 的预期契约
    assert result.output["messages"][0]["content"] == "****"
    # 核对 result.content_hash、result.action 满足 mask_only_configuration_still_redacts_before_dispatch 的预期契约
    assert result.action == "mask" and result.content_hash


# 验证 enabled_empty_detector_policy_keeps_size_limit 场景，使用独立测试输入和断言
async def test_enabled_empty_detector_policy_keeps_size_limit():
    # 保留 result 的实际执行结果，供 enabled_empty_detector_policy_keeps_size_limit 核对行为
    result = await evaluate(
        Session(), "oversized", policy=policy(max_content_chars=1, regex_enabled=False), masking_rules=[]
    )
    # 核对 result.action、result.error_code 满足 enabled_empty_detector_policy_keeps_size_limit 的预期契约
    assert result.action == "block" and result.error_code == "CONTENT_INPUT_TOO_LARGE"


# 验证 output_release_disable_does_not_query_or_serialize 场景，使用独立测试输入和断言
async def test_output_release_disable_does_not_query_or_serialize(monkeypatch):
    # 为 output_release_disable_does_not_query_or_serialize 准备 session 场景数据
    session = Mock()
    # 为 output_release_disable_does_not_query_or_serialize 准备 session.scalar 场景数据
    session.scalar = AsyncMock(side_effect=AssertionError("output policy query"))
    # 为 output_release_disable_does_not_query_or_serialize 准备 session.execute 场景数据
    session.execute = AsyncMock(side_effect=AssertionError("output detector query"))
    # 为 output_release_disable_does_not_query_or_serialize 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "_serialized", Mock(side_effect=AssertionError("output serialization")))
    # 为 output_release_disable_does_not_query_or_serialize 准备 handoff 场景数据
    handoff = AsyncMock(return_value=True)
    # 为 output_release_disable_does_not_query_or_serialize 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety.content_integrity, "enqueue_event", handoff)
    # 为 output_release_disable_does_not_query_or_serialize 准备 context 场景数据
    context = dict(user_id=9, access_key_id=11, request_id="r", protocol="openai_chat", model="test")
    # 核对 safety.stream_output_validation_enabled、session、context 满足 output_release_disable_does_not_query_or_serialize …
    assert not await safety.stream_output_validation_enabled(session, enterprise_id=7, audit_context=context)
    # 为 output_release_disable_does_not_query_or_serialize 准备 event 场景数据
    event = handoff.await_args.args[0]
    # 核对 event.metadata_json 满足 output_release_disable_does_not_query_or_serialize 的预期契约
    assert event.metadata_json["coverage"]["reason"] == "output_validation_deferred"
    # 核对 event.content_hash 满足 output_release_disable_does_not_query_or_serialize 的预期契约
    assert event.content_hash is None
    # 核对 output_release_disable_does_not_query_or_serialize 的调用或失败契约，防止仅返回成功而漏验副作用
    session.scalar.assert_not_awaited()
    # 核对 output_release_disable_does_not_query_or_serialize 的调用或失败契约，防止仅返回成功而漏验副作用
    session.execute.assert_not_awaited()


async def test_independent_sessions_see_publish_and_revoke_without_negative_cache(tmp_path):
    """SQLite proves query/commit wiring; MySQL isolation is a separate integration gate."""
    # 为 independent_sessions_see_publish_and_revoke_without_negative_cache 准备 engine 场景数据
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'capabilities.db'}")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as conn:
            # 逐轮处理 ContentSafetyPolicy、MaskingRule、ContentDetectionRule，使 test_independent_sessions_see_publish_and_rev…
            for model in (ContentSafetyPolicy, MaskingRule, ContentDetectionRule):
                # 等待 conn.run_sync 完成 test_independent_sessions_see_publish_and_revoke_without_negative_cache 此阶段的边界操作
                await conn.run_sync(model.__table__.create)
        # Distinct sessions stand in for independent gateways; each request starts
        # after the prior management commit, never reuses its transaction/cache.
        async with AsyncSession(engine) as first_gateway:
            # 核对 Await.action、evaluate、first_gateway 满足 independent_sessions_see_publish_and_revoke_without_negative_ca…
            assert (await evaluate(first_gateway, "secret")).action == "allow"
        # 将数据库操作限定在 AsyncSession(engine) 的生命周期内，由上下文完成退出处理
        async with AsyncSession(engine) as management:
            # 通过 management.add 维护 test_independent_sessions_see_publish_and_revoke_without_negative_cache 的阶段集合，使后续成员处…
            management.add(ContentSafetyPolicy(enterprise_id=7, enabled=True, active_version=1))
            # 通过 management.add 维护 test_independent_sessions_see_publish_and_revoke_without_negative_cache 的阶段集合，使后续成员处…
            management.add(ContentDetectionRule(
                enterprise_id=7, name="block secret", rule_type="keyword", pattern="secret",
                scope="input", action="block", enabled=True,
            ))
            # 调用 management.commit 执行其约定操作
            await management.commit()
        # 逐轮处理 range，使 test_independent_sessions_see_publish_and_revoke_without_negative_cache 按声明的范围推进
        for _ in range(2):
            # 将数据库操作限定在 AsyncSession(engine) 的生命周期内，由上下文完成退出处理
            async with AsyncSession(engine) as gateway:
                # 保留 result 的实际执行结果，供 independent_sessions_see_publish_and_revoke_without_negative_cache 核对行为
                result = await evaluate(gateway, "secret")
                # 核对 result.action、result.coverage 满足 independent_sessions_see_publish_and_revoke_without_negative_cach…
                assert result.action == "block" and result.coverage["policy_version"] == 1
        # 将数据库操作限定在 AsyncSession(engine) 的生命周期内，由上下文完成退出处理
        async with AsyncSession(engine) as management:
            # 为 independent_sessions_see_publish_and_revoke_without_negative_cache 准备 active 场景数据
            active = await safety._content_policy(management, 7)
            # 为 independent_sessions_see_publish_and_revoke_without_negative_cache 准备 active.enabled 场景数据
            active.enabled = False
            # 为 independent_sessions_see_publish_and_revoke_without_negative_cache 准备 active.active_version 场景数据
            active.active_version = 2
            # 调用 management.commit 执行其约定操作
            await management.commit()
        # 将数据库操作限定在 AsyncSession(engine) 的生命周期内，由上下文完成退出处理
        async with AsyncSession(engine) as gateway:
            # 保留 result 的实际执行结果，供 independent_sessions_see_publish_and_revoke_without_negative_cache 核对行为
            result = await evaluate(gateway, "secret")
            # 核对 result.action、result.coverage 满足 independent_sessions_see_publish_and_revoke_without_negative_cache 的预…
            assert result.action == "allow" and result.coverage["policy_version"] == 2
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_independent_sessions_see_publish_and_revoke_without_negative_cache 结束后继续占用该资源
        await engine.dispose()
