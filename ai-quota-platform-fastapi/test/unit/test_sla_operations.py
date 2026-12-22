"""覆盖测试模块 test sla operations 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_sla_operations 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 datetime, timedelta 依赖，使 test_sla_operations 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 test_sla_operations 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_sla_operations 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_sla_operations 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import SlaOperationJob

# 复用真实实现 app.domains.analytics.sla_api，避免在本模块复制其规则
from app.domains.analytics.sla_api import _require_role, _scope, router

# 复用真实实现 app.domains.analytics.sla_service，避免在本模块复制其规则
from app.domains.analytics.sla_service import (
    DEFINITION_VERSION,
    _freshness,
    _percentile,
    create_report_schedule,
)

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 此模块验证既有内容/角色行为，授权准入由独立真实签名场景覆盖。
pytestmark = pytest.mark.usefixtures("licensed_sla_content")


# 业务意图：验证 方法 test_sla_percentiles_use_observed_latency_samples 覆盖的业务场景、约束条件和异常边界。
def test_sla_percentiles_use_observed_latency_samples() -> None:
    """验证 方法 test_sla_percentiles_use_observed_latency_samples 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = [10, 20, 30, 40, 50, None]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _percentile(values, Decimal("0.50")) == 30
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _percentile(values, Decimal("0.95")) == 50
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _percentile([], Decimal("0.99")) is None


# 业务意图：验证 方法 test_sla_freshness_is_explicit_and_versioned 覆盖的业务场景、约束条件和异常边界。
def test_sla_freshness_is_explicit_and_versioned() -> None:
    """验证 方法 test_sla_freshness_is_explicit_and_versioned 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 datetime 获取 now，供后续业务分支继续处理。
    now = datetime(2026, 8, 11, 12)
    # 调用 _freshness 获取 fresh，供后续业务分支继续处理。
    fresh = _freshness([now - timedelta(minutes=1)], now=now)
    # 调用 _freshness 获取 stale，供后续业务分支继续处理。
    stale = _freshness([now - timedelta(minutes=6)], now=now)
    # 调用 _freshness 获取 empty，供后续业务分支继续处理。
    empty = _freshness([], now=now)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert fresh["definition_version"] == DEFINITION_VERSION
    # 保证内部不变量成立，避免无效状态继续传播。
    assert fresh["is_stale"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stale["is_stale"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert empty["data_quality"] == "unknown"


# 业务意图：验证 方法 test_sla_operation_job_is_the_only_new_persistent_job_shape 覆盖的业务场景、约束条件和异常边界。
def test_sla_operation_job_is_the_only_new_persistent_job_shape() -> None:
    """验证 方法 test_sla_operation_job_is_the_only_new_persistent_job_shape 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 table，作为当前流程的中间状态或输出数据。
    table = SlaOperationJob.__table__
    # 保证内部不变量成立，避免无效状态继续传播。
    assert table.name == "sla_operation_jobs"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"job_type", "target_type", "status", "filter_snapshot", "result_snapshot"} <= set(table.c.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "health_checks" not in table.metadata.tables
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "sla_reports" not in table.metadata.tables


# 业务意图：验证 方法 test_sla_schedule_reuses_export_schedule_contract 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
# 本用例只验证已授权后的内容/日历，真实门禁由 P2 独立场景覆盖。
@pytest.mark.usefixtures("licensed_report_content")
async def test_sla_schedule_reuses_export_schedule_contract() -> None:
    """验证 方法 test_sla_schedule_reuses_export_schedule_contract 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 create_report_schedule 获取 schedule，供后续业务分支继续处理。
    schedule = await create_report_schedule(
        SimpleNamespace(),
        enterprise_id=7,
        name="Weekly SLA",
        frequency="weekly",
        timezone_name="Asia/Shanghai",
        output_format="csv",
        notification_channel_id=9,
        filters={"provider_id": 3, "granularity": "day"},
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert schedule.__tablename__ == "export_schedules"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert schedule.filter_spec["report_type"] == "sla"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert schedule.frequency == "weekly"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert schedule.notification_channel_id == 9
    # 保证内部不变量成立，避免无效状态继续传播。
    assert schedule.status == "active"


# 业务意图：验证 方法 test_sla_role_and_tenant_boundaries 覆盖的业务场景、约束条件和异常边界。
def test_sla_role_and_tenant_boundaries() -> None:
    """验证 方法 test_sla_role_and_tenant_boundaries 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 owner，供后续业务分支继续处理。
    owner = SimpleNamespace(role="enterprise_owner", enterprise_id=7)
    # 调用 SimpleNamespace 获取 admin，供后续业务分支继续处理。
    admin = SimpleNamespace(role="admin", enterprise_id=None)
    # 调用 SimpleNamespace 获取 employee，供后续业务分支继续处理。
    employee = SimpleNamespace(role="employee", enterprise_id=7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _scope(owner, None) == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _scope(admin, None) is None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApiBoundaryError):
        # 调用 _scope 完成当前阶段的外部交互或状态处理。
        _scope(owner, 8)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ApiBoundaryError):
        # 调用 _require_role 完成当前阶段的外部交互或状态处理。
        _require_role(employee, frozenset({"admin", "enterprise_owner"}))


# 业务意图：验证 方法 test_sla_router_exposes_only_operations_namespace 覆盖的业务场景、约束条件和异常边界。
def test_sla_router_exposes_only_operations_namespace() -> None:
    """验证 方法 test_sla_router_exposes_only_operations_namespace 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 paths，作为当前流程的中间状态或输出数据。
    paths = {route.path for route in router.routes}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/operations/sla/summary" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/operations/sla/trends" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/operations/sla/account-health" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/operations/sla/probes" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/operations/sla/reports" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(not path.startswith("/api/v1/sla/") for path in paths)
