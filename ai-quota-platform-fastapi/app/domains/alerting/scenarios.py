"""Versioned built-in enterprise alert scenario catalogue.

Only the templates in this module can be instantiated.  Their settings are a
closed, option-backed contract so the control page never has to accept free
form condition JSON.  Custom evaluators can still be registered in code later
without exposing custom scenarios over HTTP.

版本化的内置企业告警场景目录。

只有本模块模板可通过 HTTP 实例化；settings 是封闭的选项契约，控制台不接受自由条件 JSON。自定义评估器可在代码中注册，但不会通过 HTTP 暴露自定义场景。

默认阈值来自各场景 settings，而不是写死的 80%/90%/100% 三级：额度/上游剩余默认 lte 20%；财务占用默认 gte 80%；合同/Key 到期默认 lte 30 天。百分比选项 0-100，天数 0-365（0 表示当天）。
"""

# 模块说明：实现 scenarios 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asdict, dataclass 依赖，使 scenarios 使用标准接口完成其职责
from dataclasses import asdict, dataclass

# 装配 Any, Literal 依赖，使 scenarios 使用标准接口完成其职责
from typing import Any, Literal


# 准备 SettingControl，作为当前流程的中间状态或输出数据。
SettingControl = Literal["select", "multi_select"]


# 业务意图：单个可选项：label 给人看，value 写入策略。
@dataclass(frozen=True)
class AlertSettingOption:
    """单个可选项：label 给人看，value 写入策略。"""

    # 准备 label，作为当前流程的中间状态或输出数据。
    label: str
    # 准备 value，作为当前流程的中间状态或输出数据。
    value: str | int


# 业务意图：场景设置字段，只允许 select / multi_select。
@dataclass(frozen=True)
class AlertSettingField:
    """场景设置字段，只允许 select / multi_select。"""

    # 准备 key，作为当前流程的中间状态或输出数据。
    key: str
    # 准备 label，作为当前流程的中间状态或输出数据。
    label: str
    # 准备 control，作为当前流程的中间状态或输出数据。
    control: SettingControl
    # 准备 options，作为当前流程的中间状态或输出数据。
    options: tuple[AlertSettingOption, ...]
    # 准备 default，作为当前流程的中间状态或输出数据。
    default: str | int | tuple[str | int, ...]
    # 准备 suffix，作为当前流程的中间状态或输出数据。
    suffix: str | None = None

    # 业务意图：转成前端可用的字典，tuple 默认值展开为 list。
    def public(self) -> dict[str, Any]:
        """转成前端可用的字典，tuple 默认值展开为 list。"""
        # 调用 asdict 获取 value，供后续业务分支继续处理。
        value = asdict(self)
        # 准备 value['options']，作为当前流程的中间状态或输出数据。
        value["options"] = [asdict(option) for option in self.options]
        # 根据 isinstance(value['default'], tuple) 选择对应业务分支。
        if isinstance(value["default"], tuple):
            # 调用 list 获取 value['default']，供后续业务分支继续处理。
            value["default"] = list(value["default"])
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value


# 业务意图：一条内置场景的封闭定义，含默认阈值与评估器键。
@dataclass(frozen=True)
class AlertScenarioDefinition:
    """一条内置场景的封闭定义，含默认阈值与评估器键。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int
    # 准备 category，作为当前流程的中间状态或输出数据。
    category: str
    # 准备 name，作为当前流程的中间状态或输出数据。
    name: str
    # 准备 description，作为当前流程的中间状态或输出数据。
    description: str
    # 准备 source，作为当前流程的中间状态或输出数据。
    source: str
    # 准备 subject_type，作为当前流程的中间状态或输出数据。
    subject_type: str
    # 准备 default_severity，作为当前流程的中间状态或输出数据。
    default_severity: str
    # 准备 setting_fields，作为当前流程的中间状态或输出数据。
    setting_fields: tuple[AlertSettingField, ...]
    # 准备 evaluator_key，作为当前流程的中间状态或输出数据。
    evaluator_key: str
    # 准备 evaluation_status，作为当前流程的中间状态或输出数据。
    evaluation_status: str = "ready"
    # 准备 builtin，作为当前流程的中间状态或输出数据。
    builtin: bool = True
    # 准备 supported_channels，作为当前流程的中间状态或输出数据。
    supported_channels: tuple[str, ...] = ("in_app", "email")

    # 业务意图：按字段默认值生成策略 settings。
    @property
    def default_settings(self) -> dict[str, Any]:
        """按字段默认值生成策略 settings。"""
        # 准备 values，作为当前流程的中间状态或输出数据。
        values: dict[str, Any] = {}
        # 遍历 self.setting_fields，逐项执行当前集合的处理逻辑。
        for field in self.setting_fields:
            # 准备 default，作为当前流程的中间状态或输出数据。
            default = field.default
            # 准备 values[field.key]，作为当前流程的中间状态或输出数据。
            values[field.key] = list(default) if isinstance(default, tuple) else default
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return values

    # 业务意图：输出控制台所需的公开场景契约。
    def public(self) -> dict[str, Any]:
        """输出控制台所需的公开场景契约。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "code": self.code,
            "version": self.version,
            "category": self.category,
            "name": self.name,
            "description": self.description,
            "source": self.source,
            "subject_type": self.subject_type,
            "default_severity": self.default_severity,
            "default_settings": self.default_settings,
            "setting_fields": [field.public() for field in self.setting_fields],
            "evaluator_key": self.evaluator_key,
            "evaluation_status": self.evaluation_status,
            "builtin": self.builtin,
            "supported_channels": list(self.supported_channels),
        }


