"""BUG-05：规则快照、跨规则表身份、数据库筛选和历史审计回溯。"""

# 模块说明：实现 test_content_safety_rule_evidence 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 test_content_safety_rule_evidence 使用标准接口完成其职责
from datetime import datetime

# 装配 json 依赖，使 test_content_safety_rule_evidence 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_rule_evidence 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_rule_evidence 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_content_safety_rule_evidence 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_content_safety_rule_evidence 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects import mysql

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用真实实现 app.domains.platform.models.cel_rule，避免在本模块复制其规则
from app.domains.platform.models.cel_rule import CelRule

# 复用真实实现 app.domains.platform.models.content_detection_rule，避免在本模块复制其规则
from app.domains.platform.models.content_detection_rule import ContentDetectionRule

# 复用真实实现 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import ContentSafetyPolicy

# 复用真实实现 app.domains.platform.models.masking_rule，避免在本模块复制其规则
from app.domains.platform.models.masking_rule import MaskingRule

# 复用真实实现 test.unit.content_safety_v2，避免在本模块复制其规则
from test.unit.content_safety_v2 import enable_deferred_output_validation as enable_deferred_output_validation

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import evaluate, policy, rule, validate

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import PRIVATE_CONTENT, private_event, query_events

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import event_db as event_db


