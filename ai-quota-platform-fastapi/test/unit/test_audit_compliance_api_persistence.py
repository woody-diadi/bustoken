"""用真实异步事务回归合规任务提交后序列化和后续消费。"""

# 标准库支持隔离夹具、时间和下载内容校验。
from collections.abc import AsyncIterator

# 装配 datetime 依赖，使 test_audit_compliance_api_persistence 使用标准接口完成其职责
from datetime import datetime

# 装配 sha256 依赖，使 test_audit_compliance_api_persistence 使用标准接口完成其职责
from hashlib import sha256

# 装配 Path 依赖，使 test_audit_compliance_api_persistence 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_audit_compliance_api_persistence 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_audit_compliance_api_persistence 使用标准接口完成其职责
from unittest.mock import AsyncMock

# HTTP 驱动只针对内存 ASGI 应用，不打开监听端口。
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# ASGI 和 SQLite 均在进程内运行，不连接业务服务。
import pytest

# 装配 pytest_asyncio 依赖，使 test_audit_compliance_api_persistence 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 使用生产路由、模型及服务，确保真实提交和序列化行为被覆盖。
from app.core.config import settings

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import audit_compliance as api

# 复用真实实现 app.domains.platform.models.audit_compliance，避免在本模块复制其规则
from app.domains.platform.models.audit_compliance import AuditComplianceReportJob, AuditIntegrityVerificationRun

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import audit_compliance as service

# 复用真实实现 test.unit.test_audit_compliance，避免在本模块复制其规则
from test.unit.test_audit_compliance import _entry


# This suite verifies committed job persistence; signed component allow/deny is covered by licensing P2.
pytestmark = pytest.mark.usefixtures("licensed_audit_compliance_api")


