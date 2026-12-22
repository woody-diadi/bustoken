#!/usr/bin/env python3
"""Offline prompt-cache A/B probe. Only an internally created loopback URL is used.

Run: .venv/bin/python tools/cache_ab_probe.py --output /tmp/cache-ab.json
No real-provider mode is provided: paid validation is a separate operator action.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 cache_ab_probe 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 cache_ab_probe 使用标准接口完成其职责
import asyncio

# 装配 defaultdict 依赖，使 cache_ab_probe 使用标准接口完成其职责
from collections import defaultdict

# 装配 UTC, datetime, timedelta 依赖，使 cache_ab_probe 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 cache_ab_probe 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 cache_ab_probe 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 cache_ab_probe 使用标准接口完成其职责
from pathlib import Path

# 装配 random 依赖，使 cache_ab_probe 使用标准接口完成其职责
import random

# 装配 statistics 依赖，使 cache_ab_probe 使用标准接口完成其职责
import statistics

# 装配 sys 依赖，使 cache_ab_probe 使用标准接口完成其职责
import sys

# 装配 perf_counter 依赖，使 cache_ab_probe 使用标准接口完成其职责
from time import perf_counter

# 装配 SimpleNamespace 依赖，使 cache_ab_probe 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 TYPE_CHECKING, Any, cast 依赖，使 cache_ab_probe 使用标准接口完成其职责
from typing import TYPE_CHECKING, Any, cast


# 依据 TYPE_CHECKING 区分处理路径，保证 cache_ab_probe 只执行适用分支
if TYPE_CHECKING:

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    # 复用共享边界 app.domains.runtime，避免在本模块复制其规则
    from app.domains.runtime import CredentialResolver


# 调用 sys.path.insert 完成 cache_ab_probe 此阶段的边界操作
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 复用共享边界 app.domains.accounting.cache_observation，避免在本模块复制其规则
from app.domains.accounting.cache_observation import cache_observation

# 复用共享边界 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import StreamUsageAccumulator, extract_usage, normalize_usage

# 复用共享边界 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import UpstreamDispatchCommand

# 复用共享边界 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpUpstream, protocol_endpoint

# 复用共享边界 app.domains.supply.account_health_policy，避免在本模块复制其规则
from app.domains.supply.account_health_policy import runtime_policy

# 复用共享边界 test.support.prompt_cache_upstream，避免在本模块复制其规则
from test.support.prompt_cache_upstream import PromptCacheProvider, loopback_provider


# 为 cache_ab_probe 固定 PROTOCOLS 的成员与顺序，后续处理以此集合为边界
PROTOCOLS = ("openai_chat", "openai_responses", "anthropic_messages")
# 为 cache_ab_probe 固定 SCENARIOS 的成员与顺序，后续处理以此集合为边界
SCENARIOS = ("stable", "same_domain_keys", "independent_domains", "prewarmed_domains", "rewrite", "truncated", "missing_cache", "missing_usage", "disconnect")


# 定义函数 payload，接收 protocol, prefix, stream, mode
def payload(protocol, prefix, *, stream=False, mode="normal"):
    # 为 payload 固定 body 的成员与顺序，后续处理以此集合为边界
    body = {"model": "cache-model", "stream": stream, "metadata": {"probe_mode": mode}}
    # 依据 protocol 区分处理路径，保证 payload 只执行适用分支
    if protocol == "openai_responses":
        # 通过 body.update 维护 payload 的阶段集合，使后续成员处理基于最新状态
        body.update(input=prefix, instructions=prefix, prompt_cache_key=prefix, prompt_cache_retention="in_memory")
    # 依据 protocol 区分处理路径，保证 payload 只执行适用分支
    elif protocol == "anthropic_messages":
        # 通过 body.update 维护 payload 的阶段集合，使后续成员处理基于最新状态
        body.update(system=[{"type": "text", "text": prefix, "cache_control": {"type": "ephemeral", "ttl": "5m"}}],
                    messages=[{"role": "user", "content": "question"}], max_tokens=8)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 通过 body.update 维护 payload 的阶段集合，使后续成员处理基于最新状态
        body.update(messages=[{"role": "user", "content": prefix}], prompt_cache_key=prefix, prompt_cache_retention="in_memory")
    # 将 body 交还调用方，作为 payload 的处理结果
    return body


# 定义函数 command，接收 protocol, body, account
def command(protocol, body, account=1):
    # 将 UpstreamDispatchCommand、account、protocol、body、datetim… 交还调用方，作为 command 的处理结果
    return UpstreamDispatchCommand(
        enterprise_id=7, request_id="offline-probe", attempt_no=1, provider_id=2,
        provider_scope_key="enterprise:7", provider_account_id=account, account_scope_key="enterprise:7",
        provider_model_id=8, served_collection_id=10, valuation_model_id=10,
        protocol=protocol, outbound_body=body,
        upstream_idempotency_key="offline-probe", deadline=datetime.now(UTC) + timedelta(minutes=5))


class ProbeAdapter(ProductionHttpUpstream):
    """Only binding lookup is substituted; production HTTP/body/usage handling is real."""
    # 定义函数 __init__，接收 self, origin, client, enterprise_config
    def __init__(self, origin, client, *, enterprise_config=None):
        # _load_binding is replaced below, so this offline adapter never uses
        # the production database or credential resolver dependencies.
        super().__init__(
            cast("async_sessionmaker[AsyncSession]", None),
            cast("CredentialResolver", None),
            client=client,
        )
        # 保存 self.origin 的阶段状态，供 __init__ 后续判断与输出复用
        self.origin = origin
        # This offline probe substitutes the enterprise row as well as binding
        # rows. Resolve its explicit configuration with the production parser;
        # an absent configuration retains the production unconfigured behavior.
        self.enterprise_config = enterprise_config

    # 定义异步函数 _load_binding，接收 self, dispatch
    async def _load_binding(self, dispatch):
        # 将 SimpleNamespace、runtime_policy、self.enterprise_config… 交还调用方，作为 _load_binding 的处理结果
        return (
            SimpleNamespace(id=2, api_base_url=self.origin, builtin_provider_code=None,
                            request_timeout_ms=10000, adapter_config={}),
            SimpleNamespace(id=dispatch.provider_account_id, enterprise_id=dispatch.enterprise_id,
                            base_url=None, availability_mode=None, quota_source_id=None),
            SimpleNamespace(model_name="cache-model"),
            SimpleNamespace(headers={"authorization": f"Bearer account-{dispatch.provider_account_id}"}, query={}),
            runtime_policy(self.enterprise_config),
        )


# 定义异步函数 observe，接收 client, adapter, origin, protocol, body, arm, account
async def observe(client, adapter, origin, protocol, body, *, arm, account):
    # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
    started = perf_counter()
    # 保存 first_byte_ms 的阶段状态，供 observe 后续判断与输出复用
    first_byte_ms = None
    # 保存 ttft_ms 的阶段状态，供 observe 后续判断与输出复用
    ttft_ms = None
    # 依据 arm 区分处理路径，保证 observe 只执行适用分支
    if arm == "A":
        # 把资源使用限定在 client.stream('POST', protocol_endpoint(origin, p… 内，退出时交还上下文管理器收尾
        async with client.stream("POST", protocol_endpoint(origin, protocol), json=body,
                                 headers={"authorization": f"Bearer account-{account}"}) as response:
            # 调用 response.raise_for_status 完成 observe 此阶段的边界操作
            response.raise_for_status()
            # 为 observe 固定 chunks 的成员与顺序，后续处理以此集合为边界
            chunks = []
            # 保存 accumulator 的阶段状态，供 observe 后续判断与输出复用
            accumulator = StreamUsageAccumulator(protocol) if body["stream"] else None
            # 逐轮处理 response.aiter_bytes，使 observe 按声明的范围推进
            async for chunk in response.aiter_bytes():
                # 依据 chunk、first_byte_ms 区分处理路径，保证 observe 只执行适用分支
                if chunk and first_byte_ms is None:
                    # 保存 first_byte_ms 的阶段状态，供 observe 后续判断与输出复用
                    first_byte_ms = (perf_counter() - started) * 1000
                # 通过 chunks.append 维护 observe 的阶段集合，使后续成员处理基于最新状态
                chunks.append(chunk)
                # 依据 accumulator 区分处理路径，保证 observe 只执行适用分支
                if accumulator is not None:
                    # 调用 accumulator.feed 完成 observe 此阶段的边界操作
                    accumulator.feed(chunk)
        # 经 Constant.join 取得 content，供 observe 后续步骤使用
        content = b"".join(chunks)
        # 依据 body 区分处理路径，保证 observe 只执行适用分支
        if body["stream"]:
            # 经 cast 取得 accumulator，供 observe 后续步骤使用
            accumulator = cast(StreamUsageAccumulator, accumulator)
            # 经 accumulator.finish 取得 normalized，供 observe 后续步骤使用
            normalized = accumulator.finish()
            # 依据 accumulator.first_content_at 区分处理路径，保证 observe 只执行适用分支
            if accumulator.first_content_at is not None:
                # 保存 ttft_ms 的阶段状态，供 observe 后续判断与输出复用
                ttft_ms = max(0, accumulator.first_content_at - started) * 1000
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 恢复 decoded 的结构化输入，后续逻辑只处理解析后的数据形状
            decoded = json.loads(content)
            # 经 extract_usage 取得 usage，供 observe 后续步骤使用
            usage = extract_usage(decoded, protocol)
            # 保存 normalized 的阶段状态，供 observe 后续判断与输出复用
            normalized = normalize_usage(usage) if usage is not None else None
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 经 command 取得 dispatch，供 observe 后续步骤使用
        dispatch = command(protocol, body, account)
        # 依据 body 区分处理路径，保证 observe 只执行适用分支
        if body["stream"]:
            # 异步调用完成后保留 stream，供 observe 后续步骤使用
            stream = await adapter.open_stream(dispatch)
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 逐轮处理 stream.iter_bytes，使 observe 按声明的范围推进
                async for chunk in stream.iter_bytes():
                    # 依据 chunk、first_byte_ms 区分处理路径，保证 observe 只执行适用分支
                    if chunk and first_byte_ms is None:
                        # 保存 first_byte_ms 的阶段状态，供 observe 后续判断与输出复用
                        first_byte_ms = (perf_counter() - started) * 1000
                # 经 stream.evidence 取得 evidence，供 observe 后续步骤使用
                evidence = stream.evidence()
                # 保存 normalized 的阶段状态，供 observe 后续判断与输出复用
                normalized = evidence.normalization
                # 保存 ttft_ms 的阶段状态，供 observe 后续判断与输出复用
                ttft_ms = evidence.ttft_ms
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 完成 stream.aclose 的资源收尾，避免 observe 结束后继续占用该资源
                await stream.aclose()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 保存 normalized 的阶段状态，供 observe 后续判断与输出复用
            normalized = (await adapter.dispatch(dispatch)).normalization
            # Full-response adapter does not expose a first-byte timestamp.
    # 经 cache_observation 取得 observation，供 observe 后续步骤使用
    observation = cache_observation(normalized.raw_usage.to_json() if normalized else None,
                                    quality="exact" if normalized else None)
    # 将 observation、first_byte_ms、ttft_ms、normalized、normaliz… 交还调用方，作为 observe 的处理结果
    return {**observation, "latency_ms": (perf_counter() - started) * 1000,
            "first_byte_ms": first_byte_ms, "ttft_ms": ttft_ms,
            "cache_write_tokens": normalized.raw_usage.raw_cache_creation_tokens if normalized else None,
            "output_tokens": normalized.raw_usage.raw_output_tokens if normalized else None}


# 定义函数 summarize，接收 rows
def summarize(rows):
    # 按此处筛选与映射规则准备 known，限定后续处理的数据范围
    known = [row for row in rows if row["status"] == "known"]
    # 经 sum 取得 total，供 summarize 后续步骤使用
    total = sum(row["total_input_tokens"] for row in known)
    # 经 sum 取得 read，供 summarize 后续步骤使用
    read = sum(row["cache_read_tokens"] for row in known)
    # Deliberately synthetic input-only tariff, not QUOTA-EQ or procurement cost.
    writes = sum(row.get("cache_write_tokens") or 0 for row in known)
    # 保存 cost 的阶段状态，供 summarize 后续判断与输出复用
    cost = (Decimal(total - read - writes) * Decimal("2") + Decimal(read) * Decimal("0.2") + Decimal(writes) * Decimal("2.5")) / Decimal(1000000)
    # 将 total、read、writes、len、rows 交还调用方，作为 summarize 的处理结果
    return {"requests": len(rows), "known": len(known), "unknown": len(rows) - len(known),
            "coverage": len(known) / len(rows) if rows else None,
            "token_hit": read / total if total else None,
            "request_hit": sum(row["cache_read_tokens"] > 0 for row in known) / len(known) if known else None,
            "input_tokens": total, "cache_read_tokens": read, "cache_write_tokens": writes,
            "domain_switches": sum(row.get("domain_switched", False) for row in rows),
            "domain_switch_rate": sum(row.get("domain_switched", False) for row in rows) / len(rows) if rows else None,
            "synthetic_known_input_cost_usd": str(cost) if known else None,
            "ttft_p50_ms": statistics.median(row["ttft_ms"] for row in rows if row.get("ttft_ms") is not None) if any(row.get("ttft_ms") is not None for row in rows) else None,
            "ttft_known": sum(row.get("ttft_ms") is not None for row in rows),
            "latency_p50_ms": statistics.median(row["latency_ms"] for row in rows) if rows else None}


def paired_cluster_interval(rows, *, left="A", right="B", seed=19, samples=500):
    """Paired session bootstrap; never resample individual correlated turns."""
    # 经 defaultdict 取得 grouped，供 paired_cluster_interval 后续步骤使用
    grouped: defaultdict[str, defaultdict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    # 逐轮处理 rows，使 paired_cluster_interval 按声明的范围推进
    for row in rows:
        # 通过 grouped[索引][索引].append 维护 paired_cluster_interval 的阶段集合，使后续成员处理基于最新状态
        grouped[row["session"]][row["arm"]].append(row)
    # 按此处筛选与映射规则准备 pairs，限定后续处理的数据范围
    pairs = [value for value in grouped.values() if value.get(left) and value.get(right)]
    # 根据 len、pairs 识别可提前完成的路径，避免继续执行后续步骤
    if len(pairs) < 2:
        # 将 len、pairs 交还调用方，作为 paired_cluster_interval 的处理结果
        return {"sessions": len(pairs), "token_delta_ci95": None, "reason": "insufficient_sessions"}
    # 经 random.Random 取得 rng，供 paired_cluster_interval 后续步骤使用
    rng = random.Random(seed)
    # 为 paired_cluster_interval 固定 (deltas, request_deltas) 的成员与顺序，后续处理以此集合为边界
    deltas, request_deltas = [], []
    # 逐轮处理 range、samples，使 paired_cluster_interval 按声明的范围推进
    for _ in range(samples):
        # 经 rng.choices 取得 draw，供 paired_cluster_interval 后续步骤使用
        draw = rng.choices(pairs, k=len(pairs))
        # 经 summarize 取得 a，供 paired_cluster_interval 后续步骤使用
        a = summarize([row for pair in draw for row in pair[left]])
        # 经 summarize 取得 b，供 paired_cluster_interval 后续步骤使用
        b = summarize([row for pair in draw for row in pair[right]])
        # 依据 a、b 区分处理路径，保证 paired_cluster_interval 只执行适用分支
        if a["token_hit"] is not None and b["token_hit"] is not None:
            # 通过 deltas.append 维护 paired_cluster_interval 的阶段集合，使后续成员处理基于最新状态
            deltas.append(b["token_hit"] - a["token_hit"])
        # 依据 a、b 区分处理路径，保证 paired_cluster_interval 只执行适用分支
        if a["request_hit"] is not None and b["request_hit"] is not None:
            # 通过 request_deltas.append 维护 paired_cluster_interval 的阶段集合，使后续成员处理基于最新状态
            request_deltas.append(b["request_hit"] - a["request_hit"])
    # 调用 deltas.sort 完成 paired_cluster_interval 此阶段的边界操作
    deltas.sort()
    # 调用 request_deltas.sort 完成 paired_cluster_interval 此阶段的边界操作
    request_deltas.sort()
    # 将 len、pairs、deltas、request_deltas、right 交还调用方，作为 paired_cluster_interval 的处理结果
    return {"sessions": len(pairs), "token_delta_ci95": [deltas[int(.025 * (len(deltas)-1))], deltas[int(.975 * (len(deltas)-1))]] if deltas else None,
            "request_delta_ci95": [request_deltas[int(.025 * (len(request_deltas)-1))], request_deltas[int(.975 * (len(request_deltas)-1))]] if request_deltas else None,
            "definition": f"{right} minus {left}, paired session bootstrap; synthetic population"}


# 定义异步函数 run_probe，接收 sessions, repeats, seed
async def run_probe(*, sessions=4, repeats=4, seed=19):
    # 经 random.Random 取得 rng，供 run_probe 后续步骤使用
    rng = random.Random(seed)
    # 为 run_probe 固定 rows 的成员与顺序，后续处理以此集合为边界
    rows = []
    # 经 PromptCacheProvider 取得 provider，供 run_probe 后续步骤使用
    provider = PromptCacheProvider(domains={"account-1": "domain-1", "account-2": "domain-2", "account-3": "domain-1"})
    # 把资源使用限定在 loopback_provider(provider) 内，退出时交还上下文管理器收尾
    with loopback_provider(provider) as origin:
        # 把资源使用限定在 httpx.AsyncClient(trust_env=False) 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(trust_env=False) as client:
            # 经 ProbeAdapter 取得 adapter，供 run_probe 后续步骤使用
            adapter = ProbeAdapter(origin, client)
            # 逐轮处理 PROTOCOLS，使 run_probe 按声明的范围推进
            for protocol in PROTOCOLS:
                # 逐轮处理 此处限定的输入，使 run_probe 按声明的范围推进
                for stream in (False, True):
                    # 逐轮处理 SCENARIOS，使 run_probe 按声明的范围推进
                    for scenario in SCENARIOS:
                        # 依据 scenario、stream 区分处理路径，保证 run_probe 只执行适用分支
                        if scenario == "disconnect" and not stream:
                            # 跳过本轮剩余步骤，继续处理下一个循环成员
                            continue
                        # 逐轮处理 range、sessions，使 run_probe 按声明的范围推进
                        for session in range(sessions):
                            # 依据 scenario 区分处理路径，保证 run_probe 只执行适用分支
                            if scenario == "prewarmed_domains":
                                # 逐轮处理 此处限定的输入，使 run_probe 按声明的范围推进
                                for arm in ("A", "B", "C"):
                                    # 保存 prefix 的阶段状态，供 run_probe 后续判断与输出复用
                                    prefix = f"{seed}/{protocol}/{stream}/{scenario}/{session}/{arm}"
                                    # 逐轮处理 arm，使 run_probe 按声明的范围推进
                                    for account in ((1, 2) if arm == "C" else (1,)):
                                        # 等待 observe 完成 run_probe 此阶段的边界操作
                                        await observe(client, adapter, origin, protocol, payload(protocol, prefix, stream=stream), arm=arm, account=account)
                            # 逐轮处理 range、repeats，使 run_probe 按声明的范围推进
                            for turn in range(repeats):
                                # 为 run_probe 固定 arms 的成员与顺序，后续处理以此集合为边界
                                arms = ["A", "B", "C"]
                                # 调用 rng.shuffle 完成 run_probe 此阶段的边界操作
                                rng.shuffle(arms)
                                # 逐轮处理 arms，使 run_probe 按声明的范围推进
                                for arm in arms:
                                    # Isolated but symmetric prefixes prevent A warming B/C.
                                    prefix = f"{seed}/{protocol}/{stream}/{scenario}/{session}/{arm}"
                                    # 依据 scenario、arm 区分处理路径，保证 run_probe 只执行适用分支
                                    if scenario in {"rewrite", "truncated"} and arm != "A":
                                        # 推进 prefix 的累计状态，让后续判定包含本轮处理结果
                                        prefix += f"/turn-{turn}"
                                    # 保存 mode 的阶段状态，供 run_probe 后续判断与输出复用
                                    mode = scenario if scenario in {"missing_cache", "missing_usage", "disconnect"} else "normal"
                                    # 保存 account 的阶段状态，供 run_probe 后续判断与输出复用
                                    account = 1
                                    # 依据 arm、turn 区分处理路径，保证 run_probe 只执行适用分支
                                    if arm == "C" and turn % 2:
                                        # 保存 account 的阶段状态，供 run_probe 后续判断与输出复用
                                        account = 3 if scenario == "same_domain_keys" else 2 if scenario in {"independent_domains", "prewarmed_domains"} else 1
                                    # 异步调用完成后保留 result，供 run_probe 后续步骤使用
                                    result = await observe(client, adapter, origin, protocol, payload(protocol, prefix, stream=stream, mode=mode), arm=arm, account=account)
                                    # 通过 rows.append 维护 run_probe 的阶段集合，使后续成员处理基于最新状态
                                    rows.append({"protocol": protocol, "stream": stream, "scenario": scenario,
                                                 "session": session, "turn": turn, "arm": arm,
                                                 "domain_switched": arm == "C" and scenario in {"independent_domains", "prewarmed_domains"} and turn > 0,
                                                 "phase": "cold" if turn == 0 and scenario != "prewarmed_domains" else "warm", "domain": "domain-2" if account == 2 else "domain-1", **result})
    # 经 defaultdict 取得 grouped，供 run_probe 后续步骤使用
    grouped = defaultdict(list)
    # 逐轮处理 rows，使 run_probe 按声明的范围推进
    for row in rows:
        # 通过 grouped[索引].append 维护 run_probe 的阶段集合，使后续成员处理基于最新状态
        grouped[(row["protocol"], row["stream"], row["scenario"], row["phase"])].append(row)
    # 按此处筛选与映射规则准备 summaries，限定后续处理的数据范围
    summaries = [{"protocol": key[0], "stream": key[1], "scenario": key[2], "phase": key[3],
                  "arms": {arm: summarize([row for row in group if row["arm"] == arm]) for arm in ("A", "B", "C")},
                  "B_minus_A": paired_cluster_interval(group, seed=seed),
                  "C_minus_B": paired_cluster_interval(group, left="B", right="C", seed=seed)} for key, group in grouped.items()]
    # 为 run_probe 固定 checks 的成员与顺序，后续处理以此集合为边界
    checks = []
    # 逐轮处理 summaries，使 run_probe 按声明的范围推进
    for summary in summaries:
        # 保存 arms 的阶段状态，供 run_probe 后续判断与输出复用
        arms = summary["arms"]
        # 保存 scenario 的阶段状态，供 run_probe 后续判断与输出复用
        scenario = summary["scenario"]
        # 依据 scenario 区分处理路径，保证 run_probe 只执行适用分支
        if scenario in {"stable", "same_domain_keys", "prewarmed_domains"}:
            # 保存 expected 的阶段状态，供 run_probe 后续判断与输出复用
            expected = 0 if summary["phase"] == "cold" else .75
            # 通过 checks.append 维护 run_probe 的阶段集合，使后续成员处理基于最新状态
            checks.append(all(arms[arm]["token_hit"] == expected for arm in arms))
        # 依据 scenario、summary 区分处理路径，保证 run_probe 只执行适用分支
        if scenario == "independent_domains" and summary["phase"] == "warm":
            # 通过 checks.append 维护 run_probe 的阶段集合，使后续成员处理基于最新状态
            checks.append(arms["C"]["token_hit"] < arms["B"]["token_hit"])
        # 依据 scenario 区分处理路径，保证 run_probe 只执行适用分支
        if scenario in {"missing_cache", "missing_usage", "disconnect"}:
            # 通过 checks.append 维护 run_probe 的阶段集合，使后续成员处理基于最新状态
            checks.append(all(arms[arm]["token_hit"] is None and arms[arm]["unknown"] == arms[arm]["requests"] for arm in arms))
    # 将 seed、sessions、repeats、summaries、rows 交还调用方，作为 run_probe 的处理结果
    return {"acceptance": {"passed": all(checks), "checks": len(checks)}, "schema_version": 1, "mode": "offline_loopback", "upstream_calls": len(provider.seen), "seed": seed,
            "phase_definition": "cold = first session request; warm = later requests (may encounter a new cold domain). prewarmed_domains warms every domain before measured requests; warmup calls excluded from metrics.", "sessions": sessions, "repeats": repeats,
            "coverage": "production HTTP adapter, body/header construction, native usage/SSE parsing and cache observation; DB admission/scheduler/auth/ledger are NOT exercised",
            "limitations": ["Synthetic cache domain and token model; no supplier performance claim", "C route assignment is controlled experiment, not production scheduler", "rewrite/truncation are controlled body mutations, not content-safety engine execution", "Latency/TTFT are local wall time only; TTFT is first parsed text/tool delta, never first byte or nonstream completion", "Synthetic USD per million: uncached input 2, cache read .2, cache write 2.5; excludes output/subscription; not procurement cost", "No paid model requests or business database access"],
            "summaries": summaries, "observations": rows}


# 定义函数 main，封装此处处理步骤
def main():
    # 经 argparse.ArgumentParser 取得 parser，供 main 后续步骤使用
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--output", type=Path, required=True)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--sessions", type=int, default=4)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--repeats", type=int, default=4)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--seed", type=int, default=19)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 依据 args.sessions、args.repeats 区分处理路径，保证 main 只执行适用分支
    if not 2 <= args.sessions <= 100 or not 2 <= args.repeats <= 100:
        # 记录 main 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("sessions/repeats must be between 2 and 100")
    # 经 asyncio.run 取得 result，供 main 后续步骤使用
    result = asyncio.run(run_probe(sessions=args.sessions, repeats=args.repeats, seed=args.seed))
    # 调用 args.output.parent.mkdir 完成 main 此阶段的边界操作
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # 通过 args.output.write_text 交付 main 的输出，使调用方或后续步骤取得结果
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
    print(json.dumps({"output": str(args.output), "observations": len(result["observations"]), "paid_requests": 0, "acceptance": result["acceptance"]}))
    # 用 result 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not result["acceptance"]["passed"]:
        # 终止 main 此条失败路径，将异常交给调用方决定后续处理
        raise SystemExit(1)


# 依据 __name__ 区分处理路径，保证 cache_ab_probe 只执行适用分支
if __name__ == "__main__":
    # 调用 main 完成 cache_ab_probe 此阶段的边界操作
    main()
