"""Policy boundary, ordering, snapshot and enterprise-scope regression coverage."""

# 装配 asynccontextmanager 依赖，使 test_service_tier_policy 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 json 依赖，使 test_service_tier_policy 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_service_tier_policy 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_service_tier_policy 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 装配 pytest 依赖，使 test_service_tier_policy 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.service_tier_policy，避免在本模块复制其规则
from app.domains.accounting.service_tier_policy import (
    PolicyRule,
    PolicySnapshot,
    PolicyWrite,
    evaluate_policy,
    load_policy_snapshot,
    parse_client_tier,
)

# 复用真实实现 app.domains.accounting.service_tier_policy_api，避免在本模块复制其规则
from app.domains.accounting.service_tier_policy_api import _enterprise, _validate_users, put_service_tier_policy


# 定义函数 decide，接收 rules, payload
def decide(rules=(), payload=None, **kwargs):
    # 将 evaluate_policy、PolicySnapshot、parse_client_tier、kwar… 交还调用方，作为 decide 的处理结果
    return evaluate_policy(
        PolicySnapshot(7, tuple(rules)),
        parse_client_tier(payload or {}),
        user_id=12,
        account_type="apikey",
        outbound_model=kwargs.pop("model", "gpt-6"),
        **kwargs,
    )


# 验证 invalid_client_values 场景，使用独立测试输入和断言
@pytest.mark.parametrize("value", ["", "  ", False, 1, [], {}, "batch", "standard", "unknown"])
def test_invalid_client_values(value):
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 invalid_client_values 通过
    with pytest.raises(ValueError):
        # 调用 parse_client_tier 完成 test_invalid_client_values 此阶段的边界操作
        parse_client_tier({"service_tier": value})


# 验证 explicit_values_preserve_raw 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "value,expected",
    [
        (" FAST ", "priority"),
        (" Auto ", "auto"),
        ("scale", "scale"),
        ("ultrafast", "ultrafast"),
        ("default", "default"),
        ("flex", "flex"),
    ],
)
def test_explicit_values_preserve_raw(value, expected):
    # 为 explicit_values_preserve_raw 准备 client 场景数据
    client = parse_client_tier({"service_tier": value})
    # 核对 client.present、client.raw、client.normalized、value、expected 满足 explicit_values_preserve_raw 的预期契约
    assert (client.present, client.raw, client.normalized) == (True, value, expected)
    # 核对 decide(…).outgoing_tier、expected、decide、value 满足 explicit_values_preserve_raw 的预期契约
    assert decide(payload={"service_tier": value}).outgoing_tier == expected


# 验证 null_missing_and_all_never_inject 场景，使用独立测试输入和断言
def test_null_missing_and_all_never_inject():
    # 核对 parse_client_tier(…).present、parse_client_tier 满足 null_missing_and_all_never_inject 的预期契约
    assert not parse_client_tier({}).present
    # 核对 parse_client_tier(…).present、parse_client_tier 满足 null_missing_and_all_never_inject 的预期契约
    assert parse_client_tier({"service_tier": None}).present
    # 为 null_missing_and_all_never_inject 准备 rule 场景数据
    rule = PolicyRule(id="all", tier="all", action="force_priority")
    # 逐轮处理 此处限定的输入，使 test_null_missing_and_all_never_inject 按声明的范围推进
    for body in [{}, {"service_tier": None}]:
        # 保留 result 的实际执行结果，供 null_missing_and_all_never_inject 核对行为
        result = decide([rule], body)
        # 核对 result.rule_id 满足 null_missing_and_all_never_inject 的预期契约
        assert result.rule_id is None
        # 核对 result.outgoing_present 满足 null_missing_and_all_never_inject 的预期契约
        assert not result.outgoing_present
    # 核对 decide(…).outgoing_tier、decide、rule 满足 null_missing_and_all_never_inject 的预期契约
    assert decide([rule], {"service_tier": "default"}).outgoing_tier == "priority"


