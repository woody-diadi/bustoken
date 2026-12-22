"""Compare actual full routing resolver boundaries against an isolated archived revision.

Usage: python tools/benchmark_collection_revision.py <archived-or-current-app-root> old|new
Use identical MYSQL_* settings for both invocations. Only fresh random owned schemas
are created/deleted. No historical business data is migrated. The old invocation
requires a git archive of app/, tools/, docs/sql/ and pyproject.toml from d3f3f88.
"""

# Imports below intentionally resolve the explicitly selected archived code tree.
# ruff: noqa: E402
import asyncio

# 装配 UTC, datetime 依赖，使 benchmark_collection_revision 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 benchmark_collection_revision 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 benchmark_collection_revision 使用标准接口完成其职责
from pathlib import Path

# 装配 statistics 依赖，使 benchmark_collection_revision 使用标准接口完成其职责
import statistics

# 装配 sys 依赖，使 benchmark_collection_revision 使用标准接口完成其职责
import sys

# 装配 perf_counter 依赖，使 benchmark_collection_revision 使用标准接口完成其职责
from time import perf_counter


# 为 benchmark_collection_revision 固定 (root, mode) 的成员与顺序，后续处理以此集合为边界
root, mode = str(Path(__file__).resolve().parents[1]), "new"
# 依据 __name__ 区分处理路径，保证 benchmark_collection_revision 只执行适用分支
if __name__ == "__main__":
    # 用 len、sys.argv 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(sys.argv) != 3 or sys.argv[2] not in {"old", "new"}:
        # 终止 benchmark_collection_revision 此条失败路径，将异常交给调用方决定后续处理
        raise SystemExit(__doc__)
    # 保存 (root, mode) 的阶段状态，供 benchmark_collection_revision 后续判断与输出复用
    root, mode = sys.argv[1:3]
# 调用 sys.path.insert 完成 benchmark_collection_revision 此阶段的边界操作
sys.path.insert(0, root)

# 装配 contextmanager 依赖，使 benchmark_collection_revision 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 uuid 依赖，使 benchmark_collection_revision 使用标准接口完成其职责
import uuid

# 装配 pymysql 依赖，使 benchmark_collection_revision 使用标准接口完成其职责
import pymysql

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import create_engine, event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Session

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.accounting.gateway_admission，避免在本模块复制其规则
from app.domains.accounting.gateway_admission import SqlAlchemyRoutingResolver

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, AccountPoolMembership, Provider, ProviderAccount, RoutingPolicy

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用共享边界 tools.render_schema，避免在本模块复制其规则
from tools.render_schema import target_metadata


