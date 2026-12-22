"""Common quota polling keeps cooldown and cross-process lease protections."""

# 装配 UTC, datetime, timedelta 依赖，使 test_quota_query_poll_guard 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 SimpleNamespace 依赖，使 test_quota_query_poll_guard 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_quota_query_poll_guard 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_quota_query_poll_guard 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import worker

# 复用真实实现 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import QuotaFetchReason


# All guard scenarios are isolated asynchronous calls without database or HTTP traffic.
pytestmark = pytest.mark.asyncio
# 为 quota_query_poll_guard 准备 NOW 场景数据
NOW = datetime(2026, 9, 17, 12, tzinfo=UTC)


# 业务意图：定时采集在冷却期间被拒绝，到期后可以执行。
async def test_scheduled_poll_guard_uses_row_locks_and_cannot_bypass_cooldown(monkeypatch):
    """定时采集在冷却期间被拒绝，到期后可以执行。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "utc_now", lambda: NOW)
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=4, scope_key="enterprise:7", manual_status="enabled")
    # 调用 SimpleNamespace 获取 state，供后续业务分支继续处理。
    state = SimpleNamespace(
        next_poll_at=(NOW + timedelta(minutes=15)).replace(tzinfo=None), lease_owner=None, lease_expires_at=None
    )
    # 调用 SimpleNamespace 获取 db，供后续业务分支继续处理。
    db = SimpleNamespace(scalar=AsyncMock(side_effect=[account, state]))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(worker.AccountQuotaRuntimeError, match="quota_source_poll_throttled"):
        # 调用 _guard_quota_poll 完成当前阶段的外部交互或状态处理。
        await worker._guard_quota_poll(db, account, reason=QuotaFetchReason.SCHEDULED, lease_owner=None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(call.args[0]._for_update_arg is not None for call in db.scalar.await_args_list)
    # 调用 replace 获取 state.next_poll_at，供后续业务分支继续处理。
    state.next_poll_at = NOW.replace(tzinfo=None)
    # 调用 AsyncMock 获取 db.scalar，供后续业务分支继续处理。
    db.scalar = AsyncMock(side_effect=[account, state])
    # 调用 _guard_quota_poll 完成当前阶段的外部交互或状态处理。
    await worker._guard_quota_poll(db, account, reason=QuotaFetchReason.SCHEDULED, lease_owner=None)


# 业务意图：人工查询立即执行，但不覆盖后台正在运行的同账号查询。
@pytest.mark.parametrize("reason", [QuotaFetchReason.MANUAL, QuotaFetchReason.CONNECTION_TEST])
async def test_interactive_poll_ignores_cooldown_but_preserves_active_lease(
    monkeypatch: pytest.MonkeyPatch,
    reason: QuotaFetchReason,
) -> None:
    """人工查询立即执行，但不覆盖后台正在运行的同账号查询。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "utc_now", lambda: NOW)
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=4, scope_key="enterprise:7", manual_status="enabled")
    # 调用 SimpleNamespace 获取 state，供后续业务分支继续处理。
    state = SimpleNamespace(
        next_poll_at=(NOW + timedelta(hours=2)).replace(tzinfo=None),
        lease_owner=None,
        lease_expires_at=None,
    )
    # 调用 SimpleNamespace 获取 db，供后续业务分支继续处理。
    db = SimpleNamespace(scalar=AsyncMock(side_effect=[account, state]))
    # 调用 _guard_quota_poll 完成当前阶段的外部交互或状态处理。
    await worker._guard_quota_poll(db, account, reason=reason, lease_owner=None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(call.args[0]._for_update_arg is not None for call in db.scalar.await_args_list)
    # 准备 state.lease_owner，作为当前流程的中间状态或输出数据。
    state.lease_owner = "scheduled-worker"
    # 调用 replace 获取 state.lease_expires_at，供后续业务分支继续处理。
    state.lease_expires_at = (NOW + timedelta(seconds=30)).replace(tzinfo=None)
    # 调用 AsyncMock 获取 db.scalar，供后续业务分支继续处理。
    db.scalar = AsyncMock(side_effect=[account, state])
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(worker.AccountQuotaRuntimeError, match="quota_source_poll_in_progress") as caught:
        # 调用 _guard_quota_poll 完成当前阶段的外部交互或状态处理。
        await worker._guard_quota_poll(db, account, reason=reason, lease_owner=None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value.status_code == 409
    # 调用 replace 获取 state.lease_expires_at，供后续业务分支继续处理。
    state.lease_expires_at = NOW.replace(tzinfo=None)
    # 调用 AsyncMock 获取 db.scalar，供后续业务分支继续处理。
    db.scalar = AsyncMock(side_effect=[account, state])
    # 调用 _guard_quota_poll 完成当前阶段的外部交互或状态处理。
    await worker._guard_quota_poll(db, account, reason=reason, lease_owner=None)


# 业务意图：跳过定时冷却不会使禁用或凭据不可用的账号重新参与采集。
@pytest.mark.parametrize("reason", [QuotaFetchReason.MANUAL, QuotaFetchReason.CONNECTION_TEST])
@pytest.mark.parametrize("status", ["disabled", "reauth_required", "credential_unreadable"])
async def test_interactive_poll_preserves_account_status_guard(
    reason: QuotaFetchReason,
    status: str,
) -> None:
    """跳过定时冷却不会使禁用或凭据不可用的账号重新参与采集。"""
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=4, scope_key="enterprise:7", manual_status=status)
    # 调用 SimpleNamespace 获取 db，供后续业务分支继续处理。
    db = SimpleNamespace(scalar=AsyncMock(return_value=account))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(worker.AccountQuotaRuntimeError, match="quota_source_account_disabled"):
        # 调用 _guard_quota_poll 完成当前阶段的外部交互或状态处理。
        await worker._guard_quota_poll(db, account, reason=reason, lease_owner=None)
