"""Behavioral coverage for local-inference supply security and state transitions."""

# 模块说明：实现 test_local_inference_behavior 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_local_inference_behavior 使用标准接口完成其职责
import asyncio

# 装配 deque 依赖，使 test_local_inference_behavior 使用标准接口完成其职责
from collections import deque

# 装配 Decimal 依赖，使 test_local_inference_behavior 使用标准接口完成其职责
from decimal import Decimal

# Inspect response payloads as well as status codes for authorized readers.
import json

# 装配 SimpleNamespace 依赖，使 test_local_inference_behavior 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_local_inference_behavior 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_local_inference_behavior 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.domains.supply.local_inference_api，避免在本模块复制其规则
import app.domains.supply.local_inference_api as api

# 复用真实实现 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import (
    ControlledHttpClient,
    LocalInferenceError,
    NetworkPolicySnapshot,
    _validate_target,
    validate_adapter_config,
)

# 复用真实实现 app.domains.supply.local_inference_service，避免在本模块复制其规则
import app.domains.supply.local_inference_service as service

# Use persisted-model shapes for the policy, provider and synchronization read projections.
from app.domains.supply.models import LocalInferenceModelSync, LocalInferenceNetworkPolicy, Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel


# 业务意图：封装测试场景使用的类型 FakeResult 状态、数据或协议替身。
class FakeResult:
    """封装测试场景使用的类型 FakeResult 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.rows，作为当前流程的中间状态或输出数据。
        self.rows = rows

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list(self.rows)

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows[0] if self.rows else None


# 业务意图：封装测试场景使用的类型 FakeSession 状态、数据或协议替身。
class FakeSession:
    """封装测试场景使用的类型 FakeSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, scalars=(), executes=(), gets=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 deque 获取 self.scalar_values，供后续业务分支继续处理。
        self.scalar_values = deque(scalars)
        # 调用 deque 获取 self.execute_values，供后续业务分支继续处理。
        self.execute_values = deque(executes)
        # 准备 self.gets，作为当前流程的中间状态或输出数据。
        self.gets = gets or {}
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 准备 self.commits，作为当前流程的中间状态或输出数据。
        self.commits = 0
        # 准备 self.rollbacks，作为当前流程的中间状态或输出数据。
        self.rollbacks = 0
        # 准备 self.next_id，作为当前流程的中间状态或输出数据。
        self.next_id = 5000

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalar_values.popleft() if self.scalar_values else None

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return FakeResult(self.execute_values.popleft() if self.execute_values else [])

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def scalars(self, statement):
        # 将 self.execute、statement 交还调用方，作为 scalars 的处理结果
        return await self.execute(statement)

    async def get(self, model, row_id):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.gets.get((model, row_id))

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, row):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(row)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 遍历 self.added，逐项执行当前集合的处理逻辑。
        for row in self.added:
            # 根据 getattr(row, 'id', None) is None 选择对应业务分支。
            if getattr(row, "id", None) is None:
                # 准备 row.id，作为当前流程的中间状态或输出数据。
                row.id = self.next_id
                # 准备 self.next_id，作为当前流程的中间状态或输出数据。
                self.next_id += 1

    # 业务意图：为测试场景构造 方法 commit 所需的输入、状态或替身。
    async def commit(self):
        """为测试场景构造 方法 commit 所需的输入、状态或替身。"""
        # 准备 self.commits，作为当前流程的中间状态或输出数据。
        self.commits += 1

    # 业务意图：为测试场景构造 方法 rollback 所需的输入、状态或替身。
    async def rollback(self):
        """为测试场景构造 方法 rollback 所需的输入、状态或替身。"""
        # 准备 self.rollbacks，作为当前流程的中间状态或输出数据。
        self.rollbacks += 1

    # 业务意图：为测试场景构造 方法 refresh 所需的输入、状态或替身。
    async def refresh(self, _row):
        """为测试场景构造 方法 refresh 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：封装测试场景使用的类型 FakeWriter 状态、数据或协议替身。
class FakeWriter:
    """封装测试场景使用的类型 FakeWriter 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.payload，作为当前流程的中间状态或输出数据。
        self.payload = b""
        # 准备 self.closed，作为当前流程的中间状态或输出数据。
        self.closed = False

    # 业务意图：为测试场景构造 方法 write 所需的输入、状态或替身。
    def write(self, payload):
        """为测试场景构造 方法 write 所需的输入、状态或替身。"""
        # 准备 self.payload，作为当前流程的中间状态或输出数据。
        self.payload += payload

    # 业务意图：为测试场景构造 方法 drain 所需的输入、状态或替身。
    async def drain(self):
        """为测试场景构造 方法 drain 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：为测试场景构造 方法 close 所需的输入、状态或替身。
    def close(self):
        """为测试场景构造 方法 close 所需的输入、状态或替身。"""
        # 准备 self.closed，作为当前流程的中间状态或输出数据。
        self.closed = True

    # 业务意图：为测试场景构造 方法 wait_closed 所需的输入、状态或替身。
    async def wait_closed(self):
        """为测试场景构造 方法 wait_closed 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：为测试场景构造 方法 request 所需的输入、状态或替身。
def request() -> Request:
    """为测试场景构造 方法 request 所需的输入、状态或替身。"""
    # 调用 Request 获取 value，供后续业务分支继续处理。
    value = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/management/local-inference",
            "headers": [],
            "query_string": b"",
            "scheme": "http",
            "server": ("test", 80),
            "client": ("test", 1234),
        }
    )
    # 准备 value.state.trace_id，作为当前流程的中间状态或输出数据。
    value.state.trace_id = "local-inference-test"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 调用 NetworkPolicySnapshot 获取 POLICY，供后续业务分支继续处理。
