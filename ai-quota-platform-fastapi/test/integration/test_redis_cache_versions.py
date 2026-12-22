"""真实隔离 Redis 验证格式切换冷读及定点失效，不连接既有服务。"""

# 使用私有 Redis 进程和异步客户端；数据库回源由精确替身表示。
from collections.abc import AsyncIterator

# 装配 UTC, datetime, timedelta 依赖，使 test_redis_cache_versions 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 json 依赖，使 test_redis_cache_versions 使用标准接口完成其职责
import json

# 装配 AsyncMock, Mock 依赖，使 test_redis_cache_versions 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 pytest 依赖，使 test_redis_cache_versions 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
import redis.asyncio as redis_async

# 复用真实实现 app.core.cache，避免在本模块复制其规则
from app.core.cache import ip_whitelist_cache as whitelist

# 复用真实实现 app.core.redis_cache_versions，避免在本模块复制其规则
from app.core.redis_cache_versions import REDIS_CACHE_VERSIONS

# 复用真实实现 app.domains.platform.models.branding，避免在本模块复制其规则
from app.domains.platform.models.branding import BrandProfile

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import branding

# 复用真实实现 app.domains.platform.services.security_service，避免在本模块复制其规则
from app.domains.platform.services.security_service import SecurityService

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import error_mapping_cache as mapping

# 复用真实实现 app.domains.supply.error_mapping，避免在本模块复制其规则
from app.domains.supply.error_mapping import ResponseErrorMapper

# 复用真实实现 app.domains.supply.scheduler_runtime，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime import snapshots

# 复用真实实现 test.support.redis_server，避免在本模块复制其规则
from test.support.redis_server import owned_redis


