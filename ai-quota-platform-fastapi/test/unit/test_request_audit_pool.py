"""Audit connection reservations, aggregate telemetry and API pool ownership."""

# 配置/启动验证不连接部署数据库；异步计数仅使用临时 SQLite。
import asyncio

# 装配 AsyncIterator 依赖，使 test_request_audit_pool 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 test_request_audit_pool 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 json 依赖，使 test_request_audit_pool 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_request_audit_pool 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_request_audit_pool 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_request_audit_pool 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_request_audit_pool 使用标准接口完成其职责
import sys

# 装配 SimpleNamespace 依赖，使 test_request_audit_pool 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock, Mock 依赖，使 test_request_audit_pool 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 dotenv_values 依赖，使 test_request_audit_pool 使用标准接口完成其职责
from dotenv import dotenv_values

# 装配 pytest 依赖，使 test_request_audit_pool 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import create_async_engine

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.core.resources，避免在本模块复制其规则
from app.core.resources import resource_snapshot


def test_measured_defaults_and_template_reserve_audit_inside_total(monkeypatch: pytest.MonkeyPatch) -> None:
    """The shipped template and absent-env startup use the same measured per-process budgets."""
    # Ignore local operator overrides when checking defaults; never read private .env contents.
    names = (
        "WEB_CONCURRENCY",
        "DB_POOL_SIZE",
        "DB_MAX_OVERFLOW",
        "GATEWAY_DB_POOL_SIZE",
        "GATEWAY_DB_MAX_OVERFLOW",
        "REQUEST_AUDIT_DB_POOL_SIZE",
        "LICENSING_DB_POOL_SIZE",
        "DB_POOL_TIMEOUT",
        "POLLER_DB_POOL_SIZE",
        "POLLER_DB_MAX_OVERFLOW",
        "UPSTREAM_HTTP_MAX_CONNECTIONS",
        "UPSTREAM_HTTP_MAX_KEEPALIVE_CONNECTIONS",
        "UPSTREAM_HTTP_KEEPALIVE_EXPIRY",
        "REQUEST_BODY_MAX_CONCURRENT",
        "REQUEST_BODY_MAX_QUEUED",
        "REQUEST_BODY_QUEUE_TIMEOUT_SECONDS",
        "REQUEST_BODY_TIMEOUT_SECONDS",
        "REQUEST_BODY_MAX_BUFFERED_BYTES",
    )
    # 逐轮处理 names，使 test_measured_defaults_and_template_reserve_audit_inside_total 按声明的范围推进
    for name in names:
        # 为 measured_defaults_and_template_reserve_audit_inside_total 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.delenv(name, raising=False)
    # 为 measured_defaults_and_template_reserve_audit_inside_total 准备 defaults 场景数据
    defaults = Settings(_env_file=None)
    # 为 measured_defaults_and_template_reserve_audit_inside_total 准备 template 场景数据
    template = dotenv_values(Path(__file__).resolve().parents[2] / ".env.example")
    # 为 measured_defaults_and_template_reserve_audit_inside_total 准备 configured 场景数据
    configured = Settings(_env_file=None, **{name: template[name] for name in names})
    # 核对 name、getattr、defaults、names、configured 满足 measured_defaults_and_template_reserve_audit_inside_total 的预期契约
    assert {name: getattr(defaults, name) for name in names} == {name: getattr(configured, name) for name in names}
    # Audit slots must be deducted from the API total; this catches the dangerous 32+8 interpretation.
    for config in (defaults, configured):
        # 为 measured_defaults_and_template_reserve_audit_inside_total 准备 api 场景数据
        api = config.database_pool_budget("gateway", separate_audit=True, separate_licensing=True)
        # 为 measured_defaults_and_template_reserve_audit_inside_total 准备 poller 场景数据
        poller = config.database_pool_budget("poller", separate_audit=True, separate_licensing=True)
        # 核对 api.main_size、api.main_overflow、api.audit_size、api.total 满足 measured_defaults_and_template_reserve_audit_i…
        assert (api.main_size, api.main_overflow, api.audit_size, api.total) == (7, 0, 8, 16)
        # 核对 config.WEB_CONCURRENCY、api.total 满足 measured_defaults_and_template_reserve_audit_inside_total 的预期契约
        assert config.WEB_CONCURRENCY * api.total == 48
        # 核对 poller.main_size、poller.main_overflow、poller.audit_size、poller.t… 满足 measured_defaults_and_template_reserv…
        assert (poller.main_size, poller.main_overflow, poller.audit_size, poller.total) == (5, 4, 0, 10)


