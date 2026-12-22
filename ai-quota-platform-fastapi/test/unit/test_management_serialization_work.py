"""管理列表、运行时及归档导出的 ORM 准备计数、字段契约和异步读取边界。"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 有限合成数据比较真实导出操作，不计时或读取业务库。
import json

# 装配 SimpleNamespace 依赖，使 test_management_serialization_work 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any, cast 依赖，使 test_management_serialization_work 使用标准接口完成其职责
from typing import Any, cast

# 装配 Mock 依赖，使 test_management_serialization_work 使用标准接口完成其职责
from unittest.mock import Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
from httpx import ASGITransport, AsyncClient

# 装配 pytest 依赖，使 test_management_serialization_work 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Integer, String, inspect, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import DeclarativeBase, Mapped, load_only, mapped_column

# 管理、运行时和归档保留各自 serializer，不统一日期、字节或隐藏字段口径。
from app.domains import management_api as management

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import model_support, runtime

# 复用真实实现 app.domains.archival，避免在本模块复制其规则
from app.domains.archival import runtime as archival

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderModel

# 复用真实实现 test.unit.test_local_provider_listing_batch，避免在本模块复制其规则
from test.unit.test_local_provider_listing_batch import ListingDB, model, provider, seed

# 复用真实实现 test.unit.test_local_provider_listing_batch，避免在本模块复制其规则
from test.unit.test_local_provider_listing_batch import listing_db as listing_db

# 复用真实实现 test.unit.test_provider_cap_policy_batch，避免在本模块复制其规则
from test.unit.test_provider_cap_policy_batch import _statements

# 复用真实实现 test.unit.test_public_serialization_work，避免在本模块复制其规则
from test.unit.test_public_serialization_work import Record, record

# 复用真实实现 test.unit.test_public_serialization_work，避免在本模块复制其规则
from test.unit.test_public_serialization_work import record_db as record_db


# 测试模型自有元数据，不把不同列名/属性名的契约加入应用表。
class RenamedBase(DeclarativeBase):
    """只供字段 key/name 兼容性检查使用。"""


class RenamedRecord(RenamedBase):
    """映射属性使用 lookup，数据库列名为 physical。"""

    # 列 key 与属性一致，但与物理名字不同，三种导出不能误合并。
    __tablename__ = "renamed_export_record"
    # 为 management_serialization_work 准备 id 场景数据
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 为 management_serialization_work 准备 lookup 场景数据
    lookup: Mapped[str] = mapped_column("physical", String(32), key="lookup")

    @property
    def physical(self) -> str:
        """保留按物理名字读取时原本会调用的属性。"""
        # 让按 name 与按 key 读取的结果不同，便于发现静默改名。
        return "physical:" + self.lookup


def export(row: Any, profile: str) -> Any:
    """调用真实导出入口，不替换字段读取或 JSON 编码。"""
    # 资源隐藏名单按入口独立传递；归档仍导出全部字段。
    if profile == "management":
        # 将 management._public、row、management.Resource、cast、Any 交还调用方，作为 export 的处理结果
        return management._public(row, management.Resource(cast(Any, type(row)), hidden=frozenset({"secret"})))
    # 根据 profile 识别可提前完成的路径，避免继续执行后续步骤
    if profile == "runtime":
        # 将 runtime.model_public_dict、row 交还调用方，作为 export 的处理结果
        return runtime.model_public_dict(row)
    # 将 archival.serialize_model_payload、row 交还调用方，作为 export 的处理结果
    return archival.serialize_model_payload(row, record_type="synthetic")


@pytest.mark.parametrize("profile", ["management", "runtime", "archive"])
def test_export_inspects_once(monkeypatch: pytest.MonkeyPatch, profile: str) -> None:
    """三个真实入口各导出 50 个宽对象时只检查 50 次实例状态。"""
    # 归档不支持 time；用 None 验证正常路径，错误兼容另有用例。
    rows = [record(index) for index in range(1, 51)]
    # 逐轮处理 rows，使 test_export_inspects_once 按声明的范围推进
    for row in rows:
        # 为 export_inspects_once 准备 row.clock 场景数据
        row.clock = cast(Any, None)
    # 按此处筛选与映射规则准备 expected，限定后续处理的数据范围
    expected = [export(row, profile) for row in rows]
    # 保留 observed 的实际执行结果，供 export_inspects_once 核对行为
    observed = Mock(wraps=model_support.sa_inspect)
    # 为 export_inspects_once 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(model_support, "sa_inspect", observed)
    # 核对 expected、export、row、profile、rows 满足 export_inspects_once 的预期契约
    assert [export(row, profile) for row in rows] == expected
    # 核对 observed.call_count 满足 export_inspects_once 的预期契约
    assert observed.call_count == 50


@pytest.mark.parametrize("size", [0, 1, 50, 1000])
async def test_management_http_preparation_counts(
    listing_db: ListingDB,
    monkeypatch: pytest.MonkeyPatch,
    size: int,
) -> None:
    """真实管理 HTTP 列表同时消除逐行 mapper 读取和逐列实例检查。"""
    # 上游模型查询沿用生产 JOIN/租户过滤，两次 SQL 不计作优化收益。
    await seed(listing_db, [provider(1), *[model(index, 1) for index in range(1, size + 1)]])
    # 为 management_http_preparation_counts 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_management_http_preparation_counts 此阶段的边界操作
    app.include_router(management.router)
    # 为 management_http_preparation_counts 准备 principal 场景数据
    principal = User(id=9, role="enterprise_owner", enterprise_id=7)
    # 把资源使用限定在 listing_db[0]() 内，退出时交还上下文管理器收尾
    async with listing_db[0]() as session:
        # 为 test_management_http_preparation_counts 绑定 app.dependency_overrides[management.get_db] 回调，使后续调用复用同一处理规则
        app.dependency_overrides[management.get_db] = lambda: session
        # 为 test_management_http_preparation_counts 绑定 app.dependency_overrides[management.require_admin_or_e… 回调，使后续调用…
        app.dependency_overrides[management.require_admin_or_enterprise_owner] = lambda: principal
        # 把资源使用限定在 AsyncClient(transport=ASGITransport(app=app), bas… 内，退出时交还上下文管理器收尾
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 先取得原完整响应，再计数同一入口；两次都执行真实 SQL。
            expected = await client.get("/api/v1/management/provider-models", params={"per_page": 1000})
            # 为 management_http_preparation_counts 准备 instance_inspection 场景数据
            instance_inspection = Mock(wraps=model_support.sa_inspect)
            # 为 management_http_preparation_counts 准备 mapper_inspection 场景数据
            mapper_inspection = Mock(wraps=management.inspect)
            # 为 management_http_preparation_counts 准备 value_conversion 场景数据
            value_conversion = Mock(wraps=management._value)
            # 为 management_http_preparation_counts 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(model_support, "sa_inspect", instance_inspection)
            # 为 management_http_preparation_counts 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(management, "inspect", mapper_inspection)
            # 为 management_http_preparation_counts 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(management, "_value", value_conversion)
            # 把资源使用限定在 _statements(listing_db[1]) 内，退出时交还上下文管理器收尾
            with _statements(listing_db[1]) as statements:
                # 保留 response 的实际执行结果，供 management_http_preparation_counts 核对行为
                response = await client.get("/api/v1/management/provider-models", params={"per_page": 1000})
    # 返回顺序、字节、响应头以及逐字段转换数量保持。
    assert response.status_code == 200
    # 核对 response.content、response.headers、expected.content、expected.head… 满足 management_http_preparation_counts 的预期契约
    assert (response.content, response.headers) == (expected.content, expected.headers)
    # 核对 size、len、json.loads、response.content 满足 management_http_preparation_counts 的预期契约
    assert len(json.loads(response.content)["data"]["items"]) == size
    # 核对 instance_inspection.call_count、size 满足 management_http_preparation_counts 的预期契约
    assert instance_inspection.call_count == size
    # 核对 mapper_inspection.call_count、int、size 满足 management_http_preparation_counts 的预期契约
    assert mapper_inspection.call_count == int(size > 0)
    # 核对 value_conversion.call_count、size、len、ProviderModel.__table__.col… 满足 management_http_preparation_counts 的预期契约
    assert value_conversion.call_count == size * len(ProviderModel.__table__.columns)
    # 核对 len、statements 满足 management_http_preparation_counts 的预期契约
    assert len(statements) == 2


@pytest.mark.parametrize("profile", ["management", "runtime", "archive"])
@pytest.mark.parametrize("mode", ["loaded", "deferred", "expired", "all_expired", "detached", "pending", "deleted"])
async def test_export_keeps_real_orm_states(
    record_db: tuple[async_sessionmaker[AsyncSession], AsyncEngine],
    profile: str,
    mode: str,
) -> None:
    """实际状态切换后没有隐式 SQL，过期值仍为 None 或原 committed 值。"""
    # 为 export_keeps_real_orm_states 准备 (factory, engine) 场景数据
    factory, engine = record_db
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as session:
        # 先完成显式加载及状态变换，之后才观察导出期间的数据库访问。
        row = (
            (await session.execute(select(Record).options(load_only(Record.id, Record.name)))).scalar_one()
            if mode == "deferred"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else await session.get(Record, 1)
        )
        # 核对 row 满足 export_keeps_real_orm_states 的预期契约
        assert row is not None
        # 依据 mode 区分处理路径，保证 test_export_keeps_real_orm_states 只执行适用分支
        if mode == "expired":
            # 调用 session.expire 完成 test_export_keeps_real_orm_states 此阶段的边界操作
            session.expire(row, ["name", "stamp"])
        # 依据 mode 区分处理路径，保证 test_export_keeps_real_orm_states 只执行适用分支
        elif mode == "all_expired":
            # 调用 session.expire 完成 test_export_keeps_real_orm_states 此阶段的边界操作
            session.expire(row)
        # 依据 mode 区分处理路径，保证 test_export_keeps_real_orm_states 只执行适用分支
        elif mode == "detached":
            # 调用 session.expire 完成 test_export_keeps_real_orm_states 此阶段的边界操作
            session.expire(row, ["name"])
            # 调用 session.expunge 完成 test_export_keeps_real_orm_states 此阶段的边界操作
            session.expunge(row)
        # 依据 mode 区分处理路径，保证 test_export_keeps_real_orm_states 只执行适用分支
        elif mode == "pending":
            # 为 export_keeps_real_orm_states 准备 row 场景数据
            row = record(2)
            # 通过 session.add 维护 test_export_keeps_real_orm_states 的阶段集合，使后续成员处理基于最新状态
            session.add(row)
        # 依据 mode 区分处理路径，保证 test_export_keeps_real_orm_states 只执行适用分支
        elif mode == "deleted":
            # 删除 row.name
            del row.name
        # 单独排除归档原本不支持的 time 值，不改变其他字段状态。
        row.clock = cast(Any, None)
        # 把资源使用限定在 _statements(engine) 内，退出时交还上下文管理器收尾
        with _statements(engine) as statements:
            # 为 export_keeps_real_orm_states 准备 value 场景数据
            value = export(row, profile)
        # 为 export_keeps_real_orm_states 准备 fields 场景数据
        fields = json.loads(value)["record"] if profile == "archive" else value
        # 核对 statements 满足 export_keeps_real_orm_states 的预期契约
        assert statements == []
        # 核对 fields、profile 满足 export_keeps_real_orm_states 的预期契约
        assert ("secret" in fields) is (profile == "archive")
        # 为 export_keeps_real_orm_states 准备 expected_name 场景数据
        expected_name = None if mode in {"expired", "all_expired", "detached", "deleted"} else "中文 / model"
        # 核对 expected_name、fields 满足 export_keeps_real_orm_states 的预期契约
        assert fields["name"] == expected_name
        # 依据 mode 区分处理路径，保证 test_export_keeps_real_orm_states 只执行适用分支
        if mode in {"deferred", "all_expired"}:
            # 核对 fields 满足 export_keeps_real_orm_states 的预期契约
            assert fields["amount"] is None and fields["binary"] is None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 fields、profile 满足 export_keeps_real_orm_states 的预期契约
            assert fields["binary"] == ({"encoding": "hex", "value": "00ff"} if profile == "archive" else "00ff")


@pytest.mark.parametrize("profile", ["management", "runtime", "archive"])
def test_column_key_name_and_serializer_contracts(profile: str) -> None:
    """mapper 列 key 与 table 列 name 的差异仍可观察。"""
    # 同一真实映射对象在各入口保持原字段名称和取值规则。
    row = RenamedRecord(id=1, lookup="mapped")
    # 为 column_key_name_and_serializer_contracts 准备 value 场景数据
    value = export(row, profile)
    # 为 column_key_name_and_serializer_contracts 准备 expected 场景数据
    expected = {"id": 1, "physical": "physical:mapped"} if profile == "runtime" else {"id": 1, "lookup": "mapped"}
    # 核对 expected、value、profile、json.loads 满足 column_key_name_and_serializer_contracts 的预期契约
    assert (json.loads(value)["record"] if profile == "archive" else value) == expected


def test_archive_keeps_unsupported_value_failure() -> None:
    """归档原先不支持 time，复用 ORM 状态不能悄悄扩大格式。"""
    # 时间值完整留给原 JSON encoder 处理，错误继续向调用方传播。
    with pytest.raises(TypeError, match="not JSON serializable"):
        # 调用 export 完成 test_archive_keeps_unsupported_value_failure 此阶段的边界操作
        export(record(), "archive")


@pytest.mark.parametrize("mutation", ["value", "expired", "committed", "hidden"])
def test_management_serializer_observes_live_state(monkeypatch: pytest.MonkeyPatch, mutation: str) -> None:
    """serializer 对后续字段状态及隐藏名单的修改仍实时生效。"""
    # 为 management_serializer_observes_live_state 准备 row 场景数据
    row = record()
    # 为 management_serializer_observes_live_state 准备 hidden 场景数据
    hidden = {"secret"}
    # 为 management_serializer_observes_live_state 准备 resource 场景数据
    resource = management.Resource(cast(Any, Record), hidden=cast(Any, hidden))
    # 为 management_serializer_observes_live_state 准备 original 场景数据
    original = management._value
    # 为 management_serializer_observes_live_state 准备 calls 场景数据
    calls = 0

    def convert(value: Any) -> Any:
        """在第一列转换后改变尚未导出的列。"""
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 依据 calls 区分处理路径，保证 convert 只执行适用分支
        if calls == 1:
            # 各分支覆盖加载字典、过期判定、committed 回退和隐藏迭代顺序。
            if mutation == "value":
                # 为 convert 准备 row.name 场景数据
                row.name = "changed"
            # 依据 mutation 区分处理路径，保证 convert 只执行适用分支
            elif mutation == "hidden":
                # 通过 hidden.add 维护 convert 的阶段集合，使后续成员处理基于最新状态
                hidden.add("name")
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 为 convert 准备 state 场景数据
                state = inspect(row)
                # 通过 state.dict.pop 维护 convert 的阶段集合，使后续成员处理基于最新状态
                state.dict.pop("name", None)
                # 通过 state.expired_attributes.add 维护 convert 的阶段集合，使后续成员处理基于最新状态
                state.expired_attributes.add("name")
                # 模拟真实 expire 清除旧 committed 状态，避免把 transient 的 NO_VALUE 混入该场景。
                state.committed_state.pop("name", None)
                # 依据 mutation 区分处理路径，保证 convert 只执行适用分支
                if mutation == "committed":
                    # 为 convert 准备 state.committed_state['name'] 场景数据
                    state.committed_state["name"] = "committed"
        # 将 original、value 交还调用方，作为 convert 的处理结果
        return original(value)

    # 为 management_serializer_observes_live_state 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(management, "_value", convert)
    # 保留 result 的实际执行结果，供 management_serializer_observes_live_state 核对行为
    result = management._public(row, resource)
    # 依据 mutation 区分处理路径，保证 test_management_serializer_observes_live_state 只执行适用分支
    if mutation == "hidden":
        # 核对 result 满足 management_serializer_observes_live_state 的预期契约
        assert "name" not in result
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 result、mutation 满足 management_serializer_observes_live_state 的预期契约
        assert result["name"] == {"value": "changed", "expired": None, "committed": "committed"}[mutation]


@pytest.mark.parametrize("profile", ["management", "runtime"])
def test_hidden_only_export_does_not_inspect(monkeypatch: pytest.MonkeyPatch, profile: str) -> None:
    """没有可见字段时不读取实例状态，更不能读取隐藏属性。"""
    # 为 hidden_only_export_does_not_inspect 准备 row 场景数据
    row = record()
    # 为 hidden_only_export_does_not_inspect 准备 hidden 场景数据
    hidden = frozenset(column.name for column in Record.__table__.columns)
    # 保留 observed 的实际执行结果，供 hidden_only_export_does_not_inspect 核对行为
    observed = Mock(wraps=model_support.sa_inspect)
    # 为 hidden_only_export_does_not_inspect 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(model_support, "sa_inspect", observed)
    # 保留 result 的实际执行结果，供 hidden_only_export_does_not_inspect 核对行为
    result = (
        management._public(row, management.Resource(cast(Any, Record), hidden=hidden))
        if profile == "management"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else runtime.model_public_dict(row, secret_fields=tuple(hidden))
    )
    # 核对 result、observed.call_count 满足 hidden_only_export_does_not_inspect 的预期契约
    assert result == {} and observed.call_count == 0


def test_batch_switches_mapper_by_actual_type(monkeypatch: pytest.MonkeyPatch) -> None:
    """混合对象列表不能沿用前一个类型的列，下一次调用也不能保留旧 mapper。"""
    # 为 batch_switches_mapper_by_actual_type 准备 rows 场景数据
    rows = [record(1), record(2), RenamedRecord(id=3, lookup="three"), RenamedRecord(id=4, lookup="four"), record(5)]
    # 为 batch_switches_mapper_by_actual_type 准备 resource 场景数据
    resource = management.Resource(cast(Any, Record), hidden=frozenset({"secret"}))
    # 按此处筛选与映射规则准备 expected，限定后续处理的数据范围
    expected = [management._public(row, resource) for row in rows]
    # 保留 observed 的实际执行结果，供 batch_switches_mapper_by_actual_type 核对行为
    observed = Mock(wraps=management.inspect)
    # 为 batch_switches_mapper_by_actual_type 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(management, "inspect", observed)
    # 核对 expected、management._public_many、resource、iter、rows 满足 batch_switches_mapper_by_actual_type 的预期契约
    assert management._public_many(iter(rows), resource) == expected
    # 核对 observed.call_count 满足 batch_switches_mapper_by_actual_type 的预期契约
    assert observed.call_count == 3
    # 跨调用必须重新解析，空列表则不做任何 mapper 准备。
    assert management._public_many([], resource) == []
    # 核对 observed.call_count 满足 batch_switches_mapper_by_actual_type 的预期契约
    assert observed.call_count == 3
    # 核对 management._public_many、resource、expected、rows 满足 batch_switches_mapper_by_actual_type 的预期契约
    assert management._public_many([rows[-1]], resource) == [expected[-1]]
    # 核对 observed.call_count 满足 batch_switches_mapper_by_actual_type 的预期契约
    assert observed.call_count == 4


def test_runtime_secret_name_rules_remain_case_sensitive() -> None:
    """运行时仍按原大小写敏感规则过滤 secret/cipher，隐藏值不得读取。"""
    # 非 ORM 普通对象保留 getattr 回退；仅给公开字段赋值，隐藏字段没有属性。
    row = SimpleNamespace(id=1, Secret="public-case", safe="safe")
    # 为 runtime_secret_name_rules_remain_case_sensitive 准备 names 场景数据
    names = ["id", "my_secret", "cipher_blob", "Secret", "explicit", "safe"]
    # 为 runtime_secret_name_rules_remain_case_sensitive 准备 row.__table__ 场景数据
    row.__table__ = SimpleNamespace(columns=[SimpleNamespace(name=name) for name in names])
    # 核对 runtime.model_public_dict、row 满足 runtime_secret_name_rules_remain_case_sensitive 的预期契约
    assert runtime.model_public_dict(row, secret_fields=("explicit",)) == {
        "id": 1,
        "Secret": "public-case",
        "safe": "safe",
    }


def test_named_export_is_lazy_and_keeps_duplicate_fields() -> None:
    """字段迭代与 serializer 交错执行，重复字段仍再次读取而不是去重。"""
    # 为 named_export_is_lazy_and_keeps_duplicate_fields 准备 row 场景数据
    row = SimpleNamespace(value="first")
    # 为 named_export_is_lazy_and_keeps_duplicate_fields 准备 seen 场景数据
    seen = []

    def convert(value: Any) -> Any:
        """第一次读取后改变同名属性，第二次必须看到当前值。"""
        # 结果仍按普通字典覆盖同名键，但两次转换副作用都发生。
        seen.append(value)
        # 为 convert 准备 row.value 场景数据
        row.value = "second"
        # 将 value 交还调用方，作为 convert 的处理结果
        return value

    # 保留 result 的实际执行结果，供 named_export_is_lazy_and_keeps_duplicate_fields 核对行为
    result = model_support.serialize_loaded_columns(row, iter(["value", "value"]), serializer=convert)
    # 核对 seen、result 满足 named_export_is_lazy_and_keeps_duplicate_fields 的预期契约
    assert seen == ["first", "second"] and result == {"value": "second"}
    # 已有字段之后的缺失属性仍抛错，不能被静默转换为 None。
    with pytest.raises(AttributeError, match="missing"):
        # 调用 model_support.serialize_loaded_columns 完成 test_named_export_is_lazy_and_keeps_duplicate_fields 此阶段的边界操作
        model_support.serialize_loaded_columns(row, iter(["value", "missing"]), serializer=convert)
