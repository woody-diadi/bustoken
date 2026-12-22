"""版本化供应商比例策略和严格的派发前预留。

版本化供应商占比策略与严格的派发前预留（reservation）。

在治理额度已发放的前提下，按供应商比例切分周期可用 cap，派发前原子预留，
完成后 settle/release。投影行（projection）记录 inflight/settled，配合锁串行化
并发请求，避免超卖。
"""

# 模块说明：实现 provider_caps 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 provider_caps 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator, Mapping, Sequence 依赖，使 provider_caps 使用标准接口完成其职责
from collections.abc import AsyncIterator, Mapping, Sequence

# 装配 AbstractAsyncContextManager, asynccontextmanager 依赖，使 provider_caps 使用标准接口完成其职责
from contextlib import AbstractAsyncContextManager, asynccontextmanager

# 装配 dataclass, replace 依赖，使 provider_caps 使用标准接口完成其职责
from dataclasses import dataclass, replace

# 装配 UTC, datetime 依赖，使 provider_caps 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal, InvalidOperation, localcontext 依赖，使 provider_caps 使用标准接口完成其职责
from decimal import ROUND_DOWN, Decimal, InvalidOperation, localcontext

# 装配 Enum, StrEnum 依赖，使 provider_caps 使用标准接口完成其职责
from enum import Enum, StrEnum

# 装配 hashlib 依赖，使 provider_caps 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 provider_caps 使用标准接口完成其职责
import json

# 装配 MappingProxyType 依赖，使 provider_caps 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Protocol 依赖，使 provider_caps 使用标准接口完成其职责
from typing import Protocol


# 调用 Decimal 获取 ZERO，供后续业务分支继续处理。
ZERO = Decimal("0")
# 调用 Decimal 获取 ONE，供后续业务分支继续处理。
ONE = Decimal("1")


# 业务意图：将金额规范为有限 Decimal，禁止 float。
def _amount(value: Decimal | int | str, field: str, *, positive: bool = False) -> Decimal:
    """将金额规范为有限 Decimal，禁止 float。

    Args:
        value: Decimal/int/str。
        field: 字段名。
        positive: 是否要求严格为正。

    Returns:
        Decimal。
    """
    # bool 虽然是 int 子类、float 会带来二进制精度误差，两者都不能作为金额输入。
    if isinstance(value, (bool, float)):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field} must not use binary float")
    # Decimal 转换可能因类型或文本格式失败；统一转换为字段级校验错误，避免泄露底层异常细节。
    try:
        # 准备 result，作为当前流程的中间状态或输出数据。
        result = value if isinstance(value, Decimal) else Decimal(value)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (InvalidOperation, TypeError, ValueError):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field} must be a finite Decimal") from None
    # 金额必须有限且非负；positive=True 时进一步要求严格大于零。
    if not result.is_finite() or result < 0 or (positive and result <= 0):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field} must be {'positive' if positive else 'non-negative'}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：校验正整数。
def _positive(value: int, field: str) -> int:
    """校验正整数。

    Args:
        value: 待校验整数。
        field: 字段名。

    Returns:
        原值。
    """
    # bool 要单独排除，因为它继承 int；其余非正整数不能作为 ID 或版本号。
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field} must be positive")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：要求 timezone-aware 并转到 UTC。
def _utc(value: datetime, field: str) -> datetime:
    """要求 timezone-aware 并转到 UTC。

    Args:
        value: datetime。
        field: 字段名。

    Returns:
        UTC datetime。
    """
    # naive 时间无法确定原始时区；只有带时区的输入才允许统一换算为 UTC。
    if not isinstance(value, datetime) or value.tzinfo is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field} must be timezone-aware")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC)


# 业务意图：供应商 cap 域基础错误，默认 HTTP 409。
class ProviderCapError(RuntimeError):
    """供应商 cap 域基础错误，默认 HTTP 409。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "provider_cap_error"
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code = 409

    # 业务意图：使用调用方消息，或在未提供消息时使用稳定的错误 code 初始化。
    def __init__(self, message: str | None = None) -> None:
        """使用调用方消息，或在未提供消息时使用稳定的错误 code 初始化。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(message or self.code)


# 业务意图：策略各供应商 ratio 之和必须等于 1。
class ProviderCapRatioError(ProviderCapError):
    """策略各供应商 ratio 之和必须等于 1。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "provider_cap_ratio_must_equal_one"
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code = 400


# 业务意图：策略只能从下一治理周期生效。
class ProviderCapEffectiveCycleError(ProviderCapError):
    """策略只能从下一治理周期生效。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "provider_cap_must_start_next_cycle"
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code = 400


# 业务意图：请求的供应商不在当前 cap 策略清单中（HTTP 429）。
class ProviderNotListedError(ProviderCapError):
    """请求的供应商不在当前 cap 策略清单中（HTTP 429）。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "provider_not_listed_by_cap_policy"
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code = 429


# 业务意图：指定供应商路由时超过该供应商 cap（HTTP 429）。
class PointedProviderCapExceededError(ProviderCapError):
    """指定供应商路由时超过该供应商 cap（HTTP 429）。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "pointed_provider_cap_exceeded"
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code = 429


# 业务意图：供应商 cap 不足（HTTP 429）。
class ProviderCapExceededError(ProviderCapError):
    """供应商 cap 不足（HTTP 429）。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "provider_cap_exceeded"
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code = 429


# 业务意图：预留并发冲突或版本栅栏失败。
class ProviderCapConflictError(ProviderCapError):
    """预留并发冲突或版本栅栏失败。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "provider_cap_reservation_conflict"


# 业务意图：cap 策略作用域：企业 / 部门 / AccessKey。
class PolicyScope(StrEnum):
    """cap 策略作用域：企业 / 部门 / AccessKey。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 provider_caps 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 ENTERPRISE，作为当前流程的中间状态或输出数据。
    ENTERPRISE = "enterprise"
    # 准备 DEPARTMENT，作为当前流程的中间状态或输出数据。
    DEPARTMENT = "department"
    # 准备 ACCESS_KEY，作为当前流程的中间状态或输出数据。
    ACCESS_KEY = "access_key"


# 业务意图：策略生命周期：draft / published / retired。
class PolicyStatus(StrEnum):
    """策略生命周期：draft / published / retired。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 provider_caps 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 DRAFT，作为当前流程的中间状态或输出数据。
    DRAFT = "draft"
    # 准备 PUBLISHED，作为当前流程的中间状态或输出数据。
    PUBLISHED = "published"
    # 准备 RETIRED，作为当前流程的中间状态或输出数据。
    RETIRED = "retired"


