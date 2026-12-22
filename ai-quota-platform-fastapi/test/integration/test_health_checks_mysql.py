"""R04 acceptance with owned MySQL/Redis processes and shared task records."""

# 所有服务均由测试创建在临时目录，控制故障只作用于本测试的进程或会话。
from __future__ import annotations

# 装配 asyncio 依赖，使 test_health_checks_mysql 使用标准接口完成其职责
import asyncio

# 装配 timedelta 依赖，使 test_health_checks_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 json 依赖，使 test_health_checks_mysql 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_health_checks_mysql 使用标准接口完成其职责
from pathlib import Path

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_health_checks_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, text, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 装配 bootstrap, main 依赖，使 test_health_checks_mysql 使用标准接口完成其职责
from app import bootstrap, main

# 复用真实实现 app.background，避免在本模块复制其规则
from app.background import claims, status

# 复用真实实现 app.background，避免在本模块复制其规则
from app.background import health as background_health

# 复用真实实现 app.background.registry，避免在本模块复制其规则
from app.background.registry import Job

# 复用真实实现 app.background.results，避免在本模块复制其规则
from app.background.results import PassCounts

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.platform.models.background_task，避免在本模块复制其规则
from app.domains.platform.models.background_task import BackgroundTaskRun

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import redis_client

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import schema_snapshot, temporary_release_schema

# 复用真实实现 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import owned_mysql

# 复用真实实现 test.support.redis_server，避免在本模块复制其规则
from test.support.redis_server import owned_redis


# 真实服务验收与单元测试分组，便于按依赖选择执行。
pytestmark = pytest.mark.integration