POLICY = NetworkPolicySnapshot(
    allowed_cidrs=("10.0.0.0/8",),
    allowed_host_patterns=("*.internal.example",),
    allowed_dns_suffixes=("internal.example",),
    allowed_ports=(8000,),
    allowed_schemes=("http",),
)


# 业务意图：验证 方法 test_controlled_http_client_writes_direct_request_and_bounds_failures 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_controlled_http_client_writes_direct_request_and_bounds_failures(monkeypatch):
    """验证 方法 test_controlled_http_client_writes_direct_request_and_bounds_failures 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 StreamReader 获取 reader，供后续业务分支继续处理。
    reader = asyncio.StreamReader()
    # 调用 feed_data 完成当前阶段的外部交互或状态处理。
    reader.feed_data(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 11\r\n\r\n{"ok":true}')
    # 调用 feed_eof 完成当前阶段的外部交互或状态处理。
    reader.feed_eof()
    # 调用 FakeWriter 获取 writer，供后续业务分支继续处理。
    writer = FakeWriter()

    # 业务意图：为测试场景构造 方法 resolver 所需的输入、状态或替身。
    async def resolver(_hostname, _port):
        """为测试场景构造 方法 resolver 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ("10.0.0.2",)

    # 业务意图：为测试场景构造 方法 open_connection 所需的输入、状态或替身。
    async def open_connection(*_args, **_kwargs):
        """为测试场景构造 方法 open_connection 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return reader, writer

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(asyncio, "open_connection", open_connection)
    # 调用 ControlledHttpClient 获取 client，供后续业务分支继续处理。
    client = ControlledHttpClient(resolver)
    # 调用 request 获取 response，供后续业务分支继续处理。
    response = await client.request(
        method="POST",
        url="http://node.internal.example:8000/v1/models",
        policy=POLICY,
        headers={"Authorization": "Bearer test"},
        json_body={"model": "local"},
        timeout_ms=1000,
        max_response_bytes=64,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json() == {"ok": True}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.remote_ip == "10.0.0.2"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert b"POST /v1/models HTTP/1.1" in writer.payload
    # 保证内部不变量成立，避免无效状态继续传播。
    assert b"Content-Length:" in writer.payload
    # 保证内部不变量成立，避免无效状态继续传播。
    assert writer.closed

    # 调用 StreamReader 获取 reader，供后续业务分支继续处理。
    reader = asyncio.StreamReader()
    # 调用 feed_data 完成当前阶段的外部交互或状态处理。
    reader.feed_data(b"HTTP/1.1 302 Found\r\nContent-Length: 0\r\n\r\n")
    # 调用 feed_eof 完成当前阶段的外部交互或状态处理。
    reader.feed_eof()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(asyncio, "open_connection", lambda *_a, **_k: asyncio.sleep(0, result=(reader, FakeWriter())))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as captured:
        # 调用 request 完成当前阶段的外部交互或状态处理。
        await client.request(method="GET", url="http://node.internal.example:8000/v1/models", policy=POLICY)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "LOCAL_ENDPOINT_NOT_ALLOWED"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as captured:
        # 调用 request 完成当前阶段的外部交互或状态处理。
        await client.request(
            method="GET",
            url="http://node.internal.example:8000/v1/models",
            policy=POLICY,
            headers={"Host": "evil"},
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "LOCAL_ENDPOINT_NOT_ALLOWED"

    # 业务意图：为测试场景构造 方法 timeout 所需的输入、状态或替身。
    async def timeout(*_args, **_kwargs):
        """为测试场景构造 方法 timeout 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise TimeoutError

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(asyncio, "open_connection", timeout)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as captured:
        # 调用 request 完成当前阶段的外部交互或状态处理。
        await client.request(method="GET", url="http://node.internal.example:8000/v1/models", policy=POLICY)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "LOCAL_ENDPOINT_TIMEOUT"


