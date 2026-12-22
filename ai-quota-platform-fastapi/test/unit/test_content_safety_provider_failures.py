"""BUG-20：服务独立失败、组合策略与最终审计结果的真实检测链路回归。"""

# 模块说明：实现 test_content_safety_provider_failures 的职责、边界和可观察行为。

# 装配 json 依赖，使 test_content_safety_provider_failures 使用标准接口完成其职责
import json

# 装配 time 依赖，使 test_content_safety_provider_failures 使用标准接口完成其职责
import time

# 装配 AsyncMock 依赖，使 test_content_safety_provider_failures 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_provider_failures 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations.content_safety_coverage，避免在本模块复制其规则
from app.domains.integrations.content_safety_coverage import DetectionCoverage, public_coverage

# 复用真实实现 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import LocalInferenceError
from test.support.content_events import collect_content_event

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import PRIVATE_CONTENT, query_events

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import event_db as event_db

# 复用真实实现 test.unit.test_content_safety_local_preview，避免在本模块复制其规则
from test.unit.test_content_safety_local_preview import preview, snapshot

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import (
    cloud_config,
    cloud_transport,
    local_adapter,
    run_validation,
    writer,
)


# 业务意图：真实云 HTTP 与本地适配器覆盖两种组合、不同失败策略及提前拒绝。
@pytest.mark.parametrize("strategy", ["or", "and"])
@pytest.mark.parametrize("cloud_mode", ["continue", "block"])
@pytest.mark.parametrize("local_mode", ["continue", "block"])
@pytest.mark.parametrize("cloud_result", ["allow", "block", "error"])
@pytest.mark.parametrize("local_result", ["allow", "block", "error"])
async def test_cloud_and_local_use_independent_failure_modes(
    monkeypatch: pytest.MonkeyPatch,
    strategy: str,
    cloud_mode: str,
    local_mode: str,
    cloud_result: str,
    local_result: str,
) -> None:
    """真实云 HTTP 与本地适配器覆盖两种组合、不同失败策略及提前拒绝。"""

    # 业务意图：模拟单次云端结果，外部网络不参与测试。
    def response(request: httpx.Request) -> httpx.Response:
        """模拟单次云端结果，外部网络不参与测试。"""
        # 根据 cloud_result == 'error' 选择对应业务分支。
        if cloud_result == "error":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": cloud_result})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(
        monkeypatch,
        {"response": json.dumps({"decision": local_result})},
        failure=LocalInferenceError("LOCAL_ENDPOINT_TIMEOUT", "synthetic timeout", status_code=504)
        if local_result == "error"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None,
    )
    # 调用 AsyncMock 获取 local，供后续业务分支继续处理。
    local = AsyncMock(wraps=safety._local_provider_decision)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(local=True)
    # 准备 session.scalar_value.cloud_combine_strategy，作为当前流程的中间状态或输出数据。
    session.scalar_value.cloud_combine_strategy = strategy
    # 准备 session.scalar_value.cloud_failure_mode，作为当前流程的中间状态或输出数据。
    session.scalar_value.cloud_failure_mode = cloud_mode
    # 准备 session.scalar_value.llm_failure_mode，作为当前流程的中间状态或输出数据。
    session.scalar_value.llm_failure_mode = local_mode
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session)

    # 明确列出成功组合，失败继续不充当 allow，也不清除 block。
    immediate = (cloud_result == "error" and cloud_mode == "block") or (cloud_result == "block" and strategy == "or")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert local.await_count == (0 if immediate else 1)
    # 准备 rejected，作为当前流程的中间状态或输出数据。
    rejected = immediate or (local_result == "error" and local_mode == "block")
    # 根据 not immediate 选择对应业务分支。
    if not immediate:
        # 根据 strategy == 'or' 选择对应业务分支。
        if strategy == "or":
            # 准备 rejected，作为当前流程的中间状态或输出数据。
            rejected |= cloud_result == "block" or local_result == "block"
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 rejected，作为当前流程的中间状态或输出数据。
            rejected |= (cloud_result, local_result) in {
                ("block", "block"),
                ("block", "error"),
                ("error", "block"),
            }
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.decision == ("rejected" if rejected else "allowed")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (event.action == "block") == rejected
    # 准备 has_error，作为当前流程的中间状态或输出数据。
    has_error = cloud_result == "error" or (not immediate and local_result == "error")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.error_code == ("content_provider_unavailable" if has_error else None)
    # 调用 public_coverage 获取 coverage，供后续业务分支继续处理。
    coverage = public_coverage(event.metadata_json)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert coverage["failure_disposition"] == (event.decision if has_error else None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (coverage["status"] == "error") == has_error
    # 根据 immediate 选择对应业务分支。
    if immediate:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert event.llm_response_json is None
        # 保证内部不变量成立，避免无效状态继续传播。
        assert coverage["detectors"][-1]["reason"] == "blocked"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len(event.llm_response_json["attempts"]) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(event.provider_response_json["attempts"]) == 1


# 业务意图：真实逐服务调用验证次序、保留的命中、每次证据、全失败放行和非法 mask 强制拒绝。
@pytest.mark.parametrize(
    "strategy,mode,results,expected_action,called",
    [
        ("or", "continue", ["block", "error", "allow"], "block", 1),
        ("or", "continue", ["error", "block", "allow"], "block", 2),
        ("or", "continue", ["error", "allow", "block"], "block", 3),
        ("or", "block", ["allow", "error", "block"], "block", 2),
        ("and", "continue", ["block", "error", "block"], "block", 3),
        ("and", "continue", ["block", "error", "allow"], "log", 3),
        ("and", "continue", ["allow", "error", "block"], "log", 3),
        ("and", "block", ["allow", "error", "allow"], "block", 2),
        ("and", "block", ["allow", "allow", "error"], "block", 3),
        ("or", "continue", ["error", "error", "error"], "log", 3),
        ("and", "continue", ["error", "error", "error"], "log", 3),
        ("and", "continue", ["allow", "mask", "allow"], "block", 2),
        ("or", "continue", ["error", "mask", "allow"], "block", 2),
    ],
)
async def test_cloud_failures_preserve_decisions_and_continue_only_when_allowed(
    monkeypatch: pytest.MonkeyPatch,
    strategy: str,
    mode: str,
    results: list[str],
    expected_action: str,
    called: int,
) -> None:
    """真实逐服务调用验证次序、保留的命中、每次证据、全失败放行和非法 mask 强制拒绝。"""
    # 准备 requests，作为当前流程的中间状态或输出数据。
    requests: list[int] = []

    # 业务意图：按实际服务地址决定响应，记录是否越过停止条件。
    def response(request: httpx.Request) -> httpx.Response:
        """按实际服务地址决定响应，记录是否越过停止条件。"""
        # 调用 int 获取 identifier，供后续业务分支继续处理。
        identifier = int(request.url.path[1:])
        # 调用 append 完成当前阶段的外部交互或状态处理。
        requests.append(identifier)
        # 准备 result，作为当前流程的中间状态或输出数据。
        result = results[identifier - 7]
        # 根据 result == 'error' 选择对应业务分支。
        if result == "error":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": result})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(configs=[cloud_config(i) for i in range(7, 10)], failure_mode=mode)
    # 准备 session.scalar_value.cloud_combine_strategy，作为当前流程的中间状态或输出数据。
    session.scalar_value.cloud_combine_strategy = strategy
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session)
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == expected_action
    # 保证内部不变量成立，避免无效状态继续传播。
    assert requests == list(range(7, 7 + called))
    # 准备 attempts，作为当前流程的中间状态或输出数据。
    attempts = event.provider_response_json["attempts"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item["provider_id"] for item in attempts] == requests
    # 遍历 zip(requests, results, attempts, strict=False)，逐项执行当前集合的处理逻辑。
    for identifier, result, attempt in zip(requests, results, attempts, strict=False):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert attempt["status"] == ("error" if result in {"error", "mask"} else "success")
        # 根据 result == 'block' 选择对应业务分支。
        if result == "block":
            # 保证内部不变量成立，避免无效状态继续传播。
            assert f"provider:{identifier}" in event.matched_paths
    # 调用 public_coverage 获取 coverage，供后续业务分支继续处理。
    coverage = public_coverage(event.metadata_json)
    # 根据 any((result in {'error', 'mask'} for result in results[:called])) 选择对应业务分支。
    if any(result in {"error", "mask"} for result in results[:called]):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert event.event_type == "content_validation_error"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert coverage["failure_disposition"] == event.decision
    # 根据 'mask' in results[:called] 选择对应业务分支。
    if "mask" in results[:called]:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert event.error_code == "CONTENT_PROVIDER_MASK_UNSUPPORTED"
    # 根据 all((result == 'error' for result in results)) 选择对应业务分支。
    if all(result == "error" for result in results):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert event.decision == "allowed" and coverage["status"] == "error"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert event.matched_paths == ["provider:error"]