# 验证 missing_actions_and_non_openai 场景，使用独立测试输入和断言
@pytest.mark.parametrize("action", ["pass", "filter", "block", "force_priority"])
def test_missing_actions_and_non_openai(action):
    # 为 missing_actions_and_non_openai 准备 rule 场景数据
    rule = PolicyRule(id="missing", tier="missing", action=action)
    # 保留 result 的实际执行结果，供 missing_actions_and_non_openai 核对行为
    result = decide([rule])
    # 核对 result.outgoing_tier、action 满足 missing_actions_and_non_openai 的预期契约
    assert result.outgoing_tier == ("priority" if action == "force_priority" else None)
    # 核对 result.action、action 满足 missing_actions_and_non_openai 的预期契约
    assert result.action == ("force_priority" if action == "force_priority" else "pass")
    # 核对 decide(…).outgoing_tier、decide、rule 满足 missing_actions_and_non_openai 的预期契约
    assert decide([rule], is_openai=False).outgoing_tier is None


# 验证 user_priority_fallback_is_terminal_and_remote_model_used 场景，使用独立测试输入和断言
def test_user_priority_fallback_is_terminal_and_remote_model_used():
    # 为 user_priority_fallback_is_terminal_and_remote_model_used 准备 generic 场景数据
    generic = PolicyRule(id="generic", tier="priority", action="block")
    # 为 user_priority_fallback_is_terminal_and_remote_model_used 准备 scoped 场景数据
    scoped = PolicyRule(
        id="user",
        tier="priority",
        action="filter",
        user_ids=(12,),
        model_patterns=("remote/*",),
        fallback_action="pass",
    )
    # 为 user_priority_fallback_is_terminal_and_remote_model_used 准备 later 场景数据
    later = PolicyRule(id="later", tier="priority", action="block", user_ids=(12,))
    # 为 user_priority_fallback_is_terminal_and_remote_model_used 准备 payload 场景数据
    payload = {"service_tier": "fast"}
    # 保留 result 的实际执行结果，供 user_priority_fallback_is_terminal_and_remote_model_used 核对行为
    result = decide([generic, scoped, later], payload)
    # 核对 result.rule_id、result.action、result.matched_branch 满足 user_priority_fallback_is_terminal_and_remote_model_used…
    assert (result.rule_id, result.action, result.matched_branch) == ("user", "pass", "fallback")
    # 保留 result 的实际执行结果，供 user_priority_fallback_is_terminal_and_remote_model_used 核对行为
    result = decide([generic, scoped, later], payload, model="remote/gpt-pro")
    # 核对 result.action、result.outgoing_present 满足 user_priority_fallback_is_terminal_and_remote_model_used 的预期契约
    assert result.action == "filter" and not result.outgoing_present
    # 核对 result.policy_version 满足 user_priority_fallback_is_terminal_and_remote_model_used 的预期契约
    assert result.policy_version == 7


# 验证 account_scope_and_block_message 场景，使用独立测试输入和断言
def test_account_scope_and_block_message():
    # 为 account_scope_and_block_message 准备 oauth 场景数据
    oauth = PolicyRule(id="oauth", tier="all", action="block", account_type="oauth")
    # 为 account_scope_and_block_message 准备 block 场景数据
    block = PolicyRule(id="block", tier="priority", action="block", block_message="Fast disabled")
    # 保留 result 的实际执行结果，供 account_scope_and_block_message 核对行为
    result = decide([oauth, block], {"service_tier": "fast"})
    # 核对 result.rule_id、result.block_message 满足 account_scope_and_block_message 的预期契约
    assert result.rule_id == "block" and result.block_message == "Fast disabled"


# 验证 save_validation 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "change",
    [
        {"user_ids": [True]},
        {"user_ids": [-1]},
        {"model_patterns": ["bad[glob"]},
        {"action": "default"},
        {"client_user": 12},
    ],
)
def test_save_validation(change):
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 save_validation 通过
    with pytest.raises(ValueError):
        # 调用 PolicyRule.model_validate 完成 test_save_validation 此阶段的边界操作
        PolicyRule.model_validate({"id": "r", "tier": "all", "action": "pass", **change})


