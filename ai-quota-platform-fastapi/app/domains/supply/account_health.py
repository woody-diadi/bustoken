"""Shared, expiring account cooldowns; never change manual status or billing facts.

This is Redis runtime state, like concurrency leases, not a reconstructible cache.
Redis TIME and atomic scripts fence late results and allow one recovery probe.
Failure of this optional protection falls back to the existing gateway checks.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 account_health 使用标准接口完成其职责
import asyncio

# 装配 Mapping 依赖，使 account_health 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 UTC, datetime 依赖，使 account_health 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 parsedate_to_datetime 依赖，使 account_health 使用标准接口完成其职责
from email.utils import parsedate_to_datetime

# 装配 logging 依赖，使 account_health 使用标准接口完成其职责
import logging

# 装配 math 依赖，使 account_health 使用标准接口完成其职责
import math

# 装配 secrets 依赖，使 account_health 使用标准接口完成其职责
import secrets

# 装配 Any 依赖，使 account_health 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.domains.supply.account_health_policy，避免在本模块复制其规则
from app.domains.supply.account_health_policy import HealthPolicy

# 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity

# 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
from app.utils.redis_client import get_redis

# 复用共享边界 app.utils.task_cleanup，避免在本模块复制其规则
from app.utils.task_cleanup import finish_owned


# 经 logging.getLogger 取得 logger，供 account_health 后续步骤使用
logger = logging.getLogger(__name__)
# check is read-only; acquire claims only an expired circuit, not every healthy request.
_ACCESS = """
local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2]) / 1000000
local until_at = tonumber(redis.call('HGET', KEYS[1], 'until') or '0')
local probe_until = tonumber(redis.call('HGET', KEYS[1], 'probe_until') or '0')
local epoch = redis.call('HGET', KEYS[1], 'epoch') or '0'
if until_at > now or probe_until > now then return {'blocked', epoch} end
if ARGV[1] == 'acquire' and until_at > 0 then
    redis.call('HSET', KEYS[1], 'probe', ARGV[2], 'probe_until', now + tonumber(ARGV[3]))
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[4]) + tonumber(ARGV[3]))
    return {'probe', epoch}
end
return {'allowed', epoch}
"""

# 固定 _RECORD 的完整文本契约，避免处理时改变原有语法或占位符
_RECORD = """
local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2]) / 1000000
local epoch = redis.call('HGET', KEYS[1], 'epoch') or '0'
if epoch ~= ARGV[1] then return 0 end
local probe = redis.call('HGET', KEYS[1], 'probe') or ''
if ARGV[2] ~= '' and probe ~= ARGV[2] then return 0 end
local outcome = ARGV[3]
if outcome == 'renew' then
    if ARGV[2] ~= '' then
        redis.call('HSET', KEYS[1], 'probe_until', now + tonumber(ARGV[4]))
        redis.call('EXPIRE', KEYS[1], tonumber(ARGV[8]) + tonumber(ARGV[4]))
    end
    return 0
end
if ARGV[2] ~= '' then redis.call('HDEL', KEYS[1], 'probe', 'probe_until') end
if outcome == 'neutral' then return 0 end
if outcome == 'success' then
    if redis.call('EXISTS', KEYS[1]) == 0 then return 0 end
    -- Retain a new epoch after recovery so old in-flight failures cannot reopen it.
    redis.call('HSET', KEYS[1], 'failures', 0, 'until', 0, 'epoch', ARGV[5])
    redis.call('HDEL', KEYS[1], 'reason')
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[8]))
    return 0
end
local failures = tonumber(redis.call('HGET', KEYS[1], 'failures') or '0')
local last_failure = tonumber(redis.call('HGET', KEYS[1], 'last_failure') or '0')
if now - last_failure > tonumber(ARGV[6]) then failures = 0 end
failures = math.min(failures + 1, tonumber(ARGV[7]))
redis.call('HSET', KEYS[1], 'failures', failures, 'last_failure', now)
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[8]))
if outcome ~= 'transient' or failures >= tonumber(ARGV[7]) or ARGV[2] ~= '' then
    redis.call('HSET', KEYS[1], 'until', now + tonumber(ARGV[4]), 'epoch', ARGV[5], 'reason', outcome)
    redis.call('HDEL', KEYS[1], 'probe', 'probe_until')
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[8]) + math.ceil(tonumber(ARGV[4])))
    return 1
