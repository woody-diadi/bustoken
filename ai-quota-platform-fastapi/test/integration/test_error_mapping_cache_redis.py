"""Real, privately owned Redis verification for burst loading and owner edits."""

# Redis 进程使用随机端口、随机口令和临时目录，不连接或清空开发者已有的 Redis。
from __future__ import annotations

# 装配 asyncio 依赖，使 test_error_mapping_cache_redis 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator, Iterator 依赖，使 test_error_mapping_cache_redis 使用标准接口完成其职责
from collections.abc import AsyncIterator, Iterator

# 装配 json 依赖，使 test_error_mapping_cache_redis 使用标准接口完成其职责
import json

# 装配 AsyncMock 依赖，使 test_error_mapping_cache_redis 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_error_mapping_cache_redis 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
import redis.asyncio as redis_async

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import error_mapping as mapping

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import error_mapping_api as api

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import error_mapping_cache as cache

# 复用真实实现 test.support.redis_server，避免在本模块复制其规则
from test.support.redis_server import OwnedRedis, owned_redis

# 复用真实实现 test.unit.test_provider_error_mapping，避免在本模块复制其规则
from test.unit.test_provider_error_mapping import BASE, DRAFT

# 复用真实实现 test.unit.test_provider_error_mapping，避免在本模块复制其规则
from test.unit.test_provider_error_mapping import client as client

# 复用真实实现 test.unit.test_provider_error_mapping，避免在本模块复制其规则
from test.unit.test_provider_error_mapping import mapping_db as mapping_db

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import audit_db as audit_db


@pytest.fixture(scope="module")
def redis_server() -> Iterator[OwnedRedis]:
    """Start only an authenticated child owned by this test module."""
    # helper 启动后再次核对配置目录，端口被抢占也不会误连外部实例。
    with owned_redis() as server:
        # 向调用方逐项交付 server
        yield server