# 验证 failed_read_observable_pass 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_failed_read_observable_pass(caplog):
    # 定义 Session，集中描述该类型的数据与行为
    class Session:
        # 定义异步函数 begin_nested，接收 self
        @asynccontextmanager
        async def begin_nested(self):
            # 向调用方逐项交付 空值
            yield

        # 定义异步函数 scalar，接收 self, _
        async def scalar(self, _):
            # 终止 scalar 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("read unavailable")

    # 为 failed_read_observable_pass 准备 snapshot 场景数据
    snapshot = await load_policy_snapshot(Session(), 42)
    # 核对 snapshot.read_error、snapshot.rules 满足 failed_read_observable_pass 的预期契约
    assert snapshot.read_error and not snapshot.rules
    # 核对 caplog.text 满足 failed_read_observable_pass 的预期契约
    assert "service_tier_policy_read_failed" in caplog.text
    # 核对 decide(…).outgoing_tier、decide、snapshot.rules 满足 failed_read_observable_pass 的预期契约
    assert decide(snapshot.rules, {"service_tier": "fast"}).outgoing_tier == "priority"


# 验证 tenant_scope_and_foreign_rule_user_rejected 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_tenant_scope_and_foreign_rule_user_rejected():
    # 为 tenant_scope_and_foreign_rule_user_rejected 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(), scalars=AsyncMock(return_value=SimpleNamespace(all=lambda: [12])))
    # 为 tenant_scope_and_foreign_rule_user_rejected 准备 actor 场景数据
    actor = SimpleNamespace(is_admin=lambda: False, enterprise_id=7)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 tenant_scope_and_foreign_rule_user_rejected 通过
    with pytest.raises(HTTPException) as exc:
        # 等待 _enterprise 完成 test_tenant_scope_and_foreign_rule_user_rejected 此阶段的边界操作
        await _enterprise(db, actor, 8)
    # 核对 exc.value.status_code 满足 tenant_scope_and_foreign_rule_user_rejected 的预期契约
    assert exc.value.status_code == 403
    # 核对 tenant_scope_and_foreign_rule_user_rejected 的调用或失败契约，防止仅返回成功而漏验副作用
    db.scalar.assert_not_called()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 tenant_scope_and_foreign_rule_user_rejected 通过
    with pytest.raises(HTTPException):
        # 等待 _validate_users 完成 test_tenant_scope_and_foreign_rule_user_rejected 此阶段的边界操作
        await _validate_users(db, 7, [PolicyRule(id="r", tier="all", action="pass", user_ids=(12, 99))])


# 验证 version_conflict_never_writes 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_version_conflict_never_writes():
    # 为 version_conflict_never_writes 准备 company 场景数据
    company = SimpleNamespace(id=7, config={"other": True, "service_tier_policy": {"version": 3, "rules": []}})
    # 为 version_conflict_never_writes 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(return_value=company), commit=AsyncMock())
    # 为 version_conflict_never_writes 准备 actor 场景数据
    actor = SimpleNamespace(is_admin=lambda: False, enterprise_id=7)
    # 保留 result 的实际执行结果，供 version_conflict_never_writes 核对行为
    result = await put_service_tier_policy(PolicyWrite(expected_version=2, rules=[]), None, db, actor)
    # 核对 result.status_code 满足 version_conflict_never_writes 的预期契约
    assert result.status_code == 409
    # 核对 version_conflict_never_writes 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_not_called()
    # 核对 company.config 满足 version_conflict_never_writes 的预期契约
    assert company.config["service_tier_policy"]["version"] == 3


