"""覆盖测试模块 test be08 alerting integrations api 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_alerting_integrations_api 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 hashlib 依赖，使 test_be08_alerting_integrations_api 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 test_be08_alerting_integrations_api 使用标准接口完成其职责
import hmac

# 装配 json 依赖，使 test_be08_alerting_integrations_api 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_be08_alerting_integrations_api 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_alerting_integrations_api 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_alerting_integrations_api 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_be08_alerting_integrations_api 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.domains.alerting，避免在本模块复制其规则
from app.domains.alerting import api as alerting

# 复用真实实现 app.domains.alerting.evaluators，避免在本模块复制其规则
from app.domains.alerting.evaluators import compare_value

# 复用真实实现 app.domains.alerting.scenarios，避免在本模块复制其规则
from app.domains.alerting.scenarios import (
    normalize_scenario_settings,
    require_scenario,
)

# 复用真实实现 app.domains.alerting.schemas，避免在本模块复制其规则
from app.domains.alerting.schemas import RecipientBindingInput

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import api as integrations

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session, request, user


# 业务意图：封装测试场景使用的类型 _SequenceSession 状态、数据或协议替身。
class _SequenceSession(Session):
    """封装测试场景使用的类型 _SequenceSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, scalars=(), responses=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(responses)
        # 调用 list 获取 self.scalars，供后续业务分支继续处理。
        self.scalars = list(scalars)

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalars.pop(0) if self.scalars else None


# 业务意图：为测试场景构造 方法 _webhook 所需的输入、状态或替身。
def _webhook(payload, signature="", source="127.0.0.1"):
    """为测试场景构造 方法 _webhook 所需的输入、状态或替身。"""
    # 准备 raw，作为当前流程的中间状态或输出数据。
    raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    # 准备 sent，作为当前流程的中间状态或输出数据。
    sent = False

    # 业务意图：为测试场景构造 方法 receive 所需的输入、状态或替身。
    async def receive():
        """为测试场景构造 方法 receive 所需的输入、状态或替身。"""
        # 明确当前作用域对外部状态的读写边界。
        nonlocal sent
        # 根据 sent 选择对应业务分支。
        if sent:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {"type": "http.disconnect"}
        # 准备 sent，作为当前流程的中间状态或输出数据。
        sent = True
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"type": "http.request", "body": raw, "more_body": False}

    # 调用 Request 获取 value，供后续业务分支继续处理。
    value = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/",
            "headers": [(b"x-oa-signature", signature.encode())],
            "client": (source, 1234),
        },
        receive,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：验证 方法 test_enterprise_alert_templates_are_builtin_and_custom_scenarios_are_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_enterprise_alert_templates_are_builtin_and_custom_scenarios_are_closed() -> None:
    """验证 方法 test_enterprise_alert_templates_are_builtin_and_custom_scenarios_are_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 list_scenarios 获取 listed，供后续业务分支继续处理。
    listed = await alerting.list_scenarios(request(), 7, user("admin"))
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = json.loads(listed.body)["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert listed.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(payload["items"]) == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["custom_scenarios_supported"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {item["code"] for item in payload["items"]} >= {
        "business_quota_low",
        "financial_budget_threshold",
        "provider_credential_reauth",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item["evaluation_status"] == "ready" for item in payload["items"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item["setting_fields"] for item in payload["items"])
    # 调用 next 获取 quota，供后续业务分支继续处理。
    quota = next(item for item in payload["items"] if item["code"] == "business_quota_low")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {field["key"] for field in quota["setting_fields"]} == {
        "operator",
        "threshold_percent",
        "scope_types",
    }


# 业务意图：验证 方法 test_enterprise_alert_template_settings_are_option_backed_and_strict 覆盖的业务场景、约束条件和异常边界。
def test_enterprise_alert_template_settings_are_option_backed_and_strict() -> None:
    """验证 方法 test_enterprise_alert_template_settings_are_option_backed_and_strict 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 require_scenario 获取 scenario，供后续业务分支继续处理。
    scenario = require_scenario("business_quota_low")
    # 调用 normalize_scenario_settings 获取 settings，供后续业务分支继续处理。
    settings = normalize_scenario_settings(
        scenario,
        {"operator": "lt", "threshold_percent": 15, "scope_types": ["enterprise"]},
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert settings == {
        "operator": "lt",
        "threshold_percent": 15,
        "scope_types": ["enterprise"],
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert normalize_scenario_settings(scenario, {"threshold_percent": 17})["threshold_percent"] == 17
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="threshold_percent"):
        # 调用 normalize_scenario_settings 完成当前阶段的外部交互或状态处理。
        normalize_scenario_settings(scenario, {"threshold_percent": 101})
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="unsupported"):
        # 调用 normalize_scenario_settings 完成当前阶段的外部交互或状态处理。
        normalize_scenario_settings(scenario, {"expression": "anything"})


