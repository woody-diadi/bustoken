"""Work-count, isolation and lifecycle regressions for the remaining hot paths."""

# 装配 asyncio 依赖，使 test_remaining_hotpath_categories 使用标准接口完成其职责
import asyncio

# 装配 base64 依赖，使 test_remaining_hotpath_categories 使用标准接口完成其职责
import base64

# 装配 json 依赖，使 test_remaining_hotpath_categories 使用标准接口完成其职责
import json

# 装配 Mock 依赖，使 test_remaining_hotpath_categories 使用标准接口完成其职责
from unittest.mock import Mock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_remaining_hotpath_categories 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select, update

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import runtime

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import usage_aggregation as aggregation

# 复用真实实现 app.domains.credentials.config，避免在本模块复制其规则
from app.domains.credentials.config import load_key_provider_from_env

# 复用真实实现 app.domains.credentials.key_provider，避免在本模块复制其规则
from app.domains.credentials.key_provider import KeyProviderUnavailableError

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity as integrity

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity_verification as verification

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent as Event

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import vault_client

# 复用真实实现 test.unit.test_be08_background_acceptance，避免在本模块复制其规则
from test.unit.test_be08_background_acceptance import usage_record

# 复用真实实现 test.unit.test_content_integrity，避免在本模块复制其规则
from test.unit.test_content_integrity import anchors, append

# 复用真实实现 test.unit.test_content_integrity，避免在本模块复制其规则
from test.unit.test_content_integrity import chain_db as chain_db

# 复用真实实现 test.unit.test_credential_config，避免在本模块复制其规则
from test.unit.test_credential_config import _vault_env

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import source_db as source_db

# 复用真实实现 test.unit.test_quota_source_version_races，避免在本模块复制其规则
from test.unit.test_quota_source_version_races import source_engine as source_engine

# 复用真实实现 test.unit.test_usage_aggregation，避免在本模块复制其规则
from test.unit.test_usage_aggregation import Session


async def test_signed_quantities_are_normalized_once_per_fact(monkeypatch):
    """One reversal sign/conversion serves every dimension without altering projection values."""
    # A fact contributes to daily/hourly/project/user/key, yet each of its seven quantities is read once.
    record = usage_record(1, kind="reversal", project_id=20)
    # 为 signed_quantities_are_normalized_once_per_fact 准备 session 场景数据
    session = Session([record], [(7, 1, "USD", "credit", 3, 9)])
    # 为 signed_quantities_are_normalized_once_per_fact 准备 signed 场景数据
    signed = Mock(wraps=aggregation._signed)
    # 为 signed_quantities_are_normalized_once_per_fact 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(aggregation, "_signed", signed)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 aggregation.rebuild_usage_buckets 完成 test_signed_quantities_are_normalized_once_per_fact 此阶段的边界操作
        await aggregation.rebuild_usage_buckets(
            session, {(7, record.accounted_at.replace(minute=0))}, watermark_at=record.accounted_at
        )
        # 核对 signed.call_count 满足 signed_quantities_are_normalized_once_per_fact 的预期契约
        assert signed.call_count == 7
        # 按此处筛选与映射规则准备 quantities，限定后续处理的数据范围
        quantities = [row for row in session.added if type(row).__name__ != "ActiveSubjectDaily"]
        # 核对 len、quantities 满足 signed_quantities_are_normalized_once_per_fact 的预期契约
        assert len(quantities) == 3
        # 核对 all、row、quantities、row.request_count、row.recognized_base_cost 满足 signed_quantities_are_normalized_once_per…
        assert all(row.request_count == 0 and row.recognized_base_cost == -3 for row in quantities)
        # 核对 row、session.added、type(…).__name__、type 满足 signed_quantities_are_normalized_once_per_fact 的预期契约
        assert not [row for row in session.added if type(row).__name__ == "ActiveSubjectDaily"]
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 session.db.close 的资源收尾，避免 test_signed_quantities_are_normalized_once_per_fact 结束后继续占用该资源
        session.db.close()


