"""Validated enterprise archive policy values shared by APIs and workers.

归档策略：热/温/冷保留天数与冷数据导出路径的校验入口。
"""

# 模块说明：实现 policy 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 policy 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 dataclass 依赖，使 policy 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 Any 依赖，使 policy 使用标准接口完成其职责
from typing import Any


# 准备 ARCHIVE_SETTING_DEFAULTS，作为当前流程的中间状态或输出数据。
ARCHIVE_SETTING_DEFAULTS: dict[str, Any] = {
    "archive_enabled": True,
    "usage_log_retention_days": 30,
    "usage_log_warm_retention_days": 180,
    "audit_log_hot_retention_days": 90,
    "audit_log_warm_retention_days": 365,
    "cold_data_export_path": "",
}


# 业务意图：把字符串开关规范成 bool，兼容 1/true/yes/on。
def _enabled(value: Any) -> bool:
    """把字符串开关规范成 bool，兼容 1/true/yes/on。"""

    # 根据 isinstance(value, str) 选择对应业务分支。
    if isinstance(value, str):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.strip().lower() in {"1", "true", "yes", "on"}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return bool(value)


# 业务意图：读取保留天数，非法值转成带字段名的 ValueError。
def _days(values: Mapping[str, Any], key: str) -> int:
    """读取保留天数，非法值转成带字段名的 ValueError。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return int(values.get(key, ARCHIVE_SETTING_DEFAULTS[key]))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{key}_invalid") from None


# 业务意图：Normalized hot/warm/cold boundaries for one enterprise.
@dataclass(frozen=True)
class ArchivePolicy:
    """Normalized hot/warm/cold boundaries for one enterprise.

    热层保留在线表，温层进压缩归档，冷层落到校验过的文件。
    """

    # 准备 enabled，作为当前流程的中间状态或输出数据。
    enabled: bool
    # 准备 usage_hot_days，作为当前流程的中间状态或输出数据。
    usage_hot_days: int
    # 准备 usage_warm_days，作为当前流程的中间状态或输出数据。
    usage_warm_days: int
    # 准备 audit_hot_days，作为当前流程的中间状态或输出数据。
    audit_hot_days: int
    # 准备 audit_warm_days，作为当前流程的中间状态或输出数据。
    audit_warm_days: int
    # 准备 cold_export_path，作为当前流程的中间状态或输出数据。
    cold_export_path: str

    # 业务意图：从企业 config 解析策略；缺省温层天数必须严格大于热层。
    @classmethod
    def from_config(cls, config: Mapping[str, Any] | None) -> ArchivePolicy:
        """从企业 config 解析策略；缺省温层天数必须严格大于热层。

        Args:
            config: 企业配置字典，缺省用 ARCHIVE_SETTING_DEFAULTS。

        Returns:
            规范化后的 ArchivePolicy。
        """

        # 准备 values，作为当前流程的中间状态或输出数据。
        values = config or {}
        # 调用 _days 获取 usage_hot_days，供后续业务分支继续处理。
        usage_hot_days = _days(values, "usage_log_retention_days")
        # 准备 usage_warm_days，作为当前流程的中间状态或输出数据。
        usage_warm_days = (
            # 未显式配置温层时，至少比热层多 1 天，保证层级顺序。
            _days(values, "usage_log_warm_retention_days")
            if "usage_log_warm_retention_days" in values
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else max(
                int(ARCHIVE_SETTING_DEFAULTS["usage_log_warm_retention_days"]),
                usage_hot_days + 1,
            )
        )
        # 调用 _days 获取 audit_hot_days，供后续业务分支继续处理。
        audit_hot_days = _days(values, "audit_log_hot_retention_days")
        # 准备 audit_warm_days，作为当前流程的中间状态或输出数据。
        audit_warm_days = (
            _days(values, "audit_log_warm_retention_days")
            if "audit_log_warm_retention_days" in values
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else max(
                int(ARCHIVE_SETTING_DEFAULTS["audit_log_warm_retention_days"]),
                audit_hot_days + 1,
            )
        )
        # 准备 cold_path，作为当前流程的中间状态或输出数据。
        cold_path = values.get("cold_data_export_path", ARCHIVE_SETTING_DEFAULTS["cold_data_export_path"])
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            enabled=_enabled(
                values.get(
                    "archive_enabled",
                    ARCHIVE_SETTING_DEFAULTS["archive_enabled"],
                )
            ),
            usage_hot_days=usage_hot_days,
            usage_warm_days=usage_warm_days,
            audit_hot_days=audit_hot_days,
            audit_warm_days=audit_warm_days,
            cold_export_path=str(cold_path or "").strip(),
        )

    # 业务意图：校验热层 7-1095 天，且热层 < 温层 <= 3650 天。
    def validate(self) -> None:
        """校验热层 7-1095 天，且热层 < 温层 <= 3650 天。

        Raises:
            ValueError: 阈值或冷路径不合法。
        """

        # 根据 not 7 <= self.usage_hot_days <= 1095 选择对应业务分支。
        if not 7 <= self.usage_hot_days <= 1095:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("usage_hot_retention_invalid")
        # 根据 not self.usage_hot_days < self.usage_warm_days <= 3650 选择对应业务分支。
        if not self.usage_hot_days < self.usage_warm_days <= 3650:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("usage_storage_tier_order_invalid")
        # 根据 not 7 <= self.audit_hot_days <= 1095 选择对应业务分支。
        if not 7 <= self.audit_hot_days <= 1095:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("audit_hot_retention_invalid")
        # 根据 not self.audit_hot_days < self.audit_warm_days <= 3650 选择对应业务分支。
        if not self.audit_hot_days < self.audit_warm_days <= 3650:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("audit_storage_tier_order_invalid")
        # 根据 len(self.cold_export_path) > 1024 选择对应业务分支。
        if len(self.cold_export_path) > 1024:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("cold_data_export_path_invalid")
