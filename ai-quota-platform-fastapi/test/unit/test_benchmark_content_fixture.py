"""Real SQL content rules, real verified HTTPS detector and durable audit consumption."""

# ruff: noqa: F811
from contextlib import nullcontext

# 装配 json 依赖，使 test_benchmark_content_fixture 使用标准接口完成其职责
import json

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_benchmark_content_fixture 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ContentSafetyProviderConfig

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety, request_audit

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用真实实现 app.domains.platform.models.content_detection_rule，避免在本模块复制其规则
from app.domains.platform.models.content_detection_rule import ContentDetectionRule

# 复用真实实现 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import ContentSafetyPolicy

# 复用真实实现 app.domains.platform.models.masking_rule，避免在本模块复制其规则
from app.domains.platform.models.masking_rule import MaskingRule

# 复用真实实现 app.utils.content_safety_client，避免在本模块复制其规则
from app.utils.content_safety_client import content_safety_http_lifespan

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import audit_db, rows  # noqa: F401

# 复用真实实现 tools.benchmark_gateway_content_fixture，避免在本模块复制其规则
from tools.benchmark_gateway_content_fixture import (
    POLICY_VERSION,
    RULE_COUNT,
    Detector,
    configuration,
    detector_environment,
    setup_content,
)


# 定义异步函数 content_db，接收 audit_db
@pytest.fixture
async def content_db(audit_db):
    # 将数据库操作限定在 audit_db.begin() 的生命周期内，由上下文完成退出处理
    async with audit_db.begin() as db:
        # 逐轮处理 ContentSafetyPolicy、ContentDetectionRule、MaskingRule、ContentS…，使 content_db 按声明的范围推进
        for model in (ContentSafetyPolicy, ContentDetectionRule, MaskingRule,
                      ContentSafetyProviderConfig, ContentEventChainHead):
            # 等待 db.run_sync 完成 content_db 此阶段的边界操作
            await db.run_sync(lambda session, model=model: model.__table__.create(session.connection()))
    # 将 audit_db 交还调用方，作为 content_db 的处理结果
    return audit_db


# 验证 content_fixture_masks_before_real_detection_and_consumes_event 场景，使用独立测试输入和断言
@pytest.mark.parametrize("mode,blocked", [("local", False), ("local", True), ("external", False), ("external", True)])
async def test_content_fixture_masks_before_real_detection_and_consumes_event(content_db, tmp_path, mode, blocked):
    # 为 content_fixture_masks_before_real_detection_and_consumes_event 准备 context 场景数据
    context = Detector(tmp_path, decision="block" if blocked else "allow", delay_ms=1) if mode == "external" else nullcontext()
    # 把资源使用限定在 context, detector_environment(detector) if detector else n… 内，退出时交还上下文管理器收尾
    with context as detector, (detector_environment(detector) if detector else nullcontext()):
        # 等待 setup_content 完成 test_content_fixture_masks_before_real_detection_and_consumes_event 此阶段的边界操作
        await setup_content(content_db, mode=mode, endpoint=detector.endpoint if detector else None, enterprise_id=7)
        # 为 content_fixture_masks_before_real_detection_and_consumes_event 准备 raw 场景数据
        raw = "controlled benchmark"
        # 依据 blocked、mode 区分处理路径，保证 test_content_fixture_masks_before_real_detection_and_consumes_event 只执行适用分支
        if mode == "local" and blocked:
            # 推进 raw 的累计状态，让后续判定包含本轮处理结果
            raw += " FORBIDDEN_0"
        # 为 content_fixture_masks_before_real_detection_and_consumes_event 准备 body 场景数据
        body = {"messages": [{"role": "user", "content": raw}]}
        # 把资源使用限定在 content_safety_http_lifespan(), content_db() 内，退出时交还上下文管理器收尾
        async with content_safety_http_lifespan(), content_db() as db:
            # 定义异步函数 validate，封装此处处理步骤
            async def validate():
                # 将 content_safety.validate_content、db、body 交还调用方，作为 validate 的处理结果
                return await content_safety.validate_content(db, enterprise_id=7, user_id=9, access_key_id=11,
                    request_id="fixture-review", protocol="openai_chat", model="test", stage="input", value=body)
            # 依据 blocked 区分处理路径，保证 test_content_fixture_masks_before_real_detection_and_consumes_event 只执行适用分支
            if blocked:
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 content_fixture_masks_before_real_detection_and_consumes_event 通过
                with pytest.raises(content_safety.ContentSafetyRejectedError):
                    # 等待 validate 完成 test_content_fixture_masks_before_real_detection_and_consumes_event 此阶段的边界操作
                    await validate()
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 保留 result 的实际执行结果，供 content_fixture_masks_before_real_detection_and_consumes_event 核对行为
                result = await validate()
                # 核对 result 满足 content_fixture_masks_before_real_detection_and_consumes_event 的预期契约
                assert result["messages"][0]["content"] == "controlled redacted"
            # 回滚事务，撤销尚未提交的数据库变更
            await db.rollback()
        # Source receipt survives the evaluator transaction rollback; the
        # real consumer appends the content chain, not an event-collection mock.
        assert await rows(content_db, ContentValidationEvent) == []
        # 等待 request_audit.run_request_audit_pass 完成 test_content_fixture_masks_before_real_detection_and_consumes_even…
        await request_audit.run_request_audit_pass()
        # 为 content_fixture_masks_before_real_detection_and_consumes_event 准备 (event,) 场景数据
        (event,) = await rows(content_db, ContentValidationEvent)
        # 核对 event.action、blocked 满足 content_fixture_masks_before_real_detection_and_consumes_event 的预期契约
        assert event.action == ("block" if blocked else "mask")
        # 为 content_fixture_masks_before_real_detection_and_consumes_event 准备 coverage 场景数据
        coverage = event.metadata_json["coverage"]
        # 核对 POLICY_VERSION、coverage 满足 content_fixture_masks_before_real_detection_and_consumes_event 的预期契约
        assert coverage["policy_version"] == POLICY_VERSION
        # 按此处筛选与映射规则准备 sources，限定后续处理的数据范围
        sources = {item["source"]: item for item in coverage["detectors"]}
        # 核对 sources 满足 content_fixture_masks_before_real_detection_and_consumes_event 的预期契约
        assert sources["mask"]["replacements"] == 1
        # 核对 RULE_COUNT、sources、blocked、mode 满足 content_fixture_masks_before_real_detection_and_consumes_event 的预期契约
        assert sources["regex"]["rules_checked"] == (1 if mode == "local" and blocked else RULE_COUNT)
        # 依据 detector 区分处理路径，保证 test_content_fixture_masks_before_real_detection_and_consumes_event 只执行适用分支
        if detector:
            # 核对 detector.counts 满足 content_fixture_masks_before_real_detection_and_consumes_event 的预期契约
            assert detector.counts["requests"] == 1 and detector.counts["unmasked_requests"] == 0
            # 核对 event.provider_response_json 满足 content_fixture_masks_before_real_detection_and_consumes_event 的预期契约
            assert event.provider_response_json["attempts"][0]["http_status"] == 200
            # 核对 blocked、event.provider_response_json 满足 content_fixture_masks_before_real_detection_and_consumes_event…
            assert event.provider_response_json["attempts"][0]["result"]["decision"] == ("block" if blocked else "allow")
        # 核对 raw、body 满足 content_fixture_masks_before_real_detection_and_consumes_event 的预期契约
        assert body["messages"][0]["content"] == raw


