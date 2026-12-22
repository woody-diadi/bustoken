"""PY-11：验证真实 ORM 批量策略读取的往返次数、选择结果和失败边界。"""

# 使用独立内存数据库和合成发布记录，不访问业务库或制造 API 负载。
from __future__ import annotations

# 装配 AsyncIterator, Iterator, Sequence 依赖，使 test_provider_cap_policy_batch 使用标准接口完成其职责
from collections.abc import AsyncIterator, Iterator, Sequence

# 装配 contextmanager 依赖，使 test_provider_cap_policy_batch 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 UTC, datetime 依赖，使 test_provider_cap_policy_batch 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_provider_cap_policy_batch 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 test_provider_cap_policy_batch 使用标准接口完成其职责
from typing import Any

# SQL 计数在真实驱动边界完成，保留 ORM 会话的企业过滤与自动 flush。
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import MetaData, event, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import EnterpriseAwareAsyncSession

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import get_current_enterprise_id, is_current_admin, set_enterprise_context

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderUsageCapPolicy as Policy

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderUsageCapPolicyLine as Line

# 复用真实实现 app.domains.supply.provider_cap_repository，避免在本模块复制其规则
from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository, _policy_from_rows

# 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import ProviderCapConflictError, ProviderCapLine, policy_checksum


# 夹具只创建两张生产策略表；父表定义保留供解析外键，SQLite 不承担 MySQL 锁语义验收。
@pytest.fixture
async def cap_db() -> AsyncIterator[tuple[async_sessionmaker[EnterpriseAwareAsyncSession], AsyncEngine]]:
    """提供独立企业过滤会话，保留生产列、唯一键和 CHECK。"""
    # 复制元数据不修改生产模型；外键父表只复制定义，不创建或写入。
    metadata = MetaData()
    # 逐轮处理 Base.metadata.tables.values，使 cap_db 按声明的范围推进
    for table in Base.metadata.tables.values():
        # 调用 table.to_metadata 完成 cap_db 此阶段的边界操作
        table.to_metadata(metadata)
    # 为 cap_db 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 为 cap_db 准备 previous 场景数据
    previous = get_current_enterprise_id(), is_current_admin()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 每项测试拥有独立数据库，合成 ID 显式指定，不依赖 BIGINT 自增兼容。
        async with engine.begin() as connection:
            # 等待 connection.run_sync 完成 cap_db 此阶段的边界操作
            await connection.run_sync(
                metadata.create_all,
                tables=[metadata.tables[Policy.__tablename__], metadata.tables[Line.__tablename__]],
            )
        # 调用 set_enterprise_context 完成 cap_db 此阶段的边界操作
        set_enterprise_context(7)
        # 向调用方逐项交付 (async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=…
        yield async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=False), engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 恢复调用方上下文并释放全部私有连接，不清理其它测试或用户数据。
        set_enterprise_context(*previous)
        # 完成 engine.dispose 的资源收尾，避免 cap_db 结束后继续占用该资源
        await engine.dispose()


# 生成真实发布字段；明细故意逆序入库，以验证读取保持供应商排序。
def _entry(
    policy_id: int,
    *,
    enterprise: int = 7,
    scope: str = "enterprise",
    scope_id: int = 7,
    version: int | None = None,
    start: str = "2026-09-01T00:00:00+00:00",
    end: str | None = None,
    status: str = "published",
    empty: bool = False,
) -> tuple[Policy, list[Line]]:
    """构造可持久化的策略及明细，校验和使用生产规则。"""
    # 12 位比例与数据库 Decimal 精度一致，避免种子格式改变校验和。
    values = (
        () if empty else (ProviderCapLine(1, Decimal("0.600000000000")), ProviderCapLine(2, Decimal("0.400000000000")))
    )
    # 为 _entry 准备 row 场景数据
    row = Policy(
        id=policy_id,
        enterprise_id=enterprise,
        scope_type=scope,
        scope_id=scope_id,
        version_no=version if version is not None else policy_id,
        status=status,
        effective_from_cycle_key=start,
        effective_to_cycle_key=end,
        unlisted_provider_mode="deny",
        checksum=policy_checksum(values) if status != "draft" else None,
        created_by_user_id=9,
        approved_by_user_id=9 if status != "draft" else None,
        published_at=datetime(2026, 8, 1, tzinfo=UTC) if status != "draft" else None,
    )
    # 每项记录有稳定的显式主键；字段值之外不准备账户或请求副作用。
    lines = [
        Line(
            id=policy_id * 10 + index,
            enterprise_id=enterprise,
            policy_id=policy_id,
            provider_id=line.provider_id,
            ratio=line.ratio,
        )
        for index, line in enumerate(reversed(values), 1)
    ]
    # 将 row、lines 交还调用方，作为 _entry 的处理结果
    return row, lines


