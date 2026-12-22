"""Account-local overdraft, frozen policy, API permissions and retained liabilities."""

# 装配 replace 依赖，使 test_enterprise_overdraft 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime, timedelta 依赖，使 test_enterprise_overdraft 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_enterprise_overdraft 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_enterprise_overdraft 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_enterprise_overdraft 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 装配 pytest 依赖，使 test_enterprise_overdraft 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import ledger as ledger_module

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import overdraft_api

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError, QuotaTransactionEventCode, SettlementInstruction

# 复用真实实现 app.domains.governance.overdraft，避免在本模块复制其规则
from app.domains.governance.overdraft import (
    OverdraftPolicy,
    OverdraftPolicyWrite,
    OverdraftSettings,
    account_view,
    freeze_policy,
    policy_from_config,
    snapshot_limit,
)

# 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import (
    InMemoryProviderCapRepository,
    ProviderCapExceededError,
    ProviderCapReservationService,
)

# 复用真实实现 test.unit.test_governance_runtime，避免在本模块复制其规则
from test.unit.test_governance_runtime import _authorization, _funded_key_store

# 复用真实实现 test.unit.test_provider_cap_runtime，避免在本模块复制其规则
from test.unit.test_provider_cap_runtime import _command, _published


# 为 NOW 捕获时间基准，后续时间比较复用这一时点
NOW = datetime.now(UTC)


# 定义函数 cycle，接收 base
def cycle(base="1000", **values):
    # 将 SimpleNamespace、values、Decimal、base、NOW 交还调用方，作为 cycle 的处理结果
    return SimpleNamespace(
        id=11,
        status="active",
        credited_quota_eq=Decimal(base),
        period_start=NOW - timedelta(days=1),
        period_end=NOW + timedelta(days=1),
        **values,
    )


# 定义函数 policy，封装此处处理步骤
def policy(**values):
    # 将 OverdraftPolicy、values 交还调用方，作为 policy 的处理结果
    return OverdraftPolicy(**{"enabled": True, "ratio": "0.1", "max_quota_eq": "80", "version": 1, **values})


# 验证 limit_uses_minimum_of_cycle_grant_and_absolute_cap 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "base,ratio,maximum,expected",
    [("1000", "0.1", "80", "80"), ("100", "0.1", "80", "10"), ("1", "0.00000001", "80", "0.00000001")],
)
def test_limit_uses_minimum_of_cycle_grant_and_absolute_cap(base, ratio, maximum, expected):
    # 为 limit_uses_minimum_of_cycle_grant_and_absolute_cap 准备 snapshot 场景数据
    snapshot = freeze_policy(policy(ratio=ratio, max_quota_eq=maximum), cycle(base), now=NOW)
    # 核对 snapshot_limit、snapshot、Decimal、expected 满足 limit_uses_minimum_of_cycle_grant_and_absolute_cap 的预期契约
    assert snapshot_limit(snapshot, 11) == Decimal(expected)
    # 核对 isinstance、str、snapshot 满足 limit_uses_minimum_of_cycle_grant_and_absolute_cap 的预期契约
    assert isinstance(snapshot["ratio"], str)


# 验证 invalid_configuration_is_rejected 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "values",
    [
        {"enabled": True, "ratio": "0"},
        {"ratio": "NaN"},
        {"ratio": "Infinity"},
        {"ratio": "-1"},
        {"max_quota_eq": "0"},
        {"warning_ratio": "0"},
        {"warning_ratio": "1.01"},
        {"enabled": "true"},
    ],
)
def test_invalid_configuration_is_rejected(values):
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_configuration_is_rejected 通过
    with pytest.raises(ValueError):
        # 调用 OverdraftSettings 完成 test_invalid_configuration_is_rejected 此阶段的边界操作
        OverdraftSettings(**values)


