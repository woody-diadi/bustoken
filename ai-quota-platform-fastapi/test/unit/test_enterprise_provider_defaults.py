"""Enterprise preset isolation, safe Go schedules, previews and client sessions."""

# 模块说明：实现 test_enterprise_provider_defaults 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 test_enterprise_provider_defaults 使用标准接口完成其职责
import asyncio

# 装配 datetime, timedelta 依赖，使 test_enterprise_provider_defaults 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 test_enterprise_provider_defaults 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_enterprise_provider_defaults 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_enterprise_provider_defaults 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_enterprise_provider_defaults 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_enterprise_provider_defaults 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.client_context，避免在本模块复制其规则
from app.domains.accounting.client_context import (
    coding_client_headers,
    conversation_key_hash,
    forwarding_context,
)

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api

# 复用真实实现 app.domains.supply.enterprise_initialization，避免在本模块复制其规则
from app.domains.supply.enterprise_initialization import ensure_enterprise_providers

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountQuotaWindow,
    Provider,
    ProviderQuotaSource,
)

# 复用真实实现 app.domains.supply.quota_runtime.source，避免在本模块复制其规则
from app.domains.supply.quota_runtime.source import QuotaSourceValidator

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import request, user


# 业务意图：Each creation receives six copies; retrying initialization preserves tenant edits.
@pytest.mark.asyncio
async def test_new_enterprise_gets_independent_presets_without_overwriting_edits(monkeypatch):
    """Each creation receives six copies; retrying initialization preserves tenant edits."""

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import enterprise_initialization as initialization

    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = []
    # 准备 counter，作为当前流程的中间状态或输出数据。
    counter = 100

    # 验证 flush 场景，覆盖预期结果与失败语义。
    async def flush():
        # 明确当前作用域对外部状态的读写边界。
        nonlocal counter
        # 遍历 rows，逐项执行当前集合的处理逻辑。
        for row in rows:
            # 根据 row.id is None 选择对应业务分支。
            if row.id is None:
                # 准备 counter，作为当前流程的中间状态或输出数据。
                counter += 1
                # 准备 row.id，作为当前流程的中间状态或输出数据。
                row.id = counter

    # 验证 scalars 场景，覆盖预期结果与失败语义。
    async def scalars(statement):
        # 准备 owner，作为当前流程的中间状态或输出数据。
        owner = statement.compile().params["enterprise_id_1"]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(
            all=lambda: [r.code for r in rows if isinstance(r, Provider) and r.enterprise_id == owner]
        )

    # 调用 SimpleNamespace 获取 db，供后续业务分支继续处理。
    db = SimpleNamespace(add=rows.append, flush=flush, scalars=scalars, scalar=AsyncMock(return_value=None))
    # 调用 AsyncMock 获取 pools，供后续业务分支继续处理。
    pools = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(initialization, "ensure_default_pool", pools)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await ensure_enterprise_providers(db, 11) == 6
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await ensure_enterprise_providers(db, 12) == 6
    # 调用 next 获取 first，供后续业务分支继续处理。
    first = next(r for r in rows if isinstance(r, Provider) and r.enterprise_id == 11 and r.code == "deepseek")
    # 调用 next 获取 other，供后续业务分支继续处理。
    other = next(r for r in rows if isinstance(r, Provider) and r.enterprise_id == 12 and r.code == "deepseek")
    # 准备 first.name，作为当前流程的中间状态或输出数据。
    first.name = "Tenant customization"
    # 调用 append 完成当前阶段的外部交互或状态处理。
    first.adapter_config["supported_protocols"].append("private-protocol")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert other.name == "DeepSeek" and other.adapter_config["supported_protocols"] == ["openai_chat"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.id != other.id and first.scope_key != other.scope_key
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await ensure_enterprise_providers(db, 11) == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.name == "Tenant customization"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert pools.await_count == 12
    # 准备 sources，作为当前流程的中间状态或输出数据。
    sources = [r for r in rows if isinstance(r, ProviderQuotaSource)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(sources) == 4 and all(not s.enabled and s.verified_at is None and s.is_default for s in sources)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {tuple(s.host_allowlist["hosts"]) for s in sources} == {("api.deepseek.com",), ("opencode.ai",)}


# 业务意图：A polling-only change does not disable an already verified account source.
@pytest.mark.asyncio
@pytest.mark.parametrize("interval", [900, 1800, 3600, 86400])
async def test_go_schedule_edit_preserves_connection_verification(monkeypatch, interval):
    """A polling-only change does not disable an already verified account source."""
    # 调用 _source_definition 获取 definition，供后续业务分支继续处理。
    definition = api._source_definition({"name": "Go", "preset_code": "opencode_go_usage"}, 2, 1)
    # 调用 validate_definition 完成当前阶段的外部交互或状态处理。
    await QuotaSourceValidator().validate(definition)
    # 准备 poll，作为当前流程的中间状态或输出数据。
    poll = definition.poll_policy
    # 调用 ProviderQuotaSource 获取 source，供后续业务分支继续处理。
    source = ProviderQuotaSource(
        id=3,
        provider_id=2,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_scope_key="enterprise:7",
        name="Go",
        resource_mode="quota_windows",
        acquisition_mode="active_http",
        auth_scheme="bearer_api_key",
        request_config={"method": "GET", "url": definition.request.url, "headers": dict(definition.request.headers)},
        response_mapping=dict(definition.response_mapping),
        host_allowlist={"hosts": ["opencode.ai"]},
        timeout_ms=10000,
        max_response_bytes=65536,
        poll_enabled=True,
        poll_interval_seconds=poll.interval_seconds,
        freshness_grace_seconds=poll.freshness_grace_seconds,
        failure_retry_min_seconds=poll.failure_retry_min_seconds,
        failure_retry_max_seconds=poll.failure_retry_max_seconds,
        jitter_ratio=Decimal(0),
        enabled=True,
        verification_status="verified",
        verified_at=datetime(2026, 9, 12),
        version=1,
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_quota_source", AsyncMock(return_value=source))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_quota_source_validator", lambda: QuotaSourceValidator())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_sync_source_poll_states", AsyncMock())
    # 此用例只验证轮询配置；版本竞争由真实数据库回归覆盖，替身显式提供 CAS 边界。
    advance_version = AsyncMock()
    # 为 go_schedule_edit_preserves_connection_verification 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api, "_advance_quota_source_version", advance_version)
    # 调用 SimpleNamespace 获取 db，供后续业务分支继续处理。
    db = SimpleNamespace(commit=AsyncMock(), refresh=AsyncMock(), rollback=AsyncMock())
    # 调用 update_quota_source 获取 result，供后续业务分支继续处理。
    result = await api.update_quota_source(
        3, request(), {"poll_policy": {"interval_seconds": interval}}, db, user("enterprise_owner")
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status_code == 200, json.loads(result.body)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source.poll_interval_seconds == interval
    # 仅改轮询周期也必须经过配置版本校验，不能绕过并发保护。
    advance_version.assert_awaited_once_with(db, source, 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source.enabled and source.verification_status == "verified" and source.verified_at == datetime(2026, 9, 12)


def test_raw_window_preview_preserves_values_after_upstream_reset():
    """A past reset does not clear the last observation or infer a new window."""
    # 列表保留真实零值、过去的 reset 与映射元数据，平台统计不再附加到窗口。
    observed = datetime(2026, 9, 12)
    # 为 raw_window_preview_preserves_values_after_upstream_reset 准备 window 场景数据
    window = AccountQuotaWindow(
        window_type="five_hour",
        native_resource_code="five_hour",
        observed_at=observed,
        reset_at=observed - timedelta(hours=1),
        utilization=Decimal("0"),
        attributes={"data_origin": "upstream", "reported_percent": 0},
    )
    # 为 raw_window_preview_preserves_values_after_upstream_reset 准备 preview 场景数据
    preview = api._quota_window_preview(window)
    # 核对 preview 满足 raw_window_preview_preserves_values_after_upstream_reset 的预期契约
    assert preview["attributes"]["reported_percent"] == 0
    # 核对 window.reset_at、datetime.fromisoformat(…).replace、datetime.fromi… 满足 raw_window_preview_preserves_values_after…
    assert datetime.fromisoformat(preview["reset_at"]).replace(tzinfo=None) == window.reset_at
    # 核对 preview 满足 raw_window_preview_preserves_values_after_upstream_reset 的预期契约
    assert "usage" not in preview and "current_cycle_reset_count" not in preview


# 业务意图：Concurrent clients retain their own sessions; context is reset after dispatch.
@pytest.mark.asyncio
async def test_coding_session_headers_are_isolated_and_do_not_forward_credentials():
    """Concurrent clients retain their own sessions; context is reset after dispatch."""
    # 调用 Event 获取 barrier，供后续业务分支继续处理。
    barrier = asyncio.Event()

    # 验证 run 场景，覆盖预期结果与失败语义。
    async def run(session):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with forwarding_context(
            {
                "user-agent": "qa-coding-agent/1.0",
                "x-opencode-session": session,
                "authorization": "secret",
                "cookie": "secret",
            }
        ):
            # 调用 wait 完成当前阶段的外部交互或状态处理。
            await barrier.wait()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            assert coding_client_headers(enterprise_id=7, request_id="r")["x-opencode-session"] == "bustoken-7-r"
            digest = conversation_key_hash({}, enterprise_id=7, access_key_id=11, protocol="openai_chat", model_id=3)
            assert digest is not None
            return coding_client_headers(enterprise_id=7, request_id="r", coding_session=f"bustoken-{digest.hex()}")

    # 准备 tasks，作为当前流程的中间状态或输出数据。
    tasks = [asyncio.create_task(run("session-a")), asyncio.create_task(run("session-b"))]
    # 调用 set 完成当前阶段的外部交互或状态处理。
    barrier.set()
    # 调用 gather 获取 results，供后续业务分支继续处理。
    results = await asyncio.gather(*tasks)
    assert len({r["x-opencode-session"] for r in results}) == 2
    assert all(r["x-opencode-session"].startswith("bustoken-") for r in results)
    assert all("session-" not in r["x-opencode-session"] for r in results)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(set(r) == {"user-agent", "x-opencode-session"} for r in results)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert coding_client_headers(enterprise_id=7, request_id="r")["x-opencode-session"] == "bustoken-7-r"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with forwarding_context({"x-opencode-session": "bad\r\nheader", "user-agent": "python-httpx/1"}):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert coding_client_headers(enterprise_id=7, request_id="r") == {
            "user-agent": "Bustoken-Coding-Gateway/1.0",
            "x-opencode-session": "bustoken-7-r",
        }