# 种子事务与查询计数边界分开，INSERT 和 DDL 不计作加载收益。
async def _seed(
    factory: async_sessionmaker[EnterpriseAwareAsyncSession], entries: Sequence[tuple[Policy, list[Line]]]
) -> None:
    """提交有限合成策略记录。"""
    # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
    async with factory.begin() as session:
        # 逐轮处理 entries，使 _seed 按声明的范围推进
        for row, lines in entries:
            # 通过 session.add 维护 _seed 的阶段集合，使后续成员处理基于最新状态
            session.add(row)
            # 调用 session.add_all 完成 _seed 此阶段的边界操作
            session.add_all(lines)


# 观察 SQL 形状而不保存参数，确保断言的是实际执行次数而非生成语句次数。
@contextmanager
def _statements(engine: AsyncEngine) -> Iterator[list[str]]:
    """在指定调用窗口记录驱动 SQL。"""
    # 为 _statements 准备 values 场景数据
    values: list[str] = []

    # 回调只留 SQL 模板，避免请求、凭据或参数进入测试报告。
    def observe(_connection: Any, _cursor: Any, statement: str, _parameters: Any, _context: Any, _many: Any) -> None:
        # 通过 values.append 维护 observe 的阶段集合，使后续成员处理基于最新状态
        values.append(" ".join(statement.lower().split()))

    # 调用 event.listen 完成 _statements 此阶段的边界操作
    event.listen(engine.sync_engine, "before_cursor_execute", observe)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 values
        yield values
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 无论被测逻辑是否抛错，都移除本项监听器。
        event.remove(engine.sync_engine, "before_cursor_execute", observe)


# 从真实网关入口执行加载，避免只有仓储新增方法通电而网关仍逐条查询。
@pytest.mark.parametrize("size", [0, 1, 2, 20, 500, 501, 1001])
async def test_gateway_batches_actual_policy_queries(cap_db: tuple[Any, AsyncEngine], size: int) -> None:
    """网关一次策略查询加最多每 500 个 ID 一次明细查询。"""
    # 为 gateway_batches_actual_policy_queries 准备 (factory, engine) 场景数据
    factory, engine = cap_db
    # 等待 _seed 完成 test_gateway_batches_actual_policy_queries 此阶段的边界操作
    await _seed(factory, [_entry(i) for i in range(1, size + 1)])
    # 为 gateway_batches_actual_policy_queries 准备 lifecycle 场景数据
    lifecycle = SqlAlchemyGatewayLifecycle(factory, redis=object())
    # 只测一项串行功能调用，不记录耗时或运行到达循环。
    with _statements(engine) as statements:
        # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
        async with factory.begin() as session:
            # 保留 result 的实际执行结果，供 gateway_batches_actual_policy_queries 核对行为
            result = await lifecycle._provider_cap_policy(
                session,
                SqlAlchemyProviderCapRepository(session),
                enterprise_id=7,
                access_key_id=11,
                department_id=5,
                cycle_key="2026-09-01T00:00:00+00:00",
            )
    # 核对 result.id、size 满足 gateway_batches_actual_policy_queries 的预期契约
    assert (result.id if result is not None else None) == (size if size else None)
    # 核对 len、statements、size 满足 gateway_batches_actual_policy_queries 的预期契约
    assert len(statements) == 1 + (size + 499) // 500
    # 核对 sum、size、sql、statements 满足 gateway_batches_actual_policy_queries 的预期契约
    assert sum(" from provider_usage_cap_policy_lines " in sql for sql in statements) == (size + 499) // 500
    # 核对 all、sql.startswith、statements 满足 gateway_batches_actual_policy_queries 的预期契约
    assert all(sql.startswith("select ") for sql in statements)
    # 核对 all、sql、statements、sql.split 满足 gateway_batches_actual_policy_queries 的预期契约
    assert all("enterprise_id" in sql.split(" where ")[1] for sql in statements)


