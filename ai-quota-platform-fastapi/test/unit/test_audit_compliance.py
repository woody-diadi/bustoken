"""覆盖测试模块 test audit compliance 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_audit_compliance 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 datetime 依赖，使 test_audit_compliance 使用标准接口完成其职责
from datetime import datetime

# 装配 Path 依赖，使 test_audit_compliance 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_audit_compliance 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_audit_compliance 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects import mysql

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import audit_compliance as compliance_api

# 复用真实实现 app.domains.platform.models.audit_compliance，避免在本模块复制其规则
from app.domains.platform.models.audit_compliance import (
    AuditComplianceReportJob,
    AuditIntegrityVerificationRun,
)

# 复用真实实现 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import audit_compliance

# 复用真实实现 app.domains.platform.services.audit_compliance，避免在本模块复制其规则
from app.domains.platform.services.audit_compliance import AuditEntry

# 复用真实实现 app.utils.hash_utils，避免在本模块复制其规则
from app.utils.hash_utils import AUDIT_HASH_CANONICALIZATION_VERSION, compute_log_hash


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self) -> None:
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, _model, _identity):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：为测试场景构造 方法 _entry 所需的输入、状态或替身。
def _entry(*, log_id: int = 1, enterprise_id: int | None = None, prev_hash: str | None = None) -> AuditEntry:
    """为测试场景构造 方法 _entry 所需的输入、状态或替身。"""
    # 调用 datetime 获取 created_at，供后续业务分支继续处理。
    created_at = datetime(2026, 8, 1, 12, 0)
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = {
        "id": log_id,
        "user_id": None,
        "action": "auth.login",
        "target_type": "user",
        "target_id": None,
        "detail": {"password": "must-not-leak", "result": "ok"},
        "ip_address": "203.0.113.10",
        "user_agent": "pytest",
        "response_status": 200,
        "response_time_ms": 12,
        "trace_id": "trace-1",
        "enterprise_id": enterprise_id,
        "created_at": created_at,
        "is_privileged": False,
        "resource_type": "user",
        "resource_id": "1",
        "action_detail": "login",
        "comment": None,
        "prev_hash": prev_hash,
        "canonicalization_version": AUDIT_HASH_CANONICALIZATION_VERSION,
    }
    # 调用 compute_log_hash 获取 data['log_hash']，供后续业务分支继续处理。
    data["log_hash"] = compute_log_hash(data)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AuditEntry(log_id, "hot", data)


# 业务意图：为测试场景构造 方法 _run 所需的输入、状态或替身。
def _run(**overrides):
    """为测试场景构造 方法 _run 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "enterprise_id": None,
        "chain_scope": "system",
        "start_at": None,
        "end_at": None,
        "include_archived": True,
        "status": "queued",
        "started_at": None,
        "finished_at": None,
        "predecessor_hash": None,
        "successor_hash": None,
        "total_records": 0,
        "hot_records": 0,
        "warm_records": 0,
        "cold_records": 0,
        "broken_records": 0,
        "manifest_errors": 0,
        "archive_read_errors": 0,
        "result_detail": None,
        "error_detail": None,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(overrides)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：验证 方法 test_system_scope_predicate_is_explicit_is_null 覆盖的业务场景、约束条件和异常边界。