# 验证 no_cycle_or_disabled_has_no_credit_and_corrupt_policy_fails_closed 场景，使用独立测试输入和断言
def test_no_cycle_or_disabled_has_no_credit_and_corrupt_policy_fails_closed():
    # 核对 freeze_policy、policy、NOW 满足 no_cycle_or_disabled_has_no_credit_and_corrupt_policy_fails_closed 的预期契约
    assert freeze_policy(policy(), None, now=NOW)["limit_quota_eq"] == "0.000000000000"
    # 核对 snapshot_limit 满足 no_cycle_or_disabled_has_no_credit_and_corrupt_policy_fails_closed 的预期契约
    assert snapshot_limit(None, 11) == 0
    # 核对 policy_from_config(…).enabled、policy_from_config 满足 no_cycle_or_disabled_has_no_credit_and_corrupt_policy_fail…
    assert not policy_from_config({"account_health": {"enabled": True}}).enabled
    # 核对 Decimal、freeze_policy、OverdraftPolicy、cycle 满足 no_cycle_or_disabled_has_no_credit_and_corrupt_policy_fails_clo…
    assert Decimal(freeze_policy(OverdraftPolicy(), cycle())["limit_quota_eq"]) == 0
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 no_cycle_or_disabled_has_no_credit_and_corrupt_policy_fails_closed 通过
    with pytest.raises(ValueError):
        # 调用 policy_from_config 完成 test_no_cycle_or_disabled_has_no_credit_and_corrupt_policy_fails_closed 此阶段的边界操作
        policy_from_config({"overdraft": {"enabled": True, "ratio": "NaN"}})
    # 为 no_cycle_or_disabled_has_no_credit_and_corrupt_policy_fails_closed 准备 snapshot 场景数据
    snapshot = freeze_policy(policy(), cycle())
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 no_cycle_or_disabled_has_no_credit_and_corrupt_policy_fails_closed 通过
    with pytest.raises(GovernanceError, match="invalid frozen"):
        # 调用 snapshot_limit 完成 test_no_cycle_or_disabled_has_no_credit_and_corrupt_policy_fails_closed 此阶段的边界操作
        snapshot_limit(snapshot, 12)


# 验证 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 场景，使用独立测试输入和断言
async def test_account_atomic_budget_and_actual_overrun_remain_full_ledger_facts():
    # 为 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 准备 (repo, ledger) 场景数据
    repo, ledger = await _funded_key_store("20")
    # 为 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 准备 frozen 场景数据
    frozen = freeze_policy(policy(), cycle())
    # 为 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 准备 auth 场景数据
    auth = replace(_authorization(estimate="70", quota_cycle_id=11), estimate_snapshot={"overdraft": frozen})
    # 为 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 准备 first 场景数据
    first = await ledger.create_reservation(auth)
    # 核对 first、ledger.create_reservation、auth 满足 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 的预期契约
    assert await ledger.create_reservation(auth) is first
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 通过
    with pytest.raises(GovernanceError, match="insufficient"):
        # 等待 ledger.create_reservation 完成 test_account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 此阶段的边界…
        await ledger.create_reservation(replace(auth, request_id="other", estimated_quota_eq=Decimal("31")))
    # 等待 ledger.settle 完成 test_account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 此阶段的边界操作
    await ledger.settle(
        1,
        SettlementInstruction(
            reservation_id=first.id,
            usage_record_id=501,
            quota_eq_amount=Decimal("130"),
            final_attempt=True,
            occurred_at=NOW,
        ),
    )
    # 为 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 准备 projection 场景数据
    projection = await repo.projection(1, 3)
    # 核对 projection.available_quota_eq、Decimal 满足 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 的预期…
    assert projection.available_quota_eq == Decimal("-110")
    # 核对 projection.reserved_quota_eq 满足 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 的预期契约
    assert projection.reserved_quota_eq == 0
    # 核对 Decimal、ledger.rebuild_projection 满足 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 的预期契约
    assert (await ledger.rebuild_projection(1, 3))["available_quota_eq"] == Decimal("-110")
    # 为 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 准备 view 场景数据
    view = account_view(projection, frozen)
    # 核对 Decimal、view 满足 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 的预期契约
    assert Decimal(view["actual_overdraft_quota_eq"]) == 110
    # 核对 view 满足 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 的预期契约
    assert view["warning"] and view["limit_exceeded"]
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 通过
    with pytest.raises(GovernanceError):
        # 等待 ledger.create_reservation 完成 test_account_atomic_budget_and_actual_overrun_remain_full_ledger_facts 此阶段的边界…
        await ledger.create_reservation(replace(auth, request_id="after-overrun", estimated_quota_eq=Decimal("1")))


