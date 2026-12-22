"""Protect OA decimal wire values and migration guard ordering."""

# Unit cases target precision-sensitive response boundaries, including legacy NULL.
# Resolve historical scripts from the repository archive, independently of the working directory.
from decimal import Decimal

# 装配 json 依赖，使 test_oa_precision 使用标准接口完成其职责
import json

# 装配 pytest 依赖，使 test_oa_precision 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import inspect

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import make_transient_to_detached

# 复用真实实现 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用真实实现 app.domains.management_api，避免在本模块复制其规则
from app.domains.management_api import RESOURCES, _public

# 复用真实实现 app.domains.platform.models.oa_offboard_log，避免在本模块复制其规则
from app.domains.platform.models.oa_offboard_log import OAOffboardLog


@pytest.mark.parametrize(
    "amount,expected",
    [
        (None, None),
        (Decimal("0E-12"), "0.000000000000"),
        (Decimal("1E-12"), "0.000000000001"),
        (Decimal("999999999999.999999999999"), "999999999999.999999999999"),
    ],
)
def test_oa_and_management_preserve_exact_json_amount(amount: Decimal | None, expected: str | None) -> None:
    """Keep nullable and precision-sensitive values identical in both HTTP envelopes."""
    # Explicitly load the relationship so this test isolates the amount serialization boundary.
    log = OAOffboardLog(id=1, enterprise_id=1, event_id="precision", released_quota=amount, user=None)
    # 生成 direct 的传输或持久化表示，保持边界上的数据形状明确
    direct = log.to_dict()
    # 为 oa_and_management_preserve_exact_json_amount 准备 managed 场景数据
    managed = _public(log, RESOURCES["oa-offboard-logs"])
    # 核对 expected、direct、managed 满足 oa_and_management_preserve_exact_json_amount 的预期契约
    assert direct["released_quota"] == managed["released_quota"] == expected
    # A Decimal leaking into the ordinary error response would fail; a float would alter the large value.
    for response in (success(data=direct), error("OA_OFFBOARD_DRAINING", 409, data=direct)):
        # 核对 expected、json.loads、bytes、response.body 满足 oa_and_management_preserve_exact_json_amount 的预期契约
        assert json.loads(bytes(response.body))["data"]["released_quota"] == expected


def test_expired_amount_is_not_synchronously_reloaded() -> None:
    """An unloaded audit amount must not cause detached or asynchronous lazy IO."""
    # All unrelated columns remain loaded while the amount alone becomes expired.
    values = {column.key: None for column in OAOffboardLog.__table__.columns}
    # 通过 values.update 维护 test_expired_amount_is_not_synchronously_reloaded 的阶段集合，使后续成员处理基于最新状态
    values.update(id=1, enterprise_id=1, event_id="expired", status="success", user=None)
    # 为 expired_amount_is_not_synchronously_reloaded 准备 log 场景数据
    log = OAOffboardLog(**values)
    # 调用 make_transient_to_detached 完成 test_expired_amount_is_not_synchronously_reloaded 此阶段的边界操作
    make_transient_to_detached(log)
    # 为 expired_amount_is_not_synchronously_reloaded 准备 state 场景数据
    state = inspect(log)
    # 通过 state.dict.pop 维护 test_expired_amount_is_not_synchronously_reloaded 的阶段集合，使后续成员处理基于最新状态
    state.dict.pop("released_quota", None)
    # 通过 state.expired_attributes.add 维护 test_expired_amount_is_not_synchronously_reloaded 的阶段集合，使后续成员处理基于最新状态
    state.expired_attributes.add("released_quota")
    # 核对 log.to_dict 满足 expired_amount_is_not_synchronously_reloaded 的预期契约
    assert log.to_dict()["released_quota"] is None
    # 核对 _public、log、RESOURCES 满足 expired_amount_is_not_synchronously_reloaded 的预期契约
    assert _public(log, RESOURCES["oa-offboard-logs"])["released_quota"] is None