async def test_full_history_scalar_verification_preserves_old_tamper_detection(chain_db, monkeypatch, tmp_path):
    """Anchored historical evidence is rehashed, without loading Event ORM instances."""
    # 调用 anchors 完成 test_full_history_scalar_verification_preserves_old_tamper_detection 此阶段的边界操作
    anchors(monkeypatch, tmp_path)
    # 逐轮处理 range，使 test_full_history_scalar_verification_preserves_old_tamper_detection 按声明的范围推进
    for identity in range(1, 4):
        # 等待 append 完成 test_full_history_scalar_verification_preserves_old_tamper_detection 此阶段的边界操作
        await append(chain_db, identity)
    # 等待 verification.run_content_integrity_pass 完成 test_full_history_scalar_verification_preserves_old_tamper_detectio…
    await verification.run_content_integrity_pass()
    # 为 full_history_scalar_verification_preserves_old_tamper_detection 准备 loaded 场景数据
    loaded = []

    # 定义函数 track，接收 instance, _context
    def track(instance, _context):
        # Listen only during verification; appending legitimately locks and hydrates the tail.
        loaded.append(instance.id)

    # 调用 event.listen 完成 test_full_history_scalar_verification_preserves_old_tamper_detection 此阶段的边界操作
    event.listen(Event, "load", track)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 chain_db() 内，退出时交还上下文管理器收尾
        async with chain_db() as session:
            # 保留 result 的实际执行结果，供 full_history_scalar_verification_preserves_old_tamper_detection 核对行为
            result = await verification.verify_chain(session, 7)
            # 核对 result 满足 full_history_scalar_verification_preserves_old_tamper_detection 的预期契约
            assert result["checked"] == 3 and result["status"] == "verified"
            # 核对 loaded 满足 full_history_scalar_verification_preserves_old_tamper_detection 的预期契约
            assert not loaded
            # 核对 any、isinstance、value、Event、session.identity_map.values 满足 full_history_scalar_verification_preserves_o…
            assert not any(isinstance(value, Event) for value in session.identity_map.values())
        # Modify the first already-anchored event, not the tail or current checkpoint.
        async with chain_db.begin() as session:
            # 等待 session.execute 完成 test_full_history_scalar_verification_preserves_old_tamper_detection 此阶段的边界操作
            await session.execute(update(Event).where(Event.id == 1).values(metadata_json={"forged": True}))
        # 把资源使用限定在 chain_db() 内，退出时交还上下文管理器收尾
        async with chain_db() as session:
            # 保留 result 的实际执行结果，供 full_history_scalar_verification_preserves_old_tamper_detection 核对行为
            result = await verification.verify_chain(session, 7)
            # 核对 result 满足 full_history_scalar_verification_preserves_old_tamper_detection 的预期契约
            assert result["checked"] == 3 and result["first_error"] == "event_mismatch:1"
            # 核对 loaded、result 满足 full_history_scalar_verification_preserves_old_tamper_detection 的预期契约
            assert result["status"] == "failed" and not loaded
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 通过 event.remove 维护 test_full_history_scalar_verification_preserves_old_tamper_detection 的阶段集合，使后续成员处理基于最新状态
        event.remove(Event, "load", track)


async def test_scalar_digest_matches_persisted_orm_digest(chain_db):
    """The scalar reader cannot change canonical JSON, timestamps, NULLs or event hash format."""
    # 为 scalar_digest_matches_persisted_orm_digest 准备 original 场景数据
    original = await append(chain_db)
    # 把资源使用限定在 chain_db() 内，退出时交还上下文管理器收尾
    async with chain_db() as session:
        # Select every existing mapped field, including JSON type decoding and UTC date conversion.
        values = (
            (await session.execute(select(*(getattr(Event, c.name) for c in Event.__table__.columns)))).mappings().one()
        )
    # 核对 original.event_hash、integrity.event_digest、values 满足 scalar_digest_matches_persisted_orm_digest 的预期契约
    assert integrity.event_digest(values) == integrity.event_digest(original) == original.event_hash
    # 核对 integrity.record_status、values、original 满足 scalar_digest_matches_persisted_orm_digest 的预期契约
    assert integrity.record_status(values) == integrity.record_status(original)


