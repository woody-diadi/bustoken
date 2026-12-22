"""公开 ORM 列与 JSON 标量的重复准备计数和完整输出边界。"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 只记录实际 inspect/递归转换调用，不测耗时或连接业务数据库。
from collections.abc import AsyncIterator, Callable, Iterator

# 装配 contextmanager 依赖，使 test_public_serialization_work 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 UTC, date, datetime, time 依赖，使 test_public_serialization_work 使用标准接口完成其职责
from datetime import UTC, date, datetime, time

# 装配 Decimal 依赖，使 test_public_serialization_work 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_public_serialization_work 使用标准接口完成其职责
import json

# 装配 sys 依赖，使 test_public_serialization_work 使用标准接口完成其职责
import sys

# 装配 FrameType, SimpleNamespace 依赖，使 test_public_serialization_work 使用标准接口完成其职责
from types import FrameType, SimpleNamespace

# 装配 Any, cast 依赖，使 test_public_serialization_work 使用标准接口完成其职责
from typing import Any, cast

# 装配 pytest 依赖，使 test_public_serialization_work 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, Boolean, Date, DateTime, Integer, LargeBinary, Numeric, String, Time, inspect, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import DeclarativeBase, Mapped, load_only, mapped_column

# 四个领域的公开入口保留各自金额/日期和容器支持口径。
from app.domains import api_support, model_support

# 复用真实实现 app.domains.costing，避免在本模块复制其规则
from app.domains.costing import api as costing_api

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import api as governance_api

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api_support as supply_api

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import serialization

# 复用真实实现 test.unit.test_local_provider_listing_batch，避免在本模块复制其规则
from test.unit.test_local_provider_listing_batch import ListingDB, listing, provider, seed

# 复用真实实现 test.unit.test_local_provider_listing_batch，避免在本模块复制其规则
from test.unit.test_local_provider_listing_batch import listing_db as listing_db

# 复用真实实现 test.unit.test_provider_cap_policy_batch，避免在本模块复制其规则
from test.unit.test_provider_cap_policy_batch import _statements


# 元数据完全独立，避免将测试模型注册到应用或发布 SQL 中。
class RecordBase(DeclarativeBase):
    """仅供本项真实 ORM 状态与异步序列化检查使用。"""


class Record(RecordBase):
    """混合普通字段、精确金额、时间、二进制与 JSON 的公开对象。"""

    # 固定列顺序，用于验证 serializer 副作用、隐藏字段和结果键顺序。
    __tablename__ = "serialization_work_records"
    # 为 public_serialization_work 准备 id 场景数据
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 为 public_serialization_work 准备 name 场景数据
    name: Mapped[str] = mapped_column(String(64))
    # 为 public_serialization_work 准备 enabled 场景数据
    enabled: Mapped[bool] = mapped_column(Boolean)
    # 为 public_serialization_work 准备 count 场景数据
    count: Mapped[int] = mapped_column(Integer)
    # 为 public_serialization_work 准备 amount 场景数据
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 12))
    # 为 public_serialization_work 准备 stamp 场景数据
    stamp: Mapped[datetime] = mapped_column(DateTime)
    # 为 public_serialization_work 准备 day 场景数据
    day: Mapped[date] = mapped_column(Date)
    # 为 public_serialization_work 准备 clock 场景数据
    clock: Mapped[time] = mapped_column(Time)
    # 为 public_serialization_work 准备 binary 场景数据
    binary: Mapped[bytes] = mapped_column(LargeBinary)
    # 为 public_serialization_work 准备 payload 场景数据
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    # 为 public_serialization_work 准备 secret 场景数据
    secret: Mapped[str] = mapped_column(String(64))
    # 为 public_serialization_work 准备 optional 场景数据
    optional: Mapped[str | None] = mapped_column(String(64), nullable=True)


# 固定时间及公开入口让每个回归只改变被测 ORM 状态。
AT = datetime(2026, 10, 2, 3, 4, 5, 6789)
# 为 public_serialization_work 准备 PROFILES 场景数据
PROFILES = (api_support.public_model, supply_api._public, governance_api._public, costing_api._public)


def record(identifier: int = 1) -> Record:
    """生成没有真实敏感信息的固定业务输入。"""
    # 所有普通列显式赋值；默认值与过期列由专门案例验证。
    return Record(
        id=identifier,
        name="中文 / model",
        enabled=True,
        count=12,
        amount=Decimal("0.000000100000"),
        stamp=AT,
        day=AT.date(),
        clock=AT.time(),
        binary=b"\x00\xff",
        payload={"nested": ["文本", 3, False, None]},
        secret="synthetic-hidden",
        optional=None,
    )


@contextmanager
def conversion_calls() -> Iterator[list[None]]:
    """观察当前共享 JSON 模块递归转换的真实进入次数并恢复原 profiler。"""
    # 完全限定模块文件，避免把其他名为 convert 的函数计入证据。
    calls: list[None] = []
    # 为 conversion_calls 准备 previous 场景数据
    previous = sys.getprofile()

    def observe(frame: FrameType, event: str, _argument: Any) -> None:
        """只计数函数进入，不采样耗时或保存业务输入。"""
        # 恢复在 finally 中完成，失败不会污染其他测试。
        if event == "call" and frame.f_code.co_name == "convert" and frame.f_code.co_filename == serialization.__file__:
            # 通过 calls.append 维护 observe 的阶段集合，使后续成员处理基于最新状态
            calls.append(None)

    # 调用 sys.setprofile 完成 conversion_calls 此阶段的边界操作
    sys.setprofile(observe)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 calls
        yield calls
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 sys.setprofile 完成 conversion_calls 此阶段的边界操作
        sys.setprofile(previous)


@pytest.fixture
async def record_db() -> AsyncIterator[tuple[async_sessionmaker[AsyncSession], AsyncEngine]]:
    """独立内存 SQLite 提供真正的 deferred、expired、pending 和 detached 状态。"""
    # 只建本项测试模型，没有应用表或任何业务配置。
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 为 record_db 准备 factory 场景数据
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 connection.run_sync 完成 record_db 此阶段的边界操作
            await connection.run_sync(RecordBase.metadata.create_all)
        # 将数据库操作限定在 factory.begin() 的生命周期内，由上下文完成退出处理
        async with factory.begin() as session:
            # 通过 session.add 维护 record_db 的阶段集合，使后续成员处理基于最新状态
            session.add(record())
        # 向调用方逐项交付 (factory, engine)
        yield factory, engine
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 所有会话退出后关闭私有池。
        await engine.dispose()


@pytest.mark.parametrize("serialize", PROFILES, ids=["management", "supply", "governance", "costing"])
def test_public_export_inspects_once(
    monkeypatch: pytest.MonkeyPatch, serialize: Callable[[Any], dict[str, Any]]
) -> None:
    """真实领域入口导出 50 行时只检查 50 次 ORM 状态，仍逐列调用原 serializer。"""
    # 先算公开结果，再只统计被测导出期间的 ORM inspect。
    rows = [record(index) for index in range(1, 51)]
    # 按此处筛选与映射规则准备 expected，限定后续处理的数据范围
    expected = [serialize(row) for row in rows]
    # 为 public_export_inspects_once 准备 (original, inspected) 场景数据
    original, inspected = model_support.sa_inspect, []

    def observe(model: Any) -> Any:
        """保留真实 ORM inspection，只记录调用对象身份。"""
        # 不记录字段值或隐藏数据。
        inspected.append(id(model))
        # 将 original、model 交还调用方，作为 observe 的处理结果
        return original(model)

    # 为 public_export_inspects_once 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(model_support, "sa_inspect", observe)
    # 核对 expected、serialize、row、rows 满足 public_export_inspects_once 的预期契约
    assert [serialize(row) for row in rows] == expected
    # 核对 inspected、id、row、rows 满足 public_export_inspects_once 的预期契约
    assert inspected == [id(row) for row in rows]


@pytest.mark.parametrize(
    "mode", ["loaded", "deferred", "expired", "all_expired", "detached", "pending", "deleted_attribute"]
)
async def test_real_orm_states_do_not_trigger_io(
    record_db: tuple[async_sessionmaker[AsyncSession], AsyncEngine], mode: str
) -> None:
    """真实 ORM 各状态保持已加载优先、未加载返回 None，序列化不触发 SQL。"""
    # 为 real_orm_states_do_not_trigger_io 准备 (factory, engine) 场景数据
    factory, engine = record_db
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as session:
        # 先进入目标状态，随后才开始记录 SQL。
        row = (
            (await session.execute(select(Record).options(load_only(Record.id, Record.name)))).scalar_one()
            if mode == "deferred"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else await session.get(Record, 1)
        )
        # 核对 row 满足 real_orm_states_do_not_trigger_io 的预期契约
        assert row is not None
        # 依据 mode 区分处理路径，保证 test_real_orm_states_do_not_trigger_io 只执行适用分支
        if mode == "expired":
            # 调用 session.expire 完成 test_real_orm_states_do_not_trigger_io 此阶段的边界操作
            session.expire(row, ["stamp", "amount"])
        # 依据 mode 区分处理路径，保证 test_real_orm_states_do_not_trigger_io 只执行适用分支
        elif mode == "all_expired":
            # 调用 session.expire 完成 test_real_orm_states_do_not_trigger_io 此阶段的边界操作
            session.expire(row)
        # 依据 mode 区分处理路径，保证 test_real_orm_states_do_not_trigger_io 只执行适用分支
        elif mode == "detached":
            # 调用 session.expire 完成 test_real_orm_states_do_not_trigger_io 此阶段的边界操作
            session.expire(row, ["stamp"])
            # 调用 session.expunge 完成 test_real_orm_states_do_not_trigger_io 此阶段的边界操作
            session.expunge(row)
        # 依据 mode 区分处理路径，保证 test_real_orm_states_do_not_trigger_io 只执行适用分支
        elif mode == "pending":
            # 为 real_orm_states_do_not_trigger_io 准备 row 场景数据
            row = record(2)
            # 通过 session.add 维护 test_real_orm_states_do_not_trigger_io 的阶段集合，使后续成员处理基于最新状态
            session.add(row)
        # 依据 mode 区分处理路径，保证 test_real_orm_states_do_not_trigger_io 只执行适用分支
        elif mode == "deleted_attribute":
            # 删除 row.name
            del row.name
        # 按此处筛选与映射规则准备 expected，限定后续处理的数据范围
        expected = {
            column.name: serialization.json_value(model_support.loaded_column_value(row, column.name))
            for column in Record.__table__.columns
            if column.name != "secret"
        }
        # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
        with _statements(engine) as statements:
            # 保留 result 的实际执行结果，供 real_orm_states_do_not_trigger_io 核对行为
            result = api_support.public_model(row, hidden={"secret"})
        # 核对 result、expected、statements 满足 real_orm_states_do_not_trigger_io 的预期契约
        assert result == expected and statements == []
        # 核对 result 满足 real_orm_states_do_not_trigger_io 的预期契约
        assert "secret" not in result


@pytest.mark.parametrize("mutation", ["loaded", "expired", "committed", "hidden"])
def test_serializer_observes_live_state_and_hidden_set(mutation: str) -> None:
    """只复用状态对象，不冻结字段值、过期标记、committed_state 或隐藏集合。"""
    # 为 serializer_observes_live_state_and_hidden_set 准备 row 场景数据
    row = record()
    # 为 serializer_observes_live_state_and_hidden_set 准备 hidden 场景数据
    hidden = {"secret"}
    # 为 serializer_observes_live_state_and_hidden_set 准备 calls 场景数据
    calls: list[Any] = []

    def serialize(value: Any) -> Any:
        """第一列转换期间修改后续列，验证迭代仍按原顺序读取。"""
        # 变更真实 InstanceState，不能用一个预先复制的值字典替代逐列访问。
        if not calls:
            # 为 serialize 准备 state 场景数据
            state = inspect(row)
            # 依据 mutation 区分处理路径，保证 serialize 只执行适用分支
            if mutation == "loaded":
                # 为 serialize 准备 row.name 场景数据
                row.name = "changed"
            # 依据 mutation 区分处理路径，保证 serialize 只执行适用分支
            elif mutation in {"expired", "committed"}:
                # 通过 state.dict.pop 维护 serialize 的阶段集合，使后续成员处理基于最新状态
                state.dict.pop("name")
                # 通过 state.expired_attributes.add 维护 serialize 的阶段集合，使后续成员处理基于最新状态
                state.expired_attributes.add("name")
                # 依据 mutation 区分处理路径，保证 serialize 只执行适用分支
                if mutation == "committed":
                    # 为 serialize 准备 state.committed_state['name'] 场景数据
                    state.committed_state["name"] = "committed-value"
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 通过 state.committed_state.pop 维护 serialize 的阶段集合，使后续成员处理基于最新状态
                    state.committed_state.pop("name", None)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 通过 hidden.clear 维护 serialize 的阶段集合，使后续成员处理基于最新状态
                hidden.clear()
        # 通过 calls.append 维护 serialize 的阶段集合，使后续成员处理基于最新状态
        calls.append(value)
        # 将 serialization.json_value、value 交还调用方，作为 serialize 的处理结果
        return serialization.json_value(value)

    # 保留 result 的实际执行结果，供 serializer_observes_live_state_and_hidden_set 核对行为
    result = model_support.public_columns(row, serializer=serialize, hidden=hidden)
    # 核对 result、mutation 满足 serializer_observes_live_state_and_hidden_set 的预期契约
    assert (
        result["name"]
        == {"loaded": "changed", "expired": None, "committed": "committed-value", "hidden": "中文 / model"}[mutation]
    )
    # 核对 result、mutation 满足 serializer_observes_live_state_and_hidden_set 的预期契约
    assert ("secret" in result) == (mutation == "hidden")
    # 核对 len、calls、mutation 满足 serializer_observes_live_state_and_hidden_set 的预期契约
    assert len(calls) == (12 if mutation == "hidden" else 11)


def test_hidden_only_export_never_inspects(monkeypatch: pytest.MonkeyPatch) -> None:
    """全部列被隐藏时不检查对象状态，也不调用 serializer。"""

    def unexpected(_value: Any) -> Any:
        """任何多余准备或转换都应明确失败。"""
        # 该异常仅用于证明空导出的工作量边界。
        raise AssertionError("hidden-only export should do no work")

    # 为 hidden_only_export_never_inspects 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(model_support, "sa_inspect", unexpected)
    # 核对 model_support.public_columns、record、unexpected、column.name、Recor… 满足 hidden_only_export_never_inspects 的预期契约
    assert (
        model_support.public_columns(
            record(), serializer=unexpected, hidden={column.name for column in Record.__table__.columns}
        )
        == {}
    )


def test_unmapped_objects_and_missing_attribute_keep_fallback() -> None:
    """普通测试替身仍按 getattr 读取，缺失属性不被转成 None 或静默忽略。"""
    # 为 unmapped_objects_and_missing_attribute_keep_fallback 准备 row 场景数据
    row = SimpleNamespace(
        __table__=SimpleNamespace(columns=[SimpleNamespace(name="id"), SimpleNamespace(name="name")]),
        id=7,
        name="plain",
    )
    # 核对 model_support.public_columns、row、serialization.json_value 满足 unmapped_objects_and_missing_attribute_keep_fallb…
    assert model_support.public_columns(row, serializer=serialization.json_value) == {"id": 7, "name": "plain"}
    # 删除 row.name
    del row.name
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 unmapped_objects_and_missing_attribute_keep_fallback 通过
    with pytest.raises(AttributeError, match="name"):
        # 调用 model_support.public_columns 完成 test_unmapped_objects_and_missing_attribute_keep_fallback 此阶段的边界操作
        model_support.public_columns(row, serializer=serialization.json_value)


def test_each_export_reads_current_values() -> None:
    """不同对象和下一次导出均读取当前字段，无跨对象或跨调用数据缓存。"""
    # 为 each_export_reads_current_values 准备 (first, second) 场景数据
    first, second = record(1), record(2)
    # 核对 api_support.public_model、first 满足 each_export_reads_current_values 的预期契约
    assert api_support.public_model(first)["id"] == 1
    # 为 each_export_reads_current_values 准备 first.name 场景数据
    first.name = "new-value"
    # 核对 api_support.public_model、first 满足 each_export_reads_current_values 的预期契约
    assert api_support.public_model(first)["name"] == "new-value"
    # 核对 api_support.public_model、second 满足 each_export_reads_current_values 的预期契约
    assert api_support.public_model(second)["id"] == 2


@pytest.mark.parametrize(
    "value",
    [None, False, True, 0, 42, -7, 1.25, float("nan"), float("inf"), "", "中文🙂"],
    ids=["null", "false", "true", "zero", "int", "negative", "float", "nan", "inf", "empty", "unicode"],
)
def test_default_scalar_skips_recursive_preparation(value: Any) -> None:
    """默认容器规则下原始标量直接返回，非有限浮点也保留原身份和下游处理。"""
    # 把资源使用限定在 conversion_calls() 内，退出时交还上下文管理器收尾
    with conversion_calls() as calls:
        # 保留 result 的实际执行结果，供 default_scalar_skips_recursive_preparation 核对行为
        result = serialization.json_value(value)
    # 核对 result、value、calls 满足 default_scalar_skips_recursive_preparation 的预期契约
    assert result is value and not calls


@pytest.mark.parametrize("types", [(list, tuple), (list, tuple, set), ()], ids=["narrow", "governance", "none"])
def test_custom_sequence_profiles_keep_original_path(types: tuple[type[Any], ...]) -> None:
    """自定义容器规则不走默认标量快路径，保留扩展类型的原判断次序。"""
    # 把资源使用限定在 conversion_calls() 内，退出时交还上下文管理器收尾
    with conversion_calls() as calls:
        # 核对 serialization.json_value、types 满足 custom_sequence_profiles_keep_original_path 的预期契约
        assert serialization.json_value(5, sequence_types=types) == 5
    # 核对 len、calls 满足 custom_sequence_profiles_keep_original_path 的预期契约
    assert len(calls) == 1


def test_custom_sequence_hook_and_scalar_subclasses() -> None:
    """自定义 isinstance 钩子与可迭代标量子类仍按配置执行一次判断。"""
    # 为 custom_sequence_hook_and_scalar_subclasses 准备 checks 场景数据
    checks: list[Any] = []

    class SequenceMeta(type):
        """记录扩展容器判断，始终保持原标量输出。"""

        def __instancecheck__(cls, value: Any) -> bool:
            """只观察传入对象，不修改转换结果。"""
            # 不允许优化额外触发或跳过自定义容器判断。
            checks.append(value)
            # 将 此分支约定的值 交还调用方，作为 __instancecheck__ 的处理结果
            return False

    class CustomSequence(metaclass=SequenceMeta):
        """通过元类提供非标准容器分类。"""

        def __iter__(self) -> Iterator[Any]:
            """符合容器配置的 Iterable 契约，标量判断仍由元类处理。"""
            # 测试不会实例化该容器，空迭代只声明合法的扩展接口。
            return iter(())

    class IterableText(str):
        """字符串子类可按显式容器配置导出为分片列表。"""

        def __iter__(self) -> Iterator[str]:
            """返回固定分片，不递归生成同一子类。"""
            # 叶子为普通字符串，能够终止自定义容器转换。
            return iter(("a", "b"))

    # 核对 serialization.json_value、CustomSequence 满足 custom_sequence_hook_and_scalar_subclasses 的预期契约
    assert serialization.json_value(7, sequence_types=(CustomSequence,)) == 7
    # 核对 checks 满足 custom_sequence_hook_and_scalar_subclasses 的预期契约
    assert checks == [7]
    # 为 custom_sequence_hook_and_scalar_subclasses 准备 value 场景数据
    value = IterableText("ab")
    # 核对 value、serialization.json_value 满足 custom_sequence_hook_and_scalar_subclasses 的预期契约
    assert serialization.json_value(value) is value
    # 核对 serialization.json_value、value、IterableText 满足 custom_sequence_hook_and_scalar_subclasses 的预期契约
    assert serialization.json_value(value, sequence_types=(IterableText,)) == ["a", "b"]
    # 故意绕过静态类型模拟非法运行时配置，原 TypeError 必须继续抛出。
    with pytest.raises(TypeError):
        # 调用 serialization.json_value 完成 test_custom_sequence_hook_and_scalar_subclasses 此阶段的边界操作
        serialization.json_value(7, sequence_types=cast(Any, (int,)))


def test_nested_values_and_domain_formats_are_unchanged() -> None:
    """嵌套对象仍完整递归，保留精度、时区、日期、字节和输入容器隔离。"""
    # 为 nested_values_and_domain_formats_are_unchanged 准备 value 场景数据
    value = {
        1: (Decimal("1E-7"), AT.replace(tzinfo=UTC), AT.date(), AT.time(), b"\x00\xff", {"x": [True, None, "中文"]})
    }
    # 保留 result 的实际执行结果，供 nested_values_and_domain_formats_are_unchanged 核对行为
    result = serialization.json_value(value)
    # 核对 result 满足 nested_values_and_domain_formats_are_unchanged 的预期契约
    assert result == {
        "1": [
            "0.0000001",
            "2026-10-02T03:04:05.006789+00:00",
            "2026-10-02",
            "03:04:05.006789",
            "00ff",
            {"x": [True, None, "中文"]},
        ]
    }
    # 核对 isinstance、Decimal、result、value 满足 nested_values_and_domain_formats_are_unchanged 的预期契约
    assert result["1"] is not value[1] and isinstance(value[1][0], Decimal)
    # 核对 supply_api._json_value、Decimal 满足 nested_values_and_domain_formats_are_unchanged 的预期契约
    assert supply_api._json_value(Decimal("1E-7")) == "1E-7"
    # 核对 governance_api._json_value、Decimal 满足 nested_values_and_domain_formats_are_unchanged 的预期契约
    assert governance_api._json_value(Decimal("1E-7")) == "0.000000100000"
    # 核对 costing_api._json 满足 nested_values_and_domain_formats_are_unchanged 的预期契约
    assert costing_api._json(b"x") == b"x"


async def test_real_listing_reuses_state_without_extra_sql(
    listing_db: ListingDB, monkeypatch: pytest.MonkeyPatch
) -> None:
    """从真实管理列表执行 50 行导出，减少 inspection 且 SQL 仍为四次。"""
    # 等待 seed 完成 test_real_listing_reuses_state_without_extra_sql 此阶段的边界操作
    await seed(listing_db, [provider(index) for index in range(1, 51)])
    # 为 real_listing_reuses_state_without_extra_sql 准备 (original, calls) 场景数据
    original, calls = model_support.sa_inspect, []

    def observe(model: Any) -> Any:
        """记录真实管理接口使用共享导出函数的对象数。"""
        # 只保存类型，避免报告包含字段值。
        calls.append(type(model))
        # 将 original、model 交还调用方，作为 observe 的处理结果
        return original(model)

    # 为 real_listing_reuses_state_without_extra_sql 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(model_support, "sa_inspect", observe)
    # 把资源使用限定在 _statements(listing_db[1]) 内，退出时交还上下文管理器收尾
    with _statements(listing_db[1]) as statements:
        # 把资源使用限定在 listing_db[0]() 内，退出时交还上下文管理器收尾
        async with listing_db[0]() as session:
            # 保留 response 的实际执行结果，供 real_listing_reuses_state_without_extra_sql 核对行为
            response = await listing(session)
    # 为 real_listing_reuses_state_without_extra_sql 准备 payload 场景数据
    payload = json.loads(response.body)["data"]
    # 核对 response.status_code、payload、len 满足 real_listing_reuses_state_without_extra_sql 的预期契约
    assert response.status_code == 200 and payload["total"] == len(payload["items"]) == 50
    # 核对 len、calls、statements 满足 real_listing_reuses_state_without_extra_sql 的预期契约
    assert len(calls) == 50 and len(statements) == 4