# 独立 fixture 避免全应用生命周期连接 MySQL、Redis 或调度器。
@pytest_asyncio.fixture
async def compliance_context(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> AsyncIterator[SimpleNamespace]:
    """提供真实路由客户端、独立数据库和临时报告目录。"""
    # 禁用 INSERT RETURNING，保留 MySQL 首次插入后 server_default 未加载的关键条件。
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 为 compliance_context 准备 engine.sync_engine.dialect.insert_returning 场景数据
    engine.sync_engine.dialect.insert_returning = False
    # 为 compliance_context 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 只创建任务表；认证及审计写入独立隔离，SQLite 默认不检查外部表外键。
    async with engine.begin() as connection:
        # 等待 connection.run_sync 完成 compliance_context 此阶段的边界操作
        await connection.run_sync(AuditIntegrityVerificationRun.__table__.create)
        # 等待 connection.run_sync 完成 compliance_context 此阶段的边界操作
        await connection.run_sync(AuditComplianceReportJob.__table__.create)

    # 每个 HTTP 请求独占真实会话，确保后续检查必须读取已提交的数据。
    async def request_db() -> AsyncIterator[AsyncSession]:
        """为路由提供不会接触业务数据库的真实异步会话。"""
        # 退出上下文时释放事务和连接，失败请求也不污染后续请求。
        async with sessions() as session:
            # 向调用方逐项交付 session
            yield session

    # 只替换登录身份，路由中的角色和范围校验继续执行。
    def current_user() -> SimpleNamespace:
        """返回可发起系统合规任务的固定管理员。"""
        # 身份固定在测试内，避免 JWT 和真实用户表依赖。
        return SimpleNamespace(id=1, is_admin=lambda: True)

    # 审计写入涉及其它表与基础设施，保持任务创建和持久化本身为真实调用。
    audit_log = AsyncMock()
    # 为 compliance_context 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api.AuditService, "log", audit_log)
    # 为 compliance_context 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "AUDIT_COMPLIANCE_REPORT_ROOT", str(tmp_path))
    # 为 compliance_context 准备 application 场景数据
    application = FastAPI()
    # 调用 application.include_router 完成 compliance_context 此阶段的边界操作
    application.include_router(api.router)
    # 为 compliance_context 准备 application.dependency_overrides[api.get_db] 场景数据
    application.dependency_overrides[api.get_db] = request_db
    # 为 compliance_context 准备 application.dependency_overrides[api.get_current_user] 场景数据
    application.dependency_overrides[api.get_current_user] = current_user
    # 关闭异常向测试抛出，精确观察用户实际收到的 500 / 202 HTTP 状态。
    try:
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=applicati… 内，退出时交还上下文管理器收尾
        async with AsyncClient(
            transport=ASGITransport(app=application, raise_app_exceptions=False), base_url="http://test"
        ) as client:
            # 向调用方逐项交付 SimpleNamespace(client=client, sessions=sessions, audit_log=audit_log)
            yield SimpleNamespace(client=client, sessions=sessions, audit_log=audit_log)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 无论断言成败都释放 SQLite 连接，报告目录由 pytest 临时目录清理。
        await engine.dispose()


# 两种模型均含数据库生成时间；参数化确保不会只修复其中一个入口。
@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["integrity", "report"])
async def test_create_persists_one_job_and_replays_idempotently(compliance_context: SimpleNamespace, kind: str) -> None:
    """首次请求返回完整任务，重放复用同一任务，冲突不增加任务。"""
    # 为各入口选择有效载荷和不同载荷，冲突只改变业务筛选条件。
    if kind == "integrity":
        # 为 create_persists_one_job_and_replays_idempotently 准备 endpoint 场景数据
        endpoint = "/api/v1/audit/integrity-verifications"
        # 为 create_persists_one_job_and_replays_idempotently 准备 payload 场景数据
        payload = {"chain_scope": "system", "include_archived": True}
        # 为 create_persists_one_job_and_replays_idempotently 准备 conflict 场景数据
        conflict = {**payload, "include_archived": False}
        # 为 create_persists_one_job_and_replays_idempotently 准备 model 场景数据
        model = AuditIntegrityVerificationRun
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 create_persists_one_job_and_replays_idempotently 准备 endpoint 场景数据
        endpoint = "/api/v1/audit/compliance-reports"
        # 为 create_persists_one_job_and_replays_idempotently 准备 payload 场景数据
        payload = {"report_type": "access_control", "scope_type": "platform"}
        # 为 create_persists_one_job_and_replays_idempotently 准备 conflict 场景数据
        conflict = {**payload, "report_type": "privileged_operations"}
        # 为 create_persists_one_job_and_replays_idempotently 准备 model 场景数据
        model = AuditComplianceReportJob
    # 先读取提交结果再检查 HTTP，旧实现的失败信息能证明 500 时任务已经入库。
    client = compliance_context.client
    # 为 create_persists_one_job_and_replays_idempotently 准备 headers 场景数据
    headers = {"Idempotency-Key": "create-once"}
    # 为 create_persists_one_job_and_replays_idempotently 准备 created 场景数据
    created = await client.post(endpoint, json=payload, headers=headers)
    # 将数据库操作限定在 compliance_context.sessions() 的生命周期内，由上下文完成退出处理
    async with compliance_context.sessions() as session:
        # 按查询约定提取 persisted，让后续逻辑区分空结果和实际记录
        persisted = (await session.scalars(select(model))).all()
    # 核对 len、persisted 满足 create_persists_one_job_and_replays_idempotently 的预期契约
    assert len(persisted) == 1
    # 核对 created.status_code 满足 create_persists_one_job_and_replays_idempotently 的预期契约
    assert created.status_code == 202, f"HTTP {created.status_code}; persisted={len(persisted)}; {created.text}"
    # 返回时间必须真实存在并与数据库一致，不能以空值隐藏过期列问题。
    data = created.json()["data"]
    # 核对 persisted[索引].id、data、persisted 满足 create_persists_one_job_and_replays_idempotently 的预期契约
    assert data["id"] == persisted[0].id
    # 核对 persisted[索引].status、data、persisted 满足 create_persists_one_job_and_replays_idempotently 的预期契约
    assert data["status"] == persisted[0].status == "queued"
    # 核对 datetime.fromisoformat(…).replace、persisted[索引].created_at.repla… 满足 create_persists_one_job_and_replays_idemp…
    assert datetime.fromisoformat(data["created_at"]).replace(tzinfo=None) == persisted[0].created_at.replace(
        tzinfo=None
    )
    # 同一个请求再次发起必须返回原任务，不出现第二条队列项。
    replay = await client.post(endpoint, json=payload, headers=headers)
    # 核对 replay.status_code 满足 create_persists_one_job_and_replays_idempotently 的预期契约
    assert replay.status_code == 202
    # 核对 data、replay.json 满足 create_persists_one_job_and_replays_idempotently 的预期契约
    assert replay.json()["data"] == data
    # 相同幂等键绑定不同载荷时，服务端拒绝且不写入新任务。
    rejected = await client.post(endpoint, json=conflict, headers=headers)
    # 核对 rejected.status_code 满足 create_persists_one_job_and_replays_idempotently 的预期契约
    assert rejected.status_code == 409
    # 核对 rejected.json 满足 create_persists_one_job_and_replays_idempotently 的预期契约
    assert rejected.json()["detail"] == "IDEMPOTENCY_KEY_REUSED"
    # 将数据库操作限定在 compliance_context.sessions() 的生命周期内，由上下文完成退出处理
    async with compliance_context.sessions() as session:
        # 核对 len、Await.all、session.scalars、select、model 满足 create_persists_one_job_and_replays_idempotently 的预期契约
        assert len((await session.scalars(select(model))).all()) == 1