# 验证 external_tls_failure_policy_records_real_503 场景，使用独立测试输入和断言
async def test_external_tls_failure_policy_records_real_503(content_db, tmp_path):
    # 把资源使用限定在 Detector(tmp_path, status=503, delay_ms=0), detector_environment(detector) 内，退出时交还上下文管理器收尾
    with Detector(tmp_path, status=503, delay_ms=0) as detector, detector_environment(detector):
        # 等待 setup_content 完成 test_external_tls_failure_policy_records_real_503 此阶段的边界操作
        await setup_content(content_db, mode="external", endpoint=detector.endpoint, enterprise_id=7)
        # 把资源使用限定在 content_safety_http_lifespan(), content_db() 内，退出时交还上下文管理器收尾
        async with content_safety_http_lifespan(), content_db() as db:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 external_tls_failure_policy_records_real_503 通过
            with pytest.raises(content_safety.ContentSafetyRejectedError):
                # 等待 content_safety.validate_content 完成 test_external_tls_failure_policy_records_real_503 此阶段的边界操作
                await content_safety.validate_content(db, enterprise_id=7, user_id=9, access_key_id=11,
                    request_id="fixture-error", protocol="openai_chat", model="test", stage="input",
                    value={"messages": [{"role": "user", "content": "benchmark"}]})
        # 等待 request_audit.run_request_audit_pass 完成 test_external_tls_failure_policy_records_real_503 此阶段的边界操作
        await request_audit.run_request_audit_pass()
        # 为 external_tls_failure_policy_records_real_503 准备 (event,) 场景数据
        (event,) = await rows(content_db, ContentValidationEvent)
        # 核对 event.error_code 满足 external_tls_failure_policy_records_real_503 的预期契约
        assert event.error_code == "content_provider_unavailable"
        # 核对 event.provider_response_json 满足 external_tls_failure_policy_records_real_503 的预期契约
        assert event.provider_response_json["attempts"][0]["http_status"] == 503
        # 核对 detector.counts 满足 external_tls_failure_policy_records_real_503 的预期契约
        assert detector.counts["requests"] == 1


# 验证 detector_tls_is_verified_and_not_an_untrusted_http_mock 场景，使用独立测试输入和断言
async def test_detector_tls_is_verified_and_not_an_untrusted_http_mock(tmp_path):
    # 把资源使用限定在 Detector(tmp_path, delay_ms=0) 内，退出时交还上下文管理器收尾
    with Detector(tmp_path, delay_ms=0) as detector:
        # 把资源使用限定在 httpx.AsyncClient(trust_env=False) 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(trust_env=False) as client:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 detector_tls_is_verified_and_not_an_untrusted_http_mock 通过
            with pytest.raises(httpx.ConnectError):
                # 等待 client.post 完成 test_detector_tls_is_verified_and_not_an_untrusted_http_mock 此阶段的边界操作
                await client.post(detector.endpoint, json={"content": "safe"})
        # 核对 detector.counts 满足 detector_tls_is_verified_and_not_an_untrusted_http_mock 的预期契约
        assert detector.counts["requests"] == 0


# 验证 configuration_fingerprint_excludes_ephemeral_tls_port 场景，使用独立测试输入和断言
def test_configuration_fingerprint_excludes_ephemeral_tls_port():
    # 核对 configuration 满足 configuration_fingerprint_excludes_ephemeral_tls_port 的预期契约
    assert configuration("external") == configuration("external")
    # 核对 json.dumps、configuration 满足 configuration_fingerprint_excludes_ephemeral_tls_port 的预期契约
    assert json.dumps(configuration("local"), sort_keys=True) != json.dumps(configuration("external"), sort_keys=True)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 configuration_fingerprint_excludes_ephemeral_tls_port 通过
    with pytest.raises(ValueError):
        # 调用 configuration 完成 test_configuration_fingerprint_excludes_ephemeral_tls_port 此阶段的边界操作
        configuration("vendor")
