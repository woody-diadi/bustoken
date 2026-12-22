"""覆盖测试模块 test be08 supply mutation matrix 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_supply_mutation_matrix 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 json 依赖，使 test_be08_supply_mutation_matrix 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_be08_supply_mutation_matrix 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_supply_mutation_matrix 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_supply_mutation_matrix 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import (
    QuotaAcquisitionMode,
    QuotaAuthScheme,
    QuotaObservationStatus,
    QuotaResourceMode,
)

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session, request, user


# 业务意图：为测试场景构造 方法 public 所需的输入、状态或替身。
@pytest.fixture
def public(monkeypatch):
    """为测试场景构造 方法 public 所需的输入、状态或替身。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        api,
        "_public",
        lambda value, **_kwargs: {
            "id": getattr(value, "id", None),
            "scope_key": getattr(value, "scope_key", None),
        },
    )


# 业务意图：封装测试场景使用的类型 _ScalarSequenceSession 状态、数据或协议替身。
class _ScalarSequenceSession(Session):
    """封装测试场景使用的类型 _ScalarSequenceSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, responses=(), scalars=()):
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


# 业务意图：验证 方法 test_bind_quota_source_permission_clear_missing_and_success 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_bind_quota_source_permission_clear_missing_and_success(public) -> None:
    """验证 方法 test_bind_quota_source_permission_clear_missing_and_success 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 bind_quota_source 获取 denied，供后续业务分支继续处理。
    denied = await api.bind_quota_source(3, request(), {}, 7, Session(), user("employee"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert denied.status_code == 403
    # 调用 bind_quota_source 获取 missing，供后续业务分支继续处理。
    missing = await api.bind_quota_source(3, request(), {}, 7, Session(), user("enterprise_owner"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing.status_code == 404

    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(
        id=3,
        provider_id=2,
        availability_mode="prepaid_balance",
        enterprise_id=7,
        scope="enterprise",
        scope_key="enterprise:7",
        quota_source_id=9,
        quota_source_scope_key="system",
        version=1,
    )
    # 调用 _ScalarSequenceSession 获取 cleared_session，供后续业务分支继续处理。
    cleared_session = _ScalarSequenceSession([Result([account])], [None])
    # 调用 bind_quota_source 获取 cleared，供后续业务分支继续处理。
    cleared = await api.bind_quota_source(
        3,
        request(),
        {"quota_source_id": None},
        7,
        cleared_session,
        user("enterprise_owner"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cleared.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.quota_source_id is None and account.version == 2

    # 调用 SimpleNamespace 获取 source，供后续业务分支继续处理。
    source = SimpleNamespace(
        id=11,
        provider_id=2,
        resource_mode="prepaid_balance",
        scope_key="enterprise:7",
        poll_enabled=False,
    )
    # 调用 _ScalarSequenceSession 获取 bound_session，供后续业务分支继续处理。
    bound_session = _ScalarSequenceSession([Result([account])], [source, None])
    # 调用 bind_quota_source 获取 bound，供后续业务分支继续处理。
    bound = await api.bind_quota_source(
        3,
        request(),
        {"quota_source_id": 11},
        7,
        bound_session,
        user("enterprise_owner"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert bound.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.quota_source_id == 11
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.quota_source_scope_key == "enterprise:7"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert bound_session.refreshed == [account]


# 业务意图：验证 方法 test_create_update_and_delete_quota_source 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_create_update_and_delete_quota_source(monkeypatch, public) -> None:
    """验证 方法 test_create_update_and_delete_quota_source 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 provider，供后续业务分支继续处理。
    provider = SimpleNamespace(
        id=2,
        enterprise_id=None,
        scope="system",
        scope_key="system",
    )
    # 调用 SimpleNamespace 获取 validated，供后续业务分支继续处理。
    validated = SimpleNamespace(approved_ips=("192.0.2.1",))
    # 调用 SimpleNamespace 获取 validator，供后续业务分支继续处理。
    validator = SimpleNamespace(validate=AsyncMock(return_value=validated))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "QuotaSourceValidator", lambda _resolver: validator)
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = {
        "enterprise_id": 7,
        "provider_id": 2,
        "name": "quota-http",
        "resource_mode": "prepaid_balance",
        "acquisition_mode": "active_http",
        "request": {
            "method": "GET",
            "url": "https://quota.example.test/current",
            "auth_scheme": "none",
        },
        "mapping": {"balance:USD.remaining_value": {"path": "$.remaining"}},
        "poll_policy": {"interval_seconds": 3600},
    }
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session([Result([provider])])
    # 调用 create_quota_source 获取 response，供后续业务分支继续处理。
    response = await api.create_quota_source(request(), body, db, user("enterprise_owner"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 201 and len(db.added) == 1
    # 准备 source，作为当前流程的中间状态或输出数据。
    source = db.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source.resource_mode == QuotaResourceMode.PREPAID_BALANCE.value
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source.acquisition_mode == QuotaAcquisitionMode.ACTIVE_HTTP.value
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source.auth_scheme == QuotaAuthScheme.NONE.value
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source.poll_interval_seconds == 3600
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source.enabled is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source.request_config["approved_ips"] == ["192.0.2.1"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source.scope == "enterprise"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source.scope_key == "enterprise:7"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert source.provider_scope_key == "system"

    # 调用 object 获取 source.verified_at，供后续业务分支继续处理。
    source.verified_at = object()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_quota_source", AsyncMock(return_value=source))
    # 调用 AsyncMock 获取 sync，供后续业务分支继续处理。
    sync = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_sync_source_poll_states", sync)
    # 本例只覆盖接口编排；原子版本写入由独立会话的版本竞争回归验证。
    monkeypatch.setattr(api, "_advance_quota_source_version", AsyncMock())
    # 调用 update_quota_source 获取 enabled，供后续业务分支继续处理。
    enabled = await api.update_quota_source(
        source.id,
        request(),
        {"enterprise_id": 7, "enabled": True},
        db=Session(),
        current_user=user("enterprise_owner"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert enabled.status_code == 200 and source.enabled is True
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    sync.assert_awaited_once()

    # 调用 Session 获取 delete_session，供后续业务分支继续处理。
    delete_session = Session(scalar=0)
    # 调用 delete_quota_source 获取 deleted，供后续业务分支继续处理。
    deleted = await api.delete_quota_source(
        source.id,
        request(),
        enterprise_id=7,
        db=delete_session,
        current_user=user("enterprise_owner"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert deleted.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert delete_session.deleted == [source]

    # 调用 create_quota_source 获取 missing_provider，供后续业务分支继续处理。
    missing_provider = await api.create_quota_source(
        request(),
        body,
        Session([Result()]),
        user("enterprise_owner"),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing_provider.status_code == 404


# 业务意图：验证 方法 test_test_quota_source_returns_redacted_request_summary 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_test_quota_source_returns_redacted_request_summary(monkeypatch) -> None:
    """验证 方法 test_test_quota_source_returns_redacted_request_summary 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 source，供后续业务分支继续处理。
    source = SimpleNamespace(
        id=11,
        scope="enterprise",
        enterprise_id=7,
        scope_key="enterprise:7",
        version=1,
        auth_scheme="bearer_api_key",
        request_config={
            "method": "GET",
            "url": "https://quota.example.test/current",
            "headers": {
                "X-Auth": "secret-auth",
                "X-Subscription-Key": "secret-subscription",
            },
        },
    )
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(
        id=41,
        account_label="primary",
        auth_scheme="api_key",
    )
    # 调用 SimpleNamespace 获取 result，供后续业务分支继续处理。
    result = SimpleNamespace(
        status=QuotaObservationStatus.SUCCEEDED,
        # 结果必须遵守运行时契约，明确标识实际测试的配置版本。
        source_version="v1",
        resources=(),
        failure=None,
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_quota_source", AsyncMock(return_value=source))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_account", AsyncMock(return_value=account))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "test_quota_source", AsyncMock(return_value=result))
    # 脱敏摘要测试隔离数据库条件写入，真实并发语义在持久化回归中覆盖。
    monkeypatch.setattr(api, "_advance_quota_source_version", AsyncMock())

    # 调用 test_saved_quota_source 获取 response，供后续业务分支继续处理。
    response = await api.test_saved_quota_source(
        source.id,
        request(),
        {"enterprise_id": 7, "account_id": account.id},
        db=Session(),
        current_user=user("enterprise_owner"),
    )

    # 准备 data，作为当前流程的中间状态或输出数据。
    data = json.loads(response.body)["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["request_summary"] == {
        "method": "GET",
        "url": "https://quota.example.test/current",
        "headers": {
            "Accept": "application/json",
            "Authorization": "Bearer ********",
            "X-Auth": "********",
            "X-Subscription-Key": "********",
        },
        "body": None,
        "auth_scheme": "bearer_api_key",
        "credential_source": {
            "account_id": 41,
            "account_label": "primary",
            "account_auth_scheme": "api_key",
        },
    }


# 业务意图：验证 方法 test_public_quota_source_request_config_is_redacted 覆盖的业务场景、约束条件和异常边界。
def test_public_quota_source_request_config_is_redacted(monkeypatch) -> None:
    """验证 方法 test_public_quota_source_request_config_is_redacted 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 source，供后续业务分支继续处理。
    # 使用真实模型字段构造完整编辑定义，同时验证两种公开视图均脱敏。
    source = api.ProviderQuotaSource(
        request_config={
            "method": "GET",
            "url": "https://quota.example.test/token/secret?token=secret",
            "headers": {
                "Accept": "secret-accept",
                "X-Subscription-Key": "secret-subscription",
            },
        }
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_public", lambda value, **_kwargs: {"id": 11})

    # 调用 _quota_source_public 获取 public，供后续业务分支继续处理。
    public = api._quota_source_public(source)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert public["definition"]["request"]["headers"] == public["request_config"]["headers"]
    # 核对 public 满足 public_quota_source_request_config_is_redacted 的预期契约
    assert public["definition"]["request"]["url"] == public["request_config"]["url"]
    # 核对 public 满足 public_quota_source_request_config_is_redacted 的预期契约
    assert public["request_config"] == {
        "method": "GET",
        "url": "https://quota.example.test/token/secret",
        "headers": {
            "Accept": "********",
            "X-Subscription-Key": "********",
        },
    }


# 业务意图：验证 方法 test_public_does_not_trigger_expired_attribute_reload 覆盖的业务场景、约束条件和异常边界。
def test_public_does_not_trigger_expired_attribute_reload(monkeypatch) -> None:
    """验证 方法 test_public_does_not_trigger_expired_attribute_reload 覆盖的业务场景、约束条件和异常边界。"""

    # 装配 datetime 依赖，使 test_public_does_not_trigger_expired_attribute_reload 使用标准接口完成其职责
    from datetime import datetime

    # 装配 ClassVar 依赖，使 test_public_does_not_trigger_expired_attribute_reload 使用标准接口完成其职责
    from typing import ClassVar

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import model_support

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import api_support

    # 业务意图：封装测试场景使用的类型 Column 状态、数据或协议替身。
    class Column:
        """封装测试场景使用的类型 Column 状态、数据或协议替身。"""

        # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
        def __init__(self, name: str) -> None:
            """初始化 方法 __init__ 所属对象的状态和依赖。"""
            # 准备 self.name，作为当前流程的中间状态或输出数据。
            self.name = name

    # 业务意图：封装测试场景使用的类型 Table 状态、数据或协议替身。
    class Table:
        """封装测试场景使用的类型 Table 状态、数据或协议替身。"""

        # 准备 columns，作为当前流程的中间状态或输出数据。
        columns: ClassVar[list[Column]] = [
            Column("id"),
            Column("updated_at"),
            Column("version"),
        ]

    # 业务意图：封装测试场景使用的类型 Model 状态、数据或协议替身。
    class Model:
        """封装测试场景使用的类型 Model 状态、数据或协议替身。"""

        # 调用 Table 获取 __table__，供后续业务分支继续处理。
        __table__ = Table()
        # 准备 id，作为当前流程的中间状态或输出数据。
        id = 1
        # 准备 version，作为当前流程的中间状态或输出数据。
        version = 2

        # 业务意图：为测试场景构造 方法 updated_at 所需的输入、状态或替身。
        @property
        def updated_at(self):
            """为测试场景构造 方法 updated_at 所需的输入、状态或替身。"""
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("greenlet_spawn has not been called; cannot reload expired column")

    # 业务意图：封装测试场景使用的类型 State 状态、数据或协议替身。
    class State:
        """封装测试场景使用的类型 State 状态、数据或协议替身。"""

        # 准备 dict，作为当前流程的中间状态或输出数据。
        dict: ClassVar[dict[str, int]] = {"id": 1, "version": 2}
        # 准备 unloaded，作为当前流程的中间状态或输出数据。
        unloaded: ClassVar[set[str]] = {"updated_at"}
        # 准备 expired_attributes，作为当前流程的中间状态或输出数据。
        expired_attributes: ClassVar[set[str]] = {"updated_at"}
        # 准备 committed_state，作为当前流程的中间状态或输出数据。
        committed_state: ClassVar[dict[str, datetime]] = {"updated_at": datetime(2026, 8, 18, 10, 0, 0)}

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(model_support, "sa_inspect", lambda _model: State())

    # 调用 _public 获取 payload，供后续业务分支继续处理。
    payload = api_support._public(Model())

    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["id"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["version"] == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["updated_at"] == "2026-08-18T10:00:00+00:00"
