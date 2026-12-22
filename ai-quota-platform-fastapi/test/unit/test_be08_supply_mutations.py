"""Supply catalog, account, cap, pool, and window mutation workflows."""

# 模块说明：实现 test_be08_supply_mutations 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 nullcontext 依赖，使 test_be08_supply_mutations 使用标准接口完成其职责
from contextlib import nullcontext

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_supply_mutations 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_be08_supply_mutations 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_be08_supply_mutations 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 test_be08_supply_mutations 使用标准接口完成其职责
import logging

# 装配 SimpleNamespace 依赖，使 test_be08_supply_mutations 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_supply_mutations 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_supply_mutations 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderAccountCostVersion

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountPool,
    AccountPoolMembership,
    Provider,
    ProviderAccount,
    ProviderUsageCapPolicy,
)

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session, request, user


# 业务意图：为测试场景构造 方法 body 所需的输入、状态或替身。
def body(response):
    """为测试场景构造 方法 body 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：Fake session that reproduces a provider scope/code uniqueness failure.
class DuplicateProviderSession(Session):
    """Fake session that reproduces a provider scope/code uniqueness failure."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__()
        # 准备 self.rollbacks，作为当前流程的中间状态或输出数据。
        self.rollbacks = 0

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self) -> None:
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise IntegrityError(
            "INSERT INTO providers",
            {},
            RuntimeError("Duplicate entry for key 'providers.uq_providers_scope_code'"),
        )

    # 业务意图：为测试场景构造 方法 rollback 所需的输入、状态或替身。
    async def rollback(self) -> None:
        """为测试场景构造 方法 rollback 所需的输入、状态或替身。"""
        # 准备 self.rollbacks，作为当前流程的中间状态或输出数据。
        self.rollbacks += 1


# 业务意图：Fake session that records the response-building transaction order.
class ProviderCreateSession(Session):
    """Fake session that records the response-building transaction order."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__()
        # 准备 self.events，作为当前流程的中间状态或输出数据。
        self.events = []

    # 业务意图：允许默认池在独立保存点内创建；约束回滚由 MySQL 集成测试覆盖。
    def begin_nested(self):
        """允许默认池在独立保存点内创建；约束回滚由 MySQL 集成测试覆盖。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return nullcontext()

    # 业务意图：为测试场景构造 方法 refresh 所需的输入、状态或替身。
    async def refresh(self, model) -> None:
        """为测试场景构造 方法 refresh 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.events.append("refresh")
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await super().refresh(model)

    # 业务意图：为测试场景构造 方法 commit 所需的输入、状态或替身。
    async def commit(self) -> None:
        """为测试场景构造 方法 commit 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.events.append("commit")
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await super().commit()


# 业务意图：Record commit and rollback calls for atomic account configuration tests.
class AtomicAccountSession(Session):
    """Record commit and rollback calls for atomic account configuration tests."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, responses=(), *, gets=None) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(responses, gets=gets)
        self.rollbacks = 0
        self.original = responses[0].scalar_one_or_none() if responses else None
        self.publication_staged = False

    async def flush(self):
        await super().flush()
        # Publication re-locks the account and the flushed draft before reading active versions.
        draft = next((row for row in self.added if isinstance(row, ProviderAccountCostVersion)), None)
        if draft is not None and not self.publication_staged:
            account = next((row for row in self.added if isinstance(row, ProviderAccount)), self.original)
            assert draft.provider_account_id == account.id
            self.responses[:0] = [Result((account,)), Result((draft,))]
            self.publication_staged = True

    # 业务意图：为测试场景构造 方法 rollback 所需的输入、状态或替身。
    async def rollback(self) -> None:
        """为测试场景构造 方法 rollback 所需的输入、状态或替身。"""
        # 准备 self.rollbacks，作为当前流程的中间状态或输出数据。
        self.rollbacks += 1


# 业务意图：Build a valid PAYG cost profile payload for account mutation tests.
def cost_profile(*, effective_from: datetime, supersede_active: bool) -> dict:
    """Build a valid PAYG cost profile payload for account mutation tests."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "version": {
            "enterprise_id": 7,
            "cost_mode": "payg",
            "pricing_strategy": "statement_only",
            "settlement_currency": "USD",
            "effective_from": effective_from.isoformat(),
            "formula_version": "cost-formula-v1",
            "minimum_charge": "0",
        },
        "rate_line": None,
        "supersede_active": supersede_active,
    }