# 验证 pending_liability_is_rebuildable_idempotent_and_not_released 场景，使用独立测试输入和断言
async def test_pending_liability_is_rebuildable_idempotent_and_not_released(monkeypatch):
    # 为 pending_liability_is_rebuildable_idempotent_and_not_released 准备 (repo, ledger) 场景数据
    repo, ledger = await _funded_key_store("20")
    # 为 pending_liability_is_rebuildable_idempotent_and_not_released 准备 reservation 场景数据
    reservation = await ledger.create_reservation(_authorization(estimate="10"))
    # 为 pending_liability_is_rebuildable_idempotent_and_not_released 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(ledger_module, "SqlAlchemyGovernanceRepository", lambda session: repo)
    # 核对 ledger_module.retain_pending_liability、reservation、NOW、Decimal 满足 pending_liability_is_rebuildable_idempotent_…
    assert await ledger_module.retain_pending_liability(None, reservation, Decimal("30"), NOW) == 20
    # 核对 ledger_module.retain_pending_liability、reservation、NOW、Decimal 满足 pending_liability_is_rebuildable_idempotent_…
    assert await ledger_module.retain_pending_liability(None, reservation, Decimal("30"), NOW) == 0
    # 核对 reservation.remaining_reserved_quota_eq 满足 pending_liability_is_rebuildable_idempotent_and_not_released 的预期契约
    assert reservation.remaining_reserved_quota_eq == 30
    # 核对 ledger.rebuild_projection 满足 pending_liability_is_rebuildable_idempotent_and_not_released 的预期契约
    assert (await ledger.rebuild_projection(1, 3))["available_quota_eq"] == -10
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 pending_liability_is_rebuildable_idempotent_and_not_released 通过
    with pytest.raises(GovernanceError, match="cannot be released"):
        # 等待 ledger.release_reservation 完成 test_pending_liability_is_rebuildable_idempotent_and_not_released 此阶段的边界操作
        await ledger.release_reservation(enterprise_id=1, reservation_id=reservation.id, reason="expired", expired=True)
    # 调用 monkeypatch.undo 完成 test_pending_liability_is_rebuildable_idempotent_and_not_released 此阶段的边界操作
    monkeypatch.undo()
    # 等待 ledger.settle 完成 test_pending_liability_is_rebuildable_idempotent_and_not_released 此阶段的边界操作
    await ledger.settle(
        1,
        SettlementInstruction(
            reservation_id=reservation.id,
            usage_record_id=501,
            quota_eq_amount=Decimal("30"),
            final_attempt=True,
            occurred_at=NOW,
        ),
    )
    # 核对 ledger.rebuild_projection 满足 pending_liability_is_rebuildable_idempotent_and_not_released 的预期契约
    assert (await ledger.rebuild_projection(1, 3))["available_quota_eq"] == -10
    # 核对 reservation.estimate_snapshot 满足 pending_liability_is_rebuildable_idempotent_and_not_released 的预期契约
    assert not reservation.estimate_snapshot["pending_settlement"]