# 覆盖空集合及非 SQL 父行排序；批量快照必须逐字段等于原单条路径。
async def test_batch_equals_single_reads_in_original_parent_order(cap_db: tuple[Any, AsyncEngine]) -> None:
    """保留调用方父行顺序与每组明细的供应商排序。"""
    # 为 batch_equals_single_reads_in_original_parent_order 准备 (factory, engine) 场景数据
    factory, engine = cap_db
    # 等待 _seed 完成 test_batch_equals_single_reads_in_original_parent_order 此阶段的边界操作
    await _seed(factory, [_entry(1), _entry(2), _entry(3, empty=True)])
    # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
    async with factory.begin() as session:
        # 为 batch_equals_single_reads_in_original_parent_order 准备 repository 场景数据
        repository = SqlAlchemyProviderCapRepository(session)
        # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
        rows = (await session.execute(select(Policy).order_by(Policy.id.desc()))).scalars().all()
        # 为 batch_equals_single_reads_in_original_parent_order 准备 expected 场景数据
        expected = tuple([await repository.policy_by_id(int(row.id)) for row in rows])
        # 明细为空也保留原构造语义，不借优化新增发布校验。
        actual = await repository.policies_from_rows(rows)
        # 核对 actual、expected 满足 batch_equals_single_reads_in_original_parent_order 的预期契约
        assert actual == expected
        # 核对 policy.id、actual 满足 batch_equals_single_reads_in_original_parent_order 的预期契约
        assert [policy.id for policy in actual] == [3, 2, 1]
        # 核对 line.provider_id、policy、actual、policy.lines 满足 batch_equals_single_reads_in_original_parent_order 的预期契约
        assert [[line.provider_id for line in policy.lines] for policy in actual] == [[], [1, 2], [1, 2]]
        # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
        with _statements(engine) as statements:
            # 核对 repository.policies_from_rows 满足 batch_equals_single_reads_in_original_parent_order 的预期契约
            assert await repository.policies_from_rows([]) == ()
        # 核对 statements 满足 batch_equals_single_reads_in_original_parent_order 的预期契约
        assert statements == []