@contextmanager
def collection_database():
    """Create only a cryptographically random absent database; drop only that database."""
    # 保存 schema 的阶段状态，供 collection_database 后续判断与输出复用
    schema = "tokenplatform_sql_review_" + uuid.uuid4().hex[:12]
    # 经 pymysql.connect 取得 connection，供 collection_database 后续步骤使用
    connection = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        autocommit=True,
    )
    # 保存 owned 的阶段状态，供 collection_database 后续判断与输出复用
    owned = False
    # 保存 engine 的阶段状态，供 collection_database 后续判断与输出复用
    engine = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
        with connection.cursor() as cursor:
            # 调用 cursor.execute 完成 collection_database 此阶段的边界操作
            cursor.execute("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name=%s", (schema,))
            # 用 cursor.fetchone 守住此处前置约束，不满足合法路径时立即拒绝继续
            if cursor.fetchone()[0]:
                # 终止 collection_database 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("random collection schema already exists")
            # 调用 cursor.execute 完成 collection_database 此阶段的边界操作
            cursor.execute(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
            # 保存 owned 的阶段状态，供 collection_database 后续判断与输出复用
            owned = True
        # 经 URL.create 取得 url，供 collection_database 后续步骤使用
        url = URL.create(
            "mysql+pymysql",
            username=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            database=schema,
            query={"charset": "utf8mb4"},
        )
        # 经 create_engine 取得 engine，供 collection_database 后续步骤使用
        engine = create_engine(url)
        # 调用 target_metadata(…).create_all 完成 collection_database 此阶段的边界操作
        target_metadata().create_all(engine)
        # 向调用方逐项交付 engine
        yield engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 engine 区分处理路径，保证 collection_database 只执行适用分支
        if engine is not None:
            # 完成 engine.dispose 的资源收尾，避免 collection_database 结束后继续占用该资源
            engine.dispose()
        # 依据 owned 区分处理路径，保证 collection_database 只执行适用分支
        if owned:
            # 把资源使用限定在 connection.cursor() 内，退出时交还上下文管理器收尾
            with connection.cursor() as cursor:
                # 调用 cursor.execute 完成 collection_database 此阶段的边界操作
                cursor.execute(f"DROP DATABASE `{schema}`")
        # 完成 connection.close 的资源收尾，避免 collection_database 结束后继续占用该资源
        connection.close()


# 定义函数 async_database，接收 engine
def async_database(engine):
    # 经 create_async_engine 取得 async_engine，供 async_database 后续步骤使用
    async_engine = create_async_engine(engine.url.set(drivername="mysql+aiomysql"))
    # 将 async_engine、async_sessionmaker 交还调用方，作为 async_database 的处理结果
    return async_engine, async_sessionmaker(async_engine, expire_on_commit=False)


# 定义函数 old_fixture，接收 engine, n
def old_fixture(engine, n):

    # 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
    from app.domains.accounting.rate_models import CanonicalModel

    # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import RoutingPublication

    # 将数据库操作限定在 Session(engine, expire_on_commit=False) 的生命周期内，由上下文完成退出处理
    with Session(engine, expire_on_commit=False) as db:
        # 经 target_metadata 取得 m，供 old_fixture 后续步骤使用
        m = target_metadata()
        # 调用 db.execute 完成 old_fixture 此阶段的边界操作
        db.execute(m.tables["enterprises"].insert(), dict(id=7101, code="bench", name="Bench"))
        # 调用 db.execute 完成 old_fixture 此阶段的边界操作
        db.execute(
            m.tables["users"].insert(),
            dict(id=7101, enterprise_id=7101, username="bench", password_hash="disabled", role="enterprise_owner"),
        )
        # 经 Provider 取得 provider，供 old_fixture 后续步骤使用
        provider = Provider(
            enterprise_id=7101,
            scope="enterprise",
            scope_key="enterprise:7101",
            code="mock",
            name="Mock",
            api_base_url="http://127.0.0.1:18081/v1",
            provider_type="openai",
        )
        # 经 CanonicalModel 取得 canonical，供 old_fixture 后续步骤使用
        canonical = CanonicalModel(code="sol", display_name="sol", model_family="sol", status="active")
        # 调用 db.add_all 完成 old_fixture 此阶段的边界操作
        db.add_all([provider, canonical])
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        db.flush()
        # 经 AccountPool 取得 pool，供 old_fixture 后续步骤使用
        pool = AccountPool(
            enterprise_id=7101,
            scope="enterprise",
            scope_key="enterprise:7101",
            provider_id=provider.id,
            provider_scope_key=provider.scope_key,
            code="pool",
            name="Pool",
            routing_policy="priority",
        )
        # 经 ProviderModel 取得 model，供 old_fixture 后续步骤使用
        model = ProviderModel(provider_id=provider.id, model_name="sol", canonical_model_id=canonical.id)
        # 调用 db.add_all 完成 old_fixture 此阶段的边界操作
        db.add_all([pool, model])
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        db.flush()
        # 逐轮处理 range、n，使 old_fixture 按声明的范围推进
        for i in range(n):
            # 经 ProviderAccount 取得 account，供 old_fixture 后续步骤使用
            account = ProviderAccount(
                enterprise_id=7101,
                scope="enterprise",
                scope_key="enterprise:7101",
                provider_id=provider.id,
                provider_scope_key=provider.scope_key,
                account_label=f"account-{i}",
                availability_mode="unlimited",
                auth_scheme="none",
                unknown_usage_policy_version="unknown-v1",
                manual_status="enabled",
                max_concurrency=1,
            )
            # 通过 db.add 维护 old_fixture 的阶段集合，使后续成员处理基于最新状态
            db.add(account)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            db.flush()
            # 通过 db.add 维护 old_fixture 的阶段集合，使后续成员处理基于最新状态
            db.add(
                AccountPoolMembership(
                    enterprise_id=7101,
                    scope="enterprise",
                    scope_key="enterprise:7101",
                    provider_id=provider.id,
                    pool_id=pool.id,
                    account_id=account.id,
                    enabled=True,
                )
            )
            # 通过 db.add 维护 old_fixture 的阶段集合，使后续成员处理基于最新状态
            db.add(
                ProviderAccountModel(
                    provider_account_id=account.id,
                    provider_model_id=model.id,
                    remote_model_id="sol",
                    is_active=True,
                    discovery_status="available",
                )
            )
        # 为 now 捕获时间基准，后续时间比较复用这一时点
        now = datetime.now(UTC)
        # 通过 db.add 维护 old_fixture 的阶段集合，使后续成员处理基于最新状态
        db.add(
            RoutingPolicy(
                enterprise_id=7101,
                scope_type="enterprise",
                scope_key="enterprise:7101",
                code="route",
                name="Route",
                publication_version=1,
                condition_type="default",
                condition_config={},
                target_pool_id=pool.id,
                target_provider_id=provider.id,
                status="active",
                published_at=now,
                published_by_user_id=7101,
            )
        )
        # 通过 db.add 维护 old_fixture 的阶段集合，使后续成员处理基于最新状态
        db.add(
            RoutingPublication(
                enterprise_id=7101,
                scope_type="enterprise",
                scope_key="enterprise:7101",
                version_number=1,
                policy_count=1,
                policies_checksum="a" * 64,
                published_by_user_id=7101,
                published_at=now,
            )
        )
        # 提交事务，使本次数据库变更生效
        db.commit()
        # 将 canonical.id 交还调用方，作为 old_fixture 的处理结果
        return canonical.id


# 定义异步函数 measure，接收 n
async def measure(n):
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 依据 mode 区分处理路径，保证 measure 只执行适用分支
        if mode == "old":
            # 经 old_fixture 取得 ident，供 measure 后续步骤使用
            ident = old_fixture(database, n)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:

            # 复用共享边界 test.support.collection_mysql，避免在本模块复制其规则
            from test.support.collection_mysql import collection_fixture

            # 经 collection_fixture 取得 fixture，供 measure 后续步骤使用
            fixture = collection_fixture(database, count=n, pools=1)
            # 保存 ident 的阶段状态，供 measure 后续判断与输出复用
            ident = fixture.collections[1].id
        # 经 async_database 取得 (engine, sessions)，供 measure 后续步骤使用
        engine, sessions = async_database(database)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 依据 mode 区分处理路径，保证 measure 只执行适用分支
            if mode == "new":

                # 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
                from app.domains.supply.collection_candidates import save_collection_route

                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as db:
                    # 等待 save_collection_route 完成 measure 此阶段的边界操作
                    await save_collection_route(
                        db,
                        7101,
                        ident,
                        [dict(provider_id=fixture.provider.id, pool_id=fixture.pools[0].id, priority=100, weight=1)],
                        7101,
                    )
                    # 提交事务，使本次数据库变更生效
                    await db.commit()
            # Equal first-connection boundary: discard the new-route setup connection.
            await engine.dispose()
            # 为 measure 固定 counts 的成员与顺序，后续处理以此集合为边界
            counts = []
            # 为 measure 固定 timings 的成员与顺序，后续处理以此集合为边界
            timings = []
            # 为 measure 固定 queries 的成员与顺序，后续处理以此集合为边界
            queries = []
            # 调用 event.listen 完成 measure 此阶段的边界操作
            event.listen(engine.sync_engine, "before_cursor_execute", lambda *a: queries.append(a[2]))
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 经 SqlAlchemyRoutingResolver 取得 resolver，供 measure 后续步骤使用
                resolver = SqlAlchemyRoutingResolver(db)
                # 逐轮处理 range，使 measure 按声明的范围推进
                for _ in range(21):
                    # 通过 queries.clear 维护 measure 的阶段集合，使后续成员处理基于最新状态
                    queries.clear()
                    # 为 start 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
                    start = perf_counter()
                    # 异步调用完成后保留 result，供 measure 后续步骤使用
                    result = await resolver.resolve(
                        enterprise_id=7101,
                        access_key_id=1,
                        requested_model="sol",
                        protocol="openai_chat",
                        at=datetime.now(UTC),
                        **{("source_canonical_model_id" if mode == "old" else "source_collection_id"): ident},
                    )
                    # 通过 timings.append 维护 measure 的阶段集合，使后续成员处理基于最新状态
                    timings.append(1000 * (perf_counter() - start))
                    # 通过 counts.append 维护 measure 的阶段集合，使后续成员处理基于最新状态
                    counts.append(len(queries))
                    # 核对 n、len、result.candidate_snapshot 满足 measure 的预期契约
                    assert len(result.candidate_snapshot["candidates"]) == n
            # 通过 print 交付 measure 的输出，使调用方或后续步骤取得结果
            print(
                json.dumps(
                    dict(
                        revision=mode,
                        accounts=n,
                        pools=1,
                        candidates=n,
                        cold_ms=round(timings[0], 3),
                        warm_p50_ms=round(statistics.median(timings[1:]), 3),
                        warm_p95_ms=round(sorted(timings[1:])[18], 3),
                        cold_sql=counts[0],
                        warm_sql_min=min(counts[1:]),
                        warm_sql_max=max(counts[1:]),
                        snapshot_bytes=len(json.dumps(result.candidate_snapshot, separators=(",", ":")).encode()),
                    )
                ),
                flush=True,
            )
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 measure 结束后继续占用该资源
            await engine.dispose()


# 定义异步函数 main，封装此处处理步骤
async def main():
    # 逐轮处理 此处限定的输入，使 main 按声明的范围推进
    for n in (10, 100, 500):
        # 等待 measure 完成 main 此阶段的边界操作
        await measure(n)


# 依据 __name__ 区分处理路径，保证 benchmark_collection_revision 只执行适用分支
if __name__ == "__main__":
    # 调用 asyncio.run 完成 benchmark_collection_revision 此阶段的边界操作
    asyncio.run(main())
