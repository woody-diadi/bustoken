"""声明独立 Poller 可执行的周期性业务 pass 及其配置筛选。"""

# 模块说明：实现 registry 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Awaitable, Callable 依赖，使 registry 使用标准接口完成其职责
from collections.abc import Awaitable, Callable

# 装配 dataclass 依赖，使 registry 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 import_module 依赖，使 registry 使用标准接口完成其职责
from importlib import import_module

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import Settings, settings


# 准备 _JOB_LABELS_ZH，作为当前流程的中间状态或输出数据。
_JOB_LABELS_ZH = {
    "audit-outbox": "审计日志投递",
    "request-audit": "请求审计",
    "content-integrity": "内容完整性校验",
    "business-outbox": "业务事件投递",
    "reservation-expiry": "过期预留清理",
    "quota-cycles": "额度周期处理",
    "unknown-usage-deadlines": "未知用量到期处理",
    "account-quota-poll": "账号额度轮询",
    "local-inference-health": "本地推理健康检查",
    "local-model-sync": "本地模型同步",
    "costing-compensation": "成本补偿",
    "subscription-lifecycle": "订阅生命周期",
    "subscription-closing": "订阅关账",
    "gateway-recovery": "网关恢复",
    "gateway-settlement": "网关结算",
    "enterprise-alerting": "企业告警",
    "token-cleanup": "令牌清理",
    "exports": "导出任务",
    "audit-compliance": "审计合规",
    "sla-operations": "SLA任务处理",
    "archive-lifecycle": "数据归档",
}


# 业务意图：描述一个 latest-only 周期扫描及其运行入口。
@dataclass(frozen=True, slots=True)
class Job:
    """描述一个 latest-only 周期扫描及其运行入口。

    所有同名进程通过同一任务记录竞争所有权；``enabled`` 只决定当前进程是否
    创建执行循环，不改变任务在注册表中的存在性。
    """

    # 准备 name，作为当前流程的中间状态或输出数据。
    name: str
    # 准备 interval_seconds，作为当前流程的中间状态或输出数据。
    interval_seconds: int
    # 准备 runner，作为当前流程的中间状态或输出数据。
    runner: Callable[[], Awaitable[object]]
    # 准备 enabled，作为当前流程的中间状态或输出数据。
    enabled: bool = True

    # 业务意图：返回中文加英文的日志名称；任务认领和配置筛选仍使用原始 name。
    @property
    def log_name(self) -> str:
        """返回中文加英文的日志名称；任务认领和配置筛选仍使用原始 name。"""
        # 调用 get 获取 label，供后续业务分支继续处理。
        label = _JOB_LABELS_ZH.get(self.name)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return f"{label}({self.name})" if label else self.name

    # 业务意图：在创建后台循环前拒绝空名称、过长名称或非正间隔。
    def __post_init__(self) -> None:
        """在创建后台循环前拒绝空名称、过长名称或非正间隔。"""

        # 名称用于数据库幂等键，间隔用于时间槽计算；任一非法值都会使领取语义不成立。
        if not self.name or len(self.name) > 128 or self.interval_seconds <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("job name and positive interval are required")


# 经 frozenset 取得 AUDIT_JOBS，供 registry 后续步骤使用
AUDIT_JOBS = frozenset({"audit-outbox", "request-audit", "content-integrity", "audit-compliance"})

