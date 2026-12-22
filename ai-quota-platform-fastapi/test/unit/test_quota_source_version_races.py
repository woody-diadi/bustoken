"""CR-06: saved-source tests may update only the configuration they actually tested."""

# Independent sessions and event barriers exercise real writes without using business data or HTTP.
import asyncio

# 装配 AsyncIterator 依赖，使 test_quota_source_version_races 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 replace 依赖，使 test_quota_source_version_races 使用标准接口完成其职责
from dataclasses import replace

# 装配 json 依赖，使 test_quota_source_version_races 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_quota_source_version_races 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_quota_source_version_races 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_quota_source_version_races 使用标准接口完成其职责
from typing import Any

# Keep the production routes, runtime, ORM constraints and transaction boundaries in these tests.
from fastapi.responses import JSONResponse

# 装配 pytest 依赖，使 test_quota_source_version_races 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountQuotaPollState, Provider, ProviderAccount, ProviderQuotaSource

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import worker

# 复用真实实现 app.domains.supply.quota_runtime.fakes，避免在本模块复制其规则
from app.domains.supply.quota_runtime.fakes import FakeQuotaTransport, StaticHostResolver, fake_quota_response

# 复用真实实现 app.domains.supply.quota_runtime.source，避免在本模块复制其规则
from app.domains.supply.quota_runtime.source import QuotaSourceValidator

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import request, user


@pytest.fixture
async def source_engine(tmp_path: Path) -> AsyncIterator[AsyncEngine]:
    """Create SQLite tables; the integration module replaces only this database fixture."""
    # SQLite proves persisted version conditions, not MySQL lock or foreign-key semantics.
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'source-races.sqlite'}")

    @event.listens_for(engine.sync_engine, "connect")
    def register_functions(connection: Any, _record: Any) -> None:
        """Retain production CHECK expressions when using SQLite."""
        # Shims preserve model constraints instead of deleting them for the fixture.
        connection.create_function("CHAR_LENGTH", 1, lambda value: len(value) if value is not None else None)
        # 调用 connection.create_function 完成 register_functions 此阶段的边界操作
        connection.create_function("CONCAT", -1, lambda *values: "".join(str(value) for value in values))

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 connection.run_sync 完成 source_engine 此阶段的边界操作
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync,
                    tables=[
                        Enterprise.__table__,
                        Provider.__table__,
                        ProviderAccount.__table__,
                        ProviderQuotaSource.__table__,
                        AccountQuotaPollState.__table__,
                    ],
                )
            )
        # 向调用方逐项交付 engine
        yield engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Release all SQLite handles even when a deliberately failing race assertion interrupts a test.
        await engine.dispose()