# 业务意图：验证 方法 test_enterprise_provider_account_and_pool_catalog_lifecycle 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_enterprise_provider_account_and_pool_catalog_lifecycle() -> None:
    """验证 方法 test_enterprise_provider_account_and_pool_catalog_lifecycle 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner")
    # 调用 ProviderCreateSession 获取 provider_session，供后续业务分支继续处理。
    provider_session = ProviderCreateSession()
    # 调用 create_provider 获取 created，供后续业务分支继续处理。
    created = await api.create_provider(
        request(),
        {
            "enterprise_id": 7,
            "code": "openai-enterprise",
            "name": "OpenAI Enterprise",
            "api_base_url": "https://api.example.test",
            "provider_type": "openai_api",
            "adapter_config": {"supported_protocols": ["openai_chat"]},
        },
        db=provider_session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created.status_code == 201
    # 准备 provider，作为当前流程的中间状态或输出数据。
    provider = provider_session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider.scope_key == "enterprise:7" and provider.status == "active"
    # 准备 default_pool，作为当前流程的中间状态或输出数据。
    default_pool = provider_session.added[1]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(default_pool, AccountPool)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (default_pool.provider_id, default_pool.code, default_pool.status) == (
        provider.id,
        "default",
        "active",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider_session.refreshed == [provider, default_pool]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider_session.events[-3:] == ["refresh", "refresh", "commit"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body(created)["data"]["default_pool"]["id"] == default_pool.id

    # 准备 provider.version，作为当前流程的中间状态或输出数据。
    provider.version = 1
    # 调用 update_provider 获取 updated，供后续业务分支继续处理。
    updated = await api.update_provider(
        provider.id,
        request(),
        {"enterprise_id": 7, "name": "OpenAI Updated", "request_timeout_ms": 5000},
        db=Session((Result((provider,)),)),
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider.name == "OpenAI Updated" and provider.version == 2

    # 调用 Session 获取 account_session，供后续业务分支继续处理。
    account_session = Session((Result((provider,)),))
    # 调用 create_provider_account 获取 account_response，供后续业务分支继续处理。
    account_response = await api.create_provider_account(
        request(),
        {
            "enterprise_id": 7,
            "provider_id": provider.id,
            "account_label": "primary",
            "availability_mode": "unlimited",
            "max_concurrency": 8,
            "priority": 10,
            "weight": "2",
        },
        db=account_session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account_response.status_code == 201
    # 准备 account，作为当前流程的中间状态或输出数据。
    account = account_session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.provider_scope_key == provider.scope_key
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.weight == Decimal("2")

    # 准备 account.version，作为当前流程的中间状态或输出数据。
    account.version = 1
    # 调用 update_provider_account 获取 account_update，供后续业务分支继续处理。
    account_update = await api.update_provider_account(
        account.id,
        request(),
        {"enterprise_id": 7, "priority": 20, "manual_status": "disabled"},
        db=Session((Result((account,)),)),
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account_update.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (account.priority, account.manual_status, account.version) == (20, "disabled", 2)

    # 调用 Session 获取 pool_session，供后续业务分支继续处理。
    pool_session = Session((Result((provider,)),))
    # 调用 create_account_pool 获取 pool_response，供后续业务分支继续处理。
    pool_response = await api.create_account_pool(
        request(),
        {
            "enterprise_id": 7,
            "provider_id": provider.id,
            "code": "primary",
            "name": "Primary Pool",
            "routing_policy": "priority",
            "supported_models": ["gpt-5"],
        },
        db=pool_session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert pool_response.status_code == 201
    # 准备 pool，作为当前流程的中间状态或输出数据。
    pool = pool_session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert pool.scope_key == "enterprise:7" and pool.provider_id == provider.id

    # 准备 pool.version，作为当前流程的中间状态或输出数据。
    pool.version = 1
    # 调用 update_account_pool 获取 pool_update，供后续业务分支继续处理。
    pool_update = await api.update_account_pool(
        pool.id,
        request(),
        {"enterprise_id": 7, "name": "Primary Pool Updated", "status": "disabled"},
        db=Session((Result((pool,)),)),
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert pool_update.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (pool.name, pool.status, pool.version) == ("Primary Pool Updated", "disabled", 2)

    # 调用 Session 获取 account_delete_session，供后续业务分支继续处理。
    account_delete_session = Session((Result((account,)),))
    # 调用 delete_provider_account 获取 account_deleted，供后续业务分支继续处理。
    account_deleted = await api.delete_provider_account(
        account.id, request(), enterprise_id=7, db=account_delete_session, current_user=current
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account_deleted.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account_delete_session.deleted == [account]

    # 调用 Session 获取 pool_delete_session，供后续业务分支继续处理。
    pool_delete_session = Session((Result((pool,)),))
    # 调用 delete_account_pool 获取 pool_deleted，供后续业务分支继续处理。
    pool_deleted = await api.delete_account_pool(
        pool.id, request(), enterprise_id=7, db=pool_delete_session, current_user=current
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert pool_deleted.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert pool_delete_session.deleted == [pool]

    # 调用 Session 获取 provider_delete_session，供后续业务分支继续处理。
    provider_delete_session = Session((Result((provider,)),))
    # 调用 delete_provider 获取 provider_deleted，供后续业务分支继续处理。
    provider_deleted = await api.delete_provider(
        provider.id, request(), enterprise_id=7, db=provider_delete_session, current_user=current
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider_deleted.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert provider_delete_session.deleted == [provider]


# 业务意图：验证 方法 test_duplicate_provider_returns_conflict_and_rolls_back 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_duplicate_provider_returns_conflict_and_rolls_back(caplog) -> None:
    """验证 方法 test_duplicate_provider_returns_conflict_and_rolls_back 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set_level 完成当前阶段的外部交互或状态处理。
    caplog.set_level(logging.WARNING, logger=api.__name__)
    # 调用 DuplicateProviderSession 获取 session，供后续业务分支继续处理。
    session = DuplicateProviderSession()

    # 调用 create_provider 获取 response，供后续业务分支继续处理。
    response = await api.create_provider(
        request(),
        {
            "enterprise_id": 7,
            "code": "openai-enterprise",
            "name": "OpenAI Enterprise",
            "api_base_url": "https://api.example.test",
            "provider_type": "openai_api",
        },
        db=session,
        current_user=user("enterprise_owner"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 409
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body(response)["data"]["error_code"] == "provider_code_exists"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "IntegrityError" not in body(response)["message"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.rollbacks == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "provider create conflict" in caplog.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "INSERT INTO providers" not in caplog.text


# 业务意图：验证 方法 test_existing_provider_is_rejected_before_insert 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_existing_provider_is_rejected_before_insert() -> None:
    """验证 方法 test_existing_provider_is_rejected_before_insert 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Provider 获取 existing，供后续业务分支继续处理。
    existing = Provider(
        id=12,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        code="openai-enterprise",
    )
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session((Result((existing,)),))

    # 调用 create_provider 获取 response，供后续业务分支继续处理。
    response = await api.create_provider(
        request(),
        {
            "enterprise_id": 7,
            "code": "openai-enterprise",
            "name": "OpenAI Enterprise",
            "api_base_url": "https://api.example.test",
            "provider_type": "openai_api",
        },
        db=session,
        current_user=user("enterprise_owner"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 409
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.added == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 0


# 业务意图：验证 方法 test_account_pool_memberships_are_replaced_as_one_set 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_account_pool_memberships_are_replaced_as_one_set() -> None:
    """验证 方法 test_account_pool_memberships_are_replaced_as_one_set 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner")
    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(
        id=4,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        provider_scope_key="enterprise:7",
    )
    # 调用 AccountPool 获取 first_pool，供后续业务分支继续处理。
    first_pool = AccountPool(
        id=10,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        provider_scope_key="enterprise:7",
        code="default",
        name="Default",
        routing_policy="priority",
        status="active",
    )
    # 调用 AccountPool 获取 second_pool，供后续业务分支继续处理。
    second_pool = AccountPool(
        id=11,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        provider_scope_key="enterprise:7",
        code="secondary",
        name="Secondary",
        routing_policy="priority",
        status="active",
    )
    # 调用 AccountPoolMembership 获取 default_membership，供后续业务分支继续处理。
    default_membership = AccountPoolMembership(
        id=20,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        pool_id=10,
        account_id=4,
        enabled=True,
    )
    # 调用 AccountPoolMembership 获取 old_custom_membership，供后续业务分支继续处理。
    old_custom_membership = AccountPoolMembership(
        id=21,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        pool_id=12,
        account_id=4,
        enabled=True,
    )
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(
        (
            Result((account,)),
            Result((first_pool,)),
            Result((first_pool, second_pool)),
            Result((default_membership, old_custom_membership)),
            Result((SimpleNamespace(cost_mode="payg"),)),
        )
    )
    # 调用 replace_account_pool_memberships 获取 response，供后续业务分支继续处理。
    response = await api.replace_account_pool_memberships(
        account.id,
        request(),
        {"enterprise_id": 7, "pool_ids": [11]},
        db=session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200, body(response)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.deleted == [old_custom_membership]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (session.added[0].pool_id, session.added[0].account_id) == (11, 4)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 1


# 业务意图：验证 方法 test_system_supply_creation_requires_admin_and_approval_evidence 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_system_provider_creation_is_rejected() -> None:
    """验证 方法 test_system_supply_creation_requires_admin_and_approval_evidence 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 owner，供后续业务分支继续处理。
    owner = user("enterprise_owner")
    # 调用 create_provider 获取 denied，供后续业务分支继续处理。
    denied = await api.create_provider(
        request(),
        {"scope": "system", "code": "x", "name": "x"},
        db=Session(),
        current_user=owner,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert denied.status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body(denied)["data"]["error_code"] == "provider_enterprise_required"

    # 调用 Provider 获取 provider，供后续业务分支继续处理。
    provider = Provider(id=1, scope="system", scope_key="system", enterprise_id=None)
    # 调用 create_provider_account 获取 missing，供后续业务分支继续处理。
    missing = await api.create_provider_account(
        request(),
        {"scope": "system", "provider_id": 1, "account_label": "system"},
        db=Session((Result((provider,)),)),
        current_user=user("admin"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing.status_code == 403


# 业务意图：验证 方法 test_provider_cap_draft_lines_patch_and_publish 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_provider_cap_draft_lines_patch_and_publish(monkeypatch) -> None:
    """验证 方法 test_provider_cap_draft_lines_patch_and_publish 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner")
    # 调用 Session 获取 create_session，供后续业务分支继续处理。
    start = "2026-09-01T00:00:00+00:00"
    monkeypatch.setattr(api, "next_boundary", AsyncMock(return_value=start))
    create_session = Session()
    created = await api.create_provider_cap_policy(
        request(),
        {
            "enterprise_id": 7,
            "scope_type": "access_key",
            "scope_id": 11,
            "effective_from_cycle_key": start,
        },
        db=create_session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created.status_code == 201
    # 准备 policy，作为当前流程的中间状态或输出数据。
    policy = create_session.added[0]
    # 准备 policy.version，作为当前流程的中间状态或输出数据。
    policy.version = 1

    # 调用 patch_provider_cap_policy 获取 patched，供后续业务分支继续处理。
    patched = await api.patch_provider_cap_policy(
        policy.id,
        request(),
        {"enterprise_id": 7, "version": 1, "effective_to_cycle_key": "2026-12-01T00:00:00+00:00"},
        db=Session((Result((policy,)),)),
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert patched.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy.effective_to_cycle_key == "2026-12-01T00:00:00+00:00" and policy.version == 2

    # 调用 Session 获取 line_session，供后续业务分支继续处理。
    line_session = Session((Result((policy,)), Result((2,)), Result()))
    # 调用 replace_provider_cap_lines 获取 lines_response，供后续业务分支继续处理。
    lines_response = await api.replace_provider_cap_lines(
        policy.id,
        request(),
        {"enterprise_id": 7, "version": 2, "lines": [{"provider_id": 2, "ratio": "1"}]},
        db=line_session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lines_response.status_code == 200
    # 准备 line，作为当前流程的中间状态或输出数据。
    line = line_session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert line.ratio == Decimal("1")

    # 准备 policy.status，作为当前流程的中间状态或输出数据。
    policy.status = "draft"
    # 准备 policy.effective_to_cycle_key，作为当前流程的中间状态或输出数据。
    policy.effective_to_cycle_key = None
    # 准备 policy.unlisted_provider_mode，作为当前流程的中间状态或输出数据。
    policy.unlisted_provider_mode = "deny"
    # 准备 policy.checksum，作为当前流程的中间状态或输出数据。
    policy.checksum = None
    # 准备 policy.approved_by_user_id，作为当前流程的中间状态或输出数据。
    policy.approved_by_user_id = None
    # 准备 policy.published_at，作为当前流程的中间状态或输出数据。
    policy.published_at = None
    # 准备 line.id，作为当前流程的中间状态或输出数据。
    line.id = 1
    # 调用 Session 获取 publish_session，供后续业务分支继续处理。
    publish_session = Session((Result((policy,)), Result((line,))), scalar=datetime(2026, 8, 1, tzinfo=UTC))
    # 调用 publish_provider_cap_policy 获取 published，供后续业务分支继续处理。
    published = await api.publish_provider_cap_policy(
        policy.id,
        request(),
        {"enterprise_id": 7, "version": 3, "next_cycle_key": start},
        db=publish_session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert published.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy.status == "published" and len(policy.checksum) == 64


# 业务意图：验证 方法 test_cap_lines_reject_duplicates_and_invalid_ratio 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_cap_lines_reject_duplicates_and_invalid_ratio() -> None:
    """验证 方法 test_cap_lines_reject_duplicates_and_invalid_ratio 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ProviderUsageCapPolicy 获取 policy，供后续业务分支继续处理。
    policy = ProviderUsageCapPolicy(
        id=1,
        enterprise_id=7,
        scope_type="access_key",
        scope_id=11,
        version_no=1,
        status="draft",
        effective_from_cycle_key="2026-08",
        unlisted_provider_mode="deny",
        created_by_user_id=9,
    )
    # 调用 replace_provider_cap_lines 获取 duplicate，供后续业务分支继续处理。
    duplicate = await api.replace_provider_cap_lines(
        1,
        request(),
        {
            "enterprise_id": 7,
            "lines": [
                {"provider_id": 2, "ratio": "0.4"},
                {"provider_id": 2, "ratio": "0.5"},
            ],
        },
        db=Session((Result((policy,)), Result())),
        current_user=user("enterprise_owner"),
    )
    # 调用 replace_provider_cap_lines 获取 invalid，供后续业务分支继续处理。
    invalid = await api.replace_provider_cap_lines(
        1,
        request(),
        {"enterprise_id": 7, "lines": [{"provider_id": 2, "ratio": "1.5"}]},
        db=Session((Result((policy,)), Result())),
        current_user=user("enterprise_owner"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body(duplicate)["data"]["error_code"] == "provider_cap_duplicate_provider"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body(invalid)["data"]["error_code"] == "invalid_request"


# 业务意图：验证 方法 test_guardrail_policy_uses_raw_balance_without_epoch_reset 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_guardrail_policy_uses_raw_balance_without_epoch_reset() -> None:
    """验证 方法 test_guardrail_policy_uses_raw_balance_without_epoch_reset 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner")
    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(
        id=4,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        provider_scope_key="enterprise:7",
    )
    # 调用 Session 获取 guard_session，供后续业务分支继续处理。
    guard_session = Session((Result((account,)), Result()))
    # 调用 create_window_guardrail_policy 获取 guard，供后续业务分支继续处理。
    guard = await api.create_window_guardrail_policy(
        4,
        request(),
        {
            "enterprise_id": 7,
            "window_type": "balance",
            "reserve_mode": "native_balance_only",
            "native_balance_floor": "5",
            "native_balance_unit": "credits",
            "safety_ratio": "0.8",
        },
        db=guard_session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert guard.status_code == 201
    # 准备 policy，作为当前流程的中间状态或输出数据。
    policy = guard_session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy.account_id == 4 and policy.safety_ratio == Decimal("0.8")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy.native_balance_floor == "5"


# 业务意图：验证 方法 test_bulk_window_policy_versions_and_manual_quota_refresh 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_bulk_window_policy_versions_and_manual_quota_refresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_bulk_window_policy_versions_and_manual_quota_refresh 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner")
    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(
        id=4,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        provider_scope_key="enterprise:7",
    )
    # 调用 外部操作 获取 previous，供后续业务分支继续处理。
    previous = type(
        "Policy",
        (),
        {"window_type": "five_hour", "version": 3},
    )()
    # 调用 Session 获取 policy_session，供后续业务分支继续处理。
    policy_session = Session((Result((account,)), Result((previous,))))
    # 调用 update_account_window_policies 获取 response，供后续业务分支继续处理。
    response = await api.update_account_window_policies(
        4,
        request(),
        {
            "enterprise_id": 7,
            "policies": [
                {
                    "window_type": "five_hour",
                    "reserve_mode": "observed_only",
                    "safety_ratio": "0.9",
                },
                {
                    "window_type": "balance",
                    "reserve_mode": "native_balance_only",
                    "native_balance_floor": "5",
                    "native_balance_unit": "credits",
                    "safety_ratio": "1",
                },
            ],
        },
        enterprise_id=7,
        db=policy_session,
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [row.version for row in policy_session.added] == [4, 1]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy_session.added[1].native_balance_floor == Decimal("5")

    # 调用 datetime 获取 observed，供后续业务分支继续处理。
    observed = datetime(2026, 8, 9, 3, tzinfo=UTC)
    # 调用 SimpleNamespace 获取 snapshot，供后续业务分支继续处理。
    snapshot = SimpleNamespace(
        window_type=SimpleNamespace(value="five_hour"),
        native_resource_code="five_hour",
        status=SimpleNamespace(value="available"),
        limit_value=Decimal("100"),
        used_value=Decimal("25"),
        remaining_value=Decimal("75"),
        utilization=Decimal("0.25"),
        unit="credits",
        reset_at=None,
        observed_at=observed,
        stale_at=observed,
        source=SimpleNamespace(value="active_http"),
        quality=SimpleNamespace(value="exact"),
        attributes={},
    )
    # 调用 AsyncMock 获取 refresh，供后续业务分支继续处理。
    refresh = AsyncMock(
        return_value=SimpleNamespace(
            next_poll_at=observed,
            persistence=SimpleNamespace(stale_resources=frozenset()),
            result=SimpleNamespace(
                status=SimpleNamespace(value="succeeded"),
                resources=(snapshot,),
            ),
        )
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "fetch_account_quota", refresh)
    # 调用 fetch_account_quota_now 获取 refreshed，供后续业务分支继续处理。
    refreshed = await api.fetch_account_quota_now(
        4,
        request(),
        {"enterprise_id": 7, "force": True, "reason": "acceptance"},
        enterprise_id=7,
        db=Session((Result((account,)),)),
        current_user=current,
    )
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = body(refreshed)["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["authoritative"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["resources"][0]["remaining_value"] == "75"


# 业务意图：封装测试场景使用的类型 _ExpireOnRollbackAccount 状态、数据或协议替身。
class _ExpireOnRollbackAccount:
    """封装测试场景使用的类型 _ExpireOnRollbackAccount 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, account: ProviderAccount) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "_account", account)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "expired", False)

    # 业务意图：为测试场景构造 方法 __getattr__ 所需的输入、状态或替身。
    def __getattr__(self, name: str):
        """为测试场景构造 方法 __getattr__ 所需的输入、状态或替身。"""
        # 根据 object.__getattribute__(self, 'expired') 选择对应业务分支。
        if object.__getattribute__(self, "expired"):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("greenlet_spawn has not been called; expired ORM access")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return getattr(object.__getattribute__(self, "_account"), name)


# 业务意图：验证 方法 test_manual_quota_refresh_does_not_touch_account_after_rollback 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_manual_quota_refresh_does_not_touch_account_after_rollback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_manual_quota_refresh_does_not_touch_account_after_rollback 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner")
    # 调用 _ExpireOnRollbackAccount 获取 account，供后续业务分支继续处理。
    account = _ExpireOnRollbackAccount(
        ProviderAccount(
            id=4,
            enterprise_id=7,
            scope="enterprise",
            scope_key="enterprise:7",
            provider_id=2,
            provider_scope_key="enterprise:7",
        )
    )

    # 业务意图：封装测试场景使用的类型 ExpireOnRollbackSession 状态、数据或协议替身。
    class ExpireOnRollbackSession(Session):
        """封装测试场景使用的类型 ExpireOnRollbackSession 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 rollback 所需的输入、状态或替身。
        async def rollback(self):
            """为测试场景构造 方法 rollback 所需的输入、状态或替身。"""
            # 准备 account.expired，作为当前流程的中间状态或输出数据。
            account.expired = True

    # 调用 AsyncMock 获取 refresh，供后续业务分支继续处理。
    refresh = AsyncMock(
        return_value=SimpleNamespace(
            next_poll_at=datetime(2026, 8, 9, 3, tzinfo=UTC),
            persistence=SimpleNamespace(stale_resources=frozenset()),
            result=SimpleNamespace(
                status=SimpleNamespace(value="succeeded"),
                resources=(),
            ),
        )
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "fetch_account_quota", refresh)
    # 调用 fetch_account_quota_now 获取 response，供后续业务分支继续处理。
    response = await api.fetch_account_quota_now(
        4,
        request(),
        {"force": True, "reason": "manual"},
        enterprise_id=7,
        db=ExpireOnRollbackSession((Result((account,)),)),
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    refresh.assert_awaited_once_with(
        account_id=4,
        enterprise_id=7,
        reason="manual",
    )


# 业务意图：验证 方法 test_bulk_window_policy_validation_fails_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "policies",
    (
        [],
        [{"window_type": "invalid"}],
        [{"window_type": "five_hour", "reserve_mode": "native_balance_only"}],
        [{"window_type": "balance", "safety_ratio": "0"}],
    ),
)
async def test_bulk_window_policy_validation_fails_closed(policies) -> None:
    """验证 方法 test_bulk_window_policy_validation_fails_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(
        id=4,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        provider_scope_key="enterprise:7",
    )
    # 调用 update_account_window_policies 获取 response，供后续业务分支继续处理。
    response = await api.update_account_window_policies(
        4,
        request(),
        {"policies": policies},
        enterprise_id=7,
        db=Session((Result((account,)), Result())),
        current_user=user("enterprise_owner"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body(response)["data"]["error_code"] == "invalid_request"


# 业务意图：验证 方法 test_update_provider_account_updates_api_key_metadata 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_update_provider_account_updates_api_key_metadata(monkeypatch) -> None:
    """验证 方法 test_update_provider_account_updates_api_key_metadata 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 user 获取 current，供后续业务分支继续处理。
    current = user("enterprise_owner")
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(
        id=5,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        credential_id=15,
        credential_generation=1,
        auth_scheme="api_key",
        availability_mode="unlimited",
        version=1,
        account_label="primary",
    )
    # 准备 captured，作为当前流程的中间状态或输出数据。
    captured: dict = {}

    # 业务意图：为测试场景构造 方法 fake_update 所需的输入、状态或替身。
    async def fake_update(db, *, account, secret=None, placement=None, parameter_name=None, value_prefix=None):
        """为测试场景构造 方法 fake_update 所需的输入、状态或替身。"""
        # 调用 update 完成当前阶段的外部交互或状态处理。
        captured.update(
            {
                "secret": secret,
                "placement": placement,
                "parameter_name": parameter_name,
                "value_prefix": value_prefix,
            }
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(placement=placement, parameter_name=parameter_name, value_prefix=value_prefix)

    # 业务意图：为测试场景构造 方法 fake_payload 所需的输入、状态或替身。
    async def fake_payload(db, model):
        """为测试场景构造 方法 fake_payload 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"id": model.id, "api_key_placement": captured.get("placement")}

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "update_api_key_credential", fake_update)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_account_response_payload", fake_payload)

    # 调用 update_provider_account 获取 response，供后续业务分支继续处理。
    response = await api.update_provider_account(
        account.id,
        request(),
        {
            "enterprise_id": 7,
            "priority": 20,
            "api_key": "sk-new",
            "api_key_placement": "query",
            "api_key_parameter": "api-key",
            "api_key_prefix": "",
        },
        db=Session((Result((account,)),)),
        current_user=current,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured == {
        "secret": "sk-new",
        "placement": "query",
        "parameter_name": "api-key",
        "value_prefix": "",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.version == 2


# 业务意图：验证 方法 test_update_api_key_credential_updates_protocol_metadata 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_update_api_key_credential_updates_protocol_metadata() -> None:
    """验证 方法 test_update_api_key_credential_updates_protocol_metadata 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.supply.provider_credentials，避免在本模块复制其规则
    from app.domains.supply.provider_credentials import update_api_key_credential

    # 调用 SimpleNamespace 获取 binding，供后续业务分支继续处理。
    binding = SimpleNamespace(
        placement="header",
        parameter_name="Authorization",
        value_prefix="Bearer ",
        version=1,
        scope_key="enterprise:7",
    )

    # 业务意图：封装测试场景使用的类型 _Db 状态、数据或协议替身。
    class _Db:
        """封装测试场景使用的类型 _Db 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
        async def scalar(self, _statement):
            """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return binding

        # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
        async def flush(self):
            """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None

    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(credential_id=15, credential_generation=1, scope_key="enterprise:7", enterprise_id=7)
    # 调用 update_api_key_credential 获取 updated，供后续业务分支继续处理。
    updated = await update_api_key_credential(
        _Db(),
        account=account,
        placement="query",
        parameter_name="X-Api-Key",
        value_prefix="",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.placement == "query"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.parameter_name == "X-Api-Key"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.value_prefix is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.version == 2


# 业务意图：Account fields and the replacement cost version share one commit.
@pytest.mark.asyncio
async def test_account_update_and_cost_supersede_commit_once(monkeypatch) -> None:
    """Account fields and the replacement cost version share one commit."""
    # 调用 datetime 获取 effective_from，供后续业务分支继续处理。
    effective_from = datetime(2026, 8, 20, 12, tzinfo=UTC)
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(
        id=5,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        credential_id=None,
        auth_scheme="none",
        availability_mode="unlimited",
        version=1,
        account_label="old",
    )
    # 调用 ProviderAccountCostVersion 获取 active，供后续业务分支继续处理。
    active = ProviderAccountCostVersion(
        id=20,
        enterprise_id=7,
        provider_account_id=5,
        version_no=1,
        cost_mode="payg",
        pricing_strategy="statement_only",
        settlement_currency="USD",
        effective_from=(effective_from - timedelta(days=1)).replace(tzinfo=None),
        status="active",
        formula_version="cost-formula-v1",
        created_by_user_id=9,
        version=1,
    )
    # 调用 AtomicAccountSession 获取 session，供后续业务分支继续处理。
    session = AtomicAccountSession((Result((account,)), Result((1,)), Result((active,))))

    # 业务意图：为测试场景构造 方法 fake_payload 所需的输入、状态或替身。
    async def fake_payload(db, model):
        """为测试场景构造 方法 fake_payload 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"id": model.id, "account_label": model.account_label}

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_account_response_payload", fake_payload)
    # 调用 update_provider_account 获取 response，供后续业务分支继续处理。
    response = await api.update_provider_account(
        account.id,
        request(),
        {
            "enterprise_id": 7,
            "account_label": "new",
            "cost_profile": cost_profile(
                effective_from=effective_from,
                supersede_active=True,
            ),
        },
        db=session,
        current_user=user("enterprise_owner"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200, body(response)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 1 and session.rollbacks == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.account_label == "new" and account.version == 2
    # 调用 next 获取 draft，供后续业务分支继续处理。
    draft = next(item for item in session.added if isinstance(item, ProviderAccountCostVersion))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert draft.status == "active" and draft.version_no == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert active.effective_to == effective_from.replace(tzinfo=None)


# 业务意图：A cost conflict must not commit the preceding account mutation.
@pytest.mark.asyncio
async def test_account_update_rolls_back_when_cost_publish_fails() -> None:
    """A cost conflict must not commit the preceding account mutation."""
    # 调用 datetime 获取 effective_from，供后续业务分支继续处理。
    effective_from = datetime(2026, 8, 20, 12, tzinfo=UTC)
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(
        id=5,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        credential_id=None,
        auth_scheme="none",
        availability_mode="unlimited",
        version=1,
        account_label="old",
    )
    # 调用 ProviderAccountCostVersion 获取 conflicting，供后续业务分支继续处理。
    conflicting = ProviderAccountCostVersion(
        id=21,
        enterprise_id=7,
        provider_account_id=5,
        version_no=2,
        cost_mode="payg",
        pricing_strategy="statement_only",
        settlement_currency="USD",
        effective_from=(effective_from + timedelta(hours=1)).replace(tzinfo=None),
        status="active",
        formula_version="cost-formula-v1",
        created_by_user_id=9,
        version=1,
    )
    # 调用 AtomicAccountSession 获取 session，供后续业务分支继续处理。
    session = AtomicAccountSession((Result((account,)), Result((2,)), Result((conflicting,))))
    # 调用 update_provider_account 获取 response，供后续业务分支继续处理。
    response = await api.update_provider_account(
        account.id,
        request(),
        {
            "enterprise_id": 7,
            "account_label": "new",
            "cost_profile": cost_profile(
                effective_from=effective_from,
                supersede_active=True,
            ),
        },
        db=session,
        current_user=user("enterprise_owner"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 409, body(response)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body(response)["data"]["error_code"] == "provider_cost_version_effective_interval_overlap"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 0 and session.rollbacks == 1


# 业务意图：Response hydration must finish before the atomic configuration commit.
@pytest.mark.asyncio
async def test_account_update_does_not_commit_when_response_preparation_fails(monkeypatch) -> None:
    """Response hydration must finish before the atomic configuration commit."""
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(
        id=5,
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        provider_id=2,
        credential_id=None,
        auth_scheme="none",
        availability_mode="unlimited",
        version=1,
        account_label="old",
    )
    # 调用 AtomicAccountSession 获取 session，供后续业务分支继续处理。
    session = AtomicAccountSession((Result((account,)),))

    # 业务意图：为测试场景构造 方法 fail_payload 所需的输入、状态或替身。
    async def fail_payload(db, model):
        """为测试场景构造 方法 fail_payload 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("response hydration failed")

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_account_response_payload", fail_payload)
    # 调用 update_provider_account 获取 response，供后续业务分支继续处理。
    response = await api.update_provider_account(
        account.id,
        request(),
        {"enterprise_id": 7, "account_label": "new"},
        db=session,
        current_user=user("enterprise_owner"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 0 and session.rollbacks == 1


# 业务意图：A failed final configuration step must not persist the account or cost.
@pytest.mark.asyncio
async def test_account_create_rolls_back_when_pool_configuration_fails() -> None:
    """A failed final configuration step must not persist the account or cost."""
    # 调用 datetime 获取 effective_from，供后续业务分支继续处理。
    effective_from = datetime(2026, 8, 20, 12, tzinfo=UTC)
    # 调用 SimpleNamespace 获取 provider，供后续业务分支继续处理。
    provider = SimpleNamespace(id=2, scope_key="enterprise:7", provider_type="openai_api")
    # 调用 AtomicAccountSession 获取 session，供后续业务分支继续处理。
    session = AtomicAccountSession((Result((provider,)), Result((0,)), Result(), Result()))
    # 调用 create_provider_account 获取 response，供后续业务分支继续处理。
    response = await api.create_provider_account(
        request(),
        {
            "enterprise_id": 7,
            "provider_id": 2,
            "account_label": "new",
            "availability_mode": "unlimited",
            "auth_scheme": "none",
            "cost_profile": cost_profile(
                effective_from=effective_from,
                supersede_active=False,
            ),
            "pool_ids": [],
        },
        db=session,
        current_user=user("enterprise_owner"),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 409
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body(response)["data"]["error_code"] == "default_account_pool_not_found"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 0 and session.rollbacks == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert any(isinstance(item, ProviderAccount) for item in session.added)