# 验证 save_audit_and_config_share_commit 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_save_audit_and_config_share_commit(monkeypatch):
    # 为 save_audit_and_config_share_commit 准备 company 场景数据
    company = SimpleNamespace(id=7, config={"other": True})
    # 为 save_audit_and_config_share_commit 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(return_value=company), commit=AsyncMock(), rollback=AsyncMock())
    # 为 save_audit_and_config_share_commit 准备 actor 场景数据
    actor = SimpleNamespace(id=12, is_admin=lambda: False, enterprise_id=7)
    # 为 save_audit_and_config_share_commit 准备 audit 场景数据
    audit = AsyncMock()
    # 为 save_audit_and_config_share_commit 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.accounting.service_tier_policy_api.AuditService.log", audit)
    # 保留 result 的实际执行结果，供 save_audit_and_config_share_commit 核对行为
    result = await put_service_tier_policy(PolicyWrite(expected_version=0, rules=[]), None, db, actor)
    # 核对 json.loads、result.body 满足 save_audit_and_config_share_commit 的预期契约
    assert json.loads(result.body)["data"]["version"] == 1
    # 核对 company.config 满足 save_audit_and_config_share_commit 的预期契约
    assert company.config["other"] is True
    # 核对 audit.await_args.kwargs 满足 save_audit_and_config_share_commit 的预期契约
    assert audit.await_args.kwargs["detail"]["before"]["version"] == 0
    # 核对 save_audit_and_config_share_commit 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_awaited_once()


# 验证 response_contract_snapshot_is_detached_and_immutable 场景，使用独立测试输入和断言
def test_response_contract_snapshot_is_detached_and_immutable():

    # 复用真实实现 app.domains.accounting.service_tier_policy，避免在本模块复制其规则
    from app.domains.accounting.service_tier_policy import snapshot_from_config

    # 为 response_contract_snapshot_is_detached_and_immutable 准备 contracts 场景数据
    contracts = {"123": "codex_oauth"}
    # 为 response_contract_snapshot_is_detached_and_immutable 准备 snapshot 场景数据
    snapshot = snapshot_from_config(
        {"service_tier_policy": {"version": 5, "rules": [], "response_contracts": contracts}}
    )
    # 为 response_contract_snapshot_is_detached_and_immutable 准备 contracts['123'] 场景数据
    contracts["123"] = "opaque"
    # 核对 snapshot.response_contracts 满足 response_contract_snapshot_is_detached_and_immutable 的预期契约
    assert snapshot.response_contracts["123"] == "codex_oauth"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 response_contract_snapshot_is_detached_and_immutable 通过
    with pytest.raises(TypeError):
        # 保留 snapshot.response_contracts['123'] 的实际执行结果，供 response_contract_snapshot_is_detached_and_immutable 核对行为
        snapshot.response_contracts["123"] = "openai"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 response_contract_snapshot_is_detached_and_immutable 通过
    with pytest.raises(ValueError):
        # 调用 PolicyWrite 完成 test_response_contract_snapshot_is_detached_and_immutable 此阶段的边界操作
        PolicyWrite(expected_version=0, rules=[], response_contracts={"01": "openai"})


# 验证 response_contract_cross_enterprise_account_rejected 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_response_contract_cross_enterprise_account_rejected():
    # 为 response_contract_cross_enterprise_account_rejected 准备 company 场景数据
    company = SimpleNamespace(id=7, config={})
    # 为 response_contract_cross_enterprise_account_rejected 准备 db 场景数据
    db = SimpleNamespace(
        scalar=AsyncMock(return_value=company),
        scalars=AsyncMock(return_value=SimpleNamespace(all=lambda: [])),
        commit=AsyncMock(),
    )
    # 为 response_contract_cross_enterprise_account_rejected 准备 actor 场景数据
    actor = SimpleNamespace(id=12, is_admin=lambda: False, enterprise_id=7)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 response_contract_cross_enterprise_account_rejected 通过
    with pytest.raises(HTTPException):
        # 等待 put_service_tier_policy 完成 test_response_contract_cross_enterprise_account_rejected 此阶段的边界操作
        await put_service_tier_policy(
            PolicyWrite(expected_version=0, rules=[], response_contracts={"99": "openai"}), None, db, actor
        )
    # 核对 response_contract_cross_enterprise_account_rejected 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_not_called()
    # 核对 company.config 满足 response_contract_cross_enterprise_account_rejected 的预期契约
    assert company.config == {}


