"""User administration and gateway-limit workflows across role boundaries."""

# 模块说明：实现 test_be08_platform_users 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 test_be08_platform_users 使用标准接口完成其职责
from datetime import datetime

# 装配 json 依赖，使 test_be08_platform_users 使用标准接口完成其职责
import json

# 装配 pytest 依赖，使 test_be08_platform_users 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import users as api

# 复用真实实现 app.domains.platform.schemas.user，避免在本模块复制其规则
from app.domains.platform.schemas.user import (
    UserCreateRequest,
    UserRateLimitBatchUpdateRequest,
    UserRateLimitUpdateRequest,
    UserUpdateRequest,
)

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session, user


# 业务意图：为测试场景构造 方法 target 所需的输入、状态或替身。
def target(user_id=10, role="employee"):
    """为测试场景构造 方法 target 所需的输入、状态或替身。"""
    # 调用 user 获取 value，供后续业务分支继续处理。
    value = user(role, enterprise_id=7)
    # 准备 value.id，作为当前流程的中间状态或输出数据。
    value.id = user_id
    # 准备 value.username，作为当前流程的中间状态或输出数据。
    value.username = f"user-{user_id}"
    # 准备 value.email，作为当前流程的中间状态或输出数据。
    value.email = f"user-{user_id}@example.test"
    # 准备 value.deleted_at，作为当前流程的中间状态或输出数据。
    value.deleted_at = None
    # 准备 value.to_dict，作为当前流程的中间状态或输出数据。
    value.to_dict = lambda: {
        "id": value.id,
        "username": value.username,
        "role": value.role,
        "enterprise_id": value.enterprise_id,
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：为测试场景构造 方法 payload 所需的输入、状态或替身。
def mock_update_locks(monkeypatch: pytest.MonkeyPatch, actor, target_user) -> None:
    """Keep API permission matrix doubles separate from real row-lock regression tests."""
    # 矩阵用例只验证授权组合；独立数据库测试负责事务和新鲜读取。
    actor.auth_version = 0
    # 为 mock_update_locks 准备 actor.is_active 场景数据
    actor.is_active = True

    # 定义异步函数 load，接收 _db, user_id
    async def load(_db, user_id):
        # 严格按身份返回操作者或目标，避免用同一替身掩盖越权判断。
        return actor if user_id == actor.id else target_user

    # 为 mock_update_locks 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(api.two_factor, "locked_user", load)


def payload(response):
    """为测试场景构造 方法 payload 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.loads(response.body)


# 业务意图：封装测试场景使用的类型 RecordingSession 状态、数据或协议替身。
class RecordingSession(Session):
    """封装测试场景使用的类型 RecordingSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *args, **kwargs):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(*args, **kwargs)
        # 准备 self.statements，作为当前流程的中间状态或输出数据。
        self.statements = []

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.statements.append(statement)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await super().execute(statement)


