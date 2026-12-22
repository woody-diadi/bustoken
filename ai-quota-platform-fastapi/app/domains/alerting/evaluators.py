"""Built-in enterprise alert evaluators.

Evaluators are deliberately read-only.  They return normalized observations;
event lifecycle, deduplication, cooldown, and delivery are handled centrally by
``alerting.runtime``.

内置企业告警评估器。

评估器只读，返回规范化观察；事件生命周期、去重、冷却和投递由 alerting.runtime 集中处理。阈值全部来自策略 settings，本模块不写死 80%/90%/100% 三档。

百分比场景比较的是 remaining 或 used 百分比；到期场景比较剩余自然日（向下取整）。分母为 0 时百分比按 0 处理。
"""

# 模块说明：实现 evaluators 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 evaluators 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 evaluators 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 evaluators 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import case, func, select

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord
from app.domains.costing.budget_warnings import threshold as budget_threshold

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    FinancialBudgetPeriod,
    ProviderAccountCostVersion,
    UsageCostEntry,
)

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import AccessKey, QuotaAccount, QuotaBalanceProjection
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountQuotaWindow, ProviderAccount

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as _now


# 准备 Observation，作为当前流程的中间状态或输出数据。
Observation = dict[str, Any]
# 调用 Decimal 获取 ZERO，供后续业务分支继续处理。
ZERO = Decimal("0")
# 调用 Decimal 获取 HUNDRED，供后续业务分支继续处理。
HUNDRED = Decimal("100")


# 业务意图：按 operator 比较左右值，未知运算符视为不命中。
def compare_value(value: Decimal | int, operator: str, threshold: Decimal | int) -> bool:
    """按 operator 比较左右值，未知运算符视为不命中。"""
    # 调用 Decimal 获取 left，供后续业务分支继续处理。
    left = Decimal(str(value))
    # 调用 Decimal 获取 right，供后续业务分支继续处理。
    right = Decimal(str(threshold))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "lt": left < right,
        "lte": left <= right,
        "eq": left == right,
        "gte": left >= right,
        "gt": left > right,
    }.get(operator, False)


# 业务意图：计算 numerator/denominator*100，保留两位；分母<=0 时返回 0。
def _percent(numerator: Decimal, denominator: Decimal) -> Decimal:
    """计算 numerator/denominator*100，保留两位；分母<=0 时返回 0。"""
    # 没有额度/预算分母时按 0% 处理，lte 场景可能直接命中。
    if denominator <= ZERO:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ZERO
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (numerator / denominator * HUNDRED).quantize(Decimal("0.01"))


