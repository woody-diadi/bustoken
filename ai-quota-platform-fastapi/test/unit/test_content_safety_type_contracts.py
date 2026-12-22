"""内容安全类型契约及 BUG-23：时间筛选、CEL 字符串语义与诊断兜底。"""

# 模块说明：实现 test_content_safety_type_contracts 的职责、边界和可观察行为。

# 装配 datetime, timedelta 依赖，使 test_content_safety_type_contracts 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 json 依赖，使 test_content_safety_type_contracts 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_type_contracts 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_content_safety_type_contracts 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_type_contracts 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ContentSafetyProviderConfig

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 app.domains.platform.models.cel_rule，避免在本模块复制其规则
from app.domains.platform.models.cel_rule import CelRule

# 复用真实实现 app.domains.platform.models.content_detection_rule，避免在本模块复制其规则
from app.domains.platform.models.content_detection_rule import ContentDetectionRule

# 复用真实实现 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import ContentSafetyPolicy

# 复用真实实现 app.domains.platform.models.masking_rule，避免在本模块复制其规则
from app.domains.platform.models.masking_rule import MaskingRule

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import evaluate, policy

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import event_db as event_db

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import private_event, query_events

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import cloud_transport


# 准备 TIME_RANGES，作为当前流程的中间状态或输出数据。
TIME_RANGES = [
    ({}, [5, 4, 3, 2, 1]),
    ({"start_at": "2026-09-09T00:00:00Z"}, [5, 4, 3, 2]),
    ({"end_at": "2026-09-10T00:00:00Z"}, [4, 3, 2, 1]),
    ({"start_at": "2026-09-09T00:00:00Z", "end_at": "2026-09-10T00:00:00Z"}, [4, 3, 2]),
    ({"start_at": "2026-09-09T00:00:00Z", "end_at": "2026-09-10T00:00:00Z"}, [4, 3, 2]),
    ({"start_at": "2026-09-09T08:00:00+08:00", "end_at": "2026-09-10T08:00:00+08:00"}, [4, 3, 2]),
    ({"start_at": "2026-09-08T20:00:00-04:00", "end_at": "2026-09-09T20:00:00-04:00"}, [4, 3, 2]),
    ({"start_at": "2026-09-09T00:00:00Z", "end_at": "2026-09-10T08:00:00+08:00"}, [4, 3, 2]),
    ({"start_at": "2026-09-09T12:00:00Z", "end_at": "2026-09-09T12:00:00Z"}, [3]),
    ({"start_at": "2026-09-10T00:00:00Z", "end_at": "2026-09-09T00:00:00Z"}, []),
]


# 业务意图：在边界前后及另一企业写入事件，验证真实 SQL 的范围、总数与隔离。
@pytest.fixture
async def timed_events(event_db: AsyncSession) -> AsyncSession:
    """在边界前后及另一企业写入事件，验证真实 SQL 的范围、总数与隔离。"""
    # 调用 datetime 获取 start，供后续业务分支继续处理。
    start = datetime(2026, 9, 9)
    # 调用 datetime 获取 end，供后续业务分支继续处理。
    end = datetime(2026, 9, 10)
    # 准备 times，作为当前流程的中间状态或输出数据。
    times = [
        start - timedelta(microseconds=1),
        start,
        start + timedelta(hours=12),
        end,
        end + timedelta(microseconds=1),
    ]
    # 遍历 enumerate(times, start=1)，逐项执行当前集合的处理逻辑。
    for identifier, instant in enumerate(times, start=1):
        # 调用 private_event 获取 event，供后续业务分支继续处理。
        event = private_event(identifier, 7, "input", "block")
        # 准备 event.created_at，作为当前流程的中间状态或输出数据。
        event.created_at = instant
        # 调用 add 完成当前阶段的外部交互或状态处理。
        event_db.add(event)
    # 调用 private_event 获取 other，供后续业务分支继续处理。
    other = private_event(6, 8, "output", "log")
    # 准备 other.created_at，作为当前流程的中间状态或输出数据。
    other.created_at = start + timedelta(hours=12)
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(other)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return event_db


