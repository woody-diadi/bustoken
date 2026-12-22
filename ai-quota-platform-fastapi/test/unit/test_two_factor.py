"""TOTP interoperability, encrypted storage, token isolation and reset authorization."""

# 模块说明：实现 test_two_factor 的职责、边界和可观察行为。

# 装配 base64 依赖，使 test_two_factor 使用标准接口完成其职责
import base64

# 装配 timedelta 依赖，使 test_two_factor 使用标准接口完成其职责
from datetime import timedelta

# 装配 json 依赖，使 test_two_factor 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_two_factor 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_two_factor 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_two_factor 使用标准接口完成其职责
import png
import pytest
import qrcode

# 复用真实实现 app.domains.credentials.errors，避免在本模块复制其规则
from app.domains.credentials.errors import AADMismatchError

# 复用真实实现 app.domains.credentials.fakes，避免在本模块复制其规则
from app.domains.credentials.fakes import FakeKeyProvider

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import auth

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import can_access_function

# 复用真实实现 app.domains.platform.schemas.auth，避免在本模块复制其规则
from app.domains.platform.schemas.auth import LoginRequest

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import two_factor_service as service

# 复用真实实现 app.utils.jwt_utils，避免在本模块复制其规则
from app.utils.jwt_utils import generate_token_pair, verify_token

# 复用真实实现 test.unit.test_be08_auth_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_auth_api_matrix import _Session

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import request


# 准备 ROLES，作为当前流程的中间状态或输出数据。
ROLES = (
    "admin",
    "enterprise_owner",
    "department_admin",
    "finance_admin",
    "operations_admin",
    "project_manager",
    "employee",
)


# 业务意图：Construct a user with explicit security defaults and unloaded relationships left empty.
def user(
    user_id: int = 1, role: str = "employee", enterprise_id: int | None = 1, department_id: int | None = 11
) -> User:
    """Construct a user with explicit security defaults and unloaded relationships left empty."""
    # 调用 User 获取 result，供后续业务分支继续处理。
    result = User(
        id=user_id,
        username=f"user-{user_id}",
        role=role,
        enterprise_id=enterprise_id,
        department_id=department_id,
        is_active=True,
        auth_version=0,
        totp_failed_attempts=0,
    )
    # 调用 set_password 完成当前阶段的外部交互或状态处理。
    result.set_password("Test-password-1")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：Use independent RFC 6238 SHA-1 vectors, truncated to Google's six-digit format.
@pytest.mark.parametrize("timestamp,expected", [(59, "287082"), (1111111109, "081804"), (1234567890, "005924")])
def test_rfc6238_sha1_vectors_and_replay(timestamp: int, expected: str) -> None:
    """Use independent RFC 6238 SHA-1 vectors, truncated to Google's six-digit format."""
    # 准备 secret，作为当前流程的中间状态或输出数据。
    secret = b"12345678901234567890"
    # 准备 step，作为当前流程的中间状态或输出数据。
    step = timestamp // 30
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.matching_step(secret, expected, None, timestamp=timestamp) == step
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.matching_step(secret, expected, step, timestamp=timestamp) is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.matching_step(secret, expected, None, timestamp=timestamp + 60) is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.matching_step(secret, expected, None, timestamp=timestamp + 30) == step


# 业务意图：Only exact six-digit ASCII codes may be verified.
@pytest.mark.parametrize("bad_code", ["", "12345", "1234567", "１２３４５６", "abcdef", " 287082"])
def test_malformed_codes_rejected(bad_code: str) -> None:
    """Only exact six-digit ASCII codes may be verified."""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.matching_step(b"12345678901234567890", bad_code, None, timestamp=59) is None


