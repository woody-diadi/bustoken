"""R09 本地业务验收：真实隔离 MySQL；外部通知只使用显式测试替身。"""

# 类型与金额使用标准库，禁止通过真实企业集成完成这些回归。
from collections.abc import AsyncIterator, Iterator

# 装配 dataclass 依赖，使 test_r09_local_acceptance 使用标准接口完成其职责
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_r09_local_acceptance 使用标准接口完成其职责
from decimal import Decimal

# 装配 uuid4 依赖，使 test_r09_local_acceptance 使用标准接口完成其职责
from uuid import uuid4

# HTTP 走进程内 ASGI，数据库使用仓库已有的随机临时 schema。
from fastapi import Depends, FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_r09_local_acceptance 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_r09_local_acceptance 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用生产路由、状态机与账本，不替换审批或额度执行逻辑。
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user
from app.domains.costing.contracts import CostingError
from app.domains.costing.effective_account_cost import effective_account_cost

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderAccountCostRateLine, ProviderAccountCostVersion
from app.domains.costing.version_mutations import publish_cost_version_draft
from app.domains.governance import api as governance
from app.domains.governance.contracts import GovernancePrincipal
from app.domains.governance.key_lifecycle import AccessKeyLifecycleService

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import (
    AccessKeyIssuance,
    QuotaAccount,
    QuotaBalanceProjection,
    QuotaCycle,
    QuotaTransaction,
)
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import approvals

# 复用真实实现 app.domains.platform.models.approval_record，避免在本模块复制其规则
from app.domains.platform.models.approval_record import ApprovalRecord

# 复用真实实现 app.domains.platform.models.approval_request，避免在本模块复制其规则
from app.domains.platform.models.approval_request import ApprovalRequest

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services.approval_service，避免在本模块复制其规则
from app.domains.platform.services.approval_service import ApprovalError, ApprovalService

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.support.component_licensing，避免在本模块复制其规则
from test.support.component_licensing import install_component_license

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer


# 本夹具只替换存储位置与登录主体；角色和企业边界仍由生产端点判断。
@dataclass
class LocalFlow:
    """持有隔离数据库、ASGI 客户端及当前测试身份。"""

    # 固定 sessions 的字段类型边界，供构造与后续校验保持一致
    sessions: async_sessionmaker[AsyncSession]
    # 固定 client 的字段类型边界，供构造与后续校验保持一致
    client: AsyncClient
    # 固定 principal 的字段类型边界，供构造与后续校验保持一致
    principal: dict[str, int]


@pytest.fixture
def local_schema() -> Iterator[str]:
    """每个用例安装正式 DDL/种子及无效测试凭据，退出时只删除自己创建的库。"""
    # 函数级随机库保证失败用例也不会把状态遗留给其他用例或业务库。
    with temporary_acceptance_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


@pytest_asyncio.fixture
async def local_flow(local_schema: str) -> AsyncIterator[LocalFlow]:
    """通过实际 HTTP 路由读写真实 MySQL，保留端点的事务边界。"""
    # 仅启用隔离库中的测试主体；不启动应用后台任务或调用外部服务。
    engine = _engine(local_schema)
    # 为 local_flow 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 local_flow 准备 principal 场景数据
    principal = {"user_id": 101}
    # 为 local_flow 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 local_flow 此阶段的边界操作
    app.include_router(approvals.router)
    app.include_router(governance.router)

    async def isolated_db() -> AsyncIterator[AsyncSession]:
        """使每次 HTTP 请求独立提交或在关闭时回滚。"""
        # 失败请求释放会话时回滚未提交记录，后续断言使用另一个连接。
        async with sessions() as session:
            # 向调用方逐项交付 session
            yield session

    async def test_user(session: AsyncSession = Depends(get_db)) -> User:
        """加载明确选择的本地验收用户。"""
        # 企业和审批人身份来自真实用户行，避免用万能管理员掩盖权限问题。
        # 与正式 get_current_user 一样复用请求的数据库会话，避免跨会话关联对象冲突。
        user = await session.get(User, principal["user_id"])
        # 核对 user 满足 user 的预期契约
        assert user is not None
        # 将 user 交还调用方，作为 test_user 的处理结果
        return user

    # 此处绕过登录入口仅用于审批验收；SSO 登录另有专门用例。
    app.dependency_overrides[get_db] = isolated_db
    # 为 local_flow 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = test_user
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 验收样本默认不可登录，只在拥有的随机库里激活。
        async with sessions.begin() as session:
            # 等待 session.execute 完成 local_flow 此阶段的边界操作
            await session.execute(update(User).where(User.id.in_([100, 101, 102, 103, 104])).values(is_active=True))
            sample = await session.get(User, 101)
            for uid, name, role, department in [
                (105, "finance", "finance_admin", None),
                (106, "101", "finance_admin", None),
                (107, "other-manager", "department_admin", 12),
            ]:
                session.add(
                    clone(
                        sample,
                        id=uid,
                        username=name,
                        employee_no=str(uid),
                        email=f"user-{uid}@example.invalid",
                        role=role,
                        department_id=department,
                        is_active=True,
                    )
                )
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://r09.invalid") as client:
            # 向调用方逐项交付 LocalFlow(sessions, client, principal)
            yield LocalFlow(sessions, client, principal)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 先关闭连接池，再由外层夹具销毁随机 schema。
        await engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def licensed_approval_flow(local_flow: LocalFlow, issuer: Issuer, monkeypatch: pytest.MonkeyPatch) -> None:
    """仅为本模块的审批验收导入真实签名授权。"""
    # local_flow 被其他模块复用，不能在共享夹具中隐式授予商业组件。
    await install_component_license(
        local_flow.sessions, issuer, monkeypatch, components=("workflow.approval_templates",)
    )


