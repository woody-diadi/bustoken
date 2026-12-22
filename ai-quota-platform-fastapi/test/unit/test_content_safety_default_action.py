"""BUG-08：命中时继承默认动作，验证发布、实际转发与历史审计。"""

# 模块说明：实现 test_content_safety_default_action 的职责、边界和可观察行为。

# 装配 deepcopy 依赖，使 test_content_safety_default_action 使用标准接口完成其职责
from copy import deepcopy

# 装配 count 依赖，使 test_content_safety_default_action 使用标准接口完成其职责
from itertools import count

# 装配 json 依赖，使 test_content_safety_default_action 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_default_action 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_content_safety_default_action 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_default_action 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event as sqlalchemy_event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.core.response，避免在本模块复制其规则
from app.core.response import error

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ContentSafetyProviderConfig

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
from test.unit.test_content_safety_event_privacy import event_db as event_db

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import query_events


# 准备 ACTIONS，作为当前流程的中间状态或输出数据。
ACTIONS = ("allow", "block", "warn", "log")


# 业务意图：同一命中规则随默认动作变化，真实 validate_content 转发结果与审计一致。
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize(
    "source,action",
    [(source, action) for source in ("regex", "cel") for action in ACTIONS],
)
async def test_inherited_action_controls_delivery_and_audit(stage: str, source: str, action: str) -> None:
    """同一命中规则随默认动作变化，真实 validate_content 转发结果与审计一致。"""
    # 调用 policy 获取 active，供后续业务分支继续处理。
    active = policy(cel_enabled=source == "cel", default_action=action, active_version=8)
    # 调用 rule 获取 detector，供后续业务分支继续处理。
    detector = rule(7, "SYNTHETIC_SECRET", "inherit", replacement="[MASKED]")
    # 准备 (detector.name, detector.expression)，作为当前流程的中间状态或输出数据。
    detector.name, detector.expression = "跟随策略", "true"
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(
        (Result(), Result([detector] if source == "regex" else []), Result([detector] if source == "cel" else [])),
        scalar=active,
    )
    # 准备 content，作为当前流程的中间状态或输出数据。
    content = {"messages": [{"content": "SYNTHETIC_SECRET"}]}
    # 根据 action == 'block' 选择对应业务分支。
    if action == "block":
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(safety.ContentSafetyRejectedError):
            # 调用 validate 完成当前阶段的外部交互或状态处理。
            await validate(session, content, stage=stage)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 validate 获取 output，供后续业务分支继续处理。
        output = await validate(session, content, stage=stage)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert output["messages"][0]["content"] == "SYNTHETIC_SECRET"
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == action
    # 准备 finding，作为当前流程的中间状态或输出数据。
    finding = api._public_event(event)["matched_rules"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert finding["action"] == "inherit"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert finding["effective_action"] == action
    # 保证内部不变量成立，避免无效状态继续传播。
    assert finding["action_source"] == "policy_default"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert finding["policy_default_action"] == action
    # 保证内部不变量成立，避免无效状态继续传播。
    assert finding["policy_version"] == 8
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["coverage"]["status"] == "matched"


# 业务意图：有执行但无命中的请求始终正常通过，默认 block 不能提前阻断。
@pytest.mark.parametrize("default", ACTIONS)
@pytest.mark.parametrize("stage", ["input", "output"])
async def test_default_never_rejects_unmatched_content(default: str, stage: str) -> None:
    """有执行但无命中的请求始终正常通过，默认 block 不能提前阻断。"""
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "ordinary content",
        stage=stage,
        active_policy=policy(default_action=default),
        detection=(rule(1, "secret", "inherit"),),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "allow" and result.matched_rules == ()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.coverage["status"] == "passed"


# 业务意图：升级不改写已有规则；只有显式 inherit 才读取策略默认动作。
@pytest.mark.parametrize("default", ACTIONS)
@pytest.mark.parametrize("action", ACTIONS)
async def test_explicit_actions_keep_their_meaning(default: str, action: str) -> None:
    """升级不改写已有规则；只有显式 inherit 才读取策略默认动作。"""
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "secret", stage="input", active_policy=policy(default_action=default), detection=(rule(1, "secret", action),)
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == action
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.matched_rules[0]["action_source"] == "rule"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.matched_rules[0]["policy_default_action"] is None


# 业务意图：继承的 block 保持原有短路约束，后续 log 和外部检测不执行。
@pytest.mark.parametrize("source", ["regex", "cel"])
async def test_inherited_block_stops_later_rules_and_services(monkeypatch: pytest.MonkeyPatch, source: str) -> None:
    """继承的 block 保持原有短路约束，后续 log 和外部检测不执行。"""
    # 准备 (cloud, local)，作为当前流程的中间状态或输出数据。
    cloud, local = AsyncMock(), AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 准备 (blocker, logger)，作为当前流程的中间状态或输出数据。
    blocker, logger = rule(1, "secret", "inherit"), rule(2, "secret", "log")
    # 准备 blocker.expression, logger.expression，作为当前流程的中间状态或输出数据。
    blocker.expression = logger.expression = "true"
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "secret",
        stage="input",
        active_policy=policy(default_action="block", cel_enabled=True, cloud_enabled=True, local_llm_enabled=True),
        detection=(blocker, logger) if source == "regex" else (),
        cel=(blocker, logger) if source == "cel" else (),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "block" and len(result.matched_rules) == 1
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    cloud.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    local.assert_not_awaited()


# 业务意图：默认处置不替代独立检测服务失败策略。
@pytest.mark.parametrize("source", ["cloud", "local_llm"])
@pytest.mark.parametrize("default", ["allow", "block"])
@pytest.mark.parametrize("failure_mode", ["continue", "block"])
async def test_provider_failures_keep_separate_failure_policy(
    monkeypatch: pytest.MonkeyPatch, source: str, default: str, failure_mode: str
) -> None:
    """默认处置不替代独立检测服务失败策略。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        safety,
        "_provider_decisions",
        AsyncMock(side_effect=TimeoutError() if source == "cloud" else None, return_value=[]),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", AsyncMock(side_effect=TimeoutError()))
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "ordinary",
        stage="input",
        active_policy=policy(
            default_action=default,
            cloud_enabled=source == "cloud",
            local_llm_enabled=source == "local_llm",
            cloud_failure_mode=failure_mode,
            llm_failure_mode=failure_mode,
        ),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == ("block" if failure_mode == "block" else "log")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.error_code == "content_provider_unavailable"


# 业务意图：显式或继承的 CEL mask 都没有可执行替换方案。
@pytest.mark.parametrize("configured", ["mask", "inherit"])
def test_workspace_rejects_cel_mask(configured: str) -> None:
    """显式或继承的 CEL mask 都没有可执行替换方案。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="CONTENT_DEFAULT_ACTION_INVALID"):
        # 调用 _clean_workspace 完成当前阶段的外部交互或状态处理。
        api._clean_workspace(
            {
                "policy": {"default_action": "mask"},
                "cel_rules": [{"name": "bad", "expression": "true", "action": configured}],
            }
        )


