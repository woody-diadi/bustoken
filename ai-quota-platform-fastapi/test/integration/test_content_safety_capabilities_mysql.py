"""Committed content capabilities become visible to every gateway's next RR admission."""

# 装配 Iterator 依赖，使 test_content_safety_capabilities_mysql 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 pytest 依赖，使 test_content_safety_capabilities_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.integrations.content_safety，避免在本模块复制其规则
from app.domains.integrations.content_safety import _content_policy, evaluate_content

# 复用真实实现 app.domains.platform.models.content_detection_rule，避免在本模块复制其规则
from app.domains.platform.models.content_detection_rule import ContentDetectionRule

# 复用真实实现 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import ContentSafetyPolicy

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.masking_rule，避免在本模块复制其规则
from app.domains.platform.models.masking_rule import MaskingRule

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_release_schema


# 为 content_safety_capabilities_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


# 定义函数 capabilities_schema，封装此处处理步骤
@pytest.fixture(scope="module")
def capabilities_schema() -> Iterator[str]:
    # 把资源使用限定在 temporary_release_schema() 内，退出时交还上下文管理器收尾
    with temporary_release_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


# 定义异步函数 inspect，接收 db
async def inspect(db):
    # 将 evaluate_content、db 交还调用方，作为 inspect 的处理结果
    return await evaluate_content(
        db, enterprise_id=777, protocol="openai_chat", model="test", stage="input",
        value={"messages": [{"role": "user", "content": "secret"}]},
    )


# 验证 publish_commit_fences_new_admissions_on_independent_pools 场景，使用独立测试输入和断言
async def test_publish_commit_fences_new_admissions_on_independent_pools(capabilities_schema):
    # 为 publish_commit_fences_new_admissions_on_independent_pools 准备 engines 场景数据
    engines = [_engine(capabilities_schema), _engine(capabilities_schema)]
    # 按此处筛选与映射规则准备 factories，限定后续处理的数据范围
    factories = [async_sessionmaker(engine, expire_on_commit=False) for engine in engines]
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 factories[0].begin() 的生命周期内，由上下文完成退出处理
        async with factories[0].begin() as management:
            # 通过 management.add 维护 test_publish_commit_fences_new_admissions_on_independent_pools 的阶段集合，使后续成员处理基于最新状态
            management.add(Enterprise(id=777, name="Content capability fixture", code="p2-capabilities"))
        # The first request sees no policy and independently checks for masking.
        async with factories[0]() as inflight:
            # 核对 inflight.scalar、text 满足 publish_commit_fences_new_admissions_on_independent_pools 的预期契约
            assert await inflight.scalar(text("SELECT @@transaction_isolation")) == "REPEATABLE-READ"
            # 核对 Await.content_hash、inspect、inflight 满足 publish_commit_fences_new_admissions_on_independent_pools 的预期契约
            assert (await inspect(inflight)).content_hash is None
            # 将数据库操作限定在 factories[1].begin() 的生命周期内，由上下文完成退出处理
            async with factories[1].begin() as management:
                # 通过 management.add 维护 test_publish_commit_fences_new_admissions_on_independent_pools 的阶段集合，使后续成员处理基于最新…
                management.add(ContentSafetyPolicy(enterprise_id=777, enabled=True, active_version=1))
                # 通过 management.add 维护 test_publish_commit_fences_new_admissions_on_independent_pools 的阶段集合，使后续成员处理基于最新…
                management.add(ContentDetectionRule(
                    enterprise_id=777, name="block secret", rule_type="keyword", pattern="secret",
                    scope="input", action="block", enabled=True,
                ))
            # An already-started request owns its old consistent snapshot. This
            # is the documented boundary, not a TTL or invalidation race.
            assert (await inspect(inflight)).action == "allow"
        # 逐轮处理 factories，使 test_publish_commit_fences_new_admissions_on_independent_pools 按声明的范围推进
        for factory in factories:
            # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
            async with factory() as fresh_request:
                # 保留 result 的实际执行结果，供 publish_commit_fences_new_admissions_on_independent_pools 核对行为
                result = await inspect(fresh_request)
                # 核对 result.action、result.coverage 满足 publish_commit_fences_new_admissions_on_independent_pools 的预期契约
                assert result.action == "block" and result.coverage["policy_version"] == 1
        # 将数据库操作限定在 factories[1].begin() 的生命周期内，由上下文完成退出处理
        async with factories[1].begin() as management:
            # Use the tenant predicate because production seed IDs are unrelated.
            policy = await _content_policy(management, 777)
            # 为 publish_commit_fences_new_admissions_on_independent_pools 准备 policy.enabled 场景数据
            policy.enabled = False
            # 为 publish_commit_fences_new_admissions_on_independent_pools 准备 policy.active_version 场景数据
            policy.active_version = 2
            # 通过 management.add 维护 test_publish_commit_fences_new_admissions_on_independent_pools 的阶段集合，使后续成员处理基于最新状态
            management.add(MaskingRule(
                enterprise_id=777, name="mask independently", rule_type="keyword", pattern="secret",
                replacement="[redacted]", is_active=True,
            ))
        # 逐轮处理 factories，使 test_publish_commit_fences_new_admissions_on_independent_pools 按声明的范围推进
        for factory in factories:
            # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
            async with factory() as fresh_request:
                # 保留 result 的实际执行结果，供 publish_commit_fences_new_admissions_on_independent_pools 核对行为
                result = await inspect(fresh_request)
                # 核对 result.action 满足 publish_commit_fences_new_admissions_on_independent_pools 的预期契约
                assert result.action == "mask"
                # 核对 result.output 满足 publish_commit_fences_new_admissions_on_independent_pools 的预期契约
                assert result.output["messages"][0]["content"] == "[redacted]"
                # 核对 result.coverage 满足 publish_commit_fences_new_admissions_on_independent_pools 的预期契约
                assert result.coverage["policy_version"] == 2
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 逐轮处理 engines，使 test_publish_commit_fences_new_admissions_on_independent_pools 按声明的范围推进
        for engine in engines:
            # 完成 engine.dispose 的资源收尾，避免 test_publish_commit_fences_new_admissions_on_independent_pools 结束后继续占用该资源
            await engine.dispose()