@pytest.fixture(autouse=True)
async def private_cache(redis_server: OwnedRedis, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[redis_async.Redis]:
    """Use independent cache coordinators with the same disposable Redis endpoint."""
    # flushdb 仅用于上面证明归属的专属子进程，每个用例独立验证冷热缓存。
    client = redis_async.Redis(
        host="127.0.0.1", port=redis_server.port, password=redis_server.password, decode_responses=True
    )
    # 等待 client.flushdb 完成 private_cache 此阶段的边界操作
    await client.flushdb()
    # 为 private_cache 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(cache, "get_redis", AsyncMock(return_value=client))
    # 为 private_cache 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(cache, "mapping_cache", cache.ErrorMappingCache())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 client
        yield client
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 client.aclose 的资源收尾，避免 private_cache 结束后继续占用该资源
        await client.aclose()


def snapshot(enterprise: int = 7, provider: int = 11, replacement: str = "mapped") -> mapping.ResponseErrorMapper:
    """Build the same serializable exact and regex rules used by the database loader."""
    # 同时验证优先级顺序及正则编译对象在跨进程缓存命中后恢复。
    rules = (
        mapping.MessageRule(1, "exact", "balance low", replacement),
        mapping.MessageRule(2, "regex", "^quota [0-9]+$", replacement, mapping.compile_pattern("^quota [0-9]+$")),
    )
    # 将 mapping.ResponseErrorMapper、enterprise、provider、rules 交还调用方，作为 snapshot 的处理结果
    return mapping.ResponseErrorMapper(enterprise, provider, rules)


@pytest.mark.parametrize("empty", [False, True])
async def test_burst_queries_once_across_independent_workers(private_cache: redis_async.Redis, empty: bool) -> None:
    """Many callers and process-like coordinators must issue a single database read."""
    # 八个协调器不共享内存任务；只有真实 Redis 锁能阻止跨进程同时回源。
    result = mapping.ResponseErrorMapper(7, 11) if empty else snapshot()

    async def read(enterprise: int, provider: int) -> mapping.ResponseErrorMapper:
        """Keep the query briefly in flight so workers overlap."""
        # 延迟只模拟数据库并发窗口，不依赖任何真实供应商。
        await asyncio.sleep(0.03)
        # 将 result 交还调用方，作为 read 的处理结果
        return result

    # 为 burst_queries_once_across_independent_workers 准备 loader 场景数据
    loader = AsyncMock(side_effect=read)
    # 按此处筛选与映射规则准备 workers，限定后续处理的数据范围
    workers = [cache.ErrorMappingCache() for _ in range(8)]
    # 保留 actual 的实际执行结果，供 burst_queries_once_across_independent_workers 核对行为
    actual = await asyncio.gather(*(workers[i % 8].load(7, 11, loader) for i in range(320)))
    # 核对 loader.await_count 满足 burst_queries_once_across_independent_workers 的预期契约
    assert loader.await_count == 1
    # 核对 all、value.rules、result.rules、actual 满足 burst_queries_once_across_independent_workers 的预期契约
    assert all(value.rules == result.rules for value in actual)
    # 为 burst_queries_once_across_independent_workers 准备 (key, lock) 场景数据
    key, lock = cache.cache_keys(7, 11)
    # 为 burst_queries_once_across_independent_workers 准备 expected_ttl 场景数据
    expected_ttl = cache.EMPTY_TTL_SECONDS if empty else cache.RULE_TTL_SECONDS
    # 核对 expected_ttl、private_cache.ttl、key 满足 burst_queries_once_across_independent_workers 的预期契约
    assert 0 < await private_cache.ttl(key) <= expected_ttl
    # 核对 private_cache.get、lock 满足 burst_queries_once_across_independent_workers 的预期契约
    assert await private_cache.get(lock) is None
    # 热缓存再读仍不查库，且正则规则可以直接匹配。
    warm = await cache.ErrorMappingCache().load(7, 11, loader)
    # 核对 loader.await_count 满足 burst_queries_once_across_independent_workers 的预期契约
    assert loader.await_count == 1
    # 依据 empty 区分处理路径，保证 test_burst_queries_once_across_independent_workers 只执行适用分支
    if not empty:
        # 核对 warm.apply 满足 burst_queries_once_across_independent_workers 的预期契约
        assert warm.apply({"error": {"message": "quota 42"}})[0]["error"]["message"] == "mapped"


async def test_scope_validation_and_corrupt_cache_recover(private_cache: redis_async.Redis) -> None:
    """A cache entry cannot apply another tenant's rules, even with a wrong or corrupt payload."""
    # 不同企业及供应商分别回源，不能只用供应商 ID 作为隔离边界。
    loader = AsyncMock(side_effect=lambda enterprise, provider: snapshot(enterprise, provider))
    # 为 scope_validation_and_corrupt_cache_recover 准备 worker 场景数据
    worker = cache.ErrorMappingCache()
    # 逐轮处理 此处限定的输入，使 test_scope_validation_and_corrupt_cache_recover 按声明的范围推进
    for scope in ((7, 11), (7, 12), (8, 11)):
        # 核对 Await.enterprise_id、scope、worker.load、loader 满足 scope_validation_and_corrupt_cache_recover 的预期契约
        assert (await worker.load(*scope, loader)).enterprise_id == scope[0]
    # 核对 loader.await_count 满足 scope_validation_and_corrupt_cache_recover 的预期契约
    assert loader.await_count == 3
    # 为 scope_validation_and_corrupt_cache_recover 准备 (key, _) 场景数据
    key, _ = cache.cache_keys(7, 11)
    # 逐轮处理 cache._encode、snapshot，使 test_scope_validation_and_corrupt_cache_recover 按声明的范围推进
    for invalid in ("not-json", cache._encode(snapshot(8, 11, "foreign"))):
        # 等待 private_cache.set 完成 test_scope_validation_and_corrupt_cache_recover 此阶段的边界操作
        await private_cache.set(key, invalid)
        # 核对 Await.rules[索引].replacement、Await.rules、worker.load、loader 满足 scope_validation_and_corrupt_cache_recover 的…
        assert (await worker.load(7, 11, loader)).rules[0].replacement == "mapped"
    # 核对 loader.await_count 满足 scope_validation_and_corrupt_cache_recover 的预期契约
    assert loader.await_count == 5


async def test_expiry_refills_the_database(private_cache: redis_async.Redis) -> None:
    """TTL expiry is a recovery boundary, not a permanent local-memory snapshot."""
    # 缩短本用例的已写入 TTL，不改变生产 TTL 或等待几分钟。
    loader = AsyncMock(side_effect=[snapshot(replacement="old"), snapshot(replacement="new")])
    # 为 expiry_refills_the_database 准备 worker 场景数据
    worker = cache.ErrorMappingCache()
    # 等待 worker.load 完成 test_expiry_refills_the_database 此阶段的边界操作
    await worker.load(7, 11, loader)
    # 等待 private_cache.pexpire 完成 test_expiry_refills_the_database 此阶段的边界操作
    await private_cache.pexpire(cache.cache_keys(7, 11)[0], 1)
    # 等待 asyncio.sleep 完成 test_expiry_refills_the_database 此阶段的边界操作
    await asyncio.sleep(0.015)
    # 核对 Await.rules[索引].replacement、Await.rules、worker.load、loader 满足 expiry_refills_the_database 的预期契约
    assert (await worker.load(7, 11, loader)).rules[0].replacement == "new"
    # 核对 loader.await_count 满足 expiry_refills_the_database 的预期契约
    assert loader.await_count == 2


async def test_edit_revokes_an_old_fill_ticket(private_cache: redis_async.Redis) -> None:
    """An old database snapshot must never overwrite newer configuration after invalidation."""
    # 精确控制查询时序，复现读旧规则、管理页提交新规则、旧查询最后结束的竞争。
    started, release = asyncio.Event(), asyncio.Event()

    async def old_read(enterprise: int, provider: int) -> mapping.ResponseErrorMapper:
        """Hold the old database snapshot until a newer cache entry has been published."""
        # 该请求可沿用其已有快照，但失效后不能继续向共享缓存发布旧值。
        started.set()
        # 等待 release.wait 完成 old_read 此阶段的边界操作
        await release.wait()
        # 将 snapshot 交还调用方，作为 old_read 的处理结果
        return snapshot(replacement="old")

    # 为 edit_revokes_an_old_fill_ticket 准备 worker 场景数据
    worker = cache.ErrorMappingCache()
    # 为 edit_revokes_an_old_fill_ticket 准备 pending 场景数据
    pending = asyncio.create_task(worker.load(7, 11, old_read))
    # 等待 started.wait 完成 test_edit_revokes_an_old_fill_ticket 此阶段的边界操作
    await started.wait()
    # 等待 worker.invalidate 完成 test_edit_revokes_an_old_fill_ticket 此阶段的边界操作
    await worker.invalidate(7, 11)
    # 为 edit_revokes_an_old_fill_ticket 准备 fresh 场景数据
    fresh = AsyncMock(return_value=snapshot(replacement="new"))
    # 核对 Await.rules[索引].replacement、Await.rules、worker.load、fresh 满足 edit_revokes_an_old_fill_ticket 的预期契约
    assert (await worker.load(7, 11, fresh)).rules[0].replacement == "new"
    # 调用 release.set 完成 test_edit_revokes_an_old_fill_ticket 此阶段的边界操作
    release.set()
    # 核对 Await.rules[索引].replacement、Await.rules、pending 满足 edit_revokes_an_old_fill_ticket 的预期契约
    assert (await pending).rules[0].replacement == "old"
    # 为 edit_revokes_an_old_fill_ticket 准备 warm 场景数据
    warm = await cache.ErrorMappingCache().load(7, 11, fresh)
    # 核对 warm.rules[索引].replacement、fresh.await_count、warm.rules 满足 edit_revokes_an_old_fill_ticket 的预期契约
    assert warm.rules[0].replacement == "new" and fresh.await_count == 1


async def test_owner_crud_invalidates_shared_and_empty_snapshots(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual committed owner routes invalidate positive, negative and enabled-state caches."""
    # 另一协调器模拟其他工作进程，必须立刻看到真实数据库的新增、修改、启停及删除。
    other = cache.ErrorMappingCache()

    async def current() -> mapping.ResponseErrorMapper:
        """Load through the independent coordinator and production database query."""
        # 每次都访问 Redis，不读管理接口响应来伪造最新规则。
        return await other.load(7, 11, mapping._load_from_database)

    # 核对 Await.rules、current 满足 owner_crud_invalidates_shared_and_empty_snapshots 的预期契约
    assert not (await current()).rules
    # 为 owner_crud_invalidates_shared_and_empty_snapshots 准备 rule 场景数据
    rule = (await client.post(BASE, json=DRAFT)).json()["data"]
    # 核对 Await.rules[索引].replacement、DRAFT、Await.rules、current 满足 owner_crud_invalidates_shared_and_empty_snapshots 的预期…
    assert (await current()).rules[0].replacement == DRAFT["replacement"]
    # 逐轮处理 DRAFT，使 test_owner_crud_invalidates_shared_and_empty_snapshots 按声明的范围推进
    for body, expected in (
        ({**DRAFT, "replacement": "new message"}, "new message"),
        ({**DRAFT, "enabled": False}, None),
        ({**DRAFT, "enabled": True, "replacement": "enabled again"}, "enabled again"),
    ):
        # 核对 Await.status_code、client.put、body、BASE、rule 满足 owner_crud_invalidates_shared_and_empty_snapshots 的预期契约
        assert (await client.put(f"{BASE}/{rule['id']}", json=body)).status_code == 200
        # 为 owner_crud_invalidates_shared_and_empty_snapshots 准备 value 场景数据
        value = await current()
        # 核对 expected、value.rules、value.rules[索引].replacement 满足 owner_crud_invalidates_shared_and_empty_snapshots 的预期契约
        assert (value.rules[0].replacement if value.rules else None) == expected
    # 为 owner_crud_invalidates_shared_and_empty_snapshots 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api.settings, "DELETE_MODE", "logical")
    # 核对 Await.status_code、client.delete、BASE、rule 满足 owner_crud_invalidates_shared_and_empty_snapshots 的预期契约
    assert (await client.delete(f"{BASE}/{rule['id']}")).status_code == 200
    # 核对 Await.rules、current 满足 owner_crud_invalidates_shared_and_empty_snapshots 的预期契约
    assert not (await current()).rules


async def test_database_failure_has_only_one_second_negative_ttl(private_cache: redis_async.Redis) -> None:
    """Database failure must not be cached as a real empty configuration for thirty seconds."""
    # 暂时透传并节制重试；数据库修复后无需等待正常空配置的完整 TTL。
    loader = AsyncMock(side_effect=ConnectionError("PRIVATE database diagnostic"))
    # 保留 actual 的实际执行结果，供 database_failure_has_only_one_second_negative_ttl 核对行为
    actual = await asyncio.gather(*(cache.ErrorMappingCache().load(7, 11, loader) for _ in range(12)))
    # 核对 loader.await_count、all、item.rules、actual 满足 database_failure_has_only_one_second_negative_ttl 的预期契约
    assert loader.await_count == 1 and all(not item.rules for item in actual)
    # 为 database_failure_has_only_one_second_negative_ttl 准备 (key, _) 场景数据
    key, _ = cache.cache_keys(7, 11)
    # 核对 private_cache.pttl、key 满足 database_failure_has_only_one_second_negative_ttl 的预期契约
    assert 0 < await private_cache.pttl(key) <= 1000
    # 核对 private_cache.get、key 满足 database_failure_has_only_one_second_negative_ttl 的预期契约
    assert "PRIVATE" not in (await private_cache.get(key))


@pytest.mark.parametrize("missing_connection", [True, False])
async def test_redis_outage_coalesces_and_short_caches_database_reads(
    monkeypatch: pytest.MonkeyPatch, missing_connection: bool
) -> None:
    """Redis failure must not turn a burst into one database query per response."""
    # 分别覆盖连接不可用与已连接后命令失败，均使用进程内并发合并和一秒降级结果。
    redis = None if missing_connection else AsyncMock()
    # 依据 redis 区分处理路径，保证 test_redis_outage_coalesces_and_short_caches_database_reads 只执行适用分支
    if redis is not None:
        # 为 redis_outage_coalesces_and_short_caches_database_reads 准备 redis.eval.side_effect 场景数据
        redis.eval.side_effect = ConnectionError("PRIVATE Redis diagnostic")
    # 为 redis_outage_coalesces_and_short_caches_database_reads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(cache, "get_redis", AsyncMock(return_value=redis))
    # 为 redis_outage_coalesces_and_short_caches_database_reads 准备 loader 场景数据
    loader = AsyncMock(return_value=snapshot())
    # 为 redis_outage_coalesces_and_short_caches_database_reads 准备 worker 场景数据
    worker = cache.ErrorMappingCache()
    # 保留 actual 的实际执行结果，供 redis_outage_coalesces_and_short_caches_database_reads 核对行为
    actual = await asyncio.gather(*(worker.load(7, 11, loader) for _ in range(100)))
    # 核对 all、loader.await_count、item.rules、actual 满足 redis_outage_coalesces_and_short_caches_database_reads 的预期契约
    assert all(item.rules for item in actual) and loader.await_count == 1
    # 等待 worker.load 完成 test_redis_outage_coalesces_and_short_caches_database_reads 此阶段的边界操作
    await worker.load(7, 11, loader)
    # 核对 loader.await_count 满足 redis_outage_coalesces_and_short_caches_database_reads 的预期契约
    assert loader.await_count == 1
    # 配置提交即清除本地降级值，下次响应重新读数据库。
    await worker.invalidate(7, 11)
    # 等待 worker.load 完成 test_redis_outage_coalesces_and_short_caches_database_reads 此阶段的边界操作
    await worker.load(7, 11, loader)
    # 核对 loader.await_count 满足 redis_outage_coalesces_and_short_caches_database_reads 的预期契约
    assert loader.await_count == 2


async def test_one_cancelled_request_does_not_cancel_shared_fill() -> None:
    """Disconnecting a waiter preserves the other callers' shared database query."""
    # 取消只影响当前调用者，不破坏并发等待者或留下一把永久锁。
    started, release = asyncio.Event(), asyncio.Event()

    async def read(enterprise: int, provider: int) -> mapping.ResponseErrorMapper:
        """Wait until the first caller has disconnected."""
        # 使用事件而非依赖随机 sleep，精确控制取消和发布的先后关系。
        started.set()
        # 等待 release.wait 完成 read 此阶段的边界操作
        await release.wait()
        # 将 snapshot 交还调用方，作为 read 的处理结果
        return snapshot()

    # 为 one_cancelled_request_does_not_cancel_shared_fill 准备 loader 场景数据
    loader = AsyncMock(side_effect=read)
    # 为 one_cancelled_request_does_not_cancel_shared_fill 准备 worker 场景数据
    worker = cache.ErrorMappingCache()
    # 为 one_cancelled_request_does_not_cancel_shared_fill 准备 first 场景数据
    first = asyncio.create_task(worker.load(7, 11, loader))
    # 等待 started.wait 完成 test_one_cancelled_request_does_not_cancel_shared_fill 此阶段的边界操作
    await started.wait()
    # 为 one_cancelled_request_does_not_cancel_shared_fill 准备 second 场景数据
    second = asyncio.create_task(worker.load(7, 11, loader))
    # 调用 first.cancel 完成 test_one_cancelled_request_does_not_cancel_shared_fill 此阶段的边界操作
    first.cancel()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 one_cancelled_request_does_not_cancel_shared_fill 通过
    with pytest.raises(asyncio.CancelledError):
        # 求值 await first
        await first
    # 调用 release.set 完成 test_one_cancelled_request_does_not_cancel_shared_fill 此阶段的边界操作
    release.set()
    # 核对 Await.rules、loader.await_count、second 满足 one_cancelled_request_does_not_cancel_shared_fill 的预期契约
    assert (await second).rules and loader.await_count == 1


def test_redis_command_logs_never_include_rule_text() -> None:
    """Configuration patterns and replacements stay out of Redis command tracing."""

    # 复用真实实现 app.utils.redis_client，避免在本模块复制其规则
    from app.utils.redis_client import _format_redis_command

    # EVAL、读取和失效命令均沿用包含 state 的敏感键命名。
    key, lock = cache.cache_keys(7, 11)
    # 为 redis_command_logs_never_include_rule_text 准备 encoded 场景数据
    encoded = cache._encode(snapshot(replacement="PRIVATE replacement"))
    # 为 redis_command_logs_never_include_rule_text 准备 logged 场景数据
    logged = _format_redis_command("EVAL", (cache._PUBLISH, 2, key, lock, "ticket", encoded, 300))
    # 核对 logged 满足 redis_command_logs_never_include_rule_text 的预期契约
    assert "PRIVATE" not in logged and "balance low" not in logged
    # 核对 json.loads、encoded 满足 redis_command_logs_never_include_rule_text 的预期契约
    assert json.loads(encoded)["provider_id"] == 11