def decision(step=1, version=1, comment="confirmed", identity=None):
    return {
        "expected_step": step,
        "expected_version": version,
        "comment": comment,
        "decision_id": identity or str(uuid4()),
    }


async def create_approval(
    flow: LocalFlow,
    *,
    steps: int = 1,
    account_id: int = 4001,
    biz_type: str = "quota_change",
    detail: dict[str, object] | None = None,
) -> tuple[int, int]:
    """通过真实接口创建模板与财务申请，返回两者 ID。"""
    # 模板每次使用唯一编码；企业主创建、员工申请，审批人是企业主。
    flow.principal["user_id"] = 101
    # 为 create_approval 准备 code 场景数据
    code = f"r09-{uuid4().hex}"
    # 为 create_approval 准备 template 场景数据
    template = await flow.client.post(
        "/api/v1/approval/templates",
        json={
            "name": "R09 local acceptance",
            "code": code,
            "biz_type": biz_type,
            "scope_type": "enterprise",
            "enterprise_id": 1,
            "steps": [
                {"step_order": number, "approver_type": "user", "approver_value": "101"}
                for number in range(1, steps + 1)
            ],
        },
    )
    # 核对 template.status_code 满足 create_approval 的预期契约
    assert template.status_code == 200, template.text
    # 金额使用小数字符串，断言持久化时不会发生浮点截断。
    flow.principal["user_id"] = 105
    response = await flow.client.post(
        "/api/v1/approval/requests",
        json={
            "template_code": code,
            "biz_type": biz_type,
            "title": "R09 business approval",
            "biz_detail": detail
            if detail is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else {"quota_account_id": account_id, "amount_quota_eq": "1.125"},
        },
    )
    # 核对 response.status_code 满足 create_approval 的预期契约
    assert response.status_code == 200, response.text
    # 将 template.json、response.json 交还调用方，作为 create_approval 的处理结果
    return template.json()["data"]["id"], response.json()["data"]["id"]


async def quota_balance(flow: LocalFlow) -> Decimal:
    """在独立会话中读取已提交余额。"""
    # 不从审批会话的 ORM 缓存中取值，确保验证的是实际事务结果。
    async with flow.sessions() as session:
        # 为 quota_balance 准备 value 场景数据
        value = await session.scalar(
            select(QuotaBalanceProjection.available_quota_eq).where(QuotaBalanceProjection.quota_account_id == 4001)
        )
        # 将 value、Decimal 交还调用方，作为 quota_balance 的处理结果
        return value if value is not None else Decimal("0")


async def approval_evidence(flow: LocalFlow, request_id: int) -> tuple[str, int, int]:
    """读取申请状态、操作记录数和实际业务交易数。"""
    # 以申请的业务幂等键关联账本，避免只用 HTTP 成功判断闭环。
    async with flow.sessions() as session:
        # 为 approval_evidence 准备 status 场景数据
        status = await session.scalar(select(ApprovalRequest.status).where(ApprovalRequest.id == request_id))
        # 为 approval_evidence 准备 records 场景数据
        records = await session.scalar(
            select(func.count()).select_from(ApprovalRecord).where(ApprovalRecord.request_id == request_id)
        )
        # 为 approval_evidence 准备 transactions 场景数据
        transactions = await session.scalar(
            select(func.count())
            .select_from(QuotaTransaction)
            .where(QuotaTransaction.idempotency_key == f"approval:quota-change:{request_id}")
        )
        # 核对 status 满足 approval_evidence 的预期契约
        assert status is not None
        # 将 status、int、records、transactions 交还调用方，作为 approval_evidence 的处理结果
        return status, int(records or 0), int(transactions or 0)