# 业务意图：预留状态：reserved / settled / released / late_settled。
class ReservationStatus(StrEnum):
    """预留状态：reserved / settled / released / late_settled。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 provider_caps 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 RESERVED，作为当前流程的中间状态或输出数据。
    RESERVED = "reserved"
    # 准备 SETTLED，作为当前流程的中间状态或输出数据。
    SETTLED = "settled"
    # 准备 RELEASED，作为当前流程的中间状态或输出数据。
    RELEASED = "released"
    # 准备 LATE_SETTLED，作为当前流程的中间状态或输出数据。
    LATE_SETTLED = "late_settled"


# 业务意图：策略中单条供应商占比行。
@dataclass(frozen=True)
class ProviderCapLine:
    """策略中单条供应商占比行。"""

    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 ratio，作为当前流程的中间状态或输出数据。
    ratio: Decimal

    # 业务意图：校验 provider_id 与 (0,1] 比例。
    def __post_init__(self) -> None:
        """校验 provider_id 与 (0,1] 比例。"""
        # 调用 _positive 完成当前阶段的外部交互或状态处理。
        _positive(self.provider_id, "provider_id")
        # 调用 _amount 获取 ratio，供后续业务分支继续处理。
        ratio = _amount(self.ratio, "ratio", positive=True)
        # ratio 已被规范为严格正数；超过 1 会使比例失去 cap 分配意义，因此单独拒绝。
        if ratio > ONE:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("ratio cannot exceed one")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "ratio", ratio)


# 业务意图：对策略行集合计算稳定 SHA-256 校验和。
def policy_checksum(lines: Sequence[ProviderCapLine]) -> str:
    """对策略行集合计算稳定 SHA-256 校验和。

    按 provider_id 排序后 JSON 规范化序列化，保证发布时校验可复现。

    Args:
        lines: 策略行序列。

    Returns:
        十六进制 digest。
    """
    # 先按 provider_id 排序，再固定 JSON 键顺序和分隔符，使相同策略得到同一 checksum。
    payload = [
        {"provider_id": line.provider_id, "ratio": format(line.ratio, "f")}
        for line in sorted(lines, key=lambda item: item.provider_id)
    ]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


# 业务意图：不可变的供应商 cap 策略快照。
@dataclass(frozen=True)
class ProviderCapPolicy:
    """不可变的供应商 cap 策略快照。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 scope_type，作为当前流程的中间状态或输出数据。
    scope_type: PolicyScope
    # 准备 scope_id，作为当前流程的中间状态或输出数据。
    scope_id: int
    # 准备 version_no，作为当前流程的中间状态或输出数据。
    version_no: int
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: PolicyStatus
    # 准备 effective_from_cycle_key，作为当前流程的中间状态或输出数据。
    effective_from_cycle_key: str | None
    # 准备 effective_to_cycle_key，作为当前流程的中间状态或输出数据。
    effective_to_cycle_key: str | None
    # 准备 lines，作为当前流程的中间状态或输出数据。
    lines: tuple[ProviderCapLine, ...]
    # 准备 checksum，作为当前流程的中间状态或输出数据。
    checksum: str | None = None
    # 准备 approved_by_user_id，作为当前流程的中间状态或输出数据。
    approved_by_user_id: int | None = None
    # 准备 published_at，作为当前流程的中间状态或输出数据。
    published_at: datetime | None = None

    # 业务意图：校验版本/枚举/重复供应商及 draft 与 published 不变量。
    def __post_init__(self) -> None:
        """校验版本/枚举/重复供应商及 draft 与 published 不变量。"""
        # 调用 _positive 完成当前阶段的外部交互或状态处理。
        _positive(self.id, "policy_id")
        # 调用 _positive 完成当前阶段的外部交互或状态处理。
        _positive(self.enterprise_id, "enterprise_id")
        # 调用 _positive 完成当前阶段的外部交互或状态处理。
        _positive(self.scope_id, "scope_id")
        # 调用 _positive 完成当前阶段的外部交互或状态处理。
        _positive(self.version_no, "version_no")
        # scope/status 必须是本域枚举，避免字符串值绕过后续身份和生命周期判断。
        if not isinstance(self.scope_type, PolicyScope) or not isinstance(self.status, PolicyStatus):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("provider cap policy enum is invalid")
        # 收集每条 line 的供应商 ID，下面用集合大小判断策略是否重复列出同一供应商。
        provider_ids = [line.provider_id for line in self.lines]
        # 重复 provider_id 会让 ratio_by_provider 的映射覆盖数据，必须在快照创建时拒绝。
        if len(provider_ids) != len(set(provider_ids)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("provider cap policy contains a duplicate provider")
        # draft 尚未发布，因此不能携带发布校验和或发布时间事实。
        if self.status is PolicyStatus.DRAFT:
            # 任一发布字段已存在都说明草稿状态与快照元数据矛盾。
            if self.checksum is not None or self.published_at is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("draft policy cannot have publication facts")
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 非 draft 状态（当前包括 published/retired）都必须保留可核验的发布快照信息。
            if self.checksum != policy_checksum(self.lines):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("published policy checksum is invalid")
            # 准备 approved_by_user_id，作为当前流程的中间状态或输出数据。
            approved_by_user_id = self.approved_by_user_id
            # 非 draft 策略必须记录审批人，不能把未审批版本当作已发布快照。
            if approved_by_user_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("published policy requires approved_by_user_id")
            # 调用 _positive 完成当前阶段的外部交互或状态处理。
            _positive(approved_by_user_id, "approved_by_user_id")
            # 非 draft 策略必须有发布时间，随后统一规范成 UTC aware 时间。
            if self.published_at is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("published policy requires published_at")
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "published_at", _utc(self.published_at, "published_at"))

    # 业务意图：返回 provider_id 到 ratio 的只读映射。
    @property
    def ratio_by_provider(self) -> Mapping[int, Decimal]:
        """返回 provider_id 到 ratio 的只读映射。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return MappingProxyType({line.provider_id: line.ratio for line in self.lines})

    # 业务意图：判断策略在给定 cycle_key 是否处于生效窗口。
    def active_for(self, cycle_key: str) -> bool:
        """判断策略在给定 cycle_key 是否处于生效窗口。

        Args:
            cycle_key: 治理周期键。

        Returns:
            True 表示已发布且 cycle 落在生效窗口内。
        """
        # 只有 published 策略且有起始周期才可能生效；结束周期为空表示窗口无上界，
        # 否则还要求当前周期不晚于 effective_to_cycle_key。
        return self.status is PolicyStatus.PUBLISHED and effective_window(
            self.effective_from_cycle_key, self.effective_to_cycle_key, cycle_key
        )


def boundary_time(value: str) -> datetime:
    """Accept a concrete calendar boundary with an offset, never an opaque cycle identifier."""
    if not isinstance(value, str) or "T" not in value:
        raise ProviderCapEffectiveCycleError()
    try:
        return _utc(datetime.fromisoformat(value), "cycle_start")
    except (TypeError, ValueError, OverflowError) as exc:
        raise ProviderCapEffectiveCycleError() from exc


def effective_window(start: str | None, end: str | None, at: str) -> bool:
    """The end is inclusive of its named period start, as in the policy contract."""
    if not start:
        return False
    try:
        instant = boundary_time(at)
        return boundary_time(start) <= instant and (not end or instant <= boundary_time(end))
    except ProviderCapEffectiveCycleError:
        return False


def reservation_boundary(start: datetime, policy: ProviderCapPolicy | None, *, issuance: bool) -> str:
    """Recover a stable boundary from a reservation's frozen policy and its budget start."""
    anchor = _utc(start, "cycle_start")
    if issuance and policy and policy.effective_from_cycle_key:
        anchor = max(anchor, boundary_time(policy.effective_from_cycle_key))
    return anchor.isoformat()


