"""Cloud evidence avoids redundant text decoding while retaining exact failure evidence."""

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_provider_response_decoding 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations.content_safety_evidence，避免在本模块复制其规则
from app.domains.integrations.content_safety_evidence import DetectionEvidence

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Session

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import cloud_config, cloud_transport


class TrackedResponse(httpx.Response):
    """Count decoded-text accesses without replacing HTTPX's real JSON parser or errors."""

    # 为 content_provider_response_decoding 准备 text_reads 场景数据
    text_reads = 0

    # 定义函数 text，接收 self
    @property
    def text(self) -> str:
        # Only the unnecessary body decoding is observed, not the correctness of the provider decision.
        self.text_reads += 1
        # 将 super(…).text、super 交还调用方，作为 text 的处理结果
        return super().text


@pytest.mark.parametrize(
    "status,body,decision,reads",
    [
        (200, b'{"decision":"allow"}', "allow", 0),
        (200, b'{"decision":"mask"}', "error", 0),
        (200, b"null", "error", 1),
        (200, b"not json", "error", 1),
        (503, b"upstream failed", "error", 1),
    ],
)
async def test_json_success_and_error_text_have_one_evidence_representation(monkeypatch, status, body, decision, reads):
    """Successful objects stay JSON; invalid JSON/HTTP failure retain original text and block semantics."""
    # 保留 response 的实际执行结果，供 json_success_and_error_text_have_one_evidence_representation 核对行为
    response = TrackedResponse(status, content=body)
    # 调用 cloud_transport 完成 test_json_success_and_error_text_have_one_evidence_representation 此阶段的边界操作
    cloud_transport(monkeypatch, lambda _request: response)
    # 为 json_success_and_error_text_have_one_evidence_representation 准备 evidence 场景数据
    evidence = DetectionEvidence()
    # 保留 result 的实际执行结果，供 json_success_and_error_text_have_one_evidence_representation 核对行为
    result = await safety._provider_decision(
        Session(),
        config=cloud_config(),
        policy=policy(cloud_failure_mode="block"),
        enterprise_id=7,
        stage="input",
        text="synthetic",
        model="synthetic",
        protocol="openai_chat",
        evidence=evidence,
    )
    # 核对 decision、response.text_reads、reads、result 满足 json_success_and_error_text_have_one_evidence_representation 的预期契约
    assert result["decision"] == decision and response.text_reads == reads
    # 核对 status、len、evidence.attempts 满足 json_success_and_error_text_have_one_evidence_representation 的预期契约
    assert len(evidence.attempts) == 1 and evidence.attempts[0]["http_status"] == status
    # 为 json_success_and_error_text_have_one_evidence_representation 准备 snapshot 场景数据
    snapshot = evidence.attempts[0]["response"]
    # 核对 snapshot、reads、body.decode 满足 json_success_and_error_text_have_one_evidence_representation 的预期契约
    assert snapshot["data"] == ({"decision": "mask" if b"mask" in body else "allow"} if reads == 0 else body.decode())
    # 依据 decision 区分处理路径，保证 test_json_success_and_error_text_have_one_evidence_representation 只执行适用分支
    if decision == "error":
        # 核对 result 满足 json_success_and_error_text_have_one_evidence_representation 的预期契约
        assert result["failure_mode"] == "block"