@pytest.mark.parametrize("role", ["gateway", "poller"])
@pytest.mark.parametrize(
    "base,overflow,reserved", [(24, 8, 8), (10, 20, 2), (3, 0, 1), (1, 4, 3), (10, 20, 0), (150, 50, 0)]
)
def test_process_pool_budget_and_factory_routing(role: str, base: int, overflow: int, reserved: int) -> None:
    """Real import constructs bounded pools and preserves Poller's single-pool ownership."""
    # 独立解释器避免 reload 改写其他测试的全局 engine；读取池配置不会建立物理连接。
    source = """
import json
from app.core import database

# 读取实际构建的池和工厂，确认专用写入没有回绑到主池。
audit = database.request_audit_engine
print(json.dumps({
    "main_size": database.engine.pool.size(),
    "main_overflow": database.engine.pool._max_overflow,
    "audit_size": audit.pool.size() if audit is not None else 0,
    "audit_overflow": audit.pool._max_overflow if audit is not None else 0,
    "licensing_size": database.licensing_engine.pool.size(),
    "licensing_overflow": database.licensing_engine.pool._max_overflow,
    "licensing_bind": database.async_session.kw["info"]["licensing_session_factory"].kw["bind"] is database.licensing_engine,
    "same_factory": database.request_audit_session is database.async_session,
    "write_bind": database.request_audit_session.kw["bind"] is (audit or database.engine),
    "same_guard": database.request_audit_session.class_ is database.EnterpriseAwareAsyncSession,
    "expire_on_commit": database.request_audit_session.kw["expire_on_commit"],
    "checked_out": database.engine.pool.checkedout(),
}))
"""
    # 为 process_pool_budget_and_factory_routing 准备 environment 场景数据
    environment = {
        **os.environ,
        "BUSTOKEN_PROCESS_ROLE": role,
        "DB_POOL_SIZE": str(base),
        "DB_MAX_OVERFLOW": str(overflow),
        "GATEWAY_DB_POOL_SIZE": str(base),
        "GATEWAY_DB_MAX_OVERFLOW": str(overflow),
        "REQUEST_AUDIT_DB_POOL_SIZE": str(reserved),
        "POLLER_DB_POOL_SIZE": "3",
        "POLLER_DB_MAX_OVERFLOW": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    # 保留 result 的实际执行结果，供 process_pool_budget_and_factory_routing 核对行为
    result = subprocess.run(
        [sys.executable, "-B", "-c", source], capture_output=True, text=True, env=environment, timeout=20, check=True
    )
    # 恢复 values 的结构化输入，后续逻辑只处理解析后的数据形状
    values = json.loads(result.stdout)
    # API 的审计额度从既有上限扣除；后台从不额外创建审计 engine。
    if role == "gateway":
        # 核对 values 满足 process_pool_budget_and_factory_routing 的预期契约
        assert values["main_size"] >= 1
        # 核对 base、overflow、values 满足 process_pool_budget_and_factory_routing 的预期契约
        assert (
            values["main_size"] + values["main_overflow"] + values["audit_size"] + values["licensing_size"]
            == base + overflow
        )
        # 自动模式验证实际工厂容量，显式旧配置仍保留调用者指定值。
        expected = reserved or (10 if base + overflow == 30 else 64)
        # 核对 expected、values 满足 process_pool_budget_and_factory_routing 的预期契约
        assert values["audit_size"] == expected and values["audit_overflow"] == 0
        # 核对 values 满足 process_pool_budget_and_factory_routing 的预期契约
        assert values["same_factory"] is False
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 values 满足 process_pool_budget_and_factory_routing 的预期契约
        assert (values["main_size"], values["main_overflow"], values["audit_size"]) == (3, 0, 0)
        # 核对 values 满足 process_pool_budget_and_factory_routing 的预期契约
        assert values["same_factory"] is True
    # 两种进程都保持租户过滤和显式刷新约定，模块导入不借连接。
    assert values["write_bind"] and values["same_guard"] and values["licensing_bind"]
    # 核对 values 满足 process_pool_budget_and_factory_routing 的预期契约
    assert (values["licensing_size"], values["licensing_overflow"]) == (1, 0)
    # 核对 values 满足 process_pool_budget_and_factory_routing 的预期契约
    assert values["expire_on_commit"] is False and values["checked_out"] == 0


@pytest.mark.parametrize("reserved", [-1, 2, 3])
def test_invalid_audit_reservation_fails_before_startup(reserved: int) -> None:
    """Reject negative and all-consuming explicit audit reservations."""
    # 两个总槽位至少保留一个给主池，错误配置不得留待运行中才暴露。
    with pytest.raises(ValueError, match="REQUEST_AUDIT_DB_POOL_SIZE"):
        # 调用 Settings 完成 test_invalid_audit_reservation_fails_before_startup 此阶段的边界操作
        Settings(_env_file=None, DB_POOL_SIZE=2, DB_MAX_OVERFLOW=0, REQUEST_AUDIT_DB_POOL_SIZE=reserved)


@pytest.mark.parametrize("budget,expected", [(3, 1), (4, 2), (8, 3), (30, 10), (200, 64), (1000, 64)])
def test_automatic_audit_reservation_stays_inside_budget(budget: int, expected: int) -> None:
    """Automatic sizing preserves a business slot and caps audit pressure as budgets grow."""
    # 覆盖小预算边界与客户机预算；资源监控和实际引擎共用同一个解析属性。
    config = Settings(_env_file=None, DB_POOL_SIZE=budget, DB_MAX_OVERFLOW=0, REQUEST_AUDIT_DB_POOL_SIZE=0)
    # 核对 config.request_audit_pool_size、expected 满足 automatic_audit_reservation_stays_inside_budget 的预期契约
    assert config.request_audit_pool_size == expected
    # 核对 config.request_audit_pool_size、budget 满足 automatic_audit_reservation_stays_inside_budget 的预期契约
    assert 1 <= config.request_audit_pool_size < budget


def test_automatic_audit_reservation_rejects_single_slot_budget() -> None:
    """A single connection cannot guarantee independent outer and audit transactions."""
    # 自动模式不能为了通过校验而创建容量为 0 的无限池。
    with pytest.raises(ValueError, match="REQUEST_AUDIT_DB_POOL_SIZE"):
        # 调用 Settings 完成 test_automatic_audit_reservation_rejects_single_slot_budget 此阶段的边界操作
        Settings(_env_file=None, DB_POOL_SIZE=1, DB_MAX_OVERFLOW=0, REQUEST_AUDIT_DB_POOL_SIZE=0)


async def test_resource_snapshot_counts_both_pools_without_sql(tmp_path: Path) -> None:
    """Occupied audit connections remain visible in totals and in their own pool."""
    # 使用两个真实有界池，避免只验证静态配置而漏报运行中的第二条连接。
    main = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'main.sqlite'}", pool_size=1, max_overflow=0)
    # 为 resource_snapshot_counts_both_pools_without_sql 准备 writer 场景数据
    writer = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'audit.sqlite'}", pool_size=1, max_overflow=0)
    # 为 resource_snapshot_counts_both_pools_without_sql 准备 config 场景数据
    config = Settings(
        _env_file=None, DB_POOL_SIZE=3, DB_MAX_OVERFLOW=0,
        GATEWAY_DB_POOL_SIZE=3, GATEWAY_DB_MAX_OVERFLOW=0, REQUEST_AUDIT_DB_POOL_SIZE=1,
    )
    # 为 resource_snapshot_counts_both_pools_without_sql 准备 statements 场景数据
    statements: list[str] = []
    # 逐轮处理 main、writer，使 test_resource_snapshot_counts_both_pools_without_sql 按声明的范围推进
    for engine in (main, writer):
        # 遥测不得通过 SQL 获取状态，尤其不能在池已经占满时再借连接。
        event.listen(engine.sync_engine, "before_cursor_execute", lambda *_args: statements.append("sql"))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 main.connect(), writer.connect() 内，退出时交还上下文管理器收尾
        async with main.connect(), writer.connect():
            # 为 resource_snapshot_counts_both_pools_without_sql 准备 snapshot 场景数据
            snapshot = resource_snapshot("gateway", config, main, request_audit_engine=writer)
            # 核对 snapshot 满足 resource_snapshot_counts_both_pools_without_sql 的预期契约
            assert snapshot["database_pool"]["checked_out"] == 2
            # 核对 snapshot 满足 resource_snapshot_counts_both_pools_without_sql 的预期契约
            assert snapshot["database_pool"]["configured_max"] == 3
            # 核对 snapshot 满足 resource_snapshot_counts_both_pools_without_sql 的预期契约
            assert snapshot["database_pools"]["main"]["checked_out"] == 1
            # 核对 snapshot 满足 resource_snapshot_counts_both_pools_without_sql 的预期契约
            assert snapshot["database_pools"]["request_audit"]["checked_out"] == 1
            # 核对 snapshot 满足 resource_snapshot_counts_both_pools_without_sql 的预期契约
            assert snapshot["database_pools"]["main"]["configured_max"] == 2
            # 核对 snapshot 满足 resource_snapshot_counts_both_pools_without_sql 的预期契约
            assert snapshot["database_pools"]["request_audit"]["configured_max"] == 1
            # 核对 statements 满足 resource_snapshot_counts_both_pools_without_sql 的预期契约
            assert statements == []
        # 真正归还后合计才归零；重复传入同一引擎不得把一个池计两次。
        assert resource_snapshot("gateway", config, main, request_audit_engine=writer)["database_pool"]["checked_out"] == 0
        # 为 resource_snapshot_counts_both_pools_without_sql 准备 same 场景数据
        same = resource_snapshot("gateway", config, main, request_audit_engine=main)
        # 核对 set、same 满足 resource_snapshot_counts_both_pools_without_sql 的预期契约
        assert set(same["database_pools"]) == {"main"}
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 每个测试拥有两个独立引擎，任何断言失败也必须释放它们。
        await writer.dispose()
        # 完成 main.dispose 的资源收尾，避免 test_resource_snapshot_counts_both_pools_without_sql 结束后继续占用该资源
        await main.dispose()


