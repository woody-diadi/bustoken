"""Workspace preview/apply still uses transactional revisions with account-owned evidence."""

# 装配 uuid4 依赖，使 test_provider_workspace_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_provider_workspace_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel

# 复用真实实现 app.domains.supply.workspace_schemas，避免在本模块复制其规则
from app.domains.supply.workspace_schemas import WorkspaceDraftInput, WorkspaceModelInput, WorkspacePayload

# 复用真实实现 app.domains.supply.workspace_service，避免在本模块复制其规则
from app.domains.supply.workspace_service import ProviderWorkspaceService

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture


# 验证 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery():
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as engine:
        # 为 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 准备 fixture 场景数据
        fixture = collection_fixture(engine)
        # 为 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 准备 (async_engine, sessions) 场景数据
        async_engine, sessions = async_database(engine)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 准备 service 场景数据
                service = ProviderWorkspaceService(db, 7101, fixture.provider.id, 7101, False)
                # 为 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 准备 payload 场景数据
                payload = WorkspacePayload(
                    source_account_id=fixture.accounts[0].id,
                    target_account_ids=[fixture.accounts[1].id],
                    models=[WorkspaceModelInput(model_name="astra", enabled=False)],
                    copy_prices=False,
                )
                # 为 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 准备 draft 场景数据
                draft = await service.save(WorkspaceDraftInput(enterprise_id=7101, payload=payload))
                # 提交事务，使本次数据库变更生效
                await db.commit()
                # 为 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 准备 preview 场景数据
                preview = await service.preview(draft.id, draft.version)
                # 为 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 准备 binding 场景数据
                binding = await db.scalar(
                    select(ProviderAccountModel).where(
                        ProviderAccountModel.provider_account_id == fixture.accounts[0].id,
                        ProviderAccountModel.remote_model_id == "astra",
                    )
                )
                # 核对 binding.is_active 满足 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 的预期契约
                assert binding.is_active, "preview must roll back its live changes"
                # 为 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 准备 operation 场景数据
                operation = str(uuid4())
                # 保留 result 的实际执行结果，供 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 核对行为
                result = await service.apply(draft.id, draft.version, operation, preview["state_digest"])
                # 核对 result 满足 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 的预期契约
                assert result["status"] == "completed"
                # 核对 result、service.apply、draft.id、draft.version、operation 满足 preview_cancel_copy_and_idempotent_apply_…
                assert await service.apply(draft.id, draft.version, operation, preview["state_digest"]) == result
                # 提交事务，使本次数据库变更生效
                await db.commit()
                # 从数据库重新读取实体状态
                await db.refresh(binding)
                # 核对 binding.is_active 满足 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 的预期契约
                assert not binding.is_active
                # 核对 db.scalar、select(…).where、ProviderAccountModel.provider_account_… 满足 preview_cancel_copy_and_idemp…
                assert (
                    await db.scalar(
                        select(ProviderAccountModel.id).where(
                            ProviderAccountModel.provider_account_id == fixture.accounts[1].id,
                            ProviderAccountModel.remote_model_id == "astra",
                        )
                    )
                    is None
                )
                # 为 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 准备 wrong 场景数据
                wrong = ProviderWorkspaceService(db, 7102, fixture.provider.id, 7102, False)
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 通过
                with pytest.raises(ApiBoundaryError):
                    # 等待 wrong.draft 完成 test_preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 此阶段的边界操作
                    await wrong.draft(draft.id)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 async_engine.dispose 的资源收尾，避免 test_preview_cancel_copy_and_idempotent_apply_do_not_invent_discovery 结束…
            await async_engine.dispose()
