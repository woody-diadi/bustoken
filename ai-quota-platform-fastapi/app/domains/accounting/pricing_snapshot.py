"""Lossless local storage for frozen quotes; references never leave this JSON envelope."""

# These standard-library copies keep mutable database JSON separate from restored quotes.
from collections.abc import Mapping

# 装配 deepcopy 依赖，使 pricing_snapshot 使用标准接口完成其职责
from copy import deepcopy

# 装配 json 依赖，使 pricing_snapshot 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 pricing_snapshot 使用标准接口完成其职责
from typing import Any


# A small query projection preserves usage currency aggregation without decoding every quote in SQL.
_RULE_IDENTITY = (
    "id",
    "enterprise_id",
    "version_no",
    "checksum",
    "formula_version",
    "native_unit_kind",
    "native_unit_code",
    "pricing_mode",
)
# 保存 _FORMAT 的阶段状态，供 pricing_snapshot 后续判断与输出复用
_FORMAT = "frozen-pricing-1"
# 保存 _ADMISSION_FORMAT 的阶段状态，供 pricing_snapshot 后续判断与输出复用
_ADMISSION_FORMAT = "admission-pricing-1"


class _Materials:
    """Intern only the known rule, rate, catalog, usage and policy material groups."""

    # 定义函数 __init__，接收 self
    def __init__(self) -> None:
        # Indexes are local to one serialized request or self-contained attempt.
        self.values: list[Any] = []
        # 为 __init__ 固定 self.index 的成员与顺序，后续处理以此集合为边界
        self.index: dict[str, int] = {}

    # 定义函数 add，接收 self, value
    def add(self, value: Any) -> int:
        # Canonical JSON equality shares identical material without a hash-collision assumption.
        key = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        # 依据 key、self.index 区分处理路径，保证 add 只执行适用分支
        if key not in self.index:
            # 经 len 取得 self.index[key]，供 add 后续步骤使用
            self.index[key] = len(self.values)
            # 通过 self.values.append 维护 add 的阶段集合，使后续成员处理基于最新状态
            self.values.append(deepcopy(value))
        # 将 self.index、key 交还调用方，作为 add 的处理结果
        return self.index[key]


def _material(values: list[Any], reference: Any) -> Any:
    """Resolve an envelope-local reference and reject Python's negative/bool indexing."""
    # Malformed references fail before domain validation or any monetary operation.
    if type(reference) is not int or not 0 <= reference < len(values):
        # 终止 _material 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid frozen pricing material reference")
    # 将 deepcopy、values、reference 交还调用方，作为 _material 的处理结果
    return deepcopy(values[reference])


def _pack(value: Mapping[str, Any], materials: _Materials) -> dict[str, Any]:
    """Flatten the outbound and all lower quotes without discarding their evidence."""
    # Route identity remains explicit for query consumers; only per-tier profile IDs vary.
    route = deepcopy(dict(value["route"]))
    # 保存 outbound 的阶段状态，供 _pack 后续判断与输出复用
    outbound = route["service_tier"]
    # 为 _pack 固定 quotes 的成员与顺序，后续处理以此集合为边界
    quotes = {outbound: value, **dict(value["downgrade_quotes"])}
    # 用 len、quotes、value 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(quotes) != len(value["downgrade_quotes"]) + 1:
        # 终止 _pack 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("duplicate outbound pricing tier")
    # 为 _pack 固定 tiers 的成员与顺序，后续处理以此集合为边界
    tiers = {}
    # 逐轮处理 quotes.items，使 _pack 按声明的范围推进
    for tier, quote in quotes.items():
        # Flat quotes cannot hide another downgrade tree or silently change route identity.
        quote_route = dict(quote["route"])
        # 用 tier、any、quote_route、outbound、quote 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (
            tier != quote_route["service_tier"]
            or any(quote_route[key] != route[key] for key in route if key not in {"service_tier"})
            or (tier != outbound and quote["downgrade_quotes"])
        ):
            # 终止 _pack 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid flat pricing tier")
        # Whole schedules and supplier rules are shared, while independent tier rates remain distinct.
        rule = dict(quote["pricing_rule"])
        # 经 rule.pop 取得 rates，供 _pack 后续步骤使用
        rates = rule.pop("rate_lines")
        # 经 rule.pop 取得 catalog，供 _pack 后续步骤使用
        catalog = rule.pop("catalog_snapshot")
        # Interned groups are detached by _Materials.add; copy only the remaining estimate below.
        estimate = dict(quote["estimate"])
        # These estimate fields duplicate known material groups, but retain their own references.
        estimate["selected_rate_lines_ref"] = materials.add(estimate.pop("selected_rate_lines"))
        # 经 materials.add 取得 estimate['catalog_ref']，供 _pack 后续步骤使用
        estimate["catalog_ref"] = materials.add(estimate.pop("catalog_snapshot"))
        # 经 materials.add 取得 estimate['supplier_rule_ref']，供 _pack 后续步骤使用
        estimate["supplier_rule_ref"] = materials.add(estimate.pop("supplier_rule_snapshot"))
        # 经 materials.add 取得 estimate['billable_usage_ref']，供 _pack 后续步骤使用
        estimate["billable_usage_ref"] = materials.add(estimate.pop("billable_usage"))
        # 为 _pack 固定 tiers[tier] 的成员与顺序，后续处理以此集合为边界
        tiers[tier] = {
            "rule_ref": materials.add(rule),
            "rates_ref": materials.add(rates),
            "catalog_ref": materials.add(catalog),
            "estimate": deepcopy(estimate),
            "policy_ref": materials.add(quote["governance_policy"]),
        }
    # The projection is checked against restored material; it is never an alternate price source.
    return {
        "route": route,
        "pricing_rule": deepcopy({key: value["pricing_rule"][key] for key in _RULE_IDENTITY}),
        "tiers": tiers,
    }


