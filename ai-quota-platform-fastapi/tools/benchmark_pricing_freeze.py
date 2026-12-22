"""Compare complete candidate freezing on a random disposable MySQL schema.

Run: python tools/benchmark_pricing_freeze.py --iterations 30 --output /tmp/freeze.json
No configured business database is selected; no upstream calls are made.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
import asyncio

# 装配 hashlib 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
from pathlib import Path

# 装配 platform 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
import platform

# 装配 statistics 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
import statistics

# 装配 subprocess 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
import sys

# 装配 time 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
import time

# 装配 tracemalloc 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
import tracemalloc

# 装配 Any 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
from typing import Any


# 调用 sys.path.insert 完成 benchmark_pricing_freeze 此阶段的边界操作
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 装配 UTC, datetime, timedelta 依赖，使 benchmark_pricing_freeze 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import NormalizedQuantitySnapshot

# 复用共享边界 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing, GatewayAttemptPricingService

# 复用共享边界 app.domains.accounting.pricing_materials，避免在本模块复制其规则
from app.domains.accounting.pricing_materials import RequestPricingMaterials

# 复用共享边界 app.domains.accounting.pricing_resolver，避免在本模块复制其规则
from app.domains.accounting.pricing_resolver import PricingRuleResolutionContext

# 复用共享边界 app.domains.accounting.pricing_service，避免在本模块复制其规则
from app.domains.accounting.pricing_service import calculated_rule_checksum

# Compare the only supported persisted format with its lossless expanded domain values.
from app.domains.accounting.pricing_snapshot import expand_admission_route, pack_admission_routes

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用共享边界 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用共享边界 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用共享边界 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema

# 复用共享边界 test.support.payg，避免在本模块复制其规则
from test.support.payg import publish_fixture_payg


def percentile(values: list[float], q: float) -> float:
    """Return the bounded nearest sample rank for these local timing observations."""
    # Retain the original benchmark's rank convention so reports use the same summary definition.
    return sorted(values)[min(len(values) - 1, int(len(values) * q))]


async def benchmark(schema: str, iterations: int) -> dict[str, Any]:
    """Compare identical frozen values using only a guarded disposable test schema."""
    # This engine points at the random schema created by the test support boundary below.
    engine = _account_engine(schema)
    # 经 async_sessionmaker 取得 sessions，供 benchmark 后续步骤使用
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 保存 at 的阶段状态，供 benchmark 后续判断与输出复用
    at = datetime.now(UTC) + timedelta(hours=1)
    # 为 benchmark 固定 counter 的成员与顺序，后续处理以此集合为边界
    counter = [0]

    def count(conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool) -> None:
        """Count actual reads inside the measured interval without recording SQL or values."""
        # Gate acquisition and test setup remain outside each sample's counter interval.
        if statement.lstrip().upper().startswith("SELECT"):
            # 推进 counter[0] 的累计状态，让后续判定包含本轮处理结果
            counter[0] += 1

    # 调用 event.listen 完成 benchmark 此阶段的边界操作
    event.listen(engine.sync_engine, "before_cursor_execute", count)
    # 保存 source_root 的阶段状态，供 benchmark 后续判断与输出复用
    source_root = Path(__file__).resolve().parents[1]
    # 为 benchmark 固定 provenance 的成员与顺序，后续处理以此集合为边界
    provenance = {
        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source_root, text=True).strip(),
        "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "source_sha256": {
            name: hashlib.sha256((source_root / "app/domains/accounting" / name).read_bytes()).hexdigest()
            for name in (
                "gateway_pricing.py",
                "pricing_materials.py",
                "model_prices.py",
                "pricing_resolver.py",
                "pricing_contracts.py",
                "payg_schedule.py",
                "pricing_calendar.py",
                "pricing_snapshot.py",
            )
        },
    }
    # 为 benchmark 固定 records 的成员与顺序，后续处理以此集合为边界
    records = []
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 异步调用完成后保留 rule，供 benchmark 后续步骤使用
            rule = await publish_fixture_payg(db)
            # Existing release-schema rows supply all tenant/provider/collection foreign keys.
            account = await db.get(ProviderAccount, 3101)
            # 为 benchmark 固定 ids 的成员与顺序，后续处理以此集合为边界
            ids = [account.id]
            # 逐轮处理 range，使 benchmark 按声明的范围推进
            for i in range(15):
                # 经 clone 取得 child，供 benchmark 后续步骤使用
                child = clone(account, account_label=f"freeze-bench-{i}")
                # 通过 db.add 维护 benchmark 的阶段集合，使后续成员处理基于最新状态
                db.add(child)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 通过 ids.append 维护 benchmark 的阶段集合，使后续成员处理基于最新状态
                ids.append(child.id)
            # 异步调用完成后保留 mysql_version，供 benchmark 后续步骤使用
            mysql_version = await db.scalar(text("SELECT VERSION()"))
        # 逐轮处理 此处限定的输入，使 benchmark 按声明的范围推进
        for shape in ("empty", "calendar"):
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:

                # 复用共享边界 app.domains.accounting.pricing_models，避免在本模块复制其规则
                from app.domains.accounting.pricing_models import QuotaEqPricingRuleVersion

                # 异步调用完成后保留 rule，供 benchmark 后续步骤使用
                rule = await db.get(QuotaEqPricingRuleVersion, 20601)
                # 为 benchmark 固定 factors 的成员与顺序，后续处理以此集合为边界
                factors = {"input_tokens": "1.2", "output_tokens": "1.1"}
                # 保存 rule.payg_schedule 的阶段状态，供 benchmark 后续判断与输出复用
                rule.payg_schedule = (
                    {}
                    if shape == "empty"
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else {
                        "timezone": "UTC",
                        "models": [
                            {
                                "collection_id": 10001,
                                "service_tier": "default",
                                "default_multipliers": factors,
                                "weekly": [
                                    {
                                        "label": f"weekday-{day}",
                                        "weekdays": [day],
                                        "start": "08:00",
                                        "end": "09:00",
                                        "multipliers": factors,
                                    }
                                    for day in range(1, 8)
                                ],
                                "exceptions": [
                                    {
                                        "label": f"date-{day}",
                                        "date": f"2030-01-{day:02}",
                                        "all_day": True,
                                        "multipliers": factors,
                                    }
                                    for day in range(1, 25)
                                ],
                            }
                        ],
                    }
                )
                # 经 calculated_rule_checksum 取得 rule.checksum，供 benchmark 后续步骤使用
                rule.checksum = calculated_rule_checksum(rule)
            # 逐轮处理 此处限定的输入，使 benchmark 按声明的范围推进
            for size in (1, 4, 16):
                # 逐轮处理 此处限定的输入，使 benchmark 按声明的范围推进
                for tier in ("default", "priority", "ultrafast"):
                    # 保存 expected 的阶段状态，供 benchmark 后续判断与输出复用
                    expected = None

                    async def one(
                        mode: str, *, memory: bool = False, size: int = size, tier: str = tier
                    ) -> dict[str, Any]:
                        """Freeze every candidate, then separately verify selected and complete recovery."""
                        # Compare across both query strategies, not only within repetitions of one strategy.
                        nonlocal expected
                        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                        async with sessions.begin() as db:
                            # 按此处筛选与映射规则准备 contexts，限定后续处理的数据范围
                            contexts = [
                                PricingRuleResolutionContext(1, 1001, account_id, at) for account_id in ids[:size]
                            ]

                            # Match the production publication gate, but exclude gate/query/transaction
                            # setup from the measured freeze span; full admission is a separate metric.
                            from app.domains.accounting.pricing_lock import lock_pricing_configuration

                            # 等待 lock_pricing_configuration 完成 one 此阶段的边界操作
                            await lock_pricing_configuration(db, 1)
                            # 保存 start_queries 的阶段状态，供 one 后续判断与输出复用
                            start_queries = counter[0]
                            # 依据 memory 区分处理路径，保证 one 只执行适用分支
                            if memory:
                                # 调用 tracemalloc.start 完成 one 此阶段的边界操作
                                tracemalloc.start()
                            # 为 one 固定 (started, cpu) 的成员与顺序，后续处理以此集合为边界
                            started, cpu = time.perf_counter_ns(), time.process_time_ns()
                            # 保存 service 的阶段状态，供 one 后续判断与输出复用
                            service = (
                                GatewayAttemptPricingService(db, materials=RequestPricingMaterials(db, 1, at))
                                if mode.startswith("request_")
                                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                                else None
                            )
                            # 依据 service 区分处理路径，保证 one 只执行适用分支
                            if service:
                                # 等待 service.preload 完成 one 此阶段的边界操作
                                await service.preload(contexts)
                            # 为 one 固定 payloads 的成员与顺序，后续处理以此集合为边界
                            payloads = []
                            # 逐轮处理 contexts，使 one 按声明的范围推进
                            for context in contexts:
                                # 异步调用完成后保留 pricing，供 one 后续步骤使用
                                pricing = await (service or GatewayAttemptPricingService(db)).prepare(
                                    enterprise_id=1,
                                    provider_id=1001,
                                    provider_account_id=context.provider_account_id,
                                    provider_model_id=11001,
                                    collection_id=10001,
                                    service_tier=tier,
                                    estimated_quantities=NormalizedQuantitySnapshot(1000, 100),
                                    governance_mode="payg",
                                    governance_exemption_reason=None,
                                    governance_exemption_approved_by_user_id=None,
                                    governance_exemption_approved_at=None,
                                    at=at,
                                )
                                # 通过 payloads.append 维护 one 的阶段集合，使后续成员处理基于最新状态
                                payloads.append(pricing.to_json())
                            # Measure the production request envelope, sharing materials across candidates.
                            expanded_routes = {
                                str(index): {"pricing": payload} for index, payload in enumerate(payloads)
                            }
                            # 经 pack_admission_routes 取得 compact_routes，供 one 后续步骤使用
                            compact_routes = pack_admission_routes(expanded_routes)
                            # 经 json.dumps(…).encode 取得 encoded，供 one 后续步骤使用
                            encoded = json.dumps(compact_routes, sort_keys=True, separators=(",", ":")).encode()
                            # 为 one 固定 (elapsed, cpu_elapsed) 的成员与顺序，后续处理以此集合为边界
                            elapsed, cpu_elapsed = time.perf_counter_ns() - started, time.process_time_ns() - cpu
                            # 保存 peak 的阶段状态，供 one 后续判断与输出复用
                            peak = tracemalloc.get_traced_memory()[1] if memory else None
                            # 依据 memory 区分处理路径，保证 one 只执行适用分支
                            if memory:
                                # 完成 tracemalloc.stop 的资源收尾，避免 one 结束后继续占用该资源
                                tracemalloc.stop()
                            # Expanded bytes are a representation comparator from the same quotes, not a prior HEAD runtime.
                            expanded = json.dumps(expanded_routes, sort_keys=True, separators=(",", ":")).encode()
                            # 依据 expected 区分处理路径，保证 one 只执行适用分支
                            if expected is None:
                                # 保存 expected 的阶段状态，供 one 后续判断与输出复用
                                expected = expanded
                            # 核对 expanded、expected 满足 one 的预期契约
                            assert expanded == expected, "candidate or downgrade domain values changed"
                            # Recovery includes real JSON parsing and domain validation, outside the freeze timing span.
                            restore_started = time.perf_counter_ns()
                            # 恢复 restored_routes 的结构化输入，后续逻辑只处理解析后的数据形状
                            restored_routes = json.loads(encoded)
                            # 经 FrozenAttemptPricing.from_json 取得 restored，供 one 后续步骤使用
                            restored = FrozenAttemptPricing.from_json(
                                expand_admission_route(restored_routes, "0")["pricing"]
                            )
                            # 保存 restore_ms 的阶段状态，供 one 后续判断与输出复用
                            restore_ms = (time.perf_counter_ns() - restore_started) / 1e6
                            # 核对 restored.to_json、payloads 满足 one 的预期契约
                            assert restored.to_json() == payloads[0], (
                                "selected-candidate recovery changed frozen values"
                            )
                            # Validate all retry candidates and their self-contained attempt envelopes in the memory sample.
                            if memory:
                                # 逐轮处理 enumerate、payloads，使 one 按声明的范围推进
                                for index, payload in enumerate(payloads):
                                    # 保存 recovered 的阶段状态，供 one 后续判断与输出复用
                                    recovered = expand_admission_route(restored_routes, str(index))["pricing"]
                                    # 核对 recovered、payload 满足 one 的预期契约
                                    assert recovered == payload
                                    # 经 FrozenAttemptPricing.from_json 取得 attempt，供 one 后续步骤使用
                                    attempt = FrozenAttemptPricing.from_json(recovered)
                                    # 恢复 stored 的结构化输入，后续逻辑只处理解析后的数据形状
                                    stored = json.loads(json.dumps(attempt.to_snapshot()))
                                    # 核对 payload、FrozenAttemptPricing.from_snapshot(…).to_json、FrozenAtte… 满足 one 的预期契约
                                    assert FrozenAttemptPricing.from_snapshot(stored).to_json() == payload
                            # 将 peak、restore_ms、start_queries、elapsed、cpu_elapsed 交还调用方，作为 one 的处理结果
                            return {
                                "sql": counter[0] - start_queries,
                                "wall_ms": elapsed / 1e6,
                                "cpu_ms": cpu_elapsed / 1e6,
                                "bytes": len(encoded),
                                "expanded_bytes": len(expanded),
                                "peak_bytes": peak,
                                "restore_ms": restore_ms,
                            }

                    # The removed global cache has no compatibility benchmark mode or mutable configuration switch.
                    for mode in ("uncached", "request_reuse"):
                        # 逐轮处理 range，使 benchmark 按声明的范围推进
                        for _ in range(3):
                            # 等待 one 完成 benchmark 此阶段的边界操作
                            await one(mode)
                        # 按此处筛选与映射规则准备 samples，限定后续处理的数据范围
                        samples = [await one(mode) for _ in range(iterations)]
                        # 异步调用完成后保留 memory，供 benchmark 后续步骤使用
                        memory = await one(mode, memory=True)
                        # 为 benchmark 固定 result 的成员与顺序，后续处理以此集合为边界
                        result = {
                            "shape": shape,
                            "candidates": size,
                            "tier": tier,
                            "mode": mode,
                            "sql": sorted({s["sql"] for s in samples}),
                            "bytes": samples[0]["bytes"],
                            "expanded_bytes": samples[0]["expanded_bytes"],
                            "peak_bytes": memory["peak_bytes"],
                        }
                        # 逐轮处理 此处限定的输入，使 benchmark 按声明的范围推进
                        for metric in ("wall_ms", "cpu_ms", "restore_ms"):
                            # 经 statistics.median 取得 result[metric + '_p50']，供 benchmark 后续步骤使用
                            result[metric + "_p50"] = statistics.median(s[metric] for s in samples)
                            # 经 percentile 取得 result[metric + '_p95']，供 benchmark 后续步骤使用
                            result[metric + "_p95"] = percentile([s[metric] for s in samples], 0.95)
                        # 通过 records.append 维护 benchmark 的阶段集合，使后续成员处理基于最新状态
                        records.append(result)
                        # 通过 print 交付 benchmark 的输出，使调用方或后续步骤取得结果
                        print(json.dumps(result), flush=True)
        # A source edit during a benchmark invalidates its provenance instead of mixing implementations.
        unchanged = all(
            hashlib.sha256((source_root / "app/domains/accounting" / name).read_bytes()).hexdigest() == checksum
            for name, checksum in provenance["source_sha256"].items()
        )
        # 核对 unchanged 满足 benchmark 的预期契约
        assert unchanged, "pricing source changed during benchmark"
        # 将 mysql_version、iterations、provenance、unchanged、records 交还调用方，作为 benchmark 的处理结果
        return {
            "python": platform.python_version(),
            "mysql": mysql_version,
            "iterations": iterations,
            "provenance": provenance,
            "sources_unchanged": unchanged,
            "scope": "pricing freeze + compact admission route serialization; restore is JSON parse + selected candidate validation; expanded_bytes compares equivalent values in expanded representation; gate/transaction/setup excluded; not end-to-end gateway latency",
            "results": records,
        }
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 benchmark 结束后继续占用该资源
        await engine.dispose()


# 依据 __name__ 区分处理路径，保证 benchmark_pricing_freeze 只执行适用分支
if __name__ == "__main__":
    # 经 argparse.ArgumentParser 取得 parser，供 benchmark_pricing_freeze 后续步骤使用
    parser = argparse.ArgumentParser()
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--iterations", type=int, default=30)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--output", type=Path, default=Path("/tmp/pricing-freeze-benchmark.json"))
    # 经 parser.parse_args 取得 args，供 benchmark_pricing_freeze 后续步骤使用
    args = parser.parse_args()
    # 依据 args.iterations 区分处理路径，保证 benchmark_pricing_freeze 只执行适用分支
    if args.iterations < 1:
        # 记录 benchmark_pricing_freeze 此路径的可观察结果，供问题定位与运行追踪使用
        parser.error("iterations must be positive")
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 经 asyncio.run 取得 result，供 benchmark_pricing_freeze 后续步骤使用
        result = asyncio.run(benchmark(schema, args.iterations))
    # 通过 args.output.write_text 交付 benchmark_pricing_freeze 的输出，使调用方或后续步骤取得结果
    args.output.write_text(json.dumps(result, indent=2) + "\n")