@pytest.mark.asyncio
async def test_two_step_approval_credits_once_and_retains_actor(local_flow: LocalFlow) -> None:
    """中间步骤不入账；终审后金额、交易、审批人及重复操作一致。"""
    # 先记录真实余额，再按用户操作顺序推进两级审批。
    flow = local_flow
    # 为 two_step_approval_credits_once_and_retains_actor 准备 before 场景数据
    before = await quota_balance(flow)
    # 为 two_step_approval_credits_once_and_retains_actor 准备 (_, request_id) 场景数据
    _, request_id = await create_approval(flow, steps=2)
    # 为 two_step_approval_credits_once_and_retains_actor 准备 endpoint 场景数据
    endpoint = f"/api/v1/approval/requests/{request_id}/approve"
    # 无关部门管理员不能审批企业主专属步骤，也不能生成审批记录。
    for unrelated in (102, 103, 104, 106):
        flow.principal["user_id"] = unrelated
        assert (await flow.client.put(endpoint, json=decision())).status_code == 404
        assert (await flow.client.get(f"/api/v1/approval/requests/{request_id}")).status_code == 404
    assert await approval_evidence(flow, request_id) == ("pending", 0, 0)
    flow.principal["user_id"] = 101
    assert (await flow.client.put(endpoint, json={})).status_code == 422
    body = decision(comment=" first ")
    first = await flow.client.put(endpoint, json=body)
    assert first.status_code == 200, first.text
    assert first.json()["data"]["current_step"] == 2
    assert first.json()["data"]["records"][0]["comment"] == "first"
    assert "operator_ip" not in first.json()["data"]["records"][0]
    assert await quota_balance(flow) == before
    repeated = await flow.client.put(endpoint, json=body)
    assert repeated.json()["data"]["decision"] == first.json()["data"]["decision"]
    assert (await flow.client.put(endpoint, json=decision())).status_code == 409
    assert (await flow.client.put(endpoint, json={**body, "comment": "different"})).status_code == 409
    assert await approval_evidence(flow, request_id) == ("pending", 1, 0)
    last = decision(2, 2, "final")
    final = await flow.client.put(endpoint, json=last)
    assert final.status_code == 200, final.text
    repeated = await flow.client.put(endpoint, json=body)
    assert repeated.json()["data"]["decision"] == first.json()["data"]["decision"]
    assert (await flow.client.put(endpoint, json=last)).status_code == 200
    assert await quota_balance(flow) == before + Decimal("1.125")
    # 核对 approval_evidence、flow、request_id 满足 two_step_approval_credits_once_and_retains_actor 的预期契约
    assert await approval_evidence(flow, request_id) == ("approved", 2, 1)
    # 核对 Await.status_code、flow.client.put、endpoint 满足 two_step_approval_credits_once_and_retains_actor 的预期契约
    assert (await flow.client.put(endpoint, json=decision())).status_code == 409
    # 核对 approval_evidence、flow、request_id 满足 two_step_approval_credits_once_and_retains_actor 的预期契约
    assert await approval_evidence(flow, request_id) == ("approved", 2, 1)
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as session:
        # 为 two_step_approval_credits_once_and_retains_actor 准备 transaction 场景数据
        transaction = await session.scalar(
            select(QuotaTransaction).where(QuotaTransaction.idempotency_key == f"approval:quota-change:{request_id}")
        )
        # 核对 transaction 满足 two_step_approval_credits_once_and_retains_actor 的预期契约
        assert transaction is not None
        # 核对 transaction.operator_user_id 满足 two_step_approval_credits_once_and_retains_actor 的预期契约
        assert transaction.operator_user_id == 105
        # 核对 transaction.approved_by_user_id 满足 two_step_approval_credits_once_and_retains_actor 的预期契约
        assert transaction.approved_by_user_id == 101


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action, actor, expected, records",
    [
        ("reject", 101, "rejected", 1),
        ("cancel", 105, "cancelled", 0),
    ],
)
async def test_rejection_and_cancellation_leave_no_credit(
    local_flow: LocalFlow,
    action: str,
    actor: int,
    expected: str,
    records: int,
) -> None:
    """拒绝和取消均不落地业务，终态不能重新通过。"""
    # 比较前后余额与数据库流水，覆盖非成功审批的持久化边界。
    flow = local_flow
    # 为 rejection_and_cancellation_leave_no_credit 准备 before 场景数据
    before = await quota_balance(flow)
    # 为 rejection_and_cancellation_leave_no_credit 准备 (_, request_id) 场景数据
    _, request_id = await create_approval(flow)
    # 为 rejection_and_cancellation_leave_no_credit 准备 flow.principal['user_id'] 场景数据
    flow.principal["user_id"] = actor
    # 保留 response 的实际执行结果，供 rejection_and_cancellation_leave_no_credit 核对行为
    response = await flow.client.put(
        f"/api/v1/approval/requests/{request_id}/{action}",
        json=decision(comment="rejected") if action == "reject" else {},
    )
    # 核对 response.status_code 满足 rejection_and_cancellation_leave_no_credit 的预期契约
    assert response.status_code == 200, response.text
    # 为 rejection_and_cancellation_leave_no_credit 准备 flow.principal['user_id'] 场景数据
    flow.principal["user_id"] = 101
    # 核对 Await.status_code、flow.client.put、request_id 满足 rejection_and_cancellation_leave_no_credit 的预期契约
    assert (
        await flow.client.put(f"/api/v1/approval/requests/{request_id}/approve", json=decision())
    ).status_code == 409
    # 核对 expected、records、approval_evidence、flow、request_id 满足 rejection_and_cancellation_leave_no_credit 的预期契约
    assert await approval_evidence(flow, request_id) == (expected, records, 0)
    # 核对 before、quota_balance、flow 满足 rejection_and_cancellation_leave_no_credit 的预期契约
    assert await quota_balance(flow) == before