# 业务意图：前置脱敏需要有效字符串和可解析的正则替换模板。
@pytest.mark.parametrize("replacement", [None, 42, r"\g<missing>"])
def test_workspace_rejects_invalid_mask_replacements(replacement: object) -> None:
    """前置脱敏需要有效字符串和可解析的正则替换模板。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="CONTENT_MASK_CONFIGURATION_INVALID"):
        # 调用 _clean_workspace 完成当前阶段的外部交互或状态处理。
        api._clean_workspace(
            {
                "masking_rules": [
                    {
                        "name": "bad",
                        "rule_type": "regex",
                        "pattern": "secret",
                        "action": "inherit",
                        "replacement": replacement,
                    }
                ],
            }
        )


# 业务意图：缺失或非法动作不能被猜测为继承，也不能漏过验证。
@pytest.mark.parametrize("action", [None, "", "unknown", [], {}])
def test_workspace_rejects_invalid_rule_actions(action: object) -> None:
    """缺失或非法动作不能被猜测为继承，也不能漏过验证。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="CONTENT_RULE_ACTION_INVALID"):
        # 调用 _clean_workspace 完成当前阶段的外部交互或状态处理。
        api._clean_workspace({"policy": {}, "detection_rules": [{"name": "bad", "action": action}]})


# 业务意图：绕过发布校验的历史/损坏配置不能返回 inherit 或虚假的 mask。
@pytest.mark.parametrize("source", ["regex", "cel"])
@pytest.mark.parametrize("configured", ["inherit", "mask"])
async def test_old_invalid_configuration_fails_closed_on_match(source: str, configured: str) -> None:
    """绕过发布校验的历史/损坏配置不能返回 inherit 或虚假的 mask。"""
    # 调用 rule 获取 detector，供后续业务分支继续处理。
    detector = rule(1, "secret", configured, replacement=None)
    # 准备 detector.expression，作为当前流程的中间状态或输出数据。
    detector.expression = "true"
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "secret",
        stage="input",
        active_policy=policy(default_action="mask", cel_enabled=True),
        detection=(detector,) if source == "regex" else (),
        cel=(detector,) if source == "cel" else (),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "block" and result.error_code
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.coverage["status"] == "error"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.matched_rules[0]["action_source"] == "invalid_configuration"