def publish_policy(
    policy: ProviderCapPolicy,
    *,
    next_cycle_key: str,
    approved_by_user_id: int,
    published_at: datetime,
) -> ProviderCapPolicy:
    """发布已原子校验的策略行，使其从下一个治理周期生效。

    原子校验策略行后，发布到下一治理周期。

    要求各 ratio 之和精确为 1，生成 checksum，状态变为 PUBLISHED。
    """

    # 只有 draft 可以进入发布流程；已发布或已退役快照不能被原地再次发布。
    if policy.status is not PolicyStatus.DRAFT:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProviderCapConflictError("only draft policies can be published")
    # 发布版本至少要有一条供应商 line，否则无法形成比例分配。
    if not policy.lines:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProviderCapRatioError("a published policy requires provider lines")
    # 调用 sum 获取 total，供后续业务分支继续处理。
    total = sum((line.ratio for line in policy.lines), ZERO)
    # 所有 line 的 ratio 必须精确合计为 1，避免发布后出现额度遗漏或重复分配。
    if total != ONE:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProviderCapRatioError(f"provider ratios total {total}, expected exactly 1")
    # 生效周期必须是调用方指定的下一周期，阻止策略在当前周期中途改变 cap。
    if (
        policy.effective_from_cycle_key != next_cycle_key
        or boundary_time(next_cycle_key) <= _utc(published_at, "published_at")
        or (
            policy.effective_to_cycle_key is not None
            and boundary_time(policy.effective_to_cycle_key) < boundary_time(next_cycle_key)
        )
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ProviderCapEffectiveCycleError()
    # 调用 _positive 完成当前阶段的外部交互或状态处理。
    _positive(approved_by_user_id, "approved_by_user_id")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return replace(
        policy,
        status=PolicyStatus.PUBLISHED,
        checksum=policy_checksum(policy.lines),
        approved_by_user_id=approved_by_user_id,
        published_at=_utc(published_at, "published_at"),
    )


# 业务意图：Resolve a complete override: key, then department, then enterprise.
def resolve_policy(
    policies: Sequence[ProviderCapPolicy],
    *,
    enterprise_id: int,
    access_key_id: int,
    department_id: int,
    cycle_key: str,
) -> ProviderCapPolicy | None:
    """Resolve a complete override: key, then department, then enterprise.

    按完整覆盖顺序解析生效策略：AccessKey → 部门 → 企业。

    同 scope 多版本时取 version_no 最大且对 cycle_key 生效者。
    """

    # 准备 identities，作为当前流程的中间状态或输出数据。
    identities = (
        (PolicyScope.ACCESS_KEY, access_key_id),
        (PolicyScope.DEPARTMENT, department_id),
        (PolicyScope.ENTERPRISE, enterprise_id),
    )
    # 按 AccessKey、部门、企业的优先级依次查找；命中更具体作用域后立即停止向后回退。
    for scope_type, scope_id in identities:
        # 当前作用域只保留同企业、同作用域 ID 且在 cycle_key 生效的候选版本。
        matches = [
            policy
            for policy in policies
            if policy.enterprise_id == enterprise_id
            and policy.scope_type is scope_type
            and policy.scope_id == scope_id
            and policy.active_for(cycle_key)
        ]
        # 同一作用域可能有多个有效版本，取 version_no 最大者并结束整个优先级遍历。
        if matches:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return max(matches, key=lambda policy: policy.version_no)
    # 三个作用域都没有有效策略时返回 None，由调用方决定是否拒绝请求或采用其他流程。
    return None


# 业务意图：周期内某 AccessKey 与供应商的 cap 使用投影。
@dataclass(frozen=True)
class ProviderCapProjection:
    """周期内某 AccessKey 与供应商的 cap 使用投影。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 access_key_id，作为当前流程的中间状态或输出数据。
    access_key_id: int
    # 准备 quota_cycle_id，作为当前流程的中间状态或输出数据。
    quota_cycle_id: int
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 settled_quota_eq，作为当前流程的中间状态或输出数据。
    settled_quota_eq: Decimal
    # 准备 inflight_quota_eq，作为当前流程的中间状态或输出数据。
    inflight_quota_eq: Decimal
    # 准备 regular_cap_quota_eq，作为当前流程的中间状态或输出数据。
    regular_cap_quota_eq: Decimal
    # 准备 effective_cap_quota_eq，作为当前流程的中间状态或输出数据。
    effective_cap_quota_eq: Decimal
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int = 1

    # 保存 policy_mode 的阶段状态，供 provider_caps 后续判断与输出复用
    policy_mode: str = "configured"

    # 业务意图：校验投影金额与 effective>=regular 不变量。
    def __post_init__(self) -> None:
        """校验投影金额与 effective>=regular 不变量。"""
        # 这些字段共同确定投影的唯一维度和版本，必须都是正整数。
        for name in ("enterprise_id", "access_key_id", "quota_cycle_id", "provider_id", "version"):
            # 调用 _positive 完成当前阶段的外部交互或状态处理。
            _positive(getattr(self, name), name)
        # 四个金额统一为有限非负 Decimal，避免浮点和负数进入并发计量状态。
        for name in ("settled_quota_eq", "inflight_quota_eq", "regular_cap_quota_eq", "effective_cap_quota_eq"):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, name, _amount(getattr(self, name), name))
        # 用 self.policy_mode 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.policy_mode not in {"configured", "default_key_quota"}:
            # 终止 __post_init__ 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("provider cap policy mode is invalid")
        # effective cap 只允许在 regular cap 基础上加回豁免额度，不能反向变小。
        if self.effective_cap_quota_eq < self.regular_cap_quota_eq:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("effective cap cannot be below regular cap")


# 业务意图：发起 cap 预留的命令对象。
@dataclass(frozen=True)
class ReserveProviderCapCommand:
    """发起 cap 预留的命令对象。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 access_key_id，作为当前流程的中间状态或输出数据。
    access_key_id: int
    # 准备 quota_cycle_id，作为当前流程的中间状态或输出数据。
    quota_cycle_id: int
    # 准备 cycle_key，作为当前流程的中间状态或输出数据。
    cycle_key: str
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 policy，作为当前流程的中间状态或输出数据。
    policy: ProviderCapPolicy | None
    # 准备 cycle_issued_quota_eq，作为当前流程的中间状态或输出数据。
    cycle_issued_quota_eq: Decimal
    # 准备 cycle_exemption_quota_eq，作为当前流程的中间状态或输出数据。
    cycle_exemption_quota_eq: Decimal
    # 准备 authorized_quota_eq，作为当前流程的中间状态或输出数据。
    authorized_quota_eq: Decimal
    # 准备 expires_at，作为当前流程的中间状态或输出数据。
    expires_at: datetime
    # 准备 pointed_provider，作为当前流程的中间状态或输出数据。
    pointed_provider: bool = False
    # 保存 default_overdraft_quota_eq 的阶段状态，供 provider_caps 后续判断与输出复用
    default_overdraft_quota_eq: Decimal = ZERO

    @property
    def policy_mode(self) -> str:
        """No configured policy uses the Key cycle budget without fabricating a policy identity."""
        # 将 self.policy 交还调用方，作为 policy_mode 的处理结果
        return "default_key_quota" if self.policy is None else "configured"

    # 业务意图：校验命令字段、策略周期有效性与金额关系。
    def __post_init__(self) -> None:
        """校验命令字段、策略周期有效性与金额关系。"""
        # ID 和 attempt_no 是幂等及关联查询的组成部分，统一要求正整数。
        for name in ("enterprise_id", "access_key_id", "quota_cycle_id", "provider_id", "attempt_no"):
            # 调用 _positive 完成当前阶段的外部交互或状态处理。
            _positive(getattr(self, name), name)
        # request_id 同时承担幂等键作用，不能为空且长度受持久化字段限制。
        if not self.request_id or len(self.request_id) > 64:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("request_id is invalid")
        # 命令只能使用在当前治理周期生效的策略，避免跨周期借用旧/未来策略。
        if self.policy is not None and (
            self.policy.enterprise_id != self.enterprise_id or not self.policy.active_for(self.cycle_key)
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("provider cap policy is not active for cycle")
        # 调用 _amount 获取 issued，供后续业务分支继续处理。
        object.__setattr__(
            self, "default_overdraft_quota_eq", _amount(self.default_overdraft_quota_eq, "default_overdraft_quota_eq")
        )
        # 经 _amount 取得 issued，供 __post_init__ 后续步骤使用
        issued = _amount(self.cycle_issued_quota_eq, "cycle_issued_quota_eq")
        # 调用 _amount 获取 exemption，供后续业务分支继续处理。
        exemption = _amount(self.cycle_exemption_quota_eq, "cycle_exemption_quota_eq")
        # 调用 _amount 获取 authorized，供后续业务分支继续处理。
        authorized = _amount(self.authorized_quota_eq, "authorized_quota_eq")
        # 豁免额度是已发额度的子集；超过 issued 会导致 effective cap 计算失真。
        if exemption > issued:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("cycle exemption cannot exceed cycle issued total")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "cycle_issued_quota_eq", issued)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "cycle_exemption_quota_eq", exemption)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "authorized_quota_eq", authorized)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "expires_at", _utc(self.expires_at, "expires_at"))


