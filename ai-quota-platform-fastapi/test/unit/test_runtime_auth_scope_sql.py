"""Real SQL counts and authorization boundaries for request-local authentication joins."""

# Fixed times and isolated database events make counts independent of wall-clock and external services.
import asyncio

# 装配 AsyncIterator 依赖，使 test_runtime_auth_scope_sql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 UTC, datetime, timedelta 依赖，使 test_runtime_auth_scope_sql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 SimpleNamespace 依赖，使 test_runtime_auth_scope_sql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any, cast 依赖，使 test_runtime_auth_scope_sql 使用标准接口完成其职责
from typing import Any, cast

# 装配 pytest 依赖，使 test_runtime_auth_scope_sql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# Exercise the production tenant guard and adapters, including their real mapped JOIN predicates.
from app.core.database import EnterpriseAwareAsyncSession

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import set_enterprise_context

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import AccessKey, Department, Project, ProjectDepartmentAllocation

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.role，避免在本模块复制其规则
from app.domains.platform.models.role import Role

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import AccessKeyAuthenticator, AccessKeyKeyring, DomainRuntimeError, ScopeResolver


# The plaintext and pepper are inert fixture values, never deployment credentials.
NOW = datetime(2026, 9, 27, tzinfo=UTC)
# 为 runtime_auth_scope_sql 准备 RAW 场景数据
RAW = "bt2_diagnostic_key_for_sql_counts_0001"
# 为 runtime_auth_scope_sql 准备 RING 场景数据
RING = AccessKeyKeyring({"test": b"d" * 32}, active_key_id="test")


