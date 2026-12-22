"""覆盖测试模块 test be08 background helpers 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_background_helpers 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_background_helpers 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_be08_background_helpers 使用标准接口完成其职责
from decimal import Decimal

# 装配 socket 依赖，使 test_be08_background_helpers 使用标准接口完成其职责
import socket

# 装配 SimpleNamespace 依赖，使 test_be08_background_helpers 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_be08_background_helpers 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.alerting，避免在本模块复制其规则
from app.domains.alerting import transports

# 复用真实实现 app.domains.alerting.transports，避免在本模块复制其规则
from app.domains.alerting.transports import validate_notification_host as _validate_notification_host

# 复用真实实现 app.domains.background_runtime，避免在本模块复制其规则
from app.domains.background_runtime import (
    _cost_measures,
    _hash,
    _hour,
    _next_run,
    _schedule_period,
    _schedule_scope_id,
    _schedule_usage_conditions,
    _signed,
    _usage_measures,
)


# 调用 replace 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 9, 0, tzinfo=UTC).replace(tzinfo=None)


# 业务意图：为测试场景构造 方法 _record 所需的输入、状态或替身。
def _record(kind="usage", **changes):
    """为测试场景构造 方法 _record 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        # 后台成本查询必须携带明确租户，不能依赖请求上下文。
        "id": 1,
        "enterprise_id": 7,
        "accounting_kind": kind,
        "request_count": 1,
        "input_tokens": 10,
        "output_tokens": 5,
        "cache_read_tokens": 2,
        "cache_creation_tokens": 1,
        "reasoning_tokens": 3,
        "quota_eq_amount": Decimal("1.25"),
        "routing_snapshot": {},
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：验证 方法 test_background_measure_schedule_and_scope_helpers 覆盖的业务场景、约束条件和异常边界。
def test_background_measure_schedule_and_scope_helpers() -> None:
    """验证 方法 test_background_measure_schedule_and_scope_helpers 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _hour(NOW.replace(minute=59, second=5)) == NOW
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _hash({"b": 2, "a": 1}) == _hash({"a": 1, "b": 2})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _signed(_record(), 2) == Decimal("2")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _signed(_record("reversal"), 2) == Decimal("-2")
    # 调用 _usage_measures 获取 measures，供后续业务分支继续处理。
    measures = _usage_measures([_record(), _record("reversal", output_tokens=2)])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert measures["request_count"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert measures["input_tokens"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert measures["output_tokens"] == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert measures["total_tokens"] == 3

    # 调用 SimpleNamespace 获取 schedule，供后续业务分支继续处理。
    schedule = SimpleNamespace(
        # Calendar scheduling now reads the persisted timezone and anchor metadata.
        frequency="daily",
        timezone="UTC",
        schedule_spec={},
        next_run_at=NOW - timedelta(days=2),
        last_run_at=NOW - timedelta(days=1),
        enterprise_id=7,
        scope_type="provider",
        scope_key="provider:3",
        filter_spec={"client_type": "openai", "ignored": 1, "stream": None},
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _next_run(schedule, NOW) == NOW + timedelta(days=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _schedule_period(schedule, NOW) == (NOW - timedelta(days=1), NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _schedule_scope_id(schedule) == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(_schedule_usage_conditions(schedule, NOW - timedelta(days=1), NOW)) == 5
    # 准备 schedule.scope_key，作为当前流程的中间状态或输出数据。
    schedule.scope_key = "department:3"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="export_scope_key_invalid"):
        # 调用 _schedule_scope_id 完成当前阶段的外部交互或状态处理。
        _schedule_scope_id(schedule)


# 业务意图：验证 方法 test_delivery_error_classification 覆盖的业务场景、约束条件和异常边界。
def test_delivery_error_classification() -> None:
    """验证 方法 test_delivery_error_classification 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Request 获取 request，供后续业务分支继续处理。
    request = httpx.Request("GET", "https://example.test")
    # 调用 Response 获取 response，供后续业务分支继续处理。
    response = httpx.Response(503, request=request)
    # 准备 cases，作为当前流程的中间状态或输出数据。
    cases = [
        (ValueError("notification_bad"), "notification_bad"),
        (httpx.ReadTimeout("timeout", request=request), "notification_timeout"),
        (httpx.HTTPStatusError("bad", request=request, response=response), "notification_http_503"),
        (httpx.ConnectError("bad", request=request), "notification_http_error"),
        (OSError("bad"), "notification_smtp_error"),
        (RuntimeError("bad"), "notification_delivery_error"),
    ]
    # 遍历 cases，逐项执行当前集合的处理逻辑。
    for error, code in cases:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert transports.delivery_failure_code(error) == code


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.rows，作为当前流程的中间状态或输出数据。
        self.rows = rows

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _Result(self.rows)