# 作用域完整覆盖、最高生效版本、生命周期过滤与企业过滤在网关原解析器中保持。
@pytest.mark.parametrize(
    "case,expected_id",
    [
        ("enterprise", 1),
        ("department", 2),
        ("key", 3),
        ("version", 4),
        ("unrelated", None),
        ("other-enterprise", 1),
        ("inactive", 1),
        ("context-mismatch", None),
    ],
)
async def test_gateway_policy_selection_unchanged(
    cap_db: tuple[Any, AsyncEngine], case: str, expected_id: int | None
) -> None:
    """批量加载不修改覆盖、周期或企业边界。"""
    # 为 gateway_policy_selection_unchanged 准备 (factory, _engine) 场景数据
    factory, _engine = cap_db
    # 为 gateway_policy_selection_unchanged 准备 entries 场景数据
    entries = [_entry(1)]
    # 每组只改变一种选择条件，未被选中的策略仍是完整候选。
    if case in {"department", "key", "version"}:
        # 通过 entries.append 维护 test_gateway_policy_selection_unchanged 的阶段集合，使后续成员处理基于最新状态
        entries.append(_entry(2, scope="department", scope_id=5))
    # 依据 case 区分处理路径，保证 test_gateway_policy_selection_unchanged 只执行适用分支
    if case in {"key", "version"}:
        # 通过 entries.append 维护 test_gateway_policy_selection_unchanged 的阶段集合，使后续成员处理基于最新状态
        entries.append(_entry(3, scope="access_key", scope_id=11))
    # 依据 case 区分处理路径，保证 test_gateway_policy_selection_unchanged 只执行适用分支
    if case == "version":
        # 通过 entries.extend 维护 test_gateway_policy_selection_unchanged 的阶段集合，使后续成员处理基于最新状态
        entries.extend(
            [
                _entry(4, scope="access_key", scope_id=11),
                _entry(5, scope="access_key", scope_id=11, start="2026-10-01T00:00:00+00:00"),
                _entry(6, scope="access_key", scope_id=11, end="2026-08-01T00:00:00+00:00"),
            ]
        )
    # 依据 case 区分处理路径，保证 test_gateway_policy_selection_unchanged 只执行适用分支
    elif case == "unrelated":
        # 为 gateway_policy_selection_unchanged 准备 entries 场景数据
        entries = [_entry(1, scope="department", scope_id=999)]
    # 依据 case 区分处理路径，保证 test_gateway_policy_selection_unchanged 只执行适用分支
    elif case == "other-enterprise":
        # 为 gateway_policy_selection_unchanged 准备 other 场景数据
        other = _entry(8, enterprise=8, scope_id=8)
        # 为 gateway_policy_selection_unchanged 准备 other[0].checksum 场景数据
        other[0].checksum = "0" * 64
        # 通过 entries.append 维护 test_gateway_policy_selection_unchanged 的阶段集合，使后续成员处理基于最新状态
        entries.append(other)
    # 依据 case 区分处理路径，保证 test_gateway_policy_selection_unchanged 只执行适用分支
    elif case == "inactive":
        # 通过 entries.extend 维护 test_gateway_policy_selection_unchanged 的阶段集合，使后续成员处理基于最新状态
        entries.extend(
            [
                _entry(2, scope="access_key", scope_id=11, status="draft"),
                _entry(3, scope="access_key", scope_id=11, status="retired"),
            ]
        )
    # 等待 _seed 完成 test_gateway_policy_selection_unchanged 此阶段的边界操作
    await _seed(factory, entries)
    # 依据 case 区分处理路径，保证 test_gateway_policy_selection_unchanged 只执行适用分支
    if case == "context-mismatch":
        # 调用 set_enterprise_context 完成 test_gateway_policy_selection_unchanged 此阶段的边界操作
        set_enterprise_context(8)
    # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
    async with factory.begin() as session:
        # 依据 case 区分处理路径，保证 test_gateway_policy_selection_unchanged 只执行适用分支
        if case in {"unrelated", "context-mismatch"}:
            # 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
            from app.domains.accounting.gateway_runtime import GatewayStateError

            # 为 gateway_policy_selection_unchanged 准备 code 场景数据
            code = "enterprise_scope_invalid" if case == "context-mismatch" else "provider_cap_policy_unavailable"
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 gateway_policy_selection_unchanged 通过
            with pytest.raises(GatewayStateError, match=code):
                # 等待 SqlAlchemyGatewayLifecycle(…)._provider_cap_policy 完成 test_gateway_policy_selection_unchanged 此阶段的…
                await SqlAlchemyGatewayLifecycle(factory, redis=object())._provider_cap_policy(
                    session,
                    SqlAlchemyProviderCapRepository(session),
                    enterprise_id=7,
                    access_key_id=11,
                    department_id=5,
                    cycle_key="2026-09-01T00:00:00+00:00",
                )
            # 在 test_gateway_policy_selection_unchanged 此路径结束处理，避免落入后续不适用的操作
            return
        # 保留 result 的实际执行结果，供 gateway_policy_selection_unchanged 核对行为
        result = await SqlAlchemyGatewayLifecycle(factory, redis=object())._provider_cap_policy(
            session,
            SqlAlchemyProviderCapRepository(session),
            enterprise_id=7,
            access_key_id=11,
            department_id=5,
            cycle_key="2026-09-01T00:00:00+00:00",
        )
    # 核对 expected_id、result.id 满足 gateway_policy_selection_unchanged 的预期契约
    assert (result.id if result is not None else None) == expected_id


