"""为隔离验收库安装最小商业授权，保留真实验签、预览、导入及动作守卫。"""

# 装配 pytest 依赖，使 component_licensing 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.pool import NullPool

# 复用真实实现 app.domains.platform.models.licensing，避免在本模块复制其规则
from app.domains.platform.models.licensing import LicensingInstallation

# 复用真实实现 app.domains.platform.schemas.licensing，避免在本模块复制其规则
from app.domains.platform.schemas.licensing import LicensingImportInput

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_enforcement as gate

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_service

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer


async def install_component_license(
    sessions: async_sessionmaker[AsyncSession],
    issuer: Issuer,
    monkeypatch: pytest.MonkeyPatch,
    *,
    components: tuple[str, ...],
) -> None:
    """使用临时签发者为现有部署导入下一修订，只授权调用方列出的组件。"""
    # 只替换测试信任根；验签、人数上限和业务入口的组件判断全部实际执行。
    monkeypatch.setattr(gate, "get_license_verifier", lambda: issuer.verifier)
    # 为 install_component_license 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(licensing_service, "get_license_verifier", lambda: issuer.verifier)
    # Each isolated test schema supplies its own admission factory. NullPool closes every
    # borrowed test connection on session exit; no engine can outlive the schema with an idle connection.
    binding = sessions.kw["bind"]
    # 依据 binding.dialect.name、sessions.kw.get 区分处理路径，保证 install_component_license 只执行适用分支
    if binding.dialect.name == "mysql" and "licensing_session_factory" not in sessions.kw.get("info", {}):
        # 为 install_component_license 准备 admission_engine 场景数据
        admission_engine = create_async_engine(
            binding.url, poolclass=NullPool, connect_args={"init_command": "SET time_zone = '+00:00'"}
        )
        # 调用 sessions.configure 完成 install_component_license 此阶段的边界操作
        sessions.configure(
            info={
                **sessions.kw.get("info", {}),
                "licensing_session_factory": async_sessionmaker(admission_engine, expire_on_commit=False),
            }
        )
    # 初始化和导入自行提交事务，不能包在 sessions.begin() 的外层事务中。
    async with sessions() as db:
        # 为 install_component_license 准备 installation 场景数据
        installation = await licensing_service.initialize_installation(db, user_id=100)
        # 按查询约定提取 revision，让后续逻辑区分空结果和实际记录
        revision = (
            await db.execute(select(LicensingInstallation.accepted_revision).where(LicensingInstallation.id == 1))
        ).scalar_one()
        # 模块级 schema 保留部署与修订高水位；新测试签发者通过正式恢复导入替换旧签名。
        document = issuer.document(
            {
                "deployment_id": installation.deployment_id,
                "revision": revision + 1,
                "max_users": 20,
                "components": list(components),
            }
        )
        # 为 install_component_license 准备 preview 场景数据
        preview = await licensing_service.preview_license(db, document, verifier=issuer.verifier)
        # 等待 licensing_service.import_license 完成 install_component_license 此阶段的边界操作
        await licensing_service.import_license(
            db,
            LicensingImportInput(
                document=document,
                expected_version=preview.installation_version,
                preview_hash=preview.preview_hash,
            ),
            user_id=100,
            verifier=issuer.verifier,
        )