# Each process imports only its permitted runners. Names and leases remain globally stable.
_JOB_SPECS = (
    ("audit-outbox", "AUDIT_OUTBOX_INTERVAL_SECONDS", "platform.services.audit_service", "run_audit_outbox_pass"),
    ("request-audit", "AUDIT_OUTBOX_INTERVAL_SECONDS", "integrations.request_audit", "run_request_audit_pass"),
    (
        "content-integrity",
        "CONTENT_INTEGRITY_INTERVAL_SECONDS",
        "integrations.content_integrity_verification",
        "run_content_integrity_pass",
    ),
    ("audit-compliance", "AUDIT_COMPLIANCE_INTERVAL_SECONDS", "background_runtime", "run_audit_compliance_pass"),
    ("business-outbox", "OUTBOX_DISPATCH_INTERVAL_SECONDS", "background_runtime", "run_outbox_dispatch_pass"),
    ("reservation-expiry", "RESERVATION_SWEEPER_INTERVAL_SECONDS", "reservation_worker", "run_reservation_expiry_pass"),
    ("quota-cycles", "QUOTA_CYCLE_POLL_INTERVAL_SECONDS", "governance.reset_runtime", "run_quota_cycle_pass"),
    (
        "unknown-usage-deadlines",
        "UNKNOWN_USAGE_DEADLINE_INTERVAL_SECONDS",
        "accounting.gateway_workers",
        "run_unknown_usage_deadline_pass",
    ),
    (
        "account-quota-poll",
        "ACCOUNT_QUOTA_POLL_SCAN_SECONDS",
        "supply.quota_runtime.worker",
        "run_account_quota_poll_pass",
    ),
    (
        "local-inference-health",
        "LOCAL_INFERENCE_HEALTH_INTERVAL_SECONDS",
        "supply.local_inference_worker",
        "run_local_inference_health_pass",
    ),
    (
        "local-model-sync",
        "LOCAL_INFERENCE_MODEL_SYNC_INTERVAL_SECONDS",
        "supply.local_inference_worker",
        "run_local_inference_model_sync_pass",
    ),
    (
        "costing-compensation",
        "COSTING_COMPENSATION_INTERVAL_SECONDS",
        "background_runtime",
        "run_costing_compensation_pass",
    ),
    (
        "subscription-lifecycle",
        "SUBSCRIPTION_LIFECYCLE_INTERVAL_SECONDS",
        "background_runtime",
        "run_subscription_lifecycle_pass",
    ),
    (
        "subscription-closing",
        "SUBSCRIPTION_CLOSING_INTERVAL_SECONDS",
        "background_runtime",
        "run_subscription_closing_pass",
    ),
    (
        "gateway-recovery",
        "GATEWAY_RECOVERY_INTERVAL_SECONDS",
        "accounting.gateway_workers",
        "run_gateway_recovery_pass",
    ),
    (
        "gateway-settlement",
        "GATEWAY_SETTLEMENT_INTERVAL_SECONDS",
        "accounting.gateway_workers",
        "run_gateway_settlement_pass",
    ),
    ("enterprise-alerting", "ENTERPRISE_ALERTING_INTERVAL_SECONDS", "alerting.runtime", "run_enterprise_alerting_pass"),
    ("token-cleanup", "TOKEN_CLEANUP_INTERVAL_SECONDS", "app.utils.jwt_utils", "run_token_cleanup_pass"),
    ("exports", "EXPORT_SCHEDULE_INTERVAL_SECONDS", "background_runtime", "run_exports_pass"),
    ("sla-operations", "SLA_OPERATIONS_INTERVAL_SECONDS", "background_runtime", "run_sla_operations_pass"),
    ("archive-lifecycle", "ARCHIVE_INTERVAL_SECONDS", "archival.runtime", "run_archive_pass"),
)


def get_jobs(config: Settings = settings, *, role: str = "poller") -> tuple[Job, ...]:
    """Enforce service ownership even for wildcards and explicit CLI overrides."""
    # 调用 config.validate_poller_config 完成 get_jobs 此阶段的边界操作
    config.validate_poller_config()
    # 用 role 守住此处前置约束，不满足合法路径时立即拒绝继续
    if role not in {"poller", "audit-consumer"}:
        # 终止 get_jobs 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError(f"Invalid background service role: {role}")
    # 按此处筛选与映射规则准备 specs，限定后续处理的数据范围
    specs = [spec for spec in _JOB_SPECS if (spec[0] in AUDIT_JOBS) == (role == "audit-consumer")]
    # 按此处筛选与映射规则准备 names，限定后续处理的数据范围
    names = {spec[0] for spec in specs}
    # 保存 prefix 的阶段状态，供 get_jobs 后续判断与输出复用
    prefix = "AUDIT_CONSUMER" if role == "audit-consumer" else "POLLER"
    # 按此处筛选与映射规则准备 included，限定后续处理的数据范围
    included = {name.strip() for name in getattr(config, f"{prefix}_ENABLED_JOBS").split(",") if name.strip()}
    # 按此处筛选与映射规则准备 excluded，限定后续处理的数据范围
    excluded = {name.strip() for name in getattr(config, f"{prefix}_DISABLED_JOBS").split(",") if name.strip()}
    # 用 included、len 守住此处前置约束，不满足合法路径时立即拒绝继续
    if "*" in included and len(included) != 1:
        # 终止 get_jobs 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError(f"Use * alone or a comma-separated list in {prefix}_ENABLED_JOBS")
    # 保存 unknown 的阶段状态，供 get_jobs 后续判断与输出复用
    unknown = (included - {"*"} | excluded) - names
    # 用 unknown 守住此处前置约束，不满足合法路径时立即拒绝继续
    if unknown:
        # 终止 get_jobs 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError(f"Unknown Poller job names or jobs outside {role} ownership: {', '.join(sorted(unknown))}")
    # 为 get_jobs 固定 jobs 的成员与顺序，后续处理以此集合为边界
    jobs = []
    # 逐轮处理 specs，使 get_jobs 按声明的范围推进
    for name, interval, module, function in specs:
        # 保存 module 的阶段状态，供 get_jobs 后续判断与输出复用
        module = module if module.startswith("app.") else f"app.domains.{module}"
        # 经 getattr 取得 runner，供 get_jobs 后续步骤使用
        runner = getattr(import_module(module), function)
        # 通过 jobs.append 维护 get_jobs 的阶段集合，使后续成员处理基于最新状态
        jobs.append(
            Job(name, getattr(config, interval), runner, ("*" in included or name in included) and name not in excluded)
        )
    # 将 tuple、jobs 交还调用方，作为 get_jobs 的处理结果
    return tuple(jobs)