def _expand(value: Mapping[str, Any], materials: list[Any]) -> dict[str, Any]:
    """Restore the complete expanded domain shape, with no references to shared mutable JSON."""
    # Require a real outbound quote rather than inventing prices from another tier.
    route = dict(value["route"])
    # 保存 outbound 的阶段状态，供 _expand 后续判断与输出复用
    outbound = route["service_tier"]
    # 经 dict 取得 tiers，供 _expand 后续步骤使用
    tiers = dict(value["tiers"])
    # 用 outbound、tiers 守住此处前置约束，不满足合法路径时立即拒绝继续
    if outbound not in tiers:
        # 终止 _expand 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("missing outbound pricing tier")
    # 为 _expand 固定 quotes 的成员与顺序，后续处理以此集合为边界
    quotes = {}
    # 逐轮处理 tiers.items，使 _expand 按声明的范围推进
    for tier, record in tiers.items():
        # Each material is copied so mutation of one restored quote cannot alter another quote.
        rule = _material(materials, record["rule_ref"])
        # 经 _material 取得 rule['rate_lines']，供 _expand 后续步骤使用
        rule["rate_lines"] = _material(materials, record["rates_ref"])
        # 经 _material 取得 rule['catalog_snapshot']，供 _expand 后续步骤使用
        rule["catalog_snapshot"] = _material(materials, record["catalog_ref"])
        # 经 deepcopy 取得 estimate，供 _expand 后续步骤使用
        estimate = deepcopy(dict(record["estimate"]))
        # 经 _material 取得 estimate['selected_rate_lines']，供 _expand 后续步骤使用
        estimate["selected_rate_lines"] = _material(materials, estimate.pop("selected_rate_lines_ref"))
        # 经 _material 取得 estimate['catalog_snapshot']，供 _expand 后续步骤使用
        estimate["catalog_snapshot"] = _material(materials, estimate.pop("catalog_ref"))
        # 经 _material 取得 estimate['supplier_rule_snapshot']，供 _expand 后续步骤使用
        estimate["supplier_rule_snapshot"] = _material(materials, estimate.pop("supplier_rule_ref"))
        # 经 _material 取得 estimate['billable_usage']，供 _expand 后续步骤使用
        estimate["billable_usage"] = _material(materials, estimate.pop("billable_usage_ref"))
        # 为 _expand 固定 quotes[tier] 的成员与顺序，后续处理以此集合为边界
        quotes[tier] = {
            "route": {**route, "service_tier": tier},
            "pricing_rule": rule,
            "estimate": estimate,
            "governance_policy": _material(materials, record["policy_ref"]),
            "downgrade_quotes": {},
        }
    # Reject a forged SQL/audit projection before returning the monetary evidence.
    result = quotes.pop(outbound)
    # 用 route、result、value、key、_RULE_IDENTITY 守住此处前置约束，不满足合法路径时立即拒绝继续
    if result["route"] != route or value["pricing_rule"] != {
        key: result["pricing_rule"][key] for key in _RULE_IDENTITY
    }:
        # 终止 _expand 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("frozen pricing projection mismatch")
    # 保存 result['downgrade_quotes'] 的阶段状态，供 _expand 后续判断与输出复用
    result["downgrade_quotes"] = quotes
    # 将 result 交还调用方，作为 _expand 的处理结果
    return result