# 重试入口自行 commit，需单独覆盖避免首次创建修好后遗漏同类路径。
@pytest.mark.asyncio
async def test_retry_persists_and_replays_new_integrity_run(compliance_context: SimpleNamespace) -> None:
    """已结束任务可创建完整重试响应，并维持幂等和运行中拒绝规则。"""
    # 原任务由真实服务创建并标为终态，不依赖首次创建 API 已修好。
    async with compliance_context.sessions() as session:
        # 为 retry_persists_and_replays_new_integrity_run 准备 original 场景数据
        original = await service.create_integrity_run(
            session,
            requested_by=1,
            idempotency_key="original",
            chain_scope="system",
            enterprise_id=None,
            start_at=None,
            end_at=None,
            include_archived=True,
        )
        # 为 retry_persists_and_replays_new_integrity_run 准备 original.status 场景数据
        original.status = "error"
        # 为 retry_persists_and_replays_new_integrity_run 准备 original_id 场景数据
        original_id = original.id
        # 提交事务，使本次数据库变更生效
        await session.commit()
    # 重试同样必须在 commit 后返回服务器生成的时间。
    endpoint = f"/api/v1/audit/integrity-verifications/{original_id}/retry"
    # 为 retry_persists_and_replays_new_integrity_run 准备 client 场景数据
    client = compliance_context.client
    # 为 retry_persists_and_replays_new_integrity_run 准备 headers 场景数据
    headers = {"Idempotency-Key": "retry-once"}
    # 为 retry_persists_and_replays_new_integrity_run 准备 created 场景数据
    created = await client.post(endpoint, headers=headers)
    # 将数据库操作限定在 compliance_context.sessions() 的生命周期内，由上下文完成退出处理
    async with compliance_context.sessions() as session:
        # 按查询约定提取 persisted，让后续逻辑区分空结果和实际记录
        persisted = (await session.scalars(select(AuditIntegrityVerificationRun))).all()
    # 核对 len、persisted 满足 retry_persists_and_replays_new_integrity_run 的预期契约
    assert len(persisted) == 2
    # 核对 created.status_code 满足 retry_persists_and_replays_new_integrity_run 的预期契约
    assert created.status_code == 202, f"HTTP {created.status_code}; persisted={len(persisted)}"
    # 为 retry_persists_and_replays_new_integrity_run 准备 data 场景数据
    data = created.json()["data"]
    # 核对 original_id、data 满足 retry_persists_and_replays_new_integrity_run 的预期契约
    assert data["retry_of"] == original_id
    # 核对 original_id、data 满足 retry_persists_and_replays_new_integrity_run 的预期契约
    assert data["id"] != original_id
    # 核对 data 满足 retry_persists_and_replays_new_integrity_run 的预期契约
    assert data["status"] == "queued"
    # 核对 datetime.fromisoformat、data 满足 retry_persists_and_replays_new_integrity_run 的预期契约
    assert datetime.fromisoformat(data["created_at"])
    # 重放返回同一重试任务，新的幂等键不能绕过同范围运行中任务门禁。
    replay = await client.post(endpoint, headers=headers)
    # 核对 replay.status_code 满足 retry_persists_and_replays_new_integrity_run 的预期契约
    assert replay.status_code == 202
    # 核对 data、replay.json 满足 retry_persists_and_replays_new_integrity_run 的预期契约
    assert replay.json()["data"] == data
    # 为 retry_persists_and_replays_new_integrity_run 准备 rejected 场景数据
    rejected = await client.post(endpoint, headers={"Idempotency-Key": "retry-other"})
    # 核对 rejected.status_code 满足 retry_persists_and_replays_new_integrity_run 的预期契约
    assert rejected.status_code == 409
    # 核对 rejected.json 满足 retry_persists_and_replays_new_integrity_run 的预期契约
    assert rejected.json()["detail"] == "AUDIT_VERIFICATION_ALREADY_RUNNING"
    # 将数据库操作限定在 compliance_context.sessions() 的生命周期内，由上下文完成退出处理
    async with compliance_context.sessions() as session:
        # 核对 len、Await.all、session.scalars、select、AuditIntegrityVerificationR… 满足 retry_persists_and_replays_new_integr…
        assert len((await session.scalars(select(AuditIntegrityVerificationRun))).all()) == 2


