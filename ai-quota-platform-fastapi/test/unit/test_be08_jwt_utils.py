"""覆盖测试模块 test be08 jwt utils 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_jwt_utils 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_jwt_utils 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 SimpleNamespace 依赖，使 test_be08_jwt_utils 使用标准接口完成其职责
from types import SimpleNamespace

# 依赖 jwt 的正式接口处理登录令牌的签名和载荷
import jwt

# 装配 pytest 依赖，使 test_be08_jwt_utils 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import jwt_utils


# 调用 now 获取 NOW，供后续业务分支继续处理。
NOW = datetime.now(UTC)
# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()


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

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value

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


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 准备 self.deleted，作为当前流程的中间状态或输出数据。
        self.deleted = []
        # 准备 self.flushes，作为当前流程的中间状态或输出数据。
        self.flushes = 0

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.results.pop(0)

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)

    # 业务意图：为测试场景构造 方法 delete 所需的输入、状态或替身。
    async def delete(self, value):
        """为测试场景构造 方法 delete 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.deleted.append(value)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 准备 self.flushes，作为当前流程的中间状态或输出数据。
        self.flushes += 1


# 业务意图：验证 方法 test_generate_verify_hash_and_token_pair 覆盖的业务场景、约束条件和异常边界。
def test_generate_verify_hash_and_token_pair() -> None:
    """验证 方法 test_generate_verify_hash_and_token_pair 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 generate_token 获取 token，供后续业务分支继续处理。
    token = jwt_utils.generate_token(1, "user", "admin", 7)
    # 调用 verify_token 获取 payload，供后续业务分支继续处理。
    payload = jwt_utils.verify_token(token)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["user_id"] == 1 and payload["type"] == "access"
    # 调用 generate_token_pair 获取 pair，供后续业务分支继续处理。
    pair = jwt_utils.generate_token_pair(1, "user", "admin", 7, password_hash="hash-v1")
    # 调用 verify_token 获取 refresh_payload，供后续业务分支继续处理。
    refresh_payload = jwt_utils.verify_token(pair["refresh_token"], "refresh")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert refresh_payload["user_id"] == 1
    assert refresh_payload["family"] == pair["token_family"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert refresh_payload["pwd_fp"] == jwt_utils.password_fingerprint("hash-v1")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(jwt_utils.hash_token(token)) == 64
    # 保证内部不变量成立，避免无效状态继续传播。
    assert jwt_utils.verify_token(token, "refresh") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert jwt_utils.verify_token("invalid") is None
    # 调用 encode 获取 expired，供后续业务分支继续处理。
    expired = jwt.encode(
        {"exp": NOW - timedelta(seconds=1), "type": "access"},
        jwt_utils.settings.JWT_SECRET_KEY,
        algorithm="HS256",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert jwt_utils.verify_token(expired) is None


# 业务意图：验证 方法 test_blacklist_queries_insert_and_cleanup 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_blacklist_queries_insert_and_cleanup() -> None:
    """验证 方法 test_blacklist_queries_insert_and_cleanup 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await jwt_utils.is_token_blacklisted(_Session([_Result(value=object())]), "jti")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not await jwt_utils.is_token_blacklisted(_Session([_Result(value=None)]), "jti")
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session()
    # 调用 add_to_blacklist 获取 row，供后续业务分支继续处理。
    row = await jwt_utils.add_to_blacklist(session, "jti", 1, NOW + timedelta(hours=1))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.jti == "jti" and session.added == [row] and session.flushes == 1
    # 准备 expired，作为当前流程的中间状态或输出数据。
    expired = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(values=expired)])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await jwt_utils.cleanup_expired(session) == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.deleted == expired and session.flushes == 1


# 业务意图：验证 方法 test_refresh_rotation_invalid_reuse_inactive_and_success 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_refresh_rotation_invalid_reuse_inactive_and_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_refresh_rotation_invalid_reuse_inactive_and_success 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(jwt_utils, "verify_token", lambda *_a, **_k: None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await jwt_utils.rotate_refresh_token(_Session(), "bad") is None
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(jwt_utils, "verify_token", lambda *_a, **_k: {"jti": "j"})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await jwt_utils.rotate_refresh_token(_Session(), "bad") is None

    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "jti": "old-jti",
        "auth_version": 0,
        "family": "family",
        "user_id": 1,
        "exp": int((NOW + timedelta(days=1)).timestamp()),
        "pwd_fp": jwt_utils.password_fingerprint("hash-v1"),
    }
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(jwt_utils, "verify_token", lambda *_a, **_k: payload)
    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(
        id=1,
        username="user",
        role="admin",
        enterprise_id=7,
        is_active=True,
        auth_version=0,
        password_hash="hash-v1",
    )
    # 调用 SimpleNamespace 获取 used，供后续业务分支继续处理。
    used = SimpleNamespace(used_at=NOW)
    # 调用 _Session 获取 reused，供后续业务分支继续处理。
    reused = _Session([_Result(value=user), _Result(value=used), _Result()])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await jwt_utils.rotate_refresh_token(reused, "old") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert reused.flushes == 1

    # 调用 _Session 获取 inactive，供后续业务分支继续处理。
    inactive = _Session([_Result(value=SimpleNamespace(is_active=False))])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await jwt_utils.rotate_refresh_token(inactive, "old") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(inactive.added) == 0

    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(value=user), _Result(value=None)])
    # 调用 rotate_refresh_token 获取 rotated，供后续业务分支继续处理。
    rotated = await jwt_utils.rotate_refresh_token(session, "old")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rotated["token_family"] == "family"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 2 and session.flushes == 1

    # 调用 SimpleNamespace 获取 existing，供后续业务分支继续处理。
    existing = SimpleNamespace(used_at=None)
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(value=user), _Result(value=existing)])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await jwt_utils.rotate_refresh_token(session, "old") is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert existing.used_at is not None


# 业务意图：验证 方法 test_refresh_rotation_rejects_password_fingerprint_mismatch 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_refresh_rotation_rejects_password_fingerprint_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_refresh_rotation_rejects_password_fingerprint_mismatch 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "jti": "old-jti",
        "auth_version": 0,
        "family": "family",
        "user_id": 1,
        "exp": int((NOW + timedelta(days=1)).timestamp()),
        "pwd_fp": jwt_utils.password_fingerprint("hash-old"),
    }
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(jwt_utils, "verify_token", lambda *_a, **_k: payload)
    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(
        id=1,
        username="user",
        role="admin",
        enterprise_id=7,
        is_active=True,
        auth_version=0,
        password_hash="hash-new",
    )
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(value=user)])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await jwt_utils.rotate_refresh_token(session, "old") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.added == []

    # 调用 pop 完成当前阶段的外部交互或状态处理。
    payload.pop("pwd_fp")
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(value=user)])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await jwt_utils.rotate_refresh_token(session, "old") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.added == []