@pytest.fixture
async def source_db(
    source_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Seed identical synthetic sources for SQLite and full-release MySQL regressions."""
    # Both API sessions and the runtime's independent read use the same disposable database.
    factory = async_sessionmaker(source_engine, expire_on_commit=False)
    # 为 source_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(worker, "async_session", factory)
    # 为 source_db 准备 validator 场景数据
    validator = QuotaSourceValidator(StaticHostResolver({"quota.example.test": ("8.8.8.8",)}))
    # 为 source_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api, "_quota_source_validator", lambda: validator)
    # 为 source_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(worker, "_source_validator", lambda _transport: validator)
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as session:
        # Flush parents first so the same seed also satisfies actual MySQL foreign keys.
        session.add(Enterprise(id=7, name="Race tenant", code="race-tenant"))
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await session.flush()
        # 通过 session.add 维护 source_db 的阶段集合，使后续成员处理基于最新状态
        session.add(
            Provider(
                id=7,
                enterprise_id=7,
                scope="enterprise",
                scope_key="enterprise:7",
                code="race-provider",
                name="Race provider",
                api_base_url="https://quota.example.test",
                provider_type="custom",
            )
        )
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await session.flush()
        # No credentials or live provider bindings are required for an auth-free quota query.
        session.add(
            ProviderAccount(
                id=41,
                enterprise_id=7,
                scope="enterprise",
                scope_key="enterprise:7",
                provider_id=7,
                provider_scope_key="enterprise:7",
                account_label="Race account",
                availability_mode="prepaid_balance",
                auth_scheme="none",
                unknown_usage_policy_version="v1",
            )
        )
        # 通过 session.add 维护 source_db 的阶段集合，使后续成员处理基于最新状态
        session.add(
            ProviderQuotaSource(
                id=11,
                enterprise_id=7,
                scope="enterprise",
                scope_key="enterprise:7",
                provider_id=7,
                provider_scope_key="enterprise:7",
                name="Race source",
                resource_mode="prepaid_balance",
                acquisition_mode="active_http",
                auth_scheme="none",
                request_config={"method": "GET", "url": "https://quota.example.test/v1", "headers": {}},
                response_mapping={"balance:USD.remaining_value": {"path": "$.remaining"}},
                host_allowlist={"hosts": ["quota.example.test"]},
                enabled=False,
                poll_enabled=False,
                verification_status="untested",
                version=1,
            )
        )
        # 提交事务，使本次数据库变更生效
        await session.commit()
    # 向调用方逐项交付 factory
    yield factory


def _transport(
    monkeypatch: pytest.MonkeyPatch,
    *,
    started: asyncio.Event | None = None,
    gate: asyncio.Event | None = None,
    status_code: int = 200,
) -> FakeQuotaTransport:
    """Keep real request parsing and result versions while replacing network I/O."""
    # A plain successful balance response contains no credentials or production account data.
    transport = FakeQuotaTransport(
        [fake_quota_response({"remaining": 100}, status_code=status_code)], started=started, gate=gate
    )
    # 为 _transport 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(worker, "_transport", lambda: transport)
    # 将 transport 交还调用方，作为 _transport 的处理结果
    return transport


async def _trial(factory: async_sessionmaker[AsyncSession], *, enable: bool = True, owner: int = 7) -> JSONResponse:
    """Invoke the real route with an independently owned request session."""
    # Session lifetime matches an HTTP request; production commit and rollback remain in control.
    async with factory() as session:
        # 将 api.test_saved_quota_source、session、request、owner、ena… 交还调用方，作为 _trial 的处理结果
        return await api.test_saved_quota_source(
            11,
            request(),
            {"enterprise_id": owner, "account_id": 41, "enable": enable},
            session,
            user("enterprise_owner", enterprise_id=owner),
        )


async def _edit(factory: async_sessionmaker[AsyncSession], changes: dict[str, Any]) -> JSONResponse:
    """Commit edits through the production API, not direct fixture mutation."""
    # A separate identity map is essential: stale editor objects must not see the trial's new version.
    async with factory() as session:
        # 将 api.update_quota_source、session、request、changes、user 交还调用方，作为 _edit 的处理结果
        return await api.update_quota_source(
            11, request(), {"enterprise_id": 7, **changes}, session, user("enterprise_owner")
        )


async def _read_source(factory: async_sessionmaker[AsyncSession]) -> ProviderQuotaSource:
    """Read the committed outcome through a fresh session."""
    # Detached, fully loaded columns cannot accidentally assert against the request's dirty objects.
    async with factory() as session:
        # 为 _read_source 准备 source 场景数据
        source = await session.scalar(select(ProviderQuotaSource).where(ProviderQuotaSource.id == 11))
        # 核对 source 满足 _read_source 的预期契约
        assert source is not None
        # 将 source 交还调用方，作为 _read_source 的处理结果
        return source


@pytest.mark.parametrize("enable", [True, False])
@pytest.mark.parametrize("status_code", [200, 503])
async def test_edit_during_trial_rejects_old_success_or_failure(
    source_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch, enable: bool, status_code: int
) -> None:
    """Neither a successful nor a failed v1 observation may verify or invalidate edited v2."""
    # Stop actual runtime execution at the HTTP boundary after it has loaded and frozen v1.
    started, gate = asyncio.Event(), asyncio.Event()
    # 为 edit_during_trial_rejects_old_success_or_failure 准备 transport 场景数据
    transport = _transport(monkeypatch, started=started, gate=gate, status_code=status_code)
    # 把资源使用限定在 asyncio.TaskGroup() 内，退出时交还上下文管理器收尾
    async with asyncio.TaskGroup() as tasks:
        # 为 edit_during_trial_rejects_old_success_or_failure 准备 trial 场景数据
        trial = tasks.create_task(_trial(source_db, enable=enable))
        # 等待 asyncio.wait_for 完成 test_edit_during_trial_rejects_old_success_or_failure 此阶段的边界操作
        await asyncio.wait_for(started.wait(), 5)
        # 为 edit_during_trial_rejects_old_success_or_failure 准备 edited 场景数据
        edited = await _edit(source_db, {"request": {"url": "https://quota.example.test/v2"}})
        # 核对 edited.status_code 满足 edit_during_trial_rejects_old_success_or_failure 的预期契约
        assert edited.status_code == 200
        # 调用 gate.set 完成 test_edit_during_trial_rejects_old_success_or_failure 此阶段的边界操作
        gate.set()
    # Observe committed state after both requests finish, including the untouched test history.
    assert trial.result().status_code == 409
    # 核对 json.loads、trial.result(…).body、trial.result 满足 edit_during_trial_rejects_old_success_or_failure 的预期契约
    assert json.loads(trial.result().body)["data"]["error_code"] == "quota_source_version_conflict"
    # 为 edit_during_trial_rejects_old_success_or_failure 准备 source 场景数据
    source = await _read_source(source_db)
    # 核对 source.request_config 满足 edit_during_trial_rejects_old_success_or_failure 的预期契约
    assert source.request_config["url"] == "https://quota.example.test/v2"
    # 核对 source.version、source.enabled 满足 edit_during_trial_rejects_old_success_or_failure 的预期契约
    assert source.version == 2 and source.enabled is False
    # 核对 source.verification_status、source.verified_at 满足 edit_during_trial_rejects_old_success_or_failure 的预期契约
    assert source.verification_status == "untested" and source.verified_at is None
    # 核对 source.last_tested_at、source.last_test_code 满足 edit_during_trial_rejects_old_success_or_failure 的预期契约
    assert source.last_tested_at is None and source.last_test_code is None
    # 核对 transport.calls[索引].url、len、transport.calls 满足 edit_during_trial_rejects_old_success_or_failure 的预期契约
    assert len(transport.calls) == 1 and transport.calls[0].url == "https://quota.example.test/v1"


@pytest.mark.parametrize("enable", [True, False])
@pytest.mark.parametrize("status_code", [200, 503])
async def test_unchanged_trial_persists_its_own_result(
    source_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch, enable: bool, status_code: int
) -> None:
    """Version protection retains normal success/failure and optional enable behavior."""
    # These trials start from an unverified, disabled source and do not overlap an editor.
    _transport(monkeypatch, status_code=status_code)
    # 保留 response 的实际执行结果，供 unchanged_trial_persists_its_own_result 核对行为
    response = await _trial(source_db, enable=enable)
    # 核对 response.status_code 满足 unchanged_trial_persists_its_own_result 的预期契约
    assert response.status_code == 200
    # 为 unchanged_trial_persists_its_own_result 准备 succeeded 场景数据
    succeeded = status_code == 200
    # 核对 succeeded、json.loads、response.body 满足 unchanged_trial_persists_its_own_result 的预期契约
    assert json.loads(response.body)["data"]["succeeded"] is succeeded
    # 为 unchanged_trial_persists_its_own_result 准备 source 场景数据
    source = await _read_source(source_db)
    # 核对 source.version 满足 unchanged_trial_persists_its_own_result 的预期契约
    assert source.version == 2
    # 核对 source.enabled、succeeded、enable 满足 unchanged_trial_persists_its_own_result 的预期契约
    assert source.enabled is (succeeded and enable)
    # 核对 source.verification_status、succeeded 满足 unchanged_trial_persists_its_own_result 的预期契约
    assert source.verification_status == ("verified" if succeeded else "failed")
    # 核对 succeeded、source.verified_at 满足 unchanged_trial_persists_its_own_result 的预期契约
    assert (source.verified_at is not None) is succeeded
    # 核对 source.last_tested_at、source.last_test_code 满足 unchanged_trial_persists_its_own_result 的预期契约
    assert source.last_tested_at is not None and source.last_test_code is not None


@pytest.mark.parametrize("make_default", [False, True])
async def test_stale_editor_preserves_trial_and_defaults(
    source_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch, make_default: bool
) -> None:
    """A stale editor cannot reuse old ORM dirty-state decisions after a trial has committed."""
    # A sibling default exposes accidental autoflush of related rows before the source version check.
    async with source_db() as session:
        # 为 stale_editor_preserves_trial_and_defaults 准备 source 场景数据
        source = await session.get(ProviderQuotaSource, 11)
        # 核对 source 满足 stale_editor_preserves_trial_and_defaults 的预期契约
        assert source is not None
        # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
        values = {column.name: getattr(source, column.name) for column in source.__table__.columns}
        # 通过 values.update 维护 test_stale_editor_preserves_trial_and_defaults 的阶段集合，使后续成员处理基于最新状态
        values.update(id=12, name="Existing default", is_default=True)
        # 通过 session.add 维护 test_stale_editor_preserves_trial_and_defaults 的阶段集合，使后续成员处理基于最新状态
        session.add(ProviderQuotaSource(**values))
        # 提交事务，使本次数据库变更生效
        await session.commit()
    # 为 stale_editor_preserves_trial_and_defaults 准备 (started, gate) 场景数据
    started, gate = asyncio.Event(), asyncio.Event()
    # 为 stale_editor_preserves_trial_and_defaults 准备 validator 场景数据
    validator = api._quota_source_validator()

    async def validate_after_trial(definition: Any) -> Any:
        """Pause the real editor after its initial read but before applying its changes."""
        # Only the API validator pauses; the runtime keeps its own unblocked validator.
        started.set()
        # 等待 gate.wait 完成 validate_after_trial 此阶段的边界操作
        await gate.wait()
        # 将 validator.validate、definition 交还调用方，作为 validate_after_trial 的处理结果
        return await validator.validate(definition)

    # 为 stale_editor_preserves_trial_and_defaults 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api, "_quota_source_validator", lambda: SimpleNamespace(validate=validate_after_trial))
    # 调用 _transport 完成 test_stale_editor_preserves_trial_and_defaults 此阶段的边界操作
    _transport(monkeypatch)
    # 把资源使用限定在 asyncio.TaskGroup() 内，退出时交还上下文管理器收尾
    async with asyncio.TaskGroup() as tasks:
        # 为 stale_editor_preserves_trial_and_defaults 准备 editor 场景数据
        editor = tasks.create_task(
            _edit(
                source_db,
                {
                    "request": {"url": "https://quota.example.test/v2"},
                    "is_default": make_default,
                },
            )
        )
        # 等待 asyncio.wait_for 完成 test_stale_editor_preserves_trial_and_defaults 此阶段的边界操作
        await asyncio.wait_for(started.wait(), 5)
        # 核对 Await.status_code、_trial、source_db 满足 stale_editor_preserves_trial_and_defaults 的预期契约
        assert (await _trial(source_db)).status_code == 200
        # 调用 gate.set 完成 test_stale_editor_preserves_trial_and_defaults 此阶段的边界操作
        gate.set()
    # The stale editor rolls back both its own definition and any sibling default changes.
    assert editor.result().status_code == 409
    # 为 stale_editor_preserves_trial_and_defaults 准备 source 场景数据
    source = await _read_source(source_db)
    # 核对 source.version、source.request_config[索引].endswith、source.request… 满足 stale_editor_preserves_trial_and_defaults…
    assert source.version == 2 and source.request_config["url"].endswith("/v1")
    # 核对 source.verification_status、source.enabled 满足 stale_editor_preserves_trial_and_defaults 的预期契约
    assert source.verification_status == "verified" and source.enabled is True
    # 核对 source.is_default 满足 stale_editor_preserves_trial_and_defaults 的预期契约
    assert source.is_default is False
    # 把资源使用限定在 source_db() 内，退出时交还上下文管理器收尾
    async with source_db() as session:
        # 为 stale_editor_preserves_trial_and_defaults 准备 sibling 场景数据
        sibling = await session.get(ProviderQuotaSource, 12)
        # 核对 sibling、sibling.is_default 满足 stale_editor_preserves_trial_and_defaults 的预期契约
        assert sibling is not None and sibling.is_default is True


@pytest.mark.parametrize("mutation", ["edit", "delete"])
async def test_final_read_races(
    source_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    """A Python comparison against the reloaded row alone would still lose this race."""
    # Delay the test route after its final SELECT; its local ORM version will remain stale.
    read_done, gate = asyncio.Event(), asyncio.Event()
    # 为 final_read_races 准备 load 场景数据
    load = api._quota_source
    # 调用 _transport 完成 test_final_read_races 此阶段的边界操作
    _transport(monkeypatch)
    # 把资源使用限定在 source_db() 内，退出时交还上下文管理器收尾
    async with source_db() as trial_session:
        # 为 final_read_races 准备 reads 场景数据
        reads = 0

        async def pause_final_read(db: AsyncSession, source_id: int, owner: int | None) -> ProviderQuotaSource | None:
            """Hold only the test request, never the independent editor."""
            # 复用并允许修改外层函数的状态 reads
            nonlocal reads
            # The first read builds the request; the second read occurs immediately before result persistence.
            row = await load(db, source_id, owner)
            # 依据 db、trial_session 区分处理路径，保证 pause_final_read 只执行适用分支
            if db is trial_session:
                # 推进 reads 的累计状态，让后续判定包含本轮处理结果
                reads += 1
                # 依据 reads 区分处理路径，保证 pause_final_read 只执行适用分支
                if reads == 2:
                    # 调用 read_done.set 完成 pause_final_read 此阶段的边界操作
                    read_done.set()
                    # 等待 gate.wait 完成 pause_final_read 此阶段的边界操作
                    await gate.wait()
            # 将 row 交还调用方，作为 pause_final_read 的处理结果
            return row

        # 为 final_read_races 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(api, "_quota_source", pause_final_read)
        # 把资源使用限定在 asyncio.TaskGroup() 内，退出时交还上下文管理器收尾
        async with asyncio.TaskGroup() as tasks:
            # 为 final_read_races 准备 trial 场景数据
            trial = tasks.create_task(
                api.test_saved_quota_source(
                    11,
                    request(),
                    {"enterprise_id": 7, "account_id": 41, "enable": True},
                    trial_session,
                    user("enterprise_owner"),
                )
            )
            # 等待 asyncio.wait_for 完成 test_final_read_races 此阶段的边界操作
            await asyncio.wait_for(read_done.wait(), 5)
            # 依据 mutation 区分处理路径，保证 test_final_read_races 只执行适用分支
            if mutation == "edit":
                # A stale read cannot observe this committed definition change by itself.
                changed = await _edit(source_db, {"mapping": {"balance:USD.remaining_value": {"path": "$.new"}}})
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # A failed version UPDATE must distinguish a deleted row after ending the old snapshot.
                async with source_db() as session:
                    # 为 final_read_races 准备 changed 场景数据
                    changed = await api.delete_quota_source(11, request(), 7, session, user("enterprise_owner"))
            # 核对 changed.status_code 满足 final_read_races 的预期契约
            assert changed.status_code == 200
            # 调用 gate.set 完成 test_final_read_races 此阶段的边界操作
            gate.set()
    # The conditional UPDATE must inspect the database's current version, not the cached v1 object.
    assert trial.result().status_code == (409 if mutation == "edit" else 404)
    # 依据 mutation 区分处理路径，保证 test_final_read_races 只执行适用分支
    if mutation == "edit":
        # The rejected observation cannot validate or enable the newer mapping.
        source = await _read_source(source_db)
        # 核对 source.version、source.response_mapping 满足 final_read_races 的预期契约
        assert source.version == 2 and source.response_mapping == {"balance:USD.remaining_value": {"path": "$.new"}}
        # 核对 source.verification_status、source.enabled 满足 final_read_races 的预期契约
        assert source.verification_status == "untested" and source.enabled is False
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # No retry or stale identity map may resurrect the deleted configuration.
        async with source_db() as session:
            # 核对 session.get、ProviderQuotaSource 满足 final_read_races 的预期契约
            assert await session.get(ProviderQuotaSource, 11) is None


async def test_change_before_runtime_read_sends_no_request(
    source_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The runtime cannot silently switch to a definition newer than the displayed request summary."""
    # Inject an edit between the API's rollback and the runtime's independent source read.
    runtime_test = api.test_quota_source
    # 为 change_before_runtime_read_sends_no_request 准备 transport 场景数据
    transport = _transport(monkeypatch)

    async def edit_then_test(**kwargs: Any) -> Any:
        """Keep the production runtime after committing a controlled concurrent edit."""
        # 核对 Await.status_code、_edit、source_db 满足 edit_then_test 的预期契约
        assert (await _edit(source_db, {"request": {"url": "https://quota.example.test/v2"}})).status_code == 200
        # 将 runtime_test、kwargs 交还调用方，作为 edit_then_test 的处理结果
        return await runtime_test(**kwargs)

    # 为 change_before_runtime_read_sends_no_request 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api, "test_quota_source", edit_then_test)
    # 保留 response 的实际执行结果，供 change_before_runtime_read_sends_no_request 核对行为
    response = await _trial(source_db)
    # 核对 response.status_code、transport.calls 满足 change_before_runtime_read_sends_no_request 的预期契约
    assert response.status_code == 409 and transport.calls == []
    # 为 change_before_runtime_read_sends_no_request 准备 source 场景数据
    source = await _read_source(source_db)
    # 核对 source.version、source.verification_status 满足 change_before_runtime_read_sends_no_request 的预期契约
    assert source.version == 2 and source.verification_status == "untested"


@pytest.mark.parametrize("first_status", [200, 503])
async def test_first_completed_trial_wins(
    source_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch, first_status: int
) -> None:
    """An older in-flight observation cannot reverse a newer saved verification result."""
    # Independent HTTP barriers impose completion order without sleeps or replacing transaction code.
    first_started, second_started, first_gate, second_gate = (asyncio.Event() for _ in range(4))
    # 为 first_completed_trial_wins 准备 transports 场景数据
    transports = iter(
        [
            FakeQuotaTransport(
                [fake_quota_response({"remaining": 100}, status_code=first_status)],
                started=first_started,
                gate=first_gate,
            ),
            FakeQuotaTransport(
                [fake_quota_response({"remaining": 100}, status_code=503 if first_status == 200 else 200)],
                started=second_started,
                gate=second_gate,
            ),
        ]
    )
    # 为 first_completed_trial_wins 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(worker, "_transport", lambda: next(transports))
    # 把资源使用限定在 asyncio.TaskGroup() 内，退出时交还上下文管理器收尾
    async with asyncio.TaskGroup() as tasks:
        # 为 first_completed_trial_wins 准备 first 场景数据
        first = tasks.create_task(_trial(source_db))
        # 等待 asyncio.wait_for 完成 test_first_completed_trial_wins 此阶段的边界操作
        await asyncio.wait_for(first_started.wait(), 5)
        # 为 first_completed_trial_wins 准备 second 场景数据
        second = tasks.create_task(_trial(source_db))
        # 等待 asyncio.wait_for 完成 test_first_completed_trial_wins 此阶段的边界操作
        await asyncio.wait_for(second_started.wait(), 5)
        # 调用 first_gate.set 完成 test_first_completed_trial_wins 此阶段的边界操作
        first_gate.set()
        # 核对 Await.status_code、asyncio.wait_for、asyncio.shield、first 满足 first_completed_trial_wins 的预期契约
        assert (await asyncio.wait_for(asyncio.shield(first), 5)).status_code == 200
        # 调用 second_gate.set 完成 test_first_completed_trial_wins 此阶段的边界操作
        second_gate.set()
    # The second observation must neither clear successful verification nor promote a failed first result.
    assert second.result().status_code == 409
    # 为 first_completed_trial_wins 准备 source 场景数据
    source = await _read_source(source_db)
    # 核对 source.version 满足 first_completed_trial_wins 的预期契约
    assert source.version == 2
    # 核对 source.verification_status、first_status 满足 first_completed_trial_wins 的预期契约
    assert source.verification_status == ("verified" if first_status == 200 else "failed")
    # 核对 source.enabled、first_status 满足 first_completed_trial_wins 的预期契约
    assert source.enabled is (first_status == 200)


async def test_delete_during_trial_returns_not_found(
    source_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Deleting an unused source during a slow test must not assert or resurrect it."""
    # Use the real delete route so reference checks and the commit boundary remain covered.
    started, gate = asyncio.Event(), asyncio.Event()
    # 调用 _transport 完成 test_delete_during_trial_returns_not_found 此阶段的边界操作
    _transport(monkeypatch, started=started, gate=gate)
    # 把资源使用限定在 asyncio.TaskGroup() 内，退出时交还上下文管理器收尾
    async with asyncio.TaskGroup() as tasks:
        # 为 delete_during_trial_returns_not_found 准备 trial 场景数据
        trial = tasks.create_task(_trial(source_db))
        # 等待 asyncio.wait_for 完成 test_delete_during_trial_returns_not_found 此阶段的边界操作
        await asyncio.wait_for(started.wait(), 5)
        # 把资源使用限定在 source_db() 内，退出时交还上下文管理器收尾
        async with source_db() as session:
            # 为 delete_during_trial_returns_not_found 准备 deleted 场景数据
            deleted = await api.delete_quota_source(11, request(), 7, session, user("enterprise_owner"))
            # 核对 deleted.status_code 满足 delete_during_trial_returns_not_found 的预期契约
            assert deleted.status_code == 200
        # 调用 gate.set 完成 test_delete_during_trial_returns_not_found 此阶段的边界操作
        gate.set()
    # 核对 trial.result(…).status_code、trial.result 满足 delete_during_trial_returns_not_found 的预期契约
    assert trial.result().status_code == 404
    # 把资源使用限定在 source_db() 内，退出时交还上下文管理器收尾
    async with source_db() as session:
        # 核对 session.get、ProviderQuotaSource 满足 delete_during_trial_returns_not_found 的预期契约
        assert await session.get(ProviderQuotaSource, 11) is None


async def test_disable_during_trial_prevents_automatic_reenable(
    source_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    """An explicit disable intent also advances the version even when the definition is unchanged."""
    # The source is initially disabled; reasserting that intent still cancels an earlier enable-after-test.
    started, gate = asyncio.Event(), asyncio.Event()
    # 调用 _transport 完成 test_disable_during_trial_prevents_automatic_reenable 此阶段的边界操作
    _transport(monkeypatch, started=started, gate=gate)
    # 把资源使用限定在 asyncio.TaskGroup() 内，退出时交还上下文管理器收尾
    async with asyncio.TaskGroup() as tasks:
        # 为 disable_during_trial_prevents_automatic_reenable 准备 trial 场景数据
        trial = tasks.create_task(_trial(source_db))
        # 等待 asyncio.wait_for 完成 test_disable_during_trial_prevents_automatic_reenable 此阶段的边界操作
        await asyncio.wait_for(started.wait(), 5)
        # 核对 Await.status_code、_edit、source_db 满足 disable_during_trial_prevents_automatic_reenable 的预期契约
        assert (await _edit(source_db, {"enabled": False})).status_code == 200
        # 调用 gate.set 完成 test_disable_during_trial_prevents_automatic_reenable 此阶段的边界操作
        gate.set()
    # 核对 trial.result(…).status_code、trial.result 满足 disable_during_trial_prevents_automatic_reenable 的预期契约
    assert trial.result().status_code == 409
    # 为 disable_during_trial_prevents_automatic_reenable 准备 source 场景数据
    source = await _read_source(source_db)
    # 核对 source.enabled、source.version、source.verified_at 满足 disable_during_trial_prevents_automatic_reenable 的预期契约
    assert source.enabled is False and source.version == 2 and source.verified_at is None


async def test_wrong_result_version_and_other_tenant_do_not_write(
    source_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Protect the result contract and tenant predicate before writing verification metadata."""
    # A wrong tenant must be rejected before any transport is allocated.
    transport = _transport(monkeypatch)
    # 核对 Await.status_code、_trial、source_db 满足 wrong_result_version_and_other_tenant_do_not_write 的预期契约
    assert (await _trial(source_db, owner=8)).status_code == 404
    # 核对 transport.calls 满足 wrong_result_version_and_other_tenant_do_not_write 的预期契约
    assert transport.calls == []
    # 为 wrong_result_version_and_other_tenant_do_not_write 准备 runtime_test 场景数据
    runtime_test = api.test_quota_source

    async def mismatched_result(**kwargs: Any) -> Any:
        """Return a valid observation with an intentionally different configuration version."""
        # Only the result identity is corrupted; the request and runtime parsing remain real.
        result = await runtime_test(**kwargs)
        # 将 replace、result 交还调用方，作为 mismatched_result 的处理结果
        return replace(result, source_version="v999")

    # 为 wrong_result_version_and_other_tenant_do_not_write 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api, "test_quota_source", mismatched_result)
    # 核对 Await.status_code、_trial、source_db 满足 wrong_result_version_and_other_tenant_do_not_write 的预期契约
    assert (await _trial(source_db)).status_code == 409
    # 为 wrong_result_version_and_other_tenant_do_not_write 准备 source 场景数据
    source = await _read_source(source_db)
    # 核对 source.version、source.verified_at、source.enabled 满足 wrong_result_version_and_other_tenant_do_not_write 的预期契约
    assert source.version == 1 and source.verified_at is None and source.enabled is False


async def test_edit_failure_rolls_back_version_and_definition(
    source_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reserved version is not independently committed when later edit work fails."""

    # Inject failure after the conditional UPDATE but before the route commits its definition.
    async def fail_poll_sync(*_args: Any, **_kwargs: Any) -> None:
        """Stop the editor after its version guard has acquired the row."""
        # 终止 fail_poll_sync 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("injected_poll_sync_failure")

    # 为 edit_failure_rolls_back_version_and_definition 准备 changes 场景数据
    changes = {"request": {"url": "https://quota.example.test/v2"}}
    # 把资源使用限定在 monkeypatch.context() 内，退出时交还上下文管理器收尾
    with monkeypatch.context() as patch:
        # 为 edit_failure_rolls_back_version_and_definition 替换此处依赖，使测试输入和外部副作用可控
        patch.setattr(api, "_sync_source_poll_states", fail_poll_sync)
        # 核对 Await.status_code、_edit、source_db、changes 满足 edit_failure_rolls_back_version_and_definition 的预期契约
        assert (await _edit(source_db, changes)).status_code == 400
    # 为 edit_failure_rolls_back_version_and_definition 准备 source 场景数据
    source = await _read_source(source_db)
    # 核对 source.version、source.request_config[索引].endswith、source.request… 满足 edit_failure_rolls_back_version_and_defin…
    assert source.version == 1 and source.request_config["url"].endswith("/v1")
    # A clean retry should consume exactly one version and persist the intended definition.
    assert (await _edit(source_db, changes)).status_code == 200
    # 为 edit_failure_rolls_back_version_and_definition 准备 source 场景数据
    source = await _read_source(source_db)
    # 核对 source.version、source.request_config[索引].endswith、source.request… 满足 edit_failure_rolls_back_version_and_defin…
    assert source.version == 2 and source.request_config["url"].endswith("/v2")


async def test_partial_success_verifies_matching_version(
    source_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep the existing partial-success policy when one reported balance is available."""
    # Two resources with only one supplied upstream make the real parser produce a partial observation.
    assert (
        await _edit(
            source_db,
            {
                "mapping": {
                    "balance:USD.remaining_value": {"path": "$.remaining"},
                    "balance:EUR.remaining_value": {"path": "$.missing"},
                }
            },
        )
    ).status_code == 200
    # 调用 _transport 完成 test_partial_success_verifies_matching_version 此阶段的边界操作
    _transport(monkeypatch)
    # 保留 response 的实际执行结果，供 partial_success_verifies_matching_version 核对行为
    response = await _trial(source_db)
    # 核对 response.status_code、json.loads、response.body 满足 partial_success_verifies_matching_version 的预期契约
    assert response.status_code == 200 and json.loads(response.body)["data"]["status"] == "partial"
    # 为 partial_success_verifies_matching_version 准备 source 场景数据
    source = await _read_source(source_db)
    # 核对 source.version、source.enabled、source.verification_status 满足 partial_success_verifies_matching_version 的预期契约
    assert source.version == 3 and source.enabled is True and source.verification_status == "verified"