end
return 0
"""


class AccountCoolingDown(Exception):
    """No provider I/O occurred; the existing retry policy may select another account."""


# 定义函数 health_key，接收 account, provider, policy
def health_key(account: Any, provider: Any, policy: HealthPolicy) -> str:
    # Includes tenant/account/endpoint/credential generation, without exposing any secret or URL.
    return f"bustoken:supply:health:{{{binding_endpoint_identity(account, provider)}}}:{policy.version}"


# 定义函数 retry_after_seconds，接收 headers, policy, now
def retry_after_seconds(headers: Mapping[str, str], policy: HealthPolicy, *, now: datetime | None = None) -> int:
    # 经 next 取得 value，供 retry_after_seconds 后续步骤使用
    value = next((v for k, v in headers.items() if k.lower() == "retry-after"), "")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 float 取得 seconds，供 retry_after_seconds 后续步骤使用
        seconds = float(value)
        # 用 math.isfinite、seconds 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not math.isfinite(seconds):
            # 终止 retry_after_seconds 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, TypeError):
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 经 parsedate_to_datetime 取得 date，供 retry_after_seconds 后续步骤使用
            date = parsedate_to_datetime(value)
            # 经 BinOp.total_seconds 取得 seconds，供 retry_after_seconds 后续步骤使用
            seconds = (date - (now or datetime.now(UTC))).total_seconds()
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (ValueError, TypeError, OverflowError):
            # 将 policy.rate_limit_seconds 交还调用方，作为 retry_after_seconds 的处理结果
            return policy.rate_limit_seconds
    # 将 min、policy.max_cooldown_seconds、max、math.ceil、seconds 交还调用方，作为 retry_after_seconds 的处理结果
    return min(policy.max_cooldown_seconds, max(1, math.ceil(seconds)))


# 定义异步函数 _eval，接收 policy, script, key
async def _eval(policy: HealthPolicy, script: str, key: str, *args: Any) -> Any:
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 asyncio.timeout(policy.redis_timeout_ms / 1000) 内，退出时交还上下文管理器收尾
        async with asyncio.timeout(policy.redis_timeout_ms / 1000):
            # 异步调用完成后保留 redis，供 _eval 后续步骤使用
            redis = await get_redis()
            # 根据 redis 识别可提前完成的路径，避免继续执行后续步骤
            if redis is None:
                # 将 此分支约定的值 交还调用方，作为 _eval 的处理结果
                return None
            # 将 redis.eval、script、key、args 交还调用方，作为 _eval 的处理结果
            return await redis.eval(script, 1, key, *args)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as error:
        # Only the exception class is logged; Redis errors may otherwise expose connection details.
        logger.warning("account_health_unavailable error_type=%s", type(error).__name__)
        # 将 此分支约定的值 交还调用方，作为 _eval 的处理结果
        return None


# 定义异步函数 available，接收 account, provider, policy
async def available(account: Any, provider: Any, policy: HealthPolicy | None) -> bool:
    # 根据 policy、policy.enabled 识别可提前完成的路径，避免继续执行后续步骤
    if policy is None or not policy.enabled:
        # 将 此分支约定的值 交还调用方，作为 available 的处理结果
        return True
    # 异步调用完成后保留 result，供 available 后续步骤使用
    result = await _eval(
        policy,
        _ACCESS,
        health_key(account, provider, policy),
        "check",
        "",
        policy.probe_lease_seconds,
        policy.state_retention_seconds,
    )
    # 将 result 交还调用方，作为 available 的处理结果
    return result is None or result[0] not in ("blocked", b"blocked")


# 定义异步函数 acquire，接收 account, provider, policy
async def acquire(account: Any, provider: Any, policy: HealthPolicy | None) -> HealthPermit:
    # 根据 policy、policy.enabled 识别可提前完成的路径，避免继续执行后续步骤
    if policy is None or not policy.enabled:
        # 将 HealthPermit 交还调用方，作为 acquire 的处理结果
        return HealthPermit()
    # 经 health_key 取得 key，供 acquire 后续步骤使用
    key = health_key(account, provider, policy)
    # 经 secrets.token_hex 取得 token，供 acquire 后续步骤使用
    token = secrets.token_hex(16)
    # 异步调用完成后保留 result，供 acquire 后续步骤使用
    result = await _eval(
        policy, _ACCESS, key, "acquire", token, policy.probe_lease_seconds, policy.state_retention_seconds
    )
    # 根据 result 识别可提前完成的路径，避免继续执行后续步骤
    if result is None:
        # 将 HealthPermit 交还调用方，作为 acquire 的处理结果
        return HealthPermit()
    # 按此处筛选与映射规则准备 (state, epoch)，限定后续处理的数据范围
    state, epoch = (item.decode() if isinstance(item, bytes) else str(item) for item in result)
    # 用 state 守住此处前置约束，不满足合法路径时立即拒绝继续
    if state == "blocked":
        # 终止 acquire 此条失败路径，将异常交给调用方决定后续处理
        raise AccountCoolingDown
    # 经 HealthPermit 取得 permit，供 acquire 后续步骤使用
    permit = HealthPermit(key, epoch, token if state == "probe" else "", policy=policy)
    # 依据 permit.probe 区分处理路径，保证 acquire 只执行适用分支
    if permit.probe:
        # 经 asyncio.create_task 取得 permit.heartbeat，供 acquire 后续步骤使用
        permit.heartbeat = asyncio.create_task(permit.renew(), name="account-health-probe")
    # 将 permit 交还调用方，作为 acquire 的处理结果
    return permit


class HealthPermit:
    """Own one observation and, only when recovering, a renewable probe lease."""

    # 定义函数 __init__，接收 self, key, epoch, probe, policy
    def __init__(self, key: str = "", epoch: str = "0", probe: str = "", *, policy: HealthPolicy | None = None) -> None:
        # 保存 self.policy 的阶段状态，供 __init__ 后续判断与输出复用
        self.policy = policy
        # 保存 self.key 的阶段状态，供 __init__ 后续判断与输出复用
        self.key = key
        # 保存 self.epoch 的阶段状态，供 __init__ 后续判断与输出复用
        self.epoch = epoch
        # 保存 self.probe 的阶段状态，供 __init__ 后续判断与输出复用
        self.probe = probe
        # 保存 self.heartbeat 的阶段状态，供 __init__ 后续判断与输出复用
        self.heartbeat: asyncio.Task[None] | None = None
        # 保存 self.finished 的阶段状态，供 __init__ 后续判断与输出复用
        self.finished = False

    # 定义异步函数 record，接收 self, outcome, seconds
    async def record(self, outcome: str, seconds: int = 0) -> None:
        # 依据 self.key、self.policy 区分处理路径，保证 record 只执行适用分支
        if self.key and self.policy:
            # 异步调用完成后保留 opened，供 record 后续步骤使用
            opened = await _eval(
                self.policy,
                _RECORD,
                self.key,
                self.epoch,
                self.probe,
                outcome,
                seconds,
                secrets.token_hex(16),
                self.policy.failure_window_seconds,
                self.policy.failure_threshold,
                self.policy.state_retention_seconds,
            )
            # 依据 opened 区分处理路径，保证 record 只执行适用分支
            if opened == 1:
                # 记录 record 此路径的可观察结果，供问题定位与运行追踪使用
                logger.info(
                    "account_health_cooldown reason=%s seconds=%s account_digest=%s", outcome, seconds, self.key
                )

    # 定义异步函数 renew，接收 self
    async def renew(self) -> None:
        # 核对 self.policy 满足 renew 的预期契约
        assert self.policy is not None
        # 逐轮处理 此处限定的输入，使 renew 按声明的范围推进
        while True:
            # 等待 asyncio.sleep 完成 renew 此阶段的边界操作
            await asyncio.sleep(self.policy.probe_lease_seconds / 3)
            # 等待 self.record 完成 renew 此阶段的边界操作
            await self.record("renew", self.policy.probe_lease_seconds)

    # 定义异步函数 finish，接收 self, status, headers, error_code, successful
    async def finish(
        self,
        *,
        status: int | None = None,
        headers: Mapping[str, str] | None = None,
        error_code: str | None = None,
        successful: bool = False,
    ) -> None:
        # 根据 self.finished 识别可提前完成的路径，避免继续执行后续步骤
        if self.finished:
            # 在 finish 此路径结束处理，避免落入后续不适用的操作
            return
        # 保存 self.finished 的阶段状态，供 finish 后续判断与输出复用
        self.finished = True
        # 根据 self.key、self.policy 识别可提前完成的路径，避免继续执行后续步骤
        if not self.key or self.policy is None:
            # 在 finish 此路径结束处理，避免落入后续不适用的操作
            return
        # Cancellation must reclaim the only background task before returning to the request owner.
        await finish_owned(self._finish(status, headers or {}, error_code, successful))

    # 定义异步函数 _finish，接收 self, status, headers, error_code, successful
    async def _finish(self, status, headers, error_code, successful) -> None:
        # 核对 self.policy 满足 _finish 的预期契约
        assert self.policy is not None
        # 依据 self.heartbeat 区分处理路径，保证 _finish 只执行适用分支
        if self.heartbeat is not None:
            # 调用 self.heartbeat.cancel 完成 _finish 此阶段的边界操作
            self.heartbeat.cancel()
            # 等待 asyncio.gather 完成 _finish 此阶段的边界操作
            await asyncio.gather(self.heartbeat, return_exceptions=True)
        # 依据 status 区分处理路径，保证 _finish 只执行适用分支
        if status == 429:
            # 等待 self.record 完成 _finish 此阶段的边界操作
            await self.record("rate_limited", retry_after_seconds(headers, self.policy))
        # 依据 status 区分处理路径，保证 _finish 只执行适用分支
        elif status == 401:
            # A bounded pause avoids hammering invalid credentials; only operators change manual status.
            await self.record("unauthorized", self.policy.auth_cooldown_seconds)
        # 依据 status、error_code 区分处理路径，保证 _finish 只执行适用分支
        elif (
            status == 408
            or (status is not None and status >= 500)
            or error_code
            in {
                "upstream_connect_failed",
                "upstream_response_lost",
                "upstream_write_indeterminate",
                "upstream_transport_failed",
            }
        ):
            # 等待 self.record 完成 _finish 此阶段的边界操作
            await self.record("transient", self.policy.cooldown_seconds)
        # 依据 successful 区分处理路径，保证 _finish 只执行适用分支
        elif successful:
            # 等待 self.record 完成 _finish 此阶段的边界操作
            await self.record("success")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # Cancellation, local pool saturation and request/model-specific 4xx are not account failures.
            await self.record("neutral")
