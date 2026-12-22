"""Behavioral coverage for persisted dashboard preferences."""

# 模块说明：实现 test_user_preferences 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 test_user_preferences 使用标准接口完成其职责
from datetime import datetime

# 装配 SimpleNamespace 依赖，使 test_user_preferences 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_user_preferences 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_user_preferences 使用标准接口完成其职责
from starlette.requests import Request

# 装配 Response 依赖，使 test_user_preferences 使用标准接口完成其职责
from starlette.responses import Response

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import OperationCommentMiddleware

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.platform.api.preferences，避免在本模块复制其规则
from app.domains.platform.api.preferences import (
    _MAX_PREFERENCE_BYTES,
    _is_valid_preference,
    _preference_data,
)

# 复用真实实现 app.domains.platform.models.user_preference，避免在本模块复制其规则
from app.domains.platform.models.user_preference import UserPreference

# 复用真实实现 app.domains.platform.services.user_preference_service，避免在本模块复制其规则
from app.domains.platform.services.user_preference_service import UserPreferenceService

# 复用真实实现 test.support.asgi_middleware，避免在本模块复制其规则
from test.support.asgi_middleware import dispatch


# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()


# 业务意图：验证 方法 test_dashboard_preference_write_does_not_require_operation_comment 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_dashboard_preference_write_does_not_require_operation_comment() -> None:
    """验证 方法 test_dashboard_preference_write_does_not_require_operation_comment 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Request 获取 request，供后续业务分支继续处理。
    request = Request(
        {
            "type": "http",
            "method": "PUT",
            "path": "/api/v1/user/preferences/dashboard",
            "raw_path": b"/api/v1/user/preferences/dashboard",
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
            "scheme": "http",
        }
    )
    # 调用 OperationCommentMiddleware 获取 middleware，供后续业务分支继续处理。

    # 业务意图：为测试场景构造 方法 call_next 所需的输入、状态或替身。
    async def call_next(_request: Request) -> Response:
        """为测试场景构造 方法 call_next 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Response(status_code=204)

    # 调用 dispatch 获取 response，供后续业务分支继续处理。
    response = await dispatch(OperationCommentMiddleware, request, call_next)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 204


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, value=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.value，作为当前流程的中间状态或输出数据。
        self.value = value

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, result=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.result，作为当前流程的中间状态或输出数据。
        self.result = result
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 准备 self.deleted，作为当前流程的中间状态或输出数据。
        self.deleted = []

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _Result(self.result)

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)

    # 业务意图：为测试场景构造 方法 delete 所需的输入、状态或替身。
    async def delete(self, value):
        """为测试场景构造 方法 delete 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.deleted.append(value)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    async def refresh(self, _value: UserPreference) -> None:
        """纯逻辑替身不生成数据库默认值，真实列加载由 MySQL 回归覆盖。"""
        # 该替身仅支持服务接口，不能用于证明 ORM 序列化或事务行为。
        return None


# 业务意图：验证 方法 test_dashboard_preference_has_bounded_json_payload 覆盖的业务场景、约束条件和异常边界。
def test_dashboard_preference_has_bounded_json_payload() -> None:
    """验证 方法 test_dashboard_preference_has_bounded_json_payload 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _is_valid_preference({"template": "overview", "widgets": []})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not _is_valid_preference({"payload": "x" * _MAX_PREFERENCE_BYTES})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not _is_valid_preference({"invalid": float("nan")})


# 业务意图：验证 方法 test_missing_preference_returns_explicit_empty_state 覆盖的业务场景、约束条件和异常边界。
def test_missing_preference_returns_explicit_empty_state() -> None:
    """验证 方法 test_missing_preference_returns_explicit_empty_state 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _preference_data(None) == {
        "key": "dashboard",
        "value": None,
        "revision": 0,
        "updated_at": None,
    }


# 业务意图：验证 方法 test_preference_timestamp_is_json_serializable 覆盖的业务场景、约束条件和异常边界。
def test_preference_timestamp_is_json_serializable() -> None:
    """验证 方法 test_preference_timestamp_is_json_serializable 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 preference，供后续业务分支继续处理。
    preference = SimpleNamespace(
        preference_key="dashboard",
        preference_value={"template": "overview"},
        revision=2,
        updated_at=datetime(2026, 7, 28, 13, 30),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert _preference_data(preference)["updated_at"] == "2026-07-28T13:30:00"


# 业务意图：验证 方法 test_set_preference_creates_user_owned_row 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_set_preference_creates_user_owned_row() -> None:
    """验证 方法 test_set_preference_creates_user_owned_row 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session()
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = {"template": "cost", "metricOrder": ["quotaEq"]}

    # 调用 set 获取 preference，供后续业务分支继续处理。
    preference = await UserPreferenceService.set(
        session,
        user_id=7,
        enterprise_id=3,
        preference_key="dashboard",
        value=value,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.added == [preference]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert preference.user_id == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert preference.enterprise_id == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert preference.preference_value == value
    # 保证内部不变量成立，避免无效状态继续传播。
    assert preference.revision == 1


# 业务意图：验证 方法 test_set_preference_updates_existing_revision 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_set_preference_updates_existing_revision() -> None:
    """验证 方法 test_set_preference_updates_existing_revision 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 UserPreference 获取 existing，供后续业务分支继续处理。
    existing = UserPreference(
        user_id=7,
        enterprise_id=3,
        preference_key="dashboard",
        preference_value={"template": "overview"},
        revision=2,
    )
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session(existing)

    # 调用 set 获取 preference，供后续业务分支继续处理。
    preference = await UserPreferenceService.set(
        session,
        user_id=7,
        enterprise_id=3,
        preference_key="dashboard",
        value={"template": "usage"},
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert preference is existing
    # 保证内部不变量成立，避免无效状态继续传播。
    assert preference.revision == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert preference.preference_value == {"template": "usage"}


# 业务意图：验证 方法 test_delete_preference_is_idempotent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_delete_preference_is_idempotent() -> None:
    """验证 方法 test_delete_preference_is_idempotent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _Session 获取 missing_session，供后续业务分支继续处理。
    missing_session = _Session()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not await UserPreferenceService.delete(missing_session, 7, "dashboard")

    # 调用 SimpleNamespace 获取 existing，供后续业务分支继续处理。
    existing = SimpleNamespace()
    # 调用 _Session 获取 existing_session，供后续业务分支继续处理。
    existing_session = _Session(existing)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await UserPreferenceService.delete(existing_session, 7, "dashboard")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert existing_session.deleted == [existing]