# 验证 dry_run_uses_remote_identity_without_write 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_dry_run_uses_remote_identity_without_write(monkeypatch):

    # 复用真实实现 app.domains.accounting.service_tier_policy_api，避免在本模块复制其规则
    from app.domains.accounting.service_tier_policy_api import PolicyDryRun, dry_run_service_tier_policy

    # 为 dry_run_uses_remote_identity_without_write 准备 company 场景数据
    company = SimpleNamespace(id=7, config={})
    # 为 dry_run_uses_remote_identity_without_write 准备 account 场景数据
    account = SimpleNamespace(id=99, auth_scheme="api_key")
    # 为 dry_run_uses_remote_identity_without_write 准备 provider 场景数据
    provider = SimpleNamespace(id=22, provider_type="openai_api")
    # 为 dry_run_uses_remote_identity_without_write 准备 db 场景数据
    db = SimpleNamespace(
        scalar=AsyncMock(side_effect=[company, 12]),
        execute=AsyncMock(return_value=SimpleNamespace(first=lambda: (account, provider))),
        scalars=AsyncMock(return_value=SimpleNamespace(all=lambda: [SimpleNamespace(remote_model_id="remote/pro")])),
        commit=AsyncMock(),
        flush=AsyncMock(),
        add=AsyncMock(),
    )
    # 为 dry_run_uses_remote_identity_without_write 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.accounting.gateway_admission._provider_supports", lambda *args: True)
    # 为 dry_run_uses_remote_identity_without_write 准备 pricing 场景数据
    pricing = AsyncMock(return_value={"status": "resolved", "source": "base", "tier_multiplier": "1", "rates": []})
    # 为 dry_run_uses_remote_identity_without_write 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.accounting.service_tier_policy_api._pricing_preview", pricing)
    # 为 dry_run_uses_remote_identity_without_write 准备 actor 场景数据
    actor = SimpleNamespace(id=12, is_admin=lambda: False, enterprise_id=7)
    # 为 dry_run_uses_remote_identity_without_write 准备 body 场景数据
    body = PolicyDryRun(
        user_id=12,
        account_id=99,
        model="canonical",
        service_tier_present=True,
        service_tier="fast",
        rules=[{"id": "r", "tier": "priority", "action": "filter", "model_patterns": ["remote/*"]}],
    )
    # 保留 result 的实际执行结果，供 dry_run_uses_remote_identity_without_write 核对行为
    result = await dry_run_service_tier_policy(body, None, db, actor)
    # 为 dry_run_uses_remote_identity_without_write 准备 data 场景数据
    data = json.loads(result.body)["data"]
    # 核对 data 满足 dry_run_uses_remote_identity_without_write 的预期契约
    assert data["outbound_model"] == "remote/pro"
    # 核对 data 满足 dry_run_uses_remote_identity_without_write 的预期契约
    assert data["action"] == "filter" and data["expected_pricing"] == "default"
    # 核对 data 满足 dry_run_uses_remote_identity_without_write 的预期契约
    assert data["client_raw"] == "fast"
    # 核对 data 满足 dry_run_uses_remote_identity_without_write 的预期契约
    assert data["pricing"]["source"] == "base"
    # 核对 pricing.await_args.kwargs 满足 dry_run_uses_remote_identity_without_write 的预期契约
    assert pricing.await_args.kwargs["tier"] == "default"
    # 核对 dry_run_uses_remote_identity_without_write 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_not_called()
    # 核对 dry_run_uses_remote_identity_without_write 的调用或失败契约，防止仅返回成功而漏验副作用
    db.flush.assert_not_called()
    # 核对 dry_run_uses_remote_identity_without_write 的调用或失败契约，防止仅返回成功而漏验副作用
    db.add.assert_not_called()
    # 核对 company.config 满足 dry_run_uses_remote_identity_without_write 的预期契约
    assert company.config == {}