# 业务意图：把 (label, value) 对转成不可变选项元组。
def _options(*items: tuple[str, str | int]) -> tuple[AlertSettingOption, ...]:
    """把 (label, value) 对转成不可变选项元组。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return tuple(AlertSettingOption(label=label, value=value) for label, value in items)


# 调用 _options 获取 COMPARISON_OPTIONS，供后续业务分支继续处理。
COMPARISON_OPTIONS = _options(
    ("小于（<）", "lt"),
    ("小于等于（≤）", "lte"),
    ("等于（=）", "eq"),
    ("大于等于（≥）", "gte"),
    ("大于（>）", "gt"),
)
# 调用 tuple 获取 PERCENT_OPTIONS，供后续业务分支继续处理。
PERCENT_OPTIONS = tuple(
    # 百分比阈值 0-100，步进 1%。
    AlertSettingOption(label=f"{value}%", value=value)
    for value in range(101)
)
# 调用 tuple 获取 DAY_OPTIONS，供后续业务分支继续处理。
DAY_OPTIONS = tuple(
    AlertSettingOption(label=("当天" if value == 0 else f"{value} 天"), value=value)
    # 提前天数 0-365；0 的展示文案是当天。
    for value in range(366)
)


# 业务意图：比较运算符字段，默认值由场景决定。
def _comparison(default: str) -> AlertSettingField:
    """比较运算符字段，默认值由场景决定。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AlertSettingField("operator", "比较方式", "select", COMPARISON_OPTIONS, default)


# 业务意图：0-100 的百分比阈值字段。
def _percent(default: int) -> AlertSettingField:
    """0-100 的百分比阈值字段。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AlertSettingField(
        "threshold_percent",
        "阈值百分比",
        "select",
        PERCENT_OPTIONS,
        default,
        suffix="%",
    )


# 业务意图：0-365 的提前天数字段，0 表示当天。
def _absolute_balance() -> tuple[AlertSettingField, ...]:
    """Absolute values must name their settlement unit. No currency conversion is implied."""
    return (
        AlertSettingField(
            "balance_currency",
            "绝对余额币种",
            "select",
            _options(("不启用", "none"), *((code, code) for code in ("CNY", "USD", "EUR", "GBP", "HKD", "JPY"))),
            "none",
        ),
        AlertSettingField(
            "minimum_balance",
            "余额下限",
            "select",
            _options(
                *((str(value), value) for value in (0, 1, 2, 5, 10, 20, 30, 50, 100, 200, 500, 1000, 2000, 5000, 10000))
            ),
            0,
        ),
    )


def _days(default: int) -> AlertSettingField:
    """0-365 的提前天数字段，0 表示当天。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AlertSettingField(
        "threshold_days",
        "提前天数",
        "select",
        DAY_OPTIONS,
        default,
        suffix="天",
    )


