"""Account declarations and confirmation preserve remote identity in real MySQL."""

# 装配 NS 依赖，使 test_model_center_mysql 使用标准接口完成其职责
from types import SimpleNamespace as NS

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException, Request

# 装配 pytest 依赖，使 test_model_center_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, text

# 复用真实实现 app.domains.supply.model_center_api，避免在本模块复制其规则
from app.domains.supply.model_center_api import confirm_binding, manual_binding

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture


# 验证 manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm():
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as engine:
        # 为 manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 准备 fixture 场景数据
        fixture = collection_fixture(engine)
        # 为 manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 准备 (async_engine, sessions) 场景数据
        async_engine, sessions = async_database(engine)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 准备 request 场景数据
                request = Request({"type": "http", "method": "POST", "headers": []})
                # 为 manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 准备 owner 场景数据
                owner = NS(id=7101, role="enterprise_owner", enterprise_id=7101)
                # 为 manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 准备 account 场景数据
                account = fixture.accounts[0]
                # 等待 manual_binding 完成 test_manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 此阶段的边界操作
                await manual_binding(account.id, request, {"remote_model_id": "Remote/Case"}, db, owner)
                # 为 manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 准备 row 场景数据
                row = await db.scalar(
                    select(ProviderAccountModel).where(ProviderAccountModel.remote_model_id == "Remote/Case")
                )
                # 核对 row.is_active、row.discovery_status 满足 manual_declaration_is_not_remote_evidence_and_admin_cannot_c…
                assert not row.is_active and row.discovery_status == "pending_review"
                # 核对 row.discovery_evidence 满足 manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 的预期契约
                assert row.discovery_evidence == {"kind": "manual_declaration", "verified": False}
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 通过
                with pytest.raises(HTTPException) as denied:
                    # 等待 confirm_binding 完成 test_manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 此阶段…
                    await confirm_binding(
                        row.id,
                        request,
                        {"enterprise_id": 7101, "enabled": True},
                        db,
                        NS(id=7101, role="admin", enterprise_id=None),
                    )
                # 核对 denied.value.status_code 满足 manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 的预期…
                assert denied.value.status_code == 403
                # 等待 confirm_binding 完成 test_manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 此阶段的边界操作
                await confirm_binding(row.id, request, {"enabled": True}, db, owner)
                # 核对 row.is_active、row.remote_model_id 满足 manual_declaration_is_not_remote_evidence_and_admin_cannot_co…
                assert row.is_active and row.remote_model_id == "Remote/Case"
                # 核对 row.discovery_evidence 满足 manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 的预期契约
                assert row.discovery_evidence["verified"] is False
                # 等待 manual_binding 完成 test_manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm 此阶段的边界操作
                await manual_binding(account.id, request, {"remote_model_id": "remote/case"}, db, owner)
                # 核对 len、Await.all、db.scalars、select(…).where、ProviderAccountModel.pr… 满足 manual_declaration_is_not_rem…
                assert (
                    len(
                        (
                            await db.scalars(
                                select(ProviderAccountModel).where(
                                    ProviderAccountModel.provider_account_id == account.id,
                                    ProviderAccountModel.remote_model_id.in_(["Remote/Case", "remote/case"]),
                                )
                            )
                        ).all()
                    )
                    == 2
                )
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 async_engine.dispose 的资源收尾，避免 test_manual_declaration_is_not_remote_evidence_and_admin_cannot_confirm …
            await async_engine.dispose()


@pytest.mark.asyncio
async def test_remote_identity_preserves_case_and_trailing_spaces_in_mysql():
    """Remote IDs use NO PAD binary identity while aliases retain their own normalization."""

    # 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
    from app.domains.supply.provider_catalog import ProviderModel

    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as engine:
        # 为 remote_identity_preserves_case_and_trailing_spaces_in_mysql 准备 fixture 场景数据
        fixture = collection_fixture(engine)
        # 为 remote_identity_preserves_case_and_trailing_spaces_in_mysql 准备 (async_engine, sessions) 场景数据
        async_engine, sessions = async_database(engine)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # Verify the engine behavior that made the old binary collation insufficient.
                assert await db.scalar(text("SELECT _utf8mb4'Remote' COLLATE utf8mb4_bin = _utf8mb4'Remote '")) == 1
                # 核对 db.scalar、text 满足 remote_identity_preserves_case_and_trailing_spaces_in_mysql 的预期契约
                assert (
                    await db.scalar(text("SELECT _utf8mb4'Remote' COLLATE utf8mb4_0900_bin = _utf8mb4'Remote '")) == 0
                )
                # 为 remote_identity_preserves_case_and_trailing_spaces_in_mysql 准备 request 场景数据
                request = Request({"type": "http", "method": "POST", "headers": []})
                # 为 remote_identity_preserves_case_and_trailing_spaces_in_mysql 准备 owner 场景数据
                owner = NS(id=7101, role="enterprise_owner", enterprise_id=7101)
                # 为 remote_identity_preserves_case_and_trailing_spaces_in_mysql 准备 identities 场景数据
                identities = ["Remote", "remote", "Remote ", "Remote  "]
                # 逐轮处理 identities，使 test_remote_identity_preserves_case_and_trailing_spaces_in_mysql 按声明的范围推进
                for remote in identities:
                    # 等待 manual_binding 完成 test_remote_identity_preserves_case_and_trailing_spaces_in_mysql 此阶段的边界操作
                    await manual_binding(fixture.accounts[0].id, request, {"remote_model_id": remote}, db, owner)
                # 按查询约定提取 bindings，让后续逻辑区分空结果和实际记录
                bindings = (
                    await db.scalars(
                        select(ProviderAccountModel).where(
                            ProviderAccountModel.provider_account_id == fixture.accounts[0].id,
                            ProviderAccountModel.remote_model_id.in_(identities),
                        )
                    )
                ).all()
                # 按查询约定提取 catalogs，让后续逻辑区分空结果和实际记录
                catalogs = (
                    await db.scalars(
                        select(ProviderModel).where(
                            ProviderModel.provider_id == fixture.provider.id,
                            ProviderModel.model_name.in_(identities),
                        )
                    )
                ).all()
                # 核对 row.remote_model_id、set、identities、bindings 满足 remote_identity_preserves_case_and_trailing_spaces_…
                assert {row.remote_model_id for row in bindings} == set(identities)
                # 核对 row.model_name、set、identities、catalogs 满足 remote_identity_preserves_case_and_trailing_spaces_in_my…
                assert {row.model_name for row in catalogs} == set(identities)
                # 核对 len、row.provider_model_id、bindings 满足 remote_identity_preserves_case_and_trailing_spaces_in_mysql …
                assert len({row.provider_model_id for row in bindings}) == 4
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 async_engine.dispose 的资源收尾，避免 test_remote_identity_preserves_case_and_trailing_spaces_in_mysql 结束后继续占用…
            await async_engine.dispose()
