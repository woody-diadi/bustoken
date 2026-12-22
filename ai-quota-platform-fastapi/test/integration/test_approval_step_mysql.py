"""Validate F03 migration and legacy workflow protection against isolated real MySQL."""

# Pin the old release independently of the new ORM/DDL; every fixture owns its disposable schema.
# Resolve historical scripts from the repository archive, independently of the working directory.

# 装配 Path 依赖，使 test_approval_step_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 re 依赖，使 test_approval_step_mysql 使用标准接口完成其职责
# 装配 Any 依赖，使 test_approval_step_mysql 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_approval_step_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pymysql 依赖，使 test_approval_step_mysql 使用标准接口完成其职责
# 装配 pytest 依赖，使 test_approval_step_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, select, text

# 复用真实实现 app.core.config，避免在本模块复制其规则
# 复用真实实现 app.domains.platform.models.approval_template，避免在本模块复制其规则
from app.domains.platform.models.approval_template import ApprovalTemplate, ApprovalTemplateStep

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import (
    LocalFlow,
    approval_evidence,
    create_approval,
    decision,
    quota_balance,
)

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import local_flow as local_flow

# 复用真实实现 test.integration.test_r09_local_acceptance，避免在本模块复制其规则
from test.integration.test_r09_local_acceptance import local_schema as local_schema


# Load the exact reviewed historical blob without depending on omitted Git history.

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则

# 复用真实实现 tools.validate_mysql_release，避免在本模块复制其规则


# The old commit contains the full installation and production seed before the F03 uniqueness rule.
ROOT = Path(__file__).resolve().parents[2]
# 为 approval_step_mysql 准备 BASELINE 场景数据
# Historical upgrades are archival regression inputs, not current installation SQL.
# 为 approval_step_mysql 准备 CONSTRAINT 场景数据
CONSTRAINT = "uq_approval_template_steps_template_order"
# 为 approval_step_mysql 准备 Legacy 场景数据
Legacy = tuple[str, Any]


@pytest.fixture
def licensed_template_management(monkeypatch: pytest.MonkeyPatch) -> None:
    """Allow legacy workflow assertions to exercise approval behavior on old-format templates."""

    # The real signed component boundary is covered separately by licensing P2; this module tests F03 safety.
    from app.domains.platform.api import approvals

    # 为 licensed_template_management 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(approvals, "require_components", AsyncMock())


# Legacy rows can exist before migration; HTTP must refuse unsafe transitions while cancellation remains usable.
@pytest.mark.parametrize("orders", [[1, 1], [2], [1, 3], []])
async def test_legacy_invalid_templates_cannot_create_or_approve_requests(
    local_flow: LocalFlow, orders: list[int], licensed_template_management: None
) -> None:
    """Prove no approval record, business credit or state advance occurs for historical bad steps."""
    # 为 legacy_invalid_templates_cannot_create_or_approve_requests 准备 flow 场景数据
    flow = local_flow
    # 为 legacy_invalid_templates_cannot_create_or_approve_requests 准备 (template_id, request_id) 场景数据
    template_id, request_id = await create_approval(flow, steps=2)
    # 为 legacy_invalid_templates_cannot_create_or_approve_requests 准备 before 场景数据
    before = await quota_balance(flow)
    # 将数据库操作限定在 flow.sessions.begin() 的生命周期内，由上下文完成退出处理
    async with flow.sessions.begin() as session:
        # Only this disposable schema is downgraded to represent a deployment before the F03 migration.
        if orders == [1, 1]:
            # 等待 session.execute 完成 test_legacy_invalid_templates_cannot_create_or_approve_requests 此阶段的边界操作
            await session.execute(text(f"ALTER TABLE approval_template_steps DROP INDEX {CONSTRAINT}"))
        # 等待 session.execute 完成 test_legacy_invalid_templates_cannot_create_or_approve_requests 此阶段的边界操作
        await session.execute(delete(ApprovalTemplateStep).where(ApprovalTemplateStep.template_id == template_id))
        # 逐轮处理 orders，使 test_legacy_invalid_templates_cannot_create_or_approve_requests 按声明的范围推进
        for order in orders:
            # 通过 session.add 维护 test_legacy_invalid_templates_cannot_create_or_approve_requests 的阶段集合，使后续成员处理基于最新状态
            session.add(
                ApprovalTemplateStep(
                    template_id=template_id,
                    step_order=order,
                    approver_type="user",
                    approver_value="101",
                    is_parallel=False,
                )
            )
        # 为 legacy_invalid_templates_cannot_create_or_approve_requests 准备 code 场景数据
        code = await session.scalar(select(ApprovalTemplate.code).where(ApprovalTemplate.id == template_id))
    # The real request endpoint must refuse creating more stuck applications from this stored template.
    blocked = await flow.client.post(
        "/api/v1/approval/requests",
        json={"template_code": code, "biz_type": "quota_change", "title": "Must not create"},
    )
    # 核对 blocked.status_code 满足 legacy_invalid_templates_cannot_create_or_approve_requests 的预期契约
    assert blocked.status_code == 400
    # 核对 blocked.json 满足 legacy_invalid_templates_cannot_create_or_approve_requests 的预期契约
    assert blocked.json()["data"]["error_code"] == "APPROVAL_STEPS_INVALID"
    # 为 legacy_invalid_templates_cannot_create_or_approve_requests 准备 flow.principal['user_id'] 场景数据
    flow.principal["user_id"] = 101
    # 逐轮处理 此处限定的输入，使 test_legacy_invalid_templates_cannot_create_or_approve_requests 按声明的范围推进
    for action in ("approve", "reject"):
        # 保留 response 的实际执行结果，供 legacy_invalid_templates_cannot_create_or_approve_requests 核对行为
        response = await flow.client.put(f"/api/v1/approval/requests/{request_id}/{action}", json=decision())
        # 核对 response.status_code 满足 legacy_invalid_templates_cannot_create_or_approve_requests 的预期契约
        assert response.status_code == 400
        # 核对 response.json 满足 legacy_invalid_templates_cannot_create_or_approve_requests 的预期契约
        assert response.json()["data"]["error_code"] == "APPROVAL_STEPS_INVALID"
        # 核对 approval_evidence、flow、request_id 满足 legacy_invalid_templates_cannot_create_or_approve_requests 的预期契约
        assert await approval_evidence(flow, request_id) == ("pending", 0, 0)
        # 核对 before、quota_balance、flow 满足 legacy_invalid_templates_cannot_create_or_approve_requests 的预期契约
        assert await quota_balance(flow) == before
    # The original applicant can still withdraw the malformed pending application without business effects.
    flow.principal["user_id"] = 105
    # 为 legacy_invalid_templates_cannot_create_or_approve_requests 准备 cancelled 场景数据
    cancelled = await flow.client.put(f"/api/v1/approval/requests/{request_id}/cancel", json={})
    # 核对 cancelled.status_code 满足 legacy_invalid_templates_cannot_create_or_approve_requests 的预期契约
    assert cancelled.status_code == 200
    # 核对 approval_evidence、flow、request_id 满足 legacy_invalid_templates_cannot_create_or_approve_requests 的预期契约
    assert await approval_evidence(flow, request_id) == ("cancelled", 0, 0)
    # 核对 before、quota_balance、flow 满足 legacy_invalid_templates_cannot_create_or_approve_requests 的预期契约
    assert await quota_balance(flow) == before