# 创建接口的修复不得影响后台执行或已认证的 CSV 下载。
@pytest.mark.asyncio
async def test_created_jobs_execute_and_report_downloads(
    compliance_context: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """真实执行已提交任务并验证状态、文件摘要和下载脱敏内容。"""
    # 审计输入固定在内存，执行算法、任务更新、CSV 写入均使用生产实现。
    monkeypatch.setattr(service, "load_audit_entries", AsyncMock(return_value=([_entry()], [])))
    # 为 created_jobs_execute_and_report_downloads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(service, "_edge_entry", AsyncMock(return_value=(None, [])))
    # 为 created_jobs_execute_and_report_downloads 准备 client 场景数据
    client = compliance_context.client
    # 为 created_jobs_execute_and_report_downloads 准备 integrity 场景数据
    integrity = await client.post(
        "/api/v1/audit/integrity-verifications",
        json={"chain_scope": "system"},
        headers={"Idempotency-Key": "execute-integrity"},
    )
    # 为 created_jobs_execute_and_report_downloads 准备 report 场景数据
    report = await client.post(
        "/api/v1/audit/compliance-reports",
        json={"report_type": "access_control", "scope_type": "platform"},
        headers={"Idempotency-Key": "execute-report"},
    )
    # 核对 integrity.status_code、report.status_code 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert integrity.status_code == report.status_code == 202
    # 后台重新从数据库加载任务，验证创建事务确已提交且能够继续执行。
    run_id = integrity.json()["data"]["id"]
    # 为 created_jobs_execute_and_report_downloads 准备 report_id 场景数据
    report_id = report.json()["data"]["id"]
    # 将数据库操作限定在 compliance_context.sessions() 的生命周期内，由上下文完成退出处理
    async with compliance_context.sessions() as session:
        # 保留 result 的实际执行结果，供 created_jobs_execute_and_report_downloads 核对行为
        result = await service.run_audit_compliance_jobs_pass(session)
        # 核对 result 满足 created_jobs_execute_and_report_downloads 的预期契约
        assert result == {"verifications": 1, "reports": 1, "expired_reports": 0}
    # 下一轮不能再次领取终态任务，防止创建修复破坏后台任务去重。
    async with compliance_context.sessions() as session:
        # 保留 result 的实际执行结果，供 created_jobs_execute_and_report_downloads 核对行为
        result = await service.run_audit_compliance_jobs_pass(session)
        # 核对 result 满足 created_jobs_execute_and_report_downloads 的预期契约
        assert result == {"verifications": 0, "reports": 0, "expired_reports": 0}
    # 经真实查询路由返回终态，避免只检查当前会话内的状态。
    run_view = await client.get(f"/api/v1/audit/integrity-verifications/{run_id}")
    # 为 created_jobs_execute_and_report_downloads 准备 report_view 场景数据
    report_view = await client.get(f"/api/v1/audit/compliance-reports/{report_id}")
    # 核对 run_view.status_code、report_view.status_code 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert run_view.status_code == report_view.status_code == 200
    # 核对 run_view.json 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert run_view.json()["data"]["status"] == "passed"
    # 核对 run_view.json 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert run_view.json()["data"]["total_records"] == 1
    # 为 created_jobs_execute_and_report_downloads 准备 data 场景数据
    data = report_view.json()["data"]
    # 核对 data 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert data["status"] == "completed"
    # 核对 data 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert data["download_ready"] is True
    # 核对 data 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert data["row_count"] == 1
    # HTTP 下载必须保持文件原字节，且不能泄露审计 detail 中的敏感值。
    downloaded = await client.get(f"/api/v1/audit/compliance-reports/{report_id}/download")
    # 核对 downloaded.status_code 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert downloaded.status_code == 200
    # 核对 downloaded.headers[索引].startswith、downloaded.headers 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert downloaded.headers["content-type"].startswith("text/csv")
    # 核对 sha256(…).hexdigest、data、sha256、downloaded.content 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert sha256(downloaded.content).hexdigest() == data["file_sha256"]
    # 核对 downloaded.content.decode、report_id 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert f"# report_id,{report_id}" in downloaded.content.decode("utf-8-sig")
    # 核对 downloaded.text 满足 created_jobs_execute_and_report_downloads 的预期契约
    assert "must-not-leak" not in downloaded.text


@pytest.mark.parametrize("kind", ["report", "verification"])
def test_mixed_timezone_bounds_compare_instants(kind):
    from pydantic import ValidationError

    def create(end):
        window = {"enterprise_id": 7, "start_at": "2026-01-01T08:00:00+08:00", "end_at": end}
        if kind == "report":
            return api.ComplianceReportCreate(report_type="access_control", **window)
        return api.IntegrityVerificationCreate(chain_scope="enterprise", **window)

    assert create("2026-01-01T00:00:01").end_at is not None
    with pytest.raises(ValidationError, match="end_at must be later"):
        create("2026-01-01T00:00:00")
