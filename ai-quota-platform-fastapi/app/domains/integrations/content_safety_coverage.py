"""记录每个内容检查阶段的实际执行情况，与命中来源及原始响应证据分开。"""

# 模块说明：实现 content_safety_coverage 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 time 依赖，使 content_safety_coverage 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 content_safety_coverage 使用标准接口完成其职责
from typing import Any


# 准备 SOURCES，作为当前流程的中间状态或输出数据。
SOURCES = ("mask", "regex", "cel", "cloud", "local_llm")
# 准备 STATUSES，作为当前流程的中间状态或输出数据。
STATUSES = ("passed", "matched", "error", "skipped")
# 发布能力边界：V2 验收前保持关闭，不接受企业策略或环境配置覆盖。
OUTPUT_VALIDATION_AVAILABLE = False
# 准备 REASONS，作为当前流程的中间状态或输出数据。
REASONS = (
    "output_validation_deferred",
    "policy_missing",
    "policy_disabled",
    "stage_disabled",
    "disabled",
    "no_rules",
    "no_providers",
    "no_detectors",
    "blocked",
    "previous_error",
    "not_reached",
    "stream_too_large",
    "stream_interrupted",
    "content_too_large",
    "invalid_content_limit",
)
# 准备 EVENT_TYPES，作为当前流程的中间状态或输出数据。
EVENT_TYPES = {
    "passed": "content_validation_passed",
    "matched": "content_policy_match",
    "error": "content_validation_error",
    "skipped": "content_validation_skipped",
}