# 业务意图：检测服务的明确决策不被规则默认值替换。
@pytest.mark.parametrize("source", ["cloud", "local_llm"])
@pytest.mark.parametrize("default,decision", [("block", "allow"), ("allow", "block")])
async def test_explicit_provider_decision_is_not_overridden(
    monkeypatch: pytest.MonkeyPatch, source: str, default: str, decision: str
) -> None:
    """检测服务的明确决策不被规则默认值替换。"""
    # 准备 response，作为当前流程的中间状态或输出数据。
    response = (SimpleNamespace(id=7), {"decision": decision})
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", AsyncMock(return_value=[response] if source == "cloud" else []))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", AsyncMock(return_value=response))
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "ordinary",
        stage="input",
        active_policy=policy(
            default_action=default, cloud_enabled=source == "cloud", local_llm_enabled=source == "local_llm"
        ),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == decision


# 业务意图：新字段仍受枚举白名单保护；旧证据不依赖当前规则推断。
def test_old_and_untrusted_action_evidence_remains_unknown() -> None:
    """新字段仍受枚举白名单保护；旧证据不依赖当前规则推断。"""
    # 准备 old，作为当前流程的中间状态或输出数据。
    old = {"source": "regex", "rule_id": 7, "action": "log"}
    # 准备 metadata，作为当前流程的中间状态或输出数据。
    metadata = {"rule_snapshot_version": 1, "matched_rules": [old]}
    # 准备 historical，作为当前流程的中间状态或输出数据。
    historical = api._public_matched_rules(["regex:7"], metadata)[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "effective_action" not in historical and "action_source" not in historical
    # 调用 update 完成当前阶段的外部交互或状态处理。
    old.update(effective_action={"content": "PRIVATE"}, action_source=["PRIVATE"], policy_default_action="PRIVATE")
    # 准备 exposed，作为当前流程的中间状态或输出数据。
    exposed = api._public_matched_rules(["regex:7"], metadata)[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert exposed["effective_action"] is None and exposed["action_source"] is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert exposed["policy_default_action"] is None and "PRIVATE" not in json.dumps(exposed)


# 业务意图：保存、发布、回滚、两种预览都返回 400，不写入或执行非法配置。
@pytest.mark.parametrize("endpoint", ["workspace", "publish", "rollback", "previews/text", "previews/files"])
async def test_invalid_cel_mask_is_rejected_over_http(monkeypatch: pytest.MonkeyPatch, endpoint: str) -> None:
    """保存、发布、回滚、两种预览都返回 400，不写入或执行非法配置。"""
    # 准备 snapshot，作为当前流程的中间状态或输出数据。
    snapshot = {
        "policy": {"default_action": "mask"},
        "cel_rules": [{"name": "unsupported", "expression": "true", "action": "inherit"}],
    }
    # 调用 SimpleNamespace 获取 active，供后续业务分支继续处理。
    active = SimpleNamespace(
        active_version=2,
        draft_revision=0,
        draft_snapshot=deepcopy(snapshot),
        last_publish_key=None,
        version_history=[{"version": 1, "snapshot": snapshot}],
    )
    # 调用 SimpleNamespace 获取 db，供后续业务分支继续处理。
    db = SimpleNamespace(commit=AsyncMock(), rollback=AsyncMock(), flush=AsyncMock())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_ensure_policy", AsyncMock(return_value=active))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_active_snapshot", AsyncMock(return_value=(active, snapshot)))
    # 准备 (apply_snapshot, preview)，作为当前流程的中间状态或输出数据。
    apply_snapshot, preview = AsyncMock(), AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_apply_snapshot", apply_snapshot)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_run_preview", preview)
    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router)
    # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_db] = lambda: db
    # 准备 application.dependency_overrides[api.require_admin_or_enter…，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.require_admin_or_enterprise_owner] = lambda: SimpleNamespace(
        enterprise_id=7, is_admin=lambda: False
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        # 根据 endpoint == 'workspace' 选择对应业务分支。
        if endpoint == "workspace":
            # 调用 put 获取 response，供后续业务分支继续处理。
            response = await client.put(
                f"/api/v1/content-safety/{endpoint}",
                json={"workspace": snapshot, "expected_draft_revision": 0, "comment": "synthetic"},
            )
        # 根据 endpoint == 'previews/files' 选择对应业务分支。
        elif endpoint == "previews/files":
            # 调用 post 获取 response，供后续业务分支继续处理。
            response = await client.post(
                f"/api/v1/content-safety/{endpoint}", files={"file": ("test.txt", b"ordinary", "text/plain")}
            )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 post 获取 response，供后续业务分支继续处理。
            response = await client.post(
                f"/api/v1/content-safety/{endpoint}",
                json={"expected_active_version": 2, "target_version": 1, "content": "ordinary", "comment": "synthetic"},
            )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["error_code"] == "CONTENT_DEFAULT_ACTION_INVALID"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert active.active_version == 2 and active.draft_snapshot == snapshot
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    apply_snapshot.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    preview.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    db.commit.assert_not_awaited()