# 未被最终选中的坏策略必须继续失败，包括明细转换与策略校验的先后顺序。
@pytest.mark.parametrize("reverse", [False, True])
async def test_bad_candidates_keep_original_error_order(cap_db: tuple[Any, AsyncEngine], reverse: bool) -> None:
    """后面的坏明细不能抢在前面策略的坏 checksum 之前抛错。"""
    # 为 bad_candidates_keep_original_error_order 准备 (factory, _engine) 场景数据
    factory, _engine = cap_db
    # 为 bad_candidates_keep_original_error_order 准备 (first, second, key) 场景数据
    first, second, key = _entry(1), _entry(2), _entry(3, scope="access_key", scope_id=11)
    # 为 bad_candidates_keep_original_error_order 准备 first[0].checksum 场景数据
    first[0].checksum = "0" * 64
    # 为 bad_candidates_keep_original_error_order 准备 second[1][0].provider_id 场景数据
    second[1][0].provider_id = 0
    # 等待 _seed 完成 test_bad_candidates_keep_original_error_order 此阶段的边界操作
    await _seed(factory, [first, second, key])
    # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
    async with factory.begin() as session:
        # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
        rows = (await session.execute(select(Policy).order_by(Policy.id))).scalars().all()
        # 依据 reverse 区分处理路径，保证 test_bad_candidates_keep_original_error_order 只执行适用分支
        if reverse:
            # 为 bad_candidates_keep_original_error_order 准备 rows 场景数据
            rows = [rows[1], rows[0], rows[2]]
        # 为 bad_candidates_keep_original_error_order 准备 repository 场景数据
        repository = SqlAlchemyProviderCapRepository(session)
        # 对照原单条读取错误，而非把新的转换实现复制进期望值。
        with pytest.raises(ValueError) as before:
            # 逐轮处理 rows，使 test_bad_candidates_keep_original_error_order 按声明的范围推进
            for row in rows:
                # 等待 repository.policy_by_id 完成 test_bad_candidates_keep_original_error_order 此阶段的边界操作
                await repository.policy_by_id(int(row.id))
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 bad_candidates_keep_original_error_order 通过
        with pytest.raises(ValueError) as after:
            # 等待 repository.policies_from_rows 完成 test_bad_candidates_keep_original_error_order 此阶段的边界操作
            await repository.policies_from_rows(rows)
        # 核对 type、before.value、after.value 满足 bad_candidates_keep_original_error_order 的预期契约
        assert type(before.value) is type(after.value)
        # 核对 str、before.value、after.value 满足 bad_candidates_keep_original_error_order 的预期契约
        assert str(before.value) == str(after.value)
        # 核对 str、after.value、reverse 满足 bad_candidates_keep_original_error_order 的预期契约
        assert str(after.value) == (
            "provider_id must be positive" if reverse else "published policy checksum is invalid"
        )


# 不能先挑最终 AccessKey 策略再读取；较晚的无关坏策略也必须被校验。
async def test_gateway_rejects_invalid_unselected_policy(cap_db: tuple[Any, AsyncEngine]) -> None:
    """最终有合法覆盖策略时，坏候选仍使网关准备失败。"""
    # 为 gateway_rejects_invalid_unselected_policy 准备 (factory, _engine) 场景数据
    factory, _engine = cap_db
    # 为 gateway_rejects_invalid_unselected_policy 准备 invalid 场景数据
    invalid = _entry(4, scope="department", scope_id=999)
    # 为 gateway_rejects_invalid_unselected_policy 准备 invalid[0].checksum 场景数据
    invalid[0].checksum = "0" * 64
    # 等待 _seed 完成 test_gateway_rejects_invalid_unselected_policy 此阶段的边界操作
    await _seed(factory, [_entry(1), _entry(3, scope="access_key", scope_id=11), invalid])
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 gateway_rejects_invalid_unselected_policy 通过
    with pytest.raises(ValueError, match="published policy checksum is invalid"):
        # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
        async with factory.begin() as session:
            # 等待 SqlAlchemyGatewayLifecycle(…)._provider_cap_policy 完成 test_gateway_rejects_invalid_unselected_policy 此…
            await SqlAlchemyGatewayLifecycle(factory, redis=object())._provider_cap_policy(
                session,
                SqlAlchemyProviderCapRepository(session),
                enterprise_id=7,
                access_key_id=11,
                department_id=5,
                cycle_key="2026-09-01T00:00:00+00:00",
            )