# 准备 BUILTIN_SCENARIOS，作为当前流程的中间状态或输出数据。
BUILTIN_SCENARIOS: tuple[AlertScenarioDefinition, ...] = (
    AlertScenarioDefinition(
        # 默认剩余比例 lte 20%。
        code="business_quota_low",
        version=2,
        category="quota",
        name="业务额度不足或耗尽",
        description="按企业、部门、项目、项目负责人或访问 Key 的 QUOTA-EQ 剩余比例预警。",
        source="quota_accounts + quota_balance_projections",
        subject_type="quota_account",
        default_severity="warning",
        setting_fields=(
            _comparison("lte"),
            _percent(20),
            AlertSettingField(
                "scope_types",
                "额度范围",
                "multi_select",
                _options(
                    ("企业", "enterprise"),
                    ("部门", "department"),
                    ("项目负责人", "project_manager"),
                    ("项目", "project"),
                    ("项目部门", "project_department"),
                    ("访问 Key", "access_key"),
                ),
                ("enterprise", "department", "project_manager", "project", "project_department", "access_key"),
            ),
        ),
        evaluator_key="business_quota",
    ),
    AlertScenarioDefinition(
        # 默认占用比例 gte 80%。
        code="financial_budget_threshold",
        version=2,
        category="finance",
        name="财务预算临界或超支",
        description="单笔预算比例优先，未指定时跟随模板。零预算只要产生正净成本就预警。",
        source="financial_budget_periods + usage_cost_entries",
        subject_type="financial_budget",
        default_severity="warning",
        setting_fields=(
            _comparison("gte"),
            _percent(80),
            AlertSettingField(
                "scope_types",
                "预算范围",
                "multi_select",
                _options(("企业", "enterprise"), ("部门", "department"), ("项目", "project")),
                ("enterprise", "department", "project"),
            ),
        ),
        evaluator_key="financial_budget",
    ),
    AlertScenarioDefinition(
        # 默认窗口剩余 lte 20%。
        code="upstream_quota_window_low",
        version=2,
        category="supply",
        name="上游额度窗口不足",
        description="按企业供应账号原生额度窗口的剩余百分比预警。",
        source="account_quota_windows",
        subject_type="provider_account",
        default_severity="warning",
        setting_fields=(
            _comparison("lte"),
            _percent(20),
            *_absolute_balance(),
            AlertSettingField(
                "window_types",
                "额度窗口",
                "multi_select",
                _options(
                    ("5 小时", "five_hour"),
                    ("周", "weekly"),
                    ("月", "monthly"),
                    ("余额", "balance"),
                ),
                ("five_hour", "weekly", "monthly", "balance"),
            ),
        ),
        evaluator_key="upstream_quota_window",
    ),
    AlertScenarioDefinition(
        # 默认预付剩余 lte 20%。
        code="upstream_prepaid_balance_low",
        version=2,
        category="supply",
        name="上游预付余额不足",
        description="仅判断有效快照。耗尽立即预警，缺少总额时按配置币种的余额下限判断。",
        source="account_quota_windows(window_type=balance)",
        subject_type="provider_account",
        default_severity="warning",
        setting_fields=(_comparison("lte"), _percent(20), *_absolute_balance()),
        evaluator_key="upstream_prepaid_balance",
    ),
    AlertScenarioDefinition(
        # 默认剩余自然日 lte 30 天。
        code="provider_contract_expiry",
        version=2,
        category="contract",
        name="供应订阅或采购合同到期",
        description="按企业供应账号当前生效成本合同的剩余自然天数预警。",
        source="provider_account_cost_versions",
        subject_type="provider_account",
        default_severity="warning",
        setting_fields=(
            _comparison("lte"),
            _days(30),
            AlertSettingField(
                "cost_modes",
                "合同类型",
                "multi_select",
                _options(("按量采购", "payg"), ("固定订阅", "subscription")),
                ("payg", "subscription"),
            ),
        ),
        evaluator_key="provider_contract_expiry",
    ),
    AlertScenarioDefinition(
        # 默认剩余自然日 lte 30 天。
        code="access_key_expiry",
        version=2,
        category="access",
        name="访问 Key 即将到期",
        description="按企业访问 Key 的剩余自然天数预警。",
        source="access_keys",
        subject_type="access_key",
        default_severity="warning",
        setting_fields=(
            _comparison("lte"),
            _days(30),
            AlertSettingField(
                "key_statuses",
                "Key 状态",
                "multi_select",
                _options(("待领取", "pending_claim"), ("已启用", "active"), ("撤销中", "revoking")),
                ("active",),
            ),
        ),
        evaluator_key="access_key_expiry",
    ),
    AlertScenarioDefinition(
        code="provider_credential_reauth",
        version=2,
        category="credential",
        name="供应账号需要重新认证",
        description="检查企业供应账号是否需要重新认证或存在不可读取的凭证。",
        source="provider_accounts",
        subject_type="provider_account",
        default_severity="critical",
        setting_fields=(
            AlertSettingField(
                "statuses",
                "异常状态",
                "multi_select",
                _options(("需要重新认证", "reauth_required"), ("凭证不可读取", "credential_unreadable")),
                ("reauth_required", "credential_unreadable"),
            ),
        ),
        evaluator_key="provider_credential_reauth",
    ),
)

# 准备 _SCENARIOS，作为当前流程的中间状态或输出数据。
_SCENARIOS = {scenario.code: scenario for scenario in BUILTIN_SCENARIOS}


