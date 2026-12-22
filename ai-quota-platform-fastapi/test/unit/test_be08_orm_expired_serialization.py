"""Expired ORM column serialization must not trigger sync IO."""

# 模块说明：实现 test_be08_orm_expired_serialization 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 test_be08_orm_expired_serialization 使用标准接口完成其职责
from datetime import datetime

# 装配 SimpleNamespace 依赖，使 test_be08_orm_expired_serialization 使用标准接口完成其职责
from types import SimpleNamespace

# 复用真实实现 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import QuotaEqRateCatalog

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import public_model

# 复用真实实现 app.domains.archival.runtime，避免在本模块复制其规则
from app.domains.archival.runtime import serialize_model_payload

# 复用真实实现 app.domains.costing，避免在本模块复制其规则
from app.domains.costing import api as costing_api

# 复用真实实现 app.domains.governance，避免在本模块复制其规则
from app.domains.governance import api as governance_api

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Department

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api

# 复用真实实现 app.domains.management_api，避免在本模块复制其规则
from app.domains.management_api import _public as management_public

# 复用真实实现 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import model_public_dict

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import api_support as supply_api_support


# 业务意图：Build an unmapped stand-in whose updated_at reload would raise.
def _expired_model(*, updated_at: datetime) -> tuple[object, SimpleNamespace]:
    """Build an unmapped stand-in whose updated_at reload would raise."""

    # 调用 SimpleNamespace 获取 table，供后续业务分支继续处理。
    table = SimpleNamespace(
        columns=(
            SimpleNamespace(name="id", key="id"),
            SimpleNamespace(name="updated_at", key="updated_at"),
            SimpleNamespace(name="version", key="version"),
        )
    )

    # 业务意图：封装测试场景使用的类型 Model 状态、数据或协议替身。
    class Model:
        """封装测试场景使用的类型 Model 状态、数据或协议替身。"""

        # 准备 __table__，作为当前流程的中间状态或输出数据。
        __table__ = table
        # 准备 id，作为当前流程的中间状态或输出数据。
        id = 1
        # 准备 version，作为当前流程的中间状态或输出数据。
        version = 2

        # 业务意图：为测试场景构造 方法 updated_at 所需的输入、状态或替身。
        @property
        def updated_at(self):
            """为测试场景构造 方法 updated_at 所需的输入、状态或替身。"""
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("greenlet_spawn has not been called; cannot reload expired column")

    # 调用 SimpleNamespace 获取 state，供后续业务分支继续处理。
    state = SimpleNamespace(
        dict={"id": 1, "version": 2},
        unloaded=frozenset({"updated_at"}),
        expired_attributes=frozenset({"updated_at"}),
        committed_state={"updated_at": updated_at},
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Model(), state


# 业务意图：验证 方法 test_timestamp_mixin_onupdate_is_python_callable 覆盖的业务场景、约束条件和异常边界。
def test_timestamp_mixin_onupdate_is_python_callable() -> None:
    """验证 方法 test_timestamp_mixin_onupdate_is_python_callable 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 onupdate，作为当前流程的中间状态或输出数据。
    onupdate = Department.__table__.c.updated_at.onupdate
    # 准备 catalog_onupdate，作为当前流程的中间状态或输出数据。
    catalog_onupdate = QuotaEqRateCatalog.__table__.c.updated_at.onupdate
    # 保证内部不变量成立，避免无效状态继续传播。
    assert onupdate is not None and onupdate.is_callable
    # 保证内部不变量成立，避免无效状态继续传播。
    assert catalog_onupdate is not None and catalog_onupdate.is_callable


# 业务意图：验证 方法 test_public_helpers_do_not_reload_expired_updated_at 覆盖的业务场景、约束条件和异常边界。
def test_public_helpers_do_not_reload_expired_updated_at(monkeypatch) -> None:
    """验证 方法 test_public_helpers_do_not_reload_expired_updated_at 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import model_support

    # 调用 datetime 获取 stamp，供后续业务分支继续处理。
    stamp = datetime(2026, 8, 20, 9, 30, 0)
    # 调用 _expired_model 获取 (model, state)，供后续业务分支继续处理。
    model, state = _expired_model(updated_at=stamp)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(model_support, "sa_inspect", lambda _model: state)

    # 调用 public_model 获取 public，供后续业务分支继续处理。
    public = public_model(model)
    # 调用 _public 获取 governance，供后续业务分支继续处理。
    governance = governance_api._public(model)
    # 调用 _public 获取 costing，供后续业务分支继续处理。
    costing = costing_api._public(model)
    # 调用 model_public_dict 获取 runtime，供后续业务分支继续处理。
    runtime = model_public_dict(model)
    # 调用 _public 获取 supply，供后续业务分支继续处理。
    supply = supply_api_support._public(model)

    # 遍历 (public, governance, costing, runtime, supply)，逐项执行当前集合的处理逻辑。
    for payload in (public, governance, costing, runtime, supply):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert payload["id"] == 1
        # 保证内部不变量成立，避免无效状态继续传播。
        assert payload["version"] == 2
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "2026-08-20" in str(payload["updated_at"])


# 业务意图：验证 方法 test_remaining_serializers_do_not_reload_expired_updated_at 覆盖的业务场景、约束条件和异常边界。
def test_remaining_serializers_do_not_reload_expired_updated_at(monkeypatch) -> None:
    """验证 方法 test_remaining_serializers_do_not_reload_expired_updated_at 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import model_support

    # 调用 datetime 获取 stamp，供后续业务分支继续处理。
    stamp = datetime(2026, 8, 20, 9, 30, 0)
    # 调用 _expired_model 获取 (model, state)，供后续业务分支继续处理。
    model, state = _expired_model(updated_at=stamp)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(model_support, "sa_inspect", lambda _model: state)

    # 调用 _model_dict 获取 safety，供后续业务分支继续处理。
    safety = content_safety_api._model_dict(model, ("id", "updated_at", "version"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert safety["id"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert safety["version"] == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "2026-08-20" in str(safety["updated_at"])

    # 调用 Department 获取 department，供后续业务分支继续处理。
    department = Department()
    # 准备 department.id，作为当前流程的中间状态或输出数据。
    department.id = 1
    # 准备 department.version，作为当前流程的中间状态或输出数据。
    department.version = 2
    # 调用 serialize_model_payload 获取 payload，供后续业务分支继续处理。
    payload = serialize_model_payload(department, record_type="department")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert b"department" in payload
    # 保证内部不变量成立，避免无效状态继续传播。
    assert b"2026-08-20" in payload

    # 调用 management_public 获取 management，供后续业务分支继续处理。
    management = management_public(department, SimpleNamespace(hidden=set()))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert management["id"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "2026-08-20" in str(management["updated_at"])