# 业务意图：Cover every role pair and explicitly reject cross-enterprise/department escalation.
@pytest.mark.parametrize("actor_role", ROLES)
@pytest.mark.parametrize("target_role", ROLES)
@pytest.mark.parametrize("same_enterprise,same_department", [(True, True), (True, False), (False, True)])
def test_hierarchy_matrix(actor_role: str, target_role: str, same_enterprise: bool, same_department: bool) -> None:
    """Cover every role pair and explicitly reject cross-enterprise/department escalation."""
    # 调用 User 获取 actor，供后续业务分支继续处理。
    actor = User(id=1, role=actor_role, enterprise_id=1, department_id=11)
    # 调用 User 获取 target，供后续业务分支继续处理。
    target = User(
        id=2, role=target_role, enterprise_id=1 if same_enterprise else 2, department_id=11 if same_department else 12
    )
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = actor_role == "admin" or (
        same_enterprise
        and (
            (actor_role == "enterprise_owner" and target_role not in {"admin", "enterprise_owner"})
            or (actor_role == "department_admin" and target_role == "employee" and same_department)
        )
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.can_reset_two_factor(actor, target) is expected


# 业务意图：Only admin can use privileged reset on self or users without a valid hierarchy.
@pytest.mark.parametrize("role", ROLES)
def test_self_and_missing_scope(role: str) -> None:
    """Only admin can use privileged reset on self or users without a valid hierarchy."""
    # 调用 User 获取 actor，供后续业务分支继续处理。
    actor = User(id=1, role=role, enterprise_id=None, department_id=None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.can_reset_two_factor(actor, actor) is (role == "admin")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.can_reset_two_factor(actor, User(id=2, role="employee")) is (role == "admin")


# 业务意图：QR setup stays disabled; ciphertext cannot be transplanted to another account.
@pytest.mark.asyncio
async def test_enrollment_is_encrypted_pending_and_scoped(monkeypatch: pytest.MonkeyPatch) -> None:
    """QR setup stays disabled; ciphertext cannot be transplanted to another account."""
    # 调用 FakeKeyProvider 获取 provider，供后续业务分支继续处理。
    provider = FakeKeyProvider({"test": bytes(range(32))}, active_key_id="test")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "_credential_key_provider", lambda: provider)
    # 调用 user 获取 account，供后续业务分支继续处理。
    account = user()
    # 调用 start_enrollment 获取 data，供后续业务分支继续处理。
    data = await service.start_enrollment(account)
    # 调用 b32decode 获取 secret，供后续业务分支继续处理。
    secret = base64.b32decode(data["secret"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.totp_secret is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["secret"] not in account.totp_pending_secret
    # 保证内部不变量成立，避免无效状态继续传播。
    prefix, payload = data["qr_code"].split(",", 1)
    assert prefix == "data:image/png;base64"
    image_bytes = base64.b64decode(payload, validate=True)
    assert image_bytes.startswith(b"\x89PNG")
    width, height, pixels, info = png.Reader(bytes=image_bytes).read()
    assert info["greyscale"] and info["bitdepth"] == 1
    uri = service.TOTP(secret, 6, service.hashes.SHA1(), 30).get_provisioning_uri(account.username, "Bustoken")
    qr = qrcode.QRCode()
    qr.add_data(uri)
    matrix = qr.get_matrix()
    assert width == height == len(matrix) * qr.box_size
    for y, row in enumerate(pixels):
        expected = [int(not dark) for dark in matrix[y // qr.box_size] for _ in range(qr.box_size)]
        assert list(row) == expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await service.decrypt_secret(account.id, account.totp_pending_secret) == secret
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AADMismatchError):
        # 调用 decrypt_secret 完成当前阶段的外部交互或状态处理。
        await service.decrypt_secret(2, account.totp_pending_secret)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not account.to_dict()["two_factor_enabled"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "totp_pending_secret" not in account.to_dict()
    # 调用 clear_binding 完成当前阶段的外部交互或状态处理。
    service.clear_binding(account)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.auth_version == 1 and account.totp_pending_secret is None


# 业务意图：Challenge tokens must fail access and refresh verification even with valid signatures.
def test_challenge_is_not_a_session_and_version_is_bound() -> None:
    """Challenge tokens must fail access and refresh verification even with valid signatures."""
    # 调用 user 获取 account，供后续业务分支继续处理。
    account = user()
    # 调用 login_challenge 获取 challenge，供后续业务分支继续处理。
    challenge = service.login_challenge(account)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(challenge) == {"two_factor_required", "challenge_token", "expires_in"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert verify_token(challenge["challenge_token"]) is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert verify_token(challenge["challenge_token"], expected_type="refresh") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert verify_token(challenge["challenge_token"], expected_type="two_factor")["auth_version"] == 0
    # 调用 generate_token_pair 获取 pair，供后续业务分支继续处理。
    pair = generate_token_pair(account.id, account.username, account.role, auth_version=7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert verify_token(pair["token"])["auth_version"] == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert verify_token(pair["refresh_token"], expected_type="refresh")["auth_version"] == 7


# 业务意图：Password knowledge and challenge regeneration cannot clear the second-factor retry budget.
@pytest.mark.asyncio
async def test_failed_codes_lock_without_resetting_by_password(monkeypatch: pytest.MonkeyPatch) -> None:
    """Password knowledge and challenge regeneration cannot clear the second-factor retry budget."""
    # 调用 user 获取 account，供后续业务分支继续处理。
    account = user()
    # 准备 account.totp_secret，作为当前流程的中间状态或输出数据。
    account.totp_secret = "encrypted-test-secret"
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "decrypt_secret", AsyncMock(return_value=b"12345678901234567890"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "matching_step", lambda *_args: None)
    # 遍历 range(5)，逐项执行当前集合的处理逻辑。
    for _ in range(5):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await service.verify_code(account, "111111") == "AUTH_2FA_CODE_INVALID"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.verification_error(account, password="Test-password-1") == "AUTH_2FA_LOCKED"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await service.verify_code(account, "111111") == "AUTH_2FA_LOCKED"
    # 准备 account.totp_locked_until，作为当前流程的中间状态或输出数据。
    account.totp_locked_until = service.utc_now() - timedelta(seconds=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service.verification_error(account) is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert account.totp_failed_attempts == 0


# 业务意图：Both primary authentication paths stop before creating a platform session.
@pytest.mark.asyncio
@pytest.mark.parametrize("sso", [False, True])
async def test_password_and_sso_require_challenge(monkeypatch: pytest.MonkeyPatch, sso: bool) -> None:
    """Both primary authentication paths stop before creating a platform session."""
    # 调用 user 获取 account，供后续业务分支继续处理。
    account = user()
    # 准备 account.totp_secret，作为当前流程的中间状态或输出数据。
    account.totp_secret = "encrypted"
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "get_login_access_error", AsyncMock(return_value=None))
    # 调用 AsyncMock 获取 create_session，供后续业务分支继续处理。
    create_session = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth.AuthService, "create_login_session", create_session)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(auth, "rate_limit_check", AsyncMock(return_value=True))
    # 根据 sso 选择对应业务分支。
    if sso:
        provider = SimpleNamespace(id=7, enterprise_id=account.enterprise_id, require_two_factor=True)
        ticket = {"user_id": 1, "auth_version": 0, "provider_id": 7, "require_two_factor": True}
        redis = SimpleNamespace(getdel=AsyncMock(return_value=json.dumps(ticket)))
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(auth, "get_redis", AsyncMock(return_value=redis))
        response = await auth.exchange_sso_ticket("test-ticket", request(), _Session([provider, account]))
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 login 获取 response，供后续业务分支继续处理。
        response = await auth.login(
            request(), LoginRequest(username=account.username, password="Test-password-1"), _Session([account])
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json.loads(response.body)["data"]["two_factor_required"] is True
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    create_session.assert_not_awaited()


# 业务意图：Security enrollment remains available even when custom function permissions are restricted.
def test_custom_roles_keep_self_service_without_receiving_reset() -> None:
    """Security enrollment remains available even when custom function permissions are restricted."""
    # 调用 user 获取 account，供后续业务分支继续处理。
    account = user()
    # 准备 account.custom_role_id，作为当前流程的中间状态或输出数据。
    account.custom_role_id = 9
    # 保证内部不变量成立，避免无效状态继续传播。
    assert can_access_function(account, "setup_two_factor")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not can_access_function(account, "reset_user_two_factor")
