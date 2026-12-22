"""Keep evaluator-only session doubles separate from real transaction/locking tests."""

# 模块说明：实现 conftest 的职责、边界和可观察行为。

# 隔离窗口回归使用真实异步会话，不连接项目配置中的数据库。
from collections.abc import AsyncIterator

# 旧内容/日历用例使用非数据库替身，授权由独立真签名与数据库场景验证。
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 conftest 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Integer, MetaData

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity


# 业务意图：Real SQL sessions always seal events; non-database doubles only collect evaluator output.
@pytest.fixture(autouse=True)
def content_event_persistence_boundary(monkeypatch):
    """Real SQL sessions always seal events; non-database doubles only collect evaluator output."""
    # 准备 append，作为当前流程的中间状态或输出数据。
    append = content_integrity.append_event

    # 创建或持久化 persist，保持相关约束和失败语义一致。
    async def persist(session, event):
        # 根据 isinstance(session, AsyncSession) 选择对应业务分支。
        if isinstance(session, AsyncSession):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            await append(session, event)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            session.add(event)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await session.flush()

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(content_integrity, "append_event", persist)



@pytest.fixture(autouse=True)
def legacy_component_actions_are_prelicensed(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    """Keep legacy business-behavior matrices independent of license persistence details."""
    # Dedicated licensing regressions use real signatures and database sessions; these existing
    # matrices cover route behavior with deliberately incomplete test sessions, so model their
    # component access as already authorized instead of bypassing the production middleware.
    module = request.module.__name__.rsplit(".", 1)[-1]
    # 依据 module.startswith 区分处理路径，保证 legacy_component_actions_are_prelicensed 只执行适用分支
    if module.startswith("test_content_safety_") or module == "test_content_review_usage":

        # 复用真实实现 app.domains.integrations，避免在本模块复制其规则
        from app.domains.integrations import content_safety_api

        # 为 legacy_component_actions_are_prelicensed 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(content_safety_api, "require_components", AsyncMock())
    # 依据 module 区分处理路径，保证 legacy_component_actions_are_prelicensed 只执行适用分支
    if module == "test_be08_auth_api_matrix":

        # 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
        from app.domains.platform.api import auth

        # 为 legacy_component_actions_are_prelicensed 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(auth, "require_components", AsyncMock())
    # 依据 module 区分处理路径，保证 legacy_component_actions_are_prelicensed 只执行适用分支
    if module == "test_be08_approval_matrix":

        # 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
        from app.domains.platform.api import approvals

        # 为 legacy_component_actions_are_prelicensed 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(approvals, "require_components", AsyncMock())


@pytest.fixture(autouse=True)
def legacy_model_requests_are_prelicensed(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    """Keep gateway lifecycle matrices independent of license storage setup."""
    # These modules test pre-existing routing, masking and audit behavior with incomplete database doubles.
    module = request.module.__name__.rsplit(".", 1)[-1]
    # 为 legacy_model_requests_are_prelicensed 准备 prelicensed_gateway_modules 场景数据
    prelicensed_gateway_modules = {
        "test_be08_gateway_admission_acceptance",
        "test_be08_gateway_production_lifecycle",
        "test_content_masking_preprocessing",
        "test_content_safety_input_limits",
        "test_gateway_limiter_http",
        "test_gateway_stickiness",
        "test_request_audit",
    }
    # 依据 module、prelicensed_gateway_modules 区分处理路径，保证 legacy_model_requests_are_prelicensed 只执行适用分支
    if module in prelicensed_gateway_modules:

        # Dedicated licensing regressions exercise the real signed guard in test_licensing_p2.py.
        from app.domains.accounting import gateway_admission

        # 为 legacy_model_requests_are_prelicensed 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(gateway_admission, "require_model_inference", AsyncMock())


@pytest.fixture
def licensed_audit_compliance_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep API persistence tests focused on audit jobs, with the component already licensed."""

    # Signed allow/deny behavior belongs to the licensing P2 tests; this legacy test has no license tables.
    from app.domains.platform.api import audit_compliance

    # 为 licensed_audit_compliance_api 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit_compliance, "require_components", AsyncMock())


@pytest.fixture
def licensed_sla_content(monkeypatch: pytest.MonkeyPatch) -> None:
    """只给显式选择的旧查询、序列化和角色单元回归提供已准入边界。"""

    # 新授权 HTTP、公共服务和持久任务场景用真签名，不使用此内容替身。
    from app.domains.analytics import sla_service

    # 为 licensed_sla_content 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service, "require_sla_operation", AsyncMock())


@pytest.fixture
def licensed_report_content(monkeypatch: pytest.MonkeyPatch) -> None:
    """只为显式声明的报表内容替身用例提供已准入边界。"""

    # P2 HTTP、服务和任务用例不使用此 fixture，继续检查真实签名和人数。
    from app.domains import background_runtime

    # 复用真实实现 app.domains.alerting，避免在本模块复制其规则
    from app.domains.alerting import delivery_verification

    # 复用真实实现 app.domains.analytics，避免在本模块复制其规则
    from app.domains.analytics import sla_service

    # 为 licensed_report_content 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service, "require_report_delivery", AsyncMock())
    # 为 licensed_report_content 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(delivery_verification, "require_report_delivery", AsyncMock())
    # 只有显式选择此 fixture 的旧格式用例绕过准入，其文件生成逻辑仍实际执行。
    monkeypatch.setattr(background_runtime, "require_report_delivery", AsyncMock())


@pytest.fixture
async def window_db() -> AsyncIterator[AsyncSession]:
    """提供保留生产窗口字段、唯一键和检查约束的隔离 SQLite 会话。"""
    # 复制元数据而不修改生产映射；父表只用于解析外键，本测试不验证外键或 MySQL 行锁。
    metadata = MetaData()
    # 为 window_db 准备 window_tables 场景数据
    window_tables = ("account_window_guardrail_policies", "account_window_reservations")
    # 逐轮处理 window_tables，使 window_db 按声明的范围推进
    for name in ("enterprises", "provider_accounts", *window_tables):
        # 调用 Base.metadata.tables[索引].to_metadata 完成 window_db 此阶段的边界操作
        Base.metadata.tables[name].to_metadata(metadata)
    # SQLite 自增主键必须声明为 INTEGER，其他字段及窗口约束沿用生产定义。
    for name in window_tables:
        # 为 window_db 准备 metadata.tables[name].c.id.type 场景数据
        metadata.tables[name].c.id.type = Integer()
    # 每个用例使用独立内存库，避免回归之间共享策略或预留状态。
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 补齐 MySQL 函数，使不同 SQLite 版本都能执行范围和超额金额检查约束。
            raw_connection = await connection.get_raw_connection()
            # 等待 raw_connection.driver_connection.create_function 完成 window_db 此阶段的边界操作
            await raw_connection.driver_connection.create_function("greatest", 2, max)
            # 等待 raw_connection.driver_connection.create_function 完成 window_db 此阶段的边界操作
            await raw_connection.driver_connection.create_function(
                "concat", -1, lambda *parts: "".join(map(str, parts))
            )
            # 仅创建窗口表，避免将无关领域的 MySQL 专属结构引入类型回归。
            for name in window_tables:
                # 等待 connection.run_sync 完成 window_db 此阶段的边界操作
                await connection.run_sync(metadata.tables[name].create)
        # 由测试显式提交或回滚；退出时关闭会话并释放私有数据库。
        async with AsyncSession(engine, expire_on_commit=False) as session:
            # 向调用方逐项交付 session
            yield session
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 即使用例失败也释放 aiosqlite 线程及连接。
        await engine.dispose()