# 业务意图：剩余自然日：已过期返回 -1，否则向下取整秒数/86400。
def _days_remaining(expires_at: datetime, now: datetime) -> int:
    """剩余自然日：已过期返回 -1，否则向下取整秒数/86400。"""
    # 调用 total_seconds 获取 seconds，供后续业务分支继续处理。
    seconds = (expires_at - now).total_seconds()
    # 根据 seconds < 0 选择对应业务分支。
    if seconds < 0:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return -1
    # 剩余天数向下取整；不足 1 天且未过期记为 0 天。
    return int(seconds // 86400)


# 业务意图：把观察值格式化为带后缀的展示文本。
def _value_text(value: Decimal | int, suffix: str) -> str:
    """把观察值格式化为带后缀的展示文本。"""
    # 根据 isinstance(value, Decimal) 选择对应业务分支。
    if isinstance(value, Decimal):
        # 调用 quantize 获取 value，供后续业务分支继续处理。
        value = value.quantize(Decimal("0.01"))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"{value}{suffix}"


# 业务意图：组装评估器输出的标准观察结构。
def _observation(
    *,
    subject_type: str,
    subject_key: str,
    title: str,
    message: str,
    evidence: dict[str, Any],
    observed_at: datetime | None,
) -> Observation:
    """组装评估器输出的标准观察结构。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "subject_type": subject_type,
        "subject_key": subject_key,
        "title": title,
        "message": message,
        "evidence": evidence,
        "observed_at": observed_at,
    }


# 业务意图：评估业务额度剩余比例。
async def evaluate_business_quota(session, policy) -> list[Observation]:
    """评估业务额度剩余比例。

    口径：available_quota_eq / credited_quota_eq * 100，只看 active 且 scope 命中的额度账户。
    """
    # 准备 settings，作为当前流程的中间状态或输出数据。
    settings = policy.settings
    # 调用 str 获取 operator，供后续业务分支继续处理。
    operator = str(settings["operator"])
    # 调用 Decimal 获取 threshold，供后续业务分支继续处理。
    threshold = Decimal(str(settings["threshold_percent"]))
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        await session.execute(
            select(QuotaAccount, QuotaBalanceProjection)
            .join(
                QuotaBalanceProjection,
                (QuotaBalanceProjection.enterprise_id == QuotaAccount.enterprise_id)
                & (QuotaBalanceProjection.quota_account_id == QuotaAccount.id),
            )
            .where(
                QuotaAccount.enterprise_id == policy.enterprise_id,
                QuotaAccount.status == "active",
                QuotaAccount.scope_type.in_(settings["scope_types"]),
            )
            .order_by(QuotaAccount.id)
        )
    ).all()
    # 准备 observations，作为当前流程的中间状态或输出数据。
    observations: list[Observation] = []
    # 遍历 rows，逐项执行当前集合的处理逻辑。
    for account, balance in rows:
        # 比较的是剩余比例，不是已用比例。
        remaining = _percent(Decimal(balance.available_quota_eq), Decimal(balance.credited_quota_eq))
        # 根据 not compare_value(remaining, operator, threshold) 选择对应业务分支。
        if not compare_value(remaining, operator, threshold):
            # 根据当前条件调整循环控制流。
            continue
        # 调用 append 完成当前阶段的外部交互或状态处理。
        observations.append(
            _observation(
                subject_type="quota_account",
                subject_key=f"quota_account:{account.id}",
                title=f"业务额度预警：{account.name}",
                message=f"额度账户剩余 {_value_text(remaining, '%')}，已满足模板预警条件。",
                evidence={
                    "quota_account_id": account.id,
                    "quota_account_code": account.code,
                    "scope_type": account.scope_type,
                    "remaining_percent": float(remaining),
                    "available_quota_eq": str(balance.available_quota_eq),
                    "credited_quota_eq": str(balance.credited_quota_eq),
                    "operator": operator,
                    "threshold_percent": int(threshold),
                    "overdrawn": bool(balance.overdrawn),
                },
                observed_at=balance.rebuilt_at or balance.updated_at,
            )
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return observations


# 业务意图：汇总预算周期内实际净成本。
async def _budget_actual(session, budget: FinancialBudgetPeriod) -> Decimal:
    """汇总预算周期内实际净成本。

    debit 为正、其余为负；时间窗 [period_start, period_end)。部门/项目预算再按 UsageRecord 收窄。
    """
    # 调用 case 获取 signed_amount，供后续业务分支继续处理。
    signed_amount = case(
        (UsageCostEntry.direction == "debit", UsageCostEntry.base_amount),
        # 贷记冲减实际成本，得到周期净占用。
        else_=-UsageCostEntry.base_amount,
    )
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(func.coalesce(func.sum(signed_amount), 0)).where(
        UsageCostEntry.enterprise_id == budget.enterprise_id,
        UsageCostEntry.base_currency == budget.base_currency,
        UsageCostEntry.occurred_at >= budget.period_start,
        # 预算窗左闭右开，避免跨期双计。
        UsageCostEntry.occurred_at < budget.period_end,
    )
    # 根据 budget.scope_type in {'department', 'project'} 选择对应业务分支。
    if budget.scope_type in {"department", "project"}:
        # 调用 join 获取 statement，供后续业务分支继续处理。
        statement = statement.join(
            UsageRecord,
            (UsageRecord.enterprise_id == UsageCostEntry.enterprise_id)
            & (UsageRecord.id == UsageCostEntry.usage_record_id),
        )
        # 根据 budget.scope_type == 'department' 选择对应业务分支。
        if budget.scope_type == "department":
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(UsageRecord.department_id == budget.department_id)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 where 获取 statement，供后续业务分支继续处理。
            statement = statement.where(UsageRecord.project_id == budget.project_id)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Decimal(await session.scalar(statement) or 0)


# 业务意图：评估当前预算周期占用比例。
async def evaluate_financial_budget(session, policy) -> list[Observation]:
    """评估当前预算周期占用比例。

    口径：实际净成本 / planned_amount * 100，只看进行中的 active 预算。
    """
    # 准备 settings，作为当前流程的中间状态或输出数据。
    settings = policy.settings
    # 调用 str 获取 operator，供后续业务分支继续处理。
    operator = str(settings["operator"])
    # 调用 Decimal 获取 threshold，供后续业务分支继续处理。
    # 调用 _now 获取 now，供后续业务分支继续处理。
    now = _now()
    # 调用 list 获取 budgets，供后续业务分支继续处理。
    budgets = list(
        (
            await session.execute(
                select(FinancialBudgetPeriod)
                .where(
                    FinancialBudgetPeriod.enterprise_id == policy.enterprise_id,
                    FinancialBudgetPeriod.status == "active",
                    FinancialBudgetPeriod.scope_type.in_(settings["scope_types"]),
                    FinancialBudgetPeriod.period_start <= now,
                    FinancialBudgetPeriod.period_end > now,
                )
                .order_by(FinancialBudgetPeriod.id)
            )
        )
        .scalars()
        .all()
    )
    # 准备 observations，作为当前流程的中间状态或输出数据。
    observations: list[Observation] = []
    # 遍历 budgets，逐项执行当前集合的处理逻辑。
    config = (
        await session.scalar(select(Enterprise.config).where(Enterprise.id == policy.enterprise_id))
        if budgets
        else None
    )
    for budget in budgets:
        actual = await _budget_actual(session, budget)
        source, effective = budget_threshold(budget, config, settings)
        planned = Decimal(budget.planned_amount)
        if effective is None:
            if actual <= ZERO:
                continue
            used_percent = None
            message = f"零预算已发生净支出 {actual} {budget.base_currency}。"
        else:
            if not compare_value(actual * HUNDRED, operator, planned * effective):
                continue
            used_percent = _percent(actual, planned)
            source_label = "单笔预算" if source == "budget" else "告警模板"
            message = (
                f"预算已使用 {_value_text(used_percent, '%')}，{source_label}阈值为 {_value_text(effective, '%')}。"
            )
        observations.append(
            _observation(
                subject_type="financial_budget",
                subject_key=f"financial_budget:{budget.id}",
                title=f"财务预算预警：{budget.scope_key}",
                message=message,
                evidence={
                    "budget_id": budget.id,
                    "scope_type": budget.scope_type,
                    "scope_key": budget.scope_key,
                    "used_percent": float(used_percent) if used_percent is not None else None,
                    "actual_base_amount": str(actual),
                    "planned_amount": str(budget.planned_amount),
                    "base_currency": budget.base_currency,
                    "operator": operator if effective is not None else "gt",
                    "threshold_source": source,
                    "threshold_percent": float(effective) if effective is not None else None,
                },
                observed_at=now,
            )
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return observations


# 业务意图：评估上游额度窗口剩余比例。
class WindowReadings(list[Observation]):
    """Only a fresh, measurable observation may resolve an existing alert."""

    def __init__(self) -> None:
        super().__init__()
        self.measured: set[str] = set()
        self.unavailable: dict[str, str] = {}
        self.covered: set[str] = set()


async def _evaluate_windows(session, policy, *, prepaid: bool) -> WindowReadings:
    settings = policy.settings
    operator = str(settings["operator"])
    threshold = Decimal(str(settings["threshold_percent"]))
    now = _now()
    filters = [
        AccountQuotaWindow.enterprise_id == policy.enterprise_id,
        AccountQuotaWindow.scope == "enterprise",
        AccountQuotaWindow.window_type.in_(["balance"] if prepaid else settings["window_types"]),
        ProviderAccount.enterprise_id == policy.enterprise_id,
        ProviderAccount.scope == "enterprise",
    ]
    if prepaid:
        filters.append(ProviderAccount.availability_mode == "prepaid_balance")
    rows = (
        await session.execute(
            select(AccountQuotaWindow, ProviderAccount)
            .join(
                ProviderAccount,
                (ProviderAccount.id == AccountQuotaWindow.account_id)
                & (ProviderAccount.scope_key == AccountQuotaWindow.scope_key),
            )
            .where(*filters)
            .order_by(AccountQuotaWindow.observed_at.desc(), AccountQuotaWindow.id.desc())
        )
    ).all()
    result = WindowReadings()
    for window, account in rows:
        resource = window.native_resource_code
        key = f"provider_account:{account.id}:window:{window.window_type}:{resource}"
        if len(key) > 160:
            import hashlib

            key = key[:126] + ":" + hashlib.sha256(key.encode()).hexdigest()[:32]
        if key in result.measured or key in result.unavailable:
            continue
        if window.stale_at <= now or window.status in {"stale", "unknown", "credential_invalid"}:
            result.unavailable[key] = "upstream_window_stale"
            continue
        value = Decimal(window.remaining_value) if window.remaining_value is not None else None
        limit = Decimal(window.limit_value) if window.limit_value is not None else None
        percent = None
        exhausted = window.status == "exhausted" or (value is not None and value <= ZERO)
        if exhausted:
            percent = ZERO
        elif value is not None and limit is not None and limit > ZERO:
            percent = value / limit * HUNDRED
        elif window.utilization is not None and window.window_type != "balance":
            percent = (Decimal("1") - Decimal(window.utilization)) * HUNDRED
        unit = str(settings.get("balance_currency") or "none")
        minimum = Decimal(str(settings.get("minimum_balance", 0)))
        if percent is not None:
            percent = max(ZERO, min(HUNDRED, percent))
            triggered = exhausted or compare_value(percent, operator, threshold)
            basis = "exhausted" if exhausted else "percent"
            label = _value_text(percent.quantize(Decimal("0.01")), "%")
        elif window.window_type == "balance" and value is not None and unit != "none" and str(resource).upper() == unit:
            triggered = value <= minimum
            label = f"{value} {unit}"
            basis = "absolute"
        else:
            result.unavailable[key] = "upstream_balance_not_computable"
            continue
        result.measured.add(key)
        if not triggered:
            continue
        result.append(
            _observation(
                subject_type="provider_account",
                subject_key=key,
                title=f"上游额度预警 · {account.account_label} / {resource}",
                message=f"{window.window_type} 剩余 {label}，已达到预警条件。",
                evidence={
                    "provider_account_id": account.id,
                    "window_id": window.id,
                    "native_resource_code": resource,
                    "window_type": window.window_type,
                    "window_status": window.status,
                    "basis": basis,
                    "remaining_percent": float(percent) if percent is not None else None,
                    "remaining_value": str(value) if value is not None else None,
                    "limit_value": str(limit) if limit is not None else None,
                    "operator": "lte" if basis == "absolute" else operator,
                    "threshold_percent": int(threshold),
                    "balance_currency": unit,
                    "minimum_balance": str(minimum),
                },
                observed_at=window.observed_at,
            )
        )
    return result


async def evaluate_upstream_quota_window(session, policy) -> list[Observation]:
    """Evaluate the latest native observations of the requested window kinds."""
    return await _evaluate_windows(session, policy, prepaid=False)


async def evaluate_upstream_prepaid_balance(session, policy) -> list[Observation]:
    """Apply the same freshness and native-currency rules to prepaid accounts."""
    return await _evaluate_windows(session, policy, prepaid=True)


async def evaluate_provider_contract_expiry(session, policy) -> list[Observation]:
    """评估当前生效成本合同的剩余自然日。

    只看 effective_from<=now<=effective_to 且 cost_mode 命中的企业账号合同。
    """
    # 准备 settings，作为当前流程的中间状态或输出数据。
    settings = policy.settings
    # 调用 str 获取 operator，供后续业务分支继续处理。
    operator = str(settings["operator"])
    # 调用 int 获取 threshold，供后续业务分支继续处理。
    threshold = int(settings["threshold_days"])
    # 调用 _now 获取 now，供后续业务分支继续处理。
    now = _now()
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        await session.execute(
            select(ProviderAccountCostVersion, ProviderAccount)
            .join(
                ProviderAccount,
                (ProviderAccount.id == ProviderAccountCostVersion.provider_account_id)
                & (ProviderAccount.enterprise_id == ProviderAccountCostVersion.enterprise_id),
            )
            .where(
                ProviderAccountCostVersion.enterprise_id == policy.enterprise_id,
                ProviderAccountCostVersion.status == "active",
                ProviderAccountCostVersion.effective_to.is_not(None),
                ProviderAccountCostVersion.effective_to >= now,
                ProviderAccountCostVersion.cost_mode.in_(settings["cost_modes"]),
                ProviderAccount.enterprise_id == policy.enterprise_id,
                ProviderAccount.scope == "enterprise",
            )
            .order_by(ProviderAccountCostVersion.id)
        )
    ).all()
    # 准备 observations，作为当前流程的中间状态或输出数据。
    observations: list[Observation] = []
    # 遍历 rows，逐项执行当前集合的处理逻辑。
    for contract, account in rows:
        # 调用 _days_remaining 获取 days，供后续业务分支继续处理。
        days = _days_remaining(contract.effective_to, now)
        # 根据 not compare_value(days, operator, threshold) 选择对应业务分支。
        if not compare_value(days, operator, threshold):
            # 根据当前条件调整循环控制流。
            continue
        # 调用 append 完成当前阶段的外部交互或状态处理。
        observations.append(
            _observation(
                subject_type="provider_account",
                subject_key=f"provider_account:{account.id}:contract:{contract.id}",
                title=f"供应合同到期预警：{account.account_label}",
                message=f"当前 {contract.cost_mode} 合同剩余 {days} 天，已满足模板预警条件。",
                evidence={
                    "provider_account_id": account.id,
                    "cost_version_id": contract.id,
                    "cost_mode": contract.cost_mode,
                    "effective_to": contract.effective_to.isoformat(),
                    "days_remaining": days,
                    "operator": operator,
                    "threshold_days": threshold,
                },
                observed_at=now,
            )
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return observations


# 业务意图：评估访问 Key 剩余自然日。
async def evaluate_access_key_expiry(session, policy) -> list[Observation]:
    """评估访问 Key 剩余自然日。

    已过期 (expires_at<now) 的 Key 不进入评估；无到期时间的 Key 也排除。
    """
    # 准备 settings，作为当前流程的中间状态或输出数据。
    settings = policy.settings
    # 调用 str 获取 operator，供后续业务分支继续处理。
    operator = str(settings["operator"])
    # 调用 int 获取 threshold，供后续业务分支继续处理。
    threshold = int(settings["threshold_days"])
    # 调用 _now 获取 now，供后续业务分支继续处理。
    now = _now()
    # 调用 list 获取 keys，供后续业务分支继续处理。
    keys = list(
        (
            await session.execute(
                select(AccessKey)
                .where(
                    AccessKey.enterprise_id == policy.enterprise_id,
                    AccessKey.status.in_(settings["key_statuses"]),
                    AccessKey.expires_at.is_not(None),
                    # 已过期 Key 不由本评估器开单，避免对失效主体反复告警。
                    AccessKey.expires_at >= now,
                )
                .order_by(AccessKey.id)
            )
        )
        .scalars()
        .all()
    )
    # 准备 observations，作为当前流程的中间状态或输出数据。
    observations: list[Observation] = []
    # 遍历 keys，逐项执行当前集合的处理逻辑。
    for access_key in keys:
        # 调用 _days_remaining 获取 days，供后续业务分支继续处理。
        days = _days_remaining(access_key.expires_at, now)
        # 根据 not compare_value(days, operator, threshold) 选择对应业务分支。
        if not compare_value(days, operator, threshold):
            # 根据当前条件调整循环控制流。
            continue
        # 调用 append 完成当前阶段的外部交互或状态处理。
        observations.append(
            _observation(
                subject_type="access_key",
                subject_key=f"access_key:{access_key.id}",
                title=f"访问 Key 到期预警：{access_key.name}",
                message=f"访问 Key 剩余 {days} 天，已满足模板预警条件。",
                evidence={
                    "access_key_id": access_key.id,
                    "owner_user_id": access_key.owner_user_id,
                    "key_status": access_key.status,
                    "expires_at": access_key.expires_at.isoformat(),
                    "days_remaining": days,
                    "operator": operator,
                    "threshold_days": threshold,
                },
                observed_at=now,
            )
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return observations


# 业务意图：检查供应账号是否处于需要重新认证或凭证不可读状态。
async def evaluate_provider_credential_reauth(session, policy) -> list[Observation]:
    """检查供应账号是否处于需要重新认证或凭证不可读状态。

    无数值阈值，只要 manual_status 落在策略所选状态即命中。
    """
    # 调用 list 获取 accounts，供后续业务分支继续处理。
    accounts = list(
        (
            await session.execute(
                select(ProviderAccount)
                .where(
                    ProviderAccount.enterprise_id == policy.enterprise_id,
                    ProviderAccount.scope == "enterprise",
                    ProviderAccount.manual_status.in_(policy.settings["statuses"]),
                )
                .order_by(ProviderAccount.id)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return [
        _observation(
            subject_type="provider_account",
            subject_key=f"provider_account:{account.id}:credential",
            title=f"供应账号认证预警：{account.account_label}",
            message=(
                "供应账号需要重新认证。" if account.manual_status == "reauth_required" else "供应账号凭证当前不可读取。"
            ),
            evidence={
                "provider_account_id": account.id,
                "manual_status": account.manual_status,
            },
            observed_at=account.updated_at,
        )
        for account in accounts
    ]


# 准备 BUILTIN_EVALUATORS，作为当前流程的中间状态或输出数据。
BUILTIN_EVALUATORS = {
    "business_quota": evaluate_business_quota,
    "financial_budget": evaluate_financial_budget,
    "upstream_quota_window": evaluate_upstream_quota_window,
    "upstream_prepaid_balance": evaluate_upstream_prepaid_balance,
    "provider_contract_expiry": evaluate_provider_contract_expiry,
    "access_key_expiry": evaluate_access_key_expiry,
    "provider_credential_reauth": evaluate_provider_credential_reauth,
}


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["BUILTIN_EVALUATORS", "Observation", "compare_value"]
