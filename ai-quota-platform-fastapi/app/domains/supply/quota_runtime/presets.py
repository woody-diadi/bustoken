"""官方额度来源预设.

与公共 HTTP 查询运行时共用同一套字段结构，提供 OpenCode Go 用量和 DeepSeek 余额配置。
"""

# 模块说明：实现 presets 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 deepcopy 依赖，使 presets 使用标准接口完成其职责
from copy import deepcopy

# 装配 MappingProxyType 依赖，使 presets 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Any 依赖，使 presets 使用标准接口完成其职责
from typing import Any


# 准备 _PRESETS，作为当前流程的中间状态或输出数据。
_PRESETS: dict[str, dict[str, Any]] = {
    "opencode_go_usage": {
        "label": "OpenCode Go official usage",
        "resource_mode": "quota_windows",
        "acquisition_mode": "active_http",
        "request": {
            "method": "GET",
            "url": "https://opencode.ai/zen/go/v1/usage",
            "auth_scheme": "bearer_api_key",
            "headers": {"Accept": "application/json"},
        },
        # Go 不再使用专用插件，企业副本通过通用映射读取上游原值。
        "mapping": {
            f"{window}.{field}": {"path": f"$.usage.{key}.{source_field}"}
            for window, key in (("five_hour", "rolling"), ("weekly", "weekly"), ("monthly", "monthly"))
            for field, source_field in (("percent", "percent"), ("status", "status"), ("reset_at", "resetsAt"))
        },
        "poll_policy": {
            "poll_enabled": True,
            "interval_seconds": 1200,
            "freshness_grace_seconds": 300,
            "failure_retry_min_seconds": 900,
            "failure_retry_max_seconds": 7200,
            "jitter_ratio": "0",
        },
    },
    # 内置预设：code -> 完整来源配置（request/mapping/poll_policy）
    "deepseek_balance": {
        "label": "DeepSeek balance",
        "resource_mode": "prepaid_balance",
        "acquisition_mode": "active_http",
        "request": {
            "method": "GET",
            "url": "https://api.deepseek.com/user/balance",
            "auth_scheme": "bearer_api_key",
            "headers": {"Accept": "application/json"},
        },
        "mapping": {
            "balance:CNY.available": {"path": "$.is_available"},
            "balance:CNY.remaining_value": {"path": "$.balance_infos[?(@.currency=='CNY')].total_balance"},
            "balance:CNY.unit": {"path": "$.balance_infos[?(@.currency=='CNY')].currency"},
            "balance:CNY.granted_value": {"path": "$.balance_infos[?(@.currency=='CNY')].granted_balance"},
            "balance:CNY.topped_up_value": {"path": "$.balance_infos[?(@.currency=='CNY')].topped_up_balance"},
            "balance:USD.available": {"path": "$.is_available"},
            "balance:USD.remaining_value": {"path": "$.balance_infos[?(@.currency=='USD')].total_balance"},
            "balance:USD.unit": {"path": "$.balance_infos[?(@.currency=='USD')].currency"},
            "balance:USD.granted_value": {"path": "$.balance_infos[?(@.currency=='USD')].granted_balance"},
            "balance:USD.topped_up_value": {"path": "$.balance_infos[?(@.currency=='USD')].topped_up_balance"},
        },
        "poll_policy": {
            "poll_enabled": True,
            "interval_seconds": 21600,
            "freshness_grace_seconds": 900,
            "failure_retry_min_seconds": 60,
            "failure_retry_max_seconds": 3600,
            "jitter_ratio": "0.1",
        },
    },
}


# 调用 MappingProxyType 获取 QUOTA_SOURCE_PRESETS，供后续业务分支继续处理。
QUOTA_SOURCE_PRESETS = MappingProxyType(_PRESETS)

# 对外只读视图，防止运行期篡改内置预设


def quota_source_preset(code: str) -> dict[str, Any]:
    """按编码返回预设的深拷贝配置.

    Args:
        code: 预设编码，如 ``deepseek_balance``。

    Returns:
        可安全修改的配置字典副本。

    Raises:
        KeyError: 编码不存在。
    """
    # 调用 get 获取 value，供后续业务分支继续处理。
    value = QUOTA_SOURCE_PRESETS.get(code)
    # 未登记 code 不返回空配置，直接让调用方感知预设不存在，避免后续出现半配置来源。
    if value is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise KeyError(code)
    # 深拷贝保证调用方修改 request/mapping/poll_policy 不会污染进程级内置预设。
    return deepcopy(value)


# 业务意图：返回管理端列表展示用的精简预设摘要.
def public_quota_source_presets() -> list[dict[str, Any]]:
    """返回管理端列表展示用的精简预设摘要.

    Args:
        无。

    Returns:
        含 code/label/模式/默认轮询策略的字典列表。
    """
    # 遍历所有只读预设，复制轮询策略并通过 _request_preview 过滤敏感请求字段。
    return [
        {
            "code": code,
            "label": value["label"],
            "resource_mode": value["resource_mode"],
            "acquisition_mode": value["acquisition_mode"],
            "request_preview": _request_preview(value.get("request")),
            "default_poll_policy": deepcopy(value["poll_policy"]),
            # 模板只读公开完整定义；可执行配置必须通过企业新增接口复制并保存。
            "readonly": True,
            "scope": "template",
            "request": deepcopy(value.get("request")),
            "mapping": deepcopy(value["mapping"]),
            "poll_policy": deepcopy(value["poll_policy"]),
        }
        for code, value in QUOTA_SOURCE_PRESETS.items()
    ]


# 业务意图：返回不含凭据的预设请求元数据，供管理端生成示例。
def _request_preview(request: dict[str, Any] | None) -> dict[str, Any] | None:
    """返回不含凭据的预设请求元数据，供管理端生成示例。"""
    # 根据 isinstance、request、dict 识别可提前完成的路径，避免继续执行后续步骤
    if not isinstance(request, dict):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 调用 get 获取 raw_headers，供后续业务分支继续处理。
    raw_headers = request.get("headers")
    # headers 不是字典时按空映射处理，只展示安全的 Accept/Content-Type。
    headers = raw_headers if isinstance(raw_headers, dict) else {}
    # 逐项筛选公开 Header；Authorization 等潜在凭证字段不会进入管理端预览。
    safe_headers = {
        str(name): str(value) for name, value in headers.items() if str(name).lower() in {"accept", "content-type"}
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "method": str(request.get("method") or "GET"),
        "url": str(request.get("url") or ""),
        "auth_scheme": str(request.get("auth_scheme") or "none"),
        "headers": safe_headers,
    }


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["QUOTA_SOURCE_PRESETS", "public_quota_source_presets", "quota_source_preset"]