def pack_pricing_snapshot(value: Mapping[str, Any]) -> dict[str, Any]:
    """Store one complete attempt, including every downgrade, in a self-contained envelope."""
    # An attempt never references the request row or a cross-request material table.
    materials = _Materials()
    # 经 _pack 取得 quote，供 pack_pricing_snapshot 后续步骤使用
    quote = _pack(value, materials)
    # 将 _FORMAT、quote、materials.values 交还调用方，作为 pack_pricing_snapshot 的处理结果
    return {"format": _FORMAT, **quote, "materials": materials.values}


def expand_pricing_snapshot(value: Mapping[str, Any]) -> dict[str, Any]:
    """Decode only the current persisted format; expanded domain JSON is not a stored format."""
    # Unpublished older layouts are intentionally not accepted or silently converted.
    if value.get("format") != _FORMAT or not isinstance(value.get("materials"), list):
        # 终止 expand_pricing_snapshot 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid frozen pricing snapshot format")
    # 将 _expand、value 交还调用方，作为 expand_pricing_snapshot 的处理结果
    return _expand(value, value["materials"])


def pack_admission_routes(routes: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Share material across all candidates, preserving route policy and blocked envelopes."""
    # The caller persists this entire object and its checksum in one admission transaction.
    materials = _Materials()
    # 为 pack_admission_routes 固定 packed 的成员与顺序，后续处理以此集合为边界
    packed = {}
    # 逐轮处理 routes.items，使 pack_admission_routes 按声明的范围推进
    for key, envelope in routes.items():
        # Preserve field order while letting _pack detach pricing without a redundant full copy.
        route = {
            field: _pack(value, materials) if field == "pricing" else deepcopy(value)
            for field, value in envelope.items()
        }
        # 保存 packed[key] 的阶段状态，供 pack_admission_routes 后续判断与输出复用
        packed[key] = route
    # 将 _ADMISSION_FORMAT、materials.values、packed 交还调用方，作为 pack_admission_routes 的处理结果
    return {"format": _ADMISSION_FORMAT, "materials": materials.values, "routes": packed}


def expand_admission_route(value: Mapping[str, Any], route_key: str) -> dict[str, Any]:
    """Restore one selected candidate after the caller has checked the complete admission checksum."""
    # Old route maps and dangling local references fail closed; no online price lookup is possible.
    if value.get("format") != _ADMISSION_FORMAT or not isinstance(value.get("materials"), list):
        # 终止 expand_admission_route 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid admission pricing snapshot format")
    # 经 deepcopy 取得 route，供 expand_admission_route 后续步骤使用
    route = deepcopy(dict(value["routes"][route_key]))
    # 依据 route 区分处理路径，保证 expand_admission_route 只执行适用分支
    if "pricing" in route:
        # 经 _expand 取得 route['pricing']，供 expand_admission_route 后续步骤使用
        route["pricing"] = _expand(route["pricing"], value["materials"])
    # 将 route 交还调用方，作为 expand_admission_route 的处理结果
    return route


def pricing_snapshot_price_source(value: Mapping[str, Any]) -> str | None:
    """Read optional audit metadata without expanding calendars or treating diagnostics as quotes."""
    # Failed attempts may carry diagnostics without a monetary envelope; absence is not a billing fallback.
    if value.get("format") != _FORMAT or not isinstance(value.get("materials"), list):
        # 将 此分支约定的值 交还调用方，作为 pricing_snapshot_price_source 的处理结果
        return None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Only the selected catalog material is needed for presentation; monetary readers still fully validate.
        tier = value["route"]["service_tier"]
        # 经 _material 取得 catalog，供 pricing_snapshot_price_source 后续步骤使用
        catalog = _material(value["materials"], value["tiers"][tier]["catalog_ref"])
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (KeyError, TypeError, ValueError):
        # 将 此分支约定的值 交还调用方，作为 pricing_snapshot_price_source 的处理结果
        return None
    # Preserve the prior optional source label contract without leaking arbitrary non-string material.
    source = catalog.get("tier_price_source") if isinstance(catalog, dict) else None
    # 将 source、isinstance、str 交还调用方，作为 pricing_snapshot_price_source 的处理结果
    return source if isinstance(source, str) else None