# 共享转换器保留读取边界的原规则；数据库不允许的坏值只用未持久化对象验证。
@pytest.mark.parametrize(
    "case,message",
    [
        ("ratio-zero", "ratio must be positive"),
        ("ratio-large", "ratio cannot exceed one"),
        ("approval", "published policy requires approved_by_user_id"),
        ("time", "published policy requires published_at"),
        ("duplicate", "provider cap policy contains a duplicate provider"),
    ],
)
def test_shared_conversion_retains_invalid_snapshot_checks(case: str, message: str) -> None:
    """不依赖绕过数据库约束来构造坏配置。"""
    # 为 shared_conversion_retains_invalid_snapshot_checks 准备 (row, lines) 场景数据
    row, lines = _entry(1)
    # 调整单项字段以验证明确的原领域错误。
    if case == "ratio-zero":
        # 为 lines[0].ratio 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
        lines[0].ratio = Decimal(0)
    # 依据 case 区分处理路径，保证 test_shared_conversion_retains_invalid_snapshot_checks 只执行适用分支
    elif case == "ratio-large":
        # 为 lines[0].ratio 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
        lines[0].ratio = Decimal(2)
    # 依据 case 区分处理路径，保证 test_shared_conversion_retains_invalid_snapshot_checks 只执行适用分支
    elif case == "approval":
        # 为 shared_conversion_retains_invalid_snapshot_checks 准备 row.approved_by_user_id 场景数据
        row.approved_by_user_id = None
    # 依据 case 区分处理路径，保证 test_shared_conversion_retains_invalid_snapshot_checks 只执行适用分支
    elif case == "time":
        # 为 shared_conversion_retains_invalid_snapshot_checks 准备 row.published_at 场景数据
        row.published_at = None
    # 依据 case 区分处理路径，保证 test_shared_conversion_retains_invalid_snapshot_checks 只执行适用分支
    elif case == "duplicate":
        # 为 shared_conversion_retains_invalid_snapshot_checks 准备 lines[0].provider_id 场景数据
        lines[0].provider_id = lines[1].provider_id
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 shared_conversion_retains_invalid_snapshot_checks 通过
    with pytest.raises(ValueError, match=message):
        # 调用 _policy_from_rows 完成 test_shared_conversion_retains_invalid_snapshot_checks 此阶段的边界操作
        _policy_from_rows(row, lines)


# 明细 SELECT 仍触发原会话 autoflush，结果可见但回滚不残留写入。
async def test_pending_changes_flush_and_rollback(cap_db: tuple[Any, AsyncEngine]) -> None:
    """批量读取不禁用自动 flush 或改变调用方事务所有权。"""
    # 为 pending_changes_flush_and_rollback 准备 (factory, engine) 场景数据
    factory, engine = cap_db
    # 等待 _seed 完成 test_pending_changes_flush_and_rollback 此阶段的边界操作
    await _seed(factory, [_entry(1)])
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as session:
        # 按查询约定提取 row，让后续逻辑区分空结果和实际记录
        row = (await session.execute(select(Policy))).scalar_one()
        # 按查询约定提取 lines，让后续逻辑区分空结果和实际记录
        lines = (await session.execute(select(Line).order_by(Line.provider_id))).scalars().all()
        # 为 pending_changes_flush_and_rollback 准备 original_checksum 场景数据
        original_checksum = row.checksum
        # 合成当前事务的合法变更；发布管理入口本身仍禁止编辑已发布记录。
        lines[0].ratio, lines[1].ratio = Decimal("0.700000000000"), Decimal("0.300000000000")
        # 为 pending_changes_flush_and_rollback 准备 row.checksum 场景数据
        row.checksum = policy_checksum([ProviderCapLine(int(line.provider_id), line.ratio) for line in lines])
        # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
        with _statements(engine) as statements:
            # 保留 result 的实际执行结果，供 pending_changes_flush_and_rollback 核对行为
            result = await SqlAlchemyProviderCapRepository(session).policies_from_rows([row])
        # 核对 result[索引].lines[索引].ratio、Decimal、result[索引].lines、result 满足 pending_changes_flush_and_rollback 的预期契约
        assert result[0].lines[0].ratio == Decimal("0.700000000000")
        # 核对 any、sql.startswith、statements 满足 pending_changes_flush_and_rollback 的预期契约
        assert any(sql.startswith("update ") for sql in statements)
        # 回滚事务，撤销尚未提交的数据库变更
        await session.rollback()
    # 新会话读取原值，证明批量方法没有自行 commit。
    async with factory.begin() as session:
        # 为 pending_changes_flush_and_rollback 准备 original 场景数据
        original = await SqlAlchemyProviderCapRepository(session).policy_by_id(1)
        # 核对 original.checksum、original_checksum 满足 pending_changes_flush_and_rollback 的预期契约
        assert original.checksum == original_checksum
        # 核对 original.lines[索引].ratio、Decimal、original.lines 满足 pending_changes_flush_and_rollback 的预期契约
        assert original.lines[0].ratio == Decimal("0.600000000000")


