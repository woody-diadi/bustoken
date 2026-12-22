"""Versioned enterprise overdraft policy and account-local admission arithmetic.

The policy grants admission headroom, never ledger credit. Pending usage is
retained in reservation projections, so it must not be subtracted a second time.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 ROUND_DOWN, Decimal, localcontext 依赖，使 overdraft 使用标准接口完成其职责
from decimal import ROUND_DOWN, Decimal, localcontext

# 装配 Any, Self 依赖，使 overdraft 使用标准接口完成其职责
from typing import Any, Self

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    AMOUNT_QUANTUM,
    ZERO,
    GovernanceError,
    cycle_is_open,
    db_time,
    quantize_quota_eq,
    utc_now,
)

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise


# 保存 CONFIG_KEY 的阶段状态，供 overdraft 后续判断与输出复用
CONFIG_KEY = "overdraft"


# 定义 OverdraftSettings，集中描述该类型的数据与行为
class OverdraftSettings(BaseModel):
    # 经 ConfigDict 取得 model_config，供 overdraft 后续步骤使用
    model_config = ConfigDict(extra="forbid", frozen=True)
    # 保存 enabled 的阶段状态，供 overdraft 后续判断与输出复用
    enabled: StrictBool = False
    # 经 Field 取得 ratio，供 overdraft 后续步骤使用
    ratio: Decimal = Field(default=Decimal("0.1"), ge=0, max_digits=18, decimal_places=8, allow_inf_nan=False)
    # 经 Field 取得 max_quota_eq，供 overdraft 后续步骤使用
    max_quota_eq: Decimal = Field(default=Decimal("100"), gt=0, max_digits=24, decimal_places=8, allow_inf_nan=False)
    # 经 Field 取得 warning_ratio，供 overdraft 后续步骤使用
    warning_ratio: Decimal = Field(
        default=Decimal("0.8"), gt=0, le=1, max_digits=9, decimal_places=8, allow_inf_nan=False
    )

    # 定义函数 enabled_has_ratio，接收 self
    @model_validator(mode="after")
    def enabled_has_ratio(self) -> Self:
        # 用 self.enabled、self.ratio、ZERO 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.enabled and self.ratio <= ZERO:
            # 终止 enabled_has_ratio 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("enabled overdraft requires a positive ratio")
        # 将 self 交还调用方，作为 enabled_has_ratio 的处理结果
        return self


# 定义 OverdraftPolicy，集中描述该类型的数据与行为
class OverdraftPolicy(OverdraftSettings):
    # 经 Field 取得 version，供 overdraft 后续步骤使用
    version: StrictInt = Field(default=0, ge=0)


# 定义 OverdraftPolicyWrite，集中描述该类型的数据与行为
class OverdraftPolicyWrite(BaseModel):
    # 经 ConfigDict 取得 model_config，供 overdraft 后续步骤使用
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 expected_version，供 overdraft 后续步骤使用
    expected_version: StrictInt = Field(ge=0)
    # 固定 settings 的字段类型边界，供构造与后续校验保持一致
    settings: OverdraftSettings


# 定义函数 policy_from_config，接收 config
def policy_from_config(config: Any) -> OverdraftPolicy:
    # 根据 config 识别可提前完成的路径，避免继续执行后续步骤
    if config is None:
        # 将 OverdraftPolicy 交还调用方，作为 policy_from_config 的处理结果
        return OverdraftPolicy()
    # 用 isinstance、config、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(config, dict):
        # 终止 policy_from_config 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("enterprise config must be an object")
    # 根据 CONFIG_KEY、config 识别可提前完成的路径，避免继续执行后续步骤
    if CONFIG_KEY not in config:
        # 将 OverdraftPolicy 交还调用方，作为 policy_from_config 的处理结果
        return OverdraftPolicy()
    # 保存 raw 的阶段状态，供 policy_from_config 后续判断与输出复用
    raw = config[CONFIG_KEY]
    # 用 isinstance、raw、dict、set、OverdraftPolicy.model_fields 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(raw, dict) or set(raw) != set(OverdraftPolicy.model_fields):
        # 终止 policy_from_config 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("stored overdraft policy is incomplete")
    # 恢复 policy 的结构化输入，后续逻辑只处理解析后的数据形状
    policy = OverdraftPolicy.model_validate(raw)
    # 用 policy.version 守住此处前置约束，不满足合法路径时立即拒绝继续
    if policy.version < 1:
        # 终止 policy_from_config 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("stored overdraft policy requires a positive version")
    # 将 policy 交还调用方，作为 policy_from_config 的处理结果
    return policy


# 定义异步函数 load_policy，接收 db, enterprise_id
async def load_policy(db, enterprise_id: int) -> OverdraftPolicy:
    # A current read observes the latest committed version across gateway workers,
    # including when MySQL repeatable-read was established earlier in admission.
    row = (
        await db.execute(select(Enterprise.config).where(Enterprise.id == enterprise_id).with_for_update(read=True))
    ).one_or_none()
    # 用 row 守住此处前置约束，不满足合法路径时立即拒绝继续
    if row is None:
        # 终止 load_policy 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("enterprise_not_found", "enterprise not found", status_code=404)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将 policy_from_config、row 交还调用方，作为 load_policy 的处理结果
        return policy_from_config(row[0])
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError as exc:
        # 终止 load_policy 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("overdraft_policy_invalid", "overdraft policy is invalid", status_code=503) from exc


# 定义函数 _limit，接收 policy, base
def _limit(policy, base):
    # Preserve the full product before rounding down to the ledger quantum.
    # Decimal's default precision can otherwise round a large product upwards.
    with localcontext() as context:
        # 保存 context.prec 的阶段状态，供 _limit 后续判断与输出复用
        context.prec = 64
        # 将 policy.enabled、ZERO、min(…).quantize、AMOUNT_QUANTUM、RO… 交还调用方，作为 _limit 的处理结果
        return (
            min(base * policy.ratio, policy.max_quota_eq).quantize(AMOUNT_QUANTUM, rounding=ROUND_DOWN)
            if policy.enabled
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else ZERO
        )


# 定义函数 freeze_policy，接收 policy, cycle, now
def freeze_policy(policy: OverdraftPolicy, cycle, *, now=None) -> dict:
    # 经 db_time 取得 at，供 freeze_policy 后续步骤使用
    at = db_time(now or utc_now())
    # 保存 valid 的阶段状态，供 freeze_policy 后续判断与输出复用
    valid = cycle_is_open(cycle, at)
    base = quantize_quota_eq(cycle.credited_quota_eq) if valid else ZERO
    # 经 _limit 取得 limit，供 freeze_policy 后续步骤使用
    limit = _limit(policy, base)
    # 将 policy.model_dump、valid、format、base、limit 交还调用方，作为 freeze_policy 的处理结果
    return {
        **policy.model_dump(mode="json"),
        "quota_cycle_id": int(cycle.id) if valid else None,
        "base_quota_eq": format(base, "f"),
        "limit_quota_eq": format(limit, "f"),
    }


# 定义函数 snapshot_limit，接收 snapshot, cycle_id
def snapshot_limit(snapshot: dict | None, cycle_id: int | None) -> Decimal:
    # 根据 snapshot 识别可提前完成的路径，避免继续执行后续步骤
    if snapshot is None:
        return ZERO  # Historical requests retain the original no-overdraft rule.
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 恢复 policy 的结构化输入，后续逻辑只处理解析后的数据形状
        policy = OverdraftPolicy.model_validate({k: snapshot[k] for k in OverdraftPolicy.model_fields})
        # 为 snapshot_limit 固定 (base, limit) 的成员与顺序，后续处理以此集合为边界
        base, limit = Decimal(snapshot["base_quota_eq"]), Decimal(snapshot["limit_quota_eq"])
        # 用 base、ZERO、limit、base.is_finite、limit.is_finite 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not base.is_finite() or not limit.is_finite() or base < ZERO or limit < ZERO:
            # 终止 snapshot_limit 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid amount")
        # 经 _limit 取得 expected，供 snapshot_limit 后续步骤使用
        expected = _limit(policy, base)
        # 用 limit、expected、ZERO、cycle_id、snapshot 守住此处前置约束，不满足合法路径时立即拒绝继续
        if limit != expected or (limit > ZERO and (cycle_id is None or snapshot["quota_cycle_id"] != cycle_id)):
            # 终止 snapshot_limit 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("snapshot cycle or amount mismatch")
        # 将 limit 交还调用方，作为 snapshot_limit 的处理结果
        return limit
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
        # 终止 snapshot_limit 此条失败路径，将异常交给调用方决定后续处理
        raise GovernanceError("overdraft_snapshot_invalid", "invalid frozen overdraft policy", status_code=409) from exc


# 定义函数 account_view，接收 projection, snapshot
def account_view(projection, snapshot: dict) -> dict:
    # 保存 credited 的阶段状态，供 account_view 后续判断与输出复用
    credited = quantize_quota_eq(projection.credited_quota_eq) if projection else ZERO
    # 保存 debited 的阶段状态，供 account_view 后续判断与输出复用
    debited = quantize_quota_eq(projection.debited_quota_eq) if projection else ZERO
    # 保存 reserved 的阶段状态，供 account_view 后续判断与输出复用
    reserved = quantize_quota_eq(projection.reserved_quota_eq) if projection else ZERO
    # 保存 balance 的阶段状态，供 account_view 后续判断与输出复用
    balance = credited - debited
    # 保存 available 的阶段状态，供 account_view 后续判断与输出复用
    available = balance - reserved
    # 为 limit 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    limit = Decimal(snapshot["limit_quota_eq"])
    # 经 max 取得 used，供 account_view 后续步骤使用
    used = max(-available, ZERO)
    # 经 max 取得 debt，供 account_view 后续步骤使用
    debt = max(-balance, ZERO)
    # 保存 warning 的阶段状态，供 account_view 后续判断与输出复用
    warning = used > ZERO and (limit <= ZERO or used >= limit * Decimal(snapshot["warning_ratio"]))
    # 将 warning、snapshot、format、balance、available 交还调用方，作为 account_view 的处理结果
    return {
        "balance_quota_eq": format(balance, "f"),
        "available_quota_eq": format(available, "f"),
        "reserved_quota_eq": format(reserved, "f"),
        "actual_overdraft_quota_eq": format(debt, "f"),
        "overdraft_used_quota_eq": format(used, "f"),
        "effective_available_quota_eq": format(max(available + limit, ZERO), "f"),
        "warning": warning,
        "limit_exceeded": used > limit,
        "overdraft": snapshot,
    }