@pytest.mark.asyncio
async def test_failed_final_action_rolls_back_then_retries(local_flow: LocalFlow) -> None:
    """业务目标无效时保留待审状态；修正后重试只入账一次。"""
    # 使用部门账户触发真实企业额度校验失败，不替换账本执行器。
    flow = local_flow
    # 为 failed_final_action_rolls_back_then_retries 准备 before 场景数据
    before = await quota_balance(flow)
    # 为 failed_final_action_rolls_back_then_retries 准备 (_, request_id) 场景数据
    _, request_id = await create_approval(flow)
    async with flow.sessions.begin() as session:
        await session.execute(update(QuotaAccount).where(QuotaAccount.id == 4001).values(status="disabled"))
    # 为 failed_final_action_rolls_back_then_retries 准备 flow.principal['user_id'] 场景数据
    flow.principal["user_id"] = 101
    # 为 failed_final_action_rolls_back_then_retries 准备 endpoint 场景数据
    endpoint = f"/api/v1/approval/requests/{request_id}/approve"
    # 为 failed_final_action_rolls_back_then_retries 准备 failed 场景数据
    failed = await flow.client.put(endpoint, json=decision())
    # 核对 failed.status_code 满足 failed_final_action_rolls_back_then_retries 的预期契约
    assert failed.status_code == 400, failed.text
    # 核对 approval_evidence、flow、request_id 满足 failed_final_action_rolls_back_then_retries 的预期契约
    assert await approval_evidence(flow, request_id) == ("pending", 0, 0)
    # 核对 before、quota_balance、flow 满足 failed_final_action_rolls_back_then_retries 的预期契约
    assert await quota_balance(flow) == before
    # 只在隔离库修正测试数据；产品尚无编辑已提交明细入口，不将此作为用户操作说明。
    async with flow.sessions.begin() as session:
        # 等待 session.execute 完成 test_failed_final_action_rolls_back_then_retries 此阶段的边界操作
        await session.execute(update(QuotaAccount).where(QuotaAccount.id == 4001).values(status="active"))
    retried = await flow.client.put(endpoint, json=decision())
    # 核对 retried.status_code 满足 failed_final_action_rolls_back_then_retries 的预期契约
    assert retried.status_code == 200, retried.text
    # 核对 approval_evidence、flow、request_id 满足 failed_final_action_rolls_back_then_retries 的预期契约
    assert await approval_evidence(flow, request_id) == ("approved", 1, 1)
    # 核对 before、quota_balance、flow、Decimal 满足 failed_final_action_rolls_back_then_retries 的预期契约
    assert await quota_balance(flow) == before + Decimal("1.125")


@pytest.mark.asyncio
async def test_disabled_template_cannot_accept_new_requests(local_flow: LocalFlow) -> None:
    """停用只阻止新申请，已提交申请仍按现有约定完成。"""
    # 使用真实开关端点停用模板，避免用空列表推断停用生效。
    flow = local_flow
    # 为 disabled_template_cannot_accept_new_requests 准备 (template_id, request_id) 场景数据
    template_id, request_id = await create_approval(flow)
    # 为 disabled_template_cannot_accept_new_requests 准备 flow.principal['user_id'] 场景数据
    flow.principal["user_id"] = 101
    # 为 disabled_template_cannot_accept_new_requests 准备 toggled 场景数据
    toggled = await flow.client.put(f"/api/v1/approval/templates/{template_id}/toggle", json={"is_active": False})
    # 核对 toggled.status_code 满足 disabled_template_cannot_accept_new_requests 的预期契约
    assert toggled.status_code == 200, toggled.text
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as session:
        # 为 disabled_template_cannot_accept_new_requests 准备 request 场景数据
        request = await session.get(ApprovalRequest, request_id)
        # 核对 request 满足 disabled_template_cannot_accept_new_requests 的预期契约
        assert request is not None
        # 为 disabled_template_cannot_accept_new_requests 准备 code 场景数据
        code = request.template.code
    # 为 disabled_template_cannot_accept_new_requests 准备 flow.principal['user_id'] 场景数据
    flow.principal["user_id"] = 105
    blocked = await flow.client.post(
        "/api/v1/approval/requests",
        json={
            "template_code": code,
            "biz_type": "quota_change",
            "title": "disabled",
        },
    )
    # 核对 blocked.status_code 满足 disabled_template_cannot_accept_new_requests 的预期契约
    assert blocked.status_code == 400, blocked.text
    # 停用不抹掉已有待办；该边界会写入内测验收文档。
    flow.principal["user_id"] = 101
    # 保留 response 的实际执行结果，供 disabled_template_cannot_accept_new_requests 核对行为
    response = await flow.client.put(f"/api/v1/approval/requests/{request_id}/approve", json=decision())
    # 核对 response.status_code 满足 disabled_template_cannot_accept_new_requests 的预期契约
    assert response.status_code == 200, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["approved", "rejected", "cancelled"])