# 业务意图：验证 方法 test_controlled_body_readers_and_policy_validation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_controlled_body_readers_and_policy_validation():
    """验证 方法 test_controlled_body_readers_and_policy_validation 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ControlledHttpClient 获取 client，供后续业务分支继续处理。
    client = ControlledHttpClient()
    # 调用 StreamReader 获取 chunked，供后续业务分支继续处理。
    chunked = asyncio.StreamReader()
    # 调用 feed_data 完成当前阶段的外部交互或状态处理。
    chunked.feed_data(b"4\r\ntest\r\n0\r\n\r\n")
    # 调用 feed_eof 完成当前阶段的外部交互或状态处理。
    chunked.feed_eof()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await client._read_body(chunked, {"transfer-encoding": "chunked"}, 8, 1) == b"test"

    # 调用 StreamReader 获取 fixed，供后续业务分支继续处理。
    fixed = asyncio.StreamReader()
    # 调用 feed_data 完成当前阶段的外部交互或状态处理。
    fixed.feed_data(b"hello")
    # 调用 feed_eof 完成当前阶段的外部交互或状态处理。
    fixed.feed_eof()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await client._read_body(fixed, {"content-length": "5"}, 8, 1) == b"hello"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 _validate_target 完成当前阶段的外部交互或状态处理。
        _validate_target("http://node.internal.example:9000/x", POLICY, ("10.0.0.2",))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 _validate_target 完成当前阶段的外部交互或状态处理。
        _validate_target("http://unknown.example:8000/x", POLICY, ("10.0.0.2",))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 _validate_target 完成当前阶段的外部交互或状态处理。
        _validate_target("http://node.internal.example:8000/x", POLICY, ())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _validate_target("http://node.internal.example:8000/x", POLICY, ("10.0.0.2",)) == (
        "node.internal.example",
        8000,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert validate_adapter_config(None) == {}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert validate_adapter_config({"health_path": "/health", "models_path": "/models"})["health_path"] == "/health"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 validate_adapter_config 完成当前阶段的外部交互或状态处理。
        validate_adapter_config([])
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 validate_adapter_config 完成当前阶段的外部交互或状态处理。
        validate_adapter_config({"health_path": "relative"})
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 validate_adapter_config 完成当前阶段的外部交互或状态处理。
        validate_adapter_config({"health_path": "/ok", "nested": [{"token": "secret"}]})


# 业务意图：验证 方法 test_probe_and_model_sync_preserve_manual_disable_and_partial_list 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_probe_and_model_sync_preserve_manual_disable_and_partial_list(monkeypatch):
    """验证 方法 test_probe_and_model_sync_preserve_manual_disable_and_partial_list 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=21, provider_id=7, enterprise_id=3, scope_key="enterprise:3")
    # 调用 SimpleNamespace 获取 provider，供后续业务分支继续处理。
    provider = SimpleNamespace(id=7, enterprise_id=3, api_base_url="http://local.test")

    # 业务意图：封装测试场景使用的类型 Adapter 状态、数据或协议替身。
    class Adapter:
        """封装测试场景使用的类型 Adapter 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 probe 所需的输入、状态或替身。
        async def probe(self):
            """为测试场景构造 方法 probe 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {
                "status": "healthy",
                "latency_ms": 9,
                "diagnostic_code": "LOCAL_OK",
                "safe_message": "healthy",
            }

        # 业务意图：为测试场景构造 方法 discover_models 所需的输入、状态或替身。
        async def discover_models(self):
            """为测试场景构造 方法 discover_models 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return [
                {
                    "remote_model_id": "known",
                    "display_name": "Known",
                    "capabilities": {"chat": True},
                    "metadata": {"size": 1},
                },
                {"remote_model_id": "new", "display_name": "New", "capabilities": {"chat": True}, "metadata": None},
            ]

    # 业务意图：为测试场景构造 方法 adapter_for_account 所需的输入、状态或替身。
    async def adapter_for_account(_db, _account, *, client=None):
        """为测试场景构造 方法 adapter_for_account 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return provider, Adapter()

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "adapter_for_account", adapter_for_account)
    # 调用 SimpleNamespace 获取 current，供后续业务分支继续处理。
    current = SimpleNamespace(
        id=21,
        scope_key="enterprise:3",
        last_probe_status=None,
        last_probe_at=None,
        last_probe_latency_ms=None,
        last_probe_code=None,
        last_probe_message=None,
        version=1,
    )

    # 业务意图：封装测试场景使用的类型 ExpiringProbeSession 状态、数据或协议替身。
    class ExpiringProbeSession(FakeSession):
        """封装测试场景使用的类型 ExpiringProbeSession 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 rollback 所需的输入、状态或替身。
        async def rollback(self):
            """为测试场景构造 方法 rollback 所需的输入、状态或替身。"""
            # 调用 rollback 完成当前阶段的外部交互或状态处理。
            await super().rollback()
            # Model SQLAlchemy's rollback expiration: no attribute reads afterward.
            vars(account).clear()

    # 调用 ExpiringProbeSession 获取 probe_db，供后续业务分支继续处理。
    probe_db = ExpiringProbeSession(scalars=[current])
    # 调用 probe_account 获取 result，供后续业务分支继续处理。
    result = await service.probe_account(probe_db, account)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["status"] == "healthy"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert current.last_probe_code == "LOCAL_OK" and current.version == 2
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=21, provider_id=7, enterprise_id=3, scope_key="enterprise:3")

    # 调用 ProviderModel 获取 known_model，供后续业务分支继续处理。
    known_model = ProviderModel(
        id=31,
        provider_id=7,
        model_name="known",
        display_name="Old",
        is_active=True,
        availability_status="available",
    )
    # 调用 ProviderAccountModel 获取 known_binding，供后续业务分支继续处理。
    known_binding = ProviderAccountModel(
        id=41,
        provider_account_id=21,
        provider_model_id=31,
        remote_model_id="known",
        is_active=True,
        is_manually_disabled=True,
        discovery_status="disabled",
        consecutive_missing=2,
    )
    # 调用 ProviderAccountModel 获取 missing_binding，供后续业务分支继续处理。
    missing_binding = ProviderAccountModel(
        id=42,
        provider_account_id=21,
        provider_model_id=32,
        remote_model_id="gone",
        is_active=True,
        is_manually_disabled=False,
        discovery_status="available",
        consecutive_missing=0,
    )
    # 调用 FakeSession 获取 sync_db，供后续业务分支继续处理。
    # Discovery preserves missing models because an incomplete list is not revocation evidence.
    class DiscoverySession(FakeSession):
        # 定义异步函数 scalars，接收 self, statement
        async def scalars(self, statement):
            # 为 scalars 准备 rows 场景数据
            rows = await self.execute(statement)
            # 依据 rows.rows 区分处理路径，保证 scalars 只执行适用分支
            if not rows.rows:
                # 为 scalars 准备 rows.rows 场景数据
                rows.rows = [known_binding, missing_binding] + [row for row in self.added if isinstance(row, ProviderAccountModel)]
            # 将 rows 交还调用方，作为 scalars 的处理结果
            return rows
    # 为 probe_and_model_sync_preserve_manual_disable_and_partial_list 准备 sync_db 场景数据
    sync_db = DiscoverySession(scalars=[provider, account], executes=[[known_model], [known_binding, missing_binding], []], gets={(Provider, 7): provider})
    # 调用 sync_account_models 获取 summary，供后续业务分支继续处理。
    summary = await service.sync_account_models(sync_db, account)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert summary == {"discovered": 2, "created": 1, "updated": 1, "missing": 0, "unmapped": 2}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert known_binding.discovery_status == "disabled"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert known_binding.consecutive_missing == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing_binding.discovery_status == "available"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing_binding.consecutive_missing == 0
    # 准备 created_models，作为当前流程的中间状态或输出数据。
    created_models = [row for row in sync_db.added if isinstance(row, ProviderModel)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created_models[0].provider_id == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert created_models[0].is_active is True


# 业务意图：验证 方法 test_adapter_account_validation_and_pool_selection 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_adapter_account_validation_and_pool_selection(monkeypatch):
    """验证 方法 test_adapter_account_validation_and_pool_selection 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Provider 获取 provider，供后续业务分支继续处理。
    provider = Provider(
        id=7,
        enterprise_id=3,
        scope="enterprise",
        scope_key="enterprise:3",
        code="local",
        name="Local",
        provider_type="ollama",
        adapter_config={},
        request_timeout_ms=1000,
        probe_enabled=True,
        probe_recovery_minutes=10,
        status="active",
    )
    # 调用 LocalInferenceNetworkPolicy 获取 policy，供后续业务分支继续处理。
    policy = LocalInferenceNetworkPolicy(
        id=8,
        enterprise_id=3,
        scope="enterprise",
        scope_key="enterprise:3",
        name="internal",
        allowed_cidrs=["10.0.0.0/8"],
        allowed_host_patterns=["*.internal.example"],
        allowed_dns_suffixes=[],
        allowed_ports=[8000],
        allowed_schemes=["http"],
        allow_loopback=False,
        status="active",
    )
    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(
        id=21,
        enterprise_id=3,
        scope="enterprise",
        scope_key="enterprise:3",
        provider_id=7,
        provider_scope_key="enterprise:3",
        account_label="node",
        base_url="http://node.internal.example:8000",
        availability_mode="unlimited",
        auth_scheme="none",
        network_policy_id=8,
        manual_status="enabled",
        max_concurrency=1,
        priority=1,
        weight=Decimal("1"),
        evidence_mode="response_usage",
        unknown_usage_sla_seconds=60,
        unknown_usage_policy_version="v1",
        version=1,
    )
    # 调用 adapter_for_account 获取 (resolved_provider, adapter)，供后续业务分支继续处理。
    resolved_provider, adapter = await service.adapter_for_account(FakeSession(scalars=[provider, policy]), account)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert resolved_provider.id == 7 and adapter.provider_type == "ollama"

    # 准备 provider.status，作为当前流程的中间状态或输出数据。
    provider.status = "disabled"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as captured:
        # 调用 adapter_for_account 完成当前阶段的外部交互或状态处理。
        await service.adapter_for_account(FakeSession(scalars=[provider]), account)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "LOCAL_PROVIDER_DISABLED"
    # 准备 provider.status，作为当前流程的中间状态或输出数据。
    provider.status = "active"

    # 准备 account.manual_status，作为当前流程的中间状态或输出数据。
    account.manual_status = "disabled"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as captured:
        # 调用 adapter_for_account 完成当前阶段的外部交互或状态处理。
        await service.adapter_for_account(FakeSession(scalars=[provider]), account)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "LOCAL_ACCOUNT_DISABLED"
    # 准备 account.manual_status，作为当前流程的中间状态或输出数据。
    account.manual_status = "enabled"

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as captured:
        # 调用 adapter_for_account 完成当前阶段的外部交互或状态处理。
        await service.adapter_for_account(FakeSession(scalars=[None]), account)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "LOCAL_PROTOCOL_MISMATCH"
    # 准备 account.network_policy_id，作为当前流程的中间状态或输出数据。
    account.network_policy_id = None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as captured:
        # 调用 adapter_for_account 完成当前阶段的外部交互或状态处理。
        await service.adapter_for_account(FakeSession(scalars=[provider]), account)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "LOCAL_ENDPOINT_NOT_ALLOWED"

    # 调用 SimpleNamespace 获取 selected，供后续业务分支继续处理。
    selected = SimpleNamespace(id=99)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await service.pool_test_account(FakeSession(executes=[[selected]]), pool_id=3, scope_key="enterprise:3")
        is selected
    )


