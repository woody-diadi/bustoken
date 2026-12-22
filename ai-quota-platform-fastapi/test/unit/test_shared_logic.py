"""Wire-format, authorization and transaction boundaries for shared extraction."""

# 模块说明：实现 test_shared_logic 的职责、边界和可观察行为。

# 装配 Callable 依赖，使 test_shared_logic 使用标准接口完成其职责
from collections.abc import Callable

# 装配 UTC, date, datetime, time, timedelta, timezone 依赖，使 test_shared_logic 使用标准接口完成其职责
from datetime import UTC, date, datetime, time, timedelta, timezone

# 装配 Decimal 依赖，使 test_shared_logic 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 test_shared_logic 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_shared_logic 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_shared_logic 使用标准接口完成其职责
from pathlib import Path

# 装配 ModuleType, SimpleNamespace 依赖，使 test_shared_logic 使用标准接口完成其职责
from types import ModuleType, SimpleNamespace

# 装配 Any 依赖，使 test_shared_logic 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, MagicMock 依赖，使 test_shared_logic 使用标准接口完成其职责
from unittest.mock import AsyncMock, MagicMock

# 装配 pytest 依赖，使 test_shared_logic 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import DateTime, String, inspect

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# 装配 Request 依赖，使 test_shared_logic 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import commit_and_refresh

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import api_support

# 复用真实实现 app.domains.costing，避免在本模块复制其规则
from app.domains.costing import api as costing_api

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import payload_digest as costing_digest

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import api as governance_api

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import payload_hash as governance_digest

# 复用真实实现 app.domains.platform.api.users，避免在本模块复制其规则
from app.domains.platform.api.users import _can_create_role

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.role_policy，避免在本模块复制其规则
from app.domains.platform.role_policy import can_create_role

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api_support as supply_api

# 复用真实实现 app.domains.supply.scheduler_runtime，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime import redis_account_slots, snapshots, waiting

# 复用真实实现 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import as_utc, db_datetime, ensure_utc, utc_datetime, utc_naive_now, utc_now

# 复用真实实现 app.utils.time_windows，避免在本模块复制其规则
from app.utils.time_windows import segments_overlap, time_segments


# 调用 loads 获取 ROLE_CASES，供后续业务分支继续处理。
ROLE_CASES = json.loads((Path(__file__).parents[1] / "fixtures/role_creation_cases.json").read_text(encoding="utf-8"))