def test_keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers(monkeypatch):
    """Stable JSON is decoded once; material/active-ID changes and invalid config take effect immediately."""
    # 调用 runtime._parsed_access_peppers.cache_clear 完成 test_keyring_decoding_reuse_is_rotation_aware_and_does_not_share…
    runtime._parsed_access_peppers.cache_clear()
    # 调用 runtime._parsed_fingerprint_keys.cache_clear 完成 test_keyring_decoding_reuse_is_rotation_aware_and_does_not_sha…
    runtime._parsed_fingerprint_keys.cache_clear()
    # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 准备 first 场景数据
    first = base64.b64encode(bytes(range(32))).decode()
    # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 准备 second 场景数据
    second = base64.b64encode(bytes(range(32, 64))).decode()
    # 逐轮处理 此处限定的输入，使 test_keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 按声明的范围推进
    for prefix in ("ACCESS_KEY", "CREDENTIAL_FINGERPRINT"):
        # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 准备 raw_name 场景数据
        raw_name = "ACCESS_KEY_PEPPERS_JSON" if prefix == "ACCESS_KEY" else "CREDENTIAL_FINGERPRINT_KEYS_JSON"
        # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 准备 active_name 场景数据
        active_name = (
            "ACCESS_KEY_ACTIVE_PEPPER_ID" if prefix == "ACCESS_KEY" else "CREDENTIAL_FINGERPRINT_ACTIVE_KEY_ID"
        )
        # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 准备 factory 场景数据
        factory = runtime.AccessKeyKeyring.from_environment if prefix == "ACCESS_KEY" else runtime._fingerprint_keyring
        # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 准备 cache 场景数据
        cache = runtime._parsed_access_peppers if prefix == "ACCESS_KEY" else runtime._parsed_fingerprint_keys
        # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setenv(raw_name, json.dumps({"one": first}))
        # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setenv(active_name, "one")
        # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 准备 (a, b) 场景数据
        a, b = factory(), factory()
        # 核对 a、b、cache.cache_info(…).hits、cache.cache_info 满足 keyring_decoding_reuse_is_rotation_aware_and_does_not_sha…
        assert a is not b and cache.cache_info().hits == 1
        # 依据 prefix 区分处理路径，保证 test_keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 只执行适用分支
        if prefix == "ACCESS_KEY":
            # A request's mutable wrapper must not poison later requests through the decoded cache.
            expected = b.digest("test-key")
            # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 准备 a._keys['one'] 场景数据
            a._keys["one"] = b"c" * 32
            # 核对 expected、factory(…).digest、factory 满足 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrap…
            assert factory().digest("test-key") == expected
        # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setenv(raw_name, json.dumps({"two": second}))
        # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setenv(active_name, "two")
        # 核对 factory(…).active_key_id、factory 满足 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 的…
        assert factory().active_key_id == "two"
        # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setenv(active_name, "one")
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 通过
        with pytest.raises(runtime.DomainRuntimeError):
            # 调用 factory 完成 test_keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 此阶段的边界操作
            factory()
        # 为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setenv(raw_name, "invalid-json")
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 通过
        with pytest.raises(runtime.DomainRuntimeError):
            # 调用 factory 完成 test_keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 此阶段的边界操作
            factory()
        # 调用 cache.cache_clear 完成 test_keyring_decoding_reuse_is_rotation_aware_and_does_not_share_wrappers 此阶段的边界操作
        cache.cache_clear()


@pytest.fixture
def vault_pool(monkeypatch):
    """Replace only the transport, keeping real provider config, headers, cookies and lifespan ownership."""
    # 为 vault_pool 准备 (made, requests) 场景数据
    made, requests = [], []
    # 为 vault_pool 准备 original_create 场景数据
    original_create = vault_client.create_vault_client

    # 定义函数 response，接收 request
    def response(request):
        # A cookie tries to cross credential rotation; the production policy must reject it.
        requests.append(request)
        # 为 response 准备 body 场景数据
        body = {"initialized": True, "sealed": False} if request.url.path.endswith("health") else {"data": {"ok": True}}
        # 将 httpx.Response、body 交还调用方，作为 response 的处理结果
        return httpx.Response(200, json=body, headers={"Set-Cookie": "vault-identity=old; Path=/"})

    # 定义函数 create，接收 verify
    def create(*, verify):
        # 为 create 准备 client 场景数据
        client = original_create(verify=verify, transport=httpx.MockTransport(response))
        # 通过 made.append 维护 create 的阶段集合，使后续成员处理基于最新状态
        made.append((verify, client))
        # 将 client 交还调用方，作为 create 的处理结果
        return client

    # 为 vault_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(vault_client, "create_vault_client", create)
    # 将 made、requests 交还调用方，作为 vault_pool 的处理结果
    return made, requests