@pytest.fixture
async def private_redis(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[redis_async.Redis]:
    """仅创建本测试拥有的随机端口 Redis，不读取部署连接。"""
    # 随机口令、临时目录及进程句柄共同证明服务归属；退出时清理。
    with owned_redis() as server:
        # 把资源使用限定在 redis_async.Redis(host='127.0.0.1', port=server.p… 内，退出时交还上下文管理器收尾
        async with redis_async.Redis(
            host="127.0.0.1", port=server.port, password=server.password, decode_responses=True
        ) as client:
            # 全部缓存回源客户端都指向隔离实例，认证状态哨兵不得被失效删除。
            for module in (whitelist, branding, mapping):
                # 为 private_redis 替换此处依赖，使测试输入和外部副作用可控
                monkeypatch.setattr(module, "get_redis", AsyncMock(return_value=client))
            # 格式升级不得清除认证、用户限流或供给租约/排队运行状态。
            sentinels = (
                "employee_sso_state:sentinel",
                "employee_sso_ticket:sentinel",
                "gateway:user:7:rpm",
                "gateway:user:7:concurrency",
                "bustoken:supply:slot:{sentinel}:leases",
                "bustoken:supply:wait:{sentinel}:tickets",
            )
            # 逐轮处理 sentinels，使 private_redis 按声明的范围推进
            for key in sentinels:
                # 等待 client.set 完成 private_redis 此阶段的边界操作
                await client.set(key, "unchanged", ex=600)
            # 向调用方逐项交付 client
            yield client
            # 逐轮处理 sentinels，使 private_redis 按声明的范围推进
            for key in sentinels:
                # 核对 client.get、key 满足 private_redis 的预期契约
                assert await client.get(key) == "unchanged"
                # 核对 client.ttl、key 满足 private_redis 的预期契约
                assert 0 < await client.ttl(key) <= 600


async def test_whitelist_old_key_misses_and_database_refills(private_redis, monkeypatch):
    """旧键不得绕过新白名单解释，失效只作用当前格式。"""
    # 旧格式允许全部；当前数据库明确没有生效规则，应产生不同的新快照。
    old_key = f"{whitelist.CACHE_PREFIX}admin_login"
    # 模拟对应缓存随下一补丁发布切换；旧发布键继续由原 TTL 回收。
    monkeypatch.setattr(whitelist, "CACHE_PREFIX", "ip_whitelist:v1.12.7:system:")
    # 等待 private_redis.set 完成 test_whitelist_old_key_misses_and_database_refills 此阶段的边界操作
    await private_redis.set(
        old_key, json.dumps({"rule_exists": True, "allowed_ips": ["0.0.0.0/0"]}), ex=whitelist.CACHE_TTL
    )
    # 核对 whitelist.get_cached_whitelist 满足 whitelist_old_key_misses_and_database_refills 的预期契约
    assert await whitelist.get_cached_whitelist("admin_login") is None
    # 为 whitelist_old_key_misses_and_database_refills 准备 db 场景数据
    db = AsyncMock()
    # 为 whitelist_old_key_misses_and_database_refills 准备 db.execute.return_value 场景数据
    db.execute.return_value = Mock()
    # 为 whitelist_old_key_misses_and_database_refills 准备 db.execute.return_value.scalars.return_value.first.ret… 场景数据
    db.execute.return_value.scalars.return_value.first.return_value = None
    # 核对 SecurityService.check_ip_whitelist、db 满足 whitelist_old_key_misses_and_database_refills 的预期契约
    assert (await SecurityService.check_ip_whitelist(db, "admin_login", "127.0.0.1"))["passed"]
    # 核对 whitelist_old_key_misses_and_database_refills 的调用或失败契约，防止仅返回成功而漏验副作用
    db.execute.assert_awaited_once()
    # 核对 whitelist.get_cached_whitelist 满足 whitelist_old_key_misses_and_database_refills 的预期契约
    assert await whitelist.get_cached_whitelist("admin_login") == {"rule_exists": False, "allowed_ips": []}
    # 新缓存和旧缓存都沿用有界 TTL，格式切换不会把旧数据永久留存。
    assert 0 < await private_redis.ttl(f"{whitelist.CACHE_PREFIX}admin_login") <= whitelist.CACHE_TTL
    # 删当前格式不会扫描或清除旧格式和其他名单类型。
    await whitelist.set_cached_whitelist("proxy_api", [], rule_exists=True)
    # 等待 whitelist.invalidate_whitelist_cache 完成 test_whitelist_old_key_misses_and_database_refills 此阶段的边界操作
    await whitelist.invalidate_whitelist_cache("admin_login")
    # 核对 whitelist.get_cached_whitelist 满足 whitelist_old_key_misses_and_database_refills 的预期契约
    assert await whitelist.get_cached_whitelist("admin_login") is None
    # 核对 whitelist.get_cached_whitelist 满足 whitelist_old_key_misses_and_database_refills 的预期契约
    assert await whitelist.get_cached_whitelist("proxy_api") is not None
    # 核对 whitelist.CACHE_TTL、private_redis.ttl、old_key 满足 whitelist_old_key_misses_and_database_refills 的预期契约
    assert 0 < await private_redis.ttl(old_key) <= whitelist.CACHE_TTL


async def test_brand_old_key_misses_and_scope_invalidation(private_redis, monkeypatch):
    """公开入口必须冷读新版本，失效不能删除其他企业或旧格式。"""
    # 平台数据库回源返回默认品牌；旧键刻意含相反名称。
    old_key = f"{branding._CACHE_PREFIX}public:platform"
    # 等待 private_redis.set 完成 test_brand_old_key_misses_and_scope_invalidation 此阶段的边界操作
    await private_redis.set(old_key, json.dumps({"display_name": "old"}), ex=branding.settings.BRAND_CACHE_TTL_SECONDS)
    # 仅新发布键可用于回源，不能复用上一发布的 JSON。
    monkeypatch.setattr(branding, "_CACHE_PREFIX", "branding:v1.12.7:")
    # 为 brand_old_key_misses_and_scope_invalidation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(branding, "platform_profile", AsyncMock(return_value=None))
    # 为 brand_old_key_misses_and_scope_invalidation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(branding, "_active_brand", AsyncMock(return_value=None))
    # 为 brand_old_key_misses_and_scope_invalidation 准备 value 场景数据
    value = await branding.resolve_public_brand(AsyncMock())
    # 核对 value、branding.DEFAULT_BRAND 满足 brand_old_key_misses_and_scope_invalidation 的预期契约
    assert value == branding.DEFAULT_BRAND
    # 核对 brand_old_key_misses_and_scope_invalidation 的调用或失败契约，防止仅返回成功而漏验副作用
    branding.platform_profile.assert_awaited()
    # 核对 private_redis.get、branding._CACHE_PREFIX 满足 brand_old_key_misses_and_scope_invalidation 的预期契约
    assert await private_redis.get(f"{branding._CACHE_PREFIX}public:platform")
    # 写入仍使用配置 TTL，版本切换不改变保留时长。
    assert (
        0
        < await private_redis.ttl(f"{branding._CACHE_PREFIX}public:platform")
        <= branding.settings.BRAND_CACHE_TTL_SECONDS
    )
    # 同一失效函数使用当前键版本，保留另一企业和旧键。
    await branding._cache_set(f"{branding._CACHE_PREFIX}profile:8", {"display_name": "other"})
    # 等待 branding.invalidate_brand_cache 完成 test_brand_old_key_misses_and_scope_invalidation 此阶段的边界操作
    await branding.invalidate_brand_cache(BrandProfile(id=7, brand_slug="seven"))
    # 核对 private_redis.exists、branding._CACHE_PREFIX 满足 brand_old_key_misses_and_scope_invalidation 的预期契约
    assert not await private_redis.exists(f"{branding._CACHE_PREFIX}public:platform")
    # 核对 private_redis.exists、branding._CACHE_PREFIX 满足 brand_old_key_misses_and_scope_invalidation 的预期契约
    assert await private_redis.exists(f"{branding._CACHE_PREFIX}profile:8")
    # 核对 branding.settings.BRAND_CACHE_TTL_SECONDS、private_redis.ttl、old_… 满足 brand_old_key_misses_and_scope_invalidati…
    assert 0 < await private_redis.ttl(old_key) <= branding.settings.BRAND_CACHE_TTL_SECONDS


async def test_mapping_version_and_scope_are_independent(private_redis, monkeypatch):
    """格式提升后回源，不读取旧规则；租户键和载荷校验仍隔离。"""
    # 用合法旧格式值模拟已运行版本，下一版本只能写自己的 rules/fill。
    original = ResponseErrorMapper(7, 11)
    # 为 mapping_version_and_scope_are_independent 准备 old_keys 场景数据
    old_keys = mapping.cache_keys(7, 11)
    # 等待 private_redis.set 完成 test_mapping_version_and_scope_are_independent 此阶段的边界操作
    await private_redis.set(old_keys[0], mapping._encode(original), ex=mapping.EMPTY_TTL_SECONDS)
    # 为 mapping_version_and_scope_are_independent 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setitem(REDIS_CACHE_VERSIONS, "provider_error_mapping", "1.12.7")
    # 上一发布载荷不接受隐式格式转换。
    with pytest.raises(ValueError):
        # 调用 mapping._decode 完成 test_mapping_version_and_scope_are_independent 此阶段的边界操作
        mapping._decode(await private_redis.get(old_keys[0]), (7, 11))
    # 为 mapping_version_and_scope_are_independent 准备 loader 场景数据
    loader = AsyncMock(return_value=original)
    # 为 mapping_version_and_scope_are_independent 准备 cache 场景数据
    cache = mapping.ErrorMappingCache()
    # 核对 original、cache.load、loader 满足 mapping_version_and_scope_are_independent 的预期契约
    assert await cache.load(7, 11, loader) == original
    # 核对 mapping_version_and_scope_are_independent 的调用或失败契约，防止仅返回成功而漏验副作用
    loader.assert_awaited_once_with(7, 11)
    # 为 mapping_version_and_scope_are_independent 准备 new_keys 场景数据
    new_keys = mapping.cache_keys(7, 11)
    # 核对 new_keys、old_keys、private_redis.exists 满足 mapping_version_and_scope_are_independent 的预期契约
    assert new_keys != old_keys and await private_redis.exists(new_keys[0])
    # 空规则回源保留既有短 TTL，不因版本隔离延长缓存。
    assert 0 < await private_redis.ttl(new_keys[0]) <= mapping.EMPTY_TTL_SECONDS
    # 错误租户载荷即使放进匹配键仍必须拒绝，版本键不能替代内容验证。
    with pytest.raises(ValueError):
        # 调用 mapping._decode 完成 test_mapping_version_and_scope_are_independent 此阶段的边界操作
        mapping._decode(await private_redis.get(new_keys[0]), (8, 11))
    # 等待 cache.invalidate 完成 test_mapping_version_and_scope_are_independent 此阶段的边界操作
    await cache.invalidate(7, 11)
    # 核对 private_redis.exists、new_keys 满足 mapping_version_and_scope_are_independent 的预期契约
    assert not await private_redis.exists(new_keys[0])
    # 核对 mapping.EMPTY_TTL_SECONDS、private_redis.ttl、old_keys 满足 mapping_version_and_scope_are_independent 的预期契约
    assert 0 < await private_redis.ttl(old_keys[0]) <= mapping.EMPTY_TTL_SECONDS


async def test_supply_versioned_keys_cold_read_publish_and_invalidate(private_redis, monkeypatch):
    """候选和路由旧格式键不可读，重建与围栏失效使用相同新版键。"""
    # 用当前合法载荷的副本放入旧无版本键，证明不会靠载荷解析碰巧排除。
    store = snapshots.RedisSchedulerSnapshotStore(private_redis)
    # 为 now 捕获时间基准，后续时间比较复用这一时点
    now = datetime.now(UTC)
    # 为 supply_versioned_keys_cold_read_publish_and_invalidate 准备 metadata 场景数据
    metadata = snapshots.SnapshotMetadata(1, 1, 0, now, now + timedelta(minutes=1))
    # 为 supply_versioned_keys_cold_read_publish_and_invalidate 准备 bucket 场景数据
    bucket = snapshots.SnapshotBucket("enterprise:7", 11, "model", 7)
    # 为 supply_versioned_keys_cold_read_publish_and_invalidate 准备 candidate 场景数据
    candidate = snapshots.CandidateSnapshot(bucket, (), metadata)
    # 为 supply_versioned_keys_cold_read_publish_and_invalidate 准备 route 场景数据
    route = snapshots.RouteSnapshot(11, None, metadata)
    # 核对 store.publish_candidates、candidate 满足 supply_versioned_keys_cold_read_publish_and_invalidate 的预期契约
    assert await store.publish_candidates(candidate)
    # 核对 store.publish_route、route 满足 supply_versioned_keys_cold_read_publish_and_invalidate 的预期契约
    assert await store.publish_route(route)
    # 为 supply_versioned_keys_cold_read_publish_and_invalidate 准备 old 场景数据
    old = (store._candidate_key(bucket), store._route_key(11))
    # 为 supply_versioned_keys_cold_read_publish_and_invalidate 准备 previous_payload 场景数据
    previous_payload = snapshots.serialize_candidate_snapshot(candidate)
    # 模拟下一发布同时切换键与载荷格式，旧发布数据不参与新发布读取。
    monkeypatch.setattr(snapshots, "_SNAPSHOT_SCHEMA", "1.12.7")
    # 为 supply_versioned_keys_cold_read_publish_and_invalidate 准备 current 场景数据
    current = (store._candidate_key(bucket), store._route_key(11))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 supply_versioned_keys_cold_read_publish_and_invalidate 通过
    with pytest.raises(ValueError, match="schema"):
        # 调用 snapshots.deserialize_candidate_snapshot 完成 test_supply_versioned_keys_cold_read_publish_and_invalidate 此阶…
        snapshots.deserialize_candidate_snapshot(previous_payload, metadata)
    # 核对 Await.status、snapshots.SnapshotReadStatus.MISS、store.read_candid… 满足 supply_versioned_keys_cold_read_publish_a…
    assert (await store.read_candidates(bucket)).status == snapshots.SnapshotReadStatus.MISS
    # 核对 Await.status、snapshots.SnapshotReadStatus.MISS、store.read_route 满足 supply_versioned_keys_cold_read_publish_and…
    assert (await store.read_route(11)).status == snapshots.SnapshotReadStatus.MISS
    # 核对 store.publish_candidates、candidate 满足 supply_versioned_keys_cold_read_publish_and_invalidate 的预期契约
    assert await store.publish_candidates(candidate)
    # 核对 store.publish_route、route 满足 supply_versioned_keys_cold_read_publish_and_invalidate 的预期契约
    assert await store.publish_route(route)
    # 核对 Await.status、snapshots.SnapshotReadStatus.HIT、store.read_candida… 满足 supply_versioned_keys_cold_read_publish_a…
    assert (await store.read_candidates(bucket)).status == snapshots.SnapshotReadStatus.HIT
    # 为 supply_versioned_keys_cold_read_publish_and_invalidate 准备 other 场景数据
    other = snapshots.SnapshotBucket("enterprise:8", 11, "model", 8)
    # 核对 Await.status、snapshots.SnapshotReadStatus.MISS、store.read_candid… 满足 supply_versioned_keys_cold_read_publish_a…
    assert (await store.read_candidates(other)).status == snapshots.SnapshotReadStatus.MISS
    # 旧发布 TTL 不受影响，新发布仍止于 freshUntil 加原有保留窗口。
    max_ttl = int((metadata.data_fresh_until - now + snapshots._DEFAULT_STALE_RETENTION).total_seconds())
    # 逐轮处理 current、old，使 test_supply_versioned_keys_cold_read_publish_and_invalidate 按声明的范围推进
    for key in current + old:
        # 核对 max_ttl、private_redis.ttl、key 满足 supply_versioned_keys_cold_read_publish_and_invalidate 的预期契约
        assert 0 < await private_redis.ttl(key) <= max_ttl
    # 当前版本定点失效不能误删旧版本，也不影响另一个快照族。
    await store.invalidate_candidates(bucket, expected_fencing_token=1)
    # 核对 Await.status、snapshots.SnapshotReadStatus.HIT、store.read_candida… 满足 supply_versioned_keys_cold_read_publish_a…
    assert (await store.read_candidates(bucket)).status != snapshots.SnapshotReadStatus.HIT
    # 核对 Await.status、snapshots.SnapshotReadStatus.HIT、store.read_route 满足 supply_versioned_keys_cold_read_publish_and_…
    assert (await store.read_route(11)).status == snapshots.SnapshotReadStatus.HIT
    # 核对 all、max_ttl、key、old、private_redis.ttl 满足 supply_versioned_keys_cold_read_publish_and_invalidate 的预期契约
    assert all([0 < await private_redis.ttl(key) <= max_ttl for key in old])