# 策略每次重新查询；退役或新增版本在下一次请求生效，不跨请求缓存快照。
async def test_next_call_observes_policy_changes(cap_db: tuple[Any, AsyncEngine]) -> None:
    """新会话重新读取策略生命周期与发布版本。"""
    # 为 next_call_observes_policy_changes 准备 (factory, _engine) 场景数据
    factory, _engine = cap_db
    # 等待 _seed 完成 test_next_call_observes_policy_changes 此阶段的边界操作
    await _seed(factory, [_entry(1)])
    # 为 next_call_observes_policy_changes 准备 lifecycle 场景数据
    lifecycle = SqlAlchemyGatewayLifecycle(factory, redis=object())

    async def load() -> Any:
        """在新的调用方事务中执行实际网关加载。"""
        # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
        async with factory.begin() as session:
            # 将 lifecycle._provider_cap_policy、session、SqlAlchemyProv… 交还调用方，作为 load 的处理结果
            return await lifecycle._provider_cap_policy(
                session,
                SqlAlchemyProviderCapRepository(session),
                enterprise_id=7,
                access_key_id=11,
                department_id=5,
                cycle_key="2026-09-01T00:00:00+00:00",
            )

    # 核对 Await.id、load 满足 next_call_observes_policy_changes 的预期契约
    assert (await load()).id == 1
    # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
    async with factory.begin() as session:
        # 等待 session.execute 完成 test_next_call_observes_policy_changes 此阶段的边界操作
        await session.execute(update(Policy).where(Policy.id == 1).values(status="retired"))

    # 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
    from app.domains.accounting.gateway_runtime import GatewayStateError

    # 核对此路径按约定抛出异常，避免把无错误返回误判为 next_call_observes_policy_changes 通过
    with pytest.raises(GatewayStateError, match="provider_cap_policy_unavailable"):
        # 等待 load 完成 test_next_call_observes_policy_changes 此阶段的边界操作
        await load()
    # 等待 _seed 完成 test_next_call_observes_policy_changes 此阶段的边界操作
    await _seed(factory, [_entry(2)])
    # 核对 Await.id、load 满足 next_call_observes_policy_changes 的预期契约
    assert (await load()).id == 2


# 单条生命周期接口保持原缺失策略冲突，避免提取转换器时影响预留恢复。
async def test_single_policy_missing_still_conflicts(cap_db: tuple[Any, AsyncEngine]) -> None:
    """原 policy_by_id 调用签名与缺失错误保持。"""
    # 为 single_policy_missing_still_conflicts 准备 (factory, _engine) 场景数据
    factory, _engine = cap_db
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 single_policy_missing_still_conflicts 通过
    with pytest.raises(ProviderCapConflictError, match="provider cap policy is missing"):
        # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
        async with factory.begin() as session:
            # 等待 SqlAlchemyProviderCapRepository(…).policy_by_id 完成 test_single_policy_missing_still_conflicts 此阶段的边界操作
            await SqlAlchemyProviderCapRepository(session).policy_by_id(999)


async def test_first_future_policy_only_switches_at_its_real_instant(cap_db):
    """Saving the first future rule must not take today's Key balance offline."""
    factory, _engine = cap_db
    await _seed(factory, [_entry(4, start="2027-01-01T00:00:00+08:00")])
    lifecycle = SqlAlchemyGatewayLifecycle(factory, redis=object())
    async with factory.begin() as db:

        async def resolve(instant):
            return await lifecycle._provider_cap_policy(
                db,
                SqlAlchemyProviderCapRepository(db),
                enterprise_id=7,
                access_key_id=11,
                department_id=5,
                cycle_key=instant,
            )

        assert await resolve("2026-12-31T15:59:59.999999+00:00") is None
        assert (await resolve("2026-12-31T16:00:00+00:00")).id == 4