@pytest.fixture
async def auth_db(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[SimpleNamespace]:
    """Build disposable SQL tables and count SELECTs at the actual driver boundary."""
    # 为 auth_db 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 为 auth_db 准备 statements 场景数据
    statements: list[str] = []

    @event.listens_for(engine.sync_engine, "connect")
    def functions(connection: Any, _record: Any) -> None:
        """Preserve enterprise checks with SQLite's equivalent string function."""
        # Foreign keys are intentionally unenforced for corrupt cross-tenant reference cases.
        connection.create_function("CHAR_LENGTH", 1, len)

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def capture(_connection: Any, _cursor: Any, statement: str, _parameters: Any, _context: Any, _many: Any) -> None:
        """Count executed SELECTs, including automatic ORM relationship loaders."""
        # Setup writes and authorization fixture mutations do not inflate request read counts.
        if statement.lstrip().upper().startswith("SELECT"):
            # 通过 statements.append 维护 capture 的阶段集合，使后续成员处理基于最新状态
            statements.append(statement)

    # Authentication uses process UTC; scope continues to receive its independent caller time.
    monkeypatch.setattr("app.domains.runtime.utc_now", lambda: NOW)
    # 调用 set_enterprise_context 完成 auth_db 此阶段的边界操作
    set_enterprise_context(None)
    # 为 auth_db 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 逐轮处理 此处限定的输入，使 auth_db 按声明的范围推进
            for name in (
                "enterprises",
                "users",
                "roles",
                "departments",
                "projects",
                "project_department_allocations",
                "access_keys",
            ):
                # 等待 connection.run_sync 完成 auth_db 此阶段的边界操作
                await connection.run_sync(Base.metadata.tables[name].create)
        # Explicit primary keys keep the real SQL portable across SQLite integer type differences.
        async with sessions() as session, session.begin():
            # 调用 session.add_all 完成 auth_db 此阶段的边界操作
            session.add_all(
                [
                    Enterprise(id=7, name="Fixture", code="fixture", is_active=True),
                    Role(id=6, name="Custom", code="custom", enterprise_id=7),
                    User(
                        id=9,
                        username="fixture",
                        password_hash="inert",
                        enterprise_id=7,
                        department_id=3,
                        role="employee",
                        is_active=True,
                        requests_per_minute=17,
                        max_concurrency=2,
                    ),
                    Department(id=3, enterprise_id=7, name="Engineering", code="engineering", status="active"),
                    Project(
                        id=4, enterprise_id=7, name="Project", code="project", project_manager_id=9, lifecycle="active"
                    ),
                    ProjectDepartmentAllocation(
                        id=5,
                        enterprise_id=7,
                        project_id=4,
                        department_id=3,
                        status="active",
                        valid_from=NOW - timedelta(days=1),
                    ),
                    AccessKey(
                        id=1,
                        enterprise_id=7,
                        owner_user_id=9,
                        issuer_user_id=9,
                        name="Fixture",
                        scope_type="department",
                        department_id=3,
                        status="active",
                        key_prefix=RAW[:16],
                        key_hash=RING.digest(RAW),
                        pepper_key_id="test",
                        hash_version=1,
                        allowed_client_types=["api"],
                    ),
                ]
            )
        # 向调用方逐项交付 SimpleNamespace(sessions=sessions, statements=statements)
        yield SimpleNamespace(sessions=sessions, statements=statements)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # ContextVar isolation and engine cleanup make failures harmless to following tests.
        set_enterprise_context(None)
        # 完成 engine.dispose 的资源收尾，避免 auth_db 结束后继续占用该资源
        await engine.dispose()


async def change(db: SimpleNamespace, *changes: tuple[type[Any], dict[str, Any]]) -> None:
    """Commit fixture state outside measured request transactions."""
    # A new session prevents in-memory mutations from standing in for persisted authorization state.
    async with db.sessions() as session, session.begin():
        # 逐轮处理 changes，使 change 按声明的范围推进
        for model, values in changes:
            # 等待 session.execute 完成 change 此阶段的边界操作
            await session.execute(update(model).values(**values))


async def use_project(db: SimpleNamespace) -> None:
    """Bind the key to its valid project allocation without changing owner identity."""
    # Both project foreign identities are required by the existing scope shape constraint.
    await change(
        db,
        (AccessKey, dict(scope_type="project", department_id=None, project_id=4, project_department_allocation_id=5)),
    )


@pytest.mark.parametrize("project", [False, True])
@pytest.mark.parametrize("custom_role", [None, "enterprise", "system"])
@pytest.mark.parametrize("warm", [False, True])
async def test_success_uses_one_auth_read_without_relationship_graph(
    auth_db: SimpleNamespace, project: bool, custom_role: str | None, warm: bool
) -> None:
    """Cold and warm requests have fixed counts even with nested custom-role eager defaults."""
    # Optional graphs previously caused variable 4/5/6-query authentication costs.
    if project:
        # 等待 use_project 完成 test_success_uses_one_auth_read_without_relationship_graph 此阶段的边界操作
        await use_project(auth_db)
    # 依据 custom_role 区分处理路径，保证 test_success_uses_one_auth_read_without_relationship_graph 只执行适用分支
    if custom_role:
        # 等待 change 完成 test_success_uses_one_auth_read_without_relationship_graph 此阶段的边界操作
        await change(auth_db, (User, {"custom_role_id": 6}))
        # 依据 custom_role 区分处理路径，保证 test_success_uses_one_auth_read_without_relationship_graph 只执行适用分支
        if custom_role == "system":
            # 等待 change 完成 test_success_uses_one_auth_read_without_relationship_graph 此阶段的边界操作
            await change(auth_db, (Role, {"enterprise_id": None}))
    # 将数据库操作限定在 auth_db.sessions() 的生命周期内，由上下文完成退出处理
    async with auth_db.sessions() as session:
        # Retain strong references so the warm case genuinely retains its identity map.
        previous = await AccessKeyAuthenticator(RING).authenticate(session, RAW) if warm else None
        # 通过 auth_db.statements.clear 维护 test_success_uses_one_auth_read_without_relationship_graph 的阶段集合，使后续成员处理基于最新状态
        auth_db.statements.clear()
        # 为 success_uses_one_auth_read_without_relationship_graph 准备 authenticated 场景数据
        authenticated = await AccessKeyAuthenticator(RING).authenticate(session, RAW)
        # 核对 len、auth_db.statements 满足 success_uses_one_auth_read_without_relationship_graph 的预期契约
        assert len(auth_db.statements) == 1
        # Real callers consume scalar permissions/limits after authentication, with no lazy I/O.
        assert (authenticated.user.requests_per_minute, authenticated.user.max_concurrency) == (17, 2)
        # 为 success_uses_one_auth_read_without_relationship_graph 准备 scope 场景数据
        scope = await ScopeResolver().resolve(session, authenticated, client_type="api", now=NOW)
        # 核对 len、auth_db.statements、project 满足 success_uses_one_auth_read_without_relationship_graph 的预期契约
        assert len(auth_db.statements) == (3 if project else 2)
        # 核对 scope.accounting_scope.value、project 满足 success_uses_one_auth_read_without_relationship_graph 的预期契约
        assert scope.accounting_scope.value == ("project" if project else "department")
        # 核对 previous、previous.user、authenticated.user 满足 success_uses_one_auth_read_without_relationship_graph 的预期契约
        assert previous is None or previous.user is authenticated.user


# Every case preserves the original HMAC-before-owner-before-enterprise rejection priority.
@pytest.mark.parametrize(
    "changes,raw,code",
    [
        ([], "short", "invalid_access_key"),
        ([(AccessKey, {"status": "revoking"})], RAW, "invalid_access_key"),
        ([(AccessKey, {"expires_at": NOW})], RAW, "invalid_access_key"),
        ([(AccessKey, {"pepper_key_id": "missing"})], RAW, "invalid_access_key"),
        ([(User, {"is_active": False}), (Enterprise, {"is_active": False})], RAW + "wrong", "invalid_access_key"),
        ([(User, {"is_active": False}), (Enterprise, {"is_active": False})], RAW, "access_key_owner_unavailable"),
        ([(User, {"deleted_at": NOW})], RAW, "access_key_owner_unavailable"),
        ([(User, {"enterprise_id": 8})], RAW, "access_key_owner_unavailable"),
        ([(User, {"enterprise_id": None})], RAW, "access_key_owner_unavailable"),
        ([(AccessKey, {"owner_user_id": 999})], RAW, "access_key_owner_unavailable"),
        ([(Enterprise, {"is_active": False})], RAW, "enterprise_disabled"),
        ([(Enterprise, {"id": 8})], RAW, "enterprise_disabled"),
    ],
)
async def test_auth_rejection_priority_with_real_sql(
    auth_db: SimpleNamespace, changes: list[tuple[type[Any], dict[str, Any]]], raw: str, code: str
) -> None:
    """LEFT JOIN never removes a key whose owner or enterprise must produce a later error."""
    # Tenant corruption is deliberate fixture state, not a reliance on valid foreign keys for authorization.
    await change(auth_db, *changes)
    # 通过 auth_db.statements.clear 维护 test_auth_rejection_priority_with_real_sql 的阶段集合，使后续成员处理基于最新状态
    auth_db.statements.clear()
    # 将数据库操作限定在 auth_db.sessions() 的生命周期内，由上下文完成退出处理
    async with auth_db.sessions() as session:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 auth_rejection_priority_with_real_sql 通过
        with pytest.raises(DomainRuntimeError) as rejected:
            # 等待 AccessKeyAuthenticator(…).authenticate 完成 test_auth_rejection_priority_with_real_sql 此阶段的边界操作
            await AccessKeyAuthenticator(RING).authenticate(session, raw)
    # 核对 rejected.value.code、rejected.value.status_code、code 满足 auth_rejection_priority_with_real_sql 的预期契约
    assert (rejected.value.code, rejected.value.status_code) == (code, 401)
    # 核对 len、auth_db.statements、raw 满足 auth_rejection_priority_with_real_sql 的预期契约
    assert len(auth_db.statements) == (0 if raw == "short" else 1)


async def test_prefix_collision(auth_db: SimpleNamespace) -> None:
    """A colliding unavailable owner does not hide the HMAC match."""
    # The colliding key is valid but belongs to another secret and has no available owner.
    async with auth_db.sessions() as session, session.begin():
        # 通过 session.add 维护 test_prefix_collision 的阶段集合，使后续成员处理基于最新状态
        session.add(
            AccessKey(
                id=0,
                enterprise_id=7,
                owner_user_id=999,
                issuer_user_id=9,
                name="Collision",
                scope_type="department",
                department_id=3,
                status="active",
                key_prefix=RAW[:16],
                key_hash=RING.digest(RAW + "collision"),
                pepper_key_id="test",
                hash_version=1,
            )
        )
    # 将数据库操作限定在 auth_db.sessions() 的生命周期内，由上下文完成退出处理
    async with auth_db.sessions() as session:
        assert (await AccessKeyAuthenticator(RING).authenticate(session, RAW)).key.id == 1


@pytest.mark.parametrize("tenant", [7, 8])
async def test_request_tenant_guard_still_restricts_first_entity(auth_db: SimpleNamespace, tenant: int) -> None:
    """The first-entity tenant guard cannot be bypassed by an available joined owner."""
    # User and enterprise remain available; only request tenant context distinguishes these cases.
    set_enterprise_context(tenant)
    # 将数据库操作限定在 auth_db.sessions() 的生命周期内，由上下文完成退出处理
    async with auth_db.sessions() as session:
        # 依据 tenant 区分处理路径，保证 test_request_tenant_guard_still_restricts_first_entity 只执行适用分支
        if tenant == 8:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 request_tenant_guard_still_restricts_first_entity 通过
            with pytest.raises(DomainRuntimeError, match="invalid API key"):
                # 等待 AccessKeyAuthenticator(…).authenticate 完成 test_request_tenant_guard_still_restricts_first_entity 此…
                await AccessKeyAuthenticator(RING).authenticate(session, RAW)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 Await.user.enterprise_id、tenant、AccessKeyAuthenticator(…).authen… 满足 request_tenant_guard_still_restri…
            assert (await AccessKeyAuthenticator(RING).authenticate(session, RAW)).user.enterprise_id == tenant


# Joined project/allocation predicates must independently protect every authorization dimension.
@pytest.mark.parametrize(
    "model,values,code",
    [
        (User, {"department_id": None}, "user_scope_incomplete"),
        (Department, {"status": "disabled"}, "primary_department_unavailable"),
        (Department, {"enterprise_id": 8}, "primary_department_unavailable"),
        (Project, {"lifecycle": "completed"}, "access_key_scope_unavailable"),
        (Project, {"enterprise_id": 8}, "access_key_scope_unavailable"),
        (ProjectDepartmentAllocation, {"enterprise_id": 8}, "access_key_scope_unavailable"),
        (ProjectDepartmentAllocation, {"department_id": 99}, "access_key_scope_unavailable"),
        (ProjectDepartmentAllocation, {"project_id": 99}, "access_key_scope_unavailable"),
        (ProjectDepartmentAllocation, {"status": "frozen"}, "access_key_scope_unavailable"),
        (ProjectDepartmentAllocation, {"valid_from": NOW + timedelta(microseconds=1)}, "access_key_scope_unavailable"),
        (ProjectDepartmentAllocation, {"valid_until": NOW}, "access_key_scope_unavailable"),
    ],
)
async def test_scope_join_permission_boundaries(
    auth_db: SimpleNamespace, model: type[Any], values: dict[str, Any], code: str
) -> None:
    """Primary department validation retains priority over project/allocation checks."""
    # An explicit tenant context also exercises the guard that only filters the first JOIN entity.
    await use_project(auth_db)
    # 等待 change 完成 test_scope_join_permission_boundaries 此阶段的边界操作
    await change(auth_db, (model, values))
    # 调用 set_enterprise_context 完成 test_scope_join_permission_boundaries 此阶段的边界操作
    set_enterprise_context(7)
    # 将数据库操作限定在 auth_db.sessions() 的生命周期内，由上下文完成退出处理
    async with auth_db.sessions() as session:
        # 为 scope_join_permission_boundaries 准备 authenticated 场景数据
        authenticated = await AccessKeyAuthenticator(RING).authenticate(session, RAW)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 scope_join_permission_boundaries 通过
        with pytest.raises(DomainRuntimeError) as rejected:
            # 等待 ScopeResolver(…).resolve 完成 test_scope_join_permission_boundaries 此阶段的边界操作
            await ScopeResolver().resolve(session, authenticated, client_type="api", now=NOW)
        # 核对 rejected.value.code、rejected.value.status_code、code 满足 scope_join_permission_boundaries 的预期契约
        assert (rejected.value.code, rejected.value.status_code) == (code, 403)


async def test_scope_time_is_supplied_independently_and_frozen(auth_db: SimpleNamespace) -> None:
    """Scope accepts inclusive valid_from and freezes values while auth keeps its process clock."""
    # The key expires after process NOW, but before the separate scope time; auth must not use scope time.
    await use_project(auth_db)
    # 为 scope_time_is_supplied_independently_and_frozen 准备 scope_time 场景数据
    scope_time = NOW + timedelta(hours=1)
    # 等待 change 完成 test_scope_time_is_supplied_independently_and_frozen 此阶段的边界操作
    await change(
        auth_db,
        (AccessKey, {"expires_at": NOW + timedelta(minutes=1)}),
        (
            ProjectDepartmentAllocation,
            {"valid_from": scope_time, "valid_until": scope_time + timedelta(microseconds=1)},
        ),
    )
    # 将数据库操作限定在 auth_db.sessions() 的生命周期内，由上下文完成退出处理
    async with auth_db.sessions() as session:
        # 为 scope_time_is_supplied_independently_and_frozen 准备 authenticated 场景数据
        authenticated = await AccessKeyAuthenticator(RING).authenticate(session, RAW)
        # 为 scope_time_is_supplied_independently_and_frozen 准备 snapshot 场景数据
        snapshot = await ScopeResolver().resolve(session, authenticated, client_type="api", now=scope_time)
        # Changes to ORM identity do not mutate the already-returned accounting scope snapshot.
        authenticated.user.department_id = 99
        # 核对 snapshot.user_primary_department_id 满足 scope_time_is_supplied_independently_and_frozen 的预期契约
        assert snapshot.user_primary_department_id == 3
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 scope_time_is_supplied_independently_and_frozen 通过
        with pytest.raises(TypeError):
            # 为 scope_time_is_supplied_independently_and_frozen 准备 cast(dict[str, Any], snapshot.attributes)['access_ke…
            cast(dict[str, Any], snapshot.attributes)["access_key_prefix"] = "changed"


@pytest.mark.parametrize(
    "model,values,code",
    [
        (AccessKey, {"status": "revoking"}, "invalid_access_key"),
        (User, {"is_active": False}, "access_key_owner_unavailable"),
        (Enterprise, {"is_active": False}, "enterprise_disabled"),
    ],
)
async def test_concurrent_change_is_visible_to_next_request(
    auth_db: SimpleNamespace, model: type[Any], values: dict[str, Any], code: str
) -> None:
    """A committed invalidation cannot be hidden by a cross-request authentication cache."""
    # Barriers order two independent tasks without pretending SQLite tests MySQL locking semantics.
    first_done, changed = asyncio.Event(), asyncio.Event()
    # 为 concurrent_change_is_visible_to_next_request 准备 authenticator 场景数据
    authenticator = AccessKeyAuthenticator(RING)

    async def requests() -> None:
        """Reuse the runtime adapter across fresh request sessions, as the application does."""
        # Complete the first session before the other task commits revocation.
        async with auth_db.sessions() as session:
            # 等待 authenticator.authenticate 完成 requests 此阶段的边界操作
            await authenticator.authenticate(session, RAW)
        # 调用 first_done.set 完成 requests 此阶段的边界操作
        first_done.set()
        # 等待 changed.wait 完成 requests 此阶段的边界操作
        await changed.wait()
        # 将数据库操作限定在 auth_db.sessions() 的生命周期内，由上下文完成退出处理
        async with auth_db.sessions() as session:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 requests 通过
            with pytest.raises(DomainRuntimeError) as rejected:
                # 等待 authenticator.authenticate 完成 requests 此阶段的边界操作
                await authenticator.authenticate(session, RAW)
        # 核对 rejected.value.code、code 满足 requests 的预期契约
        assert rejected.value.code == code

    async def invalidation() -> None:
        """Commit the permission change between the two requests."""
        # Independent session commit provides persisted evidence, not mutated shared ORM state.
        await first_done.wait()
        # 等待 change 完成 invalidation 此阶段的边界操作
        await change(auth_db, (model, values))
        # 调用 changed.set 完成 invalidation 此阶段的边界操作
        changed.set()

    # Bound task completion so a failing authorization path cannot leave the suite hanging.
    await asyncio.wait_for(asyncio.gather(requests(), invalidation()), timeout=5)