async def test_vault_transport_reused_but_rotated_headers_are_not(vault_pool):
    """Two independently constructed providers share connections, never tokens/namespaces/cookies."""
    # 为 vault_transport_reused_but_rotated_headers_are_not 准备 (made, requests) 场景数据
    made, requests = vault_pool
    # 把资源使用限定在 vault_client.vault_http_lifespan() 内，退出时交还上下文管理器收尾
    async with vault_client.vault_http_lifespan():
        # 为 vault_transport_reused_but_rotated_headers_are_not 准备 first 场景数据
        first = load_key_provider_from_env(
            _vault_env(CREDENTIAL_VAULT_TOKEN="first-token", CREDENTIAL_VAULT_NAMESPACE="one")
        )
        # 为 vault_transport_reused_but_rotated_headers_are_not 准备 second 场景数据
        second = load_key_provider_from_env(_vault_env(CREDENTIAL_VAULT_TOKEN="second-token"))
        # 核对 Await.ready、first.health 满足 vault_transport_reused_but_rotated_headers_are_not 的预期契约
        assert (await first.health()).ready
        # 核对 first._post、first._endpoint 满足 vault_transport_reused_but_rotated_headers_are_not 的预期契约
        assert await first._post(first._endpoint("encrypt", "active"), {"test": "one"}) == {"ok": True}
        # 核对 Await.ready、second.health 满足 vault_transport_reused_but_rotated_headers_are_not 的预期契约
        assert (await second.health()).ready
        # 核对 made[索引][索引].is_closed、len、made 满足 vault_transport_reused_but_rotated_headers_are_not 的预期契约
        assert len(made) == 1 and not made[0][1].is_closed
        # 核对 request.headers、requests 满足 vault_transport_reused_but_rotated_headers_are_not 的预期契约
        assert [request.headers["X-Vault-Token"] for request in requests] == [
            "first-token",
            "first-token",
            "second-token",
        ]
        # 核对 requests[索引].headers、requests 满足 vault_transport_reused_but_rotated_headers_are_not 的预期契约
        assert requests[0].headers["X-Vault-Namespace"] == "one"
        # 核对 requests[索引].headers、requests 满足 vault_transport_reused_but_rotated_headers_are_not 的预期契约
        assert "X-Vault-Namespace" not in requests[2].headers
        # 核对 all、request.headers、requests 满足 vault_transport_reused_but_rotated_headers_are_not 的预期契约
        assert all("cookie" not in request.headers for request in requests)
    # 核对 made[索引][索引].is_closed、vault_client._owner、made 满足 vault_transport_reused_but_rotated_headers_are_not 的预期契约
    assert made[0][1].is_closed and vault_client._owner is None
    # A new worker lifecycle must construct a new transport, even on the same event loop.
    async with vault_client.vault_http_lifespan():
        # 核对 Await.ready、second.health 满足 vault_transport_reused_but_rotated_headers_are_not 的预期契约
        assert (await second.health()).ready
    # 核对 all、len、made、client.is_closed、_ 满足 vault_transport_reused_but_rotated_headers_are_not 的预期契约
    assert len(made) == 2 and all(client.is_closed for _, client in made)


