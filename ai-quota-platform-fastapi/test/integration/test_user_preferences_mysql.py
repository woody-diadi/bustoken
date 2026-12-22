"""真实 MySQL 的首次偏好写入必须完成响应序列化并可独立复读。"""

# HTTP 请求各自拥有真实异步会话，避免替身掩盖数据库默认列的懒加载。
from collections.abc import AsyncIterator

# 装配 datetime 依赖，使 test_user_preferences_mysql 使用标准接口完成其职责
from datetime import datetime

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_user_preferences_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用随机临时库与无效测试身份，绝不使用应用业务库中的用户数据。
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import preferences

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.models.user_preference，避免在本模块复制其规则
from app.domains.platform.models.user_preference import UserPreference

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import account_schema as account_schema


@pytest.mark.integration
async def test_first_and_second_preference_put_survive_mysql_commit(account_schema: str) -> None:
    """首次 PUT、GET、第二次 PUT、GET 均返回已提交的值与已加载时间。"""
    # expire_on_commit 与生产一致；MySQL 不提供 INSERT RETURNING，必须显式取回默认列。
    engine = _account_engine(account_schema)
    # 为 first_and_second_preference_put_survive_mysql_commit 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def database() -> AsyncIterator[AsyncSession]:
        """每个请求使用独立会话，让后续 GET 验证实际提交结果。"""
        # 会话关闭时释放连接及未提交事务，不复用上一请求的 ORM 缓存。
        async with sessions() as db:
            # 向调用方逐项交付 db
            yield db

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 隔离种子提供已有员工，避免为时间字段测试绕过生产外键。
        async with sessions() as db:
            # 为 first_and_second_preference_put_survive_mysql_commit 准备 current_user 场景数据
            current_user = await db.scalar(select(User).where(User.role == "employee").limit(1))
            # 核对 current_user 满足 first_and_second_preference_put_survive_mysql_commit 的预期契约
            assert current_user is not None
        # 为 first_and_second_preference_put_survive_mysql_commit 准备 app 场景数据
        app = FastAPI()
        # 调用 app.include_router 完成 test_first_and_second_preference_put_survive_mysql_commit 此阶段的边界操作
        app.include_router(preferences.router)
        # 为 first_and_second_preference_put_survive_mysql_commit 准备 app.dependency_overrides[get_db] 场景数据
        app.dependency_overrides[get_db] = database
        # 为 test_first_and_second_preference_put_survive_mysql_commit 绑定 app.dependency_overrides[get_current_user] 回调，…
        app.dependency_overrides[get_current_user] = lambda: current_user
        # 保留真实 FastAPI 序列化和服务事务，只替换请求身份与临时库连接。
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        # 把资源使用限定在 httpx.AsyncClient(transport=transport, base_url='… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=transport, base_url="http://preference-test") as client:
            # 为 first_and_second_preference_put_survive_mysql_commit 准备 path 场景数据
            path = "/api/v1/user/preferences/dashboard"
            # 为 first_and_second_preference_put_survive_mysql_commit 准备 initial 场景数据
            initial = await client.get(path)
            # 核对 initial.status_code 满足 first_and_second_preference_put_survive_mysql_commit 的预期契约
            assert initial.status_code == 200
            # 核对 initial.json 满足 first_and_second_preference_put_survive_mysql_commit 的预期契约
            assert initial.json()["data"]["value"] is None
            # 首次 INSERT 和后续 UPDATE 都必须返回完整响应，不能靠再读补救 500。
            for revision, value in enumerate(({"layout": "overview"}, {"layout": "usage"}), start=1):
                # 为 first_and_second_preference_put_survive_mysql_commit 准备 saved 场景数据
                saved = await client.put(path, json=value)
                # 核对 saved.status_code 满足 first_and_second_preference_put_survive_mysql_commit 的预期契约
                assert saved.status_code == 200, saved.text
                # 为 first_and_second_preference_put_survive_mysql_commit 准备 data 场景数据
                data = saved.json()["data"]
                # 核对 value、data 满足 first_and_second_preference_put_survive_mysql_commit 的预期契约
                assert data["value"] == value
                # 核对 revision、data 满足 first_and_second_preference_put_survive_mysql_commit 的预期契约
                assert data["revision"] == revision
                # 核对 datetime.fromisoformat、data 满足 first_and_second_preference_put_survive_mysql_commit 的预期契约
                assert datetime.fromisoformat(data["updated_at"])
                # 为 first_and_second_preference_put_survive_mysql_commit 准备 loaded 场景数据
                loaded = await client.get(path)
                # 核对 loaded.status_code 满足 first_and_second_preference_put_survive_mysql_commit 的预期契约
                assert loaded.status_code == 200
                # 核对 data、loaded.json 满足 first_and_second_preference_put_survive_mysql_commit 的预期契约
                assert loaded.json()["data"] == data
        # 新会话验证没有因客户端重试或错误响应而插入重复记录。
        async with sessions() as db:
            # 为 first_and_second_preference_put_survive_mysql_commit 准备 count 场景数据
            count = await db.scalar(select(func.count()).select_from(UserPreference))
            # 核对 count 满足 first_and_second_preference_put_survive_mysql_commit 的预期契约
            assert count == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 先释放连接池，再由临时库夹具安全删除本测试创建的数据库。
        await engine.dispose()
