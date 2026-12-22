"""覆盖测试模块 test redis account slot backend 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_redis_account_slot_backend 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 dataclass 依赖，使 test_redis_account_slot_backend 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime, timedelta 依赖，使 test_redis_account_slot_backend 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 test_redis_account_slot_backend 使用标准接口完成其职责
import hashlib

# 装配 pytest 依赖，使 test_redis_account_slot_backend 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.supply.scheduler_runtime，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime import RedisAccountLeaseSlotBackend

# 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    AccountLeaseBackendUnavailableError,
    AccountLeaseFenceError,
    AccountLeaseSlotClaim,
    AcquireAccountLeaseCommand,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 7, 21, 4, 0, tzinfo=UTC)
# 调用 int 获取 SERVER_NOW_MS，供后续业务分支继续处理。
SERVER_NOW_MS = int(NOW.timestamp() * 1000)


# 业务意图：封装测试场景使用的类型 EvalCall 状态、数据或协议替身。
@dataclass(frozen=True)
class EvalCall:
    """封装测试场景使用的类型 EvalCall 状态、数据或协议替身。"""

    # 准备 script，作为当前流程的中间状态或输出数据。
    script: str
    # 准备 numkeys，作为当前流程的中间状态或输出数据。
    numkeys: int
    # 准备 keys_and_args，作为当前流程的中间状态或输出数据。
    keys_and_args: tuple[object, ...]


# 业务意图：封装测试场景使用的类型 ScriptedRedis 状态、数据或协议替身。
class ScriptedRedis:
    """封装测试场景使用的类型 ScriptedRedis 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *responses: object) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.responses，供后续业务分支继续处理。
        self.responses = list(responses)
        # 准备 self.calls，作为当前流程的中间状态或输出数据。
        self.calls: list[EvalCall] = []

    # 业务意图：为测试场景构造 方法 eval 所需的输入、状态或替身。
    async def eval(
        self,
        script: str,
        numkeys: int,
        *keys_and_args: object,
    ) -> object:
        """为测试场景构造 方法 eval 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.calls.append(
            EvalCall(
                script=script,
                numkeys=numkeys,
                keys_and_args=keys_and_args,
            )
        )
        # 根据 not self.responses 选择对应业务分支。
        if not self.responses:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AssertionError("unexpected Redis eval")
        # 调用 pop 获取 response，供后续业务分支继续处理。
        response = self.responses.pop(0)
        # 根据 isinstance(response, BaseException) 选择对应业务分支。
        if isinstance(response, BaseException):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise response
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response


# 业务意图：为测试场景构造 方法 _command 所需的输入、状态或替身。
def _command(
    *,
    lease_id: str = "lease:request-1",
    max_concurrency: int = 2,
    ttl: timedelta = timedelta(seconds=30),
) -> AcquireAccountLeaseCommand:
    """为测试场景构造 方法 _command 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AcquireAccountLeaseCommand(
        enterprise_id=7,
        scope_key="enterprise:7",
        account_id=101,
        request_id="request-1",
        attempt_no=1,
        lease_id=lease_id,
        max_concurrency=max_concurrency,
        now=NOW,
        expires_at=NOW + ttl,
    )


# 业务意图：为测试场景构造 方法 _claim 所需的输入、状态或替身。
def _claim(
    *,
    claim_id: str = "slot:claim-1",
    version: int = 1,
    expires_at: datetime = NOW + timedelta(seconds=30),
) -> AccountLeaseSlotClaim:
    """为测试场景构造 方法 _claim 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AccountLeaseSlotClaim(
        claim_id=claim_id,
        scope_key="enterprise:7",
        account_id=101,
        lease_id="lease:request-1",
        expires_at=expires_at,
        version=version,
    )


# 业务意图：为测试场景构造 方法 _assert_atomic_script 所需的输入、状态或替身。
def _assert_atomic_script(call: EvalCall) -> None:
    """为测试场景构造 方法 _assert_atomic_script 所需的输入、状态或替身。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert call.numkeys == 2
    # 准备 (leases_key, claims_key)，作为当前流程的中间状态或输出数据。
    leases_key, claims_key = call.keys_and_args[:2]
    # 调用 hexdigest 获取 scope_digest，供后续业务分支继续处理。
    scope_digest = hashlib.sha256(b"enterprise:7").hexdigest()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert leases_key == f"bustoken:supply:slot:{{{scope_digest}:101}}:leases"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert claims_key == f"bustoken:supply:slot:{{{scope_digest}:101}}:claims"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "enterprise:7" not in str(leases_key)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "enterprise:7" not in str(claims_key)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("TIME")' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("ZRANGEBYSCORE"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("ZREMRANGEBYSCORE"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("PEXPIREAT"' in call.script