# 验证 sub2api_patterns_only_exact_or_suffix_star 场景，使用独立测试输入和断言
def test_sub2api_patterns_only_exact_or_suffix_star():

    # 复用真实实现 app.domains.accounting.service_tier_policy，避免在本模块复制其规则
    from app.domains.accounting.service_tier_policy import _model_matches

    # 核对 _model_matches 满足 sub2api_patterns_only_exact_or_suffix_star 的预期契约
    assert _model_matches("gpt-*", "gpt-6")
    # 核对 _model_matches 满足 sub2api_patterns_only_exact_or_suffix_star 的预期契约
    assert _model_matches("*", "vendor/gpt")
    # 核对 _model_matches 满足 sub2api_patterns_only_exact_or_suffix_star 的预期契约
    assert not _model_matches("gpt-*", "GPT-6")
    # 核对 _model_matches 满足 sub2api_patterns_only_exact_or_suffix_star 的预期契约
    assert not _model_matches("gpt-6", "gpt-6-pro")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 sub2api_patterns_only_exact_or_suffix_star 通过
    with pytest.raises(ValueError):
        # 调用 PolicyRule 完成 test_sub2api_patterns_only_exact_or_suffix_star 此阶段的边界操作
        PolicyRule(id="r", tier="all", action="pass", model_patterns=("gpt-*-pro",))


# 验证 snapshot_load_uses_current_read_after_admission_gate 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_snapshot_load_uses_current_read_after_admission_gate():

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.dialects import mysql

    # 定义 Session，集中描述该类型的数据与行为
    class Session:
        # 定义异步函数 begin_nested，接收 self
        @asynccontextmanager
        async def begin_nested(self):
            # 向调用方逐项交付 空值
            yield

        # 定义异步函数 scalar，接收 self, statement
        async def scalar(self, statement):
            # 核对 str、statement.compile、mysql.dialect 满足 scalar 的预期契约
            assert "LOCK IN SHARE MODE" in str(statement.compile(dialect=mysql.dialect()))
            # 将 此分支约定的值 交还调用方，作为 scalar 的处理结果
            return {"service_tier_policy": {"version": 9, "rules": []}}

    # 核对 Await.version、load_policy_snapshot、Session 满足 snapshot_load_uses_current_read_after_admission_gate 的预期契约
    assert (await load_policy_snapshot(Session(), 7)).version == 9