# 业务意图：云端查询失败的 continue 与云端关闭都不妨碍本地模型按自身策略检测。
@pytest.mark.parametrize("cloud_enabled", [False, True])
async def test_cloud_configuration_failure_does_not_skip_local_detection(
    monkeypatch: pytest.MonkeyPatch,
    cloud_enabled: bool,
) -> None:
    """云端查询失败的 continue 与云端关闭都不妨碍本地模型按自身策略检测。"""
    # 调用 AsyncMock 获取 cloud，供后续业务分支继续处理。
    cloud = AsyncMock(side_effect=RuntimeError("synthetic configuration failure"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, {"response": json.dumps({"decision": "block"})})
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(cloud=cloud_enabled, local=True, failure_mode="continue")
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session)
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cloud.await_count == int(cloud_enabled)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == "block"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.llm_response_json["attempts"][0]["status"] == "success"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.error_code == ("content_provider_unavailable" if cloud_enabled else None)


# 业务意图：公开审计摘要只接收受控枚举，不输出任意 JSON 或正文。
@pytest.mark.parametrize("value", ["secret text", {"allowed": True}, ["allowed"], "allowed", "rejected"])
def test_public_failure_disposition_is_a_controlled_enum(value: object) -> None:
    """公开审计摘要只接收受控枚举，不输出任意 JSON 或正文。"""
    # 准备 raw，作为当前流程的中间状态或输出数据。
    raw = {"version": 1, "status": "error", "failure_disposition": value}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert public_coverage({"coverage": raw})["failure_disposition"] == (
        value if value in ("allowed", "rejected") else None
    )