def test_system_scope_predicate_is_explicit_is_null() -> None:
    """验证 方法 test_system_scope_predicate_is_explicit_is_null 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _scope_predicate 获取 predicate，供后续业务分支继续处理。
    predicate = audit_compliance._scope_predicate(AuditLog, None)
    # 调用 upper 获取 compiled，供后续业务分支继续处理。
    compiled = str(predicate.compile(dialect=mysql.dialect())).upper()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "ENTERPRISE_ID IS NULL" in compiled


# 业务意图：验证 方法 test_job_models_freeze_scope_status_and_idempotency_constraints 覆盖的业务场景、约束条件和异常边界。
def test_job_models_freeze_scope_status_and_idempotency_constraints() -> None:
    """验证 方法 test_job_models_freeze_scope_status_and_idempotency_constraints 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert AuditIntegrityVerificationRun.__tablename__ == "audit_integrity_verification_runs"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert AuditComplianceReportJob.__tablename__ == "audit_compliance_report_jobs"
    # 准备 run_constraints，作为当前流程的中间状态或输出数据。
    run_constraints = {constraint.name for constraint in AuditIntegrityVerificationRun.__table__.constraints}
    # 准备 report_constraints，作为当前流程的中间状态或输出数据。
    report_constraints = {constraint.name for constraint in AuditComplianceReportJob.__table__.constraints}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "uq_audit_integrity_runs_request_key" in run_constraints
    # 保证内部不变量成立，避免无效状态继续传播。
    assert any(name and name.endswith("audit_integrity_runs_scope") for name in run_constraints)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "uq_audit_compliance_reports_request_key" in report_constraints
    # 保证内部不变量成立，避免无效状态继续传播。
    assert any(name and name.endswith("audit_compliance_reports_scope") for name in report_constraints)


# 业务意图：验证 方法 test_integrity_run_distinguishes_passed_failed_and_incomplete 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_integrity_run_distinguishes_passed_failed_and_incomplete(monkeypatch) -> None:
    """验证 方法 test_integrity_run_distinguishes_passed_failed_and_incomplete 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _entry 获取 entry，供后续业务分支继续处理。
    entry = _entry()

    # 业务意图：为测试场景构造 方法 entries_ok 所需的输入、状态或替身。
    async def entries_ok(*_args, **_kwargs):
        """为测试场景构造 方法 entries_ok 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [entry], []

    # 业务意图：为测试场景构造 方法 no_edge 所需的输入、状态或替身。
    async def no_edge(*_args, **_kwargs):
        """为测试场景构造 方法 no_edge 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None, []

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_compliance, "load_audit_entries", entries_ok)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_compliance, "_edge_entry", no_edge)
    # 调用 _run 获取 passed，供后续业务分支继续处理。
    passed = _run()
    # 调用 execute_integrity_run 完成当前阶段的外部交互或状态处理。
    await audit_compliance.execute_integrity_run(_Session(), passed)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert passed.status == "passed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert passed.total_records == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert passed.result_detail["coverage"] == "hot_warm_cold"

    # 调用 _entry 获取 broken_entry，供后续业务分支继续处理。
    broken_entry = _entry()
    # 准备 broken_entry.data['action']，作为当前流程的中间状态或输出数据。
    broken_entry.data["action"] = "tampered"

    # 业务意图：为测试场景构造 方法 entries_broken 所需的输入、状态或替身。
    async def entries_broken(*_args, **_kwargs):
        """为测试场景构造 方法 entries_broken 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [broken_entry], []

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_compliance, "load_audit_entries", entries_broken)
    # 调用 _run 获取 failed，供后续业务分支继续处理。
    failed = _run()
    # 调用 execute_integrity_run 完成当前阶段的外部交互或状态处理。
    await audit_compliance.execute_integrity_run(_Session(), failed)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert failed.status == "failed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert failed.broken_records == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert failed.result_detail["first_error"]["error"] == "hash_mismatch"

    # 业务意图：为测试场景构造 方法 entries_incomplete 所需的输入、状态或替身。
    async def entries_incomplete(*_args, **_kwargs):
        """为测试场景构造 方法 entries_incomplete 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [], [{"error": "archive_read_error", "manifest_id": "manifest-1"}]

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_compliance, "load_audit_entries", entries_incomplete)
    # 调用 _run 获取 incomplete，供后续业务分支继续处理。
    incomplete = _run()
    # 调用 execute_integrity_run 完成当前阶段的外部交互或状态处理。
    await audit_compliance.execute_integrity_run(_Session(), incomplete)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert incomplete.status == "incomplete"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert incomplete.archive_read_errors == 1

    # 业务意图：为测试场景构造 方法 entries_cold_tampered 所需的输入、状态或替身。
    async def entries_cold_tampered(*_args, **_kwargs):
        """为测试场景构造 方法 entries_cold_tampered 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [], [{"error": "archive_record_digest_mismatch", "manifest_id": "manifest-1", "log_id": 9}]

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_compliance, "load_audit_entries", entries_cold_tampered)
    # 调用 _run 获取 cold_tampered，供后续业务分支继续处理。
    cold_tampered = _run()
    # 调用 execute_integrity_run 完成当前阶段的外部交互或状态处理。
    await audit_compliance.execute_integrity_run(_Session(), cold_tampered)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cold_tampered.status == "failed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cold_tampered.result_detail["first_error"]["log_id"] == 9