# 业务意图：验证 方法 test_cost_measures_zero_single_and_currency_mismatch 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_cost_measures_zero_single_and_currency_mismatch() -> None:
    """验证 方法 test_cost_measures_zero_single_and_currency_mismatch 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await _cost_measures(_Session(), []))["recognized_base_cost"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await _cost_measures(_Session([]), [_record()]))["base_currency"] is None
    # 调用 _cost_measures 获取 measured，供后续业务分支继续处理。
    measured = await _cost_measures(_Session([(1, "USD", Decimal("3.5"), Decimal("2"))]), [_record()])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert measured == {
        "recognized_base_cost": Decimal("3.5"),
        "statement_confirmed_base_cost": Decimal("2"),
        "base_currency": "USD",
    }
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="actual_cost_base_currency_mismatch"):
        # 调用 _cost_measures 完成当前阶段的外部交互或状态处理。
        await _cost_measures(_Session([(1, "USD", 1, 0), (1, "EUR", 1, 0)]), [_record()])


# 业务意图：验证 方法 test_notification_host_resolution_failures 覆盖的业务场景、约束条件和异常边界。
def test_notification_host_resolution_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_notification_host_resolution_failures 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(transports.settings, "NOTIFICATION_ALLOWED_HOSTS", "hooks.example.com")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        transports.socket,
        "getaddrinfo",
        lambda *_a, **_k: [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("8.8.8.8", 0))],
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _validate_notification_host("HOOKS.EXAMPLE.COM.") == "hooks.example.com"

    # 业务意图：为测试场景构造 方法 unavailable 所需的输入、状态或替身。
    def unavailable(*_args, **_kwargs):
        """为测试场景构造 方法 unavailable 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise socket.gaierror

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(transports.socket, "getaddrinfo", unavailable)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="notification_host_unresolvable"):
        # 调用 _validate_notification_host 完成当前阶段的外部交互或状态处理。
        _validate_notification_host("hooks.example.com")


# 业务意图：封装测试场景使用的类型 _WebhookResponse 状态、数据或协议替身。
class _WebhookResponse:
    """封装测试场景使用的类型 _WebhookResponse 状态、数据或协议替身。"""

    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code = 202

    # 业务意图：为测试场景构造 方法 raise_for_status 所需的输入、状态或替身。
    def raise_for_status(self):
        """为测试场景构造 方法 raise_for_status 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：封装测试场景使用的类型 _WebhookClient 状态、数据或协议替身。
class _WebhookClient:
    """封装测试场景使用的类型 _WebhookClient 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, **_kwargs):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.headers，作为当前流程的中间状态或输出数据。
        self.headers = None

    # 业务意图：为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。
    async def __aenter__(self):
        """为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。
    async def __aexit__(self, *_args):
        """为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False

    # 业务意图：为测试场景构造 方法 post 所需的输入、状态或替身。
    async def post(self, _url, *, content, headers):
        """为测试场景构造 方法 post 所需的输入、状态或替身。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert content and headers["X-Notification-Signature"].startswith("sha256=")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _WebhookResponse()


# 业务意图：验证 方法 test_webhook_and_smtp_delivery_paths 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_webhook_and_smtp_delivery_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_webhook_and_smtp_delivery_paths 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(transports, "validate_notification_host", lambda host: host)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(transports.httpx, "AsyncClient", _WebhookClient)
    # 调用 transports.deliver_webhook 获取 result，供后续业务分支继续处理。
    result = await transports.deliver_webhook({"url": "https://hooks.example.com/notify"}, {"event": "opened"}, "secret")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == {"transport": "https", "status_code": 202}
    # 遍历 (None, 'http://hooks.example.com', 'https://user@hooks.example.com')，逐项执行当前集合的处理逻辑。
    for url in (None, "http://hooks.example.com", "https://user@hooks.example.com"):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(ValueError, match="notification_webhook_url_invalid"):
            # 调用 transports.deliver_webhook 完成当前阶段的外部交互或状态处理。
            await transports.deliver_webhook({"url": url}, {}, "secret")

    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls = []

    # 业务意图：为测试场景构造 方法 inline 所需的输入、状态或替身。
    async def inline(function):
        """为测试场景构造 方法 inline 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        calls.append(function)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(transports.asyncio, "to_thread", inline)
    # 调用 transports.deliver_smtp 获取 smtp，供后续业务分支继续处理。
    smtp = await transports.deliver_smtp(
        {
            "host": "smtp.example.com",
            "username": "user",
            "sender": "from@example.com",
            "recipient": "to@example.com",
            "port": 465,
        },
        {"event": "opened"},
        "password",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert smtp["accepted"] and len(calls) == 1
    # 遍历 ({}, {'host': 'h', 'username': 'u', 'sender': 's', 'recipient': 'r', 'p…，逐项执行当前集合的处理逻辑。
    for config in (
        {},
        {"host": "h", "username": "u", "sender": "s", "recipient": "r", "port": "bad"},
        {"host": "h", "username": "u", "sender": "s", "recipient": "r", "port": 0},
    ):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(ValueError, match="notification_smtp_config_invalid"):
            # 调用 transports.deliver_smtp 完成当前阶段的外部交互或状态处理。
            await transports.deliver_smtp(config, {}, "password")