# 业务意图：输出检测留待 V2；运行时和控制面使用同一个能力边界。
def output_validation_available() -> bool:
    """输出检测留待 V2；运行时和控制面使用同一个能力边界。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return OUTPUT_VALIDATION_AVAILABLE


# 业务意图：区分无策略、策略关闭和阶段关闭，避免把直通记录成已检测。
def disabled_reason(policy: Any, stage: str) -> str | None:
    """区分无策略、策略关闭和阶段关闭，避免把直通记录成已检测。"""
    # 根据 stage == 'output' and (not output_validation_available()) 选择对应业务分支。
    if stage == "output" and not output_validation_available():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "output_validation_deferred"
    # 根据 policy is None 选择对应业务分支。
    if policy is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "policy_missing"
    # 根据 not getattr(policy, 'enabled', True) 选择对应业务分支。
    if not getattr(policy, "enabled", True):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "policy_disabled"
    # 根据 not getattr(policy, f'{stage}_validation_enabled', False) 选择对应业务分支。
    if not getattr(policy, f"{stage}_validation_enabled", False):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "stage_disabled"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：以实际规则评估和服务尝试为依据，收集一个阶段的执行摘要。
class DetectionCoverage:
    """以实际规则评估和服务尝试为依据，收集一个阶段的执行摘要。"""

    # 业务意图：固定当前策略身份、版本、失败模式和待执行检测类型。
    def __init__(self, policy: Any, stage: str, *, explicit_providers: bool = False) -> None:
        """固定当前策略身份、版本、失败模式和待执行检测类型。"""
        # 调用 disabled_reason 获取 self.reason，供后续业务分支继续处理。
        self.reason = disabled_reason(policy, stage)
        # 准备 self.content_size，作为当前流程的中间状态或输出数据。
        self.content_size: dict[str, int] | None = None
        # 调用 getattr 获取 self.policy_id，供后续业务分支继续处理。
        self.policy_id = getattr(policy, "id", None)
        # 调用 getattr 获取 self.policy_version，供后续业务分支继续处理。
        self.policy_version = getattr(policy, "active_version", None)
        # 准备 self.failure_modes，作为当前流程的中间状态或输出数据。
        self.failure_modes = {
            "cloud": getattr(policy, "cloud_failure_mode", None),
            "local_llm": getattr(policy, "llm_failure_mode", None),
        }
        # 准备 self.detectors，作为当前流程的中间状态或输出数据。
        self.detectors: dict[str, dict[str, Any]] = {}
        # 遍历 SOURCES，逐项执行当前集合的处理逻辑。
        for source in SOURCES:
            # 准备 enabled，作为当前流程的中间状态或输出数据。
            enabled = source == "mask" or bool(getattr(policy, f"{source}_enabled", False))
            # 根据 source == 'cloud' and explicit_providers 选择对应业务分支。
            if source == "cloud" and explicit_providers:
                # 准备 enabled，作为当前流程的中间状态或输出数据。
                enabled = True
            # 准备 self.detectors[source]，作为当前流程的中间状态或输出数据。
            self.detectors[source] = {
                "source": source,
                "status": "pending" if enabled and self.reason is None else "skipped",
                "reason": self.reason or (None if enabled else "disabled"),
                "rules_checked": 0,
                "rules_failed": 0,
                "latency_ms": 0,
                "services": [],
            }
            # 根据 source == 'mask' 选择对应业务分支。
            if source == "mask":
                # 准备 self.detectors[source]['replacements']，作为当前流程的中间状态或输出数据。
                self.detectors[source]["replacements"] = 0

    # 业务意图：到达检测步骤后，先记为空配置；实际执行会覆盖此状态。
    def begin(self, source: str) -> None:
        """到达检测步骤后，先记为空配置；实际执行会覆盖此状态。"""
        # 调用 update 完成当前阶段的外部交互或状态处理。
        self.detectors[source].update(status="skipped", reason="no_rules" if source in SOURCES[:3] else "no_providers")

    # 业务意图：每条实际尝试的规则计数一次，编译或评估失败也明确计入异常。
    def rule(self, source: str, started: float, *, matched: bool = False, failed: bool = False) -> None:
        """每条实际尝试的规则计数一次，编译或评估失败也明确计入异常。"""
        # 准备 item，作为当前流程的中间状态或输出数据。
        item = self.detectors[source]
        # 准备 item['rules_checked']，作为当前流程的中间状态或输出数据。
        item["rules_checked"] += 1
        # 调用 int 获取 item['rules_failed']，供后续业务分支继续处理。
        item["rules_failed"] += int(failed)
        # 调用 max 获取 item['latency_ms']，供后续业务分支继续处理。
        item["latency_ms"] += max(0, int((time.perf_counter() - started) * 1000))
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = "error" if failed else "matched" if matched else "passed"
        # 调用 _outcome 完成当前阶段的外部交互或状态处理。
        self._outcome(item, status)

    # 业务意图：保留异常及命中，不让后续通过覆盖已发生的结果。
    @staticmethod
    def _outcome(item: dict[str, Any], status: str) -> None:
        """保留异常及命中，不让后续通过覆盖已发生的结果。"""
        # 准备 order，作为当前流程的中间状态或输出数据。
        order = {"pending": 0, "skipped": 0, "passed": 1, "matched": 2, "error": 3}
        # 根据 order[status] >= order[item['status']] 选择对应业务分支。
        if order[status] >= order[item["status"]]:
            # 调用 update 完成当前阶段的外部交互或状态处理。
            item.update(status=status, reason=None)

    # 业务意图：完成阶段摘要；只复制服务定位字段，原始响应仍由 BUG-06 单独保管。
    def snapshot(
        self,
        *,
        attempts: list[dict[str, Any]] | None = None,
        blocked: bool = False,
        reason: str | None = None,
        stop_reason: str | None = None,
    ) -> dict[str, Any]:
        """完成阶段摘要；只复制服务定位字段，原始响应仍由 BUG-06 单独保管。"""
        # 遍历 attempts or []，逐项执行当前集合的处理逻辑。
        for attempt in attempts or []:
            # 准备 item，作为当前流程的中间状态或输出数据。
            item = self.detectors[attempt["source"]]
            # 准备 result，作为当前流程的中间状态或输出数据。
            result = attempt.get("result") or {}
            # 准备 status，作为当前流程的中间状态或输出数据。
            status = (
                "error"
                if attempt["status"] == "error"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else ("passed" if result.get("decision") == "allow" else "matched")
            )
            # 准备 service，作为当前流程的中间状态或输出数据。
            service = {
                key: attempt.get(key)
                for key in ("provider_id", "binding_id", "provider_model_id", "account_pool_id", "latency_ms")
            }
            # 准备 service['status']，作为当前流程的中间状态或输出数据。
            service["status"] = status
            # 调用 append 完成当前阶段的外部交互或状态处理。
            item["services"].append(service)
            # 准备 item['latency_ms']，作为当前流程的中间状态或输出数据。
            item["latency_ms"] += attempt.get("latency_ms") or 0
            # 调用 _outcome 完成当前阶段的外部交互或状态处理。
            self._outcome(item, status)
        # 调用 any 获取 has_error，供后续业务分支继续处理。
        has_error = any(item["status"] == "error" for item in self.detectors.values())
        # 遍历 self.detectors.values()，逐项执行当前集合的处理逻辑。
        for item in self.detectors.values():
            # 根据 reason or item['status'] == 'pending' 选择对应业务分支。
            if reason or item["status"] == "pending":
                # 调用 update 完成当前阶段的外部交互或状态处理。
                item.update(
                    status="skipped",
                    reason=reason
                    or stop_reason
                    or ("blocked" if blocked else "previous_error" if has_error else "not_reached"),
                )
        # 准备 statuses，作为当前流程的中间状态或输出数据。
        statuses = {item["status"] for item in self.detectors.values()}
        # 调用 next 获取 status，供后续业务分支继续处理。
        status = next((value for value in ("error", "matched", "passed") if value in statuses), "skipped")
        # 根据 stop_reason and status != 'skipped' 选择对应业务分支。
        if stop_reason and status != "skipped":
            # 准备 status，作为当前流程的中间状态或输出数据。
            status = "error"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "version": 1,
            "status": status,
            "reason": reason or stop_reason or ((self.reason or "no_detectors") if status == "skipped" else None),
            "failure_disposition": ("rejected" if blocked else "allowed")
            if any(attempt["status"] == "error" for attempt in attempts or [])
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None,
            "content_size": self.content_size,
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "failure_modes": self.failure_modes,
            "detectors": list(self.detectors.values()),
        }


# 业务意图：只公开非负整数，不把异常 JSON 值转成文本。
def _integer(value: Any) -> int | None:
    """只公开非负整数，不把异常 JSON 值转成文本。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value if type(value) is int and 0 <= value <= 2**63 - 1 else None