@pytest.mark.parametrize("failure", [None, "schema", "redis", "audit_dispose", "licensing_dispose"])
async def test_api_lifespan_closes_both_pools(failure: str | None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Startup, normal shutdown and cleanup failures all attempt both disposals."""

    # 执行真实组合根，只替换基础设施；不启动业务任务或连接数据库/Redis。
    from app import bootstrap, main

    # 复用真实实现 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import request_audit

    # 复用真实实现 app.utils，避免在本模块复制其规则
    from app.utils import redis_client

    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "PROCESS_ROLE", "gateway")
    # 按此处筛选与映射规则准备 (schema, redis_close, audit_dispose, licensing_dispose…，限定后续处理的数据范围
    schema, redis_close, audit_dispose, licensing_dispose, main_dispose = (AsyncMock() for _ in range(5))
    # 为 api_lifespan_closes_both_pools 准备 operations 场景数据
    operations = {
        "schema": schema,
        "redis": redis_close,
        "audit_dispose": audit_dispose,
        "licensing_dispose": licensing_dispose,
    }
    # 依据 failure 区分处理路径，保证 test_api_lifespan_closes_both_pools 只执行适用分支
    if failure is not None:
        # 为 api_lifespan_closes_both_pools 准备 operations[failure].side_effect 场景数据
        operations[failure].side_effect = RuntimeError("injected cleanup failure")
    # 为 api_lifespan_closes_both_pools 准备 (main_engine, audit_engine) 场景数据
    main_engine, audit_engine = SimpleNamespace(dispose=main_dispose), SimpleNamespace(dispose=audit_dispose)
    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "engine", main_engine)
    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "request_audit_engine", audit_engine)
    # 为 api_lifespan_closes_both_pools 准备 admission_engine 场景数据
    admission_engine = SimpleNamespace(dispose=licensing_dispose)
    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "licensing_engine", admission_engine)
    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "configure_logging", lambda: None)
    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "configure_scheduled_task_logging", lambda **_kwargs: None)
    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "check_startup_dependencies", lambda _logger: None)
    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "validate_production_config", lambda: None)
    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bootstrap, "validate_application_schema", schema)
    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "close_redis", redis_close)
    # Keep a receipt outstanding until shutdown starts; the real lifespan must drain before disposing pools.
    release = asyncio.Event()
    # 为 api_lifespan_closes_both_pools 准备 receipt 场景数据
    receipt = None

    # 定义异步函数 pending_commit，接收 _snapshots
    async def pending_commit(_snapshots: list[dict]) -> None:
        # 等待 release.wait 完成 pending_commit 此阶段的边界操作
        await release.wait()
        # 核对 audit_dispose.await_count、main_dispose.await_count 满足 pending_commit 的预期契约
        assert audit_dispose.await_count == main_dispose.await_count == 0

    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(request_audit, "_persist_batch", pending_commit)

    @asynccontextmanager
    async def monitor(*_args: object, request_audit_engine: object, licensing_engine: object) -> AsyncIterator[None]:
        """Assert that production startup exposes the dedicated pool to telemetry."""
        # 监控必须在任何池被关闭之前退出；传入的正是生命周期拥有的写池。
        assert request_audit_engine is audit_engine and licensing_engine is admission_engine
        # 向调用方逐项交付 空值
        yield
        # 核对 audit_dispose.await_count、main_dispose.await_count 满足 monitor 的预期契约
        assert audit_dispose.await_count == main_dispose.await_count == 0
        # 调用 release.set 完成 monitor 此阶段的边界操作
        release.set()

    # 为 api_lifespan_closes_both_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "monitor_resources", monitor)
    # 为 api_lifespan_closes_both_pools 准备 readiness 场景数据
    readiness = SimpleNamespace(close=AsyncMock(), mark_started=Mock())
    # 为 api_lifespan_closes_both_pools 准备 app 场景数据
    app = SimpleNamespace(state=SimpleNamespace(readiness=readiness))
    # 校验失败和清理失败均向上保留原异常，不能因第二池存在而提前跳过主池释放。
    if failure is None:
        # 把资源使用限定在 main.lifespan(app) 内，退出时交还上下文管理器收尾
        async with main.lifespan(app):
            # 为 api_lifespan_closes_both_pools 准备 receipt 场景数据
            receipt = request_audit._writers[asyncio.get_running_loop()].submit({"id": "a", "sequence": 1})
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 api_lifespan_closes_both_pools 通过
        with pytest.raises(RuntimeError, match="injected cleanup failure"):
            # 把资源使用限定在 main.lifespan(app) 内，退出时交还上下文管理器收尾
            async with main.lifespan(app):
                # 此分支无需额外操作，保留合法的空语句体
                pass
    # 依据 receipt 区分处理路径，保证 test_api_lifespan_closes_both_pools 只执行适用分支
    if receipt is not None:
        # 核对 receipt.done、receipt.exception 满足 api_lifespan_closes_both_pools 的预期契约
        assert receipt.done() and receipt.exception() is None
    # 核对 request_audit._writers、asyncio.get_running_loop 满足 api_lifespan_closes_both_pools 的预期契约
    assert asyncio.get_running_loop() not in request_audit._writers
    # 核对 readiness.close.await_count、redis_close.await_count 满足 api_lifespan_closes_both_pools 的预期契约
    assert readiness.close.await_count == redis_close.await_count == 1
    # 核对 audit_dispose.await_count、licensing_dispose.await_count、main_dis… 满足 api_lifespan_closes_both_pools 的预期契约
    assert audit_dispose.await_count == licensing_dispose.await_count == main_dispose.await_count == 1


async def test_monitor_cancellation_precedes_audit_pool_disposal(monkeypatch: pytest.MonkeyPatch) -> None:
    """The shared collector forwards the audit engine and stops before service cleanup."""

    # 通过真实监控上下文验证新增参数传递，避免只覆盖同步快照而漏掉后台采样接线。
    from app.core import resources

    # 保留 observed 的实际执行结果，供 monitor_cancellation_precedes_audit_pool_disposal 核对行为
    observed = asyncio.Event()
    # 为 monitor_cancellation_precedes_audit_pool_disposal 准备 (main, writer) 场景数据
    main, writer = object(), object()

    def snapshot(*_args: object, request_audit_engine: object, licensing_engine: object) -> dict[str, str]:
        """Observe routing without acquiring infrastructure resources."""
        # 第一个真实采样周期就应包含专用池，不依赖定时等待或统计运气。
        assert request_audit_engine is writer
        # 调用 observed.set 完成 snapshot 此阶段的边界操作
        observed.set()
        # 将 此分支约定的值 交还调用方，作为 snapshot 的处理结果
        return {"event": "sample"}

    # 为 monitor_cancellation_precedes_audit_pool_disposal 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(resources, "resource_snapshot", snapshot)
    # 为 monitor_cancellation_precedes_audit_pool_disposal 准备 config 场景数据
    config = Settings(_env_file=None)
    # 把资源使用限定在 resources.monitor_resources('gateway', config, ma… 内，退出时交还上下文管理器收尾
    async with resources.monitor_resources("gateway", config, main, request_audit_engine=writer):
        # 等待 asyncio.wait_for 完成 test_monitor_cancellation_precedes_audit_pool_disposal 此阶段的边界操作
        await asyncio.wait_for(observed.wait(), 2)
    # 核对 any、task、task.get_name、asyncio.all_tasks 满足 monitor_cancellation_precedes_audit_pool_disposal 的预期契约
    assert not any(task.get_name() == "resources:gateway" for task in asyncio.all_tasks())
