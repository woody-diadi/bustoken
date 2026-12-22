"""覆盖测试模块 test be08 runtime composition 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_runtime_composition 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 base64 依赖，使 test_be08_runtime_composition 使用标准接口完成其职责
import base64

# 装配 UTC, datetime, timedelta, timezone 依赖，使 test_be08_runtime_composition 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta, timezone

# 装配 Decimal 依赖，使 test_be08_runtime_composition 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 test_be08_runtime_composition 使用标准接口完成其职责
import hashlib

# 装配 SimpleNamespace 依赖，使 test_be08_runtime_composition 使用标准接口完成其职责
from types import SimpleNamespace

# Observe runtime adapter registration without contacting external infrastructure.
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_runtime_composition 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import AccountingScope

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import AccessKey

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import (
    AccessKeyAuthenticator,
    AccessKeyKeyring,
    AuthenticatedAccessKey,
    DomainRuntimeError,
    ScopeResolver,
    _decode_key_material,
    _fingerprint_keyring,
    _json_value,
    configure_gateway_runtime,
    db_datetime,
    model_public_dict,
    utc_value,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, 12, tzinfo=UTC)


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, value=None, values=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.value，作为当前流程的中间状态或输出数据。
        self.value = value
        # 调用 list 获取 self.values，供后续业务分支继续处理。
        self.values = list(values)

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.values

    # Joined scope returns a row pair, while existing scalar fixtures retain their prior API.
    def one_or_none(self):
        """Return the joined project/allocation result."""
        # Preserve the missing-row branch for scope rejection tests.
        return self.value

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.results.pop(0)

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, _model, _identity):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(is_active=True)


# 业务意图：为测试场景构造 方法 _key 所需的输入、状态或替身。
def _key(**changes):
    """为测试场景构造 方法 _key 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "id": 5,
        "enterprise_id": 7,
        "owner_user_id": 9,
        "key_prefix": "bt2_012345678901",
        "key_hash": b"x" * 32,
        "pepper_key_id": "active",
        "status": "active",
        "scope_type": "department",
        "department_id": 11,
        "project_id": None,
        "project_department_allocation_id": None,
        "allowed_client_types": ["api"],
        "expires_at": None,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：为测试场景构造 方法 _user 所需的输入、状态或替身。
def _user(**changes):
    """为测试场景构造 方法 _user 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "id": 9,
        "enterprise_id": 7,
        "department_id": 11,
        "role": "employee",
        "is_active": True,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：验证 方法 test_runtime_serialization_and_time_helpers 覆盖的业务场景、约束条件和异常边界。
def test_runtime_serialization_and_time_helpers() -> None:
    """验证 方法 test_runtime_serialization_and_time_helpers 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert db_datetime(NOW).tzinfo is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert utc_value(None) is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert utc_value(NOW.replace(tzinfo=None)).tzinfo is UTC
    # 保证内部不变量成立，避免无效状态继续传播。
    assert utc_value(NOW.astimezone(timezone(timedelta(hours=8)))) == NOW
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_value(Decimal("1.25")) == "1.25"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_value(NOW).endswith("+00:00")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_value(b"ab") == "6162"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_value({1: (Decimal("2"), b"x")}) == {"1": ["2", "78"]}

    # 调用 AccessKey 获取 row，供后续业务分支继续处理。
    row = AccessKey(key_prefix="public", key_hash=b"secret", pepper_key_id="active")
    # 调用 model_public_dict 获取 public，供后续业务分支继续处理。
    public = model_public_dict(row, secret_fields=("key_hash",))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert public["key_prefix"] == "public"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "key_hash" not in public


