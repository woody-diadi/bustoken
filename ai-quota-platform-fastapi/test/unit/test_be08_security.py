"""BE-08 branch coverage for security parity."""

# 模块说明：实现 test_be08_security 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 test_be08_security 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 SimpleNamespace 依赖，使 test_be08_security 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_be08_security 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.platform.services.security_service，避免在本模块复制其规则
from app.domains.platform.services.security_service import SecurityService


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, 8, 0, tzinfo=UTC)


# 业务意图：封装测试场景使用的类型 _ScalarResult 状态、数据或协议替身。
class _ScalarResult:
    """封装测试场景使用的类型 _ScalarResult 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, values=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self._values，供后续业务分支继续处理。
        self._values = list(values)

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 first 所需的输入、状态或替身。
    def first(self):
        """为测试场景构造 方法 first 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._values[0] if self._values else None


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
        # 准备 value，作为当前流程的中间状态或输出数据。
        value = self.results.pop(0) if self.results else _ScalarResult()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value


# 业务意图：验证 方法 test_security_ip_whitelist_cache_and_database_paths 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_security_ip_whitelist_cache_and_database_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_security_ip_whitelist_cache_and_database_paths 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.core.cache，避免在本模块复制其规则
    from app.core.cache import ip_whitelist_cache

    # 准备 cached，作为当前流程的中间状态或输出数据。
    cached = None
    # 准备 stored，作为当前流程的中间状态或输出数据。
    stored = []

    # 业务意图：为测试场景构造 方法 get_cached 所需的输入、状态或替身。
    async def get_cached(_kind):
        """为测试场景构造 方法 get_cached 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cached

    # 业务意图：为测试场景构造 方法 set_cached 所需的输入、状态或替身。
    async def set_cached(kind, values, *, rule_exists):
        """为测试场景构造 方法 set_cached 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        stored.append((kind, values, rule_exists))

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(ip_whitelist_cache, "get_cached_whitelist", get_cached)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(ip_whitelist_cache, "set_cached_whitelist", set_cached)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await SecurityService.check_ip_whitelist(_Session([_ScalarResult([])]), "proxy", ""))["passed"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await SecurityService.check_ip_whitelist(_Session([_ScalarResult([])]), "proxy", "192.0.2.1"))["passed"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored[-1] == ("proxy", [], False)

    # 准备 cached，作为当前流程的中间状态或输出数据。
    cached = {"rule_exists": True, "allowed_ips": ["192.0.2.0/24"]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await SecurityService.check_ip_whitelist(_Session([]), "proxy", "192.0.2.2"))["passed"]
    # 准备 cached，作为当前流程的中间状态或输出数据。
    cached = None
    # 调用 SimpleNamespace 获取 rule，供后续业务分支继续处理。
    rule = SimpleNamespace(allowed_ips=["198.51.100.0/24"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await SecurityService.check_ip_whitelist(
            _Session([_ScalarResult([]), _ScalarResult([rule])]),
            "proxy",
            "198.51.100.8",
            enterprise_id=7,
        )
    )["passed"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await SecurityService.check_ip_whitelist(
            _Session([_ScalarResult([]), _ScalarResult([])]),
            "proxy",
            "198.51.100.8",
            enterprise_id=7,
        )
    )["passed"]
