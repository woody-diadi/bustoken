"""Production startup must require an independent valid Access-Key pepper."""

# 模块说明：实现 test_access_key_pepper_config 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 test_access_key_pepper_config 使用标准接口完成其职责
import base64

# 装配 Path 依赖，使 test_access_key_pepper_config 使用标准接口完成其职责
from pathlib import Path
import secrets

# 装配 pytest 依赖，使 test_access_key_pepper_config 使用标准接口完成其职责
from dotenv import dotenv_values
import pytest

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import key_lifecycle

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import AccessKeyKeyring


# 准备 _CORE_ENV，作为当前流程的中间状态或输出数据。
_CORE_ENV = {
    "DEBUG": "false",
    "SECRET_KEY": "production-secret-key-that-is-not-a-default",
    "JWT_SECRET_KEY": "production-jwt-key-that-is-not-a-default",
    "JWT_REFRESH_SECRET_KEY": secrets.token_urlsafe(48),
    "MYSQL_PASSWORD": "production-mysql-password",
    "REDIS_PASSWORD": "production-redis-password",
    "CORS_ORIGINS": "https://console.example.test",
}


# 业务意图：为测试场景构造 方法 _settings 所需的输入、状态或替身。
def _settings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    extra: dict[str, str] | None = None,
) -> Settings:
    """为测试场景构造 方法 _settings 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {**_CORE_ENV, **(extra or {})}
    # 遍历 {*_CORE_ENV, 'ACCESS_KEY_PEPPERS_JSON', 'ACCESS_KEY_ACTIVE_PEPPER_ID'}，逐项执行当前集合的处理逻辑。
    for key in {
        *_CORE_ENV,
        "ACCESS_KEY_PEPPERS_JSON",
        "ACCESS_KEY_ACTIVE_PEPPER_ID",
    }:
        # 调用 delenv 完成当前阶段的外部交互或状态处理。
        monkeypatch.delenv(key, raising=False)
    # 准备 env_file，作为当前流程的中间状态或输出数据。
    env_file = tmp_path / ".env"
    # 调用 write_text 完成当前阶段的外部交互或状态处理。
    env_file.write_text(
        "\n".join(f"{key}={value}" for key, value in values.items()) + "\n",
        encoding="utf-8",
    )
    # 调用 chdir 完成当前阶段的外部交互或状态处理。
    monkeypatch.chdir(tmp_path)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Settings(_env_file=env_file)


# 业务意图：验证 方法 test_production_rejects_missing_access_key_pepper 覆盖的业务场景、约束条件和异常边界。
def test_production_rejects_missing_access_key_pepper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_production_rejects_missing_access_key_pepper 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _settings 获取 settings，供后续业务分支继续处理。
    settings = _settings(tmp_path, monkeypatch)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError) as error:
        # 调用 validate_production_config 完成当前阶段的外部交互或状态处理。
        settings.validate_production_config()

    # 调用 str 获取 message，供后续业务分支继续处理。
    message = str(error.value)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "ACCESS_KEY_PEPPERS_JSON" in message
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "ACCESS_KEY_ACTIVE_PEPPER_ID" in message


# 业务意图：验证 方法 test_production_rejects_invalid_access_key_pepper 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    "pepper_json",
    [
        "{}",
        '{"active":"not-base64"}',
        '{"active":"c2hvcnQ="}',
        '{"other":"cHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHA="}',
    ],
)
def test_production_rejects_invalid_access_key_pepper(
    pepper_json: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_production_rejects_invalid_access_key_pepper 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _settings 获取 settings，供后续业务分支继续处理。
    settings = _settings(
        tmp_path,
        monkeypatch,
        {
            "ACCESS_KEY_PEPPERS_JSON": pepper_json,
            "ACCESS_KEY_ACTIVE_PEPPER_ID": "active",
        },
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="ACCESS_KEY_PEPPERS_JSON is invalid"):
        # 调用 validate_production_config 完成当前阶段的外部交互或状态处理。
        settings.validate_production_config()


# 业务意图：验证 方法 test_production_accepts_valid_access_key_pepper 覆盖的业务场景、约束条件和异常边界。
def test_production_accepts_valid_access_key_pepper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_production_accepts_valid_access_key_pepper 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 decode 获取 encoded，供后续业务分支继续处理。
    encoded = base64.b64encode(b"p" * 32).decode("ascii")
    # 调用 _settings 获取 settings，供后续业务分支继续处理。
    settings = _settings(
        tmp_path,
        monkeypatch,
        {
            "ACCESS_KEY_PEPPERS_JSON": f'{{"active":"base64:{encoded}"}}',
            "ACCESS_KEY_ACTIVE_PEPPER_ID": "active",
        },
    )

    # 调用 validate_production_config 完成当前阶段的外部交互或状态处理。
    settings.validate_production_config()


# 业务意图：Pydantic .env values need not be copied into ``os.environ``.
def test_runtime_keyrings_accept_values_loaded_by_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pydantic .env values need not be copied into ``os.environ``."""
    # 调用 decode 获取 encoded，供后续业务分支继续处理。
    encoded = base64.b64encode(b"p" * 32).decode("ascii")
    # 调用 delenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.delenv("ACCESS_KEY_PEPPERS_JSON", raising=False)
    # 调用 delenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.delenv("ACCESS_KEY_ACTIVE_PEPPER_ID", raising=False)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        key_lifecycle.settings,
        "ACCESS_KEY_PEPPERS_JSON",
        f'{{"active":"base64:{encoded}"}}',
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        key_lifecycle.settings,
        "ACCESS_KEY_ACTIVE_PEPPER_ID",
        "active",
    )

    # 调用 from_environment 获取 governance_ring，供后续业务分支继续处理。
    governance_ring = key_lifecycle.GovernanceKeyring.from_environment()
    # 调用 from_environment 获取 runtime_ring，供后续业务分支继续处理。
    runtime_ring = AccessKeyKeyring.from_environment()

    # 保证内部不变量成立，避免无效状态继续传播。
    assert governance_ring.active_key_id == "active"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert runtime_ring.active_key_id == "active"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert governance_ring.digest("bt2_test") == runtime_ring.digest("bt2_test")


