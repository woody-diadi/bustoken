"""Exercise local setup and redaction with disposable synthetic credentials."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import secrets
import stat

from dotenv import dotenv_values
from pydantic import ValidationError
import pytest

from app.core.config import Settings
from tools import init_dev_env


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    template = (init_dev_env.ROOT / ".env.example").read_bytes()
    (tmp_path / ".env.example").write_bytes(template)
    monkeypatch.setattr(init_dev_env, "ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["init_dev_env.py"])
    return tmp_path


def test_create_fresh_private_environment_once(checkout: Path, capsys):
    assert init_dev_env.main() == 0
    env = checkout / ".env"
    data = env.read_bytes()
    if os.name == "posix":
        assert stat.S_IMODE(env.stat().st_mode) & 0o077 == 0
    values = dotenv_values(env, interpolate=False)
    keys = [values[k] for k in init_dev_env.SIGNING_KEYS]
    assert all(len(key.encode()) >= 32 for key in keys)
    assert len(set(keys)) == 3
    assert values["MYSQL_DB"] == values["MYSQL_USER"] == "bustoken_dev"
    pepper = json.loads(values["ACCESS_KEY_PEPPERS_JSON"])[values["ACCESS_KEY_ACTIVE_PEPPER_ID"]]
    assert len(base64.b64decode(pepper, validate=True)) == 32
    config = Settings(_env_file=None, **values)
    config.validate_production_config()
    assert config.DEBUG and config.refresh_signing_key() == keys[-1]
    assert init_dev_env.main() == 1
    assert env.read_bytes() == data
    captured = capsys.readouterr()
    assert all(secret not in captured.out + captured.err for secret in [*keys, pepper])
    assert all(secret not in repr(config) + str(config) for secret in [*keys, pepper])


def test_new_checkouts_get_different_material(checkout: Path):
    other = checkout / "other"
    other.mkdir()
    (other / ".env.example").write_bytes((checkout / ".env.example").read_bytes())
    init_dev_env.initialize(checkout)
    init_dev_env.initialize(other)
    left, right = [dotenv_values(d / ".env") for d in (checkout, other)]
    for key in (*init_dev_env.SIGNING_KEYS, "ACCESS_KEY_PEPPERS_JSON"):
        assert left[key] != right[key]


@pytest.mark.skipif(os.name != "posix", reason="POSIX symlink semantics")
def test_does_not_follow_a_dangling_env_symlink(checkout: Path):
    target = checkout / "elsewhere"
    (checkout / ".env").symlink_to(target)
    assert init_dev_env.main() == 1
    assert not target.exists()


@pytest.mark.parametrize("malformed", ["missing", "duplicate", "pepper"])
def test_invalid_template_cannot_leave_a_partial_env(checkout: Path, malformed):
    fixture = checkout / ".env.example"
    text = fixture.read_text(encoding="utf-8")
    if malformed == "missing":
        text = text.replace("\nJWT_SECRET_KEY=", "\n# JWT_SECRET_KEY=")
    elif malformed == "duplicate":
        text += "\nSECRET_KEY=\n"
    else:
        text += "\nACCESS_KEY_PEPPERS_JSON={}\n"
    fixture.write_text(text, encoding="utf-8")
    assert init_dev_env.main() == 1
    assert not (checkout / ".env").exists()


@pytest.mark.parametrize("field", ["SECRET_KEY", "JWT_SECRET_KEY"])
@pytest.mark.parametrize("source", ["template", "short", "reused"])
def test_debug_startup_rejects_public_short_and_reused_keys(field, source, checkout):
    values = {k: secrets.token_urlsafe(48) for k in init_dev_env.SIGNING_KEYS}
    if source == "template":
        values[field] = dotenv_values(checkout / ".env.example")[field]
    elif source == "short":
        values[field] = secrets.token_urlsafe(12)
    else:
        values["SECRET_KEY"] = values["JWT_SECRET_KEY"]
    settings = Settings(_env_file=None, DEBUG=True, **values)
    with pytest.raises(ValueError, match="init_dev_env") as exc:
        settings.validate_production_config()
    assert not any(v in str(exc.value) for v in values.values())


def test_config_diagnostics_exclude_values_and_extras():
    marker = secrets.token_urlsafe(48)
    settings = Settings(_env_file=None, MYSQL_PASSWORD=marker, EXTRA_CREDENTIAL=marker)
    assert marker not in repr(settings) + str(settings)
    assert marker not in str([settings])
    with pytest.raises(ValidationError) as failure:
        Settings(_env_file=None, WEB_CONCURRENCY=marker, REDIS_PASSWORD=marker)
    assert marker not in str(failure.value)