# 业务意图：验证 方法 test_risk_report_rules_are_explainable_and_time_bounded 覆盖的业务场景、约束条件和异常边界。
def test_risk_report_rules_are_explainable_and_time_bounded() -> None:
    """验证 方法 test_risk_report_rules_are_explainable_and_time_bounded 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 entries，作为当前流程的中间状态或输出数据。
    entries = []
    # 遍历 range(5)，逐项执行当前集合的处理逻辑。
    for offset in range(5):
        # 调用 _entry 获取 entry，供后续业务分支继续处理。
        entry = _entry(log_id=offset + 1)
        # 准备 entry.data['response_status']，作为当前流程的中间状态或输出数据。
        entry.data["response_status"] = 403
        # 调用 datetime 获取 entry.data['created_at']，供后续业务分支继续处理。
        entry.data["created_at"] = datetime(2026, 8, 1, 23, offset)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        entries.append(entry)
    # 调用 _risk_reasons 获取 reasons，供后续业务分支继续处理。
    reasons = audit_compliance._risk_reasons(entries, "UTC")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "outside_working_hours" in reasons[5]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "failed_access" in reasons[5]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "repeated_failures" in reasons[5]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_compliance._risk_severity(reasons[5]) == "high"


# 业务意图：验证 方法 test_report_job_masks_sensitive_detail_and_writes_metadata 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_report_job_masks_sensitive_detail_and_writes_metadata(tmp_path: Path, monkeypatch) -> None:
    """验证 方法 test_report_job_masks_sensitive_detail_and_writes_metadata 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _entry 获取 entry，供后续业务分支继续处理。
    entry = _entry()

    # 业务意图：为测试场景构造 方法 entries 所需的输入、状态或替身。
    async def entries(*_args, **_kwargs):
        """为测试场景构造 方法 entries 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [entry], []

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_compliance, "load_audit_entries", entries)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(settings, "AUDIT_COMPLIANCE_REPORT_ROOT", str(tmp_path))
    # 调用 SimpleNamespace 获取 job，供后续业务分支继续处理。
    job = SimpleNamespace(
        id="report-1",
        report_type="access_control",
        scope_type="platform",
        enterprise_id=None,
        filter_snapshot={"filters": {}, "report_definition_version": "v1"},
        status="queued",
        started_at=None,
        finished_at=None,
        file_key=None,
        file_sha256=None,
        row_count=0,
        expires_at=None,
        error_detail=None,
    )
    # 调用 execute_report_job 完成当前阶段的外部交互或状态处理。
    await audit_compliance.execute_report_job(_Session(), job)
    # 调用 read_text 获取 content，供后续业务分支继续处理。
    content = (tmp_path / job.file_key).read_text(encoding="utf-8-sig")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "# report_id,report-1" in content
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "must-not-leak" not in content
    # 保证内部不变量成立，避免无效状态继续传播。
    assert job.status == "completed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert job.row_count == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(job.file_sha256) == 64


# 业务意图：验证 方法 test_compliance_role_matrix_is_server_enforced 覆盖的业务场景、约束条件和异常边界。
def test_compliance_role_matrix_is_server_enforced() -> None:
    """验证 方法 test_compliance_role_matrix_is_server_enforced 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：为测试场景构造 方法 user 所需的输入、状态或替身。
    def user(role: str, permissions=None, *, active=True):
        """为测试场景构造 方法 user 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(
            role=role,
            custom_role_id=7 if permissions is not None else None,
            custom_role=SimpleNamespace(permissions=permissions, is_active=active, deleted_at=None),
            is_admin=lambda: role == "admin",
            is_enterprise_owner=lambda: role == "enterprise_owner",
            is_operations_admin=lambda: role == "operations_admin",
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert compliance_api._is_compliance_reader(user("admin"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compliance_api._is_compliance_reader(user("enterprise_owner"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compliance_api._is_compliance_reader(user("operations_admin"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not compliance_api._is_compliance_reader(user("finance_admin"))
    # 保证内部不变量成立，避免无效状态继续传播。
    route_name = "create_integrity_verification"
    # 为 compliance_role_matrix_is_server_enforced 准备 grant 场景数据
    grant = f"function.{route_name}"
    # 核对 compliance_api._can_launch、route_name、user 满足 compliance_role_matrix_is_server_enforced 的预期契约
    assert compliance_api._can_launch(user("admin"), route_name)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compliance_api._can_launch(user("enterprise_owner"), route_name)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not compliance_api._can_launch(user("operations_admin"), route_name)
    # 逐轮处理 此处限定的输入，使 test_compliance_role_matrix_is_server_enforced 按声明的范围推进
    for role in ("enterprise_owner", "operations_admin"):
        # 核对 compliance_api._can_launch、route_name、user、role、grant 满足 compliance_role_matrix_is_server_enforced 的预期契约
        assert compliance_api._can_launch(user(role, [grant]), route_name)
        # 核对 compliance_api._can_launch、route_name、user、role 满足 compliance_role_matrix_is_server_enforced 的预期契约
        assert not compliance_api._can_launch(user(role, []), route_name)
        # 核对 compliance_api._can_launch、route_name、user、role 满足 compliance_role_matrix_is_server_enforced 的预期契约
        assert not compliance_api._can_launch(user(role, ["audit.compliance.run"]), route_name)
        # 核对 compliance_api._can_launch、route_name、user、role、grant 满足 compliance_role_matrix_is_server_enforced 的预期契约
        assert not compliance_api._can_launch(user(role, [grant], active=False), route_name)
        # 核对 compliance_api._can_launch、user、role、grant 满足 compliance_role_matrix_is_server_enforced 的预期契约
        assert not compliance_api._can_launch(user(role, [grant]), "retry_integrity_verification")
        # 核对 compliance_api._can_launch、user、role、grant 满足 compliance_role_matrix_is_server_enforced 的预期契约
        assert not compliance_api._can_launch(user(role, [grant]), "create_compliance_report")
    # 核对 compliance_api._can_launch、route_name、user、grant 满足 compliance_role_matrix_is_server_enforced 的预期契约
    assert not compliance_api._can_launch(user("finance_admin", [grant]), route_name)


def test_chronological_risk_windows_cover_ties_and_expire_across_pages() -> None:
    """The same timestamp is inclusive even if the fifth failure appears in another page."""
    from datetime import timedelta

    start = datetime(2026, 8, 1, 10)
    entries = [_entry(log_id=index) for index in range(104)]
    for index, item in enumerate(entries):
        item.data["created_at"] = start
        if index in (0, 1, 2, 3, 99):
            item.data["response_status"] = 403
    for index, minutes in ((100, 5), (101, 5), (102, 10), (103, 10)):
        entries[index].data["created_at"] += timedelta(minutes=minutes, microseconds=index % 2)
    profile = audit_compliance._RiskProfile("UTC")
    for cursor in range(0, len(entries), 7):
        profile.observe(entries[cursor : cursor + 7])
    profile.finish()
    assert profile.reasons(entries[4]) == ["repeated_failures", "high_frequency"]
    assert profile.reasons(entries[100]) == ["repeated_failures", "high_frequency"]
    assert profile.reasons(entries[101]) == ["repeated_failures"]
    assert profile.reasons(entries[102]) == ["repeated_failures"]
    assert not profile.reasons(entries[103])
