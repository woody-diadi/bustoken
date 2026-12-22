"""Persisted user identities must satisfy the project ownership boundary."""

# 模块说明：实现 test_project_manager_validation 的职责、边界和可观察行为。
from datetime import datetime

# 装配 pytest 依赖，使 test_project_manager_validation 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# 复用真实实现 app.domains.governance.project_quota，避免在本模块复制其规则
from app.domains.governance.project_quota import ProjectQuotaError, require_project_manager

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User


# 业务意图：错误角色、外企业、停用、删除、缺失和布尔 ID 均不能承接项目。
@pytest.mark.asyncio
async def test_project_manager_is_active_same_enterprise_and_correct_role() -> None:
    """错误角色、外企业、停用、删除、缺失和布尔 ID 均不能承接项目。"""
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with engine.begin() as connection:
            # 调用 run_sync 完成当前阶段的外部交互或状态处理。
            await connection.run_sync(User.__table__.create)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with AsyncSession(engine) as db:
            # 准备 values，作为当前流程的中间状态或输出数据。
            values = [
                dict(id=1, enterprise_id=7, role="project_manager", is_active=True),
                dict(id=2, enterprise_id=7, role="department_admin", is_active=True),
                dict(id=3, enterprise_id=8, role="project_manager", is_active=True),
                dict(id=4, enterprise_id=7, role="project_manager", is_active=False),
                dict(id=5, enterprise_id=7, role="project_manager", is_active=True, deleted_at=datetime(2026, 9, 12)),
            ]
            # 遍历 values，逐项执行当前集合的处理逻辑。
            for item in values:
                # 调用 add 完成当前阶段的外部交互或状态处理。
                db.add(User(username=f"manager-{item['id']}", password_hash="unused", **item))
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
            # 调用 require_project_manager 完成当前阶段的外部交互或状态处理。
            await require_project_manager(db, 7, 1)
            # 遍历 (2, 3, 4, 5, 999, True, '1')，逐项执行当前集合的处理逻辑。
            for identity in (2, 3, 4, 5, 999, True, "1"):
                # 在受控上下文中执行操作，退出时自动释放或提交资源。
                with pytest.raises(ProjectQuotaError) as error:
                    # 调用 require_project_manager 完成当前阶段的外部交互或状态处理。
                    await require_project_manager(db, 7, identity)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert error.value.code == "project_manager_invalid"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()