# 业务意图：验证 方法 test_acquire_is_atomic_redis_time_based_and_lease_id_idempotent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("status", [b"ACQUIRED", b"REPLAYED"])
async def test_acquire_is_atomic_redis_time_based_and_lease_id_idempotent(
    status: bytes,
) -> None:
    """验证 方法 test_acquire_is_atomic_redis_time_based_and_lease_id_idempotent 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 expires_ms，作为当前流程的中间状态或输出数据。
    expires_ms = SERVER_NOW_MS + 30_000
    # 调用 ScriptedRedis 获取 redis，供后续业务分支继续处理。
    redis = ScriptedRedis([status, b"slot:claim-1", b"1", str(expires_ms).encode()])
    # 调用 RedisAccountLeaseSlotBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountLeaseSlotBackend(
        redis,
        claim_id_factory=lambda: "slot:proposed",
    )

    # 调用 acquire 获取 result，供后续业务分支继续处理。
    result = await backend.acquire(_command())

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.retry_at is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.claim == _claim()
    # 准备 call，作为当前流程的中间状态或输出数据。
    call = redis.calls[0]
    # 调用 _assert_atomic_script 完成当前阶段的外部交互或状态处理。
    _assert_atomic_script(call)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("ZADD"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("HSET"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert call.keys_and_args[2:] == (
        "lease:request-1",
        2,
        30_000,
        "slot:proposed",
        300_000,
    )


# 业务意图：验证 方法 test_capacity_returns_earliest_server_expiry_without_a_claim 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_capacity_returns_earliest_server_expiry_without_a_claim() -> None:
    """验证 方法 test_capacity_returns_earliest_server_expiry_without_a_claim 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 retry_ms，作为当前流程的中间状态或输出数据。
    retry_ms = SERVER_NOW_MS + 7_500
    # 调用 ScriptedRedis 获取 redis，供后续业务分支继续处理。
    redis = ScriptedRedis(["CAPACITY", str(retry_ms)])
    # 调用 RedisAccountLeaseSlotBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountLeaseSlotBackend(redis)

    # 调用 acquire 获取 result，供后续业务分支继续处理。
    result = await backend.acquire(_command(max_concurrency=1))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.claim is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.retry_at == NOW + timedelta(milliseconds=7_500)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("ZRANGE"' in redis.calls[0].script


# 业务意图：验证 方法 test_heartbeat_uses_claim_and_version_fences_and_advances_version 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_heartbeat_uses_claim_and_version_fences_and_advances_version() -> None:
    """验证 方法 test_heartbeat_uses_claim_and_version_fences_and_advances_version 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 expires_ms，作为当前流程的中间状态或输出数据。
    expires_ms = SERVER_NOW_MS + 45_000
    # 调用 ScriptedRedis 获取 redis，供后续业务分支继续处理。
    redis = ScriptedRedis(["HEARTBEAT", "slot:claim-1", "2", str(expires_ms)])
    # 调用 RedisAccountLeaseSlotBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountLeaseSlotBackend(redis)

    # 调用 heartbeat 获取 renewed，供后续业务分支继续处理。
    renewed = await backend.heartbeat(
        claim=_claim(),
        expected_version=1,
        now=NOW + timedelta(seconds=10),
        expires_at=NOW + timedelta(seconds=55),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert renewed == _claim(
        version=2,
        expires_at=NOW + timedelta(seconds=45),
    )
    # 准备 call，作为当前流程的中间状态或输出数据。
    call = redis.calls[0]
    # 调用 _assert_atomic_script 完成当前阶段的外部交互或状态处理。
    _assert_atomic_script(call)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert call.keys_and_args[2:] == (
        "lease:request-1",
        "slot:claim-1",
        1,
        45_000,
        300_000,
    )


# 业务意图：验证 方法 test_stale_claim_or_version_is_a_fence_error 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["heartbeat", "release"])
async def test_stale_claim_or_version_is_a_fence_error(operation: str) -> None:
    """验证 方法 test_stale_claim_or_version_is_a_fence_error 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ScriptedRedis 获取 redis，供后续业务分支继续处理。
    redis = ScriptedRedis(["FENCE"])
    # 调用 RedisAccountLeaseSlotBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountLeaseSlotBackend(redis)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseFenceError):
        # 根据 operation == 'heartbeat' 选择对应业务分支。
        if operation == "heartbeat":
            # 调用 heartbeat 完成当前阶段的外部交互或状态处理。
            await backend.heartbeat(
                claim=_claim(),
                expected_version=1,
                now=NOW,
                expires_at=NOW + timedelta(seconds=30),
            )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 release 完成当前阶段的外部交互或状态处理。
            await backend.release(
                claim=_claim(),
                expected_version=1,
                now=NOW,
            )


# 业务意图：验证 方法 test_release_is_atomic_and_deletes_only_the_fenced_lease 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_release_is_atomic_and_deletes_only_the_fenced_lease() -> None:
    """验证 方法 test_release_is_atomic_and_deletes_only_the_fenced_lease 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ScriptedRedis 获取 redis，供后续业务分支继续处理。
    redis = ScriptedRedis([b"RELEASED"])
    # 调用 RedisAccountLeaseSlotBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountLeaseSlotBackend(redis)

    # 调用 release 完成当前阶段的外部交互或状态处理。
    await backend.release(
        claim=_claim(version=3),
        expected_version=3,
        now=NOW,
    )

    # 准备 call，作为当前流程的中间状态或输出数据。
    call = redis.calls[0]
    # 调用 _assert_atomic_script 完成当前阶段的外部交互或状态处理。
    _assert_atomic_script(call)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("ZREM"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert 'redis.call("HDEL"' in call.script
    # 保证内部不变量成立，避免无效状态继续传播。
    assert call.keys_and_args[2:] == (
        "lease:request-1",
        "slot:claim-1",
        3,
        300_000,
    )


# 业务意图：验证 方法 test_redis_and_protocol_failures_fail_closed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("response", "operation"),
    [
        (ConnectionError("redis down"), "acquire"),
        (["CORRUPT"], "acquire"),
        (None, "heartbeat"),
        (["UNKNOWN"], "release"),
    ],
)
async def test_redis_and_protocol_failures_fail_closed(
    response: object,
    operation: str,
) -> None:
    """验证 方法 test_redis_and_protocol_failures_fail_closed 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 ScriptedRedis 获取 redis，供后续业务分支继续处理。
    redis = ScriptedRedis(response)
    # 调用 RedisAccountLeaseSlotBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountLeaseSlotBackend(redis)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseBackendUnavailableError):
        # 调用 _run_operation 完成当前阶段的外部交互或状态处理。
        await _run_operation(backend, operation)


# 业务意图：验证 方法 test_missing_redis_configuration_fails_closed_without_fallback 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_missing_redis_configuration_fails_closed_without_fallback() -> None:
    """验证 方法 test_missing_redis_configuration_fails_closed_without_fallback 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 RedisAccountLeaseSlotBackend 获取 backend，供后续业务分支继续处理。
    backend = RedisAccountLeaseSlotBackend(None)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseBackendUnavailableError):
        # 调用 acquire 完成当前阶段的外部交互或状态处理。
        await backend.acquire(_command())


# 业务意图：为测试场景构造 方法 _run_operation 所需的输入、状态或替身。
async def _run_operation(
    backend: RedisAccountLeaseSlotBackend,
    operation: str,
) -> object:
    """为测试场景构造 方法 _run_operation 所需的输入、状态或替身。"""
    # 根据 operation == 'acquire' 选择对应业务分支。
    if operation == "acquire":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await backend.acquire(_command())
    # 根据 operation == 'heartbeat' 选择对应业务分支。
    if operation == "heartbeat":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await backend.heartbeat(
            claim=_claim(),
            expected_version=1,
            now=NOW,
            expires_at=NOW + timedelta(seconds=30),
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await backend.release(
        claim=_claim(),
        expected_version=1,
        now=NOW,
    )
