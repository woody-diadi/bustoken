"""真实签名、数据库和 HTTP 验证 SLA 新操作与已受理责任的授权边界。"""

# 授权资源来自临时密钥；只替换昂贵计算，不替换任何准入或签名判断。
from collections.abc import AsyncIterator

# 装配 UTC, datetime 依赖，使 test_licensing_sla 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 test_licensing_sla 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_licensing_sla 使用标准接口完成其职责
from pathlib import Path

# 装配 AsyncMock 依赖，使 test_licensing_sla 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_licensing_sla 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.analytics，避免在本模块复制其规则
from app.domains.analytics import api as analytics_api

# 复用真实实现 app.domains.analytics，避免在本模块复制其规则
from app.domains.analytics import sla_api, sla_service

# 复用真实实现 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import SlaOperationJob

# 复用真实实现 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicensingError

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.licensing，避免在本模块复制其规则
from app.domains.platform.models.licensing import LicensingInstallation

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_enforcement as gate

# 复用真实实现 app.domains.platform.services.licensing_service，避免在本模块复制其规则
from app.domains.platform.services.licensing_service import get_licensing_status

# 复用真实实现 test.business_time_support，避免在本模块复制其规则
from test.business_time_support import add_calendar_enterprise

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer

# 复用真实实现 test.unit.test_licensing_p2，避免在本模块复制其规则
from test.unit.test_licensing_p2 import admission_db as admission_db

# 复用真实实现 test.unit.test_licensing_p2，避免在本模块复制其规则
from test.unit.test_licensing_p2 import api_for, install


@pytest.fixture
async def sla_db(admission_db: AsyncSession) -> AsyncIterator[AsyncSession]:
    """在既有真实授权内存库中增加生产 SLA 持久任务表。"""
    # 用户、许可、日程和审计仍用生产模型；每个场景都有独立数据库。
    assert admission_db.bind is not None
    # 将数据库操作限定在 admission_db.bind.begin() 的生命周期内，由上下文完成退出处理
    async with admission_db.bind.begin() as connection:
        # 用真实企业字段替换最小外键桩，HTTP 日历解析同样经过生产实现。
        await connection.exec_driver_sql("DROP TABLE enterprises")
        # 等待 add_calendar_enterprise 完成 sla_db 此阶段的边界操作
        await add_calendar_enterprise(connection)
        # 等待 connection.execute 完成 sla_db 此阶段的边界操作
        await connection.execute(update(Enterprise).where(Enterprise.id == 7).values(id=10))
        # 等待 connection.run_sync 完成 sla_db 此阶段的边界操作
        await connection.run_sync(SlaOperationJob.__table__.create)
    # 向调用方逐项交付 admission_db
    yield admission_db


async def new_job(db: AsyncSession, *, kind: str = "report", key: str = "new-report") -> tuple[SlaOperationJob, bool]:
    """使用真实公共服务创建新任务或重放同一已受理任务。"""
    # HTTP 的身份权限之外，直接服务也必须执行商业准入。
    user = await db.get(User, 1)
    # 核对 user 满足 new_job 的预期契约
    assert user is not None
    # 将 sla_service.create_job、db、user、kind、key 交还调用方，作为 new_job 的处理结果
    return await sla_service.create_job(
        db,
        user=user,
        enterprise_id=10,
        job_type=kind,
        target_type="report" if kind == "report" else "provider_account",
        target_id=None if kind == "report" else 1,
        idempotency_key=key,
        filters={},
        output_format="json",
    )


async def call_read(db: AsyncSession, entry: str) -> dict:
    """从四个公开计算入口调用，不直接使用内部计算函数。"""
    # 固定参数使拒绝定位在授权边界，避免无关查询依赖。
    if entry == "summary":
        # 将 sla_service.summary、db 交还调用方，作为 call_read 的处理结果
        return await sla_service.summary(db, enterprise_id=10)
    # 根据 entry 识别可提前完成的路径，避免继续执行后续步骤
    if entry == "trends":
        # 将 sla_service.trends、db 交还调用方，作为 call_read 的处理结果
        return await sla_service.trends(db, enterprise_id=10, granularity="hour")
    # 根据 entry 识别可提前完成的路径，避免继续执行后续步骤
    if entry == "health":
        # 将 sla_service.account_health_rows、db 交还调用方，作为 call_read 的处理结果
        return await sla_service.account_health_rows(db, enterprise_id=10)
    # 将 sla_service.report_preview、db 交还调用方，作为 call_read 的处理结果
    return await sla_service.report_preview(db, {"enterprise_id": 10})


