"""BUG-27: final actions retain warnings without changing individual findings or AND semantics."""

# 模块说明：实现 test_content_safety_action_merge 的职责、边界和可观察行为。

# 装配 json 依赖，使 test_content_safety_action_merge 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_action_merge 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_content_safety_action_merge 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_action_merge 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import evaluate, policy, rule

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


# Explicit expected outcomes: rule actions use OR; provider AND combines successful block votes first.
ACTION_PAIRS = (
    ("allow", "allow", "allow", "allow"),
    ("allow", "log", "log", "log"),
    ("allow", "warn", "warn", "warn"),
    ("allow", "block", "block", "log"),
    ("log", "allow", "log", "log"),
    ("log", "log", "log", "log"),
    ("log", "warn", "warn", "warn"),
    ("log", "block", "block", "log"),
    ("warn", "allow", "warn", "warn"),
    ("warn", "log", "warn", "warn"),
    ("warn", "warn", "warn", "warn"),
    ("warn", "block", "block", "warn"),
    ("block", "allow", "block", "log"),
    ("block", "log", "block", "log"),
    ("block", "warn", "block", "warn"),
    ("block", "block", "block", "block"),
)


# 业务意图：Cover rule ordering, inherited defaults, mask fallback and each finding's actual action.
@pytest.mark.parametrize("sources", [("regex", "regex"), ("regex", "cel"), ("cel", "cel")])
@pytest.mark.parametrize("left,right,expected,_and", ACTION_PAIRS)
@pytest.mark.parametrize("inherit", [False, True])
@pytest.mark.parametrize("masked", [False, True])
async def test_rule_actions_merge_without_rewriting_findings(
    sources: tuple[str, str], left: str, right: str, expected: str, _and: str, inherit: bool, masked: bool
) -> None:
    """Cover rule ordering, inherited defaults, mask fallback and each finding's actual action."""
    # 准备 rules，作为当前流程的中间状态或输出数据。
    rules: dict[str, list[SimpleNamespace]] = {"regex": [], "cel": []}
    # 遍历 enumerate(zip(sources, (left, right), strict=True), start=1)，逐项执行当前集合的处理逻辑。
    for index, (source, action) in enumerate(zip(sources, (left, right), strict=True), start=1):
        # 调用 rule 获取 detector，供后续业务分支继续处理。
        detector = rule(index, "synthetic", "inherit" if inherit and index == 1 else action)
        # 准备 detector.name，作为当前流程的中间状态或输出数据。
        detector.name = f"rule-{index}"
        # 准备 detector.expression，作为当前流程的中间状态或输出数据。
        detector.expression = 'content.contains("synthetic")'
        # 调用 append 完成当前阶段的外部交互或状态处理。
        rules[source].append(detector)
    # 调用 SimpleNamespace 获取 mask，供后续业务分支继续处理。
    mask = SimpleNamespace(
        id=7,
        name="pre-mask",
        rule_type="keyword",
        pattern="secret",
        replacement="[MASKED]",
        mask_mode="full",
    )
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "synthetic secret",
        stage="input",
        active_policy=policy(cel_enabled=True, default_action=left, active_version=9),
        detection=tuple(rules["regex"]),
        cel=tuple(rules["cel"]),
        masking=(mask,) if masked else (),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == ("mask" if masked and expected == "allow" else expected)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.decision == ("rejected" if expected == "block" else "allowed")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.output == ("synthetic [MASKED]" if masked else "synthetic secret")
    # 准备 findings，作为当前流程的中间状态或输出数据。
    findings = [item for item in result.matched_rules if item["source"] != "mask"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item["effective_action"] for item in findings] == ([left] if left == "block" else [left, right])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert findings[0]["action_source"] == ("policy_default" if inherit else "rule")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert findings[0]["action"] == ("inherit" if inherit else left)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert findings[0]["policy_version"] == 9
    # 根据 len(findings) == 2 选择对应业务分支。
    if len(findings) == 2:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert findings[1]["action_source"] == "rule" and findings[1]["action"] == right