# 业务意图：通过真实错误响应验证新增错误码的双语翻译。
@pytest.mark.parametrize("lang", ["zh-CN", "en"])
@pytest.mark.parametrize(
    "code",
    [
        "CONTENT_DEFAULT_ACTION_INVALID",
        "CONTENT_RULE_ACTION_INVALID",
        "CONTENT_DEFAULT_ACTION_INVALID",
        "CONTENT_MASK_CONFIGURATION_INVALID",
    ],
)
def test_action_configuration_errors_are_translated(lang: str, code: str) -> None:
    """通过真实错误响应验证新增错误码的双语翻译。"""
    # 调用 loads 获取 payload，供后续业务分支继续处理。
    payload = json.loads(error(code, 400, lang=lang).body)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["message"] != code and payload["data"]["error_code"] == code


# 业务意图：实际发布到内存数据库，经预览、网关、事件查询及回滚验证完整链路。
@pytest.mark.parametrize("stage", ["input", "output"])
async def test_publish_preview_gateway_and_history_agree(
    event_db: AsyncSession, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    """实际发布到内存数据库，经预览、网关、事件查询及回滚验证完整链路。"""
    # 调用 connection 获取 connection，供后续业务分支继续处理。
    connection = await event_db.connection()
    # 调用 run_sync 完成当前阶段的外部交互或状态处理。
    await connection.run_sync(lambda conn: conn.connection.create_function("CHAR_LENGTH", 1, len))
    # 调用 count 获取 event_ids，供后续业务分支继续处理。
    event_ids = count(1)

    # 业务意图：SQLite 不自增 BIGINT，仅在测试会话补齐事件 ID。
    @sqlalchemy_event.listens_for(event_db.sync_session, "before_flush")
    def assign_event_ids(session, _context, _instances) -> None:
        """SQLite 不自增 BIGINT，仅在测试会话补齐事件 ID。"""
        # 遍历 session.new，逐项执行当前集合的处理逻辑。
        for row in session.new:
            # 根据 isinstance(row, ContentValidationEvent) and row.id is None 选择对应业务分支。
            if isinstance(row, ContentValidationEvent) and row.id is None:
                # 调用 next 获取 row.id，供后续业务分支继续处理。
                row.id = next(event_ids)

    # 遍历 (ContentSafetyPolicy, ContentDetectionRule, MaskingRule, CelRule, Conte…，逐项执行当前集合的处理逻辑。
    for model in (ContentSafetyPolicy, ContentDetectionRule, MaskingRule, CelRule, ContentSafetyProviderConfig):
        # 调用 run_sync 完成当前阶段的外部交互或状态处理。
        await connection.run_sync(model.__table__.create)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_publish_invalidation", AsyncMock(return_value=None))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_audit", AsyncMock())
    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(enterprise_id=7, is_admin=lambda: False)
    # 准备 content，作为当前流程的中间状态或输出数据。
    content = {"messages": [{"content": "SYNTHETIC_SECRET"}]}
    # 准备 snapshot，作为当前流程的中间状态或输出数据。
    snapshot = {
        "policy": {"enabled": True, "output_validation_enabled": True, "default_action": "block"},
        "detection_rules": [
            {
                "name": "follow-default",
                "description": "",
                "rule_type": "keyword",
                "pattern": "SYNTHETIC_SECRET",
                "scope": "both",
                "action": "inherit",
                "replacement": "[MASKED]",
                "category": "",
                "severity": "high",
                "priority": 0,
                "enabled": True,
            }
        ],
    }
    # 遍历 enumerate(('block', 'log', 'warn'), start=1)，逐项执行当前集合的处理逻辑。
    for version, action in enumerate(("block", "log", "warn"), start=1):
        # 准备 snapshot['policy']['default_action']，作为当前流程的中间状态或输出数据。
        snapshot["policy"]["default_action"] = action
        # 调用 update_workspace 获取 saved，供后续业务分支继续处理。
        saved = await api.update_workspace(
            api.WorkspaceUpdate(expected_draft_revision=version - 1, workspace=snapshot, comment="synthetic change"),
            event_db,
            user,
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert saved.status_code == 200
        # 调用 publish_workspace 获取 published，供后续业务分支继续处理。
        published = await api.publish_workspace(
            api.PublishRequest(expected_active_version=version - 1, comment="synthetic publish"),
            f"test-{version}",
            event_db,
            user,
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert published.status_code == 200
        # 调用 preview_text 获取 preview，供后续业务分支继续处理。
        preview = await api.preview_text(
            api.TextPreviewRequest(stage=stage, policy_version="active", content=content), event_db, user
        )
        # 准备 preview_data，作为当前流程的中间状态或输出数据。
        preview_data = json.loads(preview.body)["data"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert preview_data["action"] == action
        # 根据 action == 'block' 选择对应业务分支。
        if action == "block":
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with pytest.raises(safety.ContentSafetyRejectedError):
                # 调用 validate 完成当前阶段的外部交互或状态处理。
                await validate(event_db, content, stage=stage)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 validate 获取 delivered，供后续业务分支继续处理。
            delivered = await validate(event_db, content, stage=stage)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert delivered == preview_data["masked_content"]
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await event_db.commit()
    # 准备 events，作为当前流程的中间状态或输出数据。
    events = (await query_events(event_db, admin=False, params={})).json()["data"]["items"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item["action"] for item in events] == ["warn", "log", "block"]
    # 遍历 zip(events, ('warn', 'log', 'block'), (3, 2, 1), strict=True)，逐项执行当前集合的处理逻辑。
    for event, action, version in zip(events, ("warn", "log", "block"), (3, 2, 1), strict=True):
        # 准备 finding，作为当前流程的中间状态或输出数据。
        finding = event["matched_rules"][0]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (finding["effective_action"], finding["policy_default_action"], finding["policy_version"]) == (
            action,
            action,
            version,
        )
    # 调用 rollback_workspace 获取 rollback，供后续业务分支继续处理。
    rollback = await api.rollback_workspace(
        api.RollbackRequest(expected_active_version=3, target_version=1, comment="synthetic rollback"), event_db, user
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rollback.status_code == 200
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(safety.ContentSafetyRejectedError):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(event_db, content, stage=stage)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 list 获取 recorded，供后续业务分支继续处理。
    recorded = list((await event_db.scalars(select(ContentValidationEvent).order_by(ContentValidationEvent.id))).all())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert recorded[-1].metadata_json["matched_rules"][0]["policy_version"] == 4
    # 保证内部不变量成立，避免无效状态继续传播。
    assert recorded[0].metadata_json["matched_rules"][0]["policy_default_action"] == "block"
