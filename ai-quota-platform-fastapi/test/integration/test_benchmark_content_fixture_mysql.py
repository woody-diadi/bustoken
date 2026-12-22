"""Actual MySQL policy publication + verified loopback HTTPS + durable content consumer."""

# 装配 nullcontext 依赖，使 test_benchmark_content_fixture_mysql 使用标准接口完成其职责
from contextlib import nullcontext

# 装配 pytest 依赖，使 test_benchmark_content_fixture_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity, content_safety, request_audit

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.utils.content_safety_client，避免在本模块复制其规则
from app.utils.content_safety_client import content_safety_http_lifespan

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_release_schema

# 复用真实实现 tools.benchmark_gateway_content_fixture，避免在本模块复制其规则
from tools.benchmark_gateway_content_fixture import (
    POLICY_VERSION,
    RULE_COUNT,
    Detector,
    detector_environment,
    setup_content,
)


# 为 benchmark_content_fixture_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


# 验证 shared_content_fixture_real_mysql_and_tls 场景，使用独立测试输入和断言
@pytest.mark.parametrize("mode", ["local", "external"])
async def test_shared_content_fixture_real_mysql_and_tls(mode, monkeypatch, tmp_path):
    # 把资源使用限定在 temporary_release_schema() 内，退出时交还上下文管理器收尾
    with temporary_release_schema() as schema:
        # 为 shared_content_fixture_real_mysql_and_tls 准备 engine 场景数据
        engine = _engine(schema)
        # 为 shared_content_fixture_real_mysql_and_tls 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 为 shared_content_fixture_real_mysql_and_tls 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(request_audit, "async_session", sessions)
        # 为 shared_content_fixture_real_mysql_and_tls 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(request_audit, "request_audit_session", sessions)
        # 为 shared_content_fixture_real_mysql_and_tls 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(request_audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
        # 为 shared_content_fixture_real_mysql_and_tls 准备 context 场景数据
        context = Detector(tmp_path, delay_ms=1) if mode == "external" else nullcontext()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 通过 db.add 维护 test_shared_content_fixture_real_mysql_and_tls 的阶段集合，使后续成员处理基于最新状态
                db.add(Enterprise(id=777, name="Controlled content fixture", code="controlled-content"))
            # 把资源使用限定在 context, detector_environment(detector) if detector else n… 内，退出时交还上下文管理器收尾
            with context as detector, (detector_environment(detector) if detector else nullcontext()):
                # 等待 setup_content 完成 test_shared_content_fixture_real_mysql_and_tls 此阶段的边界操作
                await setup_content(sessions, mode=mode, endpoint=detector.endpoint if detector else None, enterprise_id=777)
                # 将数据库操作限定在 content_safety_http_lifespan(), sessions() 的生命周期内，由上下文完成退出处理
                async with content_safety_http_lifespan(), sessions() as db:
                    # 保留 output 的实际执行结果，供 shared_content_fixture_real_mysql_and_tls 核对行为
                    output = await content_safety.validate_content(db, enterprise_id=777, user_id=9, access_key_id=11,
                        request_id="controlled-content", protocol="openai_chat", model="test", stage="input",
                        value={"messages": [{"role": "user", "content": "controlled benchmark"}]})
                    # 核对 output 满足 shared_content_fixture_real_mysql_and_tls 的预期契约
                    assert output["messages"][0]["content"] == "controlled redacted"
                    # 回滚事务，撤销尚未提交的数据库变更
                    await db.rollback()
                # 等待 request_audit.run_request_audit_pass 完成 test_shared_content_fixture_real_mysql_and_tls 此阶段的边界操作
                await request_audit.run_request_audit_pass()
                # 等待 request_audit.run_request_audit_pass 完成 test_shared_content_fixture_real_mysql_and_tls 此阶段的边界操作
                await request_audit.run_request_audit_pass()
                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as db:
                    # 为 shared_content_fixture_real_mysql_and_tls 准备 event 场景数据
                    event = (await db.scalars(select(ContentValidationEvent).where(
                        ContentValidationEvent.enterprise_id == 777))).one()
                    # 核对 event.action、event.error_code 满足 shared_content_fixture_real_mysql_and_tls 的预期契约
                    assert event.action == "mask" and event.error_code is None
                    # 核对 content_integrity.record_status、event 满足 shared_content_fixture_real_mysql_and_tls 的预期契约
                    assert content_integrity.record_status(event)["status"] == "record_valid"
                    # 为 shared_content_fixture_real_mysql_and_tls 准备 coverage 场景数据
                    coverage = event.metadata_json["coverage"]
                    # 核对 POLICY_VERSION、coverage 满足 shared_content_fixture_real_mysql_and_tls 的预期契约
                    assert coverage["policy_version"] == POLICY_VERSION
                    # 按此处筛选与映射规则准备 sources，限定后续处理的数据范围
                    sources = {item["source"]: item for item in coverage["detectors"]}
                    # 核对 RULE_COUNT、sources 满足 shared_content_fixture_real_mysql_and_tls 的预期契约
                    assert sources["regex"]["rules_checked"] == RULE_COUNT
                    # 核对 sources 满足 shared_content_fixture_real_mysql_and_tls 的预期契约
                    assert sources["mask"]["replacements"] == 1
                    # 依据 detector 区分处理路径，保证 test_shared_content_fixture_real_mysql_and_tls 只执行适用分支
                    if detector:
                        # 核对 sources 满足 shared_content_fixture_real_mysql_and_tls 的预期契约
                        assert sources["cloud"]["status"] == "passed"
                        # 核对 detector.counts 满足 shared_content_fixture_real_mysql_and_tls 的预期契约
                        assert detector.counts["requests"] == 1 and detector.counts["unmasked_requests"] == 0
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_shared_content_fixture_real_mysql_and_tls 结束后继续占用该资源
            await engine.dispose()
