"""Shared pytest setup for the accounting test suite."""

# 模块说明：实现 conftest 的职责、边界和可观察行为。

# Report names use the same UTC baseline as the domain timestamps.
from datetime import UTC, datetime

# 装配 os 依赖，使 conftest 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 conftest 使用标准接口完成其职责
from pathlib import Path
import secrets

# 装配 sys 依赖，使 conftest 使用标准接口完成其职责
import sys

# 装配 types 依赖，使 conftest 使用标准接口完成其职责
import types

# 装配 Any 依赖，使 conftest 使用标准接口完成其职责
from typing import Any

# Unit and integration fixtures use private authentication state unless explicitly binding a test Redis.
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 conftest 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base


@pytest.fixture(autouse=True)
def isolate_authentication_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent synthetic failed logins from changing a developer's configured Redis authentication state."""

    # Dedicated Redis tests replace this I/O edge with their own private client after fixture initialization.
    from cachetools import TTLCache

    # 复用真实实现 app.core，避免在本模块复制其规则
    from app.core import auth_throttle

    # Give each test an independent outage backend while leaving all production detection logic active.
    monkeypatch.setattr(auth_throttle, "get_redis", AsyncMock(return_value=None))
    # 为 isolate_authentication_guard 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(auth_throttle, "_states", TTLCache(maxsize=20000, ttl=86400))


@pytest.fixture(autouse=True)
def isolate_account_health_redis(monkeypatch):
    """Never let gateway tests mutate a configured deployment's account health.

Dedicated health integration fixtures override this with a private Redis process.
"""

    # 装配 AsyncMock 依赖，使 isolate_account_health_redis 使用标准接口完成其职责
    from unittest.mock import AsyncMock

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import account_health

    # 为 isolate_account_health_redis 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(account_health, "get_redis", AsyncMock(return_value=None))


# Give the test process and its children shared, disposable keys, independent of developer credentials.
os.environ.setdefault("DEBUG", "true")
for _key_name in ("SECRET_KEY", "JWT_SECRET_KEY", "JWT_REFRESH_SECRET_KEY"):
    os.environ[_key_name] = secrets.token_urlsafe(48)

# 根据 sys.platform == 'win32' and 'pwd' not in sys.modules 选择对应业务分支。
if sys.platform == "win32" and "pwd" not in sys.modules:
    # 调用 ModuleType 获取 pwd_mock，供后续业务分支继续处理。
    pwd_mock = types.ModuleType("pwd")

    # 业务意图：封装测试场景使用的类型 _StructPasswd 状态、数据或协议替身。
    class _StructPasswd:
        """封装测试场景使用的类型 _StructPasswd 状态、数据或协议替身。"""

        # 准备 pw_name，作为当前流程的中间状态或输出数据。
        pw_name = "test"
        # 准备 pw_dir，作为当前流程的中间状态或输出数据。
        pw_dir = "/tmp"
        # 准备 pw_shell，作为当前流程的中间状态或输出数据。
        pw_shell = "/bin/bash"
        # 准备 pw_uid，作为当前流程的中间状态或输出数据。
        pw_uid = 0
        # 准备 pw_gid，作为当前流程的中间状态或输出数据。
        pw_gid = 0
        # 准备 pw_gecos，作为当前流程的中间状态或输出数据。
        pw_gecos = ""

        # 业务意图：为测试场景构造 方法 __getitem__ 所需的输入、状态或替身。
        def __getitem__(self, index: int) -> str:
            """为测试场景构造 方法 __getitem__ 所需的输入、状态或替身。"""
            # 准备 values，作为当前流程的中间状态或输出数据。
            values = [self.pw_name, None, self.pw_uid, self.pw_gid, self.pw_gecos, self.pw_dir, self.pw_shell]
            # 准备 value，作为当前流程的中间状态或输出数据。
            value = values[index]
            # 根据 value is None 选择对应业务分支。
            if value is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise IndexError
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return str(value)

    # 准备 pwd_mock.getpwuid，作为当前流程的中间状态或输出数据。
    pwd_mock.getpwuid = lambda _uid: _StructPasswd()  # type: ignore[attr-defined]
    # 准备 pwd_mock.getpwnam，作为当前流程的中间状态或输出数据。
    pwd_mock.getpwnam = lambda _name: _StructPasswd()  # type: ignore[attr-defined]
    # 准备 sys.modules['pwd']，作为当前流程的中间状态或输出数据。
    sys.modules["pwd"] = pwd_mock
    # 根据 not hasattr(os, 'getuid') 选择对应业务分支。
    if not hasattr(os, "getuid"):
        # 准备 os.getuid，作为当前流程的中间状态或输出数据。
        os.getuid = lambda: 0  # type: ignore[attr-defined]


# 业务意图：在收集测试前注册全部领域模型，并配置测试报告。
def pytest_configure(config: Any) -> None:
    """在收集测试前注册全部领域模型，并配置测试报告。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 configure 完成当前阶段的外部交互或状态处理。
    Base.registry.configure()

    # 根据 not config.option.htmlpath 选择对应业务分支。
    if not config.option.htmlpath:
        # 调用 Path 获取 report_dir，供后续业务分支继续处理。
        report_dir = Path("test/report")
        # 调用 mkdir 完成当前阶段的外部交互或状态处理。
        report_dir.mkdir(parents=True, exist_ok=True)
        # Keep report ordering independent of the machine's configured local timezone.
        timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        # 调用 str 获取 config.option.htmlpath，供后续业务分支继续处理。
        config.option.htmlpath = str(report_dir / f"report_{timestamp}.html")
