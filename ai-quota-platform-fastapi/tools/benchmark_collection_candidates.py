"""Measure actual MySQL candidate joins; only random owned schemas are created/dropped.

Run with isolated MYSQL_* settings. Cold means a new SQLAlchemy session/connection;
warm means repeated calls on one session. This resolver has no application result cache,
so neither label claims to flush MySQL's buffer pool or the host filesystem cache.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 argparse 依赖，使 benchmark_collection_candidates 使用标准接口完成其职责
import argparse

# 装配 asyncio 依赖，使 benchmark_collection_candidates 使用标准接口完成其职责
import asyncio

# 装配 json 依赖，使 benchmark_collection_candidates 使用标准接口完成其职责
import json

# 装配 math 依赖，使 benchmark_collection_candidates 使用标准接口完成其职责
import math

# 装配 Path 依赖，使 benchmark_collection_candidates 使用标准接口完成其职责
from pathlib import Path

# 装配 statistics 依赖，使 benchmark_collection_candidates 使用标准接口完成其职责
import statistics

# 装配 sys 依赖，使 benchmark_collection_candidates 使用标准接口完成其职责
import sys

# 装配 perf_counter 依赖，使 benchmark_collection_candidates 使用标准接口完成其职责
from time import perf_counter


# 调用 sys.path.insert 完成 benchmark_collection_candidates 此阶段的边界操作
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event

# 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import resolve_collection_candidates

# 复用共享边界 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture, policy_for


# 定义异步函数 measure，接收 accounts, pools, repeats
async def measure(accounts, pools, repeats):
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 经 collection_fixture 取得 fixture，供 measure 后续步骤使用
        fixture = collection_fixture(database, count=accounts, pools=pools)
        # 经 async_database 取得 (engine, sessions)，供 measure 后续步骤使用
        engine, sessions = async_database(database)
        # 为 measure 固定 queries 的成员与顺序，后续处理以此集合为边界
        queries = []
        # 调用 event.listen 完成 measure 此阶段的边界操作
        event.listen(engine.sync_engine, "before_cursor_execute", lambda *args: queries.append(args[2]))
        # 为 measure 固定 durations 的成员与顺序，后续处理以此集合为边界
        durations = []
        # 为 measure 固定 query_counts 的成员与顺序，后续处理以此集合为边界
        query_counts = []
        # 保存 candidate_count 的阶段状态，供 measure 后续判断与输出复用
        candidate_count = 0
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 逐轮处理 range、repeats，使 measure 按声明的范围推进
                for _ in range(repeats + 1):
                    # 通过 queries.clear 维护 measure 的阶段集合，使后续成员处理基于最新状态
                    queries.clear()
                    # 为 start 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                    start = perf_counter()
                    # 异步调用完成后保留 candidates，供 measure 后续步骤使用
                    candidates = await resolve_collection_candidates(
                        db,
                        7101,
                        fixture.collections[1].id,
                        policy_for(fixture, 1),
                        "openai_chat",
                        entropy_key="benchmark",
                    )
                    # 通过 durations.append 维护 measure 的阶段集合，使后续成员处理基于最新状态
                    durations.append((perf_counter() - start) * 1000)
                    # 通过 query_counts.append 维护 measure 的阶段集合，使后续成员处理基于最新状态
                    query_counts.append(len(queries))
                    # 经 len 取得 candidate_count，供 measure 后续步骤使用
                    candidate_count = len(candidates)
                    # 核对 candidate_count、accounts 满足 measure 的预期契约
                    assert candidate_count == accounts
                    # 核对 accounts、len、c、candidates 满足 measure 的预期契约
                    assert len({c["provider_account_id"] for c in candidates}) == accounts
            # 经 sorted 取得 warm，供 measure 后续步骤使用
            warm = sorted(durations[1:])
            # 将 accounts、pools、candidate_count、round、min 交还调用方，作为 measure 的处理结果
            return {
                "accounts": accounts,
                "pools": pools,
                "memberships": accounts * pools,
                "mixed_capability": True,
                "candidates": candidate_count,
                "cold_session_ms": round(durations[0], 3),
                "warm_p50_ms": round(statistics.median(warm), 3),
                "warm_p95_ms": round(warm[math.ceil(len(warm) * 0.95) - 1], 3),
                "warm_max_ms": round(max(warm), 3),
                "sql_count_min": min(query_counts),
                "sql_count_max": max(query_counts),
                "candidate_snapshot_bytes": len(json.dumps(candidates, separators=(",", ":")).encode()),
            }
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 measure 结束后继续占用该资源
            await engine.dispose()


# 定义异步函数 main，封装此处处理步骤
async def main():
    # 经 argparse.ArgumentParser 取得 parser，供 main 后续步骤使用
    parser = argparse.ArgumentParser(description=__doc__)
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--sizes", default="10,100,500")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--pools", default="1,4")
    # 在命令行边界声明参数的可接受形状，避免业务层再猜测调用者意图
    parser.add_argument("--repeats", type=int, default=20)
    # 经 parser.parse_args 取得 args，供 main 后续步骤使用
    args = parser.parse_args()
    # 逐轮处理 map、int、args.sizes.split，使 main 按声明的范围推进
    for accounts in map(int, args.sizes.split(",")):
        # 逐轮处理 map、int、args.pools.split，使 main 按声明的范围推进
        for pools in map(int, args.pools.split(",")):
            # 通过 print 交付 main 的输出，使调用方或后续步骤取得结果
            print(json.dumps(await measure(accounts, pools, args.repeats)), flush=True)


# 依据 __name__ 区分处理路径，保证 benchmark_collection_candidates 只执行适用分支
if __name__ == "__main__":
    # 调用 asyncio.run 完成 benchmark_collection_candidates 此阶段的边界操作
    asyncio.run(main())
