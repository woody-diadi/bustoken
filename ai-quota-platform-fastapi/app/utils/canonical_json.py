"""Canonical payload encoding shared by costing and governance idempotency."""

# 模块说明：实现 canonical_json 的职责、边界和可观察行为。

# 装配 Mapping 依赖，使 canonical_json 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 hashlib 依赖，使 canonical_json 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 canonical_json 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 canonical_json 使用标准接口完成其职责
from typing import Any


# 业务意图：Preserve the existing sorted, compact UTF-8/default=str payload contract.
def canonical_json(value: Any) -> str:
    """Preserve the existing sorted, compact UTF-8/default=str payload contract."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


# 业务意图：Hash canonical UTF-8 bytes without changing stored idempotency digests.
def payload_digest(value: Mapping[str, Any]) -> str:
    """Hash canonical UTF-8 bytes without changing stored idempotency digests."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