@pytest.mark.parametrize("entry", ["summary", "trends", "health", "preview", "probe", "report"])
async def test_unlicensed_admin_cannot_start_sla(
    sla_db: AsyncSession, monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    """管理员与五人以内都不能代替 SLA 权益，拒绝发生在计算或入队前。"""
    # 计算替身仅观察副作用；许可、人数查询和任务查询仍实际执行。
    computations = []
    # 逐轮处理 此处限定的输入，使 test_unlicensed_admin_cannot_start_sla 按声明的范围推进
    for name in ("_summary", "_trends", "_account_health_rows", "_report_preview"):
        # 为 unlicensed_admin_cannot_start_sla 准备 compute 场景数据
        compute = AsyncMock()
        # 通过 computations.append 维护 test_unlicensed_admin_cannot_start_sla 的阶段集合，使后续成员处理基于最新状态
        computations.append(compute)
        # 为 unlicensed_admin_cannot_start_sla 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(sla_service, name, compute)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unlicensed_admin_cannot_start_sla 通过
    with pytest.raises(LicensingError, match="LICENSE_COMPONENT_NOT_AUTHORIZED"):
        # 依据 entry 区分处理路径，保证 test_unlicensed_admin_cannot_start_sla 只执行适用分支
        if entry in {"probe", "report"}:
            # 等待 new_job 完成 test_unlicensed_admin_cannot_start_sla 此阶段的边界操作
            await new_job(sla_db, kind=entry)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 call_read 完成 test_unlicensed_admin_cannot_start_sla 此阶段的边界操作
            await call_read(sla_db, entry)
    # 核对 all、compute.await_count、computations 满足 unlicensed_admin_cannot_start_sla 的预期契约
    assert all(compute.await_count == 0 for compute in computations)
    # 核对 sla_db.scalar、select(…).select_from、SlaOperationJob、select、func.… 满足 unlicensed_admin_cannot_start_sla 的预期契约
    assert await sla_db.scalar(select(func.count()).select_from(SlaOperationJob)) == 0


@pytest.mark.parametrize("entry", ["summary", "trends", "health", "preview"])
async def test_sla_only_authorization_allows_manual_work(
    sla_db: AsyncSession, issuer: Issuer, monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    """仅购买 SLA 可分析和人工预览；定时分发仍需另一组件。"""
    # 临时商业文件通过生产预览与原子导入，不使用模拟权益集合。
    await install(sla_db, issuer, components=["operations.sla"])
    # 为 sla_only_authorization_allows_manual_work 准备 compute 场景数据
    compute = AsyncMock(return_value={"marker": entry})
    # 为 sla_only_authorization_allows_manual_work 准备 name 场景数据
    name = {"summary": "_summary", "trends": "_trends", "health": "_account_health_rows", "preview": "_report_preview"}[
        entry
    ]
    # 为 sla_only_authorization_allows_manual_work 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service, name, compute)
    # 核对 entry、call_read、sla_db 满足 sla_only_authorization_allows_manual_work 的预期契约
    assert await call_read(sla_db, entry) == {"marker": entry}
    # 核对 sla_only_authorization_allows_manual_work 的调用或失败契约，防止仅返回成功而漏验副作用
    compute.assert_awaited_once()
    # 为 sla_only_authorization_allows_manual_work 准备 capabilities 场景数据
    capabilities = await gate.get_licensing_capabilities(sla_db)
    # 核对 capabilities.actions[索引].allowed、capabilities.actions 满足 sla_only_authorization_allows_manual_work 的预期契约
    assert capabilities.actions["operations.sla"].allowed
    # 核对 capabilities.actions[索引].allowed、capabilities.actions 满足 sla_only_authorization_allows_manual_work 的预期契约
    assert not capabilities.actions["reports.delivery_automation.sla"].allowed
    # 核对 Await.enforced_components、get_licensing_status、sla_db 满足 sla_only_authorization_allows_manual_work 的预期契约
    assert (await get_licensing_status(sla_db)).enforced_components == (
        "reports.delivery_automation",
        "operations.sla",
        "audit.compliance",
        "integrations.sso",
        "integrations.oa_offboarding",
        "workflow.approval_templates",
        "branding.customization",
        "security.content_safety",
    )


@pytest.mark.parametrize("failure", ["expired", "corrupt", "people"])
async def test_sla_checks_time_integrity_and_people(sla_db: AsyncSession, issuer: Issuer, failure: str) -> None:
    """组件已购买也不能绕过过期、文件损坏或部署人数超额。"""
    # 人数缩减使用生产导入；过期和损坏模拟已安装文件之后发生的事实。
    await install(sla_db, issuer, components=["operations.sla"], limit=3 if failure == "people" else 5)
    # 依据 failure 区分处理路径，保证 test_sla_checks_time_integrity_and_people 只执行适用分支
    if failure != "people":
        # 为 sla_checks_time_integrity_and_people 准备 row 场景数据
        row = await sla_db.scalar(select(LicensingInstallation))
        # 核对 row 满足 sla_checks_time_integrity_and_people 的预期契约
        assert row is not None
        # 依据 failure 区分处理路径，保证 test_sla_checks_time_integrity_and_people 只执行适用分支
        if failure == "expired":
            # 为 sla_checks_time_integrity_and_people 准备 document 场景数据
            document = issuer.document(
                {"deployment_id": row.deployment_id, "components": ["operations.sla"], "expires_at": issuer.now - 1}
            )
            # 为 sla_checks_time_integrity_and_people 准备 digest 场景数据
            digest = issuer.verifier._decode_document(document).digest
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 sla_checks_time_integrity_and_people 准备 (document, digest) 场景数据
            document, digest = "damaged", row.document_digest
        # 等待 sla_db.execute 完成 test_sla_checks_time_integrity_and_people 此阶段的边界操作
        await sla_db.execute(update(LicensingInstallation).values(signed_document=document, document_digest=digest))
        # 提交事务，使本次数据库变更生效
        await sla_db.commit()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 sla_checks_time_integrity_and_people 通过
    with pytest.raises(LicensingError) as refused:
        # 等待 gate.require_sla_operation 完成 test_sla_checks_time_integrity_and_people 此阶段的边界操作
        await gate.require_sla_operation(sla_db)
    # 依据 failure 区分处理路径，保证 test_sla_checks_time_integrity_and_people 只执行适用分支
    if failure == "expired":
        # 核对 refused.value.code 满足 sla_checks_time_integrity_and_people 的预期契约
        assert refused.value.code == "LICENSE_EXPIRED"
    # 依据 failure 区分处理路径，保证 test_sla_checks_time_integrity_and_people 只执行适用分支
    if failure == "people":
        # 核对 refused.value.code 满足 sla_checks_time_integrity_and_people 的预期契约
        assert refused.value.code == "LICENSE_USER_LIMIT_EXCEEDED"


async def test_accepted_report_finishes_and_history_survives_component_removal(
    sla_db: AsyncSession, issuer: Issuer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """已受理任务和历史下载保留，新任务、预览和分析在缩减后立即拒绝。"""
    # 真实入队、文件写入和下载，只把底层业务聚合替换为固定结果。
    await install(sla_db, issuer, components=["operations.sla"])
    # 为 accepted_report_finishes_and_history_survives_component_removal 准备 (job, created) 场景数据
    job, created = await new_job(sla_db)
    # 核对 created 满足 accepted_report_finishes_and_history_survives_component_removal 的预期契约
    assert created
    # 提交事务，使本次数据库变更生效
    await sla_db.commit()
    # 等待 install 完成 test_accepted_report_finishes_and_history_survives_component_removal 此阶段的边界操作
    await install(sla_db, issuer, components=[], revision=2)
    # 为 accepted_report_finishes_and_history_survives_component_removal 准备 (replay, created) 场景数据
    replay, created = await new_job(sla_db)
    # 核对 replay.id、job.id、created 满足 accepted_report_finishes_and_history_survives_component_removal 的预期契约
    assert replay.id == job.id and not created
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 accepted_report_finishes_and_history_survives_component_removal 通过
    with pytest.raises(LicensingError, match="LICENSE_COMPONENT_NOT_AUTHORIZED"):
        # 等待 new_job 完成 test_accepted_report_finishes_and_history_survives_component_removal 此阶段的边界操作
        await new_job(sla_db, key="another-report")
    # 为 accepted_report_finishes_and_history_survives_component_removal 准备 now 场景数据
    now = datetime.now(UTC).replace(tzinfo=None)
    # 为 accepted_report_finishes_and_history_survives_component_removal 准备 payload 场景数据
    payload = {"summary": {"requests": 1}, "watermark_at": now, "data_fresh_until": now, "is_stale": False}
    # 为 accepted_report_finishes_and_history_survives_component_removal 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service, "_report_preview", AsyncMock(return_value=payload))
    # 为 accepted_report_finishes_and_history_survives_component_removal 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(sla_service.settings, "EXPORT_OUTPUT_DIRECTORY", str(tmp_path))
    # 核对 sla_service.run_sla_operation_jobs_pass、sla_db 满足 accepted_report_finishes_and_history_survives_component_remo…
    assert (await sla_service.run_sla_operation_jobs_pass(sla_db))["completed"] == 1
    # 提交事务，使本次数据库变更生效
    await sla_db.commit()
    # 核对 json.loads、BinOp.read_text、tmp_path、job.id 满足 accepted_report_finishes_and_history_survives_component_removal …
    assert json.loads((tmp_path / "sla" / f"{job.id}.json").read_text(encoding="utf-8"))["summary"]["requests"] == 1
    # 为 accepted_report_finishes_and_history_survives_component_removal 准备 api 场景数据
    api = api_for(sla_db, "admin")
    # 调用 api.include_router 完成 test_accepted_report_finishes_and_history_survives_component_removal 此阶段的边界操作
    api.include_router(sla_api.router)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        # 核对 Await.status_code、client.get 满足 accepted_report_finishes_and_history_survives_component_removal 的预期契约
        assert (await client.get("/api/v1/operations/sla/reports")).status_code == 200
        # 核对 Await.status_code、client.get、job.id 满足 accepted_report_finishes_and_history_survives_component_removal 的预期…
        assert (await client.get(f"/api/v1/operations/sla/reports/{job.id}")).status_code == 200
        # 为 accepted_report_finishes_and_history_survives_component_removal 准备 downloaded 场景数据
        downloaded = await client.get(f"/api/v1/operations/sla/reports/{job.id}/download")
        # 核对 downloaded.status_code、downloaded.json 满足 accepted_report_finishes_and_history_survives_component_removal …
        assert downloaded.status_code == 200 and downloaded.json()["summary"]["requests"] == 1
        # 为 accepted_report_finishes_and_history_survives_component_removal 准备 refused 场景数据
        refused = await client.get("/api/v1/operations/sla/summary", headers={"Accept-Language": "en"})
        # 核对 refused.status_code、refused.json 满足 accepted_report_finishes_and_history_survives_component_removal 的预期契约
        assert (
            refused.status_code == 403 and refused.json()["data"]["reason_code"] == "LICENSE_COMPONENT_NOT_AUTHORIZED"
        )


@pytest.mark.parametrize("role", ["admin", "enterprise_owner", "employee"])
async def test_http_sla_role_and_component_boundary(sla_db: AsyncSession, role: str) -> None:
    """原角色权限先执行；允许使用工作台的角色仍不能替代组件授权。"""
    # 运行真实 API 和异常处理，不把角色拒绝改写为商业拒绝。
    api = api_for(sla_db, role)
    # 调用 api.include_router 完成 test_http_sla_role_and_component_boundary 此阶段的边界操作
    api.include_router(sla_api.router)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        # 逐轮处理 此处限定的输入，使 test_http_sla_role_and_component_boundary 按声明的范围推进
        for path in ("summary", "trends", "account-health"):
            # 为 http_sla_role_and_component_boundary 准备 refused 场景数据
            refused = await client.get(f"/api/v1/operations/sla/{path}")
            # 核对 refused.status_code 满足 http_sla_role_and_component_boundary 的预期契约
            assert refused.status_code == 403
            # 依据 role 区分处理路径，保证 test_http_sla_role_and_component_boundary 只执行适用分支
            if role != "employee":
                # 核对 refused.json 满足 http_sla_role_and_component_boundary 的预期契约
                assert refused.json()["data"]["reason_code"] == "LICENSE_COMPONENT_NOT_AUTHORIZED"
        # 为 http_sla_role_and_component_boundary 准备 refused 场景数据
        refused = await client.post(
            "/api/v1/operations/sla/probes",
            json={"target_type": "provider_account", "target_id": 1},
            headers={"Idempotency-Key": "new-probe"},
        )
        # 核对 refused.status_code 满足 http_sla_role_and_component_boundary 的预期契约
        assert refused.status_code == 403


@pytest.mark.parametrize("role", ["admin", "enterprise_owner", "employee"])
async def test_legacy_sla_denies_before_gateway_query(sla_db: AsyncSession, role: str) -> None:
    """旧总览 SLA 接口也必须先准入，不能先读取或聚合网关请求。"""
    # 隔离库未创建网关请求表；403 证明拒绝发生在受限数据访问之前。
    api = api_for(sla_db, role)
    # 调用 api.include_router 完成 test_legacy_sla_denies_before_gateway_query 此阶段的边界操作
    api.include_router(analytics_api.router)
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        # 为 legacy_sla_denies_before_gateway_query 准备 refused 场景数据
        refused = await client.get("/api/v1/analytics/sla")
        # 核对 refused.status_code 满足 legacy_sla_denies_before_gateway_query 的预期契约
        assert refused.status_code == 403
        # 核对 refused.json 满足 legacy_sla_denies_before_gateway_query 的预期契约
        assert refused.json()["data"]["reason_code"] == "LICENSE_COMPONENT_NOT_AUTHORIZED"


@pytest.mark.parametrize("mode", ["preview", "generate", "schedule"])
async def test_http_sla_report_modes_require_their_components(
    sla_db: AsyncSession, issuer: Issuer, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """真实报告 API 拒绝未购买内容，SLA 单独授权只开放人工模式。"""
    # 只替换计算结果；API、任务入队和组合权益检查都使用生产实现。
    monkeypatch.setattr(sla_service, "_report_preview", AsyncMock(return_value={"summary": {"requests": 1}}))
    # 为 http_sla_report_modes_require_their_components 准备 api 场景数据
    api = api_for(sla_db, "admin")
    # 调用 api.include_router 完成 test_http_sla_report_modes_require_their_components 此阶段的边界操作
    api.include_router(sla_api.router)
    # 为 http_sla_report_modes_require_their_components 准备 body 场景数据
    body = {
        "enterprise_id": 10,
        "mode": mode,
        "timezone": "UTC",
        "schedule_frequency": "daily",
        "output_format": "json",
    }
    # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api), bas… 内，退出时交还上下文管理器收尾
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        # 为 http_sla_report_modes_require_their_components 准备 refused 场景数据
        refused = await client.post(
            "/api/v1/operations/sla/reports", json=body, headers={"Idempotency-Key": "manual-report"}
        )
        # 核对 refused.status_code 满足 http_sla_report_modes_require_their_components 的预期契约
        assert refused.status_code == 403
        # 等待 install 完成 test_http_sla_report_modes_require_their_components 此阶段的边界操作
        await install(sla_db, issuer, components=["operations.sla"])
        # 保留 response 的实际执行结果，供 http_sla_report_modes_require_their_components 核对行为
        response = await client.post(
            "/api/v1/operations/sla/reports", json=body, headers={"Idempotency-Key": "manual-report"}
        )
        # 核对 response.status_code、mode 满足 http_sla_report_modes_require_their_components 的预期契约
        assert response.status_code == {"preview": 200, "generate": 202, "schedule": 403}[mode]


async def test_history_keeps_enterprise_visibility(sla_db: AsyncSession, issuer: Issuer) -> None:
    """授权失效后保留历史查询，也继续拒绝其他企业和原本无权的角色。"""
    # 历史保护不等于权限放开；使用持久任务及既有企业检查。
    await install(sla_db, issuer, components=["operations.sla"])
    # 为 history_keeps_enterprise_visibility 准备 (job, _) 场景数据
    job, _ = await new_job(sla_db)
    # 为 history_keeps_enterprise_visibility 准备 job.enterprise_id 场景数据
    job.enterprise_id = 11
    # 提交事务，使本次数据库变更生效
    await sla_db.commit()
    # 等待 install 完成 test_history_keeps_enterprise_visibility 此阶段的边界操作
    await install(sla_db, issuer, components=[], revision=2)
    # 逐轮处理 此处限定的输入，使 test_history_keeps_enterprise_visibility 按声明的范围推进
    for role, expected in (("enterprise_owner", 404), ("employee", 403)):
        # 为 history_keeps_enterprise_visibility 准备 api 场景数据
        api = api_for(sla_db, role)
        # 调用 api.include_router 完成 test_history_keeps_enterprise_visibility 此阶段的边界操作
        api.include_router(sla_api.router)
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=api), bas… 内，退出时交还上下文管理器收尾
        async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
            # 保留 result 的实际执行结果，供 history_keeps_enterprise_visibility 核对行为
            result = await client.get(f"/api/v1/operations/sla/reports/{job.id}")
            # 核对 result.status_code、expected 满足 history_keeps_enterprise_visibility 的预期契约
            assert result.status_code == expected
