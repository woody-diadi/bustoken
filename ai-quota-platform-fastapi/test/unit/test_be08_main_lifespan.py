"""覆盖测试模块 test be08 main lifespan 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_main_lifespan 的职责、边界和可观察行为。
from __future__ import annotations

# 用隔离目录验证上传文件的落盘与静态访问，不接触现有上传数据。
import json

# 装配 Path 依赖，使 test_be08_main_lifespan 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_be08_main_lifespan 使用标准接口完成其职责
from types import SimpleNamespace

# Inject a cloud pool startup failure without creating any real connections.
from unittest.mock import AsyncMock, Mock

# 通过 ASGI 请求验证实际静态挂载，隔离数据库与 Redis 中间件。
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_be08_main_lifespan 使用标准接口完成其职责
import pytest

# 装配 Starlette 依赖，使 test_be08_main_lifespan 使用标准接口完成其职责
from starlette.applications import Starlette

# 装配 Request 依赖，使 test_be08_main_lifespan 使用标准接口完成其职责
from starlette.requests import Request

# 装配 Mount 依赖，使 test_be08_main_lifespan 使用标准接口完成其职责
from starlette.routing import Mount

# 装配 bootstrap, main 依赖，使 test_be08_main_lifespan 使用标准接口完成其职责
from app import bootstrap, main

# 复用真实实现 app.core.health，避免在本模块复制其规则
from app.core.health import Readiness

# Assert both independent HTTP pools are wired into the actual API lifespan.
from app.utils import content_safety_client, redis_client, upstream_client


# 业务意图：验证 方法 test_lifespan_validates_schema_without_starting_business_workers 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_lifespan_validates_schema_without_starting_business_workers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_lifespan_validates_schema_without_starting_business_workers 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 AsyncMock 获取 validate_schema，供后续业务分支继续处理。
    monkeypatch.setattr(main, "PROCESS_ROLE", "gateway")
    # 为 lifespan_validates_schema_without_starting_business_workers 准备 validate_schema 场景数据
    validate_schema = AsyncMock()
    # 调用 AsyncMock 获取 close_redis，供后续业务分支继续处理。
    close_redis = AsyncMock()
    # 调用 AsyncMock 获取 dispose_engine，供后续业务分支继续处理。
    dispose_engine = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(main.settings, "validate_production_config", lambda: None)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(main, "configure_scheduled_task_logging", lambda **_kwargs: None)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(redis_client, "get_redis", AsyncMock(return_value=object()))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(redis_client, "close_redis", close_redis)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(bootstrap, "validate_application_schema", validate_schema)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(main, "engine", SimpleNamespace(dispose=dispose_engine))

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    readiness = Readiness(AsyncMock(), AsyncMock(), timeout=1, cache_seconds=0)
    # 把资源使用限定在 main.lifespan(SimpleNamespace(state=SimpleNamespa… 内，退出时交还上下文管理器收尾
    async with main.lifespan(SimpleNamespace(state=SimpleNamespace(readiness=readiness))):
        # API 真正进入服务阶段前共享池必须就绪，且退出时由 lifespan 统一关闭。
        client = upstream_client.get_upstream_client()
        # 核对 client.is_closed 满足 lifespan_validates_schema_without_starting_business_workers 的预期契约
        assert not client.is_closed
        # 云检测拥有独立客户端，不能占用模型/SSE 的同一池。
        cloud_client = content_safety_client.get_content_safety_client()
        # 核对 cloud_client、client、cloud_client.is_closed 满足 lifespan_validates_schema_without_starting_business_workers …
        assert cloud_client is not client and not cloud_client.is_closed

    # 正常退出同时关闭两池，并撤销所有借用入口。
    assert client.is_closed
    # 核对 cloud_client.is_closed 满足 lifespan_validates_schema_without_starting_business_workers 的预期契约
    assert cloud_client.is_closed
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 lifespan_validates_schema_without_starting_business_workers 通过
    with pytest.raises(RuntimeError, match="outside"):
        # 调用 content_safety_client.get_content_safety_client 完成 test_lifespan_validates_schema_without_starting_busines…
        content_safety_client.get_content_safety_client()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 lifespan_validates_schema_without_starting_business_workers 通过
    with pytest.raises(RuntimeError, match="outside"):
        # 调用 upstream_client.get_upstream_client 完成 test_lifespan_validates_schema_without_starting_business_workers 此阶…
        upstream_client.get_upstream_client()
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    validate_schema.assert_awaited_once_with()
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    close_redis.assert_awaited_once_with()
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    dispose_engine.assert_awaited_once_with()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert readiness.phase == "stopping"
    # 核对 main.lifespan.__code__.co_names 满足 lifespan_validates_schema_without_starting_business_workers 的预期契约
    assert "create_task" not in main.lifespan.__code__.co_names


async def test_cloud_pool_startup_failure_closes_model_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed second pool cannot leak the first or mark the worker ready."""
    # Keep database, logging and Redis initialization outside this resource ownership check.
    monkeypatch.setattr(main, "PROCESS_ROLE", "gateway")
    # 为 cloud_pool_startup_failure_closes_model_pool 准备 (close_redis, dispose_engine) 场景数据
    close_redis, dispose_engine = AsyncMock(), AsyncMock()
    # 为 cloud_pool_startup_failure_closes_model_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "validate_production_config", lambda: None)
    # 为 cloud_pool_startup_failure_closes_model_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "configure_scheduled_task_logging", lambda **_kwargs: None)
    # 为 cloud_pool_startup_failure_closes_model_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(bootstrap, "validate_application_schema", AsyncMock())
    # 为 cloud_pool_startup_failure_closes_model_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "close_redis", close_redis)
    # 为 cloud_pool_startup_failure_closes_model_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main, "engine", SimpleNamespace(dispose=dispose_engine))
    # 为 cloud_pool_startup_failure_closes_model_pool 准备 client 场景数据
    client = upstream_client.create_upstream_client()
    # 为 cloud_pool_startup_failure_closes_model_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(upstream_client, "create_upstream_client", lambda: client)
    # 为 cloud_pool_startup_failure_closes_model_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        content_safety_client, "create_content_safety_client", Mock(side_effect=RuntimeError("cloud pool startup"))
    )
    # main.lifespan itself must unwind the already-open model pool when cloud construction fails.
    readiness = Readiness(AsyncMock(), AsyncMock(), timeout=1, cache_seconds=0)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cloud_pool_startup_failure_closes_model_pool 通过
    with pytest.raises(RuntimeError, match="cloud pool startup"):
        # 把资源使用限定在 main.lifespan(SimpleNamespace(state=SimpleNamespa… 内，退出时交还上下文管理器收尾
        async with main.lifespan(SimpleNamespace(state=SimpleNamespace(readiness=readiness))):
            # 核对 cloud_pool_startup_failure_closes_model_pool 的调用或失败契约，防止仅返回成功而漏验副作用
            pytest.fail("failed cloud pool entered serving phase")
    # 核对 client.is_closed、readiness.phase 满足 cloud_pool_startup_failure_closes_model_pool 的预期契约
    assert client.is_closed and readiness.phase == "stopping"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cloud_pool_startup_failure_closes_model_pool 通过
    with pytest.raises(RuntimeError, match="outside"):
        # 调用 upstream_client.get_upstream_client 完成 test_cloud_pool_startup_failure_closes_model_pool 此阶段的边界操作
        upstream_client.get_upstream_client()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cloud_pool_startup_failure_closes_model_pool 通过
    with pytest.raises(RuntimeError, match="outside"):
        # 调用 content_safety_client.get_content_safety_client 完成 test_cloud_pool_startup_failure_closes_model_pool 此阶段的边…
        content_safety_client.get_content_safety_client()
    # 核对 cloud_pool_startup_failure_closes_model_pool 的调用或失败契约，防止仅返回成功而漏验副作用
    close_redis.assert_awaited_once()
    # 核对 cloud_pool_startup_failure_closes_model_pool 的调用或失败契约，防止仅返回成功而漏验副作用
    dispose_engine.assert_awaited_once()