# 业务意图：验证 方法 test_user_list_obeys_admin_filters_and_employee_denial 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_user_list_obeys_admin_filters_and_employee_denial() -> None:
    """验证 方法 test_user_list_obeys_admin_filters_and_employee_denial 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 target 获取 row，供后续业务分支继续处理。
    row = target()
    # 调用 RecordingSession 获取 db，供后续业务分支继续处理。
    db = RecordingSession((Result((row,)), Result((1,))))
    # 调用 list_users 获取 response，供后续业务分支继续处理。
    response = await api.list_users(
        page=2,
        per_page=10,
        keyword="user",
        role="employee",
        enterprise_id=7,
        current_user=user("admin"),
        db=db,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["code"] == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["data"] == {"users": [row.to_dict()], "total": 1, "page": 2, "per_page": 10}
    # 调用 lower 获取 sql，供后续业务分支继续处理。
    sql = str(db.statements[0].compile()).replace("`", "").lower()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "order by users.id" in sql
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "desc" not in sql.split("order by", 1)[1]
    # 调用 list_users 获取 denied，供后续业务分支继续处理。
    denied = await api.list_users(current_user=user("employee"), db=Session())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(denied)["code"] == 403


# 业务意图：负责人下拉按角色过滤，不能忽略筛选或扩大企业/部门可见范围。
@pytest.mark.asyncio
@pytest.mark.parametrize("actor_role", ["enterprise_owner", "department_admin"])
async def test_user_role_filter_narrows_authorized_list_and_count(actor_role: str) -> None:
    """负责人下拉按角色过滤，不能忽略筛选或扩大企业/部门可见范围。"""
    # 调用 RecordingSession 获取 db，供后续业务分支继续处理。
    db = RecordingSession((Result(), Result((0,))))
    # 调用 list_users 获取 response，供后续业务分支继续处理。
    response = await api.list_users(
        page=1, per_page=20, keyword="", role="project_manager", enterprise_id=7, current_user=user(actor_role), db=db
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["data"]["total"] == 0
    # 遍历 db.statements，逐项执行当前集合的处理逻辑。
    for statement in db.statements:
        # 调用 compile 获取 compiled，供后续业务分支继续处理。
        compiled = statement.compile(compile_kwargs={"literal_binds": True})
        # 调用 str 获取 sql，供后续业务分支继续处理。
        sql = str(compiled)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "users.role = 'project_manager'" in sql
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "users.enterprise_id = 7" in sql
        # 根据 actor_role == 'department_admin' 选择对应业务分支。
        if actor_role == "department_admin":
            # 保证内部不变量成立，避免无效状态继续传播。
            assert "users.role = 'employee'" in sql
            # 保证内部不变量成立，避免无效状态继续传播。
            assert "users.department_id =" in sql


# 业务意图：验证 方法 test_add_user_runs_uniqueness_role_service_and_audit 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "actor_role,actor_enterprise,created_role",
    [
        ("admin", None, "enterprise_owner"),
        ("enterprise_owner", 7, "employee"),
    ],
)
async def test_add_user_runs_uniqueness_role_service_and_audit(
    monkeypatch,
    actor_role: str,
    actor_enterprise: int | None,
    created_role: str,
) -> None:
    """验证 方法 test_add_user_runs_uniqueness_role_service_and_audit 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 target 获取 created，供后续业务分支继续处理。
    created = target(role=created_role)
    # 调用 user 获取 actor，供后续业务分支继续处理。
    actor = user(actor_role, enterprise_id=actor_enterprise)
    # 准备 service_calls，作为当前流程的中间状态或输出数据。
    service_calls = []
    # 准备 audit_calls，作为当前流程的中间状态或输出数据。
    audit_calls = []

    # 业务意图：为测试场景构造 方法 create_user 所需的输入、状态或替身。
    async def create_user(_db, **values):
        """为测试场景构造 方法 create_user 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        service_calls.append(values)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"id": created.id}

    # 业务意图：为测试场景构造 方法 audit 所需的输入、状态或替身。
    async def audit(_db, **values):
        """为测试场景构造 方法 audit 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        audit_calls.append(values)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "create_user", create_user)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", audit)
    # 调用 UserCreateRequest 获取 body，供后续业务分支继续处理。
    body = UserCreateRequest(
        username="employee-10",
        password="strong-password",
        email="employee-10@example.test",
        role=created_role,
        enterprise_id=7,
        department_id=3,
        requests_per_minute=60,
        max_concurrency=4,
    )
    # 调用 add_user 获取 response，供后续业务分支继续处理。
    response = await api.add_user(
        body,
        current_user=actor,
        db=Session((Result(), Result(), Result((created,)))),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["code"] == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(response)["data"]["id"] == 10
    # 保证内部不变量成立，避免无效状态继续传播。
    assert service_calls[0]["requests_per_minute"] == 60
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_calls[0]["action"] == "user.create"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_calls[0]["enterprise_id"] == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_calls[0]["target_id"] == created.id

    # 调用 add_user 获取 duplicate，供后续业务分支继续处理。
    duplicate = await api.add_user(
        body,
        current_user=actor,
        db=Session((Result((created,)),)),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(duplicate)["code"] == 400


# 业务意图：Search real persisted rows by username, email or employee number and exclude deleted users.
@pytest.mark.asyncio
@pytest.mark.parametrize("keyword", ["qa-search", "qa@example.test", "EMP001"])
async def test_user_search_matches_identity_fields_and_pagination_total(keyword: str) -> None:
    """Search real persisted rows by username, email or employee number and exclude deleted users."""
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with engine.begin() as connection:
            # 调用 run_sync 完成当前阶段的外部交互或状态处理。
            await connection.run_sync(api.User.__table__.create)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with AsyncSession(engine) as db:
            # 调用 add_all 完成当前阶段的外部交互或状态处理。
            db.add_all(
                [
                    api.User(
                        username="qa-search", email="qa@example.test", employee_no="EMP001", password_hash="unused"
                    ),
                    api.User(
                        username="unrelated", email="other@example.test", employee_no="EMP002", password_hash="unused"
                    ),
                    api.User(
                        username="deleted-qa-search",
                        email="deleted-qa@example.test",
                        employee_no="EMP001-old",
                        password_hash="unused",
                        deleted_at=datetime(2026, 9, 12),
                    ),
                ]
            )
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
            # 遍历 [(1, ['qa-search']), (2, [])]，逐项执行当前集合的处理逻辑。
            for page, expected_names in [(1, ["qa-search"]), (2, [])]:
                # 调用 list_users 获取 response，供后续业务分支继续处理。
                response = await api.list_users(
                    page=page,
                    per_page=1,
                    keyword=keyword,
                    role="",
                    enterprise_id=None,
                    current_user=user("admin", enterprise_id=None),
                    db=db,
                )
                # 准备 data，作为当前流程的中间状态或输出数据。
                data = payload(response)["data"]
                # 保证内部不变量成立，避免无效状态继续传播。
                assert [row["username"] for row in data["users"]] == expected_names
                # 保证内部不变量成立，避免无效状态继续传播。
                assert data["total"] == 1
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：验证 方法 test_single_and_batch_gateway_limit_updates_are_audited 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_single_and_batch_gateway_limit_updates_are_audited(monkeypatch) -> None:
    """验证 方法 test_single_and_batch_gateway_limit_updates_are_audited 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (first, second)，作为当前流程的中间状态或输出数据。
    first, second = target(10), target(11)
    # 准备 updates，作为当前流程的中间状态或输出数据。
    updates = []
    # 准备 audits，作为当前流程的中间状态或输出数据。
    audits = []

    # 业务意图：为测试场景构造 方法 update_user 所需的输入、状态或替身。
    async def update_user(_db, user_id, **values):
        """为测试场景构造 方法 update_user 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        updates.append((user_id, values))

    # 业务意图：为测试场景构造 方法 update_batch 所需的输入、状态或替身。
    async def update_batch(_db, user_ids, **values):
        """为测试场景构造 方法 update_batch 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        updates.append((tuple(user_ids), values))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return user_ids

    # 业务意图：为测试场景构造 方法 audit 所需的输入、状态或替身。
    async def audit(_db, **values):
        """为测试场景构造 方法 audit 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        audits.append(values)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "update_user", update_user)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "update_user_limits_batch", update_batch)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", audit)

    # 调用 update_user_limits 获取 single，供后续业务分支继续处理。
    single = await api.update_user_limits(
        10,
        UserRateLimitUpdateRequest(requests_per_minute=120, max_concurrency=8),
        current_user=user("admin"),
        db=Session((Result((first,)), Result((first,)))),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(single)["data"]["id"] == 10
    # 调用 batch_update_user_limits 获取 batch，供后续业务分支继续处理。
    batch = await api.batch_update_user_limits(
        UserRateLimitBatchUpdateRequest(user_ids=[10, 11, 10], requests_per_minute=200, max_concurrency=10),
        current_user=user("admin"),
        db=Session((Result((first, second)),)),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(batch)["data"] == {"updated_count": 2, "user_ids": [10, 11]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updates[0] == (10, {"requests_per_minute": 120, "max_concurrency": 8})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updates[1][0] == (10, 11)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {item["action"] for item in audits} == {"user.rate_limit.update", "user.rate_limit.batch_update"}

    # 调用 update_user_limits 获取 empty，供后续业务分支继续处理。
    empty = await api.update_user_limits(10, UserRateLimitUpdateRequest(), current_user=user("admin"), db=Session())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(empty)["code"] == 400


# 业务意图：验证 方法 test_get_update_and_delete_user_authorization_and_services 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_get_update_and_delete_user_authorization_and_services(monkeypatch) -> None:
    """验证 方法 test_get_update_and_delete_user_authorization_and_services 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 target 获取 row，供后续业务分支继续处理。
    row = target()
    # 准备 audit_actions，作为当前流程的中间状态或输出数据。
    audit_actions = []

    # 业务意图：为测试场景构造 方法 update_user 所需的输入、状态或替身。
    async def update_user(_db, _user_id, **values):
        """为测试场景构造 方法 update_user 所需的输入、状态或替身。"""
        # 准备 row.email，作为当前流程的中间状态或输出数据。
        row.email = values["email"]

    # 业务意图：为测试场景构造 方法 delete_user 所需的输入、状态或替身。
    async def delete_user(_db, _user_id):
        """为测试场景构造 方法 delete_user 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：为测试场景构造 方法 audit 所需的输入、状态或替身。
    async def audit(_db, **values):
        """为测试场景构造 方法 audit 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        audit_actions.append(values["action"])

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "update_user", update_user)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.UserService, "delete_user", delete_user)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", audit)

    # 调用 get_user 获取 detail，供后续业务分支继续处理。
    detail = await api.get_user(10, current_user=user("admin"), db=Session((Result((row,)),)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(detail)["data"]["id"] == 10
    # 调用 update_user 获取 updated，供后续业务分支继续处理。
    # 提供明确的锁定用户快照，保留本例原有的服务/审计替身边界。
    actor = user("admin")
    # 调用 mock_update_locks 完成 test_get_update_and_delete_user_authorization_and_services 此阶段的边界操作
    mock_update_locks(monkeypatch, actor, row)
    # 为 get_update_and_delete_user_authorization_and_services 准备 updated 场景数据
    updated = await api.update_user(
        10,
        UserUpdateRequest(email="new@example.test", position="Engineer"),
        current_user=actor,
        db=Session((Result((row,)), Result(), Result((row,)))),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(updated)["data"]["id"] == 10
    # 调用 delete_user 获取 deleted，供后续业务分支继续处理。
    deleted = await api.delete_user(10, current_user=user("admin"), db=Session((Result((row,)),)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(deleted)["code"] == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_actions == ["user.update", "user.delete"]

    # 调用 delete_user 获取 self_delete，供后续业务分支继续处理。
    self_delete = await api.delete_user(9, current_user=user("admin"), db=Session((Result((target(9),)),)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(self_delete)["code"] == 400


# 业务意图：验证 方法 test_missing_or_out_of_scope_users_fail_without_service_calls 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_missing_or_out_of_scope_users_fail_without_service_calls() -> None:
    """验证 方法 test_missing_or_out_of_scope_users_fail_without_service_calls 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 get_user 获取 missing，供后续业务分支继续处理。
    missing = await api.get_user(99, current_user=user("admin"), db=Session())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(missing)["code"] == 404
    # 调用 target 获取 admin_target，供后续业务分支继续处理。
    admin_target = target(10, "admin")
    # 调用 get_user 获取 denied，供后续业务分支继续处理。
    denied = await api.get_user(10, current_user=user("enterprise_owner"), db=Session((Result((admin_target,)),)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(denied)["code"] == 403
    # 调用 batch_update_user_limits 获取 missing_batch，供后续业务分支继续处理。
    missing_batch = await api.batch_update_user_limits(
        UserRateLimitBatchUpdateRequest(user_ids=[10, 11], max_concurrency=2),
        current_user=user("admin"),
        db=Session((Result((target(10),)),)),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload(missing_batch)["code"] == 404