@pytest.mark.parametrize("invalid", [None, "", "   ", "x" * 31, _CORE_ENV["SECRET_KEY"], _CORE_ENV["JWT_SECRET_KEY"]])
def test_refresh_secret_must_be_explicit_and_independent(tmp_path, monkeypatch, invalid):
    if invalid is None:
        monkeypatch.delenv("JWT_REFRESH_SECRET_KEY", raising=False)
        monkeypatch.delitem(_CORE_ENV, "JWT_REFRESH_SECRET_KEY")
        extra = {}
    else:
        extra = {"JWT_REFRESH_SECRET_KEY": invalid}
    encoded = base64.b64encode(b"p" * 32).decode("ascii")
    settings = _settings(tmp_path, monkeypatch, {
        **extra,
        "ACCESS_KEY_PEPPERS_JSON": f'{{"active":"base64:{encoded}"}}',
        "ACCESS_KEY_ACTIVE_PEPPER_ID": "active",
    })
    with pytest.raises(ValueError, match="JWT_REFRESH_SECRET_KEY") as failed:
        settings.validate_production_config()
    if invalid and invalid.strip():
        assert invalid not in str(failed.value)


def test_debug_refresh_keys_are_independent_and_process_local():
    first = Settings(DEBUG=True, JWT_REFRESH_SECRET_KEY="")
    second = Settings(DEBUG=True, JWT_REFRESH_SECRET_KEY="")
    assert len(first.refresh_signing_key().encode()) >= 32
    assert first.refresh_signing_key() != first.JWT_SECRET_KEY
    assert first.refresh_signing_key() != second.refresh_signing_key()
    assert first.refresh_signing_key() not in repr(first)

def _production_keys(tmp_path, monkeypatch, extra):
    pepper = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
    return _settings(tmp_path, monkeypatch, {
        "ACCESS_KEY_PEPPERS_JSON": '{"active":"' + pepper + '"}',
        "ACCESS_KEY_ACTIVE_PEPPER_ID": "active",
        **extra,
    })


@pytest.mark.parametrize("name", ["SECRET_KEY", "JWT_SECRET_KEY", "JWT_REFRESH_SECRET_KEY"])
@pytest.mark.parametrize("source", ["SECRET_KEY", "JWT_SECRET_KEY"])
def test_public_example_is_never_a_signing_key(tmp_path, monkeypatch, name, source):
    values = dotenv_values(Path(__file__).resolve().parents[2] / ".env.example", interpolate=False)
    sample = values[source]
    assert sample
    config = _production_keys(tmp_path, monkeypatch, {name: sample})
    with pytest.raises(ValueError, match=name) as failure:
        config.validate_production_config()
    assert sample not in str(failure.value)


@pytest.mark.parametrize("name", ["SECRET_KEY", "JWT_SECRET_KEY"])
@pytest.mark.parametrize("size", [0, 1, 31])
def test_short_production_signing_key_is_rejected(tmp_path, monkeypatch, name, size):
    value = secrets.token_urlsafe(32)[:size]
    config = _production_keys(tmp_path, monkeypatch, {name: value})
    with pytest.raises(ValueError, match=name) as failure:
        config.validate_production_config()
    if size == 31:
        assert value not in str(failure.value)


def test_production_access_key_is_independent_of_app_key(tmp_path, monkeypatch):
    shared = secrets.token_urlsafe(48)
    config = _production_keys(tmp_path, monkeypatch, {"SECRET_KEY": shared, "JWT_SECRET_KEY": shared})
    with pytest.raises(ValueError, match="JWT_SECRET_KEY") as failure:
        config.validate_production_config()
    assert shared not in str(failure.value)


def test_signing_key_byte_boundary(tmp_path, monkeypatch):
    values = {name: secrets.token_urlsafe(32)[:32] for name in ("SECRET_KEY", "JWT_SECRET_KEY", "JWT_REFRESH_SECRET_KEY")}
    config = _production_keys(tmp_path, monkeypatch, values)
    config.validate_production_config()