# 业务意图：验证 方法 test_health_check_reports_connected_and_error 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_health_check_reports_connected_and_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_health_check_reports_connected_and_error 覆盖的业务场景、约束条件和异常边界。"""
    # 新旧处理函数都读取当前 app 的共享探针；数据库用有界成功替身隔离。
    application = main.create_app()
    # 为 health_check_reports_connected_and_error 准备 application.state.readiness 场景数据
    application.state.readiness = Readiness(AsyncMock(), main.health.check_redis, timeout=1, cache_seconds=0)
    # 调用 application.state.readiness.mark_started 完成 test_health_check_reports_connected_and_error 此阶段的边界操作
    application.state.readiness.mark_started()
    # 为 health_check_reports_connected_and_error 准备 request 场景数据
    request = Request({"type": "http", "app": application})
    # 调用 SimpleNamespace 获取 connected，供后续业务分支继续处理。
    connected = SimpleNamespace(ping=AsyncMock())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(redis_client, "get_redis", AsyncMock(return_value=connected))
    # 调用 health_check 获取 response，供后续业务分支继续处理。
    response = await main.health.ready_check(request)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json.loads(response.body)["data"]["redis"] == "connected"

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(redis_client, "get_redis", AsyncMock(side_effect=RuntimeError("down")))
    # 调用 health_check 获取 response，供后续业务分支继续处理。
    response = await main.health.ready_check(request)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json.loads(response.body)["data"]["redis"] == "error"
    # 核对 response.status_code 满足 health_check_reports_connected_and_error 的预期契约
    assert response.status_code == 503


