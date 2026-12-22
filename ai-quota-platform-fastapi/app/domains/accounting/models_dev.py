"""Manual models.dev discovery and exact conversion; never used during admission."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 models_dev 使用标准接口完成其职责
import asyncio

# 装配 dataclass 依赖，使 models_dev 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 models_dev 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Context, Decimal, DecimalException, InvalidOperation, localcontext 依赖，使 models_dev 使用标准接口完成其职责
from decimal import Context, Decimal, DecimalException, InvalidOperation, localcontext

# 装配 hashlib 依赖，使 models_dev 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 models_dev 使用标准接口完成其职责
import json

# 装配 time 依赖，使 models_dev 使用标准接口完成其职责
import time

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 复用共享边界 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import PriceInput

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError


# 保存 SOURCE_URL 的阶段状态，供 models_dev 后续判断与输出复用
SOURCE_URL = "https://models.dev/api.json"
# 为 models_dev 固定 DIMENSIONS 的成员与顺序，后续处理以此集合为边界
DIMENSIONS = {
    "input": "input_tokens",
    "output": "output_tokens",
    "cache_read": "cache_read_tokens",
    "cache_write": "cache_creation_tokens",
    "reasoning": "reasoning_tokens",
}


def unique_object(pairs):
    """Duplicate upstream fields are ambiguous prices, never last-write-wins."""
    # 为 unique_object 固定 result 的成员与顺序，后续处理以此集合为边界
    result = {}
    # 逐轮处理 pairs，使 unique_object 按声明的范围推进
    for key, value in pairs:
        # 用 key、result 守住此处前置约束，不满足合法路径时立即拒绝继续
        if key in result:
            # 终止 unique_object 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("duplicate catalog key")
        # 保存 result[key] 的阶段状态，供 unique_object 后续判断与输出复用
        result[key] = value
    # 将 result 交还调用方，作为 unique_object 的处理结果
    return result


def validate_catalog(data):
    """Validate traversed containers before replacing a usable snapshot."""
    # 用 isinstance、data、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(data, dict):
        # 终止 validate_catalog 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid provider catalog")
    # 逐轮处理 data.values，使 validate_catalog 按声明的范围推进
    for provider in data.values():
        # 用 isinstance、provider、dict、provider.get 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not isinstance(provider, dict) or not isinstance(provider.get("models", {}), dict):
            # 终止 validate_catalog 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid provider models")
        # 逐轮处理 provider.get(…).values、provider.get，使 validate_catalog 按声明的范围推进
        for model in provider.get("models", {}).values():
            # 用 isinstance、model、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not isinstance(model, dict):
                # 终止 validate_catalog 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("invalid model")
            # 保存 experimental 的阶段状态，供 validate_catalog 后续判断与输出复用
            experimental = model.get("experimental") or {}
            # 用 isinstance、experimental、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not isinstance(experimental, dict):
                # 终止 validate_catalog 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("invalid experimental modes")
            # 保存 modes 的阶段状态，供 validate_catalog 后续判断与输出复用
            modes = experimental.get("modes") or {}
            # 用 isinstance、modes、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not isinstance(modes, dict):
                # 终止 validate_catalog 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("invalid modes")
            # 保存 fast 的阶段状态，供 validate_catalog 后续判断与输出复用
            fast = modes.get("fast") or {}
            # 用 isinstance、fast、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not isinstance(fast, dict):
                # 终止 validate_catalog 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("invalid fast mode")
            # 逐轮处理 此处限定的输入，使 validate_catalog 按声明的范围推进
            for name in ("body", "options", "provider"):
                # 用 fast.get、name、isinstance、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
                if fast.get(name) is not None and not isinstance(fast[name], dict):
                    # 终止 validate_catalog 此条失败路径，将异常交给调用方决定后续处理
                    raise ValueError("invalid fast metadata")
            # 经 BoolOp.get 取得 provider_body，供 validate_catalog 后续步骤使用
            provider_body = (fast.get("provider") or {}).get("body")
            # 用 provider_body、isinstance、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
            if provider_body is not None and not isinstance(provider_body, dict):
                # 终止 validate_catalog 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("invalid fast provider body")


# 定义 Snapshot，集中描述该类型的数据与行为
@dataclass(frozen=True)
class Snapshot:
    # 固定 id 的字段类型边界，供构造与后续校验保持一致
    id: str
    # 固定 fetched_at 的字段类型边界，供构造与后续校验保持一致
    fetched_at: str
    # 固定 data 的字段类型边界，供构造与后续校验保持一致
    data: dict


class ModelsDevCache:
    """Bounded process cache; a single in-flight fetch coalesces cold/refresh callers."""

    # 定义函数 __init__，接收 self, ttl, timeout, max_bytes
    def __init__(self, *, ttl=3600, timeout=20, max_bytes=32 * 1024 * 1024):
        # 为 __init__ 固定 (self.ttl, self.timeout, self.max_bytes) 的成员与顺序，后续处理以此集合为边界
        self.ttl, self.timeout, self.max_bytes = ttl, timeout, max_bytes
        # 保存 self.snapshot 的阶段状态，供 __init__ 后续判断与输出复用
        self.snapshot = None
        # 保存 self.expires 的阶段状态，供 __init__ 后续判断与输出复用
        self.expires = 0.0
        # 保存 self.inflight 的阶段状态，供 __init__ 后续判断与输出复用
        self.inflight = None

    # 定义异步函数 _download，接收 self
    async def _download(self):
        # No caller-controlled URL, redirects or headers cross this boundary.
        async with (
            httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client,
            client.stream("GET", SOURCE_URL) as response,
        ):
            # 调用 response.raise_for_status 完成 _download 此阶段的边界操作
            response.raise_for_status()
            # 经 bytearray 取得 result，供 _download 后续步骤使用
            result = bytearray()
            # 限制解压后的大小；先校验再追加，压缩或超大分块不能扩大缓存缓冲区。
            async for chunk in response.aiter_bytes(chunk_size=64 * 1024):
                # 用 self.max_bytes、len、result、chunk 守住此处前置约束，不满足合法路径时立即拒绝继续
                if len(result) + len(chunk) > self.max_bytes:
                    # 终止 _download 此条失败路径，将异常交给调用方决定后续处理
                    raise ValueError("catalog exceeds size limit")
                # 通过 result.extend 维护 _download 的阶段集合，使后续成员处理基于最新状态
                result.extend(chunk)
            # 将 bytes、result 交还调用方，作为 _download 的处理结果
            return bytes(result)

    # 定义异步函数 _fetch，接收 self
    async def _fetch(self):
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 异步调用完成后保留 raw，供 _fetch 后续步骤使用
            raw = await asyncio.wait_for(self._download(), timeout=self.timeout)
            # 恢复 data 的结构化输入，后续逻辑只处理解析后的数据形状
            data = json.loads(
                raw,
                parse_float=Decimal,
                parse_int=Decimal,
                object_pairs_hook=unique_object,
                parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
            )
            # 调用 validate_catalog 完成 _fetch 此阶段的边界操作
            validate_catalog(data)
            # 经 Snapshot 取得 snapshot，供 _fetch 后续步骤使用
            snapshot = Snapshot(hashlib.sha256(raw).hexdigest(), datetime.now(UTC).isoformat(), data)
            # 为 _fetch 固定 (self.snapshot, self.expires) 的成员与顺序，后续处理以此集合为边界
            self.snapshot, self.expires = snapshot, time.monotonic() + self.ttl
            # 将 snapshot 交还调用方，作为 _fetch 的处理结果
            return snapshot
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (TimeoutError, httpx.HTTPError, ValueError, DecimalException, RecursionError) as exc:
            # 终止 _fetch 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("models_dev_fetch_failed", status_code=503) from exc
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 保存 self.inflight 的阶段状态，供 _fetch 后续判断与输出复用
            self.inflight = None

    # 定义异步函数 get，接收 self, refresh, snapshot_id
    async def get(self, *, refresh=False, snapshot_id=None):
        # 依据 snapshot_id 区分处理路径，保证 get 只执行适用分支
        if snapshot_id:
            # A cold sibling worker may serve the next browser request. Fetch once,
            # then require the exact digest; never silently substitute newer data.
            if self.snapshot is None:
                # 等待 self.get 完成 get 此阶段的边界操作
                await self.get()
            # 用 self.snapshot、self.snapshot.id、snapshot_id 守住此处前置约束，不满足合法路径时立即拒绝继续
            if self.snapshot is None or self.snapshot.id != snapshot_id:
                # 终止 get 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("models_dev_snapshot_stale", status_code=409)
            # 将 self.snapshot 交还调用方，作为 get 的处理结果
            return self.snapshot
        # 根据 self.snapshot、refresh、self.expires、time.monotonic 识别可提前完成的路径，避免继续执行后续步骤
        if not refresh and self.snapshot and time.monotonic() < self.expires:
            # 将 self.snapshot 交还调用方，作为 get 的处理结果
            return self.snapshot
        # 依据 self.inflight 区分处理路径，保证 get 只执行适用分支
        if self.inflight is None:
            # 经 asyncio.create_task 取得 self.inflight，供 get 后续步骤使用
            self.inflight = asyncio.create_task(self._fetch())
        # 将 asyncio.shield、self.inflight 交还调用方，作为 get 的处理结果
        return await asyncio.shield(self.inflight)


# 经 ModelsDevCache 取得 cache，供 models_dev 后续步骤使用
cache = ModelsDevCache()


def converted_row(provider_id, model_id, model, tier, cost):
    """Selected models may be free; absent model identities never become prices."""
    # 为 converted_row 固定 (blockers, prices) 的成员与顺序，后续处理以此集合为边界
    blockers, prices = [], {}
    # 依据 isinstance、cost、dict 区分处理路径，保证 converted_row 只执行适用分支
    if not isinstance(cost, dict):
        # 为 converted_row 固定 cost 的成员与顺序，后续处理以此集合为边界
        cost = {}
    # 依据 any、key、cost 区分处理路径，保证 converted_row 只执行适用分支
    if any(key in cost for key in ("tiers", "context_over_200k")):
        # 通过 blockers.append 维护 converted_row 的阶段集合，使后续成员处理基于最新状态
        blockers.append("需要处理阶梯价：请查看来源明细并手工配置")
    # 逐轮处理 DIMENSIONS.items，使 converted_row 按声明的范围推进
    for source, dimension in DIMENSIONS.items():
        # 依据 source、cost 区分处理路径，保证 converted_row 只执行适用分支
        if source not in cost:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 保存 value 的阶段状态，供 converted_row 后续判断与输出复用
            value = "0" if cost[source] is None else cost[source]
            # 用 isinstance、value、bool、str、int 守住此处前置约束，不满足合法路径时立即拒绝继续
            if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
                # 终止 converted_row 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("not an exact number")
            # 为 decimal 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
            decimal = Decimal(value)
            # 用 decimal、decimal.is_finite、Decimal 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not decimal.is_finite() or decimal < 0 or decimal >= Decimal("1000000000000"):
                # 终止 converted_row 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("invalid price")
            # 固定数据库精度上下文，其他任务调整 Decimal 环境不能使合法报价被舍入或误拒。
            with localcontext(Context(prec=24)):
                # 为 quantized 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
                quantized = decimal.quantize(Decimal("0.000000000001"))
            # 用 decimal、quantized 守住此处前置约束，不满足合法路径时立即拒绝继续
            if decimal != quantized:
                # 终止 converted_row 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("precision exceeds DECIMAL(24,12)")
            # 保存 decimal 的阶段状态，供 converted_row 后续判断与输出复用
            decimal = quantized if quantized else Decimal(0)
            # 保存 text 的阶段状态，供 converted_row 后续判断与输出复用
            text = format(decimal, "f").rstrip("0").rstrip(".") if "." in format(decimal, "f") else format(decimal, "f")
            # 生成 prices[dimension] 的传输或持久化表示，保持边界上的数据形状明确
            prices[dimension] = PriceInput(price=text or "0", unit_size="1000000").model_dump()
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (ValueError, InvalidOperation, ValidationError):
            # 通过 blockers.append 维护 converted_row 的阶段集合，使后续成员处理基于最新状态
            blockers.append(f"cost.{source}: 非法价格或超出精度范围")
    # 保存 unsupported 的阶段状态，供 converted_row 后续判断与输出复用
    unsupported = set(cost) - set(DIMENSIONS) - {"tiers", "context_over_200k"}
    # 依据 unsupported 区分处理路径，保证 converted_row 只执行适用分支
    if unsupported:
        # 通过 blockers.append 维护 converted_row 的阶段集合，使后续成员处理基于最新状态
        blockers.append("未支持的价格维度/单位: " + ", ".join(sorted(unsupported)))
    # 将 provider_id、model_id、tier、prices、blockers 交还调用方，作为 converted_row 的处理结果
    return {
        "provider_id": provider_id,
        "model_id": model_id,
        "name": str(model.get("name", model_id)),
        "service_tier": tier,
        "currency": "USD",
        "prices": prices,
        "blockers": blockers,
        "source_cost": json.loads(json.dumps(cost, default=str)),
    }


# 定义函数 provider_rows，接收 snapshot, provider_id
def provider_rows(snapshot, provider_id):
    # 用 provider_id、snapshot.data 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not provider_id or provider_id not in snapshot.data:
        # 终止 provider_rows 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("models_dev_provider_required", status_code=400)
    # 经 snapshot.data[索引].get 取得 models，供 provider_rows 后续步骤使用
    models = snapshot.data[provider_id].get("models", {})
    # 逐轮处理 models.items，使 provider_rows 按声明的范围推进
    for model_id, model in models.items():
        # 依据 isinstance、model、dict 区分处理路径，保证 provider_rows 只执行适用分支
        if not isinstance(model, dict):
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 向调用方逐项交付 converted_row(provider_id, model_id, model, 'default', model.get('cost'))
        yield converted_row(provider_id, model_id, model, "default", model.get("cost"))
        # 保存 experimental 的阶段状态，供 provider_rows 后续判断与输出复用
        experimental = model.get("experimental") or {}
        # 保存 fast 的阶段状态，供 provider_rows 后续判断与输出复用
        fast = (experimental.get("modes") or {}).get("fast") or {}
        # Explicit outbound metadata is required; a name suffix conveys no tier semantics.
        declared_tiers = [
            value
            for value in (
                fast.get("service_tier"),
                (fast.get("body") or {}).get("service_tier"),
                (fast.get("options") or {}).get("service_tier"),
                ((fast.get("provider") or {}).get("body") or {}).get("service_tier"),
            )
            if value is not None
        ]
        # 依据 declared_tiers、fast 区分处理路径，保证 provider_rows 只执行适用分支
        if "priority" in declared_tiers and "cost" in fast:
            # 经 converted_row 取得 row，供 provider_rows 后续步骤使用
            row = converted_row(provider_id, model_id, model, "priority", fast["cost"])
            # 兼容字段只能一致确认 Priority；冲突时保留报价供核对，但禁止导入。
            if any(value != "priority" for value in declared_tiers):
                # 通过 row[索引].append 维护 provider_rows 的阶段集合，使后续成员处理基于最新状态
                row["blockers"].append("Fast 来源服务档位声明冲突，不能确认出站 priority")
            # 向调用方逐项交付 row
            yield row


# 定义函数 page_models，接收 snapshot, provider_id, q, page, page_size, tier, price…
def page_models(snapshot, provider_id, *, q="", page=1, page_size=50, tier=None, price_status=None):
    # 用 page、page_size 守住此处前置约束，不满足合法路径时立即拒绝继续
    if page < 1 or not 1 <= page_size <= 100:
        # 终止 page_models 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("models_dev_page_invalid", status_code=400)
    # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
    rows = [
        row
        for row in provider_rows(snapshot, provider_id)
        if (not q or q.casefold() in (row["model_id"] + " " + row["name"]).casefold())
        and (not tier or row["service_tier"] == tier)
        and (not price_status or ("blocked" if row["blockers"] else "ready") == price_status)
    ]
    # 调用 rows.sort 完成 page_models 此阶段的边界操作
    rows.sort(key=lambda row: (row["model_id"], row["service_tier"]))
    # 将 snapshot.id、snapshot.fetched_at、page、page_size、len 交还调用方，作为 page_models 的处理结果
    return {
        "snapshot_id": snapshot.id,
        "fetched_at": snapshot.fetched_at,
        "total": len(rows),
        "page": page,
        "page_size": page_size,
        "items": rows[(page - 1) * page_size : page * page_size],
    }