# 业务意图：验证 方法 test_enterprise_alert_comparison_supports_all_template_operators 覆盖的业务场景、约束条件和异常边界。
def test_enterprise_alert_comparison_supports_all_template_operators() -> None:
    """验证 方法 test_enterprise_alert_comparison_supports_all_template_operators 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compare_value(9, "lt", 10)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compare_value(10, "lte", 10)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compare_value(10, "eq", 10)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compare_value(10, "gte", 10)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compare_value(11, "gt", 10)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not compare_value(10, "unknown", 10)


# 业务意图：验证 方法 test_email_alert_recipient_requires_enterprise_user_email 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_email_alert_recipient_requires_enterprise_user_email() -> None:
    """验证 方法 test_email_alert_recipient_requires_enterprise_user_email 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 smtp_channel，供后续业务分支继续处理。
    smtp_channel = SimpleNamespace(id=31)
    # 调用 RecipientBindingInput 获取 email_binding，供后续业务分支继续处理。
    email_binding = RecipientBindingInput(
        channel_type="email",
        notification_channel_id=31,
        user_ids=[17],
    )
    # 调用 SimpleNamespace 获取 missing_email，供后续业务分支继续处理。
    missing_email = SimpleNamespace(
        id=17,
        enterprise_id=7,
        username="no-mail",
        email="",
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApiBoundaryError) as captured:
        # 调用 _validated_recipients 完成当前阶段的外部交互或状态处理。
        await alerting._validated_recipients(
            Session([Result([missing_email]), Result([smtp_channel])]),
            enterprise_id=7,
            bindings=[email_binding],
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "alert_recipient_email_missing"

    # 调用 SimpleNamespace 获取 configured，供后续业务分支继续处理。
    configured = SimpleNamespace(
        id=17,
        enterprise_id=7,
        username="mail-ready",
        email="mail-ready@example.test",
    )
    # 调用 _validated_recipients 获取 (rows, channels)，供后续业务分支继续处理。
    rows, channels = await alerting._validated_recipients(
        Session([Result([configured]), Result([smtp_channel])]),
        enterprise_id=7,
        bindings=[email_binding],
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rows == [(email_binding, configured)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert channels == {31: smtp_channel}


# 业务意图：验证 方法 test_alert_inbox_is_scoped_to_authenticated_enterprise_user 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_alert_inbox_is_scoped_to_authenticated_enterprise_user(monkeypatch) -> None:
    """验证 方法 test_alert_inbox_is_scoped_to_authenticated_enterprise_user 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("employee")
    # 准备 current.id，作为当前流程的中间状态或输出数据。
    current.id = 17
    # 调用 SimpleNamespace 获取 item，供后续业务分支继续处理。
    item = SimpleNamespace(id=4, is_read=False, read_at=None)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        alerting,
        "public_model",
        lambda value: {"id": value.id, "is_read": value.is_read},
    )
    # 调用 list_inbox 获取 listed，供后续业务分支继续处理。
    listed = await alerting.list_inbox(
        request(),
        False,
        1,
        20,
        Session([Result([item])], scalar=1),
        current,
    )
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = json.loads(listed.body)["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert listed.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["total"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["unread"] == 1

    # 调用 _SequenceSession 获取 db，供后续业务分支继续处理。
    db = _SequenceSession(scalars=[item])
    # 调用 mark_inbox_read 获取 marked，供后续业务分支继续处理。
    marked = await alerting.mark_inbox_read(4, request(), db, current)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert marked.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item.is_read is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item.read_at is not None


# 业务意图：验证 方法 test_oa_offboard_security_rejections 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_oa_offboard_security_rejections(monkeypatch) -> None:
    """验证 方法 test_oa_offboard_security_rejections 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 config，供后续业务分支继续处理。
    config = SimpleNamespace(
        id=1,
        is_active=True,
        credential_id=2,
        enterprise_id=7,
        allowed_ips=["127.0.0.0/24"],
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await integrations.oa_offboard(1, _webhook({}), _SequenceSession())).status_code == 404
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(integrations, "get_client_ip", lambda _request: "10.0.0.1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await integrations.oa_offboard(1, _webhook({}), _SequenceSession(scalars=[config]))).status_code == 403

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(integrations, "get_client_ip", lambda _request: "127.0.0.1")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(integrations, "read_configuration_secret", AsyncMock(return_value="secret"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await integrations.oa_offboard(1, _webhook({}), _SequenceSession(scalars=[config]))).status_code == 401
    # 准备 raw，作为当前流程的中间状态或输出数据。
    raw = b"not-json"
    # 调用 hexdigest 获取 signature，供后续业务分支继续处理。
    signature = hmac.new(b"secret", raw, hashlib.sha256).hexdigest()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await integrations.oa_offboard(
            1,
            _webhook(raw, "sha256=" + signature),
            _SequenceSession(scalars=[config]),
        )
    ).status_code == 400


# The real MySQL suite owns ledger/retry assertions; this test protects the HTTP outcome contract.
@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "http_status"), [("success", 200), ("draining", 409)])
async def test_oa_offboard_commits_domain_outcome_before_reply(
    monkeypatch: pytest.MonkeyPatch, status: str, http_status: int
) -> None:
    """Signed callbacks commit valid progress and expose a retryable drain explicitly."""
    # Keep raw-byte signing and config checks real while isolating the domain result.
    payload = {"event_id": "event-1", "email": "user@example.test", "reason": "left"}
    # 为 oa_offboard_commits_domain_outcome_before_reply 准备 raw 场景数据
    raw = json.dumps(payload).encode()
    # 为 oa_offboard_commits_domain_outcome_before_reply 准备 signature 场景数据
    signature = hmac.new(b"secret", raw, hashlib.sha256).hexdigest()
    # 为 oa_offboard_commits_domain_outcome_before_reply 准备 config 场景数据
    config = SimpleNamespace(credential_id=2, enterprise_id=7, allowed_ips=["127.0.0.1"])
    # 为 oa_offboard_commits_domain_outcome_before_reply 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrations, "get_client_ip", lambda _request: "127.0.0.1")
    # 为 oa_offboard_commits_domain_outcome_before_reply 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrations, "read_configuration_secret", AsyncMock(return_value="secret"))
    # 为 oa_offboard_commits_domain_outcome_before_reply 准备 log 场景数据
    log = SimpleNamespace(status=status, to_dict=lambda: {"id": 4, "status": status})
    # 为 oa_offboard_commits_domain_outcome_before_reply 准备 process 场景数据
    process = AsyncMock(return_value=log)
    # 为 oa_offboard_commits_domain_outcome_before_reply 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrations, "process_offboard", process)
    # 为 oa_offboard_commits_domain_outcome_before_reply 准备 db 场景数据
    db = _SequenceSession(scalars=[config])
    # 为 oa_offboard_commits_domain_outcome_before_reply 准备 db.refresh 场景数据
    db.refresh = AsyncMock()
    # 保留 response 的实际执行结果，供 oa_offboard_commits_domain_outcome_before_reply 核对行为
    response = await integrations.oa_offboard(1, _webhook(payload, "sha256=" + signature), db)
    # A retryable response is sent only after the valid domain outcome was committed.
    assert response.status_code == http_status and db.commits == 1
    # 核对 oa_offboard_commits_domain_outcome_before_reply 的调用或失败契约，防止仅返回成功而漏验副作用
    process.assert_awaited_once_with(db, enterprise_id=7, payload=payload, source_ip="127.0.0.1")
    # 依据 status 区分处理路径，保证 test_oa_offboard_commits_domain_outcome_before_reply 只执行适用分支
    if status == "draining":
        # 为 oa_offboard_commits_domain_outcome_before_reply 准备 data 场景数据
        data = json.loads(response.body)["data"]
        # 核对 data 满足 oa_offboard_commits_domain_outcome_before_reply 的预期契约
        assert data["error_code"] == "OA_OFFBOARD_DRAINING" and data["retryable"] is True
        # 核对 response.headers 满足 oa_offboard_commits_domain_outcome_before_reply 的预期契约
        assert response.headers["Retry-After"] == "5"
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 json.loads、response.body 满足 oa_offboard_commits_domain_outcome_before_reply 的预期契约
        assert json.loads(response.body)["data"]["id"] == 4


# 业务意图：OA 空/坏名单整单拒绝；合法命中仍需验签，拒绝不得进入用户回收。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("allowed_ips", "source", "status"),
    [
        (None, "127.0.0.1", 403),
        ([], "127.0.0.1", 403),
        ("127.0.0.1", "127.0.0.1", 403),
        (["broken", "127.0.0.0/24"], "127.0.0.1", 403),
        (["127.0.0.0/24", "broken"], "127.0.0.1", 403),
        (["127.0.0.0/24", None], "127.0.0.1", 403),
        (["127.0.0.0/24", 1], "127.0.0.1", 403),
        (["127.0.0.0/24", " "], "127.0.0.1", 403),
        (["127.0.0.0/24"], "invalid", 403),
        (["127.0.0.0/24"], "", 403),
        (["127.0.0.0/24"], None, 403),
        (["127.0.0.0/24"], "127.0.1.0", 403),
        (["::/0"], "127.0.0.1", 403),
        ([" 127.0.0.129/24 "], "127.0.0.0", 401),
        (["127.0.0.0/24"], "127.0.0.255", 401),
        (["2001:db8::/32"], "2001:db8::1", 401),
    ],
)
async def test_oa_ip_gate_precedes_signature_and_revocation(monkeypatch, allowed_ips, source, status) -> None:
    """OA 空/坏名单整单拒绝；合法命中仍需验签，拒绝不得进入用户回收。"""
    # 调用 SimpleNamespace 获取 config，供后续业务分支继续处理。
    config = SimpleNamespace(credential_id=2, enterprise_id=7, allowed_ips=allowed_ips)
    # 调用 AsyncMock 获取 secret，供后续业务分支继续处理。
    secret = AsyncMock(return_value="secret")
    # 调用 AsyncMock 获取 reclaim，供后续业务分支继续处理。
    reclaim = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(integrations, "read_configuration_secret", secret)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    # 来源校验失败必须在整个离职领域编排之前退出。
    monkeypatch.setattr(integrations, "process_offboard", reclaim)
    # 调用 _webhook 获取 callback，供后续业务分支继续处理。
    callback = _webhook({}, source=source)
    # 根据 source is None 选择对应业务分支。
    if source is None:
        # 调用 pop 完成当前阶段的外部交互或状态处理。
        callback.scope.pop("client")
    # 调用 _SequenceSession 获取 db，供后续业务分支继续处理。
    db = _SequenceSession(scalars=[config])
    # 调用 oa_offboard 获取 response，供后续业务分支继续处理。
    response = await integrations.oa_offboard(1, callback, db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == status
    # 准备 expected_code，作为当前流程的中间状态或输出数据。
    expected_code = "OA_SOURCE_IP_DENIED" if status == 403 else "OA_SIGNATURE_INVALID"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json.loads(response.body)["data"]["error_code"] == expected_code
    # 根据 status == 403 选择对应业务分支。
    if status == 403:
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        secret.assert_not_awaited()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
        secret.assert_awaited_once()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    reclaim.assert_not_awaited()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert db.added == []