# 相对目录和绝对目录都应自动创建，并沿用原有 /uploads 文件访问路径。
@pytest.mark.parametrize("absolute_path", [False, True])
async def test_upload_directory_is_created_and_served(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    absolute_path: bool,
) -> None:
    """验证自定义上传目录可创建、落盘并通过现有 URL 读取。"""
    # 切换到隔离工作目录，确保默认 uploads 目录不能掩盖配置失效。
    monkeypatch.chdir(tmp_path)
    # 为 upload_directory_is_created_and_served 准备 directory 场景数据
    directory = tmp_path / "storage" / "public"
    # 为 upload_directory_is_created_and_served 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(main.settings, "UPLOAD_DIR", str(directory) if absolute_path else "storage/public")

    # 直接在应用创建的目录写入文件，目录配置未生效时此处会失败。
    application = main.create_app()
    # 通过 BinOp.write_text 交付 test_upload_directory_is_created_and_served 的输出，使调用方或后续步骤取得结果
    (directory / "probe.txt").write_text("configured upload directory", encoding="utf-8")
    # 为 upload_directory_is_created_and_served 准备 mount 场景数据
    mount = next(route for route in application.routes if isinstance(route, Mount) and route.name == "uploads")

    # 使用应用真实的挂载路由读取文件，避免启动不相关的数据库与后台服务。
    async with AsyncClient(
        transport=ASGITransport(app=Starlette(routes=[mount])),
        base_url="http://testserver",
    ) as client:
        # 保留 response 的实际执行结果，供 upload_directory_is_created_and_served 核对行为
        response = await client.get("/uploads/probe.txt")

    # 原 URL 必须读到新目录文件，且不得继续创建工作目录下的硬编码 uploads。
    assert response.status_code == 200
    # 核对 response.text 满足 upload_directory_is_created_and_served 的预期契约
    assert response.text == "configured upload directory"
    # 核对 BinOp.exists、tmp_path 满足 upload_directory_is_created_and_served 的预期契约
    assert not (tmp_path / "uploads").exists()