# 业务意图：一次 cap 预留的领域对象。
@dataclass(frozen=True)
class ProviderCapReservation:
    """一次 cap 预留的领域对象。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int | None
    # 准备 command，作为当前流程的中间状态或输出数据。
    command: ReserveProviderCapCommand
    # 准备 ratio_snapshot，作为当前流程的中间状态或输出数据。
    ratio_snapshot: Decimal
    # 准备 regular_cap_quota_eq_snapshot，作为当前流程的中间状态或输出数据。
    regular_cap_quota_eq_snapshot: Decimal
    # 准备 effective_cap_quota_eq_snapshot，作为当前流程的中间状态或输出数据。
    effective_cap_quota_eq_snapshot: Decimal
    # 准备 authorized_quota_eq，作为当前流程的中间状态或输出数据。
    authorized_quota_eq: Decimal
    # 准备 settled_quota_eq，作为当前流程的中间状态或输出数据。
    settled_quota_eq: Decimal = ZERO
    # 准备 released_quota_eq，作为当前流程的中间状态或输出数据。
    released_quota_eq: Decimal = ZERO
    # 准备 overrun_quota_eq，作为当前流程的中间状态或输出数据。
    overrun_quota_eq: Decimal = ZERO
    # 准备 candidate_exempt_quota_eq，作为当前流程的中间状态或输出数据。
    candidate_exempt_quota_eq: Decimal = ZERO
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: ReservationStatus = ReservationStatus.RESERVED
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int = 1

    # 业务意图：规范化预留金额字段。
    def __post_init__(self) -> None:
        """规范化预留金额字段。"""
        # 新对象允许 id=None，持久化后才会获得主键；已有 ID 则必须是正整数。
        if self.id is not None:
            # 调用 _positive 完成当前阶段的外部交互或状态处理。
            _positive(self.id, "reservation_id")
        # 调用 _positive 完成当前阶段的外部交互或状态处理。
        _positive(self.version, "version")
        # 所有快照、授权、结算和释放金额都按同一 Decimal 规则规范化。
        for name in (
            "ratio_snapshot",
            "regular_cap_quota_eq_snapshot",
            "effective_cap_quota_eq_snapshot",
            "authorized_quota_eq",
            "settled_quota_eq",
            "released_quota_eq",
            "overrun_quota_eq",
            "candidate_exempt_quota_eq",
        ):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, name, _amount(getattr(self, name), name))


# 业务意图：cap 仓储协议：在同一维度锁下读写投影和预留。
class ProviderCapRepository(Protocol):
    """cap 仓储协议：在同一维度锁下读写投影和预留。"""

    # 业务意图：获取 (enterprise, access_key, cycle, provider) 维度的串行临界区。
    def guard(
        self,
        key: tuple[int, int, int, int],
        *,
        regular_cap_quota_eq: Decimal,
        effective_cap_quota_eq: Decimal,
        policy_mode: str = "configured",
    ) -> AbstractAsyncContextManager[ProviderCapProjection | None]:
        """获取维度临界区，可返回本次锁定的投影；返回 None 的实现仍单独读取。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按命令维度读取当前投影；不存在时返回 None。
    async def projection(self, command: ReserveProviderCapCommand) -> ProviderCapProjection | None:
        """按命令维度读取当前投影；不存在时返回 None。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：持久化投影，并由实现执行版本栅栏校验。
    async def save_projection(self, projection: ProviderCapProjection) -> None:
        """持久化投影，并由实现执行版本栅栏校验。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按命令幂等键读取预留；不存在时返回 None。
    async def reservation(self, command: ReserveProviderCapCommand) -> ProviderCapReservation | None:
        """按命令幂等键读取预留；不存在时返回 None。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：插入新预留或按旧 version 更新既有预留，并返回持久化对象。
    async def save_reservation(self, reservation: ProviderCapReservation) -> ProviderCapReservation:
        """插入新预留或按旧 version 更新既有预留，并返回持久化对象。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按主键读取预留；不存在时返回 None。
    async def reservation_by_id(self, reservation_id: int) -> ProviderCapReservation | None:
        """按主键读取预留；不存在时返回 None。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：在同一把维度锁下串行化投影检查、预留写入和生命周期结算。
class ProviderCapReservationService:
    """在同一把维度锁下串行化投影检查、预留写入和生命周期结算。"""

    # 业务意图：注入 cap 仓储。
    def __init__(self, repository: ProviderCapRepository) -> None:
        """注入 cap 仓储。"""
        # 准备 self._repository，作为当前流程的中间状态或输出数据。
        self._repository = repository

    # 业务意图：在锁内完成 cap 预留或返回幂等结果。
    async def reserve(self, command: ReserveProviderCapCommand, *, issuance: bool = False) -> ProviderCapReservation:
        """Reserve under SQL unique-identity arbitration or the in-memory dimension guard."""

        # Import lazily because the SQL adapter also imports these domain contracts.
        from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository

        # 根据 isinstance、self._repository、SqlAlchemyProviderCapRepository 识别可提前完成的路径，避免继续执行后续步骤
        if isinstance(self._repository, SqlAlchemyProviderCapRepository):
            # 将 self._repository.reserve_atomically、command、self._res… 交还调用方，作为 reserve 的处理结果
            return await self._repository.reserve_atomically(
                command, lambda item: self._reserve(item, issuance=issuance)
            )
        # 将 self._reserve、command 交还调用方，作为 reserve 的处理结果
        return await self._reserve(command, issuance=issuance)

    async def _reserve(self, command: ReserveProviderCapCommand, *, issuance: bool) -> ProviderCapReservation:
        """在锁内完成 cap 预留或返回幂等结果。

        计算 regular/effective cap，检查 inflight+settled 是否超限；
        pointed_provider 场景使用更严格的超额错误类型。

        Args:
            command: 预留命令。

        Returns:
            ProviderCapReservation。

        Raises:
            ProviderNotListedError: 供应商未在策略中。
            PointedProviderCapExceededError: 指定路由超额。
            ProviderCapExceededError: 普通超额。
        """
        # 调用 get 获取 ratio，供后续业务分支继续处理。
        ratio = ONE if command.policy is None else command.policy.ratio_by_provider.get(command.provider_id)
        # 策略没有该 provider_id 时不能计算 cap，也不能把请求当成未限制供应商放行。
        if ratio is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ProviderNotListedError()
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (command.enterprise_id, command.access_key_id, command.quota_cycle_id, command.provider_id)
        # 临时提高 Decimal 精度，保证比例切分和后续边界比较不会因上下文精度过低提前舍入。
        with localcontext() as context:
            # 准备 context.prec，作为当前流程的中间状态或输出数据。
            context.prec = 48
            # regular 只切分“非豁免”发放额；exemption 加回 effective，避免豁免额度被比例二次克扣
            regular = (ratio * (command.cycle_issued_quota_eq - command.cycle_exemption_quota_eq)).quantize(
                Decimal("0.000000000001"),
                rounding=ROUND_DOWN,
            )
            # 准备 effective，作为当前流程的中间状态或输出数据。
            effective = regular + command.cycle_exemption_quota_eq
            # Explicit provider policies remain hard limits. Only the derived
            # default follows the independently locked account admission budget.
            if command.policy is None:
                # 推进 effective 的累计状态，让后续判定包含本轮处理结果
                effective += command.default_overdraft_quota_eq
        # 进入仓储锁后，幂等检查、投影校验、预留写入和 inflight 更新作为一个串行临界区执行。
        async with self._repository.guard(
            key,
            regular_cap_quota_eq=regular,
            effective_cap_quota_eq=effective,
            policy_mode=command.policy_mode,
        ) as locked_projection:
            # 调用 reservation 获取 replay，供后续业务分支继续处理。
            replay = await self._repository.reservation(command)
            # 找到同一幂等键时优先走重放路径，不重复增加 inflight；载荷变化则报告冲突。
            if replay is not None:
                # pointed_provider 参与调用方错误分流，但仓储读取时已按稳定载荷比较过。
                if replay.command != command:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise ProviderCapConflictError("idempotent reservation payload changed")
                # 相同命令的重试直接返回既有预留，生命周期状态保持不变。
                return replay
            # SQL guard 已当前读并持有投影锁；内存等未返回快照的实现保留原读取路径。
            projection = (
                locked_projection if locked_projection is not None else await self._repository.projection(command)
            )
            # 首次看到该维度时创建全零投影，后续更新会把本次授权放入 inflight。
            if projection is None:
                # 调用 ProviderCapProjection 获取 projection，供后续业务分支继续处理。
                projection = ProviderCapProjection(
                    enterprise_id=command.enterprise_id,
                    access_key_id=command.access_key_id,
                    quota_cycle_id=command.quota_cycle_id,
                    provider_id=command.provider_id,
                    settled_quota_eq=ZERO,
                    inflight_quota_eq=ZERO,
                    regular_cap_quota_eq=regular,
                    effective_cap_quota_eq=effective,
                    policy_mode=command.policy_mode,
                )
            # 已有投影必须沿用同一周期的 cap 快照；快照变化代表基础策略/额度状态不一致。
            elif issuance and command.policy is not None:
                # A one-time grant never resets. Apply the new limit to the existing spend and leases.
                projection = replace(
                    projection,
                    policy_mode=command.policy_mode,
                    regular_cap_quota_eq=regular,
                    effective_cap_quota_eq=effective,
                )
            elif projection.policy_mode != command.policy_mode or projection.regular_cap_quota_eq > regular:
                raise ProviderCapConflictError("active cycle cap snapshot changed")
            elif projection.regular_cap_quota_eq < regular:
                # The locked cycle received a new ledger credit. Only future reservations use it.
                projection = replace(projection, regular_cap_quota_eq=regular, effective_cap_quota_eq=effective)
            elif command.policy is not None and projection.effective_cap_quota_eq != effective:
                raise ProviderCapConflictError("active cycle cap snapshot changed")
            if command.policy is None:
                projection = replace(projection, effective_cap_quota_eq=effective)
            candidate_exempt = min(
                command.authorized_quota_eq,
                max(
                    ZERO,
                    min(
                        projection.settled_quota_eq + projection.inflight_quota_eq + command.authorized_quota_eq,
                        regular + command.cycle_exemption_quota_eq,
                    )
                    - max(projection.settled_quota_eq + projection.inflight_quota_eq, regular),
                ),
            )
            # settled、inflight 与本次授权合计超过 effective cap 时，当前请求不能再预留。
            if projection.settled_quota_eq + projection.inflight_quota_eq + command.authorized_quota_eq > effective:
                # 指定供应商路由需要向上层保留更具体的错误码，以便调用方尝试其他路由策略。
                if command.pointed_provider:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise PointedProviderCapExceededError()
                # 非指定路由没有更具体的供应商选择语义，统一返回普通 cap 不足错误。
                raise ProviderCapExceededError()
            # 调用 ProviderCapReservation 获取 reservation，供后续业务分支继续处理。
            reservation = ProviderCapReservation(
                id=None,
                command=command,
                ratio_snapshot=ratio,
                regular_cap_quota_eq_snapshot=regular,
                effective_cap_quota_eq_snapshot=effective,
                authorized_quota_eq=command.authorized_quota_eq,
                candidate_exempt_quota_eq=candidate_exempt,
            )
            # 调用 save_reservation 获取 reservation，供后续业务分支继续处理。
            reservation = await self._repository.save_reservation(reservation)
            # 调用 save_projection 完成当前阶段的外部交互或状态处理。
            await self._repository.save_projection(
                replace(
                    projection,
                    inflight_quota_eq=projection.inflight_quota_eq + command.authorized_quota_eq,
                    version=projection.version + 1,
                )
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return reservation

    # 业务意图：确认实际消耗并更新投影 settled/inflight。
    async def settle(self, reservation_id: int, confirmed_quota_eq: Decimal) -> ProviderCapReservation:
        """确认实际消耗并更新投影 settled/inflight。

        支持幂等 settle；若预留已 release 则记为 late_settled 并可能产生 overrun。

        Args:
            reservation_id: 预留 ID。
            confirmed_quota_eq: 确认消耗的 USD 等价金额。

        Returns:
            更新后的预留。
        """
        # 调用 _amount 获取 confirmed，供后续业务分支继续处理。
        confirmed = _amount(confirmed_quota_eq, "confirmed_quota_eq")
        # 预留和投影均在同一临界区内读取；SQL 已持有预留锁时不重复还原策略、周期。
        async with self._guard_existing(reservation_id) as (reservation, locked_projection):
            # 已结算状态的重复回调只能复核金额；相同金额幂等返回，不同金额说明上游结果冲突。
            if reservation.status in {ReservationStatus.SETTLED, ReservationStatus.LATE_SETTLED}:
                # settle 的重放必须携带与首次确认完全相同的 confirmed 金额。
                if reservation.settled_quota_eq != confirmed:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise ProviderCapConflictError("settled replay changed confirmed amount")
                # 已有终态且金额一致时不重复修改 projection。
                return reservation
            # 本次 guard 返回的快照只消费一次，后续调用仍重新加锁读取。
            projection = (
                locked_projection
                if locked_projection is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else await self._repository.projection(reservation.command)
            )
            # 预留存在但投影缺失时无法安全调整 inflight/settled，必须停止生命周期推进。
            if projection is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ProviderCapConflictError("provider cap projection is missing")
            # 准备 was_released，作为当前流程的中间状态或输出数据。
            was_released = reservation.status is ReservationStatus.RELEASED
            # 只有 reserved 或已 release 的预留允许 settle；其他未知/非法状态不能被强行推进。
            if reservation.status not in {ReservationStatus.RESERVED, ReservationStatus.RELEASED}:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ProviderCapConflictError("provider cap reservation cannot settle")
            # release 后收到结果走 late_settled，并保留已释放授权；普通 settle 则清空 released 快照。
            updated = replace(
                reservation,
                settled_quota_eq=confirmed,
                released_quota_eq=(reservation.authorized_quota_eq if was_released else ZERO),
                overrun_quota_eq=max(ZERO, confirmed - reservation.authorized_quota_eq),
                # confirmed 超过 regular cap 的部分重新计算候选豁免，且不能超过本次实际消耗。
                candidate_exempt_quota_eq=min(
                    confirmed,
                    max(
                        ZERO,
                        projection.settled_quota_eq
                        + projection.inflight_quota_eq
                        - (ZERO if was_released else reservation.authorized_quota_eq)
                        + confirmed
                        - reservation.regular_cap_quota_eq_snapshot,
                    ),
                ),
                status=ReservationStatus.LATE_SETTLED if was_released else ReservationStatus.SETTLED,
                version=reservation.version + 1,
            )
            # 已 release 的预留此前不再占用 inflight，因此 late settle 不应再次扣减它。
            inflight_delta = ZERO if was_released else reservation.authorized_quota_eq
            # 调用 save_reservation 获取 updated，供后续业务分支继续处理。
            updated = await self._repository.save_reservation(updated)
            # 调用 save_projection 完成当前阶段的外部交互或状态处理。
            await self._repository.save_projection(
                replace(
                    projection,
                    inflight_quota_eq=max(ZERO, projection.inflight_quota_eq - inflight_delta),
                    settled_quota_eq=projection.settled_quota_eq + confirmed,
                    version=projection.version + 1,
                )
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return updated

    # 业务意图：释放未结算预留并扣减 inflight。
    async def release(self, reservation_id: int) -> ProviderCapReservation:
        """释放未结算预留并扣减 inflight。

        Args:
            reservation_id: 预留 ID。

        Returns:
            更新后的预留。
        """
        # release 与 settle 共用原有预留→投影锁序及事务，不跨调用缓存生命周期状态。
        async with self._guard_existing(reservation_id) as (reservation, locked_projection):
            # 重复 release 已是目标状态，直接返回以保持释放操作幂等且不重复扣减 inflight。
            if reservation.status is ReservationStatus.RELEASED:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return reservation
            # 只有尚未结算的 reserved 预留可以释放；settled/late_settled 代表已形成实际消耗。
            if reservation.status is not ReservationStatus.RESERVED:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ProviderCapConflictError("settled provider cap reservation cannot release")
            # 直接使用本次持锁取得的投影；不返回快照的仓储保持原单独读取行为。
            projection = (
                locked_projection
                if locked_projection is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else await self._repository.projection(reservation.command)
            )
            # 没有投影就无法回收 inflight，拒绝只更新预留而留下不一致的总账。
            if projection is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ProviderCapConflictError("provider cap projection is missing")
            # 调用 replace 获取 updated，供后续业务分支继续处理。
            updated = replace(
                reservation,
                released_quota_eq=reservation.authorized_quota_eq,
                status=ReservationStatus.RELEASED,
                version=reservation.version + 1,
            )
            # 调用 save_reservation 获取 updated，供后续业务分支继续处理。
            updated = await self._repository.save_reservation(updated)
            # 调用 save_projection 完成当前阶段的外部交互或状态处理。
            await self._repository.save_projection(
                replace(
                    projection,
                    inflight_quota_eq=max(ZERO, projection.inflight_quota_eq - reservation.authorized_quota_eq),
                    version=projection.version + 1,
                )
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return updated

    @asynccontextmanager
    async def _guard_existing(
        self, reservation_id: int
    ) -> AsyncIterator[tuple[ProviderCapReservation, ProviderCapProjection | None]]:
        """保持预留→投影锁序，仅在 SQL 已持有预留行锁时复用第一次读取。"""

        # SQL 适配器依赖领域契约，沿用 reserve 的局部导入以避免模块循环。
        from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository

        # SQL 主键读取自此持有 FOR UPDATE，直到调用方事务结束；策略、周期仅还原一次。
        reservation = await self._require(reservation_id)
        # 保存 command 的阶段状态，供 _guard_existing 后续判断与输出复用
        command = reservation.command
        # 为 _guard_existing 固定 key 的成员与顺序，后续处理以此集合为边界
        key = (command.enterprise_id, command.access_key_id, command.quota_cycle_id, command.provider_id)
        # 把资源使用限定在 self._repository.guard(key, regular_cap_quota_eq=… 内，退出时交还上下文管理器收尾
        async with self._repository.guard(
            key,
            regular_cap_quota_eq=reservation.regular_cap_quota_eq_snapshot,
            effective_cap_quota_eq=reservation.effective_cap_quota_eq_snapshot,
            policy_mode=command.policy_mode,
        ) as projection:
            # 内存仓储的第一次读取尚未持锁，必须保留锁内重读，防止并发结算重复计费。
            if not isinstance(self._repository, SqlAlchemyProviderCapRepository):
                # 异步调用完成后保留 reservation，供 _guard_existing 后续步骤使用
                reservation = await self._require(reservation_id)
            # 向调用方逐项交付 (reservation, projection)
            yield reservation, projection

    # 业务意图：校验主键并加载预留；缺失时抛出稳定的 provider-cap 冲突错误。
    async def _require(self, reservation_id: int) -> ProviderCapReservation:
        """校验主键并加载预留；缺失时抛出稳定的 provider-cap 冲突错误。"""
        # 调用 _positive 完成当前阶段的外部交互或状态处理。
        _positive(reservation_id, "reservation_id")
        # 调用 reservation_by_id 获取 reservation，供后续业务分支继续处理。
        reservation = await self._repository.reservation_by_id(reservation_id)
        # 生命周期操作必须基于真实预留；未知 ID 不允许被当作幂等空操作。
        if reservation is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ProviderCapConflictError("provider cap reservation is missing")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return reservation


# 业务意图：用于测试的确定性内存仓储；按维度使用 asyncio.Lock 保留并发串行语义。
class InMemoryProviderCapRepository:
    """用于测试的确定性内存仓储；按维度使用 asyncio.Lock 保留并发串行语义。"""

    # 业务意图：初始化内存投影/预留存储与锁。
    def __init__(self) -> None:
        """初始化内存投影/预留存储与锁。"""
        # 准备 self.projections，作为当前流程的中间状态或输出数据。
        self.projections: dict[tuple[int, int, int, int], ProviderCapProjection] = {}
        # 准备 self.reservations，作为当前流程的中间状态或输出数据。
        self.reservations: dict[int, ProviderCapReservation] = {}
        # 准备 self._attempts，作为当前流程的中间状态或输出数据。
        self._attempts: dict[tuple[int, str, int, int], int] = {}
        # 准备 self._locks，作为当前流程的中间状态或输出数据。
        self._locks: dict[tuple[int, int, int, int], asyncio.Lock] = {}
        # 准备 self._next_id，作为当前流程的中间状态或输出数据。
        self._next_id = 1

    # 业务意图：进入进程内 asyncio 锁保护的串行区；cap 参数仅为匹配协议而不参与 fake 计算。
    @asynccontextmanager
    async def guard(
        self,
        key: tuple[int, int, int, int],
        *,
        regular_cap_quota_eq: Decimal,
        effective_cap_quota_eq: Decimal,
        policy_mode: str = "configured",
    ) -> AsyncIterator[None]:
        """进入进程内 asyncio 锁保护的串行区；cap 参数仅为匹配协议而不参与 fake 计算。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del regular_cap_quota_eq, effective_cap_quota_eq
        # 调用 setdefault 获取 lock，供后续业务分支继续处理。
        lock = self._locks.setdefault(key, asyncio.Lock())
        # 同一 key 共享一把锁；离开 async with 时由 asyncio 自动释放，等待者再继续。
        async with lock:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield

    # 业务意图：投影字典键。
    @staticmethod
    def _projection_key(command: ReserveProviderCapCommand) -> tuple[int, int, int, int]:
        """投影字典键。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (command.enterprise_id, command.access_key_id, command.quota_cycle_id, command.provider_id)

    # 业务意图：预留幂等键。
    @staticmethod
    def _attempt_key(command: ReserveProviderCapCommand) -> tuple[int, str, int, int]:
        """预留幂等键。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (command.enterprise_id, command.request_id, command.attempt_no, command.provider_id)

    # 业务意图：读取内存投影。
    async def projection(self, command: ReserveProviderCapCommand) -> ProviderCapProjection | None:
        """读取内存投影。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.projections.get(self._projection_key(command))

    # 业务意图：写入内存投影。
    async def save_projection(self, projection: ProviderCapProjection) -> None:
        """写入内存投影。"""
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (projection.enterprise_id, projection.access_key_id, projection.quota_cycle_id, projection.provider_id)
        # 准备 self.projections[key]，作为当前流程的中间状态或输出数据。
        self.projections[key] = projection

    # 业务意图：按幂等键读取内存预留；没有已登记的 reservation ID 时返回 None。
    async def reservation(self, command: ReserveProviderCapCommand) -> ProviderCapReservation | None:
        """按幂等键读取内存预留；没有已登记的 reservation ID 时返回 None。"""
        # 调用 get 获取 reservation_id，供后续业务分支继续处理。
        reservation_id = self._attempts.get(self._attempt_key(command))
        # 只有幂等键已有映射才查 reservation 字典，否则直接报告尚未创建。
        return self.reservations.get(reservation_id) if reservation_id is not None else None

    # 业务意图：首次保存时分配内存 ID，并同步登记幂等键到 reservation 的映射。
    async def save_reservation(self, reservation: ProviderCapReservation) -> ProviderCapReservation:
        """首次保存时分配内存 ID，并同步登记幂等键到 reservation 的映射。"""
        # 领域对象尚未持久化时没有 ID；fake 用单调计数器模拟数据库主键分配。
        if reservation.id is None:
            # 调用 replace 获取 reservation，供后续业务分支继续处理。
            reservation = replace(reservation, id=self._next_id)
            # 准备 self._next_id，作为当前流程的中间状态或输出数据。
            self._next_id += 1
        # 以下写入依赖领域对象已经带有 ID；该断言保护 fake 的内部不变量。
        assert reservation.id is not None
        # 准备 self.reservations[reservation.id]，作为当前流程的中间状态或输出数据。
        self.reservations[reservation.id] = reservation
        # 准备 self._attempts[self._attempt_key(reservation.command)]，作为当前流程的中间状态或输出数据。
        self._attempts[self._attempt_key(reservation.command)] = reservation.id
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return reservation

    # 业务意图：按 ID 读取内存预留。
    async def reservation_by_id(self, reservation_id: int) -> ProviderCapReservation | None:
        """按 ID 读取内存预留。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.reservations.get(reservation_id)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "InMemoryProviderCapRepository",
    "PointedProviderCapExceededError",
    "PolicyScope",
    "PolicyStatus",
    "ProviderCapConflictError",
    "ProviderCapEffectiveCycleError",
    "ProviderCapExceededError",
    "ProviderCapLine",
    "ProviderCapPolicy",
    "ProviderCapProjection",
    "ProviderCapRatioError",
    "ProviderCapReservation",
    "ProviderCapReservationService",
    "ProviderNotListedError",
    "ReservationStatus",
    "ReserveProviderCapCommand",
    "policy_checksum",
    "publish_policy",
    "resolve_policy",
]