# 验证 pricing_preview_reports_real_resolver_source_without_writes 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_pricing_preview_reports_real_resolver_source_without_writes(monkeypatch):

    # 装配 UTC, datetime 依赖，使 test_pricing_preview_reports_real_resolver_source_without_writes 使用标准接口完成其职责
    from datetime import UTC, datetime

    # 装配 Decimal 依赖，使 test_pricing_preview_reports_real_resolver_source_without_writes 使用标准接口完成其职责
    from decimal import Decimal

    # 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
    from app.domains.accounting.pricing_contracts import GovernancePricingMode

    # 复用真实实现 app.domains.accounting.service_tier_policy_api，避免在本模块复制其规则
    from app.domains.accounting.service_tier_policy_api import _pricing_preview

    # 为 pricing_preview_reports_real_resolver_source_without_writes 准备 at 场景数据
    at = datetime(2026, 10, 19, tzinfo=UTC)
    # 为 pricing_preview_reports_real_resolver_source_without_writes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.accounting.pricing_lock.lock_pricing_configuration", AsyncMock(return_value=at))
    # 为 pricing_preview_reports_real_resolver_source_without_writes 准备 rule 场景数据
    rule = SimpleNamespace(
        pricing_mode=GovernancePricingMode.PAYG,
        id=4,
        version_no=3,
        catalog_snapshot={"tier_price_source": "explicit_multiplier", "tier_multiplier": "1.5"},
        upstream_billing_multiplier=Decimal("0.8"),
        native_to_quota_eq_rate=Decimal("7"),
        native_unit_code="USD",
        rate_lines=[
            SimpleNamespace(
                usage_dimension="input_tokens",
                quantity_unit="token",
                unit_size=Decimal("1000000"),
                native_unit_rate=Decimal("3"),
            )
        ],
    )
    # 为 pricing_preview_reports_real_resolver_source_without_writes 准备 resolver 场景数据
    resolver = AsyncMock(return_value=rule)
    # 为 pricing_preview_reports_real_resolver_source_without_writes 准备 bind 场景数据
    bind = AsyncMock(return_value=rule)
    # 为 pricing_preview_reports_real_resolver_source_without_writes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.accounting.pricing_resolver.GovernancePricingRuleResolver.resolve", resolver)
    # 为 pricing_preview_reports_real_resolver_source_without_writes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr("app.domains.accounting.model_prices.ModelPriceService.bind", bind)
    # 为 pricing_preview_reports_real_resolver_source_without_writes 准备 db 场景数据
    db = SimpleNamespace(scalar=AsyncMock(return_value=101), commit=AsyncMock(), add=AsyncMock(), flush=AsyncMock())
    # 保留 result 的实际执行结果，供 pricing_preview_reports_real_resolver_source_without_writes 核对行为
    result = await _pricing_preview(
        db,
        enterprise_id=7,
        account=SimpleNamespace(id=9, governance_mode="payg"),
        provider=SimpleNamespace(id=8),
        binding=SimpleNamespace(id=12, provider_model_id=11),
        collection_code="mc_test",
        tier="priority",
    )
    # 核对 result 满足 pricing_preview_reports_real_resolver_source_without_writes 的预期契约
    assert result["source"] == "explicit_multiplier"
    # 核对 result 满足 pricing_preview_reports_real_resolver_source_without_writes 的预期契约
    assert result["tier_multiplier"] == "1.5"
    # 核对 result 满足 pricing_preview_reports_real_resolver_source_without_writes 的预期契约
    assert result["rates"][0]["unit_price"] == "3"
    # 核对 bind.await_args.args、rule、at 满足 pricing_preview_reports_real_resolver_source_without_writes 的预期契约
    assert bind.await_args.args == (rule, 101, "priority", at)
    # 核对 pricing_preview_reports_real_resolver_source_without_writes 的调用或失败契约，防止仅返回成功而漏验副作用
    db.commit.assert_not_called()
    # 核对 pricing_preview_reports_real_resolver_source_without_writes 的调用或失败契约，防止仅返回成功而漏验副作用
    db.flush.assert_not_called()
    # 核对 pricing_preview_reports_real_resolver_source_without_writes 的调用或失败契约，防止仅返回成功而漏验副作用
    db.add.assert_not_called()


# 验证 pricing_preview_retains_policy_result_when_unconfigured 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_pricing_preview_retains_policy_result_when_unconfigured(monkeypatch):

    # 装配 UTC, datetime 依赖，使 test_pricing_preview_retains_policy_result_when_unconfigured 使用标准接口完成其职责
    from datetime import UTC, datetime

    # 复用真实实现 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
    from app.domains.accounting.pricing_contracts import GovernancePricingError

    # 复用真实实现 app.domains.accounting.service_tier_policy_api，避免在本模块复制其规则
    from app.domains.accounting.service_tier_policy_api import _pricing_preview

    # 为 pricing_preview_retains_policy_result_when_unconfigured 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        "app.domains.accounting.pricing_lock.lock_pricing_configuration", AsyncMock(return_value=datetime.now(UTC))
    )
    # 为 pricing_preview_retains_policy_result_when_unconfigured 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        "app.domains.accounting.pricing_resolver.GovernancePricingRuleResolver.resolve",
        AsyncMock(side_effect=GovernancePricingError("pricing_rule_unavailable")),
    )
    # 保留 result 的实际执行结果，供 pricing_preview_retains_policy_result_when_unconfigured 核对行为
    result = await _pricing_preview(
        SimpleNamespace(scalar=AsyncMock(return_value=101)),
        enterprise_id=7,
        account=SimpleNamespace(id=9, governance_mode="payg"),
        provider=SimpleNamespace(id=8),
        binding=SimpleNamespace(id=12, provider_model_id=11),
        collection_code="mc_test",
        tier="priority",
    )
    # 核对 result 满足 pricing_preview_retains_policy_result_when_unconfigured 的预期契约
    assert result == {"status": "unavailable", "error": "pricing_rule_unavailable"}