# 业务意图：服务失败提示仅根据实际服务证据生成，不从提前结束的规则摘要推断。
def test_provider_failure_disposition_requires_an_actual_service_failure() -> None:
    """服务失败提示仅根据实际服务证据生成，不从提前结束的规则摘要推断。"""
    # 调用 DetectionCoverage 获取 coverage，供后续业务分支继续处理。
    coverage = DetectionCoverage(writer().scalar_value, "input")
    # 调用 rule 完成当前阶段的外部交互或状态处理。
    coverage.rule("regex", time.perf_counter(), failed=True)
    # 调用 snapshot 获取 result，供后续业务分支继续处理。
    result = coverage.snapshot(blocked=True)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["status"] == "error" and result["failure_disposition"] is None


# 业务意图：两类预览和两个版本经过真实服务错误处理，公开结果与失败策略一致。
@pytest.mark.parametrize("endpoint", ["text", "files"])
@pytest.mark.parametrize("version", ["active", "draft"])
@pytest.mark.parametrize("strategy", ["or", "and"])
@pytest.mark.parametrize("local_mode", ["continue", "block"])
async def test_preview_exposes_failure_disposition_from_actual_detection(
    monkeypatch: pytest.MonkeyPatch,
    endpoint: str,
    version: str,
    strategy: str,
    local_mode: str,
) -> None:
    """两类预览和两个版本经过真实服务错误处理，公开结果与失败策略一致。"""

    # 业务意图：云服务失败继续，本地失败使用独立策略。
    def response(request: httpx.Request) -> httpx.Response:
        """云服务失败继续，本地失败使用独立策略。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, {}, status=503)
    # 准备 versions，作为当前流程的中间状态或输出数据。
    versions = [
        snapshot(
            name,
            cloud=True,
            cloud_failure_mode="continue",
            llm_failure_mode=local_mode,
            cloud_combine_strategy=strategy,
        )
        for name in ("active", "draft")
    ]
    # 遍历 versions，逐项执行当前集合的处理逻辑。
    for value in versions:
        # 准备 value['providers'][0]['public_config']['endpoint']，作为当前流程的中间状态或输出数据。
        value["providers"][0]["public_config"]["endpoint"] = "https://safety.example.test/7"
    # 调用 preview 获取 result，供后续业务分支继续处理。
    result = await preview(monkeypatch, endpoint, version, *versions)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status_code == 200
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = result.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["decision"] == ("rejected" if local_mode == "block" else "allowed")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["coverage"]["status"] == "error"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["coverage"]["failure_disposition"] == data["decision"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item["source"] for item in data["coverage"]["detectors"] if item["status"] == "error"] == [
        "cloud",
        "local_llm",
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["error_code"] == "content_provider_unavailable"


# 业务意图：实际评估、完整性 writer、SQLite 持久化、ASGI 查询贯通异常后的最终处置。
@pytest.mark.parametrize("mode", ["continue", "block"])
async def test_failure_disposition_survives_database_and_public_event_query(
    event_db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """实际评估、完整性 writer、SQLite 持久化、ASGI 查询贯通异常后的最终处置。"""

    # 业务意图：任意异常正文只能留在受控错误处理边界内。
    def response(request: httpx.Request) -> httpx.Response:
        """任意异常正文只能留在受控错误处理边界内。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise httpx.ReadTimeout(PRIVATE_CONTENT, request=request)

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 调用 evaluate_content 获取 result，供后续业务分支继续处理。
    result = await safety.evaluate_content(
        writer(failure_mode=mode),
        enterprise_id=7,
        protocol="openai_chat",
        model="synthetic-model",
        stage="input",
        value=PRIVATE_CONTENT,
    )
    # 调用 _write_content_event 完成当前阶段的外部交互或状态处理。
    await collect_content_event(
        event_db, safety._write_content_event,
        result=result,
        enterprise_id=7,
        user_id=9,
        access_key_id=11,
        request_id="failure-request",
        protocol="openai_chat",
        model="synthetic-model",
        stage="input",
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    event_db.expunge_all()
    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(event_db, admin=False, params={})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = response.json()["data"]["items"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["decision"] == ("rejected" if mode == "block" else "allowed")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["coverage"]["failure_disposition"] == item["decision"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["coverage"]["status"] == "error"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in response.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "provider_response_json" not in item and "error_message" not in item