async def test_vault_tls_modes_capacity_timeout_cancellation_and_shutdown(vault_pool):
    """TLS policies stay separate; one aggregate bound applies and cancellation cannot leak permits."""
    # 为 vault_tls_modes_capacity_timeout_cancellation_and_shutdown 准备 (made, _) 场景数据
    made, _ = vault_pool
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 vault_tls_modes_capacity_timeout_cancellation_and_shutdown 通过
    with pytest.raises(RuntimeError, match="test exit"):
        # 把资源使用限定在 vault_client.vault_http_lifespan() 内，退出时交还上下文管理器收尾
        async with vault_client.vault_http_lifespan():
            # 把资源使用限定在 vault_client.vault_http_client(verify=True, timeo… 内，退出时交还上下文管理器收尾
            async with vault_client.vault_http_client(verify=True, timeout=1):
                # 此分支无需额外操作，保留合法的空语句体
                pass
            # 把资源使用限定在 vault_client.vault_http_client(verify=False, time… 内，退出时交还上下文管理器收尾
            async with vault_client.vault_http_client(verify=False, timeout=1):
                # 此分支无需额外操作，保留合法的空语句体
                pass
            # 核对 verify、made、_ 满足 vault_tls_modes_capacity_timeout_cancellation_and_shutdown 的预期契约
            assert [verify for verify, _ in made] == [True, False]
            # 为 vault_tls_modes_capacity_timeout_cancellation_and_shutdown 准备 owner 场景数据
            owner = vault_client._owner
            # 逐轮处理 range，使 test_vault_tls_modes_capacity_timeout_cancellation_and_shutdown 按声明的范围推进
            for _ in range(8):
                # 等待 owner.capacity.acquire 完成 test_vault_tls_modes_capacity_timeout_cancellation_and_shutdown 此阶段的边界操作
                await owner.capacity.acquire()
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 为 vault_tls_modes_capacity_timeout_cancellation_and_shutdown 准备 provider 场景数据
                provider = load_key_provider_from_env(_vault_env(CREDENTIAL_VAULT_TIMEOUT_SECONDS="0.1"))
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 vault_tls_modes_capacity_timeout_cancellation_and_shutdown 通过
                with pytest.raises(KeyProviderUnavailableError):
                    # 等待 provider.health 完成 test_vault_tls_modes_capacity_timeout_cancellation_and_shutdown 此阶段的边界操作
                    await provider.health()

                # 定义异步函数 waiting，封装此处处理步骤
                async def waiting():
                    # Cancel while waiting for capacity, before any HTTP request may start.
                    async with vault_client.vault_http_client(verify=True, timeout=30):
                        # 终止 waiting 此条失败路径，将异常交给调用方决定后续处理
                        raise AssertionError("no capacity")

                # 为 vault_tls_modes_capacity_timeout_cancellation_and_shutdown 准备 waiter 场景数据
                waiter = asyncio.create_task(waiting())
                # 等待 asyncio.sleep 完成 test_vault_tls_modes_capacity_timeout_cancellation_and_shutdown 此阶段的边界操作
                await asyncio.sleep(0)
                # 调用 waiter.cancel 完成 test_vault_tls_modes_capacity_timeout_cancellation_and_shutdown 此阶段的边界操作
                waiter.cancel()
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 vault_tls_modes_capacity_timeout_cancellation_and_shutdown 通过
                with pytest.raises(asyncio.CancelledError):
                    # 求值 await waiter
                    await waiter
                # 核对 owner.capacity.locked 满足 vault_tls_modes_capacity_timeout_cancellation_and_shutdown 的预期契约
                assert owner.capacity.locked()
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 逐轮处理 range，使 test_vault_tls_modes_capacity_timeout_cancellation_and_shutdown 按声明的范围推进
                for _ in range(8):
                    # 调用 owner.capacity.release 完成 test_vault_tls_modes_capacity_timeout_cancellation_and_shutdown 此阶段的…
                    owner.capacity.release()
            # 核对 owner.capacity._value 满足 vault_tls_modes_capacity_timeout_cancellation_and_shutdown 的预期契约
            assert owner.capacity._value == 8
            # 终止 test_vault_tls_modes_capacity_timeout_cancellation_and_shutdown 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("test exit")
    # 核对 vault_client._owner、all、client.is_closed、made、_ 满足 vault_tls_modes_capacity_timeout_cancellation_and_shutdown …
    assert vault_client._owner is None and all(client.is_closed for _, client in made)


async def test_vault_standalone_closes_transport(vault_pool):
    """Commands outside API/Poller lifetime keep bounded ephemeral ownership."""
    # 为 vault_standalone_closes_transport 准备 (made, _) 场景数据
    made, _ = vault_pool
    # 为 vault_standalone_closes_transport 准备 provider 场景数据
    provider = load_key_provider_from_env(_vault_env())
    # 等待 provider.health 完成 test_vault_standalone_closes_transport 此阶段的边界操作
    await provider.health()
    # 核对 made[索引][索引].is_closed、len、made 满足 vault_standalone_closes_transport 的预期契约
    assert len(made) == 1 and made[0][1].is_closed