# 业务意图：显式 UTC 与其他偏移归一到 UTC；闭区间只返回目标企业的真实匹配项。
@pytest.mark.parametrize("admin", [False, True])
@pytest.mark.parametrize(("params", "expected"), TIME_RANGES)
async def test_event_time_ranges_normalize_utc_and_preserve_tenant(
    timed_events: AsyncSession, admin: bool, params: dict[str, str], expected: list[int]
) -> None:
    """显式 UTC 与其他偏移归一到 UTC；闭区间只返回目标企业的真实匹配项。"""
    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(
        timed_events,
        admin=admin,
        params={
            **params,
            "enterprise_id": 7,
        },
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["total"] == len(expected)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item["id"] for item in data["items"]] == expected


# 业务意图：计数和分页复用相同时间条件，边界记录不丢失、不重复。
async def test_time_filtered_pagination_uses_same_bounds(timed_events: AsyncSession) -> None:
    """计数和分页复用相同时间条件，边界记录不丢失、不重复。"""
    # 遍历 [(1, [4, 3]), (2, [2])]，逐项执行当前集合的处理逻辑。
    for page, expected in [(1, [4, 3]), (2, [2])]:
        # 调用 query_events 获取 response，供后续业务分支继续处理。
        response = await query_events(
            timed_events,
            admin=False,
            params={
                "start_at": "2026-09-09T00:00:00Z",
                "end_at": "2026-09-10T00:00:00Z",
                "page": page,
                "per_page": 2,
            },
        )
        # 准备 data，作为当前流程的中间状态或输出数据。
        data = response.json()["data"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert data["total"] == 3
        # 保证内部不变量成立，避免无效状态继续传播。
        assert [item["id"] for item in data["items"]] == expected


# 业务意图：实际 CEL 引擎支持三个输入变量的类型判断，原有字符串操作保持正确。
@pytest.mark.parametrize(
    ("expression", "matched"),
    [
        ("type(content) == string", True),
        ("type(model) == string", True),
        ("type(protocol) == string", True),
        ('content.contains("秘密") && model == "gpt-5" && protocol == "openai_chat"', True),
        ('content.matches("秘密") && model.startsWith("gpt")', True),
        # Upgrading CEL must not silently change persisted Python-regex rules to RE2 semantics.
        ('content.matches("合成(?=秘密)")', True),
        ('content.matches("(?<=合成)秘密")', True),
        ('content.matches("(?P<word>秘密)")', True),
        # CEL raw strings keep regex escapes intact; Python Unicode classes and backreferences remain supported.
        (r'content.matches(r"\w{4}")', True),
        (r'(content + content).matches(r"^(.+)\1$")', True),
        ('content.matches("(?=不存在)秘密")', False),
        ('content.contains("absent") || protocol == "other"', False),
    ],
)
async def test_cel_string_values_support_type_checks_and_matching(expression: str, matched: bool) -> None:
    """实际 CEL 引擎支持三个输入变量的类型判断，原有字符串操作保持正确。"""
    # 调用 SimpleNamespace 获取 detector，供后续业务分支继续处理。
    detector = SimpleNamespace(id=3, expression=expression, action="block", severity="high")
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "合成秘密",
        stage="input",
        active_policy=policy(regex_enabled=False, cel_enabled=True),
        cel=(detector,),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.decision == ("rejected" if matched else "allowed")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.coverage is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.coverage["status"] == ("matched" if matched else "passed")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.matched_paths == (["cel:3"] if matched else [])


# 业务意图：真实策略查询与 provider 调用共用策略模型；兜底策略只在内存中存在。
@pytest.mark.parametrize("persisted", [False, True])
@pytest.mark.parametrize("failed", [False, True])
async def test_diagnostics_use_default_or_saved_policy_without_creating_rows(
    event_db: AsyncSession, monkeypatch: pytest.MonkeyPatch, persisted: bool, failed: bool
) -> None:
    """真实策略查询与 provider 调用共用策略模型；兜底策略只在内存中存在。"""
    # 调用 connection 获取 connection，供后续业务分支继续处理。
    connection = await event_db.connection()
    # 调用 run_sync 完成当前阶段的外部交互或状态处理。
    await connection.run_sync(lambda conn: conn.connection.create_function("CHAR_LENGTH", 1, len))
    # 遍历 (ContentSafetyPolicy, ContentDetectionRule, MaskingRule, CelRule, Conte…，逐项执行当前集合的处理逻辑。
    for model in (ContentSafetyPolicy, ContentDetectionRule, MaskingRule, CelRule, ContentSafetyProviderConfig):
        # 调用 run_sync 完成当前阶段的外部交互或状态处理。
        await connection.run_sync(model.__table__.create)
    # 调用 _default_policy 获取 values，供后续业务分支继续处理。
    values = api._default_policy()
    # 根据 persisted 选择对应业务分支。
    if persisted:
        # 调用 update 完成当前阶段的外部交互或状态处理。
        values.update(system_prompt="synthetic system", review_prompt="synthetic review")
        # 调用 add 完成当前阶段的外部交互或状态处理。
        event_db.add(ContentSafetyPolicy(enterprise_id=7, **values))
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(
        ContentSafetyProviderConfig(
            id=7,
            enterprise_id=7,
            provider="synthetic",
            enabled=True,
            public_config={"endpoint": "https://safety.example.test/check"},
        )
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 准备 requests，作为当前流程的中间状态或输出数据。
    requests: list[dict[str, str]] = []

    # 业务意图：代替外部检测服务，保留真实 HTTP 请求体及响应处理。
    def reply(request: httpx.Request) -> httpx.Response:
        """代替外部检测服务，保留真实 HTTP 请求体及响应处理。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        requests.append(json.loads(request.content))
        # 根据 failed 选择对应业务分支。
        if failed:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise httpx.ReadTimeout("synthetic failure")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": "allow"})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, reply)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_audit", AsyncMock())
    # 调用 diagnose_provider 获取 response，供后续业务分支继续处理。
    response = await api.diagnose_provider(
        7,
        api.CacheRefreshRequest(comment="synthetic diagnostic"),
        event_db,
        SimpleNamespace(enterprise_id=7, is_admin=lambda: False),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 diagnostic，作为当前流程的中间状态或输出数据。
    diagnostic = json.loads(response.body)["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert diagnostic["status"] == ("failed" if failed else "success")
    # 根据 failed 选择对应业务分支。
    if failed:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert diagnostic["error_code"] == "content_provider_unavailable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(requests) == 1 and requests[0]["stage"] == "input"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert requests[0]["system_prompt"] == values["system_prompt"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert requests[0]["review_prompt"] == values["review_prompt"]
    # 调用 scalar 获取 count，供后续业务分支继续处理。
    count = await event_db.scalar(select(func.count()).select_from(ContentSafetyPolicy))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert count == int(persisted)


@pytest.mark.parametrize("admin", [False, True])
@pytest.mark.parametrize("field", ["start_at", "end_at"])
@pytest.mark.parametrize("value", ["2026-09-09T00:00:00", "2026-09-09"])
async def test_event_time_ranges_reject_ambiguous_inputs(
    timed_events: AsyncSession, admin: bool, field: str, value: str
) -> None:
    """Browser-local text and date-only input cannot silently become UTC instants."""
    # Both filter ends use the same HTTP contract for administrators and enterprise viewers.
    response = await query_events(timed_events, admin=admin, params={field: value})
    # 核对 response.status_code 满足 event_time_ranges_reject_ambiguous_inputs 的预期契约
    assert response.status_code == 422
    # 核对 response.json 满足 event_time_ranges_reject_ambiguous_inputs 的预期契约
    assert response.json()["detail"][0]["type"] == "timezone_aware"