# 业务意图：Exercise real cloud HTTP/local parsing, OR short circuit, AND voting and unchanged evidence.
@pytest.mark.parametrize("local", [False, True])
@pytest.mark.parametrize("strategy", ["or", "and"])
@pytest.mark.parametrize("left,right,expected_or,expected_and", ACTION_PAIRS)
async def test_service_actions_merge_after_block_votes(
    monkeypatch: pytest.MonkeyPatch,
    local: bool,
    strategy: str,
    left: str,
    right: str,
    expected_or: str,
    expected_and: str,
) -> None:
    """Exercise real cloud HTTP/local parsing, OR short circuit, AND voting and unchanged evidence."""
    # 准备 called，作为当前流程的中间状态或输出数据。
    called: list[int] = []

    # 业务意图：Return the assigned decision from each observed cloud request.
    def response(request: httpx.Request) -> httpx.Response:
        """Return the assigned decision from each observed cloud request."""
        # 调用 int 获取 identifier，供后续业务分支继续处理。
        identifier = int(request.url.path[1:])
        # 调用 append 完成当前阶段的外部交互或状态处理。
        called.append(identifier)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": left if identifier == 7 else right})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 调用 local_adapter 获取 adapter，供后续业务分支继续处理。
    adapter = local_adapter(monkeypatch, {"response": json.dumps({"decision": right})})
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(local=local, configs=[cloud_config(7)] if local else [cloud_config(7), cloud_config(8)])
    # 准备 session.scalar_value.cloud_combine_strategy，作为当前流程的中间状态或输出数据。
    session.scalar_value.cloud_combine_strategy = strategy
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session)
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = expected_or if strategy == "or" else expected_and
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == expected and event.decision == ("rejected" if expected == "block" else "allowed")
    # 准备 stopped，作为当前流程的中间状态或输出数据。
    stopped = left == "block" and strategy == "or"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert called == ([7] if local or stopped else [7, 8])
    # 准备 local_request，作为当前流程的中间状态或输出数据。
    local_request = adapter.client.request
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(local_request, AsyncMock)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert local_request.await_count == int(local and not stopped)
    # 准备 attempts，作为当前流程的中间状态或输出数据。
    attempts = [
        *event.provider_response_json["attempts"],
        *(event.llm_response_json or {}).get("attempts", []),
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item["result"]["decision"] for item in attempts] == ([left] if stopped else [left, right])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item["status"] == "success" for item in attempts)


# 业务意图：Actual preview routes retain inherited warnings even when later local review returns log.
@pytest.mark.parametrize("endpoint", ["text", "files"])
@pytest.mark.parametrize("version", ["active", "draft"])
@pytest.mark.parametrize("default", ["warn", "log"])
async def test_preview_keeps_selected_default_action(
    monkeypatch: pytest.MonkeyPatch, endpoint: str, version: str, default: str
) -> None:
    """Actual preview routes retain inherited warnings even when later local review returns log."""
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, {"response": '{"decision":"log"}'})
    # 准备 versions，作为当前流程的中间状态或输出数据。
    versions = []
    # 遍历 ('active', 'draft')，逐项执行当前集合的处理逻辑。
    for name in ("active", "draft"):
        # 调用 snapshot 获取 value，供后续业务分支继续处理。
        value = snapshot(name, default_action=default if name == version else "block")
        # 准备 value['detection_rules']，作为当前流程的中间状态或输出数据。
        value["detection_rules"] = [
            {
                "name": "inherited",
                "rule_type": "keyword",
                "pattern": "synthetic",
                "scope": "input",
                "action": "inherit",
                "severity": "high",
                "enabled": True,
            }
        ]
        # 调用 append 完成当前阶段的外部交互或状态处理。
        versions.append(api._clean_workspace(value))
    # 调用 preview 获取 response，供后续业务分支继续处理。
    response = await preview(monkeypatch, endpoint, version, versions[0], versions[1])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 result，作为当前流程的中间状态或输出数据。
    result = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["action"] == default and result["decision"] == "allowed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert any(path.startswith("regex:") for path in result["matched_paths"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert next(item for item in result["coverage"]["detectors"] if item["source"] == "regex")["rules_checked"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["masked_content"] == "synthetic input"
