"""A real AsyncSession rollback must not strand the rest of an audit job batch."""

# Keep actual ORM expiry and transaction semantics; only report content generation is replaced.
from pathlib import Path

# 装配 Any, cast 依赖，使 test_audit_job_rollback 使用标准接口完成其职责
from typing import Any, cast

# 装配 AsyncMock 依赖，使 test_audit_job_rollback 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_audit_job_rollback 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.platform.models.audit_compliance，避免在本模块复制其规则
from app.domains.platform.models.audit_compliance import AuditComplianceReportJob, AuditIntegrityVerificationRun

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import audit_compliance as service


@pytest.mark.asyncio
@pytest.mark.parametrize("fail_verification", [False, True])
async def test_failed_job_does_not_expire_the_remaining_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fail_verification: bool
) -> None:
    """Fail after a database read so rollback really expires every previously claimed ORM object."""
    # 为 failed_job_does_not_expire_the_remaining_batch 准备 engine 场景数据
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'audit.sqlite'}")
    # 为 failed_job_does_not_expire_the_remaining_batch 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Build actual constrained job tables; all queued jobs are claimed in one pass.
        async with engine.begin() as connection:
            # 等待 connection.run_sync 完成 test_failed_job_does_not_expire_the_remaining_batch 此阶段的边界操作
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync,
                    tables=[
                        cast(Table, AuditIntegrityVerificationRun.__table__),
                        cast(Table, AuditComplianceReportJob.__table__),
                    ],
                )
            )
        # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
        async with sessions() as db, db.begin():
            # 逐轮处理 此处限定的输入，使 test_failed_job_does_not_expire_the_remaining_batch 按声明的范围推进
            for index in (1, 2):
                # 通过 db.add 维护 test_failed_job_does_not_expire_the_remaining_batch 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    AuditIntegrityVerificationRun(
                        id=f"v{index}",
                        chain_scope="system",
                        idempotency_key=f"v{index}",
                        payload_hash="a" * 64,
                        canonicalization_version="v1",
                        scope_snapshot={},
                        requested_by=1,
                    )
                )
                # 通过 db.add 维护 test_failed_job_does_not_expire_the_remaining_batch 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    AuditComplianceReportJob(
                        id=f"r{index}",
                        scope_type="system",
                        idempotency_key=f"r{index}",
                        payload_hash="b" * 64,
                        report_type="access_control",
                        filter_snapshot={},
                        requested_by=1,
                    )
                )

        async def verify(db: Any, row: Any) -> None:
            """Issue a SQL read before failure, matching the real archive verification transaction."""
            # 等待 db.scalar 完成 verify 此阶段的边界操作
            await db.scalar(select(AuditIntegrityVerificationRun.id).where(AuditIntegrityVerificationRun.id == row.id))
            # 用 fail_verification、row.id 守住此处前置约束，不满足合法路径时立即拒绝继续
            if fail_verification and row.id == "v1":
                # 终止 verify 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("verification failure")
            # 为 verify 准备 row.status 场景数据
            row.status = "passed"

        async def report(db: Any, row: Any) -> None:
            """Fail the first report too, then let the last report prove the worker continues."""
            # 等待 db.scalar 完成 report 此阶段的边界操作
            await db.scalar(select(AuditComplianceReportJob.id).where(AuditComplianceReportJob.id == row.id))
            # 用 row.id 守住此处前置约束，不满足合法路径时立即拒绝继续
            if row.id == "r1":
                # 终止 report 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("report failure")
            # 为 report 准备 row.status 场景数据
            row.status = "completed"

        # Expiring output files is unrelated to the job claim/rollback regression.
        monkeypatch.setattr(service, "execute_integrity_run", verify)
        # 为 failed_job_does_not_expire_the_remaining_batch 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(service, "execute_report_job", report)
        # 为 failed_job_does_not_expire_the_remaining_batch 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(service, "expire_report_files", AsyncMock(return_value=0))
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 保留 result 的实际执行结果，供 failed_job_does_not_expire_the_remaining_batch 核对行为
            result = await service.run_audit_compliance_jobs_pass(db)
            # 核对 result 满足 failed_job_does_not_expire_the_remaining_batch 的预期契约
            assert result["reports"] == 1
            # 核对 result、int、fail_verification 满足 failed_job_does_not_expire_the_remaining_batch 的预期契约
            assert result["verifications"] == 2 - int(fail_verification)
        # No claimed row may be left running after unrelated failures.
        async with sessions() as db:
            # 按查询约定提取 verifications，让后续逻辑区分空结果和实际记录
            verifications = (
                await db.scalars(select(AuditIntegrityVerificationRun).order_by(AuditIntegrityVerificationRun.id))
            ).all()
            # 按查询约定提取 reports，让后续逻辑区分空结果和实际记录
            reports = (await db.scalars(select(AuditComplianceReportJob).order_by(AuditComplianceReportJob.id))).all()
            # 核对 row.status、verifications、fail_verification 满足 failed_job_does_not_expire_the_remaining_batch 的预期契约
            assert [row.status for row in verifications] == ["error" if fail_verification else "passed", "passed"]
            # 核对 row.status、reports 满足 failed_job_does_not_expire_the_remaining_batch 的预期契约
            assert [row.status for row in reports] == ["error", "completed"]
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Release pooled handles before temporary-file cleanup on Windows.
        await engine.dispose()