# 业务意图：保留此前脱敏、记录规则，并将实际终止检测的规则记为主规则。
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("block_source", ["regex", "cel"])
async def test_all_rule_snapshots_and_decisive_blocker(stage: str, block_source: str) -> None:
    """保留此前脱敏、记录规则，并将实际终止检测的规则记为主规则。"""
    # 调用 rule 获取 masker，供后续业务分支继续处理。
    masker = rule(7, "pin", "mask")
    # 调用 rule 获取 logger，供后续业务分支继续处理。
    logger = rule(7, "secret", "log")
    # 调用 rule 获取 blocker，供后续业务分支继续处理。
    blocker = rule(12, "secret", "block")
    # 调用 SimpleNamespace 获取 cel，供后续业务分支继续处理。
    cel = SimpleNamespace(id=7, name="CEL 阻断", expression="true", action="block", severity="critical")
    # 准备 (masker.name, logger.name, blocker.name)，作为当前流程的中间状态或输出数据。
    masker.name, logger.name, blocker.name = "PIN 脱敏", "关键词记录", "关键词阻断"
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "pin secret",
        stage=stage,
        active_policy=policy(cel_enabled=True, active_version=8),
        masking=(masker,),
        detection=(logger, blocker) if block_source == "regex" else (logger,),
        cel=(cel,),
    )
    # 准备 findings，作为当前流程的中间状态或输出数据。
    findings = result.matched_rules
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [(item["source"], item["rule_id"]) for item in findings] == [
        ("mask", 7),
        ("regex", 7),
        (block_source, 12 if block_source == "regex" else 7),
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item["policy_version"] == 8 and len(item["config_hash"]) == 64 for item in findings)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert findings[0]["action"] == "mask" and findings[1]["action"] == "log"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.primary_rule == findings[-1] and result.action == "block"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all("pattern" not in item and "expression" not in item and "replacement" not in item for item in findings)
    # 调用 Session 获取 writer，供后续业务分支继续处理。
    writer = Session(
        (Result([masker]), Result([logger, blocker] if block_source == "regex" else [logger]), Result([cel])),
        scalar=policy(cel_enabled=True, active_version=8),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(safety.ContentSafetyRejectedError):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(writer, "pin secret", stage=stage)
    # 调用 _public_event 获取 recorded，供后续业务分支继续处理。
    recorded = api._public_event(writer.added[0])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert recorded["rule_id"] == findings[-1]["rule_id"] and recorded["primary_rule_source"] == block_source
    # 保证内部不变量成立，避免无效状态继续传播。
    assert recorded["matched_rules"] == list(findings)


# 业务意图：唯一规则身份明确；相同配置指纹稳定，配置更新后旧快照不跟随变化。
@pytest.mark.parametrize("source", ["mask", "regex", "cel"])
async def test_single_rule_is_primary_and_configuration_changes_have_new_hash(source: str) -> None:
    """唯一规则身份明确；相同配置指纹稳定，配置更新后旧快照不跟随变化。"""
    # 调用 rule 获取 active，供后续业务分支继续处理。
    active = rule(7, "pin", "log")
    # 准备 (active.name, active.expression)，作为当前流程的中间状态或输出数据。
    active.name, active.expression = "原规则", "true"
    # 准备 options，作为当前流程的中间状态或输出数据。
    options: dict[str, tuple[SimpleNamespace, ...]] = {"masking": (), "detection": (), "cel": ()}
    # 准备 options[{'mask': 'masking', 'regex': 'detection', 'cel': 'c…，作为当前流程的中间状态或输出数据。
    options[{"mask": "masking", "regex": "detection", "cel": "cel"}[source]] = (active,)
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate("pin", stage="input", active_policy=policy(cel_enabled=True, active_version=8), **options)
    # 调用 evaluate 获取 repeated，供后续业务分支继续处理。
    repeated = await evaluate("pin", stage="input", active_policy=policy(cel_enabled=True, active_version=9), **options)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.primary_rule == result.matched_rules[0]
    # 准备 original，作为当前流程的中间状态或输出数据。
    original = result.matched_rules[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert original["config_hash"] == repeated.matched_rules[0]["config_hash"]
    # 准备 (active.name, active.pattern, active.expression)，作为当前流程的中间状态或输出数据。
    active.name, active.pattern, active.expression = "新规则", "p.n", "1 == 1"
    # 调用 evaluate 获取 updated，供后续业务分支继续处理。
    updated = await evaluate("pin", stage="input", active_policy=policy(cel_enabled=True, active_version=10), **options)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert original["name"] == "原规则" and original["policy_version"] == 8
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.matched_rules[0]["config_hash"] != original["config_hash"]


# 业务意图：服务阻断即使先前有本地命中，也不归因到同号本地规则。
@pytest.mark.parametrize("provider_source", ["cloud", "local_llm"])
@pytest.mark.parametrize("local_match", [False, True])
async def test_service_decisions_never_borrow_local_rule_ids(
    monkeypatch: pytest.MonkeyPatch,
    provider_source: str,
    local_match: bool,
) -> None:
    """服务阻断即使先前有本地命中，也不归因到同号本地规则。"""
    # 准备 decision，作为当前流程的中间状态或输出数据。
    decision = (SimpleNamespace(id=7 if provider_source == "cloud" else "local:7"), {"decision": "block"})
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        safety, "_provider_decisions", AsyncMock(return_value=[decision] if provider_source == "cloud" else [])
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", AsyncMock(return_value=decision))
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "pin",
        stage="input",
        active_policy=policy(
            cloud_enabled=provider_source == "cloud", local_llm_enabled=provider_source == "local_llm"
        ),
        detection=(rule(7, "pin", "log"),) if local_match else (),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "block" and result.primary_rule is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(result.matched_rules) == int(local_match)


# 业务意图：规则执行错误导致阻断时保留配置动作，并显式标记错误。
@pytest.mark.parametrize("source", ["regex", "cel"])
async def test_rule_failure_snapshots_distinguish_error_from_match(source: str) -> None:
    """规则执行错误导致阻断时保留配置动作，并显式标记错误。"""
    # 调用 rule 获取 broken，供后续业务分支继续处理。
    broken = rule(7, "[", "log")
    # 准备 (broken.name, broken.expression)，作为当前流程的中间状态或输出数据。
    broken.name, broken.expression = "错误规则", "("
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "pin",
        stage="input",
        active_policy=policy(cel_enabled=True, llm_failure_mode="block", active_version=2),
        detection=(broken,) if source == "regex" else (),
        cel=(broken,) if source == "cel" else (),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "block" and result.primary_rule is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.primary_rule["outcome"] == "error" and result.primary_rule["action"] == "log"


# 业务意图：真实规则读取、事件写入、改名删除后通过 HTTP 回查，仍返回检测当时的完整快照。
@pytest.mark.parametrize("stage", ["input", "output"])
async def test_database_writer_snapshots_survive_rule_edit_and_delete(event_db: AsyncSession, stage: str) -> None:
    """真实规则读取、事件写入、改名删除后通过 HTTP 回查，仍返回检测当时的完整快照。"""
    # 调用 connection 获取 connection，供后续业务分支继续处理。
    connection = await event_db.connection()
    # 遍历 (ContentSafetyPolicy, MaskingRule, ContentDetectionRule, CelRule)，逐项执行当前集合的处理逻辑。
    for model in (ContentSafetyPolicy, MaskingRule, ContentDetectionRule, CelRule):
        # 调用 run_sync 完成当前阶段的外部交互或状态处理。
        await connection.run_sync(model.__table__.create)
    # 调用 MaskingRule 获取 masker，供后续业务分支继续处理。
    masker = MaskingRule(id=7, enterprise_id=7, name="PIN 脱敏", rule_type="keyword", pattern="pin")
    # 调用 ContentDetectionRule 获取 detector，供后续业务分支继续处理。
    detector = ContentDetectionRule(
        id=7,
        enterprise_id=7,
        name="合同记录",
        rule_type="keyword",
        pattern=PRIVATE_CONTENT,
        action="log",
    )
    # 调用 CelRule 获取 cel，供后续业务分支继续处理。
    cel = CelRule(id=7, enterprise_id=7, name="CEL 记录", expression="true", action="log")
    # 调用 ContentSafetyPolicy 获取 active，供后续业务分支继续处理。
    active = ContentSafetyPolicy(
        enterprise_id=7,
        enabled=True,
        input_validation_enabled=True,
        output_validation_enabled=True,
        regex_enabled=True,
        cel_enabled=True,
        local_llm_enabled=False,
        cloud_enabled=False,
        active_version=8,
    )
    # 调用 add_all 完成当前阶段的外部交互或状态处理。
    event_db.add_all([active, masker, detector, cel])
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()

    # 业务意图：SQLite 不自增 BIGINT，仅为本例的新事件提供主键，业务写入仍调用真实 session。
    def assign_sqlite_event_id(session: Any, *_: Any) -> None:
        """SQLite 不自增 BIGINT，仅为本例的新事件提供主键，业务写入仍调用真实 session。"""
        # 遍历 session.new，逐项执行当前集合的处理逻辑。
        for row in session.new:
            # 根据 isinstance(row, ContentValidationEvent) and row.id is None 选择对应业务分支。
            if isinstance(row, ContentValidationEvent) and row.id is None:
                # 准备 row.id，作为当前流程的中间状态或输出数据。
                row.id = 1

    # 调用 listen 完成当前阶段的外部交互或状态处理。
    event.listen(event_db.sync_session, "before_flush", assign_sqlite_event_id)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(event_db, f"pin {PRIVATE_CONTENT}", stage=stage)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await event_db.commit()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 remove 完成当前阶段的外部交互或状态处理。
        event.remove(event_db.sync_session, "before_flush", assign_sqlite_event_id)
    # 调用 get 获取 stored，供后续业务分支继续处理。
    stored = await event_db.get(ContentValidationEvent, 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored is not None and stored.rule_id is None
    # 调用 loads 获取 original，供后续业务分支继续处理。
    original = json.loads(json.dumps(stored.metadata_json["matched_rules"]))
    # 准备 (masker.name, detector.pattern, active.active_version)，作为当前流程的中间状态或输出数据。
    masker.name, detector.pattern, active.active_version = "更新后的名称", "other", 9
    # 调用 delete 完成当前阶段的外部交互或状态处理。
    await event_db.delete(cel)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    event_db.expunge_all()
    # 遍历 ('mask', 'regex', 'cel')，逐项执行当前集合的处理逻辑。
    for source in ("mask", "regex", "cel"):
        # 调用 query_events 获取 response，供后续业务分支继续处理。
        response = await query_events(event_db, admin=False, params={"rule_source": source, "rule_id": 7})
        # 准备 data，作为当前流程的中间状态或输出数据。
        data = response.json()["data"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert data["total"] == 1 and data["items"][0]["matched_rules"] == original
        # 保证内部不变量成立，避免无效状态继续传播。
        assert PRIVATE_CONTENT not in json.dumps(data, ensure_ascii=False)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert data["items"][0]["primary_rule_source"] is None
    # 调用 get 获取 stored，供后续业务分支继续处理。
    stored = await event_db.get(ContentValidationEvent, 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored is not None and PRIVATE_CONTENT in stored.masked_excerpt


# 业务意图：数据库筛选全部命中、区分来源和 7/70，重复引用不增加总数，分页不跨企业。
@pytest.mark.parametrize(
    "params,expected",
    [
        ({"rule_id": 7}, [7, 5, 4, 3, 2, 1]),
        ({"rule_source": "mask", "rule_id": 7}, [7, 4, 1]),
        ({"rule_source": "regex", "rule_id": 7}, [5, 4, 2]),
        ({"rule_source": "cel", "rule_id": 7}, [3]),
        ({"rule_source": "regex"}, [10, 5, 4, 2]),
        ({"rule_source": "cel"}, [3]),
        ({"rule_source": "mask"}, [7, 4, 1]),
        ({"rule_id": 1}, []),
    ],
)
async def test_all_rule_filters_paginate_exact_matches_in_tenant(
    event_db: AsyncSession,
    params: dict[str, Any],
    expected: list[int],
) -> None:
    """数据库筛选全部命中、区分来源和 7/70，重复引用不增加总数，分页不跨企业。"""
    # 准备 evidence，作为当前流程的中间状态或输出数据。
    evidence = [
        ["mask:7"],
        ["regex:7"],
        ["cel:7"],
        ["mask:7", "regex:7", "regex:7"],
        ["regex:7:error"],
        ["provider:7", "provider:local:7"],
        ["regex:7:body", {"content": "regex:7"}, ["regex:7"], "mask:7:error", "regex:7\n", "regex:" + "7" * 5000],
        [],
        ["cel:7"],
        ["regex:70"],
    ]
    # 遍历 enumerate(evidence, 1)，逐项执行当前集合的处理逻辑。
    for index, paths in enumerate(evidence, 1):
        # 调用 private_event 获取 row，供后续业务分支继续处理。
        row = private_event(index, 8 if index == 9 else 7, "input", "log")
        # 准备 (row.matched_paths, row.rule_id)，作为当前流程的中间状态或输出数据。
        row.matched_paths, row.rule_id = paths, 7 if index == 8 else None
        # 调用 datetime 获取 row.created_at，供后续业务分支继续处理。
        row.created_at = datetime(2026, 9, 1)
        # 调用 add 完成当前阶段的外部交互或状态处理。
        event_db.add(row)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 准备 collected，作为当前流程的中间状态或输出数据。
    collected: list[int] = []
    # 遍历 range(1, max(1, (len(expected) + 1) // 2) + 1)，逐项执行当前集合的处理逻辑。
    for page in range(1, max(1, (len(expected) + 1) // 2) + 1):
        # 调用 query_events 获取 response，供后续业务分支继续处理。
        response = await query_events(
            event_db, admin=False, params={**params, "enterprise_id": 7, "per_page": 2, "page": page}
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 200
        # 准备 data，作为当前流程的中间状态或输出数据。
        data = response.json()["data"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert data["total"] == len(expected)
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        collected.extend(item["id"] for item in data["items"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert collected == expected


# 业务意图：JSON 值本身不是数组时，来源筛选不能把正文误认成规则引用。
@pytest.mark.parametrize("paths", [None, "regex:7", {"content": "regex:7"}, 7])
async def test_source_filter_skips_malformed_arrays(event_db: AsyncSession, paths: Any) -> None:
    """JSON 值本身不是数组时，来源筛选不能把正文误认成规则引用。"""
    # 调用 private_event 获取 row，供后续业务分支继续处理。
    row = private_event(1, 7, "input", "log")
    # 准备 (row.matched_paths, row.rule_id)，作为当前流程的中间状态或输出数据。
    row.matched_paths, row.rule_id = paths, None
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(row)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(event_db, admin=False, params={"rule_source": "regex"})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["total"] == 0


# 业务意图：只使用可识别的规则引用，来源不明确的主键不生成额外命中。
def test_unqualified_rule_id_does_not_create_an_extra_match() -> None:
    """只使用可识别的规则引用，来源不明确的主键不生成额外命中。"""
    # 调用 private_event 获取 row，供后续业务分支继续处理。
    row = private_event(1, 7, "input", "log")
    # 准备 (row.rule_id, row.matched_paths)，作为当前流程的中间状态或输出数据。
    row.rule_id, row.matched_paths = 9, ["mask:7", "regex:7:error", "provider:7", "regex:" + "7" * 5000]
    # 调用 _public_event 获取 data，供后续业务分支继续处理。
    data = api._public_event(row)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [(item["source"], item["rule_id"]) for item in data["matched_rules"]] == [
        ("mask", 7),
        ("regex", 7),
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(
        item["name"] is None and item["policy_version"] is None and item["config_hash"] is None
        for item in data["matched_rules"]
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["primary_rule_source"] is None


# 业务意图：仅关联已确认的规则引用，并拒绝扩展字段、嵌套正文和非法版本。
def test_rule_snapshot_response_uses_explicit_fields_and_types() -> None:
    """仅关联已确认的规则引用，并拒绝扩展字段、嵌套正文和非法版本。"""
    # 调用 private_event 获取 row，供后续业务分支继续处理。
    row = private_event(1, 7, "input", "log")
    # 准备 (row.rule_id, row.matched_paths)，作为当前流程的中间状态或输出数据。
    row.rule_id, row.matched_paths = 7, ["regex:7"]
    # 准备 row.metadata_json，作为当前流程的中间状态或输出数据。
    row.metadata_json = {
        "rule_snapshot_version": 1,
        "primary_rule_source": "regex",
        "matched_rules": [
            {
                "source": "regex",
                "rule_id": 7,
                "name": "安全名称",
                "action": {"raw": PRIVATE_CONTENT},
                "severity": PRIVATE_CONTENT,
                "config_hash": PRIVATE_CONTENT,
                "policy_version": True,
                "pattern": PRIVATE_CONTENT,
                "replacement": PRIVATE_CONTENT,
                "raw": {"body": PRIVATE_CONTENT},
            },
            {"source": "regex", "rule_id": 8, "name": PRIVATE_CONTENT},
            {"source": "provider", "rule_id": 7, "name": PRIVATE_CONTENT},
            {"source": "regex", "rule_id": "7", "name": PRIVATE_CONTENT},
            {"source": {"body": PRIVATE_CONTENT}, "rule_id": 7},
        ],
    }
    # 调用 _public_event 获取 data，供后续业务分支继续处理。
    data = api._public_event(row)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["primary_rule_source"] == "regex"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["matched_rules"] == [
        {
            "source": "regex",
            "rule_id": 7,
            "name": "安全名称",
            "action": None,
            "severity": None,
            "config_hash": None,
            "policy_version": None,
            "outcome": "match",
        }
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in json.dumps(api.json_value(data), ensure_ascii=False)


# 业务意图：校验生产方言逐事件展开计数，避免 JSON_TABLE/EXISTS 漏查及联表重复计数。
def test_mysql_rule_query_uses_correlated_json_table_without_join_duplication() -> None:
    """校验生产方言逐事件展开计数，避免 JSON_TABLE/EXISTS 漏查及联表重复计数。"""
    # 调用 SimpleNamespace 获取 database，供后续业务分支继续处理。
    database = SimpleNamespace(get_bind=lambda: SimpleNamespace(dialect=mysql.dialect()))
    # 调用 _event_rule_condition 获取 condition，供后续业务分支继续处理。
    condition = api._event_rule_condition(database, 7, "regex")
    # 调用 limit 获取 statement，供后续业务分支继续处理。
    statement = select(ContentValidationEvent.id).where(ContentValidationEvent.enterprise_id == 7, condition).limit(2)
    # 调用 str 获取 sql，供后续业务分支继续处理。
    sql = str(statement.compile(dialect=mysql.dialect(), compile_kwargs={"literal_binds": True}))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "SELECT count(*)" in sql and "json_table(CASE" in sql and "EXISTS" not in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "'$[*]' COLUMNS (reference JSON PATH '$')" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "regex:7:error" in sql and "content_validation_events.rule_id =" not in sql