# 业务意图：类型与值都相同才视为命中，避免 20 与字符串 20 互通。
def _same_option_value(left: object, right: object) -> bool:
    """类型与值都相同才视为命中，避免 20 与字符串 20 互通。"""
    # 比较选项时要求类型一致，防止 20 与字符串 20 被当成同一项。
    return type(left) is type(right) and left == right


# 业务意图：Merge defaults and reject unknown, free-form, or ill-typed values.
def normalize_scenario_settings(
    scenario: AlertScenarioDefinition,
    supplied: dict[str, Any] | None,
) -> dict[str, Any]:
    """Merge defaults and reject unknown, free-form, or ill-typed values.

    合并默认值，拒绝未知键、空多选和未在选项中的值。

    Args:
        scenario: 内置场景定义。
        supplied: 调用方提交的 settings，可为 None。

    Returns:
        规范化后的完整 settings。

    Raises:
        ValueError: settings 非法或包含不受支持的键。
    """

    # 准备 values，作为当前流程的中间状态或输出数据。
    values = scenario.default_settings
    # 根据 supplied is None 选择对应业务分支。
    if supplied is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return values
    # 根据 not isinstance(supplied, dict) 选择对应业务分支。
    if not isinstance(supplied, dict):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("alert_scenario_settings_invalid")
    # 准备 fields，作为当前流程的中间状态或输出数据。
    fields = {field.key: field for field in scenario.setting_fields}
    # 调用 sorted 获取 unknown，供后续业务分支继续处理。
    unknown = sorted(set(supplied) - set(fields))
    # 根据 unknown 选择对应业务分支。
    if unknown:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"alert_scenario_settings_unsupported:{','.join(unknown)}")
    # 遍历 supplied.items()，逐项执行当前集合的处理逻辑。
    for key, candidate in supplied.items():
        # 准备 field，作为当前流程的中间状态或输出数据。
        field = fields[key]
        # 调用 tuple 获取 allowed，供后续业务分支继续处理。
        allowed = tuple(option.value for option in field.options)
        # 根据 field.control == 'multi_select' 选择对应业务分支。
        if field.control == "multi_select":
            # 根据 not isinstance(candidate, list) or not candidate 选择对应业务分支。
            if not isinstance(candidate, list) or not candidate:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"alert_scenario_setting_invalid:{key}")
            # 准备 normalized，作为当前流程的中间状态或输出数据。
            normalized: list[str | int] = []
            # 遍历 candidate，逐项执行当前集合的处理逻辑。
            for item in candidate:
                # 根据 not any((_same_option_value(item, option) for option in allowed)) 选择对应业务分支。
                if not any(_same_option_value(item, option) for option in allowed):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise ValueError(f"alert_scenario_setting_invalid:{key}")
                # 根据 not any((_same_option_value(item, existing) for existing in normalized)) 选择对应业务分支。
                if not any(_same_option_value(item, existing) for existing in normalized):
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    normalized.append(item)
            # 准备 values[key]，作为当前流程的中间状态或输出数据。
            values[key] = normalized
            # 根据当前条件调整循环控制流。
            continue
        # 根据 not any((_same_option_value(candidate, option) for option in allowed)) 选择对应业务分支。
        if not any(_same_option_value(candidate, option) for option in allowed):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError(f"alert_scenario_setting_invalid:{key}")
        # 准备 values[key]，作为当前流程的中间状态或输出数据。
        values[key] = candidate
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return values


# 业务意图：返回全部内置场景定义。
def builtin_scenarios() -> tuple[AlertScenarioDefinition, ...]:
    """返回全部内置场景定义。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return BUILTIN_SCENARIOS


# 业务意图：按 code 查找内置场景，未知则返回 None。
def get_scenario(code: str) -> AlertScenarioDefinition | None:
    """按 code 查找内置场景，未知则返回 None。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _SCENARIOS.get(code)


# 业务意图：查找内置场景，未知则抛出 alert_scenario_not_supported。
def require_scenario(code: str) -> AlertScenarioDefinition:
    """查找内置场景，未知则抛出 alert_scenario_not_supported。"""
    # 调用 get_scenario 获取 scenario，供后续业务分支继续处理。
    scenario = get_scenario(code)
    # 根据 scenario is None 选择对应业务分支。
    if scenario is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("alert_scenario_not_supported")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return scenario


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "BUILTIN_SCENARIOS",
    "AlertScenarioDefinition",
    "AlertSettingField",
    "AlertSettingOption",
    "builtin_scenarios",
    "get_scenario",
    "normalize_scenario_settings",
    "require_scenario",
]