async def test_stale_request_cannot_overwrite_completed_approval(local_flow: LocalFlow, action: str) -> None:
    """另一个请求持有旧 ORM 快照时，不能覆盖已经提交的审批终态。"""
    # 两个独立数据库会话模拟 HTTP 请求先读到 pending，稍后才执行操作。
    flow = local_flow
    # 为 stale_request_cannot_overwrite_completed_approval 准备 (_, request_id) 场景数据
    _, request_id = await create_approval(flow)
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as stale:
        # 为 stale_request_cannot_overwrite_completed_approval 准备 request 场景数据
        request = await stale.get(ApprovalRequest, request_id)
        # 为 stale_request_cannot_overwrite_completed_approval 准备 actor 场景数据
        actor = await stale.get(User, 101 if action != "cancelled" else 105)
        # 核对 request、actor、request.status 满足 stale_request_cannot_overwrite_completed_approval 的预期契约
        assert request is not None and actor is not None and request.status == "pending"
        # 为 stale_request_cannot_overwrite_completed_approval 准备 flow.principal['user_id'] 场景数据
        flow.principal["user_id"] = 101
        # 为 stale_request_cannot_overwrite_completed_approval 准备 finished 场景数据
        finished = await flow.client.put(f"/api/v1/approval/requests/{request_id}/approve", json=decision())
        # 核对 finished.status_code 满足 stale_request_cannot_overwrite_completed_approval 的预期契约
        assert finished.status_code == 200, finished.text
        # 行锁必须读取新终态，而不能继续使用会话中此前加载的 pending 值。
        with pytest.raises(ApprovalError, match=r"已结束|已变更"):
            # 依据 action 区分处理路径，保证 test_stale_request_cannot_overwrite_completed_approval 只执行适用分支
            if action == "cancelled":
                # 等待 ApprovalService.cancel 完成 test_stale_request_cannot_overwrite_completed_approval 此阶段的边界操作
                await ApprovalService.cancel(stale, request=request, user=actor)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 等待 ApprovalService.act 完成 test_stale_request_cannot_overwrite_completed_approval 此阶段的边界操作
                await ApprovalService.act(
                    stale,
                    request=request,
                    approver=actor,
                    action=action,
                    expected_step=1,
                    expected_version=1,
                    decision_id=str(uuid4()),
                    comment="stale",
                    operator_ip=None,
                    operator_ua=None,
                )
        # 调用 stale.rollback 执行其约定操作
        await stale.rollback()
    # 核对 approval_evidence、flow、request_id 满足 stale_request_cannot_overwrite_completed_approval 的预期契约
    assert await approval_evidence(flow, request_id) == ("approved", 1, 1)


@pytest.mark.asyncio
async def test_cost_version_approval_publishes_once(local_flow: LocalFlow) -> None:
    """成本审批必须真正发布目标版本，重复批准不能再次升版。"""
    # 使用正式验收种子的 draft 成本版本，不替换业务执行函数。
    flow = local_flow
    # 将数据库操作限定在 flow.sessions() 的生命周期内，由上下文完成退出处理
    async with flow.sessions() as db:
        # 为 cost_version_approval_publishes_once 准备 version 场景数据
        active = await db.get(ProviderAccountCostVersion, 6001)
        draft = clone(
            active, version_no=3, status="draft", effective_from=datetime(2027, 1, 1), approved_by_user_id=None
        )
        db.add(draft)
        await db.flush()
        rate = await db.get(ProviderAccountCostRateLine, 6011)
        db.add(clone(rate, cost_version_id=draft.id))
        await db.commit()
        before = draft.version
    _, request_id = await create_approval(
        flow,
        biz_type="cost_version_publish",
        detail={"provider_account_id": 3101, "cost_version_id": draft.id, "supersede_active": True},
    )
    flow.principal["user_id"] = 101
    endpoint = f"/api/v1/approval/requests/{request_id}/approve"
    body = decision()
    approved = await flow.client.put(endpoint, json=body)
    assert approved.status_code == 200, approved.text
    assert (await flow.client.put(endpoint, json=body)).status_code == 200
    assert (await flow.client.put(endpoint, json=decision())).status_code == 409
    async with flow.sessions() as db:
        version = await db.get(ProviderAccountCostVersion, draft.id)
        assert version is not None and version.status == "active" and version.version == before + 1
        assert version.approved_by_user_id == 101
    assert await approval_evidence(flow, request_id) == ("approved", 1, 0)


APPROVAL_BASE = "/api/v1/approval"


async def _opening_balance(flow: LocalFlow, account_id: int, amount: str) -> None:
    async with flow.sessions.begin() as db:
        projection = await db.scalar(
            select(QuotaBalanceProjection).where(QuotaBalanceProjection.quota_account_id == account_id)
        )
        if not projection:
            projection = QuotaBalanceProjection(
                enterprise_id=1, quota_account_id=account_id, debited_quota_eq=0, reserved_quota_eq=0
            )
            db.add(projection)
        projection.credited_quota_eq = Decimal(amount) + projection.debited_quota_eq + projection.reserved_quota_eq
        projection.available_quota_eq = Decimal(amount)


async def _balance_for(flow: LocalFlow, account_id: int):
    async with flow.sessions() as db:
        return await db.scalar(
            select(QuotaBalanceProjection.available_quota_eq).where(
                QuotaBalanceProjection.quota_account_id == account_id
            )
        )


