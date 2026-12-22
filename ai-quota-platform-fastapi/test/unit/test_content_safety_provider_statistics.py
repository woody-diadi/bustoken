"""BUG-24：真实逐服务执行、事件持久化和统计查询不遗漏或错归失败。"""

# 模块说明：实现 test_content_safety_provider_statistics 的职责、边界和可观察行为。

# 装配 deepcopy 依赖，使 test_content_safety_provider_statistics 使用标准接口完成其职责
from copy import deepcopy

# 装配 UTC, datetime, timedelta 依赖，使 test_content_safety_provider_statistics 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 json 依赖，使 test_content_safety_provider_statistics 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_provider_statistics 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_provider_statistics 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_content_safety_provider_statistics 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_provider_statistics 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations.content_safety_api，避免在本模块复制其规则
from app.domains.integrations.content_safety_api import statistics
from test.support.content_events import collect_content_event

# 复用真实实现 test.unit.test_content_safety_coverage，避免在本模块复制其规则
from test.unit.test_content_safety_coverage import query_statistics

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import PRIVATE_CONTENT, private_event

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import event_db as event_db

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import cloud_config, cloud_transport, local_adapter, writer


# 业务意图：使用实际完整性 writer 保存一次正式输入检测结果。
async def persist(db: AsyncSession, result: safety.ContentSafetyEvaluation) -> None:
    """使用实际完整性 writer 保存一次正式输入检测结果。"""
    # 调用 _write_content_event 完成当前阶段的外部交互或状态处理。
    await collect_content_event(
        db, safety._write_content_event,
        result=result,
        enterprise_id=7,
        user_id=9,
        access_key_id=11,
        request_id="synthetic-provider-statistics",
        protocol="openai_chat",
        model="synthetic-model",
        stage="input",
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()


# 业务意图：失败归属于自身，正常 block 属于成功，短路后未执行的服务不计入分母。
@pytest.mark.parametrize("mode", ["continue", "block"])
@pytest.mark.parametrize(
    "actions", [("error",), ("error", "allow"), ("allow", "error"), ("allow", "allow"), ("block", "error")]
)
async def test_statistics_count_every_actual_cloud_attempt(
    event_db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    actions: tuple[str, ...],
) -> None:
    """失败归属于自身，正常 block 属于成功，短路后未执行的服务不计入分母。"""

    # 业务意图：按服务返回正常决策或合成超时，保留真实 HTTP 处理及执行证据。
    def response(request: httpx.Request) -> httpx.Response:
        """按服务返回正常决策或合成超时，保留真实 HTTP 处理及执行证据。"""
        # 准备 action，作为当前流程的中间状态或输出数据。
        action = actions[int(request.url.path.strip("/")) - 7]
        # 根据 action == 'error' 选择对应业务分支。
        if action == "error":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": action})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 调用 evaluate_content 获取 result，供后续业务分支继续处理。
    result = await safety.evaluate_content(
        writer(configs=[cloud_config(7 + index) for index in range(len(actions))], failure_mode=mode),
        enterprise_id=7,
        protocol="openai_chat",
        model="synthetic-model",
        stage="input",
        value="synthetic input",
    )
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await persist(event_db, result)
    # 调用 query_statistics 获取 response，供后续业务分支继续处理。
    response = await query_statistics(event_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 准备 attempts，作为当前流程的中间状态或输出数据。
    attempts = result.provider_response_json["attempts"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(data["providers"]) == len(attempts)
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = {row["provider_id"]: row for row in data["providers"]}
    # 遍历 attempts，逐项执行当前集合的处理逻辑。
    for attempt in attempts:
        # 准备 row，作为当前流程的中间状态或输出数据。
        row = rows[attempt["provider_id"]]
        # 调用 int 获取 failed，供后续业务分支继续处理。
        failed = int(attempt["status"] == "error")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert row["source"] == "cloud" and row["provider"] == attempt["provider"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert row["requests"] == 1 and row["failures"] == failed and row["failure_rate"] == failed
        # 保证内部不变量成立，避免无效状态继续传播。
        assert row["avg_latency_ms"] == attempt["latency_ms"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["provider_unattributed_failures"] == {"cloud": 0, "local_llm": 0}


# 业务意图：本地模型按资源池与模型聚合，与云服务的相同数字 ID 或错误码不串用。
@pytest.mark.parametrize("cloud_failure,local_failure", [(False, True), (True, False), (True, True), (False, False)])
async def test_cloud_and_local_failures_are_aggregated_separately(
    event_db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    cloud_failure: bool,
    local_failure: bool,
) -> None:
    """本地模型按资源池与模型聚合，与云服务的相同数字 ID 或错误码不串用。"""

    # 业务意图：模拟云服务成功或超时。
    def response(request: httpx.Request) -> httpx.Response:
        """模拟云服务成功或超时。"""
        # 根据 cloud_failure 选择对应业务分支。
        if cloud_failure:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise httpx.ReadTimeout("synthetic cloud timeout", request=request)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": "allow"})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(
        monkeypatch, {"response": json.dumps({"decision": "block"})}, failure=TimeoutError() if local_failure else None
    )
    # 调用 evaluate_content 获取 result，供后续业务分支继续处理。
    result = await safety.evaluate_content(
        writer(local=True, failure_mode="continue"),
        enterprise_id=7,
        protocol="openai_chat",
        model="synthetic-model",
        stage="input",
        value="synthetic input",
    )
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await persist(event_db, result)
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = (await query_statistics(event_db)).json()["data"]
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = {row["source"]: row for row in data["providers"]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(rows) == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rows["cloud"]["failures"] == int(cloud_failure)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rows["local_llm"]["failures"] == int(local_failure)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rows["local_llm"]["account_pool_id"] == 3 and rows["local_llm"]["provider_model_id"] == 4
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rows["local_llm"]["avg_latency_ms"] == result.llm_response_json["attempts"][0]["latency_ms"]


# 业务意图：配置查询或未选择本地模型等失败不算到正常服务，也不能从面板消失。
@pytest.mark.parametrize("source", ["cloud", "local_llm"])
async def test_failures_before_service_identity_are_reported_separately(
    event_db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    source: str,
) -> None:
    """配置查询或未选择本地模型等失败不算到正常服务，也不能从面板消失。"""
    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, lambda request: httpx.Response(200, json={"decision": "allow"}))
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(local=source == "local_llm", failure_mode="continue")
    # 根据 source == 'cloud' 选择对应业务分支。
    if source == "cloud":
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(safety, "_provider_decisions", AsyncMock(side_effect=RuntimeError(PRIVATE_CONTENT)))
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 session.scalar_value.local_account_pool_id，作为当前流程的中间状态或输出数据。
        session.scalar_value.local_account_pool_id = None
        # 准备 session.scalar_value.local_collection_id，作为当前流程的中间状态或输出数据。
        session.scalar_value.local_collection_id = None
    # 调用 evaluate_content 获取 result，供后续业务分支继续处理。
    result = await safety.evaluate_content(
        session,
        enterprise_id=7,
        protocol="openai_chat",
        model="synthetic-model",
        stage="input",
        value="synthetic input",
    )
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await persist(event_db, result)
    # 调用 query_statistics 获取 response，供后续业务分支继续处理。
    response = await query_statistics(event_db)
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["provider_unattributed_failures"][source] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(row["failures"] == 0 for row in data["providers"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in response.text


# 业务意图：构造可控执行证据，顶层服务、错误和总耗时故意与逐服务明细不一致。
def event(identifier: int, cloud: Any, local: Any = None, *, enterprise: int = 7, when: datetime | None = None) -> Any:
    """构造可控执行证据，顶层服务、错误和总耗时故意与逐服务明细不一致。"""
    # 调用 private_event 获取 row，供后续业务分支继续处理。
    row = private_event(identifier, enterprise, "input", "allow")
    # 准备 row.provider，作为当前流程的中间状态或输出数据。
    row.provider = "misleading-event-provider"
    # 准备 row.latency_ms，作为当前流程的中间状态或输出数据。
    row.latency_ms = 9999
    # 准备 row.created_at，作为当前流程的中间状态或输出数据。
    row.created_at = when or datetime.now(UTC).replace(tzinfo=None)
    # 准备 row.provider_response_json，作为当前流程的中间状态或输出数据。
    row.provider_response_json = cloud
    # 准备 row.llm_response_json，作为当前流程的中间状态或输出数据。
    row.llm_response_json = local
    # 准备 row.metadata_json，作为当前流程的中间状态或输出数据。
    row.metadata_json = {"coverage": {"version": 1, "status": "error"}}
    # 准备 row.matched_paths，作为当前流程的中间状态或输出数据。
    row.matched_paths = []
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return row


# 业务意图：模拟现有证据格式；响应正文绝不参与质量统计或返回值。
def evidence(attempts: list[Any]) -> dict[str, Any]:
    """模拟现有证据格式；响应正文绝不参与质量统计或返回值。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {"version": 1, "attempts": attempts}


# 业务意图：生成有效云服务尝试，也允许构造缺失身份和异常字段边界。
def attempt(**updates: Any) -> dict[str, Any]:
    """生成有效云服务尝试，也允许构造缺失身份和异常字段边界。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "source": "cloud",
        "provider_id": 7,
        "provider": "cloud-7",
        "status": "success",
        "latency_ms": 10,
        "response": {"private": PRIVATE_CONTENT},
        **updates,
    }


# 业务意图：只用各服务自身有效耗时；服务同名不同 ID、资源池不同及查询边界互相隔离。
async def test_service_averages_identity_and_tenant_time_boundaries(event_db: AsyncSession) -> None:
    """只用各服务自身有效耗时；服务同名不同 ID、资源池不同及查询边界互相隔离。"""
    # 调用 add_all 完成当前阶段的外部交互或状态处理。
    event_db.add_all(
        [
            event(1, evidence([attempt(), attempt(provider_id=8, status="error", latency_ms=90)])),
            event(2, evidence([attempt(status="error", latency_ms=30)])),
            event(3, evidence([attempt(latency_ms=None)])),
            event(4, evidence([attempt(latency_ms=-1)])),
            event(5, evidence([attempt(status="error", latency_ms=99999)]), enterprise=8),
            event(
                6,
                evidence([attempt(status="error")]),
                when=datetime.now(UTC).replace(tzinfo=None) - timedelta(days=8),
            ),
            event(
                7,
                None,
                evidence(
                    [
                        attempt(source="local_llm", account_pool_id=3, provider_model_id=4, binding_id=10),
                        attempt(
                            source="local_llm", account_pool_id=3, provider_model_id=4, binding_id=11, latency_ms=30
                        ),
                        attempt(
                            source="local_llm", account_pool_id=5, provider_model_id=4, status="error", latency_ms=40
                        ),
                    ]
                ),
            ),
        ]
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 query_statistics 获取 response，供后续业务分支继续处理。
    response = await query_statistics(event_db, enterprise_id=7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = data["providers"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(rows) == 4
    # 调用 next 获取 cloud，供后续业务分支继续处理。
    cloud = next(row for row in rows if row["source"] == "cloud" and row["provider_id"] == 7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cloud["requests"] == 4 and cloud["failures"] == 1 and cloud["failure_rate"] == 0.25
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cloud["avg_latency_ms"] == 20
    # 调用 next 获取 local，供后续业务分支继续处理。
    local = next(row for row in rows if row["source"] == "local_llm" and row["account_pool_id"] == 3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert local["requests"] == 2 and local["failures"] == 0 and local["avg_latency_ms"] == 20
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in response.text and "misleading-event-provider" not in response.text


# 业务意图：不把整条事件的 provider/error 当作服务统计，也不对未知证据伪造调用结果。
@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        "invalid",
        1,
        {"version": 2, "attempts": [attempt()]},
        {"version": 1, "attempts": "invalid"},
        {"version": 1, "attempts": {}},
        evidence(
            [None, "invalid", 1, [], {}, attempt(status="skipped"), attempt(status="invalid"), attempt(source="regex")]
        ),
    ],
)
async def test_missing_or_invalid_evidence_is_not_inferred_from_event_fields(
    event_db: AsyncSession, payload: Any
) -> None:
    """不把整条事件的 provider/error 当作服务统计，也不对未知证据伪造调用结果。"""
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(event(1, deepcopy(payload)))
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 query_statistics 获取 response，供后续业务分支继续处理。
    response = await query_statistics(event_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["providers"] == []


# 业务意图：无有效服务 ID 的失败只进入无法归属计数，不将异常对象当作服务名返回。
@pytest.mark.parametrize("identifier", [None, 0, -1, True, "7", {"private": PRIVATE_CONTENT}])
async def test_invalid_service_identity_is_an_unattributed_failure(event_db: AsyncSession, identifier: Any) -> None:
    """无有效服务 ID 的失败只进入无法归属计数，不将异常对象当作服务名返回。"""
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(event(1, evidence([attempt(provider_id=identifier, status="error", latency_ms=None)])))
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 query_statistics 获取 response，供后续业务分支继续处理。
    response = await query_statistics(event_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["providers"] == [] and data["provider_unattributed_failures"]["cloud"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in response.text


# 业务意图：统计展开完整数组，最后一项失败不能被前 5000 项成功掩盖。
async def test_statistics_do_not_truncate_attempts_at_5000(event_db: AsyncSession) -> None:
    """统计展开完整数组，最后一项失败不能被前 5000 项成功掩盖。"""
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(
        event(1, evidence([attempt(latency_ms=1) for _ in range(5000)] + [attempt(status="error", latency_ms=11)]))
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 准备 row，作为当前流程的中间状态或输出数据。
    row = (await query_statistics(event_db)).json()["data"]["providers"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row["requests"] == 5001 and row["failures"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row["failure_rate"] == 1 / 5001 and row["avg_latency_ms"] == round(5011 / 5001, 2)


# 业务意图：时间闭区间包含两个边界，管理员显式选企业，企业主无法用参数越权。
@pytest.mark.parametrize("admin", [False, True])
async def test_service_statistics_respect_exact_time_window_and_enterprise(event_db: AsyncSession, admin: bool) -> None:
    """时间闭区间包含两个边界，管理员显式选企业，企业主无法用参数越权。"""
    # 调用 datetime 获取 start，供后续业务分支继续处理。
    start = datetime(2026, 9, 1, 1, 2, 3, 123456)
    # 准备 end，作为当前流程的中间状态或输出数据。
    end = start + timedelta(seconds=1)
    # 遍历 enumerate([start - timedelta(microseconds=1), start, end, end + timedel…，逐项执行当前集合的处理逻辑。
    for identifier, when in enumerate(
        [start - timedelta(microseconds=1), start, end, end + timedelta(microseconds=1)], 1
    ):
        # 调用 add 完成当前阶段的外部交互或状态处理。
        event_db.add(
            event(identifier, evidence([attempt(status="error" if identifier == 3 else "success")]), when=when)
        )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(event(5, evidence([attempt(provider_id=8, status="error")]), enterprise=8, when=start))
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 statistics 获取 response，供后续业务分支继续处理。
    response = await statistics(
        enterprise_id=8 if admin else 7,
        start_at=start,
        end_at=end.replace(tzinfo=UTC),
        db=event_db,
        current_user=SimpleNamespace(enterprise_id=7, is_admin=lambda: admin),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = json.loads(response.body)["data"]["providers"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(rows) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rows[0]["provider_id"] == (8 if admin else 7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rows[0]["requests"] == (1 if admin else 2) and rows[0]["failures"] == 1