# 验证 default_provider_cap_tracks_policy_edits_without_relaxing_explicit_cap 场景，使用独立测试输入和断言
async def test_default_provider_cap_tracks_policy_edits_without_relaxing_explicit_cap():
    # 为 default_provider_cap_tracks_policy_edits_without_relaxing_explicit_cap 准备 service 场景数据
    service = ProviderCapReservationService(InMemoryProviderCapRepository())
    # 为 default_provider_cap_tracks_policy_edits_without_relaxing_explicit_cap 准备 first 场景数据
    first = replace(_command(None, "one", "105"), default_overdraft_quota_eq=Decimal("10"))
    # 为 default_provider_cap_tracks_policy_edits_without_relaxing_explicit_cap 准备 row 场景数据
    row = await service.reserve(first)
    # 核对 row.effective_cap_quota_eq_snapshot 满足 default_provider_cap_tracks_policy_edits_without_relaxing_explicit_cap …
    assert row.effective_cap_quota_eq_snapshot == 110
    # 核对 row、service.reserve、first 满足 default_provider_cap_tracks_policy_edits_without_relaxing_explicit_cap 的预期契约
    assert await service.reserve(first) == row
    # Lower/disable headroom blocks new work, it does not invalidate accepted facts.
    with pytest.raises(ProviderCapExceededError):
        # 等待 service.reserve 完成 test_default_provider_cap_tracks_policy_edits_without_relaxing_explicit_cap 此阶段的边界操作
        await service.reserve(replace(_command(None, "two", "1"), default_overdraft_quota_eq=Decimal("0")))
    # 等待 service.reserve 完成 test_default_provider_cap_tracks_policy_edits_without_relaxing_explicit_cap 此阶段的边界操作
    await service.reserve(replace(_command(None, "three", "10"), default_overdraft_quota_eq=Decimal("20")))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 default_provider_cap_tracks_policy_edits_without_relaxing_explicit_cap 通过
    with pytest.raises(ProviderCapExceededError):
        # 等待 ProviderCapReservationService(…).reserve 完成 test_default_provider_cap_tracks_policy_edits_without_relaxing…
        await ProviderCapReservationService(InMemoryProviderCapRepository()).reserve(
            replace(_command(_published(), "hard", "70"), default_overdraft_quota_eq=Decimal("1000"))
        )


# 验证 settings_require_owner_and_explicit_admin_scope 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "role,requested,status",
    [("member", None, 403), ("finance_admin", None, 403), ("enterprise_owner", 2, 403), ("admin", None, 400)],
)
async def test_settings_require_owner_and_explicit_admin_scope(role, requested, status):
    # 为 settings_require_owner_and_explicit_admin_scope 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock())
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 settings_require_owner_and_explicit_admin_scope 通过
    with pytest.raises(HTTPException) as error:
        # 等待 overdraft_api._enterprise 完成 test_settings_require_owner_and_explicit_admin_scope 此阶段的边界操作
        await overdraft_api._enterprise(db, SimpleNamespace(role=role, enterprise_id=1), requested, write=True)
    # 核对 error.value.status_code、status 满足 settings_require_owner_and_explicit_admin_scope 的预期契约
    assert error.value.status_code == status
    # 核对 settings_require_owner_and_explicit_admin_scope 的调用或失败契约，防止仅返回成功而漏验副作用
    db.scalar.assert_not_awaited()