async def _apply_for_key(flow: LocalFlow, account_id=4007, amount="10", key_id=None):
    flow.principal["user_id"] = 103
    catalog = await flow.client.get(f"{APPROVAL_BASE}/catalog")
    assert catalog.status_code == 200, catalog.text
    options = catalog.json()["data"]["options"]
    assert [option["biz_type"] for option in options] == ["employee_quota"]
    option = options[0]
    assert any(
        row["source_quota_account_id"] == account_id and row["access_key_id"] == key_id for row in option["targets"]
    )
    assert all("balance" not in row for row in option["targets"])
    detail = {"source_quota_account_id": account_id, "amount_quota_eq": amount}
    if key_id is not None:
        detail["access_key_id"] = key_id
    else:
        detail.update(key_name="employee-key", allowed_client_types=["openai_chat"])
    response = await flow.client.post(
        f"{APPROVAL_BASE}/requests",
        json={
            "template_code": option["template_code"],
            "biz_type": option["biz_type"],
            "title": "Employee quota",
            "biz_detail": detail,
        },
    )
    assert response.status_code == 200, response.text
    value = response.json()["data"]
    assert value["version"] == 1 and value["status"] == "pending"
    assert "source_quota_account_id" not in value["biz_detail"] and "_workflow" not in value["biz_detail"]
    return value["id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("project", [False, True])
async def test_employee_submits_once_manager_confirms_after_funding(local_flow, project):
    flow = local_flow
    parent, source, funding_actor = (4003, 4004, 100) if project else (4001, 4007, 105)
    if project:
        async with flow.sessions.begin() as db:
            await db.execute(update(User).where(User.id.in_([102, 103])).values(department_id=10))
    await _opening_balance(flow, parent, "50")
    await _opening_balance(flow, source, "2.25")
    original = await _apply_for_key(flow, source)
    path = f"{APPROVAL_BASE}/requests/{original}"
    for uid in (104, 107, 105, 100):
        flow.principal["user_id"] = uid
        assert (await flow.client.get(path)).status_code == 404
        assert (await flow.client.post(path + "/funding", json={"expected_version": 1})).status_code == 404
    flow.principal["user_id"] = 102
    tasks = (await flow.client.get(f"{APPROVAL_BASE}/tasks/pending")).json()["data"]
    assert tasks["total"] == 1 and Decimal(tasks["data"][0]["funding_needed"]) == Decimal("7.75")
    assert (await flow.client.put(path + "/approve", json=decision())).status_code == 409
    child = await flow.client.post(path + "/funding", json={"expected_version": 1})
    assert child.status_code == 200, child.text
    detail = child.json()["data"]
    assert detail["biz_type"] == ("project_funding" if project else "department_funding")
    assert Decimal(detail["biz_detail"]["amount_quota_eq"]) == Decimal("7.75")
    assert (await flow.client.post(path + "/funding", json={"expected_version": 1})).status_code == 409
    assert (await flow.client.put(path + "/approve", json=decision(version=2))).status_code == 409
    funding = f"{APPROVAL_BASE}/requests/{detail['id']}"
    flow.principal["user_id"] = 105 if project else 100
    assert (await flow.client.put(funding + "/approve", json=decision())).status_code == 404
    flow.principal["user_id"] = funding_actor
    approve = decision()
    result = await flow.client.put(funding + "/approve", json=approve)
    assert result.status_code == 200, result.text
    assert (await flow.client.put(funding + "/approve", json=approve)).status_code == 200
    assert await _balance_for(flow, parent) == Decimal("42.25")
    assert await _balance_for(flow, source) == 10
    assert await approval_evidence(flow, original) == ("pending", 0, 0)
    flow.principal["user_id"] = 103
    mine = (await flow.client.get(f"{APPROVAL_BASE}/tasks/my")).json()["data"]
    assert mine["total"] == 1 and mine["data"][0]["funding_status"] == "approved"
    assert "issuance_id" not in mine["data"][0]["biz_detail"]
    assert (await flow.client.get(funding)).status_code == 404
    flow.principal["user_id"] = 102
    refreshed = (await flow.client.get(path)).json()["data"]
    assert refreshed["version"] == 3 and refreshed["status"] == "pending"
    assert (await flow.client.put(path + "/approve", json=decision())).status_code == 409
    final = decision(version=refreshed["version"])
    result = await flow.client.put(path + "/approve", json=final)
    assert result.status_code == 200, result.text
    issuance_id = result.json()["data"]["biz_detail"]["issuance_id"]
    assert (await flow.client.put(path + "/approve", json=final)).json()["data"]["biz_detail"][
        "issuance_id"
    ] == issuance_id
    assert await _balance_for(flow, source) == 0
    async with flow.sessions() as db:
        issue = await db.get(AccessKeyIssuance, issuance_id)
        assert issue.owner_user_id == 103 and issue.authorized_by_user_id == 102 and issue.status == "pending"
        assert issue.source_quota_account_id == source and issue.allocated_quota_eq == 10
        assert await _balance_for(flow, issue.key_quota_account_id) == 10
        assert (
            await db.scalar(
                select(QuotaCycle.credited_quota_eq).where(QuotaCycle.quota_account_id == issue.key_quota_account_id)
            )
            == 10
        )


@pytest.mark.asyncio
async def test_employee_key_request_then_claim_and_same_parent_top_up(local_flow):
    flow = local_flow
    await _opening_balance(flow, 4007, "30")
    original = await _apply_for_key(flow)
    path = f"{APPROVAL_BASE}/requests/{original}"
    flow.principal["user_id"] = 102
    assert (await flow.client.post(path + "/funding", json={"expected_version": 1})).status_code == 409
    result = await flow.client.put(path + "/approve", json=decision())
    assert result.status_code == 200, result.text
    assert await _balance_for(flow, 4007) == 20
    issuance_id = result.json()["data"]["biz_detail"]["issuance_id"]
    async with flow.sessions.begin() as db:
        issue, key, _ = await AccessKeyLifecycleService(SqlAlchemyGovernanceRepository(db)).claim(
            principal=GovernancePrincipal(1, 103, "employee", 11), issuance_id=issuance_id
        )
        assert key.status == "active"
        wallet = issue.key_quota_account_id
    second = await _apply_for_key(flow, 4007, "5", key.id)
    flow.principal["user_id"] = 102
    response = await flow.client.put(f"{APPROVAL_BASE}/requests/{second}/approve", json=decision())
    assert response.status_code == 200, response.text
    assert await _balance_for(flow, 4007) == 15 and await _balance_for(flow, wallet) == 15
    headers = {"Idempotency-Key": "department-top-up-001"}
    data = {
        "source_quota_account_id": 4007,
        "target_quota_account_id": wallet,
        "operation_reason_code": "budget_distribution",
        "amount_quota_eq": "4",
    }
    for actor, expected in ((100, 403), (107, 403), (102, 201), (102, 201)):
        flow.principal["user_id"] = actor
        response = await flow.client.post("/api/v1/quota-transactions/allocate", json=data, headers=headers)
        assert response.status_code == expected, response.text
    assert await _balance_for(flow, 4007) == 11 and await _balance_for(flow, wallet) == 19
    async with flow.sessions() as db:
        assert await db.scalar(select(QuotaCycle.credited_quota_eq).where(QuotaCycle.quota_account_id == wallet)) == 19


@pytest.mark.asyncio
async def test_employee_cancelling_pending_request_cancels_linked_funding_and_department_change_revokes_authority(
    local_flow,
):
    flow = local_flow
    original = await _apply_for_key(flow)
    path = f"{APPROVAL_BASE}/requests/{original}"
    flow.principal["user_id"] = 102
    child = await flow.client.post(path + "/funding", json={"expected_version": 1})
    assert child.status_code == 200, child.text
    linked = child.json()["data"]["id"]
    flow.principal["user_id"] = 103
    assert (await flow.client.put(path + "/cancel")).status_code == 200
    assert await approval_evidence(flow, original) == ("cancelled", 0, 0)
    assert await approval_evidence(flow, linked) == ("cancelled", 0, 0)
    new = await _apply_for_key(flow)
    async with flow.sessions.begin() as db:
        await db.execute(update(User).where(User.id == 103).values(department_id=12))
    for manager in (102, 107):
        flow.principal["user_id"] = manager
        assert (await flow.client.get(f"{APPROVAL_BASE}/tasks/pending")).json()["data"]["total"] == 0
        assert (await flow.client.put(f"{APPROVAL_BASE}/requests/{new}/approve", json=decision())).status_code == 404
    assert await _balance_for(flow, 4007) == 0


@pytest.mark.asyncio
async def test_my_applications_and_assigned_tasks_have_scoped_totals_stable_pages_and_filters(local_flow):
    flow = local_flow
    ids = [(await create_approval(flow))[1] for _ in range(23)]

    async def read(uid, name, page=1, **filters):
        flow.principal["user_id"] = uid
        response = await flow.client.get(
            f"{APPROVAL_BASE}/tasks/{name}", params={"page": page, "per_page": 20, **filters}
        )
        assert response.status_code == 200, response.text
        return response.json()["data"]

    for actor, view in [(101, "pending"), (105, "my")]:
        first = await read(actor, view, keyword="business")
        second = await read(actor, view, page=2, keyword="business")
        assert first["total"] == second["total"] == 23
        assert len(first["data"]) == 20 and len(second["data"]) == 3
        assert [item["id"] for item in first["data"] + second["data"]] == list(reversed(ids))
        assert (await read(actor, view, keyword="unrelated"))["total"] == 0
    for actor, view in [(101, "my"), (103, "my"), (106, "pending"), (102, "pending")]:
        assert await read(actor, view) == {"data": [], "total": 0}
    flow.principal["user_id"] = 101
    result = await flow.client.put(
        f"{APPROVAL_BASE}/requests/{ids[0]}/reject", json=decision(comment="insufficient evidence")
    )
    assert result.status_code == 200
    assert (await read(101, "pending"))["total"] == 22
    rejected = await read(105, "my", status="rejected")
    assert rejected["total"] == 1 and rejected["data"][0]["records"][0]["comment"] == "insufficient evidence"
    assert "operator_ua" not in rejected["data"][0]["records"][0]


@pytest.mark.asyncio
async def test_unsupported_business_and_unauthorized_enterprise_credit_fail_at_submission(local_flow):
    flow = local_flow
    template_id, reference = await create_approval(flow)
    async with flow.sessions() as db:
        sample = await db.get(ApprovalRequest, reference)
        code = sample.template.code
    flow.principal["user_id"] = 103
    payload = {
        "template_code": code,
        "biz_type": "quota_change",
        "title": "Invalid",
        "biz_detail": {"quota_account_id": 4001, "amount_quota_eq": "10"},
    }
    assert (await flow.client.post(f"{APPROVAL_BASE}/requests", json=payload)).status_code == 403
    flow.principal["user_id"] = 105
    for detail in (
        {"quota_account_id": 4006, "amount_quota_eq": "1"},
        {"quota_account_id": 4001, "amount_quota_eq": "0"},
    ):
        assert (
            await flow.client.post(f"{APPROVAL_BASE}/requests", json={**payload, "biz_detail": detail})
        ).status_code == 400
    assert (
        await flow.client.post(f"{APPROVAL_BASE}/requests", json={**payload, "biz_type": "budget_adjust"})
    ).status_code == 400
    flow.principal["user_id"] = 101
    for kind, mode, value in (
        ("budget_adjust", "role", "finance_admin"),
        ("quota_change", "user", "103"),
        ("quota_change", "department_admin", "11"),
        ("quota_change", "user", "0101"),
    ):
        response = await flow.client.post(
            f"{APPROVAL_BASE}/templates",
            json={
                "name": "Invalid template",
                "code": str(uuid4()),
                "biz_type": kind,
                "scope_type": "enterprise",
                "enterprise_id": 1,
                "steps": [{"step_order": 1, "approver_type": mode, "approver_value": value}],
            },
        )
        assert response.status_code in (400, 422), response.text
    async with flow.sessions() as db:
        assert (
            await db.scalar(
                select(func.count()).select_from(ApprovalRequest).where(ApprovalRequest.template_id == template_id)
            )
            == 1
        )


@pytest.mark.asyncio
async def test_invalid_costs_rejected_identically_by_publish_and_approval(local_flow):
    flow = local_flow
    async with flow.sessions.begin() as db:
        draft = clone(await db.get(ProviderAccountCostVersion, 6001), version_no=3, status="draft")
        db.add(draft)
        await db.flush()
    for version_id, reason in [
        (6002, "provider_cost_version_effective_interval_overlap"),
        (draft.id, "provider_cost_rate_lines_missing"),
    ]:
        async with flow.sessions() as db:
            version = await db.get(ProviderAccountCostVersion, version_id)
            with pytest.raises(CostingError) as exc:
                await publish_cost_version_draft(db, version=version, account_id=3101, approved_by_user_id=101)
            assert exc.value.code == reason
            await db.rollback()
        _, request_id = await create_approval(
            flow, biz_type="cost_version_publish", detail={"provider_account_id": 3101, "cost_version_id": version_id}
        )
        flow.principal["user_id"] = 101
        response = await flow.client.put(f"{APPROVAL_BASE}/requests/{request_id}/approve", json=decision())
        assert response.status_code == 409 and response.json()["data"]["error_code"] == reason, response.text
        assert await approval_evidence(flow, request_id) == ("pending", 0, 0)
        async with flow.sessions() as db:
            saved = await db.get(ProviderAccountCostVersion, version_id)
            assert saved.status == "draft"
            active, status = await effective_account_cost(
                db,
                enterprise_id=1,
                account_scope_key="enterprise:1",
                account_id=3101,
                at=datetime(2026, 9, 3, tzinfo=UTC),
            )
            assert status == "resolved" and active.id == 6001


@pytest.mark.asyncio
async def test_only_the_covering_cost_interval_can_be_shortened_and_boundaries_are_half_open(local_flow):
    async with local_flow.sessions.begin() as db:
        model = ProviderAccountCostVersion
        base = await db.get(model, 6001)
        rate = await db.get(ProviderAccountCostRateLine, 6011)
        start = base.effective_from
        versions = [base]
        for number in (3, 4):
            draft = clone(
                base,
                version_no=number,
                status="draft",
                effective_from=start + timedelta(days=(number - 2) * 30),
                effective_to=None,
            )
            db.add(draft)
            await db.flush()
            db.add(clone(rate, cost_version_id=draft.id))
            await publish_cost_version_draft(
                db, version=draft, account_id=3101, approved_by_user_id=101, supersede_active=True
            )
            versions.append(draft)
            assert base.effective_to == start + timedelta(days=30) and base.version == 2
        assert versions[1].effective_to == start + timedelta(days=60) and versions[2].effective_to is None
        for day, expected in ((29, 0), (30, 1), (59, 1), (60, 2)):
            row, status = await effective_account_cost(
                db,
                enterprise_id=1,
                account_scope_key="enterprise:1",
                account_id=3101,
                at=(start + timedelta(days=day)).replace(tzinfo=UTC),
            )
            assert status == "resolved" and row.id == versions[expected].id