def test_real_dependency_recovery_and_readonly_poller_health(monkeypatch: pytest.MonkeyPatch) -> None:
    """API health follows real dependency failures while Poller diagnostics never write."""
    # MySQL 身份先由已有夹具核对 datadir；仅将当前测试中的配置映射到该端点。
    monkeypatch.setenv("R04_TEST_MYSQL_PASSWORD", "")
    # 把资源使用限定在 owned_mysql('R04_TEST_MYSQL_PASSWORD'), owned_redis() 内，退出时交还上下文管理器收尾
    with owned_mysql("R04_TEST_MYSQL_PASSWORD") as mysql, owned_redis() as cache:
        # 逐轮处理 Dict.items、mysql.host、mysql.port、mysql.user、cache.port，使 test_real_dependency_recovery_and_readonly_poll…
        for name, value in {
            "MYSQL_HOST": mysql.host,
            "MYSQL_PORT": mysql.port,
            "MYSQL_USER": mysql.user,
            "MYSQL_PASSWORD": "",
            "REDIS_HOST": "127.0.0.1",
            "REDIS_PORT": cache.port,
            "REDIS_PASSWORD": cache.password,
            "HEALTH_CHECK_CACHE_SECONDS": 0,
            "HEALTH_CHECK_TIMEOUT_SECONDS": 0.3,
            "DEBUG": True,
        }.items():
            # 为 real_dependency_recovery_and_readonly_poller_health 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(settings, name, value)
        # 保留外部原缓存对象；测试只创建并清理自己的 Redis 池。
        for name, value in {
            "_redis_pool": None,
            "_connection_pool": None,
            "_last_reconnect_attempt": 0,
            "_reconnect_interval": 0,
        }.items():
            # 为 real_dependency_recovery_and_readonly_poller_health 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(redis_client, name, value)
        # 把资源使用限定在 temporary_release_schema() 内，退出时交还上下文管理器收尾
        with temporary_release_schema() as schema:
            # 为 real_dependency_recovery_and_readonly_poller_health 准备 url 场景数据
            url = URL.create(
                "mysql+aiomysql", username=mysql.user, password="", host=mysql.host, port=mysql.port, database=schema
            )

            async def exercise() -> None:
                """Exercise the actual lifespan and probes against owned dependencies."""
                # 使用单连接池可稳定重现连接获取超时，并避免碰触其他会话。
                engine = create_async_engine(url, pool_size=1, max_overflow=0, pool_timeout=2)
                # 为 exercise 准备 sessions 场景数据
                sessions = async_sessionmaker(engine, expire_on_commit=False)
                # 为 exercise 替换此处依赖，使测试输入和外部副作用可控
                monkeypatch.setattr(main, "engine", engine)
                # 为 exercise 替换此处依赖，使测试输入和外部副作用可控
                monkeypatch.setattr(bootstrap, "engine", engine)
                # 为 exercise 替换此处依赖，使测试输入和外部副作用可控
                monkeypatch.setattr(claims, "async_session", sessions)
                # 为 exercise 替换此处依赖，使测试输入和外部副作用可控
                monkeypatch.setattr(status, "async_session", sessions)
                # 为 exercise 准备 app 场景数据
                app = main.create_app()
                # 把资源使用限定在 main.lifespan(app) 内，退出时交还上下文管理器收尾
                async with main.lifespan(app):
                    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=app), base_url="http://test"
                    ) as client:
                        # 核对 Await.status_code、client.get 满足 exercise 的预期契约
                        assert (await client.get("/health/ready")).status_code == 200
                        # 持有唯一真实连接模拟连接池不可用：就绪超时且无额外溢出连接。
                        async with engine.connect():
                            # 保留 response 的实际执行结果，供 exercise 核对行为
                            response = await client.get("/health/ready")
                            # 核对 response.status_code、response.json 满足 exercise 的预期契约
                            assert response.status_code == 503 and response.json()["data"]["database"] == "timeout"
                            # 核对 Await.status_code、client.get 满足 exercise 的预期契约
                            assert (await client.get("/health/live")).status_code == 200
                        # 核对 Await.status_code、client.get 满足 exercise 的预期契约
                        assert (await client.get("/api/v1/health")).status_code == 404
                        # 真正停掉、重启本测试 Redis，再通过真实客户端恢复检查。
                        cache.stop()
                        # 核对 Await.status_code、client.get 满足 exercise 的预期契约
                        assert (await client.get("/health/ready")).status_code == 503
                        # 核对 Await.status_code、client.get 满足 exercise 的预期契约
                        assert (await client.get("/health/live")).status_code == 200
                        # 调用 cache.start 完成 exercise 此阶段的边界操作
                        cache.start()
                        # 核对 Await.status_code、client.get 满足 exercise 的预期契约
                        assert (await client.get("/health/ready")).status_code == 200

                    # 两个不同 owner 分别完成不同任务，健康读取看共享记录而非当前副本。
                    async def unused() -> None:
                        """Reject business execution from any health-check path."""
                        # 健康读取不得通过实际执行 runner 来制造成功证据。
                        pytest.fail("health check must not run business jobs")

                    # 为 exercise 准备 jobs 场景数据
                    jobs = (Job("r04-first", 10, unused), Job("r04-second", 10, unused))
                    # 逐轮处理 enumerate、jobs，使 exercise 按声明的范围推进
                    for index, job in enumerate(jobs):
                        # 为 exercise 准备 (claim, _) 场景数据
                        claim, _ = await claims.claim_job(
                            job.name, 10, lease_seconds=120, retry_seconds=5, owner=f"replica-{index}"
                        )
                        # 核对 claim 满足 exercise 的预期契约
                        assert claim is not None
                        # 等待 claims.complete_job 完成 exercise 此阶段的边界操作
                        await claims.complete_job(claim, PassCounts())
                    # 为 exercise 准备 before 场景数据
                    before = schema_snapshot(schema)
                    # 为 exercise 准备 healthy 场景数据
                    healthy = await background_health.read_poller_health(jobs, config=settings)
                    # 核对 healthy、len 满足 exercise 的预期契约
                    assert healthy["healthy"] and len(healthy["jobs"]) == 2
                    # 核对 before、schema_snapshot、schema 满足 exercise 的预期契约
                    assert schema_snapshot(schema) == before
                    # 使用数据库时钟制造过期租约与持久失败，确认核验不修复、不续租。
                    async with sessions.begin() as db:
                        # 为 exercise 准备 now 场景数据
                        now = await db.scalar(text("SELECT UTC_TIMESTAMP(6)"))
                        # 为 exercise 准备 row 场景数据
                        row = await db.scalar(
                            select(BackgroundTaskRun).where(BackgroundTaskRun.task_name == "r04-first")
                        )
                        # 核对 row 满足 exercise 的预期契约
                        assert row is not None
                        # 为 exercise 准备 row.status 场景数据
                        row.status = "running"
                        # 为 exercise 准备 row.claim_token 场景数据
                        row.claim_token = "r04-test-expired-claim"
                        # 为 exercise 准备 row.claim_expires_at 场景数据
                        row.claim_expires_at = now - timedelta(seconds=1)
                        # 等待 db.execute 完成 exercise 此阶段的边界操作
                        await db.execute(
                            update(BackgroundTaskRun)
                            .where(BackgroundTaskRun.idempotency_key == "poller:r04-second")
                            .values(result={"consecutive_failures": 3})
                        )
                    # 为 exercise 准备 before 场景数据
                    before = schema_snapshot(schema)
                    # 为 exercise 准备 failed 场景数据
                    failed = await background_health.read_poller_health(jobs, config=settings)
                    # 核对 failed 满足 exercise 的预期契约
                    assert not failed["healthy"]
                    # 核对 x、failed 满足 exercise 的预期契约
                    assert {x["reason"] for x in failed["jobs"]} == {"lease_expired", "repeated_failures"}
                    # 核对 before、schema_snapshot、schema 满足 exercise 的预期契约
                    assert schema_snapshot(schema) == before
                    # 只保存脱敏验收证据，输出目录由 .gitignore 排除。
                    Path("var").mkdir(exist_ok=True)
                    # 通过 Path(…).write_text 交付 exercise 的输出，使调用方或后续步骤取得结果
                    Path("var/r04-real-health.json").write_text(
                        json.dumps(
                            {
                                "api_dependency_failure_and_recovery": True,
                                "liveness_independent": True,
                                "poller_read_only": True,
                                "shared_owners": True,
                                "unhealthy": failed,
                            },
                            indent=2,
                        ),
                        encoding="utf-8",
                    )
                # 核对 app.state.readiness.phase 满足 exercise 的预期契约
                assert app.state.readiness.phase == "stopping"

            # 调用 asyncio.run 完成 test_real_dependency_recovery_and_readonly_poller_health 此阶段的边界操作
            asyncio.run(exercise())