# 验证 save_preserves_health_and_other_keys_and_rejects_stale_version 场景，使用独立测试输入和断言
async def test_save_preserves_health_and_other_keys_and_rejects_stale_version(monkeypatch):
    # 为 save_preserves_health_and_other_keys_and_rejects_stale_version 准备 enterprise 场景数据
    enterprise = SimpleNamespace(id=1, config={"account_health": {"version": 7}, "branding": {"title": "Private"}})
    # 为 save_preserves_health_and_other_keys_and_rejects_stale_version 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(return_value=enterprise), commit=AsyncMock(), rollback=AsyncMock())
    # 为 save_preserves_health_and_other_keys_and_rejects_stale_version 准备 actor 场景数据
    actor = SimpleNamespace(id=5, role="enterprise_owner", enterprise_id=1)
    # 为 save_preserves_health_and_other_keys_and_rejects_stale_version 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(overdraft_api.AuditService, "log", AsyncMock())
    # 为 save_preserves_health_and_other_keys_and_rejects_stale_version 准备 body 场景数据
    body = OverdraftPolicyWrite(expected_version=0, settings=OverdraftSettings(enabled=True))
    # 等待 overdraft_api.save_overdraft_policy 完成 test_save_preserves_health_and_other_keys_and_rejects_stale_version 此阶段…
    await overdraft_api.save_overdraft_policy(body, None, db, actor)
    # 核对 enterprise.config 满足 save_preserves_health_and_other_keys_and_rejects_stale_version 的预期契约
    assert enterprise.config["account_health"] == {"version": 7}
    # 核对 enterprise.config 满足 save_preserves_health_and_other_keys_and_rejects_stale_version 的预期契约
    assert enterprise.config["branding"] == {"title": "Private"}
    # 核对 enterprise.config 满足 save_preserves_health_and_other_keys_and_rejects_stale_version 的预期契约
    assert enterprise.config["overdraft"]["version"] == 1
    # 核对 isinstance、str、enterprise.config 满足 save_preserves_health_and_other_keys_and_rejects_stale_version 的预期契约
    assert isinstance(enterprise.config["overdraft"]["ratio"], str)
    # 为 save_preserves_health_and_other_keys_and_rejects_stale_version 准备 statement 场景数据
    statement = db.scalar.call_args.args[0]
    # 核对 statement._for_update_arg 满足 save_preserves_health_and_other_keys_and_rejects_stale_version 的预期契约
    assert statement._for_update_arg is not None
    # 核对 statement.get_execution_options 满足 save_preserves_health_and_other_keys_and_rejects_stale_version 的预期契约
    assert statement.get_execution_options()["populate_existing"] is True
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 save_preserves_health_and_other_keys_and_rejects_stale_version 通过
    with pytest.raises(HTTPException) as failure:
        # 等待 overdraft_api.save_overdraft_policy 完成 test_save_preserves_health_and_other_keys_and_rejects_stale_version…
        await overdraft_api.save_overdraft_policy(body, None, db, actor)
    # 核对 failure.value.status_code 满足 save_preserves_health_and_other_keys_and_rejects_stale_version 的预期契约
    assert failure.value.status_code == 409
    # 核对 save_preserves_health_and_other_keys_and_rejects_stale_version 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_awaited_once()


# 验证 incomplete_stored_policy_is_not_treated_as_initial_form_defaults 场景，使用独立测试输入和断言
@pytest.mark.parametrize("raw", [{}, {"enabled": True}, OverdraftPolicy().model_dump(mode="json")])
def test_incomplete_stored_policy_is_not_treated_as_initial_form_defaults(raw):
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 incomplete_stored_policy_is_not_treated_as_initial_form_defaults 通过
    with pytest.raises(ValueError):
        # 调用 policy_from_config 完成 test_incomplete_stored_policy_is_not_treated_as_initial_form_defaults 此阶段的边界操作
        policy_from_config({"overdraft": raw})


# 验证 overdraft_headroom_cannot_be_reclaimed_as_funded_quota 场景，使用独立测试输入和断言
async def test_overdraft_headroom_cannot_be_reclaimed_as_funded_quota():
    # 为 overdraft_headroom_cannot_be_reclaimed_as_funded_quota 准备 (repo, ledger) 场景数据
    repo, ledger = await _funded_key_store("20")
    # 为 overdraft_headroom_cannot_be_reclaimed_as_funded_quota 准备 frozen 场景数据
    frozen = freeze_policy(policy(), cycle())
    # 等待 ledger.create_reservation 完成 test_overdraft_headroom_cannot_be_reclaimed_as_funded_quota 此阶段的边界操作
    await ledger.create_reservation(
        replace(_authorization(estimate="70", quota_cycle_id=11), estimate_snapshot={"overdraft": frozen})
    )
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 overdraft_headroom_cannot_be_reclaimed_as_funded_quota 通过
    with pytest.raises(GovernanceError, match="insufficient"):
        # 等待 ledger.post_transaction 完成 test_overdraft_headroom_cannot_be_reclaimed_as_funded_quota 此阶段的边界操作
        await ledger.post_transaction(
            enterprise_id=1,
            transaction_type="reclaim",
            event_code=QuotaTransactionEventCode.OPERATOR_QUOTA_RECLAIM,
            quota_eq_amount="1",
            idempotency_key="no-transfer-of-credit-line",
            source_quota_account_id=3,
            target_quota_account_id=2,
        )
    # 核对 Await.available_quota_eq、repo.projection 满足 overdraft_headroom_cannot_be_reclaimed_as_funded_quota 的预期契约
    assert (await repo.projection(1, 3)).available_quota_eq == -50