# 业务意图：验证 方法 test_management_operations_fail_closed_for_read_only_role 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_management_operations_fail_closed_for_read_only_role():
    """验证 方法 test_management_operations_fail_closed_for_read_only_role 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(id=9, role="viewer", enterprise_id=3, is_admin=lambda: False)
    # 调用 FakeSession 获取 db，供后续业务分支继续处理。
    db = FakeSession()
    # 调用 NetworkPolicyBody 获取 network，供后续业务分支继续处理。
    network = api.NetworkPolicyBody(
        enterprise_id=3,
        name="internal",
        allowed_cidrs=["10.0.0.0/8"],
        allowed_host_patterns=["*.internal.example"],
        allowed_ports=[8000],
        allowed_schemes=["http"],
    )
    # 调用 LocalProviderBody 获取 provider，供后续业务分支继续处理。
    provider = api.LocalProviderBody(
        enterprise_id=3,
        code="local",
        name="Local",
        provider_type="ollama",
    )
    # 调用 LocalAccountBody 获取 account，供后续业务分支继续处理。
    account = api.LocalAccountBody(
        enterprise_id=3,
        account_label="node",
        endpoint="http://node.internal.example:8000",
        network_policy_id=1,
    )
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls = [
        api.list_network_policies(request(), 3, db, user),
        api.create_network_policy(request(), network, db, user),
        api.update_network_policy(1, request(), network, db, user),
        api.list_local_providers(request(), 3, None, None, 1, 50, db, user),
        api.create_local_provider(request(), provider, db, user),
        api.get_local_provider(1, request(), 3, db, user),
        api.update_local_provider(1, request(), api.LocalProviderUpdateBody(name="x"), db, user),
        api.list_local_accounts(1, request(), 3, db, user),
        api.create_local_account(1, request(), account, db, user),
        api.update_local_account(1, request(), api.LocalAccountUpdateBody(account_label="x"), db, user),
        api.diagnose_local_account(1, request(), 3, db, user),
        api.probe_local_account(1, request(), 3, db, user),
        api.queue_account_sync(1, request(), 3, "key-a", db, user),
        api.queue_provider_sync(1, request(), 3, "key-b", db, user),
        api.queue_pool_sync(1, request(), 3, "key-c", db, user),
        api.get_model_sync(1, request(), 3, db, user),
        api.provider_model_matrix(1, request(), 3, db, user),
        api.update_model_mapping(1, request(), api.ModelMappingBody(enterprise_id=3), db, user),
        api.run_inference_test(
            request(),
            api.InferenceTestBody(enterprise_id=3, account_id=1, model_binding_id=1, prompt="OK"),
            db,
            user,
        ),
    ]
    # 调用 gather 获取 responses，供后续业务分支继续处理。
    responses = await asyncio.gather(*calls)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(responses) == 19
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item.status_code == 403 for item in responses)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert db.rollbacks >= 5


# 业务意图：验证 方法 test_supply_readers_can_view_local_inference_but_cannot_manage 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize("role", ["department_admin", "finance_admin"])
@pytest.mark.asyncio
async def test_supply_readers_can_view_local_inference_but_cannot_manage(role: str):
    """验证 方法 test_supply_readers_can_view_local_inference_but_cannot_manage 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(id=9, role=role, enterprise_id=3)
    # 调用 FakeSession 获取 db，供后续业务分支继续处理。
    db = FakeSession()
    # 调用 _require_read 完成当前阶段的外部交互或状态处理。
    api._require_read(user)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as captured:
        # 调用 _require_manage 完成当前阶段的外部交互或状态处理。
        api._require_manage(user)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "LOCAL_PERMISSION_DENIED"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.status_code == 403

    # Nonempty scoped records ensure each permitted reader reaches its successful serialization path.
    provider = Provider(id=1, enterprise_id=3, scope="enterprise", scope_key="enterprise:3", provider_type="ollama")
    # 调用 LocalInferenceNetworkPolicy 获取 policy，供后续业务分支继续处理。
    policy = LocalInferenceNetworkPolicy(id=2, enterprise_id=3, scope="enterprise", scope_key="enterprise:3")
    # 调用 LocalInferenceModelSync 获取 sync，供后续业务分支继续处理。
    sync = LocalInferenceModelSync(
        id=4, enterprise_id=3, scope="enterprise", scope_key="enterprise:3", status="completed"
    )
    # Give each route independent query results and a valid keyword; an accidental 400 must fail.
    reads = await asyncio.gather(
        api.list_network_policies(request(), 3, FakeSession(executes=[[policy]]), user),
        api.list_local_providers(
            request(), 3, None, "", 1, 50, FakeSession(scalars=[1, 0], executes=[[provider], []]), user
        ),
        api.get_local_provider(1, request(), 3, FakeSession(scalars=[provider]), user),
        api.list_local_accounts(1, request(), 3, FakeSession(scalars=[provider]), user),
        api.get_model_sync(4, request(), 3, FakeSession(scalars=[sync]), user),
        api.provider_model_matrix(1, request(), 3, FakeSession(scalars=[provider]), user),
    )
    # Exact success and expected identities prevent a denied or empty response from masquerading as read access.
    assert [item.status_code for item in reads] == [200] * 6
    # 准备 payloads，作为当前流程的中间状态或输出数据。
    payloads = [json.loads(item.body)["data"] for item in reads]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [row["id"] for row in payloads[0]["items"]] == [2]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [row["id"] for row in payloads[1]["items"]] == [1]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payloads[1]["total"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payloads[2]["id"] == 1 and payloads[2]["enterprise_id"] == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payloads[3]["items"] == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payloads[4]["id"] == 4 and payloads[4]["status"] == "completed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payloads[5]["provider"]["id"] == 1 and payloads[5]["cells"] == []

    # 调用 gather 获取 writes，供后续业务分支继续处理。
    writes = await asyncio.gather(
        api.create_local_provider(
            request(),
            api.LocalProviderBody(enterprise_id=3, code="local", name="Local", provider_type="ollama"),
            db,
            user,
        ),
        api.update_local_provider(1, request(), api.LocalProviderUpdateBody(name="x"), db, user),
        api.diagnose_local_account(1, request(), 3, db, user),
        api.probe_local_account(1, request(), 3, db, user),
        api.run_inference_test(
            request(),
            api.InferenceTestBody(enterprise_id=3, account_id=1, model_binding_id=1, prompt="OK"),
            db,
            user,
        ),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item.status_code == 403 for item in writes)


# 业务意图：验证 方法 test_management_validators_scope_policy_and_rate_limit 覆盖的业务场景、约束条件和异常边界。
def test_management_validators_scope_policy_and_rate_limit(monkeypatch):
    """验证 方法 test_management_validators_scope_policy_and_rate_limit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 admin，供后续业务分支继续处理。
    admin = SimpleNamespace(id=1, role="admin", enterprise_id=None)
    # 调用 SimpleNamespace 获取 owner，供后续业务分支继续处理。
    owner = SimpleNamespace(id=2, role="enterprise_owner", enterprise_id=3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert api._scope(admin, None, system=True) == (None, "system", "system")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert api._scope(admin, 3) == (3, "enterprise", "enterprise:3")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert api._scope(owner, None) == (3, "enterprise", "enterprise:3")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 _scope 完成当前阶段的外部交互或状态处理。
        api._scope(owner, None, system=True)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 _scope 完成当前阶段的外部交互或状态处理。
        api._scope(admin, None)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 _scope 完成当前阶段的外部交互或状态处理。
        api._scope(owner, 4)

    # 调用 NetworkPolicyBody 获取 valid，供后续业务分支继续处理。
    valid = api.NetworkPolicyBody(
        enterprise_id=3,
        name="internal",
        allowed_cidrs=["10.0.0.0/8"],
        allowed_host_patterns=["*.internal.example"],
        allowed_ports=[8000],
        allowed_schemes=["http"],
    )
    # 调用 _validate_policy 完成当前阶段的外部交互或状态处理。
    api._validate_policy(valid)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 _validate_policy 完成当前阶段的外部交互或状态处理。
        api._validate_policy(valid.model_copy(update={"allowed_cidrs": ["bad"]}))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 _validate_policy 完成当前阶段的外部交互或状态处理。
        api._validate_policy(valid.model_copy(update={"allowed_cidrs": ["127.0.0.1/32"], "allowed_host_patterns": []}))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 _validate_policy 完成当前阶段的外部交互或状态处理。
        api._validate_policy(valid.model_copy(update={"allowed_cidrs": ["169.254.0.0/16"]}))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 _validate_policy 完成当前阶段的外部交互或状态处理。
        api._validate_policy(valid.model_copy(update={"allowed_ports": [70000]}))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError):
        # 调用 _validate_policy 完成当前阶段的外部交互或状态处理。
        api._validate_policy(
            valid.model_copy(
                update={"allowed_host_patterns": [], "allowed_dns_suffixes": [], "allowed_cidrs": ["10.0.0.0/8"]}
            )
        )

    # 调用 clear 完成当前阶段的外部交互或状态处理。
    api._TEST_CALLS.clear()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "monotonic", lambda: 100.0)
    # 遍历 range(10)，逐项执行当前集合的处理逻辑。
    for _ in range(10):
        # 调用 _check_test_limit 完成当前阶段的外部交互或状态处理。
        api._check_test_limit(7)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as captured:
        # 调用 _check_test_limit 完成当前阶段的外部交互或状态处理。
        api._check_test_limit(7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.status_code == 429
    # 调用 deque 获取 api._TEST_CALLS[8]，供后续业务分支继续处理。
    api._TEST_CALLS[8] = deque([1.0, 99.0])
    # 调用 _check_test_limit 完成当前阶段的外部交互或状态处理。
    api._check_test_limit(8)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert list(api._TEST_CALLS[8]) == [99.0, 100.0]

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 LocalAccountBody 完成当前阶段的外部交互或状态处理。
        api.LocalAccountBody(
            enterprise_id=3,
            account_label="node",
            endpoint="http://node.internal.example:8000",
            network_policy_id=1,
            auth_scheme="api_key",
        )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 InferenceTestBody 完成当前阶段的外部交互或状态处理。
        api.InferenceTestBody(enterprise_id=3, account_id=1, pool_id=2, model_binding_id=1, prompt="x")


# 业务意图：验证 方法 test_sync_target_account_queries_cover_all_target_types 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("target_type", ["account", "provider", "pool"])
async def test_sync_target_account_queries_cover_all_target_types(target_type):
    """验证 方法 test_sync_target_account_queries_cover_all_target_types 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(id=1)
    # 调用 SimpleNamespace 获取 task，供后续业务分支继续处理。
    task = SimpleNamespace(target_type=target_type, target_id=9, scope_key="enterprise:3")
    # 调用 sync_target_accounts 获取 rows，供后续业务分支继续处理。
    rows = await service.sync_target_accounts(FakeSession(executes=[[account]]), task)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rows == [account]


# 业务意图：验证 方法 test_process_model_sync_completion_states 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("accounts", "scalar_accounts", "sync_results", "expected_status"),
    [
        (
            [SimpleNamespace(id=1, scope_key="enterprise:3")],
            [SimpleNamespace(id=1)],
            [{"discovered": 2, "created": 1, "updated": 1, "missing": 0, "unmapped": 1}],
            "completed",
        ),
        (
            [SimpleNamespace(id=1, scope_key="enterprise:3"), SimpleNamespace(id=2, scope_key="enterprise:3")],
            [SimpleNamespace(id=1), None],
            [{"discovered": 1, "created": 1, "updated": 0, "missing": 0, "unmapped": 1}],
            "partial",
        ),
        ([], [], [], "failed"),
    ],
)
async def test_process_model_sync_completion_states(
    monkeypatch, accounts, scalar_accounts, sync_results, expected_status
):
    """验证 方法 test_process_model_sync_completion_states 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 task，供后续业务分支继续处理。
    task = SimpleNamespace(
        id=70,
        status="running",
        version=1,
        finished_at=None,
        discovered_count=0,
        created_count=0,
        updated_count=0,
        missing_count=0,
        unmapped_count=0,
        failed_count=0,
        result_summary=None,
        error_code=None,
        safe_message=None,
    )

    # 业务意图：为测试场景构造 方法 targets 所需的输入、状态或替身。
    async def targets(_db, _task):
        """为测试场景构造 方法 targets 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return accounts

    # 调用 deque 获取 results，供后续业务分支继续处理。
    results = deque(sync_results)

    # 业务意图：为测试场景构造 方法 sync 所需的输入、状态或替身。
    async def sync(_db, _account, *, client=None):
        """为测试场景构造 方法 sync 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return results.popleft()

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "sync_target_accounts", targets)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(service, "sync_account_models", sync)
    # 调用 FakeSession 获取 db，供后续业务分支继续处理。
    db = FakeSession(scalars=scalar_accounts, gets={(service.LocalInferenceModelSync, 70): task})
    # 调用 process_model_sync 获取 current，供后续业务分支继续处理。
    current = await service.process_model_sync(db, task)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert current.status == expected_status
    # 保证内部不变量成立，避免无效状态继续传播。
    assert current.finished_at is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert current.version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert db.commits == 1
    # 根据 expected_status == 'partial' 选择对应业务分支。
    if expected_status == "partial":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert current.failed_count == 1
        # 保证内部不变量成立，避免无效状态继续传播。
        assert current.error_code == "LOCAL_MODEL_SYNC_PARTIAL"
    # 根据 expected_status == 'failed' 选择对应业务分支。
    elif expected_status == "failed":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert current.error_code == "LOCAL_MODEL_SYNC_FAILED"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert current.error_code is None


# 业务意图：验证 方法 test_provider_account_headers_use_vault_and_fail_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_provider_account_headers_use_vault_and_fail_closed(monkeypatch):
    """验证 方法 test_provider_account_headers_use_vault_and_fail_closed 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.supply.provider_credentials，避免在本模块复制其规则
    import app.domains.supply.provider_credentials as credentials

    # 保证内部不变量成立，避免无效状态继续传播。
    assert credentials.credential_scope(None).scope_key == "system"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert credentials.credential_scope(3).scope_key == "enterprise:3"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await credentials.provider_account_headers(FakeSession(), SimpleNamespace(auth_scheme="none")) == {}

    # 调用 SimpleNamespace 获取 invalid，供后续业务分支继续处理。
    invalid = SimpleNamespace(auth_scheme="oauth", credential_id=None)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 provider_account_headers 完成当前阶段的外部交互或状态处理。
        await credentials.provider_account_headers(FakeSession(), invalid)

    # 调用 SimpleNamespace 获取 account，供后续业务分支继续处理。
    account = SimpleNamespace(
        auth_scheme="api_key",
        credential_id=5,
        scope_key="enterprise:3",
        enterprise_id=3,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 provider_account_headers 完成当前阶段的外部交互或状态处理。
        await credentials.provider_account_headers(FakeSession(scalars=[None]), account)

    # 调用 SimpleNamespace 获取 credential，供后续业务分支继续处理。
    credential = SimpleNamespace(id=5, credential_id=90)
    # 调用 SimpleNamespace 获取 bad_binding，供后续业务分支继续处理。
    bad_binding = SimpleNamespace(placement="query", parameter_name="api_key", value_prefix=None)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 provider_account_headers 完成当前阶段的外部交互或状态处理。
        await credentials.provider_account_headers(FakeSession(scalars=[credential, bad_binding]), account)

    # 业务意图：封装测试场景使用的类型 SecretValue 状态、数据或协议替身。
    class SecretValue:
        """封装测试场景使用的类型 SecretValue 状态、数据或协议替身。"""

        # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
        def __init__(self):
            """初始化 方法 __init__ 所属对象的状态和依赖。"""
            # 准备 self.closed，作为当前流程的中间状态或输出数据。
            self.closed = False

        # 业务意图：为测试场景构造 方法 reveal_text 所需的输入、状态或替身。
        def reveal_text(self):
            """为测试场景构造 方法 reveal_text 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "vault-secret"

        # 业务意图：为测试场景构造 方法 close 所需的输入、状态或替身。
        def close(self):
            """为测试场景构造 方法 close 所需的输入、状态或替身。"""
            # 准备 self.closed，作为当前流程的中间状态或输出数据。
            self.closed = True

    # 调用 SecretValue 获取 secret_value，供后续业务分支继续处理。
    secret_value = SecretValue()

    # 业务意图：封装测试场景使用的类型 Vault 状态、数据或协议替身。
    class Vault:
        """封装测试场景使用的类型 Vault 状态、数据或协议替身。"""

        # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
        def __init__(self, *_args):
            """初始化 方法 __init__ 所属对象的状态和依赖。"""
            # 执行当前业务语句，保持流程状态和副作用可追踪。
            pass

        # 业务意图：为测试场景构造 方法 read_secret 所需的输入、状态或替身。
        async def read_secret(self, _reference):
            """为测试场景构造 方法 read_secret 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return SimpleNamespace(secret=secret_value)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(credentials, "CredentialVault", Vault)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(credentials, "SqlAlchemyCredentialRepository", lambda db: db)
    # 调用 SimpleNamespace 获取 binding，供后续业务分支继续处理。
    binding = SimpleNamespace(placement="header", parameter_name="Authorization", value_prefix=None)
    # 调用 provider_account_headers 获取 headers，供后续业务分支继续处理。
    headers = await credentials.provider_account_headers(FakeSession(scalars=[credential, binding]), account)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert headers == {"Authorization": "Bearer vault-secret"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert secret_value.closed


# 业务意图：验证 方法 test_local_inference_worker_claims_and_completes_task 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_local_inference_worker_claims_and_completes_task(monkeypatch):
    """验证 方法 test_local_inference_worker_claims_and_completes_task 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.supply.local_inference_worker，避免在本模块复制其规则
    import app.domains.supply.local_inference_worker as worker

    # 调用 SimpleNamespace 获取 task，供后续业务分支继续处理。
    task = SimpleNamespace(
        id=81,
        status="queued",
        started_at=None,
        version=1,
        requested_by_user_id=9,
        enterprise_id=3,
        discovered_count=2,
        missing_count=0,
        failed_count=0,
        result_summary={},
    )
    # 调用 FakeSession 获取 claim_session，供后续业务分支继续处理。
    claim_session = FakeSession(executes=[[task]])
    # 调用 FakeSession 获取 process_session，供后续业务分支继续处理。
    process_session = FakeSession(gets={(service.LocalInferenceModelSync, 81): task})
    # 调用 deque 获取 sessions，供后续业务分支继续处理。
    sessions = deque([claim_session, process_session, FakeSession(executes=[[]])])

    # 业务意图：封装测试场景使用的类型 Context 状态、数据或协议替身。
    class Context:
        """封装测试场景使用的类型 Context 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。
        async def __aenter__(self):
            """为测试场景构造 方法 __aenter__ 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return sessions.popleft()

        # 业务意图：为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。
        async def __aexit__(self, *_args):
            """为测试场景构造 方法 __aexit__ 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False

    # 业务意图：为测试场景构造 方法 process 所需的输入、状态或替身。
    async def process(_session, current, *, commit_result, claim_token):
        """为测试场景构造 方法 process 所需的输入、状态或替身。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert commit_result is False
        # 保证内部不变量成立，避免无效状态继续传播。
        assert claim_token == current.claim_token
        # 准备 current.status，作为当前流程的中间状态或输出数据。
        current.status = "completed"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return current

    # 准备 audits，作为当前流程的中间状态或输出数据。
    audits = []

    # 业务意图：为测试场景构造 方法 audit 所需的输入、状态或替身。
    async def audit(_session, **kwargs):
        """为测试场景构造 方法 audit 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        audits.append(kwargs)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "async_session", lambda: Context())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "process_model_sync", process)

    # 业务意图：为测试场景构造 方法 renew 所需的输入、状态或替身。
    async def renew(task_id, token):
        """为测试场景构造 方法 renew 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return task_id == task.id and token == task.claim_token

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_renew_model_sync_claim", renew)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker.AuditService, "log", audit)
    # 调用 run_local_inference_model_sync_pass 获取 result，供后续业务分支继续处理。
    result = await worker.run_local_inference_model_sync_pass(limit=4)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == {"claimed": 1, "completed": 1, "failed": 0}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert task.started_at is not None and task.version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audits[0]["action"] == "local_inference.model_sync.completed"


# 业务意图：验证 方法 test_create_api_key_credential_uses_vault_envelope 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_create_api_key_credential_uses_vault_envelope(monkeypatch):
    """验证 方法 test_create_api_key_credential_uses_vault_envelope 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.supply.provider_credentials，避免在本模块复制其规则
    import app.domains.supply.provider_credentials as credentials

    # 业务意图：封装测试场景使用的类型 Vault 状态、数据或协议替身。
    class Vault:
        """封装测试场景使用的类型 Vault 状态、数据或协议替身。"""

        # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
        def __init__(self, *_args):
            """初始化 方法 __init__ 所属对象的状态和依赖。"""
            # 执行当前业务语句，保持流程状态和副作用可追踪。
            pass

        # 业务意图：为测试场景构造 方法 create_credential 所需的输入、状态或替身。
        async def create_credential(self, **_kwargs):
            """为测试场景构造 方法 create_credential 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return SimpleNamespace(credential=SimpleNamespace(id=90))

        # 业务意图：为测试场景构造 方法 activate_secret_version 所需的输入、状态或替身。
        async def activate_secret_version(self, _reference, secret, expected_version=None):
            """为测试场景构造 方法 activate_secret_version 所需的输入、状态或替身。"""
            # 保证内部不变量成立，避免无效状态继续传播。
            assert secret == "secret-value" and expected_version is None

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(credentials, "CredentialVault", Vault)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(credentials, "SqlAlchemyCredentialRepository", lambda db: db)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(credentials, "_credential_key_provider", lambda: object())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(credentials, "_fingerprint_keyring", lambda: object())
    # 调用 FakeSession 获取 db，供后续业务分支继续处理。
    db = FakeSession(scalars=[SimpleNamespace(id=12)])
    # 调用 create_api_key_credential 获取 credential_id，供后续业务分支继续处理。
    credential_id = await credentials.create_api_key_credential(
        db,
        enterprise_id=3,
        provider_id=7,
        label="local",
        secret="secret-value",
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert credential_id == 5000
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(db.added) == 2