# 业务意图：Timezone conversion preserves instants, while strict and permissive inputs stay distinct.
@pytest.mark.parametrize("offset", [-7, 0, 8])
def test_time_conversion_preserves_instants_and_database_utc(offset: int) -> None:
    """Timezone conversion preserves instants, while strict and permissive inputs stay distinct."""
    # 调用 datetime 获取 instant，供后续业务分支继续处理。
    instant = datetime(2026, 9, 12, 8, 15, 30, 123456, tzinfo=UTC)
    # 调用 astimezone 获取 local，供后续业务分支继续处理。
    local = instant.astimezone(timezone(timedelta(hours=offset)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert as_utc(local) == utc_datetime(local, "at") == instant
    # 保证内部不变量成立，避免无效状态继续传播。
    assert db_datetime(local) == instant.replace(tzinfo=None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert as_utc(instant.replace(tzinfo=None)) == instant
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="at must be timezone-aware"):
        # 调用 utc_datetime 完成当前阶段的外部交互或状态处理。
        utc_datetime(instant.replace(tzinfo=None), "at")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ensure_utc(local) is local  # legacy helper deliberately preserves an existing timezone
    # 调用 utc_now 获取 before，供后续业务分支继续处理。
    before = utc_now()
    # 调用 utc_naive_now 获取 now，供后续业务分支继续处理。
    now = utc_naive_now()
    # 调用 utc_now 获取 after，供后续业务分支继续处理。
    after = utc_now()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert now.tzinfo is None and before.replace(tzinfo=None) <= now <= after.replace(tzinfo=None)


# 日期采用固定日历格式，金额和带偏移的时间戳仍保留各领域的既有输出约定。
@pytest.mark.parametrize(
    "serializer,amount,stamp",
    [
        (api_support.json_value, "0.0000001", "2026-09-12T00:15:30.123456+00:00"),
        (supply_api._json_value, "1E-7", "2026-09-12T00:15:30.123456+00:00"),
        (governance_api._json_value, "0.000000100000", "2026-09-12T00:15:30.123456Z"),
        (costing_api._json, "0.0000001", "2026-09-12T00:15:30.123456+00:00"),
    ],
)
def test_domain_wire_profiles_remain_distinct(serializer: Callable[[Any], Any], amount: str, stamp: str) -> None:
    """Calendar dates must not change each domain's amount and UTC timestamp formats."""
    # 混合嵌套输入同时验证递归日期转换，以及 datetime 子类不能被日期分支提前截断。
    value = {
        7: [
            (
                Decimal("1E-7"),
                datetime(2026, 9, 12, 8, 15, 30, 123456, tzinfo=timezone(timedelta(hours=8))),
                date(2026, 9, 12),
            )
        ]
    }
    # 四个领域应输出相同日历日期，同时保留原有精度和时间戳格式差异。
    assert serializer(value) == {"7": [[amount, stamp, "2026-09-12"]]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(value[7][0][0], Decimal)


# 业务意图：Unsupported values remain unsupported in the narrow costing/governance profiles.
def test_profiles_do_not_silently_expand_supported_types() -> None:
    """Unsupported values remain unsupported in the narrow costing/governance profiles."""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert api_support.json_value({"raw": b"\x00\xff", "time": time(8, 30)}) == {
        "raw": "00ff",
        "time": "08:30:00",
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert costing_api._json(b"x") == b"x"
    # 调用 frozenset 获取 frozen，供后续业务分支继续处理。
    frozen = frozenset({Decimal("1")})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert governance_api._json_value(frozen) is frozen
    # 保证内部不变量成立，避免无效状态继续传播。
    assert supply_api._json_value(frozen) == ["1"]


# 业务意图：Literal canonical bytes pin exponent notation, timestamps and Unicode hashes.
def test_canonical_digests_keep_historical_utf8_bytes() -> None:
    """Literal canonical bytes pin exponent notation, timestamps and Unicode hashes."""
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = {"z": Decimal("1E-7"), "a": "中文", "t": datetime(2026, 9, 12, tzinfo=UTC)}
    # 准备 canonical，作为当前流程的中间状态或输出数据。
    canonical = '{"a":"中文","t":"2026-09-12 00:00:00+00:00","z":"1E-7"}'
    # 调用 hexdigest 获取 expected，供后续业务分支继续处理。
    expected = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert costing_digest(value) == governance_digest(dict(reversed(list(value.items())))) == expected


# 业务意图：Separate metadata keeps this serialization fixture out of application schema discovery.
class RecordBase(DeclarativeBase):
    """Separate metadata keeps this serialization fixture out of application schema discovery."""


# 业务意图：A real mapped object with a sensitive and an expired column.
class PublicRecord(RecordBase):
    """A real mapped object with a sensitive and an expired column."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "shared_logic_public_record"
    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(primary_key=True)
    # 调用 mapped_column 获取 secret，供后续业务分支继续处理。
    secret: Mapped[str] = mapped_column(String(32))
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime] = mapped_column(DateTime)


# 业务意图：Expired fields are read from loaded state, not by issuing implicit async-session I/O.
@pytest.mark.parametrize("serialize", [api_support.public_model, supply_api._public, governance_api._public])
def test_public_columns_do_not_load_expired_or_expose_hidden_values(serialize: Callable[..., dict[str, Any]]) -> None:
    """Expired fields are read from loaded state, not by issuing implicit async-session I/O."""
    # 调用 PublicRecord 获取 row，供后续业务分支继续处理。
    row = PublicRecord(id=3, secret="never-publish")
    # 调用 add 完成当前阶段的外部交互或状态处理。
    inspect(row).expired_attributes.add("updated_at")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert serialize(row, hidden={"secret"}) == {"id": 3, "updated_at": None}


# 业务意图：The common error envelope cannot discard details or override explicit retryability.
@pytest.mark.parametrize("retryable,status", [(True, 409), (False, 503)])
def test_costing_errors_keep_explicit_retryability_details_and_trace(retryable: bool, status: int) -> None:
    """The common error envelope cannot discard details or override explicit retryability."""
    # 调用 Request 获取 request，供后续业务分支继续处理。
    request = Request({"type": "http", "state": {"trace_id": "shared-test"}})
    # 调用 _error 获取 response，供后续业务分支继续处理。
    response = costing_api._error(
        request,
        CostingError(
            "conflict",
            "conflict",
            status_code=status,
            retryable=retryable,
            details={"version": 3, "amount": Decimal("1.20")},
        ),
    )
    # 调用 loads 获取 body，供后续业务分支继续处理。
    body = json.loads(bytes(response.body))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == status
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body["data"] == {
        "error_code": "conflict",
        "details": {"version": 3, "amount": "1.20"},
        "retryable": retryable,
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body["request_id"] == response.headers["X-Trace-ID"] == "shared-test"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "request_id" not in json.loads(bytes(governance_api._response(request, {}).body))


# 业务意图：Exercise API and model entry points for every actor/target role combination.
@pytest.mark.parametrize("actor", ROLE_CASES["roles"])
@pytest.mark.parametrize("target", ROLE_CASES["roles"])
def test_model_and_user_api_follow_same_creation_contract(actor: str, target: str) -> None:
    """Exercise API and model entry points for every actor/target role combination."""
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = target in ROLE_CASES["creatable_roles"].get(actor, [])
    # 调用 User 获取 user，供后续业务分支继续处理。
    user = User(role=actor)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert can_create_role(actor, target) is expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _can_create_role(user, target) is expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert user.can_create_role_type(target) is expected


# 业务意图：Shared ownership checks cannot widen any non-admin role's enterprise scope.
@pytest.mark.parametrize(
    "adapter,error_key",
    [
        (api_support.enterprise_scope, "enterprise_scope_forbidden"),
        (supply_api._enterprise_id, "permission_denied"),
        (costing_api._enterprise, "costing_enterprise_forbidden"),
    ],
)
@pytest.mark.parametrize("role", ROLE_CASES["roles"])
def test_scope_adapters_preserve_cross_enterprise_denial(
    adapter: Callable[..., int | None], error_key: str, role: str
) -> None:
    """Shared ownership checks cannot widen any non-admin role's enterprise scope."""
    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(role=role, enterprise_id=7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert adapter(user, 7) == 7
    # 根据 role == 'admin' 选择对应业务分支。
    if role == "admin":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert adapter(user, 8) == 8
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises((api_support.ApiBoundaryError, supply_api.SupplyApiError, CostingError)) as caught:
            # 调用 adapter 完成当前阶段的外部交互或状态处理。
            adapter(user, 8)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(caught.value, (api_support.ApiBoundaryError, supply_api.SupplyApiError, CostingError))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert caught.value.code == error_key and caught.value.status_code == 403


# 业务意图：Midnight, empty windows and touching edges preserve pricing semantics.
@pytest.mark.parametrize(
    "left,right,overlap",
    [
        ((time(23), time(1)), (time(0), time(0, 30)), True),
        ((time(23), time(1)), (time(1), time(2)), False),
        ((time(5), time(5)), (time(4), time(6)), False),
        ((time(5), time(6)), (time(6), time(7)), False),
    ],
)
def test_half_open_time_windows(left: tuple[time, time], right: tuple[time, time], overlap: bool) -> None:
    """Midnight, empty windows and touching edges preserve pricing semantics."""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert segments_overlap(time_segments(*left), time_segments(*right)) is overlap


# 业务意图：Each backend retains its error type and never truncates a positive TTL to zero.
@pytest.mark.parametrize(
    "module,error_type",
    [
        (redis_account_slots, redis_account_slots.AccountLeaseBackendUnavailableError),
        (waiting, waiting.AccountWaitQueueBackendUnavailableError),
        (snapshots, snapshots.SnapshotBackendUnavailableError),
    ],
)
def test_redis_adapters_preserve_failure_and_submillisecond_ttl(
    module: ModuleType, error_type: type[Exception]
) -> None:
    """Each backend retains its error type and never truncates a positive TTL to zero."""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert module._reply_int(b"2", "version") == 2
    # 遍历 (b'\xff', b'-1', b'', b'1.5', 2, None)，逐项执行当前集合的处理逻辑。
    for value in (b"\xff", b"-1", b"", b"1.5", 2, None):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(error_type):
            # 调用 _reply_int 完成当前阶段的外部交互或状态处理。
            module._reply_int(value, "version")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert module._duration_ms(timedelta(microseconds=1), "ttl") == 1
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 _duration_ms 完成当前阶段的外部交互或状态处理。
        module._duration_ms(timedelta(0), "ttl")


# 业务意图：A failed explicit commit must roll back, preserve the error and never refresh.
@pytest.mark.asyncio
async def test_commit_failure_rolls_back_before_any_refresh() -> None:
    """A failed explicit commit must roll back, preserve the error and never refresh."""
    # 调用 RuntimeError 获取 failure，供后续业务分支继续处理。
    failure = RuntimeError("commit failed")
    # 调用 MagicMock 获取 db，供后续业务分支继续处理。
    db = MagicMock(spec=AsyncSession, commit=AsyncMock(side_effect=failure), rollback=AsyncMock(), refresh=AsyncMock())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError) as caught:
        # 调用 commit_and_refresh 完成当前阶段的外部交互或状态处理。
        await commit_and_refresh(db, object())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert caught.value is failure
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    db.rollback.assert_awaited_once()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    db.refresh.assert_not_awaited()


# 业务意图：Only explicitly supplied objects refresh, after the successful commit.
@pytest.mark.asyncio
async def test_explicit_commit_refresh_order_and_none_handling() -> None:
    """Only explicitly supplied objects refresh, after the successful commit."""
    # 准备 events，作为当前流程的中间状态或输出数据。
    events = []
    # 准备 (first, second)，作为当前流程的中间状态或输出数据。
    first, second = object(), object()
    # 调用 MagicMock 获取 db，供后续业务分支继续处理。
    db = MagicMock(
        spec=AsyncSession,
        commit=AsyncMock(side_effect=lambda: events.append("commit")),
        rollback=AsyncMock(),
        refresh=AsyncMock(side_effect=events.append),
    )
    # 调用 commit_and_refresh 完成当前阶段的外部交互或状态处理。
    await commit_and_refresh(db, first, None, second)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert events == ["commit", first, second]
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    db.rollback.assert_not_awaited()
