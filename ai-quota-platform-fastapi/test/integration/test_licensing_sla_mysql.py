"""真实 MySQL 验证 SLA 公共准入不复用旧授权快照或留下安全撤销锁。"""

# 临时完整结构、临时签发者和真实用户服务共用已有保护夹具。
import asyncio

# 装配 pytest 依赖，使 test_licensing_sla_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicensingError

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_enforcement as gate

# 复用真实实现 app.domains.platform.services.licensing_service，避免在本模块复制其规则
from app.domains.platform.services.licensing_service import count_enabled_users

# 复用真实实现 app.domains.platform.services.user_service，避免在本模块复制其规则
from app.domains.platform.services.user_service import UserService

# 复用真实实现 test.integration.test_licensing_mysql，避免在本模块复制其规则
from test.integration.test_licensing_mysql import licensing_sessions as licensing_sessions

# 复用真实实现 test.integration.test_licensing_p2_mysql，避免在本模块复制其规则
from test.integration.test_licensing_p2_mysql import seed_four

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer

# 复用真实实现 test.unit.test_licensing_p2，避免在本模块复制其规则
from test.unit.test_licensing_p2 import install


async def test_mysql_sla_current_read_and_safety_lock_release(
    licensing_sessions: async_sessionmaker[AsyncSession], issuer: Issuer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """长期分析会话保留旧 RR 快照，下一次准入仍读取新权益且不阻碍停用。"""
    # 临时公钥进行真签名校验，账号及组件事实来自多个真实连接。
    monkeypatch.setattr(gate, "get_license_verifier", lambda: issuer.verifier)
    # 等待 seed_four 完成 test_mysql_sla_current_read_and_safety_lock_release 此阶段的边界操作
    await seed_four(licensing_sessions)
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as db:
        # 等待 install 完成 test_mysql_sla_current_read_and_safety_lock_release 此阶段的边界操作
        await install(db, issuer, components=["operations.sla"])
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as reader:
        # 在授权缩减前建立旧读快照，不能用顺序无快照的测试代替。
        assert await count_enabled_users(reader) == 4
        # 等待 gate.require_sla_operation 完成 test_mysql_sla_current_read_and_safety_lock_release 此阶段的边界操作
        await gate.require_sla_operation(reader)

        async def disable_and_reduce() -> None:
            """分析事务尚未退出时，独立会话必须能停用账号及缩减权益。"""
            # 安全停用继续原业务服务；原读事务不能残留授权或用户行锁。
            async with licensing_sessions() as db:
                # 等待 UserService.update_user 完成 disable_and_reduce 此阶段的边界操作
                await UserService.update_user(db, 4, is_active=False)
                # 等待 install 完成 disable_and_reduce 此阶段的边界操作
                await install(db, issuer, components=[], revision=2)

        # 等待 asyncio.wait_for 完成 test_mysql_sla_current_read_and_safety_lock_release 此阶段的边界操作
        await asyncio.wait_for(disable_and_reduce(), timeout=10)
        # 普通 RR 查询仍看见旧人数，新的准入则必须看见刚提交的组件移除。
        assert await count_enabled_users(reader) == 4
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 mysql_sla_current_read_and_safety_lock_release 通过
        with pytest.raises(LicensingError, match="LICENSE_COMPONENT_NOT_AUTHORIZED"):
            # 等待 gate.require_sla_operation 完成 test_mysql_sla_current_read_and_safety_lock_release 此阶段的边界操作
            await gate.require_sla_operation(reader)