# 业务意图：按字段、类型和枚举白名单公开执行摘要；历史缺失信息明确为未知。
def public_coverage(metadata: Any) -> dict[str, Any]:
    """按字段、类型和枚举白名单公开执行摘要；历史缺失信息明确为未知。"""
    # 准备 raw，作为当前流程的中间状态或输出数据。
    raw = metadata.get("coverage") if isinstance(metadata, dict) else None
    # 根据 not isinstance(raw, dict) or type(raw.get('version')) is not int or raw['version'… 选择对应业务分支。
    if not isinstance(raw, dict) or type(raw.get("version")) is not int or raw["version"] != 1:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"status": "unknown", "reason": None, "policy_id": None, "policy_version": None, "detectors": []}
    # 准备 clean，作为当前流程的中间状态或输出数据。
    clean: dict[str, Any] = {
        "status": raw.get("status") if raw.get("status") in STATUSES else "unknown",
        "reason": raw.get("reason") if raw.get("reason") in REASONS else None,
        "failure_disposition": raw.get("failure_disposition")
        if raw.get("status") == "error" and raw.get("failure_disposition") in ("allowed", "rejected")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None,
        "policy_id": _integer(raw.get("policy_id")),
        "policy_version": _integer(raw.get("policy_version")),
        "detectors": [],
    }
    # 调用 get 获取 size，供后续业务分支继续处理。
    size = raw.get("content_size")
    # 根据 isinstance(size, dict) 选择对应业务分支。
    if isinstance(size, dict):
        # 准备 clean['content_size']，作为当前流程的中间状态或输出数据。
        clean["content_size"] = {key: _integer(size.get(key)) for key in ("input_chars", "current_chars", "max_chars")}
    # 调用 get 获取 modes，供后续业务分支继续处理。
    modes = raw.get("failure_modes")
    # 准备 clean['failure_modes']，作为当前流程的中间状态或输出数据。
    clean["failure_modes"] = {
        source: modes.get(source)
        if isinstance(modes, dict) and modes.get(source) in ("allow", "continue", "block")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None
        for source in ("cloud", "local_llm")
    }
    # 调用 get 获取 detectors，供后续业务分支继续处理。
    detectors = raw.get("detectors")
    # 遍历 SOURCES，逐项执行当前集合的处理逻辑。
    for source in SOURCES:
        # 准备 item，作为当前流程的中间状态或输出数据。
        item = (
            next((value for value in detectors if isinstance(value, dict) and value.get("source") == source), None)
            if isinstance(detectors, list)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 根据 item is None 选择对应业务分支。
        if item is None:
            # 根据当前条件调整循环控制流。
            continue
        # 准备 entry，作为当前流程的中间状态或输出数据。
        entry: dict[str, Any] = {
            "source": source,
            "status": item.get("status") if item.get("status") in STATUSES else "unknown",
            "reason": item.get("reason") if item.get("reason") in REASONS else None,
            **{key: _integer(item.get(key)) for key in ("rules_checked", "rules_failed", "latency_ms")},
            "services": [],
        }
        # 根据 source == 'mask' 选择对应业务分支。
        if source == "mask":
            # 调用 _integer 获取 entry['replacements']，供后续业务分支继续处理。
            entry["replacements"] = _integer(item.get("replacements"))
        # 调用 get 获取 services，供后续业务分支继续处理。
        services = item.get("services")
        # 遍历 services if isinstance(services, list) else []，逐项执行当前集合的处理逻辑。
        for service in services if isinstance(services, list) else []:
            # 根据 isinstance(service, dict) 选择对应业务分支。
            if isinstance(service, dict):
                # 调用 append 完成当前阶段的外部交互或状态处理。
                entry["services"].append(
                    {
                        **{
                            key: _integer(service.get(key))
                            for key in (
                                "provider_id",
                                "binding_id",
                                "provider_model_id",
                                "account_pool_id",
                                "latency_ms",
                            )
                        },
                        "status": service.get("status") if service.get("status") in STATUSES else "unknown",
                    }
                )
        # 调用 append 完成当前阶段的外部交互或状态处理。
        clean["detectors"].append(entry)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return clean