# 业务意图：验证 方法 test_decode_key_material_and_keyring_environment 覆盖的业务场景、约束条件和异常边界。
def test_decode_key_material_and_keyring_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """验证 方法 test_decode_key_material_and_keyring_environment 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 digest 获取 material，供后续业务分支继续处理。
    material = hashlib.sha256(b"runtime-key-material").digest()
    # 调用 decode 获取 encoded，供后续业务分支继续处理。
    encoded = base64.b64encode(material).decode()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _decode_key_material(f"base64:{encoded}", "key") == material
    # 遍历 (None, '', '***', base64.b64encode(b'short').decode())，逐项执行当前集合的处理逻辑。
    for value in (None, "", "***", base64.b64encode(b"short").decode()):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(ValueError):
            # 调用 _decode_key_material 完成当前阶段的外部交互或状态处理。
            _decode_key_material(value, "key")

    # 调用 setenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.setenv("ACCESS_KEY_PEPPERS_JSON", '{"active":"base64:' + encoded + '"}')
    # 调用 setenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.setenv("ACCESS_KEY_ACTIVE_PEPPER_ID", "active")
    # 调用 from_environment 获取 ring，供后续业务分支继续处理。
    ring = AccessKeyKeyring.from_environment()
    # 调用 generate 获取 (raw, prefix, digest, key_id)，供后续业务分支继续处理。
    raw, prefix, digest, key_id = ring.generate()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert raw.startswith("bt2_") and prefix == raw[:16]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert digest == ring.digest(raw)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert key_id == "active"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(DomainRuntimeError, match="access_key_pepper_unavailable"):
        # 调用 digest 完成当前阶段的外部交互或状态处理。
        ring.digest(raw, key_id="missing")

    # 调用 setenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.setenv("ACCESS_KEY_PEPPERS_JSON", "[]")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(DomainRuntimeError, match="keyring must be an object"):
        # 调用 from_environment 完成当前阶段的外部交互或状态处理。
        AccessKeyKeyring.from_environment()

    # 调用 setenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.setenv("CREDENTIAL_FINGERPRINT_KEYS_JSON", '{"active":"' + encoded + '"}')
    # 调用 setenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.setenv("CREDENTIAL_FINGERPRINT_ACTIVE_KEY_ID", "active")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _fingerprint_keyring().active_key_id == "active"
    # 调用 setenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.setenv("CREDENTIAL_FINGERPRINT_KEYS_JSON", "[]")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(DomainRuntimeError, match="fingerprint keyring must be an object"):
        # 调用 _fingerprint_keyring 完成当前阶段的外部交互或状态处理。
        _fingerprint_keyring()


# 业务意图：验证 方法 test_access_key_authenticator_success_and_failures 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_access_key_authenticator_success_and_failures() -> None:
    """验证 方法 test_access_key_authenticator_success_and_failures 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 AccessKeyKeyring 获取 ring，供后续业务分支继续处理。
    ring = AccessKeyKeyring({"active": b"p" * 32}, active_key_id="active")
    # 准备 raw，作为当前流程的中间状态或输出数据。
    raw = "bt2_" + "a" * 40
    # 调用 _key 获取 key，供后续业务分支继续处理。
    key = _key(key_prefix=raw[:16], key_hash=ring.digest(raw))
    # 调用 _user 获取 user，供后续业务分支继续处理。
    user = _user()
    # 调用 authenticate 获取 authenticated，供后续业务分支继续处理。
    authenticated = await AccessKeyAuthenticator(ring).authenticate(
        _Session([_Result(values=[(key, user, SimpleNamespace(is_active=True))])]), raw
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert authenticated.key is key and authenticated.user is user

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(DomainRuntimeError, match="invalid API key"):
        # 调用 authenticate 完成当前阶段的外部交互或状态处理。
        await AccessKeyAuthenticator(ring).authenticate(_Session([]), "short")
    # 调用 _key 获取 expired，供后续业务分支继续处理。
    expired = _key(key_prefix=raw[:16], key_hash=ring.digest(raw), expires_at=NOW - timedelta(days=1))
    # 调用 _key 获取 revoked，供后续业务分支继续处理。
    revoked = _key(key_prefix=raw[:16], key_hash=ring.digest(raw), status="revoked")
    # 调用 _key 获取 wrong_pepper，供后续业务分支继续处理。
    wrong_pepper = _key(key_prefix=raw[:16], key_hash=ring.digest(raw), pepper_key_id="gone")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(DomainRuntimeError, match="invalid API key"):
        # 调用 authenticate 完成当前阶段的外部交互或状态处理。
        await AccessKeyAuthenticator(ring).authenticate(
            _Session([_Result(values=[(candidate, user, None) for candidate in (expired, revoked, wrong_pepper)])]), raw
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(DomainRuntimeError, match="access_key_owner_unavailable"):
        # 调用 authenticate 完成当前阶段的外部交互或状态处理。
        await AccessKeyAuthenticator(ring).authenticate(_Session([_Result(values=[(key, None, None)])]), raw)


# 业务意图：验证 方法 test_scope_resolver_department_project_and_rejections 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_scope_resolver_department_project_and_rejections() -> None:
    """验证 方法 test_scope_resolver_department_project_and_rejections 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ScopeResolver 获取 resolver，供后续业务分支继续处理。
    resolver = ScopeResolver()
    # 调用 SimpleNamespace 获取 department，供后续业务分支继续处理。
    department = SimpleNamespace(id=11)
    # 调用 AuthenticatedAccessKey 获取 auth，供后续业务分支继续处理。
    auth = AuthenticatedAccessKey(_key(), _user())
    # 调用 resolve 获取 scope，供后续业务分支继续处理。
    scope = await resolver.resolve(_Session([_Result(value=department)]), auth, client_type="api", now=NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert scope.accounting_scope is AccountingScope.DEPARTMENT
    # 保证内部不变量成立，避免无效状态继续传播。
    assert scope.department_id == 11

    # 调用 SimpleNamespace 获取 project，供后续业务分支继续处理。
    project = SimpleNamespace(id=21)
    # 调用 SimpleNamespace 获取 allocation，供后续业务分支继续处理。
    allocation = SimpleNamespace(id=22, project_id=21, department_id=11)
    # 调用 AuthenticatedAccessKey 获取 project_auth，供后续业务分支继续处理。
    project_auth = AuthenticatedAccessKey(
        _key(scope_type="project", department_id=None, project_id=21, project_department_allocation_id=22),
        _user(),
    )
    # 调用 resolve 获取 scope，供后续业务分支继续处理。
    scope = await resolver.resolve(
        _Session([_Result(value=department), _Result(value=(project, allocation))]),
        project_auth,
        client_type="api",
        now=NOW,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert scope.accounting_scope is AccountingScope.PROJECT
    # 保证内部不变量成立，避免无效状态继续传播。
    assert scope.project_department_allocation_id == 22

    # 准备 cases，作为当前流程的中间状态或输出数据。
    cases = [
        (AuthenticatedAccessKey(_key(), _user()), "browser", [], "client_type_not_allowed"),
        (
            AuthenticatedAccessKey(_key(allowed_client_types=[]), _user()),
            "api",
            [],
            "client_type_not_allowed",
        ),
        (
            AuthenticatedAccessKey(_key(), _user(role="enterprise_owner")),
            "api",
            [],
            "access_key_caller_role_forbidden",
        ),
        (
            AuthenticatedAccessKey(_key(), _user(role="finance_admin")),
            "api",
            [],
            "access_key_caller_role_forbidden",
        ),
        (
            AuthenticatedAccessKey(_key(), _user(role="admin")),
            "api",
            [],
            "access_key_caller_role_forbidden",
        ),
        (
            AuthenticatedAccessKey(_key(), _user(role="project_manager")),
            "api",
            [],
            "access_key_caller_role_forbidden",
        ),
        (
            AuthenticatedAccessKey(_key(owner_user_id=99), _user()),
            "api",
            [],
            "access_key_owner_scope_mismatch",
        ),
        (AuthenticatedAccessKey(_key(), _user(department_id=None)), "api", [], "user_scope_incomplete"),
        (auth, "api", [_Result(value=None)], "primary_department_unavailable"),
        (
            AuthenticatedAccessKey(_key(department_id=None), _user()),
            "api",
            [_Result(value=department)],
            "access_key_scope_invalid",
        ),
        (
            AuthenticatedAccessKey(_key(department_id=12), _user()),
            "api",
            [_Result(value=department)],
            "access_key_scope_invalid",
        ),
        (
            project_auth,
            "api",
            [_Result(value=department), _Result(value=None)],
            "access_key_scope_unavailable",
        ),
    ]
    # 遍历 cases，逐项执行当前集合的处理逻辑。
    for case_auth, client_type, results, code in cases:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(DomainRuntimeError, match=code):
            # 调用 resolve 完成当前阶段的外部交互或状态处理。
            await resolver.resolve(_Session(results), case_auth, client_type=client_type, now=NOW)


# 业务意图：Registration must affect the built runtime; removal must stop invoking the adapter.
async def test_runtime_builder_registration(monkeypatch: pytest.MonkeyPatch) -> None:
    """Registration must affect the built runtime; removal must stop invoking the adapter."""

    # Use the actual runtime composition entry point and a valid, unbound session factory.
    from sqlalchemy.ext.asyncio import async_sessionmaker

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import runtime

    # 复用真实实现 app.utils，避免在本模块复制其规则
    from app.utils import redis_client

    # Replace external resources while preserving the registry and build behavior under test.
    factory = async_sessionmaker()
    # 准备 (redis, keyring, adapter)，作为当前流程的中间状态或输出数据。
    redis, keyring, adapter = object(), object(), object()
    # 调用 AsyncMock 获取 builder，供后续业务分支继续处理。
    builder = AsyncMock(return_value={"gateway_adapter": adapter})
    # Restore the process-wide registration after the test so later runtime tests remain independent.
    monkeypatch.setattr(runtime, "_gateway_runtime_builder", runtime._gateway_runtime_builder)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(redis_client, "get_redis", AsyncMock(return_value=redis))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(AccessKeyKeyring, "from_environment", lambda: keyring)

    # Registration succeeds only if building the runtime actually installs and calls the adapter.
    configure_gateway_runtime(builder)
    # 调用 build_runtime 获取 configured，供后续业务分支继续处理。
    configured = await runtime.build_runtime(session_factory=factory)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert configured["gateway_adapter"] is adapter
    # 保证内部不变量成立，避免无效状态继续传播。
    assert configured["redis"] is redis and configured["session_factory"] is factory
    # 保证内部不变量成立，避免无效状态继续传播。
    assert configured["keyring"] is keyring
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    builder.assert_awaited_once_with(factory, configured)

    # Clearing registration must remove the adapter and prevent another builder invocation.
    configure_gateway_runtime(None)
    # 调用 build_runtime 获取 unconfigured，供后续业务分支继续处理。
    unconfigured = await runtime.build_runtime(session_factory=factory)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "gateway_adapter" not in unconfigured
    # 保证内部不变量成立，避免无效状态继续传播。
    assert unconfigured["redis"] is redis and unconfigured["session_factory"] is factory
    # 保证内部不变量成立，避免无效状态继续传播。
    assert builder.await_count == 1
